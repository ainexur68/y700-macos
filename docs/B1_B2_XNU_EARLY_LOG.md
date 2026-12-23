# B1/B2 — XNU entry / post-VM 早期日志 marker（主机侧实现）

- **日期**：2026-12-22
- **状态**：PASS（S0 源码补丁 + S1 主机测试/汇编/apply 校验；无设备证据）
- **任务**：`docs/AGENT_EXECUTION_PLAN.md` Batch B1（entry marker）、B2（post-VM 最小日志）；A2 审定依据见 `docs/A2_ADDR_CONTRACT_AUDIT.md`
- **基线**：`main`，本报告所在 commit

## 1. 设计摘要

| 项 | 决策 |
| --- | --- |
| 记录格式 | 定长 42 字节 ASCII：`XNUMARK1 v2 stage=%-6s seq=%02u sum=0x%02x\r\n`；`sum` 为从记录首字节到 `sum=`（含）的逐字节 XOR；`0x` 前缀不参与校验 |
| 阶段/序号 | `entry `(01，B1，MMU-off 汇编)、`postvm`(02，B2)、`kprint`(03，B2)；单调递增、各阶段唯一 |
| 环协议 | 完全镜像 UEFI 生产者：DBGC 头 `{sig 0x43474244, start, size}` @`0xA2000000`，payload @`+12`，容量 `0x200000-12`；fail-closed（sig/start/size 非法即丢弃记录，UEFI 内容逐字节保留）；字节读写（Device-nGnRnE 拒绝非对齐多字节）；UEFI 在 ExitBootServices 前是唯一写者，XNU 之后接续单写者 |
| B1 落点 | `start_first_cpu` 在 `mov x20,x0`/`mov x21,#0` 之后、MMU 开启之前；调用点用 `adr x17,91f; mov x30,x17` 设定物理 resume 地址后相对分支进入 helper；helper 仅用 x9-x16、无栈、无字面量池、无 `adrp`/`bl`、每条路径 `dsb sy; ret`，回绕路径按 UEFI start/size 语义补写 |
| B2 落点 | `arm_init`：`arm_vm_init()` 返回后立即 `postvm`；首个 `kprintf("kprintf initialized\n")` 之后 `kprint`；映射用 `ml_io_map(0xA2000000, 0x200000)`（early io_map 路径，pmap_map_bd default → Device-nGnRE），不使用 `phystokv`；写完 payload 后 `dmb ishst` 再更新头部 |
| 开关 | `XNU_TB710FU_EARLY_LOG=1`（`tb321fu_macos_defconfig` `CONFIG_XNU_EXTRA_CFLAGS` 追加），两个补丁均整体被该宏守卫，其它 profile 不受影响 |
| 补丁 | `port/tb321fu/patches/xnu/core/0027-tb321fu-xnu-entry-log-marker.patch`（start.s）、`0028-tb321fu-xnu-postvm-log-marker.patch`（arm_init.c）；已加入 `patches/xnu/core/series` |

## 2. 验证（全部主机侧）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 补丁对 pinned 源 apply | `TB321FU_XNU_START_S/…_ARM_INIT` 指向 pinned XNU `ac9718fb…` 对应文件，`patch -p1 --dry-run` | 两补丁全部通过（`tests/test_xnu_early_log_marker.py` 内置） |
| 汇编语法/语义 | 提取 0027 追加块，GNU as（aarch64, 2.42）`-march=armv8-a` 独立汇编 + 反汇编复核 | 通过；指令序列与设计一致（物理基址 movz/movk、sig 常量、容量-12、字节拷贝循环、回绕路径、dsb+ret） |
| C 行为仿真 | 测试提取 0028 追加的 C 代码（`dmb ishst` 替换为主机屏障），cc `-Wall -Wextra -Werror` 编译并运行 5 个场景 | 懒映射（ml_io_map 参数 0xA2000000/0x200000）、线性追加、尾回绕（start 37/size=cap、头尾内容按 start 语义）、坏 sig fail-closed、size 超限 fail-closed 全部通过 |
| 静态断言 | `python3 tests/test_xnu_early_log_marker.py` | `PASS: 41 XNU early log marker checks`（记录格式/校验和、asm 约束、hooks 位置、series/defconfig） |

## 3. 已知边界与残余风险

1. **无设备证据（S0/S1）**：entry/post-VM/kprint marker 必须随 CI kernel prelink（需推送触发）产出新 `kernel.macho` 并经 B3 重建候选后，才可能通过 T7 零写入实测产出 R2 证据；本报告不提升任何设备证据等级。
2. `ml_io_map` early 路径依赖 `pmap_map_bd` 时 VA 页表已存在（Apple pre-kprintf 同路径先例，S0 推断）；若实机 panic 在 `pmap_map_bd`，postvm/kprint marker 缺失本身就是定位信息（entry marker 仍会存在）。
3. `arm_vm_init` 的 5 GiB 窗口预计不含 `0xA2000000`（T5 推导），entry marker 用 MMU-off 物理写不受影响；post-VM 映射不依赖 `phystokv`。
4. pstore 可见窗口极短（T1 脚本已按 0.2 s 轮询抓取）；串口位误码与环形旋转照旧，判读必须基于原始 raw。
5. `dram-base/dram-size` 常量问题未修（A2 BLOCKED），与本 marker 无交互（default 属性路径不读 `is_dram_addr`）；仍登记在 provisional 候选 blocker。

## 4. 后续进展（2026-12-23，截至 `77b0dd5`）

1. **`SFLAGS_GEN` 漏转发与早段自动复位修复（`077871d`）**：实测发现 XNU `makedefs/MakeInc.def` 的 `SFLAGS_GEN` 未转发 `CFLAGS_EXTRA` 中的 `-DXNU_TB710FU_EARLY_LOG=1`，导致 `start.s` 中 `0027` entry marker 调用被编空，且 `LowExceptionVectorBase` 全为 `b .` 死循环；已由 `0029-tb321fu-early-sflags-and-trap-reset.patch` 修复，CI `51116968945` 验证链接及实机 55s 自动热复位闭环成功，但 `r1-auto` 实测 `console-ramoops-0` 不存在（`last_size=65`）。
2. **`0027` 非回绕追加偏移与 PSCI `x1-x3=0` 修复（`77b0dd5`）**：发现 `0027` 非回绕分支写入地址误用 `x11`（`start`）而非 `x12`（`size`），且 `0014`/`0029` 调用 `smc #0`（`0x84000009`）未清零 `x1-x3`；已在 `77b0dd5` 修复并触发 CI `51124564023`（`queued`），待完成后重建候选重测以取得 `XNUMARK1 v2` 文本证据。

## 5. Y7-XNU-02 扩展（2026-12-23）

在原有 entry/post-VM/kprint marker 基础上，阶段记录扩展为单调序列：

| Seq | Stage | Call site / semantics |
|---:|---|---|
| 01 | `entry` | `start_first_cpu`，XNU 首个 CPU 入口 |
| 02 | `mmupre` | `start.s` 的 pre-MMU checkpoint，使用现有物理 byte-store appender |
| 03 | `postvm` | `arm_vm_init` 返回后 |
| 04 | `kprint` | `STARTUP_SUB_KPRINTF` 完成后 |
| 05 | `armini` | ARM/platform 初始化及 stack guard 设置完成、调用 `machine_startup(args)` 前 |
| 06 | `bsdini` | `bsd_init` 入口，早于 BSD failure-injection stage |

记录格式仍为固定 42-byte `XNUMARK1 v2`，包含 stage、两位序号和 XOR checksum。原 0029 的 `mmupre` 特殊序号已从 10 归一为 02（checksum `0x66`）；0028 的 C writer 序号起点由 2 调整为 3。这样 entry → mmupre → postvm → kprint → armini → bsdini 的序号连续且唯一。

为让 BSD 阶段复用同一个 ring writer，0030 将 post-VM marker helper 导出为 board-local symbol；不改变 writer 的 owner/mapping contract。pre-MMU 的 mmupre 仍使用 0027 提供的物理写入 helper，不调用 `ml_io_map`。

主机测试扩展为同时验证 postvm/kprint/armini/bsdini 四条 C marker 的 ring append、序号、checksum、wrap 和 fail-closed 行为；并静态验证 entry/mmupre 固定记录。Preflight run 51226473293 完成 64 项 XNU marker checks，并将 0027–0030 完整应用到精确 pinned XNU 源文件成功。独立 no-prelink native kernel build 仍 pending。

**边界：** marker 出现在 ring 中只证明代码到达相应 callsite；它不证明 root mount、launchd、完整 macOS userland，也不等于真机 S4/S5 验证。UEFI 集成编译和 XNU native build 仍分别由独立 workflow 给出结果；strict prelink 不在此 workflow 中运行。

## 6. Host snapshot parser and derived diagnostics（2026-12-23）

新增 `port/tb321fu/scripts/parse_xnu_early_log.py`，输入是从设备侧另行取得的 **原始 2 MiB DBGC 区域快照**（对应 `0xA2000000..0xA2200000`），不是 DXE 的 `0xAC300000..0xAC400000` snapshot，也不是任意 pstore 文本。解析器验证 DBGC header、start/size 边界、ring wrap、XNUMARK1 v2 固定长度、stage/sequence 和 XOR checksum，并在多次启动记录中选择最后一个有效 entry marker。

解析器输出 `Y7E0001..Y7E0010` 诊断码。**这些是主机根据最后一个有效阶段推导的诊断码，不是 XNU 内核写出的 panic/failure code。** 例如 Y7E0004 表示最后到达 postvm、尚未观察到 kprint；Y7E0007 仅表示 bsd_init 已进入，不表示 root mount 或 launchd 成功。坏 header、checksum 错误和序号缺口分别有独立诊断。

`tests/test_xnu_early_log_parser.py` 已加入 Preflight，验证正常六阶段、entry-only、mmupre、ring wrap、多次启动、checksum 错误、序号缺口和损坏 header。Preflight run 51226931605：**52 项 parser checks PASS**。目前没有真实 2 MiB 设备快照，故 parser 仍只有合成数据证据。

## 7. 2026-12-23 环回绕、内存所有权与缓存一致性复核修复

- **缓存一致性与内存所有权边界**：
  1. `BootShim.S` (`0002`)：在 MMU 开启前初始化 `0xA2000000` `DBGC` 头并写入 `BOOTSHIM_TO_FD\n`，随后执行 `dc civac, x11; dsb sy` 将首行刷新到内存。
  2. UEFI (`MemoryMapLib.c` + `0002`)：`Ramoops_Linux` (`0xA2000000..0xA2400000`) 映射为 `UNCACHED_UNBUFFERED_XN` (`EFI_MEMORY_UC`)，`RamoopsAppend` 仅在 `ExitBootServices` 前作为单一写者追加并在写完头后执行 `dsb sy`。
  3. DarwinBoot (`0004`)：`DarwinEnter` 清 D-cache、无效化 I-cache、关闭 MMU/D/I-cache (`SCTLR_EL1` M/C/I=0) 并执行 `dsb sy; isb` 后跳转到 XNU。
  4. XNU MMU-off (`0027`/`0029`)：`start_first_cpu` 与 `mmupre` 使用 PC 相对只读数据与字节写直接写入 `0xA2000000`（Device-nGnRnE），每条路径以 `dsb sy` 结束。
  5. XNU post-VM (`0028`/`0030`)：`arm_vm_init()` 返回后通过 `ml_io_map(0xA2000000, 0x200000)` 映射一次并缓存 VA（`startup_phase < STARTUP_SUB_KMEM` 走 `pmap_map_bd` default 分支 `CACHE_ATTRINDX_DISABLE` / Device-nGnRE），不使用 `phystokv`，逐字节写并在更新头部后执行 `dsb sy`。
  6. 外部回收：热复位（`PSCI SYSTEM_RESET 0x84000009`）回 Android `_a` 后，由 `scripts/capture_pstore_after_boot.sh` 通过只读 `adb exec-out cat /sys/fs/pstore/console-ramoops-0` 抢占回收，或用 `port/tb321fu/scripts/parse_xnu_early_log.py` 解析原始 2 MiB `DBGC` 快照。
- **环回绕与 panic 复位缺陷修复**：
  - 修复 `0027` 汇编 `tb321fu_early_log_append`：允许 `size == capacity` (`b.hi 998f`)，修正回绕分支先写 `12 + size` 再按 `capacity` 取模写 `12 + start`（之前误写 `12 + start` 且遗漏后半段并可能造成 `start >= capacity`）。
  - 修复 `0028` C `tb710fu_early_log_append`：将 `ring[12 + start + index]` 改为逐字节 `start = (start + 1u) % capacity`，消除近缓冲区尾部的越界写风险，并由 ASan+UBSan 仿真测试覆盖。
  - 修复 `0014` `panic_spin_forever()`：将 `PSCI SYSTEM_RESET` 移出 `#if defined(XNU_TB710FU_CDC)`，保证 `xnu-early-minimal`（无 CDC）下任何 panic 均能自动热复位。
