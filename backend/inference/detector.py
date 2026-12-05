"""YOLO object detector with real model support and mock fallback."""

import logging
import time
from pathlib import Path

import numpy as np

from backend.config import settings
from backend.inference.base import BaseDetector
from backend.inference.types import Detection, DetectionResult

logger = logging.getLogger(__name__)


class Detector(BaseDetector):
    """YOLO-based object detector.

    Loads a real YOLO model (v8 or v26) if available, otherwise falls back to mock.
    """

    def __init__(self, config=None):
        self._config = config or settings
        self.confidence_threshold = self._config.confidence_threshold
        self._model = None
        self.model_path: str | None = None
        self._class_names: list[str] = []
        self._is_mock = True
        self._degradation_reason: str | None = None

    def load_model(self, model_path: str | None = None):
        """Load YOLO model. Falls back to mock if model file not found."""
        path = model_path or self._config.model_path

        # Try loading real model
        try:
            from ultralytics import YOLO
            if Path(path).exists():
                # task="detect" + verbose=False skips ultralytics
                # network verification when loading local model files
                self._model = YOLO(path, task="detect", verbose=False)
            else:
                # Download default model if not exists
                logger.info(f"Model {path} not found, downloading {path}...")
                self._model = YOLO(path, task="detect", verbose=False)
            self._class_names = list(self._model.names.values())
            self.model_path = str(path)
            self._is_mock = False
            self._degradation_reason = None
            logger.info(f"YOLO model loaded: {len(self._class_names)} classes from {path}")
        except ImportError as exc:
            if getattr(self._config, "inference_strict", False):
                raise RuntimeError(
                    "ultralytics is not available and inference_strict is enabled"
                ) from exc
            if not self._allow_mock_fallback():
                raise RuntimeError(
                    "ultralytics is unavailable and mock fallback is disabled"
                ) from exc
            logger.warning("ultralytics not installed, using mock detector")
            self._init_mock("ultralytics unavailable")
        except Exception as exc:
            if getattr(self._config, "inference_strict", False):
                raise RuntimeError(
                    f"Failed to load YOLO model: {exc}"
                ) from exc
            if not self._allow_mock_fallback():
                raise RuntimeError(
                    "Failed to load YOLO model and mock fallback is disabled"
                ) from exc
            logger.warning(
                f"Failed to load YOLO model: {exc}, using mock detector"
            )
            self._init_mock(f"YOLO load failed: {exc}")

    @property
    def is_mock(self) -> bool:
        return self._is_mock

    def detect(self, frame: np.ndarray) -> DetectionResult:
        """Run detection on a single frame."""
        start = time.time()

        if self._is_mock:
            detections = self._mock_detect(frame)
            return DetectionResult(
                detections=detections,
                frame_time=time.time(),
                inference_time=time.time() - start,
            )

        # Real YOLO inference
        predict_kwargs = {
            "conf": self.confidence_threshold,
            "verbose": False,
        }
        device = getattr(self._config, "inference_device", "")
        if device:
            predict_kwargs["device"] = device
        results = self._model(frame, **predict_kwargs)
        detections = []

        for result in results:
            boxes = result.boxes
            if boxes is None:
                continue
            for i in range(len(boxes)):
                box = boxes[i]
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])
                cls_name = self._class_names[cls_id] if cls_id < len(self._class_names) else str(cls_id)
                detections.append(Detection(
                    class_id=cls_id,
                    class_name=cls_name,
                    confidence=round(conf, 3),
                    bbox=(x1, y1, x2, y2),
                ))

        return DetectionResult(
            detections=detections,
            frame_time=time.time(),
            inference_time=time.time() - start,
        )

__all__ = ["Detector", "Detection", "DetectionResult"]
