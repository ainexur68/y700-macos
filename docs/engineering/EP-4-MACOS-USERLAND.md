# EP-4：macOS System Integration & Userland

**目标**：从 DarwinBoot/XNU 进入根卷、launchd 和基础 macOS 用户空间。依赖 EP-1 启动契约、EP-2 内核服务、EP-3 存储驱动；主机侧 APFS/rootfs 研究可提前开展。

## 范围与工作流
DarwinBoot kernel/ADT/RamDisk/boot-args/manifest；UFS Block Device/分区发现；APFS System/Data/Preboot/Recovery、snapshot/seal/root mount；Kext/DriverKit；launchd PID 1、基础 daemon、日志、notify、IOKit user client；网络/设备管理/显示/输入；headless 验收；WindowServer 后续集成；更新和恢复。
1. 固定 macOS build、UniXNU/XNU pin、KDK/SDK 需求及许可/下载边界。
2. 绘制 DarwinBoot → XNU → storage discovery → APFS/root mount → launchd → base services 依赖图。
3. 定义 UFS Block Device 与 APFS 接口和卷发现方案。
4. 主机侧验证 rootfs、卷布局、启动配置和系统文件。
5. 建立最小 headless 用户空间路径。
6. 集成必要 kext/driver/service，明确顺序、失败策略和日志。
7. 生成绑定 kernel/UEFI/ADT/rootfs/config 哈希的候选。
8. 满足安全授权和候选恢复门槛后，第二次实机启动，目标尽可能进入用户空间。

## 所有权、验证、验收
预期范围为 DarwinBoot 配置、rootfs/APFS 构建、服务配置和 userland 检测；owner 以实际目录清单为准。不得修改 EP-1 资源契约、EP-2 通用 VM/平台核心或 EP-3 驱动。
验证 APFS/卷结构、root device、卷角色、mount 参数、launchd PID 1、基础服务日志、headless 启动和完整 manifest。桌面/Metal/音频/无线分别评估。
验收：rootfs/APFS 可复现；root mount、launchd 和基础服务分别有证据；第二次实机目标尽可能进入用户空间，实际阶段如实报告。排除未经确认下载大型 rootfs/KDK/IPSW、分区写入/格式化、GPT 或固件刷写。
