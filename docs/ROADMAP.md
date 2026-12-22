# 整体移植路线图与阶段计划（ROADMAP）

> **更新时间**：2026-12-22（阶段 2B 零写入已验证嵌入式 payload mailbox 与真实 UniXNU 启动项；DarwinBoot/XNU 仍待测；首刷继续暂停）
> **目标设备**：Lenovo Legion Y700 8 Gen 3（`TB321FU` / `TB321FU_PRC`，SM8650 8 核，12 GiB RAM + 256 GiB UFS，CSOT `NT36523N` 面板）  
> **关联文档**：[HANDOFF.md](../HANDOFF.md)（实时交接状态与下一步操作）、[RECOVERY.md](./RECOVERY.md)（备份、回退与 9008 救砖）、[XNU_EARLY_TEST_PLAN.md](./XNU_EARLY_TEST_PLAN.md)（当前实机证据链与零刷写 XNU 早期测试方案）、[TB321FU_vs_TB710FU.md](../port/TB321FU_vs_TB710FU.md)（板级硬件差异对照）

---

## 一、核心策略（当前唯一主线）

**先在不写入任何分区、不切换槽位的前提下，证明 TB321FU 能从临时 UEFI payload 进入 DarwinBoot，并取得 XNU 入口/早期执行的可追溯证据；再评审是否进入阶段 2 写入。** 参考项目报告必须先完成证据与适用性复核，不能直接把参考项目的实现复制到 TB321FU。

- **绝不一口吃成胖子**：首次点亮前不把 GPU Metal、DPU 直出、165 Hz 高刷、12 GiB 内存扩容、Wi-Fi/BT、双功放音频、双 C 口 OTG 全堆在同一次启动里，确保一旦卡死/黑屏可以通过 USB CDC 串口日志 + `ramoops` 清晰二分定位。
- **当前保持零写入**：`slot_a` 与 GPT 不动，不执行 `fastboot flash`、`erase`、`--set-active`。现有 96 分区与 12 份 GPT 备份、9008 救砖底包继续保留，但不将“有备份”视为可以提前刷写的理由。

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

### 阶段 2：DarwinBoot / XNU 零写入验证（当前阶段，部分完成）
> **当前状态（2026-12-22 更新）**：此前阶段 2 首刷计划暂停。阶段 2B 已零写入实测通过：BootShim mailbox → 补丁 `0006` 新版 `UniXNURamDiskDxe` 解包 `UNXNFAT1` → FAT → `EFI/UniXNU/unixnu.toml`（5 entries）→ UniXNU 真实启动项（hold 变体 `default="reset"` → 冷复位回 Android `_a`）。**尚未证明 DarwinBoot 执行、内核装载或 XNU 早期初始化**。2026-12-22 已用 T2 收紧后的 `0006` 在 CI 重建 UEFI（run `51007488053`，`tb321fu-uefi-lzma-boot.img` SHA-256 `2e5afcbe…95d8`，见 `docs/T6_PREREQ_UEFI_REBUILD.md`）；下一步需用该新 UEFI 重建 `default="xnu"` 完整嵌入候选，并按 `docs/T5_XNU_LOG_SINK_EVALUATION.md` 先解决 XNU 早期日志落点（当前 5 GiB 窗口预计在高 bank、`0xA2000000` 在 span 外，需显式映射，T5 仍 BLOCKED）。此前“根镜像校验后按 `stage1-gop-safe` 首刷”的条件性授权不再作为当前执行指令。

> **Agent 执行顺序**：T0–T5 先独立收口，T6 仅主机侧构建，T7 需用户对具体零写入测试单独确认。详见 [docs/AGENT_EXECUTION_PLAN.md](./AGENT_EXECUTION_PLAN.md)。

- [ ] **2.1 当前主线任务收口**：继续完成 DarwinBoot 启动能力源码审查、XNU 入口/早期日志标记核对、USB/设备身份识别与日志链路检查；当前主线工作不因路线修订而中断。仅主机/只读操作。
- [ ] **2.2 参考项目证据复核**：审查 [REFERENCE_PROJECT_COMPARISON.md](./REFERENCE_PROJECT_COMPARISON.md)，核实各仓库 commit、关键源码、实机证据等级、许可证与 TB321FU 可复用边界；形成复用/改写/实测/暂缓清单。
- [x] **2.3 主机侧 payload 验证**：确认 UEFI boot image 的 ramdisk/payload 传递、`UNXNFAT1` 识别、FAT 内容、kernel/ADT 哈希、boot_args、镜像大小与 ABL 临时启动缓冲限制；先运行主机测试。（阶段 2B：新 UEFI `uefi-50984400316`、补丁 `0006`、probe/hold 候选清单与哈希已校验，mailbox 解包已实机复核；T2 收紧后的 `0006` 已由 run `51007488053` 重建为 `uefi-51007488053`，补丁序列与产物哈希见 `docs/T6_PREREQ_UEFI_REBUILD.md`）
- [ ] **2.4 `fastboot boot` 零写入实测**：只有 2.1–2.3 通过后才进行临时内存启动；测试前后确认 `current-slot=a`，严禁 `flash`、`erase`、`--set-active`、GPT 修改。目标依次为 payload 被 UEFI 识别、出现真实启动项、DarwinBoot 执行、XNU 入口与早期标记。（**部分完成**：Payload 交接与 UniXNU 真实启动项已通过；DarwinBoot 执行与 XNU 入口/早期未测）
- [ ] **2.5 证据验收**：保存原始日志、大小、SHA-256、commit/构建产物关系。CDC 身份未确认时不能假定可用；CDC 不是 XNU 启动先决条件，必须保留 ramoops 等只读回收路径。（阶段 2B probe/hold 原始 pstore 已留存于本地 `logs/stage2c-*`）
- [ ] **2.6 写入阶段重新审批（尚未批准执行）**：仅当 DarwinBoot/XNU 证据链通过、参考项目复核完成、恢复方案再次审查后，提交新的精确写入计划；必须重新取得用户明确确认。此前不下载 14.13 GB `userdata-root.img`，不运行 `scripts/flash_stage2.sh --apply`。

**阶段 2 当前退出门槛**：不得以 UEFI 菜单、驱动加载、RamDisk DXE 建立块设备、主机编译成功或参考设备成功代替 TB321FU 的 DarwinBoot/XNU 实机证据。（阶段 2B 的 payload/启动项证据仍不能替代 DarwinBoot/XNU 执行证据）

---
### 阶段 3：追平原生流畅体验（阶段 2 通过且另行批准后启动）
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

### 阶段 4：补齐日用外设与双系统封装（阶段 3 稳定后启动）
- [ ] **4.1 扬声器与音频**：将 `TB710FU` 的 4×`AW88461` 替换为 Y700 的 2×`AW882xx`（`&i2c8` `0x34`/`0x37`，复位 `tlmm 120`/`128`）+ `WCD9395`（SWR1/SWR2）。
- [ ] **4.2 双 Type-C OTG / USB 3.0**：补齐 `tlmm 58`（C1/C2 通道切换）、`tlmm 29`（C1 方向）及 `&i2c6` 外围芯片（`ptn3222`/`ps5169`/`fsa4480`）适配。
- [ ] **4.3 传感器与自动亮度/自动旋转**：提取本机 `sensors.pack`，适配 `lsm6dso`（IMU）+ `stk_stk3a5x`（光感）。
- [ ] **4.4 视频硬解与双系统工具链**：启用 Iris33（`vpu33_p4.mbn`），并参考 `onepluspad-2pro-macos` 沉淀一键打包、升级与 Android/macOS 切换脚本。


## 五、统一执行禁令与文档优先级

- 当前禁止：下载完整 `userdata-root.img`、运行 `scripts/flash_stage2.sh --apply`、任何 `fastboot flash`/`erase`/`--set-active`、GPT 修改、`recovery_b` 实际刷写。
- 当前允许：源码只读审查、主机侧构建/静态验证、只读设备信息采集；通过前置门槛后可执行 `fastboot boot` 临时启动（不写分区）。
- `HANDOFF.md` 记录当前状态；本文件定义路线；`XNU_EARLY_TEST_PLAN.md` 定义零写入测试；`RECOVERY.md` 定义恢复边界。冲突时以最新路线修订为准。
- 参考项目结论必须标明证据等级，不能代替 TB321FU 实机验证。
