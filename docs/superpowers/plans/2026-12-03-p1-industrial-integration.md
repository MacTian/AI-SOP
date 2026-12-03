# P1 Industrial Integration 实施计划

> 状态：待确认启动项
> 基线：`main@81cf08d`（v0.2.0 + P1 runtime hardening 已合并，工作区干净）
> 依据：`docs/superpowers/plans/2026-12-01-optimization-roadmap.md`

**目标：** 把 P1 五项（ONNX、RKNN/TensorRT、OPC UA/Modbus、厂商 RTSP 预设、PostgreSQL/RBAC/审计）拆成可执行、可验收、互不阻塞的任务，并给出优先级与启动建议。

**原则：**
- 先软件后可验证硬件：没有设备的部分用 mock/离线黄金测试交付，真实设备验证列为人工清单。
- 每个里程碑独立可发布，各自 bump 版本、更新 CHANGELOG 与双语文档。
- 不在监控主进程里堆工业协议依赖；安全边界与部署边界分开。

---

## 一、现状结论（四项调研摘要）

### 推理层（P1-1 / P1-2）
- `Detection` / `DetectionResult` 已是稳定的跨后端契约（`backend/inference/detector.py:16-31`），但 `Detector` 实现体完全绑定 ultralytics，且 4 处直接 `Detector()` 构造（`main.py:264`、`multi_camera.py:58`、`engine.py:34`、`scripts/benchmark.py:38`），**缺一个工厂函数**。
- `load_model` 吞掉所有异常并静默降级 mock（`detector.py:64-69`），显式指定 ONNX 时不能沿用该语义，需要 strict 模式。
- LSTM 链路在顶层 `import torch`（`lstm_classifier.py:8-9`、`lstm_trainer.py:8-10`、`temporal_runtime.py:12`），`main.py:28/33` 顶层导入它们，导致**应用启动必然加载 torch**。P1-1 若要做到"边缘设备可不装 torch"，必须把这条链改为懒加载/可选依赖。
- P0-3 的 benchmark harness 后端无关（`benchmark_video` 只调 `detector.detect()`），但 CLI 没有 `--backend/--provider`，指标也没有 runtime 维度。

### 事件集成层（P1-3）
- sink 是鸭子类型（`name` + `emit`），`EventDispatcher` 已提供有界队列、重试、死信、按 sink 重放（`backend/integrations/events.py:18-213`），新 sink 接入点清晰。
- **事件没有唯一 ID**：信封与 payload 均无 `event_id`（`events.py:300-306`、`extractor/event.py:19-29`），时间戳在投递时生成；重试/重放无法幂等，PLC 侧会重复写。
- **没有任何设备入站 ack 通道**；现有 ack 只是操作员确认 UI 告警。
- 建议：**独立 bridge 进程**，主进程只补 `event_id` 和可选 ack API/状态表；OPC UA/Modbus 依赖不进主应用（`_SinkWorker` 是同步线程模型，OPC UA 是 asyncio 长连接，且握手是有状态双向流程）。

### 持久层与权限（P1-5）
- 业务层几乎全是 ORM，换 PostgreSQL 成本低；阻塞点是 `database.py` 的 `check_same_thread`（`:8-11`）、`PRAGMA table_info` 手写迁移（`:35-57`）、以及 naive/aware datetime 混用。
- **RBAC 不存在**：`role` 只是字符串，全仓库没有 `require_admin` 或角色比较；任何登录用户（含 operator）都能删除 SOP、改告警规则、管理绑定。
- 审计事实上 append-only（无 update/delete 代码），但**无数据库级不可变约束**；登录、配置变更、告警 ACK 未入库，告警仅存内存。
- 测试完全共享同一个 SQLite 文件（`conftest.py:7-13`），且直接 import `SessionLocal` 写入（`test_api.py:210-235`），换库前必须先做隔离。
- 多 worker 部署下 `SOP_SECRET_KEY` 未设置会每进程随机生成（`config.py:100-107`），PG 部署文档必须强制要求设置。

### 摄像头层（P1-4）
- source 解析集中在 `backend/camera/source.py:22-61`，预设放这里最自然；厂商 URI 需要在 scheme 分派处注册，否则会被误判为文件路径。
- 建议"代码常量表 + 文档"，不做独立配置文件：URL 模板必须被黄金测试逐字断言。
- 重连已有指数退避，但缺 RTSP 传输/超时选项（`OPENCV_FFMPEG_CAPTURE_OPTIONS`）、失败原因区分、卡流检测。
- **`SOP_CAMERA_DEVICE=""` 会被归一为 0**（`config.py:84-91`），CI 里并没有真正禁用摄像头；建议顺带加显式禁用开关。

---

## 二、优先级与依赖

推荐顺序（理由：先建抽象缝，再做集成，最后做基础设施重构；硬件项最后）：

| 顺序 | 里程碑 | 内容 | 依赖 | 预估 |
|---|---|---|---|---|
| 1 | **M1** | P1-1 ONNX Runtime 部署路径 | 无（P0-3 基线已完成） | 8–12 人日 |
| 2 | **M2** | P1-4 海康/大华/华睿 RTSP 预设 | 无，可与 M1 并行 | 3–5 人日 |
| 3 | **M3** | P1-3 OPC UA / Modbus TCP bridge | 事件 `event_id`（M3 内先做） | 10–15 人日 |
| 4 | **M4** | P1-5 PostgreSQL + RBAC + 不可变审计 | 建议 M3 之后（先有 event_id/审计对象） | 15–20 人日 |
| 5 | **M5** | P1-2 RKNN / TensorRT 适配器 | M1 工厂 + 真实硬件 | 10–15 人日（硬件门控） |

**与路线图原顺序的差异：** 路线图把 P1-2 紧随 P1-1。本计划将 M5 后置，因为 RKNN/TensorRT 需要 RK3588 / NVIDIA 设备才能验收；M2（预设）和 M3（bridge）是纯软件可交付、对试点价值更高。若已有硬件，可把 M5 提前到 M2 之后。

**可选的"快速成果"路径：** 若希望 3–5 天内有一个可发布的小版本，先做 M2，再回 M1。M2 风险最低且能立刻改善现场接入体验。

---

## 三、里程碑详情

### M1 — P1-1 ONNX Runtime 部署路径

**验收信号：** `SOP_INFERENCE_BACKEND=onnx` 时，完整链路（采集→检测→规则→状态机→告警→WebSocket）可用；同一视频文件上 benchmark 输出 PyTorch 与 ONNX 的 P95 延迟对比；ONNX-only 环境不安装 torch 也能启动（时序模型未启用时）。

#### 任务

- [x] 配置面：`backend/config.py` 推理段新增
  - `inference_backend: str = "torch"`（torch/onnx）
  - `onnx_model_path: str = ""`
  - `inference_provider: str = "CPUExecutionProvider"`
  - `inference_strict: bool = False`
- [x] 契约与工厂
  - 从 `Detector` 抽出 `DetectorBackend` Protocol：`load_model(path=None)` / `detect(frame)` / `annotate_frame(frame, result)` / `is_mock`
  - `annotate_frame` 放共享基类（纯 OpenCV，各后端复用）
  - 新增 `backend/inference/factory.py::create_detector(settings)`
  - 替换 4 处 `Detector()`：`main.py:264`、`multi_camera.py:58`、`engine.py:34`、`scripts/benchmark.py:38`
  - 更新 `tests/test_multi_camera.py:102-149`：从 patch `Detector` 改为 patch `create_detector`
- [x] ONNX 适配器 `backend/inference/onnx_detector.py`
  - letterbox 预处理、输出解码（兼容 YOLOv8 `[1,84,N]` 与端到端 NMS 输出）、NMS
  - 类名从 sidecar `*.names.json` 读取（导出脚本生成）
  - provider 选择（CPU/CUDA）、`inference_time` 填充
  - 模型缺失/依赖缺失时：strict 模式抛错，非 strict 才降级 mock
- [x] 导出脚本 `scripts/export_onnx.py`（dev-only 依赖 ultralytics）
- [x] 无 torch 部署
  - `lstm_classifier.py`、`lstm_trainer.py` 的 torch 导入改为函数内懒加载
  - `main.py` 对 `temporal_runtime` / `lstm_trainer` 改为按需导入
  - 拆分依赖：`requirements.txt`（核心）与 `requirements-torch.txt`（训练/时序），Dockerfile 增加 ONNX-only 构建参数或 target
- [x] Benchmark
  - `scripts/benchmark.py` 增加 `--backend/--provider/--device`
  - 输出 JSON 增加 `runtime`（backend/provider/device/model）
  - 文档记录同一视频的 torch vs onnx 基线
- [x] 测试
  - 工厂选择（torch/onnx/未知值报错）
  - 伪造 `InferenceSession` 测解码、letterbox、NMS、无检测、类名缺失
  - strict/降级行为
  - `import backend.inference.detector` 后 `sys.modules` 不含 torch
  - benchmark 集成（FakeDetector 模式复用 `tests/test_benchmark.py`）
- [x] 文档：双语 README 环境变量表与部署章节、`CLAUDE.md` 架构/配置表、CHANGELOG

**风险：**
- 输出解码与 ultralytics 版本强耦合；需在实现时核对 YOLO26 实际输出格式，必要时同时支持两类。
- "无 torch"目标会被 `video_analysis` / 训练路由间接破坏，需逐条 grep 验证。
- 数值对齐需容忍 bbox/conf 微小差异，测试用容差而非逐位相等。

---

### M2 — P1-4 厂商 RTSP 预设

**验收信号：** `SOP_CAMERA_DEVICE=hikvision://user:pass@host/channel/profile` 生成正确 RTSP URL；`SOP_CAMERA_DEVICES=0,dahua://...` 混合解析可用；离线测试覆盖三家 × 主/子码流；双语 README 更新。

#### 任务

- [x] `backend/camera/presets.py`
  - 冻结厂商表：hikvision（`/Streaming/Channels/{101|102}`）、dahua（`/cam/realmonitor?channel={n}&subtype={0|1}`）、hikrobot（按型号路径，先留可扩展映射）
  - `build_rtsp_url(vendor, host, port, channel, profile, username, password)` 纯函数
  - channel/profile 校验、URL 编码、默认端口 554
- [x] `backend/camera/source.py:47-54` 注册厂商 scheme
  - 厂商 URI → 标准 `rtsp://` 字符串，`kind="stream"`
  - label 继续走 `_safe_url`；补"query 不含凭据"测试
  - `multi_camera.py` / `capture.py` 零改动
- [x] RTSP 传输选项（可选但推荐）
  - `SOP_CAMERA_RTSP_TRANSPORT=tcp` + open timeout
  - 在 `capture.py:82` 构造前设置 `OPENCV_FFMPEG_CAPTURE_OPTIONS`
  - 文档注明该变量是进程级全局
- [x] 显式禁用摄像头开关（CI 硬化）
  - `SOP_CAMERA_DEVICE=none`（或 `SOP_ENABLE_CAMERA=false`），修正空字符串归一为 0 的现状
  - CI/release 使用该开关，不再依赖"打开失败被容忍"
- [x] 测试 `tests/test_camera_presets.py`
  - 三家 × 主/子码流黄金 URL
  - 端口覆盖、非法 channel/profile、缺 host、特殊字符密码
  - label 不含密码
  - 混合设备列表解析
  - 用生成的 URL 走现有 FakeCapture 重连测试
- [x] 文档
  - `README.md:61 / 127-128 / 146-148 / 232-235 / 384-396 / 454-459 / 487-497` 与 `README_zh.md` 对应章节
  - Docker/compose 覆盖示例（`docker-compose.yml:11,18-19`）
  - `CLAUDE.md:80-82 / 134-136` 配置表

**人工验证清单（需现场设备）：** 厂商鉴权方式（Basic/Digest）、H.265 兼容性、子码流真实分辨率、NVR 通道号假设、断网恢复时间、华睿型号路径差异。

---

### M3 — P1-3 OPC UA / Modbus TCP bridge

**架构决策：独立 bridge 进程。** 主进程只提供 `event_id`、可选入站 ack API 与确认状态存储；bridge 通过订阅 MQTT（现有 `ai-sop/events`）或接收签名 Webhook 获取事件，独立维护 PLC 连接与 ack 状态机。

**验收信号：** 模拟 bridge 将 `completed` / `timeout` 事件映射到 tag，PLC ack 经 bridge 回写后端并可查询；重复事件不重复写（`event_id` 幂等）；主应用依赖不新增 OPC UA/Modbus 包。

#### 任务

- [ ] 事件身份（先做，独立可合并）
  - `SopEvent` 增加 `event_id`（UUID），`to_dict()` 与信封都携带
  - 重试/重放保持同一 `event_id`
  - 测试：同事件多次投递 ID 不变
- [ ] 入站 ack 契约
  - 新增 `integration_acks` 表：`event_id`（唯一）、`sink`、`status`（pending/acked/timeout）、`acked_at`、`detail`
  - `POST /api/integrations/acks`（设备 token 或 HMAC 认证），重复 ack 幂等
  - `GET /api/integrations/acks`（认证）供运维/前端查询
  - 可选：ack 到达时广播 WebSocket
- [ ] Bridge 服务 `bridge/`（独立入口与依赖文件）
  - 输入：MQTT 订阅或 Webhook 接收，事件校验/去重
  - 映射：`{sop_id, step_id, step_status}` → node-id / 寄存器，映射表用 YAML 配置
  - OPC UA：`asyncua` 写 tag；订阅/轮询 ack tag
  - Modbus TCP：`pymodbus` 写线圈/寄存器；轮询 ack
  - 状态机：pending → acked / timeout；仅未 ack 事件按退避重投；`event_id` 去重
  - 健康检查与指标（连接状态、pending 数、ack 延迟、写失败）
  - 优雅退出
- [ ] 部署
  - `docker-compose.yml` 增加 `profiles: ["bridge"]` 服务
  - bridge 使用独立 requirements，不进主应用
- [ ] 测试
  - bridge core 用 fake OPC UA/Modbus client：映射、ack、超时、去重
  - 后端 ack API：401 / 200 / 重复 ack 幂等
  - 事件重放保持 `event_id`
- [ ] 文档
  - 集成指南：tag 映射示例、ack 时序图、安全声明（**不是安全级联锁接口**）
  - 双语 README 集成章节

**风险：**
- 现有 `_SinkWorker` 的"失败即整条重试"无幂等，bridge 不能直接复用死信重放做 PLC 重写；必须在 bridge 侧做 `event_id` 去重。
- OPC UA 服务器/PLC 不可得时，只能对 mock server 验证；真实握手列为人工清单。

---

### M4 — P1-5 PostgreSQL + RBAC + 不可变审计

**建议拆成两个可独立合并的阶段：**
- **5a 持久层可移植 + 测试隔离**（先做，风险高、收益基础）
- **5b RBAC + 审计**（依赖 5a 的迁移能力）

**验收信号：** 应用通过 Alembic 在 PostgreSQL 上启动；viewer 只读（写操作 403）、operator 可业务写入、admin 可管理用户/配置；审计表拒绝 UPDATE/DELETE 且哈希链可校验；测试在 SQLite 与 PG 上均隔离且通过。

#### 5a 任务

- [ ] 引入 Alembic
  - 首个 revision 固化现有 `users` / `operation_records`
  - `init_db` 改为部署期 `alembic upgrade head`；删除 `_run_migrations`
  - `create_all` 仅保留给临时测试库
- [ ] 数据库可移植
  - `database.py:8-11` 按 dialect 条件化 `connect_args`，增加 `pool_pre_ping`/池参数
  - `requirements.txt` 增加 `psycopg[binary]`（或 psycopg2-binary）
  - 沿用 `SOP_DATABASE_URL`，不改环境变量名
- [ ] 时间语义统一
  - 模型改 `DateTime(timezone=True)`，写入统一 `datetime.now(timezone.utc)`
  - 查询侧去掉 naive `utcnow()`（`api/stats.py:22,52`）
  - 可选：统计改用 PG `date_trunc`
- [ ] 测试隔离
  - session 级 fixture 在 import `backend.main` 前设置临时 `SOP_DATABASE_URL`
  - `get_db` override + 事务回滚；每测试独立用户/token
  - 修复 `test_api.py:210-235` 直接 `SessionLocal`
  - CI 增加 postgres service 与 marker 任务
- [ ] 一次性 SQLite → PG 数据搬迁脚本 + 备份/恢复文档

#### 5b 任务

- [ ] 角色模型
  - `admin` / `operator` / `viewer`（Enum 或校验约束）
  - `require_role(...)` 依赖，逐路由/逐方法挂载（不要只改 router 级）
  - viewer 仅 GET；operator 业务写；admin 用户/配置管理
  - 用户管理端点：创建/禁用/改角色/改密
  - WebSocket 认证回表校验（`api/ws.py:65-77`）
  - 文档强制多 worker 设置 `SOP_SECRET_KEY`
- [ ] 审计
  - `audit_events`：`actor`、`action`、`target`、`before/after`、IP/UA、`occurred_at`、`prev_hash`、`hash`
  - 覆盖登录、SOP/绑定/告警规则变更、训练、ack、用户管理
  - 与业务写同事务；哈希链校验函数
  - 数据库层：低权限角色（仅 INSERT/SELECT）或触发器拒绝 UPDATE/DELETE
  - 只读审计查询 API（admin）
- [ ] 测试
  - RBAC 矩阵：三种角色 × 读/业务写/管理端点
  - 审计哈希链校验、篡改检测
  - Alembic upgrade/downgrade smoke
- [ ] 文档：PG 部署、安全模型、角色权限表、审计查询示例

**风险：**
- 测试隔离是前置条件，先做 5a 再动 RBAC，否则回归噪音会掩盖 RBAC 问题。
- 审计"不可变"必须应用层 + 数据库层双重保障，仅"代码没有 update"不满足验收。
- SQLite → PG 数据搬迁需在真实数据上演练。

---

### M5 — P1-2 RKNN / TensorRT 适配器（硬件门控）

**前置：** M1 的 `DetectorBackend` 工厂稳定；拿到 RK3588 或 NVIDIA GPU/Jetson 设备。

- [ ] RKNN 适配器（`rknn-toolkit2` / `rknnlite`），实现 `DetectorBackend`
- [ ] TensorRT 适配器（导出 engine，必要时用 `trtexec`）
- [ ] 导出与部署脚本、设备端安装指南
- [ ] 用同一视频跑 benchmark，记录 FPS/P95，输出 runtime 元数据
- [ ] 无硬件时的最小交付：适配器骨架 + mock 测试 + 设计文档，不排正式验收

**若短期无硬件：** 本项仅保留设计说明，优先投入 M1–M4。

---

## 四、横向工程项

| 项 | 内容 | 落点 |
|---|---|---|
| `event_id` | 事件唯一 ID，重试/重放稳定 | M3 前置，也可独立小 PR |
| strict 推理模式 | 显式后端失败不伪装成 mock | M1 |
| 测试隔离 | 临时 DB + 事务回滚 | M4-5a（M1/M2 沿用现有模式） |
| 时间语义 | timezone-aware DateTime | M4-5a |
| CI | 新增 ONNX job、PG service job；release 用显式禁摄像头开关 | M1/M2/M4 |
| 版本 | 0.3.0 = M1+M2；0.4.0 = M3；0.5.0 = M4；0.6.0 = M5 | 每里程碑 |
| 文档 | 双语 README、CLAUDE.md、CHANGELOG 同步 | 每里程碑 |

---

## 五、待确认的决策点

1. **硬件**：是否有 RK3588 / NVIDIA GPU / Jetson 可用于 M5？（没有则 M5 只做设计文档）
2. **PLC/OPC UA**：是否有可联调的 OPC UA server / Modbus 从站？（没有则 M3 只对 mock 验证）
3. **现场摄像头**：是否有海康/大华/华睿 RTSP 源可做人工验证？（离线黄金测试不受影响）
4. **部署形态**：试点是单用户还是多用户？（决定 M4 的紧迫度与是否需要 viewer）
5. **无 torch 是否硬要求**：若边缘设备预装 torch，M1 可先只做 ONNX 适配器，懒加载重构延后；但路线图目标是工业 PC/边缘盒，建议保留。

---

## 六、建议启动

**推荐从 M1（ONNX）开始**：它是路线图的下一步，产出抽象缝供 M5 复用，且不需要硬件即可完整验收。

**若想先拿一个低风险、3–5 天可见的成果**：先做 M2（厂商预设），发布 0.3.0-alpha，再回 M1。

启动后按本仓惯例：每个任务独立提交、独立测试，里程碑结束合并并更新 CHANGELOG。
