"""Multi-camera manager: runs independent capture + inference threads per camera."""

import threading
import logging
from typing import Callable

from backend.config import settings
from backend.camera.capture import CameraCapture
from backend.camera.source import CameraSource
from backend.inference.factory import create_detector
from backend.inference.engine import InferenceEngine

logger = logging.getLogger(__name__)


class MultiCameraManager:
    """Manages multiple cameras, each with its own capture and inference engine.

    Each camera runs an independent pipeline: capture → preprocess → detect → callback.
    The callback receives (camera_id, DetectionResult).
    """

    def __init__(self):
        self._cameras: dict[str, CameraCapture] = {}
        self._engines: dict[str, InferenceEngine] = {}
        self._sources: dict[str, CameraSource] = {}
        self._callback: Callable[[str, object], None] | None = None

    def set_callback(self, callback: Callable[[str, object], None]):
        """Set callback receiving (camera_id, DetectionResult) for each detection."""
        self._callback = callback

    def _parse_sources(self) -> list[tuple[str, CameraSource]]:
        """Parse configured camera sources into stable camera IDs."""
        if settings.camera_devices:
            raw_sources = [
                value.strip()
                for value in settings.camera_devices.split(",")
                if value.strip()
            ]
        else:
            raw_sources = [settings.camera_device]

        return [
            (f"camera-{index}", CameraSource.parse(value))
            for index, value in enumerate(raw_sources)
        ]

    def start(self) -> dict[str, bool]:
        """Start all configured cameras. Returns {camera_id: success}."""
        if not getattr(settings, "camera_enabled", True):
            logger.info("Cameras disabled by configuration")
            return {}

        sources = self._parse_sources()
        results = {}

        for camera_id, source in sources:
            camera = CameraCapture(device=source)
            engine = InferenceEngine(
                camera,
                create_detector(),
                camera_id=camera_id,
            )

            engine.set_result_callback(
                lambda result, cid=camera_id: self._on_result(cid, result)
            )

            camera_ok = camera.start()
            if camera_ok:
                engine.start()
                self._cameras[camera_id] = camera
                self._engines[camera_id] = engine
                self._sources[camera_id] = source
                results[camera_id] = True
                logger.info(
                    f"Camera {camera_id} ({source.label}) started successfully"
                )
            else:
                results[camera_id] = False
                logger.warning(
                    f"Camera {camera_id} ({source.label}) failed to start"
                )

        return results

    def stop(self) -> bool:
        """Stop all cameras and engines."""
        for camera_id, engine in self._engines.items():
            engine.stop()
        stopped = True
        for camera_id, camera in self._cameras.items():
            if not camera.stop():
                stopped = False
                logger.error("Camera %s did not stop cleanly", camera_id)
        self._engines.clear()
        self._cameras.clear()
        self._sources.clear()
        logger.info("All cameras stopped")
        return stopped

    def get_camera(self, camera_id: str) -> CameraCapture | None:
        """Get camera instance by device ID."""
        return self._cameras.get(camera_id)

    def get_engine(self, camera_id: str) -> InferenceEngine | None:
        """Get inference engine by device ID."""
        return self._engines.get(camera_id)

    def get_active_cameras(self) -> list[str]:
        """Return list of active camera IDs."""
        return list(self._cameras)

    def get_detectors(self) -> list:
        """Return live detector instances for health and model switching."""
        return [
            engine.detector
            for engine in self._engines.values()
            if engine.detector is not None
        ]

    def get_engines(self) -> list[InferenceEngine]:
        """Return live inference engines for model switching."""
        return list(self._engines.values())

    def get_camera_descriptors(self) -> list[dict]:
        """Return active camera IDs with display-safe source labels."""
        return [
            {
                "id": camera_id,
                "label": self._sources[camera_id].label,
            }
            for camera_id in self._cameras
            if camera_id in self._sources
        ]

    def get_frame(self, camera_id: str):
        """Get latest annotated frame from a specific camera."""
        engine = self._engines.get(camera_id)
        if engine:
            return engine.get_annotated_frame()
        return None

    def _on_result(self, camera_id: str, result):
        """Forward detection results with camera ID."""
        if self._callback:
            try:
                self._callback(camera_id, result)
            except Exception as e:
                logger.error(f"Multi-camera callback error for camera {camera_id}: {e}")
