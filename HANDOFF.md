# HANDOFF — TB321FU macOS bring-up（2026-12-24）

> 唯一目标：让 Lenovo Legion Y700 Gen 3（TB321FU / SM8650-AB）最终运行 macOS。助手应主动完成所有不需要真机的工作；设备状态改变必须由现场真人监督。

## 当前状态

- main 当前基线：`afee0247b9e59da15eac4f5fe73b3cde5a60ba75`。
- 最新 B3 host build：[`51562344767`](https://github.com/ainexur68/y700-macos/actions/runs/51562344767)，SUCCESS。
- Artifact：`tb321fu-b3-final-51562344767`，ID `17758965821`，114,492,480 B。
- 嵌入式 boot v4 候选：40,943,616 B，SHA-256 `72f9a4943d9dc46c1c6c5eb529621cef2d71894dd94ed22375681fe93a0d2aee`。
- 96 MiB ABL 缓冲余量：59,719,680 B。
- B3 主机侧 A2 live-FDT/ADT、B1/B2 XNU marker、prelinked Mach-O/fileset、prelink report、数据 ramdisk 与封装校验全部 PASS。
- **这不是 macOS 桌面启动成功，也不是已验证可上机镜像。** manifest 明确标记 `device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false`。

## 当前候选的真实用途

manifest 将它标记为：
- `stage=b3-early-entry-diagnostic-candidate`
- `candidate_purpose=early-entry-diagnostic`
- `candidate_class=host-verified-early-entry-diagnostic-not-userspace-boot`
- `macos_userspace_boot_expected=false`

boot args 包含 `tb321fu-early-reset=2`。源码语义是：XNU 到达 `kprint` 早期日志 marker 后，调用 PSCI `SYSTEM_RESET`。
- 若 XNU 到达 kprint，便请求系统复位；它不会继续启动 launchd，也不会进入 macOS 桌面。
- PSCI 调用前执行 `dsb sy`，使用 function ID `0x84000009`，x1-x3 清零，执行 `smc #0`；若 SMC 返回，XNU 进入非返回循环。
- 若设备在到达 kprint 前挂起，这个 checkpoint 不会触发；若 reset SMC 没有复位设备，也会停在非返回循环。两种情况都需要现场人员处理。
- 这不是独立恢复硬件，不是通用恢复通道，也不执行自动重试。
- 只有确认早期入口、ramoops marker 和 PSCI reset 后，才能制作移除该诊断 reset、尝试继续启动 macOS 的下一版候选。

## 最新组件来源

| 组件 | 来源 run | 字节数 | SHA-256 |
| --- | ---: | ---: | --- |
| UEFI LZMA boot v4 | `51560459278` | 3,153,920 | `d23502d2fb4a72bc922e3784cc3c92407aaf4c2089109d8d14863f7211385f3c` |
| prelinked XNU | `51475435831` | 143,278,080 | `d05095ff13fe7afa7ad5799644cb05425d762eb5eba7b337e3ace20aef31653f` |
| prelink report | `51475435831` | — | `0b3557882027b1cba02301a4b1644f4a92014b2b505f0ec77584700cf0fe51db` |
| Data seed | `50807925456` | 21,635,232 | `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467` |
| FAT payload | B3 `51562344767` | 90,177,536 | `d8272c4dd39986f99fca81ee82238d601e53508b54f965c81fe5b5520a837670` |
| projected ADT | B3 `51562344767` | 17,580 | `f4a6f4826c5218d538ccee90001f79416c01de3865b7d5aad3508c155634fd06` |

### Prelink 证据限制

- `mapping_complete=true`；missing imports 与 stubbed symbols 均为空。
- 报告的 `kernelcache_sha256` 与 upstream lock 一致：`d1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9`。
- `missing_address_space=output collection`、`reference_sha256=null`。
- `runtime_qualified=false`、`loadable=false`。这不是内核已被证明可在真机加载或运行的证据。

## 自动化与组件来源

- PR #13：缓存加入独立 `kernel-report`，B3 final 要求报告 SHA 与精确 kernel bytes 绑定。
- PR #14：组件缓存动态解析成功且未过期的 UEFI、prelink、Data seed artifact；UEFI 成功构建后自动触发组件缓存，缓存成功后自动触发 B3 final。
- PR #15：将 `tb321fu-early-reset=2` 明确标记为 kprint 后的诊断 reset，而非通用恢复；manifest 明确表示不预期进入 macOS userspace。
- 当前后续文档/测试增补在 PR #16/#17 整理中：PSCI SMC 返回时的非返回循环、threshold-2 必须位于 kprint marker 之后。
- UEFI workflow 的路径触发已收窄，避免仅修改 component bundle 工具就重复构建固件。
- 组件 manifest 记录各 artifact run ID、source commit、字节数、SHA-256；不再依赖长期硬编码的 UEFI run ID。
- 锁定的 UniXNU device-tree generator 使用 `os.urandom(256)` 生成 ADT `random-seed`，因此 ADT/FAT/最终候选哈希会随构建变化；每个 artifact 必须按自身 manifest 与 SHA-256 校验。

## 真机历史与安全边界

- 历史上唯一一次临时 `fastboot boot` 被 Bootloader 接受后 USB 断连；没有取得 UEFI/XNU/ramoops/panic 证据。S2/S3/S4 仍未验证。
- 当前会话不能观察或控制用户设备的 USB/Fastboot 状态。
- 不引入独立恢复硬件。
- 不无人值守启动设备；改变设备启动状态的步骤必须由现场真人监督。
- 设备失联或静默挂起时停止自动化；不自动重试镜像、不自动重启、不自动切槽。
- 禁止 `fastboot flash`、`erase`、`set_active`、GPT 修改、QFIL/Firehose/rawprogram/patch 写入。永久分区写入必须对具体操作另行取得明确授权。
- 不把 `VID_05C6:9008` 单独视为设备身份或恢复成功证据。

## 下一步

1. 合并并验证 PR #16/#17 中的 PSCI reset 顺序测试与文档增补。
2. 主机侧继续审查 ADT CPU/GIC/timebase、DRAM/reserved-memory contract 与 DarwinBoot handoff；不得把已有 live-FDT 投影说成新采集的真机证据。
3. 只有在现场人员准备好后，才对当前早期入口诊断候选执行一次**零分区写入、人工监督**的临时 `fastboot boot`，收集屏幕与 ramoops 证据。此操作不会进入 macOS 桌面；它只验证是否到达 kprint 并按预期复位。
4. 该诊断证据成立后，再制作移除 `tb321fu-early-reset=2` 的下一版候选，目标才是继续进入 macOS 启动流程。

任何时候都不得自动执行设备操作。
