# 2026-12-24 生产化加固与体验优化记录

## 已完成批次

- 批次 1：异步路由去阻塞与上传限制、数据保留清理与磁盘告警、备份/恢复脚本与手册、
  登录限流、安全响应头、生产模式 `SOP_SECRET_KEY` fail-closed。
- 批次 2：在制 SOP 状态快照与重启恢复、操作记录分页与流式 CSV 导出（显式截断头）、
  SOP 版本历史与回滚、Prometheus `/metrics` + `X-Request-ID` 访问日志、Admin 管理页、
  PostgreSQL Compose override、中文 Quickstart。
- 批次 3：真实录制特征 LSTM 训练（会话导出 NPZ + 上传 NPZ + 分层验证集/混淆矩阵）、
  Training 页面入口、Vitest 前端测试、i18n 基础设施与主要页面中英切换、CI/文档同步。

## 验证记录

- 后端：`SOP_CAMERA_ENABLED=false python3 -m pytest tests/ -q` → 566 passed, 4 skipped
  （含新增测试文件 `test_operations_hardening.py`、`test_batch2_operability.py`、
  `test_lstm_real_data.py`）。
- 前端：`npm test` → 4 个测试文件 8 个用例通过；`npm run build` 成功；
  `npm audit --audit-level=moderate` → 0 vulnerabilities。
- Compose：`docker compose config --quiet`、bridge profile、PostgreSQL override 均通过。
- 脚本：`bash -n scripts/backup.sh scripts/restore.sh`、临时 SQLite 备份冒烟通过。

## 仍未完成（硬件/产品前提）

- RKNN/TensorRT 真机 FPS、数值对齐与长稳验收需要 RK3588/CUDA 设备。
- GigE Vision/硬件触发采集需要现场相机与厂商 SDK。
- 多站点/多租户管理仍为设计稿，需试点确认租户、拓扑与数据归属。
- 外部 MQTT/TLS、OPC UA 安全策略需按现场网络策略配置与验证。

---

# Phase 5: P1 工业集成（规划中）

详细计划：`docs/superpowers/plans/2026-12-03-p1-industrial-integration.md`

- [x] M1 — P1-1 ONNX Runtime 部署路径 ✅
- [x] M2 — P1-4 海康/大华/华睿 RTSP 预设 ✅

### M1 完成记录（2026-12-03）

- 新增 `DetectorBackend` 协议与 `create_detector()` 工厂，替换 4 处直接 `Detector()` 构造。
- ONNX 适配器：letterbox、raw/端到端输出解码、per-class NMS、类名 sidecar、Provider 校验、strict 模式。
- torch 懒加载：未配置时序模型时应用启动不导入 torch（子进程验证）。
- 新增 `requirements-onnx.txt`、`scripts/export_onnx.py`、benchmark `--backend/--provider/--device` 与 runtime 元数据。
- 验证：231 个测试通过；真实 onnxruntime 1.23.2 + 微型 ONNX 模型端到端；benchmark CLI 实跑。
- 待补：真实 YOLO26 导出模型的数值对齐（需下载/导出权重，放在 M2 前完成）。

### M2 完成记录（2026-12-03）

- 新增 `backend/camera/presets.py`：海康/大华/华睿 URI → RTSP，主/子码流、通道、端口、凭据编码。
- `CameraSource` 支持厂商 scheme；多摄像头可混用 `0,hikvision://...`。
- 新增 `SOP_CAMERA_ENABLED`、`SOP_CAMERA_RTSP_TRANSPORT`、`SOP_CAMERA_RTSP_OPEN_TIMEOUT_SECONDS`。
- CI/release 显式关闭摄像头（`SOP_CAMERA_ENABLED=false`），不再依赖打开失败被容忍。
- 验证：245 个测试通过；离线黄金 URL、脱敏、混合源、ffmpeg 选项均覆盖。

### M3 完成记录（2026-12-03）

- `SopEvent` 与事件信封新增稳定 `event_id`；`EventDispatcher.emit` 只分配一次，重试/重放不变。
- 新增 `integration_acks` 表与 `POST/GET /api/integrations/acks`，支持 JWT 或 `X-AI-SOP-Ack-Token`，重复 ack 幂等。
- 新增独立 `bridge/`：MQTT 订阅 → 状态码映射 → OPC UA/Modbus 写 tag → 轮询 ack → 回写；按 `event_id` 去重，支持 ack/超时。
- 提供 `bridge/config.example.yaml`、独立依赖与 Dockerfile；compose 增加 `bridge` profile。
- 验证：264 个测试通过；真实 PLC/OPC UA 联调仍需现场设备（已列为人工清单）。

### M4 完成记录（2026-12-03/04）

- RBAC：admin/operator/viewer 集中策略 `enforce_access`；用户管理端点；停用用户 REST/WS 均失效；最后管理员保护。
- 审计：`audit_events` 追加式表 + SHA-256 哈希链；`GET /api/audit/` 与 `/verify`；SQLite 触发器拒绝 UPDATE/DELETE。
- PostgreSQL：`SOP_DATABASE_URL` 条件化 engine（pool_pre_ping/池参数）、timezone-aware DateTime、psycopg 依赖、CI 增加 postgres:16 冒烟任务。
- 测试隔离：conftest 在导入前指向临时 SQLite；CI 显式 `SOP_CAMERA_ENABLED=false`。
- 验证：271 通过 + 1 个 PG 冒烟（CI opt-in）；本地以 `SOP_CAMERA_ENABLED=false` 复跑通过。
- Alembic 基线（0001_initial）与 SQLite → PostgreSQL 搬迁脚本已完成；迁移指南见 `docs/deployment/postgres-migration.md`。

### M5 完成记录（2026-12-04）

- `create_detector` 支持 `rknn` / `tensorrt`；RKNN 复用 ONNX 预处理、解码与 NMS，通过 `rknnlite` 适配。
- TensorRT 提供契约与严格失败行为；真实 session 适配器需在 CUDA 主机实现。
- 新增边缘部署文档 `docs/deployment/edge-rknn-tensorrt.md`（导出、配置、验收清单）。
- 验证：6 个新增测试通过（工厂分派、fake session 解码、strict/mock 降级）；真机 FPS/数值对齐待硬件。
- 待办：RK3588/RTX 设备到位后完成 P95 基准与数值对齐。
- [x] M3 — P1-3 OPC UA / Modbus TCP bridge ✅
- [x] M4 — P1-5 PostgreSQL + RBAC + 不可变审计 ✅（Alembic 与 PG 数据搬迁脚本待办）
- [x] M5 — P1-2 RKNN / TensorRT 适配器 ✅（骨架/mock/文档；真机验收待硬件）

## P2 进展（2026-12-04）

- [x] P2-1 时序后端抽象：`TemporalVoterBackend` 协议 + ONNX 投票器 + 后缀工厂
- [x] P2-2 基准套件：`scripts/benchmark_suite.py` + manifest + model card
- [x] P2-4 插件 SDK 文档：`docs/plugin-sdk.md`
- [ ] P2-3 多站点管理：设计稿 `docs/superpowers/plans/2026-12-04-p2-multi-site-design.md`，需先确定租户/拓扑

### 审查修复记录（2026-12-04）

- 审计链并发：进程内锁 + `prev_hash` 唯一索引 + savepoint 重试；并发测试通过。
- ACK 权限：viewer 写 ACK 返回 403，仅 admin/operator 或设备 token。
- Bridge：已观测 ack 不再降级为 timeout；通知失败退避；edge ack 模式；写失败上报 `failed`；按映射校验 transport 配置。
- PostgreSQL：Alembic 增加 append-only 触发器，PG CI 冒烟验证 UPDATE/DELETE 被拒。
- ONNX：strict 要求类名 sidecar；端到端判断不再依赖 sidecar 长度，并限制 anchor 数量。
- 迁移：naive datetime 按 UTC 归一；测试状态改到临时目录，PG 测试需 `SOP_TEST_DATABASE_URL` 显式开启。

---

# Phase 4 完善计划

## P4-1: 用户认证（JWT） ✅

**问题**: 所有 API 端点无认证，任何人可访问。

**方案**: JWT Token 认证，默认管理员账户，前端登录页 + 路由守卫。

### 后端

| 文件 | 变更 |
|------|------|
| `backend/config.py` | 新增 `secret_key`、`token_expire_minutes`、`default_admin_password` 配置 |
| `backend/models/user.py` | 新建 User ORM 模型（id, username, hashed_password, role, created_at） |
| `backend/models/database.py` | users 表自动创建 + 种子管理员账户 |
| `backend/api/auth.py` | 新建：POST /api/auth/login、GET /api/auth/me、get_current_user 依赖 |
| `backend/main.py` | 注册 auth_router |
| `backend/api/sop.py` | 添加 auth 依赖 |
| `backend/api/monitor.py` | 添加 auth 依赖 |
| `backend/api/stats.py` | 添加 auth 依赖 |
| `backend/api/alert_config.py` | 添加 auth 依赖 |
| `backend/api/training.py` | 添加 auth 依赖 |
| `backend/api/video_analysis.py` | 添加 auth 依赖 |
| `requirements.txt` | 新增 python-jose、passlib |

### 前端

| 文件 | 变更 |
|------|------|
| `frontend/src/api/http.js` | 新建：axios 实例 + 请求拦截器（注入 Token）+ 响应拦截器（401 跳转） |
| `frontend/src/stores/auth.js` | 新建：Pinia 认证状态（token, user, login, logout） |
| `frontend/src/views/Login.vue` | 新建：登录页面 |
| `frontend/src/router/index.js` | 新增 /login 路由 + beforeEach 守卫 |
| `frontend/src/App.vue` | 导航栏增加用户信息 + 退出按钮，未登录隐藏导航 |
| `frontend/src/stores/monitor.js` | axios → http 实例 |
| `frontend/src/views/Dashboard.vue` | axios → http 实例 |
| `frontend/src/views/History.vue` | axios → http 实例 |
| `frontend/src/views/Training.vue` | axios → http 实例 |
| `frontend/src/components/TemplateSelector.vue` | axios → http 实例 |
| `frontend/src/components/StatsChart.vue` | axios → http 实例 |
| `frontend/src/components/AlertPanel.vue` | axios → http 实例 |
| `tests/conftest.py` | 新增 auth_headers fixture |
| `tests/test_api.py` | 所有测试添加 auth_headers + 新增 4 个认证测试 |

### 认证策略
- 公开端点：`/api/auth/login`、`/`、`/health`、`/video/*`、`/ws`、`/docs`、`/openapi.json`
- 保护端点：所有 `/api/sop`、`/api/monitor`、`/api/training`、`/api/stats`、`/api/alerts`、`/api/video/analyze`
- 默认管理员：admin / admin123（首次启动自动创建）

### 验证
- 125 个测试全部通过（含 4 个新增认证测试）
- 前端构建成功

---

# Phase 4 完善计划

## P0-1: 命中帧确认机制（防误触发） ✅

**问题**: 当前 StateMachine 单次检测匹配即推进状态（PENDING→ACTIVE→COMPLETED），容易因单帧误检导致步骤跳过。

**方案**: 在 `StepRule` 中新增 `confirm_frames` 字段（默认 3），StateMachine 要求连续 N 帧检测到目标才确认步骤完成。

**修改文件**:
- `backend/sop/schema.py` — StepRule 增加 `confirm_frames: int = 3`
- `backend/sop/state_machine.py` — SopInstance 增加 `_consecutive_hits` 计数器，process_event 中累计连续命中次数，达到阈值才 complete_step；新增 reset_step_hits 方法；get_state_dict 包含命中进度
- `backend/config.py` — 新增 `default_confirm_frames: int = 3` 全局默认值
- `tests/test_state_machine.py` — 新增 4 个命中帧确认测试用例 + 修复 1 个旧测试
- `sop_definitions/templates/*.yaml` — 4 个模板中增加 confirm_frames: 3
- 全部 95 个测试通过

## P0-2: 自动截图归档 ✅

**问题**: 步骤完成时仅写 OperationRecord（无图像），无法事后回溯。

**方案**: 步骤完成时自动保存当前帧到 `screenshots/` 目录，OperationRecord 增加 `screenshot_path` 字段。

**修改文件**:
- `backend/models/record.py` — OperationRecord 增加 `screenshot_path` 字段
- `backend/models/database.py` — init_db 增加自动迁移逻辑，给已有表添加新列
- `backend/main.py` — on_detection 回调中，步骤完成时调用 save_screenshot 保存截图
- `backend/api/video.py` — 新增 `save_screenshot()` 函数和 `/video/screenshots/{filename}` 静态服务端点
- `backend/api/monitor.py` — records 响应中包含 screenshot_path
- `.gitignore` — 排除 screenshots/ 目录
- `frontend/src/views/History.vue` — 记录表格增加 Screenshot 列（View 按钮），点击弹出大图预览模态框

## P0-3: 日志导出（CSV） ✅

**问题**: History 页面仅展示，无法导出数据。

**方案**: 后端新增 CSV 导出接口，前端增加导出按钮。

**修改文件**:
- `backend/api/monitor.py` — 新增 `GET /api/monitor/records/export` CSV 导出端点（StreamingResponse）
- `frontend/src/views/History.vue` — 增加"Export CSV"按钮，带 SOP 筛选参数打开下载

## 实施顺序
1. P0-1 命中帧确认（后端核心逻辑）
2. P0-2 自动截图归档（后端+前端）
3. P0-3 日志导出（后端+前端）
4. 运行测试验证

## 验证方式
1. 命中帧：连续检测不到 N 帧时不推进状态，达到 N 帧后才完成
2. 截图：步骤完成后 `screenshots/` 目录有对应图片，History 页面可查看
3. 导出：点击 Export CSV 按钮下载包含筛选结果的 CSV 文件

## Review

**全部 P0 任务完成。** 修改了 10 个文件，新增 4 个测试用例，95 个测试全部通过。

### 变更汇总

| 文件 | 变更 |
|------|------|
| `backend/sop/schema.py` | StepRule 增加 `confirm_frames` 字段 |
| `backend/config.py` | 新增 `default_confirm_frames` 配置 |
| `backend/sop/state_machine.py` | 命中帧确认逻辑 + `reset_step_hits` + state_dict 命中进度 |
| `backend/models/record.py` | OperationRecord 增加 `screenshot_path` 列 |
| `backend/models/database.py` | 自动迁移：给已有表添加新列 |
| `backend/main.py` | 步骤完成时自动截图 + screenshot_path 写入记录 |
| `backend/api/video.py` | `save_screenshot()` + `/video/screenshots/{filename}` 端点 |
| `backend/api/monitor.py` | records 包含 screenshot_path + CSV 导出端点 |
| `frontend/src/views/History.vue` | 截图查看 + 大图预览 + Export CSV 按钮 |
| `sop_definitions/templates/*.yaml` | 4 个模板增加 confirm_frames: 3 |
| `tests/test_state_machine.py` | 4 个新测试 + 1 个旧测试修复 |
| `.gitignore` | 排除 screenshots/ 目录 |

---

## P1: LSTM 时序动作识别 ✅

**问题**: 仅靠单帧 YOLO + 规则匹配，无法处理动作时序关系，步骤识别不稳定。

**方案**: 集成 MediaPipe 手部关键点 + LSTM 时序分类器 + 多尺度窗口投票。

### 新增文件

| 文件 | 功能 |
|------|------|
| `backend/inference/hand_extractor.py` | MediaPipe HandLandmarker 手部 21 关键点提取（126 维特征） |
| `backend/inference/feature_fusion.py` | YOLO 检测特征（80 类 count+conf）+ 手部特征融合（206 维） |
| `backend/inference/lstm_classifier.py` | LSTM 分类器 + MultiScaleVoter 多尺度窗口投票 |
| `backend/inference/mock_data.py` | 合成训练数据生成（模拟 5 步 SOP 的检测+手部特征） |
| `backend/inference/lstm_trainer.py` | LSTM 模型训练器（PyTorch） |
| `backend/inference/models/hand_landmarker.task` | MediaPipe 手部检测模型（7.5MB） |
| `tests/test_lstm.py` | 13 个测试（手部提取、特征融合、LSTM、投票、数据生成、训练） |

### 修改文件

| 文件 | 变更 |
|------|------|
| `backend/api/training.py` | 新增 `/api/training/lstm/train` 和 `/api/training/lstm/status` 端点 |
| `backend/main.py` | 初始化 LstmTrainer 并注入 training API |
| `frontend/src/views/Training.vue` | 新增 LSTM 训练面板（参数配置、训练按钮、进度条、结果显示） |

### 验证
- 108 个测试全部通过（含 13 个新增 LSTM 测试）
- 前端构建成功
- 合成数据训练 30 epochs，准确率可达 90%+

---

## P3: Docker 部署 + 多摄像头 + 顺序约束 ✅

### P3-1: Docker 部署
- Dockerfile（多阶段构建：前端 build + 后端运行）
- docker-compose.yml（单服务，含设备挂载、卷映射、环境变量）
- requirements.txt（Python 依赖清单）
- main.py 增加静态文件服务（SPA catch-all 路由）

### P3-2: 多摄像头支持
- config 新增 `camera_devices` 字段（逗号分隔设备号列表）
- `backend/camera/multi_camera.py` — MultiCameraManager，每个摄像头独立推理线程
- `backend/api/video.py` — 新增 `/video/cameras` 和 `/video/stream/{camera_id}` 端点
- `tests/test_multi_camera.py` — 9 个测试用例

### P3-3: 顺序约束强化
- config 新增 `strict_order` 字段（默认 False）
- StateMachineEngine 接收 strict_order 参数并传递给 SopInstance
- SopInstance.process_event 中 strict_order 模式下拒绝非当前步骤事件
- `tests/test_state_machine.py` — 新增 4 个 strict_order 测试

### 验证
- 121 个测试全部通过（含 13 个新增测试）

---

## P2: 视频文件分析 + Top3 候选显示 ✅

### P2-1: 视频文件分析

**问题**: 仅支持摄像头实时流，无法分析录制的视频文件。

**方案**: 新增视频上传分析端点，逐帧检测并匹配 SOP 规则。

**新增文件**:
- `backend/api/video_analysis.py` — `POST /api/video/analyze` 端点，接受视频文件上传，逐帧 YOLO 检测 + SOP 规则匹配，返回时间线匹配结果

**修改文件**:
- `backend/main.py` — 导入并注册 video_analysis_router，注入 detector/preprocessor/rule_engine/sop_manager
- `frontend/src/views/Dashboard.vue` — 视频流下方增加文件上传控件，显示分析结果（时长、采样帧数、匹配事件、时间线）

### P2-2: Top3 候选步骤显示

**问题**: 用户无法看到系统当前识别的候选步骤及置信度。

**方案**: 每次检测后计算所有 SOP 步骤的匹配分数，保留 Top3 并在 Dashboard 展示。

**修改文件**:
- `backend/api/monitor.py` — 新增 `_latest_candidates` 缓存、`update_candidates()` 函数、`GET /api/monitor/detection/candidates` 端点
- `backend/main.py` — on_detection 回调中计算所有步骤匹配分数（score = avg_conf × match_ratio），排序取 Top3，调用 update_candidates
- `frontend/src/views/Dashboard.vue` — 新增 Top Detection Candidates 区域，显示 Top3 候选（排名、步骤名、SOP、置信度、匹配对象），每 3 秒轮询更新

### 验证
- 108 个测试全部通过
- 前端构建成功

---

# 2027-01-02 开源反馈 Issue 处理（#4 / #5 / #6）

- [x] #5 Webhook HMAC 接收端最小示例：`docs/integrations/webhook-hmac-receiver.md`
  （标准库 Python 接收端，原始请求体 HMAC-SHA256 + `hmac.compare_digest`，
  401/200 自测通过；README 中英文加入口链接）
- [x] #6 ONNX Runtime CPU 实测部署指南：`docs/deployment/onnx-cpu.md`
  （yolo26n 导出 + i9-12950HX/WSL2 实测：ONNX CPU 33.37 fps / P50 23.55ms /
  P95 49.27ms，torch CPU 基线 9.22 fps；含本地与 Docker 启动、`/health`
  实测输出与已知限制；`.gitignore` 忽略导出的模型文件）
- [x] #4 SOP 示例模板与场景说明：`sop_definitions/templates/cable_assembly.yaml`
  + `docs/sop-templates.md`（线束装配 5 步流程、视角/对象/误报规避/标定步骤；
  README 中英文模板数量与说明同步）
- [x] 文档契约测试：`tests/test_docs_contract.py` 新增 3 份文档与链接校验；
  `tests/test_template_judgment.py` 纳入 `cable_assembly`
- 验证：全量后端测试 576 passed, 4 skipped；目标契约/模板/API 测试 46 passed；
  接收端实测有效签名 200 / 无效签名 401；ONNX 服务 `/health` 实测
  `mode=ready, backend=onnx`；前端测试 8 passed、构建成功
