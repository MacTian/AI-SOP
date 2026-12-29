# 发版检查清单

适用：发布正式版本（`vX.Y.Z`）。发布由推送 tag 触发
`.github/workflows/release.yml`，自动运行后端测试、前端测试与构建，
并创建包含源码包和前端静态产物的 GitHub Release。

## 1. 发版前

- [ ] 确认 `main` 分支 CI 通过，工作区没有未提交改动。
- [ ] 把 `CHANGELOG.md` 的 `## Unreleased` 改成 `## X.Y.Z - YYYY-MM-DD`，
      并新增空的 `## Unreleased` 供下次使用。
- [ ] 同步版本号（`tests/test_version_contract.py` 会校验一致性）：
      - `backend/version.py` 的 `__version__`
      - `frontend/package.json` 的 `version`
      - `frontend/package-lock.json` 的根 `version` 与 `packages[""].version`
      - `tests/test_version_contract.py` 中的版本断言
      - `CLAUDE.md` 的「版本」行
- [ ] 如有破坏性变更，在 CHANGELOG 对应条目下写清升级步骤。

## 2. 本地验证

```bash
python3 -m pytest -q
cd frontend && npm ci && npm test && npm run build && cd ..
docker compose config >/dev/null
docker compose -f docker-compose.demo.yml config >/dev/null
```

涉及容器或部署行为变更时，再执行一次离线演示冒烟，并在 PR 中记录结果。

## 3. 打标签并发布

```bash
git tag -a vX.Y.Z -m "AI-SOP vX.Y.Z"
git push origin vX.Y.Z
```

等待 GitHub Actions 的 `Release` 工作流完成，检查：

- [ ] Release 页面有 `ai-sop-vX.Y.Z-source.tar.gz` 与
      `ai-sop-vX.Y.Z-frontend-static.tar.gz` 两个资产。
- [ ] Release notes 正确概括主要变更（工作流默认 `--generate-notes`，
      如不准确可手动补充）。
- [ ] 用该 tag 走一遍 README 的 3 分钟离线演示命令。

## 4. 发布后

- [ ] 更新 `docs/operations/adoption-metrics.md`：正式 Release 数量、
      当周 Star/Fork 和已修复的阻塞问题。
- [ ] 在相关 Issue / PR 中引用 Release 链接并关闭已解决的条目。
- [ ] 下次发版建议间隔不超过 4 周，或在积累到用户可见改动后尽快发布，
      避免 `Unreleased` 长期堆积。
