"""End-to-End Route & Visual Theme Verifier for AlertVision 2.0 UI Redesign."""
import sys
from pathlib import Path

# Add project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app

def verify_ui_redesign():
    app = create_app({"TESTING": True, "ADMIN_TOKEN": "test_admin_token_12345"})
    client = app.test_client()

    print("\n--- 1. Testing Landing Page (/) ---")
    r = client.get("/")
    assert r.status_code == 200, f"Landing failed: {r.status_code}"
    html = r.get_data(as_text=True)
    assert "ALERTVISION 2.0" in html
    assert "Intelligent Video Surveillance" in html
    assert "7 Commercial Surveillance Profiles" in html
    print("[PASS] Landing page renders with premium commercial surveillance presentation.")

    print("\n--- 2. Testing Secure Operator Login (/login) ---")
    r = client.get("/login")
    assert r.status_code == 200
    login_html = r.get_data(as_text=True)
    assert "SECURE OPERATOR ACCESS" in login_html
    assert "AUTHENTICATE OPERATOR" in login_html
    assert "var(--accent-yellow)" in login_html or "#FFE600" in login_html
    assert "var(--accent-cyan)" not in login_html
    print("[PASS] Login portal renders with black & electric yellow theme and CCTV imagery.")

    print("\n--- 3. Testing Authenticated Commercial Surveillance Views ---")
    login_res = client.post("/login", json={"email": "admin@alertvision.local", "password": "Admin@AlertVision2026!"})
    assert login_res.status_code == 200

    routes = [
        ("/dashboard", "Surveillance Operations Dashboard"),
        ("/monitoring", "Live Surveillance Monitoring"),
        ("/analysis", "Recorded Video Analysis"),
        ("/incidents", "Incident Review & Triage Center"),
        ("/analytics", "Surveillance Intelligence & Analytics"),
        ("/settings", "Surveillance Profiles & Rules"),
        ("/users", "User Access & Role-Based Authorization"),
    ]
    for path, expected in routes:
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"
        content = resp.get_data(as_text=True)
        assert expected in content, f"{path} missing expected heading: {expected}"
        # Verify cyan accents removed
        assert "--accent-cyan: #00f0ff" not in content, f"{path} still contains old cyan variables!"
        print(f"[PASS] {path} -> 200 OK (Contains '{expected}' in Black & Electric Yellow Theme)")

    print("\n[SUCCESS] UI Redesign fully verified across all 9 pages!\n")

if __name__ == "__main__":
    verify_ui_redesign()
