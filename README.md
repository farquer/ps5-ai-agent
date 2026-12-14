# PS5 AI Agent

<img src="assets/icon.png" width="144" height="144" alt="AI agent robot beside a PS5 console">

[简体中文](#简体中文) · [PS5 implementation evidence](PS5-REFERENCES.md) · [Simulation report and device checklist](SIMULATION-TESTS.md) · [Latest stable release](https://github.com/farquer/ps5-ai-agent/releases/latest) · [Linux ELF test report](TEST-RESULTS.md)

PS5 AI Agent is a bilingual file and status assistant built for PS5. The native C service, UI, skills and shortcut assets are bundled in one ELF. No companion service is needed. Model requests use the chosen provider's API over the internet. Saved API keys stay on the console and are never returned to the browser.

Load **`ps5-ai-agent.elf`** for normal use. If the service does not start, see [startup checks and the optional diagnostic ELF](STARTUP-CHECK.md).

**New in v0.5.3**  Quick chat retries a stale controller handle for the current user and uses the latest shortcut settings. A changed model or full preview queue opens text chat without sharing an image. A failed script download is retried once. If loading still fails, the page shows the filename and a Retry button.

**[Download v0.5.3](https://github.com/farquer/ps5-ai-agent/releases/tag/v0.5.3)** and its matching SHA-256 file. This release targets PS5 13.60. Console testing is pending. See the [v0.5.0 simulation report and device checklist](SIMULATION-TESTS.md) and [earlier v0.4.2 results](CONSOLE-TESTS.md).

## Run on the PS5

1. Check `ps5-ai-agent.elf` against `ps5-ai-agent.elf.sha256`. In the directory containing both files, run `sha256sum -c ps5-ai-agent.elf.sha256` or `shasum -a 256 -c ps5-ai-agent.elf.sha256`. Use the PS5 file, never the Linux build.
2. Load the PS5 ELF once in your existing payload manager. The diagnostic build attempts `boot.log` and a `START` notice before opening `startup.log`. Once listening, the service requests a version and loopback URL notice. A bind failure triggers a retry notice. On a connected private network the service also requests a notification showing the phone URL. The PS5 may suppress or coalesce system notifications. There is no interactive debug dialog. Check `startup.log` and `/api/status` even if no notice appears.
3. Open **Media → PS5 AI Agent** on the console. The shortcut opens `http://127.0.0.1:3010/` while the payload runs. Load it again after rebooting. Under **Settings → Connection and startup**, check the platform, version and listener status.

### Open from a phone, tablet or computer

Load the ELF, then open **`http://<PS5-IP>:3010/`** in a browser on the same subnet. For example, enter `http://192.168.1.50:3010/` with your PS5’s own IP. Include `http://`. No pairing, password, client certificate or companion process is needed. The PS5 shortcut and other devices use port 3010 on different addresses. The phone can connect even if the shortcut has not appeared.

- Check the LAN notification or **Settings → Connection and startup** for the URL. The native service binds to the first active private IPv4 interface with a valid subnet mask and accepts clients on that subnet. Guest Wi-Fi, client isolation or a different VLAN may block access.
- **Use a trusted private network only.** Anyone on that subnet who can reach the service can read authorized files and backups, approve writes, change model settings and spend model credits. Approval is an editing step, not proof of identity. HTTP is unencrypted. Saved keys are never returned to browsers, but a key typed on a phone travels to the PS5 in plaintext. Enter keys on the console when possible. Do not forward port 3010.
- To limit access to the console, create `/data/ps5-ai-agent/lan/disabled` and reload the payload. Remove that file and reload to enable direct access. [WorkBuddy Cloud sign-in](WORKBUDDY.md) is optional and requires switching the LAN listener to HTTPS. The nine API-key providers work in direct mode.

App data, logs, workspace and provider profiles live under `/data/ps5-ai-agent/`. PS5 shortcut files are the exception. The service checks the title ID `AIAG03010`, Media category, default title, local URL and 512×512 PNG chunks and checksums in `/user/app/AIAG03010/sce_sys/`. It restores missing or empty files and backs up incompatible nonempty files as `param.json.1.bak` or `icon0.png.1.bak` in the app data directory before replacing them. Backup failure preserves the original. Valid custom titles and compatible icons survive. Registration failures are retried on the next start. A manifest with a different title ID is left alone even if a receipt exists.

### GLM on a phone and service recovery

This build reuses data already in `/data/ps5-ai-agent/`. It leaves the old homebrew directory untouched. If moving from that location, re-enter the key and reapply access restrictions.

1. Open **Models → Zhipu GLM** on the trusted subnet. Enter the API key and wait for the provider catalog to load automatically. Choose a model from the dropdown and select **Save key and model**. The key input clears. The plaintext profile on the console is `providers/zhipu.json` with mode `0600`. Keep it private.
2. If the key is already saved, leave it blank. Reopen Models to load the catalog or retry with **Refresh provider models**. A key can be saved separately if the provider is unavailable. A new model must come from the catalog. A generation test can incur charges.
3. An explicit AI denial can be changed on the PS5 under **Settings → Console file and model access**. A policy storage error blocks transmission and identifies the stage (`directory`, `open`, `metadata`, `read` or `format`). A missing policy on a fresh install uses the built-in defaults. The UI reports connection, policy, profile and provider failures separately.

The running process checks the listening sockets every five seconds and probes loopback HTTP about every 15 seconds. After an initial success, two consecutive lost socket checks or three unanswered HTTP probes trigger a rebind of the affected listener. A terminated process still needs to be loaded again. If both endpoints stop, record the time and check `startup.log` and `startup.previous.log`. Look for service ticks every 60 iterations (roughly five minutes), restart events and bind failures. No model API is called by these checks.

### Run console actions in chat

1. Open the Media shortcut on the PS5. Under **Settings → AI console actions**, select **Ask before changes** (the fresh default), **Allow direct changes**, **Read only** or **Disabled** and save. The first two modes read immediately. Only the first asks before a file write, undo or rest mode request. Read-only denies changes. Disabled denies agent tools. Existing explicit policies are preserved. Allow model requests and leave **Read-only console files** unchecked to enable changes. Only the PS5 can set the global policy in `/data/ps5-ai-agent/policy.json`.
2. Open **Chat & memory** on the console or at `http://<PS5-IP>:3010/`. Use **Send** for both conversation and actions. Try “Check system version” or “Show console status” for a local reading. For other questions, select a model first. It can request live readings and diagnostics, inspect a file or propose a change. The open page coordinates the tools and the native service enforces permissions. No file picker or grant list is required.
3. For a first test, create the sample described below. Ask “Change language=en to language=zh in agent-sample.ini. Keep everything else.” Choose **Allow once** if prompted. Check the returned path, before/after values and **Written and verified**. Choose **Undo last AI change** to restore the previous content, or use file history later. Reload the target app if it caches its settings.

The agent can discover existing UTF-8 text and configuration files up to 64 KiB in `/data/ps5-ai-agent/workspace/`, existing app configurations under `/data/homebrew/<app>/` (`.ini`, `.cfg`, `.conf`, `.toml`, `.json`, `.yaml`, `.yml`) and the active `fan_control.ini` described below. Each request acts on one file at most. Specify the app or filename if ambiguous. The service checks permissions and the file revision again, backs up the file, writes it and reads it back. Verification covers the stored text. The app decides when and how to apply a setting.

**Use only on a trusted subnet.** Every client can use saved keys and submit its own approval. A browser prompt does not authenticate a person. A model-assisted action can make up to five requests, sharing the question, requested readings, candidate paths (up to 160) and the selected file contents. The write prompt appears after the model has read the file. Action and image turns are excluded from shared memory and ordinary conversation context. Credential filters cannot identify every secret. Keep private files outside the supported areas. The manual editor has separate permissions.

**Review changes.** In Ask before changes, scroll the confirmation card to inspect the full replacement, including long values. Use Cancel or Escape to reject it. Leaving chat dismisses a pending approval. The local version and status commands work even with a manual provider selected. Cursor and Doubao Work still require manual transfer for model questions.

**Rest mode.** Send “Enter rest mode” as a direct command. A topic like “rest mode” alone cannot trigger sleep. Only an explicit user command can request it. If the system accepts the request, the session may disconnect before a reply. Verify the indicator on the console. A successful call confirms submission only. Arbitrary OS settings, controller actions, shell commands and unattended tasks are unavailable.

**Current screen.** Choose a recognized image model such as `glm-4.5v`, press **＋** or send “Take a screenshot”, then use the controller’s Create screenshot shortcut within 45 seconds. Wait for the preview and select **Send image** to share it and the question with the provider. Cancel to discard the preview. The console retains its gallery original. The service looks for a new JPEG or PNG up to 4 MiB under `/user/av_contents/photo`. A bounded search can miss captures in large galleries. Text-only and unknown model IDs are blocked before capture and upload. The allowlist is in `src/device.c`. HDR JPEG XR, protected content and live streams are unsupported. See [implementation evidence](PS5-REFERENCES.md) for the console checks still required.

### Quick chat on PS5 (experimental)

1. In the local Media shortcut, open **Settings → Quick chat**. Enable the controller shortcut, choose a chord, position and opacity, then save. Controller polling starts only when enabled and AI console access is available. Only the loopback UI can configure or claim a shortcut. The file `/data/ps5-ai-agent/quick-chat.json` stores preferences and optional model identifiers, without an API key.
2. For images, first save a supported vision model under **Models**. Enable **Wait for a new screenshot** and save the shortcut again. Release all chord buttons, then hold **L1 + R1 + △** together for 0.7 s. Alternatives are □ or R3 in place of △. While waiting for the prompt, keep the desired screen visible. Hold **Create** within 12 s using the console's standard capture mapping. Automatic captures can also reach the gallery, so check the preview. Only **Send image** shares it with the model. The photo stays in Media Gallery. An unclaimed handoff expires in 45 s.
3. Inside the assistant, use **Ctrl + Shift + Space** or **Open quick chat**. In-page capture uses the normal 45 s Create prompt. Press **Esc**, **Close** or ○ when the browser reports a standard gamepad to dismiss the window. Closing clears the preview. Return to the game using PS5 controls.
4. The floating panel is inside the assistant. From a game the payload can request the PS5 system browser at `127.0.0.1:3010` if ordinary controller reads work in the background. The game can still receive those buttons. Background delivery, launch, focus return and the capture timing on 13.60 require hardware verification. There is no game overlay or silent screen recording. If the chord is unavailable, open the assistant from Media, or on a phone choose **＋** before taking the screenshot with Create.

The listener follows the foreground user. It reuses an existing controller handle when available. After changing users or reconnecting the controller, release the chord before trying again. If the same account takes too long to verify during capture, the image is discarded and the text window can still open. An observed account change, sign-out or resume invalidates the old request.

After changing the vision model on your phone, select the same provider and model on the PS5 and save **Settings → Quick chat** again. When eight previews are pending, send or discard an existing preview before trying another. Manual capture polls through the 45-second window. Expiration releases the gallery immediately. Returning to a cached page retries unconfirmed cancellations.

Only one active request waits for Create. A second request can take over after 8 seconds without polling. Each preview has a one-use proof tied to the exact bytes, model, provider, permission revision and local or LAN interface. A proof expires after 60 seconds without a successful check. If cancellation is unconfirmed, leave the page open for retries. Closing sends a best-effort cancellation. No retry carries the picture or API key. Direct LAN mode still trusts all clients on the subnet.

For a targeted check after installing the test dependencies below, run `make test-quick` with port 3010 free. The script links a separate PS5 input and browser fixture with the native host and uses a temporary gallery and HTTPS model. The fixture is excluded from the PS5 ELF. [Release regression tests](tests/verify_release_regressions.py) include two real-time checks of the 45-second capture window.

### First local edit and recovery

On the console, choose **Assistant → Create and open test file**. The last button is offered when the workspace has no `agent-sample.ini`. It creates only `workspace/agent-sample.ini` and verifies its contents. If it already exists, select it from the list. No provider, Internet connection or certificate is required.

1. Change `title=Start` to `title=Test`, review, then reject. Confirm the original still contains `Start`.
2. Review again and allow one write. Reopen to verify `Test` on disk.
3. Select **Preview previous version** and check the exact destination and both versions. Approve once to restore `Start`. The version just replaced becomes the next recovery point, even across a service restart.

**Console browser.** Use the direction keys and select a control to open it. The PlayStation layout avoids browser file pickers, clipboard buttons and downloads. Use console files directly, enter skills as text, inspect diagnostic JSON inline and check the paths of verified staged releases. To use a browser file or save a download, open the same service on a phone or computer. Use that device for Cursor or Doubao Work manual transfer. The browser type only changes presentation.

**After rest mode.** If the process survives, a resume signal or a sleep interval exceeding ten seconds triggers a listener refresh, even with the same IP. Detection also revokes temporary file-write grants. Check `/api/status` after reconnecting. A process that was stopped by the loader requires a fresh load.

### Missing shortcut or HTTP 404

Check `/data/ps5-ai-agent/startup.log` **before restarting**. On a writable volume, the preceding private log is kept as `startup.previous.log`. The log records the version, HTTP bind result, LAN address and Media registration. If missing, check the loader result, checksum and data directory access. A busy loopback port is retried every five seconds. Provider TLS is initialized when a model request needs it. The LAN listener retries independently of the local UI.

- On the PS5 open `http://127.0.0.1:3010/api/status`. On a phone use `http://<PS5-IP>:3010/api/status`. Expect `service=ps5-ai-agent`, `platform=PS5`, `version=v0.5.3`, `local=ready` and `shortcut=registered` for a new registration. `shortcut=cached` indicates a previous receipt. Verify the tile visually in both cases. Expect `lanMode=direct`, `lan=ready` and `lanUrl` matching the console IP. If `lan=waiting`, check that the console has a private IPv4 address and port 3010 is available. The service checks again every five seconds.
- The root should return HTTP 200. Even unknown routes carry `X-PS5-AI-Agent` in this build. A 404 alone cannot identify which server or path answered the v0.4.1 request.
- `local=retrying` means the listener could not bind. Initial Media registration waits for loopback 3010. If another service owns that address, a previous tile could open that service. Confirm the service ID before entering any key. For `shortcut=failed`, look for the installer result in the log. `launcher.registered` only records an earlier success. If you can open the loopback UI and the tile is missing, use **Diagnostics** to review the launcher and confirm a retry for `AIAG03010`. A single-title installer may be unavailable. When the loopback UI is inaccessible, remove only the `launcher.registered` receipt from this project's data directory and reload to request registration again.
- Only for optional WorkBuddy HTTPS, `key_permissions` means check the private file and mode. `certificate_ip_mismatch` means the address differs from the certificate. For `key_mismatch` or `client_ca_invalid` recheck the complete matching set. For `certificate_time` check the console clock and certificate dates. For `bind` check the assigned IP and port availability.


## Using the new native tools

| Goal | Steps and limits |
| --- | --- |
| Inspect startup | Open **Diagnostics**. Check stage times and codes, listener states, registration and storage permissions. The trend panel samples available CPU and SoC temperatures, free space, uptime and IPv4 status every 15 seconds while visible. It keeps 40 points in this tab. The downloadable JSON uses selected fields and excludes IPs, file contents and keys. The raw startup log may contain the LAN IP. |
| Verify a model | In **Models**, select a provider and enter a key or reuse one saved on the console. Check the catalog first. A listed model can still reject generation. The second button sends a fixed short request, measures latency and can incur a charge. It sends no chat, notes or files. |
| Chat and act | In **Chat & memory**, use **Send**. Check **Include context** for a single message to attach displayed notes and recent ordinary turns. |
| Keep context | Save project notes and response preferences explicitly. Recording future turns requires opting in and saving. Up to 12 turns are kept within 128 KiB. Only complete turns are stored. The input limits in UTF-8 bytes are 4,096 for project or question, 2,048 for preferences and 16,384 per recorded answer. An oversized or rejected save leaves the last saved data in place. |
| Find, analyze or edit files | In **Files**, refresh and search the authorized inventory. Select up to six text files for joint review or individual drafts. Check the transmission preview before sending. Joint analysis uses numbered files and a 1 MiB combined input limit. Compare each change and approve each write separately. A conflicting edit stops that write. A batch is not a single transaction. |
| Restore and review activity | Open a file’s versions, preview the selected version, then confirm. The newest backup and up to four older versions are retained per target. The activity view shows the most recent accessible operations from a 100-entry audit, including failures. It stores identifiers, timestamps and results without file text. |
| Limit access | On the PS5 loopback page, use **Settings** to limit the scope and relative folder, make files read-only or disable model requests. Use `games/translations` under Workspace or `Example/settings` under Authorized apps. Existing grants still apply. Save before temporarily allowing one successful write or a 30-minute session. Revoke at any time. Temporary access ends on restart or after 30 minutes at the latest. All connected clients share the grant. |
| Manage skills | Open **Skills** to inspect text, enable, disable, preview, update or reset a skill. Import UTF-8 Markdown with the four-line header below, a nonempty body and a total size of at most 16 KiB. Up to eight additional IDs beginning with `user-` are accepted. Review the full prompt before applying it locally. No scripts or shell commands are executed. |
| Check for updates | In **Updates**, select **Check for updates**. A newer stable release with a GitHub SHA-256 enables **Update now**. |
| Apply an update | On PS5, **Update now** verifies and stages the ELF in `updates/`. Load the displayed path with your payload manager to switch versions. Two staged slots are retained. On a phone it downloads the verified file to that device. |

```markdown
---
name: user-menu-review
description: Review translated menu labels
---
Review the provided labels, preserve placeholders and report inconsistent translations.
```

**Data and trust.** The project data directory contains `policy.json`, `memory.json`, `skills/`, `backups/`, `history/` (including `audit.json`) and `updates/`. Saved notes and recorded chats are plaintext and shared with **every client that can reach the service**. Keep credentials out of the notebook. Common credential markers are rejected, but that check is incomplete. Turning recording off and saving erases the stored turns. **Erase all memory** also removes saved notes. Another tab can still hold a previously loaded copy.

File policy narrows access to authorized file operations. Profile management and shared notes are separate. Only a loopback request can change the console policy, enable or install skills, retry the Media shortcut or stage an ELF. The default direct HTTP listener has no per-user authentication. A client can submit its own approval, and model restrictions cannot retract data that someone already read. Use a trusted subnet.
## Build the PS5 ELF

The build runs on macOS or Linux (x86-64 or arm64).

| Requirement | Notes |
| --- | --- |
| [ps5-payload-sdk](https://github.com/ps5-payload-dev/sdk/releases/tag/v0.50) | Release `v0.50` was used. Unzip anywhere and set `PS5_PAYLOAD_SDK`. |
| LLVM with `clang` and `ld.lld` | Version 18 or newer. The SDK finds the tools through `LLVM_CONFIG`. |
| `make`, `bash`, `curl`, `python3`, `pkg-config`, `tar` | `pkg-config` is needed by the libmicrohttpd configure script. |

Use an empty SDK destination and run commands at the source root. On Ubuntu 24.04 install the build tools first.

```sh
sudo apt-get update
sudo apt-get install -y build-essential clang-18 lld-18 llvm-18 make curl unzip python3 pkg-config libdigest-sha-perl bzip2
export LLVM_CONFIG=/usr/bin/llvm-config-18
```

On macOS with Homebrew use the following tools instead.

```sh
brew install llvm@18 pkgconf
export LLVM_CONFIG="$(brew --prefix llvm@18)/bin/llvm-config"
```

On either platform fetch and verify the SDK, then build and verify the ELF.

```sh
mkdir -p "$HOME/opt"
curl -fL -o ps5-payload-sdk.zip https://github.com/ps5-payload-dev/sdk/releases/download/v0.50/ps5-payload-sdk.zip
echo "2993a69e52fea04a32bf1753318fc60b3f918ab635bdf946870e7d1849557bb2  ps5-payload-sdk.zip" | shasum -a 256 -c - || exit 1
unzip -q ps5-payload-sdk.zip -d "$HOME/opt"
export PS5_PAYLOAD_SDK="$HOME/opt/ps5-payload-sdk"
chmod +x scripts/*.sh
make
(cd dist && shasum -a 256 -c ps5-ai-agent.elf.sha256)
```

The build runs these steps.

1. `scripts/deps.sh` downloads pinned sources into `.deps/cache` and rejects any file whose SHA-256 differs: Mbed TLS 3.6.8, libmicrohttpd 1.0.11, cJSON v1.7.19 and the Mozilla CA bundle dated 2026-12-03 (from curl.se).
2. Mbed TLS and libmicrohttpd are cross-compiled as static libraries into `.deps/ps5`. The Mbed TLS changes are in `src/mbedtls_user_config.h`.
3. `scripts/gen-assets.py` embeds `web/`, `launcher/`, `skills/*/SKILL.md` and the CA bundle into `gen/assets.c`.
4. The sources are compiled with `prospero-clang` (`-Os`, ThinLTO, `-Wall -Wextra -Werror`) and linked with `--gc-sections --strip-all`.
5. `scripts/verify-elf.sh` checks the artifact and writes `dist/ps5-ai-agent.elf.sha256`.

The PS5 output is `dist/ps5-ai-agent.elf`. GitHub Actions builds release assets with SDK v0.50 and Clang 18. The independent cloud build uses Clang 20.1.2 via Zig. Toolchain changes can change the checksum.

Releases are produced by `.github/workflows/release.yml`: pushing a `v*` tag installs clang/lld 18 on Ubuntu 24.04, downloads SDK v0.50 (SHA-256 checked), runs `make` and `make test-host`, and attaches `ps5-ai-agent.elf` and its `.sha256` file to the GitHub release. Tags ending in `-rc.N` are prereleases. Always use the checksum attached to the same build.

<details>
<summary>Optional Linux reproduction with Zig 0.15.2, as used for the independent cloud build</summary>

Run in a clean source copy with the SDK already extracted and `PS5_PAYLOAD_SDK` exported. This alternative needs Python with pip. It uses Zig's bundled Clang and linker. The normal CI build above uses LLVM 18.

```sh
toolroot=$(mktemp -d)
python3 -m pip install --no-deps --target "$toolroot/pkg" ziglang==0.15.2
Z="$toolroot/pkg/ziglang/zig"
B="$toolroot/bin"
mkdir -p "$B"
printf '#!/bin/sh\nexec "%s" clang -resource-dir "%s" "$@"\n' "$Z" "$toolroot/pkg/ziglang/lib" > "$B/clang"
for t in ld.lld:ld.lld llvm-ar:ar llvm-ranlib:ranlib llvm-objcopy:objcopy
do
  printf '#!/bin/sh\nexec "%s" %s "$@"\n' "$Z" "${t#*:}" > "$B/${t%%:*}"
done
printf '#!/bin/sh\ncase "$1" in --version) echo 20.1.0;; --bindir) echo "%s";; *) exit 1;; esac\n' "$B" > "$B/llvm-config"
chmod +x "$B"/*
export LLVM_CONFIG="$B/llvm-config"
make
```

</details>

### Artifact checks

`make verify` (part of `make`) checks the ELF magic, 64-bit little endian, OS ABI (clang 18 writes SYSV `0`, clang 20+ writes FreeBSD `9`, as the SDK's own samples do), `ET_DYN` type, x86-64 machine, `PT_DYNAMIC` present and no `PT_INTERP`, the embedded UI, skills, CA bundle, provider hosts and launcher files, absence of the desktop-only proxy code, and the `DT_NEEDED` entries `libkernel_web`, `libSceLibcInternal` and `libSceNet`. The Media installer loads on demand. All imported symbols are resolved against SDK stubs at link time. `llvm-objdump` warns that the dynamic section is not `DT_NULL` terminated; the SDK's own `hello_world` sample shows the same warning. The link uses a content-based build ID, so two clean builds with the same toolchain produce byte-identical ELFs.

The PS5 build adapts the error results of six directory-relative file operations in [SDK v0.50](https://github.com/ps5-payload-dev/sdk/blob/4122b714c7e7a9449d403812b9d640bf7a55af3f/libc/syscalls.c#L1801-L1948) using the [FreeBSD amd64 convention](https://github.com/freebsd/freebsd-src/blob/releng/12.4/lib/libc/amd64/SYS.h). Recheck this convention before changing SDK versions. The ELF verifier checks the linked adapters. The host fixture exercises distinct success and failure returns with the same numeric value. The socket check uses the standard API also used by [File Manager](https://github.com/owendswang/ps5-web-file-manager/blob/24e878dba9afb04885b2ffd825e14d803c4635b5/src/transfer.c#L243). The recovery thresholds are project choices.

## Desktop build and tests

The same C sources build for the host so the payload can be tested without a console:

```sh
make host          # dist/ps5-ai-agent-host
make test-host     # native API, startup, notification and registration checks
```

`tests/verify_native.py` starts the host binary with a temporary data directory, routes provider traffic through a local CONNECT proxy to an HTTPS fixture trusted through `SSL_CERT_FILE` (supported only in desktop builds), and checks console tools alongside the existing regression cases for static assets, origin, host and content-type rejection, input limits, header injection, all nine providers (models, edit and request shape), skill injection, chunked responses, provider errors, file permissions, restart persistence and rejection of an untrusted certificate. Run `python3 tests/verify_direct_lan.py` after the host build to test direct access or `python3 tests/verify_lan.py` for optional mutual TLS. The separate Playwright suite in `tests/verify_elf.py` exercises the committed Go executable.

### Full integration check

Run `make test-integration` with both 3010 listeners free. It covers the C API, launcher, notifications, telemetry, direct HTTP, optional mutual TLS, WorkBuddy, offline setup, file history, policies, skills, updates, phone and PlayStation browser layouts and USB handling. Install Linux iproute2, Node 20+, OpenSSL 3 and Python Playwright first. The example uses the Chromium installed on the build machine.

```sh
python3 -m venv /tmp/ps5-agent-tests
. /tmp/ps5-agent-tests/bin/activate
python3 -m pip install playwright==1.62.0
export CHROMIUM=/usr/bin/chromium
make test-integration
```

The native desktop build also enables direct LAN access by default. Use a trusted test network with a private IPv4 address and isolated fixture data. Only temporary identities and local or intercepted provider responses are used. Test the separate Go executable as described below.

For Linux fault and endurance tests, use the C host build, GNU ld, `/proc`, a private IPv4 interface and a free port 3010. Run suites serially. For two-subnet coverage, set `REQUIRE_TWO_SUBNETS=1` on a host with two local private subnets. Model traffic in these tests uses fixtures. No paid key is required.

```sh
make test-sanitize                       # Linux host with ASan + UBSan, without exit-time leak detection
make test-reliability                    # resume, entropy, clock, storage, provider faults, startup, contention and LAN
make test-reliability SOAK_SECONDS=86400 # optional additional 24 hours of real elapsed time
# Optional Debian WebKitGTK smoke test with python3-gi, gir1.2-webkit2-4.1, libxtst6, xauth and xvfb
xvfb-run -a -s '-screen 0 1920x1080x24' /usr/bin/python3 tests/verify_webkit.py
```

For optional online source checks run `python3 tests/verify_references.py`. To test the live GitHub release, run `make host` and `python3 tests/verify_release_online.py`. It downloads, verifies, stages and reads back the latest stable ELF in a temporary directory with LAN disabled. The file is never executed. See the [review and fan parser comparison](PS5-REFERENCES.md#reproduce-the-comparison).

The accelerated day changes only the permission clock of a test binary. It cannot measure a day of real uptime, thermal behavior or power interruptions. Interrupted file writes can leave hidden `.agent-*` temporary files. These are ignored to avoid deleting unrelated files. Inspect them offline before deciding whether to remove them.

## Edit a file

On PS5, use **Open selected file** and approve writing back to the authorized path. The four steps below cover importing a separate file on a phone or computer.

1. In **Models**, choose a provider and enter a key. Wait for the catalog, select a model and save.
2. Open **Assistant** and select a UTF-8 text file up to 1 MiB. You can edit the draft directly.
3. For an AI edit, describe the change or choose a built-in skill (**Localize app strings** or **Organize storage inventory**). **Allow sending and generate draft** sends the text and instruction to the selected provider; usage may be charged.
4. Compare both texts. **Reject** cancels; **Allow once and download** saves an `edited-` copy.

## Console tools in the native service

[Current simulation and console test plan](SIMULATION-TESTS.md)

When you open **Assistant**, the console automatically reads its sensors and scans its workspace. The snapshot includes the console model, firmware, app-reported system version, uptime, CPU and SoC sensor 0 temperatures, fan duty, available bytes on the workspace volume, and files ordered by size. A missing reading appears as **Unavailable**. Select **Use snapshot with AI** to inspect the exact data and ask a question. The request goes to the selected provider when you approve sending it.

| Task | How to use it |
|---|---|
| Authorize a workspace file | Place the file or its folder under `/data/ps5-ai-agent/workspace/` and refresh. The first inventory creates this directory. The scan includes up to 1,024 directory entries and 12 nested levels. A partial scan is labelled. |
| Optional manual editor access with AI actions off | In File Manager, create `/data/ps5-ai-agent/console-files.txt`. Put one path relative to `/data/homebrew/` on each line, for example `my-app/config/settings.ini`. Refresh the inventory and select the displayed absolute path. Remove the line to revoke access. The service reads the first 64 lines, accepts lists up to 64 KiB, and requires group/other write permission to be off (e.g. mode 0644). The agent’s own directories are excluded. |
| Edit a console file | Select the entry, choose **Open selected file**, then edit or request an AI draft. Review the original and proposal. **Allow once and write back** replaces the existing file and rereads the result. If the source changed, reopen it. **Reject** leaves the original intact. |
| Edit fan settings | With an existing `fan_control.ini`, the first available USB slot from `/mnt/usb0` to `/mnt/usb7` takes priority, followed by `/data/fan_control.ini`. The selector shows the resolved path. Edit, for example, `show_status=1`. The agent verifies only the saved bytes. Check for a reload in **ps5-fan-control** separately. On recognized USB volumes the service skips a redundant mode change only when device, owner and permissions match. |
| Keep a separate copy | **Choose text file** uses the browser file picker. An approved change downloads an `edited-` copy. |

**Recovery and log review.** The service keeps the newest previous version in `backups/` and up to four earlier revisions in `history/` (`0700` directory, `0600` files). Backups contain plaintext and a target and content digest. Anyone authorized to read a target can also view its available history. Revoking a grant blocks access through the API but leaves the backup on disk. If backup validation or staging fails, the edit is blocked. The backup and target are replaced separately. Power loss across two volumes cannot be handled as one atomic transaction. Restore checks the current revision, previous revision, grant and active path again. A 409 means to reopen and review again.

Select **Review a file or log (read-only)** to ask about the original. Check for secrets before sending. Authorized `.log` files only allow analysis. The service rejects writes and restores to logs. The fan configuration shortcut proposes a change to `show_status` only. Approval and readback confirm the file contents. The live fan application must pick them up separately.

The status panel shows data-volume usage and the first active non-loopback IPv4 address if available. It omits that address from the AI snapshot. A local address alone cannot verify Internet access. Failed optional hardware readings are marked unavailable.

Workspace edits accept regular, single-link UTF-8 files up to 1 MiB with extensions `.ini .cfg .conf .toml .json .yaml .yml .txt .md`. The inventory skips hidden entries and symbolic links. Provider keys and pairing files live in sibling directories. Fan writes validate `enable`, `show_status`, `use_fahrenheit` (0 or 1), `interval` (1–3600 seconds), `target_temperature` (30–90 °C or 86–194 °F), and `xmb_target_temperature` (same range, or 0 to disable). An unsupported setting, duplicate key, or out-of-range value rejects the draft. Approved writes use a same-directory temporary file, a source revision check, and atomic rename.

The native C service implements these console APIs. The desktop C build exercises the same file operations. Hardware getters are PS5-specific. The Go desktop build offers browser-import editing. Run `make test-integration` with port 3010 free. The UI suite needs Python Playwright and Chromium (`CHROMIUM` can specify its executable). The tests use temporary files, HTTPS provider fixtures and simulated USB directories. Console 13.60 sensor readings, USB filesystem writes and live fan-app reload require hardware verification.

Interface references: [ps5-exporter telemetry](https://github.com/Marice/ps5-exporter/tree/0b0c5b0a43c3d7f20501a824c18b9b8a5fdf5368/src) · [ps5-fan-control configuration](https://github.com/owendswang/ps5-fan-control/tree/9879f4971897933f2097ea66ca083ff5db6377d6).

## Providers

| Provider | Endpoint | Protocol |
| --- | --- | --- |
| OpenAI / Codex | `api.openai.com/v1` | Responses for OpenAI model IDs containing `codex` in the native service, Chat Completions otherwise |
| Claude | `api.anthropic.com/v1` | Anthropic Messages |
| Grok | `api.x.ai/v1` | Chat Completions |
| DeepSeek | `api.deepseek.com/v1` | Chat Completions |
| 豆包 / Ark | `ark.cn-beijing.volces.com/api/v3` | Chat Completions |
| OpenRouter | `openrouter.ai/api/v1` | Chat Completions |
| Qwen / DashScope | `dashscope.aliyuncs.com/compatible-mode/v1` | Chat Completions |
| Kimi | `api.moonshot.ai/v1` | Chat Completions |
| Zhipu GLM | `open.bigmodel.cn/api/paas/v4` | Chat Completions |

Endpoints are fixed in `src/api.c`. Mbed TLS verifies servers against the embedded Mozilla CA bundle. Use a provider API key and a model ID available to that key. For a saved profile you can leave the key blank and save a new model. OpenAI Codex requests use `/v1/responses` with `store: false`. A ChatGPT or Codex session is not imported. Doubao uses the Ark API. The nine adapters were tested against local HTTPS fixtures. Live account access, quotas and model availability remain unverified.

**WorkBuddy Cloud.** The ELF embeds a browser-only build of Tencent’s SDK 0.1.4 with the WeChat Mini Program adapter removed. See [WorkBuddy setup](WORKBUDDY.md) for the four public fields of `workbuddy.json`, HTTPS registration and sign-in. It requires a configured cloud application that accepts the exact paired HTTPS origin and callback. The provider may decline a private IP. The OAuth session belongs to the paired browser, separate from native API keys. The local HTTP shortcut does not support this login. Personal subscription credits and real account access are unverified.

**Cursor and Doubao Work.** Choose the manual option to prepare text for copying into a signed-in application, then paste its full answer into the draft and review. No automatic call, account connection or session import occurs. The [Cursor SDK bridge](https://github.com/cursor/sdk-bridge/releases/tag/v1.5.7) has no verified PS5 binary. A supported personal Doubao Work authorization contract has not been confirmed.

**Settings** offers English, Simplified Chinese and system language, plus light, dark and system theme. Preferences are per browser. **Updates** checks the latest public GitHub release. Replacing the ELF is manual. **Models** loads the provider catalog automatically.

The assistant can interpret a snapshot, discuss several selected files and draft individual edits. Manual edits retain separate review. Chat can write directly when enabled. There is no general shell or arbitrary control of PS5 power, display, account or network settings.

## Storage and security

- Profiles are plaintext JSON protected by permissions: directories `0700`, files `0600`, written to a temporary file and renamed atomically. Files with wider permissions are refused.
- Keys must not contain CR/LF and are limited to 8192 bytes. Requests are limited to 8 MiB, documents to 1 MiB and provider responses to 8 MiB.
- Mbed TLS entropy comes from the kernel's `KERN_ARND` sysctl, with `/dev/random` as the PS5 fallback. Without either source TLS initialization fails.

## Limitations

- Firmware 13.60 hardware acceptance is pending. A v0.4.1 user reported a missing shortcut and a 404. Cross-compilation, ELF structure and the host build of the same code are verified; console start-up, the notification, the home screen shortcut, `/data` access, entropy and DNS on firmware 13.60 still need testing.
- The Media shortcut opens the local page while the service runs. Direct LAN access and optional mutual TLS have been exercised on the desktop C build. Real PS5 and phone testing is pending.

## Linux / Go build

The original Go implementation (`main.go`, `storage.go`) remains for Linux and desktop development and shares the web UI. Requires Go 1.22 or newer.

```sh
go test -count=1 ./...
mkdir -p dist
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -buildvcs=false -trimpath -o dist/ps5-ai-agent-linux-amd64.elf .
PS5_AI_AGENT_DATA_DIR="$HOME/.local/share/ps5-ai-agent" ./dist/ps5-ai-agent-linux-amd64.elf
```

The separate Linux ELF includes all nine provider adapters. The PS5 test archive contains Go source only, so build the Linux binary before running the Go browser suite. Its SHA-256 and regression results are in [TEST-RESULTS.md](TEST-RESULTS.md). The optional HTTPS listener is available in the native C service. Upgrading from `/data/homebrew/ps5-ai`: rename it to `/data/ps5-ai-agent` on the same filesystem; `PS5_AI_DATA_DIR` is still read by desktop builds.

## Licenses

Project code is licensed under MIT. The bundled WorkBuddy browser SDK includes Tencent and third-party MIT notices in `web/workbuddy-sdk.js`. The PS5 ELF statically links [Mbed TLS](https://github.com/Mbed-TLS/mbedtls) (Apache-2.0), [libmicrohttpd](https://www.gnu.org/software/libmicrohttpd/) (LGPL-2.1+; this repository's sources and build scripts allow relinking), [cJSON](https://github.com/DaveGamble/cJSON) (MIT) and the [Mozilla CA bundle](https://curl.se/docs/caextract.html) (MPL-2.0), and is built with the ps5-payload-sdk (GPLv3+).

---

## 简体中文

PS5 AI Agent 将 C 服务、双语网页、技能和媒体入口资源打包进一个 PS5 原生 ELF。主机独立运行，无需电脑常驻。生成草稿时通过互联网请求所选模型服务。保存的 Key 留在主机上，浏览器只能读到配置状态和模型名。

正常使用请加载 **`ps5-ai-agent.elf`**。若无法启动，请看[启动排查与独立诊断 ELF](STARTUP-CHECK.md#简体中文)。

**v0.5.3 更新**  手柄句柄失效后会尝试为当前用户重新打开手柄，快捷对话会读取最新设置。更换模型或预览已满时仍可打开文字对话，图片不会发送。网页脚本下载失败后会自动重试一次，关键脚本仍然不可用时会显示文件名和「重新加载」按钮。

**[下载 v0.5.3 正式版](https://github.com/farquer/ps5-ai-agent/releases/tag/v0.5.3)** 和同一发行页的 SHA-256 校验文件。本版面向 PS5 13.60，实机验收待完成。[PS5 实现依据与逐项限制](PS5-REFERENCES.md#简体中文) · [v0.5.0 模拟验证和实机清单](SIMULATION-TESTS.md) · [v0.4.2 历史记录](CONSOLE-TESTS.md)

### 在 PS5 上运行

1. 在 `ps5-ai-agent.elf` 及同名 `.sha256` 所在目录执行 `sha256sum -c ps5-ai-agent.elf.sha256`。macOS 可用 `shasum -a 256 -c ps5-ai-agent.elf.sha256`。选择 PS5 版，文件名不含 `linux`。
2. 用现有 Payload Manager 加载一次。诊断版先尝试写入 `boot.log` 并请求显示 `START` 通知，随后打开 `startup.log`。成功监听后请求系统显示版本和本机地址，局域网就绪时另报手机地址。端口绑定失败时请求显示重试提示。中文系统优先显示中文，语言接口不可用时回退英文。无需点击调试弹窗。通知可能被系统合并或隐藏，请同时检查 `startup.log` 和 `/api/status`。
3. 在 PS5 主屏「媒体」打开「PS5 AI 助手」或「PS5 AI Agent」。快捷方式指向 `http://127.0.0.1:3010/`，仅在服务运行时有效。重启主机后需先重新加载 ELF。进入「设置 → 连接与启动状态」，核对平台、版本和各入口状态。

本版对 [SDK v0.50 的六个目录相对文件接口](https://github.com/ps5-payload-dev/sdk/blob/4122b714c7e7a9449d403812b9d640bf7a55af3f/libc/syscalls.c#L1801-L1948)按 [FreeBSD amd64 约定](https://github.com/freebsd/freebsd-src/blob/releng/12.4/lib/libc/amd64/SYS.h)处理错误返回。升级 SDK 前需重新核对，构建检查会验证 ELF 中的适配代码。监听检查使用 [File Manager 也用到的套接字接口](https://github.com/owendswang/ps5-web-file-manager/blob/24e878dba9afb04885b2ffd825e14d803c4635b5/src/transfer.c#L243)，重试阈值由本项目设定。

### 手机、平板和电脑直连

加载 ELF 后，同一子网的浏览器直接打开 **`http://<PS5的IP>:3010/`**。例如 PS5 是 `192.168.1.50`，就输入 `http://192.168.1.50:3010/`，记得带 `http://`。**无需配对、密码、证书或常驻电脑。** PS5 本机和手机都用 3010，分别监听本机地址和内网地址。即使媒体图标暂未出现，也能独立测试手机入口。

- 查看 PS5 的局域网通知或「设置 → 连接与启动状态」中的实际地址。原生服务选择第一个已启用、子网掩码有效的私有 IPv4 接口，只接受该子网的连接。访客 Wi-Fi、终端隔离、不同 VLAN 都可能导致无法连接。
- **仅在可信内网使用，切勿将 3010 映射到公网。** 同一子网里能连接服务的设备都能读已授权文件和备份、批准写回、改模型设置、使用已有模型额度。审批用于确认编辑内容，不能验证操作者身份。HTTP 不加密，已保存的 Key 不会回显，但在手机输入新 Key 会明文传到 PS5，建议在主机页面录入。
- 如果只想在主机上使用，创建 `/data/ps5-ai-agent/lan/disabled` 后重新加载 ELF。移除该文件并重新加载即可恢复直连。九家 API Key 供应商均可用直连模式。可选的 [WorkBuddy 云应用登录](WORKBUDDY.md#简体中文)要求将局域网入口切换为 HTTPS。

日志、工作区和模型配置均在 `/data/ps5-ai-agent/` 下。系统快捷方式文件位于 `/user/app/AIAG03010/sce_sys/`。程序检查标题 ID、媒体分类、默认标题、本机 URL、512×512 PNG 的结构和校验码。缺失或空文件会补齐，不兼容的非空文件会先备份到项目数据目录，编号如 `param.json.1.bak`、`icon0.png.1.bak`。备份失败保留原文件，兼容的自定义标题和图标会保留。注册失败在下次启动时重试。

### 手机配置 GLM 与服务恢复

本版沿用 `/data/ps5-ai-agent/` 里的配置，不导入、不删除旧目录。从旧目录切换时需重新填写密钥并配置权限。请在可信子网内操作。

1. 手机打开「模型管理 → Zhipu GLM」，填写 API Key，等待自动拉取模型列表。从下拉框选择模型，点「保存密钥和模型」。保存后输入框会清空。主机以明文保存到 `providers/zhipu.json`，权限为 `0600`，请勿分享此文件。
2. 使用已保存的 Key 时保持密钥框为空，打开模型管理自动拉取列表，也可点「从供应商刷新模型」重试。供应商暂时不可用时可先单独保存 Key。新模型必须从列表中选择。测试生成可能产生费用。
3. 主机明确禁用模型时，在 PS5 本机「设置 → 主机文件与模型权限」中调整。策略读取失败时会阻止发送，并显示 `directory`（目录）、`open`（打开）、`metadata`（文件类型、权限或大小）、`read`（读取）或 `format`（内容格式）。首次使用且策略文件不存在时使用内置默认值。连接、策略、密钥存储与供应商错误分别显示。

服务运行期间每 5 秒检查监听状态，约每 15 秒探测本机 HTTP。首次检查成功后，连续两次检测到监听丢失，或连续三次本机 HTTP 无响应时，程序会尝试重建对应监听。进程已退出时仍需重新加载。如果两端同时断开，请记下时间，查看 `startup.log` 和 `startup.previous.log` 中的运行记录、重建提示和端口绑定错误。主循环每 60 次（约 5 分钟）记录一次运行状态。这些检查不会调用模型。

### 用对话操作主机

1. 从 PS5 媒体图标打开「设置 → AI 主机操作」，选择「写入前询问」（首次安装默认）、「允许直接修改」、「只读」或「禁止」，然后保存。前两种都能直接读取，前者只在写入、撤销或待机前询问一次，后者跳过确认。「只读」拒绝修改，「禁止」禁用主机工具。原来明确保存的策略会保留。需允许模型请求，写入时请取消勾选「仅允许读取主机文件」。全局权限保存在 `/data/ps5-ai-agent/policy.json`，仅主机本机能更改。
2. 在 PS5 或手机 `http://<PS5-IP>:3010/` 进入「对话与记忆」。聊天和主机操作都点「发送」。输入「检查系统版本」或「查看主机状态」可直接读取主机返回值。复杂任务先选好模型，模型可申请读取指标、综合诊断、查看文件或提出修改。页面负责调度，主机原生服务执行和校验权限。无需选择文件或逐个授权路径。
3. 首次测试可按下节创建示例文件。输入「把 agent-sample.ini 里的 language=en 改成 language=zh，其他行不变」。如出现确认卡，核对变化后点「允许一次」。检查「已写入并回读」、实际路径和修改前后内容。点「撤销上次 AI 修改」可恢复原文，也可稍后通过文件历史恢复。应用可能需要重启或重新加载配置。

支持自动查找已有文件，包括 `/data/ps5-ai-agent/workspace/` 内的文本和配置、`/data/homebrew/<应用>/` 下的配置（`.ini`、`.cfg`、`.conf`、`.toml`、`.json`、`.yaml`、`.yml`），以及下文说明的当前 `fan_control.ini`。每条指令最多处理一个 64 KiB 以内的 UTF-8 文件。目标不明确时，可以补充应用名或文件名。服务会在写入前重新核对权限和文件版本，备份后写入并回读。回读能确认磁盘内容，设置何时生效由目标应用决定。

**仅在可信内网使用。** 同网段任何设备都能使用已保存的 Key 并自行提交确认。页面提示没有身份验证功能。模型辅助操作最多发起五次模型请求，可能发送问题、主机读数、候选路径（最多 160 条）和目标文件原文。写入确认发生在模型读取文件之后。操作和图片对话不加入共享记忆或后续普通对话上下文。凭据过滤无法识别所有秘密，请把敏感文件移出支持范围。手动编辑器的权限独立管理。

**核对修改。** 在「写入前询问」下可滚动确认卡查看完整的替换内容，包括较长的配置值。点「取消」、按 Escape 或离开对话页可取消等待中的确认。即使选择手动模式也能直接查版本、看主机状态。Cursor 和豆包工作仍需手动传递模型问题。

**待机。** 直接发送「开启待机模式」。只输入「待机模式」这个话题不会触发待机。只有用户明确输入的命令可以请求待机。系统接受请求后连接可能在收到回复前断开，请查看主机指示灯。接口返回成功只能证明请求已提交。当前不支持任意系统设置、模拟手柄控制、Shell 或无人值守任务。

**当前画面。** 选择已识别的视觉模型，如 `glm-4.5v`。点「＋」或发送「截取当前画面」，在 45 秒内使用手柄 Create 截图快捷键。看到预览后点「发送截图」才会把截图和本次问题发给供应商。可取消预览，相册会保留原图。服务在 `/user/av_contents/photo` 下查找新生成的 JPEG 或 PNG，最大 4 MiB。搜索有数量和深度限制，超大相册可能漏掉新图。纯文本和未确认支持图片的模型会在读取和上传前被拒绝，支持列表见 `src/device.c`。暂不支持 HDR JPEG XR、受保护内容及实时视频。待实机确认的部分见[实现依据](PS5-REFERENCES.md#简体中文)。

### PS5 快捷对话（实验功能）

1. 在 PS5 本机通过媒体图标打开「设置 → 快捷对话」，勾选「启用手柄快捷键」，选择组合键、位置和不透明度，保存。需允许 AI 主机操作，手柄监听默认关闭。只有本机回环页面能配置和领取快捷请求。`/data/ps5-ai-agent/quick-chat.json` 只存偏好以及可选的供应商、模型名称，不存 API Key。
2. 需要截图时，先在「模型管理」保存已支持的视觉模型，例如 `glm-4.5v`，再勾选「唤起时等待新截图」并保存快捷设置。先松开组合键，再同时按住 **L1 + R1 + △** 至少 0.7 秒。△ 可换成 □ 或 R3。保持目标画面，看到提示后按默认截屏键位在 **12 秒内长按 Create**。系统自动截图也可能进入相册，请核对预览，点击「发送截图」才会上传。原图保留在相册。未领取的请求 45 秒后失效。
3. 在助手页面内也能按 **Ctrl + Shift + 空格** 或点「打开快捷对话」。页面内调用截图时使用常规的 45 秒 Create 提示。按 **Esc**、点「关闭」或在浏览器支持标准手柄时按 ○ 关闭浮窗，清除预览。使用 PS5 系统操作返回游戏。
4. 浮窗位于助手页面内。游戏中若系统允许后台读取手柄，程序会请求打开 PS5 系统浏览器中的 `127.0.0.1:3010`。游戏也可能响应同一组按键。13.60 上的后台按键、浏览器唤起、返回焦点与截图时序都需实机验证。没有游戏画面叠加层或静默录屏。若游戏中无法触发，可以从媒体图标打开助手，或在手机对话页先点「＋」，再在 PS5 上按 Create 截图。

监听会跟随前台用户，优先复用已有手柄句柄。换用户或重连手柄后请先松开全部组合键，再重新按住。截图时如果同一账号检查耗时过长，程序丢弃图片，仍可打开文字对话。检测到换号、退出登录或待机恢复时，旧请求失效。

用手机更换视觉模型后，在 PS5 本机选择相同供应商和模型，重新保存「设置 → 快捷对话」。已有 8 张待处理预览时，请先发送或取消一张再试。手动截图在 45 秒内持续检查，到期后立即释放相册。回到浏览器缓存的页面时，会重试尚未确认的撤销操作。

同一时间只允许一项请求等候 Create。停止轮询 8 秒后，其他请求可以接手。每张预览的凭证只能使用一次，绑定图片内容、供应商、模型、权限版本以及本机或局域网入口。连续 60 秒未成功校验后凭证失效。断网取消时若提示主机尚未确认，请保持页面打开以便重试。关闭页面时会尝试撤销，但无法保证送达。重试请求不带截图和密钥。局域网直连仍信任同一子网的所有设备。

安装下文测试依赖并释放 3010 端口后，运行 `make test-quick` 单测此功能。该测试单独链接手柄和浏览器模拟接口，使用临时相册与 HTTPS 模型服务，模拟接口不会编入 PS5 ELF。[版本回归测试](tests/verify_release_regressions.py) 包含两轮按真实时间运行的 45 秒截图检查。

### 在主机上验证首次写回和恢复

选择「主机助手 → 创建测试文件并打开」。工作区没有 `agent-sample.ini` 时才提供创建入口。按钮只创建 `workspace/agent-sample.ini` 并回读核对，文件已存在时直接在清单里打开。全程无需联网、证书或模型 Key。

1. 把 `title=Start` 改成 `title=Test`，先预览并拒绝，确认磁盘上仍是 `Start`。
2. 再次预览并允许一次写回，重新打开核对 `Test`。
3. 选择「预览恢复上一版」，核对目标和两个版本。允许一次恢复后应变回 `Start`。被替换的 `Test` 成为新的恢复点，服务重启后也能恢复。

**主机浏览器。** 通过方向键移动焦点并选择控件。PlayStation 布局隐藏浏览器文件选择、剪贴板复制和下载操作。直接编辑已授权主机文件，使用文本输入技能，在页面查看诊断 JSON 与已核验版本的暂存路径。需要选取浏览器文件、保存下载或向 Cursor 或豆包工作手动传递文本时，使用手机或电脑打开同一服务。浏览器标识只影响界面。即使有历史登记记录，也不会覆盖明确属于其他应用的标题文件。

**从待机恢复。** 进程留存时，如果收到恢复信号或检测到单次休眠间隔超过十秒，服务会重新建立监听，即使 IP 没变也会处理。检测到恢复时会撤销临时写权限。重连后检查 `/api/status`。进程已被结束时需要重新加载。

### 媒体页没有图标或访问出现 404

重新加载前先保留 `/data/ps5-ai-agent/startup.log`。目录可写时会保留上一份私有日志 `startup.previous.log`。新日志记录版本、HTTP 监听、局域网地址和媒体入口注册结果。无日志时核对加载器结果、校验和及数据目录权限。本机端口绑定失败每 5 秒重试。模型 TLS 按需初始化。局域网监听和本机页面独立重试。

- PS5 本机访问 `http://127.0.0.1:3010/api/status`。手机访问 `http://<PS5的IP>:3010/api/status`。预期 `service=ps5-ai-agent`、`platform=PS5`、`version=v0.5.3`、`local=ready`。当次新注册成功为 `shortcut=registered`，只读到历史回执为 `shortcut=cached`。都需查看媒体页确认图标。默认应为 `lanMode=direct`、`lan=ready`，`lanUrl` 应与 PS5 地址一致。若显示 `lan=waiting`，检查 PS5 是否取得内网 IPv4、3010 是否被占用。程序每 5 秒重试。
- 首页应返回 HTTP 200。这个版本即使遇到未知路径也会附带 `X-PS5-AI-Agent` 响应头。仅凭 v0.4.1 的 404 无法判断当时响应的是哪个服务和路径。
- `local=retrying` 表示本机监听失败。在成功监听回环 3010 前不新登记图标。旧图标仍可能打开占用该地址的其他服务，输入密钥前请核对服务标识。`shortcut=failed` 时检查日志中的注册错误码。`launcher.registered` 只表示曾登记成功。如果可以打开本机页面，进入「诊断」确认重试登记本项目的 `AIAG03010` 图标。系统可能不提供单应用登记接口。如果本机页面也打不开，可以只删除本项目目录下的 `launcher.registered` 回执，再重新加载。
- 仅限可选的 WorkBuddy HTTPS 模式。`key_permissions` 时检查私钥文件及权限。`certificate_ip_mismatch` 时核对证书和 IP。`key_mismatch`、`client_ca_invalid` 时核对五个配对文件是否齐全并来自同一批。`certificate_time` 时检查主机时间与证书有效期。`bind` 时检查主机网卡地址和端口占用。


### 新增功能与权限

| 需求 | 操作和限制 |
| --- | --- |
| 检查启动与主机状态 | 打开「诊断」，查看各阶段耗时和错误码、本机和局域网监听、图标与目录权限。页面可见时每 15 秒采样 CPU、SoC 温度、剩余空间、运行时长和 IPv4 状态，当前标签页保留最近 40 次。导出的 JSON 过滤 IP、文件正文和密钥。原始日志可能含内网地址。 |
| 检查模型 | 在「模型管理」输入密钥或使用 PS5 已保存的密钥。先验证目录权限，再按需发送固定短问题验证生成权限和延迟。生成测试可能计费，不附带聊天、项目资料或文件。 |
| 对话与主机操作 | 在「对话与记忆」统一点「发送」。勾选「附带上下文」可为本条消息附加项目、偏好和最近的普通对话。 |
| 记忆 | 明确保存项目说明和偏好。勾选记录并保存后，才开始保存后续对话。最多 12 轮，总文件不超过 128 KiB。项目说明和单个问题各限 4096 字节，偏好限 2048 字节，单条保存的回答限 16384 字节，均按 UTF-8 计算。保存被拒时保留上次成功记录。 |
| 多文件处理 | 在「文件管理」刷新并搜索已授权清单，最多选择 6 个文本文件。预览后按需联合分析或逐个生成修改草稿。联合分析只发送编号与正文，合计输入不超过 1 MiB。逐个比较和确认写回。某项冲突会阻止该项，先前成功的项目仍有效。 |
| 历史与审计 | 从目标文件的版本列表选择任一可用备份，核对差异后恢复。每个目标最多保存 5 版。操作记录最多 100 条，按现有权限和目标状态过滤，可筛选失败操作，记录中不含文件正文。 |
| 权限 | 用 PS5 本机页面进入「设置」，限制范围和相对目录，如工作区的 `games/translations` 或已授权应用的 `Example/settings`。只能收窄原有文件授权。可关闭模型请求或设置文件只读。保存只读策略后可以临时放行一次成功写入或 30 分钟，仍逐笔审批，可随时撤销。重启或 30 分钟到期后失效，所有已连接设备共享该授权。 |
| 技能中心 | 查看技能正文、启停、导入、对照更新和恢复内置版本。按英文示例使用四行头部和非空正文，UTF-8 文件上限 16 KiB。可添加 8 个以 `user-` 开头的自定义技能。安装前在主机确认提示词，不执行脚本。 |
| 检查更新 | 在「更新中心」点「检查更新」。有更新的稳定版且 GitHub 提供 SHA-256 时，「立即更新」才可用。 |
| 立即更新 | PS5 本机会核验 ELF 并暂存到 `updates/`，保留最近两份。请通过加载器加载显示的文件路径使新版生效。手机端会下载核验后的文件到手机。 |

项目目录新增 `policy.json`、`memory.json`、`skills/`、`history/`（含 `audit.json`）和 `updates/`。备份继续保存在 `backups/`。**保存的记忆为明文，任何可连接本服务的设备都能查看和修改。** 请勿填写密钥，常见密钥格式检查无法覆盖所有敏感内容。取消记录并保存会清除已保存的对话。「清除全部记忆」还会清空项目说明和偏好。其他标签页已加载的副本可能仍在内存中。

文件只读策略限制主机文件操作。模型配置和共享记忆分别管理。更改权限、启停或安装技能、图标重试和 ELF 暂存只允许通过本机回环地址确认。默认 HTTP 直连没有设备身份验证，同网段客户端可以自行提交审批。关闭模型请求无法收回其他设备已读取的数据，请只在可信网络使用。
### 构建 PS5 ELF

可在 macOS 或 Linux（x86-64 / arm64）上构建。

| 依赖 | 说明 |
| --- | --- |
| [ps5-payload-sdk](https://github.com/ps5-payload-dev/sdk/releases/tag/v0.50) | 本次使用 `v0.50`，解压到任意目录并设置 `PS5_PAYLOAD_SDK`。 |
| 含 `clang` 和 `ld.lld` 的 LLVM | 18 或更新版本，SDK 通过 `LLVM_CONFIG` 查找。 |
| `make`、`bash`、`curl`、`python3`、`pkg-config`、`tar` | libmicrohttpd 的 configure 需要 `pkg-config`。 |

在源码根目录执行以下命令。Ubuntu 24.04 可直接使用下列步骤，SDK 目标目录应为空。

```sh
sudo apt-get update
sudo apt-get install -y build-essential clang-18 lld-18 llvm-18 make curl unzip python3 pkg-config libdigest-sha-perl bzip2
export LLVM_CONFIG=/usr/bin/llvm-config-18
mkdir -p "$HOME/opt"
curl -fL -o ps5-payload-sdk.zip https://github.com/ps5-payload-dev/sdk/releases/download/v0.50/ps5-payload-sdk.zip
echo "2993a69e52fea04a32bf1753318fc60b3f918ab635bdf946870e7d1849557bb2  ps5-payload-sdk.zip" | shasum -a 256 -c - || exit 1
unzip -q ps5-payload-sdk.zip -d "$HOME/opt"
export PS5_PAYLOAD_SDK="$HOME/opt/ps5-payload-sdk"
chmod +x scripts/*.sh
make
(cd dist && shasum -a 256 -c ps5-ai-agent.elf.sha256)
```

macOS 将开头的 apt 安装步骤和 `LLVM_CONFIG` 设置替换为下列命令，再从 `mkdir -p` 开始执行。

```sh
brew install llvm@18 pkgconf
export LLVM_CONFIG="$(brew --prefix llvm@18)/bin/llvm-config"
```

构建流程如下。

1. `scripts/deps.sh` 下载固定版本源码到 `.deps/cache`，SHA-256 不符即中止：Mbed TLS 3.6.8、libmicrohttpd 1.0.11、cJSON v1.7.19、curl.se 提供的 2026-12-03 版 Mozilla CA 证书包。
2. 交叉编译 Mbed TLS 与 libmicrohttpd 静态库到 `.deps/ps5`，Mbed TLS 的配置改动在 `src/mbedtls_user_config.h`。
3. `scripts/gen-assets.py` 把 `web/`、`launcher/`、`skills/*/SKILL.md` 和 CA 证书包生成为 `gen/assets.c`。
4. 用 `prospero-clang` 编译（`-Os`、ThinLTO、`-Wall -Wextra -Werror`），链接时 `--gc-sections --strip-all`。
5. `scripts/verify-elf.sh` 校验产物并生成 `dist/ps5-ai-agent.elf.sha256`。

产物为 `dist/ps5-ai-agent.elf`。GitHub 发布附件使用 SDK v0.50 和 Clang 18。独立的云端构建使用 Zig 提供的 Clang 20.1.2。不同工具链的哈希可能不同。如需复现独立的云端构建，可在干净的源码目录按英文折叠说明使用 `ziglang==0.15.2`。

以 `-rc.N` 结尾的标签发布为预发行版。下载后使用同一版本附件中的校验文件。发行版由 `.github/workflows/release.yml` 生成：推送 `v*` tag 后，在 Ubuntu 24.04 上安装 clang/lld 18，下载 SDK v0.50 并校验 SHA-256，执行 `make` 与 `make test-host`，再把 `ps5-ai-agent.elf` 及其 `.sha256` 上传到 GitHub Release。

### 产物校验

`make verify`（已包含在 `make` 中）检查：ELF 魔数、64 位小端、OS ABI（clang 18 写入 SYSV `0`，clang 20+ 写入 FreeBSD `9`，与 SDK 官方样例一致）、`ET_DYN` 类型、x86-64 架构、存在 `PT_DYNAMIC` 且无 `PT_INTERP`、内嵌网页/技能/CA 证书包/供应商地址/启动器文件、不含桌面专用代理代码，以及 `DT_NEEDED` 为 `libkernel_web`、`libSceLibcInternal`、`libSceNet`。媒体安装模块改为按需加载。所有导入符号在链接时由 SDK 存根解析。`llvm-objdump` 会提示动态段未以 `DT_NULL` 结尾，SDK 自带的 `hello_world` 样例同样如此。链接使用基于内容的 build ID，相同工具链两次清理构建得到逐字节相同的 ELF。

### 桌面构建与测试

同一套 C 代码可编译为桌面版，无需主机即可测试：`make host` 生成 `dist/ps5-ai-agent-host`，`make test-host` 运行原生接口、启动、通知和媒体登记的测试。测试通过本地 CONNECT 代理把供应商流量导向 HTTPS 测试服务（证书经 `SSL_CERT_FILE` 信任，仅桌面版支持），覆盖主机工具以及原有回归项目，包括静态资源、来源/Host/内容类型拦截、输入上限、请求头注入、九家供应商的模型列表/编辑/请求结构、技能注入、分块响应、供应商错误、文件权限、重启后保留配置、拒绝不受信任证书。构建桌面 C 服务后，运行 `python3 tests/verify_lan.py` 验证配对流程。独立的 `tests/verify_elf.py` 用 Playwright 验证仓库中的 Go 可执行文件。

完整回归需要 Linux iproute2、Node 20+、OpenSSL 3、Python Playwright 和 Chromium。参考英文部分安装依赖，保持本机与非回环 IPv4 的 3010 端口空闲，执行 `make test-integration`。它依次运行原生 C 桌面服务、启动和媒体入口、读数、HTTP 直连、可选双向 TLS、WorkBuddy SDK、离线首次启动、手机页面和端到端授权流程。桌面 C 版也默认开启内网直连，请在可信的私有 IPv4 网络测试。外部供应商由测试服务模拟。Go 可执行文件另行测试。

可选执行 `python3 tests/verify_references.py` 联网复核源码引用。执行 `make host` 后可用 `python3 tests/verify_release_online.py` 请求真实 GitHub 稳定版。该测试关闭局域网，在临时目录下载、核验、暂存并回读 ELF，全程不会执行下载的文件。对照上游风扇解析器的命令见[复现方法](PS5-REFERENCES.md#reproduce-the-comparison)。

串行执行测试，保持 3010 空闲。`make test-sanitize` 用 ASan 和 UBSan 复测桌面 C 服务，不做退出时泄漏检查。`make test-reliability` 会验证唤醒恢复、随机源、模拟 24 小时授权计时、磁盘和模型故障、重启、并发写入和断网恢复。`make test-reliability SOAK_SECONDS=86400` 额外执行真实 24 小时桌面持续运行。WebKitGTK 依赖和启动命令见英文部分。加速时钟仅用于测试权限模块，不能代表真实 24 小时运行、温度或断电表现。强制终止写入可能留下隐藏的 `.agent-*` 暂存文件。为避免误删，程序会忽略这些文件。

### 编辑文件

在 PS5 上请用「打开所选配置或文本」，确认后写回授权路径。以下四步适用于手机或电脑上导入独立文件。

1. 在「模型管理」选择供应商、填写 API Key，等待列表自动加载，选择模型并保存。
2. 在「主机助手」选择不超过 1 MiB 的 UTF-8 文本文件，可直接编辑草稿。
3. 填写修改要求或选择内置技能（「本地化应用文本」「整理存储清单」）。点击「允许发送并生成草稿」后，原文和要求发往所选供应商，可能产生费用。
4. 对照原文与草稿：「拒绝」取消，「允许一次并下载」保存带 `edited-` 前缀的副本。

### 原生服务的主机工具

[本次模拟测试与实机验收清单](SIMULATION-TESTS.md)

进入「主机助手」会自动显示型号、固件版本、应用报告的系统版本、开机时长、CPU 和 SoC 0 号传感器温度、风扇占空比、工作区所在卷的可用字节，以及按大小排序的文件。读取失败的指标显示为「不可用」。点击「用此快照咨询 AI」可以先核对将要发送的内容；批准发送后，页面显示模型的解读。

| 操作 | 使用方法 |
|---|---|
| 授权工作区文件 | 将文件或文件夹放在 `/data/ps5-ai-agent/workspace/` 中并刷新。第一次读取目录时会创建工作区。单次最多扫描 1,024 个目录项和 12 层子目录，达到限制时标记清单不完整。 |
| 关闭 AI 主机操作时可选的手动编辑权限 | 用 File Manager 创建 `/data/ps5-ai-agent/console-files.txt`。每行填写一个相对于 `/data/homebrew/` 的路径，例如 `my-app/config/settings.ini`。刷新后选中显示的完整路径即可编辑，删除该行即可收回授权。授权清单最大 64 KiB，读取前 64 行，权限可设为 0644，组和其他用户不能有写权限。Agent 自身目录不在授权范围内。 |
| 修改主机文件 | 选中文件，点击「打开所选配置或文本」，手动编辑或让 AI 生成草稿。对照原文后点击「允许一次并写回」，服务替换原文件并回读核对。文件已变化时需要重新打开。「拒绝」会保留原文。 |
| 修改风扇应用设置 | 页面查找已有的 `fan_control.ini`，按 `/mnt/usb0` 至 `/mnt/usb7`、最后 `/data/fan_control.ini` 的顺序选取。选项显示完整路径。例如可将 `show_status` 改为 `1`。页面只确认文件写入。请在 **ps5-fan-control** 中另行检查是否重载。在已识别的 USB 卷上仅当设备、所有者和权限完全一致时才会跳过重复的权限设置。 |
| 导出独立副本 | 「选择文本文件」打开浏览器文件选择器，批准后下载带 `edited-` 前缀的副本。 |

**备份与日志分析。** 最近一版保存在 `backups/`，另可在 `history/` 保存 4 个较早版本。目录权限 `0700`，文件权限 `0600`，内容含明文、目标与内容摘要。能读原文件的配对用户也能查看其备份。撤销授权会阻止从 API 访问，磁盘备份仍保留。备份校验或暂存失败会阻止写入。备份和目标分别替换，跨卷操作不保证断电时两者同时提交。恢复前重新核对授权、实际路径、当前版本及备份版本。收到 409 请重新打开并审核。

选择「只读分析文件或日志」后，可询问原文中的问题。发送前先确认没有隐私或密钥。已授权的 `.log` 只能分析，服务端拒绝写回与恢复。风扇应用设置提供单独的状态显示预览按钮，只提议修改 `show_status`。回读成功说明文件已更新，应用是否重载还需实机核对。

状态页显示数据卷占用和首个可用的非回环 IPv4 地址。发送主机快照时会移除本机 IP 字段。有本机地址不能证明外网可用。可选硬件读数缺失时显示「不可用」。

工作区支持扩展名为 `.ini .cfg .conf .toml .json .yaml .yml .txt .md` 的 UTF-8 普通文件，单文件上限 1 MiB。目录扫描跳过隐藏项和符号链接，并排除具有多个硬链接的文件。供应商密钥和配对证书存放在工作区之外。风扇配置支持 `enable`、`show_status`、`use_fahrenheit`（0 或 1）、`interval`（1–3600 秒）、`target_temperature`（30–90 °C 或 86–194 °F）及 `xmb_target_temperature`（范围相同，0 表示禁用）。服务会拒绝未知参数、重复参数或越界值。写回时校验原文版本，写入同目录临时文件后原子替换。

原生 C 服务提供上述接口。桌面 C 版可以验证文件读写，PS5 专用读数需在主机上验证。Go 桌面版支持浏览器导入编辑。复测时保持 3010 端口空闲，执行 `make test-integration`。网页测试需要 Python Playwright 和 Chromium，可用 `CHROMIUM` 指定浏览器路径。测试使用临时文件、本地 HTTPS 模型服务和模拟 USB 目录。13.60 真机传感器读数、USB 文件系统写入以及风扇应用实际重载效果仍待实测。

接口依据见 [ps5-exporter 传感器实现](https://github.com/Marice/ps5-exporter/tree/0b0c5b0a43c3d7f20501a824c18b9b8a5fdf5368/src) 和 [ps5-fan-control 配置实现](https://github.com/owendswang/ps5-fan-control/tree/9879f4971897933f2097ea66ca083ff5db6377d6)。

### 供应商

已接入 OpenAI / Codex、Claude、Grok、DeepSeek、豆包 / Ark、OpenRouter、通义千问（DashScope）、Kimi、智谱 GLM。地址固定在 `src/api.c`，Mbed TLS 按内嵌 Mozilla 证书包校验。九种适配器均使用本地 HTTPS 测试服务验证。真实账号的模型权限、额度和可用性还需实测。

使用供应商的 API Key 和该 Key 可用的模型 ID。已经保存 Key 后可以留空密钥栏，只修改并保存模型。原生版在 OpenAI 模型 ID 包含 `codex` 时使用 `/v1/responses` 并设置 `store: false`，其余 OpenAI 模型使用 Chat Completions。无法直接复用 ChatGPT 或 Codex 登录态。豆包模型使用火山方舟 API。

**WorkBuddy 云应用。** ELF 内嵌基于腾讯 SDK 0.1.4 的浏览器版本，已移除微信小程序模块和公开 AppID。按[中文配置步骤](WORKBUDDY.md#简体中文)提供 `workbuddy.json` 的四个公开字段，使用已配对的 HTTPS 浏览器登录。需要有模型权限的云应用，并且腾讯允许登记该内网 IP 和 3010 端口的确切来源和回调地址。会话由当前浏览器的 SDK 管理，和 PS5 上的供应商 Key 分开。本机 HTTP 快捷方式不支持此登录。个人会员积分能否沿用尚未验证。

**Cursor 和豆包工作。** 选择带「手动传递文本」的选项，在「主机助手」生成并核对可复制的内容，手动粘贴到已登录的应用。修改文件时粘回完整回复并审核。此流程没有自动调用、账号直登或读取现有会话。[Cursor SDK 桥接程序](https://github.com/cursor/sdk-bridge/releases/tag/v1.5.7) 暂无已确认的 PS5 版本，未核实豆包工作个人账号可用的第三方授权接口。

「设置」支持中文、英文、跟随系统，以及浅色、深色、跟随系统，偏好按浏览器保存。「更新中心」查询 GitHub 最新公开稳定版本，需要手动替换 ELF。「模型管理」自动获取模型列表，支持下拉选择。

主机助手可以解释快照、联合分析多个文件、逐个生成草稿。手动编辑保留独立审批。启用直接修改后，对话可以自动写回。没有通用 Shell 或任意改变电源、显示、账号和网络等 PS5 系统设置的接口。

### 存储与安全

- 配置为明文 JSON，靠权限保护：目录 `0700`、文件 `0600`，先写临时文件再原子重命名；权限过宽的文件拒绝读取。
- Key 不得含换行，最长 8192 字节；请求上限 8 MiB，文档 1 MiB，供应商响应 8 MiB。
- Mbed TLS 熵源为内核 `KERN_ARND` sysctl，PS5 上回退 `/dev/random`，两者都不可用时 TLS 初始化失败。

### 已知限制

- 13.60 真机验收仍待完成。已有用户反馈 v0.4.1 加载后未见快捷方式、访问返回 404。已验证交叉编译、ELF 结构和同一代码的桌面版；13.60 固件上的启动、通知、主屏快捷方式、`/data` 读写、熵源和 DNS 仍待实测。
- “媒体”快捷方式可在服务运行期间打开本地页面。原生服务的 HTTP 直连与可选 HTTPS 已在桌面 C 构建验证，PS5 和真实手机仍待实测。

### Linux / Go 版本

原 Go 实现（`main.go`、`storage.go`）保留用于 Linux 和桌面开发，与原生版共用网页。构建命令见英文部分 *Linux / Go build*。仓库中的 Linux ELF 已包含九家供应商。PS5 复测压缩包仅附 Go 源码，运行 Go 网页测试前需先构建 Linux ELF。产物哈希及对应测试结果见 [TEST-RESULTS.md](TEST-RESULTS.md)。可选 HTTPS 入口由原生 C 服务提供。从 `/data/homebrew/ps5-ai` 升级时，在同一文件系统中将其重命名为 `/data/ps5-ai-agent`。

### 许可证

项目代码为 MIT。内嵌的 WorkBuddy SDK 在 `web/workbuddy-sdk.js` 中保留腾讯与第三方 MIT 许可说明。PS5 ELF 静态链接 Mbed TLS（Apache-2.0）、libmicrohttpd（LGPL-2.1+，本仓库提供完整源码与构建脚本以便重新链接）、cJSON（MIT）和 Mozilla CA 证书包（MPL-2.0），并使用 ps5-payload-sdk（GPLv3+）构建。
