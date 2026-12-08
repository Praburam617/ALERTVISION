"""Central configuration. Everything comes from environment variables."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
VALID_ENVS = ("development", "testing", "production")


def _env_int(name, default):
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        raise RuntimeError("%s must be an integer, got %r" % (name, raw))


def _env_float(name, default):
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        raise RuntimeError("%s must be a number, got %r" % (name, raw))


def _env_bool(name, default):
    raw = os.environ.get(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off", ""):
        return False
    raise RuntimeError("%s must be true/false, got %r" % (name, raw))


def build_config(env_name=None):
    env_name = (env_name or os.environ.get("APP_ENV") or "development").strip().lower()
    if env_name not in VALID_ENVS:
        raise RuntimeError("APP_ENV must be one of %s, got %r" % (VALID_ENVS, env_name))

    data_dir = Path(os.environ.get("DATA_DIR") or BASE_DIR / "data")
    log_dir = Path(os.environ.get("LOG_DIR") or BASE_DIR / "logs")
    secret = os.environ.get("SECRET_KEY") or None
    if secret is None and env_name != "production":
        secret = secrets.token_hex(32)  # dev/test only: sessions reset on restart

    return {
        "ENV_NAME": env_name,
        "TESTING": env_name == "testing",
        "DEBUG": env_name == "development" and _env_bool("FLASK_DEBUG", False),
        "SECRET_KEY": secret,
        "ADMIN_TOKEN": os.environ.get("ADMIN_TOKEN") or None,
        "DATA_DIR": str(data_dir),
        "DATABASE_PATH": str(data_dir / "alertvision.db"),
        "SETTINGS_PATH": str(data_dir / "settings.json"),
        "LOG_DIR": str(log_dir),
        "LOG_FILE": str(log_dir / "alertvision.log"),
        "LOG_LEVEL": (os.environ.get("LOG_LEVEL") or "INFO").upper(),
        "LOG_MAX_BYTES": _env_int("LOG_MAX_BYTES", 5 * 1024 * 1024),
        "LOG_BACKUP_COUNT": _env_int("LOG_BACKUP_COUNT", 5),
        "REQUEST_LOG_SKIP_PATHS": ("/healthz",),
        "CAMERA_FACTORY": os.environ.get("CAMERA_FACTORY") or None,
        "CAMERA_AUTOSTART": _env_bool("CAMERA_AUTOSTART", False),
        "CAMERA_RESTART_COOLDOWN": _env_float("CAMERA_RESTART_COOLDOWN", 5.0),
        "DASHBOARD_REFRESH_SECONDS": _env_int("DASHBOARD_REFRESH_SECONDS", 30),
        "MAX_CONTENT_LENGTH": _env_int("MAX_CONTENT_LENGTH", 50 * 1024 * 1024),
        "MAX_API_BODY_BYTES": _env_int("MAX_API_BODY_BYTES", 64 * 1024),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Strict",
        "SESSION_COOKIE_SECURE": _env_bool("SESSION_COOKIE_SECURE", False),
    }


def validate_config(cfg):
    """Refuse to start in production with unsafe settings."""
    if cfg.get("ENV_NAME") != "production":
        return
    problems = []
    if not cfg.get("SECRET_KEY") or len(str(cfg["SECRET_KEY"])) < 16:
        problems.append("SECRET_KEY must be set (16+ chars)")
    if not cfg.get("ADMIN_TOKEN") or len(str(cfg["ADMIN_TOKEN"])) < 16:
        problems.append("ADMIN_TOKEN must be set (16+ chars)")
    if cfg.get("DEBUG"):
        problems.append("DEBUG must be off")
    if problems:
        raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))
