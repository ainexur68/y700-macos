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
- [x] **已验证 UEFI `--lzma`（Run 14 / commit `b691ae4`）并收敛串口调试级别**：
  - 实测确认 Run 13 `--ufs`（`Binaries/giulia`）+ `0x8007EE4F` 会在实机挂死（与 `tb710fu` `FLASH_UFS.md` 记录的 `ClockDxe`/`RpmhDxe` 冲突及全量池/页日志引发软件帧缓冲滚屏洪泛一致）；按 `tb710fu` 实际启动方案切换为 **`--lzma` 源码基线 UEFI + `vendor_boot` 内存盘**。
  - 已在 [tb321fu.dsc](file:///home/k/01-code/y700-macos/port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/tb321fu.dsc) 收敛 `PcdDebugPrintErrorLevel|0x80000043`，并在 [.github/workflows/uefi.yml](file:///home/k/01-code/y700-macos/.github/workflows/uefi.yml) 使用 `git clean -fdxq` 修复 `--lzma` 链接问题；Run 14 已拉取并本地校验通过 `inputs/uefi-ci/tb321fu-uefi-boot.img`（`458e74eb...`）与 `inputs/uefi-ci/tb321fu-uefi-lzma-boot.img`（`24e33c0f...`）。
- [x] **已完成 macOS 27.3 (`26C5035r`) 核心移植工程与云端流水线部署（2026-12-21，commits `cb9a5e8` ~ `9be5c97`）**：
  - 已完成全部核心子系统移植与宿主单测通过：`Tb710fuCpuFreq.cpp`（8 核 `SM8650-AB`）、`Tb710fuInput`（`KTZ8866` `&i2c10` / `0x11`、`NT36523N` SPI4、`1600×2560`、互换音量键，`check-tb710fu-input-host.py` 515 项 PASS）、`GopDisplay`（`CSOT NT36523` `1600×2560` EDID/时序与 `344 DPI`）、`A750`、`Power`、`OTG`、`UsbCdc`、`SourceStorage`（`26C5035r` 策略密钥及清单头）与 `Macos27Services`（非启用 `Iris` 符号 `weak_import` 保护）。
  - 已配置 [tb321fu_macos_defconfig](file:///home/k/01-code/y700-macos/port/tb321fu/configs/tb321fu_macos_defconfig)（4 KiB 页 + `CONFIG_XNU_OWNER_DATA_VOLUME_UUID="A7B321F0-8650-4D27-9A01-26C5035F0001"`）与 [board.toml](file:///home/k/01-code/y700-macos/port/tb321fu/board.toml)（实测 `userdata` LBA `3613096..60884986`），并建立 [.github/workflows/macos-kernel.yml](file:///home/k/01-code/y700-macos/.github/workflows/macos-kernel.yml)、[macos-prelink.yml](file:///home/k/01-code/y700-macos/.github/workflows/macos-prelink.yml) 与 [macos-userdata.yml](file:///home/k/01-code/y700-macos/.github/workflows/macos-userdata.yml)；`Preflight CI`（run `50665386839`）与全套本地单测通过；`/home/k/.local/bin/gh` 已完成 `ainexur68` 登录授权。
  - 已从在线实机读出真实芯片序列号 `/sys/devices/soc0/serial_number = 2824938239`（`0xa85f1ebf`）。
- [ ] **当前运行中与下一步清单**：
  1. **跟进已触发的云端全量构建**：
     - `macos-kernel.yml`（`stage=prelink`）：run **`50805285673`**（上一轮 `50702802034` 已编过前 13 个归档，本次补齐 `scripts/policies/26C5035r/` 后全量重跑）。
     - `macos-userdata.yml`（`unique_chip_id=0xa85f1ebf`、`seed` + `userdata-root`）：run **`50805173259`**。
  2. **恢复真机连接并完成剩余免刷验证**：
     - 本次 `adb reboot bootloader` 后平板暂未在 USB 枚举（需用户确认屏幕/插拔 USB 或手动按「音量减 + 电源键」进 Fastboot / 开机进 Android）。
     - 连通后执行 `fastboot.exe boot inputs/uefi-ci/tb321fu-uefi-lzma-boot.img` 验证 `0x80000043` 自动回传 `SYSTEM_LAST_KMSG` 与 `SimpleFb` GOP 几何；再用 `fastboot.exe boot inputs/twrp-3.7.1_12-TB321FU-b0006-landscape.img` 读取实机 12 GiB `/sys/firmware/devicetree/base/memory` 分段并校准 `MemoryMapLib.c` / `board.toml [payload.adt]`。
  3. **下载产物并审批后双系统落地**：构建完成后使用 `gh run download` 拉取 `prelink`、`data-seed`、`userdata-root` 产物，向用户确认无损拆分 `userdata`（划出 `unixnu` 分区并保留 `slot_a` 原厂 Android）的详细方案后再刷入 `slot_b` 与 `unixnu`。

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

1. **检查云端构建与平板连通性**：
   - 运行 `/home/k/.local/bin/gh run view 50805285673` 与 `50805173259` 检查 `macos-kernel` 与 `macos-userdata` 结果；若失败，下载 artifact 日志定位并修复；若成功，下载 `tb321fu-prelink-*`、`tb321fu-data-seed-*`、`tb321fu-macos-userdata-*`。
   - 检查 `adb.exe devices -l` 与 `fastboot.exe devices`；若未连上，先确认平板是否已进 Fastboot 或 Android。
2. **验证 `--lzma` UEFI + 采集实机 12 GiB 内存分布**：
   - `fastboot.exe boot inputs/uefi-ci/tb321fu-uefi-lzma-boot.img` 自动重启回 Android 后读取 `SYSTEM_LAST_KMSG` 确认 `SimpleFb` GOP 参数与 `DarwinBoot` LZMA 就绪。
   - `fastboot.exe boot inputs/twrp-3.7.1_12-TB321FU-b0006-landscape.img` 读取实时 `/sys/firmware/devicetree/base/memory`，按实机 DDR Bank 更新 [MemoryMapLib.c](file:///home/k/01-code/y700-macos/port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c) 与 [board.toml](file:///home/k/01-code/y700-macos/port/tb321fu/board.toml) `[payload.adt]`。
3. **双系统打包与安全落地（须用户确认分区计划后再写入）**：
   - 保持 `slot_a` 原厂 Android 完全不动；打包带 `kernel.macho`（LZMA）+ `devicetree.img4` + `data.dbr` 的 `vendor_boot_b` / `boot_b` / `vbmeta_b`，并在向用户说明风险与备份状态后拆分 `LUN0 userdata`（LBA `3613096..60884986`）建立 `unixnu` APFS 分区并写入系统镜像。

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
| SoC 序列号 (`soc0/serial_number`) | `2824938239` (`0xa85f1ebf`) | ADB 实测 `/sys/devices/soc0/serial_number`（已用于 `macos-userdata.yml`） |
| UFS GPT 关键范围 (`LUN0/4`) | `userdata`: `3613096..60884986` (4 KiB) | `boot_b` / `vendor_boot_b` 均为 `100,663,296` 字节（96 MiB） |

---

## 5. 本机环境备忘（避坑）

- Windows ADB：`/mnt/g/dev-tools/platform-tools/adb.exe`
- Windows Fastboot：`/mnt/g/dev-tools/platform-tools/fastboot.exe`
- WSL2 Linux ADB：`/home/k/01-code/platform-tools/adb`（仅作用于已启动的 Windows ADB Server `127.0.0.1:5037`）
- **Fastboot 禁止在 WSL2 里用 Linux `fastboot`**，必须调用 `/mnt/g/dev-tools/platform-tools/fastboot.exe ... < /dev/null`。
