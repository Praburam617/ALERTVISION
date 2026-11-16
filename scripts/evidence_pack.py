"""Collects what is needed to verify Stage 5 and the web measurements into ONE text file.
Usage: python scripts\\evidence_pack.py     then paste logs\\evidence_pack.txt into the chat.
It reads local files only and contains no passwords."""
import csv
import importlib.metadata as md
import platform
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings

out = []


def section(title):
    out.append(f"\n======== {title} ========")


def read(path):
    p = Path(path)
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else f"MISSING: {p}"


def run(cmd, head=60, tail=0):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=settings.BASE_DIR)
        lines = (r.stdout + r.stderr).splitlines()
    except Exception as err:
        return f"could not run: {err}"
    if tail:
        return "\n".join(lines[-tail:])
    return "\n".join(lines[:head] + (["... (truncated)"] if len(lines) > head else []))


section("ENVIRONMENT")
out.append(f"python {platform.python_version()} on {platform.platform()}")
for pkg in ("numpy", "torch", "ultralytics", "facenet-pytorch", "Flask", "opencv-python"):
    try:
        out.append(f"{pkg}: {md.version(pkg)}")
    except md.PackageNotFoundError:
        out.append(f"{pkg}: NOT INSTALLED")
out.append("settings: FACE_ONLY_WHEN_PERSON_SEEN={} DETECT_EVERY_N_FRAMES={} FACE_EVERY_N_FRAMES={} YOLO_IMAGE_SIZE={}".format(
    settings.FACE_ONLY_WHEN_PERSON_SEEN, settings.DETECT_EVERY_N_FRAMES, settings.FACE_EVERY_N_FRAMES,
    settings.YOLO_IMAGE_SIZE))

section("GIT")
out.append(run(["git", "log", "--oneline", "-8"]))
out.append(run(["git", "status", "--short"]))

section("TESTS (last lines)")
out.append(run([sys.executable, "-m", "pytest", "tests", "-q"], tail=3))

section("MODELS FOLDER")
for f in sorted(settings.MODELS_DIR.glob("*")):
    out.append(f"{f.name}  {f.stat().st_size} bytes")
section("models/activity_lstm.json (raw)")
out.append(read(settings.MODELS_DIR / "activity_lstm.json"))

section("docs/activity_threshold_calibration.csv (raw)")
out.append(read(settings.BASE_DIR / "docs" / "activity_threshold_calibration.csv"))
section("docs/web_measure.csv (raw)")
out.append(read(settings.BASE_DIR / "docs" / "web_measure.csv"))

section("LIVE ACTIVITY LOGS (label counts)")
logs = sorted(settings.LOGS_DIR.glob("activity_live_*.csv"))
if not logs:
    out.append("MISSING: no logs/activity_live_*.csv files")
for path in logs:
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    out.append(f"{path.name}: {len(rows)} outputs, labels {dict(Counter(r['label'] for r in rows))}")

section("RAW WEB MEASUREMENT FILES (first line each)")
raws = sorted(settings.LOGS_DIR.glob("web_measure_*.jsonl"))
if not raws:
    out.append("MISSING: no logs/web_measure_*.jsonl files")
for path in raws:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    out.append(f"{path.name}: {len(lines)} samples; first: {lines[0][:700] if lines else '(empty)'}")

section("SCRIPTS FOLDER")
out.append(", ".join(sorted(p.name for p in (settings.BASE_DIR / "scripts").glob("*.py"))))

section("report_saved_model.py")
script = settings.BASE_DIR / "scripts" / "report_saved_model.py"
out.append(run([sys.executable, str(script)], head=140) if script.exists()
           else "MISSING: scripts/report_saved_model.py (it was given in an earlier message; ask for it again)")

text = "\n".join(out)
target = settings.LOGS_DIR / "evidence_pack.txt"
target.write_text(text, encoding="utf-8")
print(text)
print(f"\nSaved to {target}")