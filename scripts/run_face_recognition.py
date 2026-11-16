"""Live face recognition. R = reload registry, Q = quit."""
import logging
import sys
from pathlib import Path

import cv2

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings
from src.face.embedder import FaceEmbedder
from src.face.recognizer import FaceRecognizer, Status
from src.face.registry import FaceRegistry

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

registry = FaceRegistry()
if not registry.people():
    print("No registered people yet: every face will show as unknown.")
recognizer = FaceRecognizer(registry)
embedder = FaceEmbedder()

COLORS = {Status.MATCH: (0, 200, 0), Status.UNCERTAIN: (0, 165, 255), Status.UNKNOWN: (0, 0, 255)}

source = settings.camera_source()
cap = cv2.VideoCapture(source, cv2.CAP_DSHOW) if isinstance(source, int) else cv2.VideoCapture(source)
if not cap.isOpened():
    sys.exit("ERROR: could not open the camera.")
cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.FRAME_WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.FRAME_HEIGHT)

results, frame_no = [], 0
try:
    while True:
        ok, frame = cap.read()
        if not ok:
            print("WARNING: failed to read a frame")
            break
        if frame_no % 3 == 0:
            try:
                results = [(f, recognizer.identify(f.embedding)) for f in embedder.extract(frame)]
            except Exception as err:
                print("Recognition error:", err)
                results = []
        frame_no += 1

        for face, rec in results:
            x1, y1, x2, y2 = face.box
            color = COLORS[rec.status]
            label = rec.name if rec.status == Status.MATCH else rec.status.value
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(frame, f"{label} ({rec.similarity:.2f})", (x1, max(y1 - 8, 15)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        cv2.putText(frame, f"detect {embedder.last_detect_ms:.0f} ms | embed {embedder.last_embed_ms:.0f} ms",
                    (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        cv2.imshow("AlertVision - Face Recognition", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("r"):
            registry = FaceRegistry()
            recognizer = FaceRecognizer(registry)
            print("Registry reloaded:", len(registry.people()), "people")
finally:
    cap.release()
    cv2.destroyAllWindows()