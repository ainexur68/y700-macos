# T2 Mailbox 协议边界审查报告

- **任务**：`T2 — mailbox 协议边界审查（P0，先审查后改代码）`，见 `docs/AGENT_EXECUTION_PLAN.md` §3。
- **基线**：`main`，T1 本地提交 `f2743ed945438d38a7f4ec8a58670514831a3379`（`origin/main` 仍为 `d7ef63c`，T1/T2 均未 push）。
- **证据等级**：本报告为源码审查 + 主机侧测试（S0/S1）；不含 TB321FU 新固件构建或设备启动证据。当前实机证据边界仍为 `HANDOFF.md` 所载阶段 2B `device-UEFI-verified`（payload/启动项层），不升级为 DarwinBoot/XNU。
- **安全状态**：未运行任何设备命令，未修改板级地址或内存窗口，未下载/刷写任何镜像。

---

## 1. 结论摘要

1. **64 MiB 是唯一有源码依据的权威窗口**：`MemoryMapLib.c` 将 `Payload_Reserved` 定义为 `base=0xAC400000, length=0x04000000`（`EfiReservedMemoryType`），`check-board.py` 强制校验该精确值；BootShim producer 也固定目标 `0xAC400000` 且拒绝超过 `0x04000000` 的传输。旧 `0006` consumer 允许 `256 MiB` 且不校验 `Start/End` 落在保留窗口内，属于**边界不一致缺陷**，已按收紧方向修复；**不扩大窗口**。
2. **旧 consumer 存在未校验指针解引用（P0）**：旧条件仅要求 `Mailbox[1] != 0` 后就对 `Mailbox[1]` 执行 `CompareMem("UNXNFAT1")`，未验证 `Mailbox[1]` 是否位于保留窗口内，也未验证 `Mailbox[1] + Mailbox[2]` 是否越界。损坏/陈旧 mailbox 可导致任意物理地址读取或异常。
3. **旧 consumer 对 chunk table 仅校验 chunk 0（P1）**：`ReadPackedChunk(0)` 在发布块设备前执行，其余 chunk 在块读取时延迟校验；旧检查不拒绝 chunk 重叠、乱序或重复，且不检查 `mChunkCount <= 1024` 的 producer 上限。已改为发布前对所有表项做范围、长度、顺序/非重叠校验，并对 1024 chunk / 1 GiB logical 上限显式检查。
4. **已修复范围（`0006` patch）**：mailbox 窗口 containment + 8 字节对齐 + 64 MiB 上限 + 先验证范围再检查 payload magic；packed 表全量校验；显式 chunk 数上限；保留 `/chosen` FDT 回退旧行为（仅在 magic 存在但校验失败时增加拒绝日志）；补充分配失败日志与 `mScratch` 释放后置空。
5. **未在本任务修复的残余风险**：BootShim producer 不清理陈旧 mailbox、仅信任最后一条 chunk 表项、不校验 ARM64 `image_size` 与 payload 源边界；ABL 对 `0xAC400000..0xB03FFFFF` 的保留缺少可复核的干净 FDT/UEFI memory map 证据。详见 §6。
6. **主机侧负向测试可重复**：新增 `tests/test_mailbox_bounds.py`，覆盖 57 项 mailbox/packed 边界断言；`0006` 新补丁已对固定基线（base hash `cd2a9e0` / `f4dab2d`）验证 `git apply --check` 通过。

---

## 2. 审查范围与源码依据

| 组件 | 路径 / 来源 | 固定基线 | 关键位置 |
| --- | --- | --- | --- |
| BootShim producer | `port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch`（改 `BootShim/BootShim.S`） | `uefi-sheng@66421cb7bb5694843aec8de1ca3d1de4c20cca38`，base patch index `5a41cc1` | patch 行 100–172（`_PublishPayload`） |
| RamDisk consumer | `port/tb321fu/firmware/patches/0006-unixnu-ramdisk-embedded-payload-mailbox.patch`（改 `UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.c/.inf`） | `UniXNU@0c1bac3d51a3009dca1708b15a5198f4b43d057a`（CI pin；patch 亦为上游 `400ef2f6` 回移） | base blob `cd2a9e0`；收紧后 blob `7eba174` |
| 板级内存映射 | `port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c` | 仓库当前 | 行 33–36（mailbox）、行 49–51（payload） |
| 板级内存映射校验 | `port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Tools/check-board.py` | 仓库当前 | 行 42–51 精确值；行 38–41 全局不重叠 |
| Payload packer / decoder | `scripts/build_boot_payload_candidate.py` | 仓库当前 | 行 32–39 常量；行 171–213 `unxNfat1_encode/decode`；行 242–285 `build_embed_candidate` |
| FAT 主机检查器 | `port/tb321fu/tools/check_payload_fat.py` | 仓库当前 | 仅检查 FAT 几何与短名片段，不解析 `UNXNFAT1`/mailbox |
| 候选构建脚本 | `scripts/build_embed_probe_candidate.py`、`scripts/build_embed_hold_candidate.py` | 仓库当前 | 校验 UEFI SHA-256、payload/FAT 哈希、packed round-trip、manifest |
| 主机侧边界测试 | `tests/test_mailbox_bounds.py` | 本轮新增 | 协议模型 + 源码一致性 + malformed fixtures |

> 说明：本地 `upstream/UniXNU` 为浅克隆 `f6d2ecb`，其 `UniXNURamDiskDxe.c` 与补丁目标 blob `fb997ce` 一致；为验证补丁基线，已通过 `git apply -R` 还原出 `cd2a9e0` 基线副本并重新正向应用新补丁，文件与 `.inf` 哈希均与预期一致。上表引用的是补丁目标固定提交与源码位置。

---

## 3. 协议字段对照表

### 3.1 Mailbox 页（固定物理地址 `0xA70FF000`，1 页）

| 偏移 | 字段 | 宽度 | BootShim producer | MemoryMap | UniXNURamDiskDxe consumer（收紧后） |
| --- | --- | --- | --- | --- | --- |
| `+0x00` | magic | u64 | 写入 `0x314B44524E584E55`（ASCII `UNXNRDK1`） | `Mailbox_Reserved`（`0xA70FF000`, `0x1000`, `Reserv`=`EfiReservedMemoryType`） | 必须相等；不等则视为未命中并走 `/chosen` 回退 |
| `+0x08` | payload base | u64 | 固定写入 `0xAC400000` | `Payload_Reserved` 起始 `0xAC400000` | 必须 `base >= 0xAC400000`、`base < 0xB0400000`、8 字节对齐 |
| `+0x10` | payload length | u64 | 写入 page-rounded 传输长度（`round_up(last_offset+last_len, 4096)`）；要求非零且 `<= 0x04000000` | `Payload_Reserved` 长度 `0x04000000`（64 MiB） | 必须 `>= 24`（`PACKED_HEADER_SIZE`）且 `length <= 0xB0400000 - base`（隐含 `<= 64 MiB`，溢出安全） |
| `+0x18` | FD source x1 | u64 | 诊断快照写入（`str x1, [x14,#0x18]`） | 同页保留 | 不读取 |
| `+0x20` | `_Head` 地址 | u64 | 诊断快照写入 | 同页保留 | 不读取 |
| `+0x28` | ARM64 `image_size` | u64 | 诊断快照写入 | 同页保留 | 不读取 |
| `+0x30` | payload 首 8 字节 | u64 | 诊断快照写入 | 同页保留 | 不读取 |
| 其余 | 未用 | — | 不清零（见 R3） | 同页保留 | 不读取 |

说明：consumer 在通过窗口范围校验后才对 `base` 执行 `CompareMem(..., "UNXNFAT1", 8)`；旧实现先检查 `Mailbox[1] != 0` 即解引用，已修复。

### 3.2 `UNXNFAT1` packed 头（24 字节，little-endian）

| 偏移 | 字段 | 类型 | Packer 写出 | Consumer 校验（收紧后） |
| --- | --- | --- | --- | --- |
| `0x00` | magic | `char[8]` | `UNXNFAT1` | 必须相等；否则 raw FAT 路径（mailbox 路径下已在 mailbox 校验阶段要求相等） |
| `0x08` | logical bytes | u64 | FAT 总字节数，要求 `>0`、`%512==0`、`<=1 GiB` | `>0`、`<=1 GiB`、`%512==0` |
| `0x10` | chunk size | u32 | 固定 `0x00100000`（1 MiB） | 必须等于 1 MiB |
| `0x14` | chunk count | u32 | `ceil(logical / 1 MiB)`，隐含 `<=1024` | 非零、`<=1024`、等于 `ceil(logical/1 MiB)` |
| `0x18` | chunk table | `count × {u32 offset, u32 length}` | offset 从 `24 + count*8` 起顺序追加；length 为 Tiano 压缩长度 | 表尾 `24 + count*8 <= source_bytes`；逐项校验见下 |
| `table_end` | chunk payload | bytes | 每块压缩数据后补 0 至 8 字节对齐 | 由每项 `offset/length` 定位；允许块间 gap/8 字节对齐填充 |

### 3.3 Chunk 表项校验对照

| 检查项 | 旧 consumer | 新 consumer（本轮） |
| --- | --- | --- |
| `Index >= mChunkCount` | `ReadPackedChunk` 内拒绝 | 保留 |
| `offset < 24 + count*8`（指向 header/table） | 每个被读取的 chunk 内检查 | 发布前 `ValidatePackedTable` 对全部表项检查 + 读取时防御性保留 |
| `length < 8` | 同上 | 发布前全量检查 + 读取时保留 |
| `offset + length > source_bytes`（64 位求和） | 同上 | 发布前全量检查 + 读取时保留；防 32 位加法溢出 |
| chunk 重叠 / 重复 / 乱序 | **不检查** | `offset >= previous_end`，拒绝重叠、重复、乱序（允许 gap）；与 producer 假设“最后一项为传输末尾”一致 |
| `chunk_count` 上限 | 仅由 geometry 公式间接限制 | 显式 `0 < count <= 1024` |
| 截断压缩数据 | `GetInfo` 返回错误 → `EFI_COMPROMISED_DATA`；`Decompress` 错误返回 | 保留；`GetInfo` 的 `DestinationBytes` 必须等于 `min(1 MiB, logical - index*1 MiB)` |
| 解压输出长度 | 每块 `DestinationBytes == Expected` | 保留 |
| 分配失败 | chunk cache 为 NULL 静默返回；scratch 失败返回 `EFI_OUT_OF_RESOURCES` | 均返回失败并增加 DEBUG 日志；`mScratch` 释放后置 NULL |
| 未知版本 / 字段布局 | 无显式 version 字段，仅靠 magic + `chunk_size` + geometry 约束 | 保持现状并记录为 R6；`chunk_size != 1 MiB`、count/geometry 不符均拒绝 |

### 3.4 内存窗口与相邻区域（`MemoryMapLib.c`）

| 区域 | 地址范围 | 大小 | MemoryType / 属性 | 来源 |
| --- | --- | --- | --- | --- |
| `FD_Reserved` | `0xA7000000..0xA70FEFFF` | `0xFF000` | `BsData` / `WRITE_BACK` | 行 32 |
| `Mailbox_Reserved` | `0xA70FF000..0xA70FFFFF` | `0x1000` | `Reserv`（`EfiReservedMemoryType`）/ `WRITE_BACK` | 行 33–36 |
| `UEFI_FD` | `0xA7100000..0xA73FFFFF` | `0x300000` | `BsData` / `WRITE_BACK` | 行 37 |
| `Ramoops_Reserved` | `0xAC300000..0xAC3FFFFF` | `0x100000` | `Reserv` / `WRITE_BACK_XN` | 行 48 |
| `Payload_Reserved` | `0xAC400000..0xB03FFFFF` | `0x04000000` (64 MiB) | `Reserv` / `WRITE_BACK_XN` | 行 49–51 |
| `RAM_Low2` | `0xB0400000..0xB7FFFFFF` | `0x07C00000` | `Conv` / `WRITE_BACK_XN` | 行 52 |

`MemoryMapLib.h`（`uefi-sheng@66421cb7`）定义 `#define Reserv EfiReservedMemoryType`；`check-board.py` 行 42–51 对上述 mailbox/payload 精确值做硬校验，行 38–41 检查区域不重叠。

---

## 4. 执行链与边界

```text
Android/fastboot boot v4 镜像 (BootShim + FD + UNXNFAT1 payload)
  └─ BootShim _Start (x1 = FD 源地址)
       ├─ 写 mailbox 诊断字段 [+0x18..+0x30]
       ├─ 若 x1 < FD_BASE：先 _PublishPayload（避免 FD 搬移覆盖 source）
       ├─ 搬移 FD 到 0xA7100000；否则直接到 _Entry
       └─ _PublishPayload:
            source = x1 + FD_SIZE
            校验 magic（+0）、count（+20，1..1024）、last = table[count-1]
            transfer = round_up(last.offset + last.length, 4096)
            要求 0 < transfer <= 0x04000000
            copy source -> 0xAC400000（支持重叠前向/后向）
            dc civac 窗口 + 写 mailbox[0..2] + dc civac + dsb sy
                 ↓
  DXE: UniXNURamDiskDxe
    ValidatePayloadMailbox(0xA70FF000)
      失败且 magic 存在 → DEBUG 拒绝日志；走 FDT /chosen 旧回退
      成功 → Start=mailbox.base, End=Start+len
    mSourceBytes = End-Start; 检查 magic UNXNFAT1
      ├─ 非 packed → 原始 FAT 路径（旧行为）
      └─ packed → 几何/上限/全表校验 → LocateProtocol(Decompress)
                    → AllocatePool(1 MiB chunk cache) → ReadPackedChunk(0)
                    → 发布只读 BlockIo（LastBlock = logical/512 - 1）
```

---

## 5. 64 MiB / 256 MiB 差异结论

| 证据方 | 范围 / 上限 | 依据 |
| --- | --- | --- |
| BootShim producer | 目的固定 `0xAC400000`；传输量 `<= 0x04000000`（64 MiB）；超限直接不发布 | `0002-simplefb-tb321fu-diag.patch` 行 107–172（`ldr x15, =0x04000000; cmp x16, x15; b.hi _PubRet`；`ldr x2, =0xAC400000`） |
| MemoryMapLib / check-board | `Payload_Reserved` 精确 `0xAC400000 + 0x04000000`（64 MiB），`EfiReservedMemoryType`；板级校验硬编码并拒绝改动 | `MemoryMapLib.c` 行 49–51；`check-board.py` 行 42–51 |
| Boot image packer | `PAYLOAD_BASE=0xAC400000`、`PAYLOAD_MAX_BYTES=0x04000000`；`build_embed_candidate` 拒绝 `packed > 64 MiB` | `build_boot_payload_candidate.py` 行 32–34、行 247–248 |
| 旧 consumer | 接受 `Mailbox[2] <= 256 MiB`，且不校验 base/end 窗口 | 原 `0006` 行：`Mailbox[2] <= 256ULL * 1024 * 1024` |
| 新 consumer（本轮） | `length <= window_end - base`（窗口 64 MiB）且 base 位于窗口内、8 字节对齐 | `0006` 新 `ValidatePayloadMailbox`（`PAYLOAD_WINDOW_BASE/BYTES`） |

**结论**：`256 MiB` 只是上游通用实现（服务 256 MiB payload 设备的遗留上限）被回移到 TB321FU 后未按板级窗口收紧的结果，与 TB321FU 的 MemoryMap、BootShim、packer 三方均不一致。**正确动作是将 consumer 收紧到 64 MiB 并校验窗口 containment，而不是扩大 MemoryMap 或 BootShim 窗口**。

**ABL 侧证据边界**：本仓库没有 ABL 源码或 ABL 对 `0xAC400000` 的保留声明；本地 `logs/livefdt-pstore-20261221.txt` / 清理副本存在位误码，可读片段包含 `Memory Allocation 0x00000007 0xAC400000 - 0xB7FFFFFF` 等行，但其来源与边界不可靠，**不能**据此证明 ABL 或最终 UEFI memory map 的保留范围。可重复的实机证据仅证明两次候选在 `0xAC400000` 上成功解包：probe 传输 4,096 B、hold 传输 37,789,696 B（约 36.0 MiB，均 `< 64 MiB`），未覆盖 64 MiB 边界。扩大窗口前必须取得干净的 ABL FDT 与 UEFI memory-map dump；当前不得扩大。

---

## 6. 审查发现与风险列表

| ID | 严重度 | 状态 | 发现 | 依据 / 影响 | 处置 |
| --- | --- | --- | --- | --- | --- |
| R1 | **P0** | 已修复（T2） | consumer 接受最高 256 MiB，且未验证 `Start/End` 位于 `0xAC400000..0xB0400000`、未验证 `Start` 对齐 | 与 MemoryMap/BootShim/packer 的 64 MiB 冲突；恶意/损坏 mailbox 可越界读 | 收紧 `ValidatePayloadMailbox`：窗口 containment、8 字节对齐、`>=24`、64 MiB 上限、溢出安全 |
| R2 | **P0** | 已修复（T2） | 旧代码在 `Mailbox[1] != 0` 后立即 `CompareMem((void*)Mailbox[1], ...)` 解引用任意地址 | 陈旧/损坏 mailbox 或对齐异常可导致数据中止/启动失败 | 先校验范围/对齐，再读取 payload magic |
| R3 | P1 | 未修复（producer 侧，另立任务） | BootShim 在无有效 payload / magic 不匹配 / count 非法 / transfer 超限时直接 `_PubRet`，**不清空 mailbox[0..2]**；诊断字段仍写入 `[+0x18..]`；无 boot generation/nonce | 若复位后内存保留旧 `UNXNRDK1` + `0xAC400000` 旧 payload，下一次无 payload 启动可能发布陈旧 payload；ownership/lifetime 不清晰 | 后续 BootShim 任务在入口清零 mailbox、无有效 payload 时清除 magic，并校验 `image_size`/源边界；不与本 RamDisk 改动合并 |
| R4 | P1 | 未修复（producer 侧） | `_PublishPayload` 仅检查 magic、count 1..1024、**最后一条**表项；不校验全部表项单调/越界，不校验 ARM64 `image_size` 是否覆盖 `shim+FD+transfer` | 畸形镜像可能使 BootShim 从源地址读取/拷贝越界或把旧内存当 payload；producer 对 packer 顺序高度信任 | 后续单独加固 producer（校验表项/`image_size`/源缓存范围）；consumer 已增加全表与顺序校验降低落盘后风险 |
| R5 | P1 | 已修复（T2） | chunk 表仅校验 chunk 0；后续 chunk 延迟到 BlockIo 读取时才校验；不拒绝重叠/重复/乱序 | 块设备已发布后才报 I/O 错；重叠/乱序可造成非预期解压输入 | 新增 `ValidatePackedTable` 发布前全表校验 `offset >= table_end`、`length >= 8`、`end <= source`、`offset >= previous_end` |
| R6 | P2 | 保留 | 无显式 version 字段；`UNXNFAT1` 后缀与固定 1 MiB chunk/geometry 构成隐式版本 | 未来格式变更无法与损坏明确区分；未知 `chunk_size`/geometry 会被拒绝 | 记录限制；不改变现有格式，后续若升级格式再引入显式版本/保留字段 |
| R7 | P2 | 保留（已加日志） | mailbox magic 匹配但 base/len/magic 校验失败时静默回退 `/chosen`，可能掩盖失败并启动另一 initrd | 旧行为保留以免破坏兼容；失败原因此前无日志 | 新 consumer 在 magic 存在但校验失败时输出 `rejecting embedded payload mailbox base=... len=...`；回退逻辑保持旧行为 |
| R8 | P2 | 已部分改善（T2） | 旧主机工具仅有 FAT geometry 检查与 `unxNfat1_decode` 正常回环；`check-board.py` 仅校验板级精确区域，不交叉检查 0006 常量；无 mailbox malformed 测试 | 回归可能再次引入 256 MiB/越界问题 | 新增 `tests/test_mailbox_bounds.py`（57 检查）交叉校验板级区域与补丁常量并覆盖 malformed matrix；`check-board.py` 本体未改 |
| R9 | P2 | 保留 | consumer 失败路径直接 `return` 不安装块设备；BDS 回退内置菜单/复位；后续 chunk 错误仅表现为 BlockIo I/O 错误 | 可观测性有限，但失败是 fail-closed（不发布坏块设备） | 保留；新增分配失败 DEBUG；T4/T5 与日志方案可继续补强 |
| R10 | P2 | 保留 | producer `dc civac` + `dsb sy` 与 consumer 直接非 `volatile` 指针读依赖缓存一致性；设备实测成功但无显式内存屏障/volatile | 编译器/缓存行为变化可能引入陈旧读取 | 记录；后续可加 `volatile` 快照读取与屏障并复测；本任务不改 mailbox 布局 |
| R11 | P2 | 证据缺口 | ABL 保留范围无干净证据；UEFI memory-map 运行时 dump 未在本地可复核日志中确认 `EfiReservedMemoryType` | 扩大窗口或改变地址缺少依据 | 保持 64 MiB；T5/T6 前补充干净内存映射采集 |

其他已确认行为（非缺陷）：
- `PACKED_HEADER_SIZE + count*8`、`Offset + Length` 在 64 位下计算并做边界检查；`count <= 1024` 与 `logical <= 1 GiB` 保证 `Index * 8` / `Expected` 无 32 位溢出。
- `GetInfo` 失败/解压截断/`DestinationBytes != Expected` 返回 `EFI_COMPROMISED_DATA`；`Decompress` 错误直接返回；chunk cache 1 MiB 只读复用。
- `RamBlockRead` 对 `MediaId`、`BufferSize % 512`、`Lba` 范围检查后，`Position <= logical`，`Index < chunkCount`，`Bytes <= 1 MiB - offset`，无符号溢出路径已闭合。
- `/chosen` FDT fallback 在 mailbox 未命中（magic 不存在或校验失败）时保留旧行为：读取 `linux,initrd-start/end`（4/8 字节 cells），非法长度/缺失属性返回不发布块设备。

---

## 7. Host-side malformed-input 测试清单（可重复）

测试脚本：`tests/test_mailbox_bounds.py`（运行：`python3 tests/test_mailbox_bounds.py`，当前 `PASS: 57 mailbox boundary checks`）。

### 7.1 源码一致性断言

| 测试 | 断言 |
| --- | --- |
| 板级区域 | 解析 `MemoryMapLib.c`：`Payload_Reserved = (0xAC400000, 0x04000000)`、`Mailbox_Reserved = (0xA70FF000, 0x1000)`、相邻边界 `0xA7100000`/`0xB0400000` |
| 补丁常量 | `0006` 含 `PAYLOAD_WINDOW_BASE 0xAC400000ULL`、`PAYLOAD_WINDOW_BYTES 0x04000000ULL`、`MAILBOX_MAGIC`、`PACKED_MAX_CHUNKS 1024U`、`ValidatePayloadMailbox`、`ValidatePackedTable`；不得再出现 `256ULL * 1024 * 1024` 或旧的 `Mailbox[1] != 0` 条件 |

### 7.2 Mailbox 负向用例

| 用例 | 输入（magic, base, length） | 预期拒绝原因 |
| --- | --- | --- |
| 无 magic | `(0, 0xAC400000, 64)` | `bad_magic` |
| 错 magic | `(0x314B44524E584E54, 0xAC400000, 64)` | `bad_magic` |
| base=0 | `(MAGIC, 0, 64)` | `base_out_of_window` |
| base 低于窗口 | `(MAGIC, 0xAC3FFFF8, 64)` | `base_out_of_window` |
| base=窗口末尾 | `(MAGIC, 0xB0400000, 64)` | `base_out_of_window` |
| base 超出末尾 | `(MAGIC, 0xB0400008, 64)` | `base_out_of_window` |
| base 非 8 字节对齐 | `(MAGIC, 0xAC400004, 64)` | `base_unaligned` |
| length<24 | `(MAGIC, 0xAC400000, 23)` | `length_too_small` |
| length=64 MiB+1 | `(MAGIC, 0xAC400000, 0x04000001)` | `end_outside_window` |
| length=u64 max | `(MAGIC, 0xAC400000, 0xFFFFFFFFFFFFFFFF)` | `end_outside_window`（防溢出） |
| shifted base 越界 | `(MAGIC, 0xAC401000, 0x03FFF001)` | `end_outside_window` |
| base=u64 max | `(MAGIC, 0xFFFFFFFFFFFFFFF8, 64)` | `base_out_of_window` |
| payload magic 错 | base/len 合法但首 8 字节 `UNXNFAT2` | `bad_payload_magic` |
| 旧 256 MiB 长度 | `(MAGIC, 0xAC400000, 128 MiB)` | `end_outside_window`（回归防线） |

边界接受用例：`base=0xAC400000,len=64 MiB`；`base+4096,len=64 MiB-4096`；`len=24`；末页 `0xB03FF000,len=4096`；`0xB03FFFE8,len=24`。

### 7.3 UNXNFAT1 packed 负向用例

| 用例 | 构造 | 预期拒绝原因 |
| --- | --- | --- |
| 头截断 | 仅 16 字节 | `truncated_header` |
| 错 magic | `UNXNFAT2` | `bad_magic` |
| chunk size 错 | `4096` | `chunk_size` |
| logical=0 | header logical 0 | `logical_zero` |
| logical>1 GiB | `1 GiB + 1 MiB`, count 1025 | `logical_too_large` |
| logical 非 512 对齐 | `1 MiB + 1`, count 2 | `logical_unaligned` |
| count=0 | logical 1 MiB | `chunk_count_range` |
| count 与 logical 不符 | logical 2 MiB, count 1 | `chunk_count_mismatch` |
| 表超出 source | 声明 source 31 字节（表尾 32） | `table_out_of_bounds` |
| chunk 指向 header | offset 16, len 16 | `chunk_points_header_or_table` |
| chunk 指向 table | offset 24, len 16 | `chunk_points_header_or_table` |
| chunk 压缩长度<8 | offset 32, len 7 | `chunk_length_too_small` |
| chunk 越界 | offset 32, len 100（source 40） | `chunk_out_of_bounds` |
| offset+len 32 位溢出 | offset `0xFFFFFFF0`, len `0x20` | `chunk_out_of_bounds` |
| 重复 chunk | 两项均 offset 40, len 16 | `chunk_overlap_or_order` |
| 部分重叠 | chunk0 40..56，chunk1 48..64 | `chunk_overlap_or_order` |
| 乱序 chunk | chunk0 56..72，chunk1 40..48 | `chunk_overlap_or_order` |

边界接受用例：2 chunk 顺序无重叠；1 GiB / 1024 chunk 上限结构；允许 chunk 间 gap；最后 chunk 越界 1 字节被拒绝。

> 测试边界：该脚本是协议契约与源码一致性测试，不编译/执行 EDK2 固件二进制；`0006` 新补丁的编译与实机验证需在后续 UEFI 构建/设备测试任务（T6/T7）中完成，不得把本测试结果当作固件或设备证据。

---

## 8. 本轮改动与验证记录

| 文件 | 变更 |
| --- | --- |
| `port/tb321fu/firmware/patches/0006-unixnu-ramdisk-embedded-payload-mailbox.patch` | consumer 边界收紧：64 MiB 窗口/对齐/containment、先范围后 magic、全 chunk 表顺序/非重叠/范围校验、显式 1024 chunk 上限、拒绝日志与分配失败日志、`mScratch` 释放后置空；`.inf` hunk 不变 |
| `tests/test_mailbox_bounds.py` | 新增 57 项主机侧 mailbox/packed 边界与源码一致性测试（可执行） |
| `docs/T2_MAILBOX_PROTOCOL_AUDIT.md` | 本审查报告（协议表、风险列表、malformed 测试清单） |

验证命令与结果：
- 基线还原：在原 `0006` 补丁上对本地已打补丁文件 `git apply -R` 得到 base hash `cd2a9e00250969f670d206f2341be6705bfd098e`（C）与 `f4dab2d22b9a50a19ae99cec6ca4202043064652`（INF），与原 patch `index cd2a9e0..fb997ce` / `f4dab2d..1cf1f5c` 一致。
- 新补丁应用：干净基线副本 `git apply --check` + `git apply` 通过；应用后 C hash `7eba174ba957305fa79671c8a1e8e444b1e79eaa`，INF hash 保持 `1cf1f5c7fc4429af5009a00aea49a2415b6db2b7`；与临时硬化源码逐字节一致。
- 主机测试：`python3 tests/test_mailbox_bounds.py` → `PASS: 57 mailbox boundary checks`，退出码 0。
- 回归：`bash tests/test_capture_pstore_after_boot.sh` 仍通过（101 checks），未改动 T1 脚本。
- 未运行：EDK2/CLANGPDB 固件编译、`ci_firmware.py check-patches`、任何设备命令（本任务无权限且不是 T2 验收范围）。

---

## 9. 残余风险与下一步

1. **固件需重编**：新 `0006` 尚未进入 UEFI CI 构建；`uefi-50984400316` 的 `8c2c283a…7f47` 仍是旧 consumer。T6 构建完整 XNU 候选前必须用新补丁重新触发 UEFI build（并确认 `check-patches` 通过），不得把当前旧镜像当作已含 T2 收紧。
2. **BootShim producer 加固应独立提交**：清零陈旧 mailbox、校验全部 chunk 表/ARM64 `image_size`/source bounds，避免与 RamDisk 改动混为一集。
3. **ABL/UEFI 保留证据**：获取干净 live FDT 与 UEFI memory-map dump 以确认 `Payload_Reserved`/`Mailbox_Reserved` 实际类型与边界；在此之前保持 64 MiB 上限，不扩大窗口或改板级地址。
4. **后续建议**：T3（构建工具可复现性）或先提交 T2 补丁并触发 UEFI CI 复核 `ci_firmware.py check-patches`；T2 验收仅覆盖源码与主机侧边界。
