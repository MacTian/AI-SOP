# 第三方组件、模型与演示资产许可说明

本仓库源代码按根目录 `LICENSE` 的 MIT License 发布。MIT 许可不自动覆盖第三方
模型权重、数据集、商标、依赖包、截图或其他第三方资产。

## 随仓库或运行时使用的资产

| 组件 | 位置或来源 | 发布状态 | 使用前核对 |
|---|---|---|---|
| AI-SOP 源代码 | `backend/`、`frontend/`、`scripts/`、`bridge/` | 随仓库发布 | MIT |
| MediaPipe HandLandmarker | `backend/inference/models/hand_landmarker.task` | 随仓库提供 | 核对 Google MediaPipe 和模型上游的再分发条款 |
| 时序步骤分类器 | `backend/inference/models/lstm_step_classifier.pt` | 随仓库提供 | 当前由项目 `LstmTrainer` 使用合成数据生成；替换真实数据后重新记录来源 |
| YOLO / Ultralytics | 运行时由软件包和设备任务下载或加载 | 不随源码包捆绑 | 核对所用 Ultralytics 版本的 AGPL-3.0 或商业许可；闭源商业分发前自行取得适用许可 |
| 演示视频 | 构建时由 `scripts/generate_demo_video.py` 生成 `demo.mp4` | 合成资产 | 无第三方视频素材；修改生成脚本时保持来源可追溯 |
| Python / Node.js 依赖 | `requirements*.txt`、`frontend/package-lock.json` | 安装时获取 | 遵循各依赖自身许可，发布二进制包时保留必要声明 |
| 用户数据集、视频和自训练模型 | 用户自己的部署 | 不在仓库内 | 用户自行确认采集授权、隐私、客户和员工画面使用权限 |

## 发布与交付要求

1. 对外发布 Docker 镜像或二进制包时，保留本项目 MIT 许可和本说明。
2. 不要把 Ultralytics 或第三方模型权重误标为 MIT。
3. 商业或闭源项目先核对每个模型和推理后端的许可，再决定是否分发权重或镜像。
4. 对客户交付时单独说明截图、录像、训练数据和自训练模型的所有权与保留周期。
5. 第三方条款发生变化时，以官方上游许可为准，并更新本文件。

本项目不提供法律意见。涉及商业合同、出口、隐私或安全认证时，请由组织法务和
合规团队确认。
