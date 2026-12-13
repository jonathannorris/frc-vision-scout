"""Cut-and-paste frames: real robot pictures pasted onto the real empty-field picture at known positions.

    uv run python experiments/synthetic/sprite_test.py --job data/work/synth_20261212/spike1 --match 2026onwat_qm22

A control for the question "is it the robots or the rest of the picture that the detector needs to look real?".
Robot crops are cut from the match's own video (boxes from its stored detections, confidence 0.7 and up), then each
truth robot of the job gets a crop of the right alliance from a DIFFERENT frame, scaled for its distance and pasted
with its bumper point on the truth bumper point. Nothing hides a pasted robot, so every one counts as fully visible.
The detector has seen these robots (Waterloo is one of its training venues), so this measures placement and
compositing, not how well the detector recognises new robots. Writes <job>/sprites/final/ in finish.py's layout.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import synth_camera as SC  # noqa: E402


def px_per_m(cam, R, C, uv):
    """Picture width in pixels of one metre lying across the view at the floor point under pixel uv."""
    d = SC.cam_rays(cam, [uv])[0] @ R
    t = (0.10 - C[2]) / d[2]
    p = C + t * d
    a = SC.project(cam, [p - [0.5, 0, 0], p + [0.5, 0, 0]])
    return float(np.hypot(*(a[1] - a[0])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--match", default="2026onwat_qm22")
    a = ap.parse_args()
    jd = Path(a.job)
    truth = json.loads((jd / "truth3d.json").read_text())
    cam = truth["camera"]
    R, C = SC.rodrigues(cam["rvec"]), None
    C = -R.T @ np.array(cam["tvec"])
    det = pd.read_csv(ROOT / "data/out" / a.match / "detections.csv")
    bg = cv2.imread(str(ROOT / "data/out" / a.match / "reference_field.png"))
    vid = next(p for p in (ROOT / "data/videos").glob(a.match + ".*"))
    cap = cv2.VideoCapture(str(vid))
    crops = {"red": [], "blue": []}
    for fr in truth["frames"]:
        f = fr["source_frame"]
        cap.set(cv2.CAP_PROP_POS_FRAMES, f)
        ok, img = cap.read()
        if not ok:
            continue
        for _, d in det[(det.frame == f) & (det.conf >= 0.7)].iterrows():
            x0, y0, x1, y1 = int(d.x0) - 5, int(d.y0) - 5, int(d.x1) + 5, int(d.y1) + 5
            if x0 < 0 or y0 < 0 or x1 > 1920 or y1 > 540:
                continue
            crops[d.alliance].append(dict(img=img[y0:y1, x0:x1].copy(), b=(d.bx - x0, d.by - y0), src=f,
                                          ppm=px_per_m(cam, R, C, (d.bx, d.by))))
    cap.release()
    print({k: len(v) for k, v in crops.items()}, "crops from", len(truth["frames"]), "real frames")
    rng = np.random.default_rng(3)
    fd = jd / "sprites" / "final"
    fd.mkdir(parents=True, exist_ok=True)
    out = []
    for i, fr in enumerate(truth["frames"]):
        img = bg.copy()
        keep = []
        for r in sorted(fr["robots"], key=lambda r: r["bumper_uv"][1]):
            pool = [c for c in crops[r["alliance"]] if c["src"] != fr["source_frame"]]
            c = pool[rng.integers(len(pool))]
            s = px_per_m(cam, R, C, r["bumper_uv"]) / c["ppm"]
            im = cv2.resize(c["img"], None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
            h, w = im.shape[:2]
            x0, y0 = int(round(r["bumper_uv"][0] - c["b"][0] * s)), int(round(r["bumper_uv"][1] - c["b"][1] * s))
            if x0 < 0 or y0 < 0 or x0 + w > 1920 or y0 + h > 540:
                continue
            m = np.zeros((h, w), np.float32)
            m[4:-4, 4:-4] = 1
            m = cv2.GaussianBlur(m, (0, 0), 2.5)[:, :, None]          # feathered edge
            img[y0:y0 + h, x0:x0 + w] = (im * m + img[y0:y0 + h, x0:x0 + w] * (1 - m)).astype(np.uint8)
            pad = 5 * s
            r = dict(r, in_view=True, box_visible=[x0 + pad, y0 + pad, x0 + w - pad, y0 + h - pad], visible_box_ratio=1.0,
                     pasted_from_frame=int(c["src"]))
            keep.append(r)
        cv2.imwrite(str(fd / f"field_{i:05d}.png"), img)
        out.append(dict(fr, robots=keep, file=f"field_{i:05d}.png"))
    truth["frames"] = out
    truth["render"] = dict(folder="sprites", note="real robot crops pasted on the real median field picture")
    (fd / "truth.json").write_text(json.dumps(truth))
    print(sum(len(f["robots"]) for f in out), "robots pasted ->", fd)


if __name__ == "__main__":
    main()
