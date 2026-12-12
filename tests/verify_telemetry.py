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


def console_contract(directory):
    # Only two SDK declarations are needed. The sysctl keys here are test
    # sentinels, deliberately unrelated to the console's numeric constants.
    (directory/"ps5").mkdir()
    (directory/"ps5/kernel.h").write_text("uint32_t kernel_get_fw_version(void);\n")
    (directory/"sys").mkdir()
    (directory/"sys/sysctl.h").write_text(
        "enum { CTL_KERN = 'K', KERN_BOOTTIME = 'B' };\n"
        "int sysctl(const int *, unsigned, void *, size_t *, const void *, size_t);\n")
    target = directory/"console-contract"
    subprocess.run([os.environ.get("HOST_CC", "cc"), "-std=gnu11", "-D_GNU_SOURCE",
                    "-Wall", "-Wextra", "-Werror", "-I", directory, "-Isrc", "-I.deps/src/cJSON",
                    "tests/telemetry_console.c", "src/profile.c", ".deps/src/cJSON/cJSON.c",
                    "-pthread", "-lm", "-o", target], check=True, cwd=ROOT)

    def readings(mode):
        env = dict(os.environ, PS5_AI_AGENT_DATA_DIR=str(directory))
        result = json.loads(subprocess.check_output([target, mode], env=env))
        return {key: result[key] for key in
                ("model", "firmware", "systemVersion", "cpuC", "socC", "fanPercent", "uptimeSeconds")}

    expected = dict(model="CFI-7121", firmware="13.60", systemVersion="13.40",
                    cpuC=47, socC=53, fanPercent=25, uptimeSeconds=300)
    assert readings("normal") == expected
    assert readings("bounds") == dict(expected, firmware="9.05", cpuC=0, socC=130, fanPercent=100)
    assert readings("zero") == dict(expected, fanPercent=0)
    print("PASS fixture PS5 getter signatures, 0x28 software block, distinct BCD firmware, SoC 0 and fan duty scale")
    unavailable = dict.fromkeys(expected)
    assert readings("missing") == dict(unavailable, firmware="13.60", uptimeSeconds=300)
    assert readings("no-fan") == dict(expected, fanPercent=None)
    assert readings("failed") == unavailable
    print("PASS cached lookups, missing optional exports and nonzero getter results return only available metrics")
    assert readings("bogus") == unavailable
    assert readings("empty") == dict(expected, model=None, systemVersion=None, uptimeSeconds=None)
    print("PASS invalid sensor ranges, malformed labels, invalid BCD and inconsistent boot timestamps suppressed")


def main():
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)
        console_contract(directory)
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
