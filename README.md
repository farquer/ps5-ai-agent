# PS5 AI Agent

<img src="assets/icon.png" width="144" height="144" alt="AI agent robot beside a PS5 console">

[简体中文](#简体中文) · [Latest release](https://github.com/farquer/ps5-ai-agent/releases/latest) · [Linux ELF test report](TEST-RESULTS.md)

PS5 AI Agent is a bilingual AI file-editing assistant that runs **natively on a jailbroken PS5 as a payload ELF**. Open a UTF-8 text file in the PS5 web browser, ask a model to change it, compare the original with the proposal, and approve a separate download. API keys stay on the console; the browser only sees whether a key is configured.

The native port is C compiled with the [ps5-payload-sdk](https://github.com/ps5-payload-dev/sdk), libmicrohttpd for HTTP and web assets embedded in the ELF. The provider layer is a catalog with fixed endpoints and a wire protocol per provider (OpenAI-compatible or Anthropic Messages), with keys held by the backend and never returned to the UI.

## Run on the PS5

1. Download `ps5-ai-agent.elf` from the [latest release](https://github.com/farquer/ps5-ai-agent/releases/latest) and check it against `ps5-ai-agent.elf.sha256`.
2. Start an ELF loader on the PS5 (for example [elfldr](https://github.com/ps5-payload-dev/elfldr), port `9021`) and send the payload:

   ```sh
   export PS5_HOST=192.168.1.50   # your console's IP address
   nc -q0 "$PS5_HOST" 9021 < ps5-ai-agent.elf
   ```

3. A notification shows `PS5 AI Agent v0.4.0 / Open http://127.0.0.1:3010`. Open that address **in the PS5 web browser**.

The console browser uses the local HTTP listener. Paired phones and computers can use the optional HTTPS listener described below. Each listener checks the exact host and origin for API requests. Sending the payload again stops the previous instance first. Profiles are stored under `/data/homebrew/ps5-ai-agent/providers/`.

On first start the payload also adds a **PS5 AI Agent** web shortcut (title ID `AIAG03010`) to the home screen's Media category. It writes `param.json` and `icon0.png` to `/user/app/AIAG03010/sce_sys/` only when they are missing, so later starts leave it alone. The shortcut opens `http://127.0.0.1:3010/` in the browser, which works only while the payload is running; send the ELF again after a reboot. To remove it, delete the shortcut from the home screen.

### Pair a LAN browser (native service)

1. On a trusted computer with Python 3 and OpenSSL, run `./scripts/pair-lan.sh 192.168.1.50 ~/agent-pair`, substituting the console's assigned IPv4 address and a new output directory. Choose a password for the browser identity when prompted.
2. Privately copy **only** `agent-pair/lan/` under the service data directory (default `/data/homebrew/ps5-ai-agent/lan/`). Keep `server-key.pem` mode 0600. Restart the service. The console's local shortcut still uses port 3010.
3. On the intended browser device, trust `browser/server-ca.pem` for the server and import `browser/client.p12` as a personal certificate using the password. Open `https://192.168.1.50:3010/` and select the paired identity. The status beside the title shows the responding backend and version. Certificate or origin errors prevent API access.
4. The identity grants access to the assistant, including provider configuration. Keep the client bundle private. Remove `lan/address` and restart to disable LAN access. Generate a fresh pair and replace the console files to revoke the previous identity, change IP or renew the one-year leaf certificates. Incomplete provisioning leaves the loopback service available.

## Build the PS5 ELF

The build runs on macOS or Linux (x86-64 or arm64).

| Requirement | Notes |
| --- | --- |
| [ps5-payload-sdk](https://github.com/ps5-payload-dev/sdk/releases/latest) | Release `v0.50` was used. Unzip anywhere and set `PS5_PAYLOAD_SDK`. |
| LLVM with `clang` and `ld.lld` | Version 18 or newer. The SDK finds the tools through `LLVM_CONFIG`. |
| `make`, `bash`, `curl`, `python3`, `pkg-config`, `tar` | `pkg-config` is needed by the libmicrohttpd configure script. |

```sh
# 1. SDK
curl -fLO https://github.com/ps5-payload-dev/sdk/releases/latest/download/ps5-payload-sdk.zip
unzip -q ps5-payload-sdk.zip -d "$HOME/opt"
export PS5_PAYLOAD_SDK="$HOME/opt/ps5-payload-sdk"

# 2. LLVM: Debian/Ubuntu
sudo apt-get install clang-18 lld-18 make curl python3 pkg-config
#    or macOS
brew install llvm@18 pkgconf
export LLVM_CONFIG=/opt/homebrew/opt/llvm@18/bin/llvm-config

# 3. Build, link and verify
make
```

`make` performs these steps:

1. `scripts/deps.sh` downloads pinned sources into `.deps/cache` and rejects any file whose SHA-256 differs: Mbed TLS 3.6.8, libmicrohttpd 1.0.11, cJSON v1.7.19 and the Mozilla CA bundle dated 2026-12-03 (from curl.se).
2. Mbed TLS and libmicrohttpd are cross-compiled as static libraries into `.deps/ps5`. The Mbed TLS changes are in `src/mbedtls_user_config.h`.
3. `scripts/gen-assets.py` embeds `web/`, `skills/*/SKILL.md` and the CA bundle into `gen/assets.c`.
4. The sources are compiled with `prospero-clang` (`-Os`, ThinLTO, `-Wall -Wextra -Werror`) and linked with `--gc-sections --strip-all`.
5. `scripts/verify-elf.sh` checks the artifact and writes `dist/ps5-ai-agent.elf.sha256`.

Output: `dist/ps5-ai-agent.elf` (about 790 KB).

Releases are produced by `.github/workflows/release.yml`: pushing a `v*` tag installs clang/lld 18 on Ubuntu 24.04, downloads SDK v0.50 (SHA-256 checked), runs `make` and `make test-host`, and attaches `ps5-ai-agent.elf` and its `.sha256` file to the GitHub release.

<details>
<summary>macOS without Homebrew LLVM: use the clang/lld bundled with Zig</summary>

If `llvm@18` cannot be installed, the `ziglang` wheel on PyPI contains clang and lld 21. Create a directory of wrapper scripts and point `LLVM_CONFIG` at it. This was used for local development builds; release assets are built by CI with clang/lld 18.

```sh
python3 -m pip download --no-deps --only-binary=:all: --platform macosx_12_0_arm64 ziglang -d /tmp/zig
mkdir -p ~/opt/zig && unzip -q /tmp/zig/ziglang-*.whl -d ~/opt/zig
Z=~/opt/zig/ziglang/zig; L=~/opt/zig-llvm; mkdir -p $L/bin $L/lib/clang/21
ln -sfn ~/opt/zig/ziglang/lib/include $L/lib/clang/21/include
printf '#!/bin/sh\nexec %s clang -resource-dir %s "$@"\n' $Z $L/lib/clang/21 > $L/bin/clang
for t in ld.lld:ld.lld llvm-ar:ar llvm-ranlib:ranlib llvm-objcopy:objcopy; do
  printf '#!/bin/sh\nexec %s %s "$@"\n' $Z ${t#*:} > $L/bin/${t%%:*}; done
printf '#!/bin/sh\ncase "$1" in --version) echo 21.1.0;; --bindir) echo %s;; *) exit 1;; esac\n' $L/bin > $L/bin/llvm-config
chmod +x $L/bin/*
export LLVM_CONFIG=$L/bin/llvm-config
```
</details>

### Artifact checks

`make verify` (part of `make`) checks the ELF magic, 64-bit little endian, OS ABI (clang 18 writes SYSV `0`, clang 20+ writes FreeBSD `9`, as the SDK's own samples do), `ET_DYN` type, x86-64 machine, `PT_DYNAMIC` present and no `PT_INTERP`, the embedded UI, skills, CA bundle, provider hosts and launcher files, absence of the desktop-only proxy code, and the `DT_NEEDED` entries `libkernel_web`, `libSceLibcInternal`, `libSceNet` and `libSceAppInstUtil`. All imported symbols are resolved against SDK stubs at link time. `llvm-objdump` warns that the dynamic section is not `DT_NULL` terminated; the SDK's own `hello_world` sample shows the same warning. The link uses a content-based build ID, so two clean builds with the same toolchain produce byte-identical ELFs.

## Desktop build and tests

The same C sources build for the host so the payload can be tested without a console:

```sh
make host          # dist/ps5-ai-agent-host
make test-host     # tests/verify_native.py
```

`tests/verify_native.py` starts the host binary with a temporary data directory, routes provider traffic through a local CONNECT proxy to an HTTPS fixture trusted through `SSL_CERT_FILE` (supported only in desktop builds), and runs 79 checks: static assets, origin, host and content-type rejection, input limits, header injection, all nine providers (models, edit and request shape), skill injection, chunked responses, provider errors, file permissions, restart persistence and rejection of an untrusted certificate. Run `python3 tests/verify_lan.py` after the host build to test the pairing workflow. The separate Playwright suite in `tests/verify_elf.py` exercises the committed Go executable.

## Edit a file

1. Open **Models**, select a provider and enter an API key. Refresh the model list or enter an exact model ID. Save the key and model to keep them on the console.
2. Open **Assistant** and select a UTF-8 text file up to 1 MiB. You can edit the draft directly.
3. For an AI edit, describe the change or choose a built-in skill (**Localize app strings** or **Organize storage inventory**). **Allow sending and generate draft** sends the text and instruction to the selected provider; usage may be charged.
4. Compare both texts. **Reject** cancels; **Allow once and download** saves an `edited-` copy.

## Providers

| Provider | Endpoint | Protocol |
| --- | --- | --- |
| OpenAI / Codex | `api.openai.com/v1` | Chat Completions |
| Claude | `api.anthropic.com/v1` | Anthropic Messages |
| Grok | `api.x.ai/v1` | Chat Completions |
| DeepSeek | `api.deepseek.com/v1` | Chat Completions |
| 豆包 / Ark | `ark.cn-beijing.volces.com/api/v3` | Chat Completions |
| OpenRouter | `openrouter.ai/api/v1` | Chat Completions |
| Qwen / DashScope | `dashscope.aliyuncs.com/compatible-mode/v1` | Chat Completions |
| Kimi | `api.moonshot.ai/v1` | Chat Completions |
| Zhipu GLM | `open.bigmodel.cn/api/paas/v4` | Chat Completions |

Endpoints are fixed in `src/api.c`; the UI cannot supply a URL. TLS uses Mbed TLS with certificate verification required against the embedded Mozilla CA bundle. A live check with an invalid key returned the provider's own 401/400 for eight providers. `api.moonshot.ai` was unreachable from the test network (also with curl). Cursor and WorkBuddy remain preferences without an adapter.

## Storage and security

- Profiles are plaintext JSON protected by permissions: directories `0700`, files `0600`, written to a temporary file and renamed atomically. Files with wider permissions are refused.
- Keys must not contain CR/LF and are limited to 8192 bytes. Requests are limited to 8 MiB, documents to 1 MiB and provider responses to 8 MiB.
- Mbed TLS entropy comes from the kernel's `KERN_ARND` sysctl, falling back to `/dev/urandom`; TLS initialisation fails if neither is available.

## Limitations

- Not yet run on PS5 hardware. Cross-compilation, ELF structure and the host build of the same code are verified; console start-up, the notification, the home screen shortcut, `/data` access, entropy and DNS on firmware 13.60 still need testing.
- The Media shortcut opens the local page while the service runs. Native LAN pairing has been exercised on the desktop build. Console and mobile certificate-store interoperability still need hardware testing.

## Linux / Go build

The original Go implementation (`main.go`, `storage.go`) remains for Linux and desktop development and shares the web UI. Requires Go 1.22 or newer.

```sh
go test -count=1 ./...
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -o dist/ps5-ai-agent-linux-amd64.elf .
PS5_AI_AGENT_DATA_DIR="$HOME/.local/share/ps5-ai-agent" ./dist/ps5-ai-agent-linux-amd64.elf
```

The committed Linux ELF includes all nine provider adapters. Its SHA-256 and regression results are in [TEST-RESULTS.md](TEST-RESULTS.md). The optional HTTPS listener is available in the native C service. Upgrading from `/data/homebrew/ps5-ai`: rename it to `/data/homebrew/ps5-ai-agent` on the same filesystem; `PS5_AI_DATA_DIR` is still read by desktop builds.

## Licenses

Project code: MIT. The PS5 ELF statically links [Mbed TLS](https://github.com/Mbed-TLS/mbedtls) (Apache-2.0), [libmicrohttpd](https://www.gnu.org/software/libmicrohttpd/) (LGPL-2.1+; this repository's sources and build scripts allow relinking), [cJSON](https://github.com/DaveGamble/cJSON) (MIT) and the [Mozilla CA bundle](https://curl.se/docs/caextract.html) (MPL-2.0), and is built with the ps5-payload-sdk (GPLv3+).

---

## 简体中文

PS5 AI Agent 是一个双语 AI 文件编辑助手，以 **payload ELF 的形式原生运行在已破解的 PS5 上**。在 PS5 浏览器中打开 UTF-8 文本文件，让模型生成修改建议，对照原文后批准下载副本。API Key 保存在主机上，浏览器只能看到"是否已配置"。

原生版用 [ps5-payload-sdk](https://github.com/ps5-payload-dev/sdk) 编译 C 代码，HTTP 服务使用 libmicrohttpd，网页资源内嵌进 ELF。供应商层是一个目录，每家有固定地址和协议风格（OpenAI 兼容或 Anthropic Messages），Key 只由后端持有，不回传前端。

### 在 PS5 上运行

1. 从[最新发行版](https://github.com/farquer/ps5-ai-agent/releases/latest)下载 `ps5-ai-agent.elf`，并用 `ps5-ai-agent.elf.sha256` 校验。
2. 在 PS5 上启动 ELF 加载器（如 [elfldr](https://github.com/ps5-payload-dev/elfldr)，端口 `9021`），发送 payload：

   ```sh
   export PS5_HOST=192.168.1.50   # 主机 IP
   nc -q0 "$PS5_HOST" 9021 < ps5-ai-agent.elf
   ```

3. 主机通知显示 `PS5 AI Agent v0.4.0 / Open http://127.0.0.1:3010`，**在 PS5 浏览器中**打开该地址。

主机浏览器使用本地 HTTP 入口。配对的手机或电脑可使用下文的可选 HTTPS 入口。两个入口分别校验 API 请求的主机及来源。再次发送 payload 会先结束旧实例。配置保存在 `/data/homebrew/ps5-ai-agent/providers/`。

首次启动时，payload 还会在主屏“媒体”分类中添加 **PS5 AI 助手** 网页快捷方式（title ID `AIAG03010`）。只有 `/user/app/AIAG03010/sce_sys/` 下的 `param.json` 和 `icon0.png` 不存在时才写入，之后启动不会重复处理。快捷方式在浏览器中打开 `http://127.0.0.1:3010/`，仅在 payload 运行期间可用；重启主机后需重新发送 ELF。如需移除，在主屏删除该快捷方式即可。

### 配对局域网浏览器（原生服务）

1. 在装有 Python 3 和 OpenSSL 的可信电脑运行 `./scripts/pair-lan.sh 192.168.1.50 ~/agent-pair`，替换为主机的实际 IPv4 地址和一个新目录。按提示设置浏览器证书包密码。
2. 通过可信方式只将 `agent-pair/lan/` 复制到服务数据目录下，默认位置为 `/data/homebrew/ps5-ai-agent/lan/`。保持 `server-key.pem` 权限为 0600，重启服务。本机快捷方式继续使用 3010 端口。
3. 在目标手机或电脑上信任服务端根证书 `browser/server-ca.pem`，使用密码把 `browser/client.p12` 导入为个人证书。打开 `https://192.168.1.50:3010/` 并选择配对身份。标题旁显示实际响应的后端和版本；证书或请求来源校验失败时无法调用 API。
4. 配对设备可以修改供应商配置，请妥善保存客户端证书包。移除 `lan/address` 并重启即可关闭局域网入口。更换 IP、撤销旧身份或续签一年有效期的终端证书时，重新生成并替换配对文件。配置不完整时，本机入口仍可使用。

### 构建 PS5 ELF

可在 macOS 或 Linux（x86-64 / arm64）上构建。

| 依赖 | 说明 |
| --- | --- |
| [ps5-payload-sdk](https://github.com/ps5-payload-dev/sdk/releases/latest) | 本次使用 `v0.50`，解压到任意目录并设置 `PS5_PAYLOAD_SDK`。 |
| 含 `clang` 和 `ld.lld` 的 LLVM | 18 或更新版本，SDK 通过 `LLVM_CONFIG` 查找。 |
| `make`、`bash`、`curl`、`python3`、`pkg-config`、`tar` | libmicrohttpd 的 configure 需要 `pkg-config`。 |

命令见上方英文部分的 *Build the PS5 ELF*。`make` 依次执行：

1. `scripts/deps.sh` 下载固定版本源码到 `.deps/cache`，SHA-256 不符即中止：Mbed TLS 3.6.8、libmicrohttpd 1.0.11、cJSON v1.7.19、curl.se 提供的 2026-12-03 版 Mozilla CA 证书包。
2. 交叉编译 Mbed TLS 与 libmicrohttpd 静态库到 `.deps/ps5`，Mbed TLS 的配置改动在 `src/mbedtls_user_config.h`。
3. `scripts/gen-assets.py` 把 `web/`、`skills/*/SKILL.md` 和 CA 证书包生成为 `gen/assets.c`。
4. 用 `prospero-clang` 编译（`-Os`、ThinLTO、`-Wall -Wextra -Werror`），链接时 `--gc-sections --strip-all`。
5. `scripts/verify-elf.sh` 校验产物并生成 `dist/ps5-ai-agent.elf.sha256`。

产物：`dist/ps5-ai-agent.elf`（约 790 KB）。macOS 无法安装 Homebrew `llvm@18` 时，可用 PyPI `ziglang` 包自带的 clang/lld 21，步骤见英文部分的折叠说明（仅用于本地开发构建）。

发行版由 `.github/workflows/release.yml` 生成：推送 `v*` tag 后，在 Ubuntu 24.04 上安装 clang/lld 18，下载 SDK v0.50 并校验 SHA-256，执行 `make` 与 `make test-host`，再把 `ps5-ai-agent.elf` 及其 `.sha256` 上传到 GitHub Release。

### 产物校验

`make verify`（已包含在 `make` 中）检查：ELF 魔数、64 位小端、OS ABI（clang 18 写入 SYSV `0`，clang 20+ 写入 FreeBSD `9`，与 SDK 官方样例一致）、`ET_DYN` 类型、x86-64 架构、存在 `PT_DYNAMIC` 且无 `PT_INTERP`、内嵌网页/技能/CA 证书包/供应商地址/启动器文件、不含桌面专用代理代码，以及 `DT_NEEDED` 为 `libkernel_web`、`libSceLibcInternal`、`libSceNet`、`libSceAppInstUtil`。所有导入符号在链接时由 SDK 存根解析。`llvm-objdump` 会提示动态段未以 `DT_NULL` 结尾，SDK 自带的 `hello_world` 样例同样如此。链接使用基于内容的 build ID，相同工具链两次清理构建得到逐字节相同的 ELF。

### 桌面构建与测试

同一套 C 代码可编译为桌面版，无需主机即可测试：`make host` 生成 `dist/ps5-ai-agent-host`，`make test-host` 运行 `tests/verify_native.py`。测试通过本地 CONNECT 代理把供应商流量导向 HTTPS 测试服务（证书经 `SSL_CERT_FILE` 信任，仅桌面版支持），共 79 项：静态资源、来源/Host/内容类型拦截、输入上限、请求头注入、九家供应商的模型列表/编辑/请求结构、技能注入、分块响应、供应商错误、文件权限、重启后保留配置、拒绝不受信任证书。构建桌面 C 服务后，运行 `python3 tests/verify_lan.py` 验证配对流程。独立的 `tests/verify_elf.py` 用 Playwright 验证仓库中的 Go 可执行文件。

### 编辑文件

1. 在「模型管理」选择供应商、填写 API Key，刷新模型列表或手填模型 ID；保存后 Key 和模型留在主机上。
2. 在「主机助手」选择不超过 1 MiB 的 UTF-8 文本文件，可直接编辑草稿。
3. 填写修改要求或选择内置技能（「本地化应用文本」「整理存储清单」）。点击「允许发送并生成草稿」后，原文和要求发往所选供应商，可能产生费用。
4. 对照原文与草稿：「拒绝」取消，「允许一次并下载」保存带 `edited-` 前缀的副本。

### 供应商

支持 OpenAI / Codex、Claude、Grok、DeepSeek、豆包 / Ark，以及 OpenRouter、通义千问（DashScope）、Kimi、智谱 GLM，地址与协议见英文部分表格。地址固定在 `src/api.c`，前端无法指定 URL。TLS 使用 Mbed TLS，强制按内嵌 Mozilla 证书包校验。用无效 Key 实网测试时，8 家返回了供应商自身的 401/400；`api.moonshot.ai` 在测试网络中无法连接（curl 同样不通）。Cursor 和 WorkBuddy 仍只是偏好选项，没有适配器。

### 存储与安全

- 配置为明文 JSON，靠权限保护：目录 `0700`、文件 `0600`，先写临时文件再原子重命名；权限过宽的文件拒绝读取。
- Key 不得含换行，最长 8192 字节；请求上限 8 MiB，文档 1 MiB，供应商响应 8 MiB。
- Mbed TLS 熵源为内核 `KERN_ARND` sysctl，回退 `/dev/urandom`，两者都不可用时 TLS 初始化失败。

### 已知限制

- 尚未在 PS5 真机运行。已验证交叉编译、ELF 结构和同一代码的桌面版；13.60 固件上的启动、通知、主屏快捷方式、`/data` 读写、熵源和 DNS 仍待实测。
- “媒体”快捷方式可在服务运行期间打开本地页面。原生服务的 HTTPS 配对已在桌面构建验证，主机与手机证书库的互操作仍待真机测试。

### Linux / Go 版本

原 Go 实现（`main.go`、`storage.go`）保留用于 Linux 和桌面开发，与原生版共用网页。构建命令见英文部分 *Linux / Go build*。仓库中的 Linux ELF 已包含九家供应商，产物哈希及对应测试结果见 [TEST-RESULTS.md](TEST-RESULTS.md)。可选 HTTPS 入口由原生 C 服务提供。从 `/data/homebrew/ps5-ai` 升级时，在同一文件系统中将其重命名为 `/data/homebrew/ps5-ai-agent`。

### 许可证

项目代码为 MIT。PS5 ELF 静态链接 Mbed TLS（Apache-2.0）、libmicrohttpd（LGPL-2.1+，本仓库提供完整源码与构建脚本以便重新链接）、cJSON（MIT）和 Mozilla CA 证书包（MPL-2.0），并使用 ps5-payload-sdk（GPLv3+）构建。
