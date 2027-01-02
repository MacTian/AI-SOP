# ONNX Runtime CPU 后端实测部署指南

本文面向没有 NVIDIA GPU 的普通 CPU 机器，记录 `SOP_INFERENCE_BACKEND=onnx`
配合 `CPUExecutionProvider` 的导出、启动、`/health` 验证与实测吞吐/延迟。
RKNN/TensorRT 等边缘后端见[边缘推理](edge-rknn-tensorrt.md)。

> 实测环境：WSL2（Ubuntu 22.04 用户态，内核 6.18.58.1-microsoft-standard-WSL2）、
> 12th Gen Intel Core i9-12950HX（12 核 24 线程）、15 GiB 内存。
> 测量日期 2027-01-02。不同 CPU、内存带宽与线程数下结果会明显变化，请在自己的
> 目标机器上复测。

## 1. 导出 ONNX 模型

在开发机（需要 `ultralytics` 与 `onnx`，`requirements.txt` 环境）执行：

```bash
python3 scripts/export_onnx.py models/yolo26n.pt --output models/yolo26n.onnx
```

导出会同时生成类名 sidecar：

```text
models/yolo26n.onnx
models/yolo26n.onnx.names.json   # 80 个 COCO 类名，按 class id 排序
```

`SOP_INFERENCE_STRICT=true`（默认）时缺少或损坏 sidecar 会直接失败，不会回退到
数字类名。模型文件不随仓库提交；`.gitignore` 已忽略 `models/*.onnx` 与
`*.names.json`。

本次实测模型：YOLO26n（122 层，2,408,932 参数，5.4 GFLOPs，输入 640×640，
opset 12），`yolo26n.pt` 约 5.3 MB，导出 ONNX 约 9.4 MB，类名 80 个。

## 2. 安装运行依赖（仅 CPU / ONNX）

```bash
python3 -m pip install -r requirements-onnx.txt
```

`requirements-onnx.txt` 只包含 ONNX Runtime 运行时，不安装 PyTorch、
Ultralytics 或 MediaPipe，启动时也不会导入 torch。需要手部关键点手势或
LSTM 时序模型时，仍需使用 `requirements.txt`。

> 版本说明：`requirements-onnx.txt` 固定为 `onnxruntime==1.32.0`；本次实测机器
> 上实际安装的是 `onnxruntime==1.23.2`。升级 onnxruntime 后请按第 6 节复测。

## 3. 环境变量

```bash
export SOP_INFERENCE_BACKEND=onnx
export SOP_ONNX_MODEL_PATH=models/yolo26n.onnx
export SOP_ONNX_CLASS_NAMES_PATH=models/yolo26n.onnx.names.json
export SOP_INFERENCE_PROVIDER=CPUExecutionProvider
export SOP_INFERENCE_STRICT=true
export SOP_ALLOW_MOCK_INFERENCE=false

# 服务运行参数（本地验证示例）
export SOP_ENVIRONMENT=development          # production 时必须设置 SOP_SECRET_KEY
export SOP_INITIAL_ADMIN_PASSWORD='<strong-password>'   # 首次启动必须提供
export SOP_DATABASE_URL=sqlite:///./sop_monitor.db
```

- `SOP_ONNX_CLASS_NAMES_PATH` 留空时默认读取 `<SOP_ONNX_MODEL_PATH>.names.json`。
- 无摄像头时可用本地视频文件联调：设置
  `SOP_CAMERA_DEVICE=/path/to/sample.mp4` 与 `SOP_CAMERA_LOOP_FILE=true`
  （仓库自带 `scripts/generate_demo_video.py` 可生成测试视频）；仅需 REST API
  时设置 `SOP_CAMERA_ENABLED=false`。
- 生产模式（`SOP_ENVIRONMENT=production`）缺少 `SOP_SECRET_KEY` 会拒绝启动，
  可用 `openssl rand -hex 32` 生成稳定密钥。

## 4. 启动命令

### 本地启动

```bash
cd /path/to/AI-SOP
python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

实测启动日志关键行：

```text
INFO:backend.inference.onnx_detector:ONNX model loaded: 80 classes from models/yolo26n.onnx (provider=CPUExecutionProvider)
INFO:backend.inference.engine:Inference engine started
INFO:     Uvicorn running on http://127.0.0.1:8000
```

`requirements-onnx.txt` 未安装 MediaPipe 时会记录
`Hand gesture recognition disabled: Failed to load HandLandmarker`，属预期降级；
手势相关证据不可用，依赖 `expected_actions` 的步骤仍会失败关闭。

### Docker 启动

Dockerfile 通过构建参数选择 ONNX 依赖（不安装 PyTorch / Ultralytics / MediaPipe）：

```bash
docker build --build-arg INFERENCE_BACKEND=onnx -t ai-sop-monitor:onnx .

docker run --rm -p 8000:8000 \
  -e SOP_ENVIRONMENT=production \
  -e SOP_SECRET_KEY='<openssl rand -hex 32>' \
  -e SOP_INITIAL_ADMIN_PASSWORD='<strong-password>' \
  -e SOP_INFERENCE_BACKEND=onnx \
  -e SOP_ONNX_MODEL_PATH=/app/models/yolo26n.onnx \
  -e SOP_ONNX_CLASS_NAMES_PATH=/app/models/yolo26n.onnx.names.json \
  -e SOP_INFERENCE_PROVIDER=CPUExecutionProvider \
  -e SOP_CAMERA_DEVICE=/app/samples/demo.mp4 \
  -e SOP_CAMERA_LOOP_FILE=true \
  -v "$PWD/models:/app/models:ro" \
  -v ai-sop-data:/app/data \
  -v ai-sop-runtime:/app/runtime \
  ai-sop-monitor:onnx
```

镜像内自带构建时生成的 `/app/samples/demo.mp4` 可用于无摄像头验证；把
`SOP_CAMERA_DEVICE` 替换为 `0`（配合设备映射）或 RTSP 地址即可接真实画面。
`-v "$PWD/models:/app/models:ro"` 需保证容器内用户（UID 10001）对模型与 sidecar
可读。也可以直接使用基础 `docker-compose.yml` 的挂载，但 Compose 未暴露
`INFERENCE_BACKEND` 构建参数，ONNX 镜像推荐上述 `docker build --build-arg`。

## 5. `/health` 预期输出

使用本地视频文件 + ONNX CPU 启动后，`curl -s http://127.0.0.1:8000/health`
实测返回（省略 metrics/integrations/storage 细节）：

```json
{
  "version": "0.3.2",
  "status": "ok",
  "camera": true,
  "camera_count": 1,
  "inference": true,
  "inference_health": {
    "status": "ok",
    "mode": "ready",
    "backend": "onnx",
    "provider": "CPUExecutionProvider",
    "strict": true,
    "allow_mock": false,
    "mock": false,
    "reason": null
  },
  "inference_fps": 1.642
}
```

判读要点：

- `status` 为 `ok`、`inference_health.mode` 为 `ready`、`backend` 为 `onnx`、
  `mock` 为 `false` 才表示真实 ONNX 推理就绪；若为 `degraded`/`mock`，
  检查模型路径、sidecar 与 provider。
- `inference_fps` 是采集推理循环的实际触发频率，受
  `SOP_INFERENCE_INTERVAL`（默认 0.5 秒，约 2 次/秒）约束，不等于检测器原始
  吞吐。需要更高频率时调小该值（以 CPU 占用为代价）。
- 该次实测中 `metrics.cameras["default"].latency_ms` 为
  `last=30.712, avg=31.981, p50=31.110, p95=45.900, max=47.662`（19 次推理）。

## 6. 实测吞吐与延迟

复现步骤（在仓库根目录）：

```bash
python3 scripts/generate_demo_video.py --output sample.mp4 --seconds 15

SOP_ENVIRONMENT=development python3 scripts/benchmark.py sample.mp4 \
  --backend onnx --model models/yolo26n.onnx \
  --provider CPUExecutionProvider --output onnx.json

SOP_ENVIRONMENT=development python3 scripts/benchmark.py sample.mp4 \
  --backend torch --model models/yolo26n.pt \
  --device cpu --output torch.json
```

测试条件：`sample.mp4`（640×360，12 fps，180 帧，15 秒），`--sample-fps 2`
采样 30 帧（默认 `--max-frames 500`），同一视频、同一模型权重、同一台机器，
ONNX 与 PyTorch 均使用 CPU。软件环境：Python 3.10.12、onnxruntime 1.23.2、
OpenCV 4.10.0、numpy 2.2.6，导出机为 ultralytics 8.4.61 /
torch 2.12.0+cu130（仅导出，不参与 CPU 推理）。

实测结果：

| 后端 | processed_fps | wall_time | 平均延迟 | P50 | P95 | 最大延迟 |
|---|---:|---:|---:|---:|---:|---:|
| `onnx` + `CPUExecutionProvider` | 33.37 | 0.899 s | 26.32 ms | 23.55 ms | 49.27 ms | 68.76 ms |
| `torch` + CPU（基线） | 9.22 | 3.253 s | 105.49 ms | 33.77 ms | 61.78 ms | 2159.31 ms |

说明：

- 延迟包含预处理（letterbox/resize）、ONNX Runtime 推理与后处理/NMS；
  PyTorch 基线最大延迟包含首帧加载预热，因此平均值偏高，稳态 P50/P95 更接近。
- 该视频为合成画面，检测数为 0，不能代表真实工位密度下的后处理开销。
- 单次运行结果仅作参考；发布对比时建议用 `scripts/benchmark_suite.py`
  记录 model-card（模型、视频、硬件）并多次测量。
- 在这台 12 核 CPU 上，ONNX CPU 原始吞吐约为 PyTorch CPU 的 3.6 倍，足以支撑
  单路摄像头的默认推理间隔；多路摄像头会按路数线性占用 CPU，需结合 P95 延迟
  与队列情况评估。

## 7. 已知限制

- **严格模式不降级**：默认 `SOP_INFERENCE_STRICT=true`，模型缺失、sidecar
  缺失/损坏、onnxruntime 未安装或 provider 不可用都会拒绝启动，不会静默回退
  mock。只有显式设置 `SOP_INFERENCE_BACKEND=mock` 且同时满足
  `SOP_INFERENCE_STRICT=false`、`SOP_ALLOW_MOCK_INFERENCE=true` 才允许 mock。
- **类名 sidecar 必需**：`<model>.names.json` 或 `SOP_ONNX_CLASS_NAMES_PATH`
  必须与模型类别顺序一致，否则规则匹配会全部失效。
- **静态 640×640 输入**：导出脚本默认 `--imgsz 640` 且 `dynamic=False`；适配器
  默认 640×640，若模型声明了静态输入形状会读取实际宽高，但其它输入尺寸未经
  实测验证，更换前需重新验证 letterbox、解码与 NMS 结果。
- **MediaPipe/时序模型不在 ONNX-only 依赖中**：`requirements-onnx.txt`
  不含 mediapipe 与 torch；手势分类关闭，LSTM 时序动作模型不可用，配置了
  `expected_actions` 的步骤会保持未完成（失败关闭）。需要这些能力时改用
  `requirements.txt` 并单独导出/配置时序模型。
- **生产启动校验**：`SOP_ENVIRONMENT=production` 时未配置 `SOP_SECRET_KEY`
  会直接失败；首次启动还必须提供 `SOP_INITIAL_ADMIN_PASSWORD`。
- **CPU 线程竞争**：ONNX Runtime 默认使用多线程；与多路采集/其它服务共享机器
  时可能互相抢占，建议在目标机器上按实际相机路数复测 P95 延迟。
