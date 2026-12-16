# AI-SOP 运营转化与 Fork 留存优化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **执行状态（2026-12-16）：** 已完成并发布为 `v0.3.0`。执行证据与发布结果见第 10 节；后续非阻塞优化在独立跟进中维护。

**Goal:** 在不新增核心视觉算法能力的前提下，把 AI-SOP 现有能力转化为“3 分钟能跑、可稳定 Fork、愿意反馈、能接入工业系统”的开源交付体验。

**Architecture:** 保留严格的生产默认值。新增显式 `mock` 推理后端、文件视频循环和内置演示 SOP，使用独立 `docker-compose.demo.yml` 提供运行时无需摄像头、GPU 或公网下载模型的演示路径。生产 Compose 继续 fail-closed，通过 `.env` 注入管理员初始密码和签名密钥。版本、Release、Issue 模板、Fork 指南、.NET 接入示例、第三方许可说明和运营指标共同形成可重复的发布闭环。

**Tech Stack:** FastAPI、Pydantic Settings、OpenCV、Docker Compose、Vue 3/Vite、GitHub Actions、GitHub Issue Forms、Python 3.10+、pytest。

**Baseline:** `main@e7c2025`，2026-12-16；31 Star、15 Fork、0 Watch、0 Open Issue、0 GitHub Release。

---

## 1. 运营输入与问题定义

2026-12-16 的公开数据和仓库流量信息显示：

| 信号 | 现状 | 运营含义 |
|---|---:|---|
| Fork / Star | 15 / 31 = 48.4% | 用户不是单纯围观，更倾向于拿走代码改造 |
| 去重用户 | 40 人，其中 6 人同时 Star 和 Fork | 双动作高度偏向自用和二次开发 |
| 最近 14 天浏览 | 436 次 / 122 个独立访问者 | 访问端与 Clone 端都指向实际试用 |
| 最近 14 天 Clone | 408 次 / 223 个独立账号 | 实际试用人数显著高于 Star/Fork 可见数 |
| 正式 Release | 0 个 | Fork 用户缺少可固定、可比较的版本基线 |
| Open Issue | 0 个 | 缺少部署反馈入口，问题可能停留在私有渠道或直接流失 |
| 主要文档 | `README_zh.md` 是访问量最高的详细页面 | 中文首跑路径应优先优化 |
| 公开技术痕迹 | 工业视觉、PLC/MES、边缘推理、机器人、通用 CV、全栈开发者混合 | 需要同时服务“现场工程师”和“工程化开发者” |

## 2. 目标与非目标

### 2.1 目标

- 首次访问者在构建完成后，仅用 Docker 即可启动带视频、Mock 检测、Dashboard 和演示 SOP 的完整应用。
- 全新用户不需要手工查找 Compose override、环境变量或默认 SOP 绑定。
- 生产默认值保持严格模式，Mock 只能在显式非严格配置下启用。
- 发布 `0.3.0` 正式基线，提供源码包和前端产物，Fork 用户可以固定版本。
- 建立“部署反馈 Issue → 文档修正 → PR → Release”的反馈闭环。
- 为工业视觉和上位机开发者提供可复制的 Fork 改造路径、C#/.NET 8 接入示例和许可边界说明。
- 用可重复的 GitHub CLI 指标检查 Star、Fork、Clone、反馈和 Release 状态。

### 2.2 非目标

- 不新增检测模型、训练算法、SOP 规则语义或时序模型能力。
- 不重做前端信息架构，只补齐演示提示和文档入口。
- 不把 Mock 模式变成生产默认行为。
- 不在仓库中写死管理员密码、签名密钥或任何敏感凭据。
- 不声称项目已达到安全联锁、质量认证或 24/7 产线认证。
- 不实现多站点管理或组织级租户模型。

## 3. 优化需求

| 需求 ID | 优先级 | 需求 | 验收标准 |
|---|---|---|---|
| REQ-01 | P0 | 一键离线演示 | 执行 `docker compose -f docker-compose.demo.yml up --build` 后，无需摄像头、GPU、模型下载即可打开 Dashboard、视频和演示 SOP |
| REQ-02 | P0 | 首跑文档与环境变量一致 | README、英文 Quick Start、`.env.example`、生产 Compose 使用同一套变量名和命令 |
| REQ-03 | P0 | 正式 Release 基线 | 版本号统一为 `0.3.0`，CHANGELOG 有对应章节，GitHub Release 包含源码包和前端产物 |
| REQ-04 | P0 | 部署反馈闭环 | 提供部署反馈、Bug 表单和 PR 模板，README 可直接进入反馈入口 |
| REQ-05 | P1 | Fork 改造路径 | 提供从替换摄像头、替换 SOP、切换推理后端到接入事件出口的分步指南 |
| REQ-06 | P1 | 工业上位机接入示例 | 提供 .NET 8/C# 的登录、媒体票据、WebSocket 和 ACK API 示例 |
| REQ-07 | P1 | 模型与第三方许可透明 | 明确 MIT 只覆盖项目代码，列出 YOLO、MediaPipe、依赖和演示资产的许可边界 |
| REQ-08 | P1 | 运营指标复盘 | 固化基线、每周检查命令、指标定义和 30 天观察目标 |

## 4. 方案设计

### 4.1 演示路径与生产路径隔离

生产 `docker-compose.yml` 继续使用严格推理默认值。演示使用独立的 `docker-compose.demo.yml`，原因如下：

- 基础 Compose 绑定了 `/dev/video0`，使用 override 不容易跨 Compose 版本安全移除设备映射。
- 演示需要显式设置 `SOP_DEMO_MODE=true`、Mock 推理和文件视频循环，独立文件更容易审计。
- 演示使用独立数据卷，默认不污染生产 SQLite 数据。
- 演示构建参数使用 `INFERENCE_BACKEND=mock`，不安装 PyTorch、Ultralytics 或 ONNX Runtime，缩短首次构建时间。

### 4.2 Mock 安全边界

新增 `SOP_INFERENCE_BACKEND=mock` 时，工厂必须同时满足：

- `SOP_INFERENCE_STRICT=false`
- `SOP_ALLOW_MOCK_INFERENCE=true`

缺少任意一个条件都立即抛错。`/health` 继续返回 `status=degraded`、`mode=mock`，避免演示模式被误认为真实推理。

### 4.3 文件视频循环

新增 `SOP_CAMERA_LOOP_FILE=true`，默认 `false`。仅在相机源类型为 `file` 且读到文件末尾时，将 `CAP_PROP_POS_FRAMES` 复位到 0。RTSP、USB 设备仍走原有重连逻辑。

连续复位最多 3 次，每次复位后至少等待一个采集间隔；成功读到帧后清零复位计数。损坏文件或伪 EOF 不能形成无休眠循环。

### 4.4 演示 SOP 与默认绑定

新增：

- `demo/sop_definitions/demo.yaml`：只使用 Mock 检测器固定输出的 `person` 和 `tool` 类别，保证步骤能推进。
- `demo/bindings.yaml`：把 `default` 摄像头绑定到 `demo` SOP。

演示 Compose 将 `SOP_SOP_DIR` 指向 `/app/demo/sop_definitions`，将
`SOP_BINDINGS_PATH` 指向镜像内的 `/app/demo/bindings.yaml`，避免演示 SOP
出现在生产 SOP 列表。设置 `SOP_STRICT_ORDER=true` 后，第 2 步必须等待
第 1 步完成；两步各设置 `confirm_frames: 6`，按 0.5 秒推理间隔，第 1 步
约 3 秒完成，第 2 步约 2.5 秒完成，一轮全程约 5.5 秒。设置
`SOP_DEMO_REPEAT_SOP=true` 后，演示 SOP 完成后等待 3 秒自动重新开始。

演示绑定位于镜像内，重建容器会恢复默认。README 必须明确长期改造应挂载自己的
`SOP_BINDINGS_PATH`。

### 4.5 版本与发布

建立单一后端版本源 `backend/version.py`，FastAPI、`/health`、前端 `package.json` 和 CHANGELOG 统一到 `0.3.0`。Vite 输出到仓库根 `static/`，Release workflow 必须打包 `static/` 而非不存在的 `frontend/dist/`。合并后创建 `v0.3.0` tag，触发 `.github/workflows/release.yml`。

### 4.6 生产 Compose 的设备与凭据边界

- 基础 `docker-compose.yml` 不再固定映射 `/dev/video0`，RTSP、HTTP、视频文件或无摄像头部署可以直接启动。
- 需要本机 USB 摄像头时，显式组合 `docker-compose.usb.yml`。
- `SOP_INITIAL_ADMIN_PASSWORD` 为空时非 demo 启动继续 fail-closed。
- `SOP_SECRET_KEY` 为空时兼容现有行为，为当前进程自动生成会话密钥并记录警告；重启后旧 JWT 会失效。README 必须明确生产环境需设置稳定密钥。

### 4.7 文件职责图

| 文件 | 动作 | 职责 |
|---|---|---|
| `backend/inference/mock_detector.py` | 新增 | 无权重、无网络依赖的显式 Mock 检测器 |
| `backend/inference/factory.py` | 修改 | 注册 `mock` 并执行安全门槛 |
| `backend/config.py` | 修改 | 增加视频循环和 demo 重播配置，归一化空签名密钥 |
| `backend/camera/capture.py` | 修改 | 本地视频 EOF 循环 |
| `backend/version.py` | 新增 | 后端版本单一来源 |
| `backend/main.py` | 修改 | FastAPI 版本、`/health` 版本字段和 demo SOP 自动重播 |
| `scripts/generate_demo_video.py` | 新增 | 生成无版权依赖的演示视频 |
| `Dockerfile` | 修改 | 生成演示视频并支持 `INFERENCE_BACKEND=mock` |
| `docker-compose.demo.yml` | 新增 | 独立离线演示编排 |
| `docker-compose.yml` | 修改 | 透传生产环境变量，不再固定映射 `/dev/video0` |
| `docker-compose.usb.yml` | 新增 | 可选 USB 摄像头设备映射 |
| `.env.example` | 新增 | 生产环境变量模板 |
| `.nvmrc` | 新增 | 固定 Node.js 24 LTS 版本 |
| `demo/sop_definitions/demo.yaml` | 新增 | 仅演示目录可见、可循环推进的 SOP |
| `demo/bindings.yaml` | 新增 | 演示摄像头与 SOP 默认绑定 |
| `.github/workflows/release.yml` | 修改 | 打包 Vite 实际输出的 `static/` 目录 |
| `README_zh.md` | 修改 | 中文首跑、反馈和接入入口 |
| `README.md` | 修改 | 英文首跑、反馈和接入入口 |
| `QUICKSTART_EN.md` | 修改 | 与 README 保持一致，消除旧命令漂移 |
| `CHANGELOG.md` | 修改 | `0.3.0` 发布说明 |
| `.github/ISSUE_TEMPLATE/*` | 新增 | 部署反馈和 Bug 反馈入口 |
| `.github/pull_request_template.md` | 新增 | Fork PR 验证清单 |
| `CONTRIBUTING.md` | 新增 | 本地验证、提交流程和脱敏要求 |
| `SECURITY.md` | 新增 | 安全漏洞私下报告和敏感信息规则 |
| `docs/fork-adaptation.md` | 新增 | Fork 后改造步骤 |
| `docs/integrations/dotnet-http-websocket.md` | 新增 | .NET 8 工业上位机接入示例 |
| `docs/third-party-notices.md` | 新增 | 模型、依赖和演示资产许可说明 |
| `docs/operations/adoption-metrics.md` | 新增 | 运营基线、指标定义和复查命令 |
| `tests/test_mock_detector.py` | 新增 | Mock 安全门槛和检测契约 |
| `tests/test_camera_file_loop.py` | 新增 | 文件视频循环回归 |
| `tests/test_demo_onboarding.py` | 新增 | 演示脚本、Compose、演示 SOP 和绑定契约 |
| `tests/test_quickstart_contract.py` | 新增 | 文档命令、环境变量和 Node 版本一致性 |
| `tests/test_version_contract.py` | 新增 | 版本号、CHANGELOG、`/health` 一致性 |
| `tests/test_community_contract.py` | 新增 | Issue 表单和贡献文档结构 |
| `tests/test_docs_contract.py` | 新增 | Fork 指南、.NET 接入、许可和指标文档契约 |
| `tests/test_container_config.py` | 修改 | 同步 Node.js 24.22.2 镜像基线 |

## 5. 实施任务

### Task 1: 增加显式 Mock 推理后端

**Files:**
- Create: `backend/inference/mock_detector.py`
- Modify: `backend/inference/factory.py`
- Create: `tests/test_mock_detector.py`

- [ ] **Step 1: 写失败测试**

```python
"""Explicit mock backend safety and behavior tests."""

from types import SimpleNamespace

import numpy as np
import pytest

from backend.inference.factory import create_detector


def _config(**overrides):
    values = {
        "inference_backend": "mock",
        "inference_provider": "CPUExecutionProvider",
        "inference_strict": False,
        "allow_mock_inference": True,
        "model_path": "/nonexistent/yolo26n.pt",
        "onnx_model_path": "",
        "confidence_threshold": 0.5,
        "inference_device": "",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_mock_backend_requires_non_strict_mode():
    with pytest.raises(RuntimeError, match="SOP_INFERENCE_STRICT"):
        create_detector(
            _config(
                inference_strict=True,
                allow_mock_inference=True,
            )
        )


def test_mock_backend_requires_allow_mock_opt_in():
    with pytest.raises(RuntimeError, match="SOP_ALLOW_MOCK_INFERENCE"):
        create_detector(
            _config(
                inference_strict=False,
                allow_mock_inference=False,
            )
        )


def test_mock_backend_detects_without_model_file():
    detector = create_detector(_config())
    detector.load_model()

    frame = np.zeros((120, 160, 3), dtype=np.uint8)
    result = detector.detect(frame)

    assert detector.is_mock is True
    assert detector.degradation_reason
    assert {item.class_name for item in result.detections} == {
        "person",
        "tool",
    }
    assert result.inference_time >= 0


def test_mock_backend_never_imports_ultralytics(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "ultralytics":
            raise AssertionError("mock backend must not import ultralytics")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    detector = create_detector(_config())
    detector.load_model()

    assert detector.is_mock is True
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
python3 -m pytest tests/test_mock_detector.py -q
```

Expected:

- 第一条错误为 `Unsupported inference backend: mock`，或模块尚不存在。

- [ ] **Step 3: 实现 Mock 检测器**

`backend/inference/mock_detector.py`:

```python
"""Explicit offline mock detector for demos and documentation checks."""

from __future__ import annotations

import time

import numpy as np

from backend.config import settings
from backend.inference.base import BaseDetector
from backend.inference.types import DetectionResult


class MockDetector(BaseDetector):
    """Deterministic detector that never imports a model runtime."""

    def __init__(self, config=None):
        self._config = config or settings
        self.confidence_threshold = float(
            getattr(self._config, "confidence_threshold", 0.5)
        )
        self.model_path = "mock"
        self._class_names = list(self.MOCK_CLASS_NAMES)
        self._is_mock = True
        self._degradation_reason = "explicit mock inference backend"

    def load_model(self, model_path: str | None = None) -> None:
        """Mock mode has no model to load."""

    @property
    def is_mock(self) -> bool:
        return True

    def detect(self, frame: np.ndarray) -> DetectionResult:
        started = time.time()
        detections = [
            item
            for item in self._mock_detect(frame)
            if item.confidence >= self.confidence_threshold
        ]
        finished = time.time()
        return DetectionResult(
            detections=detections,
            frame_time=finished,
            inference_time=max(finished - started, 0.0),
        )
```

`backend/inference/factory.py` 增加分支：

```python
    if backend == "mock":
        strict = bool(getattr(cfg, "inference_strict", True))
        allow_mock = bool(getattr(cfg, "allow_mock_inference", False))
        if strict:
            raise RuntimeError(
                "mock backend requires SOP_INFERENCE_STRICT=false"
            )
        if not allow_mock:
            raise RuntimeError(
                "mock backend requires SOP_ALLOW_MOCK_INFERENCE=true"
            )
        from backend.inference.mock_detector import MockDetector

        return MockDetector(config=cfg)
```

- [ ] **Step 4: 运行回归并提交**

Run:

```bash
python3 -m pytest \
  tests/test_mock_detector.py \
  tests/test_detector_factory.py \
  tests/test_detector.py \
  tests/test_inference_health.py -q
```

Expected: 全部通过。

```bash
git add backend/inference/mock_detector.py \
  backend/inference/factory.py \
  tests/test_mock_detector.py
git commit -m "feat: add explicit offline mock detector"
```

### Task 2: 支持本地演示视频循环

**Files:**
- Modify: `backend/config.py`
- Modify: `backend/camera/capture.py`
- Create: `tests/test_camera_file_loop.py`

- [ ] **Step 1: 写文件 EOF 循环测试**

```python
"""Local video file looping regression."""

import time

import cv2
import numpy as np

from backend.camera import capture as capture_module
from backend.camera.capture import CameraCapture
from backend.config import settings


def _write_video(path):
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"MJPG"),
        30.0,
        (32, 24),
    )
    assert writer.isOpened()
    for value in (10, 80, 150):
        frame = np.full((24, 32, 3), value, dtype=np.uint8)
        writer.write(frame)
    writer.release()


def test_file_source_defaults_to_no_loop():
    assert settings.camera_loop_file is False


def test_file_source_keeps_running_when_loop_enabled(
    tmp_path,
    monkeypatch,
):
    video = tmp_path / "loop.avi"
    _write_video(video)
    recorded_frames = []
    monkeypatch.setattr(settings, "camera_loop_file", True)
    monkeypatch.setattr(settings, "camera_fps", 30)
    monkeypatch.setattr(settings, "camera_start_timeout_seconds", 2.0)
    monkeypatch.setattr(settings, "camera_stop_wait_seconds", 2.0)
    monkeypatch.setattr(
        capture_module.metrics,
        "record_frame",
        lambda label: recorded_frames.append(label),
    )

    capture = CameraCapture(device=str(video))
    assert capture.start()
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and len(recorded_frames) <= 3:
        time.sleep(0.02)

    assert len(recorded_frames) > 3
    assert capture.is_running is True
    assert capture.get_frame() is not None
    assert capture.stop() is True


def test_corrupt_looping_source_stops_instead_of_spinning(
    tmp_path,
    monkeypatch,
):
    class BrokenCapture:
        def __init__(self, *args, **kwargs):
            self.released = False

        def isOpened(self):
            return True

        def set(self, *args, **kwargs):
            return True

        def read(self):
            return False, None

        def release(self):
            self.released = True

    monkeypatch.setattr(cv2, "VideoCapture", BrokenCapture)
    monkeypatch.setattr(settings, "camera_loop_file", True)
    monkeypatch.setattr(settings, "camera_fps", 100)
    monkeypatch.setattr(settings, "camera_stop_wait_seconds", 1.0)

    capture = CameraCapture(device=str(tmp_path / "broken.mp4"))
    assert capture.start()
    deadline = time.monotonic() + 2.5
    while time.monotonic() < deadline and capture.is_running:
        time.sleep(0.05)

    assert capture.is_running is False
    assert capture.stop() is True
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
python3 -m pytest tests/test_camera_file_loop.py -q
```

Expected: 失败，提示 `camera_loop_file` 不存在。

- [ ] **Step 3: 增加配置和文件复位逻辑**

`backend/config.py` 的 Camera 配置组增加：

```python
    camera_loop_file: bool = False
```

`backend/camera/capture.py` 增加辅助函数：

```python
MAX_FILE_REWINDS = 3


def rewind_file_capture(capture: cv2.VideoCapture) -> bool:
    """Rewind a local video source to frame zero."""
    return bool(capture.set(cv2.CAP_PROP_POS_FRAMES, 0))
```

在 `_capture_loop` 开头把计数初始化改为：

```python
        fail_count = 0
        file_rewinds = 0
        max_fails = max(
            settings.camera_read_failures_before_reconnect,
            1,
        )
```

并在成功读到帧后同时清零两个计数。把 `if not ret:` 分支改为：

```python
                if not ret:
                    if (
                        self.source.kind == "file"
                        and getattr(settings, "camera_loop_file", False)
                    ):
                        if (
                            file_rewinds < MAX_FILE_REWINDS
                            and rewind_file_capture(capture)
                        ):
                            file_rewinds += 1
                            time.sleep(max(interval, 0.01))
                            continue
                        logger.warning(
                            "Cannot rewind video source %s after %s attempts",
                            self.source.label,
                            file_rewinds,
                        )
                    fail_count += 1
                    if fail_count == max_fails:
```

保留原有失败计数、重连和退出逻辑。成功读帧后的复位代码为：

```python
                fail_count = 0
                file_rewinds = 0
                with self._lock:
                    self._frame = frame
```

- [ ] **Step 4: 运行相机回归并提交**

Run:

```bash
python3 -m pytest \
  tests/test_camera_file_loop.py \
  tests/test_camera_source.py \
  tests/test_camera_reconnect.py \
  tests/test_multi_camera.py -q
```

Expected: 全部通过。

```bash
git add backend/config.py backend/camera/capture.py \
  tests/test_camera_file_loop.py
git commit -m "feat: loop local video sources for demos"
```

### Task 3: 增加离线演示视频、演示 SOP 和 Compose

**Files:**
- Create: `scripts/generate_demo_video.py`
- Create: `demo/sop_definitions/demo.yaml`
- Create: `demo/bindings.yaml`
- Modify: `backend/config.py`
- Modify: `backend/main.py`
- Modify: `Dockerfile`
- Create: `docker-compose.demo.yml`
- Create: `tests/test_demo_onboarding.py`

- [ ] **Step 1: 写演示资源契约测试**

```python
"""Offline demo asset and Compose contract tests."""

import subprocess
import sys
from pathlib import Path

import cv2
import yaml

from backend.extractor.event import SopEvent
from backend.main import restart_demo_sop_if_complete
from backend.sop.schema import SopDefinition, SopStep, StepRule
from backend.sop.state_machine import StateMachineEngine, StepStatus


ROOT = Path(__file__).resolve().parent.parent


def test_demo_video_generator_creates_readable_video(tmp_path):
    output = tmp_path / "demo.mp4"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "generate_demo_video.py"),
            "--output",
            str(output),
            "--width",
            "160",
            "--height",
            "90",
            "--fps",
            "4",
            "--seconds",
            "1",
        ],
        check=True,
        cwd=ROOT,
    )

    capture = cv2.VideoCapture(str(output))
    assert capture.isOpened()
    frames = 0
    while True:
        ok, _ = capture.read()
        if not ok:
            break
        frames += 1
    capture.release()
    assert frames >= 3


def test_demo_compose_is_offline_and_isolated():
    compose = yaml.safe_load(
        (ROOT / "docker-compose.demo.yml").read_text(encoding="utf-8")
    )
    service = compose["services"]["sop-monitor"]
    environment = service["environment"]

    assert service["build"]["args"]["INFERENCE_BACKEND"] == "mock"
    assert "devices" not in service
    assert environment["SOP_DEMO_MODE"] == "true"
    assert environment["SOP_INFERENCE_BACKEND"] == "mock"
    assert environment["SOP_INFERENCE_STRICT"] == "false"
    assert environment["SOP_ALLOW_MOCK_INFERENCE"] == "true"
    assert environment["SOP_CAMERA_DEVICE"] == "/app/samples/demo.mp4"
    assert environment["SOP_CAMERA_LOOP_FILE"] == "true"
    assert environment["SOP_STRICT_ORDER"] == "true"
    assert environment["SOP_SOP_DIR"] == "/app/demo/sop_definitions"
    assert environment["SOP_BINDINGS_PATH"] == "/app/demo/bindings.yaml"
    assert environment["SOP_DEMO_REPEAT_SOP"] == "true"
    assert service["volumes"] == ["sop-demo-db:/app/data"]


def test_demo_sop_and_binding_match():
    sop = yaml.safe_load(
        (ROOT / "demo" / "sop_definitions" / "demo.yaml").read_text(
            encoding="utf-8"
        )
    )
    binding = yaml.safe_load(
        (ROOT / "demo" / "bindings.yaml").read_text(encoding="utf-8")
    )

    assert sop["sop_id"] == "demo"
    assert len(sop["steps"]) == 2
    assert [
        step["rule"]["confirm_frames"] for step in sop["steps"]
    ] == [6, 6]
    assert not (ROOT / "sop_definitions" / "demo.yaml").exists()
    assert binding == {
        "bindings": [
            {"camera_id": "default", "sop_id": "demo"},
        ]
    }


def test_demo_sop_progresses_one_step_at_a_time():
    payload = yaml.safe_load(
        (ROOT / "demo" / "sop_definitions" / "demo.yaml").read_text(
            encoding="utf-8"
        )
    )
    sop = SopDefinition.model_validate(payload)
    engine = StateMachineEngine(strict_order=True)
    engine.start_sop(sop, camera_id="default")
    events = [
        SopEvent(
            sop_id="demo",
            step_id="detect_person",
            step_name="检测操作员",
            status="detected",
        ),
        SopEvent(
            sop_id="demo",
            step_id="detect_tool",
            step_name="确认工具",
            status="detected",
        ),
    ]

    for _ in range(5):
        engine.process_frame("default", "demo", events)
    instance = engine.get_instance("demo", camera_id="default")
    assert instance.step_statuses["detect_person"] == StepStatus.ACTIVE
    assert instance.step_statuses["detect_tool"] == StepStatus.PENDING

    engine.process_frame("default", "demo", events)
    instance = engine.get_instance("demo", camera_id="default")
    assert instance.step_statuses["detect_person"] == StepStatus.COMPLETED
    assert instance.step_statuses["detect_tool"] == StepStatus.ACTIVE

    for _ in range(5):
        engine.process_frame("default", "demo", events)
    assert instance.is_complete is True


def test_demo_sop_restarts_only_after_explicit_opt_in():
    sop = SopDefinition(
        sop_id="demo",
        name="Demo",
        steps=[
            SopStep(
                step_id="s1",
                name="Step 1",
                order=0,
                rule=StepRule(
                    expected_objects=["person"],
                    confirm_frames=1,
                ),
            )
        ],
    )
    engine = StateMachineEngine()
    instance = engine.start_sop(sop, camera_id="default")
    instance.complete_step("s1")
    assert instance.is_complete is True
    completed_at = instance.completed_at
    assert completed_at is not None

    disabled = restart_demo_sop_if_complete(
        engine,
        {"demo": sop},
        "default",
        "demo",
        demo_mode=True,
        repeat_demo_sop=False,
        repeat_delay_seconds=0.0,
        now=completed_at + 10,
    )
    assert disabled is False
    assert engine.get_instance("demo", camera_id="default") is instance

    restarted = restart_demo_sop_if_complete(
        engine,
        {"demo": sop},
        "default",
        "demo",
        demo_mode=True,
        repeat_demo_sop=True,
        repeat_delay_seconds=0.0,
        now=completed_at + 10,
    )
    assert restarted is True
    assert engine.get_instance("demo", camera_id="default").is_complete is False
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
python3 -m pytest tests/test_demo_onboarding.py -q
```

Expected: 因演示脚本和 Compose 文件不存在而失败。

- [ ] **Step 3: 实现演示视频生成器**

`scripts/generate_demo_video.py`:

```python
"""Generate a deterministic synthetic SOP demo video."""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    parser.add_argument("--fps", type=int, default=12)
    parser.add_argument("--seconds", type=int, default=15)
    return parser.parse_args()


def generate_video(
    output_path: Path,
    width: int,
    height: int,
    fps: int,
    seconds: int,
) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(output_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        float(fps),
        (width, height),
    )
    if not writer.isOpened():
        raise RuntimeError(f"Cannot open video output: {output_path}")

    frame_count = max(fps * seconds, 1)
    try:
        for index in range(frame_count):
            frame = np.full((height, width, 3), 248, dtype=np.uint8)
            cv2.line(
                frame,
                (width // 8, height * 3 // 4),
                (width * 7 // 8, height * 3 // 4),
                (190, 198, 210),
                max(height // 90, 1),
            )
            progress = index / max(frame_count - 1, 1)
            item_width = max(width // 5, 24)
            item_height = max(height // 3, 24)
            x1 = int(width / 8 + progress * (width * 3 / 5))
            y1 = int(height * 0.28)
            x2 = min(x1 + item_width, width - 1)
            y2 = min(y1 + item_height, height - 1)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (48, 112, 188), -1)
            cv2.putText(
                frame,
                "AI SOP Monitor offline demo",
                (max(width // 30, 10), max(height // 8, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                max(min(width, height) / 520, 0.35),
                (42, 52, 68),
                1,
                cv2.LINE_AA,
            )
            writer.write(frame)
    finally:
        writer.release()
    return frame_count


def main() -> None:
    args = parse_args()
    frames = generate_video(
        Path(args.output),
        max(args.width, 32),
        max(args.height, 24),
        max(args.fps, 1),
        max(args.seconds, 1),
    )
    print(f"generated {frames} frames at {args.output}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: 增加演示 SOP 和默认绑定**

`demo/sop_definitions/demo.yaml`:

```yaml
sop_id: demo
name: 离线演示 SOP
version: "1.0"
description: 使用固定 Mock 检测结果演示 SOP 状态推进
max_total_duration: 600
steps:
  - step_id: detect_person
    name: 检测操作员
    description: 确认操作员已进入工位
    order: 0
    estimated_duration: 2
    timeout: 30
    rule:
      expected_objects: ["person"]
      min_confidence: 0.5
      required_count: 1
      confirm_frames: 6
  - step_id: detect_tool
    name: 确认工具
    description: 确认操作员使用工具
    order: 1
    estimated_duration: 4
    timeout: 30
    rule:
      expected_objects: ["tool"]
      min_confidence: 0.5
      required_count: 1
      confirm_frames: 6
```

`demo/bindings.yaml`:

```yaml
bindings:
  - camera_id: default
    sop_id: demo
```

`backend/config.py` 在 `demo_mode` 附近增加：

```python
    demo_repeat_sop: bool = False
    demo_repeat_delay_seconds: float = 3.0
```

`backend/main.py` 增加 `import time`，并在 `sync_sop_instances` 后增加：

```python
def restart_demo_sop_if_complete(
    state_machine,
    sops,
    camera_id: str,
    sop_id: str,
    *,
    demo_mode: bool,
    repeat_demo_sop: bool,
    repeat_delay_seconds: float = 3.0,
    now: float | None = None,
) -> bool:
    """Restart a completed demo SOP after a visible completion pause."""
    if not (demo_mode and repeat_demo_sop):
        return False
    instance = state_machine.get_instance(sop_id, camera_id=camera_id)
    if instance is None or not instance.is_complete:
        return False
    if instance.completed_at is None:
        return False
    current_time = time.time() if now is None else now
    if current_time - instance.completed_at < max(repeat_delay_seconds, 0.0):
        return False
    definition = sops.get(sop_id)
    if definition is None:
        return False
    state_machine.start_sop(definition, camera_id=camera_id)
    logger.info("Restarted demo SOP %s on camera %s", sop_id, camera_id)
    return True
```

在 `on_detection` 的 `for sop_id in sop_ids:` 循环中，事件处理和广播完成后调用：

```python
            restart_demo_sop_if_complete(
                state_machine,
                _sop_cache,
                camera_id,
                sop_id,
                demo_mode=settings.demo_mode,
                repeat_demo_sop=settings.demo_repeat_sop,
                repeat_delay_seconds=settings.demo_repeat_delay_seconds,
            )
```

该重播逻辑只在 `SOP_DEMO_MODE=true` 且 `SOP_DEMO_REPEAT_SOP=true` 时生效，生产默认不启用。

- [ ] **Step 5: 增加演示 Compose 并更新 Dockerfile**

`docker-compose.demo.yml`:

```yaml
services:
  sop-monitor:
    build:
      context: .
      args:
        INFERENCE_BACKEND: mock
    ports:
      - "8000:8000"
    volumes:
      - sop-demo-db:/app/data
    environment:
      SOP_DEMO_MODE: "true"
      SOP_CAMERA_ENABLED: "true"
      SOP_CAMERA_DEVICE: /app/samples/demo.mp4
      SOP_CAMERA_LOOP_FILE: "true"
      SOP_STRICT_ORDER: "true"
      SOP_DEMO_REPEAT_SOP: "true"
      SOP_SOP_DIR: /app/demo/sop_definitions
      SOP_INFERENCE_BACKEND: mock
      SOP_INFERENCE_STRICT: "false"
      SOP_ALLOW_MOCK_INFERENCE: "true"
      SOP_BINDINGS_PATH: /app/demo/bindings.yaml
      SOP_DATABASE_URL: sqlite:///./data/sop_monitor.db
      SOP_CONFIDENCE_THRESHOLD: "0.5"
      SOP_INFERENCE_INTERVAL: "0.5"
      SOP_DEFAULT_CONFIRM_FRAMES: "2"
    restart: "no"

volumes:
  sop-demo-db:
```

`Dockerfile` 在复制后端与 SOP 后增加：

```dockerfile
COPY scripts/generate_demo_video.py ./scripts/generate_demo_video.py
COPY demo/ ./demo/
RUN mkdir -p samples \
    && python3 ./scripts/generate_demo_video.py \
        --output ./samples/demo.mp4 \
        --width 640 --height 360 --fps 12 --seconds 15
```

生产默认 `ARG INFERENCE_BACKEND=torch` 保持不变。`INFERENCE_BACKEND=mock` 时不安装 torch、ultralytics、mediapipe 或 onnxruntime。

- [ ] **Step 6: 运行回归并提交**

Run:

```bash
python3 -m pytest \
  tests/test_mock_detector.py \
  tests/test_camera_file_loop.py \
  tests/test_demo_onboarding.py \
  tests/test_container_config.py -q
docker compose -f docker-compose.demo.yml config >/dev/null
```

Expected: pytest 全部通过，`docker compose config` 返回 0。

```bash
git add scripts/generate_demo_video.py \
  demo/sop_definitions/demo.yaml \
  demo/bindings.yaml \
  backend/config.py \
  backend/main.py \
  Dockerfile \
  docker-compose.demo.yml \
  tests/test_demo_onboarding.py
git commit -m "feat: add offline one-command demo"
```

### Task 4: 统一首次启动文档和环境变量

**Files:**
- Create: `.env.example`
- Create: `.nvmrc`
- Create: `docker-compose.usb.yml`
- Modify: `backend/config.py`
- Modify: `Dockerfile`
- Modify: `docker-compose.yml`
- Modify: `README_zh.md`
- Modify: `README.md`
- Modify: `QUICKSTART_EN.md`
- Modify: `tests/test_container_config.py`
- Create: `tests/test_quickstart_contract.py`

- [ ] **Step 1: 写文档与 Compose 契约测试**

```python
"""First-run documentation and environment contract tests."""

import os
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent.parent
ENTRY_DOCS = ("README.md", "README_zh.md", "QUICKSTART_EN.md")


def test_all_entry_docs_use_the_same_demo_and_production_commands():
    for name in ENTRY_DOCS:
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "docker compose -f docker-compose.demo.yml up --build" in text
        assert "admin / admin123" in text
        assert "cp .env.example .env" in text
        assert "docker compose up --build" in text
        assert "SOP_INITIAL_ADMIN_PASSWORD" in text
        assert "SOP_SECRET_KEY" in text


def test_production_compose_passes_required_secrets_from_environment():
    compose = yaml.safe_load(
        (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    )
    service = compose["services"]["sop-monitor"]
    environment = service["environment"]

    assert "devices" not in service
    assert environment["SOP_INITIAL_ADMIN_PASSWORD"] == (
        "${SOP_INITIAL_ADMIN_PASSWORD:-}"
    )
    assert environment["SOP_SECRET_KEY"] == "${SOP_SECRET_KEY:-}"
    assert environment["SOP_CAMERA_ENABLED"] == (
        "${SOP_CAMERA_ENABLED:-true}"
    )
    assert "admin123" not in str(environment)


def test_env_example_contains_no_secret_value():
    values = {}
    for raw_line in (ROOT / ".env.example").read_text(
        encoding="utf-8"
    ).splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        values[key] = value

    assert values["SOP_INITIAL_ADMIN_PASSWORD"] == ""
    assert values["SOP_SECRET_KEY"] == ""
    assert "admin123" not in str(values)
    assert values["SOP_CAMERA_DEVICE"] == "0"


def test_node_version_is_consistent():
    nvmrc = (ROOT / ".nvmrc").read_text(encoding="utf-8").strip()
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    container_tests = (
        ROOT / "tests" / "test_container_config.py"
    ).read_text(encoding="utf-8")

    assert nvmrc == "24.22.2"
    assert "FROM node:24.22.2-slim AS frontend-build" in dockerfile
    assert "FROM node:24.22.2-slim AS frontend-build" in container_tests


def test_usb_camera_device_mapping_is_an_optional_override():
    override = yaml.safe_load(
        (ROOT / "docker-compose.usb.yml").read_text(encoding="utf-8")
    )

    assert override["services"]["sop-monitor"]["devices"] == [
        "/dev/video0:/dev/video0"
    ]


def test_readmes_document_secret_and_usb_overrides():
    for name in ("README.md", "README_zh.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "docker-compose.usb.yml" in text
        assert "SOP_BINDINGS_PATH" in text


def test_blank_secret_key_env_is_never_used_as_a_signing_key():
    env = os.environ.copy()
    env["SOP_SECRET_KEY"] = ""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from backend.config import settings; "
                "assert settings.secret_key; "
                "assert settings.secret_key != "
                "'sop-monitor-secret-key-change-in-production'"
            ),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
python3 -m pytest tests/test_quickstart_contract.py -q
```

Expected: 因 `.env.example`、`.nvmrc` 和文档命令缺失而失败。

- [ ] **Step 3: 增加环境模板并透传生产变量**

`.env.example`:

```dotenv
# 复制为 .env 后填写。首次生产启动必须设置管理员初始密码。
SOP_INITIAL_ADMIN_PASSWORD=

# 稳定的 JWT 签名密钥，可用 openssl rand -hex 32 生成。
# 留空仅用于临时调试；进程重启会换新密钥并让旧 JWT 失效。
SOP_SECRET_KEY=

# 以下为可选运行时覆盖项。
SOP_CAMERA_ENABLED=true
SOP_CAMERA_DEVICE=0
SOP_DATABASE_URL=sqlite:///./data/sop_monitor.db
```

`.nvmrc`:

```text
24.22.2
```

`Dockerfile` 的前端构建阶段改为：

```dockerfile
FROM node:24.22.2-slim AS frontend-build
```

同步更新 `tests/test_container_config.py` 中的旧断言：

```python
    assert "FROM node:24.22.2-slim AS frontend-build" in dockerfile
```

`backend/config.py` 把空白环境变量视为“未设置”并自动生成会话密钥。删除不再使用的
`import os`，并将文件末尾逻辑改为：

```python
_DEFAULT_SECRET = "sop-monitor-secret-key-change-in-production"
if not settings.secret_key or settings.secret_key == _DEFAULT_SECRET:
    settings.secret_key = secrets.token_hex(32)
    logger.warning(
        "JWT secret_key auto-generated for this session. "
        "Set SOP_SECRET_KEY env var for persistent deployments."
    )
```

`docker-compose.yml` 的 `environment` 改为：

```yaml
    environment:
      SOP_CAMERA_ENABLED: "${SOP_CAMERA_ENABLED:-true}"
      SOP_CAMERA_DEVICE: "${SOP_CAMERA_DEVICE:-0}"
      SOP_MODEL_PATH: "${SOP_MODEL_PATH:-yolo26n.pt}"
      SOP_DATABASE_URL: "${SOP_DATABASE_URL:-sqlite:///./data/sop_monitor.db}"
      SOP_CONFIDENCE_THRESHOLD: "${SOP_CONFIDENCE_THRESHOLD:-0.5}"
      SOP_INFERENCE_INTERVAL: "${SOP_INFERENCE_INTERVAL:-0.5}"
      SOP_DEFAULT_CONFIRM_FRAMES: "${SOP_DEFAULT_CONFIRM_FRAMES:-3}"
      SOP_INITIAL_ADMIN_PASSWORD: "${SOP_INITIAL_ADMIN_PASSWORD:-}"
      SOP_SECRET_KEY: "${SOP_SECRET_KEY:-}"
```

从基础 Compose 删除 `/dev/video0` 的 `devices` 映射，保留数据卷和
`restart: unless-stopped`。创建可选的 `docker-compose.usb.yml`：

```yaml
services:
  sop-monitor:
    devices:
      - /dev/video0:/dev/video0
```

RTSP、HTTP、本地视频和无摄像头部署使用基础 Compose；本机 USB 摄像头使用：

```bash
docker compose -f docker-compose.yml -f docker-compose.usb.yml up --build
```

- [ ] **Step 4: 更新中文 README 首跑路径**

将 `README_zh.md` 的 `## 快速开始` 开头替换为：

````markdown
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
````

原依赖安装和 `run_spa.sh` / `run_dev.sh` 内容放在方式三下，Node.js 命令改为：

```bash
source ~/.nvm/nvm.sh && nvm use
cd frontend && npm ci
```

- [ ] **Step 5: 同步英文 README 和 QUICKSTART_EN.md**

`README.md` 的 `## Quick Start` 开头替换为：

````markdown
## Quick Start

### Option 1: 3-minute offline demo

No camera, GPU, or model download is required after the image is built:

```bash
docker compose -f docker-compose.demo.yml up --build
```

Open `http://localhost:8000` and sign in with `admin / admin123`. The first
login forces a password change. The demo includes a synthetic looping video,
mock inference, the dashboard, and a demo SOP that restarts 3 seconds after
completion; `/health` reports `degraded/mock`. The demo binding lives inside
the image and resets when the container is recreated; mount your own
`SOP_BINDINGS_PATH` for persistent changes.

Reset the demo state with:

```bash
docker compose -f docker-compose.demo.yml down -v
```

### Option 2: Docker production or pilot deployment

```bash
cp .env.example .env
# Set SOP_INITIAL_ADMIN_PASSWORD and SOP_SECRET_KEY in .env
docker compose up --build
```

Production startup fails closed when the initial administrator password is
missing; it never falls back to demo credentials.

When `SOP_SECRET_KEY` is blank, the process generates an ephemeral signing key,
so issued JWTs become invalid after restart. Set a stable random value in
production.

RTSP, HTTP, and local-file deployments do not need `/dev/video0`. For a host USB
camera, run:

```bash
docker compose -f docker-compose.yml -f docker-compose.usb.yml up --build
```

### Option 3: Local SPA or development mode
````

`QUICKSTART_EN.md` 改为以下精简内容，删除旧的 `npm install` 和重复默认密码说明：

````markdown
# Quick Start Guide (English)

## 1. Offline Demo

```bash
docker compose -f docker-compose.demo.yml up --build
```

Open `http://localhost:8000` and sign in with `admin / admin123`. The first
login forces a password change. No camera or GPU is required.
The demo SOP restarts after completion, and its image-local binding resets when
the container is recreated.

Reset:

```bash
docker compose -f docker-compose.demo.yml down -v
```

## 2. Production or Pilot Docker Deployment

```bash
cp .env.example .env
# Set SOP_INITIAL_ADMIN_PASSWORD and SOP_SECRET_KEY
docker compose up --build
```

Production startup requires the initial administrator password and keeps
strict inference enabled by default.
Set `SOP_SECRET_KEY` to a stable random value; a blank value is generated per
process and invalidates JWTs on restart.

## 3. Local Development

```bash
source ~/.nvm/nvm.sh && nvm use
python3 -m pip install -r requirements.txt
cd frontend && npm ci && cd ..
./scripts/run_spa.sh
```

## Documentation

- [Full English Documentation](README.md)
- [中文文档](README_zh.md)
- [Deployment feedback](https://github.com/MacTian/AI-SOP/issues/new/choose)
````

- [ ] **Step 6: 运行契约测试并提交**

Run:

```bash
python3 -m pytest \
  tests/test_quickstart_contract.py \
  tests/test_auth_bootstrap.py \
  tests/test_container_config.py -q
```

Expected: 全部通过。

```bash
git add .env.example .nvmrc backend/config.py Dockerfile \
  docker-compose.yml docker-compose.usb.yml \
  README.md README_zh.md QUICKSTART_EN.md \
  tests/test_container_config.py \
  tests/test_quickstart_contract.py
git commit -m "docs: unify quick start and environment setup"
```

### Task 5: 统一版本并准备 0.3.0 发布

**Files:**
- Create: `backend/version.py`
- Modify: `backend/main.py`
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`
- Modify: `CHANGELOG.md`
- Modify: `.github/workflows/release.yml`
- Create: `tests/test_version_contract.py`

- [ ] **Step 1: 写版本一致性测试**

```python
"""Version, changelog, and health contract tests."""

import json
from pathlib import Path

from backend.version import __version__


ROOT = Path(__file__).resolve().parent.parent


def test_version_is_consistent_across_runtime_and_frontend():
    package = json.loads(
        (ROOT / "frontend" / "package.json").read_text(encoding="utf-8")
    )
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    assert __version__ == "0.3.0"
    assert package["version"] == __version__
    assert f"## {__version__}" in changelog


def test_health_reports_runtime_version(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["version"] == __version__


def test_release_workflow_archives_vite_static_output():
    workflow = (
        ROOT / ".github" / "workflows" / "release.yml"
    ).read_text(encoding="utf-8")

    assert "-C static ." in workflow
    assert "frontend-static.tar.gz" in workflow
    assert "frontend/dist" not in workflow
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
python3 -m pytest tests/test_version_contract.py -q
```

Expected: `backend.version` 不存在。

- [ ] **Step 3: 增加后端版本单一来源并更新 FastAPI**

`backend/version.py`:

```python
"""Single source of truth for the backend runtime version."""

__version__ = "0.3.0"
```

`backend/main.py` 增加：

```python
from backend.version import __version__
```

将 FastAPI 构造改为：

```python
app = FastAPI(
    title=settings.app_name,
    description="AI-powered SOP compliance monitoring system",
    version=__version__,
    lifespan=lifespan,
)
```

根路由的 API fallback 改为：

```python
    return {
        "name": settings.app_name,
        "version": __version__,
        "status": "running",
    }
```

`/health` 返回字典增加：

```python
    return {
        "version": __version__,
        "status": inference_health["status"],
        "camera": camera_count > 0,
```

保留其余字段不变。

- [ ] **Step 4: 同步前端版本并更新 CHANGELOG**

Run:

```bash
cd frontend
npm version 0.3.0 --no-git-tag-version
cd ..
```

在 `CHANGELOG.md` 中把现有 `## Unreleased` 改为 `## 0.3.0 - 2026-12-16`，并在对应分类下增加：

```markdown
### Added

- Add an explicit offline `mock` inference backend, looping local-video demo,
  synthetic demo asset, pre-bound demo SOP, and standalone
  `docker-compose.demo.yml` that requires no camera, GPU, or model download.
- Add a production `.env.example`, deployment feedback forms, fork adaptation
  guide, .NET 8 HTTP/WebSocket integration guide, third-party license notices,
  and an adoption metrics review baseline.

### Changed

- Pass `SOP_INITIAL_ADMIN_PASSWORD` and `SOP_SECRET_KEY` from the host
  environment into the production Compose service instead of requiring a
  manual override file; keep startup fail-closed for a missing initial
  administrator password and document the per-process secret fallback.
- Archive Vite's actual `static/` output in tagged releases instead of the
  nonexistent `frontend/dist/` path.
- Expose the runtime version from a single backend source in `/health` and keep
  frontend and backend package versions synchronized.
```

更新 `.github/workflows/release.yml`：

```yaml
      - name: Create release assets
        run: |
          git archive \
            --format=tar.gz \
            --prefix="ai-sop-${GITHUB_REF_NAME}/" \
            -o "ai-sop-${GITHUB_REF_NAME}-source.tar.gz" \
            HEAD
          tar -czf "ai-sop-${GITHUB_REF_NAME}-frontend-static.tar.gz" \
            -C static .
```

并把 `gh release create` 的前端资产名同步为：

```yaml
            "ai-sop-${GITHUB_REF_NAME}-frontend-static.tar.gz" \
```

- [ ] **Step 5: 运行版本回归并提交**

Run:

```bash
python3 -m pytest \
  tests/test_version_contract.py \
  tests/test_api.py \
  tests/test_postgres_smoke.py -q
cd frontend && npm run build
```

Expected: 测试和前端构建全部通过。

```bash
git add backend/version.py backend/main.py \
  frontend/package.json frontend/package-lock.json \
  CHANGELOG.md .github/workflows/release.yml \
  tests/test_version_contract.py
git commit -m "chore: prepare 0.3.0 operations release"
```

- [ ] **Step 6: 合并后发布 tag 并验证 GitHub Release**

在主分支完成全部任务并通过 CI 后执行：

```bash
git tag -a v0.3.0 -m "AI-SOP v0.3.0"
git push origin v0.3.0
gh run list --workflow release.yml --limit 1
gh release view v0.3.0 --json url,assets
```

Expected:

- Release workflow 成功。
- Release 包含 `ai-sop-v0.3.0-source.tar.gz` 和
  `ai-sop-v0.3.0-frontend-static.tar.gz` 两个资产。

### Task 6: 建立部署反馈与贡献闭环

**Files:**
- Create: `.github/ISSUE_TEMPLATE/config.yml`
- Create: `.github/ISSUE_TEMPLATE/deployment-feedback.yml`
- Create: `.github/ISSUE_TEMPLATE/bug-report.yml`
- Create: `.github/pull_request_template.md`
- Create: `CONTRIBUTING.md`
- Create: `SECURITY.md`
- Modify: `README_zh.md`
- Modify: `README.md`
- Create: `tests/test_community_contract.py`

- [ ] **Step 1: 写社区入口契约测试**

```python
"""Contributor and issue template contract tests."""

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent.parent


def test_required_community_files_exist():
    required = (
        ".github/ISSUE_TEMPLATE/config.yml",
        ".github/ISSUE_TEMPLATE/deployment-feedback.yml",
        ".github/ISSUE_TEMPLATE/bug-report.yml",
        ".github/pull_request_template.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
    )
    for name in required:
        assert (ROOT / name).is_file(), name


def test_deployment_feedback_captures_environment_and_health():
    form = yaml.safe_load(
        (ROOT / ".github" / "ISSUE_TEMPLATE" / "deployment-feedback.yml")
        .read_text(encoding="utf-8")
    )
    field_ids = {
        field.get("id")
        for field in form["body"]
        if field.get("id")
    }

    assert form["name"] == "部署反馈"
    assert {
        "deployment",
        "hardware",
        "inference",
        "steps",
        "health",
        "logs",
    } <= field_ids
    serialized = str(form)
    assert "密码" in serialized
    assert "Token" in serialized


def test_contribution_docs_include_verification_and_private_security_path():
    contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")

    assert "python3 -m pytest -q" in contributing
    assert "npm run build" in contributing
    assert "Security Advisories" in security
    assert "公开 Issue" in security


def test_readme_links_feedback_and_contributing():
    for name in ("README.md", "README_zh.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "CONTRIBUTING.md" in text
        assert "deployment-feedback.yml" in text
        assert "SECURITY.md" in text
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
python3 -m pytest tests/test_community_contract.py -q
```

Expected: 因模板和贡献文档不存在而失败。

- [ ] **Step 3: 增加 Issue 模板与 PR 模板**

`.github/ISSUE_TEMPLATE/config.yml`:

```yaml
blank_issues_enabled: true
contact_links:
  - name: 3 分钟离线演示
    url: https://github.com/MacTian/AI-SOP/blob/main/README_zh.md
    about: 首次启动前先确认演示模式和快速开始步骤
  - name: 部署与边缘推理文档
    url: https://github.com/MacTian/AI-SOP/tree/main/docs/deployment
    about: 查看 PostgreSQL、边缘推理和管理员恢复说明
```

`.github/ISSUE_TEMPLATE/deployment-feedback.yml`:

```yaml
name: 部署反馈
description: 报告 Docker、本地、工业现场或 Fork 后的运行结果
title: "[部署] "
body:
  - type: markdown
    attributes:
      value: |
        提交前请删除密码、Token、Cookie、内网地址和敏感画面。
        如果使用 AI-SOP 源码二次修改，请说明 Fork 版本或提交号。

  - type: dropdown
    id: deployment
    attributes:
      label: 部署方式
      options:
        - Docker 离线演示
        - Docker 本地或工位试点
        - 本地 Python + SPA
        - 本地开发模式
        - Fork 后二次开发
    validations:
      required: true

  - type: input
    id: hardware
    attributes:
      label: 硬件与系统
      description: CPU/GPU/NPU、内存、操作系统和摄像头类型
      placeholder: Ubuntu 24.04, CPU only, RTSP camera
    validations:
      required: true

  - type: dropdown
    id: inference
    attributes:
      label: 推理后端
      options:
        - torch
        - onnx
        - rknn
        - tensorrt
        - mock
        - 未启动或不确定
    validations:
      required: true

  - type: textarea
    id: steps
    attributes:
      label: 复现步骤
      description: 从干净环境开始的命令和操作
      placeholder: |
        git switch --detach v0.3.0
        cp .env.example .env
        docker compose up --build
    validations:
      required: true

  - type: textarea
    id: health
    attributes:
      label: /health 输出
      description: 删除敏感字段后粘贴脱敏 JSON
      render: text
    validations:
      required: true

  - type: textarea
    id: logs
    attributes:
      label: 相关日志或截图
      description: 只粘贴与问题相关的脱敏日志
      render: shell
    validations:
      required: false

  - type: textarea
    id: adaptation
    attributes:
      label: Fork 改动摘要
      description: 仅 Fork 或二次开发时填写
      render: text
    validations:
      required: false
```

`.github/ISSUE_TEMPLATE/bug-report.yml`:

```yaml
name: Bug 报告
description: 报告可复现的功能、API、前端或部署问题
title: "[Bug] "
body:
  - type: markdown
    attributes:
      value: |
        不要粘贴密码、Token、Cookie、内网地址或含敏感信息的截图。

  - type: input
    id: summary
    attributes:
      label: 问题摘要
      placeholder: 一句话描述预期和实际结果
    validations:
      required: true

  - type: textarea
    id: steps
    attributes:
      label: 复现步骤
      placeholder: |
        1. 启动方式
        2. 摄像头或视频源
        3. SOP 和规则
        4. 触发操作
    validations:
      required: true

  - type: textarea
    id: expected
    attributes:
      label: 预期结果
    validations:
      required: true

  - type: textarea
    id: actual
    attributes:
      label: 实际结果
    validations:
      required: true

  - type: textarea
    id: environment
    attributes:
      label: 环境与版本
      description: 版本号、操作系统、Python/Node/浏览器和推理后端
    validations:
      required: true

  - type: textarea
    id: logs
    attributes:
      label: 脱敏日志
      render: shell
    validations:
      required: false
```

`.github/pull_request_template.md`:

```markdown
## 变更内容

说明改了什么以及为什么需要这项变更。

## 验证

- [ ] `python3 -m pytest -q` 通过
- [ ] `cd frontend && npm ci && npm run build` 通过
- [ ] 涉及 Compose 时，`docker compose config` 通过
- [ ] 涉及容器行为时，已执行对应演示或部署冒烟验证
- [ ] 已更新 README、CHANGELOG 或部署文档
- [ ] 未提交密码、Token、Cookie、私有内网地址或敏感截图

## 兼容性与风险

说明配置、API、数据迁移或演示默认值是否发生变化。
```

- [ ] **Step 4: 增加贡献指南和安全策略**

`CONTRIBUTING.md`:

````markdown
# 贡献指南

感谢提交 Bug、部署反馈、SOP 示例、文档修正和 Pull Request。

## 开发前

1. Fork 仓库并从 `main` 创建分支。
2. 按 `README_zh.md` 的离线演示或本地开发模式启动。
3. 不要提交 `.env`、数据库、模型权重、截图中的敏感内容或设备凭据。

## 验证命令

```bash
python3 -m pytest -q
cd frontend && npm ci && npm run build
```

涉及 Docker 时再运行：

```bash
docker compose config >/dev/null
docker compose -f docker-compose.demo.yml config >/dev/null
```

## 提交要求

- 每个 PR 只解决一个清晰问题。
- 修复 Bug 时补充最小回归测试。
- 修改配置、API、部署或演示行为时同步更新中英文 README 和 CHANGELOG。
- 工业集成示例必须注明“非安全联锁”，不得承诺未经现场验证的安全等级。

## 部署反馈

如果 Fork 后用于摄像头、PLC、MES、Webhook、MQTT 或边缘硬件，请通过
`部署反馈` 模板提交匿名化结果和 `/health` 输出。成功案例和失败案例都欢迎。

安全问题不要公开提交 Issue，请阅读 `SECURITY.md`。
````

`SECURITY.md`:

```markdown
# 安全策略

## 支持范围

安全修复默认面向最新正式 Release。旧版本或自行修改的分支需要自行回移修复。

## 报告安全问题

请通过 GitHub Security Advisories 私下报告：

https://github.com/MacTian/AI-SOP/security/advisories/new

不要在公开 Issue 中发布密码、Token、Cookie、利用细节、内网地址或生产画面。

报告内容应包含：

- 影响版本和部署方式
- 复现条件
- 最小脱敏证据
- 可能影响范围
- 建议的修复方向

## 不要提交的内容

- 真实管理员密码、`SOP_SECRET_KEY`、JWT 或设备 ACK Token
- 真实 PLC/MES 地址、凭据和网络拓扑
- 含人员面部、产线或客户信息的未授权截图和视频
- 来源不明的模型权重和数据集

## 安全边界

MQTT、Webhook 和 OPC UA/Modbus 桥接不是安全级联锁。涉及执行机构、人员安全
或质量放行时，必须由现场风险评估和独立安全回路覆盖。
```

- [ ] **Step 5: 更新 README 贡献入口**

在 `README_zh.md` 的 `## 参与贡献` 下增加：

```markdown
提交代码前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。

- [提交部署反馈](https://github.com/MacTian/AI-SOP/issues/new?template=deployment-feedback.yml)
- [报告 Bug](https://github.com/MacTian/AI-SOP/issues/new?template=bug-report.yml)
- [私下报告安全问题](SECURITY.md)
```

在 `README.md` 的 `## Contributing` 下增加：

```markdown
Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

- [Share a deployment report](https://github.com/MacTian/AI-SOP/issues/new?template=deployment-feedback.yml)
- [Report a bug](https://github.com/MacTian/AI-SOP/issues/new?template=bug-report.yml)
- [Report a security issue privately](SECURITY.md)
```

- [ ] **Step 6: 运行契约测试并提交**

Run:

```bash
python3 -m pytest tests/test_community_contract.py -q
```

Expected: 全部通过。

```bash
git add .github/ISSUE_TEMPLATE \
  .github/pull_request_template.md \
  CONTRIBUTING.md SECURITY.md \
  README.md README_zh.md \
  tests/test_community_contract.py
git commit -m "docs: add deployment feedback and contribution funnel"
```

### Task 7: 增加 Fork 改造、工业接入和许可说明

**Files:**
- Create: `docs/fork-adaptation.md`
- Create: `docs/integrations/dotnet-http-websocket.md`
- Create: `docs/third-party-notices.md`
- Modify: `README_zh.md`
- Modify: `README.md`
- Create: `tests/test_docs_contract.py`

- [ ] **Step 1: 写文档链接与接口契约测试**

```python
"""Fork, integration, and license documentation contract tests."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_required_operational_docs_exist():
    for name in (
        "docs/fork-adaptation.md",
        "docs/integrations/dotnet-http-websocket.md",
        "docs/third-party-notices.md",
    ):
        assert (ROOT / name).is_file(), name


def test_readmes_link_operational_docs():
    for name in ("README.md", "README_zh.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "docs/fork-adaptation.md" in text
        assert "docs/integrations/dotnet-http-websocket.md" in text
        assert "docs/third-party-notices.md" in text


def test_dotnet_guide_matches_backend_contracts():
    text = (
        ROOT / "docs" / "integrations" / "dotnet-http-websocket.md"
    ).read_text(encoding="utf-8")

    required = (
        "/api/auth/login",
        "/api/auth/media-ticket",
        "/api/integrations/acks",
        "/ws?ticket=",
        "X-AI-SOP-Ack-Token",
        "ClientWebSocket",
    )
    for value in required:
        assert value in text


def test_license_notice_covers_models_and_demo_assets():
    text = (ROOT / "docs" / "third-party-notices.md").read_text(
        encoding="utf-8"
    )

    for value in (
        "MIT",
        "Ultralytics",
        "hand_landmarker.task",
        "lstm_step_classifier.pt",
        "demo.mp4",
    ):
        assert value in text
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
python3 -m pytest tests/test_docs_contract.py -q
```

Expected: 因三份文档不存在而失败。

- [ ] **Step 3: 编写 Fork 改造指南**

`docs/fork-adaptation.md`:

````markdown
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
````

- [ ] **Step 4: 编写 .NET 8 接入示例**

`docs/integrations/dotnet-http-websocket.md`:

````markdown
# .NET 8 / C# 接入示例

该示例适合 WPF、WinForms 或 .NET 8 控制台服务，通过 REST 登录、短期媒体票据和
WebSocket 接收 SOP 事件。示例只演示应用集成，不是安全联锁协议。

## 前置条件

- AI-SOP 已使用 Python 3.10+ 或 Docker 启动。
- 管理员已经完成首次强制改密。
- 环境变量 `AI_SOP_PASSWORD` 使用改密后的真实密码，不要写入代码和日志。

## 最小控制台示例

创建 `AiSopClient.csproj`：

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net8.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
  </PropertyGroup>
</Project>
```

`Program.cs`：

```csharp
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Net.WebSockets;
using System.Text;
using System.Text.Json;

var baseUrl = (args.Length > 0 ? args[0] : "http://localhost:8000").TrimEnd('/');
var username = Environment.GetEnvironmentVariable("AI_SOP_USERNAME") ?? "admin";
var password = Environment.GetEnvironmentVariable("AI_SOP_PASSWORD")
    ?? throw new InvalidOperationException("Set AI_SOP_PASSWORD");

using var http = new HttpClient();

using var loginBody = new FormUrlEncodedContent(
    new Dictionary<string, string>
    {
        ["username"] = username,
        ["password"] = password,
    }
);
using var loginResponse = await http.PostAsync(
    $"{baseUrl}/api/auth/login",
    loginBody
);
loginResponse.EnsureSuccessStatusCode();
using var loginJson = JsonDocument.Parse(
    await loginResponse.Content.ReadAsStringAsync()
);
var token = loginJson.RootElement
    .GetProperty("access_token")
    .GetString()
    ?? throw new InvalidOperationException("Missing access token");
if (loginJson.RootElement.GetProperty("must_change_password").GetBoolean())
{
    throw new InvalidOperationException(
        "Complete the forced password change before starting the integration."
    );
}

http.DefaultRequestHeaders.Authorization =
    new AuthenticationHeaderValue("Bearer", token);

using var ticketResponse = await http.PostAsJsonAsync(
    $"{baseUrl}/api/auth/media-ticket",
    new { scope = "websocket", resource = "ws" }
);
ticketResponse.EnsureSuccessStatusCode();
using var ticketJson = JsonDocument.Parse(
    await ticketResponse.Content.ReadAsStringAsync()
);
var ticket = ticketJson.RootElement.GetProperty("ticket").GetString()
    ?? throw new InvalidOperationException("Missing websocket ticket");

var websocketBase = baseUrl.StartsWith("https://", StringComparison.Ordinal)
    ? "wss://" + baseUrl["https://".Length..]
    : "ws://" + baseUrl["http://".Length..];
var websocketUri = new Uri(
    $"{websocketBase}/ws?ticket={Uri.EscapeDataString(ticket)}"
);

using var socket = new ClientWebSocket();
await socket.ConnectAsync(websocketUri, CancellationToken.None);

var buffer = new byte[16 * 1024];
using var messageBuffer = new MemoryStream();

while (socket.State == WebSocketState.Open)
{
    var received = await socket.ReceiveAsync(
        buffer,
        CancellationToken.None
    );
    if (received.MessageType == WebSocketMessageType.Close)
    {
        break;
    }

    messageBuffer.Write(buffer, 0, received.Count);
    if (!received.EndOfMessage)
    {
        continue;
    }

    var message = Encoding.UTF8.GetString(messageBuffer.ToArray());
    messageBuffer.SetLength(0);
    messageBuffer.Position = 0;
    using var eventJson = JsonDocument.Parse(message);
    var eventType = eventJson.RootElement
        .GetProperty("type")
        .GetString();

    if (eventType == "heartbeat")
    {
        Console.WriteLine("heartbeat");
        continue;
    }

    Console.WriteLine(message);
    if (
        eventJson.RootElement.TryGetProperty("payload", out var payload)
        && payload.TryGetProperty("event_id", out var eventId)
        && eventId.ValueKind == JsonValueKind.String
    )
    {
        using var ackResponse = await http.PostAsJsonAsync(
            $"{baseUrl}/api/integrations/acks",
            new
            {
                event_id = eventId.GetString(),
                sink = "dotnet-sample",
                status = "acked",
                detail = new { station = "OP-01" },
            }
        );
        Console.WriteLine(
            $"ACK {(int)ackResponse.StatusCode}: " +
            await ackResponse.Content.ReadAsStringAsync()
        );
    }
}
```

运行：

```bash
export AI_SOP_USERNAME=admin
export AI_SOP_PASSWORD='your-changed-password'
dotnet run -- http://localhost:8000
```

## 接口说明

- `POST /api/auth/login` 接收 `application/x-www-form-urlencoded`，字段为
  `username` 和 `password`。
- `POST /api/auth/media-ticket` 申请 `scope=websocket`、`resource=ws` 的短期
  一次性票据。票据放在 `/ws?ticket=` 查询参数中，不把长期 JWT 放进 URL。
- WebSocket 消息格式为
  `{"type":"...","payload":{},"timestamp":"..."}`。心跳类型为 `heartbeat`。
- `POST /api/integrations/acks` 使用 Bearer JWT，或使用
  `X-AI-SOP-Ack-Token` 设备 token。生产集成优先给设备单独 token，并按
  `event_id` 幂等处理重试。
- `POST /api/training/yolo/use` 等管理接口需要 admin/operator 权限，不要在
  现场终端保存管理员长期凭据。

## 安全边界

REST、WebSocket、Webhook 和 ACK 只反映软件识别结果，不构成安全联锁。机械动作
和人员保护必须由独立安全系统承担。
````

- [ ] **Step 5: 编写第三方许可说明**

`docs/third-party-notices.md`:

```markdown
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
| 演示视频 | 构建时由 `scripts/generate_demo_video.py` 生成 | 合成资产 | 无第三方视频素材；修改生成脚本时保持来源可追溯 |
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
```

- [ ] **Step 6: 更新 README 文档入口**

在 `README_zh.md` 的贡献或部署区域增加：

```markdown
- [Fork 改造指南](docs/fork-adaptation.md)
- [.NET 8 / C# HTTP 与 WebSocket 接入](docs/integrations/dotnet-http-websocket.md)
- [第三方组件与模型许可说明](docs/third-party-notices.md)
```

在 `README.md` 对应区域增加：

```markdown
- [Fork adaptation guide](docs/fork-adaptation.md)
- [.NET 8 / C# HTTP and WebSocket integration](docs/integrations/dotnet-http-websocket.md)
- [Third-party components and model notices](docs/third-party-notices.md)
```

- [ ] **Step 7: 运行文档契约测试并提交**

Run:

```bash
python3 -m pytest tests/test_docs_contract.py -q
```

Expected: 全部通过。

```bash
git add docs/fork-adaptation.md \
  docs/integrations/dotnet-http-websocket.md \
  docs/third-party-notices.md \
  README.md README_zh.md \
  tests/test_docs_contract.py
git commit -m "docs: add fork, dotnet, and license guides"
```

### Task 8: 固化运营指标与复盘节奏

**Files:**
- Create: `docs/operations/adoption-metrics.md`
- Modify: `README_zh.md`
- Modify: `README.md`
- Modify: `tests/test_docs_contract.py`

- [ ] **Step 1: 追加运营文档契约测试**

在 `tests/test_docs_contract.py` 末尾追加：

```python
def test_adoption_metrics_doc_contains_baseline_and_commands():
    text = (ROOT / "docs" / "operations" / "adoption-metrics.md").read_text(
        encoding="utf-8"
    )

    for value in (
        "2026-12-16",
        "31",
        "15",
        "48.4%",
        "436",
        "408",
        "traffic/views",
        "traffic/clones",
        "deployment-feedback",
        "v0.3.0",
    ):
        assert value in text


def test_readmes_link_adoption_metrics():
    for name in ("README.md", "README_zh.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "docs/operations/adoption-metrics.md" in text
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
python3 -m pytest tests/test_docs_contract.py -q
```

Expected: 因 `adoption-metrics.md` 不存在而失败。

- [ ] **Step 3: 编写运营指标基线**

`docs/operations/adoption-metrics.md`:

````markdown
# AI-SOP 运营指标与复盘基线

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
````

- [ ] **Step 4: 更新 README 运营入口**

在 `README_zh.md` 的文档入口增加：

```markdown
- [运营指标与复盘基线](docs/operations/adoption-metrics.md)
```

在 `README.md` 对应位置增加：

```markdown
- [Adoption metrics and review baseline](docs/operations/adoption-metrics.md)
```

- [ ] **Step 5: 运行契约测试并提交**

Run:

```bash
python3 -m pytest tests/test_docs_contract.py -q
```

Expected: 全部通过。

```bash
git add docs/operations/adoption-metrics.md \
  README.md README_zh.md \
  tests/test_docs_contract.py
git commit -m "docs: add adoption metrics baseline"
```

## 6. 全量验收

- [ ] **Step 1: 运行后端测试**

Run:

```bash
python3 -m pytest -q
```

Expected: 全部通过。

- [ ] **Step 2: 安装并构建前端**

Run:

```bash
cd frontend
npm ci
npm audit --audit-level=moderate
npm run build
cd ..
```

Expected: 构建成功，无 moderate 以上依赖审计问题。

- [ ] **Step 3: 验证两个 Compose 文件**

Run:

```bash
docker compose config >/dev/null
docker compose -f docker-compose.yml -f docker-compose.usb.yml config >/dev/null
docker compose -f docker-compose.demo.yml config >/dev/null
```

Expected: 三个命令均返回 0。基础生产 Compose 不绑定 `/dev/video0`、不包含演示密码或 Mock 默认值；USB override 只增加设备映射；演示 Compose 不绑定摄像头设备。

- [ ] **Step 4: 冒烟验证离线演示**

Run:

```bash
docker compose -f docker-compose.demo.yml up -d --build
python3 - <<'PY'
import json
import time
import urllib.request

url = "http://127.0.0.1:8000/health"
last_error = None
for _ in range(60):
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            data = json.load(response)
        break
    except Exception as exc:
        last_error = exc
        time.sleep(2)
else:
    raise SystemExit(f"health check failed: {last_error}")

assert data["camera"] is True
assert data["camera_count"] >= 1
assert data["inference"] is True
assert data["inference_health"]["status"] == "degraded"
assert data["inference_health"]["mode"] == "mock"
assert data["version"] == "0.3.0"
print(json.dumps({
    "version": data["version"],
    "camera_count": data["camera_count"],
    "inference_mode": data["inference_health"]["mode"],
    "status": data["status"],
}, ensure_ascii=False))
PY
```

Expected: 输出包含 `"version": "0.3.0"`、`"camera_count": 1`、`"inference_mode": "mock"`，且健康状态为 `degraded`。

- [ ] **Step 5: 浏览器验收**

打开 `http://localhost:8000`：

1. 使用 `admin / admin123` 登录。
2. 确认出现强制改密页面并完成改密。
3. 在 1440×900 和 390×844 视口检查登录页与 Dashboard，确认无横向滚动、
   文本截断、控件重叠或浏览器控制台错误。
4. 确认 Dashboard 能持续显示循环视频和 Mock 检测框。
5. 等待至少 15 秒，确认视频没有在首轮播放后停止。
6. 确认 `demo` SOP 先完成“检测操作员”再开始“确认工具”，每步约 2.5 至
   3 秒，完成后等待约 3 秒自动重新开始。
7. 刷新页面，确认登录、SOP 状态和操作历史仍可用。

- [ ] **Step 6: 清理演示环境**

Run:

```bash
docker compose -f docker-compose.demo.yml down -v
```

Expected: 容器和演示数据卷均已删除。

- [ ] **Step 7: 合并后发布并验证 Release**

在 `main` 上确认 CI 全部通过后：

```bash
git tag -a v0.3.0 -m "AI-SOP v0.3.0"
git push origin v0.3.0
gh run list --workflow release.yml --limit 1
gh release view v0.3.0 --json url,assets
```

Expected:

- Release workflow 成功。
- `assets` 包含 `ai-sop-v0.3.0-source.tar.gz` 和
  `ai-sop-v0.3.0-frontend-static.tar.gz`。

## 7. 需求追踪

| 需求 | 实现任务 | 验证 |
|---|---|---|
| REQ-01 一键离线演示 | Task 1、2、3 | `test_demo_onboarding.py`、Compose 配置检查、浏览器验收 |
| REQ-02 首跑文档一致 | Task 4 | `test_quickstart_contract.py` |
| REQ-03 Release 基线 | Task 5 | `test_version_contract.py`、Release workflow、`gh release view` |
| REQ-04 反馈闭环 | Task 6 | `test_community_contract.py`、GitHub Issue Forms |
| REQ-05 Fork 改造路径 | Task 7 | `test_docs_contract.py` |
| REQ-06 .NET 接入示例 | Task 7 | 接口字符串契约和人工代码审查 |
| REQ-07 许可透明 | Task 7 | `test_docs_contract.py`、发布前人工核对 |
| REQ-08 运营指标复盘 | Task 8 | `test_docs_contract.py`、每周 GitHub CLI 复核 |

## 8. 风险与回滚

- **Mock 被误用于生产：** 工厂强制要求非严格模式和显式 Mock 开关，任一缺失立即启动失败。回滚时保留该门槛，不通过放宽严格模式解决。
- **演示失败影响生产 Compose：** 演示使用独立 `docker-compose.demo.yml` 和独立数据卷。回滚只需删除演示文件，不改变生产 Compose。
- **生成视频编码不可用：** CI 和 Docker 构建都会执行生成脚本。若目标 OpenCV 构建不支持 `mp4v`，改用兼容的 MJPG AVI 并同步 Compose 路径和测试，不回退到提交来源不明视频。
- **`.env` 缺失：** 空的管理员初始密码会让生产启动按 fail-closed 逻辑失败；空签名密钥会被当作未设置并生成会话密钥，因此生产必须设置稳定值以保持重启后的 JWT 有效。文档必须明确先复制 `.env.example` 并填写，不得提供可用的默认密码。
- **发布 tag 已存在：** 不覆盖、不强推已有 `v0.3.0`。如 tag 已存在，停止发布并核对版本策略。
- **文档再次漂移：** 所有入口命令、版本号、Issue 模板和关键接口由 pytest 契约测试保护。
- **权限与安全声明被误解：** README、Fork 指南、.NET 示例和许可说明继续明确 Webhook/MQTT/桥接不是安全联锁。

## 9. 完成前自检

- 所有 REQ-01 至 REQ-08 均能映射到具体任务和自动化或人工验证。
- 每个代码变更步骤都先写失败测试，再实现，再运行回归并独立提交。
- 文档中所有命令、环境变量、接口路径和消息字段与当前仓库实现一致。
- 生产默认值保持严格推理，演示模式需要显式配置，不包含硬编码秘密。
- 版本号在 `backend/version.py`、`/health`、前端包和 CHANGELOG 中一致。
- 新增链接均指向仓库内真实文件或 GitHub 上已经存在的入口。
- 发布说明同时覆盖成功路径、失败路径、限制条件和回滚方式。

## 10. 执行完成记录（2026-12-16）

- 已在隔离 worktree 中按 Task 1 至 Task 8 执行，并在浏览器验收阶段补充改密后清除旧会话的前端修复。
- 合并后的完整后端测试：`443 passed, 4 skipped`。
- 前端验证：`npm ci`、`npm audit --audit-level=moderate`（0 漏洞）和 `npm run build` 全部通过。
- Compose 验证：基础配置、USB override 和离线演示配置均通过。
- 离线演示：容器构建成功，`/health` 返回 `0.3.0`、`camera_count=1`、`mode=mock`、`status=degraded`。
- 浏览器验收：桌面与移动端无横向溢出；改密后无控制台错误；18 秒采样跨越 15 秒视频循环；SOP 在 50%/100% 间顺序推进并重播；刷新保持会话；History 加载 200 条记录。
- GitHub Release：`v0.3.0`，包含 `ai-sop-v0.3.0-source.tar.gz` 和 `ai-sop-v0.3.0-frontend-static.tar.gz`：
  https://github.com/MacTian/AI-SOP/releases/tag/v0.3.0
