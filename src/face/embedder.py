"""Face detection (MTCNN) and FaceNet embeddings (InceptionResnetV1), CPU only."""
import logging
import time
from dataclasses import dataclass
from typing import List, Tuple

import cv2
import numpy as np
import torch
from facenet_pytorch import MTCNN, InceptionResnetV1

from config import settings

logger = logging.getLogger(__name__)


@dataclass
class FaceResult:
    """One face found in a frame."""
    box: Tuple[int, int, int, int]   # x1, y1, x2, y2
    detect_prob: float               # MTCNN confidence that this is a face
    embedding: np.ndarray            # 512 numbers, length 1 (L2-normalised)


class FaceEmbedder:
    def __init__(self):
        self.device = torch.device("cpu")
        self.detector = MTCNN(keep_all=True, device=self.device,
                              min_face_size=settings.FACE_MIN_SIZE_PX)
        # Downloads the pre-trained weights (about 100 MB) on the first run
        self.model = InceptionResnetV1(pretrained="vggface2").eval().to(self.device)
        self.last_detect_ms = 0.0
        self.last_embed_ms = 0.0
        logger.info("Face detector and FaceNet model loaded (CPU)")

    def extract(self, frame_bgr) -> List[FaceResult]:
        """Find faces in a BGR frame and return one embedding per usable face."""
        if frame_bgr is None or frame_bgr.size == 0:
            raise ValueError("Empty frame passed to FaceEmbedder")

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        t0 = time.perf_counter()
        boxes, probs = self.detector.detect(rgb)
        self.last_detect_ms = (time.perf_counter() - t0) * 1000
        self.last_embed_ms = 0.0
        if boxes is None:
            return []

        h, w = rgb.shape[:2]
        crops, kept = [], []
        for box, prob in zip(boxes, probs):
            if prob is None or prob < settings.FACE_MIN_DETECT_PROB:
                continue
            x1, y1, x2, y2 = box
            bw, bh = x2 - x1, y2 - y1
            if min(bw, bh) < settings.FACE_MIN_SIZE_PX:
                continue
            m = settings.FACE_CROP_MARGIN
            cx1, cy1 = int(max(0, x1 - m * bw)), int(max(0, y1 - m * bh))
            cx2, cy2 = int(min(w, x2 + m * bw)), int(min(h, y2 + m * bh))
            crop = rgb[cy1:cy2, cx1:cx2]
            if crop.size == 0:
                continue
            crop = cv2.resize(crop, (settings.FACE_IMAGE_SIZE, settings.FACE_IMAGE_SIZE))
            crops.append(crop)
            kept.append(((int(x1), int(y1), int(x2), int(y2)), float(prob)))
        if not crops:
            return []

        batch = torch.from_numpy(np.stack(crops)).permute(0, 3, 1, 2).float()
        batch = (batch - 127.5) / 128.0          # FaceNet's expected scaling
        t1 = time.perf_counter()
        with torch.no_grad():
            embeddings = self.model(batch).cpu().numpy()
        self.last_embed_ms = (time.perf_counter() - t1) * 1000
        embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)

        return [FaceResult(box, prob, emb) for (box, prob), emb in zip(kept, embeddings)]


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Both inputs are L2-normalised, so the dot product is the cosine similarity."""
    return float(np.dot(a, b))