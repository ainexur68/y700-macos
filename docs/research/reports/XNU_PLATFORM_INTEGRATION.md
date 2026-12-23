# XNU_PLATFORM_INTEGRATION：XNU 平台服务、IOKit/Kext 与安全机制

> 任务：RESEARCH-MACOS-001 只读研究。设备 TB321FU / SM8650-AB。基线 commit `1fc0489`。分支 `research/macos-001`。
> 覆盖任务书 A（XNU 平台初始化）、D（Kext/DriverKit）、F（安全与系统完整性）。未操作设备，未下载大型资产，未修改 DarwinBoot/XNU 代码。
> 配套文档：MACOS_BOOT_CHAIN_RESEARCH.md、ROOT_STORAGE_AND_APFS_DESIGN.md、MACOS_USERSPACE_BOOT_PLAN.md、MACOS_SYSTEM_DEPENDENCY_MATRIX.md。

## 1. 结论摘要

1. 当前 macOS 27 基线采用“源码内核 + 原厂 kernelcache 预链接”的混合方式。源码是 `xnu-12377.121.6`（`ac9718fb…`），编译为 arm64e 4 KiB 内核；随后套用 162 个有序 patch，并把原厂 `26C5035r` KernelCache 的 88 个闭包组件（APFS、IOStorageFamily、AMFI、AppleImage4 等）prelink 进 `kernel.macho`。Apple 26C5035r 原内核是 `xnu-13432.60.57`，不是编译输入。
2. 最新 prelink 产物“可构建、可闭包检查”，但没有运行时资格。`kernel.json` 记录 `mapping_complete=true`、`runtime_qualified=false`、`loadable=false`、`missing_address_space="output collection"`。目前没有 S4/S5 设备文本证据。
3. TB321FU 的 Platform Expert 是“身份正确、硬件资源空壳”。ADT 身份（`Mac17,11`、`K114cAP`、35 个 `/product` 属性、`/chosen` 必填项）通过 `check_adt_identity.py`；但 `/arm-io` 没有任何子节点，缺 `/arm-io/intc` GICv3 与 `ranges`，`verify_adt.py` 失败。`ArmCpu` 无 GIC 资源可绑定，预计平台初始化失败或 panic（INFERRED，未上机）。
4. TB321FU 的 IOKit 接入目前是半手动路径。`SourceStorage.cpp` 与 `Macos27Services.cpp` 通过 `preModLoad`/`postModLoad` 手动注册元类，并手动执行 `NativeUfs` 的 `create/init/attach/start`。`CONFIG_XNU_NATIVE_UFS=n` 使自动 personalities 不存在（`native_ufs_personalities_selected=false`）；`/arm-io` 设备 nub 全缺，后续 EP-3 驱动无法走标准设备树匹配。
5. 当前安全模型是“开发型 owner-root”，不是 Apple Secure Boot/seal。`ENABLE_SECUREBOOT=0`、`SHIP_MODE=FALSE`、候选镜像 `signing_performed=false`；root 只读但没有 Apple seal（profile：`Sealed: No, no snapshot`），以 VerifiedRoot 块校验替代；`lp-sip1=1` 放行 unauthenticated root。当前缺少 `TrustCache`/`.trustcache`、`RootPolicies`/`.vroot`、`GpuAddon`/`.gpuaddon`，安全链未成立；`SourceStorage` 在 `root-policy-begin` 读不到 `RootPolicies` 会 panic（源码推导）。
6. Kext/DriverKit 仅支持“预链接 + 极少数内核侧动态加载”。DarwinBoot 拒绝 staged kext（`KextCount!=0`）；XNU 仅能用 `OSKextLoadKextWithIdentifier` 加载预链接的 `IOStorageFamily`/`apfs`/`IOCryptoAcceleratorFamily`。没有 System KC，没有 kextd；系统 dext 依赖预链接的 kernel half 与 owner-root authenticated-open 放行。

## 2. XNU 构建、配置与闭包

### 2.1 固定输入（CONFIRMED，来自 profile 与 CI artifact）

| 项 | 值 | 证据 |
|---|---|---|
| OS profile | `macos-27.3-26C5035r`；`xnu_version=12377.121.6`；`xnu_revision=ac9718fb1af618d5ce8678d0dc6e8a58f252216f`；`target="macosx"`；`driverkit_tag=12377.121.6`；`trustcache_tag=8796.101.5` | `upstream/UniXNU/profiles/os/macos-27.3-26C5035r/profile.toml` |
| Apple 26C5035r 原内核 | `xnu-13432.60.57`（只作 KernelCache/kext/trustcache 二进制输入） | profile 注释；`Tb710fuSourceStorage/README.md:147-150` |
| KernelCache SHA-256 | `d1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9` | profile `[kernel.prelink]`；`kernel.json.inputs` |
| 架构与页表 | arm64e、4 KiB 页、BCM2837 配置；链接基址 `0xfffffff007004000`；prelink `slide=0` | `docs/xnu/source-and-patches.md`；`build-prelink.log` |
| Patch 顺序 | arch xnu series → device pre-os → os xnu series → device xnu core → device gpu-abi | `board.toml`；`status.json` |
| 实际应用数 | 162 = 125（xnu-12377 基线/arch/os）+ 1（pre-os）+ 29（板级 core）+ 7（板级 gpu-abi） | `inputs/ci/prelink-51116968945/xnu-patches.list`（本轮统计） |
| Prelink 产物 | `kernel.macho` 143,278,080 B；SHA-256 `823d8b65…740b3`；MH_FILESET；CPU subtype `0xc0000002` | `build-result.json`；`kernel.json` |
| 闭包 | 88 个组件；`early_security_init` AMFI=`0xfffffe0009840dd4`；`missing={}`；`stubbed={}`；7 个 personality 被丢弃 | `kernel.json` |
| 运行资格 | `mapping_complete=true`；`runtime_qualified=false`；`loadable=false`；`missing_address_space="output collection"`；`hardware_boot_verified=false` | `kernel.json`；`build-result.json` |
| 子系统报告 | CDC `transport_linked=true` 但 `live_log_linked=false`、`cdc_enumeration_verified=false`；storage `linked=true` 但 `runtime_qualified=false`、`root_policy_handoff_exercised=false`、`native_ufs_personalities_selected=false`；`l2-gpu-verify.json=PASS` | `build-result.json`；`source-storage-integration.json`；`usb-cdc-integration.json` |

### 2.2 当前 defconfig 与强链 archive（以原始文件为准）

- 文件：`port/tb321fu/configs/tb321fu_macos_defconfig`。
- 启用：`CONFIG_XNU_BUILD_ARCHIVES=y`、`CONFIG_XNU_KERNEL_CHAINED_FIXUPS=y`、`CONFIG_XNU_DT_PANIC_REGION=y`、`CONFIG_XNU_SOURCE_STORAGE=y`、`CONFIG_XNU_NATIVE_RAM_BLOCK=y`、`CONFIG_XNU_OWNER_ROOT_AUDIT=y`、`OWNER_ROOT_TRUST=y`、`OWNER_CACHE_MOUNT=y`、`OWNER_CACHE_STARTUP=y`、`OWNER_BOOT_MANIFEST=y`、`OWNER_DATA_MOUNT=y`、`OWNER_UNION_SYSTEMOS=y`。
- Data UUID：`CONFIG_XNU_OWNER_DATA_VOLUME_UUID="A7B321F0-8650-4D27-9A01-26C5035F0001"`。
- 禁用：`CONFIG_XNU_NATIVE_UFS=n`、`CONFIG_XNU_VERIFIED_ROOT_PROBE=n`、`CONFIG_XNU_BOOT_PROGRESS=n`、`CONFIG_XNU_NATIVE_ADRENO=n`、`CONFIG_XNU_NATIVE_LEGACY_DISPLAY=n`。`CONFIG_XNU_SOURCE_STORAGE_TABLES` 未设置（v2 `.vroot` 对象识别是否依赖它，需主机核对 ShengUfs 源码）。
- `CONFIG_XNU_EXTRA_CFLAGS`：`-DXNU_TB710FU_SOURCE_STORAGE=1`、`-DXNU_TB710FU_CDC=1`、`-DXNU_TB710FU_OWNER_AUTH_OPEN=1`、`-DXNU_TB710FU_MACOS27_SERVICES=1`、`-DXNU_TB710FU_INPUT=1`、`-DXNU_TB710FU_GPU_ABI=1`、`-DXNU_TB710FU_A750=1`、`-DXNU_TB710FU_POWER=1`、`-DXNU_TB710FU_OTG=1`、`-DXNU_TB710FU_EARLY_LOG=1`。
- `CONFIG_XNU_EXTRA_LD_ARCHIVES` 强链：`tb710fu-cdc-log`、`tb710fu-source-storage`、`tb710fu-macos27-services`、`tb710fu-gop-display`、`tb710fu-a750`、`tb710fu-power`、`tb710fu-otg`、`tb710fu-input`。另含 `build-corecrypto-14.py`、`component:ArmDTPlatform`、`component:ArmCpu`、`build-tb710fu-armcpu.py`、`build-libpthread-kernel.py`。
- 注意：defconfig 从 TB710FU 派生，大量 `tb710fu-*` 开关与参数保留。`CONFIG_XNU_CRYPTO_BOOTSTRAP` 在板级 defconfig 为 `"source"`，在 `resolved.config` 同时出现 `"prelinked"`（profile）与 `"source"`（defconfig）；实际合并优先级需以 `status.json` 为准（UNKNOWN，不影响本文其余结论）。
- `kernel.json.personalities_dropped` 含：`com.apple.iokit.IOAccessoryManager`、`IOPCIFamily`、`IOSerialFamily`、`IOSkywalkFamily`、`AppleUSBHostMergeProperties`、`com.apple.security.Image4`、`AppleUSBHostPlatformProperties`。这些原厂 kext 的 personalities 被剪裁，相关外设/网络功能不可假定存在。

## 3. Platform Expert、ADT、CPU/IRQ、VM/pmap、SMP

### 3.1 平台识别与匹配

- `armvirt-platform-personality.patch` 在 `iokit/KernelConfigTables.cpp` 中加入 personality：`ArmCpu`（`IOProviderClass=IOPlatformDevice`，score 2000）、`ArmDTPlatform`（`IOProviderClass=IOPlatformExpertDevice`，`IONameMatch='device-tree'`，score 5000）、`ArmVirtPlatform`（`linux,dummy-virt`，当前 `CONFIG_XNU_ARMVIRT_PLATFORM=n`）。
- `ArmDTPlatform` 要求顶层 `/chosen`、`/cpus`、`/arm-io`、`/defaults`、`/options`，且 `/chosen` 必须有可用 CHRP NVRAM proxy；缺一即 `configure()` 失败。证据：`upstream/UniXNU/docs/porting/device-tree.md:139-166`、`docs/drivers/arm-dt-platform.md`。
- TB321FU 当前 ADT（17,308 B，`inputs/vendor_boot_b/stage1-gop-safe-packed-auto/kernel.macho.adt`，SHA `d61eff52…`）：
  - root：`model=Mac17,11`、`target-type=K114c`、`target-sub-type=K114cAP`、`compatible=K114cAP\0lenovo,tb321fu`、`manufacturer=Apple Inc.`、`secure-root-prefix=md`。
  - `/product`：35 个属性（`fdr-product-type=Mac17,11` 等）。
  - `/chosen`：`random-seed`、`dram-base=0x80000000`、`dram-size=0xC000000000`、`nvram-bank-size`/`nvram-bank-count`/`nvram-proxy-data`、`osenvironment=main`、`root-matching`（UUID `84581E99-85BE-4957-AC53-2947E887B3E4`）、`boot-uuid`、`apfs-preboot-uuid`、`chip-id`、`unique-chip-id`、`amfi-only-platform-code`、`ephemeral-storage`、`crypto-hash-method`。
  - `/cpus`：8 个 `cpuN`（`minimal_dtb` 生成）；`/psci` method=`smc`；`/arm-io` 无子节点；`/defaults`（`insecure_hpr=1`、`fp-identity-scrambler-version=2`）；`/options`（NVRAM 代理数据）；`/product`。
  - **缺失**：`/arm-io/intc` 与 `/arm-io/ranges`。`verify_adt.py` 对当前 ADT 输出 `FAIL: /arm-io/ranges missing SM8650 GIC physical window 0x17000000`、`expected exactly 1 /arm-io/intc node, found 0`。
- GIC 设计值（TB321FU/armada DTS、`verify_adt.py`、`package_source_storage.py:GIC_RANGES` 一致）：distributor `0x17100000+0x10000`、redistributor `0x17180000+0x200000`、`redistributor-stride=0x40000`、`#interrupt-cells=3`、`compatible='arm,gic-v3'`。`package_source_storage.py::add_device_gic()` 有投影实现，但绑定 TB710FU FDT SHA 与 `BASE_ADT`/`ROOT_ADT`/`ROOTED_*` 哈希，且 `build_vendor_boot_b.py`/候选构建器未调用；TB321FU 需要新哈希与接入。
- CPU/时基：`minimal_dtb` 的 synthetic fallback 曾写入 `timebase-frequency=24000000` 和重复 affinities `[0x100,0x100,0x200×5,0x0]`，并错误地由 affinity 推断 P/E；该 ADT 不可作为硬件证据。`Tb710fuCpuFreq.cpp` 注释中的 `0x000..0x700` 仅为 source-level expected map。实机 CPU part 记录 `0xd80×2 + 0xd81×5 + 0xd82×1` 不等同于 MPIDR affinity。MPIDR/cluster 真实映射未用 clean FDT 核对（A2 阻塞）。
- 内存字段：`dram-base=0x80000000`、`dram-size=0xC000000000`（768 GiB）来自 `scripts/build_vendor_boot_b.py:minimal_dtb()` 固定值；XNU `is_dram_addr()`/pmap 边界将过宽。正确值需要 clean live FDT（A2 BLOCKED，禁止猜改）。`darwinboot-memory-size=0x140000000`（5 GiB）是 DarwinBoot 窗口请求。

### 3.2 Mach/BSD/VM/pmap/ARM64

- 4 KiB arm64e：`native-4k-bootstrap-capacity.patch`；板级 `0004-native-4k-bootstrap-pool-9g.patch`（bootstrap pool 22 页，支持 ≤9 GiB window）；`0008-tb710fu-prelink-overlap-no-hint.patch`（fileset 嵌套 TEXT 与 PRELINK_TEXT 的 granule hint 一致性）；`zzx-pmap-sync-64bit-pa.patch`（>4 GiB PA）。
- User VA：板级 `0011-tb710fu-macos-user-va-pmap.patch` 对 `arm64e && !16K && XNU_TARGET_OS_OSX` 定义 `TB710FU_ARM64E_4K_USER_VA=1`，`T0SZ_BOOT=17`（47-bit TTBR0）、`T1SZ_BOOT=26`（38-bit TTBR1），增加 `tb710fu_bootstrap_user_l0` L0 root 与 `tb710fu_kernel_pt_attr`。这是 macOS 27 用户指针 ABI 的前置。
- 物理窗口：`window-memory-excluded-ranges.patch` 读取 `darwinboot-memory-excluded` 并裁剪到 `[gPhysBase, span_end)`，从空闲链表/线性页数组排除并在 physmap 留洞；`window-outside-memory-adoption.patch` 处理 span 外内存。T5 评估指出 `0xA2000000` 位于高 bank 5 GiB 窗口外约 32.47 GiB，不能用 `phystokv`，需显式 `ml_io_map`（0028）或其他落点。
- 启动路径：`start_first_cpu`（MMU off，建 V=P/KVA bootstrap 表与 47-bit L0，开 SCTLR）→ `arm_init`（`PE_init_platform`、timebase、`arm_vm_init`）→ `serial_init`、`kernel_startup_initialize_upto(STARTUP_SUB_KPRINTF)`、`kprintf("kprintf initialized")`。
- Early marker 与 trap：`0027` entry（seq01，MMU-off）；`0029` mmupre（seq02，物理 byte-store）；`0028` postvm/kprint（seq03/04，`ml_io_map`）；`0030` armini/bsdini（seq05/06）。六阶段固定 42-byte XNUMARK1 v2 已通过 host 与 pinned-source patch-apply tests。`0029` 还将 `LowExceptionVectorBase` 16 槽与早期陷阱改为 PSCI `SYSTEM_RESET`（清 x1-x3），增加 Blue / Yellow checkpoint 与 `tb321fu-early-reset=1|2`。设备侧仍无 raw marker dump，只有自动复位恢复证据。
- 风险：0027 依赖 `SFLAGS_GEN` 转发（已在 0029 补）；0028 的 `ml_io_map` 映射属性、缓存/屏障未在 TB321FU 实测；`dram-size` 过宽可能使 `is_dram_addr` 把不存在地址当 DRAM（所有依赖它的 `ml_io_map`/pmap 路径需在修正后复核）。

### 3.3 Scheduler / SMP / 异常

- 默认 board boot args 包含 `smp=1`、`armcpu-edge=1`、`armcpu-spi-ipi=1`、`armcpu-self-ipi=1`、`timebase-hz=24000000`、`timebase-user=1` 等；其中 24 MHz 是未在硬件验证的用户态目标覆盖。`xnu-early-minimal` profile 不启用 timebase 覆盖，首轮不应继承默认 board 的该参数。
- SMP：`0009-tb710fu-smp-secondary-reset-vector.patch`、`gpu-abi/0004-tb710fu-smp-secondary-ttbr-clean.patch`。ArmCpu archive 由 `build-tb710fu-armcpu.py` 从 `Tb710fuArmCpu@071fc8ef` 生成，加入 GICv3 LPI 分类/分发、EOIR1（LPI 也 EOI）、PSCI idle/sleep 调整。ArmCpu 需 GIC 资源；当前 ADT 缺 `intc`（INFERRED 失败）。
- Edge scheduler：`0023-tb710fu-amp-edge-scheduler.patch`（`sheng-edge-prime-cpu` 等一系列 SM8550 参数）。TB321FU 仅设 `armcpu-edge=1`，未设 `edge-prime-cpu` 等；其适用范围需结合 TB321FU CPU 拓扑评审。
- 异常：0029 之前 `LowExceptionVectorBase` 为 `b .` 死循环；现在 trap/早期失败走 PSCI 复位（有界恢复，符合 AGENTS §4）。`0014-tb710fu-panic-cdc-persist.patch` 依赖 CDC（TB321FU 未枚举）；`0025-tb710fu-platform-sleep.patch`/`0007-tb710fu-cdc-start.patch` 属外设/调试路径。

### 3.4 平台缺口表

| 缺口 | 级别 | 处理建议 / fallback / 测试 |
|---|---|---|
| `/arm-io/intc` 与 GIC `ranges` 缺失（verify_adt FAIL） | BLOCKED（主机可修） | 重写 `add_device_gic` 为 TB321FU FDT 哈希并接入 `build_vendor_boot_b.py`；加 verify_adt/check_adt 单测与负例；修前不能验证 XNU 平台初始化 |
| `/arm-io` 无设备子节点，IOKit nub=0 | BLOCKED（设计/实施） | 先补 `intc`；其余 SoC 设备 nub 按 EP-1/EP-3 资源清单逐项转 ADT（不得照搬 TB710FU） |
| CPU MPIDR/affinity 拓扑未与 clean FDT 对账 | BLOCKED（A2） | 获取无误码 live FDT（UEFI 侧 dump 或授权只读路径）；不猜值 |
| `dram-size=0xC000000000` | BLOCKED（A2） | 同上；修正后重跑 pmap/window 静态断言与 QEMU |
| 无 BootProgress（`CONFIG_XNU_BOOT_PROGRESS=n`） | P1（主机） | 评估 BootProgress archive 接入与 0010/0012 依赖；非首轮阻塞 |
| `tb710fu-*` 参数/edge scheduler 未在 TB321FU 验证 | P2 | 保守返回 `armcpu-edge=0/1` 对比；逐项启用 |

## 4. DarwinBoot / ADT / boot-args 与 Kernel Collection 契约

1. **boot_args**：DarwinBoot 在 5 GiB 窗口内构造 `DARWIN_BOOT_ARGS`（rev 2/version 2）。关键偏移（`BootArgs.h`）：`Video@0x28`、`DeviceTree@0x60`、`CommandLine@0x6c`（1024 B）、`MemorySizeActual@0x478`、`sizeof=0x480`。`DeviceTree` 是 ADT 的内核 VA（`Kernel.Base + TreeAddress - Address`），长度 17,308 B；`CommandLine` 为 UTF-16 转 ASCII（当前 r1-auto 1001 B）。`x0` 传 args PA。
2. **ADT 运行时填充**：DarwinBoot 在 `ExitBootServices` 前把 `RAMDisk`/`PackedRAMDisk` 写为 `{RamdiskAddress, KeepPacked ? RamdiskSize : RamdiskBytes}`；当 sidecar 存在时写入 `TrustCache`/`GpuAddon`/`RootPolicies`；重填 `darwinboot-memory-excluded`/`darwinboot-memory-outside`（各 64×16 B）与 `darwinboot-loader-inputs`。输入存在但 ADT 无对应占位符会返回 `EFI_COMPROMISED_DATA`。当前 ADT 有 `PackedRAMDisk`，无 `RootPolicies`/`TrustCache`/`GpuAddon`，且没有对应 sidecar。
3. **入口寄存器/状态**：`x0=ArgsAddress`、`x1=Address+Kernel.Entry-Kernel.Base`（entry PA）、`x2=Address`、`x3=WindowSize/HeadSize`、`x4=Video[0]`、`x5=Video[2]*Video[4]`；EL1、MMU/cache off、IRQ masked。XNU `start_first_cpu` 读 `boot_args` 的 physBase/virtBase/memSize/memSizeActual 建 bootstrap 表；`darwinboot-memory-excluded` 由 `arm_vm_init`（`arm_vm_excluded_init`）消费。
4. **Kernel Collection**：`kernel.macho` 为 MH_FILESET（filetype 12），entry `com.apple.kernel`；`kernel.json` 记录 88 闭包组件、7 个 dropped personality、`early_security_init`；`kernel.map.json` 记录 32 个符号映射/来源（以文件为准）。`kernelcache_sha256` 把源码内核绑定到 26C5035r 原厂 kext ABI。
5. **manifest/报告**：`build-result.json`、`source-storage-integration.json`、`usb-cdc-integration.json`、`l2-gpu-verify.json` 与 `kernel.json` 共同构成候选 manifest 输入；现有报告明确 `hardware_boot_verified=false`、`runtime_qualified=false`、`loadable=false`。

## 5. IOKit matching / provider / nub / service lifecycle

### 5.1 生命周期

- 正常路径：XNU 初始化 IOKit → 创建 `IOPlatformExpertDevice` → 匹配 `ArmDTPlatform`（`IONameMatch='device-tree'`）→ `ArmDTPlatform::configure()` 检查 ADT 顶层节点与 NVRAM proxy → 为 `/cpus` 每个 CPU 与 `/arm-io` 每个子节点发布 nub（`IOPlatformDevice`）→ `ArmCpu` 等 personality `probe → start → registerService` → 消费者 `waitForMatchingService`。
- TB321FU 现状：`/arm-io` 无子节点，故无 `IOPlatformDevice` SoC nub；`/cpus` nub 存在但 GIC/timer 资源无描述；`ArmCpu` 无 GIC 资源可绑定（INFERRED 平台初始化失败）。
- 板级手动路径（`SourceStorage.cpp::native_source_storage_start`）：`OSKextLoadKextWithIdentifier("com.apple.iokit.IOStorageFamily")` → 查 `OSMetaClass::getMetaClassWithName("IOBlockStorageDevice")` 并校验 class size → `native_source_root_policies_load()` → `OSKextLoadKextWithIdentifier("com.apple.filesystems.apfs")` → `preModLoad` → 调用 `source_storage_base_init()`、`source_storage_ufs_init()`、`source_storage_ram_init()` 注册 deferred 元类 → `postModLoad` → `serviceMatching("IOPlatformExpertDevice")` + `waitForMatchingService(5s)` → `native_ufs_source_create()` + `init/attach/start` → 若 ADT 有 `PackedRAMDisk`/`RAMDisk`，则手动 create `NativeRamBlock` 并 `init/attach/start` → 每个步骤用 `printf` 输出 `TB710FU SourceStorage: ...` 文本 checkpoint。
- `Macos27Services.cpp::native_tb710fu_services_start()`：等待 `IOResources`（5s）；`installRamNvram(resources)`（创建 `Tb710fuRamNVRAMController`，挂 `resources`，把 `IODTNVRAM` 恢复为 `/options`）；注册 `AppleKeyStore`（`NativeKeyStoreEvents`）、`SoftwareAES`（`NativeAES`，需 `IOAESAccelerator` metaclass size `0x120`）、`Battery`、`OTG`、`Audio` 元类；随后启动可选 weak 函数（ethernet/wifi/bt/input/GPU firmware/ADSP/audio/iris33/battery/sensors/otg/camera/display）；写 `NativeSandboxGrantProcess` 白名单。
- 缺口：UFS 不使用 IOKit personality（`CONFIG_XNU_NATIVE_UFS=n`，`native_ufs_personalities_selected=false`）；5 s 超时是硬编码等待，`IOPlatformExpertDevice`/`IOResources` 未发布即 panic 或降级；`/arm-io` 0 nub 削弱 EP-3 标准匹配；`Macos27Services` 中大量 TB710FU 专有行为在 TB321FU 为 stub/weak 缺失或未验证。

### 5.2 ADT 到驱动的字段契约

| 驱动/阶段 | 需要的 ADT 字段 | 当前 TB321FU 状态 |
|---|---|---|
| ArmDTPlatform | `/chosen`（random-seed、chip-id、unique-chip-id、osenvironment、boot-uuid、apfs-preboot-uuid、root-matching、dram-base/size、darwinboot-memory-size、amfi-only-platform-code、ephemeral-storage、crypto-hash-method、NVRAM proxy 四属性{size,count,current-bank,proxy-data}）、`/cpus`、`/arm-io`、`/defaults`、`/options`、`/product` | 除 `/arm-io` 硬件子节点外均有；`/chosen` 无 `boot-manifest-hash`（是否必需 UNKNOWN）；NVRAM proxy 有 |
| ArmCpu/GIC | `/cpus` 各 CPU 的 `reg`（MPIDR）、`compatible`、`timebase-frequency`、cluster type；`/arm-io/intc`（`arm,gic-v3`、`#interrupt-cells=3`、`redistributor-stride=0x40000`、`reg`）；`/arm-io` ranges/address/size cells | `/cpus` 有（拓扑待 clean FDT）；`/arm-io/intc` 与 ranges 均缺失 |
| Storage/UFS | `qcom,sm8650-ufshc` 兼容匹配（`0013` patch）、GCC/SMMU 常量；当前走手动 attach，不依赖 DT nub | ADT 无 UFS 节点；`NativeUfs.probe` 未由 IOKit 匹配；启动依赖硬编码常量 |
| 其他 EP-3 | arm-io 下 DPU/GPU/PCIe/SPI/I2C/USB 等节点 | 全部缺失（仅供后续 EP-3 规划） |

## 6. Kext / DriverKit 加载、依赖、签名与版本

### 6.1 当前机制

1. **预链接（默认路径）**：`kits/XnuPrelink/emit_prelink.py` 读取原生 kernel 与原厂 KernelCache 的 `__PRELINK_INFO`，按 profile `[kernel.prelink] roots` 选择 88 个组件（含 `com.apple.filesystems.apfs`、`com.apple.iokit.IOStorageFamily`、`com.apple.driver.AppleMobileFileIntegrity`、`com.apple.security.AppleImage4`、`com.apple.driver.AppleCredentialManager`、`com.apple.driver.AppleFDEKeyStore`、`com.apple.driver.driverkit.serial`、`com.apple.UVCService` 等），复制段到 `__PRELINK_TEXT` 等 coalesced 段，重定位并写 `kernel.macho`。Apple kext 二进制不变，运行期安全验证依赖 trust cache 与 AMFI。
2. **运行时动态加载**：shipped DarwinBoot 只接受 `KextCount=0`（`docs/drivers/kexts.md:127`）；`KextCount!=0` 会拒绝。XNU 内只有预链接的 `com.apple.iokit.IOStorageFamily`、`com.apple.filesystems.apfs`、`com.apple.iokit.IOCryptoAcceleratorFamily` 等可通过 `OSKextLoadKextWithIdentifier()` 加载；没有 System KC，也没有用户态 kextd 可加载缺失 kext。
3. **DriverKit/dext**：系统 dext 依赖预链接的 kernel half（profile 显式包含 `com.apple.driver.driverkit.serial`、`com.apple.UVCService`，并注明无 System KC 时缺失 driverkit kext 会让 IOKit matching 悬挂）。`kernelmanagerd` 通过 `openat_authenticated_np` 实现 dext，APFS 对无 Apple seal 的 owner root 返回 `EAUTH`，因此需要 `macos-owner-root-authenticated-open.patch` 与 core `0001-tb710fu-gate-owner-authenticated-open.patch`（受 `XNU_TB710FU_OWNER_AUTH_OPEN=1` 门控）。放行仅当 `native_owner_root_accepted` 且 vnode 位于已验证只读 root mount；其余保持 EAUTH。
4. **签名与版本**：原始 kext 版本/ABI 由 `kernelcache_sha256=d1003b…` 与 profile（`xnu-12377.121.6`、`driverkit_tag=12377.121.6`、`trustcache_tag=8796.101.5`）锁定；4 KiB 内核使用 `native-4k-signature-hash-cache.patch`，把 16 KiB CodeDirectory 块哈希派生为 4 KiB 页哈希供 `cs_validate_page` 使用（`docs/concepts/security.md`）。AMFI 策略由 `early_security_init` 调用 `AppleMobileFileIntegrity`、ADT `amfi-only-platform-code=1` 与 trust cache bundle（Static/System/App）组成。
5. **缺口**：
   - 无 `TrustCache` 占位符与 `.trustcache` sidecar → trust cache 输入缺失，AMFI/Image4/用户态代码签名链不成立（INFERRED）。
   - 无 `RootPolicies` 与 `.vroot` → `SourceStorage` 在读 APFS 之前/根授权时 fail-closed。
   - 无 `.gpuaddon` → NativeMetal 用户态 bundle 不存在（headless 不阻塞，GPU 后续必需）；无 owner `apfs_boot_util` shim → launchd mount-phase 风险。
   - 无真实动态 kext/DriverKit 实机证据；自研驱动目前采用内置 archive（`SourceStorage`、`Macos27Services`）而非 kext/dext。
   - `no-lc=1`（core `0021`）放宽非平台 ad-hoc 进程的 library validation，仅调试使用；安全策略需评审。

## 7. 安全与系统完整性

### 7.1 当前状态（源码/配置 CONFIRMED；设备未验证）

| 机制 | 当前配置或代码 | 含义 |
|---|---|---|
| Secure Boot / 镜像签名 | `[firmware.defines] ENABLE_SECUREBOOT="0"`、`SHIP_MODE="FALSE"`、`MEMORY_PROTECTION="TRUE"`；候选 `signing_performed=false`；设备 BL 已解锁 | 开发型启动；无 AVB/签名链强制；不可宣称 Secure Boot |
| 内核/ADT 校验 | DarwinBoot 校验 Mach-O/ADT/sidecar 结构、LZMA、窗口、boot_args；无代码签名强制 | 依赖 ADT/占位符/RootPolicies 与 VerifiedRoot |
| SIP / boot policy | ADT `lp-sip0=0`（SIP 保护全开）、`lp-sip1=1`（`CSR_ALLOW_UNAUTHENTICATED_ROOT`） | root 无 Apple 签名/seal；authenticated-root 关闭 |
| AMFI | `early_security_init=AppleMobileFileIntegrity=0xfffffe0009840dd4`；`amfi-only-platform-code=1`；`0021` `no-lc=1` 仅调试；`vmm-hide=adid,fairplayd,fairplaydeviceidentityd,akd`；`acm_fastsim=1`；`aks=1`、`aks-sls=3` | 无 SEP；软件凭据/KeyStore；`security-services.md` 建议 macOS 省略 `aks-sls=3` 以保持 unlocked；当前沿用 TB710FU 值 |
| Rootless / seal | root 只读无 seal（profile `Sealed: No, no snapshot`）；`native_verified_block_root_authorized` 块校验；`macos-read-only-system-volume` 设 `native_owner_rosv_state=2`；`gpu-abi/0003` 传播 bindfs rootless label；`macos-owner-volume-group` 伪造 `VolGroupUUID/Role` | 以 owner VerifiedRoot 替代 Apple seal；**当前 RootPolicies/.vroot 缺失 → 授权不成立** |
| FSIOC auth / launch constraints | `gpu-abi/0006`、`offline-owner-root-binding-audit`、`macos-owner-root-authenticated-open` 仅对已验证只读 APFS 卷放行；Data/可写/未验证卷保持强制 | 安全边界与 VerifiedRoot 真实认证绑定；失败为 fail-closed panic |
| 更新 / 恢复 | 无 macOS Recovery 卷、无 seal/OTA；root 是固定 OS 镜像窗口；更新须重建 root image + vroot + policies 并重写 userdata | 恢复依赖 Android `_a`、9008 底座、fastboot；写入 userdata 需单独授权 |

### 7.2 必须满足与可替代路径

- **首轮/第二阶段必须满足（开发型验收）**：
  1. ADT 身份/内存/根匹配正确，GIC 与 CPU 资源补齐；
  2. `RootPolicies` + `.vroot` 完整且通过 VerifiedRoot 校验（`vr_header`、`verified_root_key`、`vr_xnu_crypto`）；
  3. `root_match_volume_uuid` 等于 OS 窗口 UUID `84581E99…`；Data seed UUID 等于 `CONFIG_XNU_OWNER_DATA_VOLUME_UUID`；
  4. `amfi-only-platform-code=1` 与 `early_security_init`；至少 Static trust cache 可用，以便 launchd 与 dyld 基础校验；
  5. `lp-sip1` + owner-root 放行仅限已验证只读 root，不放行 Data；
  6. `data-persist=2` 且持久写入不污染只读 OS 窗口。
- **可研究替代路径（非首轮阻塞）**：
  - Secure Boot/AVB：当前未签名/解锁 BL 是 bring-up 阶段事实；如需可研究 AVB 签名与回滚保护，但不得把开发镜像称为 Secure Boot。
  - 无 SEP 的 Keychain/Apple ID/FairPlay：`AppleKeyStoreState` 软件 key wrapping + `SoftwareAES` + `owner-compat-inject`（`ids-compat`/`music-bridge`/`airdrop-compat`）是现成方向；网络账号类非 headless 验收项。
  - 更新/恢复：优先设计 host 侧离线重建 root/vroot/policies；设备端继续依赖 fastboot/9008，不新造 macOS Recovery。
  - Dext：短期只使用预链接 Apple kext；自研驱动走内置 archive；如需 dext 必须先解决 authenticated-open、trust cache 与系统 KC 替代。

## 8. 主机侧验证建议

1. **ADT/GIC 硬门禁**：`verify_adt.py` + `check_adt_identity.py` 对每个候选 ADT 强制通过；`add_device_gic` 改用 TB321FU DTS/FDT 哈希与正确 ADT 基线哈希，`build_vendor_boot_b.py` 调用；新增 ADT 字节 diff 与负例（缺 GIC、错 compat、错 ranges、重复 intc、缺 NVRAM proxy）。
2. **占位符/sidecar**：单测断言 `RootPolicies`/`TrustCache`/`GpuAddon` 占位符存在且 16 B 零值；验证 DarwinBoot 缺占位符返回 `EFI_COMPROMISED_DATA`；打包脚本拒绝缺失或 hash 不匹配的 sidecar。
3. **RootPolicies/.vroot**：保留 `RootPolicyBundleTest`（正反、截断、越界、错签名）；`make-root-policies`/`verify_image` 篡改测试；锁定 `kernel.macho.vroot` 1,712 B 与 SHA `49da45a7…`。
4. **XNU 构建门禁**：保留 `ci_kernel.py` 对 `xnu-patches.list`、`build-result.json`、`kernel.json` 的断言；接入 `verify_adt`；如实记录 `runtime_qualified=false`、`loadable=false`。
5. **设备验证**：只在 ADT/sidecar 主机测试通过后，按零写入授权重建候选验证 R2/R3 文本；第二阶段写入 userdata 与用户态启动必须单独授权；结论绑定 commit、镜像哈希与原始日志。

## 9. 证据等级与未决项

- 构建/源码结论：S0/S1。依据：`kernel.json`、`build-result.json`、`xnu-patches.list`、`status.json`、`verify_adt.py` 实跑输出（FAIL）、`check_adt_identity.py`（PASS）、`source-storage-integration.json`、`usb-cdc-integration.json`。
- 设备：S2（UEFI/menu/payload）与 S3（DarwinBoot 视觉白条）；S4/S5 未达。
- 未决：GIC 缺失后的确切失败形态（INFERRED）；`dram-size` 正确值（BLOCKED，A2）；RootPolicies/TrustCache 缺失的首个 panic 点（INFERRED）；`IOAESAccelerator` class size/AppleImage4 时序（UNKNOWN，需实机/ABI 对照）；`boot-manifest-hash` 必要性（UNKNOWN）；`CONFIG_XNU_CRYPTO_BOOTSTRAP` 最终取值（UNKNOWN）；Dext 自研路线（未设计）。




