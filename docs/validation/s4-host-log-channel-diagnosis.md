# S4 主机侧日志通道诊断与脚本修复（2026-12-24）

- **结论**：已修复上一轮暴露的主机侧路径与 pstore 捕获缺陷，并以原始证据定量证明 `console-ramoops-0` 是**全通道级噪声**（启动前 Android 基线与启动后记录噪声水平一致），而非仅 XNU marker 受损。因此 S4 仍为 **NOT PROVEN**，不得通过"纠错补齐"或重复盲目启动升级证据等级。
- **设备操作**：**NONE**。本轮未执行 `adb reboot`、`fastboot boot`、任何分区写入或设备配置修改。
- **永久分区写入**：**NONE**。

## 1. 基线与范围

| 项 | 值 |
| --- | --- |
| 起始 HEAD / branch | `c9c14992561010a0675c3823ca2920a8ad5f0fae` / `main`（与 `origin/main` 一致） |
| 工作树 | 既有 dirty（本地证据文件、`image-verification.json`、submodule 指针）；未执行 reset/clean/stash |
| 允许修改范围 | `artifacts/tb321fu-s4/stage2_preflight.sh`、`stage4_boot.sh`、`port/tb321fu/scripts/analyze_pstore_noise.py`、`tests/test_s4_monitor_launcher.py`、`tests/test_pstore_noise_diagnostics.py`、`.github/workflows/preflight.yml`、`HANDOFF.md`、本报告 |
| 设备只读状态 | 起始与结束均为 `TB321FU` / `TB321FU_PRC`、Android `_a`、`sys.boot_completed=1`、电量 99%、单一 ADB 设备、无 Fastboot 设备 |

## 2. 主机侧缺陷根因与最小修复

### 2.1 Git Bash UNC 路径失败

最小复现（`artifacts/tb321fu-s4/runs/20261224T1222Z/` 已存在）：

```text
mkdir -p //wsl.localhost/Ubuntu-24.04/home/k/01-code/y700-macos/artifacts/tb321fu-s4/runs/<probe>/stage4
-> mkdir: cannot create directory '//wsl.localhost': Read-only file system (rc=1)
```

根因：MSYS2/Git Bash 将 `//wsl.localhost/...` 的绝对 `mkdir` 与重定向解析为只读 UNC 根 `//wsl.localhost`，导致 `run_s4.sh` 第 22 行 `mkdir` 与 `: > "$BOOTLOG"` 失败，进而使 `fastboot boot` 输出重定向无法打开（rc=1，命令未送达设备）。

对照实验：先 `cd` 到已存在的 UNC 目录再用相对路径，`mkdir -p <probe>/stage4` 与 `: > <probe>/stage4/probe.txt` 均返回 0。

修复：
- `stage2_preflight.sh`：先 `cd "$ROOT"`，随后以相对路径写 `current-run-dir.txt`、`mkdir -p runs`、`mkdir "runs/$RUN_TAG"`；`LOGF='operations.log'`；收尾指针更新改为 `(cd "$ROOT" && printf ... > current-run-dir.txt)`。
- `stage4_boot.sh`：先 `cd "$RUN_DIR"`，再相对创建 `stage4` 与 `pstore-after`；`LOGF`、`TIMELINE`、`BOOTLOG`、`PSTORE_DIR` 与监测器进程日志均改为相对路径。

### 2.2 `/sys/fs/pstore` 枚举被 SELinux 拒绝与捕获窗口过窄

实测（uid=2000 shell）：`ls -1 /sys/fs/pstore` 返回 Permission denied，但直接 `cat /sys/fs/pstore/console-ramoops-0` 成功。此外 Android 刚恢复时该文件可能短暂不可读，原 `stage4_boot.sh` 仅做 10 次短突发尝试（每次 0.3 s），容易漏抓；`run_s4_boot_only.sh` 亦因短窗口未捕获到新 pstore，需在同一启动周期手动补抓。

修复（fail-closed）：
- `stage2_preflight.sh`：`ls -1` 失败或为空时降级为直接读取 `console-ramoops-0`，在 `manifest.txt` 记录 `enumeration_method`；仅当至少取得一份非空内容才写 `snapshot_status=complete`，否则写 `snapshot_status=blocked` 并 `exit 6`，不伪造基线。
- `stage4_boot.sh`：`capture_pstore_once()` 在 `ls` 为空时降级为 `console-ramoops-0`；移除 10 次突发上限，改为在主观察窗口内每秒重试直至捕获成功或窗口结束；`rm -f` 增加 `|| true` 以兼容 UNC 安全删除语义。

## 3. ramoops 噪声的定量证据

新增主机侧只读分析工具 `port/tb321fu/scripts/analyze_pstore_noise.py`，输出可审计 JSON/摘要，严格 fail-closed：只接受精确匹配且 XOR 校验通过的 42 字节 `XNUMARK1 v2` 记录，损坏记录仅以汉明距离量化，不纠错、不升级证据等级。

| 样本 | 大小 | SHA-256 | channel_class | control_ratio | high_bit_ratio | exact_marker_count | 最接近候选（汉明距离/336 bit） |
| --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| 启动前 Android 基线 | 92,812 B | `bbf127cfff90b5520867bf7ad3386e430b6d7ff8af8c151f8f873bc3d72cdcbf` | `corrupted`（`channel_wide_noise=true`） | 0.09066 | 0.00771 | 0 | 99–103 |
| 本轮启动后记录 | 44,676 B | `8f82d505fe513acdf5e8308b6787ba93e943cd8abec1ac5948ff496c50d71b94` | `corrupted`（`channel_wide_noise=true`） | 0.10435 | 0.00783 | 0 | `entry` 27、`postvm` 33、`mmupre` 35、`kprint` 45 |

**关键结论**：启动前基线（Android 自身启动路径产生，与 XNU 候选无关）已经具有 0.09066 控制字节比例，与启动后 0.10435 处于同一水平；且噪声均匀分布于文件前 90% 与后 10%。因此位错误属于**设备 ramoops/控制台读取通道的固有特性**，不是 XNU marker 格式问题，也不是本轮候选独有现象。`BOGTAHHM`（应为 `BOOTSHIM`）、`FiRmtarE VdPcio`（应为 `Firmware Version`）等头部字符串同样受损，进一步支持该结论。

## 4. 无损日志回收通道方案（仅主机侧设计，未实施设备改动）

| 方案 | 机制 | 优点 | 约束与前提 |
| --- | --- | --- | --- |
| A：CDC/串口 CRC32 分块帧（首选） | UEFI/XNU 写 DBGC 环同时输出带 CRC32 的帧；主机 `monitor_cdc.ps1` 已有 fail-safe 覆盖 | 绕开 ramoops 读取路径，CRC 可逐帧验收 | 本轮 CDC 未枚举（`cdc_bytes=0`），需先解决 CDC 枚举或确认线缆/配置；涉及固件与内核改动，须独立审查与新候选 gate |
| B：原始 2 MiB DBGC 快照 + `parse_xnu_early_log.py` | 读取 `0xA2000000..0xA2200000` 原始环，解析器已覆盖 52 项主机测试 | 与现有协议/解析器一致，能给出 Y7E 诊断码 | 当前 ADB shell 无 root、无物理内存只读接口；需固件侧提供零写入导出能力，且需现场验证内存所有权 |
| C：仅增加 marker 重复次数（不推荐） | 多次重复 42 字节串 | 实现简单 | 全通道 ~10% 控制字节错误下仍无法提供可复核的校验通过证据，且易被误读为放宽证据门槛 |

**判定**：在方案 A 或 B 落地并取得 CRC/XOR 校验通过的原始证据之前，S4 维持 `NOT PROVEN`，不重复执行相同的 `fastboot boot`。

## 5. 验证与 CI

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| Shell 语法 | `bash -n artifacts/tb321fu-s4/stage2_preflight.sh` / `stage4_boot.sh` | PASS（rc=0） |
| 既有 + 新增 S4 脚本测试 | `python3 -m unittest discover -s tests -p 'test_s4_monitor_launcher.py' -v` | 16/16 PASS（在 Git Bash 中；Windows Python 直调因 `bash` 不在 PATH 会使 `test_stage2_and_stage4_shell_syntax` 报 127，CI Ubuntu 环境无此问题） |
| 噪声诊断测试 | `python3 tests/test_pstore_noise_diagnostics.py` | 5/5 PASS（含与 `parse_xnu_early_log.py` 协议一致性、单 bit 翻转 fail-closed、全通道噪声、空/短输入边界） |
| 真实证据诊断 | `python3 port/tb321fu/scripts/analyze_pstore_noise.py <pstore.raw>` | 基线与启动后均 `corrupted` / `channel_wide_noise=true` / `verdict=marker_absent_noisy_channel` |
| Preflight | 见 GitHub Actions 链接（提交后运行） | 待核验 |

## 6. 证据等级声明

本报告仅提供主机侧源码、主机测试与既有原始日志的定量分析；**不提升任何设备证据等级**。S0–S2 沿用 `docs/validation/s4-first-device-boot.md` 的判定；S3 `UNKNOWN`、S4 `NOT PROVEN`、S5/S6 `NOT TESTED` 保持不变。原始日志只读保留于 `artifacts/tb321fu-s4/runs/20261224T1222Z/`（含未脱敏序列号，不得直接提交）。
