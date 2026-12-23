# 实施任务队列（Architecture Review 后）

基线：研究评审前 main deeb72f；源代码最近基线 77b0dd5。每个任务领取时重新核对 branch/HEAD/status。一个 Agent 每轮一个 Task ID，独立 worktree/branch，一个任务一个 commit。本文不授权设备操作或大型资产下载。

## Execution status snapshot — 2026-12-23

| Task ID | 当前状态 | 已完成内容 | 未关闭项 |
|---|---|---|---|
| Y7-ADT-01 | HOST-SOURCE PASS | TB321FU identity verifier、GICv3 /arm-io/intc 生成、candidate build hard gate、7 个正反例、Preflight PASS。 | 尚未以完整候选镜像实际生成并验收 ADT；尚无真机 GIC 初始化证据。 |
| Y7-MEM-01 | IN PROGRESS / DEVICE DATA BLOCKED | 768 GiB 占位值硬失败；raw FDT envelope/解析器、多 bank 与静态 reserved-memory 测试、动态 reserved-memory 约束清单已实现；动态项明确 unresolved，不伪造物理地址。UEFI OneSend raw-FDT exporter 已推送。 | 动态分配结果仍需 live/post-allocation FDT 或权威 allocator 证据；UEFI build workflow 尚未确认；需真机无损 FDT 才能确认 bank/carveout 边界及 XNU usable map。 |
| Y7-PSCI-01 | HOST-SOURCE PASS / UEFI BUILD REVALIDATION QUEUED | Board-local ResetSystemLib 清零 ARM_MONITOR_ARGS Arg0..Arg17；SEC exception reset、BootShimProbe diagnostic reset、XNU panic、trap helper 与 arm_init opt-in reset 均已逐点审计；发现并补上 BootShimProbe 的 DSB；host tests 独立断言 direct SMC callsites。 | UEFI Build 51235164128 已由修复后的补丁触发，等待 patch-apply + firmware build 结果；真机 PSCI reset 行为未验证。 |
| Y7-LOG-01 | HOST-SOURCE PASS / DEVICE RETENTION BLOCKED | UEFI RamoopsAppend、XNU entry/mmupre/postvm/kprint/armini/bsdini writer 增加/保留适当 barrier；ring wrap、fail-closed、parser 与阶段顺序主机测试 PASS；PSCI reset caller inventory 与日志持久化顺序交叉复核。 | 0xA2000000 reset retention、Android pstore 读取和跨阶段实机 marker 可见性仍需设备证据。 |
| Y7-BOOT-01 | HOST-CONFIG PASS | 新增 xnu-early-minimal 独立 profile；关闭 UFS/SourceStorage、RAM block、GPU/Metal、DPU、CDC 和外围驱动；不注入 SMP/timebase 参数；ci_kernel.py 支持 --device 并在 Preflight 配置验证 PASS。 | profile 尚未进行 XNU build/prelink；vendor boot packaging 仍受 live-FDT/768 GiB hard gate 阻塞；不代表 XNU 已进入。 |

状态定义：HOST-SOURCE/HOST-CONFIG PASS 仅表示源码、主机测试或配置解析通过；UEFI BUILD PENDING 不得视为固件编译成功；DEVICE BLOCKED 不允许用推断值解除。
| Y7-XNU-01 | PATCH-APPLY PASS / NATIVE BUILD QUEUED BY PUSH | 固定 UniXNU/EDK2 pins；XNU early boot patch inventory；no-prelink native build workflow 使用 xnu-early-minimal，显式跳过 prelink/不取 IPSW；Preflight 将 0027–0030 应用到精确 pinned XNU 文件成功。 | 等待 xnu-early-minimal native workflow 结果；strict prelink 不运行，避免 kernelcache/大型 IPSW 下载。 |
| Y7-XNU-02 | HOST-SOURCE PASS | 六阶段 entry/mmupre/postvm/kprint/armini/bsdini marker；固定 42-byte XNUMARK1 v2 序号/checksum；C writer host simulation、ring wrap/fail-closed、精确 pinned XNU patch-stack apply PASS（64 checks）；新增 raw 2 MiB DBGC parser 与 Y7E0001–0010 主机推导诊断 PASS（52 checks）。 | native kernel 编译待 workflow；无真实 ring snapshot；Y7E 码不是内核 panic code；设备侧阶段可见性仍待，不声称 S4/S5。 |

## Batch 0 — 首轮启动阻塞清理（EP-1 / EP-2）

| Task ID | 优先级 | 任务范围 | 依赖 | 验收与停止条件 |
|---|---|---|---|---|
| Y7-ADT-01 | P0 | 审计 build_vendor_boot_b.py:minimal_dtb() 与 verify_adt.py；补齐 SM8650 GICv3 /arm-io/intc、ranges、TB321FU identity/schema；接入 candidate build hard gate。只修有可信来源字段。 | 无 | 当前缺陷明确 FAIL；修复正例 PASS；缺失 intc/ranges、错误 identity 均 FAIL；不得依赖 TB710FU baseline hash。 |
| Y7-ADT-02 | P0 | 已完成 CPU MPIDR/timebase source audit；`fdt_dump.py` 输出 CPU affinity、重复项、显式 cluster-type、timebase-frequency/clock-frequency 独立来源；FDT host fixtures 覆盖重复 MPIDR、缺失 reg 和 19.2/24 MHz 不混淆（Preflight PASS）。后续仍需扩展 ADT verifier，并移除 builder synthetic topology/timebase fallback。 | ADT-01 并行审查 | clean live FDT 两次同 SHA、enabled CPU MPIDR 唯一、CNTFRQ_EL0 独立实测后才允许写入；不从 XO/FDT/boot-arg 推导 CNTFRQ。 |
| Y7-MEM-01 | P0 | 梳理 DRAM banks、reserved-memory、UEFI map、DarwinBoot window、XNU excluded/outside 语义；设计 UEFI 侧无损 FDT dump 格式（长度、CRC、版本、SHA）和主机解析器。 | 无 | 对 0xC000000000 的 768 GiB 值增加硬失败；不虚构 12 GiB 连续区；真实 bank 数值无无损 FDT 前保持 BLOCKED。 |
| Y7-PSCI-01 | P0 | 全仓扫描 PSCI SYSTEM_RESET (0x84000009)、smc #0、ArmCallSmc；统一清零 x1-x3 的 reset ABI helper，覆盖 UEFI/BootShim/XNU。 | 无 | host/static tests 覆盖全部调用点与反汇编；遗漏调用点即 FAIL；不声称设备复位已验证。 |
| Y7-LOG-01 | P0 | 复核 0xA2000000..0xA2400000 owner/属性/映射生命周期；审查 0027/0028/0029 写入顺序、barrier/cache、环头和 reset retention 假设。 | MEM-01 静态部分 | 不用未经证明的 phystokv；独立 host ring/parser/fuzz tests；reset retention 未知则 BLOCKED。 |
| Y7-BOOT-01 | P0 | 追踪 board.toml → candidate builder → boot-args → resolved.config 最终参数；定义 xnu-early-minimal profile。 | ADT-01、PSCI-01 | 默认关闭 NativeUFS/SourceStorage、GPU/Metal/addon、DPU、Touch、Audio、Wi-Fi/BT、Camera/Sensors、OTG；保留 ABL GOP；manifest 审计最终参数。 |
| Y7-CAND-01 | P1 | 候选构建器一致性审查：UEFI/kernel/ADT/seed/boot-args/config/upstream pin/hash/size/自动恢复 marker。 | ADT-01、PSCI-01、BOOT-01 | host checks 和 manifest 自洽；不运行设备、不下载 rootfs；产物只标 host-verified。 |

## Batch 1 — XNU 主机侧集成（EP-2）

| Task ID | 优先级 | 任务范围 | 依赖 | 验收与停止条件 |
|---|---|---|---|---|
| Y7-XNU-01 | P0 | 固定 XNU/UniXNU patch inventory，确认 entry/VM/pmap/exception/SMP/IRQ/timer patch apply、编译和符号闭包；先审查 kernel run 51124564023（job cancelled，无 step 结果）与旧成功 run 的 head SHA。 | ADT-01、MEM-01 静态契约 | pinned upstream SHA 可复现；编译/prelink/tests 通过；未解决内存输入不升级。重跑 prelink 前必须确认 kernelcache 缓存命中，若可能下载大型 IPSW/kernelcache 则暂停并请求确认。 |
| Y7-XNU-02 | P0 | 集成 early marker/ring/parser host-only tests；定义 entry、mmupre、postvm、kprint、arm_init、bsd_init 阶段标记及失败码。 | LOG-01 | 单元/边界/fuzz tests；marker 有版本/序号/校验；不依赖 CDC worker；无设备证据仍为 S0/S1。 |
| Y7-XNU-03 | P1 | 建立 GICv3/CPU topology/timebase 初始化契约和 host/QEMU 检查（若现有工具链可用）。 | ADT-02 | 缺资源、重复 CPU、非法 IRQ/时基负例 FAIL；QEMU 不替代设备证据。 |

## Batch 2 — macOS root 与 headless 主机侧准备（EP-4）

| Task ID | 优先级 | 任务范围 | 依赖 | 验收与停止条件 |
|---|---|---|---|---|
| Y7-ROOT-01 | P1 | 审计 RootPolicies bundle、ADT 16-byte placeholder、DarwinBoot sidecar kernel.macho.vroot 生成/校验。 | CAND-01 | 合成小样本正反例；缺字段/hash mismatch/长度越界负例；无 rootfs 下载。 |
| Y7-ROOT-02 | P1 | SHNGROOT v1→v2 布局差距转为 host generator/validator；核对 vroot 表来源与输入 hash。 | ROOT-01 | v2 manifest、table hashes、GPT geometry、root/data non-overlap tests；无真实完整 root image 不得标可启动。 |
| Y7-ROOT-03 | P1 | TrustCache/RootPolicies/GpuAddon 占位符和 sidecar presence/hash gate；明确首轮 XNU 与第二轮 userland 输入差异。 | ROOT-01 | 缺失/错哈希/错误占位符均 FAIL；不绕过 AMFI/VerifiedRoot。 |
| Y7-USER-01 | P2 | headless launchd job 依赖分析清单；root image 可用前只定义 schema，不臆测 job 集。 | ROOT-02 | 有实际 root image 后离线扫描 plist/RequireSuccess/firmlinks；没有 image 时标 UNKNOWN。 |

## Batch 3 — 驱动栈准入（EP-3，不阻塞首轮 XNU）

| Task ID | 优先级 | 任务范围 | 依赖 | 验收与停止条件 |
|---|---|---|---|---|
| Y7-DRV-01 | P1 | 将 27 项硬件矩阵分为 boot-critical / second-boot / post-userland / deferred；每项绑定资源 manifest、driver owner、firmware license/hash、fallback。 | BOOT-01 | 确定 minimal boot set；未知资源/固件为 BLOCKED/UNKNOWN；不把参考数据当设备事实。 |
| Y7-DRV-02 | P2 | UFS/Block 纯主机协议测试：GPT CRC/越界、LUN ready timeout、PRDT、SMMU CB/SMR 分配、queue rollback。 | DRV-01 | 正反例和故障注入通过；runtime_qualified=false 保持到设备证据。 |
| Y7-DRV-03 | P2 | USB CDC/OTG、共享 Apps SMMU、PMIC/ADSP 共享资源与 fallback；清理 TB710FU VID/PID/序列号/PHY 假设。 | DRV-01 | 模块独立开关；失败不破坏恢复/CDC；无未审固件；许可证清楚。 |
| Y7-DRV-04 | P3 | GPU/Metal/DPU/Audio/Wi-Fi/BT/Camera/Sensors/Touch/高刷/休眠分批移植。 | 对应资源/固件/驱动依赖 PASS | 不进入首次 XNU 候选默认配置；每模块独立任务、测试和回退。 |

## 推荐领取顺序

1. 首先领取 Y7-ADT-01（EP-1；生成器、verifier 和测试由同一任务 owner 管理）。
2. 独立 worktree 并行：Y7-MEM-01、Y7-PSCI-01、Y7-ADT-02。
3. P0 契约稳定后执行 Y7-LOG-01 和 Y7-BOOT-01。
4. 再推进 Y7-XNU-01/02；不得越过内存/日志门槛。
5. Root/driver 任务只在依赖通过后进入。

## 全局停止条件

- 地址、长度、CPU affinity、IRQ、clock、reset、power、DMA/SMMU owner 缺乏可信来源：BLOCKED，不猜值。
- 上游 pin、工具版本、输入 hash 与 manifest 不一致：停止构建并保留差异。
- 需要设备数据才能解阻：只实现采集格式、解析器和 host tests；实际采集留给用户/本地环境。
- 需要大型 rootfs/KDK/IPSW、私有固件下载或读取 ignored backup：停止并请求单独授权。
- 分区写入、擦除、切槽、GPT/recovery_b/ABL/XBL 操作：禁止。


## 2026-12-23 memory / PSCI / native-build update

新增 [`Y7_MEM_01_MEMORY_CONTRACT_AUDIT.md`](Y7_MEM_01_MEMORY_CONTRACT_AUDIT.md)。当前只记录源码可证明的交叉层事实，不改任何物理地址。特别登记 `0xd0000000:0x10000` outside-reserved 项在 MemoryMapLib 中没有同名 descriptor，必须先追踪 pinned runtime 消费语义和 owner/source，不能简单要求它映射成 EFI descriptor，也不能忽略此差异。

已按 pinned 源码补充 `Y7_MEM_01_MEMORY_CONTRACT_AUDIT.md` 的 excluded/outside 语义：excluded 是窗口内部的不可用页；outside 是窗口外 EFI ConventionalMemory 候选，XNU 还会应用 DRAM lower bound、outside-kept 和逐页 probe。PSCI 复核补上 BootShimProbe diagnostic reset 的 `dsb sy`，并增强测试分别覆盖 XNU trap helper 与 arm_init reset callsite。`xnu-early-minimal` native-only workflow 已排队，严格 prelink 未启动。
