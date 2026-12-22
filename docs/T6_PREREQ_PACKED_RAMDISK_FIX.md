# T4 前置主机修复：Data seed ADT `RAMDisk` → `PackedRAMDisk`

**日期**：2026-12-22（本地提交，未 push）
**范围**：仅主机侧配置/生成器/校验/产物；未连接设备、未执行 `adb`/`fastboot`、未写任何分区、**未改启动参数**。
**证据等级**：代码与生成器实现 S0；主机测试与产物哈希/回读 S1；无 S2/S3/S4/S5 设备证据增量。

## 1. 结论

`PASS（主机侧）`。根因已定位为板级配置缺失：

- 修复前 `port/tb321fu/board.toml` 的 `[payload.adt]` 没有 `packed_data_ramdisk = true`；
- `upstream/UniXNU/scripts/unixnu/devicetree.py` 通过
  `mappings = [('PackedRAMDisk' if options.get('packed_data_ramdisk') else 'RAMDisk', bytes(16))] if data else []`
  生成 `/chosen/memory-map` 属性，因此旧 payload 只声明 `RAMDisk`；
- 按 pinned DarwinBoot `5243c68e…` 的 `AdtNode()`/`Boot()` 语义（见
  [docs/T4_DARWINBOOT_EXECUTION_AUDIT.md](T4_DARWINBOOT_EXECUTION_AUDIT.md) §5）：
  `RAMDisk` 使 `KeepPacked = FALSE`，`RamdiskBytes` 取 `RamdiskExpandedSize`；而
  `scratch-data.img` 是 `DBRDISK1` 稀疏容器，逻辑大小 120 GiB（`0x1E00000000`，8 个 extent，实际 21,635,232 B），
  稠密展开无法装入 `darwinboot-memory-size = 0x140000000`（5 GiB）窗口，会在 `AllocateSpan`/`used`
  检查处以 `DARWINBOOT: boot refused` 失败，到不了 `DarwinEnter`/XNU。只有 `PackedRAMDisk` 才把
  `KeepPacked` 置为 `TRUE`，仅按压缩输入大小分配并交给原生稀疏块驱动按需展开。

本次修复后，重建的 ADT 在 `/chosen/memory-map` 下**只**声明一个 16 字节全零的 `PackedRAMDisk` 属性；
生成器与候选校验器均对 `RAMDisk`、重复属性、非零/长度不符属性及非 `DBRDISK1` seed 做 fail-closed 拒绝。

## 2. 改动文件

| 文件 | 改动 |
| --- | --- |
| `port/tb321fu/board.toml` | `[payload.adt]` 新增 `packed_data_ramdisk = true`（附注释说明 120 GiB sparse seed 与 5 GiB 窗口） |
| `scripts/payload_checks.py`（新增，7,306 B） | 纯主机校验模块：平铺 ADT 解析（`/chosen/memory-map`）、按 `PackedRamdisk.h` 规则校验 `DBRDISK1` 头部/extent、`verify_data_ramdisk(adt, seed)` 契约检查 |
| `scripts/build_vendor_boot_b.py` | 生成 ADT 后调用 `payload_checks.verify_data_ramdisk(adt, seed)`，失败即拒绝构建；`vendor_boot_b.json` 增加 `adt.data_ramdisk` 摘要 |
| `scripts/build_boot_payload_candidate.py` | `verify_payload()` 对 payload FAT 内 ADT 与 seed 执行同一契约检查，失败输出 `REFUSED`；`manifest.json` 增加 `payload.data_ramdisk`；更新 `ADT_SHA256` 与默认输入/输出路径到新 packed 产物；默认 UEFI 对齐 `inputs/ci/uefi-50984400316/tb321fu-uefi-lzma-boot.img` |
| `scripts/build_embed_hold_candidate.py` / `scripts/build_embed_probe_candidate.py` | 默认输入/输出目录切到 `inputs/candidates/stage2-packed` |
| `tests/test_packed_data_ramdisk.py`（新增，29,667 B） | 主机断言 236 项（含可选 pinned DarwinBoot C 解析器交叉校验） |
| `tests/test_builder_reproducibility.py` | 集成基线路径更新到 `inputs/candidates/stage2-packed/` |

旧 `inputs/vendor_boot_b/stage1-gop-safe/` 与 `inputs/candidates/`（阶段 2B/2C 证据）保持不动；新产物写入独立目录。

## 3. 重建产物（本机，`inputs/` 为 gitignored 本地产物）

### 3.1 `inputs/vendor_boot_b/stage1-gop-safe-packed/`

| 文件 | 字节 | SHA-256 |
| --- | --- | --- |
| `vendor_boot_b.img` | 100,663,296 | `28537f5808547c0df873b4cc9608e1fc9b63544936216cc0ced9e89de2eb7e64` |
| `kernel.macho.adt` | 17,308 | `97fdaf1cf3948909670463a82da9e39a7770ad8a5b32f43db625fff0998c5279` |
| `vendor_boot_b.json` | 3,906 | `ba3b54d44318cfb2e0bdc8f938d11a4ccc97b189ca09410f6370a92e2019cb86` |

生成命令（工具经 `--mtools-bin` 显式指定，不依赖脚本内置 `/tmp`）：

```bash
python3 scripts/build_vendor_boot_b.py \
  --stock backups/TB321FU-ZUXOS-1.5.10.184/partitions/vendor_boot_b.img \
  --kernel inputs/ci/prelink-50815881824/kernel/kernel.macho \
  --data-seed inputs/ci/seed-50807925456/data.dbr \
  --extra-args "gpu-metal=0 dpu-scanout=0 wifi=0 bt=0" \
  --output inputs/vendor_boot_b/stage1-gop-safe-packed \
  --mtools-bin /tmp/mtools-root/usr/bin
```

`--extra-args` 仅用于保持与旧 `stage1-gop-safe/vendor_boot_b.json` **逐字节相同**的保守 boot args
（当前 `board.toml` 的 `kernel_args` 已演进为阶段 3 的 `gpu-metal=1`/`dpu-scanout=2`，本次未改 `board.toml` 的该段）。
`vendor_boot_b.json` 关键字段：

```json
"adt": {
  "bytes": 17308,
  "sha256": "97fdaf1cf3948909670463a82da9e39a7770ad8a5b32f43db625fff0998c5279",
  "unique_chip_id": "0xa85f1ebf",
  "data_ramdisk": {"property": "PackedRAMDisk", "logical_bytes": 128849018880, "extents": 8, "bytes": 21635232}
}
```

### 3.2 `inputs/candidates/stage2-packed/`（使用 `uefi-50984400316`，`8c2c283a…7f47`）

| 文件 | 字节 | SHA-256 |
| --- | --- | --- |
| `payload.fat` | 90,177,536 | `7bbf534b9b1b8bd2ecd85633ea44992feca9d9376b897110747cea79486a80d3` |
| `payload-hold.fat` | 90,177,536 | `5bb93f41fe9564c330ef9687edd4883aeccc5a56939c408d776915cd57acf693` |
| `tb321fu-boot-v4-payload-ramdisk.img` | 93,331,456 | `a6afb42462b5bfa936e6cf52a58e1ecd0ccdd408923e0b50c465a6b9ff044e4a` |
| `tb321fu-boot-v4-embedded-payload.img`（`default="xnu"`） | 40,943,616 | `8f7929b25e4f2cc8e5b8a339427c91b860bf268bddbc4ffd128254b83e15f1a6` |
| `tb321fu-boot-v4-embedded-payload-hold.img`（`default="reset"`） | 40,943,616 | `d893ecd29117c9a040f627970c40fb202ced119d4ba8d2e252b3c4b386e21325` |
| `tb321fu-boot-v4-embedded-payload-probe.img`（1 MiB 零 FAT） | 3,158,016 | `c226080cdb17affca500e7877041d7cac0c3aae2768fdc0b36ea5c4be5c06ad6` |
| `manifest.json` | 7,219 | `e0bd65026f982c071fce4cc25e51cce0fc232318852966848ea5bf35460f9712` |
| `embed-hold-manifest.json` | 4,227 | `228ee3c20c8f5342930df44f0dab2693de10e9a75c07201507d87cea005a35b2` |
| `embed-probe-manifest.json` | 2,100 | `212aa2ca43ed6c6f4850719ae76d258bf0fe4eca01a4650b5a0aa3b33958a7eb` |

- `manifest.json` 中 `payload.data_ramdisk = {"property":"PackedRAMDisk","logical_bytes":128849018880,"extents":8,"bytes":21635232}`，
  `payload.boot_args` 与旧 `inputs/candidates/manifest.json` **完全一致**（979 B），
  `kernel_lzma_sha256`（`2ff466e6…`）、`data_seed_sha256`（`f00cb9e6…`）保持不变。
- 探针候选与旧 `stage1` 构建的探针字节一致（`c226080c…`），符合“探针不依赖 payload”的预期。
- 这些新候选**尚未做任何设备测试**；阶段 2C 已实测的旧 hold/probe 产物仍保留在 `inputs/candidates/`。

## 4. 新旧 ADT 差异审计

旧 ADT `54ff9311…` 与新 ADT `97fdaf1c…` 均为 17,308 B，节点路径集合完全一致。逐属性比对结果：

- **唯一的结构差异**：`/chosen/memory-map` 由 `RAMDisk = zero16` 变为 `PackedRAMDisk = zero16`（无其他增删属性）。
- **唯一的值差异**：`/chosen/random-seed`（256 B）重新生成——来自 `devicetree.generate()` 的 `os.urandom(256)`，属于设计行为；
- 其余全部节点/属性（`dram-base`/`dram-size`/`unique-chip-id`/`chip-id`/`darwinboot-memory-size`/排除表/`root-matching`/`product`/`defaults` 等）逐字节相同；
- `boot_args`、`kernel_lzma`、`scratch-data.img` 读回字节与旧 `stage1-gop-safe` 完全相同。

## 5. 窗口算术（源码推导，主机断言）

- `darwinboot-memory-size = 0x140000000` = 5,368,709,120 B（5 GiB）。
- `DARWIN_WINDOW_RESERVE(5 GiB) = max(5 GiB/64, 32 MiB) = 83,886,080 B`（80 MiB）；
  `BLOCK_SIZE = 2 MiB`。
- 稠密路径（`KeepPacked=FALSE`）：`RamdiskBytes = ALIGN(0x1E00000000, 4096)` = 128,849,018,880 B（120 GiB）> 窗口，必然失败。
- packed 路径：`RamdiskBytes = ALIGN(21,635,232, 4096) = 21,639,168 B`；保守上界
  `BLOCK_SIZE + 143,278,080（raw kernel 文件大小，上界 Kernel.End-Kernel.Base）+ 21,639,168 + 17,308（ADT）+ 83,886,080（reserve）`
  = `250,917,788 B`（约 239 MiB）< 5 GiB 窗口，余量充足。

## 6. 验证命令与结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 语法编译 | `python3 -m py_compile scripts/payload_checks.py scripts/build_vendor_boot_b.py scripts/build_boot_payload_candidate.py scripts/build_embed_probe_candidate.py scripts/build_embed_hold_candidate.py tests/test_packed_data_ramdisk.py tests/test_builder_reproducibility.py` | 退出码 0 |
| 新增契约测试 | `python3 tests/test_packed_data_ramdisk.py` | `PASS: 226 packed data ramdisk checks`（未设 `TB321FU_DARWINBOOT_DIR` 时跳过 C 解析器组） |
| 新增契约测试（生产解析器） | `TB321FU_DARWINBOOT_DIR=/tmp/t4-darwinboot python3 tests/test_packed_data_ramdisk.py` | `PASS: 236 packed data ramdisk checks` |
| T1 回归 | `bash tests/test_capture_pstore_after_boot.sh` | `PASS: 101 checks` |
| T2 回归 | `python3 tests/test_mailbox_bounds.py` | `PASS: 57 mailbox boundary checks` |
| T3 回归 | `python3 tests/test_builder_reproducibility.py` | `PASS: 112 builder reproducibility checks` |
| 板级校验 | `python3 port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Tools/check-board.py` | `result: PASS, memory_regions: 50` |
| ADT 身份 | `python3 port/tb321fu/tools/check_adt_identity.py --adt inputs/vendor_boot_b/stage1-gop-safe-packed/kernel.macho.adt` | `All ADT identity checks passed.` |

新增测试覆盖：

1. `board.toml` 的 `[payload.adt].packed_data_ramdisk is True`；两个生成器脚本/校验器包含 fail-closed 契约调用。
2. 合成 ADT 单元：接受单一 zero16 `PackedRAMDisk` + 合法 `DBRDISK1`；拒绝 `RAMDisk` 单独/并存、
   `PackedRAMDisk` 重复/非零/长度不符、缺失或重复 `/chosen`、缺失/重复 `memory-map`、尾随/截断字节、
   未终止属性名、`PackedRAMDisk` + 稠密 seed。
3. `DBRDISK1` 校验：合法多 extent 通过；拒绝短头、坏 version/page、零/非对齐/超限 logical、
   count 越界、零长 extent、非对齐 offset/length、越界/重叠 extent、未覆盖 payload 的尾随字节等 16 类畸形输入；
   对真实 seed 断言 logical = 120 GiB、extents = 8、bytes = 21,635,232。
4. 生成器：用 `merged_config(board.toml)` + `minimal_dtb` 调用 `devicetree.generate(data=True)` 输出
   `PackedRAMDisk`；把 `packed_data_ramdisk` 改为 `False` 的负向对照输出 `RAMDisk` 且被契约检查拒绝；
   `data=False` 不生成任何 memory-map 属性。
5. 真实产物：新 ADT 哈希与 `build_boot_payload_candidate.ADT_SHA256` 一致；新旧 ADT 差分仅
   `memory-map` 属性名与 `random-seed`；`boot_args`/kernel/seed 与基线一致；manifest 各哈希与产物文件一致。
6. 可选生产 C 校验（需 `TB321FU_DARWINBOOT_DIR` 指向 pinned DarwinBoot 检出与 C 编译器）：
   直接编译 `DarwinBoot.c` 的 `AdtNode` 与 `PackedRamdisk.h` 的 `RamdiskLayout`，确认新 ADT
   `KeepPacked = TRUE`、旧 ADT `KeepPacked = FALSE`、`RAMDisk`+`PackedRAMDisk` 并存被拒；
   真实 seed 经生产 `RamdiskLayout` 得到 `expanded = 0x1E00000000`、`packed = 1`。

## 7. 残余风险与未覆盖项

1. **未重建 UEFI**：新候选仍搭配 `uefi-50984400316`（T2 收紧 `0006` consumer 之前的镜像，SHA `8c2c283a…`）。
   T6 前必须用 T2 后的 `0006` 重建 UEFI 并核对 `ci_firmware.py check-patches`；本次不修改固件、不运行 CI。
2. **未做任何设备测试**：无 `fastboot boot`、无 `default="xnu"` 运行、无 DarwinBoot/XNU 实机证据增量；
   T6/T7 仍处于门禁之外。T5 指出的 XNU 早期日志落点缺口（`0xA2000000` 无 `ExitBootServices` 后写入者、
   CDC 未在 TB321FU 枚举）**依然存在且未在本任务处理**。
3. **`random-seed` 非确定性**：`upstream/UniXNU` 的 `devicetree.generate()` 使用 `os.urandom(256)`；
   重建会改变 `random-seed` 与 ADT 整体哈希（本次新旧 ADT 均 17,308 B，差异已逐属性审计）。
4. **`board.toml` 启动参数与保守基线不同步**：当前 `kernel_args` 含阶段 3 参数（`gpu-metal=1`、`dpu-scanout=2`），
   本次重建用 `--extra-args` 显式恢复旧 `stage1-gop-safe` 的 `gpu-metal=0 dpu-scanout=0 wifi=0 bt=0`，
   未修改 `board.toml` 的启动参数；后续如用默认参数重建 `vendor_boot_b`，将得到阶段 3 参数而非保守基线，
   需按测试目的显式选择。
5. **`Boot()` 端到端仍未主机仿真**：已用生产 `AdtNode` + `RamdiskLayout` + 窗口算术覆盖本阻塞的关键判定，
   但 DarwinBoot 的 `AllocateSpan`/固件内存图路径仍需实机验证。
6. **`inputs/` 产物未入 Git**：新产物为 gitignored 本地产物；文档与 manifest 记录哈希供复核，脚本保留重建命令。
7. **T2 残余风险仍在**：BootShim producer 的 stale mailbox / 仅校验最后表项 / 未校验 `image_size` 未在本任务修改。

## 8. 下一步（单一最小任务）

用 T2 收紧后的 `0006` 补丁重建 UEFI（云端/主机侧）并核对补丁序列与产物哈希；仍不执行设备测试。
之后按 T5 结论继续评估 XNU 早期日志落点方案，T6/T7 保持门禁之外。
