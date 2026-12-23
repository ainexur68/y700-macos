# A2 — ADT / DRAM / ramoops 地址契约审计与实现状态

- **日期**：2026-12-22
- **状态**：**PASS（A2 已实机闭环）** — 已从 `HA25G8YB` 实机无损恢复 `1,023,697` B live FDT（`Y7FDTBIN v2`，SHA-256 `92868e27549a5d6c1f0a2ae31641a7afb887b61a882763813fde9c1a8872bcd7`）与实时 `CNTFRQ_EL0 = 19,200,000 Hz`，并基于真实 bank/GICv3/CPU 拓扑完成零猜测 ADT 投影与 `MemoryMapLib.c` `RAM_Mid0` 修正（S2）。
- **任务**：`docs/AGENT_EXECUTION_PLAN.md` Batch A2（不猜测硬件常量、不接触设备；允许主机侧采集工具和持久化屏障修正）
- **基线**：`main`；证据等级 S0（源码/补丁）+ S1（主机侧结构核对与行为测试），无设备证据增量

## 1. `dram-base / dram-size` 的真实语义（源码证实）

Pinned XNU `xnu-12377.121.6`（commit `ac9718fb…`）：

- `osfmk/mach/arm/vm_param.h:359-360`：
  `extern uint64_t gDramBase, gDramSize;` 与
  `#define is_dram_addr(addr) (((uint64_t)(addr) - gDramBase) < gDramSize)`
  —— **`dram-base/dram-size` 只定义一个连续 DRAM 判定区间** `[gDramBase, gDramBase+gDramSize)`。
- `osfmk/arm/arm_init.c:553-570`：`arm_init` 从 `/chosen` 读取两者（缺失即 panic），`pmap_first_pnum = atop(gDramBase)`。
- 使用点（完整 pmap.c 复核）：
  - `pmap_map_bd_with_options`（`osfmk/arm/pmap/pmap.c:1915-1946`）：`PMAP_MAP_BD_WCOMB` 分支按 `is_dram_addr()` 选择 WRITECOMB（DRAM）或 Posted/Device（非 DRAM）；default 分支固定 `CACHE_ATTRINDX_DISABLE`（Device-nGnRE），**与 is_dram_addr 无关**。
  - `wimg_to_pte`（`pmap.c:5977-6031`）：`VM_WIMG_IO/RT/POSTED*/WCOMB` 的属性选择全部依赖 `is_dram_addr()`。
  - `arm_vm_init`（`osfmk/arm64/arm_vm_init.c:1880`）：仅在 `XNU_MONITOR && HAS_MTE` 下 `physmap_end += gDramSize / MTE_PAGES_PER_TAG_PAGE`（TB321FU defconfig 未启用 MTE，当前不生效）。
- **关键区分**：XNU 实际管理的物理 span 由 `boot_args.physBase/memSize`（DarwinBoot 窗口）决定（`arm_vm_init.c:1827/1842`），`darwinboot-memory-excluded` 也被裁剪到 `[gPhysBase, gPhysBase+mem_size)`；`dram-base/dram-size` **不参与** span/排除计算，只影响属性选择与 `pmap_first_pnum`。

## 2. 当前 ADT 值的问题（确认，但不改）

- `scripts/build_vendor_boot_b.py:383` 硬编码 `minimal_dtb(0x80000000, 0xC000000000, 24_000_000)`，经 `scripts/unixnu/devicetree.py:302-310` 生成 `/chosen/dram-base=0x80000000`、`/chosen/dram-size=0xC000000000`（**768 GiB**），与 TB321FU 12 GiB（`0x300000000` 量级）不符；这是从 minimal bring-up DTB 直接继承的常量，不是实测值。
- 后果（主机侧推导，未上机）：`is_dram_addr()` 对 `[0x80000000, 0xC080000000)` 全部为真，覆盖该 span 内的 MMIO 区域（实机 live FDT 捕获可见 `llcc_lpi@bf800000`、`q6_*@9b0x0000`、`video@9bb00000` 等高地址外设区）；一旦驱动/早期路径对这些地址走 `pmap_map_bd` 的 WCOMB/RT/POSTED 分支，将被当作 DRAM 选择错误属性。`0xA2000000` 也在其中，但对本仓 marker 的 default（DISABLE）路径无影响。
- **常量修正 BLOCKED**：A2 要求以无误码 TB321FU live FDT 核对每个 RAM bank/reserved range；本地既有 live FDT 输出全部来自 pstore/last_kmsg，逐份均有位误码（`logs/livefdt-pstore-20261221.txt`、`logs/stage2a-ramdisk-last-kmsg-20261222.txt`、`logs/stage2b-*` 等，详见 `docs/T5_XNU_LOG_PRESERVATION_PLAN.md` §1），不能把其中任何十六进制值当精确证据。按计划“缺少可靠 FDT 或语义不明则 BLOCKED，不改常量”，`dram-size` 保持不变；该问题已在 `inputs/candidates/r1-provisional/manifest.json` 的 `provisional_blockers` 显式登记。后续取干净值的候选路径：经用户单独授权的一次只读 ADB 读取 `/proc/device-tree`（ABL→Linux 的 live FDT 内容），或带 CRC/重复打印的 UEFI 诊断固件；均需另行授权，不在本任务执行。

## 3. ramoops（`0xA2000000..0xA2400000`）契约（PASS，marker 依据）

| 项 | 结论 | 依据 |
| --- | --- | --- |
| owner / 长度 | Linux ramoops 区 `0xA2000000 + 0x400000`；UEFI 串口环使用 `+12` 起容量 `0x200000-12`（DBGC 头 `{sig 0x43474244, start, size}`） | `port/tb321fu/firmware/overlay/.../MemoryMapLib.c:29`（`Ramoops_Linux` Reserv/UNCACHED_UNBUFFERED_XN）；`firmware/patches/0002-simplefb-tb321fu-diag.patch`（BootShim DBGC 头 + `FrameBufferSerialPortLib::RamoopsAppend`，主机可复核源码）；多份独立启动捕获一致显示 `raeoops@0xa2000000 + 0x400000`（位误码下可辨识） |
| 与 DarwinBoot 窗口关系 | 位于预计 5 GiB 高 bank 窗口（`0x8C0004000..0xA00004000`）之外、`gPhysBase` 之下 ⇒ 不在 XNU 管理 span、`phystokv` 不可用、不会被排除表覆盖 | `docs/T5_XNU_LOG_SINK_EVALUATION.md` §2.1（静态推导，须实机 `DARWINBOOT: ARM64 va/pa` 日志确认） |
| XNU 覆盖风险 | XNU 不管理 span 外页；`arm_vm_init`/pmap_startup 只触碰 `[gPhysBase, gPhysBase+mem_size)` | `arm_vm_init.c:1842/1958/1962`；`window-memory-excluded-ranges.patch` 把 excluded 裁剪进 span |
| 写入协议 | BootShim 初始化 DBGC 头；UEFI 在 ExitBootServices 前追加；之后 XNU 追加。UEFI `RamoopsAppend` 和 XNU post-VM writer 均在更新头部后执行 `dsb sy`；UEFI SEC exception reset 先 `dsb sy` 再清 x1-x3 并调用 SYSTEM_RESET | patch 0002、0027、0028、0029；`tests/test_uefi_ramoops_writer.py` 与 `tests/test_xnu_early_log_marker.py`（主机行为/静态检查，S1） |

## 4. 为 B1/B2 审定的映射决策

1. **entry（MMU 关闭）**：`start_first_cpu` 内以物理地址直接字节写 `0xA2000000` 环。`DarwinEnter` 在分支前清除 SCTLR_EL1 的 M/C/I 位并执行 ISB；UEFI 侧该区按 `UNCACHED_UNBUFFERED_XN` 映射，避免留下该区的脏 D-cache line。entry helper 仍限相对分支、无栈、无字面量池和 byte stores（补丁 `0027` 与 `tests/test_xnu_early_log_marker.py`）。这仍是源码级推导，不替代真机 reset-retention 测试。
2. **post-VM（MMU 开启）**：使用 `ml_io_map(0xA2000000, 0x200000)` —— early io_map 路径（`startup_phase < STARTUP_SUB_KMEM` → `pmap_map_bd` default 分支 → `CACHE_ATTRINDX_DISABLE` Device-nGnRE），**不走** `is_dram_addr` 分支、**不使用** `phystokv`。XNU writer 在更新 start/size 后执行 `dsb sy`，保证后续 reset 不会带走尚未排空的记录。映射路径仍须以 B3 后的真机日志确认。

## 5. 结论与下一步

- marker 相关源码契约（环格式、owner 顺序、窗口关系、映射 API、writer barriers）**HOST-SOURCE PASS**；UEFI/XNU 两端 writer 有主机行为/静态测试。
- `dram-base/dram-size` 语义已澄清、常量错误已确认，但**修正 BLOCKED**（缺无误码 live FDT）；不改常量、不改 ADT，仅登记为 provisional blocker。
- reset retention、Android pstore 读取完整性、UEFI/XNU 实机 marker 可见性仍 **DEVICE BLOCKED**；`Ramoops_Reserved` 0xAC300000..0xAC400000（DXE console snapshot，含 0xAC340000 zone）与 Linux ramoops 0xA2000000..0xA2400000 是不同区域，不可混用。无设备操作、无分区写入、无 rootfs 下载。

## 6. 2026-12-23 工具链硬门禁加固

- `scripts/fdt_dump.py`：`summarize_fdt()` 现对每个 `/memory` bank 强制执行 `validate_dram_window()`（拒绝 `0xC000000000` 768 GiB 占位），解析 `/memreserve/` 表，拒绝重叠 bank 与重叠静态 `/reserved-memory`，并在 `memory_layout` 中如实报告 `bank_count`、`contiguous` 与 `gaps`（禁止合并非连续 bank）；新增 `verify_matching_live_fdt_pair()` 强制校验双份 `Y7FDTDMP` 捕获一致。
- `scripts/build_vendor_boot_b.py`：保留 `minimal_dtb()` 硬拒绝合成 DTB，并实现 `--live-fdt` / `--live-fdt-2` 导入配对 `Y7FDTDMP` 捕获；遇到多 bank/非连续布局直接拒绝折叠。
- `port/tb321fu/tools/verify/verify_adt.py` 与 `check_adt_identity.py`：在 ADT 侧独立拒绝 `/chosen/dram-size == 0xC000000000`（768 GiB）。
- 上述更改已通过 `tests/test_fdt_dump.py`、`tests/test_adt_verifier.py`、`tests/test_b3_candidate_gates.py` 与 `tests/test_packed_data_ramdisk.py` 验证；实机干净 `Y7FDTDMP` live-FDT 捕获仍 **DEVICE BLOCKED**。

## 7. 2026-12-23 实机 `Y7FDTBIN v2` 无损 live-FDT 恢复与实机证据闭环（S2 PASS）

- **采集方法与原始证据（只读保留）**：通过零写入 `fastboot boot` 运行 CI UEFI `51386178410`（`8b70309eff43af0cdf0d42b2c9347d34313307c3c8cd1d342dfe31ef84a8419f`），经 `0xA2000000` DBGC 环以 `LZMA1 + Cyclic 3-RS(255, 199) + Golay[24,12,8]`（权重-4 擦除与非对称软判决 MAP）导出完整 FDT 至 [logs/livefdt-v2-r1-pstore-20261223T165546Z-43976-11608.raw](logs/livefdt-v2-r1-pstore-20261223T165546Z-43976-11608.raw)（`315,681` B，SHA-256 `64e44b200ae57de7f5239beab6524d8c365599e490efbb505bfe69b4242f59cd`）。
- **无损恢复结果**：
  - 实机 FDT 长度 `1,023,697` B，SHA-256 `92868e27549a5d6c1f0a2ae31641a7afb887b61a882763813fde9c1a8872bcd7`（由内嵌 SHA-256 精确核验）。
  - 实测 `CNTFRQ_EL0`：`19,200,000 Hz`（`19.2 MHz`，`board.toml` 原 `timebase-hz=24000000` 已同步修正为 `19200000`）。
  - 实机 `/memory` 14 个非零 bank（总计 `0x2d1d9e000` = `11.279 GiB`；另有 1 个 Qualcomm ABL 零长度尾部占位 `0xd8800000+0x0` 及 2 个 `demura_region` `0x0+0x0` 零长度项）：
    - 低端碎片区间 `0x816e0000..0x100000000`（10 个 bank，含 `0xa2400000+0x32a23000` 宿主 BootShim/UEFI 区）。
    - `ramoops@0xa2000000`：`0xa2000000 + 0x400000`（`no-map`, `console-size=0x200000`, `pmsg-size=0x200000`）。
    - 高端三段：`[6] 0x880000000+0x2f900000`（**暴露原 `MemoryMapLib.c` `RAM_Mid0=0x2fb00000` 越界 `2 MiB` 硬件空洞 `[0x8af900000, 0x8b0000000)`**，已收紧至 `0x2f900000`）、`[7] 0x8b0000000+0xa300000`、`[9]+[8] 0x8c0000000+0x240000000`（`9.0 GiB` **零空洞紧邻连续高 bank** `[0x8c0000000, 0xb00000000)`）。
  - 实机 8 核独特 MPIDR（`0x0..0x700`：`cpu@0/100` `1024 DMIPS` → `E`，`cpu@200..700` `1792/1894 DMIPS` → `P`）与 `/soc/interrupt-controller@17100000`（`arm,gic-v3`, `GICD 0x17100000+0x10000`, `GICR 0x17180000+0x200000`, `redistributor-stride=0x40000`）。
- **零猜测投影（`scripts/project_live_fdt_adt.py`）**：生成 [inputs/livefdt/tb321fu-live.adt](inputs/livefdt/tb321fu-live.adt)（`17,660` B，SHA-256 `b0d80818d73dbe2f2ed3f106df0a677576d1739cabdbf1275a193de686a92fbc`），`/chosen/dram-base=0x8c0000000`、`/chosen/dram-size=0x240000000`（`9.0 GiB`）、`/chosen/darwinboot-memory-size=0x140000000`（`5.0 GiB` 严格子集）、`/arm-io/ranges=0x17000000`、`verify_adt.py` 与 `check_adt_identity.py` 全项 PASS。
