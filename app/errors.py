"""JSON error handling. Clients never see stack traces or internal messages."""
import logging

from flask import g, jsonify, request
from werkzeug.exceptions import HTTPException

log = logging.getLogger("alertvision.errors")


class ApiError(Exception):
    def __init__(self, status, code, message, details=None, headers=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers or {}


def _body(code, message, details=None):
    body = {"error": code, "message": message, "request_id": getattr(g, "request_id", None)}
    if details is not None:
        body["details"] = details
    return body


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def handle_api_error(exc):
        resp = jsonify(_body(exc.code, exc.message, exc.details))
        resp.status_code = exc.status
        for key, value in exc.headers.items():
            resp.headers[key] = value
        return resp

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc):
        code = (exc.name or "error").lower().replace(" ", "_")
        if exc.code and exc.code >= 500:
            log.error("HTTP %s on %s %s", exc.code, request.method, request.path)
        resp = jsonify(_body(code, exc.description))
        resp.status_code = exc.code or 500
        for key, value in exc.get_headers():
            if key.lower() not in ("content-type", "content-length"):
                resp.headers[key] = value
        return resp

    @app.errorhandler(Exception)
    def handle_unexpected(exc):
        log.exception("Unhandled exception on %s %s", request.method, request.path)
        resp = jsonify(_body("internal_server_error", "An internal error occurred."))
        resp.status_code = 500
        return resp
