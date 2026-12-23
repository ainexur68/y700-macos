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
| system-root | userdata-root.img | 由 macOS IPSW 中 OS/SystemOS/App 等系统内容构成的根镜像。当前构建定义约 17.6 GB 输出；工作流按 HTTP range 读取约 13 GB IPSW 成员，不需要完整下载 25.3 GB IPSW。 |
| data-seed | data.dbr | 可写 Data 卷的紧凑 DBRDISK1 seed，不是系统根镜像，也不是完整磁盘镜像。 |
| adt | kernel.macho.adt | 与相应内核构建输入绑定的设备树/ADT。 |
| boot-config | 对应版本的启动配置文件 | 记录启动参数、profile 和组合约束；不能脱离内核与 UEFI 版本单独判断兼容性。 |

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

## 与现有构建工作流的关系

- UEFI 工作流继续独立生成 UEFI 产物。
- XNU 工作流继续独立生成内核产物；native-only 和 prelinked 阶段必须保留在版本/来源记录中。
- macOS userdata 工作流继续独立生成 userdata-root.img 和 data.dbr。其 --os-image 参数允许复用已经提取的 OS disk image；后续应优先让本地缓存的已验证 OS 输入进入该流程，避免重复读取 IPSW。
- CI artifacts 是短期传递物，不是用户的长期缓存。长期缓存由用户本地 .local/tb321fu/ 管理。
- 本次建立的是可运行的组件缓存与 staging 基础；尚未把最终 Android boot image / DarwinBoot payload 生成改造成读取该 staging 目录。该集成必须作为单独任务，复用现有打包器和格式验证，不可用简单文件拼接代替。

## 验收标准

1. 每个组件可独立登记、更新和校验；不要求重新登记其他组件。
2. 缓存对象按 SHA-256 寻址，同内容不重复存储；更新不破坏旧对象。
3. 文件缺失、大小不符、哈希不符、板型/profile 不符或路径逃逸时必须失败关闭。
4. staging 只包含明确选择且校验通过的组件，并写出对应清单快照。
5. 不触发任何网络下载、设备操作或分区写入。
