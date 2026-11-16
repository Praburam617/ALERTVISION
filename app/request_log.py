"""Per-request id + one safe access-log line (no query string, no headers)."""
import logging
import re
import time
import uuid

from flask import g, request

log = logging.getLogger("alertvision.request")
_SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def init_request_logging(app):
    skip = tuple(app.config.get("REQUEST_LOG_SKIP_PATHS", ()))

    @app.before_request
    def _begin():
        incoming = request.headers.get("X-Request-ID", "")
        g.request_id = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex
        g._started = time.perf_counter()

    @app.after_request
    def _finish(response):
        request_id = g.get("request_id")
        if request_id:
            response.headers["X-Request-ID"] = request_id
        started = g.get("_started")
        if request.path not in skip and started is not None:
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            log.info("%s %s -> %s %.1fms", request.method, request.path, response.status_code, elapsed_ms)
        return response
