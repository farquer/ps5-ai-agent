# PS5 AI Agent

<img src="assets/icon.png" width="144" height="144" alt="AI agent robot beside a PS5 console">

[ELF verification results / ELF 测试用例与结果](TEST-RESULTS.md)

[简体中文](#简体中文)

PS5 AI Agent is a bilingual file-editing assistant. Open a UTF-8 file, ask a model to change it, compare the original with the proposal, and approve a separate download. The current executable is a **Linux x86-64 ELF** with an embedded web UI. The PS5 13.60 native executable, home-screen entry, console settings integration and LAN pairing are outstanding.

## Build and run

Requirements: Go 1.22 or newer, a modern browser, and Internet access for cloud model calls or release checks. The local editor works offline. The Go build uses the standard library and embeds the files under `web/`.

```sh
go test -count=1 ./...
mkdir -p dist
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -o dist/ps5-ai-agent-linux-amd64.elf .
file dist/ps5-ai-agent-linux-amd64.elf
sha256sum dist/ps5-ai-agent-linux-amd64.elf
# Use a writable private project directory on Linux
export PS5_AI_AGENT_DATA_DIR="$HOME/.local/share/ps5-ai-agent"
./dist/ps5-ai-agent-linux-amd64.elf
```

Open **http://127.0.0.1:3010** on the same computer. Stop with Ctrl+C. The service binds to loopback. Use this exact address because the API checks both the request host and browser origin. For development on another desktop OS use `go run .`. Rebuild after changing embedded assets. Serving the HTML alone only enables the frontend features.

### Project data directory

The default project root is `/data/homebrew/ps5-ai-agent/`. The Linux build accepts an absolute `PS5_AI_AGENT_DATA_DIR` override. Under **Models**, enter a key and model and select **Save key and model**. Each provider gets a private JSON file such as `providers/deepseek.json` below the root. Restarting the service with the same root restores the profile. Replace a key by saving again, or delete the profile with **Remove saved profile**.

Files contain plaintext secrets protected by filesystem permissions (private directories 0700, files 0600). Saving uses a temporary file in the same directory and an atomic rename. Keep the root private to the service account. The UI receives only the saved model ID and configured status. Embedded web assets require no extraction. Browser downloads go to the user's chosen destination.

The build above targets Linux. This repository currently has no native PS5 toolchain target or verified PS5 build procedure. File Manager (reviewed at commit `24e878d`) compiles native C code. This application's HTTP server, HTTPS provider client and profile storage use the Go runtime. The installed Go toolchain lists no PS5 target. Run `go version -m dist/ps5-ai-agent-linux-amd64.elf` to inspect the embedded target metadata; the current artifact reports `GOOS=linux` and `GOARCH=amd64`.

### Built-in PS5 skills and upgrade notes

Select a text file, then choose **Localize app strings** or **Organize storage inventory**. Enter additional requirements if needed. Each built-in skill supplies instructions to the selected provider and uses the same send and export approvals. The inventory skill processes a supplied listing. Both skill definitions are maintained in this repository under `skills/`.

When upgrading, stop the old service. If the new root does not exist, rename the old project data directory from `/data/homebrew/ps5-ai` to `/data/homebrew/ps5-ai-agent` on the same filesystem to preserve private profiles and permissions. If both exist, select the intended existing directory explicitly with the data directory override. The legacy environment variable is also recognized.

## Edit a file

1. Open **Models**, select a provider and enter an API key. Refresh the model list or enter an exact model or deployment ID available to your account.
2. Open **Assistant** and select a UTF-8 text file up to 1 MiB. For manual editing, change the proposed text directly.
3. For an AI edit, describe the change. Check the displayed provider, model and filename. **Allow sending and generate draft** sends the original text and instruction through the local service to that provider. Cloud usage can incur charges.
4. Review both texts. **Reject** cancels export. **Allow once and download** saves a copy with an `edited-` prefix. Your browser controls the download destination. To clear the selected file and its draft, use **Settings → Clear file and pending approval**.

## Providers, preferences and updates

| Provider | Interface |
| --- | --- |
| OpenAI | OpenAI API key and a Chat Completions compatible model. Codex subscription login is unavailable. |
| Claude | Anthropic Messages API. Truncated responses are rejected. |
| Grok / DeepSeek | xAI or DeepSeek API key and a chat model ID. |
| Doubao | Volcengine Ark Beijing API key and model or endpoint ID. Workbench subscription login is unavailable. |
| Cursor / WorkBuddy | Listed as product preferences. Calling either product requires a future adapter. |

Model refresh queries the selected provider's models endpoint and displays the returned page. Account permissions and endpoint availability vary. Enter the ID manually when discovery is unavailable. Selecting a new default is explicit. Saved keys are read by the service for requests to fixed provider endpoints over HTTPS. Unsaved keys expire with the page session. Provider and model preferences, theme and language are stored in the browser. No shell or filesystem browsing API is exposed.

**Updates** queries the latest public GitHub release on demand. A private repository or absence of public releases may produce a 404. Installation, signing, rollback and automatic checks remain pending. Light, dark and system appearance, and English, Simplified Chinese and system language are available in Settings.

## Verification

Run `go test -v ./...` for offline adapter and origin checks. Tests use simulated provider responses. For a live check, enter your own key and model, refresh the list, then request a small edit and inspect the result. A successful model listing alone does not validate editing. If the app cannot start, check whether port 3010 is in use. For provider errors check the key, model access, billing and network.

## 简体中文

PS5 AI Agent 是双语文件编辑助手。选择 UTF-8 文件后，可以让模型生成修改建议，对照原文并批准下载副本。当前可执行产物是**内嵌网页的 Linux x86-64 ELF**。PS5 13.60 原生可执行文件、主屏幕入口、主机设置操作和局域网配对仍待实现。

### 构建与启动

需要 Go 1.22 或更新版本和现代浏览器。云模型与发行版查询需要联网，本地编辑可离线使用。项目只依赖 Go 标准库。使用上方英文段落中的构建命令生成 `dist/ps5-ai-agent-linux-amd64.elf`，在 x86-64 Linux 上运行。其他桌面系统可以在仓库根目录执行 `go run .`。修改网页后需要重新构建。

在同一台电脑打开 **http://127.0.0.1:3010**。服务仅监听本机并验证浏览器来源，请使用该地址。按 Ctrl+C 停止。单独托管 HTML 只能使用前端功能。

在仓库根目录执行以下命令，测试后构建并校验 Linux 产物：

```sh
go test -count=1 ./...
mkdir -p dist
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -o dist/ps5-ai-agent-linux-amd64.elf .
file dist/ps5-ai-agent-linux-amd64.elf
sha256sum dist/ps5-ai-agent-linux-amd64.elf
export PS5_AI_AGENT_DATA_DIR="$HOME/.local/share/ps5-ai-agent"
./dist/ps5-ai-agent-linux-amd64.elf
```

### 项目数据目录

默认根目录为 `/data/homebrew/ps5-ai-agent/`。桌面开发可通过绝对路径 `PS5_AI_AGENT_DATA_DIR` 指定可写目录。在「模型管理」填写供应商 Key 和模型，点击「保存密钥和模型」。各供应商独立存放，例如 `providers/deepseek.json`。使用同一根目录重启即可复用。再次保存可替换密钥，「移除已保存的配置」可删除对应文件。

配置文件以明文保存。新建的私有目录权限为 0700、文件为 0600，保存时在同目录写临时文件后原子替换。请让项目根目录只对服务账号可写。前端查询配置只返回模型 ID 和是否已配置。网页资源嵌入 ELF，无需释放到磁盘；用户主动导出的副本保存在浏览器选择的位置。

上述构建步骤生成 Linux ELF。当前仓库尚无 PS5 原生构建目标或经验证的 PS5 构建流程。核对的 File Manager 版本为 `24e878d`，其构建目标是原生 C 程序。本项目的 HTTP 服务、HTTPS 供应商客户端和配置存储依赖 Go 运行时。当前 Go 工具链没有 PS5 目标。执行 `go version -m dist/ps5-ai-agent-linux-amd64.elf` 可查看构建元数据，现有产物显示 `GOOS=linux`、`GOARCH=amd64`。

### 内置 PS5 技能与升级

选取文本文件后，可选择「本地化应用文本」或「整理存储清单」，也可填写补充要求。本地化技能保留配置键和占位符；存储清单技能整理用户提供的列表。两项技能均经过现有发送与导出审批流程，定义位于仓库的 `skills/` 目录。

升级前先停止旧服务。若新目录尚不存在，在同一文件系统中将旧数据目录 `/data/homebrew/ps5-ai` 重命名为 `/data/homebrew/ps5-ai-agent`，即可保留原有配置及权限。如果两个目录均已存在，可通过数据目录环境变量指定要使用的目录。旧版环境变量仍可读取。

### 配置模型与编辑文件

1. 在「模型管理」选择供应商并输入 API Key。从供应商刷新模型列表，或手填账号可用的模型或部署 ID。
2. 在「主机助手」选择不超过 1 MiB 的 UTF-8 文件。可直接编辑草稿，也可输入修改要求。
3. 核对显示的文件名、模型和供应商。点击「允许发送并生成草稿」后，本机服务将原文和编辑要求发往该供应商，可能产生 API 费用。
4. 对照原文和建议。「拒绝」会取消导出；「允许一次并下载」会生成带有 `edited-` 前缀的副本，由浏览器选择下载位置。打开「设置 → 清除文件与待审批操作」可清除文件和草稿。

### 供应商、权限和更新

已编写 OpenAI Chat Completions、Claude Messages、xAI Grok、DeepSeek 和豆包火山方舟北京区的接口适配。需使用开发者 API Key 和对应模型 ID。Codex 和豆包工作台订阅登录尚未接入；Cursor 和 WorkBuddy 目前只可保存产品偏好。模型列表显示接口返回的一页，账号权限或接口限制可能影响查询，可手填 ID。默认模型由用户选择。

已保存的 Key 由服务端读取使用；未保存的 Key 在切换供应商或刷新页面后清除；本机服务通过 HTTPS 访问固定供应商地址。浏览器保存模型偏好、主题和语言。当前文件操作限于用户选择的文件与逐次批准的副本导出。支持浅色、深色、跟随系统及中英文切换。

「更新中心」手动查询 GitHub 最新公开发行版。私有仓库或尚无公开发行版时可能返回 404。自动检查、安装、签名和回滚尚未实现。

### 验证与排查

运行 `go test -v ./...` 可离线验证供应商请求适配与来源检查。测试使用模拟响应。真实账号验证需要输入自己的 Key，刷新模型，然后实际请求一次小文件编辑并检查结果。启动失败时检查 3010 端口是否占用；调用失败时检查密钥、模型权限、计费和网络。
