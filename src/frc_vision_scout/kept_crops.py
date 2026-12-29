"""The bumper reader's crops, kept by the robot detector's pass over the video (experiment 106). Switch: FRC_KEEP_CROPS=1, off by default; needs
FRC_ONE_PASS=1.

Without it the reader goes through the video once more for its crops (identity_endview.detect_and_pose, identity.cut_crops) while the card waits. With
it the detector's pass (one_pass.py) does the same work on the same pictures and leaves work/<match>/identity/kept_crops.pkl:
  main view   a cut-out around every box the reader could ask for, MARGIN pixels larger. Which of them are read is decided later, from
              detections.csv, as always (identity.select_crops); the exact crop is then cut from the cut-out.
  end views   identity_endview.EndViews itself, with the detector that is already loaded: boxes, crops, cameras.
take() hands them over once and removes the file. Anything that does not fit (no file, another match period, video, layout, weights or setting, a box
without a cut-out) gives None, and the reader takes everything from the video as before.

The matcher (identity_match_model.one_match) reads the video too, for a picture of every tracked robot twice a second. Its boxes are the detector's own,
and it takes every picture through a JPEG, so Looks keeps that JPEG of every box on those frames (work/<match>/matcher/kept_looks.pkl, some 15 MB) and
take_looks() hands them over once, with the same rules."""
from __future__ import annotations

import os
import pickle
import time

import numpy as np

from . import config as cfg

ENV = "FRC_KEEP_CROPS"
VERSION = 1
MARGIN = 3      # pixels: detections.csv has the boxes rounded to 0.1


def enabled() -> bool:
    return os.environ.get(ENV, "").strip().lower() in ("1", "true", "yes", "on")


def path(m: str):
    return cfg.WORK_DIR / m / "identity" / "kept_crops.pkl"


def key(m: str, a: int, b: int, s: dict) -> dict:
    """Everything the pictures depend on."""
    from . import detect, identity_endview as EV, interlace, picture_times
    from .layout import match_spec
    from .video import video_frame_step

    v, w = cfg.video_path(m), detect.weights_for(m)
    return {"version": VERSION, "period": (int(a), int(b)), "step": int(s["step"]), "min_conf": float(s["min_conf"]), "min_box_w": float(s["min_box_w"]),
            "video": (v.name, v.stat().st_size), "frame_step": video_frame_step(m), **picture_times.mark(m), "layout": repr(match_spec(m)), "woven": repr(interlace.parts(m)),
            "weights": (w.name, w.stat().st_size), "end": (EV.STEP, EV.MIN_CONF, EV.POSE_FRAMES, os.environ.get("FRC_VIEWS_TAGS", ""))}


class Crops:
    """The part of one_pass.Taps."""

    name = "crops"

    def __init__(self, m: str, det, search=None):
        from . import detect, identity as I, identity_endview as EV
        from .layout import STANDARD, has_end_views, match_spec
        from .overlay import require_events

        path(m).unlink(missing_ok=True)
        ev, self.m, self.s = require_events(m), m, I.settings()
        self.a, self.b, self.ev, self.main = int(ev["match_start"]), int(ev["match_end"]), None, {}
        self.key, self.busy = key(m, self.a, self.b, self.s), 0.0
        if self.s["endview"] and has_end_views(m):
            geo = EV.geometry(m)
            w = detect.weights_for(m) if geo["side"] else detect.DEFAULT_WEIGHTS
            if not det.fast or det.settings["weights"] != str(w):
                raise RuntimeError("the end views need another detector")
            if match_spec(m) != STANDARD and not (geo["side"] or geo["open"]):
                raise RuntimeError("the end views are drawn otherwise in this pass")
            self.ev = EV.EndViews(m, self.a, self.b, det, search)

    def add(self, i, fr):
        if self.ev is not None and i in self.ev.needed:
            t = time.time()
            self.ev.add(i, fr)
            self.busy += time.time() - t

    def flushed(self, idx, frames, rows):
        t, at = time.time(), dict(zip(idx, frames))
        for r in rows:
            i = r["frame"]
            if not self.a <= i <= self.b or (i - self.a) % int(self.s["step"]) or r["conf"] < self.s["min_conf"] - 1e-3 \
                    or r["x1"] - r["x0"] < self.s["min_box_w"] - 1:
                continue
            w, h, fr = r["x1"] - r["x0"], r["y1"] - r["y0"], at[i]
            xa, ya = int(max(0, r["x0"] - .15 * w - MARGIN)), int(max(0, r["y0"] - .15 * h - MARGIN))
            xb, yb = int(r["x1"] + .15 * w + MARGIN) + 1, int(r["y1"] + .15 * h + MARGIN) + 1
            self.main.setdefault(int(i), []).append((xa, ya, fr[ya:yb, xa:xb].copy()))
        self.busy += time.time() - t

    def finish(self):
        t = time.time()
        doc = {"key": self.key, "main": self.main, "end": self.ev.finish() if self.ev is not None else None}
        p = path(self.m)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(f".tmp{os.getpid()}")
        try:
            with open(tmp, "wb") as f:
                pickle.dump(doc, f, protocol=5)
            os.replace(tmp, p)
        finally:
            tmp.unlink(missing_ok=True)
        self.busy += time.time() - t
        return f"ok: {sum(map(len, self.main.values()))} cut-outs, {len(doc['end'][1]) if doc['end'] else 0} end-view crops, " \
               f"{p.stat().st_size / 1e6:.0f} MB, {self.busy:.1f} s"

    def spent(self) -> dict:
        return {"network": {"end_views": self.ev.network_s} if self.ev is not None else {}}

    def drop(self):
        if self.ev is not None:
            self.ev.drop()


def take(m: str, d, s: dict, sel: dict, end: bool):
    """(main crops, end data as detect_and_pose gives it or None) for the rows d of select_crops, which get cx0 and cy0; None = take them from the
    video. The file is gone afterwards."""
    p = path(m)
    if not p.exists():
        return None
    t0 = time.time()
    try:
        with open(p, "rb") as f:
            doc = pickle.load(f)
        why = None if doc["key"] == key(m, sel["match_start"], sel["match_end"], s) else "made for other settings"
        if why is None and end and doc["end"] is None:
            why = "no end views in it"
        got = None if why else exact(doc["main"], d)
        if why is None and got is None:
            why = "a box without a cut-out"
    except Exception as e:  # noqa: BLE001 - the video has everything
        why = f"{type(e).__name__}: {e}"
    p.unlink(missing_ok=True)
    if why:
        print(f"[identify] kept crops not used ({why}); taken from the video", flush=True)
        return None
    crops, d["cx0"], d["cy0"] = got
    if not end:
        return crops, None
    df, ec, pose, tm = doc["end"]
    return crops, (df, ec, pose, {**tm, "kept": True, "decode_and_detect": round(time.time() - t0, 1)})


def exact(main: dict, d):
    """identity.cut_crops from the cut-outs: (crops, cx0, cy0), or None when one is missing."""
    W, H = cfg.FIELD_VIEW[2], cfg.FIELD_VIEW[3]
    crops, cx, cy = [], np.zeros(len(d), int), np.zeros(len(d), int)
    for j, (f, x0, y0, x1, y1) in enumerate(zip(d.frame, *(d[c].to_numpy(float) for c in ("x0", "y0", "x1", "y1")))):
        w, h = x1 - x0, y1 - y0
        xa, xb = int(max(0, x0 - .15 * w)), int(min(W, x1 + .15 * w))
        ya, yb = int(max(0, y0 - .15 * h)), int(min(H, y1 + .15 * h))
        c = next((c[ya - v:yb - v, xa - u:xb - u] for u, v, c in main.get(int(f), ())
                  if u <= xa and v <= ya and xb <= u + c.shape[1] and yb <= v + c.shape[0]), None)
        if c is None:
            return None
        crops.append(c.copy())
        cx[j], cy[j] = xa, ya
    return crops, cx, cy


# ------------------------------------------------------------------ the matcher's pictures
RATE = 2.0      # a second, as identity_match_model.one_match


def looks_path(m: str):
    return cfg.WORK_DIR / m / "matcher" / "kept_looks.pkl"


def looks_key(m: str, a: int, b: int, rate: float) -> dict:
    import cv2

    from . import detect, identity_match_model as MM, interlace, picture_times
    from .layout import match_spec
    from .video import video_frame_step

    v, w = cfg.video_path(m), detect.weights_for(m)
    return {"version": VERSION, "period": (int(a), int(b)), "step": int(round(MM.FPS / rate)), "cut": (MM.PX, MM.SIDE_K, MM.SIDE_MIN, MM.FW, MM.FH),
            "opencv": cv2.__version__, "video": (v.name, v.stat().st_size), "frame_step": video_frame_step(m), **picture_times.mark(m), "layout": repr(match_spec(m)),
            "woven": repr(interlace.parts(m)), "weights": (w.name, w.stat().st_size)}


class Looks:
    """The part of one_pass.Taps."""

    name = "looks"

    def __init__(self, m: str):
        from .one_pass import Behind
        from .overlay import require_events

        looks_path(m).unlink(missing_ok=True)
        ev, self.m = require_events(m), m
        self.a, self.b = int(ev["match_start"]), int(ev["match_end"])
        self.key = looks_key(m, self.a, self.b, RATE)
        self.work = Behind()

    def add(self, i, fr):
        pass

    def flushed(self, idx, frames, rows):
        from . import identity_match_model as MM
        from .detect import table

        d = table(rows)      # the boxes as detections.csv, and with it tracks.csv, has them
        d = d[d.frame.between(self.a, self.b) & ((d.frame - self.a) % self.key["step"] == 0)]
        if len(d):
            at = dict(zip(idx, frames))
            self.work.give(jpegs, [((int(f), *b), MM.cut_square(at[int(f)][:MM.FH], b)[0]) for f, *b in d[["frame", "x0", "y0", "x1", "y1"]].to_numpy(float).tolist()])

    def finish(self):
        doc = {"key": self.key, "jpeg": {k: v for got in self.work.results() for k, v in got.items()}}
        p = looks_path(self.m)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(f".tmp{os.getpid()}")
        try:
            with open(tmp, "wb") as f:
                pickle.dump(doc, f, protocol=5)
            os.replace(tmp, p)
        finally:
            tmp.unlink(missing_ok=True)
        return f"ok: {len(doc['jpeg'])} pictures, {p.stat().st_size / 1e6:.0f} MB"

    def spent(self) -> dict:
        return {"waited": self.work.waited}

    def drop(self):
        self.work.drop()


def jpegs(squares: list) -> dict:
    from . import identity_match_model as MM

    return {k: MM.encoded(MM.shrink(c)) for k, c in squares}


def take_looks(m: str, a: int, b: int, rate: float, rows: list[dict]):
    """The JPEG of every row (frame, box) of one_match, or None = take them from the video. The file is gone afterwards."""
    p = looks_path(m)
    if not p.exists():
        return None
    try:
        with open(p, "rb") as f:
            doc = pickle.load(f)
        why = None if doc["key"] == looks_key(m, a, b, rate) else "made for other settings"
        got = None if why else [doc["jpeg"].get((r["frame"], *map(float, r["box"]))) for r in rows]
        if got is not None and any(x is None for x in got):
            why = f"{sum(x is None for x in got)} of {len(got)} boxes without a picture"
    except Exception as e:  # noqa: BLE001 - the video has everything
        why = f"{type(e).__name__}: {e}"
    p.unlink(missing_ok=True)
    if why:
        print(f"[match] kept pictures not used ({why}); taken from the video", flush=True)
        return None
    return got
