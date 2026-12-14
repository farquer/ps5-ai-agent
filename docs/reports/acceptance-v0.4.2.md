# PS5 AI Agent v0.4.2 验收记录

**结论为可以进入 13.60 实机复测，尚未达到实机验收通过。** 用户在 PS5 上测试过的版本只有 v0.4.1，反馈为用 Payload Manager 加载后没有明显反应、无图标、访问 3010 得到 404。云端没有这台主机、真实手机或付费模型账号。

云端 Clang 20 构建的 `ps5-ai-agent.elf` 为 1,084,472 字节，SHA-256 为 `49e52352fef5b39401aeba58f3447b18c8399c2258a4e3eeaf207e699e408ad3`。GitHub Actions 使用 Clang 18，发布附件以对应的 SHA-256 校验文件为准。不要和 v0.4.1 的 952,120 字节附件或桌面 Linux ELF 混用。

## 实机验收顺序

先做 1–6，无需配对、模型 Key 或电脑常驻。观察到任何异常时，先保存本次 `startup.log`。重新启动会替换该文件。以下结果栏特意保留实机状态。

| 测试内容 | 测试步骤 | 通过条件 | 实机结果 |
|---|---|---|---|
| 1. 加载与版本 | 核对 SHA-256，使用现有 Payload Manager 加载本包的 ELF 一次 | 看到 `PS5 AI Agent v0.4.2`、`Starting` 和 `Open http://127.0.0.1:3010`。也可通过日志确认程序是否已进入启动流程 | 待测 |
| 2. 启动日志 | File Manager 打开 `/data/ps5-ai-agent/startup.log` | 出现本次版本、`Local HTTP listening`、`Checking Media shortcut AIAG03010` 和注册结果。取得内网 IPv4 后应提示 `LAN: http://<主机IPv4>:3010` | 待测 |
| 3. 媒体页入口 | 在「媒体」找「PS5 AI 助手」或「PS5 AI Agent」，用手柄打开 | 首页显示 PS5 和稳定版 `v0.4.2`，能切换页面。手柄焦点、文字输入、滚动和返回正常 | 待测 |
| 4. 入口确认 | 在主机「设置 → 连接与启动状态」点状态 JSON。也可在本机浏览器访问 `http://127.0.0.1:3010/api/status` | `service=ps5-ai-agent`、`platform=PS5`、`version=v0.4.2`、`local=ready`、`shortcut=registered` 或之前已登记的 `shortcut=cached`。内网就绪时 `lanMode=direct`、`lan=ready`，`lanUrl` 为本机的内网 HTTP 地址 | 待测 |
| 5. 纯本地改文件 | 读取主机状态和目录，点击「创建测试文件并打开」。已存在时选择 `workspace/agent-sample.ini`。将 `title=Start` 改为 `title=Test`，先拒绝再重新预览并批准 | 拒绝后磁盘不变，批准后重新打开文件可见 `Test`。无需模型、电脑或证书 | 待测 |
| 6. 手机直连 | 在同一子网用手机的无痕窗口打开 `http://<主机IPv4>:3010/` 和 `http://<主机IPv4>:3010/api/status`，再换一台设备访问 | 直接加载首页和状态，免配对、密码和证书。版本与 PS5 本机相同，设置页显示直连地址 | 待测 |
| 7. 模型与保存 | 在主机页面配置一个可用的供应商 API Key，保存模型，刷新或切换到直连手机。重新启动服务后再打开 | 显示已配置和相同模型，Key 输入框不回显。模型列表或有效模型请求成功。实际调用可能计费 | 待测 |
| 8. AI 改主机文件 | 用 `agent-sample.ini` 请求将标题翻译成中文，仅批准发送。先拒绝草稿，再发一次，核对目标路径后允许一次写回 | 审批前文件保持原样，审批后 File Manager 内容与草稿逐字一致。生成文本质量单独评估 | 待测 |
| 9. 已授权应用文件 | 准备无敏感数据的 `/data/homebrew/demo/settings.ini`，将 `demo/settings.ini` 写入项目根下 `console-files.txt` 并设为 `0644`。测试授权、修改、移除授权 | 能改原文件。移除授权后刷新，入口消失，旧审批不能写回 | 待测 |
| 10. 主机信息 | 点击「读取主机状态和目录」，比对系统页与其他可信读数。确认要发送的内容后才咨询 AI | 型号、版本、可用空间、开机时长和支持的传感器合理，缺失项显示不可用。解释快照没有写回按钮 | 待测 |
| 11. 风扇应用配置 | 仅在已有对应应用和配置时，先备份。核对生效路径，只测试 `show_status`，核对回读和应用刷新，然后恢复 | 能区分磁盘写回成功与运行中的应用是否重载。无需调整温控参数 | 待测 |
| 12. 界面、更新与重启 | 切换中英及系统语言、深浅及系统主题，检查更新。重启 PS5 后重新加载 ELF，重测 3、4、6、7 | 偏好按浏览器保留，网络可用时显示稳定版信息，不自动覆盖 ELF。图标无重复，模型配置仍在 | 待测 |
| 13. 恢复及撤销 | 打开样例的「预览恢复上一版」，先拒绝，再允许恢复。重启服务后重新打开 | 拒绝不影响原文。允许后恢复先前内容，重启后仍有反向恢复点 | 待测 |
| 14. 手机与主机并发 | 手机上预览恢复，用主机页面改动同一配置并批准，再在手机批准旧恢复 | 手机收到 409，要求重新打开。主机刚写的内容保持不变 | 待测 |
| 15. 只读日志 | 工作区放不含隐私的 UTF-8 `sample.log`，打开并询问模型 | 只能阅读和分析，没有写回或恢复按钮。日志原文不变 | 待测 |
| 16. 可选 WorkBuddy | HTTP 直连时核对登录不可用。确认云应用允许内网回调后，按[配套说明](../WORKBUDDY.md#简体中文)启用 HTTPS 并放入四字段公开配置，手机登录并刷新模型。生成一次测试草稿，拒绝后退出登录 | 回到同一 HTTPS 页面，验证账号成功。有效模型能给出完整结果。取消登录、响应不完整时无可写回草稿。退出后不能调用 | 待授权及实机 |
| 17. 独立浏览器里的 Cursor 或豆包工作 | 选择带手动标识的选项，核对提示文本并复制。用已登录的对应应用获取回复，手动粘回草稿 | 不要求账号或令牌，不自动请求第三方。写回前必须预览和确认 | 待测 |

### 首次异常如何判断

- 没有提示也没有本次日志时，尚不能确定是否进入程序或数据目录是否可写。保留加载器返回信息和实际文件摘要。旧版 v0.4.1 没有这套启动日志。
- `local=retrying` 时先看本机 3010 监听。程序每 5 秒重试。`shortcut=failed` 时保留注册错误码。`registered` 为本次注册成功，`cached` 表示使用历史回执，仍须看媒体页是否真的有图标。
- 默认手机和本机使用 HTTP。`lan=waiting` 时检查私有 IPv4、子网掩码和 3010 端口，服务会每 5 秒重试。使用手机时若连接失败，核查是否同子网、Wi-Fi 客户端隔离以及浏览器是否自动切换成 HTTPS。
- 本版本的 `GET /` 和 `GET /api/status` 应返回 200。未知路径可返回 404，同时附带 `X-PS5-AI-Agent`。仅凭旧版的 404，无法证明请求抵达了 Agent。
- 反馈异常时提供已打码的启动日志、加载器提示、请求协议和路径、状态字段即可。不要分享 API Key、P12、密码、私钥或 `providers/` 的内容。

## 云端验证汇总

| 测试内容 | 测试步骤 | 测试结果 |
|---|---|---|
| 旧版启动对照 | v0.4.1 标签编译桌面 C 服务，模拟 CA 加载失败和端口占用 | 旧版在 TLS 初始化失败时退出，回环端口占用时等待后才检查图标。旧版实机 404 的来源仍未确认 |
| 原生 ELF | SDK v0.50、Zig 0.15.2 提供的 Clang 20.1.2。常规构建及空目录仅复用已校验的依赖下载缓存独立构建，再比较字节 | 47/47 静态检查通过，两次产物完全一致。校验内嵌资源、平台依赖、可选传感器无强导入、SDK 文件及版本。未在 Linux 执行 PS5 ELF |
| 原生 C 接口 | Linux 上启动同源 C 后端，使用临时数据和模拟 USB 目录、本地 HTTPS 供应商服务。测试授权、并发、备份、恢复、只读日志、格式与持久化 | 215/215 通过。覆盖原有 9 种模型 API、Codex Responses、损坏备份、文件变化、主动撤销和进程重启 |
| 启动和硬件退化 | 注册桩、坏文件、日志路径、3010 冲突、错误 CA，使用真实及模拟接口列表和数据卷 | 4/4 启动组及 3/3 读数组通过。可用性信息与硬件专用读数仍需在 PS5 核实 |
| 局域网 HTTP 直连 | 使用主机实际内网 IP，分别测试同一子网、从第二个接口的另一子网发起的请求、主机名、请求来源、端口占用和释放。另用合成网卡数据覆盖 6 种掩码 | 9/9 组通过。同一子网访问首页、静态资源和状态成功，跨子网不可用。端口释放后原进程恢复服务 |
| 手机免登录流程 | 用 3 个全新 390×844 Chromium 浏览器会话访问实际 HTTP 地址，配置测试模型，另一个浏览器调用模型并批准修改，重启进程再恢复上一版 | 3/3 组通过。全程无需密码、证书或预先保存的 Cookie。已保存的 Key 不回显，WorkBuddy 登录在 HTTP 上不可用 |
| 可选 HTTPS | 生成证书并在同一台 Linux 的回环和非回环地址分别用 HTTP 与双向 TLS。对比错证、无证、错误权限、来源隔离和大文件 | 10/10 组通过。验证传输后私钥变为 0777 会导致 LAN 失败，本机仍能使用 |
| 浏览器和首次启动 | 使用 1920×1080 键盘导航和 390×844 手机尺寸 Chromium，含阻止本地存储、旧 API 退化、禁用 JS。Playwright 提供带密码的 P12，校验服务端根证书和 IP | 3/3 首次启动和 17/17 主页面组通过。创建、拒绝、批准、彻底重启服务与恢复均核对磁盘。手机与另一回环页面竞争时旧请求被拒绝 |
| 浏览器 SDK 及产物 | 使用已校验的官方 npm 包重新生成浏览器版本，比较文件，测试错误的压缩包并检查网页、Linux ELF 及 PS5 ELF | 重复生成的文件一致，错误输入被拒绝。均不包含微信小程序登录模块和 AppID。OAuth、PKCE 及回调流程单独测试 |
| WorkBuddy 模块 | 使用内嵌的腾讯 SDK 浏览器版本，模拟登出、过期、取消、身份不一致、错误回调、错误分片等。对接受控的认证和模型响应 | Node 11/11、Chromium 7/7 组通过。SDK 和页面真实运行，未登录腾讯真实账号 |
| 配对手机完整流程 | 通过真实 TLS 访问 C 服务和 `workbuddy.json`，仅拦截第三方网页和云端响应。模拟 UI 脚本延迟，验证同标签跳转、模型列表、截断流、批准、恢复、退出、手动文本传递及风扇显示配置 | 5/5 组通过。回调先于界面脚本时重复请求身份的问题已复现、修复并纳入回归 |
| C 运行时检测 | AddressSanitizer 和 UndefinedBehaviorSanitizer 重新编译桌面应用，关闭泄漏检测后执行接口用例 | 同一批 215/215 通过，未见检测器告警。没有重复计入用例数 |
| Go 桌面版 | 运行 Go 单元测试并重建 Linux ELF，使用隔离配置与浏览器测试，模拟 GitHub 及模型响应 | 单测通过，[Linux ELF 78/78](linux-elf.md)。独立于 C 服务 |

在源码根目录执行 `make test-integration` 可按顺序重跑 215 项 C 检查及 72 组其他检查。编译与系统依赖见[双语构建说明](../../README.zh-CN.md)。PS5 静态验证使用 `make verify`。保留完整步骤链接和断言结果，拒绝不合规输入属于预期通过。

## 验收边界

- PS5 服务与媒体快捷方式需要先加载 ELF。真实 13.60、手柄、主机浏览器、USB 介质、程序重载和手机系统证书选择器均未实测。云端下载 WebKit 运行时返回 HTTP 403，页面回归使用 Chromium。
- 默认 HTTP 仅限可信内网。可达的同子网设备都可以使用模型额度、读取获准的文件及备份、批准写回。HTTP 明文传输，建议从主机页面录入密钥，不要向公网转发端口。
- 密钥保存在 PS5 的受权限保护的明文配置中。WorkBuddy OAuth 会话由配对浏览器管理，只有在官方云应用允许登记该内网地址并开通模型后才能使用。真实授权、计费和个人会员积分均待核准。Cursor 和豆包工作仅提供手动复制与粘贴。火山方舟可使用 API Key。
- 只允许审批后修改已授权文件和已有风扇应用的配置。无通用系统设置、全盘访问、任意命令执行或 Netcatty 完整规则管理。每个目标保留一份明文备份，跨卷写入不具备断电事务保证。
- 模型目录和公开稳定版本可以查询。替换 ELF 仍需手动完成。

## 逐项测试明细

编号链接指向相应源码步骤。表中 `True` 表示断言成立，十进制模式位 448、384、416 分别为八进制 0700、0600、0640。全部文件与账号均为测试数据。

### 原生 ELF 静态检查

测试步骤见 [scripts/verify-elf.sh](../../scripts/verify-elf.sh)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `ELF magic` | 通过 |
| 2 | `64-bit little endian` | 通过 |
| 3 | `OS ABI SYSV (0) or FreeBSD (9)` | 通过 |
| 4 | `type ET_DYN (PIE payload)` | 通过 |
| 5 | `machine x86-64` | 通过 |
| 6 | `has PT_DYNAMIC` | 通过 |
| 7 | `no PT_INTERP` | 通过 |
| 8 | `embeds PS5 AI Agent` | 通过 |
| 9 | `embeds api.anthropic.com` | 通过 |
| 10 | `embeds open.bigmodel.cn` | 通过 |
| 11 | `embeds BEGIN CERTIFICATE` | 通过 |
| 12 | `embeds lanMode` | 通过 |
| 13 | `embeds Same subnet, no login` | 通过 |
| 14 | `embeds name: ps5-app-localization` | 通过 |
| 15 | `embeds name: ps5-console-report` | 通过 |
| 16 | `embeds name: ps5-file-review` | 通过 |
| 17 | `embeds backupRevision` | 通过 |
| 18 | `embeds /api/workbuddy/config` | 通过 |
| 19 | `embeds /api/console/` | 通过 |
| 20 | `embeds fan_control.ini` | 通过 |
| 21 | `embeds <!doctype html>` | 通过 |
| 22 | `embeds /data/ps5-ai-agent` | 通过 |
| 23 | `embeds "titleId": "AIAG03010"` | 通过 |
| 24 | `embeds /user/app/AIAG03010` | 通过 |
| 25 | `pinned WorkBuddy Cloud 0.1.4 browser SDK with notices` | 通过 |
| 26 | `no WeChat Mini Program adapter or AppID in payload` | 通过 |
| 27 | `status API embeds exact release version` | 通过 |
| 28 | `optional hardware readings do not require hard imports` | 通过 |
| 29 | `desktop mount simulation disabled` | 通过 |
| 30 | `embeds current launcher/param.json` | 通过 |
| 31 | `embeds current launcher/icon0.png` | 通过 |
| 32 | `embeds current web/index.html` | 通过 |
| 33 | `embeds current web/style.css` | 通过 |
| 34 | `embeds current web/app.js` | 通过 |
| 35 | `embeds current web/workbuddy-sdk.js` | 通过 |
| 36 | `embeds current web/workbuddy.js` | 通过 |
| 37 | `launcher targets local homepage` | 通过 |
| 38 | `launcher category and ID` | 通过 |
| 39 | `512x512 launcher PNG` | 通过 |
| 40 | `complete launcher PNG` | 通过 |
| 41 | `no host-only proxy support` | 通过 |
| 42 | `links libkernel_web` | 通过 |
| 43 | `links libSceLibcInternal` | 通过 |
| 44 | `links libSceNet` | 通过 |
| 45 | `links libSceAppInstUtil` | 通过 |
| 46 | `size 1084472 bytes` | 通过 |
| 47 | `sha256 49e52352fef5b39401aeba58f3447b18c8399c2258a4e3eeaf207e699e408ad3` | 通过 |

### 启动与媒体图标

测试步骤见 [tests/verify_startup.py](../../tests/verify_startup.py)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `embedded launcher assets, failed registration retried, valid custom title preserved` | 通过 |
| 2 | `cached registration invalidated, stale URL and invalid JSON backed up and restored` | 通过 |
| 3 | `bad PNG CRC, backup failure, missing/empty icon, and unsafe link handling` | 通过 |
| 4 | `launcher reached during port conflict, recovers on 3010, identifiable 404, UI available after TLS failure` | 通过 |

### 传感器退化、网卡及存储卷

测试步骤见 [tests/verify_telemetry.py](../../tests/verify_telemetry.py)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `native volume capacity, local IPv4 state and unavailable desktop sensors` | 通过 |
| 2 | `assigned IPv4, loopback and down interface filtering, unavailable interface list` | 通过 |
| 3 | `missing data volume yields null readings without creating files` | 通过 |

### 默认 HTTP 直连及网络边界

测试步骤见 [tests/verify_direct_lan.py](../../tests/verify_direct_lan.py)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `direct HTTP subnet boundaries /8 /12 /16 /22 /24 /30 and invalid peer addresses` | 通过 |
| 2 | `direct HTTP excludes non-private addresses, invalid masks, down, loopback and point-to-point interfaces` | 通过 |
| 3 | `direct HTTP homepage, static assets and status without certificates, password or cookies` | 通过 |
| 4 | `exact direct Host and POST Origin, independent loopback API` | 通过 |
| 5 | `request from a second local subnet rejected, direct interface still available` | 通过 |
| 6 | `lan/disabled keeps only loopback active` | 通过 |
| 7 | `saved address and unused certificate files do not change default direct HTTP` | 通过 |
| 8 | `incomplete paired configuration never falls back to direct HTTP` | 通过 |
| 9 | `direct LAN port conflict leaves local UI available, same process recovers within 12s` | 通过 |

### 手机浏览器免登录直连

测试步骤见 [tests/verify_direct_ui.py](../../tests/verify_direct_ui.py)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `fresh mobile HTTP, no credentials, direct LAN status, disabled WorkBuddy and model save` | 通过 |
| 2 | `second unpaired browser reuses saved key, creates sample, generates and approves a verified edit` | 通过 |
| 3 | `direct HTTP after process restart, provider credentials persisted, backup restored from disk` | 通过 |

### 可选 HTTPS 及双向证书

测试步骤见 [tests/verify_lan.py](../../tests/verify_lan.py)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `pairing password, file modes, matching PEM/DER roots, IP SAN, server key and client identity` | 通过 |
| 2 | `LAN key_permissions keeps local homepage available` | 通过 |
| 3 | `LAN certificate_ip_mismatch keeps local homepage available` | 通过 |
| 4 | `LAN key_mismatch keeps local homepage available` | 通过 |
| 5 | `LAN client_ca_invalid keeps local homepage available` | 通过 |
| 6 | `paired listener serves 3010 while local port is occupied` | 通过 |
| 7 | `paired WorkBuddy public configuration, exact return origin, no unexpected fields, loose permissions or links` | 通过 |
| 8 | `authenticated UI resources, status, 404 and multi-record HTTPS write/readback` | 通过 |
| 9 | `paired restore, multi-record backup response and stale request rejection` | 通过 |
| 10 | `native LAN pairing, TLS server identity, client authentication, UI, backend status, profile save, Host and Origin isolation` | 通过 |

### WorkBuddy 会话和响应

测试步骤见 [tests/workbuddy.test.cjs](../../tests/workbuddy.test.cjs)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `HTTP, embedded frames and unexpected paths do not request cloud config` | 通过 |
| 2 | `missing SDK, empty or invalid config and wrong callback origin fail closed` | 通过 |
| 3 | `embedded official SDK generates same-tab S256 OAuth request offline` | 通过 |
| 4 | `one-time callback followed by online identity check, OAuth URL scrubbed, replay rejected` | 通过 |
| 5 | `cancelled, duplicate and incomplete callback cannot use a cached account` | 通过 |
| 6 | `SDK state error, unsolicited callback and unexpected redirect target refused` | 通过 |
| 7 | `absent, expired, mismatched, anonymous and unverified sessions blocked before uploads` | 通过 |
| 8 | `model filtering, fixed endpoint, streamed text, no reasoning or API keys` | 通过 |
| 9 | `review and edit skill separation, unknown skills and invalid files rejected before sending` | 通过 |
| 10 | `truncation, refusals, tool calls, malformed or oversize data and post-stop errors discard all output` | 通过 |
| 11 | `sign-out does not reuse stale local session` | 通过 |

### 官方 SDK 浏览器模拟

测试步骤见 [tests/verify_workbuddy.py](../../tests/verify_workbuddy.py)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `HTTPS blank application config stays disabled without a cloud request` | 通过 |
| 2 | `official browser SDK enabled on a matching HTTPS origin without a session` | 通过 |
| 3 | `official same-tab S256 sign-in, simulated denial and callback URL cleanup` | 通过 |
| 4 | `official SDK callback and identity re-check using simulated cloud responses` | 通过 |
| 5 | `official model list parser returns the simulated account catalog` | 通过 |
| 6 | `official stream parser returns complete text and discards unfinished SSE` | 通过 |
| 7 | `official SDK sign-out clears the browser session after reload` | 通过 |

### 全新目录离线启动

测试步骤见 [tests/verify_first_run.py](../../tests/verify_first_run.py)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `empty workspace, offline 1080p keyboard navigation and first-run sample without a provider or certificates` | 通过 |
| 2 | `read-only analysis preserves the editable draft, keyboard defaults to reject, approval commits a private backup` | 通过 |
| 3 | `full process restart, refreshed startup log, old sample preserved, restored from disk without browser state` | 通过 |

### 主机页面与配对手机

测试步骤见 [tests/verify_console_ui.py](../../tests/verify_console_ui.py)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `console snapshot, largest files first, no provider call on inspection` | 通过 |
| 2 | `snapshot to provider and read-only response` | 通过 |
| 3 | `AI draft and rejection preserve original console bytes` | 通过 |
| 4 | `changing file selection cancels approval and shows the explicit target` | 通过 |
| 5 | `approved write preserves CRLF and stale edit is rejected` | 通过 |
| 6 | `selected fan app configuration changed on disk` | 通过 |
| 7 | `File Manager grant enables editing the original app file` | 通过 |
| 8 | `clear review and snapshot, Chinese labels, no browser exceptions` | 通过 |
| 9 | `storage disabled, older browser API fallbacks, file import and theme/language controls` | 通过 |
| 10 | `no-JS fallback exposes an actionable status link` | 通过 |
| 11 | `paired mobile viewport using password-protected client.p12, trusted CA, HTTPS and same LAN URL` | 通过 |
| 12 | `second browser retrieves and changes model, reuses saved key after reload` | 通过 |
| 13 | `mobile local IPv4 visible and omitted from both approved snapshot and provider request` | 通过 |
| 14 | `paired HTTPS to test provider and approved write verified on disk` | 通过 |
| 15 | `mobile restore preview, rejection, verified restore and restoring the previous edit after reopening` | 通过 |
| 16 | `stale mobile restore blocked after competing loopback browser writes` | 通过 |
| 17 | `mobile log review uses read-only skill, shows an answer and leaves file unchanged` | 通过 |

### 跨页面完整授权与读写

测试步骤见 [tests/verify_device_flow.py](../../tests/verify_device_flow.py)。

| # | 测试内容 | 测试结果 |
|---:|---|---|
| 1 | `native private configuration to paired mobile UI, official SDK S256, simulated portal callback and session` | 通过 |
| 2 | `paired mobile model list, truncated stream dropped, complete draft approved, disk readback and original restored` | 通过 |
| 3 | `WorkBuddy sign-out, no OAuth tokens in local API messages or startup log` | 通过 |
| 4 | `manual Cursor and Doubao Work transfer requires user copy and approval, no automatic cloud requests` | 通过 |
| 5 | `fan display preview, approval and recovery preserve other settings and Windows line endings` | 通过 |

### C 服务接口 215 项

| 步骤 | 测试内容 | 预期 | 实际 | 结果 |
|---:|---|---|---|---|
| [1](../../tests/verify_native.py#L216) | `hardware getters absent on desktop` | `[None, None, None, None, None, None]` | `[None, None, None, None, None, None]` | 通过 |
| [2](../../tests/verify_native.py#L218) | `uptime is a real reading` | `True` | `True` | 通过 |
| [3](../../tests/verify_native.py#L219) | `native capability advertised` | `True` | `True` | 通过 |
| [4](../../tests/verify_native.py#L221) | `console endpoint rejects {'Origin': 'https://elsewhere.invalid'}` | `403` | `403` | 通过 |
| [5](../../tests/verify_native.py#L221) | `console endpoint rejects {'Host': 'elsewhere.invalid'}` | `403` | `403` | 通过 |
| [6](../../tests/verify_native.py#L221) | `console endpoint rejects {'Content_Type': 'text/plain'}` | `403` | `403` | 通过 |
| [7](../../tests/verify_native.py#L222) | `console endpoint requires POST` | `403` | `403` | 通过 |
| [8](../../tests/verify_native.py#L224) | `fresh workspace, no fan files` | `([], False, None)` | `([], False, None)` | 通过 |
| [9](../../tests/verify_native.py#L227) | `available bytes from workspace mount` | `True` | `True` | 通过 |
| [10](../../tests/verify_native.py#L230) | `local first-run file requires explicit approval` | `(403, False)` | `(403, False)` | 通过 |
| [11](../../tests/verify_native.py#L232) | `test file cannot accept client paths` | `400` | `400` | 通过 |
| [12](../../tests/verify_native.py#L234) | `create fixed sample, verify contents and revision` | `(200, 'agent-sample.ini', 'title=Start\nlanguage=en\n', True)` | `(200, 'agent-sample.ini', 'title=Start\nlanguage=en\n', True)` | 通过 |
| [13](../../tests/verify_native.py#L237) | `existing sample never overwritten` | `(409, 'original')` | `(409, 'original')` | 通过 |
| [14](../../tests/verify_native.py#L240) | `sample refuses existing symlink` | `(409, False)` | `(409, False)` | 通过 |
| [15](../../tests/verify_native.py#L260) | `recursive inventory includes size and eligibility` | `(True, 200, False, False)` | `(True, 200, False, False)` | 通过 |
| [16](../../tests/verify_native.py#L262) | `inventory excludes links, special and hidden files` | `[]` | `[]` | 通过 |
| [17](../../tests/verify_native.py#L266) | `read preserves CRLF and returns content revision` | `(200, 'language=en\r\n', '61aabb19e212af4052e7b9b49e9905b6f61a313e9b98e5b601dc6e694bd5982d')` | `(200, 'language=en\r\n', '61aabb19e212af4052e7b9b49e9905b6f61a313e9b98e5b601dc6e694bd5982d')` | 通过 |
| [18](../../tests/verify_native.py#L269) | `read denies ../providers/openai.json` | `404` | `404` | 通过 |
| [19](../../tests/verify_native.py#L269) | `read denies /etc/passwd` | `404` | `404` | 通过 |
| [20](../../tests/verify_native.py#L269) | `read denies games//配置.ini` | `404` | `404` | 通过 |
| [21](../../tests/verify_native.py#L269) | `read denies escape/private.txt` | `404` | `404` | 通过 |
| [22](../../tests/verify_native.py#L269) | `read denies .hidden.json` | `404` | `404` | 通过 |
| [23](../../tests/verify_native.py#L269) | `read denies game.bin` | `404` | `404` | 通过 |
| [24](../../tests/verify_native.py#L269) | `read denies missing.cfg` | `404` | `404` | 通过 |
| [25](../../tests/verify_native.py#L271) | `read denies alias.txt` | `422` | `422` | 通过 |
| [26](../../tests/verify_native.py#L271) | `read denies link.txt` | `422` | `422` | 通过 |
| [27](../../tests/verify_native.py#L271) | `read denies pipe.txt` | `422` | `422` | 通过 |
| [28](../../tests/verify_native.py#L271) | `read denies bad.txt` | `422` | `422` | 通过 |
| [29](../../tests/verify_native.py#L271) | `read denies zero.txt` | `422` | `422` | 通过 |
| [30](../../tests/verify_native.py#L271) | `read denies oversize.txt` | `422` | `422` | 通过 |
| [31](../../tests/verify_native.py#L273) | `write requires affirmative approval` | `403` | `403` | 通过 |
| [32](../../tests/verify_native.py#L274) | `foreign origin cannot write` | `403` | `403` | 通过 |
| [33](../../tests/verify_native.py#L275) | `escaped NUL rejected` | `400` | `400` | 通过 |
| [34](../../tests/verify_native.py#L276) | `oversize write rejected` | `422` | `422` | 通过 |
| [35](../../tests/verify_native.py#L277) | `rejected proposals preserve original` | `'language=en\r\n'` | `'language=en\r\n'` | 通过 |
| [36](../../tests/verify_native.py#L280) | `replace, keep permissions and reread` | `(200, True, 416, 'language=中文\n', {'text': 'language=中文\n', 'revision': '0fedeb6360e259064b06e822ea47b4645eaee6a2c11010e3a3f11e92dc023353', 'backup': {'text': 'language=en\r\n', 'revision': '61aabb19e212af4052e7b9b49e9905b6f61a313e9b98e5b601dc6e694bd5982d'}})` | `(200, True, 416, 'language=中文\n', {'text': 'language=中文\n', 'revision': '0fedeb6360e259064b06e822ea47b4645eaee6a2c11010e3a3f11e92dc023353', 'backup': {'text': 'language=en\r\n', 'revision': '61aabb19e212af4052e7b9b49e9905b6f61a313e9b98e5b601dc6e694bd5982d'}})` | 通过 |
| [37](../../tests/verify_native.py#L290) | `first write backs up exact CRLF and revision` | `{'text': 'language=en\r\n', 'revision': '61aabb19e212af4052e7b9b49e9905b6f61a313e9b98e5b601dc6e694bd5982d'}` | `{'text': 'language=en\r\n', 'revision': '61aabb19e212af4052e7b9b49e9905b6f61a313e9b98e5b601dc6e694bd5982d'}` | 通过 |
| [38](../../tests/verify_native.py#L291) | `private on-device backup directory and file` | `(448, 384, True)` | `(448, 384, True)` | 通过 |
| [39](../../tests/verify_native.py#L295) | `restore requires approval` | `403` | `403` | 通过 |
| [40](../../tests/verify_native.py#L296) | `restore checks origin` | `403` | `403` | 通过 |
| [41](../../tests/verify_native.py#L297) | `restore rejects supplied text` | `400` | `400` | 通过 |
| [42](../../tests/verify_native.py#L298) | `restore binds current revision` | `409` | `409` | 通过 |
| [43](../../tests/verify_native.py#L299) | `restore binds backup revision` | `409` | `409` | 通过 |
| [44](../../tests/verify_native.py#L300) | `restore requires backup revision` | `400` | `400` | 通过 |
| [45](../../tests/verify_native.py#L302) | `no-op preserves previous revision` | `{'text': 'language=中文\n', 'revision': '0fedeb6360e259064b06e822ea47b4645eaee6a2c11010e3a3f11e92dc023353', 'backup': {'text': 'language=en\r\n', 'revision': '61aabb19e212af4052e7b9b49e9905b6f61a313e9b98e5b601dc6e694bd5982d'}}` | `{'text': 'language=中文\n', 'revision': '0fedeb6360e259064b06e822ea47b4645eaee6a2c11010e3a3f11e92dc023353', 'backup': {'text': 'language=en\r\n', 'revision': '61aabb19e212af4052e7b9b49e9905b6f61a313e9b98e5b601dc6e694bd5982d'}}` | 通过 |
| [46](../../tests/verify_native.py#L306) | `deleted backup blocks pending restore` | `409` | `409` | 通过 |
| [47](../../tests/verify_native.py#L308) | `linked backup blocks write` | `503` | `503` | 通过 |
| [48](../../tests/verify_native.py#L315) | `multiply linked backup refused` | `503` | `503` | 通过 |
| [49](../../tests/verify_native.py#L318) | `unprotected backup withheld on read` | `'language=中文\n'` | `'language=中文\n'` | 通过 |
| [50](../../tests/verify_native.py#L321) | `unprotected backup flagged but not disclosed` | `(True, False)` | `(True, False)` | 通过 |
| [51](../../tests/verify_native.py#L323) | `unprotected backup refused` | `503` | `503` | 通过 |
| [52](../../tests/verify_native.py#L326) | `unprotected backup directory refused` | `503` | `503` | 通过 |
| [53](../../tests/verify_native.py#L330) | `symlinked backup directory rejected` | `503` | `503` | 通过 |
| [54](../../tests/verify_native.py#L334) | `corrupt backup blocks restore` | `503` | `503` | 通过 |
| [55](../../tests/verify_native.py#L335) | `corrupt backup blocks overwrite` | `503` | `503` | 通过 |
| [56](../../tests/verify_native.py#L337) | `failed backups and denied restores preserve file` | `'language=中文\n'` | `'language=中文\n'` | 通过 |
| [57](../../tests/verify_native.py#L340) | `approved restore exact bytes and mode` | `(200, 'language=en\r\n', 416)` | `(200, 'language=en\r\n', 416)` | 通过 |
| [58](../../tests/verify_native.py#L342) | `restoring also backs up the replaced revision` | `'language=中文\n'` | `'language=中文\n'` | 通过 |
| [59](../../tests/verify_native.py#L343) | `duplicate restore conflicts` | `409` | `409` | 通过 |
| [60](../../tests/verify_native.py#L344) | `undo restore returns to saved state` | `{'text': 'language=中文\n', 'revision': '0fedeb6360e259064b06e822ea47b4645eaee6a2c11010e3a3f11e92dc023353', 'backup': {'text': 'language=en\r\n', 'revision': '61aabb19e212af4052e7b9b49e9905b6f61a313e9b98e5b601dc6e694bd5982d'}}` | `{'text': 'language=中文\n', 'revision': '0fedeb6360e259064b06e822ea47b4645eaee6a2c11010e3a3f11e92dc023353', 'backup': {'text': 'language=en\r\n', 'revision': '61aabb19e212af4052e7b9b49e9905b6f61a313e9b98e5b601dc6e694bd5982d'}}` | 通过 |
| [61](../../tests/verify_native.py#L345) | `one backup per target without temporary files` | `[PosixPath('fixture-data/backups/2d258928be129e2f88e2090cf4c7fa345b0ce745d412c0fb8b2c7624bee2ae84.bak')]` | `[PosixPath('fixture-data/backups/2d258928be129e2f88e2090cf4c7fa345b0ce745d412c0fb8b2c7624bee2ae84.bak')]` | 通过 |
| [62](../../tests/verify_native.py#L346) | `stale draft rejected` | `409` | `409` | 通过 |
| [63](../../tests/verify_native.py#L350) | `two clients approving same revision` | `[200, 409]` | `[200, 409]` | 通过 |
| [64](../../tests/verify_native.py#L351) | `concurrent loser does not change backup` | `'language=中文\n'` | `'language=中文\n'` | 通过 |
| [65](../../tests/verify_native.py#L357) | `backup preserves 1 MiB at limit` | `(200, True)` | `(200, True)` | 通过 |
| [66](../../tests/verify_native.py#L358) | `restore 1 MiB with empty-file undo` | `(200, True)` | `(200, True)` | 通过 |
| [67](../../tests/verify_native.py#L360) | `empty backup is restorable` | `''` | `''` | 通过 |
| [68](../../tests/verify_native.py#L367) | `workspace log listed read-only` | `(False, True)` | `(False, True)` | 通过 |
| [69](../../tests/verify_native.py#L369) | `workspace log opens unchanged` | `(200, '中文 log\r\n', True)` | `(200, '中文 log\r\n', True)` | 通过 |
| [70](../../tests/verify_native.py#L371) | `workspace log denies write` | `403` | `403` | 通过 |
| [71](../../tests/verify_native.py#L372) | `workspace log denies restore` | `403` | `403` | 通过 |
| [72](../../tests/verify_native.py#L373) | `workspace log stays untouched` | `('中文 log\r\n', False)` | `('中文 log\r\n', False)` | 通过 |
| [73](../../tests/verify_native.py#L377) | `oversized log rejected` | `422` | `422` | 通过 |
| [74](../../tests/verify_native.py#L378) | `private file untouched` | `'private'` | `'private'` | 通过 |
| [75](../../tests/verify_native.py#L385) | `active fan config /data/fan_control.ini` | `'/data/fan_control.ini'` | `'/data/fan_control.ini'` | 通过 |
| [76](../../tests/verify_native.py#L385) | `active fan config /mnt/usb7/fan_control.ini` | `'/mnt/usb7/fan_control.ini'` | `'/mnt/usb7/fan_control.ini'` | 通过 |
| [77](../../tests/verify_native.py#L385) | `active fan config /mnt/usb0/fan_control.ini` | `'/mnt/usb0/fan_control.ini'` | `'/mnt/usb0/fan_control.ini'` | 通过 |
| [78](../../tests/verify_native.py#L391) | `fan config rejects 'show_status=2'` | `422` | `422` | 通过 |
| [79](../../tests/verify_native.py#L391) | `fan config rejects 'interval=0'` | `422` | `422` | 通过 |
| [80](../../tests/verify_native.py#L391) | `fan config rejects 'interval=3601'` | `422` | `422` | 通过 |
| [81](../../tests/verify_native.py#L391) | `fan config rejects 'target_temperature=91'` | `422` | `422` | 通过 |
| [82](../../tests/verify_native.py#L391) | `fan config rejects 'use_fahrenheit=1\ntarget_temperature=70'` | `422` | `422` | 通过 |
| [83](../../tests/verify_native.py#L391) | `fan config rejects 'unknown=1'` | `422` | `422` | 通过 |
| [84](../../tests/verify_native.py#L391) | `fan config rejects 'enable=1\nenable=0'` | `422` | `422` | 通过 |
| [85](../../tests/verify_native.py#L391) | `fan config rejects 'xmb_target_temperature=29'` | `422` | `422` | 通过 |
| [86](../../tests/verify_native.py#L393) | `active fan config write verified` | `(200, 'show_status=1\nuse_fahrenheit=1\ntarget_temperature=158\ninterval=8\nxmb_target_temperature=0\n')` | `(200, 'show_status=1\nuse_fahrenheit=1\ntarget_temperature=158\ninterval=8\nxmb_target_temperature=0\n')` | 通过 |
| [87](../../tests/verify_native.py#L396) | `fan restore preview tied to active USB` | `{'text': 'show_status=0\ninterval=7\n', 'revision': 'f3744717985b88ed7d17e0181a4bab14ca6798ac6d4b8d7aa78b9ef39995c16a'}` | `{'text': 'show_status=0\ninterval=7\n', 'revision': 'f3744717985b88ed7d17e0181a4bab14ca6798ac6d4b8d7aa78b9ef39995c16a'}` | 通过 |
| [88](../../tests/verify_native.py#L397) | `approved fan restore verified` | `(200, 'show_status=0\ninterval=7\n')` | `(200, 'show_status=0\ninterval=7\n')` | 通过 |
| [89](../../tests/verify_native.py#L402) | `restore validates even a preexisting invalid fan setting` | `(422, 'show_status=1\nuse_fahrenheit=1\ntarget_temperature=158\ninterval=8\nxmb_target_temperature=0\n')` | `(422, 'show_status=1\nuse_fahrenheit=1\ntarget_temperature=158\ninterval=8\nxmb_target_temperature=0\n')` | 通过 |
| [90](../../tests/verify_native.py#L405) | `USB removal blocks restore to fallback` | `409` | `409` | 通过 |
| [91](../../tests/verify_native.py#L406) | `USB removal invalidates pending target` | `409` | `409` | 通过 |
| [92](../../tests/verify_native.py#L407) | `fallback config unchanged` | `'show_status=0\ninterval=7\n'` | `'show_status=0\ninterval=7\n'` | 通过 |
| [93](../../tests/verify_native.py#L408) | `fan path must be active fixed path` | `404` | `404` | 通过 |
| [94](../../tests/verify_native.py#L415) | `existing app file requires console grant` | `404` | `404` | 通过 |
| [95](../../tests/verify_native.py#L418) | `granted app file listed` | `['demo/settings.json']` | `['demo/settings.json']` | 通过 |
| [96](../../tests/verify_native.py#L422) | `approved write to original app path` | `(200, '{"language":"zh"}')` | `(200, '{"language":"zh"}')` | 通过 |
| [97](../../tests/verify_native.py#L424) | `app restoration before grant withdrawal` | `(200, '{"language":"en"}')` | `(200, '{"language":"en"}')` | 通过 |
| [98](../../tests/verify_native.py#L430) | `same path in another scope has no access to app backup` | `409` | `409` | 通过 |
| [99](../../tests/verify_native.py#L434) | `misplaced backup is never shown` | `True` | `True` | 通过 |
| [100](../../tests/verify_native.py#L435) | `misplaced backup cannot be restored` | `503` | `503` | 通过 |
| [101](../../tests/verify_native.py#L367) | `app log listed read-only` | `(False, True)` | `(False, True)` | 通过 |
| [102](../../tests/verify_native.py#L369) | `app log opens unchanged` | `(200, '中文 log\r\n', True)` | `(200, '中文 log\r\n', True)` | 通过 |
| [103](../../tests/verify_native.py#L371) | `app log denies write` | `403` | `403` | 通过 |
| [104](../../tests/verify_native.py#L372) | `app log denies restore` | `403` | `403` | 通过 |
| [105](../../tests/verify_native.py#L373) | `app log stays untouched` | `('中文 log\r\n', False)` | `('中文 log\r\n', False)` | 通过 |
| [106](../../tests/verify_native.py#L439) | `File Manager grant mode diagnosed` | `True` | `True` | 通过 |
| [107](../../tests/verify_native.py#L440) | `writable-by-others grant list rejected` | `404` | `404` | 通过 |
| [108](../../tests/verify_native.py#L447) | `console grant rejects reserved/traversal path ps5-ai-agent/providers/key.json` | `404` | `404` | 通过 |
| [109](../../tests/verify_native.py#L447) | `console grant rejects reserved/traversal path ../demo/settings.json` | `404` | `404` | 通过 |
| [110](../../tests/verify_native.py#L448) | `revoked app file grant rejects restore` | `404` | `404` | 通过 |
| [111](../../tests/verify_native.py#L449) | `revoked app file grant rejects pending write` | `404` | `404` | 通过 |
| [112](../../tests/verify_native.py#L454) | `oversize inventory labelled partial` | `True` | `True` | 通过 |
| [113](../../tests/verify_native.py#L455) | `unknown console tool` | `404` | `404` | 通过 |
| [114](../../tests/verify_native.py#L458) | `read-only snapshot skill through real service and TLS fixture` | `200` | `200` | 通过 |
| [115](../../tests/verify_native.py#L459) | `snapshot uses interpretation prompt` | `True` | `True` | 通过 |
| [116](../../tests/verify_native.py#L468) | `static /` | `(200, True)` | `(200, True)` | 通过 |
| [117](../../tests/verify_native.py#L468) | `static /app.js` | `(200, True)` | `(200, True)` | 通过 |
| [118](../../tests/verify_native.py#L468) | `static /style.css` | `(200, True)` | `(200, True)` | 通过 |
| [119](../../tests/verify_native.py#L470) | `index.html redirect` | `(301, './')` | `(301, './')` | 通过 |
| [120](../../tests/verify_native.py#L471) | `missing asset` | `404` | `404` | 通过 |
| [121](../../tests/verify_native.py#L472) | `embedded skill not served` | `404` | `404` | 通过 |
| [122](../../tests/verify_native.py#L473) | `CA bundle not served` | `404` | `404` | 通过 |
| [123](../../tests/verify_native.py#L474) | `launcher metadata not served` | `404` | `404` | 通过 |
| [124](../../tests/verify_native.py#L477) | `wrong method` | `403` | `403` | 通过 |
| [125](../../tests/verify_native.py#L478) | `foreign origin` | `403` | `403` | 通过 |
| [126](../../tests/verify_native.py#L479) | `foreign host` | `403` | `403` | 通过 |
| [127](../../tests/verify_native.py#L480) | `non-JSON content type` | `403` | `403` | 通过 |
| [128](../../tests/verify_native.py#L481) | `malformed JSON` | `400` | `400` | 通过 |
| [129](../../tests/verify_native.py#L482) | `non-string field` | `400` | `400` | 通过 |
| [130](../../tests/verify_native.py#L483) | `oversized body` | `400` | `400` | 通过 |
| [131](../../tests/verify_native.py#L484) | `unknown provider` | `400` | `400` | 通过 |
| [132](../../tests/verify_native.py#L485) | `missing key` | `400` | `400` | 通过 |
| [133](../../tests/verify_native.py#L486) | `blank key` | `400` | `400` | 通过 |
| [134](../../tests/verify_native.py#L487) | `header injection key` | `400` | `400` | 通过 |
| [135](../../tests/verify_native.py#L489) | `reject stored key with '\r'` | `400` | `400` | 通过 |
| [136](../../tests/verify_native.py#L489) | `reject stored key with '\n'` | `400` | `400` | 通过 |
| [137](../../tests/verify_native.py#L491) | `rejected key leaves profile absent` | `False` | `False` | 通过 |
| [138](../../tests/verify_native.py#L492) | `missing instruction` | `400` | `400` | 通过 |
| [139](../../tests/verify_native.py#L493) | `unknown skill` | `400` | `400` | 通过 |
| [140](../../tests/verify_native.py#L494) | `content over 1 MiB` | `400` | `400` | 通过 |
| [141](../../tests/verify_native.py#L495) | `unknown profile action` | `404` | `404` | 通过 |
| [142](../../tests/verify_native.py#L496) | `key too long` | `400` | `400` | 通过 |
| [143](../../tests/verify_native.py#L500) | `OpenAI / Codex save profile` | `(200, {'configured': True, 'model': 'fixture-model'})` | `(200, {'configured': True, 'model': 'fixture-model'})` | 通过 |
| [144](../../tests/verify_native.py#L504) | `OpenAI / Codex models with saved key` | `(200, ['fixture-model'], ('api.openai.com', 'GET', '/v1/models'))` | `(200, ['fixture-model'], ('api.openai.com', 'GET', '/v1/models'))` | 通过 |
| [145](../../tests/verify_native.py#L509) | `OpenAI / Codex edit` | `(200, 'title=开始 {player}', ('api.openai.com', 'POST', '/v1/chat/completions'))` | `(200, 'title=开始 {player}', ('api.openai.com', 'POST', '/v1/chat/completions'))` | 通过 |
| [146](../../tests/verify_native.py#L515) | `OpenAI / Codex request shape` | `(True, 'title=Start {player}', 'zh')` | `(True, 'title=Start {player}', 'zh')` | 通过 |
| [147](../../tests/verify_native.py#L500) | `Claude save profile` | `(200, {'configured': True, 'model': 'fixture-model'})` | `(200, {'configured': True, 'model': 'fixture-model'})` | 通过 |
| [148](../../tests/verify_native.py#L504) | `Claude models with saved key` | `(200, ['fixture-model'], ('api.anthropic.com', 'GET', '/v1/models'))` | `(200, ['fixture-model'], ('api.anthropic.com', 'GET', '/v1/models'))` | 通过 |
| [149](../../tests/verify_native.py#L509) | `Claude edit` | `(200, 'title=开始 {player}', ('api.anthropic.com', 'POST', '/v1/messages'))` | `(200, 'title=开始 {player}', ('api.anthropic.com', 'POST', '/v1/messages'))` | 通过 |
| [150](../../tests/verify_native.py#L515) | `Claude request shape` | `(True, 'title=Start {player}', 'zh')` | `(True, 'title=Start {player}', 'zh')` | 通过 |
| [151](../../tests/verify_native.py#L500) | `Grok save profile` | `(200, {'configured': True, 'model': 'fixture-model'})` | `(200, {'configured': True, 'model': 'fixture-model'})` | 通过 |
| [152](../../tests/verify_native.py#L504) | `Grok models with saved key` | `(200, ['fixture-model'], ('api.x.ai', 'GET', '/v1/models'))` | `(200, ['fixture-model'], ('api.x.ai', 'GET', '/v1/models'))` | 通过 |
| [153](../../tests/verify_native.py#L509) | `Grok edit` | `(200, 'title=开始 {player}', ('api.x.ai', 'POST', '/v1/chat/completions'))` | `(200, 'title=开始 {player}', ('api.x.ai', 'POST', '/v1/chat/completions'))` | 通过 |
| [154](../../tests/verify_native.py#L515) | `Grok request shape` | `(True, 'title=Start {player}', 'zh')` | `(True, 'title=Start {player}', 'zh')` | 通过 |
| [155](../../tests/verify_native.py#L500) | `DeepSeek save profile` | `(200, {'configured': True, 'model': 'fixture-model'})` | `(200, {'configured': True, 'model': 'fixture-model'})` | 通过 |
| [156](../../tests/verify_native.py#L504) | `DeepSeek models with saved key` | `(200, ['fixture-model'], ('api.deepseek.com', 'GET', '/v1/models'))` | `(200, ['fixture-model'], ('api.deepseek.com', 'GET', '/v1/models'))` | 通过 |
| [157](../../tests/verify_native.py#L509) | `DeepSeek edit` | `(200, 'title=开始 {player}', ('api.deepseek.com', 'POST', '/v1/chat/completions'))` | `(200, 'title=开始 {player}', ('api.deepseek.com', 'POST', '/v1/chat/completions'))` | 通过 |
| [158](../../tests/verify_native.py#L515) | `DeepSeek request shape` | `(True, 'title=Start {player}', 'zh')` | `(True, 'title=Start {player}', 'zh')` | 通过 |
| [159](../../tests/verify_native.py#L500) | `豆包 / Ark save profile` | `(200, {'configured': True, 'model': 'fixture-model'})` | `(200, {'configured': True, 'model': 'fixture-model'})` | 通过 |
| [160](../../tests/verify_native.py#L504) | `豆包 / Ark models with saved key` | `(200, ['fixture-model'], ('ark.cn-beijing.volces.com', 'GET', '/api/v3/models'))` | `(200, ['fixture-model'], ('ark.cn-beijing.volces.com', 'GET', '/api/v3/models'))` | 通过 |
| [161](../../tests/verify_native.py#L509) | `豆包 / Ark edit` | `(200, 'title=开始 {player}', ('ark.cn-beijing.volces.com', 'POST', '/api/v3/chat/completions'))` | `(200, 'title=开始 {player}', ('ark.cn-beijing.volces.com', 'POST', '/api/v3/chat/completions'))` | 通过 |
| [162](../../tests/verify_native.py#L515) | `豆包 / Ark request shape` | `(True, 'title=Start {player}', 'zh')` | `(True, 'title=Start {player}', 'zh')` | 通过 |
| [163](../../tests/verify_native.py#L500) | `OpenRouter save profile` | `(200, {'configured': True, 'model': 'fixture-model'})` | `(200, {'configured': True, 'model': 'fixture-model'})` | 通过 |
| [164](../../tests/verify_native.py#L504) | `OpenRouter models with saved key` | `(200, ['fixture-model'], ('openrouter.ai', 'GET', '/api/v1/models'))` | `(200, ['fixture-model'], ('openrouter.ai', 'GET', '/api/v1/models'))` | 通过 |
| [165](../../tests/verify_native.py#L509) | `OpenRouter edit` | `(200, 'title=开始 {player}', ('openrouter.ai', 'POST', '/api/v1/chat/completions'))` | `(200, 'title=开始 {player}', ('openrouter.ai', 'POST', '/api/v1/chat/completions'))` | 通过 |
| [166](../../tests/verify_native.py#L515) | `OpenRouter request shape` | `(True, 'title=Start {player}', 'zh')` | `(True, 'title=Start {player}', 'zh')` | 通过 |
| [167](../../tests/verify_native.py#L500) | `Qwen / DashScope save profile` | `(200, {'configured': True, 'model': 'fixture-model'})` | `(200, {'configured': True, 'model': 'fixture-model'})` | 通过 |
| [168](../../tests/verify_native.py#L504) | `Qwen / DashScope models with saved key` | `(200, ['fixture-model'], ('dashscope.aliyuncs.com', 'GET', '/compatible-mode/v1/models'))` | `(200, ['fixture-model'], ('dashscope.aliyuncs.com', 'GET', '/compatible-mode/v1/models'))` | 通过 |
| [169](../../tests/verify_native.py#L509) | `Qwen / DashScope edit` | `(200, 'title=开始 {player}', ('dashscope.aliyuncs.com', 'POST', '/compatible-mode/v1/chat/completions'))` | `(200, 'title=开始 {player}', ('dashscope.aliyuncs.com', 'POST', '/compatible-mode/v1/chat/completions'))` | 通过 |
| [170](../../tests/verify_native.py#L515) | `Qwen / DashScope request shape` | `(True, 'title=Start {player}', 'zh')` | `(True, 'title=Start {player}', 'zh')` | 通过 |
| [171](../../tests/verify_native.py#L500) | `Kimi save profile` | `(200, {'configured': True, 'model': 'fixture-model'})` | `(200, {'configured': True, 'model': 'fixture-model'})` | 通过 |
| [172](../../tests/verify_native.py#L504) | `Kimi models with saved key` | `(200, ['fixture-model'], ('api.moonshot.ai', 'GET', '/v1/models'))` | `(200, ['fixture-model'], ('api.moonshot.ai', 'GET', '/v1/models'))` | 通过 |
| [173](../../tests/verify_native.py#L509) | `Kimi edit` | `(200, 'title=开始 {player}', ('api.moonshot.ai', 'POST', '/v1/chat/completions'))` | `(200, 'title=开始 {player}', ('api.moonshot.ai', 'POST', '/v1/chat/completions'))` | 通过 |
| [174](../../tests/verify_native.py#L515) | `Kimi request shape` | `(True, 'title=Start {player}', 'zh')` | `(True, 'title=Start {player}', 'zh')` | 通过 |
| [175](../../tests/verify_native.py#L500) | `Zhipu GLM save profile` | `(200, {'configured': True, 'model': 'fixture-model'})` | `(200, {'configured': True, 'model': 'fixture-model'})` | 通过 |
| [176](../../tests/verify_native.py#L504) | `Zhipu GLM models with saved key` | `(200, ['fixture-model'], ('open.bigmodel.cn', 'GET', '/api/paas/v4/models'))` | `(200, ['fixture-model'], ('open.bigmodel.cn', 'GET', '/api/paas/v4/models'))` | 通过 |
| [177](../../tests/verify_native.py#L509) | `Zhipu GLM edit` | `(200, 'title=开始 {player}', ('open.bigmodel.cn', 'POST', '/api/paas/v4/chat/completions'))` | `(200, 'title=开始 {player}', ('open.bigmodel.cn', 'POST', '/api/paas/v4/chat/completions'))` | 通过 |
| [178](../../tests/verify_native.py#L515) | `Zhipu GLM request shape` | `(True, 'title=Start {player}', 'zh')` | `(True, 'title=Start {player}', 'zh')` | 通过 |
| [179](../../tests/verify_native.py#L522) | `Codex Responses route and multipart draft` | `(200, 'title=开始 {player}', ('api.openai.com', 'POST', '/v1/responses'))` | `(200, 'title=开始 {player}', ('api.openai.com', 'POST', '/v1/responses'))` | 通过 |
| [180](../../tests/verify_native.py#L526) | `Codex instructions, input and storage opt-out` | `('gpt-fixture-codex', True, True, False, {'instruction': 'zh', 'document': 'title=Start {player}'})` | `('gpt-fixture-codex', True, True, False, {'instruction': 'zh', 'document': 'title=Start {player}'})` | 通过 |
| [181](../../tests/verify_native.py#L530) | `reject Codex failed` | `(502, 'Incomplete model output\n')` | `(502, 'Incomplete model output\n')` | 通过 |
| [182](../../tests/verify_native.py#L530) | `reject Codex incomplete` | `(502, 'Incomplete model output\n')` | `(502, 'Incomplete model output\n')` | 通过 |
| [183](../../tests/verify_native.py#L530) | `reject Codex unfinished-message` | `(502, 'Incomplete model output\n')` | `(502, 'Incomplete model output\n')` | 通过 |
| [184](../../tests/verify_native.py#L530) | `reject Codex refusal` | `(502, 'Incomplete model output\n')` | `(502, 'Incomplete model output\n')` | 通过 |
| [185](../../tests/verify_native.py#L530) | `reject Codex other-role` | `(502, 'Incomplete model output\n')` | `(502, 'Incomplete model output\n')` | 通过 |
| [186](../../tests/verify_native.py#L530) | `reject Codex no-message` | `(502, 'Incomplete model output\n')` | `(502, 'Incomplete model output\n')` | 通过 |
| [187](../../tests/verify_native.py#L530) | `reject Codex tool` | `(502, 'Incomplete model output\n')` | `(502, 'Incomplete model output\n')` | 通过 |
| [188](../../tests/verify_native.py#L530) | `reject Codex commentary-only` | `(502, 'Incomplete model output\n')` | `(502, 'Incomplete model output\n')` | 通过 |
| [189](../../tests/verify_native.py#L533) | `Codex model listing keeps GET models` | `('api.openai.com', 'GET', '/v1/models')` | `('api.openai.com', 'GET', '/v1/models')` | 通过 |
| [190](../../tests/verify_native.py#L535) | `other provider with Codex model retains Chat Completions` | `('openrouter.ai', 'POST', '/api/v1/chat/completions')` | `('openrouter.ai', 'POST', '/api/v1/chat/completions')` | 通过 |
| [191](../../tests/verify_native.py#L536) | `Claude malformed trailing block rejects partial draft` | `(502, 'Incomplete model output\n')` | `(502, 'Incomplete model output\n')` | 通过 |
| [192](../../tests/verify_native.py#L542) | `skill ps5-app-localization` | `True` | `True` | 通过 |
| [193](../../tests/verify_native.py#L542) | `skill ps5-storage-inventory` | `True` | `True` | 通过 |
| [194](../../tests/verify_native.py#L544) | `chunked provider response` | `(200, '{"text":"title=开始 {player}"}\n')` | `(200, '{"text":"title=开始 {player}"}\n')` | 通过 |
| [195](../../tests/verify_native.py#L546) | `provider 429` | `(502, 'Provider HTTP 429\n')` | `(502, 'Provider HTTP 429\n')` | 通过 |
| [196](../../tests/verify_native.py#L547) | `provider 401` | `(502, 'Provider HTTP 401\n')` | `(502, 'Provider HTTP 401\n')` | 通过 |
| [197](../../tests/verify_native.py#L548) | `truncated output` | `(502, 'Incomplete model output\n')` | `(502, 'Incomplete model output\n')` | 通过 |
| [198](../../tests/verify_native.py#L551) | `directory mode` | `448` | `448` | 通过 |
| [199](../../tests/verify_native.py#L552) | `profile file modes` | `{384}` | `{384}` | 通过 |
| [200](../../tests/verify_native.py#L553) | `status hides key` | `True` | `True` | 通过 |
| [201](../../tests/verify_native.py#L556) | `reject group-readable profile` | `500` | `500` | 通过 |
| [202](../../tests/verify_native.py#L559) | `corrupt profile` | `500` | `500` | 通过 |
| [203](../../tests/verify_native.py#L560) | `resave repairs profile` | `200` | `200` | 通过 |
| [204](../../tests/verify_native.py#L562) | `replaced key is used` | `(502, 'Provider HTTP 401\n')` | `(502, 'Provider HTTP 401\n')` | 通过 |
| [205](../../tests/verify_native.py#L565) | `change model while retaining private key` | `(200, {'model': 'second-model', 'configured': True})` | `(200, {'configured': True, 'model': 'second-model'})` | 通过 |
| [206](../../tests/verify_native.py#L567) | `model-only change stored` | `'second-model'` | `'second-model'` | 通过 |
| [207](../../tests/verify_native.py#L568) | `key still authorizes after model change` | `200` | `200` | 通过 |
| [208](../../tests/verify_native.py#L569) | `remove profile` | `200` | `200` | 通过 |
| [209](../../tests/verify_native.py#L570) | `model-only change after removal denied` | `400` | `400` | 通过 |
| [210](../../tests/verify_native.py#L571) | `remove again` | `200` | `200` | 通过 |
| [211](../../tests/verify_native.py#L572) | `models after remove` | `400` | `400` | 通过 |
| [212](../../tests/verify_native.py#L184) | `backup survives restart` | `(200, 'language=中文\n')` | `(200, 'language=中文\n')` | 通过 |
| [213](../../tests/verify_native.py#L186) | `profile survives restart` | `200` | `200` | 通过 |
| [214](../../tests/verify_native.py#L188) | `models after remove` | `400` | `400` | 通过 |
| [215](../../tests/verify_native.py#L198) | `untrusted certificate rejected` | `(502, 'Provider unavailable\n')` | `(502, 'Provider unavailable\n')` | 通过 |
