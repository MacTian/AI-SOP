<div align="center">

# AI SOP Monitor

**把摄像头画面变成实时的 SOP 合规信号。**

YOLO26 · PyTorch · FastAPI · Vue 3 · WebSocket · Docker

[中文文档](README_zh.md) | [English Documentation](README.md) · [中文快速开始](QUICKSTART_zh.md)

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Vue 3](https://img.shields.io/badge/Vue-3-4FC08D?logo=vuedotjs&logoColor=white)](https://vuejs.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![MIT License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[![GitHub stars](https://img.shields.io/github/stars/MacTian/AI-SOP?style=social)](https://github.com/MacTian/AI-SOP/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/MacTian/AI-SOP?style=social)](https://github.com/MacTian/AI-SOP/forks)

[快速开始](#快速开始) · [功能特性](#功能特性) · [界面截图](#界面截图) · [API 接口](#api-接口) · [参与贡献](#参与贡献)

</div>

AI SOP Monitor 是一个开源、端到端的实时 SOP 合规监控参考项目。它将 USB/RTSP 摄像头源、YOLO26 目标检测、可配置规则、超时状态机、摄像头级运行隔离、多级告警、审计历史和 Vue 实时看板连接成一条完整链路，并提供运行指标、签名 Webhook、MQTT 事件和视频基准测试。

> **正在搭建装配、质检、培训或工业视觉流程？** Fork 这个项目，替换示例 SOP，再把规则改造成你的业务流程。

## 为什么值得 Star 和 Fork

- **完整业务闭环，不只是一个模型 Demo** — 摄像头采集、推理、规则、SOP 状态、告警、截图、SQLite 记录、REST API、WebSocket 和前端界面已经打通。
- **面向现场运行的底座** — 内置 RTSP/HTTP 源、重连、摄像头级 SOP 状态、超时监督、健康指标和外部事件出口。
- **没有摄像头或 GPU 也能体验** — mock 检测模式和 Docker Compose 支持让你无需专用硬件即可启动完整应用。
- **适合二次开发** — 可替换模型、增加 SOP YAML 规则、接入更多摄像头，或对接自己的告警和存储系统。
- **一份可落地的计算机视觉参考** — FastAPI + Vue 3 + PyTorch + OpenCV 集中在同一个可部署项目里。

## 适合谁

- 正在验证 SOP 合规检查的制造、质量和运营团队
- 构建新工作流的计算机视觉、工业自动化工程师
- 希望研究并扩展完整视觉应用的 AI、机器人和软件工程学习者

如果这个项目对你有帮助，Star 可以让更多开发者发现它，Fork 则能给你一个清晰的二次开发起点。

> **已经跑起来了？** 欢迎提交一份 [部署反馈](https://github.com/MacTian/AI-SOP/issues/new?template=deployment-feedback.yml)（成功和失败案例都欢迎），有想法时直接 [提功能建议](https://github.com/MacTian/AI-SOP/issues/new?template=feature-request.yml)；想贡献代码可以从 [参与贡献](#参与贡献) 里的起步方向开始。

## 界面截图

### 实时监控 Dashboard

![实时监控 Dashboard](docs/images/dashboard.png)

### SOP 编辑器

![SOP 编辑器](docs/images/sop-editor.png)

### 操作历史

![操作历史](docs/images/history.png)

## 功能特性

### 核心能力
- **灵活摄像头源** — 通过 `SOP_CAMERA_DEVICE` 支持 USB 编号、RTSP/HTTP 地址、本地视频文件或厂商 URI 预设（海康/大华/华睿）
- **实时视频流** — MJPEG 摄像头画面，叠加 YOLO 检测框，并支持浏览器认证流
- **摄像头级运行隔离** — 每路摄像头拥有独立 Detector、SOP 状态、告警、截图、记录和 WebSocket 事件
- **显式摄像头/SOP 绑定** — 持久化每路摄像头运行哪个 SOP，不再向所有摄像头启动所有 SOP
- **RTSP 重连监督** — 断流后按有上限的指数退避自动重新打开
- **ONNX Runtime 推理后端** — 无需 PyTorch 即可部署：`SOP_INFERENCE_BACKEND=onnx` 通过 onnxruntime 运行 ultralytics 导出的模型，严格模式拒绝静默降级 mock
- **SOP 生命周期控制** — 可从 API 或 Dashboard 启动、停止 SOP 实例
- **SOP 状态机** — 跟踪步骤进度、严格顺序、命中帧确认和终态超时流转
- **超时监督** — 后台扫描并生成超时事件、告警、记录和 WebSocket 更新
- **命中帧确认** — 连续 N 帧检测到目标才确认步骤完成，防止单帧误触发
- **规则引擎** — 可配置的检测规则（目标类型、置信度、数量要求）
- **告警系统** — 并发安全的多级告警（info/warning/error/critical），支持升级、去重和声音提示
- **RBAC 与审计** — `admin` / `operator` / `viewer` 三角色、管理员用户管理，以及带 SHA-256 哈希链的追加式审计
- **安全启动与恢复** — 必须配置初始管理员密码，首次登录强制改密；旧默认密码和损坏哈希会被锁定，并提供显式恢复路径
- **登录令牌即时撤销** — 修改密码时递增用户级 `token_version`，此前签发的 JWT 立即失效

### 可观测与集成
- **运行指标** — `GET /health` 返回运行时长、摄像头数量、推理吞吐、各路延迟、重连次数和 SOP 事件数
- **视频基准测试** — 对录制视频生成可复现的延迟和吞吐报告
- **签名 Webhook** — 使用 HMAC-SHA256 和 `X-AI-SOP-Signature` 发送事件（见 [Webhook HMAC 接收端最小示例](docs/integrations/webhook-hmac-receiver.md)）
- **MQTT 事件** — 可选发布到 MQTT，用于 MES、PLC 网桥或外部自动化
- **OPC UA / Modbus 桥接** — 可选 sidecar 将 SOP 事件映射到 PLC tag，等待确认后通过 `POST /api/integrations/acks` 回写 ack/timeout
- **非阻塞事件投递** — 每个 Sink 使用独立有界队列，慢 Webhook/MQTT 不会阻塞摄像头推理
- **重试与死信统计** — 指数退避重试、丢弃计数、队列深度和死信指标
- **持久化死信重放** — 失败事件写入 JSONL，可查询、重放或删除

### AI 识别
- **YOLO26 目标检测** — 默认实时检测 80 类物体，兼容旧版 YOLOv8 模型，并支持 mock 模式
- **MediaPipe 手部关键点** — 提取 21 个手部关键点 × 2 只手（126 维特征）
- **LSTM 时序分类器** — 基于 YOLO + 手部特征的时序动作识别
- **实时时序运行时** — 每路摄像头维护特征缓冲并实时调用训练好的时序模型
- **多尺度窗口投票** — 多窗口长度预测融合（16/32/48 帧），降低识别抖动
- **Top3 候选展示** — Dashboard 实时显示最可能的 3 个步骤及置信度

### YOLO 数据标注与模型训练
- **数据标注** — 支持**矩形框**和**多边形**两种标注模式，鼠标框选绘制，画布缩放/平移，Undo 撤销
- **多边形标注** — 点击放置顶点，双击/右键闭合多边形，支持顶点吸附，精确标注不规则目标
- **模型训练** — 上传 ZIP 数据集（支持 bbox + polygon 混合格式），配置训练参数，实时监控训练进度和指标（loss/mAP）
- **数据导出** — 支持 YOLO 格式（bbox + segmentation）和 COCO JSON 格式导出
- **国内镜像加速** — YOLO 训练预训练权重可用时优先从国内镜像（ghfast.top）下载
- **模型管理** — 训练完成后一键下载模型或设为当前检测模型
- **YOLO 自动标注** — 基于当前检测器自动识别目标，生成标注建议

### 数据管理
- **自动截图归档** — 步骤完成时自动保存标注帧截图
- **操作记录** — SQLite 存储所有检测事件，支持筛选查询
- **CSV 导出** — 一键导出操作记录为 CSV 文件
- **数据可视化** — ECharts 图表：检测时序、状态分布、完成率统计

### SOP 管理
- **SOP 示例模板** — 5 个结构示例（电子组装、质量检测、包装、设备操作、线束装配），每个步骤要求显式时序动作标签；未配置动作模型时失败关闭，不可直接用于产线合规判定，使用前必须按工位标定。场景说明见 [SOP 示例模板与场景说明](docs/sop-templates.md)
- **SOP 编辑器** — 前端可视化创建/编辑 SOP
- **训练功能** — 录像 → 自动分析步骤 → 手动优化 → 保存为 SOP
- **视频文件分析** — 上传视频文件离线分析 SOP 合规性

### 实时通信
- **WebSocket 推送** — 前端自动刷新进度、告警、候选步骤
- **全局 Toast 通知** — 告警弹窗 + Web Audio 声音提示
- **短期媒体票据** — 浏览器视频和 WebSocket 使用绑定用户、传输类型和摄像头资源的一次性票据，不再在 URL 中暴露长期 JWT

## 系统要求

> 本项目是试点/参考实现。下面的生产部署基线是目标要求，不代表项目已经获得
> 工业认证或安全认证。

### 开发与演示环境

| 组件 | 当前基线 |
|------|----------|
| Python | 3.12+（CI、Release、Docker 与 Bridge 运行时基线） |
| Node.js | 支持 22.12+；发布构建要求 Node.js 24 LTS |
| 操作系统 | Windows 11 + WSL2、Ubuntu 22.04+，或 Docker 开发流程 |
| 摄像头 | USB 设备、RTSP/HTTP 流、视频文件，或 mock 模式 |
| GPU | 开发阶段可选；生产硬件必须按场景实测 |

### 工业生产部署基线

以下是经过验证的试点部署目标要求，不代表当前仓库已经可以直接用于
受监管、24/7 工业生产线。

- **操作系统**：Ubuntu 24.04 LTS、Windows 11 IoT Enterprise LTSC 或同等级
  受支持的工业系统。不要把 Windows 10 或 WSL2 作为生产运行底座。
- **运行包装**：使用固定 digest 的容器或签名的应用包。生产主机不安装
  Node.js。
- **运行镜像**：当前 Dockerfile 使用 Python 3.12 和 Node.js 24.22 构建镜像。
  生产发布前必须重新验证这两个运行时基线。
- **算力与硬件**：无风扇或工业级主机、UPS 供电、足够 SSD 保存截图和日志，
  完成散热验证和 24/7 压力测试。CPU、GPU、NPU、内存和并发摄像头数量必须
  按实际部署测量。
- **摄像头**：GigE Vision、USB3 Vision、RTSP 或厂商 SDK。对同步要求高的
  工位优先使用 PoE 和硬件触发。单纯 RTSP 监控不一定满足高节拍动作核验。
- **网络**：独立 VLAN、NTP、防火墙、离线模型/安装包部署，并验证断网恢复。
- **存储**：多用户或多产线部署使用 PostgreSQL。SQLite 仅适合单节点试点，
  并应配置 WAL、备份、保留周期和磁盘满处理。
- **工业集成**：OPC UA、Modbus TCP、PLC、MES 和 MQTT 网关必须按具体工厂
  验证。MQTT/Webhook 不是 PLC 安全联锁接口。
- **安全**：TLS、独立管理员凭据、外部密钥管理、最小权限、审计保留和签名升级。
- **验收指标**：明确摄像头分辨率/FPS、端到端 P95 延迟、并发路数、步骤准确率、
  漏步率、误报率和 24/7 稳定运行目标。

### 部署档位

| 档位 | 典型场景 | 当前项目状态 |
|------|----------|--------------|
| 开发/演示 | 单机、离线视频、原型 | 已支持 |
| 工位边缘试点 | 1 个工位、1-4 路摄像头、本地网络 | 部分支持；还需强化 OS、存储、UPS 和验收指标 |
| 产线生产 | 多工位、PLC/MES、审计 | 尚未完成；仍需 PostgreSQL、RBAC、OPC UA/Modbus 和验证 |
| 多站点 | 集中管理、高可用、远程运维 | 尚未支持 |

未经独立验证和人工复核，本项目不得作为安全联锁，也不得作为监管或质量决策的
唯一依据。

## 快速开始

### 方式一：3 分钟离线演示

不需要摄像头、GPU 或下载模型权重；构建完成后即可离线运行：

```bash
docker compose -f docker-compose.demo.yml up --build
```

打开 `http://localhost:8000`，使用 `admin / admin123` 登录。首次登录会强制修改密码。演示包含合成视频、Mock 检测、Dashboard 和自动循环的演示 SOP（完成后等待 3 秒重新开始），`/health` 会明确显示 `degraded/mock`。演示绑定保存在镜像内，重建容器会恢复默认；需要长期修改时请挂载自己的 `SOP_BINDINGS_PATH`。

需要重置演示环境时执行：

```bash
docker compose -f docker-compose.demo.yml down -v
```

### 方式二：Docker 生产或工位试点

```bash
cp .env.example .env
# 编辑 .env，设置 SOP_INITIAL_ADMIN_PASSWORD 和 SOP_SECRET_KEY
docker compose up --build
```

未通过 `.env` 提供初始管理员密码时，生产启动会按设计失败，不会回退到演示凭据。

`SOP_SECRET_KEY` 留空时会为当前进程生成临时签名密钥，重启后已签发 JWT 失效；生产环境必须设置稳定随机值。

仅使用 RTSP、HTTP 或本地视频时不需要映射 `/dev/video0`。使用本机 USB 摄像头时执行：

```bash
docker compose -f docker-compose.yml -f docker-compose.usb.yml up --build
```

### 方式三：本地 SPA 或开发模式

```bash
# Python 依赖
pip install -r requirements.txt

# Node.js 依赖
source ~/.nvm/nvm.sh && nvm use
cd frontend && npm ci
```

```bash
# SPA 模式（推荐，一条命令启动全部）
./scripts/run_spa.sh
# → 前端 build → static/ → 后端统一服务
# → 浏览器打开 http://localhost:8000

# 开发模式（前端热重载 + 后端）
./scripts/run_dev.sh
# → 后端 http://localhost:8000 + 前端 http://localhost:5173
```

SPA 模式（推荐）：

| 地址 | 说明 |
|------|------|
| http://localhost:8000 | 完整应用（前端 + API + WebSocket） |
| http://localhost:8000/docs | Swagger API 文档 |
| `http://localhost:8000/health` | 运行指标与集成状态 |
| `http://localhost:8000/video/stream?ticket=<media-ticket>` | 认证后的 MJPEG 视频流 |

开发模式：

| 地址 | 说明 |
|------|------|
| http://localhost:5173 | 前端开发服务器（热重载） |
| http://localhost:8000 | 后端 API |

## 项目结构

```
sop-monitor/
├── backend/
│   ├── main.py                     # FastAPI 入口，生命周期管理
│   ├── config.py                   # Pydantic Settings 配置
│   ├── media_auth.py               # 一次性媒体票据签发与校验
│   ├── audit.py                    # 追加式审计记录辅助逻辑
│   ├── camera/
│   │   ├── capture.py              # OpenCV 摄像头采集线程
│   │   ├── source.py               # 设备/RTSP/文件源解析与凭据脱敏
│   │   ├── multi_camera.py         # 多摄像头管理器
│   │   └── preprocessor.py         # 图像预处理（resize, ROI, JPEG）
│   ├── inference/
│   │   ├── types.py                # Detection/DetectionResult 契约
│   │   ├── base.py                 # DetectorBackend 协议 + 共享标注逻辑
│   │   ├── factory.py              # 推理后端工厂（torch/onnx）
│   │   ├── detector.py             # YOLO26 检测器（兼容 YOLOv8，支持 mock fallback）
│   │   ├── onnx_detector.py        # ONNX Runtime 检测器（letterbox + NMS）
│   │   ├── engine.py               # 推理引擎（采集→预处理→检测→标注）
│   │   ├── model_manager.py        # 校验并原子切换在线模型
│   │   ├── health.py               # 推理后端与降级状态健康契约
│   │   ├── hand_extractor.py       # MediaPipe 手部关键点提取
│   │   ├── feature_fusion.py       # YOLO + 手部特征融合
│   │   ├── lstm_classifier.py      # LSTM 分类器 + 多尺度投票
│   │   ├── lstm_trainer.py         # LSTM 模型训练器
│   │   ├── temporal_runtime.py     # 每摄像头实时时序推理
│   │   ├── mock_data.py            # 合成训练数据生成
│   │   └── models/
│   │       └── hand_landmarker.task # MediaPipe 手部检测模型
│   ├── extractor/
│   │   ├── event.py                # SopEvent 数据类
│   │   └── rule_engine.py          # 检测结果→SOP 步骤事件映射
│   ├── sop/
│   │   ├── schema.py               # SOP Pydantic 模型（含 confirm_frames）
│   │   ├── state_machine.py        # SOP 状态机（命中帧确认 + 严格顺序）
│   │   ├── sop_manager.py          # SOP YAML 文件 CRUD
│   │   └── bindings.py             # 持久化摄像头/SOP 绑定
│   ├── alert/
│   │   └── manager.py              # 告警管理（去重、升级、规则配置）
│   ├── observability/
│   │   └── metrics.py              # 线程安全运行指标
│   ├── evaluation/
│   │   └── benchmark.py            # 可复现视频基准测试
│   ├── integrations/
│   │   ├── events.py               # 异步签名 Webhook + MQTT Sink
│   │   ├── outbox.py               # 事务型持久 Outbox
│   │   └── dead_letter.py          # 持久化失败事件 JSONL 存储
│   ├── training/
│   │   ├── session.py              # 训练录像会话
│   │   └── analyzer.py             # 步骤自动识别算法
│   ├── api/
│   │   ├── auth.py                 # JWT 认证（登录 + 用户信息）
│   │   ├── ws.py                   # WebSocket 实时推送
│   │   ├── sop.py                  # SOP REST API + 模板
│   │   ├── monitor.py              # 监控数据 + 记录查询 + CSV 导出 + 候选
│   │   ├── bindings.py             # 摄像头/SOP 绑定 CRUD
│   │   ├── integrations.py         # 死信查询/重放/删除
│   │   ├── video.py                # MJPEG 视频流 + 截图服务 + 多摄像头
│   │   ├── video_analysis.py       # 视频文件上传分析
│   │   ├── alert_config.py         # 告警规则 CRUD
│   │   ├── stats.py                # 统计数据 API（ECharts 数据源）
│   │   ├── training.py             # 训练 API（录像 + LSTM 训练）
│   │   ├── labeling.py             # YOLO 数据标注 API（自动标注）
│   │   └── yolo_training.py        # YOLO 模型训练 API（数据集 + 训练 + 模型管理）
│   └── models/
│       ├── database.py             # SQLite 初始化 + 自动迁移 + 种子管理员
│       ├── audit.py                # 审计 ORM 与哈希链辅助逻辑
│       ├── media_ticket.py         # 一次性浏览器媒体票据
│       ├── outbox.py               # 持久化外发事件记录
│       ├── record.py               # OperationRecord ORM（含 screenshot_path）
│       └── user.py                 # User ORM（username, hashed_password, role）
├── alembic/
│   ├── env.py                      # 迁移环境
│   └── versions/                   # 0001-0007 schema 与安全迁移
├── frontend/src/
│   ├── views/
│   │   ├── Dashboard.vue           # 主监控（视频 + 进度 + 告警 + Top3 + 视频分析）
│   │   ├── ChangePassword.vue      # 首次登录强制改密与自助改密
│   │   ├── SopEditor.vue           # SOP 编辑页
│   │   ├── History.vue             # 历史记录（截图查看 + CSV 导出）
│   │   ├── Training.vue            # 训练页（录像 + LSTM 训练）
│   │   ├── Labeling.vue            # YOLO 数据标注（图片上传 + 画布标注 + 自动标注）
│   │   ├── ModelTraining.vue       # YOLO 模型训练（数据集上传 + 训练监控 + 模型下载）
│   │   └── Login.vue               # 登录页面
│   ├── components/
│   │   ├── VideoStream.vue         # 视频流组件
│   │   ├── SopProgress.vue         # SOP 进度 + 命中帧进度
│   │   ├── AlertPanel.vue          # 告警面板
│   │   ├── AlertToast.vue          # 全局 toast + 声音
│   │   ├── StatsChart.vue          # ECharts 统计图表
│   │   ├── StepEditor.vue          # 拖拽步骤编辑器
│   │   └── TemplateSelector.vue    # 模板选择弹窗
│   ├── api/http.js                 # Axios 实例 + JWT 拦截器
│   ├── composables/useWebSocket.js # 自动重连 WebSocket
│   └── stores/
│       ├── monitor.js              # Pinia 监控状态
│       └── auth.js                 # Pinia 认证状态
├── sop_definitions/
│   ├── example_assembly.yaml       # 示例 SOP
│   └── templates/                  # 5 个示例模板（需按工位标定）
├── tests/                          # 后端安全、API、迁移和运行时测试
├── scripts/                        # 启动与基准测试脚本
├── Dockerfile                      # 多阶段构建（前端 + 后端）
├── docker-compose.yml              # Docker Compose 服务定义
└── requirements.txt                # Python 依赖清单
```

## SOP 定义文件

SOP 使用 YAML 格式定义，存放在 `sop_definitions/` 目录下：

```yaml
sop_id: example_assembly
name: "PCB Assembly Example"
steps:
  - step_id: step_1
    name: "拿起 PCB 板"
    order: 0
    timeout: 60
    rule:
      expected_objects: ["board", "hand"]
      min_confidence: 0.6
      required_count: 1
      confirm_frames: 3    # 连续 3 帧确认才完成
      expected_actions: ["pick_up"]  # 可选的时序模型校验
```

## API 接口

### 认证
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/auth/login` | 登录（form-data: username, password） |
| GET | `/api/auth/me` | 获取当前用户信息和强制改密状态 |
| POST | `/api/auth/change-password` | 修改当前密码并撤销旧 JWT |
| POST | `/api/auth/media-ticket` | 签发短期一次性视频/WebSocket 媒体票据 |
| GET/POST | `/api/auth/users` | 列出或创建用户（仅 admin） |
| PATCH | `/api/auth/users/{id}` | 修改角色、密码或启用状态（仅 admin） |

### SOP 管理
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/sop/list` | 列出所有 SOP |
| GET | `/api/sop/{sop_id}` | 获取 SOP 详情 |
| POST | `/api/sop/` | 创建/更新 SOP |
| DELETE | `/api/sop/{sop_id}` | 删除 SOP |
| GET | `/api/sop/templates/list` | 列出模板 |
| POST | `/api/sop/templates/{id}/use` | 从模板创建 SOP |

### 监控数据
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/monitor/status?camera_id=` | 当前 SOP 状态，可按摄像头筛选 |
| POST | `/api/monitor/start/{sop_id}?camera_id=default` | 在指定摄像头启动 SOP 实例 |
| POST | `/api/monitor/stop/{sop_id}?camera_id=` | 停止指定摄像头实例；省略时停止该 SOP 全部实例 |
| GET | `/api/monitor/sop/{sop_id}/state?camera_id=default` | 获取指定摄像头的 SOP 状态 |
| GET | `/api/monitor/detection/candidates?camera_id=` | Top3 候选步骤，可全局或按摄像头查询 |
| GET | `/api/monitor/detection/temporal?camera_id=` | 每路摄像头最新时序预测 |
| GET | `/api/monitor/records` | 操作记录查询 |
| GET | `/api/monitor/records/export` | CSV 导出 |
| GET | `/api/monitor/alerts` | 最近告警列表 |
| POST | `/api/monitor/alerts/{alert_id}/acknowledge` | 确认单条告警 |

### 摄像头/SOP 绑定
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/bindings/` | 列出持久化绑定 |
| POST | `/api/bindings/` | 创建或更新绑定 |
| DELETE | `/api/bindings/{camera_id}/{sop_id}` | 删除绑定 |

### 死信
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/integrations/dead-letters` | 列出持久化失败事件 |
| POST | `/api/integrations/dead-letters/{id}/replay` | 通过原 Sink 重放 |
| DELETE | `/api/integrations/dead-letters/{id}` | 删除死信 |

### 视频
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/video/stream?ticket=` | MJPEG 视频流，支持 Bearer Header 或作用域 ticket |
| GET | `/video/snapshot?ticket=` | 单帧 JPEG 截图，支持 Bearer Header 或作用域 ticket |
| GET | `/screenshots/{filename}` | 使用 Bearer Header 获取截图 |
| GET | `/video/cameras` | 列出活跃摄像头 ID 和脱敏源标签 |
| GET | `/video/stream/{camera_id}?ticket=` | 指定摄像头 MJPEG 流 |
| POST | `/api/video/analyze` | 上传视频文件分析 |

实时视频端点支持 API 客户端使用 `Authorization: Bearer <JWT>`，浏览器使用
`POST /api/auth/media-ticket` 签发的短期一次性 `?ticket=`。通用 JWT 查询参数
会被拒绝，ticket 绑定用户、传输类型和摄像头资源。
浏览器 `<img>` 和 WebSocket 改用短期一次性 ticket，不再使用长期 JWT 查询参数。

### 训练
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/training/start` | 开始训练录像 |
| POST | `/api/training/stop` | 停止录像 + 分析 |
| GET | `/api/training/status` | 当前训练状态 |
| GET | `/api/training/result` | 最近一次分析结果 |
| POST | `/api/training/reset` | 重置训练会话 |
| POST | `/api/training/save` | 保存为 SOP |
| POST | `/api/training/lstm/train` | 训练 LSTM 模型 |
| GET | `/api/training/lstm/status` | LSTM 训练状态 |

### YOLO 数据标注
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/label/auto` | 单张图片 YOLO 自动标注（返回 bbox 建议） |
| POST | `/api/label/batch` | 批量图片 YOLO 自动标注 |

支持标注类型：
- **矩形框 (box)** — 拖拽绘制，YOLO 格式：`class cx cy w h`
- **多边形 (polygon)** — 点击顶点闭合，YOLO 分割格式：`class x1 y1 x2 y2 ...`

### YOLO 模型训练
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/training/yolo/dataset/upload` | 上传数据集 ZIP |
| POST | `/api/training/yolo/start` | 开始 YOLO 训练 |
| POST | `/api/training/yolo/stop` | 停止训练 |
| GET | `/api/training/yolo/status` | 训练状态与指标 |
| GET | `/api/training/yolo/gpu-info` | GPU 可用性信息 |
| GET | `/api/training/yolo/download` | 下载训练好的模型 |
| POST | `/api/training/yolo/use` | 设为当前检测模型 |

### 统计 & 告警
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/stats/summary` | 总体统计摘要 |
| GET | `/api/stats/timeline` | 时序数据 |
| GET | `/api/stats/detections` | 检测统计 |
| GET | `/api/stats/sop/{sop_id}/completion` | SOP 完成率统计 |
| GET | `/api/alerts/rules` | 告警规则 |
| POST | `/api/alerts/rules` | 创建告警规则 |
| DELETE | `/api/alerts/rules/{sop_id}/{step_id}` | 删除告警规则 |
| POST | `/api/alerts/acknowledge-all` | 确认全部告警 |

### 健康检查
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 摄像头数量、推理吞吐、延迟、重连和事件指标 |

## 真实数据训练 LSTM

Training 录制会话会保存每帧融合特征（YOLO + 手部关键点）。停止录制并完成分析后，
可导出 `.npz` 数据集或直接使用录制数据训练（自动 80/20 分层验证集）：

```bash
curl -fsS -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/api/training/lstm/session-dataset?timesteps=16&stride=8" \
  -o lstm_dataset.npz
curl -fsS -X POST -H "Authorization: Bearer $TOKEN" \
  -F "timesteps=16" -F "epochs=30" -F "hidden_size=128" \
  "http://127.0.0.1:8000/api/training/lstm/train-session"
```

外部标注数据集（`X` / `y` 的 `.npz`）可上传至
`POST /api/training/lstm/train-dataset`，格式与评估指标见
[真实数据训练文档](docs/training/lstm-dataset.md)。

## 配置项

通过环境变量或 `.env` 文件配置（前缀 `SOP_`）：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `SOP_CAMERA_DEVICE` | 0 | 本地摄像头编号、RTSP/HTTP 视频流地址或视频文件路径 |
| `SOP_CAMERA_DEVICES` | "" | 多摄像头源（逗号分隔的设备编号、视频流地址或厂商 URI） |
| `SOP_CAMERA_ENABLED` | true | 设为 `false` 时仅运行 API，不访问摄像头设备 |
| `SOP_CAMERA_LOOP_FILE` | false | 本地视频文件读到 EOF 后循环播放，仅对文件源生效 |
| `SOP_CAMERA_RTSP_TRANSPORT` | "" | RTSP 传输方式：`tcp`、`udp`，留空使用 ffmpeg 默认 |
| `SOP_CAMERA_RTSP_OPEN_TIMEOUT_SECONDS` | 10 | 通过 ffmpeg 生效的 RTSP 打开/读取超时 |
| `SOP_CAMERA_FPS` | 15 | 采集帧率 |
| `SOP_CAMERA_READ_FAILURES_BEFORE_RECONNECT` | 10 | 触发重连前的连续读取失败次数 |
| `SOP_CAMERA_RECONNECT_INITIAL_SECONDS` | 1 | 初始重连延迟 |
| `SOP_CAMERA_RECONNECT_MAX_SECONDS` | 30 | 最大重连延迟 |
| `SOP_CAMERA_START_TIMEOUT_SECONDS` | 15 | 等待采集线程打开源的最长时间 |
| `SOP_CAMERA_STOP_WAIT_SECONDS` | 12 | 等待采集线程结束并释放的最长时间 |
| `SOP_MODEL_PATH` | models/yolo26n.pt | YOLO 模型路径 |
| `SOP_CONFIDENCE_THRESHOLD` | 0.5 | 检测置信度阈值 |
| `SOP_INFERENCE_INTERVAL` | 0.5 | 推理间隔（秒） |
| `SOP_INFERENCE_BACKEND` | torch | 检测器运行时：`torch`、`onnx`、`rknn`、`tensorrt` 或 `mock` |
| `SOP_ONNX_MODEL_PATH` | models/yolo26n.onnx | ONNX 检测模型路径 |
| `SOP_ONNX_CLASS_NAMES_PATH` | "" | 类名 sidecar（默认 `<model>.names.json`） |
| `SOP_INFERENCE_PROVIDER` | CPUExecutionProvider | ONNX Runtime Provider |
| `SOP_INFERENCE_DEVICE` | "" | Torch 设备（如 `cpu`、`cuda:0`），留空自动选择 |
| `SOP_INFERENCE_STRICT` | true | 模型或运行时校验失败时拒绝启动 |
| `SOP_ALLOW_MOCK_INFERENCE` | false | 显式允许 mock 推理，并让健康检查报告降级 |
| `SOP_RKNN_MODEL_PATH` | models/yolo26n.rknn | RKNN 模型路径（RK3588） |
| `SOP_TENSORRT_ENGINE_PATH` | models/yolo26n.engine | TensorRT engine 路径（CUDA 主机） |
| `SOP_MODEL_REGISTRY_PATH` | models/trusted_models.json | 非预置可信 `.pt` 的 SHA-256 注册表 |
| `SOP_TRAINING_UPLOAD_MAX_BYTES` | 536870912 | 数据集 ZIP 最大上传字节数 |
| `SOP_TRAINING_ZIP_MAX_UNCOMPRESSED_BYTES` | 8589934592 | 解压后数据集最大字节数 |
| `SOP_TRAINING_ZIP_MAX_MEMBERS` | 20000 | ZIP 最大成员数 |
| `SOP_TRAINING_ZIP_MAX_COMPRESSION_RATIO` | 100 | 大文件最大压缩比 |
| `SOP_TRAINING_ZIP_EXTRACT_TIMEOUT_SECONDS` | 300 | 解压超时时间 |
| `SOP_TRAINING_MIN_FREE_BYTES` | 1073741824 | 解压前必须保留的磁盘空间 |
| `SOP_LSTM_MODEL_PATH` | backend/inference/models/lstm_step_classifier.pt | 时序模型路径 |
| `SOP_LSTM_MIN_CONFIDENCE` | 0.5 | 时序动作最低置信度 |
| `SOP_DEFAULT_CONFIRM_FRAMES` | 3 | 默认命中帧确认数 |
| `SOP_STRICT_ORDER` | true | 严格顺序模式（默认禁止跳步；仅演示或明确评估时可关闭） |
| `SOP_ALERT_COOLDOWN` | 30 | 告警去重冷却（秒） |
| `SOP_TIMEOUT_CHECK_INTERVAL` | 2 | 超时监督扫描间隔（秒） |
| `SOP_WEBSOCKET_QUEUE_SIZE` | 64 | 每个 WebSocket 客户端的最大排队消息数 |
| `SOP_WEBSOCKET_SEND_TIMEOUT_SECONDS` | 2 | 单客户端发送超时，超时后断开 |
| `SOP_WEBSOCKET_BROADCAST_QUEUE_SIZE` | 1000 | 进程级实时广播有界队列长度 |
| `SOP_SECRET_KEY` | 未设置时自动生成 | JWT 签名密钥（生产环境请设置稳定的随机值） |
| `SOP_TOKEN_EXPIRE_MINUTES` | 480 | Token 有效期（分钟） |
| `SOP_MEDIA_TICKET_TTL_SECONDS` | 30 | MJPEG/WebSocket 一次性 ticket 有效期（秒） |
| `SOP_INITIAL_ADMIN_PASSWORD` | "" | 首次生产启动必须配置，首次登录后强制改密 |
| `SOP_ADMIN_RECOVERY_PASSWORD` | "" | 仅用于恢复被禁用的旧默认管理员，至少 12 位且不得为 `admin123` |
| `SOP_DEMO_MODE` | false | 显式演示模式，仅该模式允许文档中的演示凭据 |
| `SOP_DEMO_REPEAT_SOP` | false | 演示模式下完成 SOP 后自动重启 |
| `SOP_DEMO_REPEAT_DELAY_SECONDS` | 3 | 演示 SOP 完成后等待多久再重启（秒） |
| `SOP_DATABASE_URL` | sqlite:///./sop_monitor.db | SQLAlchemy 连接串；PostgreSQL 使用 `postgresql+psycopg://user:pass@host/db` |
| `SOP_BINDINGS_PATH` | sop_bindings.yaml | 摄像头/SOP 绑定文件 |
| `SOP_WEBHOOK_URL` | "" | 可选的事件 Webhook 地址 |
| `SOP_WEBHOOK_SECRET` | "" | Webhook HMAC 签名密钥 |
| `SOP_MQTT_BROKER` | "" | 可选的 MQTT Broker 地址 |
| `SOP_MQTT_PORT` | 1883 | MQTT Broker 端口 |
| `SOP_MQTT_TOPIC` | ai-sop/events | MQTT 事件主题 |
| `SOP_MQTT_USERNAME` | "" | MQTT 用户名 |
| `SOP_MQTT_PASSWORD` | "" | MQTT 密码 |
| `SOP_INTEGRATION_ACK_TOKEN` | "" | `POST /api/integrations/acks` 接受的设备 token（可选） |
| `SOP_EVENT_QUEUE_SIZE` | 1000 | 每个外部 Sink 的最大排队事件数 |
| `SOP_EVENT_MAX_ATTEMPTS` | 3 | 事件进入死信前的最大投递次数 |
| `SOP_EVENT_RETRY_BASE_SECONDS` | 1 | 指数退避初始延迟 |
| `SOP_EVENT_RETRY_MAX_SECONDS` | 30 | 最大重试延迟 |
| `SOP_EVENT_SHUTDOWN_FLUSH_SECONDS` | 5 | 优雅关闭时的队列刷新超时 |
| `SOP_OUTBOX_POLL_INTERVAL_SECONDS` | 0.2 | 持久 Outbox 扫描间隔（秒） |
| `SOP_DEAD_LETTER_PATH` | dead_letters.jsonl | 持久化失败事件文件 |
| `SOP_ENVIRONMENT` | development | 设为 `production` 时未配置 `SOP_SECRET_KEY` 将拒绝启动 |
| `SOP_STATE_PATH` | sop_state.json | 在制 SOP 状态快照路径，重启后恢复 |
| `SOP_LOGIN_RATE_LIMIT_ATTEMPTS` | 5 | 触发临时锁定前的登录失败次数 |
| `SOP_LOGIN_RATE_LIMIT_WINDOW_SECONDS` | 300 | 登录失败计数窗口（秒） |
| `SOP_LOGIN_LOCKOUT_SECONDS` | 900 | 登录锁定持续时间（秒） |
| `SOP_VIDEO_ANALYSIS_MAX_BYTES` | 536870912 | 离线视频上传大小上限 |
| `SOP_LABELING_MAX_IMAGE_BYTES` | 20971520 | 标注图片上传大小上限 |
| `SOP_LABELING_MAX_BATCH_FILES` | 100 | 单次批量标注文件数上限 |
| `SOP_RETENTION_ENABLED` | true | 是否启用过期记录/截图定时清理 |
| `SOP_RECORD_RETENTION_DAYS` | 90 | 操作记录保留天数 |
| `SOP_SCREENSHOT_RETENTION_DAYS` | 30 | 孤立截图保留天数 |
| `SOP_RETENTION_MAX_DELETE_PER_RUN` | 5000 | 单次清理最大删除量 |
| `SOP_RETENTION_CHECK_INTERVAL_SECONDS` | 3600 | 清理任务执行间隔（秒） |
| `SOP_DISK_MIN_FREE_PERCENT` | 10 | `/health` 磁盘余量告警阈值 |
| `SOP_METRICS_TOKEN` | "" | 保护 `GET /metrics` 的可选 Bearer token |
| `SOP_LOG_JSON` | false | 输出 JSON 结构化访问日志 |
| `SOP_ACCESS_LOG_ENABLED` | true | 每个 HTTP 请求输出一行带 `X-Request-ID` 的日志 |
| `SOP_EXPORT_MAX_ROWS` | 100000 | CSV 导出最大行数 |

## 测试

```bash
python3 -m pytest -q
cd frontend && npm test
```

后端测试覆盖 SOP schema、状态机（含命中帧确认、严格顺序、超时流转）、
并发安全告警管理、规则引擎、检测器与模型切换、SOP 管理、训练功能、
LSTM 分类器、摄像头/SOP 绑定、RTSP 重连、实时时序推理、摄像头级隔离、
运行指标、持久 Outbox、死信重放、JWT 撤销、媒体票据、管理员初始化和
哈希恢复、数据库迁移、WebSocket 传输、容器配置、安全回归和全部 API 端点。

### 厂商 RTSP 预设

除原始 RTSP 地址外，可直接使用厂商 URI：

| 厂商 | URI 示例 |
|------|----------|
| 海康 | `hikvision://user:pass@host:554/1/main` |
| 大华 | `dahua://user:pass@host/1/sub` |
| 华睿 | `hikrobot://user:pass@host/1/main` |

路径格式为 `/channel[/profile]`，profile 为 `main`（默认）或 `sub`。
海康/华睿展开为 `/Streaming/Channels/{channel}0{1|2}`；大华展开为
`/cam/realmonitor?channel={channel}&subtype={0|1}`。凭据不会出现在日志和
API 标签中。建议在工厂网络设置 `SOP_CAMERA_RTSP_TRANSPORT=tcp`，并用
`SOP_CAMERA_RTSP_OPEN_TIMEOUT_SECONDS` 限制打开耗时。厂商 URI 同样可用于
`SOP_CAMERA_DEVICES`，例如 `0,hikvision://user:pass@host/1/sub`。

华睿不同型号/固件的 RTSP 路径可能不同，默认按海康 OEM 路径生成，
部署前需用实际设备验证。

## 运行指标与基准测试

`GET /health` 返回摄像头数量、平均推理吞吐、运行时长、各摄像头推理延迟、
重连次数、SOP 事件数量，以及各 Sink 的队列、投递和死信指标。

对录制视频执行可复现基准测试：

```bash
python3 scripts/benchmark.py sample.mp4 \
  --model models/yolo26n.pt \
  --sample-fps 2 \
  --max-frames 500 \
  --output benchmark.json
```

输出 JSON 包含处理 FPS、实际耗时、检测总数、延迟 mean/p50/p95/max，以及
`runtime` 块（后端、Provider、设备），便于直接对比 PyTorch 与 ONNX 报告。

### ONNX 部署（无需 PyTorch）

导出模型与类名 sidecar：

```bash
python3 scripts/export_onnx.py models/yolo26n.pt --output models/yolo26n.onnx
```

安装 ONNX 专用依赖并切换后端：

```bash
pip install -r requirements-onnx.txt
export SOP_INFERENCE_BACKEND=onnx
export SOP_ALLOW_MOCK_INFERENCE=false
```

严格模式还要求类名 sidecar：缺失或损坏时直接抛错，而不是静默使用数字类名
（否则所有 SOP 规则都无法命中）。

用同一视频对比两种运行时：

```bash
python3 scripts/benchmark.py sample.mp4 --backend torch --output torch.json
python3 scripts/benchmark.py sample.mp4 --backend onnx --output onnx.json
```

也可以按 manifest 跑可复现套件（torch / ONNX / RKNN / TensorRT）：

```bash
python3 scripts/benchmark_suite.py benchmarks/suite.example.json \
  --output edge-comparison.json
```

套件报告包含 model-card（模型、数据集、硬件），便于公开发布时说明测量条件。

手部关键点手势、LSTM 训练与时序模型需要 `requirements.txt`（PyTorch）。
未配置时序模型时，应用启动不会导入 torch。

CPU 实测吞吐/延迟、本地或 Docker 启动命令、`/health` 预期输出与已知限制见
[ONNX Runtime CPU 后端实测部署指南](docs/deployment/onnx-cpu.md)。

### 边缘后端（RKNN / TensorRT）

`SOP_INFERENCE_BACKEND=rknn` 与 `tensorrt` 通过同一检测器接口提供。RKNN 复用
ONNX 的预处理/解码逻辑，通过 `rknnlite` 推理；TensorRT 目前是契约/骨架，
需在 CUDA 主机实现 session 适配器。导出步骤与硬件验收清单见
[边缘推理](docs/deployment/edge-rknn-tensorrt.md)。

## PLC / OPC UA / Modbus 桥接

可选的 `bridge/` 服务从 MQTT 订阅 `sop_event`，把状态码写入 OPC UA 节点或
Modbus 保持寄存器，等待 PLC 确认，再把结果回写到监控服务：

| 状态 | 码值 |
|------|------|
| detected | 0 |
| completed | 1 |
| timeout | 2 |
| error | 3 |
| skipped | 4 |

流程：

```
monitor → MQTT (SOP_MQTT_BROKER) → bridge → PLC tag
                                      ↓
                              轮询 ack tag
                                      ↓
                 POST /api/integrations/acks（设备 token 或 JWT）
```

运行方式：

```bash
cp bridge/config.example.yaml bridge/config.yaml
# 修改 OPC UA 节点 / Modbus 寄存器与 mappings
export BRIDGE_ACK_TOKEN=device-secret
export SOP_INTEGRATION_ACK_TOKEN=device-secret   # 监控服务侧
python -m bridge.main
```

Docker：先在 `.env` 启用 `SOP_MQTT_BROKER=sop-broker`（或填写外部 Broker 地址），再执行
`docker compose --profile bridge up`。Bridge 默认以只读方式挂载
`bridge/config.example.yaml`，可用 `BRIDGE_MQTT_USERNAME/PASSWORD`、
`BRIDGE_OPCUA_ENDPOINT/WRITE_NODE/ACK_NODE`、`BRIDGE_MODBUS_*` 环境变量覆盖示例配置。
只有该 profile 才会启动内置 `sop-broker`；默认栈不会
隐式创建 MQTT sink，未配置任何 sink 时 Outbox/健康检查明确显示 `unconfigured`。生产
Compose 通过 `env_file: .env` 把未被 `environment` 固定默认值的运行时变量传入容器，并用 `sop-definitions`、
`sop-screenshots`、`sop-runtime`、`sop-datasets`、`sop-trained-models`、`bridge-state` 命名卷持久化
SOP 定义、截图、绑定、死信、数据集、训练模型与 Bridge 去重状态；应用与 Bridge 镜像以非 root UID 10001 运行（这些路径由 Compose 固定，
如需改路径请编辑 Compose 或直接运行应用；SOP 文件通过编辑器/API 或 `docker compose cp` 修改）；重建容器或升级镜像前
仍应按部署规范备份这些卷。每个事件只写一次：bridge 按
`event_id` 去重、跟踪 pending ack，并只回写一次 `acked` 或 `timeout`；
重试后仍写失败会上报 `failed`。若 PLC 的 ack tag 在确认后保持为 `1`，
在 mapping 上设置 `ack_mode: edge`，bridge 会在写入下一状态前先复位它。
ACK 是按 `(event_id, sink)` 独立记录、只允许正向推进（pending→timeout/failed→acked）的被动确认台账；
Outbox 的 `delivered` 表示已成功调用该 sink（MQTT QoS 1 会等待发布确认），不等同于 PLC 已执行。
Bridge 每 10 秒向 `/api/integrations/bridge/heartbeat` 发送带 token 的心跳；`/health.integrations`
分层显示 `sink_configured`、`bridge_required`、`bridge_consumer_alive`、`degraded_reasons` 与
`plc_ack_counts`。配置 MQTT sink 但没有存活 Bridge 时状态为 `degraded`；无 sink 时为 `unconfigured`。

Bridge 将 pending 和已完成 `event_id` 持久化到 `BRIDGE_STATE_PATH`
（默认 `bridge/bridge-state.db`）。该文件必须放在可靠磁盘上；MQTT 使用
`bridge/config.yaml` 中的稳定 `client_id` 和 `clean_session: false`。

**安全声明：** 该桥接不是安全级联锁。接入任何执行机构前，必须按具体工厂
验证 tag 映射、确认语义与故障行为。

## 用户、角色与审计

三种角色由统一策略强制：

| 能力 | viewer | operator | admin |
|------|--------|----------|-------|
| 查看看板、SOP、历史、统计 | 是 | 是 | 是 |
| SOP 增删、监控启停、训练、标注 | 否 | 是 | 是 |
| 告警规则、摄像头绑定、用户管理、审计 | 否 | 否 | 是 |

管理员用户管理：

```bash
GET  /api/auth/users
POST /api/auth/users              {"username": "...", "password": "...", "role": "viewer"}
PATCH /api/auth/users/{id}        {"role": "operator", "is_active": true}
```

停用用户无法登录，已有 token 也会被拒绝；WebSocket 连接同样会回表校验。

登录、SOP/绑定/告警规则变更、用户变更、ack、死信操作都会写入
`audit_events`，包含操作者、变更前后内容、IP/UA 和 SHA-256 哈希链：

```bash
GET /api/audit/?action=sop.create&limit=50   # 仅 admin
GET /api/audit/verify                        # {"valid": true}
```

SQLite 上通过触发器拒绝 `audit_events` 的 `UPDATE`/`DELETE`。PostgreSQL
部署应使用仅具 `INSERT`/`SELECT` 权限的数据库角色（见部署说明）。

### PostgreSQL

设置 `SOP_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/sop` 并安装
`requirements.txt` 依赖。生产实例启动前先用 Alembic 应用 schema：

```bash
alembic upgrade head
```

迁移链创建 users、operation_records、integration_acks、media_tickets、
outbox_events、audit_events 以及追加式审计触发器。SQLite 试点模式仍会
补建缺失表；PostgreSQL 不再使用裸 `create_all`，启动时必须精确匹配当前
唯一 Alembic head。

已有 SQLite 试点数据迁移到 PostgreSQL，请按
[SQLite → PostgreSQL 迁移指南](docs/deployment/postgres-migration.md) 操作；备份与恢复见[备份恢复手册](docs/deployment/backup-restore.md)。

## 默认账户

首次启动仅在配置 `SOP_INITIAL_ADMIN_PASSWORD` 后创建管理员账户。未配置时
生产模式拒绝启动，首次登录必须先改密，改密前不能访问其他业务 API。

| 用户名 | 密码 | 角色 |
|--------|------|------|
| admin | 配置的 `SOP_INITIAL_ADMIN_PASSWORD` | admin |

仅本地演示可显式设置 `SOP_DEMO_MODE=true`，此时允许
`admin/admin123`，且首次登录仍强制改密。生产环境禁止开启演示模式，并应
将 `SOP_SECRET_KEY` 设置为稳定的随机值。

升级时若检测到旧 `admin` 哈希仍可通过 `admin123` 校验，账户会被禁用。
必须配置 `SOP_ADMIN_RECOVERY_PASSWORD` 才能恢复；恢复后的首次登录仍强制改密。
若管理员 bcrypt 哈希无法解析，账户同样会被禁用并要求使用该恢复密码；
当系统没有可用的活动管理员时，启动会失败。恢复密码的分发、轮换和清理流程
见[管理员恢复运维手册](docs/deployment/admin-recovery.md)。

## 运行流程

```
摄像头源 → 采集线程 → 预处理 → YOLO26 检测 → 规则引擎 → 状态机（命中帧确认）→ 告警管理
                                    ↓                                           ↓
                              MediaPipe 手部                               自动截图归档
                                    ↓                                           ↓
                            特征融合 → LSTM 分类                             数据库记录
                                    ↓                                           ↓
                            Top3 候选计算                                  WebSocket 广播
                                    ↓                                           ↓
                              Dashboard 显示                         超时监督 / 指标 / 外部事件
```

## 后端架构

### 模块

- **camera/** — OpenCV 摄像头采集线程、多摄像头管理、图像预处理
- **inference/** — YOLO26 检测（兼容 YOLOv8）、MediaPipe 手部关键点、特征融合、LSTM 分类器、模拟数据生成
- **extractor/** — 通过规则引擎完成检测结果到 SOP 事件的映射
- **sop/** — SOP YAML CRUD、带命中帧确认的状态机
- **alert/** — 告警去重、升级和规则管理
- **observability/** — 运行延迟、吞吐、重连和事件指标
- **evaluation/** — 录制视频基准测试流水线
- **integrations/** — 签名 Webhook 和 MQTT 事件投递
- **training/** — 训练录像会话、步骤自动识别
- **api/** — REST API 路由（认证、SOP、监控、视频、训练、YOLO 标注）
- **models/** — SQLite 数据库和 ORM 模型（User、OperationRecord）

## 前端架构

- 使用 **Vue 3 Composition API** 和 **Pinia** 管理状态
- 使用 **Vite** 构建、**TailwindCSS** 样式
- 使用 **ECharts** 展示数据可视化
- 使用 **WebSocket** 接收实时更新并自动重连
- 使用 **Web Audio API** 播放告警声音

## 关键设计模式

1. **Mock 降级** — YOLO 检测器、手部提取器和手势分类器在无 GPU、无摄像头或依赖不可用时提供降级路径
2. **类别映射层** — 将 SOP 语义名称（board、tool、solder）映射到可配置的 COCO 检测类别
3. **命中帧确认** — 要求连续 `confirm_frames` 次检测（默认 3）才推进步骤，降低误触发
4. **严格顺序模式** — 默认开启 `strict_order` 并拒绝非当前步骤事件，合规场景不应关闭
5. **摄像头级隔离** — 每路摄像头拥有独立 Detector、SOP 状态、告警、截图、记录和 WebSocket 事件
6. **特征融合** — YOLO 特征（80 类 × 数量和置信度 = 160 维）与 MediaPipe 手部关键点（126 维）组成 286 维融合向量
7. **双形态交付** — FastAPI 同时提供 REST API 和构建后的 Vue SPA（catch-all 路由）
8. **运行监督** — 后台超时扫描生成终态事件，不阻塞摄像头推理
9. **故障隔离集成** — Webhook/MQTT 投递失败只计入指标，不会传入监控主循环

## 扩展

检测后端、时序投票器、事件 Sink、摄像头 scheme 和 SOP 规则字段都是稳定契约。
接口、注册点与兼容性规则见 [插件 SDK](docs/plugin-sdk.md)。

## 参与贡献

提交代码前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。

- [Fork 改造指南](docs/fork-adaptation.md)
- [.NET 8 / C# HTTP 与 WebSocket 接入](docs/integrations/dotnet-http-websocket.md)
- [Webhook HMAC-SHA256 接收端最小示例](docs/integrations/webhook-hmac-receiver.md)
- [ONNX Runtime CPU 后端实测部署指南](docs/deployment/onnx-cpu.md)
- [SOP 示例模板与场景说明](docs/sop-templates.md)
- [第三方组件与模型许可说明](docs/third-party-notices.md)
- [运营指标与复盘基线](docs/operations/adoption-metrics.md)
- [发版检查清单](docs/operations/release-checklist.md)
- [提交部署反馈](https://github.com/MacTian/AI-SOP/issues/new?template=deployment-feedback.yml)
- [提功能建议](https://github.com/MacTian/AI-SOP/issues/new?template=feature-request.yml)
- [报告 Bug](https://github.com/MacTian/AI-SOP/issues/new?template=bug-report.yml)
- [私下报告安全问题](SECURITY.md)
- [先试离线演示](README_zh.md#方式一3-分钟离线演示)

欢迎提交 Issues、功能建议、SOP 示例、部署经验和 Pull Request。

- **给项目点一个 Star**，让更多开发者发现它：[Star AI SOP Monitor](https://github.com/MacTian/AI-SOP/stargazers)
- **Fork 到自己的仓库**，改造成你的业务流程：[Fork on GitHub](https://github.com/MacTian/AI-SOP/forks)
- **提交问题或想法**，帮助项目继续完善：[Open an issue](https://github.com/MacTian/AI-SOP/issues)

## 许可证

本项目使用 [MIT License](LICENSE)。

---

**文档：** [中文版](README_zh.md) | [English Version](README.md)

如果这个项目帮你节省了时间，欢迎点一个 Star，让更多开发者看到它。
