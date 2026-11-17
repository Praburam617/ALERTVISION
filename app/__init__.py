"""AlertVision web application factory."""
from pathlib import Path

from flask import Flask

from .auth import is_admin
from .blueprints import register_blueprints
from .config import build_config, validate_config
from .errors import register_error_handlers
from .extensions import init_extensions
from .logging_setup import configure_logging
from .request_log import init_request_logging


def _wire_dashboard(app):
    from dashboard import dashboard_bp, install_error_counter  # project-root module

    svc = app.extensions["alertvision"]
    app.config["DASHBOARD_ACCESS_CHECK"] = is_admin
    if app.config.get("ADMIN_TOKEN"):
        app.config["DASHBOARD_TOKEN"] = app.config["ADMIN_TOKEN"]  # lets scripts use X-Dashboard-Token
    app.config["DASHBOARD_PROVIDERS"] = {
        "health_db": svc.identities.ping,
        "health_camera": svc.camera.is_running,
        "camera_status": svc.camera.status,
        "alerts": svc.alerts.timestamps,
        "identities": svc.identities.counts,
        "settings": svc.settings.info,
    }
    install_error_counter()
    app.register_blueprint(dashboard_bp)


def create_app(overrides=None, env=None):
    cfg = build_config(env)
    cfg.update(overrides or {})
    validate_config(cfg)  # fail fast, before anything is created

    from .config import BASE_DIR
    app = Flask(
        __name__,
        static_folder=str(BASE_DIR / "static"),
        template_folder=str(BASE_DIR / "templates"),
    )
    app.config.from_mapping(cfg)
    for key in ("DATA_DIR", "LOG_DIR"):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)

    configure_logging(app.config)  # before app.logger is first used
    init_request_logging(app)
    register_error_handlers(app)
    init_extensions(app)
    register_blueprints(app)
    _wire_dashboard(app)
    app.logger.info("AlertVision started (env=%s)", app.config["ENV_NAME"])
    return app
