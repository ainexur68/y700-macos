# S5 — XNU early-init progression candidate

状态：HOST PASS；S5 设备 early-init 已由独立 capture 阶段取证 PASS（见 `S5-CAPTURE-RESET.md`，run `20261225T105029Z`）；本文件所述无自动 reset 的 progression 候选自身设备等级仍 NOT PROVEN  
优先级：P0  
目标：在当前仓库 HEAD 上生成并验收一个可用于现场监督验证的 S5 progression 候选。此 Spec 的主机侧完成不代表 S5 设备验证通过。

## 1. 目标与范围

构建包含最新 TB321FU XNU early-init lossless stage patch 的 prelinked kernel，并生成与当前源码 commit 严格绑定的 S5 候选。候选必须移除旧 S4 自动 early-reset 语义，明确不预期进入 macOS 用户空间。

本 Spec 包含源码、构建、打包、manifest、主机验证和候选审计。不包含本轮真机启动、分区写入或任何持久化设备变更。

## 2. 需求

- XNU patch stack 必须按仓库定义的顺序应用，包含 0032-tb321fu-xnu-lossless-s5-stages.patch。
- prelinked kernel 的 source commit 必须等于生成候选时的仓库 HEAD；不得复用旧 S4 prelink。
- 最终候选必须使用 s5-early-init-progression-candidate 语义，不包含任何 tb321fu-early-reset=*。
- manifest 必须明确 macos_userspace_boot_expected=false、supervised_manual_recovery_required=true，并记录预期 progression marker：banner Y7XNULG1、armini 05、bsdini 06。
- manifest 必须明确 candidate_purpose=s5-early-init-progression、device_boot_allowed=false、device_operations=false、flash_performed=false、hardware_boot_verified=false。
- 所有输入、工具版本、来源 commit、产物大小和 SHA-256 可追溯。

## 3. 当前依据

- 当前交接状态：S4 已有可复核设备证据；S5 尚无设备 marker。
- HANDOFF.md 记录 XNU patch 0032、S5 manifest 约束、旧 S4 候选语义及下一步构建链。
- docs/VALIDATION_MATRIX.md 定义 S4/S5 设备证据门槛。
- 相关实现入口：port/tb321fu/patches/xnu/core/series、XNU early-minimal profile、prelink workflow、B3 candidate builder 与 candidate gate tests。

以上是待在执行时重新核验的基线，不替代当前 HEAD、workflow 和产物的实际检查。

## 4. 设计与失败行为

1. 从最新 main 核对工作树、patch series、builder gate、workflow 输入及缓存来源。
2. 检查当前 HEAD 对应 prelink 缓存；缓存必须能证明输入 commit 完全匹配。
3. 缓存缺失或过期时，使用公开合法来源和可用 CI 构建当前 HEAD 所需输入；校验来源、版本和哈希。不得因资产体积本身停止。
4. 构建 prelinked kernel，确认 patch stack 完整应用，并记录构建 run、source commit、工具链和产物哈希。
5. 生成 S5 候选，运行所有相关 candidate gates、manifest verifier、patch-apply 与回归测试。
6. 任一来源、commit、patch、marker、manifest 或哈希不一致时 fail closed；保留日志并修复根因，不得降级门禁。

## 5. 实施任务

- [x] T1 核对最新 HEAD、工作树、patch series、workflow 和现有缓存。
- [x] T2 确保当前 HEAD 的 prelink kernel 构建成功，且 source commit 精确匹配。
- [x] T3 生成 S5 progression candidate，核对 manifest 和组件哈希。
- [x] T4 运行相关全量主机验收与 CI，保存 run、日志和 artifact 证据。
- [x] T5 审查候选及验收结果，更新 HANDOFF，并准备独立的现场监督验证步骤。

## 6. 验收标准

- [x] XNU patch stack 在精确 pinned source 上完整 apply。
- [x] prelink 构建成功，kernel source commit 等于候选仓库 HEAD。
- [x] candidate builder 输出 S5 progression 语义，且不存在 tb321fu-early-reset=*。
- [x] manifest 的 marker、监督要求、userspace 预期和设备操作字段全部符合需求。
- [x] 所有相关测试/CI 实际通过；测试清单、退出码、workflow run 和产物 SHA-256 已记录。
- [x] 不存在旧 S4 artifact/prelink 被误用的路径。

主机验收记录：候选源码 commit `bf834c9a59ef7a8348df4fb170c694db90d5b0c6`；prelink run `51642802418`；component-cache run `51645979944`；B3 final run `51646065620`；镜像 40,976,384 B / SHA-256 `272003013e7e9980af3929a4bfccbc9da5011d25bb93cac8fa7cd961186cb562`；详见 [`docs/validation/s5-host-candidate-51646065620.md`](../../validation/s5-host-candidate-51646065620.md)。设备尝试 run `20261225T004417Z` 执行一次受监督零写入 `fastboot boot`（rc=0），但现场以“电源+音量减→充电页面→开机”冷启动恢复后 `console-ramoops-0` 仅呈 Android/Linux 启动日志形态、无有效 `Y7XNULG1`/`armini`/`bsdini` 帧（`progression-verdict.json=FAIL`）；详见 [`docs/validation/s5-device-attempt-20261225T004417Z.md`](../../validation/s5-device-attempt-20261225T004417Z.md)。设备等级未升级，需先实现保留 ramoops 的温重启捕获路径并另行取得现场授权。后续已实现独立 capture 阶段（commit `e0f2934…`、候选 `51770441087`、镜像 `75bb61de…`）并在 run `20261225T105029Z` 取得 `armini(05)`/`bsdini(06)` 规范帧；详见 [`docs/validation/s5-capture-device-attempt-20261225T105029Z.md`](../../validation/s5-capture-device-attempt-20261225T105029Z.md)。

## 7. 停止条件

- 上游来源、许可证、工具版本或产物哈希无法确认。
- 当前 HEAD 的 prelink source binding 不匹配。
- 候选意外包含 early-reset 参数，或 manifest 语义不符。
- 需要现场设备状态改变时，停止该设备步骤；先完成全部主机侧准备。真机验证须现场真人监督并满足当次操作授权。
- 任何分区写入、擦除、切槽、GPT 修改或持久化恢复均不属于本 Spec。
