"""Draw a job's field model as a wireframe over the real picture of the same camera.

    uv run python experiments/synthetic/overlay_check.py --job data/work/synth_20261212/auto1 [--match 2026onwat_qm22]
        [--out overlay.jpg] [--roles field] [--scale 2]

Every box, quad and solid in job["static"] is projected through the fitted camera and its edges drawn on the match's
real median picture. Where the model matches the real field, the lines sit on the real edges; where an element is the
wrong size or in the wrong place, the gap shows directly. This is the check that the simulated field is the real one.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import synth_camera as SC  # noqa: E402

UNIT = np.array([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)])
BOX_EDGES = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
COLORS = {"field": (0, 255, 0), "venue": (255, 160, 0), "ball": (0, 220, 255)}


def rotz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def edges_of(o):
    if o["kind"] == "box":
        V = (UNIT * o["size"]) @ rotz(o.get("yaw", 0.0)).T + o["loc"]
        return [(V[a], V[b]) for a, b in BOX_EDGES]
    if o["kind"] == "quad":
        P = np.array(o["corners"], float)
        return [(P[i], P[(i + 1) % 4]) for i in range(4)]
    if o["kind"] == "mesh":
        V = np.array(o["verts"], float)
        seen, out = set(), []
        for f in o["faces"]:
            for i in range(len(f)):
                a, b = f[i], f[(i + 1) % len(f)]
                if (min(a, b), max(a, b)) not in seen:
                    seen.add((min(a, b), max(a, b)))
                    out.append((V[a], V[b]))
        return out
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--match", default=None)
    ap.add_argument("--background", default=None, help="picture to draw on (default: the match's reference_field.png)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--roles", default="field")
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--skip", default="carpet,panel", help="comma list of name fragments not drawn")
    a = ap.parse_args()
    jd = Path(a.job)
    job = json.loads((jd / "job.json").read_text())
    cam = job["camera"]["fitted"]
    match = a.match or job["match"]
    bg = cv2.imread(a.background or str(ROOT / "data/out" / match / "reference_field.png"))
    s = a.scale
    img = cv2.resize(bg, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    roles = set(a.roles.split(","))
    skip = [k for k in a.skip.split(",") if k]
    n = 0
    for o in job["static"]:
        if o.get("role", "field") not in roles or any(k in o["name"] for k in skip):
            continue
        col = COLORS.get(o.get("role", "field"), (0, 255, 0))
        for p, q in edges_of(o):
            pts = SC.project(cam, p + (q - p) * np.linspace(0, 1, 9)[:, None])     # the lens bends long edges
            if not np.isfinite(pts).all():
                continue
            cv2.polylines(img, [np.round((pts + 0.5) * s - 0.5).astype(np.int32)], False, col, 1, cv2.LINE_AA)
        n += 1
    out = Path(a.out) if a.out else jd / "overlay.jpg"
    cv2.imwrite(str(out), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(f"{n} objects drawn -> {out}")


if __name__ == "__main__":
    main()
