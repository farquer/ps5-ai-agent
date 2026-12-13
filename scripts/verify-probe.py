"""Validate the diagnostic-only PS5 SDK notification and storage probe."""
import hashlib
from pathlib import Path
import struct
import sys

f = Path(sys.argv[1])
data = f.read_bytes()
version = (Path(__file__).resolve().parents[1] / "VERSION").read_bytes().strip()
if data[:7] != b"\x7fELF\x02\x01\x01" or struct.unpack_from("<HH",data,16) != (3,62):
    sys.exit("Expected an x86-64 PIE")
for key in [version + b" PROBE", b"sceKernelSendNotificationRequest", b"/data/ps5-ai-agent/probe.log"]:
    if key not in data:
        sys.exit(f"Missing {key!r}")
for key in [b"api.openai.com", b"<!doctype html>", b"startup.log"]:
    if key in data:
        sys.exit(f"Unexpected service code {key!r}")
# The SDK embeds its whole module name catalog. Only DT_NEEDED names
# and real undefined symbols describe pre-main dependencies.
offset, = struct.unpack_from("<Q", data, 40)
step, count = struct.unpack_from("<HH", data, 58)
sections = [struct.unpack_from("<IIQQQQIIQQ", data, offset + i * step) for i in range(count)]
imports, needed = set(), set()
for section in sections:
    if section[1] not in (6,11):
        continue
    strings = sections[section[6]][4]
    for pos in range(section[4],section[4]+section[5],section[9]):
        if section[1] == 6:
            tag, key = struct.unpack_from("<qQ",data,pos)
            if tag != 1:
                continue
            target = needed
        else:
            key, _, _, index = struct.unpack_from("<IBBH",data,pos)
            if index or not key:
                continue
            target = imports
        start = strings + key
        target.add(data[start:data.index(bytes([0]), start)].decode())
if not needed or needed - {"libkernel_web.sprx","libSceLibcInternal.sprx","libSceNet.sprx"}:
    sys.exit(f"Unexpected probe dependencies {needed}")
if "sceKernelSendNotificationRequest" not in imports:
    sys.exit("Missing SDK notification function")
if imports.intersection({"bind","listen","socket","connect","kill","send","recv","sysctl"}):
    sys.exit("Unexpected network or process-management import")
digest = hashlib.sha256(data).hexdigest()
Path(str(f) + ".sha256").write_text(f"{digest}  {f.name}\n")
print("PASS probe isolation and notification", len(data), digest)
