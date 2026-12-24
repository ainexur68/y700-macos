# TB321FU S4 首次 XNU 真机入口验证 — 故障诊断

## 结论摘要

- **S0（镜像校验）**：PASS。Artifact `17736846204` 中 `tb321fu-boot-v4-embedded-payload.img` 大小 40,943,616 B，SHA-256 `2d0bca10331cd91eac866b36254269afc10d2726b6fbc00e498ea6a554bd3463`，boot v4 header、ramdisk size=0、B3 final manifest 全部 18 项独立校验通过。
- **S1（Fastboot 接受镜像）**：PASS。`Sending 'boot.img' (39984 KB) OKAY [0.943s]` / `Booting`，`fastboot boot` 返回 0。
- **S2（UEFI 执行）/ S3（XNU 加载）/ S4（XNU early boot 日志）**：**NOT VERIFIED**。启动后 13 秒内设备 USB 完全断连，900 秒被动轮询期内未出现 ADB 或 Fastboot；唯一一次 Windows PnP 快照（04:51:21Z）未枚举 USB CDC，且 CDC 监听进程随后以退出码 1 提前终止，未覆盖完整 900 秒。因此未采集到 ramoops / pstore / panic 日志。
- **S5 / S6**：未达到，未宣称。
- **设备状态**：USB 离线，未确认自动恢复至原 Android 路径；按授权边界未执行任何分区写入或刷写修复。

## 证据边界

| 项目 | 结果 |
| --- | --- |
| 启动前设备身份 | `modelname=TB321FU`、`product=kirby`、ZUXOS 1.5.10.184、`unlocked=yes`、`current-slot=a (_a)`、`battery-soc-ok=yes`、4438 mV |
| 启动命令 | 唯一一条 `fastboot boot <candidate>`（见 `pre-boot-audit.txt`、`fastboot-boot.log`） |
| 启动后 USB 状态时间线 | `04:51:08Z` fastboot 接受镜像 → `04:51:20Z` rc=0 → `04:51:21Z` offline；`stage4_boot.sh` 900 s 轮询 ADB/Fastboot 至 `05:06:20Z` 无恢复；`05:19:30Z` 只读复查仍 offline |
| CDC / UEFI / XNU / ramoops / pstore / panic | 均未采集到（`uefi.log`、`xnu-early-boot.log`、`ramoops.txt`、`pstore.txt`、`panic.log` 明确标记 NOT CAPTURED）；`usb-monitor.log` 仅 1 条 PnP 快照，`monitor_cdc.ps1` 以退出码 1 提前终止，未覆盖 900 s（见 `cdc-meta.json`） |
| 启动后 current-slot | 无法读取（`unknown`）；未修改 |

## 错误登记表（首个可观测故障优先）

| # | 时间戳 (UTC) | 错误位置 | 错误模块 | 原始日志 | 可能根因 | 主机侧可修复 | 需新真机验证 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| E1 | 2026-12-24T04:51:21Z | 镜像跳转后 USB 断连且 900 s 内无恢复 | 自动恢复合同 / 启动链 | `device-state-timeline.log`: `state_change to=offline`，此后 `observation_timeout seconds=900`；`usb-monitor.log` 仅 04:51:21 一条 PnP 变更 | B3 final 候选启动参数删去了 `tb321fu-early-reset=2`，同时保留 `disable-watchdogd=1`。UEFI/XNU 虽有源码级 PSCI SYSTEM_RESET 异常/检查点处理，但静默挂起（未触发异常/panic/检查点）时不存在有界定时器复位，导致设备停留在 USB 无响应状态 | **是**（已实施，见下） | **是**（设备恢复后） |
| E2 | 2026-12-24T04:51:21Z–05:06:20Z | 无 CDC/ramoops/pstore 证据 | 诊断通道 | `cdc.log` 0 B；`cdc-meta.json` 记录 CDC 监听进程提前退出（exit 1）；`usb-monitor.log` 仅 1 条 PnP 变更；`pstore/` 空；`uefi.log` / `xnu-early-boot.log` NOT CAPTURED | 与 E1 一致：无法确认执行停在 UEFI 还是 XNU；不得据此推断 S2/S3/S4；CDC 监听提前终止属于证据覆盖缺口，需在下次上机前修复监听脚本 | 部分（加固检查点、修复监听脚本、后续加早阶段日志） | **是** |

## 根因依据（仓库内可追溯证据）

1. 历史诊断候选 `inputs/candidates/r1-auto/manifest.json` 与 `inputs/vendor_boot_b/stage1-gop-safe-packed-auto/vendor_boot_b.json` 的 `boot_args` 均包含 `tb321fu-early-reset=2`，并配套 `disable-watchdogd=1`。
2. B3 final 候选 `artifact-extract/candidate/manifest.json` 的 `boot_args`（979 B）**不含** `tb321fu-early-reset=`，却仍含 `disable-watchdogd=1`；其 `gates.auto_recovery_contract=HOST-SOURCE PASS` 仅验证 5 个源码文件存在，未验证有效启动参数是否真正使能有界复位。
3. `port/tb321fu/patches/xnu/core/0029-tb321fu-early-sflags-and-trap-reset.patch` 在 `postvm` / `kprint` 检查点仅在 `tb321fu-early-reset` 等于 1/2 时调用 PSCI `0x84000009` SYSTEM_RESET，且 `tb710fu_early_log_marker()` 先写入 ramoops，再执行复位。因此设置 `=2` 可在保留 `entry/mmupre/postvm/kprint` ramoops 证据的同时强制自动回到 Android `_a`。
4. `port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch` 将 UEFI `SerialPortWrite` 输出到 `0xA2000000` ramoops DBGC 环形缓冲，并在 `SecCommonExceptionEntry` / `PlatformBootManagerUnableToBoot` 使用 PSCI/EfiResetCold；但 UEFI→XNU 移交及 XNU 静默挂起没有无条件超时复位。
5. 因此本次挂起时既没有触发异常复位，也没有触发检查点复位，符合 15 分钟 USB 完全离线且无日志的观测结果。

## 已实施的主机侧修复（独立 commit）

- `port/tb321fu/board.toml`：恢复 `tb321fu-early-reset=2` 到 `[payload] kernel_args`（979 + 22 = 1001 B < 1020 B 预算），使无人值守临时启动在 XNU `kprint` 检查点后自动 PSCI SYSTEM_RESET 回 Android `_a`，并保留 ramoops 早期日志。
- `.github/workflows/b3-final-candidate.yml`：将 `port/tb321fu/board.toml` 加入自动重建触发路径。
- `scripts/build_boot_payload_candidate.py`：`verify_final_b3_gates()` 增加有效 `boot_args` 必须包含 `tb321fu-early-reset=1|2` 且长度低于 1020 B 的硬性门禁，`auto_recovery_contract` 由 `HOST-SOURCE PASS` 升级为 `PASS`。
- `tests/test_b3_candidate_gates.py`、`tests/test_project_live_fdt_adt.py`：增加正向与负向回归测试（缺失/非法 early-reset 值均被拒绝；board.toml 有效参数预算与复位项唯一性）。
- 主机侧验证：`python3 -m unittest discover -s tests` → 73/73 OK；`python3 -m unittest tests.test_b3_candidate_gates -v` → 5/5 OK。

## 未解决事项与风险

- 设备当前 USB 离线，无法执行再次 `fastboot boot`；按阶段 8 与 AGENTS.md 约束，未执行刷写、擦除、切槽或任何分区写入，也未尝试绕过授权的物理按键操作。设备需按受控恢复流程回到 Android 或 Fastboot 后才可继续。
- 修复后 CI 重建的 B3 final 候选将产生新的 SHA-256；本轮记录的 `2d0bca10…` 是失败候选的哈希，不得用于下一次启动。
- 由于本次未取得任何设备执行日志，S2/S3/S4 仍为 NOT VERIFIED；`tb321fu-early-reset=2` 是为满足无人值守自动恢复与首次入口取证的诊断配置，若后续进入 S5/S6 全链路启动需另行评估是否移除该检查点。
