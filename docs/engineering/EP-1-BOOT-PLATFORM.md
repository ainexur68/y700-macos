# EP-1：Boot & Platform Foundation

**目标**：建立可复现、可验证地向 XNU 交接控制权和平台资源的完整基础。依赖三层调研和架构评审。

## 范围
UEFI/DarwinBoot handoff；ADT/FDT 生成转换和 schema；DRAM/UEFI map/reserved-memory/Framebuffer/ramoops；ARM64 状态、CPU topology/SMP/PSCI；GIC/IRQ/timer；SMC/复位/异常；DMA/cache/IOMMU；GOP/早期日志；USB 有界自动恢复。

## 工作流
1. 将研究结论转为机器可检查的资源清单和约束。
2. 固化启动阶段输入输出、寄存器状态、boot-args、ADT/FDT schema。
3. 基于证据处理内存描述、保留区和资源 owner，禁止猜测地址。
4. 实现 CPU、中断、timer、PSCI 初始化契约。
5. 验证 ExitBootServices 后 MMU/cache/TLB/内存所有权交接。
6. 建立可复现 UEFI/DarwinBoot 构建和诊断。
7. 每条异常路径有 bounded reset/recovery。
8. 向 EP-2/EP-3 提供稳定、版本化接口。

## 所有权、验证、验收
预期范围 `port/tb321fu/firmware/`、平台 DT/FDT、启动链配置和 host tests；实际文件须在领取时按仓库树生成 ownership manifest。不得擅自修改 XNU VM、rootfs/APFS 或驱动私有实现。
验证 UEFI/DarwinBoot 构建、FDT/ADT schema、地址重叠/溢出/对齐/owner、PSCI/SMC ABI、CPU/IRQ/timer 顺序、ExitBootServices handoff。
验收：关键资源有证据和唯一 owner；无已知致命内存重叠/ABI 冲突；handoff 主机侧可重复验证；EP-2/EP-3 接口稳定。实机证据独立分级。排除 APFS/rootfs、UFS/GPU 完整驱动和分区写入。
