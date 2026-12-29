"""Turn a render (blender_render.py or cv_render.py output) into broadcast-like frames and the 2D truth.

    uv run python experiments/synthetic/finish.py --job data/work/synth_20261212/spike1 --render render_cycles_pinhole_full_s16
        [--background data/out/<match>/reference_prematch.png]   composite renders: the real empty-field picture
        [--degrade]                                              broadcast-like softening, noise and JPEG artefacts
        [--video]                                                also write frames.mp4 (H.264) when the job is a clip
        [--ontario-video]                                        Ontario H.264 profile for --strict --video
        [--video-width 1280]                                     and a smaller copy of each video
        [--workers 4]                                            frames in parallel processes (default 1)
        [--frames 0:120]                                         only these frame indices (A:B, B not included): a short trial
        [--profile]                                              print the time spent in each stage
        [--fill-clock]                                           fill the bar's clock where the real match's reading has gaps
        [--final final_clockfix]                                 write into this folder of the render folder instead of final/

For each rendered frame it writes, in <job>/<render>/final/:
  field_<i>.png     the 1920x540 field view through the fitted broadcast lens
When the job lists the broadcast's bottom views (job["views"]) and the render has them, the whole 1920 x 1080 frame
is put together as well (broadcast.py): field view, the two hub views in their borders, the bars with what the real
match's bars showed. Stills are kept as full_<i>.png; a clip goes straight into broadcast.mp4 (the frames themselves
are not kept: 3 MB each). The truth's pixel positions are the same in both, the field view being the frame's top.
A job with another broadcast layout (job["layout"], broadcast.LAYOUTS; the 2026 Championship) has a taller field
picture (job["camera"]["screen"]): the render covers all of it, the whole frame shows all of it, and field_<i>.png,
frames.mp4 and the truth are its 1920 x 540 window (rows window_y0 .. window_y0 + 539 of the frame), as before.

and one truth.json for the set: per frame and robot the team, alliance, field position, heading, the bumper point
(the pixel of the robot's centre at bumper height, as the detector's labels define it), the box around the whole robot
ignoring anything in front of it (box_amodal), the box around the pixels actually visible (box_visible, from the ID
picture) and the visible fraction; and each flying ball's position and pixel.

Speed (18 December 2026): the render folder is listed once instead of being probed file by file (a slow call each on
the NAS); frames can be worked in parallel processes (--workers), their results taken in frame order through a short
queue so memory stays small; frames.mp4 and its small copy are fed from memory in the same pass instead of reading
every field PNG back afterwards (the encoder gets the same RGB pixels the PNG decoder would give it). If the final
folder's field pictures are not exactly the frames of this run (older ones left from another run, or a gap), the two
videos are made from the PNGs as before, so the result is the same either way. Output is byte-for-byte the same as
the one-process version.
"""
from __future__ import annotations

import argparse
import collections
import fnmatch
import json
import os
import queue
import subprocess
import sys
import threading
import time
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import synth_camera as SC  # noqa: E402
import broadcast as BC  # noqa: E402
import tag_redraw as TR  # noqa: E402
import finish_camera as FC  # noqa: E402


def degrade(img, rng, blur=0.8, noise=2.0, jpeg=72):
    """Rough stand-in for a broadcast encode: slight blur, sensor noise, one JPEG round trip."""
    out = cv2.GaussianBlur(img, (0, 0), blur).astype(np.float32)
    out += rng.normal(0, noise, out.shape).astype(np.float32)
    out = np.clip(out, 0, 255).astype(np.uint8)
    ok, enc = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, jpeg])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)


def robot_mask(idimg, col):
    """Pixels of the ID picture within 120 (sum over the channels) of a robot's colour. When the colour is whole
    numbers 0-255 (every job so far) this is done in 8-bit with the same answer: |p - c| is exact, and a channel sum
    capped at 255 decides '< 120' the same as the true sum."""
    if all(float(c).is_integer() and 0 <= c <= 255 for c in col):
        d = cv2.absdiff(idimg, (float(col[0]), float(col[1]), float(col[2]), 0.0))
        return cv2.transform(d, np.ones((1, 3), np.float32)) < 120
    return np.abs(idimg.astype(int) - col).sum(2) < 120


# ---- the work on one frame: in this process (--workers 1) or in a worker process
CTX: dict = {}


def _init_worker(ctx, threads):
    CTX.clear()
    CTX.update(ctx)
    if threads is not None:
        cv2.setNumThreads(threads)


def required_names(timing, job, field_only=False):
    """Exact paths from the checked pull. No scans or renames in this mode."""
    if not timing.get("frames"):
        raise ValueError("--strict needs timing.json including frames")
    names = set()
    cameras = [] if field_only else [v["name"] for v in job.get("views",[])]
    if timing.get("views",[]) != cameras:
        raise ValueError("Expected one image for each view in the job")
    for record in timing["frames"]:
        i = record["index"]
        if (i < 0 or i >= len(job["blender_frames"]) or
                record["blender_frame"] != job["blender_frames"][i]):
            raise ValueError(f"Wrong Blender clock at job index {i}")
        for name in ("beauty","id",*cameras):
            path = f"{name}_{i:05d}.png"
            if path in names:
                raise ValueError(f"Duplicate entry for {path}")
            names.add(path)
    return names


def to_field(img, nearest=False, context=None):
    c = context if context is not None else CTX
    if c["lens"] == "pinhole":
        maps = (c["mx"], c["my"]) if nearest else c["beauty_maps"]
        return cv2.remap(img, *maps, cv2.INTER_NEAREST if nearest else cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT)
    W, H, scale = c.get("FW", c["W"]), c.get("FH", c["H"]), c["scale"]
    x, y, w, h = [int(round(v * scale)) for v in c["crop"]]
    out = img[y:y + h, x:x + w]
    return cv2.resize(out, (W, H), interpolation=cv2.INTER_NEAREST if nearest else cv2.INTER_AREA) if scale != 1.0 else out


def _compose(c, i, field, pics, source_frame, t):
    tb = time.perf_counter()
    if len(BC._CACHE) > 2:      # each drawn bar is 33 MB and the frames come in order: keep the last two only
        BC._CACHE.clear()
    full = BC.compose(field, pics, c["job"], source_frame)
    t5 = time.perf_counter(); t["compose"] = t5 - tb
    if c["keep_full"] or i in c["keep_stills"]:
        if not cv2.imwrite(os.path.join(c["fd"], f"full_{i:05d}.png"), full):
            raise OSError(f"Could not save full PNG at index {i}")
        t["write_png"] += time.perf_counter() - t5
    return full


def _steady_results(rows, ctx, poses, reuse=None):
    """Apply the centred filter before saving or compositing either colour output."""
    from steady_robots import centred, quiet_labels

    if ctx.get("follow"):
        def stream():
            for i, img, labels, data in rows:
                pics = data[0] or {}
                seen = data[-1]
                yield i, [img, *pics.values()], [labels, *(seen.get(n) for n in pics)], (list(pics), data[1:-1])

        def ready():
            for i, (img, *rest), (named, data) in centred(stream(), moving=True):
                # An empty map still requests a full broadcast for a single field camera.
                compose = named or ctx["job"].get("single_field")
                yield i, img, (dict(zip(named, rest, strict=True)) if compose else None, *data)
        frames = ready()
    else:
        frames = centred((i, img, quiet_labels(labels, poses, i), data[:-1]) for i, img, labels, data in rows)
    for i, img, (pics, source, stats, tags, t, whole) in frames:
        if ctx["field_pngs"] and not cv2.imwrite(os.path.join(ctx["fd"], f"field_{i:05d}.png"), img):
            raise OSError(f"Could not save field PNG at index {i}")
        field = img
        if whole is not None:
            # Never write through a view into the centred filter's history.
            field = whole.copy()
            y = ctx["y0"]
            field[y:y+ctx["H"]] = img
        if reuse is not None:
            full = reuse.frame(i, field, source)
        else:
            full = _compose(ctx, i, field, pics, source, t) if pics is not None else None
        yield i, img, full, stats, tags, True, t


def picture(name, flags=cv2.IMREAD_COLOR):
    """One rendered picture. With --stream it may still be on its way (vast/feed_packed.py): wait for it."""
    path = os.path.join(CTX["rd"], name)
    if CTX.get("stream"):
        end = time.monotonic() + 1800
        while not os.path.exists(path) and time.monotonic() < end:
            time.sleep(.05)
    return cv2.imread(path, flags)


def do_frame(i, slots, source_frame, motion=None):
    """Everything for frame i that does not depend on other frames. Returns the field picture, the whole frame (or
    None), each robot slot's (visible pixels, visible box), how many tags were redrawn, and the time per stage."""
    c = CTX
    for l,r,extra in c.get("field_ranges",()):
        if l<=source_frame<r:
            c={**c,**extra}
            break
    rd, fd, names, W, H = c["rd"], c["fd"], c["names"], c["W"], c["H"]
    t = {}
    t0 = time.perf_counter()
    raw = (c["records"].image(i) if c.get("records") else
           picture(f"beauty_{i:05d}.png", cv2.IMREAD_UNCHANGED))
    ipn = f"id_{i:05d}.png"
    idraw = picture(ipn) if ipn in names else None
    t1 = time.perf_counter(); t["read"] = t1 - t0
    if raw is None or c["strict"] and idraw is None:
        raise OSError(f"Missing or unreadable field pass at index {i}")
    if c["beauty_size"]:
        if raw.shape[1::-1] != c["beauty_size"] or (idraw is not None and idraw.shape[1::-1] != c["check_size"]):
            raise ValueError(f"Expected field {c['beauty_size']} and ID {c['check_size']} at {i}")
    elif c["strict"] and (raw.shape[:2] != idraw.shape[:2] or
                          (c["check_size"] and raw.shape[1::-1] != c["check_size"])):
        raise ValueError(f"Bad field or label size at {i}: {raw.shape} / {idraw.shape}")
    if raw.shape[2] == 4:                              # composite render over a real background
        rgb, al = to_field(raw[:, :, :3], context=c), to_field(raw[:, :, 3], context=c).astype(np.float32)[:, :, None] / 255
        bgimg = c["bgimg"]
        base = bgimg[:H, :W].astype(np.float32) if bgimg is not None else np.zeros((H, W, 3), np.float32)
        img = np.clip(rgb.astype(np.float32) * al + base * (1 - al), 0, 255).astype(np.uint8)   # straight alpha
    else:
        img = to_field(raw, context=c)
    idimg = to_field(idraw, nearest=True, context=c) if idraw is not None else None
    whole, y0 = None, c.get("y0")
    if y0 is not None:            # a layout's taller field picture: the truth's window is rows y0 .. y0 + H of it
        whole, img = img, img[y0:y0 + H]
        idimg = idimg[y0:y0 + H] if idimg is not None else None
    t2 = time.perf_counter(); t["lens"] = t2 - t1
    tags = 0
    if c["tag_plan"] and idimg is not None:
        tags = TR.apply(img, c["tag_plan"], idimg, c["tag_colour"], c["strict_cover"])
    if c["degrade"] and whole is not None:
        whole = degrade(whole, c["rng"])
        img = whole[y0:y0 + H]
    elif c["degrade"]:
        img = degrade(img, c["rng"])
    t3 = time.perf_counter(); t["tags"] = t3 - t2
    if c["event_finish"]:
        if whole is not None:
            camera = FC.finish_view(whole,c["event_finish"],"field",source_frame)
            whole, img = camera, camera[y0:y0 + H]
        else:
            img = FC.finish_view(img,c["event_finish"],"field",source_frame,idimg,c["id_cols"],motion)
        t["field_response"] = time.perf_counter() - t3
        t3 += t["field_response"]
    if not c.get("steady") and c["field_pngs"] and not cv2.imwrite(os.path.join(fd, f"field_{i:05d}.png"), img):
        raise OSError(f"Could not save field PNG at index {i}")
    t4 = time.perf_counter(); t["write_png"] = t4 - t3
    full = None
    seen = {}                                          # the end cameras' robots, when their ID pictures are here
    if c["views"] or c["job"].get("single_field"):
        pics = {}
        for v in c["views"]:
            vn = f"{v['name']}_{i:05d}.png"
            if vn in names:
                ta = time.perf_counter()
                vraw = picture(vn)
                if vraw is None:
                    raise OSError(f"Cannot decode {vn}")
                t["read"] += time.perf_counter() - ta
                pic = BC.view_picture(vraw, v, c["view_scale"])
                if v.get("aim_ranges"):
                    import timed_end
                    pic = timed_end.aim(pic, v, source_frame)
                if c["event_finish"]:
                    ta = time.perf_counter()
                    pic = FC.finish_view(pic,c["event_finish"],v["name"],source_frame)
                    t["view_response"] = t.get("view_response",0) + time.perf_counter()-ta
                pics[v["name"]] = degrade(pic, c["rng"]) if c["degrade"] else pic
                if c.get("follow"):
                    ids = picture(f"id_{v['name']}_{i:05d}.png")
                    if ids is not None and ids.shape != pic.shape and list(ids.shape[1::-1]) == v["lens"]["render_size"]:
                        # The mask covers the whole lens picture. Some input series are already cropped.
                        ids = BC.view_picture(ids, v, 1.)
                    if ids is None or ids.shape != pic.shape:
                        raise OSError(f"--follow-robots needs the ID picture of {v['name']} at {i} (render with view_ids)")
                    if v.get("aim_ranges"):
                        ids = timed_end.aim(ids, v, source_frame, ids=True)
                    marks = seen[v["name"]] = np.zeros(ids.shape[:2], np.uint8)
                    for s in slots:
                        marks[robot_mask(ids, c["id_cols"]["robot_" + s])] = c["steady"][s]
        if not c.get("steady"):
            full = _compose(c, i, img if whole is None else whole, pics, source_frame, t)
    if c.get("stream"):                                # the colour pictures are not read again; the masks stay for the checks
        for n in (f"beauty_{i:05d}.png", *(f"{v['name']}_{i:05d}.png" for v in c["views"])):
            Path(rd, n).unlink(missing_ok=True)
    t6 = time.perf_counter()
    stats = {}
    labels = np.zeros((H, W), np.uint8) if c.get("steady") else None
    if idimg is not None:
        for s in slots:
            m = robot_mask(idimg, c["id_cols"]["robot_" + s])
            if labels is not None:
                labels[m] = c["steady"][s]
            n = cv2.countNonZero(m.view(np.uint8))
            box = None
            if n:
                x, y, w, h = cv2.boundingRect(m.view(np.uint8))
                box = [int(x), int(y), int(x + w), int(y + h)]
            stats[s] = (int(n), box)
    t["mask"] = time.perf_counter() - t6
    if labels is not None:
        return i, img, labels, (pics if c["views"] or c["job"].get("single_field") else None, source_frame, stats, tags, t, whole, seen)
    return i, img, full, stats, tags, idimg is not None, t


ONTARIO_CRF = 24


class Encoder:
    """An ffmpeg x264 encoder fed raw frames through a pipe by its own thread, so four encoders take frames side by side."""

    def __init__(self, path, size, fps, pix_fmt, crf, width=None, *, ontario=False):
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", pix_fmt, "-s", f"{size[0]}x{size[1]}",
               "-framerate", fps, "-i", "-"]
        scale = f"scale={width}:-2:flags=area" if width else "scale=iw:ih"
        if ontario:
            # Convert RGB with the same matrix we signal. Preserve the small block
            # edges seen in the Ontario feed without resampling the main videos.
            crf = ONTARIO_CRF
            vf = (scale + ":out_color_matrix=bt709:out_range=tv,"
                  "setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709")
            if pix_fmt == "yuv420p":
                vf = vf.split(",", 1)[1]  # Already in limited-range BT.709
            cmd += ["-vf", vf, "-x264-params", "no-deblock=1", "-threads", "5"]
        elif width:
            cmd += ["-vf", scale]
        cmd += ["-c:v", "libx264", "-crf", str(crf), "-pix_fmt", "yuv420p", str(path)]
        self.path = path
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        self.q: queue.Queue = queue.Queue(maxsize=4)
        self.error = None
        self.waited = 0.0
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        try:
            while (b := self.q.get()) is not None:
                self.proc.stdin.write(b)
        except Exception as e:       # noqa: BLE001 - reported by close()
            self.error = e
            while self.q.get() is not None:
                pass

    def put(self, b):
        t = time.perf_counter()
        self.q.put(b)
        self.waited += time.perf_counter() - t

    def close(self):
        self.q.put(None)
        self.thread.join()
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass
        if self.proc.wait() != 0 or self.error:
            raise SystemExit(f"ffmpeg failed writing {self.path}")

    def abandon(self):
        self.q.put(None)
        self.thread.join()
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass
        self.proc.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--background", default=None)
    ap.add_argument("--degrade", action="store_true")
    ap.add_argument("--video", action="store_true")
    ap.add_argument("--ontario-video", action="store_true", help="with --video --strict, use limited-range "
                    "BT.709 and x264 CRF 24 without deblocking on all MP4s")
    ap.add_argument("--stream", action="store_true", help="the pictures arrive while this runs (vast/feed_packed.py): wait for "
                    "each, and delete the colour ones once used. Needs --strict")
    ap.add_argument("--strict", action="store_true", help="use timing.json names by job index from realism_pull.py "
                    "or isolated renders. Require all passes, do not scan or rename files")
    ap.add_argument("--no-field-pngs", action="store_true", help="only with --video --strict. Feed field frames "
                    "to the encoder directly. Truth stores video_frame and a null file")
    ap.add_argument("--keep-stills", default="", help="also keep full-resolution broadcast PNGs at these comma-separated indices")
    ap.add_argument("--integer-raster", action="store_true", help="match the pinhole rays to the truncated "
                    "Blender raster. Implied by an event with integer_raster or a recorded pixel border")
    ap.add_argument("--bar-marks", type=Path, help="local graphics for Ontario from broadcast_marks.py")
    ap.add_argument("--steady-robots", action="store_true",
                    help="centre a five-frame filter on slow robot interiors before encoding (strict field jobs)")
    ap.add_argument("--follow-robots", action=argparse.BooleanOptionalAction, default=None,
                    help="steady every robot against shimmer, moving ones along their own optical flow, in the field picture and "
                         "the end cameras. The default for a strict video whose end cameras have ID pictures (view_ids)")
    ap.add_argument("--reuse-broadcast", type=Path, help="reuse non-field samples from a matching base broadcast")
    ap.add_argument("--compact-bars", action="store_true", help="alpha-blend only the visible overlay regions")
    process = ap.add_mutually_exclusive_group()
    process.add_argument("--response", type=Path, help="override the event finish with a camera settings JSON")
    process.add_argument("--plain-camera", action="store_true", help="skip the job's event finish")
    ap.add_argument("--tags", choices=("auto", "always", "never"), default="auto",
                    help="redraw the field tags crisply so they decode: auto = when the job's mask marks tags")
    ap.add_argument("--video-width", type=int, default=0, help="also write the video this many pixels wide (frames and truth stay 1920 x 540)")
    ap.add_argument("--workers", type=int, default=1, help="frames worked in this many processes at once (1: in this process)")
    ap.add_argument("--frames", default=None, help="A:B: only frame indices A to B-1 (a short trial; either end may be left out)")
    ap.add_argument("--profile", action="store_true", help="print the time spent in each stage")
    ap.add_argument("--final", default=None, help="the output folder's name in the render folder (default final, or "
                                                  "final_degraded): a second finish beside an earlier one")
    ap.add_argument("--fill-clock", "--extend-clock", dest="fill_clock", action="store_true",
                    help="where the real match's bar has no clock reading (the clock would stand still), fill the clock, "
                         "shift counter and arrows by clock_fill.py; recorded in truth.json")
    a = ap.parse_args()
    if a.stream and not a.strict:
        ap.error("--stream needs --strict")
    if a.reuse_broadcast and not (a.strict and a.video and a.steady_robots and not a.video_width):
        ap.error("--reuse-broadcast needs --strict --video --steady-robots and native size")
    if a.follow_robots and (not a.strict or a.reuse_broadcast):
        ap.error("--follow-robots needs --strict and freshly rendered end cameras")
    if a.no_field_pngs and not (a.video and a.strict):
        ap.error("--no-field-pngs needs --video --strict")
    if a.ontario_video and not (a.video and a.strict):
        ap.error("--ontario-video needs --video --strict")
    t_start = time.perf_counter()

    jd = Path(a.job)
    rd = jd / a.render
    job = json.loads((jd / "job.json").read_text())
    truth = json.loads((jd / "truth3d.json").read_text())
    timing = json.loads((rd / "timing.json").read_text()) if (rd / "timing.json").exists() else {}
    # the render folder holds thousands of pictures: list it once (each look-up on the NAS is a slow network call)
    names = required_names(timing,job,bool(a.reuse_broadcast)) if a.strict else os.listdir(rd)
    if not timing and any(fnmatch.fnmatchcase(n, "beauty_*.png") for n in names):
        # without the render's own record the scale is unknown; a guess of 1 once put a whole match in a corner of the frame
        first = cv2.imread(str(rd / sorted(n for n in names if fnmatch.fnmatchcase(n, "beauty_*.png"))[0]), cv2.IMREAD_UNCHANGED)
        pl = job["camera"]["pinhole"]
        if abs(first.shape[1] - pl["width"]) > 2:
            raise SystemExit(f"{rd}/timing.json is missing and the pictures are {first.shape[1]} wide, not the planned "
                             f"{pl['width']}: copy the render's timing.json into the folder first")
    # an animation render names its pictures by Blender frame (beauty_b00101.png): rename them to the frame's index
    index_of = {bf: i for i, bf in enumerate(job["blender_frames"])}
    renamed = False
    for n in sorted(n for n in names if fnmatch.fnmatchcase(n, "*_b[0-9]*.png")):
        kind, bf = Path(n).stem.rsplit("_b", 1)
        (rd / n).rename(rd / f"{kind}_{index_of[int(bf)]:05d}.png")
        renamed = True
    # Baku 0.6's own sequence render writes <kind>/frame_<blender frame>.png instead: bring those up beside the rest
    subdirs = []
    if not a.strict:
        with os.scandir(rd) as it:
            subdirs = sorted(Path(e.path) for e in it if e.is_dir() and e.name != "final")
    for d in subdirs:
        for p in sorted(d.glob("frame_[0-9]*.png")):
            p.rename(rd / f"{d.name}_{index_of[int(p.stem.split('_')[-1])]:05d}.png")
            renamed = True
    if renamed:
        names = os.listdir(rd)
    names = set(names)
    cam = job["camera"]["fitted"]
    fd = rd / (a.final or ("final_degraded" if a.degrade else "final"))
    fd.mkdir(exist_ok=True)
    W, H = SC.OUT_W, SC.OUT_H
    screen = job["camera"].get("screen")      # a layout's taller field picture (build_job.py --layout), else None
    if screen and a.background:
        raise SystemExit("--background is not made for a job with a taller field picture (job.camera.screen)")

    lens = timing.get("lens", "pinhole")
    scale = float(timing.get("scale", 1.0))
    event = job.get("event_look") or {}
    response = json.loads(a.response.read_bytes()) if a.response else ({} if a.plain_camera else event.get("finish",{}))
    if response and a.degrade:
        ap.error("Choose a camera response or --degrade, or use --plain-camera --degrade")
    border = timing.get("border_px")
    corrected = a.integer_raster or event.get("integer_raster") or border is not None
    check_size = None
    if corrected and lens != "pinhole":
        raise ValueError("Integer raster registration requires a pinhole render")
    mx = my = None
    if lens == "pinhole":
        plan = SC.PinholePlan(**{k: job["camera"]["pinhole"][k] for k in ("width", "height", "f_px", "supersample")})
        mx, my = SC.warp_maps(cam, plan) if not screen else SC.warp_maps(screen["fitted"], plan, out_size=tuple(screen["size"]))
        if corrected:
            raw_size = tuple(timing.get("raster_px") or [int(round(plan.width*scale,6)),int(round(plan.height*scale,6))])
            mx,my = SC.raster_maps(mx,my,plan,raw_size,border)
            check_size = (border[2]-border[0],border[3]-border[1]) if border else raw_size
        elif scale != 1.0:      # rendered smaller than planned: pixel centres scale about the picture corner
            mx, my = (mx + 0.5) * scale - 0.5, (my + 0.5) * scale - 0.5
        mx, my = mx.astype(np.float32), my.astype(np.float32)
    beauty_maps, beauty_size = (mx, my), None
    if timing.get("ray_plan"):
        import render_camera as RC
        if lens != "pinhole" or set(timing["ray_plan"]) != {"beauty"}:
            raise ValueError("Only field colour can override the pinhole camera")
        check_size = check_size or (int(round(plan.width*scale,6)),int(round(plan.height*scale,6)))
        src = screen or job["camera"]
        raster = timing["ray_plan"]["beauty"]
        beauty_maps = RC.maps(src["fitted"], src.get("size",(W,H)), raster)
        beauty_size = RC.raw_size(raster)
    bgimg = cv2.imread(a.background) if a.background else None
    # field tags: too small to decode as rendered, so redrawn crisply where they show (tag_redraw.py)
    tag_colour = "tag" in job["id_colors"]
    tag_plan = TR.plan(job, jd, cam, (W, H)) if a.tags == "always" or (a.tags == "auto" and tag_colour) else []
    tags_drawn = 0
    id_cols = {k: np.array(v[::-1]) * 255 for k, v in job["id_colors"].items()}   # BGR

    # the whole broadcast frame, when the render has the job's other views
    views = [v for v in (job.get("views") or []) if any(fnmatch.fnmatchcase(n, f"{v['name']}_[0-9]*.png") for n in names)]
    view_scale = float(timing.get("view_scale", scale))
    n_have = sum(1 for i in range(len(truth["frames"])) if f"beauty_{i:05d}.png" in names)
    single = bool(screen and screen["layout"] == "wide" and not job.get("views"))
    keep_full = (bool(views) or single) and n_have <= 120
    fps_i = str(Fraction(job["fps"]).limit_denominator(10000))       # the recording's own rate: 30, 30000/1001, ...

    lo, hi = 0, len(truth["frames"])
    if a.frames:
        s0, _, s1 = a.frames.partition(":")
        lo, hi = int(s0) if s0 else lo, int(s1) if s1 else hi
    todo = [i for i in range(lo, min(hi, len(truth["frames"]))) if f"beauty_{i:05d}.png" in names]
    stills = set(map(int,a.keep_stills.split(","))) if a.keep_stills else set()
    if not stills.issubset(todo):
        ap.error("Every --keep-stills index must be in the selected render")
    if a.strict:
        if not todo:
            ap.error("No frames selected")
        if a.video and (np.any(np.diff(todo)!=1) or
                        np.any(np.diff(np.asarray(job["source_frames"])[todo])!=1)):
            ap.error("Video needs continuous frames at the source frame rate")

    if a.follow_robots is None:
        a.follow_robots = bool(a.strict and a.video and views and not a.reuse_broadcast and todo and
                               all(f"id_{v['name']}_s" in timing["frames"][0] if a.stream else
                                   (rd / f"id_{v['name']}_{todo[0]:05d}.png").is_file() for v in views) and
                               not (screen and screen["size"][0] != W))
        if a.follow_robots:
            print("robots steadied in all cameras (--no-follow-robots turns this off)")
        elif a.strict and a.video and views and not a.reuse_broadcast:
            print("WARNING: robots NOT steadied, they will shimmer: the end cameras' ID pictures (id_view_*) are missing")
    a.steady_robots = a.steady_robots or a.follow_robots
    if a.steady_robots and (not a.strict or (screen and (screen["size"][0] != W or
            not 0 <= screen["window_y0"] <= screen["size"][1] - H))):
        ap.error("--steady-robots needs a strict job with a registered 1920 x 540 window")
    broadcast_enc, frames_enc = [], []
    if a.reuse_broadcast:
        broadcast_enc.append(Encoder(fd / "broadcast.mp4", (BC.W, BC.H), fps_i, "yuv420p", 21, ontario=a.ontario_video))
    elif (views or single) and a.video:
        # Use exactly the RGB input of the reference PNG encode for both
        # Ontario streams. The BGR conversion path rounds chroma differently.
        full_fmt = "rgb24" if a.ontario_video else "bgr24"
        broadcast_enc.append(Encoder(fd / "broadcast.mp4", (BC.W, BC.H), fps_i, full_fmt, 21, ontario=a.ontario_video))
        if a.video_width:
            broadcast_enc.append(Encoder(fd / f"broadcast_{a.video_width}w.mp4", (BC.W, BC.H), fps_i, full_fmt,
                                         21, a.video_width, ontario=a.ontario_video))
    if a.video and todo:
        # the field pictures go straight to the encoders as RGB, the very pixels the PNG decoder would hand them
        frames_enc.append(Encoder(fd / "frames.mp4", (W, H), fps_i, "rgb24", 23, ontario=a.ontario_video))
        if a.video_width:
            frames_enc.append(Encoder(fd / f"frames_{a.video_width}w.mp4", (W, H), fps_i, "rgb24",
                                      20, a.video_width, ontario=a.ontario_video))

    # what the bars need of the job (the whole job, with its animation keys, is large to hand to every worker)
    clock_rec = None
    built = (job.get("overlay") or {}).get("clock_fill")     # gaps build_job.py already filled (clock_fill.py)
    if a.fill_clock or built:
        import clock_fill as CF
        clock_rec = CF.fill(job) if a.fill_clock else None
        if built and not (clock_rec and clock_rec.get("gaps")):
            clock_rec = json.loads(json.dumps(built))
        clock_rec = clock_rec or dict(gaps=[], frames_changed=0, shift="no clock readings or events in the job")
        rd_ = dict((job.get("overlay") or {}).get("read") or {})
        if (job.get("overlay") or {}).get("shift_box") is False:
            rd_.update(shift_num=None, shift_total=None, shift_timer_s=None)
        first_src = job["source_frames"][0]
        for g in clock_rec["gaps"]:
            g["filled_video_frames"] = [f - first_src for f in g["filled_source_frames"]]
        clock_rec.update(filled=bool(clock_rec["gaps"]),
                         note="Where the real match's bar had no clock reading (the gaps listed, in source frames and video "
                              "frames), the simulated bar's clock, shift counter and arrows are filled by clock_fill.py, not read. "
                              "The series below are what the bar shows, as [source frame, value], each holding until the next.",
                         **{k: rd_.get(k) for k in ("timer_s", "shift_num", "shift_total", "shift_timer_s", "red_arrow", "blue_arrow")})
        print(f"{'--fill-clock' if a.fill_clock else 'bar clock filled by build_job.py'}: {len(clock_rec['gaps'])} gaps filled, {clock_rec['frames_changed']} frames changed"
              + "".join(f"; source {g['filled_source_frames'][0]}-{g['filled_source_frames'][1]} (after {g['last_reading']})"
                        for g in clock_rec["gaps"]) + f"; shift: {clock_rec.get('shift')}")
    slim_job = {k: job[k] for k in ("views", "overlay", "fps", "layout") if k in job}
    if single:
        slim_job["single_field"] = True
    if a.compact_bars:
        slim_job['compact_bars'] = True
    marks = None
    if a.bar_marks:
        import broadcast_marks
        marks,slim_job["bar_marks"] = broadcast_marks.load(a.bar_marks,job)
    workers = max(1, a.workers)
    if a.degrade and workers > 1:
        print("--degrade draws its noise from one sequence in frame order: working in one process")
        workers = 1
    ctx = dict(rd=str(rd), fd=str(fd), names=names, stream=a.stream, W=W, H=H, lens=lens, mx=mx, my=my, scale=scale, crop=timing.get("crop"),
               strict=a.strict, check_size=check_size, beauty_maps=beauty_maps, beauty_size=beauty_size,
               keep_stills=stills, field_pngs=not a.no_field_pngs,
               event_finish=response, strict_cover=bool(event.get("clear_ids")),
               bgimg=bgimg, tag_plan=tag_plan, tag_colour=tag_colour, degrade=a.degrade, views=views,
               view_scale=view_scale, job=slim_job, keep_full=keep_full, id_cols=id_cols)
    if screen:
        ctx.update(y0=int(screen["window_y0"]), FW=int(screen["size"][0]), FH=int(screen["size"][1]))
    if job["camera"].get("source_ranges"):
        import timed_field
        if lens!="pinhole" or timing.get("ray_plan") or not corrected:
            raise ValueError("Timed field requires the standard integer pinhole raster")
        ctx["field_ranges"]=[]
        for row in job["camera"]["source_ranges"]:
            fit=row["camera"]
            uv=SC.raster_maps(*timed_field.maps(plan,screen,fit),plan,raw_size,border)
            tags=TR.plan(job,jd,fit,(W,H)) if tag_plan else []
            ctx["field_ranges"].append((row["first"],row["end"],dict(mx=uv[0],my=uv[1],beauty_maps=uv,tag_plan=tags)))
    if timing.get("packed_beauty"):
        from vast.field_records import FieldRecords
        if workers != 1 or not a.reuse_broadcast:
            ap.error("Stored WebP records need serial --reuse-broadcast")
        ctx["records"] = FieldRecords(rd)
    tasks = [(i, [r["slot"] for r in truth["frames"][i]["robots"]], job["source_frames"][i],
              FC.velocities(truth["frames"],i) if response and not screen else None) for i in todo]
    if a.steady_robots:
        codes = {bot["slot"]: bot["id"] for bot in job["robots"]}
        ctx["steady"] = codes
        ctx["follow"] = a.follow_robots
        poses = {i: {codes[r["slot"]]: (*r["bumper_uv"], r["yaw"]) for r in truth["frames"][i]["robots"]}
                 for i in todo}
    del job                                 # its animation keys are hundreds of MB, and not needed past this point

    stage = collections.Counter()
    t_main = collections.Counter()

    def results():
        if workers == 1:
            _init_worker(dict(ctx, rng=np.random.default_rng(0)), None)
            for tk in tasks:
                yield do_frame(*tk)
            return
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(workers, initializer=_init_worker, initargs=(dict(ctx, rng=None), 1)) as pool:
            pending = collections.deque()
            it = iter(tasks)
            for tk in it:                                  # a short queue: a whole frame is 6 MB
                pending.append(pool.apply_async(do_frame, tk))
                if len(pending) >= 2 * workers + 2:
                    yield pending.popleft().get()
            while pending:
                yield pending.popleft().get()

    frames_out = []
    done = []
    try:
        tw = time.perf_counter()
        reuse = None
        if a.reuse_broadcast:
            from reuse_broadcast import Reuse
            reuse = Reuse(a.reuse_broadcast, todo, slim_job, a.ontario_video)
        rows = _steady_results(results(), ctx, poses, reuse) if a.steady_robots else results()
        for i, img, full, stats, tags, has_id, t in rows:
            t_main["wait_for_frames"] += time.perf_counter() - tw
            stage.update(t)
            tags_drawn += tags
            te = time.perf_counter()
            if full is not None:
                fb = (cv2.cvtColor(full, cv2.COLOR_BGR2RGB) if a.ontario_video and not reuse else full).tobytes()
                for e in broadcast_enc:
                    e.put(fb)
            if frames_enc:
                rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).tobytes()
                for e in frames_enc:
                    e.put(rgb)
            t_main["feed_encoders"] += time.perf_counter() - te
            fr = truth["frames"][i]
            for r in fr["robots"]:
                x0, y0, x1, y1 = r["box_amodal"]
                r["in_view"] = bool(x1 > 0 and x0 < W and y1 > 0 and y0 < H)
                r["box_visible"], r["visible_px"] = None, None
                if has_id:
                    r["visible_px"], r["box_visible"] = stats[r["slot"]]
                    # share of the unoccluded robot that is visible: visible pixels over the amodal box area is only a
                    # rough measure (a box is not a silhouette); 'occluded' is flagged when the visible box is much smaller
                    ab = max(1.0, (min(x1, W) - max(x0, 0)) * (min(y1, H) - max(y0, 0)))
                    vb = 0.0 if r["box_visible"] is None else (r["box_visible"][2] - r["box_visible"][0]) * (r["box_visible"][3] - r["box_visible"][1])
                    r["visible_box_ratio"] = round(vb / ab, 3)
            fr["file"] = None if a.no_field_pngs else f"field_{i:05d}.png"
            if a.strict:
                fr["job_index"] = i
                if a.video:
                    fr["video_frame"] = len(frames_out)
            frames_out.append(fr)
            done.append(i)
            if a.profile and len(done) % 250 == 0:
                print(f"processed {len(done)}/{len(todo)}", flush=True)
            tw = time.perf_counter()
        if reuse:
            reuse.close()
    except BaseException:
        for e in broadcast_enc + frames_enc:
            e.abandon()
        raise
    te = time.perf_counter()
    for e in broadcast_enc + (frames_enc if a.strict else []):
        e.close()
        print("video", e.path, f"{e.path.stat().st_size / 1e6:.1f} MB")
    t_main["finish_encoders"] += time.perf_counter() - te
    truth["frames"] = frames_out
    if a.strict and a.video:
        truth["video"] = dict(field="frames.mp4",broadcast="broadcast.mp4" if views or single or a.reuse_broadcast else None,
                              frame_index="video_frame is zero based, job_index selects the raw passes",
                              field_pngs=not a.no_field_pngs)
        if a.ontario_video:
            truth["video"]["encoding"] = dict(codec="libx264", pix_fmt="yuv420p", matrix="bt709", range="tv",
                                              crf=ONTARIO_CRF, deblock=False)
    truth["render"] = dict(folder=a.render, degraded=a.degrade, background=a.background, timing=timing,
                           full_frame=dict(size=[BC.W, BC.H], views=[dict(name=v["name"], place=v["place"], size=v["size"]) for v in views],
                                           note="field view at the top left; truth pixels are the same in the full frame") if views or single else None)
    if corrected:
        truth["render"]["registration"] = dict(raster_px=raw_size, border_px=border,
                                                 horizontal_fit=True, mask_sampling="nearest")
    if a.compact_bars:
        truth["render"]["compact_bars"] = True
    if event or response:
        truth["render"]["response"] = response
    if views and event:
        truth["render"]["full_frame"]["views"] = views
    if marks:
        truth["render"]["bar_marks"] = marks
    if screen and truth["render"]["full_frame"]:
        truth["render"]["full_frame"].update(
            layout=screen["layout"], field_rows=[0, int(screen["size"][1])], window_y0=int(screen["window_y0"]),
            note=f"layout {screen['layout']}: the field picture fills rows 0-{int(screen['size'][1]) - 1}; truth pixels are "
                 f"in its 1920 x 540 window (field_<i>.png): add {int(screen['window_y0'])} to y for the full frame")
    if clock_rec is not None:
        truth["render"]["bar_clock"] = clock_rec
    (fd / "truth.json").write_text(json.dumps(truth))
    print(f"{len(frames_out)} frames -> {fd}" + (f"; field tags redrawn {tags_drawn} times ({len(tag_plan)} tags in view)" if tag_plan else ""))

    if a.strict:
        pass             # encoders have seen exactly the frames in this run
    elif a.video and frames_out:
        te = time.perf_counter()
        # the videos are of the field pictures in the folder, from the first one on, as far as they run unbroken: the
        # same as this run's frames unless older pictures are left there, or this run has a gap
        fnames = {n for n in os.listdir(fd) if fnmatch.fnmatchcase(n, "field_[0-9]*.png")}
        first = min(int(Path(n).stem.split("_")[1]) for n in fnames)     # a trial may not start at frame 0
        run = []
        while f"field_{first + len(run):05d}.png" in fnames:
            run.append(first + len(run))
        if frames_enc and run == done:
            for e in frames_enc:
                e.close()
                print("video", e.path, f"{e.path.stat().st_size / 1e6:.1f} MB")
        else:
            for e in frames_enc:
                e.abandon()
            print("the final folder's field pictures are not just this run's frames: making frames.mp4 from them")
            out = fd / "frames.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", fps_i, "-start_number", str(first), "-i",
                            str(fd / "field_%05d.png"), "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", str(out)],
                           check=True)
            print("video", out, f"{out.stat().st_size / 1e6:.1f} MB")
            if a.video_width:                                         # a smaller copy, e.g. 1280 for the 720p version of the field view
                small = fd / f"frames_{a.video_width}w.mp4"
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", fps_i, "-start_number", str(first), "-i",
                                str(fd / "field_%05d.png"), "-vf", f"scale={a.video_width}:-2:flags=area", "-c:v", "libx264",
                                "-crf", "20", "-pix_fmt", "yuv420p", str(small)], check=True)
                print("video", small, f"{small.stat().st_size / 1e6:.1f} MB")
        t_main["finish_encoders"] += time.perf_counter() - te
    elif frames_enc:
        for e in frames_enc:
            e.abandon()

    if a.profile:
        n = max(1, len(done))
        wall = time.perf_counter() - t_start
        print(f"profile: {n} frames, {wall:.1f} s wall, {wall / n:.3f} s a frame, {workers} worker(s)")
        print("  per-frame work, seconds a frame (summed over workers): " +
              ", ".join(f"{k} {v / n:.3f}" for k, v in sorted(stage.items(), key=lambda kv: -kv[1])))
        print("  main process, seconds a frame: " + ", ".join(f"{k} {v / n:.3f}" for k, v in t_main.items()) +
              "; encoder queues full: " + ", ".join(f"{e.path.name} {e.waited / n:.3f}" for e in broadcast_enc + frames_enc))


if __name__ == "__main__":
    main()
