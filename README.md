# y700-macos

面向 **Lenovo Legion Y700 8 Gen 3（常见型号 `TB321FU`，Qualcomm SM8650 / Adreno 750）** 的原生 macOS（UniXNU）移植工程与安全推进工作区。

## 目标与定位

- **目标体验**：参考 `yzddmr6/onepluspad-2pro-macos` 的原生裸机 macOS 启动体验（UEFI → UniXNU / XNU 内核 → GPU 硬件加速与高刷触控），尽量保持 **Android / macOS 双系统可回退**。
- **核心策略**：当前 GitHub **尚无** Y700 8 Gen 3 的现成 macOS 成品包，因此本项目以同芯片同厂商的 `limingerf/UniXNU-tb710fu` 为软件骨架，结合 `GUF296/tb321fu-linux` 与本机实测硬件信息完成板级适配。
- **安全底线**：先备齐救砖镜像与分区备份，前期坚持 `fastboot boot` 临时内存引导测试，不以变砖为代价冒进。

## 快速开始（新会话接手顺序）

1. 阅读 [AGENTS.md](file:///home/k/01-code/y700-macos/AGENTS.md) 与 [HANDOFF.md](file:///home/k/01-code/y700-macos/HANDOFF.md)。
2. 平板插主板后置 USB 3.x 口并开启 USB 调试授权，运行只读体检：
   ```bash
   ./scripts/probe_device.sh
   ```
3. 拉取上游参考源码做硬件差异分析（不会修改平板）：
   ```bash
   ./scripts/fetch_upstreams.sh
   ```
4. 严格按 [docs/RECOVERY.md](file:///home/k/01-code/y700-macos/docs/RECOVERY.md) 完成官方救砖包准备、BL 解锁评估与关键分区备份，再进入移植阶段。
