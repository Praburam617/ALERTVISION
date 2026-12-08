import hashlib
import getpass
import secrets
import sqlite3
import warnings

import pytest

from app.database import Database, hash_password, verify_password
from scripts.reset_login_passwords import (
    TARGET_ROLES,
    _prompt_for_password,
    main,
    reset_passwords,
)


def test_reset_passwords_preserves_data_and_role_access(app_factory):
    app = app_factory()
    database_path = app.config["DATABASE_PATH"]
    passwords = {
        email: secrets.token_urlsafe(18)
        for email in TARGET_ROLES
    }

    conn = sqlite3.connect(database_path)
    original_user_fields = conn.execute(
        "SELECT email, role, is_active, full_name FROM users ORDER BY email"
    ).fetchall()
    original_counts = {
        table: conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        for table in (
            "incidents",
            "surveillance_profiles",
            "notification_settings",
            "notification_history",
        )
    }
    conn.close()

    reset_passwords(database_path, passwords)

    conn = sqlite3.connect(database_path)
    users = conn.execute(
        "SELECT email, role, is_active, full_name, password_hash FROM users ORDER BY email"
    ).fetchall()
    assert [row[:4] for row in users] == original_user_fields
    assert {
        table: conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        for table in original_counts
    } == original_counts
    assert all(
        row[4].startswith("$argon2id$")
        and verify_password(row[4], passwords[row[0]])
        for row in users
        if row[0] in TARGET_ROLES
    )
    conn.close()

    expectations = {
        "admin@alertvision.local": ("/users", 200, "/settings", 200),
        "officer@alertvision.local": ("/monitoring", 200, "/users", 403),
        "viewer@alertvision.local": ("/dashboard", 200, "/settings", 403),
    }
    for email, (allowed_path, allowed_status, denied_path, denied_status) in expectations.items():
        client = app.test_client()
        login = client.post(
            "/login",
            json={"email": email, "password": passwords[email]},
        )
        assert login.status_code == 200
        assert login.get_json()["user"]["role"] == TARGET_ROLES[email]
        assert client.get(allowed_path).status_code == allowed_status
        assert client.get(denied_path).status_code == denied_status
        assert client.post("/logout", json={}).status_code == 200
        assert client.get("/api/auth/me").status_code == 401


def test_database_initialization_preserves_incidents(app_factory):
    app = app_factory()
    database_path = app.config["DATABASE_PATH"]
    conn = sqlite3.connect(database_path)
    conn.execute(
        "INSERT INTO incidents "
        "(incident_code, category, severity, status, source_type, source_name, created_at, summary) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "INC-20261116-preserve",
            "Test",
            "Info",
            "Pending Review",
            "video",
            "person01_walking_d1_uncomp.avi",
            "2026-11-25T00:00:00+00:00",
            "Verify startup does not remove existing incidents.",
        ),
    )
    conn.commit()
    conn.close()

    Database(database_path)

    conn = sqlite3.connect(database_path)
    preserved = conn.execute(
        "SELECT COUNT(*) FROM incidents WHERE incident_code = ?",
        ("INC-20261116-preserve",),
    ).fetchone()[0]
    conn.close()
    assert preserved == 1


def test_reset_refuses_to_change_accounts_with_unexpected_roles(app_factory):
    app = app_factory()
    database_path = app.config["DATABASE_PATH"]
    conn = sqlite3.connect(database_path)
    conn.execute(
        "UPDATE users SET role = 'viewer' WHERE email = 'admin@alertvision.local'"
    )
    before = conn.execute(
        "SELECT email, password_hash FROM users ORDER BY email"
    ).fetchall()
    conn.commit()
    conn.close()

    passwords = {
        email: secrets.token_urlsafe(18)
        for email in TARGET_ROLES
    }
    with pytest.raises(RuntimeError, match="expected 'admin'"):
        reset_passwords(database_path, passwords)

    conn = sqlite3.connect(database_path)
    after = conn.execute(
        "SELECT email, password_hash FROM users ORDER BY email"
    ).fetchall()
    conn.close()
    assert after == before


def test_reset_rolls_back_all_hashes_if_one_update_fails(app_factory):
    app = app_factory()
    database_path = app.config["DATABASE_PATH"]
    conn = sqlite3.connect(database_path)
    before = conn.execute(
        "SELECT email, password_hash FROM users ORDER BY email"
    ).fetchall()
    conn.execute(
        "CREATE TRIGGER reject_viewer_password_update "
        "BEFORE UPDATE OF password_hash ON users "
        "WHEN OLD.email = 'viewer@alertvision.local' "
        "BEGIN SELECT RAISE(ABORT, 'test update rejection'); END"
    )
    conn.commit()
    conn.close()

    passwords = {
        email: secrets.token_urlsafe(18)
        for email in TARGET_ROLES
    }
    with pytest.raises(sqlite3.IntegrityError, match="test update rejection"):
        reset_passwords(database_path, passwords)

    conn = sqlite3.connect(database_path)
    after = conn.execute(
        "SELECT email, password_hash FROM users ORDER BY email"
    ).fetchall()
    conn.close()
    assert after == before


def test_terminal_entry_is_hidden_and_uses_configured_database(tmp_path, monkeypatch, capsys):
    data_directory = tmp_path / "configured-data"
    data_directory.mkdir()
    database_path = data_directory / "alertvision.db"
    Database(str(database_path))

    passwords = {
        email: secrets.token_urlsafe(18)
        for email in TARGET_ROLES
    }
    prompts = iter(
        password
        for email in TARGET_ROLES
        for password in (passwords[email], passwords[email])
    )
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("DATA_DIR", str(data_directory))
    monkeypatch.setattr(
        "scripts.reset_login_passwords.getpass.getpass",
        lambda _prompt: next(prompts),
    )

    assert main() == 0
    output = capsys.readouterr().out
    assert all(password not in output for password in passwords.values())
    assert "Password hash updated: admin@alertvision.local" in output


def test_password_prompt_fails_closed_if_terminal_cannot_hide_input(monkeypatch):
    def warn_that_input_would_be_echoed(_prompt):
        warnings.warn("Echo cannot be disabled.", getpass.GetPassWarning)

    monkeypatch.setattr(
        "scripts.reset_login_passwords.getpass.getpass",
        warn_that_input_would_be_echoed,
    )
    with pytest.raises(getpass.GetPassWarning):
        _prompt_for_password("admin@alertvision.local")


def test_hash_password_uses_argon2id_and_auth_verifies_it():
    password = secrets.token_urlsafe(18)
    password_hash = hash_password(password)

    assert password_hash.startswith("$argon2id$")
    assert verify_password(password_hash, password)
    assert not verify_password(password_hash, secrets.token_urlsafe(18))


def test_legacy_pbkdf2_hashes_remain_verifiable():
    password = secrets.token_urlsafe(18)
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000,
    )
    legacy_hash = f"pbkdf2:sha256:100000${salt}${digest.hex()}"

    assert verify_password(legacy_hash, password)
    assert not verify_password(legacy_hash, secrets.token_urlsafe(18))
