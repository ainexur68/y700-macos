# HANDOFF — TB321FU macOS bring-up（2026-12-25，S4 PASS；S5 主机侧准备中）

> 唯一目标：让 Lenovo Legion Y700 Gen 3（TB321FU / SM8650-AB）最终运行 macOS。助手应主动完成所有不需要真机的工作；设备状态改变必须由现场真人监督。

## 当前状态

- 本轮起点：main `e95f5d38f91ca33d3a469f98dd2e2dd2294ec855`（工作树自带未提交 artifacts/logs 与 symlink 状态，未触碰）。
- 已完成、审查并集成到 `main`（任务/合并/修订提交见下列 SHA；未操作设备、无分区写入）：
  - `8217abb` **Y7-XNU-03**：新增 stacked patch `port/tb321fu/patches/xnu/core/0032-tb321fu-xnu-lossless-s5-stages.patch`（0027–0031 之后，末置 `core/series`），在 `armini`(seq05)/`bsdini`(seq06) 明文 marker 后追加 `Y7XNULG1` 无损帧；0031 与历史 S4 产物未改。pinned XNU `ac9718f` 上 0027→0032 顺序 patch apply 通过。
  - `35408d0` + `c09b1b1` **Y7-BOOT-02**：`port/tb321fu/board.toml` 移除 `tb321fu-early-reset=2`；final gate 拒绝任何 `tb321fu-early-reset=*`，manifest 改为 `s5-early-init-progression-candidate`（`candidate_purpose=s5-early-init-progression`、`macos_userspace_boot_expected=false`、`supervised_manual_recovery_required=true`、`progression_evidence_expected={banner:Y7XNULG1, armini:05, bsdini:06}`）；并强制 kernel 组件 `source_commit == 当前仓库 commit`，禁止用旧 prelink 内核生成 S5 final 候选。
  - `abc419c` **Y7-REF-01**：新增 `docs/DONOR_REFERENCE_BASELINE.md`，固定参考仓库 `Nothing1024/y700-gen3-macos@bde44a0e24c8a431c286b27cc6409ed5402f7057` 为 S0 参考基线，记录缺失脚本、上游 pin 缺口、混合许可、存储几何冲突与禁止流程。
- **S4 = PASS（2026-12-24，run `20261224T150726Z`，未改变）**：单次零写入 `fastboot boot` 后，从 `console-ramoops-0` 解出 SHA-256 校验通过的 XNU `Y7XNULG1 stage=kprint seq=04` 帧（payload SHA-256 `0772495dd4060368dd53236294ba8ab4fe57bc552bda1c555901bfb70dc1bfd7`）；设备自行回到 Android `_a`。永久分区写入 NONE，人工现场确认执行。详见 [`docs/validation/s4-device-boot-51604243367.md`](docs/validation/s4-device-boot-51604243367.md)。
- S4 历史候选 artifact：run `51604243367` / artifact `17775716609`，镜像 40,960,000 B，SHA-256 `f72bb52c4987214cb3a48e1e851a37e254d76eb313a2c64274af7010c4015628`；manifest 仍为 `b3-early-entry-diagnostic-candidate` + `tb321fu-early-reset=2`，保留作历史证据，不被新 builder 重新生成。
- **S5 当前状态：主机侧源码/测试就绪，设备证据 NOT PROVEN**。尚无 armini/bsdini 原始帧，无新候选 artifact，未执行任何设备操作。
- 本机主机验证（Windows Git Bash，无 C 编译器）：`tests/test_xnu_lossless_log.py` 31 checks PASS、`tests/test_xnu_early_log_parser.py` 52 checks PASS、`tests/test_xnu_early_log_marker.py` 86 checks PASS（含 pinned 文件 0027–0032 patch-apply；C 行为/parity 因无 cc 按设计 SKIP）、`test_b3_candidate_gates.py` 8 tests OK、`test_project_live_fdt_adt.py` 3 tests OK。全量 `unittest discover` 102 tests 中仅 3 个环境性失败（无 cc 两项、Windows `bash -n` 路径一项）；CI Preflight 仍需复跑。

## 当前候选语义（重要）

- **旧 S4 候选**：`tb321fu-early-reset=2` → XNU 到 `kprint` 后请求 PSCI `SYSTEM_RESET`，用于早期取证，不进入 macOS 用户空间。
- **新 S5 progression 候选**（builder `--stage final` 新语义）：**不含任何 `tb321fu-early-reset=*`**，取消自动 early reset；必须现场真人监督、失败手动恢复。manifest 明确标记 `device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false`、`supervised_manual_recovery_required=true`、`macos_userspace_boot_expected=false`。
- 新候选的 kernel source 必须等于当前仓库 commit；若使用旧 prelink kernel，b3-final 会 fail-closed。

## 最新组件来源（S4，未变）

| 组件 | 来源 run | 字节数 | SHA-256 |
| --- | ---: | ---: | --- |
| UEFI LZMA boot v4 | `51600944113` | 3,153,920 | `6a45d5b98d51e63d842c927b4f5e966ddbd3ef89a5f70552d273f92d6ea06e29` |
| prelinked XNU | `51602507360` | 143,294,464 | `28ce1760546a98ae093876b62f578b44c67a73040d621f912e799b7c984d51d9` |
| Data seed | `50807925456` | 21,635,232 | `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467` |
| projected ADT | B3 `51604243367` | 17,580 | `472a7f18...`（见 `docs/validation/s4-device-boot-51604243367.md`） |

Prelink 报告 `runtime_qualified=false`、`loadable=false`、`missing_address_space=output collection`；CI 成功/主机 PASS 不代表设备可加载或进入用户空间。

## 真机历史与安全边界

- 仅 S4 有一次可复核的 S4 PASS 零写入 `fastboot boot`（2026-12-24 run `20261224T150726Z`）；更早 2026-12-24 只读/监督零写入尝试及 pstore 噪声诊断见 `docs/validation/`。
- 禁止：`fastboot flash`、`erase`/`erase misc`、`set_active`、GPT/分区表修改、`sda17` 写入、`*_initdata.img`、`--dev-diagd`/17321、恢复写入；任何真机状态改变须现场真人监督并逐次明确授权。
- 不引入独立恢复硬件；设备失联/静默挂起立即停止自动尝试，不自动重试镜像/复位/切槽；`fastboot boot` 仍需另行授权和现场确认。
- 不向公开仓提交专有固件、Apple IPSW、密钥、序列号或设备备份；参考 donor 基线仅为 S0 参考。

## 已知阻断 / 注意

1. 新 S5 候选尚未构建：push 后 `b3-component-cache` 可能先解析到旧 prelink kernel；新 source binding 会拒绝并 fail-closed。必须先在新 HEAD 构建含 0032 的 prelink kernel（`TB321FU macOS 27 kernel` workflow）；先检查缓存与磁盘空间，缓存未命中时按 AGENTS.md 自主下载公开、合法且必要的 IPSW/kernelcache 等构建资产并校验，不得仅因体积大而暂停。只有涉及付费资源、受限私有资产、许可限制或平台资源上限时才暂停该下载，并继续其他主机侧工作。
2. 现有 `docs/B3_FINAL_CANDIDATE.md`、S4 历史 verifier/artifact 描述旧 candidate 语义，保留为历史；新 S5 candidate 的独立校验脚本/docs 尚未编写。
3. 主工作树存在本轮之前的未跟踪 artifacts/logs 与 symlink 状态；未清理、未提交，不视为本轮产物。

## 下一步（唯一最小任务）

1. 本集成提交已推送至 `origin/main`；确认 GitHub Actions Preflight 结果。push 会触发 UEFI/early-minimal/component-cache 链；在未重建含 0032 的 prelink 前，b3-final 会在 kernel source binding 处 fail-closed（预期），不得把该状态当作 S5 候选。
2. 检查预编译缓存与可用磁盘空间后，对当前 HEAD 手动触发；若缓存未命中，按 AGENTS.md 自主获取必要的公开构建资产 `TB321FU macOS 27 kernel`（prelink），使 `tb321fu-b3-component-cache` 以新 prelink artifact 重新触发 `b3-final-candidate`，核验新 S5 manifest（`s5-early-init-progression-candidate`、无 early-reset、kernel source_commit 匹配、0032 位于 kernel patch/series）。
3. 随后仍须另行授权 + 现场真人监督，才可做一次零写入 `fastboot boot` 并回收 armini/bsdini 帧；不得自动上机或重试。
