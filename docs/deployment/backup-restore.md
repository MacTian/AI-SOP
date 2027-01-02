# 备份与恢复（Backup and Restore）

本文适用于单机 Docker Compose / 本地部署的 AI-SOP。备份内容包含：

- 数据库：SQLite 文件（主库 + outbox / alert / 审计等全部表）或 PostgreSQL dump
- `sop_definitions/`、`screenshots/`、`runtime/`、`trained_models/`
- `sop_bindings.yaml`、`dead_letters.jsonl`、`models/trusted_models.json`（存在时）

## 1. 立即备份

```bash
chmod +x scripts/backup.sh scripts/restore.sh
scripts/backup.sh
# 默认输出到 ./backups/<UTC 时间戳>/
```

备份脚本会：

1. 对 SQLite 使用 `sqlite3` Python 在线 backup API（WAL 模式下安全）；
2. 对 PostgreSQL 使用 `pg_dump --format=custom`；
3. 打包运行时目录，写入 `manifest.txt` 与 `SHA256SUMS`。

将 `backups/` 复制到异机或对象存储；不要把唯一副本留在本机。

## 2. 定时备份

例如每天 02:30 执行：

```cron
30 2 * * * cd /opt/ai-sop && ./scripts/backup.sh >> /var/log/ai-sop-backup.log 2>&1
```

并在 `backups/` 之外保留至少 7 个日备份；旧备份清理建议由外部脚本按日期删除。

## 3. 恢复

```bash
scripts/restore.sh backups/20261224T023000Z
# 非交互环境：
scripts/restore.sh backups/20261224T023000Z --yes
```

恢复脚本会：

1. 校验 `SHA256SUMS`；
2. 先自动做一份 `backups/pre-restore/` 安全备份；
3. 恢复数据库；
4. 解包运行时文件。

Docker 部署请先 `docker compose stop sop-monitor`，恢复后 `docker compose up -d`；
注意 Compose 使用命名卷，宿主机上的 `./backups` 需通过 `docker exec` / 卷挂载访问，
或直接在备份时把 `SOP_DATABASE_URL` 指向容器内路径。

## 4. 恢复后验证

```bash
curl -fsS http://127.0.0.1:8000/health | python3 -m json.tool
# 以管理员登录后：
curl -fsS -H "Authorization: Bearer <token>" \
  http://127.0.0.1:8000/api/audit/verify
curl -fsS -H "Authorization: Bearer <token>" \
  http://127.0.0.1:8000/api/maintenance/status
```

确认 `/health` 的 `status`、`outbox.dead`、`inference_health` 与备份时刻一致，
审计链 `valid=true`，再恢复相机/PLC 连接。

## 5. 数据保留

运行时默认会清理过期操作记录与孤立截图（`SOP_RETENTION_ENABLED=true`，
记录 90 天、截图 30 天）。可在 `.env` 调整：

```bash
SOP_RETENTION_ENABLED=true
SOP_RECORD_RETENTION_DAYS=90
SOP_SCREENSHOT_RETENTION_DAYS=30
SOP_RETENTION_MAX_DELETE_PER_RUN=5000
SOP_RETENTION_CHECK_INTERVAL_SECONDS=3600
SOP_DISK_MIN_FREE_PERCENT=10
```

管理员可调用 `POST /api/maintenance/cleanup` 立即执行，`GET /api/maintenance/status`
查看磁盘余量与保留配置。审计表 `audit_events` 为 append-only，不参与自动删除，
请通过备份归档并在合规期限外由外部流程管理。
