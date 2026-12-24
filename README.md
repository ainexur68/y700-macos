# y700-macos

**Lenovo Legion Y700 8 Gen 3（TB321FU / Qualcomm SM8650）原生 macOS 移植与平台适配项目。**

本项目探索在 TB321FU 上通过 UEFI 启动 UniXNU/XNU，并逐步实现可验证的 macOS 内核启动及硬件支持。目标不是制作通用 Android ROM，也不是将其他设备的现成镜像直接移植到本机。

## 项目目标

- **启动链路**：设备固件/UEFI → UniXNU 启动环境 → DarwinBoot → XNU。
- **平台适配**：围绕 SM8650、Adreno 750、TB321FU 设备树、内存布局、显示、输入、存储与电源管理开展板级适配。
- **阶段目标**：先取得 DarwinBoot 执行、XNU 入口和 early-init 的可复核证据，再逐步推进 macOS 用户空间与硬件支持。
- **系统策略**：以可回退的 Android/macOS 双系统为长期方向；不把启动成功等同于完整硬件支持。

## 技术来源

本项目基于 UniXNU 及同平台/同设备的公开资料开展适配。参考项目仅提供代码、架构和硬件信息线索；其设备上的成功结果不代表 TB321FU 已验证。

- [UniXNU](https://github.com/UniXNU/UniXNU) — 内核与启动框架。
- [UniXNU-tb710fu](https://github.com/limingerf/UniXNU-tb710fu) — SM8650 同平台移植参考。
- [onepluspad-2pro-macos](https://github.com/yzddmr6/onepluspad-2pro-macos) — 多系统与 macOS 移植参考。
- [tb321fu-linux](https://github.com/GUF296/tb321fu-linux) — TB321FU Linux 设备资料。
- [armada-tb321fu](https://github.com/enij90/armada-tb321fu) — TB321FU 设备树及外设资料。

## 文档导航

| 文档 | 内容 |
|---|---|
| [HANDOFF.md](HANDOFF.md) | 当前已证实状态、证据、阻塞与最近下一步 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 项目阶段目标与里程碑 |
| [docs/specs/](docs/specs/) | Spec 驱动任务：需求、设计、任务与验收 |
| [docs/VALIDATION_MATRIX.md](docs/VALIDATION_MATRIX.md) | S0–S5 证据等级 |
| [docs/DEVELOPMENT_PRINCIPLES.md](docs/DEVELOPMENT_PRINCIPLES.md) | 平台架构与开发技术原则 |
| [docs/ARCHITECTURE_REVIEW_2026-12-23.md](docs/ARCHITECTURE_REVIEW_2026-12-23.md) | 架构评审与 P0 风险 |
| [docs/engineering/](docs/engineering/) | 硬件与工程专题资料 |
| [docs/RECOVERY.md](docs/RECOVERY.md) | 设备恢复资料 |
| [AGENTS.md](AGENTS.md) | Agent 执行与安全规则 |

## 项目边界

- 只将 TB321FU 的直接实机日志作为 TB321FU 设备行为证据；上游代码、参考设备和 CI 结果不能替代实机验证。
- 当前默认保持零分区写入。设备状态改变必须遵守 [AGENTS.md](AGENTS.md) 的授权与现场监督要求。
- 不在仓库提交设备唯一标识、凭证、私有备份或大型私有固件资产。
