"""Local video file looping regression."""

import time

import cv2
import numpy as np

from backend.camera import capture as capture_module
from backend.camera.capture import CameraCapture
from backend.config import settings


def _write_video(path):
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"MJPG"),
        30.0,
        (32, 24),
    )
    assert writer.isOpened()
    for value in (10, 80, 150):
        frame = np.full((24, 32, 3), value, dtype=np.uint8)
        writer.write(frame)
    writer.release()


def test_file_source_defaults_to_no_loop():
    assert settings.camera_loop_file is False


def test_file_source_keeps_running_when_loop_enabled(
    tmp_path,
    monkeypatch,
):
    video = tmp_path / "loop.avi"
    _write_video(video)
    recorded_frames = []
    monkeypatch.setattr(settings, "camera_enabled", True)
    monkeypatch.setattr(settings, "camera_loop_file", True)
    monkeypatch.setattr(settings, "camera_fps", 30)
    monkeypatch.setattr(settings, "camera_start_timeout_seconds", 2.0)
    monkeypatch.setattr(settings, "camera_stop_wait_seconds", 2.0)
    monkeypatch.setattr(
        capture_module.metrics,
        "record_frame",
        lambda label: recorded_frames.append(label),
    )

    capture = CameraCapture(device=str(video))
    assert capture.start()
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and len(recorded_frames) <= 3:
        time.sleep(0.02)

    assert len(recorded_frames) > 3
    assert capture.is_running is True
    assert capture.get_frame() is not None
    assert capture.stop() is True


def test_corrupt_looping_source_stops_instead_of_spinning(
    tmp_path,
    monkeypatch,
):
    class BrokenCapture:
        def __init__(self, *args, **kwargs):
            self.released = False

        def isOpened(self):
            return True

        def set(self, *args, **kwargs):
            return True

        def read(self):
            return False, None

        def release(self):
            self.released = True

    monkeypatch.setattr(cv2, "VideoCapture", BrokenCapture)
    monkeypatch.setattr(settings, "camera_enabled", True)
    monkeypatch.setattr(settings, "camera_loop_file", True)
    monkeypatch.setattr(settings, "camera_fps", 100)
    monkeypatch.setattr(settings, "camera_stop_wait_seconds", 1.0)

    capture = CameraCapture(device=str(tmp_path / "broken.mp4"))
    assert capture.start()
    deadline = time.monotonic() + 2.5
    while time.monotonic() < deadline and capture.is_running:
        time.sleep(0.05)

    assert capture.is_running is False
    assert capture.stop() is True
