import numpy as np
import pytest
from cryptography.fernet import Fernet

from config import settings
from src.face import security
from src.face.registry import FaceRegistry


def make_emb(seed=0):
    v = np.random.default_rng(seed).normal(size=512)
    return v / np.linalg.norm(v)


def new_registry(env):
    return FaceRegistry(path=env / "faces" / "registry.enc")


def test_register_and_list_has_no_embeddings(registry_env):
    reg = new_registry(registry_env)
    reg.register("Alice", [make_emb(1)], "consent text")
    person = reg.people()[0]
    assert person["name"] == "Alice" and person["consent_at"]
    assert "embeddings" not in person


def test_registry_file_is_encrypted(registry_env):
    reg = new_registry(registry_env)
    reg.register("Alice", [make_emb(1)], "consent text")
    raw = (registry_env / "faces" / "registry.enc").read_bytes()
    assert b"Alice" not in raw and not raw.startswith(b"{")


def test_registry_persists_across_instances(registry_env):
    new_registry(registry_env).register("Alice", [make_emb(1)], "c")
    assert new_registry(registry_env).people()[0]["name"] == "Alice"


def test_duplicate_name_rejected_case_insensitive(registry_env):
    reg = new_registry(registry_env)
    reg.register("Alice", [make_emb(1)], "c")
    with pytest.raises(ValueError):
        reg.register("alice", [make_emb(2)], "c")


def test_wrong_embedding_shape_rejected(registry_env):
    with pytest.raises(ValueError):
        new_registry(registry_env).register("Bob", [np.zeros(10)], "c")


def test_empty_name_rejected(registry_env):
    with pytest.raises(ValueError):
        new_registry(registry_env).register("   ", [make_emb(1)], "c")


def test_delete_removes_identity_everywhere(registry_env):
    reg = new_registry(registry_env)
    pid = reg.register("Alice", [make_emb(1), make_emb(2)], "c")
    assert reg.delete(pid) is True
    assert reg.people() == [] and reg.gallery() == []
    stored = security.decrypt((registry_env / "faces" / "registry.enc").read_bytes()).decode()
    assert pid not in stored and "Alice" not in stored
    audit = (registry_env / "audit.log").read_text()
    assert pid in audit and "deleted" in audit and "Alice" not in audit


def test_delete_unknown_id_returns_false(registry_env):
    assert new_registry(registry_env).delete("nope") is False


def test_wrong_key_raises_and_never_overwrites(registry_env):
    reg = new_registry(registry_env)
    reg.register("Alice", [make_emb(1)], "c")
    path = registry_env / "faces" / "registry.enc"
    before = path.read_bytes()
    security.KEY_FILE.write_bytes(Fernet.generate_key())      # simulate a lost or changed key
    with pytest.raises(ValueError):
        new_registry(registry_env)
    assert path.read_bytes() == before