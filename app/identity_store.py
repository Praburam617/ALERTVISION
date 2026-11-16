"""SQLite identity store. 'Delete' = irreversible anonymisation of personal data."""
import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("alertvision.identities")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS identities (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    notes         TEXT,
    created_at    TEXT NOT NULL,
    anonymised_at TEXT
)
"""


def _now():
    return datetime.now(timezone.utc).isoformat()


def _record(row):
    if row is None:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "notes": row["notes"],
        "created_at": row["created_at"],
        "anonymised": row["anonymised_at"] is not None,
        "anonymised_at": row["anonymised_at"],
    }


class IdentityStore:
    def __init__(self, path):
        self.path = str(path)
        self._hooks = []
        self._hooks_lock = threading.Lock()
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(_SCHEMA)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def add_anonymise_hook(self, func):
        """Register func(identity_id) to erase related data (e.g. face embeddings).
        Hooks run on every anonymise call, so a failed cleanup can be retried."""
        with self._hooks_lock:
            self._hooks.append(func)

    def ping(self):
        with self._connect() as conn:
            conn.execute("SELECT 1").fetchone()
        return True

    def create(self, name, notes=None):
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO identities (name, notes, created_at) VALUES (?, ?, ?)",
                (name, notes, _now()),
            )
            new_id = cur.lastrowid
        return self.get(new_id)

    def get(self, identity_id):
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM identities WHERE id = ?", (identity_id,)).fetchone()
        return _record(row)

    def list(self, include_anonymised=False, limit=100, offset=0):
        sql = "SELECT * FROM identities"
        if not include_anonymised:
            sql += " WHERE anonymised_at IS NULL"
        sql += " ORDER BY id LIMIT ? OFFSET ?"
        with self._connect() as conn:
            rows = conn.execute(sql, (limit, offset)).fetchall()
        return [_record(r) for r in rows]

    def anonymise(self, identity_id):
        """Returns (record, cleanup_failures) or None when the id does not exist."""
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM identities WHERE id = ?", (identity_id,)).fetchone()
            if row is None:
                return None
            conn.execute(
                "UPDATE identities SET name = ?, notes = NULL, anonymised_at = ? "
                "WHERE id = ? AND anonymised_at IS NULL",
                ("anonymised-%d" % identity_id, _now(), identity_id),
            )
        failures = 0
        with self._hooks_lock:
            hooks = list(self._hooks)
        for hook in hooks:
            try:
                hook(identity_id)
            except Exception:
                failures += 1
                log.exception("anonymise cleanup hook failed for identity id=%s", identity_id)
        log.info("identity id=%s anonymised", identity_id)
        return self.get(identity_id), failures

    def counts(self):
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM identities WHERE anonymised_at IS NULL").fetchone()[0]
            anon = conn.execute("SELECT COUNT(*) FROM identities WHERE anonymised_at IS NOT NULL").fetchone()[0]
        return {"total": total, "anonymised": anon}
