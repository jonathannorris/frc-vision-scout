"""Rendered 2024 test pictures -> the broadcast's screen: lens, end views, camera response, layout.

    python y2024/finish24.py --job <job folder> --tag <render tag> [--marks <folder>] [--response <json>] [--whole]

The job's "layout" picks the screen: oncmp2024 (layout24.py) or einstein2024 (layout24_einstein.py).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "y2025")]
import broadcast as BC  # noqa: E402
import synth_camera as SC  # noqa: E402
import y2024.layout24  # noqa: E402
import y2024.layout24_einstein  # noqa: E402
from y2025.finish25 import PLAIN, respond  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, type=Path)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--marks", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--response", type=Path, help="JSON with the two cameras' response")
    ap.add_argument("--whole", action="store_true", help="a whole match in WebP (render_<tag>/<view>/frame_0003.webp ..., named by Blender's frame), written as JPEG")
    ap.add_argument("--share", type=int, nargs=2, default=(0, 1), metavar=("K", "N"), help="with --whole: this process's share, every Nth picture from K")
    a = ap.parse_args()
    job = json.loads((a.job / "job.json").read_text())
    rd, out = a.job / f"render_{a.tag}", a.out or a.job / f"finished_{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    R = json.loads(a.response.read_text()) if a.response else dict(field=PLAIN, view=PLAIN)
    LY = y2024.layout24_einstein if job["layout"].startswith("einstein") else y2024.layout24
    cam = job["camera"]
    plan = SC.PinholePlan(**{k: cam["pinhole"][k] for k in ("width", "height", "f_px", "supersample")})
    mx, my = SC.warp_maps(cam["screen"]["fitted"], plan, out_size=tuple(cam["screen"]["size"]))
    maps = None
    if a.whole:
        find = lambda v, i: rd / v / f"frame_{job['blender_frames'][i]:04d}.webp"  # noqa: E731
        todo = [i for i in range(len(job["blender_frames"])) if i % a.share[1] == a.share[0] and not (out / f"full_{i:05d}.jpg").exists()]
    else:
        find = lambda v, i: rd / f"{v}_{i:05d}.png"  # noqa: E731
        todo = None
    for d in [] if a.whole else [rd, *(q for q in sorted(rd.iterdir()) if q.is_dir())]:              # a sequence's pictures carry Blender's frame: give them their index
        for p in sorted(d.glob("frame_*.png" if d != rd else "*_b[0-9]*.png")):
            name, bf = (d.name, p.stem.split("_")[-1]) if d != rd else p.stem.rsplit("_b", 1)
            p.rename(rd / f"{name}_{job['blender_frames'].index(int(bf)):05d}.png")
    for i in sorted(int(p.stem.split("_")[1]) for p in rd.glob("beauty_*.png")) if todo is None else todo:
        rng = np.random.default_rng([2024, i])
        raw = cv2.imread(str(find("beauty", i)))[..., ::-1]
        if maps is None:
            maps = SC.polynomial_maps(cam["screen"]["fitted"], cam["cycles_polynomial"], raw.shape[1::-1], tuple(cam["screen"]["size"])) if cam.get("lens") == "polynomial" else SC.raster_maps(mx, my, plan, raw.shape[1::-1])
        field = respond(cv2.remap(raw, *maps, cv2.INTER_LINEAR), R["field"], rng)
        o = job["overlay"]
        now = o["bar"][i]
        views = []
        for v in job["views"]:
            q = cv2.imread(str(find(v["name"], i)))[..., ::-1]
            views.append((v["place"], respond(BC.view_picture(q, v, q.shape[1] / v["lens"]["render_size"][0]), R.get(v["name"], R["view"]), rng)))
        full = LY.compose(field, views, dict(names=o["names"], teams=o["teams"], bar={k: q for k, q in now.items() if k != "t"}), a.marks)
        if a.whole:
            cv2.imwrite(str(out / f"part{a.share[0]}.jpg"), full[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 97, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
            (out / f"part{a.share[0]}.jpg").rename(out / f"full_{i:05d}.jpg")
            continue
        cv2.imwrite(str(out / f"full_{i:05d}.png"), full[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 1])
        print(out / f"full_{i:05d}.png")


if __name__ == "__main__":
    main()
