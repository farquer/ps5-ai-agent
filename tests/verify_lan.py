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
# Use the actual interface address when the host has one.
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
    udp.connect(("192.0.2.1", 9))
    ip = udp.getsockname()[0]
origin = f"https://{ip}:3010"

with tempfile.TemporaryDirectory() as tmp:
    data = pathlib.Path(tmp, "project")
    subprocess.run([ROOT / "scripts/pair-lan.sh", ip, data], input=b"fixture-password\nfixture-password\n",
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True)
    pem = pathlib.Path(tmp, "client.pem")
    subprocess.run(["openssl", "pkcs12", "-in", data/"browser/client.p12", "-nodes", "-out", pem,
                    "-passin", "pass:fixture-password"], check=True)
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
        other = pathlib.Path(tmp, "other")
        subprocess.run([ROOT/"scripts/pair-lan.sh", ip, other], input=b"other-password\nother-password\n",
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True)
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
        trust = ssl.create_default_context(cafile=str(data/"browser/server-ca.pem"))
        trust.load_cert_chain(pem)
        assert request("GET", "/")[0] == 200
        assert json.loads(request("GET", "/api/status")[1])["platform"] == "Desktop C"
        headers = {"Origin": origin, "Content-Type": "application/json"}
        body = json.dumps({"provider":"DeepSeek","key":"test-fixture","model":"example"})
        assert request("POST", "/api/profile/save", body, **headers)[0] == 200
        for invalid in [{"Origin":"https://example.org"}, {"Host":"localhost:3010"}]:
            assert request("POST", "/api/profile/status", body, **(headers | invalid))[0] == 403
        local = http.client.HTTPConnection("127.0.0.1", 3010)
        local.request("GET","/api/status")
        status = local.getresponse()
        assert status.status == 200 and json.load(status)["platform"] == "Desktop C"
        local.request("POST","/api/profile/status",body,headers)
        assert local.getresponse().status == 403
        local.close()
        print("PASS native LAN pairing, TLS server identity, client authentication, UI, backend status, profile save, Host and Origin isolation")
    finally:
        proc.terminate()
        proc.wait()
