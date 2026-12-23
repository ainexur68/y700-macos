# PLATFORM_BOOT_FLOW — TB321FU / SM8650-AB 启动链与控制权转移分析

- **Task ID**: `RESEARCH-PLATFORM-001`
- **Target Device**: Lenovo Legion Y700 Gen 3 (`TB321FU` / `TB321FU_PRC`), SoC `SM8650-AB` (`pineapple`)
- **Baseline Commit**: `1fc04896463539e87fc249e60ffe4a75fb4858b8` (`research/platform-001`)
- **Scope**: 只读源码、补丁、构建产物元数据、日志及上游参考分析；无实机写入或寄存器操作。
- **Evidence Tags**: `CONFIRMED` | `SUPPORTED` | `INFERRED` | `UNKNOWN` | `BLOCKED`

---

## 1. 端到端启动时序图

```mermaid
sequenceDiagram
    autonumber
    participant ROM as Boot ROM / XBL
    participant ABL as Qualcomm ABL
    participant SHIM as BootShim.S (0002-simplefb)
    participant UEFI as EDK2 SEC/DXE/BDS
    participant UX as UniXNU.efi
    participant DB as DarwinBoot (Boot/DarwinEnter)
    participant XNU as XNU start.s -> arm_init -> bsd_init

    ROM->>ABL: 验证/加载 boot/vendor_boot (fastboot boot 模式，RAM 加载)
    Note over ABL: 检查 boot header v4, <=96MiB, text_offset==0,<br/>arm64_flags==0xa, signature_size==0;<br/>忽略 boot v4 ramdisk 字段; 传入 stock FDT (x0)
    ABL->>SHIM: 跳转 Linux ARM64 Image 入口 (MMU off, x0=stock FDT)
    SHIM->>SHIM: 写 DBGC 头 @0xA2000000; 探测尾部 UNXNFAT1;<br/>复制至 0xAC400000; 发布 UNXNRDK1 mailbox @0xA70FF000;<br/>重定位 UEFI FD (3145728 B) 至 0xA7100000
    SHIM->>UEFI: 跳转 SEC @0xA7100000 (失败分支 SMC 0x84000009; 缺 x1-x3 清零)
    UEFI->>UEFI: PEI/DXE: MemoryProtection 开启;<br/>APRIORI.inc 加载 CpuDxe/ArmGicDxe/TimerDxe/<br/>ResetSystemRuntimeDxe/UniXNURamDiskDxe/DarwinBoot/<br/>SimpleFbDxe/Tb321fuKeyInputDxe/Tb321fuRamoopsDxe
    UEFI->>UX: BDS 启动 UniXNU.efi (0005 可跳过二次菜单)
    UX->>DB: 解析 ADT/kernel.macho/PackedRAMDisk;<br/>调用 gUniXNULoaderProtocolGuid v2 Boot()
    DB->>UEFI: 调用 ExitBootServices(ImageHandle, MapKey)
    UEFI-->>DB: 冻结 UEFI MemoryMap, BootServices 失效,<br/>UEFI MemoryProtection 退出, RuntimeServices 保留
    Note over DB: DarwinEnter (0004):<br/>写顶部 0xFA000 B (160 行) 绿/橙/黄/青/白诊断带 @0xD5100000
    DB->>XNU: br x1 -> XNU start.s (x0=paddr(boot_args), MMU off, EL1)
    Note over XNU: 0029 蓝条 @0xD51FA000 (80 行);<br/>配置 T0SZ_BOOT=17, T1SZ_BOOT=26, TTBR0/TTBR1;<br/>0029 MMU-pre 黄条 @0xD5277000; 开启 MMU
    XNU->>XNU: arm_init -> ml_io_map(0xA2000000) (0028) -> pmap -> bsd_init
    Note over XNU: 异常/Trap/早期超时 -> PSCI SMC 0x84000009 热复位回 Android _a
```

---

## 2. 分阶段入口、输入输出、控制权与失败路径矩阵

| 阶段 | 入口 / 基址 | 输入与寄存器状态 | 输出资源与内存所有权 | 控制权转移 | 失败 / 自动复位路径 | 证据等级 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Boot ROM / XBL / TZ (EL3)** | 芯片上电固连 | 硬件 efuse、DDR 校准、UFS LUN 链 | 初始化 DDR 物理视图、TZ/QHEE hypervisor (EL2)、PSCI 服务端 | 移交控制权至 Qualcomm ABL (EL1) | EDL (`0xC4000012` RESET2 或硬件熔断) / 冷重启 | `INFERRED` / `SUPPORTED` (SOC 常规及日志 `PSCI` 存在) |
| **2. Qualcomm ABL (`fastboot boot`)** | 手机 Bootloader | 通过 USB 接收 `boot.img` v4 镜像；校验 `header_version=4`、体积 `<= 0x6000000` (96 MiB)、`text_offset=0x0`、`arm64_flags=0xa`、`signature_size=0`、`sig_size=0` | **忽略 boot v4 内附 ramdisk** (`CONFIRMED`)；在 DDR 临时区展开 Image；传入高通原生 FDT 地址于 `x0` | `MMU off` 或特定过渡态跳入 Linux ARM64 Image 头 (`shim_bytes=656`) | 不合规镜像被 ABL 拒载停留在 Fastboot；无零写入持久化 | `CONFIRMED` (`inputs/ci/uefi-51091908227/tb321fu-uefi-lzma-boot.json`, `T4_DARWINBOOT_EXECUTION_AUDIT.md`) |
| **3. `BootShim.S` (`0002-simplefb`)** | ARM64 Image 入口 (relocated 之前) | `x0 = stock FDT`（来自 ABL）；镜像尾端可能拼接 `UNXNFAT1` 载荷 | 1) 在 `0xA2000000` 初始化 `DBGC` ramoops 环头；<br>2) 若探测到 `UNXNFAT1` 载荷，复制至 `0xAC400000`（上限 64 MiB）并在 `0xA70FF000` 发布 `UNXNRDK1` mailbox；<br>3) 将 `SILICIUM_UEFI.fd` (`3145728` B) 解压/重定位至 `0xA7100000` | 跳转 `0xA7100000` (EDK2 SEC 入口) | **架构缺陷 (`CONFIRMED`)**: `BootShim`/`ArchSec.c` (`0002-simplefb` L46) 调用 `smc #0` (`0x84000009`) 时未清零 `x1-x3`；若载荷超 64 MiB 或头校验失败需依赖看门狗/复位 | `CONFIRMED` (`port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch`, `0006-unixnu-ramdisk-embedded-payload-mailbox.patch`) |
| **4. EDK2 SEC / PEI / DXE / BDS** | `0xA7100000` (`SILICIUM_UEFI.fd`) | `SILICIUM_UEFI.fd` 静态固件体积 + `MemoryMapLib.c` 50 项内存表 + `0xA70FF000` mailbox | 开启 UEFI `MemoryProtection`；`APRIORI.inc` 按序加载 `CpuDxe`/`ArmGicDxe`/`TimerDxe`/`ResetSystemRuntimeDxe`/`UniXNURamDiskDxe`/`DarwinBoot`/`SimpleFbDxe`/`Tb321fuKeyInputDxe`/`Tb321fuRamoopsDxe`；注册 GOP `0xD5100000` (`0xFA0000` B)；`SerialPortWrite` 镜像到 `0xA2000000` DBGC | BDS 拉起 `UniXNU.efi` (`RunXnu` 路径) | EDK2 ASSERT / 异常通过 `ResetSystemRuntimeDxe` 走 `EfiResetCold` / PSCI `0x84000009`；`Tb321fuRamoopsDxe` 提供 `0xAC340000` 二维码导出 | `CONFIRMED` (`logs/uefi-lzma-last-kmsg-20261221.clean.txt`, `tb321fu.dsc`, `APRIORI.inc`) |
| **5. `UniXNU.efi`** | UEFI Application | UEFI BootServices、RamDisk (`UNXNRDK1` / `PackedRAMDisk` / `DBRDISK1`)、ADT (`kernel.macho.adt`)、`kernel.macho` (`MH_FILESET`)、cmdline `boot_args` | `0005` 在 `default` 为非 action/non-confirm 时跳过二次菜单；将 Mach-O segments、ADT、RamDisk 与 `boot_args` 装入目标物理页并重定位 | 查找并调用 `gUniXNULoaderProtocolGuid` v2 `Boot()` | 菜单等待超时或失败退出回 BDS / `EfiResetCold`（需受 `BootWatchdogPolicy` 约束） | `CONFIRMED` (`0005-unixnu-skip-second-menu.patch`, `0006`, `T4_DARWINBOOT_EXECUTION_AUDIT.md`) |
| **6. `DarwinBoot` (`Boot()` -> `DarwinEnter`)** | `DarwinBoot.efi` 协议入口 | 已组装的 Mach-O (`collection_base=0xfffffff007004000`, `collection_slide=0x1f000000000`, `native_base=0xfffffff00719c000`)、`boot_args`、`paddr` 目标 | 1) 调用 `ExitBootServices()`；<br>2) `DarwinEnter` 关闭 UEFI MMU/缓存态并对齐 ARM64 移交态；<br>3) `0004` 在 `[0xD5100000, 0xD51FA000)` 依次绘制绿/橙/黄/青/白 5 阶段条带 | `br x1` 跳转 XNU `start.s` (`x0 = paddr(boot_args)`) | `r1-diag` 在实机停留在白色条带，证明已到达 `br x1` 前夕 (`S3` 视觉证据 `CONFIRMED`)；若 `ExitBootServices` MapKey 失配则重试或触发 Reset | `CONFIRMED` (`HANDOFF.md`, `0004-darwinboot-handoff-stages.patch`, `inputs/ci/prelink-51116968945/kernel/kernel.json`) |
| **7. XNU `start.s` (Pre-MMU -> Early MMU)** | Mach-O `_start` (`start.s`) | `x0 = paddr(boot_args)`；EL1、`MMU off`、`DAIF` masked；4 KiB 页 (`TB710FU_ARM64E_4K_USER_VA`) | 1) `0029` 绘制蓝条 `[0xD51FA000, 0xD5277000)`；<br>2) `0027` 直接写 PA `0xA2000000` (`DBGC` + `XNUMARK1 v2`)；<br>3) 配置 `T0SZ_BOOT=17` (TTBR0 L0)、`T1SZ_BOOT=26` (TTBR1 L1)、`BOOTSTRAP_TABLE_SIZE = 22 * 4KiB`；<br>4) `0029` 绘制黄条 `[0xD5277000, 0xD52F4000)` 后开启 MMU | MMU 开启并转入虚拟地址 `arm_init()` | `0029` 将 `LowExceptionVectorBase` 原 `b .` 死循环替换为白条 `[0xD5277000, 0xD52F4000)` + PSCI `0x84000009` 复位；`r1-auto` 实测 55s 自动复位回 Android `_a`（具体停机点 `UNKNOWN`，见 §5） | `CONFIRMED` (源码) / `SUPPORTED` (实机 55s 自动复位，缺 S4 日志) |
| **8. XNU `arm_init` -> `pmap` -> `bsd_init` -> DriverKit/Kexts** | `arm_init()` (MMU ON) | `boot_args` (`physBase`, `memSize`, `topOfKernelData`)、ADT 节点、prelinked kexts (`MH_FILESET`) | `0028` 调用 `ml_io_map(0xA2000000, 0x200000)` 映射 `Ramoops_Linux`；`pmap` 建立物理内存映射 (`~0x8C0004000..0xA00004000`)；`gpu-abi/0004` 启动从核前将 `cpu_ttep` 刷至 PoC | 启动主核调度、PSCI `CPU_ON` 拉起从核、挂载 `PackedRAMDisk`、初始化 `bsd_init` 与 USB CDC (`1209:0001`) | `native-dt-panic-region` + panic handler 写入 ramoops 并调用 `0x84000009`；**TB321FU 实机尚未进入此阶段 (`BLOCKED`/未验证)** | `SUPPORTED` (源码存在，TB321FU 实机未达 S4/S5) |

---

## 3. `ExitBootServices()` 前后 MMU、Cache、TLB 与内存所有权变化

| 维度 | `ExitBootServices()` 之前 (UEFI DXE / UniXNU) | `ExitBootServices()` 之后 (`DarwinEnter` -> XNU `start.s`) | 架构约束与风险 |
| :--- | :--- | :--- | :--- |
| **MMU 与页表** | UEFI 管理 1:1 恒等映射，`MemoryProtection` 开启（代码 RX / 数据 RW-XN，设备如 `Display_Reserved` 为 `WRITE_THROUGH_XN`，`Ramoops_Linux` 为 `UNCACHED_UNBUFFERED_XN`）。 | `DarwinEnter` 关闭 MMU 与 `SCTLR_EL1.{M,C}`，移交至 XNU `start.s` 时为 **MMU Off**。XNU 随后启用 4 KiB 页表：`T0SZ_BOOT=17` (47-bit 4 级 TTBR0 via `tb710fu_bootstrap_user_l0`)，`T1SZ_BOOT=26` (38-bit L1 TTBR1)。 | `CONFIRMED`：由于从 `MemoryProtection` 切换到无 MMU 再到 4 KiB XNU 页表，所有给 XNU 的 `boot_args`、ADT、Mach-O 代码段必须已刷回 PoC（Point of Coherency）。 |
| **D-Cache / I-Cache** | DXE 开启 D-Cache 与 I-Cache；`Display_Reserved` 写透（WT），`Ramoops_Linux` 非缓存（UC）。 | XNU `start.s` 与早期 `0027`/`0029` 在 **MMU Off (`SCTLR_EL1.M=0`)** 下运行：此时数据访存默认降级为 **Device-nGnRnE**（强序、非合并、必须对齐，或使用字节写如 `0027`），而指令取指在 `I=1` 时仍可能命中旧 I-Cache 除非失效。 | `CONFIRMED`：`0027` 特别使用字节写访问 `0xA2000000` 避开非对齐 Device-nGnRnE fault；`gpu-abi/0004` 要求在 `CPU_ON` 前对 `cpu_ttep` 显式 flush 至 PoC，因为从核在 MMU/D-Cache 关闭状态下醒来。 |
| **TLB** | UEFI ASID0 1:1 映射条目驻留 TLB。 | 切换 `TTBR0_EL1`/`TTBR1_EL1` 与 `TCR_EL1` 后必须执行 `tlbi vmalle1` + `dsb sy` + `isb` 防止旧 UEFI 映射残留导致别名或权限错误。 | `CONFIRMED` (ARM64 架构规范 + XNU `start.s` 流程)。 |
| **内存所有权** | UEFI `BootServices` 拥有 `BootServicesCode/Data`、`LoaderCode/Data`、`ConventionalMemory`；外部保留区标记为 `ReservedMemoryType` (`MEM_RES`)。 | `ExitBootServices()` 后 `BootServicesCode/Data` 释放，由 `DarwinBoot`/`UniXNU` 计算的 `boot_args` (`physBase`, `memSize`, `topOfKernelData`) 划归 XNU 托管；`Display_Reserved`、`Ramoops_Linux`、`TZApps_Reserved` 等保持保留态，不归入 XNU `physmap`。 | `CONFIRMED`：当前 `MemoryMapLib.c` 仅开放 5 GiB 临时 `RAM_High` + `RAM_Mid0/1` 等区间，`0xA2000000` 位于 `gPhysBase` (`~0x8C0004000`) 下方约 `32.47 GiB`，因此必须通过 `ml_io_map` 访问而非直接 VA 映射。 |

---

## 4. DarwinBoot 到 XNU 的 Handoff 契约

依据 `port/tb321fu/board.toml`、`port/tb321fu/firmware/patches/0004-darwinboot-handoff-stages.patch`、`inputs/ci/prelink-51116968945/kernel/kernel.json` 与 `inputs/candidates/r1-auto/manifest.json` (`CONFIRMED`)：

1. **寄存器契约 (`br x1` 瞬间)**:
   - `x0` = 物理地址 `paddr(boot_args)`（包含 `Revision`、`Version`、`virtBase`、`physBase`、`memSize`、`topOfKernelData`、`Video` 帧缓冲描述符、`deviceTreeP`、`deviceTreeLength`、`CommandLine` 等）。
   - `x1` = XNU `_start` 物理入口地址。
   - **架构状态**: EL1（ABL 未让出 EL2 控制权时的标准 guest/non-hypervisor 入口）、MMU 关闭、`DAIF` 全屏蔽、中断禁用。
2. **Prelink Mach-O 布局契约 (`kernel.json`)**:
   - 文件类型: `mach_o_filetype = 12` (`MH_FILESET`)，体积 `143278080` B (`823d8b65df862979c3a5d43b68cd7661db5eb341a3b576994dd7e473dd5740b3`)。
   - 虚拟地址基址: `collection_base = 0xfffffff007004000`，`collection_slide = 0x1f000000000`，`native_base = 0xfffffff00719c000`。
   - 链接能力: `usb_cdc_transport_linked = true`、`source_storage_linked = true`、`live_log_linked = false`。
3. **Kernel Command Line (`boot_args.CommandLine`) 与 RamDisk 契约**:
   - `r1-auto` 传入 `1001` B `boot_args`（受 `board.toml` 控制），包含：`timebase-hz=24000000`、`timebase-user=1`、`smp=1`、`armcpu-edge=1`、`armcpu-spi-ipi=1`、`armcpu-self-ipi=1`、`tb710fu-cdc=1`、`tb321fu-early-reset=2`。
   - RamDisk 模式: `packed_data_ramdisk = true`（`PackedRAMDisk` 逻辑卷 `128849018880` B = 120 GiB，data seed `21635232` B，SHA-256 `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467`），需注意避免与旧 `DBRDISK1` 路径混淆 (`T4_DARWINBOOT_EXECUTION_AUDIT.md`)。
4. **设备树 (ADT) 与外设预设**:
   - `boot_args.deviceTreeP` 指向平坦化的 Apple Device Tree (ADT)。当前候选镜像使用的 `kernel.macho.adt` 存在**阻塞性结构缺陷**（缺 `/arm-io/intc`、错误 `MPIDR`/cluster 与 `24 MHz` 时基、错误 `dram-size=0xC000000000`），详见 [PLATFORM_INTERFACE_CONTRACTS.md](PLATFORM_INTERFACE_CONTRACTS.md)。

---

## 5. 实机验证边界与 `r1-auto` 复位歧义说明

- **S2 (`CONFIRMED` on TB321FU_PRC)**: UEFI `51091908227` (`tb321fu-uefi-lzma-boot.img`, `3153920` B, SHA-256 `fed48adacad90391088d2afe58e52361f310a25174664c60eb80372db8f68766`) 已确认通过 ABL v4、BootShim、`0xA7100000` DXE 初始化、GOP `0xD5100000` 输出及 `SerialPortWrite` -> `0xA2000000` DBGC 日志输出 (`logs/uefi-lzma-last-kmsg-20261221.clean.txt`)。
- **S3 (`CONFIRMED` visual on TB321FU_PRC)**: `r1-diag` 在屏幕上呈现白色条带（对应 `0004-darwinboot-handoff-stages.patch` 最后一步，证明 `DarwinBoot` 已完成 `ExitBootServices()` 并执行到 `br x1` 前夕）。
- **S4 (`UNKNOWN` / 未达成)**: `r1-auto` (`40980480` B, SHA-256 `b25a2ba62ee17d56161c08500324c3a7162cbed61026635a61912280d529a533`) 在无人值守测试中于 55s 后通过 PSCI 自动复位回 Android `_a`，但 `last_size=65` 且未检出 `console-ramoops-0`。`r1-auto` 实际停机点为以下四种未区分假设之一（均为 `UNKNOWN`）：
  1. **早期异常触发 `LowExceptionVectorBase`** -> `0029` 执行 PSCI 复位（因当时尚未合入 `77b0dd5` 对 `x1-x3=0` 与 `0027` `x11 -> x12` 的修复，SMC 行为或日志写入可能异常）；
  2. **`0029` 主动检查点 `tb321fu_early_maybe_reset(2)`** 按 `tb321fu-early-reset=2` 策略执行了预期中的自复位；
  3. **TZ 在 PSCI 复位（或 ABL 冷/热复位）期间清除了/重置了 `0xA2000000` 或 `DBGC` 头**，使 Android 仅剩 65 B 头部/覆盖尾部；
  4. **XNU 未能覆盖/维持有效 DBGC 结构**，Android 启动后 `ramoops` 驱动识别失败或被早期输出覆写。
- **待验构建**: 基于 `77b0dd5` 的 CI `51124564023` 已修复 `0014`/`0029` PSCI `x1-x3=0` 及 `0027` `x11 -> x12` 寄存器错用，但尚未完成实机 S4 验证。
