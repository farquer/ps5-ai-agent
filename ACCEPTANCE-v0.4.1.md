# PS5 AI Agent v0.4.1 本地验收

测试版本为标签 `v0.4.1`（`c18949e`）。本次复测于 2026-12-11 完成。

正式发布的 PS5 ELF 为 952,120 字节，SHA-256 为 `b716ac2275df20c108e877215afcff9d69124d4395fb2bc1fba491aebf16bdd7`。对该文件进行了静态校验。执行功能测试使用同标签 C 后端桌面构建、Linux Go ELF、Chromium、临时配置目录和本地 HTTPS 供应商模拟服务。测试环境没有 PS5 真机、手机真机或真实供应商 API 账号。

## 按产品需求验收

| 测试内容 | 测试步骤 | 测试结果 |
|---|---|---|
| 正式附件完整性 | 比对 Release 校验文件；解析架构、依赖、入口格式；检索版本和资源 | 通过静态检查。网页三件套、两个技能、启动器元数据及图标与标签内容逐字节一致。 |
| 独立运行、固件范围与主屏幕图标 | 核对实际 ELF 内嵌的启动信息和 512×512 图标；检查启动器的本机 URL | 需要实机。无法由 Linux 桌面进程证明 13.60 或其他 13.xx 固件可启动、安装图标、退出或重启。 |
| 本机与手机共用 3010 | 在同一进程打开回环 HTTP 和网卡 HTTPS；分别读状态；已配对客户端保存配置 | 桌面网络接口通过；同一台 Linux 的两个地址，未使用手机真机。 |
| 手机配对、身份及请求隔离 | 分别用无证书、其他 CA 签发证书、有效配对证书请求；修改 Host、Origin，再尝试跨入口请求 | 通过；前两种身份无法访问，有效身份可用；错误来源返回 403。 |
| 服务端 Key、目录与重启 | 保存九个测试配置、检查权限，终止并重启服务，使用已存 Key 查询目录；再替换和删除 | 临时数据根目录通过。默认 /data/homebrew/ps5-ai-agent 路径在发布文件内；实际 PS5 落盘、断电恢复待测。 |
| 主流及国产模型 | 各供应商分别执行保存、模型枚举和修改文本；观察 HTTPS 目标及请求内容 | 九家适配协议通过；真实账号权限、可用模型、计费和生成质量未测。 |
| 产品级登录 | 在模型页点选产品并检查可用动作与登录入口 | Cursor、WorkBuddy 无调用适配器。OpenAI API 与豆包方舟已适配；Codex 订阅、豆包工作台账号登录未实现。 |
| 文件处理与原地写回 | 导入 UTF-8；提出修改；拒绝后重新审批；下载副本并核对内容；检查可用文件工具 | 导入、浏览器下载副本通过。缺少枚举 PS5 目录、搜索真实存储和写回原路径的接口。 |
| 权限范围与无 Shell | 操作拒绝、允许一次、修改草稿后旧审批失效、清除授权文件；核对权限页及 API 路由 | 逐次审批与清除通过；无 Shell 接口。缺少按目录、供应商保存会话或长期授权的规则。 |
| 通用 AI 对话、主机操作 | 检查发布文件内嵌的首页、设置页和服务路由 | 缺少自由对话、主机状态读取及系统设置修改；/api/status 只报告助手后端与版本。 |
| 中英文、主题与手机布局 | 用新浏览器环境跟随系统，并手选两种语言、深色/浅色、重新加载；测 390×844 设置页宽度 | 通过桌面 Chromium 模拟；电视端手柄焦点和手机系统证书导入仍待实机。 |
| 项目更新 | 依次模拟 200、404、500，再在 Chromium 真实点击检查更新；用独立 HTTPS 客户端查询同一 GitHub API | 模拟状态通过；真实 Chromium 返回 net::ERR_CERT_AUTHORITY_INVALID，页面查询失败；独立客户端获得 v0.4.1。无自动检查、下载安装、签名验证或回滚流程。 |
| 模型更新 | 刷新供应商目录，选择返回模型，并检查持久化及缺少适配器的产品 | 模拟服务下手动刷新和选择通过。后台自动同步及模型停用提醒未实现。 |
| PS5 专用技能 | 分别选择两个技能，核对模型请求的系统指令，并检查文件审批 | 本地化和存储清单技能均可传入模型。清单来自用户提供的文本；未验证真实模型翻译或真实磁盘盘点。 |
| 设计稿与图标 | 核对标签内的 HTML 导航、首页与 README 图片引用，并比较发布文件的启动器 PNG | 四个导航入口、图标资源存在；首页为文件编辑器，与已确认的对话首页有差距。实际主屏图标显示待真机。 |

## 正式 ELF 逐项静态检查

| 测试内容 | 测试步骤 | 测试结果 |
|---|---|---|
| ELF magic | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| 64-bit little endian | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| OS ABI SYSV (0) or FreeBSD (9) | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| type ET_DYN (PIE payload) | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| machine x86-64 | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| has PT_DYNAMIC | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| no PT_INTERP | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| embeds PS5 AI Agent | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| embeds api.anthropic.com | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| embeds open.bigmodel.cn | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| embeds BEGIN CERTIFICATE | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| embeds name: ps5-app-localization | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| embeds <!doctype html> | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| embeds /data/homebrew/ps5-ai-agent | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| embeds "titleId": "AIAG03010" | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| embeds /user/app/AIAG03010 | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| embeds launcher icon | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| no host-only proxy support | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| links libkernel_web | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| links libSceLibcInternal | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| links libSceNet | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| links libSceAppInstUtil | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| size 952120 bytes | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |
| sha256 b716ac2275df20c108e877215afcff9d69124d4395fb2bc1fba491aebf16bdd7 | 对从 Release 下载的文件运行 scripts/verify-elf.sh 并核对输出 | 通过 |

## C 桌面构建的 API 检查

以下 79 项为本次重新运行 tests/verify_native.py 的检查项，接口成功场景使用测试 Key 和隔离的 HTTPS 服务。

| 测试内容 | 测试步骤 | 测试结果 |
|---|---|---|
| static / | 请求对应资源，核对 HTTP 状态及内容类型或跳转地址 | 通过 |
| static /app.js | 请求对应资源，核对 HTTP 状态及内容类型或跳转地址 | 通过 |
| static /style.css | 请求对应资源，核对 HTTP 状态及内容类型或跳转地址 | 通过 |
| index.html redirect | 请求对应资源，核对 HTTP 状态及内容类型或跳转地址 | 通过 |
| missing asset | 请求对应资源，核对 HTTP 状态及内容类型或跳转地址 | 通过 |
| embedded skill not served | 请求对应资源，核对 HTTP 状态及内容类型或跳转地址 | 通过 |
| CA bundle not served | 请求对应资源，核对 HTTP 状态及内容类型或跳转地址 | 通过 |
| launcher metadata not served | 请求对应资源，核对 HTTP 状态及内容类型或跳转地址 | 通过 |
| wrong method | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| foreign origin | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| foreign host | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| non-JSON content type | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| malformed JSON | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| non-string field | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| oversized body | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| unknown provider | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| missing key | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| blank key | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| header injection key | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| missing instruction | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| unknown skill | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| content over 1 MiB | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| unknown profile action | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| key too long | 构造用例所示的输入，调用 API，断言返回预期错误状态 | 通过 |
| OpenAI / Codex save profile | 调用 /api/profile/save；检查状态和模型字段 | 通过 |
| OpenAI / Codex models with saved key | 使用已存 Key 请求模型列表，核对目标主机、GET 路径及模型 ID | 通过 |
| OpenAI / Codex edit | 发送编辑请求，核对目标主机、POST 路径与返回草稿 | 通过 |
| OpenAI / Codex request shape | 拆解已捕获的供应商请求，核对系统指令、用户指令和原文 | 通过 |
| Claude save profile | 调用 /api/profile/save；检查状态和模型字段 | 通过 |
| Claude models with saved key | 使用已存 Key 请求模型列表，核对目标主机、GET 路径及模型 ID | 通过 |
| Claude edit | 发送编辑请求，核对目标主机、POST 路径与返回草稿 | 通过 |
| Claude request shape | 拆解已捕获的供应商请求，核对系统指令、用户指令和原文 | 通过 |
| Grok save profile | 调用 /api/profile/save；检查状态和模型字段 | 通过 |
| Grok models with saved key | 使用已存 Key 请求模型列表，核对目标主机、GET 路径及模型 ID | 通过 |
| Grok edit | 发送编辑请求，核对目标主机、POST 路径与返回草稿 | 通过 |
| Grok request shape | 拆解已捕获的供应商请求，核对系统指令、用户指令和原文 | 通过 |
| DeepSeek save profile | 调用 /api/profile/save；检查状态和模型字段 | 通过 |
| DeepSeek models with saved key | 使用已存 Key 请求模型列表，核对目标主机、GET 路径及模型 ID | 通过 |
| DeepSeek edit | 发送编辑请求，核对目标主机、POST 路径与返回草稿 | 通过 |
| DeepSeek request shape | 拆解已捕获的供应商请求，核对系统指令、用户指令和原文 | 通过 |
| 豆包 / Ark save profile | 调用 /api/profile/save；检查状态和模型字段 | 通过 |
| 豆包 / Ark models with saved key | 使用已存 Key 请求模型列表，核对目标主机、GET 路径及模型 ID | 通过 |
| 豆包 / Ark edit | 发送编辑请求，核对目标主机、POST 路径与返回草稿 | 通过 |
| 豆包 / Ark request shape | 拆解已捕获的供应商请求，核对系统指令、用户指令和原文 | 通过 |
| OpenRouter save profile | 调用 /api/profile/save；检查状态和模型字段 | 通过 |
| OpenRouter models with saved key | 使用已存 Key 请求模型列表，核对目标主机、GET 路径及模型 ID | 通过 |
| OpenRouter edit | 发送编辑请求，核对目标主机、POST 路径与返回草稿 | 通过 |
| OpenRouter request shape | 拆解已捕获的供应商请求，核对系统指令、用户指令和原文 | 通过 |
| Qwen / DashScope save profile | 调用 /api/profile/save；检查状态和模型字段 | 通过 |
| Qwen / DashScope models with saved key | 使用已存 Key 请求模型列表，核对目标主机、GET 路径及模型 ID | 通过 |
| Qwen / DashScope edit | 发送编辑请求，核对目标主机、POST 路径与返回草稿 | 通过 |
| Qwen / DashScope request shape | 拆解已捕获的供应商请求，核对系统指令、用户指令和原文 | 通过 |
| Kimi save profile | 调用 /api/profile/save；检查状态和模型字段 | 通过 |
| Kimi models with saved key | 使用已存 Key 请求模型列表，核对目标主机、GET 路径及模型 ID | 通过 |
| Kimi edit | 发送编辑请求，核对目标主机、POST 路径与返回草稿 | 通过 |
| Kimi request shape | 拆解已捕获的供应商请求，核对系统指令、用户指令和原文 | 通过 |
| Zhipu GLM save profile | 调用 /api/profile/save；检查状态和模型字段 | 通过 |
| Zhipu GLM models with saved key | 使用已存 Key 请求模型列表，核对目标主机、GET 路径及模型 ID | 通过 |
| Zhipu GLM edit | 发送编辑请求，核对目标主机、POST 路径与返回草稿 | 通过 |
| Zhipu GLM request shape | 拆解已捕获的供应商请求，核对系统指令、用户指令和原文 | 通过 |
| skill ps5-app-localization | 选定技能并提交文件，核对发给模拟供应商的系统提示 | 通过 |
| skill ps5-storage-inventory | 选定技能并提交文件，核对发给模拟供应商的系统提示 | 通过 |
| chunked provider response | 设置对应的证书或供应商响应，核对后端返回状态及正文 | 通过 |
| provider 429 | 设置对应的证书或供应商响应，核对后端返回状态及正文 | 通过 |
| provider 401 | 设置对应的证书或供应商响应，核对后端返回状态及正文 | 通过 |
| truncated output | 设置对应的证书或供应商响应，核对后端返回状态及正文 | 通过 |
| directory mode | 保存配置后检查磁盘上的权限位 | 通过 |
| profile file modes | 保存配置后检查磁盘上的权限位 | 通过 |
| status hides key | 按用例改变配置状态或重启进程，再查询配置或调用模型目录 | 通过 |
| reject group-readable profile | 按用例改变配置状态或重启进程，再查询配置或调用模型目录 | 通过 |
| corrupt profile | 按用例改变配置状态或重启进程，再查询配置或调用模型目录 | 通过 |
| resave repairs profile | 按用例改变配置状态或重启进程，再查询配置或调用模型目录 | 通过 |
| replaced key is used | 按用例改变配置状态或重启进程，再查询配置或调用模型目录 | 通过 |
| remove profile | 按用例改变配置状态或重启进程，再查询配置或调用模型目录 | 通过 |
| remove again | 按用例改变配置状态或重启进程，再查询配置或调用模型目录 | 通过 |
| models after remove | 按用例改变配置状态或重启进程，再查询配置或调用模型目录 | 通过 |
| profile survives restart | 按用例改变配置状态或重启进程，再查询配置或调用模型目录 | 通过 |
| models after remove | 按用例改变配置状态或重启进程，再查询配置或调用模型目录 | 通过 |
| untrusted certificate rejected | 设置对应的证书或供应商响应，核对后端返回状态及正文 | 通过 |

## 同源码 C 服务的端到端检查

这组测试使用 tests/verify_elf.py 的流程，目标切换为 dist/ps5-ai-agent-host，状态断言识别 Desktop C。仓库内 Linux Go 二进制也单独运行原套件，通过 78/78；逐项记录见 [Linux ELF 测试报告](TEST-RESULTS.md)。

| 测试内容 | 测试步骤 | 测试结果 |
|---|---|---|
| 内嵌资源 index.html | 执行所列操作并断言结果，预期为 (200, True) | 通过；(200, True) |
| 内嵌资源 app.js | 执行所列操作并断言结果，预期为 (200, True) | 通过；(200, True) |
| 内嵌资源 style.css | 执行所列操作并断言结果，预期为 (200, True) | 通过；(200, True) |
| index.html 规范地址跳转 | 执行所列操作并断言结果，预期为 (301, './') | 通过；(301, './') |
| 不存在的静态资源 | 执行所列操作并断言结果，预期为 404 | 通过；404 |
| 错误请求方法 | 执行所列操作并断言结果，预期为 403 | 通过；403 |
| 来源不匹配 | 按用例设置请求字段并提交对应 API；核对响应 | 通过；403 |
| Host 不匹配 | 按用例设置请求字段并提交对应 API；核对响应 | 通过；403 |
| 非 JSON 请求 | 执行所列操作并断言结果，预期为 403 | 通过；403 |
| 未知供应商 | 按用例设置请求字段并提交对应 API；核对响应 | 通过；400 |
| 缺少密钥 | 按用例设置请求字段并提交对应 API；核对响应 | 通过；400 |
| 空白密钥 | 执行所列操作并断言结果，预期为 400 | 通过；400 |
| 密钥超长 | 按用例设置请求字段并提交对应 API；核对响应 | 通过；400 |
| 模型名超长 | 按用例设置请求字段并提交对应 API；核对响应 | 通过；400 |
| 缺少修改要求 | 按用例设置请求字段并提交对应 API；核对响应 | 通过；400 |
| 未知技能 | 按用例设置请求字段并提交对应 API；核对响应 | 通过；400 |
| 服务端文件超过 1 MiB | 按用例设置请求字段并提交对应 API；核对响应 | 通过；400 |
| Claude 保存且返回脱敏状态 | 填入该供应商测试 Key 和模型 ID，保存后检查返回字段 | 通过；(200, {'configured': True, 'model': 'fixture-model'}) |
| Claude 已存 Key 刷新目录 | 仅提供供应商名称和模型，调用模型枚举 | 通过；(200, ['fixture-model'], 'api.anthropic.com', 'GET') |
| Claude 经 HTTPS 获取草稿 | 发原文与修改要求到本地模拟供应商，核对草稿与请求目标 | 通过；(200, 'title=开始 {player}', 'api.anthropic.com', 'POST') |
| DeepSeek 保存且返回脱敏状态 | 填入该供应商测试 Key 和模型 ID，保存后检查返回字段 | 通过；(200, {'configured': True, 'model': 'fixture-model'}) |
| DeepSeek 已存 Key 刷新目录 | 仅提供供应商名称和模型，调用模型枚举 | 通过；(200, ['fixture-model'], 'api.deepseek.com', 'GET') |
| DeepSeek 经 HTTPS 获取草稿 | 发原文与修改要求到本地模拟供应商，核对草稿与请求目标 | 通过；(200, 'title=开始 {player}', 'api.deepseek.com', 'POST') |
| OpenAI / Codex 保存且返回脱敏状态 | 填入该供应商测试 Key 和模型 ID，保存后检查返回字段 | 通过；(200, {'configured': True, 'model': 'fixture-model'}) |
| OpenAI / Codex 已存 Key 刷新目录 | 仅提供供应商名称和模型，调用模型枚举 | 通过；(200, ['fixture-model'], 'api.openai.com', 'GET') |
| OpenAI / Codex 经 HTTPS 获取草稿 | 发原文与修改要求到本地模拟供应商，核对草稿与请求目标 | 通过；(200, 'title=开始 {player}', 'api.openai.com', 'POST') |
| Grok 保存且返回脱敏状态 | 填入该供应商测试 Key 和模型 ID，保存后检查返回字段 | 通过；(200, {'configured': True, 'model': 'fixture-model'}) |
| Grok 已存 Key 刷新目录 | 仅提供供应商名称和模型，调用模型枚举 | 通过；(200, ['fixture-model'], 'api.x.ai', 'GET') |
| Grok 经 HTTPS 获取草稿 | 发原文与修改要求到本地模拟供应商，核对草稿与请求目标 | 通过；(200, 'title=开始 {player}', 'api.x.ai', 'POST') |
| 豆包 / Ark 保存且返回脱敏状态 | 填入该供应商测试 Key 和模型 ID，保存后检查返回字段 | 通过；(200, {'configured': True, 'model': 'fixture-model'}) |
| 豆包 / Ark 已存 Key 刷新目录 | 仅提供供应商名称和模型，调用模型枚举 | 通过；(200, ['fixture-model'], 'ark.cn-beijing.volces.com', 'GET') |
| 豆包 / Ark 经 HTTPS 获取草稿 | 发原文与修改要求到本地模拟供应商，核对草稿与请求目标 | 通过；(200, 'title=开始 {player}', 'ark.cn-beijing.volces.com', 'POST') |
| OpenRouter 保存且返回脱敏状态 | 填入该供应商测试 Key 和模型 ID，保存后检查返回字段 | 通过；(200, {'configured': True, 'model': 'fixture-model'}) |
| OpenRouter 已存 Key 刷新目录 | 仅提供供应商名称和模型，调用模型枚举 | 通过；(200, ['fixture-model'], 'openrouter.ai', 'GET') |
| OpenRouter 经 HTTPS 获取草稿 | 发原文与修改要求到本地模拟供应商，核对草稿与请求目标 | 通过；(200, 'title=开始 {player}', 'openrouter.ai', 'POST') |
| Qwen / DashScope 保存且返回脱敏状态 | 填入该供应商测试 Key 和模型 ID，保存后检查返回字段 | 通过；(200, {'configured': True, 'model': 'fixture-model'}) |
| Qwen / DashScope 已存 Key 刷新目录 | 仅提供供应商名称和模型，调用模型枚举 | 通过；(200, ['fixture-model'], 'dashscope.aliyuncs.com', 'GET') |
| Qwen / DashScope 经 HTTPS 获取草稿 | 发原文与修改要求到本地模拟供应商，核对草稿与请求目标 | 通过；(200, 'title=开始 {player}', 'dashscope.aliyuncs.com', 'POST') |
| Kimi 保存且返回脱敏状态 | 填入该供应商测试 Key 和模型 ID，保存后检查返回字段 | 通过；(200, {'configured': True, 'model': 'fixture-model'}) |
| Kimi 已存 Key 刷新目录 | 仅提供供应商名称和模型，调用模型枚举 | 通过；(200, ['fixture-model'], 'api.moonshot.ai', 'GET') |
| Kimi 经 HTTPS 获取草稿 | 发原文与修改要求到本地模拟供应商，核对草稿与请求目标 | 通过；(200, 'title=开始 {player}', 'api.moonshot.ai', 'POST') |
| Zhipu GLM 保存且返回脱敏状态 | 填入该供应商测试 Key 和模型 ID，保存后检查返回字段 | 通过；(200, {'configured': True, 'model': 'fixture-model'}) |
| Zhipu GLM 已存 Key 刷新目录 | 仅提供供应商名称和模型，调用模型枚举 | 通过；(200, ['fixture-model'], 'open.bigmodel.cn', 'GET') |
| Zhipu GLM 经 HTTPS 获取草稿 | 发原文与修改要求到本地模拟供应商，核对草稿与请求目标 | 通过；(200, 'title=开始 {player}', 'open.bigmodel.cn', 'POST') |
| 供应商异常 Provider HTTP 429 | 执行所列操作并断言结果，预期为 (502, 'Provider HTTP 429') | 通过；(502, 'Provider HTTP 429') |
| 供应商异常 Incomplete model output | 执行所列操作并断言结果，预期为 (502, 'Incomplete model output') | 通过；(502, 'Incomplete model output') |
| 供应商异常 Provider HTTP 401 | 执行所列操作并断言结果，预期为 (502, 'Provider HTTP 401') | 通过；(502, 'Provider HTTP 401') |
| 技能注入 ps5-app-localization | 执行所列操作并断言结果，预期为 (200, True) | 通过；(200, True) |
| 技能注入 ps5-storage-inventory | 执行所列操作并断言结果，预期为 (200, True) | 通过；(200, True) |
| 目录权限 | 执行所列操作并断言结果，预期为 0o700 | 通过；0o700 |
| 供应商配置权限 | 执行所列操作并断言结果，预期为 ['0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600'] | 通过；['0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600'] |
| 重启后读取已保存密钥 | 执行所列操作并断言结果，预期为 200 | 通过；200 |
| 在线状态包含实际版本 | 执行所列操作并断言结果，预期为 True | 通过；True |
| 状态接口断开显示离线 | 执行所列操作并断言结果，预期为 Service offline | 通过；Service offline |
| 网页保存并清空输入框 | 执行所列操作并断言结果，预期为 Key saved on server | 通过；Key saved on server |
| 目录选择模型 | 执行所列操作并断言结果，预期为 fixture-model | 通过；fixture-model |
| 文件导入 非法 UTF-8 | 通过 Chromium 文件选择器导入相应字节或大小的样本 | 通过；True |
| 文件导入 包含 NUL | 通过 Chromium 文件选择器导入相应字节或大小的样本 | 通过；True |
| 文件导入 超过上限 | 通过 Chromium 文件选择器导入相应字节或大小的样本 | 通过；True |
| 正好 1 MiB | 通过 Chromium 文件选择器导入相应字节或大小的样本 | 通过；1048576 |
| 无修改时提示 | 执行所列操作并断言结果，预期为 No changes to review. | 通过；No changes to review. |
| 网页→ELF→供应商→审批卡 | 执行所列操作并断言结果，预期为 (1, 'title=Start {player}', 'title=开始 {player}') | 通过；(1, 'title=Start {player}', 'title=开始 {player}') |
| 拒绝草稿 | 执行所列操作并断言结果，预期为 True | 通过；True |
| 编辑使旧审批失效 | 执行所列操作并断言结果，预期为 True | 通过；True |
| 批准并核对副本 | 执行所列操作并断言结果，预期为 ('edited-strings.txt', '手动修改') | 通过；('edited-strings.txt', '手动修改') |
| 发行版模拟响应 200 | 浏览器拦截 GitHub API，返回用例中给定的状态后点击检查更新 | 通过；True |
| 发行版模拟响应 404 | 浏览器拦截 GitHub API，返回用例中给定的状态后点击检查更新 | 通过；True |
| 发行版模拟响应 500 | 浏览器拦截 GitHub API，返回用例中给定的状态后点击检查更新 | 通过；True |
| 清除文件 | 执行所列操作并断言结果，预期为 True | 通过；True |
| 刷新保留语言与主题 | 执行所列操作并断言结果，预期为 ('zh-CN', 'light') | 通过；('zh-CN', 'light') |
| 浏览器未捕获异常 | 执行所列操作并断言结果，预期为 [] | 通过；[] |
| 拒读权限过宽的配置 | 执行所列操作并断言结果，预期为 500 | 通过；500 |
| 损坏的配置报告错误 | 执行所列操作并断言结果，预期为 500 | 通过；500 |
| 重新保存可修复损坏配置 | 执行所列操作并断言结果，预期为 200 | 通过；200 |
| 替换密钥后旧值不再用于请求 | 执行所列操作并断言结果，预期为 502 | 通过；502 |
| 删除配置 | 执行所列操作并断言结果，预期为 200 | 通过；200 |
| 重复删除 | 执行所列操作并断言结果，预期为 200 | 通过；200 |
| 删除后调用模型目录 | 执行所列操作并断言结果，预期为 400 | 通过；400 |

## 额外浏览器交互检查

| 测试内容 | 测试步骤 | 测试结果 |
|---|---|---|
| 跟随语言和主题 | 新建 zh-CN / dark 浏览器并打开首页 | 通过；('zh-CN', 'dark') |
| 动态跟随系统外观 | 系统由 dark 改为 light | 通过；light |
| 手选主题 | 在设置选择 dark | 通过；dark |
| 手选主题 | 在设置选择 light | 通过；light |
| 手选语言 | 在设置选择 en | 通过；en |
| 手选语言 | 在设置选择 zh | 通过；zh-CN |
| 手机宽度页面 | 390×844 视口，检查设置页横向溢出（zh-CN） | 通过；内容宽度 390px |
| 跟随语言和主题 | 新建 en-US / light 浏览器并打开首页 | 通过；('en', 'light') |
| 动态跟随系统外观 | 系统由 light 改为 dark | 通过；dark |
| 手选主题 | 在设置选择 dark | 通过；dark |
| 手选主题 | 在设置选择 light | 通过；light |
| 手选语言 | 在设置选择 en | 通过；en |
| 手选语言 | 在设置选择 zh | 通过；zh-CN |
| 手机宽度页面 | 390×844 视口，检查设置页横向溢出（en-US） | 通过；内容宽度 390px |
| Cursor 服务接入 | 选中该产品，点击刷新模型目录 | 不满足；No adapter is available for this product. |
| WorkBuddy 服务接入 | 选中该产品，点击刷新模型目录 | 不满足；No adapter is available for this product. |
| 浏览器真实查询发行版 | 连接实际 GitHub Releases API，点击检查更新 | 不满足；Check failed. Try again later. |
