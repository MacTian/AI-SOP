from backend.camera.capture import CameraCapture
import threading
import time


class FakeCapture:
    def __init__(self, opened=True):
        self.opened = opened
        self.released = False
        self.set_calls = []

    def isOpened(self):
        return self.opened

    def set(self, prop, value):
        self.set_calls.append((prop, value))
        return True

    def release(self):
        self.released = True


def test_rtsp_capture_reconnects_after_open_failure(monkeypatch):
    from backend.camera import capture

    calls = []
    captures = [FakeCapture(False), FakeCapture(True)]

    def fake_capture(source):
        calls.append(source)
        return captures.pop(0)

    monkeypatch.setattr(capture.cv2, "VideoCapture", fake_capture)
    monkeypatch.setattr(
        capture.settings,
        "camera_reconnect_initial_seconds",
        0,
        raising=False,
    )
    monkeypatch.setattr(
        capture.settings,
        "camera_reconnect_max_seconds",
        0,
        raising=False,
    )

    camera = CameraCapture(device="rtsp://camera.local/live")
    camera._running = True
    camera._stop_event.clear()

    assert camera._reconnect() is True
    assert calls == [
        "rtsp://camera.local/live",
        "rtsp://camera.local/live",
    ]
    assert camera.is_reconnecting is False


def test_video_file_does_not_reconnect():
    camera = CameraCapture(device="/tmp/finished.mp4")
    camera._running = True
    camera._stop_event.clear()

    assert camera._reconnect() is False


def test_stop_never_releases_capture_while_read_is_blocking(monkeypatch):
    from backend.camera import capture

    release_read = threading.Event()
    read_started = threading.Event()

    class BlockingCapture(FakeCapture):
        def __init__(self):
            super().__init__(True)
            self.release_while_reading = False

        def read(self):
            read_started.set()
            release_read.wait(timeout=5)
            return False, None

        def release(self):
            self.release_while_reading = read_started.is_set()
            super().release()

    fake = BlockingCapture()
    monkeypatch.setattr(capture.settings, "camera_enabled", True)
    monkeypatch.setattr(
        capture.settings,
        "camera_stop_wait_seconds",
        0.1,
        raising=False,
    )

    camera = CameraCapture(device=0)
    monkeypatch.setattr(camera, "_open_capture", lambda: fake)

    assert camera.start() is True
    assert read_started.wait(timeout=1)
    started = time.monotonic()
    assert camera.stop() is False
    elapsed = time.monotonic() - started

    assert elapsed < 1
    assert fake.released is False
    assert fake.release_while_reading is False
    assert camera._thread.is_alive() is True

    release_read.set()
    camera._thread.join(timeout=1)
    assert fake.released is True
    assert camera._thread.is_alive() is False
