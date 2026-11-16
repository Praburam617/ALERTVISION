"""Authentication routes for AlertVision 2.0."""
import logging
from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for

from ..auth import get_current_user, login_user, logout_user
from ..database import verify_password
from ..errors import ApiError
from ..extensions import services

auth_bp = Blueprint("auth_routes", __name__)
log = logging.getLogger("alertvision.auth")


@auth_bp.get("/login")
def login_page():
    if get_current_user():
        return redirect(url_for("views.dashboard_page"))
    return render_template("login.html")


@auth_bp.post("/login")
def login_submit():
    limiter = services().login_limiter
    key = request.remote_addr or "unknown"
    if limiter.blocked(key):
        raise ApiError(429, "too_many_attempts", "Too many failed login attempts. Please wait.",
                       headers={"Retry-After": str(int(limiter.window))})

    data = request.get_json(silent=True) if request.is_json else request.form
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        if request.is_json:
            raise ApiError(400, "invalid_input", "Email and password are required.")
        return render_template("login.html", error="Email and password are required.", email=email), 400

    db = services().db
    user = db.get_user_by_email(email)

    if not user or not user["is_active"] or not verify_password(user["password_hash"], password):
        limiter.record(key)
        db.log_audit(email, "LOGIN_FAILED", "Invalid credentials or inactive account", request.remote_addr)
        log.warning("Login failed for email: %s from IP: %s", email, key)
        if request.is_json:
            raise ApiError(401, "unauthorized", "Invalid email or password.")
        return render_template("login.html", error="Invalid email or password.", email=email), 401

    limiter.reset(key)
    login_user(user)
    db.record_login(user["id"])
    db.log_audit(user["email"], "LOGIN_SUCCESS", f"Role: {user['role']}", request.remote_addr)
    log.info("User logged in successfully: %s (%s)", user["email"], user["role"])

    if request.is_json:
        return jsonify({
            "ok": True,
            "user": {
                "id": user["id"],
                "email": user["email"],
                "full_name": user["full_name"],
                "role": user["role"],
            },
        })

    next_url = request.args.get("next") or url_for("views.dashboard_page")
    # Prevent open redirect
    if not next_url.startswith("/"):
        next_url = url_for("views.dashboard_page")
    return redirect(next_url)


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    user = get_current_user()
    if user:
        services().db.log_audit(user["email"], "LOGOUT", None, request.remote_addr)
    logout_user()
    if request.is_json:
        return jsonify({"ok": True})
    return redirect(url_for("auth_routes.login_page"))


@auth_bp.get("/api/auth/me")
def current_user_api():
    user = get_current_user()
    if not user:
        raise ApiError(401, "unauthorized", "Not logged in.")
    return jsonify({"user": user})
