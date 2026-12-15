"""Local console journey with no paired devices, account or external network."""
from verify_policies import post
import http.client
import os
from pathlib import Path
import subprocess
import tempfile
import time
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
LOCAL = "http://127.0.0.1:3010"


def start(data):
    proc = subprocess.Popen([ROOT/"dist/ps5-ai-agent-host"], env=dict(os.environ,
        PS5_AI_AGENT_DATA_DIR=str(data), SSL_CERT_FILE=str(data/"missing.pem")))
    for _ in range(100):
        try:
            conn=http.client.HTTPConnection("127.0.0.1",3010,timeout=1)
            conn.request("GET","/api/status")
            if conn.getresponse().status==200 and proc.poll() is None:
                return proc
        except OSError:
            time.sleep(.05)
        finally:
            conn.close()
    proc.terminate()
    proc.wait()
    raise RuntimeError("Console startup timed out")


def stop(proc):
    proc.terminate()
    proc.wait(timeout=5)


def exercise(browser,data):
    page=browser.new_page(locale="zh-CN",color_scheme="dark",viewport={"width":1920,"height":1080})
    page.set_default_timeout(6000)
    el=lambda key:page.locator("#"+key)
    errors=[]
    page.on("pageerror",lambda err:errors.append(str(err)))
    def intercept(route):
        if not route.request.url.startswith(LOCAL+"/"):
            errors.append("Unexpected external request")
            return route.abort()
        return route.continue_()
    page.route("**/*",intercept)
    proc=start(data)
    try:
        page.goto(LOCAL+"/")
        expect(el("device")).to_contain_text((ROOT/"VERSION").read_text().strip())
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        expect(el("readings")).to_contain_text("风扇占空比")
        expect(el("createSample")).to_have_count(0)
        page.locator('[data-page="memory"]').press("Enter")
        expect(el("chatFiles")).to_be_enabled()
        el("chatFiles").press("Enter")
        expect(el("fileTrayNote")).to_contain_text("没有匹配的文件")
        el("fileTrayClose").press("Enter")
        sample = data/"workspace/系统配置.ini"
        original = b"title=Start\nlanguage=en\n"
        sample.write_bytes(original)
        el("chatMessage").fill("帮我找配置文件")
        el("chatSend").press("Enter")
        page.locator(".chat-file-row").press("Enter")
        expect(el("chatAttachments")).to_contain_text(sample.name)
        el("chatSend").press("Enter")
        expect(el("chatStatus")).to_contain_text("选择模型")
        expect(el("chatAttachments")).to_contain_text(sample.name)
        assert sample.read_bytes()==original and not (data/"backups").exists()
        print("PASS offline empty workspace, local search, attachment retained without a configured model")
        args=dict(scope="workspace",path=sample.name,policyRevision=0)
        doc=post("agent/read",args)
        post("agent/write",dict(args,revision=doc["revision"],approved=True,text="title=测试\nlanguage=zh\n"))
        first_log=(data/"startup.log").read_text()
    finally:
        stop(proc)
    proc=start(data)
    try:
        page.reload()
        page.locator('[data-page="memory"]').click()
        for approve in [False,True]:
            el("chatHistory").click()
            page.locator(".chat-file-row").press("Enter")
            page.locator(".chat-file-version").first.press("Enter")
            expect(page.locator(".f-plus")).to_contain_text("title=Start")
            el("chatFileRestore").press("Enter")
            expect(el("chatDecline")).to_be_focused()
            if not approve:
                page.keyboard.press("Enter")
                expect(el("chatApproval")).to_be_hidden()
                assert "测试" in sample.read_text()
            else:
                el("chatApprove").press("Enter")
                expect(el("chatTranscript")).to_contain_text("已恢复并回读")
        print("PASS keyboard defaults to rejection, explicit restore requires no model")
        assert sample.read_bytes()==original and not (data/"providers").exists()
        second_log=(data/"startup.log").read_text()
        assert first_log!=second_log and f"(PID {proc.pid})" in second_log
        assert not errors, errors
        print("PASS full process restart, refreshed startup log, old sample preserved, restored from disk without browser state")
    finally:
        stop(proc)
        page.close()


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"))
        try:
            exercise(browser,Path(tmp)/"fresh")
        finally:
            browser.close()
