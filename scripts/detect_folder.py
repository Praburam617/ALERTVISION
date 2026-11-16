"""Runs YOLOv8n on every image in data/test_images at 320 and 640.
Saves annotated images to logs/ and a results table to docs/detection_image_tests.csv."""
import csv
import sys
from pathlib import Path

import cv2

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings
from src.detection.detector import ObjectDetector
from src.detection.drawing import draw_detections

SIZES = [320, 640]
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

folder = settings.DATA_DIR / "test_images"
images = []
for p in sorted(folder.glob("*")):
    if p.suffix.lower() in IMAGE_EXT:
        img = cv2.imread(str(p))
        if img is None:
            print(f"SKIPPED (unreadable): {p.name}")
        else:
            images.append((p, img))
if not images:
    sys.exit(f"No images found in {folder}")

detector = ObjectDetector()
rows = []
for size in SIZES:
    detector.imgsz = size
    detector.detect(images[0][1])          # warm-up run, not recorded
    for path, img in images:
        detections = detector.detect(img)
        ms = detector.last_inference_ms
        summary = ", ".join(f"{d.label} {d.confidence:.2f}" for d in detections) or "none"
        print(f"{path.name:<25} imgsz={size:<4} {ms:>6.0f} ms  {summary}")
        rows.append({"image": path.name, "imgsz": size, "inference_ms": round(ms),
                     "objects": len(detections), "detections": summary})
        annotated = draw_detections(img.copy(), detections)
        cv2.imwrite(str(settings.LOGS_DIR / f"result_{path.stem}_{size}.png"), annotated)

out = settings.BASE_DIR / "docs" / "detection_image_tests.csv"
out.parent.mkdir(exist_ok=True)
with open(out, "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
print(f"\nSaved {out}")