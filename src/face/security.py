"""Encryption key management for stored face embeddings (Fernet)."""
import logging
import os
import subprocess
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from config import settings

logger = logging.getLogger(__name__)
KEY_FILE = settings.KEY_DIR / "face.key"


def restrict_to_current_user(path: Path) -> None:
    """Windows only, best effort: remove inherited permissions, allow only the current user."""
    if os.name != "nt" or not os.environ.get("USERNAME"):
        return
    perm = f"{os.environ['USERNAME']}:(OI)(CI)F" if path.is_dir() else f"{os.environ['USERNAME']}:F"
    try:
        subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", perm],
                       check=True, capture_output=True)
    except Exception as err:
        logger.warning("Could not restrict permissions on %s: %s", path, err)


def _load_or_create_key() -> bytes:
    settings.KEY_DIR.mkdir(parents=True, exist_ok=True)
    if not KEY_FILE.exists():
        KEY_FILE.write_bytes(Fernet.generate_key())
        restrict_to_current_user(settings.KEY_DIR)
        logger.info("Created a new encryption key at %s", KEY_FILE)
    return KEY_FILE.read_bytes()


def encrypt(data: bytes) -> bytes:
    return Fernet(_load_or_create_key()).encrypt(data)


def decrypt(token: bytes) -> bytes:
    try:
        return Fernet(_load_or_create_key()).decrypt(token)
    except InvalidToken:
        raise ValueError("Cannot decrypt the face registry: wrong key or corrupted file")