# y700-macos

将 **Lenovo Legion Y700 8 Gen 3（常见型号 `TB321FU`，Snapdragon 8 Gen 3 / SM8650）** 移植并运行原生 macOS（UniXNU + UEFI + Adreno 750 NativeMetal）的独立工程目录。

> 首次进入本仓库的 Agent，请先阅读 [HANDOFF.md](file:///home/k/01-code/y700-macos/HANDOFF.md) 与 [docs/RECOVERY.md](file:///home/k/01-code/y700-macos/docs/RECOVERY.md)，再执行设备探测。

## 铁律（安全、备份与防变砖）

1. **先备份与确认救砖底座，再做任何写入**：
   - 未获取并校验**官方完整线刷包 / Fastboot 救砖包**，且未将本机关键分区（含 `boot`、`init_boot`、`vendor_boot`、`dtbo`、`vbmeta`、`abl`、`xbl`、基带/校准分区 `persist`/`modemst1`/`modemst2`/`fsg` 等）完整备份到 `backups/` 之前，**严禁刷写任何分区、严禁修改分区表、严禁执行类似 `--erase-android` 的破坏性命令**。
   - **禁止跨机型盲刷**：绝对不可直接将 `tb710fu`（小新 Pad Pro GT）或 `onepluspad-2pro` 的 `boot.img` / UEFI `.fd` / 分区脚本直接刷入 Y700。
2. **先无损临时启动，后考虑落地安装**：
   - 早期 UEFI / 内核调试阶段，必须优先使用 `fastboot.exe boot <image>` 从内存临时启动测试（重启可回原厂 Android），禁止直接覆盖原厂 `boot` 分区。
3. **保留双向回退能力**：
   - 任何时候修改 A/B 槽位前，记录当前 `current-slot` 与各分区哈希；确保 Fastboot 切槽回退与官方线刷恢复流程随时可用。
4. **不在本仓库提交敏感信息或大体积固件**：
   - 序列号、解锁 Token、`sn.img`、设备分区备份、Apple IPSW/KDK、`upstream/` 克隆均由 `.gitignore` 屏蔽，禁止强行提交。

## 宿主机联调基线（Windows 11 + WSL2）

本机为 **Windows 11 + WSL2 Ubuntu-24.04（镜像网络）**，WSL2 **无 `/dev/bus/usb`，未安装 `usbipd`**，USB 设备全部挂载在 Windows 侧：

- **USB 物理连接**：务必插**主板后置 USB 3.x 接口**，避免机箱前面板延长线供电不足或热拔卡死。
- **ADB 用法**：
  - 先确保 Windows 侧启动服务：`/mnt/g/dev-tools/platform-tools/adb.exe start-server < /dev/null`
  - 随后 Windows 侧 `adb.exe` 与 WSL2 侧 `/home/k/01-code/platform-tools/adb`（通过 `127.0.0.1:5037`）均可访问设备。
- **Fastboot 用法（重要）**：
  - Linux 侧 `fastboot` 在 WSL2 中**无法识别 USB 设备**。
  - **所有 Fastboot 操作必须调用 Windows 版**：`/mnt/g/dev-tools/platform-tools/fastboot.exe <args> < /dev/null`。
- **调用 Windows `.exe` 规范**：必须追加 `< /dev/null` 防止挂起；若遇受限沙箱拦截 WSL interop（`UtilConnectUnix` 错误），需在允许访问 Windows 互操作的环境中执行。

## 目录结构

| 目录 / 文件 | 用途 |
| --- | --- |
| `HANDOFF.md` | 上下会话交接文档（当前进度、阻塞项、下一步清单） |
| `README.md` | 项目概览、硬件对齐基线与参考仓库说明 |
| `docs/ROADMAP.md` | 四阶段整体移植路线图、核心策略、风险约束与验收标准 |
| `docs/RECOVERY.md` | 分区备份、A/B 回退与官方救砖操作手册 |
| `scripts/probe_device.sh` | 只读设备硬件摸底脚本（输出保存至 `logs/`） |
| `scripts/fetch_upstreams.sh` | 拉取参考源码到 `upstream/`（已被 `.gitignore` 忽略） |
| `port/` | 后续针对 Y700（如 `TB321FU`）编写的移植补丁、UEFI 屏参、DTS 与配置 |
| `backups/` | 本机关键分区 dump、原厂镜像校验与解锁凭证（本地留存，不入库） |
| `upstream/` | 上游参考仓库克隆目录（不入库） |
| `logs/` | 设备探测与调试日志 |

## 上游参考仓库（禁止混刷，仅作架构与硬件参考）

- **SM8650 同平台 macOS 移植主参考**：`https://github.com/limingerf/UniXNU-tb710fu`（联想小新 Pad Pro GT，骁龙 8 Gen 3 / Adreno 750 NativeMetal + GitHub Actions `macos-26` 构建链）
- **多系统与一键构建/安装脚本参考**：`https://github.com/yzddmr6/onepluspad-2pro-macos`（一加平板 2 Pro，骁龙 8 至尊版）
- **Y700 Gen 3 Linux 硬件驱动与设备树来源**：
  - `https://github.com/GUF296/tb321fu-linux`
  - `https://github.com/enij90/armada-tb321fu`（BOE / CSOT 面板与音频路由）
- **UniXNU 主框架**：`https://github.com/UniXNU/UniXNU`

## 工作流约定

1. 每次开工先跑 `./scripts/probe_device.sh` 核实当前设备连接、型号、BL 状态与槽位。
2. 所有硬件发现（面板厂商、触控 IC、分区布局、解锁状态）与阶段进展及时更新进 `HANDOFF.md` 与 `docs/RECOVERY.md`。
3. 所有只读探测、编译与移植修改应保留可复现脚本，任何刷写命令执行前必须明确告知用户风险并确认已存在有效备份。
4. **上下文阈值与交接约定**：每次对话上下文占用接近 **80%** 时，先将当前进度、已验证结论、阻塞点与下一步清单完整更新写入 `HANDOFF.md` 并提示使用 `/compact` 主动压缩上下文（注意 `/compact` 仅能由用户在聊天框触发，写入 `AGENTS.md` 与 `HANDOFF.md` 可确保压缩后不丢失）；压缩恢复或新会话接手后，第一步先读取 `HANDOFF.md` 再继续推进。
