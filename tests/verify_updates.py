"""Native update manager regression. Only the local HTTPS fixture supplies releases.

Run after make host with port 3010 free, Chromium, Playwright and a private IPv4
interface. Synthetic files contain an inert ELF header and no executable code.
"""
import base64
import hashlib
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import stat
import struct
import subprocess
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright
import verify_native as native
from verify_direct_ui import running_host

API = "api.github.com"
META_PATH = "/repos/farquer/ps5-ai-agent/releases/latest"
CDN = "release-assets.githubusercontent.com"
REDIRECT = (f"https://{CDN}/github-production-release-asset/1492302896/"
            "00000000-0000-0000-0000-000000000001?fixture=1")
PREFIX = "/api/console/updates/"
calls = []


def b64(data):
    return base64.b64encode(data).decode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sample(version):
    data = bytearray(1048576 + version)
    data[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", data, 16, 3, 62, 1)
    struct.pack_into("<Q", data, 32, 64)
    struct.pack_into("<HHH", data, 52, 64, 56, 2)
    for off, kind in ((64, 1), (120, 2)):
        struct.pack_into("<I", data, off, kind)
        struct.pack_into("<Q", data, off+32, 16)
    return bytes(data)


def publish(version, body=None):
    tag = f"v1.0.{version}"
    Release.content = sample(version) if body is None else body
    Release.redirect = REDIRECT
    Release.status = 200
    Release.path = "/farquer/ps5-ai-agent/releases/download/" + tag + "/ps5-ai-agent.elf"
    asset = dict(name="ps5-ai-agent.elf", state="uploaded", size=len(Release.content),
                 digest="sha256:" + sha(Release.content), browser_download_url="https://github.com" + Release.path)
    Release.metadata = dict(tag_name=tag, prerelease=False, draft=False, assets=[asset])


class Release(native.Quiet):
    def do_GET(self):
        host = self.headers["Host"]
        calls.append((host, self.path))
        assert not self.headers.get("Authorization")
        location = None
        if host == API and self.path == META_PATH:
            status, data = self.status, json.dumps(self.metadata).encode()
        elif host == "github.com" and self.path == self.__class__.path:
            status, data, location = 302, b"", self.redirect
        elif host == CDN and self.path == REDIRECT[len("https://" + CDN):]:
            status, data = 200, self.content
        else:
            status, data = 404, b""
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(data)


def api(action, status=200, **body):
    code, raw, _ = native.api(PREFIX + action, body)
    assert code == status, (action, status, code, raw[:120])
    return json.loads(raw) if status == 200 else None


def fixture_tests(data):
    initial = api("status")
    assert initial["local"] and not initial["checked"] and not initial["storageError"]
    assert initial["latest"]["tag"] == "v0.4.2" and not calls
    assert not (data / "updates").exists()
    api("check", 400, url="https://example.invalid")
    api("execute", 404)
    assert not calls
    publish(1)
    one = sample(1)
    expected = dict(sha256=sha(one))
    Release.status = 404
    api("check", 404)
    publish(1)
    latest = api("check")["latest"]
    assert latest == dict(tag="v1.0.1", size=len(one), **expected)
    for changed in ({"tag_name":"../other"}, {"tag_name":"v1.0.1-rc.1"}, {"draft":True},
                    {"prerelease":True}, {"assets":Release.metadata["assets"]*2}):
        publish(1)
        Release.metadata.update(changed)
        api("check", 502)
    for changed in ({"size":4194305}, {"size":1}, {"size":1000.5}, {"digest":None}, {"digest":"sha256:bad"},
                    {"state":"new"}, {"name":"ps5-ai-agent-linux-amd64.elf"},
                    {"browser_download_url":"https://github.com/other/repo/releases/download/v1.0.1/ps5-ai-agent.elf"}):
        publish(1)
        Release.metadata["assets"][0].update(changed)
        api("check", 502)
    assert api("status")["latest"] == latest
    print("PASS pinned fallback, no custom URL or execution, stable GitHub metadata, size and digest validation")

    publish(1)
    for redirect in (REDIRECT.replace("https:", "http:"), REDIRECT.replace(CDN, CDN+".example.invalid"),
                     REDIRECT.replace("1492302896","0"), REDIRECT.replace("0000-", "../")):
        Release.redirect = redirect
        before = len(calls)
        api("download", 502, **expected)
        assert calls[before:] == [("github.com", Release.path)]
    publish(1)
    encoded = api("download", **expected)["data"]
    assert base64.b64decode(encoded) == one
    assert calls[-1] == (CDN, REDIRECT[len("https://" + CDN):])
    Release.content = one[:-1]+b"!"
    api("download", 422, **expected)
    api("verify", 422, **expected, data=b64(Release.content))
    api("verify", 422, **expected, data="!!")
    api("stage", 403, **expected, data=encoded)
    api("stage", 422, **expected, data=b64(Release.content), approved=True)
    assert not (data/"updates").exists()
    for offset in [0, 4, 5, 7, 16, 18, 32, 52, 54, 56, 120]:
        bad = bytearray(one)
        bad[offset] = 3 if offset == 120 else 255
        if offset == 32:
            bad[32:40] = b"\xff"*8
        if offset == 56:
            bad[56:58] = b"\xff"*2
        publish(1, bytes(bad))
        api("check")
        api("download", 422, sha256=sha(bad))
    print("PASS one pinned CDN redirect, exact digest and ELF validation, no staging on malformed data or missing approval")

    publish(1)
    api("check")
    Release.status = 503
    api("check", 502)
    before = len(calls)
    api("verify", **expected, data=encoded)
    assert len(calls) == before
    directory = data/"updates"
    directory.symlink_to(data, target_is_directory=True)
    api("stage", 503, **expected, data=encoded, approved=True)
    assert api("status")["storageError"]
    directory.unlink()
    staged = api("stage", **expected, data=encoded, approved=True)
    assert staged["current"] == dict(file="a.elf",**latest) and "previous" not in staged
    assert api("stage", **expected, data=encoded, approved=True) == staged
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert stat.S_IMODE((directory/"a.elf").stat().st_mode) == 0o600
    assert (directory/"a.elf").read_bytes() == one
    assert not list(directory.glob(".stage-*"))
    publish(2)
    api("check")
    api("stage", 409, **expected, data=encoded, approved=True)
    stage_b = dict(sha256=sha(sample(2)),data=b64(sample(2)),approved=True)
    (directory/"b.elf").symlink_to(directory/"a.elf")
    api("stage", 503, **stage_b)
    (directory/"b.elf").unlink()
    assert api("status")["current"] == staged["current"]
    result = api("stage", **stage_b)
    assert result["previous"] == staged["current"] and result["current"]["tag"] == "v1.0.2"
    assert api("export", **expected)["data"] == encoded
    (directory/"a.elf").write_bytes(one[:-1]+b"!")
    api("export", 503, **expected)
    (directory/"a.elf").write_bytes(one)
    manifest = directory/"index.json"
    orig = manifest.read_bytes()
    broken = json.loads(orig)
    broken["previous"]["file"] = "../elsewhere.elf"
    manifest.write_text(json.dumps(broken))
    assert api("status")["storageError"]
    api("export", 503, **expected)
    manifest.write_bytes(orig)
    print("PASS offline verify, symlink rejection, private staging, stale approvals, retention, recheck and corrupt index rejection")


def browser_tests(browser, data, lan):
    publish(3)
    page = browser.new_page(locale="en-US", viewport={"width":390,"height":844})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("https://" + API + "/**", lambda route: route.fulfill(json=Release.metadata))
    page.goto(native.ORIGIN)
    page.get_by_role("button", name="Updates", exact=True).click()
    el = lambda name: page.locator("#update"+name)
    expect(el("Previous")).to_contain_text("v1.0.1")
    page.locator("#check").click()
    expect(el("Fetch")).to_contain_text("v1.0.3")
    el("Fetch").click()
    expect(el("Notice")).to_contain_text("SHA-256 verified")
    with page.expect_download() as event:
        el("Save").click()
    assert event.value.path().read_bytes() == sample(3)
    el("Stage").click()
    el("Cancel").click()
    assert api("status")["current"]["tag"] == "v1.0.2"
    el("File").set_input_files(dict(name="example.elf",mimeType="application/octet-stream",buffer=sample(3)[:-1]+b"!"))
    expect(el("Notice")).to_contain_text("Verification failed")
    expect(el("Stage")).not_to_be_visible()
    el("File").set_input_files(dict(name="example.elf",mimeType="application/octet-stream",buffer=sample(3)))
    expect(el("Notice")).to_contain_text("SHA-256 verified")
    el("Stage").click()
    el("Confirm").click()
    expect(el("Previous")).to_contain_text("v1.0.2")
    assert sorted(f.read_bytes() for f in (data/"updates").glob("*.elf")) == [sample(2),sample(3)]
    with page.expect_download() as event:
        el("Previous").click()
    assert event.value.path().read_bytes() == sample(2)
    assert not errors, errors
    page.close()
    print("PASS local browser verified save, rejection, explicit staging, rollback download and two-slot rotation")

    page = browser.new_page(locale="zh-CN", viewport={"width":390,"height":844})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(lan)
    page.get_by_role("button", name="更新中心", exact=True).click()
    el("Fetch").click()
    expect(el("Notice")).to_contain_text("通过核验")
    expect(el("Stage")).not_to_be_visible()
    assert page.evaluate("""async ([path,body]) => (await fetch(path,{method:'POST',
        headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).status""",
        [PREFIX+"stage",dict(approved=True,sha256=sha(sample(3)),data=b64(sample(3)))]) == 403
    assert not errors, errors
    page.close()
    print("PASS HTTP LAN Chromium verification with no WebCrypto dependency and server-side denial of staging")


def main():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        data = tmp / "data"
        cert, key = tmp/"fixture.pem", tmp/"fixture.key"
        native.HOSTS = {API,"github.com",CDN}
        native.Provider = Release
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                        "-subj","/CN=fixture","-addext","subjectAltName="+",".join("DNS:"+h for h in native.HOSTS),
                        "-keyout",str(key),"-out",str(cert)], check=True, capture_output=True)
        with ThreadingHTTPServer(("127.0.0.1",0),native.Proxy) as proxy:
            native.PROXY = proxy
            proxy.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            proxy.tls.load_cert_chain(cert,key)
            threading.Thread(target=proxy.serve_forever,daemon=True).start()
            try:
                with running_host(tmp,data,cert):
                    fixture_tests(data)
                with running_host(tmp,data,cert) as origin, sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),
                                                 args=["--no-proxy-server"])
                    try:
                        browser_tests(browser,data,origin)
                    finally:
                        browser.close()
            finally:
                proxy.shutdown()


if __name__ == "__main__":
    main()
