"""AlertVision Stage 7: operations dashboard, /healthz and /api/metrics.

Self-contained Flask blueprint. It never touches your models directly; your
app.py supplies small provider functions (see README_STAGE7.md).
"""
import hmac
import logging
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, current_app, jsonify, render_template, request

dashboard_bp = Blueprint("dashboard", __name__, template_folder="templates")

_PROCESS_START = time.time()
_error_counter = None

CAMERA_KEYS = ("status", "last_restart", "fps", "latency_ms", "uptime_seconds")
IDENTITY_KEYS = ("total", "anonymised", "deleted")
SETTINGS_KEYS = ("version", "last_changed")


# --------------------------------------------------------------------------
# Error counter (counts ERROR+ log records, no message content is stored)
# --------------------------------------------------------------------------
class ErrorCounter(logging.Handler):
    def __init__(self, maxlen=10000):
        super().__init__(level=logging.ERROR)
        self._events = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def emit(self, record):
        with self._lock:
            self._events.append(record.created)

    def count_since(self, seconds):
        cutoff = time.time() - seconds
        with self._lock:
            return sum(1 for t in self._events if t >= cutoff)


def install_error_counter(logger=None):
    """Attach the counter to the root logger (idempotent)."""
    global _error_counter
    if _error_counter is None:
        _error_counter = ErrorCounter()
    target = logger or logging.getLogger()
    if _error_counter not in target.handlers:
        target.addHandler(_error_counter)
    return _error_counter


def uninstall_error_counter(logger=None):
    global _error_counter
    target = logger or logging.getLogger()
    if _error_counter is not None:
        target.removeHandler(_error_counter)
    _error_counter = None


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _to_dt(value):
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value)
        except ValueError:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return None


def _jsonable(value):
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _pick(data, keys):
    if not isinstance(data, dict):
        return {}
    return {k: _jsonable(data[k]) for k in keys if k in data}


def _call(name):
    """Run a provider; one failing provider never breaks the endpoint."""
    fn = current_app.config.get("DASHBOARD_PROVIDERS", {}).get(name)
    if fn is None:
        return None, "not_configured"
    try:
        return fn(), "ok"
    except Exception:
        current_app.logger.warning("dashboard provider %s failed", name, exc_info=True)
        return None, "error"


def hourly_alert_counts(timestamps, now, hours=24):
    """Bucket alert timestamps into `hours` hourly buckets ending at `now`."""
    start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=hours - 1)
    counts = [0] * hours
    latest = None
    for item in timestamps or []:
        dt = _to_dt(item)
        if dt is None:
            continue
        if latest is None or dt > latest:
            latest = dt
        idx = int((dt - start).total_seconds() // 3600)
        if 0 <= idx < hours:
            counts[idx] += 1
    labels = [(start + timedelta(hours=i)).isoformat() for i in range(hours)]
    return labels, counts, latest


def collect_metrics(now=None):
    now = now or datetime.now(timezone.utc)
    sources = {}

    camera, sources["camera"] = _call("camera_status")
    alerts, sources["alerts"] = _call("alerts")
    identities, sources["identities"] = _call("identities")
    settings, sources["settings"] = _call("settings")

    try:
        labels, counts, latest = hourly_alert_counts(alerts if isinstance(alerts, (list, tuple)) else [], now)
    except Exception:
        current_app.logger.warning("alert bucketing failed", exc_info=True)
        labels, counts, latest = hourly_alert_counts([], now)
        sources["alerts"] = "error"

    return {
        "generated_at": now.isoformat(),
        "app_uptime_seconds": int(time.time() - _PROCESS_START),
        "camera": _pick(camera, CAMERA_KEYS),
        "alerts": {
            "last_24h": sum(counts),
            "last_alert": latest.isoformat() if latest else None,
            "hourly": {"labels": labels, "counts": counts},
        },
        "identities": _pick(identities, IDENTITY_KEYS),
        "errors_24h": _error_counter.count_since(86400) if _error_counter else None,
        "settings": _pick(settings, SETTINGS_KEYS),
        "sources": sources,
    }


# --------------------------------------------------------------------------
# Access control
# --------------------------------------------------------------------------
def _authorized():
    check = current_app.config.get("DASHBOARD_ACCESS_CHECK")
    if callable(check):
        try:
            if check():
                return True
        except Exception:
            current_app.logger.warning("dashboard access check failed", exc_info=True)
    token = current_app.config.get("DASHBOARD_TOKEN")
    if token:
        supplied = request.headers.get("X-Dashboard-Token", "")
        return hmac.compare_digest(supplied.encode("utf-8"), str(token).encode("utf-8"))
    if callable(check):
        return False
    # Nothing configured: open only in testing/debug, closed in production.
    return bool(current_app.testing or current_app.debug)


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
def _probe(name):
    fn = current_app.config.get("DASHBOARD_PROVIDERS", {}).get(name)
    if fn is None:
        return "unknown"
    try:
        return "ok" if fn() else "fail"
    except Exception:
        current_app.logger.warning("health probe %s failed", name, exc_info=True)
        return "fail"


@dashboard_bp.route("/healthz")
def healthz():
    db = _probe("health_db")
    camera = _probe("health_camera")
    if db == "fail":
        status, code = "fail", 503
    elif camera == "fail":
        status, code = "degraded", 200
    else:
        status, code = "ok", 200
    resp = jsonify({"status": status, "db": db, "camera": camera})
    resp.status_code = code
    resp.headers["Cache-Control"] = "no-store"
    return resp


@dashboard_bp.route("/api/metrics")
def api_metrics():
    if not _authorized():
        return jsonify({"error": "forbidden"}), 403
    resp = jsonify(collect_metrics())
    resp.headers["Cache-Control"] = "no-store"
    return resp


@dashboard_bp.route("/dashboard")
def dashboard():
    if not _authorized():
        abort(403)
    refresh = current_app.config.get("DASHBOARD_REFRESH_SECONDS", 30)
    resp = current_app.make_response(
        render_template("alertvision_dashboard.html", refresh_seconds=max(5, int(refresh)))
    )
    resp.headers["Cache-Control"] = "no-store"
    return resp
