# Reference donor baseline — y700-gen3-macos (Y7-REF-01)

> 记录日期：2026-12-25（UTC+8）
> 任务：Y7-REF-01（只读固化参考项目基线，供后续启动迁移使用）
> 主线基线：`e95f5d38f91ca33d3a469f98dd2e2dd2294ec855`（分支 `task/y7-ref-01`，工作树 `C:/Users/k/AppData/Local/Temp/y700-wt-ref01`）
> 参考基线：`Nothing1024/y700-gen3-macos`，commit `bde44a0e24c8a431c286b27cc6409ed5402f7057`（2026-12-24 10:41:05 +0800），只读克隆 `/tmp/y700-gen3-review`（Windows `C:/Users/k/AppData/Local/Temp/y700-gen3-review`）
> 本任务性质：纯文档、只读核查、零设备操作；唯一新增本文件，未复制代码、未改其它文件、未 push。

**路径引用约定**：`donor:` 表示参考仓库 `Nothing1024/y700-gen3-macos` 内相对路径（基线 `bde44a0e…`）；`主线:` 表示本仓库/当前工作树内相对路径（基线 `e95f5d38…`）。行号均按只读命令核对，二进制定长数据除外。

---

## 1. 基线与结论摘要

- 参考仓库定格在 `bde44a0e24c8a431c286b27cc6409ed5402f7057`（`git rev-list --count HEAD` = 21 个提交；`git ls-files | wc -l` = 276 个跟踪文件），`.github/workflows` 不存在，仓库内无原始设备日志、无 CI artifacts、无证据目录。
- 该仓库对 macOS 27.3（`26C5035r`，arm64e，4 KiB 页）的验证口径仅为**宿主机侧镜像/签名/块哈希核验**：`donor:scripts/policies/macos-27.3-26C5035r/{OS,SystemOS,App}/verification.json` 均写明 `real_c_signature_and_block_verification=true`、`host_only=true`（OS 第 10 行）、`boot_root_authenticated=false`（第 11 行）、`qemu_tested=false`（第 12 行）、`hardware_tested=false`（第 13 行）。
- 因此本基线定位为 **S0 / 作者声明级参考**：README 与 docs 中的真机性能、桌面、外设、双系统、持久化等结论没有入库原始证据支撑，**不能升级为 TB321FU 实机结论**（`donor:README.md:67-84` 状态矩阵、`donor:README.md:87-130` 实测数据均仅文本）。
- 构建复现存在硬缺口：`donor:board.toml:34,38,44,187-188` 引用的 `build-tb321fu-shengufs.py` 与 `build-tb321fu-stage3b.py` 在 donor 仓库 `scripts/` 及本地 UniXNU 只读快照 `/tmp/unixnu-review`（HEAD `deffe51c6859491d8cc51e464691863a6ff01153`）中均缺失。
- 上游 pin 不一致：donor `unixnu.lock:21-22` 的 XNU 为 `d8b80295118ef25ac3a784134bcf95cd8e88109f`，而主线 `port/tb321fu/unixnu.lock:33-34` 与 `port/tb321fu/upstream.lock.json:12` 为 `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`；且 donor 自身 `board.toml:157` 注释写 `xnu_revision ac9718fb...`，与自身 lock 冲突。大量 `refs/*` 无 commit pin。
- 许可为混合体（BSD-2-Clause-Patent 为主，内含 GPL-2.0-only、APSL-2.0、Apache-2.0、MIT、BSD-3-Clause 及无 SPDX 文件），**不得把整体重标为单一 BSD**。
- 存储几何与安全边界冲突明显：主线实测 GPT `userdata` 为 `first_lba=3613096..last_lba=60884986`（4 KiB LBA，约 218.5 GiB）；donor `board.toml:11-17` 要求 `sda17` 覆盖 4K LBA `84043520`（或 `114976512`）`..123365119`，当前设备没有/放不下，动 GPT/F2FS 缩容未获授权，**不得列为近期可执行步骤**。
- 额外安全点：donor 硬编码 `UNIQUE_CHIP_ID="ee3f1d09"`、默认口令 `unixnu`、`--dev-diagd` 可开放 `:17321`、`initdata` 变体带 `data-reset=1`；VerifiedRoot 策略头锚定作者 owner key（私钥不在仓库），fork/26C62 升级需自建 owner key 并重签。

---

## 2. 证据与可信度边界

| 证据类别 | 位置 | 本任务可确认到哪一级 | 不能推出什么 |
|---|---|---|---|
| 仓库/提交/清单元数据 | `git -C /tmp/y700-gen3-review rev-parse HEAD`、`rev-list --count HEAD`、`ls-files` | 可直接复核：21 commits、276 文件、无 `.github/workflows`、无日志/CI artifacts 目录 | 不能证明设备行为或构建可复现 |
| 策略头宿主机核验 JSON | `donor:scripts/policies/macos-27.3-26C5035r/*/verification.json` | 仅表示作者在宿主机做了 C 签名/块核验；`host_only=true`、`hardware_tested=false`、`boot_root_authenticated=false` | 不等于真机可启动、不等于 root 链在设备上被认证 |
| README / docs 声明 | `donor:README.md:67-84`（状态矩阵）、`donor:README.md:87-130`（实测数据）、`donor:docs/*` | 作者声明（S0）；文本层面可引用其 pin、命令与风险描述 | 无原始 kmsg/日志/CI artifact 时不得作为实测证据 |
| 构建脚本/配置 | `donor:board.toml`、`donor:scripts/*.py`、`donor:unixnu.lock`、`donor:feeds.toml` | 可逐行核对 pin 与路径；已发现缺失脚本与 pin 冲突 | 无法证明能按 donor 文档完整重建出相同镜像 |
| 许可标注 | `donor:LICENSE:3` 与各文件 `SPDX-License-Identifier` | 可列出 SPDX 分布（见 §4） | 无 SPDX 文件（110/276）权属未声明，不能默认归入 BSD |
| 在线可达性 | `git ls-remote`、`curl` 仅取 LICENSE 头部（2026-12-25） | 可确认部分公开仓库存在/可达及当前 HEAD | 不证明 donor 当时使用的提交就是当前 HEAD；不替代 pin |

本次只读核查手段：`git status/rev-parse/log/ls-files/grep/show`、文件读取、`git ls-remote --heads`、`curl -fsSL` 读取上游 `LICENSE` 头部、查看 `/tmp/unixnu-review`、`/tmp/seilent-UniXNU-tb321fu`、`/tmp/wzfh001-unixnu-y700-gen3` 的 HEAD 与 LICENSE 头部。未下载大型资产、未编译、未运行 donor 脚本、未连接/操作任何设备。

---

## 3. 构建 / 上游 pin 表（含 `sources.lock` 草案）

### 3.1 donor 已记录 pin 与冲突核对

| 项 | donor 记录（证据） | 主线对应（证据） | 结论 |
|---|---|---|---|
| donor 基线 | `bde44a0e24c8a431c286b27cc6409ed5402f7057`（`git rev-parse HEAD`） | 主线 `e95f5d38…` | 基线固定 |
| XNU | `unixnu.lock:21-22` = `d8b80295118ef25ac3a784134bcf95cd8e88109f` | `port/tb321fu/unixnu.lock:33-34` 与 `port/tb321fu/upstream.lock.json:12` = `ac9718fb1af618d5ce8678d0dc6e8a58f252216f` | **不一致**；donor `board.toml:157` 注释又写 `ac9718fb...`，三处口径冲突，需核对 |
| macOS profile XNU 口径 | `board.toml:157` 注释：`xnu 12377.121.6 (xnu_revision ac9718fb...)` | `port/tb321fu/upstream.lock.json:7` `macos-27.3-26C5035r`、`:12` `xnu_commit ac9718fb…` | 主线一致；donor lock 自身不一致 |
| sm8650 common | `feeds.toml:4-5`：`https://github.com/loolooc/UniXNU-sm8650-common` @ `0ecf7ae0e65eae5f1771edf2c94d93b09b3cf0ef` | — | 2026-12-25 `ls-remote` 可达且 `refs/heads/master` 同 SHA，可复现 |
| ShengUfs | `scripts/build-tb321fu-source-storage.py:24` `UFS_REV='8f7ea0f20edef952a62233275c2e1ac659f281e2'` | `port/tb321fu/unixnu.lock:12-13` `ShengUfsPort` 同 SHA | 一致 |
| IOStorageFamily | `scripts/build-tb321fu-source-storage.py:26` `STORAGE_REV='7edb88fbae296fb7c8ce2f64e115e116e566d51c'` | `port/tb321fu/unixnu.lock:9-10` `IOStorageFamily` 同 SHA | 一致 |
| corecrypto-2023 | `unixnu.lock:9-10` `11fba65b12d8830630e248dfa8344caf8b065f26` | `port/tb321fu/unixnu.lock:18-19` 同 SHA | 一致 |
| libdispatch / libplatform / libpthread | `unixnu.lock:12-13` `30fe6a7d…` / `:15-16` `a00a4cc3…` / `:18-19` `c0e60fb5…` | `port/tb321fu/unixnu.lock:24-25` `701f4d1a…` / `:27-28` `b7ed7cf5…` / `:30-31` `1f4f5265…` | 均漂移，不可照搬 |
| AvailabilityVersions | `unixnu.lock:3-4` `933f9360…` | `port/tb321fu/unixnu.lock:3-4` `149b1777…` | 漂移 |
| kernelcache SHA | `scripts/build-tb321fu-macos27.py:48` `KERNELCACHE_SHA='d1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9'` | `port/tb321fu/upstream.lock.json:13` 同值 | 一致（仅 26C5035r） |
| GeniI2c 两文件内容 pin | `scripts/build-tb321fu-macos27.py:1116-1117`：`GeniI2c.c` `c4c38f29…`、`GeniI2c.h` `82dbf343…`；`:1119-1122` 校验；`:1260,1269` 注释基线 `UniXNU-sheng 639d6a0` | — | 仅两文件 SHA；无 `refs/UniXNU-sheng` commit pin；据任务前置核查 `UniXNU-sheng@main` 已漂移（本任务未联网复核） |
| Mesa 编译器存档 | `scripts/build-tb321fu-native-metal.py:11` `Mesa 85fda3b36405`、`:32` `.cache/nm-mesa-85fda3b36405`、`:594` `85fda3b36405bcaea8bffc64aa4f2651dc90770d` | — | 已 pin 全 SHA，但属外部源码缓存，未入库 |
| Ath12kWifi | `scripts/build-tb321fu-macos27.py:922` `refs/Ath12kWifi`、`:1269` 注释 `Ath12kWifi@61c3fac` | — | 仅短 SHA 注释，无完整 pin |
| Metal2Adreno | `scripts/build-tb321fu-m2a-macos27.py:28` `refs/Metal2Adreno` | — | 无 pin |
| NativeMetal | `scripts/build-tb321fu-native-metal.py:31` `refs/NativeMetal` | — | 无 pin |
| UniXNU-qvanise | `scripts/build-tb321fu-adreno750.py:34` `refs/UniXNU-qvanise/kernel`（`:34-36` 缺树即退出） | — | 无 pin |
| 其它 refs | `scripts/build-tb321fu-macos27.py:920-922`（`refs/UniXNU-sheng/package`、`refs/UniXNU-caihong`、`refs/Ath12kWifi`）、`:1163` `refs/UniXNU/kits/ArmSmmu4K`；`pack-tb321fu-macos27-gate2.py:28-29`（`refs/UniXNU`、`mu-silicium`） | — | 无 commit pin |

### 3.2 `sources.lock` 草案（供后续迁移建账，当前只读整理）

| 组件 | 期望路径 | 期望 commit 或 hash | 公开位置 | 状态 |
|---|---|---|---|---|
| UniXNU 本体 | `../refs/UniXNU`（`donor:board.toml:146`；`donor:scripts/pack-tb321fu-macos27-gate2.py:28`） | 未 pin（donor 无记录）；本地只读快照 `/tmp/unixnu-review` = `deffe51c6859491d8cc51e464691863a6ff01153`（非 donor 指定） | `UniXNU/UniXNU`（`git ls-remote` 2026-12-25 可达；本地快照 remote 同址；LICENSE BSD-2-Clause-Patent） | ❌ 未 pin；快照 HEAD 不可当 donor 基线 |
| XNU | `unixnu.lock` `[source."xnu"]`（`donor:unixnu.lock:21-22`） | donor `d8b80295118ef25ac3a784134bcf95cd8e88109f`；主线 `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`（`port/tb321fu/unixnu.lock:34`、`port/tb321fu/upstream.lock.json:12`） | 经 UniXNU 上游解析（本任务未核 URL） | ⚠️ 冲突，需作者确认；donor 内部亦不一致 |
| sm8650 common | `feeds.toml`（`donor:feeds.toml:4-5`） | `0ecf7ae0e65eae5f1771edf2c94d93b09b3cf0ef` | `https://github.com/loolooc/UniXNU-sm8650-common`（可达，master 同 SHA） | ✅ 已 pin 且可达 |
| ShengUfs | `scripts/build-tb321fu-source-storage.py:24` `UFS_REV` | `8f7ea0f20edef952a62233275c2e1ac659f281e2` | 未核（脚本经 `refer/` 解析） | ✅ 已 pin；与主线一致 |
| IOStorageFamily | `scripts/build-tb321fu-source-storage.py:26` `STORAGE_REV` | `7edb88fbae296fb7c8ce2f64e115e116e566d51c` | 未核 | ✅ 已 pin；与主线一致 |
| corecrypto-2023 | `donor:unixnu.lock:9-10` | `11fba65b12d8830630e248dfa8344caf8b065f26` | 未核 | ✅ 已 pin；与主线一致 |
| AvailabilityVersions | `donor:unixnu.lock:3-4` | `933f9360f1b70dfbda5548386a3d65e0358b4f7d` | 未核 | ⚠️ 已 pin，与主线 `149b1777…` 不同 |
| libdispatch | `donor:unixnu.lock:12-13` | `30fe6a7d945340ce69cef121132f049e810089a5` | 未核 | ⚠️ 已 pin，与主线不同 |
| libplatform | `donor:unixnu.lock:15-16` | `a00a4cc36da2110578bcf3b8eeeeb93dcc7f4e11` | 未核 | ⚠️ 已 pin，与主线不同 |
| libpthread | `donor:unixnu.lock:18-19` | `c0e60fb5ecfc54cf379c261d3f9572cc22ded891` | 未核 | ⚠️ 已 pin，与主线不同 |
| edk2 / Mu | `donor:board.toml:58-68`、`donor:scripts/pack-tb321fu-macos27-gate2.py:29` | donor 无 pin | 未核 | ❌ 未 pin |
| UniXNU-sheng | `../refs/UniXNU-sheng/package`（`donor:scripts/build-tb321fu-macos27.py:920`） | 无 commit pin；仅 `GeniI2c.c` `c4c38f29…`、`GeniI2c.h` `82dbf343…`（`:1116-1117`）；注释 `639d6a0`（`:1260,1269`） | 未核（README 仅列名，`donor:README.md:279`） | ⚠️ 弱 pin（两文件 SHA）；上游 main 已漂移（据前置核查） |
| UniXNU-caihong | `../refs/UniXNU-caihong`（`donor:scripts/build-tb321fu-macos27.py:921`） | 未 pin | 未核 | ❌ 未 pin |
| UniXNU-qvanise | `../refs/UniXNU-qvanise/kernel`（`donor:scripts/build-tb321fu-adreno750.py:34`） | 未 pin | `VeloXNU/UniXNU-qvanise`（可达；`main` HEAD `091171015f31fd27ea98527d12eb47afdbd3e5c1`；LICENSE BSD-2-Clause-Patent） | ❌ 未 pin |
| Metal2Adreno | `../refs/Metal2Adreno`（`donor:scripts/build-tb321fu-m2a-macos27.py:28`） | 未 pin | `VeloXNU/metal2adreno`（可达；`main` HEAD `22cc10f34508bf6d7fbe06ecb7a5aa707bf5d549`；MIT） | ❌ 未 pin |
| NativeMetal | `../refs/NativeMetal`（`donor:scripts/build-tb321fu-native-metal.py:31`） | 无 pin（脚本 docstring 称 `UniXNU/NativeMetal`，未核独立仓库） | 未核 | ❌ 未 pin |
| Mesa（NativeMetal 编译器） | `.cache/nm-mesa-85fda3b36405`（`:32`） | `85fda3b36405bcaea8bffc64aa4f2651dc90770d`（`:594`） | 上游未核 | ✅ 已 pin（仅外部缓存，未入库） |
| Ath12kWifi | `../refs/Ath12kWifi`（`donor:scripts/build-tb321fu-macos27.py:922,1269`） | 注释 `Ath12kWifi@61c3fac`（仅短 SHA） | 未核 | ⚠️ 不完整 pin |
| mu-silicium / UEFI FD | `../mu-silicium`（`donor:scripts/pack-tb321fu-macos27-gate2.py:29-31`） | 未 pin | 未核 | ❌ 未 pin |
| vendor_blobs / 传感器数据 | `../vendor_blobs/staged/...`（`donor:scripts/build-tb321fu-macos27.py:1100`）；`.cache/tb321fu-sensor-reg`（`:1379-1384`） | 无 pin；专有/设备侧提取 | 非公开 | ⛔ 不可入库、不可混入公开树 |
| `build-tb321fu-shengufs.py` | `donor:board.toml:34,44,187-188` 期望在 `scripts/` | — | 未找到 | ⛔ **缺失**（donor `scripts/` 与 `/tmp/unixnu-review/scripts` 均无） |
| `build-tb321fu-stage3b.py` | `donor:board.toml:38,187-188`（内嵌 `SoftwareAES`） | — | 未找到 | ⛔ **缺失**（同上） |
| VerifiedRoot owner anchor | `donor:scripts/policies/macos-27.3-26C5035r/*/trusted-key.bin`（395 B，魔数 `VROOTKEY`）；`verification.json:7` `trusted_key_sha256=896b3246…` | `896b32469a0214eae0b6384e100a6f9734503dce6816371988d02f2690dfe4fd` | 公开仓内为作者公钥锚点；私钥不在仓库（`donor:AGENTS.md:28-29`） | ⛔ 不可复用于主线，需自建 owner key |

### 3.3 构建复现缺口摘要

1. `donor:board.toml:34,38` 将 `build-tb321fu-shengufs.py`、`build-tb321fu-stage3b.py` 列为 `[kernel].archives`；`donor:board.toml:44,187-188` 还要求前者提供 `ShengUfs`、后者内嵌 `SoftwareAES`。两文件在 donor `scripts/`（`ls` 无）与本地快照 `/tmp/unixnu-review/scripts`（无任何 `tb321fu` 脚本）均不存在 → donor 归档链不可直接重建。
2. XNU profile/commit 不一致：donor lock `d8b80295…` vs 主线 `ac9718fb…`；donor `board.toml:157` 注释又自指 `ac9718fb…`。
3. 多数 `refs/*`（UniXNU 本体、UniXNU-sheng、UniXNU-caihong、UniXNU-qvanise、Ath12kWifi、Metal2Adreno、NativeMetal、mu-silicium、vendor_blobs 等）无 commit pin；仅少数脚本内 pin（ShengUfs、IOStorageFamily、Mesa、GeniI2c 两文件、sm8650 feeds、kernelcache SHA）。
4. 上游公开位置实测（2026-12-25）：`UniXNU/UniXNU`、`VeloXNU/UniXNU-qvanise`、`VeloXNU/metal2adreno`、`loolooc/UniXNU-sm8650-common` 可达；donor `README.md:3,279` 的 `https://github.com/loolooc/UniXNU` 返回 `Repository not found`（404）。`UniXNU-qvanise` LICENSE 为 BSD-2-Clause-Patent，`metal2adreno` LICENSE 为 MIT（仅读取 LICENSE 头部）。
5. 仅可参考、勿混入的 GPL 兄弟仓：`seilent/UniXNU-tb321fu`（本地 `/tmp/seilent-UniXNU-tb321fu` HEAD `24ec971c…`，LICENSE GPL-2.0）与 `wzfh001/unixnu-y700-gen3`（本地 `/tmp/wzfh001-unixnu-y700-gen3` HEAD `015fb62b…`，LICENSE GPL-2.0）。

---

## 4. 许可混合与合规注意

仓库根 `donor:LICENSE:3` 为 `SPDX-License-Identifier: BSD-2-Clause-Patent`，但**全仓并非单一 BSD**。按文件首部 `SPDX-License-Identifier` 扫描（`git grep -n 'SPDX-License-Identifier' HEAD`）结果：

| 许可 | 文件（证据） |
|---|---|
| BSD-2-Clause-Patent（主体） | `donor:LICENSE:3`；多数 `package/`、`scripts/`、`tools/`、`patches/` 文件 |
| **GPL-2.0-only（3 文件）** | `donor:package/iris33/PadIrisClock.c:1`、`donor:package/iris33/PadIrisClock.h:1`、`donor:package/PadIrisHfi.h:1` |
| **APSL-2.0（2 个 patch）** | `donor:patches/xnu-12377/erhai-arm64-el0-timebase-fasttrap.patch:90`、`donor:patches/xnu-12377/tb321fu-macos-encrypted-swap.patch:114`（SPDX 在新增行内） |
| Apache-2.0（2 文件） | `donor:package/Tb321fuNvtProtocol.c:1`、`donor:package/Tb321fuNvtProtocol.h:1` |
| MIT | `donor:package/Tb321fuWatchdogPolicy.c:1`、`donor:tools/apfs_boot_util_tb321fu.c:1`、`donor:tools/tb321fu-diagd/tb321fu-diagd.m:1`；另 `scripts/build-tb321fu-m2a-macos27.py:32` 内嵌生成文本带 MIT 头 |
| MIT OR BSD-2-Clause-Patent（双许可） | `donor:package/Tb321fuAdrenoStatusGl.inc:1`、`donor:package/Tb321fuAdrenoStatusGlImpl.inc:1` |
| BSD-3-Clause | `donor:dts/tb321fu.dts:1` |
| 无 SPDX 标识 | 276 个跟踪文件中 110 个未检出 `SPDX-License-Identifier`（含 docs/config/JSON/tests 等，逐文件 `grep -q` 统计；不等于无版权） |

合规注意：
- **不得把 donor 整体重标为单一 BSD-2-Clause-Patent**；任何后续复用必须按文件/组件保留 SPDX、LICENSE 与版权声明，并逐项确认 GPL-2.0-only 3 文件、APSL-2.0 2 patch、Apache-2.0 2 文件、MIT 与 BSD-3-Clause 的条款（Apache-2.0 的 NOTICE/专利条款、APSL 的 Apple 原件条款等）。
- 无 SPDX 的 110 个文件权属与许可未明：只能视为“作者未声明”，复制/再分发前需作者确认；不能默认归入根 LICENSE。
- 仅作参考、不得混入主线的 GPL-2.0 兄弟仓：`seilent/UniXNU-tb321fu`、`wzfh001/unixnu-y700-gen3`（LICENSE 头部均为 GNU GPL v2）。上游 `UniXNU/UniXNU`、`VeloXNU/UniXNU-qvanise` 为 BSD-2-Clause-Patent，`VeloXNU/metal2adreno` 为 MIT；仍应各自保留声明。
- 专有固件/传感器 JSON/密钥/序列号不得进入公开树（`donor:AGENTS.md:28-29` 亦如此声明）。

---

## 5. 存储几何与安全边界

### 5.1 存储几何冲突（必须保留，不得当作可执行步骤）

| 口径 | 起止 LBA（4 KiB） | 来源证据 | 说明 |
|---|---|---|---|
| 主线实测 GPT `userdata` | `first_lba=3613096`，`last_lba=60884986`（`nsec=57271891`） | `主线:port/tb321fu/board.toml:73-78`（注释称实测自 HA25G8YB 的 GPT 布局） | 约 218.5 GiB；当前设备真实 `sda16/userdata` 范围 |
| donor `[userdata]`（150 GiB 期望） | `first_lba=84043520`，`last_lba=123365119` | `donor:board.toml:14-17`；`donor:docs/FIRST_TIME_INSTALL.md:124` | 要求 `sda17 (unixnu)` 落在 4K LBA `84043520..123365119` |
| donor 安全基线（32 GiB 期望） | `first_lba=114976512`，`last_lba=123365119` | `donor:board.toml:14`；`donor:docs/FIRST_TIME_INSTALL.md:123` | 需 `sda17` 从 `114976512` 起 |
| driver 硬锁 | `hard_lock='unixnu LUN0 4096-byte LBA [84043520..114976512]..123365119 (32-150 GiB sda17)'` | `donor:scripts/build-tb321fu-source-storage.py:378` | ShengUfs 写死边界；只接受 donor 定义的 sda17 区间 |

冲突结论：主线现有 `userdata` 结束于 `60884986`，而 donor 方案要求 `sda17` 延伸到 `123365119`、且从 `84043520` 或 `114976512` 起，**当前设备没有/放不下**。要套用 donor 布局必须改动 GPT 并对 Android `userdata`（`sda16`）做 F2FS 缩容/重划区，风险为级联数据损坏与变砖（`donor:docs/FIRST_TIME_INSTALL.md:126-132` 自述「血泪红线」）；本任务未获授权，**不要把它列为近期可执行步骤**。后续若涉及，须单独授权、备份、并先确认主线设备 GPT 实测布局与 donor 的差异。

### 5.2 安全/适配标记

- **硬编码设备身份**：`donor:scripts/pack-tb321fu-macos27-gate2.py:52` `UNIQUE_CHIP_ID = "ee3f1d09"`（固化为单一设备值，fork/多机使用需改为参数注入）。
- **默认口令**：`donor:scripts/make-macos-data-seed-nosudo.py:328-329` 管理员用户名/口令默认均为 `unixnu`（并写入自动登录 `kcpassword`，`:268-277`）；仅作演示，不可原样用于主线或公开镜像。
- **开发后门**：`donor:scripts/pack-tb321fu-macos27-gate2.py:470-479` 的 `--dev-diagd` 会附加 `tb321fu-diagd=1`（`:627` 注入）并开放 `:17321` 遥测守护（`donor:scripts/tb321fu-diag.py:2,24` `PORT = 17321`）；donor 自己要求发行版默认关闭、严禁刷入持久分区（`donor:AGENTS.md:23`、`donor:docs/FAQ_AND_RECOVERY.md:15`）。
- **`initdata` 清数据变体**：`donor:scripts/pack-tb321fu-macos27-gate2.py:631-635` 生成 `*_initdata.img` 并带 `data-reset=1` + `autoreset=...`；`donor:docs/FIRST_TIME_INSTALL.md:249-253` 注明「仅此一次」且需 `--init-data-confirm`；`donor:AGENTS.md:26-27` 禁止存量用户使用。
- **策略头作者私钥签名**：`donor:README.md:156` 明示 `scripts/policies/macos-27.3-26C5035r/` 为「VerifiedRoot 公开公钥锚点（VROOTKEY）与三窗口签名头」；实际文件为 `trusted-key.bin`（395 B，前缀 `VROOTKEY`）、`manifest.header.bin`（544 B，前缀 `VROOT01`）、`verification.json`；`donor:scripts/build-tb321fu-source-storage.py:248-291` 校验 395 字节 owner anchor 一致、`image_sha256`/`volume_uuid`/`trusted_key_sha256` 匹配，并组装 `root-policies.bin`、生成 `RootAnchor.c`。签名私钥不在仓库（`donor:AGENTS.md:28-29` 禁止提交密钥），**fork/26C62 升级需自建 owner key 并重签三窗口策略头**，不能沿用作者锚点。
- **26C62 升级边界**：`donor:docs/wave5c-26c62-readiness.md:23-32,43-60` 要求更新 `KERNELCACHE_SHA`、ABI JSON 夹具、`board.toml` 的 `os_overrides`、重验 3 条 `text_fixups` 与 NativeMetal TrustCache；且该文档本身也要求真机 `fastboot boot` 验证，非现成可复用产物。
- **README 声明无原始证据**：桌面、外设、双系统、性能/温控结论（`donor:README.md:67-84,87-130,262-268`）在仓库内无 kmsg/日志/CI artifact 对应文件；只能标注为作者声明，不能写进主线结论。

---

## 6. 对主线可复用 / 不可复用边界

- **启动链**：donor 的 `board.toml` 参数设计（如 `owned_memory_size="0x300000000"`、`[os_overrides]` 面板/ADT 覆盖、kernel args、`payload.size_mib`）与单分区 `boot_<slot>` + `bootguard` 方案仅可作**设计参考/pin 线索**，但 donor 无任何原始启动日志与 CI artifacts（`verification.json` 明示 `hardware_tested=false`、`boot_root_authenticated=false`），主线启动链已有自己的已验证基线，**不可直接声称 donor 启动链在 TB321FU 上可用，也不可复制其镜像/策略产物**。
- **root / 用户空间**：donor 的 VerifiedRoot 三窗口策略以作者私钥 owner anchor 为根（`trusted-key.bin` 395 B，`verification.json:7`），且依赖缺失的 `build-tb321fu-shengufs.py`/`build-tb321fu-stage3b.py`、硬编码 `UNIQUE_CHIP_ID="ee3f1d09"` 与默认口令 `unixnu`，因此**仅可参考其“三窗口策略头 + 硬锁分区 + 网络/蓝牙用户态加固”的架构思路**；主线必须自建 owner key、重签策略、重建缺失归档脚本，并替换设备身份/默认口令，不可复用 donor 锚点或策略二进制。
- **外设**：donor 的触控/触控板手势、显示背光、Wi-Fi/BT、Iris33 视频硬解、AudioReach 音频、双 USB-C 等完成度声明均为无原始日志的 S0 声明（`donor:README.md:67-84`），且相关上游（`refs/Ath12kWifi`、`refs/UniXNU-sheng`、`refs/UniXNU-caihong`、`refs/UniXNU-qvanise`、`refs/Metal2Adreno`、`refs/NativeMetal`）多未 pin、许可混合（含 GPL-2.0-only 3 文件）——**可作为接口线索与 pin 核对的起点（如 GeniI2c 两文件 SHA、Mesa 提交、ShengUfs/IOStorageFamily 修订），但不得当作 TB321FU 实机已验证结论，也不得混入 GPL 兄弟仓代码**。

---

## 7. 向作者确认清单

1. 缺失的两个归档脚本 `build-tb321fu-shengufs.py`、`build-tb321fu-stage3b.py`（`donor:board.toml:34,38,44,187-188`）是否仍在作者本地/私有分支？能否提供固定版本与 SHA？否则 `ShengUfs` 与内嵌 `SoftwareAES` 无法重建。
2. XNU commit 到底以哪个为准：donor `unixnu.lock:22` `d8b80295118ef25ac3a784134bcf95cd8e88109f`，还是 donor `board.toml:157` 注释及主线 `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`？是否对应 macOS 27.3 `12377.121.6`？
3. 请为以下 `refs/*` 给出精确 commit：`refs/UniXNU`、`UniXNU-sheng`（及是否就是注释中的 `639d6a0`）、`UniXNU-caihong`、`UniXNU-qvanise`、`Ath12kWifi`（是否 `61c3fac`）、`Metal2Adreno`、`NativeMetal`、`mu-silicium`/UEFI FD、`edk2`，以及 `vendor_blobs`/传感器 JSON 的合法来源与版本。
4. donor 是否保留构建/启动/性能的原始日志、kmsg、CI artifacts 或哈希清单？若无，后续引用是否统一按 S0 作者声明处理？
5. `scripts/policies/macos-27.3-26C5035r/` 三窗口策略头的 owner key 来源、生成与重签流程？fork 或 26C62 升级时主线自建 owner key 应如何替换 `trusted-key.bin`/`RootAnchor.c`？
6. 存储布局确认：为何 donor 需要 `sda17` 从 `84043520`/`114976512` 至 `123365119`，而主线实测 GPT `userdata` 仅到 `60884986`？150 GiB 布局是否来自另一台已扩容设备？是否存在不改 GPT 的替代方案或明确边界？
7. 安全默认值：`UNIQUE_CHIP_ID="ee3f1d09"`、默认用户/口令 `unixnu`、`--dev-diagd` `:17321` 是否仅为单台开发机/演示用途？主线应改成何种参数注入/禁用策略？
8. 许可清单确认：`package/iris33/PadIrisClock.{c,h}` 与 `package/PadIrisHfi.h`（GPL-2.0-only）、2 个 APSL-2.0 patch、Apache-2.0 2 文件、MIT/双许可/BSD-3-Clause 文件，以及 110 个无 SPDX 文件，各自权属、可复用边界与是否需补齐 SPDX？
9. 26C62 升级文档（`donor:docs/wave5c-26c62-readiness.md`）中哪些项目已有实机结果？`text_fixups` 与 ABI JSON 是否可公开？
10. `seilent/UniXNU-tb321fu`、`wzfh001/unixnu-y700-gen3`（均 GPL-2.0）与 donor 的关系：确认仅作外部参考、不引入主线/不混入许可。

---

## 8. 禁止执行的 donor 流程

以下均为 donor 文档/脚本中描述的高风险或需额外授权动作，**本任务零设备操作，后续也不得在未获单独授权前执行**：

- ⛔ **GPT 重划区 / F2FS 缩容 / 改写 `sda16` 或 `sda17`**：`donor:docs/FIRST_TIME_INSTALL.md:119-136`（含 `f2fs-shrink`、主备 GPT 原子写入、`/data/apex/decompressed/*.decompressed.apex` 清理）；`donor:AGENTS.md:24-25`（严禁在 `f2fs-shrink` 与 GPT 写入之间重启进 Android）。当前主线设备 GPT 与 donor 几何不兼容（§5.1），且未授权。
- ⛔ **写 `sda17`**：`donor:scripts/stream-tb321fu-sda17-root.py:29,132-147,269` 的 12 项护栏流式写入（`--preserve-data`/`--wipe-data`），及 `donor:docs/FIRST_TIME_INSTALL.md:215-236` 的 `stream-tb321fu-sda17-root.py` 写入命令。
- ⛔ **`*_initdata.img` 初始化/清盘**：`donor:scripts/pack-tb321fu-macos27-gate2.py:5,631-635`（`data-reset=1` + `autoreset`）；`donor:docs/FIRST_TIME_INSTALL.md:202-210,249-253`（`--init-data-confirm`）；`donor:AGENTS.md:26-27`（存量用户严禁）。
- ⛔ **`fastboot flash boot_b` / `set_active` / `erase misc`**：`donor:docs/DUALBOOT_GUIDE.md:83,89,128-129`；`donor:AGENTS.md:16-17,20-23`（严禁 `erase misc`、严禁盲目 `set_active` 跨槽、严禁回锁 Bootloader）。此外 `fastboot erase misc` 会损伤联想 OEM/SKU 数据（`donor:AGENTS.md:16-17`）。
- ⛔ **`--dev-diagd` / `:17321` 遥测后门**：`donor:scripts/pack-tb321fu-macos27-gate2.py:470-479,627`；`donor:scripts/tb321fu-diag.py:2,24`；`donor:docs/FAQ_AND_RECOVERY.md:15`。开发版镜像不得刷入持久分区。
- ⛔ **QFIL / 9008 写入与刷机**：`donor:docs/FIRST_TIME_INSTALL.md:37-39,74`（9008 线刷包/工程线用于救砖兜底，禁止擦除身份分区）；本任务及后续未授权前不得触碰 EDL/9008。
- ⛔ **擦写身份与校准分区**：`donor:AGENTS.md:14-15`（`persist`/`fsg`/`modemst*`/`devinfo`/`frp`/`keystore`/`bluetooth_*`/`pre`）。
- ⛔ **提交专有固件/密钥/隐私数据**：`donor:AGENTS.md:28-29`（`.mbn`/`.fw`/`.tlv`/`.bin` 专有、`.token`/`.pem`/`.key`、原厂传感器 JSON、`.cache` 生成头、设备序列号、本机绝对路径）。
- ⛔ **复制 donor 代码或策略二进制到主线**：本任务仅固化参考基线；donor 许可混合、缺 SPDX、缺构建脚本、策略锚点属作者 owner key，均不允许直接搬运。
- 以上清单不改变本任务结论：**Y7-REF-01 全程零设备操作、零代码变更、仅新增本基准文档**。

---

## 9. 变更历史 / 参考命令

### 变更历史

| 日期（UTC+8） | 任务 | 变更 |
|---|---|---|
| 2026-12-25 | Y7-REF-01 | 新增 `docs/DONOR_REFERENCE_BASELINE.md`：固化 `Nothing1024/y700-gen3-macos` @ `bde44a0e24c8a431c286b27cc6409ed5402f7057` 只读基线、pin 表/`sources.lock` 草案、许可清单、存储几何冲突、复用边界与禁止流程；未改动其它文件。 |

### 参考命令（只读，可复现本记录）

```bash
# 工作树与基线确认
git -C /c/Users/k/AppData/Local/Temp/y700-wt-ref01 status --short
git -C /c/Users/k/AppData/Local/Temp/y700-wt-ref01 branch --show-current
git -C /c/Users/k/AppData/Local/Temp/y700-wt-ref01 rev-parse HEAD

# donor 基线与清单
git -C /tmp/y700-gen3-review rev-parse HEAD
git -C /tmp/y700-gen3-review log -1 --format='%H %ci %s'
git -C /tmp/y700-gen3-review rev-list --count HEAD
git -C /tmp/y700-gen3-review ls-files | wc -l
ls -d /tmp/y700-gen3-review/.github/workflows

# donor 策略核验口径 / 许可 / pin
cat /tmp/y700-gen3-review/scripts/policies/macos-27.3-26C5035r/OS/verification.json
git -C /tmp/y700-gen3-review grep -lE 'SPDX-License-Identifier:.*GPL' HEAD
git -C /tmp/y700-gen3-review grep -lE 'SPDX-License-Identifier:.*APSL' HEAD
git -C /tmp/y700-gen3-review grep -lE 'SPDX-License-Identifier:.*Apache' HEAD
git -C /tmp/y700-gen3-review grep -lE 'SPDX-License-Identifier:.*MIT' HEAD
git -C /tmp/y700-gen3-review grep -lE 'SPDX-License-Identifier:.*BSD-3' HEAD
grep -nE '^\[source|^commit' /tmp/y700-gen3-review/unixnu.lock
grep -nE '^\[source|^commit' /c/Users/k/AppData/Local/Temp/y700-wt-ref01/port/tb321fu/unixnu.lock
cat /c/Users/k/AppData/Local/Temp/y700-wt-ref01/port/tb321fu/upstream.lock.json

# 缺失脚本与上游可达性（2026-12-25 只读核查）
ls /tmp/y700-gen3-review/scripts/build-tb321fu-shengufs.py /tmp/y700-gen3-review/scripts/build-tb321fu-stage3b.py
ls /tmp/unixnu-review/scripts | grep -i tb321fu
git -C /tmp/unixnu-review log -1 --format='%H %ci %s'
git ls-remote --heads https://github.com/UniXNU/UniXNU.git
git ls-remote --heads https://github.com/VeloXNU/UniXNU-qvanise.git
git ls-remote --heads https://github.com/VeloXNU/metal2adreno.git
git ls-remote --heads https://github.com/loolooc/UniXNU-sm8650-common.git
git ls-remote --heads https://github.com/loolooc/UniXNU.git
curl -fsSL https://raw.githubusercontent.com/VeloXNU/UniXNU-qvanise/main/LICENSE | head -6
curl -fsSL https://raw.githubusercontent.com/VeloXNU/metal2adreno/main/LICENSE | head -6
```
