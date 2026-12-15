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
    from verify_policies import post
    from verify_chat_actions import permission
    page.set_default_timeout(6000)
    errors, outbound = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("request", lambda req: outbound.append(req.url) if req.url.endswith("/api/edit") else None)
    el = lambda name: page.locator("#"+name)
    row = lambda term: page.locator(".chat-file-row").filter(has_text=term)
    def start():
        page.goto(native.ORIGIN)
        page.locator('[data-page=memory]').click()
        page.wait_for_function("AgentPolicy.ready()")
        assert page.locator("nav button").count()==7
        expect(page.locator("#files,#review,#fanDisplay,#browseFiles,#revoke,#fileDocument")).to_have_count(0)

    ws=data/"workspace"
    (ws/"secrets.ini").write_text("hidden")
    for i in range(7):
        folder=ws/("Folder"+str(i))
        folder.mkdir()
        (folder/"shared.ini").write_text("id="+str(i))
    start()
    for i in range(7):
        el("chatFiles").click()
        el("chatFileSearch").fill("shared.ini")
        expect(row("shared.ini")).to_have_count(7)
        if i==6:
            expect(row("Folder6")).to_be_disabled()
            el("fileTrayClose").click()
        else:
            row("Folder"+str(i)).click()
    expect(el("chatAttachments").locator("button")).to_have_count(6)
    chips=el("chatAttachments").locator("button").all_text_contents()
    assert all(f"Folder{i}" in chips[i] for i in range(6)) and len(set(chips))==6
    expect(el("chatAttachments")).to_contain_text("Read only")
    assert not outbound
    print("PASS six-file limit, duplicate names separated by parent directory, no model traffic on selection")

    start()
    page.locator('[data-page=models]').click()
    el("provider").select_option("Claude")
    el("key").fill(native.KEY)
    el("model").select_option("fixture-model")
    page.locator('[data-page=memory]').click()
    for name in ["strings.ini","labels.txt","current.log"]:
        el("chatFiles").click()
        expect(row("secrets.ini")).to_have_count(0)
        expect(row("data.bin")).to_have_count(0)
        row(name).click()
    expect(el("chatFileSkill")).to_be_hidden()
    el("chatMessage").fill("Compare these files")
    el("chatSend").click()
    expect(el("chatTranscript")).to_contain_text("No changes")
    prompt=json.loads(native.calls[-1][-1]["messages"][-1]["content"])
    assert json.loads(prompt["document"])==[
        {"file":1,"name":"strings.ini","text":"title=Start\r\n"},
        {"file":2,"name":"labels.txt","text":"labels"},
        {"file":3,"name":"current.log","text":"ready\n"}]
    assert len(outbound)==1 and not (data/"backups").exists()
    print("PASS multi-file chat sends only numbered basenames and exact text, secret names and binary files excluded")

    target=dict(scope="app",path="Example/game.cfg",policyRevision=0)
    def write(text):
        current=post("agent/read",target)
        post("agent/write",dict(target,approved=True,revision=current["revision"],text=text))
    write("language=zh")
    write("language=fr")
    post("agent/write",dict(target,approved=True,revision="stale",text="language=it"),409)
    post("agent/read",dict(scope="workspace",path="secrets.ini",policyRevision=0),403)
    post("read",dict(scope="workspace",path="secrets.ini"))
    assert not (data/"console-files.txt").exists()
    assert all(e["scope"]!="app" for e in post("audit")["entries"])
    result=post("agent/audit",dict(policyRevision=0))["entries"]
    assert result[0]["result"]==409 and all("secrets.ini" not in e["path"] for e in result)
    assert all(set(e)=={"timestamp","scope","path","result","operation"} for e in result)
    el("chatMessage").fill("draft")
    el("chatHistory").click()
    expect(row("game.cfg")).to_contain_text("Example")
    el("chatActivity").click()
    expect(el("chatLog")).to_contain_text("Failed 409")
    expect(el("chatLog")).not_to_contain_text("language=")
    el("chatFailures").click()
    expect(el("chatLog").locator("li")).to_have_count(1)
    el("chatFailures").click()
    expect(el("chatLog").locator("li")).to_have_count(len(result))
    print("PASS ask mode app activity is visible without a manual grant, filtered by permission, failures and metadata only")

    el("chatActivityBack").click()
    row("game.cfg").click()
    versions=page.locator(".chat-file-version")
    expect(versions).to_have_count(2)
    versions.last.click()
    expect(page.locator(".f-minus")).to_contain_text("language=fr")
    expect(page.locator(".f-plus")).to_contain_text("language=en")
    page.locator("#chatFileList summary").click()
    expect(page.locator("#chatFileList details pre")).to_have_count(2)
    el("chatFileCancel").click()
    versions.first.click()
    expect(page.locator(".f-plus")).to_contain_text("language=zh")
    el("chatFileRestore").click()
    expect(el("chatDecline")).to_be_focused()
    expect(el("memoryToggle")).to_be_disabled()
    page.keyboard.press("Escape")
    expect(el("chatApproval")).to_be_hidden()
    expect(el("chatMessage")).to_have_value("draft")
    assert app.read_text()=="language=fr"
    print("PASS switching backup previews, full comparison, Escape preserves the draft and the current file")

    expect(el("memoryToggle")).to_be_enabled()
    rev=permission("write")["revision"]
    start()
    page.locator('[data-page=settings]').click()
    el("lang").select_option("zh")
    page.locator('[data-page=memory]').click()
    el("chatHistory").click()
    row("game.cfg").click()
    versions.last.click()
    with page.expect_response("**/agent/restore") as restored:
        el("chatFileRestore").click()
    assert restored.value.ok and app.read_text()=="language=en"
    expect(el("chatApproval")).to_be_hidden()
    expect(el("chatTranscript")).to_contain_text("已恢复并回读")
    el("chatMessage").fill("查看操作记录")
    el("chatSend").click()
    expect(el("chatLog")).to_contain_text("恢复 · 成功")
    for width in [320,390,768,1920]:
        page.set_viewport_size(dict(width=width,height=800))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth && $('chatFileList').clientHeight>0")
    assert len(outbound)==1
    print("PASS Chinese direct restore of an older backup and natural-language activity lookup, 320 to 1920px")

    el("fileTrayClose").click()
    audit=data/"history/audit.json"
    raw=audit.read_bytes()
    audit.write_bytes(b"invalid")
    try:
        el("chatMessage").fill("修改历史")
        el("chatSend").click()
        el("chatActivity").click()
        expect(el("fileTrayNote")).to_contain_text("操作记录不可用")
        el("chatActivityBack").click()
        row("game.cfg").click()
        versions.first.click()
        el("chatFileRestore").click()
        expect(el("chatTranscript")).to_contain_text("操作记录未保存")
        assert app.read_text()=="language=fr" and len(outbound)==1
        print("PASS unavailable activity does not prevent verified recovery and the user sees a separate warning")
    finally:
        audit.write_bytes(raw)
    current=permission("read",scope="workspace")["revision"]
    post("agent/audit",dict(policyRevision=rev),409)
    assert all(e["scope"]=="workspace" for e in post("agent/audit",dict(policyRevision=current))["entries"])
    start()
    el("chatHistory").click()
    el("chatActivity").click()
    expect(el("chatLog")).to_contain_text("strings.ini")
    expect(el("chatLog")).not_to_contain_text("game.cfg")
    rev=permission("off")["revision"]
    post("agent/audit",dict(policyRevision=rev),403)
    start()
    expect(el("chatHistory")).to_be_disabled()
    expect(el("chatFiles")).to_be_disabled()
    assert not errors, errors
    print("PASS revoked scope hides previous app activity, stale policies rejected and disabled actions block file entry")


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
