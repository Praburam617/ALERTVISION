"""Validated JSON settings store with versioning and atomic writes."""
import json
import logging
import os
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("alertvision.settings")

DEFAULTS = {
    "FACE_ONLY_WHEN_PERSON_SEEN": False,
    "DETECT_EVERY_N_FRAMES": 2,
    "FACE_EVERY_N_FRAMES": 3,
    "YOLO_IMAGE_SIZE": 320,
}


class SettingsValidationError(Exception):
    def __init__(self, errors):
        super().__init__("invalid settings")
        self.errors = errors


def _check(key, value):
    """Return an error string, or None when the value is valid."""
    if key == "FACE_ONLY_WHEN_PERSON_SEEN":
        return None if isinstance(value, bool) else "must be true or false"
    if isinstance(value, bool) or not isinstance(value, int):
        return "must be an integer"
    if key in ("DETECT_EVERY_N_FRAMES", "FACE_EVERY_N_FRAMES"):
        return None if 1 <= value <= 30 else "must be between 1 and 30"
    if key == "YOLO_IMAGE_SIZE":
        if not 32 <= value <= 1280:
            return "must be between 32 and 1280"
        if value % 32:
            return "must be a multiple of 32"
        return None
    return "unknown setting"


def _now():
    return datetime.now(timezone.utc).isoformat()


class SettingsStore:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._values = dict(DEFAULTS)
        self._version = 1
        self._updated_at = _now()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            self._load()
        else:
            self._write(self._values, self._version, self._updated_at)

    # ---- persistence ----
    def _load(self):
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or not isinstance(raw.get("values"), dict):
                raise ValueError("unexpected structure")
        except (OSError, ValueError) as exc:
            backup = self.path.with_name("%s.corrupt-%d" % (self.path.name, int(time.time())))
            try:
                os.replace(str(self.path), str(backup))
            except OSError:
                pass
            log.error("settings file unreadable (%s); using defaults, old file kept as %s",
                      type(exc).__name__, backup.name)
            self._write(self._values, self._version, self._updated_at)
            return
        values = dict(DEFAULTS)
        for key, value in raw["values"].items():
            if key in DEFAULTS and _check(key, value) is None:
                values[key] = value
            else:
                log.warning("ignoring invalid stored setting %r", key)
        version = raw.get("version")
        self._version = version if isinstance(version, int) and not isinstance(version, bool) and version >= 1 else 1
        updated = raw.get("updated_at")
        self._updated_at = updated if isinstance(updated, str) else _now()
        self._values = values

    def _write(self, values, version, updated_at):
        payload = {"version": version, "updated_at": updated_at, "values": values}
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), prefix=self.path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, str(self.path))
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    # ---- public API ----
    def snapshot(self):
        with self._lock:
            return dict(self._values)

    def info(self):
        with self._lock:
            return {"version": self._version, "last_changed": self._updated_at}

    def update(self, changes):
        """Apply a partial update atomically. Returns True when anything changed."""
        if not isinstance(changes, dict):
            raise SettingsValidationError({"_body": "must be an object"})
        errors = {}
        for key, value in changes.items():
            if key not in DEFAULTS:
                errors[str(key)] = "unknown setting"
                continue
            problem = _check(key, value)
            if problem:
                errors[key] = problem
        if errors:
            raise SettingsValidationError(errors)
        with self._lock:
            new_values = dict(self._values)
            new_values.update(changes)
            if new_values == self._values:
                return False
            version, updated_at = self._version + 1, _now()
            self._write(new_values, version, updated_at)  # persist first; memory only on success
            self._values, self._version, self._updated_at = new_values, version, updated_at
            return True
