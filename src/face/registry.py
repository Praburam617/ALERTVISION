"""Encrypted store for registered identities (embeddings only, never photos)."""
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Tuple

import numpy as np

from config import settings
from src.face import security

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class FaceRegistry:
    def __init__(self, path=settings.FACE_REGISTRY_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        security.restrict_to_current_user(self.path.parent)
        self._data = {"version": 1, "people": {}}
        self._load()

    def _load(self):
        if not self.path.exists():
            return
        # If decryption fails we raise and never overwrite the file.
        raw = security.decrypt(self.path.read_bytes())
        self._data = json.loads(raw.decode("utf-8"))

    def _save(self):
        token = security.encrypt(json.dumps(self._data).encode("utf-8"))
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(token)
        os.replace(tmp, self.path)           # atomic replace: no half-written registry

    def _audit(self, action: str, person_id: str):
        # The audit log holds ids and times only, no names and no biometric data.
        with open(settings.FACE_AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(f"{_now()} {action} {person_id}\n")

    def register(self, name: str, embeddings: List[np.ndarray], consent_text: str) -> str:
        name = name.strip()
        if not name or len(name) > 60:
            raise ValueError("Name must be 1-60 characters")
        if any(p["name"].lower() == name.lower() for p in self._data["people"].values()):
            raise ValueError(f"'{name}' is already registered")
        if not embeddings:
            raise ValueError("No embeddings to store")
        for e in embeddings:
            if np.asarray(e).shape != (512,):
                raise ValueError("Each embedding must have 512 values")
        person_id = uuid.uuid4().hex[:8]
        self._data["people"][person_id] = {
            "name": name,
            "created": _now(),
            "consent": {"text": consent_text, "given_at": _now()},
            "embeddings": [np.asarray(e, dtype=float).tolist() for e in embeddings],
        }
        self._save()
        self._audit("registered", person_id)
        return person_id

    def people(self) -> List[dict]:
        """Metadata only. Embeddings are never returned here."""
        return [{"id": pid, "name": p["name"], "samples": len(p["embeddings"]),
                 "created": p["created"], "consent_at": p["consent"]["given_at"]}
                for pid, p in self._data["people"].items()]

    def gallery(self) -> List[Tuple[str, str, np.ndarray]]:
        return [(pid, p["name"], np.array(p["embeddings"], dtype=np.float32))
                for pid, p in self._data["people"].items()]

    def delete(self, person_id: str) -> bool:
        if person_id not in self._data["people"]:
            return False
        del self._data["people"][person_id]
        self._save()
        self._audit("deleted", person_id)
        return True