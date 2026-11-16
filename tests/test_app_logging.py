import logging
import re

from app.logging_setup import _TAG, redact
from tests.conftest import read_log


def _tagged():
    return [h for h in logging.getLogger().handlers if getattr(h, _TAG, False)]


def test_log_file_created_with_request_line(app, client, auth):
    client.get("/api/identities", headers=auth)
    text = read_log(app)
    assert "GET /api/identities -> 200" in text
    assert "AlertVision started" in text


def test_request_id_generated_and_returned(app, client, auth):
    r = client.get("/api/identities", headers=auth)
    rid = r.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", rid)
    assert "[%s]" % rid in read_log(app)


def test_valid_incoming_request_id_is_kept(client, auth):
    h = dict(auth, **{"X-Request-ID": "trace-abc_123.x"})
    assert client.get("/api/identities", headers=h).headers["X-Request-ID"] == "trace-abc_123.x"


def test_unsafe_incoming_request_id_is_replaced(client, auth):
    h = dict(auth, **{"X-Request-ID": "bad id!<script>"})
    rid = client.get("/api/identities", headers=h).headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", rid)


def test_query_string_never_logged(app, client, auth):
    client.get("/api/identities?token=sekret123&limit=5", headers=auth)
    assert "sekret123" not in read_log(app)


def test_credentials_never_logged(app, client):
    client.get("/api/identities", headers={"Authorization": "Bearer leaked-token-777"})
    assert "leaked-token-777" not in read_log(app)


def test_healthz_not_logged(app, client):
    client.get("/healthz")
    assert "/healthz" not in read_log(app)


def test_personal_names_not_logged(app, client, auth):
    r = client.post("/api/identities", json={"name": "Zed Unique Person", "notes": "private"}, headers=auth)
    client.delete("/api/identities/%d" % r.get_json()["id"], headers=auth)
    text = read_log(app)
    assert "Zed Unique Person" not in text and "private" not in text
    assert "anonymised" in text


def test_redact_function():
    assert "abc123" not in redact("Authorization: Bearer abc123")
    assert "hunter2" not in redact("login password=hunter2 ok")
    assert "xyz" not in redact('{"api_key": "xyz"}')
    assert "tok" not in redact("X-Admin-Token: tok")
    assert "user:pw" not in redact("failed rtsp://user:pw@192.168.1.5:554/stream1")
    assert redact("failed rtsp://user:pw@cam/x") == "failed rtsp://***@cam/x"
    assert redact("see http://example.com/a?b=1") == "see http://example.com/a?b=1"
    assert redact("nothing secret here") == "nothing secret here"


def test_secrets_in_arbitrary_log_calls_redacted(app):
    logging.getLogger("alertvision.test").warning("Authorization: Bearer abc123xyz password=hunter2")
    text = read_log(app)
    assert "abc123xyz" not in text and "hunter2" not in text


def test_configure_logging_is_idempotent(app_factory):
    app_factory()
    app_factory()
    assert len(_tagged()) == 2  # one file + one console handler, never duplicated


def test_unhandled_error_returns_safe_json_and_is_logged(app_factory):
    app = app_factory()
    app.add_url_rule("/boom", "boom", lambda: 1 / 0)
    r = app.test_client().get("/boom")
    body = r.get_json()
    assert r.status_code == 500
    assert body["error"] == "internal_server_error"
    assert body["request_id"] == r.headers["X-Request-ID"]
    assert "division" not in r.get_data(as_text=True).lower()
    text = read_log(app)
    assert "ZeroDivisionError" in text and "ERROR" in text


def test_errors_counted_in_dashboard_metrics(app_factory, auth):
    app = app_factory()
    app.add_url_rule("/boom", "boom", lambda: 1 / 0)
    c = app.test_client()
    c.get("/boom")
    assert c.get("/api/metrics", headers=auth).get_json()["errors_24h"] >= 1


def test_404_and_405_are_json(client, auth):
    r = client.get("/nope")
    assert r.status_code == 404 and r.get_json()["error"] == "not_found"
    r = client.put("/api/identities", headers=auth)
    assert r.status_code == 405 and r.get_json()["error"] == "method_not_allowed"
    assert "Allow" in r.headers


def test_oversized_body_rejected(client, auth):
    r = client.post("/api/identities", data="x" * 70000, headers=dict(auth, **{"Content-Type": "application/json"}))
    assert r.status_code == 413 and r.get_json()["error"] == "request_entity_too_large"


def test_log_level_from_config(app_factory):
    app = app_factory(LOG_LEVEL="ERROR")
    app.test_client().get("/api/identities")
    assert "GET /api/identities" not in read_log(app)
