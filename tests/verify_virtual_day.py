"""Replay a day of 15-second status polls and 48 half-hour write grants.

Run python3 tests/verify_virtual_day.py after make host, with TCP 3010 free.
Only the policy monotonic clock advances virtually. All requests and writes
run through the Linux host. This tests authorization timing and request volume,
not 24 hours of process uptime. Use verify_endurance.py --soak-seconds 86400
for a real-time soak.
"""
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time
from unittest.mock import patch

from verify_endurance import (LOCAL, PORT, ROOT, VERSION, connect, document, idle,
                              read_json, request, resources, running)


DAY = 86400
GRANT = 1800
INTERVAL = 15
FILE = {"scope": "workspace", "path": "virtual-day.ini"}
POLICY = "/api/console/policy/"


def build_fixture(work):
    compiler = os.environ.get("HOST_CC", "cc")
    policy = work / "policies.o"
    subprocess.run([compiler, "-Os", "-Wall", "-Wextra", "-Werror", "-std=gnu11", "-D_GNU_SOURCE",
                    "-Isrc", "-I.deps/src/cJSON", "-I.deps/host/include", f'-DVERSION_TAG="{VERSION}"',
                    '-DMBEDTLS_USER_CONFIG_FILE="mbedtls_user_config.h"', "-Dclock_gettime=simulated_time",
                    "-c", "src/policies.c", "-o", policy], cwd=ROOT, check=True)
    objects = sorted((ROOT / ".build/host").rglob("*.o"))
    objects.remove(ROOT / ".build/host/src/policies.o")
    binary = work / "virtual-day-host"
    subprocess.run([compiler, "-Wall", "-Wextra", "-Werror", "tests/virtual_day.c", policy, *objects,
                    "-L.deps/host/lib", "-lmicrohttpd", "-lmbedtls", "-lmbedx509", "-lmbedcrypto",
                    "-lpthread", "-o", binary], cwd=ROOT, check=True)
    return binary


def tick(clock, seconds):
    # The previous synchronous HTTP response has finished before every tick.
    assert os.pwrite(clock.fileno(), struct.pack("=q", seconds), 0) == 8


def check_policy(state, remaining):
    assert state["scope"] == "workspace" and state["local"] and state["readOnly"]
    assert state["access"] == "session" and not state["allowAI"]
    assert state["grantSeconds"] == remaining and state["writable"] == (remaining > 0), state


def edit(conn, original, second, allowed):
    text = f"seconds={second}\n"
    proposal = dict(FILE, approved=True, text=text, revision=document(original)["revision"])
    if allowed:
        saved = read_json(conn, "/api/console/write", proposal)
        assert saved == dict(document(text), backup=document(original))
        return text
    assert request(conn, "/api/console/write", proposal)[0] == 403, second
    assert read_json(conn, "/api/console/read", FILE)["text"] == original
    return original


def replay(proc, clock, path):
    samples = []
    original = path.read_text()
    polls = grants = expiries = 0
    approval = None
    before = idle(proc)
    start = time.monotonic()
    with connect() as conn:
        initial = read_json(conn, POLICY + "get", {})
        settings = dict(scope="workspace", directory="", readOnly=True, allowAI=False,
                        access="session", revision=initial["revision"], approved=True)
        policy = read_json(conn, POLICY + "set", settings)
        check_policy(policy, 0)
        assert policy["revision"] == initial["revision"] + 1
        for second in range(0, DAY + 1, INTERVAL):
            tick(clock, second)
            status = read_json(conn, "/api/status")
            assert status["service"] == "ps5-ai-agent" and status["version"] == VERSION
            assert status["local"] == "ready" and status["lan"] == "disabled"
            polls += 1
            age = second % GRANT
            state = read_json(conn, POLICY + "get", {})
            check_policy(state, GRANT - age if age else 0)
            assert state["revision"] == policy["revision"] + grants
            if age == 0:
                # The old grant has expired even without a manual revocation.
                if approval:
                    assert request(conn, POLICY + "grant", approval)[0] == 409
                    expiries += 1
                edit(conn, original, second, False)
                assert path.read_text() == original
                if second < DAY:
                    approval = dict(approved=True, revision=state["revision"])
                    active = read_json(conn, POLICY + "grant", approval)
                    check_policy(active, GRANT)
                    assert active["revision"] == approval["revision"] + 1
                    assert request(conn, POLICY + "grant", approval)[0] == 409
                    grants += 1
                    original = edit(conn, original, second, True)
            if age == GRANT - INTERVAL:
                tick(clock, second + INTERVAL - 1)
                # Even a fresh approval must not silently extend an active grant.
                again = dict(approved=True, revision=state["revision"])
                assert request(conn, POLICY + "grant", again)[0] == 409
                check_policy(read_json(conn, POLICY + "get", {}), 1)
                original = edit(conn, original, second + INTERVAL - 1, True)
                assert path.read_text() == original
            if second % 3600 == 0:
                samples.append(resources(proc))
    elapsed = time.monotonic() - start
    after = idle(proc, before)
    assert polls == 5761 and grants == expiries == 48 and len(samples) == 25
    peak = {key: max(item[key] for item in samples) for key in before}
    print(f"PASS simulated 24h policy clock and traffic volume in {elapsed:.2f}s real time. "
          f"{polls} status polls plus policy checks. {grants} sessions writable at 0 and 1799s, "
          f"{expiries} denials at 1800s. Duplicate grants rejected at all three boundaries. "
          f"Idle {before}, hourly sampled peak {peak}, drained {after}",
          flush=True)
    return original, approval


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions for these tests")
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind((LOCAL, PORT))
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        binary = build_fixture(work)
        data = work / "data"
        (data / "lan").mkdir(parents=True)
        (data / "lan/disabled").touch()
        (data / "workspace").mkdir()
        path = data / "workspace" / FILE["path"]
        path.write_text("seconds=initial\n")
        with (work / "clock").open("wb") as clock:
            tick(clock, 0)
            with patch.dict(os.environ, AGENT_TEST_CLOCK_FILE=clock.name), running(data, binary) as proc:
                final, expired = replay(proc, clock, path)
        with running(data), connect() as conn:
            assert request(conn, POLICY + "grant", expired)[0] == 409
            check_policy(read_json(conn, POLICY + "get", {}), 0)
            edit(conn, final, DAY + 1, False)
            assert path.read_text() == final
        print("PASS normal host restarted read-only with the last approved document intact")


if __name__ == "__main__":
    main()
