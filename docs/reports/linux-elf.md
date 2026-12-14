# Linux ELF 历史验证报告

这份记录对应当时的 Linux 构建。当前版本在仓库根目录运行 `make test-linux`，结果保存在 `dist/linux-test-results.md`。

SHA-256：`7f9fbf6513e13f7eab1188a5b521dda146781ea22920eaf2e85eb6338c9f5ff2`。当时直接启动仓库中的 Linux x86-64 ELF。配置写入隔离的临时目录。九家供应商由本地 HTTPS 测试服务响应，使用临时证书和测试密钥。GitHub 响应在浏览器中模拟。

| # | 场景 | 预期 | 实际 | 结果 |
|---:|---|---|---|---|
| 1 | 内嵌资源 index.html | (200, True) | (200, True) | 通过 |
| 2 | 内嵌资源 app.js | (200, True) | (200, True) | 通过 |
| 3 | 内嵌资源 style.css | (200, True) | (200, True) | 通过 |
| 4 | index.html 规范地址跳转 | (301, './') | (301, './') | 通过 |
| 5 | 不存在的静态资源 | 404 | 404 | 通过 |
| 6 | 错误请求方法 | 403 | 403 | 通过 |
| 7 | 来源不匹配 | 403 | 403 | 通过 |
| 8 | Host 不匹配 | 403 | 403 | 通过 |
| 9 | 非 JSON 请求 | 403 | 403 | 通过 |
| 10 | 未知供应商 | 400 | 400 | 通过 |
| 11 | 缺少密钥 | 400 | 400 | 通过 |
| 12 | 空白密钥 | 400 | 400 | 通过 |
| 13 | 密钥超长 | 400 | 400 | 通过 |
| 14 | 模型名超长 | 400 | 400 | 通过 |
| 15 | 缺少修改要求 | 400 | 400 | 通过 |
| 16 | 未知技能 | 400 | 400 | 通过 |
| 17 | 服务端文件超过 1 MiB | 400 | 400 | 通过 |
| 18 | Claude 保存且返回脱敏状态 | (200, {'configured': True, 'model': 'fixture-model'}) | (200, {'configured': True, 'model': 'fixture-model'}) | 通过 |
| 19 | Claude 已存 Key 刷新目录 | (200, ['fixture-model'], 'api.anthropic.com', 'GET') | (200, ['fixture-model'], 'api.anthropic.com', 'GET') | 通过 |
| 20 | Claude 经 HTTPS 获取草稿 | (200, 'title=开始 {player}', 'api.anthropic.com', 'POST') | (200, 'title=开始 {player}', 'api.anthropic.com', 'POST') | 通过 |
| 21 | DeepSeek 保存且返回脱敏状态 | (200, {'configured': True, 'model': 'fixture-model'}) | (200, {'configured': True, 'model': 'fixture-model'}) | 通过 |
| 22 | DeepSeek 已存 Key 刷新目录 | (200, ['fixture-model'], 'api.deepseek.com', 'GET') | (200, ['fixture-model'], 'api.deepseek.com', 'GET') | 通过 |
| 23 | DeepSeek 经 HTTPS 获取草稿 | (200, 'title=开始 {player}', 'api.deepseek.com', 'POST') | (200, 'title=开始 {player}', 'api.deepseek.com', 'POST') | 通过 |
| 24 | OpenAI / Codex 保存且返回脱敏状态 | (200, {'configured': True, 'model': 'fixture-model'}) | (200, {'configured': True, 'model': 'fixture-model'}) | 通过 |
| 25 | OpenAI / Codex 已存 Key 刷新目录 | (200, ['fixture-model'], 'api.openai.com', 'GET') | (200, ['fixture-model'], 'api.openai.com', 'GET') | 通过 |
| 26 | OpenAI / Codex 经 HTTPS 获取草稿 | (200, 'title=开始 {player}', 'api.openai.com', 'POST') | (200, 'title=开始 {player}', 'api.openai.com', 'POST') | 通过 |
| 27 | Grok 保存且返回脱敏状态 | (200, {'configured': True, 'model': 'fixture-model'}) | (200, {'configured': True, 'model': 'fixture-model'}) | 通过 |
| 28 | Grok 已存 Key 刷新目录 | (200, ['fixture-model'], 'api.x.ai', 'GET') | (200, ['fixture-model'], 'api.x.ai', 'GET') | 通过 |
| 29 | Grok 经 HTTPS 获取草稿 | (200, 'title=开始 {player}', 'api.x.ai', 'POST') | (200, 'title=开始 {player}', 'api.x.ai', 'POST') | 通过 |
| 30 | 豆包 / Ark 保存且返回脱敏状态 | (200, {'configured': True, 'model': 'fixture-model'}) | (200, {'configured': True, 'model': 'fixture-model'}) | 通过 |
| 31 | 豆包 / Ark 已存 Key 刷新目录 | (200, ['fixture-model'], 'ark.cn-beijing.volces.com', 'GET') | (200, ['fixture-model'], 'ark.cn-beijing.volces.com', 'GET') | 通过 |
| 32 | 豆包 / Ark 经 HTTPS 获取草稿 | (200, 'title=开始 {player}', 'ark.cn-beijing.volces.com', 'POST') | (200, 'title=开始 {player}', 'ark.cn-beijing.volces.com', 'POST') | 通过 |
| 33 | OpenRouter 保存且返回脱敏状态 | (200, {'configured': True, 'model': 'fixture-model'}) | (200, {'configured': True, 'model': 'fixture-model'}) | 通过 |
| 34 | OpenRouter 已存 Key 刷新目录 | (200, ['fixture-model'], 'openrouter.ai', 'GET') | (200, ['fixture-model'], 'openrouter.ai', 'GET') | 通过 |
| 35 | OpenRouter 经 HTTPS 获取草稿 | (200, 'title=开始 {player}', 'openrouter.ai', 'POST') | (200, 'title=开始 {player}', 'openrouter.ai', 'POST') | 通过 |
| 36 | Qwen / DashScope 保存且返回脱敏状态 | (200, {'configured': True, 'model': 'fixture-model'}) | (200, {'configured': True, 'model': 'fixture-model'}) | 通过 |
| 37 | Qwen / DashScope 已存 Key 刷新目录 | (200, ['fixture-model'], 'dashscope.aliyuncs.com', 'GET') | (200, ['fixture-model'], 'dashscope.aliyuncs.com', 'GET') | 通过 |
| 38 | Qwen / DashScope 经 HTTPS 获取草稿 | (200, 'title=开始 {player}', 'dashscope.aliyuncs.com', 'POST') | (200, 'title=开始 {player}', 'dashscope.aliyuncs.com', 'POST') | 通过 |
| 39 | Kimi 保存且返回脱敏状态 | (200, {'configured': True, 'model': 'fixture-model'}) | (200, {'configured': True, 'model': 'fixture-model'}) | 通过 |
| 40 | Kimi 已存 Key 刷新目录 | (200, ['fixture-model'], 'api.moonshot.ai', 'GET') | (200, ['fixture-model'], 'api.moonshot.ai', 'GET') | 通过 |
| 41 | Kimi 经 HTTPS 获取草稿 | (200, 'title=开始 {player}', 'api.moonshot.ai', 'POST') | (200, 'title=开始 {player}', 'api.moonshot.ai', 'POST') | 通过 |
| 42 | Zhipu GLM 保存且返回脱敏状态 | (200, {'configured': True, 'model': 'fixture-model'}) | (200, {'configured': True, 'model': 'fixture-model'}) | 通过 |
| 43 | Zhipu GLM 已存 Key 刷新目录 | (200, ['fixture-model'], 'open.bigmodel.cn', 'GET') | (200, ['fixture-model'], 'open.bigmodel.cn', 'GET') | 通过 |
| 44 | Zhipu GLM 经 HTTPS 获取草稿 | (200, 'title=开始 {player}', 'open.bigmodel.cn', 'POST') | (200, 'title=开始 {player}', 'open.bigmodel.cn', 'POST') | 通过 |
| 45 | 供应商异常 Provider HTTP 429 | (502, 'Provider HTTP 429') | (502, 'Provider HTTP 429') | 通过 |
| 46 | 供应商异常 Incomplete model output | (502, 'Incomplete model output') | (502, 'Incomplete model output') | 通过 |
| 47 | 供应商异常 Provider HTTP 401 | (502, 'Provider HTTP 401') | (502, 'Provider HTTP 401') | 通过 |
| 48 | 技能注入 ps5-app-localization | (200, True) | (200, True) | 通过 |
| 49 | 技能注入 ps5-storage-inventory | (200, True) | (200, True) | 通过 |
| 50 | 目录权限 | 0o700 | 0o700 | 通过 |
| 51 | 供应商配置权限 | ['0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600'] | ['0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600', '0o600'] | 通过 |
| 52 | 重启后读取已保存密钥 | 200 | 200 | 通过 |
| 53 | 在线状态包含实际版本 | True | True | 通过 |
| 54 | 状态接口断开显示离线 | Service offline | Service offline | 通过 |
| 55 | 网页保存并清空输入框 | Key saved on server | Key saved on server | 通过 |
| 56 | 目录选择模型 | fixture-model | fixture-model | 通过 |
| 57 | 文件导入 非法 UTF-8 | True | True | 通过 |
| 58 | 文件导入 包含 NUL | True | True | 通过 |
| 59 | 文件导入 超过上限 | True | True | 通过 |
| 60 | 正好 1 MiB | 1048576 | 1048576 | 通过 |
| 61 | 无修改时提示 | No changes to review. | No changes to review. | 通过 |
| 62 | 网页→ELF→供应商→审批卡 | (1, 'title=Start {player}', 'title=开始 {player}') | (1, 'title=Start {player}', 'title=开始 {player}') | 通过 |
| 63 | 拒绝草稿 | True | True | 通过 |
| 64 | 编辑使旧审批失效 | True | True | 通过 |
| 65 | 批准并核对副本 | ('edited-strings.txt', '手动修改') | ('edited-strings.txt', '手动修改') | 通过 |
| 66 | 发行版模拟响应 200 | True | True | 通过 |
| 67 | 发行版模拟响应 404 | True | True | 通过 |
| 68 | 发行版模拟响应 500 | True | True | 通过 |
| 69 | 清除文件 | True | True | 通过 |
| 70 | 刷新保留语言与主题 | ('zh-CN', 'light') | ('zh-CN', 'light') | 通过 |
| 71 | 浏览器未捕获异常 | [] | [] | 通过 |
| 72 | 拒读权限过宽的配置 | 500 | 500 | 通过 |
| 73 | 损坏的配置报告错误 | 500 | 500 | 通过 |
| 74 | 重新保存可修复损坏配置 | 200 | 200 | 通过 |
| 75 | 替换密钥后旧值不再用于请求 | 502 | 502 | 通过 |
| 76 | 删除配置 | 200 | 200 | 通过 |
| 77 | 重复删除 | 200 | 200 | 通过 |
| 78 | 删除后调用模型目录 | 400 | 400 | 通过 |

未执行：真实账号鉴权和计费、真实模型输出质量、远端发行版发布、PS5 真机启动和文件访问。

当前构建和测试步骤见[中文指南](../../README.zh-CN.md#linux--go-版本)。
