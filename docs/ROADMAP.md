# 整体移植路线图与阶段计划（ROADMAP）

> **更新时间**：2026-12-22（阶段 1 已完成；阶段 2 工具链完成但**尚未执行首刷**，当前仍为零分区写入）  
> **目标设备**：Lenovo Legion Y700 8 Gen 3（`TB321FU` / `TB321FU_PRC`，SM8650 8 核，12 GiB RAM + 256 GiB UFS，CSOT `NT36523N` 面板）  
> **关联文档**：[HANDOFF.md](../HANDOFF.md)（实时交接状态与下一步操作）、[RECOVERY.md](./RECOVERY.md)（备份、回退与 9008 救砖）、[XNU_EARLY_TEST_PLAN.md](./XNU_EARLY_TEST_PLAN.md)（当前实机证据链与零刷写 XNU 早期测试方案）、[TB321FU_vs_TB710FU.md](../port/TB321FU_vs_TB710FU.md)（板级硬件差异对照）

---

## 一、核心策略（唯一主线）

**先以“零动 `slot_a` 原厂 Android + 保守启动参数”跑通 `slot_b` 双系统首次点亮 macOS 桌面，再按收益从高到低逐项拉满外设与流畅度。**

- **绝不一口吃成胖子**：首次点亮前不把 GPU Metal、DPU 直出、165 Hz 高刷、12 GiB 内存扩容、Wi-Fi/BT、双功放音频、双 C 口 OTG 全堆在同一次启动里，确保一旦卡死/黑屏可以通过 USB CDC 串口日志 + `ramoops` 清晰二分定位。
- **随时可无损回退**：整个过程 `slot_a` 原厂 Android 保持只读不动；随时可通过 `fastboot.exe --set-active=a` 一键切回原厂系统，外加 96 分区 + 12 份 GPT 备份与 9008 救砖底包兜底。

---

## 二、首次点亮前必须盯紧的 4 个技术约束

1. **高区 12 GiB 内存已由实机 live FDT 校准方向，但精确边界仍需复核**：
   - 当前 [MemoryMapLib.c](../port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c) 沿用 `TB710FU` 的 5 GiB 临时窗口（`0x8C0000000..0x9FFFFFFFF`）。
   - 阶段 1.3 已通过调试版 UEFI 的 `Tb321fuRamoopsDxe` 从 ABL 运行时 live FDT 读到非零 `/memory/reg` 与 `/reserved-memory`（原始记录见 [logs/livefdt-pstore-20261221.txt](../logs/livefdt-pstore-20261221.txt)），**已满足“无需退回 TWRP、可继续推进”的条件**；但原始 pstore 日志存在比特误码，**首次点亮仍保守维持 5 GiB 窗口**，进桌面后再扩满 12 GiB，并在首次冷启前用干净 FDT 再核对一次窗口边界。
2. **原生竖屏 `1600×2560` 与 DPU/GPU 降级路径**：
   - [board.toml](../port/tb321fu/board.toml) 当前默认启用了 `gpu-metal=1`、`dpu-scanout=2`。
   - 首次引导如遇黑屏、花屏或早期 panic，第一时间退回保守纯 GOP 帧缓冲参数（保留 `tb710fu-gop=1`、`tb710fu-cdc=1`、`tb710fu-touch=3`、`tb710fu-backlight=2`，临时关闭 `gpu-metal`、`dpu-scanout`、`wifi`、`bt`），先稳定进桌面再逐项恢复。
3. **双 Type-C 口切换（`tlmm 58` / `tlmm 29`）**：
   - Y700 双 Type-C 口共享单一 `usb_1` 控制器（`0x0A600000`）。
   - 早期调试与首次引导**一律固定插长边口（C1）**连接主板后置 USB 3.x 口，保证 Fastboot、TWRP 与 XNU USB CDC 串口日志稳定。
4. **明确后置的未移植模块**：
   - 本机原厂固件提取（`gen70900_zap.mbn`、`adsp`/`cdsp`、`vpu33_p4.mbn`、`sensors.pack`）、2×`AW882xx` 扬声器（`&i2c8`）、`WCN7850` Wi-Fi/BT、双 C 口 OTG 切换、传感器（`lsm6dso`/`stk_stk3a5x`）与 Iris33 硬解，均放到阶段 3/4 逐个落地。

---

## 三、四阶段整体计划

### 阶段 0：安全底座、UEFI 闭环与核心代码移植（已完成 ✅）
- [x] 准备并校验 9008 救砖底座（`backups/tb321fu-9008-base/`）与 TWRP 临时引导镜像。
- [x] 解锁 Bootloader（`unlocked: yes`），完成 9008 EDL 无损备份（96 个原厂关键分区 + 12 份 GPT 主备表，110 文件 `SHA256SUMS.txt` 全量通过）。
- [x] 跑通 `fastboot boot` 内存热启至 `UniXNU.efi`，打通 `0xA2000000 ramoops` 自动重启回 Android + 0.2s 免 Root 读串口日志闭环，构建并拉回精简日志版 `--lzma` UEFI（Run 14）。
- [x] 完成 macOS 27.3 (`26C5035r`) 核心板级代码适配（8 核 CPUFreq、`KTZ8866` 背光、`NT36523N` SPI4 触控、CSOT `1600×2560` EDID、实测 `userdata` LBA 与芯片序列号 `0xa85f1ebf`）并触发云端全量 CI。

### 阶段 1：收口 CI 产物 + 免刷机硬件测绘（已完成 ✅，全程零分区写入）
> **阶段目标**：拿到可刷写的绿色 CI 产物，并用只读临时热启把内存表、GOP 几何和原厂固件全部摸清。

- [x] **1.1 核查并拉取云端产物**：
  - `macos-kernel.yml` 以 `stage=prelink` 重触发 run **`50815881824`**：`completed/success`，产物已解压至 `inputs/ci/prelink-50815881824/`；`kernel/kernel.macho` 143,278,080 B，SHA-256 `6f9a3a85775e5f6e93321ac1696414154cbd0eac00b223f9b9b79973ee6b3a27`（与 `build-result.json` 一致），`logs/prelink.log` 显示 `unresolved closure references: 0; stubbed functions: 0`，`l2-gpu-verify.json` 为 `PASS`。
  - `macos-userdata.yml` run **`50807925456`**：`completed/success`，`data.dbr` 已拉取至 `inputs/ci/seed-50807925456/data.dbr`（21,635,232 B，SHA-256 `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467`）。
  - `userdata-root.img`（`50805173259`，约 14.13 GB）按流量约束暂留云端，进入阶段 2 正式落盘前再一次性下载并校验。
- [x] **1.2 验证 `--lzma` UEFI 实机热启**：
  - 长边口（C1）连主板后置口进入 Fastboot，执行 `fastboot.exe boot inputs/uefi-ci/tb321fu-uefi-lzma-boot.img < /dev/null`（以及后续 `inputs/ci/uefi-50811208800/tb321fu-uefi-lzma-boot.img`，3,153,920 B，SHA-256 `27b3fef8e77e030b986053c5e47810aedb86dbbbcc4e823c2c20f61e96ee6a12`）均从内存临时启动并自动重启回 Android，未写任何分区。
  - 回收日志确认 `SEC: FV decompressed (Success)`、`SimpleFbDxe`（4 B/px BGRA，配置 `1600×2560`）、`Tb321fuKeyInput`、`Tb321fuRamoopsDxe`、`UniXNURamDiskDxe`、`DarwinBoot.efi` 驱动加载及 `UniXNU.efi` 启动到内置菜单。
- [x] **1.3 实机内存测绘 + 只读提取原厂固件**：
  - 原计划 TWRP 实机读取因 100 MiB `recovery` 镜像超过 ABL 96 MiB 缓冲（`Bad Buffer Size`）且拼接 ramdisk 会被 ABL 叠加 `init_boot_a` 引导回 Android 而改走方案 B：由调试版 `Tb321fuRamoopsDxe` 直接从 ABL 运行时 live FDT 打印 `/memory/reg` 与 `/reserved-memory`（已合入 commit `66a65cd`）。
  - 实测 `LIVEFDT: x0=0xB73BF000 totalsize=102369`，并读到非零 `/memory` reg 与 `/reserved-memory`（含 `ramoops@0xa2000000 + 0x400000`）。原始日志见 [logs/livefdt-pstore-20261221.txt](../logs/livefdt-pstore-20261221.txt)（83,638 B，SHA-256 `2fc2715e667dbaad753ea7e6f198cab788557068f49c6ab977059eb4c2b4774c`）。该日志有比特误码，仅支持“非零 live FDT 已读到”的结论，精确边界仍建议首次冷启前用干净 FDT 复核。
  - 只读备份与离线提取已完成：从 `modem_a.img` / `bluetooth_a.img` 提取 365 + 66 个固件文件，从 `super_7.img` EROFS 提取 233 个 `/vendor/firmware` 文件及 75 个 `acdbdata`、109 个 `sensors` 文件至 `backups/TB321FU-ZUXOS-1.5.10.184/`。
- [x] **阶段 1 退出门槛已满足**：绿色 `kernel.macho` + `data.dbr` 本地就绪；`userdata-root.img` 云端按需拉取；实机 live FDT 非零 `LIVEFDT` 证据已取得；校准后的 `--lzma` UEFI 与 `stage1-gop-safe` `vendor_boot_b` 产物已生成并校验。

### 阶段 2：双系统安全落地 & 首次点亮 macOS 桌面（工具链已完成、已授权，**尚未执行首刷** ⏳）
> **硬性审批门禁**：修改 `LUN0` GPT 分区表与写入 `slot_b` 前，必须向用户展示精确 LBA 拆分方案、回退步骤并取得明确确认。当前采用“不改 GPT”方案，且截至 2026-12-22 **未写入任何分区**。
>
> **当前事实（不得写成已完成）**：当前仅完成阶段 1 的 UEFI-only 临时热启，**尚未证明已进入 XNU 早期**；`kernel.macho`、`boot_args`、`mach_kernel`、`UNXNFAT1`、`kprintf` 在全部实机日志中均 0 命中，`DarwinBoot.efi` 仅见驱动加载记录。详见 [XNU_EARLY_TEST_PLAN.md](./XNU_EARLY_TEST_PLAN.md)。

- [ ] **2.1 保护 `slot_a` 并直接写入整段 `userdata`（不改 GPT）**（待执行）：
  - 确认 `slot_a` 所有原厂分区零修改；不再拆 `unixnu` 分区，改由 `tb710fu-root-partition=userdata` 直接定位现有 `userdata`（LBA `3613096..60884986`，~218.5 GiB），用 `fastboot flash userdata userdata-root.img` 写入；GPT 主备表保持原厂 12 份备份不变。
- [ ] **2.2 打包并刷入 `slot_b` 三件套**（产物已备齐，待执行）：
  - `boot_b`：校准后的 `--lzma` UEFI（`inputs/ci/uefi-50825918802/tb321fu-uefi-lzma-boot.img`，3,153,920 B，SHA-256 `87c803655265f70a107ce002279521387374b5c1ac4b687f1b9e64d6d00f8a81`）；
  - `vendor_boot_b`：`stage1-gop-safe/vendor_boot_b.img`（100,663,296 B，SHA-256 `6de513ca48e7f8289ad7be0c7de4db671dfdc8f808f6d7a8720b20fd1c7d36c9`），FAT payload 含 `unixnu.toml`、LZMA `kernel.macho`、`kernel.macho.adt`、`data.dbr`；
  - `vbmeta_b`：关闭校验；
  - 切换 `fastboot.exe --set-active=b` 进行首次冷启。
  - 以上写入仅由 `scripts/flash_stage2.sh --apply` 在根镜像 SHA-256 校验通过后执行；**未执行前禁止运行 `--apply`**。
- [ ] **2.3 首次启动联调与验收**（待执行）：
  - 通过长边口（C1）捕获 XNU USB CDC 串口日志（VID/PID/序列号仍待实机确认，见 [RECOVERY.md](./RECOVERY.md) 第 4.1 节）；若遇显示/GPU 早期卡死，先切换保守纯 GOP 启动参数跑通桌面。
  - **阶段 2 验收标准**：
    1. XNU 稳定挂载 `userdata` 上的 APFS 根卷与持久化 Data 卷；
    2. 屏幕点亮进入 macOS 桌面 / 登录界面；
    3. `KTZ8866` 背光亮度调节、`NT36523N` 多点触控与实体按键工作正常；
    4. 验证 `fastboot --set-active=a` 可一键无损回原厂 Android。

#### 阶段 2 当前阻塞与零刷写前置验证
- **阻塞点**：现有临时启动的 `fastboot boot` 镜像均为 UEFI-only（`ramdisk_size = 0`、无 `UNXNFAT1` 载荷），只能到达 `UniXNU` 内置菜单并选择 `exit` 返回固件，随后 `[Bds] Unable to boot!` → `EfiResetCold` 回到 Android；因此当前无法用零刷写路径证明进入 XNU 早期。
- **下一步**：按 [XNU_EARLY_TEST_PLAN.md](./XNU_EARLY_TEST_PLAN.md) 执行“零刷写前置验证”——先验证 `fastboot boot` 是否能临时消费带 payload 的 boot/vendor_boot 变体，并补齐 XNU 入口/早期初始化/失败回收日志标记与捕获链路；该验证通过前不进入 2.1/2.2 写入。

### 阶段 3：追平原生流畅体验（高收益外设逐项开启 🚀）
按体感收益从高到低逐项启用、逐项回归验证：
- [ ] **3.1 Adreno 750 NativeMetal + DPU 直出 & 横屏/高刷**：
  - 合入 Y700 原厂 `gen70900_zap.mbn` 固件与 OPP 表（含 903 MHz），依次验证 `gpu-metal=1`、`dpu-scanout=2`；
  - 解决原生竖屏 `1600×2560` 的横屏旋转适配，并从 60 Hz 逐步上探 120 Hz / 165 Hz。
- [ ] **3.2 释放 12 GiB 完整内存**：
  - 依据阶段 1 实测 live FDT 的 12 GiB DDR Bank 扩展 [MemoryMapLib.c](../port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c) 与 `owned_memory_size`，完成稳定性压测。
- [ ] **3.3 Wi-Fi 7 & 蓝牙（`WCN7850`）**：
  - 启用 `wifi=5`（PCIe0 + `tlmm 16`）与 `bt=4`（UART14 + `tlmm 17`），打通联网与蓝牙键鼠。
- [ ] **3.4 电池电量与真休眠唤醒**：
  - 校准 ADSP `pmic-glink battmgr`（核对充放电电流正负号）与 `platform-sleep=1` 单击电源键亮屏唤醒。

### 阶段 4：补齐日用外设与双系统封装 ✨
- [ ] **4.1 扬声器与音频**：将 `TB710FU` 的 4×`AW88461` 替换为 Y700 的 2×`AW882xx`（`&i2c8` `0x34`/`0x37`，复位 `tlmm 120`/`128`）+ `WCD9395`（SWR1/SWR2）。
- [ ] **4.2 双 Type-C OTG / USB 3.0**：补齐 `tlmm 58`（C1/C2 通道切换）、`tlmm 29`（C1 方向）及 `&i2c6` 外围芯片（`ptn3222`/`ps5169`/`fsa4480`）适配。
- [ ] **4.3 传感器与自动亮度/自动旋转**：提取本机 `sensors.pack`，适配 `lsm6dso`（IMU）+ `stk_stk3a5x`（光感）。
- [ ] **4.4 视频硬解与双系统工具链**：启用 Iris33（`vpu33_p4.mbn`），并参考 `onepluspad-2pro-macos` 沉淀一键打包、升级与 Android/macOS 切换脚本。
