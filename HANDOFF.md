# 项目交接（HANDOFF）

状态快照：2026-12-23（按顺序完成 1–5 项主机侧实现后）。  
评审输入基线：deeb72f11f6a0f83bff5ccff0d2cf9c1601a0f13；评审结果提交：91cfd736c18ad59f190b432f8c350316eaeb1375；README 导航提交：6e58eb18825cc150123a6aa283b8f906d544675a。  
源代码基线：77b0dd5a73bc31ddb6bd429c775a37d4a3d5bf67。该基线之后 7 个提交经 GitHub compare 核验，未修改固件、DarwinBoot、XNU 或构建源码；变化为 harness/交接/原则/路线/研究文档。  
当前 main HEAD：4ac9fd250088878e10d8fc6908cd29651f0c4442。Y7-ADT-01、Y7-MEM-01 主机工具、Y7-PSCI-01、Y7-LOG-01、Y7-BOOT-01 已完成各自可在主机侧完成的部分；Y7-XNU-01/02 已完成 pinned patch-stack apply、六阶段 marker 和 raw ring parser 主机验收；未执行任何设备操作。

## 当前状态摘要

- 研究交付：3/3 任务书完成，15/15 专题报告进入 main。
- 架构评审：ARCHITECTURE_REVIEW_2026-12-23.md，结论 CONDITIONAL PASS；研究足以确定路线，但 P0 架构契约未修复。
- 当前工程阶段：EP-1 五项主机侧门禁已有实现。Y7-ADT-01、Y7-PSCI-01、Y7-LOG-01 为 HOST-SOURCE PASS；Y7-BOOT-01 为 HOST-CONFIG PASS；Y7-MEM-01 的采集/解析器主机测试 PASS。G2 仍未通过：UEFI 集成构建 pending、真实 DRAM map/ADT-02 仍缺设备数据。
- 设备证据：已有 UEFI/payload 链证据；DarwinBoot 白色顶栏为 handoff 视觉佐证；r1-auto 55 秒后 PSCI 自动复位回 Android。因无可复核 XNU 文本日志，正式 S3 marker、S4 XNU entry、S5 early-init 均不得标 PASS。bsd_init、root mount、launchd 均无设备证据。
- CI 证据复核：UEFI run 51091908227 的 firmware job 成功（patch check、source-only UEFI、LZMA variant、artifact upload 均成功），但 publish job 失败，故整个 workflow conclusion=failure；不能写成整个 CI PASS。Kernel run 51124564023 的唯一 kernel job 被 cancelled，steps 未返回，不能作为编译失败或成功证据。Kernel run 51116968945 虽成功，但 head SHA 为较早的 077871d，不覆盖 77b0dd5 的后续改动。
- 主机侧 Preflight：[run 51226931605](https://github.com/ainexur68/y700-macos/actions/runs/51226931605) 对代码/测试提交 a5302c76ce5f5edd6fde7d19c4aedf9d1aba6e88 整体 PASS；包括 ADT fixtures、FDT envelope/parser/768 GiB guard、PSCI poisoned-register tests、UEFI ramoops writer、XNU 0027–0030 对精确 pinned XNU 文件的 patch apply、六阶段 marker host tests（64 checks）、raw 2 MiB DBGC parser tests（52 checks）、默认及 xnu-early-minimal UniXNU configure、harness 和 shell syntax。之后 fe23701、cc19dc6、4ac9fd2 仅更新文档。该结果不包含 UEFI 集成编译、XNU native build/prelink 或设备证据。
- UEFI 集成构建：[run 51226855144](https://github.com/ainexur68/y700-macos/actions/runs/51226855144) 仍处于 pending，尚无编译结论。XNU early-minimal native build：[run 51225854798](https://github.com/ainexur68/y700-macos/actions/runs/51225854798) 仍处于 pending；工作流只运行 `ci_kernel.py native --device profiles/xnu-early-minimal`，不执行 strict prelink、不下载 IPSW/kernelcache。旧 kernel prelink run 51124564023 仍未重跑。
- 安全边界：本次无 ADB/Fastboot、无设备连接、无重启、无大型资产下载、无分区/卷写入。继续严格遵守 AGENTS.md，不扩大既有授权。

## 当前 P0 阻塞

1. Y7-ADT-01：TB321FU identity verifier、SM8650 GICv3 /arm-io/intc、candidate hard gate 和 7 个正反例 HOST-SOURCE PASS；完整候选镜像 ADT 生成尚未验收，真机 GIC 初始化无证据。
2. Y7-MEM-01：768 GiB guard、raw-FDT OneSend 导出、Y7FDTDMP envelope、CRC32/SHA-256、bank/reserved-memory parser 和主机测试已 PASS；UEFI build run 51224229976 pending。真机无损 FDT 未采集，真实 DRAM banks、动态 reserved-memory 和 12 GiB 映射继续 DEVICE BLOCKED。操作说明见 docs/engineering/FDT_CAPTURE.md。
3. Y7-ADT-02：CPU MPIDR 重复、cluster-type 不可信、timebase 19.2 MHz / 24 MHz 冲突待源头追溯；无 clean FDT 前不得写入推断值。
4. Y7-PSCI-01：Board-local ResetSystemLib 清零 ARM_MONITOR_ARGS Arg0..Arg17，DSB 后调用 SMC；UEFI SEC exception direct reset 清 x1-x3；BootShimProbe、XNU panic/early reset caller 已审计。Preflight PASS，UEFI build pending，设备 PSCI 行为未验证。
5. Y7-LOG-01：UEFI/XNU ring writer barrier、UEFI writer wrap 行为和 XNU marker host/static tests PASS。0xA2000000 reset retention、Android pstore 读取和跨阶段实机 marker 可见性仍 DEVICE BLOCKED；0xAC300000..0xAC400000 是不同的 DXE snapshot 区域。
6. Y7-BOOT-01：xnu-early-minimal profile 已通过 pinned UniXNU host configure；仅保留平台/CPU/CoreCrypto/early-log，默认关闭 UFS/SourceStorage、RAM block、GPU/Metal、DPU、CDC 和外围驱动，不注入 SMP/timebase 覆盖。尚未 kernel build/prelink。
7. Y7-XNU-01：新增 [XNU early boot inventory](docs/engineering/XNU_EARLY_BOOT_INVENTORY.md) 和 no-prelink native build workflow；workflow queued，尚无编译结果。
8. Y7-XNU-02：entry/mmupre/postvm/kprint/armini/bsdini 六阶段 marker、固定 42-byte XNUMARK1 v2 序号/checksum、ring host simulation、reset ABI/barrier 和 pinned patch-stack apply PASS（64 checks）；raw 2 MiB DBGC parser 和主机推导诊断 PASS（52 checks）。Y7E 诊断码不是内核 panic code，尚无真实 ring snapshot。
9. 第二轮 macOS root 路径仍缺 RootPolicies、kernel.macho.vroot、SHNGROOT v2、TrustCache 等输入；当前不应启用 SourceStorage。

## 唯一权威任务入口

- 开发原则：docs/DEVELOPMENT_PRINCIPLES.md。
- 三层研究任务书与 15 份专题报告：docs/research/。
- 横向裁决：docs/ARCHITECTURE_REVIEW_2026-12-23.md。
- 四工程包：docs/engineering/。
- 实施任务队列：docs/engineering/IMPLEMENTATION_BACKLOG.md。
- 唯一执行顺序：docs/AGENT_EXECUTION_PLAN.md。
- 安全规则：根目录 AGENTS.md。

## 下一步唯一建议

等待 UEFI build 51226855144 与 XNU native build 51225854798 的真实结果，不触发 strict prelink。XNU 六阶段 marker 与 raw ring parser 已通过主机验收；下一项推进 Y7-ADT-02：追溯 MPIDR 重复和 19.2/24 MHz timebase 冲突的来源，补充 source-level tests，但不根据推测写入 CPU topology 或 timebase 覆盖。没有 clean live-FDT 的 CPU/DRAM/timebase 数值保持 BLOCKED。每个可独立验收的小步骤单独提交。

## 历史交接归档

此前 HANDOFF 内容已原样归档到 docs/archive/HANDOFF-20261223-pre-review.md。旧 HEAD、历史设备测试记录与旧“下一步”仅供追溯，不作为当前状态或任务指令。
