# HANDOFF — TB321FU macOS bring-up（2026-12-24，S4 已验证通过）

> 唯一目标：让 Lenovo Legion Y700 Gen 3（TB321FU / SM8650-AB）最终运行 macOS。助手应主动完成所有不需要真机的工作；设备状态改变必须由现场真人监督。

## 当前状态

- main 当前基线：`c6d8ea2`（S4 脚本 pin 到候选 51604243367）+ 本轮 S4 设备验证与解码器/stage2 修复提交。
- **S4 = PASS（2026-12-24，run `20261224T150726Z`）**：唯一一次零写入 `fastboot boot` 后，从 `console-ramoops-0` 解出 SHA-256 精确校验通过的 XNU `Y7XNULG1 stage=kprint seq=04` 帧；设备自行回到 Android `_a`。报告见 `docs/validation/s4-device-boot-51604243367.md`。永久分区写入 NONE。
- 最新 B3 host build：[`51604243367`](https://github.com/ainexur68/y700-macos/actions/runs/51604243367)，SUCCESS（由 prelink run `51602507360` 构建，内核已包含 `Y7XNULG1` 无损 early-log 补丁 0031）。
- Component-cache run：`51604165190`，成功解析 UEFI `51600944113`、prelink `51602507360`、Data seed `50807925456`。
- Artifact：`tb321fu-b3-final-51604243367`，ID `17775716609`，ZIP 114,540,844 B，SHA-256 `d2192f1e4a69aabccea6ee28f1ea0627175d95a59406d247c9f83aee8b3b3343`。
- 嵌入式 boot v4 候选：40,960,000 B，SHA-256 `f72bb52c4987214cb3a48e1e851a37e254d76eb313a2c64274af7010c4015628`。
- 96 MiB ABL 缓冲余量：59,703,296 B。
- B3 主机侧 A2 live-FDT/ADT、B1/B2 XNU marker、prelinked Mach-O/fileset、prelink report、数据 ramdisk 与封装校验全部 PASS。
- **这不是 macOS 桌面启动成功，也不是已验证可上机镜像。** manifest 明确标记 `device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false`。

## 当前候选的真实用途

manifest 将它标记为：
- `stage=b3-early-entry-diagnostic-candidate`
- `candidate_purpose=early-entry-diagnostic`
- `candidate_class=host-verified-early-entry-diagnostic-not-userspace-boot`
- `macos_userspace_boot_expected=false`

boot args 包含 `tb321fu-early-reset=2`。源码语义是：XNU 到达 `kprint` 早期日志 marker 后，调用 PSCI `SYSTEM_RESET`。
- 若 XNU 到达 kprint，便请求系统复位；它不会继续启动 launchd，也不会进入 macOS 桌面。
- PSCI 调用前执行 `dsb sy`，使用 function ID `0x84000009`，x1-x3 清零，执行 `smc #0`；若 SMC 返回，XNU 进入非返回循环。
- 若设备在到达 kprint 前挂起，这个 checkpoint 不会触发；若 reset SMC 没有复位设备，也会停在非返回循环。两种情况都需要现场人员处理。
- 这不是独立恢复硬件，不是通用恢复通道，也不执行自动重试。
- 只有确认早期入口、ramoops marker 和 PSCI reset 后，才能制作移除该诊断 reset、尝试继续启动 macOS 的下一版候选。

## 最新组件来源

| 组件 | 来源 run | 字节数 | SHA-256 |
| --- | ---: | ---: | --- |
| UEFI LZMA boot v4 | `51600944113` | 3,153,920 | `6a45d5b98d51e63d842c927b4f5e966ddbd3ef89a5f70552d273f92d6ea06e29` |
| prelinked XNU | `51602507360` | 143,294,464 | `28ce1760546a98ae093876b62f578b44c67a73040d621f912e799b7c984d51d9` |
| prelink report | `51602507360` | — | `850f2944b315859f1b4cf0a20d2f1f23f36259f76b492dca613a75b0fdc2558c` |
| Data seed | `50807925456` | 21,635,232 | `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467` |
| FAT payload | B3 `51604243367` | 90,177,536 | 见 manifest |
| projected ADT | B3 `51604243367` | 17,580 | 见 manifest（`adt_sha256=472a7f18...`） |

### Prelink 证据限制

- `mapping_complete=true`；missing imports 与 stubbed symbols 均为空。
- 报告的 `kernelcache_sha256` 与 upstream lock 一致：`d1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9`。
- `missing_address_space=output collection`、`reference_sha256=null`。
- `runtime_qualified=false`、`loadable=false`。这不是内核已被证明可在真机加载或运行的证据。

## 自动化与组件来源

- PR #13：缓存加入独立 `kernel-report`，B3 final 要求报告 SHA 与精确 kernel bytes 绑定。
- PR #14：组件缓存动态解析成功且未过期的 UEFI、prelink、Data seed artifact；UEFI 成功构建后自动触发组件缓存，缓存成功后自动触发 B3 final。
- PR #15：将 `tb321fu-early-reset=2` 明确标记为 kprint 后的诊断 reset，而非通用恢复；manifest 明确表示不预期进入 macOS userspace。
- PR #18 已合并：PSCI SMC 返回时的非返回循环、threshold-2 必须位于 kprint marker 之后；PR #17 为重复整理分支，已关闭未合并。
- PR #19 已合并：生成后的 ADT 必须逐项符合 live-FDT 与 board.toml 的 DarwinBoot 内存契约，校验 DRAM base/size、5 GiB owned window、excluded/outside 表长度与清零状态、outside-kept 精确范围、256-byte random seed 和 PackedRAMDisk handoff。
- PR #22 已合并：projector/ADT verifier/B3 workflow 的变更会触发组件缓存与 B3 final；成功的 UEFI、kernel、Data seed 工作流也会触发缓存刷新。
- UEFI workflow 的路径触发已收窄，避免仅修改 component bundle 工具就重复构建固件。
- 组件 manifest 记录各 artifact run ID、source commit、字节数、SHA-256；不再依赖长期硬编码的 UEFI run ID。
- 锁定的 UniXNU device-tree generator 使用 `os.urandom(256)` 生成 ADT `random-seed`，因此 ADT/FAT/最终候选哈希会随构建变化；每个 artifact 必须按自身 manifest 与 SHA-256 校验。


## 当前 S4 验证脚本状态（PR #23 已合并）

PR #20 已修复 S4 运行隔离与人工门禁；PR #23 已将候选 pin 更新到新 ADT gate 后的候选；PR #25 修正了验证报告的 boot-args 来源：
- B3 run：`51604243367`；artifact ID：`17775716609`。
- ZIP：114,540,844 B；SHA-256：`d2192f1e4a69aabccea6ee28f1ea0627175d95a59406d247c9f83aee8b3b3343`。
- image：40,960,000 B；SHA-256：`f72bb52c4987214cb3a48e1e851a37e254d76eb313a2c64274af7010c4015628`。
- projected ADT SHA-256：`472a7f18ef9b667a7509b3e6e0d83ad1251c391058aa34855da3fe9ca181a903`。
- `fetch_artifact.py` 下载精确 artifact 并校验 ZIP size/SHA-256；`verify_image.py` 校验 diagnostic manifest、boot v4 header、payload hash、manifest boot args、early-reset checkpoint 和各 gate。它不再把 Android boot header 中的空字段误报为 command line。
- `stage2_preflight.sh` 在人工确认后执行只读身份查询，并仅在 ADB 可读时快照启动前 `/sys/fs/pstore`；每轮证据写入唯一 `runs/<UTC timestamp>/`，不覆盖历史日志。
- `stage4_boot.sh` 绑定该轮 pre-boot audit、image-verification SHA、实时 Fastboot product/model/slot/unlocked；每轮只允许一次 `fastboot boot`，并拒绝同一 run 再次执行。
- stage4 只在新 pstore 内容中找到精确 `XNUMARK1 v2 stage=kprint` marker，或经 `xnu_lossless_log.py` 校验通过的 `Y7XNULG1 stage=kprint` 帧（`lossless-log-verdict.json`）时报告 kprint 已到达；普通 USB 断连、Fastboot 接受镜像或 pstore 非空均不能替代该证据。
- PR #20 已合并（merge commit `fc8143afdf4d220e5007a559f29d83326e608929`）；PR #21 已合并（HANDOFF 基线）；PR #22 已合并（merge commit `c81cc021a3717a360a8a10ae5e148c5fe36a2ff0`）。PR #22 的 Preflight `51574572804` SUCCESS；合并后 Preflight `51574734113` SUCCESS；组件缓存 `51574734251` SUCCESS；新 B3 run `51574798665` SUCCESS。
- PR #23 已合并（merge commit `986e3686bbb3bfb2bdafed5f1b97370067ae82b7`）；PR #24 已合并（HANDOFF 更新）；PR #25 已合并（merge commit `949b9484bf661ca3610962ade3e52f6d16c18b85`）。PR #25 检查与 main Preflight `51576723110` 的 Ubuntu preflight、Windows PowerShell parser 均 SUCCESS。仍需等待本地只读检查报告；在设备身份和连接状态确认前，不执行 stage2/stage4。
- 用户本轮报告平板已重启，但当前会话尚未收到本地 ADB/Fastboot 查询结果，不能声称设备在线或身份已复核。
- 已向本地 Agent 提供第一阶段**只读**检查 prompt。该阶段禁止 reboot、fastboot boot 和所有写入；完成后先交回脱敏报告。

## 真机历史与安全边界

- 2026-12-24 第二次受监督零写入 `fastboot boot`（候选 run `51604243367`，镜像 SHA `f72bb52c...`，run 目录 `runs/20261224T150726Z`）：`fastboot_rc=0`，启动后 pstore 56,160 B（SHA `17d5c331...`），解码器修复后在偏移 50,420 得到 `frame_valid=true / stage=kprint / sequence=4 / payload_sha256=0772495d...`，S4 PASS；S5 未主张，S6 NOT TESTED。
- 2026-12-24 首次受监督零写入 `fastboot boot`（run `51574798665` / artifact `17763567633` / 镜像 SHA `7666d946...`）已取得完整 Fastboot 输出与启动后 `console-ramoops-0`；S0/S1/S2 PASS，S3 UNKNOWN，S4 NOT PROVEN，S5/S6 NOT TESTED。报告见 `docs/validation/s4-first-device-boot.md`（commit `c9c1499`）。
- 第二轮主机侧落地 `Y7XNULG1` 无损 early-log 帧（补丁 0031 + `xnu_lossless_log.py` + stage4 判定 + 测试/CI），并构建新候选 `51604243367`（镜像 SHA `f72bb52c...`）；内核二进制中已确认 `Y7XNULG1` 常量，主机校验 `all_pass=true`。新候选尚未上机，S4 仍为 NOT PROVEN。见 `docs/validation/s4-lossless-channel-candidate.md`。
- 主机侧定量诊断证明 `console-ramoops-0` 为全通道级噪声：启动前 Android 基线控制字节比例 0.09066、启动后 0.10435，均 `channel_wide_noise=true`，无精确且校验通过的 `XNUMARK1 v2`。因此位错误是 ramoops/控制台读取通道固有特性，不是 marker 格式或本轮候选特有问题；见 `docs/validation/s4-host-log-channel-diagnosis.md` 与 `port/tb321fu/scripts/analyze_pstore_noise.py`。
- 已修复 S4 主机脚本的 Git Bash UNC 绝对路径 `mkdir`/重定向失败、SELinux 拒绝 `/sys/fs/pstore` 目录列举的 fail-closed 降级与开机后 pstore 捕获窗口过窄问题；新增单元测试并接入 Preflight。
- 当前会话不能观察或控制用户设备的 USB/Fastboot 状态。
- 不引入独立恢复硬件。
- 不无人值守启动设备；改变设备启动状态的步骤必须由现场真人监督。
- 设备失联或静默挂起时停止自动化；不自动重试镜像、不自动重启、不自动切槽。
- 禁止 `fastboot flash`、`erase`、`set_active`、GPT 修改、QFIL/Firehose/rawprogram/patch 写入。永久分区写入必须对具体操作另行取得明确授权。
- 不把 `VID_05C6:9008` 单独视为设备身份或恢复成功证据。

## 下一步

1. **唯一最小任务**：基于已验证的 0031 无损通道，制作移除 `tb321fu-early-reset=2` 的下一版本候选（先主机侧构建/CI gate），用于评估 XNU 是否能继续 early-init 到 `armini`/`bsdini` 并进入后续 macOS 启动流程；任何新的真机临时启动仍需重新生成候选、完成校验与 CI gate，并由现场真人再次确认。
2. 保持 `AGENTS.md` 安全边界：禁止 flash/erase/set_active/GPT 写入；设备状态改变必须真人在场监督；失败时停止自动尝试并记录 FAIL/BLOCKED。

任何时候都不得自动执行设备操作；禁止 `fastboot flash`、`erase`、`set_active`、GPT/分区表修改与恢复写入。
