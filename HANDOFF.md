# HANDOFF — TB321FU macOS bring-up（2026-12-25，S4 PASS；S5 early-init 设备证据 PASS；S6 HOST PASS，待现场授权；macOS 用户空间未验证）

> 唯一目标：让 Lenovo Legion Y700 Gen 3（TB321FU / SM8650-AB）最终运行 macOS。助手应主动完成所有不需要真机的工作；设备状态改变必须由现场真人监督并取得当次明确授权。当前活跃执行契约见 [docs/specs/active/S6-POST-BSDINI-STORAGE.md](docs/specs/active/S6-POST-BSDINI-STORAGE.md)。

## 当前状态

- 完成并集成到 `main` 的 S5 主机侧交付：
  - `8217abb` **Y7-XNU-03**：`0032-tb321fu-xnu-lossless-s5-stages.patch`（`0031` 之后，末置 `core/series`），在 `armini`(seq05)/`bsdini`(seq06) 明文 marker 后追加 `Y7XNULG1` 无损帧。
  - `35408d0` + `c09b1b1` **Y7-BOOT-02**：final gate 拒绝任何 `tb321fu-early-reset=*`；manifest 改为 `s5-early-init-progression-candidate`，要求 kernel `source_commit == 当前仓库 commit`。
  - `e54a241` + `bf834c9`：新增独立 S5 校验器 `scripts/verify_s5_candidate.py` 与 `tests/test_s5_candidate_verifier.py`；`xnu_lossless_log.recover_frames()` 支持从同一 console 流恢复多阶段规范帧；`scripts/verify_s5_candidate.py` 校验 prelink kernel 常量与 patch stack。
  - `b538c8a`：修复 Intel macOS runner 的 Homebrew `lld@20` 安装（`--ignore-dependencies`，跳过无瓶 `cmake` 源码 bootstrap）；同步修复 `xnu-early-minimal.yml`。
- **S5 = HOST PASS（2026-12-24 UTC / 2026-12-25 CST）**，候选源码 commit 为 `bf834c9a59ef7a8348df4fb170c694db90d5b0c6`；详见 [`docs/validation/s5-host-candidate-51646065620.md`](docs/validation/s5-host-candidate-51646065620.md)。**设备验证 NOT RUN / NOT PROVEN**：尚无 `armini`/`bsdini` 原始设备帧，未执行任何真机启动或写入。
  - prelink：run `51642802418`，artifact `tb321fu-prelink-51642802418`（ID `17791877769`，ZIP 39,132,064 B，SHA-256 `091bb2d92f87d80cbac9051ccbb46c2defe46a1473cb8a562f771a268043eb11`）；kernel `143,294,464 B`，SHA-256 `0080884b98b64262348170b11ef6656038c080d44cc9be815318d723fa400db2`；`xnu-patches.list` 165 项包含 `0027`–`0032`，`0032` 紧随 `0031`。
  - UEFI：run `51642520334`（commit `bf834c9`），3,153,920 B，SHA-256 `ebd20ad1646f43ecf80bb3fecaeebfc6e920c1ac2ef652636269e2bb63a1a52a`；component cache run `51645979944` SUCCESS；Data seed run `50807925456`。
  - B3 final：run `51646065620`，artifact `tb321fu-b3-final-51646065620`（ID `17792068454`，ZIP 114,596,468 B，SHA-256 `b335ff450c04d920935737310c115e762405b5232f205a3bd40c225362f967d9`）；镜像 **40,976,384 B**，SHA-256 **`272003013e7e9980af3929a4bfccbc9da5011d25bb93cac8fa7cd961186cb562`**。
  - manifest：`stage=s5-early-init-progression-candidate`、`candidate_purpose=s5-early-init-progression`、`macos_userspace_boot_expected=false`、`supervised_manual_recovery_required=true`、`early_reset_checkpoint.boot_arg=null`、`progress_lossless_stages=[armini:05, bsdini:06]`、设备操作/flash/硬件启动字段均为 false；boot args 979 B，**无任何 `tb321fu-early-reset*`**。
  - 独立校验 `artifacts/tb321fu-s5-supervised/image-verification.json`：`all_pass=true`，53/53 checks PASS（`scripts/verify_s5_candidate.py`，repo commit `bf834c9…`，expected SHA/bytes 一致）。
  - prelink report：`runtime_qualified=false`、`loadable=false`、`missing_address_space=output collection`；主机 PASS 不代表设备可加载。
- **S4 = PASS（历史，未改变）**：run `20261224T150726Z`；`Y7XNULG1 stage=kprint seq=04` 规范帧；旧候选 run `51604243367`（40,960,000 B，SHA-256 `f72bb52c…`）保留作历史，不用于 S5。
- **S5 设备尝试 1 = FAIL / NOT PROVEN（2026-12-25，run `20261225T004417Z`）**：在用户现场"已就位"授权下执行一次受监督零写入 `fastboot boot`（rc=0，设备离线约 4 分钟），随后现场操作者以**电源+音量减到充电页面、再按电源**的冷启动路径恢复 Android（`boot_completed=1`，slot `_a`）。启动后 `console-ramoops-0` 为 54,292 B Android/Linux 启动日志形态（SHA-256 `74d9122a…`），`progression-verdict.json` 为 **FAIL**（`frame_count=0`、`armini_seq5=false`、`bsdini_seq6=false`）；无 `Y7XNULG1`/明文 marker，无法判断是冷启动丢失 `0xA2000000` ramoops 还是候选未写入。永久写入 NONE；CDC/PnP monitor PASS（426.37 s）。详见 [`docs/validation/s5-device-attempt-20261225T004417Z.md`](docs/validation/s5-device-attempt-20261225T004417Z.md)。**S5 设备等级未升级。**
- 设备只读状态（本轮结束时）：Android ADB 在线；`console-ramoops-0` 54,292 B；未做任何新设备操作。
- **S5 capture 诊断候选 = HOST PASS + 设备早期阶段 PASS（2026-12-25，commit `e0f2934bb02216c0bb913f0f9fd2e32a9ccacf16`）**：在 `0033` 补丁后重建并完成独立 capture 模式校验 53/53 PASS。prelink run `51704732522`（artifact `17817693195`，ZIP 39,132,508 B，SHA-256 `293213a2…`；kernel 143,294,464 B，SHA-256 `c0274a470b21b4a46ea00fc410a4a128e0430c92a9d9db78507f95374bcc3f58`；`xnu-patches.list` 166 项含 `0033` 紧随 `0032`）；component cache `51707640498`；B3 capture run `51770441087`（artifact `17843155531`，ZIP 114,566,302 B，SHA-256 `cd8494d9…`）；镜像 **40,964,096 B**，SHA-256 **`75bb61de210e58997bc9c48f535451e83d2a600343448f2537df9d1efae11770`**；boot args 1001 B，仅含一次 `tb321fu-early-reset=6`，`early_reset_checkpoint=after-bsdini-lossless-frame/PSCI_SYSTEM_RESET`。详见 [`docs/validation/s5-capture-host-candidate-51770441087.md`](docs/validation/s5-capture-host-candidate-51770441087.md) 与 [`docs/specs/active/S5-CAPTURE-RESET.md`](docs/specs/active/S5-CAPTURE-RESET.md)。
- **S5 capture 设备验证 = PASS（早期启动阶段，2026-12-25，run `20261225T105029Z`）**：用户针对镜像 `75bb61de…` 授权一次受监督零写入 `fastboot boot`（`fastboot_rc=0`），候选约 39 s 后温重启回 Android；原始 `/sys/fs/pstore/console-ramoops-0`（67,728 B，SHA-256 `8e2e3c36dab1c7b432a3fee0c4f23b28bfdfdcb0f5d94bbd300e7ad896bff04c`）经仓库 `xnu_lossless_log.recover_frames()` 解码出 4 个规范 `Y7XNULG1` 帧：`postvm(03)`、`kprint(04)`、**`armini(05)`、`bsdini(06)`**（均 `marker_valid` + `canonical_payload=true`）。证明 XNU 在 TB321FU 实机执行到 `bsdini`。永久写入 NONE；CDC/PnP monitor PASS（602.99 s）。注意 staging 运行副本的解码器路径失效导致脚本内 `stage5-summary.txt` 误写 `FAIL`；原始 pstore 未修改，规范判定见 `s5-capture-verdict.json`，并已在仓库监督脚本加入 `XNU_LOSSLESS_SCRIPTS_DIR` 与 fail-closed 检查。详见 [`docs/validation/s5-capture-device-attempt-20261225T105029Z.md`](docs/validation/s5-capture-device-attempt-20261225T105029Z.md)。**macOS 用户空间/完整启动仍未验证。**

## 现场监督准备（S5）

目录 [`artifacts/tb321fu-s5-supervised/`](artifacts/tb321fu-s5-supervised/)：

- `fetch_artifacts.py`：固定 prelink 与 B3 artifact ID/大小/SHA-256 下载并校验、解压到 `prelink-extract/` 与 `artifact-extract/`。
- `verify_candidate.py`：调用独立校验器并写出 `image-verification.json`（已固定候选 commit/镜像 SHA/尺寸）。
- `s5_preflight.sh`：现场操作者输入 `YES` 后才做只读 ADB/Fastboot 探测与 `adb reboot bootloader`；采集 pstore 基线，生成绑定镜像 SHA 的 `pre-boot-audit.txt`。
- `s5_boot.sh`：仅一次零写入 `fastboot boot`；再次要求现场 `YES`；无 flash/erase/set_active/partition 写入；无自动复位/自动重启。无自动 early reset，观察期内由现场操作者决定是否手动重启；60 s 后提示手动恢复窗口。解码所有 pstore raw 中的规范 `Y7XNULG1` 帧，只有 `armini(05)` + `bsdini(06)` 同时验证通过才 `s5_progression_pass=true`。
- `s5_boot.sh` / `s5_preflight.sh` 已适配 Git Bash 与 WSL（`/g` 或 `/mnt/g` 的 platform-tools、`cygpath`/`wslpath`）。
- 本轮实际执行记录（staging 副本，未改仓库跟踪脚本）：`s5_preflight.operator_authorized.sh` 以 `S5_OPERATOR_CONFIRM=YES` 通过预检门后执行 `adb reboot bootloader` 并写 `runs/20261225T004417Z/pre-boot-audit.txt`；`s5_boot.operator_authorized.sh` 以预启动 PowerShell USB monitor（`S5_MONITOR_PRESTARTED=1`）执行唯一一次 `fastboot boot`，观察窗口 300 s / monitor 420 s，在 00:49:31Z 捕获 Android 恢复后的 pstore 并判定 `s5_progression_verdict=FAIL`。执行副本与完整原始证据保存在 `artifacts/tb321fu-s5-supervised/runs/20261225T004417Z/`（untracked，含未脱敏标识，勿提交）；副本 SHA-256 见验证报告。

## 现场监督准备（S5 capture 诊断）

目录 `artifacts/tb321fu-s5-capture/`（untracked，主机侧已就绪，未执行任何设备命令）：

- `fetch_capture_artifacts.py`：按 artifact ID/名称/run ID/API SHA-256 下载并校验 prelink 与 capture 产物；`verify_capture.py`：固定 commit `e0f2934…`、镜像 SHA `75bb61de…`、字节数 40,964,096 与 `--mode capture`，输出 `image-verification.json`（53/53 PASS）。
- `capture_preflight.sh` / `capture_boot.sh` / `monitor_cdc.ps1`：由 S5 progression 脚本派生并绑定 capture SHA/语义；保留双次操作者确认、pre-boot audit、单设备/身份校验、单次零写入 `fastboot boot`、CDC/PnP 覆盖门与规范 `Y7XNULG1` 帧解码。audit 显式声明 `automatic_early_reset=true`、`capture_reset_boot_arg=tb321fu-early-reset=6`；脚本本身从不复位/重启设备，仅候选在 `bsdini(06)` 后触发 PSCI 温重启。两者均通过 `bash -n`。
- 实际执行记录（staging 副本，未改仓库跟踪脚本）：`artifacts/tb321fu-s5-capture/runs/20261225T105029Z/`，全部原始日志与 pstore 只读归档（untracked，含未脱敏标识，勿提交）；执行副本 SHA-256 见 `docs/validation/s5-capture-device-attempt-20261225T105029Z.md`。

## 真机历史与安全边界

- 仅 S4 有一次可复核的零写入 `fastboot boot` PASS（2026-12-24 run `20261224T150726Z`）；详情见 `docs/validation/`。
- 禁止：`fastboot flash`、`erase`、`set_active`/切槽、GPT/分区表修改、任何持久化写入、自动重试/自动复位/自动切换镜像；真机启动必须有现场真人监督，且对本镜像 SHA 的当次操作授权。
- 设备失联/静默挂起立即停止自动命令与重试，由现场人员手动恢复；不引入独立恢复硬件。
- 不提交专有固件、IPSW、密钥、序列号、设备备份或大体积生成物。

## 已知阻断 / 注意

1. **S5 early-init 授权/取证阻塞已解除**；当前主要限制是**后续启动阶段未取证**：`bsdini(06)` 之后候选立即 PSCI 温重启，无法从本轮 pstore 判断后续内核/用户空间行为。任何新的设备启动都仍需针对新镜像 SHA 的当次明确现场授权与真人监督。
2. 运行脚本时注意 Git Bash 无法对 `//wsl.localhost/...` 绝对路径 `mkdir`/重定向：可在 WSL 中运行，或将最小目录镜像到可写 Windows 路径（保持 `artifacts/`、`port/`、`scripts/` 相对层级）后运行。
3. 预链接器仍报告 `runtime_qualified=false`、`loadable=false`；S5 主机校验通过不等于 XNU 在设备上可运行。
4. 生成候选后的新提交（S5 脚本/测试/文档）不应改变候选绑定：候选镜像 manifest 的 `kernel_source_binding` 固定指向 `bf834c9a59ef7a8348df4fb170c694db90d5b0c6`；后续提交只增加主机脚本/证据。

## S6 post-bsdini 主机侧实现（2026-12-25，待 CI 候选）

- 新增 `port/tb321fu/patches/xnu/core/0034-tb321fu-xnu-s6-storage-stage.patch` 并追加到 `core/series`：`vfsinit()` 后 `vfsini(07)`、`native_source_storage_start()` 后 `srcsto(08)` 无损帧，`tb321fu_early_log_lossless()` seq 上限 6→8，`srcsto(08)` 后 opt-in `tb321fu_early_capture_reset(8)`（仅匹配 `tb321fu-early-reset=8`）。已在完整 pinned 树（0006 + 0027–0033）上 clean apply。
- `port/tb321fu/scripts/xnu_lossless_log.py`：8 阶段 `STAGE_ORDER`，`01..06` 规范帧 SHA-256 不变；`scripts/build_boot_payload_candidate.py` 新增 `--stage s6-capture`；`scripts/verify_s5_candidate.py` 新增 `--mode s6-capture`；`.github/workflows/b3-final-candidate.yml` 增加 `s6-capture` 选项。三阶段（final/capture/s6-capture）reset 语义严格互斥。
- 主机测试：`test_xnu_lossless_log.py` 45 checks、`test_xnu_early_log_marker.py` 106 checks、`test_b3_candidate_gates.py` 10 tests、`test_s5_candidate_verifier.py` 12 tests、`test_s5_supervised_launcher.py` 10 tests、`scripts/check_harness.py` 均 PASS。
- **S6 capture 候选 = HOST PASS（commit `8425d12a78a0655a4585e80a429731fe7ded4ed9`）**：Preflight `51789971453`、prelink `51790124176`（artifact `17851095438`，kernel 143,294,464 B / `b3c07aa76d383eb8a65cf968cb314376aa4c22a81bf44b3d78333ebb88b254f0`，167 项 XNU 补丁含 `0034` 紧随 `0033`）、component cache `51791033942`、B3 s6-capture `51791116500`（artifact `17851350815`）；镜像 **40,951,808 B**，SHA-256 **`54cb759e7da5fe4466b503e3109e9899300e9fd279b9470dadd1ad7c27521285`**；boot args 1001 B 仅一次 `tb321fu-early-reset=8`，checkpoint `after-srcsto-lossless-frame`；`verify_s5_candidate.py --mode s6-capture` 53/53 PASS，S5 final/capture 旧候选复核各 53/53 PASS 无回归。详见 [`docs/validation/s6-capture-host-candidate-51791116500.md`](docs/validation/s6-capture-host-candidate-51791116500.md)。S6 设备等级 NOT PROVEN。
- `artifacts/tb321fu-s6/`：`derive_s6_scripts.py`、`s6_preflight.sh`、`s6_boot.sh`、`verify_s6.py`、`monitor_cdc.ps1`、`fetch_s6_artifacts.py`，已绑定本候选 commit/SHA/字节数并通过 `bash -n`/`py_compile`；解码判据要求 `armini(05)`/`bsdini(06)`/`vfsini(07)`/`srcsto(08)` 四帧同时通过，未执行任何设备命令。

## 下一步（唯一最小任务）

**S6 候选 HOST PASS；现在只等待针对镜像 SHA `54cb759e…` 的新现场授权，不得执行任何设备命令。**

1. 向用户请求针对 TB321FU、镜像 40,951,808 B / SHA-256 `54cb759e7da5fe4466b503e3109e9899300e9fd279b9470dadd1ad7c27521285`、单次零写入 `fastboot boot`、候选在 `srcsto(08)` 后自动 PSCI `SYSTEM_RESET` 温重启、预期 `armini(05)`/`bsdini(06)`/`vfsini(07)`/`srcsto(08)` 规范帧与失败时真人手动恢复的明确授权；真人在设备旁方可执行，禁止任何分区写入/自动重试。
2. 授权后按 `artifacts/tb321fu-s6/s6_preflight.sh` → `s6_boot.sh` 执行（沿用 S5 已验证的 staging 授权副本适配方式），回收未修改原始 `console-ramoops-0` 并复核全部 `Y7XNULG1` 帧。
3. 若仅有 `vfsini(07)` 而无 `srcsto(08)`，按源码定位 `SourceStorage`/`RootPolicies` 阻塞；若两帧齐备，进入 `vfs_mountroot` / `load_init_program` / launchd 阶段分析。
