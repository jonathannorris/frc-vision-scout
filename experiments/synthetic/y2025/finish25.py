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
import layout25  # noqa: E402
import layout25_einstein  # noqa: E402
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
    ap.add_argument("--fade", type=float, default=10, help="pictures that change takes: the broadcast fades from one camera to the other")
    ap.add_argument("--whole", action="store_true", help="a whole match in WebP (render_<tag>/<view>/frame_0003.webp ...), written as JPEG")
    ap.add_argument("--share", type=int, nargs=2, default=(0, 1), metavar=("K", "N"), help="with --whole: this process's share, every Nth picture from K")
    a = ap.parse_args()
    job = json.loads((a.job / "job.json").read_text())
    rd, out = a.job / f"render_{a.tag}", a.out or a.job / f"finished_{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    R = json.loads(a.response.read_text()) if a.response else dict(field=PLAIN, view=PLAIN)
    einstein = job["layout"].startswith("einstein")
    LY = layout25_einstein if einstein else layout25
    cam = job["camera"]
    plan = SC.PinholePlan(**{k: cam["pinhole"][k] for k in ("width", "height", "f_px", "supersample")})
    mx, my = SC.warp_maps(cam["screen"]["fitted"], plan, out_size=tuple(cam["screen"]["size"]))
    maps = None
    if a.whole:                                                       # a whole match, sent home as one WebP a picture, named by Blender's frame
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
        rng = np.random.default_rng([2025, i])
        raw = cv2.imread(str(find("beauty", i)))[..., ::-1]
        if maps is None:
            maps = SC.polynomial_maps(cam["screen"]["fitted"], cam["cycles_polynomial"], raw.shape[1::-1], tuple(cam["screen"]["size"])) if cam.get("lens") == "polynomial" else SC.raster_maps(mx, my, plan, raw.shape[1::-1])
        field = respond(cv2.remap(raw, *maps, cv2.INTER_LINEAR), R["field"], rng)
        o = job["overlay"]
        now = o["bar"][i]
        share = float(np.clip((now["t"] - a.late_from) * job["fps"] / max(a.fade, 1e-6) + .5, 0, 1))      # how much of the late camera shows
        said = dict(names=o["names"], teams=o["teams"], title=o["title"], bar={k: q for k, q in now.items() if k != "t"})
        views = []
        for v in job["views"]:
            late = v["name"].endswith("_late")
            if not (share if late else 1 - share) > 0:
                continue
            q = cv2.imread(str(find(v["name"], i)))[..., ::-1]
            pic = BC.view_picture(q, v, q.shape[1] / v["lens"]["render_size"][0])
            pic = respond(pic, R.get("view_late", R["view"]) if late else R["view"], rng)
            if einstein:                                              # three pictures after two: the whole screen fades, below
                views.append((v["place"], pic, late))
                continue
            under = [k for k, (place, _) in enumerate(views) if place == v["place"]]
            if under:                                                 # the late views come after the early ones
                pic = np.round(views[under[0]][1] * (1. - share) + pic * share).astype("uint8")
                views[under[0]] = (v["place"], pic)
            else:
                views.append((v["place"], pic))
        if einstein:
            both = [LY.compose(field, [v[:2] for v in views if v[2] == late], said, a.marks, late) for late in (False, True) if any(v[2] == late for v in views)]
            full = both[0] if len(both) == 1 else np.round(both[0] * (1. - share) + both[1] * share).astype("uint8")
        else:
            full = LY.compose(field, views, said, a.marks)
        if a.whole:                                                   # near lossless and a tenth of the size: thousands of pictures
            cv2.imwrite(str(out / f"part{a.share[0]}.jpg"), full[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 97, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
            (out / f"part{a.share[0]}.jpg").rename(out / f"full_{i:05d}.jpg")
            continue
        cv2.imwrite(str(out / f"full_{i:05d}.png"), full[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 1])
        print(out / f"full_{i:05d}.png")


if __name__ == "__main__":
    main()
