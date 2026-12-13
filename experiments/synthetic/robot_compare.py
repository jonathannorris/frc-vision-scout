"""Put each simulated robot beside real photos of the same team, to judge by eye how close the model is.

    uv run --no-sync python experiments/synthetic/robot_compare.py --final <job>/render_<tag>/final --out sheet.jpg

One row per robot: up to four crops of it from the finished simulated frames (where it is most visible), then up to
four of that team's photos from the robot photo library (data/dashboard/library/<event>/<team>/). Reads the library,
never writes to it. The sheet shows real photos, so it stays out of the repo.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

CELL = 240


def fit(img, cell=CELL):
    h, w = img.shape[:2]
    s = cell / max(h, w)
    img = cv2.resize(img, (max(int(w * s), 1), max(int(h * s), 1)), interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
    out = np.zeros((cell, cell, 3), np.uint8)
    y, x = (cell - img.shape[0]) // 2, (cell - img.shape[1]) // 2
    out[y:y + img.shape[0], x:x + img.shape[1]] = img
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", required=True, type=Path)
    ap.add_argument("--library", default=Path("data/dashboard/library"), type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--per-side", type=int, default=4)
    a = ap.parse_args()

    truth = json.loads((a.final / "truth.json").read_text())
    views = {}
    files = sorted(a.final.glob("field_*.png"))                  # one per truth frame, in order (stills keep job indices)
    for i, fr in enumerate(truth["frames"]):
        for r in fr["robots"]:
            if r.get("box_visible"):
                views.setdefault((r["slot"], r["team"]), []).append((r["visible_box_ratio"], i, r["box_amodal"]))
    rows = []
    for (slot, team), v in sorted(views.items()):
        v.sort(reverse=True)
        cells = []
        for _, i, box in v[:a.per_side]:
            img = cv2.imread(str(files[i]))
            x0, y0, x1, y1 = box
            m = 0.25 * max(x1 - x0, y1 - y0)
            x0, y0 = max(int(x0 - m), 0), max(int(y0 - m), 0)
            x1, y1 = min(int(x1 + m), img.shape[1]), min(int(y1 + m), img.shape[0])
            cells.append(fit(img[y0:y1, x0:x1]))
        cells += [np.zeros((CELL, CELL, 3), np.uint8)] * (a.per_side - len(cells))
        photos = sorted(a.library.glob(f"*/{team}/*.jpg"))
        step = max(len(photos) // a.per_side, 1)
        real = [fit(cv2.imread(str(p))) for p in photos[::step][:a.per_side]]
        real += [np.zeros((CELL, CELL, 3), np.uint8)] * (a.per_side - len(real))
        row = np.hstack(cells + [np.full((CELL, 8, 3), 255, np.uint8)] + real)
        cv2.putText(row, f"{team} ({slot}) simulated", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(row, f"real, {len(photos)} in the library", (a.per_side * CELL + 14, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        rows.append(row)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(a.out), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(f"{len(rows)} robots -> {a.out}")


if __name__ == "__main__":
    main()
