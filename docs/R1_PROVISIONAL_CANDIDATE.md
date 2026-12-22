# R1 前置 A1：provisional `default="xnu"` 候选构建（主机侧）

- **日期**：2026-12-22
- **状态**：PASS（仅主机侧构建与校验）
- **任务**：`docs/AGENT_EXECUTION_PLAN.md` Batch A1（provisional XNU candidate）
- **基线**：`main` HEAD `bb591e3d42c84fbb1cad1796747fc61d9782e571`（工作树仅含未跟踪 `logs/`、`.workbuddy/`）；本任务提交为其后一个 commit（尚未 push）
- **证据等级**：S0（脚本/校验逻辑）+ S1（本地产物结构、FAT/TOML/ADT/seed/kernel 哈希、header、manifest、可复现性）；**无 S2–S5 设备证据**
- **设备操作**：none（未运行 `adb`/`fastboot`，未重启、未连接设备、未写入任何分区）

## 1. 结论

使用 T2 收紧后由 CI run `51007488053` 重建的新 UEFI（`2e5afcbe…95d8`）和现有 `stage1-gop-safe-packed` packed payload，重建了 `default="xnu"` 的 provisional 嵌入式候选。该候选：

- 采用保守 GOP 启动参数：`tb710fu-gop=1`、`gpu-metal=0`、`dpu-scanout=0`、`wifi=0`、`bt=0`、`tb710fu-root-partition=userdata`；`unixnu.toml` 的 `default = "xnu"`；
- payload FAT 为 86 MiB（`90,177,536` B），包含 `EFI/UniXNU/unixnu.toml`、`Payloads/kernel.macho`（LZMA）、`Payloads/kernel.macho.adt` 与 `Payloads/scratch-data.img`（`DBRDISK1` / `PackedRAMDisk` 契约）；
- 经构建器与本测试独立复核：FAT 列表/哈希、TOML 默认项与启动参数、`PackedRAMDisk` 属性、`DBRDISK1` seed（8 extents、逻辑 120 GiB、实际 21,635,232 B）、`kernel.macho`/ADT/seed 哈希、v4 boot header、ABL 96 MiB 临时启动缓冲余量均通过；
- **明确标记为 provisional 且不可上机**：`device_boot_allowed=false`，阻塞项为 A2（ADT `dram-base/dram-size` 语义、`0xA2000000` 与 5 GiB 窗口关系）、B1/B2（XNU entry marker 与 post-VM 日志）和 B3（最终候选重建）。

本次不下载 `userdata-root.img`，不执行任何设备命令；该产物不能作为 T7 测试卡输入。

## 2. 改动文件

| 文件 | 改动 |
| --- | --- |
| `scripts/build_boot_payload_candidate.py` | 默认 UEFI 切换为 `inputs/ci/uefi-51007488053/tb321fu-uefi-lzma-boot.img` 并 pin SHA-256 `2e5afcbe…95d8`（不匹配即拒绝）；默认输出目录改为 `inputs/candidates/r1-provisional`；`verify_payload()` 增加 `default = "xnu"`、保守 GOP 参数必须存在且禁止 `gpu-metal=1/dpu-scanout=2/wifi=5/bt=4`；manifest 增加 `candidate_class=provisional-host-verified-not-for-device`、`provisional=true`、`provisional_blockers`、`device_boot_allowed=false`、`boot_default`、`conservative_gop` |
| `tests/test_r1_provisional_candidate.py`（新增） | 主机侧 69 项断言：provisional 标记/阻断项、新 UEFI 与 kernel/ADT/seed/FAT 哈希、保守参数与 `default="xnu"`、FAT 列表、`PackedRAMDisk`/`DBRDISK1` 契约、embedded/ramdisk 候选 header 与尺寸/ABL 余量、`UNXNFAT1` 偏移/magic/hash（可用 TianoCompress 时独立解码回 `payload.fat`）、mtools 回读 TOML；本地产物缺失时 SKIP |
| `docs/R1_PROVISIONAL_CANDIDATE.md`（新增） | 本报告 |

未修改 `board.toml`、固件补丁、XNU/DarwinBoot 源码、UEFI 镜像与既有 `inputs/candidates/stage2-packed/` 历史产物。

## 3. 构建命令与产物

构建命令（WSL2，工具通过显式参数传入，不依赖脚本内固定路径）：

```bash
python3 scripts/build_boot_payload_candidate.py \
  --mtools-bin /tmp/mtools-root/usr/bin \
  --tiano /tmp/edk2-basetools/BaseTools/Source/C/bin/TianoCompress \
  --output-dir inputs/candidates/r1-provisional
```

（`inputs/` 被 `.gitignore` 排除，产物仅存本机。）

| 产物 | 字节 | SHA-256 |
| --- | ---: | --- |
| `inputs/candidates/r1-provisional/payload.fat` | 90,177,536 | `7bbf534b9b1b8bd2ecd85633ea44992feca9d9376b897110747cea79486a80d3` |
| `inputs/candidates/r1-provisional/tb321fu-boot-v4-embedded-payload.img`（**provisional，不可上机**） | 40,943,616 | `50afc8f5ca7ad7a72c6effc1522df3a3956a4da2c60bccb8ac17afc5ce68d76a` |
| `inputs/candidates/r1-provisional/tb321fu-boot-v4-payload-ramdisk.img`（历史失败路径，仅留对照） | 93,331,456 | `c144f280656b49526ea254c488cd9ef47639106da1771855acdbde1589231441` |
| `inputs/candidates/r1-provisional/manifest.json` | — | `83ad9660e05c3bf4001fd37022cca2cb5f7d476255243ee13d09c7045a6b5396` |

关键输入与 manifest 绑定：

| 项 | 值 |
| --- | --- |
| UEFI boot image | `inputs/ci/uefi-51007488053/tb321fu-uefi-lzma-boot.img`，3,153,920 B，SHA-256 `2e5afcbe471ef29e0591cf2bd80f1973db150cedb9be4e7e5496babc4b5095d8`，`kernel_size=3,146,384` |
| packed vendor_boot_b | `inputs/vendor_boot_b/stage1-gop-safe-packed/vendor_boot_b.img`，100,663,296 B，SHA-256 `28537f5808547c0df873b4cc9608e1fc9b63544936216cc0ced9e89de2eb7e64` |
| `kernel.macho` | 143,278,080 B，SHA-256 `6f9a3a85775e5f6e93321ac1696414154cbd0eac00b223f9b9b79973ee6b3a27` |
| `kernel.macho.adt` | 17,308 B，SHA-256 `97fdaf1cf3948909670463a82da9e39a7770ad8a5b32f43db625fff0998c5279` |
| `data.dbr` seed | 21,635,232 B，SHA-256 `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467` |
| boot args | 979 B，`gpu-metal=0 dpu-scanout=0 wifi=0 bt=0`（保守 GOP） |
| data ramdisk | `PackedRAMDisk`，逻辑 `0x1E00000000`（120 GiB），8 extents，21,635,232 B |

embedded 候选布局（manifest `embed_candidate`）：`bytes=40,943,616`，`headroom_to_96mib=59,719,680`，`header_version=4`，`ramdisk_size=0`，`shim_bytes=656`，`payload_offset_in_kernel=3,146,384`，`payload_bytes=37,789,696`，`payload_sha256=27b335b8…3ed5`，`packed_unxnfat1_bytes=37,788,408`，`packed_unxnfat1_sha256=530f4eae…ed5`，`arm64_image_size=40,936,080`，mailbox `0xa70ff000` / magic `0x314b44524e584e55` / copy base `0xac400000`。

构建工具记录：Python 3.12.3（Linux/WSL2 6.6.87.2），mtools 4.0.43（`4c8364b8…`），TianoCompress 0.1（`37ed593e…`）。

## 4. 验证命令与结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 候选构建（含内部校验） | 见 §3 | 退出码 0；`payload_checks: PASS`；`boot_args_bytes: 979` |
| 新增 A1 主机测试 | `TB321FU_MTOOLS_BIN=… TB321FU_TIANO_COMPRESS=… python3 tests/test_r1_provisional_candidate.py` | 退出码 0，`PASS: 69 R1 provisional candidate checks`（无 SKIP） |
| 重建可复现性 | 同命令输出到临时目录后逐文件 `sha256sum` 对比 | `payload.fat`、embedded、ramdisk 三个文件哈希全部一致 |
| 既有边界测试 | `python3 tests/test_mailbox_bounds.py` | `PASS: 57 mailbox boundary checks` |
| 既有 packed 契约测试 | `python3 tests/test_packed_data_ramdisk.py` | `PASS: 226 packed data ramdisk checks`（DarwinBoot C 解析器组因未设 `TB321FU_DARWINBOOT_DIR` 跳过） |
| 既有构建测试 | `env -u TB321FU_MTOOLS_BIN -u TB321FU_TIANO_COMPRESS python3 tests/test_builder_reproducibility.py` | `PASS: 112 builder reproducibility checks` |
| 采集脚本测试 | `bash tests/test_capture_pstore_after_boot.sh` | `PASS: 101 checks` |

**未运行**：CI（本次仅本地主机侧构建；未 push）、未下载 rootfs、未运行任何 `adb`/`fastboot`/设备探测/重启或分区写入。

## 5. Provisional 阻断项与残余风险

1. **A2 未完成（ADT/DRAM/ramoops 契约）**：现有 ADT `/chosen` 仍为 `dram-base=0x80000000`、`dram-size=0xC000000000`（768 GiB），与 TB321FU 12 GiB RAM banks 未对齐；`0xA2000000` 预计位于高 bank 5 GiB DarwinBoot 窗口之外（低约 32.47 GiB），`phystokv` 不可假定可用。该候选**不得**据此修改常量或上机。
2. **B1/B2 未实现**：XNU `start_first_cpu` entry marker 与 post-VM 最小日志尚未实现，当前没有可回收的 XNU entry/early-init 证据通道。
3. **B3 未执行**：最终 `default="xnu"` 候选必须在 A2/A3/B1/B2 PASS 后用同一新 UEFI 重新构建，并重新绑定 manifest。
4. **历史脚本仍指旧 UEFI**：`build_embed_probe_candidate.py` / `build_embed_hold_candidate.py` 仍 pin 阶段 2B 的 `uefi-50984400316` 与 `stage2-packed`（本次未改，仅作历史诊断基线）；最终候选构建前应统一到新 UEFI。
5. **设备证据边界不变**：最高实机证据仍为阶段 2B 的 `device-UEFI-verified`（payload/启动项层）；无 DarwinBoot 执行、XNU entry 或 early-init 证据。

## 6. 下一步

唯一最小后续任务：**A2 — ADT / DRAM / ramoops 地址契约审计**（只读优先，主机侧），在取得无误码 TB321FU live FDT 或明确语义前保持 `BLOCKED`，不改常量、不实现 logger、不接触设备。A2 PASS 后才进入 B1。
