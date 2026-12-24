# TB321FU 组件化构建产物与本地缓存

## 目标与边界

UEFI、XNU 内核、macOS 系统根镜像和可写 Data seed 分开保存、校验和更新。日常修改某个组件时，只替换该组件；其他已缓存组件保持不动。组件清单记录文件大小、SHA-256、版本标签、来源 commit、板型和 macOS profile，避免把不同构建输入的产物静默混用。

**分开管理不等于任意组合即可启动。** 最终启动介质仍须由对应的格式化打包器生成，并验证 UEFI/BootShim、内核、ADT/FDT、启动配置、系统卷和 Data seed 之间的接口及版本约束。本工具只负责内容寻址缓存、完整性验证和 staging，不负责生成 Android boot image、修改设备分区或执行设备启动。

## 组件定义

| 清单名称 | 仓库现有产物 | 用途与注意事项 |
|---|---|---|
| uefi | tb321fu-uefi-boot.img | 当前 fastboot 临时启动入口，包含 BootShim 与 UEFI FD；不是完整 macOS 镜像。 |
| uefi-fd | SILICIUM_UEFI.fd | 独立 UEFI 固件文件，作为诊断/重打包输入。 |
| uefi-dtb | tb321fu-uefi-boot.dtb | UEFI 启动所需 DTB。 |
| kernel | kernel/kernel.macho | 必须注明 native-only 或 prelinked；不能把两种阶段的内核当作可互换产物。 |
| kernel-report | kernel/kernel.json | 必须与 kernel.macho 的字节数和 SHA-256 精确绑定；记录 mapping_complete、missing、stubbed、kernelcache/native 输入哈希、missing_address_space、runtime_qualified 和 loadable。当前报告的 missing_address_space 为 `output collection`、reference_sha256 为空，并明确标记 runtime_qualified=false/loadable=false；不得解释为真机可加载。 |
| system-root | userdata-root.img | 由 macOS IPSW 中 OS/SystemOS/App 等系统内容构成的根镜像。当前构建定义约 17.6 GB 输出；工作流按 HTTP range 读取约 13 GB IPSW 成员，不需要完整下载 25.3 GB IPSW。 |
| data-seed | data.dbr | 可写 Data 卷的紧凑 DBRDISK1 seed，不是系统根镜像，也不是完整磁盘镜像。 |
| adt | kernel.macho.adt | 与相应内核构建输入绑定的设备树/ADT。 |
| boot-config | 对应版本的启动配置文件 | 记录启动参数、profile 和组合约束；不能脱离内核与 UEFI 版本单独判断兼容性。 |
| vendor-boot | 已打包的 `vendor_boot_b.img` | 当前候选构建器从其 vendor ramdisk 中提取 payload FAT；它不是最终 fastboot boot image。 |
| vendor-report | 对应的 `vendor_boot_b.json` | 记录 FAT 文件列表、payload 哈希和 readback 哈希，必须与 vendor-boot 同一构建。 |
| stock-vendor-boot | 原始备份 `vendor_boot_b.img` | 仅供重新构建 vendor_boot payload 的上游打包步骤使用。 |

## 本地目录约定

默认建议把缓存放在仓库根目录的 .local/tb321fu/：

~~~text
.local/tb321fu/
├── manifest.json
└── cache/
    └── sha256/<digest>/<file>
~~~

.local/ 已加入 Git 忽略规则。不得把系统根镜像、Data seed、私有固件、设备备份或个人凭证提交到 Git。缓存应放在空间足够的本机磁盘；如需迁移，整体复制 .local/tb321fu/ 即可。

## 使用方式

从仓库根目录执行，Python 3.10+：

~~~bash
# 首次登记 UEFI 临时启动镜像
python3 port/tb321fu/tools/component_bundle.py add \
  --manifest .local/tb321fu/manifest.json \
  --name uefi --file port/tb321fu/.work/firmware-artifacts/tb321fu-uefi-boot.img \
  --version <UEFI构建run或commit> --source-commit <仓库commit>

# 登记内核；version 明确区分 native-only / prelinked
python3 port/tb321fu/tools/component_bundle.py add \
  --manifest .local/tb321fu/manifest.json \
  --name kernel --file port/tb321fu/.work/artifacts/kernel/kernel.macho \
  --version prelinked-<run或commit> --source-commit <仓库commit> \
  --artifact-type prelinked

# 登记系统根镜像（只在系统版本变化或首次准备时执行）
python3 port/tb321fu/tools/component_bundle.py add \
  --manifest .local/tb321fu/manifest.json \
  --name system-root --file <userdata-root.img路径> \
  --version macos-27.3-26C5035r --source-commit <仓库commit>

# 验证所有缓存组件；只验证某项可加 --only kernel
python3 port/tb321fu/tools/component_bundle.py verify \
  --manifest .local/tb321fu/manifest.json

# 将已验证组件复制到 staging 目录，供后续打包器使用
python3 port/tb321fu/tools/component_bundle.py materialize \
  --manifest .local/tb321fu/manifest.json \
  --output .local/tb321fu/staging
~~~

add 会把文件复制到按 SHA-256 命名的缓存对象，并原子更新清单。更新同名组件只改变清单指向，新旧对象均保留；这使旧候选可回滚，也避免因同名文件覆盖造成版本混淆。verify 在 materialize 前逐个检查文件大小和 SHA-256。materialize 默认拒绝覆盖非空目标目录；确认需要覆盖时才使用 --force。

清单中的路径相对于清单目录，缓存目录默认是 cache/。当前工具不联网、不下载 IPSW、不调用 GitHub Release、不上传构建产物，也不会触碰设备。大体积 IPSW/root image/KDK 下载仍遵守 AGENTS.md 的单次明确授权要求。

## 启动候选打包器直接读取组件清单

最终 fastboot v4 候选由 `scripts/build_boot_payload_candidate.py` 生成。现在该脚本支持 `--components-manifest`，会从缓存清单自动解析并校验以下七项，不再要求传入七个文件路径：

- `uefi`：UEFI-only Android boot v4 输入；
- `vendor-boot` 与 `vendor-report`：必须是同一次 vendor_boot_b 构建的镜像与 JSON 报告；
- `kernel`：必须登记为 `artifact_type=prelinked`；
- `kernel-report`：必须登记为 `artifact_type=prelink-report`，且报告中的 candidate SHA-256/字节数必须绑定到 `kernel`；无缺失导入、无 stub、mapping complete，runtime qualification 仍显式记录为 false；
- `adt` 与 `data-seed`：分别与 vendor report 中的 readback SHA-256 完全一致。

命令示例：

~~~bash
python3 scripts/build_boot_payload_candidate.py \
  --components-manifest .local/tb321fu/manifest.json \
  --mode embed \
  --output-dir .local/tb321fu/candidates/current \
  --mtools-bin /path/to/mtools \
  --tiano /path/to/TianoCompress
~~~

可选增加 `--component-profile macos-27.3-26C5035r`，要求清单 profile 精确匹配。默认要求 `board=tb321fu`。清单模式下所有七项在读取前都进行文件大小、SHA-256 和安全路径校验；kernel 还必须是 prelinked 产物，vendor report 的 profile 必须与组件清单一致。候选自身的 manifest 会记录 prelink report 校验摘要和组件清单哈希、组件版本、来源 commit、文件大小和哈希，便于复现与回滚。

首次登记 vendor payload 与报告：

~~~bash
python3 port/tb321fu/tools/component_bundle.py add --manifest .local/tb321fu/manifest.json --name vendor-boot --file <vendor_boot_b.img> --version <vendor-boot构建run或commit> --artifact-type packed-vendor-boot-b-v4
python3 port/tb321fu/tools/component_bundle.py add --manifest .local/tb321fu/manifest.json --name vendor-report --file <vendor_boot_b.json> --version <同一构建run或commit> --artifact-type vendor-boot-report
~~~

其他五项分别使用 `uefi`、`kernel`（`--artifact-type prelinked`）、`kernel-report`（`--artifact-type prelink-report`）、`adt`、`data-seed` 登记。之后只需更新变化的组件；不需要重新登记或下载 system-root。**system-root 不属于这个 boot v4 候选的直接输入**，仍单独保存在本地缓存，交由系统卷/启动后挂载流程使用。

旧的逐路径参数与 pinned SHA 默认值继续保留，历史构建命令不受影响。清单模式是新的推荐路径；两种模式不能混用来覆盖清单内的哈希。

## 与现有构建工作流的关系

- UEFI 工作流继续独立生成 UEFI 产物。
- XNU 工作流继续独立生成内核产物；native-only 和 prelinked 阶段必须保留在版本/来源记录中。
- macOS userdata 工作流继续独立生成 userdata-root.img 和 data.dbr。其 --os-image 参数允许复用已经提取的 OS disk image；后续应优先让本地缓存的已验证 OS 输入进入该流程，避免重复读取 IPSW。
- B3 候选不是预期字节级可复现的单一固定文件：锁定的 UniXNU `devicetree.generate` 使用 `os.urandom(256)` 生成 ADT `random-seed`（[pinned source](https://github.com/UniXNU/UniXNU/blob/0c1bac3d51a3009dca1708b15a5198f4b43d057a/scripts/unixnu/devicetree.py)），因此 ADT、FAT payload 和最终候选哈希会随构建变化。这是构建期熵输入；每个 artifact 必须按其自身 manifest 与 SHA-256 校验，不得复用上一轮候选哈希。

CI artifacts 是短期传递物，不是用户的长期缓存。B3 component-cache 工作流按成功 run 与未过期 artifact 动态解析 UEFI、prelinked XNU 和 Data seed 的精确 run ID，并把 run ID、来源 commit、字节数和 SHA-256 写入清单；UEFI 构建成功后自动触发缓存刷新；B3 builder、vendor_boot builder、输入准备脚本或 B3 输入变更也会触发缓存重验。B3 final 只在组件缓存成功后启动，避免直接消费未经本轮验证的旧组件。长期缓存由用户本地 .local/tb321fu/ 管理。
- 最终 fastboot boot v4 候选打包器已支持直接读取组件清单，并在打包前校验七个组件及其构建 profile/类型。system-root 仍是独立系统卷资产，不被复制进 boot image。

## 验收标准

1. 每个组件可独立登记、更新和校验；不要求重新登记其他组件。
2. 缓存对象按 SHA-256 寻址，同内容不重复存储；更新不破坏旧对象。
3. 文件缺失、大小不符、哈希不符、板型/profile 不符或路径逃逸时必须失败关闭。
4. staging 只包含明确选择且校验通过的组件，并写出对应清单快照。
5. 不触发任何网络下载、设备操作或分区写入。
6. fastboot 候选打包器可只凭组件清单定位七项输入；缺项、哈希错误、profile 不匹配或 kernel 非 prelinked 时必须拒绝构建。
