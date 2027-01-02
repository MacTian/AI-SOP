# 快速开始（中文）

## 1. 离线演示

```bash
docker compose -f docker-compose.demo.yml up --build
```

打开 `http://localhost:8000`，使用 `admin / admin123` 登录。首次登录会强制修改
密码。无需摄像头或 GPU；演示 SOP 完成后自动重启，容器重建时镜像内绑定会重置。

清理：

```bash
docker compose -f docker-compose.demo.yml down -v
```

## 2. 生产或试点 Docker 部署

```bash
cp .env.example .env
# 设置 SOP_INITIAL_ADMIN_PASSWORD、SOP_SECRET_KEY（openssl rand -hex 32）
docker compose up --build
```

生产模式要求配置初始管理员密码与 `SOP_SECRET_KEY`，并默认保持严格推理模式。
`SOP_ENVIRONMENT=production` 时缺少稳定的 `SOP_SECRET_KEY` 会拒绝启动。

使用 PostgreSQL：

```bash
# 在 .env 中设置 POSTGRES_PASSWORD
docker compose -f docker-compose.yml -f docker-compose.postgres.yml \
  run --rm sop-monitor python3 -m alembic upgrade head
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up --build -d
```

## 3. 本地开发

```bash
source ~/.nvm/nvm.sh && nvm use
python3 -m pip install -r requirements.txt
cd frontend && npm ci && cd ..
./scripts/run_spa.sh
```

## 文档

- [中文完整文档](README_zh.md)
- [English Documentation](README.md)
- [备份与恢复](docs/deployment/backup-restore.md)
- [部署反馈](https://github.com/MacTian/AI-SOP/issues/new/choose)
