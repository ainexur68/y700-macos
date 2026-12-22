# RESEARCH-PLATFORM-001：平台基础层调研任务书

**优先级**：P0，只读研究。目标：TB321FU/TB321FU_PRC，SM8650-AB。先读 AGENTS.md、HANDOFF.md、DEVELOPMENT_PRINCIPLES.md。

## 目标与范围
建立 UEFI → DarwinBoot → XNU 启动和资源模型，形成 EP-1/EP-2 可用设计。调查：
- SoC revision、CPU cluster/topology、板级差异、clock/power domain；
- Boot ROM/ABL/UEFI/UniXNU/DarwinBoot/XNU 阶段、入口、参数、控制权和失败路径；
- ADT/FDT 生产、转换、消费字段及 reserved-memory；
- DRAM banks、UEFI memory map、物理地址宽度、保留区、XNU bootstrap/pmap、MMU/cache 属性；
- ARM64 启动状态、secondary CPU、PSCI CPU_ON、SMP；
- GIC、SPI/PPI、中断路由、generic timer 和时基；
- PSCI/SMC ABI、SYSTEM_RESET、CPU suspend、异常复位；
- DMA mask、IOMMU/SMMU、cache coherency、buffer ownership；
- GOP/Framebuffer 几何/格式/cache 属性；ramoops/UART/CDC/panic；
- ExitBootServices 的 MMU/cache/TLB 和内存所有权交接。

## 强制风险核查
1. ADT `dram-base=0x80000000`、`dram-size=0xC000000000` 语义及真实 RAM banks 关系；禁止猜改为 12 GiB 连续区。
2. `0xA2000000..0xA2400000` ramoops 的 owner、大小、生命周期、cache 属性及多阶段所有权。
3. `0xD5277000`、`0xD51FA000` 早期显示地址是否与 RAM/Framebuffer/reserved/ramoops 重叠。
4. 5 GiB 临时窗口、12 GiB RAM banks、UEFI map、XNU 映射的关系。
5. PSCI `0x84000009` 参数/寄存器约束、异常路径和 USB 自动恢复。
6. DMA/IOMMU 初始化前后的内存安全。

## 方法与交付
优先读本仓库代码/patch/构建脚本/DT；对照 TB321FU Linux DTS、TB710FU/UniXNU 同 SoC 实现及 ARM/UEFI/PSCI 规范。记录 URL、commit/tag、文件、许可证；参考设备数据不得标为 TB321FU 实测。
在 `docs/research/reports/` 交付 PLATFORM_FOUNDATION_RESEARCH.md、PLATFORM_MEMORY_MAP.md、PLATFORM_BOOT_FLOW.md、PLATFORM_INTERFACE_CONTRACTS.md、PLATFORM_RISK_REGISTER.md。
每个结论标 CONFIRMED/SUPPORTED/INFERRED/UNKNOWN/BLOCKED。报告包含现状（文件/符号/commit）、目标设计、资源契约、初始化顺序、错误行为、依赖、风险、测试和未决项。提供启动时序、地址区间/大小/owner/来源表、FDT/ADT producer-consumer 契约及 CPU/IRQ/timer/PSCI/DMA 依赖。
**验收**：关键资源有证据；启动链输入输出/控制权明确；内存区间无未解释重叠；阻塞项有解阻证据。**禁止**：改代码/DRAM 常量/内存策略/DT/UEFI 行为；连接设备、寄存器写入或下载大型资产。
