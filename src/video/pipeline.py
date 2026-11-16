"""Combines YOLOv8 object detection and FaceNet recognition on each frame."""
import logging
from dataclasses import dataclass, field
from typing import List

from config import settings
from src.detection.detector import Detection, ObjectDetector
from src.face.embedder import FaceEmbedder
from src.face.recognizer import FaceRecognizer, Recognition
from src.face.registry import FaceRegistry

log = logging.getLogger(__name__)


@dataclass
class FaceOutcome:
    box: tuple
    detect_prob: float
    recognition: Recognition


@dataclass
class FrameResult:
    detections: List[Detection] = field(default_factory=list)
    faces: List[FaceOutcome] = field(default_factory=list)
    yolo_ms: float = 0.0
    face_ms: float = 0.0


class Pipeline:
    def __init__(self, detector=None, embedder=None, registry=None, recognizer=None):
        """Components can be injected for testing; by default the real models are loaded."""
        self.detector = detector or ObjectDetector()
        self.embedder = embedder or FaceEmbedder()
        self.registry = registry or FaceRegistry()
        self.recognizer = recognizer or FaceRecognizer(self.registry)
        self._n = 0
        self._detections: List[Detection] = []
        self._faces: List[FaceOutcome] = []
        self._face_ms = 0.0
        self.errors = 0

    def reload_registry(self):
        self.registry = FaceRegistry()
        self.recognizer = FaceRecognizer(self.registry)

    def process(self, frame) -> FrameResult:
        n = self._n
        self._n += 1

        # 1. Object detection every Nth frame; in between, reuse the last result
        if n % settings.DETECT_EVERY_N_FRAMES == 0:
            try:
                self._detections = self.detector.detect(frame)
            except Exception as err:
                self.errors += 1
                self._detections = []
                log.error("Object detection failed: %s", err)

        # 2. Face recognition, only when a person is in view (if gating is on)
        person_seen = any(d.label == "person" for d in self._detections)
        if settings.FACE_ONLY_WHEN_PERSON_SEEN and not person_seen:
            self._faces = []
            self._face_ms = 0.0                  # the face pipeline is not running
        elif n % settings.FACE_EVERY_N_FRAMES == 0:
            try:
                self._faces = [FaceOutcome(f.box, f.detect_prob, self.recognizer.identify(f.embedding))
                               for f in self.embedder.extract(frame)]
                self._face_ms = self.embedder.last_detect_ms + self.embedder.last_embed_ms
            except Exception as err:
                self.errors += 1
                self._faces = []
                self._face_ms = 0.0
                log.error("Face pipeline failed: %s", err)

        return FrameResult(list(self._detections), list(self._faces),
                           self.detector.last_inference_ms, self._face_ms)