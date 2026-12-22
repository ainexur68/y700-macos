# T3 — 候选构建工具可复现性

> **状态**：PASS（主机侧）。未连接设备，未执行 `fastboot boot`，未下载任何大体积资源。
> **基线**：起始 HEAD `3ec94a4dbcf9835c4238a6ab34b81a7db8a1ed8b`；任务范围按 `docs/AGENT_EXECUTION_PLAN.md` §3 T3。

## 1. 目标与结论

- 移除了构建脚本对 `/tmp/mtools-root/usr/bin` 与
  `/tmp/edk2-basetools/.../TianoCompress` 的硬编码依赖。
- 工具按 **CLI 参数 → 环境变量 → PATH** 顺序解析；缺失或不可执行时立即
  `REFUSED:` 失败，不生成候选或 manifest。
- Manifest 记录工具路径、版本输出、二进制 SHA-256（以及构建平台的
  Python/OS 信息）、输入与输出的大小及 SHA-256。
- 重复构建稳定：同一输入与同一工具版本下，probe 与 hold 候选镜像（含
  `payload-hold.fat` 与 `UNXNFAT1` packed 数据）逐字节一致。
- 发现并修复了 hold 构建原有的非确定性来源：`mcopy` 会把源临时文件的
  mtime 写入 FAT 目录项，旧脚本每次构建生成新的临时文件且未固定 mtime，
  导致 `payload-hold.fat` 与候选镜像哈希随构建时间变化（此前两个
  `-50974508900` manifest 中 hold FAT 哈希不同即由此产生）。

## 2. 工具解析规则

新增共享模块 `scripts/build_tools.py`：

| 工具 | CLI 参数 | 环境变量 | PATH 名称 |
|---|---|---|---|
| mtools 目录（`mtype`/`mcopy`/`mdir` 等） | `--mtools-bin DIR` | `TB321FU_MTOOLS_BIN` | 按各工具名查找，需全部存在 |
| TianoCompress | `--tiano FILE` | `TB321FU_TIANO_COMPRESS` | `TianoCompress` |
| FAT 时间戳 | `--source-date-epoch SEC` | `SOURCE_DATE_EPOCH` | —（默认 `315532800`，即 1980-01-01T00:00:00Z） |

解析规则：

1. 显式 CLI 路径存在但不是文件/不可执行，或环境变量指向的路径无效时直接失败，
   不静默回退到 PATH 或其他目录。
2. `--mtools-bin` / `TB321FU_MTOOLS_BIN` 必须是目录，且调用方所需的每个
   mtools 可执行文件都存在；错误信息列出缺失项。
3. PATH 模式下，mtools 所需的每个工具都必须能解析；任一缺失即失败并提示
   传入 `--mtools-bin`、设置 `TB321FU_MTOOLS_BIN` 或安装 mtools。
4. TianoCompress 缺失时提示传入 `--tiano`、设置 `TB321FU_TIANO_COMPRESS`
   或将其加入 PATH。
5. 工具版本通过 `<tool> --version` 采集（`TianoCompress --version` 输出
   `TianoCompress Version 0.1 Developer Build based on Revision: Unknown`；
   mtools 输出 `mtype (GNU mtools) 4.0.43` 及 configure 行）；版本命令失败
   不会伪造版本，记录 `version = "unknown"` 与 `version_rc`。

## 3. 修改文件

| 文件 | 变更 |
|---|---|
| `scripts/build_tools.py`（新增） | `resolve_executable` / `resolve_mtools` / `describe_tool` / `describe_mtools` / `platform_record` / `resolve_source_date_epoch` / `build_tools_manifest` / `ToolError` |
| `scripts/build_boot_payload_candidate.py` | 移除 `--mtools-bin`/`--tiano` 的 `/tmp` 默认值；`mtools()` 改用共享解析；manifest 增加 `build_tools` |
| `scripts/build_embed_probe_candidate.py` | 增加 `--tiano`、`--output-dir`；manifest 增加 UEFI 输入大小、`probe_logical_sha256`、`build_tools`；候选路径支持仓库外输出目录 |
| `scripts/build_embed_hold_candidate.py` | 增加 `--mtools-bin`、`--tiano`、`--output-dir`、`--source-date-epoch`；固定临时配置 mtime 并使用 `mcopy -o -m`；manifest 增加 `base_payload_fat`、`hold_payload_fat`、`source_date_epoch`、`build_tools` 及 UEFI/FAT/candidate 大小与 SHA-256 |
| `scripts/build_vendor_boot_b.py` | 删除 `/tmp/mtools-root/usr/bin` 回退；仅保留显式 `--mtools-bin` 与 PATH 解析 |
| `tests/test_builder_reproducibility.py`（新增） | 静态检查、工具解析单元测试、CLI fail-closed、probe/hold 双次构建哈希稳定性与 manifest 字段检查 |

默认输出目录与默认文件名保持不变（`inputs/candidates` 下原文件名）；新增的
`--output-dir` 仅用于隔离测试/后续构建，不改变既有默认行为。本次未覆盖
本机历史候选镜像与 manifest（`inputs/` 为 gitignore 路径），历史设备证据
哈希保持不变；T6 重建时由新脚本生成带完整工具 provenance 的 manifest。

## 4. Manifest 新增字段概览

- `build_tools.schema_version` = 1
- `build_tools.platform`：`system`、`release`、`machine`、`python`、
  `python_implementation`
- `build_tools.tiano_compress`：`path`、`resolved_path`、`bytes`、`sha256`、
  `version_command`、`version_rc`、`version`、`version_output`
- `build_tools.mtools.tools.<name>`：同上（hold 记录 `mtype`、`mcopy`；
  shared builder 记录 `mdir`、`mtype`）
- `build_tools.source_date_epoch`（hold）
- probe：`base_uefi_boot.bytes`、`probe_logical_sha256`、`candidate.*`
- hold：`base_uefi_boot.bytes`、`base_payload_fat.{path,bytes,sha256}`、
  `hold_payload_fat.{path,bytes,sha256}`、`source_date_epoch`、`config.*`、
  `candidate.*`

## 5. 非确定性来源与修复

- 实验（主机侧，mtools 4.0.43）：对同一 `payload.fat` 连续两次用默认
  `mcopy -o` 写入内容相同的 `unixnu.toml`，源文件 mtime 不同时 FAT 哈希不同；
  使用 `mcopy -o -m` 且把源文件 mtime 固定为同一值后两次结果一致。
- 旧 `build_embed_hold_candidate.py` 在 `TemporaryDirectory` 中新建配置后直接
  `mcopy -o`，目录项时间戳随构建时刻变化；因此旧 manifest 中同一
  `base_payload_fat_sha256` 对应过不同的 `hold_payload_fat_sha256`。
- 修复：配置写入后 `os.utime(cfg, (epoch, epoch))`，`mcopy` 增加 `-m`，
  `epoch` 取 `--source-date-epoch` / `SOURCE_DATE_EPOCH` / 默认 FAT 纪元；
  `run()` 同时固定 `TZ=UTC`、`LC_ALL=C`、`LANG=C`、`MTOOLS_SKIP_CHECK=1`。
- TianoCompress 对同一输入的压缩输出在双次构建中一致（由 probe/hold 候选
  哈希相等验证）。

## 6. 验证

在 WSL2 Ubuntu 24.04 主机执行（无设备操作）：

```bash
python3 -m py_compile scripts/build_tools.py scripts/build_boot_payload_candidate.py \
  scripts/build_embed_probe_candidate.py scripts/build_embed_hold_candidate.py \
  scripts/build_vendor_boot_b.py tests/test_builder_reproducibility.py
python3 tests/test_builder_reproducibility.py
```

结果：编译通过；`tests/test_builder_reproducibility.py` 退出码 0，输出
`PASS: 112 builder reproducibility checks`（约 8.6 秒），覆盖：

1. 静态检查：五个构建脚本均不含 `/tmp/mtools-root`、`/tmp/edk2-basetools`，
   且使用共享解析器。
2. 工具解析单元测试：CLI/环境变量/PATH、缺失目录、部分缺失、空 PATH、版本
   记录、tool SHA-256、`SOURCE_DATE_EPOCH` 默认/显式/环境/非法值。
3. CLI fail-closed：probe 缺失显式 TianoCompress 与空 PATH、hold 缺失/部分
   mtools 目录与空 PATH 均返回非零并给出可操作错误；失败时不创建输出目录。
4. 集成双次构建：使用本机 `/tmp/mtools-root/usr/bin` 与
   `/tmp/edk2-basetools/.../TianoCompress` 显式传入，probe 与 hold 各构建
   两次，候选镜像、hold FAT、packed 哈希及 manifest 中工具/输入/输出字段
   全部一致，退出码 0。

**未运行**：无设备命令；未重新构建完整 `default="xnu"` 候选（属 T6）；
未触碰 `inputs/` 历史候选。

## 7. 残余风险

- 可复现性结论绑定到本次记录的工具二进制 SHA-256 与主机平台
  （见 manifest `build_tools`）；不同 TianoCompress 构建或不同 mtools 版本
  不保证字节相同。
- 工具路径是主机绝对路径，manifest 属于本机构建证据；跨主机复现需先核对
  工具 SHA-256 一致。
- `build_vendor_boot_b.py` 仅移除了 `/tmp` 回退，未纳入共享
  `build_tools.describe_tool` provenance；若后续由它生成需审计的 manifest，
  应单独任务接入。
- 本次只验证主机侧构建与哈希；不提升任何设备证据等级。
