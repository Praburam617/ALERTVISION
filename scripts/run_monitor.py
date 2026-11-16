"""AlertVision live monitor: webcam -> YOLOv8 + FaceNet -> annotated display.
S = screenshot, R = reload registered faces, Q = quit. Prints a run summary on exit."""
import logging
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings
from src.detection.drawing import draw_detections
from src.video.capture import VideoStream
from src.video.overlay import draw_faces, draw_status
from src.video.pipeline import Pipeline

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("monitor")

pipeline = Pipeline()
log.info("Registered people: %d | face gating: %s",
         len(pipeline.registry.people()), settings.FACE_ONLY_WHEN_PERSON_SEEN)

try:
    stream = VideoStream().start()
except RuntimeError as err:
    sys.exit(f"ERROR: {err}")

last_id, dropped, shots = 0, 0, 0
avg_dt, last_time = 0.0, time.perf_counter()
frame_times, run_start = [], time.perf_counter()
try:
    while True:
        if stream.failed:
            log.error("Camera failed permanently. Exiting.")
            break
        frame, frame_id = stream.read()
        if frame is None or frame_id == last_id:       # no new frame yet
            if cv2.waitKey(5) & 0xFF == ord("q"):
                break
            continue
        if last_id:
            dropped += frame_id - last_id - 1           # frames skipped because we were busy
        last_id = frame_id

        result = pipeline.process(frame)

        now = time.perf_counter()
        dt = now - last_time
        frame_times.append(dt)
        avg_dt = dt if avg_dt == 0 else 0.9 * avg_dt + 0.1 * dt
        last_time = now

        draw_detections(frame, result.detections)
        draw_faces(frame, result.faces)
        draw_status(frame, [
            f"FPS {1 / avg_dt:.1f} | YOLO {result.yolo_ms:.0f} ms | face {result.face_ms:.0f} ms",
            f"dropped {dropped} | reconnects {stream.reconnects} | errors {pipeline.errors}",
        ], warning=None if stream.connected else "CAMERA RECONNECTING...")
        cv2.imshow("AlertVision Monitor", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("r"):
            pipeline.reload_registry()
            log.info("Registry reloaded: %d people", len(pipeline.registry.people()))
        if key == ord("s"):
            shots += 1
            path = settings.LOGS_DIR / f"monitor_{shots}.png"
            cv2.imwrite(str(path), frame)
            log.info("Saved %s", path)
finally:
    stream.stop()                # always release the camera
    cv2.destroyAllWindows()
    runtime = time.perf_counter() - run_start
    if len(frame_times) > 1:
        ms = np.array(frame_times[1:]) * 1000          # skip the first frame (model warm-up)
        print("\n--- RUN SUMMARY ---")
        print(f"runtime {runtime:.0f} s | processed {len(ms)} frames | mean FPS {1000 / ms.mean():.1f}")
        print(f"frame time: mean {ms.mean():.0f} ms | p95 {np.percentile(ms, 95):.0f} ms | max {ms.max():.0f} ms")
        print(f"dropped {dropped} ({dropped / runtime:.1f}/s) | reconnects {stream.reconnects} "
              f"| errors {pipeline.errors}")
    log.info("Stopped cleanly")