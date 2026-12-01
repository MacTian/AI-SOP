# Camera Source Abstraction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Add one typed camera-source abstraction so AI-SOP can open a local
camera index, an RTSP/HTTP stream, or a video file without changing downstream
inference code.

**Architecture:** Introduce `CameraSource` as a frozen dataclass that normalizes
and classifies camera input. `CameraCapture` consumes that abstraction while
preserving the current integer-device behavior. RTSP credentials must never be
written to logs.

**Tech Stack:** Python 3.10, OpenCV, Pydantic Settings, pytest.

---

## Files

- Create: `backend/camera/source.py`
- Create: `tests/test_camera_source.py`
- Modify: `backend/camera/capture.py`
- Modify: `backend/config.py`
- Modify: `README.md`
- Modify: `README_zh.md`

## Task 1: Parse and classify camera inputs

**Files:**
- Create: `tests/test_camera_source.py`
- Create: `backend/camera/source.py`

- [x] **Step 1: Write the failing parser tests**

```python
from backend.camera.source import CameraSource


def test_parse_numeric_device():
    source = CameraSource.parse("0")

    assert source.kind == "device"
    assert source.open_value == 0
    assert source.label == "device:0"


def test_parse_rtsp_stream_redacts_credentials():
    source = CameraSource.parse("rtsp://operator:secret@camera.local/live")

    assert source.kind == "stream"
    assert source.open_value == "rtsp://operator:secret@camera.local/live"
    assert source.label == "stream:rtsp://camera.local/live"


def test_parse_file_path():
    source = CameraSource.parse("/tmp/line-1.mp4")

    assert source.kind == "file"
    assert source.open_value == "/tmp/line-1.mp4"
    assert source.label == "file:/tmp/line-1.mp4"


def test_parse_empty_source_rejected():
    import pytest

    with pytest.raises(ValueError, match="Camera source cannot be empty"):
        CameraSource.parse("  ")
```

- [x] **Step 2: Run tests to verify they fail**

Run:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest \
  tests/test_camera_source.py -q
```

Expected: collection fails because `backend.camera.source` does not exist.

- [x] **Step 3: Implement the minimal camera source**

Create `backend/camera/source.py`:

```python
"""Camera source parsing and display-safe labels."""

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse, urlunparse


_STREAM_SCHEMES = {"http", "https", "rtsp", "rtsps"}


@dataclass(frozen=True)
class CameraSource:
    """Normalized camera input for OpenCV VideoCapture."""

    raw: str
    kind: str
    open_value: int | str
    label: str

    @classmethod
    def parse(cls, value: int | str | "CameraSource") -> "CameraSource":
        """Parse a device index, stream URL, or video path."""
        if isinstance(value, cls):
            return value

        raw = str(value).strip()
        if not raw:
            raise ValueError("Camera source cannot be empty")

        try:
            device_index = int(raw)
        except ValueError:
            device_index = None

        if device_index is not None:
            if device_index < 0:
                raise ValueError("Camera device index must be non-negative")
            return cls(
                raw=raw,
                kind="device",
                open_value=device_index,
                label=f"device:{device_index}",
            )

        parsed = urlparse(raw)
        if parsed.scheme.lower() in _STREAM_SCHEMES:
            return cls(
                raw=raw,
                kind="stream",
                open_value=raw,
                label=f"stream:{_safe_url(raw)}",
            )

        return cls(
            raw=raw,
            kind="file",
            open_value=str(Path(raw)),
            label=f"file:{raw}",
        )


def _safe_url(raw: str) -> str:
    """Remove user info from a URL before using it in logs or API labels."""
    parsed = urlparse(raw)
    host = parsed.hostname or ""
    if parsed.port:
        host = f"{host}:{parsed.port}"
    return urlunparse(parsed._replace(netloc=host))
```

- [x] **Step 4: Run parser tests to verify they pass**

Run:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest \
  tests/test_camera_source.py -q
```

Expected: `4 passed`.

## Task 2: Integrate CameraSource into CameraCapture

**Files:**
- Modify: `tests/test_camera_source.py`
- Modify: `backend/camera/capture.py`
- Modify: `backend/config.py`

- [x] **Step 1: Write the failing capture integration tests**

Append to `tests/test_camera_source.py`:

```python
def test_camera_capture_accepts_rtsp(monkeypatch):
    from backend.camera import capture

    calls = []

    class FakeCapture:
        def isOpened(self):
            return True

        def set(self, *_args):
            return True

        def release(self):
            return None

    def fake_video_capture(value):
        calls.append(value)
        return FakeCapture()

    monkeypatch.setattr(capture.cv2, "VideoCapture", fake_video_capture)
    camera = capture.CameraCapture(device="rtsp://camera.local/live")

    assert camera.start() is True
    assert calls == ["rtsp://camera.local/live"]
    assert camera.source.kind == "stream"

    camera.stop()


def test_settings_accepts_rtsp_device(monkeypatch):
    from backend.config import Settings

    monkeypatch.setenv("SOP_CAMERA_DEVICE", "rtsp://camera.local/live")
    settings = Settings()

    assert settings.camera_device == "rtsp://camera.local/live"
```

- [x] **Step 2: Run tests to verify the capture tests fail**

Run:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest \
  tests/test_camera_source.py -q
```

Expected: RTSP test fails because `CameraCapture` only exposes `_device`, and
the settings test fails because `camera_device` is declared as `int`.

- [x] **Step 3: Integrate CameraSource**

In `backend/config.py`, change:

```python
    camera_device: int | str = 0
```

In `backend/camera/capture.py`, import the source:

```python
from backend.camera.source import CameraSource
```

Replace the constructor with:

```python
    def __init__(
        self,
        device: int | str | CameraSource | None = None,
    ):
        if device is None:
            device = settings.camera_device
        self.source = CameraSource.parse(device)
        self._cap: cv2.VideoCapture | None = None
        self._frame: np.ndarray | None = None
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None
```

Replace camera opening inside `start()` with:

```python
        self._cap = cv2.VideoCapture(self.source.open_value)
        if not self._cap.isOpened():
            if self.source.kind == "device":
                current = int(self.source.open_value)
                alt = 1 if current == 0 else 0
                logger.warning(
                    f"Cannot open device {current}, trying device {alt}"
                )
                self._cap = cv2.VideoCapture(alt)
            if not self._cap.isOpened():
                logger.error(
                    f"Cannot open camera source {self.source.label}"
                )
                return False
```

Update the success log:

```python
        logger.info(f"Camera capture started on {self.source.label}")
```

- [x] **Step 4: Run capture tests to verify they pass**

Run:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest \
  tests/test_camera_source.py -q
```

Expected: `6 passed`.

## Task 3: Document, verify, and commit

**Files:**
- Modify: `README.md`
- Modify: `README_zh.md`

- [x] **Step 1: Update camera configuration documentation**

In both README files, change the `SOP_CAMERA_DEVICE` description to:

```text
Local camera index, RTSP/HTTP stream URL, or video file path.
```

Chinese:

```text
本地摄像头编号、RTSP/HTTP 视频流地址或视频文件路径。
```

- [x] **Step 2: Run focused and regression tests**

Run:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest \
  tests/test_camera_source.py tests/test_multi_camera.py -q
```

Expected: all camera tests pass.

- [x] **Step 3: Record known unrelated failures**

Run:

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest tests/ -q
```

Expected: the same 4 known baseline failures remain, with no new failures.

- [x] **Step 4: Commit**

```bash
git add backend/camera/source.py backend/camera/capture.py \
  backend/config.py tests/test_camera_source.py README.md README_zh.md \
  docs/superpowers/plans
git commit -m "feat: support configurable camera sources"
```
