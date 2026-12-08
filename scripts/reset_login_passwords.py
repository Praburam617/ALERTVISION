"""Reset the three built-in AlertVision account passwords interactively."""
import getpass
import sqlite3
import sys
import warnings
from pathlib import Path
from typing import Dict, Union


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import build_config
from app.database import hash_password


TARGET_ROLES = {
    "admin@alertvision.local": "admin",
    "officer@alertvision.local": "security_officer",
    "viewer@alertvision.local": "viewer",
}
MIN_PASSWORD_LENGTH = 12


def _validate_accounts(conn: sqlite3.Connection) -> None:
    for email, expected_role in TARGET_ROLES.items():
        row = conn.execute(
            "SELECT role, is_active FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if row is None:
            raise RuntimeError(f"Required account is missing: {email}")
        if row["role"] != expected_role:
            raise RuntimeError(
                f"Account {email} has role {row['role']!r}; expected {expected_role!r}."
            )
        if not row["is_active"]:
            raise RuntimeError(f"Account is inactive: {email}")


def _existing_database_uri(database_path: Union[str, Path], mode: str) -> str:
    path = Path(database_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Configured SQLite database does not exist: {path}")
    return path.as_uri() + f"?mode={mode}"


def validate_accounts(database_path: Union[str, Path]) -> None:
    """Confirm target users exist and are active with their expected roles."""
    uri = _existing_database_uri(database_path, "ro")
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        _validate_accounts(conn)
    finally:
        conn.close()


def reset_passwords(database_path: Union[str, Path], passwords: Dict[str, str]) -> None:
    """Atomically update only password_hash for the three expected active users."""
    if set(passwords) != set(TARGET_ROLES):
        raise ValueError("A new password must be supplied for each of the three accounts.")
    for password in passwords.values():
        if len(password) < MIN_PASSWORD_LENGTH:
            raise ValueError(
                f"Passwords must be at least {MIN_PASSWORD_LENGTH} characters long."
            )

    password_hashes = {}
    for email, password in passwords.items():
        password_hash = hash_password(password)
        if not password_hash.startswith("$argon2id$"):
            raise RuntimeError(
                "The installed password hasher did not produce an Argon2id hash."
            )
        password_hashes[email] = password_hash

    uri = _existing_database_uri(database_path, "rw")
    conn = sqlite3.connect(uri, uri=True, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        _validate_accounts(conn)
        for email, expected_role in TARGET_ROLES.items():
            cursor = conn.execute(
                "UPDATE users SET password_hash = ? "
                "WHERE email = ? AND role = ? AND is_active = 1",
                (password_hashes[email], email, expected_role),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(f"Could not update exactly one account: {email}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _prompt_for_password(email: str) -> str:
    while True:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass(f"New password for {email}: ")
        if len(password) < MIN_PASSWORD_LENGTH:
            print(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            confirmation = getpass.getpass(f"Confirm password for {email}: ")
        if password != confirmation:
            print("Passwords did not match; try again.")
            continue
        return password


def main() -> int:
    database_path = Path(build_config()["DATABASE_PATH"]).expanduser().resolve()
    validate_accounts(database_path)
    print(f"Database: {database_path}")
    for email, role in TARGET_ROLES.items():
        print(f"Ready: {email} ({role}, active)")
    print("Enter new passwords; input will not be displayed.")

    passwords = {
        email: _prompt_for_password(email)
        for email in TARGET_ROLES
    }
    reset_passwords(database_path, passwords)
    for email in TARGET_ROLES:
        print(f"Password hash updated: {email}")
    print("No other user fields or database records were changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
