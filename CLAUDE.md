# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with this repository.

## Project Overview

**AI SOP Monitor** — AI 实时 SOP 合规监控系统。通过摄像头采集画面，使用 YOLOv8 目标检测 + MediaPipe 手部关键点 + LSTM 时序分类器，实时判断操作人员是否按标准作业流程（SOP）执行操作。

- **后端**: FastAPI + SQLAlchemy + SQLite + PyTorch
- **前端**: Vue 3 + Pinia + Vue Router + TailwindCSS + ECharts + Vite
- **AI**: YOLOv8 (目标检测) + MediaPipe Hand Landmarker (手部关键点) + LSTM (时序动作识别)
- **版本**: 0.3.2

## Development Commands

### Backend

```bash
# 安装依赖
pip install -r requirements.txt

# 启动后端
cd backend && python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000

# 运行所有测试
python -m pytest tests/ -v

# 运行单个测试文件
python -m pytest tests/test_api.py -v

# 运行单个测试
python -m pytest tests/test_state_machine.py::TestStateMachine::test_basic_transition -v

# 导出 ONNX 模型（开发机，需 ultralytics）
python scripts/export_onnx.py models/yolo26n.pt --output models/yolo26n.onnx

# 应用数据库迁移（PostgreSQL/生产）
alembic upgrade head
```

### Frontend

```bash
# 安装依赖
cd frontend && npm install

# 启动开发服务器
npm run dev

# 构建生产版本
npm run build

# 类型检查
npx vue-tsc --noEmit
```

### Docker

```bash
# 构建并启动
docker-compose up --build

# 停止
docker-compose down
```

### 一键启动（脚本）

```bash
# 同时启动前后端
bash scripts/run_all.sh

# 仅后端
bash scripts/run_backend.sh

# 仅前端
bash scripts/run_frontend.sh
```

## Environment Configuration

所有配置通过环境变量设置，前缀为 `SOP_`。参见 `backend/config.py`：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `SOP_CAMERA_ENABLED` | true | 设为 false 时仅运行 API |
| `SOP_CAMERA_DEVICE` | 0 | 摄像头设备索引、流地址或厂商 URI |
| `SOP_CAMERA_DEVICES` | "" | 多摄像头源（逗号分隔） |
| `SOP_CAMERA_LOOP_FILE` | false | 本地视频文件 EOF 后循环，仅对文件源生效 |
| `SOP_CAMERA_RTSP_TRANSPORT` | "" | RTSP 传输：tcp/udp/空 |
| `SOP_CAMERA_RTSP_OPEN_TIMEOUT_SECONDS` | 10 | RTSP 打开/读取超时 |
| `SOP_CAMERA_FPS` | 15 | 采集帧率 |
| `SOP_MODEL_PATH` | models/yolo26n.pt | YOLO 模型路径 |
| `SOP_CONFIDENCE_THRESHOLD` | 0.5 | 检测置信度阈值 |
| `SOP_INFERENCE_INTERVAL` | 0.5 | 推理间隔（秒） |
| `SOP_INFERENCE_BACKEND` | torch | 检测后端：`torch`、`onnx`、`rknn`、`tensorrt` 或 `mock` |
| `SOP_ONNX_MODEL_PATH` | models/yolo26n.onnx | ONNX 模型路径 |
| `SOP_ONNX_CLASS_NAMES_PATH` | "" | 类名 sidecar，默认 `<model>.names.json` |
| `SOP_INFERENCE_PROVIDER` | CPUExecutionProvider | ONNX Runtime Provider |
| `SOP_INFERENCE_DEVICE` | "" | Torch 设备（空白自动） |
| `SOP_INFERENCE_STRICT` | true | 失败时拒绝启动，不静默降级 |
| `SOP_ALLOW_MOCK_INFERENCE` | false | 仅显式允许时使用 mock，并报告 degraded |
| `SOP_RKNN_MODEL_PATH` | models/yolo26n.rknn | RKNN 模型路径 |
| `SOP_TENSORRT_ENGINE_PATH` | models/yolo26n.engine | TensorRT engine 路径 |
| `SOP_DEFAULT_CONFIRM_FRAMES` | 3 | 确认步骤所需的连续命中帧数 |
| `SOP_STRICT_ORDER` | true | 是否严格按顺序执行步骤（合规默认开启） |
| `SOP_ALERT_COOLDOWN` | 30 | 重复告警冷却时间（秒） |
| `SOP_ENVIRONMENT` | development | `production` 时未配置 `SOP_SECRET_KEY` 拒绝启动 |
| `SOP_SECRET_KEY` | (内置默认) | JWT 签名密钥 |
| `SOP_STATE_PATH` | sop_state.json | 在制 SOP 状态快照路径 |
| `SOP_LOGIN_RATE_LIMIT_ATTEMPTS` | 5 | 登录失败限流阈值 |
| `SOP_LOGIN_LOCKOUT_SECONDS` | 900 | 登录锁定时间 |
| `SOP_RETENTION_ENABLED` | true | 定时清理过期记录/截图 |
| `SOP_RECORD_RETENTION_DAYS` | 90 | 操作记录保留天数 |
| `SOP_SCREENSHOT_RETENTION_DAYS` | 30 | 孤立截图保留天数 |
| `SOP_METRICS_TOKEN` | "" | `/metrics` 可选 Bearer token |
| `SOP_LOG_JSON` | false | JSON 结构化访问日志 |
| `SOP_LSTM_DATASET_MAX_BYTES` | 67108864 | LSTM NPZ 数据集上传上限 |
| `SOP_TOKEN_EXPIRE_MINUTES` | 480 | JWT 过期时间 |
| `SOP_INITIAL_ADMIN_PASSWORD` | "" | 首次生产启动必须配置，首次登录强制改密 |
| `SOP_DEMO_MODE` | false | 仅显式开启的演示模式允许 `admin123` |
| `SOP_DEMO_REPEAT_SOP` | false | 演示模式下完成 SOP 后自动重启 |
| `SOP_DEMO_REPEAT_DELAY_SECONDS` | 3 | 演示 SOP 完成后等待多久再重启（秒） |
| `SOP_INTEGRATION_ACK_TOKEN` | "" | ack API 的设备 token（可选） |
| `SOP_DATABASE_URL` | sqlite:///./sop_monitor.db | 数据库连接串（PostgreSQL: `postgresql+psycopg://...`） |

## High-Level Architecture

### 数据流

```
Camera(s) → CameraCapture (thread) → ImagePreprocessor → YOLOv8 Detector
                                                          ↓
                                                   MediaPipe HandExtractor
                                                          ↓
                                                   GestureClassifier
                                                          ↓
                                                   FeatureFusion (YOLO + hand = 286-dim)
                                                          ↓
                                                   LSTM MultiScaleVoter (可选)
                                                          ↓
                                                   RuleEngine.evaluate()
                                                          ↓
                                                   StateMachineEngine.process_event()
                                                          ↓
                                        ┌─────────────────┼─────────────────┐
                                   AlertManager      DB Record (SQLite)    WebSocket → Frontend
                                        ↓
                                   Screenshot saved
```

### 后端模块结构

```
backend/
├── main.py                    # FastAPI 入口，lifespan 管理
├── config.py                  # Pydantic Settings (SOP_ 前缀环境变量)
├── api/                       # REST API 路由层
│   ├── auth.py               # JWT 认证 (login, me)
│   ├── ws.py                 # WebSocket 实时推送 + 心跳
│   ├── sop.py                # SOP CRUD + 模板
│   ├── monitor.py            # 状态、告警、记录、CSV 导出、Top3 候选
│   ├── video.py              # MJPEG 流、截图、多摄像头
│   ├── video_analysis.py     # 视频文件上传 + 离线分析
│   ├── alert_config.py       # 告警规则 CRUD
│   ├── stats.py              # 统计 (时序、检测、汇总)
│   └── training.py           # 训练会话 + LSTM 训练
├── camera/                    # 摄像头采集
│   ├── capture.py            # OpenCV 线程化采集
│   ├── presets.py            # 海康/大华/华睿 RTSP URL 预设
│   ├── multi_camera.py       # 多摄像头管理器
│   └── preprocessor.py       # 图像预处理 (ROI, resize, JPEG)
├── inference/                 # AI 推理
│   ├── types.py              # Detection/DetectionResult 契约
│   ├── base.py               # DetectorBackend 协议 + 共享标注/mock
│   ├── factory.py            # create_detector 后端工厂
│   ├── detector.py           # YOLOv8 检测器 (含 mock 降级)
│   ├── onnx_detector.py      # ONNX Runtime 检测器 (letterbox + NMS)
│   ├── rknn_detector.py      # RK3588 RKNN 适配器（复用 ONNX 解码）
│   ├── tensorrt_detector.py  # TensorRT 适配器契约/骨架
│   ├── engine.py             # 采集→预处理→检测流水线
│   ├── class_mapping.py      # SOP 语义名 → COCO 类别映射
│   ├── hand_extractor.py     # MediaPipe 手部关键点提取
│   ├── gesture_classifier.py # 手势分类 (grab/point/pick_up/put_down/open)
│   ├── feature_fusion.py     # YOLO + 手部特征融合
│   ├── lstm_classifier.py    # StepLSTM 模型 + MultiScaleVoter
│   ├── lstm_trainer.py       # LSTM 合成数据训练
│   ├── temporal_backend.py   # 时序投票器协议 + ONNX 投票器 + 工厂
│   └── mock_data.py          # 合成训练数据生成
├── extractor/                 # 事件提取
│   ├── event.py              # SopEvent 数据类
│   └── rule_engine.py        # 检测结果 → SOP 事件映射
├── sop/                       # SOP 管理
│   ├── schema.py             # Pydantic 模型 (SopDefinition, SopStep, StepRule)
│   ├── sop_manager.py        # YAML 文件 CRUD
│   └── state_machine.py      # SOP 状态机 (命中帧确认)
├── alert/                     # 告警管理
│   └── manager.py            # 告警去重、升级、规则
├── training/                  # 训练
│   ├── session.py            # 训练录制会话
│   └── analyzer.py           # 步骤自动识别
└── models/                    # 数据模型
    ├── database.py           # SQLite 初始化、迁移、种子数据
    ├── integration_ack.py    # 外部事件确认状态 (pending/acked/timeout)
    ├── audit.py              # 追加式审计事件（哈希链）
    ├── record.py             # OperationRecord ORM
    └── user.py               # User ORM
```

### 前端模块结构

```
frontend/src/
├── main.js                    # Vue 应用入口 (Pinia + Router)
├── App.vue                    # 根组件 (导航 + Toast)
├── router/index.js            # Vue Router (认证守卫)
├── stores/                    # Pinia 状态管理
│   ├── auth.js               # 认证状态
│   └── monitor.js            # 监控状态
├── api/http.js                # Axios 实例 + JWT 拦截器
├── composables/useWebSocket.js # 自动重连 WebSocket
├── views/                     # 页面
│   ├── Dashboard.vue          # 主监控 (视频、进度、告警、Top3、图表)
│   ├── SopEditor.vue          # SOP 创建/编辑/删除
│   ├── History.vue            # 操作记录 + 截图 + CSV 导出
│   ├── Training.vue           # 训练 + LSTM 训练
│   └── Login.vue              # 登录
└── components/                # 组件
    ├── VideoStream.vue        # MJPEG 视频流
    ├── SopProgress.vue        # SOP 步骤进度条
    ├── AlertPanel.vue         # 告警列表 + ACK
    ├── AlertToast.vue         # 全局 Toast + Web Audio
    ├── StatsChart.vue         # ECharts 图表
    ├── StepEditor.vue         # 拖拽步骤编辑器
    └── TemplateSelector.vue   # 模板选择弹窗
```

### SOP 定义 (YAML)

```yaml
sop_id: unique_id
name: "显示名称"
version: "1.0"
description: "..."
max_total_duration: 3600
steps:
  - step_id: step_1
    name: "步骤名称"
    order: 0
    estimated_duration: 30
    timeout: 120
    is_optional: false
    rule:
      expected_objects: ["board", "hand"]   # SOP 语义类别名
      expected_gestures: ["pick_up"]         # 手势名 (可选)
      min_confidence: 0.5
      required_count: 1
      confirm_frames: 3                      # 连续确认帧数
```

SOP 定义文件存放在 `sop_definitions/`，模板存放在 `sop_definitions/templates/`。

### 数据库 (SQLite)

- **users**: `id`, `username`(unique), `hashed_password`, `role`(admin/operator), `created_at`
- **operation_records**: `id`, `sop_id`(indexed), `step_id`, `step_name`, `status`, `confidence`, `details`(JSON), `screenshot_path`, `timestamp`
- 首次运行自动迁移；生产必须配置初始管理员密码，演示模式才允许
  `admin/admin123`，且首次登录强制改密

## Key Design Patterns

1. **Mock 降级**: YOLO 检测器、手部关键点提取器、手势分类器均有 graceful mock 降级，无需 GPU 或摄像头即可开发和测试
2. **类别映射层**: SOP 语义名 (board, tool, solder) → COCO 可检测类的可配置映射
3. **命中帧确认**: 需要 `confirm_frames`（默认 3）连续匹配检测才推进步骤，防止单帧误触发
4. **严格顺序模式**: 默认开启 `strict_order` 并拒绝非当前步骤的事件；仅演示或明确评估时关闭
5. **多摄像头**: 每个摄像头独立采集+推理流水线，结果附带 camera ID 统一回调
6. **特征融合**: YOLO 特征 (80类 × count+confidence = 160维) + MediaPipe 手部关键点 (126维) = 286维融合特征向量
7. **双模交付**: FastAPI 同时服务 REST API 和构建后的 Vue SPA (catch-all 路由)
8. **推理后端工厂**: `create_detector()` 按 `SOP_INFERENCE_BACKEND` 分派 torch/onnx；新增后端实现 `DetectorBackend` 协议即可，不侵入采集/规则链路
9. **可选 PyTorch**: LSTM/temporal 的 torch 导入均为懒加载；未配置时序模型时应用启动不加载 torch，支持 ONNX-only 部署 (`requirements-onnx.txt`)
10. **事件幂等**: `EventDispatcher.emit` 为首个 payload 分配 `event_id`，重试/重放保持不变；外部 ack 通过 `/api/integrations/acks` 回写
11. **独立 PLC 桥接**: `bridge/` 消费 MQTT 事件，写 OPC UA/Modbus tag 并按 `event_id` 去重；主应用不引入工业协议依赖
12. **集中式 RBAC**: `enforce_access` 按 admin/operator/viewer 统一拦截；viewer 只读，operator 可业务写，admin 管理用户/规则/绑定/审计
13. **不可变审计**: 敏感操作写 `audit_events`，SHA-256 哈希链 + SQLite 触发器拒绝 UPDATE/DELETE；`GET /api/audit/verify` 校验

## Test Structure

570 个测试（566 通过 + 4 跳过，另有 PG 冒烟在 CI 中启用），覆盖 77 个测试文件；
前端另有 Vitest 测试（`cd frontend && npm test`）。下表为核心测试文件概览：

| 文件 | 数量 | 覆盖范围 |
|------|------|----------|
| `test_api.py` | ~29 | 所有 REST 端点、认证 |
| `test_state_machine.py` | 18 | 状态转换、命中帧确认、严格顺序 |
| `test_rule_engine.py` | 8 | 规则匹配 |
| `test_alert_manager.py` | 13 | 告警级别、去重、升级、ACK |
| `test_detector.py` | 6 | Mock 检测、标注 |
| `test_sop_manager.py` | 6 | YAML CRUD |
| `test_sop_schema.py` | 4 | Pydantic 模型默认值 |
| `test_class_mapping.py` | 18 | 类别映射、手势分类器姿态 |
| `test_lstm.py` | 13 | 手部提取、特征、LSTM、投票、训练 |
| `test_lstm_real_data.py` | 6 | 真实录制特征数据集、验证集指标、NPZ 训练端点 |
| `test_operations_hardening.py` | 7 | 安全响应头、登录限流、保留策略、上传限制 |
| `test_batch2_operability.py` | 6 | 在制状态恢复、SOP 版本、分页导出、指标端点 |
| `test_multi_camera.py` | 9 | 设备解析、回调、错误处理 |
| `test_training.py` | 14 | 会话、分析器、步骤元数据 |
| `test_detector_factory.py` | 6 | 后端工厂分派、协议一致性 |
| `test_onnx_detector.py` | 12 | 解码、letterbox、NMS、严格模式、mock 降级 |
| `test_torch_optional.py` | 2 | 无 torch 启动验证 |
| `test_event_identity.py` | 4 | event_id 稳定性与信封 |
| `test_integration_acks.py` | 6 | ack 存储、幂等、设备 token |
| `test_bridge.py` | 9 | 映射、去重、ack/超时、通知 |
| `test_camera_presets.py` | 12 | 厂商 URI、RTSP 选项、禁用开关 |
| `test_rbac_audit.py` | 7 | 角色矩阵、用户管理、哈希链、追加式约束 |
| `test_postgres_smoke.py` | 1 | PostgreSQL 启动/登录（CI opt-in） |
| `test_edge_backends.py` | 6 | RKNN/TensorRT 分派、fake session、strict/mock |
| `test_temporal_backend.py` | 4 | 时序协议、ONNX 投票器、工厂分派 |
| `test_migrations.py` | 1 | Alembic 基线建表与触发器 |
| `test_sqlite_migration.py` | 2 | SQLite→目标库复制、非空目标保护 |

测试夹具定义在 `tests/conftest.py` (TestClient, auth_headers, sample_sop_data)。

## Project Conventions

- 代码注释和文档使用**中文**
- 变量名、函数名使用**英文**
- SOP 定义使用 **YAML** 格式
- API 认证使用 **JWT (HS256)**
- 前端使用 **Composition API** 风格
- 所有 API 响应格式: `{ "code": 0, "data": ..., "message": "ok" }`
