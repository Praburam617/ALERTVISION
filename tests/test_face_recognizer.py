import numpy as np
from config import settings
from src.face.recognizer import FaceRecognizer, Status
from src.face.registry import FaceRegistry

rng = np.random.default_rng(42)

def unit(v):
    return (v / np.linalg.norm(v)).astype(np.float32)

def random_unit():
    return unit(rng.normal(size=512))

def with_similarity(a, sim):
    """A unit vector whose cosine similarity to `a` is exactly `sim`."""
    b = rng.normal(size=512)
    b -= np.dot(b, a) * a
    return unit(sim * a + np.sqrt(1 - sim**2) * unit(b))

def build(env, people):
    reg = FaceRegistry(path=env / "faces" / "registry.enc")
    for name, emb in people.items():
        reg.register(name, [emb], "consent")
    return FaceRecognizer(reg)


def test_empty_gallery_is_unknown(registry_env):
    rec = build(registry_env, {}).identify(random_unit())
    assert rec.status == Status.UNKNOWN and rec.name is None


def test_same_face_is_match_with_name(registry_env):
    a = random_unit()
    rec = build(registry_env, {"Alice": a}).identify(a)
    assert rec.status == Status.MATCH and rec.name == "Alice"


def test_unrelated_face_is_unknown(registry_env):
    rec = build(registry_env, {"Alice": random_unit()}).identify(random_unit())
    assert rec.status == Status.UNKNOWN and rec.name is None


def test_between_thresholds_is_uncertain_and_never_named(registry_env):
    a = random_unit()
    mid = (settings.FACE_MATCH_SIMILARITY + settings.FACE_UNCERTAIN_SIMILARITY) / 2
    rec = build(registry_env, {"Alice": a}).identify(with_similarity(a, mid))
    assert rec.status == Status.UNCERTAIN
    assert rec.name is None and rec.person_id is None  # no identity claim
    assert rec.closest_name == "Alice"  # kept for logs only


def test_two_near_identical_people_are_uncertain(registry_env):
    a = random_unit()
    rec = build(registry_env, {"Alice": a, "Ben": with_similarity(a, 0.99)}).identify(a)
    assert rec.status == Status.UNCERTAIN and rec.name is None


def test_clear_winner_among_two_people_is_match(registry_env):
    a = random_unit()
    rec = build(registry_env, {"Alice": a, "Ben": random_unit()}).identify(a)
    assert rec.status == Status.MATCH and rec.name == "Alice"