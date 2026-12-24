# B3 — 最终 `default="xnu"` 候选集成构建（主机侧）

- **日期**：2026-12-22
- **状态**：PASS（host-verified-xnu-candidate；非设备启动证据）
- **任务**：`docs/AGENT_EXECUTION_PLAN.md` Batch B3
- **前置**：B1/B2 补丁已入系列；CI `TB321FU macOS 27 kernel` run **`51050339441`**（head `18517cc`，`completed/success`）重建 prelink 内核成功；本候选 UEFI 仍为 T2 收紧版 `uefi-51007488053`（`2e5afcbe…95d8`），无需重建。

## 1. 新内核（CI 产物核验）

| 项 | 值 |
| --- | --- |
| `kernel.macho` | 143,278,080 B，SHA-256 `7fefb6d487e550f7f6bdc8128722f9556bfe1e4e13b7326c26ffa2e0b4b0d470`（与 `build-result.json` 一致） |
| marker 链接 | `XNUMARK1 v2 stage=entry  seq=01 sum=0x23\r\n`（0027 记录，1 处）；`postvm`/`kprint` 阶段串与 `0123456789abcdef` hex 表（0028 C 生成器）均在二进制中；`tb710fu_early_log_append` 符号 1 处 |
| CI 门禁 | `loader-parser.log` PASS（DarwinBoot parser 对本 fileset）；`l2-gpu-verify.json` PASS；`prelink_skipped=false`；`usb_cdc_transport_linked=true`、`source_storage_linked=true` |
| 本地复核 | 159 项 CI 补丁清单 + 0027/0028 全系列对 pinned XNU 的 `start.s`/`arm_init.c` 累计 `git apply` 通过（`.workbuddy/check_series_apply.py`，未入库工具） |

## 2. 重建产物（`inputs/` gitignored，本机）

| 产物 | 字节 | SHA-256 |
| --- | ---: | --- |
| `inputs/vendor_boot_b/stage1-gop-safe-packed-b3/vendor_boot_b.img` | 100,663,296 | `b1cf5a92558e7c8b0d20d52a0fa5ec8149a1cace48bde91423d495ebe03cda3e` |
| `…-b3/kernel.macho.adt` | 17,308 | `b0f9cae91ceac2084601a3f351e15602f040700a95ed277ad180a690fdb745ea` |
| `inputs/candidates/r1-final/payload.fat` | 90,177,536 | `6e8a6d0e99709130…`（manifest 全值） |
| **`inputs/candidates/r1-final/tb321fu-boot-v4-embedded-payload.img`** | **40,955,904** | **`fb291c3cbef20bc3669cfcb5f9b1434ace0ab5368172492d04c7a2bc5c298b8d`** |
| `inputs/candidates/r1-final/tb321fu-boot-v4-payload-ramdisk.img`（历史失败路径对照） | 93,331,456 | `d5db993f451f916e94ce211f40f10a40cd8984e1c8f059cbc8464f0e68c6d2d8` |
| `inputs/candidates/r1-final/manifest.json` | — | 见本地文件 |

关键 manifest 字段：UEFI `2e5afcbe…95d8`；kernel `7fefb6d4…d470`；ADT `b0f9cae9…45ea`；`boot_default=xnu`；保守 GOP（`gpu-metal=0 dpu-scanout=0 wifi=0 bt=0`，979 B）；`PackedRAMDisk`（120 GiB 逻辑 / 8 extents / 21,635,232 B）；mailbox `0xa70ff000`、copy base `0xac400000`；距 96 MiB ABL 缓冲余量 59,707,392 B；`payload_checks=PASS`。

## 3. 构建命令与验证

```bash
python3 scripts/build_vendor_boot_b.py --stock backups/…/vendor_boot_b.img \
  --kernel inputs/ci/prelink-51050339441/kernel/kernel.macho \
  --data-seed inputs/ci/seed-50807925456/data.dbr \
  --extra-args "gpu-metal=0 dpu-scanout=0 wifi=0 bt=0" \
  --output inputs/vendor_boot_b/stage1-gop-safe-packed-b3 --mtools-bin /tmp/mtools-root/usr/bin

python3 scripts/build_boot_payload_candidate.py \
  --kernel inputs/ci/prelink-51050339441/kernel/kernel.macho \
  --vendor-boot inputs/vendor_boot_b/stage1-gop-safe-packed-b3/vendor_boot_b.img \
  --vendor-report inputs/vendor_boot_b/stage1-gop-safe-packed-b3/vendor_boot_b.json \
  --adt inputs/vendor_boot_b/stage1-gop-safe-packed-b3/kernel.macho.adt \
  --expected-kernel-sha256 7fefb6d4…d470 --expected-adt-sha256 b0f9cae9…45ea \
  --output-dir inputs/candidates/r1-final --mtools-bin /tmp/mtools-root/usr/bin \
  --tiano /tmp/edk2-basetools/BaseTools/Source/C/bin/TianoCompress
```

- `scripts/build_boot_payload_candidate.py` 新增 `--expected-kernel-sha256/--expected-adt-sha256`（fail-closed 覆盖 pinned 常量；默认常量不变，`stage1-gop-safe-packed`/`r1-provisional` 旧行为不受影响）。
- 复现性：同命令二次构建 `payload.fat` 与 embed 候选哈希逐字节一致。
- 回归：mailbox 57、packed 226、builder 112、pstore 101、r1-provisional 64、lzma parser 27、early-log marker 41、boot-mark 检查全部 PASS。

## 4. 证据边界与后续实测更新（2026-12-23，截至 `77b0dd5`）

B3 初始产物 `r1-final`（`fb291c3c…b8d`）为 `host-verified-xnu-candidate`；随后实机测试演进如下（全程零分区写入）：
- `r1-diag`（UEFI `51091908227` `fed48ada…68766` + `0004` 5 色条带，SHA-256 `bc74fbdd…2f6b`）：实拍 `e3b3febe…1f1f.jpg` 显示屏幕顶部 1/16 **亮白横条**，证实 DarwinBoot 完成 `ExitBootServices()` 与 `DarwinEnter` 收尾并准备 `br x1` 跳转。
- `r1-auto`（Kernel `51116968945` `823d8b65…740b3` + `0029` PSCI 早段自动复位，SHA-256 `b25a2ba6…9a533`）：`17:23:29Z` `fastboot boot` 后 **55 秒无人值守自动热复位回到 Android `HA25G8YB`**（`slot=_a`、`boot_completed=1`），但 `/sys/fs/pstore/console-ramoops-0` 不存在（`last_size=65`）。
- **`77b0dd5` 已补全 `0014`/`0029` 的 PSCI `x1-x3=0` 并修正 `0027` 偏移 `x11 -> x12`**；待 CI `51124564023`（`queued`）完成后重建下一候选验证 `console-ramoops-0` 与 `XNUMARK1 v2`（`entry`/`mmupre`/`postvm`/`kprint`）文本证据。


## 5. 最新候选（2026-12-24，B3 run 51556144940）

本节取代上文旧版 run 的“当前候选”状态；上文保留为历史记录。

- PR #9 合并后，组件缓存从旧 UEFI run `51394607425` 更新到 `51515626104`。新 UEFI LZMA boot v4：3,153,920 B，SHA-256 `09e871ae0b36a3a5114828fe2d45761bb9bdd16ef7c5b442590e30c7ad4a0e55`。其 JSON 报告为 header v4、`kernel_compression=none`、`hardware_tested=false`；上游 UEFI/framework commits 与锁定版本一致。
- 新缓存 run `51555953363` SUCCESS，manifest 包含 UEFI、prelinked XNU、Data seed 三项，均已从 Actions artifact 下载复核。
- PR #10 合并后，B3 final run `51556144940` 自动使用该新缓存，所有构建步骤 SUCCESS。Artifact：`tb321fu-b3-final-51556144940`，ID `17756386089`，保留至 2027-03-24。

### 最新候选与门禁

| 项 | 值 |
| --- | --- |
| 嵌入式 boot v4 候选 | 40,943,616 B |
| SHA-256 | `23ab1d9681cf9dd0bb7614a9854368c7c28a1ea6050e629551bbb8aedb374c44` |
| ABL 96 MiB 缓冲余量 | 59,719,680 B |
| UEFI 输入 SHA-256 | `09e871ae0b36a3a5114828fe2d45761bb9bdd16ef7c5b442590e30c7ad4a0e55` |
| prelinked kernel SHA-256 | `d05095ff13fe7afa7ad5799644cb05425d762eb5eba7b337e3ace20aef31653f` |
| rebuilt vendor_boot_b SHA-256 | `742ee64d347218f5aec5027a598305fd4df36626a60bf65137fe7b2c20cae06b` |
| ADT SHA-256 | `d5e3df206e69513daba391654d2e6f19c5701052e5cbb02832b78de470676a9f` |
| boot args | 1001 B，含 `tb321fu-early-reset=2`；`gpu-metal=0 dpu-scanout=0 wifi=0 bt=0` |
| 门禁 | A2 live-FDT/ADT、B1/B2 early markers、prelinked Mach-O/fileset、auto-recovery contract：PASS |

ADT 使用已校验 live-FDT + 配对 CNTFRQ 19.2 MHz 投影；报告标记 `verified_hardware_projection=true`，投影 DRAM window 为 base `0x8c0000000`、size `0x240000000`。此为既有真机来源 capture 的主机侧投影，不代表本轮重新采集设备。

### 必须保留的限制

候选 manifest 明确写入 `device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false`。预链接器 `kernel.json` 仍报告 `runtime_qualified=false` 与 `loadable=false`；B3 的 `prelinked_kernel=PASS` 是文件结构/类型和 marker 检查，不可解释为 XNU 已被证明可在设备加载或运行。真机 S2/S3/S4 仍未验证。


## 6. 最新主机侧候选：早期入口诊断（2026-12-24，B3 run 51561158909）

本节取代第 5 节作为当前产物记录。它是**早期入口诊断镜像**，不是尝试进入 macOS 桌面的候选。

- B3 run：[`51561158909`](https://github.com/ainexur68/y700-macos/actions/runs/51561158909)，SUCCESS。
- Artifact：`tb321fu-b3-final-51561158909`，ID `17757153538`，保留 90 天。
- 组件来源：UEFI run `51560459278`；prelink run `51475435831`；Data seed run `50807925456`。组件缓存自动解析成功 run，并逐项验证 artifact、profile、来源 commit 与 SHA-256。

| 项 | 值 |
| --- | --- |
| 嵌入式 boot v4 候选 | 40,943,616 B |
| 候选 SHA-256 | `d80eae789b847669e143de874043ffc538d5350f47f42e9b9f0f516535378b0e` |
| ABL 96 MiB 缓冲余量 | 59,719,680 B |
| UEFI 输入 SHA-256 | `d23502d2fb4a72bc922e3784cc3c92407aaf4c2089109d8d14863f7211385f3c` |
| prelinked kernel SHA-256 | `d05095ff13fe7afa7ad5799644cb05425d762eb5eba7b337e3ace20aef31653f` |
| prelink report SHA-256 | `0b3557882027b1cba02301a4b1644f4a92014b2b505f0ec77584700cf0fe51db` |
| kernelcache SHA-256（与 upstream lock 一致） | `d1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9` |
| vendor_boot_b SHA-256 | `18346e0faaf1434568f3294be21d7334bc2149b052653326a5137addbee3d6df` |
| ADT SHA-256 | `3ddaff81b27b03752d11341e58387501adb6aedd2ba43e595be5c00c2b457fd9` |
| FAT payload SHA-256 | `618bc4aee612b91cacee0d1d00e5a2369cc9201c5af5174ea4bed9adfc224660` |
| boot args | 1001 B，包含 `tb321fu-early-reset=2` |
| 数据 ramdisk | `PackedRAMDisk`，逻辑 120 GiB、8 extents、21,635,232 B |
| 主机侧门禁 | A2 live-FDT/ADT、B1/B2 marker、prelinked Mach-O、kernel-report、B3 封装：PASS |

### 这个候选实际会做什么

`tb321fu-early-reset=2` 的源码语义是：XNU 到达 `kprint` 早期日志 marker 后，调用 PSCI `SYSTEM_RESET`。因此它**有意在 kprint 后重启，不会继续启动 launchd 或进入 macOS 桌面**。如果设备在到达 kprint 前挂起，这个检查点不会触发，仍需要现场人员处理；如果 PSCI SMC 返回，XNU 会进入非返回循环。它不是独立恢复硬件，也不是通用自动恢复通道。

这轮的目标仅是验证 UEFI/XNU 是否到达早期入口、ramoops 是否留下对应 marker，以及 PSCI reset 是否按预期工作。只有这一步有证据后，才制作移除该诊断 reset、尝试继续启动 macOS 的下一版候选。

### 证据边界

prelink report 明确记录：
- `mapping_complete=true`、无 missing imports、无 stubbed symbols；
- `missing_address_space=output collection`、`reference_sha256=null`；
- `runtime_qualified=false`、`loadable=false`。

所以该内核仍未获得真机运行资格。候选 manifest 仍标记 `device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false`。当前没有 S2/S3/S4 真机成功证据，也没有永久分区写入。


## 7. 当前 main 最新候选：诊断语义已写入 manifest（B3 run 51562344767）

- B3 run：[`51562344767`](https://github.com/ainexur68/y700-macos/actions/runs/51562344767)，SUCCESS。
- Artifact：`tb321fu-b3-final-51562344767`，ID `17758965821`，114,492,480 B，保留至 2027-03-24。
- Component-cache run：`51562287163`；它选择了 UEFI run `51560459278`、prelink run `51475435831`、Data seed run `50807925456`。
- 嵌入式 boot v4：40,943,616 B；SHA-256 `72f9a4943d9dc46c1c6c5eb529621cef2d71894dd94ed22375681fe93a0d2aee`。
- UEFI component SHA-256：`d23502d2fb4a72bc922e3784cc3c92407aaf4c2089109d8d14863f7211385f3c`。
- prelinked XNU SHA-256：`d05095ff13fe7afa7ad5799644cb05425d762eb5eba7b337e3ace20aef31653f`。
- Data seed SHA-256：`f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467`。
- FAT payload SHA-256：`d8272c4dd39986f99fca81ee82238d601e53508b54f965c81fe5b5520a837670`。
- ADT SHA-256：`f4a6f4826c5218d538ccee90001f79416c01de3865b7d5aad3508c155634fd06`。
- 96 MiB ABL buffer headroom：59,719,680 B。

本轮 manifest 已明确写入：
- `stage=b3-early-entry-diagnostic-candidate`
- `candidate_purpose=early-entry-diagnostic`
- `candidate_class=host-verified-early-entry-diagnostic-not-userspace-boot`
- `early_reset_checkpoint={boot_arg: tb321fu-early-reset=2, stage: immediately-after-kprint-marker, action: PSCI_SYSTEM_RESET, macos_userspace_boot_expected: false}`

因此本候选会在 XNU 到达 kprint marker 后请求 PSCI SYSTEM_RESET；若 SMC 返回，XNU 进入非返回循环；它不会继续启动 launchd 或 macOS 桌面。若在 kprint 前挂起，checkpoint 不会触发，仍需现场人员处理。

prelink report 仍标记 `mapping_complete=true`、无 missing/stubbed symbols，但 `missing_address_space=output collection`、`reference_sha256=null`、`runtime_qualified=false`、`loadable=false`。候选仍标记 `device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false`。它是主机侧验证通过的早期入口诊断候选，不是真机成功或 macOS userspace 启动证明。


## 8. 最新主机侧候选：PR #19 ADT 内存契约门禁后重建（B3 run 51574798665）

本节取代第 7 节作为当前产物记录。候选仍是**早期入口诊断镜像**，不是 macOS 桌面启动镜像。

- B3 run：[`51574798665`](https://github.com/ainexur68/y700-macos/actions/runs/51574798665)，SUCCESS。
- Component-cache run：`51574734251`，SUCCESS。
- Artifact：`tb321fu-b3-final-51574798665`，ID `17763567633`，114,494,246 B，保留至 2027-03-24。
- Artifact ZIP SHA-256：`d0ff17912800e4d30cff4536b87ee42f54d1eaa5828584c791293d9ffb187398`。
- 组件来源：UEFI run `51560459278`；prelink run `51475435831`；Data seed run `50807925456`。

| 项 | 值 |
| --- | --- |
| 嵌入式 boot v4 候选 | 40,943,616 B |
| 候选 SHA-256 | `7666d946b41c9a751db3909474a8c5f4711e01f74da46cc66e589f469a0d340d` |
| ABL 96 MiB 缓冲余量 | 59,719,680 B |
| UEFI component SHA-256 | `d23502d2fb4a72bc922e3784cc3c92407aaf4c2089109d8d14863f7211385f3c` |
| prelinked XNU SHA-256 | `d05095ff13fe7afa7ad5799644cb05425d762eb5eba7b337e3ace20aef31653f` |
| prelink report SHA-256 | `0b3557882027b1cba02301a4b1644f4a92014b2b505f0ec77584700cf0fe51db` |
| Data seed SHA-256 | `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467` |
| rebuilt vendor_boot_b SHA-256 | `eb16de9525b6e6da566c65d2b4f089c318376d7f3b270649026b98785cc76a80` |
| projected ADT SHA-256 | `3e97da85d8eaa2447631ca3adcb4581845b7c0b3264cda0af812f771f0905766` |
| FAT payload SHA-256 | `976e49347bc166cab539213f5d6c63b52f54969154b824c9bcd93b3e96709e60` |
| embedded payload SHA-256 | `cff19aa9d7c72854b12252a11d4a21afaf715fab92798269c5665bfd542648e5` |
| boot args | 1001 B，包含 `tb321fu-early-reset=2` |
| 门禁 | A2 live-FDT/ADT、B1/B2 XNU markers、prelinked Mach-O/fileset、early-reset checkpoint：PASS |

### 本次新纳入的 ADT 内存契约门禁

PR #19 的 ADT verifier 在本次 B3 构建中实际执行并通过。它在最终生成的 ADT 上校验：
- `dram-base=0x8c0000000`、`dram-size=0x240000000`（9 GiB 连续投影范围）；
- `darwinboot-memory-size=0x140000000`（5 GiB DarwinBoot owned window，不能与 DRAM envelope 混为一谈）；
- excluded/outside 表各 64 个 16-byte 槽位且生成时清零；
- outside-kept 与 board.toml 两个范围精确匹配；
- `random-seed` 恰为 256 B；
- `memory-map/PackedRAMDisk` 为 16 B handoff 项。

该候选使用的既有 live-FDT capture SHA-256 为 `92868e27549a5d6c1f0a2ae31641a7afb887b61a882763813fde9c1a8872bcd7`，配对 CNTFRQ 为 19.2 MHz。该 capture 的 parser summary 有 14 个 memory banks 和 14 个 dynamic reserved-memory 项；动态 reservation 的最终物理地址仍未解析。**这是旧 capture 的主机侧投影，不是平板本次重启后的新采集。**

### 诊断用途与证据边界

`tb321fu-early-reset=2` 仍表示 XNU 到达 `kprint` marker 后请求 PSCI SYSTEM_RESET；若 SMC 返回，XNU 进入非返回循环。该候选不会继续启动 launchd 或 macOS 桌面。

manifest 仍明确标记 `device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false`。prelink report 仍为 `runtime_qualified=false`、`loadable=false`。因此本次成功只证明新的 ADT 主机侧门禁、B3 封装和候选 manifest 均通过，不代表真机已启动 XNU。
