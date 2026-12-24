# HANDOFF — TB321FU macOS bring-up（2026-12-25，S4 PASS；S5 HOST PASS，设备验证待授权）

> 唯一目标：让 Lenovo Legion Y700 Gen 3（TB321FU / SM8650-AB）最终运行 macOS。助手应主动完成所有不需要真机的工作；设备状态改变必须由现场真人监督并取得当次明确授权。当前活跃执行契约见 [docs/specs/active/S5-XNU-EARLY-INIT.md](docs/specs/active/S5-XNU-EARLY-INIT.md)。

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
- 设备只读状态（本会话仅 `adb devices`）：Android ADB 在线；未做任何设备状态改变。

## 现场监督准备（S5）

目录 [`artifacts/tb321fu-s5-supervised/`](artifacts/tb321fu-s5-supervised/)：

- `fetch_artifacts.py`：固定 prelink 与 B3 artifact ID/大小/SHA-256 下载并校验、解压到 `prelink-extract/` 与 `artifact-extract/`。
- `verify_candidate.py`：调用独立校验器并写出 `image-verification.json`（已固定候选 commit/镜像 SHA/尺寸）。
- `s5_preflight.sh`：现场操作者输入 `YES` 后才做只读 ADB/Fastboot 探测与 `adb reboot bootloader`；采集 pstore 基线，生成绑定镜像 SHA 的 `pre-boot-audit.txt`。
- `s5_boot.sh`：仅一次零写入 `fastboot boot`；再次要求现场 `YES`；无 flash/erase/set_active/partition 写入；无自动复位/自动重启。无自动 early reset，观察期内由现场操作者决定是否手动重启；60 s 后提示手动恢复窗口。解码所有 pstore raw 中的规范 `Y7XNULG1` 帧，只有 `armini(05)` + `bsdini(06)` 同时验证通过才 `s5_progression_pass=true`。
- `s5_boot.sh` / `s5_preflight.sh` 已适配 Git Bash 与 WSL（`/g` 或 `/mnt/g` 的 platform-tools、`cygpath`/`wslpath`）。
- 未提交的本地测试与证据目录属于本轮生成物（`artifacts/tb321fu-s5-supervised/*.zip`、`*-extract/`、`image-verification.json`）；仓库旧 `artifacts/tb321fu-s5/` 是更早的 S4 诊断尝试残留（未跟踪，保持不动）。

## 真机历史与安全边界

- 仅 S4 有一次可复核的零写入 `fastboot boot` PASS（2026-12-24 run `20261224T150726Z`）；详情见 `docs/validation/`。
- 禁止：`fastboot flash`、`erase`、`set_active`/切槽、GPT/分区表修改、任何持久化写入、自动重试/自动复位/自动切换镜像；真机启动必须有现场真人监督，且对本镜像 SHA 的当次操作授权。
- 设备失联/静默挂起立即停止自动命令与重试，由现场人员手动恢复；不引入独立恢复硬件。
- 不提交专有固件、IPSW、密钥、序列号、设备备份或大体积生成物。

## 已知阻断 / 注意

1. **S5 设备验证被授权/现场条件阻塞**：需要用户给出针对 TB321FU、镜像 SHA-256 `272003013e7e9980af3929a4bfccbc9da5011d25bb93cac8fa7cd961186cb562`、单次零写入 `fastboot boot`、预期 `armini`/`bsdini` 证据和手动回退方式的明确授权，并确认真人在设备旁可操作电源/音量键与 USB。
2. 运行脚本时注意 Git Bash 无法对 `//wsl.localhost/...` 绝对路径 `mkdir`/重定向：可在 WSL 中运行，或将最小目录镜像到可写 Windows 路径（保持 `artifacts/`、`port/`、`scripts/` 相对层级）后运行。
3. 预链接器仍报告 `runtime_qualified=false`、`loadable=false`；S5 主机校验通过不等于 XNU 在设备上可运行。
4. 生成候选后的新提交（S5 脚本/测试/文档）不应改变候选绑定：候选镜像 manifest 的 `kernel_source_binding` 固定指向 `bf834c9a59ef7a8348df4fb170c694db90d5b0c6`；后续提交只增加主机脚本/证据。

## 下一步（唯一最小任务）

在用户明确授权并确认现场真人监督后：

1. 用 `artifacts/tb321fu-s5-supervised/fetch_artifacts.py` + `verify_candidate.py` 复核固定候选（可复用已解压的 `artifact-extract`/`prelink-extract`）。
2. 从设备当前 Android ADB 状态运行 `s5_preflight.sh`（全流程零写入只读探测 + `adb reboot bootloader` + pstore 基线）。
3. 运行 `s5_boot.sh`，仅执行一次 `fastboot boot <镜像>`；等待 `armini(05)`/`bsdini(06)` 帧或人工恢复后回 Android，回收 `progression-verdict.json` 并更新 `docs/validation/` 与 HANDOFF。未获得授权前不得执行任何设备启动步骤。
