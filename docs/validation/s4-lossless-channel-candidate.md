# S4 无损日志通道实现与新一轮候选构建（run 51604243367）

- 日期：2026-12-24（UTC）
- 仓库基线：`7401d64` + 本报告对应提交 `ed0f14e`（0031 补丁 C 编码器修复）
- 设备操作：**NONE**（本轮只做主机侧实现、CI 构建与主机校验，未连接设备）

## 1. 结论摘要

1. 第一轮受监督 `fastboot boot` 未取得 S4 证据，原因是 `console-ramoops-0` 为全通道级噪声（见 `s4-host-log-channel-diagnosis.md`）。
2. 本轮在 pinned XNU 中落地 `Y7XNULG1` 无损证据帧（XNU 补丁 `0031-tb321fu-xnu-lossless-early-log.patch`），复用已在实机上从同一噪声通道无损恢复 1,023,697 B live FDT 的 CRC32 + Cyclic RS(255,199) + Golay[24,12,8] + SHA-256 传输原语。
3. 新候选已构建并通过全部主机 gate：B3 run `51604243367` / artifact `tb321fu-b3-final-51604243367` / ID `17775716609`。
4. **S4 仍为 NOT PROVEN**：新候选尚未在真机上执行 `fastboot boot`，必须先获得现场真人监督确认。

## 2. 主机侧实现

### 2.1 XNU 侧：`Y7XNULG1` 帧

- 补丁：`port/tb321fu/patches/xnu/core/0031-tb321fu-xnu-lossless-early-log.patch`，已加入 `port/tb321fu/patches/xnu/core/series`。
- 位置：`osfmk/arm/arm_init.c`，在 `tb710fu_early_log_marker("postvm")` 与 `tb710fu_early_log_marker("kprint")` 之后、`tb321fu_early_maybe_reset(1|2)` 之前分别调用 `tb321fu_early_log_lossless("postvm", 3)` / `tb321fu_early_log_lossless("kprint", 4)`，均位于 `XNU_TB710FU_EARLY_LOG` 守卫内。
- 帧结构（固定 5,742 B）：
  - 16 份 64 B header 副本：`Y7XNULG1` magic、`raw_len=64`、`comp_len=192`、`block_count=9`、`param=199`、`version=3`、payload SHA-256、末尾 CRC32；
  - 64 B payload：`magic(8) + stage(6, 空格填充) + seq(2 位 ASCII) + banner(16 = "TB321FU-XNU-BOOT") + sha256(payload[:32])`；
  - 3 组 RS(255,199) + Golay 交织数据区（每组 1,530 B）；
  - 16 份 8 B `Y7XNUEND` footer。
- 帧通过既有 `tb710fu_early_log_append` 追加到 `0xA2000000` DBGC ramoops 环。

### 2.2 主机侧解码器

- 脚本：`port/tb321fu/scripts/xnu_lossless_log.py`（CLI 与库）。
- 解码流程（fail-closed）：header CRC32 校验 → 16 份 header 副本逐位多数表决 → 每视图 RS + Golay 软判决 MAP 解码（`1→0` 偏置衰减）→ 逐视图 payload SHA-256 精确匹配（不混合失败视图）→ payload 语义校验。
- 结果包含 `frame_valid`、`stage`、`sequence`、`verdict`、`header_offset`、`header_copies`、`decode_views`、`rs_errors`、`payload_sha256`。

### 2.3 S4 判定入口

- `artifacts/tb321fu-s4/stage4_boot.sh` 在采集 pstore 后调用 `xnu_lossless_log.py` 扫描所有 `.raw`，写出 `lossless-log-verdict.json`，并在 `stage4-summary.txt` 记录 `xnu_marker_source=`、`xnu_lossless_stage=`。
- 只有校验通过且 `stage=kprint` 的帧才能把 `xnu_kprint_marker` 置为 `FOUND`；普通明文匹配仍保留为 `plaintext` 来源以便区分。
- 所有输出保持相对路径，满足 Git Bash UNC 写入不变量。

## 3. 主机测试与 CI

- `tests/test_xnu_lossless_log.py`：
  - CI 上从 0031 补丁提取 C 代码块编译运行，与 Python `encode_frame` 做**字节级一致**校验（本轮修复了 C 编码器只写 8/16 字节 banner 的缺陷）；
  - 噪声注入（1→0 偏置 4%–6%/bit）恢复率 ≥ 8/10；单比特翻转可纠正；
  - 16 份 header 全改 SHA、数据区清零、截断与空输入均 fail-closed；
  - 静态检查 postvm/kprint hooks 与 series 注册。
- `tests/test_xnu_early_log_marker.py`：本地 67 checks PASS（CI 含 patch apply）。
- `tests/test_s4_monitor_launcher.py`：更新候选 pin 并增加 lossless 判定断言；本地 15/16 PASS（唯一失败为本机 `bash -n` 触发环境安全策略，CI Ubuntu 正常）。
- Preflight run `51602042930`（commit `ed0f14e`）：SUCCESS。

## 4. 新候选构建链

| 步骤 | Run | 结果 |
| --- | --- | --- |
| XNU native + prelink（含 0031） | `51602507360` | SUCCESS |
| component cache | `51604165190` | SUCCESS（解析 prelink `51602507360`、UEFI `51600944113`、Data seed `50807925456`） |
| B3 final candidate | `51604243367` | SUCCESS |

### 4.1 候选与组件校验值

- Artifact：`tb321fu-b3-final-51604243367`，ID `17775716609`，ZIP 114,540,844 B，SHA-256 `d2192f1e4a69aabccea6ee28f1ea0627175d95a59406d247c9f83aee8b3b3343`。
- 候选镜像：`tb321fu-boot-v4-embedded-payload.img`，**40,960,000 B**，SHA-256 **`f72bb52c4987214cb3a48e1e851a37e254d76eb313a2c64274af7010c4015628`**。
- Prelinked kernel：143,294,464 B，SHA-256 `28ce1760546a98ae093876b62f578b44c67a73040d621f912e799b7c984d51d9`（旧候选为 `d05095ff...`，143,278,080 B）。
- payload：37,806,080 B，SHA-256 `a8ae2725cfe45ebdf41c72c659bc6f65d4cc8515ce4b5e21017dc986ee70a61b`。
- 96 MiB ABL 余量：59,703,296 B；boot header v4；ramdisk size 0；boot args 含 `tb321fu-early-reset=2`（恰好一次，1001 B < 1020 B）。

### 4.2 0031 补丁确实进入新内核

- 下载 prelink artifact `17776400007`，其中的 `kernel/kernel.macho` SHA-256 与候选 manifest 记录一致（`28ce1760...`）。
- 该内核二进制中存在 `Y7XNULG1` 与 `TB321FU-XNU-BOOT` 常量各 1 处；构建日志的 `xnu-patches.list` 列出 `0031-tb321fu-xnu-lossless-early-log.patch`。

### 4.3 独立主机校验

`python artifacts/tb321fu-s4/verify_image.py`：`all_pass=true`，全部 checks PASS（尺寸、SHA-256、boot v4 header、manifest/payload 绑定、early-reset checkpoint 契约、A2/B1/B2/prelinked/early-reset gates）。

## 5. 证据边界

- 本轮结论均为 S0/S1/S2 级（源码 + 主机侧 + 构建产物校验），**不能**升级为 S3/S4。
- `xnu-early-minimal` 独立 native build（run `51602043020`）在报告生成时仍处于 macOS runner 工具安装阶段，未作为本轮门禁依据；prelink 构建已实际编译同一 patch stack。
- 新候选仍标记 `device_boot_allowed=false`、`hardware_boot_verified=false`、`macos_userspace_boot_expected=false`。

## 6. 下一步（唯一最小任务）

在用户再次确认真人位于 TB321FU 设备旁并能直接操作电源键/音量键、重新连接 USB 后，先执行只读 stage2 预检并生成新的 `runs/<UTC>` 与 pstore 基线，再执行**唯一一次**零写入 `fastboot boot`；以 `lossless-log-verdict.json` 中校验通过的 `stage=kprint` 帧作为 S4 判定依据。永久分区写入必须保持 `NONE`。
