"""Alliance views inside the tracker (on by default since 22 Dec 2026, FRC_VIEWS_TRACKER=0 = off;
experiment 76). They need the view pass (python -m frc_vision_scout.views) before the tracker.

The broadcast's two alliance views (views.py: low corner cameras looking at each alliance's hub) often show a robot
that the field camera cannot see: behind its own hub, behind a referee, under the near trench. Experiment 59 used
those detections only after the tracker had decided which track is which robot, to move coasting positions. Here they
go into the tracker itself, before robots are joined into chains:

1. Observations (views.observations): view detections (conf >= 0.30, bumper point not on a graphic, at most 12 m from
   their camera) projected to the bumper plane by each view's camera fit, moved by the position offset away from the
   view camera, with a covariance from the pixel noise through the view camera (poor in depth for these low cameras:
   often several metres along the line of sight far from the camera) plus 0.30 m per axis, plus OBS_EXTRA_VAR
   (measured: view observations agree with field detections of the same robot to 0.50 m median, 1.2-1.5 m at the 90th
   percentile, so 0.40 m per axis in all). A box cut by a view side is kept with CUT_SD m across the line of sight in
   place of the floor. A box cut at the bottom (by the view's bottom or the score bar: a robot close to the camera,
   as 610 in 2026oncmp2_qm96 autonomous, often hidden from the field camera by people at the near guardrail) has no
   visible ground point: it is kept as a bearing (FRC_VIEWS_TRACKER_BEARING, on with this setting; 0/off drops these
   boxes): the robot lies on the camera ray between views.BOTTOM_RMIN_M and the projected bumper point, so the
   observation is the segment's middle with the segment's uniform spread along the ray.
   Camera fits that fold (views.distortion_ok: the radial model turns back inside the view, which moves robots near
   the view edges by metres) are refitted with the layout's lens prior, then k1 only, then no distortion.
   A view without a usable fit of its own borrows the event's usual fit for that view (views.event_cameras;
   FRC_VIEWS_TRACKER_BORROW, on with this setting; 0/off = that view gives nothing). A fixed spot of a view where the
   detector keeps finding something (views.static_spots) is dropped when the field camera explains under
   STATIC_CLAIMED_MAX of it and its median confidence is under STATIC_CONF_MAX (a fixed object; a robot parked
   against its hub out of the field camera's sight is confident and kept).
2. Claimed observations are dropped (claim): an observation that a field detection of the same frame explains
   (a field detection with conf >= CLAIM_CONF of the same alliance, p >= 0.3, within CLAIM_M, or with a squared
   Mahalanobis distance under CLAIM_CHI2 using both covariances; or of either alliance within CLAIM_ANY_M) adds
   nothing the field camera does not have. What is left is where the views see a robot the field camera does not.
3. View tracklets: the unclaimed observations of each view are linked frame to frame in that view's pixels with the
   tracker's own conservative linker (track.build_tracklets: robots are 60-250 px wide there, so linking is easy and an
   ambiguous link ends the tracklet), every VIEW_STEP-th frame.
4. They join the field tracklets in the stitching (track_milp.solve) as ordinary tracklets: a chain can go field
   tracklet -> view tracklet -> field tracklet, so the join across a gap is decided with what the view saw, and the
   robot keeps observed positions through the gap. Their reward is VIEW_REWARD x a field tracklet's; they never begin
   a chain (no seed) and end one only for the robot whose number was read on them; a view tracklet that runs on the
   same spot as a field tracklet or another view tracklet (median distance over their common frames under PAIR_M) cannot be used together with it (exclusive pairs, as
   track_milp.coincident_pairs for field tracklets). They carry no colour histogram and no appearance cost.
5. Smoothing: the chain's view observations are measurements with their own covariance, gated like field detections.
6. Output: tracks.csv keeps `status` (detected | coasted | absent) exactly as before: a frame placed from a view is
   "coasted" there, with no box. A new last column `pos_state` is written (only with this setting): d = a field
   detection was used, v = seen in an alliance view only (a view observation was used in this frame or the frames
   between two used ones at most VIEW_STEP apart), c = estimated, empty = absent. view_positions.csv lists every view
   observation used (frame, slot, view, box in canonical pixels, field position, conf). The no-show rule and the
   identity sheet count field tracklets only.

Names (FRC_VIEWS_TRACKER_READS=1, off by default; needs FRC_VIEWS_TRACKER on): the reader's end-view crops (identity_endview's
end_scored.csv.gz in work/<match>/identity, scored in the identify stage) with margin >= the run's end margin that
sit on an observation of a view tracklet (same frame, within READ_PX px, same alliance) become automatic reads of that
view tracklet. Today such reads are dropped when the field camera does not see the robot at that moment (end_reads
ties a read to the robot's field detection). They are added after the combined naming rule (field tracklets only), as
bumper evidence; a view tracklet's read is dropped when a tracklet already labelled with the same team overlaps it in
time (hand reads, automatic reads and matcher labels win). Experiment 76: few view tracklets get one (the views' end
crops are mostly of robots the field camera also sees, whose observations are claimed).

Strict mode (experiment 76 part 3; on with FRC_VIEWS_TRACKER, FRC_VIEWS_TRACKER_STRICT=0 = the looser part-2 rules
above). When view evidence is doubtful the robot stays "not seen":
- borrowed fits: pick_borrowed takes the event fit that agrees best with this match's field detections, and
  fit_agreement refuses it unless it passes (BORROW_*); a refused view gives nothing in the match;
- bottom-cut boxes are not used (bearing_enabled is off unless FRC_VIEWS_TRACKER_BEARING=1);
- team_check: end-view reads (margin >= TEAM_MARGIN) on a view tracklet must not name another team of the slot's
  alliance as often as the slot's team; no reads file = every view tracklet dropped;
- bridge_check: a view tracklet whose chain joins two field detections no robot could link (SPEED_CAP) is dropped;
  speed_check: one that makes the robot faster near it than its own top speed without views + SPEED_MARGIN;
- track.run tracks the match with views off first, then in views-on passes that leave out every refused observation
  and the view observations of any robot whose top speed rises by more than SPEED_MARGIN (see track.run).
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

ENV = "FRC_VIEWS_TRACKER"
READS_ENV = "FRC_VIEWS_TRACKER_READS"
BEARING_ENV = "FRC_VIEWS_TRACKER_BEARING"
BORROW_ENV = "FRC_VIEWS_TRACKER_BORROW"
STRICT_ENV = "FRC_VIEWS_TRACKER_STRICT"
CLAIM_CONF = 0.10
CLAIM_M = 1.0
CLAIM_CHI2 = 9.21          # chi-square, 2 degrees of freedom, 99 %
CLAIM_ANY_M = 0.6
VIEW_REWARD = 0.5
PAIR_M = 1.0
KNOWN_M = 3.0             # m between a view tracklet and a field tracklet read as the same team: one robot (88 of 92
                          # such pairs in 64 matches lie below it)
READ_PX = 25.0
STATIC_CLAIMED_MAX = 0.2  # a fixed view spot (views.static_spots) with less than this share claimed and a median
STATIC_CONF_MAX = 0.6     # confidence (all stored rows of the spot) under this is dropped: a robot parked against its
                          # hub, hidden from the field camera, sits there at conf ~0.85 (kept); the fixed objects of
                          # 2026oncmp1 (the blue view's post base, bottom-right corner) 0.16-0.48
CUT_SD = 0.60              # m across the camera's ray for boxes cut by a view's side edge (views.observations cut_sd)
OBS_EXTRA_VAR = 0.07       # m^2 added per axis: floor 0.40 m in all (views.FLOOR_SD 0.30 + this). Measured 19 Dec on 14
                           # Ontario matches: view vs isolated field detection of the same robot, median 0.50 m, 90th
                           # percentile 1.2-1.5 m, so a 0.30 m floor was too sure of itself
# Strict checks (experiment 76 part 3; FRC_VIEWS_TRACKER_STRICT, on with the setting). Thresholds fixed on the
# development moments (parts 1 and 2) before the fresh test sample was drawn (the experiment's PROGRESS.md).
BORROW_PAIR_MAX_M = 2.0    # agreement of a view fit with the field camera: each whole-box view observation in a frame
BORROW_MED_MAX_M = 0.65    # with field detections pairs with the nearest one if within BORROW_PAIR_MAX_M; a borrowed
BORROW_PAIRED_MIN = 0.60   # fit (the best of the event's pool, pick_borrowed) is used only when the median paired
BORROW_N_MIN = 200         # distance is at most BORROW_MED_MAX_M, at least BORROW_PAIRED_MIN of the observations pair
                           # and at least BORROW_N_MIN observations have field detections in their frame. Own fits on
                           # the 222 Ontario matches: median 0.49-0.55 m, 95th percentile 0.67-0.86 m; paired 5th
                           # percentile 0.72-0.75
TEAM_MARGIN = 5.0          # end-view reads (identify stage, end_scored.csv.gz) with at least this margin count
TEAM_FRAMES = 3            # a read sits on a view tracklet: same view, within this many frames of one of its
                           # observations, within max(READ_PX, 0.3 box width) px of it
SPEED_MARGIN = 0.3         # m/s (1 ft/s): a view tracklet whose neighbourhood (SPEED_WINDOW frames either side) makes
SPEED_CAP = 5.5            # the slot faster than its own fastest without views + SPEED_MARGIN, or than SPEED_CAP m/s
SPEED_WINDOW = 15          # (18 ft/s), is dropped and the slot smoothed again (at most SPEED_ROUNDS times)
SPEED_ROUNDS = 3
BRIDGE_TOL_M = 0.5         # a view tracklet bridging two field detections of its chain further apart than
                           # SPEED_CAP x gap + this is a join no robot can make: dropped
SEEN2_U = 0.7              # seen twice: another robot's field detection projects into the view within this x box
                           # widths of the observation's bumper point across ...
SEEN2_W_M = 0.87           # ... at a range from the view camera matching the box: range from the box width with
SEEN2_RMIN, SEEN2_RMAX = 0.6, 1.7   # this robot width (m), the detection's range / it within these
SEEN2_FRAMES = 2           # the other robot's field detection within this many frames
SEEN2_SHARE = 0.5          # a view tracklet with at least this share of its observations explained is dropped whole
ELIM_SHARE = 0.8           # elimination note: both partners detected elsewhere on at least this share of its frames
ELIM_M = 2.0               # ... at least this far from the view position
DETAILS: list = []         # seen_twice's per-observation measures of the last call (track.run writes pass 1's)
DETAIL_COLUMNS = ["slot", "tid", "frame", "row", "view", "colour_other", "du_w", "y_slot", "range_ratio"]
FITS: dict = {}            # strict mode: the camera fit of each view the match uses (set by prepare)
MAX_PASSES = 4             # strict mode: views-on passes before the match is tracked with no view observation
# set by each strict pass of track._run, read by track.run: observations refused by the checks, the view observations
# on each slot, and every view observation of the match
LAST_DROP: frozenset = frozenset()
LAST_SLOT_OBS: dict = {}
LAST_ALL: frozenset = frozenset()


def _flag(name: str) -> bool:
    v = os.environ.get(name, "").strip().lower()
    if v in ("", "0", "off", "false", "no"):
        return False
    if v in ("1", "on", "true", "yes"):
        return True
    raise ValueError(f"{name}={v!r}: use 1/on or 0/off")


def enabled() -> bool:
    """FRC_VIEWS_TRACKER: unset, empty or 1/on = alliance views in the tracker (the default since 22 Dec 2026); 0/off = off."""
    return os.environ.get(ENV, "").strip() == "" or _flag(ENV)


def strict() -> bool:
    """FRC_VIEWS_TRACKER_STRICT (experiment 76 part 3): the strict checks (borrowed fits checked against this match's
    field detections, no placement from a bottom-cut box, a view tracklet's team checked against end-view reads,
    view tracklets dropped where they make a robot too fast). Unset = on (with FRC_VIEWS_TRACKER on); 0/off = the
    part-2 behaviour, for comparison only."""
    return os.environ.get(STRICT_ENV, "").strip() == "" or _flag(STRICT_ENV)


def bearing_enabled() -> bool:
    """FRC_VIEWS_TRACKER_BEARING: robots cut at the bottom of a view kept as a bearing (views.observations bottom_ray).
    Unset = off in strict mode (a bearing alone never places a robot; one that a field detection explains adds
    nothing), on otherwise; 1/on or 0/off overrides."""
    if os.environ.get(BEARING_ENV, "").strip() == "":
        return not strict()
    return _flag(BEARING_ENV)


def borrow_enabled() -> bool:
    """FRC_VIEWS_TRACKER_BORROW: a view whose own camera fit failed uses the event's usual fit for that view
    (views.event_cameras: other matches of the event in the out folder or FRC_VIEWS_CAMERA_POOL). Unset = on (with
    FRC_VIEWS_TRACKER on); 0/off = such a view gives no observations."""
    return os.environ.get(BORROW_ENV, "").strip() == "" or _flag(BORROW_ENV)


def reads_enabled() -> bool:
    """FRC_VIEWS_TRACKER_READS: end-view reads on view tracklets (only with FRC_VIEWS_TRACKER on)."""
    return _flag(READS_ENV)


def claim(obs: pd.DataFrame, d: pd.DataFrame) -> np.ndarray:
    """Boolean mask over obs: True where a field detection of the same frame explains the observation (step 2)."""
    out = np.zeros(len(obs), bool)
    if not len(obs) or not len(d):
        return out
    dd = d[d.conf >= CLAIM_CONF]
    by = dd.groupby("frame").indices
    DF = dd[["fx", "fy"]].to_numpy(float)
    DP = dd.p_red.to_numpy(float)
    DC = dd[["cxx", "cxy", "cyy"]].to_numpy(float)
    OF = obs[["fx", "fy"]].to_numpy(float)
    OC = obs[["cxx", "cxy", "cyy"]].to_numpy(float)
    red = (obs.alliance == "red").to_numpy()
    for j, f in enumerate(obs.frame.to_numpy(int)):
        idx = by.get(int(f))
        if idx is None:
            continue
        v = DF[idx] - OF[j]
        e = np.hypot(v[:, 0], v[:, 1])
        if (e <= CLAIM_ANY_M).any():
            out[j] = True
            continue
        pal = DP[idx] if red[j] else 1.0 - DP[idx]
        same = pal >= 0.3
        if not same.any():
            continue
        a = OC[j, 0] + DC[idx, 0]
        b = OC[j, 1] + DC[idx, 1]
        c = OC[j, 2] + DC[idx, 2]
        det = a * c - b * b
        m2 = (c * v[:, 0] ** 2 - 2 * b * v[:, 0] * v[:, 1] + a * v[:, 1] ** 2) / np.where(det > 1e-12, det, 1e-12)
        if (same & ((e <= CLAIM_M) | (m2 <= CLAIM_CHI2))).any():
            out[j] = True
    return out


def obs_key(view, frame, bx, by) -> tuple:
    """A view observation's identity across the strict mode's two passes."""
    return (str(view), int(frame), round(float(bx), 1), round(float(by), 1))


def prepare(match_id: str, f_lo: int, f_hi: int, d: pd.DataFrame, offset_m: float, log: dict,
            dropk: frozenset | None = None, fmap=None) -> pd.DataFrame | None:
    """Unclaimed view observations as detection rows shaped like track.prepare_detections' output (frame, bx, by,
    x0..y1, conf, alliance, p_red, w, fx, fy, cxx, cxy, cyy) plus view; det_id is set by the caller. None when the
    match has no usable views. fmap: a stalls.FrameMap; observations in its cut (and unseen) frames are left out
    (video frames kept)."""
    from . import views

    vlog: dict = {}
    cams = settled_cameras(match_id, f_lo, f_hi, d, offset_m, log)
    picked = pick_borrowed(match_id, f_lo, f_hi, d, offset_m, log, cams) if strict() and borrow_enabled() else None
    obs = views.observations(match_id, f_lo, f_hi, offset_m, vlog, cut_sd=CUT_SD, bottom_ray=bearing_enabled(),
                             borrow=borrow_enabled(), borrowed=picked, cams=cams)
    log["observations"] = vlog
    if obs is not None and len(obs) and fmap is not None and not fmap.empty:   # broadcast stalls (stalls.py)
        gone = fmap.dropped(obs.frame.to_numpy())
        log["stall_observations_left_out"] = int(gone.sum())
        obs = obs[~gone].reset_index(drop=True)
    if obs is None or not len(obs):
        return None
    if strict():   # every view's agreement with the field camera, logged; a borrowed fit that disagrees is not used
        ag = fit_agreement(obs, d)
        log["fit_agreement"] = ag
        borrowed = vlog.get("borrowed") or {}
        bad = [v for v in borrowed if not ag.get(v, {}).get("pass", False)]
        if bad:
            log["borrowed_fit_refused"] = bad
            obs = obs[~obs.view.isin(bad)].reset_index(drop=True)
            if not len(obs):
                return None
    global FITS
    FITS = {v: c for v, c in views.LAST_CAMS.items() if v in set(obs.view)}
    cl = claim(obs, d)
    log["claimed_by_field_detection"] = int(cl.sum())
    drop = np.zeros(len(obs), bool)
    if "spot" in obs:   # views.static_spots: a fixed spot the field camera almost never explains is not a robot
        sp = obs.spot.to_numpy()
        fixed = []
        for k in np.unique(sp[sp >= 0]):
            m = sp == k
            if cl[m].mean() < STATIC_CLAIMED_MAX and float(obs.spot_conf.to_numpy()[m][0]) < STATIC_CONF_MAX:
                drop |= m
                r = obs[m].iloc[0]
                fixed.append([str(r.view), int(obs.bx[m].median()), int(obs.by[m].median()), int(m.sum()),
                              round(float(cl[m].mean()), 2), round(float(r.spot_conf), 2)])
        log["static_spots_dropped"] = fixed
    if dropk:   # strict mode's second pass: the observations the first pass's checks refused
        gone = np.array([obs_key(*k) in dropk for k in zip(obs.view, obs.frame, obs.bx, obs.by)], bool)
        log["dropped_by_first_pass"] = int((gone & ~cl & ~drop).sum())
        drop |= gone
    o = obs[~cl & ~drop].reset_index(drop=True)
    log["unclaimed"] = int(len(o))
    if not len(o):
        return None
    o["w"] = (o.x1 - o.x0).clip(30, 250)
    o["p_red"] = np.where(o.alliance == "red", 1.0, 0.0)
    o["cxx"] = o.cxx + OBS_EXTRA_VAR
    o["cyy"] = o.cyy + OBS_EXTRA_VAR
    return o.sort_values(["frame", "view", "bx"]).reset_index(drop=True)


def _agree(po: dict, uv: np.ndarray, fr: np.ndarray, offset_m: float, by: dict, DF: np.ndarray) -> tuple:
    """(n, paired share, median paired distance) of view bumper points uv (view pixels) at frames fr under fit po."""
    from . import views
    from .track import shift_from_camera

    xy = views.to_field(po, uv, 0.10)
    if offset_m:
        xy = shift_from_camera(xy, views.camera_xy(po), offset_m)
    e = []
    for f, (x, y) in zip(fr, xy):
        idx = by.get(int(f))
        if idx is not None and np.isfinite(x):
            e.append(float(np.min(np.hypot(DF[idx, 0] - x, DF[idx, 1] - y))))
    e = np.array(e)
    pe = e[e <= BORROW_PAIR_MAX_M]
    return int(len(e)), (float(len(pe) / len(e)) if len(e) else 0.0), (float(np.median(pe)) if len(pe) else float("nan"))


def settled_cameras(match_id: str, f_lo: int, f_hi: int, d: pd.DataFrame, offset_m: float, log: dict) -> dict | None:
    """The match's view_cameras.json with view_tags.settle applied: a fit made with the darkened copy, the other events'
    lens or by location is compared with the field detections and refused (the view then borrows, as without a fit) or
    replaced by the normal picture's own fit when it does not hold (experiment 92). Fits of the normal picture alone
    pass untouched. log["view_fits"]: per view the method and the agreement."""
    from . import view_tags, views
    from .config import out_dir

    lay, cams, p = views.match_views(match_id), views.load_cameras(match_id), out_dir(match_id) / views.DETECTIONS_FILE
    if lay is None or cams is None or not p.exists():
        return cams
    fits = cams["cameras"]
    if all((c or {}).get("method", "normal") == "normal" for c in fits.values()):
        return cams
    vd = pd.read_csv(p)
    vd = vd[(vd.frame >= f_lo) & (vd.frame <= f_hi) & (vd.conf >= views.MIN_CONF)]
    e, pts = views.EDGE_PX, {}
    for v, (x0, y0, x1, y1) in lay["views"].items():
        g = vd[(vd["view"] == v) & (vd.x0 > x0 + e) & (vd.x1 < x1 - e) & (vd.y1 < y1 - e)]
        for mx0, my0, mx1, my1 in lay["masks"]:   # bottom hidden by a graphic: no ground point
            g = g[~((g.y1 >= my0 - e) & (g.y1 <= my1 + e) & (g.y0 < my0) & (g.x1 > mx0) & (g.x0 < mx1))]
        pts[v] = (g.frame.to_numpy(int), g[["bx", "by"]].to_numpy(float) - [x0, y0])
    xy = d[["fx", "fy"]].to_numpy(float)
    field = {int(f): xy[i] for f, i in d.groupby("frame").indices.items()}
    new = view_tags.settle(fits, pts, field, BORROW_N_MIN, offset_m)
    log["view_fits"] = {v: {k: c[k] for k in ("ok", "method", "why", "tried", "agreement", "agreement_normal",
                                              "agreement_new", "tags_located") if k in c} for v, c in new.items() if c}
    return {**cams, "cameras": new}


def pick_borrowed(match_id: str, f_lo: int, f_hi: int, d: pd.DataFrame, offset_m: float, log: dict,
                  cams: dict | None = None) -> dict:
    """Strict mode: for each view without a usable fit of its own, the fit of the event's pool (views.event_camera_pool)
    that puts this match's whole-box view detections nearest the field camera's detections of the same frames (the
    smallest median paired distance among fits pairing at least BORROW_PAIRED_MIN); its agreement is checked again
    in prepare (fit_agreement) before it is used. {} when nothing needs borrowing."""
    from . import views
    from .config import out_dir

    lay = views.match_views(match_id)
    cams = cams if cams is not None else views.load_cameras(match_id)
    p = out_dir(match_id) / views.DETECTIONS_FILE
    if lay is None or cams is None or not p.exists():
        return {}
    need = [v for v in lay["views"] if not (cams["cameras"].get(v) or {}).get("ok")]
    if not need:
        return {}
    pool = views.event_camera_pool(match_id, lay["name"])
    vd = pd.read_csv(p)
    vd = vd[(vd.frame >= f_lo) & (vd.frame <= f_hi) & (vd.conf >= views.MIN_CONF)]
    by = d.groupby("frame").indices
    DF = d[["fx", "fy"]].to_numpy(float)
    out, rep = {}, {}
    for v in need:
        x0, y0, x1, y1 = lay["views"][v]
        e = views.EDGE_PX
        g = vd[(vd.view == v) & (vd.x0 > x0 + e) & (vd.x1 < x1 - e) & (vd.y1 < y1 - e)]
        for mx0, my0, mx1, my1 in lay["masks"]:   # bottom hidden by a graphic: no ground point
            g = g[~((g.y1 >= my0 - e) & (g.y1 <= my1 + e) & (g.y0 < my0) & (g.x1 > mx0) & (g.x0 < mx1))]
        uv = g[["bx", "by"]].to_numpy(float) - [x0, y0]
        fr = g.frame.to_numpy(int)
        best = None
        for m, c in pool.get(v, []):
            n, pr, md = _agree(c, uv, fr, offset_m, by, DF)
            key = (md if pr >= BORROW_PAIRED_MIN and np.isfinite(md) else 99.0, m)
            if best is None or key < best[0]:
                best = (key, m, c, n, pr, md)
        if best is not None:
            out[v] = {**best[2], "borrowed_from": best[1], "borrow_pool": len(pool.get(v, []))}
            rep[v] = {"from": best[1], "pool": len(pool.get(v, [])), "n": best[3], "paired": round(best[4], 3),
                      "med_m": round(best[5], 3) if np.isfinite(best[5]) else None}
    log["borrow_pick"] = rep
    return out


def fit_agreement(obs: pd.DataFrame, d: pd.DataFrame) -> dict:
    """Per view: how well its camera fit puts robots where the field camera sees them in this match. Each observation
    (whole boxes only) in a frame with field detections is paired with the nearest one (either alliance);
    n = such observations, paired = share within BORROW_PAIR_MAX_M, med_m = median distance of the paired ones.
    pass: n >= BORROW_N_MIN, paired >= BORROW_PAIRED_MIN and med_m <= BORROW_MED_MAX_M. A fit borrowed from another
    match of a view framed differently (2026oncmp2_qm2's red view) puts robots metres from the field camera's."""
    out: dict = {}
    if not len(obs):
        return out
    by = d.groupby("frame").indices
    DF = d[["fx", "fy"]].to_numpy(float)
    keep = np.ones(len(obs), bool)   # whole boxes only: cut ones sit off the robot's centre by design
    for c in ("cut", "cut_bottom"):
        if c in obs:
            keep &= ~obs[c].to_numpy(bool)
    for v in sorted(obs.view.unique()):
        m = (obs.view == v).to_numpy() & keep
        e = []
        for f, x, y in zip(obs.frame.to_numpy(int)[m], obs.fx.to_numpy(float)[m], obs.fy.to_numpy(float)[m]):
            idx = by.get(int(f))
            if idx is not None:
                e.append(float(np.min(np.hypot(DF[idx, 0] - x, DF[idx, 1] - y))))
        e = np.array(e)
        n = int(len(e))
        pe = e[e <= BORROW_PAIR_MAX_M]
        share = float(len(pe) / n) if n else 0.0
        med = float(np.median(pe)) if len(pe) else float("nan")
        out[v] = {"n": n, "paired": round(share, 3), "med_m": round(med, 3) if len(pe) else None,
                  "pass": bool(n >= BORROW_N_MIN and share >= BORROW_PAIRED_MIN and len(pe) and med <= BORROW_MED_MAX_M)}
    return out


def load_end_reads(match_id: str, m_start: int, m_end: int) -> pd.DataFrame | None:
    """The identify stage's scored end-view crops (end_scored.csv.gz) in the match period with margin >= TEAM_MARGIN;
    None when the file is missing (the match had no end-view reads)."""
    from .config import work_dir
    from .identity_weak import effective

    p = work_dir(match_id, "identity") / "end_scored.csv.gz"
    if not p.exists():
        return None
    sc = effective(pd.read_csv(p, usecols=lambda c: c in ("frame", "view", "bx", "by", "x0", "x1", "alliance", "pred", "margin",
                                                          "left_out", "counts_as")))
    if "left_out" in sc:   # identity_endview.side_checks: the number may not be this robot's
        sc = sc[~sc.left_out.isin(["partner", "graphic"])].drop(columns="left_out")
    return sc[(sc.frame >= m_start) & (sc.frame <= m_end) & (sc.margin >= TEAM_MARGIN)].reset_index(drop=True)


def team_check(sc: pd.DataFrame | None, pieces: dict, dv: pd.DataFrame, slot_team: dict, teams: dict, log: dict) -> set:
    """View tracklets whose team is contradicted by end-view bumper reads (strict mode). pieces: slot -> {tid: [(frame,
    dv row)]} of the view tracklets on the slot's chain. A read on a piece (same view, within TEAM_FRAMES frames and
    max(READ_PX, 0.3 box width) px of one of its observations) of a team of the slot's alliance counts for that team.
    A piece is dropped when a read names another team of its alliance and the slot's own team has no more reads
    on it than that team. No end-view reads at all (file missing): every piece is dropped (cannot be checked)."""
    out: set = set()
    rep = {"no_reads_file": sc is None, "pieces": 0, "with_reads": 0, "contradicted": [], "unchecked_dropped": 0}
    team_al = {int(t): al for al in teams for t in teams[al]}
    if sc is not None:
        from .side_views import base   # "blue2" (a second camera stretch) is the blue view; stages count their own stretches

        S = {v: g for v, g in sc.groupby(sc["view"].astype(str).map(base))}
    OB = dv[["bx", "by"]].to_numpy(float)
    W = (dv.x1 - dv.x0).to_numpy(float)
    VW = dv.view.to_numpy()
    for slot, pcs in pieces.items():
        team = slot_team.get(slot)
        al = "red" if slot[0] == "R" else "blue"
        for tid, obs in pcs.items():
            rep["pieces"] += 1
            if sc is None:
                out.add(tid)
                rep["unchecked_dropped"] += 1
                continue
            votes: dict = {}
            fr = np.array([f for f, _ in obs], int)
            js = np.array([j for _, j in obs], int)
            g = S.get(base(str(VW[js[0]])))
            if g is None:
                continue
            g = g[(g.frame >= fr.min() - TEAM_FRAMES) & (g.frame <= fr.max() + TEAM_FRAMES)]
            for r in g.itertuples():
                k = int(np.argmin(np.abs(fr - r.frame)))
                if abs(int(fr[k]) - int(r.frame)) > TEAM_FRAMES:
                    continue
                j = js[k]
                if np.hypot(OB[j, 0] - r.bx, OB[j, 1] - r.by) > max(READ_PX, 0.3 * W[j]):
                    continue
                tm = int(r.pred)
                if team_al.get(tm) != al:
                    continue
                votes[tm] = votes.get(tm, 0) + 1
            if not votes:
                continue
            rep["with_reads"] += 1
            own = votes.get(int(team), 0) if team is not None else 0
            other = max((n for tm, n in votes.items() if tm != team), default=0)
            if other >= 1 and own <= other:
                out.add(tid)
                rep["contradicted"].append([slot, int(tid), {str(k): v for k, v in votes.items()}])
    log.update(rep)
    return out


def by_frame(path: list, tracks: list, n_field: int, n_det: int, dets: dict) -> dict:
    """{frame: dv row} of the view tracklets on a slot's chain. Pieces of a chain may share frames (track_milp.Relax): in a frame of dets, the field
    camera's detections of the chain, the view's box is left out, as the field camera places a robot better."""
    return {f: i - n_det for tid in path if tid >= n_field for i, f in zip(tracks[tid]["dets"], tracks[tid]["frames"]) if f not in dets}


def forget(obs: list, vdets: dict, meas: dict | None = None, tied=()) -> set:
    """Take a refused view tracklet's observations [(frame, dv row)] out of by_frame()'s table and the slot's measured places, but nothing that
    the field camera, another piece or a tied view box has at its frames. -> the dv rows refused."""
    for f, j in obs:
        if vdets.get(f) == j:
            del vdets[f]
            if meas is not None and f not in tied:
                meas.pop(f, None)
    return {j for _, j in obs}


def seen_twice(pieces: dict, dv: pd.DataFrame, slot_dets: dict, d: pd.DataFrame, fits: dict, lay: dict | None,
               log: dict) -> tuple[set, set]:
    """Strict mode: view observations that are another robot seen twice. A view observation placed on slot X is
    explained by robot Y (any other slot, either alliance) when Y has a field detection within SEEN2_FRAMES frames
    that, projected into that view with the view's fit, lies within SEEN2_U box widths of the observation's bumper
    point across, at a range from the view camera that matches the box: Y's range over the range implied by the box
    width (a SEEN2_W_M wide robot) within [SEEN2_RMIN, SEEN2_RMAX]. Across the line of sight a view is sharp; along it,
    the box's ground point is not (a vertical pixel test or a field-distance test with the view's long covariance
    explained right placements too), so depth comes from the box size. An observation whose bumper colour is the other
    alliance's is explained by that alone. Such an observation can support Y; it cannot place X. A view tracklet with
    SEEN2_SHARE or more of its observations explained is dropped whole; otherwise only the explained observations are
    refused.
    Returns (tracklets dropped, dv rows refused). log: counts, the dropped tracklets, and the elimination note (a kept
    tracklet during which both alliance partners of X have field detections at least ELIM_M away on ELIM_SHARE of its
    frames: supporting evidence only, nothing is decided on it)."""
    from . import views
    from .identity_endview import project

    gone, refused = set(), set()
    rows, elim = [], []
    DETAILS.clear()
    if dv is None or not len(dv):
        return gone, refused
    DF = d[["fx", "fy"]].to_numpy(float)
    det_at = {s: (np.array(sorted(fd), int), fd) for s, fd in slot_dets.items() if fd}
    n_col = n_px = 0

    def near_det(s, f):
        fs, fd = det_at.get(s, (None, None))
        if fs is None or not len(fs):
            return None
        k = int(np.searchsorted(fs, f))
        best = None
        for q in (k - 1, k):
            if 0 <= q < len(fs) and abs(int(fs[q]) - f) <= SEEN2_FRAMES and (best is None or abs(int(fs[q]) - f) <
                                                                              abs(best - f)):
                best = int(fs[q])
        return None if best is None else fd[best]

    for slot, pcs in pieces.items():
        al = "red" if slot[0] == "R" else "blue"
        others = [s for s in det_at if s != slot]
        partners = [s for s in det_at if s != slot and s[0] == slot[0]]
        for tid, obs in pcs.items():
            expl = []
            for f, j in obs:
                r = dv.iloc[j]
                why = None
                colour = str(r.alliance) in ("red", "blue") and str(r.alliance) != al
                po = fits.get(r.view)
                w = max(float(r.x1 - r.x0), 1.0)
                best, ys, best_ratio = np.inf, "", np.nan
                if po is not None and lay is not None:
                    x0, y0 = lay["views"][r.view][:2]
                    cxy = views.camera_xy(po)
                    r_w = float(po["K"][0][0]) * SEEN2_W_M / w   # the box's range from its width
                    for s in others:
                        i = near_det(s, int(f))
                        if i is None:
                            continue
                        uv, front = project(po, np.array([[DF[i, 0], DF[i, 1], 0.10]]))
                        if not front[0]:
                            continue
                        du = abs(uv[0, 0] + x0 - r.bx) / w
                        ratio = float(np.hypot(*(DF[i] - cxy))) / r_w
                        ok = SEEN2_RMIN <= ratio <= SEEN2_RMAX
                        if ok and du < best:
                            best, ys, best_ratio = du, s, ratio
                if colour:
                    why = "colour"
                elif best <= SEEN2_U:
                    why = f"px:{ys}"
                DETAILS.append((slot, int(tid), int(f), int(j), str(r.view), bool(colour), round(float(best), 3), ys,
                                round(float(best_ratio), 3)))
                if why:
                    expl.append((j, why))
                    n_col += why == "colour"
                    n_px += why.startswith("px")
            share = len(expl) / max(len(obs), 1)
            if expl and share >= SEEN2_SHARE:
                gone.add(tid)
                refused |= {j for _, j in obs}
                rows.append([slot, int(tid), len(obs), len(expl), sorted({w for _, w in expl})[:4]])
            elif expl:
                refused |= {j for j, _ in expl}
                rows.append([slot, int(tid), len(obs), len(expl), "observations only"])
            else:   # kept: are both alliance partners seen by the field camera elsewhere meanwhile? (note only)
                fr = [int(f) for f, _ in obs]
                if len(partners) == 2 and fr:
                    ok = 0
                    for f, j in obs:
                        r = dv.iloc[j]
                        ii = [near_det(s, int(f)) for s in partners]
                        ok += all(i is not None and np.hypot(*(DF[i] - [r.fx, r.fy])) >= ELIM_M for i in ii)
                    if ok / len(obs) >= ELIM_SHARE:
                        elim.append([slot, int(tid), len(obs)])
    log.update(explained_colour=n_col, explained_px=n_px, tracklets_dropped=len(gone),
               observations_refused=len(refused), refused=rows[:60], partners_elsewhere_tracklets=len(elim),
               kept_tracklets=sum(len(p) for p in pieces.values()) - len(gone))
    return gone, refused


def bridge_check(pieces: dict, slot_dets: dict, F: np.ndarray, fps: float, log: list) -> set:
    """View tracklets (strict mode) whose chain joins two field detections (the last before the tracklet, the first
    after it) further apart than SPEED_CAP x the time between them + BRIDGE_TOL_M: a join no robot can make."""
    out: set = set()
    for slot, pcs in pieces.items():
        fs = np.array(sorted(slot_dets.get(slot, {})), int)
        if not len(fs):
            continue
        for tid, obs in pcs.items():
            a, b = min(f for f, _ in obs), max(f for f, _ in obs)
            k0 = int(np.searchsorted(fs, a)) - 1
            k1 = int(np.searchsorted(fs, b, side="right"))
            if k0 < 0 or k1 >= len(fs):
                continue
            f0, f1 = int(fs[k0]), int(fs[k1])
            i0, i1 = slot_dets[slot][f0], slot_dets[slot][f1]
            dist = float(np.hypot(*(F[i1] - F[i0])))
            dt = (f1 - f0) / fps
            if dist > SPEED_CAP * dt + BRIDGE_TOL_M:
                out.add(tid)
                log.append([slot, int(tid), f0, f1, round(dist, 2), round(dt, 2)])
    return out


def speed_check(frames: np.ndarray, XS: dict, X0: dict, pieces: dict, a: int, b: int, log: list) -> set:
    """View tracklets (strict mode) near which the slot moves faster than without views + SPEED_MARGIN, or faster than
    SPEED_CAP: a view placement that does not fit the field detections next to it. XS: slot -> smoothed states with
    views; X0: slot -> without views; pieces: slot -> {tid: [(frame, dv row)]}; a, b: match period (frames)."""
    out: set = set()
    inm = (frames >= a) & (frames <= b)
    for slot, pcs in pieces.items():
        if not pcs or slot not in XS:
            continue
        sp = np.hypot(XS[slot][:, 2], XS[slot][:, 3])
        s0 = np.hypot(X0[slot][:, 2], X0[slot][:, 3])
        lim = min(float(np.nanmax(np.where(inm, s0, np.nan))) + SPEED_MARGIN, SPEED_CAP) if inm.any() else SPEED_CAP
        for tid, obs in pcs.items():
            fr = [f for f, _ in obs]
            w = inm & (frames >= min(fr) - SPEED_WINDOW) & (frames <= max(fr) + SPEED_WINDOW)
            if w.any() and float(np.nanmax(sp[w])) > lim:
                out.add(tid)
                log.append([slot, int(tid), round(float(np.nanmax(sp[w])), 2), round(lim, 2)])
    return out


def tracklets(o: pd.DataFrame, offset: int) -> list[dict]:
    """View tracklets (step 3), per view, with detection indices offset by `offset` (their rows' place after the
    field detections in the combined table)."""
    from .track import build_tracklets

    out = []
    for v in sorted(o.view.unique()):
        idx = np.nonzero((o.view == v).to_numpy())[0]
        sub = o.iloc[idx].reset_index(drop=True)
        for t in build_tracklets(sub):
            out.append({"dets": [int(idx[i]) + offset for i in t["dets"]], "frames": list(t["frames"]), "view": v})
    out.sort(key=lambda t: (t["frames"][0], t["dets"][0]))
    return out


def exclusive_pairs(tracks: list[dict], n_field: int, D: pd.DataFrame) -> list[tuple[int, int]]:
    """(i, j) of a view tracklet and a field or view tracklet overlapping in time whose positions over their common
    frames lie within PAIR_M (median): the same robot twice, so at most one of them can be used."""
    F = D[["fx", "fy"]].to_numpy(float)
    fmap = [dict(zip(t["frames"], t["dets"])) for t in tracks]
    f0 = np.array([t["frames"][0] for t in tracks])
    f1 = np.array([t["frames"][-1] for t in tracks])
    pairs = []
    for a in range(n_field, len(tracks)):
        for b in np.nonzero((f0 <= f1[a]) & (f1 >= f0[a]))[0]:
            b = int(b)
            if b == a or (b >= n_field and b < a):
                continue
            fa, fb = fmap[a], fmap[b]
            common = [f for f in fa if f in fb]
            if not common:
                continue
            ia = np.array([fa[f] for f in common])
            ib = np.array([fb[f] for f in common])
            if float(np.median(np.hypot(*(F[ia] - F[ib]).T))) < PAIR_M:
                pairs.append((min(a, b), max(a, b)))
    return sorted(set(pairs))


def known(tracks: list[dict], n_field: int, D: pd.DataFrame, read_team: dict, weight: dict) -> set[int]:
    """View tracklets read as the team that a field tracklet with at least as much read weight has within KNOWN_M of them (median over
    their common frames): one robot, put down a little off by the view's camera fit, so its number is no second piece of evidence."""
    F = D[["fx", "fy"]].to_numpy(float)
    by: dict = {}
    for i, tm in read_team.items():
        if i < n_field:
            by.setdefault(tm, []).append(dict(zip(tracks[i]["frames"], tracks[i]["dets"])) | {"id": i})
    out = set()
    for v, tm in read_team.items():
        if v < n_field:
            continue
        at = dict(zip(tracks[v]["frames"], tracks[v]["dets"]))
        for b in by.get(tm, ()):
            common = [f for f in at if f in b]
            if common and weight.get(b["id"], 1.0) >= weight.get(v, 1.0) and \
                    np.median(np.hypot(*(F[[at[f] for f in common]] - F[[b[f] for f in common]]).T)) < KNOWN_M:
                out.add(int(v))
    return out


def summarise(tl: pd.DataFrame, n_field: int) -> pd.DataFrame:
    """View tracklets in the tracklet table: reward x VIEW_REWARD, no seed (never begin a chain; end one only for the robot whose
    number was read on them: track_milp.Relax.ends)."""
    tl = tl.copy()
    v = tl.tid >= n_field
    tl.loc[v, "sumc"] = tl.loc[v, "sumc"] * VIEW_REWARD
    tl.loc[v, "nseed"] = 0
    return tl


def fill(view_k: np.ndarray, field_k: np.ndarray, n: int, step: int) -> np.ndarray:
    """Frames shown as seen in a view: those with a used view observation, and frames between two used view observations
    at most `step` frames apart that have no used field detection."""
    out = np.zeros(n, bool)
    if not len(view_k):
        return out
    out[view_k] = True
    vk = np.sort(view_k)
    for a, b in zip(vk[:-1], vk[1:]):
        if 1 < b - a <= step:
            seg = np.arange(a + 1, b)
            out[seg[~field_k[seg]]] = True
    out[field_k] = False
    return out


def view_boxes(v_frames, obs: list[tuple]) -> list[tuple]:
    """Where a robot is visible in an alliance view on each of its `v` frames (pos_state "v"): one (view, x0, y0, x1, y1)
    per frame of v_frames, in order. obs: that robot's used view observations (view_positions.csv rows of its slot) as
    (frame, view, x0, y0, x1, y1). A frame with an observation takes its box; a frame between two observations (fill:
    at most VIEW_STEP frames apart) takes the box interpolated linearly between them when both are in the same view,
    else the nearer one's (the earlier on a tie); a frame with an observation on one side only takes that one.
    A v frame with no observation at all (should not happen) gets None. Boxes in the pixels obs has them in."""
    ob = sorted((int(f), v, float(a), float(b), float(c), float(d)) for f, v, a, b, c, d in obs)
    fr = np.array([o[0] for o in ob], int)
    out = []
    for f in v_frames:
        f = int(f)
        k = int(np.searchsorted(fr, f, side="right")) - 1   # last observation at or before f
        lo = ob[k] if k >= 0 else None
        hi = ob[k + 1] if k + 1 < len(ob) else None
        if lo is not None and lo[0] == f:
            out.append(lo[1:])
        elif lo is not None and hi is not None and lo[1] == hi[1]:
            w = (f - lo[0]) / (hi[0] - lo[0])
            out.append((lo[1],) + tuple(lo[j] + w * (hi[j] - lo[j]) for j in range(2, 6)))
        elif lo is not None and hi is not None:
            out.append((lo if f - lo[0] <= hi[0] - f else hi)[1:])
        elif lo is not None or hi is not None:
            out.append((lo or hi)[1:])
        else:
            out.append(None)
    return out


def end_view_reads(match_id: str, o: pd.DataFrame, vtracks: list[dict], n_field: int, teams: dict,
                   margin: float, log: dict, det_offset: int | None = None, fmap=None) -> dict:
    """{view tracklet id: team} from the identify stage's scored end-view crops (module docstring), and counts.
    n_field: the first view tracklet's id (the number of field tracklets); det_offset: the number added to view rows'
    indices in the tracklets' dets (tracklets(o, offset): the number of field detections; None = n_field)."""
    det_offset = n_field if det_offset is None else det_offset
    from .config import work_dir
    from .identity_weak import effective

    p = work_dir(match_id, "identity") / "end_scored.csv.gz"
    if not p.exists():
        log["skipped"] = f"{p.name} missing (identify stage's end views not run or not kept)"
        return {}
    sc = effective(pd.read_csv(p))
    if "left_out" in sc:
        sc = sc[sc.left_out.isna() | (sc.left_out == "")]
    sc = sc[sc.margin >= margin]
    if fmap is not None and not fmap.empty:   # broadcast stalls: no crops of cut frames; frames as the tracklets' (match)
        sc = fmap.to_match_rows(sc)
    team_al = {int(t): al for al in teams for t in teams[al]}
    log["end_crops_at_margin"] = int(len(sc))
    pos = {}
    for k, t in enumerate(vtracks):
        for i, f in zip(t["dets"], t["frames"]):
            pos.setdefault(int(f), []).append((n_field + k, i - det_offset))
    OB = o[["bx", "by", "w"]].to_numpy(float)
    lab: dict[int, set] = {}
    n_hit = 0
    for r in sc.itertuples():
        cand = pos.get(int(r.frame))
        tm = int(r.pred)
        if not cand or team_al.get(tm) != r.alliance:
            continue
        best = None
        for tid, j in cand:
            if o.alliance.iat[j] != r.alliance:
                continue
            dd = float(np.hypot(OB[j, 0] - r.bx, OB[j, 1] - r.by))
            if dd <= max(READ_PX, 0.3 * OB[j, 2]) and (best is None or dd < best[0]):
                best = (dd, tid)
        if best is None:
            continue
        n_hit += 1
        lab.setdefault(best[1], set()).add(tm)
    out = {t: next(iter(v)) for t, v in lab.items() if len(v) == 1}
    log.update(end_crops_on_view_tracklets=n_hit, view_tracklets_labelled=len(out),
               view_tracklets_conflicting=sorted(int(t) for t, v in lab.items() if len(v) > 1))
    return out
