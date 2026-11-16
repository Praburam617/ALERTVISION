"""Measures how reliably YOLOv8n-pose finds a skeleton on KTH frames, at two image sizes.
Samples 2 random videos per class (fixed seed), up to 50 frames each.
Saves one annotated example per class to logs/pose_samples and results to docs/pose_sample_test.csv."""
import csv
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings
from src.activity.pose import SKELETON, PoseEstimator

CLASSES = ["walking", "jogging", "running", "boxing", "handwaving", "handclapping"]
SIZES = [320, 640]
rng = np.random.default_rng(0)

samples = []   # (class, path)
for cls in CLASSES:
    files = sorted((settings.KTH_DIR / "videos" / cls).glob("*.avi"))
    if len(files) < 2:
        sys.exit(f"Not enough videos for {cls}. Run download_kth.py and verify_kth.py first.")
    for f in rng.choice(files, 2, replace=False):
        samples.append((cls, Path(f)))


def load_frames(path, max_frames=50, stride=2):
    cap, frames, i = cv2.VideoCapture(str(path)), [], 0
    while len(frames) < max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        if i % stride == 0:
            frames.append(frame)
        i += 1
    cap.release()
    return frames


videos = [(cls, path, load_frames(path)) for cls, path in samples]
videos = [v for v in videos if v[2]]
print(f"Loaded {len(videos)} videos, {sum(len(v[2]) for v in videos)} frames in total")

out_dir = settings.LOGS_DIR / "pose_samples"
out_dir.mkdir(parents=True, exist_ok=True)
rows = []
for size in SIZES:
    est = PoseEstimator(imgsz=size)
    for _ in range(3):                                  # warm-up, not counted
        est.estimate(videos[0][2][0])
    per_class = {c: {"frames": 0, "found": 0, "visible": []} for c in CLASSES}
    times = []
    saved = set()
    for cls, path, frames in videos:
        for k, frame in enumerate(frames):
            poses = est.estimate(frame)
            times.append(est.last_inference_ms)
            stat = per_class[cls]
            stat["frames"] += 1
            if poses:
                best = max(poses, key=lambda p: p.person_conf)
                stat["found"] += 1
                stat["visible"].append(int(np.sum(best.kp_conf > 0.5)))
                if size == SIZES[-1] and k == 20 and cls not in saved:
                    big = cv2.resize(frame, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
                    pts = best.keypoints * 4
                    for a, b in SKELETON:
                        if best.kp_conf[a] > 0.5 and best.kp_conf[b] > 0.5:
                            cv2.line(big, tuple(pts[a].astype(int)), tuple(pts[b].astype(int)), (0, 255, 0), 2)
                    for j, (x, y) in enumerate(pts):
                        if best.kp_conf[j] > 0.5:
                            cv2.circle(big, (int(x), int(y)), 4, (0, 0, 255), -1)
                    cv2.imwrite(str(out_dir / f"{cls}.png"), big)
                    saved.add(cls)
    print(f"\nimgsz={size}: mean {np.mean(times):.0f} ms/frame (p95 {np.percentile(times, 95):.0f} ms)")
    print(f"{'class':<13} {'frames':>6} {'pose found':>11} {'mean visible keypoints (of 17)':>32}")
    for cls in CLASSES:
        s = per_class[cls]
        found = s["found"] / s["frames"] if s["frames"] else 0
        vis = float(np.mean(s["visible"])) if s["visible"] else 0
        print(f"{cls:<13} {s['frames']:>6} {found:>11.0%} {vis:>32.1f}")
        rows.append({"imgsz": size, "class": cls, "frames": s["frames"],
                     "pose_found_rate": round(found, 3), "mean_visible_keypoints": round(vis, 1),
                     "mean_ms": round(float(np.mean(times)), 1)})

out = settings.BASE_DIR / "docs" / "pose_sample_test.csv"
out.parent.mkdir(exist_ok=True)
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print("\nSaved", out, "and example images in", out_dir)