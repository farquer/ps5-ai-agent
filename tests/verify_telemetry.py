"""Check the native read-only health snapshot without opening any listening sockets."""
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]

# Interpose only the interface list so error paths work on a connected workstation.
DRIVER = r"""
#include <sys/types.h>
#include <sys/socket.h>
#include <net/if.h>
#include <netinet/in.h>
#include <ifaddrs.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *mode;
static int fixture_interfaces(struct ifaddrs **out) {
  if (!strcmp(mode, "real")) return getifaddrs(out);
  if (!strcmp(mode, "failed")) return -1;
  static struct sockaddr_in local, lan;
  static struct ifaddrs first, second;
  local.sin_family = lan.sin_family = AF_INET;
  local.sin_addr.s_addr = htonl(0x7f000001);
  lan.sin_addr.s_addr = htonl(0xc0a80121);
  first.ifa_addr = (struct sockaddr *)&local;
  first.ifa_flags = IFF_UP | IFF_LOOPBACK;
  first.ifa_next = &second;
  second.ifa_addr = (struct sockaddr *)&lan;
  second.ifa_flags = !strcmp(mode, "up") ? IFF_UP : 0;
  *out = &first;
  return 0;
}
static void release_interfaces(struct ifaddrs *list) {
  if (!strcmp(mode, "real")) freeifaddrs(list);
}
#define getifaddrs fixture_interfaces
#define freeifaddrs release_interfaces
#include "telemetry.c"

int main(int argc, char **argv) {
  if (argc != 2) return 1;
  mode = argv[1];
  cJSON *result = cJSON_CreateObject();
  console_telemetry(result);
  char *json = cJSON_PrintUnformatted(result);
  puts(json);
  free(json);
  cJSON_Delete(result);
  return 0;
}
"""


def main():
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)
        driver = directory / "driver.c"
        driver.write_text(DRIVER)
        executable = directory / "snapshot"
        subprocess.run([os.environ.get("HOST_CC", "cc"), "-std=gnu11", "-D_GNU_SOURCE",
                        "-Isrc", "-I.deps/src/cJSON", driver, "src/profile.c",
                        ".deps/src/cJSON/cJSON.c", "-lm", "-o", executable], check=True, cwd=ROOT)

        def snapshot(mode, data=directory):
            env = dict(os.environ, PS5_AI_AGENT_DATA_DIR=str(data))
            return json.loads(subprocess.check_output([executable, mode], env=env))

        real = snapshot("real")
        if real["networkState"] == "ipv4":
            address = ipaddress.IPv4Address(real["lanIp"])
            assert not address.is_loopback and not address.is_unspecified and not address.is_multicast
        else:
            assert real["networkState"] in ("no-ipv4", None) and real["lanIp"] is None
        usage = os.statvfs(directory)
        assert real["totalBytes"] == usage.f_blocks * usage.f_frsize
        assert 0 <= real["freeBytes"] <= real["totalBytes"]
        assert all(real[key] is None for key in ("cpuC", "socC", "fanPercent", "model", "systemVersion", "firmware"))
        print("PASS native volume capacity, local IPv4 state and unavailable desktop sensors")

        for mode, state, ip in [("up", "ipv4", "192.168.1.33"), ("down", "no-ipv4", None),
                                ("failed", None, None)]:
            result = snapshot(mode)
            assert (result["networkState"], result["lanIp"]) == (state, ip)
        print("PASS assigned IPv4, loopback and down interface filtering, unavailable interface list")

        missing = directory / "missing"
        result = snapshot("up", missing)
        assert result["totalBytes"] is None and result["freeBytes"] is None
        assert not missing.exists() and result["networkState"] == "ipv4"
        print("PASS missing data volume yields null readings without creating files")


if __name__ == "__main__":
    main()
