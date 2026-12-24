# S4 独立恢复夹具设计约束

> 状态：设计规格草案；未采购、未组装、未连接 TB321FU、未进行硬件验证。本文不授权任何分区写入或 EDL 下载操作。

## 1. 目标

为无人值守 XNU 临时启动建立一条不依赖目标平板 Android、UEFI、XNU、ADB、Fastboot 或 USB CDC 软件栈的主机控制恢复路径。夹具必须能在目标系统完全失去响应时，由主机控制执行外部电源/实体按键动作，并通过独立 USB 观测确认设备重新进入可识别的硬件恢复状态。

## 2. 最低硬件组成

- **独立控制器**：具有唯一硬件序列号/设备 ID，通过独立 USB 连接到测试主机；控制器自身不能依赖被测平板供电或运行。
- **实体按键执行器**：可独立按压/释放电源键与音量 + 键；必须有机械行程/最大按压时长限制，断电或控制器复位时自动释放。
- **USB-C 数据/供电隔离控制**：可独立断开/接通被测设备 VBUS 与 USB 数据线；供电电压、电流和过流保护必须符合设备及线缆规格。不得向主机 USB 端口反向供电。
- **独立观测**：主机另行记录设备 USB PnP 完整实例路径、父设备链、VID/PID、接口和枚举时间线；控制器连接不能与被测设备 USB 数据链路混淆。
- **安全默认态**：控制器失联、进程崩溃、超时或命令校验失败时，释放全部按键、关闭可控 VBUS、停止重复动作；禁止自动进入 Firehose 下载或写入模式。

## 3. 建议控制协议（仅设计，不代表现有硬件支持）

主机到控制器采用带序号、超时和响应校验的本地串口/USB HID 协议。最小命令集：

| 命令 | 行为 | 安全约束 |
|---|---|---|
| `IDENTIFY` | 返回控制器型号、固件版本、唯一 ID | 不触碰被测设备 |
| `STATUS` | 返回 VBUS、数据开关、按键释放状态、故障状态 | 只读 |
| `ALL_RELEASE` | 释放电源键/音量键 | 任意时刻可执行 |
| `USB_ISOLATE` | 断开被测设备 USB VBUS 与数据 | 不影响控制器自身 USB |
| `BUTTON_PULSE` | 对指定按键执行有上限的按压脉冲 | 白名单按键；硬件限时；禁止连续无限按压 |
| `USB_CONNECT` | 接通经限流保护的设备 USB 链路 | 只有电气自检 PASS 后允许 |

禁止提供 `FLASH`、`ERASE`、`PROGRAM`、`FIREHOSE`、`RAWPROGRAM`、`PATCH` 等命令。控制器固件不应实现这些功能。

## 4. TB321FU EDL 研究线索

- 公开社区资料报告 TB321FU 关机后按住音量 + 并连接 USB 可进入 Qualcomm EDL；这属于人工实体按键操作，不是当前已验证的无人值守控制方案。参考：[MONE FIERA](https://note.com/forsaken_love02/n/n088953566fb2)、[DroidWin](https://droidwin.com/unbrick-lenovo-legion-y700/)。
- EDL 的 `VID_05C6&PID_9008` 只能作为枚举线索；必须使用完整设备实例路径、父子关系、控制器时间戳和目标设备身份记录完成关联。不能仅凭 PID 将设备认定为 TB321FU。
- 本规格不包含拆机、短接主板 test point 或接触未知焊盘的步骤。未经可靠板级资料和风险评审，不得尝试此类操作。

## 5. 一次只读恢复预检的成功判据

1. 主机确认独立控制器 ID 与固件版本；控制器与目标设备身份分别记录。
2. 证明控制器可按主机命令释放所有按键、隔离/接通 USB，并且所有动作均有超时和安全默认态。
3. 使用已审查的实体按键/供电序列使目标设备进入 EDL BootROM；只等待 USB 枚举，不启动 QFIL Download、Firehose 或任何写入操作。
4. 通过完整 PnP 实例、父设备链、出现时间、USB 描述符和只读 BootROM 握手，把 EDL 接口与本次目标 TB321FU 关联。
5. 确认目标存储未发生写入；保存原始主机日志、控制器日志、设备实例指纹与 SHA-256。
6. 由人工审阅原始证据后，才允许生成 `independent-recovery-preflight.json` 和对应结构化 evidence JSON。

## 6. 失败条件

- 控制器身份不稳定、无法释放按键、USB 过流/反向供电、动作超时、设备身份关联不唯一、BootROM 握手失败或出现任何写入迹象。
- 任一失败均将预检标记为 BLOCKED；不允许自动切换到 QFIL 下载、刷写、擦除、切槽或其他恢复写入。

## 8. 可采购器件候选（资料审查阶段，非最终 BOM）

以下仅是基于厂商公开资料筛出的候选器件，未完成原理图、电气计算、PCB、采购或实测，不代表可直接连接平板。

### 8.1 控制 MCU

- **RP2040 / Raspberry Pi Pico**：官方资料确认具备 USB 1.1 device/host 控制器与 PHY、GPIO、UART、SPI、I2C，适合承担主机侧命令接收和 GPIO 控制原型。[RP2040 规格](https://www.raspberrypi.com/products/rp2040/specifications/)；[Pico 数据手册](https://pip-assets.raspberrypi.com/categories/610-raspberry-pi-pico/documents/RP-008307-DS-2-pico-datasheet.pdf)。
- 角色限定：Pico 仅作为独立控制器，通过自己的 USB 连接测试主机；被测平板数据仍由主机另一独立 USB 端口连接。不能把 Pico 的 USB 能力误当作已实现的双 USB 透明桥。
- 身份要求：必须在固件/硬件中提供稳定、可核验的控制器 ID；不能只用可随意修改的 USB 产品字符串。RP2040 方案的身份根尚未确定，因此目前只是 MCU 候选，不是通过门槛的控制器方案。

### 8.2 独立硬件按键脉冲限时

- **74HC221 / 74HCT221**：Nexperia 将其定义为双路 non-retriggerable monostable；输出脉冲由外部 R/C 设定，触发后不因后续输入变化而延长。[Nexperia 产品说明](https://www.nexperia.com/products/analog-logic-ics/logic/specialty-logic/multivibrators/serie/74hc221-74hct221)；[TI 数据手册](https://www.ti.com/lit/ds/symlink/cd74hc221.pdf)。
- 初步分配：两个单稳态通道分别限制 Power 与 Volume+ 执行器的通电时长。MCU 只产生触发沿，不能持续拉长执行器按压。
- 仍需验证：R/C 公差、供电与温度变化、上电状态、触发输入长期保持、复位优先级、MOSFET/驱动器关断行为。74HC221 的逻辑输出不能直接驱动电磁执行器；需单独设计驱动和续流/浪涌保护。
- 不采用可重触发 74HC123 作为最终独立硬限时器；其重复触发可能延长脉冲。[TI CD74HC123 说明](https://www.ti.com/product/CD74HC123)。

### 8.3 USB VBUS 电源开关

- **TPS25947**：TI 标注其为 2.7–23 V、最高 5.5 A eFuse，具备反向电流阻断、过流/过压保护、可调限流和 EN/UVLO 控制；可作为独立 VBUS 开关的候选。[TI 产品页](https://www.ti.com/product/TPS25947)；[数据手册](https://www.ti.com/lit/ds/symlink/tps25947.pdf)。
- **TPD3S014**：TI 将其定位为 USB host 端口的限流开关与 D+/D− ESD 保护器件，支持反向电流阻断；公开应用示例的 USB 2.0 设计电流为 500 mA。[TI 产品页](https://www.ti.com/product/TPD3S014)；[数据手册](https://www.ti.com/lit/ds/symlink/tpd3s014.pdf)。
- 初步判断：TPD3S014 的 500 mA USB 2.0 设计边界可能不足以覆盖平板启动/恢复瞬态，不能未经测量直接选用；TPS25947 电流能力更高，但需要按 USB 主机供电规范、线缆额定值和目标实测电流设置限流，不能把器件 5.5 A 上限当作允许向平板供电的目标值。
- 电路必须验证 VBUS 关闭时无反向供电，打开时无过冲/过流；USB D+/D−、GND 和 USB-C CC 连接必须按所用线缆与 USB 角色正确布线。不能在未验证 CC/PD 行为前假设 USB-C 端口可以仅切断 VBUS 而保持所有模式正常。

### 8.4 目前不能定 BOM 的原因

1. 尚无 TB321FU EDL/恢复状态的 VBUS 电流测量。
2. 尚未确定最终使用 USB-A 到 USB-C 还是 USB-C PD 主机链路，以及 CC/PD 处理方式。
3. RP2040 控制器身份根、实体按键执行器机械结构和 74HC221 R/C 组合尚未完成安全审查。
4. 没有示波器/电流探头测得的启动瞬态、VBUS 断开/恢复波形和实体按键释放时间。

因此本节只能作为下一阶段设计输入；在完成测量与电气评审前，不采购、不制作、不连接 TB321FU，也不把该方案标记为独立恢复通道 PASS。

## 7. 当前状态

- 现有仓库只有软件侧 proof 校验器和 PnP/CDC 监测器；没有可调用的独立电源/按键控制器接口。
- 用户设备当前 USB 离线，无法从本会话读取控制器、USB 实例或设备状态。
- 因此本规格只定义后续硬件接口，不构成恢复通道已存在、已验证或可以安全启动的结论。

