"""Unified SQLite database manager for AlertVision 2.0.

Provides thread-safe persistence for:
- Users & Role-Based Access Control (Admin, Security Officer, Viewer)
- Argon2 password hashing
- Incidents & Evidence tracking
- Industry Surveillance Profiles (Hospital, Parking, Jewellery, Bank, College, Warehouse, Custom)
- Audit Logging
"""
import hashlib
import json
import logging
import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError

_hasher = PasswordHasher(type=Type.ID, time_cost=2, memory_cost=65536, parallelism=1)

log = logging.getLogger("alertvision.database")

_INIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK(role IN ('admin', 'security_officer', 'viewer')),
    is_active     INTEGER NOT NULL DEFAULT 1,
    totp_secret   TEXT,
    created_at    TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS incidents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_code   TEXT UNIQUE NOT NULL,
    category        TEXT NOT NULL,
    severity        TEXT NOT NULL CHECK(severity IN ('Critical', 'Warning', 'Info')),
    status          TEXT NOT NULL DEFAULT 'Pending Review' CHECK(status IN ('Pending Review', 'Confirmed', 'False Alert', 'Resolved')),
    source_type     TEXT NOT NULL,
    source_name     TEXT NOT NULL,
    video_timestamp TEXT,
    created_at      TEXT NOT NULL,
    confidence      REAL,
    screenshot_path TEXT,
    video_clip_path TEXT,
    evidence_hash   TEXT,
    detection_type  TEXT DEFAULT 'heuristic_rule',
    summary         TEXT NOT NULL,
    reviewed_by     TEXT,
    reviewed_at     TEXT,
    notes           TEXT
);

CREATE TABLE IF NOT EXISTS surveillance_profiles (
    id                    TEXT PRIMARY KEY,
    name                  TEXT NOT NULL,
    description           TEXT,
    is_active             INTEGER NOT NULL DEFAULT 0,
    modules_json          TEXT NOT NULL,
    sensitivity           REAL DEFAULT 0.5,
    alert_cooldown        INTEGER DEFAULT 15,
    restricted_zones_json TEXT DEFAULT '[]',
    updated_at            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    action     TEXT NOT NULL,
    details    TEXT,
    ip_address TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notification_settings (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id            INTEGER DEFAULT 1,
    primary_email      TEXT NOT NULL DEFAULT 'admin@alertvision.local',
    secondary_email    TEXT DEFAULT '',
    phone_number       TEXT DEFAULT '',
    email_enabled      INTEGER NOT NULL DEFAULT 1,
    push_enabled       INTEGER NOT NULL DEFAULT 1,
    sms_enabled        INTEGER NOT NULL DEFAULT 0,
    severity_critical  INTEGER NOT NULL DEFAULT 1,
    severity_warning   INTEGER NOT NULL DEFAULT 1,
    severity_info      INTEGER NOT NULL DEFAULT 0,
    categories_json    TEXT NOT NULL DEFAULT '["Vehicle Proximity & Collision Alert", "Fall & Collapse Alert", "Physical Altercation Alert", "Virtual Restricted Zone Intrusion", "Fire and Smoke Indicator", "Unattended Object Alert"]',
    updated_at         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notification_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER,
    channel     TEXT NOT NULL,
    destination TEXT NOT NULL,
    subject     TEXT NOT NULL,
    status      TEXT NOT NULL,
    details     TEXT,
    created_at  TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str) -> str:
    """Hash password using Argon2id."""
    return _hasher.hash(password)


def verify_password(hash_str: str, password: str) -> bool:
    """Verify password against stored Argon2id hash."""
    if not hash_str or not password:
        return False
    if hash_str.startswith("$argon2"):
        try:
            return _hasher.verify(hash_str, password)
        except VerifyMismatchError:
            return False
        except Exception:
            return False
    if hash_str.startswith("pbkdf2:"):
        try:
            parts = hash_str.split("$")
            salt = parts[1]
            expected = parts[2]
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000)
            return secrets.compare_digest(dk.hex(), expected)
        except Exception:
            return False
    return False


DEFAULT_PROFILES = [
    {
        "id": "hospital",
        "name": "Hospital Mode",
        "description": "Optimized for patient care, emergency rooms, and sensitive medical corridors.",
        "is_active": 0,
        "modules": {
            "fall_detection": {"enabled": True, "status": "Ready", "threshold": 0.65},
            "restricted_zone": {"enabled": True, "status": "Ready", "threshold": 0.50},
            "fire_smoke": {"enabled": True, "status": "Ready", "threshold": 0.45},
            "vehicle_accident": {"enabled": False, "status": "Ready", "threshold": 0.50},
            "physical_fight": {"enabled": False, "status": "Ready", "threshold": 0.60},
            "robbery_activity": {"enabled": False, "status": "Ready", "threshold": 0.55},
            "aggressive_interaction": {"enabled": False, "status": "Ready", "threshold": 0.50},
            "unattended_object": {"enabled": False, "status": "Ready", "threshold": 0.60},
        },
        "sensitivity": 0.65,
        "alert_cooldown": 20,
    },
    {
        "id": "parking",
        "name": "Parking Area Mode",
        "description": "Specialized in vehicular collisions, perimeter security, and physical disputes.",
        "is_active": 0,
        "modules": {
            "vehicle_accident": {"enabled": True, "status": "Ready", "threshold": 0.60},
            "physical_fight": {"enabled": True, "status": "Ready", "threshold": 0.60},
            "restricted_zone": {"enabled": True, "status": "Ready", "threshold": 0.50},
            "fall_detection": {"enabled": False, "status": "Ready", "threshold": 0.65},
            "fire_smoke": {"enabled": False, "status": "Ready", "threshold": 0.45},
            "robbery_activity": {"enabled": False, "status": "Ready", "threshold": 0.55},
            "aggressive_interaction": {"enabled": False, "status": "Ready", "threshold": 0.50},
            "unattended_object": {"enabled": False, "status": "Ready", "threshold": 0.60},
        },
        "sensitivity": 0.60,
        "alert_cooldown": 15,
    },
    {
        "id": "jewellery",
        "name": "Jewellery Shop Mode",
        "description": "High-security mode for valuable retail with rapid detection of robbery indicators and restricted counters.",
        "is_active": 0,
        "modules": {
            "robbery_activity": {"enabled": True, "status": "Ready", "threshold": 0.55},
            "restricted_zone": {"enabled": True, "status": "Ready", "threshold": 0.50},
            "physical_fight": {"enabled": True, "status": "Ready", "threshold": 0.60},
            "unattended_object": {"enabled": True, "status": "Ready", "threshold": 0.60},
            "fall_detection": {"enabled": False, "status": "Ready", "threshold": 0.65},
            "fire_smoke": {"enabled": False, "status": "Ready", "threshold": 0.45},
            "vehicle_accident": {"enabled": False, "status": "Ready", "threshold": 0.50},
            "aggressive_interaction": {"enabled": False, "status": "Ready", "threshold": 0.50},
        },
        "sensitivity": 0.75,
        "alert_cooldown": 10,
    },
    {
        "id": "bank",
        "name": "Bank Mode",
        "description": "Financial institution surveillance targeting cashier protection, queues, and vault corridors.",
        "is_active": 0,
        "modules": {
            "physical_fight": {"enabled": True, "status": "Ready", "threshold": 0.60},
            "robbery_activity": {"enabled": True, "status": "Ready", "threshold": 0.55},
            "unattended_object": {"enabled": True, "status": "Ready", "threshold": 0.60},
            "restricted_zone": {"enabled": True, "status": "Ready", "threshold": 0.50},
            "fall_detection": {"enabled": False, "status": "Ready", "threshold": 0.65},
            "fire_smoke": {"enabled": False, "status": "Ready", "threshold": 0.45},
            "vehicle_accident": {"enabled": False, "status": "Ready", "threshold": 0.50},
            "aggressive_interaction": {"enabled": False, "status": "Ready", "threshold": 0.50},
        },
        "sensitivity": 0.70,
        "alert_cooldown": 10,
    },
    {
        "id": "college",
        "name": "College Mode",
        "description": "Campus safety focusing on physical altercations, aggressive student disputes, and courtyard falls.",
        "is_active": 0,
        "modules": {
            "physical_fight": {"enabled": True, "status": "Ready", "threshold": 0.60},
            "aggressive_interaction": {"enabled": True, "status": "Ready", "threshold": 0.50},
            "fall_detection": {"enabled": True, "status": "Ready", "threshold": 0.65},
            "restricted_zone": {"enabled": False, "status": "Ready", "threshold": 0.50},
            "fire_smoke": {"enabled": False, "status": "Ready", "threshold": 0.45},
            "vehicle_accident": {"enabled": False, "status": "Ready", "threshold": 0.50},
            "robbery_activity": {"enabled": False, "status": "Ready", "threshold": 0.55},
            "unattended_object": {"enabled": False, "status": "Ready", "threshold": 0.60},
        },
        "sensitivity": 0.55,
        "alert_cooldown": 15,
    },
    {
        "id": "warehouse",
        "name": "Warehouse Mode",
        "description": "Industrial occupational safety, forklift safety, fire/smoke alarms, and restricted inventory aisles.",
        "is_active": 0,
        "modules": {
            "fire_smoke": {"enabled": True, "status": "Ready", "threshold": 0.45},
            "fall_detection": {"enabled": True, "status": "Ready", "threshold": 0.65},
            "restricted_zone": {"enabled": True, "status": "Ready", "threshold": 0.50},
            "unattended_object": {"enabled": True, "status": "Ready", "threshold": 0.60},
            "vehicle_accident": {"enabled": False, "status": "Ready", "threshold": 0.50},
            "physical_fight": {"enabled": False, "status": "Ready", "threshold": 0.60},
            "robbery_activity": {"enabled": False, "status": "Ready", "threshold": 0.55},
            "aggressive_interaction": {"enabled": False, "status": "Ready", "threshold": 0.50},
        },
        "sensitivity": 0.65,
        "alert_cooldown": 20,
    },
    {
        "id": "custom",
        "name": "Custom Mode",
        "description": "Fully customizable surveillance configuration tailored to specific security operational guidelines.",
        "is_active": 1,  # Active by default
        "modules": {
            "fall_detection": {"enabled": True, "status": "Ready", "threshold": 0.60},
            "vehicle_accident": {"enabled": True, "status": "Ready", "threshold": 0.55},
            "physical_fight": {"enabled": True, "status": "Ready", "threshold": 0.60},
            "fire_smoke": {"enabled": True, "status": "Ready", "threshold": 0.45},
            "robbery_activity": {"enabled": True, "status": "Ready", "threshold": 0.55},
            "aggressive_interaction": {"enabled": True, "status": "Ready", "threshold": 0.50},
            "restricted_zone": {"enabled": True, "status": "Ready", "threshold": 0.50},
            "unattended_object": {"enabled": True, "status": "Ready", "threshold": 0.60},
        },
        "sensitivity": 0.60,
        "alert_cooldown": 15,
    },
]


def _normalize_profile_modules(modules: Any) -> Dict[str, Any]:
    if not isinstance(modules, dict):
        return {}
    normalized = dict(modules)
    for k, v in list(normalized.items()):
        if isinstance(v, dict):
            th = v.get("threshold", v.get("confidence_threshold", 0.50))
            v["threshold"] = float(th)
            v["confidence_threshold"] = float(th)
    if "vehicle_accident" in normalized and "vehicle_collision" not in normalized:
        normalized["vehicle_collision"] = dict(normalized["vehicle_accident"])
    elif "vehicle_collision" in normalized and "vehicle_accident" not in normalized:
        normalized["vehicle_accident"] = dict(normalized["vehicle_collision"])
    return normalized


class Database:
    """Thread-safe Database manager for AlertVision 2.0."""

    def __init__(self, db_path: str, seed_test_credentials: bool = False):
        self.path = str(db_path)
        self._seed_test_credentials = bool(seed_test_credentials or os.environ.get("PYTEST_CURRENT_TEST"))
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self):
        with self._connect() as conn:
            conn.executescript(_INIT_SCHEMA)
            # Automatic schema migration for existing SQLite databases
            for col_def in [
                ("evidence_hash", "TEXT"),
                ("detection_type", "TEXT DEFAULT 'heuristic_rule'"),
            ]:
                try:
                    conn.execute(f"ALTER TABLE incidents ADD COLUMN {col_def[0]} {col_def[1]}")
                except sqlite3.OperationalError:
                    pass  # Column already exists
            # Seed default users if empty
            cursor = conn.execute("SELECT COUNT(*) FROM users")
            if cursor.fetchone()[0] == 0:
                self._seed_default_users(conn)
            # Seed default profiles if empty
            cursor = conn.execute("SELECT COUNT(*) FROM surveillance_profiles")
            if cursor.fetchone()[0] == 0:
                self._seed_default_profiles(conn)
            # Seed initial sample incidents if empty
            cursor = conn.execute("SELECT COUNT(*) FROM incidents")
            if cursor.fetchone()[0] == 0:
                self._seed_sample_incidents(conn)

    def _seed_default_users(self, conn):
        now = _now()
        # Non-production test fixtures used strictly in automated test environments
        test_fixture_passwords = {
            "admin": "Admin@AlertVision2026!",
            "officer": "Officer@AlertVision2026!",
            "viewer": "Viewer@AlertVision2026!",
        }

        def _initial_password(env_key: str, role_key: str) -> str:
            configured = os.environ.get(env_key, "").strip()
            if configured:
                return configured
            if self._seed_test_credentials:
                return test_fixture_passwords[role_key]
            # Production / fresh local databases receive cryptographically random secrets;
            # operators configure credentials via scripts/reset_login_passwords.py.
            return secrets.token_urlsafe(24)

        users = [
            ("admin@alertvision.local", hash_password(_initial_password("ALERTVISION_ADMIN_PASSWORD", "admin")), "System Administrator", "admin", 1, now),
            ("officer@alertvision.local", hash_password(_initial_password("ALERTVISION_OFFICER_PASSWORD", "officer")), "Senior Security Officer", "security_officer", 1, now),
            ("viewer@alertvision.local", hash_password(_initial_password("ALERTVISION_VIEWER_PASSWORD", "viewer")), "Surveillance Auditor", "viewer", 1, now),
        ]
        conn.executemany(
            "INSERT INTO users (email, password_hash, full_name, role, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            users
        )
        log.info("Default AlertVision 2.0 users seeded successfully.")

    def _seed_default_profiles(self, conn):
        now = _now()
        for p in DEFAULT_PROFILES:
            conn.execute(
                "INSERT INTO surveillance_profiles (id, name, description, is_active, modules_json, sensitivity, alert_cooldown, restricted_zones_json, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, '[]', ?)",
                (
                    p["id"],
                    p["name"],
                    p["description"],
                    p["is_active"],
                    json.dumps(p["modules"]),
                    p["sensitivity"],
                    p["alert_cooldown"],
                    now,
                ),
            )
        log.info("Default surveillance profiles seeded successfully.")

    def _seed_sample_incidents(self, conn):
        now = _now()
        sample_incidents = [
            (
                "INC-2026-001",
                "Restricted Area Intrusion",
                "Critical",
                "Confirmed",
                "live_camera",
                "Camera 01 - Server Room Corridors",
                "00:14:22",
                now,
                0.89,
                None,
                None,
                "Unauthorized individual detected inside the designated server room restricted polygon during non-operational hours.",
                "System Administrator",
                now,
                "Intrusion confirmed by security patrol.",
            ),
            (
                "INC-2026-002",
                "Fall Detection",
                "Critical",
                "Pending Review",
                "live_camera",
                "Camera 02 - Patient Ward Corridor",
                "01:05:40",
                now,
                0.94,
                None,
                None,
                "Sudden downward vertical trajectory followed by prolonged horizontal posture detected via pose estimation.",
                None,
                None,
                "Awaiting nursing staff review.",
            ),
            (
                "INC-2026-003",
                "Vehicle Collision Indicator",
                "Warning",
                "Pending Review",
                "recorded_video",
                "Parking_Lot_East_Gate.mp4",
                "00:03:15",
                now,
                0.78,
                None,
                None,
                "High deceleration delta and bounding box intersection observed between two tracked passenger vehicles.",
                None,
                None,
                "Evidence clip extracted for security dispatch.",
            ),
            (
                "INC-2026-004",
                "Suspected Physical Altercation",
                "Warning",
                "False Alert",
                "live_camera",
                "Camera 04 - Entrance Turnstiles",
                "02:44:10",
                now,
                0.62,
                None,
                None,
                "Rapid limb acceleration and close interaction detected between two individuals.",
                "Senior Security Officer",
                now,
                "Reviewed: Individuals were greeting each other vigorously with heavy backpacks.",
            ),
            (
                "INC-2026-005",
                "Fire and Smoke Indicator",
                "Critical",
                "Resolved",
                "recorded_video",
                "Warehouse_Depot_South.mp4",
                "00:12:05",
                now,
                0.91,
                None,
                None,
                "Dense grey smoke plume characteristics identified in quadrant 3 of industrial storage area.",
                "System Administrator",
                now,
                "Smoke detector triggered; minor electrical heater smoking, powered down immediately.",
            ),
        ]
        conn.executemany(
            """INSERT INTO incidents 
            (incident_code, category, severity, status, source_type, source_name, video_timestamp, created_at, confidence, screenshot_path, video_clip_path, summary, reviewed_by, reviewed_at, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            sample_incidents,
        )
        log.info("Initial sample incidents seeded.")

    # -------------------------------------------------------------
    # User Management
    # -------------------------------------------------------------
    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    def list_users(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, email, full_name, role, is_active, created_at, last_login_at FROM users ORDER BY id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def create_user(self, email: str, password: str, full_name: str, role: str) -> Dict[str, Any]:
        email = email.strip().lower()
        if role not in ("admin", "security_officer", "viewer"):
            raise ValueError(f"Invalid role: {role}")
        pwd_hash = hash_password(password)
        now = _now()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO users (email, password_hash, full_name, role, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                (email, pwd_hash, full_name.strip(), role, now),
            )
            user_id = cur.lastrowid
        return self.get_user_by_id(user_id)

    def update_user_status(self, user_id: int, is_active: bool) -> bool:
        with self._connect() as conn:
            cur = conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (1 if is_active else 0, user_id))
            return cur.rowcount > 0

    def update_user_password(self, user_id: int, new_password: str) -> bool:
        pwd_hash = hash_password(new_password)
        with self._connect() as conn:
            cur = conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (pwd_hash, user_id))
            return cur.rowcount > 0

    def record_login(self, user_id: int):
        with self._connect() as conn:
            conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (_now(), user_id))

    # -------------------------------------------------------------
    # Incidents & Analytics
    # -------------------------------------------------------------
    def get_incident(self, incident_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
            return dict(row) if row else None

    def list_incidents(
        self,
        category: Optional[str] = None,
        severity: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM incidents WHERE 1=1"
        params: List[Any] = []
        if category:
            sql += " AND category = ?"
            params.append(category)
        if severity:
            sql += " AND severity = ?"
            params.append(severity)
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self._connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(r) for r in rows]

    def create_incident(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = _now()
        code = data.get("incident_code")
        if not code:
            import secrets
            code = f"INC-{datetime.now().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"

        with self._connect() as conn:
            cur = conn.execute(
                """INSERT INTO incidents
                (incident_code, category, severity, status, source_type, source_name, video_timestamp, created_at, confidence, screenshot_path, video_clip_path, evidence_hash, detection_type, summary, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    code,
                    data.get("category", "Unspecified Activity"),
                    data.get("severity", "Warning"),
                    data.get("status", "Pending Review"),
                    data.get("source_type", "live_camera"),
                    data.get("source_name", "Camera 01"),
                    data.get("video_timestamp"),
                    now,
                    data.get("confidence"),
                    data.get("screenshot_path"),
                    data.get("video_clip_path"),
                    data.get("evidence_hash"),
                    data.get("detection_type", "heuristic_rule"),
                    data.get("summary", "Automated alert generated by AlertVision 2.0."),
                    data.get("notes"),
                ),
            )
            new_id = cur.lastrowid
        return self.get_incident(new_id)

    def update_incident_status(self, incident_id: int, status: str, reviewer: str, notes: Optional[str] = None) -> bool:
        if status not in ("Pending Review", "Confirmed", "False Alert", "Resolved"):
            raise ValueError(f"Invalid incident status: {status}")
        with self._connect() as conn:
            sql = "UPDATE incidents SET status = ?, reviewed_by = ?, reviewed_at = ?"
            params = [status, reviewer, _now()]
            if notes is not None:
                sql += ", notes = ?"
                params.append(notes)
            sql += " WHERE id = ?"
            params.append(incident_id)
            cur = conn.execute(sql, tuple(params))
            return cur.rowcount > 0

    def get_analytics_summary(self) -> Dict[str, Any]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
            critical = conn.execute("SELECT COUNT(*) FROM incidents WHERE severity = 'Critical'").fetchone()[0]
            pending = conn.execute("SELECT COUNT(*) FROM incidents WHERE status = 'Pending Review'").fetchone()[0]
            confirmed = conn.execute("SELECT COUNT(*) FROM incidents WHERE status = 'Confirmed'").fetchone()[0]
            false_alerts = conn.execute("SELECT COUNT(*) FROM incidents WHERE status = 'False Alert'").fetchone()[0]
            resolved = conn.execute("SELECT COUNT(*) FROM incidents WHERE status = 'Resolved'").fetchone()[0]

            # Category distribution
            cat_rows = conn.execute("SELECT category, COUNT(*) as count FROM incidents GROUP BY category").fetchall()
            categories = {r["category"]: r["count"] for r in cat_rows}

            # Severity distribution
            sev_rows = conn.execute("SELECT severity, COUNT(*) as count FROM incidents GROUP BY severity").fetchall()
            severities = {r["severity"]: r["count"] for r in sev_rows}

            # Status distribution
            status_rows = conn.execute("SELECT status, COUNT(*) as count FROM incidents GROUP BY status").fetchall()
            statuses = {r["status"]: r["count"] for r in status_rows}

            # Daily trend (real incident counts grouped by UTC date, chronological)
            trend_rows = conn.execute(
                "SELECT substr(created_at, 1, 10) as day, COUNT(*) as count "
                "FROM incidents GROUP BY day ORDER BY day ASC LIMIT 14"
            ).fetchall()
            daily_trend = {r["day"]: r["count"] for r in trend_rows if r["day"]}

            # Source / sector distribution
            source_rows = conn.execute(
                "SELECT source_name, COUNT(*) as count FROM incidents "
                "GROUP BY source_name ORDER BY count DESC LIMIT 8"
            ).fetchall()
            sources = {r["source_name"]: r["count"] for r in source_rows if r["source_name"]}

        return {
            "total_incidents": total,
            "critical_alerts": critical,
            "pending_incidents": pending,
            "confirmed_incidents": confirmed,
            "false_alerts": false_alerts,
            "resolved_incidents": resolved,
            "categories": categories,
            "severities": severities,
            "statuses": statuses,
            "daily_trend": daily_trend,
            "sources": sources,
            "category_distribution": categories,
            "severity_distribution": severities,
            "status_distribution": statuses,
        }

    # -------------------------------------------------------------
    # Surveillance Profiles
    # -------------------------------------------------------------
    def list_profiles(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM surveillance_profiles ORDER BY id ASC").fetchall()
            profiles = []
            for r in rows:
                item = dict(r)
                item["modules"] = _normalize_profile_modules(json.loads(item["modules_json"]))
                item["restricted_zones"] = json.loads(item["restricted_zones_json"])
                del item["modules_json"]
                del item["restricted_zones_json"]
                profiles.append(item)
            return profiles

    def get_profile(self, profile_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM surveillance_profiles WHERE id = ?", (profile_id,)).fetchone()
            if not row:
                return None
            item = dict(row)
            item["modules"] = _normalize_profile_modules(json.loads(item["modules_json"]))
            item["restricted_zones"] = json.loads(item["restricted_zones_json"])
            del item["modules_json"]
            del item["restricted_zones_json"]
            return item

    def get_active_profile(self) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM surveillance_profiles WHERE is_active = 1").fetchone()
            if not row:
                row = conn.execute("SELECT * FROM surveillance_profiles WHERE id = 'custom'").fetchone()
            item = dict(row)
            item["modules"] = _normalize_profile_modules(json.loads(item["modules_json"]))
            item["restricted_zones"] = json.loads(item["restricted_zones_json"])
            del item["modules_json"]
            del item["restricted_zones_json"]
            return item

    def set_active_profile(self, profile_id: str) -> bool:
        with self._connect() as conn:
            conn.execute("UPDATE surveillance_profiles SET is_active = 0")
            cur = conn.execute(
                "UPDATE surveillance_profiles SET is_active = 1, updated_at = ? WHERE id = ?",
                (_now(), profile_id),
            )
            return cur.rowcount > 0

    def purge_duplicate_demo_incidents(self) -> int:
        """Purge repetitive demonstration records from operational database."""
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM incidents WHERE source_name = 'person01_walking_d1_uncomp.avi' OR incident_code LIKE 'INC-20261116-%'"
            )
            return cur.rowcount

    def reset_profiles_to_defaults(self):
        """Restore surveillance profiles to system defaults."""
        with self._connect() as conn:
            conn.execute("DELETE FROM surveillance_profiles")
            self._seed_default_profiles(conn)

    def update_profile(self, profile_id: str, updates: Dict[str, Any]) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM surveillance_profiles WHERE id = ?", (profile_id,)).fetchone()
            if not row:
                return False
            
            existing_modules = json.loads(row["modules_json"]) if row["modules_json"] else {}
            
            if "fall_threshold" in updates:
                th = float(updates["fall_threshold"])
                if "fall_detection" not in existing_modules:
                    existing_modules["fall_detection"] = {"enabled": True, "status": "Ready"}
                existing_modules["fall_detection"]["threshold"] = th
                existing_modules["fall_detection"]["confidence_threshold"] = th
                
            if "collision_threshold" in updates:
                th = float(updates["collision_threshold"])
                for col_k in ("vehicle_collision", "vehicle_accident"):
                    if col_k not in existing_modules:
                        existing_modules[col_k] = {"enabled": True, "status": "Ready"}
                    existing_modules[col_k]["threshold"] = th
                    existing_modules[col_k]["confidence_threshold"] = th

            if "fall_enabled" in updates:
                if "fall_detection" not in existing_modules:
                    existing_modules["fall_detection"] = {"status": "Ready", "threshold": 0.45}
                existing_modules["fall_detection"]["enabled"] = bool(updates["fall_enabled"])

            if "collision_enabled" in updates:
                for col_k in ("vehicle_collision", "vehicle_accident"):
                    if col_k not in existing_modules:
                        existing_modules[col_k] = {"status": "Ready", "threshold": 0.45}
                    existing_modules[col_k]["enabled"] = bool(updates["collision_enabled"])

            if "modules" in updates and isinstance(updates["modules"], dict):
                existing_modules.update(updates["modules"])

            fields = ["modules_json = ?"]
            params = [json.dumps(existing_modules)]

            if "name" in updates:
                fields.append("name = ?")
                params.append(updates["name"])
            if "description" in updates:
                fields.append("description = ?")
                params.append(updates["description"])
            if "sensitivity" in updates:
                fields.append("sensitivity = ?")
                params.append(float(updates["sensitivity"]))
            if "alert_cooldown" in updates:
                fields.append("alert_cooldown = ?")
                params.append(int(updates["alert_cooldown"]))
            if "restricted_zones" in updates:
                fields.append("restricted_zones_json = ?")
                params.append(json.dumps(updates["restricted_zones"]))

            fields.append("updated_at = ?")
            params.append(_now())
            params.append(profile_id)

            sql = f"UPDATE surveillance_profiles SET {', '.join(fields)} WHERE id = ?"
            cur = conn.execute(sql, tuple(params))
            return cur.rowcount > 0

    # -------------------------------------------------------------
    # Audit Logging
    # -------------------------------------------------------------
    def log_audit(self, user_email: Optional[str], action: str, details: Optional[str] = None, ip_address: Optional[str] = None):
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO audit_logs (user_email, action, details, ip_address, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_email, action, details, ip_address, _now()),
            )

    def list_audit_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    # -------------------------------------------------------------
    # Notification Settings & Delivery History
    # -------------------------------------------------------------
    def get_notification_settings(self, user_id: int = 1) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM notification_settings WHERE user_id = ? ORDER BY id ASC LIMIT 1", (user_id,)).fetchone()
            if not row:
                now = _now()
                # Fetch default email from users table if available
                u_row = conn.execute("SELECT email FROM users WHERE id = ?", (user_id,)).fetchone()
                default_email = u_row["email"] if u_row else "admin@alertvision.local"
                conn.execute(
                    """INSERT INTO notification_settings 
                    (user_id, primary_email, secondary_email, phone_number, email_enabled, push_enabled, sms_enabled,
                     severity_critical, severity_warning, severity_info, categories_json, updated_at)
                    VALUES (?, ?, '', '', 1, 1, 0, 1, 1, 0, ?, ?)""",
                    (user_id, default_email, json.dumps([
                        "Vehicle Proximity & Collision Alert",
                        "Fall & Collapse Alert",
                        "Physical Altercation Alert",
                        "Virtual Restricted Zone Intrusion",
                        "Fire and Smoke Indicator",
                        "Unattended Object Alert"
                    ]), now)
                )
                row = conn.execute("SELECT * FROM notification_settings WHERE user_id = ? ORDER BY id ASC LIMIT 1", (user_id,)).fetchone()

            res = dict(row)
            try:
                res["categories"] = json.loads(res.get("categories_json", "[]"))
            except Exception:
                res["categories"] = []
            res["email_enabled"] = bool(res.get("email_enabled", 1))
            res["push_enabled"] = bool(res.get("push_enabled", 1))
            res["sms_enabled"] = bool(res.get("sms_enabled", 0))
            res["severity_critical"] = bool(res.get("severity_critical", 1))
            res["severity_warning"] = bool(res.get("severity_warning", 1))
            res["severity_info"] = bool(res.get("severity_info", 0))
            return res

    def update_notification_settings(self, data: Dict[str, Any], user_id: int = 1) -> Dict[str, Any]:
        # Ensure row exists
        self.get_notification_settings(user_id)
        now = _now()
        categories = data.get("categories")
        if categories is None:
            categories_json = None
        elif isinstance(categories, list):
            categories_json = json.dumps(categories)
        else:
            categories_json = str(categories)

        with self._connect() as conn:
            conn.execute(
                """UPDATE notification_settings SET
                    primary_email = COALESCE(?, primary_email),
                    secondary_email = COALESCE(?, secondary_email),
                    phone_number = COALESCE(?, phone_number),
                    email_enabled = COALESCE(?, email_enabled),
                    push_enabled = COALESCE(?, push_enabled),
                    sms_enabled = COALESCE(?, sms_enabled),
                    severity_critical = COALESCE(?, severity_critical),
                    severity_warning = COALESCE(?, severity_warning),
                    severity_info = COALESCE(?, severity_info),
                    categories_json = COALESCE(?, categories_json),
                    updated_at = ?
                WHERE user_id = ?""",
                (
                    data.get("primary_email"),
                    data.get("secondary_email"),
                    data.get("phone_number"),
                    1 if data.get("email_enabled") else (0 if "email_enabled" in data else None),
                    1 if data.get("push_enabled") else (0 if "push_enabled" in data else None),
                    1 if data.get("sms_enabled") else (0 if "sms_enabled" in data else None),
                    1 if data.get("severity_critical") else (0 if "severity_critical" in data else None),
                    1 if data.get("severity_warning") else (0 if "severity_warning" in data else None),
                    1 if data.get("severity_info") else (0 if "severity_info" in data else None),
                    categories_json,
                    now,
                    user_id
                )
            )
        return self.get_notification_settings(user_id)

    def record_notification_history(
        self,
        channel: str,
        destination: str,
        subject: str,
        status: str,
        details: Optional[str] = None,
        incident_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        now = _now()
        with self._connect() as conn:
            cur = conn.execute(
                """INSERT INTO notification_history 
                (incident_id, channel, destination, subject, status, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (incident_id, channel, destination, subject, status, details, now)
            )
            rec_id = cur.lastrowid
            row = conn.execute("SELECT * FROM notification_history WHERE id = ?", (rec_id,)).fetchone()
            return dict(row)

    def list_notification_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notification_history ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def find_existing_incident_for_video(
        self,
        category: str,
        source_clean_name: str,
        video_timestamp: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Check if an identical incident was already created for this video footage to prevent duplication."""
        with self._connect() as conn:
            # Match by source name containing the core video filename and same category
            sql = "SELECT * FROM incidents WHERE category = ? AND (source_name LIKE ? OR source_name = ?)"
            params = [category, f"%{source_clean_name}%", source_clean_name]
            if video_timestamp:
                sql += " AND video_timestamp = ?"
                params.append(video_timestamp)
            sql += " ORDER BY id DESC LIMIT 1"
            row = conn.execute(sql, tuple(params)).fetchone()
            return dict(row) if row else None
