# A3 — DarwinBoot LZMA parser 测试修复（主机侧）

- **日期**：2026-12-22
- **状态**：PASS（主机侧）
- **任务**：`docs/AGENT_EXECUTION_PLAN.md` Batch A3；不删断言、不跳过测试、不碰设备
- **基线**：`main`，本报告所在 commit；证据等级 S0/S1

## 1. 缺口复现（保留在案）

对 pinned DarwinBoot `5243c68e…` 应用 `0002-darwinboot-lzma-kernel.patch` 后，`Test/test-kernel-parser.py` 编译失败（本机 GCC 13/14，`clang` 以 gcc 代理）。完整错误要点（`RETURN_STATUS`/`EFIAPI`/`IN`/`OUT` 未定义导致 `LzmaUefiDecompressGetInfo/LzmaUefiDecompress` 原型与 `ExpandLzmaKernel` 定义全部解析失败）：

```text
parser.c:65:1: error: unknown type name ‘RETURN_STATUS’
parser.c:65:22: error: expected ‘=’, ‘,’, ‘;’, ‘asm’ before ‘LzmaUefiDecompressGetInfo’
parser.c:82:3: error: unknown type name ‘IN’
parser.c:111:3: error: unknown type name ‘OUT’
```

根因：该 harness 从 `DarwinBoot.c` 截取 `[typedef struct { … STATIC EFI_HANDLE)` 与
`[ParseKernelHeader … AdtNode)` 两段；0002 恰好把 `RETURN_STATUS EFIAPI LzmaUefiDecompressGetInfo/Decompress` 原型与 `IsLzmaKernel/ExpandLzmaKernel` 定义插入这两段之间/之内，且 `ExpandLzmaKernel` 依赖 `KERNEL_LIMIT`、`AllocatePool/FreePool` 与 EDK2 LZMA 库符号，均不在 harness preamble 内。未打补丁的基线该测试仍 PASS（CI kernel job 用未打补丁的 pinned DarwinBoot，不受影响）。

## 2. 交付（最小修复，替代 harness）

新增 `tests/test_darwinboot_lzma_parser.py`：不修改 pinned 上游测试，而是按 `TB321FU_DARWINBOOT_DIR` 指向的已打 0002 补丁 checkout 提取补丁后的 `IsLzmaKernel`、`ExpandLzmaKernel`、`ParseKernelHeader/ParseKernel`，用完整 preamble（`RETURN_STATUS/EFIAPI/IN/OUT/VOID/KERNEL_LIMIT` 等）与确定性 stub（EDK2 LZMA 两个入口 + 池分配器 + 失败注入）在主机编译并运行：

- **LZMA 探针**：合法头（0x5D + 字典 0x01000000）通过；NULL、<21 字节、首字节错、字典 `<0x8000` / `>0x40000000` 拒绝；
- **ExpandLzmaKernel**：成功路径（含 `release` 归还后分配平衡为 0）；GetInfo 失败 → `EFI_COMPROMISED_DATA`；目标 0 / 超过 `KERNEL_LIMIT(256 MiB)` → `EFI_BAD_BUFFER_SIZE`；Decompress 失败 → `EFI_COMPROMISED_DATA` 且不泄漏；scratch 分配失败 → `EFI_OUT_OF_RESOURCES` 且 destination 已释放；所有路径 `g_alloc_balance==0`；
- **ParseKernel**：upstream 风格 MH_EXECUTE fixture（arm64/arm64e 子类型、malformed ranges、entry 越界、截断）全部保持原有断言语义。

## 3. 验证

| 命令 | 结果 |
| --- | --- |
| `TB321FU_DARWINBOOT_DIR=/tmp/t4-darwinboot python3 tests/test_darwinboot_lzma_parser.py`（0002 已应用） | 退出码 0，`PASS: 27 patched DarwinBoot parser/LZMA checks` |
| 不设 `TB321FU_DARWINBOOT_DIR` 运行 | `SKIP`（干净跳过，不伪造通过） |

本机 `/tmp/t4-darwinboot` 为 pinned DarwinBoot `5243c68e…` + 仓库 `0002/0004` 补丁的工作副本（`inputs/`、`/tmp` 均不入库）。未修改设备侧任何文件；证据等级 S0/S1。
