set -eu
base=$(mktemp -d /tmp/agent0524-pad.XXXXXXXX)
echo "$base" >/tmp/dev4-asan-tree
cc -no-pie -g -O1 -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=undefined -D_GNU_SOURCE '-DVERSION_TAG="v0.5.2-dev.4"' '-DMBEDTLS_USER_CONFIG_FILE="mbedtls_user_config.h"' -std=gnu11 -Isrc -I.deps/src/cJSON -I.deps/host/include $(find src -name '*.c' ! -name quick.c) tests/quick_pad_fixture.c gen/assets.c .deps/src/cJSON/cJSON.c -L.deps/host/lib -lmicrohttpd -lmbedtls -lmbedx509 -lmbedcrypto -lpthread -lm -o "$base/simulated"
export ASAN_OPTIONS="log_path=$base/asan:detect_leaks=0" UBSAN_OPTIONS="log_path=$base/ubsan:halt_on_error=1" PS5_TEST_BIN="$base/simulated"
PYTHONPATH=tests python3 -Bu - <<'PY'
import os, verify_quick_controller as controller
from pathlib import Path
controller.native.BIN=Path(os.environ['PS5_TEST_BIN'])
controller.instrument=lambda tmp:None
controller.main()
import verify_quick_regressions as reg
reg.native.PROXY=reg.SimpleNamespace(server_port=1)
reg.simultaneous();reg.capture_edges();reg.identity()
import verify_capture_sessions as ses
ses.owners();ses.resume();ses.gallery()
import verify_capture_lifecycle as lifecycle
lifecycle.rapid()
with reg.sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-proxy-server"])
    reg.pads(browser);reg.browser_delivery(browser);reg.delayed_profile(browser)
    ses.mixed(browser);ses.preview_switch(browser);ses.mobile_delay(browser);ses.incomplete_gallery(browser)
    lifecycle.cancel(browser);lifecycle.page_exit(browser);lifecycle.mid_hold(browser)
    browser.close()
PY
test "$(find "$base" -name '*san.*'|wc -l)" -eq 0
