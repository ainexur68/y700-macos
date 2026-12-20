# 交接文档（HANDOFF）

**交接时间**：2026-12-20  
**目标设备**：联想拯救者 Y700 8 Gen 3（待连接实机确认确切型号，预期为 `TB321FU` / Snapdragon 8 Gen 3 / SM8650）  
**用户诉求**：  
1. 平板内**无需要保留的个人数据**，可清空用于调试。
2. **唯一硬性要求**：操作前必须先备份，并保留可靠的**回退与救砖方案**，不能搞成无法恢复的砖。
3. 目标是尽量复刻类似 `yzddmr6/onepluspad-2pro-macos` 的原生流畅 macOS 体验。

---

## 1. 当前项目状态（初始化完成，尚未连接真机）

- [x] 已在 `/home/k/01-code/y700-macos` 建立独立工作区（与 `/home/k/01-code/ops-master` 隔离）。
- [x] 已建立 `AGENTS.md`、`README.md`、`docs/RECOVERY.md`、`.gitignore`、`scripts/probe_device.sh`、`scripts/fetch_upstreams.sh`。
- [x] 已完成前期调研与宿主机联调通路核实：
  - 2026-12-20 检查 Windows 侧 `/mnt/g/dev-tools/platform-tools/adb.exe devices -l`：ADB Server 已启动在 `127.0.0.1:5037`，当时**尚未接入任何平板设备**。
- [ ] **等待真机连接与只读体检**（需用户插好主板后置 USB 3.x 并授权 USB 调试）。
- [ ] **等待克隆上游参考仓库到 `upstream/`**。
- [ ] **等待确认 Bootloader 解锁状态、官方救砖包与关键分区备份**。

---

## 2. 已确认的技术调研结论（请勿重复踩坑）

### 为什么一加平板 2 Pro 不能直接照搬
- `yzddmr6/onepluspad-2pro-macos` 针对的是 **Snapdragon 8 Elite（SM8750 / Adreno 830）**，芯片与外设完全不同。
- 其“极致流畅”源于**裸机运行 patched XNU 内核 + GPU 硬件加速 + 120Hz 高刷**，而非虚拟机。

### Y700 8 Gen 3 的真正对口参考组合
1. **`limingerf/UniXNU-tb710fu`**（**最核心软件参考**）
   - 同为**联想 + 骁龙 8 Gen 3（SM8650 / Adreno 750）**平板（小新 Pad Pro GT），已跑通 macOS 27.3 `arm64e`、zero-copy DPU、Adreno 750 NativeMetal（`AGXMetalA750.bundle`）、USB 3.0 OTG、Wi-Fi 7/BT、AudioReach 与 GitHub Actions (`macos-26`) 编译流。
   - 主要差异点：小新 GT 屏幕为 144Hz 面板 + Novatek NT36532 触控 + STK6B9X 光感；Y700 8 Gen 3 的屏幕（混用 BOE / CSOT 165Hz 面板）、双 Type-C 口、触控 IC、马达（`AW86937`）、音频路由均不同，**严禁混刷**。
2. **`GUF296/tb321fu-linux` & `enij90/armada-tb321fu`**（**最核心 Y700 硬件参数来源**）
   - 已存在 Y700 Gen 3（`TB321FU`）的 Linux 主线/近主线 bring-up、BOE/CSOT 面板初始化、传感器、震动与音频路由信息，可直接用于对照改写 UEFI 屏参、DTS 与 `board.toml`。
3. **`yzddmr6/onepluspad-2pro-macos`**（**构建/安装体验参考**）
   - 参考其 `tools/build`、`tools/install` 多系统引导菜单（Android / Linux / macOS）与用户交互流程。

---

## 3. 新会话接手后的精确执行清单（按顺序做）

### Step 1：真机连接与只读硬件摸底
1. 提示用户确认平板已插到**主板后置 USB 3.x 口**、开启开发者模式及 USB 调试，并点击屏幕“始终允许”。
2. 运行 `./scripts/probe_device.sh`（注意：若当前工具运行在网络/WSL interop 沙箱内，调 `adb.exe` / `fastboot.exe` 需在允许 WSL interop 的环境下执行）。
3. 从输出中提取并记录到本文件第 4 节：
   - 精确型号（`ro.product.model` / `ro.product.device` / `ro.boot.hardware`）
   - ZUI / Android 版本与内核版本（`uname -a`）
   - Bootloader 解锁状态（`ro.boot.flash.locked` / `ro.boot.verifiedbootstate`）与是否已 Root
   - 当前活动槽位（`ro.boot.slot_suffix`）
   - RAM / UFS 容量、屏幕面板型号（BOE / CSOT，可通过 `dmesg` 或 `/sys/class/drm` / `getprop` 尝试只读读取）

### Step 2：拉取上游源码 & 建立差异分析
1. 运行 `./scripts/fetch_upstreams.sh` 将 `UniXNU-tb710fu`、`tb321fu-linux`、`onepluspad-2pro-macos`（及 `UniXNU/UniXNU`、`armada-tb321fu`）克隆到 `upstream/`。
2. 在 `port/` 中建立 `TB321FU` 与 `TB710FU` 的硬件对照清单（UEFI 内存映射、Panel 初始化序列、触控/USB/AudioReach/传感器/电源管理）。

### Step 3：先备齐救砖底座与本机备份（红线！不可跳过）
1. 确认用户是否需要协助**解锁 Bootloader**（Y700 Gen 3 国行 ZUI 解锁通常涉及官方或社区 `sn.img` 流程；解锁会清空全部数据，须由用户在平板端确认）。
2. 在 `backups/` 下落盘并记录校验值（详见 [docs/RECOVERY.md](file:///home/k/01-code/y700-macos/docs/RECOVERY.md)）：
   - 对应当前固件版本的**官方完整救砖包 / 线刷包**来源与路径
   - 本机关键原厂分区完整镜像（`boot_a/b`、`init_boot_a/b`、`vendor_boot_a/b`、`dtbo_a/b`、`vbmeta*_a/b`、`abl_a/b`、`xbl*_a/b`、`persist`、`modemst1`、`modemst2`、`fsg`、GPT 分区表等）

### Step 4：确认构建环境并进入工程移植
1. 向用户确认构建方案：**GitHub Actions（fork 仓库使用 `macos-26` runner）** 还是 **本地 Mac**，以及是否有可用的 Apple Developer 账号（免费账号即可用于拉取 IPSW/KDK 基础文件）。
2. 第一里程碑只以 **UEFI 亮屏 + 内存临时引导（`fastboot.exe boot`）** 为目标，不覆盖原厂系统槽位；验证稳定后再推进 XNU 内核、`Adreno 750 NativeMetal` 与双系统安装。

---

## 4. 真机硬件实测基线（待 Step 1 填入）

| 项 | 实测值 | 备注 |
| --- | --- | --- |
| 产品型号 (`ro.product.model`) | _待探测_ | |
| 设备代号 (`ro.product.device`) | _待探测_ | |
| 系统版本 (`ro.build.display.id`) | _待探测_ | |
| 内核版本 (`uname -r`) | _待探测_ | |
| Bootloader 状态 (`flash.locked`) | _待探测_ | |
| Root 状态 | _待探测_ | |
| 当前槽位 (`slot_suffix`) | _待探测_ | |
| RAM / UFS 容量 | _待探测_ | |
| 屏幕面板（BOE / CSOT） | _待探测_ | |
| 触控 IC | _待探测_ | |

---

## 5. 本机环境备忘（避坑）

- Windows ADB：`/mnt/g/dev-tools/platform-tools/adb.exe`
- Windows Fastboot：`/mnt/g/dev-tools/platform-tools/fastboot.exe`
- WSL2 Linux ADB：`/home/k/01-code/platform-tools/adb`（仅作用于已启动的 Windows ADB Server `127.0.0.1:5037`）
- **Fastboot 禁止在 WSL2 里用 Linux `fastboot`**，必须调用 `/mnt/g/dev-tools/platform-tools/fastboot.exe ... < /dev/null`。
