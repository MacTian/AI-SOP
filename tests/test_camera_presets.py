"""Tests for vendor RTSP presets and camera source integration."""

import pytest

from backend.camera.presets import build_rtsp_url
from backend.camera.source import CameraSource


def test_hikvision_main_and_sub_streams():
    assert build_rtsp_url(
        "hikvision", "10.0.0.5", channel=2, profile="main",
        username="admin", password="pass",
    ) == "rtsp://admin:pass@10.0.0.5:554/Streaming/Channels/201"
    assert build_rtsp_url(
        "hikvision", "10.0.0.5", channel=2, profile="sub",
        username="admin", password="pass",
    ) == "rtsp://admin:pass@10.0.0.5:554/Streaming/Channels/202"


def test_dahua_main_and_sub_streams():
    assert build_rtsp_url(
        "dahua", "10.0.0.6", channel=3, profile="main",
        username="admin", password="pass",
    ) == "rtsp://admin:pass@10.0.0.6:554/cam/realmonitor?channel=3&subtype=0"
    assert build_rtsp_url(
        "dahua", "10.0.0.6", channel=3, profile="sub",
        username="admin", password="pass",
    ) == "rtsp://admin:pass@10.0.0.6:554/cam/realmonitor?channel=3&subtype=1"


def test_hikrobot_uses_hikvision_compatible_path():
    assert build_rtsp_url(
        "hikrobot", "10.0.0.7", channel=1, profile="main",
    ) == "rtsp://10.0.0.7:554/Streaming/Channels/101"


def test_credentials_are_percent_encoded():
    url = build_rtsp_url(
        "hikvision", "10.0.0.5", channel=1, profile="main",
        username="admin@site", password="p@ss/word",
    )

    assert "admin%40site:p%40ss%2Fword@" in url


def test_custom_port_is_used():
    url = build_rtsp_url("dahua", "10.0.0.6", port=8554, channel=1)
    assert url.startswith("rtsp://10.0.0.6:8554/")


def test_invalid_vendor_channel_profile_and_port_rejected():
    with pytest.raises(ValueError, match="vendor"):
        build_rtsp_url("unknown", "10.0.0.5")
    with pytest.raises(ValueError, match="channel"):
        build_rtsp_url("hikvision", "10.0.0.5", channel=0)
    with pytest.raises(ValueError, match="profile"):
        build_rtsp_url("hikvision", "10.0.0.5", profile="mid")
    with pytest.raises(ValueError, match="port"):
        build_rtsp_url("hikvision", "10.0.0.5", port=70000)
    with pytest.raises(ValueError, match="host"):
        build_rtsp_url("hikvision", "")


def test_parse_vendor_uri_builds_rtsp_source_and_redacts_label():
    source = CameraSource.parse(
        "hikvision://admin:secret@10.0.0.5:8554/2/sub"
    )

    assert source.kind == "stream"
    assert source.open_value == (
        "rtsp://admin:secret@10.0.0.5:8554/Streaming/Channels/202"
    )
    assert source.label == (
        "stream:rtsp://10.0.0.5:8554/Streaming/Channels/202"
    )
    assert "secret" not in source.label


def test_parse_vendor_uri_defaults_to_channel_one_main():
    source = CameraSource.parse("dahua://10.0.0.6")

    assert source.open_value == (
        "rtsp://10.0.0.6:554/cam/realmonitor?channel=1&subtype=0"
    )


def test_parse_vendor_uri_decodes_encoded_credentials():
    source = CameraSource.parse(
        "dahua://admin%40site:p%40ss@10.0.0.6/1/main"
    )

    assert "admin%40site:p%40ss@" in source.open_value


def test_parse_vendor_uri_rejects_invalid_path():
    with pytest.raises(ValueError, match="profile"):
        CameraSource.parse("hikvision://10.0.0.5/1/mid")
    with pytest.raises(ValueError, match="channel|invalid"):
        CameraSource.parse("hikvision://10.0.0.5/not-a-number")


def test_multi_camera_accepts_mixed_device_and_vendor_uri(monkeypatch):
    from unittest.mock import patch

    from backend.camera.multi_camera import MultiCameraManager

    manager = MultiCameraManager()
    with patch("backend.camera.multi_camera.settings") as mock_settings:
        mock_settings.camera_devices = "0,hikvision://admin:secret@10.0.0.5/2/sub"
        sources = manager._parse_sources()

    assert [source.kind for _, source in sources] == ["device", "stream"]
    assert sources[1][1].open_value.endswith("/Streaming/Channels/202")
    assert "secret" not in sources[1][1].label


def test_settings_validates_rtsp_transport(monkeypatch):
    from backend.config import Settings

    monkeypatch.setenv("SOP_CAMERA_RTSP_TRANSPORT", "tcp")
    assert Settings().camera_rtsp_transport == "tcp"

    monkeypatch.setenv("SOP_CAMERA_RTSP_TRANSPORT", "carrier-pigeon")
    with pytest.raises(ValueError):
        Settings()


def test_capture_sets_ffmpeg_rtsp_options(monkeypatch):
    from backend.camera import capture

    calls = []

    class FakeCapture:
        def isOpened(self):
            return True

        def set(self, *_args):
            return True

        def read(self):
            return False, None

        def release(self):
            return None

    monkeypatch.setattr(
        capture.cv2, "VideoCapture", lambda value: calls.append(value) or FakeCapture()
    )
    monkeypatch.setattr(capture.settings, "camera_enabled", True)
    monkeypatch.setattr(capture.settings, "camera_rtsp_transport", "tcp")
    monkeypatch.setattr(capture.settings, "camera_rtsp_open_timeout_seconds", 10.0)
    monkeypatch.setenv("OPENCV_FFMPEG_CAPTURE_OPTIONS", "")

    camera = capture.CameraCapture(device="rtsp://camera.local/live")
    assert camera.start() is True
    camera.stop()

    import os

    assert os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] == (
        "rtsp_transport;tcp|stimeout;10000000|rw_timeout;10000000"
    )
    assert calls == ["rtsp://camera.local/live"]


def test_capture_disabled_by_configuration(monkeypatch):
    from backend.camera import capture

    calls = []
    monkeypatch.setattr(
        capture.cv2, "VideoCapture", lambda value: calls.append(value)
    )
    monkeypatch.setattr(capture.settings, "camera_enabled", False)

    camera = capture.CameraCapture(device=0)

    assert camera.start() is False
    assert calls == []
