# TB321FU（Y700 Gen 3）与 TB710FU（小新 Pad Pro GT）硬件与移植对照清单

> **依据来源**：
> - `TB710FU` 基线：[UniXNU-tb710fu](file:///home/k/01-code/y700-macos/upstream/UniXNU-tb710fu/board.toml)、[HARDWARE.md](file:///home/k/01-code/y700-macos/upstream/UniXNU-tb710fu/docs/HARDWARE.md)、[MEMORY_MAP_8GB.md](file:///home/k/01-code/y700-macos/upstream/UniXNU-tb710fu/docs/MEMORY_MAP_8GB.md)、[MemoryMapLib.c](file:///home/k/01-code/y700-macos/upstream/UniXNU-tb710fu/firmware/overlay/Platforms/Lenovo/tb710fuPkg/Library/MemoryMapLib/MemoryMapLib.c)
> - `TB321FU` 硬件参考：[sm8650-lenovo-tb321fu.dts](file:///home/k/01-code/y700-macos/upstream/armada-tb321fu/packages/kernel/dts/sm8650-lenovo-tb321fu.dts)、[sm8650-lenovo-tb321fu-csot.dts](file:///home/k/01-code/y700-macos/upstream/armada-tb321fu/packages/kernel/dts/sm8650-lenovo-tb321fu-csot.dts)、[tb321fu-linux](file:///home/k/01-code/y700-macos/upstream/tb321fu-linux/README.md)
> - UniXNU 主线规范：[UniXNU porting docs](file:///home/k/01-code/y700-macos/upstream/UniXNU/docs/porting/steps.md)
>
> **状态说明**：本清单整理自上游参考代码，并已结合 2026-12-20~21 本机实测数据（面板、触控、传感器、GPT 几何、BL 解锁）更新第 7 节；剩余 12 GiB 实时 DDR Bank / `/reserved-memory` 待阶段 1.3 TWRP 热启导出 live FDT 后最终锁定。

---

## 1. 核心差异总览（禁止混刷的原因）

| 子系统 | TB710FU（小新 Pad Pro GT） | TB321FU（Y700 Gen 3） | 移植影响等级 |
| --- | --- | --- | --- |
| **SoC / CPU** | `SM8650Q-AB` 阉割 6 核（禁用 `0x100`/`0x200`，启用 `0x000,0x300..0x700`） | 完整 8 核 `SM8650-AB`（`gpu_opp_table` 含 `903 MHz` TURBO） | **高**：UEFI `PcdCoreCount` 需从 6 改回 8，XNU DTS 启用全部 8 核与 cluster 类型 |
| **内存与 UEFI MemoryMap** | 8 GiB LPDDR5X（Bank0 2 GiB + Bank1 6 GiB，XNU 窗口 5 GiB `0x8C0000000..0x9FFFFFFFF`） | 市售常见 **12 GiB / 16 GiB**（待实机确认），DDR Bank 布局不同 | **极高**：必须从本机实测 FDT/TWRP 提取 DDR Bank 与保留区，重写 `MemoryMapLib.c` 与 `owned_memory_size` |
| **显示面板** | 3200×2000 原生横屏，NT36532，60/120/144 Hz | **1600×2560 原生竖屏**（`rotation = <90>`），NT36523（BOE / CSOT 混用），**Dual DSI C-PHY + DSC**，最高 **165 Hz** | **极高**：UEFI GOP 分辨率/方向、DPI、XNU `GopDisplay` 旋转与 DPU timing 全部不同 |
| **背光 IC** | 双颗 `silergy,sy7758`（`0x2e` @ `&i2c6` 主 / `&i2c2` 从） | 单颗 **`kinetic,ktz8866`**（`0x11` @ **`&i2c10`**，`enable-gpios = <&tlmm 87>`，4 sinks，`max=2047`） | **高**：不能复用 `sy7758` 逻辑，但 `UniXNU` 官方文档明确 `AppleARMBacklight.cpp` 有 `KTZ8866` 范例可参考 |
| **触控 IC** | `novatek,NVT-ts-spi`（NT36532），SPI4，3200×2000 | `lenovo,tb321fu-nt36523n-spi`（**NT36523N**），**SPI4**（`reset=tlmm 161`，`irq=tlmm 162`），1600×2560，分 BOE/CSOT 固件；实机 `dumpsys input` 确认为 **`NVTCapacitiveTouchScreen` + `NVTCapacitivePen`** | **中-高**：同在 SPI4 与 GPIO162，但芯片协议/尺寸/坐标旋转/复位 GPIO 不同 |
| **USB-C 端口** | 单 Type-C 口（`usb_1`，`0x0a600000`） | **双 Type-C 口**共享单 `usb_1` 控制器：`c2-select = tlmm 58` 切通道，C1 方向由 **`tlmm 29`** 读取，`&i2c6` 挂 `ptn3222@4f`、`fsa4480@43/42`、`ps5169@30` | **高**：UEFI/XNU USB CDC 调试口与 OTG 必须注意双口切换与 `tlmm 29` 方向 |
| **扬声器与音频** | 4 颗 `aw88461`（`0x34..0x37` @ `&i2c_hub_4`）+ `wcd9395` 录音 | **2 颗 `aw882xx_smartpa`**（`0x34` 左、`0x37` 右 @ **`&i2c8`**，复位 `tlmm 120/128`）+ `wcd9395` 耳机放/录音；`lpass_tlmm` TDM1（gpio 6..9） | **中-高**：同走 `SECONDARY_TDM_RX_0` + `TX_CODEC_DMA_TX_3`，但功放型号、数量、I2C 总线与声卡拓扑不同 |
| **线性马达** | 无或未启用 | 双颗 `awinic,aw86937`（`0x5a` 左、`0x5b` 右 @ `&i2c7`，复位 `tlmm 127/119`） | **低**（早期可先忽略，后续按需补） |
| **Wi-Fi / BT** | `WCN7850`（PCIe0 + UART14） | `WCN7850`（PCIe0 + UART14，`wlan_en=tlmm 16`，`bt_en=tlmm 17`） | **低（高复用）**：同芯片同总线，固件路径与电源管理可高度复用 |
| **GPU / 视频解码** | Adreno 750 + Iris33（`vpu33_4v.mbn`） | Adreno 750（`gen70900_zap.mbn`，903 MHz）+ Iris33（`vpu33_p4.mbn`） | **低（高复用）**：NativeMetal / Iris33 框架可直接对齐，仅固件与 OPP 表差异 |
| **实体按键** | `pmk8550` PON（电源/音量-）+ `pm8550_gpios 6`（音量+） | `pmk8550` PON + `pm8550_gpios 6`（注：`armada` DTS 标注横屏使用时会交换音量键值） | **极低（高复用）**：UEFI `KeyInputDxe` 与 XNU 按键可复用 |

---

## 2. UEFI 与内存映射对照

### 2.1 UEFI 固件关键参数

| 项 | TB710FU | TB321FU 适配要点 |
| --- | --- | --- |
| 平台包 | `LanaiPkg/LanaiPkg.dsc.inc`（SM8650） | 同属 SM8650 / `LanaiPkg` |
| `FD` 基址与大小 | `0xA7100000` / `0x300000` | **需从本机 UEFI/ABL 或 stock FDT 核实**是否同为 `0xA7100000` |
| `PcdCoreCount` | `6`（阉割核） | 改为 **`8`** |
| `PcdFrameBufferWidth/Height` | `3200 × 2000` | 需实机在 UEFI/ABL 确认 GOP 输出是 **`1600 × 2560`**（竖屏）还是 ABL 已做旋转 |
| `USE_CUSTOM_DISPLAY_DRIVER` | `0`（沿用 ABL 亮屏 GOP） | **第一阶段同样必须设为 `0`**，保留 ABL 点亮的屏显 |
| UFS 引导 | `Boot/EFI/UniXNU` RamDisk 先起，后续可选 `UFSDxe` | 需确认本机 GPT 分区表（`sda`..`sdf`）与 `userdata` LBA 范围 |

### 2.2 `/reserved-memory` 对照（关键地址）

`sm8650-lenovo-tb321fu.dts` 显式声明了以下保留区间，与 `TB710FU` 高度一致：
- `lost_reg_mem`: `0x9b09c000` 长度 `0x4000`（`no-map`）
- `hwfence_shbuf`: `0xd4e23000` 长度 `0x2dd000`（`no-map`）
- `splash_region`: `0xd5100000` 长度 `0x2b00000`（43 MiB，`no-map`，ABL 连续帧缓冲）
- **待实机补全**：完整 `/memory` 与 `/reserved-memory`（含 `ramoops`、HYP/TZ、PIL、ADSP/CDSP、High Bank DDR 范围），必须从真机 `/proc/device-tree` 或原厂 `boot`/`vendor_boot` 提取的 DTB 确认。

---

## 3. 显示 Panel 与背光对照（第一里程碑核心）

### 3.1 Panel 面板双供差异（BOE vs CSOT）

`TB321FU` 出厂混用两款 8.8 英寸 1600×2560 165Hz C-PHY 面板（`armada-tb321fu` 补丁 `0803`/`0811`/`0839`）：
1. **BOE 面板**：`lenovo,tb321fu-kirby-nt36523-boe-dsc-vid`（`kirby_nt36523_boe_dsc_vid`）
2. **CSOT 面板**：`lenovo,tb321fu-kirby-nt36523-csot-dsc-vid`（`kirby_nt36523_csot_dsc_vid`）

共同参数：
- **分辨率**：`1600 × 2560`（物理竖屏，`rotation = <90>`；800 px/layer mixer）
- **PHY 类型**：Dual DSI **C-PHY**（`PHY_TYPE_CPHY`，`data-lanes = <0 1 2>`），启用 DSC
- **165 Hz Timing**（Linux `0811`/`0839` 补丁）：
  - `clock = 1088159` kHz，`htotal = 2314`（`1600 + 566 + 40 + 108`）
  - `vdisplay = 2560`，`vsync_len = 4`，`vbp = 256`，`vfp` 动态调刷新率（165Hz:`30`，144Hz:`446`，120Hz:`1099`，90Hz:`2405`，60Hz:`5018`）
- **供电与复位**：`panel_iovdd`（`pm8550ve_gpios 8`）、`panel_enp`（`tlmm 72`）、`panel_enn`（`tlmm 73`）、`reset`（`tlmm 133`）

> **移植注意事项**：
> - `TB710FU` 的 `GopDisplayStart.cpp` 校验 `video.v_rotate == 0` 且按横屏 `3200×2000` 注入 EDID；
> - `TB321FU` 若 ABL 输出的 GOP 为竖屏 `1600×2560`，macOS 桌面与 DPU/WindowServer 需要处理 90° 旋转或横向扫描适配（可参考 `UniXNU` 对竖屏设备 `elden` / `GopFramebuffer` 的处理方案）。

### 3.2 背光控制器（`KTZ8866`）

- 总线：`&i2c10`，从地址 `0x11`
- 使能：`enable-gpios = <&tlmm 87 GPIO_ACTIVE_HIGH>`
- 通道与量程：`current-num-sinks = <4>`，`max-brightness = <2047>`，默认亮度 `1027`
- **参考实现**：`UniXNU/docs/porting/display.md` 指出 `UniXNU-sheng/package/AppleARMBacklight.cpp` 即为 `KTZ8866` 示例实现，可直接对照其寄存器写入逻辑（仅需适配 `TB321FU` 的 `&i2c10` GENI 引擎地址与总线参数）。

---

## 4. 触控（Touch）与实体按键对照

| 项 | TB710FU | TB321FU |
| --- | --- | --- |
| 控制器 | Novatek `NT36532` | Novatek `NT36523N`（`novatek,nt36523n-spi`） |
| 总线 | `spi4`（`0x00A90000`，`GIC_SPI 357`，`9.6 MHz`） | `spi4`（`0x00A90000`，`9.6 MHz`） |
| 中断 / 复位 | `irq = tlmm 162`（reset 未在 DTS 声明） | `irq = tlmm 162`（ACTIVE_LOW），`reset = tlmm 161`（ACTIVE_HIGH） |
| 固件区分 | `novatek_nt36532_fw.bin` | BOE: `novatek_ts_boe_fw.bin`；CSOT: `novatek_ts_csot_fw.bin` |
| 坐标范围 | `3200 × 2000` | `1600 × 2560`（横屏需做坐标轴交换/映射，支持手写笔 `novatek,pen-support`） |
| 实体按键 | `pmk8550` PON（电源/Vol-）+ `pm8550_gpios 6`（Vol+） | 同上（注意横屏手感需求） |

---

## 5. USB Type-C 与调试通道对照

- `TB321FU` 只有 **1 个 USB 控制器 `usb_1`（`0x0a600000`）**，通过多路复用器服务 **2 个物理 Type-C 口**：
  - **C1（长边口）** / **C2（短边口）** 数据切换：`c2-select-gpios = <&tlmm 58 GPIO_ACTIVE_HIGH>`（默认/优先 C1，仅当需要切向 C2 时拉高）。
  - **C1 正反插方向**：来自 **`tlmm 29`**（`armada` 补丁 `0849` 证实：固件仅对 DP Alt Mode 报方向，普通 USB 设备需读 `tlmm 29` 才可启用 USB3 SuperSpeed）。
  - **I2C 外围芯片（均在 `&i2c6`）**：`ptn3222@4f`（eUSB2 中继）、`fsa4480@43` & `fsa4480@42`（SBU 音频开关）、`ps5169@30`（USB3/DP Retimer）。
- **对 macOS CDC 日志与 OTG 的影响**：前期调试 USB CDC 串口日志或 OTG U 盘时，需先确认插在长边口（C1）还是短边口（C2），并考虑 `tlmm 58` 状态。

---

## 6. AudioReach、传感器与电源管理对照

| 模块 | TB710FU | TB321FU 适配重点 |
| --- | --- | --- |
| **扬声器功放** | 4× `AW88461`（`0x34..0x37` @ `&i2c_hub_4`） | **2× `AW882xx`**（`0x34` / `0x37` @ `&i2c8`，复位 `tlmm 120` / `tlmm 128`），`SECONDARY_TDM_RX_0` |
| **Audio Codec / Mic** | `WCD9395`（SWR2 录音） | `WCD9395`（`SWR1` 耳机播放 + `SWR2` 录音，复位 `tlmm 107`） |
| **传感器 / ALS** | ADSP FastRPC + QRTR SSC（STK6B9X ALS + 加速度计/陀螺仪） | 同为 Qualcomm SSC / ADSP FastRPC 架构；实机 `dumpsys sensorservice` 已实测：**`lsm6dso`**（STMicro IMU）、**`mmc56x3x`**（Memsic 磁力计）、**`stk_stk3a5x`**（Sensortek 光感，与 TB710FU 的 `STK6B9X` 不同），需从本机提取并匹配 `sensors.pack` / SSC 注册表与方向矩阵 |
| **电池与充电** | ADSP PMIC GLINK `battmgr` | 同为 SM8650 `pmic-glink` `battmgr`（`armada` 补丁 `0832` 提示电流符号需注意与平台匹配） |
| **ADSP / CDSP / GPU / Iris 固件** | 各自机型签名 `.mbn` | 必须从**本机原厂 `/vendor/firmware_mnt` 或官方线刷包**提取 `adsp.mdt`、`cdsp.mdt`、`vpu33_p4.mbn`、`gen70900_zap.mbn` 等 |

---

## 7. 真机实测核验状态（更新至 2026-12-21）

- [x] **精确型号与系统版本**：`TB321FU`（`TB321FU_PRC` 国行版），`TB321FU_CN_OPEN_USER_Q00002.0_W_ZUXOS_1.5.10.184_ST_260208`（Android 16 / SDK 36，Linux `6.1.124`）。
- [x] **CPU / RAM / UFS 规格**：完整 8 核 SM8650（`nproc=8`）、**12 GiB RAM**（`ddrsize=12GB`）、**256 GiB UFS**（`hwboardid=SM8650P_12+256_01`）。
- [x] **显示分辨率、面板厂商与触控 IC**：实测原生竖屏 **`1600×2560`**，**CSOT（华星光电）`dsi_kirby_nt36523_csot_dsc_vid`** 面板 + **`NT36523N`** 触控（SPI4，`NVTCapacitiveTouchScreen` + `NVTCapacitivePen`），背光为 `ktz8866`（`&i2c10` / `0x11`）。
- [x] **Bootloader 解锁状态 & 槽位**：**已解锁**（`flash.locked=0` / `unlocked: yes`），当前活动槽位 `_a`，未 Root；已完成 96 分区 + 12 份 GPT 主备表无损 9008 备份。
- [x] **UFS GPT 分区表几何**：已导出完整 `LUN0..LUN5` 布局（`backups/TB321FU-ZUXOS-1.5.10.184/hw/gpt-layout.txt`），实测 `LUN0 userdata` 为 LBA `3613096..60884986`（4 KiB 扇区，~218.5 GiB），`boot_b`/`vendor_boot_b` 均为 96 MiB。
- [ ] **DDR Bank 与完整 `/reserved-memory`（阶段 1.3 待测）**：待 TWRP 热启后导出实时 `/sys/firmware/devicetree/base/memory` 与 `/reserved-memory`，用于核验并最终扩展 12 GiB 版 `MemoryMapLib.c` 与 `board.toml [payload.adt]`。
