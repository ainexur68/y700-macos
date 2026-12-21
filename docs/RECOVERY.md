# 备份、回退与救砖方案（RECOVERY）

> **原则**：宁可停下来确认，也绝不盲刷。任何针对 `abl`、`xbl`、分区表（GPT）或双槽位 `boot` 的写入前，必须满足本文档的 **Pre-Flight Check**。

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

- 优点：一旦黑屏或卡死，**长按电源键强制重启**即可自动回到原厂 Android，几乎零变砖风险。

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

## 4. 阶段 2 首启日志回收（2026-12-22 更正）

> 当前完整实机证据链（截至 2026-12-22 仅证实到 UEFI/UniXNU 菜单与 `EfiResetCold`，**尚未证明已进入 XNU 早期**）与零刷写下一步测试/日志捕获方案见 [XNU_EARLY_TEST_PLAN.md](./XNU_EARLY_TEST_PLAN.md)。

**禁止 `fastboot erase userdata` 后依赖 Android ADB 拉取 ramoops**：清空 `userdata` 后 ADB 默认关闭且无授权，格式化触发的额外重启会覆盖 `console-ramoops-0`，每次重试还需重刷 17,466,130,432 B 根镜像。

### 4.1 首选：长边口 C1 USB CDC 实时串口

- **待确认事实（非已知可用）**：TB321FU 实机 VID/PID、接口类/端点与序列号尚未测得。`VID 1209 / PID 0001`、`TB710FUCDC001` 来自 TB710FU 上游参考实现，本仓 `port/tb321fu/package/Tb710fuUsbCdc/CdcXnu.c` 原样沿用该常量，不能当作 TB321FU 实测身份。Windows 当前仅枚举到 `QDLoader 9008 (COM10)` 与蓝牙 COM3/4，尚未观察到 TB321FU 的 USB Serial 绑定。
- Windows 内置 `C:\Windows\INF\usbser.inf` 仅覆盖标准 `USB\Class_02&SubClass_02&Prot_01`；是否适用需以实际枚举的接口类/端点为准。`scripts/usb_cdc_1209_0001.inf` 仅作候选绑定；DTR/115200 8N1 也需在设备 CDC 真正枚举后实测调整。
- 启动前在 Windows 侧后台开启抓包（DTR 置位，115200 8N1，原始字节落盘）：

  ```powershell
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File '\\wsl$\Ubuntu-24.04\home\k\01-code\y700-macos\scripts\capture_cdc.ps1' -Seconds 0 -Echo
  ```

  输出 `logs/c1-cdc-<时间戳>.log` 与 `.meta.json`。`-ListOnly` 可仅枚举带 VID/PID 的 COM 口。

### 4.2 兜底：备槽 recovery_b + TWRP 离线拉取

`scripts/capture_ramoops_recovery_b.sh` 已实现，前置条件：当前槽位 `b`、Bootloader 已解锁、`vbmeta_b` 已禁用校验（阶段 2 首刷包含该步骤）。

```sh
./scripts/capture_ramoops_recovery_b.sh            # 干跑，仅做哈希/槽位/解锁检查
./scripts/capture_ramoops_recovery_b.sh --apply     # 刷 TWRP → 拉 ramoops → 自动恢复原厂 recovery_b
```

- TWRP SHA-256 `0d7cf6d0a04afa33e1c8a2f4af11d9afadd6f7a6bff2921890c1ae479812c3c6`（100 MiB，等于 `recovery_b` 分区大小）。
- 原厂 `recovery_b.img` SHA-256 `57da0d3c49a66267094e5a02b5ac1a6c471838f299d7a52bc66c5ed49ad14a47`。
- 脚本通过 `trap` 确保异常时仍恢复原厂 `recovery_b`；**不擦 `userdata`、不切槽、不改 GPT**。
- 提取节点：`console-ramoops-0`、`dmesg-ramoops-0`、`pmsg-ramoops-0`、`console-ramoops-1` 及 `/proc/cmdline`。
- ramoops 只保证跨热复位有效；断电会丢失现场，务必先抓 CDC 或 recovery 再断电。
