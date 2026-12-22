# T5 后续评估：XNU 早期日志落点与内存窗口约束

- **日期**：2026-12-22
- **状态**：PASS（只读/主机侧源码评估；不修改固件或内核源码、不执行设备命令）
- **基线**：`1bc9bf19d3beb0097741d882dde7972821948d3c`（`main`，已含 T1–T5 与 T6 前置修复）
- **范围**：延续 `docs/T5_XNU_LOG_PRESERVATION_PLAN.md` §5 的核心缺口——为未来 `default="xnu"` 评估 XNU entry/early-init 的可复核日志落点；本报告不实施补丁、不运行设备测试。

## 1. 新增结论（先看这里）

1. **T5 原有缺口“XNU 是否消费 `darwinboot-memory-excluded`”已有源码证据**：TB321FU 的 prelink 补丁列表明确包含
   `upstream/UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/window-memory-excluded-ranges.patch`
   （   `inputs/ci/prelink-50815881824/xnu-patches.list` 第 98 行）。该补丁在 `arm_vm_init.c` 读取
   `/chosen/darwinboot-memory-excluded`，把区间裁剪到 `[gPhysBase, gPhysBase + mem_size]` 内，将对应页从
   空闲链表/线性页数组中排除，并在物理 aperture 映射中留洞。因此**若 `0xA2000000` 位于 XNU 管理的 5 GiB span 内**，
   XNU 的正常分配与 physmap 不会覆盖它；**但该机制不能描述 span 之外的地址**。
2. **当前保守 5 GiB 窗口预计不包含 `0xA2000000`**：按 `MemoryMapLib.c` 当前描述符，最高 bank 有一段连续
   `RAM_High = 0x8C0000000 + 0x140000000`（5 GiB `Conv`），远大于低 bank 的碎片化空闲区。DarwinBoot
   `DarwinWindowStart()` 按“窗口内 usable 字节最多”选窗，且候选起点带 `Kernel.Base & (2 MiB - 1) = 0x4000`
   偏移（`kernel.macho` 的 `Kernel.Base=0xfffffff007004000`），**预计窗口约为 `0x8C0004000..0xA00004000`**。
   `0xA2000000` 位于该 span 起点以下约 **32.47 GiB**，既不在 `[gPhysBase, gPhysBase+mem_size)` 内
   （`arm_vm_excluded_init` 会把低于 `gPhysBase` 的项裁掉），也不能通过 XNU 的 `phystokv` 物理 aperture 访问。
   该窗口位置是主机侧由静态内存表推导的**预测**，必须等 `default="xnu"` 时用 `DARWINBOOT: ARM64 va=... pa=...`
   实机日志确认；但现有证据不足以假定 `0xA2000000` 可被 XNU 直接写入。
3. **XNU 自身最早没有日志输出**：`start_first_cpu` 只按 `boot_args.physBase/memSize` 建立 bootstrap 映射并随后开启 MMU
   （`osfmk/arm64/start.s:462-760`）；`arm_init` 依次调用 `PE_init_platform`、`arm_vm_init`，**首次
   `kprintf("kprintf initialized")` 在 `arm_vm_init` 返回且 `serial_init()` 之后**
   （`osfmk/arm/arm_init.c:572,585-587`）。因此现有 console/kprintf、CDC tap 或任何普通 XNU 日志都只能从
   `arm_vm_init` 之后开始，**不能证明 `br x1` 的 XNU entry 或 `arm_vm_init` 内部阶段**；需要显式的早期 marker 路径。
4. **结论维持 BLOCKED（针对 XNU entry/early-init 证据链）**：仍没有一个已实现、已验证可回收的 XNU 早期日志通道。
   首选评估方向是“**XNU 显式映射到现有 `0xA2000000` ramoops，并在 entry/最早期写入 marker**”，其次是
   “span 内保留区 + 额外 UEFI/恢复读取器”；CDC 提前启动和 framebuffer 都不能作为主通道。

## 2. 源码与配置依据

### 2.1 内存窗口与排除机制

| 依据 | 事实 | 对日志落点的含义 |
|---|---|---|
| `port/tb321fu/firmware/overlay/.../MemoryMapLib.c:29` | `Ramoops_Linux = 0xA2000000 + 0x00400000`，`Reserv` / `UNCACHED_UNBUFFERED_XN` | Android pstore 使用的固定 ramoops 区域；UEFI 映射为 reserved/uncached |
| `MemoryMapLib.c:59-61` | `RAM_Mid0 0x880000000 + 0x2FB00000`、`RAM_Mid1 0x8B0000000 + 0x09F00000`、`RAM_High 0x8C0000000 + 0x140000000`（均为 `Conv`） | 高 bank 5 GiB 连续空闲区；低 bank 碎片化 |
| `Docs/T4...` / `DarwinBoot.c` `DarwinWindowStart()`、`DarwinWindowUsable()`、`DarwinWindowExclusions()` | 只统计 `EfiConventionalMemory`/`EfiLoaderCode`/`EfiLoaderData` 为 usable；按窗口内 usable 总数选窗；`darwinboot-memory-excluded` 预填 64×16 B 零表，`DescribeWindow()` 在 `ExitBootServices` 前按最终 map 覆盖 | `Ramoops_Linux` 若在 span 内会被列为 excluded；但窗口本身由最大 usable 决定，很可能落在高 bank |
| `window-memory-excluded-ranges.patch`（TB321FU prelink 已含） | `arm_vm_excluded_init()` 从 ADT 读取 excluded 表，限制 `base/end` 到 `[gPhysBase, span_end]`，排序合并；`pmap_startup` 将排除页标记为非 memory、从空闲链表排除；`arm_vm_physmap_slide` 对区间留未映射洞 | ① 排除区不会被 XNU 清零/分配；② span 外地址无法表达，`phystokv` 不可用；③ 要用它写日志必须显式映射 |
| `port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch` | UEFI `FrameBufferSerialPortLib::SerialPortWrite` 在 `0xA2000000+12` 追加 DBGC/persistent_ram 环，容量 `0x200000-12` | `0xA2000000` 现有头部/环格式只由 UEFI 写入；Android 通过 `console-ramoops-0` 读取 |

> 窗口算术（主机侧推导，未上机）：`Kernel.Base=0xfffffff007004000` → `Base & 0x1FFFFF = 0x4000`。
> 高 bank 候选起点 `0x8C0000000` 对齐后为 `0x8C0004000`，5 GiB span 约到 `0xA00004000`；
> 与 `0xA2000000` 距离 `0x81E004000` ≈ 32.4688 GiB（`0xA2000000` 在 `gPhysBase` 之下）。
> 若实机 UEFI 最终 memory map 出现不同，需以 `DARWINBOOT: ARM64 va=... pa=...` 和
> `DARWINBOOT: excluded ...` 日志复核。

### 2.2 XNU 启动时序

| 阶段 | 源码位置 | 发生的映射 / 输出 | 能否承载 entry/early 证据 |
|---|---|---|---|
| `start_first_cpu` | `osfmk/arm64/start.s:462-627` | 读取 `boot_args` 的 `virtBase/physBase/memSize`；仅对 `[physBase, physBase+memSize)` 建立 V=P 与 KVA bootstrap 表；此时 MMU 仍关，随后 `common_start` 设置 `SCTLR_EL1` 开启 MMU | MMU 关闭时理论上可直接写固定物理地址，但无 C/格式化，且需额外映射/缓存维护；这是唯一能在 `br x1` 后立刻放 marker 的位置 |
| `arm_init` 前段 | `osfmk/arm/arm_init.c:349-572` | `PE_init_platform`、timebase 等；随后 `arm_vm_init(xmaxmem,args)` | MMU 已开但只有 span bootstrap 映射；`0xA2000000` 若在 span 外此时不可访问 |
| `arm_vm_init` 返回后 | `osfmk/arm/arm_init.c:572-587` | `serial_init()`、`kernel_startup_initialize_upto(STARTUP_SUB_KPRINTF)`、`kprintf("kprintf initialized")` | 当前第一个正常 XNU 日志点；若此前没有显式 marker，无法证明 entry/arm_vm_init 内部 |
| `PE_init_kprintf` / `serial_init` | `pexpert/arm/pe_kprintf.c:46-72`、`pexpert/arm/pe_serial.c`（`serial_init`） | `PE_kputc` 选择 `serial_putc_crlf` 或 `console_write_unbuffered`；是否真有串口设备取决于 ADT/串口发现 | `serial=3` 只是 boot-arg；TB321FU 串口硬件/ADT 未验证；即便输出，也不会自动写入 `0xA2000000` |
| `kernel_startup_bootstrap`/`bsd_init` | `osfmk/kern/startup.c:520+`、`bsd/kern/bsd_init.c` | BootProgress 仅在 `CONFIG_XNU_BOOT_PROGRESS=y` 时启用（`port/tb321fu/configs/tb321fu_macos_defconfig:23` 为 `n`）；CDC worker 在 `bsd_init` 里 `tb710fu_cdc_start()` 才启动 | 不能覆盖 XNU entry/early；CDC 64 KiB tap ring 仅静态链接，无 live-log 通道 |

### 2.3 相关板级配置现状

- `port/tb321fu/configs/tb321fu_macos_defconfig`：
  - `CONFIG_XNU_BOOT_PROGRESS=n`；
  - `CONFIG_XNU_EXTRA_CFLAGS` 含 `-DXNU_TB710FU_CDC=1`，CDC tap/传输已链接；
  - prelink 报告 `usb_cdc_transport_linked=true`，但 `live_log_linked=false`、`cdc_enumeration_verified=false`、`runtime_qualified=false`。
- `port/tb321fu/patches/xnu/core/0005-tb710fu-cdc-kernel-log-tap.patch`：只把 console/kprintf 字节写入 XNU 内核内的 64 KiB 静态环；**没有对 ramoops/0xA2000000 的写入**。
- `port/tb321fu/patches/xnu/core/0007-tb710fu-cdc-start.patch`：在 `bsd_init` 的 `vfsinit()` 之前调用 `tb710fu_cdc_start()`；worker 依赖 `kernel_thread_start_priority`、时钟/thread/IOKit 等，无法直接前移到 `start_first_cpu`/`arm_init`。

### 2.4 额外发现（本次只读，不在本任务修改）

- 当前 `inputs/vendor_boot_b/stage1-gop-safe-packed/kernel.macho.adt` 的 `/chosen`：
  - `dram-base = 0x80000000`；
  - `dram-size = 0xC000000000`（768 GiB），而目标硬件为 12 GiB（合理值应为 12 GiB 级别，如 `0x300000000`）；
  - `darwinboot-memory-size = 0x140000000`（5 GiB）。
  该 `dram-size` 来自 `scripts/build_vendor_boot_b.py:383` 的 `minimal_dtb(0x80000000, 0xC000000000, 24000000)`。它可能使 XNU `is_dram_addr()`/`pmap_map_bd()` 的 DRAM 边界检查过宽，**在依赖 `ml_io_map`/`pmap_map` 显式映射前必须先核对**；这也说明不能仅靠 `dram-size` 证明目标地址真实存在。

## 3. 落点方案评估

| 方案 | 物理位置 / 机制 | 自动回收路径 | 主机/源码可行性 | 主要风险与结论 |
|---|---|---|---|---|
| **A. XNU 直接写现有 `0xA2000000` ramoops**（推荐方向，尚未实现） | 复用 Android pstore 的 `0xA2000000` 4 MiB 区域/现有 DBGC 环；XNU entry 处用 MMU-off 物理写或 bootstrap 表显式映射固定页，之后用独立 kernel VA 映射追加（`ml_io_map`/自建 PTE） | 现有 `scripts/capture_pstore_after_boot.sh` + Android `/sys/fs/pstore/console-ramoops-0`；无需新分区/刷写 | **中**：需新增 XNU 早期 patch（entry 汇编/C hook + 映射 + 环写）；`0xA2000000` 预计在 span 外，必须实测/主机验证显式映射路径；不能使用 `phystokv` | 最大优势是兼容现有 T1 回收；难点是早期映射、缓存/屏障、保持 UEFI 头部和环原子性；需先在主机侧做常量/环格式/失败路径测试 |
| **B. span 内专用保留区（如高 bank 顶部 256 KiB）+ UEFI 预留** | 在 `RAM_High` 中拆出 `EfiReservedMemoryType` 区域（位置随预期 span，如 `0x9FFE00000` 附近），DarwinBoot 自动列入 `darwinboot-memory-excluded`，XNU 用 `ml_io_map` 映射 | **无直接 Android 读取路径**；需额外零写入 `fastboot boot` 的 UEFI 收集镜像或未来 TWRP/`recovery_b`（当前禁止），或 XNU 再拷贝到 `0xA2000000` | 中高：需改 `MemoryMapLib`/`check-board`、窗口位置依赖保守 map、恢复工具链复杂 | 不作为最小方案；若不额外映射/拷贝到 pstore，无法自动回收；固定地址与 12 GiB 完整 live FDT 尚未校准 |
| **C. CDC 提前启动 / 扩大 tap** | 现有 `CdcKernelTap` 64 KiB 静态环；worker 在 `bsd_init` 才 `kernel_thread_start_priority` | Windows `capture_cdc.ps1`（候选 VID/PID `1209:0001` 未在 TB321FU 枚举） | 低：把线程/时钟/IOKit 启动前移到 entry 风险大；硬件身份、DWC3/PHY/SMMU 未验证；`live_log_linked=false`；panic 路径受 `debug=0x14e` 影响 | 只能作为并行候选，不能作为 XNU entry 的主通道或唯一证据 |
| **D. BootProgress framebuffer 文本** | `CONFIG_XNU_BOOT_PROGRESS=n`（未链接 BootProgress archive） | 人工拍照/屏幕读取 | 低：需额外 archive/构建门禁；机器不可读 | 只能作旁证，不能满足可复核原始日志要求 |
| **E. UEFI `Tb321fuRamoopsDxe`（`0xAC300000`）** | DXE 入口一次性快照，仅 QR/UniXNU Tools 读取 | 人工 QR | 不适用：不包含 DarwinBoot/XNU 后输出，DXE 入口后不再更新 | 排除 |
| **F. Android `SYSTEM_LAST_KMSG` / dropbox** | Android 内核日志 | `dumpsys` | 不适用：既有日志不含 UEFI/DarwinBoot 行，且非 UEFI ramoops | 排除 |

### 方案 A 需要的最小实现/验证边界（后续独立任务，不在本任务实施）

1. **Entry marker**：在 `start_first_cpu`（MMU 关闭）或等效最早点写入固定的 XNU-entry 记录；必须可区分 UEFI/DarwinBoot 与 XNU 自身输出，不能依赖 C 运行库/`kprintf`；若直接写 `0xA2000000`，需严格保持既有 DBGC 头并处理缓存/内存屏障。
2. **Post-`arm_vm_init` 映射与日志**：在 `PE_init_kprintf`/`kprintf` 路径前建立 `0xA2000000` 的显式 uncached 映射（需先确认 `ml_io_map`/`pmap_map_bd` 在当前 `dram-size` 元数据与 XNU_MONITOR/DT config 下可用），以有界、可回绕的单写者环追加；保留 UEFI 已有内容，不能清零头部；若容量不足应明确记录截断/回绕状态。
3. **主机侧测试**：对 ring 头部保持、回绕、越界、并发/重入、映射常量与失败路径做主机断言；必要时在 QEMU/模拟环境验证 entry marker 位置；不接触设备。
4. **设备前门槛**：先取得一次 `default="xnu"` 的 `DARWINBOOT: ARM64 va=... pa=...` 日志或主机可证明的窗口地址，确认 `0xA2000000` 与 span/映射关系；确认 ADT `dram-size` 等元数据；之后仍需用户单独批准 T7 零写入测试，不能自动执行。

## 4. 结论与下一步

- **T5 结论（更新）**：XNU 已证实消费 `darwinboot-memory-excluded`，但当前 5 GiB 窗口预计位于高 bank，`0xA2000000` 位于 span 之外约 32.47 GiB；因此“仅把 `0xA2000000` 当作 excluded 保留区”不足以让 XNU 写入，也不存在已验证的 XNU 早期日志通道。**完整 XNU entry/early-init 证据链仍 BLOCKED**。
- **建议唯一下一步**：作为独立主机侧任务设计和实现“XNU 早期 entry marker + 显式映射的 `0xA2000000` ramoops 写入”最小补丁及主机测试；在此之前不执行 `default="xnu"` 设备测试，不刷新分区/切槽/GPT，不下载根镜像。
- **证据边界**：本报告只读；未修改内核/固件/启动参数/脚本，未运行 `adb`/`fastboot`，无设备操作。证据等级不提升（既有实机仍只有 `device-UEFI-verified`）。
