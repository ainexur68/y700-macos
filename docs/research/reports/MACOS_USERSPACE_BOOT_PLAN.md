# MACOS_USERSPACE_BOOT_PLAN：launchd、基础服务与 headless 验收

> 任务：RESEARCH-MACOS-001 只读研究。设备 TB321FU / SM8650-AB。基线 commit `1fc0489`。分支 `research/macos-001`。
> 覆盖任务书 E（macOS 用户空间）与 F 的用户态部分。未操作设备，未下载大型资产，未修改 DarwinBoot/XNU 代码。
> 配套：MACOS_BOOT_CHAIN_RESEARCH.md、XNU_PLATFORM_INTEGRATION.md、ROOT_STORAGE_AND_APFS_DESIGN.md、MACOS_SYSTEM_DEPENDENCY_MATRIX.md。

## 1. 结论摘要

1. 当前没有任何 macOS 用户态设备证据。launchd、基础服务、root mount 均未达成；现有设备证据最高到 UEFI/menu（S2）与 DarwinBoot 白条视觉（S3 视觉）。
2. launchd 启动需要 7 组条件同时成立：root 卷认证通过；Data 挂载与 firmlinks（含 /private）；Preboot/cryptex 视图就绪；安全输入（trust cache + AMFI 策略 + owner root）；关键内核服务可用；启动参数与内核修复避免早期 panic/重启；存在可观测通道以证明与定位。
3. 当前确定性阻塞（源码推导）：ADT 无 RootPolicies，SourceStorage 在 bsd_init 早期 panic；ADT 无 TrustCache/GpuAddon 且 payload 无对应 sidecar；root 镜像未生成 SHNGROOT v2、未刷写；缺 owner apfs_boot_util addon 会使 launchd 的 mount-phase-1/2 RequireSuccess 任务失败。
4. 缺少 GPU/DPU/Wi-Fi/Audio/Input/GUI 时可以做 headless 验收。保守 boot-args 关闭这些子系统，验收分为 H0–H4：主机侧 → root mount → Data/Preboot 视图 → launchd PID1 → 基础 daemon 稳定。GUI/WindowServer/loginwindow 不作为 headless 通过条件，但其 job 可能被 launchd 拉起并失败，需要用 disable-jobs 或日志证据区分。
5. 当前日志通道（pstore/CDC/vc-text）均未在 XNU 早期验证：live_log_linked=false，CONFIG_XNU_BOOT_PROGRESS=n。必须先建立机器可读日志：修复 ramoops 留存，或验证 CDC，或至少启用 vc-text=1 与 exec-log=1。否则不能升级用户态结论。

## 2. launchd 启动前置条件

| 类别 | 必须具备 | 当前状态 | 缺口 |
|---|---|---|---|
| root 文件 | /sbin/launchd、dyld/共享缓存、系统 framework 资源、/System/Library/LaunchDaemons、/usr/share/firmlinks、APFS 工具 apfs_boot_util/apfs_checkseal | 位于 OS 镜像内（profile [userdata]） | 需 SHNGROOT v2 并正确挂载；未实机验证 |
| root 与认证 | 只读 APFS root 挂载；root-matching UUID 84581E99-85BE-4957-AC53-2947E887B3E4；FSIOC 认证走 owner 认证 native_owner_root_accepted=1 | 无 | 需 RootPolicies + .vroot + root 镜像；当前缺失 |
| Data | /System/Volumes/Data 由 native_owner_macos_data_prepare 挂载；seed UUID A7B321F0-8650-4D27-9A01-26C5035F0001；DBRDISK1 | 无 | 需 NativeRamBlock 成功与 store window 几何验证 |
| firmlinks | /usr/share/firmlinks 每条 vnode_setasfirmlink 到 Data；/private 必须成功 | 无 | 依赖 Data 与有效 firmlinks 文件 |
| Preboot/cryptex | /System/Volumes/Preboot（合成视图）、Cryptexes/OS 的 System/usr bind、App cryptex、/System/Cryptexes/{OS,App} | 无 | 需 addon 提供 /private/var/ngpu/preboot；当前无 addon |
| VM/Hardware | /System/Volumes/VM → /private/var/vm；Hardware → /private/var/db/hardware-volume | 无 | XNU 补丁已含；依赖 Data |
| 安全/信任 | trust cache bundle（Static/System/App）；AMFI early_security_init；amfi-only-platform-code=1；owner-root 放行仅限已验证只读 root | 无 | TrustCache 占位符与 .trustcache 缺失；RootPolicies 缺失 |
| boot 任务 | launchd mount-phase-1/2 不因缺 VM/Preboot 失败（rosp=2 + owner apfs_boot_util shim）；disabled.plist 合法（若 disable-watchdogd=1） | 无 | apfs-boot-shim=1 但 addon 不存在 |

## 3. launchd 与基础服务依赖的内核服务

### 3.1 必需内核服务（按启动顺序）

1. Mach/BSD 基础：bootstrap port、task/thread/port/exception port、IPC、scheduler、commpage、shared region（4 KiB 用户 ABI 由 0011 与 native-4k-user-abi 提供）。
2. IOKit registry 与平台：IOPlatformExpertDevice、IOResources、IOPMrootDomain、platform expert 完成初始化；当前 /arm-io 无硬件 nub，GIC 缺失会使平台停在更早阶段。
3. 存储与文件系统：IOStorageFamily、IOBlockStorageDevice/NativeUfs/NativeRamBlock、APFS kext（都在 prelink 闭包中）；root 认证与 Data 挂载依赖 RootPolicies 与 .vroot。
4. 安全与凭据：AppleMobileFileIntegrity（early init 0xfffffe0009840dd4）、AppleImage4、sandbox、AppleCredentialManager（acm_fastsim=1）；trust cache 输入当前缺失。
5. 平台服务：AppleKeyStoreState（aks=1，软件 key wrapping）、SoftwareAES（IOAESAccelerator，class size 0x120；AppleImage4 等待它）、IODTNVRAM（/options，由 Macos27Services::installRamNvram 恢复）、notify/sysctl/kprintf 日志。
6. 电源/调度相关补丁：watchdogd 退出守卫（0015）、platform-sleep（0025）、VMM present filter（0017）、pageout/idle compressor（0018/0019）、memorystatus（0020）、root data space（0024）、NECP local network（0026）；这些多为桌面/稳定性增强，headless 基础启动不全依赖，但缺 watchdog 守卫会在 disable-watchdogd 路径 panic。

### 3.2 IOKit user client 与系统服务

- IOKit user client 是用户态访问内核服务的入口。launchd 与基础 daemon 会打开 platform expert、NVRAM、电源、存储、通知等 user client；具体依赖需在 root 镜像落地后通过 job 清单与 exec/日志确认。
- 当前 TB321FU 缺 `/arm-io` 设备 nub，`IOPlatformExpertDevice` 之外没有 SoC 设备服务；`IOStorageFamily`/APFS 通过预链接 kext 提供；`AppleKeyStoreState`/`SoftwareAES` 由 `Macos27Services` 手动注册，依赖 `IOAESAccelerator` class size 与 `IOResources` 等待时序。
- `notify`（Mach notify API）、`sysctl`、`kprintf`/日志、共享内存/commpage、`dyld` shared region 是 PID1 与 daemon 的基础；当前 `live_log_linked=false`、`CONFIG_XNU_BOOT_PROGRESS=n`，没有用户态持久日志通道验证。
- AppleImage4 等待 `IOAESAccelerator`（docs/porting/macos.md、docs/porting/security-services.md）；`Macos27Services` 若发现 class size 不是 `0x120` 会跳过 `SoftwareAES` 注册（源码检查），基础安全服务将缺失。

## 4. 基础 daemon 与系统服务分层

### 4.1 headless 最小目标（建议，需以实际镜像的 job 清单确认）

- P0 必选：launchd (PID 1)
- P1 核心：notifyd（Mach notify）、logd（logging）、configd（network configuration）、diskarbitrationd（volume arbitration）、opendirectoryd（user/group lookup，间接被大量 job 依赖）
- P2 安全/身份（非 PID1 必需，但部分基础服务会拉起）：securityd、trustd、contextstored，依赖 AppleKeyStore + SoftwareAES + AKS identity；当前 aks-sls=3 与 macOS 文档建议冲突，且无 SEP，需单独验证
- 可选/后续：powerd（IOPMrootDomain 电源）、syslogd（若 logd 不覆盖）、mds/Spotlight、networkd、mDNSResponder（需要 en0/网络）
- 明确不作为 headless 先决：WindowServer、loginwindow、backboardd、Dock、Finder、WindowServer 依赖的 clocksyncd/TimeSync（需要 en0/IOEthernetInterface）、GPU/Metal、Audio HAL、Wi-Fi/BT、Touch/Input

### 4.2 无 GPU/Wi-Fi/Input 时的风险

- launchd 的 GUI job 可能反复重启（尤其 WindowServer/loginwindow/backboardd），产生日志噪声与资源消耗；headless 验收必须区分：“headless 核心 daemon 集合稳定”与“GUI job 失败”。可用 boot-arg disable-jobs=<list>（BootWatchdogPolicy.c 生成 disabled.plist）关闭 GUI job，但需先主机确认 job label、依赖与 RequireSuccess 影响。
- 无 en0/TimeSync 时 WindowServer 可能等待；这不阻塞 PID1/基础 daemon，但会让登录界面/GUI 不可用，须在验收判定中排除。
- 无输入/显示时只能依赖日志/CDC/pstore；不能以“屏幕亮”或“驱动加载”代替用户态证据。

## 5. Headless 验收方案（H0–H4）

### 5.1 总原则

- 不以 GUI/WindowServer/loginwindow 为通过条件；不把驱动加载、屏幕亮、菜单显示、kernel entry marker 当作 macOS 已启动。
- 每级验收必须绑定候选 manifest（kernel/UEFI/ADT/root image v2/seed/policy/trustcache/boot-args）、设备与原始日志 SHA；无日志则不能升级等级。
- 采用保守 boot-args：`gpu-metal=0`、`dpu-scanout=0`、`wifi=0`、`bt=0`、`battery=0`、`tb710fu-touch=0`、`tb710fu-keys=0`、`tb710fu-backlight=0`、`offline-legacy-*=0`、`gpu-addon=0`（headless 不需 GPU addon；但 bootshim 的最小 addon 仍需单独解决）。其余必需项：`native-source-storage=1`、`native-ufs-root=1`、`tb710fu-root-partition=userdata`、`data-persist=2`、`apfs-boot-shim=1`（若提供 bootshim）、`-v`、`exec-log=1`、`vc-text=1`（若驱动支持）、`disable-watchdogd=1`（需 0015 守卫）。

### 5.2 分级验收

| 级别 | 目标 | 通过证据（机器可读优先） | 当前 |
|---|---|---|---|
| H0 | 主机侧候选完整 | CI prelink/native 构建通过；ADT verify_adt/check_adt PASS；RootPolicies/TrustCache/GpuAddon 占位符齐全；kernel.macho.vroot 1,712 B 与 SHA；root image v2 结构与 SHA；data.dbr UUID/几何；候选 manifest 全输入哈希；旧测试不回归 | FAIL：ADT verify_adt FAIL；占位符/sidecar/v2 缺；root 未下载 |
| H1 | root mount 与认证 | 日志出现 root-matching 选中 84581E99…、APFS read-only mount、owner auth accepted（native_owner_root_accepted=1）；无 `rootvp not authenticated` panic；bsd_init 继续到 load_init_program | 未达 |
| H2 | Data/Preboot 视图 | 日志：`owner Data: N firmlinks set`（N>0，含 /private）、`native_owner_data_stage` 到 5、`native_owner_rosv_state=2`、cryptex view stage 进展、无 `offline scratch Data mount failed`；可验证 /System/Volumes/Data 可写（touch/stat）与 Preboot/VM/Hardware 存在 | 未达 |
| H3 | launchd PID1 | kernel log `load_init_program`/`bsd_init: Calling launchd`；exec-log 出现 /sbin/launchd；`tb710fu_dump_procs` 或等效看到 PID1 launchd 存活；无立即 panic/自动复位；launchd 无 mount-phase RequireSuccess 失败 | 未达 |
| H4 | 基础服务稳定 | 无 GPU/DPU/Wi-Fi/Audio/Input/GUI 条件下稳定 N 分钟（建议 ≥5 min）；launchd 完成 boot tasks；目标最小集合（launchd、notifyd、logd、configd、diskarbitrationd、opendirectoryd 等按实际清单确定）运行或按需；无 panic/自动复位；GUI job 失败被单独记录且不影响核心集合；原始日志与 SHA 留存 | 未达 |

### 5.3 可观测通道（P0，必须先解决）

1. **ramoops/pstore**（首选）：0027/0028 写入 0xA2000000 DBGC 环；需确认 PSCI 复位后内容仍在（r1-auto 缺失根因未定）。验收前先在零写入授权内取得 entry/postvm/kprint 文本与后续 bsd_init/storage marker。
2. **USB CDC**：候选 `1209:0001`/`TB710FUCDC001` 未在 TB321FU 枚举；需先只读枚举/端点/PHY/SMMU 验证，不能作为当前唯一通道。
3. **vc-text=1 + exec-log=1**：profile 的 `macos-verbose-text-console` 与 `macos-exec-log` 补丁可把 kernel console 上屏/镜像并记录每次 exec；可作为屏幕/串口旁证；需先启用并实测（当前 boot-args 未含 `vc-text`/`exec-log`）。
4. **BootProgress**：`CONFIG_XNU_BOOT_PROGRESS=n`；启用需链接 BootProgress archive 并验证，可作为调试屏/panic 信息。

## 6. 主机侧先行任务与设备门槛

### 6.1 主机侧（可在不下载大资产前提下开展）

- ADT：补 GIC 与占位符，接入 verify_adt/check_adt，负例测试（见 XNU_PLATFORM_INTEGRATION.md）。
- 安全输入：生成 `kernel.macho.vroot` 1,712 B；从 CI 小产物获取/构建 `.trustcache` 与 bootshim addon；补打包器校验。
- 镜像工具：适配 `prepare_userdata_owner_policies.py` 到 TB321FU（run 50805173259、已有 policies 头、hashes.bin 核对、v2 重建、布局单测）。
- 日志/验收：扩展 XNUMARK1 parser；解析 native_owner_data_stage、firmlink count、rosv、cryptex stage、exec-log、launchd markers；H1–H4 判定脚本与负例。
- 配置：生成 headless 保守 boot-args 与 disable-jobs 候选；检查 `CONFIG_XNU_BOOT_PROGRESS`/`SOURCE_STORAGE_TABLES`/`aks-sls` 等配置项；主机核对 root 镜像内 launchd job 依赖与 RequireSuccess 集。
- 安全替代路径：无 SEP 的 AKS/SoftwareAES 在基础 daemon 的最小集；无 seal root 的更新/恢复仅走 host 重建方案。

### 6.2 设备门槛（本轮不执行）

- 下载完整 root image zip 需用户确认（14.13 GB；本地仅 914 MB 不完整副本；磁盘 ≥40–50 GiB）。
- 第一次验证：零写入 `fastboot boot`（现有授权范围）取得 R2/R3 与 H1 前日志；失败保留原始日志并停止。
- 第二次验证：写 `userdata`（~17.7 GiB，覆盖 Android data）需单独授权、精确 SHA/LBA 范围/回退方案（9008 底座、备份、slot _a 保持）；写入前确认恢复路径与回读校验。
- 写入后的 headless 启动需更长窗口与自动复位机制（避免 panic loop）；验证后从 Android 侧抓 pstore 或通过已证实的日志通道读取。

## 7. 证据等级与未决项

- 用户态证据：无（S5 以上均未达到；本文 H0–H4 为验收定义，不是结果）。
- 主机侧证据：S0/S1（构建、ADT 检查、root policy 头与 seed 报告；verify_adt FAIL；RootPolicies/TrustCache/GpuAddon 缺失）。
- 未决：launchd job 最小集合与 GUI job 行为（UNKNOWN，需 root 镜像可用后主机分析）；mount-phase RequireSuccess 在缺 owner boot shim 下的确切失败（SUPPORTED/INFERRED）；trust cache 具体失败点（INFERRED）；`aks-sls` 对基础服务影响（UNKNOWN）；无 GPU/Wi-Fi 时系统日志是否持续刷屏/重启（UNKNOWN）；pstore 留存根因（UNKNOWN）。


