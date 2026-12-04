"""Inference engine: orchestrates capture → preprocess → detect pipeline."""

import threading
import time
import logging

import numpy as np

from backend.config import settings
from backend.camera.capture import CameraCapture
from backend.camera.preprocessor import ImagePreprocessor
from backend.inference.base import DetectorBackend
from backend.inference.factory import create_detector
from backend.inference.types import DetectionResult
from backend.observability.metrics import metrics

logger = logging.getLogger(__name__)


class InferenceEngine:
    """Orchestrates the frame processing pipeline.

    Runs detection at a configured interval on the latest camera frame.
    Results are available via `get_latest_result()` and a callback.
    """

    def __init__(
        self,
        camera: CameraCapture,
        detector: DetectorBackend | None = None,
        camera_id: str = "default",
    ):
        self.camera = camera
        self.camera_id = camera_id
        self.preprocessor = ImagePreprocessor()
        self.detector = detector or create_detector()

        self._latest_frame: np.ndarray | None = None
        self._latest_result: DetectionResult | None = None
        self._latest_processed_frame: np.ndarray | None = None
        self._latest_annotated_frame: np.ndarray | None = None
        self._lock = threading.Lock()
        self.detection_gate = threading.RLock()
        self._running = False
        self._thread: threading.Thread | None = None
        self._on_result_callback = None

    def set_result_callback(self, callback):
        """Register callback for each detection result: callback(DetectionResult)."""
        self._on_result_callback = callback

    def start(self):
        """Start the inference loop."""
        if self._running:
            return

        self.detector.load_model()
        self._running = True
        self._thread = threading.Thread(target=self._inference_loop, daemon=True)
        self._thread.start()
        logger.info("Inference engine started")

    def stop(self):
        """Stop the inference loop."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=3.0)
        logger.info("Inference engine stopped")

    def get_latest_result(self) -> tuple[np.ndarray | None, DetectionResult | None]:
        """Return (processed_frame, detection_result) thread-safely."""
        with self._lock:
            return self._latest_processed_frame, self._latest_result

    def get_annotated_frame(self) -> np.ndarray | None:
        """Return latest frame with detection boxes drawn."""
        with self._lock:
            return self._latest_annotated_frame

    @property
    def is_running(self) -> bool:
        return self._running

    def _process_frame(self, processed: np.ndarray) -> DetectionResult:
        """Run one detect/annotate/metrics/callback cycle."""
        with self.detection_gate:
            detector = self.detector
            result = detector.detect(processed)
            annotated = detector.annotate_frame(processed, result)

        metrics.record_inference(
            self.camera_id,
            result.inference_time * 1000,
        )

        with self._lock:
            self._latest_processed_frame = processed
            self._latest_result = result
            self._latest_annotated_frame = annotated

        if self._on_result_callback:
            try:
                self._on_result_callback(result)
            except Exception as e:
                logger.error(f"Result callback error: {e}")
        return result

    def _inference_loop(self):
        """Main loop: grab frame → preprocess → detect → annotate at interval."""
        while self._running:
            frame = self.camera.get_frame()
            if frame is None:
                time.sleep(0.05)
                continue

            # Preprocess
            processed = self.preprocessor.process(frame)

            self._latest_frame = frame
            self._process_frame(processed)

            time.sleep(settings.inference_interval)
