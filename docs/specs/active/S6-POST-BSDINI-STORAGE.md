# S6 — XNU post-bsdini storage-stage diagnostic

状态：HOST PASS（S6 候选 51791116500；设备 NOT RUN / NOT PROVEN，等待当次现场授权）  
优先级：P0  
目标：在 S5 已证实 TB321FU 真机执行到 `bsdini(06)` 的基础上，定位 `bsd_init()` 之后的最小下一个可观测阶段，并通过独立、显式 opt-in 的捕获候选在真机取证。

## 1. 依据与范围

- S5 capture 设备证据（run `20261225T105029Z`）证明 XNU 在 TB321FU 上执行 `postvm(03)` → `kprint(04)` → `armini(05)` → `bsdini(06)`；`bsdini` 之后无任何实机证据。
- 源码分析（`docs/research/reports/MACOS_BOOT_CHAIN_RESEARCH.md` §3.4–3.5、`port/tb321fu/patches/xnu/core/0006-*`）：`bsd_init()` 在 `vfsinit()` 后立即调用 `native_source_storage_start()`（defconfig 含 `-DXNU_TB710FU_SOURCE_STORAGE=1`，boot args 含 `native-source-storage=1`）。当前 ADT 无 `/chosen/memory-map/RootPolicies`，`SourceRootPolicies.cpp::native_source_root_policies_load()` 预计返回 false 并触发 panic（INFERRED，未上机）。这是 `bsdini(06)` 之后首个确定性阻塞点。
- 本 Spec 只覆盖 S6 主机侧实现、候选构建与独立主机校验；真机启动属于独立的后续任务，须取得针对新镜像 SHA 的当次现场授权，且永久分区写入始终 NONE。

## 2. 需求

- 新增 XNU patch `0034-tb321fu-xnu-s6-storage-stage.patch`，末置 `core/series`（`0033` 之后）：
  - `bsd/kern/bsd_init.c`：在 `vfsinit()` 之后、`native_source_storage_start()` 之前写入 `Y7XNULG1 vfsini(07)` 无损帧；在 `native_source_storage_start()` 返回之后写入 `srcsto(08)` 无损帧，并通过 `tb321fu_early_capture_reset(8)` 触发受 boot arg 门控的 PSCI `SYSTEM_RESET`。
  - `osfmk/arm/arm_init.c`：把 `tb321fu_early_log_lossless()` 的 sequence 上限从 6 提高到 8，帧格式/编码原语不变。
- 主机解码器 `port/tb321fu/scripts/xnu_lossless_log.py` 的 `STAGE_ORDER` 扩展为 8 阶段，保持 `01..06` 规范帧 SHA-256 不变。
- `scripts/build_boot_payload_candidate.py` 新增独立 `--stage s6-capture`：manifest stage `s6-post-bsdini-capture-candidate`、purpose `s6-post-bsdini-storage-diagnostic`、boot arg 仅一次 `tb321fu-early-reset=8`、`early_reset_checkpoint.stage=after-srcsto-lossless-frame`。S5 final（无 reset）与 S5 capture（`=6`）语义完全不变。
- `scripts/verify_s5_candidate.py` 新增 `--mode s6-capture`，校验 0034 补丁栈、S6 四阶段证据声明、kernel 中 `vfsini`/`srcsto` 标记、镜像 SHA/大小、commit 绑定与 prelink 报告；fail closed。
- `.github/workflows/b3-final-candidate.yml` 增加 `candidate_stage=s6-capture` 选项，仅该模式追加 `tb321fu-early-reset=8`，产物命名 `tb321fu-b3-s6-capture-<run_id>`。
- 测试覆盖 8 阶段 C/Python 编码一致性、语义错配 fail-closed、多帧序列恢复、0034 hooks 与 pinned patch-stack apply、builder/verifier 的 S6 正反路径。

## 3. 设计与失败行为

- 三阶段严格互斥：`final` 拒绝任何 `tb321fu-early-reset=*`；`capture` 仅允许 `=6`；`s6-capture` 仅允许 `=8`。重复或错误的 reset token 一律 fail closed。
- 真机判据基于未修改原始 `console-ramoops-0` 的 CRC32/RS/Golay/SHA-256 规范帧：
  - `vfsini(07)` 存在而 `srcsto(08)` 缺失 → 阻塞定位在 `native_source_storage_start()` 内部，S6 NOT PROVEN；
  - `vfsini(07)` 与 `srcsto(08)` 同时存在 → 证实通过 SourceStorage 钩子，温重启保留 ramoops，进入后续 vfs_mountroot/launchd 分析。
- 若候选在 `vfsini` 前挂起，PSCI reset 不触发，现场由真人手动恢复，不得自动重试；结果如实记为 NOT PROVEN。

## 4. 实施任务

- [x] T1 分析 `bsdini` 后代码路径，确定最小可观测阶段与 0034 补丁；在完整 pinned 树验证 0027–0034 clean apply。
- [x] T2 扩展解码器、builder、verifier、CI 与单元测试，主机测试与 harness 检查通过。
- [x] T3 在 commit `8425d12` 上重建 prelink `51790124176`、component cache `51791033942` 与 s6-capture `51791116500`，独立校验 53/53 PASS（`docs/validation/s6-capture-host-candidate-51791116500.md`）。
- [x] T4 记录验证报告、更新 HANDOFF 与本 Spec；设备验证等待新的现场授权。

## 5. 验收标准

- [x] 0034 在 pinned 全量补丁栈上 clean apply；8 阶段编解码与 S6 门禁测试通过并进入 Preflight `51789971453`。
- [x] s6-capture prelink run/artifact、kernel SHA 与候选镜像 SHA/大小完整绑定（40,951,808 B / `54cb759e7da5fe4466b503e3109e9899300e9fd279b9470dadd1ad7c27521285`）；`verify_s5_candidate.py --mode s6-capture` 53/53 PASS；S5 final/capture 语义未被污染。
- [ ] 真机原始 pstore 可复核 `vfsini(07)` 与 `srcsto(08)` 规范帧（待独立现场授权，当前 NOT PROVEN）。

## 6. 停止条件

- 需要改变设备状态而未取得针对该候选镜像 SHA 的新授权或现场真人不在设备旁。
- 任何来源、commit、补丁顺序、manifest 或哈希不一致。
- 任何分区写入、擦除、切槽、GPT 修改或持久化恢复均不属于本 Spec。
