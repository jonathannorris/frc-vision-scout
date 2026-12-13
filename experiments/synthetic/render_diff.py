"""Measure how far two renders of the same frames are apart, to check a speed-up has not changed the picture.

    uv run --no-sync python experiments/synthetic/render_diff.py <render folder A> <render folder B> [--sheet out.jpg]

Reads the beauty_*.png and id_*.png both folders hold. For each frame: the mean and the 99.9th percentile of the
difference in brightness levels (0 to 255), the share of pixels more than 8 levels apart, and the share of pixels whose
object ID differs. Two renders of the very same scene differ a little anyway (sampling noise through the denoiser), so
judge a change against a repeat of the unchanged render. --sheet writes A, B and the difference (times 8) for the
frame that differs most.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a", type=Path)
    ap.add_argument("b", type=Path)
    ap.add_argument("--sheet", type=Path)
    a = ap.parse_args()
    names = sorted(p.name for p in a.a.glob("beauty_*.png") if (a.b / p.name).exists())
    if not names:
        raise SystemExit("no beauty_*.png frames in common")
    rows, worst = [], None
    for n in names:
        x, y = cv2.imread(str(a.a / n)), cv2.imread(str(a.b / n))
        d = np.abs(x.astype(np.int16) - y.astype(np.int16)).max(axis=2)
        idn = n.replace("beauty_", "id_")
        ia, ib = cv2.imread(str(a.a / idn)), cv2.imread(str(a.b / idn))
        idd = float((ia != ib).any(axis=2).mean()) if ia is not None and ib is not None else float("nan")
        rows.append((n, float(d.mean()), float(np.percentile(d, 99.9)), float((d > 8).mean()), idd))
        if worst is None or rows[-1][3] > worst[0]:
            worst = (rows[-1][3], n, x, y, d)
    for n, m, p, f, i in rows:
        print(f"{n}: mean {m:.2f}  p99.9 {p:.0f}  over 8 levels {100 * f:.2f}%  ID differs {100 * i:.3f}%")
    arr = np.array([r[1:] for r in rows])
    print(f"{len(rows)} frames: mean {arr[:, 0].mean():.2f}, p99.9 {arr[:, 1].mean():.0f}, over 8 levels {100 * arr[:, 2].mean():.2f}%, "
          f"ID differs {100 * np.nanmean(arr[:, 3]):.3f}%")
    if a.sheet:
        _, n, x, y, d = worst
        diff = cv2.cvtColor(np.clip(d * 8, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        a.sheet.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(a.sheet), np.vstack([x, y, diff]), [cv2.IMWRITE_JPEG_QUALITY, 90])
        print(f"sheet for {n} -> {a.sheet}")


if __name__ == "__main__":
    main()
