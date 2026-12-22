# 整体移植路线图（ROADMAP）

设备：Lenovo Legion Y700 Gen 3（TB321FU/TB321FU_PRC，SM8650-AB）。系统：仓库固定的 macOS 27/UniXNU 基线，每轮核验 build/upstream pin。开发原则：[DEVELOPMENT_PRINCIPLES.md](DEVELOPMENT_PRINCIPLES.md)，当前事实：[HANDOFF.md](../HANDOFF.md)，安全规则：[AGENTS.md](../AGENTS.md)。

## 两个启动里程碑
### Milestone 1：第一次启动尽可能进入 XNU 后期初始化
验证 DarwinBoot handoff、XNU entry、异常/内存初始化、VM、SMP、调度、平台服务和 IOKit。每阶段必须有对应证据；entry marker/自动复位不能宣称后期初始化成功。首轮采用稳定平台基础和已知安全的最小驱动集。
### Milestone 2：第二次启动尽可能进入 macOS 用户空间
完成 UFS/Block、APFS 卷角色、root mount、必要驱动/服务和 launchd 依赖，尽可能进入基础用户空间。headless launchd/base services 可阶段验收；GUI/Metal/Audio/Wi-Fi 不应无证据地成为先决条件。两次启动是节奏目标，不是轮数上限。

## 三层调研
三项并行，报告写入 `docs/research/reports/`，完成后横向评审。
| 层 | 任务书 | 输出 |
|---|---|---|
| 平台基础 | [RESEARCH-PLATFORM-001](research/RESEARCH-PLATFORM-001.md) | 启动链、FDT/ADT、内存、CPU/SMP、IRQ、timer、PSCI、DMA/cache |
| 核心硬件 | [RESEARCH-HARDWARE-001](research/RESEARCH-HARDWARE-001.md) | 硬件矩阵、驱动架构、固件清单、依赖/fallback |
| macOS 系统 | [RESEARCH-MACOS-001](research/RESEARCH-MACOS-001.md) | XNU 平台服务、UFS/APFS/root mount、launchd/userland |

## 四个工程包
| 工程包 | 计划书 | 目标 |
|---|---|---|
| EP-1 Boot & Platform Foundation | [EP-1](engineering/EP-1-BOOT-PLATFORM.md) | UEFI/DarwinBoot、ADT/FDT、内存、CPU、IRQ、timer、PSCI、DMA/cache |
| EP-2 XNU Kernel & Platform Services | [EP-2](engineering/EP-2-XNU-KERNEL.md) | entry、Mach/BSD/VM、SMP、调度、平台识别、IOKit、内核诊断 |
| EP-3 Core Hardware Driver Stack | [EP-3](engineering/EP-3-HARDWARE-DRIVERS.md) | UFS、USB、显示/GPU、输入、电源、音频、无线、传感器 |
| EP-4 macOS System Integration & Userland | [EP-4](engineering/EP-4-MACOS-USERLAND.md) | APFS、System/Data/Preboot、root mount、launchd、基础服务 |

EP-1 是平台契约基础；EP-2/EP-3 接口稳定后并行；EP-4 可提前主机侧研究，实机集成满足依赖门槛。

## 退出门槛
1. Research Complete：三份报告完成，关键未知/冲突/资源图/接口明确。
2. Architecture Review：统一架构、接口、文件 owner、依赖、风险和测试；P0 冲突不得进入实现。
3. EP-1 Foundation Ready：启动交接、平台资源和自动恢复主机验证通过。
4. EP-2 XNU Integration Ready：XNU 构建/测试/候选 manifest 通过；第一次实机目标为 XNU 后期初始化。
5. EP-3 Driver Integration Ready：最小驱动集安全启停，失败可降级。
6. EP-4 Userland Candidate Ready：rootfs/APFS/manifest 完整，launchd/headless 检测可用；第二次实机目标为用户空间。

## 安全与导航
严格遵守 AGENTS.md；本路线图不授予权限。无人值守 fastboot boot 候选须主机校验并有界自动恢复。禁止未授权分区写入、擦除、切槽、GPT、recovery_b、ABL/XBL 写入/恢复。大型 rootfs/KDK/IPSW 下载另行确认。导航：[开发原则](DEVELOPMENT_PRINCIPLES.md) · [调研](research/) · [工程包](engineering/) · [执行计划](AGENT_EXECUTION_PLAN.md) · [HANDOFF](../HANDOFF.md) · [RECOVERY](RECOVERY.md)
