"""Camera capture thread using OpenCV."""

import os
import threading
import time
import logging

import cv2
import numpy as np

from backend.config import settings
from backend.camera.source import CameraSource
from backend.observability.metrics import metrics

logger = logging.getLogger(__name__)

MAX_FILE_REWINDS = 3


def build_ffmpeg_capture_options(
    transport: str, timeout_seconds: float
) -> str:
    """Build an ``OPENCV_FFMPEG_CAPTURE_OPTIONS`` value for RTSP streams."""
    parts: list[str] = []

    transport = (transport or "").strip().lower()
    if transport in {"tcp", "udp"}:
        parts.append(f"rtsp_transport;{transport}")

    if timeout_seconds and timeout_seconds > 0:
        microseconds = int(timeout_seconds * 1_000_000)
        parts.extend([
            f"stimeout;{microseconds}",
            f"rw_timeout;{microseconds}",
        ])

    return "|".join(parts)


def rewind_file_capture(capture: cv2.VideoCapture) -> bool:
    """Rewind a local video source to frame zero."""
    return bool(capture.set(cv2.CAP_PROP_POS_FRAMES, 0))


class CameraCapture:
    """Threaded camera capture using OpenCV.

    Continuously reads frames from the camera in a background thread.
    Latest frame is always available via `get_frame()`.
    """

    def __init__(
        self,
        device: int | str | CameraSource | None = None,
    ):
        if device is None:
            device = settings.camera_device
        self.source = CameraSource.parse(device)
        self._cap: cv2.VideoCapture | None = None
        self._frame: np.ndarray | None = None
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None
        self._reconnecting = False
        self._stop_event = threading.Event()
        self._opened_event = threading.Event()
        self._last_stop_error: str | None = None

    def start(self) -> bool:
        """Open camera and start capture thread."""
        if not getattr(settings, "camera_enabled", True):
            logger.info(
                "Camera disabled by configuration (SOP_CAMERA_ENABLED=false)"
            )
            return False

        if self._running:
            logger.warning("Camera capture already running")
            return True

        self._stop_event.clear()
        self._opened_event.clear()
        self._running = True
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
        if not self._opened_event.wait(
            timeout=max(float(settings.camera_start_timeout_seconds), 0.1)
        ):
            self._last_stop_error = (
                f"Timed out opening camera {self.source.label}"
            )
            self._running = False
            self._stop_event.set()
            logger.error(self._last_stop_error)
            return False
        if not self._running or self._cap is None or not self._cap.isOpened():
            logger.error(f"Cannot open camera source {self.source.label}")
            return False
        logger.info(f"Camera capture started on {self.source.label}")
        return True

    def stop(self) -> bool:
        """Stop capture thread and release camera."""
        self._running = False
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(
                timeout=max(float(settings.camera_stop_wait_seconds), 0.0)
            )
        if self._thread and self._thread.is_alive():
            self._last_stop_error = (
                f"Capture thread for {self.source.label} did not stop within "
                f"{settings.camera_stop_wait_seconds}s"
            )
            logger.error(self._last_stop_error)
            return False
        self._thread = None
        self._last_stop_error = None
        logger.info("Camera capture stopped")
        return True

    def get_frame(self) -> np.ndarray | None:
        """Return the most recent captured frame (thread-safe copy)."""
        with self._lock:
            return self._frame.copy() if self._frame is not None else None

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_reconnecting(self) -> bool:
        return self._reconnecting

    def _open_capture(self):
        self._configure_ffmpeg_options()
        capture = cv2.VideoCapture(self.source.open_value)
        if not capture.isOpened():
            metrics.record_reconnect(self.source.label)
            if self.source.kind == "device":
                current = int(self.source.open_value)
                alt = 1 if current == 0 else 0
                logger.warning(
                    f"Cannot open device {current}, trying device {alt}"
                )
                capture = cv2.VideoCapture(alt)
        if capture.isOpened():
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, settings.camera_width)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.camera_height)
            capture.set(cv2.CAP_PROP_FPS, settings.camera_fps)
        return capture

    def _configure_ffmpeg_options(self):
        """Apply the configured RTSP transport/timeout to OpenCV's backend.

        ``OPENCV_FFMPEG_CAPTURE_OPTIONS`` is process-global, so the last
        configured value applies to subsequently opened RTSP captures.
        """
        if self.source.kind != "stream":
            return
        if not str(self.source.open_value).lower().startswith(
            ("rtsp://", "rtsps://")
        ):
            return

        options = build_ffmpeg_capture_options(
            getattr(settings, "camera_rtsp_transport", ""),
            getattr(settings, "camera_rtsp_open_timeout_seconds", 0.0),
        )
        if options:
            os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = options

    def _reconnect(self) -> bool:
        """Reopen a stream/device with bounded exponential backoff."""
        if self.source.kind == "file":
            return False

        self._reconnecting = True
        if self._cap is not None:
            self._cap.release()
            self._cap = None

        delay = max(settings.camera_reconnect_initial_seconds, 0.0)
        max_delay = max(settings.camera_reconnect_max_seconds, delay)
        while self._running and not self._stop_event.is_set():
            capture = self._open_capture()
            if capture.isOpened():
                self._cap = capture
                self._reconnecting = False
                logger.info(
                    f"Camera reconnected: {self.source.label}"
                )
                return True
            capture.release()
            if self._stop_event.wait(delay):
                break
            delay = min(max(delay * 2, 0.1), max_delay)

        self._reconnecting = False
        return False

    def _capture_loop(self):
        """Background loop: read frames at configured FPS."""
        import numpy as np
        interval = 1.0 / settings.camera_fps
        fail_count = 0
        file_rewinds = 0
        max_fails = max(
            settings.camera_read_failures_before_reconnect,
            1,
        )
        try:
            self._cap = self._open_capture()
            if not self._cap.isOpened():
                return
            self._opened_event.set()

            while self._running:
                capture = self._cap
                if capture is None:
                    break
                ret, frame = capture.read()
                if not ret:
                    if (
                        self.source.kind == "file"
                        and getattr(settings, "camera_loop_file", False)
                    ):
                        if (
                            file_rewinds < MAX_FILE_REWINDS
                            and rewind_file_capture(capture)
                        ):
                            file_rewinds += 1
                            time.sleep(max(interval, 0.01))
                            continue
                        logger.warning(
                            "Cannot rewind video source %s after %s attempts",
                            self.source.label,
                            file_rewinds,
                        )
                    fail_count += 1
                    if fail_count == max_fails:
                        logger.error(
                            f"Camera failed {fail_count} consecutive reads"
                        )
                        if not self._reconnect():
                            self._running = False
                            break
                        fail_count = 0
                    elif fail_count % 5 == 0:
                        logger.warning(
                            f"Camera read failed {fail_count} times..."
                        )
                    time.sleep(0.1)
                    continue
                fail_count = 0
                file_rewinds = 0
                with self._lock:
                    self._frame = frame
                metrics.record_frame(self.source.label)
                time.sleep(interval)
        except Exception:
            logger.exception(
                "Camera capture loop failed for %s",
                self.source.label,
            )
        finally:
            self._opened_event.set()
            if self._cap is not None:
                self._cap.release()
                self._cap = None
            self._running = False
            self._reconnecting = False
