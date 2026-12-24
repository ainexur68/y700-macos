# TB321FU macOS / XNU 首次真机入口验证 — 最终报告

## 1. 状态

**FAIL（S4 未验证；设备 USB 离线，未确认恢复）**。镜像校验与 Fastboot 临时启动接受均 PASS，但启动后无 CDC / ramoops / pstore / ADB / Fastboot 证据，且自动恢复未发生。按授权边界未执行任何分区写入、刷写、擦除、切槽或 GPT 修改。

## 2. 任务与验收条件

- 任务：TB321FU 首次 XNU 真机入口验证，目标至少达到 S4（可确认的 XNU 内核日志）。
- 停止条件：仅允许 `fastboot boot tb321fu-boot-v4-embedded-payload.img`；任何异常先采集日志再判断安全恢复；设备无法正常恢复时不得刷写修复，保存证据并停止。
- 起始基线：main `d2162981deebf031694fade6f91626c798736518`，分支 `main`。

## 3. 阶段判定（S0–S6）

| 阶段 | 判定 | 证据 |
| --- | --- | --- |
| S0 镜像校验 | **PASS** | `image-verification.json`：40,943,616 B，SHA-256 `2d0bca10331cd91eac866b36254269afc10d2726b6fbc00e498ea6a554bd3463`，v4 header，ramdisk=0，18/18 检查通过 |
| S1 Fastboot 接受镜像 | **PASS** | `fastboot-boot.log`：`Sending 'boot.img' (39984 KB) OKAY [0.943s]` / `Booting`，rc=0 |
| S2 UEFI 成功执行 | **NOT VERIFIED** | 无 UEFI/CDC/ramoops 日志 |
| S3 XNU kernel image 成功加载 | **NOT VERIFIED** | 无 DarwinBoot/加载证据 |
| S4 XNU early boot 内核日志 | **NOT VERIFIED** | 无 `XNUMARK1` 或任何 XNU 日志，严禁推断 |
| S5 关键初始化完成 | **NOT REACHED** | — |
| S6 macOS 用户空间 | **NOT REACHED** | — |

## 4. 基线与变更

- 起始 HEAD：`d2162981deebf031694fade6f91626c798736518`；工作树原有未跟踪 `logs/`、`.workbuddy/` 与既有 symlink 模式差异未被触碰或清理。
- 交付目录：`artifacts/tb321fu-s4/`（含 `preflight.json`、`device-info-redacted.txt`、`image-verification.json`、`fastboot-before.txt`、`fastboot-after.txt`、`uefi.log`、`xnu-early-boot.log`、`ramoops.txt`、`pstore.txt`、`panic.log`、`diagnosis.md`、`recovery-check.json`、`final-report.md`、`operations.log`、`device-state-timeline.log`、`usb-monitor.log`、`pre-boot-audit.txt`、`stage4-summary.txt`）。
- 修复提交（单一 commit）：见 HANDOFF.md 与 git log；改动文件：
  - `port/tb321fu/board.toml`：恢复 `tb321fu-early-reset=2`，为无人值守临时启动提供有界 PSCI SYSTEM_RESET 检查点并保留 ramoops 早期日志。
  - `.github/workflows/b3-final-candidate.yml`：纳入 `port/tb321fu/board.toml` 触发自动重建。
  - `scripts/build_boot_payload_candidate.py`：最终门禁强制校验有效 `boot_args` 包含 `tb321fu-early-reset=1|2` 且长度 < 1020 B，`auto_recovery_contract` 升级为 `PASS`。
  - `tests/test_b3_candidate_gates.py`、`tests/test_project_live_fdt_adt.py`：新增正/负向回归测试。
  - `HANDOFF.md`：记录本轮结果、证据边界与唯一下一步。

## 5. 验证

| 项目 | 命令 / 操作 | 结果 |
| --- | --- | --- |
| 镜像 SHA-256 / 大小 | `sha256sum`、`wc -c` + `verify_image.py` | 精确匹配，18/18 PASS |
| 设备身份 | `adb devices -l`、`adb shell getprop`、`fastboot getvar all/product/current-slot/unlocked` | TB321FU / kirby / unlocked=yes / slot=_a / battery-soc-ok=yes |
| 启动前审计 | `pre-boot-audit.txt` | 唯一允许命令，无 flash/erase/set-active |
| 临时启动 | `fastboot boot <candidate>` | 接受镜像，rc=0 |
| 启动后观测 | 900 s 被动轮询 ADB/Fastboot（`stage4_boot.sh`）+ Windows PnP/CDC 监听（`monitor_cdc.ps1`） | 04:51:21Z 起 USB 离线，无任何日志与自动恢复；CDC 监听进程以退出码 1 提前终止，仅 1 条 PnP 快照，未覆盖完整 900 s（见 `cdc-meta.json`）；`05:19:30Z` 只读复查仍离线 |
| 主机回归测试 | `python3 -m unittest discover -s tests` | 73/73 OK |
| CI 重建与验证 | commit `03e5fae` 触发的 Preflight `51515625878`、B3 final `51515625906`、UEFI Build `51515626104` | 三项均 `completed / success` |
| 新候选独立复核 | `verify_next_candidate.py`（artifact `17740075370`） | 8/8 PASS：40,943,616 B，SHA-256 `76eaf2c550e75166a62c711f4d45020b3cbf5fd6b1f18188610b965afd3f8759`，boot_args 1001 B 含 `tb321fu-early-reset=2`；**未上机** |

## 6. 证据与隐私

- 原始日志只读保留于 `artifacts/tb321fu-s4/`；所有设备序列号在提交文件中统一脱敏为 `<REDACTED_SERIAL>`；原始含序列号临时文件已删除。
- 证据覆盖缺口：`monitor_cdc.ps1` 在 04:51:21Z 唯一 PnP 变更后以退出码 1 提前终止，未产生 monitor-stop 行；`cdc-meta.json` 已如实记录，不得将 900 s ADB/Fastboot 轮询覆盖等同于 900 s CDC/PnP 覆盖。
- 关键文件 SHA-256 与大小见 `image-verification.json`；失败镜像 SHA-256 固定为 `2d0bca10331cd91eac866b36254269afc10d2726b6fbc00e498ea6a554bd3463`（40943616 B）。

## 7. 风险与下一步

- 设备当前 USB 离线，原 Android 启动路径**未确认**可用；未尝试刷写修复或物理按键绕过授权。
- 首个可观测故障与根因分析见 `diagnosis.md`：B3 final 候选缺失 `tb321fu-early-reset=2` 且 `disable-watchdogd=1`，静默挂起无有界复位。已通过独立 commit 修复并补齐门禁与回归测试。
- **唯一下一步**：在设备按受控流程恢复为 USB 可识别状态（Android ADB 或 Fastboot）后，重新核验 slot/unlocked 与 CI 新构建候选 SHA-256，再执行一次零写入 `fastboot boot` 采集 ramoops 与 XNU 早期日志；若仍无自动恢复，停止上机并转入纯主机侧 UEFI/XNU 挂起点分析。
