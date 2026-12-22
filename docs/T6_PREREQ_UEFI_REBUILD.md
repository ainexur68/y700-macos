# T6 前置：用 T2 收紧后的 `0006` 重建 UEFI 并核对补丁序列与产物哈希

- **日期**：2026-12-22
- **状态**：PASS（CI 构建 + 主机侧产物核对；无任何设备操作、无分区写入、未执行 `fastboot`/`adb`）
- **基线**：起始/结束仓库 HEAD `1bc9bf19d3beb0097741d882dde7972821948d3c`（`main`）；推送到远端 `main`：`d7ef63cf8439f1e2e3ce049ee46e21d25f36e6eb..1bc9bf19d3beb0097741d882dde7972821948d3c`
- **CI run**：
  - `TB321FU UEFI Build`：**`51007488053`**（`headSha=1bc9bf19…`，`completed/success`，`firmware` job `157475209710` 4m8s）
  - `TB321FU Preflight Checks`：**`51007488014`**（`headSha=1bc9bf19…`，`completed/success`）
- **证据等级**：S0（补丁/配置源码）+ S1（CI 构建产物、哈希、回读/主机测试）。**不产生** S2 及以上设备证据；`hardware_boot_verified=false`、`hardware_tested=false`。

## 1. 结论

已用 T2 收紧后的 `0006-unixnu-ramdisk-embedded-payload-mailbox.patch` 在云端重建 UEFI：

- CI `Check firmware patches against pinned sources` 步骤成功；`0003/0005/0006`（UniXNU）、`0001/0002`（uefi-sheng）以及 LZMA 变体的 DarwinBoot `0002/0004` 全部 `git apply --check` 通过，并在实际构建中 cleanly 应用。
- 新 LZMA 启动镜像为 `inputs/ci/uefi-51007488053/tb321fu-uefi-lzma-boot.img`，3,153,920 B，SHA-256 `2e5afcbe471ef29e0591cf2bd80f1973db150cedb9be4e7e5496babc4b5095d8`；替代仍带 T2 前 consumer 的旧镜像 `8c2c283a…7f47`。
- 新构建的 `UniXNURamDiskDxe.efi` 在 `firmware.log` 中由修改后的 `UniXNURamDiskDxe.c` 重新编译并链接到 `75CA63AD-FBAE-4A06-92A0-F937C671251D` 模块；11 个必需模块检查通过（`firmware-preflight.log`: `required_fv_modules=11`, `result=PASS`）。
- 现有 `inputs/candidates/stage2-packed/*` 仍是基于旧 UEFI `8c2c283a…` 构建的产物，**不得**当作 T2 收紧后的固件候选；T6 构建完整 `default="xnu"` 候选时必须改用本次新 UEFI。
- 本次未连接设备、未执行 `default="xnu"` 测试、未运行 `fastboot boot`、未写入任何分区。

## 2. 补丁序列核对

### 2.1 仓库补丁与收紧检查

| 项目 | 值 |
|---|---|
| `port/tb321fu/firmware/patches/0006-unixnu-ramdisk-embedded-payload-mailbox.patch` | 11,406 B，SHA-256 `69b5b3dc61d762f1f58392f3a2f990e8c3ba8a3611b7fe04e3371f18887636ff` |
| T2 consumer 契约 | 含 `PAYLOAD_WINDOW_BASE 0xAC400000ULL`、`PAYLOAD_WINDOW_BYTES 0x04000000ULL`、`PACKED_MAX_CHUNKS 1024U`、`ValidatePayloadMailbox`、`ValidatePackedTable`；不再含 `256ULL * 1024 * 1024` 上限 |
| 主机测试回归 | `python3 tests/test_mailbox_bounds.py` → `PASS: 57 mailbox boundary checks` |
| T6 前置回归 | `python3 tests/test_packed_data_ramdisk.py` → `PASS: 226 packed data ramdisk checks`（未设 `TB321FU_DARWINBOOT_DIR` 时跳过 C 解析器组） |

### 2.2 CI `check-patches` 步骤日志

来自 `gh run view 51007488053 --log`（日志副本 `/tmp/run51007488053.log`，未入库）：

- `Check firmware patches against pinned sources`（step 6）成功，命令为
  `python3 tools/ci_firmware.py check-patches`（LZMA 参数为空）；日志显示：

```text
+ git -C .../.work/UniXNU apply --verbose --ignore-whitespace --check \
    .../0003-unixnu-menu-tools.patch .../0005-unixnu-skip-second-menu.patch \
    .../0006-unixnu-ramdisk-embedded-payload-mailbox.patch
Checking patch package/UniXNUPkg/Library/UniXNULib/Config.c...
Checking patch package/UniXNUPkg/Library/UniXNULib/Main.c...
Checking patch package/UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.c...
Checking patch package/UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.inf...
+ git -C .../.work/uefi-sheng apply --verbose --ignore-whitespace --check \
    .../0001-simplefb-validate-region-and-propagate-gop-errors.patch \
    .../0002-simplefb-tb321fu-diag.patch
Checking patch Silicon/Silicium/SiliciumPkg/Drivers/SimpleFbDxe/SimpleFb.c...
Checking patch BootShim/BootShim.S...
Checking patch Silicon/Silicium/SiliciumPkg/Library/BootManagerLib/BootManager.c...
Checking patch Silicon/Silicium/SiliciumPkg/Library/FrameBufferSerialPortLib/FrameBufferSerialPortLib.c...
Checking patch Silicon/Silicium/SiliciumPkg/Sec/AArch64/ArchSec.c...
```

- `Build TB321FU source-only UEFI firmware`（step 8）与 `Build TB321FU LZMA UEFI variant`（step 9）实际应用补丁均成功：
  - UniXNU：`0003`、`0005`、`0006` 均为 `Applied patch ... cleanly.`（含 `UniXNURamDiskDxe.c` / `.inf`）；
  - uefi-sheng：`0001`、`0002` 的 5 个目标文件均 cleanly 应用；
  - LZMA 变体额外应用 `0002-darwinboot-lzma-kernel.patch`、`0004-darwinboot-handoff-stages.patch`（`DarwinBoot.c`/`Entry.s` cleanly）。

### 2.3 构建日志与锁定版本

| 文件（本地归档于 `inputs/ci/uefi-51007488053/`） | 大小（B） | SHA-256 |
|---|---:|---|
| `build-firmware.log` | 1,532 | `5e3ff7b7a07af1068c490e4d804189ceec9255ac392823a85b20d8345ebc7310` |
| `logs/firmware.log` | 2,181,347 | （见本地文件；含 `UniXNURamDiskDxe` 重新编译/链接记录） |
| `logs/firmware-preflight.log` | 188 | 内容：`{"hardware_qualified": false, "memory_regions": 50, "memory_table_sha256": "d5097c82…b4ae", "required_fv_modules": 11, "result": "PASS"}` |
| `upstream.lock.json` | 673 | 构建仍使用 UniXNU `0c1bac3d51a3009dca1708b15a5198f4b43d057a`、uefi-sheng `66421cb7bb5694843aec8de1ca3d1de4c20cca38`、DarwinBoot `5243c68ec332a227fe3680cd5da6d5a0e127035c` |

`ci_firmware.py` 的 `firmware-result.json` 本身只记录产物与必需模块，**未写入**补丁名/目标/SHA（`firmware/patches/README.md` 的该句与实现不一致）；本次补丁序列证据以 CI `check-patches`/实际 apply 日志和仓库补丁哈希为准，列为元数据缺口（未在本任务修改工具）。

## 3. 新产物哈希

| 产物 | 大小（B） | SHA-256 | 对应旧产物（`uefi-50984400316`） |
|---|---:|---|---|
| `SILICIUM_UEFI.fd` | 3,145,728 | `61c27752eb75088da49b1572175bcfefcf12163184da5dfc16c8736f7882a8b2` | 未保留本机旧基础 FD 副本（旧目录仅归档 boot json/镜像；旧 LZMA boot json `kernel_sha256=dd1772a2…`） |
| `SILICIUM_UEFI_LZMA.fd` | 3,145,728 | `b3bde911c102dc811c0663e35eda73ab63eaeffe5f38c9270475b4dbf8c8a5fb` | 旧 LZMA boot json `fd_sha256=b68ab47d…` |
| `tb321fu-uefi-boot.img` | 3,153,920 | `1a894bc3ea80dee9a76b08d9700d248c9a994ff97e2784611cc9a8734234b497` | — |
| `tb321fu-uefi-lzma-boot.img` | 3,153,920 | `2e5afcbe471ef29e0591cf2bd80f1973db150cedb9be4e7e5496babc4b5095d8` | `8c2c283a4a8cd6614af5e241883cb49e784314001fa71c416be783fbcebe7f47` |
| `tb321fu-uefi-boot.json` | 641 | `edeb9c73acd12a49bb0300cc4a5756230822861a620a112cb5d131d4aaa7accd` | — |
| `tb321fu-uefi-lzma-boot.json` | 641 | `6a9c229895ff20cb8b57188520c88d89f2a82256d8a86a624bd353ab851fae9e` | 旧 `kernel_sha256=dd1772a2…` |
| `firmware-result.json` | 2,242 | `b37ccf49a0ca782b18ee9abcba95d905d3b4a7826cae0cbbd358461266143997` | — |
| `status.json` | 49,798 | `a0dedf62007eb1bfa7ca0dd76dab8244eef609593693a37ddbe84c609cbaf8c7` | — |

关键交叉核对：

- `firmware-result.json`：`bytes=3145728`、`sha256=61c27752…a8b2`（与 `SILICIUM_UEFI.fd` 一致）、`uefi_source_commit=66421cb7…`、`framework_commit=0c1bac3d…`、`required_modules=11`。
- `tb321fu-uefi-lzma-boot.json`：`image_bytes=3153920`、`image_sha256=2e5afcbe…95d8`、`fd_sha256=b3bde911…a5fb`、`kernel_sha256=b5b8c575de825e3e1d0cefa5338500117d8d05914a887c8e9fa31f3f87b459db`、`ramdisk_bytes=0`、`header_version=4`、`text_offset=0x0`、`arm64_flags=0xa`、`signature_size=0`、`hardware_tested=false`。
- 新旧 LZMA 启动镜像大小同为 3,153,920 B、头部 `ANDROID!`、header_version 4、kernel_size 3,146,384 B 相同，仅固件字节随 `0006` consumer 收紧变化。
- 本地归档命令：`gh run download 51007488053 --repo ainexur68/y700-macos --name tb321fu-uefi-51007488053 --dir inputs/ci/uefi-51007488053`（`inputs/` 被 `.gitignore` 排除）。

## 4. 验证命令与结果

| 检查 | 命令 | 结果 |
|---|---|---|
| T2 主机边界测试 | `python3 tests/test_mailbox_bounds.py` | 退出码 0，`PASS: 57 mailbox boundary checks` |
| T6 前置 ADT/packed 契约 | `python3 tests/test_packed_data_ramdisk.py` | 退出码 0，`PASS: 226 packed data ramdisk checks` |
| CI Preflight | run `51007488014` | 退出码/结论 success（含 board overlay、ASan/UBSan host tests、UniXNU board config、shell syntax） |
| CI UEFI Build | run `51007488053` | 退出码/结论 success（`check-patches`、基础 UEFI、LZMA 变体、collect、upload、release） |
| 本地产物哈希 | `sha256sum inputs/ci/uefi-51007488053/*` | 与 `firmware-result.json` / `*-boot.json` 字段一致 |

**未运行**：没有连接/探测设备，没有 `adb`/`fastboot`，没有 `default="xnu"` 启动测试；没有在本地 WSL 直接编译 EDK2（本机无固定 pinned checkouts 与 macOS CLANGPDB/mtools 完整工具链，故采用 CI）。

## 5. 残余风险与下一步

1. **候选尚未重建**：`inputs/candidates/stage2-packed/` 仍是旧 UEFI `8c2c283a…` 的产物；T6 必须用新 UEFI `2e5afcbe…` 重建 `default="xnu"` 候选并重跑 payload/FAT/manifest/ABL 限制的主机验证。
2. **无设备证据增量**：新 UEFI 虽已编译并含收紧后的 consumer，但尚未实机热启；证据等级仍为既有阶段 2B 的 `device-UEFI-verified`，不能由 CI 绿灯推断 DarwinBoot/XNU。
3. **元数据缺口**：`firmware-result.json` 未记录固件补丁 SHA/列表，建议后续独立任务补齐（不阻塞本次补丁日志核对）。
4. **下一步（唯一最小任务）**：按 `docs/T5_XNU_LOG_SINK_EVALUATION.md` 的结论先完成 XNU 早期日志落点方案的主机侧实现/校验，再进入 T6 完整候选重建；在任何设备测试前仍需用户单独确认 T7。
