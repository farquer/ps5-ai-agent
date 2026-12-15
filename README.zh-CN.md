# PS5 AI Agent

<img src="launcher/icon0.png" width="144" height="144" alt="带有 PS5 机身轮廓和 AI Agent 字样的应用图标">

**[English](README.md)** · [上机使用](#在-ps5-上运行) · [构建](#构建-ps5-elf) · [测试](#桌面构建与测试) · [项目结构](#项目结构)

PS5 AI Agent 将 C 服务、双语网页、技能和媒体入口资源打包进一个 PS5 原生 ELF。主机独立运行，无需电脑常驻。生成草稿时通过互联网请求所选模型服务。保存的 Key 留在主机上，浏览器只能读到配置状态和模型名。

正常使用请加载 **`ps5-ai-agent.elf`**。若无法启动，请看[启动排查与独立诊断 ELF](docs/STARTUP-CHECK.md#简体中文)。

**v0.5.7 更新**  在对话中说「帮我找配置文件」，或点「文件」添加 PS5 文件。修改后可直接查看历史、对比差异和恢复备份，全程无需输入路径。

**[下载 v0.5.7 正式版](https://github.com/farquer/ps5-ai-agent/releases/tag/v0.5.7)** 和同一发行页的 SHA-256 校验文件。本版面向 PS5 13.60，实机验收待完成。[PS5 实现依据与逐项限制](docs/PS5-REFERENCES.md#简体中文) · [v0.5.0 模拟验证和实机清单](docs/reports/simulation-v0.5.0.md) · [v0.4.2 历史记录](docs/reports/acceptance-v0.4.2.md)

## 在 PS5 上运行

1. 在 `ps5-ai-agent.elf` 及同名 `.sha256` 所在目录执行 `sha256sum -c ps5-ai-agent.elf.sha256`。macOS 可用 `shasum -a 256 -c ps5-ai-agent.elf.sha256`。选择 PS5 版，文件名不含 `linux`。
2. 用现有 Payload Manager 加载一次。程序先尝试写入 `boot.log` 并请求显示 `START` 通知，随后打开 `startup.log`。成功监听后请求系统显示版本和本机地址，局域网就绪时另报手机地址。端口绑定失败时请求显示重试提示。中文系统优先显示中文，语言接口不可用时回退英文。无需点击调试弹窗。通知可能被系统合并或隐藏，请同时检查 `startup.log` 和 `/api/status`。
3. 在 PS5 主屏「媒体」打开「PS5 AI 助手」或「PS5 AI Agent」。快捷方式指向 `http://127.0.0.1:3010/`，仅在服务运行时有效。重启主机后需先重新加载 ELF。进入「设置 → 连接与启动状态」，核对平台、版本和各入口状态。

本版对 [SDK v0.50 的六个目录相对文件接口](https://github.com/ps5-payload-dev/sdk/blob/4122b714c7e7a9449d403812b9d640bf7a55af3f/libc/syscalls.c#L1801-L1948)按 [FreeBSD amd64 约定](https://github.com/freebsd/freebsd-src/blob/releng/12.4/lib/libc/amd64/SYS.h)处理错误返回。升级 SDK 前需重新核对，构建检查会验证 ELF 中的适配代码。监听检查使用 [File Manager 也用到的套接字接口](https://github.com/owendswang/ps5-web-file-manager/blob/24e878dba9afb04885b2ffd825e14d803c4635b5/src/transfer.c#L243)，重试阈值由本项目设定。

### 手机、平板和电脑直连

加载 ELF 后，同一子网的浏览器直接打开 **`http://<PS5的IP>:3010/`**。例如 PS5 是 `192.168.1.50`，就输入 `http://192.168.1.50:3010/`，记得带 `http://`。**无需配对、密码、证书或常驻电脑。** PS5 本机和手机都用 3010，分别监听本机地址和内网地址。即使媒体图标暂未出现，也能独立测试手机入口。

- 查看 PS5 的局域网通知或「设置 → 连接与启动状态」中的实际地址。原生服务选择第一个已启用、子网掩码有效的私有 IPv4 接口，只接受该子网的连接。访客 Wi-Fi、终端隔离、不同 VLAN 都可能导致无法连接。
- **仅在可信内网使用，切勿将 3010 映射到公网。** 同一子网里能连接服务的设备都能读已授权文件和备份、批准写回、改模型设置、使用已有模型额度。审批用于确认编辑内容，不能验证操作者身份。HTTP 不加密，已保存的 Key 不会回显，但在手机输入新 Key 会明文传到 PS5，建议在主机页面录入。
- 如果只想在主机上使用，创建 `/data/ps5-ai-agent/lan/disabled` 后重新加载 ELF。移除该文件并重新加载即可恢复直连。九家 API Key 供应商均可用直连模式。可选的 [WorkBuddy 云应用登录](docs/WORKBUDDY.md#简体中文)要求将局域网入口切换为 HTTPS。

日志、工作区和模型配置均在 `/data/ps5-ai-agent/` 下。系统快捷方式文件位于 `/user/app/AIAG03010/sce_sys/`。程序检查标题 ID、媒体分类、默认标题、本机 URL、512×512 PNG 的结构和校验码。缺失或空文件会补齐，不兼容的非空文件会先备份到项目数据目录，编号如 `param.json.1.bak`、`icon0.png.1.bak`。备份失败保留原文件，兼容的自定义标题和图标会保留。注册失败在下次启动时重试。

### 手机配置 GLM 与服务恢复

本版沿用 `/data/ps5-ai-agent/` 里的配置，不导入、不删除旧目录。从旧目录切换时需重新填写密钥并配置权限。请在可信子网内操作。

1. 手机打开「模型管理 → Zhipu GLM」，填写 API Key，等待自动拉取模型列表。从下拉框选择模型，点「保存密钥和模型」。保存后输入框会清空。主机以明文保存到 `providers/zhipu.json`，权限为 `0600`，请勿分享此文件。
2. 使用已保存的 Key 时保持密钥框为空，打开模型管理自动拉取列表，也可点「从供应商刷新模型」重试。供应商暂时不可用时可先单独保存 Key。新模型必须从列表中选择。测试生成可能产生费用。
3. 主机明确禁用模型时，在 PS5 本机「设置 → 主机文件与模型权限」中调整。策略读取失败时会阻止发送，并显示 `directory`（目录）、`open`（打开）、`metadata`（文件类型、权限或大小）、`read`（读取）或 `format`（内容格式）。首次使用且策略文件不存在时使用内置默认值。连接、策略、密钥存储与供应商错误分别显示。

服务运行期间每 5 秒检查监听状态，约每 15 秒探测本机 HTTP。首次检查成功后，连续两次检测到监听丢失，或连续三次本机 HTTP 无响应时，程序会尝试重建对应监听。进程已退出时仍需重新加载。如果两端同时断开，请记下时间，查看 `startup.log` 和 `startup.previous.log` 中的运行记录、重建提示和端口绑定错误。主循环每 60 次（约 5 分钟）记录一次运行状态。这些检查不会调用模型。

### 在聊天里找文件、发送和回滚

1. 在「对话与记忆」发送「帮我找一下 demo 的配置文件」「找风扇配置」或「列出工作区日志」，也可以点输入框旁的「文件」。常用的中英文搜索在本地匹配应用、文件名和类型，无需模型或手输路径，不搜索正文。默认「写入前询问」可直接选择应用配置。需启用 AI 主机操作并允许模型请求。
2. 点选一个 PS5 文件，查看输入框上的附件。名称相同时请核对所属应用和目录。点 × 移除，点「文件」可继续添加。选择时不会发送正文。点「发送」后读取最新内容交给所选模型，附件对话不进入共享记忆。请避开含个人信息和凭据的文件。
3. 选一个可编辑文件，输入「把语言改为中文，保留其他设置」，发送并按策略确认。AI 编辑限 64 KiB。多选、工作区日志和较大文件仅供分析，最多 6 个，传给模型的文档合计不超过 1 MiB。截图与文件分开发送。
4. 写入后核对「已写入并回读」。点回复下的「查看历史与回滚」，或在「文件 → 最近修改」中选文件。选择备份时间、查看差异、点「恢复此版本」，按策略确认。备份保存在主机上，每个文件最多 5 版。重启后仍可查看当前权限和扫描范围内的备份。内容冲突会阻止覆盖。恢复不调用模型。

### 用对话操作主机

1. 从 PS5 媒体图标打开「设置 → AI 主机操作」，选择「写入前询问」（首次安装默认）、「允许直接修改」、「只读」或「禁止」，然后保存。前两种都能直接读取，前者只在写入、撤销或待机前询问一次，后者跳过确认。「只读」拒绝修改，「禁止」禁用主机工具。原来明确保存的策略会保留。需允许模型请求，写入时请取消勾选「仅允许读取主机文件」。全局权限保存在 `/data/ps5-ai-agent/policy.json`，仅主机本机能更改。
2. 在 PS5 或手机 `http://<PS5-IP>:3010/` 进入「对话与记忆」。聊天和主机操作都点「发送」。输入「检查系统版本」或「查看主机状态」可直接读取主机返回值。复杂任务先选好模型，模型可申请读取指标、综合诊断、查看文件或提出修改。页面负责调度，主机原生服务执行和校验权限。无需选择文件或逐个授权路径。
3. 先在工作区准备好下文的 preferences.ini。输入「把 preferences.ini 里的 language=en 改成 language=zh，其他行不变」。如出现确认卡，核对变化后点「允许一次」。检查「已写入并回读」、实际路径和修改前后内容。点「撤销上次 AI 修改」可恢复原文，也可稍后通过文件历史恢复。应用可能需要重启或重新加载配置。

支持自动查找已有文件，包括 `/data/ps5-ai-agent/workspace/` 内的文本和配置、`/data/homebrew/<应用>/` 下的配置（`.ini`、`.cfg`、`.conf`、`.toml`、`.json`、`.yaml`、`.yml`），以及下文说明的当前 `fan_control.ini`。每条修改指令最多处理一个 64 KiB 以内的 UTF-8 文件。目标不明确时，可以补充应用名或文件名。服务会在写入前重新核对权限和文件版本，备份后写入并回读。回读能确认磁盘内容，设置何时生效由目标应用决定。

**仅在可信内网使用。** 同网段任何设备都能使用已保存的 Key 并自行提交确认。页面提示没有身份验证功能。模型辅助操作最多发起五次模型请求，可能发送问题、主机读数、候选路径（最多 160 条）和目标文件原文。写入确认发生在模型读取文件之后。操作和图片对话不加入共享记忆或后续普通对话上下文。凭据过滤无法识别所有秘密，请把敏感文件移出支持范围。手动编辑器的权限独立管理。

**核对修改。** 在「写入前询问」下可滚动确认卡查看完整的替换内容，包括较长的配置值。点「取消」、按 Escape 或离开对话页可取消等待中的确认。未配置模型时也可以直接查版本、看主机状态。

**待机。** 直接发送「开启待机模式」。只输入「待机模式」这个话题不会触发待机。只有用户明确输入的命令可以请求待机。系统接受请求后连接可能在收到回复前断开，请查看主机指示灯。接口返回成功只能证明请求已提交。当前不支持任意系统设置、模拟手柄控制、Shell 或无人值守任务。

**当前画面。** 选择已识别的视觉模型，如 `glm-4.5v`。点「＋」或发送「截取当前画面」，在 45 秒内使用手柄 Create 截图快捷键。看到预览后点「发送截图」才会把截图和本次问题发给供应商。可取消预览，相册会保留原图。服务在 `/user/av_contents/photo` 下查找新生成的 JPEG 或 PNG，最大 4 MiB。搜索有数量和深度限制，超大相册可能漏掉新图。纯文本和未确认支持图片的模型会在读取和上传前被拒绝，支持列表见 `src/device.c`。暂不支持 HDR JPEG XR、受保护内容及实时视频。待实机确认的部分见[实现依据](docs/PS5-REFERENCES.md#简体中文)。

### PS5 快捷对话（实验功能）

**v0.5.7**　同时按下同一手柄的两个摇杆，按住 **L3 + R3 至少 350 毫秒**打开对话。松开再长按可关闭，持续按住只触发一次。快捷键固定，重新保存会移除旧配置中的键位选项。ELF 可独立运行，其他应用也可能响应相同的组合键。

1. 在 PS5 本机通过媒体图标打开「设置 → 快捷对话」，勾选「启用手柄快捷键」后保存。需允许 AI 主机操作，手柄监听默认关闭。只有本机回环页面能配置和领取快捷请求。`/data/ps5-ai-agent/quick-chat.json` 只存偏好以及可选的供应商、模型名称，不存 API Key。
2. 需要截图时，先在「模型管理」保存已支持的视觉模型，例如 `glm-4.5v`，再勾选「唤起时等待新截图」并保存快捷设置。保持目标画面，看到提示后按默认截屏键位在 **12 秒内长按 Create**。系统自动截图也可能进入相册，请核对预览，点击「发送截图」才会上传。原图保留在相册。未领取的请求 45 秒后失效。
3. 在助手页面内也能按 **Ctrl + Shift + 空格** 或点「打开快捷对话」。页面内调用截图时使用常规的 45 秒 Create 提示。按 **Esc**、点「关闭」或在浏览器支持标准手柄时按 ○ 关闭浮窗，清除预览。使用 PS5 系统操作返回游戏。
4. 浮窗位于助手页面内。游戏中若系统允许后台读取手柄，程序会请求打开 PS5 系统浏览器中的 `127.0.0.1:3010`。游戏也可能响应同一组按键。13.60 上的后台按键、浏览器唤起、返回焦点与截图时序都需实机验证。没有游戏画面叠加层或静默录屏。若游戏中无法触发，可以从媒体图标打开助手，或在手机对话页先点「＋」，再在 PS5 上按 Create 截图。

**手柄排查**　v0.5.5 只显示笼统的错误。使用 v0.5.7 时，在 PS5 本机保存后等待几秒，查看「设置 → 快捷对话」。设置已保存只说明配置写入成功。如果同时看到 `scePadGetHandle=0x80920008` 和 `scePadOpen=0x809B0081`，说明后台服务没有拿到手柄句柄。此时 DualSense 在系统界面仍可能正常。「仅限当前页面」要求前台浏览器能识别标准手柄。排查时只需提供状态行，或 `/data/ps5-ai-agent/startup.log` 中对应的 `Quick chat:` 行。[13.60 实测依据](docs/PS5-REFERENCES.md#controller-diagnostics)

监听会跟随前台用户，优先复用已有手柄句柄。换用户或重连手柄后请先松开全部组合键，再重新按住。截图时如果同一账号检查耗时过长，程序丢弃图片，仍可打开文字对话。检测到换号、退出登录或待机恢复时，旧请求失效。

用手机更换视觉模型后，在 PS5 本机选择相同供应商和模型，重新保存「设置 → 快捷对话」。已有 8 张待处理预览时，请先发送或取消一张再试。手动截图在 45 秒内持续检查，到期后立即释放相册。回到浏览器缓存的页面时，会重试尚未确认的撤销操作。

同一时间只允许一项请求等候 Create。停止轮询 8 秒后，其他请求可以接手。每张预览的凭证只能使用一次，绑定图片内容、供应商、模型、权限版本以及本机或局域网入口。连续 60 秒未成功校验后凭证失效。断网取消时若提示主机尚未确认，请保持页面打开以便重试。关闭页面时会尝试撤销，但无法保证送达。重试请求不带截图和密钥。局域网直连仍信任同一子网的所有设备。

安装下文测试依赖并释放 3010 端口后，运行 `make test-quick` 单测此功能。该测试单独链接手柄和浏览器模拟接口，使用临时相册与 HTTPS 模型服务，模拟接口不会编入 PS5 ELF。[版本回归测试](tests/verify_release_regressions.py) 包含两轮按真实时间运行的 45 秒截图检查。

### 在主机上验证首次写回和恢复

打开「文件管理」或「主机助手 → 浏览 PS5 文件」，直接点文件名。首次测试可以通过已有文件管理器在 `/data/ps5-ai-agent/workspace/` 放入一份无敏感信息的 `preferences.ini`，写入两行内容 `title=Start` 和 `language=en`，然后刷新目录。手动编辑不需要模型或外网。

1. 把 `title=Start` 改成 `title=Test`，先预览并拒绝，确认磁盘上仍是 `Start`。
2. 再次预览并允许一次写回，重新打开核对 `Test`。
3. 选择「预览恢复上一版」，核对目标和两个版本。允许一次恢复后应变回 `Start`。被替换的 `Test` 成为新的恢复点，服务重启后也能恢复。

**主机浏览器**　用方向键移动焦点。主机和手机都打开 PS5 文件清单。主机上可直接粘贴技能文本、查看诊断 JSON 和核验后的更新路径。手机或电脑还可下载诊断和更新文件。

**从待机恢复。** 进程留存时，如果收到恢复信号或检测到单次休眠间隔超过十秒，服务会重新建立监听，即使 IP 没变也会处理。检测到恢复时会撤销临时写权限。重连后检查 `/api/status`。进程已被结束时需要重新加载。

### 媒体页没有图标或访问出现 404

重新加载前先保留 `/data/ps5-ai-agent/startup.log`。目录可写时会保留上一份私有日志 `startup.previous.log`。新日志记录版本、HTTP 监听、局域网地址和媒体入口注册结果。无日志时核对加载器结果、校验和及数据目录权限。本机端口绑定失败每 5 秒重试。模型 TLS 按需初始化。局域网监听和本机页面独立重试。

- PS5 本机访问 `http://127.0.0.1:3010/api/status`。手机访问 `http://<PS5的IP>:3010/api/status`。预期 `service=ps5-ai-agent`、`platform=PS5`、`version` 与加载的 ELF 一致（当前源码构建为 `v0.5.7`）、`local=ready`。当次新注册成功为 `shortcut=registered`，只读到历史回执为 `shortcut=cached`。都需查看媒体页确认图标。默认应为 `lanMode=direct`、`lan=ready`，`lanUrl` 应与 PS5 地址一致。若显示 `lan=waiting`，检查 PS5 是否取得内网 IPv4、3010 是否被占用。程序每 5 秒重试。
- 首页应返回 HTTP 200。这个版本即使遇到未知路径也会附带 `X-PS5-AI-Agent` 响应头。仅凭 v0.4.1 的 404 无法判断当时响应的是哪个服务和路径。
- `local=retrying` 表示本机监听失败。在成功监听回环 3010 前不新登记图标。旧图标仍可能打开占用该地址的其他服务，输入密钥前请核对服务标识。`shortcut=failed` 时检查日志中的注册错误码。`launcher.registered` 只表示曾登记成功。如果可以打开本机页面，进入「诊断」确认重试登记本项目的 `AIAG03010` 图标。系统可能不提供单应用登记接口。如果本机页面也打不开，可以只删除本项目目录下的 `launcher.registered` 回执，再重新加载。
- 仅限可选的 WorkBuddy HTTPS 模式。`key_permissions` 时检查私钥文件及权限。`certificate_ip_mismatch` 时核对证书和 IP。`key_mismatch`、`client_ca_invalid` 时核对五个配对文件是否齐全并来自同一批。`certificate_time` 时检查主机时间与证书有效期。`bind` 时检查主机网卡地址和端口占用。

## 主机工具与权限

| 需求 | 操作和限制 |
| --- | --- |
| 检查启动与主机状态 | 打开「诊断」，查看各阶段耗时和错误码、本机和局域网监听、图标与目录权限。按需刷新。导出的 JSON 省略 IP、文件正文和密钥，原始启动日志可能包含局域网地址。 |
| 检查模型 | 在「模型管理」输入密钥或使用 PS5 已保存的密钥。先验证目录权限，再按需发送固定短问题验证生成权限和延迟。生成测试可能计费，不附带聊天、项目资料或文件。 |
| 对话与主机操作 | 在「对话与记忆」统一点「发送」。勾选「附带上下文」可为本条消息附加项目、偏好和最近的普通对话。 |
| 记忆 | 明确保存项目说明和偏好。勾选记录并保存后，才开始保存后续对话。最多 12 轮，总文件不超过 128 KiB。项目说明和单个问题各限 4096 字节，偏好限 2048 字节，单条保存的回答限 16384 字节，均按 UTF-8 计算。保存被拒时保留上次成功记录。 |
| 多文件分析 | 在「文件管理」点「多选分析」，最多选择 6 个文件。预览后确认发送编号、原文和问题，合计输入上限 1 MiB。结果只读。需要修改时退出多选，打开单个文件。 |
| 历史与审计 | 从目标文件的版本列表选择任一可用备份，核对差异后恢复。每个目标最多保存 5 版。操作记录最多 100 条，按现有权限和目标状态过滤，可筛选失败操作，记录中不含文件正文。 |
| 权限 | PS5 本机「设置」可关闭模型请求或将主机文件设为只读。保存只读策略后可以临时放行一次成功写入或 30 分钟，仍逐笔审批。临时授权由已连接设备共享，可随时撤销，重启后失效。设置页不再提供范围和目录选择，保存时保留原有限制。 |
| 技能中心 | 查看技能正文、启停、对照更新和恢复内置版本。展开「本地导入与更新」可新建或导入。按下方示例使用四行头部和非空正文，UTF-8 文件上限 16 KiB。可添加 8 个以 `user-` 开头的自定义技能。安装前在主机确认提示词，不执行脚本。 |
| 检查更新 | 在「更新中心」点「检查更新」。有更新的稳定版且 GitHub 提供 SHA-256 时，「立即更新」才可用。 |
| 立即更新 | PS5 本机会核验 ELF 并暂存到 `updates/`，保留最近两份。请通过加载器加载显示的文件路径使新版生效。手机端会下载核验后的文件到手机。 |

技能文件示例

```markdown
---
name: user-menu-review
description: 检查菜单译文
---
检查菜单用词是否一致，保留原有占位符。
```

项目目录包含 `policy.json`、`memory.json`、`skills/`、`history/`（含 `audit.json`）和 `updates/`。备份继续保存在 `backups/`。**保存的记忆为明文，任何可连接本服务的设备都能查看和修改。** 请勿填写密钥，常见密钥格式检查无法覆盖所有敏感内容。取消记录并保存会清除已保存的对话。「清除全部记忆」还会清空项目说明和偏好。其他标签页已加载的副本可能仍在内存中。

文件只读策略限制主机文件操作。模型配置和共享记忆分别管理。更改权限、启停或安装技能、图标重试和 ELF 暂存只允许通过本机回环地址确认。默认 HTTP 直连没有设备身份验证，同网段客户端可以自行提交审批。关闭模型请求无法收回其他设备已读取的数据，请只在可信网络使用。
## 项目结构

| 位置 | 用途 |
| --- | --- |
| [src/](src/) · [Makefile](Makefile) | 原生 C 服务、PS5 平台代码和构建入口 |
| [web/](web/) · [skills/](skills/) · [launcher/](launcher/) | 内嵌网页、内置技能和媒体入口资源 |
| [scripts/](scripts/) · [tools/](tools/) | 构建、校验脚本和启动诊断工具 |
| [tests/](tests/) | 接口、浏览器、手柄及可靠性测试 |
| [main.go](main.go) · [internal/desktop/](internal/desktop/) | 可选的 Linux 服务入口、Go 实现和单元测试 |
| [docs/](docs/) · [docs/reports/](docs/reports/) | [启动排查](docs/STARTUP-CHECK.md#简体中文)、[WorkBuddy](docs/WORKBUDDY.md#简体中文)、[PS5 实现依据](docs/PS5-REFERENCES.md#简体中文)和历史报告 |
| `dist/` | 构建生成的程序、校验文件和本地 Linux 测试报告 |

以下命令均在仓库根目录运行。`make clean` 清理构建产物和中间文件，保留 `.deps/` 中的依赖缓存。`make test-docs` 可检查本地文档链接。

## 构建 PS5 ELF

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

产物为 `dist/ps5-ai-agent.elf`。GitHub 发布附件使用 SDK v0.50 和 Clang 18。v0.5.7 云端验证使用 LLVM 19。不同工具链的哈希可能不同。可选的 Zig 构建方法见[英文指南](README.md#build-the-ps5-elf)。

以 `-rc.N` 结尾的标签发布为预发行版。下载后使用同一版本附件中的校验文件。发行版由 `.github/workflows/release.yml` 生成：推送 `v*` tag 后，在 Ubuntu 24.04 上安装 clang/lld 18，下载 SDK v0.50 并校验 SHA-256，执行构建、文档、启动、局域网、手柄与截图检查，再把 `ps5-ai-agent.elf` 及其 `.sha256` 上传到 GitHub Release。

### 产物校验

`make verify`（已包含在 `make` 中）检查：ELF 魔数、64 位小端、OS ABI（clang 18 写入 SYSV `0`，clang 20+ 写入 FreeBSD `9`，与 SDK 官方样例一致）、`ET_DYN` 类型、x86-64 架构、存在 `PT_DYNAMIC` 且无 `PT_INTERP`、内嵌网页/技能/CA 证书包/供应商地址/启动器文件、不含桌面专用代理代码，以及 `DT_NEEDED` 为 `libkernel_web`、`libSceLibcInternal`、`libSceNet`。媒体安装模块改为按需加载。所有导入符号在链接时由 SDK 存根解析。`llvm-objdump` 会提示动态段未以 `DT_NULL` 结尾，SDK 自带的 `hello_world` 样例同样如此。链接使用基于内容的 build ID，相同工具链两次清理构建得到逐字节相同的 ELF。

## 桌面构建与测试

同一套 C 代码可编译为桌面版，无需主机即可测试：`make host` 生成 `dist/ps5-ai-agent-host`，`make test-host` 运行原生接口、启动、通知和媒体登记的测试。测试通过本地 CONNECT 代理把供应商流量导向 HTTPS 测试服务（证书经 `SSL_CERT_FILE` 信任，仅桌面版支持），覆盖主机工具以及原有回归项目，包括静态资源、来源/Host/内容类型拦截、输入上限、请求头注入、九家供应商的模型列表/编辑/请求结构、技能注入、分块响应、供应商错误、文件权限、重启后保留配置、拒绝不受信任证书。构建桌面 C 服务后，运行 `python3 tests/verify_lan.py` 验证配对流程。独立的 `tests/verify_elf.py` 用 Playwright 验证本地构建的 Go 可执行文件。

完整回归需要 Linux iproute2、Node 20+、OpenSSL 3、Python Playwright 和 Chromium。保持本机与非回环 IPv4 的 3010 端口空闲，执行 `make test-integration`。它依次运行原生 C 桌面服务、启动和媒体入口、读数、HTTP 直连、可选双向 TLS、WorkBuddy SDK、离线首次启动、手机页面和端到端授权流程。桌面 C 版也默认开启内网直连，请在可信的私有 IPv4 网络测试。外部供应商由测试服务模拟。Go 可执行文件另行测试。

```sh
python3 -m venv /tmp/ps5-agent-tests
. /tmp/ps5-agent-tests/bin/activate
python3 -m pip install playwright==1.56.0
export CHROMIUM=/usr/bin/chromium
make test-integration
```

可选执行 `python3 tests/verify_references.py` 联网复核源码引用。执行 `make host` 后可用 `python3 tests/verify_release_online.py` 请求真实 GitHub 稳定版。该测试关闭局域网，在临时目录下载、核验、暂存并回读 ELF，全程不会执行下载的文件。对照上游风扇解析器的命令见[复现方法](docs/PS5-REFERENCES.md#reproduce-the-comparison)。

串行执行测试，保持 3010 空闲。`make test-sanitize` 用 ASan 和 UBSan 复测桌面 C 服务，不做退出时泄漏检查。`make test-reliability` 会验证唤醒恢复、随机源、模拟 24 小时授权计时、磁盘和模型故障、重启、并发写入和断网恢复。`make test-reliability SOAK_SECONDS=86400` 额外执行真实 24 小时桌面持续运行。加速时钟仅用于测试权限模块，不能代表真实 24 小时运行、温度或断电表现。强制终止写入可能留下隐藏的 `.agent-*` 暂存文件。为避免误删，程序会忽略这些文件。

可选的 WebKitGTK 测试在 Debian 上需要 `python3-gi`、`gir1.2-webkit2-4.1`、`libxtst6`、`xauth` 和 `xvfb`。

```sh
xvfb-run -a -s '-screen 0 1920x1080x24' /usr/bin/python3 tests/verify_webkit.py
```

## 编辑文件

v0.5.7 的 PS5 页面和局域网页面共用同一套主机文件编辑器。手机不需要选择或下载本地副本。

1. 进入「文件管理」，按名称、路径或范围筛选文件，点击文件名。相同文件名请核对下方目录。
2. 在「修改草稿」中直接改文字。若想让模型修改，展开「用 AI 分析或修改」，输入要求或选择技能，再点「允许发送并生成草稿」。这一步会把原文和要求发给选定的模型，可能产生费用。
3. 点「预览修改」，核对路径、变化行和前后文本。选择「拒绝」可以继续编辑。选择「允许一次并写回」后，服务检查版本、备份、写入并回读。如果其他设备改过文件，点「读取最新原文并对比草稿」。页面会保留草稿，重新对比后再由你决定是否写回。服务不会自动重试写入。
4. 点「返回文件列表」回到之前的搜索位置。若有未保存的改动，可选「继续编辑」或「放弃修改」。恢复时可在编辑器里预览上一版，或从列表进入「历史版本」。

## 原生服务的主机工具

[v0.5.0 模拟测试与实机验收清单](docs/reports/simulation-v0.5.0.md)

进入「主机助手」会自动显示型号、固件版本、应用报告的系统版本、开机时长、CPU 和 SoC 0 号传感器温度、风扇占空比、工作区所在卷的可用字节，以及按大小排序的文件。读取失败的指标显示为「不可用」。点击「用此快照咨询 AI」可以先核对将要发送的内容；批准发送后，页面显示模型的解读。

| 操作 | 使用方法 |
|---|---|
| 授权工作区文件 | 将文件或文件夹放在 `/data/ps5-ai-agent/workspace/` 中并刷新。第一次读取目录时会创建工作区。单次最多扫描 1,024 个目录项和 12 层子目录，达到限制时标记清单不完整。 |
| 关闭 AI 主机操作时可选的手动编辑权限 | 用 File Manager 创建 `/data/ps5-ai-agent/console-files.txt`。每行填写一个相对于 `/data/homebrew/` 的路径，例如 `my-app/config/settings.ini`。刷新后选中显示的完整路径即可编辑，删除该行即可收回授权。授权清单最大 64 KiB，读取前 64 行，权限可设为 0644，组和其他用户不能有写权限。Agent 自身目录不在授权范围内。 |
| 修改主机文件 | 点文件名直接编辑。手动写入始终需要确认，对话的直接修改授权不会跳过编辑器确认。 |
| 修改风扇应用设置 | 页面查找已有的 `fan_control.ini`，按 `/mnt/usb0` 至 `/mnt/usb7`、最后 `/data/fan_control.ini` 的顺序选取。选项显示完整路径。例如可将 `show_status` 改为 `1`。页面只确认文件写入。请在 **ps5-fan-control** 中另行检查是否重载。在已识别的 USB 卷上仅当设备、所有者和权限完全一致时才会跳过重复的权限设置。 |

**备份与日志分析。** 最近一版保存在 `backups/`，另可在 `history/` 保存 4 个较早版本。目录权限 `0700`，文件权限 `0600`，内容含明文、目标与内容摘要。能读原文件的配对用户也能查看其备份。撤销授权会阻止从 API 访问，磁盘备份仍保留。备份校验或暂存失败会阻止写入。备份和目标分别替换，跨卷操作不保证断电时两者同时提交。恢复前重新核对授权、实际路径、当前版本及备份版本。收到 409 请重新打开并审核。

选择「只读分析文件或日志」后，可询问原文中的问题。发送前先确认没有隐私或密钥。已授权的 `.log` 只能分析，服务端拒绝写回与恢复。风扇应用设置提供单独的状态显示预览按钮，只提议修改 `show_status`。回读成功说明文件已更新，应用是否重载还需实机核对。

状态页显示数据卷占用和首个可用的非回环 IPv4 地址。发送主机快照时会移除本机 IP 字段。有本机地址不能证明外网可用。可选硬件读数缺失时显示「不可用」。

工作区支持扩展名为 `.ini .cfg .conf .toml .json .yaml .yml .txt .md` 的 UTF-8 普通文件，单文件上限 1 MiB。目录扫描跳过隐藏项和符号链接，并排除具有多个硬链接的文件。供应商密钥和配对证书存放在工作区之外。风扇配置支持 `enable`、`show_status`、`use_fahrenheit`（0 或 1）、`interval`（1–3600 秒）、`target_temperature`（30–90 °C 或 86–194 °F）及 `xmb_target_temperature`（范围相同，0 表示禁用）。服务会拒绝未知参数、重复参数或越界值。写回时校验原文版本，写入同目录临时文件后原子替换。

原生 C 服务提供上述接口。桌面 C 版可以验证文件读写，PS5 专用读数需在主机上验证。Go 桌面版支持浏览器导入编辑。复测时保持 3010 端口空闲，执行 `make test-integration`。网页测试需要 Python Playwright 和 Chromium，可用 `CHROMIUM` 指定浏览器路径。测试使用临时文件、本地 HTTPS 模型服务和模拟 USB 目录。13.60 真机传感器读数、USB 文件系统写入以及风扇应用实际重载效果仍待实测。

接口依据见 [ps5-exporter 传感器实现](https://github.com/Marice/ps5-exporter/tree/0b0c5b0a43c3d7f20501a824c18b9b8a5fdf5368/src) 和 [ps5-fan-control 配置实现](https://github.com/owendswang/ps5-fan-control/tree/9879f4971897933f2097ea66ca083ff5db6377d6)。

## 供应商

已接入 OpenAI / Codex、Claude、Grok、DeepSeek、豆包 / Ark、OpenRouter、通义千问（DashScope）、Kimi、智谱 GLM。地址固定在 `src/api.c`，Mbed TLS 按内嵌 Mozilla 证书包校验。九种适配器均使用本地 HTTPS 测试服务验证。真实账号的模型权限、额度和可用性还需实测。

使用供应商的 API Key 和该 Key 可用的模型 ID。已经保存 Key 后可以留空密钥栏，只修改并保存模型。原生版在 OpenAI 模型 ID 包含 `codex` 时使用 `/v1/responses` 并设置 `store: false`，其余 OpenAI 模型使用 Chat Completions。无法直接复用 ChatGPT 或 Codex 登录态。豆包模型使用火山方舟 API。

**WorkBuddy 云应用。** ELF 内嵌基于腾讯 SDK 0.1.4 的浏览器版本，已移除微信小程序模块和公开 AppID。按[中文配置步骤](docs/WORKBUDDY.md#简体中文)提供 `workbuddy.json` 的四个公开字段，使用已配对的 HTTPS 浏览器登录。需要有模型权限的云应用，并且腾讯允许登记该内网 IP 和 3010 端口的确切来源和回调地址。会话由当前浏览器的 SDK 管理，和 PS5 上的供应商 Key 分开。本机 HTTP 快捷方式不支持此登录。个人会员积分能否沿用尚未验证。


「设置」支持中文、英文、跟随系统，以及浅色、深色、跟随系统，偏好按浏览器保存。「更新中心」查询 GitHub 最新公开稳定版本，需要手动替换 ELF。「模型管理」自动获取模型列表，支持下拉选择。

主机助手可以解释快照、只读联合分析多个文件、为单个文件生成修改草稿。手动编辑保留独立审批。启用直接修改后，对话可以自动写回。没有通用 Shell 或任意改变电源、显示、账号和网络等 PS5 系统设置的接口。

## 存储与安全

- 配置为明文 JSON，靠权限保护：目录 `0700`、文件 `0600`，先写临时文件再原子重命名；权限过宽的文件拒绝读取。
- Key 不得含换行，最长 8192 字节；请求上限 8 MiB，文档 1 MiB，供应商响应 8 MiB。
- Mbed TLS 熵源为内核 `KERN_ARND` sysctl，PS5 上回退 `/dev/random`，两者都不可用时 TLS 初始化失败。

## 已知限制

- 13.60 真机验收仍待完成。已有用户反馈 v0.4.1 加载后未见快捷方式、访问返回 404。已验证交叉编译、ELF 结构和同一代码的桌面版；13.60 固件上的启动、通知、主屏快捷方式、`/data` 读写、熵源和 DNS 仍待实测。
- “媒体”快捷方式可在服务运行期间打开本地页面。原生服务的 HTTP 直连与可选 HTTPS 已在桌面 C 构建验证，PS5 和真实手机仍待实测。

## Linux / Go 版本

Linux x86-64 桌面版需要 Go 1.22 或更新版本，与原生版共用网页和技能。单独构建 PS5 ELF 无需安装 Go。运行 Linux 测试前请准备好 Playwright、Chromium 和 OpenSSL，并确保 3010 端口空闲。

```sh
make linux
make test-linux
PS5_AI_AGENT_DATA_DIR="$HOME/.local/share/ps5-ai-agent" ./dist/ps5-ai-agent-linux-amd64.elf
```

`make test-linux` 会构建程序、运行 Go 单元测试和浏览器测试，并生成 `dist/linux-test-results.md`。旧版记录见 [Linux 历史测试报告](docs/reports/linux-elf.md)。桌面版支持九家 API 供应商，可选 HTTPS 入口由原生 C 服务提供。

## 许可证

项目代码为 MIT。内嵌的 WorkBuddy SDK 在 `web/workbuddy-sdk.js` 中保留腾讯与第三方 MIT 许可说明。PS5 ELF 静态链接 Mbed TLS（Apache-2.0）、libmicrohttpd（LGPL-2.1+，本仓库提供完整源码与构建脚本以便重新链接）、cJSON（MIT）和 Mozilla CA 证书包（MPL-2.0），并使用 ps5-payload-sdk（GPLv3+）构建。
