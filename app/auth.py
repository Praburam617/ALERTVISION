"""Authentication and Role-Based Access Control (RBAC) for AlertVision 2.0.

Supports:
- Email/password authentication using Argon2
- Role-based permissions (admin, security_officer, viewer)
- Session authentication with secure cookie handling
- Backward-compatible Bearer / X-Admin-Token headers for legacy CLI scripts & tests
"""
import hashlib
import hmac
from functools import wraps
from typing import Any, Dict, List, Optional

from flask import current_app, redirect, request, session, url_for

from .errors import ApiError


def token_matches(supplied: Any, expected: Any) -> bool:
    if not supplied or not expected:
        return False
    return hmac.compare_digest(str(supplied).encode("utf-8"), str(expected).encode("utf-8"))


def admin_fingerprint(token: str) -> str:
    return hashlib.sha256(("alertvision:" + token).encode("utf-8")).hexdigest()[:32]


def get_current_user() -> Optional[Dict[str, Any]]:
    """Return user dict from session if authenticated, else None."""
    user = session.get("user")
    if isinstance(user, dict) and user.get("id") and user.get("role"):
        return user
    return None


def is_authenticated() -> bool:
    return get_current_user() is not None or is_admin()


def is_admin() -> bool:
    """Return True if request is made by an Admin (via token, session fingerprint, or user role)."""
    expected = current_app.config.get("ADMIN_TOKEN")
    header = request.headers.get("Authorization", "")
    supplied = header[7:].strip() if header.lower().startswith("bearer ") else request.headers.get("X-Admin-Token", "")
    if expected and token_matches(supplied, expected):
        return True
    
    stored = session.get("admin")
    if expected and isinstance(stored, str) and hmac.compare_digest(stored, admin_fingerprint(expected)):
        return True

    user = get_current_user()
    if user and user.get("role") == "admin":
        return True

    return False


def login_user(user: Dict[str, Any]):
    """Set user session."""
    session.clear()
    session["user"] = {
        "id": user["id"],
        "email": user["email"],
        "full_name": user["full_name"],
        "role": user["role"],
    }
    # Also set legacy admin fingerprint if user is admin
    if user["role"] == "admin":
        expected = current_app.config.get("ADMIN_TOKEN")
        if expected:
            session["admin"] = admin_fingerprint(expected)


def logout_user():
    """Clear session."""
    session.clear()


def login_required(view):
    """Enforce login for both UI and API routes."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_authenticated():
            if request.is_json or request.path.startswith("/api/"):
                raise ApiError(401, "unauthorized", "Authentication required.", headers={"WWW-Authenticate": "Bearer"})
            return redirect(url_for("auth_routes.login_page", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def roles_required(*allowed_roles: str):
    """Decorator to require one of the specified roles."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not is_authenticated():
                if request.is_json or request.path.startswith("/api/"):
                    raise ApiError(401, "unauthorized", "Authentication required.", headers={"WWW-Authenticate": "Bearer"})
                return redirect(url_for("auth_routes.login_page", next=request.path))

            user = get_current_user()
            user_role = user.get("role") if user else None
            # If logged in via legacy admin token/session, treat as admin
            if not user_role and is_admin():
                user_role = "admin"

            if user_role not in allowed_roles:
                if request.is_json or request.path.startswith("/api/"):
                    raise ApiError(403, "forbidden", f"Requires one of roles: {', '.join(allowed_roles)}")
                from flask import render_template
                return render_template("errors/403.html"), 403

            return view(*args, **kwargs)
        return wrapper
    return decorator


def admin_required(view):
    """Backward-compatible admin requirement decorator."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_admin():
            if not current_app.config.get("ADMIN_TOKEN") and not get_current_user():
                raise ApiError(403, "admin_not_configured", "Admin access is not configured on this server.")
            raise ApiError(401, "unauthorized", "Admin credentials required.", headers={"WWW-Authenticate": "Bearer"})
        return view(*args, **kwargs)
    return wrapper
