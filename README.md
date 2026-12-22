# y700-macos

面向 **Lenovo Legion Y700 8 Gen 3（常见型号 `TB321FU`，Qualcomm SM8650 / Adreno 750）** 的原生 macOS（UniXNU）移植工程与安全推进工作区。

## 目标与定位

- **目标体验**：参考 `yzddmr6/onepluspad-2pro-macos` 的原生裸机 macOS 启动体验（UEFI → UniXNU / XNU 内核 → GPU 硬件加速与高刷触控），尽量保持 **Android / macOS 双系统可回退**。
- **核心策略**：当前 GitHub **尚无** Y700 8 Gen 3 的现成 macOS 成品包，因此本项目以同芯片同厂商的 `limingerf/UniXNU-tb710fu` 为软件骨架，结合 `GUF296/tb321fu-linux` 与本机实测硬件信息完成板级适配。
- **安全底线**：先备齐救砖镜像与分区备份，前期坚持 `fastboot boot` 临时内存引导测试，不以变砖为代价冒进。
- **当前状态（2026-12-22 阶段 2B）**：阶段 1 完成；阶段 2B 已零写入验证嵌入式 payload 经 BootShim mailbox → `UniXNURamDiskDxe` 解包 → FAT → `unixnu.toml` → UniXNU 真实启动项；**DarwinBoot 执行与 XNU 入口/早期仍待测**，首刷/分区写入继续暂停，详见 [HANDOFF.md](file:///home/k/01-code/y700-macos/HANDOFF.md)。

## 快速开始（新会话接手顺序）

1. 阅读 [AGENTS.md](file:///home/k/01-code/y700-macos/AGENTS.md)、[HANDOFF.md](file:///home/k/01-code/y700-macos/HANDOFF.md) 与整体路线图 [docs/ROADMAP.md](file:///home/k/01-code/y700-macos/docs/ROADMAP.md)。
2. 遵循 [docs/RECOVERY.md](file:///home/k/01-code/y700-macos/docs/RECOVERY.md) 的备份与回退约束（当前 9008 救砖底包与 96 分区备份已就绪）。
3. 平板用长边口（C1）插主板后置 USB 3.x 口，先核实连接状态：
   ```bash
   ./scripts/probe_device.sh
   ```
4. 按 [HANDOFF.md](file:///home/k/01-code/y700-macos/HANDOFF.md) 第 3 节的精确执行清单继续推进当前阶段。
