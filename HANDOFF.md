# 交接文档（HANDOFF）

**交接时间**：2026-12-22 00:45（阶段 1 全部完成；阶段 2 工具链已完成；用户已授权“下载并 SHA-256 校验通过后，按保守 GOP 变体 `stage1-gop-safe` 直接首次刷写”。根镜像正在后台下载，日志回收方案已改为 C1 USB CDC 实时抓包 + 备槽 recovery_b TWRP 离线拉取，严禁 `erase userdata` 捞日志。当前尚未触碰闪存）  
> **当前事实提醒**：截至本文件更新，**尚未证明已进入 XNU 早期**；完整实机证据链、CDC 身份校正与零刷写下一步测试/日志捕获方案见 [docs/XNU_EARLY_TEST_PLAN.md](file:///home/k/01-code/y700-macos/docs/XNU_EARLY_TEST_PLAN.md)。  
**目标设备**：联想拯救者 Y700 8 Gen 3（实机已验证：`TB321FU` / `TB321FU_PRC` / `Prc_Kirby PVT2` / Snapdragon 8 Gen 3 SM8650 / 12 GiB RAM + 256 GiB UFS / `CSOT` `NT36523N` 面板）  
**整体计划**：完整四阶段路线与验收门槛见 [docs/ROADMAP.md](file:///home/k/01-code/y700-macos/docs/ROADMAP.md)  
**用户诉求与约束**：  
1. 平板内**无需要保留的个人数据**，可清空用于调试。
2. **唯一硬性要求**：操作前必须先备份，并保留可靠的**回退与救砖方案**，不能搞成无法恢复的砖。
3. **阶段 1 保持零分区写入**：不要刷 `recovery_b` 或切 `slot_b`；仅当调试版 `--lzma` UEFI 实测确认读不到非零 live `/memory/reg` 时，才暂停讨论是否退回 TWRP 方案。
4. **流量控制（200 GB 限额）**：阶段 1 与早期内核 / USB CDC / GOP 亮屏 Demo 验证期间**严禁拉取 14.13 GB 的 `userdata-root.img` 全包**；仅拉取小体积 UEFI（~3 MB）与内核 prelink（~30-50 MB），全部前置验证通过后、进入阶段 2 正式落盘前再一次性下载全包。
5. 目标是尽量复刻类似 `yzddmr6/onepluspad-2pro-macos` 的原生流畅 macOS 体验。

---

## 1. 当前项目状态（阶段 1 已完成，阶段 2 门禁待确认；全程零分区写入）

### 阶段 0（已完成 ✅）
- [x] 已在 `/home/k/01-code/y700-macos` 建立独立工作区、文档与自动化脚本，远程仓库指向 `git@github.com:ainexur68/y700-macos.git`。
- [x] 已完成宿主机联调通路核实与真机首次只读体检（日志 `logs/probe-20261220-132636.txt`）：
  - 确认为 **Lenovo `TB321FU`（`TB321FU_PRC` 国行版，SM8650 8 核，12 GiB RAM + 256 GiB UFS）**，运行 **ZUXOS 1.5.10.184（Android 16 / SDK 36，Linux 6.1.124）**，CSOT `NT36523N` 面板。
- [x] 已克隆上游参考仓库到 `upstream/`（`UniXNU`、`UniXNU-tb710fu`、`armada-tb321fu`、`onepluspad-2pro-macos`、`tb321fu-linux`），并建立 [port/TB321FU_vs_TB710FU.md](file:///home/k/01-code/y700-macos/port/TB321FU_vs_TB710FU.md)。
- [x] 已准备并校验 9008 救砖底座（`backups/tb321fu-9008-base/`，`ZUI 17.0.12` 底层固件 + `xbl_s_devprg_ns.melf` + `QSaharaServer.exe` / `fh_loader.exe`）与 TWRP（`inputs/twrp-3.7.1_12-TB321FU-b0006-landscape.img`）。
- [x] 已完成 Windows Fastboot/9008 驱动安装与 Bootloader 解锁（[gen_lenovo_unlock_img.py](file:///home/k/01-code/y700-macos/scripts/gen_lenovo_unlock_img.py) `--mode zui`，实测 `unlocked: yes`，`current-slot: a`）。
- [x] 已完成无损 9008 EDL 全量原厂关键分区备份与片上硬件 SHA-256 校验（`backups/TB321FU-ZUXOS-1.5.10.184/`）：
  - **96 个原厂关键分区 + 12 份实时 GPT 主备表（`gpt_main/backup 0..5`）**，共 110 个文件全部通过 `sha256sum -c SHA256SUMS.txt` 校验（注：`modem_b` 因 15s 串口超时未完整导出已剔除，`modem_a` 及所有核心分区均完整）。
- [x] 已打通 UEFI 内存热启（`fastboot boot`）、实机点亮与全自动免 Root 日志回收闭环（commit `cb7495e` / Run 9）：
  - 解决 Y700 ABL 容器要求：未压缩 `BootShim + FD`、`header_version = 4`、`signature_size = 0`、无尾部 DTB、`text_offset = 0x0, flags = 0xa`（[ci_firmware.py](file:///home/k/01-code/y700-macos/port/tb321fu/tools/ci_firmware.py)）。
  - 在 [MemoryMapLib.c](file:///home/k/01-code/y700-macos/port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c) 将 `MPSS_Reserved`（`0x86B00000..0x9B000000`）标为 `HobOnlyNoCacheSetting`，并将 Linux `ramoops@0xA2000000`（`4 MiB`）映射为 `UNCACHED_UNBUFFERED_XN`。
  - 通过 [0002-simplefb-tb321fu-diag.patch](file:///home/k/01-code/y700-macos/port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch) 实时镜像日志至 `0xA2000000` 并热重启回 Android，PC 侧 0.2s 免 Root 读取 `adb shell dumpsys dropbox SYSTEM_LAST_KMSG --print`。
- [x] 已完成 macOS 27.3 (`26C5035r`) 核心移植代码与云端流水线部署（commits `cb9a5e8` ~ `9be5c97`），读出实机芯片序列号 `2824938239`（`0xa85f1ebf`），`/home/k/.local/bin/gh` 已完成 `ainexur68` 登录授权。

### 阶段 1 本轮已完成项 ✅
- [x] **平板 USB 连通性恢复与核实**：长边口（C1）→ 主板后置 USB 3.x 口工作正常，`fastboot.exe`（`unlocked: yes`, `current-slot: a`）与 Android ADB（当前在线：`HA25G8YB device`）均稳定枚举。
- [x] **阶段 1.2 `--lzma` UEFI 实机热启验证通过**：
  - 执行 `fastboot.exe boot inputs/uefi-ci/tb321fu-uefi-lzma-boot.img` 成功启动并自动重启回 Android，回收日志保存至 [uefi-lzma-last-kmsg-20261221.clean.txt](file:///home/k/01-code/y700-macos/logs/uefi-lzma-last-kmsg-20261221.clean.txt#L3252-L3700)。
  - 实测确认：`SEC: FV decompressed (Success)`、`SimpleFbDxe`（4 B/px BGRA，配置 `1600×2560`）、`Tb321fuKeyInput`、`Tb321fuRamoopsDxe (ECC 4/4)`、`UniXNURamDiskDxe`（`device tree at 0xB33BF000`）与 `DarwinBoot.efi` 加载至 `UniXNU.efi`。
- [x] **阶段 1.3 原厂固件离线提取全部完成（零刷机）**：
  - 从 `backups/TB321FU-ZUXOS-1.5.10.184/partitions/modem_a.img` 与 `bluetooth_a.img` 提取 365 个 `/vendor/firmware_mnt` 文件（`adsp.*`、`adsp_dtb.*`、`cdsp.*`、`cdsp_dtb.*`、`battmgr.jsn`、`kiwi/bdwlan_prc_kirby.elf` 等）和 66 个蓝牙固件到 `backups/TB321FU-ZUXOS-1.5.10.184/firmware_mnt/` 与 `bluetooth_fw/`。
  - 从本地 9008 救砖包 `backups/tb321fu-9008-base/.../image/super_7.img`（经 LP 元数据确认即完整 `vendor_a` EROFS 分区）离线提取 **233 个** `/vendor/firmware` 文件到 `backups/TB321FU-ZUXOS-1.5.10.184/vendor_firmware/`（含 `gen70900_zap.mbn` 12 KB、`gen70900_aqe.fw`、`gen70900_sqe.fw`、`gmu_gen70900.bin`、`vpu33_4v.mbn` 2.3 MB、`aw882xx_acf.bin`、`novatek_ts_csot_fw.bin` / `mp.bin` 等），同时提取 `vendor_etc/acdbdata`（75 文件）与 `vendor_etc/sensors`（109 文件）。
- [x] **TWRP 热启验证与方案 B（UEFI 读取 live FDT）确定**：
  - 实测直接 `fastboot boot inputs/twrp-3.7.1_12-TB321FU-b0006-landscape.img`（100 MiB `recovery` 镜像）因超过 ABL 96 MiB 缓冲报 `Bad Buffer Size`；用 `boot_a` 内核 + TWRP ramdisk 拼装 `v4`/`v2`（~69 MiB）可 `Booting OKAY`，但 ABL 会叠加 `init_boot_a` 直接引导至未 Root Android（SELinux 拒绝读取 `/sys/firmware/devicetree/base/memory/reg`）。
  - 按方案 B，已在 [Tb321fuRamoopsDxe.c](file:///home/k/01-code/y700-macos/port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Drivers/Tb321fuRamoopsDxe/Tb321fuRamoopsDxe.c) 与 [Tb321fuRamoopsDxe.inf](file:///home/k/01-code/y700-macos/port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Drivers/Tb321fuRamoopsDxe/Tb321fuRamoopsDxe.inf)（commit `66a65cd`）加入 `DumpLiveFdtMemorySummary()`：严格从 SEC `mEntryArgHobGuid`（ABL 运行时 `x0` 传入的 FDT）打印地址/`totalsize`、`/memory*` 64-bit `reg` 及 `/reserved-memory` 子节点区间至 `ramoops@0xA2000000`。
- [x] **Data Seed（`data.dbr`）构建绿灯并拉取到位**：
  - 修复 [.github/workflows/macos-userdata.yml](file:///home/k/01-code/y700-macos/.github/workflows/macos-userdata.yml) 空数组 `EXTRA_ARGS[@]` unbound variable 报错（commit `d5b736e`）。
  - `macos-userdata.yml` run **`50807925456`** 全绿，已拉取至 `inputs/ci/seed-50807925456/data.dbr`（`21,635,232` 字节，SHA-256 `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467`）。
- [x] **`userdata-root.img` 已在云端产出（按流量约束暂存云端，不提前下载）**：
  - run **`50805173259`** 的 `userdata` 任务（`156788983826`）已成功生成并上传 artifact `tb321fu-macos-userdata-50805173259`（约 14.13 GB，`retention-days: 7`）；已中止之前的下载并清理 `/tmp` 缓存以保护 200 GB 流量配额。
- [x] **调试版 live FDT `--lzma` UEFI 已构建绿灯并完成实机验证**：
  - `uefi.yml` run **`50811208800`**（commit `66a65cd`）已完成并成功，产物 `tb321fu-uefi-50811208800`（约 2.7 MB）及 `uefi-ci-latest` release 已更新就绪。
- [x] **调试版 UEFI 已实机无损热启并读到非零 live FDT（2026-12-21 22:00）**：
  - 因本会话 WSL 直连被安全策略拦截，改从公开 release 下载与 run `50811208800` 同源的 `tb321fu-uefi-lzma-boot.img` 到 `inputs/ci/uefi-50811208800/`（3,153,920 B，SHA-256 `27b3fef8e77e030b986053c5e47810aedb86dbbbcc4e823c2c20f61e96ee6a12`，与 release 元数据一致；`firmware-result.json` 确认包含 `Tb321fuRamoopsDxe`）。
  - `fastboot.exe boot` 内存热启成功（未刷写任何分区），平板自动重启回 Android；`adb devices` 确认 `HA25G8YB` 在线。
  - **`SYSTEM_LAST_KMSG` dropbox 未包含 `LIVEFDT` 行**；改从 `/sys/fs/pstore/console-ramoops-0` 原始缓冲成功读出，已保存 `logs/livefdt-pstore-20261221.txt`（83,194 B）与 `logs/uefi-livefdt-last-kmsg-20261221.txt` / `.clean.txt`。
  - 实测关键行：`LIVEFDT: x0=0x00000000B73BF000 totalsize=102369`、`LIVEFDT mem ac=2 sc=2 len=240`；可见非零 `/memory` reg（如 `0x80000000 + 0xC0000000`、`0x84A00000 + 0x210000`、`0xE1BB0000 + 0x1D50000` 等）与 `/reserved-memory`（`mpss_dsm_region@86b00000`、`ramoops@0xa2000000 + 0x400000`、`qseeecom`、`cdsp` 等）。
  - **结论**：满足“读到非零 live `/memory/reg`”的继续条件，无需退回 TWRP 方案；串口 ramoops 存在少量比特误码，精确窗口边界仍建议在首次冷启前用干净 FDT 再校对一次。
- [x] **重触发并收口 `macos-kernel.yml`（`stage=prelink`）**：
  - 通过 GitHub API 以 `main` / `127701f` 触发，run **`50815881824`**。注意：`WebFetch` 曾返回 `queued` 的**陈旧缓存快照**；子代理用禁缓存直连 API 复核，实际为 `completed/success`（`created=13:54:26Z → updated=14:07:02Z`，job `156825639419` 于 `13:59:31Z` 在 `runner_id=1000000508` 启动，33 步全绿），真实排队约 5 分钟、运行约 7.5 分钟。
  - 产物 `tb321fu-prelink-50815881824`（39,095,892 B）已拉取解压至 `inputs/ci/prelink-50815881824/`：`kernel/kernel.macho`（143,278,080 B，SHA-256 `6f9a3a85775e5f6e93321ac1696414154cbd0eac00b223f9b9b79973ee6b3a27`，与 `build-result.json` **一致**）、`kernel/kernel.json`、`l2-gpu-verify.json`（`status=PASS`）。
  - `logs/prelink.log`：`unresolved closure references: 0; stubbed functions: 0`；`build-result.json`：`prelink_skipped=false`、`usb_cdc_transport_linked=true`、`source_storage_linked=true`。至此 `kernel.macho` + `data.dbr` + `--lzma` UEFI 三项轻量产物全部本地齐备。

### 阶段 2 写入前工具链（本轮已完成 ✅）
- [x] **`tb710fu-root-partition=userdata` 已落库并重编 UEFI**：commit `bf2e2ea`（仅改 `port/tb321fu/board.toml`），HTTPS 令牌推送成功；push 自动触发 `uefi.yml` run **`50825918802`** 与 preflight run `50825918708`，均 `completed/success`。新 LZMA 镜像已拉回 `inputs/ci/uefi-50825918802/tb321fu-uefi-lzma-boot.img`（3,153,920 B，SHA-256 `87c803655265f70a107ce002279521387374b5c1ac4b687f1b9e64d6d00f8a81`），`firmware-result.json` 确认 11 个必需模块齐全。
  - **重要更正**：重编 UEFI **不会**把 boot-arg 烧进固件二进制（实测新旧镜像均无 `tb710fu-root-partition` 字符串）。该参数实际由 `unixnu.toml` 写入 payload FAT，即 `vendor_boot_b` 的 ramdisk；已在产物中逐字节核验为 `tb710fu-root-partition=userdata`。
- [x] **`vendor_boot_b` 打包脚本与两个变体已完成**：新增 [scripts/build_vendor_boot_b.py](file:///home/k/01-code/y700-macos/scripts/build_vendor_boot_b.py)，离线复用本机 `vendor_boot_b.img` 备份的 v4 容器头/DTB/table/bootconfig/vbmeta/AVB footer，仅替换 vendor ramdisk；payload FAT 含 `unixnu.toml`、LZMA `kernel.macho`（24,329,692 B）、`kernel.macho.adt` 与 `data.dbr`，并完成 FAT 回读、容器回读、ADT 身份（Mac17,11 / K114cAP / 35 `/product` 属性 / `root-matching`）全项 PASS。脚本拒绝任何设备操作。
  - `inputs/vendor_boot_b/stage1/vendor_boot_b.img`：100,663,296 B，SHA-256 `75fb2a10204a692821c2c327ff46c2b76c67b7fbd026c2405434815ac63b82ad`；默认参数（`gpu-metal=1`, `dpu-scanout=2`）。
  - `inputs/vendor_boot_b/stage1-gop-safe/vendor_boot_b.img`：100,663,296 B，SHA-256 `6de513ca48e7f8289ad7be0c7de4db671dfdc8f808f6d7a8720b20fd1c7d36c9`；首启保守参数（`gpu-metal=0`, `dpu-scanout=0`, `wifi=0`, `bt=0`），**建议首启使用此变体**。
  - 两者 payload 均为 90,177,536 B（86 MiB FAT），ADT 17,308 B；精确哈希见各自 `vendor_boot_b.json`。
  - 工具链依赖：WSL Python 3.12 + mtools（本次从 `apt-get download mtools` 解包到 `/tmp/mtools-root`，未改系统包）；脚本支持 `--mtools-bin` 指定目录。

### 当前待完成（阶段 2 门禁）
- [x] **阶段 1 全部收口**：调试版 live FDT UEFI 实机验证 + `macos-kernel` prelink 产物 + `data.dbr` 均已就绪；`userdata-root.img` 按流量约束暂留云端。
- [x] **阶段 2 写入前工具链全部补齐**：root-partition 重编 + `vendor_boot_b` 打包脚本与两个已校验变体。
- [x] **阶段 2 授权已取得**：用户 2026-12-22 确认根镜像 SHA-256 通过后按 `stage1-gop-safe` 首次刷写；当前正在下载 artifact `17441971139`（zip 14,135,017,540 B；解压后 `userdata-root.img` 17,466,130,432 B，期望 SHA-256 `221d18c76ccd6bcc0ec9141508ef109a254783d029b04e3401993450440ccc7a`）。
- [x] **首启日志脚本就绪（设备身份与驱动绑定仍属待确认事实）**：C1 USB CDC 抓包脚本 `scripts/capture_cdc.ps1` + 按 `1209:0001` 编写的绑定 INF 已落盘，但 **TB321FU 实机 VID/PID、接口类/端点、序列号均未实测**；该 VID/PID 与 `TB710FUCDC001` 是从 TB710FU 参考包原样拷贝的常量，不能视为 TB321FU 已知事实。Windows 当前仅枚举到 `QDLoader 9008 COM10` 与蓝牙 `COM3/4`，未观察到 USB Serial 绑定。备槽 `recovery_b` TWRP 离线回收脚本 `scripts/capture_ramoops_recovery_b.sh` 仅完成干跑前置检查，尚未实机执行。
- [ ] **执行阶段 2 首刷**：校验通过后按第 6 节顺序写入 `userdata` / `boot_b` / `vendor_boot_b` / `vbmeta_b` 并 `--set-active=b`；此前保持零写入。

### 证据边界（2026-12-22 核对，防止把推断当事实）
- **尚未证明已进入 XNU 早期（当前事实）**：现有 TB321FU 实机日志（`logs/uefi-livefdt-last-kmsg-20261221.clean.txt`、`logs/livefdt-pstore-20261221.txt`）只到 UEFI/`UniXNU` 内置菜单并选择 `exit`（`UNIXNU: config: no boot entry found` → `menu: shown 4 entries, default 0 (exit)` → `boot: entry 'exit'` → `[Bds] Unable to boot!` → `TB321FU: PlatformBootManagerUnableToBoot -> EfiResetCold` 回到 Android）；检索 `kernel.macho`、`boot_args`、`mach_kernel`、`UNXNFAT1`、`kprintf`、`panic` 均 0 命中，`DarwinBoot.efi` 仅见驱动加载记录，未见其执行、内核装载或 XNU 早期初始化输出。当前已实测的失败回收路径仅到 UEFI 冷复位，不含 XNU panic 回收。完整证据链与零刷写下一步方案见 [docs/XNU_EARLY_TEST_PLAN.md](file:///home/k/01-code/y700-macos/docs/XNU_EARLY_TEST_PLAN.md)。
- **当前临时启动镜像不含内核载荷**：`inputs/ci/uefi-50825918802/tb321fu-uefi-lzma-boot.img` 与 `uefi-50811208800` 均为 `ramdisk_size = 0`、无 `UNXNFAT1`；且临时启动只用过 UEFI-only 镜像，尚未验证从 `fastboot boot` 进入 DarwinBoot/XNU 的无损路径。
- **DarwinBoot 能力目前只有源码/主机测试级证据**：`port/tb321fu/firmware/patches/0002-darwinboot-lzma-kernel.patch` 明确注明 “host-reviewed source only. No device has booted this path”；`upstream/UniXNU/scripts/test-darwinboot.py` 与 `probe-darwinboot-xnu.py` 属主机侧测试/探针，不能替代 TB321FU 实机启动证据。
- **日志链路覆盖**：UEFI 关键阶段已可由 `Tb321fuRamoopsDxe` 写入 `console-ramoops-0` 并在 Android 侧经 ADB 读出（存在比特误码）；XNU 早期、DarwinBoot 交接、kernel.macho/ADT 装载、C1 USB CDC 实时串口与备槽 TWRP 回收均尚无实机成功证据。

---

## 2. 已确定的整体策略与风险护栏（详见 [docs/ROADMAP.md](file:///home/k/01-code/y700-macos/docs/ROADMAP.md)）

**主攻策略**：先以“**零动 `slot_a` 引导分区 + 保守启动参数**”在 `slot_b` 跑通首次点亮 macOS 桌面，再按收益从高到低逐项拉满外设体验。阶段 1 已用轻量产物（3 MB 调试 UEFI + 143 MB prelink `kernel.macho` + 21 MB `data.dbr`）充分验证；**阶段 2 采用“不改 GPT”方案**：把启动参数 `tb710fu-root-partition` 改为 `userdata`，将镜像直接刷入现有整段 `userdata` 分区，避免拆 `unixnu` 所需的 GPT 改写风险。14.13 GB `userdata-root.img` 仍在云端，进入正式落盘前再一次性下载。

| 阶段 | 核心目标 | 关键约束 / 风险点 |
| --- | --- | --- |
| **阶段 1（已完成 ✅）** | 调试 UEFI 实采 live FDT + 收口绿色 `macos-kernel` prelink 产物 | 已全程零分区写入；`userdata-root.img` 未下载；实测读到非零 live `/memory/reg`，无需退回 TWRP |
| **阶段 2（核心，已授权待执行）** | 根镜像下载并校验通过后，刷 `userdata` + `slot_b` 三件套，用 `stage1-gop-safe` 首次点亮桌面 | 不改 GPT；`slot_a` 引导分区不动；首启用 `gpu-metal=0` / `dpu-scanout=0` 纯 GOP；日志走 C1 CDC 实时抓包，失败时备槽 TWRP 回收 ramoops；首启暂保留 5 GiB 保守内存窗口 |
| **阶段 3（体验）** | Adreno 750 NativeMetal + DPU 直出 & 横屏/120-165 Hz → 释放 12 GiB 内存 → `WCN7850` Wi-Fi/BT → 电池与 `platform-sleep` 唤醒 | 已提取本机 `gen70900_zap.mbn` 等签名固件至 `backups/.../vendor_firmware/`；逐项打开、每项可通过 boot-arg 回退 |
| **阶段 4（完善）** | 2×`AW882xx` 音频 + `WCD9395` → 双 Type-C OTG（`tlmm 58`/`29`）→ 传感器（`lsm6dso`/`stk_stk3a5x`）→ Iris33 硬解 & 双系统切换工具 | 已提取 `aw882xx_acf.bin`、`vpu33_4v.mbn`、`acdbdata`、`sensors`；参考 `onepluspad-2pro-macos` 沉淀可复现一键打包与切换脚本 |

---

## 3. 新会话接手后的精确执行清单（按顺序执行）

> **注意流量与零写入约束**：禁止在未完成前序验证前下载 `tb321fu-macos-userdata-50805173259`（14.13 GB）；禁止在未获用户明确确认前执行任何 `fastboot flash` / `--set-active` / 分区修改操作。
>
> **2026-12-22 00:45 更新**：原第 1–3 步与两项工具链均已完成，用户已授权按 `stage1-gop-safe` 首刷。**当前唯一待办是第 4 步**：等根镜像下载 + SHA-256 校验通过后执行首刷；日志方案见第 6 节。

1. ✅ **拉取调试 UEFI 并重触发 `macos-kernel.yml`**（已完成）：UEFI 来自 `uefi-ci-latest` release 中与 run `50811208800` 同源的 `tb321fu-uefi-lzma-boot.img`（SHA-256 `27b3fef8…6a12`）；内核 CI run `50815881824` 已 `completed/success`。
2. ✅ **热启调试版 `--lzma` UEFI 读取 live FDT**（已完成）：`fastboot.exe boot` 无损热启，从 `/sys/fs/pstore/console-ramoops-0`（非 dropbox）读到 `LIVEFDT: x0=0xB73BF000 totalsize=102369` 及非零 `/memory/reg`，无需退回 TWRP；原始日志见 `logs/livefdt-pstore-20261221.txt`。
3. ✅ **收口 prelink 产物**（已完成）：`inputs/ci/prelink-50815881824/kernel/kernel.macho`（143,278,080 B，SHA-256 `6f9a3a85…b3a27`，与 `build-result.json` 一致），`l2-gpu-verify.json=PASS`，`prelink.log` 显示 0 unresolved / 0 stubbed。
4. **阶段 2 首刷（工具链与授权均已完成）**：
   - [x] 将 `port/tb321fu/board.toml` 的 `tb710fu-root-partition=unixnu` 改为 `userdata`（commit `bf2e2ea`），push 触发 UEFI run `50825918802` 成功；已确认 boot-arg 实际落在 payload FAT 而非 UEFI 二进制，并在 `vendor_boot_b` 产物中逐字节核验。
   - [x] 编写 `scripts/build_vendor_boot_b.py` 并本地产出/验证两个 96 MiB `vendor_boot_b.img`（默认与首启保守 GOP 变体）。
   - [x] 用户已授权：根镜像下载并 SHA-256 校验通过后，按 `stage1-gop-safe` 直接执行 `fastboot flash userdata` / `boot_b` / `vendor_boot_b` / `vbmeta_b` 与 `--set-active=b`。
   - [ ] 根镜像下载中（后台断点续传）；通过后核对 17,466,130,432 B 与 SHA-256 `221d18c7…ccc7a`，再按第 6 节执行。**校验通过前禁止任何写入**。

---

## 4. 真机硬件与产物实测基线（已验证）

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
| 屏幕面板（BOE / CSOT） | `1600×2560` **CSOT (`dsi_kirby_nt36523_csot_dsc_vid`)** | `last_kmsg` 实测确认本机为 **CSOT（华星光电）`NT36523`** 面板，背光 `ktz8866` + `et5907` |
| 触控 IC | `NVTCapacitiveTouchScreen` + `NVTCapacitivePen` | `last_kmsg` 实测确认 `[Vendor]:HUAXING, [TP-IC]:NT36523N`（SPI4） |
| 传感器（实测） | `lsm6dso` + `mmc56x3x` + `stk_stk3a5x` | STMicro IMU、Memsic 磁力计、Sensortek 光感 |
| SoC 序列号 (`soc0/serial_number`) | `2824938239` (`0xa85f1ebf`) | ADB 实测 `/sys/devices/soc0/serial_number`（已用于 `macos-userdata.yml`） |
| UFS GPT 关键范围 (`LUN0/4`) | `userdata`: `3613096..60884986` (4 KiB) | `boot_b` / `vendor_boot_b` 均为 `100,663,296` 字节（96 MiB） |
| 本地已提取原厂固件 | `backups/TB321FU-ZUXOS-1.5.10.184/{firmware_mnt,bluetooth_fw,vendor_firmware,vendor_etc}` | 分别来自 `modem_a.img`（365）、`bluetooth_a.img`（66）及 `super_7.img` EROFS（233 + 75 + 109） |
| 本地已就绪 CI 产物 | `inputs/ci/prelink-50815881824/kernel/kernel.macho`、`inputs/ci/seed-50807925456/data.dbr`、`inputs/ci/uefi-50811208800/tb321fu-uefi-lzma-boot.img` | `kernel.macho` 143,278,080 B（SHA-256 `6f9a3a85…b3a27`）；`data.dbr` 21,635,232 B；调试 UEFI 3,153,920 B；`userdata-root.img`（`50805173259`，artifact zip 14,135,017,540 B）暂留云端按需拉取 |

---

## 5. 上游参考与本机环境备忘（避坑）

### 上游参考定位（严禁跨机型混刷）
- **`limingerf/UniXNU-tb710fu`**：同芯片同厂商（SM8650 / Adreno 750）核心软件参考；但 6 核、8 GiB、3200×2000 横屏、`SY7758` 背光、4×`AW88461` 与 Y700 不同。
- **`GUF296/tb321fu-linux` & `enij90/armada-tb321fu`**：Y700 Gen 3（`TB321FU`）硬件 DTS、CSOT/BOE 屏参、双 C 口与音频路由权威参考。
- **`yzddmr6/onepluspad-2pro-macos`**：仅作多系统引导菜单与一键安装交互参考（芯片为 SM8750，不可照搬驱动）。

### 本机联调工具路径
- Windows ADB：`/mnt/g/dev-tools/platform-tools/adb.exe`
- Windows Fastboot：`/mnt/g/dev-tools/platform-tools/fastboot.exe`
- WSL2 Linux ADB：`/home/k/01-code/platform-tools/adb`（需 Windows ADB Server 在 `127.0.0.1:5037` 运行）
- **铁律**：Fastboot 在 WSL2 中**必须**调用 Windows 版 `/mnt/g/dev-tools/platform-tools/fastboot.exe ... < /dev/null`，禁用 Linux `fastboot`；USB 物理口固定插**主板后置 USB 3.x + 平板长边口（C1）**。

---

## 6. 阶段 2 方案修正与写入前四项核对（2026-12-22 00:45 更新）

**用户决定**：选择“不改 GPT”方案；阶段 2 先用整段 `userdata` 验证启动，**暂不做 16 GiB 拆分**。2026-12-22 00:39 用户已明确授权：**根镜像 SHA-256 校验通过后，按 `stage1-gop-safe` 直接首次刷写**。同时更正日志回收方案：**严禁 `erase userdata` 捞 ramoops**，改为 C1 USB CDC 实时抓包优先、备槽 recovery_b TWRP 离线拉取兜底。校验通过前不得动闪存。

**执行入口**：`scripts/flash_stage2.sh`。先无参数干跑（校验四件套哈希/大小、备份清单、设备槽位与解锁状态），全部通过后以 `--apply` 执行；脚本固定使用 `stage1-gop-safe` 变体，不会触碰 `slot_a`。

### 修正后的分区/启动参数方案
- 原方案的 16 GiB 尾段拆分与现有镜像不兼容：`ci_userdata.py` / `board.toml [userdata]` 把整段 LBA `3613096..60884986`（218.5 GiB）作为根分区几何，`tb710fu-root-partition=unixnu` 要求 GPT 中存在名为 `unixnu` 的分区；仓库内没有验证过的 GPT 改写工具链。
- 新方案：将 `board.toml` 的 `tb710fu-root-partition=unixnu` 改为 `tb710fu-root-partition=userdata`，经 GitHub API 提交后重编 UEFI/载荷；镜像直接用 `fastboot flash userdata <userdata-root.img>` 写入现有 `userdata` 分区，**不修改 GPT**。
- UFS 适配器已应用 `0014-tb710fu-split-root-data-partition.patch`，支持 `tb710fu-data-partition` 分离根/数据分区；本阶段不启用该参数，保持根与 Data 同分区。

### 核对 1：首启日志回收（用户 2026-12-22 更正，已闭环）
- **禁止 `erase userdata` 捞日志**：清完 `userdata` 后 ADB 默认关闭且无授权，格式化触发的额外重启会覆盖 `console-ramoops-0`，且每次都要重刷 14.13 GB 镜像。该路径已从方案中删除。
- **首选：长边口 C1 USB CDC 实时串口（身份与驱动绑定待确认）**。TB710FU 上游参考实现写死 `VID 1209 / PID 0001`、串口 `TB710FUCDC001`；本仓 `port/tb321fu/package/Tb710fuUsbCdc/CdcXnu.c`（拷贝自 `Tb710fuUsbCdc`，本地未改身份）仍使用相同常量。**这些不是 TB321FU 实机实测值**：TB321FU 实际枚举 VID/PID、接口类/端点、序列号及 Windows 驱动绑定均未验证，当前 Windows 只有 `QDLoader 9008 (COM10)` 与蓝牙 COM3/4，`scripts/capture_cdc.ps1 -ListOnly` 未发现 CDC 端口。Windows 内置 `usbser.inf` 仅说明对标准 CDC-ACM 类可能适用，不等于 TB321FU 已绑定；`scripts/usb_cdc_1209_0001.inf` 仅为候选绑定文件。待 XNU 实际启动 CDC 后以 Windows PnP 与串口实测确认。启动前尝试在 Windows 后台运行：
  ```powershell
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File '\\wsl$\Ubuntu-24.04\home\k\01-code\y700-macos\scripts\capture_cdc.ps1' -Seconds 0 -Echo
  ```
  脚本把原始字节写入 `logs/c1-cdc-<时间戳>.log` 并附 `.meta.json`；DTR 置位、115200 8N1，启动机器前先开抓包以捕获早期日志。
- **离线备选：备槽 recovery_b 刷入已校验 TWRP 拉取 ramoops**。`scripts/capture_ramoops_recovery_b.sh` 已完成：事前核对 TWRP `0d7cf6d0…c3c6` 与原厂 `recovery_b.img` `57da0d3c…14a47`，要求当前槽位为 `b` 且已解锁；`--apply` 后依次 `flash recovery_b <TWRP>` → `reboot recovery` → root ADB 拉取 `console-ramoops-0` 等节点 → 自动恢复原厂 `recovery_b`。**全程不擦 `userdata`、不改槽位、不改 GPT**；首次刷写时 `vbmeta_b` 已 `--disable-verity --disable-verification`，故 recovery 校验不会阻断。干跑已验证前置检查生效（当前设备在 Android，脚本正确报 `no device in fastboot`）。

### 核对 2：镜像空间处理与 data.dbr / PARTLABEL 一致性
- CI run `50805173259` 构建日志实测：`image_bytes = 17,466,130,432`（16.27 GiB），`userdata_bytes = 234,585,665,536`（218.5 GiB），`image_sha256 = 221d18c7...ccc7a`；上游 `docs/concepts/userdata.md` 明确 `flash_command = fastboot flash userdata <image>`。
- 镜像只占分区前部；持久化 Data 存储窗口位于分区尾段，与根镜像和 1 GiB 日志保留区不重叠，符合设计。
- `data.dbr`：`data_gib = 120`，卷 UUID `A7B321F0-8650-4D27-9A01-26C5035F0001` 与 `port/tb321fu/configs/tb321fu_macos_defconfig` 的 `CONFIG_XNU_OWNER_DATA_VOLUME_UUID` **完全一致**；`data.dbr` 按 ROADMAP 计划打包进 `vendor_boot_b`，不由 GPT PARTLABEL 定位，因此与 `board.toml` 的分区名无耦合。
- **已闭环（原未闭环项）**：`scripts/build_vendor_boot_b.py` 已生成并校验两个 96 MiB 镜像；`tb710fu-root-partition=userdata` 已提交、UEFI 已重编、boot-arg 已在 payload FAT 中核验。
- **首启已知限制**：当前 ADT 由最小 bring-up DTB 生成，macOS 身份（Mac17,11 / K114cAP）和 `/chosen` 全部通过校验，但 `/arm-io` 硬件节点为 0（与 TB710FU 早期 bring-up 相同）。阶段 3 需补板级 `unixnu,adt-name` 导出节点才能启用 NativeMetal/Wi-Fi 等硬件驱动；首启建议用 `stage1-gop-safe` 变体。

### 核对 3：GPT 备份与校验
- `backups/TB321FU-ZUXOS-1.5.10.184/hw/` 下 `gpt_main0..5.bin` 与 `gpt_backup0..5.bin` **共 12 份齐全**。
- 已用本地 SHA-256 重新逐文件比对 `SHA256SUMS.txt`：**12/12 全部一致，0 处不匹配**；可随时据此恢复原厂 GPT 与 Android。
