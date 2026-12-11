"""Check certificate pairing and LAN origin isolation on the native host build."""
import http.client
import json
import os
import pathlib
import socket
import ssl
import subprocess
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]


def make_pair(directory, password):
    # OpenSSL otherwise prefers the caller's interactive terminal over the fixture.
    return subprocess.run([ROOT / "scripts/pair-lan.sh", ip, directory],
                          input=(password + "\n").encode() * 2,
                          start_new_session=True, capture_output=True)


def verify_pair(directory):
    lan = directory / "lan"
    browser = directory / "browser"
    assert (lan / "address").read_text().strip() == ip
    assert (lan / "server-key.pem").stat().st_mode & 0o777 == 0o600
    assert (browser / "client.p12").stat().st_mode & 0o777 == 0o600
    pem = (browser / "server-ca.pem").read_text()
    assert ssl.PEM_cert_to_DER_cert(pem) == (browser / "server-ca.cer").read_bytes()
    subprocess.run(["openssl", "verify", "-purpose", "sslserver", "-verify_ip", ip,
                    "-CAfile", browser / "server-ca.pem", lan / "server.pem"], check=True)
    public_key = subprocess.check_output(["openssl", "pkey", "-pubout", "-in", lan / "server-key.pem"])
    cert_key = subprocess.check_output(["openssl", "x509", "-pubkey", "-noout", "-in", lan / "server.pem"])
    assert public_key == cert_key
    assert subprocess.run(["openssl", "pkcs12", "-in", browser / "client.p12", "-noout",
                           "-passin", "pass:"], capture_output=True).returncode != 0


def verify_startup_error(data, expected):
    with subprocess.Popen([ROOT / "dist/ps5-ai-agent-host"], env=dict(os.environ, PS5_AI_AGENT_DATA_DIR=str(data)),
                          stdout=subprocess.DEVNULL) as proc:
        try:
            for _ in range(100):
                local = http.client.HTTPConnection("127.0.0.1", 3010, timeout=2)
                try:
                    local.request("GET", "/api/status")
                    info = json.load(local.getresponse())
                    if info["lan"] != "starting":
                        assert info["lan"] == expected and info["local"] == "ready" and not info["lanUrl"], info
                        local.request("GET", "/")
                        assert local.getresponse().status == 200
                        print("PASS LAN", expected, "keeps local homepage available")
                        return
                except ConnectionRefusedError:
                    pass
                finally:
                    local.close()
                time.sleep(.05)
            raise AssertionError("LAN diagnosis not available")
        finally:
            proc.terminate()


# Use the actual interface address when the host has one.
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
    udp.connect(("192.0.2.1", 9))
    ip = udp.getsockname()[0]
origin = f"https://{ip}:3010"

with tempfile.TemporaryDirectory() as tmp:
    data = pathlib.Path(tmp, "project")
    assert make_pair(data, "").returncode != 0
    assert not data.exists()
    make_pair(data, "fixture-password").check_returncode()
    verify_pair(data)
    pem = pathlib.Path(tmp, "client.pem")
    subprocess.run(["openssl", "pkcs12", "-in", data/"browser/client.p12", "-nodes", "-out", pem,
                    "-passin", "pass:fixture-password"], check=True)
    subprocess.run(["openssl", "verify", "-purpose", "sslclient", "-CAfile",
                    data / "lan/clients-ca.pem", pem], check=True)
    print("PASS pairing password, file modes, matching PEM/DER roots, IP SAN, server key and client identity")
    # File Manager v1.16 uploads and copies files with 0777 permissions.
    key = data / "lan/server-key.pem"
    key.chmod(0o777)
    verify_startup_error(data, "key_permissions")
    assert "server-key.pem mode 0777" in (data / "startup.log").read_text()
    key.chmod(0o600)
    address = data / "lan/address"
    address.write_text("192.0.2.77\n" if ip != "192.0.2.77" else "192.0.2.78\n")
    verify_startup_error(data, "certificate_ip_mismatch")
    address.write_text(ip + "\n")
    other = pathlib.Path(tmp, "other")
    make_pair(other, "other-password").check_returncode()
    cert = data / "lan/server.pem"
    saved = cert.read_bytes()
    cert.write_bytes((other / "lan/server.pem").read_bytes())
    verify_startup_error(data, "key_mismatch")
    cert.write_bytes(saved)
    ca = data / "lan/clients-ca.pem"
    ca.rename(data / "saved.pem")
    verify_startup_error(data, "client_ca_invalid")
    (data / "saved.pem").rename(ca)
    # Exercise independent listeners on the same port.
    blocker = socket.socket()
    blocker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    blocker.bind(("127.0.0.1", 3010))
    blocker.listen()
    proc = subprocess.Popen([ROOT/"dist/ps5-ai-agent-host"], env=dict(os.environ, PS5_AI_AGENT_DATA_DIR=str(data)))
    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError("service exited during startup")
            try:
                socket.create_connection((ip, 3010), timeout=.1).close()
                break
            except OSError:
                time.sleep(.05)
        trust = ssl.create_default_context(cafile=str(data/"browser/server-ca.pem"))
        def request(method, path, body=None, **headers):
            conn = http.client.HTTPSConnection(ip, 3010, timeout=5, context=trust)
            try:
                conn.request(method, path, body, headers)
                res = conn.getresponse()
                return res.status, res.read()
            finally:
                conn.close()
        try:
            request("GET", "/")
        except (ssl.SSLError, http.client.RemoteDisconnected, ConnectionResetError):
            pass
        else:
            raise AssertionError("unpaired client accepted")
        # Even a valid client certificate is rejected when signed by another CA.
        unknown = pathlib.Path(tmp, "unknown.pem")
        subprocess.run(["openssl","pkcs12","-in",other/"browser/client.p12","-nodes","-out",unknown,
                        "-passin","pass:other-password"],check=True)
        trust.load_cert_chain(unknown)
        try:
            request("GET", "/")
        except (ssl.SSLError, http.client.RemoteDisconnected, ConnectionResetError):
            pass
        else:
            raise AssertionError("untrusted client accepted")
        trust = ssl.create_default_context(cadata=(data/"browser/server-ca.cer").read_bytes())
        trust.load_cert_chain(pem)
        for path in ["/", "/app.js", "/style.css"]:
            assert request("GET", path) == (200, (ROOT/"web"/("index.html" if path == "/" else path[1:])).read_bytes())
        status, raw = request("GET", "/api/status")
        info = json.loads(raw)
        assert status == 200 and info["platform"] == "Desktop C" and info["service"] == "ps5-ai-agent"
        assert info["local"] == "retrying" and info["lan"] == "ready" and info["lanUrl"] == origin
        blocker.close()
        print("PASS paired listener serves 3010 while local port is occupied")
        assert request("GET", "/missing")[0] == 404
        headers = {"Origin": origin, "Content-Type": "application/json"}
        for script in ("workbuddy.js", "workbuddy-sdk.js"):
            assert request("GET", "/" + script) == (200,(ROOT/"web"/script).read_bytes())
        def public_config(**kw):
            return request("POST","/api/workbuddy/config","{}",**(headers | kw))
        assert public_config()[0]==200 and json.loads(public_config()[1])=={}
        app_config = dict(endpoint="https://demo.workbuddy.link", publishableKey="wbpk_DEMO_FIXTURE",
                          oauthRelayBaseUrl="https://api.workbuddy.cn/v2/as/genie-baas/oauth",
                          redirectTo=origin+"/")
        settings = data/"workbuddy.json"
        settings.write_text(json.dumps(app_config))
        settings.chmod(0o644)
        assert json.loads(public_config()[1])==app_config
        assert public_config(Origin="https://elsewhere.invalid")[0]==403
        assert request("GET","/workbuddy.json")[0]==404
        settings.chmod(0o777)
        assert public_config()[0]==422
        settings.chmod(0o600)
        for invalid in [dict(app_config,clientSecret="invalidSECRET"),dict(app_config,redirectTo=origin+"/wrong"),
                        dict(app_config,redirectTo="https://127.0.0.1:3010/"),dict(app_config,endpoint="http://example.org")]:
            settings.write_text(json.dumps(invalid))
            code, msg = public_config()
            assert code==422 and b"invalidSECRET" not in msg
        settings.unlink()
        settings.symlink_to(data/"lan"/"server-key.pem")
        assert public_config()[0]==422
        settings.unlink()
        print("PASS paired WorkBuddy public configuration, exact return origin, no unexpected fields, loose permissions or links")
        body = json.dumps({"provider":"DeepSeek","key":"test-fixture","model":"example"})
        assert request("POST", "/api/profile/save", body, **headers)[0] == 200
        workspace = data/"workspace"
        assert request("POST", "/api/console/inventory", "{}", **headers)[0] == 200
        (workspace/"test.ini").write_text("language=en")
        target = {"scope":"workspace","path":"test.ini"}
        status, raw = request("POST", "/api/console/read", json.dumps(target), **headers)
        assert status == 200
        proposal = "language=zh\n" + "# 中文配置\n" * 4096
        payload = json.dumps(dict(target, revision=json.loads(raw)["revision"], text=proposal, approved=True),
                             ensure_ascii=False).encode()
        status, raw = request("POST", "/api/console/write", payload, **headers)
        assert len(payload) > 16384 and len(raw) > 16384
        assert status == 200 and json.loads(raw)["text"] == proposal
        assert (workspace/"test.ini").read_text() == proposal
        print("PASS authenticated UI resources, status, 404 and multi-record HTTPS write/readback")
        updated = json.loads(raw)
        assert updated["backup"]["text"] == "language=en"
        rollback = dict(target,revision=updated["revision"],backupRevision=updated["backup"]["revision"],approved=True)
        status, raw = request("POST","/api/console/restore",json.dumps(rollback),**headers)
        assert status == 200 and json.loads(raw)["backup"]["text"] == proposal
        assert (workspace/"test.ini").read_text() == "language=en"
        assert request("POST","/api/console/restore",json.dumps(rollback),**headers)[0]==409
        print("PASS paired restore, multi-record backup response and stale request rejection")
        for invalid in [{"Origin":"https://example.org"}, {"Host":"localhost:3010"}]:
            assert request("POST", "/api/profile/status", body, **(headers | invalid))[0] == 403
        for _ in range(100):
            if json.loads(request("GET", "/api/status")[1])["local"] == "ready":
                break
            time.sleep(.1)
        local = http.client.HTTPConnection("127.0.0.1", 3010, timeout=5)
        local.request("GET","/api/status")
        status = local.getresponse()
        assert status.status == 200 and json.load(status)["platform"] == "Desktop C"
        local.request("POST","/api/profile/status",body,headers)
        denied = local.getresponse()
        assert denied.status == 403
        denied.read()
        local.request("POST","/api/workbuddy/config","{}",dict(headers,Origin="http://127.0.0.1:3010"))
        assert local.getresponse().status == 403
        local.close()
        print("PASS native LAN pairing, TLS server identity, client authentication, UI, backend status, profile save, Host and Origin isolation")
    finally:
        blocker.close()
        proc.terminate()
        proc.wait()
