"""YOLOv8 object detection wrapper for AlertVision (CPU only)."""
import logging
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

from ultralytics import YOLO

from config import settings

logger = logging.getLogger(__name__)


@dataclass
class Detection:
    """One detected object."""
    label: str
    confidence: float
    box: Tuple[int, int, int, int]  # x1, y1, x2, y2 in pixels


class ObjectDetector:
    def __init__(self, model_name=settings.YOLO_MODEL_NAME,
                 conf=settings.YOLO_CONFIDENCE, imgsz=settings.YOLO_IMAGE_SIZE):
        self.conf = conf
        self.imgsz = imgsz
        self.last_inference_ms = 0.0
        self.model = self._load_model(model_name)
        logger.info("Loaded %s (conf=%.2f, imgsz=%d)", model_name, conf, imgsz)

    @staticmethod
    def _load_model(model_name: str) -> YOLO:
        """Load weights from models/, downloading them on the first run."""
        settings.MODELS_DIR.mkdir(exist_ok=True)
        local_path = settings.MODELS_DIR / model_name
        if local_path.exists():
            return YOLO(str(local_path))
        model = YOLO(model_name)              # Ultralytics downloads it here
        downloaded = Path(model_name)
        if downloaded.exists():               # move it into models/ (ignored by Git)
            shutil.move(str(downloaded), str(local_path))
        return model

    def detect(self, frame) -> List[Detection]:
        """Run YOLOv8 on one BGR frame and return the detections."""
        if frame is None or frame.size == 0:
            raise ValueError("Empty frame passed to detector")

        start = time.perf_counter()
        results = self.model.predict(
            frame, imgsz=self.imgsz, conf=self.conf, device="cpu", verbose=False
        )
        self.last_inference_ms = (time.perf_counter() - start) * 1000

        result = results[0]
        detections = []
        for box in result.boxes:
            class_id = int(box.cls[0])
            x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
            detections.append(
                Detection(result.names[class_id], float(box.conf[0]), (x1, y1, x2, y2))
            )
        return detections