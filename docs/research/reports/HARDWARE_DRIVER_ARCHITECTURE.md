# HARDWARE_DRIVER_ARCHITECTURE — TB321FU 核心硬件驱动架构与 Q1–Q12 深度剖析

- **Task ID**: `RESEARCH-HARDWARE-001`
- **Target Device**: Lenovo Legion Y700 Gen 3 (`TB321FU` / `TB321FU_PRC`), SoC `SM8650-AB` (`pineapple`, 8-core, 12 GiB LPDDR5X, 256 GiB UFS 4.0)
- **Baseline**: `ea4d7e92806d13cf9360357938d96c386ed9354f` (`main`), branch `research/hardware-001`
- **Purpose**: 为 EP-3（Core Hardware Driver Stack）提供各子系统 Q1–Q12 完整技术依据、Linux 通用协议与 Qualcomm 私有边界、IOKit/DriverKit 接口模型、许可证边界及待修复的 TB710FU 残留缺陷。

---

## 0. 全局外部参考与许可证基线（Q5 统一引用）

| 参考仓库 / 组件 | URL | 固定版本 / Commit SHA | 许可证（实查结果） | 对 EP-3 合入约束 |
|---|---|---|---|---|
| **本仓库 (`y700-macos`)** | `https://github.com/ainexur68/y700-macos.git` | `ea4d7e92806d13cf9360357938d96c386ed9354f` | `BSD-2-Clause-Patent` (`port/tb321fu/package/*`), `MIT` (`BootWatchdogPolicy.c`), `BSD-3-Clause` (DTS) | 4 KiB 内核页面；遵循 `AGENTS.md` 零写入与无人值守复位规则 |
| **`UniXNU/UniXNU`** | `https://github.com/UniXNU/UniXNU.git` | `0c1bac3d51a3009dca1708b15a5198f4b43d057a` (`upstream.lock.json`)；快照 `f6d2ecb` | `BSD-2-Clause-Patent` (`upstream/UniXNU/LICENSE`) | 框架核心；保留版权与专利条款 |
| **`apple-oss/xnu` & `IOStorageFamily` & `IOHIDFamily`** | `https://github.com/apple-oss-distributions/xnu.git` 等 | `xnu@ac9718fb` (`xnu-12377.121.6`), `IOStorageFamily@7edb88fb`, `IOHIDFamily@e31e90a2` (`unixnu.lock`) | `APSL-2.0` | **严禁静态链接 `GPL-2.0-only` 代码**；DriverKit/动态 Kext 当前不可用（`KextCount=0`） |
| **`UniXNU/ShengUfs`, `VerifiedRoot`, `RamBlock`, `ArmSmmu4K`, `GopFramebuffer`, `DarwinBoot`** | `https://github.com/UniXNU/<name>.git` | `ShengUfs@8f7ea0f2`, `VerifiedRoot@974f043d`, `RamBlock@847e7207`, `ArmSmmu4K@caa70b01`, `GopFramebuffer@46de7847`, `DarwinBoot@5243c68e` | `BSD-2-Clause-Patent`（子模块根需在拉取后逐项核验） | 构建成 `.a` 静态归档并推迟 `__mod_init_func` (`__mod_deferred`) |
| **`UniXNU/Adreno740` & `UniXNU/NativeMetal`** | `https://github.com/UniXNU/{Adreno740,NativeMetal}.git` | `Adreno740@fabdf173`, `NativeMetal@db624fa1` (referenced in `UniXNU-tb710fu`) | `Adreno740`: `BSD-2-Clause-Patent`；**`NativeMetal`: `UNKNOWN`（本地为空目录，未核对 LICENSE）** | 合入用户态 Metal 前必须核实 `UniXNU/NativeMetal` 许可证与固定 commit |
| **`limingerf/UniXNU-tb710fu` & `unixnu-tb710uefi`** | `https://github.com/limingerf/{UniXNU-tb710fu,unixnu-tb710uefi}.git` | `UniXNU-tb710fu@58abced6`, `unixnu-tb710uefi@b6523b4d` | **无仓库根 LICENSE 文件**；单文件多带 `BSD-2-Clause-Patent`（例外：`Ath12kWifi` 为 **`GPL-2.0`**，`qcom-iris` 为 **`GPL-2.0-only`**，`CdcAcmProtocol`/`CdcLogRing` 缺 SPDX 头） | `Tb710fu*` 为 8 GiB / 6 核 / `3200×2000` 参考；合入前须补全授权与去除 TB710FU 硬编码；GPL 组件需隔离评审 |
| **`breezeczz/UniXNU-caihong`** | `https://github.com/breezeczz/UniXNU-caihong.git` | `d573282f5314186a851854a41bdc681a821837d5` | `BSD-2-Clause-Patent`（`iris33/PadIrisClock.c` 等为 `GPL-2.0-only`） | OPD2404 SM8650 **16 KiB 页**实现；可借鉴 DPU/AW882xx/TSENS 模式，不可直接照搬 16K/面板常量 |
| **`yzddmr6/onepluspad-2pro-macos`** | `https://github.com/yzddmr6/onepluspad-2pro-macos.git` | `9cf8c02e3e55944c7bd1beb09182308bb33dbba2` (`v0.13.1`) | `BSD-2-Clause-Patent`（REUSE 全标注；注意 `Aw88261.cpp`/`Wcd9390.cpp` 为 **`GPL-2.0-only`**） | SM8750 (`erhai`) 兄弟平台；`SmmuTakeover.h`, `ErhaiBacklight`, `ErhaiAdsp`, `QcomMdt` 架构参考极佳，禁止直接用 SM8750 基址 |
| **`enij90/armada-tb321fu`** | `https://github.com/enij90/armada-tb321fu.git` | `be69b5721fe5e72f9557eecfdff93644ce6e0bea` | `GPL-2.0-or-later` / `Apache-2.0` (`LICENSE.md`)；DTS 为 `BSD-3-Clause`；内核补丁 `GPL-2.0`；`als-bridge` `GPL-3.0-or-later`；libcamera YAML `CC0-1.0` | **Linux 硬件事实权威参考（与本仓 DTS 逐字节一致）**；GPL 内核代码严禁直接拷入 XNU，须清洁室重写寄存器逻辑 |
| **`GUF296/tb321fu-linux`** | `https://github.com/GUF296/tb321fu-linux.git` | `093591adae09ab9e809c37f12f7849c0024707da` | `MIT`（元仓库脚本） | 验证 TB321FU Linux 7.1/7.2 可用状态与 SNS/Audio/Haptics 生态依赖 |

---

## 1. 跨模块通用接入模式：为什么必须采用静态归档 + 运行时 PAC Vtable 劫持

- **现状约束（`CONFIRMED`）**：`DarwinBoot@5243c68e` 强制 `KextCount = 0`，当前无 macOS System KernelCollection 与动态 `kextd`/DriverKit dext 加载链（`MACOS_SYSTEM_DEPENDENCY_MATRIX.md` §B）。
- **已验证架构方案（`SUPPORTED`）**：
  1. **静态归档延迟构造（`defer_constructor`）**：将板级驱动编成 `libTb710fu*.a`，通过 `build-tb710fu-*.py` 把 Mach-O `__mod_init_func` 重命名为 `__mod_deferred`（避免 XNU 极早期静态全局构造崩在 `OSMetaClass` 之前），待 `bsd_init()` 之后由 `OSMetaClass::preModLoad` / `postModLoad` 显式注册元类（如 `build-tb710fu-macos27-services.py:33-69`, `Macos27Services.cpp:230-260`）。
  2. **运行时 PAC Vtable 克隆（`arm64e`）**：由于无法在构建期链接 Apple 专有 Kext 头文件（`IOMobileGraphicsFamily`、`IONetworkingFamily`、`AppleUSBXHCI`、`IOCryptoAcceleratorFamily`、`IOGraphicsFamily`），驱动在运行期从 prelinked kernel 提取目标家族的 `gMetaClass`、实例大小 `getClassSize()` 与 `vtable`（如 `legacy-display-26C5035r.json` 483 槽位、`net-ether-26C5035r.json` 400 槽位、`Tb710fuOtgAbi.h` 427 槽位），逐槽使用 `ptrauth_auth_and_resign` 重签名并仅覆写必要虚函数。
  3. **DriverKit 与用户态接口定位**：
     - 硬件底层驱动（UFS、DWC3、USB OTG、SPI4 Touch、I2C Backlight、A750 KMD、ADSP、Wi-Fi/BT、CamSS）**全部采用内核态 IOKit / 内核线程**（非 DriverKit）。
     - 用户态仅在 Apple 系统规范要求的扩展点对接：**Metal**（`NativeAdrenoMetal.bundle` via `AGXAccelerator`）、**CoreAudio**（`AudioServerPlugIn` via `IOAudioDevice`）、**VideoToolbox**（`VtParavirt` via `AppleAVD`）、**AppKit/sysctl**（`BrightnessPanel.m` via `kern.tb710fu_brightness`）、**Wi-Fi 管理**（`wpa_supplicant` helper）。

---

## 2. 分模块架构与 Q1–Q12 详细分析

### 模块 A：Display（GOP/Framebuffer、DPU 10.0、Dual DSI C-PHY + NT36523、KTZ8866）

- **A1 GOP / SimpleFB**：
  - **Linux vs Qualcomm**：UEFI `SimpleFbDxe` 为 EDK2 通用框架；macOS `NativeLegacyDisplay` (`UniXNU/GopFramebuffer@46de7847`) 为 Apple `IOMobileFramebufferLegacy` 兼容层，借助 `boot_args.Video` 与只读 `0x0AE01000` MDP 寄存器做帧节拍控制（`GopDisplaySupport.cpp:995-1060`）。
  - **TB321FU 现存代码缺陷 (`CONFIRMED`)**：
    - `GopDisplayStart.cpp:47-84` 已将 EDID 改为 `1600×2560`（虽第 46 行注释仍写 `3200x2000`），但 `GopDisplaySupport.cpp:1331-1431` 与 `build-tb710fu-gop-display.py:669` 仍残留 TB710FU `NT36532` 的 `htotal=589/491`、`vtotal=2260` 切频代码。
    - `board.toml` 虽设 `vsync=60`、`dpu-scanout=2`，但 `0012-tb710fu-dpu-scanout.patch` 仅解析 `tb710fu-dpu-scanout`，且 `CONFIG_XNU_NATIVE_UFS=n` 使 `ShengUfs` 未编入，故目前不存在真正 DPU 直扫，全靠 CPU 拷贝进 `0xD5100000`。
  - **Cache 一致性边界**：UEFI 设 `Display_Reserved` 为 `WRITE_THROUGH_XN`，XNU `0029` pre-MMU 以 `Device-nGnRnE` 写诊断条，XNU `gpu-abi/0002` 将 `[0xD5100000, 0xD7C00000)` 改标为 `WRITECOMB | SH_OUTER_MEMORY`（`pmap.c`）。跨阶段交接必须确保缓存刷至 PoC。
  - **Test/Fallback**：`check-gop-display-abi.py` + `check-gop-display-layout.py`（`gop_display_layout_test.c`）已可主机校验 483 槽位 ABI 与 latch 竞争；`tb710fu-gop=0` 可彻底降级为 headless。

- **A2 MDSS / DPU 10.0 & A3 Dual DSI C-PHY + NT36523 (BOE / CSOT)**：
  - **Linux vs Qualcomm**：Linux `drm/msm/dpu1`（`dpu_10_0_sm8650.h`）+ `panel-novatek-nt36523.c`（`armada` `0803/0810/0811/0813/0839`）为开源 KMS 框架，而 NT36523 DCS 初始化表、DSC v1.1 参数（`pic_width=1600`, `slice_width=800`, `slice_count=1/link`, 8 bpc/8 bpp）与 C-PHY 时序 `[00 00 00 00 23 22 08 19 08 02 04 00 00 00]` 为面板/高通专有导出参数。
  - **关键板级约束 (`CONFIRMED`)**：TB321FU 使用 **3-lane C-PHY**（非 TB710FU 4-lane D-PHY），物理竖屏 `1600×2560`（`rotation=<90>`）；`mdss_dsi0` 为主、`mdss_dsi1` 从属 `dsi0_phy` 时钟；CSOT 面板低于 60 Hz 存在硬件花屏缺陷（`0811`/`0839` 限定 CSOT 最低 60 Hz，BOE 40 Hz，最高 165 Hz `1088159` kHz）。
  - **架构建议**：阶段 1/2 严格保持 `USE_CUSTOM_DISPLAY_DRIVER=0` 复用 ABL 亮屏；阶段 3 若引入 `UniXNU-caihong` 风格 DPU 直接扫描，须从 `PadDpu*`（16 KiB/OPD）重构为 4 KiB SMMU L3（SID `0x1C00/0x1C02`）与 `1600×2560` 时序，且不可混用 `0803` GPL 代码（须清洁室配置表）。

- **A4 KTZ8866 背光 (`&i2c10` @ `0x11`)**：
  - **Linux vs Qualcomm**：`ktz8866.c` 为标准 I2C 驱动；GENI QUPv3 SE2 (`0x00888000`) 与 GCC Wrap2 vote (`0x00152010`) 为 Qualcomm 私有，macOS `Tb710fuBacklightPm.cpp` 同时支持 GENI FIFO 与开漏 TLMM GPIO 8/9 bit-bang（~100 kHz）双通道。
  - **已发现缺陷 (`CONFIRMED`)**：`Tb321fuKtz8866.h`（`0xD3 -> 0xDA` 线性化 + `level 20 -> code 3` 下限，`tb321fu_hw_host_test.c` 已测）已接入 `Tb710fuBacklightPm.cpp`，但 `Tb710fuBacklightCore.h` 仍残留 SY7758 `4080` 量程注释，且驱动依赖 ABL 维持 `tlmm 87`（`HWEN`）为高。`onepluspad-2pro-macos` 的 `ErhaiBacklight` 提供了更完整的 `IOPowerDriver` 休眠/唤醒参考。

---

### 模块 B：GPU（Adreno 750v2 + GMU + NativeMetal）

- **架构与协议边界**：
  - Linux 采用 `drm/msm/adreno`（`a7xx_catalog.c` / `a6xx_gmu.c`）+ `qcom_scm` + `qcom_llcc`；macOS 采用 UniXNU `Adreno740@fabdf173` + `ArmSmmu4K` + `Tb710fuA750Driver.cpp`（9 阶段有序上电：`NGPUADD2` 解包与 SHA-256 校验 -> RPMh `cx/mx` -> GPUCC -> GMU PLL1 520 MHz -> GMU SMMU CB1 SID 5 -> GMU CM3 ELF + HFI v2.6.1 -> OOB `GPU_SET` -> GPU SMMU CB0 + LLCC SCID 9/11 + ZAP PAS 13 `0x9B09A000` -> `AGXAccelerator` 发布 + `TSENS2` DCVS）。
  - 用户态为 **零 Vulkan** 的 `NativeMetal`（AIR -> NIR -> IR3 -> PM4，`NativeAdrenoMetal.bundle` 经 `gpu-abi/0003` `bindfs` 挂载至 `/System/Library/Extensions/`）。
- **现实限制与 TB321FU 缺口 (`CONFIRMED`)**：
  1. `ShengGmuSource.h` 与 `Tb710fuA750ZapSource.h` 中嵌有 **TB710FU 固件大小与 SHA-256**（`gmu_gen70900.bin` 78,588 B、`gen70900_sqe.fw` 85,364 B、`gen70900_zap.mbn` 12,088 B）及 `acd_present=0`（TB321FU DTS `opp-903000000` 声明 `qcom,opp-acd-level=<0x882a5ffd>`），尚未与 TB321FU 原厂 `vendor_firmware` 逐字节校验（`backups/` 本轮未读）。
  2. `port/tb321fu/patches/native-metal/` 仅有 `0001..0019`（`UniXNU-tb710fu` 有 `0001..0048` + `build-tb710fu-native-metal-v2.py`），且上游 **`UniXNU/NativeMetal` 仓库许可证在本仓本地 `UNKNOWN`**。
  3. 硬件约束：`kOutputLimit = 1ULL << 36`（36-bit PA），`ACTLR = 0x32b`，须通过 `qualifyCoherence()` 验证双向 IO 一致性。
  4. **第一次/第二次启动判定**：首次进入 XNU 后期（S4/S5/`bsd_init`）**绝对禁止启用**（`gpu-metal=0 gpu-power=0 gpu-addon=0`）；第二次进入 macOS headless 不需要，桌面亦可先通过 CPU-copy `GopDisplay` 启动后再独立启用 GPU。

---

### 模块 C：Storage（UFS Controller/PHY + `ShengUfsPort` + `VerifiedRoot` + APFS）

- **协议与接管边界**：
  - Linux 采用通用 JEDEC UFSHCI + `ufs-qcom` + `phy-qcom-qmp-ufs`；macOS 完全跳过高通专有 UEFI `UFSDxe`（`TB321FU_ENABLE_UFS=0`），由 `ShengUfsPort@8f7ea0f2` 在 `bsd_init()` 阶段直接接管 ABL 已点亮的 UFSHCI 4.0（`0x01D84000`）/PHY（`0x01D80000`）/GCC（`0x00177000`）。
  - **Apps SMMU 分配铁律 (`CONFIRMED`)**：因 QHEE `USFCFG=1` 将 `S2CR.TYPE=BYPASS` 强转 `FAULT`，`planUfsSmmu()` 强制从顶部 Context Bank 向下分配（预留顶部 8 个 CB 与 SMR 槽位 `127`）给 UFS `SID 0x60`，与自底向上分配的 USB `SID 0x40` 物理隔离；UFS 提交前 `CdcXnu` 必须等待 `1500 ms` 避开并发 SMMU/GCC 争用（`CdcXnu.c:1798-1806`）。
- **UFS -> APFS -> Root Mount 契约与阻塞项 (`CONFIRMED`)**：
  - 链路：`SourceStorage.cpp` -> 加载 `IOStorageFamily`（检查 `sizeof(IOBlockStorageDevice)==0x90`）+ `apfs` -> `SourceRootPolicies` 验证 `VROOTB01`（`RootAnchor` RSA-3072 公钥）-> `NativeUfs` 发布 GPT `userdata`（`LBA 3613096..60884986`, ~218.5 GiB）内的 `SHNGROOT v2` (`OS`/`SystemOS`/`App` `IOMedia` + `*.vroot` 4K 块哈希表）-> `NativeRamBlock` 发布 `PackedRAMDisk` (`data.dbr` 稀疏容器) -> `vfs_mountroot()` 匹配 `84581E99-...` 并经 `FSIOC_AUTH_FS` 调用 `native_verified_block_root_authorized()` 放行 -> `load_init_program()` 挂载 Data 卷与 firmlinks/cryptex 视图。
  - **当前 4 项硬阻塞 (`BLOCKED`)**：① ADT 缺 `/chosen/memory-map/RootPolicies`（16 B）；② payload FAT 缺 `kernel.macho.vroot`（1,712 B）；③ 云端 `userdata-root-50805173259.zip` 为 `SHNGROOT v1`（缺 136.4 MiB `*.vroot` 表）且 `prepare_userdata_owner_policies.py` 仍指向 TB710FU run；④ 缺 `0015-atomic-slot-count`/`0016-stream-prdt` UFS 补丁同步及 `TrustCache`/`GpuAddon`。
  - **不可降级性**：一旦开启 `native-source-storage=1`，接管/认证任一环失败均 fail-closed panic（经 `0014` 触发 PSCI `0x84000009` 热复位），不可跳过签名校验，亦不可在运行时半途回滚 UFS 队列。

---

### 模块 D：USB（DWC3 + 双 Type-C 复用 + CDC 调试 + OTG）

- **单控制器双 Type-C 硬件架构 (`CONFIRMED` DTS & `armada` `0807/0841/0848/0849`)**：
  - TB321FU 仅有 **1 个 `usb_1` DWC31 控制器（`0x0A600000`）+ eUSB2 PHY（`0x088E3000`）+ QMP Combo PHY（`0x088E8000`）**，通过外围芯片服务 C1（长边）/ C2（短边）双口：
    - `TLMM 58`（`c2-select-gpios`）：`0` = C1（默认），`1` = C2；
    - `TLMM 29`（`secondary-audio-detect-gpios` / C1 方向检测）：仅固件对 DP 报告方向，普通 USB3 须读 `TLMM 29` 才可切 SuperSpeed lanes（`0849`）；
    - `&i2c6` 外围：`ptn3222@4f`（C1 eUSB2 repeater，`param-override-seq-c1`）、`ps5169@30`（USB3/DP retimer，芯片 ID `0x6987`）、`fsa4480@43`（C1 SBU）与 `fsa4480_sub@42`（C2 SBU）。
  - **与现有 `port/tb321fu` 代码的实质差距 (`CONFIRMED`)**：
    1. `QcomUcsi.h:16` 写死 `connectors = 1`；`Tb710fuPower`/`Tb710fuOtg` 全无 `&i2c6` 驱动与 `TLMM 58` 双口仲裁逻辑；
    2. `CdcXnu.c` 硬编码 `1209:0001 / TB710FUCDC001` 且采用 TB710FU 的 PM8550B 调参（`0x51=0x08/0x54=0x03/0x57=0x05` vs TB321FU DTS `0x0d/0x06/0x07`）；
    3. `Tb710fuOtg.cpp`（包装 `AppleUSBXHCI` 427 槽位）缺少 TB321FU `0848` 的 `host-ss-powerup-quirk`（清除 `PIPE_UTMI_CLK_SEL | PIPE3_PHYSTATUS_SW`）与 `host-usb2-phy-reinit-quirk`；
    4. **无人值守风险**：`CdcXnu.c:2280-2303` 在 `adopted=1` 后触发 panic 会进入**无超时死循环** `tb710fu_cdc_panic_loop()`；若用于无人值守测试，须先增加超时后落回 `PSCI 0x84000009`（当前阶段因未入 `bsd_init`，`0014` 直接走 `PSCI 0x84000009`）。
- **调试与恢复结论**：早期 S4/S5 主日志与 USB 可恢复通道 **必须依赖 `0xA2000000` ramoops + `0029` `PSCI 0x84000009`**，而非尚未实测的 `CdcXnu`。

---

### 模块 E：Touch / Input（NT36523N、实体按键、AW86937 线性马达）

- **E1 NT36523N 触控与手写笔 (`&spi4` @ `0x00A90000`, `9.6 MHz`)**：
  - **Linux vs Qualcomm**：QUPv3_1 SE4 GENI SPI 与 GCC vote（`0x00152008` bit 26）属 Qualcomm 私有；Novatek 帧协议（`EVENT_BUF 0x02FD00`、`SWRST_N8 0x03F0FE`、`SPI_RD_FAST 0x03F310`）属芯片商协议；macOS 经 `IOHIDDevice` 上报标准多点触控与主动笔报文。
  - **严重错配缺陷 (`CONFIRMED`)**：`Tb710fuNvt.c:150` 已支持 `NT36523N`（`0x23 0x65 0x03`）且 `Tb321fuTouchConfig.h` 已定义 CSOT/BOE 固件名与 90° 旋转映射，但 `Tb710fuHid.h:37-38`、`Tb710fuNvt.h:59` 与 `Tb710fuInputProbe.cpp:251,1581,2890` **仍硬编码 TB710FU 的 `3199×1999`、`32000×20000` 笔坐标与 `novatek_nt36532_fw.bin`**，且未调用 `Tb321fuTouchConfig.h`！必须在阶段 3 启用触控前修复。
- **E2 实体按键 (`PMK8550 PON 0x13` + `PM8550 GPIO6 0x8D`)**：
  - UEFI `Tb321fuKeyInputDxe` 已在 TB321FU 实机验证（S2），但 `Tb321fuSpmiKeys.h` 音量键映射与横屏 DTS 相反；XNU `Tb710fuKeys.c` 反而已对齐 DTS 横屏习惯（`RESIN -> VOL_UP`, `GPIO6 -> VOL_DOWN`）。
- **E3 双线性马达 `AW86937` (`&i2c7` `0x5a/0x5b`)**：
  - 无任何 UniXNU 驱动（`UniXNU-caihong/PadHaptics.cpp` 为 SPMI PMIC 马达，不兼容）；`&i2c7` MMIO/时钟须从 `sm8650.dtsi`/live FDT 补充；`armada` `0816/0840` 为 `GPL-2.0`，仅可参考重置 `DRIVE_EN` 时序与增益上限 `<= 0x80`。第一、二次启动均不需要。

---

### 模块 F：Power / Thermal（SPMI、PMIC-GLINK/`battmgr`、TSENS、GCC/RPMh/PSCI、CPU/GPU DVFS）

- **最小限度安全读取 vs 完整控制的严格分层 (`CONFIRMED`)**：
  1. **只读遥测层（低风险，可提前）**：
     - **SPMI Observer (`0x0C440000`)**：只读 `0x1310`/`0x8D10` 按键或 PMIC 状态，不触发 `EE=0` 越权 bus fault。
     - **TSENS2 (`0x0C22A000`)**：只读 GPU 温度传感器 `SN_STATUS(1..8)`（TZ 保留硬件 `95°C` 保护，绝不配置 Linux `0204` 阈值中断避免休眠风暴）。
     - **CPU EPSS 只读探针 (`tb710fu-cpufreq=1`)**：仅解析 LUT 与 `PERF_OL`，不改写电压/频率与 `RSC TCS2`。
     - **ADSP PMIC-GLINK 仅读 (`Tb710fuBattmgr`)**：只请求 `BAT_INFO`/`BAT_STATUS`，不发送充电限流或 Huaqin `0x60/0x61` 控制指令。
  2. **完整控制层（高风险，须实机前置验证后再启用）**：
     - `tb710fu-cpufreq=4`（写 4 域 EPSS + L3 + `RSC TCS2` DDR/CNOC BCM，须先验证 `0x81C60000` `cmd-db` 与 `MemoryMapLib.c` 一致性）、RPMh `cx.lvl`/`mx.lvl` 调压、ADSP `battmgr` 充电控制、完整深度休眠（`platform-sleep`）。
- **TB321FU 特有差异 (`CONFIRMED`)**：
  - `Tb710fuCpuFreq.cpp` 已适配 SM8650-AB **8 核 4 簇**（2×A520 `0x000,0x100` + 3×A720-H `0x200..0x400` + 2×A720-L `0x500,0x600` + 1×X4 `0x700`）；但 `TCSR hwlock3`（`0x01F43000`）仅在 `UniXNU-tb710fu/Tb710fuAdsp.cpp`，尚未入库。
  - `Tb710fuBattmgr.c` 须对照 `armada` `0832`（电流正负号）/ `0856` / `0905` 核对 TB321FU `battmgr.jsn` 属性 ID；且当前因 `Tb710fuAdsp` 缺失而在 `Tb321fuOptionalStubs.cpp` 安全降级（不发布虚假 0% 电量以免 `powerd` 立即关机）。

---

### 模块 G：Audio（ADSP/AudioReach、2× AW882xx、WCD9395）

- **板级拓扑 (`CONFIRMED` DTS)**：
  - `&sound`（`Lenovo-Y700-TB321FU`）= `SECONDARY_TDM_RX_0`（2× `aw882xx_smartpa` @ `&i2c8` `0x34/0x37`，`tlmm 120/128` 复位，`tlmm 121..124` TDM1 8-slot 32-bit `12.288 MHz`）+ `RX_CODEC_DMA_RX_0` / `TX_CODEC_DMA_TX_3`（`WCD9395` @ `&swr1 0,4` / `&swr2 0,3`，`tlmm 107` 复位）+ `DISPLAY_PORT_RX_0`。DTS 中 `&swr0` 下的 `WSA8845` 为未引用的残留节点。
- **可复用与许可证陷阱 (`CONFIRMED`)**：
  - `UniXNU-tb710fu` 为 4× `AW88461`（不兼容），但其 `Tb710fuAdsp`、`Tb710fuAudioReach.c`、`Tb710fuGpr.c`、`Tb710fuAcf.c`、`Tb710fuAudioMic.c`（WCD9395 TX）及 `AudioServerPlugIn` 均为 `BSD-2-Clause-Patent`。
  - `UniXNU-caihong/package/PadAw882xx.c` 为 `BSD-2-Clause-Patent` 且匹配 AW882xx 系列，可作为清洁室参考；**严禁复制 `onepluspad-2pro-macos` 的 `Aw88261.cpp` 与 `Wcd9390.cpp`，二者均为 `GPL-2.0-only`**。
  - **资源缺口**：`&i2c8` QUP SE MMIO/时钟未在本地 `sm8650.dtsi` 出现；`WCD9395` 与 `WCN7850`/`i2c6` 共用 `vreg_l15b_1p8`，任何电源管理不得关闭该电源轨。

---

### 模块 H：Wi-Fi / Bluetooth（WCN7850 on PCIe0 + UART14）

- **硬件差异 (`CONFIRMED` DTS)**：
  - Wi-Fi（`pci17cb,1107`）：`&pcie0`，`wlan_en = tlmm 16`，`perst = tlmm 94`，**`wake = tlmm 96 GPIO_ACTIVE_LOW`**（注意 TB710FU 为 `ACTIVE_HIGH`！），`clkreq = tlmm 95`，`sw_ctrl = tlmm 18,19`，SMMU SID `0x1400/0x1401`，GIC ITS `0x17140000` MSI `141..148`。
  - Bluetooth（`qcom,wcn7850-bt`）：`&uart14`（`0x00898000`, 3.2 Mbps, `tlmm 24..27`, SPI `461`），`bt_en = tlmm 17`。
- **架构与重大许可证风险 (`CONFIRMED`)**：
  - **Bluetooth**：`UniXNU-tb710fu/package/Tb710fuBluetooth/*` 全套为 `BSD-2-Clause-Patent`，可直接移植（仅将 NVM 固件从 `hmtnv20.bin` 替换为 TB321FU `hmtnv20_Kirby_row.bin`）。
  - **Wi-Fi**：`Tb710fuWifi`（PCIe0/MHI/网口层）为 `BSD-2-Clause-Patent`，但底层协议栈 `drivers/Ath12kWifi/` 封装了 Linux v7.0.14 `ath12k`/`mac80211`（**`GPL-2.0`**）+ `wpa_supplicant-2.12`（`BSD-3-Clause`）。**将其直接静态链接入 `APSL` XNU `kernel.macho` 存在明确 GPL copyleft 合规风险**，EP-3 合入前须专项许可证审批或进程/架构隔离；在此之前由 `Tb710fuEthernet.cpp`（虚拟 `en0`）满足 `clocksyncd`/WindowServer。

---

### 模块 I：Sensors / Camera / ISP / Iris33

- **I1 Sensors (`lsm6dso` + `mmc56x3x` + `stk_stk3a5x`)**：
  - 三颗传感器均挂在 ADSP Sensor PD（SSC QUP）之后，通过 `QcomGlink`（`"fastrpcglink-apps-dsp"` & `"IPCRTR"`）+ QMI svc `400` + Protobuf 通信，依赖 Apps SMMU `compute-cb@3`（SID `{0x1003,0x1083,0x1043,0x1063}`）与 `0x9CA00000` FastRPC 缓冲区，并需要 TB321FU 自制 `sensors.pack`（**不能复用 TB710FU `STK6B9X` pack**）。`armada` `tb321fu-als-bridge.c` 为 `GPL-3.0-or-later`，严禁引入。
- **I2 Camera (`gc13a0`/`ov13b10` + `sc202cs` + `sc820cs` + `gt9772b` + `wl2868c@35`)**：
  - Linux `armada` 与 `UniXNU-tb710fu` 均**不使用**高通闭源 Spectra ICP DSP 固件（`CAMERA_ICP.elf`），而是采用开放寄存器级 `camss`（`CSIPHY -> CSID-lite -> VFE-lite RDI` RAW 捕获）+ 软件 RAW10->YUY2 -> 内核 **Virtual UVC 1.1**（对接 `UVCAssistant`）。
  - TB321FU 硬件远较 TB710FU 复杂：双 CCI（`CCI0` + `CCI1`）、三 CSIPHY（`1/3/5`）、三摄（后主双供 `gc13a0@0x11` 或 `ov13b10@0x36` + 后副 `sc202cs@0x36` + 前摄 `sc820cs@0x36`）以及 I2C LDO 扩展芯片 `wl2868c@35`（`tlmm 126`，注意实机 Linux 日志已报过 `wl2868c_cci_read error=-22`）。`CCI1`/`CSIPHY3/5` 精确基址须补自 `sm8650.dtsi`。
- **I3 Reference — Iris33 VPU (`&iris`, `0x0AA00000`, `videocc 0x0AAF0000`, `SPI 174`)**：
  - 暴露 `AppleAVD` `IOUserClient` + `VtParavirt`；`port/tb321fu/` 已镜像 `patches/iris33/*` 与 5 个主机单测，但存在两项阻断：① DTS 声明 `vpu33_p4.mbn` 而 `HANDOFF.md` 备份清单记录 `vpu33_4v.mbn`（2.3 MB）；② `qcom-iris` / `PadIrisClock.c` 核心为 **`GPL-2.0-only`**，须经许可证审查才可启用。

---

## 3. 各模块 Host-Side 测试与故障注入现状汇总（Q10）

| 模块 | 现有主机测试（本轮实测或仓内存在） | 实测结果（无仓内写入） | EP-3 必补故障注入/测试 |
|---|---|---|---|
| **A. Display / Backlight** | `check-gop-display-abi.py`, `check-gop-display-layout.py` (`gop_display_layout_test.c`), `tb321fu_hw_host_test.c` (`test_ktz8866`) | `tb321fu_hw_host_test.c` **PASS**（2026-12-23 实测） | 校验 `GopDisplaySupport` 无 TB710FU `htotal/vtotal`；`KTZ8866` `0xD3->0xDA` 与 GENI->bitbang 回退注入 |
| **B. GPU (A750)** | `build-tb710fu-a750.py`（符号审计，禁 `vulkan`）；上游 `tb710fu_addon_test.c`（未镜像） | 未在本机独立跑 A750 编译（需 macOS/Xcode） | 镜像 `tb710fu_addon_test.c`；注入 `NGPUADD2` SHA-256 不匹配、SMMU CB1 fault、ZAP PAS 错误 |
| **C. Storage / UFS** | `ShengUfsPort` (`SmmuTakeover.cpp`, `RootCommands.cpp`), `RootPolicyBundleTest.cpp`, `BindingModel.cpp`, `audit-tb710fu-storage-abi.py`, `verify_storage_integration.py` | 上游/脚本存在（需 Xcode/已构建产物） | TB321FU `SHNGROOT v2` (`3613096..60884986`) 几何与 `.vroot` 校验；同步 `0015/0016` 单测 |
| **D. USB / CDC / OTG** | `check_usb_cdc_{protocol,hardware,transport}.py`, `tb710fu_ucsi_test.cpp` | 4 项均 **PASS**（exit 0，2026-12-23 实测） | `QcomUcsi` 双口（`connectors=2`）+ `tlmm 58`/`29` 仲裁测试；`CdcXnu` panic 有界超时测试 |
| **E. Touch / Keys** | `Tb321fuKeyInputDxe/Test/tb321fu_keys_host.c`, `tb321fu_hw_host_test.c` (`test_touch_config`), `check-tb710fu-input-host.py` | `tb321fu_keys_host.c` & `tb321fu_hw_host_test.c` **PASS** | `Tb710fuNvt`/`Hid` 1600×2560 + CSOT FW + `BOOT_RDY` 超时/CRC 故障注入；UEFI 按键极性修复测试 |
| **F. Power / Thermal** | `tb710fu_battmgr_test.c`, `Tb321fuRamoopsDxe/Test/ramoops_host.c` | `tb710fu_battmgr_test.c` & `ramoops_host.c` **PASS** | `battmgr` `0832` 负电流与 `0905` Huaqin `0x60/61`；`QcomRpmh` `cmd-db` 损坏/TCS 超时；`TSENS2` `88/92°C` 限频 |
| **G/H/I. Audio / Wireless / Sensors / Iris** | 仓内仅镜像 `tb710fu_iris_*` 5 测；上游 `UniXNU-tb710fu` 含 `audio_test`, `mic-host`, `bluetooth_test`, `Ath12kWifi/tests/` (18 测) | 未本地运行（上游未镜像或需 Xcode） | 在同步对应驱动时一并镜像其 mock/fault-injection 测试，严禁未测代码合入 |
