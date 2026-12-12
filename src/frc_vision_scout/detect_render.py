"""Render annotated frames: hand labels (thin white/yellow) and detections (colour boxes + bumper dot).

usage: python -m frc_vision_scout.detect_render [--match qm31] [--csv path] [--labels] FRAME [FRAME ...]
Writes data/work/<match>/detect/render/r<frame>.png (field view, full width, 1920x540).
"""
from __future__ import annotations

import argparse
import json

import cv2
import pandas as pd

from .config import FIELD_VIEW, out_dir, work_dir
from .video import crop, iter_frames

COL = {"red": (40, 40, 255), "blue": (255, 120, 0)}


def draw(frame, det: pd.DataFrame | None, gts: list[dict] | None):
    img = crop(frame, FIELD_VIEW).copy()
    if gts:
        for g in gts:
            c = (200, 200, 200) if g["flag"] != "hidden" else (90, 90, 90)
            cv2.rectangle(img, (g["x0"], g["y0"]), (g["x1"], g["y1"]), c, 1)
            cv2.drawMarker(img, (g["bx"], g["by"]), (0, 255, 255), cv2.MARKER_CROSS, 12, 2)
            cv2.putText(img, g["alliance"][0] + g["flag"], (g["x0"], g["y1"] + 12),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.4, c, 1)
    if det is not None:
        for r in det.itertuples():
            c = COL[r.alliance]
            cv2.rectangle(img, (int(r.x0), int(r.y0)), (int(r.x1), int(r.y1)), c, 2)
            cv2.circle(img, (int(r.bx), int(r.by)), 4, c, -1)
            cv2.circle(img, (int(r.bx), int(r.by)), 5, (255, 255, 255), 1)
            cv2.putText(img, f"{r.conf:.2f}", (int(r.x0), int(r.y0) - 3),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, c, 1)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frames", nargs="+", type=int)
    ap.add_argument("--match", default="qm31")
    ap.add_argument("--csv", default=None)
    ap.add_argument("--labels", action="store_true")
    ap.add_argument("--nodet", action="store_true")
    a = ap.parse_args()
    det = None if a.nodet else pd.read_csv(a.csv or out_dir(a.match) / "detections.csv")
    labels = {}
    if a.labels:
        labels = json.loads((work_dir(a.match, "detect") / "eval_labels.json").read_text())
    d = work_dir(a.match, "detect/render")
    want = set(a.frames)
    for i, fr in iter_frames(a.match, stop=max(want) + 1):
        if i in want:
            img = draw(fr, None if det is None else det[det.frame == i], labels.get(str(i)))
            cv2.imwrite(str(d / f"r{i:05d}.png"), img)
            print(d / f"r{i:05d}.png")


if __name__ == "__main__":
    main()
