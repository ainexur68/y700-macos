# EP-2：XNU Kernel & Platform Services

**目标**：让 XNU 在 TB321FU 完成架构入口到后期内核初始化的主要路径。依赖 EP-1 平台契约版本化并通过评审。

## 范围与工作流
ARM64 entry/DarwinBoot handoff；Mach/BSD 初始化；VM/pmap/页表/物理内存；CPU bring-up/SMP/scheduler；GIC/IRQ/timer/异常；Platform Expert/board identity；IOKit 基础、设备发现、provider/nub 生命周期；panic/early log/阶段 marker。
1. 对固定 XNU/UniXNU pin 建立 patch inventory 和符号级差距表。
2. 核实 entry 寄存器/异常级/MMU/cache 状态和 ADT/boot-args。
3. 按 EP-1 契约完善 bootstrap/pmap/reserved/DMA mapping。
4. 完善 CPU/SMP、IRQ、timer 和调度。
5. 完成平台识别和最小 Platform Expert/IOKit 服务链。
6. 建立日志、故障路径和有界恢复。
7. 建立 host tests、静态检查、kernel prelink 和可复现构建。
8. 形成第一次实机候选，目标尽可能进入 XNU 后期初始化。

## 所有权、验证、验收
预期范围为 XNU fork/patch series、kernel config、平台服务和测试；具体文件由 owner manifest 固定。不得修改 UEFI 资源生产者或 EP-3 驱动私有实现。
验证 patch apply/upstream pin、ARM64 汇编/编译/prelink/符号闭包、VM/pmap/CPU/IRQ/timer、marker/parser/log ring/panic/trap；候选 manifest 绑定源 commit、upstream SHA、配置和 UEFI/kernel/ADT 哈希。
验收：主机侧构建和测试完整，后期初始化路径及依赖明确；实机阶段以证据评定，不以 entry marker 宣称完成。排除完整 UFS/APFS、用户空间镜像、无证据内存常量调整和分区写入。
