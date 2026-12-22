# 阶段 2C 后半程：加速 XNU 首次实测执行计划

> **最新状态基线**：`main` HEAD `77b0dd5a73bc31ddb6bd429c775a37d4a3d5bf67`（2026-12-23）；T0–T5、A1、A3、B1–B3 及 `0029` 早段自动复位均已合入；`r1-diag` 已取得 R1 白栏视觉交接实证，`r1-auto` 已实证 55s 无人值守自动热复位回到 Android（pstore 仍为空，`77b0dd5` 已修复 PSCI `x1-x3=0` 与 `0027` 偏移并触发 CI `51124564023`）。
> **目标**：在零分区写入与**内置 USB 可恢复自动复位**前提下，取得 TB321FU 的 `XNUMARK1 v2`（`entry`/`mmupre`/`postvm`/`kprint`）可复核文本证据；先拿阶段性反馈，不等待外围硬件完善。
> **状态**：T0–T5、A1/A3/B1/B2/B3 已完成；A2 环契约 PASS（`dram-size` 常量待无误码 FDT 仍 BLOCKED）；T7 R1 视觉手交通过，R2/R3 文本待测。
> **授权**：按 [AGENTS.md](../AGENTS.md) §4（2026-12-23），零写入只读探测、`adb reboot bootloader` 及**内置有界 PSCI/ColdReset 自动恢复**的 `fastboot boot` 已授权无人值守执行；所有分区写入、擦除、切槽及 `userdata-root.img` 下载仍严格禁止。

## 1. 已完成项与当前阻塞

| 项目 | 状态 | 依据 |
|---|---|---|
| T0 基线 | PASS | 交接记录 |
| T1 pstore 采集器 | PASS | `f2743ed`，mock 覆盖 fastboot 失败、多设备、ADB 离线、pstore 占位、slot 变化 |
| T2 mailbox | PASS（有残余风险） | `3ec94a4`，64 MiB window、57 项边界测试；BootShim producer stale mailbox 等仍是残余项 |
| T3 构建复现 | PASS | `57458fe`，112 项检查 |
| T4 DarwinBoot 调用链审计 | PASS（源码审计） | `e0d05e2`；无 DarwinBoot 实机执行证据 |
| T5 日志保全调查 | PASS（调查完成，不等于通道已实现） | `2110a4f` + `T5_XNU_LOG_SINK_EVALUATION.md` |
| PackedRAMDisk | PASS（主机侧） | `1bc9bf1`，`PackedRAMDisk` / `DBRDISK1` 合约与测试 |
| T2 后 UEFI | PASS（CI/主机侧） | Run `51007488053`；LZMA boot image SHA-256 `2e5afcbe471ef29e0591cf2bd80f1973db150cedb9be4e7e5496babc4b5095d8` |

当前阻塞：
1. XNU early logger 未实现；`0xA2000000` 预计位于 DarwinBoot 5 GiB span 之外，不能假设 `phystokv` 可访问。
2. ADT 当前 `dram-base=0x80000000`、`dram-size=0xC000000000`（768 GiB）；必须查明字段语义并与真实 TB321FU RAM banks 对齐，禁止猜改成“12 GiB 连续内存”。
3. DarwinBoot 补丁 0002 后 `test-kernel-parser.py` 编译失败，LZMA parser 覆盖不足；不得删测或跳过。
4. 旧 `stage2-packed` 候选使用 T2 收紧前 UEFI；最终候选必须用上述新 UEFI 重建。

## 2. 工作拆分：A 组并行，B 组依赖集成

并行 Agent 必须使用独立 worktree/分支或明确文件所有权；禁止同时修改同一文件。每个任务一个 commit，主协调 Agent review 后再合并。

### Batch A：三个可并行主机任务

#### A1 — provisional XNU candidate（P0，主机侧）
- 使用新 UEFI SHA `2e5afcbe…95d8` 与现有 packed payload，构建 `default="xnu"` provisional candidate。
- 首次启动参数采用保守 GOP 配置，GPU/DPU/Wi-Fi/BT 关闭；核对 FAT、TOML、PackedRAMDisk、DBRDISK1、kernel/ADT/seed 哈希、boot header、ABL 临时启动尺寸、manifest。
- 将当前 DRAM 元数据问题显式标为 provisional；该产物**不可上机**。不下载 rootfs、不运行设备命令。
- 交付：产物路径/大小/SHA、命令、host tests、未解决输入；大镜像留在 gitignored `inputs/`。

#### A2 — ADT / DRAM / ramoops 地址契约（P0，只读优先）
- 追溯 `build_vendor_boot_b.py:minimal_dtb()`、DarwinBoot ADT 解析、XNU `is_dram_addr()` / `pmap_map_bd()` / bootstrap mapping。
- 以无误码 TB321FU live FDT 来源核对每个 RAM bank、reserved range；已有 pstore 有位误码，不能把错误十六进制值当精确证据。
- 分清物理 RAM、UEFI reserved、DarwinBoot window、XNU VA mapping；审查 `0xA2000000..0xA2400000` owner、长度、cache 属性、DBGC ring 格式。
- 输出 `dram-base/dram-size` 的真实语义与断言。缺少可靠 FDT 或语义不明则 BLOCKED，不改常量。
- 不实现 logger、不连接设备。

#### A3 — DarwinBoot LZMA parser 测试修复（P1）
- 复现并保留 0002 后 `test-kernel-parser.py` 完整编译错误。
- 定位测试 harness、宏/头文件、链接依赖或 parser 本身的问题；增加有效 LZMA、截断、长度错误、坏头等 fixture。
- 不得删断言、跳过测试或只做源码字符串检查。
- 交付独立测试/最小修复与前后结果；不碰设备。

### Batch B：A2 通过后按顺序执行

#### B1 — XNU entry marker（P0，A2 PASS 后）
- 在 `start_first_cpu` 最早可控位置加固定格式 XNU 自身 marker，不依赖 C runtime、线程、IOKit、`kprintf` 或 CDC worker。
- 只有 A2 证明物理地址安全且 DBGC 格式兼容后，才允许写现有 ramoops；否则先选有证据的保留区/回收路径。
- 保留 UEFI ring/header；明确单写者、容量、回绕、cache/barrier、重入/panic 行为；marker 至少含 magic、版本、阶段 ID、序号、校验。
- 交付 host ring/parser tests、源码路径证明和编译结果；无设备证据仍为 S0/S1。

#### B2 — post-VM 最小日志（P0，B1 PASS 后）
- 在首次 `kprintf` 前后记录阶段 marker；用 A2 审定的映射 API/页属性，不得用未经证明的 `phystokv`。
- 先做阶段 marker，再评估完整 kprintf sink；不前移 CDC worker。
- 覆盖映射失败、非法地址、环损坏、满环、回绕、panic；原始 UEFI 日志必须保留。
- 交付 host tests + pinned XNU 编译 + 可回收格式验证。

#### B3 — 最终候选集成构建（P0，A2/A3/B1/B2 合并后）
- 重跑 kernel prelink、DarwinBoot parser、UEFI patch check/build、board checks 与相关 host tests。
- 使用 T2 后 UEFI 与最新 kernel/ADT/seed 重建最终 `default="xnu"` candidate。
- manifest 绑定输入 commit、pinned upstream SHA、工具版本/哈希、镜像尺寸/SHA；核对 FAT 回读、PackedRAMDisk/DBRDISK1、ADT、kernel、ABL 临时启动限制和 marker。
- 验收仅为 `host-verified-xnu-candidate`，不是设备启动证据。

## 3. 首次实测分段目标

| 轮次 | 唯一目标 | 通过证据 |
|---|---|---|
| R1 | DarwinBoot 真实执行 | `DARWINBOOT: loader v2 installed` 或 Boot 内部 marker；DXE driver loading 行不算 |
| R2 | XNU entry | XNU 自身 entry marker，带阶段 ID/校验 |
| R3 | XNU early-init | `arm_vm_init` 前后 marker、首次 `kprintf initialized` 或等价证据 |
| R4 | macOS 启动流程 | root mount、launchd、GUI 等可复核日志 |

R1–R3 以早期反馈为目标，不要求首轮点亮桌面。R4 才是 macOS 用户空间目标。R1–R3 未取得稳定证据前，不下载 14.13 GB `userdata-root.img`；进入 R4 前再核对版本、容量、流量并由用户确认下载。data seed 不等于完整 rootfs。

## 4. T7 设备测试门槛与无人值守规则

所有上机候选必须先满足 [AGENTS.md](../AGENTS.md) §4（2026-12-23）的**强制 USB 可恢复约束**（UEFI 异常/退出走 `EfiResetCold`；XNU 早段 `LowExceptionVectorBase`、pre-CDC panic 与检查点走 PSCI `SYSTEM_RESET` `0x84000009` 且清零 `x1-x3`），随后可无人值守执行 `capture_pstore_after_boot.sh`（`adb reboot bootloader` → `fastboot.exe -s <serial> boot <candidate.img> < /dev/null` → 0.2s 轮询回收 pstore → 核对 `slot=_a` 与 `boot_completed=1`）。禁止 flash/erase/切槽/GPT/`recovery_b`；失败时记录最后成功 marker 与原始日志后停止。

**最新实测进展（截至 `77b0dd5`）**：
- `r1-final`（`fb291c3c…b8d`）：超时未回（需手动恢复，已停用无自动复位候选）。
- `r1-diag`（`bc74fbdd…2f6b`，UEFI `51091908227`）：屏幕顶部 1/16 **纯白横条**（`e3b3febe…jpg`），证实 DarwinBoot 5 色交接阶段全通过并到达 `br x1`（R1 视觉通过）。
- `r1-auto`（`b25a2ba6…9a533`，Kernel `51116968945` + `0029` `tb321fu-early-reset=2`）：**55s 无人值守自动热复位回到 Android `HA25G8YB`**，但 `/sys/fs/pstore/console-ramoops-0` 不存在（`last_size=65`）。`77b0dd5` 已补清零 `x1-x3` 并修正 `0027` 非回绕偏移，待 CI `51124564023` 后继续验证。

## 5. 参考项目与外围功能重新排序

- `REFERENCE_PROJECT_COMPARISON.md` 复核不阻塞零写入 R1–R3；必须在任何分区写入、rootfs 落盘或阶段 3 外围硬件复用前完成。
- 首次 XNU 测试只用保守 GOP 路径。GPU/DPU/Wi-Fi/BT/音频/高刷/休眠/双口 OTG 全部后置；按日志定位后逐项启用。

## 6. Agent 分工与每轮清单

| 角色 | 任务 | 不得触碰 |
|---|---|---|
| Agent A：构建 | A1 provisional candidate；B3 final candidate | 不改 XNU logger/MemoryMap/CDC；不跑设备 |
| Agent B：内存/日志 | A2 地址契约；A2 PASS 后 B1、B2 | 不改候选构建器；不下载 rootfs；不接触设备 |
| Agent C：测试 | A3 parser 测试；logger/ring 独立 host tests | 不改内存策略/启动参数；不接触设备 |
| 主协调 Agent | 基线、review、逐 commit 合并、全量回归、HANDOFF、T7 测试卡 | 不代替用户授权设备测试 |

每个 Agent 每轮只做：①核对 branch/HEAD/status/recent commits；②领取一个任务并声明文件所有权、验收命令和停止条件；③完成一个任务、跑专属测试、提交一个 commit；④报告 PASS/FAIL/BLOCKED、起止 HEAD、文件、命令/退出码、产物 SHA、风险及设备操作（必须 none）。A2 未 PASS 不做 B1；B1 未 PASS 不做 B2；A2/A3/B1/B2 未 PASS 不做 B3；B3 未 PASS 不申请 T7。

## 7. 绝对边界

- 零分区写入：不 flash、不 erase、不切槽、不改 GPT、不触碰 recovery_b。
- 未内置 USB 可恢复自动复位机制的候选镜像禁止无人值守上机。
- 失败保留完整原始日志、大小与 SHA-256。
- 不下载 14.13 GB rootfs，直到 R1–R3 达标且用户确认进入 R4。
- CI green、驱动加载、RamDisk 成功、UniXNU 菜单或参考设备结果不能代替 XNU `entry`/early-init 文本实机证据。
- 不启动阶段 3/4 外围硬件移植。
