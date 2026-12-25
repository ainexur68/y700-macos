# TB321FU S5 capture 真机验证报告（候选 51770441087，run 20261225T105029Z）

- **结论：S5 early-init 设备证据 PASS**。一次受监督零分区写入 `fastboot boot` 后，候选按预期温重启回 Android；原始 `console-ramoops-0` 中解码出 4 个规范 `Y7XNULG1` 帧，包含 **`armini seq=05`** 与 **`bsdini seq=06`**（均 `frame_valid=true`、`verdict=marker_valid`、`canonical_payload=true`）。这证明 XNU 在 TB321FU 上实际执行到 `armini` 与 `bsdini` 阶段。
- **边界**：本候选为受监督捕获诊断阶段，不预期进入 macOS 用户空间；**完整 macOS 启动 / 用户空间仍未验证**。永久分区写入 **NONE**。
- 日期：2026-12-25（UTC）
- 设备：Lenovo Legion Y700 Gen 3（TB321FU / `kirby`），unlocked `yes`，slot `a`；执行前后 Android `sys.boot_completed=1`、`slot_after=_a`。
- 候选绑定：仓库 commit `e0f2934bb02216c0bb913f0f9fd2e32a9ccacf16`；prelink run `51704732522`（kernel SHA-256 `c0274a470b21b4a46ea00fc410a4a128e0430c92a9d9db78507f95374bcc3f58`）；B3 capture run `51770441087`；镜像 **40,964,096 B**，SHA-256 **`75bb61de210e58997bc9c48f535451e83d2a600343448f2537df9d1efae11770`**；boot arg `tb321fu-early-reset=6` 唯一一次。
- 现场授权：用户对本镜像 SHA 明确授权单次零写入 `fastboot boot`，真人在设备旁可操作电源/音量键与 USB；失败时仅由真人手动恢复，无自动重试/自动复位/分区写入。

## 1. 时间线（UTC）

| 时间 | 事件 |
| --- | --- |
| 10:50:39Z | `capture_preflight.operator_authorized.sh` PASS：Android 只读探针、pstore 基线、`adb reboot bootloader`、Fastboot 身份/解锁/电量/slot 校验，写 `pre-boot-audit.txt`（SHA-256 `93bec60e…`） |
| 10:50:50Z | 独立 PowerShell 只读 USB PnP/CDC 监测器启动（计划 600 s） |
| 10:51:24Z | `capture_boot.operator_authorized.sh` 复核镜像 SHA/大小、capture 独立校验 53/53、审计绑定与 Fastboot 单设备状态；两次操作者确认门通过 |
| 10:51:24Z → 10:51:35Z | **唯一一次** `fastboot boot <capture image>`；`fastboot_boot_rc=0` |
| 10:51:36Z | USB 进入 offline（候选启动） |
| 10:52:15Z | 设备回到 Android ADB（约 39 s，符合 `0033` 在 `bsdini` 后 PSCI `SYSTEM_RESET` 温重启路径） |
| 10:52:16Z | 只读采集 `/sys/fs/pstore/console-ramoops-0`：67,728 B，SHA-256 `8e2e3c36dab1c7b432a3fee0c4f23b28bfdfdcb0f5d94bbd300e7ad896bff04c` |
| 10:52:20Z | `android_boot_completed=1`，`slot_after=_a` |
| 10:52:21Z | 再次采集得到同字节 pstore；脚本结束观察窗口 |
| 11:00:53Z | CDC/PnP 监测器完成（602.99 s，75 快照，0 采样错误，`coverage_complete=true`，`cdc_port=null`） |

## 2. 原始 pstore 规范帧判定

解码器：`port/tb321fu/scripts/xnu_lossless_log.recover_frames()`，输入为未修改的原始字节；判定结果另存 `s5-capture-verdict.json`（`verdict=s5_capture_pass`，`frame_count=4`）。

| stage | seq | header_offset | header_copies | decode_views | rs_errors | payload_sha256 | canonical_payload |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `postvm` | 3 | 44,636 | 16 | 9 | 20 | `a991ddae96f2f9d55e8ae17aa60f3f593d0d008d8d7382cec26e66d86b7938fa` | true |
| `kprint` | 4 | 50,420 | 16 | 9 | 23 | `0772495dd4060368dd53236294ba8ab4fe57bc552bda1c555901bfb70dc1bfd7` | true |
| `armini` | 5 | 56,204 | 16 | 9 | 18 | `2c4ac183c993c685094261a9247117af4e1beea3be5484c2acd1d4b1ccc9ecf7` | true |
| `bsdini` | 6 | 61,988 | 16 | 9 | 11 | `065eb3175f9ca0ce2c5166533508ebe0ed79dac68f5ce2e682cb3fe5ae9cc8ae` | true |

- 启动前基线 `pstore-before/console-ramoops-0`：56,160 B，SHA-256 `17d5c331cae4e6643a20e1d53f5df87c093e555d68a9b04c51fcc1c2924d085a`（与 S5 尝试 1 前基线一致）；启动后 67,728 B 内容不同且含可复核规范帧，排除“陈旧 pstore 误判”。
- `adb__console-ramoops-0.raw` 与 `final__console-ramoops-0.raw` 字节完全一致；`Y7XNULG1` magic 在流中出现 10 次，恢复出 4 个规范帧。

## 3. 主机侧执行偏差披露（不影响原始证据）

自动化环境无交互 TTY，且 Bash 工具策略不允许直接调用 PowerShell；与 S5 尝试 1 相同，在临时可写 staging 目录使用授权执行副本，所有哈希、manifest、audit、单设备/身份、单次 boot、零写入与 monitor 覆盖门均保留：

- `S5_OPERATOR_CONFIRM=YES`：仅在用户已明确现场授权后通过两次操作者确认门；
- USB PnP/CDC 监测器由独立 PowerShell 后台任务预启动，脚本执行 `S5_MONITOR_PRESTARTED=1` 就绪门与完成覆盖校验；
- **脚本缺陷（已定位，未篡改原始证据）**：staging 目录缺少仓库 `port/tb321fu/scripts` 层级，导致脚本内嵌解码器的 `sys.path` 报 `ModuleNotFoundError: No module named 'xnu_lossless_log'`，因此 `stage5/stage5-summary.txt` 记录 `s5_progression_verdict=FAIL` 且未生成 `progression-verdict.json`。所有原始 pstore 与日志只读保留；随后在仓库内用同一解码器对未修改原始字节重新解码，得到上表规范帧与 `s5-capture-verdict.json`。
- 执行副本 SHA-256：
  - `capture_preflight.operator_authorized.sh`：`25539d37318cb1e1a863327f344db7f82c24e30a678b997462d9deba5f9c5568`
  - `capture_boot.operator_authorized.sh`：`c8a1122d1df6eb37f31d268d8bf52f26cb15f8f8949f219f80641e879a13fe58`

## 4. 关键证据哈希

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| `pstore-before/console-ramoops-0` | 56,160 | `17d5c331cae4e6643a20e1d53f5df87c093e555d68a9b04c51fcc1c2924d085a` |
| `stage5/pstore-after/adb__console-ramoops-0.raw` | 67,728 | `8e2e3c36dab1c7b432a3fee0c4f23b28bfdfdcb0f5d94bbd300e7ad896bff04c` |
| `stage5/pstore-after/final__console-ramoops-0.raw` | 67,728 | 同上 |
| `pre-boot-audit.txt` | 971 | `93bec60ebea911b0bb871bde365d0a32e6bb00ca61f43031c65b0fd274c91f57` |
| `stage5/fastboot-boot.log` | 384 | `be6ec74f66faf03ddb2f366a3db3a8c2e57c83b226bdb193a02e6a3bd5445ae7` |
| `stage5/device-state-timeline.log` | 706 | `001a4eb3e245d86b818a70fc93263368a4dd7e80d5fd900f631b2304888288ce` |
| `stage5/usb-monitor.log` | 15,380 | `5bb7301d7c84122d4bc4cc727233bae122de61b5e8699ae6c135fff08c860580` |
| `stage5/cdc-meta.json` | 649 | `45d72c01cc44e4da333bdcde09ab00af8c6e82c8a42140f5ad817cc111ebccf2` |
| `s5-capture-verdict.json` | 2,677 | `db9b7d5d03f2ceb6746380ce1fafc013afe1d573cd13f18ca1cb021c1fc6fa91` |

原始证据目录：`artifacts/tb321fu-s5-capture/runs/20261225T105029Z/`（含未脱敏设备标识，仅本地保留，不提交公开仓）。

## 5. 结论与下一步

- 已验证：TB321FU 上 XNU 通过 `postvm(03)` → `kprint(04)` → `armini(05)` → `bsdini(06)` 四个无损标记点；捕获得以成功的关键是由显式 boot arg 触发的温重启保留 ramoops。
- 未验证：macOS 用户空间启动、驱动加载与图形/输入等功能；预链接器仍为 `runtime_qualified=false`、`loadable=false`。
- 主机侧待修：将监督脚本的解码器路径解析改为可配置/自动定位仓库 `port/tb321fu/scripts`，避免 staging 镜像下出现上述误判。
