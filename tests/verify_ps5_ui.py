"""PS-specific presentation and keyboard events over native desktop HTTP.

The PlayStation user agent is synthetic. This exercises UI and real native
policy checks, never a physical console, gamepad or remote release server.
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
from verify_direct_ui import running_host
from verify_updates import API, CDN, Release, api, calls, publish, sample


def exercise(browser, lan, data):
    errors = []

    def open_page(origin, console=True):
        opts = dict(user_agent="Mozilla/5.0 (PlayStation 5) AppleWebKit/605.1.15") if console else {}
        page = browser.new_page(locale="zh-CN" if console else "en-US",
                                viewport={"width": 1920 if console else 390, "height": 1080 if console else 844},
                                **opts)
        page.set_default_timeout(6000)
        page.on("pageerror", lambda err: errors.append(str(err)))

        def guard(route):
            if route.request.url.startswith(origin + "/"):
                return route.continue_()
            errors.append("Unexpected browser request to " + route.request.url)
            return route.abort()

        page.route("**/*", guard)
        if console:
            page.on("download", lambda download: errors.append("Unexpected console download"))
            page.add_init_script("""
              for (const id of ['localStorage','sessionStorage']) {
                Object.defineProperty(window,id,{get(){throw Error('Storage disabled')}});
              }
              Object.defineProperty(navigator,'clipboard',{value:undefined});
              URL.createObjectURL = undefined;
              window.AbortController = undefined;
            """)
        page.goto(origin)
        expect(page.locator("#consoleTools")).to_be_visible()
        page.wait_for_function("window.AgentPolicy && AgentPolicy.canRead('workspace','test.txt')")
        return page

    local = open_page(native.ORIGIN)
    el = lambda id: local.locator("#"+id)
    nav = lambda id: local.locator('[data-page="'+id+'"]')
    expect(el("browserImport")).to_be_hidden()
    expect(el("file")).to_be_hidden()
    expect(nav("assistant")).to_be_focused()
    assert nav("assistant").evaluate("node => getComputedStyle(node).outlineWidth === '3px' && node.offsetHeight >= 54")
    for key, expected in [("ArrowDown", "memory"), ("ArrowRight", "models"),
                          ("ArrowLeft", "memory"), ("ArrowUp", "assistant")]:
        local.keyboard.press(key)
        expect(nav(expected)).to_be_focused()
        expect(el("assistant")).to_be_visible()
    nav("assistant").dispatch_event("keydown", dict(keyCode=40))
    expect(nav("memory")).to_be_focused()
    local.keyboard.press("Enter")
    expect(el("memory")).to_be_visible()
    assert not calls
    print("PASS PlayStation presentation with unavailable storage, clipboard, object URLs and AbortController, visible focus and scoped arrow navigation")

    nav("assistant").click()
    expect(el("readings")).to_contain_text("风扇占空比")
    path = data / "workspace/preferences.ini"
    path.write_text("lang=en")
    (path.parent/"a.ini").write_text("untouched")
    (path.parent/"disabled.bin").write_bytes(b"abc")
    assert local.locator("nav button").evaluate_all("bs=>bs.map(b=>b.dataset.page)") == [
        "assistant","memory","models","skills","updates","diagnostics","settings"]
    expect(local.locator("#files,#browseFiles,#approval,#review,#fanDisplay")).to_have_count(0)
    el("useReport").click()
    expect(el("proposal")).to_have_attribute("readonly","")
    el("closeReport").click()
    expect(el("useReport")).to_be_focused()
    expect(el("editor")).to_be_hidden()
    expect(el("proposal")).to_have_value("")
    el("quickEntry").click()
    expect(el("chatMessage")).to_be_focused()
    el("chatFiles").click()
    local.locator(".chat-file-row").filter(has_text="a.ini").click()
    chip=el("chatAttachments").locator("button")
    chip.focus()
    local.evaluate("document.dispatchEvent(new Event('agent-status'))")
    expect(chip).to_be_focused()
    el("chatFileSkill").press("Tab")
    expect(el("chatMessage")).to_be_focused()
    local.keyboard.press("Shift+Tab")
    expect(el("chatFileSkill")).to_be_focused()
    el("quickClose").click()
    expect(el("assistant")).to_be_visible()
    print("PASS snapshot dismissal, attachment focus on status update, quick-chat skill selector Tab order")
    nav("memory").click()
    el("chatFiles").click()
    first = local.locator(".chat-file-row").filter(has_text="a.ini")
    first.press("ArrowUp")
    el("chatChanges").press("ArrowUp")
    expect(el("chatFileSearch")).to_be_focused()
    local.keyboard.press("ArrowDown")
    expect(el("chatChanges")).to_be_focused()
    local.keyboard.press("ArrowDown")
    expect(first).to_be_focused()
    first.press("ArrowDown")
    expect(local.locator(".chat-file-row").filter(has_text=path.name)).to_be_focused()
    local.keyboard.press("ArrowUp")
    expect(first).to_be_focused()
    local.keyboard.press("ArrowDown")
    local.keyboard.press("Enter")
    expect(el("chatAttachments")).to_contain_text(path.name)
    el("chatMessage").fill("title=中文文本")
    el("chatMessage").press("ArrowLeft")
    expect(el("chatMessage")).to_be_focused()
    assert el("chatMessage").evaluate("node => node.selectionStart === node.value.length-1")
    el("chatHistory").click()
    el("chatActivity").click()
    expect(el("chatLog")).to_be_attached()
    local.keyboard.press("Escape")
    expect(el("chatMessage")).to_be_focused()
    assert path.read_text()=="lang=en"
    nav("models").click()
    expect(el("provider").locator('option[value="Cursor"]')).to_have_count(0)
    expect(el("manualText")).to_have_count(0)
    assert not calls
    print("PASS seven pages, keyboard selection, native cursor keys, Escape closes activity without writing")
    nav("skills").click()
    expect(el("skillFile")).to_be_hidden()
    expect(local.locator('label[for="skillFile"]')).to_be_hidden()
    expect(el("skillNew")).to_be_hidden()
    el("skillAdvanced").locator("summary").click()
    el("skillNew").click()
    expect(el("skillDraft")).to_be_focused()
    el("skillDraft").fill("---\nname: user-menu\ndescription: Console text\n---\nCheck menu labels.\n")
    el("skillPreview").click()
    el("skillApprove").click()
    local.wait_for_function("AgentSkills.active('user-menu')")
    nav("diagnostics").click()
    el("diagExport").click()
    expect(el("diagJSON")).to_be_visible()
    expect(el("diagJSON")).to_be_focused()
    report = json.loads(el("diagJSON").text_content())
    assert report["local"] == "ready" and lan not in str(report)
    print("PASS inline Markdown skill preview and install, sanitized JSON visible in-page with no browser download")

    nav("updates").click()
    expect(el("updates").locator("button:visible")).to_have_count(2)
    expect(el("updateNow")).to_be_disabled()
    for i in [1, 2]:
        publish(i)
        el("check").click()
        expect(el("updateNotice")).to_contain_text("v1.0."+str(i))
        el("updateNow").click()
        expect(el("updateNotice")).to_contain_text("已核验并保存")
        expect(el("updateNow")).to_be_disabled()
        stored = api("status")
        for slot, version in [("current", i), ("previous", i-1)]:
            if not version:
                continue
            file = stored[slot]["file"]
            assert (data/"updates"/file).read_bytes() == sample(version)
            if slot=="current": expect(el("updateNotice")).to_contain_text("/data/ps5-ai-agent/updates/"+file)
    expect(el("updateCurrent")).to_be_hidden()
    expect(el("updatePrevious")).to_be_hidden()
    assert len(calls) == 6
    print("PASS native check, verification and approval of two inert staged fixtures, console slot paths match disk without browser transfer")
    local.close()

    remote = open_page(lan)
    remote.locator('[data-page="settings"]').click()
    expect(remote.locator("#policySave")).to_be_hidden()
    remote.locator('[data-page="skills"]').click()
    expect(remote.locator("#skillAccess")).to_contain_text("局域网")
    remote.locator('[data-page="updates"]').click()
    remote.locator("#check").click()
    expect(remote.locator("#updateNotice")).to_contain_text("媒体图标")
    expect(remote.locator("#updateNow")).to_be_disabled()
    assert remote.evaluate("""async () => (await fetch('/api/console/updates/stage', {
      method:'POST',headers:{'Content-Type':'application/json'},body:'{"approved":true}'})).status""") == 403
    remote.close()
    print("PASS PlayStation user agent on LAN never grants loopback-only permissions")

    phone = open_page(lan, False)
    expect(phone.locator("#browserImport")).to_be_hidden()
    phone.locator('[data-page="memory"]').click()
    phone.locator("#chatFiles").click()
    phone.locator(".chat-file-row").filter(has_text=path.name).click()
    expect(phone.locator("#chatAttachments")).to_contain_text(path.name)
    phone.locator('[data-page="skills"]').click()
    phone.locator("#skillAdvanced summary").click()
    expect(phone.locator('label[for="skillFile"]')).to_be_visible()
    phone.locator('[data-page="updates"]').click()
    expect(phone.locator("#updates button:visible")).to_have_count(2)
    phone.locator("#check").click()
    with phone.expect_download() as download:
        phone.locator("#updateNow").click()
    assert download.value.path().read_bytes() == sample(2)
    phone.locator('[data-page="diagnostics"]').click()
    with phone.expect_download() as download:
        phone.locator("#diagExport").click()
    assert json.loads(download.value.path().read_text())["local"] == "ready"
    phone.close()
    assert not errors, errors
    print("PASS ordinary LAN client uses PS5 files directly, collapsed skill import, verified new release download and diagnostic JSON download")


def main():
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        data = tmp/"data"
        cert, key = tmp/"fixture.pem", tmp/"fixture.key"
        native.HOSTS = {API, "github.com", CDN}
        native.Provider = Release
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                        "-subj","/CN=fixture","-addext","subjectAltName="+",".join("DNS:"+h for h in native.HOSTS),
                        "-keyout",key,"-out",cert], check=True, capture_output=True)
        with ThreadingHTTPServer(("127.0.0.1",0),native.Proxy) as proxy:
            native.PROXY = proxy
            proxy.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            proxy.tls.load_cert_chain(cert,key)
            threading.Thread(target=proxy.serve_forever,daemon=True).start()
            try:
                with running_host(tmp,data,cert) as origin, sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),
                                                 args=["--no-proxy-server"])
                    try:
                        exercise(browser,origin,data)
                    finally:
                        browser.close()
            finally:
                proxy.shutdown()


if __name__ == "__main__":
    main()
