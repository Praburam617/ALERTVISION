"""Capture true browser screenshots of AlertVision 2.0 via Chrome DevTools Protocol."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import requests
import websocket

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

ARTIFACT_DIR = r"C:\Users\USER\.gemini\antigravity\brain\c526dc64-2e0e-41f4-8cec-c85d5654b7c9"
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9444

def start_embedded_server_if_needed():
    # Test if port 5000 is already active
    try:
        r = requests.get("http://127.0.0.1:5000/login", timeout=1)
        if r.status_code == 200:
            print("Server already running on port 5000.")
            return None
    except Exception:
        pass

    print("Starting embedded Waitress server on 127.0.0.1:5000...")
    from app import create_app
    from waitress import serve
    app = create_app()
    server_thread = threading.Thread(
        target=serve,
        kwargs={"app": app, "host": "127.0.0.1", "port": 5000, "threads": 4},
        daemon=True,
    )
    server_thread.start()

    for i in range(20):
        time.sleep(0.5)
        try:
            r = requests.get("http://127.0.0.1:5000/login", timeout=1)
            if r.status_code == 200:
                print("Embedded server is healthy and responding.")
                return server_thread
        except Exception:
            pass
    raise RuntimeError("Failed to start embedded server.")

def main():
    server_thread = start_embedded_server_if_needed()
    print("Logging into AlertVision 2.0 server to obtain session...")
    s = requests.Session()
    admin_password = os.environ.get("ALERTVISION_ADMIN_PASSWORD", "")
    if not admin_password:
        raise RuntimeError("Set ALERTVISION_ADMIN_PASSWORD before running capture_real_browser_screenshots.py.")

    login_resp = s.post(
        "http://127.0.0.1:5000/login",
        json={"email": "admin@alertvision.local", "password": admin_password},
        timeout=10,
    )
    print(f"Login status: {login_resp.status_code}")
    session_val = s.cookies.get("session")
    if not session_val:
        raise RuntimeError("Failed to obtain session cookie from server.")
    print("Obtained session cookie successfully.")

    temp_profile = tempfile.mkdtemp(prefix="chrome_surv_")
    print(f"Starting headless Chrome on port {PORT} with profile {temp_profile}...")
    chrome_proc = subprocess.Popen([
        CHROME_PATH,
        "--headless=new",
        f"--remote-debugging-port={PORT}",
        f"--user-data-dir={temp_profile}",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--hide-scrollbars",
    ])

    try:
        # Wait for DevTools HTTP endpoint
        ws_url = None
        for _ in range(15):
            time.sleep(0.5)
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json") as r:
                    targets = json.loads(r.read().decode())
                    if targets:
                        ws_url = targets[0]["webSocketDebuggerUrl"]
                        break
            except Exception:
                pass

        if not ws_url:
            raise RuntimeError("Could not connect to Chrome DevTools endpoint.")
        print(f"Connected to Chrome CDP: {ws_url}")

        ws = websocket.create_connection(ws_url, timeout=15)

        def send_cdp(method, params=None, msg_id=1):
            msg = {"id": msg_id, "method": method, "params": params or {}}
            ws.send(json.dumps(msg))
            while True:
                raw = ws.recv()
                data = json.loads(raw)
                if data.get("id") == msg_id:
                    return data.get("result", {})

        send_cdp("Page.enable", msg_id=1)
        send_cdp("Network.enable", msg_id=2)

        # Set session cookie
        send_cdp("Network.setCookie", {
            "name": "session",
            "value": session_val,
            "domain": "127.0.0.1",
            "path": "/",
        }, msg_id=3)

        # -------------------------------------------------------------
        # Desktop Screenshot (1440x960)
        # -------------------------------------------------------------
        print("Emulating Desktop Display (1440x960)...")
        send_cdp("Emulation.setDeviceMetricsOverride", {
            "width": 1440,
            "height": 960,
            "deviceScaleFactor": 1,
            "mobile": False,
        }, msg_id=4)

        print("Navigating to http://127.0.0.1:5000/dashboard...")
        send_cdp("Page.navigate", {"url": "http://127.0.0.1:5000/dashboard"}, msg_id=5)
        time.sleep(3.5)  # Allow rendering, CSS layout and Chart.js animations

        print("Capturing Full-Page Desktop Screenshot...")
        res_desktop = send_cdp("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True}, msg_id=6)
        desktop_img_bytes = base64.b64decode(res_desktop["data"])
        
        desktop_dest = os.path.join(ARTIFACT_DIR, "desktop_dashboard.png")
        with open(desktop_dest, "wb") as f:
            f.write(desktop_img_bytes)
        print(f"Saved Desktop Screenshot ({len(desktop_img_bytes)} bytes): {desktop_dest}")

        # -------------------------------------------------------------
        # Mobile Screenshot (390x844 - iPhone / Modern Android Viewport)
        # -------------------------------------------------------------
        print("Emulating Mobile Display (390x844, 2x DPR)...")
        send_cdp("Emulation.setDeviceMetricsOverride", {
            "width": 390,
            "height": 844,
            "deviceScaleFactor": 2,
            "mobile": True,
        }, msg_id=7)
        time.sleep(1.5)

        print("Capturing Full-Page Mobile Screenshot...")
        res_mobile = send_cdp("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True}, msg_id=8)
        mobile_img_bytes = base64.b64decode(res_mobile["data"])
        
        mobile_dest = os.path.join(ARTIFACT_DIR, "mobile_dashboard.png")
        with open(mobile_dest, "wb") as f:
            f.write(mobile_img_bytes)
        print(f"Saved Mobile Screenshot ({len(mobile_img_bytes)} bytes): {mobile_dest}")

        # -------------------------------------------------------------
        # Login Page Screenshot (1440x960)
        # -------------------------------------------------------------
        print("Emulating Desktop Display for Login Page...")
        send_cdp("Emulation.setDeviceMetricsOverride", {
            "width": 1440,
            "height": 960,
            "deviceScaleFactor": 1,
            "mobile": False,
        }, msg_id=9)
        # Clear cookies for login page
        send_cdp("Network.clearBrowserCookies", {}, msg_id=10)
        print("Navigating to http://127.0.0.1:5000/login...")
        send_cdp("Page.navigate", {"url": "http://127.0.0.1:5000/login"}, msg_id=11)
        time.sleep(2.0)
        res_login = send_cdp("Page.captureScreenshot", {"format": "png"}, msg_id=12)
        login_img_bytes = base64.b64decode(res_login["data"])
        login_dest = os.path.join(ARTIFACT_DIR, "login_page.png")
        with open(login_dest, "wb") as f:
            f.write(login_img_bytes)
        print(f"Saved Login Screenshot ({len(login_img_bytes)} bytes): {login_dest}")

        # -------------------------------------------------------------
        # Landing Page Screenshot (1440x960)
        # -------------------------------------------------------------
        print("Navigating to http://127.0.0.1:5000/...")
        send_cdp("Page.navigate", {"url": "http://127.0.0.1:5000/"}, msg_id=13)
        time.sleep(2.5)
        res_landing = send_cdp("Page.captureScreenshot", {"format": "png"}, msg_id=14)
        landing_img_bytes = base64.b64decode(res_landing["data"])
        landing_dest = os.path.join(ARTIFACT_DIR, "landing_page.png")
        with open(landing_dest, "wb") as f:
            f.write(landing_img_bytes)
        print(f"Saved Landing Screenshot ({len(landing_img_bytes)} bytes): {landing_dest}")

        ws.close()
        print("\nAll browser screenshots captured successfully!")

    finally:
        chrome_proc.terminate()
        try:
            chrome_proc.wait(timeout=3)
        except Exception:
            chrome_proc.kill()
        shutil.rmtree(temp_profile, ignore_errors=True)

if __name__ == "__main__":
    main()
