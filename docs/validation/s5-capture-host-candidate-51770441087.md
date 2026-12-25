# S5 Capture 主机验收报告（候选 51770441087）

- **结论：HOST PASS（capture 诊断阶段）**。独立主机校验 53/53 项 PASS；**设备验证 NOT RUN / NOT PROVEN**。本候选包含显式 opt-in 的 `tb321fu-early-reset=6`，在 `bsdini(06)` 无损帧之后触发 PSCI `SYSTEM_RESET` 以保留 `0xA2000000` ramoops；仅允许在一次新的现场监督授权下做零写入 `fastboot boot`。
- 源码绑定：仓库 commit `e0f2934bb02216c0bb913f0f9fd2e32a9ccacf16`；上游 UniXNU `0c1bac3d51a3009dca1708b15a5198f4b43d057a`；EDK2 `0f3867fa6ef0553e26c42f7d71ff6bdb98429742`。
- 日期：2026-12-25（CST / UTC）
- 范围：主机侧 CI 构建、产物下载哈希校验、manifest/组件/补丁栈/内核常量验证。永久分区写入 NONE；未执行任何设备命令。

## 1. CI 与产物链

| 阶段 | Run ID | Artifact ID / 名称 | ZIP 字节 / SHA-256 |
| --- | ---: | --- | --- |
| prelink（含 `0033`） | `51704732522` | `17817693195` / `tb321fu-prelink-51704732522` | 39,132,508 / `293213a2e9f53c6b61cbd40e75164b4ef38029d312f6eae4a393504fc12a615c` |
| component cache | `51707640498` | `17817317924` / `tb321fu-b3-component-cache-51707640498` | 51,570,429 / 见 CI |
| B3 capture 候选 | `51770441087` | `17843155531` / `tb321fu-b3-s5-capture-51770441087` | 114,566,302 / `cd8494d956d0967e748a3e65ae59d6c7a9f4427daafb574bf1abbefd5d331fd7` |

- `xnu-patches.list` 与 `xnu-inputs.json`：166 项，末置 S5 核心补丁 `0027`–`0033`；`0033-tb321fu-xnu-s5-capture-reset.patch` 紧随 `0032` 之后，无重复或缺失。
- prelink kernel：143,294,464 B，SHA-256 `c0274a470b21b4a46ea00fc410a4a128e0430c92a9d9db78507f95374bcc3f58`；`build-result.json` 为 `stage=prelinked`、`prelink_skipped=false`、`hardware_boot_verified=false`。与 progression 候选 kernel `0080884b…` 不同，确认 `0033` 已编译进最终内核。
- prelink report：`runtime_qualified=false`、`loadable=false`、`missing_address_space=output collection`；主机 PASS 不代表设备可加载。

## 2. 候选镜像与 manifest 绑定

- 镜像：`candidate/tb321fu-boot-v4-embedded-payload.img`，**40,964,096 B**，SHA-256 **`75bb61de210e58997bc9c48f535451e83d2a600343448f2537df9d1efae11770`**，boot v4、ramdisk_size=0、距 96 MiB ABL 上限余量 59,699,200 B。
- 内嵌 payload：37,810,176 B，SHA-256 `ea3a6cb06915e2a2d7c32116b3b46914a1df417eaf47df796495fdfc5671aa3f`；packed UNXNFAT1 37,809,296 B，SHA-256 `8d9cb504e7c1ede783d7e6cccf562532d628495fe99e17a8f69cc52c25f58a0a`（与 progression 候选一致）。
- UEFI：`ebd20ad1646f43ecf80bb3fecaeebfc6e920c1ac2ef652636269e2bb63a1a52a`，3,153,920 B（与 S4/S5 progression 一致）；live FDT `92868e27…`，ADT `890f9772…`。
- manifest：`stage=s5-early-init-capture-candidate`、`candidate_purpose=s5-early-init-capture-diagnostic`、`candidate_class=host-verified-early-init-capture-diagnostic-not-userspace-boot`、`macos_userspace_boot_expected=false`、`supervised_manual_recovery_required=true`、`device_boot_allowed=false`、`flash_performed=false`、`hardware_boot_verified=false`。
- `early_reset_checkpoint`：`boot_arg=tb321fu-early-reset=6`、`stage=after-bsdini-lossless-frame`、`action=PSCI_SYSTEM_RESET`、`automatic_early_reset=true`、`requires_supervised_manual_recovery=true`、`macos_userspace_boot_expected=false`。
- boot args：1001 B（< 1020 B 预算），`tb321fu-early-reset=6` 恰好出现一次；其余 token 与 progression 候选一致。gates：`early_reset_checkpoint_contract=PASS_CAPTURE_AFTER_BSDINI`、`progress_lossless_stages=[armini:05, bsdini:06]`、`kernel_source_binding.kernel_source_commit=e0f2934…`。
- 组件清单 `components/component-manifest.json` 中 `kernel.source_commit=e0f2934…`、`artifact_type=prelinked`、SHA/字节均与候选一致；8 个组件 verify PASS。

## 3. 独立校验结果

执行：
`python3 scripts/verify_s5_candidate.py --candidate-dir artifacts/tb321fu-s5-capture/artifact-extract --prelink-dir artifacts/tb321fu-s5-capture/prelink-extract --repo-commit e0f2934bb02216c0bb913f0f9fd2e32a9ccacf16 --mode capture --out artifacts/tb321fu-s5-capture/image-verification.json`

结果：`all_pass=true`，53/53 checks PASS，`failed_checks=[]`。同时验证 `progression` 模式仍拒绝任何 `tb321fu-early-reset=*`（见 `tests/test_s5_candidate_verifier.py` 与 `tests/test_b3_candidate_gates.py`，共 18 项 unittest 通过）。

补充对照：同一 commit `e0f2934…` 上由 component-cache `51707640498` 派生的 final 阶段 run `51707698767` SUCCESS；CI 日志显示 `build_boot_payload_candidate.py --stage final` 输出 `payload_checks=PASS`、`boot_args_bytes=979`（无 `tb321fu-early-reset=*`），镜像 40,964,096 B，SHA-256 `260d2c4617d8e2f2e4818e8a31ee538a6882b36e275ce68f97998ed38a4be4ea`。说明 `0033` 编入内核后 S5 final 的无自动 reset 语义保持不变。

## 4. 设备验证前置条件与停止条件

- 本候选**不得**在没有新的、针对 SHA-256 `75bb61de…` 的明确现场授权下启动；授权必须明确设备型号 TB321FU、单次零写入 `fastboot boot`、候选在 `bsdini` 后自动 PSCI 温重启的预期、以及失败时的真人手动恢复方式。
- 预期取证：温重启后 Android 侧只读采集 `/sys/fs/pstore/console-ramoops-0`，用 `port/tb321fu/scripts/xnu_lossless_log.recover_frames()` 解码，必须同时存在规范帧 `Y7XNULG1 stage=armini seq=05` 与 `stage=bsdini seq=06`，并绑定本镜像 SHA、源码 commit 与原始 pstore 字节。
- 若在 `bsdini` 前挂起，PSCI reset 不触发，禁止自动重试/自动复位，由真人手动恢复；该结果判定设备证据不足（NOT PROVEN）。
- 永久分区写入始终 NONE：`fastboot flash`、`erase`、`set_active`、GPT/分区表修改均不在本阶段范围。
