"""Native diagnostics, simulated installer boundaries and mobile UI checks.

--harness-only exercises C callbacks with temporary files, without listening.
--api-only also runs the local native service but skips Chromium.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import verify_native as native


HARNESS = r"""
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "agent.h"
#include "diagnostics.h"

static int attempts, fail, nested;
static cJSON *approval, *result;
int agent_open_root(void) { return open(".", O_DIRECTORY | O_RDONLY); }
const char *agent_data_dir(void) { return "/"; }
void startup_log(const char *fmt, ...) { (void)fmt; }
const char *local_status(void) { return "ready"; }
const char *notification_language(void) { return "en"; }
int notification_error(void) { return 0; }
int lan_error_code(void) { return 0; }
lan_info_t lan_info(void) { return (lan_info_t){"disabled", "disabled", ""}; }
void console_telemetry(cJSON *out) { (void)out; }
const asset_t *asset_find(const char *name) {
  for(const asset_t *a = assets; a->name; a++) if(!strcmp(a->name, name)) return a;
  return NULL;
}
static int init(void) { return 0; }
static int install(void) {
  attempts++;
  if(nested) assert(diagnostics_request("repair", approval, result, 1) == 409);
  return fail;
}
int platform_install_launcher(void) { return launcher_install("apps/" LAUNCHER_TITLE_ID, init, install); }
int platform_retry_launcher(void) { return launcher_install_mode("apps/" LAUNCHER_TITLE_ID, init, install, 1); }

int main(void) {
  approval = cJSON_Parse("{\"approved\":true}");
  result = cJSON_CreateObject();
  diagnostics_begin();
  assert(diagnostics_request("repair", approval, result, 1) == 409);
  assert(!diagnostics_shortcut() && attempts == 1 && !strcmp(shortcut_status(), "registered"));
  diagnostics_stage(BOOT_SHORTCUT, 0);
  assert(platform_install_launcher() == LAUNCHER_CACHED && attempts == 1);
  assert(diagnostics_request("repair", approval, result, 0) == 403);
  assert(diagnostics_request("repair", result, result, 1) == 403);
  assert(attempts == 1);
  nested = 1;
  fail = -18;
  assert(diagnostics_request("repair", approval, result, 1) == 500 && attempts == 2);
  assert(!strcmp(shortcut_status(), "failed") && launcher_error() == fail);
  assert(access("launcher.registered", F_OK) != 0);
  fail = 0;
  assert(diagnostics_request("repair", approval, result, 1) == 200 && attempts == 3);
  assert(!strcmp(shortcut_status(), "registered") && !launcher_error());
  assert(platform_install_launcher() == LAUNCHER_CACHED && attempts == 3);
  cJSON_Delete(approval);
  cJSON_Delete(result);
  return 0;
}
"""


def harness(tmp):
    source, binary = tmp / "installer.c", tmp / "installer"
    source.write_text(HARNESS)
    subprocess.run([os.environ.get("HOST_CC", "cc"), "-Isrc", "-I.deps/src/cJSON",
                    "-D__PROSPERO__", '-DVERSION_TAG="test"', source,
                    "src/diagnostics.c", "src/launcher.c", "gen/assets.c",
                    ".deps/src/cJSON/cJSON.c", "-pthread", "-lm", "-o", binary],
                   cwd=native.ROOT, check=True)
    subprocess.run([binary], cwd=tmp, check=True)
    print("PASS simulated icon callbacks: startup lock, LAN denial, approval, cache, busy, failure and retry")


def request(action, data=None, **headers):
    return native.api("/api/console/diag/" + action, data, **headers)[:2]


def check_api(data):
    status, raw = request("report")
    assert status == 200, (status, raw)
    report = json.loads(raw)
    assert report["version"] == (native.ROOT / "VERSION").read_text().strip()
    assert report["local"] == "ready" and report["lan"] == report["lanMode"] == "disabled"
    assert report["platform"] == "desktop" and report["shortcut"] == "not_applicable"
    assert not report["canRetry"] and report["notificationLanguage"] == "en"
    assert report["assets"] == {"params": "embedded", "icon": "embedded"}
    assert report["errors"] == {"notification": 0, "launcher": 0, "lan": 0}
    stages = report["stages"]
    assert [s["name"] for s in stages] == ["log", "platform", "local", "lan", "shortcut"]
    log = (data / "startup.log").read_text()
    for stage in stages:
        assert stage["code"] == 0 and stage["ms"] >= 0
        assert f"Startup stage {stage['name']}: {stage['ms']} ms, code 0" in log
    assert 0 <= report["health"]["freeBytes"] <= report["health"]["totalBytes"]
    assert report["health"]["uptimeSeconds"] >= 0
    assert report["health"]["networkState"] in ("ipv4", "no-ipv4", None)
    print("PASS native startup durations match local log, service and storage checks, simulated launcher assets")

    assert report["permissions"] == {"data": "ok", "providers": "ok", "workspace": "missing", "backups": "missing"}
    assert not (data / "workspace").exists() and not (data / "backups").exists()
    (data / "providers").chmod(0o755)
    (data / "backups").symlink_to(data / "providers")
    (data / "workspace").mkdir(mode=0o700)
    status, raw = request("report", {"key": "FORBIDDEN_INPUT"})
    assert status == 200
    assert json.loads(raw)["permissions"] == {"data": "ok", "providers": "unsafe", "workspace": "ok", "backups": "unavailable"}
    assert all(s not in raw for s in ("FORBIDDEN", "lanIp", "lanUrl", "127.0.0.1", str(data), "private.txt", "startup.log"))
    (data / "backups").unlink()
    (data / "providers").chmod(0o700)
    print("PASS no probe files, private mode and symlink warnings, diagnostics omit secrets, paths, IPs and logs")
    assert request("repair")[0] == request("repair", {"approved": "true"})[0] == 403
    assert request("repair", {"approved": True, "path": "other"})[0] == 400
    assert request("repair", {"approved": True})[0] == 501
    assert request("report", Origin="https://other.invalid")[0] == 403
    assert request("unknown")[0] == 404
    assert not (data / "launcher.registered").exists()
    print("PASS explicit boolean approval, fixed target only, desktop refusal, origin binding and unknown action")
    return report


def browser_checks(report):
    from playwright.sync_api import expect, sync_playwright

    errors, repairs, api_calls = [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        page = browser.new_page(viewport={"width": 390, "height": 820}, locale="en-US")
        page.set_default_timeout(7000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda req: api_calls.append(req.url))
        # Trigger the real callback on demand without waiting 15 s per sample.
        page.add_init_script("""const schedule = window.setInterval;
          window.setInterval = (fn, ms, ...args) => {
            if (ms === 15000) window.sampleNow = fn;
            return schedule.call(window, fn, ms, ...args);
          };""")
        page.goto(native.ORIGIN)
        page.locator('nav [data-page="diagnostics"]').click()
        el = lambda name: page.locator("#" + name)
        expect(el("diagChecks")).to_contain_text("Desktop simulation")
        expect(el("diagStages")).to_contain_text("Local HTTP")
        expect(el("diagRetry")).to_be_hidden()
        expect(el("diagTrends")).to_contain_text("Unavailable")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        with page.expect_download() as event:
            el("diagExport").click()
        raw = event.value.path().read_text()
        assert event.value.suggested_filename == "ps5-ai-agent-diagnostics.json"
        assert json.loads(raw) == json.loads(el("diagJSON").text_content())
        assert "FORBIDDEN" not in raw and "lanIp" not in raw
        print("PASS mobile English diagnostics, unavailable sensors, desktop limits and sanitized JSON download")
        page.route("**/api/console/health", lambda route: route.fulfill(json={
            "cpuC": 51, "socC": 48, "uptimeSeconds": 3800, "networkState": "ipv4", "freeBytes": 1073741824}))
        page.evaluate("window.sampleNow()")
        for value in ("51 °C", "48 °C", "1 h 3 min", "Assigned", "1.00 GiB"):
            expect(el("diagTrends")).to_contain_text(value)
        expect(el("diagTrends").locator("canvas")).to_have_count(5)
        page.locator("nav button").first.click()
        count = api_calls.count(native.ORIGIN + "/api/console/health")
        page.evaluate("window.sampleNow()")
        assert api_calls.count(native.ORIGIN + "/api/console/health") == count
        print("PASS sampled temperature, free storage, uptime and IPv4 trends with polling paused off-page")
        simulated = dict(report, platform="PS5", shortcut="cached", canRetry=True)
        page.route("**/api/console/diag/report", lambda route: route.fulfill(json=simulated))

        def approve(route):
            repairs.append(route.request.post_data_json)
            simulated["shortcut"] = "registered"
            route.fulfill(json={"shortcut": "registered"})

        page.route("**/api/console/diag/repair", approve)
        page.locator('nav [data-page="settings"]').click()
        el("lang").select_option("zh")
        page.locator('nav [data-page="diagnostics"]').click()
        expect(el("diagChecks")).to_contain_text("运行环境")
        expect(el("diagAssets")).to_contain_text("有历史注册记录")
        el("diagRetry").click()
        el("diagCancel").click()
        assert not repairs
        el("diagRetry").click()
        el("diagApprove").click()
        expect(el("diagRepairStatus")).to_contain_text("注册请求成功")
        assert repairs == [{"approved": True}]
        assert not [url for url in api_calls if url.endswith(("/api/edit", "/api/models"))]
        assert not errors, errors
        print("PASS simulated PS5 Chinese UI, cancel and approve once, no automatic AI requests")
        browser.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--harness-only", action="store_true")
    parser.add_argument("--api-only", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        harness(tmp)
        if args.harness_only:
            return
        data = tmp / "FORBIDDEN_PATH"
        (data / "lan").mkdir(parents=True)
        (data / "lan/disabled").touch()
        (data / "providers").mkdir(mode=0o700)
        (data / "providers/private.txt").write_text("FORBIDDEN_SECRET")
        proc = subprocess.Popen([native.BIN], env=dict(os.environ, PS5_AI_AGENT_DATA_DIR=str(data)))
        try:
            for _ in range(120):
                if proc.poll() is not None:
                    raise AssertionError("Native server exited")
                log = data / "startup.log"
                if log.exists() and "Startup stage shortcut:" in log.read_text():
                    break
                time.sleep(.05)
            else:
                raise AssertionError("Native server startup timed out")
            with log.open("a") as out:
                out.write("FORBIDDEN_LOG\n")
            report = check_api(data)
            if not args.api_only:
                browser_checks(report)
        finally:
            proc.terminate()
            proc.wait()


if __name__ == "__main__":
    main()
