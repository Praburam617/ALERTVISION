"""Downloads and unpacks the KTH action dataset (about 1.15 GB).
Licence: publicly available for NON-COMMERCIAL use. If you publish results, cite
Schuldt, Laptev and Caputo, 'Recognizing Human Actions: A Local SVM Approach', ICPR 2004.
Usage: python scripts\\download_kth.py"""
import sys
import zipfile
from pathlib import Path

import requests

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings

BASE = "http://www.csc.kth.se/cvap/actions/"
CLASSES = ["walking", "jogging", "running", "boxing", "handwaving", "handclapping"]
RAW = settings.KTH_DIR / "raw"
VIDEOS = settings.KTH_DIR / "videos"
RAW.mkdir(parents=True, exist_ok=True)

for name in CLASSES:
    zip_path = RAW / f"{name}.zip"
    if not zip_path.exists():
        print(f"Downloading {name}.zip ...")
        part = zip_path.with_suffix(".part")
        try:
            with requests.get(BASE + f"{name}.zip", stream=True, timeout=30) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length", 0))
                done, next_mark = 0, 0.1
                with open(part, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
                        done += len(chunk)
                        if total and done / total >= next_mark:
                            print(f"  {done / total:.0%}", flush=True)
                            next_mark += 0.1
            part.rename(zip_path)
        except Exception as err:
            sys.exit(f"Download failed for {name}: {err}\n"
                     f"You can download it manually from {BASE} and put it in {RAW}")
    out_dir = VIDEOS / name
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.namelist():
            if member.lower().endswith(".avi"):
                (out_dir / Path(member).name).write_bytes(zf.read(member))
                count += 1
    print(f"{name}: {count} videos unpacked to {out_dir}")

print("\nDone. Next: python scripts\\verify_kth.py")