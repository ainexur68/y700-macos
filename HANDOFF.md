# 项目交接（HANDOFF）

状态快照：2026-12-23（ADT 与 live-FDT 主机/源码工作推进后）。  
评审输入基线：deeb72f11f6a0f83bff5ccff0d2cf9c1601a0f13；评审结果提交：91cfd736c18ad59f190b432f8c350316eaeb1375；README 导航提交：6e58eb18825cc150123a6aa283b8f906d544675a。  
源代码基线：77b0dd5a73bc31ddb6bd429c775a37d4a3d5bf67。该基线之后 7 个提交经 GitHub compare 核验，未修改固件、DarwinBoot、XNU 或构建源码；变化为 harness/交接/原则/路线/研究文档。  
当前 main HEAD：fd09223fb3a9014681f57c0b3ee407f2b13a2b01。近期工作已完成 Y7-ADT-01 主机/源码闭环，并推进 Y7-MEM-01 的 FDT 采集、完整性封装和解析器；未执行任何设备操作。

## 当前状态摘要

- 研究交付：3/3 任务书完成，15/15 专题报告进入 main。
- 架构评审：ARCHITECTURE_REVIEW_2026-12-23.md，结论 CONDITIONAL PASS；研究足以确定路线，但 P0 架构契约未修复。
- 当前工程阶段：EP-1 平台契约清理。Y7-ADT-01 为 HOST-SOURCE PASS；Y7-MEM-01 代码路径已推送但 UEFI 编译工作流待运行，真实 DRAM bank 仍因缺少无损设备 FDT 而 BLOCKED。
- 设备证据：已有 UEFI/payload 链证据；DarwinBoot 白色顶栏为 handoff 视觉佐证；r1-auto 55 秒后 PSCI 自动复位回 Android。因无可复核 XNU 文本日志，正式 S3 marker、S4 XNU entry、S5 early-init 均不得标 PASS。bsd_init、root mount、launchd 均无设备证据。
- CI 证据复核：UEFI run 51091908227 的 firmware job 成功（patch check、source-only UEFI、LZMA variant、artifact upload 均成功），但 publish job 失败，故整个 workflow conclusion=failure；不能写成整个 CI PASS。Kernel run 51124564023 的唯一 kernel job 被 cancelled，steps 未返回，不能作为编译失败或成功证据。Kernel run 51116968945 虽成功，但 head SHA 为较早的 077871d，不覆盖 77b0dd5 的后续改动。
- 主机侧 Preflight：[run 51221485308](https://github.com/ainexur68/y700-macos/actions/runs/51221485308) 对代码提交 8c7bbd47b9a90ca6f299fe9fd5ea04881d9554f8 已整体 PASS；包含 ADT 正反例、FDT dump envelope/多 bank/reserved-memory parser、768 GiB guard、UEFI/board ASan+UBSan host tests、UniXNU board config 和 shell syntax。随后 fd09223 仅更新计划状态文档。该结果不包含 XNU kernel prelink，也不构成设备证据。
- UEFI 源码构建：[run 51221321350](https://github.com/ainexur68/y700-macos/actions/runs/51221321350) 对新增 live-FDT OneSend exporter 的构建仍处于 pending，尚无编译结论。Kernel prelink run 51124564023 仍未重跑：kernelcache cache miss 可能拉取大型 IPSW/kernelcache，未获确认不触发。
- 安全边界：本次无 ADB/Fastboot、无设备连接、无重启、无大型资产下载、无分区/卷写入。继续严格遵守 AGENTS.md，不扩大既有授权。

## 当前 P0 阻塞

1. Y7-ADT-01：TB321FU identity verifier、SM8650 GICv3 /arm-io/intc、candidate packaging hard gate 和 7 个正反例已完成，Preflight PASS。完整候选镜像实际 ADT 生成尚未验收，真机 GIC 初始化无证据。
2. Y7-MEM-01：已加入拒绝 0xC000000000（768 GiB）占位值的硬失败、raw-FDT OneSend 导出、主机 envelope/CRC32/SHA-256/FDT bank 与 reserved-memory parser。UEFI build run 51221321350 仍 pending；真机无损 FDT 未采集，真实 DRAM banks、动态 reserved-memory 和 12 GiB 映射继续 BLOCKED。操作说明见 docs/engineering/FDT_CAPTURE.md。
3. CPU MPIDR 有重复、cluster-type 值不可信；timebase 19.2 MHz / 24 MHz 冲突待追溯。
4. UEFI/BootShim 全部 PSCI SYSTEM_RESET 调用点尚未完成 ABI 审计；XNU reset patch 已清零 x1-x3 不等于全链路完成。
5. 0xA2000000 early log/ramoops 的 owner、映射、cache/barrier 与 reset retention 未闭环。
6. board.toml 默认启用 Native SourceStorage/UFS、CDC、GPU/Metal/addon、Touch、DPU 等，与首轮最小启动策略冲突；须追踪最终生效 boot-args/config 后统一 profile。
7. 第二轮 macOS root 路径缺 RootPolicies、kernel.macho.vroot、SHNGROOT v2、TrustCache 等输入；当前不应启用 SourceStorage。

## 唯一权威任务入口

- 开发原则：docs/DEVELOPMENT_PRINCIPLES.md。
- 三层研究任务书与 15 份专题报告：docs/research/。
- 横向裁决：docs/ARCHITECTURE_REVIEW_2026-12-23.md。
- 四工程包：docs/engineering/。
- 实施任务队列：docs/engineering/IMPLEMENTATION_BACKLOG.md。
- 唯一执行顺序：docs/AGENT_EXECUTION_PLAN.md。
- 安全规则：根目录 AGENTS.md。

## 下一步唯一建议

完成 Y7-MEM-01 的 UEFI 编译验收；若通过，保留设备侧 raw-FDT 采集为用户/真机步骤，不据此虚构 bank 数值。随后进入 Y7-PSCI-01：全仓扫描 reset SMC 调用点、统一 ABI helper 并增加 host/static tests。每个可独立验收的小步骤单独提交；不得顺手猜改 CPU/DRAM/timebase。

## 历史交接归档

此前 HANDOFF 内容已原样归档到 docs/archive/HANDOFF-20261223-pre-review.md。旧 HEAD、历史设备测试记录与旧“下一步”仅供追溯，不作为当前状态或任务指令。
