import json
from pathlib import Path

import pytest

from app.settings_store import DEFAULTS, SettingsStore, SettingsValidationError

URL = "/api/admin/settings"


def test_requires_auth(client):
    assert client.get(URL).status_code == 401
    assert client.patch(URL, json={"YOLO_IMAGE_SIZE": 416}).status_code == 401


def test_defaults(client, auth):
    body = client.get(URL, headers=auth).get_json()
    assert body["settings"] == DEFAULTS
    assert body["version"] == 1 and body["last_changed"]


def test_patch_updates_and_bumps_version(client, auth):
    r = client.patch(URL, json={"DETECT_EVERY_N_FRAMES": 4, "YOLO_IMAGE_SIZE": 416}, headers=auth)
    assert r.status_code == 200
    body = r.get_json()
    assert body["changed"] is True and body["version"] == 2 and body["applies_on_camera_restart"] is True
    assert body["settings"]["DETECT_EVERY_N_FRAMES"] == 4
    assert body["settings"]["FACE_EVERY_N_FRAMES"] == DEFAULTS["FACE_EVERY_N_FRAMES"]


def test_put_behaves_like_patch(client, auth):
    r = client.put(URL, json={"FACE_ONLY_WHEN_PERSON_SEEN": True}, headers=auth)
    assert r.status_code == 200 and r.get_json()["settings"]["FACE_ONLY_WHEN_PERSON_SEEN"] is True


def test_noop_patch_does_not_bump_version(client, auth):
    r = client.patch(URL, json={"DETECT_EVERY_N_FRAMES": DEFAULTS["DETECT_EVERY_N_FRAMES"]}, headers=auth)
    body = r.get_json()
    assert body["changed"] is False and body["version"] == 1 and body["applies_on_camera_restart"] is False


@pytest.mark.parametrize("payload", [
    {"UNKNOWN_KEY": 1},
    {"DETECT_EVERY_N_FRAMES": 0},
    {"DETECT_EVERY_N_FRAMES": 31},
    {"DETECT_EVERY_N_FRAMES": "3"},
    {"DETECT_EVERY_N_FRAMES": True},
    {"DETECT_EVERY_N_FRAMES": 2.5},
    {"FACE_EVERY_N_FRAMES": None},
    {"FACE_ONLY_WHEN_PERSON_SEEN": "yes"},
    {"FACE_ONLY_WHEN_PERSON_SEEN": 1},
    {"YOLO_IMAGE_SIZE": 330},
    {"YOLO_IMAGE_SIZE": 0},
    {"YOLO_IMAGE_SIZE": 2048},
])
def test_invalid_values_rejected_and_nothing_changes(client, auth, payload):
    r = client.patch(URL, json=payload, headers=auth)
    assert r.status_code == 400
    assert r.get_json()["error"] == "validation_error" and r.get_json()["details"]
    after = client.get(URL, headers=auth).get_json()
    assert after["settings"] == DEFAULTS and after["version"] == 1


def test_partial_failure_applies_nothing(client, auth):
    r = client.patch(URL, json={"DETECT_EVERY_N_FRAMES": 5, "YOLO_IMAGE_SIZE": 333}, headers=auth)
    assert r.status_code == 400
    assert list(r.get_json()["details"]) == ["YOLO_IMAGE_SIZE"]
    assert client.get(URL, headers=auth).get_json()["settings"]["DETECT_EVERY_N_FRAMES"] == 2


def test_body_must_be_object(client, auth):
    assert client.patch(URL, data="nope", headers=auth).status_code == 400
    assert client.patch(URL, json=[1], headers=auth).status_code == 400


def test_settings_persist_across_restart(app, client, auth):
    client.patch(URL, json={"FACE_EVERY_N_FRAMES": 7}, headers=auth)
    reloaded = SettingsStore(app.config["SETTINGS_PATH"])
    assert reloaded.snapshot()["FACE_EVERY_N_FRAMES"] == 7
    assert reloaded.info()["version"] == 2


def test_corrupt_file_falls_back_to_defaults_and_is_preserved(tmp_path):
    path = tmp_path / "s.json"
    path.write_text("{not valid json", encoding="utf-8")
    store = SettingsStore(path)
    assert store.snapshot() == DEFAULTS
    assert list(tmp_path.glob("s.json.corrupt-*"))
    assert json.loads(path.read_text())["values"] == DEFAULTS


def test_invalid_stored_values_replaced_by_defaults(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"version": 5, "updated_at": "2026-01-01T00:00:00+00:00",
                                "values": {"YOLO_IMAGE_SIZE": 333, "DETECT_EVERY_N_FRAMES": 6, "JUNK": 1}}))
    store = SettingsStore(path)
    snap = store.snapshot()
    assert snap["YOLO_IMAGE_SIZE"] == DEFAULTS["YOLO_IMAGE_SIZE"] and snap["DETECT_EVERY_N_FRAMES"] == 6
    assert "JUNK" not in snap and store.info()["version"] == 5


def test_failed_write_keeps_memory_unchanged(tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "s.json")

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(store, "_write", boom)
    with pytest.raises(OSError):
        store.update({"DETECT_EVERY_N_FRAMES": 9})
    assert store.snapshot()["DETECT_EVERY_N_FRAMES"] == DEFAULTS["DETECT_EVERY_N_FRAMES"]
    assert store.info()["version"] == 1


def test_update_validation_error_type(tmp_path):
    store = SettingsStore(tmp_path / "s.json")
    with pytest.raises(SettingsValidationError) as exc:
        store.update({"NOPE": 1})
    assert "NOPE" in exc.value.errors
    with pytest.raises(SettingsValidationError):
        store.update("not a dict")


def test_no_temp_files_left_behind(app, client, auth):
    client.patch(URL, json={"FACE_EVERY_N_FRAMES": 8}, headers=auth)
    assert not list(Path(app.config["SETTINGS_PATH"]).parent.glob("*.tmp"))
