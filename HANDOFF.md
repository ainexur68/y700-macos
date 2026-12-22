# 交接文档（HANDOFF）

**状态快照更新时间**：2026-12-22 20:43 (UTC+8)
**最近审查的 main 基线**：`830aa83913b7b649677a2369777fffedcb876440`（`main` = `origin/main`；本次交接更新前已核对 `git status --short`，工作树仅 `HANDOFF.md` 一处未提交改动，其余为未跟踪的 `logs/` 与 `.workbuddy/`；下方历史 commit 标签不是当前 HEAD）。
> **权威规则**：所有 Agent 先遵守 [AGENTS.md](AGENTS.md)。文档职责：AGENTS=永久规则；HANDOFF=当前状态；[ROADMAP](docs/ROADMAP.md)=阶段目标；[执行计划](docs/AGENT_EXECUTION_PLAN.md)=任务依赖与验收；[RECOVERY](docs/RECOVERY.md)=设备恢复手册。
> **当前阶段**：阶段 2C，零分区写入。最高实机证据仍为 `device-UEFI-verified`（UEFI/payload/UniXNU 启动项链路）；主机侧新增 `host-verified-xnu-candidate`（B3）。DarwinBoot 执行、XNU entry、early-init 均未取得 TB321FU 实机证据；不得将 CI 绿灯、镜像结构校验或菜单显示升级为 XNU 启动证据。
> **当前主线**：A1/A2/A3/B1/B2/B3 主机侧全部完成并已 push（最新 commit `830aa83`）；B3 最终候选 `inputs/candidates/r1-final/`，embed 镜像 40,955,904 B SHA-256 `fb291c3c…b8d`，见 `docs/B3_FINAL_CANDIDATE.md`。T7 测试卡（单次零写入 `fastboot boot`）已按门槛提交用户，但**确认环节被用户中断，未获得授权**；设备侧未执行任何命令。确认后冲击 R1（DarwinBoot 执行）/R2（XNU entry marker）/R3（postvm/kprint marker）。详见 [docs/AGENT_EXECUTION_PLAN.md](docs/AGENT_EXECUTION_PLAN.md)。
> **设备权限**：默认仅主机侧工作。任何设备查询/探测/重启/`fastboot boot` 均需对该次具体操作单独确认；禁止分区写入、擦除、切槽、GPT 修改和 `recovery_b` 写入。每次临时启动需核对具体镜像 SHA、命令、serial、slot 与回退方式。
> **下一轮执行粒度**：每个 Agent 每轮只领取一个 Task ID、声明文件所有权、使用独立 worktree/分支、一个任务一个 commit；交付 PASS/FAIL/BLOCKED 与实际验证证据。遵守 [docs/AGENT_TASK_PROTOCOL.md](docs/AGENT_TASK_PROTOCOL.md)。
>
> **技术状态历史快照（非仓库 HEAD）**：下方阶段 2B/2C 记录保留当时的技术依据和日志引用；如与当前执行计划或后续提交冲突，以最新代码、执行计划和经审查的状态快照为准。不要把其中的历史 HEAD 标签当作当前仓库基线。

> **阶段 2C 当前进度（2026-12-22，HEAD 830aa83，main = origin/main）**：
> - ✅ T0–T5 已完成：T1 `f2743ed`；T2 `3ec94a4`；T3 `57458fe`；T4 `e0d05e2`；T5 `2110a4f`。不再重复执行。
> - ✅ PackedRAMDisk 前置修复：`1bc9bf1`；T2 收紧后的 UEFI：CI Run `51007488053`，LZMA boot image SHA-256 `2e5afcbe…95d8`。旧候选仍使用旧 UEFI，不可上机。
> - ✅ A1 provisional XNU candidate（`967b771`）：候选 `inputs/candidates/r1-provisional/`（embed SHA `50afc8f5…76a`，`device_boot_allowed=false` 不可上机），见 `docs/R1_PROVISIONAL_CANDIDATE.md`。
> - ✅ A2 地址契约审计（`83b7154`，主机侧只读）：`is_dram_addr` 语义澄清；`dram-size=0xC000000000` 常量错误确认但修正 BLOCKED——用户授权的只读 ADB 取证被 SELinux 拒绝读取 `/proc/device-tree` 文件内容与 `/sys/firmware/fdt`（记录 `logs/adb-devicetree-readonly-20261222.txt`，未重启未写入）；干净 FDT 需改走 UEFI 侧 dump。环契约 PASS，见 `docs/A2_ADDR_CONTRACT_AUDIT.md`。
> - ✅ A3 DarwinBoot LZMA parser 测试修复（`6fc1fa9`）：新增 `tests/test_darwinboot_lzma_parser.py`（27 项），替代失效 pinned harness，见 `docs/A3_LZMA_PARSER_TEST_FIX.md`。
> - ✅ B1/B2 XNU 早期日志 marker（`d5445b4`/`dd2473b`；`18517cc` 将 0028 rebase 到 boot-progress 系列上）：补丁 `0027`（start.s MMU-off entry marker seq=01）+ `0028`（arm_init postvm seq=02 / kprint seq=03，`ml_io_map`）+ defconfig `XNU_TB710FU_EARLY_LOG=1`；主机测试、aarch64 汇编检查、全系列累计 apply 校验通过，见 `docs/B1_B2_XNU_EARLY_LOG.md`。
> - ✅ GitHub 推送已恢复（HTTPS 凭据）；内核 CI prelink run `51050339441` success：`inputs/ci/prelink-51050339441/kernel/kernel.macho` 143,278,080 B SHA-256 `7fefb6d4…d470`（本地字节数与 `build-result.json` 复核一致），内核内实测含 entry/postvm/kprint 三条 marker 记录与符号；ADT `b0f9cae9…745ea`。
> - ✅ B3 最终候选（`830aa83`）：`scripts/build_boot_payload_candidate.py` 增加 `--expected-kernel-sha256/--expected-adt-sha256` fail-closed 覆盖参数；用新内核 + 新 UEFI `2e5afcbe…95d8` 重建 `inputs/candidates/r1-final/`——`tb321fu-boot-v4-embedded-payload.img` 40,955,904 B SHA-256 `fb291c3cbef20bc3669cfcb5f9b1434ace0ab5368172492d04c7a2bc5c298b8d`，`default="xnu"` + 保守 GOP，重建逐文件可复现，全量回归通过，见 `docs/B3_FINAL_CANDIDATE.md`。
> - ⏸ **当前等待项（唯一阻塞在用户侧）**：T7 单次零写入设备测试卡已按 [docs/AGENT_EXECUTION_PLAN.md](docs/AGENT_EXECUTION_PLAN.md) §4 提交用户（serial `HA25G8YB`、镜像 `inputs/candidates/r1-final/tb321fu-boot-v4-embedded-payload.img` 40,955,904 B / `fb291c3c…b8d`、manifest、commit `830aa83`；`adb reboot bootloader` → 轮询 `fastboot devices` → 唯一 `fastboot.exe -s HA25G8YB boot <img> < /dev/null` → pstore 回收 → 复核 `slot=_a`/`boot_completed=1`；失败只记录最后成功 marker 并停止，不自动重试）。**用户在确认环节中断，未确认也未拒绝**；本轮及上一轮之后未发出任何 `adb`/`fastboot`/设备探测命令。
> - ⛔ **仍受阻**：A2 `dram-size=0xC000000000` 常量修正（需无误码 live FDT；用户授权的只读 ADB 取证被 SELinux 拒绝，候选途径为后续 UEFI 侧 dump）；R1/R2/R3 设备证据未取得；`ml_io_map` post-VM 路径、XNU 早期可能覆盖 ramoops 均属未实测风险。
> - ▶ **下一步唯一建议**：重新向用户提交同一张 T7 测试卡并取得对该次具体测试的明确确认；确认前不得执行任何设备操作，也不得改跑其它镜像或自动重试。若用户选择继续主机侧工作，则最小任务为 A2 的 UEFI 侧干净 FDT dump 设计（只读主机侧文档/源码，不改常量、不实现 logger）。
> - 🔒 **安全状态**：全程零分区写入；无 `fastboot flash`/`erase`/`--set-active`/GPT 修改/`recovery_b` 写入；未下载 14.13 GB `userdata-root.img`；9008 救砖底座与 96 分区备份完好，设备当前 `HA25G8YB device`、`slot=_a`、`boot_completed=1`、未 Root（该状态为 06:32Z 及本轮只读取证时核对的最后已知值，未经本轮重新枚举）。
> - 参考项目复核延后到任何分区写入、rootfs 落盘或阶段 3 外围硬件复用前；不阻塞当前零写入 XNU 早期验证。
> - 证据等级仍为 `device-UEFI-verified`（payload/启动项层）+ `host-verified-xnu-candidate`（B3 主机侧）；没有 DarwinBoot 执行、XNU entry 或 early-init 实机证据；全程零分区写入。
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
- [ ] **阶段 2 首刷暂停**：此前条件性授权已被当前路线修订暂停；不再下载根镜像，不执行 `fastboot flash`、`erase`、`--set-active`、GPT 修改或 `flash_stage2.sh --apply`。待参考项目复核与零写入 DarwinBoot/XNU 证据完成后，重新提交写入方案并取得用户明确确认。
- [x] **首启日志脚本就绪（设备身份与驱动绑定仍属待确认事实）**：C1 USB CDC 抓包脚本 `scripts/capture_cdc.ps1` + 按 `1209:0001` 编写的绑定 INF 已落盘，但 **TB321FU 实机 VID/PID、接口类/端点、序列号均未实测**；该 VID/PID 与 `TB710FUCDC001` 是从 TB710FU 参考包原样拷贝的常量，不能视为 TB321FU 已知事实。Windows 当前仅枚举到 `QDLoader 9008 COM10` 与蓝牙 `COM3/4`，未观察到 USB Serial 绑定。备槽 `recovery_b` TWRP 离线回收脚本 `scripts/capture_ramoops_recovery_b.sh` 仅完成干跑前置检查，尚未实机执行。
- [ ] **先完成零写入前置验证**：主线源码/日志任务与参考项目报告复核 → 主机侧 payload/镜像结构验证 → `fastboot boot` 临时载荷测试 → DarwinBoot/XNU 入口证据核验。任何一步失败均记录证据并停止该变体，不得以刷写绕过。

### 阶段 2B 零写入 `fastboot boot` 成果（2026-12-22 06:32Z，阶段性截止）
- **探针/对照定位阻塞**：`inputs/candidates/tb321fu-boot-v4-embedded-payload-probe.img`（1 MiB 零 FAT 探针，旧固件 SHA `2ac5e92b…2cd1`）与仅 UEFI 对照经 `fastboot boot` 零写入实测后，从 pstore 证实 BootShim `_PublishPayload` 已把 `UNXNFAT1` 复制到 `0xAC400000` 并写入 `shim mailbox=UNXNRDK1 ptr=0xAC400000`（payload head=`UNXNFAT1`）；但旧固件 `UniXNURamDiskDxe` 仍走 FDT `/chosen` 的 ABL initrd（0xB75C0000, 0xA3E800），从未打印 `using embedded payload mailbox` / `packed … decoded … chunks`。
- **根因确认**：CI 固定的 `UniXNU@0c1bac3d51a3009d…` 实为 2026-11-14 提交，其 `UniXNURamDiskDxe.c` 仍是旧版：没有 mailbox 检查、没有 `UNXNFAT1` 解包逻辑（无 `PACKED_HEADER_SIZE`/`Decompress`）；上游 2026-12-19 的 `400ef2f6a149da8781972db55493527be109e824`（feat(build): add v4 embedded payload…）才引入 mailbox + packed payload 解压路径。直接升级 pin 会跨越 767 个 upstream 提交并牵动 kernel prelink/userdata 流水线，故未改 pin。
- **修复已合入并推送**：新增 `port/tb321fu/firmware/patches/0006-unixnu-ramdisk-embedded-payload-mailbox.patch`（commit `68ef1ec`，已 push），把 mailbox 优先选择 + packed chunk 解压（DXE Core 已发布 `gEfiDecompressProtocolGuid`）+ INF 依赖（`MemoryAllocationLib`、`gEfiDecompressProtocolGuid`）回移到 11-14 基线。`uefi.yml` run `50984400316`：attempt 1 在队列 15 分钟后被取消（无 runner 启动、非代码失败）；attempt 2 成功，耗时 4m41s。
- **新 UEFI 产物**（`inputs/ci/uefi-50984400316/`）：`tb321fu-uefi-lzma-boot.img` 3,153,920 B SHA-256 `8c2c283a4a8cd6614af5e241883cb49e784314001fa71c416be783fbcebe7f47`；`SILICIUM_UEFI_LZMA.fd` 3,145,728 B SHA-256 `b68ab47d1acfe51690c89921720bd3184483d74c1c4b27ed5029069fad37866f`；`firmware-result.json` 内 FD sha `252c1896…1fa`，`framework_commit`/`uefi_source_commit` 仍为 `0c1bac3d…`/`66421cb7…`。
- **重建候选**（旧 50974508900 清单已归档为 `inputs/candidates/embed-{probe,hold}-manifest-50974508900.json`）：
  - 探针 `tb321fu-boot-v4-embedded-payload-probe.img` 3,158,016 B SHA-256 `c226080cdb17affca500e7877041d7cac0c3aae2768fdc0b36ea5c4be5c06ad6`（`embed-probe-manifest.json`）。
  - hold 变体 `tb321fu-boot-v4-embedded-payload-hold.img` 40,943,616 B SHA-256 `0adf0f9c3874b56f40760ee472c28721cc88675b61beac38267eff0d221937ca`（`embed-hold-manifest.json`；`default="reset"`，payload FAT `f750b211…`，packed 37,789,696 B SHA `efc7c681…`）。
- **探针实机结果（零写入）**：06:26:15Z 经 `adb reboot bootloader` → `fastboot boot`（3084 KB，`Booting OKAY 10.2s`）→ 06:27:34Z ADB 回 Android（`slot=_a`, `boot_completed=1`）。`logs/stage2c-probe-pstore-20261222T062615Z.raw` 81,393 B SHA-256 `17a23d35fbf24bcb45578a1377b7f5b5e19f43e2488b1c7099537cd090b7c758`（try=1，原始串口有位误码）。关键行：`UNIXNURAMDISK: using embedded payload mailbox 0xAC400000-0xAC401000`、`UNIXNURAMDISK: packed 4096 decoded 1048576 chunks 1`、`UNIXNURAMDISK: initrd block device 0xAC400000 ... Success`；零 FAT 无法识别文件系统，UniXNU `config: no boot entry found, using built-in configuration`（4 项、default 0 `exit`、timeout 后 `boot: entry 'Exit'` / `action: Exit`）→ `[Bds] Unable to boot!` → `TB321FU: PlatformBootManagerUnableToBoot -> EfiResetCold` → `DXE ResetSystem: ResetType Cold, CallDepth = 1`。
- **hold 实机结果（零写入）**：06:30:42Z 同一路径 `fastboot boot`（39,984 KB，`Booting OKAY 10.16s`）→ 06:31:49Z ADB 回 Android（`slot=_a`, `boot_completed=1`）。`logs/stage2c-hold-pstore-20261222T063042Z.raw` 76,800 B SHA-256 `bab384a1c93f63e8ddc6916e39e7de6fe9c50adf1973f5160e53a3b4468dcf72`（try=1）。关键行：`UNIXNURAMDISK: using embedded payload mailbox 0xAC400000-0xAE80A000`、`UNIXNURAMDISK: packed 37789696 decoded 90177536 chunks 86`、`UNIXNURAMDISK: initrd block device 0xAC400000 size 0x240A000 Success`（`LastBlock 0x2AFFF`）；FAT 正常挂载，UniXNU `FS: Open '\EFI\UniXNU\unixnu.toml' Success`、`config: 5 entries, ...`、`menu: shown 5 entries, default 1 'Reset', timeout ~3000 ms` → `menu: Timeout, booting default 1` → `boot: entry 'Reset'` → `UNIXNU: action: reset` → `DXE ResetSystem: ResetType Cold, CallDepth = 1`，随后自动回 Android。**证实嵌入式 payload 经 BootShim mailbox → UniXNURamDiskDxe 解包 → 真实 FAT/unixnu.toml → UniXNU 真实启动项完整打通**。
- **辅助工具/脚本**（本轮新增，本次交接提交）：`scripts/capture_pstore_after_boot.sh`（`adb reboot bootloader` → `fastboot boot` → 0.2 s 轮询 ADB 上线瞬间抓 pstore；修复了首次 `captured` 未绑定变量问题）、`scripts/build_embed_hold_candidate.py`、`scripts/build_embed_probe_candidate.py`。注意事项：`fastboot boot` 必须先进入 bootloader，直接对 Android 调用会挂在 `< waiting for any device >`；有一次探针调用因此被中止（未被设备执行），另一次 hold 抓取因会话中断错过 pstore 窗口（06:28:31Z 启动、06:29:37Z ADB 上线，未取到），已在 06:30:42Z 重跑成功；两轮均无任何设备写入。
- **证据边界（更新）**：当前已证到 `device-UEFI-verified`（含真实配置启动项），**仍未证明 DarwinBoot 执行或进入 XNU 早期**。下一步需零写入测试 `default="xnu"` 的完整嵌入候选（`inputs/candidates/tb321fu-boot-v4-embedded-payload.img` 需用新 UEFI `8c2c283a…` 重建），并先规划 XNU 可能覆盖 ramoops/串口的日志回收；在用户明确指示前不执行该项，不下载 `userdata-root.img`，不刷写/擦除/切槽/改 GPT。设备当前状态：`HA25G8YB device`，`slot=_a`，`boot_completed=1`，未 Root。

### 本次会话（2026-12-22 阶段 2B）遇到的问题与处置（如实记录）
1. **UEFI CI 排队被取消**：run `50984400316` attempt 1（05:49:11Z 创建）在 `macos-26` 队列等待约 15 分钟后于 06:04:13Z 被取消（job `157399867687`：`conclusion=cancelled`、`runner_name=""`、`steps=[]`，从未分配到 runner，**不是**代码/补丁失败；同期 preflight 通过）。06:05:37Z 对同一 run 执行 `gh run rerun 50984400316`，attempt 2 成功（`firmware` 约 4m41s）。
2. **`fastboot boot` 前置模式误用**：首次直接对运行 Android 的设备调用 `fastboot boot`，命令卡在 `< waiting for any device >` 约 4 分 11 秒，被任务停止终止（未进入 bootloader、未向设备传输任何数据，更无写入）。原因：`fastboot boot` 需设备已处于 bootloader/fastboot 模式。修正为 `adb reboot bootloader` → 轮询 `fastboot devices` 枚举 → `fastboot boot`。失败记录留存 `logs/stage2c-probe-boot-20261222T062138Z.log`（未计为证据）。
3. **pstore 抓取窗口极短且一次被中断丢失**：第一次 hold 启动（06:28:31Z 发起，`Booting OKAY`）在 06:29:37Z ADB 上线后被外部中断/会话切换终止，脚本未执行到 `adb exec-out cat`；06:30:22Z 再读 pstore 已为 65 B，该轮证据未取到。随后 06:30:42Z 重跑成功（06:31:49Z `try=1` 抓取 76,800 B）。`logs/stage2c-hold-boot-20261222T062831Z.log` 为那次未完成轮，不得计为证据。
4. **抓取脚本变量缺陷**：首版 `scripts/capture_pstore_after_boot.sh` 在日志摘要行误写 `$captured`（应为 `$captured_at`），`set -u` 下报 `captured: unbound variable`；probe 轮的 raw/json 已正常落盘，但 boot 日志缺少的 `pstore_*` 摘要行。已改为 `$captured_at`，hold 轮输出完整。
5. **Windows Git Bash / WSL 互操作路径问题**：外层 Bash 为 Windows Git Bash，`cd /home/k/...` 不存在，需使用 UNC 路径（`//wsl.localhost/Ubuntu-24.04/home/...`）或经 `wsl.exe -d Ubuntu-24.04 -- bash -lc`；后台调用 `wsl.exe` 时 MSYS 路径转换曾把 `/home/k/.local/bin/gh` 改写成 `C:/Users/.../PortableGit/home/...` 导致 `No such file or directory`，需前置 `MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'`。
6. **GitHub API 匿名限流**：直接 `curl api.github.com` 触发 `API rate limit exceeded for ... 1.168.168.52`；改用已登录的 `/home/k/.local/bin/gh api` 后完成核对，并确认固定 commit `0c1bac3d…` 实际日期为 **2026-11-14**（不是 12 月），`400ef2f6…` 为 2026-12-19。
7. **pstore 串口位误码与环形缓冲旋转**：原始 pstore 存在比特误码且环形缓冲回绕；probe 日志在约 `BOOTCHHM`/`BOOTCHHM_TOSFD` 标记处回旋后有序，hold 的 UniXNU 段位于 raw 文件尾部（回旋后位于顺序前段）。精确字面搜索常 0 命中（如某次 `find(b"UNIXNURAMDISK")` 得到 1 次但 `UNXNFAT1`/`UNXNRDK1` 0 次），必须结合可读关键词与上下文判读，不能把误码文本当作逐字引用，也不得修改原始 raw 文件掩盖误码。
8. **旧候选清单被覆盖的风险**：重建候选会覆盖 `inputs/candidates/embed-*-manifest.json`；已在重建前把旧 UEFI `50974508900` 的清单归档为 `embed-probe-manifest-50974508900.json` / `embed-hold-manifest-50974508900.json`，再生成新 UEFI `50984400316` 对应清单。
9. **安全核对**：本会话所有设备操作仅 `adb reboot bootloader`、`fastboot boot`（临时内存启动）及只读 `adb` 查询/抓取；未运行任何 `fastboot flash`/`erase`/`--set-active`/GPT 修改。误操作待机轮及两轮成功测试后设备均回到 Android `slot=_a`；最终核对 `HA25G8YB device`、`ro.boot.slot_suffix=_a`、`sys.boot_completed=1`、未 Root。

### 证据边界（2026-12-22 06:32Z 更新，防止把推断当事实）
- **当前已证边界（阶段 2B 后）**：TB321FU 零写入实测已打通 **UEFI → BootShim `_PublishPayload`（`UNXNRDK1` mailbox + `0xAC400000` 复制 `UNXNFAT1`）→ 补丁 `0006` 新版 `UniXNURamDiskDxe`（`using embedded payload mailbox` + `packed … decoded … chunks` 解压）→ FAT 块设备 → `\EFI\UniXNU\unixnu.toml`（5 entries）→ UniXNU 真实启动项/菜单**；hold 变体（`default="reset"`）执行 `UNIXNU: action: reset` → `DXE ResetSystem: ResetType Cold` 后自动回 Android `_a`（`logs/stage2c-hold-pstore-20261222T063042Z.raw`，76,800 B，SHA-256 `bab384a1…cf72`）；probe 探针因零 FAT 回退 built-in 4 项菜单 `Exit`，随后 `[Bds] Unable to boot!` → `TB321FU: PlatformBootManagerUnableToBoot -> EfiResetCold`（`logs/stage2c-probe-pstore-20261222T062615Z.raw`，81,393 B，SHA-256 `17a23d35…c758`）。两份 raw 均保留串口位误码，未人工修补。
- **尚未证明已进入 DarwinBoot/XNU（当前事实）**：截至 2026-12-22 06:32Z，**没有**任何 TB321FU 原始日志出现 `DarwinBoot` 执行/交接标记、`kernel.macho` 装载、`boot_args`、`mach_kernel`、`kprintf` 或 `panic`；既有日志中 `DarwinBoot.efi` 仅为 DXE 驱动加载记录。阶段 2B 只测试了 1 MiB 零 FAT 探针与 `default="reset"` 的 hold 变体，**尚未执行** `default="xnu"` 完整嵌入候选的零写入 `fastboot boot`。因此当前最高仅到 `device-UEFI-verified`（payload/启动项层），不含 DarwinBoot/XNU 证据，也不含 XNU panic 回收证据；完整方案见 [docs/XNU_EARLY_TEST_PLAN.md](file:///home/k/01-code/y700-macos/docs/XNU_EARLY_TEST_PLAN.md)。
- **早期 UEFI-only 镜像是历史证据，不代表当前候选**：`inputs/ci/uefi-50825918802/tb321fu-uefi-lzma-boot.img` 与 `uefi-50811208800` 均 `ramdisk_size = 0`、无 `UNXNFAT1`，其日志只到内置菜单 `exit` 与 `EfiResetCold`；这些旧镜像和旧 pstore（`logs/uefi-livefdt-last-kmsg-20261221.clean.txt`、`logs/livefdt-pstore-20261221.txt`）仅用于历史阶段 1 的 live FDT 与 UEFI 链路证明。当前嵌入候选基于新 UEFI `inputs/ci/uefi-50984400316/tb321fu-uefi-lzma-boot.img`（SHA-256 `8c2c283a…7f47`）重建；另 `inputs/candidates/tb321fu-boot-v4-embedded-payload.img`（`default="xnu"` 旧清单）仍需用该新 UEFI 重建后才能用于下一步。
- **DarwinBoot 能力目前仍只有源码/主机测试级证据**：`port/tb321fu/firmware/patches/0002-darwinboot-lzma-kernel.patch` 明确注明 “host-reviewed source only. No device has booted this path”；`upstream/UniXNU/scripts/test-darwinboot.py` 与 `probe-darwinboot-xnu.py` 属主机侧测试/探针，不能替代 TB321FU 实机启动证据。
- **日志链路覆盖**：UEFI 阶段仍可由 `Tb321fuRamoopsDxe` 写入 `console-ramoops-0` 并在 Android 侧经 ADB 在短窗口内只读回收（`scripts/capture_pstore_after_boot.sh`；存在比特误码与环形旋转）；**XNU 早期/DarwinBoot 交接可能覆盖 ramoops 或改变串口输出**，在跑 `default="xnu"` 前需先设计保护/并行回收方案。`kernel.macho`/ADT 装载、C1 USB CDC 实时串口与备槽 TWRP 回收仍无实机成功证据；`1209:0001`/`TB710FUCDC001` 仍只是未在 TB321FU 验证的候选常量。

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
   - [ ] 旧的条件性首刷授权已暂停；本阶段先审查 `docs/REFERENCE_PROJECT_COMPARISON.md`，完成 payload/RamDisk/ABL 缓冲主机侧核验，再做 `fastboot boot` 零写入测试。
   - [x] 零写入主链路已验证（见上文“阶段 2B 零写入 `fastboot boot` 成果”）：BootShim mailbox → 新版 `UniXNURamDiskDxe` 解包 `UNXNFAT1` → FAT → `EFI/UniXNU/unixnu.toml`（5 entries）→ `default='reset'` 冷复位回 Android `_a`；探针与 hold 两份 pstore 原始日志均已留存。
   - [x] **T4 前置 ADT/FAT 修复（主机侧）**：`board.toml` 增加 `packed_data_ramdisk = true`，生成器/校验器 fail-closed，重建 packed `vendor_boot_b`/payload/candidates（`stage1-gop-safe-packed`、`stage2-packed`，详见 `docs/T6_PREREQ_PACKED_RAMDISK_FIX.md`）；未连接设备。
   - [x] 下一步（2026-12-22 已执行）：① 用 T2 收紧后的 `0006` 重建 UEFI 并核对补丁序列与哈希（见 run `51007488053`、`docs/T6_PREREQ_UEFI_REBUILD.md`；`uefi-50984400316` 仍为 T2 前旧镜像，仅作阶段 2B 历史证据）；② T5 XNU 早期日志落点补充评估（`docs/T5_XNU_LOG_SINK_EVALUATION.md`，结论仍 BLOCKED）。后续 `default="xnu"` 设备测试前仍需先完成 XNU 早期日志落点主机侧设计/实现与候选重建；T6/T7 保持门禁之外；不得刷写/切槽。
   - [ ] 暂停根镜像下载；不得以 SHA-256 校验通过作为当前刷写许可。

> **接手指针（2026-12-22 20:43 交接收口）**：上述 1–4 项清单均为已完成的历史阶段记录；当前真实状态以本文顶部“阶段 2C 当前进度（HEAD `830aa83`）”块为准。新会话恢复后先按 [AGENTS.md](AGENTS.md) §1 重新核对 branch/HEAD/`git status`/最近提交，再读取最新 HANDOFF 与执行计划；**不要依赖会话记忆、不要把历史 HEAD 标签当基线**。当前所有主机侧任务（T0–T5、A1–A3、B1–B3）已完成，唯一未完成门槛是 T7 零写入设备测试，且必须等用户对该次测试明确确认。上下文接近 80% 时可用 `/compact`。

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