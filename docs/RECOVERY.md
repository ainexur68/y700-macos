# 备份、回退与救砖方案（RECOVERY）

> **原则**：宁可停下来确认，也绝不盲刷。任何针对 `abl`、`xbl`、分区表（GPT）或双槽位 `boot` 的写入前，必须满足本文档的 **Pre-Flight Check**。

---

> **当前授权状态**：以根目录 `AGENTS.md` §4 为唯一权限依据。既有授权包括其中列明的零写入只读探测、日志回收、ADB reboot/bootloader reboot，以及经主机校验且具备有界 USB 自动恢复的零写入 `fastboot boot`。本文中的 flash/erase/切槽/GPT/recovery_b/ABL/XBL/EDL 写入命令仅为风险说明，不构成授权。

## 0. 操作等级与当前权限

| 等级 | 操作类别 | 默认规则 |
|---|---|---|
| L0 | 阅读文档、源码、日志 | 允许 |
| L1 | 主机侧静态分析、构建、单元测试、镜像解析 | 允许；不得隐含设备访问 |
| L2 | ADB/Fastboot/USB 只读查询、设备探测和日志回收 | 按 AGENTS.md §4 已明确授权范围允许；超出范围须另行确认 |
| L3 | `adb reboot`、`adb reboot bootloader`、合规零写入 `fastboot boot` | 仅在 AGENTS.md §4 既有授权范围和候选恢复门槛内允许；其他改变启动路径操作须单独确认 |
| L4 | `flash`、`erase`、切槽、GPT、recovery_b、ABL/XBL 写入 | 独立风险方案、备份复核、精确命令与回退步骤，并取得新的明确授权 |

**当前 L0/L1 默认开放；L2/L3 仅按 AGENTS.md §4 已明确的零写入范围开放；L4 全部禁止，除非用户针对具体操作另行明确授权。** 既有零写入授权不包含分区写入、擦除、切槽或分区表修改。

---

## 1. Pre-Flight Check（刷写前必须全部打勾）

- [x] 已确认设备确切型号（`TB321FU` / `TB321FU_PRC` 国行 12+256GB）与当前系统固件版本号（`TB321FU_CN_OPEN_USER_Q00002.0_W_ZUXOS_1.5.10.184_ST_260208`）。
- [x] 已下载并本地保存对应型号的**官方完整线刷包 / QFIL 9008 救砖包**（`backups/tb321fu-9008-base/`，含 `xbl_s_devprg_ns.melf`、`QSaharaServer.exe`、`fh_loader.exe` 与 `super_1..8.img`）。
- [x] 已确认 Fastboot（Windows 侧 `/mnt/g/dev-tools/platform-tools/fastboot.exe`）可正常识别设备并已留存 `getvar all`（`backups/TB321FU-ZUXOS-1.5.10.184/hw/fastboot-getvar-20261220-233144.txt`），且已完成 Bootloader 解锁（`unlocked: yes`，`current-slot: a`）。
- [x] 已通过无损 9008 EDL 完成原厂关键分区备份并存放于 `backups/TB321FU-ZUXOS-1.5.10.184/`，且全部 110 个文件通过 `sha256sum -c SHA256SUMS.txt` 校验：
  - **引导与内核相关（A/B 双槽位）**：`boot_a/b`, `init_boot_a/b`, `vendor_boot_a/b`, `dtbo_a/b`, `vbmeta*_a/b`, `recovery_a/b`, `uefi_a/b` 等均已完整导出。
  - **底层引导与基带/校准（严禁轻易改动，已备份）**：`abl_a/b`, `xbl*_a/b`, `aop*_a/b`, `hyp_a/b`, `tz_a/b`, `devcfg_a/b`, `modem_a`, `persist`, `modemst1/2`, `fsg`, `fsc`, `devinfo`, `lenovocust`, `lenovolock`, `lenovoraw`, `proinfo`, `cdt`, `ddr` 等共 96 个分区（注：`modem_b` 因 15s 串口超时未完整导出已剔除，`modem_a` 完整）。
  - **分区表**：已导出 `hw/gpt-layout.txt` 及 12 份实时 GPT 主备表二进制（`gpt_main0..5.bin`、`gpt_backup0..5.bin`）。

---

## 2. 三层防变砖机制

### 第一层：无损临时启动（`fastboot boot`）
在 UEFI 亮屏、设备树、键盘/触控、XNU 启动尚未完全验证前，**禁止直接 `fastboot flash boot`**。  
始终先从内存临时引导（需在 Windows 侧执行）：

```sh
/mnt/g/dev-tools/platform-tools/fastboot.exe boot <test-boot.img> < /dev/null
```

- **无人值守测试限制（以 AGENTS.md 最新 §4 为准）**：长按电源键是人工紧急恢复手段；目标固件内有界 PSCI SYSTEM_RESET 只是第一层自恢复。两者都不能替代独立于目标正常启动链的主机控制恢复通道。执行无人值守 `fastboot boot` 前，必须提供并通过 `artifacts/tb321fu-s4/independent-recovery-preflight.json`，并附带同目录下由主机控制器实际采集的结构化 JSON 证据。证据必须记录控制器 ID、设备实例 SHA-256 指纹、触发方式、UTC 触发/恢复时间、与 TB321FU 的设备关联、实际恢复状态，以及明确的无分区写入确认；证据内容必须与 proof 字段逐项一致并通过 SHA-256 校验。校验器只验证证据结构、一致性和完整性，**不能仅凭自述 JSON 证明物理硬件通道真实可用**；必须先完成真实只读预检并人工审阅原始主机记录，严禁伪造 PASS。ADB、Fastboot、USB CDC、Android recovery、pstore/ramoops 不满足独立恢复门槛；证明缺失或无效时必须 BLOCKED。

### 第二层：A/B 双槽位隔离回退
如果要进行需要写入分区的测试，**只操作一个备用槽位（例如先保留 `a` 槽位为完整原厂 Android，仅在 `b` 槽位做实验）**：

1. 写入前先记录当前活动槽位：
   ```sh
   /mnt/g/dev-tools/platform-tools/fastboot.exe getvar current-slot < /dev/null
   ```
2. 一旦测试槽位无法进系统，进 Fastboot 切回原厂槽位（假设原厂为 `a`）：
   ```sh
   /mnt/g/dev-tools/platform-tools/fastboot.exe --set-active=a < /dev/null
   /mnt/g/dev-tools/platform-tools/fastboot.exe reboot < /dev/null
   ```
3. 如果连双槽位都被改动，用 `backups/` 里的原厂镜像逐一恢复：
   ```sh
   /mnt/g/dev-tools/platform-tools/fastboot.exe flash boot_a backups/.../boot_a.img < /dev/null
   /mnt/g/dev-tools/platform-tools/fastboot.exe flash init_boot_a backups/.../init_boot_a.img < /dev/null
   /mnt/g/dev-tools/platform-tools/fastboot.exe flash vendor_boot_a backups/.../vendor_boot_a.img < /dev/null
   /mnt/g/dev-tools/platform-tools/fastboot.exe flash dtbo_a backups/.../dtbo_a.img < /dev/null
   /mnt/g/dev-tools/platform-tools/fastboot.exe flash vbmeta_a backups/.../vbmeta_a.img < /dev/null
   ```

### 第三层：高通 9008（EDL）终极救砖兜底
如果未来进入**重新分区（UFS 分区扩容/新增 APFS 分区）**或调试 **UEFI (`abl` / `xbl`)** 阶段：
- **进入前硬性要求**：必须提前在电脑准备好**对应机型的官方 QFIL / 9008 线刷包**及 Qualcomm HS-USB QDLoader 9008 驱动，并确认已知晓该机型的 EDL 触发方式（完全关机后按住 **音量+ 键** 并通过长边口连接主板 USB 2.0/后置口，或 `adb reboot edl`）。
- **`TB321FU`（SM8650）QFIL 9008 已知避坑要点**：
  1. **Programmer 选择**：需选用包内的 **`xbl_s_devprg_ns.melf`**（QFIL 文件筛选切为 All Files），不要直接套用旧机型的通用 `prog_firehose_ddr.elf`，否则容易报 Sahara/Firehose 错误。
  2. **XML 解密与分区核对**：部分原厂包若含 `.x` 加密 XML，需先解密或使用适配 `TB321FU` 的修正 `rawprogram*.xml`。
  3. **严禁勾选 `Erase All Before Download`**：避免误擦除 `persist`、`modemst1/2`、`fsg`、`proinfo` 等校准与序列号分区。
- 若未备好官方线刷救砖包，**禁止执行任何修改 UFS 分区表（`sgdisk`/`parted`）或覆写 `abl`/`xbl` 的操作**。

---

## 3. 本机备份记录区（实机执行后补充）

| 项目 | 路径 / 哈希 / 来源 | 状态 |
| --- | --- | --- |
| 9008 救砖底包 + QFIL 工具 | `backups/tb321fu-9008-base/`（来自 `CharlesGool/tb321fu_pixelos_17_tangorpro_dp11.261016.003` `user-v1.2`，含 `ZUI 17.0.12.044` 9008 固件、`xbl_s_devprg_ns.melf`、`QSaharaServer.exe`、`fh_loader.exe`、`super_1..8.img`） | 已就绪（已解压校验） |
| TWRP 临时引导镜像 | `inputs/twrp-3.7.1_12-TB321FU-b0006-landscape.img`（SHA-256: `0d7cf6d0a04afa33e1c8a2f4af11d9afadd6f7a6bff2921890c1ae479812c3c6`） | 已就绪（已校验） |
| 分区表导出 (`LUN0`..`LUN5`) | `backups/TB321FU-ZUXOS-1.5.10.184/hw/gpt-layout.txt` + `gpt_{main,backup}0..5.bin`（12 份主备表） | 已完成（通过 SHA-256 校验） |
| 原厂关键分区 Dump (`backups/`) | `backups/TB321FU-ZUXOS-1.5.10.184/partitions/`（96 个核心分区 + `SHA256SUMS.txt` 共 110 条校验项） | 已完成（通过片上硬件 SHA-256 校验） |
| 原厂 `/vendor/firmware_mnt` 固件 | `backups/TB321FU-ZUXOS-1.5.10.184/{firmware_mnt,bluetooth_fw,vendor_firmware,vendor_etc}`，从 `modem_a.img` / `bluetooth_a.img` / `super_7.img` 离线提取（365 + 66 + 233 + 75 + 109 文件） | 已完成（阶段 1.3，零刷机） |

---

## 4. 当前零写入阶段的日志与恢复策略（2026-12-22 路线修订）

> 当前没有阶段 2 首刷，也没有已验证的 XNU 首启。以下是测试准备与证据回收规则，不构成设备写入授权。
>
> **进度说明（2026-12-22 06:32Z 阶段 2B）**：主机侧/零写入的 payload 交接与 UniXNU 真实启动项验证已通过（BootShim mailbox → 新版 `UniXNURamDiskDxe` 解包 `UNXNFAT1` → FAT → `unixnu.toml` 5 entries，hold 变体冷复位回 Android `_a`；见 `HANDOFF.md` 与 `logs/stage2c-*`）；**§4.4 第 3 项要求的 DarwinBoot/XNU 实机证据仍缺**，写入阶段仍未获批准。

### 4.1 首选：已验证的 UEFI ramoops + Android 只读回收
- UEFI 阶段的 `console-ramoops-0` 与 Android 侧只读回收仅是补充证据通道；它依赖设备重新执行 Android 启动路径，**不构成独立恢复通道**。原始记录有少量位误码，必须保留原始文件并记录 SHA-256，不得人工修补后冒充原始日志。
- 只在热复位后、未断电且未被覆盖时回收；禁止清除 `userdata`、格式化或额外重启来刷新日志。
- 每次测试前后记录 `fastboot getvar current-slot`，预期保持 `a`；只允许 `fastboot boot` 临时启动，不允许分区写入。

### 4.2 USB CDC：并行验证，不作为唯一日志通道
- TB321FU 实机 VID/PID、接口类/端点、序列号尚未确认；`1209:0001` 与 `TB710FUCDC001` 只是 TB710FU 参考值。
- 可以在主机侧检查 `scripts/capture_cdc.ps1` 与候选 INF；只有真实设备枚举后才能确认驱动绑定和串口参数。
- CDC 不应成为 XNU 启动的前置门槛；如果 CDC 不可用，继续使用已验证的 ramoops 只读回收并记录缺口。

### 4.3 recovery_b + TWRP：当前禁止实际执行
- `scripts/capture_ramoops_recovery_b.sh` 仅允许静态审查/干跑；禁止 `--apply`，因为该动作会写入 `recovery_b`。
- 只有未来阶段重新获得明确用户批准、写入方案和回退条件通过审查后，才可重新评估此路径。
- 不得为了获取日志执行 `fastboot erase userdata`，不得改 GPT 或切换活动槽位。

### 4.5 TB321FU EDL 入口的公开资料与无人值守边界

- TB321FU Gen3 的公开社区操作记录报告：设备关机后按住音量 + 键，再连接 USB，可进入 Qualcomm EDL；Windows 侧可能显示 Qualcomm HS-USB QDLoader 9008。参考：[MONE FIERA 的 TB321FU QFIL 说明](https://note.com/forsaken_love02/n/n088953566fb2)、[DroidWin 的 TB321FU EDL 说明](https://droidwin.com/unbrick-lenovo-legion-y700/)。
- 这些资料描述的是**人工按住实体按键并插线**。它们没有证明当前主机可在无人值守状态下独立触发音量键，也没有证明本项目当前 USB 夹具具备电源/按键控制能力。因此该方法可作为人工救援研究线索，但**不能满足 AGENTS.md 的无人值守独立恢复门槛**。
- `VID_05C6&PID_9008` 是 Qualcomm EDL 的常见 USB 标识，但单凭 VID/PID 不能证明设备就是 TB321FU；仍需完整设备实例、父子关系、枚举时间线和 BootROM 握手共同关联。参考：[Qualcomm EDL 检测资料](https://media.cellebrite.com/wp-content/uploads/2017/12/qualcomm-edl-physical-extractions-guide.pdf)。
- 本项目现阶段只允许研究和只读识别 EDL。不得运行 QFIL Download、Firehose program、rawprogram XML、patch XML 或任何写入命令；`xbl_s_devprg_ns.melf` 的存在不构成写入授权。
- 后续可研究的主机独立方案是具备可审计控制接口的外部 USB 电源/复位/按键夹具，或独立 UART/JTAG 调试器。只有在硬件控制器本身能由主机触发、能证明目标设备身份、并能在不写分区的条件下实际恢复/握手后，才可进入 proof 采集阶段。

---
### 4.4 写入阶段重新审批条件
1. 参考项目对照报告已复核，代码来源/许可证/适用性边界明确；
2. 主机侧 payload、镜像大小、哈希、RamDisk 传递与 ABL 缓冲限制验证通过（阶段 2B 已验证：`uefi-50984400316` + 补丁 `0006` + probe/hold `fastboot boot`）；
3. TB321FU 零写入测试取得可追溯的 DarwinBoot 执行与 XNU 入口/早期证据，或形成经用户明确接受的替代方案；
4. 原厂备份与 9008 救砖底座再次核验；
5. 提交精确分区、镜像哈希、操作顺序、回退步骤和风险说明，并取得新的明确用户确认。

在以上条件完成前，不下载 14.13 GB `userdata-root.img`，不运行 `scripts/flash_stage2.sh --apply`，不执行任何 `fastboot flash`、`erase`、`--set-active` 或 GPT 修改。