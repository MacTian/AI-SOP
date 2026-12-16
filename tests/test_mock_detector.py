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
        if name == "ultralytics" or name.startswith("ultralytics."):
            raise AssertionError("mock backend must not import ultralytics")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    detector = create_detector(_config())
    detector.load_model()
    result = detector.detect(np.zeros((120, 160, 3), dtype=np.uint8))

    assert detector.is_mock is True
    assert {item.class_name for item in result.detections} == {
        "person",
        "tool",
    }
