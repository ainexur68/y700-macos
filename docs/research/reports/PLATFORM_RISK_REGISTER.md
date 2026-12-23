# PLATFORM_RISK_REGISTER — TB321FU 平台风险、阻塞项与解阻条件登记册

- **Task ID**: `RESEARCH-PLATFORM-001`
- **Target Device**: Lenovo Legion Y700 Gen 3 (`TB321FU` / `TB321FU_PRC`), SoC `SM8650-AB`
- **Baseline Commit**: `1fc04896463539e87fc249e60ffe4a75fb4858b8` (`research/platform-001`)

---

## 1. 风险与阻塞矩阵总表

| ID | 风险 / 阻塞项 | 严重性 | 当前状态 | 受影响文件与符号 | 对 EP-1 / EP-2 的影响 | 解阻 / 验收条件 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **RISK-001** | `kernel.macho.adt` 完全缺失 `/arm-io/intc` 且 `/arm-io/ranges` 仅 `0x1000000..0x2000000` (`verify_adt.py` 实测 FAIL) | **Critical (Blocker)** | `CONFIRMED` | `scripts/build_vendor_boot_b.py` (`minimal_dtb`), `inputs/vendor_boot_b/stage1-gop-safe-packed/kernel.macho.adt`, `port/tb321fu/tools/verify/verify_adt.py` | XNU 无法定位 SM8650 GICv3 (`0x17100000` / `0x17180000`)，中断子系统初始化必然失败或早期 trap | 在 ADT 构建管线补齐 `/arm-io/ranges` 对 `0x17000000` 段的映射与 `/arm-io/intc` 节点，并将 `verify_adt.py` 接入 `build_vendor_boot_b.py` 硬门禁，返回退出码 `0`。 |
| **RISK-002** | `kernel.macho.adt` CPU MPIDR 重复 (`0x100`×2, `0x200`×5, `0x0`×1) 且 `E/P` 簇标错，时基标 `24MHz` 与硬件 `19.2MHz` 冲突 | **Critical (Blocker)** | `CONFIRMED` | `scripts/build_vendor_boot_b.py` (`minimal_dtb` `affinities`), `port/tb321fu/board.toml`, `Tb710fuCpuFreq.cpp` | 触发 SMP/PSCI `CPU_ON` 核间 ID 碰撞、`__ARM_AMP__` Edge 调度错误或异常 | 按 SM8650 物理拓扑修正 `affinities` 为 `0x000,0x100` (`'E'`) 与 `0x200..0x700` (`'P'`)，并校核 `timebase-frequency` 与 `timebase-user-scaled-read.patch` 的分工。 |
| **RISK-003** | `/chosen/dram-base=0x80000000`, `/chosen/dram-size=0xC000000000` (768 GiB) 导致 `is_dram_addr()` 越界误判 | **High** | `CONFIRMED` | `scripts/build_vendor_boot_b.py`, `xnu/osfmk/arm64/vm_param.h:359`, `arm_init.c:553`, `pmap.c:1915,5977` | 将 `0xA2000000`、`0xD5100000`、`0xD8800000` 等保留/MMIO 地址误认成 DRAM，造成页表属性 (`WCOMB` vs `Device-nGnRE`) 错误与 `pmap_first_pnum` 异常 | 结合实机 FDT 精确修正 `dram-base`/`dram-size` 与保留区边界，避免 MMIO/carveout 落入误判域。 |
| **RISK-004** | `TB321FU_PRC` 12 GiB DRAM 精确物理分段与全量 `reserved-memory` 未获洁净实机转储 | **High (`BLOCKED`)** | `BLOCKED` | `logs/livefdt-pstore-20261221.txt`, `port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c` (继承自 TB710FU 8 GiB 50 项) | 无法验证 `MemoryMapLib.c` 低区 carveout 与 12 GiB 高段银行边界；**严禁擅自改成 12 GiB 连续区** | 通过零写入 UEFI 工具或带 CRC 校验的 QR/CDC 方式获取无比特翻转的实机 FDT `/memory` 与 `/reserved-memory`，核对全部银行与保留区后再更新 `MemoryMapLib.c`。 |
| **RISK-005** | `r1-auto` 55s PSCI 复位后未见 `console-ramoops-0` (`last_size=65`)，XNU 早期失败点与日志丢失原因未明 | **High** | `UNKNOWN` | `port/tb321fu/patches/xnu/core/0027`, `0028`, `0029`, `logs/stage2c-r1-auto-pstore-...json` | 无法观测 XNU `start.s` 到 `arm_init` 是否到达及具体 trap 原因 | 待测试基于 `77b0dd5`（已修 `0027` `x11->x12` 与 `0029` `x1-x3=0`）构建的 `CI 51124564023`（或后续）镜像的零写入 `fastboot boot` 实机 S4 日志结果。 |
| **RISK-006** | `0002-simplefb` (`BootShim` / `ArchSec.c` L46) 调用 PSCI `0x84000009` 未清零 `x1-x3` | **Medium-High** | `CONFIRMED` | `port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch:46` | 若 UEFI 极早期异常进入此分支，高通 EL3 PSCI 可能因寄存器脏值拒接复位或引发死机，违背无人值守 USB 可恢复要求 | 在 EP-1 中同步为 `0002-simplefb` 内联汇编补齐 `x1=0, x2=0, x3=0` 并加入 clobber 声明。 |
| **RISK-007** | Framebuffer `Display_Reserved` 在 UEFI (`WRITE_THROUGH_XN`)、Pre-MMU (`Device-nGnRnE`) 与 XNU `gpu-abi/0002` (`WRITECOMB` / Normal-NC) 间存在缓存属性切换 | **Medium** | `CONFIRMED` | `MemoryMapLib.c`, `0029`, `port/tb321fu/patches/xnu/gpu-abi/0002`, `0012-tb710fu-dpu-scanout.patch` | 跨阶段转换时若存在未刷至 PoC 的缓存行，可能导致早期条带显示残留花屏或 DPU 非一致性读取伪影 | `DarwinEnter` 与早期路径切换前显式清理/失效 FB 区间缓存，或校验 `0012` 4 KiB SMMU scanout 映射一致。 |
| **RISK-008** | DWC3 USB CDC (`1209:0001` / `TB710FUCDC001`) 与双口复用 (`tlmm 58`/`29`) 在 TB321FU XNU 阶段未验证 | **Medium** | `UNKNOWN` | `port/tb321fu/package/Tb710fuUsbCdc/CdcXnu.c`, `CdcHardware.h`, `Tb710fuOtg.cpp` | 可能导致到达 `bsd_init` 后主机仍无法枚举 `1209:0001` 串口抓包；双口插入方向与 `c2-select` 需适配 | 先突破 XNU S4 (`0xA2000000` 日志)，待进入 DriverKit/kext 阶段再基于 TB321FU DTS 验证 `tlmm 58`/`29` 与 Apps SMMU SID `0x40`。 |
| **RISK-009** | `DBI_Dump` (`0xA6100000:0xf00000`) 与 `0xd0000000:0x10000` 列于 `owned_memory_outside_reserved` 的安全性未获实机 FDT 复核 | **Medium** | `INFERRED` / `UNKNOWN` | `port/tb321fu/board.toml`, `MemoryMapLib.c`, `window-outside-memory-adoption.patch` | 若高通 TZ/Hypervisor 实际保留或写保护其中部分物理页，XNU 采纳后读写将触发 SError / External Abort | 获取洁净实机 FDT 后逐项对照 `reserved-memory` 与 TZ 权限属性，确认非 TZ 锁定区再保留采纳配置。 |
| **RISK-010** | `TB321FU` (ROW) 与 `TB321FU_PRC` (CN) 的出厂硬件/固件细微差异未获双机实证 | **Low-Medium** | `INFERRED` / `UNKNOWN` | `port/tb321fu/dts/sm8650-lenovo-tb321fu*.dts`, `HANDOFF.md` | 面板 (CSOT vs BOE)、内存容量 SKU (8/12/16 GiB) 或 dtbo 差异可能导致 ROW 机型直接复用 PRC 参数时显示或内存越界 | 运行期依据 ABL `x0` FDT 动态探测 panel compatible 与内存拓扑，不硬编码单一 SKU 假设。 |
| **RISK-011** | `BootWatchdogPolicy` / `UniXNU` 菜单与多核初期卡死缺少硬性硬件看门狗时间边界验证 | **Medium** | `SUPPORTED` (源码) / `UNKNOWN` (全链路验证) | `port/tb321fu/package/BootWatchdogPolicy.c`, `0029` | 若 `r1-auto` 之后的镜像在关闭中断且未触发异常的逻辑中死循环，无人值守测试将失去 USB 可恢复能力 | EP-1/EP-2 所有测试镜像必须在每阶段挂接有界超时 + PSCI `0x84000009` 复位逻辑，禁止无超时 `wfi`/`b .`。 |

---

## 2. BLOCKED 项清单与明确解阻次序

1. **首要解阻 (`BLOCKED` -> EP-1 前置门禁)**:
   - **修复 ADT 静态合同 (`RISK-001`, `RISK-002`, `RISK-003`)**: 无需等待新硬件，可直接通过修补 `build_vendor_boot_b.py`（补 `/arm-io/intc`、正确 `MPIDR`、`dram-base/size` 与接入 `verify_adt.py`）解除（注：本只读任务禁止修改源码，此项作为 EP-1 首要建议交付）。
2. **数据依赖解阻 (`BLOCKED` -> 12 GiB 扩充前置)**:
   - **获取无比特翻转的洁净实机 FDT (`RISK-004`, `RISK-009`)**: 需从受控零写入 UEFI/QR 或校验传输通道采集完整 `fdt` 二进制并校验 SHA/CRC，方可解除 `MemoryMapLib.c` 对 12 GiB Bank 与高通全量保留区的核验阻塞。
3. **实机执行流解阻 (`UNKNOWN` -> S4 验证)**:
   - **验证 `77b0dd5` (`RISK-005`)**: 观测包含 `0027` `x11->x12` 修复和 `0029` PSCI `x1-x3=0` 修复的新产物是否能稳定输出 `XNUMARK1 v2` 到 `console-ramoops-0`。
