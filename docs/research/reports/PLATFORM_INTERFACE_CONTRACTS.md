# PLATFORM_INTERFACE_CONTRACTS — FDT/ADT、ARM64、PSCI、IRQ、Timer 与 DMA 契约

- **Task ID**: `RESEARCH-PLATFORM-001`
- **Target Device**: Lenovo Legion Y700 Gen 3 (`TB321FU` / `TB321FU_PRC`), SoC `SM8650-AB`
- **Baseline Commit**: `1fc04896463539e87fc249e60ffe4a75fb4858b8` (`research/platform-001`)

> **Evidence correction (2026-12-23):** The generated ADT's duplicate MPIDR values are confirmed defects in the synthetic artifact, but the expected SM8650 MPIDR map and the 19.2→24 MHz timebase scaling are not device-confirmed. The source-level CPU driver comment is not a live MPIDR capture; `kXoKHz=19200` is a DVFS XO constant, not proof of `CNTFRQ_EL0`. See [CPU_TOPOLOGY_TIMEBASE_AUDIT.md](../../engineering/CPU_TOPOLOGY_TIMEBASE_AUDIT.md). The early-minimal profile omits the unverified timebase overrides.

---

## 1. FDT / ADT Producer-Consumer 契约与当前缺陷核查

### 1.1 生产与消费链路
1. **Stock FDT (Producer: Qualcomm XBL/ABL)**: 在 `fastboot boot` 阶段由 ABL 将原厂 FDT 地址通过 `x0` 传入 `BootShim.S`。注意现行 `r1-auto` 启动链中 `UniXNU` 主要加载构建期生成的离线 ADT（`kernel.macho.adt`），尚未实现从 ABL `x0` 动态重写全部 12 GiB 内存银行与 `reserved-memory` 至 ADT (`CONFIRMED`)。
2. **Offline ADT (Producer: `scripts/build_vendor_boot_b.py` `minimal_dtb()` / `UniXNU/scripts/unixnu/devicetree.py`)**:
   - `build_vendor_boot_b.py` 调用 `minimal_dtb(0x80000000, 0xC000000000, 24_000_000)` 产出打包进 payload 的 `kernel.macho.adt`。
   - 当前构建脚本仅运行 `check_adt_identity.py`（仅打印 INFO 级日志如 `arm-io=0`），**未调用 `port/tb321fu/tools/verify/verify_adt.py` 作为构建门禁** (`CONFIRMED`)。
3. **UEFI & DarwinBoot (Relay: `UniXNURamDiskDxe` -> `UniXNU.efi` -> `DarwinBoot`)**: 解包 `UNXNFAT1` 载荷，将 ADT 拷入低/指定物理内存并把指针 `deviceTreeP` 与长度 `deviceTreeLength` 写入 `boot_args`。
4. **XNU Kernel (Consumer: `start.s`, `arm_init.c`, `pe_arm.c`, `AppleInterruptController`, `pmap.c`)**: 读取 `/chosen`、`cpus/cpu*`、`arm-io/ranges`、`/arm-io/intc` 等节点驱动早期内存边界、SMP 拓扑、时基与中断控制器注册。

### 1.2 实测 `kernel.macho.adt` 契约违背清单 (`CONFIRMED`)
对仓库内 `inputs/vendor_boot_b/stage1-gop-safe-packed/kernel.macho.adt` 执行 `verify_adt.py` 直接 **FAIL**（退出码 `1`），转储确认存在四项严重违背：

| ADT 路径 / 属性 | 当前 `minimal_dtb()` 产出 | TB321FU / SM8650-AB 真实/预期契约 | 影响 | 证据 |
| :--- | :--- | :--- | :--- | :--- |
| `/chosen/dram-base` & `/chosen/dram-size` | `0x80000000`, `0xC000000000` (768 GiB) | 须反映有效边界或避免把 MMIO/carveout 纳入 `is_dram_addr()` | `is_dram_addr()` 对所有 `>=0x80000000` 地址误返回 True，危害 `pmap_map_bd_with_options`/`wimg_to_pte` | `CONFIRMED` (`kernel.macho.adt`, `vm_param.h:359`) |
| `/cpus/cpu0..cpu7` (`reg` / `cluster-type` / `state`) | `affinities = [0x100, 0x100, 0x200×5, 0x0]`；`cpu0..6` 标 `'E'`，仅 `cpu7` 标 `'P'`；`cpu0` 为 boot CPU | `Tb710fuCpuFreq.cpp:71-80` 的 source-level expected map 为 `0x000,0x100,0x200,0x300,0x400,0x500,0x600,0x700`；**不是 clean live-FDT/MPIDR 证据** | **合成 ADT 的 MPIDR 确有重复且 cluster-type 推断错误**；可能引发 CPU ID/PSCI/SMP 异常，但真机影响尚未测量。不得把 source comment 当作已验证硬件拓扑 | `CONFIRMED` 仅指合成 ADT 与生成代码；期望拓扑为 `SOURCE-LEVEL / DEVICE UNVERIFIED` |
| `/cpus/timebase-frequency` | `minimal_dtb()` 硬编码 `24000000` (24 MHz) | `Tb710fuCpuFreq.cpp:92` 的 `kXoKHz=19200` 是 DVFS XO 常量；它不证明 `CNTFRQ_EL0=19200000`。板级 DTS overlay 未声明该属性；`timebase-user-scaled-read.patch` 明确未在硬件运行 | 24 MHz ADT/boot-arg 目标与硬件计数器关系尚未测量；不得将 XO、FDT 属性、`CNTFRQ_EL0` 和用户态目标混为一谈 | 24 MHz 为 `CONFIRMED` 合成值；19.2→24 MHz 为 `PROPOSED / NOT DEVICE VALIDATED` |
| `/arm-io/ranges` & `/arm-io/intc` | `/arm-io/ranges = [0x1000000..0x2000000)`；**子节点数为 0，完全缺失 `/arm-io/intc`** | 必须包含 `0x17000000` GIC 物理映射段，且存在 `/arm-io/intc` (`arm,gic-v3`, GICD `0x17100000`, GICR `0x17180000`) | **阻塞性缺陷**：XNU 无法在早期找到中断控制器节点（`verify_adt.py` FAIL），导致 PE/interrupt 注册失败或 panic | `CONFIRMED` (`verify_adt.py` exit 1, `kernel.macho.adt`) |

---

## 2. ARM64 引导、页表、SMP、中断与定时器依赖契约

```mermaid
flowchart LR
    BootArgs["boot_args (x0, MMU off)"] --> StartS["XNU start.s (4KiB页, T0SZ=17, T1SZ=26)"]
    StartS --> Bootstrap["BOOTSTRAP_TABLE_SIZE=22*4KiB (<=9GiB)"]
    StartS --> TrapVec["LowExceptionVectorBase -> 0x84000009 (0029)"]
    ADT["ADT (/cpus MPIDR + /arm-io/intc)"] --> GIC["GICv3 (0x17100000/0x17180000) + LPI"]
    ADT --> SMP["PSCI CPU_ON (flush cpu_ttep to PoC, gpu-abi/0004)"]
    HWXO["DVFS XO constant 19.2 MHz (not CNTFRQ evidence)"] --> TimerScale["proposed 5/4 scale -> 24 MHz (not hardware validated)"]
    BootArgsCmd["default board args: timebase-hz=24 MHz; early-minimal omits"] --> TimerScale
    BootArgsCmd --> SMP
    BootArgsCmd --> GIC
```

### 2.1 ARM64 启动态、页表与异常向量
- **页表模型 (`0011-TB710FU_ARM64E_4K_USER_VA`, `CONFIRMED` 源码)**: 4 KiB 颗粒页（替代 Apple 原生 16 KiB）；`T0SZ_BOOT = 17`（47-bit 4 级 TTBR0 via `tb710fu_bootstrap_user_l0`），`T1SZ_BOOT = 26`（38-bit L1 内核 TTBR1）。
- **Bootstrap 表容量 (`0004`, `CONFIRMED` 源码)**: `BOOTSTRAP_TABLE_SIZE = ARM_PGBYTES * 22`，覆盖最大 **9 GiB** 引导映射窗口；`0003` 导出 `unixnu_kernel_stack_shift`。
- **早期异常向量 (`0029`, `CONFIRMED` 源码)**: `LowExceptionVectorBase`（16 个槽位覆盖 Synchronous / IRQ / FIQ / SError）不再使用 `b .` 死循环，改为向 `0xD5277000` 绘制白条后跳转 `PSCI SYSTEM_RESET` (`0x84000009`)。

### 2.2 Secondary CPU、PSCI `CPU_ON` 与 SMP
- **MPIDR 映射 (`0009`, `CONFIRMED` 源码)**: 在 `BCM2837` 宏控路径下对 `MPIDR_EL1` 执行 `0xFFFF` 掩码抽取 Aff0/Aff1。`Tb710fuCpuFreq.cpp:71-80` 给出 source-level expected affinity 列表 `0x000..0x700`；该注释不是 live MPIDR/FDT 观测。真实设备映射保持 `BLOCKED`，直到 clean live FDT 验证唯一性。
- **Cache PoC 契约 (`gpu-abi/0004`, `CONFIRMED` 源码)**: Secondary CPU 经 PSCI `CPU_ON` 唤醒时 **MMU 与 D-Cache 均处于关闭状态**，因此主核必须在调用 `CPU_ON` 前将 `cpu_ttep`（根页表物理页）clean 至 PoC。
- **Edge 调度 (`0023`, `CONFIRMED` 源码)**: 开启 `__ARM_AMP__` 异构调度器支持，依赖 ADT 准确区分 `'E'` 与 `'P'` 簇类型以及 `armcpu-edge=1`。

### 2.3 GICv3 与 SPI/PPI/LPI 中断路由
- **物理基址 (`SUPPORTED` DTS / `verify_adt.py`)**: `GICD = 0x17100000` (`0x10000`), `GICR = 0x17180000` (`0x200000`, 每核步长 `0x40000`)。
- **GICv3 驱动补丁 (`CONFIRMED` 源码: `port/tb321fu/scripts/build-tb710fu-armcpu.py`)**: 为非 Apple 原生 `AppleInterruptController` 增加了 GICv3 LPI (`INTID >= 8192`) 分发及正确的 `EOIR1` 写回修复，并受 `boot-args` 中的 `armcpu-edge=1`, `armcpu-spi-ipi=1`, `armcpu-self-ipi=1` 控制。
- **阻塞现状 (`CONFIRMED`)**: 因 `kernel.macho.adt` 缺 `/arm-io/intc`，目前 GICv3 契约在 ADT 层**断裂**。

### 2.4 Generic Timer 与时基缩放
- **物理计数器频率 (`CNTFRQ_EL0`)**: 尚无 live register read。`Tb710fuCpuFreq.cpp:92` 的 `kXoKHz=19200` 是 DVFS XO/reference 常量，不能代替 `CNTFRQ_EL0` 证据。
- **24 MHz 虚拟时基适配**: `timebase-user-scaled-read.patch` 与默认 `board.toml` 描述 19.2→24 MHz 的 proposed 5/4 scale；补丁自身注明未在硬件运行。`board.toml` 的 `timebase-hz=24000000 timebase-user=1` 是软件目标/覆盖，不是硬件读数；`xnu-early-minimal` 不启用这两个参数。

---

## 3. PSCI / SMC ABI (`0x84000009` 专项核查)

| Function ID | PSCI 调用 | 架构与寄存器契约 (ARM DEN0022D) | 仓库当前实现状态 |
| :--- | :--- | :--- | :--- |
| **`0x84000009`** | `SYSTEM_RESET` (SMC32, 同步冷/系统复位) | `x0 = 0x84000009`；**`x1 = x2 = x3 = 0`**；调用前无须特定外设锁，建议关中断并确保关键内存（如 DBGC）已落盘 PoC；正常情况下永不返回 | - XNU `0014` & `0029` 已于 `77b0dd5` **补齐 `x1-x3=0`**（`CI 51124564023` 待实机测）；<br>- **残余缺陷 (`CONFIRMED`)**: `BootShim` / UEFI `0002-simplefb` (`ArchSec.c` L46) 仅设置 `w0 = 0x84000009` 后直接 `smc #0`，**仍缺失 `x1-x3=0`**！若高通 EL3 TZ 严检未初始化参数寄存器，早期 SEC/BootShim 异常可能失败或触发未定义行为。 |
| `0x84000008` | `SYSTEM_OFF` | `x0 = 0x84000008`, `x1-x3 = 0` | 在 `Tb710fuPower/Tb710fuSmc.cpp` 等声明 |
| `0xC4000012` | `SYSTEM_RESET2` (SMC64, 带复位原因) | `x0 = 0xC4000012`, `x1 = reset_type` (`0x80000000` vendor-specific), `x2 = cookie` (例如 `1` 对应 EDL) | **`BOOT_WATCHDOG` 严禁在无人值守测试路径默认触发 EDL cookie**；仅保留为人工救援能力 (`AGENTS.md` §4)。 |

---

## 4. DMA、SMMU、Cache 一致性与诊断接口契约

### 4.1 SMMU 架构与 QHEE 旁路限制 (`CONFIRMED` 源码 / `SUPPORTED` SM8650 硬件)
- **双 SMMU 实例**: Apps SMMU (`0x15000000/0x100000`, `arm,mmu-500`) 与 GPU SMMU (`0x03DA0000/0x40000`)。
- **QHEE `USFCFG=1` 强制拦截 (`CONFIRMED` 源码: `CdcHardware.h:358`)**: SM8650 上 TZ/QHEE 配置 `sCR0.USFCFG = 1` 并强制将 `S2CR.TYPE = BYPASS (1)` 改写为 **`FAULT (2)`**。因此任何驱动**不能简单将 SMR 设成 Bypass 模式**，而必须采用以下两种合法路径之一：
  1. **Disabled VA64 Stage-1 Context Bank**: 配置 `CBA2R=1` (AArch64/VA64)、`CBAR=0x10000`、`CB_SCTLR=0`（Stage-1 关闭翻译直通 PA），将 SMR 绑定至该 CB；
  2. **完整 4 KiB Stage-1 LPAE 页表 (`ArmSmmu4K`)**: 按 4 KiB 页分配并维护 IOMMU 页表（例如 GPU/DPU）。

### 4.2 关键 DMA Master 分配契约与安全边界

| DMA Master | Stream ID (`SID`) | Context Bank (`CB`) & SMR 分配规则 | 页表 / Mask / Coherency 契约 | 来源与证据 |
| :--- | :--- | :--- | :--- | :--- |
| **UFS 主控 (`ShengUfsPort`)** | `0x60` | 使用顶部 CB (`bank >= banks - 8`) 与顶部 SMR 槽位 (`127`) 避免与底部分配碰撞 | 4 KiB 对齐 DMA 描述符；软件 cache clean/invalidate | `SUPPORTED` (`ShengUfsPort`, `0013`) |
| **USB DWC3 (`usb_1`, CDC & OTG)** | `0x40` | 从底向上 (bottom-up) 申请自由 CB/SMR；采用 VA64 disabled CB (`SCTLR=0, CBA2R=1, CBAR=0x10000`) | 所有 TRB、EP0/Bulk DMA 缓冲区均通过 `dc cvac` / `dc civac` + `dsb sy` 维护一致性 (`CdcXnu.c`, `Tb710fuOtg.cpp`)；双口互斥通过 `tlmm 58`/`29` 选择 | `SUPPORTED` (`CdcHardware.h`, `CdcXnu.c`, `Tb710fuOtg.cpp`) |
| **DPU (MDSS 扫描输出)** | `0x1C00` / `0x1C02` | 需要保持 ABL/UEFI 已建立的帧缓冲映射连续性 | `0012-tb710fu-dpu-scanout.patch` 在 4 KiB L3 页表中为 `[0xD5100000, 0xD7C00000)` 维持 scanout 映射 | `SUPPORTED` (`0012`, `gpu-abi/0002`, `GopDisplayStart.cpp`) |
| **Adreno GPU / GMU (`Tb710fuA750`)** | SID `5` | `CB1` (`0x03DA0000`) | PA 输出限制 36-bit (`kOutputLimit = 1ULL << 36`), `ACTLR = 0x32b`, `NativeAdrenoMaintainOwnedPages` 显式缓存维护 | `SUPPORTED` (`Tb710fuA750Driver.cpp`, `Tb710fuQualcommScm.h`) |

- **缓冲区所有权与安全边界**: 4 KiB 内核与非缓存一致性 (non-coherent) 外设之间，DMA 缓冲区在 `Start()` 移交外设前必须完成 `dc cvac` + `dsb sy`，回收读回 CPU 前必须 `dc civac` + `dsb sy`；未与 QHEE SMR 隔离前，DWC3/UFS 描述符绝不得越界指向受保护的 `TZApps_Reserved` (`0xD8800000+`) 或内核代码页。

### 4.3 GOP / 诊断与失败初始化顺序契约
- **GOP**: `1600 × 2560` 竖屏 32-bit XRGB/BGRA (`stride = 1600*4 = 6400` B, `FrameBufferBase = 0xD5100000`, `FrameBufferSize = 0xFA0000`)，`CONFIRMED` 于实机 UEFI 日志。
- **Ramoops / DBGC**: `0xA2000000` (`0x200000` 环) 为统一文本/marker 通道；`0xAC340000` 为 `Tb321fuRamoopsDxe` 二维码前态快照通道。
- **USB CDC (`CdcXnu.c`)**: 注册 PID/VID `1209:0001`、序列号 `TB710FUCDC001`（仍含参考机型标识）及 64 KiB 早期 RAM tap 缓冲；**目前在 TB321FU 上尚未达到 `bsd_init`/DriverKit 执行点，实机行为 `UNKNOWN`** (`T5_XNU_LOG_SINK_EVALUATION.md`)。
- **推荐初始化与失败收敛顺序**:
  1. `BootShim` -> 检查 `x0`/载荷大小 (`<=64 MiB`) -> 失败立即 `0x84000009`（须先补 `x1-x3=0`）。
  2. `UEFI` -> `Tb321fuRamoopsDxe` 抢救上一轮快照 -> `SimpleFbDxe` -> `UniXNU` -> 有界看门狗 (`BootWatchdogPolicy`) -> 失败走 `EfiResetCold`。
  3. `DarwinBoot` -> `ExitBootServices()` -> 刷 PoC -> `br x1`。
  4. `XNU` -> 蓝条 (`0xD51FA000`) -> `0027` PA DBGC -> 4 KiB 早期页表 + 黄条 (`0xD5277000`) -> MMU ON -> `ml_io_map(0xA2000000)` -> GICv3/Timer -> PSCI `CPU_ON` -> SMMU/UFS/CDC -> 任意异常经 `LowExceptionVectorBase` 或 `BootWatchdogPolicy` 触发 PSCI `0x84000009` 回到 Android `_a`。
