"""Benchmarks YOLOv8n on CPU at several image sizes using the same real webcam frames."""
import csv
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import torch

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings
from src.detection.detector import ObjectDetector

N_FRAMES = 30
WARMUP_RUNS = 3
SIZES = [256, 320, 416, 640]

# 1. Capture real frames (stand in view; hold a bottle or phone for variety)
source = settings.camera_source()
cap = cv2.VideoCapture(source, cv2.CAP_DSHOW) if isinstance(source, int) else cv2.VideoCapture(source)
if not cap.isOpened():
    sys.exit("ERROR: could not open the camera.")
cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.FRAME_WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.FRAME_HEIGHT)

print("Capturing frames... stay in view of the camera.")
for _ in range(15):          # let auto-exposure settle
    cap.read()
frames = []
while len(frames) < N_FRAMES:
    ok, frame = cap.read()
    if ok:
        frames.append(frame)
        time.sleep(0.1)
cap.release()

# 2. Benchmark each image size on the same frames
detector = ObjectDetector()
rows = []
for size in SIZES:
    detector.imgsz = size
    for _ in range(WARMUP_RUNS):          # first runs are slower; not counted
        detector.detect(frames[0])
    times, counts = [], []
    for frame in frames:
        counts.append(len(detector.detect(frame)))
        times.append(detector.last_inference_ms)
    times_sorted = sorted(times)
    mean_ms = statistics.mean(times)
    rows.append({
        "imgsz": size,
        "mean_ms": round(mean_ms, 1),
        "median_ms": round(statistics.median(times), 1),
        "p95_ms": round(times_sorted[int(0.95 * (len(times) - 1))], 1),
        "max_fps_if_every_frame": round(1000 / mean_ms, 1),
        "avg_objects_found": round(statistics.mean(counts), 2),
    })

# 3. Print and save
print(f"\n{'imgsz':>6} {'mean ms':>9} {'median':>8} {'p95':>8} {'max FPS':>8} {'objects':>8}")
for r in rows:
    print(f"{r['imgsz']:>6} {r['mean_ms']:>9} {r['median_ms']:>8} {r['p95_ms']:>8} "
          f"{r['max_fps_if_every_frame']:>8} {r['avg_objects_found']:>8}")

out = settings.BASE_DIR / "docs" / "detection_benchmark.csv"
out.parent.mkdir(exist_ok=True)
with open(out, "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
print(f"\nSaved {out}")
print(f"Run on {datetime.now():%Y-%m-%d %H:%M} | CPU threads: {os.cpu_count()} | "
      f"torch {torch.__version__} | frames: {N_FRAMES}")