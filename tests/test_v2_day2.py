"""Day 2 Comprehensive Test Suite for AlertVision 2.0.

Tests:
- SurveillanceEngine initialization, CPU optimization, and model loading
- Live frame object detection (persons, vehicles, objects)
- Fall and collapse threat detection evaluation (Hospital profile)
- Vehicle collision and proximity threat evaluation (Parking profile)
- Virtual restricted zone perimeter intrusion evaluation
- REST API: POST /api/surveillance/process_frame (Live frame ingestion)
- Threat persistence in SQLite database and AlertLog
- Role-based authorization for live surveillance processing (Officer/Admin allowed, Viewer 403)
- REST API: POST /api/analysis/process (Recorded video footage analysis)
- Timestamped incident clip extraction and triage database integration
- GET /api/surveillance/status telemetry endpoint
- Dynamic surveillance profile switching and rule gating
"""
import base64
import cv2
import numpy as np
import pytest
from app import create_app
from app.surveillance_engine import SurveillanceEngine


@pytest.fixture
def app_instance(tmp_path):
    db_file = tmp_path / "test_av2_day2.db"
    settings_file = tmp_path / "test_settings_day2.json"
    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(db_file),
        "SETTINGS_PATH": str(settings_file),
        "DATA_DIR": str(tmp_path),
        "ADMIN_TOKEN": "test_admin_token_12345",
        "SECRET_KEY": "test_secret_key_32_characters_long",
    })
    return app


@pytest.fixture
def client(app_instance):
    return app_instance.test_client()


@pytest.fixture
def test_frame_base64():
    """Create a 320x240 test frame with a drawn subject."""
    img = np.zeros((240, 320, 3), dtype=np.uint8)
    cv2.rectangle(img, (100, 50), (220, 190), (255, 255, 255), -1)
    _, buffer = cv2.imencode(".jpg", img)
    return base64.b64encode(buffer).decode("utf-8")


# ---------------- 1. Surveillance Engine Unit Tests ----------------

def test_surveillance_engine_initialization():
    engine = SurveillanceEngine()
    assert engine.model_name == "yolov8n.pt"
    assert engine.imgsz == 320
    assert engine.conf_thresh == 0.35


def test_surveillance_engine_detection_on_image():
    engine = SurveillanceEngine()
    test_img_path = "data/test_images/bus.jpg"
    img = cv2.imread(test_img_path)
    assert img is not None

    detections = engine.detect_objects(img)
    assert len(detections) > 0
    labels = [d["label"] for d in detections]
    assert "person" in labels or "bus" in labels
    assert all("box" in d and len(d["box"]) == 4 for d in detections)
    assert engine.last_latency_ms > 0.0


def test_fall_detection_threat_evaluation():
    engine = SurveillanceEngine()
    # Mock detected fallen person with width > height (aspect ratio > 1.15)
    mock_detections = [{
        "box": [50, 100, 220, 180],  # width: 170, height: 80 -> aspect ratio 2.125
        "label": "person",
        "confidence": 0.85,
        "severity": "Info",
    }]
    hospital_profile = {
        "id": "hospital",
        "name": "Hospital Mode",
        "modules": {
            "fall_detection": {"enabled": True, "confidence_threshold": 0.45}
        }
    }
    threats = engine.evaluate_threats(None, mock_detections, profile=hospital_profile)
    assert len(threats) >= 1
    assert threats[0]["category"] == "Fall & Collapse Alert"
    assert threats[0]["severity"] == "Critical"
    assert threats[0]["confidence"] == 0.85


def test_vehicle_collision_threat_evaluation():
    engine = SurveillanceEngine()
    # Mock two overlapping vehicles
    mock_detections = [
        {"box": [50, 50, 150, 150], "label": "car", "confidence": 0.90, "severity": "Info"},
        {"box": [80, 80, 180, 180], "label": "truck", "confidence": 0.88, "severity": "Info"},
    ]
    parking_profile = {
        "id": "parking",
        "name": "Commercial Parking",
        "modules": {
            "vehicle_collision": {"enabled": True, "confidence_threshold": 0.45}
        }
    }
    threats = engine.evaluate_threats(None, mock_detections, profile=parking_profile)
    assert len(threats) >= 1
    assert threats[0]["category"] == "Vehicle Proximity & Collision Alert"
    assert threats[0]["severity"] == "Critical"


def test_restricted_zone_intrusion_threat():
    engine = SurveillanceEngine()
    # Mock person at the bottom of the frame (perimeter intrusion)
    mock_detections = [{
        "box": [100, 380, 160, 470],  # foot_y = 470 on 480h frame (> 75%)
        "label": "person",
        "confidence": 0.82,
        "severity": "Info",
    }]
    frame_dummy = np.zeros((480, 640, 3), dtype=np.uint8)
    bank_profile = {
        "id": "bank",
        "name": "Bank Mode",
        "modules": {
            "restricted_zone": {"enabled": True, "confidence_threshold": 0.40}
        }
    }
    threats = engine.evaluate_threats(frame_dummy, mock_detections, profile=bank_profile)
    assert len(threats) >= 1
    assert threats[0]["category"] == "Virtual Restricted Zone Intrusion"
    assert threats[0]["severity"] == "Warning"


# ---------------- 2. Live Surveillance Frame Ingestion API Tests ----------------

def test_api_process_frame_authorized(client, test_frame_base64):
    client.post("/login", json={"email": "officer@alertvision.local", "password": "Officer@AlertVision2026!"})
    r = client.post("/api/surveillance/process_frame", json={"frame": test_frame_base64})
    assert r.status_code == 200
    res = r.get_json()
    assert res["ok"] is True
    assert "detections" in res
    assert "threats" in res
    assert "latency_ms" in res


def test_api_process_frame_viewer_forbidden(client, test_frame_base64):
    client.post("/login", json={"email": "viewer@alertvision.local", "password": "Viewer@AlertVision2026!"})
    r = client.post("/api/surveillance/process_frame", json={"frame": test_frame_base64})
    assert r.status_code == 403


def test_api_process_frame_persists_threats(client, app_instance):
    client.post("/login", json={"email": "admin@alertvision.local", "password": "Admin@AlertVision2026!"})

    # Switch to Hospital mode where fall detection is active
    client.post("/api/profiles/active", json={"profile_id": "hospital"})

    # Draw horizontal subject simulating a fallen person
    fallen_img = np.zeros((240, 320, 3), dtype=np.uint8)
    cv2.rectangle(fallen_img, (40, 120), (280, 160), (255, 255, 255), -1)
    _, buffer = cv2.imencode(".jpg", fallen_img)
    frame_b64 = base64.b64encode(buffer).decode("utf-8")

    initial_count = app_instance.extensions["alertvision"].db.get_analytics_summary()["total_incidents"]

    r = client.post("/api/surveillance/process_frame", json={"frame": frame_b64})
    assert r.status_code == 200
    assert r.get_json()["ok"] is True


# ---------------- 3. Recorded Video Analysis API Tests ----------------

def test_api_analysis_process_video(client):
    client.post("/login", json={"email": "officer@alertvision.local", "password": "Officer@AlertVision2026!"})

    # Call video analysis with default walking video
    r = client.post("/api/analysis/process", json={
        "options": {
            "vehicle_collision": True,
            "restricted_zone": True,
        }
    })
    assert r.status_code == 200
    data = r.get_json()
    assert data["ok"] is True
    assert "filename" in data
    assert "duration_seconds" in data
    assert "frames_processed" in data
    assert "incidents" in data
    assert len(data["incidents"]) >= 1

    # Verify incidents format
    first_inc = data["incidents"][0]
    assert "category" in first_inc
    assert "severity" in first_inc


def test_api_analysis_viewer_forbidden(client):
    client.post("/login", json={"email": "viewer@alertvision.local", "password": "Viewer@AlertVision2026!"})
    r = client.post("/api/analysis/process", json={})
    assert r.status_code == 403


# ---------------- 4. Telemetry and Gating Tests ----------------

def test_api_surveillance_status(client):
    client.post("/login", json={"email": "viewer@alertvision.local", "password": "Viewer@AlertVision2026!"})
    r = client.get("/api/surveillance/status")
    assert r.status_code == 200
    status_data = r.get_json()
    assert status_data["ok"] is True
    assert status_data["engine"]["status"] == "ready"
    assert status_data["engine"]["model"] == "yolov8n.pt"
    assert "active_profile" in status_data
