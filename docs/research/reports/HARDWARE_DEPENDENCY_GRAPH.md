# HARDWARE_DEPENDENCY_GRAPH — TB321FU 硬件依赖图谱、初始化顺序与共享资源冲突

- **Task ID**: `RESEARCH-HARDWARE-001`
- **Target Device**: Lenovo Legion Y700 Gen 3 (`TB321FU` / `TB321FU_PRC`), SoC `SM8650-AB`
- **Baseline**: `ea4d7e92806d13cf9360357938d96c386ed9354f` (`main`), branch `research/hardware-001`

---

## 1. 全系统硬件与子系统依赖拓扑图

```mermaid
flowchart TD
    ABL["Qualcomm XBL / ABL (已启动 DRAM, UFS, eUSB2/C1, DSI0/1+KTZ8866, SPMI, AOP cmd-db)"] --> UEFI["UEFI: MemoryMapLib + SimpleFbDxe + Tb321fuKeyInputDxe + Tb321fuRamoopsDxe"]
    UEFI --> DB["DarwinBoot: ExitBootServices + 0xD5100000 GOP + boot_args"]
    DB --> XNU0["XNU start.s (0027 PA DBGC + 0029 PSCI 0x84000009 + 4K PageTables)"]
    XNU0 --> ARM["XNU arm_init -> ml_io_map(0xA2000000) -> GICv3/Timer -> SMP PSCI CPU_ON"]
    ARM --> BSD["bsd_init()"]

    BSD --> CDC_START["tb710fu_cdc_start() (CdcKernelTap 立即生效; Worker 按需延后 1500ms)"]
    BSD --> VFS["vfsinit() -> native_source_storage_start()"]
    VFS --> VROOT["SourceRootPolicies (ADT RootPolicies / VROOTB01)"]
    VFS --> UFS["NativeUfs (0x01D84000, Apps SMMU SID 0x60 Top-CB)"]
    VFS --> RAMBLK["NativeRamBlock (PackedRAMDisk data.dbr)"]
    VROOT --> APFS["APFS Root Auth & vfs_mountroot() (SHNGROOT v2 userdata)"]
    UFS --> APFS
    RAMBLK --> DATA["Data Volume + Firmlinks + Cryptexes + NGPUADD2 Addon"]
    APFS --> DATA

    BSD --> SVC["native_tb710fu_services_start() (在 exec launchd 之前提取 NGPUADD2!)"]
    SVC --> PSCI_RT["PE_halt_restart = PSCI 0x84000008/0x84000009"]
    SVC --> CPUFREQ["Tb710fuCpuFreq (EPSS + L3 + RSC TCS2 + TSENS2)"]
    SVC --> EN0["Tb710fuEthernet (虚拟 en0 -> clocksyncd)"]
    SVC --> INPUT["Tb710fuInput (SPMI Keys + KTZ8866 i2c10 + NT36523N spi4)"]
    SVC --> ADSP["Tb710fuAdsp [BLOCKED] (TCSR hwlock3 + SCM PAS + SMEM + SMP2P + GLINK)"]
    SVC --> A750_FW["tb710fu_a750_prepare_firmware() (校验 gmu/sqe/zap SHA-256)"]

    ADSP --> BATT["Tb710fuBattery / SMC (PMIC-GLINK)"]
    ADSP --> UCSI["QcomUcsi 2-Port + QcomAltmode + i2c6 Mux (PTN3222/PS5169/FSA4480)"]
    ADSP --> AUDIO["Tb710fuAudio (AudioReach + 2xAW882xx i2c8 + WCD9395 SWR1/2)"]
    ADSP --> SENS["Tb710fuSensors (FastRPC + QRTR + sensors.pack)"]

    CDC_START --> SMMU_USB["Apps SMMU SID 0x40 Bottom-CB (在 UFS Top-CB 完成后)"]
    SMMU_USB --> CDC_LIVE["DWC3 CDC COM5 Live (role==2 Device on C1)"]
    CDC_LIVE --> DISP_TH["cdc_display_thread (等 Root + settle)"]
    A750_FW --> DISP_TH
    DISP_TH --> A750_HW["tb710fu_a750_start() (kgsl-smmu 0x03DA0000 + GMU HFI + AGXAccelerator)"]
    A750_HW --> GOP_DRV["native_tb710fu_gop_display_start() (IOMobileFramebuffer + IODisplayConnect)"]
    UCSI --> OTG["Tb710fuOtg (AppleUSBXHCI <-> DWC3 CDC Role Switch + TLMM 58/29)"]

    DATA --> LAUNCHD["/sbin/launchd (PID 1)"]
    GOP_DRV --> WS["WindowServer (Desktop UI)"]
    EN0 --> WS
    A750_HW -.->|"可选加速 (无则CPU拷贝)"| WS
    INPUT -.->|"可选交互 (无则USB HID)"| WS
```

---

## 2. 分阶段依赖与严格初始化顺序

### 阶段 I：第一次启动目标（进入 XNU 后期初始化 `S4 -> S5 -> bsd_init`）
1. **必选硬依赖（按先后顺序）**：
   - **UEFI/BootShim**：`MemoryMapLib`（正确保留 `0xA2000000` ramoops、`0xD5100000` Display、SO/TZ/MPSS 区）-> `SimpleFbDxe` -> `Tb321fuRamoopsDxe` -> `UniXNURamDiskDxe` (`0006`) -> `DarwinBoot` (`ExitBootServices()` + PoC 刷写)。
   - **XNU Early (`start.s -> arm_init`)**：`0029` (`LowExceptionVectorBase` -> `PSCI 0x84000009` + `x1-x3=0`) -> `0027` (MMU-off `0xA2000000` DBGC marker) -> 4K 页表 (`T0SZ=17, T1SZ=26`) -> `0028` (`ml_io_map(0xA2000000)`) -> **ADT `/arm-io/intc` GICv3 (`0x17100000/0x17180000`) + 修复后的 CPU MPIDR (`0x000..0x700`) + 修正的 `dram-size`** -> `Generic Timer` (19.2 -> 24 MHz) -> PSCI `CPU_ON`。
2. **可选/可屏蔽硬件（首次启动建议关闭）**：
   - Display/DPU (`tb710fu-gop=0`)、Adreno 750 (`gpu-metal=0 gpu-power=0 gpu-addon=0`)、Touch/Backlight/Keys (`tb710fu-touch=0 tb710fu-backlight=0 tb710fu-keys=0`)、CPU/GPU DVFS (`tb710fu-cpufreq=0`)、USB OTG (`tb710fu-otg=0`)、ADSP/Audio/Wi-Fi/BT/Sensors/Camera/Iris33。
   - **UFS (`native-source-storage`)**：若首次只验证到 `bsd_init()` / 早期 IOKit 注册（或使用临时 RAM root），可设 `native-source-storage=0` 排除 SMMU 接管干扰；若首次即须越过 `vfs_mountroot()`，则成为强依赖（当前受 `C2` 缺口阻塞）。

### 阶段 II：第二次启动目标（进入 macOS 用户空间：Headless vs Desktop）
1. **Headless 用户空间（`/sbin/launchd` + 基础守护进程）最小硬件链**：
   - 阶段 I 全链路 + **Storage/VerifiedRoot/APFS 完整链**（`NativeUfs` `0x01D84000` + SMMU `SID 0x60` -> `SHNGROOT v2` `userdata` -> `NativeRamBlock` `data.dbr` -> `RootPolicies`/`TrustCache` -> APFS root mount -> `Data`/`Cryptex` -> `launchd`）+ **SoftwareAES/AKS**（`Macos27Services.cpp`）+ **PSCI `PE_halt_restart`** + **Dummy `en0` (`Tb710fuEthernet.cpp`)** + 强烈建议开启 **`CdcXnu`（加有界 panic 超时）** 以获取用户空间交互壳与日志。
2. **Desktop 用户空间（`WindowServer` 亮屏可用）附加硬件链**：
   - 在 Headless 基础上增加：**`GopDisplay` (`NativeLegacyDisplay` + ABL 活跃扫描输出 `0xD5100000`, `tb710fu-gop=1`)** + **`Tb710fuEthernet` (`en0` 供 `clocksyncd`)**。
   - 推荐紧随其后按序打开：**`Tb710fuInput`**（先修复 `Tb710fuKeys` + `NT36523N` 90° 旋转/CSOT FW + `KTZ8866` 背光）-> **`Tb710fuCpuFreq`**（`mode=1` 读探针 -> `mode=4` 提频）-> **`Tb710fuA750` (`NativeMetal`)**。

---

## 3. 关键共享资源、仲裁与硬件耦合冲突表

| 共享资源 / 总线 | 竞争方（Consumer） | 冲突风险 | 现有/规划仲裁机制 |
|---|---|---|---|
| **Apps SMMU (`0x15000000`)** | 1) ABL `Display` (`0x1C00/0x1C02`)<br>2) `NativeUfs` (`0x60`)<br>3) `CdcXnu`/`Otg` (`0x40`)<br>4) `Wi-Fi` (`0x1400/0x1401`)<br>5) `Camera` (`0x800/0x820`)<br>6) `Sensors` (`0x1003..`)<br>7) `Iris33` (`0x1940/0x1947`) | QHEE `USFCFG=1` 禁止 `BYPASS`；SMR/CB 编号碰撞会导致正在传输的外设 SMMU Context Fault；未映射 `0xD5100000` 会黑屏/DPU 异常 | • `NativeUfs` (`0x60`) **自顶向下**占高位 CB/SMR `127`（保留顶部 8 个 CB）；<br>• `CdcXnu` (`0x40`) 在 `native-source-storage=1` 时 **延迟 1500 ms** 再**自底向上**占低位 CB；<br>• 其余外设必须在 `UFS` 与 `CDC` 之后通过统一 SMR/CB 分配器申请空槽 |
| **单一 `usb_1` 控制器 (`0x0A600000`)** | 1) `CdcXnu` (Device)<br>2) `Tb710fuOtg` (Host)<br>3) **C1 (长边口) vs C2 (短边口)** | Host/Device 并发抢占 `usb_1` 会破坏 DWC3 事件环；`TLMM 58` 切错口会直接切断 C1 调试线；未读 `TLMM 29` 会导致 C1 USB3 枚举失败 | • 启动期锁定 `TLMM 58 = 0`（C1）；<br>• `Tb710fuOtg` 须经 `tb710fu_cdc_yield_to_host()` / `reclaim_from_host()` 互斥接管（目前默认应先保持纯 Device `CdcXnu` 或纯固定 Host） |
| **PM8550 LDO15B (`vreg_l15b_1p8`, 1.8 V)** | `WCD9395`、`WCN7850`（Wi-Fi & BT）、`ptn3222@4f`、`fsa4480@43/42` | 任一驱动休眠/出错关闭 `l15b` 将直接掉线另一子系统（如关音频/摄像头导致 Wi-Fi 掉电或 Type-C I2C 失联） | 标为 `always-on` / LPM-in-suspend，禁止子驱动私自下电（`dts:1918`, `Tb710fuCamera.cpp:11`） |
| **WCN7850 PMU (`wlan_en`/`bt_en` + `RF_CLK1` + LDO0..9)** | `WCN7850 Wi-Fi` (`tlmm 16`) vs `WCN7850 BT` (`tlmm 17`) | 蓝牙初始化或关闭时若误拉低 `WLAN_EN` 或关停 `RF_CLK1` / `vreg_s4i`/`l15b`，会引发 Wi-Fi PCIe 链路崩塌 | 必须实现共享引用计数仲裁器（参考 `UniXNU-tb710fu` `WcnPmu`），禁止单方关断公共供电 |
| **`NGPUADD2` RAM Addon 生命周期** | `Tb710fuA750`, `Tb710fuAdsp`, `Tb710fuAudio`, `Tb710fuSensors`, `Tb710fuIris` | `kern_exec.c` 在首次 `execve /sbin/launchd` 时调用 `native_gpu_addon_release()` 回收物理页 | 上述所有驱动的固件提取与 SHA-256 校验 **必须在 `Macos27Services.cpp` (`bsd_init` 同步阶段) 完成**，禁止推迟到后台异步线程读取 Addon |
| **Display Panel (`tlmm 72/73/133`) vs Touch (`tlmm 161/162`)** | `NT36523` DDIC 与 `NT36523N` 触控芯片 | 两者供电与复位在面板端耦合；若后续冷重设面板 `tlmm 133` 而不重新下载触控固件，触控 SRAM 丢失 | 启动阶段 `USE_CUSTOM_DISPLAY_DRIVER=0` 不重设 `tlmm 133`；未来深度休眠唤醒顺序必须先起 Panel 再复位加载 Touch FW |
| **`RSC DRV2` (`0x17A20000`) & `cmd-db` (`0x81C60000`)** | `Tb710fuA750` (TCS 0) vs `Tb710fuCpuFreq` (TCS 2) vs `CdcXnu` | 无锁并发写同一 TCS 或 `MemoryMapLib.c` 误把 `cmd-db` 标为常规内存会导致数据损坏或总线超时 | 分配独立 TCS 槽位（TCS 0 归 GPU、TCS 2 归 CPU/DDR + `tb710fu_rpmh_tcs2_lock`）；`MemoryMapLib.c` 须明确核查 `0x81C60000` 保留态 |
| **`PIL_Reserved` (`0x9B000000..0xA1F80000`) & `cdsp_region` (`0x9CA00000`)** | `gen70900_zap` (`0x9B09A000`), `lost_reg_mem` (`0x9B09C000`), `video_mem` (`0x9BB00000`), `adsp_dtb` (`0x9DE80000`), `adsp` (`0x9DF00000`), `Sensors FastRPC` (`0x9CA00000`) | `Sensors` 与 `CDSP` 若共享 `0x9CA00000` 会冲突；部分区域未在洁净 live FDT 精确定界 | 以洁净 live FDT 的 `/reserved-memory` 为唯一权威边界后再启用对应 PAS/FastRPC 驱动 |
