"""Network-free Chromium check for the embedded Tencent SDK and WorkBuddy adapter.

All pages, app configuration, OAuth navigation and cloud responses are served by
Playwright route interception. No sockets bind 3010. No real session is used.
"""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://192.0.2.10:3010"
ROOT = ORIGIN + "/"
APP = "https://demo.workbuddy.link"
RELAY = "https://api.workbuddy.cn/v2/as/genie-baas/oauth"
CONFIG = dict(endpoint=APP, publishableKey="wbpk_DEMO_FIXTURE",
              oauthRelayBaseUrl=RELAY, redirectTo=ROOT)
HTML = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="referrer" content="no-referrer"><title>WorkBuddy fixture</title>
<script src="/workbuddy-sdk.js"></script><script src="/workbuddy.js"></script>
<button onclick="PS5WorkBuddy.signIn()">Connect</button></html>"""


def check(browser):
    context = browser.new_context(service_workers="block", viewport={"width": 390, "height": 844})
    page = context.new_page()
    errors, unexpected, cloud, pkce = [], [], [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    callback = "?provider=workbuddy&error=access_denied"
    config = {}
    fixture = []

    def intercept(route):
        req = route.request
        addr = urlsplit(req.url)
        if addr.netloc == urlsplit(ORIGIN).netloc:
            if addr.path == "/":
                return route.fulfill(content_type="text/html", body=HTML)
            if addr.path in ["/workbuddy.js", "/workbuddy-sdk.js"]:
                return route.fulfill(content_type="application/javascript", path=WEB / addr.path[1:])
            if addr.path == "/api/workbuddy/config":
                assert req.method == "POST" and req.post_data_json == {}
                assert req.headers.get("origin") == ORIGIN
                return route.fulfill(json=config)
        if req.url.startswith(RELAY + "/authorize?"):
            params = parse_qs(addr.query)
            assert params["provider"] == ["workbuddy"] and params["callback_url"] == [ROOT]
            assert params["code_challenge_method"] == ["S256"]
            assert len(params["code_challenge"][0]) == 43
            assert "referer" not in req.headers
            pkce.append(params["code_challenge"][0])
            return route.fulfill(content_type="text/html", body="<script>location.replace(" + json.dumps(ROOT + callback) + ")</script>")
        if req.url.startswith(APP + "/"):
            headers = {"Access-Control-Allow-Origin": ORIGIN,
                       "Access-Control-Allow-Headers": "*",
                       "Access-Control-Allow-Methods": "GET, POST, OPTIONS"}
            if req.method == "OPTIONS":
                return route.fulfill(status=204, headers=headers)
            assert "referer" not in req.headers
            cloud.append(req.method)
            assert fixture, "No cloud call expected"
            payload = fixture.pop(0)
            if isinstance(payload, str):
                return route.fulfill(headers=headers, body=payload, content_type="text/event-stream")
            return route.fulfill(headers=headers, json=payload)
        unexpected.append(addr.netloc)
        return route.abort()

    context.route("**/*", intercept)
    try:
        page.goto(ROOT)
        page.evaluate("() => PS5WorkBuddy.ready")
        assert not page.evaluate("() => PS5WorkBuddy.enabled")
        assert not page.evaluate("() => PS5WorkBuddy.available")
        assert not cloud
        print("PASS HTTPS blank application config stays disabled without a cloud request")

        config = CONFIG
        page.reload()
        assert page.evaluate("() => PS5WorkBuddy.status()") == {"configured": False}
        assert page.evaluate("() => PS5WorkBuddy.available")
        assert not cloud
        print("PASS official browser SDK enabled on a matching HTTPS origin without a session")

        def connect():
            previous = len(pkce)
            with page.expect_navigation(url=lambda link: link.startswith(ROOT), wait_until="load", timeout=6000):
                page.get_by_role("button", name="Connect").click()
            page.evaluate("() => PS5WorkBuddy.ready")
            assert len(pkce) == previous + 1

        connect()
        assert page.url == ROOT
        assert page.evaluate("() => PS5WorkBuddy.status().catch(e => e.message)").startswith("WorkBuddy sign-in")
        assert not cloud
        print("PASS official same-tab S256 sign-in, simulated denial and callback URL cleanup")

        callback = "?provider=workbuddy&code=fixture&state=relay-fixture"
        test_user = dict(sub="fixture", name="Test User")
        fixture.extend([{**test_user, "access_token": "offline", "refresh_token": "offline-refresh",
                         "expires_in": 3600}, test_user, test_user])
        connect()
        assert pkce[-1] != pkce[-2]
        assert page.url == ROOT
        assert page.evaluate("() => PS5WorkBuddy.status()") == {"configured": True}
        assert not fixture and cloud == ["POST", "GET", "GET"]
        print("PASS official SDK callback and identity re-check using simulated cloud responses")

        fixture.extend([test_user, {"object": "list", "data": [{"id": "demo", "enabled": True}]}])
        assert page.evaluate("() => PS5WorkBuddy.request('models')") == ["demo"]
        print("PASS official model list parser returns the simulated account catalog")

        def stream(finish):
            chunks = []
            for text, reason in [("start", None), ("!", finish)]:
                delta = dict(content=text)
                chunk = dict(id="fixture", object="chat.completion.chunk", created=123, model="demo",
                             choices=[dict(index=0, finish_reason=reason, delta=delta)])
                chunks.append("data: " + json.dumps(chunk) + "\n\n")
            return "".join(chunks) + "data: [DONE]\n\n"

        edit = """() => PS5WorkBuddy.request('edit', {
            model:'demo', instruction:'Translate', content:'Start'
        }).catch(e => e.message)"""
        fixture.extend([test_user, stream("stop")])
        assert page.evaluate(edit) == {"text": "start!"}
        fixture.extend([test_user, stream(None)])
        assert page.evaluate(edit).startswith("Incomplete model output")
        assert not fixture and not unexpected and not errors, (unexpected, errors)
        print("PASS official stream parser returns complete text and discards unfinished SSE")
        fixture.append({})
        page.evaluate("() => PS5WorkBuddy.signOut()")
        page.reload()
        assert page.evaluate("() => PS5WorkBuddy.status()") == {"configured": False}
        assert not fixture and not unexpected and not errors, (unexpected, errors)
        print("PASS official SDK sign-out clears the browser session after reload")
    finally:
        context.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
        try:
            check(chromium)
        finally:
            chromium.close()
