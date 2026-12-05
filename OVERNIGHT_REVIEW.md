# AI-SOP 无人值守修复台账

## 基线

- 仓库：`MacTian/AI-SOP`
- 基线分支：`main`
- 基线 commit：`4cc328c877dd0240c92289489d80df0a75bb3080`
- 工作分支：`fix/opus-overnight-security-runtime`
- 基线测试：`294 passed, 1 skipped`
- 本轮未合并 main，未部署生产，未访问真实摄像头、PLC 或 MES。

## 状态汇总

| ID | 严重性 | 状态 | 修复 commit |
| --- | --- | --- | --- |
| P0-1 默认管理员凭据 | P0 | FIXED | `4cd7867` |
| P0-2 任意 `.pt` 代码执行 | P0 | FIXED | `9b08604` |
| P1-CONFIRM 连续命中 | P1 | FIXED | `a8e3b8e` |
| P1-GESTURE 多摄像头手势隔离 | P1 | FIXED | `df70445` |
| P1-SOP-ROUNDTRIP SOP 配置 | P1 | FIXED | `ac12c0c` |
| P1-MOCK 推理静默降级 | P1 | FIXED | `c2faafd` |
| P1-CAMERA-STOP 摄像头关闭竞态 | P1 | FIXED | `ba82fe4` |
| P1-WS-BACKPRESSURE WebSocket 背压 | P1 | FIXED | `f3eb700` |
| P1-MEDIA-TICKET 流媒体 JWT 泄露 | P1 | FIXED | `125c3de` |
| P1-MODEL-SWITCH 模型原子切换 | P1 | FIXED | `22a511f` |
| P1-TRAINING 训练资源与互斥 | P1 | FIXED | `5b8ccdb` |
| P1-OUTBOX Outbox 与死信 | P1 | FIXED | `18d28fa` |
| P1-BRIDGE-ACK Bridge ACK 持久化 | P1 | FIXED | `18b5a86` |
| P1-POSTGRES PostgreSQL 与迁移 | P1 | FIXED | `e82d572` |
| P1-DEPENDENCIES npm 依赖分诊 | P1 | FIXED | `e437a75` |
| P1-DOCKER-MEDIAPIPE 容器手势运行库 | P1 | FIXED | `90fae0b` |

状态计数：FIXED 16，BLOCKED 0，DEFERRED 0，REJECTED 0。

## 逐项记录

### P0-1 默认管理员凭据

- 严重性：P0
- 状态：FIXED
- 位置：`backend/config.py`、`backend/models/database.py`、`backend/api/auth.py`、`frontend/src/views/ChangePassword.vue`
- 复现：基线空数据库自动创建 `admin/admin123`；首次登录可访问全部 API。
- 修复：生产首次启动必须配置 `SOP_INITIAL_ADMIN_PASSWORD`；`admin123` 仅允许显式 `SOP_DEMO_MODE=true`；首次登录 token 只能访问改密接口；前端增加强制改密页；Compose 移除硬编码密码。
- 测试：生产无密码启动失败；演示模式默认凭据可登录且只能改密；改密后旧密码 401、新密码 200；正常测试夹具不再以 `admin123` 登录。
- Commit：`4cd7867`
- 剩余风险：已有部署若未改密仍需运维轮换；策略级锁屏不在此代码控制范围。

### P0-2 任意 `.pt` 代码执行

- 严重性：P0
- 状态：FIXED
- 位置：`backend/api/yolo_training.py`、`backend/inference/model_manager.py`
- 复现：基线 operator 可上传含 `.pt` 的 ZIP，并把训练 `model` 指向该绝对路径，Ultralytics 最终以 `weights_only=False` 加载。
- 修复：上传流式落盘；限制压缩包大小、解压总量、成员数、压缩比、符号链接和模型文件；模型只允许预置名单或 SHA-256 注册目录；危险加载统一封装。
- 测试：`.pt/.pth/.pickle/.onnx/.engine/.rknn`、符号链接、超量 ZIP、绝对路径、UNC、URL、穿越路径均拒绝；合法预置模型仍可用。
- Commit：`9b08604`
- 剩余风险：自定义可信模型必须维护 `models/trusted_models.json` 和 SHA-256。

### P1-CONFIRM 连续命中

- 严重性：P1
- 状态：FIXED
- 位置：`backend/sop/state_machine.py`、`backend/main.py`
- 复现：初始 `hits=1`，稀疏命中累计到阈值即完成。
- 修复：初始命中为 0；每帧当前步骤命中加一、漏检清零；恰好 N 个连续命中才完成。
- 测试：稀疏命中不完成；恰好 N 个连续命中完成；无新帧不改变计数。
- Commit：`a8e3b8e`
- 剩余风险：多规则同帧命中仍按现有业务规则处理。

### P1-GESTURE 多摄像头手势隔离

- 严重性：P1
- 状态：FIXED
- 位置：`backend/inference/gesture_classifier.py`、`backend/inference/gesture_runtime.py`、`backend/main.py`
- 复现：两路摄像头交错输入时共享 hand-index 历史，错误产生 `put_down`。
- 修复：历史键改为 `(camera_id, hand_index)`；MediaPipe 调用串行化；摄像头移除后清理历史。
- 测试：两路历史隔离、并发提取最大并发为 1、摄像头清理后状态有界。
- Commit：`df70445`
- 剩余风险：真实 MediaPipe 硬件性能未测。

### P1-SOP-ROUNDTRIP SOP 配置

- 严重性：P1
- 状态：FIXED
- 位置：`backend/api/sop.py`
- 复现：API 保存含 gesture/action/confirm_frames 的 SOP 后，读取值被重置为默认。
- 修复：使用完整 `StepRule.model_validate()`，不再手工挑选字段。
- 测试：完整规则 JSON 保存后读取逐字段一致。
- Commit：`ac12c0c`
- 剩余风险：旧 YAML 的既有默认语义保持不变。

### P1-MOCK 推理静默降级

- 严重性：P1
- 状态：FIXED
- 位置：`backend/config.py`、`backend/inference/*`、`backend/main.py`
- 复现：模型或依赖失败时基线返回固定 mock 数据，`/health` 仍为 `ok`。
- 修复：strict 默认开启；mock 必须显式 `SOP_ALLOW_MOCK_INFERENCE=true`；健康检查暴露 backend/provider/strict/mock/reason，并返回 `degraded/failed`。
- 测试：默认 strict、无显式 mock 加载失败、显式 mock 健康状态 degraded、provider 降级可见。
- Commit：`c2faafd`
- 剩余风险：真实 GPU provider 未验证。

### P1-CAMERA-STOP 摄像头关闭竞态

- 严重性：P1
- 状态：FIXED
- 位置：`backend/camera/capture.py`、`backend/camera/multi_camera.py`
- 复现：基线 `stop()` 等待 3 秒后在另一线程 `release()`，读线程仍阻塞。
- 修复：VideoCapture 创建、读取、重连、释放都在同一采集线程；stop 仅发信号并等待；超时明确返回失败。
- 测试：阻塞 `read()` 时 stop 不释放、快速返回 False；释放读锁后由采集线程释放并退出。
- Commit：`ba82fe4`
- 剩余风险：真实 RTSP 驱动/OpenCV 后端未在现场验证。

### P1-WS-BACKPRESSURE WebSocket 背压

- 严重性：P1
- 状态：FIXED
- 位置：`backend/api/ws.py`、`backend/main.py`
- 复现：一个不读数据的客户端可阻塞顺序广播，线程侧每事件创建 task。
- 修复：每连接有界队列和独立 writer；发送超时关闭慢客户端；单一有界广播队列并记录丢弃；断开取消 writer。
- 测试：慢客户端不阻塞快客户端；广播队列有界；断开清理 task。
- Commit：`f3eb700`
- 剩余风险：实时事件仍可能按明确策略丢弃，前端需依靠 REST resync。

### P1-MEDIA-TICKET 流媒体 JWT 泄露

- 严重性：P1
- 状态：FIXED
- 位置：`backend/media_auth.py`、`backend/models/media_ticket.py`、`backend/api/auth.py`、`backend/api/video.py`、`backend/api/ws.py`、前端媒体组件
- 复现：基线 MJPEG 和 WebSocket URL 使用长期 JWT 查询参数。
- 修复：新增数据库持久化的短期、单次、用户/scope/resource 绑定 ticket；普通 JWT 查询参数拒绝；REST Bearer 保持兼容。
- 测试：JWT 查询拒绝；ticket 单次使用；过期失败；跨 scope/resource 失败。
- Commit：`125c3de`
- 剩余风险：多实例共享数据库下票据可工作，但部署需保持时钟同步。

### P1-MODEL-SWITCH 模型原子切换

- 严重性：P1
- 状态：FIXED
- 位置：`backend/inference/model_manager.py`、`backend/inference/engine.py`、`backend/api/yolo_training.py`
- 复现：基线只更新 labeling detector，多摄像头 live detector 不变；单摄像头热切换无互斥。
- 修复：ModelManager 注册全部 live engine；先完整加载所有候选；失败不切换；成功后在检测锁内原子替换。
- 测试：多 engine identity/path 全部变化；候选失败旧 detector 保留；在途 detect 完成后才切换。
- Commit：`22a511f`
- 剩余风险：模型加载耗时与内存占用需按真实模型测试。

### P1-TRAINING 训练资源与互斥

- 严重性：P1
- 状态：FIXED
- 位置：`backend/api/yolo_training.py`
- 复现：`downloading` 期间可再次 start；训练中可覆盖数据集；上传整块读入内存。
- 修复：非 idle 禁止 start；上传与 start 互斥；上传流式和 ZIP 限制；训练使用硬链接/副本快照并在结束后清理。
- 测试：双 start 只创建一个线程；训练中上传 409；训练线程收到不可变快照；超量 ZIP 拒绝。
- Commit：`5b8ccdb`
- 剩余风险：快照复制大数据的磁盘/时间成本需现场评估。

### P1-OUTBOX Outbox 与死信

- 严重性：P1
- 状态：FIXED
- 位置：`backend/models/outbox.py`、`backend/integrations/outbox.py`、`backend/integrations/events.py`、`backend/main.py`
- 复现：基线 DB 记录失败被吞，队列满仅内存计数，死信写失败杀死 sink worker。
- 修复：OperationRecord 与 outbox 同事务；持久 worker 重试、dead 状态、幂等 event_id；死信失败不杀 worker；健康检查暴露 pending/oldest/dead/store failures。
- 测试：原子提交；首次 DB 失败下一事件成功；worker 重启继续重试；死信文件失败后继续下一事件。
- Commit：`18d28fa`
- 剩余风险：外部 sink 必须按 `event_id` 保持幂等。

### P1-BRIDGE-ACK Bridge ACK 持久化

- 严重性：P1
- 状态：FIXED
- 位置：`bridge/state.py`、`bridge/core.py`、`bridge/main.py`、`bridge/config.py`
- 复现：pending 与 completed 仅在内存，restart 后 ACK 丢失或重复写 PLC。
- 修复：SQLite 持久 pending/completed；恢复 deadline/retry；processor 串行化 handle/tick；MQTT 稳定 client ID 和持久会话。
- 测试：pending 重启恢复；completed 不重写；通知重试跨重启；配置默认持久会话。
- Commit：`18b5a86`
- 剩余风险：真实 PLC tag 和 broker 未连接验证。

### P1-POSTGRES PostgreSQL 与迁移

- 严重性：P1
- 状态：FIXED
- 位置：`backend/models/database.py`、`backend/api/integrations.py`、`alembic/`
- 复现：基线 PostgreSQL 可裸 `create_all`；并发 ACK 唯一冲突返回 500。
- 修复：PostgreSQL 启动校验唯一 Alembic head，禁止裸建表；ACK 冲突回滚后读取并幂等合并。
- 测试：SQLite 迁移测试；临时 PostgreSQL 16 执行 0001→0004；未迁移库拒绝启动；append-only trigger；8 并发 ACK 全部 200 且仅一行。
- Commit：`e82d572`
- 剩余风险：生产 PostgreSQL 版本、备份和权限模型仍需部署演练。

### P1-DEPENDENCIES npm 依赖分诊

- 严重性：P1
- 状态：FIXED
- 位置：`frontend/package.json`、`frontend/package-lock.json`
- 复现：基线 `npm audit --omit=dev` 报 9 个生产 advisories（8 high）。
- 修复：升级 Axios 1.22.0、Vue 3.5.47、PostCSS 8.5.34；未执行 `npm audit fix --force`。
- 测试：`npm ci`、`npm run build` 成功；审计降至 1 个 moderate。
- Commit：`e437a75`
- 剩余风险：ECharts 5.6.0 有 moderate advisory，修复需要 6.1.0 主版本升级；当前图表仅渲染受控 status/time 数据，未发现可达输入路径，保留为后续独立升级验证项。

### P1-DOCKER-MEDIAPIPE 容器手势运行库

- 严重性：P1
- 状态：FIXED
- 位置：`Dockerfile`、`backend/inference/hand_extractor.py`
- 复现：容器启动时缺少 `libEGL.so.1`，MediaPipe 加载失败，但主程序仍记录 “Hand gesture recognition enabled”。
- 修复：镜像安装 `libegl1`、`libgles2`；加载失败改为抛出异常，由 main 明确记录 disabled。
- 测试：加载失败回归测试；重新构建镜像并运行容器，日志确认 HandLandmarker 成功加载。
- Commit：`90fae0b`
- 剩余风险：真实摄像头和 GPU/NPU 下 MediaPipe 性能仍需现场验证。

## 最终验证

- `python3 -m pytest tests/ -q`：`354 passed, 2 skipped`。
- PostgreSQL 16 容器：Alembic `0001_initial` 到 `0004_outbox_events` 成功。
- PostgreSQL smoke：`2 passed`，含 append-only trigger 和 8 路并发 ACK。
- 未迁移 PostgreSQL 启动：按预期失败，退出码 1，提示执行 `alembic upgrade head`。
- `npm ci && npm run build`：成功；Dashboard 大 chunk 警告仍存在。
- `npm audit --omit=dev`：0 high，1 moderate（ECharts）。
- `docker compose config`：通过。
- `docker build -t ai-sop-review:overnight .`：成功。
- Docker API-only smoke：容器 `/health` 返回 200，strict=true、mock=false、outbox running；HandLandmarker 与 EGL/GLES 加载成功。

## 未验证环境

- 真实 USB/RTSP 摄像头、断网重连和现场 OpenCV/FFmpeg 行为。
- 真实 GPU、RKNN、TensorRT 硬件和厂商驱动。
- 真实 MQTT broker、OPC UA/Modbus PLC、MES 网络和 ACK 时序。
- 24/7 稳定性、内存曲线、磁盘长期占用和工业现场电磁/网络条件。

