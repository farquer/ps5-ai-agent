"""Exercise the default HTTP LAN entry with fresh, unpaired mobile browsers.

Run after make host on a machine with an RFC1918 interface and free port 3010.
The phone connections are plain HTTP. Only the local mock provider uses TLS.
"""
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
import verify_native as native


SAMPLE = "workspace/preferences.ini"
ORIGINAL = "title=Start\nlanguage=en\n"
EDITED = "title=开始 {player}"


@contextmanager
def running_host(tmp, data, cert):
    proc = native.start(tmp, data, cert)
    try:
        for _ in range(100):
            assert proc.poll() is None, "Host exited during startup"
            code, body, _ = native.api("/api/status", method="GET", body=b"")
            assert code == 200
            status = json.loads(body)
            if status["local"] == status["lan"] == "ready":
                break
            time.sleep(0.05)
        else:
            raise AssertionError(status)
        assert status["lanMode"] == "direct", status
        origin = status["lanUrl"]
        ip = ipaddress.IPv4Address(urlsplit(origin).hostname)
        assert origin == f"http://{ip}:3010"
        assert any(ip in ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
        # Confirm local ownership before navigating to the reported address.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind((str(ip), 0))
        yield origin
    finally:
        proc.terminate()
        proc.wait(timeout=5)


@contextmanager
def phone(browser, origin):
    page = browser.new_page(locale="zh-CN", viewport={"width": 390, "height": 844},
                            is_mobile=True, has_touch=True)
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("""
        for (const key of ['localStorage', 'sessionStorage']) {
          Object.defineProperty(window, key, {get() { throw Error("Storage disabled"); }});
        }
    """)

    def guard(route):
        request = route.request
        if not request.url.startswith(origin + "/"):
            errors.append("Unexpected external request")
            return route.abort()
        if {"authorization", "cookie"} & request.all_headers().keys():
            errors.append("Unexpected LAN credentials")
            return route.abort()
        route.continue_()

    page.route("**/*", guard)
    try:
        with page.expect_response(origin + "/api/status") as health:
            response = page.goto(origin + "/")
        assert response.status == 200 and response.request.redirected_from is None
        assert "www-authenticate" not in response.headers and page.url == origin + "/"
        assert response.headers["x-ps5-ai-agent"] == (native.ROOT / "VERSION").read_text().strip()
        status = health.value.json()
        assert status["service"] == "ps5-ai-agent" and status["consoleTools"]
        assert (status["lan"], status["lanMode"], status["lanUrl"]) == ("ready", "direct", origin)
        expect(page.locator("#device")).to_contain_text("已连接")
        expect(page.locator("#consoleTools")).to_be_visible()
        expect(page.locator('input[type="password"]:visible')).to_have_count(0)
        page.get_by_role("button", name="设置", exact=True).click()
        expect(page.locator("#lanState")).to_have_text(origin)
        expect(page.locator("#lanHelp")).to_contain_text(re.compile(r"HTTP(?!S)", re.I))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("button", name="模型管理", exact=True).click()
        expect(page.locator('#provider option[value="WorkBuddy"]')).to_be_disabled()
        page.locator("#provider").select_option("Claude")
        yield page
        assert not page.context.cookies()
        assert not errors, errors
    finally:
        page.close()


def check_saved_profile(page):
    expect(page.locator("#profileStatus")).to_have_text("服务端已保存密钥")
    expect(page.locator("#model")).to_have_value("fixture-model")
    expect(page.locator("#key")).to_have_value("")
    with page.expect_response("**/api/models") as models:
        page.locator("#sync").click()
    assert models.value.status == 200 and not models.value.request.post_data_json.get("key")
    expect(page.locator('#model option[value="fixture-model"]')).to_have_count(1)
    assert native.calls[-1][:3] == ("api.anthropic.com", "GET", "/v1/models")
    page.get_by_role("button", name="主机助手", exact=True).click()
    page.locator("#refreshTools").click()
    expect(page.locator("#snapshot")).to_be_visible()


def exercise(browser, tmp, cert):
    data = tmp / "data"
    sample = data / SAMPLE
    with running_host(tmp, data, cert) as origin:
        with phone(browser, origin) as page:
            expect(page.locator("#profileStatus")).to_have_text("尚无已保存的密钥")
            with page.expect_response("**/api/models") as initial:
                page.locator("#key").fill(native.KEY)
            assert initial.value.ok
            page.locator("#model").select_option("fixture-model")
            with page.expect_response("**/api/profile/save") as saved:
                page.locator("#saveProfile").click()
            assert saved.value.status == 200 and native.KEY not in saved.value.text()
            expect(page.locator("#profileStatus")).to_have_text("服务端已保存密钥")
            expect(page.locator("#key")).to_have_value("")
            assert len(native.calls)==1 and native.calls[0][1]=="GET"
            native.calls.clear()
        print("PASS fresh mobile HTTP, no credentials, direct LAN status, disabled WorkBuddy and model save")

        with phone(browser, origin) as page:
            el = lambda name: page.locator("#"+name)
            policy = "**/api/console/policy/get"
            page.route(policy,lambda r:r.fulfill(status=503,json={"stage":"open"}))
            page.reload()
            expect(el("policyNotice")).to_contain_text("open")
            page.get_by_role("button",name="模型管理",exact=True).click()
            el("provider").select_option("Zhipu GLM")
            el("key").fill(native.KEY)
            with page.expect_response("**/api/profile/save") as saved:
                el("saveProfile").click()
            assert saved.value.status == 200 and native.KEY not in saved.value.text()
            expect(el("key")).to_have_value("")
            expect(el("profileStatus")).to_have_text("服务端已保存密钥")
            assert (data/"providers/zhipu.json").stat().st_mode & 0o777 == 0o600
            el("sync").click()
            expect(el("catalogStatus")).to_contain_text("策略不可用")
            assert not native.calls
            page.unroute(policy)
            with page.expect_response("**/api/models") as catalog:
                el("sync").click()
            assert catalog.value.ok and not catalog.value.request.post_data_json["key"]
            assert native.calls[-1][:3] == ("open.bigmodel.cn","GET","/api/paas/v4/models")
            el("model").select_option("fixture-model")
            with page.expect_response("**/api/profile/save") as changed:
                el("saveProfile").click()
            assert changed.value.ok and not changed.value.request.post_data_json["key"]
            assert json.loads((data/"providers/zhipu.json").read_text()) == {"key":native.KEY,"model":"fixture-model"}
            page.route(policy,lambda r:r.fulfill(status=403))
            el("sync").click()
            expect(el("catalogStatus")).to_contain_text("拒绝读取策略")
            assert len(native.calls)==1
            page.unroute(policy)
            page.route("**/api/models",lambda r:r.fulfill(status=502,body="Provider HTTP 404"))
            el("sync").click()
            expect(el("catalogStatus")).to_contain_text("未提供可用的模型列表")
            expect(el("model")).to_have_value("fixture-model")
            expect(el("profileStatus")).to_have_text("服务端已保存密钥")
        print("PASS mobile GLM key-only save despite unavailable policy, retry without reload, model save, policy 403 and provider 404 distinguished")
        with phone(browser, origin) as page:
            check_saved_profile(page)
            sample.write_text(ORIGINAL)
            page.locator('[data-page="memory"]').click()
            page.locator("#chatFiles").click()
            page.locator(".chat-file-row").filter(has_text=sample.name).click()
            page.locator("#chatMessage").fill("Translate the fixture")
            with page.expect_response("**/api/edit") as draft:
                page.locator("#chatSend").click()
            assert draft.value.status == 200 and not draft.value.request.post_data_json.get("key")
            expect(page.locator("#chatApproval")).to_be_visible()
            assert native.calls[-1][:3] == ("api.anthropic.com", "POST", "/v1/messages")
            expect(page.locator("#approvalDescription")).to_contain_text(sample.name)
            expect(page.locator("#approvalDescription")).to_contain_text(EDITED)
            assert sample.read_bytes() == ORIGINAL.encode()
            page.locator("#chatApprove").click()
            expect(page.locator("#chatTranscript")).to_contain_text("已写入并回读")
            assert sample.read_bytes() == EDITED.encode()
        print("PASS second unpaired browser reuses saved key, opens an existing console file, generates and approves a verified edit")

    with running_host(tmp, data, cert) as restarted:
        assert restarted == origin
        with phone(browser, restarted) as page:
            page.locator("#provider").select_option("Zhipu GLM")
            expect(page.locator("#model")).to_have_value("fixture-model")
            expect(page.locator("#key")).to_have_value("")
            page.locator("#testModel").click()
            expect(page.locator("#providerHealth")).to_contain_text("模型已回复")
            assert native.calls[-1][:3] == ("open.bigmodel.cn","POST","/api/paas/v4/chat/completions")
        print("PASS GLM saved model and private key reused after restart on a fresh mobile browser")
        with phone(browser, restarted) as page:
            check_saved_profile(page)
            page.locator('[data-page="memory"]').click()
            page.locator("#chatHistory").click()
            page.locator(".chat-file-row").filter(has_text=sample.name).click()
            page.locator(".chat-file-version").first.click()
            expect(page.locator(".f-minus")).to_contain_text(EDITED)
            expect(page.locator(".f-plus")).to_contain_text("title=Start")
            page.locator("#chatFileRestore").click()
            assert sample.read_bytes() == EDITED.encode()
            page.locator("#chatApprove").click()
            expect(page.locator("#chatTranscript")).to_contain_text("已恢复并回读")
            assert sample.read_bytes() == ORIGINAL.encode()
        print("PASS direct HTTP after process restart, provider credentials persisted, backup restored from disk")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        cert, key = tmp / "provider.pem", tmp / "provider.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=fixture", "-addext", "subjectAltName=DNS:api.anthropic.com,DNS:open.bigmodel.cn",
                        "-keyout", key, "-out", cert], check=True, capture_output=True)
        with ThreadingHTTPServer(("127.0.0.1", 0), native.Proxy) as proxy:
            native.PROXY = proxy
            proxy.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            proxy.tls.load_cert_chain(cert, key)
            threading.Thread(target=proxy.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                                                 args=["--no-proxy-server"])
                    try:
                        exercise(browser, tmp, cert)
                    finally:
                        browser.close()
            finally:
                proxy.shutdown()
