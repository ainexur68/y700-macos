# PLATFORM_FOUNDATION_RESEARCH — TB321FU / SM8650-AB 平台基础层综合调研报告

- **Task ID**: `RESEARCH-PLATFORM-001`
- **Target Device**: Lenovo Legion Y700 Gen 3 (`TB321FU` / `TB321FU_PRC`), SoC `SM8650-AB` (`pineapple`, `qcom,msm-id = <0x241 0x20000>`)
- **OS Profile**: `macos-27.3-26C5035r` (`xnu@ac9718fb1af618d5ce8678d0dc6e8a58f252216f`, 4 KiB 页路线)
- **Baseline Commit**: `1fc04896463539e87fc249e60ffe4a75fb4858b8` (branch `research/platform-001`)
- **配套专题报告**:
  - 启动链与移交分析：[PLATFORM_BOOT_FLOW.md](PLATFORM_BOOT_FLOW.md)
  - 物理内存与三项专项核查：[PLATFORM_MEMORY_MAP.md](PLATFORM_MEMORY_MAP.md)
  - FDT/ADT、ARM64、PSCI、IRQ、Timer 与 DMA 契约：[PLATFORM_INTERFACE_CONTRACTS.md](PLATFORM_INTERFACE_CONTRACTS.md)
  - 风险矩阵与解阻登记册：[PLATFORM_RISK_REGISTER.md](PLATFORM_RISK_REGISTER.md)

---

## 1. 核心调研结论摘要

1. **当前实机证据水位 (`CONFIRMED`)**:
   - **S2 (`CONFIRMED` on TB321FU_PRC `HA25G8YB`)**: UEFI `51091908227` (`tb321fu-uefi-lzma-boot.img`, `3153920` B, SHA-256 `fed48adacad90391088d2afe58e52361f310a25174664c60eb80372db8f68766`) 已实测穿过 ABL v4 -> `BootShim` -> `0xA7100000` UEFI DXE -> GOP `0xD5100000` (`0xFA0000` B) 与 `0xA2000000` `DBGC` ramoops 回收。
   - **S3 (`CONFIRMED` 视觉 on TB321FU_PRC)**: `r1-diag` 在实机屏幕上渲染出 `DarwinEnter` (`0004`) 最终白色诊断带（位于 `[0xD5100000, 0xD51FA000)`），证明已执行 `ExitBootServices()` 并到达 `br x1` 跳转 XNU 前夕。
   - **S4 (`UNKNOWN` / 未达成)**: `r1-auto` (`40980480` B, SHA-256 `b25a2ba62ee17d56161c08500324c3a7162cbed61026635a61912280d529a533`) 于 55s 后通过 PSCI 自动复位回 Android `_a`，但 `pstore` 仅见 `last_size=65`、缺失 `console-ramoops-0`，具体停机点尚不可区分（待验证已合入 `0027` `x11->x12` 与 `0029` `x1-x3=0` 修复的 `77b0dd5` / `CI 51124564023`）。
2. **发现的首要静态阻塞项 (`CONFIRMED`)**:
   - 对当前 `inputs/vendor_boot_b/stage1-gop-safe-packed/kernel.macho.adt` 执行 `verify_adt.py` 直接 **FAIL** (`exit 1`)：`minimal_dtb()` 产出的 ADT **完全缺失 `/arm-io/intc` (`GICD 0x17100000` / `GICR 0x17180000`)**、`/arm-io/ranges` 仅有 `0x1000000..0x2000000`、CPU `MPIDR` 严重重复 (`0x100`×2, `0x200`×5, `0x0`×1) 且 `E/P` 簇颠倒、`/chosen/dram-size=0xC000000000` (768 GiB) 造成 `is_dram_addr()` 越界覆盖保留区与 MMIO。
3. **12 GiB 内存边界红线 (`BLOCKED`)**:
   - 现有 `MemoryMapLib.c`（50 项）继承自 `TB710FU` 8 GiB 映射并临时开放 `5 GiB` `RAM_High` (`0x8C0000000..0xA00000000`)；因 `logs/livefdt-pstore-20261221.txt` 存在比特翻转损坏，**未见洁净实机 FDT 前严禁将内存改成 12 GiB 连续区**。

---

## 2. 域 A：SoC (`SM8650-AB`)、板级硬件与核心平台资源

### 2.1 SoC Revision、CPU Cluster 与物理拓扑
- **SoC 型号与身份 (`CONFIRMED`)**: `SM8650-AB` (`pineapple`, `qcom,msm-id = <0x241 0x20000>` in `tb321fu-uefi-boot.dts`)；目标机实测 `nproc=8`、12 GiB LPDDR5X (`ddrsize=12GB`)、256 GiB UFS (`LUN0..LUN5`, `userdata` GPT LBA `3613096..60884986`, `4096` B/sector)。
- **SM8650-AB vs SM8650Q-AB (参考机 TB710FU) 差异 (`CONFIRMED` 源码/文档: `port/TB321FU_vs_TB710FU.md`, `Tb710fuCpuFreq.cpp`)**:
  - `TB321FU` 搭载满血 **8 核 SM8650-AB**；`Tb710fuCpuFreq.cpp:71-80` 注释列出 source-level expected MPIDR affinity `0x000,0x100,0x200,0x300,0x400,0x500,0x600,0x700`，其中 2 个 A520 E-core、5 个 A720 与 1 个 X4。该注释不是 live MPIDR/FDT 读数，设备映射仍待 clean live FDT 验证；该列表仅用于对账。参考机型 `TB710FU` 为 6 核裁剪版 `SM8650Q-AB` 且标配 8 GiB RAM。
  - **ADT 当前不一致 (`CONFIRMED`)**: `build_vendor_boot_b.py` `minimal_dtb()` 的 synthetic fallback 使用重复 affinity `[0x100,0x100,0x200×5,0x0]`，并以 `affinity == 0` 推断 P/E；该生成物无效。正确处理不是替换为 source-level 列表，而是移除硬编码 fallback，等待 clean live FDT。

### 2.2 `TB321FU` 与 `TB321FU_PRC` 板级差异及外设矩阵

| 子系统 | `TB321FU_PRC` (国行实机 `HA25G8YB`) | `TB321FU` (海外 ROW) / 源码声明 | 与参考机 `TB710FU` 的差异 | 证据等级 |
| :--- | :--- | :--- | :--- | :--- |
| **固件 / 身份属性** | `ZUXOS 1.5.10.184`, `region_country="PRC"`, `ro.boot.hardware` 对应 PRC 栈 | 源码兼容 ROW/PRC DTS；外部资料曾报道海外/多内存 SKU (`8/12/16 GiB`)，ROW 实机 FDT 未采集 | `TB710FU` 为联想另一平板平台（非 Y700 Gen 3） | `CONFIRMED` (`HANDOFF.md`) / `INFERRED` (ROW 差异) |
| **显示面板 & 背光** | 实测 CSOT `NT36523N` 1600×2560 竖屏 + 手写笔支持 | DTS 声明 `kirby_nt36523_csot_dsc_vid` 与 `kirby_nt36523_boe_dsc_vid` Dual-DSI C-PHY+DSC 最高 165 Hz；背光 `ktz8866` `@&i2c10` (`0x11`, `tlmm 87`) | `TB710FU` 为 3200×2000 `NT36532` + 双 `SY7758` | `CONFIRMED` (`HANDOFF.md`, `sm8650-lenovo-tb321fu.dts`, `TB321FU_vs_TB710FU.md`) |
| **双 USB-C 接口** | 双 Type-C 硬件口 | 共用唯一控制器 `usb_1` (`0x0A600000`)，通过 `tlmm 58` (`c2-select`) 与 `tlmm 29` (C1 正反插) 切换复用 | `TB710FU` USB 与引脚分配不同 | `SUPPORTED` (`sm8650-lenovo-tb321fu.dts`, `TB321FU_vs_TB710FU.md`) |
| **音频 & 传感器** | `lsm6dso` / `mmc56x3x` / `stk_stk3a5x` 等 | 双路 `AW882xx` `@&i2c8` + `WCD9395` | `TB710FU` 为 4×`AW88461` | `SUPPORTED` (`TB321FU_vs_TB710FU.md`, DTS) |
| **GPU** | SM8650 Adreno 750 (`gen70900_zap.mbn` 903 MHz OPP 声明) | GPU SMMU `0x03DA0000`, CB1 / SID 5 | 共享架构模板 `Tb710fuA750`，尚未在 TB321FU 上实测执行 | `SUPPORTED` (DTS / `Tb710fuA750Driver.cpp`) |

### 2.3 Clock、Reset、Power Domain 与关键平台资源
- **时钟源 (`SOURCE-LEVEL / NOT DEVICE VERIFIED`)**: `Tb710fuCpuFreq.cpp:92` 的 `kXoKHz=19200` 是 DVFS XO/reference 常量，不证明 ARM Generic Timer 的 `CNTFRQ_EL0` 为 19.2 MHz。Pinned UniXNU `timebase-user-scaled-read.patch` 提出将 19.2 MHz 计数按 5/4 映射到 24 MHz，并注明未在硬件运行；当前没有 live `CNTFRQ_EL0` 读数。外设时钟/电源域高度依赖高通 **RPMh (`rpmhcc`/`rsc`/`cmd-db`)** 与 **GCC / DISPCC / GPUCC**（已在 `sm8650-lenovo-tb321fu.dts` 与 `armada-tb321fu` DTSI 补丁中声明；XNU 早期阶段主要延续 ABL/UEFI 已打开的时钟与供电域，如 `Display` / `usb_1` / `UFS`，尚未独立接管全套 RPMh 电源状态机）。
- **Reset 通道 (`CONFIRMED` / `SUPPORTED`)**: 统一采用 PSCI SMC (`0x84000009` `SYSTEM_RESET`, `0x84000008` `SYSTEM_OFF`, `0xC4000012` `SYSTEM_RESET2`) 与 UEFI `ResetSystemRuntimeDxe`，外加 `Tb710fuPower/Tb710fuSmc.cpp`；无人值守策略严禁在正常异常路径调用 EDL cookie (`AGENTS.md` §4)。
- **关键共享平台资源**: Apps SMMU (`0x15000000`, QHEE `USFCFG=1`), GPU SMMU (`0x03DA0000`), GICv3 (`GICD 0x17100000`, `GICR 0x17180000`), `Ramoops_Linux` (`0xA2000000..0xA2400000`), `Ramoops_Reserved` (`0xAC300000..0xAC400000`), `Display_Reserved` (`0xD5100000..0xD7C00000`)。

---

## 3. 域 B–E 技术结论与专题索引

- **启动链与 `ExitBootServices()` (域 B)**：已确立 `Boot ROM -> ABL v4 (<=96MiB, 忽略 ramdisk, x0=FDT) -> BootShim (0xA2000000 DBGC, 0xAC400000 payload, 0xA70FF000 UNXNRDK1, 0xA7100000 UEFI FD) -> EDK2 -> UniXNU.efi (0005) -> DarwinBoot!Boot() -> ExitBootServices() -> DarwinEnter (0004) -> XNU start.s -> arm_init -> bsd_init`。细节、MMU/Cache/TLB 变换与 `r1-auto` 复位歧义见 [PLATFORM_BOOT_FLOW.md](PLATFORM_BOOT_FLOW.md)。
- **设备树与内存 (域 C)**：完成全空间地址表（含 TB710FU 继承项与实机确认项严格分离）及三项强制专项核查（`dram-size=0xC000000000` 越界语义、`0xA2000000` vs `0xAC300000` ramoops 生命周期、`0xD51FA000`/`0xD5277000` 严格内嵌于 `[0xD5100000, 0xD60A0000)` 无任何重叠），见 [PLATFORM_MEMORY_MAP.md](PLATFORM_MEMORY_MAP.md)。
- **ARM64、PSCI、IRQ、Timer 与 DMA (域 D–E)**：梳理 4 KiB 页表 (`T0SZ_BOOT=17`, `T1SZ_BOOT=26`, `22*4KiB`)、SMP (`cpu_ttep` PoC flush)、GICv3 LPI/EOIR1、proposed 19.2->24 MHz 时基缩放（未做真机验证）、PSCI `0x84000009` `x1-x3=0` 约束（含 `BootShim`/`ArchSec.c` 残余漏洞）、QHEE SMMU `USFCFG=1` 下 UFS(`0x60`)/USB(`0x40`)/DPU(`0x1C00`/`0x1C02`)/GPU(`SID 5`) 隔离与 `dc cvac`/`dc civac` 维护策略，见 [PLATFORM_INTERFACE_CONTRACTS.md](PLATFORM_INTERFACE_CONTRACTS.md)。

---

## 4. 待修改仓库文件与符号清单（仅研究定位，本任务未实施修改）

> **只读声明**：以下清单仅作为 `EP-1` 与 `EP-2` 后续工程任务的设计输入；本任务 (`RESEARCH-PLATFORM-001`) 严格保持零源码修改。

| 目标包 | 仓库文件路径 | 关键符号 / 字段 | 当前缺陷说明 | 建议改造方向 |
| :--- | :--- | :--- | :--- | :--- |
| **EP-1** | `scripts/build_vendor_boot_b.py` | `minimal_dtb()`, `affinities`, `/arm-io`, `/chosen/dram-base`, `/chosen/dram-size`, ADT check 调用 | 缺 `/arm-io/intc` (`verify_adt.py` exit 1)；MPIDR 重复且 E/P 标错；`dram-size=0xC000000000` (768 GiB)；仅调用 `check_adt_identity.py` | 以两份 SHA-256 一致的 clean live FDT 为输入；解析并验证实际 CPU MPIDR 唯一性、memory banks 与 reserved-memory；禁止合成/硬编码 CPU affinity、cluster type、timebase；仅从实际 FDT 生成 ADT，要求 `/arm-io/ranges` 与 `/arm-io/intc` 通过 `verify_adt.py`，否则停止；不得把总 RAM 容量折算成单一连续 DRAM span。 |
| **EP-1** | `port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch` | `ArchSec.c` L46 `smc #0` (`0x84000009`) | 内联汇编只设 `w0=0x84000009`，未清零 `x1-x3` | 同步 XNU `77b0dd5` 做法，显式清零 `x1, x2, x3` 并声明寄存器 clobber。 |
| **EP-1** | `port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c` & `port/tb321fu/board.toml` | 50 项内存表、`owned_memory_size`、`owned_memory_outside_reserved` | 继承自 TB710FU 8 GiB 映射；实机 12 GiB 高段与全量 `reserved-memory` 待洁净 FDT 校对 | **先获取洁净实机 FDT，再逐段核验**；暂维持 5 GiB 安全高段窗口并验证 `DBI_Dump`/`0xd0000000` 安全边界。 |
| **EP-2** | `port/tb321fu/patches/xnu/core/0027`、`0028`、`0029` | `LowExceptionVectorBase`, `tb321fu_early_psci_reset`, `ml_io_map(0xA2000000)` | 刚合入 `77b0dd5` 的 `x11->x12` 与 `x1-x3=0` 修复，尚未在 TB321FU 取得 `console-ramoops-0` S4 实证 | 以 `CI 51124564023` 验证 `XNUMARK1 v2` 输出；确认跨 UEFI WT -> Pre-MMU -> XNU `gpu-abi/0002` NC 转换无缓存残留。 |
| **EP-2** | `port/tb321fu/package/Tb710fuUsbCdc/CdcXnu.c` & `Tb710fuOtg/Tb710fuOtg.cpp` | `1209:0001` / `TB710FUCDC001`、`usb_1` (`0x0A600000`)、SMMU `SID 0x40` | TB321FU 尚未到达此阶段，且含 `TB710FU` 标识与双口 `tlmm 58`/`29` 待实机验证 | 到达 S4/DriverKit 后验证 `tlmm 58`/`29` 端口切换及 `dc cvac/civac` DMA 环形缓冲稳定性，规范设备身份标识。 |

---

## 5. 对 EP-1 与 EP-2 的具体设计建议

1. **EP-1（启动固件与 ADT/内存基础平台）**:
   - **以“零写入 + 有界 PSCI 自复位 + 门禁自动化”为硬约束**：优先解决 `RISK-001` / `RISK-002` / `RISK-003`（ADT 结构门禁）与 `RISK-006` (`BootShim`/`ArchSec.c` PSCI `x1-x3=0`)。
   - **洁净实机 FDT 采集工具化**：在维持 5 GiB 安全高段窗口的前提下，通过具备校验和/QR 分块机制的 UEFI 零写入诊断路径获取无损实机 FDT，作为解除 `RISK-004` / `RISK-009`（12 GiB Bank 扩容与保留区审计）的唯一依据。
2. **EP-2（XNU 内核早期启动与基础驱动链）**:
   - **先观测 S4 (`0xA2000000` DBGC)，再扩功能**：在测试基于 `77b0dd5` 修复 `0027`/`0029` 的镜像后，确认是早期异常还是 `tb321fu-early-reset` 主动复位；若需区分，应在受控步进检查点配合条带颜色与 `XNUMARK1 v2` 定位。
   - **严格保留 `4 KiB` 页表与非一致性 DMA 契约**：维持 `BOOTSTRAP_TABLE_SIZE = ARM_PGBYTES * 22`、`gpu-abi/0004` (`cpu_ttep` PoC flush)、`0012-tb710fu-dpu-scanout.patch` 及 SMMU `VA64 disabled CB` / `ArmSmmu4K` 方案，并在接入 12 GiB 多段内存前重新核算 `BOOTSTRAP_TABLE_SIZE` 与 `is_dram_addr()` 语义。

---

## 6. 外部参考与上游依赖可追溯清单

> **证据隔离声明**：以下参考仓库与对照设备 (`TB710FU`、`OPD2404`、`NX769J`) 的源码或作者记录**均不构成 TB321FU 实机证据**。

| 依赖 / 参考项目 | 仓库 URL | 固定 Commit SHA | 检查核心路径 | 许可证 |
| :--- | :--- | :--- | :--- | :--- |
| **UniXNU** | `https://github.com/UniXNU/UniXNU` | `0c1bac3d51a3009dca1708b15a5198f4b43d057a` (pin) / `f6d2ecbb5efb16acddbdfba6dba3b93abda0a144` (ref) | `scripts/unixnu/devicetree.py`, `patches/xnu/*`, `profiles/os/macos-27.3-26C5035r/*`, `docs/porting/*` | 仓库内置许可待独立核验 (含 Apple/BSD 组件) |
| **uefi-sheng** | `https://github.com/UniXNU/uefi-sheng` | `66421cb7bb5694843aec8de1ca3d1de4c20cca38` | `port/tb321fu/firmware/patches/*` 补丁基座 | 依赖仓上游许可未在本会话逐文件核验 |
| **DarwinBoot** | `https://github.com/UniXNU/DarwinBoot` | `5243c68ec332a227fe3680cd5da6d5a0e127035c` | `Boot()` / `DarwinEnter` (`0004-darwinboot-handoff-stages.patch`) | 依赖仓上游许可未在本会话逐文件核验 |
| **XnuPrelink** | `https://github.com/UniXNU/XnuPrelink` | `440589b0c31625f17edf363e24b3c82c51c70bb9` | `MH_FILESET` prelink 产物构造 | 依赖仓上游许可未在本会话逐文件核验 |
| **xnu (Apple / UniXNU)** | `port/tb321fu/unixnu.lock` (`xnu`) | `ac9718fb1af618d5ce8678d0dc6e8a58f252216f` | `osfmk/arm64/vm_param.h`, `arm_init.c`, `pmap.c`, `start.s` | 依赖仓上游许可未在本会话逐文件核验 |
| **ShengUfsPort** | `port/tb321fu/unixnu.lock` | `8f7ea0f20edef952a62233275c2e1ac659f281e2` | UFS `SID 0x60` / top CB 驱动包 | 依赖仓上游许可未在本会话逐文件核验 |
| **Tb710fuArmCpu** | `port/tb321fu/unixnu.lock` | `071fc8efce52268918ce8d839c6a2721ab3d8bbf` | GICv3 / LPI / EOIR1 (`build-tb710fu-armcpu.py`) | 依赖仓上游许可未在本会话逐文件核验 |
| **edk2** | `port/tb321fu/unixnu.lock` | `cfb93724a06ff86ff5ba971413368a7809ee42a5` | EDK2 基础库与协议 | 依赖仓上游许可未在本会话逐文件核验 |
| **UniXNU-tb710fu (A)** | `https://github.com/limingerf/UniXNU-tb710fu` | `58abced63c1b03c2fe5bbbafe2eabfa22ed2621d` | `board.toml`, `porting.toml`, `docs/*`, `scripts/check-tb710fu-memory-map.py` | 仓库未附 `LICENSE` 文件 (`REFERENCE_PROJECT_COMPARISON.md`) |
| **unixnu-tb710uefi (A-UEFI)** | `https://github.com/limingerf/unixnu-tb710uefi` | `b6523b4dc6c3c294fc5644755b20686eb84fb4b5` | 独立 UEFI 固件对照 | 仓库未附 `LICENSE` 文件 |
| **UniXNU-caihong (B1)** | `https://github.com/breezeczz/UniXNU-caihong` | `d573282f5314186a851854a41bdc681a821837d5` | `dts/opd2404.dts` | `BSD-2-Clause-Patent` |
| **UniXNU-caihong (B2)** | `https://github.com/Axiang-dev/UniXNU-caihong` | `1e3d718f1b56566cf192eb064e216a2d34f0d7ce` | 早期 caihong 存档 | `BSD-2-Clause-Patent` |
| **UniXNU-NX769J (C)** | `https://github.com/Asultop/UniXNU-NX769J` | `2a265afdbd95d45e4a90664157e793c3bfee3755` | `board.toml`, `dts/nx769j.dts` | 仓库未附 `LICENSE` 文件 |
