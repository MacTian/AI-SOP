# 贡献指南 / Contributing

感谢提交 Bug、部署反馈、SOP 示例、文档修正和 Pull Request。
Thank you for reporting bugs, sharing deployment feedback, or opening a pull request.

## 快速入口

- 还没跑通：先看 [3 分钟离线演示](README_zh.md#方式一3-分钟离线演示)
- 已部署或 Fork：提交 [部署反馈](https://github.com/MacTian/AI-SOP/issues/new?template=deployment-feedback.yml)
- 有想法或需求：提交 [功能建议](https://github.com/MacTian/AI-SOP/issues/new?template=feature-request.yml)
- 发现 Bug：提交 [Bug 报告](https://github.com/MacTian/AI-SOP/issues/new?template=bug-report.yml)
- 安全问题：不要公开提交 Issue，请阅读 [SECURITY.md](SECURITY.md)

## 欢迎的贡献方向（适合首个 PR）

不需要先读完整个仓库，选一个小而完整的方向即可：

- SOP 示例：新增一个可运行的 YAML 模板或在 `docs/` 补充场景说明
- 部署与运维：补充 Docker、PostgreSQL、边缘设备或备份恢复经验
- 推理后端：ONNX / RKNN / TensorRT 的适配说明或问题修复
- 工业集成：Webhook、MQTT、OPC UA / Modbus Bridge 的示例与测试
- 前端与文档：界面文案、中英文翻译、README 截图和链接修正
- Bug 修复：从 Issue 里认领，优先补最小回归测试

维护者会尽量在 7 天内回复新的 Issue 和 PR。不确定是否合适时，先开 Issue 讨论。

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
[`部署反馈`](https://github.com/MacTian/AI-SOP/issues/new?template=deployment-feedback.yml)
模板提交匿名化结果和 `/health` 输出。成功案例和失败案例都欢迎。

## 发版

维护者发版步骤见 [发版检查清单](docs/operations/release-checklist.md)。

## Contributing (English)

1. Fork the repository and branch from `main`.
2. Start with the 3-minute offline demo in [README.md](README.md).
3. Run `python3 -m pytest -q` and `cd frontend && npm ci && npm run build`.
4. Open one focused PR per issue; add a minimal regression test for bug fixes,
   and update the README / CHANGELOG when behavior or configuration changes.
5. Never commit `.env` files, databases, model weights, credentials, or
   unredacted screenshots.

Good first contributions include SOP examples, deployment notes, inference
backend fixes (ONNX / RKNN / TensorRT), integration examples, frontend
translations, and documentation fixes. For deployment results, use the
[deployment report](https://github.com/MacTian/AI-SOP/issues/new?template=deployment-feedback.yml)
template; for security issues, follow [SECURITY.md](SECURITY.md).
