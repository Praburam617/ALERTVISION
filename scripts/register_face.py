"""Consent-based face registration. Stores encrypted embeddings only, never photos."""
import sys
from pathlib import Path

import cv2

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings
from src.face.embedder import FaceEmbedder, cosine_similarity
from src.face.registry import FaceRegistry
from src.face.recognizer import FaceRecognizer

registry = FaceRegistry()

name = input("Name of the person to register: ").strip()
print(f"""
CONSENT
AlertVision will store a numerical face template (NOT a photo) for '{name}',
encrypted on this computer, so this system can recognise them on its camera.
They can ask for it to be deleted at any time.
""")
if input("The person being registered must type I CONSENT to continue: ").strip() != "I CONSENT":
    sys.exit("Consent not given. Nothing was stored.")
consent_text = f"Consented to face template storage for '{name}' on this system."

embedder = FaceEmbedder()
source = settings.camera_source()
cap = cv2.VideoCapture(source, cv2.CAP_DSHOW) if isinstance(source, int) else cv2.VideoCapture(source)
if not cap.isOpened():
    sys.exit("ERROR: could not open the camera.")
cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.FRAME_WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.FRAME_HEIGHT)

samples, message = [], "Press SPACE to capture. Q cancels."
try:
    while len(samples) < settings.REGISTRATION_SAMPLES:
        ok, frame = cap.read()
        if not ok:
            sys.exit("ERROR: camera stopped. Nothing was stored.")
        shown = frame.copy()
        cv2.putText(shown, f"Samples {len(samples)}/{settings.REGISTRATION_SAMPLES}: {message}",
                    (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        cv2.imshow("AlertVision - Register Face", shown)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            sys.exit("Cancelled. Nothing was stored.")
        if key == ord(" "):
            faces = embedder.extract(frame)
            if len(faces) != 1:
                message = f"Need exactly 1 clear face (found {len(faces)})"
                continue
            emb = faces[0].embedding
            if samples and cosine_similarity(samples[0], emb) < settings.REGISTRATION_MIN_SELF_SIMILARITY:
                message = "Does not look like the same person, rejected"
                continue
            samples.append(emb)
            message = "Captured. Change head angle or expression slightly."
finally:
    cap.release()
    cv2.destroyAllWindows()

check = FaceRecognizer(registry).identify(samples[0])
if check.closest_name and check.similarity >= settings.FACE_MATCH_SIMILARITY:
    sys.exit(f"This face already looks like '{check.closest_name}' "
             f"(similarity {check.similarity:.2f}). Registration cancelled so one face "
             f"is not stored under two names. Nothing was stored.")

person_id = registry.register(name, samples, consent_text)
print(f"Registered '{name}' (id {person_id}) with {len(samples)} samples. No photos were saved.")