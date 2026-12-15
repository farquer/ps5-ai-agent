VERSION_TAG := $(shell cat VERSION)
BIN         := dist/ps5-ai-agent.elf
HOST_BIN    := dist/ps5-ai-agent-host
LINUX_BIN   := dist/ps5-ai-agent-linux-amd64.elf
PYTHON      ?= python3
HOST_CC     ?= cc

NO_SDK_GOALS := host linux test-linux test-docs test-quick test-host test-integration test-reliability test-sanitize fetch clean
ifneq ($(filter-out $(NO_SDK_GOALS),$(or $(MAKECMDGOALS),all)),)
  ifndef PS5_PAYLOAD_SDK
    $(error PS5_PAYLOAD_SDK is undefined)
  endif
  include $(PS5_PAYLOAD_SDK)/toolchain/prospero.mk
endif

SRCS    := src/main.c src/server.c src/lan.c src/lan_network.c src/api.c src/https.c src/profile.c src/entropy.c src/platform.c src/launcher.c src/console.c src/device.c src/quick.c src/telemetry.c \
           src/history.c src/policies.c src/skill_store.c src/diagnostics.c src/updates.c \
           gen/assets.c .deps/src/cJSON/cJSON.c
HEADERS := $(wildcard src/*.h) .deps/src/cJSON/cJSON.h VERSION
ASSETS  := $(sort $(filter-out web/desktop.js,$(wildcard web/*))) $(wildcard skills/*/SKILL.md) launcher/param.json launcher/icon0.png
ASSET_ENTRIES := $(foreach f,$(filter web/%,$(ASSETS)),/$(notdir $(f))=$(f)) \
                 $(foreach f,$(filter skills/% launcher/%,$(ASSETS)),$(f)=$(f)) cacert.pem=.deps/cache/cacert.pem

CFLAGS_COMMON := -Os -Wall -Wextra -Werror -ffunction-sections -fdata-sections -std=gnu11 \
                 -Isrc -I.deps/src/cJSON -DVERSION_TAG=\"$(VERSION_TAG)\" \
                 -DMBEDTLS_USER_CONFIG_FILE='"mbedtls_user_config.h"'
LIBS := -lmicrohttpd -lmbedtls -lmbedx509 -lmbedcrypto -lpthread

PS5_FILES := openat fstatat mkdirat renameat unlinkat faccessat
PS5_OBJS  := .build/ps5/src/ps5_file_errors.o $(patsubst %.c,.build/ps5/%.o,$(SRCS))
HOST_OBJS := $(patsubst %.c,.build/host/%.o,$(SRCS))

.PHONY: all host fetch verify test-host test-integration test-reliability test-sanitize clean

all: $(BIN) verify

host: $(HOST_BIN)

.PHONY: linux test-linux test-docs
linux: $(LINUX_BIN)

$(LINUX_BIN): go.mod main.go $(filter-out %_test.go,$(wildcard internal/desktop/*.go)) VERSION $(wildcard web/* skills/*/SKILL.md)
	@mkdir -p dist
	CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -buildvcs=false -trimpath -o $@ .

test-linux: linux
	go test -count=1 ./...
	$(PYTHON) tests/verify_elf.py

test-docs:
	$(PYTHON) tests/verify_docs.py

fetch:
	./scripts/deps.sh fetch

# These files are produced together. Order their creation before both library
# builds so parallel make jobs never download or copy the same file at once.
.deps/cache/cacert.pem .deps/src/cJSON/cJSON.c .deps/src/cJSON/cJSON.h: | fetch
	@test -s "$@"

.deps/ps5/.stamp: scripts/deps.sh src/mbedtls_user_config.h | fetch
	./scripts/deps.sh ps5

.deps/host/.stamp: scripts/deps.sh src/mbedtls_user_config.h | fetch
	./scripts/deps.sh host

gen/assets.c: Makefile scripts/gen-assets.py $(ASSETS) .deps/cache/cacert.pem
	$(PYTHON) scripts/gen-assets.py --out $@ $(ASSET_ENTRIES)

.build/ps5/src/ps5_file_errors.o: src/ps5_file_errors.c Makefile
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS_COMMON) -c -o $@ $<

.build/ps5/%.o: %.c $(HEADERS) .deps/ps5/.stamp
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS_COMMON) -flto=thin -fno-asynchronous-unwind-tables -fno-unwind-tables \
	  -Wno-unknown-warning-option -Wno-unreachable-code-generic-assoc -I.deps/ps5/include -c -o $@ $<

.build/host/%.o: %.c $(HEADERS) .deps/host/.stamp
	@mkdir -p $(dir $@)
	$(HOST_CC) $(CFLAGS_COMMON) -D_GNU_SOURCE -I.deps/host/include -c -o $@ $<

$(BIN): $(PS5_OBJS)
	@mkdir -p dist
	$(CC) -flto=thin $(foreach fn,$(PS5_FILES),-Wl,--wrap=$(fn)) -Wl,--gc-sections -Wl,--strip-all -Wl,--build-id=md5 -o $@ $^ -L.deps/ps5/lib $(LIBS)

$(HOST_BIN): $(HOST_OBJS)
	@mkdir -p dist
	$(HOST_CC) -o $@ $^ -L.deps/host/lib $(LIBS)

.PHONY: probe
probe: dist/ps5-ai-agent-probe.elf
	$(PYTHON) scripts/verify-probe.py $<

dist/ps5-ai-agent-probe.elf: tools/startup-probe.c src/boot.h src/agent.h VERSION Makefile
	@mkdir -p dist
	$(CC) $(CFLAGS_COMMON) -Wl,--gc-sections -Wl,--strip-all -Wl,--build-id=md5 -o $@ $<

verify: $(BIN)
	./scripts/verify-elf.sh $(BIN)

test-host: $(HOST_BIN) test-docs
	$(PYTHON) tests/verify_native.py
	$(PYTHON) tests/verify_startup.py
	$(PYTHON) tests/verify_boot.py
	$(PYTHON) tests/verify_ps5_storage.py
	$(PYTHON) tests/verify_notifications.py
	$(PYTHON) tests/verify_registration.py

# Each suite owns port 3010 in turn. Keep browser sessions independent.
test-integration: test-host
	$(PYTHON) tests/verify_telemetry.py
	$(PYTHON) tests/verify_direct_lan.py
	$(PYTHON) tests/verify_direct_ui.py
	$(PYTHON) tests/verify_lan.py
	node tests/workbuddy.test.cjs
	node tests/chat-agent.test.cjs
	$(PYTHON) tests/verify_workbuddy.py
	$(PYTHON) tests/verify_first_run.py
	$(PYTHON) tests/verify_console_ui.py
	$(PYTHON) tests/verify_device_flow.py
	$(PYTHON) tests/verify_policies.py
	$(PYTHON) tests/verify_chat_ui.py
	$(PYTHON) tests/verify_chat_actions.py
	$(PYTHON) tests/verify_device_agent.py
	$(MAKE) test-quick
	$(PYTHON) tests/verify_history.py
	$(PYTHON) tests/verify_files_ui.py
	$(PYTHON) tests/verify_skills.py
	$(PYTHON) tests/verify_diagnostics.py
	$(PYTHON) tests/verify_updates.py
	$(PYTHON) tests/verify_ps5_ui.py
	$(PYTHON) tests/verify_usb.py

.PHONY: test-quick
test-quick: $(HOST_BIN)
	$(PYTHON) tests/verify_quick_bounds.py
	$(PYTHON) tests/verify_quick.py
	$(PYTHON) tests/verify_quick_controller.py
	$(PYTHON) tests/verify_quick_regressions.py
	$(PYTHON) tests/verify_capture_sessions.py
	$(PYTHON) tests/verify_capture_lifecycle.py
	$(PYTHON) tests/verify_capture_recovery.py
	$(PYTHON) tests/verify_release_regressions.py

test-sanitize: $(HOST_BIN)
	$(PYTHON) tests/verify_sanitized.py

SOAK_SECONDS ?= 0
test-reliability: $(HOST_BIN)
	$(PYTHON) tests/verify_watchdog.py
	$(PYTHON) tests/verify_resume.py
	$(PYTHON) tests/verify_virtual_day.py
	$(PYTHON) tests/verify_faults.py
	$(PYTHON) tests/verify_endurance.py --soak-seconds $(SOAK_SECONDS)

clean:
	rm -rf .build gen $(BIN) $(BIN).sha256 $(HOST_BIN) $(LINUX_BIN) dist/linux-test-results.md dist/ps5-ai-agent-probe.elf dist/ps5-ai-agent-probe.elf.sha256
