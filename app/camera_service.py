"""Camera lifecycle (start / restart) behind a tiny, pluggable interface.

A camera factory is any callable  factory(settings: dict) -> camera  where the
camera object has start(), stop(), is_running() and optionally fps / latency_ms.
Set CAMERA_FACTORY="your.module:your_callable" to plug in the real pipeline.
Without it, SimulatedCamera is used (state only, no video).
"""
import logging
import threading
import time
from datetime import datetime, timezone
from importlib import import_module

log = logging.getLogger("alertvision.camera")


class CameraError(Exception):
    pass


class CooldownError(Exception):
    def __init__(self, retry_after):
        super().__init__("restart cooldown")
        self.retry_after = retry_after


class SimulatedCamera:
    fps = None
    latency_ms = None

    def __init__(self, settings=None):
        self.settings = dict(settings or {})
        self._running = False

    def start(self):
        self._running = True

    def stop(self):
        self._running = False

    def is_running(self):
        return self._running


def load_camera_factory(spec):
    if spec is None:
        return SimulatedCamera
    if callable(spec):
        return spec
    if isinstance(spec, str) and ":" in spec:
        module_name, _, attr = spec.partition(":")
        try:
            return getattr(import_module(module_name), attr)
        except (ImportError, AttributeError) as exc:
            raise RuntimeError("CAMERA_FACTORY %r could not be loaded: %s" % (spec, exc))
    raise RuntimeError("CAMERA_FACTORY must be 'module:callable', got %r" % (spec,))


class CameraService:
    def __init__(self, factory, settings_provider, cooldown=5.0):
        self._factory = factory
        self._settings_provider = settings_provider
        self._cooldown = max(0.0, float(cooldown))
        self._lock = threading.RLock()
        self._camera = None
        self._last_restart = None
        self._last_restart_mono = None
        self._started_mono = None
        self._restart_count = 0
        self._error = None

    def _build_and_start(self):
        camera = self._factory(self._settings_provider())
        camera.start()
        return camera

    def start(self):
        with self._lock:
            if self.is_running():
                return
            try:
                self._camera = self._build_and_start()
            except Exception as exc:
                self._camera = None
                self._error = type(exc).__name__
                log.exception("camera start failed")
                raise CameraError("Camera failed to start") from exc
            self._started_mono = time.monotonic()
            self._error = None
            log.info("camera started")

    def restart(self):
        with self._lock:
            now = time.monotonic()
            if (self._cooldown > 0 and self._last_restart_mono is not None
                    and now - self._last_restart_mono < self._cooldown):
                raise CooldownError(self._cooldown - (now - self._last_restart_mono))
            self._last_restart_mono = now  # throttle failed attempts too
            old, self._camera = self._camera, None
            if old is not None:
                try:
                    old.stop()
                except Exception:
                    log.exception("stopping camera failed; continuing restart")
            try:
                new = self._build_and_start()
            except Exception as exc:
                self._error = type(exc).__name__
                log.exception("camera restart failed")
                raise CameraError("Camera failed to start") from exc
            self._camera = new
            self._error = None
            self._started_mono = now
            self._last_restart = datetime.now(timezone.utc)
            self._restart_count += 1
            log.info("camera restarted (count=%d)", self._restart_count)

    def is_running(self):
        with self._lock:
            camera = self._camera
        if camera is None:
            return False
        try:
            return bool(camera.is_running())
        except Exception:
            return False

    def status(self):
        with self._lock:
            camera = self._camera
            running = self.is_running()
            if running:
                state = "running"
            elif self._error:
                state = "error"
            else:
                state = "stopped"
            uptime = int(time.monotonic() - self._started_mono) if running and self._started_mono else None
            return {
                "status": state,
                "fps": getattr(camera, "fps", None),
                "latency_ms": getattr(camera, "latency_ms", None),
                "last_restart": self._last_restart.isoformat() if self._last_restart else None,
                "uptime_seconds": uptime,
                "restart_count": self._restart_count,
                "last_error": self._error,
            }
