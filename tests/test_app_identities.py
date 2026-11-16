from app.extensions import AlertLog  # noqa: F401  (import check)


def _create(client, auth, name="Alice Secret", notes="likes tea"):
    return client.post("/api/identities", json={"name": name, "notes": notes}, headers=auth)


def test_requires_auth(client):
    assert client.get("/api/identities").status_code == 401
    assert client.post("/api/identities", json={"name": "x"}).status_code == 401
    assert client.delete("/api/identities/1").status_code == 401


def test_wrong_token_rejected(client):
    r = client.get("/api/identities", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401
    assert r.get_json()["error"] == "unauthorized"


def test_x_admin_token_header_works(client):
    from tests.conftest import TOKEN  # noqa
    assert client.get("/api/identities", headers={"X-Admin-Token": TOKEN}).status_code == 200


def test_admin_not_configured_is_403(app_factory):
    app = app_factory(ADMIN_TOKEN=None)
    r = app.test_client().get("/api/identities", headers={"Authorization": "Bearer anything"})
    assert r.status_code == 403
    assert r.get_json()["error"] == "admin_not_configured"


def test_create_get_list(client, auth):
    r = _create(client, auth)
    assert r.status_code == 201
    created = r.get_json()
    assert created["name"] == "Alice Secret" and created["anonymised"] is False
    got = client.get("/api/identities/%d" % created["id"], headers=auth).get_json()
    assert got == created
    listed = client.get("/api/identities", headers=auth).get_json()
    assert listed["count"] == 1 and listed["identities"][0]["id"] == created["id"]


def test_name_is_trimmed(client, auth):
    assert _create(client, auth, name="  Bob  ").get_json()["name"] == "Bob"


def test_validation_errors(client, auth):
    for payload in ({}, {"name": ""}, {"name": "   "}, {"name": 5}, {"name": "x" * 101},
                    {"name": "ok", "notes": 5}, {"name": "ok", "notes": "n" * 501}):
        r = client.post("/api/identities", json=payload, headers=auth)
        assert r.status_code == 400, payload
        assert r.get_json()["error"] == "validation_error"


def test_non_json_body_rejected(client, auth):
    r = client.post("/api/identities", data="not json", headers=auth)
    assert r.status_code == 400 and r.get_json()["error"] == "invalid_json"
    r = client.post("/api/identities", json=["a"], headers=auth)
    assert r.status_code == 400


def test_get_unknown_404(client, auth):
    r = client.get("/api/identities/999", headers=auth)
    assert r.status_code == 404 and r.get_json()["error"] == "not_found"


def test_delete_anonymises_personal_data(client, auth):
    ident = _create(client, auth).get_json()
    r = client.delete("/api/identities/%d" % ident["id"], headers=auth)
    assert r.status_code == 200
    body = r.get_json()
    rec = body["identity"]
    assert rec["anonymised"] is True and rec["anonymised_at"]
    assert rec["name"] == "anonymised-%d" % ident["id"]
    assert rec["notes"] is None
    assert "Alice Secret" not in r.get_data(as_text=True)
    assert "likes tea" not in r.get_data(as_text=True)
    assert body["cleanup_failed"] == 0
    # data is really gone from the database, not just hidden
    again = client.get("/api/identities/%d" % ident["id"], headers=auth).get_data(as_text=True)
    assert "Alice Secret" not in again and "likes tea" not in again


def test_anonymised_hidden_from_default_list(client, auth):
    a = _create(client, auth, name="A").get_json()
    _create(client, auth, name="B")
    client.delete("/api/identities/%d" % a["id"], headers=auth)
    default = client.get("/api/identities", headers=auth).get_json()
    assert [i["name"] for i in default["identities"]] == ["B"]
    full = client.get("/api/identities?include_anonymised=1", headers=auth).get_json()
    assert full["count"] == 2


def test_delete_is_idempotent_and_keeps_first_timestamp(client, auth):
    ident = _create(client, auth).get_json()
    first = client.delete("/api/identities/%d" % ident["id"], headers=auth).get_json()["identity"]
    second = client.delete("/api/identities/%d" % ident["id"], headers=auth)
    assert second.status_code == 200
    assert second.get_json()["identity"]["anonymised_at"] == first["anonymised_at"]


def test_delete_unknown_404(client, auth):
    assert client.delete("/api/identities/12345", headers=auth).status_code == 404


def test_cleanup_hook_runs_and_failures_are_reported(app, client, auth):
    calls = []
    svc = app.extensions["alertvision"]
    svc.identities.add_anonymise_hook(lambda i: calls.append(i))

    def broken(_):
        raise RuntimeError("embedding store offline")

    svc.identities.add_anonymise_hook(broken)
    ident = _create(client, auth).get_json()
    r = client.delete("/api/identities/%d" % ident["id"], headers=auth)
    assert r.status_code == 200
    assert calls == [ident["id"]]
    assert r.get_json()["cleanup_failed"] == 1
    assert "embedding store offline" not in r.get_data(as_text=True)
    # retry runs hooks again
    client.delete("/api/identities/%d" % ident["id"], headers=auth)
    assert calls == [ident["id"], ident["id"]]


def test_pagination_and_arg_validation(client, auth):
    for n in range(5):
        _create(client, auth, name="n%d" % n)
    page = client.get("/api/identities?limit=2&offset=1", headers=auth).get_json()
    assert [i["name"] for i in page["identities"]] == ["n1", "n2"]
    for q in ("limit=0", "limit=501", "limit=abc", "offset=-1"):
        assert client.get("/api/identities?" + q, headers=auth).status_code == 400


def test_non_numeric_id_is_404(client, auth):
    assert client.get("/api/identities/abc", headers=auth).status_code == 404


def test_counts_for_dashboard(app, client, auth):
    a = _create(client, auth, name="A").get_json()
    _create(client, auth, name="B")
    client.delete("/api/identities/%d" % a["id"], headers=auth)
    assert app.extensions["alertvision"].identities.counts() == {"total": 1, "anonymised": 1}
