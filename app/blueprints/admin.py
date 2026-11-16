"""Admin login, settings and camera control."""
import logging
import math

from flask import Blueprint, Response, current_app, jsonify, redirect, request, session

from ..auth import admin_fingerprint, admin_required, token_matches
from ..camera_service import CameraError, CooldownError
from ..errors import ApiError
from ..extensions import services
from ..settings_store import SettingsValidationError

bp = Blueprint("admin", __name__)
log = logging.getLogger("alertvision.admin")

LOGIN_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AlertVision admin login</title>
<style>body{font-family:system-ui,sans-serif;max-width:360px;margin:80px auto;padding:0 16px}
input,button{width:100%;padding:10px;margin-top:10px;font-size:16px;box-sizing:border-box}</style></head>
<body><h1>AlertVision admin</h1>
<form method="post" action="/admin/login">
<label for="token">Admin token</label>
<input id="token" name="token" type="password" autocomplete="current-password" required>
<button type="submit">Sign in</button></form></body></html>"""


# ---------------- login / logout ----------------
@bp.get("/admin/login")
def login_page():
    resp = Response(LOGIN_HTML, mimetype="text/html")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.post("/admin/login")
def login_submit():
    expected = current_app.config.get("ADMIN_TOKEN")
    if not expected:
        raise ApiError(403, "admin_not_configured", "Admin access is not configured on this server.")
    limiter = services().login_limiter
    key = request.remote_addr or "unknown"
    if limiter.blocked(key):
        raise ApiError(429, "too_many_attempts", "Too many failed attempts. Try again later.",
                       headers={"Retry-After": str(int(limiter.window))})
    data = request.get_json(silent=True) if request.is_json else None
    supplied = data.get("token") if isinstance(data, dict) else request.form.get("token", "")
    if not isinstance(supplied, str) or not token_matches(supplied, expected):
        limiter.record(key)
        log.warning("admin login failed")
        raise ApiError(401, "unauthorized", "Invalid credentials.")
    limiter.reset(key)
    session.clear()
    session["admin"] = admin_fingerprint(expected)
    log.info("admin login succeeded")
    if request.is_json:
        return jsonify({"ok": True})
    return redirect("/dashboard")


@bp.post("/admin/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


# ---------------- settings ----------------
def _settings_payload():
    store = services().settings
    info = store.info()
    return {"settings": store.snapshot(), "version": info["version"], "last_changed": info["last_changed"]}


@bp.get("/api/admin/settings")
@admin_required
def get_settings():
    return jsonify(_settings_payload())


@bp.route("/api/admin/settings", methods=["PUT", "PATCH"])
@admin_required
def update_settings():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "invalid_json", "Request body must be a JSON object.")
    try:
        changed = services().settings.update(body)
    except SettingsValidationError as exc:
        raise ApiError(400, "validation_error", "Invalid settings.", details=exc.errors)
    log.info("settings updated (changed=%s, keys=%s)", changed, sorted(body.keys()))
    payload = _settings_payload()
    payload["changed"] = changed
    payload["applies_on_camera_restart"] = changed
    return jsonify(payload)


# ---------------- camera ----------------
@bp.get("/api/admin/camera")
@admin_required
def camera_status():
    return jsonify(services().camera.status())


@bp.post("/api/admin/camera/restart")
@admin_required
def camera_restart():
    camera = services().camera
    try:
        camera.restart()
    except CooldownError as exc:
        retry = max(1, math.ceil(exc.retry_after))
        raise ApiError(429, "restart_cooldown", "Camera was restarted very recently.",
                       details={"retry_after_seconds": retry}, headers={"Retry-After": str(retry)})
    except CameraError:
        raise ApiError(500, "camera_start_failed", "Camera failed to start. See server logs.")
    return jsonify(camera.status())
