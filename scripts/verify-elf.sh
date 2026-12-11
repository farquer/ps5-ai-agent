#!/usr/bin/env bash
# Static checks for the PS5 payload: ELF class, machine, OS ABI, PIE type,
# SCE stub dependencies, embedded assets, and a SHA-256 sidecar file.
set -euo pipefail

elf="${1:?usage: verify-elf.sh path/to/ps5-ai-agent.elf}"
fail() { echo "FAIL $*" >&2; exit 1; }
pass() { echo "PASS $*"; }

[[ -s "${elf}" ]] || fail "missing ${elf}"
python3 - "${elf}" <<'PY' || exit 1
import struct, sys
data = open(sys.argv[1], "rb").read()
def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        sys.exit(1)
check("ELF magic", data[:4] == b"\x7fELF")
check("64-bit little endian", data[4] == 2 and data[5] == 1)
# clang 18 emits ELFOSABI_NONE for the PS5 target, clang 20+ emits ELFOSABI_FREEBSD.
check("OS ABI SYSV (0) or FreeBSD (9)", data[7] in (0, 9))
etype, machine = struct.unpack_from("<HH", data, 16)
check("type ET_DYN (PIE payload)", etype == 3)
check("machine x86-64", machine == 62)
phoff, = struct.unpack_from("<Q", data, 32)
phentsize, phnum = struct.unpack_from("<HH", data, 54)
types = [struct.unpack_from("<I", data, phoff + i * phentsize)[0] for i in range(phnum)]
check("has PT_DYNAMIC", 2 in types)
check("no PT_INTERP", 3 not in types)
for marker in [b"PS5 AI Agent", b"api.anthropic.com", b"open.bigmodel.cn", b"BEGIN CERTIFICATE",
               b"name: ps5-app-localization", b"<!doctype html>", b"/data/homebrew/ps5-ai-agent",
               b'"titleId": "AIAG03010"', b"/user/app/AIAG03010"]:
    check("embeds " + marker.decode(), marker in data)
check("embeds launcher icon", b"\x89PNG\r\n\x1a\n" in data)
check("no host-only proxy support", b"HTTPS_PROXY" not in data and b"SSL_CERT_FILE" not in data)
PY

needed="$(python3 - "${elf}" <<'PY'
import struct, sys
d = open(sys.argv[1], "rb").read()
shoff, = struct.unpack_from("<Q", d, 40)
shentsize, shnum = struct.unpack_from("<HH", d, 58)
secs = [struct.unpack_from("<IIQQQQIIQQ", d, shoff + i * shentsize) for i in range(shnum)]
for s in secs:
    if s[1] == 6:  # SHT_DYNAMIC
        strtab = secs[s[6]]
        for off in range(s[4], s[4] + s[5], 16):
            tag, val = struct.unpack_from("<qQ", d, off)
            if tag == 1:
                name = d[strtab[4] + val:].split(b"\0", 1)[0].decode()
                print(name)
PY
)"
echo "DT_NEEDED: $(echo ${needed})"
for lib in libkernel_web libSceLibcInternal libSceNet libSceAppInstUtil; do
  grep -q "^${lib}" <<<"${needed}" || fail "missing DT_NEEDED ${lib}"
  pass "links ${lib}"
done

if command -v sha256sum >/dev/null 2>&1; then sum="$(sha256sum "${elf}" | cut -d' ' -f1)"
else sum="$(shasum -a 256 "${elf}" | cut -d' ' -f1)"; fi
echo "${sum}  $(basename "${elf}")" > "${elf}.sha256"
pass "size $(wc -c < "${elf}" | tr -d ' ') bytes"
pass "sha256 ${sum}"
