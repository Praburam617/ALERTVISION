<div align="center">
  <img src="static/img/logo.png" alt="AlertVision Logo" width="88" height="88" />
  <h1>AlertVision</h1>
  <p><strong>AI Video Surveillance, Incident Detection, and Evidence Management Platform</strong></p>

  [![Python](https://img.shields.io/badge/Python-3.10%2B-0866CF.svg)](https://www.python.org/)
  [![Flask](https://img.shields.io/badge/Framework-Flask%203.0%20%2F%20Waitress-172F49.svg)](https://flask.palletsprojects.com/)
  [![Computer Vision](https://img.shields.io/badge/Vision-YOLOv8n%20%2B%20Pose-2D7BEA.svg)](https://docs.ultralytics.com/)
  [![Security](https://img.shields.io/badge/Security-Argon2id%20%2B%20SHA--256-16A34A.svg)](https://en.wikipedia.org/wiki/Argon2)
  [![Tests](https://img.shields.io/badge/Tests-210%20Passed-16A34A.svg)](tests/)
</div>

---

## Project Overview

**AlertVision** is a local-first web application for video surveillance monitoring, recorded footage analysis, incident triage, and audit reporting. It pairs pre-trained computer vision models (`YOLOv8n` object detection and `YOLOv8n-Pose` human keypoint estimation) with geometric and temporal detection rules so facilities can run automated monitoring on standard CPU hardware without relying on external cloud GPU APIs.

The interface uses a unified **Ice Blue and White** SaaS theme (`#EAF4FC`, `#FFFFFF`, `#0866CF`, `#172F49`) across the landing page, sign-in screen, operations dashboard, live camera monitoring, video analysis, incident center, alerts, analytics, settings, and user administration.

---

## Problem Statement

Traditional surveillance installations depend heavily on continuous human attention across multiple camera feeds and manual review of hours of archived video after an event occurs. Smaller facilities—such as branch banks, parking lots, workshops, clinics, and schools—often lack GPU server infrastructure or prefer to keep sensitive security footage on-premise rather than streaming video to third-party cloud services.

AlertVision addresses these challenges by providing a self-hosted surveillance console that runs on CPU hardware, captures short evidence clips around flagged events, separates trained model inference from heuristic indicators, and tracks human review decisions in an auditable SQLite database.

---

## Project Objectives

1. **On-Premise CPU Processing**: Perform object detection and pose classification locally on Windows or Linux CPUs using Ultralytics YOLOv8 nano weights.
2. **Automated Evidence Preservation**: Capture keyframe screenshots, 10-second pre/post incident video clips, and SHA-256 hashes when events are flagged.
3. **Honest AI Transparency**: Clearly distinguish trained neural model detections from heuristic rules, experimental indicators, and offline modules that require additional model weights.
4. **Role-Based Access Control (RBAC)**: Gate live monitoring, recorded analysis, evidence downloads, system configuration, and user administration by user role (`admin`, `security_officer`, `viewer`).
5. **Audit-Ready Reporting**: Export PDF and CSV compliance reports with incident metadata, status histories, and evidence hashes.

---

## Key Features

- **Ice Blue & White Interface**: Consistent light theme across the landing page (featuring the AI command console artwork in `static/img/hero_command_center.jpg`) and all 9 internal application pages, with responsive desktop and mobile layouts.
- **Operations Dashboard**: Displays active camera status, total incidents, critical alerts, resolved/verified counts, a 2x2 demonstration preview grid (`Main Entrance`, `Parking Area`, `Workspace`, `School`), recent alerts, daily incident trend chart, category breakdown chart, host CPU/RAM telemetry, and recent evidence table.
- **Live Monitoring**: Connects laptop webcams or mobile front/rear cameras in the browser (`getUserMedia`), renders live bounding boxes and observable activity labels, displays real-time FPS and inference latency, and generates downloadable PDF session reports.
- **Recorded Video Analysis**: Supports drag-and-drop uploads (`.mp4`, `.webm`, `.avi` up to 50 MB), selectable detection toggles, frame sampling, incident timestamps, deduplication on repeated runs, and archived video evidence playback.
- **Incident Management & Review Modal**: Provides status, severity, and keyword filters alongside a detail modal displaying keyframe screenshots, a 10-second MP4 clip player, reviewer assessment notes, audit timestamps, and permanent SQLite status transitions (`Pending Review`, `Confirmed`, `False Alert`, `Resolved`).
- **Alerts & Notifications**: Supports primary and escalation email endpoints, browser/web push permissions, two-tone Web Audio alert chimes, unread notification counters, 60-second duplicate suppression, quick incident resolution, and SMTP delivery history logging.
- **Reports & Analytics**: Visualizes incident trends over time, source/sector counts, category counts, and review status progress via Chart.js with one-click PDF and CSV exports.
- **Settings, Profiles & Identity Management**: Persists 7 industry surveillance profiles, fall/collision threshold sliders, AI capability status tables, RBAC user management, access audit trails, and anonymising identity APIs (`/api/identities`).

---

## Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Runtime** | Python 3.10+ | Core backend, image processing, and AI engine |
| **Web Framework** | Flask 3.0.3 | Modular blueprints (`views`, `auth_routes`, `api_routes`, `identities`, `admin`, `dashboard`) |
| **WSGI Server** | Waitress 3.0+ | Multi-threaded HTTP server for local and Windows/Linux deployment |
| **Computer Vision** | OpenCV (`opencv-python`), NumPy, Pillow | Frame decoding, drawing overlays, ring buffer video clip encoding |
| **Deep Learning** | PyTorch, Torchvision, Ultralytics YOLOv8 | Object detection (`yolov8n.pt`) and 17-keypoint pose estimation (`yolov8n-pose.pt`) |
| **Database** | SQLite 3 | Persistent storage for users, incidents, profiles, notifications, identities, and audit logs |
| **Security** | `argon2-cffi`, `cryptography`, SHA-256 | Argon2id password hashing, encrypted biometric registry support, SHA-256 evidence checksums |
| **Reporting & Telemetry** | ReportLab, `csv`, `psutil` | PDF audit reports, CSV exports, and real host CPU/RAM telemetry |
| **Frontend** | HTML5, CSS3 (`Inter`), Bootstrap 5.3, Chart.js 4.4, Vanilla JS | Responsive Ice Blue and White SaaS UI |
| **Testing** | `pytest` 8.2.0 | Unit, API, security, RBAC, logging, and surveillance pipeline regression tests |

---

## System Architecture

```mermaid
flowchart TD
    Browser["Browser Client (Desktop / Mobile)"] -->|"HTTP / JSON / Cookies"| Server["Waitress WSGI + Flask App"]
    Server --> Security["Request Body Limit Guard + Auth / RBAC"]
    Security --> Views["Web Views Blueprint (Landing, Dashboard, Internal Pages)"]
    Security --> API["REST API & Identity Blueprints (/api/*)"]

    API --> Engine["SurveillanceEngine (CPU)"]
    Engine --> YOLO["YOLOv8n Object Detector"]
    Engine --> Pose["YOLOv8n-Pose (17 COCO Keypoints)"]
    Engine --> Rules["Geometric & Temporal Threat Rules"]
    Engine --> Ring["FrameRingBuffer (Keyframe + 10s MP4 Clip)"]

    API --> Alerts["Notification & Email Dispatcher"]
    Alerts --> SMTP["SMTP (TLS/SSL)"]
    Alerts --> Push["In-App Polling & Web Push"]

    Security --> DB[("SQLite Database")]
    API --> DB
    Ring --> Evidence["Local Evidence Files (SHA-256 Hashed)"]
```

---

## AI Detection Workflow

1. **Frame Ingestion**: Frames arrive either from browser webcam snapshots (`POST /api/surveillance/process_frame`) or uploaded video files (`POST /api/analysis/process`) decoded with OpenCV and stored in `FrameRingBuffer`.
2. **Object Detection (`YOLOv8n`)**: Detects entities (`person`, `car`, `truck`, `bus`, `motorcycle`, `bicycle`, `backpack`, `handbag`, `suitcase`) on CPU (`imgsz=320`).
3. **Pose & Activity Classification (`YOLOv8n-Pose`)**: Extracts 17 COCO keypoints per person to classify observable states (*Standing*, *Sitting*, *Walking*, *Running*, *Exercising*, *Boxing practice*, *Falling*, *Lying down*). Normal daily activities do not raise threat alerts.
4. **Threat & Rule Evaluation (`evaluate_threats`)**:
   - Checks vehicle-to-vehicle, vehicle-to-pedestrian, and vehicle-to-bike overlap using `IoMin` thresholds.
   - Evaluates horizontal spine angle (`>50 deg`) and vertical displacement deltas for fall indicators.
   - Checks virtual restricted-zone polygon boundaries with single-entry cooldown suppression.
   - Tracks stationary luggage persistence (`>10s`) for unattended objects and antagonistic proximity velocity for experimental altercation indicators.
5. **Evidence & Alert Dispatch**: Unsuppressed threats capture a JPEG keyframe screenshot, generate a 10-second MP4 clip (when buffered/sourced), compute SHA-256 checksums, persist the incident to SQLite, and trigger in-app notifications and optional SMTP email alerts.

---

## Implemented Detection Capabilities

Tracked in `app/surveillance_engine.py` (`ENGINE_CAPABILITIES`) and surfaced on the Settings page:

| Capability | Architecture / Method | Operational Status | Notes |
|---|---|---|---|
| **Object Detection** | Ultralytics `YOLOv8n` (`models/yolov8n.pt`) | Operational | Trained model inference on CPU |
| **Human Pose & Activity Recognition** | Ultralytics `YOLOv8n-Pose` (`models/yolov8n-pose.pt`) | Operational | 17 keypoints for observable activity labels |
| **Vehicle Collision Radar** | Geometric `IoMin` overlap tracker | Operational | Evaluates multi-entity proximity in video and frames |
| **Virtual Restricted Area Intrusion** | Boundary intersection + suppression cache | Operational | Heuristic perimeter check |
| **Fall & Collapse Detection** | Spine keypoint angle + vertical velocity delta | Operational (Experimental) | Experimental posture heuristic |
| **Unattended Object Tracking** | Multi-frame stationary persistence | Operational | Temporal heuristic for backpacks, handbags, suitcases |
| **Physical Fight / Altercation** | Spatial proximity + antagonistic arm dynamics | Experimental | Flagged for human verification |
| **Fire & Smoke, Robbery, Bullying, Kidnapping** | Specialized thermal / sequence models required | Model Weights Required (Offline) | Marked unavailable in `ENGINE_CAPABILITIES` unless dedicated weights are installed |

---

## Supported Surveillance Environments

AlertVision persists 7 configurable facility profiles in SQLite:

1. **Bank Mode**: Teller counter monitoring, restricted zone rules, and cash lobby protection.
2. **Parking Area Mode**: Vehicle collision proximity, perimeter monitoring, and physical altercation rules.
3. **Warehouse Mode**: Industrial workspace safety, fire/smoke indicator toggles, and restricted aisle monitoring.
4. **Hospital Mode**: Fall detection and corridor immobility rules for medical spaces.
5. **College Mode**: Campus courtyard monitoring and group altercation flags.
6. **Jewellery Shop Mode**: High-security counter protection and unattended object alerts.
7. **Custom Mode**: Configurable module toggles, thresholds, and cooldown intervals.

The dashboard and landing page include authorized demonstration reference imagery for four sectors: **CAM 01 Main Entrance**, **CAM 02 Parking Area**, **CAM 03 Workspace**, and **CAM 04 School**.

---

## User Roles and Permissions

| Feature / Route | Administrator (`admin`) | Security Officer (`security_officer`) | Viewer (`viewer`) |
|---|---|---|---|
| Landing (`/`), Login (`/login`), Logout (`/logout`) | Allowed | Allowed | Allowed |
| Operations Dashboard (`/dashboard`) | Allowed | Allowed | Allowed |
| Live Camera Monitoring (`/monitoring`) | Allowed | Allowed | Forbidden (`403`) |
| Recorded Video Analysis (`/analysis`) | Allowed | Allowed | Forbidden (`403`) |
| Incident Center View (`/incidents`, `GET /api/incidents`) | Allowed | Allowed | Allowed |
| Incident Triage (`POST /api/incidents/*/review`) | Allowed | Allowed | Forbidden (`403`) |
| Evidence Downloads (`/api/incidents/*/evidence/*`) | Allowed | Allowed | Forbidden (`403`) |
| Alerts & Notification Settings (`/alerts`) | Allowed | Allowed | Allowed |
| Reports & PDF/CSV Export (`/analytics`) | Allowed | Allowed | Allowed |
| Surveillance Settings (`/settings`, `/api/settings/*`) | Allowed | Forbidden (`403`) | Forbidden (`403`) |
| User Management (`/users`, `/api/users`) | Allowed | Forbidden (`403`) | Forbidden (`403`) |
| Identity Registry (`/api/identities`) | Allowed | Forbidden (`403`) | Forbidden (`403`) |

---

## Security Features

- **Argon2id Password Hashing**: Hashes account passwords with salted Argon2id (`time_cost=2`, `memory_cost=65536`) and enforces login attempt rate limiting (`AttemptLimiter`).
- **Role-Based Access Control & Session Security**: Uses `HttpOnly`, `SameSite=Strict` cookies alongside optional `ADMIN_TOKEN` Bearer/header support for administrative API scripts.
- **Request Body Size Guard**: Enforces a 64 KB limit (`MAX_API_BODY_BYTES`) on standard API endpoints (`HTTP 413 request_entity_too_large`) while allowing up to 50 MB (`MAX_CONTENT_LENGTH`) on video analysis and live frame upload endpoints.
- **Evidence Chain of Custody**: Computes SHA-256 hashes for saved screenshots and clips and gates evidence routes behind authentication and RBAC.
- **Safe Logging & Privacy Redaction**: `app/logging_setup.py` masks Bearer tokens, passwords, API keys, and `rtsp://user:pass@` credentials in logs, assigns per-request `X-Request-ID`, and omits query strings.
- **Git Repository Hygiene**: `.gitignore` excludes virtual environments (`venv/`), SQLite databases (`*.db`), uploaded footage and clips (`*.mp4`, `*.avi`, `*.mov`, `*.webm`), model weights (`*.pt`, `*.pth`, `*.onnx`), keys/environment files (`.env*`, `*.key`, `*.pem`), logs (`logs/`), and temporary scratch directories (`scratch/`).

---

## Latest UI Screenshots

### Landing & Authentication

| Landing Page (`/` — Restyled in Light Blue & White) | Sign-In Page (`/login`) |
|---|---|
| ![Landing Page](docs/screenshots/landing_page.png) | ![Login Page](docs/screenshots/login_page.png) |

### Core Monitoring & Forensics

| Operations Dashboard (`/dashboard`) | Mobile Dashboard (`390x844`) |
|---|---|
| ![Dashboard Desktop](docs/screenshots/dashboard_desktop.png) | ![Dashboard Mobile](docs/screenshots/dashboard_mobile.png) |

| Live Monitoring (`/monitoring`) | Video Analysis (`/analysis`) |
|---|---|
| ![Live Monitoring](docs/screenshots/live_monitoring.png) | ![Video Analysis](docs/screenshots/video_analysis.png) |

### Incident Triage, Notifications & Analytics

| Incident Center (`/incidents`) | Incident Review Modal |
|---|---|
| ![Incidents Center](docs/screenshots/incidents_center.png) | ![Incident Review Modal](docs/screenshots/incident_review_modal.png) |

| Alerts & Notifications (`/alerts`) | Reports & Analytics (`/analytics`) |
|---|---|
| ![Alerts & Notifications](docs/screenshots/alerts_notifications.png) | ![Reports & Analytics](docs/screenshots/reports_analytics.png) |

### Administration

| Settings & Surveillance Profiles (`/settings`) | User Management & Audit Log (`/users`) |
|---|---|
| ![Settings & Profiles](docs/screenshots/settings_profiles.png) | ![User Management](docs/screenshots/user_management.png) |

---

## Project Folder Structure

```text
ALERTVISION/
├── app/
│   ├── __init__.py                 # App factory, API body limit hook & error setup
│   ├── auth.py                     # Session handling, token checks & RBAC decorators
│   ├── camera_service.py           # Camera lifecycle & restart cooldown control
│   ├── config.py                   # Environment-driven configuration & production checks
│   ├── database.py                 # SQLite schema, migrations, analytics & user queries
│   ├── email_service.py            # SMTP alert formatting & 60s suppression window
│   ├── errors.py                   # Structured JSON HTTP error responses
│   ├── extensions.py               # Shared service container initialization
│   ├── identity_store.py           # Identity registry & anonymisation persistence
│   ├── logging_setup.py            # Rotating logs & secret redaction filter
│   ├── notification_service.py     # In-app notification queue & browser push dispatch
│   ├── request_log.py              # X-Request-ID propagation & safe request logging
│   ├── settings_store.py           # Persistent settings storage
│   ├── surveillance_engine.py      # YOLOv8/Pose engine, rules & evidence extraction
│   └── blueprints/
│       ├── admin.py                # Token login & runtime settings/camera admin APIs
│       ├── api_routes.py           # Incidents, profiles, users, analysis & export APIs
│       ├── auth_routes.py          # User login, logout & /api/auth/me endpoints
│       ├── identities.py           # Identity CRUD & irreversible anonymisation API
│       └── views.py                # Jinja2 page routes for all views
├── config/
│   └── settings.py                 # Default vision thresholds & filesystem paths
├── demo/                           # Static Vercel portfolio demonstration
│   ├── css/
│   ├── img/
│   ├── index.html
│   └── vercel.json
├── docs/
│   └── screenshots/                # Latest verified Ice Blue & White UI screenshots
├── scripts/
│   └── reset_login_passwords.py    # Interactive CLI to set Argon2id passwords
├── static/
│   ├── css/alertvision_theme.css   # Ice Blue & White internal design system
│   ├── img/                        # Shield logo, AI command center hero & demo previews
│   └── js/notification_client.js   # Notification polling, audio chime & dropdown UI
├── templates/                      # Jinja2 templates (landing + 9 internal pages)
├── tests/                          # Automated unit, RBAC, API, logging & AI tests
├── .gitignore
├── dashboard.py                    # Telemetry dashboard blueprint & error counter
├── pytest.ini
├── requirements.txt
├── requirements_app.txt
├── run_server.py                   # Waitress server entry point
├── vercel.json                     # Vercel static demo routing config
└── wsgi.py                         # WSGI callable for external servers
```

---

## System Requirements

- **Operating System**: Windows 10/11 or Linux
- **Python**: 3.10 or newer
- **RAM**: 8 GB minimum (16 GB recommended when loading both `yolov8n.pt` and `yolov8n-pose.pt`)
- **Processor**: Multi-core x86_64 CPU (no discrete GPU required)
- **Browser**: Modern Chrome, Edge, or Firefox with WebRTC/MediaDevices support for live webcam monitoring

---

## Installation Instructions

### 1. Clone the Repository

```bash
git clone https://github.com/Praburam617/ALERTVISION.git
cd ALERTVISION
```

### 2. Create and Activate a Virtual Environment

**Windows (PowerShell):**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
pip install reportlab psutil waitress
```

*(Lightweight web-only deployments can start from `requirements_app.txt`, while full CV detection, host telemetry, and PDF exports require `requirements.txt` plus `reportlab`, `psutil`, and `waitress`.)*

---

## Local Execution Commands

### 1. Initialize Database & Configure Passwords

Fresh non-test databases generate random initial password hashes rather than predictable defaults. Set your local operator passwords using the interactive reset utility after first startup, or provide `ALERTVISION_ADMIN_PASSWORD`, `ALERTVISION_OFFICER_PASSWORD`, and `ALERTVISION_VIEWER_PASSWORD` in your local environment before first boot:

```powershell
python .\scripts\reset_login_passwords.py
```

### 2. Optional Environment Variables (SMTP & Production)

Never commit `.env` files to Git. Configure optional environment variables in your shell session:

```powershell
$env:SECRET_KEY = "your-long-random-secret-key"
$env:SMTP_HOST = "smtp.example.com"
$env:SMTP_PORT = "587"
$env:SMTP_USER = "alerts@example.com"
$env:SMTP_PASSWORD = "your-smtp-app-password"
```

### 3. Start the Local Server

```bash
python run_server.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

---

## Testing Instructions

Run the complete automated test suite using isolated temporary SQLite databases (without modifying `data/alertvision.db`):

```bash
python -m pytest -q
```

To run the request body limit test individually:

```bash
python -m pytest tests/test_app_logging.py::test_oversized_body_rejected -v
```

*(Note: When running tests inside restricted sandboxes where `%APPDATA%\Ultralytics` is read-only, set `YOLO_CONFIG_DIR` to a writable directory; the live-server smoke test `test_smoke_script_passes_against_live_server` binds a local socket and requires loopback socket permissions.)*

---

## Verified Test Results

Executed against the complete codebase after all code fixes:

- **Command**: `python -m pytest -q`
- **Result**: **`210 passed in 329.43s (0:05:29)`** (`0 failed`, `0 skipped`)
- **Coverage Areas Verified**:
  - Oversized JSON payload rejection (`HTTP 413 request_entity_too_large` on `POST /api/identities`) and invalid payload handling (`HTTP 400`).
  - Authentication, Argon2id password verification, session management, rate limiting, and interactive password reset rollback safety.
  - Role-Based Access Control across `admin`, `security_officer`, and `viewer` accounts.
  - Incident creation, review modal status transitions, evidence screenshot/clip endpoints, deduplication, and PDF/CSV exports.
  - YOLOv8 object detection, pose activity recognition, collision radar, fall rules, settings persistence, and live server health/metrics smoke checks.

---

## Current Limitations

- **CPU Inference Speed**: Live webcam inference and recorded video analysis run on CPU (`1`–`5` FPS selectable for live browser feeds); multi-stream high-FPS installations would benefit from GPU acceleration.
- **Offline Threat Modules**: Dedicated trained weights for fire/smoke, weapon/robbery, bullying, and kidnapping are not bundled and are marked `Model Weights Required (Offline)` in `ENGINE_CAPABILITIES`.
- **Heuristic Sensitivity**: Fall angle, collision overlap, and altercation indicators depend on camera viewpoint and subject visibility and require human officer verification.
- **Live Camera Source**: Live Monitoring relies on browser `getUserMedia()` access rather than background RTSP/ONVIF stream workers in the default web UI.
- **SMS Dispatch**: SMS alerts remain disabled unless connected to an external SMS gateway provider.

---

## Future Enhancements

- GPU / ONNX Runtime execution provider support for higher-throughput multi-camera pipelines.
- Dedicated pre-trained classifiers for fire/smoke and weapon detection.
- Managed RTSP/ONVIF IP camera worker orchestration with automatic stream reconnect telemetry.
- Interactive polygon zone drawing directly inside the Settings web interface.
- Optional two-factor authentication (TOTP) enforcement for administrator accounts.

---

## Developer Information

- **Project**: AlertVision 2.0
- **Repository Maintainer**: [Praburam617](https://github.com/Praburam617)
- **Architecture**: Full-Stack Python / Flask Surveillance & Computer Vision Platform

---

## Project & Demo Links

- **GitHub Repository**: [https://github.com/Praburam617/ALERTVISION.git](https://github.com/Praburam617/ALERTVISION.git)
- **Static Portfolio Demonstration**: [`demo/`](demo/) (pre-configured for free static hosting on Vercel via [`vercel.json`](vercel.json) and [`demo/vercel.json`](demo/vercel.json))
