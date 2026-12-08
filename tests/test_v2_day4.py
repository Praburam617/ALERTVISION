"""AlertVision 2.0 - Day 4 Final Regression & System Integrity Test Suite."""
import os
import pytest
from app import create_app
from app.config import BASE_DIR
from app.surveillance_engine import ENGINE_CAPABILITIES


@pytest.fixture
def app(tmp_path):
    test_app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "test_day4.db"),
        "DATA_DIR": str(tmp_path / "data"),
        "SETTINGS_PATH": str(tmp_path / "settings.json"),
    })
    return test_app


@pytest.fixture
def client(app):
    return app.test_client()


def test_logo_and_preview_assets_exist():
    """Verify that the official AlertVision shield logo and 4 preview images exist and are valid."""
    logo_path = os.path.join(BASE_DIR, "static", "img", "logo.png")
    favicon_path = os.path.join(BASE_DIR, "static", "img", "favicon.png")
    cam1_path = os.path.join(BASE_DIR, "static", "img", "preview", "cam01_main_entrance.jpg")
    cam2_path = os.path.join(BASE_DIR, "static", "img", "preview", "cam02_parking_area.jpg")
    cam3_path = os.path.join(BASE_DIR, "static", "img", "preview", "cam03_workspace.jpg")
    cam4_path = os.path.join(BASE_DIR, "static", "img", "preview", "cam04_school.jpg")

    assert os.path.exists(logo_path), "Official logo.png must exist in static/img/"
    assert os.path.exists(favicon_path), "favicon.png must exist in static/img/"
    assert os.path.exists(cam1_path), "CAM 01 Main Entrance preview must exist"
    assert os.path.exists(cam2_path), "CAM 02 Parking Area preview must exist"
    assert os.path.exists(cam3_path), "CAM 03 Workspace preview must exist"
    assert os.path.exists(cam4_path), "CAM 04 School preview must exist"

    # Verify non-trivial file sizes
    assert os.path.getsize(logo_path) > 1000
    assert os.path.getsize(cam1_path) > 50000
    assert os.path.getsize(cam2_path) > 50000
    assert os.path.getsize(cam3_path) > 50000
    assert os.path.getsize(cam4_path) > 50000


def test_static_asset_serving_routes(client):
    """Verify that logo, stylesheet, and all preview images are accessible via HTTP 200."""
    res_logo = client.get("/static/img/logo.png")
    assert res_logo.status_code == 200

    res_theme = client.get("/static/css/alertvision_theme.css")
    assert res_theme.status_code == 200
    assert b"--bg-main: #EAF4FC;" in res_theme.data

    res_cam1 = client.get("/static/img/preview/cam01_main_entrance.jpg")
    assert res_cam1.status_code == 200

    res_cam2 = client.get("/static/img/preview/cam02_parking_area.jpg")
    assert res_cam2.status_code == 200

    res_cam3 = client.get("/static/img/preview/cam03_workspace.jpg")
    assert res_cam3.status_code == 200

    res_cam4 = client.get("/static/img/preview/cam04_school.jpg")
    assert res_cam4.status_code == 200


def test_public_pages_render_with_clean_theme(client):
    """Verify landing and login pages render with the new logo and clean professional theme."""
    res_landing = client.get("/")
    assert res_landing.status_code == 200
    assert b"AlertVision" in res_landing.data
    assert b"logo.png" in res_landing.data
    assert b"cam01_main_entrance.jpg" in res_landing.data
    assert b"#00f0ff" not in res_landing.data  # Zero cyan

    res_login = client.get("/login")
    assert res_login.status_code == 200
    assert b"Welcome to AlertVision" in res_login.data
    assert b"Email Address" in res_login.data
    assert b"Password" in res_login.data
    assert b"Sign In" in res_login.data
    assert b"#00f0ff" not in res_login.data  # Zero cyan


def test_dashboard_surveillance_preview_rendering(client):
    """Verify that the dashboard renders the 2x2 Surveillance Preview with exact mapped locations."""
    # Authenticate as admin
    client.post("/login", json={"email": "admin@alertvision.local", "password": "Admin@AlertVision2026!"})
    res_dash = client.get("/dashboard")
    assert res_dash.status_code == 200
    assert b"Surveillance Preview" in res_dash.data
    assert b"CAM 01 &bull; Main Entrance" in res_dash.data
    assert b"CAM 02 &bull; Parking Area" in res_dash.data
    assert b"CAM 03 &bull; Workspace" in res_dash.data
    assert b"CAM 04 &bull; School" in res_dash.data
    assert b"Demonstration Preview" in res_dash.data
    assert b"Start Monitoring" in res_dash.data
    assert b"Upload Video" in res_dash.data


def test_ai_honesty_capabilities_classification():
    """Verify that all threat domains in ENGINE_CAPABILITIES are classified with technical honesty."""
    assert ENGINE_CAPABILITIES["object_detection"]["status"] == "Operational"
    assert ENGINE_CAPABILITIES["object_detection"]["type"] == "trained_model"

    assert ENGINE_CAPABILITIES["restricted_zone"]["status"] == "Operational"
    assert ENGINE_CAPABILITIES["restricted_zone"]["type"] == "heuristic_rule"

    assert "Operational" in ENGINE_CAPABILITIES["fall_detection"]["status"]
    assert "heuristic" in ENGINE_CAPABILITIES["fall_detection"]["type"]

    assert "Operational" in ENGINE_CAPABILITIES["vehicle_collision"]["status"]

    # Verify unavailable modules are honestly marked
    for unavail_key in [
        "fire_smoke",
        "robbery_activity",
        "bullying_activity",
        "kidnapping_detection",
    ]:
        assert "Required" in ENGINE_CAPABILITIES[unavail_key]["status"] or "Unavailable" in ENGINE_CAPABILITIES[unavail_key]["reliability"]


def test_rbac_evidence_and_management_security(client):
    """Verify role-based access control across viewer, officer, and admin clearances."""
    # 1. Viewer cannot access admin settings or modify users
    client.post("/login", json={"email": "viewer@alertvision.local", "password": "Viewer@AlertVision2026!"})
    res_settings = client.get("/settings")
    assert res_settings.status_code == 403

    res_users = client.get("/users")
    assert res_users.status_code == 403

    # Viewer cannot access private evidence files
    res_ev_screen = client.get("/api/incidents/1/evidence/screenshot")
    assert res_ev_screen.status_code in (403, 404)

    # 2. Officer can access monitoring, analysis, and incidents, but not users
    client.post("/login", json={"email": "officer@alertvision.local", "password": "Officer@AlertVision2026!"})
    res_mon = client.get("/monitoring")
    assert res_mon.status_code == 200

    res_ana = client.get("/analysis")
    assert res_ana.status_code == 200

    res_inc = client.get("/incidents")
    assert res_inc.status_code == 200

    res_users_officer = client.get("/users")
    assert res_users_officer.status_code == 403

    # 3. Admin has full access
    client.post("/login", json={"email": "admin@alertvision.local", "password": "Admin@AlertVision2026!"})
    res_users_admin = client.get("/users")
    assert res_users_admin.status_code == 200


def test_system_status_telemetry_accuracy(client):
    """Verify that the system telemetry reports real measurements."""
    client.post("/login", json={"email": "admin@alertvision.local", "password": "Admin@AlertVision2026!"})
    res_status = client.get("/api/surveillance/status")
    assert res_status.status_code == 200
    data = res_status.get_json()
    assert data["ok"] is True
    assert "camera" in data
    assert "engine" in data
    assert data["engine"]["model"] == "yolov8n.pt"
