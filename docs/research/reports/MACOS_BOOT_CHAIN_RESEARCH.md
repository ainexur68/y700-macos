# MACOS_BOOT_CHAIN_RESEARCH：DarwinBoot → XNU → macOS 用户空间完整依赖链

> **任务**：RESEARCH-MACOS-001（只读研究，单一 commit 交付，不推送 main）
> **设备**：Lenovo Legion Y700 Gen 3，`TB321FU` / `TB321FU_PRC`，SM8650-AB
> **目标系统**：仓库固定的 `macos-27.3-26C5035r` / UniXNU 基线（本轮重新核验）
> **基线**：起始 HEAD `1fc04896463539e87fc249e60ffe4a75fb4858b8`（`main` = 本地 `origin/main`）；分支 `research/macos-001`；独立 worktree `../y700-macos-research-macos-001`
> **边界**：本报告只读分析仓库源码、文档与已存在 CI 产物；未修改 DarwinBoot/XNU 代码，未连接或操作设备，未下载 rootfs/KDK/IPSW，未执行写入、刷写、分区或卷操作。结论按 `docs/DEVELOPMENT_PRINCIPLES.md` 标注 CONFIRMED/SUPPORTED/INFERRED/UNKNOWN/BLOCKED，并按 `docs/VALIDATION_MATRIX.md` 标注 S0–S5。
> **配套报告**：`XNU_PLATFORM_INTEGRATION.md`、`ROOT_STORAGE_AND_APFS_DESIGN.md`、`MACOS_USERSPACE_BOOT_PLAN.md`、`MACOS_SYSTEM_DEPENDENCY_MATRIX.md`。

---

## 0. 结论摘要

1. **当前启动链实际完成程度只到 S3（DarwinBoot 视觉交接），远未到 XNU 后期初始化或 macOS 用户空间。** 已证：UEFI/payload/menu/配置（S2）；`r1-diag` 顶部白条证明 DarwinBoot 完成 `ExitBootServices()` 并执行到 `br x1` 前（S3 视觉证据，无原始文本日志）。未证：XNU entry/post-VM/kprint 的 `XNUMARK1 v2` 文本证据（S4/S5）；无 root mount、无 launchd、无用户态证据。
2. **当前 UniXNU/macOS 27 基线可“构建 + prelink”，但所有关键运行标志均未资格化。** 最新产物 `inputs/ci/prelink-51116968945/kernel/kernel.macho`（143,278,080 B，SHA-256 `823d8b65…740b3`）由 162 个有序 patch（125 个 xnu-12377 基线 + 1 个 pre-os + 29 个板级 core + 7 个 gpu-abi）和 88 个原始 kernelcache 闭包组件构成；`build-result.json` 为 `prelink_skipped=false`、`hardware_boot_verified=false`；`kernel.json` 为 `mapping_complete=true`、`runtime_qualified=false`、`loadable=false`、`missing_address_space="output collection"`。
3. **从 XNU 后期初始化到 launchd 的硬阻塞（按依赖顺序）**：
   - **平台/中断资源**：当前 ADT `/arm-io` 有 0 个硬件子节点，缺 `/arm-io/intc` 与 GIC `ranges`；`port/tb321fu/tools/verify/verify_adt.py` 对当前候选 ADT 直接 FAIL。`ArmCpu` 的 GICv3 资源无来源（INFERRED 将导致平台/CPU 初始化失败；尚无该阶段实机日志）。
   - **安全交接**：当前 ADT 无 `/chosen/memory-map/RootPolicies`（也无 `TrustCache`、`GpuAddon`），payload FAT 无 `.trustcache`/`.gpuaddon`/`.vroot` sidecar。`SourceStorage.cpp::native_source_storage_start()` 在 `root-policy-begin` 调用 `SourceRootPolicies.cpp::native_source_root_policies_load()`；后者读不到 `RootPolicies` 必返回 `false`，随后 `panic("TB710FU SourceStorage: root policy handoff authentication failed")`。这是到 `bsd_init` 后第一个确定性 panic 点（源码推导，未上机）。
   - **根镜像与 `.vroot` 表**：`userdata-root.img` 仅有基准 SHNGROOT（OS/SystemOS/App 三个窗口），未生成带 `OS.vroot/SystemOS.vroot/App.vroot` 表的 SHNGROOT v2；`prepare_userdata_owner_policies.py` 存在但未接入 `ci_userdata.py` / `macos-userdata.yml`。该 17.6 GB 镜像未下载、未刷写，当前设备 `userdata` 仍是 Android 数据分区，无 SHNGROOT。
   - **信任缓存**：无 `kernel.macho.trustcache` 与 `TrustCache` 占位符；AMFI/AppleImage4 体系缺原始 IPSW 的 static/system/app trust caches，用户态代码签名验证无法成立（INFERRED，未实机验证）。
   - **Data/Preboot 合成视图**：boot-arg 设 `gpu-addon=1`、`apfs-boot-shim=1`，但 payload 没有 NGPUADD2 addon；owner 布局的 `/System/Volumes/Preboot` 是 Data 上 `/private/var/ngpu/preboot` 的只读 union 加 SystemOS bind 合成的视图，并非独立 APFS Preboot 卷。缺 addon 时 launchd `mount-phase-1/2`（RequireSuccess）预期无法被 owner `apfs_boot_util` 覆盖（SUPPORTED/INFERRED）。
   - **可观测性**：XNU 早期 marker（0027/0028/0029）已实现并进入 prelinked kernel，但 `r1-auto` 实测自动复位后 `/sys/fs/pstore/console-ramoops-0` 不存在；`live_log_linked=false`；CDC 在 TB321FU 未枚举（VID/PID 是 TB710FU 拷贝值）。
4. **UFS/Block/APFS 已有可实施骨架**：`ShengUfsPort@8f7ea0f2` + 补丁 0013/0014 → `libTb710fuSourceStorage.a` → `IOBlockStorageDevice`/`NativeUfs`/`NativeRamBlock` → `IOStorageFamily`/`APFS`；root 匹配 UUID `84581E99-85BE-4957-AC53-2947E887B3E4`；Data seed UUID `A7B321F0-8650-4D27-9A01-26C5035F0001`。推荐首轮采用**现有 `userdata` 单分区**：SHNGROOT v2 root 约 17.7 GiB + 120 GiB 逻辑 Data seed 的持久窗口 + 1 GiB 日志保留，容量 218.47 GiB 足够，**不需改 GPT**；但写入 `userdata` 属破坏性操作，须单独授权。
5. **Headless 验收不以 GPU/DPU/Wi-Fi/Audio/GUI 为先决条件**；但需要最小可观测通道证明：root mount 与认证通过、Data/firmlinks/cryptex 视图就绪、`launchd` PID 1 执行、基础 daemon（notifyd/logd/configd/diskarbitrationd 等）存活且不触发 panic/自动复位。当前日志通道未成立，验收方案必须同时覆盖主机侧可验证性与设备侧标记/日志。

---

## 1. 基线与版本核验

### 1.1 仓库与远端

| 项 | 值 | 说明 |
|---|---|---|
| 起始/结束基线 HEAD | `1fc04896463539e87fc249e60ffe4a75fb4858b8` | `main`；`git rev-parse main` = `git rev-parse origin/main` = 此 SHA |
| 工作分支 | `research/macos-001` | 独立 worktree `../y700-macos-research-macos-001`，从 `origin/main` 创建 |
| 主工作树状态 | 仅未跟踪 `logs/`、`.workbuddy/` | 与 HANDOFF 一致；未 reset/clean/stash |
| 远端实时核验 | **BLOCKED（网络）** | `git ls-remote origin refs/heads/main` 返回 `Connection closed by 198.18.0.25 port 22`；只能确认本地 `origin/main` ref 等于 HEAD，无法证明远端此刻未领先 |
| 最近提交 | `1fc0489` docs: align roadmap…、`dd17d4a`、`686a27a`、`965d629`、`77b0dd5`、`077871d` 等 | 与任务基线一致 |

### 1.2 固定上游与构建版本（CONFIRMED）

| 对象 | 固定版本 / 哈希 | 来源 |
|---|---|---|
| OS profile | `macos-27.3-26C5035r`（macOS 27.3，Darwin 25.5.0，arm64e，target `macosx`，4 KiB 页） | `port/tb321fu/board.toml`、`upstream/UniXNU/profiles/os/macos-27.3-26C5035r/profile.toml` |
| XNU 源码 | `xnu-12377.121.6` @ `ac9718fb1af618d5ce8678d0dc6e8a58f252216f` | `upstream.lock.json` `xnu_commit`；`unixnu.lock` `[source."xnu"]` |
| Apple 26C5035r 原内核 | `xnu-13432.60.57`（仅原始 KernelCache/kext 二进制，不参与源码编译） | profile 注释；`Tb710fuSourceStorage/README.md:147-150` |
| 原始 KernelCache | SHA-256 `d1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9` | profile `[kernel.prelink]`；`kernel.json.inputs.kernelcache_sha256` |
| UniXNU 框架 | `0c1bac3d51a3009dca1708b15a5198f4b43d057a` | `upstream.lock.json`、`macos-kernel.yml` checkout ref |
| UEFI（uefi-sheng） | `66421cb7bb5694843aec8de1ca3d1de4c20cca38` | `upstream.lock.json` |
| XnuPrelink | `440589b0c31625f17edf363e24b3c82c51c70bb9` | `upstream.lock.json` |
| DarwinBoot | `5243c68ec332a227fe3680cd5da6d5a0e127035c` + 板级补丁 `0002-darwinboot-lzma-kernel.patch`、`0004-darwinboot-handoff-stages.patch` | `upstream.lock.json`；`docs/T4_DARWINBOOT_EXECUTION_AUDIT.md` |
| ShengUfsPort | `8f7ea0f20edef952a62233275c2e1ac659f281e2`；仅应用 `patches/ufs/0013` 与 `0014` | `build-tb710fu-ufs-adapter.py:17-24`、`source-storage/build-report.json` |
| IOStorageFamily | `7edb88fbae296fb7c8ce2f64e115e116e566d51c` | `build-tb710fu-source-storage.py:27` |
| VerifiedRoot | `974f043d0c71ba2e60331483a41c6c6d35274ee3`（README 记录；CI 以框架 gitlink 校验） | `Tb710fuSourceStorage/README.md:77-80` |
| 其他 feeds | `libpthread 1f4f5265…`、`libplatform b7ed7cf5…`、`libdispatch 701f4d1a…`、`AvailabilityVersions 149b1777…`、`corecrypto-2023 11fba65b…`、`edk2 cfb93724…` | `unixnu.lock` |
| Tb710fuArmCpu | `071fc8efce52268918ce8d839c6a2721ab3d8bbf` | `build-tb710fu-armcpu.py` |
| 最新 prelink 运行 | Git run `51116968945`（device commit `077871d8…`） | `inputs/ci/prelink-51116968945/` |

### 1.3 现有产物（仅本地已有，不重新下载）

| 产物 | 大小 / SHA-256 | 证据 |
|---|---|---|
| `inputs/ci/prelink-51116968945/kernel/kernel.macho` | 143,278,080 B / `823d8b65df862979c3a5d43b68cd7661db5eb341a3b576994dd7e473dd5740b3` | S1（主机 prelink）；`build-result.json`、`kernel.json` |
| `inputs/ci/seed-50807925456/data.dbr` | 21,635,232 B / `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467`；DBRDISK1 packed，逻辑 128,849,018,880 B（120 GiB），8 extents | S1；`data-seed.json`、`data-seed-build.log` |
| 基准 root 镜像 | CI run `50805173259` 产物约 14.13 GB zip；解包 `userdata-root.img` 17,603,493,888 B；**未下载完整副本**（本地 `inputs/ci/userdata-50805173259/userdata-root-50805173259.zip` 仅 914,980,864 B，不能当完整产物） | HANDOFF 记录；未做完整 zip S1 复核 |
| UEFI LZMA boot（`r1-diag`） | 3,153,920 B / `fed48adacad90391088d2afe58e52361f310a25174664c60eb80372db8f68766`（CI `51091908227`） | S1 + S2 设备链 |
| 候选 `r1-auto` | 40,980,480 B / `b25a2ba62ee17d56161c08500324c3a7162cbed61026635a61912280d529a533` | S2/S3 视觉；55 s 自动复位；pstore 缺失 |
| 候选 `r1-diag` | 40,951,808 B / `bc74fbdd5ba5ee9479cefe808d6a90899add182d0b9e48d39eecd5ac5a6d2f6b` | S3 视觉白条；无原始文本日志 |
| root 策略（已入库） | `port/tb321fu/scripts/policies/26C5035r/{OS,SystemOS,App}/manifest.header.bin`（544 B/个）、`trusted-key.bin`（395 B RSA-3072 VROOTKEY）、`verification.json` | S0/S1 host_only=true、`boot_root_authenticated=false` |
| 策略包（source-storage 构建） | 1,712 B VROOTB01 / SHA `49da45a7bbc6360f50bb3efabae7dc0842513b701bbb1d297cd3bd333923cb68` | `source-storage/build-report.json`；仅三个 544 B 头 |
| Data 逻辑 UUID | 编译期 `CONFIG_XNU_OWNER_DATA_VOLUME_UUID="A7B321F0-8650-4D27-9A01-26C5035F0001"`；seed 由 CI `--volume-uuid` 同值创建 | `tb321fu_macos_defconfig:22`、`macos-userdata.yml` |

### 1.4 证据边界

- **S2**：UEFI/payload mailbox/解包/FAT/`unixnu.toml`/真实 UniXNU 菜单与动作，已由 TB321FU 实机日志证实。
- **S3**：`r1-diag` 顶部纯白横条属视觉证据，证明 DarwinBoot 5 阶段色带到最终 `br x1` 前；**不是**文本日志，不证明 XNU entry。
- **S4/S5**：无。`r1-auto` 在 55 s 内自动 PSCI 复位回 Android `_a`，但 `console-ramoops-0` 缺失；无法判断停在 `LowExceptionVectorBase`、`tb321fu_early_psci_reset` 还是 `tb321fu_early_maybe_reset(2)`。
- **无**：root mount、APFS 卷识别、launchd、基础服务、GPU/DPU/网络/输入/音频/桌面证据。
- 本报告中“会 panic / 会失败”的未上机结论均为源码/静态推导，统一标 INFERRED，不标已实测。

---

## 2. 完整阶段图

```
 [S2] UEFI / BootShim / UniXNURamDiskDxe / UniXNU menu & config
        |  Loader protocol rev 0x00020000 (UniXNU -> DarwinBoot)
        v
 [S3 visual] (1) DarwinBoot
        |  Read kernel.macho (LZMA) + kernel.macho.adt [+ .trustcache/.gpuaddon/.vroot, missing]
        |  Parse Mach-O/fileset, ADT placeholders, packed ramdisk (DBRDISK1), boot_args
        |  ExitBootServices -> cache/MMU/TLB off -> x0=boot_args, x1=entry -> br x1
        v
 [S4 not yet] (2) XNU entry (start.s: start_first_cpu, LowExceptionVectorBase, bootstrap tables)
        |  MMU-off entry marker (0027) -> common_start (SCTLR_EL1.M/C/I) -> MMU on
        v
 [S5 not yet] (3) XNU early init (arm_init -> PE_init_platform -> arm_vm_init -> kprintf)
        |  arm_vm_init: window/excluded/outside, pmap_startup, bootstrap pool 22 pages
        |  postvm (0028), serial_init/kprintf, kprint (0028)
        v
 (4) Kernel late init (kernel_startup_bootstrap -> pe_init -> IOKit init -> ...)
        |  PE_init_platform + ArmDTPlatform matches ADT root ("device-tree")
        |  ArmCpu personality (IOPlatformDevice) needs GIC/CPU/timer
        |    -> current ADT lacks /arm-io/intc (BLOCKER, inferred)
        |  kernel_startup_initialize_upto(KPRINTF/KMALLOC/...) -> IOKit registry
        |  kernel_bootstrap / bsd_init_task -> bsd_init()
        v
 (5) bsd_init part 1 (bsd/kern/bsd_init.c)
        |  machine_startup -> bsd_init: vfsinit()
        |  0006: native_source_storage_start()  [native-source-storage=1]
        |  0010: native_tb710fu_services_start()
        v
 (6) Storage discovery (SourceStorage -> NativeUfs -> IOStorageFamily/APFS)
        |  OSKextLoadKextWithIdentifier(IOStorageFamily, apfs)
        |  Read /chosen/memory-map/RootPolicies + verify VROOTB01 (MISSING -> panic)
        |  Deferred metaclasses: IOBlockStorageDevice / NativeUfs / NativeRamBlock
        |  Wait IOPlatformExpertDevice -> UFS SMMU takeover -> GPT `userdata`
        |  SHNGROOT parse: OS / SystemOS / App (+ OS.vroot / SystemOS.vroot / App.vroot)
        |  Publish IOMedia UUIDs; NativeRamBlock starts Data seed (PackedRAMDisk)
        v
 (7) APFS / root mount (vfs_mountroot -> rootvnode)
        |  root-matching: IOMedia UUID 84581E99-85BE-4957-AC53-2947E887B3E4
        |  vfs_mountroot mounts APFS read-only root; FSIOC_KERNEL_ROOTAUTH -> EAUTH (no Apple seal)
        |  offline-owner-root-binding-audit: native_verified_block_root_authorized() == 1
        |  native_owner_root_accepted = 1; owner-root-auth-open only for verified root
        v
 (8) System / Data / Preboot / Cryptexes (inside load_init_program, before exec launchd)
        |  native_owner_macos_data_prepare():
        |    NativeRamBlock Data (UUID A7B321F0-...) -> /System/Volumes/Data
        |    /usr/share/firmlinks -> vnode_setasfirmlink (including /private)
        |    rosp=2, VM/Hardware firmlinks, materialize Library/Apple
        |    cryptex view: /System/Volumes/Preboot (Data addon union) + SystemOS bind
        |                  -> /System/Cryptexes/OS -> Cryptexes/App
        |    apfs-boot-shim: addon apfs_boot_util over apfs.fs/Contents/Resources
        v
 (9) launchd PID 1 (bsd_init -> load_init_program -> /sbin/launchd)
        |  AMFI/trustcache/code signing validates launchd and dyld shared cache
        |  launchd imports /System/Library/LaunchDaemons, runs boot tasks
        v
 (10) Base services (headless target)
        |  notifyd / logd / configd / diskarbitrationd / ...; IOKit user clients
        |  no GPU/Wi-Fi/GUI dependency for acceptance
        v
 (later, non-headless) WindowServer / loginwindow / GPU(Metal) / Audio / Wi-Fi+BT / Input
```

---

## 3. 逐阶段详细分解

> 每个阶段给出：当前状态、代码文件和符号、版本与来源、所需接口、初始化/挂载顺序、依赖组件、现有缺口、fallback、测试方案、证据等级。

### 3.1 阶段① DarwinBoot

- **当前状态**：驱动入口/协议安装与 `ExitBootServices()` 前准备链在代码上完整；`r1-diag` 视觉到白条（S3 视觉）；无 `DARWINBOOT:` 文本 pstore；`default="xnu"` 候选的 ADT/sidecar 不完整。
- **代码文件和符号**：DarwinBoot `5243c68` 的 `DarwinBootPkg/Driver/DarwinBoot.c`：`DarwinBootEntry`、`Boot`、`ReadFile`、`IsLzmaKernel`、`ExpandLzmaKernel`、`ParseKernel`、`ParseKernelHeader`、`AdtNode`、`RamdiskLayout`、`PlaceImage`、`AllocateSpan`、`DescribeWindow`；`Entry.S::DarwinEnter`。板级补丁 `0002-darwinboot-lzma-kernel.patch`、`0004-darwinboot-handoff-stages.patch`。调用方：`upstream/UniXNU@0c1bac3d` 的 `Boot.c::UniXNUBootEntry`、`RunXnu`（`gUniXNULoaderProtocolGuid`，`UNIXNU_LOADER_BOOT_REQUEST`）。
- **版本与来源**：DarwinBoot `5243c68` + 0002/0004；UEFI `uefi-sheng@66421cb7` + firmware patches 0001–0006（含 `0006-unixnu-ramdisk-embedded-payload-mailbox.patch`）。
- **所需接口**：
  - 输入 `UNIXNU_LOADER_BOOT_REQUEST`：`Volume`、`KernelPath`、`BootArgs`、`DeviceTree`(NULL)、`Ramdisk`（Data seed 21,635,232 B）、`RamdiskSize`、`KextCount=0`。
  - 读取 `kernel.macho.adt`，可选 `kernel.macho.trustcache` / `.gpuaddon` / `.vroot`；当前仅 `.adt` 存在。
  - ADT 校验：`RAMDisk` 或 `PackedRAMDisk` 16 B 占位符、`darwinboot-memory-size`、`darwinboot-memory-excluded`、`darwinboot-memory-outside`；当前 packed 候选有 `PackedRAMDisk`。
  - 输出 `DARWIN_BOOT_ARGS`（`BootArgs.h`）：revision=2/version=2、`VirtualBase=Kernel.Base`、`PhysicalBase`、`MemorySize`/`MemorySizeActual`、`TopOfKernelData`、`Video[6]`、`DeviceTree`（VA）、`DeviceTreeLength`（17,308）、`CommandLine[1024]`（当前 1001 B < 1023）。
  - 寄存器输出：`x0=ArgsAddress`、`x1=Address+Kernel.Entry-Kernel.Base`、`x2=Address`、`x3=WindowSize/HeadSize`、`x4=Video[0]`、`x5=Video[2]*Video[4]`；状态：EL1、MMU off、D/I cache off、IRQ masked。
- **初始化/挂载顺序**：`UniXNUBootEntry` → `RunXnu` → `LocateProtocol` → `Loader->Boot` → 读/展开/校验 kernel 与 ADT → 分配 5 GiB 窗口（`darwinboot-memory-size=0x140000000`）→ 布局 segments/ramdisk/ADT/boot_args → `ExitBootServices` → `DarwinEnter` → `br x1`。失败：`DARWINBOOT: boot refused: <status>; firmware retained` 或 `CpuDeadLoop`。
- **依赖组件**：UniXNU loader 协议、UEFI 内存图、ADT、packed Data seed、Kernel Mach-O 解析结果、可选 sidecar。
- **现有缺口**：
  1. payload 只有 4 个文件（`unixnu.toml`、`kernel.macho`、`kernel.macho.adt`、`scratch-data.img`），无 `.trustcache`/`.gpuaddon`/`.vroot`；ADT 仅 `PackedRAMDisk`，无 `TrustCache`/`GpuAddon`/`RootPolicies`。
  2. `dram-base=0x80000000`、`dram-size=0xC000000000`（768 GiB）仍是 `scripts/build_vendor_boot_b.py:minimal_dtb()` 固定值，未与 TB321FU 真实 12 GiB banks（clean FDT）对账（A2 BLOCKED）。
  3. `r1-auto` 的 `ExitBootServices` 后 pstore 不保留；未确认 PSCI 复位对 `0xA2000000` 保留区的语义。
  4. Boot-args 1001 B 接近 1023 B 上限；大量 `tb710fu-*` 参数来自 TB710FU，未逐项证明在 TB321FU 生效。
- **fallback**：DarwinBoot 失败保留 firmware 回菜单；上机候选必须内置有界 PSCI 自动复位（AGENTS §4）。视觉色带只能作旁证。
- **测试方案**：主机侧 T4 harness（packed ramdisk、memory window、ADT、loader inputs、LZMA parser 修复后用例）；候选 manifest 逐输入绑定大小/SHA；设备侧仅零写入 `fastboot boot` 且按授权范围。
- **证据等级**：S0/S1（源码/主机）；S2（UEFI/menu）；S3 视觉；无 S4。

### 3.2 阶段② XNU entry

- **当前状态**：XNU entry 路径可编译并 prelinked；`start.s` entry marker（0027）与 trap 自动复位（0029）在 `SFLAGS_GEN` 修复后编入 kernel；TB321FU 无 `XNUMARK1 v2 stage=entry` 文本证据。`r1-auto` 是否到此未知。
- **代码文件和符号**：`osfmk/arm64/start.s`：`start_first_cpu`、`LowExceptionVectorBase`、`common_start`、`set_mmu_ttb`、`tb321fu_early_log_entry`/`tb321fu_early_log_append`（0027/0029）、`tb321fu_early_psci_reset`、`tb321fu_early_paint_blue`；`osfmk/arm64/proc_reg.h`（`T0SZ_BOOT=17`、`T1SZ_BOOT=26`，0011）；`osfmk/arm/pmap/pmap.c`、`pmap_pt_geometry.h`（`tb710fu_kernel_pt_attr`、`tb710fu_bootstrap_user_l0`）；`osfmk/arm64/arm_vm_init.c`（bootstrap pool、TEXT granule 0008、excluded ranges）。
- **版本与来源**：XNU `ac9718fb`；板级补丁 `0004`、`0008`、`0011`、`0027`、`0029`；profile 补丁 `window-memory-excluded-ranges.patch`、`window-outside-memory-adoption.patch`、`macos-user-address-space.patch`。
- **所需接口**：DarwinBoot 写入 `boot_args`（x0）、entry PA（x1）、EL1、MMU/cache off；`boot_args.physBase`、`virtBase`、`memSize`/`memSizeActual`、`topOfKernelData`、device tree VA/length（ADT）。
- **初始化/挂载顺序**：`LowExceptionVectorBase` → `boot_args` 校验 → bootstrap 页表（V=P + KVA）→ 47-bit L0 root 初始化（0011）→ 设置 `SCTLR_EL1` 开启 MMU/cache → C trampoline（`arm_init_tramp`）。
- **依赖组件**：DarwinBoot 一致窗口；`darwinboot-memory-excluded` 表；物理 DRAM 真实边界（当前 `dram-base/dram-size` 常量待修正）；loader 镜像 Mach-O 段表与 `boot_args` 物理布局。
- **现有缺口**：
  1. 无 S4 文本证据；pstore 缺失根因未定（PSCI 后 RAM 保留语义 / 复位点未定位）。
  2. `dram-base/dram-size` 常量错误（768 GiB）使 `is_dram_addr()`/pmap 边界检查过宽（A2 审计，待 clean FDT 修正）。
  3. `mmupre` 的 Yellow marker 与 0028 postvm 文本尚未验证；`0xA2000000` 位于 5 GiB window 之外，依赖 0028 `ml_io_map` 显式映射。
- **fallback**：早期异常/阶段超时全部走 PSCI `SYSTEM_RESET`（0029）回 Android `_a`（已实机验证 55 s 自动回 Android，但无法证明停点）；UEFI 侧 `EfiResetCold` 兜底。
- **测试方案**：`tests/test_xnu_early_log_marker.py`（环协议、checksum、汇编约束）；GNU as 汇编检查；预检/prelink；零写入实测以获取 `XNUMARK1 v2` entry/postvm/kprint 文本，并核对 `DARWINBOOT: ARM64 va=... pa=...` 复核窗口与 `0xA2000000` 关系。
- **证据等级**：S1（prelink/主机）；S4 未达（无 XNU 自身文本）。

### 3.3 阶段③ XNU early init

- **当前状态**：`arm_init`/`arm_vm_init`/`kprintf` 源码路径和 prelink 已具备；无任何 TB321FU 阶段文本。`CONFIG_XNU_BOOT_PROGRESS=n`（暂无 BootProgress 屏/文本输出）。
- **代码文件和符号**：`osfmk/arm/arm_init.c`（`arm_init`、`arm_vm_init` 调用点；0028 的 `tb710fu_early_log_append`/`tb710fu_early_log_marker`）；`osfmk/arm64/arm_vm_init.c`（bootstrap/pmap/物理 aperture/excluded/outside、`arm_vm_excluded_init`）；`pexpert/arm/pe_kprintf.c`、`pe_serial.c`（`serial_init`）；`osfmk/kern/startup.c`（`kernel_startup_initialize_upto`）。
- **版本与来源**：XNU `ac9718fb`；0028；profile `window-memory-excluded-ranges.patch`、`window-outside-memory-adoption.patch`、`native-4k-*` 系列。
- **所需接口**：`boot_args.memSizeActual`、`darwinboot-memory-excluded/outside`、ADT `/memory` 与 `/chosen` 属性、`ml_io_map`/`pmap_map_bd`（0028 用）、serial/console 配置（`serial=3`，TB321FU 串口硬件未验证）。
- **初始化/挂载顺序**：`arm_init` → `PE_init_platform` → `arm_vm_init` → `boot_progress_stage("arm_vm_init returned")` → `tb710fu_early_log_marker("postvm")`（0028）→ `serial_init` / `kernel_startup_initialize_upto(STARTUP_SUB_KPRINTF)` → `kprintf("kprintf initialized")` → `tb710fu_early_log_marker("kprint")`。
- **依赖组件**：DarwinBoot boot_args + ADT；bootstrapped 页表；GIC/timer 未在此段强制（ArmCpu/平台初始化点见 3.4）；serial 设备实际不可用不影响 kprint 本身，但影响输出。
- **现有缺口**：
  1. 无 S5 证据；`live_log_linked=false`，`kprintf/console` 无落盘通道；`vc-text=1` 未在 boot-args 当前启用。
  2. `0xA2000000` 是否可被 0028 `ml_io_map` 正确映射、缓存属性/Device-nGnRE 写行为、cache/barrier 未实测。
  3. ADT `dram-size` 错误影响 `pmap_startup`、物理内存有效范围与 `is_dram_addr`；A2 阻塞。
  4. BootProgress archive 未链接（`CONFIG_XNU_BOOT_PROGRESS=n`），缺阶段可见性。
- **fallback**：0028 append 逻辑 fail-closed：DBGC 头/容量不合法即丢弃记录，保留 UEFI 内容；arm_init 早期 panic/异常走 0029 PSCI 复位（需 `tb321fu-early-reset` 或 trap）。
- **测试方案**：主机编译/环协议单测；QEMU（若可用）验证 entry→arm_vm_init 标记顺序；设备零写入测试读取 `XNUMARK1 v2` seq=02/03，校验 `sum` 与原始 pstore SHA。
- **证据等级**：S0/S1；S5 未达。

### 3.4 阶段④ Kernel late init（Platform Expert / Mach-BSD-VM / IOKit 基础）

- **当前状态**：源码/配置/闭包已备；ADT 平台身份可匹配（model `Mac17,11`, `compatible=K114cAP`，35 product props，`/chosen` 等）；但 `/arm-io` 为空且缺 GIC，平台/IOKit 硬件子节点为 0；无 TB321FU 任何后期初始化证据。
- **代码文件和符号**：
  - Platform Expert：`iokit/KernelConfigTables.cpp`（`ArmDTPlatform` 匹配 `IOPlatformExpertDevice` + `IONameMatch='device-tree'`；`ArmCpu`）；`ArmDTPlatform.cpp`（ADT root、CPU nubs、arm-io child nubs、NVRAM）；`ArmCpu.cpp`（CPU 注册、GICv3、timer、SMP、PSCI idle）；TB321FU 构建脚本 `port/tb321fu/scripts/build-tb710fu-armcpu.py`（GIC LPI、sleep/LPI/EOI/IRQ 补丁）。
  - ADT 生成：`scripts/build_vendor_boot_b.py::minimal_dtb` + `upstream/UniXNU/scripts/unixnu/devicetree.py::generate`；`port/tb321fu/tools/package_source_storage.py::add_device_gic`（TB710FU 常量，未接入）；`port/tb321fu/tools/verify/verify_adt.py`（硬断言 `/arm-io/intc`、`ranges`）。
  - Mach/BSD/VM/pmap：`osfmk/arm64/start.s`、`arm_vm_init.c`、`osfmk/arm/pmap/pmap.c`、`osfmk/kern/*`、`bsd/kern/bsd_init.c`、`bsd/vfs/*`；补丁 `0004`、`0011`、`0018`、`0019`、`0020`、`0024`、`gpu-abi/0001..0007`。
  - Scheduler/SMP/IRQ：`smp=1`、`armcpu-edge=1`、`armcpu-spi-ipi=1`、`armcpu-self-ipi=1`；`0023-tb710fu-amp-edge-scheduler.patch`；`0009-tb710fu-smp-secondary-reset-vector.patch`、`gpu-abi/0004-tb710fu-smp-secondary-ttbr-clean.patch`、`gpu-abi/0007-tb710fu-cpu-idle.patch`。
  - Boot-args/ADT：见 3.1 与 `XNU_PLATFORM_INTEGRATION.md`；Kernel Collection：`port/tb321fu/scripts/prelink-tb710fu-kernel.py`、`kits/XnuPrelink`、`kernel.json`（88 components，`early_security_init` AMFI=`0xfffffe0009840dd4`）。
- **版本与来源**：XNU `ac9718fb` + profile/arch 系列（125 xnu-12377 patch）+ pre-os 1 + 板级 36（29 core + 7 gpu-abi）；ArmDTPlatform/ArmCpu 来自 `components.include` 与 feeds；`Tb710fuArmCpu@071fc8ef`；prelink 工具 XnuPrelink `440589b0`。
- **所需接口**：
  - ADT：`/chosen/{random-seed,chip-id,unique-chip-id,osenvironment,dram-base,dram-size,root-matching,ephemeral-storage,amfi-only-platform-code,...}`、CHRP NVRAM proxy（`nvram-bank-size/count/current-bank/nvram-proxy-data`）、`/cpus`（8 × `cpuN`，`reg`=MPIDR affinity、`timebase-frequency`、`device_type`、`compatible`、`unixnu,cluster-type`）、`/arm-io`（`#address-cells`,`#size-cells`,`ranges` + `/arm-io/intc` GICv3 `arm,gic-v3`,`#interrupt-cells=3`,`redistributor-stride=0x40000`,`reg`）、`/defaults`、`/options`、`/product`。
  - GIC：distributor 物理 `0x17100000+0x10000`、redistributor `0x17180000+0x200000`（来自 TB321FU/armada DTS 与 `verify_adt.py` 断言；`package_source_storage.py:GIC_RANGES` 同为该值）。
  - IOKit service lifecycle：`probe → start → registerService → waitForMatchingService`；`SourceStorage`/`Macos27Services` 手动 `preModLoad`/`postModLoad` 注册元类。
  - boot_args 与 kernel collection/manifest：见 `XNU_PLATFORM_INTEGRATION.md`。
- **初始化/挂载顺序**：`start_first_cpu → arm_init → PE_init_platform → arm_vm_init → kprintf → kernel_startup_bootstrap → kernel_startup_initialize_upto(...) → PE_init_platform 匹配 → ArmDTPlatform.configure（要求 /chosen、/cpus、/arm-io、/defaults、/options + NVRAM proxy）→ ArmCpu 获取 GIC/timer/CPU → IOKit registry → bsd_init_task → bsd_init()`。
- **依赖组件**：DarwinBoot boot_args/ADT；真实 DRAM/FDT；ArmDTPlatform/ArmCpu/GIC；SMMU/memory map（UFS 后续）；prelinked Apple kexts。
- **现有缺口（TB321FU）**：
  1. ADT `/arm-io` 为空（0 个硬件子节点）；缺 `/arm-io/intc` 与 GIC `ranges`，`verify_adt.py` FAIL（`/arm-io/ranges missing SM8650 GIC physical window 0x17000000`、`expected exactly 1 /arm-io/intc node, found 0`）。这是 `ArmCpu` 的 GIC 资源直接缺口（INFERRED 平台 panic/failed configure）。
  2. `package_source_storage.py::add_device_gic` 写死 TB710FU `GIC_DEVICE_FDT` SHA 与 `BASE_ADT`/`ROOT_ADT`/`ROOTED_*` 哈希，且 `build_vendor_boot_b.py`/candidate builder 未调用；TB321FU 不能用原哈希。
  3. `/cpus` 拓扑来自 `minimal_dtb(0x80000000, 0xc000000000, 24MHz)` 的 `affinities=[0x100,0x100,0x200*5,0x0]`，与真实 MPIDR/簇类型（HANDOFF: 0xd80×2 + 0xd81×5 + 0xd82×1）未用 clean FDT 验证（A2 阻塞）；8 核 boot CPU 顺序/SMP 入口未实测。
  4. `/arm-io` 无硬件子节点 → ArmDTPlatform 不发布任何 `IOPlatformDevice`；TB321FU 外设（UFS/DPU/GPU/触摸/UCSI 等）不能靠 IOKit 设备树匹配，只能依赖 `SourceStorage.cpp`/`Macos27Services.cpp` 的手动 attach/probe（且部分依赖硬编码常量），IOKit 生命周期与通用 UniXNU 路线不一致。
  5. `dram-size` 常量错误、`0xA2000000` 窗口关系未定；`CONFIG_XNU_BOOT_PROGRESS=n`；无 GIC/CPU/IOKit 实机证据；`runtime_qualified=false`。
- **fallback**：若 ArmDTPlatform/GIC 初始化失败，早期异常/panic 应走 0029 PSCI 复位（已实机验证可达），保持零写入；平台失败不写入任何持久介质。若 `/arm-io` 不完整，不能用 `ArmVirtPlatform`（`CONFIG_XNU_ARMVIRT_PLATFORM=n`）冒充真机平台。
- **测试方案**：主机侧 `verify_adt.py`（硬断言 GIC）、`check_adt_identity.py`（身份）、`add_device_gic` 单元/回归（改为 TB321FU FDT/ADT 哈希并加测试）；ADT bytes/属性 diff；prelink 报告复核；QEMU 平台/entry  smoke（若支持）；设备侧 zero-write `fastboot boot` 取 `XNUMARK1` 及平台 marker/panic 日志（待日志通道）。
- **证据等级**：S0/S1（构建/主机）；S4/S5 未达；平台资源缺失为 BLOCKED（待 ADT 生成修复与 clean FDT 校对）。

### 3.5 阶段⑤ bsd_init 前半（VFS 初始化与板级钩子）

- **当前状态**：钩子补丁已应用并编入 kernel（`startup_reference_strong=true`、`startup_symbol_defined=true`）；但只有到达 `bsd_init` 后才会执行，当前无实机证据；`native_source_root_policies_load` 预计在该阶段直接 panic（缺 RootPolicies）。
- **代码文件和符号**：`bsd/kern/bsd_init.c::bsd_init`（`vfsinit()` 之后插 0006/0010 钩子）；`port/tb321fu/patches/xnu/core/0006-tb710fu-source-storage-start.patch`、`0010-tb710fu-macos27-services.patch`；`port/tb321fu/package/SourceStorage.cpp::native_source_storage_start`；`Macos27Services.cpp::native_tb710fu_services_start`；`BootWatchdogPolicy.c::native_boot_watchdog_policy_apply`（被 0010 在 `native_owner_macos_data_prepare` 中调用）。
- **版本与来源**：XNU `ac9718fb` + 0006/0010；source-storage archive `b0c899ac…`；Macos27Services archive 构建报告见 `inputs/ci/prelink-51116968945/`。
- **所需接口**：`native-source-storage=1` boot-arg；`native_source_storage_start` 强符号（未选 provider 时不导入）；`PE_parse_boot_argn`；`OSKextLoadKextWithIdentifier`；`OSMetaClass::preModLoad/postModLoad`；`IOService::serviceMatching/waitForMatchingService`。
- **初始化/挂载顺序**：`bsd_init()` → `vfsinit()` → `native_source_storage_start()`（gate → IOStorageFamily → base class size check → RootPolicies → APFS → class register → platform wait → UFS → NativeRamBlock）→ `native_tb710fu_services_start()`（PSCI halt/restart、cpufreq、IOCryptoAcceleratorFamily/IOAESAccelerator、AKS/AES/Battery/OTG/Audio meta、IOResources 等待、NVRAM restore、AKS/AES、Ethernet/WiFi/BT/Input/GPU firmware 等 weak hooks、GOP display 依赖 CDC）。
- **依赖组件**：prelinked `com.apple.iokit.IOStorageFamily`、`com.apple.filesystems.apfs`、`com.apple.iokit.IOCryptoAcceleratorFamily`、`IOAESAccelerator` 等；ADT `RootPolicies`/`nvram-proxy-data`/`nvram-bank-size`；UFS 行为；`VID/PID` CDC（未验证）。
- **现有缺口**：
  1. **RootPolicies 缺失 → `SourceStorage` 必然 panic**（`native_source_root_policies_load`：`IORegistryEntry::fromPath("/chosen/memory-map")` 的 `RootPolicies` 为 null → `rootPolicyHandoffRange(0,0)` 失败 → false）。
  2. `Macos27Services` 的 `IOAESAccelerator` 要求 class size `0x120`；若与 26C5035r ABI 不符则跳过 SoftwareAES 注册（源码检查存在；未实机）。`aks=1/aks-sls=3` 为 TB710FU 值，macOS 文档建议 omit `aks-sls=3`（认证/锁屏行为差异；headless 不阻塞 PID1，但影响基础安全服务）。
  3. `Macos27Services` 内含大量 TB710FU 专有行为（Wi-Fi service repair、NVRAM bank、battery/OTG/audio/GPU 固件、CDC-owned display），在 TB321FU 上多数为弱符号缺失或未验证；`BootWatchdogPolicy.c` 写 `disabled.plist`、探测 `/System/Volumes/Preboot/<UUID>`（当前无 Preboot 视图）并改变数据卷网络配置服务；若启用 `disable-watchdogd=1` 会先于 launchd 访问 Data（依赖 Data 已挂载）；当前配置确实开启 `disable-watchdogd=1`。
  4. `gpu-addon=1`、`apfs-boot-shim=1` 等 boot-arg 指向不存在的 addon sidecar；`tb710fu-cdc=1` 指向未验证 CDC；`tb710fu-touch/keys/backlight/cpufreq/battery` 等无 TB321FU 适配或默认关闭。
- **fallback**：`native-source-storage=0` 可跳过整个存储钩子（回无 root/无存储的早期调试模式，不能到 launchd）；`Macos27Services` 各可选子系统用弱导入/失败不致命；SourceStorage 关键失败点用 `panic` fail-closed（需要日志通道才能定位）。
- **测试方案**：主机侧强引用/符号闭包检查（`verify_storage_integration.py`）；build-report 校验 archive/对象哈希；新增 ADT 占位符后做 bundle 解析/签名验证正反测试；设备侧需要 R2/R3 文本证据后验证 `bsd_init` 阶段 marker；在启动链未达到前不要以 `disable-watchdogd=1` 掩盖 panic。
- **证据等级**：S0/S1；无 S5/用户态。

### 3.6 阶段⑥ Storage discovery（UFS → Block Device → 分区 → APFS 卷）

- **当前状态**：UFS/SourceStorage 代码、补丁、编译、host tests 存在；`source_storage_linked=true`，但 `native_ufs_personalities_selected=false`、`runtime_qualified=false`、`root_policy_handoff_exercised=false`；无 TB321FU 硬件存储执行证据；当前 ADT 使 RootPolicies 加载必失败（阶段⑤）。
- **代码文件和符号**：
  - `ShengUfsPort@8f7ea0f2`：`NativeUfs.cpp`（`NativeUfs::start/probe/startRoot`、`NativeUfsBlock`、`native_ufs_source_create`、`native_ufs_block_authenticates`、`native_ufs_store_write*`）；`RootLayout.h`（GPT/window 解析、`gRootPartitionName`/`gDataPartitionName`）；`RootPublication.h`（`IOMedia` 发布）；`RootCommands.h`（`hostIssue/hostAwait`、slot pool）；`SmmuTakeover.h`（`planUfsSmmu`、stream `0x60`）；`GccUfs.h`。
  - 板级补丁：`port/tb321fu/patches/ufs/0013-tb710fu-sm8650-ufs4-irq-zerocopy.patch`（SM8650 compatible、32-slot IRQ、zero-copy、16-slot bounce、adaptive spin、4 MiB APFS transfer、10s/15s timeout、`tb710fu-root-partition`）、`0014-tb710fu-split-root-data-partition.patch`（可选 `tb710fu-data-partition`、拒绝互斥/steamos）。
  - `port/tb321fu/package/SourceStorage.cpp`（启动编排）、`SourceRootPolicies.cpp`（`native_source_root_policies_load`）、`SourceRootBinding.cpp`（`native_verified_block_root_authorized`、`native_verified_block_manifest_sha384`、`native_verified_block_volume_device`）、`Tb710fuSourceStorage/RootPolicyBundle.h` + `RootPolicyBundleTest.cpp`。
  - IOStorageFamily `7edb88fb…` `IOBlockStorageDevice.cpp`（deferred metaclass 包装为 `UniXNUBlockStorageDevice`）；VerifiedRoot `974f043d…` `verified_root.c`、`adapters/xnu_crypto.c`、`RootAnchor.c`。
  - 构建：`port/tb321fu/scripts/build-tb710fu-source-storage.py`（`policy_bundle`、`defer_constructor`、compile records）、`build-tb710fu-ufs-adapter.py`。
- **版本与来源**：ShengUfsPort `8f7ea0f2` + 0013/0014；IOStorageFamily `7edb88fb`；VerifiedRoot `974f043d`；XNU `ac9718fb` + 0006/gpu-abi 0006；policy bundle 三个 544 B headers。
- **所需接口**：
  - `IOBlockStorageDevice` 公共基类（class size 校验 `sizeof(IOBlockStorageDevice)`；deferred 元类 constructors `__GLOBAL__sub_I_IOBlockStorageDevice.cpp`、`__GLOBAL__sub_I_NativeUfs.cpp`、`__GLOBAL__sub_I_NativeRamBlock.cpp`）。
  - `/chosen/memory-map/RootPolicies`（16 B: physical addr + length，≤128 MiB）；VROOTB01 v1 包（最多 16 条、generation≥1、544 B header 或大于 544 的完整 envelope）；RootAnchor `verified_root_key[]` + `vr_xnu_crypto`。
  - 三个根卷 APFS 窗口 UUID：OS `84581E99-85BE-4957-AC53-2947E887B3E4`、SystemOS `6678E466-2F88-4C56-9408-DC7361BAA0BA`、App `F2AEA010-C8EB-4AF8-92A9-4B90781CD668`；root-matching UUID = OS UUID。
  - Data seed：ADT `PackedRAMDisk`（或 `RAMDisk`）→ `NativeRamBlock`；UUID `A7B321F0-8650-4D27-9A01-26C5035F0001`；DBRDISK1。
- **初始化/挂载顺序**：详见 `ROOT_STORAGE_AND_APFS_DESIGN.md` §4；概要：`bsd_init -> native_source_storage_start -> IOStorageFamily -> base class lookup -> RootPolicies load -> APFS load -> metaclass register -> wait IOPlatformExpertDevice -> NativeUfs create/init/attach/start -> UFS bring-up & GPT/SHNGROOT -> publish IOMedia UUIDs -> NativeRamBlock (Data seed) -> root-matching -> vfs_mountroot`。
- **依赖组件**：ADT RootPolicies placeholders + .vroot sidecar/tables；UFS controller/GCC/SMMU/PHY/固件状态；真实 userdata GPT with SHNGROOT；APFS kext in prelink closure；VerifiedRoot crypto。
- **现有缺口**：
  1. ADT 无 `RootPolicies` → panic（见 3.5）；payload 无 `kernel.macho.vroot`。
  2. 无 `OS.vroot/SystemOS.vroot/App.vroot` 表（用户态 root 镜像仅基准 SHNGROOT；`prepare_userdata_owner_policies.py` 未接入 CI/userdata；且该工具默认 run-id/path 沿用 TB710FU 43724852936 与已存在 policies 目录，需要 TB321FU 化）。
  3. `userdata` 分区没有 SHNGROOT（未刷写）；UFS `NativeUfs::startRoot` 解析会因缺 magic/window 失败（INFERRED；代码路径 + 当前设备分区内容为 Android userdata）。
  4. 无 TB321FU UFS 硬件验证（SMMU `0x60`、GCC、PHY/firmware state、link speed、LUN0 GPT）；`runtime_qualified=false`。
  5. `patches/ufs/README.md` 仍写旧 ShengUfs `99d8bcd` 与 0001–0012 列表；实际 adapter 只应用 0013/0014 到 `8f7ea0f2`（文档漂移，需更新/归档）。
- **fallback**：RootPolicies/VerifiedRoot 失败为 fail-closed panic（不降级放行）；若 UFS 启动失败，`SourceStorage` 在硬件获取后不 detach/free 以保留 DMA/队列状态（代码注释），并 panic 输出 root step/reason；测试前必须保证 PSCI 自动复位。
- **测试方案**：主机 UFS tests（`SmmuTakeover.cpp`、`RootCommands.cpp` 已 PASS）；`build-report.json` 绑定对象/输入哈希；新增 `RootPolicyBundle` 全套负向测试；主机模拟 SHNGROOT v1/v2 解析；prelink 集成报告断言 strong hook/符号；设备侧先只读零写入（不可在未授权下刷 userdata），第二阶段才写 userdata（单独授权）。
- **证据等级**：S0/S1；无设备存储证据；S2/S3 与存储无关。

### 3.7 阶段⑦ APFS / root mount / 认证

- **当前状态**：XNU 补丁（owner root binding audit、root-matching、FSIOC auth、read-only system volume、union one volume 等）已应用并编译；需要阶段⑥先成立；无实机。
- **代码文件和符号**：
  - XNU `bsd/kern/bsd_init.c`（`vfs_mountroot`、`require_rootauth`、`FSIOC_KERNEL_ROOTAUTH`、`rootvnode`、`rootdev`）；profile 补丁 `offline-owner-root-binding-audit.patch`（`native_verified_block_root_authorized` → `native_owner_root_accepted`、globals `native_owner_root_mount_device/selected_device/apple_autherr/decision/readonly`）、`macos-owner-root-authenticated-open.patch`（`native_owner_root_authenticated_open`）、`macos-read-only-system-volume.patch`（`native_owner_apfs_rosp` / `native_owner_rosv_state=2`）、`macos-union-one-volume.patch`（`native_union_identity`）、`macos-owner-volume-group.patch`（`native_owner_macos_volume_group`）、`gpu-abi/0006-tb710fu-verified-cryptex-auth.patch`（`FSIOC_AUTH_FS`、`mac_proc_check_launch_constraints` 放行已验证只读 APFS 卷）。
  - `SourceRootBinding.cpp::native_verified_block_root_authorized`（唯一媒体匹配、UUID/BSD 重复检查、沿 provider 追溯 `native_ufs_block_authenticates`）。
  - Root-matching：ADT `/chosen/root-matching` XML/字典：`IOProviderClass=IOMedia`，`IOPropertyMatch/UUID=84581E99-85BE-4957-AC53-2947E887B3E4`（由 `devicetree.generate` 从 profile `payload.adt.root_match_volume_uuid` 写入；`check_adt_identity` 与 `package_source_storage.extend_adt` 均校验）。
- **版本与来源**：XNU `ac9718fb` + profile `offline-owner-root-binding-audit.patch`、`macos-owner-root-authenticated-open.patch`、`macos-read-only-system-volume.patch`、`macos-union-one-volume.patch`、`macos-owner-volume-group.patch`、`gpu-abi/0006`；VerifiedRoot `974f043d`。
- **所需接口**：`IOMedia` 发布（UUID、BSD major/minor、read-only）；`IOBlockStorageDevice` 只读（`reportWriteProtection=true`、write/format 返回 NotWritable）；`native_verified_block_root_authorized(dev_t)`；`vnode_mount/ vfs_devvp (MNT_RDONLY/ vnode_specrdev`；root auth ioctl `FSIOC_KERNEL_ROOTAUTH`。
- **初始化/挂载顺序**：`vfs_mountroot` 读取 root-matching → 选 `rootdev`（IOMedia UUID 匹配）→ 挂载 APFS 只读 → `require_rootauth` 调 `FSIOC_KERNEL_ROOTAUTH`（APFS 无 seal → `EAUTH`）→ `native_verified_block_root_authorized(rootdev)` 为真（需要 RootPolicies/.vroot 认证）→ `native_owner_root_accepted=1`；后续 `openat_authenticated_np`/`FSIOC_AUTH_FS`/launch constraints 对已验证只读 APFS 放行（对 Data/可写/未验证卷仍强制）。
- **依赖组件**：阶段⑥的 IOMedia/APFS kext；RootPolicies 策略与 `.vroot` 表；root 卷是未加 Apple seal 的只读 OS 镜像（profile 注释：`Sealed: No, no snapshot`）；`lp-sip1=1`（`CSR_ALLOW_UNAUTHENTICATED_ROOT`）。
- **现有缺口**：
  1. 阶段⑥未成立；RootPolicies/vroot/root image 缺失。
  2. `root-matching` UUID 与 profile/ADT 一致已主机确认；但根镜像未落盘，UFS 驱动能否把 OS/SystemOS/App 正确发布为带 UUID 的 IOMedia 未实测。
  3. `EAUTH` 后的 owner 放行完全依赖 VerifiedRoot 块校验；若 `.vroot` 表缺失/不匹配，`native_verified_block_root_authorized` 返回 0，`bsd_init` 会 `panic("rootvp not authenticated after mounting")`（现有 XNU 逻辑，非放行）。
  4. `macos-owner-root-authenticated-open.patch` 被 core 0001 用 `XNU_TB710FU_OWNER_AUTH_OPEN=1` 门控（defconfig 已设），但该机制只应在验证 root 挂载后生效（`native_owner_root_accepted`）。
- **fallback**：无“跳过认证”的生产 fallback；调试下可考虑 `amfi_get_out_of_my_way=1`/`no-lc=1`，但不能替代 root 认证；若 root auth 失败，panic 后经 PSCI 复位回 Android，不写介质。
- **测试方案**：主机 `make-root-policies`/`verify_image` 正反测试（篡改镜像/header/table、错 UUID、错 key、generation、截断）；XNU 补丁 apply-check/prelink；QEMU mockfs owner-root 单测（若可用）；设备侧需在 userdata 写入获批后观察 `bsd_init` root auth 日志与 `native_owner_root_accepted`。
- **证据等级**：S0/S1；无 S5/系统证据。

### 3.8 阶段⑧ System / Data / Preboot / Cryptexes（load_init_program 内）

- **当前状态**：所有 macOS owner 布局补丁随 profile 系列编译入 kernel；`CONFIG_XNU_OWNER_DATA_MOUNT=y`、`CONFIG_XNU_OWNER_UNION_SYSTEMOS=y`、`CONFIG_XNU_OWNER_DATA_VOLUME_UUID="A7B321F0-..."`；但因阶段⑥/⑦未成立、缺 addon/占位符，无法到达。
- **代码文件和符号**：
  - `bsd/kern/kern_exec.c::load_init_program` / `load_init_program_at_path`；`native_owner_macos_data_prepare`（profile `macos-owner-data-firmlinks.patch`）；`native_owner_data_firmlinks`（读 `/usr/share/firmlinks` → `vnode_setasfirmlink`；要求 `/private`）；`native_owner_macos_cryptex_view`（绑定 `/private/var/ngpu/preboot` 到 `/System/Volumes/Preboot`，再 bind `/System`、`/usr` 到 Cryptexes/OS）；`native_owner_macos_hardware_volume`、`native_owner_macos_vm_volume`（`/System/Volumes/Hardware`→`/private/var/db/hardware-volume`，`/System/Volumes/VM`→`/private/var/vm`）；`native_owner_macos_materialize_library_apple`；`native_owner_macos_app_cryptex`（App cryptex 挂到 `/System/Volumes/Preboot/Cryptexes/App`）；`native_owner_macos_boot_shims`（`apfs-boot-shim=1` 时把 addon 的 `apfs_boot_util` 只读 union 覆盖到 `/System/Library/Filesystems/apfs.fs/Contents/Resources`）；`macos-owner-volume-group.patch::native_owner_macos_volume_group`（IORegistry `VolGroupUUID` 等）。
  - XNU 配置：`tb321fu_macos_defconfig`（OWNER_DATA_MOUNT/UNION_SYSTEMOS 等）。
  - 补丁列表（`xnu-patches.list` 中已应用）：`macos-owner-data-firmlinks.patch`、`offline-owner-systemos-mount.patch`、`zzy-native-gpu-addon-mount.patch`、`zzy-staged-system-apps.patch`、`zzyb-native-cryptex-os-view.patch`、`macos-apfs-boot-shim.patch`、`macos-read-only-system-volume.patch`、`macos-vm-volume.patch`、`macos-hardware-volume.patch`、`macos-app-cryptex.patch`、`macos-addon-sbin.patch`、`macos-materialize-library-apple.patch`、`macos-union-one-volume.patch`、`macos-owner-volume-group.patch`、`owner-compat-inject.patch` 等。
- **版本与来源**：XNU `ac9718fb` + profile 系列；sheng 参考 `UniXNU-sheng@1108068537d5396edb2c63b2f8c6f5b97b0a4bbc`（`SourceRootPolicies.cpp`/`SourceStorage.cpp` 来源注释）；TB321FU defconfig。
- **所需接口**：
  - `/chosen/boot-uuid` 与 `/chosen/apfs-preboot-uuid` 均=`84581E99-85BE-4957-AC53-2947E887B3E4`（当前 ADT 已含；`BootWatchdogPolicy.c` 也探测 `/System/Volumes/Preboot/84581E99-...`）。
  - Data seed `DBRDISK1`（`PackedRAMDisk`）→ `NativeRamBlock`；Data UUID 匹配 `CONFIG_XNU_OWNER_DATA_VOLUME_UUID`；`data-persist=2`、`log-reserve`（默认 1024 MiB）。
  - Data seed 内容包含 `/private/var`、`/System/Library/Templates/Data`（seed build log: 574 template files copied, 6228 linked）；`/private` firmlink 必须成功；`/System/Library/Templates/Data/Library/Apple` 符号链接需要摘要 patch 转真实目录。
  - addon（NGPUADD2）：bootshim 的 `apfs_boot_util`、`preboot/Cryptexes/OS/{System,usr}` 目录树、可选 GPU addon。`/chosen/memory-map/GpuAddon` placeholder + `.gpuaddon` sidecar；当前均缺。
  - `apfs-boot-shim=1` 依赖 `/private/var/ngpu/bootshim` 被 addon 安装；缺 addon 时 `native_owner_macos_boot_shims` 的 install/mount 失败，不会 fatal 但 launchd mount-phase-1/2 可能失败（SUPPORTED/INFERRED）。
- **初始化/挂载顺序**：`load_init_program` → `native_owner_macos_data_prepare`：找 `NativeRamBlock` seed（`native_ram_block_volume_seed`）→ 构造 mount args → mount Data 到 `/System/Volumes/Data` → firmlinks → `native_owner_rosv_state=2` → volume group → Hardware/VM 视图 → cryptex view（Preboot union、System/usr bind）→ App cryptex → boot shim → materialize Library/Apple → GPU addon → ... → `native_owner_data_stage` 记 1..5；`native_boot_watchdog_policy_apply`（0010）在 exec 前写 `disabled.plist`/探测 Preboot。
- **依赖组件**：阶段⑥⑦；Data seed（已构建但未确认 UUID 与 root image 在同版本）；addon/trustcache/vroot（缺）；APFS 挂载与 firmlink/XNU vfs 补丁；`/System/Library/Filesystems/apfs.fs` 在 OS 镜像中；Data 持久窗口未落盘（未刷 userdata）。
- **现有缺口**：
  1. 缺 `GpuAddon` placeholder 与 `.gpuaddon` sidecar；`gpu-addon=1`、`apfs-boot-shim=1` 在位但无 addon；owner `Preboot` 合成视图无来源（`/private/var/ngpu/preboot` 需由 addon 写入 Data；seed 内是否已有该目录/数据未知，UNKNOWN）。
  2. `native_owner_macos_data_prepare` 要求 `NativeRamBlock` 已发布 seed（SourceStorage 里只有 `PackedRAMDisk` 存在才启动；当前 ADT 有 PackedRAMDisk，但 SourceStorage 不能走到该步因 RootPolicies panic）。
  3. `BootWatchdogPolicy.c` 的 `probe_path("/System/Volumes/Preboot/Cryptexes/OS")` 在该函数时序上位于 `native_owner_macos_data_prepare` 之后（0010 的 `native_owner_macos_data_prepare` 调 `native_boot_watchdog_policy_apply`，但在其 `done:` 之后才执行？需按实际调用顺序复核；源码中 `native_boot_watchdog_policy_apply` 的插入点在 `native_owner_macos_data_prepare` 的 `if (!error) native_gpu_addon_release();` 后，故 Preboot 应在之前已建好；当前缺 addon 使 probe 失败但不 fatal）。
  4. Data seed 与 root image/内核配置的 UUID、版本需锁定同一次构建；当前 seed 是 run `50807925456`，root image 是 run `50805173259`，内核 defconfig UUID `A7B321F0...`；需在最终候选 manifest 中重新绑定并验证。
  5. `Owner` 布局无独立 Preboot/VM/Hardware 卷，是软件合成视图；任何依赖真实 APFS Role/Volume Group/seal 的系统服务（update/Installer/个人恢复）不能假定原生行为。
- **fallback**：Data 挂载失败时 `load_init_program` 会 `panic("offline scratch Data mount failed: %d", data_error)`（源码）；cryptex view/GPU addon/Hardware/VM 等为 non-fatal 记录 stage/status；`data-reset=1/2` 丢弃 Data overlay；`apfs-boot-shim` 可在缺 addon 时置 0 但会导致 launchd mount phase 失败（需另行验证替代 boot 配置）。
- **测试方案**：主机 seed/root 布局校验（DBRDISK1 头、extents、UUID、SHNGROOT v2 表哈希）；`package_source_storage` 风格的 ADT/firmlink 静态断言；QEMU owner 布局测试（若具备 sheng/host fixture）；设备侧需在写入后看 `owner Data: ...` stage/status 日志、`mount`/`df`/`ls` 用户态检查。
- **证据等级**：S0/S1；无设备证据。

### 3.9 阶段⑨ launchd PID 1

- **当前状态**：无证据；依赖 ①–⑧ 全部成立。代码上 `load_init_program` 调用 `load_init_program_at_path("/sbin/launchd")`；失败路径会 panic。安全链/trustcache 缺失，用户态代码签名验证预计失败。
- **代码文件和符号**：`bsd/kern/bsd_init.c`（`load_init_program`、`load_init_program_at_path`、`bsd_init: Calling launchd`、`bsdinit_task`）；`bsd/kern/kern_exec.c`（`exec_activate_image`、`native_owner_macos_data_prepare`、`owner-compat-inject` 等）；AMFI/`AppleMobileFileIntegrity`（prelink `early_security_init=0xfffffe0009840dd4`）；`macos-owner-root-authenticated-open.patch`、`macos-read-only-system-volume.patch`（`rosp=2` 让 launchd mount-phase-2 走 `mount -P 2` 而非 remount rw，否则 `mount_apfs` fails 66 并停止 boot）。
- **版本与来源**：XNU `ac9718fb` + profile 系列；kernelcache 闭包含 `com.apple.driver.AppleMobileFileIntegrity`、`com.apple.security.AppleImage4`、`com.apple.security.sandbox`、`com.apple.driver.AppleCredentialManager`、`com.apple.driver.AppleFDEKeyStore`、`com.apple.filesystems.apfs`、`com.apple.iokit.IOStorageFamily`、`com.apple.driver.driverkit.serial` 等；`early_security_init` 值来自 profile（基于 26C5035r KCache）。
- **依赖组件**：阶段①–⑧全部成立；root 镜像 v2、RootPolicies/.vroot、TrustCache、addon（bootshim/preboot）、Data seed、基础内核服务（APFS/IOStorage/IOKit/notify/安全组件）。
- **所需接口/文件**：
  - root 卷内 `/sbin/launchd`、dyld 共享缓存/`/usr/lib/dyld`、`/System/Library/LaunchDaemons/*.plist`、`/System/Library/Filesystems/apfs.fs/Contents/Resources/{apfs_boot_util,apfs_checkseal}`、`/usr/share/firmlinks`（含 `/private`）、`/System/Volumes/Data` 所需 Data 模板（`/private/var/db/...`、`/System/Library/Templates/Data`）。
  - 内核服务：Mach/BSD 启动完成（bootstrap port、任务/线程/端口/异常端口）、文件系统/APFS、IOKit registry、`IOPlatformExpertDevice`、`IOResources`、`IOPMrootDomain`（电源/休眠入口）、`AppleKeyStore`/`IOAESAccelerator`（苹果安全服务基础，`AppleImage4` 等待 `IOAESAccelerator`）、`IODTNVRAM` 在 `/options`、`IOMedia`/`IOStorage`、`notify`（Mach notify API）、`sysctl`/日志（kprintf/`syslog`）、共享内存/commpage/dyld shared region。
  - 挂载点：`/`（只读 OS 卷，`rosp=2`）、`/System/Volumes/Data`、`/System/Volumes/Preboot`（合成）、`/System/Volumes/Preboot/Cryptexes/OS`、`/System/Volumes/Preboot/Cryptexes/App`、`/System/Volumes/VM`、`/System/Volumes/Hardware`、`/System/Cryptexes/{OS,App}`。
  - 安全：trust cache bundle（Static/System/App）与 AMFI 平台策略（`amfi-only-platform-code`）、library validation（`no-lc=1` 仅调试放宽 ad-hoc）；`launchd` 的 `mount-phase-1/2` RequireSuccess 需要 owner `apfs_boot_util` shim 或满足其前置（VM/Preboot/`rosp`）；`launchd` job import 需要 `disabled.plist` 合法（`BootWatchdogPolicy.c` 写它）。
- **初始化/挂载顺序**：`bsd_init` → `load_init_program` → `native_owner_macos_data_prepare`（阶段⑧）→ `load_init_program_at_path` → 读取 `/sbin/launchd` 镜像并做签名验证 → `exec` → launchd PID 1 → launchd 导入 LaunchDaemons/LaunchAgents，执行 boot tasks（mount-phase-1/2 等）→ 启动基础 daemon → 用户态存活。
- **现有缺口**：trust cache bundle 缺失；RootPolicies/.vroot 缺失；root image v2 未生成/未写入；addon/bootshim 缺失；Data 合成视图未验证；`BootWatchdogPolicy` 等 TB710FU 遗留服务/启动参数；日志通道未建立；无 GUI/输入/GPU，headless 需排除对它们的启动依赖（launchd 是否强制某些服务失败？标准 launchd 任务有 `RequireSuccess` 集，需按实际 macOS 27 镜像检查，host-side 可检查 root image 内 plist 依赖）。
- **fallback**：launchd 启动失败 → kernel `panic` 或停在 panic loop（受 `debug=0x14e` 影响）；必须依赖 PSCI 自动复位回 Android，不能在设备上无限死等；`disable-jobs=<list>` 可跳过命名 job（但 RequireSuccess boot task 不能靠此放弃）。
- **测试方案**：主机静态检查 launchd 依赖（root image plist、`otool`/符号）；候选未上机前无法验证；设备侧以 `exec-log=1`/kernel log 里 `bsd_init: Calling launchd`、`load_init_program` 成功与进程表为准（日志通道先解决）。
- **证据等级**：S0/S1；无设备/用户态证据。

### 3.10 阶段⑩ Base services（headless 目标）

- **当前状态**：无证据；且部分基础服务依赖 Apple 安全/身份服务（Keychain/SEP 模拟）、网络 `en0`/TimeSync、或者系统安装状态；headless 最小集合与依赖需在 root image 落地后通过 launchd job 清单/实际运行确定。
- **代码文件和符号**：`Macos27Services.cpp`（AKS/SoftwareAES/NVRAM/ethernet/input/GPU 等可选服务）；`BootWatchdogPolicy.c`（launchd `disabled.plist`、`tb710fu_dump_procs`、服务修复函数）；profile `owner-compat-inject.patch`、`macos-droidvm-k27-parity.patch`、`offline-owner-z-air-init` 等；XNU `notify`/`sysctl`/IOKit user client 接口（无 TB321FU 专用实现）。
- **版本与来源**：同上；Apple kext 来自 26C5035r KCache closure（88 components）；无额外用户态组件在仓库中。
- **所需接口（验收最小集）**：`launchd` 可运行 job；`notifyd`（Mach notify）；`logd`/`syslogd`（持久日志需 Data 可写）；`configd`（网络配置，是否为基础必需取决于 launchd job 依赖）；`diskarbitrationd`（挂载卷仲裁）；`securityd`/`trustd`/`contextstored`（若启用 Keychain，需要 `AppleKeyStore`+`SoftwareAES`+AKS 身份；`aks-sls=3` 需为 macOS 调整；非 PID1/headless 最低集合可先不验收）；`opendirectoryd`（用户/组解析，launchd 大量 job 间接依赖）；`powerd`/`IOPMrootDomain`（电源管理）；`watchdogd` 被 `disable-watchdogd=1` 禁用（需内核补丁 0015 防 panic）。
- **初始化/挂载顺序**：launchd PID1 → 基础 launchd job（按 plist 依赖/KeepAlive/RequireSuccess）→ notify/log/config/disk 等 daemon → 稳定运行。
- **依赖组件**：阶段⑨；IOKit user clients（`IOServiceOpen`、`IOConnectCallMethod`）；Data 可写（`data-persist=2`）；内核后续 patch（`0014` panic CDC 持久、`0015` watchdogd critical exit、`0016` kev mbuf、`0017` vmm filter、`0018` pageout、`0019` idle compressor、`0020` memorystatus、`0021` library validation、`0024` root data space、`0025` platform sleep、`0026` NECP local network 等）。
- **现有缺口**：
  1. 无任何 daemon/服务实机日志；`tb710fu_dump_procs` 仅在 CDC/诊断路径（需要 CDC 启动，未验证）。
  2. `BootWatchdogPolicy.c` 假设 `ethernet`/Wi-Fi 修复/`clocksyncd`/WindowServer 等桌面环境行为；headless 需裁剪/参数化，避免依赖缺失服务导致 job 循环重启。
  3. 无 GPU/DPU/Input/Audio/Wi-Fi 时，macOS 可能仍有 `loginwindow`、`WindowServer`、`backboardd` 等 GUI job 被 launchd 拉起并失败/重启；headless 验收需要定义“忽略 GUI job 失败、核心 headless 服务集合稳定”或使用 `disable-jobs` 关闭 GUI job（需主机核实 job label/依赖；`disable-watchdogd` 已有先例）。
  4. 系统更新/恢复不适用（见 `XNU_PLATFORM_INTEGRATION.md` 安全节）。
- **fallback**：headless 验收失败时可先以单用户/rc 级别？macOS 无 runlevel 概念，不能假定；只能用 launchd 配置（disable-jobs/环境变量）与最小服务集合；若基础服务无法启动，保留 kernel 日志 + PSCI 自动复位，不写入。
- **测试方案**：定义 H0–H4 验收（见 `MACOS_USERSPACE_BOOT_PLAN.md`）：H1 root mount 日志/状态；H2 Data/firmlinks/cryptex 视图（`stat`/`ls`/`mount` 或 kernel log stage）；H3 launchd PID1（`bsd_init: Calling launchd` + `exec-log` + 进程活着）；H4 base services 存活 N 分钟无 panic/自动复位，且 `exec-log`/`tb710fu_dump_procs`/syslog 显示目标集合；主机可解析日志脚本自动化判定。证据等级目标 S5+（用户态至少 S6？矩阵无 S6，用 S5+“用户态证据”需矩阵扩展说明）。
- **证据等级**：无。

---

## 4. 第一次 XNU 启动与第二次 macOS 用户空间启动的差距

| 维度 | 第一次启动（目标：XNU 后期初始化） | 第二次启动（目标：macOS 用户空间） | 差距 |
|---|---|---|---|
| 输入 | r1 候选：kernel.macho（KernelCollection）+ ADT + Data seed + boot-args（`default=xnu`） | 同上 + **完整安全 sidecar**：`.vroot` policy bundle、`.trustcache`（Static/System/App trust caches，`TrustCache` 占位符）、`.gpuaddon`/bootshim（`GpuAddon` 占位符） | sidecar/ADT 占位符/信任链 |
| ADT 内容 | 仅需能到 XNU 平台识别的身份/内存/`/cpus`/`/arm-io`（当前 GIC 缺失） | 还需要 `RootPolicies`、`TrustCache`、`GpuAddon`、`arm-io` 完整设备节点、正确的 `root-matching`、`boot-uuid/apfs-preboot-uuid`、VM/Preboot 所需属性 | 平台硬件节点 + 安全占位符 |
| XNU 补丁 | entry/early markers、reset、4K bootstrap、user VA | 再加 storage/APFS/owner root/Data firmlinks/cryptex/volume group/安全放行等已在 kernel 中，但需运行时输入与存储介质参与者 | 主要是运行时输入与存储介质 |
| 存储 | 不需要 UFS/root；仅内存（Data seed 已可加载） | 需要 UFS/Block/APFS + 已写好的 `userdata` SHNGROOT v2 + Data 持久窗口 + 认证表 | **最大新增子系统**：UFS 硬件 + 落盘镜像 + VerifiedRoot 表 |
| 用户态 | 不需要；launchd 之前即验收点 | `/sbin/launchd` + LaunchDaemons + dyld/共享缓存 + 安全校验 + 基础 daemon | 完整 macOS 用户态栈 |
| 观测 | 需要 XNU 早期 marker（0027/0028）可回收 | 需要完整 kernel log + userland 日志（`exec-log=1`/`vc-text=1`/CDC/pstore）；当前通道未建立 | **可观测性本身是两次启动的共同 P0** |
| 设备状态 | 零写入 `fastboot boot`；自动复位 | 需写 `userdata`（破坏性，用户单独授权）、更长的启动窗口、回退方案 | 安全/写入授权门槛 |
| 证据等级 | S4/S5（尚缺） | S5+ 用户态（尚无矩阵等级，需扩展或明确“用户态证据”） | 两个实机里程碑的验收物 |

---

## 5. 必须明确回答的 10 个问题

### 5.1 当前 UniXNU fork 对 macOS 27 的真实支持范围是什么？

- **构建/代码支持范围（S0/S1）**：以 `macos-27.3-26C5035r` profile 构建 arm64e 4 KiB XNU（源码 `xnu-12377.121.6`，非 Apple `xnu-13432.60.57`），通过 Darwin 26 syscall/KPI 与 macOS target patch 使 12377 内核服务 macOS 27 用户态；原始 26C5035r kernelcache 的 88 个闭包组件（含 APFS、IOStorageFamily、AMFI、AppleImage4、Sandbox、AppleCredentialManager、IOHIDFamily、IONetworkingFamily、IOGraphicsFamily、USB 等）被 prelink 进 `kernel.macho`。板级侧提供 `ArmDTPlatform`、`ArmCpu`、`SourceStorage`（ShengUfs + NativeRamBlock + IOStorageFamily base）、`Macos27Services`、`Tb710fu` 显示/GPU/Input/Power/CDC archive、owner-root 安全补丁、`VerifiedRoot`。
- **运行时支持上限**：全部集成报告 `hardware_boot_verified=false`、`runtime_qualified=false`；`kernel.json` `loadable=false`、`missing_address_space="output collection"`；`usb cdc` `cdc_enumeration_verified=false`；`source-storage` `root_policy_handoff_exercised=false`；`native_ufs_personalities_selected=false`。实际 TB321FU 设备证据只到 S3 视觉；没有任何 macOS 27 运行时（XNU entry 之后或用户态）证据。
- **支持的“方向”而非“事实上可用”**：框架和补丁方向是面向 macOS 27 用户态（owner root + Data seed + cryptex view + APFS）；但 TB321FU 尚未具备完整 ADT/安全输入/root 镜像，因此“支持范围”是**可编译、可 prelink 的 macOS 27 候选基线**，不是可启动/可用的 macOS 27。

### 5.2 当前 DarwinBoot 到 XNU 的输入输出契约是什么？

见 3.1 与 `XNU_PLATFORM_INTEGRATION.md` §4。要点：
输入：`UNIXNU_LOADER_BOOT_REQUEST`（Volume/KernelPath=`\EFI\UniXNU\Payloads\kernel.macho`、BootArgs=`unixnu.toml` 的 1001 B 字符串、DeviceTree=NULL、Ramdisk=Data seed 21,635,232 B、KextCount=0）；旁挂 `kernel.macho.adt`（17,308 B，`d61eff…` 候选）；可选 `.trustcache`/`.gpuaddon`/`.vroot`（当前无）。
DarwinBoot 做：LZMA 展开；解析 Mach-O/fileset；ADT 占位符/值校验；窗口 5 GiB（`0x140000000`）；构建 `DARWIN_BOOT_ARGS`（rev 2, version 2；CommandLine 1024 B）；填充 `/chosen/memory-map/PackedRAMDisk`（ADT 已有；值=窗口内 Data seed PA/大小）、`darwinboot-memory-excluded/outside/loader-inputs`；`ExitBootServices`；清 cache/MMU/TLB；`br x1`。输出：x0=args PA、x1=entry PA、x2=window PA、x3=size、x4=fb PA、x5=fb bytes；EL1、MMU/cache off、IRQ masked。成功不返回、无日志；失败 `boot refused` 返回或 `CpuDeadLoop`。契约中**不含**文件系统/存储/root 信息——XNU 必须自己通过 ADT/DeviceTree 属性与后续存储栈发现根卷。

### 5.3 TB321FU 缺少哪些 Platform Expert 和 IOKit 能力？

- **ArmDTPlatform/ArmCpu 所需 ADT 节点**：`/chosen`（random-seed、dram-base/dram-size、CHRP NVRAM proxy、`osenvironment`、`root-matching`、`boot-uuid`、`apfs-preboot-uuid`、`chip-id`/`unique-chip-id`、`amfi-only-platform-code`、`ephemeral-storage` 等）、`/cpus`（8 个 cpuN、timebase 24 MHz、cluster-type、reg 待 clean FDT 核验）、`/psci`（method=smc）、`/arm-io`（空，0 子节点）、`/defaults`（`insecure_hpr=1`、`fp-identity-scrambler-version=2`）、`/options`（NVRAM 代理）、`/product`（35 个属性）。`check_adt_identity.py` 全 PASS（身份层）。
- **缺失**：`/arm-io` 没有任何硬件子节点；`/arm-io/intc`（`arm,gic-v3`、`#interrupt-cells=3`、`redistributor-stride=0x40000`、`reg`）和 `/arm-io` 的 `ranges`/`#address-cells`/`#size-cells` 缺失（`verify_adt.py` FAIL：缺 SM8650 GIC window `0x17000000`、缺 `/arm-io/intc`）；`/arm-io` 应发布的 SoC 设备 nub（UFS/DPU/GPU/PCIe/SPI/I2C 等）全无；GIC/timer 无 provider/resource 节点。
- **IOKit 能力**：ArmCpu personality 存在但无 GIC/CPU 资源可绑定（INFERRED 平台初始化失败）；`IOPlatformExpertDevice` 下只有平台级服务（IOResources 等）；`IOKit/IODeviceTreeSupport` 的 `/options` NVRAM 代理需要 `Macos27Services::installRamNvram` 在 bsd_init 后修 IODTNVRAM（目前依赖 `IOPlatformExpertDevice` 与 1 s wait 时序）；UFS 不走 IOKit personality（`native_ufs_personalities_selected=false`），而是 SourceStorage 手动 create/init/attach/start；多数 TB710FU 外设 archive（A750/GOP/Input/Power/OTG）依赖硬编码硬件常量而不是 ADT 节点；DPU/GPU 等 IOKit provider/nub 无完整设备树匹配路径。
- **身份/平台匹配**：ADT root `model=Mac17,11`、`compatible=K114cAP`、35 product props 与 profile 匹配（`check_adt_identity` PASS），可作为 macOS 身份；但缺真实设备节点意味着 Platform Expert 只能建立“空壳平台”。

### 5.4 UFS 持久化存储如何接入 Block Device？

`ShengUfsPort@8f7ea0f2` 的 `NativeUfs` 在 XNU 内核上下文中直接通过 `IOService`/`IOBlockStorageDevice` 公共基类（IOStorageFamily `7edb88fb`）工作：
1. `IOBlockStorageDevice` 由 `IOBlockStorageDevice.cpp` 的 deferred 元类包装为 `UniXNUBlockStorageDevice`（基类指向原 `IOBlockStorageDevice`，类大小校验）。
2. `SourceStorage.cpp::native_source_storage_start` 在 `preModLoad`/`postModLoad` 之间注册 `IOBlockStorageDevice`、`NativeUfs`、`NativeRamBlock` 元类。
3. `native_ufs_source_create()` 分配 `NativeUfs`，`init()`、`attach(IOPlatformExpertDevice)`、`start(provider)`。`start` 调 `startRoot(provider)`：映射 UFS HC（`0x01D84000`, 0x3000）等 controller/GCC（`0x00100000` 基址、`0x77000` UFS 域）/apps SMMU（`0x15000000`），检查 UFS 电源/时钟状态，抓取固件现有队列快照、规划 SMMU stream `0x60`（`planUfsSmmu`）、停止固件队列、编程新队列（32 slots、write-combined request list、zero-copy PRDT、IRQ + hybrid polling），读 LUN0 GPT，解析 `userdata`（`tb710fu-root-partition`），解析 SHNGROOT manifest 窗口并发布 `IOMedia`（带 UUID/容量/read-only）。
4. `NativeRamBlock` 由 `PackedRAMDisk`（当前 ADT 有）启动：读取 DBRDISK1 seed，发布 Data `IOMedia`（UUID `A7B321F0…`）；其 persistent store 回调通过 `native_ufs_store_*` 落到 UFS `userdata` 末端窗口（`data-persist=2` 可写；`log-reserve` 默认 1024 MiB）。
5. `IOStorageFamily` 分区方案发布 `OS`/`SystemOS`/`App`（APFS 卷），XNU `root-matching` 按 UUID 选 root，`NativeUfsBlock` 只读 (`reportWriteProtection=true`；write/format 返回 NotWritable）。

当前接入**未被证明**：`runtime_qualified=false`、root_policy_handoff_exercised=false、无实机 UFS 初始化日志；且当前缺少 RootPolicies/.vroot 与 SHNGROOT v2，会先失败。

### 5.5 UFS → 分区发现 → APFS → System/Data/Preboot → root mount 完整链路

```
UFS HC/GCC/SMMU(fw state) -> NativeUfs::startRoot()
  -> 配置 32-slot queue, LUN0 read capacity, GPT parse
  -> 找 GPT partition gRootPartitionName["userdata"] (first_lba=3613096, last_lba=60884986, LBA 4096)
  -> 读 SHNGROOT manifest (at partition offset 0): header 4096B, windows at 1MiB align
       v1: OS / SystemOS / App
       v2: + OS.vroot / SystemOS.vroot / App.vroot (flags=3)
  -> 每个窗口校验 SHA-256/边界；发布 IOMedia(read-only, UUID=volume UUID)
  -> IOStorageFamily 分区方案发布 APFS 容器/卷 (OS=System, SystemOS cryptex, App cryptex)
  -> NativeRamBlock(PackedRAMDisk) 发布 Data seed IOMedia (UUID A7B321F0...)
  -> vfs_mountroot: /chosen/root-matching IOMedia UUID=84581E99... -> rootdev
  -> vfs_mountroot 挂载 root (APFS read-only; 无 Apple seal)
  -> FSIOC_KERNEL_ROOTAUTH -> EAUTH; native_verified_block_root_authorized(rootdev) via RootPolicies(.vroot tables) -> accepted
  -> load_init_program -> native_owner_macos_data_prepare
       Data: NativeRamBlock mount at /System/Volumes/Data (requires native_ram_block_volume_seed(UUID=A7B321F0...))
       firmlinks: /usr/share/firmlinks (incl /private) -> vnode_setasfirmlink
       rosp=2; volume group; Hardware->/private/var/db/hardware-volume; VM->/private/var/vm
       cryptex view: /System/Volumes/Preboot ← Data addon(ngpu/preboot) union; bind /System,/usr of SystemOS
       App cryptex -> /System/Volumes/Preboot/Cryptexes/App
       apfs-boot-shim → addon apfs_boot_util over apfs.fs/.../Resources
       materialize Library/Apple; GPU addon optional; boot watchdog policy
  -> load_init_program_at_path("/sbin/launchd") -> launchd PID 1
```

Preboot 不是独立 APFS 卷；由 `/private/var/ngpu/preboot`（Data 上 addon 内容）合成，`boot-uuid`/`apfs-preboot-uuid` 都是 OS UUID，供 launchd 找 `/System/Volumes/Preboot/<UUID>`。

### 5.6 launchd 启动前必须具备哪些文件、内核服务和挂载点？

- **文件**：`/sbin/launchd`；dyld/共享缓存（由 OS/SystemOS 提供）；`/System/Library/LaunchDaemons` 与系统 framework/kext 资源；`/usr/share/firmlinks`（必须含 `/private`）；`/System/Library/Filesystems/apfs.fs/Contents/Resources/apfs_boot_util`（原系统 + 可选 owner 覆盖 `apfs_checkseal`/`apfs_boot_util`）；`/System/Library/Templates/Data/Library/Apple` 在 Data 上不能是悬空符号链接（`macos-materialize-library-apple`）；Data seed 模板目录（`private/var`、`System/Library/Templates/Data` 等）；可选 `/private/var/ngpu/bootshim`、`/private/var/ngpu/preboot`。
- **内核服务**：Mach/BSD 初始化完成；APFS kext + `IOStorageFamily` + `IOBlockStorageDevice`/`NativeUfs`/`NativeRamBlock`；RootPolicies/VerifiedRoot 授权（`native_verified_block_root_authorized`）；`IOPlatformExpertDevice`/`IOResources`；`AppleMobileFileIntegrity`（early init）与 trustcache/AppleImage4；`AppleKeyStore`（`AppleKeyStoreState` 软件实现，`aks=1`，必要时 `SoftwareAES` → `IOAESAccelerator`，因为 AppleImage4 等待它）；`IODTNVRAM`（经 `Macos27Services` 恢复在 `/options`）；notify/sysctl/日志/共享内存/commpage/dyld shared region；IOPMrootDomain（电源）。
- **挂载点**：`/`（read-only System/OS，`rosp=2`）、`/System/Volumes/Data`、`/System/Volumes/Preboot`（合成）、`/System/Volumes/Preboot/Cryptexes/OS`、`/System/Volumes/Preboot/Cryptexes/App`、`/System/Volumes/VM`、`/System/Volumes/Hardware`、`/System/Cryptexes/OS`、`/System/Cryptexes/App`。
- **安全/启动状态**：root 认证已接受；`trust cache` 包（静态/系统/App）加载；Data 可写（`data-persist=2`）；`launchd` 的 `mount-phase-1/2` RequireSuccess 不会因缺 VM/Preboot 失败（靠 `rosp=2` + owner boot shim）；`disabled.plist` 合法（若启用 `disable-watchdogd=1`）。

### 5.7 RamDisk、seed、rootfs、System、Data、Preboot 的职责

| 项 | 准确职责 | 不是 |
|---|---|---|
| **RamDisk / payload FAT** | UniXNU 启动载荷容器（86 MiB FAT：`unixnu.toml`、`kernel.macho`、`kernel.macho.adt`、`scratch-data.img`）；BootShim mailbox → `UniXNURamDiskDxe` 解包到内存，经 EFI FAT 读取 | 不是 macOS rootfs；不是 APFS 卷 |
| **Data seed (`data.dbr` / `scratch-data.img`)** | 21,635,232 B 的 DBRDISK1 packed 稀疏镜像，逻辑 120 GiB，host 上由 OS 镜像的 `/private/var` + 模板构建；`NativeRamBlock` 将其发布为可写 Data `IOMedia`（UUID A7B321F0…），配合 `data-persist=2` 把变更页写入 UFS `userdata` 尾部 store window | 不是完整 rootfs；不是 boot root；不能独立启动 |
| **rootfs (`userdata-root.img` / SHNGROOT)** | 写入 `userdata` 分区的容器：1 MiB 头 + 原始 IPSW 磁盘镜像窗口 `OS`（System 卷，14,493,417,472 B，只读无 seal）、`SystemOS`（Cryptex1,SystemOS，2,917,138,432 B）、`App`（Cryptex1,AppOS，54,525,952 B）；v2 还含三个 `.vroot` 表（总 136,445,952 B） | 不是 Apple 安装器生成的 APFS Volume Group；不是已 seal 的系统卷；当前未生成 v2、未落盘 |
| **System（OS 窗口）** | 只读 APFS 系统卷（UUID `84581E99-...`，profile `Sealed: No, no snapshot`）；`root-matching` 选它作 root；launchd/firmlinks/apfs 工具来自它；XNU 以 owner 块校验替代 Apple seal | 不是可写系统盘；不是加密 seal 卷 |
| **SystemOS / App** | 只读 cryptex 映像：SystemOS 挂到 `/System/Volumes/Preboot/Cryptexes/OS`（`/System`、`/usr` bind），App 挂到 `.../Cryptexes/App`（Safari 等） | 不是独立启动根；不是可写 |
| **Data** | 可写 APFS 容器，来自 Data seed + 持久窗口，挂 `/System/Volumes/Data`，通过 `/usr/share/firmlinks` 把 `/private`、`/var`、`/etc`、`/tmp` 等引向 Data；`/System/Volumes/VM`→`/private/var/vm`、`Hardware`→`/private/var/db/hardware-volume` 为合成 firmlink | 不是 IPSW 里的完整 Data 分区；不是加密用户数据卷 |
| **Preboot** | owner 布局中**非独立 APFS 卷**：`/System/Volumes/Preboot` 是 Data 上 `/private/var/ngpu/preboot` 的只读 union（由 XNU `native_owner_macos_cryptex_view` + `zzy-native-gpu-addon-mount` 构成），再把 SystemOS 的 `/System`、`/usr` bind 到 `Cryptexes/OS`；`boot-uuid`/`apfs-preboot-uuid` 均指向 OS UUID 供路径解析 | 不是完整 Preboot 分区；不含独立 Recovery/Install 数据 |
| **Recovery** | 不在此 macOS 根布局中；设备恢复依赖 Android `slot_a`/9008 底座/`fastboot boot`（当前零写入），TWRP 仅在用户未来授权 | 不是 macOS Recovery 卷 |

### 5.8 缺少 GPU、Audio、Wi-Fi 或 GUI 时，如何完成 headless userland 验收？

- **原则**：headless 验收只要求内核/存储/root mount/launchd/基础 daemon；GPU/Metal/DPU/Audio/Wi-Fi/BT/Input/WindowServer/登录界面均非先决条件。首启/第二启均用保守 boot-args：`gpu-metal=0`、`dpu-scanout=0`、`wifi=0`、`bt=0`；可选 `-v vc-text=1`、`exec-log=1`、`boot-progress`（需 archive）；`no-lc=1` 仅调试。
- **最小可观测通道（必须先解决）**：当前 pstore 在自动复位后丢失、CDC 在 TB321FU 未枚举；因此至少一种机器可读通道：
  1. 修复/验证 XNU→`0xA2000000` ramoops（0027/0028 + PSCI 保留）；通过零写入自动复位后 Android 读取 `console-ramoops-0`；
  2. 或验证 TB321FU USB CDC（先做设备只读枚举/端点确认；当前 `1209:0001`/`TB710FUCDC001` 不可当作事实）；
  3. 或 UEFI framebuffer `vc-text=1` 屏幕文本（可人工/相机读取，但尽量不当作唯一机器证据）+ `exec-log=1`。
- **验收分层（建议 H0–H4）**：
  - **H0 主机侧**：root image v2（SHNGROOT v2 + OS/SystemOS/App vroot 表）、RootPolicies/TrustCache/GpuAddon 占位符与 sidecar、ADT GIC/CPU 拓扑、defconfig/候选 manifest/哈希全部通过主机断言；无设备操作。
  - **H1 根卷挂载**：日志/状态显示 `root-matching` 选到 `84581E99...`、APFS root 只读挂载；`native_owner_root_accepted=1`（无需 Apple seal 的 `rootauth`）；`bsd_init` 过 `vfs_mountroot`；无 `rootvp not authenticated` panic。
  - **H2 Data/Preboot 视图**：`native_owner_data_stage`/status、`owner Data: ...` 日志显示 Data 挂载、firmlinks（含 `/private`）count>0、`rosv=2`、cryptex view stage、Preboot/VM/Hardware 存在；`/System/Volumes/Data` 可写（如 `touch` 不返回 EROFS）。
  - **H3 launchd PID1**：kernel log `load_init_program`/`bsd_init: Calling launchd`；launchd 进程存在（`tb710fu_dump_procs`) 或 `exec-log` 中出现 `/sbin/launchd`；无立即 panic/复位；launchd 完成 boot tasks（logd/system services 起来）。
  - **H4 base services**：在无 GPU/DPU/Wi-Fi/Audio/Input/GUI 条件下保持稳定 N 分钟（建议≥5 min），目标最小 daemon 集合（`launchd`(PID1)、`notifyd`、`logd`、`configd`、`diskarbitrationd` 等，以实际镜像 job 清单为准，先定义集合再验收）处于运行/按需状态；忽略/禁用 GUI 相关 job（如 `WindowServer`/`loginwindow` 失败不导致 `launchd` 重启或 kernel panic），日志可回收。
- **明确边界**：不把“能到 login 界面”“屏幕亮”“驱动加载”当作用户态；必须分别给出 H1/H2/H3/H4 证据；若无机器可读日志，只能标注更低证据等级，不升级。

### 5.9 哪些工作可以先在主机侧完成？

（全部不接触设备、不下载大型资产为前提）
1. **ADT 生成器改造**：为 TB321FU 生成 `/arm-io/intc`（`arm,gic-v3` dist `0x17100000+0x10000`, redist `0x17180000+0x200000`, stride `0x40000`）与 `ranges`，去掉对 TB710FU FDT/ADT 哈希常量的硬编码；让 `verify_adt.py` 对 TB321FU 产物 PASS；在 `build_vendor_boot_b.py` 调用并加单测/负例。
2. **ADT 安全占位符与 sidecar 管线**：为 `RootPolicies`、`TrustCache`、`GpuAddon` 增加 16 B 占位符与生成器校验；把 `scripts/policies/26C5035r` 生成 `kernel.macho.vroot`（VROOTB01 1,712 B，SHA `49da45a7…`）；构建 owner trust cache bundle（有限大小 ≤16 MiB）与 bootshim/Preboot addon（≤64 MiB，若不需要 GPU 可最小子集）；更新 `build_boot_payload_candidate.py`/`build_vendor_boot_b.py` 的输入哈希绑定与 FAT 回读校验。
3. **SHNGROOT v2 与 `.vroot` 表主机准备**：适配/验证 `prepare_userdata_owner_policies.py`（用 TB321FU run `50805173259` 与现有 policies 头），从 OS/SystemOS/App 窗口计算 `hashes.bin` 并核对 header 内 table digest，重建 `userdata-root-vroot-final.img`；在不下载完整 zip 前可用小规模合成镜像做单测（不冒充真实镜像）；核对 SHNGROOT v2 布局、容量、SHA。
4. **headless 配置与构建夹具**：生成保守 boot-args（去掉 TB710FU 无效参数、保留 TB321FU 必要参数；`gpu-metal=0`、`dpu-scanout=0`、`wifi=0`、`bt=0`，检查 `apfs-boot-shim`/`gpu-addon` 是否保留或替换最小 addon）；检查 defconfig 是否需要 `CONFIG_XNU_SOURCE_STORAGE_TABLES`/`XNU_BOOT_PROGRESS` 等；在 CI 上预构建候选、预检/主机测试并产出小型 sidecar artifact（避免本地下载大 IPSW）。
5. **日志/验收脚本**：扩展 `XNUMARK1 v2` parser（entry/postvm/kprint 与 sum 校验）、root auth/Data/cryptex/boot watchdog 日志解析器、`exec-log` 解析与 H1–H4 自动判定脚本；准备设备复位前后 pstore 抓取（已有 `capture_pstore_after_boot.sh`）的单元测试与负例。
6. **文档/测试缺口修复**：修正 `patches/ufs/README.md` 的 pin/patch 列表漂移；为 `prepare_userdata_owner_policies.py` 增加 TB321FU 参数/测试；更新候选 manifest 模板绑定 rootfs/seed/ADT/kernel/UEFI/root policy 哈希；核查 `BootWatchdogPolicy.c` 在 headless 下的行为（禁用非必需网络/Wi-Fi修复，避免依赖缺失服务）。
7. **安全替代路径研究**：AMFI/trustcache 缺失下的最小用户态签名策略；无 SEP 的 AppleKeyStore/SoftwareAES 在 macOS 27 基础 daemon 的依赖（`AppleImage4` 等 `IOAESAccelerator`）；`aks-sls` 设 0 vs 3；更新/恢复机制（无 seal root 下不可 OTA，重建 userdata+root policies 流程）。

### 5.10 哪些大型资产需要用户单独确认后才能下载？

| 资产 | 大小（已知/估计） | 当前状态 | 许可/来源 | 门槛 |
|---|---|---|---|---|
| `tb321fu-macos-userdata-50805173259` artifact zip（含 `userdata-root.img` + `userdata-root.json`） | zip 约 14,135,017,540 B（HANDOFF，14.13 GB decimal）；解包 img 17,603,493,888 B（16.39 GiB）；v2 约 17.7 GiB；本地需 ≥40–50 GiB 临时空间 | 未完整下载；本地 914,980,864 B 仅 partial（不可用） | 项目自身 CI artifact；Apple IPSW 派生内容 | **需用户明确确认下载/流量与磁盘**；且写入 `userdata` 需另一次明确授权 |
| 由上述镜像重建的 `userdata-root-vroot-final.img`（SHNGROOT v2） | ≈17.7 GiB（+ 约 136 MiB 表/对齐） | 未生成 | 本地派生 | 属上项下载后的落盘产物，需确认磁盘/写入计划 |
| Apple `UniversalMac_27.3_26C5035r_Restore.ipsw`（profile `[ipsw] url`） | 精确字节数未在仓库记录（UNKNOWN；Apple 服务器对象通常数 GB 级，禁止猜具体值） | 本地无缓存；CI runner 每次远程拉取；若仅需 trust cache 组件/内核可从 CI 小产物替代 | Apple 分发许可；不得提交仓库 | **需用户单独确认后下载**；优先通过 CI 已缓存的 KCache/trustcache 小 artifact 获取，避免本地下大 IPSW |
| KDK / macOS SDK / Xcode | 未下载；CI 使用 `macos-26` runner Xcode 26.6 SDK（本机无要求已记录） | 无本地 KDK | Apple 许可 | 若未来需要本地构建 kext/dext/符号化，下载前需确认；当前任务不需要 |
| Trust cache bundle（static/system/app） | 小（DarwinBoot 上限 `.trustcache` ≤16 MiB；参考 TB710FU 约 451 KiB） | 未构建/无本地 | IPSW 提取 + 项目 owner 兼容 | 小资产；但若需要下载 IPSW 取组件，受 IPSW 下载门槛约束 |
| GPU addon / bootshim addon | ≤64 MiB（DarwinBoot limit）；实际取决于内容 | 未构建 | 项目/上游资产，可能含 Apple 派生二进制，需许可审查 | 小体量但来源/许可需确认；若从 IPSW 提取需确认 |
| `userdata` 写入（第二阶段） | 写 ~17.7 GiB 到设备 `userdata`（当前 Android data） | 严禁；当前零写入 | — | 破坏性操作；须提供精确镜像 SHA、分区范围、回退/救砖（9008 底座/备份）并取得明确授权 |

> 流控提示：HANDOFF 记录 200 GB 限额；近期不得未经确认拉取 14.13 GB root image 或 IPSW。可通过 CI 仅上传 `kernel.macho.vroot`、`.trustcache`、最小 addon 等小产物（分别 <1 MiB / ≤16 MiB / ≤64 MiB）获取，减少本地流量。

---

## 6. 未知项、风险与冲突登记

| 项 | 状态 | 说明 / 需要的证据 |
|---|---|---|
| ADT GIC 缺失对 XNU 平台初始化的确切 panic 点 | INFERRED | 源码/文档推导，需 ADT 补全后设备日志或 QEMU/静态符号确认 |
| `dram-size=0xC000000000` 真实含义/正确值 | BLOCKED | A2 已有审计：需无误码 live FDT；现 log 有 bit flips；禁止猜改 |
| `r1-auto` 停点（entry 前/后） | UNKNOWN | pstore 缺失；需修复日志通道（x1-x3=0 待验证或替代通道） |
| 0xA2000000 在 PSCI reset 后是否保留 | UNKNOWN | r1-auto 自动复位后 `console-ramoops-0` 不存在；根因未定（TZ 清除 vs XNU 未写成功/被清零） |
| Trust cache 缺失对 launchd/AMFI 的确切失败点 | INFERRED | AMFI/Image4 依赖 trust cache；需实际 bundle 与实机日志；不能以参考设备推断 |
| Preboot addon 内容（`/private/var/ngpu/preboot`）是否需要额外构建/签名 | UNKNOWN | 当前无 addon；需查看上游 `gpu-addon` 构建产物/脚本（未下载/未实现） |
| `aks-sls=3` 在 macOS 27 的行为 | SUPPORTED | `docs/porting/security-services.md` 建议 macOS 省略；当前 board.toml 沿用 TB710FU 值；影响 GUI/锁屏/Keychain，不直接阻塞 PID1 |
| `BootWatchdogPolicy.c` 的 `native_owner_macos_data_prepare` 插入时序 | SUPPORTED | 0010 插入点在 `native_gpu_addon_release()` 之后、`done:` 之前，早于 launchd；但依赖 Data 挂载与 addon |
| macOS 27 root 镜像内 launchd job 依赖集合 | UNKNOWN | 需 root image 可用后在主机检查 plist/依赖或设备 H3/H4 日志；当前无法枚举 |
| 当前 `upstream/UniXNU` 本地副本（Dec 20）与 pin `0c1bac3d` 完全一致 | 未验证 | 本地 upstream 工作树未用 git（dubious ownership）核验；结论优先引用 `inputs/ci/prelink-51116968945/` 的构建记录与 `xnu-patches.list`（pin 对应运行） |
| 远端 `origin/main` 是否领先 | BLOCKED（网络） | SSH 22 被阻断，无法实时 `ls-remote`；仅本地 ref 匹配基线 |

---

## 7. 建议的第一个实施动作（唯一）

在“三层调研 → 综合架构/接口评审”门槛内，**唯一建议的下一步**是：

> 完成跨 EP-1/EP-2/EP-4 的 **ADT 与安全交接接口评审**，批准并执行首个**主机侧**任务：为 TB321FU 的 ADT 生成器补齐 `/arm-io/intc` GIC 投影、`ranges` 与 `RootPolicies`/`TrustCache`/`GpuAddon` 占位符，接入 `verify_adt.py`/`check_adt_identity.py` 与候选构建，并产出 TB321FU 的 `kernel.macho.vroot`；全部以主机测试通过后，再决定是否按现有授权重建候选并做下一次零写入设备测试。

该动作不触碰 DarwinBoot/XNU 源码、不下载大型资产、不操作设备，直接解除 3.3–3.6 中两个最高优先级的静态阻塞，并为后续 headless 用户空间工作提供可验证的输入契约。
