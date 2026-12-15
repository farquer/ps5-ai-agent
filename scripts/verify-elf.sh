#!/usr/bin/env bash
# Static checks for the PS5 payload: ELF class, machine, OS ABI, PIE type,
# SCE stub dependencies, embedded assets, and a SHA-256 sidecar file.
set -euo pipefail

elf="${1:?usage: verify-elf.sh path/to/ps5-ai-agent.elf}"
fail() { echo "FAIL $*" >&2; exit 1; }
pass() { echo "PASS $*"; }

[[ -s "${elf}" ]] || fail "missing ${elf}"
python3 - "${elf}" "$(dirname "$0")/.." <<'PY' || exit 1
import hashlib, json, re, struct, sys, zlib
from pathlib import Path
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
check("complete program header table", phentsize == 56 and phnum > 0 and phoff + phentsize * phnum <= len(data))
headers = [struct.unpack_from("<IIQQQQQQ", data, phoff + i * phentsize) for i in range(phnum)]
types = [h[0] for h in headers]
loads = [h for h in headers if h[0] == 1]
check("loadable segments fit in the ELF", loads and all(
    filesz <= memsz and offset + filesz <= len(data)
    for _, _, offset, _, _, filesz, memsz, _ in loads))
# SDK PIEs may start at relative address zero. Verify the address is in
# executable file-backed bytes, rather than rejecting zero itself.
entry, = struct.unpack_from("<Q", data, 24)
check("entry maps to executable code", any(
    flags & 1 and vaddr <= entry < vaddr + filesz
    for _, flags, _, vaddr, _, filesz, _, _ in loads))
check("has PT_DYNAMIC", 2 in types)
check("no PT_INTERP", 3 not in types)
for marker in [b"PS5 AI Agent", b"api.anthropic.com", b"open.bigmodel.cn", b"BEGIN CERTIFICATE",
               b"lanMode", b"Same subnet, no login", b"chat-agent.js", b"quick-chat.js", b"sceUserServiceGetForegroundUser", b"scePadGetHandle", b"scePadReadState", b"captureCancelStatus", b"device/check", b"sceSystemServiceLaunchWebBrowser", b"quick-chat.json", b"agentAccess", b"chatSend", b"chatApproval", b"ps5Tool", b"PS5 file assistant", b"sceSystemStateMgrEnterStandby", b"screenPreview", b"updateNow",
               b"name: ps5-app-localization", b"name: ps5-console-report", b"name: ps5-file-review", b"backupRevision", b"/api/workbuddy/config", b"/api/console/", b"fan_control.ini", b"<!doctype html>", b"/data/ps5-ai-agent",
               b'"titleId": "AIAG03010"', b"/user/app/AIAG03010"]:
    check("embeds " + marker.decode(), marker in data)
check("unified chat action entry", b"chatOperate" not in data)
# The POSIX adapter is coupled to SDK v0.50. Refuse a changed stub layout
# until the SDK errno convention is reviewed. The six wrappers and their
# direct targets live in the same executable section.
targets = set()
for call in re.finditer(rb"\x55\xe8(.{4})\x5d\x73\x07\x89\xc7\xe9.{4}\xc3", data, re.S):
    dest = call.start()+6+struct.unpack("<i",call[1])[0]
    if data[dest:dest+3] == bytes.fromhex("48 c7 c0") and data[dest+7:dest+13] == bytes.fromhex("49 89 ca 0f 05 c3"):
        targets.add(dest)
check("six PS5 file error adapters match SDK v0.50 return convention",len(targets) == 6)
check("no legacy project directory in ELF", b"/data/homebrew/ps5-ai-agent" not in data)
root = Path(sys.argv[2])
check("pinned WorkBuddy Cloud 0.1.4 browser SDK with notices",
      hashlib.sha256((root / "web/workbuddy-sdk.js").read_bytes()).hexdigest() ==
      "c71e9cc225141f42b130e9c5b49a4d50a9eea8bacb9f01af6d5ba6f960a15f10")
check("no WeChat Mini Program adapter or AppID in payload",
      not re.search(rb"workbuddyminiprogram|wx[0-9a-f]{16}", data, re.I))
version = (root / "VERSION").read_bytes().strip()
check("status API embeds exact release version", b'"version":"' + version + b'"' in data)
shoff, = struct.unpack_from("<Q", data, 40)
step, count = struct.unpack_from("<HH", data, 58)
sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + n * step) for n in range(count)]
imports = set()
for section in sections:
    if section[1] != 11: # SHT_DYNSYM
        continue
    table = sections[section[6]]
    for offset in range(section[4], section[4]+section[5], section[9]):
        key, _, _, idx = struct.unpack_from("<IBBH", data, offset)
        if key and not idx:
            start = table[4]+key
            imports.add(data[start:data.index(b"\0", start)])
optional = {b"sceKernelGetCpuTemperature",b"sceKernelGetSocSensorTemperature",b"sceKernelGetCurrentFanDuty",
            b"sceKernelGetHwModelName",b"sceKernelGetSystemSwVersion"}
check("optional hardware readings do not require hard imports", bool(imports) and not imports & optional)
check("optional notification and language exports are resolved at runtime",
      all(sym in data and sym not in imports for sym in
          [b"sceKernelSendNotificationRequest", b"sceSystemServiceParamGetInt"]))
check("installer lifecycle resolved after startup", all(sym in data and sym not in imports for sym in
      [b"sceAppInstUtilInitialize", b"sceAppInstUtilTerminate", b"sceAppInstUtilAppInstallAll"]) and
      b"libSceIpmi.sprx" in data and b"Wudg3Xe3heE" in data)
check("optional TLS relay does not gate startup", b"socketpair" not in imports and b"socketpair" in data)
check("boot marker and entry notice", b"/boot.log" in data and b" START" in data)
check("PS5 SDK random device fallback", b"/dev/random\0" in data and b"/dev/urandom\0" not in data)
check("desktop mount simulation disabled", b"PS5_AI_AGENT_TEST_MOUNTS" not in data)
check("chat includes file selection, activity, diff and recovery",
      all(marker in data for marker in [b"chatFiles", b"chatHistory", b"agent/audit",
                                        b"chatActivity", b"chatFileRestore", b"chatFileSkill"]))
check("standalone file manager and manual controls excluded",
      not any(marker in data for marker in [b"/files.js", b"/files.css", b"browseFiles",
                                            b"backToFiles", b"fanDisplay", b'id="files"']))
for name in ["launcher/param.json","launcher/icon0.png"] + [
        str(path.relative_to(root)) for path in sorted((root / "web").glob("*")) +
        sorted((root / "skills").glob("*/SKILL.md")) if path.is_file()]:
    content = (root / name).read_bytes()
    if name == "web/desktop.js":
        check("Go demo file import and export excluded", content not in data and
              b'browserImport' not in data and b'Allow once and download' not in data)
    else:
        check("embeds current " + name, bool(content) and content in data)
params = json.loads((root / "launcher/param.json").read_bytes())
check("launcher targets local homepage", params["deeplinkUri"] == "http://127.0.0.1:3010/")
check("launcher category and ID", params["applicationCategoryType"] == 65536 and params["titleId"] == "AIAG03010")
icon = (root / "launcher/icon0.png").read_bytes()
check("512x512 launcher PNG", icon.startswith(b"\x89PNG\r\n\x1a\n") and
      struct.unpack_from(">I4sII", icon, 8) == (13, b"IHDR", 512, 512))
off = 8
pixels = bytearray()
while off + 12 <= len(icon):
    size, kind = struct.unpack_from(">I4s", icon, off)
    end = off + 8 + size
    if end + 4 > len(icon) or zlib.crc32(icon[off+4:end]) != struct.unpack_from(">I", icon, end)[0]:
        check("launcher PNG chunk integrity", False)
    if kind == b"IDAT":
        pixels.extend(icon[off+8:end])
    off = end + 4
    if kind == b"IEND":
        break
check("complete launcher PNG", off == len(icon) and kind == b"IEND" and size == 0 and
      bool(pixels) and bool(zlib.decompress(pixels)))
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
if grep -q '^libSceSystemService' <<<"$needed"; then fail "optional language module required"; fi
pass "system language module remains optional"
if grep -Eq '^libSce(Ipmi|AppInstUtil)' <<<"$needed"; then fail "Media code must not gate startup"; fi
if grep -Eq '^libSce(Pad|UserService)' <<<"$needed"; then fail "shortcut must remain optional"; fi
pass "Media modules absent from DT_NEEDED"
for lib in libkernel_web libSceLibcInternal libSceNet; do
  grep -q "^${lib}" <<<"${needed}" || fail "missing DT_NEEDED ${lib}"
  pass "links ${lib}"
done

if command -v sha256sum >/dev/null 2>&1; then sum="$(sha256sum "${elf}" | cut -d' ' -f1)"
else sum="$(shasum -a 256 "${elf}" | cut -d' ' -f1)"; fi
echo "${sum}  $(basename "${elf}")" > "${elf}.sha256"
pass "size $(wc -c < "${elf}" | tr -d ' ') bytes"
pass "sha256 ${sum}"
