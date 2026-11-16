"""YOLOv8n-pose wrapper: 17 COCO keypoints per detected person (CPU only)."""
import logging
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List

import numpy as np
from ultralytics import YOLO

from config import settings

logger = logging.getLogger(__name__)

KEYPOINT_NAMES = ["nose", "left_eye", "right_eye", "left_ear", "right_ear",
                  "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
                  "left_wrist", "right_wrist", "left_hip", "right_hip",
                  "left_knee", "right_knee", "left_ankle", "right_ankle"]
SKELETON = [(0, 1), (0, 2), (1, 3), (2, 4), (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),
            (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16)]


@dataclass
class Pose:
    box: tuple               # x1, y1, x2, y2
    person_conf: float
    keypoints: np.ndarray    # (17, 2) pixel coordinates in the input frame
    kp_conf: np.ndarray      # (17,) confidence per keypoint


class PoseEstimator:
    def __init__(self, model_name=settings.POSE_MODEL_NAME,
                 imgsz=settings.POSE_IMAGE_SIZE, conf=settings.POSE_CONFIDENCE):
        self.imgsz, self.conf = imgsz, conf
        self.last_inference_ms = 0.0
        self.model = self._load_model(model_name)

    @staticmethod
    def _load_model(model_name: str) -> YOLO:
        settings.MODELS_DIR.mkdir(exist_ok=True)
        local = settings.MODELS_DIR / model_name
        if local.exists():
            return YOLO(str(local))
        model = YOLO(model_name)                  # downloads on the first run
        downloaded = Path(model_name)
        if downloaded.exists():
            shutil.move(str(downloaded), str(local))
        return model

    def estimate(self, frame) -> List[Pose]:
        if frame is None or frame.size == 0:
            raise ValueError("Empty frame passed to PoseEstimator")
        start = time.perf_counter()
        results = self.model.predict(frame, imgsz=self.imgsz, conf=self.conf,
                                     device="cpu", verbose=False)
        self.last_inference_ms = (time.perf_counter() - start) * 1000
        r = results[0]
        if r.keypoints is None or r.boxes is None or len(r.boxes) == 0:
            return []
        xy = r.keypoints.xy.cpu().numpy()
        kc = (r.keypoints.conf.cpu().numpy() if r.keypoints.conf is not None
              else np.ones(xy.shape[:2]))
        boxes = r.boxes.xyxy.cpu().numpy()
        confs = r.boxes.conf.cpu().numpy()
        return [Pose(tuple(int(v) for v in boxes[i]), float(confs[i]), xy[i], kc[i])
                for i in range(len(xy))]