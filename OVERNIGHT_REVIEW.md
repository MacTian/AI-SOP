# AI-SOP 安全修复台账

## 当前状态

- 当前分支：`fix/opus-security-p0-followup`
- 基线：`fix/opus-security-followup` / `78d12f5`
- 当前 HEAD：`19be266`（本台账提交后 HEAD 会前移）
- 状态统计：FIXED 25，BLOCKED 0，DEFERRED 0，REJECTED 0
- 最近完整测试：`404 passed, 3 skipped`
- PostgreSQL 16 smoke：`3 passed`
- 未合并 main，未推送，未部署生产。

## 第一轮保留项

`4cd7867`、`9b08604`、`a8e3b8e`、`df70445`、`ac12c0c`、`c2faafd`、
`ba82fe4`、`f3eb700`、`125c3de`、`22a511f`、`5b8ccdb`、`18d28fa`、
`18b5a86`、`e82d572`、`e437a75`、`90fae0b`

这些修复覆盖初始凭据、训练模型代码执行、连续命中、多摄像头手势、SOP
round-trip、strict mock、摄像头关闭、WebSocket 背压、media ticket、模型
原子切换、训练互斥、outbox、Bridge ACK、PostgreSQL 迁移和依赖升级。

## 第二轮提交

| Commit | 内容 | 状态 |
| --- | --- | --- |
| `0054c7b` | 旧库 admin 强制改密迁移 | FIXED |
| `3e2b671` | JWT token_version 撤销 | FIXED |
| `6c7925d` | 训练 start schema 和输出路径边界 | FIXED |
| `8311bb1` | Ultralytics preset SHA-256 | FIXED |
| `828908d` | Bridge PLC 写失败通知持久化 | FIXED |
| `0d34b93` | SOP 规则和时长边界 | FIXED |
| `78d12f5` | 旧管理员迁移测试隔离 | FIXED |

第二轮真实结果：

- 旧 token 在自改密、管理员重置后均为 `401`。
- 六个官方 Ultralytics preset 的实际 SHA-256 与代码常量全部匹配。
- Bridge 写失败 + notifier 失败后重启仍只发送一次 `failed`。
- PostgreSQL 16 完成 0001 到 0005 迁移和并发 ACK smoke。

## 第三轮定向修复

| Commit | 内容 | 状态 |
| --- | --- | --- |
| `6bdceab` | 0006 禁用仍使用 `admin123` 的 legacy admin | FIXED |
| `d5c3f91` | `max_total_duration` API 边界 | FIXED |
| `19be266` | 0006 Alembic revision 长度修正 | FIXED |

### Legacy default admin

- 新增 `0006_legacy_admin_lockdown`。
- PostgreSQL 0006 使用 bcrypt 检测现有 `admin` 哈希。
- 匹配 `admin123` 时设置 `is_active=false`、`must_change_password=true`、
  `token_version += 1` 和 `legacy_default_password_detected=true`。
- SQLite 使用 `app_migrations` 的 `0006_legacy_admin_lockdown` 一次性标记。
- 生产无恢复密码且没有活动管理员时启动失败，错误提示包含
  `SOP_ADMIN_RECOVERY_PASSWORD`。
- 恢复密码至少 12 位且不得为 `admin123`；恢复后仍必须先改密。
- demo mode 单独测试，允许显式 demo 行为，不影响生产 fail-closed。

真实攻击路径结果：

- 旧库 `admin/admin123` 升级后无恢复密码：应用启动失败。
- 配置恢复密码后：`admin123` 登录 `401`；恢复密码登录 `200`，
  `must_change_password=true`；业务 API `403`；改密后新 token 业务 API
  `200`；恢复前生成的旧 token 在恢复后和改密后均为 `401`。
- 原本使用安全密码的 admin 不会被错误禁用。
- PostgreSQL 0005→0006 旧默认 admin smoke 通过。

### `max_total_duration`

- `SopCreateRequest` 和 `SopDefinition` 都限制为 `0 <= value <= 86400`。
- `-1` 和 `86401` API 请求均返回 `422`，不再抛出 `ValidationError` 或 500。

## 最终验证记录

- `python3 -m pytest tests/ -q`：`404 passed, 3 skipped`。
- SQLite Alembic：0001 到 `0006_legacy_admin_lockdown` 成功，用户表包含
  `token_version` 和 `legacy_default_password_detected`。
- PostgreSQL 16：迁移到 0006 成功；`tests/test_postgres_smoke.py` 为
  `3 passed`，覆盖旧 admin 0005→0006、append-only trigger 和并发 ACK。
- `cd frontend && npm ci && npm run build`：成功；仅有既有 Dashboard
  chunk 大小警告。
- `python3 -m pip check`：全局 Python 环境仍有 `pycairo`、`wcwidth`、
  `nvidia-nccl` 冲突；与仓库新增代码无直接关系。
- `git diff --check`：通过。

## 剩余风险

- 未连接真实摄像头、RTSP 断网场景、GPU、RKNN、TensorRT。
- 未连接真实 MQTT broker、OPC UA/Modbus PLC、MES 或现场 ACK 时序。
- 本轮未重新构建生产 Docker 镜像；只验证了 Python、SQLite、PostgreSQL
  和前端构建。
- ECharts 仍有 1 个 moderate advisory，当前图表输入未发现可达利用路径，
  需要后续独立主版本升级验证。
- `SOP_ADMIN_RECOVERY_PASSWORD` 的运维分发、密钥轮换和现场保管流程需纳入
  部署手册，禁止写入仓库或日志。

