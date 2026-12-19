from pathlib import Path

from backend.camera.source import CameraSource


def test_parse_numeric_device():
    source = CameraSource.parse("0")

    assert source.kind == "device"
    assert source.open_value == 0
    assert source.label == "device:0"


def test_parse_rtsp_stream_redacts_credentials():
    source = CameraSource.parse("rtsp://operator:secret@camera.local/live")

    assert source.kind == "stream"
    assert source.open_value == "rtsp://operator:secret@camera.local/live"
    assert source.label == "stream:rtsp://camera.local/live"


def test_parse_file_path():
    source = CameraSource.parse("/tmp/line-1.mp4")

    assert source.kind == "file"
    assert source.open_value == str(Path("/tmp/line-1.mp4"))
    assert source.label == "file:/tmp/line-1.mp4"


def test_parse_empty_source_rejected():
    import pytest

    with pytest.raises(ValueError, match="Camera source cannot be empty"):
        CameraSource.parse("  ")


def test_camera_capture_accepts_rtsp(monkeypatch):
    from backend.camera import capture

    calls = []

    class FakeCapture:
        def isOpened(self):
            return True

        def set(self, *_args):
            return True

        def release(self):
            return None

        def read(self):
            return False, None

    def fake_video_capture(value):
        calls.append(value)
        return FakeCapture()

    monkeypatch.setattr(capture.cv2, "VideoCapture", fake_video_capture)
    monkeypatch.setattr(capture.settings, "camera_enabled", True)
    camera = capture.CameraCapture(device="rtsp://camera.local/live")

    assert camera.start() is True
    assert calls == ["rtsp://camera.local/live"]
    assert camera.source.kind == "stream"
    camera.stop()


def test_settings_accepts_rtsp_device(monkeypatch):
    from backend.config import Settings

    monkeypatch.setenv("SOP_CAMERA_DEVICE", "rtsp://camera.local/live")
    settings = Settings()

    assert settings.camera_device == "rtsp://camera.local/live"


def test_settings_blank_camera_device_falls_back_to_default(monkeypatch):
    from backend.config import Settings

    monkeypatch.setenv("SOP_CAMERA_DEVICE", "")
    settings = Settings()

    assert settings.camera_device == 0
