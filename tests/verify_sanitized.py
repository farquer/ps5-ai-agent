"""Run the native host under ASan + UBSan with isolated Python fixtures per suite."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="agent-sanitized-") as name:
        tree = Path(name)
        for source in ("src", "web", "launcher", "scripts", "skills", "VERSION", "gen", ".deps"):
            (tree/source).symlink_to(ROOT/source)
        # Preserve each suite's __file__-relative binary lookup. Do not replace the
        # normal build or pass in-memory provider requests between independent runs.
        shutil.copytree(ROOT/"tests", tree/"tests", ignore=shutil.ignore_patterns("__pycache__"))
        (tree/"dist").mkdir()
        host = tree/"dist"/"ps5-ai-agent-host"
        version = (ROOT/"VERSION").read_text().strip()
        args = [os.environ.get("HOST_CC","cc"), "-no-pie", "-g", "-O1", "-fno-omit-frame-pointer",
                "-fsanitize=address,undefined", "-fno-sanitize-recover=undefined", "-D_GNU_SOURCE",
                f'-DVERSION_TAG="{version}"', '-DMBEDTLS_USER_CONFIG_FILE="mbedtls_user_config.h"',
                "-std=gnu11", "-Isrc", "-I.deps/src/cJSON", "-I.deps/host/include",
                *sorted(Path("src").glob("*.c")), "gen/assets.c", ".deps/src/cJSON/cJSON.c",
                "-L.deps/host/lib", "-lmicrohttpd", "-lmbedtls", "-lmbedx509", "-lmbedcrypto",
                "-lpthread", "-lm", "-o", host]
        subprocess.run(args, cwd=ROOT, check=True)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
                   ASAN_OPTIONS=f"log_path={tree}/asan:detect_leaks=0",
                   UBSAN_OPTIONS=f"log_path={tree}/ubsan:halt_on_error=1")
        for suite in ("native", "policies", "history", "chat_ui", "chat_actions", "device_agent", "quick", "quick_bounds", "files_ui", "diagnostics"):
            result = subprocess.run([sys.executable, "-u", f"tests/verify_{suite}.py"], cwd=tree, env=env)
            reports = [*tree.glob("asan.*"), *tree.glob("ubsan.*")]
            if reports:
                for path in reports:
                    print(path.read_text(), file=sys.stderr)
                raise SystemExit(f"Sanitizer finding in {suite}")
            result.check_returncode()
        print("ASan and UBSan host runs complete. Exit-time leak detection is disabled.")


if __name__ == "__main__":
    main()
