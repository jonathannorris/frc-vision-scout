"""Alliance views as extra robot observations for tracking (OPT-IN: FRC_ALLIANCE_VIEWS=1; off = nothing changes).

On this branch (experiment 76) the views are used inside the tracker (track_views.py, on unless FRC_VIEWS_TRACKER=0), and the
view pass is its own GPU step, `python -m frc_vision_scout.views --match <m>[,<m>...]` (a second decode of the match,
about 13-19 s on the home PC's Radeon RX 9070 XT), run before the tracker; detect.run does not do it here and step 4
(recover, experiment 59) is not called. With FRC_VIEWS_TRACKER on, fit_view also checks that the lens model does not
fold inside the view (DIST_MODES, LENS_PRIOR) and observations keeps cut boxes (track_views.prepare).

Below the field camera, the broadcast shows two "alliance views": low cameras at a corner of each alliance wall, looking
at that alliance's hub (experiment 58). A robot the field camera cannot see (behind its own hub, behind a referee or
camera operator, below the Championship's stone strip) is often in plain view there. This module turns those views into
field positions that the tracker can use for robots it is coasting.

Layouts (layout_views): the standard Ontario split layout (red view left, blue view right, under the score bar) and the
2026 Championship composite "cmp2026" (blue view left, red view right, under a stone strip and the division banner).
The split layout with its large bar along the top (Durham's qm52-qm56 and playoffs, layout.open_end_views) has the same two
views with nothing drawn over them: it is "split" too, without masks, and shares cameras with the event's other matches.
Any other layout has no views: nothing is guessed. The view names are only labels; a detection keeps the alliance the
detector gives it.

1. Detection (detect.run, in its own decode, no second pass over the video): every VIEW_STEP-th analysis frame the
   rows holding both views (graphics blacked out, padded to a multiple of 32 rows) go through the same detector. Rows
   with conf >= STORE_CONF -> data/out/<match>/view_detections.csv (frame, view, x0, y0, x1, y1, alliance, conf, bx,
   by; canonical-frame pixels, as detections.csv). The same pass keeps each view's picture on TAG_FRAMES frames spread
   over the match for step 2.
2. Camera fit per view (fit_view): AprilTags on those frames (field_landmarks.detect_tags, scales 2 and 3), tag
   corners from field_geometry, cv2.calibrateCamera (one pose, focal free, k1/k2 free, square pixels); principal point
   at the view centre, or free when that more than halves the rms (the Championship views are crops). Usable only with
   >= 3 tags, rms < 6 px and a sane camera: within 3 m of the field outline, 0.2-3 m up, focal 300-2000 px (experiment
   58: one Ontario fit put the camera ~75 m away at rms 3 px). Since experiment 92 view_tags.place wraps this: more
   tags from a darkened copy, the other events' lens, tags placed by location (FRC_VIEWS_TAGS=normal: this fit alone). -> data/out/<match>/view_cameras.json. A view without a
   usable fit gives no observations.
3. Observations (observations): conf >= MIN_CONF; boxes touching a view edge or with the bumper point on a graphic are
   dropped (cut-off robots: the bumper point is unreliable); bumper point ray -> plane z = 0.10 m; moved by the
   tracker's position offset away from the VIEW camera; kept within MAX_RANGE_M of the view camera and inside the
   field limits. Measurement covariance: pixel noise through the view camera plus FLOOR_SD per axis.
4. Recovery (recover, called by track.run between smoothing passes): an observation within CLAIM_M of a robot that has
   a field detection in that frame is that robot (not used). Otherwise it is used for a robot only when exactly one
   robot of its alliance is within RECOVER_M of it and that robot has no field detection in that frame. Several
   observations for one robot in one frame: the nearest is used. Nothing else is ever moved by a view.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from . import timing as TM
from .config import write_atomic

ENV = "FRC_ALLIANCE_VIEWS"
VIEW_STEP = 3            # analysis frames between view detections (10 per second at 30 fps)
STORE_CONF = 0.10        # view_detections.csv keeps rows at least this confident
TAG_FRAMES = 24          # frames for the camera fit
MIN_CONF = 0.30          # observations: detector confidence
EDGE_PX = 4              # boxes this close to a view edge are cut off: dropped
MAX_RANGE_M = 12.0       # observations farther from the view camera than this are dropped
FLOOR_SD = 0.30          # m per axis added to the propagated pixel noise (fit and key-point error)
PX_SIGMA0, PX_SIGMA_W = 5.0, 0.06   # as track.py
CLAIM_M = 1.0            # within this of a field-detected robot: that robot, not used
RECOVER_M = 2.0          # used only when exactly one robot of the alliance is this close, and it is coasting
PASSES = 2               # recover, re-smooth, recover again
DETECTIONS_FILE, CAMERAS_FILE, POSITIONS_FILE = "view_detections.csv", "view_cameras.json", "view_positions.csv"
COLUMNS = ["frame", "view", "x0", "y0", "x1", "y1", "alliance", "conf", "bx", "by"]

# x0, y0, x1, y1 in canonical-frame pixels (video.iter_frames). band = rows fed to the detector (padded to `pad`).
# masks = graphics drawn over the views in canonical frames.
_SPLIT = dict(views={"red": (0, 540, 956, 1080), "blue": (964, 540, 1920, 1080)}, band=(540, 1080), pad=544,
              masks=[(450, 905, 1470, 1080), (20, 960, 240, 1022), (1680, 960, 1900, 1022),
                     (290, 955, 362, 1022), (1558, 955, 1632, 1022)])


PRE_FRAMES = 300   # owner's rule (18 Dec): evidence from the match plus about 10 s before autonomous, nothing after


def window(a: int, b: int) -> tuple[int, int]:
    """Frames the views are detected in: [match_start - PRE_FRAMES, match_end] (the final buzzer)."""
    return max(0, a - PRE_FRAMES), b


def enabled() -> bool:
    """FRC_ALLIANCE_VIEWS: 1/on/true/yes = on; unset, empty or 0/off/false/no = off (the default)."""
    v = os.environ.get(ENV, "").strip().lower()
    if v in ("", "0", "off", "false", "no"):
        return False
    if v in ("1", "on", "true", "yes"):
        return True
    raise ValueError(f"{ENV}={v!r}: use 1/on or 0/off")


def layout_views(spec) -> dict | None:
    """The views of a broadcast layout (layout.Spec): {"name", "views", "band", "pad", "masks"}, or None when the
    layout has none or is not one of the known ones."""
    from .layout import STANDARD, open_end_views, over_views

    if replace(spec, later=None) == STANDARD:      # what changes later is put back or blacked in the frames (layout.as_before)
        return {"name": "split", **_SPLIT}
    if open_end_views(spec):      # nothing is drawn over the views
        return {"name": "split", **_SPLIT, "masks": over_views(spec)}
    from . import side_views as SV
    from .layout import SIDE_VIEW_BANNER

    at = SV.place_of(spec)
    if at is None or not SV.enabled():   # FRC_SIDE_VIEWS=off
        return None
    return {"name": "cmp2026", "views": dict(at.rects), "band": at.band, "pad": 384,
            "masks": [SIDE_VIEW_BANNER] if at.name_box else [], "side_views": True, "place": at}


def match_views(match_id: str) -> dict | None:
    """layout_views of the match's layout. With side_views.py's cameras (cmp2026) a view that moved during the match has
    a camera per steady stretch, "blue", "blue2" ...: those names are listed too, with the view's rectangle."""
    from .layout import match_spec

    spec = match_spec(match_id)
    lay = layout_views(spec)
    if lay is not None and lay.get("side_views"):
        from . import side_views as SV

        doc = load_cameras(match_id) or {}
        names = doc.get("cameras") or {}
        if doc.get("banner"):
            lay["masks"] = [tuple(doc["banner"])]
        at = SV.place_of(spec)
        lay["views"].update({n: SV.rect(n, at) for n in names if n not in lay["views"] and SV.base(n) in at.rects})
    return lay


# ------------------------------------------------------------------------------------------------ detection (detect.run)
class ViewPass:
    """Fed every decoded canonical frame by detect.run; detects robots in the views every VIEW_STEP-th frame with the
    detector detect.run uses, and keeps the views' pictures on TAG_FRAMES frames for the camera fit."""

    def __init__(self, det, lay: dict, frames: tuple[int, int], tag_frames: tuple[int, int], batch: int, search=None):
        """frames: analysis frames [f0, f1] to detect in; tag_frames: [a, b] over which the TAG_FRAMES pictures for the
        camera fit are spread (the match period when known). search: the pass's view_tags.Search, else one of its own."""
        from .view_tags import Search

        self.det, self.lay, self.batch = det, lay, batch
        self.half = half_enabled(lay["name"])
        self.f0, self.f1 = frames
        self.tag_at = set(np.linspace(tag_frames[0], tag_frames[1], TAG_FRAMES).astype(int).tolist())
        self.tags = None
        if lay.get("side_views"):   # cmp2026 (side_views.py): the tags all through the match, a camera per steady stretch
            from . import config as cfg, side_views as SV

            self.tag_at, self.tags = set(SV.tag_frames(self.f0, self.f1, cfg.FPS)), SV.TagReader(lay["place"])
        self.tag_pics, self.search = {v: [] for v in lay["views"]}, search if search is not None else Search()
        self.rows: list = []
        self.buf_i, self.buf_f = [], []
        self.frames_read = 0
        self.spent = {"views": 0.0, "views_half": 0.0}      # seconds in the network, for one_pass.Taps.spent

    def drop(self) -> None:
        if self.tags is not None:
            self.tags.pool.shutdown(wait=True, cancel_futures=True)      # one_pass.Behind.drop

    def _band(self, fr: np.ndarray) -> np.ndarray:
        b0, b1 = self.lay["band"]
        rows, pad = fr[b0:b1], self.lay["pad"]
        band = np.empty((max(pad, len(rows)),) + rows.shape[1:], rows.dtype)
        band[:len(rows)], band[len(rows):] = rows, 0
        for mx0, my0, mx1, my1 in () if self.tags is not None else self.lay["masks"]:
            a, b = max(0, my0 - b0), max(0, min(b1, my1) - b0)
            if a < b:
                band[a:b, mx0:mx1] = 0
        return band

    def add(self, i: int, fr: np.ndarray) -> None:
        if i in self.tag_at:
            self._keep(fr, i)
        if i < self.f0 or i > self.f1 or (i - self.f0) % VIEW_STEP:
            return
        self.frames_read += 1
        self.buf_i.append(i)
        self.buf_f.append(self._band(fr))
        if len(self.buf_f) == self.batch:
            self.flush()

    def _keep(self, fr, i):
        if self.tags is not None:
            self.tags.add(i, fr)
            return
        for v, rect in self.lay["views"].items():
            self.tag_pics[v].append(self.search.add(i, rect, fr))

    def flush(self) -> None:
        if not self.buf_f:
            return
        b0 = self.lay["band"][0]
        t0 = time.perf_counter()
        full = self.det.detect_crops(self.buf_f, b0)
        t1 = time.perf_counter()
        half = detect_half(self.det, self.buf_f, b0) if self.half else [[]] * len(full)
        self.spent["views"] += t1 - t0
        self.spent["views_half"] += time.perf_counter() - t1
        for i, ds, hs in zip(self.buf_i, full, half):
            for d in ds + [{**h, "half": 1} for h in new_boxes(ds, hs)]:
                if d["conf"] < STORE_CONF:
                    continue
                v = view_of(self.lay, d["bx"])
                if v is not None:
                    self.rows.append(dict(frame=i, view=v, **d))
        self.buf_i.clear()
        self.buf_f.clear()

    def finish(self, od: Path) -> dict:
        """Write view_detections.csv and view_cameras.json into od; returns a short summary."""
        from .view_tags import place

        self.flush()
        df = pd.DataFrame(self.rows, columns=COLUMNS + (["half"] if self.half else []))
        if self.half:   # 1: found only at half size
            df["half"] = df["half"].fillna(0).astype(int)
        for c in ("x0", "y0", "x1", "y1", "bx", "by"):
            df[c] = df[c].round(1)
        df["conf"] = df["conf"].round(4)
        if self.tags is not None:
            return self._finish_side_views(df, od)
        df.to_csv(od / DETECTIONS_FILE, index=False)
        cams = {}
        for v, (x0, y0, x1, y1) in self.lay["views"].items():
            size = (x1 - x0, y1 - y0)
            cams[v], _ = place(self.tag_pics[v], od.name, lambda t: fit_view(t, size, layout=self.lay["name"]),
                               self.lay["name"], size)
        doc = {"_doc": "views.py: camera fit of each alliance view (view pixels: x - view x0, y - view y0)",
               "layout": self.lay["name"], "views": self.lay["views"], "tag_frames": sorted(self.tag_at),
               "cameras": cams}
        write_atomic(od / CAMERAS_FILE, json.dumps(doc, indent=1))
        return {"layout": self.lay["name"], "view_detections": int(len(df)), "frames": self.frames_read,
                "fits_ok": {v: bool(c.get("ok")) for v, c in cams.items()}}

    def _finish_side_views(self, df: pd.DataFrame, od: Path) -> dict:
        """finish for cmp2026: a camera per steady stretch, and only boxes that can be robots, under their camera's name."""
        from . import side_views as SV

        cams, banner = self.tags.cameras(), self.tags.banner()
        keep, name = SV.sift(df, cams)
        out = df.assign(view=name)[keep]
        out.to_csv(od / DETECTIONS_FILE, index=False)
        doc = {"_doc": "side_views.py: a camera for every stretch of the match (f0..f1) in which a side view stands still "
                       "(view pixels: x - view x0, y - view y0)",
               "layout": self.lay["name"], "views": self.lay["views"], "tag_frames": sorted(self.tag_at),
               "boxes_found": int(len(df)), "boxes_placed": int((name != "").sum()), "boxes_kept": int(keep.sum()),
               "banner": list(banner) if banner else None, "cameras": cams}
        write_atomic(od / CAMERAS_FILE, json.dumps(doc, indent=1))
        return {"layout": self.lay["name"], "view_detections": int(len(out)), "of_boxes": int(len(df)),
                "frames": self.frames_read, "fits_ok": {v: bool(c.get("ok")) for v, c in cams.items()}}


HALF_ENV = "FRC_VIEWS_HALF"   # experiment 100
HALF_IOU = 0.4                # a half-size box that overlaps a full-size one by more is the same robot


def half_enabled(layout: str) -> bool:
    """FRC_VIEWS_HALF: the views looked at a second time at half size. The detector learnt robots 60-150 px wide; one
    close to an alliance camera is 200-400 px wide there and was found in 17 % of the looks at full size, 45 % at half
    size (simulated matches with exact truth). Unset = as FRC_VIEWS_JOINT; 0/off, 1/on override."""
    from .track_joint import LAYOUTS, enabled
    from .track_views import _flag

    return enabled() and layout in LAYOUTS if os.environ.get(HALF_ENV, "").strip() == "" else _flag(HALF_ENV)


def detect_half(det, bands: list, y0: int) -> list[list[dict]]:
    """Detections on the bands at half size, in full-size frame pixels (as detect.detect_crops)."""
    import cv2

    small = [cv2.resize(b, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA) for b in bands]
    h, w = small[0].shape[:2]
    small = [cv2.copyMakeBorder(x, 0, -h % 32, 0, -w % 32, cv2.BORDER_CONSTANT) for x in small]
    if getattr(det, "fast", False):
        res = [(a[:, :4], a[:, 4], a[:, 5].astype(int), a[:, 6:8]) for a in det._detect_batch_fast(small)]
    else:
        res = []
        for r in det.model.predict(small, imgsz=small[0].shape[1], conf=det.conf, iou=det.iou, device=det.device,
                                   verbose=False):
            n = 0 if r.boxes is None else len(r.boxes)
            res.append((r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy(), r.boxes.cls.cpu().numpy().astype(int),
                        r.keypoints.xy.cpu().numpy()[:, 0] if r.keypoints is not None else None) if n else
                       (np.zeros((0, 4)), np.zeros(0), np.zeros(0, int), None))
    return [det._to_dicts(b * 2, c, k, None if kp is None else kp * 2, y0) for b, c, k, kp in res]


def new_boxes(full: list[dict], half: list[dict]) -> list[dict]:
    """The half-size boxes that are no robot already boxed at full size with at least the storing confidence."""
    out = []
    F = np.array([[d["x0"], d["y0"], d["x1"], d["y1"]] for d in full if d["conf"] >= MIN_CONF]).reshape(-1, 4)
    for d in half:
        if d["conf"] < MIN_CONF:
            continue
        if len(F):
            iw = np.minimum(F[:, 2], d["x1"]) - np.maximum(F[:, 0], d["x0"])
            ih = np.minimum(F[:, 3], d["y1"]) - np.maximum(F[:, 1], d["y0"])
            it = np.clip(iw, 0, None) * np.clip(ih, 0, None)
            a = (d["x1"] - d["x0"]) * (d["y1"] - d["y0"])
            A = (F[:, 2] - F[:, 0]) * (F[:, 3] - F[:, 1])
            if (it / (a + A - it) > HALF_IOU).any() or (it > 0.7 * np.minimum(a, A)).any():
                continue
        out.append(d)
    return out


def view_of(lay: dict, x: float) -> str | None:
    for v, (x0, _, x1, _) in lay["views"].items():
        if x0 <= x < x1:
            return v
    return None


# ------------------------------------------------------------------------------------------------ camera fit
DIST_MODES = ("k1k2", "prior", "k1", "none")   # experiment 76: tried in this order until the lens does not fold in the view
SLOPE_MIN = 0.3                       # d r_distorted / d r below this inside the view = the fit folds there
# Lens of the alliance-view cameras by layout (k1, k2), for fits whose own distortion folds: the median of the 10
# non-folding fits on experiment 76's 14 Ontario championship matches (k1 -0.38 to -0.29, k2 0.06 to 0.11, 19 Dec).
LENS_PRIOR = {"split": (-0.364, 0.094)}


def distortion_ok(K, dist, size: tuple[int, int]) -> bool:
    """True when the radial model r_d = r (1 + k1 r^2 + k2 r^4) keeps a slope >= SLOPE_MIN out to the view's corners.
    A fit from tags near the middle can bend back near the edges (seen 19 Dec on several Ontario fits: k2 -0.6 to
    -2.7), where robots close to the camera are; points there would project metres off."""
    K = np.asarray(K, float)
    k1, k2 = float(dist[0]), float(dist[1])
    w, h = size
    cs = np.array([[0, 0], [w, 0], [0, h], [w, h]], float)
    rd_max = float(np.max(np.hypot((cs[:, 0] - K[0, 2]) / K[0, 0], (cs[:, 1] - K[1, 2]) / K[1, 1])))
    r = np.linspace(0, 4, 4001)
    rd = r * (1 + k1 * r ** 2 + k2 * r ** 4)
    slope = 1 + 3 * k1 * r ** 2 + 5 * k2 * r ** 4
    bad = np.nonzero(slope < SLOPE_MIN)[0]
    if not len(bad):
        return True
    return bool(rd[: bad[0] + 1].max() >= rd_max)


def _calibrate(tags: dict, size: tuple[int, int], free_pp: bool, dist_mode: str = "k1k2",
               prior: tuple[float, float] | None = None) -> dict:
    import cv2

    from . import field_geometry as G

    obj, img, used = [], [], []
    for tid, t in sorted(tags.items()):
        tid = int(tid)
        if tid not in G.TAGS or t["n_detections"] < 3:
            continue
        c3 = G.tag_corners(tid)
        for k in ("tl", "tr", "br", "bl"):
            obj.append(c3[k])
            img.append(t[k])
        used.append(tid)
    if len(used) < 3:
        return {"ok": False, "why": f"{len(used)} tags", "tags": used}
    obj, img = np.array(obj, np.float32), np.array(img, np.float32)
    flags = cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_ASPECT_RATIO | cv2.CALIB_ZERO_TANGENT_DIST | cv2.CALIB_FIX_K3
    if dist_mode in ("k1", "none", "prior"):
        flags |= cv2.CALIB_FIX_K2
    if dist_mode in ("none", "prior"):
        flags |= cv2.CALIB_FIX_K1
    d0 = np.zeros(5)
    if dist_mode == "prior":
        d0[:2] = prior
    if not free_pp:
        flags |= cv2.CALIB_FIX_PRINCIPAL_POINT
    w, h = size
    pps = [(w / 2, h / 2)] if not free_pp else [(w / 2, h / 2), (w / 2, 0.0), (w / 2, -h / 2), (w / 2, h)]
    best = None
    for f0 in (350, 500, 700, 950, 1300, 1800):
        for cx, cy in pps:
            K = np.array([[f0, 0, cx], [0, f0, cy], [0, 0, 1]], np.float64)
            try:
                rms, K2, dist, rv, tv = cv2.calibrateCamera([obj], [img], size, K, d0.copy(), flags=flags)
            except cv2.error:
                continue
            if np.isfinite(rms) and (best is None or rms < best[0]):
                best = (rms, K2, dist, rv[0], tv[0])
    if best is None:
        return {"ok": False, "why": "calibrateCamera failed", "tags": used}
    rms, K, dist, rv, tv = best
    R, _ = cv2.Rodrigues(rv)
    cam = (-R.T @ tv).ravel()
    why = sanity(cam, float(K[0, 0]), float(rms))
    return {"ok": why is None, **({"why": why} if why else {}), "rms_px": round(float(rms), 2), "K": K.tolist(),
            "dist": dist.ravel().tolist(), "rvec": rv.ravel().tolist(), "tvec": tv.ravel().tolist(),
            "camera_xyz_m": cam.round(2).tolist(), "focal_px": round(float(K[0, 0]), 1),
            "pp": [round(float(K[0, 2]), 1), round(float(K[1, 2]), 1)], "tags": used, "n_points": int(len(obj)),
            "free_pp": free_pp, "dist_mode": dist_mode, "dist_ok": distortion_ok(K, dist.ravel(), size)}


def sanity(cam, focal: float, rms: float) -> str | None:
    """None when a view camera fit is usable, else the reason."""
    from . import field_geometry as G

    if not rms < 6:
        return f"rms {rms:.2f} px >= 6"
    if not (-3 < cam[0] < G.FIELD_LENGTH + 3 and -3 < cam[1] < G.FIELD_WIDTH + 3):
        return "camera more than 3 m outside the field outline"
    if not 0.2 < cam[2] < 3:
        return f"camera height {cam[2]:.2f} m outside 0.2-3 m"
    if not 300 < focal < 2000:
        return f"focal {focal:.0f} px outside 300-2000"
    return None


def fit_view(tags: dict, size: tuple[int, int], fold_check: bool | None = None, layout: str | None = None) -> dict:
    """Fixed principal point, unless the free one is usable, more than halves the rms and stays near the view.
    fold_check (default: on when FRC_VIEWS_TRACKER is on): a usable fit whose lens model folds inside the view
    (distortion_ok) is refitted with the layout's lens (LENS_PRIOR, if known), then k2 fixed at 0, then with no
    distortion; the first that does not fold is kept and the refused ones are listed under "refits"."""
    if fold_check is None:
        from .track_views import enabled as _tv_enabled
        fold_check = _tv_enabled()
    refits = []
    prior = LENS_PRIOR.get(layout or "")
    modes = [m for m in DIST_MODES if m != "prior" or prior is not None] if fold_check else DIST_MODES[:1]
    for mode in modes:
        fx = _calibrate(tags, size, False, mode, prior)
        ff = _calibrate(tags, size, True, mode, prior)
        keep = fx
        if ff.get("ok") and (not fx.get("ok") or ff["rms_px"] < 0.5 * fx["rms_px"]) and \
                abs(ff["pp"][0] - size[0] / 2) < size[0] and abs(ff["pp"][1] - size[1] / 2) < size[0]:
            keep = ff
        if not fold_check or not keep.get("ok") or keep.get("dist_ok"):
            break
        refits.append({"dist_mode": mode, "rms_px": keep.get("rms_px"), "dist": keep.get("dist", [])[:2]})
    if refits:
        keep["refits"] = refits
    return keep


def load_cameras(match_id: str) -> dict | None:
    from .config import out_dir

    p = out_dir(match_id) / CAMERAS_FILE
    return json.loads(p.read_text()) if p.exists() else None


STATIC_CELL = 8      # experiment 76: px cells of box centres for the static-spot test (with the 8 neighbours)
STATIC_SHARE = 0.10  # a spot with view detections on more than this share of the view frames ...
STATIC_SPAN = 0.5    # ... spread over more than this share of the match may be a fixed object (track_views decides)


def static_spots(d: pd.DataFrame, f_lo: int, f_hi: int) -> np.ndarray:
    """Experiment 76: per view detection, the id of the fixed spot it sits on (-1: none). A spot is a cell of a view
    (with its 8 neighbours, 24 px) holding a detection on more than STATIC_SHARE of the view frames, over more than
    STATIC_SPAN of the match: a fixed object (2026oncmp1: something at the blue view's bottom right, conf about 0.33,
    on half the frames of several matches, put a blue robot at the near-right corner for 10 s) or a robot that keeps
    coming back to one place (shooting against its hub); track_views.prepare drops a spot only when the field camera
    almost never explains it. Counted on all stored rows (a fixed object flickers around the confidence cut)."""
    ids = np.full(len(d), -1, int)
    if not len(d):
        return ids
    n = max(1, (f_hi - f_lo) // VIEW_STEP + 1)
    cu = (d.bx.to_numpy() // STATIC_CELL).astype(int)
    cv_ = (d.by.to_numpy() // STATIC_CELL).astype(int)
    vw = d.view.to_numpy()
    fr = d.frame.to_numpy()
    frames: dict = {}
    for k in range(len(d)):
        frames.setdefault((vw[k], cu[k], cv_[k]), set()).add(int(fr[k]))
    hot = []
    for (v, a, b) in sorted(frames, key=lambda c: -len(frames[c])):
        u = set().union(*(frames.get((v, a + i, b + j), set()) for i in (-1, 0, 1) for j in (-1, 0, 1)))
        if len(u) > STATIC_SHARE * n and max(u) - min(u) > STATIC_SPAN * (f_hi - f_lo):
            hot.append((v, a, b))
    cell_id: dict = {}
    for i, (v, a, b) in enumerate(hot):   # the busiest spot first keeps its neighbourhood
        for x in (-1, 0, 1):
            for y in (-1, 0, 1):
                cell_id.setdefault((v, a + x, b + y), i)
    for k in range(len(d)):
        ids[k] = cell_id.get((vw[k], cu[k], cv_[k]), -1)
    return ids


POOL_ENV = "FRC_VIEWS_CAMERA_POOL"   # experiment 76: folder of <match>/view_cameras.json to borrow from (default out dir)


def _moves(layout: str) -> bool:
    """cmp2026's side cameras are moved between matches and during them (side_views.py): no match borrows a camera."""
    from . import side_views as SV

    return layout == SV.LAYOUT and SV.enabled()


def _turned(match_id: str) -> bool:
    """The event's alliance cameras are turned between matches (match.json "view_places", view_tags.py): another match's camera looks elsewhere, so none is borrowed."""
    from .view_tags import view_places

    return bool(view_places(match_id))


def event_camera_pool(match_id: str, layout: str) -> dict:
    """Experiment 76 part 3: per view, every usable fit (ok, passed the lens fold check) of the other matches of the
    same event and layout, as (match, fit), sorted by match id. Read from FRC_VIEWS_CAMERA_POOL, else the out folder."""
    from .config import OUT_DIR

    root = Path(os.environ.get(POOL_ENV) or OUT_DIR)
    ek = match_id.split("_", 1)[0]
    fits: dict = {}
    if _moves(layout) or _turned(match_id):
        return fits
    for p in sorted(root.glob(f"{ek}_*/{CAMERAS_FILE}")):
        m = p.parent.name
        if m == match_id:
            continue
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if d.get("layout") != layout:
            continue
        for v, c in (d.get("cameras") or {}).items():
            if c.get("ok") and c.get("dist_ok", False) and c.get("camera_xyz_m"):
                fits.setdefault(v, []).append((m, c))
    return fits


def event_cameras(match_id: str, layout: str, log: dict | None = None) -> dict:
    """Experiment 76: per view, a usable camera fit from the other matches of the same event and layout (the view
    cameras stay put during an event: the 42 fits of 2026oncmp1/oncmp2 agree within about 0.3 m), for a match whose own
    fit failed (2 tags found, often in 2026oncmp1). The fit closest to the median camera place (a medoid; ties by match
    id), only fits that passed the lens fold check. Read from FRC_VIEWS_CAMERA_POOL, else the out folder."""
    from .config import OUT_DIR

    root = Path(os.environ.get(POOL_ENV) or OUT_DIR)
    ek = match_id.split("_", 1)[0]
    fits: dict = {}
    if _moves(layout) or _turned(match_id):
        return {}
    for p in sorted(root.glob(f"{ek}_*/{CAMERAS_FILE}")):
        m = p.parent.name
        if m == match_id:
            continue
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if d.get("layout") != layout:
            continue
        for v, c in (d.get("cameras") or {}).items():
            if c.get("ok") and c.get("dist_ok", False) and c.get("camera_xyz_m"):
                fits.setdefault(v, []).append((m, c))
    out = {}
    for v, lst in fits.items():
        xyz = np.array([c["camera_xyz_m"] for _, c in lst], float)
        med = np.median(xyz, axis=0)
        k = min(range(len(lst)), key=lambda i: (float(np.linalg.norm(xyz[i] - med)), lst[i][0]))
        out[v] = {**lst[k][1], "borrowed_from": lst[k][0], "borrow_pool": len(lst)}
    return out


# ------------------------------------------------------------------------------------------------ observations
def camera_xy(po: dict) -> np.ndarray:
    import cv2

    R, _ = cv2.Rodrigues(np.array(po["rvec"], float))
    return (-R.T @ np.array(po["tvec"], float).reshape(3))[:2]


def to_field(po: dict, uv: np.ndarray, z: float) -> np.ndarray:
    """View pixels (N, 2) -> field (N, 2) on the plane at height z; NaN where the ray does not reach it in front."""
    import cv2

    uv = np.asarray(uv, np.float64).reshape(-1, 2)
    K, dist = np.array(po["K"], float), np.array(po["dist"], float)
    n = cv2.undistortPoints(uv.reshape(-1, 1, 2), K, dist).reshape(-1, 2)
    R, _ = cv2.Rodrigues(np.array(po["rvec"], float))
    C = (-R.T @ np.array(po["tvec"], float).reshape(3, 1)).ravel()
    d = (R.T @ np.c_[n, np.ones(len(n))].T).T
    with np.errstate(divide="ignore", invalid="ignore"):
        s = (z - C[2]) / d[:, 2]
    xy = C[:2] + s[:, None] * d[:, :2]
    xy[~(s > 0)] = np.nan
    return xy


BOTTOM_RMIN_M = 1.0   # experiment 76: nearest a robot can be to a view camera (cameras stand outside the field)


LAST_CAMS: dict = {}   # the camera fits observations() last used, by view (own or borrowed; for track_views.seen_twice)


def observations(match_id: str, f_lo: int, f_hi: int, offset_m: float, log: dict, z: float = 0.10,
                 cut_sd: float | None = None, bottom_ray: bool = False, borrow: bool = False,
                 borrowed: dict | None = None, cams: dict | None = None) -> pd.DataFrame | None:
    """Usable view observations in field metres (frame, view, alliance, conf, fx, fy, cxx, cxy, cyy, x0..y1, w), or None
    when the match has no views, no view detections or no usable camera fit. Counts go into log.
    cut_sd (experiment 76): None = boxes touching a view edge are dropped (as before); a number = boxes cut by a SIDE
    edge are kept, marked cut = True, with the floor across the camera's ray raised from FLOOR_SD to cut_sd (their
    bumper point is off the robot's centre sideways). Boxes whose bottom is on the view's bottom edge or on the top of a
    graphic are dropped in that mode: the ground point is hidden, and with a camera this low a few pixels of bottom
    move the point by metres along the ray (19 Dec, 2026oncmp2_qm96: 610 cut by the score bar projected 1.7 m off).
    bottom_ray (with cut_sd): such bottom-cut boxes are kept instead as a bearing: the hidden ground point is nearer the
    camera than the projected bumper point (an upper bound on range), so the observation is put at the middle of the
    ray segment from BOTTOM_RMIN_M to that point, with the segment's spread (uniform: length^2 / 12) along the ray and
    the usual pixel spread across it; marked cut_bottom = True.
    Boxes whose bumper point lies on a graphic are dropped either way.
    borrow (experiment 76): a view without a usable fit of its own uses event_cameras' fit for that view;
    borrowed (part 3): {view: fit} chosen by the caller (track_views.pick_borrowed) instead of event_cameras' medoid;
    a view without a fit of its own and not in borrowed then gives nothing.
    cams (experiment 92): the view_cameras.json document to use, already settled (track_views.settled_cameras)."""
    from .config import out_dir
    from .track import X_MAX, X_MIN, Y_MAX, Y_MIN, shift_from_camera

    lay = match_views(match_id)
    if lay is None:
        log["skipped"] = "layout without alliance views"
        return None
    p = out_dir(match_id) / DETECTIONS_FILE
    cams = json.loads(json.dumps(cams)) if cams is not None else load_cameras(match_id)
    if not p.exists() or cams is None:
        log["skipped"] = f"{DETECTIONS_FILE} / {CAMERAS_FILE} missing: run python -m frc_vision_scout.views --match {match_id} before the tracker"
        return None
    log["fits"] = {v: (c.get("ok"), c.get("rms_px"), c.get("camera_xyz_m"), c.get("why")) for v, c in cams["cameras"].items()}
    if borrow and not all((cams["cameras"].get(v) or {}).get("ok") for v in lay["views"]):
        ev = event_cameras(match_id, lay["name"]) if borrowed is None else borrowed
        for v in lay["views"]:
            if not (cams["cameras"].get(v) or {}).get("ok") and v in ev:
                cams["cameras"][v] = ev[v]
                log.setdefault("borrowed", {})[v] = [ev[v]["borrowed_from"], ev[v]["borrow_pool"]]
    global LAST_CAMS
    LAST_CAMS = {v: c for v, c in cams["cameras"].items() if v in lay["views"] and (c or {}).get("ok")}
    d = pd.read_csv(p)
    d = d[(d.frame >= f_lo) & (d.frame <= f_hi)]
    log["view_detections"] = int(len(d))
    if cut_sd is not None:   # experiment 76 (tracker mode): fixed spots marked (track_views.prepare decides)
        d = d.reset_index(drop=True)
        d["spot"] = static_spots(d, f_lo, f_hi)
        d["spot_conf"] = d.groupby("spot").conf.transform("median").where(d.spot >= 0)   # over all stored rows
        log["static_spot_rows"] = int((d.spot >= 0).sum())
    d = d[d.conf >= MIN_CONF].copy()
    log["conf>=min"] = int(len(d))
    keep = np.zeros(len(d), bool)
    inside = np.zeros(len(d), bool)
    bottom = np.zeros(len(d), bool)   # bottom edge on the view's bottom or on a graphic's top: ground point unseen
    for v, (x0, y0, x1, y1) in lay["views"].items():
        inside |= ((d.view == v) & (d.x0 > x0 + EDGE_PX) & (d.x1 < x1 - EDGE_PX) & (d.y1 < y1 - EDGE_PX)).to_numpy()
        bottom |= ((d.view == v) & (d.y1 >= y1 - EDGE_PX)).to_numpy()
        keep |= (d.view == v).to_numpy()
    for mx0, my0, mx1, my1 in lay["masks"]:
        bottom |= ((d.y1 >= my0 - EDGE_PX) & (d.y1 <= my1 + EDGE_PX) & (d.y0 < my0) & (d.x1 > mx0) & (d.x0 < mx1)).to_numpy()      # seen again below it: not cut
    if cut_sd is None:
        keep &= inside
    elif not bottom_ray:   # experiment 76: robots cut at the side are kept, robots cut at the bottom are not
        log["bottom_cut_dropped"] = int((keep & bottom).sum())
        keep &= ~bottom
    for mx0, my0, mx1, my1 in lay["masks"]:
        keep &= ~((d.bx >= mx0) & (d.bx < mx1) & (d.by >= my0) & (d.by < my1)).to_numpy()
    d = d.assign(cut=~inside, cut_bottom=bottom & (cut_sd is not None) & bottom_ray)[keep].reset_index(drop=True)
    log["not_cut_off"] = int((~d.cut).sum())
    if cut_sd is not None:
        log["cut_off_kept"] = int(d.cut.sum())
        if bottom_ray:
            log["bottom_cut_kept_as_bearing"] = int(d.cut_bottom.sum())
    out = []
    for v, (x0, y0, x1, y1) in lay["views"].items():
        po = cams["cameras"].get(v) or {}
        g = d[d.view == v].copy()
        if not po.get("ok") or g.empty:
            continue
        uv = g[["bx", "by"]].to_numpy(float) - [x0, y0]
        xy = to_field(po, uv, z)
        cxy = camera_xy(po)
        if offset_m:
            xy = shift_from_camera(xy, cxy, offset_m)
        bot = g.cut_bottom.to_numpy()
        if bot.any():   # bearing: middle of the segment [BOTTOM_RMIN_M, projected range] along the ray
            ray = xy[bot] - cxy[None]
            rp = np.hypot(ray[:, 0], ray[:, 1])
            mid = (np.minimum(BOTTOM_RMIN_M, rp) + rp) / 2
            xy[bot] = cxy[None] + ray * (mid / np.maximum(rp, 1e-6))[:, None]
        g["fx"], g["fy"] = xy[:, 0], xy[:, 1]
        rng = np.hypot(g.fx - cxy[0], g.fy - cxy[1])
        ok = np.isfinite(g.fx) & (rng <= MAX_RANGE_M) & (g.fx >= X_MIN) & (g.fx <= X_MAX) & (g.fy >= Y_MIN) & (g.fy <= Y_MAX)
        g = g[ok.to_numpy()].copy()
        if g.empty:
            continue
        uv = g[["bx", "by"]].to_numpy(float) - [x0, y0]
        p0 = to_field(po, uv, z)
        J = np.stack([to_field(po, uv + [1.0, 0], z) - p0, to_field(po, uv + [0, 1.0], z) - p0], axis=2)
        sig = PX_SIGMA0 + PX_SIGMA_W * (g.x1 - g.x0).clip(30, 250).to_numpy()
        C = np.einsum("nij,nkj->nik", J, J) * (sig ** 2)[:, None, None] + np.eye(2)[None] * FLOOR_SD ** 2
        if cut_sd is not None and g.cut.any():
            # cut at the side: the bumper point is off the robot's centre sideways, i.e. across the camera's ray
            ray = p0 - cxy[None]
            nrm = np.stack([-ray[:, 1], ray[:, 0]], axis=1) / np.maximum(np.hypot(ray[:, 0], ray[:, 1]), 1e-6)[:, None]
            extra = np.where(g.cut.to_numpy(), max(cut_sd ** 2 - FLOOR_SD ** 2, 0.0), 0.0)
            C = C + np.einsum("ni,nj->nij", nrm, nrm) * extra[:, None, None]
        bot = g.cut_bottom.to_numpy()
        if bot.any():
            ray = p0[bot] - cxy[None]
            rp = np.hypot(ray[:, 0], ray[:, 1])
            u = ray / np.maximum(rp, 1e-6)[:, None]
            nr = np.stack([-u[:, 1], u[:, 0]], axis=1)
            across = np.einsum("ni,nij,nj->n", nr, C[bot], nr)
            along = (rp - np.minimum(BOTTOM_RMIN_M, rp)) ** 2 / 12 + FLOOR_SD ** 2
            C[bot] = np.einsum("ni,nj->nij", nr, nr) * across[:, None, None] + \
                np.einsum("ni,nj->nij", u, u) * along[:, None, None]
        g["cxx"], g["cxy"], g["cyy"] = C[:, 0, 0], C[:, 0, 1], C[:, 1, 1]
        out.append(g)
    if not out:
        log["skipped"] = "no usable camera fit or no observations"
        return None
    o = pd.concat(out, ignore_index=True)
    o = o[np.isfinite(o[["cxx", "cxy", "cyy"]]).all(axis=1)].reset_index(drop=True)
    log["observations"] = int(len(o))
    return o


# ------------------------------------------------------------------------------------------------ identity evidence
# Experiment 60: view detections linked to the tracks the identity step names, for appearance crops (the matcher) and
# bumper reads (the reader). Rule fixed before any measurement.
LINK_M, CLEAR_M = 1.0, 2.0   # own-alliance detected slot within 1 m; no OTHER robot (either alliance) within 2 m
LINK_EPOCH = 15              # one view crop per slot per 2 Hz epoch (the matcher's own crop rate)
CROP_K, CROP_MIN, CROP_PX = 1.8, 90, 192   # identity_match_model.cut's square crop


def link(obs: pd.DataFrame, tr: pd.DataFrame, m0: int, m1: int) -> pd.DataFrame:
    """View observations (observations()) linked to track slots. obs rows outside window(m0, m1) are dropped. A row
    is linked to the slot of its alliance that has a full-field detection in that frame and is within LINK_M of the
    view position, only when no other robot of either alliance (any status but absent) is within CLEAR_M: a view box
    near two robots is linked to neither. Keeps the most confident row per slot and epoch. Columns: frame, view,
    alliance, conf, fx, fy, x0..y1 (view box, canonical frame), slot, d_m, d_other_m, fbox (the slot's full-field
    box), epoch."""
    lo, hi = window(m0, m1)
    obs = obs[(obs.frame >= lo) & (obs.frame <= hi)]
    T = tr[(tr.status != "absent") & tr.x_m.notna() & tr.frame.isin(obs.frame.unique())]
    Tf = {f: g for f, g in T.groupby("frame")}
    rows = []
    for r in obs.itertuples():
        g = Tf.get(r.frame)
        if g is None:
            continue
        d = np.hypot(g.x_m.to_numpy() - r.fx, g.y_m.to_numpy() - r.fy)
        own = (g.alliance.to_numpy() == r.alliance) & (g.status.to_numpy() == "detected")
        if not own.any():
            continue
        i = int(np.argmin(np.where(own, d, np.inf)))
        if d[i] > LINK_M:
            continue
        other = np.delete(d, i)
        if len(other) and other.min() <= CLEAR_M:
            continue
        rows.append(dict(frame=int(r.frame), view=r.view, alliance=r.alliance, conf=float(r.conf), fx=r.fx, fy=r.fy,
                         x0=r.x0, y0=r.y0, x1=r.x1, y1=r.y1, slot=g.slot.iloc[i], d_m=round(float(d[i]), 3),
                         d_other_m=round(float(other.min()), 3) if len(other) else None,
                         fbox=[float(g[c].iloc[i]) for c in ("x0", "y0", "x1", "y1")]))
    L = pd.DataFrame(rows)
    if not len(L):
        return L
    L["epoch"] = (L.frame - m0) // LINK_EPOCH
    L = L.sort_values("conf", ascending=False).drop_duplicates(["slot", "epoch"]).sort_values(["frame", "slot"])
    return L.reset_index(drop=True)


def cut_view(img: np.ndarray, b, rect) -> np.ndarray:
    """The matcher's square crop (identity_match_model.cut: CROP_K x the box's longer side, at least CROP_MIN px, grey
    outside, CROP_PX px) with the picture limited to the view rectangle `rect` of the canonical frame."""
    import cv2

    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    s = max(CROP_K * max(b[2] - b[0], b[3] - b[1]), CROP_MIN)
    x0, y0, si = int(round(cx - s / 2)), int(round(cy - s / 2)), int(round(s))
    canvas = np.full((si, si, 3), 110, np.uint8)
    ax0, ay0, ax1, ay1 = max(rect[0], x0), max(rect[1], y0), min(rect[2], x0 + si), min(rect[3], y0 + si)
    if ax1 > ax0 and ay1 > ay0:
        canvas[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = img[ay0:ay1, ax0:ax1]
    return cv2.resize(canvas, (CROP_PX, CROP_PX), interpolation=cv2.INTER_AREA if si > CROP_PX else cv2.INTER_CUBIC)


def pad_view(img: np.ndarray, b, rect, pad: float = 0.15) -> tuple[np.ndarray, int, int]:
    """The reader's crop (identity.cut_crops: box padded by 15 %, native pixels) clipped to the view rectangle.
    Returns (crop, x origin, y origin)."""
    w, h = b[2] - b[0], b[3] - b[1]
    xa, xb = int(max(rect[0], b[0] - pad * w)), int(min(rect[2], b[2] + pad * w))
    ya, yb = int(max(rect[1], b[1] - pad * h)), int(min(rect[3], b[3] + pad * h))
    return img[ya:yb, xa:xb].copy(), xa, ya


# ------------------------------------------------------------------------------------------------ recovery (track.run)
def recover(frames: np.ndarray, XS: dict, field_used: dict, obs: pd.DataFrame, slots: list[str]) -> tuple[dict, dict]:
    """Observations used per slot: {slot: {frame: (z (2,), R (2, 2), obs index)}} and counts. XS: slot -> (N, 4)
    smoothed states over `frames` (contiguous); field_used: slot -> (N,) bool, a field detection was used."""
    f0 = int(frames[0])
    al = {s: "red" if s[0] == "R" else "blue" for s in slots}
    used: dict = {s: {} for s in slots}
    n = {"claimed": 0, "no_robot_near": 0, "two_or_more_near": 0, "near_robot_detected": 0, "candidate": 0}
    F = obs[["fx", "fy"]].to_numpy(float)
    for f, idx in obs.groupby("frame").indices.items():
        k = int(f) - f0
        if k < 0 or k >= len(frames):
            continue
        pos = {s: XS[s][k, :2] for s in slots}
        det = {s: bool(field_used[s][k]) for s in slots}
        for i in idx:
            z = F[i]
            dist = {s: float(np.hypot(*(pos[s] - z))) for s in slots}
            if any(det[s] and dist[s] < CLAIM_M for s in slots):
                n["claimed"] += 1
                continue
            near = [s for s in slots if al[s] == obs.alliance.iat[i] and dist[s] < RECOVER_M]
            if not near:
                n["no_robot_near"] += 1
                continue
            if len(near) > 1:
                n["two_or_more_near"] += 1
                continue
            s = near[0]
            if det[s]:
                n["near_robot_detected"] += 1
                continue
            n["candidate"] += 1
            if f not in used[s] or dist[s] < used[s][f][3]:
                R = np.array([[obs.cxx.iat[i], obs.cxy.iat[i]], [obs.cxy.iat[i], obs.cyy.iat[i]]])
                used[s][int(f)] = (z, R, int(i), dist[s])
    out = {s: {f: v[:3] for f, v in m.items()} for s, m in used.items()}
    n["robot_frames"] = int(sum(len(m) for m in out.values()))
    return out, n


def fill_status(view_k: np.ndarray, field_k: np.ndarray, n: int) -> np.ndarray:
    """Frames (indices into 0..n-1) shown as placed from a view: those with a used view observation, and frames without
    any used observation lying between two used view observations at most VIEW_STEP frames apart."""
    out = np.zeros(n, bool)
    out[view_k] = True
    vk = np.sort(view_k)
    for a, b in zip(vk[:-1], vk[1:]):
        if 1 < b - a <= VIEW_STEP:
            seg = np.arange(a + 1, b)
            out[seg[~field_k[seg]]] = True
    out[field_k] = False
    return out


# ------------------------------------------------------------------------------------------------ standalone pass
@TM.part("setting up the pass")
def run(match_id: str, det=None, looker=None) -> dict | None:
    """The view pass alone, for a match whose detections.csv already exists (its own decode of the match period; with
    FRC_ALLIANCE_VIEWS=1 detect.run does this in its decode instead). None when the layout has no views.
    With a looker (headings.looker_or_none(), None with FRC_HEADINGS=0 or without the weights file) the robots are also looked at for their headings, in this decode."""
    from .config import out_dir, use_match
    from .detect import YoloRobotDetector, weights_for
    from .overlay import require_events
    from .video import iter_frames

    lay = match_views(match_id)
    if lay is None:
        print(f"{match_id}: this broadcast layout has no alliance views (or an unknown one)", flush=True)
        return None
    t0 = time.time()
    use_match(match_id)      # the side views' tags are looked for every so many seconds
    ev = require_events(match_id)
    a, b = int(ev["match_start"]), int(ev["match_end"])
    det = det or YoloRobotDetector(weights_for(match_id))
    lo, hi = window(a, b)
    vp = ViewPass(det, lay, (lo, hi), (a, b), det.default_batch())
    tap = _headings(match_id, lambda H: H.Tap(match_id, lay, looker)) if looker is not None else None
    TM.mark("video and network on the alliance views")
    try:
        for i, fr in iter_frames(match_id, start=lo, stop=hi + 1, side_views=True):
            vp.add(i, fr)
            if tap is not None and _headings(match_id, lambda H: tap.add(i, fr, vp) or True) is None:
                tap = None      # it failed and said so: the view pass goes on without it
        TM.mark("cameras of the views, and headings")
        out = vp.finish(out_dir(match_id))
    finally:
        vp.drop()
    if tap is not None:
        _headings(match_id, lambda H: tap.finish(vp))
    out["seconds"] = round(time.time() - t0, 1)
    print(f"{match_id}: alliance views {out}", flush=True)
    return out


def _headings(match_id: str, fn):
    """an optional extra (headings.py) must not stop the view pass"""
    from . import headings as H

    try:
        return fn(H)
    except Exception as e:  # noqa: BLE001
        print(f"{match_id}: headings: skipped ({type(e).__name__}: {e})", flush=True)
        return None


def _note_time(m: str, doc: dict) -> None:
    """This pass is no stage of the batch: its time goes among the tasks of the match's status.json, when there is one."""
    from .batch import read_json, status_lock, status_path, write_json_atomic

    if status_path(m).exists():
        with status_lock(m):
            if st := read_json(status_path(m)):
                TM.task(st, "alliance views, a pass of their own", doc)
                write_json_atomic(status_path(m), st)


def main():
    import argparse

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match", required=True, help="match id, or several separated by commas (one detector)")
    a = ap.parse_args()
    from . import gpu_share, stage_limit
    from . import headings as H
    from .detect import YoloRobotDetector, weights_for

    gpu_share.prepare()
    looker = H.looker_or_none()      # None with FRC_HEADINGS=0; missing weights: a message, no angle
    dets: dict = {}   # one detector per weights file (the Championship layout has its own)
    for m in [x for x in a.match.split(",") if x]:
        with stage_limit.alarm("views"):              # FRC_STAGE_LIMIT
            with TM.stage() as clock:
                if match_views(m) is None:
                    print(f"{m}: no alliance views in this layout", flush=True)
                    if looker is None:
                        continue
                    _headings(m, lambda H: H.look(m, looker))       # its own decode: there is no other
                else:
                    w = weights_for(m)
                    if w not in dets:
                        with TM.part("loading the detector"):
                            dets[w] = YoloRobotDetector(w)
                    gpu_share.call(lambda m=m, w=w: run(m, dets[w], looker))
                _note_time(m, clock.doc())


if __name__ == "__main__":
    main()
