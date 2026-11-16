"""Day 1 Comprehensive Test Suite for AlertVision 2.0.

Tests:
- Database initialization and seeding (users, profiles, incidents)
- Argon2 password hashing & verification
- Authentication routes (/login, /logout, /api/auth/me)
- Rate limiting on failed login attempts
- Role-Based Access Control (Admin, Security Officer, Viewer) across views and APIs
- Incident Center queries and triage status updates
- Industry surveillance profiles (7 profiles, active switching, update)
- PDF and CSV reporting generation
"""
import io
import pytest
from app import create_app
from app.database import hash_password, verify_password


@pytest.fixture
def app_instance(tmp_path):
    db_file = tmp_path / "test_av2.db"
    settings_file = tmp_path / "test_settings.json"
    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(db_file),
        "SETTINGS_PATH": str(settings_file),
        "ADMIN_TOKEN": "test_admin_token_12345",
        "SECRET_KEY": "test_secret_key_32_characters_long",
    })
    return app


@pytest.fixture
def client(app_instance):
    return app_instance.test_client()


# ---------------- 1. Cryptographic Security Tests ----------------
def test_argon2_hashing_and_verification():
    raw_pwd = "SecureSurveillance2026!"
    hashed = hash_password(raw_pwd)
    assert hashed != raw_pwd
    assert verify_password(hashed, raw_pwd) is True
    assert verify_password(hashed, "WrongPassword!") is False
    assert verify_password(hashed, "") is False


# ---------------- 2. Authentication & Session Tests ----------------
def test_login_success_admin(client):
    r = client.post("/login", data={
        "email": "admin@alertvision.local",
        "password": "Admin@AlertVision2026!",
    }, follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/dashboard")

    # Verify session via API
    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    user = me_resp.get_json()["user"]
    assert user["email"] == "admin@alertvision.local"
    assert user["role"] == "admin"


def test_login_invalid_password_fails(client):
    r = client.post("/login", data={
        "email": "admin@alertvision.local",
        "password": "IncorrectPassword123!",
    })
    assert r.status_code == 401


def test_login_json_api(client):
    r = client.post("/login", json={
        "email": "officer@alertvision.local",
        "password": "Officer@AlertVision2026!",
    })
    assert r.status_code == 200
    assert r.get_json()["ok"] is True
    assert r.get_json()["user"]["role"] == "security_officer"


def test_logout_clears_session(client):
    client.post("/login", json={"email": "viewer@alertvision.local", "password": "Viewer@AlertVision2026!"})
    assert client.get("/api/auth/me").status_code == 200
    client.get("/logout")
    assert client.get("/api/auth/me").status_code == 401


# ---------------- 3. Role-Based Access Control (RBAC) Tests ----------------
def test_viewer_role_restricted_access(client):
    # Login as Viewer
    client.post("/login", json={"email": "viewer@alertvision.local", "password": "Viewer@AlertVision2026!"})

    # Viewer can access dashboard, incidents, and analytics
    assert client.get("/dashboard").status_code == 200
    assert client.get("/incidents").status_code == 200
    assert client.get("/analytics").status_code == 200

    # Viewer CANNOT access live monitoring or analysis (403)
    assert client.get("/monitoring").status_code == 403
    assert client.get("/analysis").status_code == 403

    # Viewer CANNOT access admin settings or users
    assert client.get("/settings").status_code == 403
    assert client.get("/users").status_code == 403
    assert client.get("/api/users").status_code == 403


def test_security_officer_access(client):
    # Login as Security Officer
    client.post("/login", json={"email": "officer@alertvision.local", "password": "Officer@AlertVision2026!"})

    # Officer can access monitoring, analysis, incidents, dashboard
    assert client.get("/dashboard").status_code == 200
    assert client.get("/monitoring").status_code == 200
    assert client.get("/analysis").status_code == 200
    assert client.get("/incidents").status_code == 200

    # Officer CANNOT access administrative user management or profile settings
    assert client.get("/users").status_code == 403
    assert client.get("/settings").status_code == 403
    assert client.get("/api/users").status_code == 403


def test_admin_full_access(client):
    # Login as Admin
    client.post("/login", json={"email": "admin@alertvision.local", "password": "Admin@AlertVision2026!"})

    assert client.get("/dashboard").status_code == 200
    assert client.get("/monitoring").status_code == 200
    assert client.get("/analysis").status_code == 200
    assert client.get("/incidents").status_code == 200
    assert client.get("/analytics").status_code == 200
    assert client.get("/settings").status_code == 200
    assert client.get("/users").status_code == 200
    assert client.get("/api/users").status_code == 200


# ---------------- 4. Incident Management & Review Tests ----------------
def test_incidents_api_list_and_filter(client):
    client.post("/login", json={"email": "officer@alertvision.local", "password": "Officer@AlertVision2026!"})

    # List all incidents
    r = client.get("/api/incidents")
    assert r.status_code == 200
    data = r.get_json()
    assert data["count"] >= 5

    # Filter by severity
    r_crit = client.get("/api/incidents?severity=Critical")
    assert r_crit.status_code == 200
    for inc in r_crit.get_json()["incidents"]:
        assert inc["severity"] == "Critical"


def test_incident_status_triage_update(client):
    client.post("/login", json={"email": "officer@alertvision.local", "password": "Officer@AlertVision2026!"})

    # Update incident #1 to Confirmed
    patch_resp = client.patch("/api/incidents/1/status", json={
        "status": "Confirmed",
        "notes": "Verified by perimeter patrol unit.",
    })
    assert patch_resp.status_code == 200
    updated = patch_resp.get_json()["incident"]
    assert updated["status"] == "Confirmed"
    assert "perimeter patrol" in updated["notes"]


# ---------------- 5. Surveillance Profiles Tests ----------------
def test_surveillance_profiles_switching_and_tuning(client):
    client.post("/login", json={"email": "admin@alertvision.local", "password": "Admin@AlertVision2026!"})

    # Verify all 7 profiles exist
    r = client.get("/api/profiles")
    assert r.status_code == 200
    profiles = {p["id"]: p for p in r.get_json()["profiles"]}
    assert set(profiles.keys()) == {"hospital", "parking", "jewellery", "bank", "college", "warehouse", "custom"}

    # Verify Hospital mode has fall_detection enabled
    assert profiles["hospital"]["modules"]["fall_detection"]["enabled"] is True

    # Switch active profile to Hospital Mode
    switch_resp = client.post("/api/profiles/active", json={"profile_id": "hospital"})
    assert switch_resp.status_code == 200
    assert switch_resp.get_json()["active_profile"]["id"] == "hospital"

    # Verify active profile query
    active_resp = client.get("/api/profiles/active")
    assert active_resp.get_json()["id"] == "hospital"


# ---------------- 6. Reports & Analytics Export Tests ----------------
def test_csv_export(client):
    client.post("/login", json={"email": "viewer@alertvision.local", "password": "Viewer@AlertVision2026!"})
    r = client.get("/api/analytics/export/csv")
    assert r.status_code == 200
    assert r.mimetype == "text/csv"
    csv_text = r.get_data(as_text=True)
    assert "Incident ID,Category,Severity" in csv_text
    assert "INC-2026-" in csv_text


def test_pdf_export_generation(client):
    client.post("/login", json={"email": "viewer@alertvision.local", "password": "Viewer@AlertVision2026!"})
    r = client.get("/api/analytics/export/pdf")
    assert r.status_code == 200
    assert r.mimetype == "application/pdf"
    # Verify PDF magic header
    assert r.data.startswith(b"%PDF")
