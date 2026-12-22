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

## 4. 下一步

唯一路径：push 触发 `macos-kernel.yml`（stage=prelink）重建内核 → B3 用新内核/新 UEFI 重建最终 `default="xnu"` 候选 → 提交 T7 单次测试卡（具体镜像 SHA/命令/serial/slot/回退）→ 用户逐项确认后执行零写入 `fastboot boot`，按 R1（DarwinBoot 执行标记）/R2（XNU entry marker）/R3（postvm/kprint marker）分段回收 pstore。当前 gh 令牌失效，推送/CI 与设备测试均需用户先重新授权。
