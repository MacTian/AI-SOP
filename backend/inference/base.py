"""Common contract and shared annotation helpers for detector backends."""

from typing import Protocol, runtime_checkable

import cv2
import numpy as np

from backend.inference.types import Detection, DetectionResult


@runtime_checkable
class DetectorBackend(Protocol):
    """Contract every detector backend (torch/onnx/rknn/tensorrt) must satisfy."""

    def load_model(self, model_path: str | None = None) -> None:
        """Load the backend model. Must be idempotent."""

    def detect(self, frame: np.ndarray) -> DetectionResult:
        """Run detection on a single frame."""

    def annotate_frame(
        self, frame: np.ndarray, result: DetectionResult
    ) -> np.ndarray:
        """Draw detection boxes on a copy of the frame."""

    @property
    def is_mock(self) -> bool:
        """Whether the backend is running in mock mode."""


class BaseDetector:
    """Backend-independent annotation and mock behavior shared by detectors."""

    MOCK_CLASS_NAMES = [
        "person", "tool", "part", "box", "hand",
        "screwdriver", "wrench", "board", "solder", "label",
    ]

    def _allow_mock_fallback(self) -> bool:
        return bool(
            getattr(self._config, "allow_mock_inference", False)
        )

    def _init_mock(self, reason: str = "mock inference enabled"):
        """Switch this backend into deterministic mock mode."""
        self._is_mock = True
        self._class_names = list(self.MOCK_CLASS_NAMES)
        self._degradation_reason = reason

    @property
    def degradation_reason(self) -> str | None:
        return getattr(self, "_degradation_reason", None)

    def _mock_detect(self, frame: np.ndarray) -> list[Detection]:
        """Generate deterministic mock detections for testing."""
        h, w = frame.shape[:2]
        return [
            Detection(
                class_id=0, class_name="person", confidence=0.87,
                bbox=(int(w * 0.2), int(h * 0.1), int(w * 0.6), int(h * 0.9)),
            ),
            Detection(
                class_id=1, class_name="tool", confidence=0.72,
                bbox=(int(w * 0.6), int(h * 0.3), int(w * 0.8), int(h * 0.5)),
            ),
        ]

    def annotate_frame(
        self, frame: np.ndarray, result: DetectionResult
    ) -> np.ndarray:
        """Draw detection boxes on frame."""
        annotated = frame.copy()

        for det in result.detections:
            x1, y1, x2, y2 = det.bbox
            color = self._get_color(det.class_id)
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

            label = f"{det.class_name} {det.confidence:.2f}"
            (tw, th), _ = cv2.getTextSize(
                label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
            )
            cv2.rectangle(
                annotated, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1
            )
            cv2.putText(
                annotated, label, (x1 + 2, y1 - 4),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1,
            )

        return annotated

    def _get_color(self, class_id: int) -> tuple[int, int, int]:
        """Get a consistent color for a class ID."""
        colors = [
            (0, 255, 0), (255, 0, 0), (0, 0, 255), (255, 255, 0),
            (0, 255, 255), (255, 0, 255), (128, 255, 0), (255, 128, 0),
            (0, 128, 255), (128, 0, 255),
        ]
        return colors[class_id % len(colors)]
