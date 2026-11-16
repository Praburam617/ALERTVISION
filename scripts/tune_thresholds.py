"""Estimates genuine vs impostor similarity on LFW pairs and suggests thresholds.
Tunes on the 'train' pairs, then reports on separate 'test' pairs (no leakage).
Usage: python scripts\\tune_thresholds.py [pairs_per_split]    (default 200)
The first run downloads LFW (about 200 MB) through scikit-learn."""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np
from sklearn.datasets import fetch_lfw_pairs

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import settings

N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
CACHE = settings.DATA_DIR / f"lfw_similarities_{N}.npz"
GRID = np.round(np.arange(0.30, 0.951, 0.05), 2)


def embed(embedder, img):
    """LFW crop -> largest face embedding, or None if no usable face is found."""
    img = np.asarray(img)
    rgb = np.clip(img * 255 if img.max() <= 1.5 else img, 0, 255).astype(np.uint8)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    bgr = cv2.resize(bgr, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    bgr = cv2.copyMakeBorder(bgr, 60, 60, 60, 60, cv2.BORDER_REPLICATE)  # give MTCNN context
    faces = embedder.extract(bgr)
    if not faces:
        return None
    best = max(faces, key=lambda f: (f.box[2] - f.box[0]) * (f.box[3] - f.box[1]))
    return best.embedding


def compute(embedder, subset, n):
    data = fetch_lfw_pairs(subset=subset, color=True, resize=1.0)
    rng = np.random.default_rng(0)                      # fixed seed: repeatable sample
    same = rng.choice(np.where(data.target == 1)[0], n // 2, replace=False)
    diff = rng.choice(np.where(data.target == 0)[0], n // 2, replace=False)
    idx = np.concatenate([same, diff])
    sims, labels, skipped = [], [], 0
    for k, i in enumerate(idx, 1):
        a, b = embed(embedder, data.pairs[i][0]), embed(embedder, data.pairs[i][1])
        if a is None or b is None:
            skipped += 1
        else:
            sims.append(float(np.dot(a, b)))
            labels.append(int(data.target[i]))
        if k % 20 == 0:
            print(f"  {subset}: {k}/{len(idx)} pairs processed", flush=True)
    return np.array(sims), np.array(labels), skipped, len(idx)


def rates(sims, labels, t):
    imp, gen = sims[labels == 0], sims[labels == 1]
    far = float(np.mean(imp >= t)) if len(imp) else float("nan")   # strangers accepted
    frr = float(np.mean(gen < t)) if len(gen) else float("nan")    # same person rejected
    return far, frr


def outcome_breakdown(sims, labels, t_match, t_unc, title):
    print(f"\n{title}  (match >= {t_match}, uncertain >= {t_unc})")
    for name, lab in (("same person", 1), ("different people", 0)):
        s = sims[labels == lab]
        if len(s) == 0:
            continue
        m, u = np.mean(s >= t_match), np.mean((s >= t_unc) & (s < t_match))
        print(f"  {name:<17} n={len(s):<4} match {m:6.1%}   uncertain {u:6.1%}   unknown {1 - m - u:6.1%}")


if CACHE.exists():
    print("Using cached similarities:", CACHE)
    z = np.load(CACHE)
    tr_s, tr_l, tr_skip, tr_tot = z["tr_s"], z["tr_l"], int(z["tr_skip"]), int(z["tr_tot"])
    te_s, te_l, te_skip, te_tot = z["te_s"], z["te_l"], int(z["te_skip"]), int(z["te_tot"])
else:
    from src.face.embedder import FaceEmbedder
    embedder = FaceEmbedder()
    tr_s, tr_l, tr_skip, tr_tot = compute(embedder, "train", N)
    te_s, te_l, te_skip, te_tot = compute(embedder, "test", N)
    np.savez(CACHE, tr_s=tr_s, tr_l=tr_l, tr_skip=tr_skip, tr_tot=tr_tot,
             te_s=te_s, te_l=te_l, te_skip=te_skip, te_tot=te_tot)

print(f"\nTRAIN: {len(tr_s)} usable pairs ({tr_skip}/{tr_tot} skipped, no face found)")
print(f"TEST : {len(te_s)} usable pairs ({te_skip}/{te_tot} skipped)")
for label, s, l in (("TRAIN", tr_s, tr_l), ("TEST", te_s, te_l)):
    print(f"{label}: same-person similarity mean {s[l == 1].mean():.3f}, "
          f"5th percentile {np.percentile(s[l == 1], 5):.3f} | "
          f"different-people mean {s[l == 0].mean():.3f}, max {s[l == 0].max():.3f}, "
          f"99th percentile {np.percentile(s[l == 0], 99):.3f}")

print(f"\n{'t':>5} {'FAR train':>10} {'FRR train':>10} {'FAR test':>10} {'FRR test':>10}")
rows = []
for t in GRID:
    far_a, frr_a = rates(tr_s, tr_l, t)
    far_b, frr_b = rates(te_s, te_l, t)
    rows.append({"threshold": t, "far_train": round(far_a, 4), "frr_train": round(frr_a, 4),
                 "far_test": round(far_b, 4), "frr_test": round(frr_b, 4)})
    print(f"{t:>5.2f} {far_a:>10.1%} {frr_a:>10.1%} {far_b:>10.1%} {frr_b:>10.1%}")

t_match = next((t for t in GRID if rates(tr_s, tr_l, t)[0] == 0), None)
t_unc = next((t for t in GRID if rates(tr_s, tr_l, t)[0] <= 0.05), None)
print(f"\nSuggested from TRAIN only: match threshold = {t_match}, uncertain threshold = {t_unc}")
n_imp = int(np.sum(te_l == 0))
print(f"With 0 false accepts among {n_imp} test impostor pairs, the 95% upper bound on the "
      f"false-accept rate is about {3 / max(n_imp, 1):.1%} (rule of three), not 0%.")

if t_match is not None and t_unc is not None:
    outcome_breakdown(te_s, te_l, t_match, t_unc, "TEST outcomes at the suggested thresholds")
outcome_breakdown(te_s, te_l, settings.FACE_MATCH_SIMILARITY, settings.FACE_UNCERTAIN_SIMILARITY,
                  "TEST outcomes at your current settings")

out = settings.BASE_DIR / "docs" / "face_threshold_tuning.csv"
out.parent.mkdir(exist_ok=True)
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print("\nSaved", out)