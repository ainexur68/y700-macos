# S5-CAPTURE — 保留 ramoops 的 S5 early-init 捕获诊断

状态：COMPLETE（S5 early-init 设备证据 PASS；macOS 用户空间仍未验证）  
优先级：P0  
目标：在已完成的 S5 progression 主机候选之外，生成一个独立、显式、受监督的捕获诊断候选，在写入 `armini(05)`/`bsdini(06)` 无损帧后以 PSCI `SYSTEM_RESET` 温重启保留 `0xA2000000` ramoops，从真机原始 `console-ramoops-0` 复核 S5 early-init marker。

## 1. 背景与问题

- S5 progression 候选（run `51646065620`，commit `bf834c9a`，无 `tb321fu-early-reset=*`）已 HOST PASS，但 2026-12-25 的受监督启动（run `20261225T004417Z`）后现场采用“电源+音量减→充电页面→开机”冷启动恢复；`console-ramoops-0` 只含 Android/Linux 启动日志形态，无有效 `Y7XNULG1`/明文 marker，S5 设备等级 NOT PROVEN（见 `docs/validation/s5-device-attempt-20261225T004417Z.md`）。
- 已证实的 S4 温重启（PSCI `SYSTEM_RESET`）路径能保留 ramoops；冷启动恢复路径不能作为 S5 取证路径。
- 本 Spec 不改动无自动 reset 的 S5 final 候选语义与门禁；新增完全独立、显式 opt-in 的捕获诊断 stage。

## 2. 需求

- 新增 XNU patch `0033-tb321fu-xnu-s5-capture-reset.patch`（`0027`–`0032` 之后，末置 `core/series`）：`armini` 无损帧后 `tb321fu_early_maybe_reset(5)`；`bsdini` 无损帧后经全局 wrapper `tb321fu_early_capture_reset(6)` 调用同一 helper；仅当显式 boot arg `tb321fu-early-reset=<threshold>` 等于阈值时执行 PSCI `SYSTEM_RESET`，无参数时行为不变。
- `build_boot_payload_candidate.py` 新增独立 `--stage capture`：manifest stage 为 `s5-early-init-capture-candidate`、purpose 为 `s5-early-init-capture-diagnostic`，声明 `early_reset_checkpoint.boot_arg=tb321fu-early-reset=6`、`stage=after-bsdini-lossless-frame`、自动 PSCI reset、仍需真人现场监督与失败手动恢复、不预期进入 macOS 用户空间；boot args 必须恰好出现一次该参数。
- S5 final stage 继续拒绝任何 `tb321fu-early-reset=*`；`verify_s5_candidate.py --mode capture` 必须校验 capture manifest 与 prelink patch list 中 `0033`，而默认 `progression` 模式仍按无 reset 校验（旧 S5 主机证据保持可复核）。
- `b3-final-candidate.yml` 增加 `workflow_dispatch` 输入 `candidate_stage=final|capture`；仅 capture 模式追加 `tb321fu-early-reset=6`，产物命名为 `tb321fu-b3-s5-capture-<run_id>`；默认 workflow_run 仍为 final/no-reset。
- 设备步骤仅在主机验证与用户当次现场授权后执行一次零写入 `fastboot boot`；预期候选在到达 bsdini 后自动 PSCI 温重启回 Android，由采集脚本读取 `console-ramoops-0` 并解码全部 `Y7XNULG1` 帧（至少 armini 05、bsdini 06），永久分区写入保持 NONE。

## 3. 设计与失败行为

- 0033 的任何缺失/顺序错误/重复 token/错误、或 S5 final 携带 reset token，均在 builder/verifier 处 fail closed。
- 若 capture 候选在 bsdini 前挂起，PSCI reset 不触发，设备会静默挂起；现场必须由真人手动恢复，且不得自动重试；该结果记录为未到达 bsdini（设备证据不足）。
- 捕获成功的判据仍是原始 pstore 字节上的 CRC32/RS/Golay/SHA-256 规范帧校验；普通明文/log 文件存在不能替代。

## 4. 实施任务

- [x] T1 设计并加入 0033 patch、series 注册与 pinned patch-stack apply 测试。
- [x] T2 在最新 HEAD 重建含 0033 的 prelink kernel，并生成 capture 候选、校验 manifest/组件/哈希（prelink `51704732522`；capture `51770441087`；53/53 checks PASS；详见 `docs/validation/s5-capture-host-candidate-51770441087.md`）。
- [x] T3 在用户新的现场授权下执行单次受监督零写入 `fastboot boot`（run `20261225T105029Z`），回收 pstore 并复核 `armini(05)`/`bsdini(06)`：4 个规范帧全部通过，含 `postvm(03)`、`kprint(04)`、`armini(05)`、`bsdini(06)`。
- [x] T4 更新验证报告 `docs/validation/s5-capture-device-attempt-20261225T105029Z.md`、HANDOFF 与 S5 spec 状态；修复监督脚本解码器路径解析以免 staging 误判。

## 5. 验收标准

- [x] 0033 存在且在 pinned XNU 全量已应用 patch stack 上 clean apply；builder/verifier capture 与 final 门禁测试通过并进入 Preflight。
- [x] capture prelink run/artifact 与 kernel hash 记录完整；capture 候选 manifest 要求字段齐全，镜像 SHA/大小固定（`75bb61de210e58997bc9c48f535451e83d2a600343448f2537df9d1efae11770`，40,964,096 B）。
- [x] 设备原始 `console-ramoops-0`（67,728 B，SHA-256 `8e2e3c36dab1c7b432a3fee0c4f23b28bfdfdcb0f5d94bbd300e7ad896bff04c`）可复核 `Y7XNULG1 armini seq=05` 且 `bsdini seq=06` 规范帧，绑定本候选镜像 SHA、commit `e0f2934…` 与原始日志；永久写入 NONE。
- [x] 任何一个标记/哈希/来源缺失时判定 NOT PROVEN，不升级设备等级（本轮证据齐全，S5 early-init 设备等级升级；完整 macOS 用户空间仍 NOT PROVEN）。

## 6. 停止条件

- 需要改变设备状态而未取得针对该候选镜像 SHA 的新授权或现场真人不在设备旁。
- capture 候选在 bsdini 前挂起且现场恢复后仍无任何有效帧时，停止自动设备重试，转回主机侧诊断。
- 任何分区写入、擦除、切槽、GPT 修改或持久化恢复均不属于本 Spec。
