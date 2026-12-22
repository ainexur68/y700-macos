# Validation Matrix

本文件统一项目证据等级。等级表示已取得的最高可复核证据，不表示目标功能整体完成；不得跨级推断。

| 等级 | 名称 | 最低证据要求 | 不足以证明 |
|---|---|---|---|
| S0 | Implementation | 源码/patch 存在，注明 commit 与应用结果 | 编译、测试或设备执行 |
| S1 | Host-verified | 主机测试/构建通过；输入、工具版本、输出 SHA 与报告可追溯 | 目标设备行为 |
| S2 | UEFI-chain device-verified | TB321FU 实机日志证明 UEFI、payload mailbox、解包、FAT、配置及真实 UniXNU 启动项到达的最后阶段 | DarwinBoot 已执行、XNU 已进入 |
| S3 | DarwinBoot-executed | 可归属 DarwinBoot 本身的执行 marker/日志，绑定设备、镜像 SHA、commit 与原始日志 | XNU entry |
| S4 | XNU-entry | 可归属 XNU entry 的自身 marker，含阶段/版本/校验并可从原始日志复核 | XNU early-init 完成 |
| S5 | XNU-early-init | 可复核的 XNU early-init 阶段 marker 与状态，绑定同一设备启动证据链 | macOS 用户空间/桌面可用 |

## 证据记录必填字段

- 设备身份（仅在设备证据中；敏感标识脱敏）；
- 仓库 commit、上游 pin、构建 run；
- 镜像/候选路径、大小、SHA-256、manifest；
- 原始日志路径、大小、SHA-256；分析副本与原始文件分离；
- 最后成功 marker、未覆盖的下一阶段；
- 失败/重试情况及设备是否写入分区。

## 强制判定规则

1. CI green、源码存在、编译成功、驱动加载、RamDisk 块设备出现或 UniXNU 菜单显示均不能代替 S3/S4/S5。
2. TB710FU、OnePlus 或其他设备证据不能升级为 TB321FU 证据。
3. 证据损坏、来源不明、哈希缺失或 marker 无法归属时，标记“未验证”，不得猜测补齐。
4. 证据等级只允许在新增直接证据后升级；修订文档不能升级等级。
5. 任何设备结论必须与本轮具体镜像 SHA、commit、设备身份和原始日志形成闭环。
