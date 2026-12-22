# RESEARCH-HARDWARE-001：核心硬件适配层调研任务书

**优先级**：P0，只读研究。先读 AGENTS.md、HANDOFF.md、DEVELOPMENT_PRINCIPLES.md。

## 目标
建立 TB321FU 核心硬件支持矩阵，明确器件、资源、固件、macOS 接入路径、依赖、复用边界和 fallback。Linux 有驱动不等于 macOS 可直接移植。

## 调研范围
Display：GOP/Framebuffer、DPU、面板、背光；GPU：Adreno 750、KGSL/GMU、firmware、内存/同步 ABI、Metal；Storage：UFS controller/PHY、队列、错误恢复、Block Device；USB：控制器/DWC3、Type-C/role、Host/Device、CDC；Touch/Input：控制器、I2C/SPI、GPIO、IRQ、HID/IOKit；Power/Thermal：PMIC、充电、电池、温度、DVFS；Audio：DSP/codec/路由/时钟/固件；Wi-Fi/BT：芯片、总线、固件、校准；Sensors、Camera/ISP、GPIO/I2C/SPI、clock/reset/power domain、IOMMU。

## 每个模块必须回答
准确型号和板级连接；MMIO/IRQ/clock/reset/power/DMA/IOMMU/pinmux；Linux 通用协议与 Qualcomm 私有部分；可复用 UniXNU/XNU/macOS 实现及版本；IOKit/DriverKit/用户空间接口；固件来源/版本/哈希/许可；初始化依赖和启用时机；失败是否可安全禁用/延迟；host mock/协议测试/故障注入；首次 XNU 与第二次 userland 所需最低能力。

## 优先级
**基础启动**：GOP、USB 调试、UFS/Block、Touch/Input、电源/热状态基础读取。  
**性能体验**：Adreno 750、DPU、Audio、Wi-Fi/BT、Sensors。  
**增强**：Camera/ISP、高刷新率、深度休眠、完整 DVFS、双 Type-C 高级功能。所有模块均需调研，优先级只决定实施节奏。对照本仓库、TB321FU Linux、TB710FU/UniXNU、OnePlus Pad 2 Pro；逐项记录 URL、commit/tag、文件、license 和设备差异。固件只做清单/哈希/许可调查，不外传、不下载大型包。

## 交付
在 `docs/research/reports/` 交付 CORE_HARDWARE_COMPATIBILITY_MATRIX.md、HARDWARE_DRIVER_ARCHITECTURE.md、HARDWARE_FIRMWARE_INVENTORY.md、HARDWARE_DEPENDENCY_GRAPH.md、HARDWARE_ENABLEMENT_AND_FALLBACK.md。
矩阵字段：Device、SoC/Bus、MMIO、IRQ、Clock、Reset、Power、DMA/IOMMU、Linux reference、macOS path、reusable code、license、firmware/calibration、dependencies、risk、fallback、evidence、status。status 限 EXISTS/REUSE/PORT_REQUIRED/DESIGN_REQUIRED/UNKNOWN/BLOCKED。
**验收**：每个核心设备有证据来源、适配路径、依赖图、固件许可判断、安全启用条件、fallback 和 host tests；区分 Linux/参考设备/TB321FU 实机。**禁止**：移植驱动、写寄存器、启用未审查固件、操作设备或下载大型资产。
