# HARDWARE_ENABLEMENT_AND_FALLBACK — TB321FU 分级启用、Boot-Arg 门禁与回退策略

- **Task ID**: `RESEARCH-HARDWARE-001`
- **Target Device**: Lenovo Legion Y700 Gen 3 (`TB321FU` / `TB321FU_PRC`), SoC `SM8650-AB`
- **Baseline**: `ea4d7e92806d13cf9360357938d96c386ed9354f` (`main`), branch `research/hardware-001`
- **核心原则（`docs/DEVELOPMENT_PRINCIPLES.md` & `AGENTS.md` §4）**：
  1. **优先级只决定实施节奏，不省略研究**：所有模块均已分析，但测试与启用必须严格按风险与依赖递增。
  2. **现有 `board.toml` 缺陷警告（`CONFIRMED`）**：当前 `port/tb321fu/board.toml:80-144` 默认携带了过多阶段 3 参数（`gpu-metal=1`, `gpu-power=9`, `gpu-addon=1`, `tb710fu-gop=1`, `tb710fu-touch=3`, `tb710fu-backlight=2`, `tb710fu-cpufreq=4`, `battery=1`）。在 S4/S5 尚无文本实机证据前，任何 `fastboot boot` 候选构建（如 `stage1-gop-safe`）必须显式覆盖关闭非必要外设，严防未知外设卡死导致假性失败。
  3. **无人值守 USB 可恢复硬红线**：所有候选镜像在任何失败/超时/panic 路径都必须能通过有界超时触发 **`PSCI SYSTEM_RESET` (`0x84000009`, `x1-x3=0`)** 自动热复位回到 Android `_a`（ADB/Fastboot 可识别状态），禁止以无超时死循环作为默认行为。

---

## 1. 三级实施优先级分析（含明确理由）

### 第一优先级（P1 — 基础启动与可恢复闭环）
1. **UEFI GOP / Framebuffer (`SimpleFbDxe` + `0004`/`0029` 诊断带) & `Ramoops` (`0xA2000000`) & `PSCI` 复位**：
   - *理由*：唯一已获 TB321FU 实机验证（S2/S3 + 55s 自动热复位）的通道；零额外总线依赖，可直接暴露早期进度条与文本日志；是 `AGENTS.md` §4 无人值守测试的硬前置。
2. **Storage (`NativeUfs` + `SourceStorage` + `VerifiedRoot` + `NativeRamBlock`)**：
   - *理由*：虽然首次纯早段 XNU 验证可先以 `native-source-storage=0` 排除变量，但一旦推进到 `bsd_init()` 末尾及第二次 macOS 用户空间，UFS -> APFS -> `SHNGROOT v2` 是挂载系统卷、Data 卷与 `/sbin/launchd` 的绝对前置，且其失败会 fail-closed panic。
3. **USB 调试通路（先 Ramoops/PSCI 保底，后 `CdcXnu` on C1）**：
   - *理由*：进入 `bsd_init()` 后 ramoops 容量受限且难以交互，C1 DWC3 CDC（经修复串号、PHY 调优及**增加 panic 有界超时**后）可提供 `1209:0001` 实时串口、`ioreg`/`ps`/`tail` 诊断。
4. **电源与热状态最低限度只读遥测（`PSCI` + `TSENS2` RO + `tb710fu-cpufreq=1` RO）**：
   - *理由*：验证 `cmd-db`/`TSENS2`/EPSS 物理映射是否正确而不冒电压/时钟写错导致系统瞬崩的风险。
5. **基础物理输入 & 用户态最小显示（`Tb710fuKeys` -> `GopDisplay` -> 修复后的 `NT36523N` Touch & `KTZ8866` Backlight）**：
   - *理由*：`GopDisplay`（CPU 拷贝进 `0xD5100000`）+ `Tb710fuEthernet`（虚拟 `en0`）即可点亮 `WindowServer`；`NT36523N` 修复 90° 旋转与 CSOT 固件后，平板无需外接 USB 扩展坞即可交互（在此之前可用 `Tb710fuOtg` 外接 USB HID 键鼠作 fallback）。

### 第二优先级（P2 — 性能与完整桌面体验）
1. **`Tb710fuCpuFreq` (`mode=4` 完整 EPSS + L3 + DDR BCM)**：解除 480/499 MHz 启动低频锁，大幅提升 `launchd` 与 WindowServer 流畅度（须在 `mode=1` 只读核对 `cmd-db`/`RSC` 后打开）。
2. **`Adreno 750 + GMU + NativeMetal` (`gpu-metal=1`)**：提供 Metal 硬件加速（前提：核对 TB321FU 本地 `gen70900_*` SHA-256、补全 `native-metal/0020..0048`、明确 `UniXNU/NativeMetal` 许可证）。
3. **原生 `DPU 10.0` 直接扫描输出（重写 4K SMMU + `1600×2560` C-PHY）**：消除 GOP CPU 拷贝开销。
4. **Audio (`Tb710fuAdsp` + `2× AW882xx` + `WCD9395`)**：依赖 ADSP 移植成功与 `i2c8` MMIO 补全；避开 `GPL-2.0-only` `Aw88261.cpp`/`Wcd9390.cpp`。
5. **Bluetooth (`WCN7850` on `UART14`, `BSD-2-Clause-Patent`) & Wi-Fi (`WCN7850` on `PCIe0`)**：BT 许可证干净可先于 Wi-Fi 验证；Wi-Fi 因封装 `GPL-2.0` `Ath12kWifi` 须先完成许可证隔离审批，期间由 `en0` 顶替。
6. **Sensors (`SSC` `lsm6dso`/`mmc56x3x`/`stk_stk3a5x`)**：依赖 `Tb710fuAdsp` 与 TB321FU 重打包 `sensors.pack`（优先恢复自动亮度 ALS）。

### 第三优先级（P3 — 增强能力，当前明确暂缓）
1. **高刷新率（120 / 165 Hz DFPS）**：须针对 TB321FU `NT36523` VFP-extension + C-PHY 重写 `GopDisplaySupport.cpp`，并严格限制 CSOT 面板 `>= 60 Hz`。
2. **完整 DVFS 与深度休眠 (`platform-sleep=1`)**：涉及多电源轨联动（须防误关 `vreg_l15b_1p8`）、面板冷重设与触控固件重载、以及双口/按键唤醒源，极易引发睡死。
3. **双 Type-C 高级功能（`TLMM 58` C1/C2 切换、`PTN3222`/`PS5169`/`FSA4480`、UCSI 2-Port、DP AltMode）**：无任何上游 UniXNU 参考实现，且切换失误会切断 C1 调试线。
4. **Camera (`CamSS` + `CCI0/1` + `wl2868c`) & Iris33 VPU & AW86937 双马达**：非启动/日常桌面必需，且存在 `wl2868c` Linux 错误记录、VPU 固件名分歧与 `GPL-2.0-only` 边界。

---

## 2. 两次启动目标下的“默认启用 / 延迟启用 / 默认禁用”策略表

| 子系统 / 控制开关 | **第一次启动：进入 XNU 后期 (`S4/S5`)** | **第二次启动：Headless 用户空间** | **第二次启动：Desktop 桌面用户空间** | 失败行为与回退（Fallback） |
|---|---|---|---|---|
| **ADT 修复（`intc` + 8核 MPIDR + `dram-size`）** | **必须启用**（EP-1 前置修复） | **必须启用** | **必须启用** | 不修复则 `verify_adt.py` FAIL，XNU 无法注册 GICv3/SMP |
| **PSCI 复位 & Ramoops (`0027..0029`)** | **必须启用** (`tb321fu-early-reset=2`) | **必须启用** (`PE_halt_restart`) | **必须启用** (`PE_halt_restart`) | 异常/超时自动 `0x84000009` 回 Android `_a` |
| **UEFI GOP 保留 (`SimpleFbDxe`)** | **启用**（仅用于 `0004/0029` 色带） | **可选** | **必须启用**（提供 `0xD5100000` 物理扫描区） | 失败则走串口/ramoops，2s `EfiResetCold` |
| **Storage (`native-source-storage`)** | **先禁用 (`0`)** 验证 S4/S5；进入 `vfs_mountroot` 测试再启用 (`1`) | **必须启用 (`1`)**（配完整 `SHNGROOT v2` + `RootPolicies` + `TrustCache`） | **必须启用 (`1`)** | 认证/接管失败 **fail-closed panic -> PSCI 复位**，不跳过认证 |
| **`Macos27Services` (`AKS`/`AES`/`RamNVRAM`)** | **延迟/随 `bsd_init`** | **必须启用** | **必须启用** | 失败时核心安全服务受限，headless 可降级观测 |
| **`Tb710fuEthernet` (`en0`)** | **禁用 (`en0=0`)** | **启用 (`en0=1`)** | **必须启用 (`en0=1`)** | 无 `en0` 则 `clocksyncd` 卡死 `WindowServer`；`wifi>=5` 时自动让出 |
| **`CdcXnu` (`tb710fu-cdc`)** | **先禁用 (`0`)**（防止未测 PHY/panic 死循环）；过 S5 后试开 (`1` + 加超时) | **启用 (`1` + 加有界 panic 超时)** | **启用 (`1` + 加有界 panic 超时)** | 失败自动退出 worker，不 panic；COM5 panic loop **必须改有界超时** |
| **`GopDisplay` (`tb710fu-gop`)** | **禁用 (`0`)** | **禁用 (`0`)** | **启用 (`1`, `60 Hz` CPU-copy)** | 失败退回 headless；绝不在阶段 2 开 `144/165 Hz` |
| **`Tb710fuInput` (`keys` / `backlight` / `touch`)** | **全部禁用 (`0`)** | **全部禁用 (`0`)** | **分步启用**：`keys=1` -> 修好后 `backlight=2` -> 修好后 `touch=3` | 各自独立门控；Touch 失败可接 USB HID（`otg=2` C1） |
| **`Tb710fuCpuFreq` (`tb710fu-cpufreq`)** | **禁用 (`0`)** | **只读探针 (`1`)** | **探针 PASS 后开 `4`** | `0` 维持 ABL  boot OPP；`1` 只读不写硬件 |
| **`Adreno 750` (`gpu-metal`/`gpu-power`/`gpu-addon`)** | **全部禁用 (`0`)** | **全部禁用 (`0`)** | **先 `0` 点亮桌面；P2 核验哈希/许可后逐级开 `gpu-power=2..9` & `gpu-metal=1`** | 任意 stage 失败干净退出不注册 `AGXAccelerator`，回退 CPU 合成 |
| **`Tb710fuOtg` (`tb710fu-otg`)** | **禁用 (`0`)** | **禁用 (`0`)**（保留 C1 给 CDC） | **禁用 (`0`)** 或仅在放弃 CDC 时 `=2`（C1 Host） | 失败自动 `reclaim` 回 CDC Device 模式 |
| **DPU 直扫 (`dpu-scanout`), `ADSP`, `Battery`, `Audio`, `Wi-Fi`, `BT`, `Sensors`, `Camera`, `Iris33`, `AW86937`** | **全部默认禁用 / 保持 `Tb321fuOptionalStubs.cpp` 空桩** | **全部默认禁用** | **P2/P3 按依赖图逐项解锁（每次仅开 1 个子系统）** | 任一失败保持默认 stub 或 boot-arg `=0`，零影响启动主链 |

---

## 3. 无人值守测试与 USB 可恢复专项护栏（针对发现的隐患）

1. **封堵 `CdcXnu` 无界 panic 循环风险（`CONFIRMED` 源码隐患）**：
   - `CdcXnu.c:2280-2303` 在 `cdc_prepare()` 成功后将 `cdc_panic_channel_live()` 置为真，之后任意内核 panic 会进入无退出的 `for (;;)` 轮询 COM5 等待人工输入 `edl`/`reboot`。
   - **EP-3 硬性整改要求**：在用于 TB321FU 无人值守测试前，必须在 `tb710fu_cdc_panic_loop()` 中引入基于硬件 `CNTVCT_EL0` 的**有界超时**（例如等待主机 COM5 握手或指令最多 15–30 秒，超时后自动调用 `PSCI SYSTEM_RESET 0x84000009` 返回 Android `_a`）。
2. **禁止在无人值守默认路径触发 `EDL (0xC4000012)`**：
   - `CdcXnu.c:756-773` 的 `edl` 命令通过 SCM 写 `0x01FD9000` 并触发 `RESET2` 进 9008 模式（会脱离 ADB/Fastboot 自动恢复环，依赖人工退出）；仅允许作为人工显式命令，严禁接在自动看门狗/panic 超时路径。
3. **保护 C1 物理调试通路**：
   - 在完成 C2 与 `PS5169`/`PTN3222` 驱动前，任何驱动不得修改 `TLMM 58`（`c2-select`）或随意切换 `usb_1` 引脚状态，确保长边口 C1 在任何阶段热复位后都能立即被 Windows/Linux 主机枚举为 ADB/Fastboot。

---

## 4. 建议进入 EP-3 前的验证闭环清单

- [ ] **EP-1 前置解除**：修复 `kernel.macho.adt`（`/arm-io/intc` + 8 核 MPIDR + `dram-size` + `verify_adt.py` 门禁）并取得洁净 live FDT `/memory` 与 `/reserved-memory`。
- [ ] **S4/S5 闭环**：在关闭所有外设（`stage1-gop-safe` 类参数）下取得 `XNUMARK1 v2` (`entry`/`mmupre`/`postvm`/`kprint`) 实机文本证据。
- [ ] **许可证与常量清扫**：
  - 清除 `GopDisplaySupport.cpp`、`Tb710fuBacklightCore.h`、`Tb710fuHid.h`、`Tb710fuInputProbe.cpp`、`CdcXnu.c` 中的 TB710FU 残留硬件常量；
  - 核对 TB321FU 本地提取固件（`gen70900_*`, `novatek_ts_csot_fw.bin`, `hmtnv20_Kirby_row.bin`, `vpu33_*`, `adsp*`）与驱动配置表；
  - 完成 `UniXNU/NativeMetal`、`Ath12kWifi`（`GPL-2.0`）与 `qcom-iris`（`GPL-2.0-only`）的许可证合规评估。
- [ ] **主机测试覆盖**：为每项拟启用的 `PORT_REQUIRED` 驱动补全主机侧 mock 与故障注入测试（`tb321fu_hw_host_test`、`check_usb_cdc_*`、`check-tb710fu-{input,power}-host`、`RootPolicyBundleTest`、`check-gop-display-*`），主机全绿后再组装零写入测试候选。
