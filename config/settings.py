"""Central configuration for AlertVision. Every module reads settings from here."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Folders
DATA_DIR = BASE_DIR / "data"
MODELS_DIR = BASE_DIR / "models"
LOGS_DIR = BASE_DIR / "logs"

# Camera (0 = laptop webcam; later this can be an RTSP/IP camera URL)
CAMERA_SOURCE = os.environ.get("ALERTVISION_CAMERA", "0")
FRAME_WIDTH = 640
FRAME_HEIGHT = 480

# Detection (used from Stage 2)
YOLO_MODEL_NAME = "yolov8n.pt"
YOLO_CONFIDENCE = 0.40
YOLO_IMAGE_SIZE = 320  # smaller = faster on CPU

# --- Stage 3: face recognition ---
FACE_MIN_DETECT_PROB = 0.95        # ignore weak face detections
FACE_MIN_SIZE_PX = 60              # ignore faces smaller than this
FACE_IMAGE_SIZE = 160              # FaceNet input size
FACE_CROP_MARGIN = 0.20            # extra space around the face box (fraction of box size)
FACE_MATCH_SIMILARITY = 0.65
FACE_UNCERTAIN_SIMILARITY = 0.45
FACE_MARGIN_BETWEEN_PEOPLE = 0.05  # best match must beat the runner-up by this much

def camera_source():
    """Return an int for a webcam index or a string for a stream URL."""
    return int(CAMERA_SOURCE) if CAMERA_SOURCE.isdigit() else CAMERA_SOURCE
# --- Stage 2: detection tuning ---
DETECT_EVERY_N_FRAMES = 2   # run YOLO on every 2nd frame, reuse results in between (saves CPU)
HIGHLIGHT_CLASSES = {"person", "car", "bicycle", "motorcycle"}
MAX_CONSECUTIVE_ERRORS = 30
SNAPSHOT_IMAGE_SIZE = 640
# --- Stage 3: storage and registration ---
KEY_DIR = Path(os.environ.get("ALERTVISION_KEY_DIR", Path.home() / ".alertvision"))
FACE_DATA_DIR = DATA_DIR / "faces"
FACE_REGISTRY_PATH = FACE_DATA_DIR / "registry.enc"
FACE_AUDIT_LOG = FACE_DATA_DIR / "audit.log"
REGISTRATION_SAMPLES = 5
REGISTRATION_MIN_SELF_SIMILARITY = 0.55   # samples must look like the same person

# --- Stage 4: video pipeline ---
FACE_EVERY_N_FRAMES = 3                 # run the face pipeline on every 3rd processed frame
FACE_ONLY_WHEN_PERSON_SEEN = False       # skip faces unless YOLO sees a person (saves CPU)
RECONNECT_AFTER_FAILED_READS = 30       # consecutive failed reads before reconnecting
RECONNECT_MAX_ATTEMPTS = 5
RECONNECT_DELAY_SEC = 2.0

# --- Stage 5: activity analysis ---
KTH_DIR = DATA_DIR / "kth"
POSE_MODEL_NAME = "yolov8n-pose.pt"
POSE_IMAGE_SIZE = 640        # to be decided from the sample test
POSE_CONFIDENCE = 0.25