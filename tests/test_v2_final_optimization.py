"""Tests for Final Functional Optimization in AlertVision 2.0.

Verifies:
1. Incident Review (Status updates, reviewer notes, database persistence, dashboard stats sync).
2. Evidence endpoints (Screenshot & Clip retrieval).
3. Dedicated Alerts & Notification Settings (SQLite persistence, validation).
4. Email service & Alert dispatcher (Formatting, duplicate suppression, delivery logging).
5. Video analysis deduplication.
6. Alerts web page rendering.
"""
import json
import pytest
from pathlib import Path
from app import create_app
from app.extensions import services


@pytest.fixture
def app_instance(tmp_path):
    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "test_opt.db"),
        "DATA_DIR": str(tmp_path / "data"),
        "SETTINGS_PATH": str(tmp_path / "settings.json"),
        "ADMIN_TOKEN": "test-admin-secret-2026",
    })
    return app


@pytest.fixture
def client(app_instance):
    return app_instance.test_client()


@pytest.fixture
def auth_admin_session(client):
    """Authenticate client with admin session."""
    with client.session_transaction() as sess:
        sess["user"] = {
            "id": 1,
            "email": "admin@alertvision.local",
            "full_name": "System Administrator",
            "role": "admin",
        }
    return client


# -----------------------------------------------------------------------------
# 1. Incident Review & Triage
# -----------------------------------------------------------------------------
def test_incident_review_flow(app_instance, auth_admin_session):
    client = auth_admin_session
    with app_instance.app_context():
        svc = services()
        # Create a sample incident
        inc = svc.db.create_incident({
            "incident_code": "INC-TEST-REV-01",
            "category": "Vehicle Proximity & Collision Alert",
            "severity": "Critical",
            "summary": "Vehicle-to-pedestrian collision test event.",
            "source_name": "Test Cam 01",
            "status": "Pending Review",
        })
        inc_id = inc["id"]

        # Initial stats
        stats_before = svc.db.get_analytics_summary()
        assert stats_before["pending_incidents"] >= 1

    # Call POST /api/incidents/<id>/review to confirm the incident
    res = client.post(
        f"/api/incidents/{inc_id}/review",
        json={"status": "Confirmed", "notes": "Verified collision by security officer."}
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["ok"] is True
    assert data["incident"]["status"] == "Confirmed"
    assert data["incident"]["notes"] == "Verified collision by security officer."
    assert data["incident"]["reviewed_by"] == "System Administrator"

    # Verify updated stats
    assert data["stats"]["confirmed_valid"] >= 1

    # Call POST /api/incidents/<id>/triage to mark as Resolved
    res2 = client.post(
        f"/api/incidents/{inc_id}/triage",
        json={"status": "Resolved", "notes": "Resolved following medical response."}
    )
    assert res2.status_code == 200
    data2 = res2.get_json()
    assert data2["incident"]["status"] == "Resolved"

    # Verify invalid status rejection
    res_err = client.post(
        f"/api/incidents/{inc_id}/review",
        json={"status": "NonExistentStatus", "notes": "invalid"}
    )
    assert res_err.status_code == 400


# -----------------------------------------------------------------------------
# 2. Evidence Retrieval Endpoints
# -----------------------------------------------------------------------------
def test_evidence_retrieval(app_instance, auth_admin_session, tmp_path):
    client = auth_admin_session
    dummy_sc = tmp_path / "test_evidence.jpg"
    dummy_sc.write_bytes(b"\xFF\xD8\xFF\xE0" + b"\x00" * 200)

    dummy_clip = tmp_path / "test_clip.mp4"
    dummy_clip.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 300)

    with app_instance.app_context():
        svc = services()
        inc = svc.db.create_incident({
            "incident_code": "INC-TEST-EVID-01",
            "category": "Fall & Collapse Alert",
            "severity": "Critical",
            "summary": "Fall evidence test.",
            "source_name": "Ward Sensor",
            "screenshot_path": str(dummy_sc),
            "video_clip_path": str(dummy_clip),
        })
        inc_id = inc["id"]

    # Test Screenshot Retrieval
    res_sc = client.get(f"/api/incidents/{inc_id}/evidence/screenshot")
    assert res_sc.status_code == 200
    assert res_sc.mimetype == "image/jpeg"

    # Test Clip Retrieval
    res_clip = client.get(f"/api/incidents/{inc_id}/evidence/clip")
    assert res_clip.status_code == 200
    assert res_clip.mimetype == "video/mp4"


# -----------------------------------------------------------------------------
# 3. Notification Settings Persistence & SQLite Storage
# -----------------------------------------------------------------------------
def test_notification_settings_persistence(app_instance, auth_admin_session):
    client = auth_admin_session

    # Fetch default settings
    res = client.get("/api/alerts/settings")
    assert res.status_code == 200
    data = res.get_json()
    assert data["ok"] is True
    assert "primary_email" in data["settings"]
    assert data["settings"]["email_enabled"] is True

    # Update settings
    payload = {
        "primary_email": "ops@alertvision.local",
        "secondary_email": "backup@alertvision.local",
        "phone_number": "+1 555-019-4829",
        "email_enabled": True,
        "push_enabled": True,
        "severity_critical": True,
        "severity_warning": True,
        "severity_info": False,
    }
    res_up = client.post("/api/alerts/settings", json=payload)
    assert res_up.status_code == 200
    data_up = res_up.get_json()
    assert data_up["settings"]["primary_email"] == "ops@alertvision.local"
    assert data_up["settings"]["secondary_email"] == "backup@alertvision.local"
    assert data_up["settings"]["phone_number"] == "+1 555-019-4829"

    # Verify database persistence directly
    with app_instance.app_context():
        svc = services()
        db_settings = svc.db.get_notification_settings(user_id=1)
        assert db_settings["primary_email"] == "ops@alertvision.local"
        assert db_settings["phone_number"] == "+1 555-019-4829"


# -----------------------------------------------------------------------------
# 4. Email Alert Service & Duplicate Suppression
# -----------------------------------------------------------------------------
def test_email_service_formatting_and_suppression(app_instance):
    with app_instance.app_context():
        svc = services()
        from app.email_service import EmailService
        email_svc = EmailService(db=svc.db)

        test_inc = {
            "id": 999,
            "incident_code": "INC-EMAIL-TEST",
            "category": "Vehicle Proximity & Collision Alert",
            "severity": "Critical",
            "source_name": "Main Driveway",
            "created_at": "2026-11-17T08:00:00Z",
            "summary": "Vehicle impacted pedestrian zone.",
            "confidence": 0.88,
        }

        subject, text_body, html_body = email_svc.build_alert_content(test_inc)
        assert "[AlertVision 2.0 - CRITICAL]" in subject
        assert "Vehicle Proximity & Collision Alert" in text_body
        assert "INC-EMAIL-TEST" in html_body
        assert "Main Driveway" in html_body

        # Send incident email (in test environment without SMTP_HOST configured)
        results = email_svc.send_incident_email(test_inc, destinations=["security@alertvision.local"])
        assert len(results) == 1
        assert "Ready" in results[0]["status"]

        # Duplicate suppression: calling immediately again for the same incident should suppress
        dup_results = email_svc.send_incident_email(test_inc, destinations=["security@alertvision.local"])
        # Should be empty because it was suppressed
        assert len(dup_results) == 0

        # Verify delivery history record in SQLite
        history = svc.db.list_notification_history(limit=10)
        assert len(history) >= 1
        assert history[0]["channel"] == "Email"


# -----------------------------------------------------------------------------
# 5. Alerts Page View Rendering & Test Alert API
# -----------------------------------------------------------------------------
def test_alerts_page_and_test_api(auth_admin_session):
    client = auth_admin_session

    # Test GET /alerts renders HTML
    res_page = client.get("/alerts")
    assert res_page.status_code == 200
    html = res_page.data.decode()
    assert "Alerts &amp; Notification Settings" in html or "Alerts & Notification Settings" in html
    assert "primaryEmail" in html
    assert "btnSaveAlertSettings" in html

    # Test POST /api/alerts/test
    res_test = client.post("/api/alerts/test", json={"email": "admin@alertvision.local"})
    assert res_test.status_code == 200
    data = res_test.get_json()
    assert data["ok"] is True
    assert "in_app" in data["results"]
    assert "email" in data["results"]


# -----------------------------------------------------------------------------
# 6. Video Analysis Deduplication
# -----------------------------------------------------------------------------
def test_video_analysis_deduplication(app_instance, auth_admin_session, tmp_path):
    client = auth_admin_session
    with app_instance.app_context():
        svc = services()
        # Seed an incident for a video
        seed_inc = svc.db.create_incident({
            "incident_code": "INC-VIDEO-SEED-01",
            "category": "Vehicle Proximity & Collision Alert",
            "severity": "Critical",
            "summary": "Existing collision record.",
            "source_name": "accident_clip.mp4",
            "video_timestamp": "00:01.333",
            "source_type": "recorded_video",
        })

        # Check deduplication finder
        found = svc.db.find_existing_incident_for_video(
            category="Vehicle Proximity & Collision Alert",
            source_clean_name="accident_clip.mp4",
            video_timestamp="00:01.333"
        )
        assert found is not None
        assert found["id"] == seed_inc["id"]
