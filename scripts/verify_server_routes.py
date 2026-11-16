"""Automated End-to-End Server Route Verifier for AlertVision 2.0 Day 1."""
import os
import sys
import threading
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests
from waitress import serve
from app import create_app

PORT = 5005
BASE_URL = f"http://127.0.0.1:{PORT}"

def run_server(app):
    serve(app, host="127.0.0.1", port=PORT, threads=4, _quiet=True)

def verify_all_routes():
    app = create_app({"TESTING": False, "ADMIN_TOKEN": "test_admin_token_12345"})
    server_thread = threading.Thread(target=run_server, args=(app,), daemon=True)
    server_thread.start()
    time.sleep(1.5)

    print("\n--- 1. Testing Public & Authentication Endpoints ---")
    s = requests.Session()
    
    # Public health check
    r = s.get(f"{BASE_URL}/healthz")
    print(f"GET /healthz -> {r.status_code} : {r.json()}")
    assert r.status_code == 200

    # Login page
    r = s.get(f"{BASE_URL}/login")
    print(f"GET /login -> {r.status_code} (HTML length: {len(r.text)})")
    assert r.status_code == 200
    assert "ALERTVISION 2.0" in r.text

    # Unauthenticated /dashboard redirect
    r = s.get(f"{BASE_URL}/dashboard", allow_redirects=False)
    print(f"GET /dashboard (Unauthenticated) -> {r.status_code} (redirects to /login)")
    assert r.status_code in (302, 401, 403)

    print("\n--- 2. Testing Admin Login & Dashboard Navigation ---")
    # Login as Admin
    login_resp = s.post(f"{BASE_URL}/login", json={
        "email": "admin@alertvision.local",
        "password": "Admin@AlertVision2026!"
    })
    print(f"POST /login (Admin) -> {login_resp.status_code} : {login_resp.json()}")
    assert login_resp.status_code == 200
    assert login_resp.json()["ok"] is True

    # Check authenticated views
    routes = [
        ("/dashboard", "Surveillance Operations Dashboard"),
        ("/monitoring", "Live Surveillance Monitoring"),
        ("/analysis", "Recorded Video Analysis"),
        ("/incidents", "Incident Review & Triage Center"),
        ("/analytics", "Surveillance Intelligence & Analytics"),
        ("/settings", "Surveillance Profiles & Rules"),
        ("/users", "User Access & Role-Based Authorization"),
    ]
    for path, expected_text in routes:
        resp = s.get(f"{BASE_URL}{path}")
        print(f"GET {path} -> {resp.status_code} (Contains '{expected_text}': {expected_text in resp.text})")
        assert resp.status_code == 200
        assert expected_text in resp.text

    print("\n--- 3. Testing REST APIs & Exports ---")
    # Profiles API
    r_prof = s.get(f"{BASE_URL}/api/profiles")
    print(f"GET /api/profiles -> {r_prof.status_code} (Count: {len(r_prof.json()['profiles'])})")
    assert r_prof.status_code == 200
    assert len(r_prof.json()["profiles"]) == 7

    # Active Profile Switch to Hospital Mode
    r_switch = s.post(f"{BASE_URL}/api/profiles/active", json={"profile_id": "hospital"})
    print(f"POST /api/profiles/active (hospital) -> {r_switch.status_code} : {r_switch.json()['active_profile']['name']}")
    assert r_switch.status_code == 200

    # Incidents API
    r_inc = s.get(f"{BASE_URL}/api/incidents")
    print(f"GET /api/incidents -> {r_inc.status_code} (Count: {r_inc.json()['count']})")
    assert r_inc.status_code == 200

    # CSV Export
    r_csv = s.get(f"{BASE_URL}/api/analytics/export/csv")
    print(f"GET /api/analytics/export/csv -> {r_csv.status_code} (MIME: {r_csv.headers.get('Content-Type')}, Bytes: {len(r_csv.content)})")
    assert r_csv.status_code == 200
    assert b"Incident ID" in r_csv.content

    # PDF Export
    r_pdf = s.get(f"{BASE_URL}/api/analytics/export/pdf")
    print(f"GET /api/analytics/export/pdf -> {r_pdf.status_code} (MIME: {r_pdf.headers.get('Content-Type')}, Bytes: {len(r_pdf.content)})")
    assert r_pdf.status_code == 200
    assert r_pdf.content.startswith(b"%PDF")

    print("\n--- 4. Testing Role Isolation (Security Officer & Viewer) ---")
    s.get(f"{BASE_URL}/logout")

    # Login as Viewer
    s.post(f"{BASE_URL}/login", json={"email": "viewer@alertvision.local", "password": "Viewer@AlertVision2026!"})
    r_block = s.get(f"{BASE_URL}/settings")
    print(f"Viewer accessing /settings -> {r_block.status_code} (Expected 403 Forbidden)")
    assert r_block.status_code == 403

    r_block_mon = s.get(f"{BASE_URL}/monitoring")
    print(f"Viewer accessing /monitoring -> {r_block_mon.status_code} (Expected 403 Forbidden)")
    assert r_block_mon.status_code == 403

    print("\n[SUCCESS] ALL ALERT VISION 2.0 DAY 1 ROUTES AND CAPABILITIES VERIFIED 100% WORKING!\n")

if __name__ == "__main__":
    verify_all_routes()
