# TB321FU 实机验证证据链与零刷写 XNU 早期测试方案

> **编写时间**：2026-12-22  
> **适用设备**：Lenovo Legion Y700 8 Gen 3（`TB321FU`，SM8650，12 GiB，CSOT `NT36523N`）  
> **当前结论（事实边界）**：截至本文编写时，**尚未证明已进入 XNU 早期**。已由 TB321FU 实机临时热启证实的链路仅覆盖 **UEFI 启动 → `UniXNURamDiskDxe` → `UniXNU` 内置菜单 → 选择 `exit` → `[Bds] Unable to boot!` → `EfiResetCold` → 自动重启回原厂 Android**；全程零分区写入、原厂 `slot_a` 未被破坏。所有证据仅来自 TB321FU 本机，不引用 TB710FU 结果作为已证据。

---

## 1. 当前 TB321FU 实机验证证据链（仅当前实测）

### 1.1 已校验输入与产物

| 文件 | 大小（字节） | SHA-256 | 说明 |
| --- | ---: | --- | --- |
| `inputs/ci/uefi-50811208800/tb321fu-uefi-lzma-boot.img` | 3,153,920 | `27b3fef8e77e030b986053c5e47810aedb86dbbbcc4e823c2c20f61e96ee6a12` | 调试版 `--lzma` UEFI 临时启动镜像（v4，BootShim+FD 未压缩，`ramdisk_size=0`，无 `UNXNFAT1`） |
| `inputs/ci/uefi-50825918802/tb321fu-uefi-lzma-boot.img` | 3,153,920 | `87c803655265f70a107ce002279521387374b5c1ac4b687f1b9e64d6d00f8a81` | 含 `tb710fu-root-partition=userdata` 对应 payload 的新版 UEFI 临时启动镜像（同样 UEFI-only） |
| `inputs/ci/prelink-50815881824/kernel/kernel.macho` | 143,278,080 | `6f9a3a85775e5f6e93321ac1696414154cbd0eac00b223f9b9b79973ee6b3a27` | prelink 内核产物（与 `build-result.json` 一致） |
| `inputs/ci/seed-50807925456/data.dbr` | 21,635,232 | `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467` | Data Seed |
| `inputs/vendor_boot_b/stage1-gop-safe/kernel.macho.adt` | 17,308 | `54ff9311605b310a0232cae451060b939ac24163c0ed6e31b04c2e43fa0c1680` | ADT 身份数据 |
| `inputs/vendor_boot_b/stage1-gop-safe/vendor_boot_b.img` | 100,663,296 | `6de513ca48e7f8289ad7be0c7de4db671dfdc8f808f6d7a8720b20fd1c7d36c9` | 阶段 2 首启保守 payload 容器（**未刷入**） |

### 1.2 实机日志与哈希

| 日志 | 大小（字节） | SHA-256 | 用途 |
| --- | ---: | --- | --- |
| `logs/livefdt-pstore-20261221.txt` | 83,638 | `2fc2715e667dbaad753ea7e6f198cab788557068f49c6ab977059eb4c2b4774c` | 从 `/sys/fs/pstore/console-ramoops-0` 回收的原始 UEFI 日志；含 `LIVEFDT`，存在少量比特误码 |
| `logs/uefi-livefdt-last-kmsg-20261221.clean.txt` | 408,080 | `d7b0cf3a7f97020183a1044b0cec4f7957c0808dd1c97d255a0ed33533608b3b` | `dumpsys dropbox SYSTEM_LAST_KMSG --print` 交叉记录；不含 `LIVEFDT` / `DarwinBoot` 可读行 |
| `logs/uefi-lzma-last-kmsg-20261221.clean.txt` | 403,539 | `e829e7626dcbc5af879235d82815dcc1573fee481a33868878e3d1ce7b5a7510` | 前一轮 `--lzma` UEFI 热启记录；同样只到 UEFI/UniXNU 阶段 |

> 说明：`logs/livefdt-pstore-20261221.txt` 原始串口缓冲存在位翻转，行号按 LF 分段给出；下列关键行以“可读标记”方式引用，不把经过猜测补全的字符串当作原始逐字文本。

### 1.3 逐步证据链（行号均指 `logs/livefdt-pstore-20261221.txt`）

1. **临时启动方式**：通过 Windows 侧 `fastboot.exe boot <UEFI boot.img> < /dev/null` 从内存临时启动，**未执行 `fastboot flash`、`erase`、`--set-active` 或 GPT 修改**；设备自动重启后 `adb.exe devices` 仍显示 `HA25G8YB device`，Android 回到 `slot_a`。
2. **UEFI 起机与 live FDT 输出**：
   - 第 696 行：`LIVEFDT: x0=...B73BF000 ... totalsize=102369`（原始串口有误码）。
   - 第 698 行：`LIVEFDT mem memory ac=2 ... len=240`（`/memory` 节点可读）。
   - 第 700–726 行：多处 `/memory` 区间，含非零 `reg`（例如 `mem[7]`、`mem[10]`、`mem[11]`、`mem[13]` 等行）。
   - 第 807 行：`LIVEFDT rsv ...a2000000...` 及 `0x...A2000000 + 0x...400000`，对应 `ramoops@0xA2000000` 保留区。
   - 这是阶段 1.3 “读到非零 live `/memory/reg`” 的直接实机证据，但**不是 XNU 证据**。
3. **initrd 块设备建立（UEFI 阶段）**：
   - 第 980 行：`UniXNURamDiskDxe.efi` 驱动加载。
   - 第 987 行：`...RAMDISK: device tree at 0xB73BF000, ... bytes`。
   - 第 989 行：`...RAMDISK: initrd 0xB75C...-0xB7F... rounded to 0xA3E800 bytes`。
   - 第 996 行：`...RAMDISK: initrd block device 0xB75C0000 size 0xA3E800 Success`。
   - 该设备是 UEFI 阶段 `UniXNURamDiskDxe` 发布的 initrd 块设备；当前临时启动镜像本身 `ramdisk_size = 0`，日志未出现 `UNXNFAT1` 或内核载荷读取。
4. **DarwinBoot 仅“驱动加载”，未见执行**：
   - 第 1017 行：`Loading driver at ... EntryPoint=... DarwinBoot.efi`。
   - 全文再无 `DARWINBOOT:` 运行日志、`kernel.macho`、`boot_args`、`mach_kernel` 或 XNU 输出。
5. **BDS 与 UniXNU 菜单走到 `exit`**：
   - 第 1138 行：`[Bds] Entry ...`；第 1855 行：`ResetSystemRuntimeDxe.efi` 注册。
   - 第 2683 行：`[Bds] Booting UniXNU`；第 2688 行：`... UNXNU.efi` 加载。
   - 第 2695 行：`UNIXNU: UniXNU 0.1.0 starting as firmware boot option`。
   - 第 2701 行：`UNIXNU: config: no boot entry found`。
   - 2703 行：`UNIXNU: config: ... using built-in configuration`。
   - 2709 行：`UNIXNU: menu: shown 4 entries, default 0 (exit)`。
   - 2713 行：`UNIXNU: menu: pressed, booting default 0`。
   - 2714 行：`UNIXNU: boot: entry 'exit' (Return to firmware)`；2716 行：`UNIXNU: action: exit`。
   - 2718–2719 行：镜像启动失败/`Aborted` 记录；`exit` 返回固件而非启动内核。
6. **失败回收路径（UEFI → 冷复位 → Android）**：
   - 第 2894 行：`[Bds] Unable to boot!`。
   - 第 2932 行：`TB321FU: PlatformBootManagerUnableToBoot -> EfiResetCold`。
   - 第 2934 行：`DXE ResetSystem: ResetType Cold, CallDepth = 1`。
   - 冷复位后自动回到原厂 Android；这是当前已实测的**失败回收路径**（UEFI ramoops + 冷复位），尚未涉及 XNU panic 回收。
7. **全量负面检索结果（当前日志）**：
   - `kernel.macho` = 0、`boot_args` = 0、`mach_kernel` = 0、`UNXNFAT1` = 0、`kprintf` = 0、`panic` = 0。
   - `DarwinBoot` 仅 1 次（第 1017 行驱动加载）。
   - 结论：**当前仅证实到 UEFI/UniXNU 菜单与失败冷复位，未证实 DarwinBoot 执行、内核装载或 XNU 早期初始化。**

### 1.4 当前设备状态核对（只读）

- `adb.exe devices`：`HA25G8YB device`。
- `ro.product.model=TB321FU`；`ro.build.display.id=TB321FU_CN_OPEN_USER_Q00002.0_W_ZUXOS_1.5.10.184_ST_260208`；`ro.boot.slot_suffix=_a`；`uid=2000(shell)`，未 Root。
- 核对期间未执行任何 Fastboot 写入命令。

---

## 2. CDC 身份校正（必须标注为待确认）

- **候选值（不是 TB321FU 已验证事实）**：
  - `VID 0x1209 / PID 0x0001`；
  - 序列号 `TB710FUCDC001`。
- **来源**：`upstream/UniXNU-tb710fu/docs/USB_CDC_PORT.md` 与 TB710FU 参考实现 `CdcXnu.c` 的开发常量；本仓 `port/tb321fu/package/Tb710fuUsbCdc/CdcXnu.c` 原样沿用，**尚未在 TB321FU 上实测确认**。
- **当前实测状态**：Windows 仅枚举到 `QDLoader 9008 (COM10)` 与蓝牙 `COM3/4`；`scripts/capture_cdc.ps1 -ListOnly` 未发现候选 CDC 端口；Windows `usbser.inf` 是否适用取决于实际接口类/端点，均未验证。
- **已做的标注校正**：
  - `scripts/capture_cdc.ps1` 的注释与元数据已将 `1209:0001` 标为候选，新增 `identity_status=candidate_unverified_on_TB321FU`、`serial_candidate=TB710FUCDC001`，并写入所选端口实际 PnP `actual_port_vid/pid/instance`；找不到候选端口时提示先用 `-ListOnly` 并显式 `-Port`，不再把 1209:0001 当作已知事实。
  - `scripts/usb_cdc_1209_0001.inf` 文件头与显示名称明确标注 `candidate`，要求安装前先在设备管理器核对 TB321FU 的真实 VID/PID。

---

## 3. 为什么当前还没有进入 XNU 早期（基于日志与产物）

1. **临时启动镜像没有内核载荷**：`port/tb321fu/tools/ci_firmware.py` 构建 UEFI boot image 时固定 `--ramdisk none`，v4 镜像仅含未压缩 BootShim+FD；两份已实测镜像均为 `ramdisk_size=0`，无 `UNXNFAT1`，也不携带 `kernel.macho` / `data.dbr`。
2. **UniXNU 没有可用启动项**：日志显示 `config: no boot entry found`，回退到 built-in configuration，菜单 4 项默认项为 `exit`；选择 `exit` 即“Return to firmware”，不会进入 DarwinBoot/XNU。
3. **DarwinBoot 仅被 DXE 作为驱动加载**：没有可交给它的内核/`boot_args`/ADT 载荷，日志中无其执行与交接记录；`port/tb321fu/firmware/patches/0002-darwinboot-lzma-kernel.patch` 也明确注明 “host-reviewed source only. No device has booted this path.”。
4. **BDS 无其他可引导项后走失败回收**：`[Bds] Unable to boot!` → `PlatformBootManagerUnableToBoot -> EfiResetCold`，于是热重启回 Android，链路在 UEFI 阶段闭环，未到达 XNU。

---

## 4. 下一步：不刷写前提下的零刷写测试方案与日志捕获

### 4.1 硬约束（必须全部遵守）

- **禁止**：`fastboot flash ...`（含 `boot`/`boot_b`/`vendor_boot_b`/`vbmeta_b`/`userdata`/`recovery_b`）、`fastboot erase ...`、`fastboot --set-active=...`、任何 GPT 修改、`scripts/flash_stage2.sh --apply`。
- **允许**：只读 `fastboot getvar`、`fastboot boot <img>`（内存临时启动）、`adb` 只读采集、PC 侧离线打包/校验。
- 每次操作前记录 `fastboot.exe getvar current-slot` 应为 `a`；结束后确认 `adb devices` 在线且仍在原厂 Android。
- 不在断电状态下继续；ramoops 只在热复位后有效，抓取日志前不要手动断电。

### 4.2 第一步：验证 `fastboot boot` 能否临时携带 payload（主机侧准备 + 只读实机测试）

> 这是待验证假设，不是已成立事实：需确认 ABL 在 `fastboot boot` 路径下是否把 boot image 的 ramdisk 作为 initrd 传给 UEFI（供 `UniXNURamDiskDxe` 枚举 `UNXNFAT1`）。

1. **核对当前临时镜像结构**（只读，PC 侧）：
   - 复用 `port/tb321fu/tools/ci_firmware.py` / 现有 v4 打包逻辑，确认 boot image 的 `ramdisk_size` 字段与是否含 `UNXNFAT1`；现有实测镜像已知为 0。
2. **准备候选临时 boot 镜像（不刷入）**：
   - 方案 A（优先验证）：将 `stage1-gop-safe` 的 payload FAT（`unixnu.toml`、LZMA `kernel.macho`、`kernel.macho.adt`、`data.dbr`）作为 ramdisk 与 UEFI 一起打入**临时 boot image**；注意 `vendor_boot_b` 为 100,663,296 B（96 MiB），ABL 临时启动缓冲/大小限制需先离线核对，避免再次触发 `Bad Buffer Size`。
   - 方案 B（若 A 被 ABL 拒绝或 UEFI 不识别）：仅先制作**最小化诊断 payload**（含标识文件与 `unixnu.toml`，不带大内核）验证 `UniXNURamDiskDxe` 是否能从 `fastboot boot` 的 ramdisk 建立块设备并让 UniXNU 看到启动项；该步骤仍只 `fastboot boot`，不写分区。
   - 若临时 boot image 无法携带 payload，必须停下评估其他**非写入**方案，不得为了验证而改为刷写 `boot_b`/`vendor_boot_b`（除非用户重新明确授权阶段 2 写入）。
3. **实机只读测试顺序**：
   - 先在 Windows 侧启动日志捕获（见 4.4）；
   - `fastboot.exe boot <candidate-boot.img> < /dev/null`；
   - 观察日志是否出现：`UNIXNURAMDISK: initrd block device ... Success` → `UNIXNU: boot: entry ...`（不再是 `exit`）→ `DARWINBOOT:` 执行标记；若仍为 `no boot entry found` / `exit`，记录为负面结果并停止该变体。
4. **验收门槛**：出现 UEFI 对 payload 的读取证据 + UniXNU 选中真实启动项 + DarwinBoot 执行日志，才进入下一步；若没有，不得宣称“接近 XNU”。

### 4.3 第二步：补齐 XNU 入口 / 早期初始化 / 失败回收日志标记（代码级，尚未实机验证）

> 当前实机日志不含任何 XNU 标记；下表区分“已有标记”与“建议新增/核对标记”，新增项需在主机侧完成编译与静态校验后再用于零刷写测试，不得写成已实测。

| 阶段 | 目标日志标识（建议前缀/内容） | 代码落点 | 当前状态 |
| --- | --- | --- | --- |
| UEFI / payload | `UNIXNURAMDISK: ... Success`；`UNIXNU: boot: entry '<name>'` | `UniXNURamDiskDxe` / UniXNU 菜单与 `boot` 分支 | 已有部分日志格式（见 1.3 第 3–5 项）；真实 payload 启动项待验证 |
| DarwinBoot 入口与装载 | `DARWINBOOT: enter`、`DARWINBOOT: LZMA kernel ...`、`DARWINBOOT: boot_args=0x... entry=0x...`、`DARWINBOOT: handoff` | `port/tb321fu/firmware/patches/0002-darwinboot-lzma-kernel.patch`、`0004-darwinboot-handoff-stages.patch`（`DarwinEnter`） | 仅源码/LZMA 日志补丁；无实机执行证据 |
| XNU 入口 | `XNU: entry`、`XNU: early init start`、`XNU: PE_init ...` | XNU 早期入口（`start` / arm 初始化路径）及/或编译期入口补丁 | 尚未添加实机日志证据 |
| XNU 早期初始化 | `XNU: bsd_init`、`CDC: start`（`tb710fu_cdc_start()` 内）、`XNU: vfsinit` | `bsd/kern/bsd_init.c`（现有 `0007-tb710fu-cdc-start.patch` 在 `vfsinit()` 前调用 `tb710fu_cdc_start()`）与 `CdcXnu.c` | 补丁已存在，但尚未在 TB321FU 实机执行；需在 CDC 启动处输出明确标记 |
| XNU 失败回收 | `XNU: PANIC: <message>`、`CDC: panic drain`（环形缓冲落盘/串口） | `CdcKernelTap` / `CdcXnu.c` panic 路径（`panic_spin_shmcon`、`panic_spin_forever`、`kdp_machine_reboot_type` drain 逻辑） | 源码存在相关路径；需确认每条路径都会在复位前输出并 flush |
| UEFI 回收 | `TB321FU: PlatformBootManagerUnableToBoot -> EfiResetCold`、`DXE ResetSystem: ResetType Cold` | `Tb321fuRamoopsDxe` / `PlatformBootManager` / `ResetSystemRuntimeDxe` | **已实机验证**（1.3 第 6 项） |

实施要求：
- 所有标记走现有 UEFI `DEBUG`/串口与 XNU `kprintf`/CDC 环形缓冲，确保既能进 `console-ramoops-0`，也能在 C1 CDC 实时可见；
- 标记内容使用固定、可 grep 的前缀，且包含时间/阶段/返回状态，避免只靠屏幕颜色判断（`0004` 补丁已停止绘制 handoff 色条）；
- 先做主机侧编译/符号校验与 `--check`，不在未验证前执行任何分区写入。

### 4.4 日志捕获方法（按优先级）

#### 首选：C1 长边口 USB CDC 实时抓包（身份待确认）

```powershell
# 仅枚举确认实际端口（不把 1209:0001 当作已知 TB321FU 身份）
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '\\wsl$\Ubuntu-24.04\home\k\01-code\y700-macos\scripts\capture_cdc.ps1' -ListOnly

# 启动前开启后台抓包；若实际 VID/PID 不是候选值，用 -Port COMx 显式指定
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '\\wsl$\Ubuntu-24.04\home\k\01-code\y700-macos\scripts\capture_cdc.ps1' -Seconds 0 -Echo
```

- 输出：`logs/c1-cdc-<时间戳>.log` 与 `.meta.json`（现有脚本默认 DTR 置位、115200 8N1、原始字节落盘）。
- **必须先核对**实际枚举的 VID/PID/接口类/端点/序列号，候选 `1209:0001` 与 `TB710FUCDC001` 仅作参考；若设备枚举为其他标识，按 `scripts/usb_cdc_1209_0001.inf` 头注释修改候选绑定或直接在设备管理器确认驱动状态。
- 在 `fastboot boot` 前启动脚本，确保捕获 UEFI/DarwinBoot/XNU 最早输出。

#### 次选：热复位后 Android 侧只读回收

```sh
# 交叉核对 UEFI 日志（dropbox）
adb.exe shell dumpsys dropbox SYSTEM_LAST_KMSG --print > logs/last-kmsg-$(date +%Y%m%d-%H%M%S).txt

# 原始 ramoops（若 shell 可读；不可读则不要强行提权或清 data）
adb.exe shell cat /sys/fs/pstore/console-ramoops-0 > logs/console-ramoops-0-$(date +%Y%m%d-%H%M%S).txt
```

- 仅适用于**热复位**后、未断电且未发生覆盖的情况；比 CDC 实时抓包缺少 XNU 早期交互细节。
- 回收后立即记录文件大小与 SHA-256（`sha256sum`），并对 `XNU:` / `DARWINBOOT:` / `kernel.macho` / `boot_args` 做命中检索。

#### 兜底：备槽 `recovery_b` + TWRP 离线拉取（仅阶段 2 已获准写入后使用，当前不执行）

- `scripts/capture_ramoops_recovery_b.sh` 仅做干跑前置检查时安全；`--apply` 会刷 `recovery_b` 并恢复原厂，**不属于当前零刷写路径**，在未获用户明确授权阶段 2 写入前禁止执行。
- 其前置条件：当前槽位 `b`、Bootloader 已解锁、`vbmeta_b` 已禁用校验；脚本确保不擦 `userdata`、不切槽、不改 GPT。

### 4.5 明确禁止的旧方案

- **禁止 `fastboot erase userdata` 捞日志**：清空 `userdata` 后 ADB 默认关闭且无授权，格式化带来的额外重启会覆盖 `console-ramoops-0`，且每次重试需重刷约 17.5 GB 根镜像。
- **禁止**为“取得日志”而写入任何分区、切换活动槽位或改写 GPT。
- **禁止**将 TB710FU 的运行结果当作 TB321FU 已验证证据。

---

## 5. 下一轮测试的验收清单（建议）

- [ ] `fastboot.exe getvar current-slot` 为 `a`；全程未执行任何 `flash`/`erase`/`--set-active`。
- [ ] 临时 boot 镜像（如可行）由 `fastboot boot` 内存启动，原厂 Android 可自动/手动恢复。
- [ ] 日志中出现 `UNIXNURAMDISK` 成功建立含 payload 的块设备，并出现真实启动项（非 `exit`）。
- [ ] 日志中出现 `DARWINBOOT:` 执行与交接标记。
- [ ] 日志中出现 XNU 入口、早期初始化（含 CDC 启动）标记；若失败，则出现 panic/回收标记并能在复位前落盘。
- [ ] 每份新日志保留路径、大小、SHA-256，并在 `HANDOFF.md` / `docs/RECOVERY.md` 更新结论；未出现标记时如实记录负面结果。
