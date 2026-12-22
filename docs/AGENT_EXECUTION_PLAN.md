# 当前 Agent 执行计划（AGENT EXECUTION PLAN）

**主线**：先完成三层系统调研和综合架构评审，再启动四个完整工程包。  
**开发原则**：[DEVELOPMENT_PRINCIPLES.md](DEVELOPMENT_PRINCIPLES.md)；当前事实：[HANDOFF.md](../HANDOFF.md)；安全规则：[AGENTS.md](../AGENTS.md)。

## 基线与事实边界
技术代码基线为 `77b0dd5a73bc31ddb6bd429c775a37d4a3d5bf67`；前一文档同步提交为 `965d629d00cb39f05fbfff5c2367a1db8f2b9b1d`。开始任务前核验实际 main HEAD 和 CI。
已知：DarwinBoot 交接有白色顶栏视觉证据，但不是 XNU 后期初始化；XNU entry/post-VM 文本证据待补；macOS root mount/launchd/userland 无实机证据；DRAM size、ramoops/Framebuffer/早期显示地址 owner 待可靠证据。旧 CI queued 状态必须重新查询。

## 第一批：三层并行只读调研
| Task ID | 优先级 | 状态 | 任务书 |
|---|---|---|---|
| RESEARCH-PLATFORM-001 | P0 | READY | [平台基础层](research/RESEARCH-PLATFORM-001.md) |
| RESEARCH-HARDWARE-001 | P0 | READY | [核心硬件](research/RESEARCH-HARDWARE-001.md) |
| RESEARCH-MACOS-001 | P0 | READY | [macOS 系统](research/RESEARCH-MACOS-001.md) |

独立 worktree/branch、单一 Task ID、唯一文件 owner。只读研究，报告写入 `docs/research/reports/`。每份报告包含当前实现（文件/符号/patch/commit）、目标设计、固定来源/许可证、复用判断、接口/owner、初始化顺序、依赖、风险、fallback、测试和未决项；标注 CONFIRMED/SUPPORTED/INFERRED/UNKNOWN/BLOCKED。

## 第二批：架构评审
| Task ID | 状态 | 内容 |
|---|---|---|
| ARCH-REVIEW-001 | BLOCKED | 三份报告完成后审查资源/地址/接口冲突、依赖循环、复用边界和证据；形成架构图、接口契约、依赖图、风险登记和 ADR |
| EP-PLAN-001 | BLOCKED | 按评审结果细化 EP-1~EP-4 子任务、文件 owner、分支、测试矩阵、集成顺序和退出门槛 |

P0 架构冲突未解决不得进入实现。

## 第三批：四工程包
| 工程包 | 计划书 | 依赖 |
|---|---|---|
| EP-1 Boot & Platform Foundation | [EP-1](engineering/EP-1-BOOT-PLATFORM.md) | 三层调研+架构评审 |
| EP-2 XNU Kernel & Platform Services | [EP-2](engineering/EP-2-XNU-KERNEL.md) | EP-1 契约版本化 |
| EP-3 Core Hardware Driver Stack | [EP-3](engineering/EP-3-HARDWARE-DRIVERS.md) | EP-1 资源契约；EP-2 接口/stub |
| EP-4 macOS System Integration & Userland | [EP-4](engineering/EP-4-MACOS-USERLAND.md) | EP-1 启动契约、EP-2 服务、EP-3 存储 |

正式开工前按真实仓库目录生成 ownership manifest。

## 领取与交付
领取前核验 repo/branch/HEAD/status/recent commits；阅读 AGENTS/HANDOFF/开发原则/任务书；声明 Task ID、范围、唯一 owner、依赖、验收和停止条件。dirty worktree、远端领先、依赖失败或证据缺失时 BLOCKED，不得 reset/clean/stash/覆盖用户变更。
交付 PASS/FAIL/BLOCKED、起止 HEAD、文件/接口变化、测试命令/退出码、未运行项、原始证据/产物 SHA、风险和唯一下一步。

## 不得跨越的门槛
三份报告未通过评审前不启动大规模实现；可靠 FDT/内存证据未建立前不改 DRAM/ramoops/早期 framebuffer 地址；驱动契约未审查前复杂驱动不默认进入首轮；大型 rootfs/KDK/IPSW 未单独确认不下载；始终禁止未授权分区写入/擦除/切槽/GPT/recovery_b/ABL/XBL 写入或恢复。不得夸大 CI、源码、参考设备或视觉 marker 为 XNU 后期初始化/macOS userland 成功。

## 唯一下一步
并行领取三项 RESEARCH 只读调研。四工程包等待 ARCH-REVIEW-001 和 EP-PLAN-001 解锁。
