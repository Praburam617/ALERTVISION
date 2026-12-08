"""Service objects shared by the whole app (one instance per Flask app)."""
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from flask import current_app

from .camera_service import CameraService, load_camera_factory
from .database import Database
from .identity_store import IdentityStore
from .notification_service import NotificationService
from .settings_store import SettingsStore


class AttemptLimiter:
    """Tiny in-memory limiter for failed logins."""

    def __init__(self, max_attempts=10, window=60.0):
        self.max_attempts = max_attempts
        self.window = window
        self._hits = {}
        self._lock = threading.Lock()

    def _purge(self, key, now):
        hits = self._hits.get(key)
        if hits is None:
            return deque()
        while hits and now - hits[0] > self.window:
            hits.popleft()
        return hits

    def blocked(self, key):
        with self._lock:
            return len(self._purge(key, time.monotonic())) >= self.max_attempts

    def record(self, key):
        with self._lock:
            now = time.monotonic()
            hits = self._purge(key, now)
            hits.append(now)
            self._hits[key] = hits

    def reset(self, key):
        with self._lock:
            self._hits.pop(key, None)


class AlertLog:
    """In-memory alert timestamps for the dashboard. Call record() when an alert fires."""

    def __init__(self, maxlen=50000):
        self._items = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def record(self, when=None):
        with self._lock:
            self._items.append(when or datetime.now(timezone.utc))

    def timestamps(self):
        with self._lock:
            return list(self._items)


@dataclass
class Services:
    identities: IdentityStore
    settings: SettingsStore
    camera: CameraService
    alerts: AlertLog
    login_limiter: AttemptLimiter
    db: Database
    engine: Any = None
    notifications: NotificationService = None
    email: Any = None


def init_extensions(app):
    cfg = app.config
    db = Database(cfg["DATABASE_PATH"], seed_test_credentials=bool(cfg.get("TESTING")))
    identities = IdentityStore(cfg["DATABASE_PATH"])
    settings = SettingsStore(cfg["SETTINGS_PATH"])
    camera = CameraService(
        load_camera_factory(cfg.get("CAMERA_FACTORY")),
        settings.snapshot,
        cooldown=cfg.get("CAMERA_RESTART_COOLDOWN", 5.0),
    )
    from .surveillance_engine import SurveillanceEngine
    from .email_service import EmailService
    engine = SurveillanceEngine()
    email_service = EmailService(db=db)
    notifications = NotificationService(db=db, email_service=email_service)

    svc = Services(identities, settings, camera, AlertLog(), AttemptLimiter(), db, engine, notifications, email_service)
    app.extensions["alertvision"] = svc
    if cfg.get("CAMERA_AUTOSTART"):
        camera.start()
    return svc


def services() -> Services:
    return current_app.extensions["alertvision"]
