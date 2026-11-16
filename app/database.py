"""Unified SQLite database manager for AlertVision 2.0.

Provides thread-safe persistence for:
- Users & Role-Based Access Control (Admin, Security Officer, Viewer)
- Argon2 password hashing
- Incidents & Evidence tracking
- Industry Surveillance Profiles (Hospital, Parking, Jewellery, Bank, College, Warehouse, Custom)
- Audit Logging
"""
import json
import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from argon2 import PasswordHasher
    from argon2.exceptions import VerifyMismatchError
    _hasher = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=1)
except ImportError:
    _hasher = None
    import hashlib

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
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str) -> str:
    """Hash password using Argon2id."""
    if _hasher is not None:
        return _hasher.hash(password)
    # Secure fallback if argon2 is unavailable
    import secrets
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000)
    return f"pbkdf2:sha256:100000${salt}${dk.hex()}"


def verify_password(hash_str: str, password: str) -> bool:
    """Verify password against stored Argon2id hash."""
    if not hash_str or not password:
        return False
    if _hasher is not None and hash_str.startswith("$argon2"):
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


class Database:
    """Thread-safe Database manager for AlertVision 2.0."""

    def __init__(self, db_path: str):
        self.path = str(db_path)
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
        users = [
            ("admin@alertvision.local", hash_password("Admin@AlertVision2026!"), "System Administrator", "admin", 1, now),
            ("officer@alertvision.local", hash_password("Officer@AlertVision2026!"), "Senior Security Officer", "security_officer", 1, now),
            ("viewer@alertvision.local", hash_password("Viewer@AlertVision2026!"), "Surveillance Auditor", "viewer", 1, now),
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
                (incident_code, category, severity, status, source_type, source_name, video_timestamp, created_at, confidence, screenshot_path, video_clip_path, summary, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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

        return {
            "total_incidents": total,
            "critical_alerts": critical,
            "pending_incidents": pending,
            "confirmed_incidents": confirmed,
            "false_alerts": false_alerts,
            "resolved_incidents": resolved,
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
                item["modules"] = json.loads(item["modules_json"])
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
            item["modules"] = json.loads(item["modules_json"])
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
            item["modules"] = json.loads(item["modules_json"])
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

    def update_profile(self, profile_id: str, updates: Dict[str, Any]) -> bool:
        with self._connect() as conn:
            fields = []
            params = []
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
            if "modules" in updates:
                fields.append("modules_json = ?")
                params.append(json.dumps(updates["modules"]))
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
