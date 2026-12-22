# TB321FU 实机验证证据链与零刷写 XNU 早期测试方案

> **编写时间**：2026-12-22  
> **适用设备**：Lenovo Legion Y700 8 Gen 3（`TB321FU`，SM8650，12 GiB，CSOT `NT36523N`）  
> **当前结论（事实边界，2026-12-22 06:32Z 更新）**：**尚未证明已进入 XNU 早期**。阶段 2B 已获 TB321FU 零写入 `device-UEFI-verified` 证据：**UEFI 启动 → BootShim mailbox（`UNXNRDK1`/`0xAC400000`）→ 补丁 `0006` 新版 `UniXNURamDiskDxe` 解包 `UNXNFAT1` → FAT → `\EFI\UniXNU\unixnu.toml`（5 entries）→ UniXNU 真实启动项/菜单 → `default="reset"` 冷复位回原厂 Android 的 `slot_a`**。此前 UEFI-only 阶段（无内核 payload）的日志只到 `UniXNU` 内置 4 项菜单 `exit` → `[Bds] Unable to boot!` → `EfiResetCold`；该历史证据保留在 §1–§3，不再代表当前候选状态。所有结论仅来自 TB321FU 本机，不引用 TB710FU 结果作为已证据。
>
> **当前执行基线（2026-12-22，计划修订 commit 0c742c8）**：T0–T5 已完成，不再重复执行。T2 后 UEFI 已重建（Run 51007488053，SHA-256 `2e5afcbe…95d8`），PackedRAMDisk 前置修复已完成。后半程按 [docs/AGENT_EXECUTION_PLAN.md](./AGENT_EXECUTION_PLAN.md)：A1/A2/A3 并行，A2 PASS 后 B1/B2，最后 B3 最终候选。当前阻塞是 XNU early log sink、ADT DRAM 范围语义和 DarwinBoot LZMA parser 测试；不得直接上机。
>
> **2026-12-22 06:32Z 更新摘要（阶段 2B，零写入）**：根因是 CI 固定的 UniXNU `0c1bac3d…`（实际提交日期 2026-11-14）中 `UniXNURamDiskDxe` 无 mailbox/`UNXNFAT1` 解包支持（上游 2026-12-19 `400ef2f6…` 才引入）；新增本地补丁 `0006-unixnu-ramdisk-embedded-payload-mailbox.patch`（commit `68ef1ec`）回移该能力，UEFI CI run `50984400316` 成功（`tb321fu-uefi-lzma-boot.img` 3,153,920 B，SHA-256 `8c2c283a4a8cd6614af5e241883cb49e784314001fa71c416be783fbcebe7f47`）。阶段 2B 结果：
> - 探针 pstore（`logs/stage2c-probe-pstore-20261222T062615Z.raw`，81,393 B，SHA `17a23d35…c758`）：`using embedded payload mailbox 0xAC400000-0xAC401000`、`packed 4096 decoded 1048576 chunks 1`、`initrd block device 0xAC400000 ... Success`，随后 built-in 4 项菜单 `Exit` → `[Bds] Unable to boot!` → `EfiResetCold`。
> - hold pstore（`logs/stage2c-hold-pstore-20261222T063042Z.raw`，76,800 B，SHA `bab384a1…cf72`）：`using embedded payload mailbox 0xAC400000-0xAE80A000`、`packed 37789696 decoded 90177536 chunks 86`、`initrd block device ... size 0x240A000 Success`；UniXNU `FS: Open '\EFI\UniXNU\unixnu.toml' Success`、`config: 5 entries`、`menu: shown 5 entries, default 1 'Reset', timeout ~3000 ms` → `action: reset` → `DXE ResetSystem: ResetType Cold`，自动回 Android，`slot=_a`、`boot_completed=1`。
>
> 因此“嵌入式 payload 经 BootShim mailbox → UniXNURamDiskDxe 解包 → FAT → 真实 `unixnu.toml` → UniXNU 真实启动项”已获 TB321FU `device-UEFI-verified` 证据；**DarwinBoot 执行与 XNU 入口/早期仍待测试**（下一步为 `default="xnu"` 完整嵌入候选，见文末清单）。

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
| `inputs/ci/uefi-50984400316/tb321fu-uefi-lzma-boot.img` | 3,153,920 | `8c2c283a4a8cd6614af5e241883cb49e784314001fa71c416be783fbcebe7f47` | 阶段 2B 历史 UEFI：固定 UniXNU + 补丁 `0006`（T2 收紧前的 consumer），用于重建阶段 2B 嵌入候选；已被下一行 T2 后重建镜像取代 |
| `inputs/ci/uefi-51007488053/tb321fu-uefi-lzma-boot.img` | 3,153,920 | `2e5afcbe471ef29e0591cf2bd80f1973db150cedb9be4e7e5496babc4b5095d8` | **T2 收紧 `0006` 后重建的当前 UEFI 基线**（CI run `51007488053`，`SILICIUM_UEFI.fd` `61c27752…a8b2`；`check-patches` 与构建日志核对见 `docs/T6_PREREQ_UEFI_REBUILD.md`；尚未上机） |
| `inputs/candidates/tb321fu-boot-v4-embedded-payload-probe.img` | 3,158,016 | `c226080cdb17affca500e7877041d7cac0c3aae2768fdc0b36ea5c4be5c06ad6` | 阶段 2B 探针候选（1 MiB 全零 FAT；`embed-probe-manifest.json`，已零写入热启） |
| `inputs/candidates/tb321fu-boot-v4-embedded-payload-hold.img` | 40,943,616 | `0adf0f9c3874b56f40760ee472c28721cc88675b61beac38267eff0d221937ca` | 阶段 2B hold 候选（真实 payload FAT，`default="reset"`；`embed-hold-manifest.json`，已零写入热启） |

### 1.2 实机日志与哈希

| 日志 | 大小（字节） | SHA-256 | 用途 |
| --- | ---: | --- | --- |
| `logs/stage2c-probe-pstore-20261222T062615Z.raw` | 81,393 | `17a23d35fbf24bcb45578a1377b7f5b5e19f43e2488b1c7099537cd090b7c758` | **阶段 2B 探针 pstore**：`using embedded payload mailbox 0xAC400000-0xAC401000`、`packed 4096 decoded 1048576 chunks 1`、`initrd block device ... Success`；随后内置 4 项菜单 exit → `[Bds] Unable to boot!` → `EfiResetCold`（原始串口有位误码） |
| `logs/stage2c-hold-pstore-20261222T063042Z.raw` | 76,800 | `bab384a1c93f63e8ddc6916e39e7de6fe9c50adf1973f5160e53a3b4468dcf72` | **阶段 2B hold pstore**：`using embedded payload mailbox 0xAC400000-0xAE80A000`、`packed 37789696 decoded 90177536 chunks 86`、`\EFI\UniXNU\unixnu.toml` 打开成功、`config: 5 entries`、`default 1 'Reset'` → `action: reset` → `DXE ResetSystem: ResetType Cold` 回 Android |
| `logs/livefdt-pstore-20261221.txt` | 83,638 | `2fc2715e667dbaad753ea7e6f198cab788557068f49c6ab977059eb4c2b4774c` | 历史阶段 1 UEFI-only 原始日志；含 `LIVEFDT`，存在少量比特误码 |
| `logs/uefi-livefdt-last-kmsg-20261221.clean.txt` | 408,080 | `d7b0cf3a7f97020183a1044b0cec4f7957c0808dd1c97d255a0ed33533608b3b` | `dumpsys dropbox SYSTEM_LAST_KMSG --print` 交叉记录；不含 `LIVEFDT` / `DarwinBoot` 可读行 |
| `logs/uefi-lzma-last-kmsg-20261221.clean.txt` | 403,539 | `e829e7626dcbc5af879235d82815dcc1573fee481a33868878e3d1ce7b5a7510` | 前一轮 `--lzma` UEFI 热启记录；同样只到 UEFI/UniXNU 阶段 |

> 说明：`logs/livefdt-pstore-20261221.txt` 原始串口缓冲存在位翻转，行号按 LF 分段给出；下列关键行以“可读标记”方式引用，不把经过猜测补全的字符串当作原始逐字文本。

### 1.3 逐步证据链（历史阶段 1，行号均指 `logs/livefdt-pstore-20261221.txt`；该轮使用无嵌入 payload 的 UEFI-only 镜像）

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

- `adb.exe devices`：`HA25G8YB device`（2026-12-22 06:32Z 阶段 2B 测试后核对：`ro.boot.slot_suffix=_a`、`sys.boot_completed=1`、`uid=2000(shell)` 未 Root）。
- `ro.product.model=TB321FU`；`ro.build.display.id=TB321FU_CN_OPEN_USER_Q00002.0_W_ZUXOS_1.5.10.184_ST_260208`；`ro.boot.slot_suffix=_a`；`uid=2000(shell)`，未 Root。
- 阶段 2B 全部测试仅执行 `adb reboot bootloader`、`fastboot boot`（临时内存启动）与只读 ADB 查询/抓取；核对期间未执行任何 Fastboot 写入命令（`flash`/`erase`/`--set-active`/GPT 修改均为零）。

### 1.5 阶段 2B 新证据链（2026-12-22 06:27Z / 06:31Z，零写入）

1. **新固件与补丁**：`port/tb321fu/firmware/patches/0006-unixnu-ramdisk-embedded-payload-mailbox.patch`（commit `68ef1ec`）为固定版 `UniXNURamDiskDxe` 增加 mailbox 优先选择（`0xA70FF000`，magic `UNXNRDK1`）与 `UNXNFAT1` packed chunk 解压（`gEfiDecompressProtocolGuid`）；UEFI CI run `50984400316` 产物 `inputs/ci/uefi-50984400316/tb321fu-uefi-lzma-boot.img`（SHA-256 `8c2c283a…7f47`）。
2. **探针轮（06:26:15Z 发起，06:27:34Z 回 Android）**：`fastboot boot` 3,158,016 B 候选 → `pstore` 显示 `UNIXNURAMDISK: using embedded payload mailbox 0xAC400000-0xAC401000`、`packed 4096 decoded 1048576 chunks 1`、`initrd block device 0xAC400000 ... Success`；零 FAT 无法挂载，UniXNU 回退 built-in `4 entries` / `default 0 'Exit'` → `boot: entry 'Exit'` / `action: Exit` → `[Bds] Unable to boot!` → `TB321FU: PlatformBootManagerUnableToBoot -> EfiResetCold` → `DXE ResetSystem: ResetType Cold, CallDepth = 1`（日志 `logs/stage2c-probe-pstore-20261222T062615Z.raw`，SHA-256 `17a23d35…c758`）。
3. **hold 轮（06:30:42Z 发起，06:31:49Z 回 Android）**：`fastboot boot` 40,943,616 B 候选（真实 86 MiB FAT，`unixnu.toml default="reset"`）→ `pstore` 显示 `using embedded payload mailbox 0xAC400000-0xAE80A000`、`packed 37789696 decoded 90177536 chunks 86`、`initrd block device ... size 0x240A000 Success`（`LastBlock 0x2AFFF`）；FAT 正常挂载，`FS: Open '\EFI\UniXNU\unixnu.toml' Success`、`config: 5 entries`、`menu: shown 5 entries, default 1 'Reset', timeout ~3000 ms` → `menu: Timeout, booting default 1` → `boot: entry 'Reset'` → `UNIXNU: action: reset` → `DXE ResetSystem: ResetType Cold, CallDepth = 1`，自动重启回 Android（日志 `logs/stage2c-hold-pstore-20261222T063042Z.raw`，SHA-256 `bab384a1…cf72`）。
4. **边界**：以上两条为 `device-UEFI-verified`（payload 交接 + 真实启动项）；**无任何 `DarwinBoot` 执行标记、`kernel.macho`/`boot_args`/`ADT` 装载、XNU 入口或早期输出**。下一轮必须用新 UEFI `2e5afcbe…` 重建 `default="xnu"` 完整嵌入候选，并按 `docs/T5_XNU_LOG_SINK_EVALUATION.md` 先解决 XNU 早期日志落点（预计 `0xA2000000` 位于高 bank 5 GiB 窗口之外，需显式映射；见该文档）。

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

## 3. 为什么当前还没有进入 XNU 早期（区分历史与当前）

### 3.1 历史阶段（UEFI-only 镜像，阶段 1；已被阶段 2B 超越）
1. 旧 UEFI-only 镜像均为 `ramdisk_size=0`，不含 `UNXNFAT1`/内核 payload；`UniXNU` 只能回退 built-in 4 项菜单并选 `exit`，随后 `[Bds] Unable to boot!` → `TB321FU: PlatformBootManagerUnableToBoot -> EfiResetCold`。
2. 当时 `DarwinBoot.efi` 仅被 DXE 作为驱动加载，没有可交给它的内核/`boot_args`/ADT 载荷；`port/tb321fu/firmware/patches/0002-darwinboot-lzma-kernel.patch` 自注 “host-reviewed source only. No device has booted this path.”。

### 3.2 阶段 2B 已解决的部分
- 新增补丁 `0006-unixnu-ramdisk-embedded-payload-mailbox.patch`（commit `68ef1ec`）+ 新 UEFI `uefi-50984400316` + 嵌入候选后，`UniXNURamDiskDxe` 已能通过 BootShim mailbox 解包 `UNXNFAT1` 并发布 FAT 块设备；hold 变体成功读取 `\EFI\UniXNU\unixnu.toml`（`5 entries`）并进入 UniXNU 真实启动项，`default="reset"` 冷复位回 Android。实测见 §1.5。

### 3.3 当前仍未进入 XNU 的原因
1. **尚未测试 `default="xnu"` 完整嵌入候选**：`probe`（零 FAT）与 `hold`（`default="reset"`）只验证 payload 解包与启动项；包含 `kernel.macho`/ADT/data.dbr 的 `default="xnu"` 候选还需用新 UEFI 重建并做零写入 `fastboot boot`。
2. **DarwinBoot/XNU 仍无实机执行证据**：上述两轮日志中没有 `DarwinBoot` 执行/交接标记、`kernel.macho` 装载、`boot_args`、`mach_kernel`、`kprintf` 或 `panic`；`DarwinBoot.efi` 仅有驱动加载记录，DarwinBoot 补丁仍为 source/host-reviewed。
3. **日志回收风险尚未解决**：XNU 或 DarwinBoot 可能覆盖 `ramoops`/串口输出区域；当前 UEFI 日志链路依赖 `0xA2000000` ramoops + Android ADB 短窗口回收，需在跑 `default="xnu"` 前设计保护或并行采集方案；USB CDC 仍未在 TB321FU 实测。

---

## 4. 当前路线：先主机验证，再零写入实测（禁止刷写）

> **阶段 2B 进度（2026-12-22 06:32Z）**：§4.2 的“Payload 交接”与“UniXNU 启动项”两层已通过（新 UEFI + 补丁 `0006`；hold 变体读到 `unixnu.toml` 5 entries / default reset）；“DarwinBoot 执行”“XNU 入口”“XNU 早期”三层尚未测试/未证实。零分区写入门禁保持不变。

### 4.1 总体顺序与线程边界
1. **主线当前任务继续**：完成 DarwinBoot 能力审查、XNU 入口/早期日志标记检查、设备/USB 身份识别与日志覆盖检查。路线修订不要求中断正在进行的主线工作；但不得执行刷写、擦除、切槽或 GPT 修改。
2. **参考项目报告复核**：审查 `docs/REFERENCE_PROJECT_COMPARISON.md`，确认仓库 URL、commit、源码路径、证据等级、许可证和 TB321FU 适用边界。通用逻辑仅列为候选复用；板级参数必须由 TB321FU 自身证据确认。
3. **主机侧 payload 验证**：核对 boot image header、ramdisk size、payload FAT、`UNXNFAT1`、`unixnu.toml`、kernel/ADT/data.dbr 哈希、boot_args 与 ABL 临时启动缓冲上限。不得通过刷写绕过临时启动大小限制。
4. **零写入实机测试**：前述检查通过后，才使用 `fastboot boot <candidate.img>` 从内存启动；测试前后确认 `current-slot=a`。禁止 `fastboot flash`、`erase`、`--set-active`、GPT 修改和 `recovery_b` 写入。
5. **证据验收后再评估写入**：只有真实 payload 识别、真实启动项、DarwinBoot 执行和 XNU 入口/早期标记形成可追溯证据后，才提交阶段 2 写入方案重新审批。此前不下载 14.13 GB 根镜像，不运行 `flash_stage2.sh --apply`。

### 4.2 零写入测试的分层验收
| 层级 | 必须观察到的证据 | 失败处理 |
|---|---|---|
| Payload 交接 | UEFI 明确识别临时 boot image 携带的 payload/RamDisk，并读到预期标识与内容 | 记录镜像结构、大小和日志；停止该变体，不刷写分区 |
| UniXNU 启动项 | 配置中出现真实启动项，不再是 `no boot entry found` / `exit` | 回到主机侧检查 FAT、配置文件路径与格式 |
| DarwinBoot | `DARWINBOOT: enter`、kernel 读取/解压、ADT/boot_args 准备及 handoff 阶段标记 | 只报告已到达的最后阶段；不得把 DXE driver load 当作执行 |
| XNU 入口 | XNU 自身入口标记，能与 UEFI/DarwinBoot 输出区分 | 没有 XNU 自身标记就不能宣称进入 XNU |
| XNU 早期 | 至少一个明确的 XNU early-init checkpoint，含阶段名/返回状态；失败时尽可能记录 panic/复位信息 | 记录负面证据与缺失环节；不得跳到分区刷写方案 |

### 4.3 日志捕获策略
- **主通道**：沿用已验证的 UEFI ramoops → 热复位后 Android 只读回收；保留原始日志、大小和 SHA-256。原始 pstore 有位误码时，不得静默修复。阶段 2B 已用 `scripts/capture_pstore_after_boot.sh`（`adb reboot bootloader` → `fastboot boot` → ADB 上线瞬间 0.2 s 轮询抓取）成功取得 probe/hold 原始日志；注意 pstore 可见窗口极短（ADB 上线后数秒内可能回落为 65 B）。
- **针对下一步 `default="xnu"` 的风险**：XNU/DarwinBoot 可能覆盖 `0xA2000000` ramoops 或改变串口输出；在零写入测试前必须准备保护/并行通道（例如 CDC 若能在 TB321FU 枚举，或先验证 DarwinBoot 早期串口输出位置），不得等到日志被覆盖后再重试刷写。
- **并行通道**：USB CDC 仅在 TB321FU 实际枚举后验证 VID/PID、接口、端点、序列号和驱动绑定。`1209:0001` / `TB710FUCDC001` 只是参考候选值。
- **非门槛说明**：CDC 不是进入 DarwinBoot/XNU 的先决条件，也不能成为唯一日志路径。若 CDC 未枚举，记录未验证状态并使用 ramoops 继续可行的零写入验证。
- **禁止兜底**：当前不得运行 `scripts/capture_ramoops_recovery_b.sh --apply`，不得刷 `recovery_b`；不得 `erase userdata`；不得切槽或改 GPT。

### 4.4 每轮测试记录模板
- 测试编号、日期、操作者、设备型号与当前 slot；
- candidate image / payload / kernel / ADT 的路径、大小、SHA-256；
- 主机侧验证命令与结果；
- 实机命令（只允许 `fastboot boot`）及开始/结束状态；
- 原始日志路径、字节数、SHA-256；
- 最后一个明确成功的阶段、首个失败点、是否自动回到 Android；
- 结论等级：source-only / host-verified / device-UEFI-verified / device-DarwinBoot-verified / device-XNU-entry-verified / device-XNU-early-verified。

### 4.5 明确禁止的旧方案
- 旧版“根镜像校验通过后即可首刷”的条件性授权已被当前路线暂停；任何分区写入必须重新提交完整方案并获得用户明确确认。
- 禁止为验证 payload 或取得日志而刷 `boot_b`、`vendor_boot_b`、`vbmeta_b`、`userdata` 或 `recovery_b`。
- 禁止 `fastboot erase userdata`、`--set-active`、GPT 修改及任何触碰 `slot_a` 的操作。
- 禁止将参考设备的运行结果记为 TB321FU 证据。

## 5. 下一轮测试验收清单
- [ ] 主线源码/日志任务完成并有 commit/文件证据。
- [ ] `REFERENCE_PROJECT_COMPARISON.md` 复核完成，形成可复用/需改写/必须实测/暂缓清单。
- [x] 主机侧 payload、RamDisk、镜像 header、ABL 缓冲限制与哈希验证通过（`embed-probe-manifest.json` / `embed-hold-manifest.json`；mailbox/解包已实机验证）。
- [x] 零写入 `fastboot boot` 后 UEFI 能识别嵌入式 payload 并出现真实启动项（`using embedded payload mailbox`、`packed ... chunks 86`、`unixnu.toml` 加载、`5 entries`；零分区写入）。
- [ ] DarwinBoot 有执行阶段标记，而不只是驱动加载记录（下一步：用新 UEFI 重建 `default="xnu"` 完整嵌入候选并零写入热启）。
- [ ] XNU 自身入口和早期初始化标记可在原始日志中检索并复核。
- [x] 测试前后 current-slot 仍为 `a`，没有 flash/erase/切槽/GPT 写入（截至 2026-12-22 06:32Z，`slot=_a`、`boot_completed=1`）。
- [ ] 只有以上门槛通过后，才提交阶段 2 写入计划重新审批。