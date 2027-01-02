"""End-camera reads for automatic team identification (OPT-IN: FRC_IDENTITY_ENDVIEW=1; called by identity.run after
the field reads, in the same process with the same reader). Method of experiments 3E/4/10 (data/work/
exp4_reader_20261208/scripts/endview.py and e2e_reads.py), made part of the identify stage on 2026-12-09.

The bottom half of the "Full Field" frame shows two end cameras (red end lower left, blue end lower right):
  1. One sequential decode of the match period (match_start..match_end):
     - pose: 24 evenly spaced frames; AprilTags (field_landmarks.detect_tags, scales 2 and 3) in each view; 3D corners
       from field_geometry.tag_corners; cv2.calibrateCamera on the view (focal free, k1/k2 free, principal point at
       the view centre, square pixels), best of starting focals 350..1300 px; ok when rms < 6 px and >= 3 tags.
       Since experiment 92 that is only the fallback: view_tags.place also reads a darkened copy, holds the lens near
       the other events' and can place unread tags by location; settle_pose compares the result with the tracks
       (FRC_VIEWS_TAGS=normal: the fit described here, as before).
     - detection: the production detector (fast path, conf >= 0.3) on the bottom half (1920 x 540 padded to 544 rows)
       of every 10th frame from match_start; boxes crossing the split between the views (x 956-964) or centred in the
       score-bar overlay are dropped; crop = box padded by 15 %.
  2. Scoring: identity's few-window reader on each crop (identity.window_images / score_windows), per-team medians
     over the match's END-VIEW windows (identity.summarise), so field and end views are normalised separately.
  3. Assignment: each crop's bumper point is compared with the same-alliance robots of a previous run's tracks
     (FRC_IDENTITY_ENDVIEW_TRACKS=<out root>, else this match's data/out tracks.csv) projected into the view at
     bumper height (0.10 m); the nearest wins if within max(25 px, 0.6 box width) and the second is at least twice as
     far + 15 px ("ok").
  4. Reads: assigned crops with margin >= end margin become automatic reads at the tracked robot's field-view
     position at that frame (u_px, v_px, its detection box), source "automatic", like the field reads.
Houston and California layout (cmp2026, experiment 97, side_views.py, FRC_SIDE_VIEWS): the two side views, with the
layout's own detector. Their cameras move, so each steady stretch has a camera of its own ("blue", "blue2" ...); a crop is
kept only when its view was placed at that moment and the box can be a robot on the field. Steps 2-4 are the same.
Work files: data/work/<match>/identity/end_pose.json, end_crops.csv, end_scores.npz, end_scored.csv.gz.

FRC_IDENTITY_END_TIED=1 (experiment 23): step 3's assignment uses only geometry, so it runs before step 2 and only
the crops it ties ("ok") are scored; the per-team medians are then over the tied crops' windows. end_crops.csv gets
a column "tied", and end_scores.npz's crop indices still index end_crops.csv. Without it (the code default) every
crop is scored as before. identity.run can also pass tracks made inside the stage (FRC_IDENTITY_END_PRETRACK).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as cfg
from . import offseason
from . import timing as TM
from .config import out_dir, work_dir

VIEWS = {"red": (0, 540, 956, 1080), "blue": (964, 540, 1920, 1080)}   # x0, y0, x1, y1 in the 1920x1080 frame
SPLIT = (956, 964)
OVERLAY = (450, 905, 1470, 1080)   # score bar region (x0, y0, x1, y1)
POSE_FRAMES = 24
STEP = 10
MIN_CONF = 0.3
POSE_META = ("ok", "rms_px", "camera_xyz_m", "why", "method", "tags_normal", "tags_darkened", "tags_located", "tried",
             "agreement", "f0", "f1")
_DET: dict = {}


def geometry(match_id: str) -> dict:
    """Where this match's layout draws its two views: views (rectangles), rows given to the detector and the black rows
    added below them, split (columns between the views), hidden (the graphics drawn over them; measured for
    side views), side: cmp2026's side views (side_views.py), whose cameras move, else the split layout's end views, open: end
    views with the bar along the top of the frame instead of over them (layout.open_end_views)."""
    from . import side_views as SV
    from .layout import STANDARD, match_spec, open_end_views, over_views

    spec = match_spec(match_id)
    if spec != STANDARD and not spec.end_views:
        at = SV.place_of(spec) or SV.USUAL
        right = "red" if at.left == "blue" else "blue"
        return {"views": at.rects, "rows": at.band, "pad": (at.band[0] - at.band[1]) % 32, "split": (at.rects[at.left][2], at.rects[right][0]),
                "hidden": [], "side": True, "open": False, "place": at}
    free = open_end_views(spec)
    return {"views": VIEWS, "rows": (540, 1080), "pad": 4, "split": SPLIT, "hidden": over_views(spec) if free else [OVERLAY],
            "side": False, "open": free}


def clear_outputs(match_id: str) -> None:
    """Takes away what an earlier reading of the match left. The tracker, the weak reads and the grades take these files for this reading's wherever they
    lie, and run() writes them only when it has a camera and crops."""
    for f in ("end_scored.csv.gz", "end_pose.json", "end_crops.csv", "end_scores.npz"):
        (work_dir(match_id, "identity") / f).unlink(missing_ok=True)


def tracks_path(match_id: str, s: dict) -> Path | None:
    root = s.get("endview_tracks") or ""
    p = (Path(root) / match_id / "tracks.csv") if root else (out_dir(match_id) / "tracks.csv")
    for q in (p, p.with_name(p.name + ".gz")):
        if q.exists():
            return q
    return None


def detector(match_id: str | None = None):
    """The layout's detector (detect.weights_for); the split layout's when no match is named."""
    from .detect import DEFAULT_WEIGHTS, YoloRobotDetector, weights_for

    w = DEFAULT_WEIGHTS if match_id is None else weights_for(match_id)
    if w not in _DET:
        _DET[w] = YoloRobotDetector(w, conf=0.01, device=os.environ.get("FRC_DETECT_DEVICE") or "auto")
    return _DET[w]


# ------------------------------------------------------------------------------------------------ pose
def solve_view(tags: dict, size=(956, 540)) -> dict:
    import cv2

    from . import field_geometry as G

    obj, img, used = [], [], []
    for tid, t in tags.items():
        if tid not in G.TAGS or t["n_detections"] < 3:
            continue
        c3 = G.tag_corners(tid)
        for k in ("tl", "tr", "br", "bl"):
            obj.append(c3[k])
            img.append(t[k])
        used.append(tid)
    if len(used) < 3:
        return {"ok": False, "why": f"{len(used)} tags", "tags": used}
    obj = np.array(obj, np.float32)
    img = np.array(img, np.float32)
    best = None
    flags = (cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_PRINCIPAL_POINT | cv2.CALIB_FIX_ASPECT_RATIO |
             cv2.CALIB_ZERO_TANGENT_DIST | cv2.CALIB_FIX_K3)
    for f0 in (350, 500, 700, 950, 1300):
        K = np.array([[f0, 0, size[0] / 2], [0, f0, size[1] / 2], [0, 0, 1]], np.float64)
        try:
            rms, K2, dist, rv, tv = cv2.calibrateCamera([obj], [img], size, K, np.zeros(5), flags=flags)
        except cv2.error:
            continue
        if best is None or rms < best[0]:
            best = (rms, K2, dist, rv[0], tv[0])
    if best is None:
        return {"ok": False, "why": "calibrateCamera failed", "tags": used}
    rms, K, dist, rv, tv = best
    R, _ = cv2.Rodrigues(rv)
    cam = (-R.T @ tv).ravel()
    return {"ok": bool(rms < 6), "rms_px": round(float(rms), 2), "K": K.tolist(), "dist": dist.ravel().tolist(),
            "rvec": rv.ravel().tolist(), "tvec": tv.ravel().tolist(), "camera_xyz_m": cam.round(2).tolist(),
            "focal_px": round(float(K[0, 0]), 1), "tags": used, "n_points": int(len(obj))}


def project(po: dict, xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Image points (view pixels) and in-front mask."""
    import cv2

    K, dist = np.array(po["K"]), np.array(po["dist"])
    rv, tv = np.array(po["rvec"]), np.array(po["tvec"])
    R, _ = cv2.Rodrigues(rv)
    zc = (R @ xyz.T + tv.reshape(3, 1))[2]
    uv, _ = cv2.projectPoints(xyz.astype(np.float64), rv, tv, K, dist)
    return uv.reshape(-1, 2), zc > 0.3


# ------------------------------------------------------------------------------------------------ decode: pose + detect
class EndViews:
    """Boxes, crops and cameras of the end views from the match's frames, given in order with add(); finish() returns
    (end_df, end_crops, pose, timing). Fed by detect_and_pose, or by the robot detector's own pass (kept_crops.py)."""

    def __init__(self, match_id: str, s0: int, e0: int, det=None, search=None):
        """search: the pass's view_tags.Search, else one of its own."""
        from .view_tags import Search

        self.search = search if search is not None else Search()
        self.match_id, self.s0, self.e0 = match_id, s0, e0
        self.geo = geo = geometry(match_id)
        self.det = det if det is not None else detector(match_id) if geo["side"] else detector()
        self.want, self.tags = set(np.linspace(s0, e0, POSE_FRAMES).astype(int).tolist()), None
        if geo["side"]:
            from . import side_views as SV

            self.want, self.tags = set(SV.tag_frames(s0, e0, cfg.FPS)), SV.TagReader(geo["place"])
        self.needed = self.want | set(range(s0, e0 + 1, STEP))
        self.frames = {v: [] for v in geo["views"]}
        self.rows, self.crops, self.buf_i, self.buf_f = [], [], [], []
        self.network_s = 0.0

    def _flush(self):
        from .detect import NAMES

        geo, SPLIT_, HIDDEN, row0 = self.geo, self.geo["split"], self.geo["hidden"], self.geo["rows"][0]
        t = time.perf_counter()
        if getattr(self.det, "fast", True):
            res = self.det._detect_batch_fast(self.buf_f)
        else:      # no CUDA or ROCm card: the detector has only its ordinary path
            res = [[(b["x0"], b["y0"], b["x1"], b["y1"], b["conf"], int(b["alliance"] == NAMES[1]), b["bx"], b["by"]) for b in got]
                   for got in self.det.detect_crops(self.buf_f, 0)]
        self.network_s += time.perf_counter() - t
        for (fi, full), arr in zip(self.buf_i, res):
            for r in arr:
                x0, y0, x1, y1, cf, cl, kx, ky = [float(x) for x in r]
                if cf < MIN_CONF:
                    continue
                y0 += row0; y1 += row0; ky += row0
                if x0 < SPLIT_[1] and x1 > SPLIT_[0]:
                    continue
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                if any(a <= cx <= c and b <= cy <= d for a, b, c, d in HIDDEN):
                    continue
                left = geo["place"].left if geo["side"] else "red"
                view = left if cx < SPLIT_[0] else "blue" if left == "red" else "red"
                bx = float(np.clip(kx, x0, x1)) if kx > 0 else cx
                by = float(np.clip(ky, y0, y1)) if kx > 0 else y1 - 0.3 * (x1 - x0)
                w, h = x1 - x0, y1 - y0
                xa, ya = int(max(0, x0 - .15 * w)), int(max(0, y0 - .15 * h))
                xb, yb = int(min(1920, x1 + .15 * w)), int(min(1080, y1 + .15 * h))
                self.rows.append({"frame": fi, "view": view, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "conf": cf,
                                  "alliance": NAMES[int(cl)], "bx": bx, "by": by, "cx0": xa, "cy0": ya, "overlap": 0.0})
                self.crops.append(full[ya:yb, xa:xb].copy())
        self.buf_i.clear()
        self.buf_f.clear()

    def add(self, fi: int, fr: np.ndarray) -> None:
        geo = self.geo
        if fi in self.want and geo["side"]:
            self.tags.add(fi, fr)
        elif fi in self.want:
            for v, rect in geo["views"].items():
                self.frames[v].append(self.search.add(fi, rect, fr))
        if fi < self.s0 or fi > self.e0 or (fi - self.s0) % STEP:
            return
        row0, row1 = geo["rows"]
        self.buf_i.append((fi, fr))
        self.buf_f.append(np.vstack([fr[row0:row1], np.zeros((geo["pad"], 1920, 3), np.uint8)]))
        if len(self.buf_f) == 16:
            self._flush()

    def finish(self, t0: float | None = None):
        """t0: when the frames began (timing only)."""
        from concurrent.futures import ThreadPoolExecutor

        from .view_tags import place

        if self.buf_f:
            self._flush()
        crops, t1 = self.crops, time.time()
        pose = {}
        cols = ["frame", "view", "x0", "y0", "x1", "y1", "conf", "alliance", "bx", "by", "cx0", "cy0", "overlap"]
        df_ev = pd.DataFrame(self.rows, columns=cols)
        if self.geo["side"]:   # a camera per steady stretch; only boxes that can be robots, under their camera's name
            from . import side_views as SV

            pose = self.tags.cameras()
            keep, name = SV.sift(df_ev, pose)
            HIDDEN = self.tags.banner()
            cx = (df_ev.x0 + df_ev.x1) / 2
            if HIDDEN is not None:
                keep &= ~((cx >= HIDDEN[0]) & (cx <= HIDDEN[2]) & ((df_ev.y0 + df_ev.y1) / 2 >= HIDDEN[1])).to_numpy()
            for p in pose.values():
                p["banner"] = list(HIDDEN) if HIDDEN else None
            df_ev = df_ev.assign(view=name)[keep].reset_index(drop=True)
            crops = [c for c, k in zip(crops, keep) if k]
        else:
            views_list = list(VIEWS)
            with ThreadPoolExecutor(max_workers=len(views_list)) as ex:
                futs = {v: ex.submit(place, self.frames[v], self.match_id, solve_view) for v in views_list}
                for v in views_list:
                    pose[v], tags_ = futs[v].result()
                    pose[v]["tags_seen"] = {str(k): t["n_detections"] for k, t in tags_.items()}
        return df_ev, crops, pose, {"decode_and_detect": round(t1 - (t0 or t1), 1), "pose": round(time.time() - t1, 1)}

    def drop(self) -> None:
        if self.tags is not None:
            self.tags.pool.shutdown(wait=True, cancel_futures=True)      # one_pass.Behind.drop


def detect_and_pose(match_id: str, s0: int, e0: int, main_d: pd.DataFrame | None = None):
    """Single sequential decode for end-view detection + pose; when `main_d` (identity.select_crops DataFrame) is
    also passed, cuts the main-view crops in the same decode pass (saving a full second video decode) and returns
    (end_df, end_crops, pose, timing, main_crops)."""
    from .detect import _prefetched
    from .video import iter_frames_selected

    ev = EndViews(match_id, s0, e0)
    needed, lo, hi = set(ev.needed), s0, e0 + 1
    main_crops: list | None = None
    byf = None
    if main_d is not None:
        main_crops = [None] * len(main_d)
        cx0 = np.zeros(len(main_d), int)
        cy0 = np.zeros(len(main_d), int)
        if len(main_d):
            byf = main_d.groupby("frame").indices
            X0, Y0, X1, Y1 = (main_d[c].to_numpy(float) for c in ("x0", "y0", "x1", "y1"))
            FW, FH = cfg.FIELD_VIEW[2], cfg.FIELD_VIEW[3]
            mf = [int(f) for f in byf]
            needed |= set(mf)
            lo = min(lo, min(mf))
            hi = max(hi, max(mf) + 1)
    t0 = time.time()
    for fi, fr in _prefetched(iter_frames_selected(match_id, needed, start=lo, stop=hi, **({"side_views": True} if ev.geo["side"] or ev.geo["open"] else {}))):
        if byf is not None and fi in byf:
            for j in byf[fi]:
                w, h = X1[j] - X0[j], Y1[j] - Y0[j]
                xa, xb = int(max(0, X0[j] - .15 * w)), int(min(FW, X1[j] + .15 * w))
                ya, yb = int(max(0, Y0[j] - .15 * h)), int(min(FH, Y1[j] + .15 * h))
                main_crops[j] = fr[ya:yb, xa:xb].copy()
                cx0[j], cy0[j] = xa, ya
        ev.add(fi, fr)
    if main_d is not None:
        main_d["cx0"], main_d["cy0"] = cx0, cy0
    out = ev.finish(t0)
    return (*out, main_crops) if main_d is not None else out


# ------------------------------------------------------------------------------------------------ assignment and reads
DEPTH_MIN, DEPTH_MAX = 0.75, 1.3   # cmp2026: distance of the tied robot from the view camera / where the crop's bumper is


def crop_ranges(sc: pd.DataFrame, pose: dict) -> np.ndarray:
    """Distance from its view's camera (m) at which each crop's bumper point meets the floor; NaN for views without a
    "rect" (the split layout). A low camera has robots at very different distances almost on one line: without this,
    the crop of a robot the field camera cannot see ties to a tracked robot far behind it (2026cahal_qm18: 10252 beside
    the hub, hidden from the field camera, tied to 971 on the hub's other side, 1.5 times as far away)."""
    from . import views
    from .track import position_offset_m, shift_from_camera

    out = np.full(len(sc), np.nan)
    for v, p in pose.items():
        i = np.flatnonzero((sc["view"] == v).to_numpy())
        if not len(i) or not p.get("ok") or not p.get("rect"):
            continue
        cam = views.camera_xy(p)
        xy = views.to_field(p, sc[["bx", "by"]].to_numpy(float)[i] - p["rect"][:2], 0.10)
        off = position_offset_m()
        out[i] = np.hypot(*((shift_from_camera(xy, cam, off) if off else xy) - cam).T)
    return out


def assign(sc: pd.DataFrame, pose: dict, tr: pd.DataFrame) -> pd.DataFrame:
    if not len(sc):
        sc = sc.copy()
        sc["slot"], sc["slot_team"], sc["d1"], sc["d2"], sc["assign"] = [], [], [], [], []
        return sc
    need_frames = set(sc["frame"].astype(int).tolist())
    tr_sub = tr[tr["frame"].isin(need_frames)].reset_index(drop=True)
    # project every needed tracked robot point once per valid end-camera view (2 OpenCV calls instead of per crop)
    proj_by_view: dict[str, dict[tuple[int, str], tuple[np.ndarray, np.ndarray, np.ndarray, list, list]]] = {}
    if len(tr_sub):
        xyz = np.c_[tr_sub["x_m"].to_numpy(float), tr_sub["y_m"].to_numpy(float), np.full(len(tr_sub), 0.10)]
        finite = np.isfinite(xyz).all(1)
        tr_frames = tr_sub["frame"].to_numpy(int)
        tr_al = tr_sub["alliance"].to_numpy()
        tr_slots = tr_sub["slot"].tolist()
        tr_teams = [int(t) if pd.notna(t) else -1 for t in tr_sub["team"]]
        groups: dict[tuple[int, str], list[int]] = {}
        for idx, (f_, al_) in enumerate(zip(tr_frames, tr_al)):
            groups.setdefault((int(f_), al_), []).append(idx)
        far = {}
        for v, p in pose.items():
            if not p.get("ok"):
                continue
            if p.get("rect"):
                from .views import camera_xy

                far[v] = np.hypot(*(xyz[:, :2] - camera_xy(p)).T)
            uv = np.full((len(tr_sub), 2), np.nan, float)
            front = np.zeros(len(tr_sub), bool)
            if finite.any():
                uv_f, fr_f = project(p, xyz[finite])
                uv[finite] = uv_f
                front[finite] = fr_f
            x0v, y0v = (p.get("rect") or VIEWS[v])[:2]
            u_full = uv[:, 0] + x0v
            v_full = uv[:, 1] + y0v
            by_fa = {}
            for key, idxs in groups.items():
                ia = np.array(idxs, int)
                by_fa[key] = (u_full[ia], v_full[ia], front[ia], [tr_slots[i] for i in idxs],
                              [tr_teams[i] for i in idxs], far[v][ia] if v in far else None)
            proj_by_view[v] = by_fa
    slot, team, d1s, d2s, amb = [], [], [], [], []
    ranges = crop_ranges(sc, pose)
    for n, r in enumerate(sc.itertuples()):
        by_fa = proj_by_view.get(r.view)
        if by_fa is None:
            slot.append(""); team.append(-1); d1s.append(np.nan); d2s.append(np.nan); amb.append("no_pose")
            continue
        ent = by_fa.get((int(r.frame), r.alliance))
        if ent is None:
            slot.append(""); team.append(-1); d1s.append(np.nan); d2s.append(np.nan); amb.append("no_pose")
            continue
        uf, vf, front, sls, tms, away = ent
        dd = np.hypot(uf - r.bx, vf - r.by)
        dd = np.where(front, dd, np.inf)
        o = np.argsort(dd)
        dm, ds = float(dd[o[0]]), (float(dd[o[1]]) if len(o) > 1 else np.inf)
        w = r.x1 - r.x0
        ok = dm <= max(25, 0.6 * w) and ds >= 2 * dm + 15
        deep = ok and away is not None and not DEPTH_MIN < away[o[0]] / max(ranges[n], 1e-6) < DEPTH_MAX
        ok = ok and not deep
        slot.append(sls[o[0]] if ok else "")
        team.append(tms[o[0]] if ok else -1)
        d1s.append(dm); d2s.append(ds)
        amb.append("ok" if ok else "depth" if deep else ("far" if dm > max(25, 0.6 * w) else "ambiguous"))
    sc = sc.copy()
    sc["slot"], sc["slot_team"], sc["d1"], sc["d2"], sc["assign"] = slot, team, d1s, d2s, amb
    return sc


PARTNER_COVER = 0.25      # share of the reading window under a partner's box from which a read does not count
GRAPHIC_COVER = 0.30      # ... and under the sponsor's mark
CHECK_MARGIN = 5.0        # lone: crops looked at (reads, and what track_views.team_check uses); partner and graphic: every crop with a vote, identity_certainty.VOTE_LO
LONE_FRAMES = 60          # a read against the robot's name needs a second one of the same number this close


def side_checks(sc: pd.DataFrame, crop: np.ndarray, d: pd.DataFrame, S: np.ndarray, items: list, teams: dict,
                pose: dict, tr: pd.DataFrame, short: str = "") -> np.ndarray:
    """Why a tied crop of cmp2026's side views does not count as a read ("" = it counts), experiment 97:
    partner  at least PARTNER_COVER of the width of the window that read it best lies under another robot of the same
             alliance, so the number may be the neighbour's. The other robot is a box of the view (d), or a tracked robot
             (tr) projected into it, as wide as a robot is at that distance;
    graphic  at least GRAPHIC_COVER of that window lies under the sponsor's mark drawn over the right view (none where no name is drawn either);
    lone     it contradicts the name the tracks (tr: the field camera alone) have for the robot, and no second crop within
             LONE_FRAMES reads the same number on it.
    crop: each row's index in d."""
    from . import identity as I, side_views as SV, views
    from .identity_certainty import VOTE_LO
    from .identity_short import medians
    from .layout import SIDE_VIEW_MARK as MK

    out = np.full(len(sc), "", object)
    marked = not any("banner" in p and p["banner"] is None for p in pose.values())
    six = [int(t) for t in teams["red"] + teams["blue"]]
    A = S - medians(S, items, short)
    at: dict = {}
    for k, (i, _) in enumerate(items):
        at.setdefault(int(i), []).append(k)
    dc = d[d.conf >= MIN_CONF]
    boxes = dc.groupby(["frame", "view"]).indices
    T = tr[(tr.status != "absent") & tr.x_m.notna() & tr.frame.isin(sc.frame.unique())]
    tracked = T.groupby(["frame", "alliance"]).indices
    split = sc.by_splits.to_numpy(int) if "by_splits" in sc else np.zeros(len(sc), int)
    for n, r in enumerate(sc.itertuples()):
        ks = at.get(int(crop[n]))
        if r.margin < VOTE_LO or not ks:
            continue
        col = six.index(int(r.pred)) + len(six) * split[n]
        xs, wf = I._WINDOW_XW.get(items[max(ks, key=lambda k: A[k, col])][1], (0.0, 1.0))
        w, h = r.x1 - r.x0, r.y1 - r.y0
        a = r.x0 - 0.05 * w + xs * 1.1 * w
        b = a + wf * 1.1 * w
        top, bot = r.y0 + 0.45 * h, r.y1 + 0.08 * h
        under = max(0.0, min(b, MK[2]) - max(a, MK[0])) * max(0.0, min(bot, MK[3]) - max(top, MK[1]))
        if marked and under >= GRAPHIC_COVER * (b - a) * (bot - top):
            out[n] = "graphic"
            continue
        cover = 0.0
        for q in dc.iloc[boxes.get((r.frame, r.view), [])].itertuples():
            if q.alliance == r.alliance and abs(q.x0 - r.x0) + abs(q.x1 - r.x1) > 4:
                cover = max(cover, (min(b, q.x1) - max(a, q.x0)) / (b - a))
        t = T.iloc[tracked.get((r.frame, r.alliance), [])]
        t = t[t.slot != r.slot]
        if len(t) and r.assign == "ok":   # an untied crop's own robot may be among them, or none may be where the crop is
            c = pose[r.view]
            uv, front = project(c, np.c_[t.x_m, t.y_m, np.full(len(t), 0.10)])
            u = uv[:, 0] + (c.get("rect") or VIEWS[r.view])[0]
            far = np.hypot(*(t[["x_m", "y_m"]].to_numpy(float) - views.camera_xy(c)).T)
            half = c["K"][0][0] * SV.ROBOT_W_M / np.maximum(far, 0.5) / 2
            for u_, h_, ok in zip(u, half, front):
                if ok:
                    cover = max(cover, (min(b, u_ + h_) - max(a, u_ - h_)) / (b - a))
        if cover >= PARTNER_COVER:
            out[n] = "partner"
    good = (sc["assign"] == "ok").to_numpy() & (sc.margin >= CHECK_MARGIN).to_numpy() & (out == "")
    fr, pred, slot = sc.frame.to_numpy(int), sc.pred.to_numpy(int), sc.slot.to_numpy(object)
    against = good & (sc.slot_team.to_numpy(int) > 0) & (pred != sc.slot_team.to_numpy(int))
    for n in np.flatnonzero(against):
        near = good & (slot == slot[n]) & (pred == pred[n]) & (np.abs(fr - fr[n]) <= LONE_FRAMES) & (fr != fr[n])
        if not near.any():
            out[n] = "lone"
    return out


def end_reads(A: pd.DataFrame, tr: pd.DataFrame, margin: float) -> list[dict]:
    A = A[(A.margin >= margin) & (A["assign"] == "ok")]
    if "left_out" in A:
        A = A[A.left_out.isna() | (A.left_out == "")]      # read back from the file, an empty mark is NaN
    tr = tr[tr.status == "detected"].set_index(["frame", "slot"])
    out = []
    for r in A.itertuples():
        k = (int(r.frame), r.slot)
        if k not in tr.index:
            continue
        t = tr.loc[k]
        out.append({"frame": int(r.frame), "u": round(float(t.u_px), 1), "v": round(float(t.v_px), 1),
                    "team": int(r.pred), "margin": round(float(r.margin), 2), "alliance": r.alliance,
                    "det_conf": round(float(t.det_conf), 3),
                    "box": [round(float(t.x0), 1), round(float(t.y0), 1), round(float(t.x1), 1), round(float(t.y1), 1)],
                    "source": "automatic", "view": str(r.view), **({"doubt": 1} if getattr(r, "doubt", 0) == 1 else {})})
    return out


MORE_MAX = 250            # untied crops read a match (about 8 s of card time on the home PC)
MORE_W, MORE_CONF = 70.0, 0.5


def more_crops(d: pd.DataFrame, tied: np.ndarray, pose: dict) -> np.ndarray:
    """With FRC_VIEWS_JOINT: crops that no robot could be tied to but that are worth reading: a confident box at least
    MORE_W px wide in a view with a camera, not partly under another box. A robot hidden from the field camera, or one
    beside a partner, is exactly where a name is missing. At most MORE_MAX, evenly over the match."""
    from .track_joint import TOUCH, enabled

    out = np.zeros(len(d), bool)
    if not enabled() or not len(d) or any((p or {}).get("rect") for p in pose.values()):
        return out
    ok = ~tied & (d.conf.to_numpy() >= MORE_CONF) & ((d.x1 - d.x0).to_numpy() >= MORE_W) & \
        d["view"].map(lambda v: bool((pose.get(v) or {}).get("ok"))).to_numpy(bool)
    B = d[["x0", "y0", "x1", "y1"]].to_numpy(float)
    for idx in d.groupby(["frame", "view"]).indices.values():
        for i in idx:
            if ok[i]:
                o = idx[idx != i]
                w = np.clip(np.minimum(B[o, 2], B[i, 2]) - np.maximum(B[o, 0], B[i, 0]), 0, None)
                h = np.clip(np.minimum(B[o, 3], B[i, 3]) - np.maximum(B[o, 1], B[i, 1]), 0, None)
                ok[i] = not (w * h >= TOUCH * (B[i, 2] - B[i, 0]) * (B[i, 3] - B[i, 1])).any()
    k = np.flatnonzero(ok)
    if len(k) > MORE_MAX:
        k = k[np.linspace(0, len(k) - 1, MORE_MAX).astype(int)]
    out[k] = True
    return out


SETTLE_MIN = 60   # robots to compare before the field camera may refuse a new fit (every 10th frame is looked at)


def settle_pose(pose: dict, d: pd.DataFrame, tr: pd.DataFrame, hidden: list = (OVERLAY,)) -> dict:
    """view_tags.settle with this match's end-view boxes (whole ones) and its tracked, detected robots. hidden: the
    graphics over the views (geometry()); a camera's own measured banner goes first."""
    from .track import position_offset_m
    from .view_tags import settle

    if all(p.get("method", "normal") == "normal" for p in pose.values()):
        return pose
    pts = {}
    for v, p in pose.items():
        x0, y0, x1, y1 = p.get("rect") or VIEWS[v]
        g = d[(d["view"] == v) & (d.x0 > x0 + 4) & (d.x1 < x1 - 4) & (d.y1 < y1 - 4)]
        for a, b, c, e in [(*p["banner"][:3], 1080)] if p.get("banner") else hidden:   # cmp2026: the event's name
            g = g[~((g.y1 >= b - 4) & (g.y1 <= e + 4) & (g.x1 > a) & (g.x0 < c))]   # bottom hidden by the score bar / banner
        pts[v] = (g.frame.to_numpy(int), g[["bx", "by"]].to_numpy(float) - [x0, y0])
    t = tr[(tr.status == "detected") & tr.x_m.notna()]
    xy = t[["x_m", "y_m"]].to_numpy(float)
    field = {int(f): xy[i] for f, i in t.groupby("frame").indices.items()}
    return settle(pose, pts, field, SETTLE_MIN, position_offset_m())


@TM.part("end views: camera and robots")
def run(match_id: str, reader, teams: dict, s: dict, sel: dict,
        tracks: pd.DataFrame | None = None, end_data: tuple | None = None) -> tuple[list, dict]:
    """End-view reads for one match: (reads, meta for auto_reads.json "end_view"). tracks: rows of a tracks.csv
    made in this run (identity.pretrack) to tie crops to, instead of a previous run's file.
    end_data: optional precomputed (d, crops, pose, tm) from a shared decode pass with identity.run()."""
    from . import identity as I
    from .stalls import frame_map

    t0 = time.time()
    if tracks is not None:
        meta: dict = {"tracks_for_assignment": "pretrack", "end_margin": float(s["end_margin"])}
        tr = tracks
    else:
        tp = tracks_path(match_id, s)
        meta = {"tracks_for_assignment": str(tp) if tp else None, "end_margin": float(s["end_margin"])}
        if tp is None:
            meta.update(skipped="no previous tracks.csv to tie end-view reads to robots", end_reads=0)
            return [], meta
        tr = pd.read_csv(tp)
    if not (tr.status == "detected").any():
        meta.update(skipped="previous tracks have no detected rows", end_reads=0)
        return [], meta
    cfg.use_match(match_id)
    if end_data is not None:
        d, crops, pose, tm = end_data[0], end_data[1], end_data[2], dict(end_data[3])
    else:
        d, crops, pose, tm = detect_and_pose(match_id, int(sel["match_start"]), int(sel["match_end"]))
    keep = ~frame_map(match_id).dropped(d.frame)      # none from a broadcast stall, as identity.select_crops
    d, crops = d[keep].reset_index(drop=True), [c for c, k in zip(crops, keep) if k]
    wd = work_dir(match_id, "identity")
    pose = settle_pose(pose, d, tr, geometry(match_id)["hidden"])
    (wd / "end_pose.json").write_text(json.dumps(pose, indent=1))
    tied = None
    if s.get("end_tied") and len(d) and any(p.get("ok") for p in pose.values()):   # FRC_IDENTITY_END_TIED
        t1 = time.time()
        tie = assign(d, pose, tr)
        tied = (tie["assign"] == "ok").to_numpy()
        if any(p.get("rect") for p in pose.values()):
            # cmp2026's side views: the crops of robots the field camera does not see tie to no track. They are few, and
            # track_views.team_check needs their numbers to refuse a view piece that a wrong robot was given
            meta["crops_tied"] = int(tied.sum())
            tied = d["view"].isin([v for v, p in pose.items() if p.get("ok")]).to_numpy()
        more = more_crops(d, tied, pose)   # split layout only: the side views' crops are all read
        if more.any():   # experiment 100: also crops no robot could be tied to; track_joint ties them by view piece
            meta["crops_read_for_view_pieces"] = int(more.sum())
            tied = tied | more
        tm["tie_before_reading"] = round(time.time() - t1, 1)
        d.assign(tied=tied).to_csv(wd / "end_crops.csv", index=False)
    else:
        d.to_csv(wd / "end_crops.csv", index=False)
    wset = I.WINDOW_SETS[s["windows"]]
    if not any(p.get("ok") for p in pose.values()):   # no view can tie a read to a robot: nothing to score
        meta.update({"crops": int(len(d)), "windows_scored": 0, "assigned_ok": 0, "end_reads": 0,
                     "skipped": "no end-camera pose (both views)",
                     "pose": {v: {k: p.get(k) for k in POSE_META if k in p or k in POSE_META[:4]} for v, p in pose.items()},
                     "timing_s": {"total": round(time.time() - t0, 1), **tm}})
        return [], meta
    loose = offseason.arm(reader, match_id)
    TM.mark("end views: reading the numbers")
    if tied is not None:   # read only the tied crops; items keep the indices of d (end_crops.csv)
        ik = np.where(tied)[0]
        if len(ik) and s.get("short"):   # FRC_IDENTITY_SHORT
            from . import identity_short as SH

            gr = SH.tie_groups(tie, cfg.FPS, float(s["short"].split(":")[2]))
            S, items, timing = SH.score(reader, d.iloc[ik], [crops[i] for i in ik], wset, int(s["batch"]), gr[ik], s["short"])
            items = [(int(ik[j]), w) for j, w in items]
        elif len(ik):   # tied: the crops to read
            S, items, timing = I.score_windows(reader, d.iloc[ik], [crops[i] for i in ik], wset, int(s["batch"]))
            items = [(int(ik[j]), w) for j, w in items]
        else:
            S, items, timing = np.zeros((0, 6)), [], {"model_calls_s": 0.0}
    elif len(d):
        S, items, timing = I.score_windows(reader, d, crops, wset, int(s["batch"]))
    else:
        S, items, timing = np.zeros((0, 6)), [], {"model_calls_s": 0.0}
    TM.mark("end views: weighing the reads")
    np.savez_compressed(wd / "end_scores.npz", **I.score_arrays(S),
                        crop=np.array([j for j, _ in items], np.int32), window=np.array([w for _, w in items]),
                        teams=np.array(teams["red"] + teams["blue"]))
    reads: list = []
    n_ok = 0
    if items:
        sc = I.read_scores(d, S, items, teams, float(s["end_margin"]), s.get("short", ""))
        sc = I.mark_unlikely(sc, teams, getattr(reader, "floor", None))
        if loose:
            free = reader.free
            if free is not None and tied is not None:      # the rows of the crops that were read, as items
                free = (ik[free[0]], *free[1:])
            sc = offseason.mark_unlisted(offseason.count_worn(offseason.add_free(sc, free), teams, offseason.also_worn(match_id), getattr(reader, "floor", None)), teams)
        if s.get("small") and s.get("other", 1):
            sc = I.mark_other_alliance(sc, teams)
        sc = I.mark_contradicted(sc)
        crop, sc = sc.index.to_numpy(), sc.reset_index(drop=True)
        sc = assign(sc, pose, tr)
        if any(p.get("rect") for p in pose.values()):   # cmp2026's side views
            sc["left_out"] = side_checks(sc, crop, d, S, items, teams, pose, tr, s.get("short", ""))
            gone = sc.left_out[sc.margin >= float(s["end_margin"])]
            meta["left_out"] = {k: int((gone == k).sum()) for k in ("partner", "graphic", "lone")}
        sc["match"] = match_id
        sc.to_csv(wd / "end_scored.csv.gz", index=False)
        n_ok = int((sc["assign"] == "ok").sum())
        reads = end_reads(sc, tr, float(s["end_margin"]))
    if tied is not None:
        meta["crops_tied_read"] = int(tied.sum())
    meta.update({"crops": int(len(d)), "windows_scored": int(len(items)), "assigned_ok": n_ok,
                 "end_reads": len(reads),
                 "pose": {v: {k: p.get(k) for k in POSE_META if k in p or k in POSE_META[:4]} for v, p in pose.items()},
                 "timing_s": {"total": round(time.time() - t0, 1), **tm,
                              "model_calls_s": timing.get("model_calls_s"),
                              **({k: timing[k] for k in ("score_wall_s", "preprocess_cpu_s", "short") if k in timing}
                                 if s.get("end_tied") else {})}})
    return reads, meta
