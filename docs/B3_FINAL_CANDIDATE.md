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
