"""Tests for detector module."""

import builtins
from types import SimpleNamespace

import numpy as np
import pytest

from backend.inference.detector import Detector, Detection, DetectionResult


def _torch_config(**overrides) -> SimpleNamespace:
    values = {
        "model_path": "/nonexistent/yolo.pt",
        "confidence_threshold": 0.5,
        "inference_strict": False,
        "inference_device": "",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_detector_mock_mode():
    detector = Detector()
    assert detector.is_mock is True


def test_detector_mock_detect():
    detector = Detector()
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    result = detector.detect(frame)
    assert isinstance(result, DetectionResult)
    assert len(result.detections) > 0
    for det in result.detections:
        assert isinstance(det, Detection)
        assert det.confidence > 0
        assert len(det.bbox) == 4


def test_detector_annotate_frame():
    detector = Detector()
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    result = detector.detect(frame)
    annotated = detector.annotate_frame(frame, result)
    assert annotated.shape == frame.shape
    # Annotated frame should differ from original (boxes drawn)
    assert not np.array_equal(annotated, frame)


def test_detection_dataclass():
    det = Detection(class_id=0, class_name="person", confidence=0.9, bbox=(10, 20, 100, 200))
    assert det.class_id == 0
    assert det.class_name == "person"
    assert det.confidence == 0.9
    assert det.bbox == (10, 20, 100, 200)


def test_detection_result_defaults():
    result = DetectionResult()
    assert result.detections == []
    assert result.frame_time == 0.0
    assert result.inference_time == 0.0


def test_detector_get_color():
    detector = Detector()
    color1 = detector._get_color(0)
    color2 = detector._get_color(1)
    assert color1 != color2
    assert len(color1) == 3


def _block_ultralytics(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "ultralytics":
            raise ImportError("ultralytics blocked")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)


def test_detector_strict_mode_raises_when_backend_unavailable(monkeypatch):
    _block_ultralytics(monkeypatch)
    detector = Detector(config=_torch_config(inference_strict=True))

    with pytest.raises(RuntimeError, match="ultralytics"):
        detector.load_model()


def test_detector_explicit_mock_falls_back(monkeypatch):
    _block_ultralytics(monkeypatch)
    detector = Detector(config=_torch_config(
        inference_strict=False,
        allow_mock_inference=True,
    ))
    detector.load_model()

    assert detector.is_mock is True


def test_detector_passes_configured_device():
    captured = {}

    def fake_model(frame, **kwargs):
        captured.update(kwargs)
        return []

    detector = Detector(config=_torch_config(inference_device="cpu"))
    detector._model = fake_model
    detector._is_mock = False

    detector.detect(np.zeros((64, 64, 3), dtype=np.uint8))

    assert captured["device"] == "cpu"
    assert captured["conf"] == 0.5
    assert captured["verbose"] is False
