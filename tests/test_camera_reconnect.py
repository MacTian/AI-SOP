from backend.camera.capture import CameraCapture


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
