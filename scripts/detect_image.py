"""Runs YOLOv8n on a still image and saves an annotated copy.
Usage: python scripts\\detect_image.py <image_path> [imgsz]"""
import sys
from pathlib import Path

import cv2

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings
from src.detection.detector import ObjectDetector
from src.detection.drawing import draw_detections

if len(sys.argv) < 2:
    sys.exit("Usage: python scripts\\detect_image.py <image_path> [imgsz]")

path = Path(sys.argv[1])
image = cv2.imread(str(path))
if image is None:
    sys.exit(f"ERROR: could not read image: {path}")

imgsz = int(sys.argv[2]) if len(sys.argv) > 2 else settings.YOLO_IMAGE_SIZE
detector = ObjectDetector(imgsz=imgsz)
detections = detector.detect(image)

print(f"{path.name}: {len(detections)} objects, {detector.last_inference_ms:.0f} ms, imgsz={imgsz}")
for d in detections:
    print(f"  {d.label:<15} {d.confidence:.2f}  box={d.box}")

draw_detections(image, detections)
out = settings.LOGS_DIR / f"result_{path.stem}_{imgsz}.png"
cv2.imwrite(str(out), image)
print("Saved", out)