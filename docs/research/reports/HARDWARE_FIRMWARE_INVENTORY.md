# HARDWARE_FIRMWARE_INVENTORY — TB321FU 固件、校准与信任资产清单

- **Task ID**: `RESEARCH-HARDWARE-001`
- **Target Device**: Lenovo Legion Y700 Gen 3 (`TB321FU` / `TB321FU_PRC`), SoC `SM8650-AB`
- **Baseline**: `ea4d7e92806d13cf9360357938d96c386ed9354f` (`main`), branch `research/hardware-001`
- **安全与合规边界（`AGENTS.md` §4）**：
  - 本调研**未读取 `backups/` 目录内容**（遵守“禁止读取、上传或提交被忽略的设备备份、私有固件、解锁凭证、序列号和设备唯一标识”）；未下载任何大型固件包、IPSW 或 rootfs。
  - 所有已在仓库源码/文档/`HANDOFF.md`/参考仓明确记录的文件名、大小与 SHA-256 均逐项标明来源；未在公开跟踪文本中记录的本机固件 SHA-256 严格标注 **`UNKNOWN（仅存于本地未跟踪备份，待合规阶段由主协调核验）`**。
  - **硬性禁令**：任何 Qualcomm / Lenovo / Awinic / Novatek / Apple 专有二进制严禁提交至 Git 仓库或公网发布，仅可通过本机受控打包进入运行时载荷（如 `NGPUADD2` / 本地存储）。

---

## 1. 固件、校准与安全策略资产总清单

| # | 所属模块 | 资产名称 / 路径 | 用途 | 预期版本 / 大小 / SHA-256（可追溯记录） | 来源 | 许可证与分发限制 | TB321FU 适配状态与风险 |
|---|---|---|---|---|---|---|---|
| **FW-01** | B. GPU (Adreno 750) | `gen70900_zap.mbn` (`Gpu/Firmware/gen70900_zap.mbn`) | Adreno 750 ZAP 着色器安全微码（SCM PAS `id 13`, 加载至 `0x9B09A000` `0x2000`） | 仓库 `Tb710fuA750ZapSource.h:11-27` 记录 TB710FU 值：`12,088 B` (`0x2f38`), SHA-256 `c4f086956467a8bc7a67c3cc5eb8edc17eee6fe9390b9f32dd6305d1e2f0f6cb`；**TB321FU 本机值**：`HANDOFF.md` 记录存在于 `vendor_firmware` (12 KB)，精确 SHA `UNKNOWN` | TB321FU 原厂 `vendor_a`（`super_7.img` 提取至本地 `vendor_firmware/`）；DTS `sm8650-lenovo-tb321fu.dts:914` | **Qualcomm + Lenovo 签名专有固件**（不可跨机混用，不可入库；`LicenseRef-LICENSE.qcom` 类条款限高通平台二进制使用） | **高风险**：Lenovo OEM 签名绑定平台/设备公钥，TB710FU `Tb710fuA750ZapSource.h` SHA-256 可能与 TB321FU 不同导致 SCM PAS 拒绝 |
| **FW-02** | B. GPU (Adreno 750) | `gmu_gen70900.bin` (`Gpu/Firmware/gmu_gen70900.bin`) | Adreno 750 Gen7 GMU CM3 固件（HFI `v2.6.1`, `0x07090100`） | `ShengGmuSource.h:68-76` 记录 TB710FU 值：`78,588 B`, SHA-256 `9685f62c42543befcaee68d25355e16bf55cdb0d573bddcc9f6633f59eec3f72`；**TB321FU 本机值**：存在于 `vendor_firmware/`（`HANDOFF.md`），精确 SHA `UNKNOWN` | TB321FU 原厂 `vendor_a`（对应 `linux-firmware` `qcom/gen70900_gmu.bin`） | **Qualcomm 专有可再分发二进制**（受 `LICENSE.qcom` / OEM 约束，不提交本仓） | **中风险**：需在启用 `gpu-metal=1` 前用 TB321FU 原厂提取件核对大小与 SHA-256，更新 `ShengGmuSource.h` 校验表 |
| **FW-03** | B. GPU (Adreno 750) | `gen70900_sqe.fw` (`Gpu/Firmware/gen70900_sqe.fw`) | Adreno 750 CP SQE 微码 | `ShengGmuSource.h:79-85` 记录 TB710FU 值：`85,364 B`, SHA-256 `f756bafe5f69a87161c7c53385386374a791861a574c244e845baba677993842`；**TB321FU 本机值**：存在于 `vendor_firmware/`（`HANDOFF.md`），精确 SHA `UNKNOWN` | TB321FU 原厂 `vendor_a` | **Qualcomm 专有**（同上） | **中风险**：同上；注 `vendor_firmware/` 另含 `gen70900_aqe.fw`（`HANDOFF.md`），macOS 当前未用到 AQE |
| **FW-04** | E1. Touch (`NT36523N`) | `novatek_ts_csot_fw.bin` & `novatek_ts_boe_fw.bin` (`qcom/sm8650/lenovo/tb321fu/...`) | Novatek NT36523N 触控与主动笔 SRAM 固件（区分 CSOT 与 BOE 面板） | 精确大小/SHA-256 `UNKNOWN`（`HANDOFF.md` 确认 `vendor_firmware/` 含 `novatek_ts_csot_fw.bin` / `mp.bin`；实机 `HA25G8YB` 为 **CSOT** 面板） | TB321FU 原厂 `vendor_a`；DTS `sm8650-lenovo-tb321fu.dts:1275` & `-csot.dts:19` | **Novatek / Lenovo 专有固件**（不可分发、不可入库） | **高风险**：`Tb710fuInputProbe.cpp:2890` 错误请求 `novatek_nt36532_fw.bin`（TB710FU）；BOE 固件错刷给 CSOT 面板将导致无触控/乱跳 |
| **FW-05** | F2 / G / I1. ADSP | `adsp.mdt` + `adsp.bXX` (`adsp.mbn`), `adsp_dtb.mdt` + `adsp_dtb.bXX` (`adsp_dtb.mbn`), `adspr.jsn`, `adspua.jsn`, `battmgr.jsn` | LPASS ADSP 音频、PD 拓扑、PMIC-GLINK 电池/充电/UCSI 与 SSC 传感器子系统固件 | 精确大小/SHA-256 `UNKNOWN`（`HANDOFF.md` 确认已从 `modem_a.img` 提取至 `firmware_mnt/`）；`adsp_dtb` carveout `0x9de80000` (`0x80000`) 已于实机 FDT 验证 | TB321FU 原厂 `modem_a` (`/vendor/firmware_mnt`)；DTS `sm8650-lenovo-tb321fu.dts:1225-1230` | **Qualcomm + Lenovo 签名专有固件** | **阻塞项**：macOS `Tb710fuAdsp` 尚未从 `UniXNU-tb710fu` 移植；必须使用 TB321FU 本机 `modem_a` 版本以匹配 `battmgr.jsn`（`0832`/`0905`）与声卡拓扑 |
| **FW-06** | G2 / G3. Audio 校准 | `aw882xx_acf.bin` + `/vendor/etc/acdbdata/*`（75 文件） | 2× AW882xx 扬声器声学校准曲线（ACF）与 ADSP AudioReach ACDB 校准 | `HANDOFF.md` 记录提取 75 个 `acdbdata` 文件与 `aw882xx_acf.bin`；精确 SHA-256 `UNKNOWN` | TB321FU 原厂 `vendor_a`（`super_7.img`） | **Awinic / Qualcomm / Lenovo 专有校准数据** | **中风险**：仅在阶段 3/4 启用音频时使用；不可混用 TB710FU `AW88461` 或 OPD2404 6 扬声器校准 |
| **FW-07** | H1. Wi-Fi (`WCN7850`) | `amss.bin`, `m3.bin`, `bdwlan_prc_kirby.elf` (封装于 `board-2.bin`) | WCN7850 PCIe0 MHI BHIe 核心固件与 TB321FU_PRC（Kirby）射频板级校准（BDF） | 精确大小/SHA-256 `UNKNOWN`（`HANDOFF.md` 确认 `firmware_mnt/` 含 `kiwi/bdwlan_prc_kirby.elf`；`armada` `tb321fu-firmware.env` 使用 `board-2.bin`） | TB321FU 原厂 `modem_a`（BDF 校准）+ `linux-firmware` `ath12k/WCN7850/hw2.0/`（`amss.bin`, `m3.bin`） | `amss.bin`/`m3.bin` 为 Qualcomm 可再分发二进制（`LICENSE.qcom`）；`bdwlan_prc_kirby.elf` 为 Lenovo/Qualcomm 地区射频校准（限本机自提取使用） | **中风险**：`bdwlan_prc_kirby.elf` 对应中国区/Kirby RF 参数；与 ROW 版存在功率表差异（`dts:1595` 注释） |
| **FW-08** | H2. Bluetooth (`WCN7850`) | `hmtbtfw20.tlv`, `hmtnv20_Kirby_row.bin`（或 PRC 对应 NVM） | WCN7850 Bluetooth QCA SoC 补丁固件（TLV）与射频校准 NVM | 精确大小/SHA-256 `UNKNOWN`（`HANDOFF.md` 确认从 `bluetooth_a.img` 提取 66 个蓝牙固件） | TB321FU 原厂 `bluetooth_a`；DTS `sm8650-lenovo-tb321fu.dts:1594-1597` | **Qualcomm / Lenovo 专有固件** | **中风险**：不可使用 TB710FU `hmtnv20.bin`；注意 `local-bd-address` 为随机/板级 MAC，勿硬编码他机地址 |
| **FW-09** | I1. Sensors (`SSC`) | `sensors.pack`（`SSCPACK1` 聚合包，源自 `/vendor/etc/sensors` 109 文件 + `persist/sensors/registry`） | ADSP Sensor PD FastRPC 反向文件系统所需的驱动 SO/JSON 注册表（`lsm6dso`, `mmc56x3x`, `stk_stk3a5x`） | `HANDOFF.md` 记录提取 109 个 `vendor_etc/sensors` 文件；`sensors.pack` 尚未构建；SHA-256 `UNKNOWN` | TB321FU 原厂 `vendor_a` + `persist` 分区 | **Qualcomm / Sensortek / ST / Memsic / Lenovo 专有校准与配置** | **高风险**：绝对不可使用 TB710FU（`STK6B9X`）或 OPD2404 `sensors.pack`；需按 TB321FU 实机传感器重打包 |
| **FW-10** | I3. Iris33 VPU | `vpu33_4v.mbn` vs `vpu33_p4.mbn` | SM8650 Iris33 硬件视频编解码固件（PAS `id 9`） | `HANDOFF.md` 记录 `vendor_firmware/` 含 `vpu33_4v.mbn`（~`2.3 MB`）；而 `sm8650-lenovo-tb321fu.dts:918` 声明 `vpu33_p4.mbn` 并注明 `linux-firmware` 版被拒（`-22`） | TB321FU 原厂 `vendor_a`；DTS `sm8650-lenovo-tb321fu.dts:917-918` | **Qualcomm + Lenovo 签名专有固件** | **阻塞项（若启用 VPU）**：须先核对 `vendor_a` 提取文件名与 PAS `id 9` 签名接受情况；现阶段禁用 Iris33 |
| **FW-11** | C1. UFS / UEFI | `UFSDxe.efi`, `ClockDxe.efi`, `RpmhDxe.efi`, `SmemDxe.efi` 等高通闭源 DXE | 高通闭源 UEFI 驱动（若开启 `TB321FU_ENABLE_UFS=1`） | 仅存在于 `Binaries/tb321fu/` 占位（未纳入）；当前策略明确 **`TB321FU_ENABLE_UFS=0`** | 设备备份提取（未启用） | **Qualcomm / Lenovo 闭源固件** | **已安全绕过**：macOS 走开源 `ShengUfsPort` + `SimpleFbDxe`，完全不依赖闭源 UEFI DXE |
| **FW-12** | C2 / B. Owner 策略与 Apple 资产 | `trusted-key.bin`, `manifest.header.bin` (`OS`/`SystemOS`/`App`), `data.dbr`, `NativeAdrenoMetal.bundle`, `TrustCache` (`.trustcache`), `NGPUADD2` (`kernel.macho.gpuaddon`) | VerifiedRoot 根签名校验、macOS 27.3 Data 卷种子、用户态 Metal bundle、AMFI 静态信任缓存 | **仓内已跟踪**：<br>• `trusted-key.bin`: `395` B, SHA-256 `c2d8d462d0a790056bef2dddc30ae60ce210dbf0ee1cd4350a21e864db3a7d7e`<br>• `OS/manifest.header.bin`: `544` B, SHA-256 `608f879a700200af03c54f13835d7a168be9ebd39d96396bf4a6d10ad15b8ef9`<br>• `SystemOS/manifest.header.bin`: `544` B, SHA-256 `32580811fa185c85ea745442d35ed0609912bd297abd344574d5b0e059d2cb44`<br>• `App/manifest.header.bin`: `544` B, SHA-256 `6513afbe50f847033db5a3bf5efe8ddf99aea32f4de10a88d668c1a721cd15b0`<br>• `data.dbr`: `21,635,232` B, SHA-256 `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467` | `port/tb321fu/scripts/policies/26C5035r/`；`data.dbr` 来自 CI run `50807925456` (`HANDOFF.md`)；Apple 系统镜像来自 `UniversalMac_27.3_26C5035r_Restore.ipsw` | `trusted-key`/headers 为项目 Owner 自签名策略（`BSD-2-Clause-Patent` 仓）；`data.dbr`/IPSW/Metal bundle 受 **Apple SLA** 约束，严禁分发 | **C2 缺口**：`TrustCache`、`.gpuaddon`（`NGPUADD2`）、`kernel.macho.vroot` 与 `userdata` v2 `.vroot` 表尚未为 TB321FU 构建（详见 `MACOS_SYSTEM_DEPENDENCY_MATRIX.md`） |

---

## 2. 校准参数与内嵌硬件表清单（无独立文件）

| 模块 | 校准 / 参数载体 | 位置 | 关键数值与来源验证状态 |
|---|---|---|---|
| **A3. Panel** | NT36523 BOE/CSOT DCS Init & VFP DFPS 表 | `upstream/armada-tb321fu/.../0803`, `0811`, `0839` | `CONFIRMED` Linux 参考：`1600×2560`, `htotal=2314`, C-PHY `[00..04..00]`, CSOT 最小 60 Hz / 最大 165 Hz (`1088159` kHz)。**注意**：`GopDisplaySupport.cpp` 仍错留 TB710FU 参数 |
| **A4. Backlight** | KTZ8866 线性校准与最小亮度下限 | `port/tb321fu/package/Tb321fuKtz8866.h`, `dts:896` | `CONFIRMED`：`BL_CFG1 0xD3 -> 0xDA`；`floor level 20 -> code 3`；`max=2047` |
| **B1. GPU** | Adreno 750 OPP & ACD & DCVS 表 | `dts:916-926`, `ShengGmuVotesSource.h`, `Tb710fuA750DcvsSource.h` | `CONFIRMED` DTS `903 MHz` TURBO + `opp-acd-level=0x882a5ffd`；**待修正**：`ShengGmuVotesSource.h` 当前 `acd_present=0` |
| **D1. USB PHY** | eUSB2 28-reg & QMP 159-reg & PM8550B 调参 | `CdcBoardPower.h`, `CdcXnu.c:663`, `Tb710fuUsb3Phy.h`, `dts:815,1187` | **待验证**：TB321FU DTS `pm8550b` (`0x0d/0x06/0x07`) 与 `ptn3222` (`param-override-seq-c1`) 与现有 `CdcXnu.c`（TB710FU）不同 |
| **F3. Thermal** | TSENS2 校准系数 | SoC `QFPROM` 熔丝（硬件内置，读 `SN_STATUS` 即为 `deci-°C`） | `SUPPORTED`：无需软件校准表；`88/92°C` CPU / `84/91/93.5°C` GPU 阈值沿用 SM8650 |
| **I2. Camera** | `libcamera` 软 ISP 调色 YAML | `upstream/armada-tb321fu/packages/libcamera/` | `CC0-1.0`；供未来软 ISP 参考 |

---

## 3. 固件安全加载原则（EP-3 准入规则）

1. **禁止未校验加载**：所有来自本地提取的二进制（`gen70900_*`, `adsp*`, `vpu33_*`, `novatek_ts_*`, `bdwlan*`, `hmt*`, `sensors.pack`）进入内存前必须像 `Tb710fuA750Driver.cpp:308-323` 一样执行 **字节长度 + SHA-256 强校验**，不匹配则 fail-closed 禁用该子系统。
2. **禁止跨机型替代**：严禁使用 `UniXNU-tb710fu`、`UniXNU-caihong` 或 `onepluspad-2pro-macos/firmware/vendor/erhai/`（SM8750）的固件文件或硬编码哈希。
3. **交付通道隔离**：驱动运行期依赖的固件通过受控 RAM Addon（`NGPUADD2`，在 `launchd` `execve` 前由 `Macos27Services.cpp` 预提取校验并随后释放）或本地 `userdata`/Preboot 受保护路径传递，绝不写入 CI 公开产物或 Git 提交。
4. **许可证边界**：遵守 `onepluspad-2pro-macos/LICENSES/LicenseRef-LICENSE.qcom.txt` 所示高通二进制分发约束——仅限二进制形态运行于高通芯片平台，不得反汇编、不得以开源许可证再分发。
