# TB321FU 首次 XNU 真机入口验证报告（S4）

- **结论**：**未达到 S4**。已取得真实设备上一轮零分区写入 `fastboot boot` 的完整 Fastboot 输出与启动后 ramoops/pstore 原始日志；日志中可见可辨识的 UEFI 控制台片段，但 XNU `XNUMARK1 v2` 记录存在严重位错误、XOR 校验无法复核，因此不得判定为 S4。
- **永久分区写入**：**NONE**。未执行 `fastboot flash` / `erase` / `format` / `set_active`、GPT/分区表修改、Bootloader 解锁/重新锁定或用户数据清除。

## 1. 验证日期与环境

| 项 | 值 |
| --- | --- |
| 验证日期 | 2026-12-24，20:13–20:39 +08:00（12:13–12:39 UTC） |
| 主机 | Windows 10.0.26200（Git Bash）；仓库经 `//wsl.localhost/Ubuntu-24.04/home/k/01-code/y700-macos` 访问 |
| 工具 | `adb` 1.0.41 / `fastboot` 37.0.0-14910828（`G:\dev-tools\Android\Sdk\platform-tools`）；Python 3.13.14；PowerShell 5.1 只读 PnP/CDC 监测器 |
| 现场监督 | 真人已在设备旁监督并明确确认（接触实体电源键/音量键、可重新连接 USB） |
| 仓库 commit | `015de2d68be3a0c69f24771a3aa65e3a9a6a1297`（`main`，与 `origin/main` 一致；工作树存在既有 dirty 状态，未执行 reset/clean/stash） |
| 仓库 | `https://github.com/ainexur68/y700-macos` |

## 2. 候选镜像与构建来源（与任务基线的差异）

任务给出的基线为 B3 final run `51507930134` / artifact `17736846204` / 镜像 SHA-256 `2d0bca10331cd91eac866b36254269afc10d2726b6fbc00e498ea6a554bd3463`。实时查询 GitHub 后确认该构建仍 SUCCESS、artifact 未过期，但**并非最新正式候选**；`HANDOFF.md` 与 S4 验证脚本已 pin 到更新且通过全部 B3 gate 的候选，因此按任务要求采用最新正式候选：

| 项 | 值 |
| --- | --- |
| 最新 B3 final workflow run | `51574798665`（SUCCESS，https://github.com/ainexur68/y700-macos/actions/runs/51574798665 ） |
| Artifact | `tb321fu-b3-final-51574798665`，ID `17763567633`，未过期 |
| ZIP | 114,494,246 B，SHA-256 `d0ff17912800e4d30cff4536b87ee42f54d1eaa5828584c791293d9ffb187398` |
| 候选镜像 | `tb321fu-boot-v4-embedded-payload.img` |
| 镜像大小 / SHA-256 | 40,943,616 B / `7666d946b41c9a751db3909474a8c5f4711e01f74da46cc66e589f469a0d340d` |
| Boot header | `ANDROID!`，header version 4，header size 1584，kernel size 40,936,112，ramdisk size 0 |
| 独立校验 | `artifacts/tb321fu-s4/verify_image.py`：31/31 checks PASS（含 manifest gate、payload SHA、boot args、`tb321fu-early-reset=2` 唯一性、96 MiB ABL 缓冲余量） |
| 候选用途 | `b3-early-entry-diagnostic-candidate` / `early-entry-diagnostic`；manifest 明确 `device_boot_allowed=false`、`macos_userspace_boot_expected=false`，不预期进入 macOS 用户空间 |

与旧基线的差异：候选由 run `51507930134` 更新为 `51574798665`，镜像 SHA-256 由 `2d0bca10...` 更新为 `7666d946...`，文件大小同为 40,943,616 B；两者均含 `tb321fu-early-reset=2` 诊断复位参数。差异来自更新的 ADT gate 与组件缓存重建（见 `HANDOFF.md`）。

## 3. 设备身份与验证前后状态（序列号脱敏）

| 字段 | 验证前（Android ADB） | Fastboot 阶段 | 验证后（Android ADB） |
| --- | --- | --- | --- |
| 型号 / product | `TB321FU` / `TB321FU_PRC` | `modelname=TB321FU`，`product=kirby` | `TB321FU` / `TB321FU_PRC` |
| 序列号 | `<REDACTED_SERIAL>`（仅本地原始日志保留） | 与 ADB 阶段一致 | 与 ADB 阶段一致 |
| Bootloader | `ro.boot.flash.locked=0`、`ro.boot.verifiedbootstate=orange` | `unlocked=yes`，`flash_lock=no` | 未改变 |
| 当前槽位 | `_a` | `a` | `_a`（未主动切换） |
| 电量 | 90%（charging，29.1°C） | `battery-soc-ok=yes`，4357 mV | 92%（charging） |
| 启动状态 | `sys.boot_completed=1` | 单一稳定 Fastboot 设备 | `sys.boot_completed=1`，ADB 在线 |
| USB 稳定性 | 5 次连续单设备枚举 | 3 次连续稳定枚举，序列号一致 | 单设备在线 |

仅一台目标设备接入，无其他 ADB/Fastboot 设备。USB PnP/CDC 监测器全程覆盖 485.6 s、56 次快照、0 次采样错误、`status=COMPLETED` / `coverage_complete=true`；`cdc_port=null`、`cdc_bytes=0`（未获得 CDC 串口输出）。监测器记录到一个 `VID_05C6&PID_9008` 候选 PnP 指纹，按项目规则仅作为未确认线索，**不作为 TB321FU 身份、EDL 或恢复成功证据**。

`/sys/fs/pstore` 目录列举被 SELinux 拒绝（`uid=2000(shell)` 执行 `ls -1 /sys/fs/pstore` 返回 Permission denied），但直接读取 `/sys/fs/pstore/console-ramoops-0` 成功；因此 pstore 基线与启动后证据均采用只读 `adb exec-out cat /sys/fs/pstore/console-ramoops-0`，与项目既有回收脚本一致。

## 4. 完整 Fastboot 输出

`fastboot boot` 实际执行时间 2026-12-24T12:33:32Z–12:33:43Z，命令绑定已校验镜像 Windows UNC 路径 `\\wsl.localhost\Ubuntu-24.04\home\k\01-code\y700-macos\artifacts\tb321fu-s4\artifact-extract\candidate\tb321fu-boot-v4-embedded-payload.img`：

```text
2026-12-24T12:33:32Z | exec: fastboot boot \\wsl.localhost\Ubuntu-24.04\home\k\01-code\y700-macos\artifacts\tb321fu-s4\artifact-extract\candidate\tb321fu-boot-v4-embedded-payload.img
Sending 'boot.img' (39984 KB)                      OKAY [  0.943s]
Booting                                            OKAY [ 10.204s]
Finished. Total time: 11.255s
2026-12-24T12:33:43Z | fastboot_rc=0
```

时间线（UTC）：

```text
12:24:24Z | RUN_START operator_on_site=CONFIRMED
12:26:43Z | gate2 android identity PASS model=TB321FU device=TB321FU slot=_a battery=92 boot_completed=1
12:27:25Z | exec: adb reboot bootloader (rc=0)
12:29:05Z | gate4 fastboot stable on single matching device
12:30:40Z | gate5 fastboot identity PASS product=kirby model=TB321FU slot=a unlocked=yes battery_soc_ok=yes voltage=4357mV
12:33:31Z | final_gate PASS sha=7666d946...
12:33:32Z | EXEC: fastboot boot <verified candidate>
12:33:43Z | fastboot_boot_rc=0
12:33:45Z | state_change to=offline (USB CDC/boot transition)
12:34:24Z | state_change to=adb (Android path active)
12:34:28Z | android_boot_completed=1
12:35:17Z | monitor_stop status=COMPLETED exit_code=0
12:38:44Z | observation_timeout seconds=300
12:38:45Z | RUN_END marker=NOT_FOUND pstore_new=1 boot_completed=1 slot_after=_a monitor=PASS
```

主机脚本异常记录（透明披露）：首轮脚本在 Git Bash 下使用 `mkdir -p //wsl.localhost/...` 失败，导致 `fastboot boot` 输出重定向无法打开（rc=1），该命令**未送达设备**、未触发启动或写入；随后在同一 run、同一已校验镜像与同一实时 Fastboot gate 下修复路径并重发一次实际 `fastboot boot`。被动采集脚本的 pstore 输出子目录路径同样有误，未能在 ADB 恢复瞬间保存快照；在**同一启动周期**内（设备未再次重启）立即以只读方式补抓 `console-ramoops-0`，哈希与基线不同，确认为本轮新内容。

## 5. UEFI / XNU 日志与证据分析

| 证据 | 大小 | SHA-256 |
| --- | ---: | --- |
| 启动前 pstore 基线 `pstore-before/console-ramoops-0.raw` | 92,812 B | `bbf127cfff90b5520867bf7ad3386e430b6d7ff8af8c151f8f873bc3d72cdcbf` |
| 启动后 pstore `stage4/pstore-after/postboot__console-ramoops-0.raw` | 44,676 B | `8f82d505fe513acdf5e8308b6787ba93e943cd8abec1ac5948ff496c50d71b94` |
| Fastboot 输出 `stage4/fastboot-boot.log` | 387 B | `7756b48c1876bffadd94e397f2c4c0256c816bc79a66f82ed1687c4fc67f95e3` |
| 执行时间线 `device-state-timeline.log` | 1,115 B | `d634899220c8f4a913dcb2b29857fc0b3731a27f655461bc306cd66884b9ef5a` |
| USB/CDC 监测 `cdc-meta.json` | 648 B | `1b7312f2f2aec56b7d9e90ed9d66b168ccba26d5f19b52a452a228f6654f304d` |
| 操作日志 `operations.log` | 1,903 B | `ac9c711a00d7529a89ebd9bca64cf0f1f7e23e7e2aa8bdab87713b646baf21be` |

启动后 pstore 与基线不同，包含可辨识但存在明显单比特翻转的 UEFI 控制台内容，例如 `SEC: HOB list`、`SEC: FV dec/m<Bersed (Cuccesc)`、`Dxe...`、`Memory Allocation`、地址段 `0xA7000000`/`0xAC300000`/`0xA2000000` 以及 `(UniXNU)`；支持 S2 判定（UEFI 已启动并输出可识别日志）。

在 pstore 末尾偏移 44510、44552、44594、44636 处可见按 42 字节固定步长排列的疑似 `XNUMARK1 v2` 记录片段（例如 `XNT\x0cAPK! v0 sD!ge<...`、`XNAMARK\x11 ...`、`PNUIA\x00K\x11 ...`）。按 B1/B2 协议构造 42 字节标准记录并计算汉明距离，最接近的候选分别为 `entry` seq=01（27/336 bit）、`mmupre` seq=02（35/336 bit）、`postvm` seq=03（33/336 bit）、`kprint` seq=04（45/336 bit）；**精确字符串 `XNUMARK1 v2 stage=kprint` 不存在，XOR 校验和与序号字段均无法从原始字节复核**。

按 `docs/VALIDATION_MATRIX.md` 与 `AGENTS.md` §5 的强制规则，证据损坏或 marker 无法归属时必须标记“未验证”，不得通过推测或“纠错补齐”升级证据等级。因此这些片段仅作为诊断线索记录，**不构成 S3/S4 证据**。设备从 Fastboot 到 Android 在线耗时约 39 s、并自动回到 `_a`，与 XNU 到达 `kprint` 后触发 PSCI `SYSTEM_RESET` 的行为相容，但也与早期 UEFI/Bootloader 回退相容；现有日志不足以区分两者。

## 6. S0–S6 阶段判定

| 阶段 | 判定标准 | 判定 | 依据 |
| --- | --- | --- | --- |
| S0 | 设备与环境身份核验完成 | **PASS** | TB321FU/kirby、unlocked=yes、单一设备、电量 90→92%、镜像与构建来源核验完成 |
| S1 | Fastboot 接受临时启动请求 | **PASS** | `Sending 'boot.img' OKAY`、`Booting OKAY`、`fastboot_rc=0` |
| S2 | UEFI 启动并输出可识别日志 | **PASS** | 启动后 pstore 含可辨识 UEFI SEC/DXE/Memory Allocation 与 `(UniXNU)` 片段（存在位错误） |
| S3 | XNU 内核映像已被加载或移交执行 | **UNKNOWN** | 无无损的 DarwinBoot/内核移交 marker；仅有受损的疑似 42 字节记录 |
| S4 | 出现可归因于真实 XNU 内核执行的 early boot 日志 | **NOT PROVEN** | 无精确且校验通过的 `XNUMARK1 v2 stage=kprint`；疑似记录位错误 27–45/336 bit |
| S5 | XNU 完成更深入初始化、具备稳定运行证据 | **NOT TESTED** | 无 S4 证据链，且候选设计不进入用户空间 |
| S6 | macOS 用户空间成功启动 | **NOT TESTED** | 候选含 `tb321fu-early-reset=2`，manifest 明确不预期进入 macOS 桌面 |

**是否达到 S4：否。** **是否需要人工介入：当前不需要**（设备已自行回到 Android `_a` 且 `sys.boot_completed=1`）。后续任何新的临时启动或现场恢复仍需真人在设备旁监督与独立确认；若设备失联或静默挂起，停止自动尝试并交由现场操作者处理。

## 7. 失败原因、风险与最小下一步

1. **根因定位**：本轮 S4 未证明的直接原因是 ramoops 控制台记录存在高密度位错误（与历史 live-FDT 日志 bit-flip 现象一致），且未枚举到 CDC 串口（`cdc_bytes=0`），无法取得无损 `XNUMARK1 v2` 文本或原始 2 MiB `DBGC` 环快照。
2. **边界说明**：不得把 Fastboot 接受镜像、UEFI 日志、自动回到 Android 或受损标记推断为 S4；本轮未验证 XNU 是否到达 `kprint`。
3. **最小下一步（仅建议一个）**：在主机侧复核 ramoops 位错误来源并设计无损日志回收通道（例如 CDC 枚举或原始 DBGC 区域只读快照方案），经源码审查、主机测试与 CI gate 后再评估是否需要新候选；在此之前不重复盲目启动。

## 8. 证据位置与声明

- 本轮完整原始日志与审计文件（含未脱敏序列号，**不得直接提交**）：`artifacts/tb321fu-s4/runs/20261224T1222Z/`
- 脱敏报告：本文件 `docs/validation/s4-first-device-boot.md`
- 候选与独立校验：`artifacts/tb321fu-s4/artifact-extract/candidate/tb321fu-boot-v4-embedded-payload.img`、`artifacts/tb321fu-s4/image-verification.json`

**明确声明：本次验证未执行任何永久分区写入（`fastboot flash`、`erase`、`format`、`set_active`、GPT/分区表修改、Bootloader 解锁/重新锁定、用户数据清除均未执行），未修改设备持久配置，未主动切换启动槽。**

## 9. 最终报告格式

- 设备身份：PASS
- 候选镜像校验：PASS
- Fastboot 临时启动：PASS
- UEFI：PASS
- XNU 内核移交：UNKNOWN
- S4 early boot：NOT PROVEN
- S5：NOT TESTED
- S6：NOT TESTED
- Android 原启动路径恢复：PASS
- 永久分区写入：NONE
- 人工介入：NO（当前设备已恢复；后续启动仍需现场真人监督）
- 证据与日志位置：`artifacts/tb321fu-s4/runs/20261224T1222Z/`（原始，含未脱敏序列号，仅本地保留）；`docs/validation/s4-first-device-boot.md`（脱敏报告）
- GitHub 报告 commit：本报告所在 `main` HEAD commit（单一文件提交 `docs/validation/s4-first-device-boot.md`）
