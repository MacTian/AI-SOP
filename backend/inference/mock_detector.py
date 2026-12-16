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
