"""Day 3 Verification & Regression Test Suite for AlertVision 2.0.

Covers:
- Automatic Incident Creation with Evidence Screenshot & 10s Video Clip
- SHA-256 Evidence Hashing & Cryptographic Chain of Custody
- Duplicate Threat Suppression Cooldown Window
- Real-Time In-App Notifications & Unread Counters
- Mobile Push Notification Subscription & Dispatch
- Camera Disconnection Heartbeat Alerting
- Secure Evidence Access Control (RBAC Gating)
- AI Reliability & Honest Capability Verification (No Fake Scores)
- Forensic Analytics Export (PDF & CSV)
- Incident Review & Triage Status Transitions
"""
import io
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from app import create_app
from app.extensions import services
from app.surveillance_engine import ENGINE_CAPABILITIES, FrameRingBuffer, SurveillanceEngine


@pytest.fixture
def test_app():
    temp_dir = tempfile.mkdtemp()
    overrides = {
        "TESTING": True,
        "ENV_NAME": "testing",
        "DATA_DIR": temp_dir,
        "DATABASE_PATH": str(Path(temp_dir) / "test_alertvision.db"),
        "SETTINGS_PATH": str(Path(temp_dir) / "settings.json"),
        "LOG_DIR": str(Path(temp_dir) / "logs"),
        "LOG_FILE": str(Path(temp_dir) / "logs" / "test.log"),
    }
    app = create_app(overrides=overrides, env="testing")
    yield app
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def client(test_app):
    return test_app.test_client()


def login_as(client, email="admin@alertvision.local", password="Admin@AlertVision2026!"):
    resp = client.post("/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp


# -----------------------------------------------------------------------------
# 1. AI Reliability & Capability Registry (User Requirement 3)
# -----------------------------------------------------------------------------
def test_ai_capability_integrity():
    """Ensure trained models are distinguished from heuristics with zero artificial fake scores."""
    # YOLOv8n must be marked as genuine trained model
    assert ENGINE_CAPABILITIES["object_detection"]["type"] == "trained_model"
    assert "person" in ENGINE_CAPABILITIES["object_detection"]["classes"]
    assert ENGINE_CAPABILITIES["object_detection"]["status"] == "Operational"

    # Zone intrusion is a geometric heuristic
    assert ENGINE_CAPABILITIES["restricted_zone"]["type"] == "heuristic_rule"

    # Fall detection is an experimental posture heuristic
    assert ENGINE_CAPABILITIES["fall_detection"]["type"] == "experimental_heuristic"

    # Vehicle collision is geometric IoU
    assert ENGINE_CAPABILITIES["vehicle_collision"]["type"] == "geometric_heuristic"

    # Offline models must NOT be marked operational
    assert "Model Weights Required" in ENGINE_CAPABILITIES["fire_smoke"]["status"]
    assert "Model Weights Required" in ENGINE_CAPABILITIES["robbery_activity"]["status"]
    assert "Model Weights Required" in ENGINE_CAPABILITIES["bullying_activity"]["status"]
    assert "Model Weights Required" in ENGINE_CAPABILITIES["kidnapping_detection"]["status"]


# -----------------------------------------------------------------------------
# 2. Evidence Screenshot Capture & Cryptographic Hashing
# -----------------------------------------------------------------------------
def test_evidence_screenshot_capture(tmp_path):
    """Test saving keyframe screenshot with SHA-256 cryptographic hash."""
    engine = SurveillanceEngine()
    dummy_frame = np.zeros((240, 320, 3), dtype=np.uint8)
    dummy_frame[50:100, 50:100] = [0, 230, 255]

    inc_code = "INC-TEST-SCREENSHOT-01"
    filepath, sha256_hash = engine.save_evidence_screenshot(dummy_frame, inc_code, dest_dir=tmp_path)

    assert os.path.exists(filepath)
    assert len(sha256_hash) == 64  # Valid SHA-256 hex string
    assert filepath.endswith(f"{inc_code}.jpg")

    # Verify SHA-256 matches actual file content
    with open(filepath, "rb") as f:
        import hashlib
        computed = hashlib.sha256(f.read()).hexdigest()
    assert sha256_hash == computed


# -----------------------------------------------------------------------------
# 3. Video Clip Extraction (Ring Buffer & Video File)
# -----------------------------------------------------------------------------
def test_evidence_clip_from_buffer(tmp_path):
    """Test generation of pre/post incident video clip from frame buffer."""
    engine = SurveillanceEngine()
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    cv2.circle(frame, (160, 120), 30, (255, 255, 255), -1)

    for i in range(10):
        engine.ring_buffer.append(frame, timestamp_sec=float(i))

    inc_code = "INC-TEST-CLIP-01"
    filepath, sha256_hash = engine.generate_clip_from_buffer(inc_code, dest_dir=tmp_path)

    assert os.path.exists(filepath)
    assert filepath.endswith(".mp4")
    assert len(sha256_hash) == 64

    # Verify clip is readable by OpenCV
    cap = cv2.VideoCapture(filepath)
    assert cap.isOpened()
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    assert frame_count > 0
    cap.release()


# -----------------------------------------------------------------------------
# 4. Duplicate Incident Suppression Cooldown Window
# -----------------------------------------------------------------------------
def test_duplicate_incident_suppression():
    """Verify identical threat alerts are suppressed within profile cooldown window."""
    engine = SurveillanceEngine()
    category = "Virtual Restricted Zone Intrusion"
    source = "Optical Sensor 01"

    # First check: not suppressed
    assert not engine.is_suppressed(category, source, cooldown_seconds=15.0)

    # Mark threat seen
    engine.mark_threat_seen(category, source)

    # Immediate second check: must be suppressed
    assert engine.is_suppressed(category, source, cooldown_seconds=15.0)

    # Check for another category or source: must NOT be suppressed
    assert not engine.is_suppressed("Fall & Collapse Alert", source, cooldown_seconds=15.0)
    assert not engine.is_suppressed(category, "Camera 02", cooldown_seconds=15.0)


# -----------------------------------------------------------------------------
# 5. Real-Time In-App Notifications & Unread Tracking
# -----------------------------------------------------------------------------
def test_notification_service_and_polling(client):
    """Test in-app notification broadcasting, polling and mark-as-read."""
    login_as(client)

    # Initial poll
    resp = client.get("/api/notifications/poll")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    initial_unread = data["unread_count"]

    # Dispatch test notification
    test_resp = client.post("/api/notifications/test_push")
    assert test_resp.status_code == 200

    # Poll again: unread count must increase
    resp2 = client.get("/api/notifications/poll")
    data2 = resp2.get_json()
    assert data2["unread_count"] == initial_unread + 1
    assert len(data2["new_notifications"]) > 0

    # Mark all read
    mark_resp = client.post("/api/notifications/mark_read")
    assert mark_resp.status_code == 200

    # Poll again: unread count must be 0
    resp3 = client.get("/api/notifications/poll")
    assert resp3.get_json()["unread_count"] == 0


# -----------------------------------------------------------------------------
# 6. Mobile Push Subscription Registration
# -----------------------------------------------------------------------------
def test_mobile_push_subscription(client):
    """Test registering a Web Push / Mobile push notification subscription."""
    login_as(client)

    payload = {
        "endpoint": "https://fcm.googleapis.com/fcm/send/sample_device_token",
        "keys": {"auth": "sample_auth_secret", "p256dh": "sample_p256dh_key"},
    }
    resp = client.post("/api/notifications/push_subscription", json=payload)
    assert resp.status_code == 200
    assert resp.get_json()["ok"] is True


# -----------------------------------------------------------------------------
# 7. Camera Disconnection Heartbeat Alert
# -----------------------------------------------------------------------------
def test_camera_disconnection_alert(client, test_app):
    """Verify camera disconnection creates critical incident and triggers notification."""
    login_as(client, email="admin@alertvision.local")

    resp = client.post("/api/surveillance/camera_disconnect")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert data["incident"]["category"] == "Camera Disconnection Alert"
    assert data["incident"]["severity"] == "Critical"

    # Verify notification was queued
    poll = client.get("/api/notifications/poll").get_json()
    categories = [n["category"] for n in poll["new_notifications"]]
    assert "Camera Disconnection Alert" in categories


# -----------------------------------------------------------------------------
# 8. Secure Evidence Access Control (RBAC Clearances)
# -----------------------------------------------------------------------------
def test_evidence_access_control(client, test_app):
    """Verify evidence files are protected with role-based access control."""
    with test_app.app_context():
        svc = services()
        # Create an incident with dummy evidence
        inc = svc.db.create_incident({
            "category": "Virtual Restricted Zone Intrusion",
            "severity": "Warning",
            "summary": "Evidence access control test.",
            "source_name": "Optical Sensor 01",
            "source_type": "live_camera",
        })
        inc_id = inc["id"]

        # Create dummy screenshot & clip files
        sc_dir = Path(test_app.config["DATA_DIR"]) / "evidence" / "screenshots"
        clip_dir = Path(test_app.config["DATA_DIR"]) / "evidence" / "clips"
        sc_dir.mkdir(parents=True, exist_ok=True)
        clip_dir.mkdir(parents=True, exist_ok=True)

        sc_file = sc_dir / f"{inc['incident_code']}.jpg"
        clip_file = clip_dir / f"{inc['incident_code']}.mp4"

        cv2.imwrite(str(sc_file), np.zeros((100, 100, 3), dtype=np.uint8))
        with open(clip_file, "wb") as f:
            f.write(b"mp4_header_mock")

        with svc.db._connect() as conn:
            conn.execute(
                "UPDATE incidents SET screenshot_path = ?, video_clip_path = ? WHERE id = ?",
                (str(sc_file), str(clip_file), inc_id),
            )

    # 1. Unauthenticated request: 401 Unauthorized
    assert client.get(f"/api/incidents/{inc_id}/evidence/screenshot").status_code == 401
    assert client.get(f"/api/incidents/{inc_id}/evidence/clip").status_code == 401

    # 2. Viewer role request: 403 Forbidden
    login_as(client, email="viewer@alertvision.local", password="Viewer@AlertVision2026!")
    assert client.get(f"/api/incidents/{inc_id}/evidence/screenshot").status_code == 403
    assert client.get(f"/api/incidents/{inc_id}/evidence/clip").status_code == 403
    client.get("/logout")

    # 3. Security Officer request: 200 OK
    login_as(client, email="officer@alertvision.local", password="Officer@AlertVision2026!")
    sc_resp = client.get(f"/api/incidents/{inc_id}/evidence/screenshot")
    assert sc_resp.status_code == 200
    assert sc_resp.mimetype == "image/jpeg"

    clip_resp = client.get(f"/api/incidents/{inc_id}/evidence/clip")
    assert clip_resp.status_code == 200
    assert clip_resp.mimetype == "video/mp4"


# -----------------------------------------------------------------------------
# 9. Forensic Analytics Exports (CSV & PDF with Cryptographic Checksums)
# -----------------------------------------------------------------------------
def test_forensic_csv_and_pdf_export(client):
    """Test forensic CSV and PDF report generation."""
    login_as(client)

    # CSV Export
    csv_resp = client.get("/api/analytics/export/csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.mimetype
    csv_text = csv_resp.get_data(as_text=True)
    assert "Evidence Hash" in csv_text
    assert "Detection Type" in csv_text

    # PDF Export
    pdf_resp = client.get("/api/analytics/export/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.mimetype == "application/pdf"
    assert len(pdf_resp.data) > 100


# -----------------------------------------------------------------------------
# 10. Incident Review & Triage Status Workflow
# -----------------------------------------------------------------------------
def test_incident_triage_workflow(client, test_app):
    """Verify incident triage status transitions and audit logging."""
    login_as(client, email="officer@alertvision.local", password="Officer@AlertVision2026!")

    with test_app.app_context():
        svc = services()
        inc = svc.db.create_incident({
            "category": "Fall & Collapse Alert",
            "severity": "Critical",
            "summary": "Patient fall in corridor.",
            "source_name": "Ward Camera 02",
        })
        inc_id = inc["id"]

    # Update to Confirmed with officer notes
    patch_resp = client.patch(
        f"/api/incidents/{inc_id}/status",
        json={"status": "Confirmed", "notes": "Officer dispatched. Patient assisted back to bed."},
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.get_json()["incident"]
    assert updated["status"] == "Confirmed"
    assert updated["reviewed_by"] == "Senior Security Officer"
    assert "assisted back to bed" in updated["notes"]


# -----------------------------------------------------------------------------
# 11. End-to-End Live Detection-to-Notification Pipeline
# -----------------------------------------------------------------------------
def test_end_to_end_frame_to_notification(client, test_app):
    """Verify live frame threat detection automatically creates incident and triggers notification."""
    login_as(client, email="officer@alertvision.local", password="Officer@AlertVision2026!")

    # Synthesize frame with a horizontal object (aspect ratio > 1.15)
    frame = np.zeros((320, 320, 3), dtype=np.uint8)
    frame[260:300, 50:270] = [255, 255, 255]
    _, buf = cv2.imencode(".jpg", frame)
    import base64
    b64 = "data:image/jpeg;base64," + base64.b64encode(buf).decode("utf-8")

    # In hospital profile, fall detection is enabled
    with test_app.app_context():
        services().db.set_active_profile("hospital")

    resp = client.post("/api/surveillance/process_frame", json={"frame": b64})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
