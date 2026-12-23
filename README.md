# y700-macos

**Lenovo Legion Y700 8 Gen 3（TB321FU / Qualcomm SM8650）原生 macOS 移植与平台适配项目。**

本项目探索在 TB321FU 上通过 UEFI 启动 UniXNU/XNU，并逐步实现可验证的 macOS 内核启动及硬件支持。目标不是制作通用 Android ROM，也不是将其他设备的现成镜像直接移植到本机。

## 项目目标

- **启动链路**：设备固件/UEFI → UniXNU 启动环境 → DarwinBoot → XNU。
- **平台适配**：围绕 SM8650、Adreno 750、TB321FU 设备树、内存布局、显示、输入、存储与电源管理开展板级适配。
- **阶段目标**：先取得 DarwinBoot 执行、XNU 入口和 early-init 的可复核证据，再逐步推进 GPU、显示、触控、无线、音频及其他外设。
- **系统策略**：以可回退的 Android/macOS 双系统为长期方向；不把启动成功等同于完整硬件支持。

## 技术来源

本项目基于 UniXNU 及同平台/同设备的公开资料开展适配。参考项目仅提供代码、架构和硬件信息线索；其设备上的成功结果不代表 TB321FU 已验证。

- [UniXNU](https://github.com/UniXNU/UniXNU) — 内核与启动框架。
- [UniXNU-tb710fu](https://github.com/limingerf/UniXNU-tb710fu) — SM8650 同平台移植参考。
- [onepluspad-2pro-macos](https://github.com/yzddmr6/onepluspad-2pro-macos) — 多系统与 macOS 移植参考。
- [tb321fu-linux](https://github.com/GUF296/tb321fu-linux) — TB321FU Linux 设备资料。
- [armada-tb321fu](https://github.com/enij90/armada-tb321fu) — TB321FU 设备树及外设资料。

## 开发状态

项目阶段进度、实机证据、已完成事项与阻塞项均属于动态信息，统一维护在 [HANDOFF.md](HANDOFF.md)；本 README 只介绍项目本身，不作为当前执行状态或任务分配依据。

## 文档导航

| 文档 | 内容 |
|---|---|
| [HANDOFF.md](HANDOFF.md) | 当前状态快照、证据边界、交接信息 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 项目阶段目标与验收门槛 |
| [docs/ARCHITECTURE_REVIEW_2026-12-23.md](docs/ARCHITECTURE_REVIEW_2026-12-23.md) | 三层研究横向评审、架构裁决与 P0 风险 |
| [docs/engineering/IMPLEMENTATION_BACKLOG.md](docs/engineering/IMPLEMENTATION_BACKLOG.md) | 任务清单、依赖、验收与停止条件 |
| [docs/engineering/FDT_CAPTURE.md](docs/engineering/FDT_CAPTURE.md) | 无损 live-FDT 采集、完整性校验与内存图谱解析 |
| [docs/engineering/PSCI_RESET_ABI.md](docs/engineering/PSCI_RESET_ABI.md) | UEFI / BootShim / XNU reset SMC 参数与持久化屏障审计 |
| [port/tb321fu/profiles/xnu-early-minimal/README.md](port/tb321fu/profiles/xnu-early-minimal/README.md) | 首次 XNU 进入的 headless 最小内核配置 |
| [docs/engineering/XNU_EARLY_BOOT_INVENTORY.md](docs/engineering/XNU_EARLY_BOOT_INVENTORY.md) | XNU patch group、早期标记覆盖与构建证据边界 |
| [docs/AGENT_EXECUTION_PLAN.md](docs/AGENT_EXECUTION_PLAN.md) | 当前技术任务与执行顺序 |
| [docs/XNU_EARLY_TEST_PLAN.md](docs/XNU_EARLY_TEST_PLAN.md) | DarwinBoot/XNU 早期启动验证方案 |
| [docs/REFERENCE_PROJECT_COMPARISON.md](docs/REFERENCE_PROJECT_COMPARISON.md) | 参考项目技术差异与可复用性审查 |
| [docs/RECOVERY.md](docs/RECOVERY.md) | 设备备份、回退和救砖资料 |
| [docs/COMPONENT_ARTIFACTS.md](docs/COMPONENT_ARTIFACTS.md) | UEFI/XNU/macOS 组件分离、哈希清单、本地缓存与 staging |
| [AGENTS.md](AGENTS.md) | 自动化 Agent 的强制工作规则 |

## 项目边界

- 只将 TB321FU 的直接实机日志作为 TB321FU 设备行为证据；上游代码、参考设备和 CI 结果不能替代实机验证。
- 当前默认保持零分区写入。设备探测、重启、临时启动及任何写入均受独立授权约束，详见 [AGENTS.md](AGENTS.md) 与 [docs/RECOVERY.md](docs/RECOVERY.md)。
- 不在仓库提交设备唯一标识、凭证、私有备份或大型私有固件资产。
