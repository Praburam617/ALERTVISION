import time
import pytest
from src.video.monitor_camera import MonitorCameraManager, make_camera

def test_camera_manager_singleton():
    cam1 = make_camera()
    cam2 = make_camera()
    assert cam1 is cam2

def test_camera_manager_lifecycle(monkeypatch):
    # Mock VideoStream and Pipeline to avoid real hardware access during unit tests
    class MockStream:
        def start(self):
            return self
        def stop(self):
            pass
        def read(self):
            return (None, 0)
        @property
        def failed(self):
            return False

    class MockPipeline:
        def process(self, frame):
            class Res:
                detections = []
                faces = []
                yolo_ms = 1.0
                face_ms = 1.0
            return Res()

    monkeypatch.setattr("src.video.monitor_camera.VideoStream", MockStream)
    monkeypatch.setattr("src.video.monitor_camera.Pipeline", MockPipeline)

    manager = MonitorCameraManager()
    assert not manager.is_running()

    manager.start()
    assert manager.is_running()

    time.sleep(0.1)
    manager.stop()
    assert not manager.is_running()