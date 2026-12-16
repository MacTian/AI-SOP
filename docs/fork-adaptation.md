# Fork 改造指南

本指南用于从官方 Release 开始，把示例 SOP 改造成自己的摄像头和业务流程。

## 1. 固定基线

```bash
git clone https://github.com/MacTian/AI-SOP.git
cd AI-SOP
git switch --detach v0.3.0
docker compose -f docker-compose.demo.yml up --build
```

先确认 KPI 能运行，再开始修改。演示模式明确使用 Mock，只用于验证界面、SOP
和事件链路，不代表真实模型效果。

## 2. 替换摄像头源

生产环境复制 `.env.example` 为 `.env`，先设置管理员初始密码和签名密钥，再按
现场选择一种源：

| 场景 | 配置示例 |
|---|---|
| USB 摄像头 | `SOP_CAMERA_DEVICE=0` |
| 本地视频 | `SOP_CAMERA_DEVICE=/data/videos/station.mp4` |
| RTSP | `SOP_CAMERA_DEVICE=rtsp://user:pass@192.168.1.10/stream1` |
| 海康预设 | `SOP_CAMERA_DEVICE=hikvision://user:pass@192.168.1.10/1/main` |
| 大华预设 | `SOP_CAMERA_DEVICE=dahua://user:pass@192.168.1.10/1/sub` |
| 华睿预设 | `SOP_CAMERA_DEVICE=hikrobot://user:pass@192.168.1.10/1/main` |

多路摄像头使用 `SOP_CAMERA_DEVICES=0,rtsp://...`。RTSP 建议设置
`SOP_CAMERA_RTSP_TRANSPORT=tcp`，并用现场网络验证打开超时和重连。

使用 Docker 时，RTSP、HTTP 和本地视频源不需要设备映射；本机 USB 摄像头使用
`docker compose -f docker-compose.yml -f docker-compose.usb.yml up --build`。

## 3. 替换 SOP 和绑定

1. 复制 `sop_definitions/example_assembly.yaml` 为
   `sop_definitions/your_station.yaml`。
2. 修改 `sop_id`、步骤顺序、`expected_objects`、超时和 `confirm_frames`。
3. 在 `.env` 中保持 `SOP_SOP_DIR` 指向定义目录。
4. 用 `POST /api/bindings/` 把 `camera_id` 与 `sop_id` 显式绑定，再通过
   Dashboard 或 API 启动 SOP。

请求示例：

```json
{
  "camera_id": "default",
  "sop_id": "your_station"
}
```

只有显式绑定并且摄像头已激活时，对应 SOP 实例才会运行。

## 4. 选择推理后端

| 后端 | 配置 | 适用阶段 |
|---|---|---|
| Mock | `SOP_INFERENCE_BACKEND=mock`、`SOP_INFERENCE_STRICT=false`、`SOP_ALLOW_MOCK_INFERENCE=true` | 只验证界面和流程 |
| PyTorch | `SOP_INFERENCE_BACKEND=torch` | 开发与模型验证 |
| ONNX Runtime | `SOP_INFERENCE_BACKEND=onnx` | 无 PyTorch 的 CPU/Windows 部署 |
| RKNN | `SOP_INFERENCE_BACKEND=rknn` | RK3588 等边缘设备 |
| TensorRT | `SOP_INFERENCE_BACKEND=tensorrt` | 已实现适配器的 NVIDIA 主机 |

生产保持 `SOP_INFERENCE_STRICT=true`。需要真实模型时，不要把 Mock 作为兜底。

## 5. 接入告警和工业系统

- 通用事件：配置 `SOP_WEBHOOK_URL` 和 `SOP_WEBHOOK_SECRET`。
- MQTT：配置 `SOP_MQTT_BROKER`、`SOP_MQTT_TOPIC` 和认证信息。
- OPC UA / Modbus：使用 `bridge/` sidecar，先测试事件去重、ACK 和超时回写。
- .NET/WPF：参考 `docs/integrations/dotnet-http-websocket.md`。

Webhook、MQTT 和桥接不是安全联锁。接入执行机构前必须验证失败状态、网络中断和
人工接管流程。

## 6. 验证并反馈

```bash
python3 -m pytest -q
cd frontend && npm ci && npm run build
```

记录你的摄像头、推理后端、硬件和 `/health` 输出，删除凭据后通过部署反馈模板
提交结果。成功适配和失败排查都建议反馈，便于下一步把经验写入官方文档。
