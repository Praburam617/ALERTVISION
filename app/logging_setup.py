"""Python logging: rotating file + console, request-id aware, secrets redacted."""
import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import g, has_request_context

_TAG = "_alertvision_handler"
LOG_FORMAT = "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"

_SECRET_PAIR = re.compile(
    r"(?i)\b(authorization|x-admin-token|x-dashboard-token|token|password|passwd|secret|api[_-]?key)\b"
    r"(\s*[\"']?\s*[:=]\s*[\"']?)(bearer\s+)?([^\s,;\"'&}]+)"
)
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
# credentials embedded in URLs, e.g. rtsp://user:pass@192.168.1.10/stream
_URL_CREDS = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s@]+@")


def redact(text):
    text = _SECRET_PAIR.sub(lambda m: "%s%s***" % (m.group(1), m.group(2)), text)
    text = _BEARER.sub("Bearer ***", text)
    return _URL_CREDS.sub(r"\1***@", text)


class RedactingFormatter(logging.Formatter):
    def format(self, record):
        return redact(super().format(record))


class RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = g.get("request_id", "-") if has_request_context() else "-"
        return True


def shutdown_logging():
    """Remove (and close) handlers installed by configure_logging. Idempotent."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _TAG, False):
            root.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass


def configure_logging(config):
    shutdown_logging()
    level = getattr(logging, str(config.get("LOG_LEVEL", "INFO")).upper(), logging.INFO)
    log_file = Path(config["LOG_FILE"])
    log_file.parent.mkdir(parents=True, exist_ok=True)

    formatter = RedactingFormatter(LOG_FORMAT)
    file_handler = RotatingFileHandler(
        str(log_file),
        maxBytes=int(config.get("LOG_MAX_BYTES", 5 * 1024 * 1024)),
        backupCount=int(config.get("LOG_BACKUP_COUNT", 5)),
        encoding="utf-8",
    )
    console_handler = logging.StreamHandler()

    root = logging.getLogger()
    for handler in (file_handler, console_handler):
        handler.setLevel(level)
        handler.setFormatter(formatter)
        handler.addFilter(RequestIdFilter())
        setattr(handler, _TAG, True)
        root.addHandler(handler)
    root.setLevel(level)
    # werkzeug's access log prints full URLs (query strings can hold secrets);
    # our own request log (request_log.py) logs method/path/status only.
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
