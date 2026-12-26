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


def detail_weight(luma):
    """Avoid amplifying patterns close to the pixel pitch, e.g. wire mesh.

    Compare the energy of the difference from four neighbours to total
    local variance. A small noise floor keeps dark, flat patches stable.
    """
    def mean(x):
        return cv2.boxFilter(x, -1, (9, 9))

    high = cv2.Laplacian(luma, -1) * .25
    variance = np.maximum(mean(luma*luma) - mean(luma)**2, 0.)
    # Sliding sums can leave tiny negative round-off errors in flat areas.
    energy = np.maximum(mean(high*high), 0.)
    fraction = np.sqrt(energy / (variance + 8.**2))
    return np.clip((.69 - fraction) / .23, 0., 1.)


def camera_detail(rgb, detail):
    """Unsharp mask on video luma only, with a dead band for camera noise."""
    radius = detail["radius"]
    luma = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)

    def blur(x):
        return cv2.GaussianBlur(x, (0, 0), radius)

    delta = luma - blur(luma)
    amount = detail["gain"] * np.maximum(np.abs(delta) - detail["threshold"], 0.)
    boost = np.sign(delta) * np.minimum(amount, detail["limit"])
    boost *= detail_weight(luma)
    return np.rint(np.clip(rgb + boost[:, :, None], 0, 255)).astype(np.uint8)


def broadcast_response(rgb, cfg, rng, exposure=None):
    """Lens and sensor first, then a luma detail circuit and subsampled video."""
    if "detail" not in cfg:
        return respond(rgb, cfg, rng)
    if isinstance(cfg["detail"], dict):                              # Houston 2024: the plain response, then a careful sharpening
        return camera_detail(respond(rgb, cfg, rng), cfg["detail"])
    smooth = cv2.GaussianBlur
    x = rgb.astype("f")
    if exposure is not None:
        exposure.lamps(x)
    if cfg["blur"]:
        x = smooth(x, (0, 0), cfg["blur"])
    if cfg.get("distance_blur"):
        # In the high wide shot only the rear seats are outside the focus range.
        w = np.clip((100 - np.arange(len(x), dtype="f")) / 55, 0, 1)[:, None, None]
        x[:100] += w[:100] * (smooth(x[:110], (0, 0), cfg["distance_blur"])[:100] - x[:100])
    if cfg["glow"]:
        # Light scattered by the lens. A small core and a broader tail, retaining LED hue.
        hot = x * np.clip((x.max(2, keepdims=True) - 193) / 62, 0, 1)**2
        low = cv2.resize(hot, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
        tail = cv2.resize(smooth(low, (0, 0), 3.7), x.shape[1::-1])
        # Small sources bleed into adjacent dark areas. Limit the halo
        # from broad white surfaces such as the reflection of a light bank.
        core = smooth(hot, (0, 0), 2.6)
        spread = np.maximum(.56 * core + .72 * tail - .32 * hot, 0)
        x += .26 * cfg["glow"] * (core + tail)
        if cfg.get("flare"):
            # A small clipped lamp produces a brighter star and a haze
            # than the same number of pixels in a broad white surface.
            mask = np.maximum(1 - low.max(axis=2, keepdims=True) / 255, 0)
            local = smooth(low, (0, 0), 2.1)
            sparks = local * np.maximum(1. - local.max(axis=2, keepdims=True) / 102, 0)**2
            streak = cv2.GaussianBlur(low, (0, 0), 5, sigmaY=.45)
            stray = (sparks + .17 * streak * mask) * np.array([1., .88, 1.14], "f")
            spread += cfg["flare"] * cv2.resize(stray, x.shape[1::-1])
        if cfg.get("lamp_halo"):
            # The end cameras look up into the house lights. Estimate excess
            # radiance from white clipping against dark backgrounds. Limit the
            # contribution from broad, brightly lit areas of metal or carpet.
            scene = cv2.resize(x, low.shape[1::-1], interpolation=cv2.INTER_AREA)
            backdrop = smooth(scene.mean(axis=2), (0, 0), 5.)
            source = np.clip((low.min(axis=2) - 180) / 61, 0, 1)
            source *= np.clip((97 - backdrop) / 46, 0, 1)
            halo = smooth(source, (0, 0), 2.4) + .73 * smooth(source, (0, 0), 6.2)
            spill = np.array([1., .84, .73], "f") * np.minimum(halo, .35)[..., None]
            spread += cfg["lamp_halo"] * cv2.resize(spill, x.shape[1::-1])
    lut = np.stack([np.interp(np.arange(256), *np.array(cfg["curve"][c]).T) for c in "rgb"], axis=1)
    x = cv2.LUT(np.clip(x + .5, 0, 255).astype("uint8"), lut.astype("f")[None, :, :])
    if cfg["glow"]:
        x += cfg["glow"] * spread * (1 - x / 255)
    if cfg.get("fringe"):
        # Subpixel lateral colour at the edges of the lens. Keep green and
        # the camera model fixed. Red and blue separate in opposite directions.
        u = np.linspace(-1, 1, x.shape[1], dtype="f")[None, :] * cfg["fringe"]
        for k, offset in ((0, -.48 * u), (2, u)):
            band = x[:, :, k]
            shift = np.diff(band, axis=1)
            band[:, 1:] += np.minimum(offset[:, 1:], 0) * shift
            band[:, :-1] += np.maximum(offset[:, :-1], 0) * shift
    y = cv2.cvtColor(x, cv2.COLOR_RGB2GRAY)
    chroma = smooth(x - y[..., None], (0, 0), cfg["chroma_blur"])
    detail = y - smooth(y, (0, 0), cfg["radius"])
    fine = y - smooth(y, (0, 0), .95)
    # Suppress noise in quiet blocks before boosting fine detail. Let
    # widely spaced edges and narrow highlights survive this filter.
    activity = cv2.blur(np.abs(detail), (7, 7))
    y -= .77 * fine * np.clip(1 - activity / 3.8, 0, 1)
    # Limit overshoot at the hardest edges, keeping relief on the carpet
    # and little glints on the metal which survive broadcast sharpening.
    y += cfg["detail"] * np.clip(detail, -46, 46)
    y += cfg.get("texture", 0.) * fine * np.clip(1 - np.abs(detail) / 40, 0, 1)
    if cfg.get("peaking"):
        # Boost narrow ridges (lamps, chain and lettering) more than steps.
        # A thin bright or dark line has opposite gradients on either side.
        ridge = np.zeros_like(fine)
        for s, dest in ((y, ridge), (y.T, ridge.T)):
            a, b = s[:, 2:-2] - s[:, :-4], s[:, 2:-2] - s[:, 4:]
            strength = np.where(a * b > 0, np.minimum(np.abs(a), np.abs(b)), 0)
            np.maximum(dest[:, 2:-2], strength, out=dest[:, 2:-2])
        strength = np.clip((ridge - 29) / 40, 0, 1) * np.clip((activity - 7) / 6, 0, 1)
        y += cfg["peaking"] * np.clip(fine, -37, 37) * strength
    # The wide feed retains more grain on lit fabric than in the dark seats.
    # Model signal-dependent noise before the camera feed is quantized.
    sigma = cfg["noise"]
    if cfg.get("shot"):
        signal = np.clip((y - 50) / 83, 0, 1) * np.clip((240 - y) / 73, 0, 1)
        sigma = np.sqrt(sigma**2 + cfg["shot"]**2 * signal)
    if exposure is None:
        y += rng.standard_normal(y.shape, dtype=np.float32) * sigma
    else:
        exposure.residual(y,sigma,rng)
    rgb = np.clip(y[..., None] + cfg["sat"] * chroma + .5, 0, 255).astype("uint8")
    # Quantize the camera feeds separately, before the clean graphics key.
    encoded = cv2.imencode(".jpg", rgb[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, cfg["quality"]])[1]
    return cv2.imdecode(encoded, cv2.IMREAD_COLOR)[:, :, ::-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, type=Path)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--marks", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--response", type=Path, help="JSON with response for the wide and end cameras")
    ap.add_argument("--whole", action="store_true", help="a whole match in WebP (render_<tag>/<view>/frame_0003.webp ..., named by Blender's frame), written as JPEG")
    ap.add_argument("--share", type=int, nargs=2, default=(0, 1), metavar=("K", "N"), help="with --whole: this process's share, every Nth picture from K")
    a = ap.parse_args()
    job = json.loads((a.job / "job.json").read_text())
    rd, out = a.job / f"render_{a.tag}", a.out or a.job / f"finished_{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    R = json.loads(a.response.read_text()) if a.response else dict(field=PLAIN, view=PLAIN)
    LY = y2024.layout24_einstein if job["layout"].startswith("einstein") else y2024.layout24
    live = job["layout"]=="oncmp2024" and job["match"]=="2024oncmp_f1m1" and R.get("motion")
    if live:
        from y2024.video24 import Exposure, audience, projector
        rows = json.loads((a.job/"truth3d.json").read_text())["frames"]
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
        rng = np.random.default_rng([2024, job["source_frames"][i] if live else i])
        raw = cv2.imread(str(find("beauty", i)))[..., ::-1]
        if maps is None:
            maps = SC.polynomial_maps(cam["screen"]["fitted"], cam["cycles_polynomial"], raw.shape[1::-1], tuple(cam["screen"]["size"])) if cam.get("lens") == "polynomial" else SC.raster_maps(mx, my, plan, raw.shape[1::-1])
        wide = cv2.remap(raw, *maps, cv2.INTER_LINEAR)
        if live:
            audience(wide,job["source_frames"][i])
        field = broadcast_response(wide, R["field"], rng, Exposure(job,rows,i) if live else None)
        o = job["overlay"]
        now = o["bar"][i]
        if live:
            now = LY.ontario_feed(now,job["source_frames"][i])
        views = []
        for v in job["views"]:
            q = cv2.imread(str(find(v["name"], i)))[..., ::-1]
            feed = BC.view_picture(q, v, q.shape[1] / v["lens"]["render_size"][0])
            if live and v["name"] == "view_red":
                projector(feed,field)
            views.append((v["place"], broadcast_response(feed, R.get(v["name"], R.get("view", PLAIN)), rng,
                                                         Exposure(job,rows,i,v) if live else None)))
        full = LY.compose(field, views, dict(names=o["names"], teams=o["teams"], bar={k: q for k, q in now.items() if k != "t"}), a.marks)
        if a.whole:
            cv2.imwrite(str(out / f"part{a.share[0]}.jpg"), full[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 97, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
            (out / f"part{a.share[0]}.jpg").rename(out / f"full_{i:05d}.jpg")
            continue
        cv2.imwrite(str(out / f"full_{i:05d}.png"), full[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 1])
        print(out / f"full_{i:05d}.png")


if __name__ == "__main__":
    main()
