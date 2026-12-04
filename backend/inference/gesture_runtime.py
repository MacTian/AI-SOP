"""Serialized hand extraction with camera-scoped gesture state."""

from __future__ import annotations

import threading

import numpy as np

from backend.inference.gesture_classifier import GestureClassifier
from backend.inference.hand_extractor import (
    HandExtractor,
    TOTAL_HAND_FEATURE_SIZE,
)


class HandGestureRuntime:
    """Own one MediaPipe extractor and camera-scoped gesture histories."""

    def __init__(
        self,
        hand_extractor: HandExtractor,
        gesture_classifier: GestureClassifier,
    ):
        self.hand_extractor = hand_extractor
        self.gesture_classifier = gesture_classifier
        self._extract_lock = threading.RLock()

    @property
    def enabled(self) -> bool:
        return getattr(self.hand_extractor, "_landmarker", None) is not None

    def process(self, frame: np.ndarray, camera_id: str):
        camera_id = str(camera_id)
        if not self.enabled:
            return (
                np.zeros(TOTAL_HAND_FEATURE_SIZE, dtype=np.float32),
                [],
            )
        with self._extract_lock:
            features = self.hand_extractor.extract(frame)
            gestures = self.gesture_classifier.classify_both_hands(
                features,
                camera_id=camera_id,
            )
        return features, gestures

    def reset(self, camera_id: str | None = None) -> None:
        self.gesture_classifier.reset(camera_id)

    def retain_cameras(self, camera_ids: set[str]) -> None:
        self.gesture_classifier.retain_cameras(camera_ids)
