# 本地 Agent 执行计划与能力边界

> **基线**：仓库 HEAD `019b39135bc86dc1b97d489a0d2bcb9385d65c0b`（2026-12-22）；本文件只定义下一轮任务粒度、交付物和停止条件，不代表任务已执行。
> **当前阶段**：阶段 2C 准备；阶段 2B 的 payload mailbox / FAT / `unixnu.toml` / UniXNU 启动项链路已获 TB321FU 零写入实机证据，DarwinBoot 与 XNU 仍未验证。
> **安全状态**：禁止分区写入、擦除、切槽、GPT 修改和 recovery_b 写入；本计划不授权任何设备操作。

## 1. 基线与已知事实

- 最新 HEAD：`019b39135bc86dc1b97d489a0d2bcb9385d65c0b`，提交 `docs(tb321fu): align evidence boundaries across handoff and docs`。
- 最新关联 Preflight：Run #45，`50993248818`，completed/success。通过项包括 board overlay / memory map、UEFI 与 board host tests（ASan + UBSan）、UniXNU board config、shell syntax。它不是新的 UEFI build，也不是设备启动验证。
- 最新 UEFI build 证据仍是 Run #26（`50984400316`，commit `68ef1ec`），产物 SHA-256 `8c2c283a4a8cd6614af5e241883cb49e784314001fa71c416be783fbcebe7f47`。
- 阶段 2B 两轮 pstore 证明 mailbox → packed payload decode → FAT → `unixnu.toml` 5 entries → Reset action。没有 DarwinBoot execution、kernel load / handoff、XNU entry 或 early-init 证据。
- 参考项目报告的正文仍有历史快照段落；主线判断以最新 HANDOFF / ROADMAP / XNU_EARLY_TEST_PLAN 为准，报告中的参考设备声明不得提升为 TB321FU 证据。

## 2. 本地 Agent 能力边界

### 2.1 已由本轮仓库记录证明可完成

1. 修改仓库源码、patch、Python / shell 工具和交接文档，并形成独立 commit。
2. 运行主机侧 Python / shell 校验、镜像结构检查、FAT 回读与哈希清单。
3. 通过 GitHub Actions 触发并检查 Preflight / UEFI build；必须区分两类 workflow 的覆盖范围。
4. 在本机 WSL2 + Windows 互操作可用时调用 Windows 版 ADB / Fastboot，执行只读查询、`adb reboot bootloader`、`fastboot boot`，并采集 pstore。**Linux 版 fastboot 在该 WSL2 环境不能直接访问 USB**；Windows .exe 调用需按 AGENTS.md 追加 `< /dev/null`。

### 2.2 不得假设已具备

1. 不得假设 Linux/WSL 可直接访问 USB；先核对 Windows interop 和设备枚举。
2. 不得假设 Fastboot 与 ADB 的第一个枚举设备就是同一台设备；必须显式 serial 或证明唯一设备。
3. 不得把 CI green、驱动加载、RamDisk block device、UniXNU 菜单等同于 DarwinBoot / XNU 成功。
4. 不得把 TB710FU 的 CDC VID/PID、序列号、端点和驱动绑定当作 TB321FU 实测事实。
5. 不得假设 ramoops 在 DarwinBoot / XNU 执行后仍保留完整日志。
6. 不得依赖 `/tmp` 中未声明、未版本化的临时工具路径来声称构建可复现。
7. 不得要求 Agent 通过 GitHub 仓库取得被 .gitignore 排除的本机备份、私有固件或本地原始日志；这些内容必须在本机工作区检查并仅汇报脱敏元数据。

### 2.3 每个任务包的执行限制

- 一个任务包只解决一个可独立验收的问题；不同时改 BootShim、RamDisk、采集器和启动配置。
- 先读当前 HEAD 和工作树状态。若本地存在未提交改动或与远端 HEAD 不一致，先报告，不得覆盖或 reset。
- 修改前列出目标文件、预期行为和测试命令；修改后报告 diff 摘要、测试结果和未覆盖项。
- 未经用户单独确认，不执行任何设备操作；本轮计划阶段不执行 `fastboot boot`。
- 永久禁止 `fastboot flash`、`erase`、`--set-active`、GPT 修改、recovery_b 写入，以及 `flash_stage2.sh --apply`。

## 3. 新一轮主线与任务包

T0 必须先完成；T1–T5 在同一基线下可独立并行，但各自单独验收；T6 等待 T1–T5 全部通过，T7 再等待用户对具体设备测试单独确认。

### T0 — 工作区与证据基线（只读，最小任务）

**目标**：确认本机工作区与远端 HEAD 对齐。

**操作**：
- 记录 branch、HEAD SHA、`git status --short`、最近 5 个 commit。
- 检查本地 HANDOFF / ROADMAP / XNU_EARLY_TEST_PLAN 与远端基线是否一致。
- 只读确认本机是否有候选镜像、manifest、原始 pstore；只输出路径、大小、SHA-256，不上传设备唯一标识或备份内容。

**交付**：一份简短 baseline report。若 dirty tree / HEAD mismatch，停止并列出冲突。

**验收**：无文件改动、无设备命令、远端 HEAD 明确。

### T1 — 修复 pstore 采集器的可信度（P0，脚本单点修改）

目标文件：`scripts/capture_pstore_after_boot.sh`，必要时新增独立 mock 测试。

**必须修复**：
- Fastboot boot 非零退出立即失败；不能继续等待 ADB 或接受旧 pstore。
- 要求显式 device serial；或仅在枚举结果恰好一个设备时自动选择，否则 fail closed。
- 同一 serial 贯穿 fastboot / adb 全部调用。
- 记录测试 ID、时间、镜像 SHA-256、测试前后 slot；无法核实 slot 时标记 unknown 并失败，不得写成通过。
- 采集文件使用唯一 run ID；不覆盖旧 raw；失败时保留 boot log 和错误状态。
- ADB 未上线、pstore 只有空/65-byte 占位、slot 改变、设备身份不一致，均返回非零。
- 使用严格错误处理，但对预期的设备暂时离线轮询显式处理，不能让 `set -e` 误杀正常重试。

**测试**：mock fastboot success/failure、零/单/多设备、ADB 不上线、pstore 65 B / 有效日志、slot mismatch；运行 shell syntax check。不得连接真机做回归。

**验收**：每个失败场景均 fail closed；成功 mock 记录完整且无旧日志混入。

### T2 — mailbox 协议边界审查（P0，先审查后改代码）

审查范围：
- BootShim payload producer；
- `0006-unixnu-ramdisk-embedded-payload-mailbox.patch` consumer；
- `MemoryMapLib.c` / board memory-map verifier；
- payload packer 与 host-side payload checker。

**已发现需解释并统一的差异**：
- BootShim producer 的 payload window 上限为 64 MiB（`0x04000000`）。
- TB321FU MemoryMap 的 `Payload_Reserved` 也是 64 MiB，base `0xAC400000`。
- `0006` consumer 当前 mailbox length check 却允许到 256 MiB。不得仅为放宽限制而扩大窗口；先证明 ABL、MemoryMap、BootShim、DXE 四方的实际保留范围。

**必须审查**：
- mailbox magic / field layout / alignment / ownership / lifetime；
- payload pointer 与 end address 是否完整落在 reserved window；
- packed header、chunk count、table size、offset/length、整数溢出；
- chunk data 是否越界、重叠或指向 header/table；
- 每个 chunk 解压输出长度是否与预期一致；
- 分配失败、压缩数据截断、未知版本和坏 magic 的失败路径；
- mailbox 未命中时 FDT `/chosen` fallback 是否仍保持旧行为。

**交付**：协议表（producer / consumer / memory map 三方字段对照）、风险列表、host-side malformed-input 测试清单。未经审查结论确认，不直接扩大内存窗口或改板级地址。

**验收**：所有范围有源码依据；64 MiB / 256 MiB 差异有明确结论；负面测试可重复。

### T3 — 候选构建工具可复现性（P1，独立工具任务）

目标：`scripts/build_embed_probe_candidate.py`、`scripts/build_embed_hold_candidate.py`，以及共享构建逻辑（如适合）。

**必须做到**：
- 清除硬编码的 `/tmp/mtools-root/usr/bin`、`/tmp/edk2-basetools/.../TianoCompress` 假设。
- 支持 CLI 参数或环境变量指定工具路径；支持 PATH 探测；缺失时给出明确错误并停止。
- manifest 记录工具路径、版本/版本输出、可获得时的工具 SHA-256、输入 UEFI / payload / FAT / candidate 的大小与 SHA-256。
- 同一输入和工具版本重复构建，产物哈希应稳定；若不能稳定，记录非确定来源，不得宣称可复现。

**测试**：仅主机侧构建 probe / hold fixture；不连接设备、不触发下载大体积 userdata。

**验收**：无临时路径依赖；工具缺失时 fail closed；manifest 完整。

### T4 — DarwinBoot 执行链源码审计（P1，只读研究任务）

审查 pinned UniXNU 源码、patches `0002` / `0004`、UniXNU 启动配置和实际调用链。

必须用“函数 / 文件 / 调用者 / 输入 / 输出 / 失败状态”说明：
1. UniXNU 的 XNU entry 如何调用 DarwinBoot；
2. DarwinBoot 如何打开和解压 `kernel.macho`；
3. ADT / boot_args 从何处生成、校验和传递；
4. handoff 到 XNU 的准确函数与阶段；
5. 现有 `DARWINBOOT:` marker 是否确实位于可执行路径，是否能区分“DXE driver loaded”与“driver entry / kernel handoff”。

**交付**：一张源码调用链表、每阶段应出现的日志 marker、当前缺失的实现或测试。无源码依据时写“未确认”，不补造实现细节。

**验收**：源码路径与 pinned commit 可复核；主机测试结果与设备证据分栏；不修改启动参数、不运行设备。

### T5 — XNU 日志保全方案（P1，只读设计）

**目标**：为未来 `default="xnu"` 测试确定可复核日志通道。

- 核实 ramoops 区域的 owner、大小、读写时机和可能覆盖者。
- 评估现有 UEFI ramoops 快速 ADB 回收是否能捕获到 DarwinBoot / XNU 早期阶段。
- CDC 只作候选并行通道；必须先证明 TB321FU 实际枚举身份，不得把参考 VID/PID 写入验收条件。
- 若当前没有可靠通道，明确列出最小缺口和不执行下一步设备测试的原因。

**交付**：日志时序图、通道优先级、失败/重启场景覆盖表、是否具备测试条件的结论。

**验收**：不能仅凭“ADB 最终上线”推断日志完整；未证实项明确标注。

### T6 — 完整 XNU 候选主机侧构建（T1–T5 验收后）

- 使用最新 UEFI `8c2c283a…` 重建 `default="xnu"` 完整嵌入候选。
- 运行 payload FAT / manifest / image header / ABL buffer / kernel / ADT / data.dbr 哈希验证。
- 确认镜像大小不超过已证明的临时启动限制；任何超限先回到主机侧，不允许尝试刷写绕过。
- 产出 candidate、manifest、构建命令、输入输出哈希与完整 host test report。

**验收**：只得到 `host-verified`，不得报告 device-DarwinBoot-verified。

### T7 — 零写入设备测试（单独授权门槛）

仅当 T1–T6 验收通过、日志方案可用、设备 serial 与回退路径已核验，并且用户对该轮具体测试明确确认后，才可执行一次 `fastboot boot`。

- 测试前后确认 serial、slot、boot_completed；
- 仅 `fastboot boot`，禁止所有分区写入；
- 先捕获原始日志，再分析；原始文件只读保留，修复文本另存；
- 失败后停止，不自动重试不同镜像，不做恢复分区写入。

**验收等级**：按最后一个实际观察到的 marker 标记；没有 XNU 自身 marker 就不能升级到 XNU entry。

## 4. 任务依赖与并行规则

```text
T0
 ├─ T1 capture harness ─┐
 ├─ T2 mailbox audit ───┼─> T6 full candidate host verify -> T7 separately approved device test
 ├─ T3 builder reproducibility ─┤
 ├─ T4 DarwinBoot source audit ─┤
 └─ T5 log preservation plan ───┘
```

- T1 / T2 / T3 / T4 / T5 可由不同子任务并行做**只读分析或独立分支修改**；合并前必须对照同一 HEAD。
- T1 与 T2 不得合并成同一代码改动；每个任务单独 commit。
- T6 必须等待 T1–T5 的结论；T7 必须等待 T6 与用户单独授权。
- 不启动 GPU / DPU / Wi-Fi / BT / 音频 / 休眠 / 高刷等阶段 3/4 工作。

## 5. Agent 每次交付格式

每个任务包结束时只提交以下内容：

1. **结果**：PASS / FAIL / BLOCKED。
2. **基线**：起始 HEAD、结束 HEAD、工作树状态。
3. **改动**：文件列表与每文件目的；无改动则写明。
4. **验证**：实际执行命令、退出码、测试输出摘要；未运行的测试列出原因。
5. **证据**：日志路径、大小、SHA-256；不得只贴截断片段。
6. **风险与边界**：仍未证明的事项、是否触及设备、是否存在写入。
7. **下一步**：仅推荐一个最小任务，不自动跨入下一门槛。

## 6. 本轮明确不做

- 不刷写、不擦除、不切槽、不改 GPT、不触碰 recovery_b。
- 不下载 14.13 GB `userdata-root.img`。
- 不把 `default="xnu"` 候选直接上机。
- 不把 CDC 作为唯一日志通道或启动前置条件。
- 不启动 GPU / DPU / Wi-Fi / BT / 音频 / 高刷等外围移植。
- 不把 Preflight 成功当作 UEFI build 或 XNU 设备验证成功。
