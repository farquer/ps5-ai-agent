"""Exercise the embedded native UI with Chromium and the HTTPS provider fixture."""
import ipaddress
import json
import os
import re
import ssl
import socket
import subprocess
import tempfile
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright
import verify_native as native


def exercise(page, data, mounts):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    el = lambda name: page.locator("#" + name)
    nav = lambda name: page.get_by_role("button", name=name, exact=True).click()
    page.goto(native.ORIGIN)
    expect(el("consoleTools")).to_be_visible()
    nav("Models")
    expect(page.locator('#provider option[value="WorkBuddy"]')).to_be_disabled()
    el("provider").select_option("Claude")
    el("key").fill(native.KEY)
    el("model").select_option("fixture-model")
    el("saveProfile").click()
    expect(el("profileStatus")).to_have_text("Key saved on server")
    nav("Assistant")
    el("refreshTools").click()
    expect(el("snapshot")).to_be_visible()
    expect(el("readings")).to_contain_text("Unavailable")
    expect(el("browserImport")).to_have_count(0)
    expect(el("consoleFiles")).to_have_count(0)
    assert native.calls and all(call[1]=="GET" for call in native.calls)
    print("PASS console snapshot, single console entry, no provider call on inspection")

    el("useReport").click()
    expect(el("proposal")).to_have_attribute("readonly", "")
    assert "large.bin" in el("proposal").input_value()
    el("generate").click()
    expect(el("snapshotAnswer")).to_contain_text("title=开始")
    expect(el("approval")).to_be_hidden()
    assert "read-only snapshot" in native.calls[-1][3]["system"]
    print("PASS snapshot to provider and read-only response")

    file = data/"workspace"/"app.ini"
    el("browseFiles").click()
    expect(page.locator(".f-open").filter(has_text="large.bin")).to_be_disabled()
    page.locator(".f-open").filter(has_text="workspace/app.ini").click()
    expect(el("proposal")).to_have_value("title=Start\n")
    el("review").click()
    expect(el("approval")).to_be_hidden()
    page.locator("#aiOptions summary").click()
    el("instruction").fill("Translate the title")
    el("generate").click()
    expect(el("approval")).to_be_visible()
    expect(el("allow")).to_have_text("Allow once and write back")
    expect(el("approvalTarget")).to_have_text("workspace/app.ini")
    assert file.read_bytes() == b"title=Start\r\n"
    el("deny").click()
    assert file.read_bytes() == b"title=Start\r\n"
    print("PASS AI draft and rejection preserve original console bytes")

    el("proposal").fill("temporary")
    el("review").click()
    el("backToFiles").click()
    expect(el("keepDraft")).to_be_focused()
    el("keepDraft").press("Enter")
    expect(el("proposal")).to_have_value("temporary")
    expect(el("approval")).to_be_visible()
    el("backToFiles").click()
    el("discardDraft").click()
    expect(el("approval")).to_be_hidden()
    page.locator(".f-open").filter(has_text="workspace/app.ini").click()
    expect(el("proposal")).to_have_value("title=Start\n")
    print("PASS changing file selection cancels approval and shows the explicit target")
    el("proposal").fill("title=批准\n")
    el("review").click()
    el("allow").click()
    expect(el("notice")).to_have_text("Saved and verified by rereading.")
    assert file.read_bytes() == "title=批准\r\n".encode()
    el("proposal").fill("another draft")
    el("review").click()
    file.write_text("external change")
    el("allow").click()
    expect(el("notice")).to_contain_text("Reopen")
    assert file.read_text() == "external change"
    expect(el("proposal")).to_have_value("another draft")
    el("checkLatest").click()
    expect(el("before")).to_have_text("external change")
    expect(el("after")).to_have_text("another draft")
    expect(el("deny")).to_be_focused()
    assert file.read_text() == "external change"
    el("deny").click()
    el("backToFiles").click()
    el("discardDraft").click()
    print("PASS concurrent change preserves draft, reread compares latest bytes, rejection doesn't overwrite")

    page.locator(".f-open").filter(has_text="/data/fan_control.ini").click()
    expect(el("filename")).to_have_text("/data/fan_control.ini")
    el("proposal").fill("show_status=1\n")
    el("review").click()
    el("allow").click()
    expect(el("notice")).to_contain_text("verified")
    assert (mounts/"data"/"fan_control.ini").read_text() == "show_status=1\n"
    print("PASS selected fan app configuration changed on disk")

    app = mounts/"data"/"homebrew"/"demo"
    app.mkdir(parents=True)
    (app/"settings.ini").write_text("lang=en")
    (data/"console-files.txt").write_text("demo/settings.ini\n")
    el("backToFiles").click()
    el("fRefresh").click()
    page.locator(".f-open").filter(has_text="demo/settings.ini").click()
    expect(el("filename")).to_have_text("/data/homebrew/demo/settings.ini")
    el("proposal").fill("lang=zh")
    el("review").click()
    el("allow").click()
    expect(el("notice")).to_contain_text("verified")
    assert (app/"settings.ini").read_text() == "lang=zh"
    print("PASS File Manager grant enables editing the original app file")

    nav("Settings")
    el("revoke").click()
    el("lang").select_option("zh")
    nav("主机助手")
    expect(el("snapshot")).to_be_visible()
    expect(el("editor")).to_be_hidden()
    el("refreshTools").click()
    expect(el("readings")).to_contain_text("风扇占空比")
    assert not errors, errors
    print("PASS clear review and snapshot, Chinese labels, no browser exceptions")


def check_limited_browser(browser):
    page = browser.new_page(locale="en-US", color_scheme="dark",viewport={"width":1280,"height":720})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("""
      Object.defineProperty(window, "localStorage", {get() { throw Error('storage disabled'); }});
      window.matchMedia = () => ({matches:true, addListener() {}});
      Element.prototype.replaceChildren = undefined;
      Promise.allSettled = Array.prototype.flatMap = undefined;
      AbortSignal.timeout = Blob.prototype.arrayBuffer = undefined;
    """)
    page.goto(native.ORIGIN)
    expect(page.locator("#app")).to_be_visible()
    expect(page.locator("#startup")).to_be_hidden()
    expect(page.locator("html")).to_have_attribute("data-mode","dark")
    page.locator("#refreshTools").click()
    expect(page.locator("#readings")).to_contain_text("Uptime")
    expect(page.locator("#browserImport")).to_be_hidden()
    page.locator("#browseFiles").click()
    page.locator(".f-open").filter(has_text="app.ini").click()
    expect(page.locator("#proposal")).to_be_visible()
    page.get_by_role("button", name="Settings", exact=True).click()
    page.locator("#theme").select_option("light")
    page.locator("#lang").select_option("zh")
    expect(page.locator("html")).to_have_attribute("data-mode","light")
    expect(page.locator("html")).to_have_attribute("lang","zh-CN")
    assert not errors, errors
    page.close()
    print("PASS storage disabled, older browser API fallbacks, console file open and theme/language controls")

    page = browser.new_page(java_script_enabled=False)
    page.goto(native.ORIGIN)
    expect(page.locator("#startup a")).to_be_visible()
    page.locator("#startup a").click()
    expect(page.locator("body")).to_contain_text('"service":"ps5-ai-agent"')
    page.close()
    print("PASS no-JS fallback exposes an actionable status link")


def check_paired_browser(browser, data, ip):
    origin = f"https://{ip}:3010"
    page = browser.new_page(locale="zh-CN", viewport={"width":390,"height":844},
                            has_touch=True, is_mobile=True, client_certificates=[
                                dict(origin=origin,pfxPath=str(data/"browser/client.p12"),passphrase="fixture-password")])
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    res = page.goto(origin,timeout=15000)
    assert res.status == 200 and res.headers["x-ps5-ai-agent"] == (native.ROOT/"VERSION").read_text().strip()
    expect(page.locator("#device")).to_contain_text("已连接")
    page.get_by_role("button", name="设置", exact=True).click()
    expect(page.locator("#lanState")).to_have_text(origin)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print("PASS paired mobile viewport using password-protected client.p12, trusted CA, HTTPS and same LAN URL")

    page.get_by_role("button", name="模型管理", exact=True).click()
    expect(page.locator('#provider option[value="Cursor"]')).to_have_count(0)
    page.locator("#provider").select_option("Claude")
    expect(page.locator("#key")).to_be_visible()
    expect(page.locator("#sync")).to_be_visible()
    expect(page.locator("#model")).to_have_value("fixture-model")
    expect(page.locator("#key")).to_have_value("")
    assert native.KEY not in page.evaluate("JSON.stringify(localStorage)")
    page.locator("#sync").click()
    expect(page.locator("#model")).to_be_enabled()
    page.locator("#model").select_option("second-model")
    with page.expect_response("**/api/profile/save") as saved:
        page.locator("#saveProfile").click()
    assert saved.value.status == 200 and native.KEY not in saved.value.text()
    page.reload()
    page.get_by_role("button", name="模型管理", exact=True).click()
    expect(page.locator("#model")).to_have_value("second-model")
    expect(page.locator("#key")).to_have_value("")
    print("PASS second browser retrieves and changes model, reuses saved key after reload")

    page.get_by_role("button", name="主机助手", exact=True).click()
    with page.expect_response("**/api/console/health") as health:
        page.locator("#refreshTools").click()
    local_ip = health.value.json()["lanIp"]
    assert not ipaddress.IPv4Address(local_ip).is_loopback
    expect(page.locator("#readings")).to_contain_text(local_ip)
    page.locator("#useReport").click()
    preview = page.locator("#proposal").input_value()
    assert "lanIp" not in json.loads(preview)["health"] and local_ip not in preview
    page.locator("#generate").click()
    expect(page.locator("#snapshotAnswer")).to_contain_text("title=开始")
    submitted = json.loads(native.calls[-1][3]["messages"][-1]["content"])["document"]
    assert json.loads(submitted) == json.loads(preview)
    print("PASS mobile local IPv4 visible and omitted from both approved snapshot and provider request")

    page.locator("#browseFiles").click()
    page.locator(".f-open").filter(has_text="workspace/app.ini").click()
    expect(page.locator("#proposal")).to_have_value("external change")
    page.locator("#aiOptions summary").click()
    page.locator("#instruction").fill("Translate")
    page.locator("#generate").click()
    expect(page.locator("#approvalTarget")).to_have_text("workspace/app.ini")
    assert (data/"workspace/app.ini").read_text() == "external change"
    page.locator("#allow").click()
    expect(page.locator("#notice")).to_contain_text("已回读")
    file = data/"workspace/app.ini"
    assert file.read_text() == "title=开始 {player}"
    print("PASS paired HTTPS to test provider and approved write verified on disk")

    def preview_restore(current, previous):
        page.locator("#restore").click()
        expect(page.locator("#approval")).to_be_visible()
        expect(page.locator("#approvalTarget")).to_have_text("workspace/app.ini")
        expect(page.locator("#before")).to_have_text(current)
        expect(page.locator("#after")).to_have_text(previous)
        assert file.read_text() == current

    def approve_restore(expected):
        prior = file.read_text()
        with page.expect_response("**/api/console/restore") as restored:
            page.locator("#allow").click()
        assert restored.value.status == 200
        payload = restored.value.request.post_data_json
        assert payload["approved"] and payload["backupRevision"] and "text" not in payload
        assert restored.value.json()["backup"]["text"] == prior
        expect(page.locator("#notice")).to_contain_text("已回读")
        expect(page.locator("#approval")).to_be_hidden()
        assert file.read_text() == expected

    edited, original = "title=开始 {player}", "external change"
    preview_restore(edited, original)
    page.locator("#deny").click()
    expect(page.locator("#approval")).to_be_hidden()
    assert file.read_text() == edited
    preview_restore(edited, original)
    approve_restore(original)
    page.locator("#backToFiles").click()
    page.locator(".f-open").filter(has_text="workspace/app.ini").click()
    expect(page.locator("#proposal")).to_have_value(original)
    preview_restore(original, edited)
    approve_restore(edited)
    print("PASS mobile restore preview, rejection, verified restore and restoring the previous edit after reopening")

    preview_restore(edited, original)
    other = browser.new_page(locale="en-US")
    other.goto(native.ORIGIN)
    other.locator("#refreshTools").click()
    other.locator("#browseFiles").click()
    other.locator(".f-open").filter(has_text="workspace/app.ini").click()
    expect(other.locator("#proposal")).to_have_value(edited)
    other.locator("#proposal").fill("newer console edit")
    other.locator("#review").click()
    other.locator("#allow").click()
    expect(other.locator("#notice")).to_contain_text("verified")
    other.close()
    with page.expect_response("**/api/console/restore") as conflict:
        page.locator("#allow").click()
    assert conflict.value.status == 409
    expect(page.locator("#notice")).to_have_text("原文或生效路径已变化，请重新打开文件。")
    assert file.read_text() == "newer console edit"
    print("PASS stale mobile restore blocked after competing loopback browser writes")

    log = data/"workspace"/"sample.log"
    page.locator(".f-open").filter(has_text="workspace/sample.log").click()
    expect(page.locator("#proposal")).to_have_value(log.read_text())
    expect(page.locator("#proposal")).to_have_attribute("readonly", "")
    expect(page.locator("#review")).to_be_hidden()
    expect(page.locator("#restore")).to_be_hidden()
    expect(page.locator("#approval")).to_be_hidden()
    page.locator("#aiOptions summary").click()
    page.locator("#instruction").fill("解释日志")
    before_request = len(native.calls)
    page.locator("#generate").click()
    expect(page.locator("#snapshotAnswer")).to_contain_text("title=开始")
    assert len(native.calls) == before_request + 1
    request = native.calls[-1][3]
    assert "read-only" in request["system"] and "ps5-file-review" in request["system"]
    assert json.loads(request["messages"][-1]["content"])["document"] == log.read_text()
    expect(page.locator("#approval")).to_be_hidden()
    assert log.read_bytes() == b"Application ready\n"
    print("PASS mobile log review uses read-only skill, shows an answer and leaves file unchanged")
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    native.Provider.models = ["fixture-model","second-model"]
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        data, mounts = tmp/"data", tmp/"mounts"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.connect(("192.0.2.1", 9))
            ip = udp.getsockname()[0]
        subprocess.run([native.ROOT/"scripts/pair-lan.sh",ip,data],
                       input=b"fixture-password\nfixture-password\n",capture_output=True,
                       start_new_session=True,check=True)
        # Playwright's certificate transport checks the server chain and IP.
        os.environ["NODE_EXTRA_CA_CERTS"] = str(data/"browser/server-ca.pem")
        for key in ("no_proxy", "NO_PROXY"):
            os.environ[key] = os.environ.get(key, "") + "," + ip
        (data/"workspace").mkdir(parents=True)
        (mounts/"data").mkdir(parents=True)
        (mounts/"data"/"fan_control.ini").write_text("show_status=0\n")
        (data/"workspace"/"app.ini").write_bytes(b"title=Start\r\n")
        (data/"workspace"/"large.bin").write_bytes(bytes(100))
        (data/"workspace"/"sample.log").write_bytes(b"Application ready\n")
        cert, key = tmp/"fixture.pem", tmp/"fixture.key"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                        "-subj","/CN=fixture","-addext","subjectAltName=DNS:api.anthropic.com",
                        "-keyout",key,"-out",cert], check=True,capture_output=True)
        with ThreadingHTTPServer(("127.0.0.1",0),native.Proxy) as proxy:
            native.PROXY = proxy
            proxy.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            proxy.tls.load_cert_chain(cert,key)
            threading.Thread(target=proxy.serve_forever,daemon=True).start()
            proc = native.start(tmp,data,cert)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
                    page = browser.new_page(locale="en-US",viewport={"width":390,"height":844})
                    exercise(page,data,mounts)
                    page.close()
                    check_limited_browser(browser)
                    check_paired_browser(browser,data,ip)
                    browser.close()
            finally:
                proc.terminate()
                proc.wait()
                proxy.shutdown()
