"""Detector backend factory.

Dispatches on ``settings.inference_backend`` so the capture/inference pipeline
stays independent of the concrete runtime (PyTorch today; ONNX/edge later).
"""

import logging

from backend.config import settings
from backend.inference.base import DetectorBackend
from backend.inference.detector import Detector

logger = logging.getLogger(__name__)


def create_detector(config=None) -> DetectorBackend:
    """Create an unloaded detector for the configured inference backend."""
    cfg = config or settings
    backend = (getattr(cfg, "inference_backend", "torch") or "torch")
    backend = backend.strip().lower()

    if backend in {"torch", "ultralytics"}:
        return Detector(config=cfg)

    if backend == "onnx":
        from backend.inference.onnx_detector import OnnxDetector

        return OnnxDetector(config=cfg)

    if backend == "rknn":
        from backend.inference.rknn_detector import RknnDetector

        return RknnDetector(config=cfg)

    if backend == "tensorrt":
        from backend.inference.tensorrt_detector import TensorRtDetector

        return TensorRtDetector(config=cfg)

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

    raise ValueError(f"Unsupported inference backend: {backend}")
