# PS5 AI Agent v0.5.6 startup check

[简体中文](#简体中文)

The reported v0.5.0 run on PS5 13.60 with Payload Manager 0.6.6 produced no project directory, notification, Media shortcut or response on port 3010. This diagnostic build separates file transfer, entry into application code, storage and server startup. Hardware confirmation is pending. No configuration reset is required.

1. Before restarting Payload Manager, check **Settings → Diagnostics → Open Log Viewer** or `http://<PS5-IP>:8084/log`. Look for `Payload path rejected`, `Loader connection failed` or `Loader transfer`. The stock v0.5.0 GitHub attachment was 1,230,816 bytes. A complete transfer means the manager sent those bytes. It cannot confirm that application code ran.
2. Verify both files using the included SHA-256 checksums. Load `ps5-ai-agent-probe.elf` alone first. It attempts to publish `/data/ps5-ai-agent/probe.log`, requests a short `PROBE` system notification and exits. It creates no icon or listener. A missing notification alone does not indicate failure. This probe also creates the project directory when possible, so the next launch may find it already present.
3. Load `ps5-ai-agent.elf`. Expect a separate `boot.log` and a request for a `START` notification, followed by `startup.log`. Check `http://<PS5-IP>:3010/api/status` on a trusted local subnet and look for `v0.5.6` before entering credentials. The HTTP service runs without authentication. Verify the Media tile separately. The two files are independent and the probe is optional for normal use.
4. Keep the most recent transfer messages, the notification text and the last few lines of startup.log before reloading. Redact private addresses and paths. Marker files contain a version, stage and process ID. A failed write may leave a marker from an older attempt.

Rebuild with SDK v0.50 and the [README toolchain](../README.md). Use `make probe` for the isolated check and `make` for the service. The probe uses the [SDK notification sample](https://github.com/ps5-payload-dev/sdk/blob/4122b714c7e7a9449d403812b9d640bf7a55af3f/samples/hello_world/main.c#L21-L37). The [SDK loader](https://github.com/ps5-payload-dev/sdk/blob/4122b714c7e7a9449d403812b9d640bf7a55af3f/crt/rtld_payload.c#L247-L288) resolves required dependencies before main. This build defers the installer until after HTTP startup and uses the module order of [File Manager](https://github.com/owendswang/ps5-web-file-manager/blob/24e878dba9afb04885b2ffd825e14d803c4635b5/Makefile#L78) and [SDK install_app](https://github.com/ps5-payload-dev/sdk/blob/4122b714c7e7a9449d403812b9d640bf7a55af3f/samples/install_app/Makefile#L32). This is a compatibility change. The failed stage on the reported PS5 remains unknown.

## 简体中文

[返回中文 README](../README.zh-CN.md)

本包针对 PS5 13.60、Payload Manager 0.6.6 加载 v0.5.0 后无目录、无通知、无图标、3010 不通的情况。无需清空配置。此版本尚待实机验证。

1. 重启前，先看管理器的[设置 → 诊断 → 打开日志查看器](https://github.com/itsPLK/ps5-payload-manager/blob/f4f014e8a6b7cd33cdf552e38c4e236ebde27a3d/frontend/src/components/views/SettingsView.jsx#L391-L405)，也可用手机访问 `http://PS5的IP:8084/log`。[默认端口和路径](https://github.com/itsPLK/ps5-payload-manager/blob/f4f014e8a6b7cd33cdf552e38c4e236ebde27a3d/include/pldmgr.h#L4-L16) 属于管理器。查看与本次操作对应的[传输记录](https://github.com/itsPLK/ps5-payload-manager/blob/f4f014e8a6b7cd33cdf552e38c4e236ebde27a3d/src/ps5_launcher.c#L104-L146)。GitHub 正式版 v0.5.0 的原文件为 1,230,816 字节，本包大小不同。
2. 先单独加载 `ps5-ai-agent-probe.elf`。正常时请求系统显示 `PROBE`，在 `/data/ps5-ai-agent/` 写入 `probe.log` 后结束。没有图标和端口属于正常现象。探测程序会尝试创建项目目录，可能改变下一次启动的目录状态。
3. 再单独加载 `ps5-ai-agent.elf`。查看同目录的 `boot.log` 和 `startup.log`，以及 `START` 系统通知。手机同子网访问 `http://PS5的IP:3010/api/status`，版本应为 `v0.5.6`。再确认媒体页图标。仅在可信内网使用，HTTP 直连没有身份验证。日常运行不依赖探测程序。
4. 重新加载前保留两次加载的管理器记录、通知文字和日志末尾几行。可遮住 IP 和私人路径。写入失败时可能保留上次的文件，请核对版本和进程号。

| 观察结果 | 能判断的范围 |
| --- | --- |
| `Payload path rejected`、`Loader connection failed` 或传输字节数不足 | 先确认是否选对文件、管理器能否传输完整附件。 |
| `Loader transfer complete` 且大小一致 | 只确认管理器发送的字节数。仍需用日志或通知确认程序执行。 |
| `PROBE` 或 `START` 带错误码 | 已进入应用代码。保留 `data`、`project`、`open`、`write`、`rename` 或 `startup.log` 阶段及错误码。 |
| 两个 ELF 都无通知，也没有任何新文件 | 仍无法区分未进入程序、主机不显示通知和目录不可写。可在同一次开机用已知可用的 File Manager 作对照。 |
| 有 `probe.log`，完整服务无 `boot.log` | 探测程序已运行。需对照完整服务的传输字节数和 START 通知，继续检查服务启动及早期写入。 |
| 有 `boot.log`，无 `startup.log` | 服务已进入 main 并成功写入最早标记。重点核对正式日志打开或发布阶段。 |
| `startup.log` 出现 `Local HTTP listening` | 本机 3010 已监听。再查 LAN 行和媒体注册返回码。局域网 URL 与图标分开验证。 |

本次参考上方 SDK 和 File Manager 的源码，将媒体安装模块改为 HTTP 启动后按需加载，减少进入主函数前的强制依赖。主机端是否因此恢复仍待实测。按 README 配置 SDK 后，可用 `make probe` 和 `make` 分别构建两个文件。
