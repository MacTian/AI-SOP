"""Per-camera runtime for temporal step classification."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TemporalPrediction:
    ready: bool
    action: str | None
    confidence: float
    class_index: int
    probabilities: list[float]


class TemporalRuntime:
    """Maintain one temporal feature buffer per camera."""

    def __init__(
        self,
        model_path: str | Path | None = None,
        class_names: list[str] | None = None,
        min_confidence: float = 0.5,
        window_sizes: list[int] | None = None,
        voter_factory=None,
    ):
        self.model = None
        self.class_names = class_names or []
        self.min_confidence = min_confidence
        self.window_sizes = window_sizes or [16, 32, 48]
        self._voter_factory = voter_factory
        self._voters: dict[str, object] = {}
        self._lock = threading.RLock()

        if model_path and Path(model_path).exists():
            try:
                # Imported lazily so deployments without torch (ONNX-only)
                # can start when no temporal model is configured.
                from backend.inference.lstm_classifier import load_model

                self.model = load_model(model_path)
                metadata = getattr(self.model, "metadata", {}) or {}
                self.class_names = (
                    class_names
                    or metadata.get("class_names")
                    or []
                )
                self.window_sizes = (
                    metadata.get("window_sizes")
                    or self.window_sizes
                )
            except Exception as exc:
                logger.warning(f"Failed to load temporal model: {exc}")

    @property
    def enabled(self) -> bool:
        return bool(self.model is not None or self._voter_factory)

    def _get_voter(self, camera_id: str):
        if camera_id not in self._voters:
            if self._voter_factory:
                voter = self._voter_factory()
            elif self.model is not None:
                from backend.inference.lstm_classifier import MultiScaleVoter

                voter = MultiScaleVoter(
                    self.model,
                    window_sizes=self.window_sizes,
                )
            else:
                return None
            self._voters[camera_id] = voter
        return self._voters[camera_id]

    def update(
        self,
        camera_id: str,
        features: np.ndarray,
    ) -> TemporalPrediction:
        with self._lock:
            voter = self._get_voter(camera_id)
            if voter is None:
                return TemporalPrediction(False, None, 0.0, -1, [])

            voter.add_feature(features)
            class_index, probabilities = voter.predict()
            if class_index < 0:
                return TemporalPrediction(False, None, 0.0, -1, [])

            confidence = float(np.max(probabilities))
            action = None
            if (
                confidence >= self.min_confidence
                and class_index < len(self.class_names)
            ):
                action = self.class_names[class_index]

            return TemporalPrediction(
                ready=True,
                action=action,
                confidence=round(confidence, 3),
                class_index=class_index,
                probabilities=[
                    round(float(value), 4)
                    for value in probabilities
                ],
            )

    def reset(self, camera_id: str | None = None) -> None:
        with self._lock:
            if camera_id is None:
                self._voters.clear()
            else:
                self._voters.pop(camera_id, None)

    def status(self) -> dict:
        with self._lock:
            return {
                "enabled": self.enabled,
                "class_names": list(self.class_names),
                "window_sizes": list(self.window_sizes),
                "active_cameras": list(self._voters),
            }
