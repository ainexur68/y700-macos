# 备份、回退与救砖方案（RECOVERY）

> **原则**：宁可停下来确认，也绝不盲刷。任何针对 `abl`、`xbl`、分区表（GPT）或双槽位 `boot` 的写入前，必须满足本文档的 **Pre-Flight Check**。

---

## 1. Pre-Flight Check（刷写前必须全部打勾）

- [x] 已确认设备确切型号（`TB321FU` / `TB321FU_PRC` 国行 12+256GB）与当前系统固件版本号（`TB321FU_CN_OPEN_USER_Q00002.0_W_ZUXOS_1.5.10.184_ST_260208`）。
- [ ] 已下载并本地保存对应型号的**官方完整线刷包 / QFIL 9008 救砖包**（并校验压缩包完整性）。
- [ ] 已确认 Fastboot（Windows 侧 `/mnt/g/dev-tools/platform-tools/fastboot.exe`）可以正常识别设备，并能读取 `getvar all`。（当前设备尚未进入 Bootloader / 未解锁）
- [ ] 已完成原厂关键分区备份并存放于 `backups/<device>-<date>/`，且生成 `SHA256SUMS.txt`：
  - **引导与内核相关（A/B 双槽位）**：`boot_a`, `boot_b`, `init_boot_a`, `init_boot_b`, `vendor_boot_a`, `vendor_boot_b`, `dtbo_a`, `dtbo_b`, `vbmeta_a`, `vbmeta_b`, `vbmeta_system_a`, `vbmeta_system_b`, `recovery_a`, `recovery_b`, `uefi_a`, `uefi_b`
  - **底层引导与基带/校准（严禁轻易改动，但必须备份）**：`abl_a`, `abl_b`, `xbl_a`, `xbl_b`, `xbl_config_a`, `xbl_config_b`, `persist`, `modemst1`, `modemst2`, `fsg`, `fsc`, `devinfo`, `lenovocust`, `lenovolock`, `lenovoraw`, `proinfo`
  - **分区表**：`sgdisk --print /dev/block/sda`（及 `sda`..`sdf` 各 LUN 分区布局记录）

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
| 9008 救砖底包 + QFIL 工具 | `backups/tb321fu-9008-base/`（来自 `CharlesGool/tb321fu_pixelos_17_tangorpro_dp11.261016.003` `user-v1.2`，含 `ZUI 17.0.12.044` 9008 固件、`xbl_s_devprg_ns.melf`、`Qsaharaserver.exe`、`fh_loader.exe`） | 下载校验中 |
| TWRP 临时引导镜像 | `inputs/twrp-3.7.1_12-TB321FU-b0006-landscape.img`（SHA-256: `0d7cf6d0a04afa33e1c8a2f4af11d9afadd6f7a6bff2921890c1ae479812c3c6`） | 已就绪（已校验） |
| 分区表导出 (`sda`..`sdf`) | _待备份_ | 未开始 |
| 原厂关键分区 Dump (`backups/`) | _待解锁/9008 或 TWRP 导出_ | 未开始 |
