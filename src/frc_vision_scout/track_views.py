"""Alliance views inside the tracker (OPT-IN: FRC_VIEWS_TRACKER=1; off = nothing changes; experiment 76).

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
   or end a chain (no seed); a view tracklet that runs on the same spot as a field tracklet or another view tracklet
   (median distance over their common frames under PAIR_M) cannot be used together with it (exclusive pairs, as
   track_milp.coincident_pairs for field tracklets). They carry no colour histogram and no appearance cost.
5. Smoothing: the chain's view observations are measurements with their own covariance, gated like field detections.
6. Output: tracks.csv keeps `status` (detected | coasted | absent) exactly as before: a frame placed from a view is
   "coasted" there, with no box. A new last column `pos_state` is written (only with this setting): d = a field
   detection was used, v = seen in an alliance view only (a view observation was used in this frame or the frames
   between two used ones at most VIEW_STEP apart), c = estimated, empty = absent. view_positions.csv lists every view
   observation used (frame, slot, view, box in canonical pixels, field position, conf). The no-show rule and the
   identity sheet count field tracklets only.

Names (FRC_VIEWS_TRACKER_READS=1, needs FRC_VIEWS_TRACKER=1): the reader's end-view crops (identity_endview's
end_scored.csv.gz in work/<match>/identity, scored in the identify stage) with margin >= the run's end margin that
sit on an observation of a view tracklet (same frame, within READ_PX px, same alliance) become automatic reads of that
view tracklet. Today such reads are dropped when the field camera does not see the robot at that moment (end_reads
ties a read to the robot's field detection). They are added after the combined naming rule (field tracklets only), as
bumper evidence; a view tracklet's read is dropped when a tracklet already labelled with the same team overlaps it in
time (hand reads, automatic reads and matcher labels win). Experiment 76: few view tracklets get one (the views' end
crops are mostly of robots the field camera also sees, whose observations are claimed).
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

ENV = "FRC_VIEWS_TRACKER"
READS_ENV = "FRC_VIEWS_TRACKER_READS"
BEARING_ENV = "FRC_VIEWS_TRACKER_BEARING"
BORROW_ENV = "FRC_VIEWS_TRACKER_BORROW"
CLAIM_CONF = 0.10
CLAIM_M = 1.0
CLAIM_CHI2 = 9.21          # chi-square, 2 degrees of freedom, 99 %
CLAIM_ANY_M = 0.6
VIEW_REWARD = 0.5
PAIR_M = 1.0
READ_PX = 25.0
STATIC_CLAIMED_MAX = 0.2  # a fixed view spot (views.static_spots) with less than this share claimed and a median
STATIC_CONF_MAX = 0.6     # confidence (all stored rows of the spot) under this is dropped: a robot parked against its
                          # hub, hidden from the field camera, sits there at conf ~0.85 (kept); the fixed objects of
                          # 2026oncmp1 (the blue view's post base, bottom-right corner) 0.16-0.48
CUT_SD = 0.60              # m across the camera's ray for boxes cut by a view's side edge (views.observations cut_sd)
OBS_EXTRA_VAR = 0.07       # m^2 added per axis: floor 0.40 m in all (views.FLOOR_SD 0.30 + this). Measured 19 Dec on 14
                           # Ontario matches: view vs isolated field detection of the same robot, median 0.50 m, 90th
                           # percentile 1.2-1.5 m, so a 0.30 m floor was too sure of itself


def _flag(name: str) -> bool:
    v = os.environ.get(name, "").strip().lower()
    if v in ("", "0", "off", "false", "no"):
        return False
    if v in ("1", "on", "true", "yes"):
        return True
    raise ValueError(f"{name}={v!r}: use 1/on or 0/off")


def enabled() -> bool:
    """FRC_VIEWS_TRACKER: 1/on = alliance views in the tracker; unset, empty, 0/off = off (the default)."""
    return _flag(ENV)


def bearing_enabled() -> bool:
    """FRC_VIEWS_TRACKER_BEARING: robots cut at the bottom of a view kept as a bearing (views.observations bottom_ray).
    Unset = on (with FRC_VIEWS_TRACKER on); 0/off = such boxes are dropped."""
    return os.environ.get(BEARING_ENV, "").strip() == "" or _flag(BEARING_ENV)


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


def prepare(match_id: str, f_lo: int, f_hi: int, d: pd.DataFrame, offset_m: float, log: dict) -> pd.DataFrame | None:
    """Unclaimed view observations as detection rows shaped like track.prepare_detections' output (frame, bx, by,
    x0..y1, conf, alliance, p_red, w, fx, fy, cxx, cxy, cyy) plus view; det_id is set by the caller. None when the
    match has no usable views."""
    from . import views

    vlog: dict = {}
    obs = views.observations(match_id, f_lo, f_hi, offset_m, vlog, cut_sd=CUT_SD, bottom_ray=bearing_enabled(),
                             borrow=borrow_enabled())
    log["observations"] = vlog
    if obs is None or not len(obs):
        return None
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
    o = obs[~cl & ~drop].reset_index(drop=True)
    log["unclaimed"] = int(len(o))
    if not len(o):
        return None
    o["w"] = (o.x1 - o.x0).clip(30, 250)
    o["p_red"] = np.where(o.alliance == "red", 1.0, 0.0)
    o["cxx"] = o.cxx + OBS_EXTRA_VAR
    o["cyy"] = o.cyy + OBS_EXTRA_VAR
    return o.sort_values(["frame", "view", "bx"]).reset_index(drop=True)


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


def summarise(tl: pd.DataFrame, n_field: int) -> pd.DataFrame:
    """View tracklets in the tracklet table: reward x VIEW_REWARD, no seed (never begin or end a chain)."""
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
    A v frame with no observation at all (should not happen) gets None. Boxes in canonical-frame pixels, which are the
    broadcast video's own 1920x1080 pixels in the alliance views (layout.normalise moves only the field window)."""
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
                   margin: float, log: dict, det_offset: int | None = None) -> dict:
    """{view tracklet id: team} from the identify stage's scored end-view crops (module docstring), and counts.
    n_field: the first view tracklet's id (the number of field tracklets); det_offset: the number added to view rows'
    indices in the tracklets' dets (tracklets(o, offset): the number of field detections; None = n_field)."""
    det_offset = n_field if det_offset is None else det_offset
    from .config import work_dir

    p = work_dir(match_id, "identity") / "end_scored.csv.gz"
    if not p.exists():
        log["skipped"] = f"{p.name} missing (identify stage's end views not run or not kept)"
        return {}
    sc = pd.read_csv(p)
    sc = sc[sc.margin >= margin]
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
