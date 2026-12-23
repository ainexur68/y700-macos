# 三层研究横向架构评审（2026-12-23）

评审输入：main deeb72f11f6a0f83bff5ccff0d2cf9c1601a0f13。与旧交接代码基线 77b0dd5a73bc31ddb6bd429c775a37d4a3d5bf67 比较，后续 7 个提交均未修改固件、DarwinBoot、XNU 或构建源码，变更集中于 harness、交接、原则、路线和研究文档；当前源代码基线仍为 77b0dd5。

范围：三份研究任务书、15 份专题报告、开发原则、四工程包、ADT 生成与校验代码、板级 boot-args。未连接设备、未运行 ADB/Fastboot、未下载大型资产、未执行设备写入。

结论：Research Complete = PASS；Architecture Review = CONDITIONAL PASS。三层研究足以确定路线，但 P0 契约问题必须先清理，不能直接启动全部驱动移植。

## 1. 主线决策

1. 第一阶段只追求稳定的 DarwinBoot → XNU entry → early-init → kernel late-init。采用 headless/保守 GOP，外围硬件不是首轮门槛。
2. 第二阶段推进 UFS → Block → APFS/root authentication → Data → launchd/headless。
3. GPU/Metal、DPU 原生扫描、Audio、Wi-Fi/BT、Camera、Sensors、Touch、Type-C 高级功能后置。
4. 内存范围、保留区、MPIDR、时基和 SMMU 资源必须有来源与 owner；UNKNOWN/BLOCKED 不得固化为猜测常量。
5. 可由主机检查的契约必须进入构建硬门禁；报告不能代替自动化检查。

## 2. 横向冲突与统一裁决

### 2.1 启动阶段与证据等级

- 已有 UEFI/payload 链证据；r1-diag 白色顶栏是 DarwinBoot handoff 的视觉佐证；r1-auto 55 秒后 PSCI 自动复位回 Android 是恢复路径证据。
- r1-auto 缺少 console-ramoops-0，没有可复核的 XNU entry/postvm/kprint 文本；不能从自动复位推断 XNU 已进入或停在某个特定函数。
- VALIDATION_MATRIX.md 的 S3 要求可归属 DarwinBoot 的执行 marker/日志。白栏视觉现象单独不满足该文本门槛。统一记录为“UEFI 链已验证 + handoff 视觉佐证；正式 S3 文本证据待补”。S4 XNU entry、S5 early-init、bsd_init、root mount、launchd 均未取得设备证据。

### 2.2 ADT / CPU / IRQ / Timer

- 当前 kernel.macho.adt 经 verify_adt.py 检查失败：缺少 /arm-io/intc，/arm-io/ranges 未覆盖 SM8650 GIC window。
- minimal_dtb() 的 CPU affinities 为 [0x100,0x100,0x200×5,0x0]，存在重复；cluster-type 推导不可信。报告中的候选拓扑来自 SoC/参考设备资料，TB321FU live FDT 尚无无损确认，不能把推导值写成实测事实。
- DTS/生成 ADT 的 timebase 值存在 19.2 MHz 与 24 MHz 冲突。必须区分 CNTFRQ_EL0、DT timebase-frequency 与 XNU 缩放补丁语义。
- verify_adt.py 仍带 TB710FU 身份语义，检查范围不足；应建立 TB321FU 专属 schema/identity 和必要字段校验，不能用参考机型 baseline hash 替代目标板正确性。

### 2.3 DRAM / 保留区 / 诊断缓冲区

- dram-base=0x80000000、dram-size=0xC000000000 描述为 768 GiB，是错误且危险的当前值。
- 12 GiB 物理容量不代表从 0x80000000 起连续 12 GiB 可用；SM8650 高地址存在 MMIO 空洞及大量 carveout。
- 当前 live FDT 日志存在 bit-flip，不能用于精确 bank/reserved-memory 修订。真实 bank 切分、TZ carveout 和外部 owner adoption 必须等无损 FDT。
- 0xA2000000..0xA2400000 ramoops/DBGC 的 owner、cache 属性、XNU 映射和 PSCI reset 后留存尚未闭环。不得使用未经证明的 phystokv 或扩大映射窗口掩盖问题。

### 2.4 PSCI / 无人值守恢复

- XNU patch 0014/0029 已在 77b0dd5 增加 x1-x3=0，但平台报告指出 UEFI ArchSec.c / BootShim reset 调用仍有只设置 w0 的路径。
- 必须全仓审计 SYSTEM_RESET / smc #0 / ArmCallSmc 调用点，统一 reset ABI helper，显式初始化参数寄存器，并覆盖异常/超时路径。
- 单个 XNU 调用点修复不代表整个镜像恢复路径已通过。

### 2.5 macOS 存储、安全与用户空间

- 第一轮 XNU entry/early-init 不需要 UFS 或完整 rootfs；应关闭 native-source-storage，避免早期诊断被存储策略路径干扰。
- 第二轮根卷路径静态阻塞明确：ADT 缺 RootPolicies、payload 缺 kernel.macho.vroot、基准 userdata 仍是 SHNGROOT v1 而非所需 v2；TrustCache/占位符/sidecar 也不齐。
- SourceStorage 在 RootPolicies handoff 失败时 fail-closed panic；不得绕过 VerifiedRoot 或把未认证 root 标为可启动。
- Data seed（DBRDISK1）是 Data 初始内容，不是完整 rootfs，也不是 boot root。UFS root/data 几何、v2 policy 表、APFS 只读 root、Data persistence 和 launchd 依赖必须分别验收。
- launchd/headless 需要可观测日志、root authentication、Data 挂载和 trust inputs；GPU/Wi-Fi/GUI 不应默认成为 PID 1 的前置条件。具体 job 集合须在 root image 可用后主机侧审查。

### 2.6 硬件策略与现有配置冲突

硬件报告建议首轮关闭 GPU/Metal、GPU addon、DPU 原生扫描、Touch、CDC/OTG 等未验证模块；但当前 port/tb321fu/board.toml 默认 boot-args 包含：
- native-source-storage=1、native-ufs-root=1
- tb710fu-cdc=1、tb710fu-gop=1
- gpu-power=9、gpu-metal=1、gpu-addon=1、gpu-bundle-system=1、gpu-stock-dvfs=1
- tb710fu-touch=3、tb710fu-backlight=2、dpu-scanout=2

这与首次启动最小化原则冲突；defconfig 又关闭 Native UFS、开启 NativeRamBlock，说明配置语义/构建输入存在跨层不一致风险。必须追踪 board.toml → candidate builder → boot-args → resolved.config 的最终生效链，再生成明确命名的 xnu-early-minimal profile；不能只改一处配置文件或假设开关已生效。

## 3. 风险分级

| ID | 严重性 | 问题 | 处置 |
|---|---|---|---|
| AR-P0-01 | Critical | ADT 缺 GIC/ranges | 修复生成器、schema 与 hard gate |
| AR-P0-02 | Critical | MPIDR/timebase 契约不可信 | 追溯来源；未知值保持 BLOCKED |
| AR-P0-03 | Critical | DRAM 768 GiB + 非连续 bank | 阻止错误候选；等待无损 FDT |
| AR-P0-04 | Critical | UEFI/BootShim PSCI ABI 未全覆盖 | 全仓扫描、统一 helper、静态测试 |
| AR-P0-05 | Critical | early log mapping/pstore 未闭环 | 证明 owner/mapping/cache/reset 假设 |
| AR-P0-06 | Critical | 默认 boot-args 启用未验证驱动 | 生成并校验最小启动 profile |
| AR-P1-01 | High | RootPolicies/vroot/SHNGROOT v2/TrustCache 缺失 | 完成生成器、格式和负向测试 |
| AR-P1-02 | High | UFS runtime qualification=false | host tests 后再设计设备验证 |
| AR-P1-03 | High | TB710FU 遗留驱动/固件/许可证风险 | 建立逐模块准入表 |
| AR-P2-01 | Medium | GPU/DPU/Audio/Wi-Fi/BT/Sensors/Camera 依赖复杂 | 延后，不阻塞最小启动 |

## 4. 统一目标架构

### Milestone A：XNU kernel path

UEFI/BootShim → payload/mailbox → DarwinBoot → validated ADT + boot_args → ExitBootServices → XNU ARM64 entry → bootstrap MMU/VM → exception/CPU/IRQ/timer → Platform Expert/IOKit 基础 → 可回收 kernel log。

默认关闭 Native UFS/SourceStorage、GPU/Metal/addon、DPU scanout、Touch、Audio、Wi-Fi/BT、Camera/Sensors、OTG。显示沿用 ABL GOP。设备验收按 S2/S3/S4/S5 分级。

### Milestone B：headless macOS userland

UFS → block device → GPT/SHNGROOT v2 → VerifiedRoot policy + TrustCache → APFS read-only root → Data seed + persistence window → root mount → launchd PID 1 → 最小 base services/headless observability。

任何 root/data 持久化写入、分区写入或大型资产下载均受 AGENTS.md 单独授权门槛约束。

### Milestone C：外围硬件

按依赖逐项启用 USB/CDC、Touch/Input、Power/Thermal、Audio/ADSP、Wi-Fi/BT、GPU/Metal/DPU、Camera/ISP/Sensors/高级 Type-C。每个模块必须有独立开关、资源 manifest、固件 hash/license、超时/回滚/fallback 和 host tests。

## 5. 工程包入口门槛

- EP-1：ADT/GIC、CPU/timebase 来源审计、DRAM 证据边界、PSCI reset ABI、early log memory contract、最小启动 profile。没有 clean FDT 就保持 DRAM 扩充 BLOCKED。
- EP-2：依赖 EP-1 的 ADT/boot_args/内存/PSCI contract；完成 entry marker/ring/parser、VM/pmap/异常、SMP/IRQ/timer 主机侧编译与测试。
- EP-3：先确定首轮最小驱动清单；UFS/CDC 先完成 SMMU CB/SMR allocator 及 takeover/rollback 设计。
- EP-4：主机侧完成 RootPolicies/vroot/TrustCache/SHNGROOT v2 生成与验证器、APFS/root mount 静态闭环、headless job inventory；完整 rootfs 下载与落盘另行确认。

## 6. 评审退出条件

1. ADT verifier 当前候选 FAIL 的原因被修复；测试覆盖 GIC/ranges 缺失、CPU duplicate、timebase mismatch、invalid DRAM window。
2. 需要设备来源的 DRAM/MPIDR/timebase 数据显式 BLOCKED，不被默认值或参考机型值覆盖。
3. 所有 reset callsites 通过 ABI 静态检查，异常/超时恢复有主机测试。
4. xnu-early-minimal profile 与最终 candidate manifest/boot-args/resolved config 一致，未验证外围模块默认关闭。
5. early log buffer owner、映射 API、cache/barrier、环格式和恢复语义有 host tests；设备持久性仍待实测。
6. RootPolicy/vroot/trustcache 生成/验证器有正反例；不下载或落盘大型资产。
7. 任务队列有唯一文件 owner、依赖、验收命令和停止条件。

## 7. CI 证据复核

- [UEFI workflow run 51091908227](https://github.com/ainexur68/y700-macos/actions/runs/51091908227)：firmware job 成功完成 patch check、source-only UEFI build、LZMA variant build 和 artifact upload；publish job 失败，整体 workflow conclusion 为 failure。准确表述应为“固件构建 job PASS、发布 job FAIL”，不能写成整体 CI PASS。
- [Kernel workflow run 51124564023](https://github.com/ainexur68/y700-macos/actions/runs/51124564023)：kernel job conclusion=cancelled，steps 未返回；该 run 没有可用的编译/测试结果，不能记 PASS 或源码失败。
- [Kernel workflow run 51116968945](https://github.com/ainexur68/y700-macos/actions/runs/51116968945)：整体成功，但 head SHA 为较早的 077871d，不覆盖 77b0dd5 的后续改动。
- 不自动重跑 prelink：workflow cache miss 时可能获取大型 macOS kernelcache/IPSW；缓存状态未知，需遵守大型资产下载确认门槛。

本评审不授予设备操作权限，也不把主机侧通过升级为设备验证。
