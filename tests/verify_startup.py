"""Check startup after an occupied port or missing provider trust bundle."""
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
PORT = 3010

def wait(check):
    for _ in range(160):
        try:
            if check():
                return
        except (ConnectionError, FileNotFoundError):
            pass
        time.sleep(.05)
    raise AssertionError("timed out waiting for " + check.__name__)

def request(method, path, payload=None):
    conn = http.client.HTTPConnection(HOST, PORT, timeout=3)
    try:
        conn.request(method, path, json.dumps(payload) if payload else None,
                     {"Origin": "http://127.0.0.1:3010", "Content-Type": "application/json"})
        res = conn.getresponse()
        return res.status, res.getheader("X-PS5-AI-Agent"), res.read()
    finally:
        conn.close()

with tempfile.TemporaryDirectory() as work:
    tmp = Path(work)
    subprocess.run([os.environ.get("HOST_CC","cc"), "-Isrc", "-I.deps/src/cJSON", "tests/launcher_retry.c",
                    "src/launcher.c", "gen/assets.c", ".deps/src/cJSON/cJSON.c",
                    "-o",tmp/"retry"], cwd=ROOT,check=True)
    subprocess.run([tmp/"retry"],cwd=tmp,check=True)
    log = tmp/"data"/"startup.log"
    log.parent.mkdir()
    (log.parent/"lan").mkdir()
    (log.parent/"lan/disabled").touch()
    previous = tmp/"old.log"
    previous.write_text("previous start")
    log.symlink_to(previous)
    with socket.socket() as blocker:
        blocker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        blocker.bind((HOST,PORT))
        blocker.listen()
        proc = subprocess.Popen([ROOT/"dist/ps5-ai-agent-host"], env=dict(os.environ,
                                PS5_AI_AGENT_DATA_DIR=str(tmp/"data"), SSL_CERT_FILE=str(tmp/"absent")))
        try:
            wait(lambda: "LAN disabled" in log.read_text())
            assert not log.is_symlink() and previous.read_text() == "previous start"
            assert log.stat().st_mode & 0o777 == 0o600
            startup = log.read_text()
            build = (ROOT/"VERSION").read_text().strip()
            assert startup.startswith(f"PS5 AI Agent {build} (PID {proc.pid})\n")
            assert "Cannot start HTTP" in startup and proc.poll() is None
            assert "Deferring Media shortcut" in startup and "Checking Media shortcut" not in startup
            print("PASS no shortcut is written while an unrelated service holds loopback")
            blocker.close()
            wait(lambda: "Startup stage shortcut:" in log.read_text())
            current = log.read_text()
            assert current.index("Local HTTP listening") < current.index("Checking Media shortcut")
            assert current.count("Checking Media shortcut") == 1
            wait(lambda: request("GET","/api/status")[0] == 200)
            status, version, raw = request("GET","/api/status")
            info = json.loads(raw)
            assert status == 200 and info["service"] == "ps5-ai-agent" and version == info["version"]
            assert info["shortcut"] == "not_applicable" and info["lan"] == "disabled"
            status, _, raw = request("POST", "/api/console/diag/report", {"check": True})
            report = json.loads(raw)
            assert status == 200 and report["local"] == "ready"
            first = next(step for step in report["stages"] if step["name"] == "local")
            assert first["code"] != 0 and first["ms"] >= 0
            print("PASS recovered local service preserves initial port failure code and elapsed time")
            assert request("GET","/")[0] == 200 and request("GET","/missing")[:2] == (404,version)
            assert request("POST","/api/models",{"provider":"Claude","key":"test"})[0] == 502
            assert "Provider TLS initialisation failed" in log.read_text()
            assert request("GET","/")[0] == 200
            print("PASS deferred shortcut processed once after recovery on 3010, identifiable 404, UI available after TLS failure")
        finally:
            proc.terminate()
            proc.wait()
