"""Live face detection + FaceNet experiment. Nothing is saved to disk.
C = capture the largest face in memory and print its similarity to the previous capture.
R = reset captures.  Q = quit."""
import logging
import sys
from pathlib import Path

import cv2

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings
from src.face.embedder import FaceEmbedder, cosine_similarity

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

embedder = FaceEmbedder()
source = settings.camera_source()
cap = cv2.VideoCapture(source, cv2.CAP_DSHOW) if isinstance(source, int) else cv2.VideoCapture(source)
if not cap.isOpened():
    sys.exit("ERROR: could not open the camera.")
cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.FRAME_WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.FRAME_HEIGHT)

faces, frame_no, captures = [], 0, []
try:
    while True:
        ok, frame = cap.read()
        if not ok:
            print("WARNING: failed to read a frame")
            break
        if frame_no % 3 == 0:            # run the face pipeline on every 3rd frame (CPU)
            try:
                faces = embedder.extract(frame)
            except Exception as err:
                print("Face pipeline error:", err)
                faces = []
        frame_no += 1

        for f in faces:
            x1, y1, x2, y2 = f.box
            cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 160, 0), 2)
            cv2.putText(frame, f"face {f.detect_prob:.2f}", (x1, max(y1 - 8, 15)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 160, 0), 1)
        info = (f"detect {embedder.last_detect_ms:.0f} ms | embed {embedder.last_embed_ms:.0f} ms | "
                f"faces {len(faces)} | captures {len(captures)}")
        cv2.putText(frame, info, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        cv2.imshow("AlertVision - Face Embedding Test", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("r"):
            captures.clear()
            print("Captures cleared")
        if key == ord("c"):
            if not faces:
                print("No usable face to capture")
                continue
            largest = max(faces, key=lambda f: (f.box[2] - f.box[0]) * (f.box[3] - f.box[1]))
            if captures:
                sim = cosine_similarity(captures[-1], largest.embedding)
                print(f"Capture {len(captures) + 1}: similarity to previous = {sim:.3f}")
            else:
                print("Capture 1 stored in memory (embedding length:", len(largest.embedding), ")")
            captures.append(largest.embedding)
finally:
    cap.release()
    cv2.destroyAllWindows()