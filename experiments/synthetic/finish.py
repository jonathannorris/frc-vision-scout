"""Turn a render (blender_render.py or cv_render.py output) into broadcast-like frames and the 2D truth.

    uv run python experiments/synthetic/finish.py --job data/work/synth_20261212/spike1 --render render_cycles_pinhole_full_s16
        [--background data/out/<match>/reference_prematch.png]   composite renders: the real empty-field picture
        [--degrade]                                              broadcast-like softening, noise and JPEG artefacts
        [--video]                                                also write frames.mp4 (H.264) when the job is a clip
        [--video-width 1280]                                     and a smaller copy of each video

For each rendered frame it writes, in <job>/<render>/final/:
  field_<i>.png     the 1920x540 field view through the fitted broadcast lens
When the job lists the broadcast's bottom views (job["views"]) and the render has them, the whole 1920 x 1080 frame
is put together as well (broadcast.py): field view, the two hub views in their borders, the bars with what the real
match's bars showed. Stills are kept as full_<i>.png; a clip goes straight into broadcast.mp4 (the frames themselves
are not kept: 3 MB each). The truth's pixel positions are the same in both, the field view being the frame's top.

and one truth.json for the set: per frame and robot the team, alliance, field position, heading, the bumper point
(the pixel of the robot's centre at bumper height, as the detector's labels define it), the box around the whole robot
ignoring anything in front of it (box_amodal), the box around the pixels actually visible (box_visible, from the ID
picture) and the visible fraction; and each flying ball's position and pixel.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import synth_camera as SC  # noqa: E402
import broadcast as BC  # noqa: E402
import tag_redraw as TR  # noqa: E402


def degrade(img, rng, blur=0.8, noise=2.0, jpeg=72):
    """Rough stand-in for a broadcast encode: slight blur, sensor noise, one JPEG round trip."""
    out = cv2.GaussianBlur(img, (0, 0), blur).astype(np.float32)
    out += rng.normal(0, noise, out.shape).astype(np.float32)
    out = np.clip(out, 0, 255).astype(np.uint8)
    ok, enc = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, jpeg])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--background", default=None)
    ap.add_argument("--degrade", action="store_true")
    ap.add_argument("--video", action="store_true")
    ap.add_argument("--tags", choices=("auto", "always", "never"), default="auto",
                    help="redraw the field tags crisply so they decode: auto = when the job's mask marks tags")
    ap.add_argument("--video-width", type=int, default=0, help="also write the video this many pixels wide (frames and truth stay 1920 x 540)")
    a = ap.parse_args()

    jd = Path(a.job)
    rd = jd / a.render
    job = json.loads((jd / "job.json").read_text())
    truth = json.loads((jd / "truth3d.json").read_text())
    timing = json.loads((rd / "timing.json").read_text()) if (rd / "timing.json").exists() else {}
    if not timing and any(rd.glob("beauty_*.png")):
        # without the render's own record the scale is unknown; a guess of 1 once put a whole match in a corner of the frame
        first = cv2.imread(str(sorted(rd.glob("beauty_*.png"))[0]), cv2.IMREAD_UNCHANGED)
        pl = job["camera"]["pinhole"]
        if abs(first.shape[1] - pl["width"]) > 2:
            raise SystemExit(f"{rd}/timing.json is missing and the pictures are {first.shape[1]} wide, not the planned "
                             f"{pl['width']}: copy the render's timing.json into the folder first")
    # an animation render names its pictures by Blender frame (beauty_b00101.png): rename them to the frame's index
    index_of = {bf: i for i, bf in enumerate(job["blender_frames"])}
    for p in sorted(rd.glob("*_b[0-9]*.png")):
        kind, bf = p.stem.rsplit("_b", 1)
        p.rename(rd / f"{kind}_{index_of[int(bf)]:05d}.png")
    # Baku 0.6's own sequence render writes <kind>/frame_<blender frame>.png instead: bring those up beside the rest
    for d in sorted(q for q in rd.iterdir() if q.is_dir() and q.name != "final"):
        for p in sorted(d.glob("frame_[0-9]*.png")):
            p.rename(rd / f"{d.name}_{index_of[int(p.stem.split('_')[-1])]:05d}.png")
    cam = job["camera"]["fitted"]
    fd = rd / ("final_degraded" if a.degrade else "final")
    fd.mkdir(exist_ok=True)
    rng = np.random.default_rng(0)
    W, H = SC.OUT_W, SC.OUT_H

    lens = timing.get("lens", "pinhole")
    scale = float(timing.get("scale", 1.0))
    if lens == "pinhole":
        plan = SC.PinholePlan(**{k: job["camera"]["pinhole"][k] for k in ("width", "height", "f_px", "supersample")})
        mx, my = SC.warp_maps(cam, plan)
        if scale != 1.0:      # rendered smaller than planned: pixel centres scale about the picture corner
            mx, my = (mx + 0.5) * scale - 0.5, (my + 0.5) * scale - 0.5
        mx, my = mx.astype(np.float32), my.astype(np.float32)
    bgimg = cv2.imread(a.background) if a.background else None
    # field tags: too small to decode as rendered, so redrawn crisply where they show (tag_redraw.py)
    tag_colour = "tag" in job["id_colors"]
    tag_plan = TR.plan(job, jd, cam, (W, H)) if a.tags == "always" or (a.tags == "auto" and tag_colour) else []
    tags_drawn = 0
    id_cols = {k: np.array(v[::-1]) * 255 for k, v in job["id_colors"].items()}   # BGR

    def to_field(img, nearest=False):
        if lens == "pinhole":
            return cv2.remap(img, mx, my, cv2.INTER_NEAREST if nearest else cv2.INTER_AREA if False else cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_CONSTANT)
        x, y, w, h = [int(round(v * scale)) for v in timing["crop"]]
        out = img[y:y + h, x:x + w]
        return cv2.resize(out, (W, H), interpolation=cv2.INTER_NEAREST if nearest else cv2.INTER_AREA) if scale != 1.0 else out

    # the whole broadcast frame, when the render has the job's other views
    views = [v for v in (job.get("views") or []) if any(rd.glob(f"{v['name']}_[0-9]*.png"))]
    view_scale = float(timing.get("view_scale", scale))
    n_have = sum(1 for i in range(len(truth["frames"])) if (rd / f"beauty_{i:05d}.png").exists())
    keep_full = bool(views) and n_have <= 120
    fps_i = str(int(round(job["fps"])))
    pipes = []
    if views and a.video:
        def encoder(path, width=None):
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{BC.W}x{BC.H}", "-framerate", fps_i,
                   "-i", "-"] + (["-vf", f"scale={width}:-2:flags=area"] if width else []) + \
                  ["-c:v", "libx264", "-crf", "21", "-pix_fmt", "yuv420p", str(path)]
            return path, subprocess.Popen(cmd, stdin=subprocess.PIPE)
        pipes.append(encoder(fd / "broadcast.mp4"))
        if a.video_width:
            pipes.append(encoder(fd / f"broadcast_{a.video_width}w.mp4", a.video_width))

    frames_out = []
    for i, fr in enumerate(truth["frames"]):
        bp = rd / f"beauty_{i:05d}.png"
        if not bp.exists():
            continue
        raw = cv2.imread(str(bp), cv2.IMREAD_UNCHANGED)
        if raw.shape[2] == 4:                              # composite render over a real background
            rgb, al = to_field(raw[:, :, :3]), to_field(raw[:, :, 3]).astype(np.float32)[:, :, None] / 255
            base = bgimg[:H, :W].astype(np.float32) if bgimg is not None else np.zeros((H, W, 3), np.float32)
            img = np.clip(rgb.astype(np.float32) * al + base * (1 - al), 0, 255).astype(np.uint8)   # straight alpha
        else:
            img = to_field(raw)
        ip = rd / f"id_{i:05d}.png"
        idimg = to_field(cv2.imread(str(ip)), nearest=True) if ip.exists() else None
        if tag_plan and idimg is not None:
            tags_drawn += TR.apply(img, tag_plan, idimg, tag_colour)
        if a.degrade:
            img = degrade(img, rng)
        cv2.imwrite(str(fd / f"field_{i:05d}.png"), img)
        if views:
            pics = {}
            for v in views:
                vp = rd / f"{v['name']}_{i:05d}.png"
                if vp.exists():
                    pic = BC.view_picture(cv2.imread(str(vp), cv2.IMREAD_COLOR), v, view_scale)
                    pics[v["name"]] = degrade(pic, rng) if a.degrade else pic
            full = BC.compose(img, pics, job, job["source_frames"][i])
            if keep_full:
                cv2.imwrite(str(fd / f"full_{i:05d}.png"), full)
            for _, pr in pipes:
                pr.stdin.write(full.tobytes())

        for r in fr["robots"]:
            x0, y0, x1, y1 = r["box_amodal"]
            r["in_view"] = bool(x1 > 0 and x0 < W and y1 > 0 and y0 < H)
            r["box_visible"], r["visible_px"] = None, None
            if idimg is not None:
                m = (np.abs(idimg.astype(int) - id_cols["robot_" + r["slot"]]).sum(2) < 120)
                ys, xs = np.nonzero(m)
                r["visible_px"] = int(m.sum())
                if len(xs):
                    r["box_visible"] = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
                # share of the unoccluded robot that is visible: visible pixels over the amodal box area is only a
                # rough measure (a box is not a silhouette); 'occluded' is flagged when the visible box is much smaller
                ab = max(1.0, (min(x1, W) - max(x0, 0)) * (min(y1, H) - max(y0, 0)))
                vb = 0.0 if r["box_visible"] is None else (r["box_visible"][2] - r["box_visible"][0]) * (r["box_visible"][3] - r["box_visible"][1])
                r["visible_box_ratio"] = round(vb / ab, 3)
        fr["file"] = f"field_{i:05d}.png"
        frames_out.append(fr)
    for path, pr in pipes:
        pr.stdin.close()
        if pr.wait() != 0:
            raise SystemExit(f"ffmpeg failed writing {path}")
        print("video", path, f"{path.stat().st_size / 1e6:.1f} MB")
    truth["frames"] = frames_out
    truth["render"] = dict(folder=a.render, degraded=a.degrade, background=a.background, timing=timing,
                           full_frame=dict(size=[BC.W, BC.H], views=[dict(name=v["name"], place=v["place"], size=v["size"]) for v in views],
                                           note="field view at the top left; truth pixels are the same in the full frame") if views else None)
    (fd / "truth.json").write_text(json.dumps(truth))
    print(f"{len(frames_out)} frames -> {fd}" + (f"; field tags redrawn {tags_drawn} times ({len(tag_plan)} tags in view)" if tag_plan else ""))

    if a.video and frames_out:
        out = fd / "frames.mp4"
        first = str(min(int(q.stem.split("_")[1]) for q in fd.glob("field_[0-9]*.png")))     # a trial may not start at frame 0
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(int(round(job["fps"]))), "-start_number", first, "-i",
                        str(fd / "field_%05d.png"), "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", str(out)],
                       check=True)
        print("video", out, f"{out.stat().st_size / 1e6:.1f} MB")
        if a.video_width:                                         # a smaller copy, e.g. 1280 for the 720p version of the field view
            small = fd / f"frames_{a.video_width}w.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(int(round(job["fps"]))), "-start_number", first, "-i",
                            str(fd / "field_%05d.png"), "-vf", f"scale={a.video_width}:-2:flags=area", "-c:v", "libx264",
                            "-crf", "20", "-pix_fmt", "yuv420p", str(small)], check=True)
            print("video", small, f"{small.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
