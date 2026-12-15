# 管理员恢复运维手册

`SOP_ADMIN_RECOVERY_PASSWORD` 只用于恢复被安全策略禁用的内置 `admin`
账户，不是日常登录密码。适用场景：

- 旧数据库中的 `admin` 密码哈希仍能通过 `admin123` 校验。
- `admin` 的 bcrypt 哈希损坏，无法完成正常密码校验。
- 系统中已经没有其他活动且哈希有效的管理员。

没有可用的活动管理员且未配置恢复密码时，应用会拒绝启动。这是预期的
fail-closed 行为，不应通过关闭校验或手工改库绕过。

## 1. 恢复前准备

1. 进入维护窗口并停止所有应用实例，避免多个实例同时执行恢复。
2. 备份数据库，并确认备份可以恢复。
3. 从受控密码库或编排平台 secret 中取得一次性恢复密码。密码至少 12
   位，不能是 `admin123`，并应满足现场密码策略。
4. 确认日志采集不会记录完整环境变量、进程参数或登录请求正文。

SQLite 示例：

```bash
sqlite3 sop_monitor.db ".backup 'sop_monitor-recovery-backup.db'"
```

PostgreSQL 应使用组织现有的快照或 `pg_dump` 流程，并保留现场审计记录。

## 2. 安全注入恢复密码

优先通过 Docker secret、Kubernetes Secret、systemd credentials、云密钥管理
服务或 CI/CD 受控 secret 注入。不要把密码写入仓库、Compose 文件、镜像、
工单、聊天记录或 shell 命令历史。

文件注入示例：

```bash
install -m 600 /dev/null /run/secrets/ai-sop-admin-recovery
openssl rand -base64 32 > /run/secrets/ai-sop-admin-recovery
```

然后由部署平台的 secret 机制把文件内容注入环境变量
`SOP_ADMIN_RECOVERY_PASSWORD`。只应对需要恢复的实例临时提供该变量。

## 3. 启动与恢复

启动一个应用实例。恢复成功的日志只应包含“已使用恢复密码恢复管理员”及
强制改密状态，不得包含恢复密码或密码哈希。

使用用户名 `admin` 和恢复密码登录。预期结果：

1. 登录响应为 `200`，且 `must_change_password=true`。
2. 改密前访问业务 API 返回 `403`。
3. 调用 `POST /api/auth/change-password`，设置新的独立管理员密码。
4. 新密码登录后 `must_change_password=false`，业务 API 返回 `200`。
5. 恢复前签发的旧 token 返回 `401`。

如恢复密码登录返回 `401`，先检查账号是否被禁用、数据库是否指向正确实例、
部署平台是否真正注入了环境变量。不要通过打印环境变量来排障。

## 4. 恢复后清理

1. 从部署平台删除 `SOP_ADMIN_RECOVERY_PASSWORD`。
2. 删除临时 secret 文件和所有部署副本，确认备份、日志和监控系统没有捕获
   明文。
3. 重启所有实例，确认系统仍能使用新的活动管理员正常启动。
4. 检查 `/api/audit/`，确认登录、失败登录和密码变更记录完整。
5. 调用 `/api/audit/verify`，确认审计哈希链有效。
6. 按组织要求轮换其他受影响凭据；若怀疑数据库或主机已泄露，应同时启动
   安全事件响应。

恢复密码泄露时，应立即删除该 secret、重置管理员密码、撤销活动 token，
检查认证和审计日志，并评估数据库与主机是否需要隔离取证。
