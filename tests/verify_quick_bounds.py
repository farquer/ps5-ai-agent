"""Isolated native PS5 shortcut state machine, including exact clock boundaries."""
from pathlib import Path
import os
import subprocess
import tempfile

with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / "quick-bounds"
    flags = ["-g","-no-pie","-fsanitize=address,undefined","-fno-sanitize-recover=undefined"] if "ASAN_OPTIONS" in os.environ else []
    subprocess.run([os.environ.get("HOST_CC","cc"), "-D_GNU_SOURCE", "-std=gnu11", "-ffunction-sections",
                    "-Wl,--gc-sections", "-Isrc", "-I.deps/src/cJSON", "-I.deps/host/include", *flags,
                    "tests/quick_bounds.c", ".deps/src/cJSON/cJSON.c", "-lpthread", "-lm", "-o", binary],check=True)
    subprocess.run([binary],check=True)
