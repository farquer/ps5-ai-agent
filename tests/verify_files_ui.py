"""Mobile file review, approved writes and historical restore on the C host.

Run from the repo root after make host. All files, model credentials and
provider replies are temporary local fixtures.
"""
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright
import verify_native as native


def exercise(page, data, app):
    first = data / "workspace/sub/strings.ini"
    second = data / "workspace/sub/labels.txt"
    log = data / "workspace/current.log"
    original = first.read_bytes()
    unchanged = second.read_bytes()
    errors, writes = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))

    def record(request):
        if request.url.endswith(("/console/write", "/console/restore")):
            writes.append(request.post_data_json)

    page.on("request", record)
    page.set_default_timeout(8000)
    el = lambda key: page.locator("#" + key)
    row = lambda path: page.locator("#fList .f-row").filter(has_text=path)
    choose = lambda path: row(path).locator('input[type="checkbox"]').check()
    card = lambda path: page.locator("#fSession .f-card").filter(has=page.locator("h3", has_text=path))
    files = page.locator('nav button[data-page="files"]')
    page.goto(native.ORIGIN)
    expect(el("consoleTools")).to_be_visible()
    page.get_by_role("button", name="Models", exact=True).click()
    el("provider").select_option("Claude")
    el("key").fill(native.KEY)
    el("model").select_option("fixture-model")
    assert native.calls[-1][1]=="GET"
    native.calls.clear()
    el("saveProfile").click()
    expect(el("profileStatus")).to_have_text("Key saved on server")
    files.click()
    expect(row("current.log")).to_contain_text("Read only")
    expect(row("data.bin").locator("button")).to_be_disabled()
    expect(el("fMode")).to_have_count(0)
    expect(el("fAnalysis")).to_be_hidden()
    expect(page.locator("#fList input")).to_have_count(0)
    el("fMulti").click()
    expect(row("data.bin").locator("input")).to_be_disabled()
    el("fSearch").fill("SUB/")
    expect(page.locator(".f-row")).to_have_count(2)
    choose("strings.ini")
    el("fSearch").fill("")
    el("fScope").select_option("app")
    expect(page.locator(".f-row")).to_have_count(1)
    expect(row("Example/game.cfg")).to_be_visible()
    el("fScope").select_option("read")
    choose("current.log")
    el("fInstruction").fill("Check for errors")
    el("fPrepare").click()
    expect(el("fSend")).to_be_visible()
    expect(el("fSession")).to_contain_text("Claude / fixture-model")
    assert not native.calls and not writes
    el("fSend").click()
    expect(el("fAnswer")).to_contain_text("title=开始")
    expect(page.locator(".f-approve")).to_have_count(0)
    assert len(native.calls) == 1 and "read-only" in native.calls[0][3]["system"]
    sent = json.loads(native.calls[0][3]["messages"][-1]["content"])["document"]
    assert json.loads(sent) == [{"file": 1, "text": original.decode()}, {"file": 2, "text": log.read_text()}]
    assert not writes and first.read_bytes() == original and log.read_bytes() == b"ready\n"
    el("fClose").click()
    print("PASS nested path filtering, app scope, explicit combined read-only analysis, paths withheld")

    el("fScope").select_option("all")
    el("fMulti").click()
    expect(page.locator("#fList input")).to_have_count(0)
    el("fSearch").fill("strings")
    row("strings.ini").locator(".f-open").click()
    expect(el("proposal")).to_have_value("title=Start\n")
    expect(el("fBrowser")).to_be_hidden()
    assert len(native.calls) == 1
    page.locator("#aiOptions summary").click()
    el("instruction").fill("Translate the title")
    el("generate").click()
    expect(el("fileDiff")).to_contain_text("title=开始")
    assert len(native.calls) == 2 and not writes
    assert json.loads(native.calls[-1][3]["messages"][-1]["content"])["document"] == original.decode()
    el("proposal").fill("title=改动\n")
    expect(el("approval")).to_be_hidden()
    el("review").click()
    expect(el("fileDiff")).to_contain_text("title=改动")
    assert first.read_bytes() == original and not writes
    el("allow").click()
    expect(el("notice")).to_contain_text("verified")
    assert first.read_bytes() == "title=改动\r\n".encode() and second.read_bytes() == unchanged
    assert len(writes) == 1 and writes[0]["approved"] and writes[0]["path"] == "sub/strings.ini"
    el("backToFiles").click()
    expect(el("fSearch")).to_have_value("strings")
    expect(row("strings.ini").locator(".f-open")).to_be_focused()
    print("PASS one tap opens only the matching document, single draft, changed text invalidates approval, verified CRLF write")

    el("fSearch").fill("")
    row("labels.txt").locator(".f-open").click()
    el("proposal").fill("draft")
    el("review").click()
    second.write_text("external change")
    el("allow").click()
    expect(el("notice")).to_contain_text("Reopen")
    assert second.read_text() == "external change"
    expect(el("proposal")).to_have_value("draft")
    expect(el("review")).to_be_hidden()
    el("checkLatest").click()
    expect(el("before")).to_have_text("external change")
    expect(el("after")).to_have_text("draft")
    assert len(writes) == 2
    el("allow").click()
    expect(el("notice")).to_contain_text("verified")
    assert second.read_text() == "draft" and writes[1]["revision"] != writes[2]["revision"]
    el("backToFiles").click()
    row("strings.ini").locator(".f-open").click()
    el("proposal").fill("reviewed")
    el("review").click()
    el("allow").click()
    expect(el("notice")).to_contain_text("verified")
    assert first.read_text() == "reviewed" and len(writes) == 4
    assert len(native.calls) == 2
    el("backToFiles").click()
    print("PASS concurrent edits rejected by the server, independent manual editing needs no model")
    a = card("strings.ini")
    row("strings.ini").locator(".f-versions").click()
    expect(el("fVersion").locator("option")).to_have_count(2)
    el("fVersion").select_option(index=1)
    page.locator(".f-version-preview").click()
    expect(a.locator(".f-diff")).to_contain_text("title=Start")
    assert first.read_text() == "reviewed"
    el("fVersion").select_option(index=0)
    expect(a.locator(".f-approve")).to_have_count(0)
    el("fVersion").select_option(index=1)
    page.locator(".f-version-preview").click()
    a.locator(".f-approve").click()
    expect(a.locator(".f-state")).to_contain_text("Restored and verified")
    assert first.read_bytes() == original
    assert len(writes) == 5 and writes[-1]["approved"] and writes[-1]["backupRevision"] and "text" not in writes[-1]
    el("fClose").click()
    el("fAudit").click()
    expect(el("fLog")).to_contain_text("workspace/sub/strings.ini")
    expect(el("fLog")).to_contain_text("HTTP 200")
    assert "title=Start" not in el("fLog").inner_text() and native.KEY not in el("fLog").inner_text()
    print("PASS older version restore, changing version cancels approval, activity without document contents")

    row("Example/game.cfg").locator(".f-open").click()
    el("proposal").fill("language=zh")
    el("review").click()
    page.get_by_role("button", name="Settings", exact=True).click()
    el("lang").select_option("zh")
    files.click()
    expect(el("allow")).to_contain_text("允许一次")
    expect(el("proposal")).to_have_value("language=zh")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    el("deny").click()
    assert app.read_text() == "language=en" and len(writes) == 5 and not errors, errors
    print("PASS granted app file, Chinese labels, preserved preview during language change, mobile layout")
    el("backToFiles").click()
    el("discardDraft").click()
    for i in range(7):
        (data / f"workspace/folder-{i}").mkdir()
        (data / f"workspace/folder-{i}/same.ini").write_text(str(i))
    el("fRefresh").click()
    el("fSearch").fill("same.ini")
    expect(page.locator(".f-row")).to_have_count(7)
    row("folder-5/").locator(".f-open").click()
    expect(el("proposal")).to_have_value("5")
    el("backToFiles").click()
    expect(row("folder-5/").locator(".f-open")).to_be_focused()
    el("fMulti").click()
    for i in range(6):
        choose(f"folder-{i}/")
    expect(row("folder-6/").locator("input")).to_be_disabled()
    row("folder-4/").locator("input").uncheck()
    expect(row("folder-6/").locator("input")).to_be_enabled()
    el("fMulti").click()
    expect(page.locator("#fList input")).to_have_count(0)
    assert not errors and len(writes) == 5 and len(native.calls) == 2
    print("PASS seven identical basenames in separate folders, focus restored and six-file read-only limit")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        data = tmp / "data"
        (data / "workspace/sub").mkdir(parents=True)
        (data / "workspace/sub/strings.ini").write_bytes(b"title=Start\r\n")
        (data / "workspace/sub/labels.txt").write_text("labels")
        (data / "workspace/current.log").write_text("ready\n")
        (data / "workspace/data.bin").write_bytes(b"\x00")
        app = tmp / "mounts/data/homebrew/Example/game.cfg"
        app.parent.mkdir(parents=True)
        app.write_text("language=en")
        (data / "console-files.txt").write_text("Example/game.cfg\n")
        cert, key = tmp / "fixture.pem", tmp / "fixture.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=fixture", "-addext", "subjectAltName=DNS:api.anthropic.com",
                        "-keyout", key, "-out", cert], check=True, capture_output=True)
        with ThreadingHTTPServer(("127.0.0.1", 0), native.Proxy) as proxy:
            native.PROXY = proxy
            proxy.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            proxy.tls.load_cert_chain(cert, key)
            threading.Thread(target=proxy.serve_forever, daemon=True).start()
            proc = native.start(tmp, data, cert)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                                                 args=["--no-proxy-server"])
                    page = browser.new_page(locale="en-US", viewport={"width":390, "height":844},
                                            is_mobile=True, has_touch=True)
                    exercise(page, data, app)
                    browser.close()
            finally:
                proc.terminate()
                proc.wait(timeout=5)
                proxy.shutdown()
