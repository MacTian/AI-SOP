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

    raise ValueError(f"Unsupported inference backend: {backend}")
