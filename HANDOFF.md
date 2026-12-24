# HANDOFF — TB321FU macOS bring-up（2026-12-24）

> 当前唯一目标：让 Lenovo Legion Y700 Gen 3（TB321FU / SM8650-AB）最终运行 macOS。先完成可在主机侧解决的构建与验证；真机步骤必须由真人在设备旁执行和确认。

## 当前结论

- 最新 B3 final host-only 构建：GitHub Actions run [51556144940](https://github.com/ainexur68/y700-macos/actions/runs/51556144940)，状态 SUCCESS；main commit `35605e0c578149738ff8b24ac34cce10e3c71c51`。
- 最新嵌入式 fastboot boot v4 候选：40,943,616 bytes，SHA-256 `23ab1d9681cf9dd0bb7614a9854368c7c28a1ea6050e629551bbb8aedb374c44`。候选文件位于 artifact `tb321fu-b3-final-51556144940`（artifact ID `17756386089`，保留至 2027-03-24）。
- B3 主机侧门禁：A2 live-FDT/ADT、B1/B2 XNU early markers、prelinked Mach-O/fileset 结构、自动恢复源码与 `tb321fu-early-reset=2` 参数均 PASS。
- **这不是设备启动成功。** manifest 明确记录 `device_boot_allowed=false`、`device_operations=false`、`flash_performed=false`、`hardware_boot_verified=false`。
- 预链接器报告仍标记 `runtime_qualified=false`、`loadable=false`。因此当前 PASS 只证明主机侧文件结构、输入一致性和封装校验，不证明内核已具备真机运行资格。
- 真机历史：此前唯一一次临时 `fastboot boot` 被 Bootloader 接受后设备 USB 断连；没有取得 UEFI/XNU/ramoops/panic 证据。S2、S3、S4 仍未验证；当前会话无法观察设备实时 USB/Fastboot 状态。

## 最新组件来源

| 组件 | 来源 | 字节数 | SHA-256 |
| --- | --- | ---: | --- |
| UEFI LZMA boot v4 | run `51515626104`，commit `03e5fae211d2671a5b2d7b2dc434acc0ee30fd9d` | 3,153,920 | `09e871ae0b36a3a5114828fe2d45761bb9bdd16ef7c5b442590e30c7ad4a0e55` |
| prelinked XNU | run `51475435831`，commit `b50526c911fb89927323e46ab299d36e15ba4c10` | 143,278,080 | `d05095ff13fe7afa7ad5799644cb05425d762eb5eba7b337e3ace20aef31653f` |
| Data seed | run `50807925456`，commit `d5b736ec170890368b10d083fb217bd49bc8ec54` | 21,635,232 | `f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467` |
| rebuilt vendor_boot_b | B3 run `51556144940` | 100,663,296 | `742ee64d347218f5aec5027a598305fd4df36626a60bf65137fe7b2c20cae06b` |
| projected ADT | B3 run `51556144940` | 17,580 | `d5e3df206e69513daba391654d2e6f19c5701052e5cbb02832b78de470676a9f` |

- 组件缓存 PR #9 已合并：修复 UEFI 缓存仍引用旧 run `51394607425` 的问题，更新为已验证的 run `51515626104`，并增加 boot image JSON / firmware provenance 检查。
- PR #10 已合并：B3 final workflow 默认消费新缓存 run `51555953363`。
- 新组件缓存 run `51555953363` SUCCESS；artifact `tb321fu-b3-component-cache-51555953363` 的 manifest 已重新下载核对，三项基础组件来源、大小、哈希均一致。

## 当前安全边界

- 不引入独立恢复硬件。关键时刻需要人操作时，由现场人员使用设备实体按键和普通 USB。
- 不无人值守启动设备；真机启动及任何改变启动状态的步骤必须由真人在设备旁监督，并在交互提示处明确确认。
- 设备失联或静默挂起时停止自动化；不自动重试镜像、不自动重启、不自动切槽。
- 禁止 `fastboot flash`、`erase`、`set_active`、GPT 修改、QFIL/Firehose/rawprogram/patch 写入。永久分区写入须对具体操作另行取得明确授权。
- 不把 `VID_05C6:9008` 单独视为设备身份或恢复成功证据。

## 唯一下一步

继续做不需要真机的工作：审查 B3 产物中预链接器 `runtime_qualified=false/loadable=false` 的具体含义和后续可主机验证项，检查 ADT/GIC/DRAM/PSCI 与 DarwinBoot handoff 契约；只有主机侧问题清零后，才整理一次性人工监督的零写入真机验证卡。不得自行启动设备。
