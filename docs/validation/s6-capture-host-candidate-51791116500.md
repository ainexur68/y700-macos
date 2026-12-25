# TB321FU S6 post-bsdini capture 主机验收（候选 51791116500）

- **结论：HOST PASS**。S6 候选的镜像、manifest、组件绑定、prelink 补丁栈与独立校验全部通过（53/53 checks，`failed_checks=[]`）。**设备 NOT RUN / NOT PROVEN**，永久分区写入 NONE。
- 日期：2026-12-25（UTC）
- 候选绑定：仓库 commit `8425d12a78a0655a4585e80a429731fe7ded4ed9`（S6 实现提交 `de8650b` + Preflight 断言修复 `8425d12`）；源码补丁栈 `0034-tb321fu-xnu-s6-storage-stage.patch` 末置 `core/series`（`0033` 之后）。

## 1. CI 与产物绑定

| 阶段 | run | artifact ID | 大小 / SHA-256 |
| --- | ---: | ---: | --- |
| Preflight | `51789971453` | — | success（含 8 阶段 C/Python 编解码一致性、pinned apply、B3/S6 门禁测试） |
| Prelink | `51790124176` | `17851095438` | ZIP 39,103,967 B / `cca5ab0a81639ccd8541d6001c0b27a95defd2e012cb2ffe56e6a804eb621e54` |
| Component cache | `51791033942` | `17851105316` | 51,570,308 B |
| B3 s6-capture | `51791116500` | `17851350815` | ZIP 114,526,518 B / `0f2f1955dc46f12abe2653b822c23cd9fbd4ded3b3f1e4b0c317585233545d4c` |

- prelinked kernel：143,294,464 B，SHA-256 `b3c07aa76d383eb8a65cf968cb314376aa4c22a81bf44b3d78333ebb88b254f0`；`xnu-patches.list` 167 项，`0034` 紧随 `0033`（index 159），kernel 含 `Y7XNULG1`、`vfsini`、`srcsto` 常量。
- 候选镜像：**40,951,808 B**，SHA-256 **`54cb759e7da5fe4466b503e3109e9899300e9fd279b9470dadd1ad7c27521285`**。
- manifest：`stage=s6-post-bsdini-capture-candidate`、`candidate_purpose=s6-post-bsdini-storage-diagnostic`、`early_reset_checkpoint={boot_arg: tb321fu-early-reset=8, stage: after-srcsto-lossless-frame, action: PSCI_SYSTEM_RESET, automatic_early_reset: true, requires_supervised_manual_recovery: true, macos_userspace_boot_expected: false}`、`progression_evidence_expected.stages=[armini:05, bsdini:06, vfsini:07, srcsto:08]`、`device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false`。
- boot args 1001 B，仅含一次 `tb321fu-early-reset=8`；kernel source binding 为 `8425d12…`（等于当前 commit）。

## 2. 独立主机校验与无回归

- `scripts/verify_s5_candidate.py --mode s6-capture`：53/53 PASS，报告 `artifacts/tb321fu-s6/image-verification.json`（由 `artifacts/tb321fu-s6/verify_s6.py` 固定 commit/SHA/字节数生成）。
- 无回归复核：`--mode capture` 对 S5 capture 候选 `75bb61de…`（commit `e0f2934…`）53/53 PASS；`--mode progression` 对 S5 final 候选 `27200301…`（commit `bf834c9…`）53/53 PASS；同 commit 的自动 final run `51791084681` 构建成功，确认 S5 无自动 reset 语义未被污染。
- 主机测试结果：`test_xnu_lossless_log.py` 45 checks、`test_xnu_early_log_marker.py` 106 checks、`test_b3_candidate_gates.py` 10 tests、`test_s5_candidate_verifier.py` 12 tests、`test_s5_supervised_launcher.py` 10 tests、`scripts/check_harness.py` PASS。
- 0034 补丁在完整 pinned XNU 树（0006 + 0027–0033）上 `patch --batch --forward -p1` clean apply；CI prelink 全栈应用 167 项确认编译/链接无回归。

## 3. 现场监督准备与边界

- `artifacts/tb321fu-s6/`：`derive_s6_scripts.py`（从已验证的 S5 capture 脚本严格断言派生，绑定本候选 commit/SHA/字节数与 `=8` checkpoint）、`s6_preflight.sh`、`s6_boot.sh`、`verify_s6.py`、`monitor_cdc.ps1`、`fetch_s6_artifacts.py`。`bash -n` 与 `py_compile` 通过；派生脚本的解码判据要求 `armini(05)`/`bsdini(06)`/`vfsini(07)`/`srcsto(08)` 四个规范帧同时通过。
- 关键判据：仅出现 `vfsini(07)` 无 `srcsto(08)` → 定位 `native_source_storage_start()` 内阻塞；两帧齐备 → 通过 S6 存储钩子并温重启保留 ramoops。
- 未验证：真机执行、SourceStorage 运行时行为、vfs_mountroot、launchd、用户空间与图形/输入等功能；prelink 仍为 `runtime_qualified=false`、`loadable=false`。任何真机启动均须针对镜像 SHA `54cb759e…` 的当次明确现场授权与真人监督。
