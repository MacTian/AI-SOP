"""Safe inference defaults and health-state regressions."""

from __future__ import annotations

import builtins
from types import SimpleNamespace

import pytest

from backend.config import settings
from backend.inference.detector import Detector


def _config(**overrides):
    values = {
        "inference_backend": "torch",
        "inference_provider": "CPUExecutionProvider",
        "inference_strict": False,
        "allow_mock_inference": False,
        "model_path": "/nonexistent/model.pt",
        "confidence_threshold": 0.5,
        "inference_device": "",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _block_ultralytics(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "ultralytics":
            raise ImportError("ultralytics blocked")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)


def test_production_inference_defaults_are_strict_and_mock_disabled():
    assert settings.inference_strict is True
    assert settings.allow_mock_inference is False


def test_non_strict_without_explicit_mock_still_fails(monkeypatch):
    _block_ultralytics(monkeypatch)
    detector = Detector(config=_config())

    with pytest.raises(RuntimeError, match="mock"):
        detector.load_model()


def test_explicit_mock_marks_detector_degraded(monkeypatch):
    _block_ultralytics(monkeypatch)
    detector = Detector(
        config=_config(allow_mock_inference=True)
    )
    detector.load_model()

    assert detector.is_mock is True
    assert detector.degradation_reason


def test_mock_inference_health_is_degraded_not_ok():
    from backend.inference.health import build_inference_health

    detector = Detector(
        config=_config(allow_mock_inference=True)
    )
    detector._init_mock("backend unavailable")

    health = build_inference_health(
        [detector],
        _config(allow_mock_inference=True),
        camera_enabled=True,
        inference_running=True,
    )

    assert health["status"] == "degraded"
    assert health["mode"] == "mock"
    assert health["mock"] is True
    assert health["strict"] is False


def test_provider_degradation_is_visible():
    from backend.inference.health import build_inference_health

    detector = Detector(config=_config())
    detector._is_mock = False
    detector._degradation_reason = "CUDA provider unavailable"

    health = build_inference_health(
        [detector],
        _config(inference_provider="CUDAExecutionProvider"),
        camera_enabled=True,
        inference_running=True,
    )

    assert health["status"] == "degraded"
    assert health["mode"] == "degraded"
    assert "CUDA" in health["reason"]
