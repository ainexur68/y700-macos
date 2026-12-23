# PLATFORM_MEMORY_MAP — TB321FU / SM8650-AB 物理内存图谱与专项核查

- **Task ID**: `RESEARCH-PLATFORM-001`
- **Target Device**: Lenovo Legion Y700 Gen 3 (`TB321FU` / `TB321FU_PRC`), SoC `SM8650-AB` (`12 GiB` LPDDR5X)
- **Baseline Commit**: `1fc04896463539e87fc249e60ffe4a75fb4858b8` (`research/platform-001`)
- **Rule**: 严格区分 **TB321FU 已实证/代码声明区间**、**继承自 TB710FU 8 GiB 的参考保留区** 与 **12 GiB 高端未验证银行区间**；严禁未经实机洁净 FDT 证据擅自将内存改为 12 GiB 连续区。

---

## 1. 全地址空间分区总表（MMIO / 低区 DDR / 保留区 / 临时 5 GiB 窗口）

### 1.1 SoC MMIO 与平台寄存器窗口（`< 0x80000000` 及 `0x100000000..0x87FFFFFFF` 空洞）

| 物理起始地址 | 大小 | 结束地址 (不含) | 区域名称 | Owner & 生命周期 | 预期/声明属性 | 来源与证据等级 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `0x01000000` | `0x01000000` (16 MiB) | `0x02000000` | 当前 ADT `/arm-io/ranges` 窗口 | **错误占位** (`build_vendor_boot_b.py` `minimal_dtb`)；未覆盖 GIC `0x17000000` 等外设 | Device-nGnRE | `CONFIRMED` (`kernel.macho.adt` dump; `verify_adt.py` FAIL) |
| `0x03DA0000` | `0x00040000` (256 KiB) | `0x03DE0000` | GPU SMMU (`apps/gfx_smmu`) | XNU Adreno/GMU 驱动；LPAE 页表管理 | Device-nGnRE | `SUPPORTED` (`Tb710fuA750Driver.cpp`, `ArmSmmu4K`) |
| `0x0A600000` | 视控制器子域 | — | `usb_1` (DWC3 Synopsys USB3) | ABL -> UEFI -> XNU `Tb710fuUsbCdc` / `Tb710fuOtg`（双 C 口通过 `tlmm 58`/`29` 复用） | Device-nGnRE | `CONFIRMED` (`sm8650-lenovo-tb321fu.dts`, `CdcHardware.h`) |
| `0x15000000` | `0x00100000` (1 MiB) | `0x15100000` | Apps SMMU (`arm,mmu-500`) | TZ/QHEE 预配置 `USFCFG=1`；UEFI/XNU 共享上下文 Bank (UFS Top CB / USB Bottom CB / DPU) | Device-nGnRE | `SUPPORTED` (`AppsSmmu.h`, `CdcHardware.h`, `ShengUfsPort`) |
| `0x17100000` | `0x00010000` (64 KiB) | `0x17110000` | GICv3 Distributor (`GICD`) | EL3/TZ -> UEFI `ArmGicDxe` -> XNU `AppleInterruptController` (`build-tb710fu-armcpu.py`) | Device-nGnRE | `SUPPORTED` (`sm8650-lenovo-tb321fu.dts`, `verify_adt.py`) |
| `0x17180000` | `0x00200000` (2 MiB) | `0x17380000` | GICv3 Redistributor (`GICR`, stride `0x40000`) | 8 核每核 `0x40000` (含 LPI/RD_base/SGI_base) | Device-nGnRE | `SUPPORTED` (`sm8650-lenovo-tb321fu.dts`, `build-tb710fu-armcpu.py`) |
| `0x100000000` | `~30 GiB` | `0x880000000` | **SoC 高地址 MMIO / PCIe ECAM 空洞** | **非 DDR RAM！** 禁止任何连续 RAM 假设跨越此区间 | Non-DRAM / Hole | `CONFIRMED` (ARM64/SM8650 物理地址分布与 `MemoryMapLib.c`) |

### 1.2 DDR 关键资源、保留区与 XNU 5 GiB 临时窗口

| 物理起始地址 | 大小 | 结束地址 (不含) | 区域名称 | Owner & 生命周期 | UEFI 属性 / XNU 属性 | 来源与证据等级 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `0x80000000` .. `<0x880000000` | 分散 Bank & 50 项 carveout | `0xA2000000` 前 | `RAM_Low0..3` 及高通固件/TZ/AOP/Modem 保留区 | **继承自 TB710FU 8 GiB `MemoryMapLib.c`**（共 50 项，经 `check-board.py` 校验无重叠）；包含 SoC QUP/RPMh/Subsystems carveouts | 按 `MemoryMapLib.c` 分为 `Conv` / `Reserv` (`WRITE_BACK_XN` / `UC`) | `SUPPORTED` (继承 TB710FU，`TB321FU` 实机分区边界待洁净 FDT 核验) |
| `0xA2000000` | `0x00400000` (4 MiB) | `0xA2400000` | **`Ramoops_Linux`** (含 `+0..0x200000` `DBGC` ring) | BootShim 初始化头 -> UEFI `FrameBufferSerialPortLib` 镜像日志 -> XNU `0027` (MMU-off PA) / `0028` (`ml_io_map`) -> Android `pstore` 回收 | UEFI: `UNCACHED_UNBUFFERED_XN`; XNU `0027`: Device-nGnRnE; XNU `0028`: Device-nGnRE | `CONFIRMED` (`MemoryMapLib.c`, `0002-simplefb`, `0027`, `0028`, `T5_XNU_LOG_SINK_EVALUATION.md`) |
| `0xA6100000` | `0x00F00000` (15 MiB) | `0xA7000000` | `DBI_Dump` | QCOM 调试转储区；配置在 `board.toml` `owned_memory_outside_reserved` 中（注意与 `0028`/XNU 窗口采纳规则关系） | `owned_memory_outside_reserved` | `CONFIRMED` (`port/tb321fu/board.toml`, `MemoryMapLib.c`) |
| `0xA70FF000` | `0x00001000` (4 KiB) | `0xA7100000` | **`UNXNRDK1` Mailbox** | BootShim 写入 -> `UniXNURamDiskDxe` 消费定位 `0xAC400000` 载荷 | UEFI Reserved / Data | `CONFIRMED` (`0006-unixnu-ramdisk-embedded-payload-mailbox.patch`, `T2_MAILBOX_PROTOCOL_AUDIT.md`) |
| `0xA7100000` | `0x00300000` (3 MiB, `3145728` B) | `0xA7400000` | **UEFI FD (`SILICIUM_UEFI.fd`)** | BootShim 重定位目标 -> SEC/DXE 代码驻留区；`ExitBootServices` 后随 BootServices 回收或保留视映射定 | `WRITE_BACK` (Boot code/data) | `CONFIRMED` (`tb321fu-uefi-lzma-boot.json`, `0002-simplefb`) |
| `0xAC300000` | `0x00100000` (1 MiB) | `0xAC400000` | **`Ramoops_Reserved`** | 旧/原生内核 ramoops 保留；`Tb321fuRamoopsDxe` 从 `0xAC340000` (`+0x40000`) 读取上一次崩溃快照并生成 OneSend QR | UEFI: `WRITE_BACK_XN` | `CONFIRMED` (`MemoryMapLib.c`, `Tb321fuRamoopsDxe.c`) |
| `0xAC400000` | `0x04000000` (64 MiB 窗口) | `0xB0400000` | **`UNXNFAT1` Packed Payload Window** | BootShim 将 boot 尾部载荷复制至此；包含 `UniXNU` / `kernel.macho` / `PackedRAMDisk` 等（候选 `r1-auto` 镜像约 40.98 MiB） | BootServices / LoaderData | `CONFIRMED` (`0006`, `T2_MAILBOX_PROTOCOL_AUDIT.md`, `r1-auto/manifest.json`) |
| `0xD0000000` | `0x00010000` (64 KiB) | `0xD0010000` | `owned_memory_outside_reserved` 项 2 | 在 `board.toml` `[payload.adt]` 声明允许在常规保留区外采纳的内存 | `owned_memory_outside_reserved` | `CONFIRMED` (`port/tb321fu/board.toml`) |
| `0xD4E23000` | `0x002DD000` | `0xD5100000` | `hwfence_shbuf` | 高通硬件围栏共享缓冲区（紧邻 `Display_Reserved` 下界） | Reserved / Shared | `SUPPORTED` (`sm8650-lenovo-tb321fu.dts`) |
| `0xD5100000` | `0x02B00000` (43 MiB) | `0xD7C00000` | **`Display_Reserved` / `splash_region`** | ABL splash -> UEFI `SimpleFbDxe` -> `DarwinEnter` (`0004`) -> XNU `0029` / `gpu-abi/0002` / DPU 扫描输出 | UEFI: `MEM_RES/WRITE_THROUGH_XN`; XNU `gpu-abi/0002`: `WRITECOMB | SH_OUTER_MEMORY` (Normal-NC) | `CONFIRMED` (`MemoryMapLib.c`, `sm8650-lenovo-tb321fu.dts:1250`, `gpu-abi/0002`) |
| ↳ `0xD5100000` | `0x00FA0000` (15.625 MiB) | `0xD60A0000` | ↳ **GOP Framebuffer (`1600×2560×4`)** | 位于 `Display_Reserved` 内前 `16,384,000` B | 同上 | `CONFIRMED` (`logs/uefi-lzma-last-kmsg-20261221.clean.txt:2757,2946`) |
| ↳ `0xD5100000` | `0x000FA000` (1000 KiB) | `0xD51FA000` | ↳↳ `DarwinEnter` `0004` 顶部条带 (第 0..159 行) | 绿/橙/黄/青/白诊断带（实机 `r1-diag` 验证到达白条） | MMU Off (`Device-nGnRnE`) | `CONFIRMED` (`0004-darwinboot-handoff-stages.patch`) |
| ↳ `0xD51FA000` | `0x0007D000` (500 KiB) | `0xD5277000` | ↳↳ `0029` `tb321fu_early_paint_blue` (第 160..239 行) | XNU `start.s` 最早蓝色检查点条带 | MMU Off (`Device-nGnRnE`) | `CONFIRMED` (`0029-tb321fu-early-sflags-and-trap-reset.patch`) |
| ↳ `0xD5277000` | `0x0007D000` (500 KiB) | `0xD52F4000` | ↳↳ `0029` `mmupre` 黄条 / `TRAP_RESET` 白条 (第 240..319 行) | XNU 开 MMU 前黄条；异常向量触发白条 + PSCI 复位 | MMU Off (`Device-nGnRnE`) | `CONFIRMED` (`0029-tb321fu-early-sflags-and-trap-reset.patch`) |
| `0xD8800000` | `0x093B0000` | `0xE1BB0000` (`0xE1BAFFFF` end) | `TZApps_Reserved` | Qualcomm TrustZone Secure Apps 保留区（EL3 保护，EL1 不可访问） | TZ Protected / Reserved | `SUPPORTED` (`MemoryMapLib.c` / DTS) |
| `0x880000000` | `0x2FB00000` (~763 MiB) | `0x8AFB0000` | `RAM_Mid0` | UEFI `Type 7 (Conv)`（实机 UEFI 日志确认出现） | `WRITE_BACK` / Conv | `CONFIRMED` (`logs/uefi-lzma-last-kmsg-20261221.clean.txt:3316-3319`) |
| `0x8B0000000` | `0x09F00000` (~159 MiB) | `0x8B9F0000` | `RAM_Mid1` | UEFI `Type 7 (Conv)`（实机 UEFI 日志确认出现） | `WRITE_BACK` / Conv | `CONFIRMED` (`logs/uefi-lzma-last-kmsg-20261221.clean.txt:3316-3319`) |
| `0x8C0000000` | `0x140000000` (5 GiB) | `0xA00000000` | **`RAM_High` (临时 5 GiB XNU 主窗口)** | UEFI `Type 7 (Conv)`；`board.toml` `owned_memory_size="0x140000000"`；预期 XNU `physBase~0x8C0004000` .. `~0xA00004000` | `WRITE_BACK` / XNU `physmap` | `CONFIRMED` (UEFI 日志 L3316-3319 与 `board.toml`) |
| `> 0xA00000000` / 其余 12 GiB Bank | **未知精确边界** | — | 其余物理 DRAM（实机 `ddrsize=12GB`） | `logs/livefdt-pstore-20261221.txt` 存在 UART/pstore 比特翻转损坏，未能确认 bank-0 / bank-1 精确切分 | **UNKNOWN / BLOCKED** | `BLOCKED` (需零写入洁净 FDT 转储) |

---

## 2. 专项核查结论

### 2.1 专项核查 A：`dram-base=0x80000000` 与 `dram-size=0xC000000000` 的实际语义
- **证据等级**: `CONFIRMED` (源码级：`vm_param.h:359`、`arm_init.c:553`、`pmap.c:1915,5977`、`build_vendor_boot_b.py:208-246`)
- **真实语义**:
  1. `0xC000000000` 等于 **768 GiB**（疑为笔误多写了一个 `0`，原意若为 12 GiB 应为 `0x300000000` 且亦不可跨空洞连续）。
  2. 在当前固定的上游 XNU (`xnu@ac9718fb...`) 中，`/chosen/dram-base` 与 `/chosen/dram-size` **不直接决定 XNU 实际管理的物理页数**（实际托管区间由 `boot_args.physBase` 与 `boot_args.memSize` 限定，即当前约 `5 GiB` 临时窗口 `[~0x8C0004000, ~0xA00004000)`，受 `0004` 中 `BOOTSTRAP_TABLE_SIZE = ARM_PGBYTES * 22` 支持最大 `9 GiB` 引导窗口限制）；它们定义全局 `gDramBase` 与 `gDramSize`，并用于 `is_dram_addr()` 与 `pmap_first_pnum`。
  3. **严重副作用**: 当 `dram-size=0xC000000000` 时，区间 `[0x80000000, 0xC080000000)` 覆盖了 `0xA2000000` (ramoops)、`0xD5100000` (framebuffer)、`0xD8800000` (TZApps) 以及所有 `>= 0x80000000` 的潜在高地址保留区/MMIO！这会导致 `pmap_map_bd_with_options()` / `wimg_to_pte()` 等逻辑中 `is_dram_addr()` **误判为 True**，从而存在把本应为 `Device-nGnRE` 的区域错标成 `WCOMB` / Normal 内存属性、或干扰 `pmap_first_pnum` 计算的风险。
  4. **禁止猜测 12 GiB 连续区 (`CONFIRMED`)**: `[0x100000000, 0x880000000)` 是约 30 GiB 的 SoC MMIO/PCIe 空洞，且 `0x80000000..0xFFFFFFFF` 内部交织着至少数十个高通 TZ/Modem/DSP/Display 保留区。目前 `logs/livefdt-pstore-20261221.txt` 因 UART/pstore 比特翻转无法确定 `TB321FU_PRC` 12 GiB 的精确分段（例如 `4+8 GiB` 或 `6+6 GiB` 抑或高端分布），故 **EP-1 / EP-2 扩充至 12 GiB 目前 `BLOCKED`**，必须先获取无损洁净的实机 FDT `/memory` 与 `/reserved-memory`。

### 2.2 专项核查 B：`0xA2000000..0xA2400000` (`Ramoops_Linux`) 的 Owner、生命周期与 Cache 属性
- **证据等级**: `CONFIRMED` (源码级 + UEFI S2 实机；XNU S4 未实证)
- **两块 Ramoops 区域的严格区分**:
  - `Ramoops_Linux` (`0xA2000000..0xA2400000`, 4 MiB): 专用于跨重启共享文本/二进制日志。前 `0x200000` (2 MiB) 为 `DBGC` 环形缓冲 (`0x200000 - 12` 字节容量)。
  - `Ramoops_Reserved` (`0xAC300000..0xAC400000`, 1 MiB): 与前者完全独立！`Tb321fuRamoopsDxe` 从 `0xAC340000` (`+0x40000`) 读取上一次 Android/平台崩溃快照用于生成 OneSend QR 码，属性为 `WRITE_BACK_XN`。
- **全生命周期与 Cache 属性演进**:
  1. `BootShim.S` (`0002-simplefb`): 在 `0xA2000000` 初始化 `DBGC` 头，随后将 UEFI 早期串口输出写入此环。
  2. `UEFI DXE`: `MemoryMapLib.c` 将 `0xA2000000..0xA2400000` 标为 `UNCACHED_UNBUFFERED_XN`，`FrameBufferSerialPortLib` 镜像输出至此，`logs/uefi-lzma-last-kmsg-20261221.clean.txt` 在 Android 重启后通过 `pstore` 实证回收成功（UEFI 阶段 `CONFIRMED`）。
  3. `XNU Pre-MMU` (`0027`): `0xA2000000` 位于当前 `gPhysBase` (`~0x8C0004000`) 下方约 `32.47 GiB`，**不在 XNU `physmap` 内**。在 MMU 关闭状态下，`0027` 直接按物理地址以 **逐字节写 (`strb`)** 写入 `0xA2000000`（规避 `Device-nGnRnE` 下非对齐访问 Data Abort），并附加 `XNUMARK1 v2`。
  4. `XNU Post-MMU` (`0028`): 通过 `ml_io_map(0xA2000000, 0x200000)` 映射为 `Device-nGnRE` 虚拟地址窗口读写。
- **未决故障 (`UNKNOWN`)**: 候选镜像 `r1-auto` 自动复位回 Android `_a` 后，`pstore` 仅见 `last_size=65` 且**无 `console-ramoops-0`**（已确定早期补丁当时尚缺失 `77b0dd5` 的 `0027` `x11->x12` 修复和 `0029` PSCI `x1-x3=0` 修复，也可能是 TZ 复位清理或 Android 覆盖导致）。

### 2.3 专项核查 C：`0xD5277000` 与 `0xD51FA000` 早期显示地址重叠核查
- **证据等级**: `CONFIRMED` (基于 `tb321fu.dts`, `MemoryMapLib.c`, `logs/uefi-lzma-last-kmsg-20261221.clean.txt`, `0004`, `0029`)
- **精确区间核算 (1600 px 宽 × 4 BPP = 6400 B/行)**:
  - `Display_Reserved` / `splash_region`: `[0xD5100000, 0xD7C00000)` (`43 MiB`)
  - 实机 GOP 有效帧缓冲: `[0xD5100000, 0xD60A0000)` (`0x00FA0000` B = `16,384,000` B = `2560` 行)
  - `DarwinEnter` (`0004`) 诊断带: `[0xD5100000, 0xD51FA000)` (`0x000FA000` B = `1,024,000` B = 第 `0..159` 行)
  - `0029` `tb321fu_early_paint_blue`: `[0xD51FA000, 0xD5277000)` (`0x0007D000` B = `512,000` B = 第 `160..239` 行)
  - `0029` `tb321fu_early_mmupre_checkpoint` (黄) & `TRAP_RESET` (白): `[0xD5277000, 0xD52F4000)` (`0x0007D000` B = `512,000` B = 第 `240..319` 行)
- **非重叠证明**:
  - 下界邻区为 `hwfence_shbuf` `[0xD4E23000, 0xD5100000)`，严密截止于 `0xD5100000`；
  - 上界邻区分别为 GOP 余下部分 `[0xD52F4000, 0xD60A0000)`、`Display_Reserved` 剩余 `[0xD60A0000, 0xD7C00000)`、以及更远处的 `TZApps_Reserved` `[0xD8800000, 0xE1BB0000)`；
  - 与 `Ramoops_Linux` (`0xA2000000..0xA2400000`)、`Ramoops_Reserved` (`0xAC300000..0xAC400000`)、`RAM_Mid0/1` (`0x880000000+`)、`RAM_High` (`0x8C0000000+`) **均无任何物理地址重叠**。
- **Cache 一致性隐患 (`CONFIRMED`)**: UEFI 将 `Display_Reserved` 设为 `WRITE_THROUGH_XN`；`0004`/`0029` 在 MMU 关闭下以 `Device-nGnRnE` 写入；而 XNU `gpu-abi/0002` 将 `[0xD5100000, 0xD7C00000)` 映射为 `CACHE_ATTRINDX_WRITECOMB | SH_OUTER_MEMORY` (Normal-NC)。从 UEFI `WT` 切换到 XNU `NC` 时，若 UEFI 阶段在 cacheline 留有未 clean 的数据而 DPU 以非一致性 DMA 扫描输出，可能出现短暂脏行或需要 `0012-tb710fu-dpu-scanout.patch` 确保 4 KiB SMMU L3 页映射一致性。

---

## 3. 5 GiB 临时窗口、UEFI Memory Map、12 GiB Bank 与 XNU 映射的交互模型

1. **当前源码行为（配置声明；最终选择仍由 EFI map 决定）**:
   - `MemoryMapLib.c` 中以下 8 个描述符使用 `Conv`，并非只有高地址的三个描述符：

     | Descriptor | Base | Size |
     |---|---:|---:|
     | RAM_Low0 | `0x84A00000` | `0x02100000` |
     | RAM_Low1 | `0xA8000000` | `0x04300000` |
     | RAM_Low2 | `0xB0400000` | `0x07C00000` |
     | DXE_Heap | `0xB8000000` | `0x1B000000` |
     | RAM_Low3 | `0xE1BB0000` | `0x11C50000` |
     | RAM_Mid0 | `0x880000000` | `0x2FB00000` |
     | RAM_Mid1 | `0x8B0000000` | `0x09F00000` |
     | RAM_High | `0x8C0000000` | `0x140000000` |
   - `owned_memory_size="0x140000000"` 是 DarwinBoot 窗口长度，不是固定物理基址。锁定 DarwinBoot 的 `DarwinWindowStart` 会枚举候选 ConventionalMemory run，要求 head 能在单一 free run 内分配，并按窗口内 usable bytes 最大化、再按较低地址打破平局；因此 `RAM_High` 是当前 5 GiB 候选的自然满额窗口，但物理起点由最终 EFI map 选择，不能仅从 TOML 推定。
   - 窗口内部 excluded 表由最终 EFI map 中非 Conventional/LoaderCode/LoaderData 或未描述的间隙生成；outside 表则只枚举窗口外的 EFI `ConventionalMemory` free runs（最小 1 MiB，64 KiB 对齐）。XNU 再应用 `gDramBase`、`gPhysBase`、`outside-kept` 与逐页 probe 约束。
   - `board.toml` 的 `owned_memory_outside_reserved=["0xa6100000:0xf00000", "0xd0000000:0x10000"]` 是从 outside free runs 中扣除的固定保留区，不是完整 EFI reservation map；其中 `0xd0000000` 落在 `DXE_Heap` ConventionalMemory 描述符内部。
2. **EP-1 / EP-2 扩充路径建议**:
   - 在获取洁净实机 FDT 前，**严禁扩增 `MemoryMapLib.c` 内存范围**。
   - 短期（EP-1）：先修好 `kernel.macho.adt` 中 `/chosen/dram-base` 与 `/chosen/dram-size` 的误标，并在 `5 GiB` 连续高段窗口内完成 XNU S4/S5（避免多 Bank 与 `0x80000000..0xE1BB0000` carveout 碎片干扰早期 bring-up）。
   - 中长期（EP-2）：获取无损实机 FDT -> 核验 `TB321FU_PRC` 全部 DDR Bank 与所有 `reserved-memory` -> 评估 XNU `BOOTSTRAP_TABLE_SIZE`（当前 `22 * 4KiB` 仅支撑 `9 GiB` 窗口）与非连续多段 `physmap` / `window-outside-memory-adoption` 策略。
