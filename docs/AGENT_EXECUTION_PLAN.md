# 阶段 2C 后半程：研究整合后的主机侧实施计划

计划输入：研究报告完成后的 main deeb72f；源代码最近基线 77b0dd5。此后已按 Y7-ADT-01 → Y7-MEM-01 → Y7-PSCI-01 → Y7-LOG-01 → Y7-BOOT-01 推进主机侧实现。领取任务时重新核对最新 main。目标是在不执行真机验证和任何设备操作的前提下，完成可由主机侧解决的架构契约、自动化门禁、构建与测试准备。

## 当前判断

- 三层研究：3/3 任务书完成，15/15 专题报告进入 main。
- Architecture Review 基线结论仍为 CONDITIONAL PASS；当前 G2 尚未通过，原因是 UEFI 集成编译待完成、clean live-FDT/DRAM bank 未取得、ADT-02 CPU/timebase 契约仍阻塞。
- Y7-ADT-01：TB321FU identity/GICv3 ADT verifier、candidate hard gate 和 7 个正反例已 HOST-SOURCE PASS；完整候选镜像/设备 GIC 未验收。
- Y7-MEM-01：768 GiB guard、raw-FDT OneSend exporter、envelope/parser 和 bank/reserved-memory host tests 已完成；UEFI build pending，真实 DRAM map DEVICE BLOCKED。
- Y7-PSCI-01：ResetSystemLib Arg0..Arg17 全清零、DSB、SEC exception direct SMC 修正和 caller audit 已 HOST-SOURCE PASS；UEFI build pending，设备 reset 未验证。
- Y7-LOG-01：UEFI/XNU writer barriers、ring/marker host tests 已 HOST-SOURCE PASS；reset retention 和 Android pstore 可见性 DEVICE BLOCKED。
- Y7-BOOT-01：xnu-early-minimal profile 已通过 pinned UniXNU host configure；尚未 build/prelink，不能视为 XNU entry。
- Y7-XNU-01：patch inventory 已整理；Preflight 已将 0027–0030 完整应用到精确 pinned XNU 文件；no-prelink native arm64e build workflow pending，尚无编译结论。
- Y7-XNU-02：entry/post-VM marker 与 ring/reset host tests 已通过；kprint/arm_init/bsd_init 阶段 marker 和版本化记录协议仍待实现。
- 白色顶栏仅作 handoff 视觉佐证；正式 S3 DarwinBoot 文本 marker 尚缺。S4 XNU entry、S5 early-init、bsd_init、root mount、launchd 均未验证。
- 完整 rootfs 未完整下载；Data seed 不是 rootfs。

## 唯一任务入口

详细 Task ID、依赖、owner、验收与停止条件见 engineering/IMPLEMENTATION_BACKLOG.md。

### Batch 0 — EP-1 平台契约

1. Y7-ADT-01：HOST-SOURCE PASS；后续补完整候选镜像验收。
2. Y7-ADT-02：审计 MPIDR、cluster type、timebase；无可信来源的数据保持 BLOCKED。
3. Y7-MEM-01：HOST 工具 PASS；UEFI 集成编译 pending，clean FDT 采集仍由设备侧执行。
4. Y7-PSCI-01：HOST-SOURCE PASS；UEFI 集成编译 pending，设备复位行为未验证。
5. Y7-LOG-01：HOST-SOURCE PASS；reset retention 继续 DEVICE BLOCKED。
6. Y7-BOOT-01：HOST-CONFIG PASS；profile 未 build/prelink，package 受 live-FDT gate 阻塞。
7. Y7-CAND-01：统一候选输入与 manifest，绑定精确 SHA。

### Batch 1 — EP-2 XNU 主机侧集成

Y7-XNU-01：pinned XNU 0027–0030 patch-stack apply PASS；native arm64e build pending，strict prelink 暂缓。  
Y7-XNU-02：六阶段 marker 和 host/pinned-apply checks PASS；下一步补 failure code 与阶段缺失诊断，不把 marker 误作 device evidence。  
Y7-XNU-03：CPU/GIC/timebase 契约检查；QEMU 不替代设备证据。

### Batch 2 — EP-4 macOS 系统准备

Y7-ROOT-01：RootPolicies placeholder/bundle 与 vroot sidecar 生成校验。  
Y7-ROOT-02：SHNGROOT v2 generator/validator、GPT geometry 和 root/data 边界。  
Y7-ROOT-03：TrustCache/RootPolicies/GpuAddon sidecar presence/hash gates。  
Y7-USER-01：headless launchd job inventory schema；root image 不可用前不臆测 job 集。

### Batch 3 — EP-3 驱动准入

Y7-DRV-01：27 项硬件矩阵重新分层，形成首轮最小驱动集。  
Y7-DRV-02：UFS/GPT/SMMU/PRDT/队列失败路径 host tests。  
Y7-DRV-03：USB/CDC/OTG、Apps SMMU、PMIC/ADSP 共享资源与 fallback 审计。  
Y7-DRV-04：GPU/Metal/DPU/Audio/Wi-Fi/BT/Camera/Sensors/Touch 等后续独立移植。

## Gate 与退出条件

| Gate | 必须满足 | 不代表 |
|---|---|---|
| G0 Research Complete | 3/3 任务书和 15 份专题报告存在 | 技术阻塞已解决 |
| G1 Architecture Review | 接口/风险/依赖/证据口径一致；P0 有处理任务 | 代码已修复 |
| G2 EP-1 Host Ready | ADT/schema、reset ABI、内存边界保护、最小 boot profile、日志 host tests 通过 | DRAM bank 实测或真机启动 |
| G3 EP-2 Host Ready | XNU pinned build/prelink/marker/parser/VM/IRQ 静态测试通过 | S4/S5 设备证据 |
| G4 EP-4 Candidate Ready | root policy/vroot/trustcache/SHNGROOT v2 生成校验通过，headless 输入可审计 | rootfs 已下载/写入或 launchd 已运行 |
| G5 Device Validation | 用户/本地环境按独立测试卡执行 | 不属于本计划执行范围 |

每个 Task ID 一个 commit；并行任务使用独立 worktree/branch；主协调 review diff 和实际测试结果后集成。未运行的测试不得写 PASS。
