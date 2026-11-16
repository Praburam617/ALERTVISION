"""Checks the unpacked KTH dataset: file counts per class, missing files, and readability."""
import re
import sys
from pathlib import Path

import cv2

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings

CLASSES = ["walking", "jogging", "running", "boxing", "handwaving", "handclapping"]
PATTERN = re.compile(r"person(\d+)_([a-z]+)_d(\d)_uncomp\.avi", re.IGNORECASE)

total = 0
found = set()
for cls in CLASSES:
    folder = settings.KTH_DIR / "videos" / cls
    files = sorted(folder.glob("*.avi"))
    for f in files:
        m = PATTERN.fullmatch(f.name)
        if m:
            found.add((int(m.group(1)), cls, int(m.group(3))))
        else:
            print("Unexpected file name:", f.name)
    print(f"{cls:<13} {len(files)} videos (expected 100 = 25 subjects x 4 scenarios)")
    total += len(files)
print(f"\nTotal videos: {total} (the dataset page describes 600 files)")

missing = [(p, c, d) for c in CLASSES for p in range(1, 26) for d in range(1, 5) if (p, c, d) not in found]
print("Missing combinations (person, class, scenario):", missing if missing else "none")

print("\nReadability check (first video of each class):")
for cls in CLASSES:
    files = sorted((settings.KTH_DIR / "videos" / cls).glob("*.avi"))
    if not files:
        print(f"  {cls}: no files")
        continue
    cap = cv2.VideoCapture(str(files[0]))
    ok, frame = cap.read()
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    status = f"{frame.shape[1]}x{frame.shape[0]}, {frames} frames, {fps:.0f} fps" if ok else "COULD NOT READ"
    print(f"  {files[0].name}: {status}")