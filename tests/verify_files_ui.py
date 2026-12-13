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
    el("fMode").select_option("edit")
    el("fInstruction").fill("Check for errors")
    expect(el("fPrepare")).to_be_disabled()
    expect(el("fRestriction")).to_contain_text("read-only")
    el("fMode").select_option("analyze")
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
    el("fClear").click()
    choose("strings.ini")
    choose("labels.txt")
    el("fMode").select_option("edit")
    el("fInstruction").fill("Translate the title")
    el("fPrepare").click()
    expect(el("fSend")).to_be_visible()
    assert len(native.calls) == 1
    el("fSend").click()
    a, b = card("strings.ini"), card("labels.txt")
    expect(a.locator(".f-diff")).to_contain_text("title=开始")
    expect(b.locator(".f-diff")).to_contain_text("title=开始")
    assert len(native.calls) == 3 and not writes
    assert [json.loads(call[3]["messages"][-1]["content"])["document"]
            for call in native.calls[1:]] == [original.decode(), unchanged.decode()]
    b.locator(".f-reject").click()
    expect(b.locator(".f-state")).to_contain_text("Rejected")
    a.locator(".f-draft").fill("title=改动\n")
    expect(a.locator(".f-approve")).to_have_count(0)
    a.locator(".f-preview").click()
    expect(a.locator(".f-diff")).to_contain_text("title=改动")
    assert first.read_bytes() == original and not writes
    a.locator(".f-approve").click()
    expect(a.locator(".f-state")).to_contain_text("Written and verified")
    assert first.read_bytes() == "title=改动\r\n".encode() and second.read_bytes() == unchanged
    assert len(writes) == 1 and writes[0]["approved"] and writes[0]["path"] == "sub/strings.ini"
    el("fClose").click()
    print("PASS per-file generation, rejection, edited draft invalidates approval, one approved CRLF write")

    el("fClear").click()
    choose("strings.ini")
    choose("labels.txt")
    el("fMode").select_option("local")
    el("fPrepare").click()
    for target in (a, b):
        target.locator(".f-draft").fill("reviewed")
        target.locator(".f-preview").click()
    second.write_text("external change")
    b.locator(".f-approve").click()
    expect(b.locator(".f-state")).to_contain_text("changed")
    assert second.read_text() == "external change" and len(writes) == 1
    a.locator(".f-approve").click()
    expect(a.locator(".f-state")).to_contain_text("Written and verified")
    assert first.read_text() == "reviewed" and len(writes) == 2
    assert len(native.calls) == 3
    el("fClose").click()
    print("PASS stale file rejected before write request, independent local edit succeeds without AI")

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
    assert len(writes) == 3 and writes[-1]["approved"] and writes[-1]["backupRevision"] and "text" not in writes[-1]
    el("fClose").click()
    el("fAudit").click()
    expect(el("fLog")).to_contain_text("workspace/sub/strings.ini")
    expect(el("fLog")).to_contain_text("HTTP 200")
    assert "title=Start" not in el("fLog").inner_text() and native.KEY not in el("fLog").inner_text()
    print("PASS older version restore, changing version cancels approval, activity without document contents")

    el("fClear").click()
    choose("Example/game.cfg")
    el("fPrepare").click()
    editor = card("Example/game.cfg")
    editor.locator(".f-draft").fill("language=zh")
    editor.locator(".f-preview").click()
    page.get_by_role("button", name="Settings", exact=True).click()
    el("lang").select_option("zh")
    files.click()
    expect(editor.locator(".f-approve")).to_contain_text("允许一次")
    expect(editor.locator(".f-draft")).to_have_value("language=zh")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    editor.locator(".f-reject").click()
    assert app.read_text() == "language=en" and len(writes) == 3 and not errors, errors
    print("PASS granted app file, Chinese labels, preserved preview during language change, mobile layout")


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
