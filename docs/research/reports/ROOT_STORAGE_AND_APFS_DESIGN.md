# ROOT_STORAGE_AND_APFS_DESIGN：UFS → Block → APFS → System/Data/Preboot → root mount

> 任务：RESEARCH-MACOS-001 只读研究。设备 TB321FU / SM8650-AB。基线 `1fc0489`。分支 `research/macos-001`。
> 范围 B：UFS Controller 到 Block Device、分区发现、APFS Container/Volume、System/Data/Preboot/Recovery、root device/root mount/snapshot/seal 与各阶段驱动、内核接口、启动参数。
> 未操作设备，未下载 large rootfs/rootfs zip，未修改 DarwinBoot/XNU 代码。结论标注 CONFIRMED/SUPPORTED/INFERRED/UNKNOWN/BLOCKED 与 S0–S5。

## 1. 结论摘要

1. 仓库已有完整的存储接入骨架与主机侧构建证据：`ShengUfsPort@8f7ea0f2`（应用补丁 `0013` 与 `0014`）加 `IOStorageFamily@7edb88fb` 公共基类、`SourceStorage.cpp`/`SourceRootPolicies.cpp`/`SourceRootBinding.cpp`、`VerifiedRoot@974f043d`、`NativeRamBlock`。最新 prelink 报告 `source_storage_linked=true`，但 `runtime_qualified=false`、`root_policy_handoff_exercised=false`、`native_ufs_personalities_selected=false`，且未在 TB321FU 实机执行过 UFS/SHNGROOT/APFS/root mount。
2. **当前到 root mount 的首要静态阻塞不是 UFS 代码，而是输入契约缺失**：ADT 没有 `/chosen/memory-map/RootPolicies`，payload 没有 `kernel.macho.vroot`；`SourceStorage.cpp` 必然在 `root-policy-begin` 处因 `native_source_root_policies_load()` 返回 false 而 panic。
3. **第二阻塞是 `userdata` 分区内容与镜像版本**：当前 `userdata`（LBA 3613096..60884986，4096 B LBA，容量 234,585,665,536 B = 218.47 GiB）是 Android 数据分区，不含 SHNGROOT；CI 产出的基准 `userdata-root.img`（17,603,493,888 B = 16.39 GiB）只有 OS/SystemOS/App 三个窗口，未包含三个 `.vroot` 块哈希表；`prepare_userdata_owner_policies.py` 可生成 SHNGROOT v2，但尚未接入 `ci_userdata.py`/`macos-userdata.yml`。
4. **推荐设计：首轮使用现有 `userdata` 单分区，不改 GPT**。最终 root 镜像（SHNGROOT v2）预计约 17.7 GiB，Data 走 `PackedRAMDisk` seed（逻辑 120 GiB）并在 `userdata` 尾部开 `data-persist=2` 持久窗口（默认 `log-reserve` 1024 MiB），容量足够。写入 `userdata` 是破坏性设备操作，须在获得明确授权前保持未写入。
5. **Preboot 不是独立 APFS 卷**：本方案中 `/System/Volumes/Preboot` 是 Data 卷上 `/private/var/ngpu/preboot` 的只读 union，再把 SystemOS bind 到 `Cryptexes/OS`；Recovery 不在 macOS 根内，恢复依赖 Android `slot_a`/9008/fastboot。

## 2. 角色定义（RamDisk / seed / rootfs / System / Data / Preboot / Recovery）

| 名称 | 载体与来源 | 大小/标识 | 职责 | 不是 |
|---|---|---|---|---|
| payload RamDisk | 86 MiB FAT，BootShim `UNXNFAT1` → `UniXNURamDiskDxe` mailbox `0xAC400000` | payload FAT 90,177,536 B（候选 manifest）；目录含 4 个文件 | 承载 `unixnu.toml`、`kernel.macho`(LZMA)、`kernel.macho.adt`、`scratch-data.img`；供 UniXNU/DarwinBoot 读取 | 不是 macOS rootfs / 不是 APFS 卷 |
| Data seed `data.dbr` | `make-macos-data-seed.py` 从 OS 镜像构建；`NativeRamBlock` 发布 | 21,635,232 B packed；DBRDISK1；逻辑 128,849,018,880 B（120 GiB）；8 extents；UUID `A7B321F0-8650-4D27-9A01-26C5035F0001`；SHA `f00cb9e6…9467` | 可写 Data 卷的初始内容与稀疏模板；`data-persist=2` 时变化页写入 UFS store window | 不是完整 rootfs；不能单独启动 |
| rootfs `userdata-root.img` | CI run `50805173259` 从 Apple IPSW 的 OS/Cryptex1,SystemOS/Cryptex1,AppOS 窗口构建 | 基准 17,603,493,888 B；SHNGROOT v1（3 窗口）；v2 增加 3 个 `.vroot` 表 136,445,952 B，预计 ≈17.7 GiB | 写入 `userdata` 的容器；NativeUfs 解析 SHNGROOT 并发布三个只读 APFS 窗口 | 不是 Apple 安装器 APFS Volume Group；未 seal |
| System (OS 窗口) | IPSW `OS` 原始磁盘镜像 | 14,493,417,472 B；UUID `84581E99-85BE-4957-AC53-2947E887B3E4` | 只读系统卷，作为 root；提供 launchd、LaunchDaemons、firmlinks、APFS 工具；`root-matching` 目标 | 不是可写系统盘；无 snapshot/seal |
| SystemOS 窗口 | IPSW `Cryptex1,SystemOS` 原始磁盘镜像 | 2,917,138,432 B；UUID `6678E466-2F88-4C56-9408-DC7361BAA0BA` | 只读 cryptex；挂到 `/System/Volumes/Preboot/Cryptexes/OS`，bind `/System`、`/usr` | 不是独立启动根 |
| App 窗口 | IPSW `Cryptex1,AppOS` 原始磁盘镜像 | 54,525,952 B；UUID `F2AEA010-C8EB-4AF8-92A9-4B90781CD668` | 只读应用 cryptex（Safari 等）；挂到 `/System/Volumes/Preboot/Cryptexes/App` | 不是独立启动根 |
| Data | NativeRamBlock seed + UFS 持久窗口 | 逻辑 120 GiB；文件系统 Data UUID 匹配编译期 `A7B321F0…` | 挂 `/System/Volumes/Data`；经 `/usr/share/firmlinks` 承载 `/private`、`/var`、`/etc`、`/tmp`；VM/Hardware 子目录 | 不是 IPSW Data 分区；不是加密用户卷 |
| Preboot | 合成视图：Data 上 `/private/var/ngpu/preboot` union + SystemOS bind | 无独立 APFS UUID/容器 | 提供 `/System/Volumes/Preboot/Cryptexes/{OS,App}` 与 `boot-uuid` 路径 `/System/Volumes/Preboot/84581E99-…` | 不是独立 Preboot APFS 卷；无 Recovery/Install 内容 |
| Recovery | 无 macOS Recovery 卷 | — | 设备恢复依赖 Android `slot_a`、9008 底座、fastboot（当前零写入） | 不在 macOS 根布局内 |

## 3. UFS Controller → Block Device 接入

### 3.1 固定版本与编译证据

- ShengUfsPort pin：`8f7ea0f20edef952a62233275c2e1ac659f281e2`；adapter 仅应用两个补丁：`port/tb321fu/patches/ufs/0013-tb710fu-sm8650-ufs4-irq-zerocopy.patch`、`0014-tb710fu-split-root-data-partition.patch`（`build-tb710fu-ufs-adapter.py:17-24`）。
- `patches/ufs/README.md` 仍写旧 pin `99d8bcd3…` 与 0001–0012 的说明；这是文档漂移，实际构建以 adapter+PATCHES 与 `source-storage/build-report.json` 为准。
- 构建产物：`libTb710fuSourceStorage.a` SHA `b0c899ac…`（2,023,424 B）；对象含 `IOBlockStorageDevice.late.o`、`NativeUfs.late.o`、`NativeRamBlock.late.o`、`SourceStorage.o`、`SourceRootPolicies.o`、`SourceRootBinding.o`、`BootWatchdogPolicy.o`、`verified_root.o`、`xnu_crypto.o`、`RootAnchor.o`。
- 主机测试（CI 报告）：`SmmuTakeover.cpp` PASS；`RootCommands.cpp` PASS（命令槽、descriptor、tag、retry、malformed DMA、bounds、short read、sense、quarantine、queue refusal、full-width DMA）。这些只证主机逻辑，不是 TB321FU 硬件资格。
- 集成报告：`linked_into_kernel=true`、`startup_reference_strong=true`、`startup_symbol_defined=true`、`late_metaclasses_verified=true`、`source_storage_selected=true`、`native_ufs_personalities_selected=false`、`runtime_qualified=false`、`root_policy_handoff_exercised=false`。

### 3.2 驱动栈与接口

| 层 | 模块 | 接口/符号 |
|---|---|---|
| Controller/PHY/GCC/SMMU | ShengUfs `NativeUfs.cpp`、`GccUfs.h`、`RootTransportLayout.h`、`SmmuTakeover.h` | UFS HC `0x01D84000`（0x3000）；GCC `0x00100000`（UFS 域 `0x77000`）；apps SMMU `0x15000000`（0xd0000）；stream `0x60`；`planUfsSmmu`、`hostStopQueue`、`hostIssue/hostAwait`、32 slot、write-combined request list、zero-copy PRDT、IRQ+hybrid poll |
| Block 基类 | IOStorageFamily `7edb88fb` `IOBlockStorageDevice.cpp`（改为 `UniXNUBlockStorageDevice` deferred 元类） | class size 校验；`reportWriteProtection=true`；write/format 返回 NotWritable |
| 集成/策略 | `SourceStorage.cpp`、`SourceRootPolicies.cpp`、`SourceRootBinding.cpp` | `native_source_storage_start`、`native_source_root_policies_load`、`native_verified_block_root_authorized`、`native_verified_block_manifest_sha384`、`native_verified_block_volume_device` |
| 分区/窗口 | ShengUfs `RootLayout.h`、`RootPublication.h` | GPT 解析、`gRootPartitionName`/`gDataPartitionName`、SHNGROOT 窗口、IOMedia 发布 |
| Data 稀疏块 | RamBlock `NativeRamBlock.cpp` | 读取 DBRDISK1；`native_ram_block_volume_seed`；`native_ufs_store_write*` 持久回调 |
| 根认证 | VerifiedRoot `verified_root.c`、`xnu_crypto.c`、`RootAnchor.c` | `vr_open_header`/`vr_open`、`verified_root_key[395]`、`vr_xnu_crypto`、`VROOTB01` bundle、`tb710fu::RootPolicyBundle` |

### 3.3 `native_source_storage_start` 精确顺序（源码 CONFIRMED）

仅在 boot-arg `native-source-storage=1` 时执行；由 XNU 补丁 `0006-tb710fu-source-storage-start.patch` 在 `bsd_init()` 的 `vfsinit()` 之后调用：

1. atomic gate `attempted`；打印 `TB710FU SourceStorage: gate-passed`。
2. `OSKextLoadKextWithIdentifier("com.apple.iokit.IOStorageFamily")`；失败 `panic(... IOStorageFamily load failed %x)`。
3. 查 `IOBlockStorageDevice` metaclass，校验 `getClassSize() == sizeof(IOBlockStorageDevice)`；失败 panic。
4. `native_source_root_policies_load()`（读 `/chosen/memory-map/RootPolicies` 16 B → `IOMemoryDescriptor::withPhysicalAddress` → `kmem_alloc(KMA_DATA)` → 拷贝 → `mach_vm_protect(VM_PROT_READ)` → `openRootPolicyBundle` 验证 `VROOTB01`）；失败 panic `root policy handoff authentication failed`。
5. `OSKextLoadKextWithIdentifier("com.apple.filesystems.apfs")`；失败 panic。
6. `OSMetaClass::preModLoad` → `source_storage_base_init()` / `source_storage_ufs_init()` / `source_storage_ram_init()` → `postModLoad`；失败 panic。
7. `serviceMatching("IOPlatformExpertDevice")` + `waitForMatchingService(5s)`；失败 panic `platform root unavailable`。
8. `native_ufs_source_create()` → `init()` → `attach(provider)` → `start(provider)`；任一步失败 panic 并带 `native_ufs_root_step`/`native_ufs_root_failure`。失败后不 detach/free（保留 DMA 状态，源码注释）。
9. 若 ADT `/chosen/memory-map` 存在 `PackedRAMDisk` 或 `RAMDisk`，则 `allocClassWithName("NativeRamBlock")` → `init`/`attach`/`start`；失败 panic。
10. `provider->release()`；打印 `started`。

### 3.4 NativeUfs::startRoot 预期路径（源码/文档 SUPPORTED；TB321FU 未实测）

1. 映射并验证 controller/GCC 电源与时钟状态（`hostBringUp` 先检查 GCC UFS PHY/分支状态，不接受固件非法状态）。
2. 映射 apps SMMU，`hostSnapshotOriginalQueue` 保存固件 HCE/HCS/UTRL/UTRLBA/UTRLBAU/UTRLCLR/UTRLRSR/UTRIE/UTRIS 等寄存器；规划 stream `0x60` 的 SMMU 槽位与 DMA 窗口（`planUfsSmmu(0x60, phys, kDmaBytes)`）。
3. 停止固件 idle 队列，编程新 request list（32 槽，写合并页）、UTRL 基址、使能 UTRL 中断，错误回滚前保持队列停止。
4. 唤醒并等待 LUN ready（START STOP UNIT / TEST UNIT READY，有界 spin/超时），读取容量、块大小、LUN 配置，确认 LUN0 logical block size（4096）。
5. `RootLayout` 解析 LUN0 GPT：读取 header/entries，CRC 与边界验证，查找名称等于 `gRootPartitionName` 的分区（boot-arg `tb710fu-root-partition`，默认 `"userdata"`；TB321FU 设 `"userdata"`）；`gDataPartitionName` 未设则默认同 root（`0014` 支持分离但不能与 root 重叠）。
6. `startRoot` 读取 SHNGROOT manifest，校验 magic `SHNGROOT`、version 1/2、window count、总大小、每个窗口名称（OS/SystemOS/App/OS.vroot/SystemOS.vroot/App.vroot）、1 MiB 对齐 offset、size、block size、flags、SHA-256、窗口不越界不重叠且位于分区容量内。
7. 通过 `IOStorageFamily` 发布 `IOMedia`（root 窗口只读；容量/块大小/BSD 属性/UUID；UUID 来自 APFS 容器卷，由 NativeUfs 读取/校验后设置；`RootPublication` 用 `waitForMatchingService` 等 root media 出现）。
8. 若 `RootPolicies` bundle 仅含 header（544 B/条），NativeUfs 必须读取并认证对应 `*.vroot` 表；认证通过后 `native_ufs_block_authenticates` 对相应媒体返回 1。
9. `NativeRamBlock` 发布 Data seed 的 `IOMedia`（UUID `A7B321F0…`），其 `native_ufs_store_write_cached`/FUA 写入 UFS store window（`data-persist=2`）。

## 4. 分区发现、SHNGROOT、APFS 与卷角色

### 4.1 GPT 几何（CONFIRMED）

- `port/tb321fu/board.toml [userdata]`：`first_lba=3613096`、`last_lba=60884986`、`lba_bytes=4096`；来源为实机 GPT 备份 `backups/TB321FU-ZUXOS-1.5.10.184/hw/gpt-layout.txt`。
- 容量 = (60,884,986 − 3,613,096 + 1) × 4096 = **234,585,665,536 B = 218.475 GiB**。
- 当前别名：`tb710fu-root-partition=userdata`（board.toml）；GPT 分区名仍为 `userdata`。`0014` 允许 `tb710fu-data-partition` 指向另一分区，但本设计不启用（见 §6）。

### 4.2 SHNGROOT v1 与 v2 布局

- 头部 4,096 B，零填充到 1 MiB；窗口按 1 MiB 对齐；首个窗口从 0x100000 开始。
- Header 字段（`docs/concepts/userdata.md`、`prepare_userdata_owner_policies.py`）：offset 0 magic `SHNGROOT`；8 version（1 或 2）；12 window count；16 total image bytes；24 起每项 128 B：name[32]、offset u64、size u64、block_size u32、flags u32、sha256[32]、reserved[40]；4064 处为 header[0:4064] 的 SHA-256。
- v1（CI run `50805173259` 基准）：3 个窗口，名称 `OS`、`SystemOS`、`App`，block_size 512，flags=1（只读）。
- v2（`prepare_userdata_owner_policies.py::build_userdata`）：在 v1 三个窗口后追加 `OS.vroot`、`SystemOS.vroot`、`App.vroot`，block_size 4096，flags=3；共 6 行（≤8 行上限）。
- `.vroot` 表大小 = 每 4 KiB 块 32 B：OS 3,538,432 blocks × 32 = 113,229,824 B；SystemOS 712,192 × 32 = 22,790,144 B；App 13,312 × 32 = 425,984 B；合计 **136,445,952 B = 130.125 MiB**（对齐后最终镜像约 17.7 GiB，INFERRED，需实际生成确认）。
- v2 头部 version=2、count=6、image_bytes=最终总长；各窗口偏移为 1 MiB 对齐；vroot 行紧跟三个 APFS 窗口。

### 4.3 APFS Container/Volume 与 root 匹配

- 三个 IPSW 磁盘镜像在 SHNGROOT 内按原样逐字节保存（`docs/concepts/userdata.md`）：OS 是系统卷完整镜像（Sealed: No，无 snapshot）；SystemOS 是 cryptex 系统卷；App 是应用 cryptex。
- Volume UUID（profile `[root]` 且 `scripts/policies/26C5035r/*/verification.json` 复核）：
  - OS：`84581E99-85BE-4957-AC53-2947E887B3E4`（image SHA `40d8282e…`；3,538,432 块）
  - SystemOS：`6678E466-2F88-4C56-9408-DC7361BAA0BA`（image SHA `14330ed9…`；712,192 块）
  - App：`F2AEA010-C8EB-4AF8-92A9-4B90781CD668`（image SHA `797bb1e0…`；13,312 块）
- Root 选择：`/chosen/root-matching`（`IOProviderClass=IOMedia`，`IOPropertyMatch/UUID=84581E99…`）；`boot-uuid` 与 `apfs-preboot-uuid` 均为 OS UUID，供 launchd 找 `/System/Volumes/Preboot/<UUID>`。
- `/chosen` 还含 `chip-id`/`unique-chip-id`、`amfi-only-platform-code=1`、`ephemeral-storage`、`lp-sip0=0`/`lp-sip1=1`、`crypto-hash-method=sha2-384` 等（均由 ADT 生成器写入；本轮 grep 确认存在）。
- Root 无 Apple seal：`vfs_mountroot` 挂只读 root 后 `FSIOC_KERNEL_ROOTAUTH` 会 EAUTH；`offline-owner-root-binding-audit.patch` 调 `native_verified_block_root_authorized(dev_t)`，为真才置 `native_owner_root_accepted=1`。`macos-read-only-system-volume.patch` 在 Data/firmlinks 就绪后令 `vfs.generic.apfs.rosp` 返回 2（否则 launchd `mount -P 2` 失败 66）。

### 4.4 验证策略（VerifiedRoot）

- 构建期（主机）：`scripts/policies/26C5035r/{OS,SystemOS,App}/manifest.header.bin`（544 B）+`trusted-key.bin`（395 B，RSA-3072 VROOTKEY，SHA `c2d8d462…`）；`build-tb710fu-source-storage.py::policy_bundle` 生成 `VROOTB01` 1,712 B（SHA `49da45a7…`），并校验 header 内 UUID/image digest/block count/generation/trusted-key digest 与 profile/verification.json 一致。
- 运行期：DarwinBoot 需 `kernel.macho.vroot` sidecar（≤128 MiB）与 `/chosen/memory-map/RootPolicies` 占位符；`SourceRootPolicies.cpp` 将 bundle 复制到内核只读内存；NativeUfs 再用 `vr_open`/`vr_open_header` + `verified_root_key` + `vr_xnu_crypto` 认证 `*.vroot` 表，并对每个 4 KiB 块校验。
- 当前缺口：ADT 无 `RootPolicies` 占位符（grep 计数 0）；payload FAT 无 `kernel.macho.vroot`；`OS.vroot` 等三表未生成（基准 userdata 只有 v1 窗口）。三者缺一，root 授权不可能通过；`SourceStorage` 在加载 APFS 前已 panic（SourceRootPolicies.cpp）。主机可用 1 B 小样本对 `openRootPolicyBundle` 做格式/边界单测（已有 `RootPolicyBundleTest.cpp`），但真实表需由 root 镜像窗口计算。

### 4.5 Data / Preboot / VM / Hardware / App cryptex 的顺序与字段（XNU 侧）

1. `bsd/kern/bsd_init.c::vfs_mountroot` → root 只读挂载 → root auth（`FSIOC_KERNEL_ROOTAUTH` EAUTH → owner 验证）→ `native_owner_root_accepted=1`。
2. `bsd/kern/kern_exec.c::load_init_program` → `load_init_program_at_path` → 在 exec 前调用 `native_owner_macos_data_prepare`（profile `macos-owner-data-firmlinks.patch`）：
   - `native_ram_block_volume_seed(XNU_OWNER_DATA_VOLUME_UUID, &device, device_path, ..., &base, &size, native_owner_data_seed_sha256)`；要求 size ≤1 TiB、4 KiB 对齐（`XNU_NATIVE_RAM_BLOCK=y`）。
   - 构造 mount args，挂载 Data 到 `/System/Volumes/Data`（`native_owner_data_stage` 1..5）。
   - `native_owner_data_firmlinks`：读 `/usr/share/firmlinks`，逐行 `source<TAB>relative` 通过 `vnode_setasfirmlink` 指向 `/System/Volumes/Data/<relative>`；要求 `/private` 成功；`native_owner_firmlink_count/skipped/status`。
   - 设 `native_owner_rosv_state=2`；`native_owner_macos_volume_group(sys,base,data)` 伪造 VolGroup 属性；`native_owner_macos_hardware_volume`（`/System/Volumes/Hardware` → `/private/var/db/hardware-volume`）；`native_owner_macos_vm_volume`（`/System/Volumes/VM` → `/private/var/vm`）；`native_owner_macos_materialize_library_apple`（把 `/System/Volumes/Data/Library/Apple` 从模板符号链接变为真实目录）。
   - `native_owner_macos_cryptex_view`：把 Data 上 `/private/var/ngpu/preboot` union 到 `/System/Volumes/Preboot`，再 bind `/System`、`/usr` 到 `/System/Volumes/Preboot/Cryptexes/OS/{System,usr}`；stage 1..5。
   - `native_owner_macos_app_cryptex`：按 App UUID 挂载已验证只读 APFS 到 `/System/Volumes/Preboot/Cryptexes/App`。
   - `native_owner_macos_boot_shims`（`apfs-boot-shim=1`）：把 Data 上 `/private/var/ngpu/bootshim` 的 `apfs_checkseal`/`apfs_boot_util` 只读 union 覆盖到 `/System/Library/Filesystems/apfs.fs/Contents/Resources`（其余工具保持原样；非 fatal，记录 stage/status）。
   - `native_owner_macos_gpu_addon`（`gpu-addon=1`）：`/private/var/ngpu/addons` 的 Metal bundle 覆盖 `/System/Library/Extensions`（非 headless 必需）。
   - 0010 插入的 `native_boot_watchdog_policy_apply`：设置 `disabled.plist`、探测 `/System/Volumes/Preboot/Cryptexes/OS` 与 `/System/Volumes/Preboot/84581E99-…`、修改 Data 上网络服务配置、写 `disable-watchdogd` 策略。
3. `load_init_program_at_path("/sbin/launchd")` → exec launchd。

## 5. 完整链路（UFS → GPT → SHNGROOT → APFS → root → Data）

```
UFS controller (HC 0x01D84000, GCC 0x00100000, apps SMMU 0x15000000, stream 0x60)
  -> NativeUfs::startRoot()
  -> queue takeover (32 slots, zero-copy PRDT, IRQ + hybrid poll)
  -> LUN0 capacity + 4 KiB LBS; GPT parse
  -> partition "userdata" (3613096..60884986, 218.475 GiB)
  -> SHNGROOT v2 at partition offset 0
       windows: OS (14,493,417,472 B) / SystemOS (2,917,138,432 B) / App (54,525,952 B)
                + OS.vroot (113,229,824 B) / SystemOS.vroot (22,790,144 B) / App.vroot (425,984 B)
  -> verify window SHA-256 + bounds; publish IOMedia (read-only, APFS volume UUIDs)
  -> IOStorageFamily partition scheme publishes OS / SystemOS / App volumes
  -> NativeRamBlock publishes Data seed IOMedia (UUID A7B321F0-...; 120 GiB logical; 8 extents)
  -> vfs_mountroot: /chosen/root-matching -> IOMedia UUID 84581E99-... -> rootdev
  -> mount APFS root read-only; FSIOC_KERNEL_ROOTAUTH -> EAUTH
  -> native_verified_block_root_authorized(rootdev) via RootPolicies + *.vroot tables -> accepted
  -> load_init_program -> native_owner_macos_data_prepare
       Data mount -> /System/Volumes/Data
       /usr/share/firmlinks (incl /private)
       rosp=2; VM/Hardware firmlinks; materialize Library/Apple
       Preboot union (Data addon) + SystemOS bind -> /System/Volumes/Preboot/Cryptexes/OS
       App cryptex -> /System/Volumes/Preboot/Cryptexes/App
       apfs-boot-shim -> addon apfs_boot_util over apfs.fs/.../Resources
  -> exec /sbin/launchd (PID 1)
```

## 6. 推荐设计与备选

### 6.1 方案 A（推荐）：现有 `userdata` 单分区，不改 GPT

- 分区对象：GPT 现有 `userdata`（3613096..60884986）。不改 GPT、不新建分区、不动 `slot_a`/`recovery_b`。
- Root 镜像：最终 `userdata-root-vroot-final.img` 为 SHNGROOT v2；约 17.7 GiB。写入后 `userdata` 起始 1 MiB 为 header，之后 OS/SystemOS/App + 三个 `.vroot` 表（≤17.74 GiB）。
- Data 持久化：`data-persist=2`，`log-reserve` 默认 1024 MiB；`NativeRamBlock` seed 逻辑大小 120 GiB，store window 位于 `userdata` 尾部、与 root 窗口及日志保留不重叠（`docs/concepts/userdata.md` 与 `0014` 的 disjoint 检查）。容量校验：root ≈17.74 GiB + Data 逻辑 store 窗口 + 1 GiB 日志 < 218.475 GiB；实际 store window 按 NativeRamBlock/RootLayout 几何验证（主机测试）。
- Boot args：`native-source-storage=1`、`native-ufs-root=1`、`tb710fu-root-partition=userdata`、`data-persist=2`、`apfs-boot-shim=1`（需 addon）、`disable-watchdogd=1`（需内核 0015 守卫）、`no_slto_panic` 等；不设 `tb710fu-data-partition`（默认同 root）。
- 优点：与现有 board.toml/GPT 备份、UniXNU profile、政策表、候选 builder 完全一致；避免 GPT 修改这一高危操作；恢复依赖现有备份/9008。
- 代价/风险：写入覆盖 `userdata` 全部内容（Android 数据丢失，用户声明无需保留）；写入 ~17.7 GiB 需单独授权、SHA 校验、失败时用 9008 底座恢复；root 与 Data 共用同一分区，依赖 NativeUfs 的 store window 边界校验。
- 主机检查（写前必须）：镜像 SHA、SHNGROOT v2 结构、vroot 表摘要与 header 一致、分区容量与 store window 几何、`data.dbr` UUID 与 `CONFIG_XNU_OWNER_DATA_VOLUME_UUID` 一致、`RootPolicies` bundle 与三个 header 一致。

### 6.2 方案 B（备选，暂不推荐）：root 与 Data 分离分区

- 需将现有 `userdata` 缩小并创建新 GPT 分区（例如 `unixnu-root` + `unixnu-data`），调用 `tb710fu-root-partition` + `tb710fu-data-partition`（`0014`）。
- 需 GPT 编辑/分区表写入，触发 AGENTS §4 单独授权、备份与恢复门槛；当前无必要（容量足够），且 TB321FU 无现成未分配 GPT 槽位（未经授权不得改 GPT）。列为后续可研究项，不作为 M1/M2 路径。

### 6.3 方案 C（开发/主机辅助 fallback）：只读 UFS 或主机镜像验证

- 在写入前，可先用主机单测/小型合成 SHNGROOT 验证 NativeUfs 解析边界（不冒充真镜像）；设备侧只读 UFS 探测需在零写入限制内由另一任务设计（当前禁止连接设备）。
- 若 UFS 接管失败：SourceStorage panic → PSCI 自动复位（已实机验证可达）；保持设备可恢复，不写入任何分区。
- 若 root 认证失败：`bsd_init` panic `rootvp not authenticated after mounting`；不得用 `amfi_get_out_of_my_way=1`/非授权 patch 跳过验证作为最终方案（仅诊断）。

## 7. 代码差距定位、主机测试与证据

### 7.1 代码级差距

| 差距 | 文件/符号/patch | 影响 | 建议 |
|---|---|---|---|
| ADT 无 `RootPolicies` 占位符 | `scripts/build_vendor_boot_b.py`（`minimal_dtb`/`devicetree.generate` 调用）、`port/tb321fu/tools/package_source_storage.py::extend_adt`（现绑定 TB710FU `BASE_ADT`/`ROOT_ADT` 哈希）、`SourceRootPolicies.cpp::native_source_root_policies_load` | `SourceStorage` 在 `root-policy-begin` panic | 为 TB321FU ADT 生成器增加 16 B 零值 `RootPolicies` 占位符；新建 TB321FU 专用校验（不照搬 TB710FU 哈希） |
| payload 无 `kernel.macho.vroot` | `scripts/build_vendor_boot_b.py`、`scripts/build_boot_payload_candidate.py`（FAT 文件列表仅 4 项）、`Tb710fuSourceStorage/README.md` | VerifiedRoot 无策略包，root 授权失败 | 用 `build-tb710fu-source-storage.py::policy_bundle` 产出 VROOTB01（1,712 B），加入 payload 并用 `readFile`/hash 校验 |
| 无 `*.vroot` 哈希表 / SHNGROOT v2 | `port/tb321fu/tools/prepare_userdata_owner_policies.py`（已实现 `build_userdata`/`normalize_existing`，默认 `--run-id 43724852936` 与 TB710FU `.work/root-policy-run-*`）、`tools/ci_userdata.py`、`.github/workflows/macos-userdata.yml` | NativeUfs 无块哈希表可认证；基准镜像只有 v1 | 适配工具到 TB321FU run `50805173259` 与 `scripts/policies/26C5035r`；计算/核对 hashes.bin 与 header 内 SHA；生成 v2 镜像并校验 SHA |
| 根镜像未落盘 | 设备 `userdata`（Android 数据）；`inputs/ci/userdata-50805173259/userdata-root-50805173259.zip`（本地 914,980,864 B 不完整） | `NativeUfs::startRoot` 找不到 SHNGROOT / 解析失败（INFERRED） | 获授权后下载完整 14.13 GB zip，解包 → v2 → 校验 → 单独申请写入 userdata |
| 无 `TrustCache`/`GpuAddon` | ADT grep 计数 0；payload FAT 无 `.trustcache`/`.gpuaddon`；`macos-apfs-boot-shim.patch`、`macos-owner-data-firmlinks.patch` | AMFI/Image4 缺信任输入；launchd mount-phase / Preboot view 失败风险 | 构建 owner trust cache bundle 与最小 bootshim/preboot（和/或 gpuaddon），补 ADT 占位符与 sidecar |
| UFS 无硬件资格 | `source-storage-integration.json` `runtime_qualified=false`、`root_policy_handoff_exercised=false`；`patches/ufs/README.md` 旧 pin | 不可宣称 UFS 可用 | 先主机测试与候选 manifest，再按零写入/单独授权设备验证 |
| `dram-size` 过宽 | `scripts/build_vendor_boot_b.py:minimal_dtb`、ADT `dram-base/dram-size` | 影响 pmap/`is_dram_addr` 及 0028 `ml_io_map` | A2 clean FDT 修正后再上存储链 |
| `0014` 默认数据分区 | `patches/ufs/0014`（`gDataPartitionName`） | 方案 A 不启用（默认同 root）；误设可能拒绝或越界 | 保持 `tb710fu-data-partition` 不设置；主机断言不重叠 |

### 7.2 主机测试计划（实施阶段应补齐）

1. **SHNGROOT/窗口**：小样本合成 v1/v2 镜像（不用真实 17 GB 数据冒充）；测试 magic/version/count/offset 对齐/越界/重叠/SHA 不符/窗口数 >8/名称重复；v2 中 `.vroot` 表长度与 manifest 一致。
2. **RootPolicies/DarwinBoot**：ADT 占位符存在且 16 B 零值；`vroot` bundle 文件长度/魔数/表项边界；`VROOTB01` 版本/计数/长度；`RootPolicyBundleTest`（已有，扩展 TB321FU 头）；负例：缺占位符、sidecar 截断、错 SHA、错 key digest、错 UUID。
3. **UFS 解析**：`SmmuTakeover` / `RootCommands`（已 PASS）扩展：32 槽边界、队列回滚、SMMU 冲突、PRDT 越界、LUN ready 超时、GPT CRC 错误、root/data 分区不重叠与容量（218.475 GiB）。
4. **Data/RamBlock**：DBRDISK1 头/逻辑大小/8 extents/边界；seed SHA `f00cb9e6…`；`data-persist=2` store window 与 root 窗口/日志保留不重叠；UUID `A7B321F0…` 与编译期一致。
5. **APFS/root 匹配**：ADT `root-matching` XML 解析出 `IOMedia`+OS UUID；`boot-uuid`/`apfs-preboot-uuid` 相等；`scripts/policies` header 与 profile image SHA/volume UUID/块数/世代一致。
6. **候选 manifest**：绑定 kernel.macho（`823d8b65…` 或更新）、ADT、`.vroot`、`data.dbr`、root image v2/`userdata-root.json`、UEFI boot image、boot-args、commit；
7. **设备侧（后续授权）**：第一阶段零写入 `fastboot boot` 取 XNU/storage 日志；第二阶段写入 `userdata` 与用户态启动需单独方案与授权；结论升级需原始日志与 SHA。

### 7.3 大型资产与授权（详见主报告 §5.10）

- 需要下载：`tb321fu-macos-userdata-50805173259` artifact zip（~14,135,017,540 B，14.13 GB；本地仅 914,980,864 B 不完整）→ 解包 base 17,603,493,888 B → v2 约 17.7 GiB；预计需 ≥40–50 GiB 临时空间。
- 需要用户确认：下载流量/磁盘与写入 `userdata` 是两次独立授权；写入前需精确镜像 SHA、分区 LBA 范围（3613096..60884986）、回退/紧急恢复方案（9008 底座、备份、slot `_a` 保持）。
- IPSW（`UniversalMac_27.3_26C5035r_Restore.ipsw`）精确大小未在仓库记录（UNKNOWN），如需本地取 trust caches 须单独确认；优先让 CI 产出小型 `.trustcache`/`.vroot` artifact。
- KDK/SDK：当前不需要下载；若后续本地 dext/kext 构建需另行确认。

### 7.4 证据等级

- UFS/SourceStorage 编译、对象哈希、host tests、强钩子集成：S0/S1（CI artifact）。
- ADT `RootPolicies`/`TrustCache`/`GpuAddon` 缺失、payload 4 文件、RootPolicies 判定逻辑：S0（源码 + grep/解析）；首个 panic：INFERRED。
- 基准 root 镜像大小/SHNGROOT v1 窗口：S1（`data-seed.json`、`ci_userdata.py` 注释、`verification.json`、`prepare_userdata_owner_policies.py`）；v2 大小与布局：INFERRED（按工具代码计算）。
- TB321FU 存储/root/APFS 设备证据：无（S2/S3 仅到 UEFI/DarwinBoot，与存储无关）。





