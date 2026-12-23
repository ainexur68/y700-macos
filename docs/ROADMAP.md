# 整体移植路线图（ROADMAP）

设备：Lenovo Legion Y700 Gen 3（TB321FU/TB321FU_PRC，SM8650-AB）。系统：固定 macOS 27 / UniXNU 基线，每轮核验 build 与 upstream pin。开发原则见 DEVELOPMENT_PRINCIPLES.md；当前事实见 HANDOFF.md；安全规则以根目录 AGENTS.md 为准。

## 当前阶段：研究完成，架构评审有条件通过

三层调研任务书均已交付，15 份专题报告齐全。横向评审见 ARCHITECTURE_REVIEW_2026-12-23.md。评审结论 CONDITIONAL PASS：总体路线已明确，但 ADT/GIC、CPU/timebase、DRAM、PSCI reset ABI、early log 和默认 boot-args 仍有 P0 阻塞，必须先完成主机侧修复与自动化门禁。

## 两个启动里程碑与后续外围能力

### Milestone 1：XNU kernel path
UEFI/BootShim → DarwinBoot → XNU entry → early-init → kernel late-init / Platform Expert / IOKit 基础。首轮采用保守 GOP、可回收日志与有界自动恢复；Native UFS/SourceStorage、GPU/Metal/addon、DPU、Touch、Audio、Wi-Fi/BT、Camera/Sensors、OTG 默认关闭。设备证据按 S2/S3/S4/S5 分级。

### Milestone 2：headless macOS userland
UFS → Block Device → GPT/SHNGROOT v2 → VerifiedRoot/RootPolicies/TrustCache → APFS read-only root → Data seed/persistence → root mount → launchd PID 1 → 最小 base services。Data seed 不是 rootfs。完整 rootfs/KDK/IPSW 下载和任何分区/卷写入须遵守 AGENTS.md 单独授权门槛。

### Milestone 3：外围硬件与桌面能力
按资源依赖逐项启用 USB/CDC、Touch/Input、Power/Thermal、Audio/ADSP、Wi-Fi/BT、GPU/Metal/DPU、Camera/ISP/Sensors、Type-C 高级功能。每项独立开关、manifest、firmware hash/license、host tests、超时和 fallback。不得阻塞首轮 XNU 最小路径。

## 三层研究交付

| 层 | 任务书 | 交付 |
|---|---|---|
| 平台基础 | research/RESEARCH-PLATFORM-001.md | 启动链、ADT/FDT、内存、CPU/SMP、IRQ、timer、PSCI、DMA/cache |
| 核心硬件 | research/RESEARCH-HARDWARE-001.md | 27 项硬件矩阵、驱动架构、固件清单、依赖/fallback |
| macOS 系统 | research/RESEARCH-MACOS-001.md | XNU 平台服务、UFS/APFS/root mount、launchd/userland |

## 四个工程包

| 工程包 | 当前入口 |
|---|---|
| EP-1 Boot & Platform Foundation | ADT/GIC、CPU/timebase、DRAM evidence、PSCI、early log、minimal profile |
| EP-2 XNU Kernel & Platform Services | pinned XNU build、entry marker、VM/pmap、SMP/IRQ/timer、日志 |
| EP-3 Core Hardware Driver Stack | 最小驱动集、UFS/USB/SMMU；外围能力延后 |
| EP-4 macOS System Integration & Userland | RootPolicies/vroot/TrustCache、SHNGROOT v2、APFS、headless |

详细任务、依赖、文件所有权和验收见 engineering/IMPLEMENTATION_BACKLOG.md；执行顺序见 AGENT_EXECUTION_PLAN.md。

## 里程碑退出门槛

1. Research Complete：三层任务书及 15 份报告齐全。
2. Architecture Review：P0 接口冲突有裁决，证据等级一致，任务依赖/owner/验收明确。
3. EP-1 Host Ready：ADT/schema、PSCI ABI、内存边界保护、最小启动 profile、early-log host tests 通过。
4. EP-2 Host Ready：XNU pinned build/prelink、marker/parser、VM/IRQ/CPU 静态检查通过。
5. EP-4 Candidate Ready：root policy/vroot/trustcache/SHNGROOT v2 生成校验通过，headless 输入可审计。
6. Device Validation：由用户/本地环境执行；主机 PASS 不得升级为设备 PASS。

## 安全与导航

严格遵守 AGENTS.md；本路线图不授予权限。无人值守 fastboot boot 候选必须主机校验并内置有界 USB 自动恢复。禁止未授权分区写入、擦除、切槽、GPT、recovery_b、ABL/XBL 写入/恢复。大型 rootfs/KDK/IPSW 下载另行确认。
