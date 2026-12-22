# EP-3：Core Hardware Driver Stack

**目标**：建立可独立启停、依赖明确、失败可降级的核心驱动栈。依赖 EP-1 资源契约和 EP-2 XNU/IOKit 接口，可用版本化 stub/mock 并行推进。

## 范围与优先级
**基础启动**：GOP/Framebuffer（先稳定 UEFI 输出）、USB Host/Device/CDC、UFS/Block、Touch/Input、电源/thermal 基础读取。  
**性能体验**：Adreno 750/GMU/firmware/Metal、原生 DPU、Audio DSP/codec、Wi-Fi/BT、Sensors。  
**增强**：Camera/ISP、高刷新率、深度休眠、完整 DVFS、双 Type-C 高级功能。

## 每个驱动必须交付
硬件型号和 board resource manifest；MMIO/IRQ/clock/reset/power/DMA 资源；初始化前置条件/依赖版本；firmware/calibration 清单/哈希/许可；IOKit/provider 接口；enable/disable/defer 开关；超时、错误回滚和 fallback；host unit/mock/protocol tests；日志和功能验收方法。
Linux driver 不得机械整体移植。未经审查固件不得默认加载。可能破坏 XNU 启动稳定性的驱动默认关闭或延迟启用。

## 所有权、验证、验收
EP-3 owner 管理独立驱动目录和 firmware manifest；文件清单领取时按真实仓库树确认。不得修改 EP-1 资源生产者、EP-2 通用 VM/scheduler/IOKit 核心或 EP-4 APFS/rootfs。
验证资源合法性、初始化顺序、固件哈希/版本、失败/超时/禁用路径、驱动匹配生命周期和组合启动稳定性。驱动加载/枚举不等于用户可用。
验收：无隐式关键依赖；失败可降级；首轮最小驱动集确定；核心模块有 host tests 和集成接口。排除未经授权寄存器/分区写入、私有固件外传、强制所有驱动进入首次启动。
