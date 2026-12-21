# 整体移植路线图与阶段计划（ROADMAP）

> **更新时间**：2026-12-21  
> **目标设备**：Lenovo Legion Y700 8 Gen 3（`TB321FU` / `TB321FU_PRC`，SM8650 8 核，12 GiB RAM + 256 GiB UFS，CSOT `NT36523N` 面板）  
> **关联文档**：[HANDOFF.md](../HANDOFF.md)（实时交接状态与下一步操作）、[RECOVERY.md](./RECOVERY.md)（备份、回退与 9008 救砖）、[TB321FU_vs_TB710FU.md](../port/TB321FU_vs_TB710FU.md)（板级硬件差异对照）

---

## 一、核心策略（唯一主线）

**先以“零动 `slot_a` 原厂 Android + 保守启动参数”跑通 `slot_b` 双系统首次点亮 macOS 桌面，再按收益从高到低逐项拉满外设与流畅度。**

- **绝不一口吃成胖子**：首次点亮前不把 GPU Metal、DPU 直出、165 Hz 高刷、12 GiB 内存扩容、Wi-Fi/BT、双功放音频、双 C 口 OTG 全堆在同一次启动里，确保一旦卡死/黑屏可以通过 USB CDC 串口日志 + `ramoops` 清晰二分定位。
- **随时可无损回退**：整个过程 `slot_a` 原厂 Android 保持只读不动；随时可通过 `fastboot.exe --set-active=a` 一键切回原厂系统，外加 96 分区 + 12 份 GPT 备份与 9008 救砖底包兜底。

---

## 二、首次点亮前必须盯紧的 4 个技术约束

1. **高区 12 GiB 内存尚未用实机 FDT 校准**：
   - 当前 [MemoryMapLib.c](../port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c) 沿用 `TB710FU` 的 5 GiB 临时窗口（`0x8C0000000..0x9FFFFFFFF`）。
   - 上机刷写前，**必须先用 TWRP 读取实时 `/sys/firmware/devicetree/base/memory` 与 `/reserved-memory`**，验证当前窗口完全落在物理 DDR 内且不踩保留区；**首次点亮仍保守维持 5 GiB 窗口**，进桌面后再扩满 12 GiB。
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

### 阶段 1：收口 CI 产物 + 免刷机硬件测绘（进行中 🔄，零风险）
> **阶段目标**：拿到可刷写的绿色 CI 产物，并用两次只读 `fastboot boot` 把内存表、GOP 几何和原厂固件全部摸清。

- [ ] **1.1 核查并拉取云端产物**：
  - 检查 `macos-kernel.yml` run `50805285673`（`prelink`）与 `macos-userdata.yml` run `50805173259`（`data.dbr` + `userdata-root.img`）。
  - 若任一失败，下载失败日志定位修复并重跑直至绿灯；成功后用 `gh run download` 拉回本地并核验校验和。
- [ ] **1.2 验证 `--lzma` UEFI 实机热启**：
  - 长边口（C1）连主板后置口进入 Fastboot，执行 `fastboot.exe boot inputs/uefi-ci/tb321fu-uefi-lzma-boot.img < /dev/null`。
  - 自动重启回 Android 后读取 `SYSTEM_LAST_KMSG`，确认 `SimpleFb` GOP 实测宽高/Stride、`0x80000043` 日志清晰度以及 `DarwinBoot` LZMA 模块就绪。
- [ ] **1.3 TWRP 实机内存测绘 + 只读提取原厂固件**：
  - 执行 `fastboot.exe boot inputs/twrp-3.7.1_12-TB321FU-b0006-landscape.img < /dev/null`。
  - 导出实时 `/sys/firmware/devicetree/base/memory` 与 `/reserved-memory`（保存至 `backups/TB321FU-ZUXOS-1.5.10.184/hw/`），核对并校准 [MemoryMapLib.c](../port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c) 及 [board.toml](../port/tb321fu/board.toml) `[payload.adt]`。
  - 只读备份本机 `/vendor/firmware_mnt`（重点保留 `gen70900_zap.mbn`、`adsp.*`、`cdsp.*`、`vpu33_p4.mbn`、触控及传感器配置）至 `backups/`，为阶段 3/4 备用。
- [ ] **阶段 1 退出门槛**：绿色 kernel/prelink + `data.dbr` + `userdata-root.img` 全部在本地就绪；实机 GOP 几何与 12 GiB FDT 内存段核验完毕；必要时已重编校准后的 `--lzma` UEFI。

### 阶段 2：双系统安全落地 & 首次点亮 macOS 桌面（核心里程碑 🎯）
> **硬性审批门禁**：修改 `LUN0` GPT 分区表与写入 `slot_b` 前，必须向用户展示精确 LBA 拆分方案、回退步骤并取得明确确认。

- [ ] **2.1 保护 `slot_a` 并直接写入整段 `userdata`（不改 GPT）**：
  - 确认 `slot_a` 所有原厂分区零修改；不再拆 `unixnu` 分区，改由 `tb710fu-root-partition=userdata` 直接定位现有 `userdata`（LBA `3613096..60884986`，~218.5 GiB），用 `fastboot flash userdata userdata-root.img` 写入；GPT 主备表保持原厂 12 份备份不变。
- [ ] **2.2 打包并刷入 `slot_b` 三件套**：
  - `boot_b`：校准后的 `--lzma` UEFI；
  - `vendor_boot_b`：打包 `kernel.macho`（LZMA）+ `devicetree.img4` + `data.dbr`；
  - `vbmeta_b`：关闭校验；
  - 切换 `fastboot.exe --set-active=b` 进行首次冷启。
- [ ] **2.3 首次启动联调与验收**：
  - 通过长边口（C1）捕获 XNU USB CDC 串口日志；若遇显示/GPU 早期卡死，先切换保守纯 GOP 启动参数跑通桌面。
  - **阶段 2 验收标准**：
    1. XNU 稳定挂载 `userdata` 上的 APFS 根卷与持久化 Data 卷；
    2. 屏幕点亮进入 macOS 桌面 / 登录界面；
    3. `KTZ8866` 背光亮度调节、`NT36523N` 多点触控与实体按键工作正常；
    4. 验证 `fastboot --set-active=a` 可一键无损回原厂 Android。

### 阶段 3：追平原生流畅体验（高收益外设逐项开启 🚀）
按体感收益从高到低逐项启用、逐项回归验证：
- [ ] **3.1 Adreno 750 NativeMetal + DPU 直出 & 横屏/高刷**：
  - 合入 Y700 原厂 `gen70900_zap.mbn` 固件与 OPP 表（含 903 MHz），依次验证 `gpu-metal=1`、`dpu-scanout=2`；
  - 解决原生竖屏 `1600×2560` 的横屏旋转适配，并从 60 Hz 逐步上探 120 Hz / 165 Hz。
- [ ] **3.2 释放 12 GiB 完整内存**：
  - 依据阶段 1 实测 12 GiB DDR Bank 扩展 [MemoryMapLib.c](../port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c) 与 `owned_memory_size`，完成稳定性压测。
- [ ] **3.3 Wi-Fi 7 & 蓝牙（`WCN7850`）**：
  - 启用 `wifi=5`（PCIe0 + `tlmm 16`）与 `bt=4`（UART14 + `tlmm 17`），打通联网与蓝牙键鼠。
- [ ] **3.4 电池电量与真休眠唤醒**：
  - 校准 ADSP `pmic-glink battmgr`（核对充放电电流正负号）与 `platform-sleep=1` 单击电源键亮屏唤醒。

### 阶段 4：补齐日用外设与双系统封装 ✨
- [ ] **4.1 扬声器与音频**：将 `TB710FU` 的 4×`AW88461` 替换为 Y700 的 2×`AW882xx`（`&i2c8` `0x34`/`0x37`，复位 `tlmm 120`/`128`）+ `WCD9395`（SWR1/SWR2）。
- [ ] **4.2 双 Type-C OTG / USB 3.0**：补齐 `tlmm 58`（C1/C2 通道切换）、`tlmm 29`（C1 方向）及 `&i2c6` 外围芯片（`ptn3222`/`ps5169`/`fsa4480`）适配。
- [ ] **4.3 传感器与自动亮度/自动旋转**：提取本机 `sensors.pack`，适配 `lsm6dso`（IMU）+ `stk_stk3a5x`（光感）。
- [ ] **4.4 视频硬解与双系统工具链**：启用 Iris33（`vpu33_p4.mbn`），并参考 `onepluspad-2pro-macos` 沉淀一键打包、升级与 Android/macOS 切换脚本。
