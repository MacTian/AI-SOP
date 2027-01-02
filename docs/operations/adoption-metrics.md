# AI-SOP 运营指标与复盘基线

## 2026-12-29 复核

| 指标 | 当前值 | 口径 |
|---|---:|---|
| Star | 38 | GitHub 仓库公开计数 |
| Fork | 17 | GitHub 仓库公开计数 |
| Fork / Star | 44.7% | 17 / 38 |
| 同时 Star 和 Fork | 8 | 8 人均在分钟级完成双动作 |
| 最近 14 天浏览 | 559 次 / 167 个独立访问者 | GitHub Traffic API |
| 最近 14 天 Clone | 506 次 / 211 个独立 Clone 账号 | 含自动拉取，不等同真实用户 |
| 正式 Release | 3（v0.3.0 / v0.3.1 / v0.3.2） | GitHub Release |
| 部署反馈 Issue | 0 | 填写 `deployment-feedback` 模板的 Issue |
| Open Issue | 0 | 公开 Issue 计数 |

读数与观察：

- 12 月新增 18 Star（占全年 47%），与 v0.3.0–v0.3.2 发版和后续修复节奏重合；
  12 月 16 日单日 +3 Star。
- 独立 Clone 账号（211）多于独立访问者（167），仍以直接拉取为主；
  Fork 已出现 3 个改名衍生项目（`AI-SOP_VUE-PY`、`AI-SOPAdv`、`AI-SOP-2`），
  但所有 Fork 仍为 0 Star、无外部 PR。
- 主要来源：`github.com` 49、Bing 19、Google 9；
  `kaiyuanbang.cn` 7、`relatedrepos.com` 5、`kdocs.cn` 3。
- 访问页面以仓库首页 247 和 `README_zh.md` 130 为主，中文 README 是主入口。
- 关键缺口是「取用多、反馈少」：17 个 Fork 对应 0 条部署反馈。

本轮优化动作（2026-12-29）：

- 中英文 README 顶部增加部署反馈 / 功能建议入口。
- 新增 `feature-request.yml` 功能建议模板，并在 Issue 模板选择页增加
  Fork 改造指南和 English Quick Start 链接。
- `CONTRIBUTING.md` 增加「欢迎的贡献方向（适合首个 PR）」和英文说明。
- 新增 `docs/operations/release-checklist.md`，固定版本号同步与发布检查流程。
- 后续待办：维护者确认是否开启 GitHub Discussions；发布 2–3 个
  `good first issue` 引导首个外部 PR；下一版本按发版检查清单发布。

## 2026-12-24 复核

| 指标 | 当前值 | 口径 |
|---|---:|---|
| Star | 36 | GitHub 仓库公开计数 |
| Fork | 16 | GitHub 仓库公开计数 |
| Open Issue | 0 | 公开 Issue 计数 |
| 正式 Release | 3（v0.3.0 / v0.3.1 / v0.3.2） | GitHub Release |
| 默认分支 CI | 通过 | GitHub Actions 最近一次 main 运行 |

## 2026-12-16 基线

| 指标 | 基线值 | 口径 |
|---|---:|---|
| Star | 31 | GitHub 仓库公开计数 |
| Fork | 15 | GitHub 仓库公开计数 |
| Fork / Star | 48.4% | 15 / 31，体现拿取和改造倾向 |
| 去重 Star/Fork 账号 | 40 | 31 个 Star + 15 个 Fork，6 人重合 |
| 同时 Star 和 Fork | 6 | 6 人全部在 15 分钟内完成双动作 |
| 最近 14 天浏览 | 436 次 / 122 个独立访问者 | GitHub Traffic API |
| 最近 14 天 Clone | 408 次 / 223 个独立 Clone 账号 | 可能包含 CI 或自动拉取 |
| 正式 Release | 0 | 运营优化前的缺口 |
| Open Issue | 0 | 运营优化前的缺口 |

部署反馈入口为
[deployment-feedback.yml](../../.github/ISSUE_TEMPLATE/deployment-feedback.yml)。

## 指标定义

北极星链路：

```text
访问或 Clone -> 成功启动 -> Fork 或固定 Release -> 提交部署反馈 -> PR 或案例
```

| 层级 | 指标 | 说明 |
|---|---|---|
| 触达 | Star、浏览独立数、搜索来源 | 只能说明被发现，不等于使用 |
| 取用 | 独立 Clone、Fork / Star | 当前受众更偏直接拉取和改造 |
| 激活 | 演示成功、部署反馈、`/health` 回传 | 判断首跑是否真的顺畅 |
| 留存 | 固定 Release 的 Fork、更新后再次 Clone | 判断能否长期二次开发 |
| 贡献 | 外部 PR、SOP 示例、部署案例 | 判断是否形成社区闭环 |
| 交付健康 | Release 数量、未解决阻塞、CI 状态 | 防止只有源码没有可用基线 |

## 每周复核命令

仓库总量：

```bash
gh api repos/MacTian/AI-SOP \
  --jq '{stars:.stargazers_count,forks:.forks_count,watchers:.subscribers_count,open_issues:.open_issues_count}'
```

Traffic API 只保留最近 14 天：

```bash
gh api 'repos/MacTian/AI-SOP/traffic/views?per=week'
gh api 'repos/MacTian/AI-SOP/traffic/clones?per=week'
gh api 'repos/MacTian/AI-SOP/traffic/popular/paths'
```

部署反馈与 Release：

```bash
gh issue list --repo MacTian/AI-SOP --state all --limit 100 \
  --json number,title,createdAt \
  --jq '.[] | select(.title | startswith("[部署]"))'
gh issue list --repo MacTian/AI-SOP --state open --limit 100 \
  --json number,title,createdAt
gh release list --repo MacTian/AI-SOP --limit 10
```

外部 Fork PR：

```bash
gh pr list --repo MacTian/AI-SOP --state all --limit 50 \
  --json number,author,createdAt,title
```

每 4 周把以下字段追加到团队或维护者周报：

- Star、Fork、Fork / Star
- 独立 Clone、独立浏览、主要来源
- `README_zh.md` 和 `/health` 相关反馈数量
- 部署反馈问题数、已关闭数、最长未解决天数
- 外部 PR 数和合并数
- 当前 Release 版本和阻塞项

## 30 天观察目标

这些目标用于验证运营优化是否有效，不替代真实用户访谈：

1. `v0.3.0` 已发布，Release 至少包含源码包和前端产物两个资产。
2. 三个入口文档、生产 Compose 和演示 Compose 的契约测试全部通过。
3. 至少收到 3 条包含部署方式、硬件、推理后端和脱敏 `/health` 的部署反馈。
4. 至少出现 1 个外部 Fork PR、SOP 示例或公开适配案例。
5. 不存在超过 7 天且无人回复的首跑阻塞问题。
6. 在 Star 增长的同时，Fork / Star 方向性保持不低于 30%。

## 决策规则

- 同类首跑失败出现 3 次：先修演示、Compose 或 Quick Start，再考虑新增功能。
- 超过一半部署反馈指向同一硬件或推理后端：优先补该路径的部署指南和验收表。
- Fork 增长但部署反馈少：加强部署反馈模板入口和成功/Fork 案例展示。
- 浏览增长但 Clone 不增长：优化首屏价值说明、截图和演示命令，而不是继续堆特性。
- Star 增长但 Release 持续缺失：暂停内容运营，先完成版本和 CI 发布。

## 读数注意事项

- Traffic API 只保留最近 14 天，且 Clone 可能包含自动化任务，不能等同于真实用户数。
- Star 受外部传播影响大，只作为触达指标，不作为唯一成功标准。
- 公开 GitHub 资料只能支持方向性画像，不能推断真实职业、公司、国家或采购意愿。
