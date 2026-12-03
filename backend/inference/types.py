"""Shared detection data contracts used by every inference backend."""

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Detection:
    """Single object detection result."""
    class_id: int
    class_name: str
    confidence: float
    bbox: tuple[int, int, int, int]  # (x1, y1, x2, y2)


@dataclass
class DetectionResult:
    """Full frame detection results."""
    detections: list[Detection] = field(default_factory=list)
    frame_time: float = 0.0
    inference_time: float = 0.0
    annotated_frame: np.ndarray | None = None  # frame with drawn boxes
