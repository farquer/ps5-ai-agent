"""Linux host reliability checks. Run after make host, with TCP 3010 free.

python3 tests/verify_endurance.py
python3 tests/verify_endurance.py --soak-seconds 86400

Only the network cycle test relinks the host objects to simulate interface loss
and shorten the five-second polling delay. All clients address this machine.
The optional timed run uses the ordinary host executable and real elapsed time.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / "dist/ps5-ai-agent-host"
VERSION = (ROOT / "VERSION").read_text().strip()
LOCAL = "127.0.0.1"
PORT = 3010
CLIENTS = 10
PER_CLIENT = 1000
ROUNDS = 100
FILE = {"scope": "workspace", "path": "endurance.ini"}
HEADERS = {"Origin": f"http://{LOCAL}:{PORT}", "Content-Type": "application/json"}


def connect(ip=LOCAL):
    return closing(http.client.HTTPConnection(ip, PORT, timeout=5))


def request(connection, path, payload=None):
    if payload is None:
        connection.request("GET", path)
    else:
        connection.request("POST", path, json.dumps(payload), HEADERS)
    response = connection.getresponse()
    raw = response.read()
    assert response.getheader("X-PS5-AI-Agent") == VERSION, "Unexpected service or stale build"
    return response.status, raw


def read_json(connection, path, payload=None):
    code, raw = request(connection, path, payload)
    assert code == 200, (path, code)
    return json.loads(raw)


def wait_for_state(proc, state):
    deadline = time.monotonic() + 5
    info = None
    while time.monotonic() < deadline:
        assert proc.poll() is None, f"Host exited with code {proc.returncode}"
        try:
            with connect() as connection:
                info = read_json(connection, "/api/status")
            assert info["service"] == "ps5-ai-agent" and info["platform"] == "Desktop C"
            if info["local"] == "ready" and info["lan"] == state:
                return info
        except ConnectionRefusedError:
            pass
        time.sleep(.005)
    raise AssertionError(f"Expected LAN state {state}, got {info}")


@contextmanager
def running(data, binary=BINARY, offline=None):
    env = dict(os.environ, PS5_AI_AGENT_DATA_DIR=str(data))
    env.pop("PS5_AI_AGENT_TEST_MOUNTS", None)
    if offline:
        env["AGENT_TEST_OFFLINE"] = str(offline)
    with subprocess.Popen([binary], env=env, stdout=subprocess.DEVNULL) as proc:
        try:
            wait_for_state(proc, "waiting" if offline else "disabled")
            first_line = (data / "startup.log").read_text().splitlines()[0]
            assert first_line == f"PS5 AI Agent {VERSION} (PID {proc.pid})", first_line
            yield proc
            assert proc.poll() is None, f"Host exited with code {proc.returncode}"
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
        assert proc.returncode == -signal.SIGTERM, proc.returncode


def document(text):
    return {"text": text, "revision": hashlib.sha256(text.encode()).hexdigest()}


def conflicts(data):
    """Each process must see the previous winner and its one-generation backup."""
    workspace = data / "workspace"
    workspace.mkdir()
    path = workspace / FILE["path"]
    path.write_text("initial=1\n")
    expected = document(path.read_text())
    with ThreadPoolExecutor(max_workers=2) as clients:
        for number in range(ROUNDS):
            with running(data):
                start = threading.Barrier(2, timeout=5)

                def compete(index):
                    with connect() as connection:
                        original = read_json(connection, "/api/console/read", FILE)
                        assert original == expected, (number, "restart persistence")
                        text = f"round={number}\nclient={index}\n"
                        proposal = dict(FILE, approved=True, revision=original["revision"], text=text)
                        start.wait()
                        code, raw = request(connection, "/api/console/write", proposal)
                        if code == 200:
                            winner = document(text)
                            winner["backup"] = document(original["text"])
                            assert json.loads(raw) == winner
                            assert path.read_text() == text
                            return code, winner
                        return code, None

                results = sorted(clients.map(compete, range(2)), key=lambda item: item[0])
                assert [code for code, _ in results] == [200, 409], (number, results)
                expected = results[0][1]
    assert list(workspace.iterdir()) == [path]
    assert len(list((data / "backups").iterdir())) == 1
    print(f"PASS {ROUNDS} real process starts/exits and {ROUNDS} concurrent approvals, "
          "one committed edit and one 409 per round", flush=True)
    return expected


def resources(proc):
    assert proc.poll() is None
    root = Path("/proc") / str(proc.pid)
    status = {}
    for line in (root / "status").read_text().splitlines():
        field, _, value = line.partition(":")
        if field in ("VmRSS", "VmHWM", "Threads"):
            status[field] = int(value.split()[0])
    return {"rssKiB": status["VmRSS"], "peakKiB": status["VmHWM"],
            "threads": status["Threads"], "fds": len(list((root / "fd").iterdir()))}


def idle(proc, baseline=None):
    # Let libmicrohttpd retire connection workers after the last response.
    time.sleep(.1)
    now = resources(proc)
    if baseline:
        deadline = time.monotonic() + 3
        while now["fds"] > baseline["fds"] or now["threads"] > baseline["threads"]:
            assert time.monotonic() < deadline, ("workers did not drain", baseline, now)
            time.sleep(.05)
            now = resources(proc)
        assert now["rssKiB"] <= baseline["rssKiB"] + 32768, ("RSS grew over 32 MiB", baseline, now)
    return now


def load(proc, expected):
    before = idle(proc)
    connected = threading.Barrier(CLIENTS, timeout=10)
    page = (ROOT / "web/index.html").read_bytes()
    samples = []

    def traffic(index):
        with connect() as connection:
            assert read_json(connection, "/api/status")["local"] == "ready"
            # All clients keep an accepted, live HTTP connection at the barrier.
            assert connection.sock is not None
            connected.wait()
            for n in range(PER_CLIENT):
                operation = (n + index) % 4
                if operation == 0:
                    assert request(connection, "/") == (200, page)
                elif operation == 1:
                    assert read_json(connection, "/api/status")["version"] == VERSION
                elif operation == 2:
                    assert read_json(connection, "/api/console/read", FILE) == expected
                else:
                    inventory = read_json(connection, "/api/console/inventory", {})
                    assert [entry["path"] for entry in inventory["files"]] == [FILE["path"]]
                if index == 0 and n % 100 == 0:
                    samples.append(resources(proc))

    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=CLIENTS) as workers:
        list(workers.map(traffic, range(CLIENTS)))
    elapsed = time.monotonic() - started
    after = idle(proc, before)
    peak = {key: max(sample[key] for sample in samples) for key in before}
    print(f"PASS {CLIENTS} simultaneous clients, {CLIENTS * PER_CLIENT} HTTP requests "
          f"in {elapsed:.2f}s. Idle {before}, sampled peak {peak}, drained {after}", flush=True)


def soak(proc, expected, seconds):
    if not seconds:
        return
    before = idle(proc)
    started = time.monotonic()
    deadline = started + seconds
    next_report = started + 60
    count = 0
    while True:
        with connect() as connection:
            assert read_json(connection, "/api/status")["local"] == "ready"
            assert read_json(connection, "/api/console/read", FILE) == expected
        count += 2
        now = time.monotonic()
        if now >= next_report:
            print(f"SOAK {now - started:.1f}s, {count} requests, {idle(proc, before)}", flush=True)
            next_report = now + 60
        if now >= deadline:
            break
        time.sleep(min(5, deadline - now))
    print(f"PASS {time.monotonic() - started:.1f}s real-time soak, {count} requests, "
          f"idle {before}, drained {idle(proc, before)}", flush=True)


def network_cycles(work):
    binary = work / "network-host"
    objects = sorted((ROOT / ".build/host").rglob("*.o"))
    subprocess.run([os.environ.get("HOST_CC", "cc"), "-Wall", "-Wextra", "-Werror",
                    "tests/endurance_lan.c", *objects, "-Wl,--wrap=getifaddrs", "-Wl,--wrap=sleep",
                    "-L.deps/host/lib", "-lmicrohttpd", "-lmbedtls", "-lmbedx509", "-lmbedcrypto",
                    "-lpthread", "-o", binary], cwd=ROOT, check=True)
    offline = work / "offline"
    offline.touch()
    data = work / "network-data"
    data.mkdir()
    with running(data, binary, offline) as proc:
        before = idle(proc)
        for _ in range(ROUNDS):
            offline.unlink()
            ready = wait_for_state(proc, "ready")
            url = urlsplit(ready["lanUrl"])
            assert ready["lanMode"] == "direct" and url.scheme == "http" and url.port == PORT
            # A local bind verifies the target belongs to this machine.
            with socket.socket() as probe:
                probe.bind((url.hostname, 0))
            with connect(url.hostname) as connection:
                assert read_json(connection, "/api/status")["lanUrl"] == ready["lanUrl"]
            offline.touch()
            assert not wait_for_state(proc, "waiting")["lanUrl"]
            # The URL is withdrawn just before MHD finishes closing its socket.
            deadline = time.monotonic() + 2
            while True:
                try:
                    with socket.create_connection((url.hostname, PORT), timeout=1):
                        assert time.monotonic() < deadline, "Old listener still open"
                except ConnectionRefusedError:
                    break
                time.sleep(.01)
        after = idle(proc, before)
        print(f"PASS {ROUNDS} simulated network reconnect/disconnect cycles with real local HTTP "
              f"bind and release. Idle {before}, drained {after}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--soak-seconds", type=int, default=0, help="additional real-time host soak")
    options = parser.parse_args()
    if not __debug__ or options.soak_seconds < 0:
        parser.error("Enable Python assertions and choose a nonnegative duration")
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind((LOCAL, PORT))
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        data = work / "local-data"
        (data / "lan").mkdir(parents=True)
        (data / "lan/disabled").touch()
        expected = conflicts(data)
        with running(data) as proc:
            with connect() as connection:
                assert read_json(connection, "/api/console/read", FILE) == expected
            load(proc, expected)
            soak(proc, expected, options.soak_seconds)
        network_cycles(work)


if __name__ == "__main__":
    main()
