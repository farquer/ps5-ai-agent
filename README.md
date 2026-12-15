# PS5 AI Agent

<img src="launcher/icon0.png" width="144" height="144" alt="AI Agent with a PS5 silhouette">

**[简体中文](README.zh-CN.md)** · [Run on PS5](#run-on-the-ps5) · [Build](#build-the-ps5-elf) · [Tests](#desktop-build-and-tests) · [Project layout](#project-layout)

PS5 AI Agent is a bilingual file and status assistant built for PS5. The native C service, UI, skills and shortcut assets are bundled in one ELF. No companion service is needed. Model requests use the chosen provider's API over the internet. Saved API keys stay on the console and are never returned to the browser.

Load **`ps5-ai-agent.elf`** for normal use. If the service does not start, see [startup checks and the optional diagnostic ELF](docs/STARTUP-CHECK.md).

**New in v0.5.7**  Find PS5 files in chat, attach them to a message and review or restore earlier versions. Try “Find config files” or tap **Files**. No paths to type.

**[Download v0.5.7](https://github.com/farquer/ps5-ai-agent/releases/tag/v0.5.7)** and its matching SHA-256 file. This release targets PS5 13.60. Console testing is pending. See the [v0.5.0 simulation report and device checklist](docs/reports/simulation-v0.5.0.md) and [earlier v0.4.2 results](docs/reports/acceptance-v0.4.2.md).

## Run on the PS5

1. Check `ps5-ai-agent.elf` against `ps5-ai-agent.elf.sha256`. In the directory containing both files, run `sha256sum -c ps5-ai-agent.elf.sha256` or `shasum -a 256 -c ps5-ai-agent.elf.sha256`. Use the PS5 file named `ps5-ai-agent.elf`.
2. Load the PS5 ELF once in your existing payload manager. The payload attempts `boot.log` and a `START` notice before opening `startup.log`. Once listening, the service requests a version and loopback URL notice. A bind failure triggers a retry notice. On a connected private network the service also requests a notification showing the phone URL. The PS5 may suppress or coalesce system notifications. There is no interactive debug dialog. Check `startup.log` and `/api/status` even if no notice appears.
3. Open **Media → PS5 AI Agent** on the console. The shortcut opens `http://127.0.0.1:3010/` while the payload runs. Load it again after rebooting. Under **Settings → Connection and startup**, check the platform, version and listener status.

### Open from a phone, tablet or computer

Load the ELF, then open **`http://<PS5-IP>:3010/`** in a browser on the same subnet. For example, enter `http://192.168.1.50:3010/` with your PS5’s own IP. Include `http://`. No pairing, password, client certificate or companion process is needed. The PS5 shortcut and other devices use port 3010 on different addresses. The phone can connect even if the shortcut has not appeared.

- Check the LAN notification or **Settings → Connection and startup** for the URL. The native service binds to the first active private IPv4 interface with a valid subnet mask and accepts clients on that subnet. Guest Wi-Fi, client isolation or a different VLAN may block access.
- **Use a trusted private network only.** Anyone on that subnet who can reach the service can read authorized files and backups, approve writes, change model settings and spend model credits. Approval is an editing step, not proof of identity. HTTP is unencrypted. Saved keys are never returned to browsers, but a key typed on a phone travels to the PS5 in plaintext. Enter keys on the console when possible. Do not forward port 3010.
- To limit access to the console, create `/data/ps5-ai-agent/lan/disabled` and reload the payload. Remove that file and reload to enable direct access. [WorkBuddy Cloud sign-in](docs/WORKBUDDY.md) is optional and requires switching the LAN listener to HTTPS. The nine API-key providers work in direct mode.

App data, logs, workspace and provider profiles live under `/data/ps5-ai-agent/`. PS5 shortcut files are the exception. The service checks the title ID `AIAG03010`, Media category, default title, local URL and 512×512 PNG chunks and checksums in `/user/app/AIAG03010/sce_sys/`. It restores missing or empty files and backs up incompatible nonempty files as `param.json.1.bak` or `icon0.png.1.bak` in the app data directory before replacing them. Backup failure preserves the original. Valid custom titles and compatible icons survive. Registration failures are retried on the next start. A manifest with a different title ID is left alone even if a receipt exists.

### GLM on a phone and service recovery

This build reuses data already in `/data/ps5-ai-agent/`. It leaves the old homebrew directory untouched. If moving from that location, re-enter the key and reapply access restrictions.

1. Open **Models → Zhipu GLM** on the trusted subnet. Enter the API key and wait for the provider catalog to load automatically. Choose a model from the dropdown and select **Save key and model**. The key input clears. The plaintext profile on the console is `providers/zhipu.json` with mode `0600`. Keep it private.
2. If the key is already saved, leave it blank. Reopen Models to load the catalog or retry with **Refresh provider models**. A key can be saved separately if the provider is unavailable. A new model must come from the catalog. A generation test can incur charges.
3. An explicit AI denial can be changed on the PS5 under **Settings → Console file and model access**. A policy storage error blocks transmission and identifies the stage (`directory`, `open`, `metadata`, `read` or `format`). A missing policy on a fresh install uses the built-in defaults. The UI reports connection, policy, profile and provider failures separately.

The running process checks the listening sockets every five seconds and probes loopback HTTP about every 15 seconds. After an initial success, two consecutive lost socket checks or three unanswered HTTP probes trigger a rebind of the affected listener. A terminated process still needs to be loaded again. If both endpoints stop, record the time and check `startup.log` and `startup.previous.log`. Look for service ticks every 60 iterations (roughly five minutes), restart events and bind failures. No model API is called by these checks.

### Find, attach and restore files in chat

1. In **Chat & memory**, send “Find demo config files”, “Find fan config files” or “List workspace logs”. Or tap **Files** beside the composer. Common English and Chinese queries search local file names, apps and types without a model or typed paths. This does not search the contents. Enable AI console actions and model requests. The default **Ask before changes** allows selecting app settings.
2. Tap a PS5 file to attach it. Check the app and folder for duplicate names. Tap × to remove it or **Files** to add more. **Send** reads the latest contents and shares them with the selected model. Attachment turns stay out of shared memory. Avoid credentials and personal data.
3. Attach one editable file, ask “Change the language to Chinese. Keep other settings.” and approve if prompted. AI edits support one file up to 64 KiB. Multiple files, workspace logs and larger files are for analysis only. Select up to six files with at most 1 MiB of combined document data. Send screenshots separately.
4. Look for **Written and verified**. Open **History and rollback** below the reply or **Files → Changes**. Select a backup, compare the text and choose **Restore this version**. Approve if prompted. The console keeps up to five backups per file. Backups for accessible files in the scan remain available after restart. Restore checks for conflicts and needs no model.

### Run console actions in chat

1. Open the Media shortcut on the PS5. Under **Settings → AI console actions**, select **Ask before changes** (the fresh default), **Allow direct changes**, **Read only** or **Disabled** and save. The first two modes read immediately. Only the first asks before a file write, undo or rest mode request. Read-only denies changes. Disabled denies agent tools. Existing explicit policies are preserved. Allow model requests and leave **Read-only console files** unchecked to enable changes. Only the PS5 can set the global policy in `/data/ps5-ai-agent/policy.json`.
2. Open **Chat & memory** on the console or at `http://<PS5-IP>:3010/`. Use **Send** for both conversation and actions. Try “Check system version” or “Show console status” for a local reading. For other questions, select a model first. It can request live readings and diagnostics, inspect a file or propose a change. The open page coordinates the tools and the native service enforces permissions. No file picker or grant list is required.
3. For a first test, prepare preferences.ini as described below. Ask “Change language=en to language=zh in preferences.ini. Keep everything else.” Choose **Allow once** if prompted. Check the returned path, before/after values and **Written and verified**. Choose **Undo last AI change** to restore the previous content, or use file history later. Reload the target app if it caches its settings.

The agent can discover existing UTF-8 text and configuration files up to 64 KiB in `/data/ps5-ai-agent/workspace/`, existing app configurations under `/data/homebrew/<app>/` (`.ini`, `.cfg`, `.conf`, `.toml`, `.json`, `.yaml`, `.yml`) and the active `fan_control.ini` described below. Each edit acts on one file at most. Specify the app or filename if ambiguous. The service checks permissions and the file revision again, backs up the file, writes it and reads it back. Verification covers the stored text. The app decides when and how to apply a setting.

**Use only on a trusted subnet.** Every client can use saved keys and submit its own approval. A browser prompt does not authenticate a person. A model-assisted action can make up to five requests, sharing the question, requested readings, candidate paths (up to 160) and the selected file contents. The write prompt appears after the model has read the file. Action and image turns are excluded from shared memory and ordinary conversation context. Credential filters cannot identify every secret. Keep private files outside the supported areas. The manual editor has separate permissions.

**Review changes.** In Ask before changes, scroll the confirmation card to inspect the full replacement, including long values. Use Cancel or Escape to reject it. Leaving chat dismisses a pending approval. The local version and status commands work without a configured model.

**Rest mode.** Send “Enter rest mode” as a direct command. A topic like “rest mode” alone cannot trigger sleep. Only an explicit user command can request it. If the system accepts the request, the session may disconnect before a reply. Verify the indicator on the console. A successful call confirms submission only. Arbitrary OS settings, controller actions, shell commands and unattended tasks are unavailable.

**Current screen.** Choose a recognized image model such as `glm-4.5v`, press **＋** or send “Take a screenshot”, then use the controller’s Create screenshot shortcut within 45 seconds. Wait for the preview and select **Send image** to share it and the question with the provider. Cancel to discard the preview. The console retains its gallery original. The service looks for a new JPEG or PNG up to 4 MiB under `/user/av_contents/photo`. A bounded search can miss captures in large galleries. Text-only and unknown model IDs are blocked before capture and upload. The allowlist is in `src/device.c`. HDR JPEG XR, protected content and live streams are unsupported. See [implementation evidence](docs/PS5-REFERENCES.md) for the console checks still required.

### Quick chat on PS5 (experimental)

**v0.5.7** — Press both sticks on one controller and hold **L3 + R3 for 350 ms**. Release and hold again to close the panel. A continuous press toggles it once. This binding is fixed. Saving again removes the obsolete button choice from local settings. The ELF runs independently. Other active applications can respond to the same shortcut.

1. In the local Media shortcut, open **Settings → Quick chat**. Enable the controller shortcut and save. Controller polling starts only when enabled and AI console access is available. Only the loopback UI can configure or claim a shortcut. The file `/data/ps5-ai-agent/quick-chat.json` stores preferences and optional model identifiers, without an API key.
2. For images, first save a supported vision model under **Models**. Enable **Wait for a new screenshot** and save the shortcut again. While waiting for the prompt, keep the desired screen visible. Hold **Create** within 12 s using the console's standard capture mapping. Automatic captures can also reach the gallery, so check the preview. Only **Send image** shares it with the model. The photo stays in Media Gallery. An unclaimed handoff expires in 45 s.
3. Inside the assistant, use **Ctrl + Shift + Space** or **Open quick chat**. In-page capture uses the normal 45 s Create prompt. Press **Esc**, **Close** or ○ when the browser reports a standard gamepad to dismiss the window. Closing clears the preview. Return to the game using PS5 controls.
4. The floating panel is inside the assistant. From a game the payload can request the PS5 system browser at `127.0.0.1:3010` if ordinary controller reads work in the background. The game can still receive those buttons. Background delivery, launch, focus return and the capture timing on 13.60 require hardware verification. There is no game overlay or silent screen recording. If the chord is unavailable, open the assistant from Media, or on a phone choose **＋** before taking the screenshot with Create.

**Diagnosing a controller shortcut** — v0.5.5 shows one generic error. In v0.5.7, wait a few seconds after saving and read **Settings → Quick chat** on the PS5. A saved setting confirms persistence only. If the page shows `scePadGetHandle=0x80920008` and `scePadOpen=0x809B0081`, the background service has no controller handle. A DualSense can still work in the system UI. “On this page only” requires a standard gamepad reported by the focused browser. Send only the status line or the corresponding `Quick chat:` line from `/data/ps5-ai-agent/startup.log`. See [13.60 evidence](docs/PS5-REFERENCES.md#controller-diagnostics).

The listener follows the foreground user. It reuses an existing controller handle when available. After changing users or reconnecting the controller, release the chord before trying again. If the same account takes too long to verify during capture, the image is discarded and the text window can still open. An observed account change, sign-out or resume invalidates the old request.

After changing the vision model on your phone, select the same provider and model on the PS5 and save **Settings → Quick chat** again. When eight previews are pending, send or discard an existing preview before trying another. Manual capture polls through the 45-second window. Expiration releases the gallery immediately. Returning to a cached page retries unconfirmed cancellations.

Only one active request waits for Create. A second request can take over after 8 seconds without polling. Each preview has a one-use proof tied to the exact bytes, model, provider, permission revision and local or LAN interface. A proof expires after 60 seconds without a successful check. If cancellation is unconfirmed, leave the page open for retries. Closing sends a best-effort cancellation. No retry carries the picture or API key. Direct LAN mode still trusts all clients on the subnet.

For a targeted check after installing the test dependencies below, run `make test-quick` with port 3010 free. The script links a separate PS5 input and browser fixture with the native host and uses a temporary gallery and HTTPS model. The fixture is excluded from the PS5 ELF. [Release regression tests](tests/verify_release_regressions.py) include two real-time checks of the 45-second capture window.

### First local edit and recovery

Open **Files** or **Assistant → Browse PS5 files** and select a filename. For a first test, use a file manager to put a harmless `preferences.ini` in `/data/ps5-ai-agent/workspace/` with two lines, `title=Start` and `language=en`. Refresh the list. Manual editing works offline without a model.

1. Change `title=Start` to `title=Test`, review, then reject. Confirm the original still contains `Start`.
2. Review again and allow one write. Reopen to verify `Test` on disk.
3. Select **Preview previous version** and check the exact destination and both versions. Approve once to restore `Start`. The version just replaced becomes the next recovery point, even across a service restart.

**Console browser**  Use the direction keys to move focus. Both the PS5 and phone show the console inventory. On the console you can paste skill text, inspect diagnostic JSON and check verified update paths. A phone or computer can also download diagnostic reports and updates.

**After rest mode.** If the process survives, a resume signal or a sleep interval exceeding ten seconds triggers a listener refresh, even with the same IP. Detection also revokes temporary file-write grants. Check `/api/status` after reconnecting. A process that was stopped by the loader requires a fresh load.

### Missing shortcut or HTTP 404

Check `/data/ps5-ai-agent/startup.log` **before restarting**. On a writable volume, the preceding private log is kept as `startup.previous.log`. The log records the version, HTTP bind result, LAN address and Media registration. If missing, check the loader result, checksum and data directory access. A busy loopback port is retried every five seconds. Provider TLS is initialized when a model request needs it. The LAN listener retries independently of the local UI.

- On the PS5 open `http://127.0.0.1:3010/api/status`. On a phone use `http://<PS5-IP>:3010/api/status`. Expect `service=ps5-ai-agent`, `platform=PS5`, the version of the loaded ELF (currently `v0.5.7` for a source build), `local=ready` and `shortcut=registered` for a new registration. `shortcut=cached` indicates a previous receipt. Verify the tile visually in both cases. Expect `lanMode=direct`, `lan=ready` and `lanUrl` matching the console IP. If `lan=waiting`, check that the console has a private IPv4 address and port 3010 is available. The service checks again every five seconds.
- The root should return HTTP 200. Even unknown routes carry `X-PS5-AI-Agent` in this build. A 404 alone cannot identify which server or path answered the v0.4.1 request.
- `local=retrying` means the listener could not bind. Initial Media registration waits for loopback 3010. If another service owns that address, a previous tile could open that service. Confirm the service ID before entering any key. For `shortcut=failed`, look for the installer result in the log. `launcher.registered` only records an earlier success. If you can open the loopback UI and the tile is missing, use **Diagnostics** to review the launcher and confirm a retry for `AIAG03010`. A single-title installer may be unavailable. When the loopback UI is inaccessible, remove only the `launcher.registered` receipt from this project's data directory and reload to request registration again.
- Only for optional WorkBuddy HTTPS, `key_permissions` means check the private file and mode. `certificate_ip_mismatch` means the address differs from the certificate. For `key_mismatch` or `client_ca_invalid` recheck the complete matching set. For `certificate_time` check the console clock and certificate dates. For `bind` check the assigned IP and port availability.

## Native tools

| Goal | Steps and limits |
| --- | --- |
| Inspect startup | Open **Diagnostics** for startup times, codes, listener states, registration and storage permissions. Refresh on demand. Exported JSON excludes IPs, file contents and keys. The raw startup log may contain the LAN IP. |
| Verify a model | In **Models**, select a provider and enter a key or reuse one saved on the console. Check the catalog first. A listed model can still reject generation. The second button sends a fixed short request, measures latency and can incur a charge. It sends no chat, notes or files. |
| Chat and act | In **Chat & memory**, use **Send**. Check **Include context** for a single message to attach displayed notes and recent ordinary turns. |
| Keep context | Save project notes and response preferences explicitly. Recording future turns requires opting in and saving. Up to 12 turns are kept within 128 KiB. Only complete turns are stored. The input limits in UTF-8 bytes are 4,096 for project or question, 2,048 for preferences and 16,384 per recorded answer. An oversized or rejected save leaves the last saved data in place. |
| Analyze several files | In **Files**, choose **Analyze multiple** and select up to six files. Preview the numbered contents and question before sending. The combined input limit is 1 MiB. Analysis is read-only. Exit selection to edit one file. |
| Restore and review activity | Open a file’s versions, preview the selected version, then confirm. The newest backup and up to four older versions are retained per target. The activity view shows the most recent accessible operations from a 100-entry audit, including failures. It stores identifiers, timestamps and results without file text. |
| Limit access | In **Settings** on the PS5, make files read-only or disable model requests. Save before temporarily allowing one successful write or 30 minutes of approved edits. Grants apply to all clients, can be revoked and expire on restart. Saving preserves existing scope and directory restrictions, which are hidden in this UI. |
| Manage skills | Open **Skills** to inspect text, enable, disable, preview, update or reset a skill. Expand **Import or update locally** to add a custom skill or import UTF-8 Markdown with the four-line header below, a nonempty body and a total size of at most 16 KiB. Up to eight additional IDs beginning with `user-` are accepted. Review the full prompt before applying it locally. No scripts or shell commands are executed. |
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

## Project layout

| Location | Contents |
| --- | --- |
| [src/](src/) · [Makefile](Makefile) | Native C service, PS5 platform code and build targets |
| [web/](web/) · [skills/](skills/) · [launcher/](launcher/) | Embedded interface, built-in skills and Media shortcut |
| [scripts/](scripts/) · [tools/](tools/) | Build helpers, verification scripts and the startup probe |
| [tests/](tests/) | API, browser, controller and reliability tests |
| [main.go](main.go) · [internal/desktop/](internal/desktop/) | Optional Linux service entry point, Go implementation and unit tests |
| [docs/](docs/) · [docs/reports/](docs/reports/) | [Startup](docs/STARTUP-CHECK.md), [WorkBuddy](docs/WORKBUDDY.md), [PS5 references](docs/PS5-REFERENCES.md) and historical reports |
| `dist/` | Generated binaries, checksums and the local Linux test report |

Run all commands from the repository root. `make clean` removes the generated outputs and intermediate files, keeping the dependency cache in `.deps/`. Use `make test-docs` to check local documentation links.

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

1. `scripts/deps.sh` downloads pinned sources into `.deps/cache` and checks SHA-256 for Mbed TLS 3.6.8, libmicrohttpd 1.0.11, cJSON v1.7.19 and the Mozilla CA bundle dated 2026-12-03 (from curl.se).
2. Mbed TLS and libmicrohttpd are cross-compiled as static libraries into `.deps/ps5`. The Mbed TLS changes are in `src/mbedtls_user_config.h`.
3. `scripts/gen-assets.py` embeds `web/`, `launcher/`, `skills/*/SKILL.md` and the CA bundle into `gen/assets.c`.
4. The sources are compiled with `prospero-clang` (`-Os`, ThinLTO, `-Wall -Wextra -Werror`) and linked with `--gc-sections --strip-all`.
5. `scripts/verify-elf.sh` checks the artifact and writes `dist/ps5-ai-agent.elf.sha256`.

The PS5 output is `dist/ps5-ai-agent.elf`. GitHub Actions builds release assets with SDK v0.50 and Clang 18. The v0.5.7 cloud verification uses LLVM 19. Toolchain changes can change the checksum.

Releases are produced by `.github/workflows/release.yml`: pushing a `v*` tag installs clang/lld 18 on Ubuntu 24.04, downloads SDK v0.50 (SHA-256 checked), runs the build, documentation, startup, LAN, controller and screenshot checks, and attaches `ps5-ai-agent.elf` and its `.sha256` file to the GitHub release. Tags ending in `-rc.N` are prereleases. Always use the checksum attached to the same build.

<details>
<summary>Optional Linux build with Zig 0.15.2</summary>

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

Use the host build to test the same C sources without a console.

```sh
make host          # dist/ps5-ai-agent-host
make test-host     # native API, startup, notification and registration checks
```

`tests/verify_native.py` starts the host binary with a temporary data directory, routes provider traffic through a local CONNECT proxy to an HTTPS fixture trusted through `SSL_CERT_FILE` (supported only in desktop builds), and checks console tools alongside the existing regression cases for static assets, origin, host and content-type rejection, input limits, header injection, all nine providers (models, edit and request shape), skill injection, chunked responses, provider errors, file permissions, restart persistence and rejection of an untrusted certificate. Run `python3 tests/verify_direct_lan.py` after the host build to test direct access or `python3 tests/verify_lan.py` for optional mutual TLS. The separate Playwright suite in `tests/verify_elf.py` exercises the locally built Go executable.

### Full integration check

Run `make test-integration` with both 3010 listeners free. It covers the C API, launcher, notifications, telemetry, direct HTTP, optional mutual TLS, WorkBuddy, offline setup, file history, policies, skills, updates, phone and PlayStation browser layouts and USB handling. Install Linux iproute2, Node 20+, OpenSSL 3 and Python Playwright first. The example uses the Chromium installed on the build machine.

```sh
python3 -m venv /tmp/ps5-agent-tests
. /tmp/ps5-agent-tests/bin/activate
python3 -m pip install playwright==1.56.0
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

For optional online source checks run `python3 tests/verify_references.py`. To test the live GitHub release, run `make host` and `python3 tests/verify_release_online.py`. It downloads, verifies, stages and reads back the latest stable ELF in a temporary directory with LAN disabled. The file is never executed. See the [review and fan parser comparison](docs/PS5-REFERENCES.md#reproduce-the-comparison).

The accelerated day changes only the permission clock of a test binary. It cannot measure a day of real uptime, thermal behavior or power interruptions. Interrupted file writes can leave hidden `.agent-*` temporary files. These are ignored to avoid deleting unrelated files. Inspect them offline before deciding whether to remove them.

## Edit a file

In v0.5.7, the console and LAN pages share a single PS5 file editor. No local file selection or download is needed on the phone.

1. In **Files**, filter by name, path or scope. Click a filename to open it. Check the directory below the name for duplicates.
2. Type in **Proposed text**. For optional help, expand **Analyze or edit with AI**, describe a change or select a skill, then choose **Allow sending and generate draft**. This sends the original and instructions to the selected model and can incur charges.
3. Choose **Review changes** and check the path, changed lines and both texts. **Reject** returns to editing. **Allow once and write back** checks the revision, backs up the file, writes it and rereads the result. If another client changed it, choose **Reopen and compare with draft**. Check the latest contents against your draft before approving again. The service never retries a conflicting write automatically.
4. **Back to files** returns to the filtered list. For unsaved edits choose **Keep editing** or **Discard changes**. To undo, preview the previous version in the editor or open **Versions** in the list.

## Console tools in the native service

[v0.5.0 simulation report and console checklist](docs/reports/simulation-v0.5.0.md)

When you open **Assistant**, the console automatically reads its sensors and scans its workspace. The snapshot includes the console model, firmware, app-reported system version, uptime, CPU and SoC sensor 0 temperatures, fan duty, available bytes on the workspace volume, and files ordered by size. A missing reading appears as **Unavailable**. Select **Use snapshot with AI** to inspect the exact data and ask a question. The request goes to the selected provider when you approve sending it.

| Task | How to use it |
|---|---|
| Authorize a workspace file | Place the file or its folder under `/data/ps5-ai-agent/workspace/` and refresh. The first inventory creates this directory. The scan includes up to 1,024 directory entries and 12 nested levels. A partial scan is labelled. |
| Optional manual editor access with AI actions off | In File Manager, create `/data/ps5-ai-agent/console-files.txt`. Put one path relative to `/data/homebrew/` on each line, for example `my-app/config/settings.ini`. Refresh the inventory and select the displayed absolute path. Remove the line to revoke access. The service reads the first 64 lines, accepts lists up to 64 KiB, and requires group/other write permission to be off (e.g. mode 0644). The agent’s own directories are excluded. |
| Edit a console file | Click its filename to edit directly. Editor writes always require confirmation, including when chat has direct write permission. |
| Edit fan settings | With an existing `fan_control.ini`, the first available USB slot from `/mnt/usb0` to `/mnt/usb7` takes priority, followed by `/data/fan_control.ini`. The list shows the resolved path. Edit, for example, `show_status=1`. The agent verifies only the saved bytes. Check for a reload in **ps5-fan-control** separately. On recognized USB volumes the service skips a redundant mode change only when device, owner and permissions match. |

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

**WorkBuddy Cloud.** The ELF embeds a browser-only build of Tencent’s SDK 0.1.4 with the WeChat Mini Program adapter removed. See [WorkBuddy setup](docs/WORKBUDDY.md) for the four public fields of `workbuddy.json`, HTTPS registration and sign-in. It requires a configured cloud application that accepts the exact paired HTTPS origin and callback. The provider may decline a private IP. The OAuth session belongs to the paired browser, separate from native API keys. The local HTTP shortcut does not support this login. Personal subscription credits and real account access are unverified.


**Settings** offers English, Simplified Chinese and system language, plus light, dark and system theme. Preferences are per browser. **Updates** checks the latest public GitHub release. Replacing the ELF is manual. **Models** loads the provider catalog automatically.

The assistant can interpret a snapshot, analyze several files together and draft changes to one file at a time. Manual edits retain separate review. Chat can write directly when enabled. There is no general shell or arbitrary control of PS5 power, display, account or network settings.

## Storage and security

- Profiles are plaintext JSON protected by permissions: directories `0700`, files `0600`, written to a temporary file and renamed atomically. Files with wider permissions are refused.
- Keys must not contain CR/LF and are limited to 8192 bytes. Requests are limited to 8 MiB, documents to 1 MiB and provider responses to 8 MiB.
- Mbed TLS entropy comes from the kernel's `KERN_ARND` sysctl, with `/dev/random` as the PS5 fallback. Without either source TLS initialization fails.

## Limitations

- Firmware 13.60 hardware acceptance is pending. A v0.4.1 user reported a missing shortcut and a 404. Cross-compilation, ELF structure and the host build of the same code are verified; console start-up, the notification, the home screen shortcut, `/data` access, entropy and DNS on firmware 13.60 still need testing.
- The Media shortcut opens the local page while the service runs. Direct LAN access and optional mutual TLS have been exercised on the desktop C build. Real PS5 and phone testing is pending.

## Linux / Go build

The optional Linux x86-64 build uses Go 1.22+ and shares the web UI and skills. The PS5 build only needs the native toolchain. To run the Linux tests, install Playwright, Chromium and OpenSSL and free up port 3010.

```sh
make linux
make test-linux
PS5_AI_AGENT_DATA_DIR="$HOME/.local/share/ps5-ai-agent" ./dist/ps5-ai-agent-linux-amd64.elf
```

`make test-linux` builds the executable, runs Go and browser tests and writes `dist/linux-test-results.md`. See the [archived Linux report](docs/reports/linux-elf.md) for an earlier build. The desktop service supports all nine API providers. The native C service provides the optional HTTPS listener.

## Licenses

Project code is licensed under MIT. The bundled WorkBuddy browser SDK includes Tencent and third-party MIT notices in `web/workbuddy-sdk.js`. The PS5 ELF statically links [Mbed TLS](https://github.com/Mbed-TLS/mbedtls) (Apache-2.0), [libmicrohttpd](https://www.gnu.org/software/libmicrohttpd/) (LGPL-2.1+; this repository's sources and build scripts allow relinking), [cJSON](https://github.com/DaveGamble/cJSON) (MIT) and the [Mozilla CA bundle](https://curl.se/docs/caextract.html) (MPL-2.0), and is built with the ps5-payload-sdk (GPLv3+).
