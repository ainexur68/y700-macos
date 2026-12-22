# y700-macos

面向 **Lenovo Legion Y700 8 Gen 3（常见型号 `TB321FU`，Qualcomm SM8650 / Adreno 750）** 的原生 macOS（UniXNU）移植工程与安全推进工作区。

## 目标与定位

- **目标体验**：参考 `yzddmr6/onepluspad-2pro-macos` 的原生裸机 macOS 启动体验（UEFI → UniXNU / XNU 内核 → GPU 硬件加速与高刷触控），尽量保持 **Android / macOS 双系统可回退**。
- **核心策略**：本项目以同芯片同厂商的 `limingerf/UniXNU-tb710fu` 为软件骨架，结合 `GUF296/tb321fu-linux` 与 TB321FU 实测硬件信息完成板级适配。
- **安全底线**：当前阶段保持零分区写入；备份和救砖能力不构成设备操作授权。所有设备访问、重启、临时启动和写入均遵守 [AGENTS.md](AGENTS.md)。
- **当前状态**：阶段 2C 主线为主机侧 candidate 准备、ADT/DRAM/ramoops 地址契约审计、DarwinBoot LZMA parser 测试修复；DarwinBoot/XNU 入口实机证据仍未取得。以 [HANDOFF.md](HANDOFF.md) 的状态快照和 [docs/AGENT_EXECUTION_PLAN.md](docs/AGENT_EXECUTION_PLAN.md) 为准。

## 新会话接手顺序

1. 阅读 [AGENTS.md](AGENTS.md)，再读 [HANDOFF.md](HANDOFF.md)、[docs/ROADMAP.md](docs/ROADMAP.md) 与 [docs/RECOVERY.md](docs/RECOVERY.md)。
2. 阶段 2C 任务另读 [docs/AGENT_EXECUTION_PLAN.md](docs/AGENT_EXECUTION_PLAN.md) 和 [docs/XNU_EARLY_TEST_PLAN.md](docs/XNU_EARLY_TEST_PLAN.md)。
3. 核对本地与远端 branch、HEAD SHA、`git status --short` 和最近提交；工作树 dirty 或基线不一致时停止并报告，不得清理或覆盖用户改动。
4. 领取一个最小任务，声明 Task ID、文件所有权、验收命令和停止条件；遵守 [docs/AGENT_TASK_PROTOCOL.md](docs/AGENT_TASK_PROTOCOL.md)。
5. 默认只做文档、源码审查和主机侧验证。**不得将设备探测作为快速开始步骤**；只有任务明确需要且用户对具体设备操作单独授权后，才可执行设备命令。
6. 完成后按 AGENTS.md 的七项交付协议汇报，并更新交接状态。

设备连接说明、探测脚本和恢复命令属于受控操作手册，不是新会话初始化命令。当前阶段禁止任何分区写入、擦除、切槽或 GPT 修改。

CI 私有参数配置见 [docs/CI_SECRETS.md](docs/CI_SECRETS.md)。
