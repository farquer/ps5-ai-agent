"""Linux host fault tests. Run python3 tests/verify_faults.py after make host.

Requires /proc, GNU ld --wrap, OpenSSL and an unused TCP 3010. All I/O is
confined to temporary data directories and local sockets. Abrupt process death
is tested separately from write errors. This does not simulate power failure.
"""
from contextlib import contextmanager
import http.client
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import signal
import socket
import ssl
import subprocess
import tempfile
import threading
import time

from verify_endurance import (LOCAL, PORT, ROOT, connect, document, read_json, request,
                              running, wait_for_state)
from verify_native import HOSTS, KEY, PROVIDERS, Quiet


FILE = {"scope": "workspace", "path": "fault.ini"}
PREVIOUS = "value=previous\n"
ORIGINAL = "value=original\n"
PROPOSAL = "value=proposed\n"


def build_fixture(work):
    binary = work / "fault-host"
    objects = sorted((ROOT / ".build/host").rglob("*.o"))
    wrappers = ["write", "fsync", "renameat", "setsockopt", "getaddrinfo"]
    subprocess.run([os.environ.get("HOST_CC", "cc"), "-Wall", "-Wextra", "-Werror",
                    "tests/fault_io.c", *objects, *["-Wl,--wrap=" + f for f in wrappers],
                    "-L.deps/host/lib", "-lmicrohttpd", "-lmbedtls", "-lmbedx509", "-lmbedcrypto",
                    "-lpthread", "-o", binary], cwd=ROOT, check=True)
    return binary


def isolated(work, name):
    data = work / name
    (data / "lan").mkdir(parents=True)
    (data / "lan/disabled").touch()
    (data / "workspace").mkdir()
    return data


@contextmanager
def instrumented(data, binary, **settings):
    env = dict(os.environ, PS5_AI_AGENT_DATA_DIR=str(data))
    for key in ("PS5_AI_AGENT_TEST_MOUNTS", "AGENT_TEST_FOLDER", "AGENT_TEST_FAULT"):
        env.pop(key, None)
    env.update(settings)
    with subprocess.Popen([binary], env=env, stdout=subprocess.DEVNULL) as proc:
        try:
            wait_for_state(proc, "disabled")
            yield proc
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise


def pair(text, previous):
    return dict(document(text), backup=document(previous))


def edit(text, replacement):
    return dict(FILE, approved=True, revision=document(text)["revision"], text=replacement)


def disk_fault(work, binary, folder, op):
    data = isolated(work, folder + "-" + op)
    path = data / "workspace" / FILE["path"]
    path.write_text(PREVIOUS)
    # Start with a real, validated previous generation, not an empty backup slot.
    with running(data), connect() as conn:
        first = read_json(conn, "/api/console/write", edit(PREVIOUS, ORIGINAL))
        assert first == pair(ORIGINAL, PREVIOUS)

    killed = op.startswith("kill-")
    with instrumented(data, binary, AGENT_TEST_FOLDER=folder, AGENT_TEST_FAULT=op) as proc:
        with connect() as conn:
            # A read also publishes audit.json to history/. Make sure the
            # history fault hits the archive before any unrelated audit write.
            if folder != "history":
                assert read_json(conn, "/api/console/read", FILE) == first
            try:
                code, _ = request(conn, "/api/console/write", edit(ORIGINAL, PROPOSAL))
            except (http.client.RemoteDisconnected, ConnectionResetError):
                assert killed and proc.wait(timeout=5) == -signal.SIGKILL, (folder, op)
            else:
                assert not killed and code == (500 if folder == "workspace" else 503), (folder, op, code)
                assert read_json(conn, "/api/status")["local"] == "ready"

    committed = folder == "workspace" and op == "kill-rename"
    current = PROPOSAL if committed else ORIGINAL
    # The latest backup is published after rotating history and before the
    # new target. The older version must still be available in the archive.
    published = ((folder == "backups" and op == "kill-rename") or
                 (folder == "workspace" and op in ("rename", "kill-rename")))
    saved = ORIGINAL if published else PREVIOUS
    assert path.read_text() == current
    backups = list((data / "backups").glob("*.bak"))
    assert len(backups) == 1
    header = backups[0].name + "\n" + document(saved)["revision"] + "\n"
    assert backups[0].read_bytes() == (header + saved).encode()
    leftovers = list(data.glob("*/.agent-*"))
    assert killed or not leftovers, leftovers

    # Restart with unmodified host objects. Verify both public APIs and disk.
    with running(data), connect() as conn:
        assert read_json(conn, "/api/console/read", FILE) == pair(current, saved)
        older = dict(FILE, revision=document(current)["revision"],
                     backupRevision=document(PREVIOUS)["revision"])
        assert read_json(conn, "/api/console/version", older) == document(PREVIOUS)
        inventory = read_json(conn, "/api/console/inventory", {})
        assert [f["path"] for f in inventory["files"]] == [FILE["path"]]
        if not committed:
            result = read_json(conn, "/api/console/write", edit(ORIGINAL, PROPOSAL))
            assert result == pair(PROPOSAL, ORIGINAL)
        restore = dict(FILE, approved=True, revision=document(PROPOSAL)["revision"],
                       backupRevision=document(ORIGINAL)["revision"])
        result = read_json(conn, "/api/console/restore", restore)
        assert result == pair(ORIGINAL, PROPOSAL) and path.read_text() == ORIGINAL
    print(f"PASS {folder} {op}: restart, read, recovery and restore, "
          f"backup={saved.strip()}, hidden staging files after interruption={len(leftovers)}", flush=True)


CHAT = "/chat/completions"
MESSAGES = "/messages"
RESPONSES = "/responses"
OUTPUT_FAULTS = {
    CHAT: ("wrong-role", "refusal", "tool-calls", "function-call"),
    MESSAGES: ("tool-use", "unknown-part"),
    RESPONSES: ("wrong-role", "refusal", "function-call"),
}
# Exactly 1 MiB in UTF-8. The oversized case adds one byte, and still has
# fewer than 1 MiB characters, to catch byte-vs-character limit mistakes.
LIMIT_TEXT = "x" * ((1 << 20) - 3) + "好"


# A complete valid response is also used as the payload for broken HTTP
# framing. A parser must not release a draft before framing is complete.
def response_body(path, mode):
    text = "draft"
    if mode == "blank":
        text = " \t\r\n"
    elif mode in ("at-limit", "oversized"):
        text = LIMIT_TEXT + ("!" if mode == "oversized" else "")
    incomplete = mode == "incomplete"
    # Two individually valid parts must also be validated after joining.
    parts = [text[:len(text)//2], text[len(text)//2:]]
    if path.endswith(RESPONSES):
        content = [{"type": "output_text", "text": part} for part in parts]
        message = {"type": "message", "role": "assistant", "status": "completed", "content": content}
        result = {"status": "incomplete" if incomplete else "completed", "output": [message]}
        if mode == "wrong-role":
            message["role"] = "user"
        elif mode == "refusal":
            content.append({"type": "refusal", "refusal": "declined"})
        elif mode == "function-call":
            result["output"].append({"type": "function_call", "name": "fixture", "arguments": "{}"})
    elif path.endswith(MESSAGES):
        content = [{"type": "text", "text": part} for part in parts]
        if mode == "tool-use":
            content.append({"type": "tool_use", "name": "fixture", "input": {}})
        elif mode == "unknown-part":
            content.append({"type": "unknown", "text": "do not include"})
        elif mode == "healthy":
            content.insert(0, {"type": "thinking", "thinking": "do not include"})
            content.insert(1, {"type": "redacted_thinking", "data": "do not include"})
        result = {"stop_reason": "max_tokens" if incomplete else "end_turn", "content": content}
    else:
        message = dict(role="assistant", content=text, refusal=None, tool_calls=None, function_call=None)
        if mode == "wrong-role":
            message["role"] = "user"
        elif mode == "refusal":
            message["refusal"] = "declined"
        elif mode == "tool-calls":
            message["tool_calls"] = [{"type": "function", "function": {"name": "fixture"}}]
        elif mode == "function-call":
            message["function_call"] = {"name": "fixture", "arguments": "{}"}
        result = {"choices": [{"finish_reason": "length" if incomplete else "stop", "message": message}]}
    return json.dumps(result).encode()


ERRORS = {
    "timeout": b"Provider unavailable",
    "disconnect": b"Provider unavailable",
    "billing": b"Provider HTTP 402",
    "quota": b"Provider HTTP 429",
    "malformed": b"Invalid provider response",
    "trailing-data": b"Invalid provider response",
    "error-envelope": b"Invalid provider response",
    "short-body": b"Invalid provider response",
    "lost-last-chunk": b"Invalid provider response",
    "incomplete": b"Incomplete model output",
    "blank": b"Incomplete model output",
    "oversized": b"Incomplete model output",
}


class Provider(Quiet):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        mode = self.server.mode
        host = self.headers.get("Host")
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        claude = host == "api.anthropic.com"
        actual = self.headers.get("x-api-key" if claude else "Authorization")
        authorized = actual == (KEY if claude else "Bearer " + KEY)
        self.server.seen.append((host, self.path, data["model"], authorized, mode))
        self.close_connection = True
        if mode == "timeout":
            self.server.release.wait(5)
            return
        if mode == "disconnect":
            return
        status = {"billing": 402, "quota": 429}.get(mode, 200)
        body = response_body(self.path, mode)
        if status != 200:
            body = json.dumps({"error": {"code": mode, "message": KEY}}).encode()
        elif mode == "malformed":
            body = b'{"invalid":'
        elif mode == "trailing-data":
            body += b" extra"
        elif mode == "error-envelope":
            body = json.dumps(dict(json.loads(body), error={"message": KEY})).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if mode == "lost-last-chunk":
            self.send_header("Transfer-Encoding", "chunked")
            body = b"%x\r\n%s\r\n" % (len(body), body)
        else:
            self.send_header("Content-Length", str(len(body) + int(mode == "short-body")))
        self.end_headers()
        self.wfile.write(body)


class LocalProxy(Quiet):
    def do_CONNECT(self):
        if self.path not in {host + ":443" for host in HOSTS}:
            self.send_error(403)
            return
        self.send_response(200)
        self.end_headers()
        with self.server.tls.wrap_socket(self.connection, server_side=True) as tls:
            Provider(tls, self.client_address, self.server)


def check_provider(proxy, name, host, prefix, endpoint):
    model = "fixture-codex" if endpoint == RESPONSES else "fixture"
    payload = dict(provider=name, model=model, key=KEY, instruction="translate", content="original")
    errors = ERRORS | dict.fromkeys(OUTPUT_FAULTS[endpoint], b"Incomplete model output")
    for mode in (*errors, "at-limit", "healthy"):
        proxy.mode = mode
        proxy.seen = []
        proxy.release = threading.Event()
        with connect() as conn:
            start = time.monotonic()
            try:
                code, raw = request(conn, "/api/edit", payload)
            finally:
                proxy.release.set()
            assert proxy.seen == [(host, prefix + endpoint, model, True, mode)], (name, mode)
            assert KEY.encode() not in raw
            if mode in ("at-limit", "healthy"):
                expected = LIMIT_TEXT if mode == "at-limit" else "draft"
                assert code == 200 and json.loads(raw) == {"text": expected}, (name, endpoint, mode)
            else:
                assert code == 502 and raw.strip() == errors[mode], (name, endpoint, mode, code)
                if mode == "timeout":
                    assert .4 <= time.monotonic() - start < 5
            assert read_json(conn, "/api/status")["local"] == "ready"
    print(f"PASS {name} {endpoint}: {', '.join(errors)}, 1 MiB accepted, healthy recovery", flush=True)
    return len(errors)


def provider_faults(work, binary):
    data = isolated(work, "providers")
    cert, key = work / "fixture.pem", work / "fixture.key"
    san = ",".join("DNS:" + host for host in sorted(HOSTS))
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=fixture", "-addext", "subjectAltName=" + san,
                    "-addext", "basicConstraints=critical,CA:TRUE",
                    "-keyout", key, "-out", cert], check=True, capture_output=True)
    with ThreadingHTTPServer((LOCAL, 0), LocalProxy) as proxy:
        proxy.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        proxy.tls.load_cert_chain(cert, key)
        worker = threading.Thread(target=proxy.serve_forever, daemon=True)
        worker.start()
        try:
            url = f"http://{LOCAL}:{proxy.server_port}"
            with instrumented(data, binary, HTTPS_PROXY=url, https_proxy=url, SSL_CERT_FILE=str(cert)):
                assert len(PROVIDERS) >= 9
                faults = groups = 0
                for name, (host, prefix) in PROVIDERS.items():
                    endpoints = (MESSAGES,) if host == "api.anthropic.com" else (CHAT,)
                    if host == "api.openai.com":
                        endpoints = (CHAT, RESPONSES)
                    for endpoint in endpoints:
                        faults += check_provider(proxy, name, host, prefix, endpoint)
                        groups += 1
                assert not any((data / "workspace").iterdir())
                assert not list((data / "providers").glob("*.json"))
        finally:
            proxy.shutdown()
            worker.join()
    print(f"PASS {len(PROVIDERS)} providers, {groups} endpoint groups, {faults} local HTTPS faults, "
          f"{groups} size boundaries and {groups} recoveries")


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions for these tests")
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind((LOCAL, PORT))
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory).resolve()
        binary = build_fixture(work)
        for folder in ("workspace", "backups", "history"):
            for op in ("write", "fsync", "rename", "kill-write", "kill-rename"):
                disk_fault(work, binary, folder, op)
        provider_faults(work, binary)


if __name__ == "__main__":
    main()
