import numpy as np

from backend.evaluation.benchmark import benchmark_video
from backend.inference.detector import Detection, DetectionResult


class FakeCapture:
    def __init__(self, _path):
        self.frame_index = 0
        self.released = False

    def isOpened(self):
        return True

    def get(self, prop):
        import cv2

        if prop == cv2.CAP_PROP_FPS:
            return 30.0
        if prop == cv2.CAP_PROP_FRAME_COUNT:
            return 90
        return 0

    def read(self):
        if self.frame_index >= 90:
            return False, None
        self.frame_index += 1
        return True, np.zeros((16, 16, 3), dtype=np.uint8)

    def release(self):
        self.released = True


class FakeDetector:
    def detect(self, _frame):
        return DetectionResult(
            detections=[
                Detection(
                    class_id=0,
                    class_name="person",
                    confidence=0.9,
                    bbox=(1, 1, 8, 8),
                )
            ],
            inference_time=0.01,
        )


def test_benchmark_video_reports_latency_and_throughput(monkeypatch):
    from backend.evaluation import benchmark as benchmark_module

    monkeypatch.setattr(benchmark_module.cv2, "VideoCapture", FakeCapture)

    result = benchmark_video(
        "line.mp4",
        FakeDetector(),
        sample_fps=2.0,
        max_frames=20,
    )

    assert result["video"]["fps"] == 30.0
    assert result["video"]["sampled_frames"] == 6
    assert result["detections"]["total"] == 6
    assert result["detections"]["avg_per_frame"] == 1.0
    assert result["latency_ms"]["avg"] == 10.0
    assert result["throughput"]["processed_fps"] >= 0


def test_build_suite_report_wraps_manifest_and_runs():
    from backend.evaluation.benchmark import build_suite_report

    report = build_suite_report(
        {
            "name": "edge-comparison",
            "hardware": "RK3588",
            "model_card": {"model": "yolo26n", "dataset": "line-a"},
        },
        [{"runtime": {"backend": "rknn"}, "latency_ms": {"p95": 12.0}}],
    )

    assert report["suite"] == "edge-comparison"
    assert report["hardware"] == "RK3588"
    assert report["model_card"]["dataset"] == "line-a"
    assert report["runs"][0]["runtime"]["backend"] == "rknn"
    assert report["generated_at"]


def test_benchmark_video_includes_runtime_metadata(monkeypatch):
    from backend.evaluation import benchmark as benchmark_module

    monkeypatch.setattr(benchmark_module.cv2, "VideoCapture", FakeCapture)

    result = benchmark_video(
        "line.mp4",
        FakeDetector(),
        sample_fps=2.0,
        max_frames=1,
        runtime={"backend": "onnx", "provider": "CPUExecutionProvider"},
    )

    assert result["runtime"] == {
        "backend": "onnx",
        "provider": "CPUExecutionProvider",
    }
