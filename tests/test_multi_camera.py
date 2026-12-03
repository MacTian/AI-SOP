"""Tests for multi-camera manager."""

from unittest.mock import MagicMock, patch
from backend.camera.multi_camera import MultiCameraManager
from backend.camera.source import CameraSource


def test_parse_sources_default():
    """Default single camera device."""
    mgr = MultiCameraManager()
    with patch("backend.camera.multi_camera.settings") as mock_settings:
        mock_settings.camera_devices = ""
        mock_settings.camera_device = 0
        sources = mgr._parse_sources()

    assert len(sources) == 1
    assert sources[0][0] == "camera-0"
    assert sources[0][1].kind == "device"
    assert sources[0][1].open_value == 0


def test_parse_sources_multi():
    """Multiple camera sources from config."""
    mgr = MultiCameraManager()
    with patch("backend.camera.multi_camera.settings") as mock_settings:
        mock_settings.camera_devices = "0,1,rtsp://camera.local/live"
        sources = mgr._parse_sources()

    assert [camera_id for camera_id, _ in sources] == [
        "camera-0",
        "camera-1",
        "camera-2",
    ]
    assert [source.kind for _, source in sources] == [
        "device",
        "device",
        "stream",
    ]


def test_parse_sources_whitespace():
    """Sources with whitespace."""
    mgr = MultiCameraManager()
    with patch("backend.camera.multi_camera.settings") as mock_settings:
        mock_settings.camera_devices = " 0 , 1 , 2 "
        sources = mgr._parse_sources()

    assert [source.open_value for _, source in sources] == [0, 1, 2]


def test_get_active_cameras_empty():
    """No cameras started."""
    mgr = MultiCameraManager()
    assert mgr.get_active_cameras() == []


def test_get_camera_none():
    """Getting camera that doesn't exist."""
    mgr = MultiCameraManager()
    assert mgr.get_camera("camera-99") is None


def test_get_engine_none():
    """Getting engine that doesn't exist."""
    mgr = MultiCameraManager()
    assert mgr.get_engine("camera-99") is None


def test_callback_set():
    """Setting and invoking callback."""
    mgr = MultiCameraManager()
    callback = MagicMock()
    mgr.set_callback(callback)

    # Simulate a detection result
    mock_result = MagicMock()
    mgr._on_result("camera-0", mock_result)
    callback.assert_called_once_with("camera-0", mock_result)


def test_callback_error_handling():
    """Callback errors should be caught."""
    mgr = MultiCameraManager()
    callback = MagicMock(side_effect=Exception("test error"))
    mgr.set_callback(callback)

    # Should not raise
    mgr._on_result("camera-0", MagicMock())


def test_stop_empty():
    """Stopping with no cameras should not raise."""
    mgr = MultiCameraManager()
    mgr.stop()  # Should not raise


def test_start_creates_one_detector_per_camera(monkeypatch):
    from backend.camera import multi_camera

    created_detectors = []

    class FakeDetector:
        def __init__(self):
            created_detectors.append(self)

    class FakeCamera:
        def __init__(self, device):
            self.source = CameraSource.parse(device)

        def start(self):
            return True

        def stop(self):
            return None

        def get_frame(self):
            return None

    class FakeEngine:
        def __init__(self, camera, detector, camera_id="default"):
            self.camera = camera
            self.detector = detector
            self.camera_id = camera_id

        def set_result_callback(self, _callback):
            return None

        def start(self):
            return None

        def stop(self):
            return None

        def get_annotated_frame(self):
            return None

    monkeypatch.setattr(
        multi_camera, "create_detector", lambda: FakeDetector()
    )
    monkeypatch.setattr(multi_camera, "CameraCapture", FakeCamera)
    monkeypatch.setattr(multi_camera, "InferenceEngine", FakeEngine)

    mgr = MultiCameraManager()
    with patch("backend.camera.multi_camera.settings") as mock_settings:
        mock_settings.camera_devices = "0,1"
        mock_settings.camera_device = 0
        results = mgr.start()

    assert results == {"camera-0": True, "camera-1": True}
    assert len(created_detectors) == 2
    assert len({id(engine.detector) for engine in mgr._engines.values()}) == 2
