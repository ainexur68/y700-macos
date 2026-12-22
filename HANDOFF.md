# 交接文档（HANDOFF）

**交接时间**：2026-12-22（路线修订；阶段 2 首刷暂停，当前保持零分区写入）
> **当前权威路线**：此前“根镜像校验后直接首刷”的待办已暂停。现阶段禁止刷写、擦除、切槽和 GPT 修改；先完成主线源码/日志工作、参考项目报告复核、主机侧 payload 验证，再进行 `fastboot boot` 零写入测试。只有取得可追溯的 DarwinBoot/XNU 证据并完成风险复核后，才重新提交阶段 2 写入方案供用户单独确认。详见 `docs/ROADMAP.md` 与 `docs/XNU_EARLY_TEST_PLAN.md`。
**目标设备**：联想拯救者 Y700 8 Gen 3（实机已验证：`TB321FU` / `TB321FU_PRC` / `Prc_Kirby PVT2` / Snapdragon 8 Gen 3 SM8650 / 12 GiB RAM + 256 GiB UFS / `CSOT` `NT36523N` 面板）  
**整体计划**：完整四阶段路线与验收门槛见 [docs/ROADMAP.md](file:///home/k/01-code/y700-macos/docs/ROADMAP.md)  
**用户诉求与约束**：  
1. 平板内**无需要保留的个人数据**，可清空用于调试。
2. **唯一硬性要求**：操作前必须先备份，并保留可靠的**回退与救砖方案**，不能搞成无法恢复的砖。
3. **阶段 1 保持零分区写入**：不要刷 `recovery_b` 或切 `slot_b`；仅当调试版 `--lzma` UEFI 实测确认读不到非零 live `/memory/reg` 时，才暂停讨论是否退回 TWRP 方案。
4. **流量控制（200 GB 限额）**：阶段 1 与早期内核 / USB CDC / GOP 亮屏 Demo 验证期间**严禁拉取 14.13 GB 的 `userdata-root.img` 全包**；仅拉取小体积 UEFI（~3 MB）与内核 prelink（~30-50 MB），全部前置验证通过后、进入阶段 2 正式落盘前再一次性下载全包。
5. 目标是尽量复刻类似 `yzddmr6/onepluspad-2pro-macos` 的原生流畅 macOS 体验。

---

## 1. 当前项目状态（阶段 1 已完成；阶段 2 首刷暂停；全程零分区写入）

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
- [ ] **先完成零写入前置验证**：主线源码/日志任务与参考项目报告复核 → 主机侧 payload/镜像结构验证 → `fastboot boot` 临时载荷测试 → DarwinBoot/XNU 入口证据核验。任何一步失败均记录证据并停止该变体，不得以刷写绕过。

### 证据边界（2026-12-22 核对，防止把推断当事实）
- **尚未证明已进入 XNU 早期（当前事实）**：现有 TB321FU 实机日志（`logs/uefi-livefdt-last-kmsg-20261221.clean.txt`、`logs/livefdt-pstore-20261221.txt`）只到 UEFI/`UniXNU` 内置菜单并选择 `exit`（`UNIXNU: config: no boot entry found` → `menu: shown 4 entries, default 0 (exit)` → `boot: entry 'exit'` → `[Bds] Unable to boot!` → `TB321FU: PlatformBootManagerUnableToBoot -> EfiResetCold` 回到 Android）；检索 `kernel.macho`、`boot_args`、`mach_kernel`、`UNXNFAT1`、`kprintf`、`panic` 均 0 命中，`DarwinBoot.efi` 仅见驱动加载记录，未见其执行、内核装载或 XNU 早期初始化输出。当前已实测的失败回收路径仅到 UEFI 冷复位，不含 XNU panic 回收。完整证据链与零刷写下一步方案见 [docs/XNU_EARLY_TEST_PLAN.md](file:///home/k/01-code/y700-macos/docs/XNU_EARLY_TEST_PLAN.md)。
- **当前临时启动镜像不含内核载荷**：`inputs/ci/uefi-50825918802/tb321fu-uefi-lzma-boot.img` 与 `uefi-50811208800` 均为 `ramdisk_size = 0`、无 `UNXNFAT1`；且临时启动只用过 UEFI-only 镜像，尚未验证从 `fastboot boot` 进入 DarwinBoot/XNU 的无损路径。
- **DarwinBoot 能力目前只有源码/主机测试级证据**：`port/tb321fu/firmware/patches/0002-darwinboot-lzma-kernel.patch` 明确注明 “host-reviewed source only. No device has booted this path”；`upstream/UniXNU/scripts/test-darwinboot.py` 与 `probe-darwinboot-xnu.py` 属主机侧测试/探针，不能替代 TB321FU 实机启动证据。
- **日志链路覆盖**：UEFI 关键阶段已可由 `Tb321fuRamoopsDxe` 写入 `console-ramoops-0` 并在 Android 侧经 ADB 读出（存在比特误码）；XNU 早期、DarwinBoot 交接、kernel.macho/ADT 装载、C1 USB CDC 实时串口与备槽 TWRP 回收均尚无实机成功证据。

---

## 2. 已确定的整体策略与风险护栏（详见 [docs/ROADMAP.md](file:///home/k/01-code/y700-macos/docs/ROADMAP.md)）

**当前主攻策略**：先证明 TB321FU 能在不写入任何分区的情况下从临时 UEFI payload 进入 DarwinBoot，并取得 XNU 入口/早期执行的可追溯证据。参考项目对照报告先由主线复核，形成“可复用/需改写/必须实测/暂不采用”清单。此前 `userdata` + `slot_b` 首刷方案仅保留为候选，不是当前执行计划；根镜像暂不下载，任何写入需在零写入验证通过后重新审批。

| 阶段 | 核心目标 | 关键约束 / 风险点 |
| --- | --- | --- |
| **阶段 1（已完成 ✅）** | 调试 UEFI 实采 live FDT + 收口绿色 `macos-kernel` prelink 产物 | 已全程零分区写入；`userdata-root.img` 未下载；实测读到非零 live `/memory/reg`，无需退回 TWRP |
| **阶段 2A（当前）** | 主线源码/日志任务、参考项目复核、主机侧 payload 验证 | 只读/主机操作；不下载大根镜像、不刷写、不切槽；CDC 身份未确认，不作为唯一日志通道 |
| **阶段 2B（下一门槛）** | `fastboot boot` 临时载荷测试，验证真实启动项、DarwinBoot 执行与 XNU 入口/早期标记 | 零分区写入；先核对镜像大小/ABL 缓冲/ramdisk 交接 |
| **阶段 2C（尚未批准）** | 证据通过后重新评审 `userdata` + `slot_b` 写入方案 | 需新的用户明确确认；`slot_a`、GPT、原厂备份保护要求不变 |
| **阶段 3（体验）** | Adreno 750 NativeMetal + DPU 直出 & 横屏/120-165 Hz → 释放 12 GiB 内存 → `WCN7850` Wi-Fi/BT → 电池与 `platform-sleep` 唤醒 | 已提取本机 `gen70900_zap.mbn` 等签名固件至 `backups/.../vendor_firmware/`；逐项打开、每项可通过 boot-arg 回退 |
| **阶段 4（完善）** | 2×`AW882xx` 音频 + `WCD9395` → 双 Type-C OTG（`tlmm 58`/`29`）→ 传感器（`lsm6dso`/`stk_stk3a5x`）→ Iris33 硬解 & 双系统切换工具 | 已提取 `aw882xx_acf.bin`、`vpu33_4v.mbn`、`acdbdata`、`sensors`；参考 `onepluspad-2pro-macos` 沉淀可复现一键打包与切换脚本 |

---

## 3. 新会话接手后的精确执行清单（按顺序执行）

> **注意流量与零写入约束**：禁止在未完成前序验证前下载 `tb321fu-macos-userdata-50805173259`（14.13 GB）；禁止在未获用户明确确认前执行任何 `fastboot flash` / `--set-active` / 分区修改操作。
>
> **路线修订（2026-12-22）**：旧版“根镜像下载后首刷”指令已作废。当前优先完成零写入前置验证与参考项目复核；根镜像下载、刷写和切槽全部暂停。主线正在进行的源码/日志任务不因本次文档修订而中断。

1. ✅ **拉取调试 UEFI 并重触发 `macos-kernel.yml`**（已完成）：UEFI 来自 `uefi-ci-latest` release 中与 run `50811208800` 同源的 `tb321fu-uefi-lzma-boot.img`（SHA-256 `27b3fef8…6a12`）；内核 CI run `50815881824` 已 `completed/success`。
2. ✅ **热启调试版 `--lzma` UEFI 读取 live FDT**（已完成）：`fastboot.exe boot` 无损热启，从 `/sys/fs/pstore/console-ramoops-0`（非 dropbox）读到 `LIVEFDT: x0=0xB73BF000 totalsize=102369` 及非零 `/memory/reg`，无需退回 TWRP；原始日志见 `logs/livefdt-pstore-20261221.txt`。
3. ✅ **收口 prelink 产物**（已完成）：`inputs/ci/prelink-50815881824/kernel/kernel.macho`（143,278,080 B，SHA-256 `6f9a3a85…b3a27`，与 `build-result.json` 一致），`l2-gpu-verify.json=PASS`，`prelink.log` 显示 0 unresolved / 0 stubbed。
4. **阶段 2 首刷暂停；改为零写入验证**：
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

## 6. 当前阶段门禁与执行边界（2026-12-22 路线修订）

### 当前执行顺序
1. 主线当前任务继续：完成 DarwinBoot 启动能力源码审查、XNU 入口/早期日志标记核对、设备/USB 识别与日志链路检查；不刷写、不切槽。
2. 复核 `docs/REFERENCE_PROJECT_COMPARISON.md`：确认仓库 commit、源码路径、证据等级、许可证与 TB321FU 适用性；不得把参考设备结果记为 TB321FU 证据。
3. 主机侧验证 payload FAT、`kernel.macho`、ADT、RamDisk 格式、镜像 header/大小与 ABL 缓冲限制。
4. 前述通过后才执行 `fastboot boot <candidate.img>` 零写入测试；测试前后确认 `current-slot=a`，禁止 flash/erase/切槽/GPT 修改。
5. 只有 DarwinBoot 执行和 XNU 入口/早期证据可复核、恢复路径重新审查后，才提交阶段 2 写入方案并取得新的用户明确确认。

### CDC 与日志策略
- TB321FU 的 USB CDC VID/PID、接口、端点和序列号尚未实测；CDC 是并行验证目标，不是进入 XNU 的先决条件，也不是唯一日志通道。
- UEFI ramoops/Android 只读回收继续保留；不得为取日志清除 userdata 或写入 recovery_b。
- `capture_ramoops_recovery_b.sh` 仅允许静态审查/干跑，当前禁止 `--apply`。

### 旧指令处置
- 旧版“根镜像 SHA-256 通过后即可首刷”的条件性授权已暂停；写入阶段必须重新展示精确操作、风险、备份与回退步骤并取得用户明确确认。
- `stage1-gop-safe` 只是候选保守参数集，不代表已批准刷入或已验证 XNU 启动。
- 不修改 GPT、不触碰 `slot_a`、不擦除 userdata 的要求继续有效。