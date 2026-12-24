# B3 原厂输入找回与校验记录（2026-12-24 12:03 +0800）

## 结论

B3 final 所需的三项原始输入已从本机设备备份与零写入 pstore 回收结果中找回，并完成主机侧 fail-closed 校验：

1. 原厂 `vendor_boot_b.img`：来自 TB321FU 9008 EDL 无损分区备份，SHA-256 与片上硬件校验生成的 `SHA256SUMS.txt` 完全一致。
2. 原厂 live-FDT capture：`Y7FDTDMP v1` 封装，解包后 14 个启用 memory bank、8 核 MPIDR 拓扑有效。
3. 与该 capture 严格配对的实测 `CNTFRQ_EL0=19200000` JSON：`fdt_sha256` 等于解包后 FDT 的 SHA-256。

三项二进制输入原按仓库策略保留在 `.gitignore` 目录中；经用户 2026-12-24 明确授权，其副本已复制并提交到 GitHub 的 `inputs/b3/`（文件名与 B3 artifact 契约一致，哈希与上表完全相同），本地原始文件保留不动。

## 找回的输入

| 角色 | 本地路径 | 字节数 | SHA-256 |
| --- | --- | ---: | --- |
| 原厂 `vendor_boot_b` | `backups/TB321FU-ZUXOS-1.5.10.184/partitions/vendor_boot_b.img` | 100,663,296 | `90139c39e03e6c5d277789e2aa7f1748ebd14e1a82bdd40b5f80513971f4d3b3` |
| 原厂 live-FDT capture | `inputs/livefdt/tb321fu-live-r1.y7fdt` | 1,023,761 | `6d507a2e0e0e25bcd1013ab85186e755b476b7f96674f73e925ece808c00cc2a` |
| 匹配 CNTFRQ JSON | `inputs/livefdt/tb321fu-cntfrq-r1.json` | 197 | `d2cefdb0ed3196b5c2a1dca422296be2a6bbf0eaefc91e91e7dda62ddfb28a6a` |

原厂 `vendor_boot_b` 头核验：`VNDRBOOT` magic、header version `4`、page size `4096`、分区长度 96 MiB。对应槽位 `vendor_boot_a.img` 的 SHA-256 为 `6bfd878c733be5c3d39a6f7781fe85578120c00ce9c17c479f5962dd8a6a2bdb`，同样与 `SHA256SUMS.txt` 一致。

live-FDT 解包后原始 FDT 长度 `1,023,697 B`，SHA-256 `92868e27549a5d6c1f0a2ae31641a7afb887b61a882763813fde9c1a8872bcd7`；`tb321fu-cntfrq-r1.json` 中 `fdt_sha256` 与此完全相同，`cntfrq_el0_hz=19200000`，`source_pstore=logs/livefdt-v2-r1-pstore-20261223T165546Z-43976-11608.raw`。

## 来源与证据边界

- 原厂分区备份链：`docs/RECOVERY.md` 记录 9008 EDL 无损导出 96 个核心分区，全部 110 项通过 `sha256sum -c SHA256SUMS.txt`（片上硬件 SHA-256 校验）。`backups/TB321FU-ZUXOS-1.5.10.184/SHA256SUMS.txt` 中 `partitions/vendor_boot_b.img` 对应固定哈希 `90139c39…`。这比外部论坛下载包具有更强来源可追溯性，因此 `scripts/verify_b3_input_bundle.py` 增加**唯一允许的**固定本地 EDL 来源标识 `local-edl-backup:backups/TB321FU-ZUXOS-1.5.10.184/SHA256SUMS.txt#partitions/vendor_boot_b.img`，并同时校验仓库跟踪的锚点 `docs/b3-stock-vendor-boot.sha256`、本机 `SHA256SUMS.txt`（若存在）以及现存 stock 文件 SHA-256；远端 HTTPS 白名单与其余门禁保持不变。锚点文件使 CI 中缺少被忽略的 `backups/` 时仍能对固定哈希进行 fail-closed 校验。
- live-FDT / CNTFRQ 链：由 `logs/livefdt-v2-r1-pstore-20261223T165546Z-43976-11608.raw` 经 `Y7FDTDMP v2`（Cyclic 3-RS(255,199) + Golay[24,12,8] + GMD 擦除译码 + LZMA1）无损恢复，详见 HANDOFF 历史快照。本轮未重新连接或操作设备。
- 证据等级：三项输入均为 **S2 真机来源 + 主机侧独立哈希/结构校验**；本轮产出的 `input-validation.json` 为主机侧门禁结果（S1），不等于 B3 final 候选构建成功，更不等于 XNU 真机执行。

## 复现命令

```bash
cd <repo-root>
sha256sum -c backups/TB321FU-ZUXOS-1.5.10.184/SHA256SUMS.txt
python3 scripts/prepare_b3_local_inputs.py \
  --output-dir .work/b3-inputs \
  --report .work/b3-input-validation.json
```

`prepare_b3_local_inputs.py` 会校验 EDL 备份条目、v4/4096 头、live-FDT 拓扑与 CNTFRQ 配对，复制生成 `input-manifest.json`，并调用 `scripts/verify_b3_input_bundle.py` 输出完整校验报告。生成的 `.work/b3-inputs/` 即 `docs/B3_FINAL_INPUT_ARTIFACT.md` 定义的 `tb321fu-b3-inputs` artifact 内容。

## 后续构建状态（2026-12-24）

上述三项输入已由当前 B3 workflow 直接从仓库 `inputs/b3/` 读取，不再依赖单独上传 `tb321fu-b3-inputs` artifact。B3 final run `51556144940` 已完成，所有主机侧门禁通过，产物及哈希见 [B3_FINAL_CANDIDATE.md](B3_FINAL_CANDIDATE.md)。该结果仍不是设备启动证据；`hardware_boot_verified=false`，真机验证须由现场人员监督并遵守根目录 `AGENTS.md`。
