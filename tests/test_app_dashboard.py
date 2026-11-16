import importlib.util
import logging
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from flask import Flask
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dashboard as dash  # noqa: E402

NOW = datetime(2026, 11, 16, 12, 30, tzinfo=timezone.utc)


def make_app(providers=None, **config):
    app = Flask(__name__)
    base = {"TESTING": True, "DASHBOARD_PROVIDERS": providers or {}}
    base.update(config)
    app.config.update(base)
    app.register_blueprint(dash.dashboard_bp)
    return app


@pytest.fixture(autouse=True)
def _clean_counter():
    dash.uninstall_error_counter()
    yield
    dash.uninstall_error_counter()


# ---------------- /healthz ----------------
def test_healthz_ok():
    app = make_app({"health_db": lambda: True, "health_camera": lambda: True})
    r = app.test_client().get("/healthz")
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok", "db": "ok", "camera": "ok"}


def test_healthz_unknown_when_not_configured():
    r = make_app().test_client().get("/healthz")
    assert r.status_code == 200
    assert r.get_json()["db"] == "unknown"


def test_healthz_db_down_returns_503():
    def boom():
        raise RuntimeError("db gone")

    app = make_app({"health_db": boom, "health_camera": lambda: True})
    r = app.test_client().get("/healthz")
    assert r.status_code == 503
    assert r.get_json()["status"] == "fail"


def test_healthz_camera_down_is_degraded_not_failed():
    app = make_app({"health_db": lambda: True, "health_camera": lambda: False})
    r = app.test_client().get("/healthz")
    assert r.status_code == 200
    assert r.get_json()["status"] == "degraded"


def test_healthz_is_public_even_in_production_mode():
    app = make_app(TESTING=False, DASHBOARD_TOKEN="s3cret")
    assert app.test_client().get("/healthz").status_code == 200


# ---------------- access control ----------------
def test_metrics_forbidden_when_nothing_configured_in_production():
    app = make_app(TESTING=False)
    c = app.test_client()
    assert c.get("/api/metrics").status_code == 403
    assert c.get("/dashboard").status_code == 403


def test_metrics_open_in_testing_mode():
    assert make_app().test_client().get("/api/metrics").status_code == 200


def test_token_accepted_and_wrong_token_rejected():
    app = make_app(TESTING=False, DASHBOARD_TOKEN="s3cret")
    c = app.test_client()
    assert c.get("/api/metrics", headers={"X-Dashboard-Token": "s3cret"}).status_code == 200
    assert c.get("/api/metrics", headers={"X-Dashboard-Token": "nope"}).status_code == 403
    assert c.get("/api/metrics").status_code == 403


def test_access_check_callable_controls_access():
    allowed = {"v": True}
    app = make_app(TESTING=False, DASHBOARD_ACCESS_CHECK=lambda: allowed["v"])
    c = app.test_client()
    assert c.get("/api/metrics").status_code == 200
    allowed["v"] = False
    assert c.get("/api/metrics").status_code == 403


def test_access_check_exception_denies():
    def bad():
        raise RuntimeError("x")

    app = make_app(TESTING=False, DASHBOARD_ACCESS_CHECK=bad)
    assert app.test_client().get("/api/metrics").status_code == 403


# ---------------- metrics payload ----------------
def test_metrics_payload_and_whitelisting():
    recent = datetime.now(timezone.utc) - timedelta(minutes=5)
    old = datetime.now(timezone.utc) - timedelta(hours=30)
    providers = {
        "camera_status": lambda: {
            "status": "running", "fps": 12.5, "latency_ms": 80,
            "last_restart": recent, "rtsp_url": "rtsp://user:pass@cam/stream",
        },
        "alerts": lambda: [recent, recent - timedelta(minutes=1), old],
        "identities": lambda: {"total": 10, "anonymised": 2, "deleted": 1, "names": ["Alice"]},
        "settings": lambda: {"version": 7, "last_changed": recent, "api_key": "abc"},
    }
    r = make_app(providers).test_client().get("/api/metrics")
    assert r.status_code == 200
    data = r.get_json()
    assert data["camera"]["status"] == "running"
    assert data["camera"]["fps"] == 12.5
    assert data["alerts"]["last_24h"] == 2
    assert len(data["alerts"]["hourly"]["counts"]) == 24
    assert data["identities"] == {"total": 10, "anonymised": 2, "deleted": 1}
    assert data["settings"]["version"] == 7
    body = r.get_data(as_text=True)
    for secret in ("rtsp://", "Alice", "api_key", "abc"):
        assert secret not in body
    assert r.headers["Cache-Control"] == "no-store"


def test_failing_provider_is_isolated():
    def boom():
        raise RuntimeError("alerts table missing")

    providers = {"camera_status": lambda: {"status": "running"}, "alerts": boom}
    r = make_app(providers).test_client().get("/api/metrics")
    assert r.status_code == 200
    data = r.get_json()
    assert data["sources"]["alerts"] == "error"
    assert data["sources"]["camera"] == "ok"
    assert data["camera"]["status"] == "running"
    assert data["alerts"]["last_24h"] == 0


def test_not_configured_sources_reported():
    data = make_app().test_client().get("/api/metrics").get_json()
    assert data["sources"]["camera"] == "not_configured"
    assert data["errors_24h"] is None


# ---------------- hourly buckets ----------------
def test_hourly_alert_counts():
    stamps = [
        datetime(2026, 11, 16, 12, 10, tzinfo=timezone.utc),
        datetime(2026, 11, 16, 12, 29, tzinfo=timezone.utc),
        datetime(2026, 11, 16, 11, 59, tzinfo=timezone.utc),
        NOW - timedelta(hours=25),
        datetime(2026, 11, 16, 12, 5),                      # naive -> treated as UTC
        datetime(2026, 11, 16, 10, 0, tzinfo=timezone.utc).timestamp(),  # epoch
        "not-a-date",
        None,
    ]
    labels, counts, latest = dash.hourly_alert_counts(stamps, NOW)
    assert len(labels) == len(counts) == 24
    assert counts[-1] == 3
    assert counts[-2] == 1
    assert counts[-3] == 1
    assert sum(counts) == 5
    assert latest == datetime(2026, 11, 16, 12, 29, tzinfo=timezone.utc)


def test_hourly_alert_counts_empty():
    labels, counts, latest = dash.hourly_alert_counts([], NOW)
    assert sum(counts) == 0 and latest is None


# ---------------- error counter ----------------
def test_error_counter_counts_only_errors():
    handler = dash.ErrorCounter()
    lg = logging.getLogger("alertvision.test_counter")
    lg.propagate = False
    lg.setLevel(logging.DEBUG)
    lg.addHandler(handler)
    try:
        lg.warning("w")
        lg.error("e1")
        lg.error("e2")
        assert handler.count_since(60) == 2
        assert handler.count_since(-1) == 0
    finally:
        lg.removeHandler(handler)


def test_install_error_counter_is_idempotent_and_feeds_metrics():
    h1 = dash.install_error_counter()
    h2 = dash.install_error_counter()
    assert h1 is h2
    assert logging.getLogger().handlers.count(h1) == 1
    logging.getLogger("alertvision.some_module").error("synthetic error")
    data = make_app().test_client().get("/api/metrics").get_json()
    assert data["errors_24h"] >= 1


# ---------------- dashboard page ----------------
def test_dashboard_page_renders():
    r = make_app(DASHBOARD_REFRESH_SECONDS=15).test_client().get("/dashboard")
    assert r.status_code == 200
    assert r.mimetype == "text/html"
    html = r.get_data(as_text=True)
    assert 'id="alertsChart"' in html and 'id="fpsChart"' in html
    assert "/api/metrics" in html
    assert "15 * 1000" in html


def test_dashboard_refresh_has_minimum():
    html = make_app(DASHBOARD_REFRESH_SECONDS=1).test_client().get("/dashboard").get_data(as_text=True)
    assert "5 * 1000" in html


# ---------------- smoke script against a live server ----------------
def _load_smoke():
    spec = importlib.util.spec_from_file_location("smoke_check", ROOT / "scripts" / "smoke_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def live_server():
    app = make_app(
        {"health_db": lambda: True, "health_camera": lambda: True,
         "camera_status": lambda: {"status": "running", "fps": 10}},
        TESTING=False, DASHBOARD_TOKEN="tok",
    )
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield "http://127.0.0.1:%d" % server.server_port
    server.shutdown()
    thread.join(timeout=5)


def test_smoke_script_passes_against_live_server(live_server, capsys):
    smoke = _load_smoke()
    assert smoke.main(["--base-url", live_server, "--token", "tok", "--get", "/healthz"]) == 0
    assert "FAIL" not in capsys.readouterr().out


def test_smoke_script_fails_with_wrong_token(live_server):
    smoke = _load_smoke()
    assert smoke.main(["--base-url", live_server, "--token", "wrong"]) == 1


def test_smoke_script_fails_when_server_down():
    smoke = _load_smoke()
    assert smoke.main(["--base-url", "http://127.0.0.1:1", "--timeout", "1"]) == 1
