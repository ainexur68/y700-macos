# GitHub Actions 私有配置

`macos-userdata.yml` 不再通过 `workflow_dispatch` 参数传递设备唯一 seed 标识或账户密码。这些值必须通过 GitHub Actions Repository Secrets 提供，避免出现在 workflow run 的输入元数据中。

## 必需 Secret

在仓库 Settings → Secrets and variables → Actions → Repository secrets 中配置：

| Secret 名称 | 格式 | 用途 |
|---|---|---|
| `TB321FU_UNIQUE_CHIP_ID` | 带 `0x` 前缀的十六进制字符串 | Data seed 与 userdata root image 的设备平台 seed |
| `TB321FU_DATA_USER` | `NAME:PASSWORD` | 可选的本地管理员账户；仅 seed job 需要 |

注意：

- 不要把 Secret 值写入仓库文件、workflow_dispatch 输入、issue、PR、日志或 artifact。
- `TB321FU_DATA_USER` 未配置时，Data seed 不创建该本地账户；若启用 `auto_login`，必须配置此 Secret。
- workflow 会在缺少或格式错误的设备 seed Secret 时 fail closed，不会回退到硬编码默认值。
- 仅向可信任的仓库协作者开放 workflow_dispatch 权限。Secret 不应被输出到日志；若怀疑泄露，应立即轮换。
- 本文只说明 CI 配置，不授权下载大型 rootfs 或对设备执行任何操作。
