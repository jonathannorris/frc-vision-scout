"""Rendered 2025 test pictures -> the broadcast's screen: lens, end views, camera response, layout.

    python y2025/finish25.py --job <job folder> --tag <render tag> [--marks <folder>] [--late-from 139.5]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import broadcast as BC  # noqa: E402
import layout25 as LY  # noqa: E402
import synth_camera as SC  # noqa: E402

PLAIN = dict(blur=0., noise=0., glow=0., sat=1.)


def respond(img, r, rng):
    x = img.astype(np.float32) / 255
    if r["blur"]:
        x = cv2.GaussianBlur(x, (0, 0), r["blur"])
    if r.get("glow"):                                                    # bright things spill a little, as in both real cameras
        hot = np.clip(x - .82, 0, None)
        x = x + r["glow"] * cv2.GaussianBlur(hot, (0, 0), 14)
    if "curve" in r:
        x = np.stack([np.interp(x[..., k] * 255, *np.array(r["curve"][c], float).T) for k, c in enumerate("rgb")], -1).astype("f") / 255
    g = x @ np.array([.2126, .7152, .0722], "f")
    x = g[..., None] + (x - g[..., None]) * r["sat"]
    if r["noise"]:
        n = rng.normal(0, r["noise"] / 255, x.shape[:2]).astype("f")
        x = x + cv2.GaussianBlur(n, (0, 0), .8)[..., None] * 1.8
    return np.clip(x * 255, 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, type=Path)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--marks", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--response", type=Path, help="JSON with the two cameras' response")
    ap.add_argument("--late-from", type=float, default=139.5, help="video second at which the end views change to the cage cameras")
    a = ap.parse_args()
    job = json.loads((a.job / "job.json").read_text())
    rd, out = a.job / f"render_{a.tag}", a.out or a.job / f"finished_{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    R = json.loads(a.response.read_text()) if a.response else dict(field=PLAIN, view=PLAIN)
    cam = job["camera"]
    plan = SC.PinholePlan(**{k: cam["pinhole"][k] for k in ("width", "height", "f_px", "supersample")})
    mx, my = SC.warp_maps(cam["screen"]["fitted"], plan, out_size=tuple(cam["screen"]["size"]))
    maps = None
    for d in [rd, *(q for q in sorted(rd.iterdir()) if q.is_dir())]:              # a sequence's pictures carry Blender's frame: give them their index
        for p in sorted(d.glob("frame_*.png" if d != rd else "*_b[0-9]*.png")):
            name, bf = (d.name, p.stem.split("_")[-1]) if d != rd else p.stem.rsplit("_b", 1)
            p.rename(rd / f"{name}_{job['blender_frames'].index(int(bf)):05d}.png")
    for p in sorted(rd.glob("beauty_*.png")):
        i = int(p.stem.split("_")[1])
        rng = np.random.default_rng([2025, i])
        raw = cv2.imread(str(p))[..., ::-1]
        if maps is None:
            maps = SC.raster_maps(mx, my, plan, raw.shape[1::-1])
        field = respond(cv2.remap(raw, *maps, cv2.INTER_LINEAR), R["field"], rng)
        o = job["overlay"]
        now = o["bar"][i]
        late = now["t"] >= a.late_from
        views = []
        for v in job["views"]:
            if v["name"].endswith("_late") != late:
                continue
            q = cv2.imread(str(rd / f"{v['name']}_{i:05d}.png"))[..., ::-1]
            pic = BC.view_picture(q, v, q.shape[1] / v["lens"]["render_size"][0])
            views.append((v["place"], respond(pic, R.get("view_late", R["view"]) if late else R["view"], rng)))
        full = LY.compose(field, views, dict(names=o["names"], teams=o["teams"], title=o["title"], bar={k: q for k, q in now.items() if k != "t"}), a.marks)
        cv2.imwrite(str(out / f"full_{i:05d}.png"), full[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 1])
        print(out / f"full_{i:05d}.png")


if __name__ == "__main__":
    main()
