"""Exercise direct HTTP on assigned host addresses only. Run with port 3010 free."""
from contextlib import contextmanager
import http.client
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
PORT = 3010
LOCAL = "127.0.0.1"
LOCAL_ORIGIN = f"http://{LOCAL}:{PORT}"
PRIVATE = [ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def local_interfaces():
    """Read the host interface table, without DNS or a probe to a remote host."""
    interfaces = json.loads(subprocess.check_output(["ip", "-j", "-4", "addr", "show", "up"]))
    for interface in interfaces:
        if {"LOOPBACK", "POINTOPOINT"} & set(interface["flags"]):
            continue
        for addr in interface["addr_info"]:
            local = ipaddress.ip_interface(f"{addr['local']}/{addr['prefixlen']}")
            network = local.network
            if (network.prefixlen <= 30 and
                    local.ip not in (network.network_address, network.broadcast_address) and
                    any(network.subnet_of(subnet) for subnet in PRIVATE)):
                yield local


@contextmanager
def host(data):
    env = dict(os.environ, PS5_AI_AGENT_DATA_DIR=str(data))
    with subprocess.Popen([ROOT / "dist/ps5-ai-agent-host"], env=env, stdout=subprocess.DEVNULL) as proc:
        try:
            yield proc
        finally:
            proc.terminate()
            proc.wait(timeout=5)


def request(ip, path, *, method="GET", headers=None, source=None):
    source_address = (source, 0) if source else None
    conn = http.client.HTTPConnection(ip, PORT, source_address=source_address, timeout=2)
    try:
        conn.request(method, path, body=b"{}" if method == "POST" else None, headers=headers or {})
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def wait_for_lan(proc, expected, timeout=6):
    deadline = time.monotonic() + timeout
    info = None
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise AssertionError(f"Service exited during startup: {proc.returncode}")
        try:
            code, raw = request(LOCAL, "/api/status")
            assert code == 200
            info = json.loads(raw)
            assert info["service"] == "ps5-ai-agent"
            if info["local"] == "ready" and info["lan"] == expected:
                return info
        except ConnectionRefusedError:
            pass
        time.sleep(.05)
    raise AssertionError(f"Expected LAN {expected!r}, got {info!r}")


def check_direct(ip, origin):
    for path, file in [("/", "index.html"), ("/app.js", "app.js"), ("/style.css", "style.css")]:
        assert request(ip, path) == (200, (ROOT / "web" / file).read_bytes())
    code, raw = request(ip, "/api/status")
    info = json.loads(raw)
    assert code == 200 and info["service"] == "ps5-ai-agent"
    assert (info["lanMode"], info["lan"], info["lanUrl"]) == ("direct", "ready", origin), info
    assert request(ip, "/missing")[0] == 404
    print("PASS direct HTTP homepage, static assets and status without certificates, password or cookies")

    for path in ["/", "/app.js", "/api/status"]:
        for bad_host in ["example.invalid:3010", "127.0.0.1:3010", ip, f"{ip}:3011"]:
            assert request(ip, path, headers={"Host": bad_host})[0] == 403, (path, bad_host)
    headers = {"Content-Type": "application/json", "Origin": origin}
    api = "/api/console/inventory"
    code, raw = request(ip, api, method="POST", headers=headers)
    assert code == 200 and json.loads(raw)["files"] == []
    for invalid in [{"Origin": LOCAL_ORIGIN}, {"Origin": f"https://{ip}:{PORT}"},
                    {"Origin": "http://example.invalid:3010"}, {"Host": "example.invalid:3010"},
                    {"Content-Type": "text/plain"}]:
        assert request(ip, api, method="POST", headers=headers | invalid)[0] == 403, invalid
    assert request(ip, api, method="POST", headers={"Content-Type": "application/json"})[0] == 403
    assert request(LOCAL, api, method="POST", headers=headers)[0] == 403
    assert request(LOCAL, api, method="POST", headers=headers | {"Origin": LOCAL_ORIGIN})[0] == 200
    print("PASS exact direct Host and POST Origin, independent loopback API")


def observed_source(target, source):
    """Check the source as seen by the receiving socket before testing the policy."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.settimeout(2)
        listener.bind((str(target), 0))
        listener.listen(1)
        with socket.create_connection(listener.getsockname(), timeout=2,
                                      source_address=(str(source), 0)):
            peer, address = listener.accept()
            peer.close()
            return ipaddress.IPv4Address(address[0])


def check_subnet(interfaces, selected):
    candidates = [item for item in interfaces if item.ip not in selected.network]
    other = next((item for item in candidates
                  if observed_source(selected.ip, item.ip) == item.ip), None)
    if other is None:
        reason = "source rewritten by host routing" if candidates else "one local subnet"
        if os.environ.get("REQUIRE_TWO_SUBNETS"):
            raise AssertionError("Cannot verify cross-subnet isolation: " + reason)
        print(f"SKIP cross-subnet source check ({reason})")
        return
    try:
        code, _ = request(str(selected.ip), "/", source=str(other.ip))
    except (ConnectionResetError, BrokenPipeError, http.client.RemoteDisconnected):
        pass
    else:
        assert code == 403, code
    assert request(str(selected.ip), "/")[0] == 200
    print("PASS request from a second local subnet rejected, direct interface still available")


def no_listener(ip):
    try:
        with socket.create_connection((ip, PORT), timeout=1):
            raise AssertionError("Unexpected LAN listener")
    except ConnectionRefusedError:
        pass


def exercise(data):
    interfaces = list(local_interfaces())
    with host(data) as proc:
        info = wait_for_lan(proc, "ready" if interfaces else "waiting")
        assert info["lanMode"] == "direct"
        if not interfaces:
            assert not os.environ.get("REQUIRE_TWO_SUBNETS"), "Missing private test networks"
            assert not info["lanUrl"]
            print("PASS no private IPv4, waiting with local access")
            print("SKIP direct HTTP and port recovery (requires an active private IPv4)")
            return
        # The kernel's getifaddrs order need not match iproute2 on multi-NIC VMs.
        selected = next((item for item in interfaces
                         if info["lanUrl"] == f"http://{item.ip}:{PORT}"), None)
        assert selected is not None, "LAN listener must match an eligible local address"
        ip = str(selected.ip)
        origin = f"http://{ip}:{PORT}"
        assert info["lanUrl"] == origin, info
        check_direct(ip, origin)
        check_subnet(interfaces, selected)

    lan = data / "lan"
    lan.mkdir(exist_ok=True)
    disabled = lan / "disabled"
    disabled.touch()
    with host(data) as proc:
        info = wait_for_lan(proc, "disabled")
        assert info["lanMode"] == "disabled" and not info["lanUrl"]
        assert request(LOCAL, "/")[0] == 200
        no_listener(ip)
        print("PASS lan/disabled keeps only loopback active")
    disabled.unlink()
    address = lan / "address"
    address.write_text(ip + "\n")
    (lan/"server-key.pem").write_text("unused fixture")
    with host(data) as proc:
        info = wait_for_lan(proc, "ready")
        assert info["lanMode"]=="direct" and info["lanUrl"]==origin
        assert request(ip, "/")[0]==200
        print("PASS saved address and unused certificate files do not change default direct HTTP")
    (lan/"server-key.pem").unlink()
    (lan/"https").touch()
    with host(data) as proc:
        info = wait_for_lan(proc, "server_key_missing")
        assert info["lanMode"] == "paired" and not info["lanUrl"]
        assert request(LOCAL, "/")[0] == 200
        no_listener(ip)
        print("PASS incomplete paired configuration never falls back to direct HTTP")
    address.unlink()
    (lan/"https").unlink()

    with socket.socket() as blocker:
        blocker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        blocker.bind((ip, PORT))
        blocker.listen()
        with host(data) as proc:
            info = wait_for_lan(proc, "waiting")
            assert info["lanMode"] == "direct" and not info["lanUrl"]
            assert request(LOCAL, "/")[0] == 200
            blocker.close()
            info = wait_for_lan(proc, "ready", timeout=12)
            assert info["lanUrl"] == origin and info["lanMode"] == "direct"
            assert request(ip, "/")[0] == request(LOCAL, "/")[0] == 200
            print("PASS direct LAN port conflict leaves local UI available, same process recovers within 12s")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        test = Path(work) / "subnet"
        subprocess.run([os.environ.get("HOST_CC", "cc"), "-Wall", "-Wextra", "-Werror",
                        "-Isrc", "tests/subnet.c", "src/lan_network.c", "-o", test],
                       cwd=ROOT, check=True)
        subprocess.run([test], check=True)
        exercise(Path(work))
