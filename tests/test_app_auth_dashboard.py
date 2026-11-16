import pytest

from app import create_app
from tests.conftest import TOKEN


def test_dashboard_forbidden_without_login(client):
    r = client.get("/dashboard")
    assert r.status_code == 403 and r.get_json()["error"] == "forbidden"
    assert client.get("/api/metrics").status_code == 403


def test_login_page_renders(client):
    r = client.get("/admin/login")
    assert r.status_code == 200 and b'name="token"' in r.data


def test_form_login_then_dashboard(client):
    r = client.post("/admin/login", data={"token": TOKEN})
    assert r.status_code == 302 and r.headers["Location"].endswith("/dashboard")
    assert client.get("/dashboard").status_code == 200
    assert client.get("/api/metrics").status_code == 200
    assert client.get("/api/identities").status_code == 200


def test_json_login_and_logout(client):
    assert client.post("/admin/login", json={"token": TOKEN}).get_json() == {"ok": True}
    assert client.get("/api/metrics").status_code == 200
    client.post("/admin/logout")
    assert client.get("/api/metrics").status_code == 403


def test_wrong_login_rejected_and_rate_limited(client):
    for _ in range(10):
        assert client.post("/admin/login", data={"token": "wrong"}).status_code == 401
    r = client.post("/admin/login", data={"token": TOKEN})  # even the right token is blocked now
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_non_string_login_token(client):
    assert client.post("/admin/login", json={"token": 123}).status_code == 401
    assert client.post("/admin/login", json={}).status_code == 401


def test_login_when_admin_not_configured(app_factory):
    app = app_factory(ADMIN_TOKEN=None)
    assert app.test_client().post("/admin/login", data={"token": "x"}).status_code == 403


def test_stale_session_fingerprint_rejected(client):
    with client.session_transaction() as sess:
        sess["admin"] = "deadbeef"
    assert client.get("/api/identities").status_code == 401


def test_script_header_x_dashboard_token(client):
    assert client.get("/api/metrics", headers={"X-Dashboard-Token": TOKEN}).status_code == 200
    assert client.get("/api/metrics", headers={"X-Dashboard-Token": "bad"}).status_code == 403


def test_healthz_is_public(client):
    assert client.get("/healthz").status_code == 200


def test_end_to_end_metrics(app, client, auth):
    a = client.post("/api/identities", json={"name": "A"}, headers=auth).get_json()
    client.post("/api/identities", json={"name": "B"}, headers=auth)
    client.delete("/api/identities/%d" % a["id"], headers=auth)
    client.post("/api/admin/camera/restart", headers=auth)
    client.patch("/api/admin/settings", json={"FACE_EVERY_N_FRAMES": 6}, headers=auth)
    app.extensions["alertvision"].alerts.record()
    data = client.get("/api/metrics", headers=auth).get_json()
    assert data["identities"] == {"total": 1, "anonymised": 1}
    assert data["camera"]["status"] == "running" and data["camera"]["last_restart"]
    assert data["alerts"]["last_24h"] == 1 and data["alerts"]["last_alert"]
    assert data["settings"]["version"] == 2
    assert all(v == "ok" for v in data["sources"].values())


def test_session_cookie_flags(client):
    r = client.post("/admin/login", data={"token": TOKEN})
    cookie = r.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie


def _prod_overrides(tmp_path, **extra):
    cfg = {"DATA_DIR": str(tmp_path / "d"), "DATABASE_PATH": str(tmp_path / "d" / "a.db"),
           "SETTINGS_PATH": str(tmp_path / "d" / "s.json"), "LOG_DIR": str(tmp_path / "l"),
           "LOG_FILE": str(tmp_path / "l" / "a.log")}
    cfg.update(extra)
    return cfg


def test_production_requires_secrets(tmp_path, monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(env="production", overrides=_prod_overrides(tmp_path))
    with pytest.raises(RuntimeError, match="ADMIN_TOKEN"):
        create_app(env="production", overrides=_prod_overrides(tmp_path, SECRET_KEY="s" * 32, ADMIN_TOKEN="short"))


def test_production_starts_with_good_config(tmp_path, monkeypatch, app_factory):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    app = create_app(env="production", overrides=_prod_overrides(
        tmp_path, SECRET_KEY="s" * 32, ADMIN_TOKEN="t" * 24))
    assert app.config["ENV_NAME"] == "production" and not app.config["DEBUG"]
    from app.logging_setup import shutdown_logging
    from dashboard import uninstall_error_counter
    shutdown_logging()
    uninstall_error_counter()


def test_invalid_env_name_rejected():
    with pytest.raises(RuntimeError):
        create_app(env="staging")


def test_config_bad_env_values(monkeypatch):
    from app.config import build_config
    monkeypatch.setenv("CAMERA_RESTART_COOLDOWN", "abc")
    with pytest.raises(RuntimeError):
        build_config("testing")
    monkeypatch.setenv("CAMERA_RESTART_COOLDOWN", "2.5")
    monkeypatch.setenv("CAMERA_AUTOSTART", "maybe")
    with pytest.raises(RuntimeError):
        build_config("testing")
