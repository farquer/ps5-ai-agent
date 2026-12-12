"""Opt-in live release check. Run after make host, with port 3010 free.

Only the C client contacts GitHub. The downloaded ELF stays in an isolated
temporary data directory. No external account, installer or execution.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time

import verify_native as native


def update(action, **payload):
    code, response, _ = native.api("/api/console/updates/" + action, payload)
    if code != 200:
        raise RuntimeError(f"{action} returned {code} {response[:120]}")
    return json.loads(response)


def wait_for_own_server(proc, data):
    for _ in range(100):
        if proc.poll() is not None:
            raise RuntimeError("Host process exited during startup")
        log = data / "startup.log"
        if log.exists() and 'LAN disabled by lan/disabled' in log.read_text():
            break
        time.sleep(0.05)
    text = log.read_text()
    assert f"(PID {proc.pid})" in text and "Local HTTP listening on 127.0.0.1:3010" in text, text
    code, body, _ = native.api("/api/status", method="GET", body=b"")
    status = json.loads(body)
    assert code == 200 and status["service"] == "ps5-ai-agent"
    assert status["version"] == (native.ROOT / "VERSION").read_text().strip()
    assert status["local"] == "ready" and status["lan"] == "disabled"


def compare(data):
    checked = update("check")
    assert checked["checked"] and checked["local"] and not checked["storageError"]
    latest = checked["latest"]
    print(latest, flush=True)
    digest = latest["sha256"]
    encoded = update("download", sha256=digest)["data"]
    body = base64.b64decode(encoded, validate=True)
    assert len(body) == latest["size"] and hashlib.sha256(body).hexdigest() == digest
    source = dict(sha256=digest, data=encoded)
    update("verify", **source)  # HTTP 200, metadata is returned by status.
    assert update("status")["latest"] == latest
    assert not (data / "updates").exists()
    staged = update("stage", **source, approved=True)["current"]
    assert staged == dict(latest, file="a.elf")
    assert (data / "updates" / "a.elf").read_bytes() == body
    assert update("export", sha256=digest)["data"] == encoded
    print("PASS live GitHub latest metadata, download, sha256, verify and temporary staging. No execution.")


def main():
    if not __debug__:
        raise SystemExit("Tests require Python assertions")
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", 3010))
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        (data / "lan").mkdir(mode=0o700)
        (data / "lan" / "disabled").touch(mode=0o600)
        env = dict(os.environ, PS5_AI_AGENT_DATA_DIR=tmp, PS5_AI_AGENT_TEST_MOUNTS=tmp)
        proc = subprocess.Popen([native.BIN], env=env, stdout=subprocess.DEVNULL)
        try:
            wait_for_own_server(proc, data)
            compare(data)
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    main()
