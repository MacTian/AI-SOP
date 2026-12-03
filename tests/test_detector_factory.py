"""Tests for the detector backend factory and protocol."""

from types import SimpleNamespace

import pytest

from backend.inference.base import DetectorBackend
from backend.inference.detector import Detector
from backend.inference.factory import create_detector


def _config(backend: str = "torch") -> SimpleNamespace:
    return SimpleNamespace(
        inference_backend=backend,
        model_path="models/yolo26n.pt",
        onnx_model_path="",
        inference_provider="CPUExecutionProvider",
        inference_strict=False,
        confidence_threshold=0.42,
    )


def test_create_detector_returns_torch_detector():
    detector = create_detector(_config("torch"))
    assert isinstance(detector, Detector)


def test_create_detector_defaults_to_torch_for_blank_backend():
    detector = create_detector(_config(""))
    assert isinstance(detector, Detector)


def test_create_detector_passes_config_to_detector():
    detector = create_detector(_config("torch"))
    assert detector.confidence_threshold == 0.42


def test_create_detector_returns_onnx_detector():
    from backend.inference.onnx_detector import OnnxDetector

    detector = create_detector(_config("onnx"))
    assert isinstance(detector, OnnxDetector)


def test_create_detector_rejects_unknown_backend():
    with pytest.raises(ValueError, match="Unsupported inference backend"):
        create_detector(_config("bogus"))


def test_detector_satisfies_backend_protocol():
    assert isinstance(Detector(config=_config()), DetectorBackend)
