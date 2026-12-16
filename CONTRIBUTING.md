# 贡献指南

感谢提交 Bug、部署反馈、SOP 示例、文档修正和 Pull Request。

## 开发前

1. Fork 仓库并从 `main` 创建分支。
2. 按 `README_zh.md` 的离线演示或本地开发模式启动。
3. 不要提交 `.env`、数据库、模型权重、截图中的敏感内容或设备凭据。

## 验证命令

```bash
python3 -m pytest -q
cd frontend && npm ci && npm run build
```

涉及 Docker 时再运行：

```bash
docker compose config >/dev/null
docker compose -f docker-compose.demo.yml config >/dev/null
```

## 提交要求

- 每个 PR 只解决一个清晰问题。
- 修复 Bug 时补充最小回归测试。
- 修改配置、API、部署或演示行为时同步更新中英文 README 和 CHANGELOG。
- 工业集成示例必须注明“非安全联锁”，不得承诺未经现场验证的安全等级。

## 部署反馈

如果 Fork 后用于摄像头、PLC、MES、Webhook、MQTT 或边缘硬件，请通过
`部署反馈` 模板提交匿名化结果和 `/health` 输出。成功案例和失败案例都欢迎。

安全问题不要公开提交 Issue，请阅读 `SECURITY.md`。
