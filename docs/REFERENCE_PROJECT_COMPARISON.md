# TB321FU UniXNU 移植外部参考项目横向研究报告

> **当前路线适用性声明（2026-12-22）**：本报告是参考项目只读快照，不构成代码合入或设备写入授权。主线必须复核本报告中的 commit、源码与证据等级，再决定通用逻辑是否可复用。所有板级值（内存、ADT/DTB、IRQ、时钟、电源、USB VID/PID/端点、显示、UFS/APFS）不得直接照搬；必须由 TB321FU 自身证据确认。阶段 2 当前保持零分区写入，参考项目研究完成不等于允许刷写。
>
> **2026-12-22 06:32Z 后记（TB321FU 主线状态更新；正文其余 TB321FU 现状陈述保留为 00:45 快照）**：本报告撰写时依据 `HANDOFF.md` 00:45 版（当时为 UEFI-only 阶段且阶段 2 曾获条件性首刷授权）。随后主线修订为**零写入路线、首刷暂停**，并在阶段 2B 零写入实测通过：BootShim mailbox（`UNXNRDK1`/`0xAC400000`）→ 补丁 `0006` 新版 `UniXNURamDiskDxe` 解包 `UNXNFAT1` → FAT → `\EFI\UniXNU\unixnu.toml`（5 entries）→ UniXNU 真实启动项（hold `default="reset"` 冷复位回 Android `_a`）；新 UEFI `uefi-50984400316` SHA-256 `8c2c283a…7f47`，原始日志 `logs/stage2c-{probe,hold}-pstore-*.raw`。**仍未证明 DarwinBoot 执行与 XNU 入口/早期**。正文中“尚未证明进入 XNU 早期”“临时镜像不含内核载荷”“仍处 UEFI-only 阶段”“首刷已授权”等 TB321FU 现状描述均以最新 `HANDOFF.md`、`docs/XNU_EARLY_TEST_PLAN.md`、`docs/ROADMAP.md` 为准；参考仓库 commit 快照与源码分析不受影响。

> **报告性质**：第三线程只读、源码级横向研究，供 Lenovo Legion Y700 三代（`TB321FU`，SM8650 / Adreno 750）的 UniXNU/macOS 移植做技术决策；不构成任何实机验证结论。  
> **检查日期**：2026-12-22（所有参考仓库固定到该日读取的提交；之后的上游变化不在本报告内）。  
> **操作边界**：本线程未连接、重启或操作 TB321FU 实机；未执行 ADB / Fastboot / Recovery / 刷机 / 分区读写；未修改 TB321FU 主线代码、`HANDOFF.md`、`docs/ROADMAP.md`、`docs/RECOVERY.md`；未把任何参考仓库代码复制进主线；本文件为第三线程工作区新增的 `docs/REFERENCE_PROJECT_COMPARISON.md`。主线文件在本报告写作期间仍由主任务并行更新，凡涉及 TB321FU 当前进度，以主线最新 `HANDOFF.md` 为准。  
> **快照位置**：A/A-UEFI/B1/C/FW 位于工作区 `upstream/`（`.gitignore` 忽略）；B2 位于临时目录的只读克隆（未落入主线仓库）；DB 位于临时目录的固定提交只读副本。

**研究对象与简写（全文统一使用）**

| 简写 | 完整 URL | 本次快照（默认分支 `main`） | 提交时间 |
| --- | --- | --- | --- |
| **A** | `https://github.com/limingerf/UniXNU-tb710fu` | `58abced63c1b03c2fe5bbbafe2eabfa22ed2621d` | 2026-12-21 15:31:32 +0800 |
| **A-UEFI** | `https://github.com/limingerf/unixnu-tb710uefi`（A 配套 UEFI 固件旁路仓库） | `b6523b4dc6c3c294fc5644755b20686eb84fb4b5` | 2026-12-16 23:05:54 +0800 |
| **B1** | `https://github.com/breezeczz/UniXNU-caihong`（OnePlus Pad Pro / OPD2404 / caihong） | `d573282f5314186a851854a41bdc681a821837d5` | 2026-12-20 07:07:53 +0900 |
| **B2** | `https://github.com/Axiang-dev/UniXNU-caihong`（**同名但独立的仓库**，必须与 B1 分开） | `1e3d718f1b56566cf192eb064e216a2d34f0d7ce` | 2026-10-29 23:43:30 +0800 |
| **C** | `https://github.com/Asultop/UniXNU-NX769J`（RedMagic 9 / NX769J） | `2a265afdbd95d45e4a90664157e793c3bfee3755` | 2026-10-30 16:47:41 +0800 |
| **FW**（框架对照） | `https://github.com/UniXNU/UniXNU` | `f6d2ecbb5efb16acddbdfba6dba3b93abda0a144` | 2026-12-20 |
| **DB**（DarwinBoot 上游对照） | `https://github.com/UniXNU/DarwinBoot`（FW 子模块，固定到 A `firmware/patches` 说明的提交） | `5243c68ec332a227fe3680cd5da6d5a0e127035c` | 2026-11-11 |
| **TB321FU**（主线基准，只读） | 本工作区主线仓库 | 读取时 HEAD `9e9951e`；`HANDOFF.md` 为 2026-12-22 00:45 版本 | — |

> **A 与 A-UEFI 的关系**：A 的 `firmware/` 只含 `firmware/overlay`（清洁室 UEFI 源）、`firmware/patches` 与清单；A 的 `board.toml [firmware]` 以 Mu-Silicium 为基座。A 的 README 把“UEFI 已硬件验证”指向独立仓库 A-UEFI 的部署固件。二者证据等级不可混用：A 仓库内 UEFI 为源码/主机构建级，A-UEFI 的实机验证为作者 README 声明。  
> **B1 与 B2 的关系**：两个仓库都叫 `UniXNU-caihong`、都针对 OnePlus Pad Pro `OPD2404`，但代码结构、配置、架构路线和验证阶段完全不同：B1 为活跃的 16 KiB 页 + 直连 UFS + NativeMetal 路线；B2 为 2026-10-29 “bring-up 里程碑”存档，走 iOS 17.7.11 iPad 身份 + 恢复镜像/真实 OS 卷，到 `bsd_init: Calling launchd` 后失败。二者不得互相替换证据，也不得混称“caihong 已验证”。

## 证据等级定义（全文统一）

| 代码 | 英文 | 含义（判定所需的最高证据） |
| --- | --- | --- |
| **S0** | source-only | 只有源码、配置、补丁或文档；无构建、无主机测试、无运行记录 |
| **H** | host-verified | 有主机编译/链接/静态检查/单元测试/镜像构建或 CI 记录（只证明“能构建”，不证明“能启动”） |
| **D1** | device-UEFI-verified | 有真实设备进入 UEFI、菜单、payload/UFS 读取或 UEFI 阶段输出的记录 |
| **D2** | device-XNU-entry-verified | 有设备进入 XNU 入口或完成 DarwinBoot→XNU 交接的记录 |
| **D3** | device-XNU-early-verified | 有设备执行 XNU 早期初始化（如 checkpoint、kalloc、sysctl、BSD init）的记录 |
| **D4** | device-userspace-verified | 有设备进入用户态并成功运行（如 launchd/内核日志与用户态服务存活）的记录 |
| **D5** | device-desktop-verified | 有设备进入可用桌面或通过该仓库定义功能验收的记录 |

**标注规则**：

1. `†` = **作者记录或作者声明**：包括仓库内 README/STATUS/porting 记录、提交消息、作者留存的设备证据 JSON/截图/屏幕转录；**均非本线程在 TB321FU 或任一参考设备上独立复现**。
2. **“README 声明” ≠ “源码支持” ≠ “构建成功” ≠ “实机验证”**。四者分别记录，不得互相升级。
3. **仓库内找不到设备证据 ≠ 功能一定失败**；只能标注“尚未证实/未可审计”。
4. 设备证据若注明 “User-pasted / user-supplied decoded QR text / 屏幕实拍转录 / raw log not supplied”，只能按作者记录处理，不得当作独立可复核的原始串口日志。
5. 项目级结论必须落到“模块 × 项目”的独立等级（见 §3 矩阵），不得给整个项目只贴一个等级。

---

## 1. 研究范围与方法

### 1.1 目标

为 TB321FU 主线回答四个问题：

1. 三个指定参考项目（A、B1/B2、C）在 **UEFI、DarwinBoot、XNU、ADT/DTB、RamDisk/根卷、USB CDC/调试日志、GPU/NativeMetal、存储与恢复、构建与 CI** 九个模块上分别做到了什么、证据到哪一层。
2. 哪些是**与主板无关、可直接借鉴的通用技术（A 类）**；哪些**必须修改并在 TB321FU 实测（B 类）**；哪些**不应直接采用（C 类）**。
3. 哪些结论有实机证据、哪些只有源码/构建证据、哪些只是作者声明。
4. 主线下一步应优先研究什么、哪些内容必须先经主线开发者批准才能进入实际移植。

### 1.2 范围与快照

- 纳入：上表 5 个参考仓库 + FW/DB 框架对照仓；A 的 `firmware/`、`patches/`、`package/`、`scripts/`、`docs/`、`assets/verified/`、`.github/workflows/`；B1/B2/C 的仓库跟踪文件与已跟踪的文档/证据文件。
- 不纳入：Apple IPSW/KDK/XNU 源码本体、Mu-Silicium/EDK2 完整源码树、`UniXNU/NativeMetal` 上游源码（未克隆，仅按被引用情况记录）、任何私有或未公开的设备日志。
- 所有结论固定在 §2 的提交快照；未跟踪、被 `.gitignore` 排除或作者本地目录内容（特别是 B1 的 `evidence/`、`out/`，`private/`、`sources/`）**不在可审计范围**。

### 1.3 方法（只读）

1. **元数据核对**：以 `git log -1 --format='%H | %ci | %s'`、`git ls-files`、`git show --stat HEAD`、`git check-ignore` 为入库事实；GitHub REST API 仅做状态佐证（曾出现一次 TLS 握手瞬时失败，重试后成功，不改变结论）。
2. **源码级核对**：逐模块读配置（`board.toml`、`porting.toml`、`configs/*.defconfig`）、补丁（`patches/`、`firmware/patches/`）、驱动包（`package/`、`firmware/.../Drivers/`、`drivers/`）、脚本（`scripts/`）与工作流（`.github/workflows/`）。
3. **证据文件核对**：解析 A `docs/evidence/` 全部 147 个 JSON 的结构字段（`hardware_verified`、`source`、checkpoint、run ID、SHA-256）；对 B1 检查 `git ls-files` 是否包含 `evidence/`/`out/`；对 B2/C 检查 README、release notes、`docs/HOST-VERIFY.md` 与工作流产物。
4. **横向归并**：按统一证据等级给出“项目 × 模块”矩阵；按“通用/板级专有”分类；按 A/B/C 三类给出 TB321FU 适用性。
5. **TB321FU 对照**：只读主线 `HANDOFF.md`、`board.toml`、`docs/XNU_EARLY_TEST_PLAN.md`、`port/tb321fu/`，明确哪些值已经是 TB321FU 实测、哪些来自参考仓库原样拷贝。

### 1.4 证据口径

- **源码支持**：仓库存在实现且随仓库提交（可在快照 commit 找到路径/函数/配置项）。
- **主机构建/测试**：CI run、artifact、主机测试脚本或 `docs/HOST-VERIFY.md` 记录；只说明工具链与产物一致，不说明设备行为。
- **作者设备记录**：README/STATUS/porting 声明，或仓库内由作者放入的设备 JSON、屏幕转录、用户 QR 导出。
- **独立复现**：本线程在参考设备或 TB321FU 上重跑并留存原始串口/回读哈希。**本报告不存在任何“独立复现”项**。

### 1.5 局限

1. 没有对任何参考设备或 TB321FU 做设备操作；所有 D1–D5 均为作者记录/声明的转述与分级。
2. 参考仓库（尤其 B1）大量关键设备证据被 `.gitignore`，无法在克隆中审计。
3. A 的 `docs/evidence/` 中 0 个 JSON 显式写 `hardware_verified: true`，设备类记录多为用户 QR/屏幕转录，部分还注明 “raw log attachment and hash not supplied”。
4. 主线 `HANDOFF.md`/`ROADMAP.md` 在本报告写作时仍在并行更新；本报告只给决策依据，不替代主线交接文档，也不发起任何写入授权。

---

## 2. 三仓库（含同名分仓与旁路仓）版本与状态

### 2.1 版本与仓库元数据

| 字段 | A | A-UEFI | B1 | B2 | C |
| --- | --- | --- | --- | --- | --- |
| 完整 URL | `https://github.com/limingerf/UniXNU-tb710fu` | `https://github.com/limingerf/unixnu-tb710uefi` | `https://github.com/breezeczz/UniXNU-caihong` | `https://github.com/Axiang-dev/UniXNU-caihong` | `https://github.com/Asultop/UniXNU-NX769J` |
| 默认分支 | `main` | `main` | `main` | `main` | `main` |
| HEAD commit SHA | `58abced63c1b03c2fe5bbbafe2eabfa22ed2621d` | `b6523b4dc6c3c294fc5644755b20686eb84fb4b5` | `d573282f5314186a851854a41bdc681a821837d5` | `1e3d718f1b56566cf192eb064e216a2d34f0d7ce` | `2a265afdbd95d45e4a90664157e793c3bfee3755` |
| 提交日期 | 2026-12-21 15:31:32 +0800 | 2026-12-16 23:05:54 +0800 | 2026-12-20 07:07:53 +0900 | 2026-10-29 23:43:30 +0800 | 2026-10-30 16:47:41 +0800 |
| 检查日期 | 2026-12-22 | 2026-12-22 | 2026-12-22 | 2026-12-22 | 2026-12-22 |
| 维护状态（按可见提交/声明） | 活跃；自 2026-12-17 首提交 `5a625d4` 起共 115 commits，含 tag `dev-gate1-clean-boot`，`main`/`dev` 同步 | 活跃（A 的 UEFI 部署旁路，最近提交为静默启动与交接屏改动） | 活跃；自 2026-11-29 首提交 `3649fa8` 起共 22 commits，HEAD 为 macOS 27.3 26C62 bring-up 与 NativeMetal PR #82（v425–v469） | README 声明“已归档（2026-10-29）转只读存档”；但 2026-12-22 GitHub API 返回 `archived: false`、`pushed_at: 2026-10-29`，**归档状态本身尚未证实** | 静态研究仓库；最后提交 2026-10-30，之后无更新；README 明确未做硬件 bring-up |
| 许可证文件 | **无 LICENSE**（GitHub 识别 None） | **无 LICENSE** | `LICENSE`：BSD-2-Clause-Patent（`Copyright (c) 2026, UniXNU contributors`） | `LICENSE`：BSD-2-Clause-Patent（`UniXNU contributors` + `UniXNU-caihong contributors`） | **无 LICENSE**（GitHub 识别 None） |
| 设备 / SoC | Lenovo 小新 Pad Pro GT `TB710FU`，SM8650Q-AB，6 核（1×X4+3×A720+2×A520），8 GiB | 同 A（UEFI 固件） | OnePlus Pad Pro `OPD2404`/`OP5D77L1`，SM8650，8 核（2×A520+2×A720-low+1×X4+3×A720-high），16 GiB | OnePlus Pad Pro `OPD2404`，SM8650，8 核；目标身份 iPad7,1 | RedMagic 9 系列 `NX769J`，SM8650，8 核；目标身份 iPhone10,3/D22AP |
| OS/目标 profile | `macos-27.3-26C5035r`，4 KiB 页 | 为 A 的 macOS 27.3 启动服务 | `macos-27.3-26C5035r` + `[ipsw] build=26C62`，**原生 16 KiB 页** | `iPad_Pro_HFR_17.7.11_21H461`（iPad7,1，`j120ap`，chip_id `0x8011`），4 KiB | `ios-16.5-20F66`（Darwin 22.5.0，XNU 8796，iPhone X 身份），4 KiB |
| 主要 CI | 10 个工作流（`macos-kernel`、`macos-prelink`、`macos-gpu-addon`、`macos-userdata`、`uefi`、`uefi-lzma`、`uefi-ufs`、`verify-prelink`、`cloud-preflight`、`early-report`） | 无独立 CI 证据（构建脚本/Artifacts 在仓库内） | 仅 `package.yml`（**未替换占位符的模板**）与 `porting-record.yml`；实际构建在作者本地 Linux 工具链 | `.github/workflows/{iosroot,kernel,userdata,verify}.yml` | `.github/workflows/{build,data-seed,porting-record}.yml` |

> **框架对照**：`UniXNU/UniXNU@f6d2ecb` 的 `devices.toml` 把 `name = "caihong"` 登记到 `Axiang-dev/UniXNU-caihong`，摘要为 “APFS restore RAM root and launchd; display and full system root pending”；`breezeczz/UniXNU-caihong` 另有一条记录，但携带 `record_error = "…configuration: verification evidence needs a command"`；`limingerf/UniXNU-tb710fu` 的登记 revision 仍停在首提交 `5a625d4` 且 `record_error = "…power: invalid component ID"`。这说明上游设备登记表**既滞后于各仓库 HEAD，也不能作为设备验证证据**。`UniXNU/DarwinBoot@5243c68` 的 README 明确 “MH_FILESET input is still unsupported” 与 “excluded-range hand-off has not run on hardware”。

### 2.2 各仓库状态（README 声明 / 源码支持 / 证据现状）

**A（TB710FU，`limingerf/UniXNU-tb710fu@58abced`）**

- **README/STATUS 声明**：完整 macOS 27.3 桌面；内屏 UFS APFS 根+持久 Data；60/120/144 Hz 零拷贝 4-pipe DPU；Adreno 750 NativeMetal、OpenGL 4.1/MoltenVK；5 Gbps USB 3.0 OTG；Iris33 视频编解码；4×AW88461 音频；Pogo 键盘/触控板；STK6B9X 传感器；双摄 Virtual UVC；Wi-Fi 7/BT（WCN7850）；NT36532 触控；ADSP GLINK 电池与 `platform-sleep`。
- **源码支持**：`package/` 下确有 `Tb710fuA750`、`Tb710fuAdsp`、`Tb710fuAudio`、`Tb710fuBluetooth`、`Tb710fuCamera`、`Tb710fuCpuFreq`、`Tb710fuInput`、`Tb710fuIris`、`Tb710fuOtg`、`Tb710fuPower`、`Tb710fuSensors`、`Tb710fuUsbCdc`、`Tb710fuWifi`、`Tb710fuSourceStorage`、`GopDisplay*` 等；`patches/xnu/core` 26 个补丁（另有 `series`）、`patches/xnu/gpu-abi` 7 个、`patches/ufs` 12 个、`patches/native-metal` 47 个；`configs/tb710fu_macos_defconfig`、`scripts/` 大量主机测试与构建脚本。
- **证据现状（关键）**：
  - `porting.toml`（schema v1）共 15 个 area：`configuration=implemented`；`firmware/usb/storage/power/packaging=host-verified`；`cpu/memory/display/input/gpu/network/cellular/audio/diagnostics=planned`；顶部 summary 明写 “Native compilation, integration checks, strict prelink and production loader parsing passed; **hardware storage, USB CDC and macOS userspace remain unqualified**”。
  - `hardware.toml` 仍标 `ufs_driver_qualified=false`、`macos_userspace_qualified=false`、`native_pac_el1_qualified=false`、`runtime_dtb_qualified=false`（旧口径）。
  - `docs/evidence/` 共 **147 个 JSON：0 个 `hardware_verified: true`，29 个显式 `false`，118 个无该字段**（多为构建/主机记录或作者侧设备 checkpoint 记录，字段名不同）。
  - 设备类记录多为 “User-pasted … QR export / decoded QR text / raw log attachment and hash not supplied”；checkpoint 记录可到 `machine-lockdown`、`kalloc_init`、`STARTUP_SUB_SYSCTL`（`live-checkpoints-device-44502932009-machine-lockdown.json` 同时记 `machine_lockdown_return_observed: false`；`live-ramoops-device-44462593602-sysctl-rank1.json` 记 `last_complete_callback_return_arg`）。
  - `configs/tb710fu_macos_defconfig` 第 24 行注释确认“launchd reached userspace (run 45214948832) but exited 0 because the writable Data volume and SystemOS/Preboot cryptex view were never mounted”，随后要求启用完整 owner 链；README/STATUS 则称最终已修复并达到完整桌面。
  - 因此 A 的可核验层级：**UEFI/XNU 早期有作者设备记录到 D3†；用户态/桌面的成功仅见 README/STATUS/配置注释等作者声明与后置记录，未发现可用于独立复核的 launchd/WindowServer 原始设备证据，标为“作者声明，尚未证实”**。
- **权威状态需分层读取**：`docs/evidence/*.json`、`README.md`、`STATUS.md` 与发布产物哈希为最新作者口径；`porting.toml`、`hardware.toml`、`firmware/README.md` 属旧口径或“清洁室 overlay（不宣称设备启动）”限定；二者矛盾本身是重要风险（§2.3）。

**A-UEFI（`limingerf/unixnu-tb710uefi@b6523b4`）**

- **README 声明**：在 ABL 已点亮 TB710FU 的基础上提供中文 UEFI 菜单与双系统切换；表列“已实机验证”：显示（复用 ABL GOP 3200×2000）、电池（PMK8550 ADC，实测 4424 mV/100%）、触控（NT36532，内置 `novatek_nt36532_fw.bin`，MD5 `bca72e403b2b4a521127dcc84fc9848f`）、面板电源/背光（AW37504 + SY7758）、按键（SPMI）、UFS LUN4 与 A/B 槽位（SMMU SID `0x60` + WLUN `0xD0` 唤醒，`slot active=1 count=2 ab_parts=14 boot_lun=2`）、USB CDC-ACM（`0x1209:0x0001`，序列号 `TB710FUUEFI001`，交接给 macOS 的 `TB710FUCDC001`）、EDL 9008（内联 SCM `0x01FD9000` bit0 + `PSCI SYSTEM_RESET2`）、双系统切槽/重置（`0x3F/0x3A/0x04/0x00`、TypeGUID 互换、`bBootLunEn`、清 BCB）。
- **产物**：`Artifacts/SILICIUM_UEFI.fd` 3,145,728 字节，基址 `0xA7100000`，README 只给出 SHA 前缀 `01ad1f81...`（未在报告中补全）。
- **证据现状**：仓库跟踪文件内无原始设备日志/哈希证据字段；所有“已实机验证”为**作者 README 声明**。可作为 UEFI 外设/槽位/CDC 实现思路参考，不可作为 TB321FU 已具备能力的证据。
- **许可证**：无 LICENSE；源码若直接复用需作者授权。

**B1（breezeczz caihong，`d573282f`）**

- **README 声明**：macOS 27.3（26C5035r）原生 16 KiB 页，8 核 6P+2E，14.33 GiB（`15,386,345,472` B）可用物理内存，300 GiB 直连 UFS 4.0（1 GiB Boot FAT + 17 GiB Verified System + 282 GiB APFS Data，无 RAM disk），3000×2120 双 DSI 120 Hz DPU 分片合成，NativeMetal Route 3（`native-metal-r3-v206`，零 Vulkan，AIR→NIR→IR3 + PM4、VSC、UBWC 4.0），并给出 `v206` 实机成绩（Cyberpunk 2077 平均 29.04 FPS、《原神》60 帧档 60.25 FPS、Geekbench Metal 8/8、llama.cpp、7-Zip 等）。
- **源码支持**：`board.toml` 含 `[arch] page_size=16384`、`[ipsw] build="26C62"`、`[payload] volume="UNIXNUPAD" size_mib=256`、`[payload.adt] chip_id="6050" owned_memory_size="0x200000000" root_match_volume_uuid="A1F403C5-…"`、`[bootimg.image] base=0xA7100000 header_version=4`；`configs/opd2404_macos_defconfig`、`opd2404_storage_macos.config`；`package/` 含 `SourceStorage.cpp`、`DirectUfsData.inc`、`PadA750*.inc`、`PadDpu*.inc`、`PadAudioReach*`、`PadAw882xx*` 等几十个内核侧实现；`patches/xnu/` 有约 38 个 `opd2404-*` 板级补丁（含 `opd2404-native-16k.patch`、`opd2404-verified-authapfs.patch`、`opd2404-ufs-data-mount.patch`）与 30 个 upstream 系列补丁；`scripts/` 约百个构建/主机脚本；`toolchain/` 含 `llvm-pad.patch`、`ldid-pad.patch`、`clang-pad-wrapper`。
- **证据现状（关键）**：
  - `.gitignore` 明确忽略 `evidence/`、`out/`、`sources/`、`private/`、`build/` 等；`git ls-files` 共 505 个跟踪文件，**不含任何 `evidence/` 或 `out/` 文件**。README/porting 的实机数据、`docs/caihong-dpu.md` 的逐版本统计无法在克隆中审计。
  - `porting.toml` 共 19 个 area：16 个 `implemented`（configuration、firmware、cpu、memory、storage、display、input、login-session、gpu、network、audio、power、diagnostics、video、camera、usb），3 个 `planned`（keystore-state、packaging、cellular）；部分 `evidence` 引用指向被忽略的路径。
  - 多份文档版本口径不一致：README 主线标题与基准写 `v206`；HEAD 提交消息写 “v425-v469”；`AGENTS.md`/README 其他处出现 `v415`/`v468`/`v469`；`package/README.md` 仍有 “storage bring-up remain pending” 旧表述。
  - HEAD 提交 `d573282` 改动 **219 files，+42,973/−314,283**，删除 `drivers/PadNativeMetal/` 全部 118 个文件并把用户态 GPU 前端迁到共享 `../NativeMetal`；README 与 `AGENTS.md` 仍引用已不存在的 `drivers/PadNativeMetal/`。当前 `drivers/` 只剩 `PadAudioHal/`。
  - `package.yml` 仍是未替换 `REPLACE/uefi-example` 的模板工作流，要求 secret `UNIXNU_UNIQUE_CHIP_ID`；不能作为可复现的设备验收 CI。
- **结论**：B1 的**代码结构与路线**参考价值最高（尤其 16 KiB 页、直连 UFS、DPU/NativeMetal 验收方法），但设备级结论在本快照下**没有入库原始日志可独立核验**，一律标 `†作者声明/文档记录，尚未证实`。

**B2（Axiang-dev caihong，`1e3d718f`）**

- **仓库状态**：README 顶部标注“已归档（2026-10-29）”，HEAD 提交信息为 `repo: archive the port at the bring-up milestone`；GitHub API 的 `archived` 字段为 `false`（见 §2.3 风险 10）。
- **README 声明与来自 README 的屏幕转录证据**（README lines 123–168）：
  - 桩根卷 `rd=md0`（恢复镜像 APFS）日志显示 `load_init_program: attempting to load /sbin/launchd`、`shared_region: … (1(launchd)) check_map(...)`；
  - 真实 OS 根卷日志（README 称“2026-10-27 实拍转录”）显示 `root device selected: disk3s1` → `vfs_mountroot mounted; authentication pending` → `rootvp not authenticated after mounting ← autherr=80（EAUTH）` → `rootauth: no sealed root, continuing (autherr=80) ← bring-up 补丁` → `bsd_init: Calling launchd` → `load_init_program: attempting to load /sbin/launchd` → `shared_region: [1:launchd] check_rp(...) vm_shared_region_start_address() failed`；
  - README “已验证 / 未完成”表：UEFI 启动、UniXNU 菜单、payload 走 UFS 读取（FAT32，卷标 `CAIHONGESP`）、DarwinBoot 交接（内核+ADT+信任缓存）、XNU 入口/MMU/kext 全量加载、AMFI PMGR 检查 patch、BSD 初始化、桩根卷/真实 OS 卷挂载成功、内核日志上屏+心跳；未完成/失败：根卷认证 EAUTH 80（靠 bring-up 补丁放行）、用户态 launchd 调起后立即因共享缓存失败、HFS+ 根镜像（结构离线校验通过，**待上机**）、显示驱动（IOFramebuffer）未做、输入驱动（USB/PMIC 按键）未做。
- **配置与源码**：`board.toml` 为 iPad7,1 / iOS 17.7.11 `21H461`、`kernelcache_sha256=f18b4df8…`、`slide="-0x1000000"`、`early_security_init` 被注释（避开 “AMFI: No PMGR?”）、`[bootimg.image] base=0xA7100000 header_version=4`、`[payload] volume="CAIHONGESP"`、`[userdata] 3769068..123786234`；`configs/caihong_defconfig` 与 `caihong-ufs_defconfig` 启用 `CONFIG_XNU_NATIVE_UFS=y`、`CONFIG_XNU_NATIVE_MOBILE_DISPLAY=y`，禁用 `CONFIG_XNU_NATIVE_ADRENO=n`、`VIRTIO_BLOCK=n`、`RAM_BLOCK=n` 及全部 `CONFIG_XNU_OWNER_* = n`；`drivers/NativeUfs/`（`NativeUfs.cpp`、`RootPublication.h`、`RootQueue.h` 等）与 `drivers/CaihongPmgrNub/`；`uefi-overlay/` 下有 `CaihongInitrdDxe` 等补丁/overlay；`scripts/` 21 个（含 `make-caihong-adt.py`、`pack-hfs-userdata.py`、`build-userdata-gpt.py`、`patch-xnu-console.py`、`verify.py`）。
- **证据性质**：证据是 README 的屏幕日志转录与作者说明，没有独立原始串口文件/哈希；“内核日志上屏”属 D3† 级作者转录。其进度可归为 **D3†（XNU 早期/BSD init），并已调起 launchd 但未成功进入可用用户态**；本报告不把它升级为 D4。HFS+ 根镜像明确“尚未在设备上验证”。
- **许可证**：BSD-2-Clause-Patent（含 `UniXNU-caihong contributors` 版权行）。

**C（`Asultop/UniXNU-NX769J@2a265af`）**

- **README 声明**：明确 “**Hardware bring-up has not run**, so there is no device verification and nothing here has been observed booting”；里程碑表：板级/组件/DTS/内核配置 complete；Linux 上内核编译链接 done；prelink 产出 `kernel/kernel.macho`（**experimental candidate, not runtime-qualified**）；`build package`/UEFI firmware built（`SILICIUM_UEFI.fd` 恰 `0x300000` 字节）；firmware/payload/boot image built；**Boot on hardware = not attempted**。
- **源码支持**：`board.toml` 选用 `ArmDTPlatform/ArmCpu/SoftwareAES/XnuPrelink/DarwinBoot/ShengUfs/VirtioMmioBlock/VerifiedRoot/GopFramebuffer`；`[payload] volume="NX769JESP" size_mib=208`、`packed_data_ramdisk=true`、`[payload.adt] chip_id="207" owned_memory_size="0x80000000" root_match_volume_uuid="97A3EB1A-…" ipad_identity=false`；`configs/nx769j_defconfig` 启用 `CONFIG_XNU_NATIVE_UFS=y`、`CONFIG_XNU_NATIVE_VIRTIO_BLOCK=y`、`CONFIG_XNU_TRUST_CACHE_RUNTIME=y`、`CONFIG_XNU_NATIVE_CS_HASH_CACHE=y`、`CONFIG_XNU_CRYPTO_BOOTSTRAP="prelinked"`、`CONFIG_XNU_DT_PANIC_REGION=y`，并显式置 `CONFIG_XNU_NATIVE_ADRENO=n`；`patches/xnu/series` 64 条重基于 xnu-8796；`firmware/` 为 `uefi-nx769j` 的 Mu-Silicium 暂存文件（52 个从原机 `uefi.img` 提取的 DXE，36 个固定保留内存区，`scripts/check-memory-map.py` 报告 64 descriptors/37 fixed reservations）；`docs/UEFI-FIRMWARE.md` 要求 6 个模块（`UniXNU.inf`、`UniXNUDxe.inf`、`DarwinBoot.inf`、`UniXNURamDiskDxe.inf`、`DiskIoDxe.inf`、`Fat.inf`）并记录 SEC entry-arg HOB `DAEE82E6-8090-4E72-BFB9-78C13CD4E359` 保留 FDT 地址；`docs/UEFI-FIRMWARE.md` 还明确本板是 `LanaiPkg` 不是 `KailuaPkg`、`SOC_TYPE=2`（SM8650-AB）。
- **证据现状（全部 H）**：
  - `docs/HOST-VERIFY.md` 明确 “**Every entry below is a build, not a boot** … `emit_prelink.py` still records `instruction_relocation_complete`, `abi_qualified`, `loadable` and `runtime_qualified` as false”；给出 `userdata-root.img` 8,357,150,720 B、`payload.img` 218,103,808 B、`boot.img` 220,344,320 B（SHA `834403f3…`）、FD 3,145,728 B（SHA `b0690638…`）等主机产物；Data seed 由 GitHub Actions run `41026291337` 在 macOS runner 上生成（`data-seed.yml`）。
  - UEFI FD 不具确定性：相同源码两次构建哈希不同（`f5c3bc8f…` 与 `b0690638…`），`SOURCE_DATE_EPOCH` 未闭环；`board.toml [bootimg.image] header_version = 0` 是为规避 `unixnu bootimg verify()` 不支持 v4 的临时做法（注释自陈与板级要求 v4 冲突，若设备拒 v0 应扩展 verify 而不是保留 0）。
  - README 引用的 `scripts/dual_sys/partition.py` 在仓库 `scripts/` 中不存在；README 与 `AGENTS.md` 对补丁 rebase 状态表述矛盾。
- **许可证**：无 LICENSE。

### 2.3 关键文档一致性风险（先于技术结论读取）

| # | 不一致/缺失 | 具体证据（快照） | 对结论的影响 | 处理建议 |
| --- | --- | --- | --- | --- |
| 1 | A 仓库内“已完整验证”与 `porting.toml`/`hardware.toml`/`firmware/README.md` 的“未资格化”并存 | README/STATUS 2026-12-21 vs `porting.toml` summary + `hardware.toml` 四个 false + `firmware/README.md` “source-only … no clean-project device boot” | 可能把旧清洁室口径当否定，或把 README 声明当独立证据 | 报告按证据等级分层引用；实际采用前向作者确认权威状态与许可证 |
| 2 | A `docs/evidence/` 中 0 个 `hardware_verified: true`，设备类条目多为用户 QR/屏幕转录 | 147 JSON 解析结果；如 `usb-cdc-stage89-device-20261117.json` 的 `source` 写 “User-supplied decoded QR text … no independent device command”；`live-ramoops-device-44462593602-sysctl-rank1.json` 写 “raw log attachment and hash not supplied” | 作者设备记录不能升级为可独立复核的实机证据；launchd/桌面成功仅作者声明 | 只把 A 的 D1–D3 记为 `†作者记录`；D4/D5 标“尚未证实” |
| 3 | B1 的 `evidence/`、`out/` 被 `.gitignore` 忽略 | `.gitignore` 第 4–5 行；`git ls-files` 无 `evidence/`/`out/`；`porting.toml` 19 areas 中 16 implemented 且引用 device 证据 | B1 的实机结论均不可审计，只能采纳代码结构与方法论 | 向作者索取带哈希的日志/artifact；未获得前不得写成已证实 |
| 4 | B1 README/AGENTS 引用 HEAD 中已删除的 `drivers/PadNativeMetal/` | HEAD `d573282` 删 118 文件，迁移到共享 `../NativeMetal`；当前 `drivers/` 只有 `PadAudioHal` | 按 README 找源码会失败；用户态 GPU 源码需去上游取 | 固定上游 commit 与许可证后再评估；R1–R2 引用的源码资格降为方法论 |
| 5 | B1 文档版本口径漂移（`v206` / `v415` / `v425–v469` / `v468–v469`；`package/README.md` 旧 “storage pending”） | README 顶栏与基准写 `v206`；HEAD 提交消息 “v425-v469”；`AGENTS.md` 其他版本号 | 可能把旧版验证误当 HEAD 能力 | 只按 `d573282` 的源码/配置引用；性能数字标 `v206 作者声明` |
| 6 | B1 `package.yml` 为未替换模板 | 注释 “Replace the firmware repository below…”，`REPLACE/uefi-example` 占位；需 secret `UNIXNU_UNIQUE_CHIP_ID` | 无法用其 CI 复现“设备已验证”的镜像 | 仅作本地工具链文档；镜像构建命令需作者确认或自建 |
| 7 | B2 声称“已归档（2026-10-29）”但 GitHub API `archived: false` | README 顶部；API 返回 `pushed_at 2026-10-29`、`archived=false`（2026-12-22 查询） | 仓库状态描述可能失真；不影响其 README 记录内容的分级 | 按“里程碑后无提交的只读参考”处理；不依赖其维护或发布产物 |
| 8 | C README 称 “64 patches apply strictly…verified”，AGENTS 仍称补丁目标未适配 xnu-8796；README 引用不存在的 `scripts/dual_sys/` | README / `AGENTS.md` / `git ls-files` | 文档可信度下降；不能推断 C 可启动 | 以 `docs/HOST-VERIFY.md` 实际记录为准；只复用其主机验证方法 |
| 9 | C 的 `header_version=0` 与板级 v4 冲突；FD 构建非确定性（同源两哈希） | `board.toml` 注释；`docs/HOST-VERIFY.md` 表 | 其镜像不可直接作为可启动/可复现产物 | 不复用 C 的 boot.img/FD；如需 v4 自行扩展并验证 |
| 10 | UniXNU 设备登记表与仓库 HEAD 脱节 | FW `devices.toml`：tb710fu pin 首提交且 `record_error`；breezeczz 记录 `record_error`；caihong 条目指 Axiang-dev 且摘要为 bring-up 阶段 | 上游登记不能当验证结论，也不能用于判断 HEAD 能力 | 只作为“上游如何描述各仓库”的旁证 |
| 11 | TB321FU 主线自身证据边界（只读核对） | `HANDOFF.md` 00:45：尚未证明进入 XNU 早期；UEFI-only 热启只到菜单/exit；C1 CDC 的 VID/PID/串口/端点未实测；`1209:0001` 与 `TB710FUCDC001` 是从 TB710FU 原样拷贝的常量；`kernel.macho` 仅 prelink 产物；`data.dbr` 已构建 | 本报告所有借鉴都不得写成 TB321FU 已验证；主线仍处 UEFI-only 阶段 | 先解决“带 payload 的无损启动→XNU 入口→早期日志”，再谈外设 |

### 2.4 TB321FU 只读基线（供 §8–§12 对照）

- **已验证（TB321FU 实机或明确产物哈希）**：解锁 BL；96 个原厂关键分区 + 12 份 GPT 备份（SHA-256 校验）；`fastboot boot` UEFI 热启与 `--lzma` UEFI 启动；`LIVEFDT: x0=0xB73BF000 totalsize=102369` 与非零 `/memory/reg`；`UniXNURamDiskDxe`（device tree at `0xB33BF000`）与 `DarwinBoot.efi` 加载到 `UniXNU.efi`；`Tb321fuRamoopsDxe` 经 `console-ramoops-0` 回收 UEFI 日志（有少量位翻转）；`kernel.macho` 143,278,080 B（SHA-256 `6f9a3a85…b3a27`，prelink `0 unresolved / 0 stubbed`，`l2-gpu-verify.json=PASS`）；`data.dbr` 21,635,232 B（SHA `f00cb9e6…9467`）；`userdata-root.img` 云端未下载（14.13 GB zip / 期望 SHA `221d18c7…ccc7a`）；`vendor_boot_b.img`（默认/`stage1-gop-safe`）本地打包并逐字节核验。
- **尚未证实**：进入 XNU（入口/早期）；DarwinBoot 执行与内核装载；ADT 装载（`UNXNFAT1` 经 BootShim mailbox 解包与 FAT/`unixnu.toml` 读取已在阶段 2B 验证，但内核/ADT 装载未验证）；C1 USB CDC 枚举（VID/PID/接口/端点/序列号/PHY 未实测）；备份槽 TWRP 回收（仅干跑）；面板 DPU 时序；12 GiB 完整可用内存窗口（当前保守 `0x140000000` = 5 GiB，`chip_id=0x6050`）；`gpu-metal=1`/`dpu-scanout=2` 仅为参数存在，无 TB321FU 验证；`tb710fu-root-partition=userdata`、`tb710fu-*` 前缀参数名沿用 A，尚未证明在 TB321FU 生效。
- **主线当前门禁（读取时，历史快照）**：用户曾授权在 `userdata-root.img` 下载并 SHA-256 校验通过后按 `stage1-gop-safe` 首刷；**该条件性授权已按最新 `HANDOFF.md` 暂停，当前为零写入路线，禁止刷写/擦除/切槽/GPT 修改**；仅零写入 `fastboot boot` 已验证 payload 交接与 UniXNU 启动项，DarwinBoot/XNU 仍待测。本报告“尚未证实”结论不因下载动作或阶段 2B 进展而变为已证实。

---

## 3. 证据等级总览

### 3.1 项目 × 模块证据矩阵（每格独立评级）

> `†` = 作者记录/声明，非本线程独立复现。`—` = 该仓库无对应模块实现或未纳入。`H/S0` 表示仅有局部主机测试或主要停留在源码。

| 模块 | A（TB710FU） | A-UEFI | B1（breezeczz caihong） | B2（Axiang caihong） | C（NX769J） |
| --- | --- | --- | --- | --- | --- |
| 1. UEFI | **H**（清洁室 overlay 构建记录；部署固件另见 A-UEFI） | **D1†**（README 实机声明；仓库无原始设备日志） | **D1†**（porting/README 声明；`evidence/` 未入库） | **D1†**（README 屏幕转录：UEFI 菜单、UFS FAT32 `CAIHONGESP` payload、DarwinBoot 交接） | **H**（设计/DSC/52 DXE 提取/主机校验；未上机） |
| 2. DarwinBoot | **D2†**（设备 checkpoint/QR 到 XNU 早期；补丁与主机测试为 H） | —（静默交接为非独立模块记录） | **D2†**（README/配置声明到桌面；原始日志未入库） | **D2†**（README 转录 XNU 入口/kext/BSD init 到 launchd 调用） | **H**（组件选择/打包；未运行） |
| 3. XNU | **D3†**（`kalloc_init`、`STARTUP_SUB_SYSCTL`、`machine-lockdown` checkpoint 作者记录）；D4/D5 仅作者声明，**尚未证实** | — | **D4/D5†**（README/验收声称 v206–v469 桌面；原始日志未入库，仓库内可核验仅 S0/H） | **D3†**（BSD init 已执行、launchd 被调起后失败；屏幕日志转录） | **H**（Linux 编译链接与 prelink；`runtime_qualified=false`） |
| 4. ADT / DTB | **H + D3†**（`[payload.adt]` 配置、`docs/MEMORY_MAP_8GB.md` 方法、设备早期记录，均作者侧） | — | **D3–D5†**（`board.toml`/`opd2404.dts`/ADT 脚本；README 声明；证据未入库） | **D3†**（板级 DTS、ADT 身份配置；屏幕转录证明其身份走到根卷/launchd） | **H**（DTS + 库存 `vendor_boot.img` DTB 提取与内存表主机核对） |
| 5. RamDisk / 根卷 | **H**（CI 构建 `data.dbr`/`userdata-root.img`；86 MiB payload FAT）+ **D3–D5†**（作者声明持久化 Data/根卷已跑通） | — | **D4/D5†**（README 声明 300 GiB 直连 UFS，无 RAM disk；日志未入库）；`UNIXNUPAD` / `PadInitrdDxe` 可参考 | **D3†**（`rd=md0` 与真实 OS 卷均挂载成功；EAUTH 80 由补丁放行；HFS+ 根镜像未上机） | **H**（`userdata-root.img` 8.36 GB 与 Data seed 构建；未挂载） |
| 6. USB CDC / 调试日志 | **H**（CDC 协议/传输主机测试）+ **D1†**（`usb-cdc-stage89-device-20261117.json` 用户 QR 仅到 `machine_startup`，`hardware_verified:false`）；COM5 交互为作者声明 | **D1†**（README 称 CDC-ACM `1209:0001 TB710FUUEFI001` 双向交互已实机；无原始日志） | **D1†**（`PadUsbLogDxe` UEFI Bulk 日志设计+文档流程；原始未入库）；XNU CDC 未实现（仅控制器/PHY 探针） | **D3†（屏幕日志/心跳，作者转录）**；**未见 USB CDC 通道实现或证据** | **未实现**（仅 `serial=3` 参数，无传输驱动/脚本） |
| 7. GPU / NativeMetal | **D5†**（README/STATUS 完整桌面/游戏/OpenGL 声明 + `assets/verified/` addon 与 `SHA256SUMS.txt`；设备记录未独立复现） | — | **D5†**（README `v206` 基准与 `docs/caihong-dpu.md`、`gpu-acceptance-criteria.md`；证据/日志未入库；HEAD 已删本地前端） | **未实现**（`CONFIG_XNU_NATIVE_ADRENO=n`；显示/输入驱动未做） | **未实现**（GPU 组件未选，`ADRENO=n`） |
| 8. 存储与恢复 | **H + D3†/D5†**（UFS 补丁/主机测试；ramoops/QR/EDL/槽回退为作者记录与 README 声明） | **D1†**（README 称 UFS LUN4/SMMU `0x60`/切槽/EDL 已实机） | **D5†**（直连 UFS、双系统脚本；日志未入库）；Sahara/UEFI Log 恢复为文档流程，未入库结果 | **D3†**（UFS 窗口挂载真实 OS 卷、EAUTH 80 绕过；恢复工具未见） | **H**（仅构建/存储绑定扫描）；无恢复实现，`dual_sys` 脚本缺失 |
| 9. 构建与 CI | **H**（10 workflows、147 个 evidence JSON、run ID/SHA 记录齐全） | S0（仓库有 Artifacts，无 CI 记录） | **S0/H**（本地 Linux 工具链 + 14 个主机测试；`package.yml` 模板，无 CI 产物） | **H**（4 个 workflows 的构建/离线校验；HFS+ 根镜像仅离线校验） | **H**（`build.yml`/`data-seed.yml`/`porting-record.yml`；明示 build≠boot） |

### 3.2 矩阵解读

1. **可核验程度排序**：A（有库内设备记录但均为作者侧，且存在旧口径矛盾）≈ C（只有完整主机证据，诚实标注）> A-UEFI/B2（作者声明 + 部分屏幕转录，无原始日志）> B1（证据被忽略，版本声明最多但不可审计）。
2. **实机证据实际存在哪里**：
   - A：库内 `docs/evidence/` 的 147 个 JSON 中，设备类条目可追溯到 D1–D3 阶段的作者记录；但所有 `hardware_verified` 字段为 `false` 或无该键，**没有任何 `true`**；D4/D5 只见于 README/STATUS/配置注释。
   - B2：README 提供了最“像实机”的逐行屏幕转录（含 EAUTH 80 与 `vm_shared_region_start_address() failed`），但仍是作者转录、无原始文件/哈希；能支撑到 `D3†`，不能支撑 `D4`。
   - A-UEFI：README 逐项列“已实机验证”，无原始日志；可作 UEFI 模块设计参考，不是独立证据。
   - B1：仓库内没有 `evidence/`/`out/` 跟踪文件；其所有 D1–D5 都是作者文档/提交声明。
   - C：0 设备证据；全部为 H。
3. **不能从矩阵推出的结论**：不能因 B1 声称 D5 就把其数值、分区、时序、固件直接移植到 TB321FU；不能因 C 有 64 个补丁就认为 C 的内核可启动；不能因 A README 宣称完整桌面就把 A 的设备记录写成 D5。
4. **尚未证实的项目级关键点**：A 的 launchd/WindowServer/桌面长期稳定性；A-UEFI 全部“已实机验证”条目；B1 的 `v206` 基准及其后 `v425–v469` 的所有设备表现、直连 UFS/双系统/相机/USB OTG 验收；B2 的 HFS+ 根镜像能否挂载；C 的任何启动行为；TB321FU 的 XNU 入口与早期执行、C1 CDC 身份。


---

## 4. 九模块横向对比

> 路径均为各仓库内相对路径；提交见 §2.1 简写（A=`58abced`、A-UEFI=`b6523b4`、B1=`d573282`、B2=`1e3d718`、C=`2a265af`、FW=`f6d2ecb`、DB=`5243c68`）。等级一律按 §3 规则，`†` 表示作者记录/声明。本章按九个模块给出“各仓库的事实状态”；每个模块技术的三类归属——**A 类可直接借鉴的通用技术（§8）**、**B 类可参考但必须修改/实测（§9）**、**C 类当前不建议采用（§10）**——按同一模块编号（1–9）在对应章节逐项展开，不以本章的事实陈述替代三类判断。

### 4.1 模块一：UEFI（显示、内存、设备树、启动环境）

| 仓库 | 关键源码/配置（快照固定） | 事实状态与证据 | 等级 |
| --- | --- | --- | --- |
| A | `firmware/overlay/Platforms/Lenovo/tb710fuPkg/{tb710fu.dsc,tb710fu.fdf,Library/MemoryMapLib/MemoryMapLib.c}`、`firmware/overlay/Resources/Configs/tb710fu.toml`；`firmware/patches/0001-simplefb-validate-region-and-propagate-gop-errors.patch`、`0003-unixnu-menu-tools.patch`、`0005-unixnu-skip-second-menu.patch`；`firmware/README.md` 明写清洁室 overlay “source-only / no clean-project device boot”；`board.toml [firmware.defines]`：`DEVICE_MODEL="0"`、`ENABLE_SECUREBOOT="0"`、`MEMORY_PROTECTION="TRUE"`、`SHIP_MODE="FALSE"` | 构建记录 `docs/evidence/uefi-build.json` 等；`MemoryMapLib.c` 40 个 `gMemoryDescriptor`（含 `UEFI_FD 0xA7100000+0x300000`、`RAM_High 0x8C0000000+0x140000000`、`Ramoops_Reserved 0xAC300000+0x100000`、`USB 0x0A600000+0x200000`、40 个源区注释 “New hardware qualification is still required”）；README 的“UEFI 已实机验证”指向 A-UEFI | **H**（仓库内）；部署见 A-UEFI |
| A-UEFI | `Platform/Lenovo/tb710fuPkg/`：`Drivers/{Tb710fuDisplayDxe,Tb710fuTouchDxe,Tb710fuKeyInputDxe,Tb710fuPanelPowerDxe,Tb710fuBatteryDxe,Tb710fuUfsDxe,Tb710fuSlotDxe,Tb710fuCdcDxe,Tb710fuRamoopsDxe}`、`Applications/Tb710fuMenu`、`Library/{Pmic,BootSlot,Spi,MemoryMap,ConfigurationMap}Lib`；`Artifacts/SILICIUM_UEFI.fd` 3,145,728 B；构建参数 `-D TB710FU_BINARIES=TRUE -D FD_BASE=0xA7100000 -D FD_SIZE=0x300000 -D ENABLE_SECUREBOOT=0 -D DEVICE_MODEL=0 -D MEMORY_PROTECTION=TRUE -D SHIP_MODE=FALSE` | README 逐项标“已实机验证”（显示 GOP 3200×2000、电池 PMK8550 ADC5、NT36532 触控+内置固件、AW37504/SY7758 背光、SPMI 按键、UFS LUN4 + SMMU SID `0x60` + WLUN `0xD0`、CDC `1209:0001`/`TB710FUUEFI001`、EDL 9008、切槽）；无原始日志/哈希证明 | **D1†** |
| B1 | `firmware/Platforms/OnePlus/caihongPkg/{caihong.dsc,caihong.fdf,DeviceBuild.py,Include/*.inc}`、`Drivers/{PadInitrdDxe,PadUsbLogDxe,PadProbeResetDxe}`、`Library/{MemoryMapLib,ConfigurationMapLib,PadRamDiskBootManagerLib}`、`Resources/Configs/caihong.toml`；`firmware/patches/{bootshim-image-size,darwinboot-dxe-console,darwinboot-opd2404-handoff,darwinboot-opd2404-log,darwinboot-opd2404-ram-aperture,darwinboot-opd2404-window,darwinboot-opd2404-watchdog,darwinboot-opd2404-display-watchdog,mu-entry-fdt}.patch` 与 5 个 `opd2404-*.S`；`board.toml [firmware]`、`[bootimg.image] base=0xA7100000 header_version=4` | `caihong.dsc`：`SOC_TYPE=2`、`!include LanaiPkg/LanaiPkg.dsc.inc`、FB 3000×2120、FD 0xA7100000/0x400000（比 A 的 3 MiB 大 1 MiB，借 DEBUG 字符串等）、大量 `PAD_*` 开关；`porting.toml` `firmware=implemented` 且含 device 类证据记录（原始文件未入库）；README/文档有实机流程描述 | **D1†** |
| B2 | `uefi-overlay/{build_uefi.py,Platforms/OnePlus/caihongPkg/caihong.fdf,Resources/DTBs/caihong.dtb}`、`urefi-overlay/.../CaihongInitrdDxe` 与 `patch-amfi-pmgr-name.py`、`patches/uefi-integration.patch`、`uefi-overlay` 内 `Main.c` 加 `CpuDeadLoop()`；`board.toml [firmware] config="caihong"`、`[ipsw] product="iPad7,1"`、`chip_id=0x8011` | README 转录/表列：UEFI 启动与 UniXNU 菜单、payload UFS FAT32 `CAIHONGESP`、DarwinBoot 交接均“已验证”；显示/输入驱动“未做”；HFS+ 根镜像未上机；证据为 README 转录，无原始文件 | **D1†** |
| C | `firmware/Platforms/ZTE/nx769jPkg/{nx769j.dsc,nx769j.fdf,nx769j.dec,DeviceBuild.py}`、`Include/*.inc`、`Library/{MemoryMapLib,ConfigurationMapLib}`、`firmware/Resources/Configs/nx769j.toml`；`docs/UEFI-FIRMWARE.md`：Lanai SM8650、FD `0xA7100000/0x300000`、FB 1116×2480、6 个必需模块、SEC entry-arg HOB `DAEE82E6-8090-4E72-BFB9-78C13CD4E359`、`UniXNURamDiskDxe` 必须内嵌 FV；`firmware/README.md` 52 个从原机 `uefi.img` 提取的 DXE | `docs/HOST-VERIFY.md`：`SILICIUM_UEFI.fd` 构建成功 3,145,728 B、`52/52 present`；明确 “build, not a boot”；FD 两次同源构建哈希不同（非确定）；未上机 | **H** |
| 小结 | A 的清洁室 overlay 最贴近当前 TB321FU 已有骨架（TB321FU 已有 `MemoryMapLib`/`Tb321fuRamoopsDxe` 等自有 overlay），A-UEFI 是 TB710FU 的部署固件声明；B1 的 UEFI 定制最深但绑定 OPD 的 `PAD_*` 与原机 DXE；B2 的 UEFI overlay 仅支撑到 bring-up 菜单/载荷；C 仅提供可审查的主机设计。**任何 UEFI 数值（FD base/size、内存表、面板、触控固件、槽位、CDC 身份、EDL 地址）都不能跨板复制** | | |

### 4.2 模块二：DarwinBoot 到 XNU 的交接

| 仓库 | 关键源码/配置 | 事实状态与证据 | 等级 |
| --- | --- | --- | --- |
| A | `firmware/patches/0002-darwinboot-lzma-kernel.patch`（`IsLzmaKernel()` 识别 `0x5D` 首字节 + 字典大小，`LzmaUefiDecompressGetInfo/LzmaUefiDecompress` 在受限窗口展开，注释 “A plain Mach-O kernel is unaffected”）；`0004-darwinboot-handoff-stages.patch`（保留 `TB_HANDOFF_COLOR` 5 个阶段宏，`mov x12, xzr` + `b 2f` 跳过色带绘制，保持 `x0=boot_args`/`x1=entry`、cache/MMU/TLB 清理原样）；`board.toml [payload] size_mib=86`、`kernel_args`；`[payload.adt]`；`scripts/prelink-tb710fu-kernel.py` | `docs/evidence/xnu-entry-probe.json`：`stage="unsigned-entry-bar-probe"`、`hardware_verified:false`、`signed:false`；`docs/evidence/live-checkpoints-*`/`live-ramoops-*` 的设备记录（作者 QR/转录）显示交接后能到 XNU 早期 checkpoint；README/STATUS 的桌面结果仅作者声明；`firmware/patches/README.md` 称 0002 曾仅 host-reviewed（本快照 doc 未设备运行证明） | **D2†**（作者记录）+ H |
| A-UEFI | 提交 `b6523b4` “silent boot (disable framebuffer debug logs, GraphicsConsoleDxe, and DarwinBoot handoff screen)”；README 称 CDC 串口在 `ExitBootServices` 后干净交接给 macOS `TB710FUCDC001` | 无独立 DarwinBoot 模块设备日志；为 A 的 UEFI 侧声明 | D1†（UEFI 侧） |
| B1 | `firmware/patches/darwinboot-opd2404-{handoff,log,ram-aperture,window,watchdog,display-watchdog}.patch`、`darwinboot-dxe-console.patch`、`opd2404-clock-{keep-display,frame-sample,claim-scanout,trace-cleanup}.S`、`opd2404-ufs-device-ready.S`；`board.toml [payload] tools=true loader="firmware" kernel_args=["-v","serial=3","vc-text=1","exec-log=1","smp=1","armcpu-edge=1",…]`、`[payload.adt] owned_memory_size="0x200000000" chip_id="6050" unique_chip_id="required"`；`[kernel.prelink] kernelcache_sha256=7e467fe7… early_security_init="…AppleMobileFileIntegrity=0xfffffe00098497a8"` | `porting.toml` configuration/firmware 等为 implemented 且记录 device 证据路径；README `v206` 基准声称已到桌面；`evidence/`/`out/` 被忽略无法复核；`darwinboot-opd2404-window.patch` 把 `BLOCK_SIZE SIZE_2MB` 改 `SIZE_32MB`（16 KiB 页/内存布局相关） | **D2–D5†**（声明，未可审计） |
| B2 | `board.toml [payload] volume="CAIHONGESP" size_mib=384 loader="firmware" kernel_args=["-v","serial=3"]`、`[payload.adt] root_match_volume_uuid="366B077F-…" chip_id="0x207" owned_memory_size="0x80000000" packed_data_ramdisk=false ipad_identity=true`；`[kernel.prelink] kernelcache_sha256=f18b4df8… slide="-0x1000000"`，`early_security_init` 注释掉；`scripts/make-caihong-adt.py`、`scripts/make-owner-policy.py`、`scripts/patch-xnu-entry-probe.py` | README 转录日志显示 DarwinBoot 交接后 XNU 入口、MMU、kext 全量加载、AMFI PMGR 检查 patch 已过；说明板级 `chip_id=0x207`/iPad 身份可走到 BSD init；无独立原始文件 | **D2†** |
| C | `components.include` 含 `DarwinBoot`、`XnuPrelink`；`board.toml [payload] volume="NX769JESP" size_mib=208 loader="firmware" packed_data_ramdisk=true kernel_args=["-v","serial=3"]`、`[payload.adt] chip_id="207" owned_memory_size="0x80000000" root_match_volume_uuid="97A3EB1A-…" ipad_identity=false unique_chip_id="required"`；`docs/FLASHING.md` 给 `fastboot boot` 流程 | 仅主机侧产物：`payload.img` 218,103,808 B、`boot.img` 220,344,320 B（`docs/HOST-VERIFY.md`）；prelink 四 flags 全 false；无运行 | **H**（未启动） |
| 小结 | A 的 0002+0004 是当前与 TB321FU 同构且已逐字节同步的基础；B1 的 handoff/ram-aperture/window 补丁属 16 KiB + OPD 8 GiB 板级（不可原样套用），但其“串口/日志导出点在交接后仍可用”的设计值得借鉴；B2 证明了一条**未经验证于 TB321FU 的**极简 iOS bring-up 链（`serial=3` + 补丁放行认证）；C 只做配置/打包 | | |

### 4.3 模块三：XNU（是否进入执行、补丁与配置）

| 仓库 | 关键源码/配置 | 事实状态与证据 | 等级 |
| --- | --- | --- | --- |
| A | `patches/xnu/core/` 26 个：`0001-tb710fu-gate-owner-authenticated-open`、`0002-tb710fu-gate-optional-exit-trace`、`0003-tb710fu-kernel-stack-alignment`、`0004-native-4k-bootstrap-pool-9g`、`0005-tb710fu-cdc-kernel-log-tap`、`0006-tb710fu-source-storage-start`、`0007-tb710fu-cdc-start`、`0008-tb710fu-prelink-overlap-no-hint`、`0009-tb710fu-smp-secondary-reset-vector`、`0010-tb710fu-macos27-services`、`0011-tb710fu-macos-user-va-pmap`、`0012-tb710fu-lockdown-mode-state-public`、`0013-tb710fu-macos-desiredvnodes`、`0014-tb710fu-panic-cdc-persist`、`0015-tb710fu-watchdogd-critical-exit`、`0016-tb710fu-kev-post-large-mbuf`、`0017-tb710fu-vmm-present-proc-filter`、`0018-tb710fu-macos-pageout-balance`、`0019-tb710fu-macos-idle-compressor`、`0020-tb710fu-memorystatus-clean-warn`、`0021-tb710fu-adhoc-library-validation`、`0022-tb710fu-audio-hal-mount`、`0023-tb710fu-amp-edge-scheduler`、`0024-tb710fu-root-data-space`、`0025-tb710fu-platform-sleep`、`0026-tb710fu-necp-allow-local-network`；`patches/xnu/gpu-abi/` 7 个；`configs/tb710fu_macos_defconfig`（owner 链全 y）；`scripts/prelink-tb710fu-kernel.py`；`docs/expected`…无独立 kernel log | `docs/evidence` 147 JSON（见 §6）；设备 checkpoint 到 `machine-lockdown`/`kalloc_init`/`STARTUP_SUB_SYSCTL`；`configs/tb710fu_macos_defconfig` 第 24 行注释承认 run `45214948832` launchd 曾退出 0；README/STATUS 称完整桌面（作者声明）；无独立原始用户态日志 | **D3†**；D4/D5 未证实 |
| B1 | `patches/xnu/` 系列：`opd2404-native-16k.patch`、`opd2404-ufs-data-mount.patch`、`opd2404-verified-authapfs.patch`、`opd2404-verified-cryptex-lc.patch`、`opd2404-source-storage-start.patch`、`opd2404-user-va.patch`、`opd2404-main-ram-aperture.patch`、`opd2404-outside-ram-virtual-range.patch`、`opd2404-pm-quiesce-restart.patch`、`opd2404-shutdown-phase.patch`、`opd2404-cpu-idle.patch`、`opd2404-edge-scheduler.patch`、`opd2404-sched-clutch-tg.patch`、`opd2404-ccidx-cache-info.patch`、`opd2404-lockdown-state-abi.patch`、`opd2404-macos-library-validation.patch` 等；`patches/xnu/edge-series`、`soc-series`、`upstream-*.patch`；`configs/opd2404_macos_defconfig`、`configs/opd2404_storage_macos.config`（`CONFIG_XNU_SOURCE_STORAGE=y`、`OWNER_*=y`、`NATIVE_RAM_BLOCK=y`）；`scripts/build_pad_storage_kernel.py`、`prelink_pad_kernel.py`、`scripts/check_pad_16k.py` | `porting.toml` 19 areas 中 16 implemented（含 device 类 evidence 记录路径，但路径被忽略）；README/提交 `v206`→`v425–v469` 声称完整桌面、原生 16 KiB、14.33 GiB；`check_pad_16k.py` 自注 “Compile-time machine constants only; no kernel or device execution”；无入库设备日志 | **D4/D5†**（声明）；库内 H/S0 |
| B2 | `board.toml`：`[ipsw] iPad_Pro_HFR_17.7.11_21H461`、`[kernel.prelink] early_security_init` 注释、`slide="-0x1000000"`、`kernelcache_sha256=f18b4df8…`；`configs/caihong_defconfig`、`caihong-ufs_defconfig`（UFS/MOBILE_DISPLAY=y、ADRENO=n、OWNER_*=n）；`scripts/patch-amfi-pmgr-name.py`、`patch-xnu-console.py`、`xnu-console.c`、`.github/scripts/patch-xnu-source.py`；`drivers/NativeUfs/` | README 转录：XNU 入口/MMU/kext 全量加载/AMFI PMGR 绕过/BSD 初始化均“已验证”，并在真实 OS 卷 `bsd_init: Calling launchd` 后报 `vm_shared_region_start_address() failed`；无原始日志 | **D3†** |
| C | `patches/xnu/series` 64 条（重基于 xnu-8796，目标 iOS 16.5）；`configs/nx769j_defconfig`（`CONFIG_XNU_NATIVE_UFS=y`、`VIRTIO_BLOCK=y`、`TRUST_CACHE_RUNTIME=y`、`CS_HASH_CACHE=y`、`CRYPTO_BOOTSTRAP="prelinked"`、`DT_PANIC_REGION=y`、`ADRENO=n`、`EXTRA_LD_ARCHIVES` 强制加载 `libStorageBindings.a`/`libVerifiedRoot.a`）；`os-profiles/ios-16.5-20F66/profile.toml`、`os-profiles/.../patch-rebase.md` | `docs/HOST-VERIFY.md`：11 个 archive builders + link + prelink 全过；`emit_prelink.py` 记 `instruction_relocation_complete`/`abi_qualified`/`loadable`/`runtime_qualified` 全 false；README 明示 experimental candidate, not runtime-qualified | **H** |
| 小结 | 只有 A 提供可核对到“设备早期 checkpoint 级”的库内记录（作者侧）；B1 声称的成熟度最高但证据未入库；B2 证明 iOS 17 + 4 KiB 路线能到 launchd 但卡在 dyld 共享缓存；C 仅证明可构建。TB321FU 的 4 KiB/macOS 27.3 与 A 同源，A 的 core/gpu-abi 补丁为当前基线；B1 的 16 KiB 与 B2/C 的 iOS 路线不得直接套用 | | |

### 4.4 模块四：ADT / DTB（SoC 决定项与主板决定项）

| 仓库 | 关键源码/配置 | 事实状态与证据 | 等级 |
| --- | --- | --- | --- |
| A | `board.toml [payload.adt]`：`chip_id="0x6050"`、`owned_memory_size="0x180000000"`、`owned_memory_excluded_ranges=64`、`owned_memory_outside_ranges=64`、`owned_memory_outside_reserved=["0xa6100000:0xf00000","0xd0000000:0x10000"]`；`[adt.product.string] artwork-display-gamut="sRGB" ideal-screen-colorspace="sRGB"`；`[adt.product.u32] partially-occluded-display=0`；`docs/MEMORY_MAP_8GB.md`（live FDT/TWRP 交叉校验，35 个固定 reserved、5 GiB 连续窗口 `0x8C0000000..0x9FFFFFFFF` 来源）；`scripts/check-tb710fu-memory-map.py`；`firmware/overlay/.../MemoryMapLib.c` | `docs/evidence/userdata-apfs-root-uuid-43724852936.json` 校验 APFS 卷 UUID 与 ADT `boot-uuid`/root-matching 匹配（作者记录）；`board.toml` 注释记录 `model='Mac17,11'`、35 product properties 生成；ADT 数值可由源码/脚本追溯，但设备侧身份匹配为作者记录 | **H + D3†** |
| B1 | `dts/opd2404.dts`（`/include/ "sm8550.dtsi"`，覆盖 8 核 E/P 类型，`memory@a00000000 reg=<0xa 0x0 0x2 0x0>`）；`board.toml [adt.root.string] model="OPD2404" target-type="caihong" target-sub-type="OP5D77L1" compatible="oneplus,opd2404" manufacturer="OnePlus"`、`[adt.product.string]`、`[adt.defaults.u32] sleep-disabled=1 "kern.maxvnodes"=227423`；`[adt.chosen.string] boot-uuid/apfs-preboot-uuid="A1F403C5-3F35-493E-9265-223E2549ECF9"`；`scripts/pad_adt_identity.py`、`compose_pad_dtb.py`、`prepare_pad_ufs_gpt.py` | README 报 14.33 GiB 可用（`15,386,345,472` B），`docs/caihong-dpu.md` 有 live FDT bank bit 对照（文档，无原始文件）；`porting.toml` memory/storage/display=implemented+device 记录 | **D3–D5†** 声明（未可审计） |
| B2 | `board.toml [ipsw]`（iPad7,1/iOS 17.7.11）与 `[payload.adt] root_match_volume_uuid="366B077F-…" chip_id="0x207" owned_memory_size="0x80000000" cpu_regs="0" psci_method="smc" ipad_identity=true`；`uefi-overlay/Resources/DTBs/caihong.dtb`；`scripts/make-caihong-adt.py`、`make-owner-policy.py`、`unwrap-img4.py`、`place-root-at-offset.py`、`build-userdata-gpt.py` | README 转录证明该 ADT 身份/根卷 UUID 能走到根卷匹配与 `bsd_init: Calling launchd`；无原始 DTB 文件/日志入库 | **D3†** |
| C | `dts/nx769j.dts`（include `sm8550.dtsi`，CPU 2×A520+5×A720+1×X4，`memory@80000000 reg=<0 0x80000000 0 0x80000000>`，`splash_region` `0xe3940000+0x2b00000`，GPU/GMU/SMMU 节点保持 disabled）；`board.toml [payload.adt] chip_id="207" owned_memory_size="0x80000000" root_match_volume_uuid="97A3EB1A-…" cpu_regs="0" psci_method="smc" packed_data_ramdisk=true ipad_identity=false`；`device-inputs.md`（`sgdisk`：userdata=sda12、32 entries/12 used；实测 GPT/panel/DRAM/volume UUID 来源）；`scripts/extract-firmware-dtb.py`、`check-memory-map.py`、`extract-root-volume-uuid.py` | 主机侧 DTS 编译/解析校验通过；内存表与库存 `vendor_boot.img` 提取的 Pineapple v2 DTB 核对（`check-memory-map: 64 descriptors, 37 fixed reservations`）；无设备运行 | **H** |
| 小结 | A/B1/B2 都是 `sm8550.dtsi` 复用 + 板级覆盖，C 设计同源；**可跨 SM8650 的只有 SoC 公共节点（GIC 0x17100000、UFS 0x1d84000/0x3000、GPU 0x3d00000、GMU 0x3d6a000、GPU SMMU 0x3da0000 等，见 C `board.toml` 注释）**；CPU 拓扑、内存 bank、reserved-memory、splash、面板、触控、ADC/UUID/芯片序列号、`chip_id/model/compatible` 全部板级。A 的 `owned_memory_size=0x180000000`、B1 `0x200000000`、B2/C `0x80000000` 都不是 TB321FU 值 | | |

### 4.5 模块五：RamDisk / 根卷（创建、传递、识别、挂载）

| 仓库 | 关键源码/配置 | 事实状态与证据 | 等级 |
| --- | --- | --- | --- |
| A | `board.toml [payload] size_mib=86`（payload FAT 内放 LZMA 内核约 24.2 MiB、Data seed 约 21.8 MiB、TrustCache 约 451 KiB 及 addons）；`firmware/patches/0002-darwinboot-lzma-kernel.patch`；`docs/evidence/uefi-handoff-stages-build.json`（列 `UniXNURamDiskDxe` 等交接阶段）；`scripts/build-tb710fu-source-storage-archive.py`、`.github/workflows/macos-userdata.yml`（`data.dbr` + `userdata-root.img` + sensors.pack）；`docs/USB_CDC_PORT.md` 说明 `UNIXNURAMDISK` 作为 initrd 块设备；`board.toml` `data-persist=2` | 构建产物有哈希；README/STATUS 声称从 UFS APFS 根卷启动并持久 Data；设备类记录见 §6（作者侧）；`data.dbr` 与 `userdata-root.img` 的 CI 产物格式来自 FW 的 standard profile（`DBRDISK1`/`SHNGROOT`） | **H + D4/D5†** 声明 |
| B1 | `firmware/Platforms/OnePlus/caihongPkg/Drivers/PadInitrdDxe/PadInitrdDxe.c`（识别 packed FAT `UNXNFAT1`，向 `/chosen` 写 `linux,initrd-start`/`linux,initrd-end`，校验大小与块对齐，`ABL may prepend all or part of the vendor ramdisk`）；`Library/PadRamDiskBootManagerLib/PadRamDiskBootManager.c`；`board.toml [payload] volume="UNIXNUPAD" size_mib=256`、`[payload.runtime] data_gib=32 data_seed_tool="scripts/make-macos-data-seed.py" boot_shims=true gpu_addon=true trust_components=[...]`；`scripts/make_pad_data_linux.py`、`build_pad_boot_runtime.py`、`stage_pad_dualmode.py`、`scripts/package.sh` | README 称采用直连 UFS（无 RAM disk）但仍保留 payload FAT 与 Data seed；`porting.toml packaging=planned`（与 README 口径不一致）；无入库产物/设备日志 | **D5†** 声明（库内 S0/H） |
| B2 | `board.toml [payload] volume="CAIHONGESP" size_mib=384`、`packed_data_ramdisk=false`；`pack-hfs-userdata.py`（将 HFS+ 根镜像封装成 SHNGROOT 供驱动读取）、`build-userdata-gpt.py`、`place-root-at-offset.py`、`.github/workflows/iosroot.yml`、`userdata.yml`；`uefi-overlay/.../CaihongInitrdDxe` | README 转录：`rd=md0` 恢复镜像 APFS 与真实 OS 卷两种根都已挂载成功并调起 launchd，但被 EAUTH 80（补丁放行）与共享缓存卡住；HFS+ 根镜像仅离线校验，**待上机**；`[userdata] first_lba=3769068 last_lba=123786234` | **D3†**（根卷挂载阶段） |
| C | `board.toml [payload] volume="NX769JESP" size_mib=208 packed_data_ramdisk=true`；`scripts/build-data-seed.py`、`test_build_data_seed.py`、`.github/workflows/data-seed.yml`；`docs/HOST-VERIFY.md` Data seed 节：run `41026291337`，macOS runner 用 `hdiutil` 产 `data.dbr`（注：文档一处 artifact 大小 567,485 B 与下载 `nx769j-data.dbr` 970,848 B 表述不一致，以 run 产物为准）；`board.toml [userdata] first_lba=3302184 last_lba=124002298`、`windows=[OS,SystemOS]` | 仅主机构建（payload 内 `EFI/UniXNU/unixnu.toml` 列表 `initrd="Payloads/scratch-data.img"`）；无设备挂载；iOS 16.5 的种子事务/守护进程与 macOS 27.3 不同 | **H** |
| 小结 | TB321FU 已采用 86 MiB payload FAT + `data.dbr`（与 A 同构）；A 的 `data-persist=2` 与 B1 的 `PadInitrdDxe` 是两条可参考路径，但 `UNIXNUPAD`/`CAIHONGESP`/`NX769JESP`、UUID、LBA、窗口配置不可复用；B2 的 HFS+ 路线是**未上机**的替代根卷方案，不进入当前主线方案 | | |

### 4.6 模块六：USB CDC / 调试日志（枚举、初始化、输出与捕获）

| 仓库 | 关键源码/配置 | 事实状态与证据 | 等级 |
| --- | --- | --- | --- |
| A | `package/Tb710fuUsbCdc/{CdcAcmProtocol.c,CdcAcmProtocol.h,CdcLogRing.c/h,CdcTransportGuard.c/h,CdcDwc3.c/h,CdcXnu.c,CdcKernelTap.c/h,CdcHardware.h,CdcBoardPower.h,CdcQcomRpmh.h,Test/}`；`patches/xnu/core/0005-tb710fu-cdc-kernel-log-tap.patch`、`0007-tb710fu-cdc-start.patch`、`0014-tb710fu-panic-cdc-persist.patch`、`patches/xnu/gpu-abi/0003-tb710fu-bindfs-rootless-label.patch`；`docs/USB_CDC_PORT.md`：DWC3 `0x00a600000`、SMMU stream ID `0x40`、eUSB2 PHY `0x088e3000`、`VID:PID 1209:0001`、serial `TB710FUCDC001`、Windows `COM5`、交互命令 `edl`/`reboot`；`scripts/check_usb_cdc_{protocol,hardware,transport}.py`、`tests/live_console_capture_test.c` | `CdcXnu.c` 硬编码 `physical, 0x1209, 0x0001, "TB710FUCDC001"`；`CdcTransportGuard.h` `TB710FU_CDC_DWC3_STREAM_ID 0x40`、`DMA_BYTES 0x4000`；主机 ASan/UBSan 测试；`docs/evidence/usb-cdc-stage89-device-20261117.json` 明注 `hardware_verified:false`、`source` 为用户 QR 文本、最后观察阶段 `machine_startup`、`BSD/CDC not yet observed`；README/STATUS 称 COM5 交互 shell 已实机（作者声明，无独立核验） | **H + D1†**；D3/D4 声明 |
| B1 | UEFI Bulk 日志驱动 `firmware/Platforms/OnePlus/caihongPkg/Drivers/PadUsbLogDxe/PadUsbLogDxe.c`：`VID 0x1209/PID 0x0001`、`mProduct="OPD2404 UEFI Log"`、`mSerial="UNIXNUPADDBG001"`、接口类 `0xff`、Bulk IN `0x81`、`LOG_LIMIT=256 Ki`（每次导出上限）、只读 `AdvancedLoggerAccessLibGetNextFormattedLine`；`scripts/pad_usb_firmware_log.py`（主机校验 VID/PID/product/serial 与 sysfs 端口路由）、`pad_usb_build.py`、`tools/PadFirmware`、`device.json`（`reserved_cdc_serial:"UNIXNUPADDBG001"`、`adb_serial/fastboot_serial:"e04f9d16"`） | 文档 `docs/usb-and-device-debugging.md` 给出完整主机命令与流程；README 的 USB 项只声明 DWC31 探针/路径，**未声明 XNU CDC 串口控制台**；原始日志未入库 | **D1†**（UEFI Bulk，作者声明/文档）；XNU CDC 未实现 |
| B2 | 屏幕转录日志显示“内核日志上屏+心跳”已验证（`scripts/xnu-console.c`、`patch-xnu-console.py`、`fbconsole`）；未见 USB CDC 组件或 `1209:0001` 实现 | 无 CDC 设备证据；仅屏幕控制台（作者转录） | D3†（屏幕日志）；CDC 未证实 |
| C | 无 CDC/日志组件；全仓未见 `1209:0001` 实现 | 无 | **未实现** |
| 小结 | TB321FU 当前 `port/tb321fu/package/Tb710fuUsbCdc/` 是从 A 原样复制的实现，`CdcXnu.c` 中 `0x1209, 0x0001, "TB710FUCDC001"`、SID `0x40`、PHY `0x088e3000`、DWC3 `0x00a600000` 都**不是 TB321FU 实测值**；主线 HANDOFF 也已明确其 VID/PID/接口/端点/序列号/PHY 未实测。B1 的 UEFI Bulk Log 是“XNU CDC 未通时的替代诊断通道”思路，但身份/端点/端口绑定必须重做 | | |

### 4.7 模块七：GPU / NativeMetal（Adreno 750 边界与验证程度）

| 仓库 | 关键源码/配置 | 事实状态与证据 | 等级 |
| --- | --- | --- | --- |
| A | `package/Tb710fuA750/`（`Tb710fuA750Driver.cpp`、`ShengGmu*`、`QcomRpmh.c`、`Tb710fuAddon.c`、`GpuPowerBoard.h`、`Tb710fuA750CpSource.h/DcvsSource.h/HfiSource.h/ZapSource.h`）；`package/GopDisplayStart.cpp`、`GopDisplaySupport.cpp`、`GopDisplayTiming.h`、`GopDisplayLayout.h`；`patches/native-metal/` 47 个（`0001-reflect-air-stage-input-attributes` … `0048-a750-small-cp-memcpy-coalesce`）；`external/NativeMetal` 指向 `UniXNU/NativeMetal`（子模块 pin `db624fa171b0a414a6fd400b20a479749941d123`）；`assets/verified/`（`v55-nativemetal-touch-wifi-bt.gpuaddon` 28,995,528 B、`v55-nativemetal-touch-wifi.trustcache`、`SHA256SUMS.txt`）；`docs/GPU_REFERENCE_A750.md`、`docs/POWER_BATTERY.md` | README/STATUS 声称 Adreno 750v2 NativeMetal 已实机：零 Vulkan、DCVS 最高 903 MHz、OpenGL 4.1/MoltenVK、MCPE 114.3 FPS 等；`assets/verified` 给出哈希（author 侧资产）；`patches/ufs/0012-tb710fu-dpu-scanout.patch` 自注写作时未验证；库内无独立游戏/桌面上机原始日志 | **D5†**（作者声明 + 资产哈希；未独立复现） |
| B1 | 内核侧 `package/PadA750*.inc`（`BlockCycles/Bo/CacheRanges/ClientVm/ClockObserve/Coherence/Cp/Dcvs/GmuClocks/GmuDma/GmuFirmware/GpuDma/Graphics/HfiStartup/ImportedRead/JobPhases/RpmhObserve/Scm/Segments/SlabPool/SmmuObserve/Zap`）、`PadDpu*.inc/h`、`PadDpuUbwc.h`、`PadDpuWriteback*`、`PadDpuVblank.inc`、`PadDpuSurface.h`；`patches/adreno-metal/` 14 个板级 + `upstream/` 5 个、`patches/adreno740/` 4 个、`patches/mesa/`、`patches/metal2vulkan/`；用户态 GPU 前端已从 HEAD 删除（`drivers/PadNativeMetal/` 118 文件），迁到 `../NativeMetal`；`docs/caihong-dpu.md`、`docs/gpu-acceptance-criteria.md`（6 项验收）、`tests/pad_dpu_*.cpp`、`tests/pad_a750_progress.cpp` | 域口径：README/提交声称多轮验收通过（Cyberpunk 2077、原神、Geekbench 8/8、llama.cpp、7-Zip、桌面动画；`v206` 基准），但 `evidence/`/`out/` 未入库；DPU 面板为 3000×2120 双 DSI 120/144 Hz、UBWC 配置 `0x103e/3/1`、8 GiB 压缩 VA 预留、`kern.compressor_pool_multiplier=4`，均 OPD2404 专属 | **D5†** 声明；库内 S0/H |
| B2 | `CONFIG_XNU_NATIVE_ADRENO=n`、`CONFIG_XNU_NATIVE_MOBILE_DISPLAY=y`（但 README 明说显示/输入驱动未做）；`drivers/CaihongPmgrNub/`、`kits/caihong/MobileDisplayProviderProbe.cpp`、`scripts/build-caihong-legacy-display.py`、`build-native-mobile-display.py` | 未见 GPU/DPU 实机证据；README 未完成表列示显示驱动未做 | **未实现**（显示/GPU） |
| C | 组件不含 `Adreno740/AdrenoMetal/Sm8550Platform/AdrenoPM4/AdrenoFirmware/ArmSmmu4K`；`configs/nx769j_defconfig` `CONFIG_XNU_NATIVE_ADRENO=n`；`dts/nx769j.dts` GPU/GMU/SMMU 节点保持 disabled；`board.toml` 注释称 Adreno 750 无合格驱动 | 仅构建 headless 内核 | **未实现** |
| 小结 | A 的 `Tb710fuA750` + `patches/native-metal/0001..0048` 是当前 TB321FU 内核 seam 的直接来源（TB321FU 只有 `0001..0019`，缺 `0020..0048`）；B1 的价值在于 A750 在另一块 8 核 16 KiB 板上的 DPU 同步/UBWC/回写/GPU 验收经验与 `gpu-acceptance-criteria.md` 的方法；**面板时序、UBWC bank、DPU 分片、GMU/ZAP/DCVS 固件与 OPP 是板级**；B2/C 无 GPU 方案 | | |

### 4.8 模块八：存储与恢复（UFS/APFS、根/Data、失败回收）

| 仓库 | 关键源码/配置 | 事实状态与证据 | 等级 |
| --- | --- | --- | --- |
| A | 存储：`patches/ufs/` 12 个（`0001-sm8650-compatible`、`0002-transactional-handoff`、`0003-minimal-source-runtime`、`0007-quiescent-counter-spin`、`0008-runtime-root-partition`、`0010-event-driven-root-publication`、`0011-root-settle-and-stage`、`0012-tb710fu-dpu-scanout`、`0013-tb710fu-sm8650-ufs4-irq-zerocopy`、`0014-tb710fu-split-root-data-partition`、`0015-tb710fu-atomic-slot-count`、`0016-tb710fu-stream-prdt`）、`package/{SourceStorage.cpp,SourceRootBinding.cpp,SourceRootPolicies.cpp}`、`package/Tb710fuSourceStorage/`、`docs/SOURCE_STORAGE_ABI.md`、`docs/FLASH_UFS.md`；恢复：`docs/FLASH_UFS.md`（槽 b 7 次失败回槽 a、`fastboot --set-active=a`）、旁路 `unixnu-tb710uefi` 的 `Tb710fuRamoopsDxe` + OneSend QR、`scripts/check_ramoops_snapshot.py`、`check_live_log_*.py`、`scripts/legacy-display-26C5035r.json`；`docs/USB_CDC_PORT.md` 的 `edl`/`reboot` 命令 | UFS 补丁/主机测试与构建证据；`docs/evidence/{ufs-integrated-*,storage-abi-*,nufs-*-signed-*,nufs-dualpartition-signed-44835102754,userdata-apfs-root-uuid-43724852936}.json` 为构建/用户记录；`live-ramoops-device-*` 为作者设备记录；README/STATUS 称 70 GiB `userdata` + 144.71 GiB `unixnu` 双分区（TB710FU GPT）、APFS 根+持久 Data 与 App Store/FairPlay 已通（声明） | **H + D3†/D5†** |
| B1 | `package/{SourceStorage.cpp,SourceRootBinding.cpp,SourceRootPolicies.cpp,DirectUfsData.inc,PadUfsBootTrace.inc,PadUfsSmmu.h}`；`patches/xnu/opd2404-{source-storage-start,ufs-data-mount,ufs-panic-trace,verified-authapfs,verified-cryptex-lc,outside-ram-virtual-range,pm-quiesce-restart,shutdown-phase}.patch`；`scripts/{build_pad_source_storage.py,install_pad_ufs.py,prepare_pad_ufs_gpt.py,make_pad_data_linux.py,make_pad_root_policies.py,inspect_pad_ufs_userdata.py,pad_sahara_recover.py,read_pad_boot_trace.py,pad_remote_boot.py}`、`systemd/` watchdog 服务、`docs/usb-and-device-debugging.md` | `board.toml [userdata] 3769068..123786234`；README 声称 300 GiB 直连 UFS LUN 0（1 GiB Boot FAT + 17 GiB Verified System + 282 GiB 可写 APFS Data），零拷贝一致 DMA 与双系统共存已实机；`install_pad_ufs.py` 校验 `sda14 userdata/sda15 unixnu-boot/sda16 unixnu-root/sda17 unixnu-data`；恢复为 Sahara crash-dump 读 UEFI_Log 固定区 `0x81ce4000+0x10000` + `--restore` 原厂 recovery（文档流程）；原始证据未入库 | **D5†** 声明；脚本 S0/H |
| B2 | `drivers/NativeUfs/`（`NativeUfs.cpp`、`GccUfs.h`、`RootLayout.h`、`RootPublication.h`、`RootQueue.h`、`RootWindowRead.h`、`SmmuTakeover.h` 等）、`kits/caihong/`、`scripts/build-ufs-original-bindings.py`、`build-verified-root.py`、`build-userdata-gpt.py`；`configs/caihong-ufs_defconfig` “the UFS block class publishes userdata so XNU can mount the …”；`board.toml [userdata] 3769068..123786234` | README 转录：真实 OS 卷（UFS 窗口）挂载成功、EAUTH 80 靠 bring-up 补丁放行，随后 launchd 调起失败于共享缓存；无恢复工具记录；HFS+ 未上机 | **D3†** |
| C | 组件 `ShengUfs`、`VirtioMmioBlock`、`VerifiedRoot`；`patches/xnu/` 中 `native-4k-*`、`native-arm-pan`、`offline-owner-*` 等；`scripts/build-verified-root.py`、`build-storage-bindings.py`、`scan-prelink-storage.py`、`prelink-storage-bindings.json`、`extract-root-volume-uuid.py`；`docs/HOST-VERIFY.md` 给 `userdata-root.img` 8,357,150,720 B、OS/SystemOS 窗口偏移 | 仅主机构建；`board.toml [userdata] 3302184..124002298` 来自实测 GPT，但未挂载；双系统工具 `scripts/dual_sys/partition.py` 缺失 | **H** |
| 小结 | TB321FU 的 UFS/root partition 应沿用 A 的 seam（与 4 KiB/macOS 27.3 同源）并核对 A 新增 `0015/0016`；B1 的直连 UFS 与零拷贝/双系统部署是“实机方向”的参考，但**分区表名/偏移/序列号/分区个数/安装脚本均板级**；恢复方面 A 的 ramoops/QR/EDL 与 B1 的 Sahara+固定 UEFI Log 区是两种备选，B2/C 无恢复实现 | | |

### 4.9 模块九：构建与 CI（自动化验证与设备验证的边界）

| 仓库 | 关键源码/配置 | 事实状态与证据 | 等级 |
| --- | --- | --- | --- |
| A | `.github/workflows/`：`macos-kernel.yml`（`stage` 输入：prelink/native/ufs-source/ufs-bridges/ufs-integrated；macOS 26 + Xcode 26.6 + Python 3.13，缓存键含源码/补丁/board 身份）、`macos-prelink.yml`、`macos-gpu-addon.yml`、`macos-userdata.yml`、`uefi.yml`、`uefi-lzma.yml`、`uefi-ufs.yml`、`verify-prelink.yml`、`cloud-preflight.yml`、`early-report.yml`；`scripts/` 几十个构建/检查脚本；`docs/evidence/` 147 JSON（含 run_id/commit/artifact/SHA-256/`hardware_verified` 等字段） | 构建/CI 证据最完整；**但 `hardware_verified: true` 计数为 0**，且设备记录多为用户 QR/屏幕转录；`docs/evidence/{live-checkpoints-*,live-ramoops-*,dual-live-*}.json` 多为手机端记录（author 侧）或构建记录；A 的 README 有的 run ID（如 PL202）未逐一交叉验证 | **H** + D1–D3†；D4/D5 未证实 |
| A-UEFI | `Scripts/build.sh`（依赖 `Mu-Silicium` + LLVM 17 clang/lld-link/llvm-lib）、`Artifacts/SILICIUM_UEFI.fd` + SHA-256 | 只有仓库内产物说明；无 CI 运行证据 | S0/H |
| B1 | `toolchain/{README.md,build.py,clang-pad-wrapper,llvm-pad.patch,ldid-pad.patch,macho_signature.py,pad_rust_arm64e.cpp,prepare_image_tools.py,prepare_macos_boot_tools.py}`；`scripts/`（`build_pad_storage_kernel.py`、`build_pad_storage_payload.py`、`build_pad_boot_runtime.py`、`build_pad_corefp_helper.py`、`stage_pad_dualmode.py`、`gen_pad_26c62_abi.py`、`check_pad_16k.py`、`package.sh` 等）；`tests/` 14 个主机测试；`.github/workflows/{package.yml,porting-record.yml}` | `package.yml` 为未替换模板（`REPLACE/uefi-example`），无 CI 产物/运行记录可核对；`check_pad_16k.py` 只做编译期常量校验；LICENSE BSD-2-Clause-Patent（含工具链补丁） | **S0/H**（不可复现的 CI） |
| B2 | `.github/workflows/{iosroot.yml,kernel.yml,userdata.yml,verify.yml}`；`scripts/verify.py`；`proprietary-files.txt`；`.github/release-notes-bringup.md` | 工作流存在并可审；README 称 HFS+ 根镜像由 `iosroot` 产出并离线校验；`verify.py` 做 AST/board/workflow/README/trustcache 检查；无设备证据 | **H** |
| C | `.github/workflows/{build.yml,data-seed.yml,porting-record.yml}`；`build.yml` jobs：validate/device-tree/resolve/partition-safety/kernel；`scripts/` 19 个（`extract-firmware-dtb.py`、`extract-uefi-drivers.py`、`extract-root-volume-uuid.py`、`check-*.py`、`build-data-seed.py` 等）；`docs/HOST-VERIFY.md` | `build.yml` 只构建/链接/校验；`data-seed.yml` 在 macOS 26 runner 产出 Data seed artifact；项目自述 “build, not a boot” | **H**（完整主机链，最清晰的边界声明） |
| 小结 | TB321FU 已复用 A 的 macOS 26 多阶段构建与证据 JSON 思路；值得保持：每项结论附 run_id + 产物 SHA + 明确 `hardware_verified`；C 的 `HOST-VERIFY` “build≠boot” 模板适合作为证据记录范例；B1 的 16 KiB 工具链补丁（4 参数 `__ptrauth`、16 KiB ldid 页对齐）若未来走 16 KiB 需查清 BSD 许可证与上游同步 | | |


---

## 5. 关键源码路径与代码片段

> 每个模块给“路径 + 关键符号/配置 + 片段”。提交固定为 §2.1：A@`58abced`、A-UEFI@`b6523b4`、B1@`d573282`、B2@`1e3d718`、C@`2a265af`、DB@`5243c68`、FW@`f6d2ecb`。以下均为只读摘录，未改动任何参考文件。

### 5.1 源码与证据路径索引（按模块）

| 模块 | 技术点 | 源码/配置（仓库:路径@提交） | 关键符号/证据 |
| --- | --- | --- | --- |
| UEFI | 清洁室 overlay | `A:firmware/overlay/Platforms/Lenovo/tb710fuPkg/{tb710fu.dsc,tb710fu.fdf}`、`.../Library/MemoryMapLib/MemoryMapLib.c`、`A:firmware/patches/0001,0003,0005` | `gMemoryDescriptor[]`（40 项）、`UEFI_FD 0xA7100000+0x300000`、`RAM_High 0x8C0000000+0x140000000`；`A:docs/evidence/uefi-build.json` |
| UEFI | 部署固件与板级驱动 | `A-UEFI:Platform/Lenovo/tb710fuPkg/Drivers/*`、`Applications/Tb710fuMenu`、`Library/MemoryMapLib`、`Artifacts/SILICIUM_UEFI.fd`（sha 前缀 `01ad1f81`） | README “已实机验证”列表（作者声明）；`0x1209:0x0001`/`TB710FUUEFI001` |
| UEFI | OPD 平台包与 DarwinBoot/日志/initrd 驱动 | `B1:firmware/Platforms/OnePlus/caihongPkg/{caihong.dsc,caihong.fdf}`、`Drivers/PadInitrdDxe/PadInitrdDxe.c`、`Drivers/PadUsbLogDxe/PadUsbLogDxe.c`、`Drivers/PadProbeResetDxe/PadProbeResetDxe.c`、`Library/MemoryMapLib`、`PadRamDiskBootManagerLib`、`firmware/patches/*` | `SOC_TYPE=2`、`LanaiPkg`、`UNXNFAT1`、`OPD2404 UEFI Log`、`UNIXNUPADDBG001`、`PAD_*` 开关；`B1:porting.toml` area `firmware` |
| UEFI | NX769J 平台设计/库存 DXE | `C:firmware/Platforms/ZTE/nx769jPkg/{nx769j.dsc,nx769j.fdf}`、`C:firmware/README.md`、`C:docs/UEFI-FIRMWARE.md`、`C:scripts/{extract-uefi-drivers.py,check-memory-map.py}` | 6 个必需模块、entry HOB `DAEE82E6-8090-4E72-BFB9-78C13CD4E359`、`SOC_TYPE=2`、`52/52 present`；`C:docs/HOST-VERIFY.md` |
| UEFI | B2 bring-up overlay | `B2:uefi-overlay/build_uefi.py`、`.../caihongPkg/caihong.fdf`、`CaihongInitrdDxe`、`patches/uefi-integration.patch`、`scripts/patch-amfi-pmgr-name.py` | `board.toml [firmware] config="caihong"`、`[bootimg.image] header_version=4`；README 转录 UEFI 菜单 |
| DarwinBoot | LZMA 内核展开与阶段标记 | `A:firmware/patches/0002-darwinboot-lzma-kernel.patch`、`0004-darwinboot-handoff-stages.patch`；`DB:DarwinBootPkg/Driver/Entry.S` | `IsLzmaKernel`、`ExpandLzmaKernel`、`LzmaUefiDecompressGetInfo`、`TB_HANDOFF_COLOR`、`DarwinEnter`、`mov x12, xzr`、`b 2f` |
| DarwinBoot | BootArgs / 内存窗口 / packed ramdisk / loader inputs | `DB:DarwinBootPkg/Driver/{BootArgs.h,MemoryWindow.h,PackedRamdisk.h,LoaderInputs.h,Entry.S}`、`DB:README.md` | `DARWIN_BOOT_ARGS` offsets `0x6c/0x478/0x480`；`DARWIN_WINDOW_RESERVE(Size) = max(Size/64, 32 MiB)`；`DBRDISK1`；`darwinboot-memory-excluded`；`MH_FILESET` 不支持 |
| DarwinBoot | OPD handoff / window / ram aperture | `B1:firmware/patches/darwinboot-opd2404-*.patch`、`opd2404-clock-*.S`、`opd2404-ufs-device-ready.S`、`mu-entry-fdt.patch` | `SIZE_2MB → SIZE_32MB`；clock/display watchdog 汇编；`porting.toml` configuration/firmware |
| XNU | core/gpu-abi 补丁集 | `A:patches/xnu/core/0001..0026`、`A:patches/xnu/gpu-abi/0001..0007`、`A:configs/tb710fu_macos_defconfig`、`A:scripts/prelink-tb710fu-kernel.py` | owner 链、`0005-tb710fu-cdc-kernel-log-tap`、`0006/0007` CDC/源存储、`0010-macos27-services`、`0024-root-data-space`、`0025-platform-sleep`、`0026-necp-allow-local-network`；**TB321FU 现有 36 个文件（26 core+7 gpu-abi+series 等）与 A 目录计数相同但内容有差异** |
| XNU | 16 KiB 页与直连 UFS/DPU | `B1:patches/xnu/opd2404-native-16k.patch`、`opd2404-ufs-data-mount.patch`、`opd2404-verified-authapfs.patch`、`opd2404-verified-cryptex-lc.patch`、`opd2404-user-va.patch`、`configs/opd2404_macos_defconfig`、`configs/opd2404_storage_macos.config` | `XNU_BOARD_OPD2404=1`、`__ARM_16K_PG__ 1`、`SFLAGS_GEN` 带 `-DXNU_BOARD_OPD2404=1`；`CONFIG_XNU_SOURCE_STORAGE=y`、`OWNER_*=y`、`NATIVE_RAM_BLOCK=y` |
| XNU | iOS bring-up | `B2:configs/{caihong_defconfig,caihong-ufs_defconfig}`、`B2:board.toml [kernel.prelink]`、`B2:drivers/NativeUfs/`、`B2:.github/scripts/patch-xnu-source.py`、`B2:scripts/patch-xnu-console.py` | `CONFIG_XNU_NATIVE_UFS=y`、`MOBILE_DISPLAY=y`、`ADRENO=n`、`OWNER_*=n`；`early_security_init` 注释、`slide="-0x1000000"`、`kernelcache_sha256=f18b4df8…` |
| XNU | xnu-8796 rebase | `C:patches/xnu/series`（64 条）、`C:configs/nx769j_defconfig`、`C:os-profiles/ios-16.5-20F66/profile.toml`、`C:scripts/{build-storage-bindings.py,emit-prelink-nx769j.py,scan-prelink-storage.py}` | `CONFIG_XNU_NATIVE_UFS=y`、`VIRTIO_BLOCK=y`、`TRUST_CACHE_RUNTIME=y`、`CS_HASH_CACHE=y`、`CRYPTO_BOOTSTRAP="prelinked"`、`DT_PANIC_REGION=y`、`ADRENO=n` |
| ADT/DTB | TB710FU ADT 身份/内存窗口 | `A:board.toml [payload.adt]`、`[adt.product.*]`、`A:docs/MEMORY_MAP_8GB.md`、`A:scripts/check-tb710fu-memory-map.py`、`A:firmware/overlay/.../MemoryMapLib.c` | `chip_id="0x6050"`、`owned_memory_size="0x180000000"`、`owned_memory_excluded_ranges=64`、`owned_memory_outside_reserved=["0xa6100000:0xf00000","0xd0000000:0x10000"]`；35 个固定 reserved + 12 个合并 RAM run |
| ADT/DTB | OPD2404 DTS/ADT 生成 | `B1:dts/opd2404.dts`、`B1:board.toml [adt.root.string]/[adt.product.string]/[adt.defaults.u32]`、`B1:scripts/{pad_adt_identity.py,compose_pad_dtb.py,prepare_pad_ufs_gpt.py}` | `memory@a00000000 reg=<0xa 0x0 0x2 0x0>`、`model="OPD2404" compatible="oneplus,opd2404"`、根 UUID `A1F403C5-…`、`sleep-disabled=1` |
| ADT/DTB | iOS caihong ADT/HFS+ GPT | `B2:board.toml [payload.adt]`、`B2:uefi-overlay/Resources/DTBs/caihong.dtb`、`B2:scripts/{make-caihong-adt.py,build-userdata-gpt.py,pack-hfs-userdata.py,place-root-at-offset.py}` | `root_match_volume_uuid="366B077F-…"`、`chip_id="0x207"`、`owned_memory_size="0x80000000"`、`ipad_identity=true`、`packed_data_ramdisk=false` |
| ADT/DTB | NX769J DTS 与实测输入 | `C:dts/nx769j.dts`、`C:device-inputs.md`、`C:scripts/{extract-firmware-dtb.py,check-memory-map.py,extract-root-volume-uuid.py}` | `memory@80000000 reg=<0 0x80000000 0 0x80000000>`、splash `0xe3940000+0x2b00000`、`chip_id="207"`、根 UUID `97A3EB1A-…`、`ipad_identity=false` |
| RamDisk/根卷 | payload FAT、Data seed、UNIXNU ramdisk | `A:board.toml [payload]`、`A:firmware/patches/0002`、`A:.github/workflows/macos-userdata.yml`、`A:scripts/build-tb710fu-source-storage-archive.py`；`FW:docs/concepts/{payload,userdata}.md` | `size_mib=86`、`data-persist=2`、`DBRDISK1`、`SHNGROOT`、`Payloads/{kernel.macho,kernel.macho.adt,kernel.macho.trustcache,scratch-data.img}` |
| RamDisk/根卷 | PadInitrdDxe / packed payload | `B1:firmware/.../Drivers/PadInitrdDxe/PadInitrdDxe.c`、`B1:board.toml [payload]`、`B1:scripts/{make_pad_data_linux.py,build_pad_boot_runtime.py,stage_pad_dualmode.py}` | `UNXNFAT1`、`FdtGetProp(Fdt, Chosen, "linux,initrd-start"/"-end")`、`SetAddress(Copy, Chosen, ...)`；`volume="UNIXNUPAD" size_mib=256 data_gib=32` |
| RamDisk/根卷 | Data seed / 根镜像 | `C:scripts/build-data-seed.py`、`C:.github/workflows/data-seed.yml`、`C:board.toml [payload]`；`B2:.github/workflows/iosroot.yml` | `initrd="Payloads/scratch-data.img"`、`size_mib=208`；`pack-hfs-userdata.py`（B2） |
| USB CDC | XNU CDC 控制台/日志环/传输守卫 | `A:package/Tb710fuUsbCdc/{CdcXnu.c,CdcDwc3.c,CdcLogRing.c,CdcLogRing.h,CdcTransportGuard.h,CdcHardware.h,CdcKernelTap.c}`、`A:patches/xnu/core/{0005,0007,0014}`；`A:docs/USB_CDC_PORT.md`、`A:scripts/check_usb_cdc_*.py` | `tb710fu_dwc3_start(..., 0x1209, 0x0001, "TB710FUCDC001")`；`TB710FU_CDC_DWC3_STREAM_ID 0x40`、`TB710FU_USB_EUSB2_BASE 0x088e3000`、`TB710FU_CDC_DMA_BYTES 0x4000`；`struct tb710fu_cdc_log_ring` |
| USB CDC | UEFI Bulk 日志导出 | `B1:firmware/.../Drivers/PadUsbLogDxe/PadUsbLogDxe.c`、`B1:scripts/pad_usb_firmware_log.py`、`B1:device.json` | `LOG_LIMIT (256*1024)`、`BULK_CHUNK 4096`、`BULK_IN 0x81`、接口类 `0xff`；`0x1209:0x0001`、`mProduct="OPD2404 UEFI Log"`、`mSerial="UNIXNUPADDBG001"`；`reserved_cdc_serial` |
| USB CDC | Saharan/UFS 恢复与早期 trace（B1） | `B1:scripts/{pad_sahara_recover.py,read_pad_boot_trace.py,pad_remote_boot.py}`、`B1:firmware/.../PadProbeResetDxe.c`、`B1:docs/usb-and-device-debugging.md` | `md_UEFI_LOG.BIN` `0x81ce4000+0x10000`（OPD 常量）、`--restore` 原厂 `recovery_a/misc` |
| GPU/DPU | A750 内核驱动与 DPU | `A:package/Tb710fuA750/`、`A:package/GopDisplay*`、`A:patches/native-metal/0001..0048`、`A:patches/ufs/0012-tb710fu-dpu-scanout.patch`、`A:assets/verified/` | `Tb710fuA750Driver.cpp`、`ShengGmu*`、`Tb710fuAddon`、`GpuPowerBoard.h`、`Tb710fuA750CpSource.h/DcvsSource.h/HfiSource.h/ZapSource.h`、`NGPUADD2` addon、`AGXMetalA750.bundle` |
| GPU/DPU | OPD A750 内核侧 + DPU 直出 | `B1:package/PadA750*.inc`、`PadDpu*.inc/h`、`PadDpuUbwc.h`、`PadDpuWriteback*`、`B1:patches/adreno-metal/`、`B1:docs/{caihong-dpu.md,gpu-acceptance-criteria.md}`、`B1:tests/pad_dpu_*.cpp`、`pad_a750_progress.cpp` | `PadA750Dcvs.inc`、`PadA750Zap.inc`、`PadDpuUbwc.h`、`PadDpuWriteback*`、`PadDpuVblank.inc`；`3000×2120@120`、7 档时序、8 扫描槽、4 分片 VIG/DMA；验收 6 项 |
| GPU/DPU | 上游 NativeMetal | `A:external/NativeMetal`（子模块 pin `db624fa171b0a414a6fd400b20a479749941d123`）；B1 README 引用 PR #72/#76/#78/#80/#82；本次未克隆该仓库 | 许可证 `NOASSERTION`/未确认；用户态前端 AIR→NIR→IR3→PM4、VSC、UBWC；**不得从已删除的 B1 目录取代码** |
| 存储与恢复 | UFS 适配/根策略 | `A:patches/ufs/0001..0016`、`A:package/{SourceStorage.cpp,SourceRootBinding.cpp,SourceRootPolicies.cpp}`、`A:package/Tb710fuSourceStorage/`、`A:docs/{SOURCE_STORAGE_ABI.md,FLASH_UFS.md}` | `tb710fu-root-partition` boot-arg、`0008-runtime-root-partition`、`0014-split-root-data-partition`、`0015-atomic-slot-count`、`0016-stream-prdt` |
| 存储与恢复 | OPD 直连 UFS + Sahara/日志回收 | `B1:package/DirectUfsData.inc`、`PadUfsBootTrace.inc`、`PadUfsSmmu.h`、`B1:patches/xnu/opd2404-{ufs-data-mount,verified-authapfs,verified-cryptex-lc,source-storage-start}.patch`、`B1:scripts/install_pad_ufs.py`、`prepare_pad_ufs_gpt.py`、`pad_sahara_recover.py` | `sda14 userdata/sda15 unixnu-boot/sda16 unixnu-root/sda17 unixnu-data`（OPD 常量）、`--restore`；`docs/usb-and-device-debugging.md` 2.3 |
| 构建与 CI | 多工作流与证据 schema | `A:.github/workflows/{macos-kernel.yml,macos-userdata.yml,uefi*.yml,verify-prelink.yml,cloud-preflight.yml,early-report.yml}`、`A:docs/evidence/*.json`、`A:scripts/{check_ramoops_snapshot.py,check_live_log_*.py}` | `macos-26`、`stage: prelink/native/ufs-source/ufs-bridges/ufs-integrated`、`hardware_verified` 字段、`run_id/artifact/SHA-256` |
| 构建与 CI | 主机验证模板 | `C:docs/HOST-VERIFY.md`、`C:.github/workflows/{build.yml,data-seed.yml,porting-record.yml}`、`C:scripts/{check-repository.py,check-memory-map.py}`、`C:tests/`；`B1:toolchain/*`、`B1:scripts/check_pad_16k.py`、`B1:.github/workflows/package.yml` | “build, not a boot”；`emit_prelink` 四 flags false；`package.yml` `REPLACE/uefi-example`；`clang-pad-wrapper`、`llvm-pad.patch`、`ldid-pad.patch` |

### 5.2 关键代码/配置片段

**(1) A `MemoryMapLib.c`：板级内存表（节选，本机设备专用）**

```c
// A:firmware/overlay/Platforms/Lenovo/tb710fuPkg/Library/MemoryMapLib/MemoryMapLib.c@58abced
// Reviewed TB710FU board table from bmk-keyeast/UniXNU-tb710fu@2323524...
// All 40 source ranges are preserved. New hardware qualification is still required.
{"UEFI_FD",              0xA7100000, 0x00300000, AddMem, SYS_MEM, SYS_MEM_CAP, BsData, WRITE_BACK},
{"Ramoops_Reserved",     0xAC300000, 0x00100000, AddMem, SYS_MEM, SYS_MEM_CAP, Reserv, WRITE_BACK_XN},
{"RAM_High",             0x8C0000000, 0x140000000, AddMem, SYS_MEM, SYS_MEM_CAP, Conv,  WRITE_BACK_XN},
{"USB",                  0x0A600000, 0x00200000, AddDev, MMAP_IO, UNCACHEABLE, MmIO,   NS_DEVICE},
```

> 适用条件：仅 A/TB710FU 的 8 GiB 表；TB321FU 的 `MemoryMapLib.c` 已有自己的 12 GiB/MPSS/ramoops 映射，不能照抄本表。

**(2) A `board.toml`：payload/ADT 配置（节选）**

```toml
# A:board.toml@58abced
[payload]
size_mib = 86
kernel_args = [
  "serial=3", "debug=0x14e", "vm_compression_limit=1572864",
  "native-source-storage=1", "native-ufs-root=1", "tb710fu-cdc=1",
  "tb710fu-root-partition=unixnu", "smp=1", "armcpu-edge=1",
  "data-persist=2", "apfs-boot-shim=1", "disable-watchdogd=1",
  "gpu-metal=1", "gpu-addon=1", "tb710fu-touch=3", "tb710fu-backlight=2",
  "dpu-scanout=2", "wifi=5", "bt=4",
]
[adt.product.string]
artwork-display-gamut = "sRGB"
[adt.product.u32]
partially-occluded-display = 0
[payload.adt]
chip_id = "0x6050"
owned_memory_size = "0x180000000"
owned_memory_excluded_ranges = 64
owned_memory_outside_ranges = 64
owned_memory_outside_reserved = ["0xa6100000:0xf00000", "0xd0000000:0x10000"]
```

**(3) A DarwinBoot 补丁：LZMA 展开与交接阶段标记（节选）**

```c
// A:firmware/patches/0002-darwinboot-lzma-kernel.patch@@58abced
+BOOLEAN IsLzmaKernel (IN CONST VOID *Data, IN UINTN Size) {
+  if ((Data == NULL) || (Size < 21)) return FALSE;
+  if (((CONST UINT8 *)Data)[0] != 0x5D) return FALSE;
+  CopyMem (&Dictionary, Bytes + 1, sizeof (Dictionary));
+  if ((Dictionary < 0x8000) || (Dictionary > 0x40000000)) return FALSE;
+  ...
+}
+  if (IsLzmaKernel (Image, ImageSize)) {
+    Status = ExpandLzmaKernel (Compressed, CompressedSize, &Image, &ImageSize);
+    Print (L"DARWINBOOT: LZMA kernel %lu -> %lu bytes\n", ...);
+  }
```

```asm
; A:firmware/patches/0004-darwinboot-handoff-stages.patch@@58abced（基于 DB:Entry.S@5243c68）
+.macro TB_HANDOFF_COLOR lo, hi
+  cbz x12, 992f
+  ...
+.endm
 ASM_FUNC(DarwinEnter)
   msr daifset, #15
+  mov x12, xzr
+  mov x13, x5
-  cbz x4, 2f
+  b 2f
```

**(4) A `CdcXnu.c` / `CdcTransportGuard.h`：CDC 身份与传输参数（TB710FU 常量）**

```c
// A:package/Tb710fuUsbCdc/CdcXnu.c@58abced
  ... tb710fu_dwc3_start(..., physical, 0x1209, 0x0001, "TB710FUCDC001");
// A:package/Tb710fuUsbCdc/CdcTransportGuard.h@58abced
#define TB710FU_CDC_DWC3_STREAM_ID 0x40u
#define TB710FU_CDC_DMA_BYTES      0x4000u
// A:package/Tb710fuUsbCdc/CdcHardware.h@58abced
#define TB710FU_USB_EUSB2_BASE     UINT64_C(0x088e3000)
```

**(5) A 的诚实证据字段与配置注释**

```json
// A:docs/evidence/xnu-entry-probe.json@58abced（节选）
{
  "stage": "unsigned-entry-bar-probe",
  "markers": { "blue": "XNU entry executed", "magenta": "reached instruction before MMU enable" },
  "hardware_verified": false,
  "device_operations": false,
  "signed": false
}
```

```text
# A:configs/tb710fu_macos_defconfig@58abced 第 24 行起
# launchd reached userspace (run 45214948832) but exited 0 because the writable
# Data volume and SystemOS/Preboot cryptex view were never mounted. Enable the
# complete upstream chain (RamBlock -> CACHE_MOUNT -> CACHE_STARTUP ->
# BOOT_MANIFEST -> DATA_MOUNT -> UNION_SYSTEMOS) with a fixed Data volume UUID
# matching the macos-userdata.yml seed run.

# A:porting.toml@58abced 首部摘要
summary = "Clean macOS 27 source-storage kernel for Lenovo TB710FU. Native compilation,
integration checks, strict prelink and production loader parsing passed; hardware storage,
USB CDC and macOS userspace remain unqualified."
```

**(6) A `docs/evidence/usb-cdc-stage89-device-20261117.json`：设备记录的真实性质**

```json
{
  "stage": "user-reported-final-platform-checkpoint",
  "source": "User-supplied decoded QR text and report that the display remains here; no independent device command or readback was performed.",
  "user_report_verbatim": "XNU LIVE CHECKPOINT (continues)\n... XNU enter: machine_startup\nSTAGE=...0059\n... last observed stage, not a fault PC or full console log\nhanding control to machine_startup; BSD/CDC not yet observed",
  "hardware_verified": false,
  "device_operations": false
}
```

**(7) 上游 DarwinBoot（DB@`5243c68`）ABI 关键点**

```c
// DB:DarwinBootPkg/Driver/BootArgs.h
STATIC_ASSERT (OFFSET_OF (DARWIN_BOOT_ARGS, CommandLine) == 0x6c, "command line ABI");
STATIC_ASSERT (OFFSET_OF (DARWIN_BOOT_ARGS, MemorySizeActual) == 0x478, "memory ABI");
STATIC_ASSERT (sizeof (DARWIN_BOOT_ARGS) == 0x480, "boot_args ABI");
// DB:DarwinBootPkg/Driver/MemoryWindow.h
#define DARWIN_WINDOW_RESERVE(Size)  ((((Size) / 64) > 0x2000000ULL) ? ((Size) / 64) : 0x2000000ULL)
// DB:DarwinBootPkg/Driver/PackedRamdisk.h
// Little-endian DBRDISK1: version, page size, expanded bytes, extent count;
// then sorted (destination offset, byte count) pairs and concatenated bytes.
  if ((InputSize < 8) || (CompareMem (Input, "DBRDISK1", 8) != 0)) { return TRUE; }
// DB:README.md
The Mach-O parser accepts arm64 and arm64e MH_EXECUTE kernels, ...
MH_FILESET input is still unsupported by this loader.
... The excluded-range hand-off has not run on hardware.
```

```asm
; DB:DarwinBootPkg/Driver/Entry.S@5243c68（DarwinEnter 尾部）
  ic iallu
  dsb sy
  isb
  mrs x4, sctlr_el1
  bic x4, x4, #1
  bic x4, x4, #4
  bic x4, x4, #0x1000
  msr sctlr_el1, x4
  isb
  tlbi vmalle1
  dsb sy
  isb
  br x1
```

**(8) B1 `board.toml` / `PadInitrdDxe.c` / `PadUsbLogDxe.c` / 16K 补丁**

```toml
# B1:board.toml@d573282（节选）
[arch]
page_size = 16384
[ipsw]
url = "https://updates.cdn-apple.com/2026FallFCS/.../UniversalMac_27.3_26C62_Restore.ipsw"
build = "26C62"
[payload]
volume = "UNIXNUPAD"
size_mib = 256
kernel_args = ["-v","serial=3","vc-text=1","exec-log=1","smp=1","armcpu-edge=1",...,
  "vm_compression_limit=524288","kern.compressor_pool_multiplier=4","vm-swapin-io=1",
  "vmm-hide=corebrightnessd,Weather"]
[payload.adt]
chip_id = "6050"
unique_chip_id = "required"
owned_memory_size = "0x200000000"
owned_memory_outside_ranges = 64
root_match_volume_uuid = "A1F403C5-3F35-493E-9265-223E2549ECF9"
[adt.defaults.u32]
sleep-disabled = 1
```

```c
// B1:firmware/.../Drivers/PadInitrdDxe/PadInitrdDxe.c@d573282（节选）
if ((Available < PACKED_HEADER_BYTES) || (CompareMem (Data, "UNXNFAT1", 8) != 0)) { ... }
Chosen = FdtPathOffset (Fdt, "/chosen");
StartProp = FdtGetProp (Fdt, Chosen, "linux,initrd-start", &StartSize);
EndProp   = FdtGetProp (Fdt, Chosen, "linux,initrd-end", &EndSize);
// ABL may prepend all or part of the vendor ramdisk, without alignment.
if ((SetAddress (Copy, Chosen, "linux,initrd-start", StartSize, Start + Offset) != 0) ||
    (SetAddress (Copy, Chosen, "linux,initrd-end", EndSize, Start + Offset + PayloadBytes) != 0)) { ... }
```

```c
// B1:firmware/.../Drivers/PadUsbLogDxe/PadUsbLogDxe.c@d573282（节选）
#define LOG_LIMIT             (256 * 1024)
#define BULK_CHUNK            4096
#define BULK_IN               0x81
#define USB_BUDGET_NS         15000000000ULL
// pid.codes 1209:0001 is shared for private development only. The receiver
// also requires the bound port, tablet-only serial and product string.
STATIC USB_DEVICE_DESCRIPTOR mDevice = { ..., 64, 0x1209, 0x0001, 0x0100, 0, 1, 2, 1 };
  { ..., 0, 0, 1, 0xff, 0, 0, 0 },
  { sizeof (USB_ENDPOINT_DESCRIPTOR), USB_DESC_TYPE_ENDPOINT, BULK_IN, USB_ENDPOINT_BULK, 512, 0 },
PAD_STRING_DESCRIPTOR (mProduct, L"OPD2404 UEFI Log");
PAD_STRING_DESCRIPTOR (mSerial, L"UNIXNUPADDBG001");
```

```text
# B1:patches/xnu/opd2404-native-16k.patch@d573282（节选）
+SFLAGS_GEN = -D__ASSEMBLER__ -DASSEMBLER $(OTHER_CFLAGS) \
+             $(filter -DXNU_BOARD_OPD2404=1,$(CFLAGS_EXTRA))
+#if defined(XNU_BOARD_OPD2404) && XNU_BOARD_OPD2404
+/* SM8650 Cortex-X4/A720/A520 implement the 16 KiB CPU granule. */
+#define __ARM_16K_PG__            1
+#endif
# B1:firmware/patches/darwinboot-opd2404-window.patch@d573282
-#define BLOCK_SIZE   SIZE_2MB
+#define BLOCK_SIZE   SIZE_32MB
```

**(9) B2（Axiang caihong）README 的实机屏幕转录与 ADT 配置**

```text
B2:README.md@1e3d718 第 139–148 行（README 标注“2026-10-27 实拍转录”）
root device selected: disk3s1
vfs_mountroot mounted; authentication pending
rootvp not authenticated after mounting        ← autherr=80（EAUTH）
rootauth: no sealed root, continuing (autherr=80)     ← bring-up 补丁，见下文
bsd_init: Calling launchd
load_init_program: attempting to load /usr/appleinternal/sbin/launchd.development
load_init_program: attempting to load /sbin/launchd
shared_region: [1:launchd] check_rp(...) vm_shared_region_start_address() failed
```

```toml
# B2:board.toml@1e3d718（节选）
[ipsw]
product = "iPad7,1"; version = "17.7.11"; build = "21H461"; device_class = "j120ap"
[payload]
volume = "CAIHONGESP"; size_mib = 384; loader = "firmware"
kernel_args = ["-v", "serial=3"]
[payload.adt]
tool = "scripts/make-caihong-adt.py"
root_match_volume_uuid = "366B077F-A4FA-35DF-9A9C-B6A5CAFC8F7E"
chip_id = "0x207"; owned_memory_size = "0x80000000"
cpu_regs = "0"; psci_method = "smc"
packed_data_ramdisk = false; ipad_identity = true
```

```ini
# B2:configs/caihong_defconfig@1e3d718（关键项；caihong-ufs_defconfig 同样）
CONFIG_XNU_NATIVE_UFS=y
CONFIG_XNU_NATIVE_CS_HASH_CACHE=y
CONFIG_XNU_NATIVE_MOBILE_DISPLAY=y
CONFIG_XNU_NATIVE_ADRENO=n
CONFIG_XNU_NATIVE_VIRTIO_BLOCK=n
CONFIG_XNU_NATIVE_RAM_BLOCK=n
CONFIG_XNU_OWNER_ROOT_AUDIT=n
CONFIG_XNU_OWNER_ROOT_TRUST=n
CONFIG_XNU_OWNER_CACHE_MOUNT=n
CONFIG_XNU_OWNER_BOOT_MANIFEST=n
CONFIG_XNU_OWNER_DATA_MOUNT=n
CONFIG_XNU_OWNER_UNION_SYSTEMOS=n
```

> 提示：**B2 的 IPSW 基线是 iPad `17.7.11` / `21H461` / `j120ap`（iPad7,1，`chip_id=0x207`），与 B1 的 macOS 27.3 `26C62`（`chip_id=6050`）完全不同**；不得把 B1 的 macOS 27.3 26C62 配置与 B2 混用。

**(10) C（NX769J）`board.toml` 的 v0 说明与 HOST-VERIFY 边界**

```toml
# C:board.toml@2a265af（节选，注释原文）
# The NX769J board configuration records BOARD_BOOTIMG_HEADER_VERSION := 4, but
# that is the Android build system's setting for building a stock boot.img, not
# what unixnu can pack and verify. scripts/unixnu/bootimg.py verify() unpacks
# ten u32 words from offset 8 and compares header_version and pagesize at the
# v0/v1/v2 offsets; a v4 header has those fields elsewhere, so the round-trip
# check fails ... If the NX769J ABL turns out to reject a v0 image, the answer
# is to extend verify() for v4 rather than to set the value here.
[bootimg.image]
base = 0x0
pagesize = 4096
header_version = 0
[payload]
volume = "NX769JESP"; size_mib = 208; loader = "firmware"
kernel_args = ["-v", "serial=3"]
[payload.adt]
chip_id = "207"; owned_memory_size = "0x80000000"
root_match_volume_uuid = "97A3EB1A-5218-4936-BC85-9574EC2C8CC9"
cpu_regs = "0"; psci_method = "smc"
packed_data_ramdisk = true; ipad_identity = false
```

```text
# C:docs/HOST-VERIFY.md@2a265af（原文）
Every entry below is a build, not a boot. Nothing here has been observed running
on the NX769J; `device-verified` needs a device command and a device log, and no ...
... `emit_prelink.py` still records `instruction_relocation_complete`,
`abi_qualified`, `loadable` and `runtime_qualified` as false.
| `SILICIUM_UEFI.fd` | **no** | two builds from identical sources gave `f5c3bc8f…` and `b0690638…` |
```

**(11) TB321FU 主线当前配置（只读对照，来源：`port/tb321fu/board.toml` 与 `HANDOFF.md`）**

```toml
# TB321FU:port/tb321fu/board.toml（读取时，2026-12-22）
[payload]
size_mib = 86
# kernel_args 包含（节选）：
# "tb710fu-root-partition=userdata", "tb710fu-cdc=1", "vsync=60",
# "gpu-metal=1", "gpu-addon=1", "dpu-scanout=2"
[adt.product.string]
artwork-display-gamut = "sRGB"; ideal-screen-colorspace = "sRGB"
[payload.adt]
chip_id = "0x6050"
owned_memory_size = "0x140000000"        # 5 GiB 保守窗口
owned_memory_excluded_ranges = 64
owned_memory_outside_ranges = 64
owned_memory_outside_reserved = ["0xa6100000:0xf00000", "0xd0000000:0x10000"]
[userdata]
first_lba = 3613096; last_lba = 60884986; lba_bytes = 4096
```

```text
# TB321FU:HANDOFF.md（2026-12-22 00:45 旧快照；当前状态以最新 HANDOFF/ROADMAP 为准）
- 尚未证明已进入 XNU 早期（当前事实）：现有 TB321FU 实机日志 ... 只到 UEFI/`UniXNU` 内置菜单并选择 `exit`
  ... 检索 `kernel.macho`、`boot_args`、`mach_kernel`、`UNXNFAT1`、`kprintf`、`panic` 均 0 命中
- 当前临时启动镜像不含内核载荷：... 均为 `ramdisk_size = 0`、无 `UNXNFAT1`
- DarwinBoot 能力目前只有源码/主机测试级证据：`0002-darwinboot-lzma-kernel.patch` 明确注明
  “host-reviewed source only. No device has booted this path”
- C1 USB CDC ... 该 VID/PID 与 `TB710FUCDC001` 是从 TB710FU 参考包原样拷贝的常量，不能视为 TB321FU 已知事实
```

> 注意：TB321FU 的 `owned_memory_size`、`chip_id`、`outside_reserved` 等仍沿用 A 的数值形态（当前主线已自述是保守 bring-up 参数）；`tb710fu-root-partition=userdata` 等 boot-arg 名称来自 A，且 `tb321fu` 包目录中仍有大量 `Tb710fu*` 前缀的复制代码。所有“是否在 TB321FU 生效”均未在 TB321FU 实机验证。

---

## 6. 实机验证证据索引

> 本节只做索引与性质判定：“作者记录/声明”不等于本线程独立验证；`hardware_verified` 原始字段原样引用。所有路径固定到快照 commit。TB321FU 行只列主线已实测和 HANDOFF 明确边界，不引用参考项目结果。

### 6.1 A（TB710FU）关键证据条目

| # | 声明/观察点 | 证据路径或 run id（A@`58abced`） | 证据类型 | 原文字段/限制 | 可归等级 |
| --- | --- | --- | --- | --- | --- |
| A1 | UEFI FD 构建 | `docs/evidence/uefi-build.json`（run `43618658596`） | CI/构建记录 | 3,145,728 B、9 个必需模块；非设备 | H |
| A2 | UEFI 交接阶段构建 | `docs/evidence/uefi-handoff-stages-build.json`、`ufs-integrated-44075573981.json`、`storage-abi-44088845841.json` | 构建记录 | 含 `hardware_verified:false` 或无字段；非设备 | H |
| A3 | XNU 入口探针 | `docs/evidence/xnu-entry-probe.json` | 未签名代码探针 | `"hardware_verified": false, "device_operations": false, "signed": false`；仅源码/主机字节改动 | S0/H（无设备） |
| A4 | USB CDC 平台检查点 | `docs/evidence/usb-cdc-stage89-device-20261117.json` | 用户 QR 文本转录 | `"source": "User-supplied decoded QR text ... no independent device command or readback"`；`hardware_verified:false`；`last observed stage ... machine_startup`；“BSD/CDC not yet observed” | D1† |
| A5 | XNU 早期 checkpoint（machine-lockdown） | `docs/evidence/live-checkpoints-device-44502932009-machine-lockdown.json`（及 `-lockdown-repeat`） | 用户 QR 导出的作者记录 | `checkpoint: "machine-lockdown"`；`machine_lockdown_return_observed: false`（摘要记录）；无原始串口 | D3† |
| A6 | XNU 早期 `kalloc_init` | `docs/evidence/live-ramoops-device-44370040495-kalloc.json`、`live-ramoops-device-44426482407-kalloc.json` | 作者记录 | 记录 `reached_kalloc_init:true`、`kalloc_init_returned:false` | D3† |
| A7 | XNU 早期 `STARTUP_SUB_SYSCTL` / rank1 callbacks | `docs/evidence/live-ramoops-device-44462593602-sysctl-rank1.json`、`live-ramoops-device-44401178047-sysctl.json` | 作者记录 | `"source": "User-pasted TB710FU XNU DEBUG EXPORT; raw log attachment and hash not supplied"`；`phase_name: "STARTUP_SUB_SYSCTL"`；`last_complete_callback_return_arg` | D3† |
| A8 | 用户态 launchd / 完整桌面 | `README.md`、`STATUS.md`、`configs/tb710fu_macos_defconfig:24` 注释；`docs/evidence/` 中无 `hardware_verified: true` | README/配置/作者声明 | 配置注释承认 run `45214948832` launchd 到用户态但退出 0（Data 卷未挂载）；README/STATUS 称最终桌面与外设已通；无原始用户态日志/哈希 | D4/D5† 声明，**尚未证实** |
| A9 | GPU addon / trustcache 资产 | `assets/verified/v55-nativemetal-touch-wifi-bt.gpuaddon`、`v55-nativemetal-touch-wifi.trustcache`、`SHA256SUMS.txt` | 仓库资产 + 哈希清单 | 资产哈希受约束，但不等于设备运行证明 | H（资产） |
| A10 | UFS/Data 分区与 APFS 根 UUID | `docs/evidence/nufs-dualpartition-signed-44835102754.json`、`userdata-apfs-root-uuid-43724852936.json` | 构建/作者记录 | 有哈希/卷 UUID 对照；无独立设备复跑 | H + 作者记录 |
| A11 | romoops / ramoops 回收 | `docs/evidence/live-ramoops-device-44352442697-phase16.json`、`docs/evidence/live-checkpoints-*`、`docs/FLASH_UFS.md` | 作者记录 + 文档 | 记录存在；ramoops 末行 flush 风险在 A 文档中自述 | D3† |

**A 关键统计（2026-12-22 对 `docs/evidence/*.json` 全量解析）**：文件 147 个；`hardware_verified == true` **0** 个；`hardware_verified == false` **29** 个；无该字段 118 个（含构建记录、签名记录、设备 checkpoint 记录等）。因此“有设备记录”与“仓库显式确认硬件验证”不可混为一谈。

### 6.2 A-UEFI（`b6523b4`）声明索引

| # | 声明 | 证据来源 | 性质与限制 | 等级 |
| --- | --- | --- | --- | --- |
| U1 | 显示（GOP 3200×2000）、电池 ADC（`4424 mV`/`100%`）、触控 NT36532（固件 MD5 `bca72e403b2b4a521127dcc84fc9848f`）、背光 AW37504/SY7758、SPMI 按键、UFS LUN4（SMMU SID `0x60` + WLUN `0xD0`）、CDC `1209:0001`/`TB710FUUEFI001`、EDL 9008（SCM `0x01FD9000`）、切槽 | `README.md` “现状”表；`Artifacts/SILICIUM_UEFI.fd` 3,145,728 B（SHA 前缀 `01ad1f81…`） | 均为 README “已实机验证”作者声明；仓库无逐项原始日志/截图哈希；**非 TB321FU 证据** | D1†（仅 A-UEFI） |
| U2 | 构建配置（`TB710FU_BINARIES=TRUE`、`FD_BASE=0xA7100000`、`FD_SIZE=0x300000` 等） | `README.md` 构建节、`Scripts/build.sh` | 依赖 Mu-Silicium + LLVM 17 | H/S0 |

### 6.3 B1（breezeczz caihong，`d573282`）声明索引

| # | 声明/观察点 | 证据位置 | 性质与限制 | 等级 |
| --- | --- | --- | --- | --- |
| B1-1 | v206 实机基准（Cyberpunk 29.04 FPS、原神 60.25 FPS、Geekbench 8/8、llama.cpp、7-Zip） | `README.md` “实机基准与验收表现（v206）”、`docs/gpu-acceptance-criteria.md` | 作者文档；`evidence/`/`out/` 被 `.gitignore`，仓库无原始日志/截图/哈希 | D5†（声明，无法审计） |
| B1-2 | 原生 16 KiB 页、14.33 GiB 可用、300 GiB 直连 UFS 4.0 + 双系统 | `README.md`、`board.toml`、`docs/caihong-dpu.md` | 作者声明；`porting.toml` 16/19 implemented 并引用 device 证据（路径被忽略） | D3–D5† 声明 |
| B1-3 | `v425–v469` 更新（macOS 27.3 26C62、upstream XNU/SMMU/Adreno740 sync、NativeMetal PR #82） | HEAD 提交消息 `d573282`、`docs/caihong-dpu.md` 版本表 | 提交消息与文档；仍无入库设备原始日志；与 README `v206` 口径不同 | 声明/未可审计 |
| B1-4 | HP USB 日志、Sahara 恢复、UFS 双系统脚本 | `docs/usb-and-device-debugging.md`、`scripts/pad_usb_firmware_log.py`、`pad_sahara_recover.py`、`install_pad_ufs.py` | 流程/代码与主机校验；设备结果未入库 | D1/H（作者流程） |
| B1-5 | `drivers/PadNativeMetal/` 用户态源码 | 当前 HEAD 已删除 118 文件（`git show --stat HEAD`：219 files, +42,973/−314,283） | README 链接失效；用户态需去上游 `UniXNU/NativeMetal`；许可证未确认 | — |

### 6.4 B2（Axiang caihong，`1e3d718`）声明索引

| # | 声明/观察点 | 证据位置 | 性质与限制 | 等级 |
| --- | --- | --- | --- | --- |
| B2-1 | UEFI 启动、UniXNU 菜单、payload 经 UFS 读 FAT32 `CAIHONGESP`、DarwinBoot 交接 | `README.md` 第 150–168 行“已验证/未完成”表 | 作者 README 汇总；无原始串口/截图文件 | D1/D2† |
| B2-2 | XNU 入口/MMU/kext 加载、AMFI PMGR 绕过、BSD 初始化 | `README.md` 第 137–148 行（标注“2026-10-27 实拍转录”） | 屏幕日志转录；无原始 log 哈希 | D2/D3† |
| B2-3 | 桩根卷 `rd=md0` 与真实 OS 根卷挂载成功；EAUTH 80 由 bring-up 补丁放行 | `README.md` 第 123–143、160–162 行 | 同上；“rootauth: no sealed root, continuing (autherr=80)” | D3† |
| B2-4 | launchd 被调起后因 `vm_shared_region_start_address() failed` 失败 | `README.md` 第 144–147 行、第 164 行 | 失败点明确；显示/输入驱动未做 | D3†（未到成功用户态） |
| B2-5 | HFS+ 根镜像（OS+SystemOS 合并）离线校验通过、**待上机** | `README.md` 第 165、175 行起；`pack-hfs-userdata.py`、`.github/workflows/iosroot.yml` | 仅离线校验 | H，未设备验证 |
| B2-6 | 归档状态 | README 顶部“已归档（2026-10-29）”；GitHub API `archived:false` | 与 API 不一致，**归档状态尚未证实**；仓库无后续提交 | — |

### 6.5 C（NX769J，`2a265af`）主机证据索引

| # | 产物/验证 | 证据位置 | 性质 | 等级 |
| --- | --- | --- | --- | --- |
| C1 | XNU 编译/链接/prelink | `docs/HOST-VERIFY.md`；`emit_prelink.py` 四 flags 全 false；`README.md` “not attempted” | 主机/CI 构建 | H |
| C2 | `SILICIUM_UEFI.fd` 3,145,728 B、`payload.img` 218,103,808 B、`boot.img` 220,344,320 B（SHA `834403f3…`）、`userdata-root.img` 8,357,150,720 B | `docs/HOST-VERIFY.md`、`docs/FLASHING.md` | 主机产物，非启动；FD 非确定 | H |
| C3 | Data seed（`nx769j-data.dbr`） | `.github/workflows/data-seed.yml` run `41026291337` | macOS runner 上 `hdiutil` 生成；未挂载 | H |
| C4 | DTS/内存表/存储绑定核对 | `dts/nx769j.dts`、`device-inputs.md`、`scripts/check-memory-map.py`、`scan-prelink-storage.py`、`scripts/check-*.py`、`tests/` | 主机校验 | H/S0 |
| C5 | 未硬件 bring-up | `README.md` 第 32–50 行 | 作者明确声明 | — |

### 6.6 TB321FU 主线证据（只读对照，防止误归因）

| # | 已实测/边界 | 主线来源（读取时） | 性质 |
| --- | --- | --- | --- |
| T1 | UEFI 热启、`--lzma` UEFI 启动、LIVEFDT（`x0=0xB73BF000 totalsize=102369`）、非零 `/memory/reg` | `HANDOFF.md` 阶段 1/4 节；`logs/livefdt-pstore-20261221.txt`、`logs/uefi-lzma-last-kmsg-20261221.clean.txt`（有少量位翻转） | TB321FU 实机日志（主线持有） |
| T2 | UEFI 仅到内置菜单并选 `exit`；`kernel.macho`/`boot_args`/`UNXNFAT1`/`kprintf`/`panic` 0 命中；`DarwinBoot.efi` 仅驱动加载记录 | `HANDOFF.md` “证据边界”节；`docs/XNU_EARLY_TEST_PLAN.md` | 尚未证明进入 XNU 早期 |
| T3 | prelink `kernel.macho` 143,278,080 B（SHA `6f9a3a85…b3a27`）、`data.dbr` 21,635,232 B（SHA `f00cb9e6…9467`） | `HANDOFF.md` 第 4 节；`build-result.json`、`l2-gpu-verify.json` | 主机构建（H），非 XNU 启动 |
| T4 | C1 CDC 身份未实测；`1209:0001/TB710FUCDC001` 为复制常量；备槽 TWRP 仅干跑 | `HANDOFF.md` 00:45 版第 1/3 节；`scripts/capture_cdc.ps1`、`usb_cdc_1209_0001.inf` | 尚待验证 |
| T5 | 阶段 2B（06:27–06:32Z）：新 UEFI `uefi-50984400316` + 补丁 `0006` + 嵌入候选零写入 `fastboot boot`，观察 `using embedded payload mailbox`、`packed … decoded … chunks`（probe 1 chunk / hold 86 chunks）、`\EFI\UniXNU\unixnu.toml` 5 entries、`default 1 'Reset'` → `action: reset` → 冷复位回 Android `_a`；DarwinBoot/XNU 未测 | `HANDOFF.md` 阶段 2B 节；`logs/stage2c-probe-pstore-20261222T062615Z.raw`、`logs/stage2c-hold-pstore-20261222T063042Z.raw` | TB321FU 实机 `device-UEFI-verified`（payload/启动项层） |


---

## 7. 通用技术与板级专有实现区分

> 判别原则：**SoC 级公共寄存器/框架/ABI/工具链方法**可以跨板参考；**主板级的值、二进制、签名、时序、拓扑与身份**必须由 TB321FU 自己的 live FDT、原厂分区备份/固件与实机测量重新取得。两者在同一仓库中经常混写，必须按模块拆分。TB321FU 当前全部实机可用的身份/存储/内存数据来自主线自己的 `HANDOFF.md`、`port/tb321fu/board.toml` 与 `logs/`，不得被参考仓库数值替代。

| 模块 | 通用 / 可跨板参考（SoC 或框架级） | 板级专有（必须 TB321FU 自取） | 快照中的依据/示例 |
| --- | --- | --- | --- |
| 1. UEFI | BootShim→FD→UniXNU.efi 的启动约定；Android v4 BootImg 容器格式与 `vendor_boot` 分区装载流程；DSC/FDF/MemoryMapLib 的描述符模型；UEFI 阶段 ramoops/二维码（OneSend）日志回传思路；菜单/槽位/EDL 菜单设计 | FD 基址/大小（`0xA7100000`/`0x300000` 或 `0x400000`）；`MemoryMapLib` 全部地址/保留区；面板分辨率/电源/背光芯片；触控 IC 与固件；电池 ADC 通道；UFS SMMU SID/WLUN 唤醒；CDC VID/PID/序列号；EDL SCM 地址；槽位 GPT GUID/偏移 | A `firmware/overlay` vs A-UEFI `Platform/Lenovo/tb710fuPkg`；B1 `caihongPkg` 的 `PAD_*`/`LanaiPkg`；C `nx769jPkg` 52 个库存 DXE；DB 与 FW UEFI 约定 |
| 2. DarwinBoot | `DARWIN_BOOT_ARGS` ABI（`0x6c`/`0x478`/`0x480`）；`DarwinEnter` cache/MMU/TLB 清理顺序与 `x0/x1` 约定；LZMA 内核识别与解压机制；`DBRDISK1` packed ramdisk 与 `darwinboot-memory-excluded`/`darwinboot-memory-size`/`loader-inputs` 契约；`MH_EXECUTE` arm64/arm64e 解析（`MH_FILESET` 尚不支持） | `owned_memory_size` 与窗口大小（A 6 GiB 请求/5 GiB 窗口；B1 8 GiB 请求；B2/C 2 GiB）；`owned_memory_excluded_ranges`/`outside_reserved` 对具体 reserved 区；payload 大小与 86/256/384/208 MiB FAT 布局；ADT 中 `boot-uuid/apfs-preboot-uuid`；DarwinBoot 补丁对应的面板带宽与 16 KiB 页假设 | A `firmware/patches/0002/0004`、`[payload.adt]`、`[payload] size_mib`；B1 `darwinboot-opd2404-window.patch` 的 `SIZE_2MB→SIZE_32MB`；B2 `payload` 384 MiB；DB README |
| 3. XNU | patch-series/defconfig/prelink 的构建组织；owner-root/cryptex 链的开关模型（`CONFIG_XNU_OWNER_*`）；`CONFIG_XNU_NATIVE_*` 能力开关；4 KiB bootstrap pool、pmap、prelink、SMP 二次入口等框架；主机测试与 prelink 校验方法 | kernelcache 基础版本与 ABI 偏移；`slide`；`early_security_init` 地址；板级补丁中的设备名/寄存器/时钟；CPU 核数与 cluster（A 6 核 vs B1/B2/C 8 核）；GPU/DPU/UFS 板级补丁；macOS 27.3 vs iOS 16.5/17.7 profile | A `configs/tb710fu_macos_defconfig`；B1 `opd2404-native-16k.patch`；B2 `early_security_init` 注释与 iOS 17.7.11；C `patches/xnu/series`（xnu-8796）与 iOS 16.5 |
| 4. ADT / DTB | `[payload.adt]`/`[adt.root\|product\|chosen\|defaults]` 的 schema；SM8650 公共节点（GIC/UFS/GPU/GMU/SMMU 等，可借 `sm8550.dtsi` 的寄存器映射）；由 stock DTB/Vendor boot 提取、主机校验内存表与根 UUID 的方法 | `chip_id`（A/B1 `0x6050`，B2 `0x207`，C `"207"`），`model`/`compatible`，`unique_chip_id`，memory bank/保留区/splash，`owned_memory_size`，CPU 拓扑/EPSS 频率，面板/触控/PMIC/传感器节点，`root_match_volume_uuid`（`A1F403C5-…`/`366B077F-…`/`97A3EB1A-…` 互不相同） | C `board.toml` 注释明示 SM8650 与 SM8550 寄存器映射一致但 CPU/GPU 代际不同需覆盖；A `docs/MEMORY_MAP_8GB.md`；B1 `dts/opd2404.dts`；TB321FU 现有 `MemoryMapLib.c` |
| 5. RamDisk / 根卷 | payload FAT 内放 LZMA 内核/ADT/TrustCache/Data seed 的布局思路；`DBRDISK1` 稀疏打包；`UNXNFAT1` packed FAT → `/chosen/linux,initrd-start/-end` 的传递方式；`data-persist=1/2` 持久化模型；数据种子与卷 UUID 匹配流程 | FAT 标签与大小（86/256/384/208 MiB）；OS/SystemOS/App 窗口布局与卷 UUID；`userdata` LBA 与容量；`data.dbr` 内容（macOS 27.3 种子 vs iOS 16.5 种子；B2 的 HFS+ 合并镜像）；payload 内 `unixnu.toml` 列表 | FW `docs/concepts/payload.md`、`userdata.md`；A `board.toml`/`macos-userdata.yml`；B1 `PadInitrdDxe.c`；B2 `pack-hfs-userdata.py`；TB321FU `data.dbr` 21.6 MB |
| 6. USB CDC / 调试日志 | CDC-ACM 协议、环形日志缓冲、DMA/传输守卫、DWC3 事件/端点初始化、主机测试框架（A）；UEFI AdvancedLogger 只读 Bulk 导出（B1）；checkpoint/证据 JSON 记录法；屏幕控制台作为最后兜底（B2） | 控制器基址、SMMU stream ID、eUSB2 PHY、Type-C mux/GPIO、VID/PID、序列号、product 字符串、接口类/Bulk 端点、DMA 缓冲区对齐、板级供电 | A `docs/USB_CDC_PORT.md`（`0x00a600000`、SID `0x40`、`0x088e3000`、`1209:0001/TB710FUCDC001`）；A-UEFI `TB710FUUEFI001`；B1 `PadUsbLogDxe.c`（`UNIXNUPADDBG001`、`0x81`、`0xff`）；TB321FU `HANDOFF` 明确 CDC 身份未实测 |
| 7. GPU / NativeMetal | 零 Vulkan 的 AIR→NIR→IR3→PM4 用户态管线（NativeMetal 上游）；A750 内核侧 GMU/HFI/DCVS/SMMU/GMEM 框架；DPU 分片 VIG/DMA、UBWC/同步/回写的软件架构；GPU 验收标准（6 项、`gpu_fault_reset` 计数、帧时间/FPS 观测） | `AGXMetalA750.bundle`/addon 与 trustcache 签名；GPU 微码（`gen70900_zap.mbn` 等）与 OPP/DCVS 表；GPU 频率/电压；面板时序（A 3200×2000、B1 3000×2120、C 1116×2480）；UBWC bank bit/配置（B1 `0x103e/3/1`）；DPU SMMU 分组/分片映射；开机固件加载序列 | A `package/Tb710fuA750/*Source.h`、`patches/native-metal/*`、`assets/verified/*`；B1 `PadA750*.inc`/`PadDpu*`/`docs/caihong-dpu.md`/`gpu-acceptance-criteria.md`；C `ADRENO=n`；上游 NativeMetal 未克隆、许可证未确认 |
| 8. 存储与恢复 | UFS 事务式交接/静默 quiesce/事件驱动根卷发布/零拷贝队列框架；`root-partition` 运行时选择与 root/data 分区策略模型；ramoops/二维码回收与主机校验；Sahara crash-dump/UEFI Log 导出与 `--restore` 流程；槽位回退/刷写门禁方法 | UFS 控制器/PHY 地址、SMMU SID、分区表（A `userdata`+`unixnu`、B1 `sda14..17`、B2/C `userdata`）、LBA 范围、分区名/卷 UUID、序列号、Sahara/内存 log 地址（B1 `0x81ce4000+0x10000`）、TWRP/9008 包 | A `patches/ufs/*`、`docs/FLASH_UFS.md`；B1 `DirectUfsData.inc`、`install_pad_ufs.py`、`pad_sahara_recover.py`；B2 `drivers/NativeUfs/`；C `board.toml [firmware]`；TB321FU `HANDOFF` 原厂 96 分区备份与 GPT 实测 |
| 9. 构建与 CI | macOS runner 多阶段 kernel/UEFI/userdata workflow 结构；`run_id + commit + artifact SHA-256 + hardware_verified` 证据模板；host-verify 记录规范（“build ≠ boot”）；主机测试脚本；源码/补丁缓存键 | 目标 OS profile/版本（`macos-27.3-26C5035r` 26C62/26C5035r、iOS 16.5/17.7.11）；Xcode/runner 镜像；device identity/UUID 的 secret 注入；各仓特定 archive/补丁列表 | A `.github/workflows/*`、`docs/evidence/*.json`；C `docs/HOST-VERIFY.md`、`build.yml`；B1 `package.yml` 模板；B2 4 个 workflows |

**容易混用的“SoC/板级”边界（特别提醒）**：

- `soc_source = "sm8550"` 在 B1/B2/C 中出现，仅用于**公共寄存器地图**；C `board.toml` 明确 “The CPU compatible strings and the Adreno generation do differ and are overridden”。不要把 `sm8550.dtsi` 的 GPU 节点、CPU 拓扑或内存 size 当 SM8650 板级事实。
- `chip_id="0x6050"` 在 A/B1 为 SM8650 身份值不代表 TB321FU 的 ADT root/product/chosen 就完整；`model`、UUID、`unique_chip_id`、`artwork-display-gamut`、`partially-occluded-display` 都需 TB321FU 自己配置并验证。
- A 的 8 GiB 内存表（`RAM_High 5 GiB` 等）与 B1 的 16 GiB/14.33 GiB 布局均不能用于 TB321FU（12 GiB、`MPSS_Reserved 0x86B00000..0x9B000000`、`ramoops@0xA2000000` 已有主线实测差异）。
- 同一芯片（AW88261/AW882xx、KTZ8866、WCN7850、NT365xx、Adreno 750、Iris33）不意味着总线/GPIO/固件/拓扑可移植。

---

## 8. TB321FU 可借鉴技术（A 类：可直接借鉴的通用技术）

> “可直接借鉴”指**技术机制、结构、协议、工作方法**可在许可证允许及版本匹配前提下参考，不包含参考仓库的任何板级常量、二进制、签名资产或“已验证”结论。对每个模块至少列一项 A 类；`TB321FU 现状`列只描述主线只读可见状态（可能继续推进）。

| 模块 | 可借鉴技术（A 类） | 来源（路径@快照） | 通用原因 / 适用条件 | 证据状态与 TB321FU 现状 |
| --- | --- | --- | --- | --- |
| 1. UEFI | ① 清洁室 UEFI overlay + Build 参数化的组织方式（FD base/size、`DEVICE_MODEL`、preflight 检查）；② UEFI 阶段 ramoops/日志回传设计（A ramoops + OneSend QR；A-UEFI 菜单/EDL/槽位设计）；③ “每阶段记录 checkpoint 到 UEFI→Android 可读区”的思路 | `A:firmware/overlay/*`、`A:firmware/patches/0001/0003/0005`、`A:docs/UEFI_PORT.md`、`A-UEFI:README.md`、`A-UEFI:Platform/Lenovo/tb710fuPkg` | 与具体寄存器/总线解耦；TB321FU 已有 `Tb321fuRamoopsDxe`、`MemoryMapLib.c` 与 `scripts/build_vendor_boot_b.py`，A 的组织方式可直接对照 | 技术：H/源码；A-UEFI 外设声明仅 D1†；TB321FU UEFI 热启与 live FDT 已实测，但其菜单/载荷到 XNU 仍未开始 |
| 2. DarwinBoot | ① A 的 `0002-darwinboot-lzma-kernel.patch` + `0004-darwinboot-handoff-stages.patch`（当前与 TB321FU 逐字节一致）；② DB 的 `DARWIN_BOOT_ARGS` ABI、`DarwinEnter` 清理序列、`DBRDISK1`/excluded-range/loader-inputs 契约；③ “解压 LZMA 内核”作为在 86 MiB payload 内放 143 MB 内核的通用方法 | `A:firmware/patches/0002,0004`（已比对一致）；`DB:DarwinBootPkg/Driver/{BootArgs.h,Entry.S,MemoryWindow.h,PackedRamdisk.h,LoaderInputs.h}`、`DB:README.md`；`B1:firmware/patches/darwinboot-opd2404-*.patch` 的设计思路 | 仅依赖 UniXNU 的 boot_args/ADT 契约，不依赖主板数值；**要求自建 TB321FU 的 boot-args/ADT/UUID 并走主机验证**；excluded-range handoff 在 DB 自述尚未在硬件跑过 | A 补丁：H/源码；DB 契约：S0/H；TB321FU 已镜像这些补丁且 `XNU_EARLY_TEST_PLAN` 以此为基线，但 **TB321FU 尚无 DarwinBoot 执行/交接实机证据** |
| 3. XNU | ① 以 `patches/xnu/core` + `gpu-abi` + `prelink` 组织板级内核改动的方式，以及 `CONFIG_XNU_NATIVE_UFS` 等配置开关模型；② owner-root/cryptex 链的显式开关（`CONFIG_XNU_OWNER_*`）与“缺 Data 卷则 launchd 退出”的可诊断配置注释；③ C/B2 的“主机只验证到 prelink、不冒充实机”的资格标记（`runtime_qualified=false`） | `A:patches/xnu/core/0001..0026`、`A:patches/xnu/gpu-abi/*`、`A:configs/tb710fu_macos_defconfig`、`A:scripts/prelink-tb710fu-kernel.py`；`B1:patches/xnu/opd2404-*.patch`（方法）；`C:docs/HOST-VERIFY.md` | 补丁结构可跨 4 KiB macOS 27.3 同源板使用，但 A 的 patch 名称/常量与补丁内容（部分绑定 8 GiB/6 核）必须逐项复核；B1 16 KiB/直连 UFS 补丁不可直接套用 | TB321FU 已有 A 的 36 个补丁副本 + 自身 `tb321fu_macos_defconfig`；A 的 `0011/0019/0021` 内容有差异、缺 `ufs 0015/0016`、缺 `native-metal 0020..0048`（差异尚未逐项审查）；TB321FU prelink 已通过但未 XNU 启动 |
| 4. ADT / DTB | ① `[payload.adt]`/`[adt.root\|product\|chosen]` 的 ADT sidecar 生成/校验方法；② A 的 `docs/MEMORY_MAP_8GB.md` 方法（live FDT 与 TWRP/stock DTB 交叉核对 reserved-memory/RAM run）与 `scripts/check-tb710fu-memory-map.py`；③ C 的 `device-inputs.md`/`check-memory-map.py`/`extract-root-volume-uuid.py`“从实测输入推导，不猜值”流程 | `A:board.toml`、`A:docs/MEMORY_MAP_8GB.md`、`A:scripts/check-tb710fu-memory-map.py`；`B1:scripts/{pad_adt_identity.py,compose_pad_dtb.py}`（结构）；`C:device-inputs.md`、`C:scripts/check-memory-map.py`、`C:scripts/extract-root-volume-uuid.py`；`B2:scripts/make-caihong-adt.py`（结构） | 方法只要求输入为本机 FDT/GPT/恢复镜像；不能复制输出值；TB321FU 已有 live FDT 读取与 MemoryMapLib/ramoops 映射 | A 内存表方法：H/作者记录；C 方法：H；TB321FU 仍需用干净 live FDT 重新生成自己的 ADT identity（当前 `[adt.root]/[adt.chosen]` 未出现在 board.toml，`owned_memory_size` 仍保守 5 GiB） |
| 5. RamDisk / 根卷 | ① `DBRDISK1` packed data 与 `data-persist=1/2` 的持久化语义、Data seed 与卷 UUID 绑定流程；② B1 `PadInitrdDxe` 识别 `UNXNFAT1`/向 `/chosen` 写 initrd 区间并可容 ABL 前缀的通用做法；③ `IOMP`/RAM disk 作为 XNU root 或 Data 的两种模式（A/C 用 packed data，B1 用直连 UFS） | `FW:docs/concepts/{payload,userdata}.md`、`A:.github/workflows/macos-userdata.yml`、`A:docs/BOOT_ARGS.md`；`B1:firmware/.../PadInitrdDxe/PadInitrdDxe.c`、`B1:scripts/make_pad_data_linux.py`（思路） | `cal` 数据格式/UEFI initrd 发布是框架级契约；Data seed 内容/UUID/LBA 是板级；需用 TB321FU 自身的 `data.dbr` 与目标分区验证 | TB321FU 已有 86 MiB payload、`data.dbr` 21,635,232 B、`userdata-root.img` 期望 SHA；**尚未挂载/验证持久化**；A 的持久化声明未独立证实；B1 `UNIXNUPAD` 不适用 |
| 6. USB CDC / 调试日志 | ① A 的 CDC-ACM 协议层、日志环（`struct tb710fu_cdc_log_ring`）、传输守卫、DWC3 端点/事件处理与主机单测框架；② 以“每阶段 checkpoint + 可被主机读取的日志”驱动 bring-up 的证据方法；③ B1 的 UEFI 阶段 `AdvancedLogger` 只读 Bulk 导出思路，作为 XNU CDC 未通时的备用诊断通道 | `A:package/Tb710fuUsbCdc/*`、`A:docs/USB_CDC_PORT.md`、`A:scripts/check_usb_cdc_{protocol,hardware,transport}.py`、`A:tests/live_console_capture_test.c`；`B1:firmware/.../PadUsbLogDxe/PadUsbLogDxe.c`、`B1:docs/usb-and-device-debugging.md`；`B2:README.md` 屏幕日志 | 协议/环/守卫/测试结构是通用代码，但所有硬件常量需 TB321FU 重配并实测；B1 的 UEFI USB Generic 导出需 TB321FU 的 USB Device 协议与端点支持 | A 主机测试：H；设备 COM5 交互仅作者声明；B1 UEFI Log：D1†；TB321FU **C1 CDC 身份/端点未实测**，当前仅作备用，不可依赖 |
| 7. GPU / NativeMetal | ① 上游 `UniXNU/NativeMetal` 的零 Vulkan AIR→NIR→IR3→PM4 路线与“以硬件 VSC/UBWC/PM4 特性为目标”的架构；② A 的 A750 内核 seam（GMU/HFI/DCVS/SMMU/GMU firmware 加载）与 B1 的 `gpu-acceptance-criteria.md` 验收维度（fault 计数、FPS/GPU ms、FrameInfo/RelbufInfo、温度/功耗）；③ A/B1 的 DPU 分片取数/回写/同步软件模型 | `A:package/Tb710fuA750/*`、`A:patches/native-metal/0001..0048`、`A:docs/GPU_REFERENCE_A750.md`、`A:docs/POWER_BATTERY.md`；`B1:package/PadA750*.inc`、`PadDpu*.inc/h`、`B1:docs/{caihong-dpu.md,gpu-acceptance-criteria.md}`、`B1:tests/pad_dpu_*.cpp`；`A:external/NativeMetal`（pin `db624fa1…`） | 同代 Adreno 750（SM8650）与同一 XNU GPU ABI，但用户态前端仍需按 TB321FU GPU 固件/OPP 与面板适配；上游许可证未确认，未获许可前不复制代码 | A：D5†作者声明（未独立复现）；B1：D5†/文档（证据未入库）；TB321FU 当前 `gpu-metal=0`/`dpu-scanout=0` 首启保守参数，A750/NativeMetal **尚未启用验证** |
| 8. 存储与恢复 | ① UFS 事务式交接/quiesce/事件驱动根发布/root-partition 运行时选择的框架（A `patches/ufs`、`SourceStorage`/`SourceRootBinding`）；② 失败诊断闭环：A 的 ramoops/QR + 主机解析 + 文档化回退；B1 的 Sahara crash-dump + 固定 UEFI Log 区导出 + `--restore` 原厂 recovery；③ `README`/`HOST-VERIFY` 式的“只读—备份—校验—分阶段写入”门禁 | `A:patches/ufs/*`、`A:package/{SourceStorage.cpp,SourceRootBinding.cpp,SourceRootPolicies.cpp}`、`A:docs/{SOURCE_STORAGE_ABI.md,FLASH_UFS.md}`、`A:scripts/{check_ramoops_snapshot.py,check_live_log_*.py}`；`B1:scripts/{pad_sahara_recover.py,read_pad_boot_trace.py,pad_remote_boot.py}`、`B1:docs/usb-and-device-debugging.md`；`C:docs/HOST-VERIFY.md` | 恢复/证据流程不依赖具体机型的地址；地址/端点必须替换为 TB321FU 实测；任何写入需遵循主线/用户授权 | A：H + D3†/D5†；B1：S0/H；TB321FU 已有 9008/TWRP 双底座、`capture_ramoops_recovery_b.sh` 干跑通过、UEFI live FDT 回收闭环；**尚未 XNU 启动、未执行恢复槽回收** |
| 9. 构建与 CI | ① A 的多阶段 macOS 26 workflow（prelink/native/UFS stages）+ 每个结论附 run_id/commit/产物 SHA-256 的 `docs/evidence/*.json` 模板，显式 `hardware_verified` 字段；② C 的 `HOST-VERIFY`“Every entry is a build, not a boot”与四 flags false 的诚实资格标记；③ 主机测试/静态检查脚本化（`check_usb_cdc_*`、`check_tb710fu_*`、`verify.py`） | `A:.github/workflows/*`、`A:docs/evidence/*`、`A:scripts/*`、`A:tests/*`；`C:docs/HOST-VERIFY.md`、`C:.github/workflows/{build,data-seed}.yml`、`C:scripts/check-*.py`；`B2:scripts/verify.py`；`B1:toolchain/*`（仅方法） | 工作流/证据 schema 与机型无关；但 TB321FU 需保持自有 runner/profile/身份，绝不把参考仓库的 secret/identity 拿来 | TB321FU 已采用 A 式工作流与证据 JSON，且已有 `l2-gpu-verify.json=PASS` 等主机产物；**尚需把 TB321FU 的第一个 XNU 早期证据以 `hardware_verified` 诚实字段记录** |

**A 类适用条件汇总**：上述每一项在进入 TB321FU 之前都至少满足：(a) 许可证清晰（A/C 无 LICENSE，需先取得作者许可；B1/B2 为 BSD-2-Clause-Patent，保留版权与 SPDX）；(b) 版本/OS profile 相同（TB321FU 目前为 `macos-27.3-26C5035r`、4 KiB 页）；(c) 不含板级常量的纯机制或经 TB321FU 重配；(d) 有主机测试/构建验证后再谈设备验证。

---

## 9. TB321FU 必须实测的技术（B 类：可参考但必须修改/实测）

> 本类是“参考仓库已有方案，但换到 TB321FU 必须改值并验证”的清单。**验证事项**具体到 TB321FU；**建议验证方法**遵守主线零写入/备份门禁（未授权的写操作只列方法、不执行）；**失败风险**说明最坏后果。截至读取时 TB321FU 尚未证明进入 XNU 早期，因此所有“首启/后续”均以主线门禁与授权为前提。

| # | 模块 | 技术项 | 来源（快照路径） | TB321FU 必须修改/验证的适配点 | 建议验证方法（只读优先，写入须授权） | 失败风险 |
| --- | --- | --- | --- | --- | --- | --- |
| B-1 | UEFI | 内存表与可用窗口（12 GiB vs 8/16 GiB） | `A:firmware/overlay/.../MemoryMapLib.c`、`A:docs/MEMORY_MAP_8GB.md`、`A:scripts/check-tb710fu-memory-map.py`；`C:board.toml`/`dts` 内存 | TB321FU `MemoryMapLib.c` 已有 `MPSS_Reserved 0x86B00000..0x9B000000` 标 `HobOnlyNoCacheSetting`、`ramoops@0xA2000000` 4 MiB `UNCACHED_UNBUFFERED_XN`；`[payload.adt] owned_memory_size=0x140000000` 仅 5 GiB；需用干净 live FDT 核对完整 12 GiB、UEFI 保留、DDR bank、`DBI_Dump`/splash 等区间；不得含位翻转误码 | ① 用主线现有 `Tb321fuRamoopsDxe` 的 `DumpLiveFdtMemorySummary()` 回收 live FDT，多次比对/校验 `/memory/reg` 与 `/reserved-memory`；② 写主机校验脚本（仿 A `check-tb710fu-memory-map.py`/C `check-memory-map.py`）验证每个描述符不重叠、不覆盖固件区；③ 先保持 5 GiB 首启，桌面稳定后再逐级扩窗并用内存压测验收 | 窗口/保留区错误→XNU 与固件/DMA 冲突、早期 panic、内存丢失；误码 live FDT 生成的表会把坏值带给内核 |
| B-2 | UEFI | ramoops 日志回收 | `A:firmware/.../Tb710fuRamoopsDxe`（A-UEFI）、`A:docs/UEFI_PORT.md`、`A:docs/evidence/ramoops-*`；TB321FU 自有 `Tb321fuRamoopsDxe.c` | A 的 ramoops 在 `0xAC300000`（40 项表中 `Ramoops_Reserved`）；TB321FU 为 `ramoops@0xA2000000`（4 MiB）；需验证 UEFI 写入→Android `pstore` 读取无丢行/位翻转；不要把 A 的地址/长度带入 | 仅通过既有安全热启路径（非写入分区）回收 `console-ramoops-0`；每次对日志做 CRC/重复读对照；将阶段标记写入已知结构，不把“看到 UEFI 菜单”当 XNU 证据 | 日志区错位→覆盖其他保留区/重启丢日志；位翻转→误判阶段/伪造成功 |
| B-3 | ADT/DTB | ADT 身份与产品属性（`chip_id`/`model`/`compatible`/product/`chosen`/`unique_chip_id`） | `A:board.toml [payload.adt]`/`[adt.product.*]` 与 A 注释（`Mac17,11`、35 个 product 属性）；`B1:board.toml [adt.root.string]`；`B2:board.toml [payload.adt]`；`C:board.toml` | TB321FU 当前有 `chip_id=0x6050`、`sRGB`、`partially-occluded-display=0`，但 `[adt.root.string]`/`[adt.chosen.string]` 与 `unique_chip_id` 路径需确认是否由 profile/生成器提供；不得用 A 的 `Mac17,11` 或 B1 的 `OPD2404` 作为身份；需确认 macOS 27.3 的 platform expert 能匹配 TB321FU 的 root/product/chosen | ① 读 TB321FU `kernel.macho.adt` 二进制/文本（已有 `inputs/vendor_boot_b/stage1-gop-safe/kernel.macho.adt` 17,308 B）核对生成的 root/product/chosen 属性；② 对照 FW `docs/concepts/payload.md` 的 ADT 生成要求做 host diff；③ 首启后仅用真实 checkpoint 验证，不依据声明 | 缺 `/arm-io`、model 不匹配、缺 `boot-uuid`→无法匹配根卷/平台专家，启动停早期；误用他机 UUID→卷不挂载或误写他卷 |
| B-4 | DarwinBoot | LZMA 内核展开与交接阶段可见性（86 MiB payload + 5 GiB 窗口） | `A:firmware/patches/0002-darwinboot-lzma-kernel.patch`、`0004-darwinboot-handoff-stages.patch`；`DB:Entry.S`、`DB:MemoryWindow.h`；TB321FU 当前 `port/tb321fu/firmware/patches`（0002/0004 与 A 逐字节一致） | 需在 TB321FU 的 5 GiB owned window、`MEMORY_MAP`、ramoops/CDC 路径下验证：LZMA 解压后约 143 MB 内核 + ADT + trustcache 的落位与窗口；`0004` 去掉色带后 `TB_HANDOFF_COLOR` 的 5 个 marker 是否不被误用；原 TB321FU 镜像无 payload，需用已校验 `vendor_boot_b`（含 86 MiB FAT）走无损/授权路径验证 | 先主机侧验证 UEFI 构建与 `DarwinBoot` 字节补丁一致性（`git diff`/哈希）；阶段 2 首启（已获用户授权的前提下）用 ramoops/CDC 捕获阶段标记；不把源码注释“host-reviewed”当验证 | LZMA 解压缓冲不足→DarwinBoot 报 `LZMA kernel expand failed` 或覆盖内存；阶段标记坐标/颜色干扰 GOP/面板；无日志时回到 UEFI reset 无法定位 |
| B-5 | XNU/存储 | `tb710fu-root-partition=userdata` 整段 userdata 根卷方案与 Data 持久化（不拆 GPT） | 主线 `port/tb321fu/board.toml`（`tb710fu-root-partition=userdata`、`data-persist=2`、`apfs-boot-shim=1`）；A `patches/ufs/0008/0014`、`docs/FLASH_UFS.md`；B2 根卷 EAUTH 80 经验（作者转录）；TB321FU `HANDOFF` 阶段 2 方案 | 当前主线选择 96 个原厂分区不动、`userdata` 整段（`3613096..60884986`，约 218.5 GiB）写 macOS root+Data，需验证：① XNU 是否接受 `userdata` 分区/APFS 根卷并匹配；② 4 KiB XNU 与 16 KiB APFS `decmpfs` 的 EAUTH 风险（A 文档：4 KiB 下压缩 shared cache 页面 text-fixup 触发 `apfs_pagein error 94`）；③ `data-persist=2` 在 TB321FU 首次启动后是否创建/挂载可写 Data；④ 不拆 GPT 时没有独立 `unixnu` 分区，备份/回退如何保持 | 严格按主线门禁：`userdata-root.img` SHA-256 校验后再写入；首启仅 GOP-safe、只观察 checkpoint；首启后回读 `data.dbr`/分区哈希（只读或主线脚本）；在主机侧先做 GPT/LBA/卷 UUID `/` 一致性核对；不要在本报告阶段执行任何写 | 整段 `userdata` 覆写 Android 数据（主线已接受该风险但需保持备份/救砖底座）；EAUTH/根卷不匹配→`bsd_init` 前卡住；`data-reset=1` 或错误 UUID→持久化失败/丢种子 |
| B-6 | XNU/构建 | 4 KiB macOS 27.3 的 A 补丁同步（`xnu/core` 差异与新增） | `A:patches/xnu/core/{0001..0026}`、`A:patches/xnu/gpu-abi/*`；TB321FU `port/tb321fu/patches/xnu`（36 文件） | TB321FU 补丁来自 A 旧快照；主线只读比对发现：`0011/0019/0021` 内容与 A 最新不同；缺 A `ufs/0015-atomic-slot-count`、`0016-stream-prdt`、`native-metal/0020..0048`；需逐个 diff，判断哪些属于通用修复、哪些绑定 A 的 8 GiB/6 核/70 GiB+144 GiB 分区 | ① `diff`/`git apply --check` 在 TB321FU 主机树逐一验证；② 每批同步后跑 `check-usb-cdc`/`check-tb710fu-*`/prelink 与 `build-result.json`；③ 运行 TB321FU `docs/XNU_EARLY_TEST_PLAN.md` 的真机门禁前先完成主机闸门 | 轻率同步板级补丁→4 KiB/12 GiB 假设冲突、启动回退；UFS 队列/PRDT 补丁未经主机测试→根卷 I/O hang；A 补丁无 LICENSE，合入前需作者许可 |
| B-7 | USB CDC | C1 USB CDC 身份/端点/PHY/传输 | `A:package/Tb710fuUsbCdc/{CdcXnu.c,CdcTransportGuard.h,CdcHardware.h}`、`A:docs/USB_CDC_PORT.md`；TB321FU `scripts/capture_cdc.ps1`、`scripts/usb_cdc_1209_0001.inf`；主线 HANDOFF 明确 `1209:0001/TB710FUCDC001` 为复制常量 | 需要实测 TB321FU 的：DWC3 基址、SMMU stream ID、eUSB2 PHY、Type-C mux/方向（TB321FU 为单控制器 usb_1 分时给两个 Type-C，tlmm 58/29、ptn3222/ps5169/fsa4480 等）、VID/PID、接口类、Bulk IN/OUT 端点、序列号与 product string、DMA 对齐、供电/PHY 参数；`CdcXnu.c` 里的 `0x1209/0x0001/TB710FUCDC001`、`CdcHardware.h` `0x088e3000` 等全部需改 | ① 先以 UEFI-only/已有安全热启路径与 Windows 主机 USB 抓包只读枚举（不写分区）；② 抓到真实描述符后再改 `CdcXnu.c`/`CdcBoardPower.h`/`CdcTransportGuard.h` 并做主机单测；③ 真机首启用 ramoops/TWRP 回收为主，CDC 只作最佳努力，不依赖其获取首个证据 | 错用 1209:0001/错误端点→主机无设备/驱动不匹配，误把 COM5 当已通；SMMU/DMA/PHY 错误→控制器异常/无日志；过度依赖 CDC→首启失败时盲飞 |
| B-8 | USB/调试日志 | UEFI 阶段 Bulk 日志（替代/备用通道） | `B1:firmware/.../PadUsbLogDxe/PadUsbLogDxe.c`、`B1:docs/usb-and-device-debugging.md`、`B1:scripts/pad_usb_firmware_log.py`（均 OPD 常量） | 将 `0x1209:0x0001`、`mProduct/mSerial`（`UNIXNUPADDBG001`）、接口类 `0xff`、Bulk IN `0x81`、`LOG_LIMIT 256 KiB` 等替换/验证为 TB321FU 实测值；需 TB321FU UEFI 的 USB Device Protocol 与 AdvancedLogger 可用、且不与 UEFI→macOS 的 USB 切换冲突；仅 256 KiB 上限且只读导出 | 主机按 B1 模板自建 TB321FU 版驱动并 UEFI 构建；真机先只读验证 UEFI 阶段枚举/日志导出（不写）；与 `Tb321fuRamoopsDxe` 互为备份；失败不影响原回退路径 | UEFI USB 栈/端点不兼容→枚举失败或无法导出；Bulk 读阻塞或超时→UEFI 卡死；把 OPD 的 `0x81ce4000` 等地址/串号抄入→错误证据 |
| B-9 | 恢复 | ramoops/QR/Sahara/槽回退组合恢复 | `A:docs/FLASH_UFS.md`、`A:docs/USB_CDC_PORT.md`（`edl`/`reboot`）；`B1:scripts/{pad_sahara_recover.py,pad_remote_boot.py}`（`--restore`、`0x81ce4000+0x10000` OPD 常量）；主线 `capture_ramoops_recovery_b.sh` | 本线程不能执行；须由主线按 TB321FU 的 96 MiB `vendor_boot_b`/`boot_b`、原厂 `recovery_b`、`slot_b` 门禁设计：确认 TB321FU 的 ramoops 区、Sahara 内存日志区（**不得复制 B1 的 0x81ce4000**）、EDL 9008 入口（A-UEFI 用 `0x01FD9000`+PSCI2，属 TB710FU 常量）与回原厂恢复流程；任何切换槽位/擦写需先备份并回读校验 | 先主线现有只读/干跑脚本；首次写入遵循 `HANDOFF`/`RECOVERY` 门禁；优先以 `Tb321fuRamoopsDxe`+ADB pstore + 备槽 TWRP 验证回收；只有经用户/主线批准后才执行槽位恢复 | 误写入 `boot_a`/GPT 或错槽→变砖需 9008；错地址 crash dump→覆盖内存/固件；恢复脚本依赖错误设备标识→对错机操作 |
| B-10 | GPU | A750 内核驱动与 NativeMetal addon 启用 | `A:package/Tb710fuA750/*`、`A:patches/native-metal/0001..0048`、`A:assets/verified/*`；`B1:package/PadA750*.inc`、`B1:docs/gpu-acceptance-criteria.md`；TB321FU 已有 `port/tb321fu/package/Tb710fuA750/`（19 个补丁） | TB321FU 已有 `gen70900_zap.mbn`（12 KiB）、`gqe/sqe`、`gmu_gen70900.bin` 等本机固件（备份），但 GPU OPP/DCVS、GMU firmware 加载、SMMU 配置、addon 打包/信任缓存与 A 不同；TB321FU 当前首启 `gpu-metal=0`；A 的 addon（含 `AGXMetalA750.bundle`）不可直接用于 TB321FU（签名/身份/版本不同） | ① 先比对 A `0020..0048` 与 TB321FU 现有 19 个 native-metal 补丁，逐项审查主机侧正确性；② 用 TB321FU 自己的固件/OPP 与 addon 打包脚本实现，先主机 `l2-gpu-verify.json`/GPU 相关主机测试；③ 真机在 GOP 桌面/用户态稳定后按 `gpu-addon=1` 逐项启用，记录 `gpu_fault_reset` 与帧时间；任何失败可回退 `gpu-metal=0` | GPU 固件/OPP 不匹配→GPU fault/超时/挂死；用户态 NativeMetal 与内核 ABI 不合→WindowServer 崩溃；把 A 的 addon/trustcache 抄入→启动/签名失败且含专有二进制 |
| B-11 | GPU/DPU | 面板时序与 DPU 直出（1600×2560 CSOT NT36523N DSC） | `A:package/GopDisplay*`、`A:docs/GPU_REFERENCE_A750.md`；`B1:docs/caihong-dpu.md`（3000×2120、7 档时序、UBWC `0x103e/3/1`、8 扫描槽、4 分片）；TB321FU `board.toml`（`vsync=60`、`dpu-scanout=2` 仅参数） | TB321FU 为 1600×2560 CSOT（`NT36523N`）、背光 KTZ8866+ET5907、具体 DSI C-PHY/DSC/刷新率上限需从本机 DTS/面板驱动与 `last_kmsg` 实测再建；A 的 3200×2000 双 DSI、B1 的 3000×2120 表、C 的 1116×2480 均不可用；需重采 DPU 分片/LM/UBWC bank/stride/DPU SMMU 分组和 VBlank | 首启只用 GOP（`stage1-gop-safe`：`gpu-metal=0`/`dpu-scanout=0`）；阶段 3 后在主机侧先生成时序/布局表并校验 `check_gop_display_*`；真机先 60 Hz 单层、再逐级到 120/165 Hz 与多图层；每步保留 boot-arg 回退 | 时序/分片/UBWC 错误→黑屏/花屏/撕裂/DPU fault/DMA 越界；DSC 配置错→面板不亮；与 GPU/内存窗口冲突→随机崩溃 |
| B-12 | 面板/输入 | KTZ8866 背光与触控 NT36523N | `B1:package/PadBacklight*`、`B1:scripts/build_pad_display.py`（KTZ8866 模型）；`A:package/Tb710fuInput/*`（NT36532）、`A:docs/INPUT_TOUCH_KEYS.md`；TB321FU `port/tb321fu/package/Tb321fuKtz8866.h`、`Tb321fuTouchConfig.h` | TB321FU 背光为 `ktz8866` + `et5907`，需从 TB321FU DTS/本次 last_kmsg 校准 I2C 总线/地址、`enable-gpios tlmm 87`、各 sink/最大电流/亮度曲线；触控为 NT36523N CSOT 固件（`novatek_ts_csot_fw.bin`/`mp.bin`），SPI4、reset GPIO161/IRQ162，需确认固件上传与坐标映射；A 的 NT36532/SY7758 与 B1 的 Novatek OPD 固件都不可复用 | 主机侧对照 TB321FU 已有 `Tb321fuKtz8866.h`/DTS 做寄存器与 GPIO 校验；真机阶段 3 逐项开背光、触控，应用 `tb710fu-backlight=2`/`tb710fu-touch=3` 参数与现有回退；记录原始输入事件/亮度读数 | 背光参数错→黑屏/过压；触控固件/GPIO 错→无触控/触摸乱跳；把 B1 的 Pogo/手写笔固件套入→识别错乱 |
| B-13 | 音频 | 2×AW882xx + WCD9395 音频 | `B1:package/{PadAudioReach.c,PadAw882xx.c,PadAudioService.cpp,PadAudio.cpp}`（6×AW88261）；`A:package/Tb710fuAudio`（4×AW88461）；TB321FU `backups/.../vendor_etc/acdbdata`（75 文件）与 `aw882xx_acf.bin` | TB321FU 为 2 个 AW882xx（`&i2c8` `0x34/0x37` 待最终核对；复位 tlmm120/128）、WCD9395；需按 TB321FU 原理图/DTS 与 `acdbdata` 重生成路由/校准；不能沿用 B1 的 6 扬声器拓扑或 A 的 4×AW88461 配置 | 主机对照 TB321FU DTS 与厂商配置检查 I2C/GPIO/路由；真机先用只读音频遥测/寄存器探测，再逐路播放验证；使用 TB321FU 自备份的 `acdbdata`/固件 | 错用他机 acdb/路由→无声、破音或功放保护；错 GPIO/供电→功放不启动/I2C 冲突 |
| B-14 | 无线 | WCN7850 Wi-Fi 7 / BT | `A:package/{Tb710fuWifi,Tb710fuBluetooth}`、`A:docs/{WIFI_WCN7850.md,BLUETOOTH_WCN7850.md}`；`B1:package/{PadWifi*,PadBluetooth*}`、`B1:docs/wireless-debugging.md`；TB321FU 备份 `firmware_mnt`（365）与 `bluetooth_fw`（66） | 同 WCN7850，但需按 TB321FU 的 `wlan_en tlmm16`/`bt_en tlmm17`、供电 rail、UART 3 Mbaud 引脚、PCIe0/MHI/Stage-1 SMMU、固件文件名（`amss.bin`/`board-2.bin`/`amss20.tlv` 等按本机备份核实）重配；A 文档特别提醒 BT 电源代码不得在 Wi-Fi 活跃时拉低 `WLAN_EN`；B1 的 `device.json` 序列绑定不可复用 | 先主机 `check-tb710fu-wifi-host.py` 类测试与 DTS 核对；真机在桌面稳定后按 `wifi=0/bt=0` 禁用状态逐项启用、观察 `IO80211`/HCI 日志；保留 boot-arg 回退；不切他机引脚/rail | GPIO/rail/固件错→Wi-Fi/BT 不枚举或崩溃、UART 冲突、共存拉低导致掉线；错用 OPD 序列/固件→非法信号 |
| B-15 | 传感器/电源 | `sensors.pack`（lsm6dso/mmc56x3x/stk_stk3a5x）与电池/平台休眠 | `A:package/Tb710fuSensors`（STK6B9X）、`A:docs/POWER_BATTERY.md`；`B1:package/PadSensors*`、`PadPmicGlink.cpp`、`PadBattery.cpp`（OPD）；`B1:scripts/make_pad_data_linux.py`（思路）；TB321FU 备份 `vendor_etc/sensors`（109 文件） | TB321FU 传感器组合与 A/B1 不同，需使用 TB321FU 自己的 `/vendor/etc/sensors` 生成 `sensors.pack`（当前主线 `data.dbr` 是否含 pack 需核对）；PMIC GLINK 电池/`AppleSMC` 与 `platform-sleep=1` 需按 TB321FU 的 PM8550/PMK8550 拓扑、双 Type-C/Hall/Pogo 唤醒源实测；B1 的 `sleep-disabled=1` 不能作为 TB321FU 默认 | 先仅启用电池/温度只读遥测（阶段 3.4）；传感器 pack 主机生成后校验哈希再进设备；`platform-sleep` 最后单独启用，做单键唤醒/睡眠循环；每项 boot-arg 回退 | 错 pack→传感器全失效/方向错误；电源拓扑错→电池误报/无法充电/休眠变砖式无法唤醒；唤醒源错→睡眠卡死 |
| B-16 | 视频/外设 | Iris33 硬解与摄像头 | `A:package/Tb710fuIris`、`A:docs/VIDEO_IRIS.md`；`B1:package/iris33/`、`B1:patches/iris33/`、`B1:docs/caihong-dpu.md`；TB321FU 备份含 `vpu33_4v.mbn`（2.3 MB）等 | TB321FU 的 VPU 固件/时钟/OPP、SMMU、HFI 队列需按本机固件与 DTS 重做；`vpu33_4v.mbn` 文件名与备份版本对应需核实（参考 A 的 `vpu33_4v.mbn`）；摄像头为 A 的 GC13A2/OV13B10 或 B1 的 SC820CS/SC1320CS，TB321FU 摄像头型号未在本次核对，**尚未证实**；在无需求前不列入短期主线 | 阶段 3/4 只在主机侧编译绑定与在设备上单项 decode 验证；摄像头先确认 TB321FU 硬件与 firmware 后再评估；每项保留 disable 参数 | 固件不对→VPU 无响应/超时；未确认硬件就套驱动→I2C/CSI 冲突、崩溃；摄像头配置错→SMMU fault |
| B-17 | 外设/OTG | 双 Type-C 口 mux 与 USB OTG Host | `A:package/Tb710fuOtg`、`A:docs/USB_CDC_PORT.md`（单口、QMP 5 Gbps、UCSI）；`B1:package/PadUsb*`、`B1:docs/caihong-dpu.md`；TB321FU DTS/armada 补丁（主线 `upstream/armada-tb321fu`、`tb321fu-linux`） | **无任何参考项目覆盖 TB321FU 的双 Type-C 端口共享单控制器（usb_1）方案**：`tlmm 58` 切 C1/C2、`tlmm 29` 判 C1 方向、i2c6 上 ptn3222/ps5169/fsa4480/ps5169 等 mux、UCSI 角色切换；A 的单口 QMP PHY 参数与 B1 的 DWC31 探针均不可直接套用；主线阶段 4 之前不应投入 | 先只读主机侧从 TB321FU DTS/armada 驱动还原 mux/PHY/角色；设备上先保持 C1 口作为固定调试通路，之后单口 UCSI/role-switch 逐步测试，避免同时切 C2；每步可回退到 USB 2.0/固定设备模式 | mux/方向错误→USB 不枚举或角色错乱；错误 PHY 配置→控制器挂死/无调试口；双口同时切换→供电/数据冲突 |
| B-18 | 构建/CI | 参考项目代码与工具链许可证/来源合规前的主机验证 | A/A-UEFI/C 无 LICENSE；B1/B2 BSD-2-Clause-Patent；上游 `NativeMetal` 许可证未确认；B1 `package.yml` 模板；C FD 不确定 | 在把任何参考代码作为补丁/驱动合入前，需要：确认 A/C 作者许可；确认 NativeMetal commit/许可证；B1 工具链补丁若使用需保留 BSD-2-Clause-Patent 声明并核对 llvm/ldid 上游版本；不要把 A 的 `assets/verified` 或任何 Apple/vendor 二进制约提交 | 用许可证清单/`SPDX` 审计脚本；对每项参考做“参考 vs 衍生代码”记录；先主机构建/测试、再由主线决定合入；证据写入 TB321FU 自己的 JSON | 许可证不清→无法合法分发/被迫回退；抄入不兼容二进制→侵权/构建失败；误用 A 的 3 MiB/4 MiB FD 参数→容器不启动 |
| B-19 | 构建/CI | 16 KiB 页迁移（仅未来可选项） | `B1:board.toml [arch] page_size=16384`、`B1:patches/xnu/opd2404-native-16k.patch`、`B1:scripts/check_pad_16k.py`、`B1:toolchain/{llvm-pad.patch,ldid-pad.patch,clang-pad-wrapper}` | 当前 TB321FU 为 4 KiB 页；16 KiB 会改变内核编译、所有 XNU 补丁、页表、IOMMU、trust cache、ldid 签名、用户态 ABI；B1 的 16 KiB 工具链补丁与 `check_pad_16k.py` 只验证编译期常量，B1 的板级值也不适用 | 不进入当前里程碑；待 4 KiB 桌面稳定后单独立项：先完整评估 patch 集/工具链/签名，再主机回归与设备验证 | 在 4 KiB 主线混入 16 KiB 常量/工具链→ABI/签名全面不一致、启动失败；重打包成本极高 |

**B 类执行顺序建议（与主线阶段对齐）**：B-4/B-1/B-3/B-5 属于首启前/首启时的基础链；B-7 是首启日志能力，必须与 ramoops 并行准备但不作为唯一依赖；B-6/B-9 属主线授权后的变更与恢复；B-10/B-11/B-12 属 UI 稳定后的显示链；B-13–B-17 属阶段 3/4 外设；B-18 是所有合入前的许可证门禁；B-19 仅在桌面稳定后评估。


---

## 10. 当前不建议采用的技术（C 类）

> C 类不代表“技术不好”，而是**在本快照与 TB321FU 当前阶段/约束下不应直接采用**：包括其他主板的数值/参数/二进制、未在设备上验证的路线、与 TB321FU 当前 4 KiB/macOS 27.3 骨架冲突的方案、许可证不明的代码、以及会破坏主线“先备份、零写入、分阶段验证”门禁的做法。

| # | 技术/参数（C 类） | 出现位置（快照） | 不采用的具体原因 | TB321FU 应改用的方式/前提 |
| --- | --- | --- | --- | --- |
| C-1 | **B1 的 16 KiB 页迁移**（`page_size=16384`、`opd2404-native-16k.patch`、16 KiB 版 `ldid-pad.patch`/`llvm-pad.patch`、`check_pad_16k` 常量） | `B1:board.toml [arch]`、`B1:patches/xnu/opd2404-native-16k.patch`、`B1:toolchain/*`、`B1:scripts/check_pad_16k.py` | TB321FU 主线和 macOS 27.3 profile 当前是 4 KiB；16 KiB 会影响所有内核补丁/页表/IOMMU/trustcache/ldid/用户态 ABI；B1 的工具链补丁仅为主机编译期验证、且板级值不同 | 不进入当前里程碑；若未来需要，单独立项并重新评估全部补丁/工具链/签名，不用于首次点亮 |
| C-2 | **B1 的 OPD2404 板级常量**：`3000×2120` 双 DSI 120/144 Hz、7 档时序、8 扫描槽、4 分片 VIG/DMA、UBWC `0x103e/3/1`、`6×AW88261`、6P+2E 核频/`kern.compressor_pool_multiplier=4`、`owned_memory_size=0x200000000`、`0x8C0000000+0x140000000` 内存、`OPD2404`/`A1F403C5…`、`UNIXNUPAD`、`sda14..17`、`e04f9d16`、`UNIXNUPADDBG001`、`OPD2404 UEFI Log`、`pad_remote_boot.py`/`install_pad_ufs.py` 写分区流程 | `B1:board.toml`、`B1:docs/caihong-dpu.md`、`B1:package/PadDpu*`/`PadA750*`、`B1:scripts/install_pad_ufs.py`、`B1:device.json`、`B1:docs/usb-and-device-debugging.md` | 均绑定另一台平板的面板/电源/音频/内存/GPT/序列号；执行其写分区脚本可能擦除 TB321FU 的 `userdata`/GPT/其他分区（而且它是 16 KiB 页） | 只借方法/模型/验收维度；数值、分区、固件、身份全部用 TB321FU 的 live FDT/备份/实测重做；**禁止运行 B1 任何写盘或恢复脚本** |
| C-3 | **B1 在 HEAD 已删除的 `drivers/PadNativeMetal/` 与“v206/v425–v469 验收已通过”作为移植依据** | `B1:README.md`、`B1:AGENTS.md` 仍引用 `drivers/PadNativeMetal/`；`git show --stat d573282` 已删 118 文件；`.gitignore` 忽略 `evidence/`/`out/` | 源码在 HEAD 不存在，README 链接失效；性能数据与设备日志不可审计（作者声明） | 用户态 GPU 只考虑上游 `UniXNU/NativeMetal`；先确认许可证与固定 commit；不要把 B1 的基准当作 TB321FU 验收结果 |
| C-4 | **A（TB710FU）的板级参数**：`MemoryMapLib.c` 的 40 项 8 GiB 内存表、`RAM_High 5 GiB`、`UEFI_FD 0xA7100000+0x300000`、`owned_memory_size=0x180000000`、`tb710fu-root-partition=unixnu`、70 GiB+144.71 GiB 分区拆分、`3200×2000` DPU 时序、双 SY7758、NT36532/`novatek_nt36532_fw.bin`、4×AW88461、`0x1209:0x0001`/`TB710FUCDC001`/SID `0x40`/eUSB2 `0x088e3000`/DWC3 `0x00a600000`、`Mac17,11`、A 自身的根卷/数据卷 UUID | `A:firmware/overlay/.../MemoryMapLib.c`、`A:board.toml`、`A:package/Tb710fuUsbCdc/*`、`A:docs/USB_CDC_PORT.md`、`A:package/{Tb710fuA750,Tb710fuInput,Tb710fuAudio}`、`A:docs/MEMORY_MAP_8GB.md` | A 为 8 GiB/6 核/另一块面板；当前 TB321FU 虽复制了部分 A 的 `tb710fu-*` 参数与 CDC 代码，但这些参数在 TB321FU 未验证；TB321FU 是 12 GiB（当前保守 5 GiB）、8 核、1600×2560 CSOT、2×AW882xx、双 Type-C | 逐项用 TB321FU 实测替换；当前已有 `TB321FU:port/tb321fu/board.toml`、`Tb321fuKtz8866.h` 等本机实现；A 的数值只能作为“格式示例”，不得作为事实 |
| C-5 | **A 的 4 KiB XNU 压缩 shared cache `text-fixup` 注入**（A README/注释中描述的 16 KiB APFS decmpfs 单页 patch） | `A:README.md` “4 KiB XNU vs. 16 KiB APFS decmpfs”；`A:board.toml` 第 194–197 行注释（`apfs_pagein error 94`、`WindowServer SIGBUS`） | 在 4 KiB XNU 下对 16 KiB APFS `decmpfs` 块内单页做 `text-fixup` 会引发 EAUTH/哈希不匹配，A 自身已明确禁用；B2 的 EAUTH 80 也说明认证/根卷问题不能用“绕过补丁”长期掩盖 | 保持 A 的“不注入 text-fixup，配 `sRGB`/`IOMFBCompressionSupport=0`”原则；EAUTH 由根卷/签名/策略链正确配置解决，不以补丁为默认 |
| C-6 | **A/B1/A-UEFI 的签名二进制与专有资产**：`assets/verified/*.gpuaddon`/`*.trustcache`（含 `AGXMetalA750.bundle`）、A/B1 的 GPU 固件、A-UEFI `SILICIUM_UEFI.fd`、B1 的 `PadFirmware`/原厂固件、B2/C 的 `proprietary-files.txt` 所列固件/DXE/DTB、任何 Apple IPSW/KDK/系统文件 | `A:assets/verified/`、`A-UEFI:Artifacts/`、`B1:firmware/.../Binaries` 相关、`B2:proprietary-files.txt`、`C:proprietary-files.txt`、各仓 README | 二进制带签名/身份/版权（Apple 或 OEM），不可跨机复用、不可提交到仓库；使用可能侵权或直接导致设备启动失败 | TB321FU 只从自己的 `backups/TB321FU-ZUXOS-1.5.10.184/` 或原厂 9008 包提取固件（如 `gen70900_zap.mbn`、`vpu33_4v.mbn`、`aw882xx_acf.bin`）；不进 git，不跨机复制 |
| C-7 | **B2（Axiang-dev）的 iOS 17.7.11/iPad 身份路线与 HFS+ 根镜像作为 TB321FU 方案**：`product="iPad7,1"`、`chip_id=0x8011`（IPSW 身份）、`j120ap`、`chip_id=0x207`（payload.adt）、根 UUID `366B077F-…`、`ipad_identity=true`、`EARLY_SECURITY_INIT` 注释、`HFS+` OS+SystemOS 合并、EAUTH 80 bring-up 补丁、`scripts/pack-hfs-userdata.py`、`iosroot.yml`、归档状态 | `B2:board.toml`、`B2:README.md`、`B2:configs/*`、`B2:scripts/*`、`B2:.github/workflows/iosroot.yml` | 目标是 iOS 17.7.11/4 KiB 的 iPad 身份 + HFS+ 路线，与 TB321FU 的 macOS 27.3/APFS/4 KiB 完全不同；作者自己标注 HFS+ 根镜像待上机、launchd 失败于共享缓存；EAUTH 80 绕过是 bring-up 手段，不是可沿用架构；仓库归档状态存疑 | 仅借鉴其“屏幕日志逐行定位、根卷/UUID 匹配分析、失败边界明确”的方法；不采用其身份、UUID、HFS+方案或补丁 |
| C-8 | **C（NX769J）的 iOS 16.5/iPhone X 身份与镜像**：`iphone10,3`/`D22AP`、`chip_id="207"`、根 UUID `97A3EB1A-…`、`header_version = 0` 的 `boot.img`、`SILICIUM_UEFI.fd`（同源两次哈希不同）、`CONFIG_XNU_NATIVE_ADRENO=n`、无设备验证的 prelink/64 条 xnu-8796 系列、缺失的 `scripts/dual_sys/` | `C:board.toml`、`C:docs/HOST-VERIFY.md`、`C:patches/xnu/series`、`C:configs/nx769j_defconfig`、`C:README.md` | C 是 iOS 16.5 手机目标（iPhone 身份 + Goodix/1116×2480 等），与 TB321FU 的 macOS 27.3 + SM8650 平板完全不同；其镜像从未上机，v0 header 与设备 v4 冲突，FD 不确定，无 GPU/CDC；不能当可启动产物 | 只借其 `HOST-VERIFY` 证据纪律、内存表/DTS 主机校验脚本方法、`extract-root-volume-uuid.py` 等工具思想；不采用其 boot.img/FD/ADT/标识/配置 |
| C-9 | **B1 的 CI 模板 `package.yml`、`device.json`/固定序列号绑定及 `reserved_cdc_serial` 身份** | `B1:.github/workflows/package.yml`、`B1:device.json`、`B1:setup-host.json` | `package.yml` 仍含 `REPLACE/uefi-example` 占位、依赖 `UNIXNU_UNIQUE_CHIP_ID` secret；`e04f9d16`/`UNIXNUPADDBG001` 是 OPD 设备专用；直接使用会绑定错设备/无法复现 | 使用 TB321FU 自己的 workflow/secrets/主机绑定；B1 的脚本仅作方法参考；不提交任何真实序列号/凭证 |
| C-10 | **跨项目“构建产物=启动成功”的证据升级**：把 A 的 `docs/evidence/*` 或 B1 README 基准或 C 的 `HOST-VERIFY` 构建结果直接写成 TB321FU 或参考已实机通过 | 本报告 §3/§6 的全部作者声明/构建记录 | A 的 147 个 JSON 中 0 个 `hardware_verified: true`；B1 证据被忽略；C/B1/B2 作者均未声明 TB321FU；混用会欺骗后续决策 | 证据分级记录；TB321FU 每项必须有自己的设备日志/哈希与 `hardware_verified` 字段；没有的写“尚未证实” |
| C-11 | **把 B1/B2 的 `unique_chip_id`/device identity/UUID 或 A 的 `--unique-chip-id` secret 直接沿用**；把 A 的 `assets/verified/SHA256SUMS.txt` 当 TB321FU 信任资产 | `A:board.toml` 注释、`A:assets/verified/`、`B1/board.toml` `[root]` UUIDs、`B2:board.toml` `unique_chip_id="required"` | 设备身份/UUID/签名资产与设备绑定；错用会导致卷不匹配或签名错误；A/B 的资产仅属它们 | 用 TB321FU 实测的 SoC 序列号 `2824938239`（`0xa85f1ebf`，主线 ADB 实测）与本机 APFS 卷 UUID；addon/trustcache 由主线自己构建与签名；不提交 secrets |
| C-12 | **在未获许可前直接复制 A/A-UEFI/C 的代码、补丁、脚本到 TB321FU 主线** | A/A-UEFI/C 仓库根无 LICENSE；`FW`/`DB`/B1/B2 为 BSD-2-Clause-Patent；`NativeMetal` 许可证未知 | 无 LICENSE 不等于可自由复制/改写分发；内部参考也有权属与合规要求；B1/B2 的 BSD-2-Clause-Patent 需要保留版权/免责声明；NativeMetal 未确认 | 先向 A/A-UEFI/C 作者确认许可或仅作技术参考；任何实际合入由主线开发者批准并保留来源/commit 记录；见 §12.3 |
| C-13 | **将 B1 的 16 KiB `ldid-pad.patch`/`llvm-pad.patch` 直接用于当前 4 KiB TB321FU 工具链** | `B1:toolchain/*` | 与 4 KiB/现有 ldid/LLVM 版本不匹配，可能破坏签名或 prelink；许可证虽为 BSD-2-Clause-Patent 但版本绑定 | 仅在未来 16 KiB 立项时评估；当前不引入 |

---

## 11. 许可证和外部依赖

### 11.1 许可证状态（2026-12-22 快照核对）

| 仓库/组件 | 许可证状态 | 对 TB321FU 的使用含义/义务 | 证据（快照路径） |
| --- | --- | --- | --- |
| **A**（limingerf/UniXNU-tb710fu） | **无 LICENSE 文件**（GitHub 识别 `None`） | 不能假定可复制/改写/分发；需向作者取得明确许可后再合入代码/补丁；报告仅作技术参考/引用（注明来源与 commit） | 仓库根 `ls LICENSE*` 无；`README.md`/`STATUS.md` 无许可声明 |
| **A-UEFI**（limingerf/unixnu-tb710uefi） | **无 LICENSE 文件** | 同上；其 UEFI 驱动/菜单/脚本不可直接抄入 TB321FU | 仓库根无 LICENSE |
| **B1**（breezeczz/UniXNU-caihong） | **BSD-2-Clause-Patent**（根 `LICENSE`：`Copyright (c) 2026, UniXNU contributors`；部分源文件带 SPDX） | 允许再分发/修改（保留版权、许可文本、专利授权）；须逐文件保留 SPDX/版权；仍不得复制其专有固件/Apple 资产 | `B1:LICENSE` 第 1–6 行；`PadUsbLogDxe.c` 头 `SPDX-License-Identifier: BSD-2-Clause-Patent` |
| **B2**（Axiang-dev/UniXNU-caihong） | **BSD-2-Clause-Patent**（`Copyright (c) 2026, UniXNU contributors.` + `UniXNU-caihong contributors.`） | 同上；README 归档声明与 API 差异不影响许可证文本 | `B2:LICENSE` |
| **C**（Asultop/UniXNU-NX769J） | **无 LICENSE 文件** | 同 A：需作者许可前只作参考；其 `proprietary-files.txt` 所列二进制更不可分发 | 仓库根无 LICENSE；`proprietary-files.txt` |
| **FW**（UniXNU/UniXNU） | BSD-2-Clause-Patent | 框架依赖；保留版权/许可 | `FW:LICENSE` |
| **DB**（UniXNU/DarwinBoot） | 文件头 `SPDX-License-Identifier: BSD-2-Clause-Patent`（README/源码） | 同上 | `DB:DarwinBootPkg/Driver/*.c` 头；`B1:PadInitrdDxe.c` 头 |
| **UniXNU/NativeMetal**（A/B1 引用） | **未确认**：A 子模块 pin `db624fa171b0a414a6fd400b20a479749941d123`；GitHub 识别/仓库文件未在本次克隆核对，不得假定为 BSD | 用户态 GPU 前端若要用，先取得仓库许可证与固定 commit；未确认前不复制代码/资产 | `A:external/NativeMetal`（gitlink）；`B1:README.md` 引用 PR #72/#76/#78/#80/#82；本次未克隆该仓库 |
| **Mu-Silicium / EDK II 基座** | 未在本次逐文件核对（Mu-Silicium 为 EDK2 派生，具体许可证以该仓库为准） | UEFI 构建依赖；如果 TB321FU 继续使用需按主线已有许可流程，不由本报告判定 | `B1:board.toml [firmware] submodules`、`A:board.toml`、`C:firmware/README.md` |
| **Apple 资产**（IPSW/KDK/XNU 源码/系统镜像/AGXMetalA750.bundle 等） | Apple 软件许可/专有，非开源可再分发 | 只能在合规范围内本机使用；**不得提交**；A `assets/verified` 内含 Apple bundle，B1/B2 的 IPSW URL 指向 Apple CDN；TB321FU 也不得提交 | `A:assets/verified/*`、`B1:board.toml [ipsw]`、`B2:board.toml [ipsw]`、`C:proprietary-files.txt` |
| **OEM 固件/专有二进制**（高通/联想/一加/ZTE 的 DXE、GPU/ZAP、音频、触控、传感器、厂商配置等） | 专有，受版权/许可限制，仓库多以 `proprietary-files.txt`/本地备份/未跟踪方式处理 | 只从 TB321FU 自己备份提取；不入 git；不跨机使用/分发 | `A-UEFI:README.md`（`Binaries`、固件）、`B2:proprietary-files.txt`、`C:proprietary-files.txt`、`A:assets/verified`、主线 `backups/`（本地、已 `.gitignore`） |

### 11.2 外部依赖清单（从各仓库配置/脚本可追溯）

| 依赖 | 用途 | 版本/固定点（快照） | 涉及仓库 | 备注/风险 |
| --- | --- | --- | --- | --- |
| **UniXNU 框架**（`UniXNU/UniXNU`） | 设备配置、UEFI/内核构建 CLI、payload/ADT/prelink、文档契约 | A README：`UniXNU/UniXNU@0c1bac3d51a3009dca1708b15a5198f4b43d057a`（A `board.toml` 未直接写该 pin，来自 README）；B1 `board.toml [package] unixnu="sources/UniXNU"`（本地忽略目录，不可审计）；C 通过 `./unixnu` CLI + 自带 `os-profiles/ios-16.5-20F66`；FW 快照 `f6d2ecb` | A/B1/B2/C | B1 的本地 `sources/UniXNU` 不在仓库；`devices.toml` 版本/记录状态滞后；跨快照混用会带来 API/配置变化 |
| **DarwinBoot**（`UniXNU/DarwinBoot`） | XNU loader / `DBRDISK1` / 交接 ABI | `DB@5243c68ec332a227fe3680cd5da6d5a0e127035c`（A `firmware/patches` 注释固定）；TB321FU 通过 FW 子模块 pin 使用 | A/A-UEFI/B1/B2/C（组件） | README 明确 `MH_FILESET` 不支持、excluded-range 未在硬件跑；补丁版本与 FW 必须匹配 |
| **Mu-Silicium / EDK2 / submodules** | UEFI 固件构建 | B1 `[firmware] submodules=["Common/Mu","Common/Mu_OEM_Sample","Mu_Basecore"]`；A `Common/Mu`, `Silicium-ACPI`, `OpensslPkg/.../openssl`；C `firmware/README.md` 复制 `firmware/*` 到 `uefi-nx769j` 后初始化 4 个 submodule | A/A-UEFI/B1/B2/C | B1 的 `firmware/Patches` `Mu_Basecore` 为独立 checkout；版本/许可证需单独核对 |
| **NativeMetal 上游** | 用户态 Adreno 750 NativeMetal 前端（零 Vulkan） | A 子模块 pin `db624fa171b0a414a6fd400b20a479749941d123`；B1 README 引用 PR #72/#73/#75/#76/#78/#80/#82；本次未克隆 | A/B1 | 许可证未确认；B1 本地副本已删；PR 变动频繁，需锁定 commit 与许可证 |
| **Apple Restore IPSW / OS profile** | XNU 源/系统卷/ADT profile 输入 | A/B1 `os_profile="macos-27.3-26C5035r"`（B1 `[ipsw] build="26C62"`，URL `updates.cdn-apple.com/2026FallFCS/.../UniversalMac_27.3_26C62_Restore.ipsw`）；B2 `iPad_Pro_HFR_17.7.11_21H461`；C `ios-16.5-20F66`（`os-profiles/.../profile.toml`） | A/B1/B2/C | Apple 分发许可、本机缓存；不能提交到仓库；不同 profile 的 ABI/驱动不兼容 |
| **XNU 源码 / KDK / Xcode** | 内核补丁基线、构建工具 | A README：`macos-27.3-26C5035r`；`.github/workflows/macos-kernel.yml`：`macos-26`、Xcode 26.6、Python 3.13；C `patches/xnu/series` 重基于 xnu-8796；B2 xnu-8796(?)/iOS 17.7.11 | A/B1/B2/C | TB321FU 主线当前 `macos-27.3-26C5035r`；A 的补丁名/偏移不能跨 XNU 版本 |
| **B1 16 KiB 工具链（LLVM/ldid 补丁）** | 原生 16 KiB 编译与签名（B1 专用） | `B1:toolchain/{llvm-pad.patch,ldid-pad.patch,clang-pad-wrapper,build.py,pad_rust_arm64e.cpp}`；`B1:toolchain/README.md`（本地 Linux arm64e） | B1 | 仅 B1 16 KiB 路线；与当前 TB321FU 4 KiB 工具链不兼容；许可证 BSD-2-Clause-Patent |
| **B1 其他主机工具** | ADT/GPT/镜像/恢复 | `B1:scripts/*`（`pad_adt_identity.py`、`compose_pad_dtb.py`、`install_pad_ufs.py`、`pad_sahara_recover.py`、`pad_remote_boot.py` 等） | B1 | 依赖 B1 本地 `sources/UniXNU`、`out/` 缓存与 `device.json` 绑定端口；不可直接运行 |
| **GitHub Actions / artifact / secrets** | CI 构建、Data seed、证据 | A 10 个 workflow（`macos-26` 等）；C 3 个 workflow（`data-seed.yml` run `41026291337`）；B2 4 个 workflow；B1 `package.yml` 模板（`UNIXNU_UNIQUE_CHIP_ID`） | A/B1/B2/C | 任何 `UNIXNU_UNIQUE_CHIP_ID`/设备序列号/签名 secret 不能进入 TB321FU 仓库；B1 CI 不可直接复现 |
| **主线本地外部输入** | TB321FU 备份/救砖/固件 | `backups/TB321FU-ZUXOS-1.5.10.184/`（96 原厂分区备份 + 12 GPT + `firmware_mnt` 365 + 蓝牙 66 + `vendor_firmware` 233 + `vendor_etc/acd bdata` 75 + `sensors` 109）、`backups/tb321fu-9008-base/`、`inputs/twrp-*.img`、`inputs/ci/*` | TB321FU 主线 | 仅本机/本工作区使用、已被 `.gitignore`；本报告只读引用，不复制/改动 |

---

## 12. 对主线的建议及风险清单

### 12.1 对主线的建议（只给研究结论与优先级，不触发任何写入）

> 当前主线（读取时 `HANDOFF.md` 00:45 版）已具备：UEFI live FDT 回收闭环、prelink 产物、Data seed、`vendor_boot_b` 两个变体与用户首刷授权；**尚未证明进入 XNU 早期**，且 `1209:0001/TB710FUCDC001` 等身份是复制常量。以下不改变主线门禁，只建议如何吸收参考成果。

1. **P0（最高优先）：先把“UEFI→DarwinBoot→XNU 入口→早期 checkpoint”做成 TB321FU 可追溯证据，再谈任何外设或 GPU**
   - 坚持 `stage1-gop-safe` 保守首启（`gpu-metal=0`/`dpu-scanout=0`、5 GiB 窗口、不改 GPT、`slot_a` 不动），沿用主线已授权的首刷/校验流程；此报告不建议任何未经主线确认的额外写入。
   - 用已有 A 同步的 `0002-darwinboot-lzma-kernel.patch` + `0004-darwinboot-handoff-stages.patch`，配合 `Tb321fuRamoopsDxe` 与既有阶段 checkpoint；每次启动只产出“真实观察到的阶段”，不把 `DarwinBoot.efi` 被加载、`gpu-addon=1`、prelink 通过写成 XNU 已启动。
   - 以 A 的 `docs/evidence/xnu-entry-probe.json`（`hardware_verified:false`）为反面/正面教材：新增 TB321FU 自己的证据 JSON，字段必须包含 `commit`、`kernel_sha256`、`artifact`、`source`（设备原始日志路径/哈希或“无”）、`hardware_verified`；在未得到 TB321FU 实机记录前一律 `false`。
2. **P1（首启同期）**：保持 `userdata` 整段根卷与保守内存窗口；用 TB321FU 干净 live FDT 校验 `MemoryMapLib.c`/`owned_memory_size=0x140000000` 与 `MEMORY_MAP` 的正确性，重跑“主机内存表校验脚本”（参照 A `check-tb710fu-memory-map.py`/C `check-memory-map.py` 的方法，**不引入其数值**）；ADT 的 `root/product/chosen` 属性（当前 board 只看到 product 与 `[payload.adt]`）在首启前先用主机读回核对，不要把 A 的 `Mac17,11`/UUID 抄入。
3. **P1（日志能力）**：首启日志以 `Tb321fuRamoopsDxe` + ADB pstore + 备槽 TWRP 回收为**主路径**（主线已有干跑），C1 USB CDC 仅作“实测后再用”；若要在 UEFI 阶段增加备用通道，可研究 B1 的 `PadUsbLogDxe` 机制，但**必须先实测 TB321FU 的 VID/PID/接口/端点/序列号和 UEFI USB 栈**，不得沿用 `OPD2404 UEFI Log`/`UNIXNUPADDBG001`/`0x1209:0x0001`/`0x81` 作为 TB321FU 事实。
4. **P2（显示/GPU，仅在 P0/P1 的 Gop 桌面/用户态稳定后）**：
   - 先同步/审查 A 的 `patches/native-metal/0020..0048`（当前 TB321FU 只有 `0001..0019`）与 `patches/ufs/0015/0016`，逐补丁 `diff --check`/主机测试/prelink；A 补丁无 LICENSE，**合入前需主线开发者批准并向作者确认许可**。
   - 面板/DPU 的任何数值（A `3200×2000`、B1 `3000×2120`/UBWC/7 档时序）都不能用；按 TB321FU 1600×2560 CSOT、KTZ8866+ET5907、`board.toml` 实测值自建并分阶段（60 Hz 单层→120/165 Hz→多层）；上游 NativeMetal 先锁定 commit 与许可证。
5. **P3（外设逐项启用）**：在桌面对外稳定后按主线 ROADMAP 阶段 3/4 顺序（Wi-Fi/BT→音频→传感器/电池/平台休眠→Iris33→摄像头/双 Type-C OTG），每项使用 TB321FU 自备份固件（`firmware_mnt` 365、`vendor_firmware` 233、`acdbdata` 75、`sensors` 109 文件），每项提供 boot-arg 回退与自己的证据 JSON。
6. **P4（治理与许可证）**：在主线仓库维护一份“参考来源与许可证清单”（A/A-UEFI/C 无许可仅作参考；B1/B2 BSD-2-Clause-Patent；NativeMetal 待确认；Apple/OEM 二进制不入库）；任何复制/改写前先获得许可与主线批准；不将参考仓库的 `assets/verified`/trustcache/固件/序列号进入 TB321FU。
7. **不要做的事（与主线门禁一致）**：不执行 B1 的 `install_pad_ufs.py`/`pad_remote_boot.py`/`pad_sahara_recover.py` 或 C 的 `boot.img`/FD；不套用 A 的 8 GiB 表/6 核/3200×2000/4×AW88461/70+144 GiB 分区；不在 4 KiB 主线混入 B1 的 16 KiB 配置/工具链；不以任何参考仓库 README、提交消息、CI 构建成功或 `hardware_verified:false` 的 JSON 作为 TB321FU 实机成功的证明。

### 12.2 风险清单（按严重度/可能性排序，均给触发条件、影响、缓解与证据来源）

| # | 风险 | 触发条件/证据来源 | 影响 | 缓解措施 |
| --- | --- | --- | --- | --- |
| R1 | **把作者声明/构建成功误当实机验证**（证据升级） | A：README/STATUS 声明桌面 vs `porting.toml` “unqualified”、`hardware.toml` 四个 false；B1：README v206 声明 vs `.gitignore` 忽略 `evidence/`/`out/`；C：仅有 `HOST-VERIFY` 构建；本报告 §3/§6 | 主线决策建立在未发生的启动/验收上，浪费周期或错误合入 | 强制 §3 证据等级与 `hardware_verified` 诚实字段；任何“已验证”必须有 TB321FU 自己的原始日志+哈希；没有就写“尚未证实” |
| R2 | **跨机常量/二进制混入导致首启失败或变砖**（内存表、CDC 身份、LBA/UUID、面板时序、固件/addon） | A `MemoryMapLib.c`/`CdcXnu.c`；B1 `board.toml`/`device.json`/`install_pad_ufs.py`；B2 `board.toml`；C `board.toml`；TB321FU 已复制 `tb710fu-*` 参数与 `1209:0001/TB710FUCDC001` | XNU 早期 panic/UFS 损坏/无日志/黑屏/USB 不枚举；最坏需 9008 救砖 | 只用 TB321FU `board.toml`/live FDT/备份值；§7 的“板级专有”清单逐项复查；首启 `stage1-gop-safe`、5 GiB、整段 `userdata` 写入前 SHA-256 校验；保持官方 9008 底座/TWRP |
| R3 | **整段 `userdata` 写入/首刷的不可逆数据与引导风险** | 主线 `HANDOFF` 阶段 2 方案（不拆 GPT、`tb710fu-root-partition=userdata`、`userdata` 3613096..60884986 整段写）；用户已授权但以 SHA-256 校验通过为前提 | 原 Android `userdata` 数据丢失；根卷/校验失败导致无法启动；错槽/错镜像破坏引导 | 严格保持主线门禁：先校验 `userdata-root.img` 期望 SHA、先备份、只写约定分区并保留 `slot_a`、`boot_a/unixnu` 不动；任何额外写入需重新批准；保留 9008/TWRP |
| R4 | **4 KiB XNU 与 16 KiB APFS decmpfs 的 EAUTH/SIGBUS 类兼容问题** | A README/`board.toml` 第 194–197 行（`apfs_pagein error 94`、WindowServer SIGBUS）；B2 README 的 EAUTH 80 记录（作者转录）；TB321FU 延续 A 的 4 KiB 路线 | 根卷挂载后认证失败或运行期 SIGBUS；把认证绕过成常态会掩盖问题 | 不注入 decmpfs text-fixup；保持 `sRGB`/`IOMFBCompressionSupport=0` 等 A 已总结的配置；EAUTH 由正确签名/根策略链/卷匹配解决；若失败，记录到 TB321FU 证据并回滚 |
| R5 | **CDC 身份/PHY 假设错误导致“假串口”或 USB 异常** | TB321FU `HANDOFF` 明确 `1209:0001`/`TB710FUCDC001` 未实测；A `CdcXnu.c`/`CdcHardware.h` 常量；B1 `PadUsbLogDxe` OPD 常量 | 主机绑定错误 COM/驱动、抓不到日志；SMMU/DMA/PHY 错导致控制器异常；把错误日志当证据 | 首启不依赖 CDC；CE 实测前仍用 ramoops+ADB/TWRP；实测描述符后再改代码并主机测试；`capture_cdc.ps1`/`.inf` 必须按 TB321FU 值更新 |
| R6 | **参考仓库文档/版本漂移导致采用过期或错误方案** | A 内部状态矛盾（`porting.toml`/`hardware.toml`/`firmware/README.md` vs README/STATUS）；B1 v206/v415/v425–v469 口径不一致、HEAD 删除 `drivers/PadNativeMetal`；C README vs AGENTS、缺失 `scripts/dual_sys/`；FW `devices.toml` 引用旧 revision | 按错误文档找源码/参数/验收标准；把旧功能当 HEAD 能力 | 所有引用固定到 §2.1 commit；以源码/`git ls-files` 为准；不引用被忽略或不存在路径；使用前重新 `git log` 与 diff 复核 |
| R7 | **许可证/合规风险**（无 LICENSE 的 A/A-UEFI/C 代码、NativeMetal、Apple/OEM 二进制） | A/C/A-UEFI 仓库根无 LICENSE；`B1/B2` BSD-2-Clause-Patent；`NativeMetal` 许可证未确认；`A:assets/verified` 含 `AGXMetalA750.bundle`；B2/C `proprietary-files.txt` | 无法合法分发/被迫下线；误提交专有二进制到主线 | 合入前取得许可/保留 BSD 声明；NativeMetal 锁 commit+许可；Apple/OEM 资产不入库（只存本机 `backups/`，`.gitignore` 覆盖）；按 §12.3 清单走批准 |
| R8 | **16 KiB 页迁移带来的系统性回归**（B1 路线） | `B1:board.toml`、`opd2404-native-16k.patch`、`toolchain/*`（均只对 B1 验证/声明） | 与 TB321FU 4 KiB 主线不兼容，影响全部补丁/签名/用户态，返工巨大 | 当前明确不做；仅在 4 KiB macOS 桌面稳定后单独立项（B-19），不混入首批补丁 |
| R9 | **恢复/槽位/Sahara/EDL 地址假设错误**（参考恢复脚本不可盲跑） | A `Tb710fuRamoopsDxe` `0xAC300000` / A-UEFI `0x01FD9000`；B1 `md_UEFI_LOG.BIN 0x81ce4000+0x10000` / `--restore`；TB321FU `ramoops@0xA2000000`、`tlmm 58/29` 等自有；主线明确 `capture_ramoops_recovery_b.sh` 仅干跑 | 错地址/错分区操作会破坏引导或覆盖内存；错误恢复策略延误故障定位 | 只用 TB321FU 实测地址/分区；任何切槽/恢复写入先获得批准并备份；优先主线现有 TWRP/9008 底座与 pstore 路径；参考脚本仅作设计参考 |
| R10 | **GPU/DPU/外设直接套用他板固件/OPP/拓扑引发硬件级故障** | A `Tb710fuA750/*Source.h`、`assets/verified`、`SY7758/NT36532/4×AW88461`；B1 `PadDpu*.inc`/`PadA750*.inc`/6×AW88261/3000×2120/UBWC；TB321FU 备份已有 `gen70900_zap.mbn`、`vpu33_4v.mbn`、`aw882xx_acf.bin` 等自有固件 | GPU fault/超时、面板不亮/花屏、音频功放异常、Wi-Fi/BT 不工作甚至控制器挂死 | 逐项按 §9 方法用 TB321FU 自有固件/DTS/实测重配；启用前主机校验、启用时逐项 boot-arg 可回退、每次记录 `gpu_fault_reset`/日志；不抄他机 addon/信任缓存 |
| R11 | **信息不完整：B1 证据未入库、A 设备记录为 QR/转录、TB321FU 多个硬件事项未实测** | §3/§6/§13；TB321FU `HANDOFF` 的 CDC/DPU/12 GiB 窗口/面板等未证实项 | 可能高估某方案成熟度或漏掉需要的本地测量；在证据不足时做出过度承诺 | 将未证实项显式列为 §13；每条重要判断注明证据等级与原始来源；需要时先做主机/只读验证，再申请设备授权；不把“作者说”变“已确认” |
| R12 | **主线并行更新/交接不同步导致报告与现状偏离** | 仅在本报告写作期间主线 `HANDOFF.md`/`ROADMAP.md`/`scripts/` 等仍在更新；TB321FU 板级资产/阶段门禁可能推进 | 报告中的 TB321FU 现状/门禁描述过时，误用已失效参数 | 所有 TB321FU 决策以主线最新 `HANDOFF.md`/`docs/XNU_EARLY_TEST_PLAN.md` 为准；本报告 §2.4/§12 的 TB321FU 状态注明“读取时（00:45 版）”并在合并前刷新；第三线程不直接改主线文件 |

### 12.3 需主线开发者批准后才能进入实际移植的内容

> 以下均属“参考→TB321FU 实际采用/写入/合入”动作，本线程不执行、也不建议绕过主线门禁。批准确认至少包括：许可证/来源、用户授权、备份/回滚可用、主机验证通过、证据记录字段完整。

| 需批准事项 | 具体范围（参考对象） | 为什么需要批准 | 建议批准前最低条件 |
| --- | --- | --- | --- |
| **P1. 从 A/A-UEFI 复制或改写代码/补丁/脚本到 TB321FU 主线** | `A:patches/xnu/core` 差异同步（0011/0019/0021）、A `ufs/0015/0016`、A `native-metal/0020..0048`、A `package/Tb710fuA750`/UEFI 片段、A `scripts/check_*`；A-UEFI 的菜单/驱动 | A/A-UEFI **无 LICENSE**；改写还涉及板级常量替换/回归 | 作者许可/合规确认；逐补丁 diff 与 `git apply --check`；主线主机测试 + prelink；明确来源/commit/许可证记录 |
| **P2. 在 TB321FU 上采用 B1 的代码/工具链/脚本** | `PadInitrdDxe`/`UNXNFAT1` 机制改写、`PadUsbLogDxe` 备用日志改写、16 KiB 工具链（未来）、`gpu-acceptance-criteria` 方法、`pad_adt_identity/compose_pad_dtb` 思路 | 需 BSD-2-Clause-Patent 声明；设备/固件/端点/配置均为 OPD 专用；16 KiB 与当前 4 KiB 不兼容 | 保留 LICENSE/SPDX；替换 TB321FU 身份/端点/UUID/GPT；主机验证通过；16 KiB 单独立项批准 |
| **P3. 在 TB321FU 上采用 B2 的代码/路线** | `make-caihong-adt.py`/`build-userdata-gpt.py`/`pack-hfs-userdata.py` 思路，或 iOS 17/HFS+ 方案 | 归档状态存疑，路线（iOS 17.7.11/HFS+）与 TB321FU macOS 27.3/APFS 不匹配；需 BSD-2-Clause-Patent | 仅方法参考；若采用文件需保留许可、固定 commit、明确非 TB321FU 验证；HFS+ 路线需独立立项与设备验证 |
| **P4. 在 TB321FU 上采用 C 的代码/工具/配置** | `docs/HOST-VERIFY` 模板、`check-memory-map.py`/`extract-root-volume-uuid.py`/`scan-prelink-storage.py` 思路、`dts/nx769j.dts` 或 `patches/xnu/series` | C **无 LICENSE**；目标为 iOS 16.5/iPhone X，未上机，boot/FD 不可复用 | 作者许可；只取方法/主机脚本思想；不采用其 boot.img/FD/ADT/设备树/身份值 |
| **P5. 使用上游 NativeMetal 用户态代码或任何 GPU addon** | `UniXNU/NativeMetal`（A pin `db624fa1…`；B1 PR #82） | 许可证未确认；需与 TB321FU A750 固件/OPP/面板适配；B1 本地副本已删 | 锁定 commit、确认许可证；主机/交叉构建通过；TB321FU 自有 addon打包与签名；首启保持 `gpu-metal=0`，后续获批逐项启用 |
| **P6. 任何 TB321FU 实机写入/刷机/切槽/恢复/抓 CDC** | 阶段 2 首刷（已获用户原则授权，但需完成 SHA-256 校验等门禁）、后续 `fastboot flash`/`--set-active`/EDL/TWRP 槽恢复、CDC 抓包 | 涉及不可逆分区/引导风险；属于主线与用户决策；第三线程禁止执行 | 以主线 `HANDOFF.md`/`RECOVERY.md` 门禁完成为准：`userdata-root.img` 17,466,130,432 B 与 SHA `221d18c7…ccc7a` 核对通过、原厂备份/9008 底座有效、`slot_a` 不动、记录哈希；任何超出原计划的写入重新取得用户同意 |
| **P7. 采用 16 KiB 页迁移** | B1 `[arch] page_size=16384`、`opd2404-native-16k.patch`、工具链补丁 | 全面改变内核 ABI/页表/签名/用户态；影响主线所有补丁与 CI | 待 4 KiB 桌面稳定后独立设计/评审；完整回归 + 单独里程碑批准，不与 4 KiB 主线混合 |
| **P8. 向 TB321FU 仓库提交任何参考仓库的二进制/固件/标识/secret** | Apple IPSW/KDK/XNU、AGXMetalA750.bundle、A/B/C 的 `proprietary-files.txt`、vendor DXE/GPU/音频/触控/传感器固件、任何设备序列号/UUID/`--unique-chip-id` | 版权/OEM 许可与仓库安全规则（AGENTS.md 铁律 4）；可能泄露设备唯一标识 | 默认不提交；仅保留本机 `backups/`（已 `.gitignore`）并按主线安全规范；确需入库的脚本/配置先脱敏与审批 |

---

## 13. 未能确认事项和后续需补充的证据

> 以下均为**尚未证实**。每条注明为什么现在不能确认、需要什么证据、在什么边界内获取（主机/只读优先；涉及 TB321FU 写入/设备操作一律等待主线授权）。

| # | 未能确认/待补证据事项 | 为什么不能确认（当前快照证据缺口） | 后续需补的证据 | 建议获取方式/边界 |
| --- | --- | --- | --- | --- |
| 1 | **A 真实设备状态**：launchd/WindowServer/桌面、40+ 外设、长稳表现是否与 README/STATUS 一致 | `docs/evidence` 147 JSON 中 0 个 `hardware_verified:true`；设备类条目多为用户 QR/屏幕转录，若干注明 raw log/哈希未提供；`porting.toml`/`hardware.toml` 的“未资格化”口径未解释；本线程未上 A 设备 | 具有 `run_id`+`commit`+内核/产物哈希+原始串口/截图的设备原始日志；`hardware_verified` 由作者确认并可核对；launchd/WindowServer 运行与重启复现记录 | 向 A 作者索取带哈希的设备日志/发布 artifact；在 TB321FU 独立复现前只按 D1–D3†/声明引用；不得用单条 probe JSON 或 README 作桌面证明 |
| 2 | **A-UEFI 的“已实机验证”各项**（显示、电池、触控、背光、SPMI 按键、UFS SID `0x60`/WLUN `0xD0`、CDC、EDL、切槽） | 仅 README 表格声明与 `SILICIUM_UEFI.fd` 产物前缀哈希；仓库无逐项原始日志/截图哈希；非 TB321FU | 每项设备命令/串口日志/截图及哈希；FD 完整 SHA-256 与构建复现记录 | 向 A-UEFI 作者索取；仅作设计参考；TB321FU 不复用其数值/固件 |
| 3 | **B1 的所有设备级汇总**（v206/v425–v469 的桌面/游戏/GPU/直连 UFS/双系统/接收/音频/Wi-Fi/BT/相机/OTG/SIM 等） | `.gitignore` 忽略 `evidence/`/`out/`/`sources/` 等；`git ls-files` 无证据；`package.yml` 仍为模板；版本号口径不一致（v206 vs v425–v469）；HEAD 删除本地 NativeMetal | 带哈希的设备原始串口/截图/性能记录；可复现的打包/构建命令与 artifact 哈希；对应版本/commit 的完整配对 | 向 B1 作者索取日志/artifact；未获得前只采纳其方法论/代码结构，所有设备结论写“作者声明，尚未证实”；不运行其写盘脚本 |
| 4 | **B1 的 `drivers/PadNativeMetal` 迁移后上游 `UniXNU/NativeMetal` 许可证/pin/可用性** | 本次未克隆 NativeMetal；A 子模块 pin `db624fa1…`，B1 引用 PR #72/#73/#75/#76/#78/#80/#82 但未给出固定集成 commit；许可证未确认 | NativeMetal 仓库 LICENSE、固定 commit、构建指令与与 TB321FU A750 的兼容性清单 | 单独只读克隆/核对许可证与 commit；确认前不把其代码/addon 引入 TB321FU |
| 5 | **B1 `package.yml` 不能复现设备镜像** | 仍含 `REPLACE/uefi-example` 占位与 `UNIXNU_UNIQUE_CHIP_ID` secret；只有 `porting-record.yml` | 作者真实的构建命令/CI 记录、artifact 哈希与设备验收配对 | 向作者确认或按 `scripts/package.sh` 自建但需适配 TB321FU；本报告不假设其可复现 |
| 6 | **B2 的归档状态与真实设备日志** | README 称 2026-10-29 已归档，但 GitHub API `archived:false`；屏幕转录无原始文件/哈希；“kernel log 上屏”无原始截图哈希；launchd 失败后无进一步修复/后续提交 | 原始串口/屏幕截图文件与哈希；仓库真实归档状态；`vm_shared_region_start_address()` 失败的后续处理记录 | 将 B2 作为“历史里程碑参考”；其结论标 D3†，不标 D4/D5；向作者/API 复核状态 |
| 7 | **B2 HFS+ 根镜像能否在设备挂载并越过共享缓存失败** | README 明写 HFS+ 根镜像“镜像已就绪、结构已校验，待上机”；无后续记录 | 上机日志、`bsd_init`/launchd/共享缓存结果与哈希；失败后的修复 | 仅作为未来备选路线记录；TB321FU 当前不采用；需独立立项与设备验证 |
| 8 | **C 的任何启动行为**（UEFI、XNU、Data seed 挂载、存储/显示） | `README.md` 明示 “not attempted/no device verification”；`docs/HOST-VERIFY` 标注 “build, not a boot”；prelink 四 flags false；FD 非确定；`header_version=0` 与设备 v4 冲突；`scripts/dual_sys/` 缺失 | 设备启动/UEFI 日志/串口/`hardware_verified` 记录；可复现 FD 构建；v4 header 支持；缺失脚本 | 只采纳 H 级方法与主机校验思路；不采用其镜像/配置/身份；若未来参考需先补齐 determinism/v4 验证器 |
| 9 | **B1/B2 的 BSD-2-Clause-Patent 之外的第三方/专有文件边界** | B1 的 `sources/UniXNU`、`evidence/out`、固件/原厂资源未在仓库；B2 `proprietary-files.txt` 列 Novatek 等固件；具体文件与许可未逐一核对 | 逐文件来源/许可证清单；确认哪些属于 OS 供应商/专有固件；保留版权声明 | 在使用前做逐文件许可审计；不把专有文件纳入 TB321FU 仓库；优先用 TB321FU 自备份 |
| 10 | **TB321FU 12 GiB 的干净 live FDT 与最终内存表** | 已读到 `LIVEFDT x0=0xB73BF000 totalsize=102369` 与 `/memory/reg`，但日志存在少量位翻转；“完整 12 GiB 可用窗口”尚未由干净 FDT 确认；当前保守 `0x140000000` | 无位翻转/多次一致的 FDT dump（含 `/memory/reg`、`/reserved-memory`、`/memory/ddr_device_type` 等）；由它生成并主机校验的 MemoryMapLib/owned window；若扩窗需内存压测 | 加强现有 ramoops 回收/重复读校验；用主线主机校验脚本离线核对；扩窗须单独门禁与用户授权；不要用 A 的 35 个 reserved/8 GiB 或 B1 的 16 GiB 值替代 |
| 11 | **TB321FU ADT 身份/根卷匹配**（`model`/`compatible`/product/chosen/`unique_chip_id`、根卷 UUID） | 当前 `port/tb321fu/board.toml` 只列 `[payload.adt]` 的 chip_id/owned window/outside_reserved、`[adt.product.*]`，未见完整 `[adt.root.string]`/`[adt.chosen.string]`；`kernel.macho.adt` 17,308 B 未在设备验证；沿用 A 的 `tb710fu-*` 参数；无 TB321FU 的 XNU 早期证据 | 从 TB321FU IPSW/备份实测的 APFS 根卷 UUID、SoC 序列号 `2824938239`、ADT 生成的 root/product/chosen 内容；首启后平台专家/根卷匹配日志 | 先在主机读回 `kernel.macho.adt`/`boot_args` 核对 ADT 字段；参考 A/B1/B2 的 schema 但用 TB321FU 值；首启后记录真实匹配/失败日志并标 `hardware_verified` |
| 12 | **TB321FU C1 USB CDC 真实身份/端点/PHY/mux** | 主线 HANDOFF 明确 `capture_cdc.ps1` 与 `usb_cdc_1209_0001.inf` 按 `1209:0001` 编写但**未实测**；Windows 仅见 `QDLoader 9008 COM10` 与蓝牙 COM3/4；A 的 DWC3/PHY/SID/序列号是 TB710FU 常量；TB321FU 是单控制器双 Type-C | C1 口的 USB 设备描述符（VID/PID、接口类、端点、序列号/product）、DWC3/SMMU/eUSB2/Type-C mux 实测寄存器/设备树确认、CDC 枚举与正常收发的原始日志 | 只在该口安全热启/首启窗口做只读抓包（主机侧 USB 枚举与抓包）；据此改 TB321FU 驱动常量与 `.inf`；在此之前日志主路径仍是 ramoops+TWRP，不把 CDC 作为成功前提 |
| 13 | **TB321FU 的 DarwinBoot/LZMA/窗口与首个 XNU 早期 checkpoint** | 主线尚未证明进入 XNU 早期（UEFI 日志只到菜单/exit，`kernel.macho/boot_args/mach_kernel/UNXNFAT1/kprintf/panic` 0 命中；DarwinBoot 仅驱动加载记录）；首启尚未执行（以 00:45 版 HANDOFF 为准）；DarwinBoot 补丁自注仅 host-reviewed | 首启（已授权且校验通过前提）后的 DarwinBoot/阶段 marker/XNU 入口 checkpoint 原始日志与哈希；`hardware_verified` 字段；失败时可直接回退/回收的日志 | 严格按主线 `XNU_EARLY_TEST_PLAN`/门禁执行；首启只用 `stage1-gop-safe`；任何成功/失败均记录原始日志并写进 TB321FU 证据 JSON；不把 A 的设备记录当 TB321FU 结果 |
| 14 | **TB321FU 面板/DPU/GPU 数值与固件兼容性** | TB321FU 面板为 1600×2560 CSOT `NT36523N`（DSC）；背光 KTZ8866+ET5907；`gpu-metal=1`/`dpu-scanout=2` 仅是参数；软件侧 A/B1 的时序、UBWC、OPP、addon 均非 TB321FU；本机 GPU 固件在 `backups/` 但未设备验证 | 从 TB321FU DTS/原厂面板驱动/实机读回得到的面板时序、DPU 映射、UBWC bank/stride；GPU 固件/OPP 加载与 fault 统计；NativeMetal 在 TB321FU 的验收（FPS/GPU ms/时间线/温度） | P0/P1 稳定后按 §9 的 B-10–B-12 逐项主机校验+设备验收；每次可回退 `gpu-metal=0`；不抄 A/B1 的表/addon |
| 15 | **TB321FU 其他外设与恢复路径**（双 Type-C mux/OTG、2×AW882xx+WCD9395、WCN7850 引脚/固件、传感器 pack、Iris33、摄像头型号、平台休眠、备槽 TWRP 回收、Sahara/EDL 地址） | 主线 HANDOFF 明确这些为阶段 3/4 未验证项；参考项目仅在各自板上验证/声明；TB321FU 除备份/干跑外无设备结果；摄像头型号等尚未核对 | 每项 `boot-arg` 开关、TB321FU 自有固件/DTS 配置、主机校验记录、实机原始日志与 `hardware_verified` 证据 JSON；备槽回收的实际执行记录（需授权） | 每项按阶段门禁独立立项验证；先只读主机/DTS 核对与已验证备份；不直接套他机配置；所有写入/恢复路径沿用主线批准流程 |
| 16 | **B1 的 `evidence/`/`out/` 未跟踪内容的真实日志** | `.gitignore` 明确排除；仓库仅有声明/文档；本线程未接触其本地环境 | 带 SHA-256 的原始日志/截图/性能记录 artifact 或公开链接 | 向作者索取；若无法提供，永久标注“作者声明，尚未证实”，不外推为参考技术已通过 |
| 17 | **下载/授权新数据后的参考仓库状态变化** | 本报告固定在 2026-12-22 快照；A/B1/B2/C 之后可能有新提交；FW `devices.toml` 也可能更新；本线程不持续拉取 | 新 commit 的 diff、CI/证据与许可证变化 | 合并前重新 `git fetch` 并核对当前 HEAD 与证据；以主线最新文件为准；本报告是快照结论，不替代持续跟踪 |

---

## 附录：研究方法与可复现只读命令

1. **快照/克隆来源**：在工作区 `upstream/`（被 `.gitignore` 忽略）存在 `UniXNU-tb710fu@58abced`、`unixnu-tb710uefi@b6523b4`、`UniXNU-caihong@d573282`（B1）、`UniXNU-NX769J@2a265af`、`UniXNU@f6d2ecb`、`armada-tb321fu`、`onepluspad-2pro-macos`、`tb321fu-linux`；B2 另位于只读临时克隆 `/tmp/refstudy/UniXNU-caihong-axiang@1e3d718`（Windows 路径 `C:/Users/k/AppData/Local/Temp/refstudy/UniXNU-caihong-axiang`）；DB 位于临时只读副本 `/tmp/refstudy/DarwinBoot@5243c68`。**未修改任何 TB321FU 主线代码、`HANDOFF.md`、`docs/ROADMAP.md`、`docs/RECOVERY.md`、任何设备分区或固件；未执行 `adb`/`fastboot`/刷机/分区读写；未连接 TB321FU 实机。** 本报告文件为 `docs/REFERENCE_PROJECT_COMPARISON.md`。

2. **只读复核命令（Git Bash + `git -c safe.directory='*'`）**：

```bash
# 版本与状态
for d in UniXNU-tb710fu unixnu-tb710uefi UniXNU-caihong UniXNU-NX769J; do
  git -c safe.directory='*' -C upstream/$d log -1 --format='%H | %ci | %s'
done
git -c safe.directory='*' -C /tmp/refstudy/UniXNU-caihong-axiang log -1 --format='%H | %ci | %s'
git -c safe.directory='*' -C upstream/UniXNU-caihong show --stat --oneline HEAD | tail -15
git -c safe.directory='*' -C upstream/UniXNU-caihong ls-files | wc -l
ls upstream/*/LICENSE* 2>&1; ls /tmp/refstudy/UniXNU-caihong-axiang/LICENSE /tmp/refstudy/DarwinBoot/DarwinBootPkg/Driver/*.c 2>/dev/null | head
# 证据字段统计（A）
cd upstream/UniXNU-tb710fu && python3 - <<'EOF'
import json,glob
files=sorted(glob.glob('docs/evidence/*.json')); t=[]; f=[]; o=0
for p in files:
    d=json.load(open(p,encoding='utf-8-sig'))
    v=d.get('hardware_verified')
    if v is True: t.append(p)
    elif v is False: f.append(p)
    else: o+=1
print(len(files), len(t), len(f), o)
EOF
# 关键配置/差异
cat upstream/UniXNU-tb710fu/board.toml
cat upstream/UniXNU-caihong/board.toml
cat upstream/UniXNU-NX769J/board.toml
cat port/tb321fu/board.toml
git -c safe.directory='*' -C upstream/UniXNU-tb710fu grep -n '0x1209' -- package/Tb710fuUsbCdc
for f in 0001-simplefb-validate-region-and-propagate-gop-errors.patch 0002-darwinboot-lzma-kernel.patch 0003-unixnu-menu-tools.patch 0004-darwinboot-handoff-stages.patch 0005-unixnu-skip-second-menu.patch; do
  cmp -s port/tb321fu/firmware/patches/$f upstream/UniXNU-tb710fu/firmware/patches/$f && echo SAME $f || echo DIFF $f
done
```

3. **证据口径与免责声明**：本报告所有“D1–D5”结论均指 §3 矩阵中带 `†` 的作者记录/声明，**未经本团队在任一参考设备或 TB321FU 上独立复现**；本报告不构成任何写入、刷机、升级或设备操作授权。涉及 TB321FU 的后续采用必须遵循主线 `AGENTS.md`、`HANDOFF.md`、`docs/RECOVERY.md`、`docs/XNU_EARLY_TEST_PLAN.md` 的备份/授权/零写入/分阶段门禁，并按 §12.3 取得主线开发者批准。  
4. **修订提示**：若在合入前重新读取，请依次刷新 §2.1 快照 commit、§2.4 TB321FU 当前状态、§6 TB321FU 证据、§9/§12/§13 的未证实项，并保留本文档的 13 节结构与证据等级字段。

