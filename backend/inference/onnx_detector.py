"""ONNX Runtime detector backend.

Runs an ultralytics-exported detection model through onnxruntime so the same
pipeline can deploy without PyTorch. The adapter keeps the ``DetectorBackend``
contract and reuses the shared OpenCV annotation from ``BaseDetector``.
"""

import json
import logging
import time
from pathlib import Path

import cv2
import numpy as np

from backend.config import settings
from backend.inference.base import BaseDetector
from backend.inference.types import Detection, DetectionResult

logger = logging.getLogger(__name__)

_IOU_THRESHOLD = 0.45


class OnnxDetector(BaseDetector):
    """YOLO detector backed by ONNX Runtime."""

    def __init__(self, config=None, session_factory=None):
        self._config = config or settings
        self.confidence_threshold = self._config.confidence_threshold
        self.input_size = (640, 640)  # (width, height)
        self._session = None
        self.model_path: str | None = None
        self._input_name = "images"
        self._class_names: list[str] = []
        self._is_mock = True
        self._degradation_reason: str | None = None
        self._session_factory = session_factory

    @property
    def is_mock(self) -> bool:
        return self._is_mock

    def load_model(self, model_path: str | None = None):
        """Load the ONNX model. Strict mode raises instead of falling back."""
        self._degradation_reason = None
        path = Path(model_path or self._default_model_path())

        if not path.exists():
            message = f"ONNX model not found: {path}"
            if self._config.inference_strict or not self._allow_mock_fallback():
                raise FileNotFoundError(message)
            logger.warning(f"{message}, using mock detector")
            self._init_mock(message)
            return

        try:
            self._session = self._create_session(path)
        except ImportError as exc:
            message = f"onnxruntime is not available: {exc}"
            if self._config.inference_strict or not self._allow_mock_fallback():
                raise RuntimeError(message) from exc
            logger.warning(f"{message}, using mock detector")
            self._init_mock(message)
            return
        except Exception as exc:
            if self._config.inference_strict or not self._allow_mock_fallback():
                raise RuntimeError(f"Failed to load ONNX model: {exc}") from exc
            logger.warning(f"Failed to load ONNX model: {exc}, using mock detector")
            self._init_mock(f"ONNX load failed: {exc}")
            return

        self._check_provider()
        self._configure_input()
        self._class_names = self._load_class_names(path)
        self.model_path = str(path)
        self._is_mock = False
        logger.info(
            f"ONNX model loaded: {len(self._class_names)} classes from {path} "
            f"(provider={self._config.inference_provider})"
        )

    def _default_model_path(self) -> str:
        return self._config.onnx_model_path

    def _create_session(self, path: Path):
        providers = [self._config.inference_provider]
        if self._session_factory is not None:
            return self._session_factory(str(path), providers)

        import onnxruntime as ort

        return ort.InferenceSession(str(path), providers=providers)

    def _check_provider(self):
        """Warn or fail when the requested runtime provider is inactive."""
        requested_provider = self._config.inference_provider
        if not requested_provider:
            return

        active_providers = [
            str(provider) for provider in self._session.get_providers()
        ]
        if requested_provider in active_providers:
            return

        message = (
            f"ONNX provider {requested_provider} is not available "
            f"(active: {', '.join(active_providers)})"
        )
        if self._config.inference_strict:
            raise RuntimeError(message)
        self._degradation_reason = message
        logger.warning(f"{message}, continuing with active provider")

    def _configure_input(self):
        inputs = self._session.get_inputs()
        if not inputs:
            return

        model_input = inputs[0]
        self._input_name = model_input.name or "images"
        shape = list(getattr(model_input, "shape", []) or [])
        if len(shape) == 4:
            height, width = shape[2], shape[3]
            if (
                isinstance(height, int) and height > 0
                and isinstance(width, int) and width > 0
            ):
                self.input_size = (int(width), int(height))

    def _load_class_names(self, model_path: Path) -> list[str]:
        names_path = (
            Path(self._config.onnx_class_names_path)
            if self._config.onnx_class_names_path
            else Path(f"{model_path}.names.json")
        )
        if not names_path.exists():
            message = f"Class names file not found: {names_path}"
            if getattr(self._config, "inference_strict", False):
                raise RuntimeError(message)
            self._degradation_reason = message
            logger.warning(
                f"{message}; falling back to numeric class names"
            )
            return []

        try:
            data = json.loads(names_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                ordered = sorted(data.items(), key=lambda item: int(item[0]))
                return [str(name) for _, name in ordered]
            return [str(name) for name in data]
        except (OSError, ValueError, TypeError) as exc:
            message = f"Failed to read class names from {names_path}: {exc}"
            if getattr(self._config, "inference_strict", False):
                raise RuntimeError(message) from exc
            self._degradation_reason = message
            logger.warning(
                f"{message}; falling back to numeric class names"
            )
            return []

    def detect(self, frame: np.ndarray) -> DetectionResult:
        """Run ONNX inference and decode detections for one frame."""
        start = time.time()

        if self._is_mock:
            return DetectionResult(
                detections=self._mock_detect(frame),
                frame_time=time.time(),
                inference_time=time.time() - start,
            )

        tensor, scale, pad_x, pad_y = self._preprocess(frame)
        outputs = self._session.run(None, {self._input_name: tensor})
        detections = self._decode(
            outputs[0], scale, pad_x, pad_y, frame.shape
        )

        return DetectionResult(
            detections=detections,
            frame_time=time.time(),
            inference_time=time.time() - start,
        )

    def _preprocess(self, frame: np.ndarray):
        height, width = frame.shape[:2]
        target_width, target_height = self.input_size

        scale = min(target_width / width, target_height / height)
        new_width = max(1, int(round(width * scale)))
        new_height = max(1, int(round(height * scale)))

        resized = cv2.resize(frame, (new_width, new_height))
        canvas = np.full(
            (target_height, target_width, 3), 114, dtype=np.uint8
        )
        pad_x = (target_width - new_width) // 2
        pad_y = (target_height - new_height) // 2
        canvas[pad_y:pad_y + new_height, pad_x:pad_x + new_width] = resized

        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
        tensor = np.transpose(rgb.astype(np.float32) / 255.0, (2, 0, 1))
        return tensor[None, ...], scale, pad_x, pad_y

    def _decode(self, output, scale, pad_x, pad_y, frame_shape) -> list[Detection]:
        predictions = np.asarray(output)
        if predictions.ndim == 3:
            predictions = predictions[0]
        if predictions.ndim != 2:
            return []

        # End-to-end NMS export: rows of (x1, y1, x2, y2, confidence, class).
        if self._is_end_to_end(predictions):
            return self._decode_end_to_end(
                predictions, scale, pad_x, pad_y, frame_shape
            )

        return self._decode_raw(
            self._as_anchor_major(predictions),
            scale, pad_x, pad_y, frame_shape,
        )

    def _is_end_to_end(self, predictions) -> bool:
        """Detect ultralytics' NMS-in-the-model output (N, 6).

        End-to-end exports are capped at a few hundred rows and carry integer
        class ids in the last column. A raw anchor-major (N, 6) output with
        very few classes can be ambiguous; real exports have thousands of
        anchors, so the row cap separates them. The sidecar length is not used
        because a stale sidecar must not change decoding.
        """
        if predictions.shape[1] != 6 or len(predictions) == 0:
            return False
        if len(predictions) > 1000:
            return False

        class_column = predictions[:, 5]
        if not np.all(np.isfinite(class_column)):
            return False
        if not np.allclose(class_column, np.round(class_column), atol=1e-3):
            return False
        if np.any(class_column < 0):
            return False
        return True

    def _as_anchor_major(self, predictions):
        """Normalize raw exports to (anchors, 4 + classes)."""
        channels = 4 + len(self._class_names) if self._class_names else None
        if channels is not None:
            if predictions.shape[0] == channels and predictions.shape[1] != channels:
                return predictions.T
            if predictions.shape[1] == channels:
                return predictions

        if predictions.shape[1] < 5:
            return predictions.T
        if predictions.shape[0] < predictions.shape[1]:
            return predictions.T
        return predictions

    def _decode_raw(self, predictions, scale, pad_x, pad_y, frame_shape):
        if predictions.shape[1] < 5:
            return []

        boxes = predictions[:, :4].astype(np.float32)
        scores = predictions[:, 4:]
        if scores.size == 0:
            return []

        class_ids = scores.argmax(axis=1)
        confidences = scores[np.arange(len(scores)), class_ids]
        keep = np.where(confidences >= self.confidence_threshold)[0]
        if keep.size == 0:
            return []

        boxes = boxes[keep]
        confidences = confidences[keep]
        class_ids = class_ids[keep]

        selected: list[int] = []
        for class_id in np.unique(class_ids):
            class_indices = np.where(class_ids == class_id)[0]
            for index in self._nms(boxes[class_indices], confidences[class_indices]):
                selected.append(int(class_indices[index]))
        selected.sort(key=lambda index: float(confidences[index]), reverse=True)

        detections = []
        for index in selected:
            x1, y1, x2, y2 = self._scale_box(
                boxes[index], scale, pad_x, pad_y, frame_shape
            )
            class_id = int(class_ids[index])
            detections.append(
                Detection(
                    class_id=class_id,
                    class_name=self._class_name(class_id),
                    confidence=round(float(confidences[index]), 3),
                    bbox=(x1, y1, x2, y2),
                )
            )
        return detections

    def _decode_end_to_end(self, predictions, scale, pad_x, pad_y, frame_shape):
        detections = []
        for row in predictions:
            confidence = float(row[4])
            if confidence < self.confidence_threshold:
                continue
            class_id = int(round(float(row[5])))
            x1 = int(round((float(row[0]) - pad_x) / scale))
            y1 = int(round((float(row[1]) - pad_y) / scale))
            x2 = int(round((float(row[2]) - pad_x) / scale))
            y2 = int(round((float(row[3]) - pad_y) / scale))
            x1, y1, x2, y2 = self._clamp_box(x1, y1, x2, y2, frame_shape)
            detections.append(
                Detection(
                    class_id=class_id,
                    class_name=self._class_name(class_id),
                    confidence=round(confidence, 3),
                    bbox=(x1, y1, x2, y2),
                )
            )
        return detections

    @staticmethod
    def _scale_box(box, scale, pad_x, pad_y, frame_shape):
        cx, cy, width, height = (float(value) for value in box)
        x1 = int(round((cx - width / 2 - pad_x) / scale))
        y1 = int(round((cy - height / 2 - pad_y) / scale))
        x2 = int(round((cx + width / 2 - pad_x) / scale))
        y2 = int(round((cy + height / 2 - pad_y) / scale))
        return OnnxDetector._clamp_box(x1, y1, x2, y2, frame_shape)

    @staticmethod
    def _clamp_box(x1, y1, x2, y2, frame_shape):
        height, width = frame_shape[:2]
        x1 = int(np.clip(x1, 0, width))
        y1 = int(np.clip(y1, 0, height))
        x2 = int(np.clip(x2, 0, width))
        y2 = int(np.clip(y2, 0, height))
        return x1, y1, x2, y2

    def _class_name(self, class_id: int) -> str:
        if 0 <= class_id < len(self._class_names):
            return self._class_names[class_id]
        return str(class_id)

    @staticmethod
    def _nms(boxes, scores) -> list[int]:
        """Greedy per-class NMS over boxes in (cx, cy, w, h) format."""
        if len(scores) == 0:
            return []

        x1 = boxes[:, 0] - boxes[:, 2] / 2
        y1 = boxes[:, 1] - boxes[:, 3] / 2
        x2 = boxes[:, 0] + boxes[:, 2] / 2
        y2 = boxes[:, 1] + boxes[:, 3] / 2

        areas = np.maximum(0, x2 - x1) * np.maximum(0, y2 - y1)
        order = scores.argsort()[::-1]

        keep: list[int] = []
        while order.size > 0:
            current = int(order[0])
            keep.append(current)
            if order.size == 1:
                break

            rest = order[1:]
            inter_x1 = np.maximum(x1[current], x1[rest])
            inter_y1 = np.maximum(y1[current], y1[rest])
            inter_x2 = np.minimum(x2[current], x2[rest])
            inter_y2 = np.minimum(y2[current], y2[rest])

            inter = np.maximum(0, inter_x2 - inter_x1) * np.maximum(
                0, inter_y2 - inter_y1
            )
            union = areas[current] + areas[rest] - inter
            iou = inter / np.maximum(union, 1e-9)
            order = rest[iou <= _IOU_THRESHOLD]

        return keep
