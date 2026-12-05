# AI-SOP 安全修复台账

## 当前状态

- 当前分支：`fix/opus-admin-hash-recovery`
- 基线：`fix/opus-security-p0-followup` / `617827f`
- 本轮最终代码 HEAD：`478546c`
- 台账提交：本轮最终提交，完整 SHA 以 `git rev-parse HEAD` 为准
- 状态统计：FIXED 27，BLOCKED 3，DEFERRED 0，REJECTED 0
- 最近完整测试：`411 passed, 4 skipped`
- PostgreSQL 16 smoke：`4 passed`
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

## 第四轮定向修复

| Commit | 内容 | 状态 |
| --- | --- | --- |
| `cfe6d97` | 损坏管理员 bcrypt 哈希检测与恢复闭环 | FIXED |

### 损坏 admin 哈希

- 根因：`_ensure_active_admin()` 只统计活动账号，没有验证 bcrypt 哈希能否
  解析；恢复逻辑也只处理 `legacy_default_password_detected`。
- 新增 `0007_admin_hash_integrity` 和 `admin_recovery_required` 持久字段。
- PostgreSQL 0007 与 SQLite 一次性 app migration 都会用固定 dummy password
  调用 `bcrypt.checkpw`，仅把解析异常判为损坏。
- 损坏哈希会禁用账号、要求首次改密、递增 `token_version` 并进入恢复状态。
- `_recover_legacy_admin()` 同时处理旧默认密码标记和损坏哈希标记；无恢复密码
  且无其他活动有效管理员时拒绝启动，错误包含
  `SOP_ADMIN_RECOVERY_PASSWORD`。
- 恢复密码至少 12 位且不得为 `admin123`；恢复后仍强制首次改密。
- 正常安全哈希不会被禁用，重复启动不会重复递增 `token_version`。

真实结果：

- SQLite 旧库损坏哈希、无恢复密码：应用启动失败。
- SQLite 旧库损坏哈希、配置恢复密码：恢复密码登录 `200`；改密前业务 API
  `403`；改密后业务 API `200`；恢复前后旧 token 均为 `401`。
- SQLite 旧库 `admin123` 登录：`401`。
- SQLite 正常安全密码管理员：启动成功，登录 `200`，恢复标记保持 `false`。
- 恢复密码过短或等于 `admin123`：启动失败。
- PostgreSQL 0006→0007 损坏哈希迁移和恢复 smoke 通过；迁移后账号禁用、
  token version 为 1，恢复后活动、强制改密、token version 为 2。

## Docker 交付验证

### 构建与镜像配置

- Tag：`ai-sop-review:final-verify`
- 镜像 ID：
  `sha256:de9cdb26d91f907db94b840bb5d3f9e4bf2b81706622f82c55e72441314772c6`
- 构建命令：`docker build -t ai-sop-review:final-verify .`
- `docker compose config --quiet`：通过。
- 首次镜像检查发现缺少 `HEALTHCHECK`，且内层 `__pycache__` 中的 pyc
  残留 `/home/mac` 本地路径。
- `478546c` 为镜像增加 `/health` 健康检查，并加强 `.dockerignore` 对
  `**/__pycache__` 和 `**/*.pyc` 的排除；随后重新构建并重跑全部 smoke。
- 镜像内 `/app/static/index.html` 存在，共 12 个 static 文件。
- 镜像内 `libEGL.so.1`、`libGLESv2.so.2` 存在，MediaPipe 版本为 `1.3.0`。
- CMD 为 Uvicorn 监听 `0.0.0.0:8000`，端口 `8000/tcp` 和 HEALTHCHECK
  元数据均存在。
- 镜像内未发现测试目录、数据库、`.env`、pyc、本地路径或凭据环境变量。

### API-only smoke

容器使用临时环境变量和 `/tmp` tmpfs 启动，未连接摄像头、MQTT 或 PLC。
Docker 状态最终为 `running/healthy`。

`GET /health` 关键结果：

- HTTP `200`，`status=ok`
- `inference_health.strict=true`
- `inference_health.mock=false`
- `inference_health.allow_mock=false`
- `inference_health.backend=torch`
- `inference_health.provider=CPUExecutionProvider`
- `inference_health.status=ok`
- `inference_health.mode=disabled`
- `outbox.running=true`
- `outbox.pending=0`
- `outbox.dead=0`
- `outbox.store_failures=0`

认证与权限状态码：

- 临时初始密码登录：`200`，`must_change_password=true`
- 首次登录 token 访问业务 API：`403`
- 强制改密：`200`
- 新密码重新登录：`200`，`must_change_password=false`
- 新 token 访问 `/api/sop/list`：`200`
- 首次登录旧 token 再次访问业务 API：`401`

容器日志共 35 行：

- `Traceback=0`
- `unhandled exception=0`
- MediaPipe EGL/GLES 加载失败：`0`
- missing module：`0`
- outbox 未启动或失败：`0`
- 数据库迁移失败：`0`
- JWT 明文：`0`
- 恢复密码明文：`0`
- HandLandmarker 实际从
  `/app/backend/inference/models/hand_landmarker.task` 加载成功，手势识别
  正常启用。

临时容器及镜像清理结果：

- `ai-sop-final-smoke`：已停止并移除。
- 修复前中间镜像 `sha256:54599959b6a4...`：已移除。
- 最终验证镜像 `ai-sop-review:final-verify`：验证后已移除。
- 未执行全局 Docker prune，未删除其他用户镜像或卷。

## 最终验证记录

- `python3 -m pytest tests/ -q`：`411 passed, 4 skipped`。
- SQLite Alembic：从 `0001_initial` 升级到
  `0007_admin_hash_integrity` 成功，用户表包含 `token_version`、
  `legacy_default_password_detected` 和 `admin_recovery_required`。
- PostgreSQL 16：迁移到 0007 成功；`tests/test_postgres_smoke.py` 为
  `4 passed`，覆盖旧 admin 0005→0006、损坏哈希 0006→0007 与恢复、
  append-only trigger 和并发 ACK。
- `cd frontend && npm run build`：成功；仅有既有 Dashboard
  chunk 大小警告。
- `python3 -m pip check`：全局 Python 环境仍有 `pycairo`、`wcwidth`、
  `nvidia-nccl` 冲突；与仓库新增代码无直接关系。
- `git diff --check`：通过。

## 剩余风险

- BLOCKED：未连接真实摄像头、RTSP 断网和重连场景。
- BLOCKED：未连接真实 MQTT broker、OPC UA/Modbus PLC、MES 或现场 ACK
  时序。
- BLOCKED：未在真实 GPU、RKNN、TensorRT 硬件上验证推理后端。
- ECharts 仍有 1 个 moderate advisory，当前图表输入未发现可达利用路径，
  需要后续独立主版本升级验证。
- `SOP_ADMIN_RECOVERY_PASSWORD` 的运维分发、密钥轮换和现场保管流程需纳入
  部署手册，禁止写入仓库或日志。

