# 项目交接（HANDOFF）

状态快照：2026-12-23 组件化产物与缓存基线完成后。
当前 main HEAD：4ac5ef20a8f3d60a2dd2d435d3db225c4525e853。

## 当前状态摘要

- 本轮新增组件化构建产物规范：[docs/COMPONENT_ARTIFACTS.md](docs/COMPONENT_ARTIFACTS.md)。
- 新增本地工具：[port/tb321fu/tools/component_bundle.py](port/tb321fu/tools/component_bundle.py)，支持独立登记/更新 UEFI、UEFI FD、UEFI DTB、XNU kernel、system-root、Data seed、ADT 和 boot-config；按 SHA-256 内容寻址缓存；验证文件大小与哈希；将选定组件 materialize 到 staging 目录。
- 缓存默认目录为仓库根目录 `.local/tb321fu/`，已加入 Git 忽略规则。系统镜像、Data seed 和其他大型/私有资产不会提交到仓库。
- 已将组件化原则写入 [docs/DEVELOPMENT_PRINCIPLES.md](docs/DEVELOPMENT_PRINCIPLES.md)，并在 README 文档导航中加入组件规范。
- 组件工具当前只负责本地缓存、校验和 staging；**尚未接入最终 Android boot image / DarwinBoot payload 打包器**。staging 目录不能直接作为可启动镜像使用，必须经现有格式打包器和镜像验证。
- 当前构建工作流原本已分离：UEFI、XNU kernel、macOS userdata 各自独立构建。system-root 当前由 macOS userdata 工作流构建，Data seed 是另一个组件；修改内核或 UEFI 不应触发重新获取 system-root。
- 本轮未下载 IPSW/rootfs/KDK 或其他大型资产；未执行 ADB/Fastboot、设备启动、重启或任何分区写入。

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

## 下一步唯一建议

建立第二阶段集成任务：审查现有 boot payload / candidate packer 的真实输入契约，将它改造成从已验证的 component manifest/staging 读取 UEFI、kernel、ADT、boot-config 及 system-root/Data seed 相关输入，并在打包前执行兼容性门禁。先做输入盘点和最小集成设计，不下载大型系统资产、不改设备工作流、不执行设备操作；完成后再单独验证最终镜像可复现性与 SHA-256。

## 历史交接

此前详细的 Y7-ADT / Y7-MEM / Y7-PSCI / Y7-LOG / Y7-XNU 技术状态快照见 [docs/archive/HANDOFF-20261223-pre-review.md](docs/archive/HANDOFF-20261223-pre-review.md)。该归档用于追溯；其中旧 HEAD、旧 CI run 和旧“下一步”不覆盖本文件当前快照。
