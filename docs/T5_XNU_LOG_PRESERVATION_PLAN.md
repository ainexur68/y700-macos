# T5 — XNU 日志保全方案（只读设计）

> **状态**：PASS（只读设计/证据核验；无设备操作、无代码改动）。
> **任务范围**：`docs/AGENT_EXECUTION_PLAN.md` §3 T5。
> **基线**：起始 HEAD `e0d05e2a89ebecd34ac8f8e8d78ab3c44c4e0e78`。
> **后续更新**：2026-12-22 补充评估见 [docs/T5_XNU_LOG_SINK_EVALUATION.md](T5_XNU_LOG_SINK_EVALUATION.md)：确认 TB321FU prelink 已消费 `darwinboot-memory-excluded`，但当前 5 GiB 窗口预计位于高 bank（约 `0x8C0004000..0xA00004000`），`0xA2000000` 在 span 下约 32.47 GiB，需显式映射；XNU 首次 `kprintf` 在 `arm_vm_init` 返回后。本报告结论仍 BLOCKED。
>
> **结论先行**：**当前不具备可证明 XNU entry / XNU early-init 的完整日志通道。** 现有已验证的 `0xA2000000` ramoops 只能由 UEFI 侧写入，进入 XNU 后没有已知写入者；CDC 仅为未在 TB321FU 实测的候选并行通道，且其 worker 在 `bsd_init` 才启动。不得用“ADB 最终上线”推断日志完整，也不得据此升级任何证据等级。

## 1. 已核实的 ramoops / 日志区域事实

| 区域 | 地址范围 / 大小 | 归属与 UEFI 映射 | 写入者 / 读取者 | 证据等级 |
|---|---|---|---|---|
| Linux ramoops console/pmsg | `0xA2000000` 起 `0x00400000`（4 MiB）；实际串口环形写使用 `0xA2000000+12` 起、容量 `0x200000-12`（2 MiB−12） | ABL DT[6] `ramoops@0xa2000000`（live FDT 行 807：`0xA2000000 + 0x00400000`）；`MemoryMapLib.c:29` 标 `Ramoops_Linux` = `Reserv` / `UNCACHED_UNBUFFERED_XN` | **写**：BootShim `_Start` 写 `DBGC` 头 + `BOOTSHIM_TOSFD\n`（`port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch:42-70`）；UEFI `FrameBufferSerialPortLib::SerialPortWrite` 每次串口字节追加到 `RamoopsAppend`（同 patch:206-343，含 `DEBUG`、`Print`、`SerialIo` 输出）。**读**：Android Linux `/sys/fs/pstore/console-ramoops-0`（`scripts/capture_pstore_after_boot.sh` 通过 ADB `exec-out cat` 读取） | 写入路径：S0/S1；UEFI 阶段设备日志：S2 证据（probe/hold raw）；未证明对 XNU 阶段有效 |
| UEFI 保留区（旧 QR 快照目标） | `0xAC300000..0xAC3FFFFF`（1 MiB）；driver 快照 `0xAC340000..0xAC37FFFF`（256 KiB） | `MemoryMapLib.c:48` `Ramoops_Reserved` = `Reserv` / `WRITE_BACK_XN` | `Tb321fuRamoopsDxe` 在 **DXE 驱动入口**（`Tb321fuRamoopsDxe.c:693-746`，早于 BDS/payload）一次性 `CopyMem` 到 `mSnapshot`；随后只在 UniXNU Tools 菜单通过 QR 插件 `SendLog` 导出（`Tb321fuRamoopsDxe.c:360-476`） | 源码存在（S0）；live FDT 未显示 `0xAC340000` 对应 ramoops 节点；**无写入者/内容/设备成功证据**；不覆盖 `0xA2000000`，也不包含驱动入口之后的 DarwinBoot/XNU 日志 |
| XNU CDC 日志环 | 不是固定内存保留区；XNU `__DATA` 内静态 64 KiB（`CdcKernelTap.c:6-15`） | 由 XNU patch `0005-tb710fu-cdc-kernel-log-tap.patch` 挂接 console/kprintf；XNU patch `0007-tb710fu-cdc-start.patch` 在 `bsd_init`（`bsd_init.c` 里 vfsinit 之前）调用 `tb710fu_cdc_start()` | 写入者：XNU console/kprintf tap；传输：DWC3 USB CDC（`CdcXnu.c`，候选 VID `0x1209`/PID `0x0001`，serial `TB710FUCDC001`）；主机：`scripts/capture_cdc.ps1` | 当前 prelink 报告 `usb_cdc_transport_linked=true`、`live_log_linked=false`（`inputs/ci/prelink-50815881824/build-result.json`）；**TB321FU 枚举/硬件/端点均未验证**（HANDOFF、XNU_EARLY_TEST_PLAN §2） |
| Android dropbox last kmsg | 无固定物理区（Android 侧日志） | Linux `SYSTEM_LAST_KMSG` | 仅 Android 内核 | 文档明确不含 `LIVEFDT`/`DarwinBoot` 可读行；**不是本方案通道** |
| recovery_b TWRP 离线读取 | `console-ramoops-0` 等 pstore 节点 | 需要把 TWRP 写入 `recovery_b` 并位于 slot b | `scripts/capture_ramoops_recovery_b.sh --apply` | **当前禁止**（任何分区写入需单独授权）；不能作为当前测试方案 |

**关于 `capture_pstore_after_boot.sh` 的 65 B 判据**：`logs/baseline-reboot-pstore.raw`、`logs/stage2b-embed2-pstore-20261222.raw` 的 65 B 内容是 `cat: /sys/fs/pstore/console-ramoops-0: No such file or directory\n`，说明节点在采集时**已不存在**（不是“空 ramoops”）。T1 脚本按 `>65 B` 拒绝该状态是正确的 fail closed 行为。

**关于已捕获 raw 的形态（实测，非推测）**：

- `logs/stage2c-probe-pstore-20261222T062615Z.raw`：81,393 B，SHA-256 `17a23d35…c758`；
- `logs/stage2c-hold-pstore-20261222T063042Z.raw`：76,800 B，SHA-256 `bab384a1…cf72`；
- 两份 raw 均存在 ASCII 位误码；日志在文件中呈环形顺序，`BOOTSHIM_TOSFD` 标记位于非 0 偏移（hold 在 11,264，probe 在 15,857），文件内先后不是单调的启动时间顺序；`UNIXNU:`、`UNIXNURAMDISK:` 等 UEFI 日志可辨（逐字引用需考虑误码）。因此分析脚本必须按环形/上下文读取并保留原始文件，不得把 raw 当作干净逐字文本。
- 代码侧写入容量为 2 MiB−12，但 Android pstore 暴露的单次文件只有约 75–80 KiB 且带旋转；Android pstore/旧缓冲区抽取的精确语义（为何小于环容量、为何 `BOOTSHIM_TOSFD` 不在文件开头）尚未确认，列为未验证项。

## 2. 日志时序图（当前实现）

```text
时间轴        阶段 / 事件                         0xA2000000 ramoops 写入者         XNU/CDC 通道
──────────────────────────────────────────────────────────────────────────────────────────────
t0  Android 运行 / 测试前
    脚本核对 serial、slot=_a、boot_completed=1     （尚未写入本轮日志）
    adb reboot bootloader → fastboot boot
t1  BootShim _Start
    初始化 DBGC 头；写 "BOOTSHIM_TOSFD\n"           BootShim 直接写 0xA2000000      无
t2  UEFI FD 解压 / DXE 启动
    DebugLib / Print / UniXNULog 输出               FrameBufferSerialPortLib 追加   无
    Tb321fuRamoopsDxe 入口快照 0xAC340000（不写 0xA2000000）                       （仅快照旧区，未证内容）
t3  UniXNURamDiskDxe / FAT / UniXNU 菜单
    UNIXNU: config/menu/boot entry 日志             持续追加；超过环容量则回绕        无
t4  UniXNU → DarwinBoot Boot()
    DARWINBOOT: 校验/解压/布局 marker（Print/DEBUG） 持续追加                        无
    （若 boot refused：回 UniXNU 菜单并记录返回）
t5  ExitBootServices 成功
    DarwinEnter（无 Print/DEBUG；0004 关闭色条）    停止（Boot Services 结束）       无
    br x1 到内核入口                                 保留已有最后一段                 未知
t6  XNU entry / early init
    XNU 是否输出、输出到哪里？                       无已知写入者                      CDC 未启动（worker 在 bsd_init）
    （serial=3/debug=0x14e 等参数未证实有可回收通道）                                  CDC ring 仅编译链接，硬件未验证
t7  结果分支
    A. XNU panic/复位 → Android 启动                 Android pstore 读取旧 console      panic CDC drain 受 debug=0x14e/硬件制约
       脚本在 adb online 第一次轮询 cat pstore       （node 短窗口存在；随后可能消失）  （未验证）
    B. XNU 挂死（无 ADB）
       需人工强制重启 → Android                      是否保留 0xA2000000 未验证        无通道
    C. XNU 运行/进入后续阶段但无 XNU 日志通道         仅保留 DarwinBoot 之前日志        无可复核 XNU marker
```

**关键结论**：时序上 **t5 之后 `0xA2000000` 没有任何新的写入者**。因此无论 t6 是否成功，ramoops 能提供的最后内容最多是 DarwinBoot `ExitBootServices` 之前的日志；它不能产生 XNU entry / early-init 标记。若 t6 中 XNU 以任何方式覆盖或清零该区域（取决于 XNU 对内存窗口/保留区的实际映射，尚未验证），连 t4 的日志也可能丢失。

## 3. 通道优先级与覆盖矩阵

| 优先级 | 通道 | 主机侧采集方式 | 可覆盖阶段 | 已验证程度 | 依赖 / 限制 | 结论 |
|---|---|---|---|---|---|---|
| 主通道（仅到 DarwinBoot 交接前） | UEFI ramoops `0xA2000000` → Android `/sys/fs/pstore/console-ramoops-0` + 快速 ADB 回收 | `scripts/capture_pstore_after_boot.sh`（T1 已加固；同 serial、slot 核验、唯一 run ID、0.2 s ADB 上线轮询、拒绝 ≤65 B） | BootShim / UEFI / UniXNU / DarwinBoot 的 `Print`+`DEBUG` 标记（至 `inputs validated; exiting boot services` / `hand-off to the kernel`） | **UEFI 阶段 S2**（stage2c probe/hold 实测捕获）；**XNU 阶段未验证** | 仅 UEFI 写入；pstore 节点窗口短（ADB 上线后立即读取，已有一次中断错过、需重跑的记录）；raw 有位误码与环形旋转；无 XNU 写入；XNU 若覆盖则丢失 | 保留为主通道，但**只能作为 DarwinBoot 前阶段的证据通道**，不能独立满足 XNU entry/early 验收 |
| 并行候选 | XNU USB CDC（DWC3，候选 `1209:0001` / `TB710FUCDC001`） | `scripts/capture_cdc.ps1 -ListOnly` / 指定 `-Port`；实时串口日志 | 若硬件可用且 worker 启动：可输出 console/kprintf tap（64 KiB drop-oldest）；worker 到 `bsd_init` 才启动；`debug=0x14e` 的 panic 路径在源码注释中指出可能先被 PSCI 复位，CDC 环不能及时 drain | **仅源码/prelink 链接级**：TB321FU 上 VID/PID/接口/端点/序列号、DWC3/PMIC clocks/PHY/SMMU 预检、实际枚举均未实测 | 不能作为进入 XNU 的先决条件或唯一通道；不得把参考 `1209:0001`/`TB710FUCDC001` 写入验收条件；早期 hang/panic 前 worker 未运行则无输出；只有启动到 `bsd_init` 且硬件工作才可能回放早期 ring | 候选并行通道；在 TB321FU 只读枚举验证前，不纳入验收条件、不依赖 |
| 辅助（人工） | 屏幕/面板照片、早期诊断输出 | 人工拍照/转录 | 仅可见画面（UEFI 文本/可能的早期诊断画面）；0004 已取消交接色条 | 无机器可读证据链；XNU 早期画面未验证 | 受显示/显卡初始化与拍摄条件影响；不能作为唯一证据，不能替代原始日志 | 仅作旁证；不计入自动回收能力 |
| 不适用 | `Tb321fuRamoopsDxe` OneSend QR（`0xAC340000` 快照） | UniXNU Tools 菜单人工 QR 扫描 | 仅 DXE 入口前的 256 KiB 快照；无写入者/内容证据 | S0；live FDT 未见该地址 ramoops 节点 | DXE 入口之后（含 DarwinBoot/XNU）不再更新；交接后无 UniXNU 菜单；不是 XNU 日志通道 | 不用于 T5/T7 日志回收 |
| 不适用 | Android `SYSTEM_LAST_KMSG` dropbox | `dumpsys dropbox` | 仅 Android 内核 | 文档与本次检索显示不含 `LIVEFDT`/`DarwinBoot` 行 | 无 UEFI ramoops 内容 | 不采用 |
| 禁止 | `recovery_b` TWRP 离线读取 | `capture_ramoops_recovery_b.sh --apply` | 理论上可读 pstore 节点 | 未实机执行（仅干跑） | 需要写入 `recovery_b`（当前禁止、需单独授权）、当前 slot a≠b；脚本要求 slot b | 当前不可用；不得为取日志写入分区 |

## 4. 失败/重启场景覆盖表

| 场景 | ramoops `0xA2000000` 保留内容（预期/已证） | ADB pstore 能否回收 | CDC 能否回收 | 复位/恢复行为 | 覆盖结论 |
|---|---|---|---|---|---|
| BootShim/早期 UEFI 失败 | BootShim marker + 故障前 UEFI 日志（已证 UEFI 阶段可读） | 能（设备能回 Android 时）；需在 ADB 上线窗口内抓取 | 否（未进入 XNU） | 需复位回 Android；probe 路径已验证 `EfiResetCold` | 已覆盖（UEFI 阶段） |
| UniXNU 配置/菜单失败 | UEFI/UniXNU 日志（已证） | 能（同上） | 否 | hold `default=reset` 已验证回 Android | 已覆盖（UEFI 阶段） |
| DarwinBoot `Boot()` 拒绝（参数/布局/解析/窗口/`PackedRAMDisk` 缺口等） | `DARWINBOOT:` 校验/`boot refused` 等（若已走到） | 能（回到 UniXNU/复位） | 否 | UniXNU 菜单显示返回；不自动刷写不自动切槽 | **预期可覆盖到 `boot refused`**；但需 T4 修正 `PackedRAMDisk` 及注意 `ParseKernel`/`ExitBootServices` 静默失败点 |
| `ExitBootServices` 后 `DarwinEnter`/`br x1` 前死循环或异常 | 最后日志为 `inputs validated`/`hand-off` 之前；无后续标记 | 若挂死无 ADB；人工强制重启后是否保留未验证 | 否 | 需人工重启；无自动恢复保证 | **不可确认是否交接**；不能仅凭缺少 `boot refused` 判成功 |
| XNU entry 立即失败/早期 panic（未到 `bsd_init`） | ramoops 无新写入；仅保留 DarwinBoot 前日志（若未被覆盖） | 若自动复位回 Android，可在窗口内抓到 UEFI/DarwinBoot 尾部；XNU 自身无 marker | worker 尚未启动，无法输出；panic CDC 路径不适用 | 可能靠 XNU patch/平台复位；行为未验证 | **XNU entry 不可由现有通道证明**；需 XNU 自身早期日志方案 |
| XNU 早期成功后 panic（已过 `bsd_init`、CDC 已启动） | 仍无 XNU 写 ramoops；仅保留 UEFI/DarwinBoot 段 | 同上 | 仅当 TB321FU CDC 硬件实际工作才有机会；且 `debug=0x14e` 的 `panicDebugging` 路径源码注释表明可能先复位，环未 drain | 复位/保持行为未验证 | 候选但不满足验收；CDC 身份/硬件必须先实测 |
| XNU 挂死且无自动重启 | 仅 UEFI/DarwinBoot 尾部；是否被 XNU 覆盖未验证 | 否（ADB 不上线） | 候选（若 CDC 枚举且已有输出） | 需人工长按/按键强制重启；DRAM 保留未验证 | **最坏场景无可靠自动回收**；T7 前必须定义人工恢复与判读停止条件 |
| ADB 延迟上线 / 脚本被中断 / 轮询错过窗口 | ramoops 可能已被 Android 清理/覆盖 | 可能只得到 65 B（节点不存在）或空；已发生一次中断丢轮（stage2c 06:28:31） | 不适用 | 重跑需重新 `fastboot boot`；不得伪造/补造 | **已知风险**：必须把 capture 作为 ADB 在线后的第一时间动作并保留失败记录；不能由“ADB 最终上线”推断日志完整 |
| 强制冷重启/断电 | 未验证 DRAM ramoops 是否保留 | 未知 | 否 | 可能正常回 Android，也可能进入异常启动流程 | 未验证；T7 需单独确认恢复路径后才能上机 |

## 5. 最小缺口（在进入 `default="xnu"` 零写入测试之前）

1. **T4 已发现的主机侧前置问题必须先解决**：当前 payload ADT 只有 `RAMDisk` 而 `scratch-data.img` 为逻辑 120 GiB 的 `DBRDISK1`，按 pinned DarwinBoot 会要求 120 GiB 稠密展开并在 5 GiB 窗口内 `boot refused`，到不了交接。需要先在主机侧修正 ADT/FAT 生成（如改为 `PackedRAMDisk` 并校验），否则任何 `default="xnu"` 测试都无法检验日志通道。
2. **XNU 早期日志落点缺失（核心缺口）**：当前 `0xA2000000` 只有 UEFI `FrameBufferSerialPortLib` 写入；`ExitBootServices`/`br x1` 后无写入者。XNU 侧 patch 只有 CDC tap（64 KiB 静态环，worker 在 `bsd_init` 才启动），没有已验证的 XNU→保留内存/ramoops 写入，也没有 `live_log_linked`（prelink 报告为 `false`）。因此 **XNU entry / XNU early-init 目前没有可复核的自动日志通道**。最小可选方向（均为后续独立任务，不在 T5 实施）：
   - 方案 A（最小保留区 sink）：设计并实现 XNU 在最早 console/kprintf 路径写入一个保留、uncached、可由 Android 读取的日志环（可复用现有 `0xA2000000` 或独立保留区），并保留 T1 式 ADB 回收；需要 XNU 源码/补丁修改、主机侧校验及设备验证。
   - 方案 B（CDC 前置化）：若 CDC 硬件能在 TB321FU 实测，评估把 tap/worker 提前到早期 init 或先做无 CDC 依赖的 framebuffer 诊断；仍不能替代可复核原始日志。
3. **确认 XNU 不会覆盖 ramoops**：当前 MemoryMapLib 将 `Ramoops_Linux` 标为 `Reserv`（`UNCACHED_UNBUFFERED_XN`），DarwinBoot `DarwinWindowExclusions` 会将非 usable 类型列入排除表；但 TB321FU 的 XNU 是否消费 `darwinboot-memory-excluded` / 只使用 `boot_args` 窗口，本地源码/补丁未见直接证据（上游 TB710FU 文档描述该契约，不能当作 TB321FU 已验证）。在设备测试前应有主机侧断言或 XNU 源码证据表明 `0xA2000000..0xA23FFFFF` 不会被 XNU 清零/复用（或选定窗口完全不含该区并验证）。
4. **ramoops 读取窗口/保留语义**：Android pstore 节点在 ADB 上线后极短窗口可见，随后 65 B 是“节点不存在”错误文本；已捕获 raw 有位误码和环形旋转；强制重启是否保留内容、Android 启动是否会清理/覆盖该区均未验证。T7 前需定义并验证：捕获时序（T1 脚本已实现首轮 0.2 s 轮询）、失败记录（≤65 B 时不作为证据）、原始文件保留与只读分析规则、必要时多次/重复启动对照（每次只读不写入）。
5. **CDC 身份必须先在 TB321FU 只读验证**：`1209:0001`、`TB710FUCDC001` 仅为参考候选；当前 Windows 仅见 QDLoader/蓝牙，无 CDC 端口。后续仅在用户授权的只读枚举任务中确认 VID/PID/接口/端点/序列号与硬件预检（DWC3/时钟/PHY/SMMU），再决定是否作为并行通道；**不得写入验收条件，也不得设为 XNU 启动前置条件**。
6. **恢复路径与安全门禁**：`recovery_b` 路径需要写入分区/切槽，当前禁止；不得用 `capture_ramoops_recovery_b.sh --apply` 取日志。T7 前只能依赖用户已授权的零写入 `fastboot boot` 与人工恢复路径，并先确认 slot/serial 核验与失败停止条件。

## 6. 测试条件结论

- **对于完整 XNU entry / XNU early-init 证据链：条件不满足（BLOCKED）**。原因不是 ADB/采集脚本（T1 已加固并主机验证），而是：(a) `0xA2000000` ramoops 在 XNU 阶段无已知写入者；(b) CDC 硬件/枚举/身份未验证且 worker 启动过晚；(c) 尚无 XNU 自身早期 marker 可落到可回收通道；(d) ramoops 在 XNU 下的覆盖风险与强重启保留性未验证。
- **若仅把范围限定为“DarwinBoot 交接前阶段”验证**：在 T4 的 `PackedRAMDisk` 主机缺口修复后，`0xA2000000` ramoops + T1 采集脚本可作为该阶段主通道（预期能看到 DarwinBoot 的 `LZMA kernel`/`ARM64 va=`/`inputs validated` 或 `boot refused`）；但这**不能**满足 T7 对 XNU entry/early 的验收，也不得用“ADB 回 Android / 无 panic 输出”推断 XNU 已进入。
- **“ADB 最终上线”不等于日志完整**：pstore 节点在短窗口后可能不存在（cat 65 B），raw 存在位误码与环形旋转，且 XNU 阶段本身没有写入；任何结论必须基于原始 raw 的实际 marker 与上下文、T1 JSON 元数据和 SHA-256，不能基于“机器重启回来了”推断成功。
- **不建议现在执行 `default="xnu"` 设备测试**：在缺口 1–4 关闭前，该测试无法产出可复核的 XNU entry/early 日志，只会得到 DarwinBoot 前段或未知的黑屏/挂死状态；按 AGENTS 安全边界，不自动跨入设备流程。

## 7. 只读边界

- 本任务只读取源码、配置、脚本、本地原始日志与 manifest，并运行主机侧只读分析；未修改任何文件（除本报告外）、未修改启动参数/ramoops 布局、未运行 CDC 抓取、未连接设备、未执行 `fastboot`/`adb`、未写入任何分区或触发 `capture_ramoops_recovery_b.sh --apply`。
- 证据等级保持 `device-UEFI-verified`（payload/启动项层）；T5 不提升 DarwinBoot/XNU 证据等级。
