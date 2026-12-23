# 项目开发原则

## 系统目标
设备：Lenovo Legion Y700 Gen 3（TB321FU/TB321FU_PRC，SM8650-AB）。
1. **第一次实机启动：尽可能进入 XNU 后期初始化**，逐步验证 DarwinBoot handoff、XNU entry、异常/内存初始化、VM、SMP、调度、平台服务和 IOKit。entry marker、自动复位或 DarwinBoot 视觉现象不代表后期初始化成功。
2. **第二次实机启动：尽可能进入 macOS 用户空间**，目标为存储可用、APFS 卷识别、root mount、launchd 和基础服务。headless 用户空间可作为阶段验收，桌面不是唯一标准。
两次启动是目标节奏而非轮数上限；架构级错误必须先修正。

## 开发方式
固定流程：完整盘点 → 三层调研 → 综合架构/接口评审 → 四工程包实施 → 主机侧持续集成 → 完整候选构建 → 第一次实机验证 → 集中修正 → 第二次实机验证。不得以每改一个小点就上机为默认节奏。编译、静态分析、单测和集成测试高频执行；实机验证低频、目标明确、一次覆盖尽可能多的系统级假设。

## 完整架构、渐进启用、失败可降级
完整适配意味着模块边界、依赖、资源契约、初始化顺序、错误处理和降级路径完整，不代表未经验证的驱动全部默认加载。首轮优先稳定平台基础、GOP/Framebuffer、日志和必要总线。GPU/DPU、无线、音频、摄像头、高刷、休眠等按依赖和证据启用；可能阻塞 XNU 的驱动必须可选、延迟或默认关闭。第二轮优先满足 UFS/Block、APFS/root mount、必要内核服务和 launchd。

## 证据与接口纪律
结论标记 CONFIRMED/SUPPORTED/INFERRED/UNKNOWN/BLOCKED，并遵守 `docs/VALIDATION_MATRIX.md` S0–S5。区分 TB321FU 实机、TB321FU Linux、参考设备、上游实现和规范推导。源码存在、CI PASS、驱动注册、设备枚举和用户可用是不同证据层级。外部代码固定 commit/tag，审查许可证、适用机型、固件来源和哈希。
三层调研评审通过前，不启动四工程包大规模实现。接口至少明确启动参数/ADT/FDT、内存/reserved/DMA/Framebuffer/ramoops owner、MMIO/IRQ/clock/reset/power/IOMMU/cache、XNU Platform Expert/IOKit 生命周期、Block Device/APFS/root mount/userland 依赖、初始化顺序和失败策略。

## 四个工程包
- EP-1 Boot & Platform Foundation：UEFI/DarwinBoot、ADT/FDT、内存、CPU/SMP、中断、timer、PSCI、DMA/cache、早期诊断。
- EP-2 XNU Kernel & Platform Services：ARM64 entry、Mach/BSD/VM、pmap、SMP、调度、中断/时钟、平台识别、IOKit 基础和内核诊断。
- EP-3 Core Hardware Driver Stack：UFS/Block、USB、显示/GPU、Touch/Input、电源/热管理、Audio、Wi-Fi/BT、Sensors/Camera。
- EP-4 macOS System Integration & Userland：DarwinBoot 参数、存储/APFS、System/Data/Preboot、Kext/DriverKit、launchd、基础服务和用户空间。
EP-1 是平台契约基础；EP-2/EP-3 在接口稳定后并行；EP-4 可提前做主机侧研究，实机集成须满足依赖。

## 验证、候选与安全
高频执行编译/lint/静态分析/单测/patch apply；阶段性执行跨模块集成、XNU prelink、UEFI 构建、parser 和镜像检查；低频执行实机零写入启动。候选绑定源 commit、upstream pin、配置、工具版本、产物大小和 SHA-256，不得混用不同输入版本。
本原则不授予额外设备权限。始终以根目录 AGENTS.md 为安全权威：零分区写入；禁止 flash/erase/切槽/GPT/recovery_b/ABL/XBL 写入或恢复；无人值守 fastboot boot 必须主机校验且内置有界 USB 自动恢复；大型 rootfs/KDK/IPSW 下载另行确认。超出既有授权即停止。

## 组件化构建产物与本地缓存
UEFI、XNU 内核、macOS system-root 和 Data seed 必须作为独立组件保存、校验和更新。每个组件绑定 board、OS profile、来源 commit、构建阶段/版本、文件大小和 SHA-256；更新一个组件不得要求重新下载其他未变化组件。大型系统资源只在首次准备或系统版本变化时获取，并优先复用本地已验证输入。缓存位于仓库外或 Git 忽略目录，不提交大型镜像、私有固件和设备数据。
组件分开管理不意味着可以任意混用。最终启动介质仍须由格式专用打包器生成，并验证 UEFI/BootShim、内核、ADT/FDT、启动配置、system-root 和 Data seed 的接口及版本约束。组件清单、缓存和 staging 规范见 [docs/COMPONENT_ARTIFACTS.md](COMPONENT_ARTIFACTS.md)。

## Agent 交付与文档职责
每轮一个 Task ID、独立 worktree/branch、唯一文件 owner、明确依赖/验收/停止条件。交付 PASS/FAIL/BLOCKED、起止 HEAD、文件和接口变化、测试命令/退出码、证据/哈希、风险和唯一下一步。未经主协调 Agent review 不得集成并行提交。
AGENTS.md=永久 harness/安全规则；本文件=开发原则；HANDOFF.md=当前事实；ROADMAP=里程碑；docs/research=三层调研；docs/engineering=四工程包；AGENT_EXECUTION_PLAN=任务队列；RECOVERY=恢复手册，不授予权限。
