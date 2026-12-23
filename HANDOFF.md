# 本轮执行快照（2026-12-23 主机侧 A2/B1/B2/自动恢复/B3 门禁加固与 UEFI S2 复验）

当前主线推进基线：`1f68348`（后接本交接提交）。

## 最新 CI 与设备状态

- **GitHub Actions**：
  - `TB321FU Preflight Checks`（`1f683482` run `51358874555`）：全部 18 项测试步骤 **completed / success**。
  - `TB321FU UEFI Build`（`1f683482` run `51358874498`）：`firmware` job **completed / success**（`publish` 进行中）。
  - `TB321FU UEFI Build`（`7d22659f` run `51354517694`）：`firmware` 与 `publish` 均 **completed / success**，已验证含 `0002`/`0005` 自动恢复修复的 UEFI 产物并本地核对 SHA-256（`inputs/ci/uefi-51354517694/`）：
    - `SILICIUM_UEFI.fd`：`3,145,728 B`，SHA-256 `b37bbe8d616ef948a141446bb2f70450d76aa10dfdaa192418db457106e86a54`（11 个必需 FV 模块齐全）
    - `tb321fu-uefi-boot.img`：`3,153,920 B`，SHA-256 `12dc9effd53c2e75e128cb046cc3d12ce8705916496b5cf44f422c9401e088d2`
    - `tb321fu-uefi-lzma-boot.img`：`3,153,920 B`，SHA-256 `0052626cc535db1577bbc9c39a337b99413c6fd5d5d965a99fe5387a90f5d052`
  - `TB321FU XNU Linux feasibility build`（`7d22659f` run `51354517718`）：**completed / success**（已应用全部 `0014`/`0027`/`0028`/`0029`/`0030` 修复并完成 Linux `arm64e` `xnu-early-minimal` 编译）。
  - `TB321FU XNU early-minimal native build`（`7f565b41` run `51354361795`）：**in_progress**（`macos-26-intel` 工具链安装中）。
- **真机 S2 零写入实测（`HA25G8YB`，`uefi-51354517694/tb321fu-uefi-boot.img`）**：
  - 执行 `bash scripts/capture_pstore_after_boot.sh --serial HA25G8YB inputs/ci/uefi-51354517694/tb321fu-uefi-boot.img uefi-51354517694`：**PASS**（无分区写入、无切槽，`slot_before=_a -> slot_after=_a`，`boot_completed_after=1`）。
  - 无人值守约 60s 通过 `UniXNU` `exit` → `PlatformBootManagerUnableToBoot` → `EfiResetCold`（`Tb321fuResetSystemLib`）热复位回 Android `_a` 并立即在 `pstore_try=1` 捕获 `console-ramoops-0`：
    - `logs/uefi-51354517694-pstore-20261223T144317Z-444063-20938.raw`（`48,288 B`，SHA-256 `28715cb3775efaf6d11bc15b87837de45ad4375ca4696bbbd32236be8827bd87`，只读保留）
    - `logs/uefi-51354517694-pstore-20261223T144317Z-444063-20938.json`（SHA-256 `85094ec1b824d57881406d3043913db20207175fee06d07e05259b21cf3e7298`）
  - 原始日志证实 `LIVEFDT: exact snapshot captured bytes=1023697`、`LIVEFDT mem memory ac=2 sc=2 len=240`（`mem[0..14]` 多 bank，非单一连续 12 GiB 布局）及 `Tb321fuRamoops: OneSend QR exporters (log ECC 0/16, raw live FDT) installed`；因 `pstore` 文本仍存在单比特翻转，**仍不可替代无损 QR `Y7FDTDMP` 捕获**。S3/S4/S5 仍未取得设备证据。

## 关键修复与主机侧验证状态

1. **A2（FDT/ADT/DRAM 工具链 — HOST-SOURCE PASS / DEVICE DATA BLOCKED）**：
   - `scripts/fdt_dump.py`：在 `summarize_fdt()` 中强制对每个 `/memory` bank 调用 `validate_dram_window()` 拒绝 `0xC000000000`（768 GiB 占位），解析并校验 FDT `/memreserve/` 表，检测并拒绝重叠 memory banks 与重叠静态 `/reserved-memory`，如实输出 `memory_layout`（`bank_count`、`total_bank_bytes`、`contiguous`、`gaps`）而不合并非连续内存，新增 `verify_matching_live_fdt_pair()` 与 `--compare` 校验同次启动双份 `Y7FDTDMP` 捕获一致。
   - `scripts/build_vendor_boot_b.py`：新增 `--live-fdt` / `--live-fdt-2` 真实配对 `Y7FDTDMP` 导入路径；若 live-FDT 含多 bank/非连续区间则直接 fail-closed 拒绝折叠；修复 `profiles/<name>/board.toml` 下 `soc.toml` 与 `xnu-early-minimal` `boot_args` 解析。
   - `port/tb321fu/tools/verify/verify_adt.py` 与 `check_adt_identity.py`：在 ADT 侧独立对 `/chosen/dram-size == 0xC000000000`（768 GiB）和 `0` / `0x80000000` 硬失败；并修正 `verify_adt.py` 兼容 `devicetree.generate()` 实际输出的 ADT CPU 节点格式（`u32` 4-byte `reg`、`cluster-type` `<I` `'E'/'P'`、per-CPU `timebase-frequency`），现已能正确解码真实生成 ADT 中的重复 MPIDR。
   - `tests/test_packed_data_ramdisk.py`：修复与 `minimal_dtb` 禁用占位参数不一致的旧调用并显式断言合成 DTB 被拒绝。
   - **阻塞**：磁盘上尚无干净的实机配对 `Y7FDTDMP` live-FDT 捕获（`logs/adb-devicetree-readonly-20261222.txt` 受 SELinux 拒绝，`inputs/tb321fu-soc-dtb6.dtb` 为 `memory reg = 0` 未填充构建期 DTB）；A2 实机值修正仍 **BLOCKED**。

2. **B1 / B2（XNU entry marker 与早期日志环 — HOST-SOURCE PASS / CI & DEVICE PENDING）**：
   - 修复 `0027-tb321fu-xnu-entry-log-marker.patch`（`start.s`）：修复环满时 `b.hs 998f` 误丢弃 `size == capacity` 的问题（改为 `b.hi 998f`），并修复回绕分支写错基址（`x11`→`x12`）、遗漏后半段写入与 `start` 未按 `capacity` 取模越界的缺陷。
   - 修复 `0028-tb321fu-xnu-postvm-log-marker.patch`（`arm_init.c`）：修复环尾接近 `capacity` 回绕时 `ring[12 + start + index]` 越界写穿 2 MiB 缓冲区的问题，改为逐字节 `start = (start + 1u) % capacity`，并通过 ASan+UBSan 主机测试验证。
   - 明确内存所有权与缓存一致性链：`BootShim` (`dc civac` + `dsb sy`) → UEFI (`MemoryMapLib` `UNCACHED_UNBUFFERED_XN` + `RamoopsAppend` `dsb sy`) → `DarwinEnter` (清 D/I-cache + 关 MMU) → XNU `0027`/`0029` (MMU-off Device-nGnRnE 字节写 + `dsb sy`) → XNU `0028`/`0030` (`ml_io_map` Device-nGnRE 字节写 + `dsb sy`) → Android `console-ramoops-0` / `parse_xnu_early_log.py`。

3. **有界自动恢复（UEFI & XNU — HOST-SOURCE PASS / CI & DEVICE PENDING）**：
   - 修复 `0014-tb710fu-panic-cdc-persist.patch`：`panic_spin_forever()` 中的 `PSCI SYSTEM_RESET` 原先嵌套在 `#if defined(XNU_TB710FU_CDC)` 内部，导致关闭 CDC 的 `xnu-early-minimal` 在任何 panic 后进入死循环；现已移出 CDC 宏外，确保 `XNU_TB710FU_EARLY_LOG=1` 下所有 panic 必走 `dsb sy` + `0x84000009` 热复位。
   - 修复 `0005-unixnu-skip-second-menu.patch`：默认入口 `UniXNUBootEntry` 返回失败或配置为空时，不再停在无超时的菜单循环（`HasInput=TRUE` 时 `RemainingMs=-1`），改为等待 2s 后调用 `gRT->ResetSystem(EfiResetCold, ...)`。
   - 修复 `0002-simplefb-tb321fu-diag.patch`：`BootShim.S` `_Dead` 改为 `dsb sy` + `PSCI SYSTEM_RESET`。

4. **B3（最终候选构建门禁 — GATE READY / CANDIDATE BUILD BLOCKED）**：
   - `scripts/build_boot_payload_candidate.py` 新增 `--stage provisional|final` 与 `upstream_provenance`（记录 `upstream.lock.json` 与自动恢复源码 SHA-256）：在 `--stage final` 下强制校验 `MH_FILESET`（禁止 `native-only` `MH_EXECUTE`）、B1/B2 内核 marker 链接、A2 配对 live-FDT provenance 与 `verify_adt` 无 768 GiB 占位通过；未满足任何一项即拒绝生成最终候选。
   - **B3 当前仍 BLOCKED**：需先在真机捕获两份一致的 `Y7FDTDMP` live-FDT（解阻 A2），并在 CI 重新构建包含本轮修复的 UEFI 与 `prelinked` `kernel.macho`，再以 `--stage final` 生成新的 B3 候选。

5. **主机侧验证结果（全部 PASS）**：
   - `python3 scripts/check_harness.py`（PASS）
   - `python3 -m unittest discover -s tests -p 'test_*.py' -v`（59/59 PASS，含 `test_b3_candidate_gates.py` 与 `test_adt_verifier.py` 新增真实生成 ADT 兼容测试）
   - `tests/test_packed_data_ramdisk.py`（227 checks）、`tests/test_mailbox_bounds.py`（57 checks）、`tests/test_darwinboot_lzma_parser.py`、`tests/test_builder_reproducibility.py`（112 checks）、`tests/test_r1_provisional_candidate.py`（69 checks）、`tests/test_uefi_ramoops_writer.py`、`tests/test_xnu_early_log_marker.py`（68 checks，ASan+UBSan）、`tests/test_xnu_early_log_parser.py`（52 checks）、`tests/test_capture_pstore_after_boot.sh`（101 checks）、`check-board.py`（PASS）、4 项 C ASan+UBSan 主机测试（PASS）。
   - `.github/workflows/preflight.yml` 已同步纳入 `test_b3_candidate_gates.py`、`test_packed_data_ramdisk.py`、`test_mailbox_bounds.py`、`test_builder_reproducibility.py`。

## 唯一主线与下一步

1. 等待 `TB321FU XNU early-minimal native build`（run `51354361795`）完成并重新触发被取消的 `TB321FU UEFI Build`（`uefi.yml`），确认两项最新 CI 构建 PASS 并拉取产物核对 SHA-256。
2. 经用户从 TB321FU UEFI `Tools -> Send live FDT (raw QR)` 连续两次导出原始 live-FDT 并用 `scripts/fdt_dump.py --wrap-raw` 封装校验，解阻 A2 真实 bank 与 `/reserved-memory` 输入；不得使用 768 GiB 占位或推测连续 12 GiB 布局。
3. 待 A2 实机 FDT 与更新后的 UEFI / `prelinked` `kernel.macho`（`macos-prelink.yml` 另行确认后执行）就绪，再执行 `build_vendor_boot_b.py --live-fdt ... --live-fdt-2 ...` 与 `build_boot_payload_candidate.py --stage final` 生成 B3 候选。

---

# 历史执行快照（2026-12-23 13:50 +0800）

此前 HEAD：`e5e1eab0342a451934343ed47f7fdbd3c9e316df`。

- XNU native run `51242406408` 已真实执行编译，但失败。失败点并非缺少内核源码或编译器：第一次 bootstrap 链接缺少 `_corecrypto_kext_start` 是预期的编译记录生成阶段；随后 CoreCrypto 两个 archive 均构建成功（529 个 C 源文件、0 failures）。最终第二次 XNU 构建被上游脚本的安全前置条件拒绝：`XNU_BOOT_PROGRESS=1` 要求同时启用已审计 UFS、owner-root audit 和 source-corecrypto；而 `xnu-early-minimal` 明确禁用 UFS/owner-root，因此 profile 配置自相矛盾。
- 已修复：`profiles/xnu-early-minimal/configs/xnu-early-minimal.config` 将 `CONFIG_XNU_BOOT_PROGRESS` 设为 `n`；`tools/ci_kernel.py` 的 profile 校验同步要求该存储依赖的 boot-progress 子系统关闭，但仍强制保留 `XNU_TB710FU_EARLY_LOG=1`；README 解释二者区别。三个提交依次为 `86a52b3b`、`cdc8e6d2`、`e5e1eab0`。
- 新 XNU native run `51259877259` 已由修复后的 HEAD 触发，当前 `pending`，尚无 job 日志或产物；不能判定 PASS。
- UEFI INF 修复后的 run `51242048628` 第一次尝试未得到有效构建（firmware job cancelled）。已重跑该 firmware job（attempt 2），目前 run 为 `pending`，尚无 job 日志或产物；不能判定 PASS。
- XNU 失败 artifact 已下载并检查：CoreCrypto 两个 archive 构建报告均显示 529 C sources、0 failures；原始失败是 profile 将 storage-dependent boot-progress 与 headless/no-UFS 组合。artifact 不包含有效 `kernel.macho`，不可注册为启动组件。
- Preflight run `51242406281` 仍为此前的 SUCCESS，但不覆盖上述编译失败，也不代表设备启动。
- 未下载 IPSW、KDK、rootfs 或其他大型系统资产；未连接/重启设备，未执行 ADB/Fastboot，未写入分区。

## 当前唯一主线

1. 等待并检查 XNU run `51259877259` 与 UEFI run `51242048628` attempt 2；只在真实 build step 成功、产物存在且 provenance/SHA-256 一致时登记构建 PASS。
2. 若 XNU 再失败，按新的首个真实失败点继续最小修复；不要为了让 CI 变绿而启用 UFS/owner-root，也不要把 native-only 当作 prelinked kernel。
3. 两项构建都通过后，再从用户本地六组件 SHA-256 缓存生成启动候选；不得重复下载 system-root 等大体积资产。
4. 只有候选校验、A2/B1/B2 硬件证据门槛及自动恢复门槛全部通过，并经用户授权后，才考虑零分区写入的临时启动。禁止 flash/erase/分区写入。

---


状态快照：2026-12-23 组件化产物与缓存基线完成后。
当前执行代码基线（不含本交接快照提交）：b061e62b132d34573053755af08f53de519ab016。

## 当前状态摘要

## 2026-12-23 latest execution snapshot

- 当前 main HEAD：`b061e62b132d34573053755af08f53de519ab016`。
- UEFI INF 修复：`e4f4a5116cfc88222b172f79983229a90cb331cf` 已将非法的 `[Constructor]` section 改为 `[Defines] CONSTRUCTOR = ...`。修复后 UEFI Actions run `51242048628` 已创建，但最新查询仍为 `queued`，尚无构建日志/产物，不能判定 PASS。
- Preflight：`51242406281` 对 `b945c3d91667e27cc4361407e33102f21b6c2feb` 完成 SUCCESS；所有步骤 PASS，包括 harness、component cache、candidate builder syntax、ADT/FDT/DRAM、CPU/timebase、UEFI board checks、ASan/UBSan PSCI/ramoops/input tests、XNU marker/parser tests、pinned UniXNU profile config 和 shell syntax。
- XNU native-only：为明确 native-only 的验收证据，在 `port/tb321fu/profiles/xnu-early-minimal/README.md` 增加了产物与 provenance 验收要求（commit `b945c3d9`），触发 XNU workflow run `51242406408`；最新状态 `pending`，尚无 job/日志，不能判定 kernel build PASS。该 workflow 的构建命令为 `ci_kernel.py native --device profiles/xnu-early-minimal`，使用 `--skip-prelink`，不下载 IPSW/kernelcache。
- 启动候选：`scripts/build_boot_payload_candidate.py` 当前明确把输出标记为 `candidate_class=provisional-host-verified-not-for-device`、`device_boot_allowed=false`，并保留 A2（DRAM/ADT 与 ramoops 映射）、B1/B2（XNU entry/early-log）阻塞项。即使候选能在主机生成，也不得用于设备启动，必须先解决这些阻塞并重新构建。
- 自动恢复：源码具备 UEFI ResetSystem/PSCI SYSTEM_RESET、XNU early trap/panic SYSTEM_RESET 和阶段检查点机制；但 `tb321fu-early-reset=1|2` 检查点复位是 opt-in。源码/host tests 不等于端到端 USB 自动恢复已验证。RECOVERY.md 已修正文案：长按电源键属于人工紧急恢复，不满足无人值守自动恢复门槛。
- 设备安全：本轮没有连接设备、执行 ADB/Fastboot、重启或写入分区；未下载 IPSW、KDK、rootfs 或其他大型资产。
- 唯一下一步：等待 UEFI run `51242048628` 和 XNU native run `51242406408` 完成；读取 job logs 与 artifacts，分别确认真实编译结果。UEFI 若失败，按首个实际编译错误最小修复；XNU 若成功，再决定下一阶段候选依赖，不能越过 A2/B1/B2 安全门槛。


## 2026-12-23 build-gate revalidation

- 最新主线提交：`e4f4a5116cfc88222b172f79983229a90cb331cf`，修复 `Tb321fuResetSystemLib.inf` 中非法的 `[Constructor]` section，改为 EDK II INF 规范的 `[Defines] CONSTRUCTOR = Tb321fuResetSystemLibConstructor`。
- 修复前 UEFI Build run `51240829127` 在 `Build TB321FU source-only UEFI firmware` 阶段失败，日志明确报 `Constructor is not a valid section name`。这是 INF 解析错误，不是固件成功证据。
- 最新 Preflight run `51240829181` 对提交 `4ac78d6247f684b4880e1194462e07ba5aabb404` 全部 PASS，包含 component-manifest builder syntax check、组件缓存测试、ADT/FDT、CPU/timebase、PSCI/ramoops/XNU early-log、UniXNU config 与 shell syntax。
- INF 修复已提交到 main，但该 GitHub API 提交未触发新的 Actions run；因此修复尚未由固件构建器验证。必须在 GitHub Actions 中对 UEFI Build workflow 使用最新 main 手动重跑，确认 source-only build 与 LZMA variant 结果。
- 当前没有可确认的 XNU native build PASS；旧 native run `51234593181` 未提供已完成的成功 job 证据。需要在修复后的主线提交上执行/重跑 native-only XNU workflow，且不得启用 strict prelink 或触发 IPSW/KDK/kernelcache 大型下载。
- 完整 boot candidate 尚未由本地六组件缓存实际生成；CI Preflight 只验证打包器语法和组件工具测试。候选必须另行生成并核对六项组件来源、大小、SHA-256、输出 SHA-256 与 96 MiB ABL 限制。
- 自动恢复目前只有源码/设计层证据。候选生成后必须静态确认 UEFI 超时/异常及 XNU early exception/panic/checkpoint 均有有界 PSCI SYSTEM_RESET 回 Android USB 可识别状态，再由本地主机校验后执行既有授权范围内的零写入 `fastboot boot`。未满足前不得上机。
- 本次仅修改仓库 INF 与交接文档；未下载大型系统资产、未连接/重启设备、未执行 fastboot、未写入任何分区。


- 本轮新增组件化构建产物规范：[docs/COMPONENT_ARTIFACTS.md](docs/COMPONENT_ARTIFACTS.md)。
- 新增本地工具：[port/tb321fu/tools/component_bundle.py](port/tb321fu/tools/component_bundle.py)，支持独立登记/更新 UEFI、UEFI FD、UEFI DTB、XNU kernel、system-root、Data seed、ADT 和 boot-config；按 SHA-256 内容寻址缓存；验证文件大小与哈希；将选定组件 materialize 到 staging 目录。
- 缓存默认目录为仓库根目录 `.local/tb321fu/`，已加入 Git 忽略规则。系统镜像、Data seed 和其他大型/私有资产不会提交到仓库。
- 已将组件化原则写入 [docs/DEVELOPMENT_PRINCIPLES.md](docs/DEVELOPMENT_PRINCIPLES.md)，并在 README 文档导航中加入组件规范。
- `scripts/build_boot_payload_candidate.py` 已接入组件清单模式：`--components-manifest .local/tb321fu/manifest.json` 会自动解析 UEFI、packed vendor_boot_b、vendor report、prelinked kernel、ADT、Data seed 六项输入，校验 SHA-256/文件大小/board/profile/artifact_type，并将组件版本和哈希写入候选 manifest。旧逐路径模式保留兼容。
- 当前构建工作流原本已分离：UEFI、XNU kernel、macOS userdata 各自独立构建。system-root 当前由 macOS userdata 工作流构建，Data seed 是另一个组件；修改内核或 UEFI 不应触发重新获取 system-root。
- 本轮未下载 IPSW/rootfs/KDK 或其他大型资产；未执行 ADB/Fastboot、设备启动、重启或任何分区写入。
- system-root 不进入 fastboot boot v4 候选包；它仍作为独立系统卷资产缓存，避免每次内核/UEFI 更新都重打包大镜像。

## 本轮验证

- GitHub Actions Preflight：[run 51237759467](https://github.com/ainexur68/y700-macos/actions/runs/51237759467)，对应 HEAD `4ac5ef20`，整体 SUCCESS。
- 新增的 `test_component_bundle.py` 在 Preflight 中执行并 PASS；覆盖 add/verify/materialize、内容更新保留旧对象、哈希损坏、board mismatch、缓存路径逃逸等情况。
- Preflight 其余既有检查也全部 PASS，包括 harness、ADT/FDT、CPU/timebase、UEFI board/memory、PSCI/ramoops/XNU early log、UniXNU configure 和 shell syntax。
- UEFI Build run 51237701940（HEAD `5221048f`）仍 pending，尚无 job 结果；旧 UEFI run 51235617147（HEAD `6cd04ab0`）仍 in progress。它们不影响本轮组件缓存 Preflight 结论。
- XNU native run 51234593181 已 cancelled，不能作为 kernel build PASS 或 FAIL 证据。

## 组件缓存使用入口

从仓库根目录执行：

```bash
python3 port/tb321fu/tools/component_bundle.py add --manifest .local/tb321fu/manifest.json --name uefi --file <UEFI启动镜像> --version <构建版本> --source-commit <仓库commit>
python3 port/tb321fu/tools/component_bundle.py add --manifest .local/tb321fu/manifest.json --name kernel --file <kernel.macho> --version <native-only或prelinked版本> --artifact-type <native-only或prelinked>
python3 port/tb321fu/tools/component_bundle.py add --manifest .local/tb321fu/manifest.json --name system-root --file <userdata-root.img> --version macos-27.3-26C5035r
python3 port/tb321fu/tools/component_bundle.py verify --manifest .local/tb321fu/manifest.json
python3 port/tb321fu/tools/component_bundle.py materialize --manifest .local/tb321fu/manifest.json --output .local/tb321fu/staging
```

第一次登记某组件会复制进本地缓存；以后只需登记发生变化的组件。更新同名组件不会删除旧 SHA-256 对象。system-root 只在首次准备或系统版本变化时获取。

## 本轮打包器集成状态

- 新入口：`python3 scripts/build_boot_payload_candidate.py --components-manifest .local/tb321fu/manifest.json --mode embed --output-dir .local/tb321fu/candidates/current`（另需 mtools 与 TianoCompress）。
- 清单必须有 `uefi`、`vendor-boot`、`vendor-report`、`kernel`、`adt`、`data-seed`；kernel 必须标记 `artifact_type=prelinked`。vendor report profile 必须与 bundle profile 一致。
- 构建器只在本机读取本地缓存，不下载文件、不执行设备命令；输出仍标记为 host candidate，不等同于真机启动通过。

## 下一步唯一建议

在用户本地有齐全的六项缓存组件后，执行一次 `--components-manifest` 主机侧构建，并核对候选 manifest 的组件来源和输出 SHA-256；如本地尚未登记 vendor_boot/vendor-report，只需从现有已生成产物登记这两项，不需重建系统镜像。随后再把 `build_vendor_boot_b.py` 的上游输入（stock vendor_boot、prelinked kernel、Data seed）也接入清单模式，但它当前 synthetic DTB 路径仍 fail-closed，不能因此声称可重新生成完整 vendor payload。

## 历史交接

此前详细的 Y7-ADT / Y7-MEM / Y7-PSCI / Y7-LOG / Y7-XNU 技术状态快照见 [docs/archive/HANDOFF-20261223-pre-review.md](docs/archive/HANDOFF-20261223-pre-review.md)。该归档用于追溯；其中旧 HEAD、旧 CI run 和旧“下一步”不覆盖本文件当前快照。
