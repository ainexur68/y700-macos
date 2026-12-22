# RESEARCH-MACOS-001：macOS 系统层调研任务书

**优先级**：P0，只读研究。目标为仓库固定的 macOS 27/UniXNU 基线（重新核验 build 和 upstream pin）。先读 AGENTS.md、HANDOFF.md、DEVELOPMENT_PRINCIPLES.md。

## 目标
追踪 DarwinBoot/XNU 到 macOS 用户空间的完整依赖链，明确进入 XNU 后期初始化后，系统还缺什么才能挂载根卷、运行 launchd 和基础服务。

## 调研范围
XNU 平台识别/Platform Expert；Mach/BSD/VM/pmap/scheduler/SMP/异常；ADT/FDT、boot-args、kernel collection、manifest；IOKit matching/provider/nub/service lifecycle；UFS、Block Device、分区发现、APFS、System/Data/Preboot/Recovery；root device/root mount/snapshot/seal；Kext/DriverKit 加载/依赖/签名/版本；launchd PID 1、基础 daemon、日志、notify、IOKit user client；网络/显示/输入/WindowServer；Secure Boot/SIP/AMFI/签名/rootless；更新和恢复。

## 必须回答
UniXNU fork 对 macOS 27 的真实支持范围；DarwinBoot kernel/ADT/RamDisk/boot-args 契约；TB321FU Platform Expert/IOKit 缺口；UFS 持久化根存储路径；seed/RamDisk/System/Data/Preboot 的准确角色（seed 不等于完整 rootfs）；launchd 前置文件、内核服务和挂载点；GUI/GPU/Audio/Wi-Fi 缺失时的 headless 验收路径；大型资产来源/大小/许可和用户确认门槛。

## 交付与验收
在 `docs/research/reports/` 交付 MACOS_BOOT_CHAIN_RESEARCH.md、XNU_PLATFORM_INTEGRATION.md、ROOT_STORAGE_AND_APFS_DESIGN.md、MACOS_USERSPACE_BOOT_PLAN.md、MACOS_SYSTEM_DEPENDENCY_MATRIX.md。
绘制 DarwinBoot → XNU entry → kernel late init → storage discovery → APFS/root mount → launchd → base services 阶段图。每组件列状态、版本/来源、接口、初始化/挂载顺序、依赖、缺口、fallback、测试和证据等级。
验收：启动依赖链完整；UFS/APFS/System/Data/Preboot 设计可实施；headless userland 有验收路径；代码差距定位到文件/符号/patch；未知项明确标注。
**禁止**：下载大型 rootfs/KDK/IPSW、安装/卷写入/分区操作、修改 DarwinBoot/XNU 代码。
