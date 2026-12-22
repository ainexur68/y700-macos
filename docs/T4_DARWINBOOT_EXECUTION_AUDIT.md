# T4 — DarwinBoot 执行链源码审计（只读）

> **状态**：PASS（源码审计 + 主机侧测试；无设备操作）。
> **任务范围**：`docs/AGENT_EXECUTION_PLAN.md` §3 T4。只读研究，不修改启动参数、不改代码、不运行设备命令。
> **基线**：起始 HEAD `57458fe3a5e7944f1336807c2c6b87fd84c1f500`。

## 0. 审计输入与 pinned 版本

| 对象 | 版本 / 哈希 | 来源 |
|---|---|---|
| UniXNU | `0c1bac3d51a3009dca1708b15a5198f4b43d057a` | `port/tb321fu/upstream.lock.json` `unixnu.commit`；本次临时克隆至 `/tmp/t4-unixnu` 审计（本地 `upstream/UniXNU` 工作树 HEAD 为 `f6d2ecb`，非锁定提交，未被用于本审计结论） |
| DarwinBoot | `5243c68ec332a227fe3680cd5da6d5a0e127035c` | `port/tb321fu/upstream.lock.json` `darwin_boot.commit`；本地 `upstream/UniXNU/drivers/DarwinBoot` 子模块未检出，本次临时克隆至 `/tmp/t4-darwinboot` |
| DarwinBoot 补丁 | `0002-darwinboot-lzma-kernel.patch`、`0004-darwinboot-handoff-stages.patch` | `port/tb321fu/firmware/patches/`；两者对 pinned `5243c68` 均 `git apply --check` 通过 |
| 当前候选 UEFI 基线 | `inputs/ci/uefi-50984400316/tb321fu-uefi-lzma-boot.img`，SHA-256 `8c2c283a4a8cd6614af5e241883cb49e784314001fa71c416be783fbcebe7f47` | 与 `.github/workflows/uefi.yml` 的 `--lzma` 变体构建步骤、`ci_firmware.py build --lzma`（应用 0002/0004）对应；未在本次重新解包 FD 验证模块字节 |
| 实际 payload TOML | `timeout = 3`、`default = "xnu"`，3 个 entry（`xnu` 为 0 号），`path = "Payloads/kernel.macho"`、`initrd = "Payloads/scratch-data.img"`、`args` 979 B | `inputs/candidates/payload.fat` 内 `EFI/UniXNU/unixnu.toml`（`mtype` 只读回读） |
| 实际 payload ADT | 17,308 B，SHA-256 `54ff9311605b310a0232cae451060b939ac24163c0ed6e31b04c2e43fa0c1680` | `inputs/vendor_boot_b/stage1-gop-safe/kernel.macho.adt`；payload 内同哈希 |

审计源文件哈希（SHA-256）：

- DarwinBoot.c（patched 0002+0004）：`4a24aea59a5ce30d8004f23ba9c7d6b1bb2cecdaf0f707dcbbca620768e79772`
- Entry.S（patched 0002+0004）：`10f9204fb8060173746272d95bd96ab862be25577c16a17b0f8969d6683d30e7`
- DarwinBoot.c（base `5243c68`）：`1d19ca1091962bd48b4154e3aae3d0ad80699f6c892a5a407dd3de0d62907fd9`
- Entry.S（base `5243c68`）：`5bf81da0389e2f6e691cc3d9e4ad125c1d4f3922fd32447d9a51f95a89753118`
- UniXNU `Boot.c`：`674f34b0ea51b7a077e79a130c8f85d41638160fbaf7238dd120fd888222b6d3`
- UniXNU `Main.c`：`2ef56f687d207b09a8fe1d67699f16581cb87166af8897b56d613d6458ec6290`
- UniXNU `UniXNULoader.h`：`4853991ceac062a2bd3d8d36d262d0cf09b1fe751c44813e267371cd93479cbb`

## 1. 结论摘要

1. **调用链是“UniXNU 菜单/启动项 → `UniXNUBootEntry` → `RunXnu` → `DarwinBoot!Boot` → `ExitBootServices` → `DarwinEnter` → `br x1`”**。DarwinBoot 不是被 UniXNU 以 EFI image `LoadImage/StartImage` 启动，而是作为 DXE 驱动在初始化时安装 `gUniXNULoaderProtocolGuid`（Revision `0x00020000`），UniXNU 通过协议调用其 `Boot` 回调。
2. **DarwinBoot 的 `Boot()` 只会在失败时返回**。成功路径在 `ExitBootServices` 后进入汇编 `DarwinEnter`，完成 cache/MMU/TLB 处理后 `br x1` 跳转到内核入口，之后无返回、无任何日志输出。
3. **`DARWINBOOT:` 标记能区分“驱动入口成功安装协议”与“驱动仅被加载”**：`DARWINBOOT: loader v2 installed EL%u`（DarwinBoot.c:1335）位于驱动入口 `DarwinBootEntry`；DXE Core 的 `Loading driver at ... EntryPoint=... DarwinBoot.efi` 只是调度前日志。**但没有任何 DarwinBoot 标记能证明内核交接已经发生**：`ExitBootServices` 后的 `DarwinEnter`/`br x1` 无日志；`0004` 又把视觉阶段条强制跳过（`x12=0`）。因此“XNU entry”只能由 XNU 自身输出证明。
4. **实际证明边界**：现有 TB321FU 设备日志没有确认的 `DARWINBOOT:` 运行标记（也没有 `entry`/`kernel`/XNU 输出）；仅见 DXE Core 的 `Loading driver ... DarwinBoot.efi` 调度行。结合 pstore 位误码，不能把该行升级为“DarwinBoot 驱动入口已执行”，更不能升级为 DarwinBoot 执行或 XNU 入口。仍为 `device-UEFI-verified`（payload/启动项层），S3/S4/S5 未达。
5. **T6/T7 之前必须先处理的主机侧配置缺口（源码推导，未上机）**：当前 payload 的 ADT 只声明 `/chosen/memory-map/RAMDisk`，未声明 `PackedRAMDisk`；而 `Payloads/scratch-data.img` 是 `DBRDISK1` 稀疏盘，逻辑大小 **120 GiB**（`0x1E00000000`，8 个 extent、实际 21,635,232 B）。按 pinned DarwinBoot 语义，`RAMDisk` 使 `KeepPacked = FALSE`，`Boot()` 会要求把 120 GiB 稠密展开进 5 GiB 窗口（ADT `darwinboot-memory-size = 0x140000000`），在 `AllocateSpan`/`used > window` 处以 `DARWINBOOT: boot refused` 失败，**不会到达 `DarwinEnter`/XNU**。详见 §5。

## 2. 源码调用链表

记号：`DB:` = DarwinBoot `5243c68` + 0002/0004 补丁后（`/tmp/t4-darwinboot`）；`UNI:` = UniXNU `0c1bac3d`（`/tmp/t4-unixnu`）；行号为本次审计副本行号。

| # | 阶段 | 函数 / 文件（行号） | 调用者 | 输入 | 输出 / 副作用 | 失败状态与标记 |
|---|---|---|---|---|---|---|
| 0 | DXE 调度 DarwinBoot 驱动 | EDK2 DXE Core（固件组件 `DB:DarwinBootPkg/Driver/DarwinBoot.inf`，MODULE_TYPE=`UEFI_DRIVER`） | DXE Core dispatch | FD 中 `DarwinBoot.efi` | 打印 `Loading driver at ... EntryPoint=... DarwinBoot.efi`（DXE Core DEBUG） | 仅表示调度开始；不能证明入口完成 |
| 1 | DarwinBoot 驱动入口 | `DarwinBootEntry` — `DB:DarwinBoot.c:1320-1338` | DXE Core | `ImageHandle`、`SystemTable` | 若已有 `gUniXNULoaderProtocolGuid` 返回 `EFI_ALREADY_STARTED`；取 `LoadedImage` 保存 `mImage`；安装 `gUniXNULoaderProtocolGuid`（`mLoader={0x20000, Boot}`）；设置 `Loaded->Unload`；打印 `DARWINBOOT: loader v2 installed EL%u`（行 1335，`Print`） | `LocateProtocol` 已存在/`HandleProtocol` 失败/安装失败 → 返回错误，无标记（或仅驱动加载行） |
| 2 | 固件启动 UniXNU 应用 | `UniXNUApplicationEntry` → `UniXNURun` — `UNI:package/UniXNUPkg/Application/UniXNU/UniXNU.c:20-49`、`Library/UniXNULib/Main.c:51-174` | BDS 按 `UniXNUDxe` 注册的 Boot#### 启动 `UniXNU.efi` | `Loaded->LoadOptions=="unixnu:firmware"` → Host=firmware；`ImageHandle` | 关 watchdog；`UniXNULogInit`；`UniXNUConnectAll`；`UniXNUConfigLoad`（`Main.c:87`，读 `\EFI\UniXNU\unixnu.toml`，由 `UNI:Config.c:1165` 把 `path`/`initrd` 解析为 `\EFI\UniXNU\...`）；打印 `UNIXNU: ...`；加载配置/注入驱动；`UniXNUMenuRun`；超时或默认选择后调用 `UniXNUBootEntry`（`Main.c:157`） | 配置加载失败 → 内置 fallback 菜单；默认项由 `timeout`/`default` 决定（实际 `timeout=3`、`default="xnu"`） |
| 3 | UniXNU 执行启动项 `xnu` | `UniXNUBootEntry` — `UNI:Boot.c:99-223` | `UniXNURun`（`Main.c:157`） | `Config`、`Entry`（`Entry->Type=UniXNUEntryXnu`，`Path=\EFI\UniXNU\Payloads\kernel.macho`，`Initrd=\EFI\UniXNU\Payloads\scratch-data.img`，`Args=TOML args`，`Dtb=NULL`） | 日志 `boot: entry '%a' (%s)`；`UniXNUSetEntryVariables`；`UniXNUPrepareDeviceTree`：`Entry->Dtb==NULL` 时直接返回，`Fdt=NULL,FdtSize=0`（`UNI:Inject.c:343-358`）；读 initrd（`Boot.c:147`）得到 `Initrd/InitrdSize`；`type == xnu` 调 `RunXnu`（`Boot.c:164-166`）；`Done` 恢复 FDT 表、卸载/释放 initrd | 读 initrd 失败 → `boot: cannot read initrd ...`；`RunXnu` 返回错误 → 回到 `UniXNURun` 菜单循环，显示 `menu: entry %u returned %r` |
| 4 | UniXNU 调用外部 loader 协议 | `RunXnu` — `UNI:Boot.c:41-96` | `UniXNUBootEntry` | `UNI:Boot.c:58` `gBS->LocateProtocol(&gUniXNULoaderProtocolGuid)` 取 DarwinBoot 协议；校验 `Revision` 为 `0x00010000` 或 `0x00020000` 且 `Boot != NULL`；`UniXNUStageKexts`（当前 0 个） | 填 `UNIXNU_LOADER_BOOT_REQUEST`：`Volume=Entry->Volume`、`KernelPath=Entry->Path`、`BootArgs=Entry->Args`、`DeviceTree=NULL`（当前）、`Ramdisk=Initrd`、`RamdiskSize=21,635,232`、`KextCount=0`；日志 `xnu: handing off 0 staged kext(s) to loader`；`UNI:Boot.c:93` 调 `Loader->Boot(Loader,&Request)`；返回后释放 kexts | 无协议 → `xnu: no loader protocol installed; UniXNU does not provide one`；版本/回调非法 → `xnu: unsupported loader revision or missing Boot callback`；`Boot` 只在失败时返回 |
| 5 | DarwinBoot `Boot()` 验证与装载 | `Boot` — `DB:DarwinBoot.c:884-1306` | `RunXnu`（经 `UNIXNU_LOADER_PROTOCOL.Boot`） | `Request`（§3 字段） | 依次执行 §3 的 `ReadFile`/`IsLzmaKernel`/`ExpandLzmaKernel`/`ParseKernel`/ADT 读取解析/可选 sidecar/窗口分配/布局拷贝/boot_args 填充/ADT 运行时改写/`ExitBootServices` | 各阶段错误见 §4 标记表；失败路径最终 `DARWINBOOT: boot refused: %r; firmware retained`（行 1304）并返回，UniXNU 回菜单 |
| 6 | 内核交接汇编 | `DarwinEnter` — `DB:Entry.S:47-96`，声明于 `DB:DarwinBoot.c:181` | `Boot`（`DB:DarwinBoot.c:1276` 或 `1287`） | `x0=ArgsAddress`（boot_args 物理地址）、`x1=Address+Kernel.Entry-Kernel.Base`（入口 PA）、`x2=Address`（窗口/头分配 PA）、`x3=WindowSize` 或 `HeadSize`、`x4=Video[0]`（帧缓冲 PA）、`x5=Video[2]*Video[4]`（帧缓冲字节数） | `msr daifset,#15`；`mov x12,xzr` 使 `TB_HANDOFF_COLOR` 立即退出（不绘制色条）；`b 2f` 跳过绿色条；对 `x2..x2+x3` 做 `dc civac`+`dsb`；`ic iallu`；清 `SCTLR_EL1` M/C/I 位并 `isb`；`tlbi vmalle1`；`dsb`/`isb`；`br x1` | 不返回；无 `Print`/`DEBUG`；`x0`/`x1` 未被破坏 |
| 7 | 内核入口 | `Address + Kernel.Entry - Kernel.Base` | `br x1` | `x0=boot_args PA`（`DARWIN_BOOT_ARGS`），MMU 关闭，IRQ 屏蔽 | XNU 入口开始执行 | DarwinBoot 无后续标记；XNU 入口/早期只能由 XNU 自身日志证明 |

## 3. 五个必答问题

### 3.1 UniXNU 的 XNU entry 如何调用 DarwinBoot

- `UniXNUBootEntry`（`UNI:Boot.c:99`）在 `Entry->Type == UniXNUEntryXnu` 时调用 `RunXnu`（`UNI:Boot.c:164-166`）。
- `RunXnu`（`UNI:Boot.c:43`）通过 `LocateProtocol(gUniXNULoaderProtocolGuid)` 找到 DarwinBoot 安装的 loader 协议，构造 `UNIXNU_LOADER_BOOT_REQUEST` 后调用 `Loader->Boot`（`UNI:Boot.c:93`）。协议定义见 `UNI:package/UniXNUPkg/Include/Protocol/UniXNULoader.h:16-69`。
- 当前配置无 kext（`[kits] autoload=false`，`KextCount=0`）；`DeviceTree=NULL`（无 `dtb` 字段）；`Ramdisk` 是 UniXNU 读入的 `scratch-data.img` 内容（21,635,232 B）。

### 3.2 DarwinBoot 如何打开和解压 `kernel.macho`

1. **打开与读取**：`Boot()`（`DB:DarwinBoot.c:990-995`）用 `Request->Volume` 取 `EFI_SIMPLE_FILE_SYSTEM_PROTOCOL`，`OpenVolume` 得根目录，调用 `ReadFile(Root, Request->KernelPath, KERNEL_LIMIT=256MiB, &Image, &ImageSize)`（`DB:DarwinBoot.c:208-250`）。`ReadFile` 检查目录/空文件/`FileSize > Limit` 并打印 `DARWINBOOT: %s attr %lx size %lu limit %lu`（行 235），分配 pool 并完整读取。`Request->KernelPath` 来自 UniXNU `Config.c:1165` 规范化的 `\EFI\UniXNU\Payloads\kernel.macho`。
2. **LZMA 识别与解压（0002）**：`IsLzmaKernel(Image, ImageSize)`（`DB:DarwinBoot.c:86-109`）仅在首字节 `0x5D` 且字典大小在 `0x8000..0x40000000`、长度 ≥21 时匹配；`ExpandLzmaKernel`（`DB:DarwinBoot.c:113-176`）调用 MdeModulePkg `LzmaCustomDecompressLib` 的 `LzmaUefiDecompressGetInfo`/`LzmaUefiDecompress`，检查解压后大小 `>0 && <= KERNEL_LIMIT`（256 MiB），用 `AllocatePool` 分配目标与 scratch（失败返回 `EFI_OUT_OF_RESOURCES`），解压失败返回 `EFI_COMPROMISED_DATA`。成功后 `FreePool` 原压缩缓冲，打印 `DARWINBOOT: LZMA kernel %lu -> %lu bytes`（行 1016）；失败打印 `DARWINBOOT: LZMA kernel expand failed: %r`（行 1012）并走 `Fail`。普通 Mach-O 不满足探测，走原路径。
3. **解析 Mach-O 与 fileset**：`ParseKernel`（`DB:DarwinBoot.c:332-406`）先 `ParseKernelHeader`（行 254-326）：要求 `0xfeedfacf`、CPU `0x100000c`（arm64/arm64e）、文件类型 `2`（MH_EXECUTE）或 `12`（MH_FILESET）；解析 `LC_SEGMENT_64 (0x19)` 生成最多 64 个 `SEGMENT`（地址/大小/文件偏移/文件大小/保护），校验不重叠、文件范围、`Size <= WINDOW_SIZE (256 MiB)`、`End-Base <= WINDOW_SIZE-SIZE_2MB` 等；解析 `LC_UNIXTHREAD (0x5)` 取入口 `Kernel->Entry` 并校验落在可执行段。对 MH_FILESET，要求索引 `LC_FILESET_ENTRY (0x80000035)` 中唯一 `com.apple.kernel` 成员，其头/子段必须被父段覆盖且入口一致。输出 `KERNEL {Segments[64], Count, Base, End, Entry}`。
4. **解析失败**：`ParseKernel` 错误无专门标记，直接 `goto Fail` 打印通用 `boot refused`。

### 3.3 ADT / boot_args 从何处生成、校验和传递

**ADT（`kernel.macho.adt`）**

- **来源**：payload FAT 内 `EFI/UniXNU/Payloads/kernel.macho.adt`（17,308 B，SHA `54ff9311…1680`）。仓库内 `port/tb321fu/tools/package_source_storage.py:540-565` `extend_adt()` 仅接受已审核基线（`BASE_ADT=f4161ff9…`），校验所有原属性/随机种子逐字节保留后，只追加零 16 字节 `/chosen/memory-map/RootPolicies`，产物哈希 `ROOT_ADT=61a7ef52…`；基线 ADT 本身的生成不在本仓库脚本中（属外部/前置 profile 产物，未在本次确认其生成工具版本）。
- **读取**：`Boot()` 把 `Request->KernelPath` 追加 `.adt` 得到 `\EFI\UniXNU\Payloads\kernel.macho.adt`，`ReadFile(..., 16 MiB, &Tree, &TreeSize)`（`DB:DarwinBoot.c:1021-1027`）。
- **校验**：
  - `FindOutsideTable`（行 789-806）可选识别 `darwinboot-memory-outside`（空表，16 字节对齐）。
  - `AdtNode`（行 409-535）递归解析整棵扁平节点树：限制深度/节点数/属性长度与对齐；要求 `name` 唯一；`chosen/memory-map` 下唯一识别 `RAMDisk`/`PackedRAMDisk`（16 B）、`TrustCache`、`GpuAddon`、`RootPolicies`；`chosen` 下识别 `darwinboot-memory-size`（8 B，`DarwinWindowSizeValid`）、`darwinboot-memory-excluded`（全零 16 B 倍数）、`darwinboot-loader-inputs`（全零 2×32 B）；要求解析恰好覆盖 `TreeSize`。
  - 语义检查：`KeepPacked && (!RamdiskPacked || RamdiskOffset==MAX_UINTN)` → `EFI_COMPROMISED_DATA`；`Request->Ramdisk != NULL` 时 ADT 的 `RAMDisk/PackedRAMDisk` 值必须为零 16 B；`Request->Ramdisk == NULL` 但 ADT 有该属性 → `EFI_UNSUPPORTED`（行 1042-1051）。
  - 运行时改写：`RAMDisk`/`PackedRAMDisk` 属性写入 `{RamdiskAddress, KeepPacked ? Request->RamdiskSize : RamdiskBytes}`（行 1150-1151）；`TrustCache`/`GpuAddon`/`RootPolicies` 仅在对应 sidecar 文件存在时校验并写入；`darwinboot-memory-excluded`/`darwinboot-memory-outside`/`darwinboot-loader-inputs` 用 `ExitBootServices` 即将接受的 memory map 重新填充。
- **当前 ADT 实测属性**（只读解析）：`darwinboot-memory-size = 0x140000000`（5 GiB）；`darwinboot-memory-excluded` 1024 B 全零（64 槽）；`darwinboot-memory-outside` 1024 B 全零（64 槽）；`darwinboot-memory-outside-kept` 32 B 非零；`/chosen/memory-map/RAMDisk = 16 B 全零`；**无 `PackedRAMDisk`、`TrustCache`、`GpuAddon`、`RootPolicies`（payload 中 ADT 版本）与 `darwinboot-loader-inputs` 属性**；payload 文件列表仅 `kernel.macho`、`kernel.macho.adt`、`scratch-data.img`、`unixnu.toml`，无 `.trustcache`/`.gpuaddon`/`.vroot` sidecar，故对应 `ReadFile` 返回 `EFI_NOT_FOUND` 并被忽略。
- **可选 sidecar 校验**（`DB:DarwinBoot.c:1052-1102`）：`.trustcache` ≤16 MiB + `ValidTrustCaches`；`.gpuaddon` ≤64 MiB + 魔数 `NGPUADD2` 与长度；`.vroot` ≤128 MiB + 魔数 `VROOTB01`/版本/长度。当前均不存在。

**boot_args**

- **生成来源**：启动参数字符串源自主机 `port/tb321fu/board.toml [payload] kernel_args`，由 `port/tb321fu/tools/package_source_storage.py:update_config` 写入 payload `unixnu.toml` 的 `[[entry]] args`；UniXNU `Config.c` 把 `Entry->Args` 解析为 UTF-16，经 `RunXnu` 填入 `Request->BootArgs`（`UNI:Boot.c:85`）。
- **DarwinBoot 校验/填装**：`Boot()`（`DB:DarwinBoot.c:964-973`）要求 UTF-16 字符串仅 ASCII（`<=0x7f`）且长度 `< sizeof(CommandLine)-1`（1024 B），否则打印 `DARWINBOOT: boot args rejected at %lu` 并返回 `EFI_BAD_BUFFER_SIZE`。实际 args 979 B，< 1023 上限，满足。
- **结构体**：`DARWIN_BOOT_ARGS`（`DB:BootArgs.h:7-31`，字节布局断言 `DeviceTree@0x60`、`Video@0x28`、`CommandLine@0x6c`、`MemorySizeActual@0x478`、`sizeof=0x480`）。`Boot()` 在窗口内 `Layout.Args`（16 KiB 对齐，位于内核段之后）填充：`Revision=2`、`Version=2`、`VirtualBase=Kernel.Base`、`PhysicalBase=Address`、`MemorySize=WindowSize`、`MemorySizeActual=WindowSize`（有 excluded 时由 `DescribeWindow` 改为 `WindowSize-Excluded`）、`TopOfKernelData=Address+Used`、`Video[6]`、`DeviceTree=Kernel.Base+TreeAddress-Address`（ADT 运行时的虚拟地址）、`DeviceTreeLength=TreeSize`、`CommandLine[1024]`（行 1134-1145）。
- **传递**：`DarwinEnter` 以 `x0=ArgsAddress` 传入（`DB:DarwinBoot.c:1276/1287`，`Entry.S:45-47`）；ADT 被复制到 `TreeAddress`（行 1146）并随 `boot_args.DeviceTree` 暴露给 XNU。

### 3.4 交接给 XNU 的准确函数与阶段

- **触发点**：`Boot()` 在 `ExitBootServices(mImage, Key)` 返回成功后（`DB:DarwinBoot.c:1273-1289`）。
- 若 ADT 无 `darwinboot-memory-excluded`：调用 `DarwinEnter(ArgsAddress, Address+Kernel.Entry-Kernel.Base, Address, WindowSize, Video[0], Video[2]*Video[4])`（行 1276）；若 window 带 excluded 表（当前 ADT 有，故走此路）：先对 head 之外各 usable 区间调用 `DarwinFlush`（行 1281-1286），再 `DarwinEnter(ArgsAddress, Address+Kernel.Entry-Kernel.Base, Address, HeadSize, ...)`（行 1287）。随后 `CpuDeadLoop()`。
- **最终交接指令**：`DB:Entry.S:47-96` 的 `DarwinEnter`，末尾 `br x1`（行 96）。`x1 = Address + Kernel.Entry - Kernel.Base` 为内核入口物理地址；`x0 = boot_args` 物理地址。`0004` 将 `x12` 清 0 并使 `TB_HANDOFF_COLOR` 宏在任何绘制前 `cbz x12, 992f` 退出，且 `b 2f` 跳过绿色条，所以补丁后的构建**没有可见阶段色条**；只有 `x0`/`x1`/cache/MMU/TLB 顺序保持不变。
- **错误/重试**：`GetMemoryMap` 第一次失败 → `Fail`；`ExitBootServices` 返回 `EFI_INVALID_PARAMETER` 时最多重试 3 次，其它错误或第 3 次失败直接 `CpuDeadLoop()`，无任何输出。`DarwinEnter` 成功分支不返回。

### 3.5 `DARWINBOOT:` 标记位置与可证明范围

下表为补丁后 `DB:DarwinBoot.c` 中全部 `DARWINBOOT:` 输出（`Print` 走 UEFI ConOut；`DEBUG` 为 DebugLib，当前 DSC `PcdDebugPrintErrorLevel=0x80000043`（含 ERROR）且 target=DEBUG；补丁 0002-simplefb 将 `FrameBufferSerialPortLib` 的 `SerialPortWrite` 追加写入 `0xA2000000` ramoops，因此两类输出在合格配置下都应进入该日志通道，但本次未用设备验证每条输出）。

| 标记（字符串） | 行号 | 输出 API | 执行位置 / 条件 | 能证明什么 | 不能证明什么 |
|---|---|---|---|---|---|
| DXE Core `Loading driver at ... DarwinBoot.efi` | —（DXE Core） | DEBUG | DXE 调度前 | DXE Core 发现并准备启动该驱动 image | 驱动入口是否执行、协议是否安装、Boot 是否被调用 |
| `DARWINBOOT: loader v2 installed EL%u` | 1335 | `Print` | `DarwinBootEntry` 在 `InstallMultipleProtocolInterfaces` 成功后 | DarwinBoot 驱动入口已运行且 loader v2 协议安装成功（EL 应=1） | 未调用 `Boot`；不是内核交接 |
| `DARWINBOOT: unsupported inputs or exception level; firmware retained` | 957 | `Print` | `Boot()` 校验 `KextCount!=0`/`DeviceTree!=NULL`/EL≠1 | 进入了 `Boot`，但参数/EL 被拒 | — |
| `DARWINBOOT: ramdisk layout rejected, %lu bytes` | 961 | `Print` | `RamdiskLayout` 失败 | 进入 `Boot` 且 initrd 布局非法 | — |
| `DARWINBOOT: boot args rejected at %lu` | 968 | `Print` | BootArgs 非 ASCII 或长度超限 | 进入 `Boot` 且参数被拒 | — |
| `DARWINBOOT: %s attr %lx size %lu limit %lu` | 235 | `Print` | `ReadFile` 发现目录/空/超限 | 打开了文件但大小/类型不合法 | — |
| `DARWINBOOT: LZMA kernel expand failed: %r` | 1012 | `Print` | `ExpandLzmaKernel` 失败 | 识别为 LZMA 但解压失败 | — |
| `DARWINBOOT: LZMA kernel %lu -> %lu bytes` | 1016 | `Print` | LZMA 解压成功 | 内核已解压为 Mach-O | 未解析/未装载/未交接 |
| `DARWINBOOT: used %lu window %lu kernel %lu ramdisk %lu` | 1125 | `Print` | 布局超过 `WindowSize - 2MiB` | 进入布局计算但空间不足 | — |
| `DARWINBOOT: ARM64 va=... pa=... args=... entry=... owned=...` | 1179 | `Print` | 内核已复制、boot_args/ADT 已就位、即将 ExitBootServices | 已走到退出 Boot Services 前（仍在校验后的准备阶段） | 尚未 ExitBootServices，未 `br x1` |
| `DARWINBOOT: free memory outside...` / `outside 0x... + 0x...` | 1185/1188 | `Print` | ADT 有 `darwinboot-memory-outside` | 内存表已生成（数量/字节数） | — |
| `DARWINBOOT: payload disk ...` / `initrd buffer ...` | 1197/1200 | `Print` | ADT 有 `darwinboot-loader-inputs` | 输入记录已生成 | 当前 ADT 无该属性，不会出现 |
| `DARWINBOOT: window head=... usable=... excluded ranges=...` / `excluded ...` | 1211/1214 | `Print` | ADT 有 `darwinboot-memory-excluded` | 排他窗口已计算 | — |
| `DARWINBOOT: video base=...` / `command line: %a` | 1217/1219 | `Print` | 无条件（走到此处） | 视频/boot_args 命令行有效 | 尚未 ExitBootServices |
| `DARWINBOOT: inputs validated; exiting boot services` | 1220 | `Print` | 无条件（走到此处） | 已完成全部输入校验，即将退出 Boot Services | ExitBootServices 是否成功、是否跳转 |
| `\fDARWINBOOT: hand-off to the kernel` 及后续 `kernel/entry/args/memory/...` | 1227-1250 | `DEBUG`（`DEBUG_ERROR`） | 同一位置，位于 ExitBootServices 循环之前 | 进入退出 Boot Services 前最后一段 | 仅 DEBUG 通道可见；不等于 ExitBootServices 成功 |
| `DARWINBOOT: boot refused: %r; firmware retained` | 1304 | `Print` | `Boot()` 失败 `Fail:` | `Boot()` 返回错误（未交接） | — |

**结论**：

- `DARWINBOOT: loader v2 installed EL1` 是“驱动入口/协议安装”标记；它与 DXE Core 的 `Loading driver` 是不同层级。当前 TB321FU 日志中后者出现、前者未见；在 pstore 存在位误码、且本次未在设备上重跑的前提下，不能据此断言“驱动入口未执行”，但**也不能宣称驱动入口已执行**。
- `DARWINBOOT: inputs validated; exiting boot services` / `hand-off to the kernel` 只证明到达 `ExitBootServices` 之前；`Boot` 之后直到 `br x1` 没有任何标记（0004 生效后也没有色条），因此**不存在可证明 `ExitBootServices` 成功或 `br x1` 已执行的 DarwinBoot 标记**。
- 设备日志里 `UNIXNU: boot: entry ...`、`UNIXNU: xnu: handing off ...` 属于 UniXNU 层；目前也未在现有日志中确认出现。

## 4. 设备证据与主机测试分栏

| 项目 | 主机侧 / 源码侧 | 设备侧（TB321FU） |
|---|---|---|
| 源码与补丁 | pinned UniXNU `0c1bac3d`、DarwinBoot `5243c68`；0002/0004 可干净应用；`ci_firmware.py build --lzma` 才应用 DarwinBoot 0002/0004（默认构建不含）；当前候选基线 `tb321fu-uefi-lzma-boot.img` SHA `8c2c283a…` 对应 `--lzma` 变体（workflow 命名与步骤；未重新解包 FD 验证字节） | — |
| DarwinBoot 主机测试（补丁后副本，GCC 13 替代 `clang` 符号链接） | 5/6 通过：`test-packed-ramdisk.py`、`test-memory-window.py`、`test-memory-outside.py`、`test-adt-window.py`、`test-loader-inputs.py` 均 PASS；`test-kernel-parser.py` **FAIL**（见 §6 缺口 2）；未打补丁基线该测试 PASS | 未执行设备侧测试 |
| 设备日志证据 | 文档 `docs/XNU_EARLY_TEST_PLAN.md:60-62` 记录既有日志只出现 DXE Core `Loading driver ... DarwinBoot.efi`，无 `DARWINBOOT:` 运行日志；本次复核 `logs/stage2c-hold-pstore-20261222T063042Z.raw` 可见 `UNIXNU:`、`UNIXNURAMDISK:`（DEBUG）行，未检出 literal `DARWINBOOT:`/`loader v2`；pstore 存在位误码，不能据缺失做绝对否定 | 仅 `device-UEFI-verified`（payload/启动项）；S3/S4/S5 未达；从未执行 `default="xnu"` 完整候选的零写入热启 |
| 当前 payload 配置模拟 | **源码推导（未运行设备）**：ADT 只有 `RAMDisk`，`scratch-data.img` 为 `DBRDISK1` 逻辑 120 GiB；按 `Boot()` 行 1105/1110/1112，`KeepPacked=FALSE` 需 120 GiB 稠密展开，超出 5 GiB 窗口 → 预期 `AllocateSpan` 失败并 `boot refused`，不会进入 `DarwinEnter`；未在设备验证该预测 | — |

## 5. T6/T7 前置阻塞：`RAMDisk` 与 `DBRDISK1` 语义不一致（重点）

> **后续状态（2026-12-22）**：该主机侧缺口已由独立任务修复并重建 packed payload（`board.toml` 增加 `packed_data_ramdisk = true`，生成器/校验器 fail-closed，新产物 `inputs/vendor_boot_b/stage1-gop-safe-packed/`、`inputs/candidates/stage2-packed/`），详见 [docs/T6_PREREQ_PACKED_RAMDISK_FIX.md](T6_PREREQ_PACKED_RAMDISK_FIX.md)。本节保留修复前的只读审计记录，未上机验证。

源码依据：

- `DB:DarwinBoot.c:454-462`：`AdtNode` 识别 `RAMDisk` 或 `PackedRAMDisk`；只有属性名为 **`PackedRAMDisk`** 时才把 `*KeepPacked = TRUE`。当前 ADT 只有 `RAMDisk`。
- `DB:PackedRamdisk.h:14-43`：`RamdiskLayout` 对 magic `DBRDISK1` 解析得 `Expanded = Logical`、`Packed = TRUE`；`scratch-data.img` 实际头部 `DBRDISK1`，`version=1`、`page=4096`、`Logical=0x1E00000000`（120 GiB）、`Count=8`、文件大小 21,635,232 B。
- `DB:DarwinBoot.c:1042-1051`：`KeepPacked=FALSE` 时 `RamdiskPacked=TRUE` 不会触发错误；`RAMDisk` 值 16 B 全零校验通过。
- `DB:DarwinBoot.c:1105`：`RamdiskBytes = ALIGN_VALUE (KeepPacked ? Request->RamdiskSize : RamdiskExpandedSize, EFI_PAGE_SIZE)` → 当前配置为 120 GiB（`Request->RamdiskSize` 21.6 MB 不被采用）。
- `DB:DarwinBoot.c:1106-1114`：当前 ADT 有 `darwinboot-memory-excluded`，走 `PlaceImage` + `HeadSize = ALIGN_VALUE(Layout.Used + DARWIN_WINDOW_RESERVE(WindowSize), 4096)` + `AllocateSpan`；`Layout.Used` 被 120 GiB ramdisk 主导，`AllocatePages(HeadSize)` 在 5 GiB 窗口与设备内存下必然失败；错误路径打印 `DARWINBOOT: boot refused: %r; firmware retained`（行 1304）。即使去掉 excluded 属性，`AllocateWindow` 后的 `Used > WindowSize - 2MiB` 检查（行 1124）也会以 `used ... window ...` + `boot refused` 失败。
- 生产内核侧 `port/tb321fu/package/SourceStorage.cpp:149-162` 同时接受 `PackedRAMDisk` 或 `RAMDisk` 作为 seed 存在条件；`PackedRAMDisk` 才是“保持 packed 形态交给 NativeRamBlock”的 ADT 契约（与 `DB:README.md` 一致）。
- 仓库内 `package_source_storage.py:extend_adt` 只追加 `RootPolicies`，未见生成/改为 `PackedRAMDisk` 的代码路径；`port/tb321fu/board.toml [payload]` 也无 `packed_data_ramdisk` 字段。为什么基线 ADT 仍是 `RAMDisk` 需要单独核查（可能是早期 profile 产物或 `[payload.adt]` 缺少 packed 配置）。

**影响**：T6 若直接用现有 payload/ADT 生成 `default="xnu"` 完整候选并测试，预期在 DarwinBoot `Boot()` 内（XNU 之前）因窗口/分配失败；不会产生 `DARWINBOOT: LZMA kernel ...`/`ARM64 va=`/`inputs validated`，更不会进入 XNU。**建议在 T6 前增加一个主机侧小任务**：核对 ADT 生成器/board 配置，把 `/chosen/memory-map/RAMDisk` 改为 `PackedRAMDisk`（或给出等效且已验证的 packed 方案），并补充主机校验断言（例如 ADT 属性 + `RamdiskLayout` + 窗口布局）；该任务不应与 T4 这份只读审计合并改动。

## 6. 当前缺失的实现或测试

1. **无 TB321FU DarwinBoot/XNU 设备证据**：现有日志只到 UEFI/menu/action 层；`default="xnu"` 完整嵌入候选从未零写入热启。T4 不改变证据等级。
2. **`Test/test-kernel-parser.py` 与 0002 不兼容**：该测试从 `DarwinBoot.c` 的 `typedef struct {` 截取到 `STATIC EFI_HANDLE`，而 0002 恰好在该区间插入了 `LzmaUefiDecompressGetInfo/LzmaUefiDecompress/IsLzmaKernel/ExpandLzmaKernel`，其中 `RETURN_STATUS`、`IN`、`OUT`、`EFIAPI` 等未在测试 preamble 定义，导致提取出的 `parser.c` 编译失败（GCC 13 报错）。未打补丁的 `5243c68` 基线该测试 PASS。结论：**DarwinBoot 主机测试未覆盖补丁后的内核 parser/LZMA 路径**；应在后续独立任务修正测试提取范围或补 stub，并增加 LZMA 展开的坏魔数/截断/超限用例。
3. **无完整 `Boot()` 主机仿真/负向测试**：`AdtNode`、内存窗口、packed ramdisk、loader inputs 有主机测试；但 `Boot()` 的端到端流程（包括 `RAMDisk` vs `PackedRAMDisk`、窗口布局、可选 sidecar）没有主机 harness；本次 §5 的失败结论是基于源码与输入头部的静态推导，应在修 ADT 后加主机断言验证。
4. **可观测性缺口**：`ParseKernel`/ADT/sidecar 校验失败与 `ExitBootServices` 失败均无专门 `DARWINBOOT:` 标记（只落通用 `boot refused` 或静默 `CpuDeadLoop`）；`hand-off to the kernel` 只是 `DEBUG`，且 `0004` 后无色条。若未来 T6 记录仍无 `DARWINBOOT:` 标记，无法在设备上定位具体失败点，除非增加标记（属独立改动，不在本任务实施）。
5. **`Print`/`DEBUG` 通道覆盖尚未实测**：`FrameBufferSerialPortLib::SerialPortWrite` 追加写 `0xA2000000` ramoops（patch 0002-simplefb），但 `Print` vs `DEBUG` 在 `ExitBootServices` 前是否都稳定入日志、以及是否被后续覆盖，需结合 T5 日志保全方案验证；不能仅凭“日志里没看到”判定某条路径未执行。
6. **XNU 自身入口/早期 marker 未在本次确认**：DarwinBoot 交接后完全静默；S4/S5 必须依赖 XNU 自身日志（当前 TB321FU 尚无 XNU 移植证据）。相关日志保全见 T5。

## 7. 只读边界与安全状态

- 本任务仅阅读源码/文档/本地日志与候选输入，并在 `/tmp` 克隆 pinned 仓库运行主机测试；未修改仓库启动配置、补丁、固件、payload 或候选镜像。
- 未连接或操作设备；未执行 `fastboot`/`adb`/重启；未写入任何分区；未运行 `default="xnu"`。
- 证据等级保持 `device-UEFI-verified`；T4 交付为源码/主机级审计。
