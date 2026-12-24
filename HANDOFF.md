# 最新执行更新（2026-12-24 15:45 +0800）— 独立恢复夹具器件候选初筛

> 本节优先于下方历史快照。本轮只做公开数据手册审查与文档更新；没有采购、制作、接线或操作任何硬件。

## 本轮研究结论

- 更新 `docs/S4_INDEPENDENT_RECOVERY_FIXTURE.md`，增加器件候选和设计约束：
  - MCU 候选：RP2040 / Raspberry Pi Pico，官方资料确认 USB 1.1 device/host 与 GPIO/UART/SPI/I2C 能力；但控制器唯一身份根仍未解决，不能直接认定合格。
  - 独立按键硬限时候选：74HC221 / 74HCT221，Nexperia 定义为双路 non-retriggerable monostable；比可重触发 74HC123 更符合防止 MCU 持续触发延长按压的要求。仍需核验 R/C 容差、上电态、复位和驱动级。
  - VBUS 开关候选：TI TPS25947，支持反向电流阻断、限流与 EN 控制；必须按 USB 规范和目标实测电流设置限流，不能把 5.5 A 器件能力当作目标供电值。
  - TPD3S014 是 USB 2.0 host 端口限流/ESD 候选，但其 500 mA 示例边界可能不足以覆盖平板启动瞬态，暂不选定。
- 资料来源：Raspberry Pi RP2040 规格/数据手册；Nexperia 74HC221 产品页；TI CD74HC221、TPS25947、TPD3S014 产品页与数据手册。文档已列出直接链接。
- 仍缺：TB321FU 恢复状态 VBUS 实测电流、USB-A-to-C/CC/PD 路径确认、MCU 唯一身份方案、实体按键机械执行器与完整失效模式审查。
- 器件初筛文档提交 `43637f9db251874be1e54d07ac6b859e073f64be` 的 Preflight run `51534564360` SUCCESS；Ubuntu Preflight 与 Windows PowerShell parser 均通过。

## 当前事实状态

- 主机侧 Python trace validator、C 可移植安全状态机、stage2/stage4 proof-gate 顺序测试已合入并通过 CI。
- C 状态机仅使用 fake HAL 测试；没有实体控制器、硬件单稳态、VBUS 开关电路或真机验证。
- S2/S3/S4 仍 NOT VERIFIED；独立恢复通道未完成真实只读预检，stage2/stage4 继续 BLOCKED。
- 没有连接设备、运行 ADB/Fastboot、执行 fastboot boot 或任何分区写入/擦除/切槽。

## 唯一下一步

完成恢复状态 VBUS 电流/USB-C 连接路径的可测量设计和实体执行器机械方案评审，再决定具体器件与原理图；在这些输入缺失前，不绑定具体 MCU、不采购、不连接平板。

---

# 最新执行更新（2026-12-24 15:35 +0800）— stage2/stage4 恢复门禁顺序回归

> 本节优先于下方历史快照。本轮仅新增静态回归测试，没有执行设备命令。

## 本轮审计与变更

- 复核 `artifacts/tb321fu-s4/stage2_preflight.sh`：独立恢复 proof 校验发生在第一条 ADB 命令之前。
- 复核 `artifacts/tb321fu-s4/stage4_boot.sh`：独立恢复 proof 校验发生在 Fastboot 枚举和唯一 `fastboot boot` 之前；缺失/无效 proof 会 BLOCKED 并退出。
- 新增两项 `tests/test_s4_monitor_launcher.py` 回归测试，锁定 stage2 与 stage4 的门禁顺序，防止未来改动把 proof 检查移到设备命令之后。
- PR #7 已合并：`f49e091d29312eca6f07fece31cf7183ca922ee2`。PR head `e2bf9d622c25017bb88b48a2b69ccf961fb08caa` 的 Preflight run `51534262338` SUCCESS，Ubuntu Preflight 与 Windows PowerShell parser 均通过。

## 当前事实状态

- Python trace validator、C host safety core、stage2/stage4 proof-gate 顺序测试均已接入 Preflight。
- C safety core 仍只在 fake HAL 上测试；没有真实控制器、实体按键执行器、USB VBUS 隔离电路或独立硬件单稳态。
- S2/S3/S4 仍 NOT VERIFIED；真实独立恢复通道只读预检未完成前，stage2/stage4 必须 BLOCKED。
- 未连接设备、未运行 ADB/Fastboot、未执行 fastboot boot、未进行任何分区写入/擦除/切槽。

## 唯一下一步

继续做硬件方案的公开资料与失效模式审查，优先确定具备 USB-C VBUS 安全隔离、独立按键脉冲限时和控制器身份的可实现方案；未完成电气审查前不编写绑定特定 MCU 的实体驱动。

---

# 最新执行更新（2026-12-24 15:25 +0800）— 可移植恢复夹具安全状态机

> 本节优先于下方历史快照。本轮只新增可移植 C 状态机、host fake HAL 测试、CI 和设计说明；未接实体控制器、未连接 TB321FU、未执行设备命令或分区写入。

## 本轮变更

- 新增 `tools/recovery_fixture/recovery_fixture_safety_core.h` 与 `safety_core.c`：定义可移植恢复夹具安全状态机。初始化尝试释放全部按键并隔离 USB；按键白名单仅 Power / Volume+；单次软件脉冲上限 1500 ms；按键动作必须在 USB 隔离时执行；USB 重连前必须全部释放。
- 加入 5 秒主机命令心跳超时和 HAL 故障锁存；异常时尝试释放全部按键并隔离 USB，故障锁存后拒绝新命令。
- 新增 `tools/recovery_fixture/test_safety_core.c` 9 项 host fake HAL 测试，并接入 Ubuntu Preflight 的 ASan/UBSan 编译运行。
- 更新 `docs/RECOVERY_CONTROLLER_CONTRACT.md`，明确 MCU 软件 tick 不能替代独立硬件单稳态/看门狗；必须验证 MCU 卡死、断电、主机失联时按键释放，以及 VBUS 限流/反向电流保护。
- PR #6 已合并：`e0f36b8f2dcafc8b8966c953526d274de8f7074b`。最终 PR head `535fa08e1d0c340435d8c7ca32164d748f5a0a63` 的 Preflight run `51533954625` SUCCESS，Ubuntu Preflight 和 Windows PowerShell parser 均通过。
- 首轮 run `51533839655` 因 CI YAML 编译命令续行包含双反斜杠而失败；已改为单行编译命令，后续完整 run 通过。未删除或跳过测试。

## 当前事实状态

- 软件侧已具备 Python trace 结构校验与 C 安全状态机参考实现，但仅用 host fake HAL 验证；没有实体控制器适配器、MCU 固件移植、硬件单稳态、USB VBUS 电路或真机预检。
- C host PASS 不代表按键、电源、USB 隔离在真实硬件上可用。软件 watchdog 也不能保证 MCU 卡死时释放实体按键。
- S2/S3/S4 仍 NOT VERIFIED；真实独立恢复通道未预检前，stage2/stage4 保持 BLOCKED。
- 没有运行 ADB/Fastboot，没有执行 fastboot boot，没有分区写入、擦除或切槽。

## 唯一下一步

基于已定的安全状态机，研究并选定可采购的 MCU/USB 隔离/实体按键执行器/独立硬件单稳态组合；先完成电气与失效安全审查，再写具体 MCU HAL，不能先把 fake HAL 当成真实控制器。

---

# 最新执行更新（2026-12-24 15:15 +0800）— 主机恢复控制器契约与 CI 回归

> 本节优先于下方历史快照。本轮仅新增主机侧协议结构校验、测试和文档；没有控制器硬件，没有连接或操作 TB321FU，没有执行任何设备命令或分区写入。

## 本轮变更

- 新增 `scripts/recovery_controller_contract.py`：对主机恢复控制器 trace 做 fail-closed 结构校验。只允许 IDENTIFY、STATUS、ALL_RELEASE、USB_ISOLATE、BUTTON_PULSE、USB_CONNECT；限制实体按键白名单和单次脉冲上限，校验 USB 隔离期间按键动作、事件序号/时间单调性及最终 ALL_RELEASE。
- 明确禁止把模拟 trace 或普通自述 JSON 当作硬件证据。校验器输出仅为 `STRUCTURALLY_VALID`，`hardware_attested=false`、`eligible_for_independent_recovery_proof=false`；不控制硬件、不生成 proof。
- 新增 `tests/test_recovery_controller_contract.py` 9 项回归测试，覆盖模拟证据隔离、禁止命令、按键时长/白名单、USB 顺序、释放按键、失败应答和序号异常。
- 新增 `docs/RECOVERY_CONTROLLER_CONTRACT.md`，定义 trace 格式和后续实体控制器接入门槛。
- 更新 Preflight workflow，将新模块编译和 9 项测试纳入 CI。
- PR #5 已合并：`de57506e151b50b40627959296298b40a256d4ee`。PR head `e06577eac80e8c16b77387360d41ecfb7cd5c4b5` 的 Preflight run `51533403048` SUCCESS，Ubuntu Preflight 与 Windows PowerShell parser 均通过。首轮 run `51533301456` 因测试夹具交换事件后未同步 elapsed_ms 而失败；已修正测试数据并由后续完整 run 通过。

## 当前事实状态

- 主机侧恢复控制器软件契约已建立，但没有实体控制器适配器、按键执行器、VBUS 隔离硬件或真实目标设备关联证据。
- trace 结构测试 PASS 不等于恢复通道硬件验证 PASS；既有 proof validator 仍需真实控制器采集记录及人工审阅。
- S2/S3/S4 仍 NOT VERIFIED；没有独立恢复通道的真实只读预检前，stage2/stage4 保持 BLOCKED。
- 没有运行 ADB/Fastboot，没有执行 fastboot boot，没有分区写入、擦除或切槽。

## 唯一下一步

继续实现实体控制器适配器前，先选定可采购且具备独立 USB/电源/按键安全能力的控制器硬件，并审查电气隔离、硬件脉冲限时、断电释放和目标身份关联方案；模拟器与软件契约不能替代该硬件。

---

# 最新执行更新（2026-12-24 15:05 +0800）— 监测器启动证据防陈旧

> 本节优先于下方历史快照。新增修复仅涉及主机脚本和回归测试；设备仍未连接，未执行任何设备命令。

## 本轮追加修复

- 再发现一个监测器启动判定漏洞：旧 `usb-monitor.log` 可能残留上次运行的 `monitor_start`，导致本次 PowerShell 启动失败时被误判为监测器已就绪。
- `stage4_boot.sh` 现在在启动 PowerShell 前删除本轮监测日志、元数据和 CDC 日志；只有本次新进程实际写入 `monitor_start` 才能通过启动门槛。
- `tests/test_s4_monitor_launcher.py` 新增 stale marker 回归测试；覆盖路径 CR 清理、子进程回收、启动顺序和旧日志清理。

## CI 状态

- `51530207280`（commit `06db713`）：SUCCESS，包含主机侧完整 Preflight 和 Windows PowerShell parser。
- `51530274328`（commit `25ad135`）：SUCCESS，包含恢复证明 8 项测试、S4 launcher 测试和 Windows parser。
- `51530338524`（commit `bd0373d`）：SUCCESS，夹具设计文档提交后的 Preflight 与 Windows parser 均通过。
- `51530368093`（commit `c2e42a6`）：SUCCESS，交接文档更新后的 Preflight 与 Windows parser 均通过。
- 当前最新 launcher stale-marker 修复提交 `3b93dce` 与测试提交 `703af37` 的 Preflight run `51530426645` 已触发，正在运行；未完成前不记为 PASS。

## 当前结论

- 软件侧启动器已修复 Windows 路径损坏、监测子进程孤儿和陈旧启动标记三类问题；回归测试已加入 CI。
- 独立恢复证明结构已强化，但校验器不具备物理真实性认证能力；必须使用真实控制器采集并人工审阅。
- 公开 TB321FU EDL 入口资料是人工按住音量 + 并接 USB，不满足无人值守独立控制要求。新夹具规格见 `docs/S4_INDEPENDENT_RECOVERY_FIXTURE.md`。
- 设备 USB 离线，S2/S3/S4 仍 NOT VERIFIED；新 B3 候选未再次上机。没有真实独立恢复通道预检证据时，stage2/stage4 必须 BLOCKED。
- **唯一下一步**：完成主机可控独立恢复夹具的设计/实现与真实只读预检；不得用文档、CI PASS 或自述 JSON 替代硬件证据。

---
# 最新执行更新（2026-12-24 15:00 +0800）— 最终 S4 监测与独立恢复设计

> 本节优先于下方历史快照。所有本轮主机侧 Preflight 检查已通过；设备操作仍 BLOCKED，未连接设备、未运行 ADB/Fastboot、未写入任何分区。

## 最终修复与研究结果

- `stage4_boot.sh` 修正 Windows 路径处理：`wslpath -w` 结果只删除 CR 字符，不再误删反斜杠和路径中的字母 `r`。新增测试覆盖三处 Windows 路径转换。
- `stage4_boot.sh` 新增 EXIT trap，任何提前退出都会停止并 wait 回收 PowerShell PnP/CDC 监测子进程，避免留下孤儿监测进程。
- `scripts/verify_independent_recovery.py` 现在要求结构化主机采集 JSON，并检查设备指纹、控制器 ID、触发/恢复时间、通道对应状态、设备关联、只读/无分区写入声明、路径边界和 SHA-256；8 项恢复门禁测试通过。
- `AGENTS.md`、`docs/RECOVERY.md` 明确说明：proof 校验器只能校验结构/一致性/完整性，不能凭自述文件证明物理硬件通道真实可用；必须是真实主机控制器预检记录并经人工审阅。
- 新增 `docs/S4_INDEPENDENT_RECOVERY_FIXTURE.md`，定义独立控制器、实体按键执行器、USB-C 供电/数据隔离、安全默认态、只读预检成功判据及失败条件。该文件是设计规格，不代表已有夹具或已经完成硬件测试。
- 公开社区资料报告 TB321FU 关机后按住音量 + 并接 USB 可进入 EDL；这是人工按键操作，不能证明无人值守主机可触发。故 9008 只能作为线索，当前不能作为独立恢复通道 PASS。相关来源已列入 `docs/RECOVERY.md` §4.5。

## CI 验证

- Preflight `51530090666`（commit `b46d31d`）：SUCCESS，包含 Windows 路径回归测试。
- Preflight `51530107663`（commit `936503a`）：SUCCESS。
- Preflight `51530131139`（commit `87404fb`）：SUCCESS。
- Preflight `51530207280`（commit `06db713`）：SUCCESS。
- Preflight `51530274328`（commit `25ad135`）：SUCCESS；覆盖恢复证明 8 项测试、S4 启动器测试和 Windows PowerShell parser。早期测试失败 run `51530048487` 已由后续修正后的 run 取代，不再是当前 HEAD 状态。
- 新增夹具规格文档提交 `bd0373d` 后的 Preflight 尚待检查；在该 run 完成前，不将它计入最终 CI 通过列表。

## 当前结论与下一步

- 软件侧 S4 启动器和 proof validator 的主机测试通过；尚无真实硬件控制器、按键执行器或外部电源控制设备的接入记录。
- 设备此前 USB 离线，S2/S3/S4 仍 NOT VERIFIED；新候选 `76eaf2c550e75166a62c711f4d45020b3cbf5fd6b1f18188610b965afd3f8759` 未再次上机。
- **唯一下一步**：按 `docs/S4_INDEPENDENT_RECOVERY_FIXTURE.md` 实现/接入独立主机控制夹具并进行真实只读预检；生成并人工审阅结构化证据前，保持 stage2/stage4 BLOCKED，禁止再次 `fastboot boot`。

---
# 最新执行更新（2026-12-24 14:55 +0800）— S4 启动器复核与恢复证据强化

> 本节优先于下方历史快照。继续保持设备操作 BLOCKED；本轮仅修复仓库脚本、测试与规则，没有连接设备，也没有执行任何 ADB/Fastboot 命令。

## 本轮新发现与修复

- **Windows 路径破坏（已修复）**：`stage4_boot.sh` 原先对 `wslpath -w` 输出使用 `tr -d '\\\\r'`，会删除反斜杠和字母 `r`，破坏 Windows 路径，可能令 PowerShell 监测器无法启动。现统一改为只删除 CR 字符 `tr -d '\\r'`。
- **监测器生命周期（已修复）**：S4 脚本新增 EXIT trap；若 fastboot 启动前后发生任何提前退出，会终止并 wait 回收监测器子进程，避免留下孤儿 PowerShell 进程。
- **恢复证明结构（已强化）**：`scripts/verify_independent_recovery.py` 不再接受任意文本证据；要求主机采集 JSON，字段包括控制器 ID、TB321FU 设备实例 SHA-256 指纹、独立通道、触发方式、UTC 触发/恢复时间、通道对应的恢复状态、设备关联、实际触发/恢复观察和无分区写入确认；校验 proof 与 evidence 一致性、时间顺序、路径约束和 SHA-256。
- **证据真实性边界（已写入 AGENTS.md 与 docs/RECOVERY.md）**：结构/哈希校验不能单独证明物理硬件通道真实存在。证据必须来自实际主机控制器预检并人工审阅，禁止编造 PASS JSON。当前没有可验证的独立通道实测记录，因此仍不能生成 PASS proof。
- 新增 `tests/test_s4_monitor_launcher.py` 覆盖 Windows 路径转义、监测器提前退出清理、监测器先于唯一 fastboot boot 命令启动；恢复证明测试扩充至 8 项。

## CI 记录

- 旧版 Windows 路径转义测试首次运行失败（run `51530048487`）；定位为测试断言自身转义层级错误，不是 PowerShell parser 错误。已修正断言，提交 `b46d31d`。
- 路径修复提交 `a0dcfb8` 的 Preflight run `51529919575`：SUCCESS。
- 监测器生命周期提交 `20efa0f` 的 Preflight run `51530011163`：SUCCESS。
- 结构化恢复证据提交 `fbf06f3` 的 run `51529946121` 失败，原因为当时尚未修正的路径测试断言；不是恢复校验器 8 项测试失败。新一轮 run `51530090666` 对 `b46d31d` 正在执行；后续 docs/harness 提交分别触发 `51530107663`、`51530131139`，当时排队。
- Windows PowerShell parser 在上述 Preflight runs 中均成功。等待新一轮 Ubuntu Preflight 和 Windows parser 对最终 HEAD 完成后再认定本轮 CI 全绿。

## 当前门槛与唯一下一步

- `AGENTS.md` 明确规定：不得把设备自身启动后的 ADB/Fastboot/CDC/Android recovery/pstore/ramoops 当作唯一恢复通道；独立通道必须可由主机控制、实测、关联到目标设备并只读验证。
- 当前恢复证明 validator 仅做结构和完整性校验，不能替代物理通道实测或人工证据审阅。
- 新候选镜像仍未再次上机；S2/S3/S4 仍 NOT VERIFIED；设备 USB 离线状态未改变。
- **唯一下一步**：继续完善主机侧恢复通道证据采集与静态验证；没有真实、可审阅的独立恢复通道证据之前，stage2/stage4 必须 BLOCKED，不得执行 `fastboot boot`。

---
# 最新执行更新（2026-12-24 14:00 +0800）— 无人值守恢复链整改

> 本节优先于历史快照。已将独立恢复通道升级为仓库强制门槛，并修复主机侧 S4 监测脚本；**当前仍禁止再次无人值守上机**，因为尚无经验证的独立恢复通道证明文件，且目标设备 USB 离线状态未改变。

## 本轮变更

- `AGENTS.md`：新增“独立恢复与观测通道”强制规则。目标固件内 PSCI/EfiResetCold 只能作为第一层自恢复，不能替代主机控制、独立于正常启动链的恢复方式；ADB/Fastboot/CDC/Android recovery/pstore/ramoops 不得单独满足恢复门槛。
- `docs/RECOVERY.md`：修正旧文档中“PSCI 自动回 Android 即可满足无人值守恢复”的过时要求；ramoops/Android 回收仅作为补充证据通道。
- `artifacts/tb321fu-s4/monitor_cdc.ps1`：每轮 PnP/CDC 采样增加异常隔离、心跳、采样计数、明确 stop/exit 状态；采样异常、快照不足或提前结束时返回失败。记录设备与父设备的 VID/PID 和实例指纹；Qualcomm `05C6:9008` 只记录为未确认候选，绝不直接认定为 TB321FU 或 EDL 成功；修正 COM 端口正则。
- `scripts/verify_independent_recovery.py`：新增 fail-closed 恢复证明校验器。仅接受外部电源控制、硬件复位、Qualcomm BootROM EDL 或 UART/JTAG；要求设备身份、主机控制、独立于正常启动链、只读自检及证据文件 SHA-256 全部可核验。
- `artifacts/tb321fu-s4/stage2_preflight.sh` 与 `stage4_boot.sh`：在任何设备动作/`fastboot boot` 前强制验证 `independent-recovery-preflight.json`；缺失或无效即 BLOCKED。S4 启动前先启动 PnP/CDC 监测器，父脚本检查其存活和 start 记录；监测器覆盖窗口比 ADB/Fastboot 轮询多 120 秒，结束时必须核对其自身完整覆盖状态。ADB/Fastboot 观测时间不能替代 PnP/CDC 覆盖。
- `.github/workflows/preflight.yml`：加入独立恢复门禁单元测试。

## “1、2、3、4”整改状态

1. **启动链有界自恢复：部分完成，不可宣称完全解决。** `03e5fae` 已恢复 `tb321fu-early-reset=2` 并由 B3 final gate 强制检查；它只保证相关 XNU 检查点触发复位，不能证明在到达检查点前的任意静默挂起均能复位。仍需主机侧独立恢复路径，不能把此 boot arg 当成 watchdog/独立恢复。
2. **CDC/PnP 监测提前退出：主机脚本已修复，待 Windows/WSL 实测。** 新监测器增加逐轮错误捕获与 fail-closed 状态；S4 父脚本会监督启动、进程退出码和实际覆盖时长。尚未运行本机 PowerShell 实测，不能标记为运行时 PASS。
3. **`05C6:9008` 设备身份误判风险：已修正分类，不代表已识别设备。** 监测器只记录为 `UNCONFIRMED_NOT_DEVICE_IDENTITY`，以实例指纹追踪；必须再由主机结合完整 PnP 父子关系、设备实例、时间线与 BootROM 握手确认。当前证据不足以断言平板进入 EDL。
4. **独立恢复通道缺失：安全门禁已实现，实际恢复通道仍 BLOCKED。** 新增校验器与 stage2/stage4 强制门禁；当前没有可信的独立通道自检证据，因此 `independent-recovery-preflight.json` 不应伪造为 PASS，stage2/stage4 会拒绝执行。需先确认可用的主机控制 EDL/硬件复位/电源控制/UART-JTAG 路径，并形成设备身份关联和哈希证据。

## 当前验证与设备边界

- 本轮仅通过 GitHub Contents API 修改源码、测试、工作流和文档；没有连接设备、执行 ADB/Fastboot、重启、刷写、擦除、切槽或写入分区。
- 新增测试 `tests/test_independent_recovery_gate.py` 覆盖有效 EDL BootROM 通道、ADB 误用、身份未验证、证据缺失和哈希不匹配；Preflight run `51522472134` 对 commit `1e090df` 已 SUCCESS。Preflight run `51522553112` 对 commit `2dd0e2f` 已 SUCCESS，包含 stage2/stage4 Bash 语法检查。后续 PnP 父设备指纹提交 `615a84e` 的 run `51522612886` 已 completed / SUCCESS。Windows PowerShell parser job 已加入 commit `1bf5164` 的 Preflight run `51522684804`，目前运行中。
- 新候选 SHA-256 仍为 `76eaf2c550e75166a62c711f4d45020b3cbf5fd6b1f18188610b965afd3f8759`（40,943,616 B）；stage4 脚本已改为固定校验该哈希。该候选未再次上机。
- 当前阶段：B3 host candidate 已构建；S2/S3/S4 仍 NOT VERIFIED；设备 USB 离线，原 Android 路径未确认。
- **唯一下一步**：先建立并实测独立于 Android/XNU 正常启动的主机控制恢复通道，生成真实的 `independent-recovery-preflight.json` 及对应证据；在此之前禁止再次执行无人值守 `fastboot boot`。

---
# 最新执行更新（2026-12-24 13:15 +0800）

> 本节优先于下方历史快照。首次 XNU 零写入真机启动验证已执行：**S0 PASS、S1 PASS、S2–S4 NOT VERIFIED**；设备启动后 USB 离线，未确认恢复。按授权边界未执行任何分区写入或刷写修复。

## 实际达到的阶段与设备结果

- 起始基线：`main` HEAD `d2162981deebf031694fade6f91626c798736518`（工作树原有未跟踪 `logs/`、`.workbuddy/` 与既有 symlink 模式差异未触碰）。
- 镜像：Actions artifact `17736846204` 中 `tb321fu-boot-v4-embedded-payload.img`，40,943,616 B，SHA-256 `2d0bca10331cd91eac866b36254269afc10d2726b6fbc00e498ea6a554bd3463`；独立校验 18/18 PASS（v4 header、ramdisk size=0、B3 final manifest 一致）。
- 设备身份：`modelname=TB321FU`、`product=kirby`、ZUXOS 1.5.10.184、`unlocked=yes`、`current-slot=a (_a)`、`battery-soc-ok=yes`（4438 mV）；`fastboot boot` 返回 0，`Sending 'boot.img' (39984 KB) OKAY` / `Booting`（S1 PASS）。
- 异常：`2026-12-24T04:51:21Z` 起设备 USB 完全断连，900 秒观测期内无 ADB、Fastboot、USB CDC、ramoops、pstore、panic 证据；无自动恢复到 Android `_a`；`slot_after=unknown`。**S2/S3/S4 均为 NOT VERIFIED，S5/S6 未达到。**
- 恢复：未执行 `flash`/`erase`/`format`/`set_active`/GPT/解锁锁定/用户数据写入；设备无法通过只读命令触达，因此未尝试正常重启或刷写修复。设备当前 USB 离线，原 Android 启动路径**未确认**。

## 根因与主机侧修复

- 首个可观测故障：镜像跳转后静默挂起且无有界自动复位。B3 final 候选 `boot_args`（979 B）缺少早期诊断候选均携带的 `tb321fu-early-reset=2`，同时保留 `disable-watchdogd=1`；`auto_recovery_contract=HOST-SOURCE PASS` 仅检查 5 个源码文件存在，未检查有效启动参数是否真正使能 PSCI SYSTEM_RESET 检查点。
- 修复（独立 commit）：`port/tb321fu/board.toml` 恢复 `tb321fu-early-reset=2`（1001 B < 1020 B）；`.github/workflows/b3-final-candidate.yml` 加入 `board.toml` 触发路径；`scripts/build_boot_payload_candidate.py` 的 `verify_final_b3_gates()` 强制校验 `tb321fu-early-reset=1|2` 与长度预算，升级 `auto_recovery_contract=PASS`；`tests/test_b3_candidate_gates.py` 与 `tests/test_project_live_fdt_adt.py` 增加正/负向回归测试。
- 主机验证：`python3 -m unittest discover -s tests` → 73/73 OK；`python3 -m unittest tests.test_b3_candidate_gates -v` → 5/5 OK。
- CI 验证（commit `03e5fae`）：Preflight run `51515625878` completed/success；B3 final run `51515625906` completed/success；UEFI Build run `51515626104` completed/success。
- 新 B3 final 候选：artifact `17740075370`（`tb321fu-b3-final-51515625906`），`tb321fu-boot-v4-embedded-payload.img` 40,943,616 B，SHA-256 `76eaf2c550e75166a62c711f4d45020b3cbf5fd6b1f18188610b965afd3f8759`；boot_args 1001 B 含 `tb321fu-early-reset=2`，`auto_recovery_contract=PASS`，8/8 独立复核通过（见 `artifacts/tb321fu-s4/next-candidate-verification.json`）。**该候选尚未上机。**

## 证据位置

- 完整报告与诊断：`artifacts/tb321fu-s4/final-report.md`、`artifacts/tb321fu-s4/diagnosis.md`、`artifacts/tb321fu-s4/recovery-check.json`。
- 时间线与审计：`artifacts/tb321fu-s4/operations.log`、`device-state-timeline.log`、`usb-monitor.log`、`pre-boot-audit.txt`、`fastboot-boot.log`、`fastboot-before.txt`、`stage4-summary.txt`、`image-verification.json`、`device-info-redacted.txt`。
- 未采集日志明确标记 NOT CAPTURED：`uefi.log`、`xnu-early-boot.log`、`ramoops.txt`、`pstore.txt`、`panic.log`。所有设备序列号已脱敏为 `<REDACTED_SERIAL>`。

## 是否需要再次真机验证 / 唯一下一步

- **需要再次真机验证**，但当前 **BLOCKED**：设备 USB 离线，必须先按受控恢复流程回到 Android ADB 或 Fastboot，且不得刷写分区。
- 唯一下一步：设备恢复后核验 slot/unlocked，使用 CI 新构建（含 `tb321fu-early-reset=2`）的 B3 final 候选并重新校验新 SHA-256，再执行一次零写入 `fastboot boot` 采集 ramoops 与 XNU 早期日志；若仍无自动恢复则停止上机，转入纯主机侧挂起点分析。

---

# 最新执行更新（2026-12-24 12:20 +0800）

> B3 final 主机侧候选已成功构建并上传。当前主线进入 S4 零写入真机启动验证准备；本轮没有连接或操作设备。

## 当前基线与 CI 结果

- 当前代码基线：`fbfd1c5c0788409bba40b230a32b3ed5c0f651ce`（`ci(b3): build only required TianoCompress tool`）。
- Preflight run `51507930083`：`completed / success`，全部步骤通过。
- B3 final run `51507930134`：`completed / success`；artifact `tb321fu-b3-final-51507930134`，ID `17736846204`，114,491,659 B，artifact SHA-256 `d9398c114672019c01d4d9ef3e6247740eeefba862bd9ee5a03ac207a4d39972`。
- 首轮 run `51507793183` 因 EDK2 全量 BaseTools 编译触及缺失的 Brotli 子模块文件而失败；已将 workflow 缩窄为只编译 `Common` 与 `TianoCompress`，不再构建本流程不需要的 Brotli 工具。修正后的 run `51507930134` 全部成功。
- B3 workflow 现直接从 `inputs/b3/` 生成输入包；push 到 main 且修改相关输入/脚本/workflow 时自动触发，另保留手动触发入口。

## 输入与组件校验

- stock `vendor_boot_b`：100,663,296 B，SHA-256 `90139c39e03e6c5d277789e2aa7f1748ebd14e1a82bdd40b5f80513971f4d3b3`；v4 / 4096 页。
- live-FDT capture：1,023,761 B，SHA-256 `6d507a2e0e0e25bcd1013ab85186e755b476b7f96674f73e925ece808c00cc2a`；解包 FDT SHA-256 `92868e27549a5d6c1f0a2ae31641a7afb887b61a882763813fde9c1a8872bcd7`。
- 配对 CNTFRQ：`19,200,000 Hz`；与解包 FDT SHA-256 完全匹配。
- UEFI：3,153,920 B，SHA-256 `d487fff32ec9228935302d089dbe811cca99594742ba8232f9adb5a30402d12b`。
- prelinked XNU MH_FILESET：143,278,080 B，SHA-256 `d05095ff13fe7afa7ad5799644cb05425d762eb5eba7b337e3ace20aef31653f`。
- Data seed：21,635,232 B，SHA-256 `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467`。
- 新建 stock-preserving `vendor_boot_b.img`：100,663,296 B，SHA-256 `8b5cf68c36c23b135b689e82764407be5947175a8d966717cb7bcba1bb359416`。
- 投影 ADT：17,580 B，SHA-256 `5e8e79e0ec64852b031f1022c6f2b80a6715defae6f5f8edebdf555699fd75e3`。
- UEFI 构建 run `51394607425` 的日志确认 `0002-simplefb-tb321fu-diag.patch` 与 `0001-simplefb-validate-region-and-propagate-gop-errors.patch` 已成功应用，source-only 与 LZMA UEFI variant 均构建成功。

## B3 final 候选验收

- `candidate/manifest.json`：`stage=b3-final-host-verified-candidate`、`candidate_class=host-verified-xnu-candidate`、`provisional=false`、`provisional_blockers=[]`。
- gates：`a2_live_fdt_adt=PASS`、`b1_b2_xnu_markers=PASS`、`prelinked_kernel=PASS`、`auto_recovery_contract=HOST-SOURCE PASS`；payload checks `PASS`。
- 最终零写入 fastboot boot v4 镜像：`candidate/tb321fu-boot-v4-embedded-payload.img`，40,943,616 B，SHA-256 `2d0bca10331cd91eac866b36254269afc10d2726b6fbc00e498ea6a554bd3463`；header v4，ramdisk size 0，低于 96 MiB ABL buffer 上限，余量 59,719,680 B。boot args 979 B，低于 1020 B 限制。
- `vendor_boot_b.img` 是候选构建的独立组件，不是最终 fastboot boot 镜像；最终 fastboot boot 输入是上述 `tb321fu-boot-v4-embedded-payload.img`。
- 候选 manifest 保留 `device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false`：这些值如实表示构建工作流没有执行设备操作，也没有声称已真机启动。自动恢复门槛目前是主机源码合同 PASS，不是本次候选的端到端设备实测结果。

## 下一步：S4 零写入 fastboot boot

- B3 主机侧 final 构建和全部 final gates 已通过；按既有用户授权，下一阶段是对 TB321FU 做一次零分区写入的临时 `fastboot boot`，前后核对 current-slot，收集 ramoops/CDC 证据。
- 只允许 `fastboot boot`；禁止 `flash`、`erase`、切槽、GPT/分区表修改及任何持久写入。
- 当前 ChatGPT 执行环境没有可用的本机 USB/Fastboot 设备桥接，因此本轮没有执行 S4。候选镜像已从 Actions artifact 下载并做 SHA-256 独立复核；本地文件路径为 `/mnt/data/tb321fu-boot-v4-embedded-payload.img`（仅供当前执行环境使用），应由已连接设备的 Windows 主机/本地 Agent 使用同一 SHA-256 的文件执行。
- 真机结果仍为 **NOT TESTED**；不得将 B3 host PASS 写成 XNU 真机启动 PASS。

---

# 最新执行更新（2026-12-24 12:12 +0800）

> 本节优先于下方历史快照。经用户明确授权，三项原厂输入的副本已提交到 GitHub（`inputs/b3/`）。

- 起始基线：`main` HEAD `057b2d6d3f33dde7ecb1d0b06795ed1706b13b7c`（其 Preflight run `51506055095` 已 `completed / success`）。
- 新增 Git 跟踪副本（原本地文件保留不动，仅复制）：`inputs/b3/stock-vendor_boot_b.img`（100,663,296 B，`90139c39…`）、`inputs/b3/tb321fu-live-r1.y7fdt`（1,023,761 B，`6d507a2e…`）、`inputs/b3/tb321fu-cntfrq-r1.json`（197 B，`d2cefdb0…`）；三项 SHA-256 与 9008 EDL 备份及 live-FDT/CNTFRQ 配对完全一致。
- `inputs/` 与 `*.img` 仍在 `.gitignore` 中，本次仅对这三项显式 force-add；二进制进入 Git 是用户本次明确授权，原厂固件为厂商专有资产，仓库为公开仓库，需注意分发边界。
- 下一步：让 B3 final workflow 直接从仓库 `inputs/b3/` 读取这三项（或由该内容生成 `tb321fu-b3-inputs` artifact），再执行 host-only 最终候选构建。

---

# 最新执行更新（2026-12-24 12:05 +0800）

> 本节优先于下方历史快照。B3 final 所需的三项原厂输入已从本机找回并完成主机侧 fail-closed 校验。

## 状态与基线

- 状态：**PASS（主机侧输入找回与校验）**。B3 final 候选构建、Actions artifact 上传与 S4 真机启动仍未验证。
- 起始基线：`main` HEAD `68c90b791bcaf048a4507a20f6043a550f6ce648`；本轮为单一 commit，未连接/重启/操作设备，未写入分区。
- 工作树注意：`port/tb321fu/profiles/xnu-early-minimal/scripts` 是 WSL UNC 环境下失效的 symlink（mode 120000），`git status` 显示 `M`；该状态为既有环境差异，本轮未触碰、未清理，仅按显式路径暂存本次改动。

## 找回的三项输入（均按 `.gitignore` 留在本地，不提交二进制）

| 角色 | 本地路径 | 字节 | SHA-256 |
| --- | --- | ---: | --- |
| 原厂 `vendor_boot_b` | `backups/TB321FU-ZUXOS-1.5.10.184/partitions/vendor_boot_b.img` | 100,663,296 | `90139c39e03e6c5d277789e2aa7f1748ebd14e1a82bdd40b5f80513971f4d3b3` |
| 原厂 live-FDT capture | `inputs/livefdt/tb321fu-live-r1.y7fdt` | 1,023,761 | `6d507a2e0e0e25bcd1013ab85186e755b476b7f96674f73e925ece808c00cc2a` |
| 匹配 CNTFRQ JSON | `inputs/livefdt/tb321fu-cntfrq-r1.json` | 197 | `d2cefdb0ed3196b5c2a1dca422296be2a6bbf0eaefc91e91e7dda62ddfb28a6a` |

- `backups/TB321FU-ZUXOS-1.5.10.184/SHA256SUMS.txt` 全部 110 项 `sha256sum -c` 通过（9008 EDL 片上硬件校验），其中 `partitions/vendor_boot_b.img` 与上述 SHA-256 一致；头为 `VNDRBOOT` v4 / 4096 页 / 96 MiB。
- `tb321fu-live-r1.y7fdt` 解包后 FDT 为 `1,023,697 B`，SHA-256 `92868e27549a5d6c1f0a2ae31641a7afb887b61a882763813fde9c1a8872bcd7`，含 14 个启用 memory bank 与有效 8 核 MPIDR 拓扑；`tb321fu-cntfrq-r1.json` 的 `fdt_sha256` 与之完全一致，`cntfrq_el0_hz=19200000`。
- 详细来源链与复现命令见 `docs/B3_RECOVERED_INPUTS.md`。

## 变更与验证

- `scripts/verify_b3_input_bundle.py`：新增唯一允许的固定本地 EDL 来源标识，同时校验仓库跟踪锚点 `docs/b3-stock-vendor-boot.sha256`、本机 `SHA256SUMS.txt`（若存在）与 stock 文件 SHA-256；远端 HTTPS 白名单及其他门禁保持不变；补上仓库根目录 `sys.path` 引导，修复直接以脚本方式调用时 `ModuleNotFoundError: scripts` 的问题（该问题也会影响 B3 final workflow 步骤）。
- `scripts/prepare_b3_local_inputs.py`：从上述本地文件生成 `.work/b3-inputs/`（`input-manifest.json` + 三项原始输入）及 `.work/b3-input-validation.json`。
- `tests/test_b3_input_bundle.py`：新增 3 项本地 EDL 来源正/负测试；7/7 通过。
- `python3 scripts/prepare_b3_local_inputs.py` 与 `python3 scripts/verify_b3_input_bundle.py --input-dir .work/b3-inputs` 均输出 `checks: PASS`。全量 `unittest discover` 72 项中 70 PASS、2 FAIL：`test_fdt_dump` 的 C/Python 往返测试因本机缺少 `cc` 而失败，与本次改动无关；CI Linux runner 具备 `cc`。

## 唯一主线下一步

将本地 `.work/b3-inputs/` 四项文件作为名为 `tb321fu-b3-inputs` 的 Actions artifact 上传（需由具备这些文件的 workflow run 执行，不得公开发布原厂固件二进制），随后以该 run ID 触发 `TB321FU B3 final candidate (host-only)`。该流程完整 PASS 后，才考虑既有授权范围内的 S4 零分区写入 `fastboot boot`。

---

# 最新执行更新（2026-12-24 11:13 +0800）

> 本节优先于下方历史快照。当前主线已增加可复用的 B3 final 主机侧构建流程。

## 当前 Git 与 CI 基线

- 当前 `main` HEAD：`968bafb642a4fce6475d2aa99fe4be2afb895289`，合入 PR #2：`ci(b3): automate strict final candidate assembly`。
- PR head `05e084cca912ee5e91c0a86cdd08862638c20403` 的 Preflight run `51498228254`：**completed / success**。新增的 B3 原始输入包验证测试以及全部既有 Preflight 项均 PASS。
- 合并后 Preflight run `51498315237`：当前 `queued`，尚待完成。
- 最新 XNU prelink 仍为 run `51475435831`：**completed / success**；kernel SHA-256 `d05095ff13fe7afa7ad5799644cb05425d762eb5eba7b337e3ace20aef31653f`。
- 可复用三组件缓存仍为 run `51491458692` / artifact `17730170481`，其中 kernel、UEFI、Data seed 均已独立校验。

## B3 final 自动化已合入

新增：
- `.github/workflows/b3-final-candidate.yml`：host-only B3 final 组装流程，固定复用成功的三组件缓存，下载真实输入 artifact，构建 stock-preserving vendor_boot、ADT、provenance report，登记全部组件，并执行 `build_boot_payload_candidate.py --stage final --mode embed`。
- `scripts/verify_b3_input_bundle.py`：输入包 fail-closed 校验，检查 stock vendor_boot v4/4096 页头及 96 MiB 长度、各输入文件大小/SHA-256、Y7FDTDMP live-FDT 内存 bank/CPU 拓扑，以及 CNTFRQ JSON 与 FDT digest 配对。
- `tests/test_b3_input_bundle.py`：覆盖有效输入、哈希不匹配、CNTFRQ/FDT 不匹配及非允许来源域名；PR Preflight 已通过。
- `docs/B3_FINAL_INPUT_ARTIFACT.md`：输入 artifact 文件布局和 manifest 规范。

该 workflow 只在 Actions 主机执行，不连接设备，不运行 ADB/Fastboot，不写分区、不擦除、不切槽。EDK2 BaseTools 固定到 `0f3867fa6ef0553e26c42f7d71ff6bdb98429742`；UniXNU 仍使用仓库锁定版本。

## 尚未完成的真实输入

当前 Actions artifacts 中仍没有可用的原始输入包。B3 final workflow 尚未运行，缺少：
1. 原厂 TB321FU ZUXOS 1.5.10.184 stock `vendor_boot_b.img`（96 MiB、vendor_boot v4）；
2. 原始 Y7FDTDMP v1 live-FDT capture；
3. 与该 capture 解包后 FDT SHA-256 匹配的实测 `CNTFRQ_EL0=19200000` JSON。

4PDA 帖 #2114 列出了约 22.78 MB 的 `image_ZUXOS_1.5.10.184.zip`，包含原始 boot/init_boot/vendor_boot，但当前搜索没有取得附件直链；Lenovo 官方 Full OTA 是数 GB 级后备来源，本轮未下载。不得伪造或从历史哈希反向合成 live-FDT。

## 唯一下一步

由本地设备工作区恢复原始 stock vendor_boot、`inputs/livefdt/tb321fu-live-r1.y7fdt` 和 `inputs/livefdt/tb321fu-cntfrq-r1.json`，按 `docs/B3_FINAL_INPUT_ARTIFACT.md` 生成并上传名为 `tb321fu-b3-inputs` 的 Actions artifact；随后用该 artifact 所属 run ID 触发 `TB321FU B3 final candidate (host-only)`。只有该流程完整 PASS 后，才考虑既有授权范围内的 S4 零分区写入 `fastboot boot`。本轮未连接、重启或操作设备。

---

# 最新执行核对（2026-12-24 10:41 +0800）

> 本节为本次 GitHub 远端核验结果；下方历史快照保留原样。

## 远端基线与 CI

- 当前 `main` HEAD：`97daffba753aafe2debe950ac1636b713d7854d8`（`docs(handoff): clarify minimal live-FDT recovery inputs`）。
- 最新 Preflight：run `51493067957`（#293），对应 HEAD `97daffba`，`completed / success`。
- 最新 XNU prelinked kernel：run `51475435831`（#17），HEAD `b50526c911fb89927323e46ab299d36e15ba4c10`，`completed / success`；artifact `17724498991`（`tb321fu-prelink-51475435831`）。
- Kernel artifact ZIP：39,130,059 B，SHA-256 `efcd25f28b72cf3849687302c25feb5ba4fa93613f0c8e33f0ae7fc9cea9e7e1`。其中 `kernel/kernel.macho` 为 143,278,080 B，SHA-256 `d05095ff13fe7afa7ad5799644cb05425d762eb5eba7b337e3ace20aef31653f`；`build-result.json` 明确 `stage=prelinked`、`prelink_skipped=false`、Mach-O `filetype=12 (MH_FILESET)`。`hardware_boot_verified=false`，因此这是主机侧预链接成功，不是真机 XNU 启动证据。
- 本次下载并检查的 kernel artifact ZIP 不含 ADT/FDT、stock vendor_boot 或 vendor_boot report；不可将 kernel artifact 误当成完整 B3 输入集。

## 可复用组件缓存

- B3 cache run `51491458692`（#1）为 `completed / success`；artifact `17730170481`，`tb321fu-b3-component-cache-51491458692`，51,564,320 B。
- 已下载并检查缓存 ZIP：包含 kernel、UEFI、Data seed 三个 SHA-256 寻址对象和 `component-manifest.json`；三项大小/哈希与上方独立验证一致。UEFI：3,153,920 B，SHA-256 `d487fff32ec9228935302d089dbe811cca99594742ba8232f9adb5a30402d12b`；Data seed：21,635,232 B，SHA-256 `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467`。
- 缓存仍明确缺少 `vendor-boot`、`vendor-report`、`adt`，所以 `ready_for_b3=false`；该状态未因 cache workflow 成功而改变。

## 当前阻塞与执行边界

- 生成最终 B3 仍需要经来源验证的原始 stock `vendor_boot_b.img`，以及一份可访问的原始 Y7FDTDMP live-FDT capture 和与其 FDT SHA-256 匹配的实测 `CNTFRQ_EL0` JSON；随后才能由同一构建生成并登记 `vendor-boot`、`vendor-report`、`adt`，执行 `build_boot_payload_candidate.py --stage final`。
- 现有 HANDOFF 已记录的 4PDA 固件小包附件直链尚未取得；Lenovo 官方完整 OTA 是后备来源，但不能把未经验证的 OTA 或模拟 FDT 当作输入。本轮未下载该大型 OTA，也未从历史摘要伪造/重建 FDT。
- 因最终候选门禁尚未通过，本轮不执行 S4 `fastboot boot`。既有授权仅覆盖 B3 全部验收通过后的零分区写入临时启动；不包含任何分区写入、刷写、擦除或切槽操作。

## 唯一主线

先从本地设备采集/备份工作区恢复原始 stock vendor_boot 与 live-FDT/CNTFRQ 文件，校验来源、分区头、板型、长度和 SHA-256；再将三项缺失组件加入现有缓存，完成 final B3 构建与全部 host gates。只有这些证据齐全后，才进入已授权的 S4 零写入启动验证。

---

# 当前执行更新（2026-12-24 02:25 UTC / 10:25 +0800）

> 本节优先于下方历史快照。下方记录只作为历史证据，不覆盖当前状态。

## 当前 Git 基线

- 仓库：`ainexur68/y700-macos`，分支 `main`。
- 本轮核验开始时 `main` HEAD：`e3652468c71ae08486bf84971a65f3d1559fdb21`（相对 `20b9f480` 仅增加交接文档）。
- 最新 Preflight：run `51491829578`（第 292 次），对应 `e3652468`，**completed / success**。已逐项核对 job steps：harness、component cache、B3 live-FDT/final gates、FDT/ADT、Data ramdisk、builder reproducibility、UEFI host sanitizer 等全部 PASS。
- 最新 XNU 构建：run `51475435831`，**completed / success**，HEAD `b50526c9`；最新 kernel artifact `17724498991`。
- UEFI run `51394607425` 的源码基线为 `b2427815`。对比 `b2427815..20b9f480`，修改涉及 XNU workflow、HANDOFF 和 B3 cache workflow，UEFI 源码及 UEFI workflow 未变化，因此该 UEFI artifact 与当前 UEFI 源码基线一致，但不是同一 HEAD 的新构建。

## 本轮实际下载与主机侧独立核验

### XNU prelink

- Artifact ZIP：`tb321fu-prelink-51475435831.zip`，39,130,059 B（本机文件 SHA-256 `efcd25f28b72cf3849687302c25feb5ba4fa93613f0c8e33f0ae7fc9cea9e7e1`）。
- 解压后 `kernel/kernel.macho`：143,278,080 B；SHA-256 `d05095ff13fe7afa7ad5799644cb05425d762eb5eba7b337e3ace20aef31653f`。
- Mach-O：magic `0xfeedfacf`，CPU `0x0100000c`，subtype `0xc0000002`（ARM64e），filetype `12`（`MH_FILESET`），95 个 load commands。
- `build-result.json`：`stage=prelinked`、`prelink_skipped=false`、`hardware_boot_verified=false`、`usb_cdc_transport_linked=true`、`source_storage_linked=true`，`live_log_linked=false`（该字段表示没有生成独立的 `live-log-integration.json`，仓库当前也没有 `tools/verify_live_log_integration.py`；**不能据此断言 marker 代码未进入内核**）。
- `resolved.config` 实际启用了 `-DXNU_TB710FU_EARLY_LOG=1`；内核二进制包含 entry、mmupre、postvm、kprint、armini、bsdini 六阶段 marker。它们是主机侧链接/字节证据，不是设备写入 DBGC 的运行时证据。DarwinBoot parser 和 L2 GPU gate 报告均 PASS。
- Kernelcache 输入 SHA-256：`d1003b5143ffd88439b4d45b6017f587171cfe6855660bed05370a2ea5db9fe9`。注意：标记存在和预链接成功不等于 XNU 已在目标设备执行；`live_log_linked=false` 也必须保留在交接记录中。

### UEFI

- Artifact：run `51394607425`，artifact `17689047920`；ZIP SHA-256 `3861bbc7c48dff45ee17b57a3fb9f2efc9cebecadf6cf455e62e1c1af465bf51`。
- `tb321fu-uefi-lzma-boot.img`：3,153,920 B；SHA-256 `d487fff32ec9228935302d089dbe811cca99594742ba8232f9adb5a30402d12b`。
- Android boot header v4、ramdisk size 0；镜像 metadata 的 `hardware_tested=false`。不得把它标记为本轮真机启动 PASS。

### Data seed

- Artifact：run `50807925456`，artifact `17441657748`；ZIP SHA-256 `e26b689324c11eb0502c7c40dc5839de6f71f80b5e1e6b5ff8245a056e8d642d`。
- `data.dbr`：21,635,232 B；SHA-256 `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467`；格式 `DBRDISK1`，逻辑容量 120 GiB。
- UEFI 与 Data seed 的 `upstream.lock.json` 完全一致：profile `macos-27.3-26C5035r`、XNU commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`、kernelcache SHA-256 一致。

### 可复用组件缓存（本轮新增）

- 已新增 `.github/workflows/b3-component-cache.yml`，固定下载三个已成功的历史 Actions artifacts，先检查文件大小与预期 SHA-256，再调用仓库现有 content-addressed `component_bundle.py` 入库；不把二进制固件提交进 Git。
- 缓存 workflow：run `51491458692`，**completed / success**；artifact `17730170481`，名称 `tb321fu-b3-component-cache-51491458692`，大小 `51,564,320 B`，artifact ZIP SHA-256 `c77c49f8c415623b841db93f4ed3e92e4cdb38493166c93b665d7880c1341780`，保留 90 天。
- 已下载该缓存 ZIP 并独立解压检查：包含 `component-manifest.json` 和三个 SHA-256 寻址对象（kernel、UEFI、Data seed）；manifest board/profile 为 `tb321fu` / `macos-27.3-26C5035r`，三项 hashes 与上方独立校验值一致。
- manifest 当前明确 `ready_for_b3=false`；缺项为 `vendor-boot`、`vendor-report`、`adt`。该缓存可在后续 workflow 中继续扩充，不需要重新下载这三个已锁定组件。

## B3 阻塞与已找到的来源

当前还不能生成可信的 B3 final 候选，缺少：

1. stock `vendor_boot_b.img` 原始容器（不是已重建的 vendor_boot 输出）；
2. 一份可访问的原始 Y7FDTDMP live-FDT capture，以及与其 FDT SHA-256 匹配的实测 `CNTFRQ_EL0` JSON；
3. 由上述输入生成并通过校验的 ADT 和 `vendor_boot_b.json` 报告。

历史 HANDOFF 记录了设备 pstore 和 `inputs/livefdt/` 的路径、FDT 哈希及 ADT 哈希，但这些原始文件不在当前 Git tree、当前可见 Actions artifacts 或本轮可访问文件中。不能从历史摘要反向合成 FDT。实现上并非必须恢复两份 capture：`scripts/build_vendor_boot_b.py` 的 `--projected-adt-from` + `--cntfrq-json` 路径明确支持一份原始 live-FDT 与匹配 CNTFRQ；双 capture 是另一条校验路径。

已定位两个来源：

- 4PDA TB321FU 固件帖 #2114 明确列出原始镜像包 `image_ZUXOS_1.5.10.184.zip`，标称 22.78 MB，内容为 `boot.img`、`init_boot.img`、`vendor_boot.img`。本轮再次检索精确文件名及帖子，仍只有帖子文本，没有附件直链；4PDA 页面无法直接打开。Lolinet 的 TB321FU_CN 目录当前索引只列出旧版 `.032/.138/.308` 与 `.132`，未列出 `.184` 小包。故该路径尚未取得包体，不能登记为已验证组件。
- Lenovo 官方 ZUXOS 1.5.10.184 CN Full OTA：`https://ota-cdn.lenovo.com/firmware/202629135222236-2821.zip`。可作为后备来源，但包体大小和 payload 分区清单仍需确认；本轮未下载该大型 OTA，也未把未经验证的 OTA 产物登记为组件。

若使用完整 OTA，payload dumper 固定为 `ssut/payload-dumper-go 2.1.0`（Linux amd64 release SHA-256 `bbbb53a71955c69272afdef7bc7e83a1bb1770f453d0c21dcaf61a3ba0463c11`）。无论来源如何，提取后都必须检查 `VNDRBOOT` header/version、TB321FU build provenance、分区尺寸及 SHA-256，之后才可添加 `stock-vendor-boot` 组件。

## 当前状态与唯一下一步

- **PASS（host）**：最新 prelinked MH_FILESET、UEFI boot-v4 容器解析、Data seed 格式/哈希、组件 profile 锁一致、Preflight 全量主机测试。
- **NOT VERIFIED**：XNU 真机执行、最新 UEFI 真机执行、B3 final 产物、B3 final 候选兼容性。
- **BLOCKED（非真机）**：缺 stock vendor_boot 原始容器及一份可访问的 A2 原始 live-FDT + 匹配 CNTFRQ JSON。已确认单 capture 投影路线可满足 ADT 生成，不需要强制恢复两份 capture。不能用模拟数据绕过 final gate。
- 下一步先恢复并校验 stock vendor_boot，再恢复原始 A2 captures；两者齐备后用同一构建生成 vendor_boot、ADT、report，写入组件清单并执行 `--stage final`。在此之前不触碰设备。

---

# 本轮执行快照（2026-12-24 A2 真机无损 live-FDT + CNTFRQ_EL0 回收与 B1/B2/B3 门禁对账）

当前主线推进基线：`5436e72`（后接本 A2 真机投影与 `RAM_Mid0` 修正提交）。

## 最新 CI 与设备状态

- **GitHub Actions**：
  - `TB321FU Preflight Checks`（`5436e72` run `51386178438`）：**completed / success**。
  - `TB321FU UEFI Build`（`5436e72` run `51386178410`）：**completed / success**（含 `Y7FDTBIN v2` LZMA1 + Cyclic 3-RS + Golay24/12 无损编码；`tb321fu-uefi-boot.img` `3,153,920 B`，SHA-256 `8b70309eff43af0cdf0d42b2c9347d34313307c3c8cd1d342dfe31ef84a8419f`）。
  - `TB321FU XNU early-minimal native build`（`7f565b41` run `51354361795`）：**completed / success**，已下载至 `inputs/ci/early-minimal-51354361795/kernel/kernel.macho`（`25,385,920 B`，SHA-256 `0da51ac93a58590f91300e039cb2325b37cffb89bbf20042640c04f584b5de2b`）；主机侧核验 `filetype=2`（`native-only`）且 7/7 `REQUIRED_B1_B2_KERNEL_MARKERS`、`tb321fu_early_psci_reset`、`LowExceptionVectorBase`、`panic_spin_forever` 均已编译入镜像。
  - 既有历史预链接内核 `inputs/ci/prelink-51116968945/kernel/kernel.macho`（`143,278,080 B`，`filetype=12` `MH_FILESET`）构建于 `85a7f78` 之前，**缺失 `mmupre` 与 `armini` marker**，不满足 `verify_final_b3_gates`。
- **真机 S2 零写入实测（`HA25G8YB`，`uefi-51386178410/tb321fu-uefi-boot.img`）**：
  - 执行 `bash scripts/capture_pstore_after_boot.sh --serial HA25G8YB inputs/ci/uefi-51386178410/tb321fu-uefi-boot.img livefdt-v2-r1`：**PASS**（零分区写入、`slot_before=_a -> slot_after=_a`、`boot_completed_after=1`）。
  - 原始 pstore 证据：`logs/livefdt-v2-r1-pstore-20261223T165546Z-43976-11608.raw`（`315,681 B`，SHA-256 `64e44b200ae57de7f5239beab6524d8c365599e490efbb505bfe69b4242f59cd`，只读保留）；另保留 `livefdt-v2-r2`（`315,680 B`）复验。
  - 通过 `Y7FDTBIN v2`（Cyclic 3-RS(255,199) + Golay[24,12,8] + GMD 擦除译码 + LZMA1）从 `pstore` 无损恢复实机 FDT `inputs/livefdt/tb321fu-live-r1.y7fdt`（`1,023,697 B` 原始 FDT，SHA-256 `92868e27549a5d6c1f0a2ae31641a7afb887b61a882763813fde9c1a8872bcd7`）与实测 `inputs/livefdt/tb321fu-cntfrq-r1.json`（`cntfrq_el0_hz = 19200000`）。

## 关键修复与主机侧验证状态

1. **A2（FDT/ADT/DRAM 工具链 — S2 真机实测 PASS）**：
   - `scripts/fdt_dump.py`：新增软判决 GMD 擦除译码，并在解析实机 `/memory` 与 `/reserved-memory` 时安全跳过 Qualcomm ABL 填零占位槽（`/memory[3]` `0xd8800000+0x0`、`demura_region_{0,1}` `0x0+0x0`），保留全部 14 个非零 memory bank（总计 `0x2d1d9e000`，`11.279 GiB`；高位零间隙连续区间 `[0x8c0000000, 0xb00000000)` = `0x240000000` `9.0 GiB`）、GICv3（`0x17100000`/`0x17180000` stride `0x40000`）及 8 核 MPIDR（`0x0..0x700`）。
   - `port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c` 与 `Tools/check-board.py`：依据实机 bank `[6] 0x880000000+0x2f900000` 将 `RAM_Mid0` 从 `0x2FB00000` 修正为 `0x2F900000`，消除真实 2 MiB 硬件空洞越界风险。
   - `port/tb321fu/board.toml`：按实测 `CNTFRQ_EL0` 将 `"timebase-hz=24000000"` 修正为 `"timebase-hz=19200000"`。
   - `scripts/project_live_fdt_adt.py`、`scripts/build_vendor_boot_b.py`、`scripts/build_boot_payload_candidate.py`：新增实机 live-FDT → ADT 投影工具链，已生成并校验 `inputs/livefdt/tb321fu-live.adt`（`17,660 B`，SHA-256 `b0d80818d73dbe2f2ed3f106df0a677576d1739cabdbf1275a193de686a92fbc`，无 768 GiB 占位）。

2. **B1 / B2 与有界自动恢复（S1 主机 Mach-O & ASan/UBSan PASS；UEFI 自动恢复 S2 PASS；XNU 真机 S4 PENDING/BLOCKED）**：
   - `51354361795` `early-minimal` 内核 Mach-O 已实证包含全部 7 项 `XNUMARK1 v2` marker 与 `tb321fu_early_psci_reset`；UEFI `EfiResetCold` 已在 `HA25G8YB` 上多次实测自动回到 `_a`。

3. **B3（最终候选构建 — 当前 BLOCKED，等待单次授权）**：
   - 新生 `prelinked`（`MH_FILESET`）内核需在包含 `85a7f78` 修复的 `main` 上运行 `.github/workflows/macos-kernel.yml`（`stage=prelink`）并复用/下载 `26C5035r` IPSW `kernelcache`，且本机打包 B3 候选还需 `mtools` 与 `TianoCompress`。依据 `AGENTS.md` §4 与硬性禁止约束，未经用户对本次大镜像/预链接 CI 资产操作单独明确授权前，**不得**擅自触发下载 IPSW 或降低 `--stage final` 门禁将 `native-only` 冒充 `prelinked`。

## 唯一主线与下一步

1. 在用户明确单次授权 `.github/workflows/macos-kernel.yml`（`stage=prelink`）复用/拉取 `26C5035r` IPSW 资产并确认主机/CI 侧 `mtools` 与 `TianoCompress` 可用后，生成包含 `85a7f78` B1/B2/PSCI 修复的全新 `prelinked`（`MH_FILESET`）`kernel.macho`。
2. 基于 `inputs/livefdt/tb321fu-live-r1.y7fdt`、`inputs/livefdt/tb321fu-cntfrq-r1.json`、`RAM_Mid0=0x2F900000` UEFI 镜像及新生 `prelinked` 内核运行 `build_boot_payload_candidate.py --stage final`，产出首个通过全部 B3 门禁的零写入 `fastboot boot` 最终候选并执行 S4 真机验证。

---

# 历史执行快照（2026-12-23 13:50 +0800）

此前 HEAD：`e5e1eab0342a451934343ed47f7fdbd3c9e316df`。

- XNU native run `51242406408` 已真实执行编译，但失败。失败点并非缺少内核源码或编译器：第一次 bootstrap 链接缺少 `_corecrypto_kext_start` 是预期的编译记录生成阶段；随后 CoreCrypto 两个 archive 均构建成功（529 个 C 源文件、0 failures）。最终第二次 XNU 构建被上游脚本的安全前置条件拒绝：`XNU_BOOT_PROGRESS=1` 要求同时启用已审计 UFS、owner-root audit 和 source-corecrypto；而 `xnu-early-minimal` 明确禁用 UFS/owner-root，因此 profile 配置自相矛盾。
- 已修复：`profiles/xnu-early-minimal/configs/xnu-early-minimal.config` 将 `CONFIG_XNU_BOOT_PROGRESS` 设为 `n`；`tools/ci_kernel.py` 的 profile 校验同步要求该存储依赖的 boot-progress 子系统关闭，但仍强制保留 `XNU_TB710FU_EARLY_LOG=1`；README 解释二者区别。三个提交依次为 `86a52b3b`、`cdc8e6d2`、`e5e1eab0`。
- 新 XNU native run `51259877259` 已由修复后的 HEAD 触发，当前 `pending`，尚无 job 日志或产物；不能判定 PASS。
- UEFI INF 修复后的 run `51242048628` 第一次尝试未得到有效构建（firmware job cancelled）。已重跑该 firmware job（attempt 2），目前 run 为 `pending`，尚无 job 日志或产物；不能判定 PASS。
- XNU 失败 artifact 已下载并检查：CoreCrypto 两个 archive 构建报告均显示 529 C sources、0 failures；原始失败是 profile 将 storage-dependent boot-progress 与 headless/no-UFS 组合。artifact 不包含有效 `kernel.macho`，不可注册为启动组件。
- Preflight run `51242406281` 仍为此前的 SUCCESS，但不覆盖上述编译失败，也不代表设备启动。
- 未下载 IPSW、KDK、rootfs 或其他大型系统资产；未连接/重启设备，未执行 ADB/Fastboot，未写入分区。

## 当前唯一主线

1. 等待并检查 XNU run `51259877259` 与 UEFI run `51242048628` attempt 2；只在真实 build step 成功、产物存在且 provenance/SHA-256 一致时登记构建 PASS。
2. 若 XNU 再失败，按新的首个真实失败点继续最小修复；不要为了让 CI 变绿而启用 UFS/owner-root，也不要把 native-only 当作 prelinked kernel。
3. 两项构建都通过后，再从用户本地六组件 SHA-256 缓存生成启动候选；不得重复下载 system-root 等大体积资产。
4. 只有候选校验、A2/B1/B2 硬件证据门槛及自动恢复门槛全部通过，并经用户授权后，才考虑零分区写入的临时启动。禁止 flash/erase/分区写入。

---


状态快照：2026-12-23 组件化产物与缓存基线完成后。
当前执行代码基线（不含本交接快照提交）：b061e62b132d34573053755af08f53de519ab016。

## 当前状态摘要

## 2026-12-23 latest execution snapshot

- 当前 main HEAD：`b061e62b132d34573053755af08f53de519ab016`。
- UEFI INF 修复：`e4f4a5116cfc88222b172f79983229a90cb331cf` 已将非法的 `[Constructor]` section 改为 `[Defines] CONSTRUCTOR = ...`。修复后 UEFI Actions run `51242048628` 已创建，但最新查询仍为 `queued`，尚无构建日志/产物，不能判定 PASS。
- Preflight：`51242406281` 对 `b945c3d91667e27cc4361407e33102f21b6c2feb` 完成 SUCCESS；所有步骤 PASS，包括 harness、component cache、candidate builder syntax、ADT/FDT/DRAM、CPU/timebase、UEFI board checks、ASan/UBSan PSCI/ramoops/input tests、XNU marker/parser tests、pinned UniXNU profile config 和 shell syntax。
- XNU native-only：为明确 native-only 的验收证据，在 `port/tb321fu/profiles/xnu-early-minimal/README.md` 增加了产物与 provenance 验收要求（commit `b945c3d9`），触发 XNU workflow run `51242406408`；最新状态 `pending`，尚无 job/日志，不能判定 kernel build PASS。该 workflow 的构建命令为 `ci_kernel.py native --device profiles/xnu-early-minimal`，使用 `--skip-prelink`，不下载 IPSW/kernelcache。
- 启动候选：`scripts/build_boot_payload_candidate.py` 当前明确把输出标记为 `candidate_class=provisional-host-verified-not-for-device`、`device_boot_allowed=false`，并保留 A2（DRAM/ADT 与 ramoops 映射）、B1/B2（XNU entry/early-log）阻塞项。即使候选能在主机生成，也不得用于设备启动，必须先解决这些阻塞并重新构建。
- 自动恢复：源码具备 UEFI ResetSystem/PSCI SYSTEM_RESET、XNU early trap/panic SYSTEM_RESET 和阶段检查点机制；但 `tb321fu-early-reset=1|2` 检查点复位是 opt-in。源码/host tests 不等于端到端 USB 自动恢复已验证。RECOVERY.md 已修正文案：长按电源键属于人工紧急恢复，不满足无人值守自动恢复门槛。
- 设备安全：本轮没有连接设备、执行 ADB/Fastboot、重启或写入分区；未下载 IPSW、KDK、rootfs 或其他大型资产。
- 唯一下一步：等待 UEFI run `51242048628` 和 XNU native run `51242406408` 完成；读取 job logs 与 artifacts，分别确认真实编译结果。UEFI 若失败，按首个实际编译错误最小修复；XNU 若成功，再决定下一阶段候选依赖，不能越过 A2/B1/B2 安全门槛。


## 2026-12-23 build-gate revalidation

- 最新主线提交：`e4f4a5116cfc88222b172f79983229a90cb331cf`，修复 `Tb321fuResetSystemLib.inf` 中非法的 `[Constructor]` section，改为 EDK II INF 规范的 `[Defines] CONSTRUCTOR = Tb321fuResetSystemLibConstructor`。
- 修复前 UEFI Build run `51240829127` 在 `Build TB321FU source-only UEFI firmware` 阶段失败，日志明确报 `Constructor is not a valid section name`。这是 INF 解析错误，不是固件成功证据。
- 最新 Preflight run `51240829181` 对提交 `4ac78d6247f684b4880e1194462e07ba5aabb404` 全部 PASS，包含 component-manifest builder syntax check、组件缓存测试、ADT/FDT、CPU/timebase、PSCI/ramoops/XNU early-log、UniXNU config 与 shell syntax。
- INF 修复已提交到 main，但该 GitHub API 提交未触发新的 Actions run；因此修复尚未由固件构建器验证。必须在 GitHub Actions 中对 UEFI Build workflow 使用最新 main 手动重跑，确认 source-only build 与 LZMA variant 结果。
- 当前没有可确认的 XNU native build PASS；旧 native run `51234593181` 未提供已完成的成功 job 证据。需要在修复后的主线提交上执行/重跑 native-only XNU workflow，且不得启用 strict prelink 或触发 IPSW/KDK/kernelcache 大型下载。
- 完整 boot candidate 尚未由本地六组件缓存实际生成；CI Preflight 只验证打包器语法和组件工具测试。候选必须另行生成并核对六项组件来源、大小、SHA-256、输出 SHA-256 与 96 MiB ABL 限制。
- 自动恢复目前只有源码/设计层证据。候选生成后必须静态确认 UEFI 超时/异常及 XNU early exception/panic/checkpoint 均有有界 PSCI SYSTEM_RESET 回 Android USB 可识别状态，再由本地主机校验后执行既有授权范围内的零写入 `fastboot boot`。未满足前不得上机。
- 本次仅修改仓库 INF 与交接文档；未下载大型系统资产、未连接/重启设备、未执行 fastboot、未写入任何分区。


- 本轮新增组件化构建产物规范：[docs/COMPONENT_ARTIFACTS.md](docs/COMPONENT_ARTIFACTS.md)。
- 新增本地工具：[port/tb321fu/tools/component_bundle.py](port/tb321fu/tools/component_bundle.py)，支持独立登记/更新 UEFI、UEFI FD、UEFI DTB、XNU kernel、system-root、Data seed、ADT 和 boot-config；按 SHA-256 内容寻址缓存；验证文件大小与哈希；将选定组件 materialize 到 staging 目录。
- 缓存默认目录为仓库根目录 `.local/tb321fu/`，已加入 Git 忽略规则。系统镜像、Data seed 和其他大型/私有资产不会提交到仓库。
- 已将组件化原则写入 [docs/DEVELOPMENT_PRINCIPLES.md](docs/DEVELOPMENT_PRINCIPLES.md)，并在 README 文档导航中加入组件规范。
- `scripts/build_boot_payload_candidate.py` 已接入组件清单模式：`--components-manifest .local/tb321fu/manifest.json` 会自动解析 UEFI、packed vendor_boot_b、vendor report、prelinked kernel、ADT、Data seed 六项输入，校验 SHA-256/文件大小/board/profile/artifact_type，并将组件版本和哈希写入候选 manifest。旧逐路径模式保留兼容。
- 当前构建工作流原本已分离：UEFI、XNU kernel、macOS userdata 各自独立构建。system-root 当前由 macOS userdata 工作流构建，Data seed 是另一个组件；修改内核或 UEFI 不应触发重新获取 system-root。
- 本轮未下载 IPSW/rootfs/KDK 或其他大型资产；未执行 ADB/Fastboot、设备启动、重启或任何分区写入。
- system-root 不进入 fastboot boot v4 候选包；它仍作为独立系统卷资产缓存，避免每次内核/UEFI 更新都重打包大镜像。

## 本轮验证

- GitHub Actions Preflight：[run 51237759467](https://github.com/ainexur68/y700-macos/actions/runs/51237759467)，对应 HEAD `4ac5ef20`，整体 SUCCESS。
- 新增的 `test_component_bundle.py` 在 Preflight 中执行并 PASS；覆盖 add/verify/materialize、内容更新保留旧对象、哈希损坏、board mismatch、缓存路径逃逸等情况。
- Preflight 其余既有检查也全部 PASS，包括 harness、ADT/FDT、CPU/timebase、UEFI board/memory、PSCI/ramoops/XNU early log、UniXNU configure 和 shell syntax。
- UEFI Build run 51237701940（HEAD `5221048f`）仍 pending，尚无 job 结果；旧 UEFI run 51235617147（HEAD `6cd04ab0`）仍 in progress。它们不影响本轮组件缓存 Preflight 结论。
- XNU native run 51234593181 已 cancelled，不能作为 kernel build PASS 或 FAIL 证据。

## 组件缓存使用入口

从仓库根目录执行：

```bash
python3 port/tb321fu/tools/component_bundle.py add --manifest .local/tb321fu/manifest.json --name uefi --file <UEFI启动镜像> --version <构建版本> --source-commit <仓库commit>
python3 port/tb321fu/tools/component_bundle.py add --manifest .local/tb321fu/manifest.json --name kernel --file <kernel.macho> --version <native-only或prelinked版本> --artifact-type <native-only或prelinked>
python3 port/tb321fu/tools/component_bundle.py add --manifest .local/tb321fu/manifest.json --name system-root --file <userdata-root.img> --version macos-27.3-26C5035r
python3 port/tb321fu/tools/component_bundle.py verify --manifest .local/tb321fu/manifest.json
python3 port/tb321fu/tools/component_bundle.py materialize --manifest .local/tb321fu/manifest.json --output .local/tb321fu/staging
```

第一次登记某组件会复制进本地缓存；以后只需登记发生变化的组件。更新同名组件不会删除旧 SHA-256 对象。system-root 只在首次准备或系统版本变化时获取。

## 本轮打包器集成状态

- 新入口：`python3 scripts/build_boot_payload_candidate.py --components-manifest .local/tb321fu/manifest.json --mode embed --output-dir .local/tb321fu/candidates/current`（另需 mtools 与 TianoCompress）。
- 清单必须有 `uefi`、`vendor-boot`、`vendor-report`、`kernel`、`adt`、`data-seed`；kernel 必须标记 `artifact_type=prelinked`。vendor report profile 必须与 bundle profile 一致。
- 构建器只在本机读取本地缓存，不下载文件、不执行设备命令；输出仍标记为 host candidate，不等同于真机启动通过。

## 下一步唯一建议

在用户本地有齐全的六项缓存组件后，执行一次 `--components-manifest` 主机侧构建，并核对候选 manifest 的组件来源和输出 SHA-256；如本地尚未登记 vendor_boot/vendor-report，只需从现有已生成产物登记这两项，不需重建系统镜像。随后再把 `build_vendor_boot_b.py` 的上游输入（stock vendor_boot、prelinked kernel、Data seed）也接入清单模式，但它当前 synthetic DTB 路径仍 fail-closed，不能因此声称可重新生成完整 vendor payload。

## 历史交接

此前详细的 Y7-ADT / Y7-MEM / Y7-PSCI / Y7-LOG / Y7-XNU 技术状态快照见 [docs/archive/HANDOFF-20261223-pre-review.md](docs/archive/HANDOFF-20261223-pre-review.md)。该归档用于追溯；其中旧 HEAD、旧 CI run 和旧“下一步”不覆盖本文件当前快照。
