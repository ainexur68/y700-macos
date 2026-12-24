# 主机恢复控制器软件契约（实验性）

> 状态：协议/日志结构草案。当前没有兼容的实体控制器、硬件驱动或真实设备预检记录。本契约不授权真机启动，也不生成独立恢复 proof。

## 1. 边界

scripts/recovery_controller_contract.py 只校验控制器 trace 的结构、命令白名单、事件顺序和按键脉冲上限。它不连接 USB/HID/串口，不执行实体按键，不控制 VBUS，不识别真实设备，也不验证日志来源。即使 simulated=false，输出仍只能是 STRUCTURALLY_VALID，绝不输出硬件 PASS 或 proof-eligible。

独立恢复 proof 的既有门禁 scripts/verify_independent_recovery.py 仍要求真实主机控制器采集的证据，并需人工审阅。不得把本契约的结构校验结果转换成 proof。

## 2. Trace 格式

顶层字段：schema_version=1、明确的 simulated 布尔值、device_model=TB321FU、目标设备实例指纹、控制器身份（唯一 ID、型号、固件版本、控制器 USB 实例）及 events 数组。

每个事件包含严格递增的 sequence、单调不减的 elapsed_ms、action 和布尔 ok=true。允许动作仅为：

- IDENTIFY、STATUS：识别控制器和只读状态采样。
- ALL_RELEASE：释放全部实体按键，必须作为 trace 最后事件。
- USB_ISOLATE、USB_CONNECT：隔离/恢复被测设备 USB 链路。
- BUTTON_PULSE：仅允许 power 或 volume_up，单次最长 1500 ms；必须发生在 USB 隔离期间，并在 USB 恢复前释放按键。

其他命令（尤其 FLASH、ERASE、PROGRAM、FIREHOSE、RAWPROGRAM、PATCH）一律拒绝。协议设计还要求硬件独立限时与断电自动释放；仅由软件记录 duration 不足以证明硬件限时有效。

## 3. 验收和后续接入条件

1. 模拟 trace 仅用于单元测试，不可满足真机门槛。
2. 实体控制器适配器需另行实现，具备不可伪造的设备身份/固件身份、命令应答、超时、故障默认态和独立电源/USB 观测。
3. 在任何真机使用前，需审查电气设计、验证断电/失联时按键释放和 VBUS 安全态，并通过真实目标设备的只读身份关联。
4. 必须保留控制器原始日志、主机 PnP 原始日志和 SHA-256；人工审阅后才可形成既有 recovery proof。
5. 在实体控制器、可信身份链与真实预检均缺失时，S4 保持 BLOCKED。
