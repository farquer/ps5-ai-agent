# WorkBuddy Cloud sign-in

[简体中文](#简体中文) · [Main README](../README.md)

This optional adapter uses Tencent’s [WorkBuddy Cloud SDK 0.1.4](https://www.npmjs.com/package/@tencent-ai/workbuddy-cloud-sdk/v/0.1.4). A paired HTTPS browser signs into a WorkBuddy Cloud application using a personal WorkBuddy account. The browser calls the cloud application’s model service. The PS5 hosts the UI and approved file operations. No desktop helper is needed.

**Before configuring anything**, check that your WorkBuddy Cloud application allows the exact private HTTPS origin and root callback, including port 3010. Confirm that the application has model access and check its billing. The SDK documents an HTTPS registration requirement. Acceptance of a private IP address and use of personal membership credits have not been verified. If registration is refused, this deployment cannot use WorkBuddy sign-in. The console’s local HTTP shortcut remains usable with other providers.

## Setup

### Optional HTTPS for WorkBuddy

The default phone URL uses plain HTTP without any sign-in. Only follow these steps for the optional secure listener. The `lan/https` file selects HTTPS on the same port in place of direct LAN HTTP. Remove this marker and reload the ELF to return to direct access. With the marker present, incomplete credentials leave the LAN listener unavailable. The local shortcut remains available.

1. Reserve the console's IPv4 address if possible. On a trusted computer with Python 3 and OpenSSL 3, run `sh scripts/pair-lan.sh 192.168.1.50 ~/agent-pair` from the project root. Substitute the real PS5 address and a new output directory. Choose a nonempty export password. Record the server CA fingerprint. The computer can go offline after pairing.
2. Transfer **only the `lan/` folder** to `/data/ps5-ai-agent/lan/` on the PS5. It must directly contain `https`, `address`, `server.pem`, `server-key.pem` and `clients-ca.pem`. After copying, check permissions **on the PS5**. Use `0700` for the directory and `0600` for the private key, without recursive changes. [File Manager upload](https://github.com/owendswang/ps5-web-file-manager/blob/24e878dba9afb04885b2ffd825e14d803c4635b5/src/upload.c#L603) and [copy](https://github.com/owendswang/ps5-web-file-manager/blob/24e878dba9afb04885b2ffd825e14d803c4635b5/src/filemgr.c#L469) can set `0777`. The agent rejects an exposed key. Restart the payload and check for `lan=ready` in Settings or the status JSON.
3. Privately transfer `browser/server-ca.cer` (DER) and `browser/client.p12` to the phone. Verify the root's SHA-256 fingerprint before trusting it. The supplied `.pem` is the same root in PEM format. Install just one root. On iOS install the profiles in Settings, then enable full trust for the root under General → About → Certificate Trust Settings. On Android use the certificate installer for **CA certificate** and **VPN & app user certificate**, respectively. Import the P12 with the export password. Device menus and browser support vary.
4. From the same LAN, open **`https://192.168.1.50:3010/`** using the real IP, select the paired client identity, then check `/api/status`. The phone uses HTTPS and the PS5 shortcut uses HTTP on separate addresses, both on port 3010. Typing just the IP and port does not guarantee HTTPS.
5. A paired device can use configured models and approve writes. Protect the P12, password and private key. Create `lan/disabled` and restart to disable LAN access. To revoke a client, change IP or renew the one-year leaf certificates, generate a new set, replace all five console files and reinstall the new browser credentials. Remove obsolete trust entries.

### Connect the app

1. Use the paired HTTPS browser. From that browser, check the console's HTTPS root and confirm its identity at `/api/status`.
2. In your own trusted WorkBuddy Cloud application, enable personal WorkBuddy login and model access. Register the console's paired HTTPS origin and its root URL. For example, use origin `https://192.168.1.50:3010` and callback `https://192.168.1.50:3010/`. Replace the IP with the console’s actual address.
3. Copy the three public values from the application's `publicConfig`. Add the registered root as `redirectTo`. The following values are placeholders. Keep only these four fields. Never include a password, client secret, bearer token, cookie or private API key.

```json
{
  "endpoint": "https://demo.workbuddy.link",
  "publishableKey": "wbpk_DEMO_FIXTURE",
  "oauthRelayBaseUrl": "https://api.workbuddy.cn/v2/as/genie-baas/oauth",
  "redirectTo": "https://192.168.1.50:3010/"
}
```

4. Use File Manager to place the file at `/data/ps5-ai-agent/workbuddy.json`. Use a regular file with one link, at most 8192 bytes. Check its mode **after** upload. Use `0600` or `0644`. Group or other write permission is rejected. Reload the paired page. This setting requires no rebuild.
5. Open **Models → WorkBuddy → Sign in with WorkBuddy**. Finish or clear pending edits first. Complete authorization in the same tab within ten minutes. Keep browser storage and cookies for the provider’s own login page available. Never paste session credentials into the agent.
6. Refresh the model list and select a model. Test with a non-sensitive text file. Only send it after checking the provider and content. You can reject the resulting draft. Writing to the PS5 remains a separate approval.

## Trust and diagnostics

- The browser accepts application endpoints on subdomains of `workbuddy.link` or `workbuddy.cn` and a relay on a subdomain of `workbuddy.cn`. It requires HTTPS, an exact callback match, an active secure top-level browser and Web Crypto. A custom provider domain may be unsupported.
- The bundled SDK generates the PKCE challenge and manages the session in browser storage. Each browser must sign in separately. OAuth tokens are not saved as provider API keys on the PS5. Authorization returns to the console page with a short-lived code. The adapter removes OAuth query parameters and calls the SDK to verify the session before sending content.
- The public configuration endpoint is read-only and available through the paired listener. An absent file leaves WorkBuddy disabled. If the option stays disabled, check the exact address, permission bits, public fields, browser storage and SDK availability. For a failed callback, return to the same browser and start a new sign-in.
- Sign out in each browser before removing `workbuddy.json` or changing addresses. Reload after removal. Removing the file disables the adapter for new page loads. Existing remote sessions may still require sign-out or revocation with the provider.
- Only a completed text response is offered for review. The adapter discards partial output, tool calls, refusals, malformed chunks and text above 1 MiB. A read-only analysis has no write action.

## Offline checks

Run from the source root with Node 20+, Python 3, Playwright and Chromium. Set `CHROMIUM` if the executable is outside `/usr/bin/chromium`.

```sh
node tests/workbuddy.test.cjs
python3 tests/verify_workbuddy.py
```

The first suite checks the adapter with controlled sessions and also asks the actual SDK to generate a PKCE redirect. The second uses the bundled SDK in Chromium and intercepts all browser requests with simulated responses, including the model directory and event streams. Neither binds port 3010 or signs into a real account. Live registration, quotas, PS5 hardware and phone certificate selection still require separate verification.

The browser build includes Tencent’s MIT license and third-party notices. We remove the unused WeChat Mini Program adapter, its public application ID and its login routes. Browser OAuth with PKCE and the registered callback are unchanged. The [official npm archive](https://registry.npmjs.org/@tencent-ai/workbuddy-cloud-sdk/-/workbuddy-cloud-sdk-0.1.4.tgz) has SHA-256 `40a15b75a553992b02b1ed059ccbb7ad3501bb09c061f35328dd6baf3ff5688d`.

To reproduce the bundled file, download that archive and run the following commands from the repository root. The script validates the archive before extracting the browser code. The ELF checks verify the final bundle digest and reject any embedded Mini Program adapter or WeChat AppID.

```sh
python3 scripts/vendor-workbuddy.py workbuddy-cloud-sdk-0.1.4.tgz
git diff --exit-code -- web/workbuddy-sdk.js
node tests/workbuddy.test.cjs
```

## 简体中文

[返回中文 README](../README.zh-CN.md)

此适配器允许已配对的 HTTPS 浏览器用 WorkBuddy 个人账号登录你配置的 WorkBuddy Cloud 云应用。模型调用由浏览器直接发给云应用。网页和审批后的文件操作仍由 PS5 提供，无需电脑常驻。

**配置前先确认云应用允许登记带 3010 端口的局域网 HTTPS 地址，并有可用的模型额度。** 官方 SDK 需要登记 HTTPS 回调。私有 IP 能否获准登记、是否沿用个人会员积分尚未验证。云应用不接受该地址时，这个入口无法完成授权。PS5 本机 HTTP 快捷方式仍可使用其他供应商。

### 可选的 WorkBuddy HTTPS 配置

默认手机入口为 HTTP，直接打开即可。仅在需要切换为 HTTPS 时执行以下操作。`lan/https` 标记让同一端口改用 HTTPS，移除该文件并重新加载 ELF 即可恢复 HTTP 直连。标记存在但凭据不完整时局域网入口保持关闭，本机快捷方式仍可用。

1. 建议路由器固定 PS5 的 IPv4 地址。用装有 Python 3 和 OpenSSL 3 的可信电脑，在项目根目录执行 `sh scripts/pair-lan.sh 192.168.1.50 ~/agent-pair`。替换为主机实际 IPv4 和尚不存在的输出目录。两次输入相同的非空导出密码，记下输出的根证书 SHA-256 指纹。配对完成后电脑可关机。
2. **只把 `lan/` 文件夹复制到 PS5**。`/data/ps5-ai-agent/lan/` 下直接放 `https`、`address`、`server.pem`、`server-key.pem` 和 `clients-ca.pem`。[File Manager 上传](https://github.com/owendswang/ps5-web-file-manager/blob/24e878dba9afb04885b2ffd825e14d803c4635b5/src/upload.c#L603)或[复制](https://github.com/owendswang/ps5-web-file-manager/blob/24e878dba9afb04885b2ffd825e14d803c4635b5/src/filemgr.c#L469)后权限可能变成 `0777`。**在 PS5 上**单独将 `lan` 目录设为 `0700`、`server-key.pem` 设为 `0600`，不要递归套用。重启服务，检查局域网状态是否为 `ready`。
3. 私下传输 `browser/server-ca.cer`（DER 根证书）和 `browser/client.p12`（个人证书）到手机。核对根证书指纹后再信任。`server-ca.pem` 是同一根证书的另一种格式，二选一。iPhone 在「设置」中安装两个描述文件，再到「通用 → 关于本机 → 证书信任设置」对该根证书启用完全信任。Android 分别选择「CA 证书」和「VPN 和应用用户证书」安装。导入 P12 时输入导出密码。菜单和证书支持随手机及浏览器而异。
4. 手机和 PS5 在同一局域网中。输入完整的 **`https://192.168.1.50:3010/`**，替换为实际 IP，选择配对身份。再访问 `/api/status`。手机 HTTPS 与 PS5 本机 HTTP 都用 3010，监听不同地址。只输 IP 和端口可能会走明文 HTTP。
5. 持有配对身份的人可以调用已配置的模型并批准写回。请保管好 P12、密码和私钥。创建 `lan/disabled` 并重启服务可关闭局域网入口。更换 IP、撤销旧身份或更新一年有效期的终端证书时，重新生成整套，替换主机五个文件并在手机重新安装，移除旧的信任项。

### 连接云应用

1. 用配对浏览器打开 HTTPS 首页和 `/api/status` 确认服务身份。
2. 使用自己信任的 WorkBuddy Cloud 应用，启用个人账号登录和模型调用。示例来源是 `https://192.168.1.50:3010`，回调是 `https://192.168.1.50:3010/`。将示例 IP 替换为实际主机 IP。
3. 参照上面的 JSON 示例，前三项使用该应用的 `publicConfig` 原值，`redirectTo` 填写已登记的回调，保留结尾斜杠。示例均为占位数据，只能有这四项。不要填账号密码、客户端私钥、访问令牌、Cookie 或私人 API Key。
4. 用 File Manager 上传到 `/data/ps5-ai-agent/workbuddy.json`。文件最大 8192 字节，必须为单链接普通文件。上传后在 PS5 上确认权限为 `0600` 或 `0644`，组用户和其他用户不能写入。刷新配对页面即可生效，无需重新编译。
5. 完成或清除待审批的编辑后，进入「模型管理 → WorkBuddy → 登录 WorkBuddy」。保持同一标签页，在十分钟内完成授权。允许浏览器保存站点数据。SDK 在当前浏览器管理登录状态，各设备需单独登录。OAuth 令牌不会写到 PS5 的供应商 Key 目录。
6. 刷新模型目录、选定模型，用无敏感信息的样例文本测试。发送前确认内容与接收方。生成的草稿可以拒绝，写回主机仍需单独批准。只读分析没有写回操作。流式输出未正常结束、含工具调用或拒绝信号、格式异常或文本超过 1 MiB 时会丢弃结果。

未启用时检查回调地址、文件权限、公开配置、浏览器存储和证书信任。云应用地址限 `workbuddy.link` 或 `workbuddy.cn` 的子域，授权中继限 `workbuddy.cn` 的子域。移除文件或换地址前先在各浏览器退出登录，随后刷新页面。删除本地文件不会自动撤销云端会话。

上面的两条测试命令分别检查接口约定和 Chromium 中的真实 SDK。云服务和账号响应均由本地测试数据模拟，无需监听 3010 端口。仍需验证真实云应用登记、账号额度和手机证书选择。


本项目保留腾讯 MIT 许可证与第三方声明，移除了浏览器不使用的微信小程序登录模块、公开 AppID 和相应路由。浏览器 OAuth、PKCE 及回调流程保持不变。需要重新生成时，下载上文的官方 npm 压缩包，执行上方三条命令。脚本会先校验压缩包 SHA-256。ELF 校验还会核对最终脚本摘要，并检查产物不包含小程序模块或微信 AppID。
