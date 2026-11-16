import threading
import time

import pytest

from app.camera_service import SimulatedCamera, load_camera_factory

RESTART = "/api/admin/camera/restart"
STATUS = "/api/admin/camera"


class FakeCam:
    def __init__(self, rec, settings):
        self.rec, self.settings, self.running = rec, settings, False
        self.fps, self.latency_ms = 12.5, 40

    def start(self):
        if self.rec.fail_next_start:
            self.rec.fail_next_start = False
            raise RuntimeError("camera busy: rtsp://user:pw@cam")
        self.running = True

    def stop(self):
        if self.rec.fail_stop:
            raise RuntimeError("stop failed")
        self.running = False

    def is_running(self):
        return self.running


class Recorder:
    def __init__(self):
        self.calls, self.cameras = [], []
        self.fail_next_start = False
        self.fail_stop = False

    def __call__(self, settings):
        cam = FakeCam(self, settings)
        self.calls.append(dict(settings))
        self.cameras.append(cam)
        return cam


@pytest.fixture
def rec():
    return Recorder()


@pytest.fixture
def cam_app(app_factory, rec):
    return app_factory(CAMERA_FACTORY=rec)


def test_requires_auth(client):
    assert client.post(RESTART).status_code == 401
    assert client.get(STATUS).status_code == 401


def test_default_simulated_camera_restart(client, auth):
    assert client.get(STATUS, headers=auth).get_json()["status"] == "stopped"
    r = client.post(RESTART, headers=auth)
    assert r.status_code == 200 and r.get_json()["status"] == "running"


def test_restart_success_payload(cam_app, rec, auth):
    c = cam_app.test_client()
    body = c.post(RESTART, headers=auth).get_json()
    assert body["status"] == "running" and body["restart_count"] == 1
    assert body["last_restart"] and body["fps"] == 12.5 and body["latency_ms"] == 40
    assert len(rec.calls) == 1


def test_restart_uses_current_settings(cam_app, rec, auth):
    c = cam_app.test_client()
    c.patch("/api/admin/settings", json={"DETECT_EVERY_N_FRAMES": 5}, headers=auth)
    c.post(RESTART, headers=auth)
    assert rec.calls[-1]["DETECT_EVERY_N_FRAMES"] == 5


def test_restart_stops_old_camera(cam_app, rec, auth):
    c = cam_app.test_client()
    c.post(RESTART, headers=auth)
    c.post(RESTART, headers=auth)
    assert rec.cameras[0].running is False and rec.cameras[1].running is True
    assert c.get(STATUS, headers=auth).get_json()["restart_count"] == 2


def test_cooldown_blocks_rapid_restarts(app_factory, rec, auth):
    app = app_factory(CAMERA_FACTORY=rec, CAMERA_RESTART_COOLDOWN=60.0)
    c = app.test_client()
    assert c.post(RESTART, headers=auth).status_code == 200
    r = c.post(RESTART, headers=auth)
    assert r.status_code == 429
    assert r.get_json()["error"] == "restart_cooldown"
    assert int(r.headers["Retry-After"]) >= 1
    assert len(rec.calls) == 1


def test_cooldown_expires(app_factory, rec, auth):
    app = app_factory(CAMERA_FACTORY=rec, CAMERA_RESTART_COOLDOWN=0.2)
    c = app.test_client()
    assert c.post(RESTART, headers=auth).status_code == 200
    time.sleep(0.3)
    assert c.post(RESTART, headers=auth).status_code == 200


def test_start_failure_is_500_without_leaking_details_and_recovers(cam_app, rec, auth):
    c = cam_app.test_client()
    rec.fail_next_start = True
    r = c.post(RESTART, headers=auth)
    assert r.status_code == 500 and r.get_json()["error"] == "camera_start_failed"
    assert "rtsp" not in r.get_data(as_text=True) and "busy" not in r.get_data(as_text=True)
    status = c.get(STATUS, headers=auth).get_json()
    assert status["status"] == "error" and status["last_error"] == "RuntimeError"
    assert c.post(RESTART, headers=auth).get_json()["status"] == "running"


def test_failure_details_not_in_logs(app_factory, rec, auth):
    from tests.conftest import read_log
    app = app_factory(CAMERA_FACTORY=rec)
    rec.fail_next_start = True
    app.test_client().post(RESTART, headers=auth)
    assert "user:pw" not in read_log(app)


def test_stop_failure_does_not_block_restart(cam_app, rec, auth):
    c = cam_app.test_client()
    c.post(RESTART, headers=auth)
    rec.fail_stop = True
    r = c.post(RESTART, headers=auth)
    assert r.status_code == 200 and r.get_json()["restart_count"] == 2


def test_concurrent_restarts_are_serialised(cam_app, rec, auth):
    results = []

    def worker():
        results.append(cam_app.test_client().post(RESTART, headers=auth).status_code)

    threads = [threading.Thread(target=worker) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results == [200] * 6
    assert len(rec.calls) == 6
    assert sum(cam.running for cam in rec.cameras) == 1


def test_health_reflects_camera(cam_app, auth):
    c = cam_app.test_client()
    h = c.get("/healthz").get_json()
    assert h["camera"] == "fail" and h["status"] == "degraded" and h["db"] == "ok"
    c.post(RESTART, headers=auth)
    assert c.get("/healthz").get_json() == {"status": "ok", "db": "ok", "camera": "ok"}


def test_autostart(app_factory, rec):
    app = app_factory(CAMERA_FACTORY=rec, CAMERA_AUTOSTART=True)
    assert app.extensions["alertvision"].camera.is_running()
    assert app.test_client().get("/healthz").get_json()["camera"] == "ok"


def test_metrics_show_camera_after_restart(cam_app, auth):
    c = cam_app.test_client()
    c.post(RESTART, headers=auth)
    cam = c.get("/api/metrics", headers=auth).get_json()["camera"]
    assert cam["status"] == "running" and cam["fps"] == 12.5 and cam["last_restart"]


def test_load_camera_factory():
    assert load_camera_factory(None) is SimulatedCamera
    assert load_camera_factory("app.camera_service:SimulatedCamera") is SimulatedCamera
    f = lambda s: None  # noqa: E731
    assert load_camera_factory(f) is f
    for bad in ("no.such.module:thing", "nocolon", "app.camera_service:Missing", 42):
        with pytest.raises(RuntimeError):
            load_camera_factory(bad)


def test_bad_factory_fails_app_startup(app_factory):
    with pytest.raises(RuntimeError):
        app_factory(CAMERA_FACTORY="no.such.module:thing")
