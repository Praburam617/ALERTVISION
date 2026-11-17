"""Comprehensive Regression & Functionality Verification Suite for Final Fixes & AI Upgrades."""
import base64
import json
import sqlite3
import pytest
import numpy as np
import cv2
from pathlib import Path

from app import create_app
from app.extensions import services
from app.surveillance_engine import SurveillanceEngine, ENGINE_CAPABILITIES


@pytest.fixture
def test_app():
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret-key-alertvision-final",
        "DATABASE_PATH": "data/test_alertvision_final.db",
        "DATA_DIR": "data/test_data_final",
    })
    return app


@pytest.fixture
def auth_client(test_app):
    with test_app.test_client() as client:
        # Login as admin
        resp = client.post("/login", json={
            "email": "admin@alertvision.local",
            "password": "Admin@AlertVision2026!"
        })
        assert resp.status_code == 200
        yield client


class TestLiveMonitoringAndActionRecognition:
    def test_engine_capabilities_registry(self):
        """Verify honest capability registry exposes real models and honest statuses."""
        assert "object_detection" in ENGINE_CAPABILITIES
        assert "pose_activity" in ENGINE_CAPABILITIES
        assert "vehicle_collision" in ENGINE_CAPABILITIES
        assert "fall_detection" in ENGINE_CAPABILITIES
        assert ENGINE_CAPABILITIES["object_detection"]["status"] == "Operational"
        assert ENGINE_CAPABILITIES["pose_activity"]["status"] == "Operational"

    def test_normal_activities_never_trigger_threats(self):
        """Verify normal activities (standing, sitting, walking, running, boxing practice) never create alerts."""
        engine = SurveillanceEngine()
        blank_frame = np.zeros((480, 640, 3), dtype=np.uint8)

        normal_activities = ["Standing", "Sitting", "Walking", "Running", "Exercising", "Boxing practice"]
        for act in normal_activities:
            detections = [{
                "box": [100, 50, 200, 350],
                "bbox": {"x": 100, "y": 50, "width": 100, "height": 300},
                "label": "person",
                "confidence": 0.92,
                "activity": act,
                "detection_type": "trained_model",
                "is_threat": False,
            }]
            threats = engine.evaluate_threats(blank_frame, detections, source_name="TestCam")
            # Must NOT produce any threat
            assert len(threats) == 0, f"Normal activity {act} erroneously generated a threat!"

    def test_fall_detection_triggers_on_fallen_person(self):
        """Verify fall detection triggers when a person collapses in horizontal orientation."""
        engine = SurveillanceEngine()
        blank_frame = np.zeros((480, 640, 3), dtype=np.uint8)
        fallen_person = [{
            "box": [50, 200, 380, 280],  # Width 330, Height 80 (aspect ratio W/H = 4.12)
            "bbox": {"x": 50, "y": 200, "width": 330, "height": 80},
            "label": "person",
            "confidence": 0.88,
            "activity": "Falling",
            "detection_type": "trained_model",
            "is_threat": False,
        }]
        threats = engine.evaluate_threats(
            blank_frame,
            fallen_person,
            custom_rules={"fall_detection": True},
            source_name="Ward_Cam",
        )
        assert len(threats) >= 1
        assert threats[0]["category"] == "Fall & Collapse Alert"
        assert threats[0]["severity"] == "Critical"

    def test_process_surveillance_frame_endpoint(self, auth_client):
        """Verify live monitoring endpoint accepts both frame and frame_data keys and returns telemetry."""
        img = np.zeros((240, 320, 3), dtype=np.uint8)
        _, buf = cv2.imencode(".jpg", img)
        b64 = "data:image/jpeg;base64," + base64.b64encode(buf).decode("utf-8")

        # Test with frame_data key (frontend convention)
        resp1 = auth_client.post("/api/surveillance/process_frame", json={
            "frame_data": b64,
            "camera_id": "cam_live_user"
        })
        assert resp1.status_code == 200
        data1 = resp1.get_json()
        assert data1["ok"] is True
        assert "person_count" in data1
        assert "object_counts" in data1
        assert "activities" in data1
        assert "latency_ms" in data1

        # Test with frame key
        resp2 = auth_client.post("/api/surveillance/process_frame", json={
            "frame": b64,
            "camera_id": "cam_live_user"
        })
        assert resp2.status_code == 200
        assert resp2.get_json()["ok"] is True


class TestAccidentVideoAnalysisAndCollisionDetection:
    def test_vehicle_pedestrian_collision_radar(self):
        """Verify IoMin radar detects pedestrian-vehicle collision with severe size difference."""
        engine = SurveillanceEngine()
        blank_frame = np.zeros((480, 640, 3), dtype=np.uint8)

        # Car: [15, 135, 345, 404] (large)
        # Person: [280, 84, 329, 201] (overlapping horizontally and in Y by 65px)
        detections = [
            {"box": [15, 135, 345, 404], "label": "car", "confidence": 0.88, "detection_type": "trained_model"},
            {"box": [280, 84, 329, 201], "label": "person", "confidence": 0.80, "detection_type": "trained_model"}
        ]
        threats = engine.evaluate_threats(
            blank_frame,
            detections,
            custom_rules={"vehicle_collision": True},
            source_name="Street_Crash_Cam",
        )
        assert len(threats) >= 1
        assert threats[0]["category"] == "Vehicle Proximity & Collision Alert"
        assert threats[0]["severity"] == "Critical"

    def test_recorded_accident_video_analysis(self):
        """Verify video analysis on Screen Recording 2026-11-17 084448.mp4 successfully detects the collision."""
        video_path = Path("data/analysis/surveillance_1794885536_Screen Recording 2026-11-17 084448.mp4")
        if not video_path.exists():
            pytest.skip("Test accident video not present on disk.")

        engine = SurveillanceEngine()
        res = engine.process_video_file(
            str(video_path),
            options={"vehicle_collision": True, "enable_all": True}
        )
        assert res["ok"] is True
        assert res["frames_processed"] > 0
        assert len(res["incidents"]) >= 1
        assert any("Collision" in inc["category"] for inc in res["incidents"])


class TestSettingsPersistenceAndReports:
    def test_save_and_persist_settings_in_sqlite(self, auth_client, test_app):
        """Verify settings changes update SQLite database permanently."""
        # 1. Update settings via API
        resp = auth_client.post("/api/settings/profile", json={
            "profile_id": "custom",
            "fall_threshold": 0.72,
            "collision_threshold": 0.68,
            "fall_enabled": True,
            "collision_enabled": True
        })
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["ok"] is True
        assert body["profile"]["id"] == "custom"

        # 2. Query database directly to verify persistence across sessions
        svc = services()
        active = svc.db.get_active_profile()
        assert active["id"] == "custom"
        assert active["modules"]["fall_detection"]["threshold"] == 0.72
        assert active["modules"]["vehicle_collision"]["threshold"] == 0.68

    def test_reset_settings_to_defaults(self, auth_client):
        """Verify reset endpoint restores profiles to defaults."""
        resp = auth_client.post("/api/settings/reset")
        assert resp.status_code == 200
        assert resp.get_json()["ok"] is True

    def test_live_monitoring_session_pdf_generation(self, auth_client):
        """Verify Live Monitoring session PDF export returns a valid PDF document."""
        resp = auth_client.get("/api/monitoring/session_report?session_id=SESS-TEST-001&duration=01:15&frames=225&fps=3.0&person_count=1&activities=Standing,Walking&threats_count=0")
        assert resp.status_code == 200
        assert resp.mimetype == "application/pdf"
        assert resp.data.startswith(b"%PDF")
