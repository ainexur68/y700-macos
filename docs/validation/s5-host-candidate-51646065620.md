# TB321FU S5 主机侧候选验证报告（B3 final 51646065620）

- **结论：S5 HOST PASS**。当前 HEAD 对应的 prelink 内核已构建并包含 `0027`–`0032` patch stack；S5 progression 候选已生成、绑定到候选源码 commit，且通过独立主机校验。**设备验证 NOT RUN**：尚未执行任何真机启动，S5 设备证据仍需现场监督的零写入 `fastboot boot` 及 `armini`/`bsdini` 原始帧复核。
- 日期：2026-12-24（UTC）/ 2026-12-25（CST）
- 候选源码 commit：`bf834c9a59ef7a8348df4fb170c694db90d5b0c6`
- 候选阶段：`s5-early-init-progression-candidate`（`candidate_purpose=s5-early-init-progression`，不预期进入 macOS 用户空间）
- 永久分区写入：**NONE**；本轮无任何设备操作。

## 1. 构建链与来源

| 步骤 | Run / Artifact | 结果与关键哈希 |
| --- | --- | --- |
| XNU early-minimal native | run `51642520328`（push `bf834c9`） | SUCCESS；Intel 工具安装修复后通过（commit `b538c8a`） |
| prelink kernel（`TB321FU macOS 27 kernel`） | run `51642802418`；artifact `tb321fu-prelink-51642802418`（ID `17791877769`） | SUCCESS；ZIP 39,132,064 B，`091bb2d92f87d80cbac9051ccbb46c2defe46a1473cb8a562f771a268043eb11` |
| prelinked XNU | 同上 | 143,294,464 B，SHA-256 `0080884b98b64262348170b11ef6656038c080d44cc9be815318d723fa400db2` |
| 已应用 XNU patch 列表 | 同上 `xnu-patches.list` | 165 项；`0027`–`0032` 全部存在，`0032-tb321fu-xnu-lossless-s5-stages.patch` 直接位于 `0031` 之后 |
| UEFI LZMA boot v4 | run `51642520334`（push `bf834c9`） | SUCCESS；3,153,920 B，SHA-256 `ebd20ad1646f43ecf80bb3fecaeebfc6e920c1ac2ef652636269e2bb63a1a52a` |
| component cache | run `51645979944` | SUCCESS；选取上述 UEFI、prelink 与 Data seed `50807925456` |
| B3 final candidate | run `51646065620`；artifact `tb321fu-b3-final-51646065620`（ID `17792068454`） | SUCCESS；ZIP 114,596,468 B，`b335ff450c04d920935737310c115e762405b5232f205a3bd40c225362f967d9` |

`build-result.json`：`stage=prelinked`、`prelink_skipped=false`、`hardware_boot_verified=false`，`source_commit=0c1bac3d51a3009dca1708b15a5198f4b43d057a` 为固定 UniXNU framework commit；kernel 组件来源 `source_commit` 为上述仓库 commit `bf834c9a…`（component manifest 与 candidate manifest 的 `kernel_source_binding` 一致）。

## 2. S5 候选镜像与 manifest

| 项目 | 值 |
| --- | --- |
| 嵌入式 boot v4 候选 | 40,976,384 B |
| 镜像 SHA-256 | `272003013e7e9980af3929a4bfccbc9da5011d25bb93cac8fa7cd961186cb562` |
| boot v4 header | version 4 / header 1584 / ramdisk 0 / kernel 40,968,880 B |
| 96 MiB ABL 缓冲余量 | 59,686,912 B |
| embedded payload | offset 3,146,416 / 37,822,464 B / SHA-256 `e024df143f4c241f9dd73cb6b0caab1204e6338d04713ee998a8ab4ad22ccd51` |
| projected ADT | 17,580 B，SHA-256 `7ed0ca3cf551f7e7a22f8fd252627cc82028f5e301111f12fb029769d115af9b` |
| rebuilt vendor_boot_b | 100,663,296 B，SHA-256 `d7cae517a0f0f125f3a7d744d35eb8bd40656f2b0c4d813b3dd466ad835e56bf` |
| Data seed | 21,635,232 B，SHA-256 `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467` |
| boot args | 979 B，**不含任何 `tb321fu-early-reset=*` 或 `tb321fu-early-reset` token** |
| S5 manifest 声明 | `macos_userspace_boot_expected=false`、`supervised_manual_recovery_required=true`、`provisional=false`、`provisional_blockers=[]` |
| early-reset checkpoint | `boot_arg=null`、`stage=disabled-supervised`、`automatic_early_reset=false`、`requires_supervised_manual_recovery=true` |
| progression evidence expected | `banner=Y7XNULG1`、`armini seq=05`、`bsdini seq=06` |
| 设备声明 | `device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false` |
| manifest 门禁 | `a2_live_fdt_adt=PASS`、`b1_b2_xnu_markers=PASS`、`prelinked_kernel=PASS`、`early_reset_checkpoint_contract=PASS_DISABLED_SUPERVISED`、`kernel_source_matches_repo=true` |

prelink report 继续明确：`mapping_complete=true`、无 missing/stubbed imports、`missing_address_space=output collection`、`reference_sha256=null`、`runtime_qualified=false`、`loadable=false`。主机 PASS 不代表真机可加载或进入用户空间。

## 3. 独立主机验证

独立校验器：`scripts/verify_s5_candidate.py`；报告：`artifacts/tb321fu-s5-supervised/image-verification.json`。

- 输入：固定的 prelink artifact 与 B3 final artifact 解压目录；`--repo-commit bf834c9a59ef7a8348df4fb170c694db90d5b0c6`；expected image SHA/bytes 与固定值一致。
- 结果：**53/53 checks PASS，`all_pass=true`**；覆盖镜像/header/embedded payload、S5 manifest 语义、无 early-reset token 扫描、kernel source binding、prelink report 绑定与限定、payload FAT 哈希、prelink kernel 哈希与 `Y7XNULG1`/`TB321FU-XNU-BOOT`/`armini`/`bsdini` 常量、`0027`–`0032` 应用顺序与 XNU inputs。
- 负向测试（`tests/test_s5_candidate_verifier.py`，6 tests OK）：拒绝 early-reset boot arg、旧 prelink source commit、缺少 `0032` patch、旧 S4 diagnostic manifest、错误 expected SHA。
- 其他主机测试：`test_xnu_lossless_log.py` 37 checks PASS（含新增多帧恢复：同一 stream 中顺序恢复 kprint/armini/bsdini，缺 bsdini 失败关闭；无 cc 时 C/Python parity 按设计 SKIP）；`test_s5_supervised_launcher.py` 10 tests OK；`test_b3_candidate_gates.py` 8 tests OK；`test_b3_component_cache_triggers.py` 3 tests OK；`check_harness.py` PASS。
- CI：push `b538c8a`/`bf834c9` 触发的 Preflight、UEFI Build、XNU early-minimal 均成功；prelink → component-cache → B3 final 链全部成功（run 见上表）。Intel runner 工具安装修复：`brew install --ignore-dependencies lld@20`，避免无瓶 `cmake` 源码 bootstrap。

## 4. 现场监督脚本准备

目录 `artifacts/tb321fu-s5-supervised/`：

- `fetch_artifacts.py`：固定 run/artifact ID、ZIP 大小与 SHA-256，下载并校验 prelink 与 B3 final 两个 artifact。
- `verify_candidate.py`：调用 `scripts/verify_s5_candidate.py`，固定候选 commit/镜像 SHA/尺寸，写出 `image-verification.json`。
- `s5_preflight.sh`：现场操作者 `YES` 确认后才执行只读 ADB/Fastboot 探测与 `adb reboot bootloader`；采集启动前 pstore 基线并生成绑定镜像 SHA 的 `pre-boot-audit.txt`。
- `s5_boot.sh`：仅一次零写入 `fastboot boot`；再次要求现场 `YES`；不包含 flash/erase/set_active/partition 写入；没有自动复位或自动重启。默认无自动 reset，观察期内若设备挂起，由现场操作者手动重启（脚本在 60 s 后提示可手动恢复）。从所有 pstore raw 恢复并校验**规范 payload** 的 `Y7XNULG1` 帧，只有 `armini(05)` 和 `bsdini(06)` 同时存在才判定 `s5_progression_pass=true`；`progression-verdict.json` / `stage5-summary.txt` 记录结果。

## 5. 边界与下一步

- **未验证**：S5 设备证据（`armini`/`bsdini` 原始帧）、macOS early-init 后续、用户空间、任何持久化刷写。
- **设备操作前置**：需要针对该设备、镜像 SHA-256 `272003013e7e9980af3929a4bfccbc9da5011d25bb93cac8fa7cd961186cb562`、操作范围（单次零写入 `fastboot boot`）、预期结果与手动回退方式的明确授权，且现场真人可操作电源/音量键并重新连接 USB。不得自动重试或自动切换镜像。
- **下一步唯一最小任务**：在用户确认与现场监督下执行 S5 preflight + 单次 `fastboot boot`，回收 `console-ramoops-0`，以 `progression-verdict.json` 的 `armini_seq5_valid=true` 且 `bsdini_seq6_valid=true` 作为 S5 判定依据；永久分区写入保持 NONE。
