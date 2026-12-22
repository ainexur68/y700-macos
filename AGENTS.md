# y700-macos Agent Operating Rules

本仓库目标是将 Lenovo Legion Y700 8 Gen 3（主要目标设备 TB321FU / SM8650）推进到可验证的 UniXNU + UEFI 启动。所有工作以当前仓库证据为准；参考设备、上游实现和 CI 结果不得替代 TB321FU 实机证据。

## 1. 开工顺序与任务选择

每次开始工作时：

1. 读取本文件、[HANDOFF.md](HANDOFF.md)、[docs/ROADMAP.md](docs/ROADMAP.md)、[docs/RECOVERY.md](docs/RECOVERY.md)。
2. 若任务属于阶段 2C，再读取 [docs/AGENT_EXECUTION_PLAN.md](docs/AGENT_EXECUTION_PLAN.md) 和 [docs/XNU_EARLY_TEST_PLAN.md](docs/XNU_EARLY_TEST_PLAN.md)；领取任务和文件所有权遵守 [docs/AGENT_TASK_PROTOCOL.md](docs/AGENT_TASK_PROTOCOL.md)，证据等级遵守 [docs/VALIDATION_MATRIX.md](docs/VALIDATION_MATRIX.md)。
3. 核对远端和本地 branch、HEAD SHA、`git status --short`、最近提交；记录本轮基线。
4. 只选择一个最小、可独立验收的任务包。先报告目标、允许改动文件、预期结果、测试命令和停止条件。
5. 若工作树 dirty、远端领先、分支不符或关键输入缺失，先报告并停止；不得 reset、clean、stash、覆盖或擅自丢弃本地改动。

不得把“开始工作”默认解释为运行设备探测、重启设备、构建大体积镜像或执行任何设备命令。只在任务确实需要设备且用户已授权时，才进入设备流程。

## 2. 安全边界（优先级最高）\n\n规则优先级：本文件的安全禁令 > 当前用户对单次操作的明确授权 > 当前任务计划 > HANDOFF/README/历史记录。README、示例命令、历史交接和恢复手册均不能自行授予设备操作权限。发生冲突时先停止并报告，不自行选择较宽松解释。

### 默认允许

- 阅读源码、文档、CI 日志和已存在的本机证据。
- 主机侧静态分析、单元测试、脚本语法检查、镜像解析、哈希计算和可复现构建。
- 修改源码、patch、测试、构建工具和文档；每个独立任务单独提交。
- 只读设备查询仅限用户明确要求或已授权的设备任务。

### 必须单独取得用户明确授权

- `adb reboot`、`adb reboot bootloader`、`fastboot boot`、改变设备启动路径或任何会重启设备的操作。
- 连接/切换设备、执行可能影响当前 Android 会话的操作。
- 任何分区写入、擦除、切槽、GPT/分区表修改、recovery_b 写入或恢复操作，必须另行给出具体命令、目标、风险和回退方案并获得明确确认；既有“阶段 2 首刷”计划不构成当前授权。

### 未获新的明确授权前禁止

- `fastboot flash`、`fastboot erase`、`--set-active`、GPT/分区表修改、recovery_b 写入。
- `flash_stage2.sh --apply` 或任何等价写入脚本。
- 以跨设备镜像、分区脚本或固件尝试启动/刷写目标设备。
- 自动重试不同镜像、自动恢复写入或因失败擅自切换槽位。

**阶段 2 当前状态：零分区写入。** 未来任何写入必须重新提交独立方案并取得单独授权。优先采用主机侧验证；设备启动测试只允许在相应任务门槛通过且用户对该次具体测试明确确认后进行。

## 3. 证据等级与表述规则

报告结论必须使用可追溯证据，并明确区分：

- **S0 — 实现存在**：源码/patch 存在或成功应用。
- **S1 — 主机侧验证**：测试、镜像结构、FAT、哈希、manifest 等通过。
- **S2 — UEFI 链路实机验证**：目标设备上 UEFI、payload mailbox、解包、FAT、配置和 UniXNU 启动项达到已观察阶段。
- **S3 — DarwinBoot 执行**：有可归属 DarwinBoot 的执行证据。
- **S4 — XNU 入口**：有可归属 XNU entry 的证据。
- **S5 — XNU early-init**：有可复核的 XNU early-init 阶段标记和状态。

规则：

1. 不能从低等级推断高等级；CI 成功不能升级设备证据等级。
2. “驱动加载”不等于驱动入口执行；“RamDisk 成功”不等于 DarwinBoot 执行；“UniXNU 菜单显示”不等于 XNU 启动。
3. 参考设备 TB710FU / OnePlus 的硬件、CDC VID/PID、端点、驱动和启动结果不能标为 TB321FU 已验证。
4. 每个设备结论注明设备身份、commit、镜像哈希、原始日志、最后成功 marker 和未覆盖阶段。
5. 无直接证据时写“未验证”或“未确认”，不得补造日志、推断成功或把计划写成已完成。

## 4. 任务粒度与交付协议

- 一个任务包只解决一个独立问题；采集器、BootShim、RamDisk、MemoryMap、构建器和启动配置不要混成一个改动集。
- 每轮先核对最新 HANDOFF 与 [docs/AGENT_EXECUTION_PLAN.md](docs/AGENT_EXECUTION_PLAN.md)，只执行当前未完成的最小任务，不重复已验收任务。当前 T0–T5 已完成；后半程按 A1/A2/A3 并行、B1/B2/B3 分阶段集成。任何设备测试仍须用户对具体测试单独授权。
- 开始修改前说明目标文件、设计约束、失败行为和测试；完成后运行与改动相关的测试，不得只报告“代码已改”。
- 不为追求绿灯而删除、跳过或弱化测试；若测试环境缺失，标记 BLOCKED 并说明缺口。
- 不使用未声明的 `/tmp` 路径或机器专属工具路径作为可复现构建前提；工具版本、输入输出和哈希应写入 manifest。
- 不下载大体积 userdata/rootfs、KDK、IPSW 或其他大型私有资源，除非任务明确需要且用户确认下载成本。
- 不读取、上传或提交被 .gitignore 排除的设备备份、私有固件、解锁凭证和设备唯一标识；确需本机核验时，只汇报脱敏后的路径、大小和哈希。

每个任务完成时按以下格式汇报：

1. **状态**：PASS / FAIL / BLOCKED。
2. **基线**：起止 HEAD、branch、工作树状态。
3. **变更**：文件清单及每项目的。
4. **验证**：实际命令、退出码、结果；未运行项及原因。
5. **证据**：日志路径、大小、SHA-256；原始日志只读保留，分析副本另存。
6. **风险**：未验证事项、设备操作和写入情况。
7. **下一步**：只提出一个最小后续任务，不跨越门槛自动执行。

## 5. 宿主机联调环境（已知基线）

宿主机为 Windows 11 + WSL2 Ubuntu 24.04；WSL2 当前无 `/dev/bus/usb`，未安装 usbipd，USB 由 Windows 侧管理。

- Fastboot 必须使用 Windows 版：`/mnt/g/dev-tools/platform-tools/fastboot.exe <args> < /dev/null`。
- Windows ADB 服务启动命令：`/mnt/g/dev-tools/platform-tools/adb.exe start-server < /dev/null`。
- WSL2 侧 ADB 可经 `127.0.0.1:5037` 访问 Windows ADB server。
- 调用 Windows `.exe` 时追加 `< /dev/null`，避免等待 stdin；若遇 `UtilConnectUnix`，说明当前执行环境不支持 Windows interop，应停止并报告，不能改用无法访问 USB 的 Linux fastboot 代替。
- 设备任务中必须显式指定同一个 device serial 贯穿 ADB/Fastboot；只有确认枚举唯一时才允许自动选择。多设备或身份不明时 fail closed。
- 不要为普通主机侧任务运行 `scripts/probe_device.sh`。设备探测本身也属于设备访问，按任务授权执行。

## 6. 设备保护与恢复原则

- 禁止跨机型盲刷：TB710FU、OnePlus Pad 2 Pro 等参考设备镜像、UEFI、分区脚本不可直接用于 TB321FU。
- 不得把“已备份”当作写入授权。写入前必须核对官方完整救砖包、关键分区备份、哈希、当前槽位、目标分区和可执行回退路径。
- 不在仓库提交序列号、解锁 Token、`sn.img`、分区备份、Apple IPSW/KDK、`upstream/` 克隆或其他敏感/大体积资产。
- 硬件发现、阶段进度和恢复状态同步到 HANDOFF / RECOVERY；只更新与当前任务有关的内容，不复制未经核实的旧结论。

## 7. 参考项目

仅作架构、源码和硬件参考，不构成目标设备证据：

- SM8650 同平台 macOS 移植：<https://github.com/limingerf/UniXNU-tb710fu>
- 多系统/构建安装参考：<https://github.com/yzddmr6/onepluspad-2pro-macos>
- TB321FU Linux 硬件资料：<https://github.com/GUF296/tb321fu-linux>
- TB321FU 设备树与面板/音频资料：<https://github.com/enij90/armada-tb321fu>
- UniXNU 主框架：<https://github.com/UniXNU/UniXNU>

## 8. 上下文与交接

当上下文接近 80% 或准备结束工作时，更新 HANDOFF：当前 commit、完成项、证据等级、阻塞项、未完成任务、下一步唯一建议及安全状态。提醒用户可使用 `/compact`；压缩或新会话恢复后，先按本文件开工顺序重新核对基线，不依赖未写入文档的会话记忆。
