# 开发原则

## 系统目标

设备：Lenovo Legion Y700 Gen 3（TB321FU / TB321FU_PRC，SM8650-AB）。

1. 首阶段进入 XNU 并逐步验证 DarwinBoot handoff、XNU entry、异常/内存初始化、VM、SMP、调度、平台服务和 IOKit。entry marker、自动复位或 DarwinBoot 视觉现象不代表后续初始化成功。
2. 第二阶段进入 macOS 用户空间，目标包括存储可用、APFS 卷识别、root mount、launchd 和基础服务。headless 用户空间可作为阶段验收，桌面不是唯一标准。

## 架构原则

- 完整适配要求模块边界、依赖、资源契约、初始化顺序、错误处理和降级路径明确；不代表未经验证的驱动全部默认加载。
- 首轮优先稳定平台基础、GOP/Framebuffer、日志和必要总线。可能阻塞 XNU 的驱动必须可选、延迟或默认关闭。
- 第二阶段优先满足 UFS/Block、APFS/root mount、必要内核服务和 launchd。
- GPU/DPU、无线、音频、摄像头、高刷、休眠等按依赖与证据逐项启用。

## 证据与接口

结论使用 CONFIRMED/SUPPORTED/INFERRED/UNKNOWN/BLOCKED，并遵守 [VALIDATION_MATRIX.md](VALIDATION_MATRIX.md) S0–S5。区分 TB321FU 实机、TB321FU Linux、参考设备、上游实现和规范推导。源码存在、CI PASS、驱动注册、设备枚举和用户可用是不同证据层级。

接口设计必须覆盖启动参数/ADT/FDT、内存/reserved/DMA/Framebuffer/ramoops owner、MMIO/IRQ/clock/reset/power/IOMMU/cache、XNU Platform Expert/IOKit 生命周期、Block Device/APFS/root mount/userland 依赖、初始化顺序和失败策略。缺乏可信来源的地址、资源或硬件行为保持 UNKNOWN/BLOCKED，不猜测补齐。

## 构建产物

UEFI、XNU 内核、macOS system-root 和 Data seed 独立保存、校验和更新。每个组件绑定 board、OS profile、来源 commit、构建阶段/版本、文件大小和 SHA-256；最终启动介质仍须由格式专用打包器生成，并验证组件接口与版本约束。缓存放在仓库外或 Git 忽略目录，不提交大型镜像、私有固件和设备数据。组件清单见 [COMPONENT_ARTIFACTS.md](COMPONENT_ARTIFACTS.md)。

执行规则以根目录 [AGENTS.md](../AGENTS.md) 为准；任务规格与验收以 [docs/specs/](specs/) 为准；当前事实以 [HANDOFF.md](../HANDOFF.md) 为准。
