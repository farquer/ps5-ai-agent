"""Local console journey with no paired devices, account or external network."""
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
        el("browseFiles").press("Enter")
        expect(el("fMessage")).to_contain_text("/data/ps5-ai-agent/workspace/")
        sample = data/"workspace/系统配置.ini"
        original = b"title=Start\nlanguage=en\n"
        sample.write_bytes(original)
        el("fRefresh").press("Enter")
        page.locator(".f-open").press("Enter")
        expect(el("filename")).to_have_text(sample.name)
        expect(el("restore")).to_be_hidden()
        expect(el("aiOptions").locator("summary")).to_be_visible()
        el("aiOptions").locator("summary").click()
        print("PASS empty workspace guidance, offline 1080p opening by name without model or file picker")
        el("proposal").fill("title=测试\nlanguage=zh\n")
        el("skill").select_option("ps5-file-review")
        expect(el("proposal")).to_have_value(original.decode())
        expect(el("review")).to_be_hidden()
        el("skill").select_option("")
        expect(el("proposal")).to_have_value("title=测试\nlanguage=zh\n")
        el("review").press("Enter")
        expect(el("deny")).to_be_focused()
        page.keyboard.press("Enter")
        assert sample.read_bytes()==original and not (data/"backups").exists()
        el("review").press("Enter")
        el("allow").press("Enter")
        expect(el("notice")).to_contain_text("已回读")
        assert sample.read_bytes()=="title=测试\nlanguage=zh\n".encode()
        print("PASS read-only analysis preserves the editable draft, keyboard defaults to reject, approval commits a private backup")
        first_log=(data/"startup.log").read_text()
    finally:
        stop(proc)
    proc=start(data)
    try:
        page.reload()
        el("refreshTools").click()
        el("browseFiles").click()
        page.locator(".f-open").click()
        expect(el("createSample")).to_be_hidden()
        expect(el("restore")).to_be_visible()
        el("restore").press("Enter")
        expect(el("after")).to_have_text(original.decode())
        el("allow").press("Enter")
        expect(el("notice")).to_contain_text("恢复完成")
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
