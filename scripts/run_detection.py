"""Live YOLOv8 object detection on the webcam. S = screenshot, Q = quit."""
import logging
import sys
import time
from pathlib import Path

import cv2

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings
from src.detection.detector import ObjectDetector
from src.detection.drawing import draw_detections

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("run_detection")

detector = ObjectDetector()

source = settings.camera_source()
cap = cv2.VideoCapture(source, cv2.CAP_DSHOW) if isinstance(source, int) else cv2.VideoCapture(source)
if not cap.isOpened():
    sys.exit("ERROR: could not open the camera.")
cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.FRAME_WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.FRAME_HEIGHT)

detections, frame_no, errors, shots = [], 0, 0, 0
avg_dt, fps, last_time = 0.0, 0.0, time.perf_counter()

try:
    while True:
        ok, frame = cap.read()
        if not ok:
            log.warning("Failed to read a frame")
            errors += 1
            if errors >= settings.MAX_CONSECUTIVE_ERRORS:
                log.error("Too many camera errors, stopping")
                break
            continue

        if frame_no % settings.DETECT_EVERY_N_FRAMES == 0:
            try:
                detections = detector.detect(frame)
                errors = 0
            except Exception as err:
                log.error("Detection failed: %s", err)
                errors += 1
                if errors >= settings.MAX_CONSECUTIVE_ERRORS:
                    break
        frame_no += 1

        now = time.perf_counter()
        dt = now - last_time
        avg_dt = dt if avg_dt == 0 else 0.9 * avg_dt + 0.1 * dt
        fps = 1 / avg_dt
        last_time = now

        draw_detections(frame, detections)
        info = f"FPS {fps:.1f} | YOLO {detector.last_inference_ms:.0f} ms | objects {len(detections)}"
        cv2.putText(frame, info, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        cv2.imshow("AlertVision - Object Detection", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("s"):
            shots += 1
            path = settings.LOGS_DIR / f"detection_{shots}.png"
            cv2.imwrite(str(path), frame)
            log.info("Saved %s", path)
finally:
    cap.release()
    cv2.destroyAllWindows()