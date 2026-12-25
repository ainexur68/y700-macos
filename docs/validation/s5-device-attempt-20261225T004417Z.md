# TB321FU S5 真机尝试报告（候选 51646065620，run 20261225T004417Z）

- **结论：S5 设备证据 NOT PROVEN**。一次受监督零分区写入 `fastboot boot` 成功提交（`fastboot_rc=0`，设备离线约 4 分钟），但恢复后 `console-ramoops-0` 中**没有**可验证的 `Y7XNULG1` 帧（`frame_count=0`，`armini(05)`/`bsdini(06)` 均未找到）；`progression-verdict.json` 为 FAIL。**S5 等级不升级。**
- 日期：2026-12-25（CST）/ 2026-12-24（UTC）
- 设备：Lenovo Legion Y700 Gen 3（TB321FU，product `kirby`），解锁 `yes`，操作前 Android `slot=_a`、`sys.boot_completed=1`、电量健康
- 候选来源：commit `bf834c9a59ef7a8348df4fb170c694db90d5b0c6`；B3 final run `51646065620`；镜像 40,976,384 B，SHA-256 `272003013e7e9980af3929a4bfccbc9da5011d25bb93cac8fa7cd961186cb562`
- 永久分区写入：**NONE**。未执行 `fastboot flash`/`erase`/`set_active`/GPT 修改/任何写入；仅执行一次 `fastboot boot`。
- 现场授权：用户明确确认“在设备旁、可操作实体按键与 USB”并授权该精确 SHA 的单次零写入临时启动。

## 1. 执行流程与时间线（UTC）

- 00:44:17Z：预检（`s5_preflight.operator_authorized.sh`）通过并生成 run `20261225T004417Z`；设备身份 `TB321FU`/`kirby`、slot `a`、unlocked `yes`、battery-soc-ok `yes`；Fastboot 基线、`pstore-before`（56,160 B，SHA-256 `17d5c331cae4e6643a20e1d53f5df87c093e555d68a9b04c51fcc1c2924d085a`）与 `pre-boot-audit.txt` PASS；执行 `adb reboot bootloader` 后单一 Fastboot 设备在线。
- 00:44:45Z–00:51:52Z：独立 PowerShell USB PnP/CDC 监测器运行 426.37 s、52 次快照、0 次采样错误；`cdc-meta.json`：`status=COMPLETED`、`coverage_complete=true`、`exit_code=0`、`cdc_port=null`（无 CDC 串口输出）。
- 00:45:18Z：`s5_boot.operator_authorized.sh` 复核镜像 SHA/大小、manifest 语义、pre-boot audit 与实测 Fastboot 状态后，使用显式非交互授权 token 通过两次操作者确认门。
- 00:45:19Z：**唯一一次** `fastboot boot ...tb321fu-boot-v4-embedded-payload.img`。
  - `Sending 'boot.img' (40016 KB) OKAY [0.943s]`
  - `Booting OKAY [10.168s]`
  - `fastboot_rc=0`（00:45:30Z）
- 00:45:31Z：USB 进入 offline，候选启动后设备未再出现 ADB/Fastboot；00:46:30Z 脚本给出 60 s 人工恢复窗口提示。
- 约 00:49:10–00:49:20Z：现场操作者按“电源键 + 音量减”使设备进入充电页面，随后再按电源键开机（**完整断电/冷启动路径**）。
- 00:49:31Z：Android ADB 重新在线；00:49:35Z `android_boot_completed=1`；最终 `slot_after=_a`。
- 00:49:31Z/00:49:36Z：脚本两次只读采集 `/sys/fs/pstore/console-ramoops-0`，均得到 54,292 B 相同内容（SHA-256 `74d9122a44350bbc642d60790fb192da286ead6bf5bb17e60fd9b160b0d7b852`）。
- 00:51:52Z：脚本结束；`cdc_pnp_monitor=PASS`，`s5_progression_verdict=FAIL`。

## 2. 启动后 pstore 判定（FAIL）

- `stage5/progression-verdict.json`：`frame_valid=false`、`frame_count=0`、`armini_seq5_valid=false`、`bsdini_seq6_valid=false`、`s5_progression_pass=false`、`verdict=no_s5_stage`；对 pstore 中 `Y7XNULG1` magic（及近似匹配）搜索为 0 个有效帧。
- `analyze_pstore_noise.py`：`channel_class=corrupted`、`channel_wide_noise=True`、`control_ratio=0.09556`、`high_bit_ratio=0.00785`；所有 6 个 42 B 标准明文 marker 的最近汉明距离均为 97–99/336 bit，无校验可复核记录。
- 启动后记录与启动前基线内容不同：其可打印前缀为带位错误的 `[... 0.000000] ... Linux version 6.9.1 ... clang ... build-user ...` 形态（Android/Linux 内核启动日志）；**不含**本轮候选应写入的 `BOOTSHIM_FD`/UEFI/XNU 环内容。现场操作者报告屏幕挂起前出现彩色条带/白蓝黄画面，但此观察不能替代 raw marker 证据。
- 因此本次采集到的 `console-ramoops-0` 不能作为 S5 证据；既不能证明 XNU 到达 `armini/bsdini`，也不能仅凭该记录断定候选未运行（见第 3 节）。

## 3. 失败归因与边界

1. **直接原因**：要求的 S5 progression 设备证据是 `Y7XNULG1 stage=armini seq=05` 与 `stage=bsdini seq=06` 的原始 pstore 帧；本轮未取得任何有效帧，证据缺失即不得升级。
2. **可能机制**：S5 候选按规格移除了 `tb321fu-early-reset=*`（无自动 PSCI reset），现场恢复采用“电源+音量减至充电页面、再开机”的完整断电/冷启动路径。该路径不能保证保留 `0xA2000000` DBGC ramoops 环内容；启动后 pstore 已呈现 Android/Linux 启动日志而非候选 BootShim/UEFI/XNU 内容，**ramoops 保留失败或候选未写入**二者当前不可区分。S4 的 pstore 证据来自 PSCI `SYSTEM_RESET` 温重启路径，不能直接类推到本轮冷启动恢复。
3. **已排除**：S4/S5 UEFI 固件逐 FFS 模块比较仅有 PcdDxe 8 字节 PDB GUID 差异（其余 54 个模块字节一致）；S5 与 S4 prelinked XNU Mach-O 头/段布局一致且 `xnu-patches.list` 确认 `0032` 紧随 `0031` 应用；boot args 仅缺少 `tb321fu-early-reset=2`（其余 token 相同）；无 flash/erase/partition 写入。
4. **未验证**：候选是否到达 XNU entry/kprint/armini/bsdini；根因需通过保留 ramoops 的温重启路径重新采集才能确认。当前 S0/S1/S5 设备等级均未提升。

## 4. 执行偏差披露（主机侧，无安全门降级）

自动化环境无交互 TTY，且 Bash 工具策略不允许直接启动 PowerShell；沿用 S4 先例，在临时可写 staging 目录中对脚本副本做两项等价适配（仓库跟踪脚本未修改）：

- `s5_preflight.operator_authorized.sh` / `s5_boot.operator_authorized.sh`：仅在用户已通过对话确认现场授权后，以显式环境变量 `S5_OPERATOR_CONFIRM=YES` 通过两次操作者确认门；所有镜像哈希、manifest、audit、单设备/身份、单次 boot、零写入 gate 均保留。
- `s5_boot.operator_authorized.sh`：USB PnP/CDC 监测器改由主机 PowerShell 独立后台启动（PowerShell 工具，非 Bash 调用），脚本继续执行 `monitor_start` 就绪门与 `cdc-meta.json` 完成/覆盖时长 fail-closed 校验；仅允许预创建空 stage5 目录用于监测器输出，原“一次尝试”防重入语义保留。

执行副本 SHA-256：
- `executed-scripts/s5_preflight.operator_authorized.sh`：`8ab0249b148c84120007a8c5e9468675bd613b7fb0248491523563453e1a5ba3`
- `executed-scripts/s5_boot.operator_authorized.sh`：`8b560a2045d18eebd7f7c7f3328948b4c8cd3982f3d9c891a887c9bd4a4f92cf`

## 5. 证据位置与关键哈希

本地原始证据目录：`artifacts/tb321fu-s5-supervised/runs/20261225T004417Z/`（含未脱敏原始时间线/设备标识，仅本地保留，不提交公开仓）。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| `pstore-before/console-ramoops-0` | 56,160 | `17d5c331cae4e6643a20e1d53f5df87c093e555d68a9b04c51fcc1c2924d085a` |
| `stage5/pstore-after/adb__console-ramoops-0.raw` | 54,292 | `74d9122a44350bbc642d60790fb192da286ead6bf5bb17e60fd9b160b0d7b852` |
| `stage5/pstore-after/final__console-ramoops-0.raw` | 54,292 | 同上 |
| `pre-boot-audit.txt` | 800 | `a555549a31ca896aec7187403a512d1f362c86f374f5a2ed83c59fee1072ad61` |
| `stage5/fastboot-boot.log` | 390 | `aef9511f10a3d8e121014f8d0da32b56aaa3d6316bd50799c9b686367e31850a` |
| `stage5/operations.log` | 873 | `d8b02e0cb0045670c8b6ce98a29a89e43948020232feee77274eea9b36b052d3` |
| `stage5/device-state-timeline.log` | 780 | `378e5f87738d79cafeeab76768174a4eeb355789dc43706354415c7b8051d30e` |
| `stage5/progression-verdict.json` | 381 | `bb778330529fbf1168e7633ab58062e57a7012320e1edc96b3ef0634f973cbe1` |
| `stage5/stage5-summary.txt` | 581 | `8b40217ac00266723e675a6359b9f727112913bb8d78af63cb1a552bf5e4bf73` |
| `stage5/usb-monitor.log` | 14,357 | `54647048b4c11573f9055ea981b6b57487685204d12f069e798c9a3c4a1a434a` |
| `stage5/cdc-meta.json` | 649 | `13e6845615664425ce8d4518c9a9ecb0027165d5c57a1ca7704a3cceabc4f95f` |

## 6. 下一步（主机侧最小任务）

在再次请求现场授权前，先在主机侧实现并验证一条**保留 ramoops 的温重启采集路径**（例如在 XNU 写入 `armini`/`bsdini` 无损帧后、由显式受监督 boot arg 触发的 PSCI `SYSTEM_RESET` 捕获阶段，独立于无自动复位的 S5 候选语义并完整更新 spec/gate/测试）；重新构建候选并完成主机校验后，再请求新的单次现场授权。不得在未验证保留路径前重复相同冷启动测试或自动重试设备。
