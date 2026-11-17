<div align="center">
  <img src="static/img/logo.png" alt="AlertVision Logo" width="100" height="100" />
  <h1>AlertVision 2.0</h1>
  <p><strong>Autonomous Enterprise Video Surveillance, Threat Detection &amp; Safety Intelligence Platform</strong></p>

  [![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
  [![Framework](https://img.shields.io/badge/Framework-Flask%20%2F%20Waitress-green.svg)](https://flask.palletsprojects.com/)
  [![AI Engine](https://img.shields.io/badge/Computer%20Vision-Ultralytics%20YOLOv8%20%2B%20Pose-orange.svg)](https://docs.ultralytics.com/)
  [![Cryptography](https://img.shields.io/badge/Security-Argon2id%20%2B%20SHA--256-red.svg)](https://en.wikipedia.org/wiki/Argon2)
  [![Tests](https://img.shields.io/badge/Regression%20Tests-57%20Passed-brightgreen.svg)](tests/)
  [![License](https://img.shields.io/badge/License-MIT-lightgrey.svg)](LICENSE)
</div>

---

## 📖 Project Overview

**AlertVision 2.0** is an enterprise-grade autonomous surveillance platform engineered for real-time safety monitoring, neural entity detection, and cryptographic evidence triage across commercial facilities, banking lobbies, parking structures, industrial workspaces, and educational campuses.

Built with an emphasis on **Honest AI** and **zero-cloud-cost local processing**, AlertVision runs optimized deep learning models (**Ultralytics YOLOv8n** object detection and **YOLOv8n-Pose** 17-keypoint skeletal tracking) entirely on standard CPU hardware without requiring external cloud GPU subscriptions or recurring third-party API fees.

---

## 🌟 Key Features

### 1. Neural Vision & Pose Estimation
- **Multi-Class Entity Tracking**: Simultaneous tracking of `Person`, `Car`, `Bus`, `Truck`, `Motorcycle`, `Bicycle`, `Backpack`, `Handbag`, and `Suitcase`.
- **17-Keypoint Skeletal Tracking**: Real-time extraction of human joints (nose, eyes, ears, shoulders, elbows, wrists, hips, knees, ankles) to evaluate body posture and dynamics.
- **Observable Activity Recognition**: Distinguishes normal daily activities (*Standing*, *Sitting*, *Walking*, *Running*, *Exercising*, *Boxing practice*) from potential anomalies without generating false alerts.

### 2. Forensic Safety Radars
- **Vehicle Collision Radar ($IoMin \ge 0.14$)**: Uses Intersection-over-Minimum-Area geometric overlap to resolve scale imbalances and detect vehicle-to-pedestrian, vehicle-to-cyclist, and vehicle-to-vehicle impacts.
- **Fall & Collapse Detection**: Evaluates sudden vertical velocity drops combined with horizontal spine tilt vectors ($>50^\circ$), reliably differentiating accidental collapses from intentional sitting or reclining.
- **Virtual Restricted Zone Intrusion**: Configurable polygonal boundaries with single-entry suppression cooldowns to eliminate alarm spam.
- **Spectral Flame & Smoke Indicator**: Chromatic HSV flame analysis coupled with optical dispersion filtering.
- **Unattended Baggage Tracker**: Monitors stationary luggage abandoned without owner proximity for $>10$ seconds.

### 3. Incident Review & Cryptographic Evidence
- **Interactive Review Modal**: Security officers can inspect incident metadata, view full-resolution keyframe screenshots, and watch recorded **10-second MP4 evidence clips** (5 seconds pre-event, 5 seconds post-event).
- **Audit Decision Workflow**: Supports status transitions (`Pending Review`, `Confirmed`, `False Alert`, `Resolved`) with mandatory reviewer notes and instantaneous dashboard KPI synchronization.
- **Cryptographic Hashing**: Every screenshot and video clip is permanently fingerprinted with SHA-256 for chain-of-custody compliance.

### 4. Alerts & Multi-Channel Notifications
- **SMTP Email Dispatch**: Delivers structured HTML/plain-text alert emails with incident metadata, severity color coding, and direct review links.
- **60-Second Duplicate Suppression**: Built-in cooldown prevents email or alert floods during continuous threat events.
- **Browser & Mobile Web Push**: Instant desktop and mobile notification chimes via the standard HTML5 Notifications API.
- **Delivery Audit History**: Truthfully logs every dispatched alert in SQLite (`Delivered`, `Queued`, `Suppressed`, `Failed`).

### 5. Multi-Sector Surveillance Profiles
Includes 7 preconfigured industry security modes:
- 🏦 **Bank Mode**: High-priority teller counter protection and cash lobby monitoring.
- 🚗 **Parking Area Mode**: Optimized for vehicle collisions, perimeter security, and hit-and-run detection.
- 🏭 **Warehouse Mode**: Industrial occupational safety and forklift hazard alerts.
- 🏥 **Hospital Mode**: Patient fall prevention and medical corridor immobility monitoring.
- 🏫 **College Mode**: Campus safety focusing on crowd anomalies and courtyard falls.
- 💎 **Jewellery Shop Mode**: High-security retail configuration with restricted counter protection.
- ⚙️ **Custom Mode**: Fully user-definable thresholds, cooldowns, and feature toggles.

---

## 📸 System Screenshots

<div align="center">
  <h3>Operations Dashboard</h3>
  <img src="docs/screenshots/updated_desktop_dashboard.png" alt="Operations Dashboard" width="90%" />
  <p><em>Figure 1: Clean enterprise surveillance dashboard with KPI metrics, 2×2 demonstration preview grid, and high-contrast alert badges.</em></p>

  <br>
  <h3>Incident Review &amp; Evidence Triage Modal</h3>
  <img src="docs/screenshots/updated_incident_review_modal.png" alt="Incident Review Modal" width="90%" />
  <p><em>Figure 2: Interactive review modal featuring keyframe screenshot, 10-second video player, status selector, and reviewer notes.</em></p>

  <br>
  <h3>Dedicated Alerts &amp; Notification Preferences</h3>
  <img src="docs/screenshots/updated_alerts_page.png" alt="Alerts and Notifications" width="90%" />
  <p><em>Figure 3: Multi-channel alert configuration with contact destinations, channel switches, and real-time delivery audit history.</em></p>

  <br>
  <h3>Recorded Video Forensics</h3>
  <img src="docs/screenshots/updated_analysis.png" alt="Recorded Video Forensics" width="90%" />
  <p><em>Figure 4: Video upload analysis interface with multi-threat detection switches and automated deduplication.</em></p>

  <br>
  <h3>Surveillance Profiles &amp; Dynamic Sensitivity Sliders</h3>
  <img src="docs/screenshots/updated_settings_sliders.png" alt="Surveillance Settings" width="90%" />
  <p><em>Figure 5: Sector-specific profile selector with dynamic sensitivity sliders and honest AI capability registry.</em></p>

  <br>
  <h3>Mobile Responsive View</h3>
  <img src="docs/screenshots/updated_mobile_dashboard.png" alt="Mobile Dashboard" width="45%" />
  <p><em>Figure 6: Fully responsive mobile surveillance dashboard.</em></p>
</div>

---

## 🛠️ Technology Stack

| Layer | Technology | Description |
|---|---|---|
| **Backend Framework** | Python 3.10+, Flask 3.0 | RESTful web framework with blueprint modularization |
| **WSGI Server** | Waitress 3.0 | Production-ready, multi-threaded Windows/Linux WSGI server |
| **Computer Vision** | OpenCV 4.10, NumPy | Video decoding, geometric polygon operations, and evidence clip extraction |
| **Deep Learning** | Ultralytics YOLOv8n + YOLOv8n-Pose | Multi-entity object detection and 17-keypoint human pose estimation |
| **Database** | SQLite 3 | Thread-safe embedded relational storage with automatic schema migrations |
| **Authentication** | Argon2id | Memory-hard salted password hashing with role-based access control (RBAC) |
| **Reporting** | ReportLab 5.1 | Cryptographically signed PDF compliance audit export and CSV generation |
| **Frontend UI** | HTML5, Bootstrap 5.3, Vanilla JS | Custom responsive light enterprise surveillance theme (`#F5F7FA`, `#111827`, `#2563EB`) |

---

## 🚀 Local Installation & Quickstart

### Prerequisites
- Python 3.10 or newer
- Git
- Webcam (optional, for live camera testing)

### 1. Clone the Repository
```bash
git clone https://github.com/Praburam617/ALERTVISION.git
cd ALERTVISION
```

### 2. Create and Activate Virtual Environment
**On Windows:**
```powershell
python -m venv venv
venv\Scripts\activate
```

**On Linux / macOS:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Run the Application Server
```bash
python run_server.py
```
The server will initialize the SQLite database, seed default surveillance profiles, and begin serving on:
**[http://127.0.0.1:5000](http://127.0.0.1:5000)**

### 5. Default Credentials
| Role | Email | Password |
|---|---|---|
| **System Administrator** | `admin@alertvision.local` | `Admin@AlertVision2026!` |
| **Security Officer** | `officer@alertvision.local` | `Officer@AlertVision2026!` |
| **Auditor / Viewer** | `viewer@alertvision.local` | `Viewer@AlertVision2026!` |

---

## 🧪 Running Automated Tests

AlertVision includes a test suite covering authentication, RBAC, camera simulation, detection pipelines, video analysis deduplication, and notification delivery:

```bash
python -m pytest tests/ --ignore=venv
```
```
=========================== 57 passed in 78.74s ===========================
```

---

## 🌐 Free Static Vercel Portfolio Demonstration

A lightweight, responsive static demonstration of the AlertVision 2.0 interface is included in the [`demo/`](demo/) directory for free hosting on [Vercel](https://vercel.com).

### Deploy to Vercel in 2 Minutes:
1. Fork or push this repository to your GitHub account.
2. Sign in to [Vercel](https://vercel.com/) and click **"Add New Project"**.
3. Import your `ALERTVISION` repository.
4. Set **Root Directory** to `demo` (or leave as root; the included [`vercel.json`](vercel.json) will automatically route traffic to the demo folder).
5. Click **Deploy**.

The live demo provides an interactive portfolio walkthrough of the Dashboard, Incident Center, Live Monitoring, and Alerts settings with zero server costs.

---

## 🛡️ Honest AI Disclosures & Limitations

- **CPU Optimization**: Pre-trained PyTorch models are configured for CPU inference (`device="cpu"`), targeting typical frame rates of 10–25 FPS on modern quad-core processors without requiring discrete GPUs.
- **Tiered Threat Classification**: AlertVision distinguishes verified neural model inferences (objects, human pose) from geometric heuristics (bounding-box overlap, velocity thresholds) and human review flags (physical altercations, robberies, bullying).
- **Zero Synthetic Incidents**: The platform never generates artificial confidence scores, fake alarms, or fabricated live camera streams.
- **Privacy & Security**: Passwords use Argon2id hashes, evidence files use SHA-256 hashes, and database files (`*.db`), videos (`*.mp4`, `*.avi`), and model weights (`*.pt`) are strictly excluded from the Git repository via `.gitignore`.

---

## 📄 License
This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
