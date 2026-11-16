from types import SimpleNamespace

from config import settings
from src.detection.detector import Detection
from src.face.recognizer import Recognition, Status
from src.video.pipeline import Pipeline

FRAME = object()   # the fakes ignore the frame


class FakeDetector:
    last_inference_ms = 5.0

    def __init__(self, labels):
        self.labels, self.calls, self.fail = labels, 0, False

    def detect(self, frame):
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        return [Detection(label, 0.9, (0, 0, 10, 10)) for label in self.labels]


class FakeEmbedder:
    last_detect_ms, last_embed_ms = 20.0, 30.0

    def __init__(self):
        self.calls = 0

    def extract(self, frame):
        self.calls += 1
        return [SimpleNamespace(box=(1, 1, 9, 9), detect_prob=0.99, embedding=None)]


class FakeRecognizer:
    def identify(self, embedding):
        return Recognition(Status.UNKNOWN, None, None, 0.1, 0.0, None)


def make(labels, monkeypatch, gated=True, detect_every=1, face_every=1):
    monkeypatch.setattr(settings, "DETECT_EVERY_N_FRAMES", detect_every)
    monkeypatch.setattr(settings, "FACE_EVERY_N_FRAMES", face_every)
    monkeypatch.setattr(settings, "FACE_ONLY_WHEN_PERSON_SEEN", gated)
    detector, embedder = FakeDetector(labels), FakeEmbedder()
    return Pipeline(detector, embedder, object(), FakeRecognizer()), detector, embedder


def test_no_person_skips_face_pipeline(monkeypatch):
    pipe, _, emb = make(["car"], monkeypatch)
    result = pipe.process(FRAME)
    assert emb.calls == 0 and result.faces == [] and result.face_ms == 0.0


def test_person_runs_face_pipeline(monkeypatch):
    pipe, _, emb = make(["person"], monkeypatch)
    result = pipe.process(FRAME)
    assert emb.calls == 1 and len(result.faces) == 1
    assert result.faces[0].recognition.status == Status.UNKNOWN
    assert result.face_ms == 50.0


def test_gating_off_runs_faces_without_a_person(monkeypatch):
    pipe, _, emb = make([], monkeypatch, gated=False)
    pipe.process(FRAME)
    assert emb.calls == 1


def test_detection_runs_every_nth_frame(monkeypatch):
    pipe, det, _ = make(["person"], monkeypatch, detect_every=3)
    for _ in range(6):
        pipe.process(FRAME)
    assert det.calls == 2


def test_detector_error_is_counted_not_raised(monkeypatch):
    pipe, det, _ = make(["person"], monkeypatch)
    det.fail = True
    result = pipe.process(FRAME)
    assert pipe.errors == 1 and result.detections == []


def test_face_pipeline_error_is_counted_not_raised(monkeypatch):
    pipe, _, emb = make(["person"], monkeypatch)

    def broken(frame):
        raise RuntimeError("boom")

    emb.extract = broken
    result = pipe.process(FRAME)
    assert pipe.errors == 1 and result.faces == [] and result.face_ms == 0.0