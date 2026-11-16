import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app.logging_setup import shutdown_logging  # noqa: E402
from dashboard import uninstall_error_counter  # noqa: E402

TOKEN = "test-admin-token-123456"
AUTH = {"Authorization": "Bearer " + TOKEN}


# ---------------------------------------------------------------------------
# Face registry tests (test_face_recognizer.py, test_face_registry.py)
# ---------------------------------------------------------------------------
@pytest.fixture
def registry_env(tmp_path, monkeypatch):
    """Isolated sandbox: temp key file + temp audit log. Never touches real data."""
    from cryptography.fernet import Fernet
    from src.face import security

    env = tmp_path / "registry_env"
    (env / "faces").mkdir(parents=True)

    key_file = env / "face_key.key"
    key_file.write_bytes(Fernet.generate_key())
    audit_log = env / "audit.log"

    patched_audit = False
    for mod_name in ("config.settings", "src.face.security", "src.face.registry"):
        module = importlib.import_module(mod_name)
        for name, value in list(vars(module).items()):
            if not name.isupper() or not isinstance(value, (Path, str)):
                continue
            if name in ("KEY_FILE", "KEY_PATH"):
                monkeypatch.setattr(module, name, key_file)
            elif "AUDIT" in name:
                monkeypatch.setattr(module, name, audit_log if isinstance(value, Path) else str(audit_log))
                patched_audit = True

    if not patched_audit:
        pytest.fail(
            "registry_env: no AUDIT_* path setting found in config.settings / "
            "src.face.registry / src.face.security. Paste src/face/registry.py and "
            "src/face/security.py so the fixture can redirect the audit log."
        )
    assert security.KEY_FILE == key_file  # tests rewrite this file to simulate a changed key
    return env


# ---------------------------------------------------------------------------
# Web app tests
# ---------------------------------------------------------------------------
@pytest.fixture
def auth():
    return dict(AUTH)


@pytest.fixture
def app_factory(tmp_path):
    counter = {"n": 0}

    def make(env="testing", **overrides):
        counter["n"] += 1
        base = tmp_path / ("app%d" % counter["n"])
        cfg = {
            "SECRET_KEY": "test-secret-key-0123456789",
            "ADMIN_TOKEN": TOKEN,
            "DATA_DIR": str(base / "data"),
            "DATABASE_PATH": str(base / "data" / "t.db"),
            "SETTINGS_PATH": str(base / "data" / "settings.json"),
            "LOG_DIR": str(base / "logs"),
            "LOG_FILE": str(base / "logs" / "alertvision.log"),
            "CAMERA_RESTART_COOLDOWN": 0.0,
        }
        cfg.update(overrides)
        return create_app(env=env, overrides=cfg)

    yield make
    shutdown_logging()
    uninstall_error_counter()


@pytest.fixture
def app(app_factory):
    return app_factory()


@pytest.fixture
def client(app):
    return app.test_client()


def read_log(app):
    return Path(app.config["LOG_FILE"]).read_text(encoding="utf-8")
