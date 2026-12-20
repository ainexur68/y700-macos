# 交接文档（HANDOFF）

**交接时间**：2026-12-21  
**目标设备**：联想拯救者 Y700 8 Gen 3（实机已验证：`TB321FU` / `TB321FU_PRC` / `Prc_Kirby PVT2` / Snapdragon 8 Gen 3 SM8650 / 12 GiB RAM + 256 GiB UFS / `CSOT` `NT36523N` 面板）  
**用户诉求**：  
1. 平板内**无需要保留的个人数据**，可清空用于调试。
2. **唯一硬性要求**：操作前必须先备份，并保留可靠的**回退与救砖方案**，不能搞成无法恢复的砖。
3. 目标是尽量复刻类似 `yzddmr6/onepluspad-2pro-macos` 的原生流畅 macOS 体验。

---

## 1. 当前项目状态（真机已连接并完成初探，待 BL 解锁与备份）

- [x] 已在 `/home/k/01-code/y700-macos` 建立独立工作区（与 `/home/k/01-code/ops-master` 隔离）。
- [x] 已建立 `AGENTS.md`、`README.md`、`docs/RECOVERY.md`、`.gitignore`、`scripts/probe_device.sh`、`scripts/fetch_upstreams.sh`。
- [x] 已完成宿主机联调通路核实与真机首次只读体检（2026-12-20，日志 `logs/probe-20261220-132636.txt`）：
  - 确认为 **Lenovo `TB321FU`（`TB321FU_PRC` 国行版，SM8650 8 核，12 GiB RAM + 256 GiB UFS）**，运行 **ZUXOS 1.5.10.184（Android 16 / SDK 36，Linux 6.1.124）**。
  - 当前活动槽位 `_a`，**Bootloader 未解锁（`ro.boot.flash.locked=1`）**，未 Root。
- [x] **已完成克隆上游参考仓库到 `upstream/`**（`UniXNU`、`UniXNU-tb710fu`、`armada-tb321fu`、`onepluspad-2pro-macos`、`tb321fu-linux`），并在 [port/TB321FU_vs_TB710FU.md](file:///home/k/01-code/y700-macos/port/TB321FU_vs_TB710FU.md) 建立 `TB321FU` 与 `TB710FU` 硬件差异对照清单。
- [x] **已建立 `port/tb321fu/` 移植工程骨架与 GitHub Actions 工作流**（对齐 `macos-27.3-26C5035r`）：
  - `board.toml`、`feeds.toml`、`upstream.lock.json`、`configs/tb321fu_macos_defconfig`、`dts/sm8650-lenovo-tb321fu{,-csot}.dts`、`package/Tb321fuHardwareMap.h`
  - `firmware/overlay/Platforms/Lenovo/tb321fuPkg/`（8 核 `PcdCoreCount=8`、`1600×2560` GOP 配置、`Tb321fuKeyInputDxe`、`Tb321fuRamoopsDxe`、临时内存映射 `MemoryMapLib.c` 及 `check-board.py`）
  - `.github/workflows/preflight.yml` 与 `.github/workflows/uefi.yml`（**首个云端 UEFI 构建已成功**：run `50587510287` 在 `macos-26` 上编译并校验通过 `SILICIUM_UEFI.fd`）
  - 已补充 `TB321FU` 硬件适配基础头文件与宿主单测（`Tb321fuHardwareMap.h`、`Tb321fuKtz8866.h`、`Tb321fuTouchConfig.h`、`tb321fu_hw_host_test.c`）
  - 备份脚本 [scripts/dump_backup_twrp.sh](file:///home/k/01-code/y700-macos/scripts/dump_backup_twrp.sh) 已就绪，远程仓库已指向 `git@github.com:ainexur68/y700-macos.git`。
- [x] **已准备并校验 9008 救砖底座**（`backups/tb321fu-9008-base/`，`ZUI 17.0.12` 底层固件 + `xbl_s_devprg_ns.melf` + `QSaharaServer.exe` / `fh_loader.exe`，含可重启恢复 Android 系统的 `super_1..8.img`）与 TWRP（`inputs/twrp-3.7.1_12-TB321FU-b0006-landscape.img`）。
- [x] **已完成 Windows 驱动自动化绑定与 Bootloader 解锁**：
  - 安装 WHQL 签名 Google Fastboot USB 驱动（`USB\VID_18D1&PID_D00D`）与 Qualcomm 9008 串口驱动（`USB\VID_05C6&PID_9008`）。
  - 通过本地 [gen_lenovo_unlock_img.py](file:///home/k/01-code/y700-macos/scripts/gen_lenovo_unlock_img.py)（`--mode zui`）生成解锁令牌并完成 `fastboot flash unlock` / `oem unlock-go` 解锁（实测 `unlocked: yes`，`current-slot: a`）。
- [x] **已完成无损 9008 EDL 全量原厂关键分区备份与片上硬件 SHA-256 校验**（`backups/TB321FU-ZUXOS-1.5.10.184/`）：
  - 导出并比对通过 **96 个原厂关键分区**（含 `boot_a/b`、`init_boot_a/b`、`vendor_boot_a/b`、`recovery_a/b`、`dtbo_a/b`、`vbmeta*_a/b`、`uefi_a/b`、`abl_a/b`、`xbl*_a/b`、`aop*_a/b`、`hyp_a/b`、`tz_a/b`、`devcfg_a/b`、`modem_a`、`persist`、`modemst1/2`、`fsg`、`fsc`、`devinfo`、`proinfo`、`lenovocust`、`lenovolock`、`lenovoraw`、`cdt`、`ddr` 等）及 **12 份实时 GPT 主备表（`gpt_main/backup 0..5`）**，共 110 个文件全部通过 `sha256sum -c SHA256SUMS.txt` 校验（注：`modem_b` 因 15s 串口超时未完整导出已剔除，`modem_a` 及所有核心分区均完整）。
- [x] **已打通 UEFI 内存热启（`fastboot boot`）、实机点亮与全自动免 Root 日志回收闭环（2026-12-21，commit `cb7495e` / Run 9）**：
  - 定位并解决 Y700 ABL 对 `fastboot boot` 容器的限制：必须使用**未压缩** `BootShim + FD`、`header_version = 4`、`signature_size = 0`、**不追加尾部 DTB**、`BootShim` ARM64 头为 `text_offset = 0x0, flags = 0xa`（[ci_firmware.py](file:///home/k/01-code/y700-macos/port/tb321fu/tools/ci_firmware.py)）。
  - 在 [MemoryMapLib.c](file:///home/k/01-code/y700-macos/port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c) 将实机 DT[6] 的 `MPSS_Reserved`（`0x86B00000..0x9B000000`）标为 `HobOnlyNoCacheSetting` 避免 MMU/XPU 冲突，并将 Linux `ramoops@0xA2000000`（`4 MiB`）映射为 `UNCACHED_UNBUFFERED_XN`。
  - 通过 [0002-simplefb-tb321fu-diag.patch](file:///home/k/01-code/y700-macos/port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch) 将 `BootShim` + `FrameBufferSerialPortLib` 日志实时镜像至 `0xA2000000`（`DBGC`），并将 `ArchSec`/`BootManager` 异常/无系统退出改为 `PSCI SYSTEM_RESET` / `EfiResetCold`——实测 **32 秒内自动重启回 Android，PC 通过 `adb shell dumpsys dropbox SYSTEM_LAST_KMSG --print` 在 0.2 秒内免 Root 读出完整 UEFI 串口日志**。
  - 实机日志已确认：`SILICIUM_UEFI.fd` 完整跑通 `BootShim -> Sec -> MMU (48 regions) -> DxeCore -> SimpleFbDxe -> Tb321fuKeyInputDxe -> Tb321fuRamoopsDxe -> UniXNURamDiskDxe -> UniXNUDxe -> DarwinBoot -> BdsDxe -> UniXNU.efi`。同时实测确认 `v4 fastboot boot` 下 ABL 固定递交 `vendor_boot_a + init_boot_a`（`0xA2E800` 字节）而忽略 `boot` 内嵌 ramdisk，因此后续 macOS payload 需经 UFS 分区或 `vendor_boot` 递交。
- [ ] **下一步：验证 UFS (`TB321FU_ENABLE_UFS=1`) + 构建 macOS 27.3 内核 / Prelink / Userdata CI 流水线并落地安装**：
  1. 从最新 `uefi-ci-latest` 拉取 `tb321fu-uefi-ufs-boot.img`（`--ufs --lzma`），通过 `fastboot boot` 热启并通过 `SYSTEM_LAST_KMSG` 确认 `UFSDxe` 正常枚举内部 UFS 块设备（`sda`~`sdf`）。
  2. 参考 `upstream/UniXNU-tb710fu/` 在 `port/tb321fu/` 与 `.github/workflows/` 移植补全 `macos-kernel.yml`、`macos-prelink.yml`、`macos-userdata.yml`（先保底可启动核：`SourceStorage` UFS、`GopDisplay`、`KTZ8866` 背光、`USB CDC` 日志/OTG、`NT36523N` 触控、`A750` NativeMetal）。
  3. 需要用户一次性执行 `gh auth login` 以从本机下载私有 GitHub Actions 构建产物（含 IPSW/KDK/prelinked kernel/userdata），随后安全使用未用/副槽方案（保留 `slot A` 原厂可回退）写入并启动 macOS 27.3。

---

## 2. 已确认的技术调研结论（请勿重复踩坑）

### 为什么一加平板 2 Pro 不能直接照搬
- `yzddmr6/onepluspad-2pro-macos` 针对的是 **Snapdragon 8 Elite（SM8750 / Adreno 830）**，芯片与外设完全不同。
- 其“极致流畅”源于**裸机运行 patched XNU 内核 + GPU 硬件加速 + 120Hz 高刷**，而非虚拟机。

### Y700 8 Gen 3 的真正对口参考组合
1. **`limingerf/UniXNU-tb710fu`**（**最核心软件参考**）
   - 同为**联想 + 骁龙 8 Gen 3（SM8650 / Adreno 750）**平板（小新 Pad Pro GT），已跑通 macOS 27.3 `arm64e`、zero-copy DPU、Adreno 750 NativeMetal（`AGXMetalA750.bundle`）、USB 3.0 OTG、Wi-Fi 7/BT、AudioReach 与 GitHub Actions (`macos-26`) 编译流。
   - 主要差异点：小新 GT 屏幕为 144Hz 面板 + Novatek NT36532 触控 + STK6B9X 光感；Y700 8 Gen 3 的屏幕（混用 BOE / CSOT 165Hz 面板）、双 Type-C 口、触控 IC、马达（`AW86937`）、音频路由均不同，**严禁混刷**。
2. **`GUF296/tb321fu-linux` & `enij90/armada-tb321fu`**（**最核心 Y700 硬件参数来源**）
   - 已存在 Y700 Gen 3（`TB321FU`）的 Linux 主线/近主线 bring-up、BOE/CSOT 面板初始化、传感器、震动与音频路由信息，可直接用于对照改写 UEFI 屏参、DTS 与 `board.toml`。
3. **`yzddmr6/onepluspad-2pro-macos`**（**构建/安装体验参考**）
   - 参考其 `tools/build`、`tools/install` 多系统引导菜单（Android / Linux / macOS）与用户交互流程。

---

## 3. 新会话接手后的精确执行清单（按顺序做）

### Step 1：真机连接与只读硬件摸底
1. 提示用户确认平板已插到**主板后置 USB 3.x 口**、开启开发者模式及 USB 调试，并点击屏幕“始终允许”。
2. 运行 `./scripts/probe_device.sh`（注意：若当前工具运行在网络/WSL interop 沙箱内，调 `adb.exe` / `fastboot.exe` 需在允许 WSL interop 的环境下执行）。
3. 从输出中提取并记录到本文件第 4 节：
   - 精确型号（`ro.product.model` / `ro.product.device` / `ro.boot.hardware`）
   - ZUI / Android 版本与内核版本（`uname -a`）
   - Bootloader 解锁状态（`ro.boot.flash.locked` / `ro.boot.verifiedbootstate`）与是否已 Root
   - 当前活动槽位（`ro.boot.slot_suffix`）
   - RAM / UFS 容量、屏幕面板型号（BOE / CSOT，可通过 `dmesg` 或 `/sys/class/drm` / `getprop` 尝试只读读取）

### Step 2：拉取上游源码 & 建立差异分析
1. 运行 `./scripts/fetch_upstreams.sh` 将 `UniXNU-tb710fu`、`tb321fu-linux`、`onepluspad-2pro-macos`（及 `UniXNU/UniXNU`、`armada-tb321fu`）克隆到 `upstream/`。
2. 在 `port/` 中建立 `TB321FU` 与 `TB710FU` 的硬件对照清单（UEFI 内存映射、Panel 初始化序列、触控/USB/AudioReach/传感器/电源管理）。

### Step 3：先备齐救砖底座与本机备份（红线！不可跳过）
1. 确认用户是否需要协助**解锁 Bootloader**（Y700 Gen 3 国行 ZUI 解锁通常涉及官方或社区 `sn.img` 流程；解锁会清空全部数据，须由用户在平板端确认）。
   - **无人值守防失联原则**：在未备好 `sn.img`、官方线刷包、TWRP 镜像并确认 Windows Fastboot 驱动可识别之前，**禁止在用户不在场时执行 `adb reboot bootloader` 或 `fastboot oem unlock-go`**（解锁会触发恢复出厂并关闭 ADB 调试，需人工点过开机向导或人工按键/进 TWRP 才能重新接管）。
2. 在 `backups/` 下落盘并记录校验值（详见 [docs/RECOVERY.md](file:///home/k/01-code/y700-macos/docs/RECOVERY.md)）：
   - 对应当前固件版本的**官方完整救砖包 / 线刷包**来源与路径
   - 解锁并进入 TWRP / Root ADB 后，直接运行 `./scripts/dump_backup_twrp.sh` 自动将关键分区（`boot_a/b`、`init_boot_a/b`、`vendor_boot_a/b`、`dtbo_a/b`、`vbmeta*_a/b`、`abl_a/b`、`xbl*_a/b`、`uefi_a/b`、`persist`、`modemst1/2`、`fsg`、`devinfo` 等）、GPT 分区表、`hw_info` 与 `live-fdt.dtb` 只读备份至 `backups/` 并生成 `SHA256SUMS.txt`。

### Step 4：确认构建环境并进入工程移植
1. 向用户确认构建方案：**GitHub Actions（fork 仓库使用 `macos-26` runner）** 还是 **本地 Mac**，以及是否有可用的 Apple Developer 账号（免费账号即可用于拉取 IPSW/KDK 基础文件）。
2. 第一里程碑只以 **UEFI 亮屏 + 内存临时引导（`fastboot.exe boot`）** 为目标，不覆盖原厂系统槽位；验证稳定后再推进 XNU 内核、`Adreno 750 NativeMetal` 与双系统安装。

---

## 4. 真机硬件实测基线（2026-12-20 初探已填入）

| 项 | 实测值 | 备注 |
| --- | --- | --- |
| 产品型号 (`ro.product.model`) | `TB321FU` | `ro.product.name = TB321FU_PRC`（国行版），`pcbaidinfo = Prc_Kirby` (`PVT2`) |
| 设备代号 (`ro.product.device`) | `TB321FU` | `ro.board.platform = pineapple` (SM8650)，`dtb_idx=6 / dtbo_idx=36` |
| 系统版本 (`ro.build.display.id`) | `TB321FU_CN_OPEN_USER_Q00002.0_W_ZUXOS_1.5.10.184_ST_260208` | Android 16 (SDK 36) / ZUXOS 1.5.10.184 |
| 内核版本 (`uname -r`) | `6.1.124-android14-11-gd53339245194-ab13005711` | `nproc --all = 8`（8 核完整版：`0xd80`×2 + `0xd81`×5 + `0xd82`×1） |
| Bootloader 状态 (`flash.locked`) | `0`（**已解锁**：`unlocked: yes`） | 2026-12-20 通过 ZUI `sn.img` 解锁；`oem device-info` 确认 `Device unlocked: true` |
| Root 状态 | 未 Root (`uid=2000(shell)`) | `no su in PATH` |
| 当前槽位 (`slot_suffix`) | `_a` | `/dev/block/by-name/` 确认完整 A/B 分区布局 |
| RAM / UFS 容量 | **12 GiB RAM / 256 GiB UFS** | `ro.boot.ddrsize = 12GB`，`hwboardid = SM8650P_12+256_01`，`MemTotal = 11543640 kB` |
| 屏幕面板（BOE / CSOT） | `1600×2560` **CSOT (`dsi_kirby_nt36523_csot_dsc_vid`)** | `last_kmsg` 实测确认本机屏幕为 **CSOT（华星光电）`NT36523`** 面板，背光芯片为 `ktz8866-0`/`ktz8866-1` + `et5907` |
| 触控 IC | `NVTCapacitiveTouchScreen` + `NVTCapacitivePen` | `last_kmsg` 实测确认 `[Vendor]:HUAXING, [TP-IC]:NT36523N`（SPI4） |
| 传感器（实测） | `lsm6dso` + `mmc56x3x` + `stk_stk3a5x` | `dumpsys sensorservice` 实测：STMicro IMU、Memsic 磁力计、Sensortek 光感 |

---

## 5. 本机环境备忘（避坑）

- Windows ADB：`/mnt/g/dev-tools/platform-tools/adb.exe`
- Windows Fastboot：`/mnt/g/dev-tools/platform-tools/fastboot.exe`
- WSL2 Linux ADB：`/home/k/01-code/platform-tools/adb`（仅作用于已启动的 Windows ADB Server `127.0.0.1:5037`）
- **Fastboot 禁止在 WSL2 里用 Linux `fastboot`**，必须调用 `/mnt/g/dev-tools/platform-tools/fastboot.exe ... < /dev/null`。
