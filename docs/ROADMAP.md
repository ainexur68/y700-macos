# macOS 适配路线图

目标设备：Lenovo Legion Y700 Gen 3（TB321FU / TB321FU_PRC，SM8650-AB）。目标系统：固定 macOS 27 / UniXNU 基线，每轮核验实际 build 与 upstream pin。

## 最终目标

在 TB321FU 上通过 UEFI 启动原生 UniXNU/XNU，逐步达到可用的 macOS 用户空间，并按硬件依赖启用设备能力。启动成功、用户空间可用和完整硬件支持是不同里程碑。

## 主线阶段

1. **XNU 启动链**：UEFI → UniXNU/DarwinBoot → XNU entry → early-init → kernel late-init、Platform Expert 与基础 IOKit。
2. **headless macOS 用户空间**：UFS/Block → GPT/SHNGROOT → VerifiedRoot/RootPolicies/TrustCache → APFS root → Data/persistence → root mount → launchd 与基础服务。
3. **桌面与硬件完善**：按依赖逐项启用显示/GPU、触控、USB、无线、音频、电源管理及其他外设；不得让非启动关键驱动阻塞前两阶段。

## 当前主线

S4 XNU entry 已有可复核的零分区写入真机证据。当前推进 S5 early-init progression：先完成包含最新 XNU patch 的 prelink、生成并验收与当前源码绑定的 S5 候选，再安排独立的现场监督真机验证。S5 设备证据尚未取得；不得将主机侧通过写成设备通过。

当前精确状态、提交、构建 run、证据和唯一最近下一步见 [HANDOFF.md](../HANDOFF.md)。当前实施契约见 [docs/specs/active/](specs/active/)。

## 里程碑门槛

- **XNU entry**：TB321FU 原始设备日志可复核 XNU 自身 entry marker（当前 S4 PASS）。
- **XNU early-init**：同一设备证据链可复核 early-init 阶段 marker（S5，待验证）。
- **macOS userland**：实际完成 root mount、launchd PID 1 和基础服务启动。
- **Hardware support**：每个设备能力独立验证，不以驱动存在或加载代替功能证据。

## 执行依据

任务需求、技术设计、依赖、实施步骤及验收标准只在对应 Spec 中维护。硬件/架构专题文档提供技术依据，不另行维护竞争性的任务顺序。安全约束见根目录 [AGENTS.md](../AGENTS.md)；证据等级见 [VALIDATION_MATRIX.md](VALIDATION_MATRIX.md)。
