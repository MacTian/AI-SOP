from concurrent.futures import ThreadPoolExecutor

import numpy as np

from backend.inference.detector import DetectionResult
from backend.observability.metrics import MetricsRegistry


def test_metrics_snapshot_tracks_latency_and_counts():
    metrics = MetricsRegistry()

    metrics.record_frame("camera-0")
    metrics.record_inference("camera-0", 10.0)
    metrics.record_inference("camera-0", 20.0)
    metrics.record_reconnect("camera-0")
    metrics.record_event("camera-0", "completed")

    snapshot = metrics.snapshot()
    camera = snapshot["cameras"]["camera-0"]

    assert camera["frames_captured"] == 1
    assert camera["inference_count"] == 2
    assert camera["reconnects"] == 1
    assert camera["events_total"] == 1
    assert camera["latency_ms"]["avg"] == 15.0
    assert camera["latency_ms"]["p50"] == 15.0
    assert camera["latency_ms"]["max"] == 20.0


def test_metrics_thread_safe_updates():
    metrics = MetricsRegistry()

    def update(_):
        metrics.record_inference("camera-0", 12.5)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(update, range(200)))

    snapshot = metrics.snapshot()
    assert snapshot["cameras"]["camera-0"]["inference_count"] == 200
    assert snapshot["totals"]["inference_count"] == 200


def test_metrics_snapshot_includes_uptime():
    metrics = MetricsRegistry()

    snapshot = metrics.snapshot()

    assert snapshot["uptime_seconds"] >= 0


def test_inference_engine_records_inference_latency(monkeypatch):
    from backend.inference import engine as engine_module

    metrics = MetricsRegistry()
    monkeypatch.setattr(engine_module, "metrics", metrics)

    class FakeCamera:
        def get_frame(self):
            return np.zeros((16, 16, 3), dtype=np.uint8)

    class FakeDetector:
        def detect(self, _frame):
            return DetectionResult(inference_time=0.0125)

        def annotate_frame(self, frame, _result):
            return frame

    inference_engine = engine_module.InferenceEngine(
        FakeCamera(),
        FakeDetector(),
        camera_id="camera-0",
    )

    inference_engine._process_frame(np.zeros((16, 16, 3), dtype=np.uint8))

    camera = metrics.snapshot()["cameras"]["camera-0"]
    assert camera["inference_count"] == 1
    assert camera["latency_ms"]["last"] == 12.5


def test_camera_capture_records_reconnect_on_open_failure(monkeypatch):
    from backend.camera import capture as capture_module

    metrics = MetricsRegistry()
    monkeypatch.setattr(capture_module, "metrics", metrics)

    class ClosedCapture:
        def isOpened(self):
            return False

        def release(self):
            return None

    monkeypatch.setattr(
        capture_module.cv2,
        "VideoCapture",
        lambda _source: ClosedCapture(),
    )
    monkeypatch.setattr(capture_module.settings, "camera_enabled", True)

    camera = capture_module.CameraCapture(
        device="rtsp://camera.local/live"
    )

    assert camera.start() is False
    assert metrics.snapshot()["cameras"]["stream:rtsp://camera.local/live"]["reconnects"] == 1
