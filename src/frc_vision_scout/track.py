"""Robot tracker: per-frame detections -> six continuous robot tracks in field metres.

    uv run python -m frc_vision_scout.track --match qm31

Writes into data/out/<match>/:
  tracks.csv          six rows per frame (R1,R2,R3,B1,B2,B3) from the match start (frame 0 when the video starts
                      later) to the last frame before the buzzer (match_window.py's window, rule match_time_v1)
  identities.json     slot -> team, how it was established, evidence
  identity_sheet.png  contact sheet of robot crops per slot (for a person to check identities)
  robot_summary.csv   distance / speed / zone time per robot, with detected coverage
  track_report.json   verification numbers
API: load_tracks(match_id) -> DataFrame

tracks.csv columns (contract, do not rename):
  frame, t, slot, team, alliance, x_m, y_m, vx_mps, vy_mps, speed_mps, u_px, v_px,
  x0, y0, x1, y1, det_conf, status, zone
  x_m,y_m = smoothed robot centre (WPILib blue-origin field metres); u_px,v_px = that point
  projected into the image at bumper height; x0..y1,det_conf = the detection assigned to this
  robot in this frame (empty when none); status = detected | coasted | absent.
  absent (track_noshow.py): the team did not play this match (no-show rule); its six-rows-per-frame rows are kept
  with the team number and no position, speed, box or zone.

Method (offline, closed world: exactly 3 red + 3 blue robots)
  1. Detections: bumper point (bx,by) mapped to field metres on the plane z = BUMPER_H, then moved
     POSITION_OFFSET_M along the floor directly away from the camera (the detector's point sits on the
     near side of the robot, not at its centre; setting FRC_POSITION_OFFSET_M, 0 = off; see
     position_offset_m). Points off the carpet (robot centre cannot be within ~0.3 m of a wall) are dropped.
     Same-robot duplicates are merged per frame; a robot boxed as both red and blue becomes one
     detection with a soft alliance probability p_red. Fixed-pixel low-confidence false positives
     (a pixel cell firing in many match frames with low confidence) are removed.
  2. Tracklets: conservative frame-to-frame linking in pixel space (gate scales with box size and
     gap), alliance-agnostic but with a colour-mismatch cost; a link is refused when it is
     ambiguous (another plausible candidate), so tracklets end where robots meet. When robots
     overlap the detector often draws one box around both and a tracklet runs straight through the
     meeting; such tracklets are cut where another same-alliance tracklet starts or ends next to
     them (split_at_events: a merge or an emerge), so no tracklet carries two identities.
  3. Stitching (track_milp.py): one integer program over all tracklets with one chain per robot
     (3 red + 3 blue, each tied to a team number): reward = confidence-weighted length x alliance
     probability^2, link cost = physically gated distance/time, plus a team-appearance cost (colour
     histogram vs. each team's reference from bumper-read tracklets). Bumper reads are hard
     constraints (a tracklet with a read of team T can only belong to T). Two tracklets on the same
     spot at the same time cannot both be used. Only tracklets containing >= SEED_MIN_N detections
     with conf >= SEED_CONF may begin or end a chain; low-confidence tracklets can only sit between
     two links (they extend or fill, never start or end a track). Candidate links are ranked per
     alliance (each tracklet keeps its K cheapest links to tracklets of its own alliance).
  4. Smoothing: constant-velocity Kalman filter + RTS smoother in field metres per slot, with a
     per-detection measurement covariance propagated from pixel noise through the calibration
     Jacobian (the far half of the field has ~4x worse resolution in y than in x). Innovation
     outliers are dropped. Frames without an assigned detection are status 'coasted'; while
     coasting the process noise is GAP_Q x larger (an unseen robot can turn). Coasted frames that break a physical
     constraint get a pseudo-measurement and the slot is re-smoothed (constraint_pseudo): a bumper
     point inside a hub is moved to the hub's far/left/right edge (hidden behind it), and a robot
     centre within SEP_MIN of another robot is moved out to SEP_TARGET.
  5. Identity: team numbers read by eye on enlarged bumper crops, stored as pixel-anchored reads
     in the INPUT file data/out/<match>/bumper_reads.json (frame, u, v, team; see that file's _doc
     and track_identity.py). They constrain step 3, so a slot's team is the team of its chain.
     Without the file the tracker still runs and leaves every team empty (slots are then only
     "a red robot" / "a blue robot"). data/out/<match>/identities_override.json ({"R1": 1114, ...})
     overrides everything. Opt-in (FRC_IDENTITY_AUTO=1 or run(auto_identity=True)): automatic reads from
     data/out/<match>/auto_reads.json (identity.py) are added as further constraints, hand reads winning where
     both exist (merge_auto_reads); slots still unnamed get a vote fill, and identity.json records how each slot
     was named and whether the alliance needs a person (track_identity.py). With automatic identity on, the
     appearance cost asks for stronger evidence before it gives a tracklet to a team that has no read
     (team_appearance_cost unread="q95", FRC_IDENTITY_APP): only tracklets less like a read team's reference than
     95 % of read-labelled tracklets are like their own (was 75 %, which let ordinary variation pull an unread
     team's chain onto another robot: 2026onham_qm22, identity_build/swapfix_results.txt). Off: unchanged.

Inputs: data/out/<match>/{detections.csv, calibration.json, overlay_summary.json} (other modules),
data/out/<match>/bumper_reads.json (person, optional), identities_override.json (person, optional),
data/out/<match>/identity_review.json (person, optional: eye verdicts, only used by the report),
data/work/<match>/detect/eval_labels.json (hand labels, only used by the report).
Caches in data/work/<match>/track/ (rebuilt automatically when missing, sequential decode, no video
held in memory): appearance.npz (every 2nd frame of the tracked window, versioned; a cache decoded from before
frame 0 is recomputed, see track_appearance.cache_misnumbered); last_run.json holds the previous run's fingerprint
for the determinism check. end_frame.json (the end search after the buzzer, before 18 Dec 2026) is no longer read
or written.

Tracked window (track_window, since 18 Dec 2026, experiments 61 and 63): from PRE_FRAMES (2 s) before the match
start, but never before frame 0, to the last match frame, min(match_end, video frames) - 1 (match_window.py).
The 2 s lead-in is used for stitching and slot order only (robots standing at their start positions); no row of
tracks.csv is written before the match start. Nothing after the buzzer is tracked: until 18 Dec 2026 the tracker ran
on until people walked onto the field (up to 20 s, find_end_frame), and a lead-in that started before frame 0 cut
every appearance feature of the match from the wrong frame.

BUMPER_H = 0.10 m: FRC bumpers are about 5 in (0.13 m) tall and ride roughly 0.5-1.5 in above the
carpet (BUMPER ZONE rules), so the centre of the bumper band is at about 0.09-0.11 m.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .config import out_dir, work_dir
from . import config as cfg
from . import names_again
from . import native
from . import timing as TM
from . import track_gaps as TG
from .detect import load_detections, other_camera_frames
from .field import FIELD_LENGTH, FIELD_WIDTH, load_calibration, zone_of
from .overlay import load_summary
from .version import RESULTS

BUMPER_H = 0.10
# The detector's bumper point is not the robot's centre: it sits toward the camera (it was taught from labels placed
# on the part of the bumper ring that can be seen, which is the near side). Every detection's floor position is
# therefore moved this far along the floor, directly away from the camera's ground point, before anything else uses
# it. Measured 14 Dec 2026 (experiments 33 and 38): 0.24 to 0.30 m on four simulated matches with exact truth, and
# about 0.19 m on real video (near-trench passages and end-camera pairs, 9 venues). The default is deliberately a
# little under the real-video figure so that no venue is pushed past the truth by more than about 0.06 m.
# Setting: FRC_POSITION_OFFSET_M (metres; 0 or "off" = no correction, outputs as before the correction existed).
POSITION_OFFSET_M = 0.15
POSITION_OFFSET_ENV = "FRC_POSITION_OFFSET_M"
POSITION_OFFSET_MAX = 1.0   # a robot is under 1 m across: anything larger is a typing mistake
SLOTS = ["R1", "R2", "R3", "B1", "B2", "B3"]
ALLIANCES = ("red", "blue")
COLUMNS = ["frame", "t", "slot", "team", "alliance", "x_m", "y_m", "vx_mps", "vy_mps", "speed_mps",
           "u_px", "v_px", "x0", "y0", "x1", "y1", "det_conf", "status", "zone"]

# field limits for a robot centre (bumper point): robots are >= ~0.65 m wide
X_MIN, X_MAX = 0.15, FIELD_LENGTH - 0.15
Y_MIN, Y_MAX = 0.0, FIELD_WIDTH - 0.05

SEED_CONF = 0.30        # a tracklet must contain SEED_MIN_N detections this confident to start/end a slot path
SEED_MIN_N = 2
MIN_CONF = 0.01
VMAX = 5.0              # m/s, hard physical gate (plus measurement slack)
PX_SIGMA0, PX_SIGMA_W = 5.0, 0.06   # bumper-point pixel noise = 5 px + 6% of box width
ACC_SIGMA = 4.0         # m/s^2 white-noise acceleration for the smoother
VEL_TAU = 2.0           # s, velocity correlation time (OU velocity): coasting robots slow to rest
STOP_TAU = 0.25         # s, after match_end (robots disabled): velocity decays this fast ... (smooth_slot's
STOP_Q = 0.05           # ... and process noise is this fraction of the in-match noise     stop_frame; run() no longer
                        # tracks past the buzzer, so they only act on frames a caller passes beyond match_end)
GAP_Q = 3.0             # process-noise multiplier while coasting (frame after one without a used detection)
# physical constraints applied to coasted frames as pseudo-measurements (see constraint_pseudo)
HUB_MARGIN = 0.25       # m around the 47 in hub footprint that a bumper point cannot enter
SEP_MIN = 0.6           # m: two robot centres closer than this cannot both be right ...
SEP_TARGET = 0.75       # m: ... so a coasted one is moved out to this distance
PSEUDO_SD = 0.15        # m, sd of a constraint pseudo-measurement
CONSTRAINT_ITERS = 3    # re-smooth passes
APP_W = 50.0            # weight of the team-appearance cost in the stitching
MAX_SKIP = 6            # frames a tracklet may skip
SPLIT_MIN_N = 8         # a tracklet this long starting/ending next to another one is a merge/emerge event
SPLIT_R = 1.0           # x box width: how close that start/end must be to the other tracklet
SWITCH_N, SWITCH_OFF = 2, 0.1   # split_at_reads: clear reads of each team on its side of the cut; share of all reads on the wrong side
SWITCH_JUMP = 0.3       # ... box widths moved plus change of size (log) from one detection to the next: the box went over there
PRE_FRAMES = 60         # track from this many frames before match start (robots placed, static), never before frame 0


# ============================================================================ detections
def _jacobian_cov(cal, uv: np.ndarray, sig_px: np.ndarray) -> np.ndarray:
    """2x2 field covariance per detection for isotropic pixel noise sig_px."""
    e = 1.0
    p0 = cal.image_to_field(uv, BUMPER_H)
    pu = cal.image_to_field(uv + [e, 0], BUMPER_H)
    pv = cal.image_to_field(uv + [0, e], BUMPER_H)
    J = np.stack([(pu - p0) / e, (pv - p0) / e], axis=2)  # (N,2,2): columns d/du, d/dv
    C = np.einsum("nij,nkj->nik", J, J) * (sig_px ** 2)[:, None, None]
    return C


def position_offset_m() -> float:
    """The position offset correction in metres: FRC_POSITION_OFFSET_M when set (0, "off", "no" or "false" turn it
    off), else POSITION_OFFSET_M. A value that is not a number from 0 to POSITION_OFFSET_MAX is an error, not a
    silent fallback."""
    v = os.environ.get(POSITION_OFFSET_ENV, "").strip().lower()
    if not v:
        return POSITION_OFFSET_M
    if v in ("off", "no", "false"):
        return 0.0
    try:
        x = float(v)
    except ValueError:
        raise ValueError(f"{POSITION_OFFSET_ENV}={v!r} is not a number of metres") from None
    if not (0.0 <= x <= POSITION_OFFSET_MAX):
        raise ValueError(f"{POSITION_OFFSET_ENV}={v!r} must be between 0 and {POSITION_OFFSET_MAX:g} metres")
    return x


def shift_from_camera(xy: np.ndarray, cam_xy, offset_m: float) -> np.ndarray:
    """Field points (N,2) moved offset_m along the floor directly away from the camera's ground point cam_xy.
    offset_m = 0 returns the input unchanged (the same array)."""
    if not offset_m:
        return xy
    xy = np.asarray(xy, float)
    c = xy - np.asarray(cam_xy, float)[:2]
    n = np.linalg.norm(c, axis=1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return xy + offset_m * c / n     # a point exactly under the camera (never on a field) would become NaN


def prepare_detections(match_id: str, f_lo: int, f_hi: int, cal, log: dict,
                       offset_m: float | None = None, fmap=None, raw: pd.DataFrame | None = None) -> pd.DataFrame:
    """offset_m: position offset correction in metres (None = the setting, position_offset_m()). fmap: a
    stalls.FrameMap; detections in its cut (and unseen) frames are left out (frame numbers stay video frames). raw: these detections
    instead of load_detections'."""
    if offset_m is None:
        offset_m = position_offset_m()
    d = load_detections(match_id) if raw is None else raw
    d = d[(d.frame >= f_lo) & (d.frame <= f_hi) & (d.conf >= MIN_CONF)].reset_index(drop=True)
    n_frames = f_hi - f_lo + 1
    if fmap is not None and not fmap.empty:   # broadcast stalls (stalls.py): not match time, or no picture
        gone = fmap.dropped(d.frame.to_numpy())
        log["stall_detections_left_out"] = int(gone.sum())
        d = d[~gone].reset_index(drop=True)
        fr = np.arange(f_lo, f_hi + 1)
        n_frames = int((~fmap.dropped(fr)).sum())
    log["raw"] = int(len(d))
    xy = cal.image_to_field(d[["bx", "by"]].to_numpy(float), BUMPER_H)
    if offset_m:   # off: this block is skipped and nothing below differs from before the correction existed
        xy = shift_from_camera(xy, cal.camera.center, offset_m)
        log["position_offset_m"] = float(offset_m)
    d["fx"], d["fy"] = xy[:, 0], xy[:, 1]
    inside = (d.fx >= X_MIN) & (d.fx <= X_MAX) & (d.fy >= Y_MIN) & (d.fy <= Y_MAX) & np.isfinite(d.fx)
    log["dropped_off_field"] = int((~inside).sum())
    log["dropped_off_field_conf>=0.3"] = int((~inside & (d.conf >= 0.3)).sum())
    d = d[inside].reset_index(drop=True)
    d["w"] = (d.x1 - d.x0).clip(30, 250)
    d["p_red"] = np.where(d.alliance == "red", 1.0, 0.0)
    d["n_merged"] = 1
    d["both_colours"] = False

    # ---- per-frame duplicate merge (same robot, boxed twice or with both colours)
    keep = np.ones(len(d), bool)
    p_red = d.p_red.to_numpy().copy()
    both = np.zeros(len(d), bool)
    B = d[["x0", "y0", "x1", "y1"]].to_numpy(float)
    P = d[["bx", "by"]].to_numpy(float)
    C = d.conf.to_numpy(float)
    W = d.w.to_numpy(float)
    red = (d.alliance == "red").to_numpy()
    for f, idx in d.groupby("frame").indices.items():
        idx = idx[np.argsort(-C[idx])]
        kept = []
        for i in idx:
            dup = None
            bi0, bi1, bi2, bi3 = B[i, 0], B[i, 1], B[i, 2], B[i, 3]
            ai = (bi2 - bi0) * (bi3 - bi1)
            pi0, pi1 = P[i, 0], P[i, 1]
            wi = W[i]
            ri = red[i]
            for k in kept:
                bk0, bk1, bk2, bk3 = B[k, 0], B[k, 1], B[k, 2], B[k, 3]
                ix = (bi2 if bi2 < bk2 else bk2) - (bi0 if bi0 > bk0 else bk0)
                if ix > 0.0:
                    iy = (bi3 if bi3 < bk3 else bk3) - (bi1 if bi1 > bk1 else bk1)
                    inter = ix * iy if iy > 0.0 else 0.0
                else:
                    inter = 0.0
                bk_area = (bk2 - bk0) * (bk3 - bk1)
                denom = ai + bk_area - inter
                iou = inter / (denom if denom > 1e-6 else 1e-6)
                dist = math.hypot(pi0 - P[k, 0], pi1 - P[k, 1])
                mw = wi if wi < W[k] else W[k]
                if ri == red[k]:
                    if iou > 0.45 or dist < 0.25 * mw:
                        dup = k
                        break
                elif iou > 0.5 or dist < 0.3 * mw:
                    dup = k
                    break
            if dup is None:
                kept.append(i)
            else:
                keep[i] = False
                if ri != red[dup]:
                    # soft alliance: confidence-weighted
                    cr = C[dup] if red[dup] else C[i]
                    cb = C[i] if red[dup] else C[dup]
                    p_red[dup] = cr / (cr + cb)
                    both[dup] = True
    d["p_red"] = p_red
    d["both_colours"] = both
    log["merged_duplicates"] = int((~keep).sum())
    log["merged_both_colours"] = int(both.sum())
    d = d[keep].reset_index(drop=True)

    # ---- fixed-pixel low-confidence false positives
    cell = 16
    d["cu"] = (d.bx // cell).astype(int)
    d["cv"] = (d.by // cell).astype(int)
    low = d[d.conf < 0.10]
    cnt = low.groupby(["cu", "cv"]).frame.nunique()
    hot = set(cnt[cnt > 0.15 * n_frames].index)
    # a cell is only "static FP" if confident detections there are rare
    hi_cnt = d[d.conf >= 0.3].groupby(["cu", "cv"]).frame.nunique()
    hot = {c for c in hot if hi_cnt.get(c, 0) < 0.05 * n_frames}
    # include 8-neighbours of hot cells
    hot_n = {(a + i, b + j) for a, b in hot for i in (-1, 0, 1) for j in (-1, 0, 1)}
    if hot_n:
        in_hot = np.fromiter(
            ((a, b) in hot_n for a, b in zip(d.cu.to_numpy().tolist(), d.cv.to_numpy().tolist())),
            dtype=bool, count=len(d),
        )
        bad = in_hot & (d.conf.to_numpy() < 0.10)
    else:
        bad = np.zeros(len(d), dtype=bool)
    log["static_fp_cells"] = [[int(a * cell + cell / 2), int(b * cell + cell / 2)] for a, b in sorted(hot)]
    log["static_fp_removed"] = int(bad.sum())
    d = d[~bad].reset_index(drop=True)

    sig = PX_SIGMA0 + PX_SIGMA_W * d.w.to_numpy()
    cov = _jacobian_cov(cal, d[["bx", "by"]].to_numpy(float), sig)
    d["cxx"], d["cxy"], d["cyy"] = cov[:, 0, 0], cov[:, 0, 1], cov[:, 1, 1]
    d["det_id"] = np.arange(len(d))
    log["kept"] = int(len(d))
    return d


# ============================================================================ tracklets
def build_tracklets(d: pd.DataFrame) -> list[dict]:
    from scipy.optimize import linear_sum_assignment

    P = d[["bx", "by"]].to_numpy(float)
    W = d.w.to_numpy(float)
    C = d.conf.to_numpy(float)
    PR = d.p_red.to_numpy(float)
    by_frame = d.groupby("frame").indices
    frames = sorted(by_frame)
    tracks: list[dict] = []
    tr_wsum: list[float] = []
    tr_wpr: list[float] = []
    active: list[int] = []

    def pred(tr, f):
        ids = tr["dets"][-6:]
        fr_list = tr["frames"][-6:]
        n_id = len(ids)
        last_p = P[ids[-1]]
        if n_id >= 3 and fr_list[-1] - fr_list[0] > 0:
            # exact closed-form OLS slope (identical to np.polyfit(fr, p, 1)[0])
            fr_mean = sum(fr_list) / n_id
            p = P[ids]
            px_mean = float(p[:, 0].mean())
            py_mean = float(p[:, 1].mean())
            sxx = 0.0
            sxy0 = 0.0
            sxy1 = 0.0
            for j in range(n_id):
                df = fr_list[j] - fr_mean
                sxx += df * df
                sxy0 += df * (p[j, 0] - px_mean)
                sxy1 += df * (p[j, 1] - py_mean)
            vx = sxy0 / sxx
            vy = sxy1 / sxx
            if vx < -25.0:
                vx = -25.0
            elif vx > 25.0:
                vx = 25.0
            if vy < -25.0:
                vy = -25.0
            elif vy > 25.0:
                vy = 25.0
            dt = f - fr_list[-1]
            return last_p[0] + vx * dt, last_p[1] + vy * dt
        return float(last_p[0]), float(last_p[1])

    for f in frames:
        det = by_frame[f]
        active = [t for t in active if f - tracks[t]["frames"][-1] <= MAX_SKIP]
        links = {}
        nd = len(det)
        if active and nd:
            nt = len(active)
            cost = np.full((nt, nd), np.inf)
            P_det = P[det]
            PR_det = PR[det]
            C_det = C[det]
            for a, t in enumerate(active):
                tr = tracks[t]
                k = f - tr["frames"][-1]
                ppx, ppy = pred(tr, f)
                wl = W[tr["dets"][-1]]
                gate = 0.45 * wl * (1.0 + 0.5 * (k - 1))
                pr_t = tr_wpr[t] / tr_wsum[t]
                dists = np.hypot(P_det[:, 0] - ppx, P_det[:, 1] - ppy)
                ok = dists <= gate
                if ok.any():
                    cost[a, ok] = dists[ok] / gate + np.where(np.abs(PR_det[ok] - pr_t) > 0.5, 0.5, 0.0)
            fin = np.where(np.isfinite(cost), cost, 1e6)
            r, c = linear_sum_assignment(fin)
            for a, b in zip(r, c):
                cab = cost[a, b]
                if not np.isfinite(cab):
                    continue
                i = det[b]
                lim = cab + 0.35
                # ambiguity: another plausible det for this track, or another track for this det
                c_min = 0.3 * C_det[b]
                alt_d = False
                for bb in range(nd):
                    if bb != b and cost[a, bb] < lim and C_det[bb] >= c_min:
                        alt_d = True
                        break
                if alt_d:
                    continue
                alt_t = False
                for aa in range(nt):
                    if aa != a and cost[aa, b] < lim:
                        alt_t = True
                        break
                if alt_t:
                    continue
                links[active[a]] = i
        used = set()
        for t, i in links.items():
            tracks[t]["dets"].append(i)
            tracks[t]["frames"].append(f)
            ci = float(C[i])
            tr_wsum[t] += ci
            tr_wpr[t] += ci * float(PR[i])
            used.add(i)
        for i in det:
            if i not in used:
                tracks.append({"dets": [i], "frames": [f]})
                ci = float(C[i])
                tr_wsum.append(ci)
                tr_wpr.append(ci * float(PR[i]))
                active.append(len(tracks) - 1)
        # a track that lost an ambiguous link must not continue past the ambiguity
        # (otherwise it could pick the wrong robot a frame later): close it.
        if nd:
            P_det = P[det]
            active = [t for t in active if tracks[t]["frames"][-1] == f or not _had_candidate_arr(tracks[t], f, P, W, P_det)]
    return tracks


def _had_candidate_arr(tr, f, P, W, P_det):
    k = f - tr["frames"][-1]
    last_id = tr["dets"][-1]
    gate = 0.45 * W[last_id] * (1.0 + 0.5 * (k - 1))
    dx = P_det[:, 0] - P[last_id, 0]
    dy = P_det[:, 1] - P[last_id, 1]
    return bool((dx * dx + dy * dy <= gate * gate).any())


def _had_candidate(tr, f, P, W, det):
    k = f - tr["frames"][-1]
    p = P[tr["dets"][-1]]
    gate = 0.45 * W[tr["dets"][-1]] * (1 + 0.5 * (k - 1))
    return any(np.hypot(*(P[i] - p)) <= gate for i in det)


def split_at_events(tracks: list[dict], d: pd.DataFrame, log: dict) -> list[dict]:
    """Cut tracklets where another robot of the same alliance merges into them or emerges from them.

    When robot B drives behind robot A, the detector often draws one box around both; the linker
    then continues A's tracklet on that merged box and, when they separate, on whichever robot
    the box follows. Such a tracklet carries two identities. An occlusion event is the start or the
    end of a substantial tracklet B (>= SPLIT_MIN_N detections, one >= SEED_CONF) whose first/last
    detection lies within SPLIT_R box widths of a detection of another same-alliance tracklet A
    that runs through that frame. A is cut there (at most a few cuts per event, so the tracklet
    count stays small, unlike cutting on every frame of an encounter); the stitching decides
    how the pieces continue."""
    P = d[["bx", "by"]].to_numpy(float)
    W = d.w.to_numpy(float)
    C = d.conf.to_numpy(float)
    PR = d.p_red.to_numpy(float)
    n = len(tracks)
    f0 = np.array([t["frames"][0] for t in tracks])
    f1 = np.array([t["frames"][-1] for t in tracks])
    pr = np.array([np.average(PR[t["dets"]], weights=np.maximum(C[t["dets"]], 0.02)) for t in tracks])
    big = [k for k, t in enumerate(tracks) if len(t["dets"]) >= SPLIT_MIN_N and C[t["dets"]].max() >= SEED_CONF]
    cuts: dict[int, set] = {}
    for b in big:
        for fs, db in ((f0[b], tracks[b]["dets"][0]), (f1[b] + 1, tracks[b]["dets"][-1])):
            # tracklets A with frames on both sides of the cut point fs
            for a in np.nonzero((f0 < fs) & (f1 >= fs) & (np.abs(pr - pr[b]) < 0.5))[0]:
                if a == b:
                    continue
                fa = tracks[a]["frames"]
                j = int(np.searchsorted(fa, fs))  # first frame of A at or after fs
                if fa[j] - fs > 3:
                    continue
                da = tracks[a]["dets"][j]
                if np.hypot(*(P[da] - P[db])) <= SPLIT_R * max(W[da], W[db]):
                    cuts.setdefault(int(a), set()).add(int(fs))
    out = []
    for k, t in enumerate(tracks):
        if k not in cuts:
            out.append(t)
            continue
        fr = np.array(t["frames"])
        edges = [0] + sorted(int(np.searchsorted(fr, c)) for c in cuts[k]) + [len(fr)]
        for lo, hi in zip(edges[:-1], edges[1:]):
            if hi > lo:
                out.append({"dets": t["dets"][lo:hi], "frames": t["frames"][lo:hi]})
    log["tracklets_before_split"] = n
    log["tracklets_split"] = len(cuts)
    log["split_rule"] = (f"cut a tracklet where a same-alliance tracklet of >= {SPLIT_MIN_N} detections "
                         f"starts or ends within {SPLIT_R} box widths of it (merge/emerge of two robots)")
    return out


def split_at_reads(tracks: list[dict], reads: list[dict], d: pd.DataFrame, teams: dict, log: dict) -> list[dict]:
    """Cut a tracklet where its bumper numbers change for good from one team to another: the box went over from one robot to its
    partner. Each team needs SWITCH_N clear reads on its side of the cut, and at most SWITCH_OFF of all reads may lie on the wrong side
    (both numbers are read while both robots are in the box). A single other number is a misread or a passer-by: no cut.
    Between the two reads the cut is where the box jumps most in place and size (SWITCH_JUMP widths at least), else in the middle."""
    B = np.c_[d[["bx", "by", "w"]], (d.y1 - d.y0).clip(lower=1)].astype(float)
    at: dict = {}
    for r, t in zip(reads, attach_reads(reads, tracks, d, teams)):
        if t is not None and not r.get("doubt"):
            at.setdefault(t, []).append((int(r["frame"]), int(r["team"])))
    out, cuts = [], []
    for k, t in enumerate(tracks):
        rs, best = sorted(at.get(k, ())), []
        if len({tm for _, tm in rs}) == 2:
            f, tm = np.array(rs).T
            for i in np.flatnonzero(np.diff(f)) + 1:
                a, b = (np.unique(x, return_counts=True) for x in (tm[:i], tm[i:]))
                x, y = a[0][a[1].argmax()], b[0][b[1].argmax()]
                off = len(tm) - a[1].max() - b[1].max()
                if x != y and min(a[1].max(), b[1].max()) >= SWITCH_N and off <= SWITCH_OFF * len(tm):
                    best.append((int(off), int(f[i - 1]), int(f[i]), int(x), int(y)))
        best = [b for b in best if b[0] == min(best)[0]]
        j = 0
        if best:
            off, a, b, x, y = best[len(best) // 2]           # several as good: both robots are in the box between them
            lo, hi = (int(np.searchsorted(t["frames"], q, side="right")) for q in (a, b))      # the cut can be before any of lo..hi-1
            j = int(np.searchsorted(t["frames"], (a + b + 1) // 2))
            if 0 < lo < hi:
                q, r = B[t["dets"][lo - 1:hi - 1]], B[t["dets"][lo:hi]]
                step = np.hypot(*(r - q)[:, :2].T) / np.minimum(q[:, 2], r[:, 2]) + np.abs(np.log(r[:, 2:] / q[:, 2:])).sum(1)
                if step.max() >= SWITCH_JUMP:
                    j = lo + int(step.argmax())
        if 0 < j < len(t["frames"]):
            out += [{**t, "dets": t["dets"][:j], "frames": t["frames"][:j]}, {**t, "dets": t["dets"][j:], "frames": t["frames"][j:]}]
            cuts.append({"frame": int(t["frames"][j]), "teams": [x, y], "reads_off": off})
        else:
            out.append(t)
    log["tracklets_split_at_reads"] = cuts
    return out


def summarise_tracklets(tracks, d: pd.DataFrame) -> pd.DataFrame:
    F = d[["fx", "fy"]].to_numpy(float)
    C = d.conf.to_numpy(float)
    PR = d.p_red.to_numpy(float)
    rows = []
    for k, tr in enumerate(tracks):
        ids = np.array(tr["dets"])
        c = C[ids]
        n_end = min(5, len(ids))
        wts = np.maximum(c, 0.02)
        rows.append(dict(tid=k, f0=tr["frames"][0], f1=tr["frames"][-1], n=len(ids),
                         maxc=float(c.max()), nseed=int((c >= SEED_CONF).sum()), sumc=float(np.clip(c * 1.6, 0.03, 1.0).sum()),
                         p_red=float(np.average(PR[ids], weights=wts)),
                         x0=float(np.median(F[ids[:n_end], 0])), y0=float(np.median(F[ids[:n_end], 1])),
                         x1=float(np.median(F[ids[-n_end:], 0])), y1=float(np.median(F[ids[-n_end:], 1])),
                         d0=int(ids[0]), d1=int(ids[-1])))
    return pd.DataFrame(rows)


# stitching: see track_milp.py


# ============================================================================ appearance
def tracklet_appearance(tracks, d: pd.DataFrame, feats: dict[int, np.ndarray], tail: int = 30) -> dict:
    """Mean appearance histogram for each tracklet (from detections with a cached feature)."""
    out = {}
    for k, tr in enumerate(tracks):
        fs = [feats[i] for i in tr["dets"] if i in feats]
        if len(fs) >= 2:
            m = np.mean(fs, axis=0)
            out[k] = m / max(1e-9, m.sum())
    return out



# ============================================================================ reads / team appearance
def reads_path(match_id: str) -> Path:
    return out_dir(match_id) / "bumper_reads.json"


def load_reads(match_id: str) -> list[dict]:
    """Bumper-number reads made by a person: data/out/<match>/bumper_reads.json, either a list of
    {frame, u, v, team, note} or {"_doc": ..., "reads": [...]}. Missing file -> [] (teams left empty)."""
    p = reads_path(match_id)
    if not p.exists():
        return []
    raw = json.loads(p.read_text())
    reads = raw["reads"] if isinstance(raw, dict) else raw
    out = []
    for r in reads:
        if not all(k in r for k in ("frame", "u", "v", "team")):
            raise ValueError(f"{p}: read without frame/u/v/team: {r}")
        out.append({**r, "frame": int(r["frame"]), "team": int(r["team"]), "u": float(r["u"]), "v": float(r["v"])})
    return out


def attach_reads(reads, tracks, d: pd.DataFrame, teams: dict) -> list:
    """The tracklet of each read (nearest prepared detection within 25 px, of the read team's alliance colour), or
    None when the read cannot be attached."""
    det2t = {i: k for k, t in enumerate(tracks) for i in t["dets"]}
    team_al = {int(t): al for al in teams for t in teams[al]}
    byf = d.groupby("frame").indices
    P = d[["bx", "by"]].to_numpy(float)
    PR = d.p_red.to_numpy()
    out = []
    for r in reads:
        idx = byf.get(r["frame"])
        al = team_al.get(int(r["team"]))
        if idx is None or al is None:
            out.append(None)
            continue
        dd = np.hypot(P[idx, 0] - r["u"], P[idx, 1] - r["v"])
        j = idx[int(dd.argmin())]
        palj = PR[j] if al == "red" else 1 - PR[j]
        if dd.min() > 25 or palj < 0.3:
            out.append(None)
            continue
        out.append(det2t[j])
    return out


def reads_to_tracklets(reads, tracks, d: pd.DataFrame, teams: dict):
    """Attach each bumper read to the tracklet of the nearest prepared detection (<= 25 px)."""
    lab: dict[int, set] = {}
    miss = []
    for r, t in zip(reads, attach_reads(reads, tracks, d, teams)):
        if t is None:
            miss.append(r["frame"])
            continue
        lab.setdefault(t, set()).add(int(r["team"]))
    read_team = {t: next(iter(v)) for t, v in lab.items() if len(v) == 1}
    conflict = {int(t): sorted(v) for t, v in lab.items() if len(v) > 1}
    return read_team, {"n_reads": len(reads), "tracklets_labelled": len(read_team),
                       "reads_not_attached_frames": miss, "tracklets_with_conflicting_reads": conflict}


def team_appearance_cost(app: dict, tracks, read_team: dict, commodities, unread: str = "q"):
    """Cost of giving tracklet i to team k from its colour histogram: distance to the team's reference
    histogram (mean over read-labelled tracklets) minus the distance to the best team of that
    alliance. A team without reads gets a fixed reference distance: with unread="q" (hand reads; the original
    rule) the 75th percentile of own-team distances of labelled tracklets, "qNN" the NN-th percentile
    (automatic identity: q95), which makes it the cheapest team for every tracklet that matches the read
    teams' references less well than that; unread="min" (study only) the distance of the alliance's
    best-matching read team (no cost, no advantage)."""
    cent = {}
    for k_al, team in commodities:
        ms = [app[t] for t, tm in read_team.items() if tm == team and t in app]
        if ms:
            c = np.mean(ms, 0)
            cent[team] = c / c.sum()

    def H(a, b):
        return float(np.sqrt(max(0.0, 1 - np.sum(np.sqrt(a * b)))))
    own = [H(app[t], cent[tm]) for t, tm in read_team.items() if t in app and tm in cent]
    pct = int(unread[1:]) if unread.startswith("q") and unread[1:].isdigit() else 75
    q = float(np.percentile(own, pct)) if own else 0.25
    out = {}
    for t, m in app.items():
        n_f = len([1 for _ in tracks[t]["dets"]])
        wt = np.sqrt(min(n_f, 60) / 60)
        for al in ALLIANCES:
            tm_al = [tm for a, tm in commodities if a == al]
            if unread == "min":
                ref = [H(m, cent[tm]) for tm in tm_al if tm in cent]
                dist = {tm: (H(m, cent[tm]) if tm in cent else (min(ref) if ref else 0.0)) for tm in tm_al}
            else:
                dist = {tm: (H(m, cent[tm]) if tm in cent else q) for tm in tm_al}
            best = min(dist.values())
            for tm in tm_al:
                out[t, tm] = APP_W * wt * (dist[tm] - best)
    return out, {"teams_with_reference": sorted(cent), "unknown_team_ref_dist": round(q, 3),
                 "median_own_dist": round(float(np.median(own)), 3) if own else None}

# ============================================================================ smoothing
def smooth_slot(frames: np.ndarray, meas: dict[int, tuple[np.ndarray, np.ndarray]],
                pseudo: dict[int, tuple[np.ndarray, np.ndarray]] | None = None,
                stop_frame: int | None = None):
    """Kalman (position + OU-decaying velocity) + RTS. meas: frame -> (z(2), R(2x2)) detections;
    pseudo: frame -> (z, R) constraint pseudo-measurements for frames without a used detection;
    stop_frame: from this frame on robots are disabled (after the buzzer): velocity decays with
    STOP_TAU and the position process noise is small, so coasting robots stand still.
    Returns x (N,4), mask of frames whose detection was used."""
    n = len(frames)
    dt = 1.0 / cfg.FPS
    a = np.exp(-dt / VEL_TAU)  # velocity decays when unobserved, so long coasts come to rest
    Fm = np.array([[1, 0, dt, 0], [0, 1, 0, dt], [0, 0, a, 0], [0, 0, 0, a]], float)
    FmT = Fm.T.copy()
    a_s = np.exp(-dt / STOP_TAU)
    Fs = np.array([[1, 0, dt, 0], [0, 1, 0, dt], [0, 0, a_s, 0], [0, 0, 0, a_s]], float)
    FsT = Fs.T.copy()
    stop_k = n if stop_frame is None else int(np.searchsorted(frames, stop_frame))
    q = ACC_SIGMA ** 2
    Q1 = np.array([[dt ** 4 / 4, dt ** 3 / 2], [dt ** 3 / 2, dt ** 2]]) * q
    Q = np.zeros((4, 4))
    Q[np.ix_([0, 2], [0, 2])] = Q1
    Q[np.ix_([1, 3], [1, 3])] = Q1
    Q_gap = Q * GAP_Q
    Q_stop = Q * STOP_Q
    pseudo = pseudo or {}
    if (got := native.use("smooth_slot", frames, meas, pseudo, stop_k, (Fm, Fs), (Q, Q_gap, Q_stop))) is not None:
        return got
    first = min(meas)
    z0 = meas[first][0]
    x = np.array([z0[0], z0[1], 0.0, 0.0], float)
    P = np.diag([1.0, 1.0, 1.0, 1.0])
    xs_p = np.empty((n, 4), float)
    Ps_p = np.empty((n, 4, 4), float)
    xs_f = np.empty((n, 4), float)
    Ps_f = np.empty((n, 4, 4), float)
    used = np.zeros(n, bool)
    meas_get = meas.get
    pseudo_get = pseudo.get if pseudo else None
    Si = np.empty((2, 2), float)
    for k, f in enumerate(frames.tolist()):
        if k > 0:
            if k < stop_k:
                x = Fm @ x
                P = Fm @ P @ FmT + (Q if used[k - 1] else Q_gap)
            else:
                x = Fs @ x
                P = Fs @ P @ FsT + Q_stop
        xs_p[k] = x
        Ps_p[k] = P
        mv = meas_get(f)
        if mv is not None:
            z, R = mv
            y0 = z[0] - x[0]
            y1 = z[1] - x[1]
            s00 = P[0, 0] + R[0, 0]
            s01 = P[0, 1] + R[0, 1]
            s10 = P[1, 0] + R[1, 0]
            s11 = P[1, 1] + R[1, 1]
            inv_det = 1.0 / (s00 * s11 - s01 * s10)
            si00 = s11 * inv_det
            si01 = -s01 * inv_det
            si10 = -s10 * inv_det
            si11 = s00 * inv_det
            m2 = y0 * (si00 * y0 + si01 * y1) + y1 * (si10 * y0 + si11 * y1)
            if m2 < 16.0 or k == 0 or P[0, 0] > 4.0:  # chi2(2) 99.97%, or re-acquiring after a long gap
                Si[0, 0] = si00; Si[0, 1] = si01; Si[1, 0] = si10; Si[1, 1] = si11
                Kg = P[:, :2] @ Si
                x = x + Kg[:, 0] * y0 + Kg[:, 1] * y1
                P = P - Kg @ P[:2, :]
                used[k] = True
        if pseudo_get is not None and not used[k]:
            pv = pseudo_get(f)
            if pv is not None:  # constraint pseudo-measurement (hub / separation), not gated
                z, R = pv
                y0 = z[0] - x[0]
                y1 = z[1] - x[1]
                s00 = P[0, 0] + R[0, 0]
                s01 = P[0, 1] + R[0, 1]
                s10 = P[1, 0] + R[1, 0]
                s11 = P[1, 1] + R[1, 1]
                inv_det = 1.0 / (s00 * s11 - s01 * s10)
                Si[0, 0] = s11 * inv_det; Si[0, 1] = -s01 * inv_det
                Si[1, 0] = -s10 * inv_det; Si[1, 1] = s00 * inv_det
                Kg = P[:, :2] @ Si
                x = x + Kg[:, 0] * y0 + Kg[:, 1] * y1
                P = P - Kg @ P[:2, :]
        xs_f[k] = x
        Ps_f[k] = P
    xs = np.empty((n, 4), float)
    xs[-1] = xs_f[-1]
    if n > 1:
        # batched RTS gain: Gk = Ps_f[k] @ F_{k+1}^T @ inv(Ps_p[k+1])  <=>  Ps_p[k+1]^T @ Gk^T = (Ps_f[k] @ F_{k+1}^T)^T
        rhs = np.empty((n - 1, 4, 4), float)
        cut = min(max(stop_k - 1, 0), n - 1)
        if cut > 0:
            rhs[:cut] = Ps_f[:cut] @ FmT
        if cut < n - 1:
            rhs[cut:] = Ps_f[cut:n - 1] @ FsT
        G = np.linalg.solve(Ps_p[1:].transpose(0, 2, 1), rhs.transpose(0, 2, 1)).transpose(0, 2, 1)
        for k in range(n - 2, -1, -1):
            xs[k] = xs_f[k] + G[k] @ (xs[k + 1] - xs_p[k + 1])
    return xs, used


def camera_ground_xy(cal) -> np.ndarray:
    """Field x,y of the camera centre (C = -R^T t)."""
    import cv2

    R, _ = cv2.Rodrigues(np.asarray(cal.camera.rvec, float).reshape(3, 1))
    return (-R.T @ np.asarray(cal.camera.tvec, float).reshape(3))[:2]


def hub_boxes(margin: float = HUB_MARGIN) -> list[tuple[float, float, float, float, float, float]]:
    """(x0, x1, y0, y1, cx, cy) of each hub footprint grown by margin."""
    from .field_geometry import SOLIDS

    return [(cx - (half + margin), cx + (half + margin), cy - (half + margin), cy + (half + margin), cx, cy) for cx, cy, half in SOLIDS]


def constraint_pseudo(frames, XS: dict, USED: dict, cam_xy) -> dict:
    """Pseudo-measurements (target position, sd PSEUDO_SD) for coasted frames that break a physical
    constraint:
      hub      the bumper point is inside a hub footprint grown by HUB_MARGIN: moved to the nearest
               edge on the far (y-) or left/right side; not the near side, because a robot on the
               camera side of a hub would be visible, so a coasting robot there is hidden behind it.
               (A camera on the other long side, y < the field centre: the far side is y+.)
      overlap  two robot centres closer than SEP_MIN: a coasted robot next to a detected one is moved
               away from it to SEP_TARGET (along the line between them, or along the camera ray when
               they coincide: it is hidden behind the detected one); two coasted robots are both
               moved apart by half the shortfall. Two detected robots are left alone (reported)."""
    out = {s: {} for s in SLOTS}
    R = np.eye(2) * PSEUDO_SD ** 2
    disp = {s: np.zeros((len(frames), 2)) for s in SLOTS}
    hit = {s: np.zeros(len(frames), bool) for s in SLOTS}
    from .field_geometry import CENTER_Y
    usual_side = float(np.asarray(cam_xy, float)[1]) >= CENTER_Y
    for s in SLOTS:
        p = XS[s][:, :2]
        co = ~USED[s]
        for x0, x1, y0, y1, cx, cy in hub_boxes():
            inside = co & (p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)
            for k in np.nonzero(inside)[0]:
                far = y0 - 0.02 - p[k, 1] if usual_side else y1 + 0.02 - p[k, 1]
                opts = [np.array([0.0, far]), np.array([x0 - 0.02 - p[k, 0], 0.0]),
                        np.array([x1 + 0.02 - p[k, 0], 0.0])]
                disp[s][k] += min(opts, key=lambda v: float(np.hypot(*v)))
                hit[s][k] = True
    for i, a in enumerate(SLOTS):
        for b in SLOTS[i + 1:]:
            pa, pb = XS[a][:, :2], XS[b][:, :2]
            dv = pa - pb
            dist = np.hypot(dv[:, 0], dv[:, 1])
            for k in np.nonzero(dist < SEP_MIN)[0]:
                ca, cb = not USED[a][k], not USED[b][k]
                if not (ca or cb):
                    continue
                if dist[k] > 0.1:
                    u = dv[k] / dist[k]  # unit vector b -> a
                else:  # coincident: the one farther from the camera is behind
                    far_a = np.hypot(*(pa[k] - cam_xy)) >= np.hypot(*(pb[k] - cam_xy))
                    ray = (pa[k] if far_a else pb[k]) - cam_xy
                    u = ray / np.hypot(*ray) * (1 if far_a else -1)
                short = SEP_TARGET - dist[k]
                if ca and cb:
                    disp[a][k] += u * short / 2
                    disp[b][k] -= u * short / 2
                    hit[a][k] = hit[b][k] = True
                elif ca:
                    disp[a][k] += u * short
                    hit[a][k] = True
                else:
                    disp[b][k] -= u * short
                    hit[b][k] = True
    for s in SLOTS:
        for k in np.nonzero(hit[s])[0]:
            out[s][int(frames[k])] = (XS[s][k, :2] + disp[s][k], R)
    return out


# ============================================================================ tracked window
def video_frames(match_id: str) -> int | None:
    """Analysis frames in the match's video, as the score-bar stage counted them (overlay_summary.json frames_total;
    overlay.csv has one row per frame), so the tracker's window and the exporter's (dashboard_export: overlay and
    track frames) agree. None when the summary does not record it."""
    n = load_summary(match_id).get("frames_total")
    return int(n) if isinstance(n, (int, float)) and n > 0 else None


def track_window(events: dict, n_frames: int | None, pre_frames: int = PRE_FRAMES) -> tuple[int, int, dict]:
    """(f_lo, f_end, log): the frames the tracker decodes and stitches, both inclusive.
    f_lo = max(0, match_start - pre_frames): the lead-in, for stitching and slot order only (no rows are written
    before match_start), never before the first video frame. f_end = the last match frame of match_window.py's rule
    (min(match_end, n_frames) - 1): nothing after the buzzer is tracked. n_frames None: match_end - 1."""
    from .match_window import RULE, match_window

    ms, me = int(events["match_start"]), int(events["match_end"])
    win, why = match_window({"match_start": ms, "match_end": me}, n_frames if n_frames else me)
    if win is None:
        raise RuntimeError(f"no match window to track: {why} (events {events}, {n_frames} video frames)")
    f_lo = max(0, ms - int(pre_frames))
    f_end = int(win["last_frame"])
    return f_lo, f_end, {"rule": RULE, "match_start": ms, "match_end": me, "video_frames": n_frames,
                         "lead_in_frames": ms - f_lo, "first_tracked_frame": f_lo, "last_tracked_frame": f_end,
                         "first_written_frame": max(ms, f_lo)}


# ============================================================================ main pipeline
def merge_auto_reads(auto_reads: list[dict], read_team: dict, hand_log: dict, tracks, d: pd.DataFrame,
                     teams: dict) -> tuple[dict, dict, dict]:
    """Add automatic reads (identity.py) to the hand-read tracklet labels; hand reads take precedence:
    an automatic read is dropped when its tracklet carries a hand read, or when a hand read puts the same team
    on another tracklet overlapping it in time. Returns (read_team, source {tracklet: 'hand'|'auto'}, log)."""
    auto_team, auto_log = reads_to_tracklets(auto_reads, tracks, d, teams)
    hand_tl = set(read_team) | {int(t) for t in hand_log.get("tracklets_with_conflicting_reads", {})}
    hand_span: dict = {}
    for t, tm in read_team.items():
        hand_span.setdefault(tm, []).append((tracks[t]["frames"][0], tracks[t]["frames"][-1]))
    out = dict(read_team)
    src = {t: "hand" for t in read_team}
    same_tl, overlap = [], []
    for t, tm in auto_team.items():
        f0, f1 = tracks[t]["frames"][0], tracks[t]["frames"][-1]
        if t in hand_tl:
            same_tl.append(int(t))
            continue
        if any(a <= f1 and f0 <= b for a, b in hand_span.get(tm, [])):
            overlap.append(int(t))
            continue
        out[t] = tm
        src[t] = "auto"
    auto_log.update({"auto_tracklets_used": int(sum(v == "auto" for v in src.values())),
                     "dropped_hand_read_on_same_tracklet": same_tl,
                     "dropped_hand_read_same_team_overlapping": overlap})
    return out, src, auto_log


def _bumper_reads(match_id: str, auto_identity: bool, fm) -> list[dict]:
    """The bumper reads, hand and automatic, in match frames."""
    from .identity import load_auto

    auto = _kept_auto(load_auto(match_id), fm) if auto_identity else None
    return fm.reads_to_match([*fm.reads_kept(load_reads(match_id)), *fm.reads_kept(names_again.labels(match_id)),
                              *(auto["reads"] if auto else [])])


def _piece_reads(match_id: str, tracks, d: pd.DataFrame, auto_identity: bool, fm) -> dict:
    """{piece: team} from bumper reads, for track_joint: pieces read as two teams are never joined."""
    reads = _bumper_reads(match_id, auto_identity, fm)
    return reads_to_tracklets(reads, tracks, d, load_summary(match_id)["teams"])[0] if reads else {}


def _view_reads(match_id: str, dv: pd.DataFrame, tracks_m, n_field: int, n_det: int, teams: dict, auto: dict,
                read_team: dict, read_source: dict, log: dict, fmap=None) -> tuple[dict, dict]:
    """FRC_VIEWS_TRACKER_READS (track_views.end_view_reads): end-view reads on view tracklets, added as automatic
    reads. A label is dropped when a tracklet already labelled with the same team overlaps it in time (hand and earlier
    automatic reads win)."""
    from . import track_views as TV

    rlog: dict = {}
    s = auto.get("settings") or {}
    margin = float(s.get("end_read_margin", s.get("read_margin", 10.0)))
    lab = TV.end_view_reads(match_id, dv, tracks_m[n_field:], n_field, teams, margin, rlog, det_offset=n_det,
                            fmap=fmap)
    span: dict = {}
    for t, tm in read_team.items():
        span.setdefault(int(tm), []).append((tracks_m[t]["frames"][0], tracks_m[t]["frames"][-1]))
    out, src, dropped = dict(read_team), dict(read_source or {}), []
    for t, tm in sorted(lab.items()):
        f0, f1 = tracks_m[t]["frames"][0], tracks_m[t]["frames"][-1]
        if any(a <= f1 and f0 <= b for a, b in span.get(tm, [])):
            dropped.append(int(t))
            continue
        out[t] = tm
        src[t] = "auto"
        span.setdefault(int(tm), []).append((f0, f1))
    rlog.update(end_margin=margin, used=len(lab) - len(dropped), dropped_same_team_overlapping=dropped)
    log.setdefault("views_tracker", {})["end_view_reads"] = rlog
    return out, src


def hold_cut_rows(tr: pd.DataFrame, fm) -> pd.DataFrame:
    """tracks rows (video frames, cut frames missing) with six rows added for every cut frame inside the tracked
    frames: copies of the last frame before the cut (frame and t of the cut frame). Not match time: every statistic
    leaves cut frames out (stalls.FrameMap.in_cut); the copies keep one row per video frame (tracks.csv contract) and
    show the robots where the frozen picture shows them."""
    if fm.empty or not len(tr):
        return tr
    lo, hi = int(tr.frame.min()), int(tr.frame.max())
    add = []
    for s, e in fm.cuts:
        if s - 1 < lo or s > hi + 1:
            continue
        src = tr[tr.frame == s - 1]
        fr = np.arange(s, e)
        rep = src.loc[src.index.repeat(len(fr))].reset_index(drop=True)
        rep["frame"] = np.tile(fr, len(src))   # src rows repeated in turn: slot k's copies are frames s..e-1
        rep["t"] = np.round(rep.frame.to_numpy() / cfg.FPS, 4)
        add.append(rep)
    if not add:
        return tr
    out = pd.concat([tr] + add, ignore_index=True)
    order = np.lexsort((out.slot.map(SLOTS.index).to_numpy(), out.frame.to_numpy()))
    return out.iloc[order].reset_index(drop=True)


def _kept_auto(auto: dict | None, fm) -> dict | None:
    """automatic reads (and the scored crops the vote fill counts) without those in a cut, video frames"""
    if auto is None or fm.empty:
        return auto
    out = {**auto, "reads": fm.reads_kept(auto.get("reads") or [])}
    sc = auto.get("scores")
    if isinstance(sc, pd.DataFrame) and "frame" in sc:
        out["scores"] = fm.drop_rows(sc)
    return out


def _video_tl(tl: pd.DataFrame, fm) -> pd.DataFrame:
    """a tracklet table with its frame columns back in video frames"""
    if fm.empty:
        return tl
    out = tl.copy()
    for c in ("f0", "f1"):
        if c in out:
            out[c] = fm.to_v(out[c].to_numpy(np.int64))
    return out


_SAME: dict | None = None      # what every pass of one run() makes alike, pickled; None outside run()


def _once(name: str, make):
    """make(), or a fresh copy of what it gave an earlier pass of the same run()."""
    import pickle

    if _SAME is None:
        return make()
    if name not in _SAME:
        got = make()
        _SAME[name] = pickle.dumps(got, protocol=pickle.HIGHEST_PROTOCOL)
        return got
    return pickle.loads(_SAME[name])


def run(match_id: str, *args, **kw) -> dict:
    """run_passes(); the steps its passes have in common are done once (the detections, the tracklets, the matcher's scores)."""
    global _SAME
    _SAME = {}
    try:
        rep = run_passes(match_id, *args, **kw)
        return _settled(match_id, rep, lambda: run_passes(match_id, *args, **kw), **dict(zip(RUN_ARGS, args)) | kw)
    finally:
        _SAME = None


RUN_ARGS = ("use_appearance", "sheet", "split", "auto_identity", "position_offset", "identity_source")


def _settled(match_id: str, rep: dict, again: Callable[[], dict], auto_identity: bool | None = None,
             identity_source: str | None = None, **_) -> dict:
    """The match once more when a robot carries a partner's name for some seconds (names_again), with combined naming only."""
    from .identity import enabled
    from .identity_combine import enabled as combined

    if (not names_again.enabled() or not (enabled() if auto_identity is None else auto_identity)
            or not (combined() if identity_source is None else identity_source == "combined")):
        return rep
    return names_again.settle(match_id, rep, again)


@dataclass
class Draft:
    """A pass of run_passes before its names, checks and files, which finish() makes."""
    speeds: pd.DataFrame      # frame, slot, speed_mps as tracks.csv would have them
    views: bool               # the alliance views showed something
    log: dict
    runtime_s: float
    finish: Callable[[], dict]


@TM.part("comparing the passes")
def run_passes(match_id: str, use_appearance: bool = True, sheet: bool = True, split: bool = True,
        auto_identity: bool | None = None, position_offset: float | None = None,
        identity_source: str | None = None) -> dict:
    """Track one match (see _run for the arguments).

    With alliance views in the tracker in strict mode (track_views.strict, experiment 76 part 3) the match is tracked
    in passes. Pass 0 has the views off: each slot's top speed without views. Then views-on passes: each one leaves
    out the view observations that earlier passes refused (a team contradicted by end-view reads, a join no robot can
    make, a robot made too fast near a view piece) and, for every slot whose top speed is more than
    track_views.SPEED_MARGIN above its pass-0 top speed, all of that slot's view observations (or, when it has none
    left, all of its alliance's); the stitching runs again without them, so no chain is joined through a refused view
    piece. A pass that refuses nothing is the result; when nothing is left to refuse but a slot is still faster, or
    after track_views.MAX_PASSES, the match is tracked with no view observation at all.
    Which pass is the result is only known after it, so a pass stops before names, checks and files (Draft) and only the result is finished.
    A match whose views showed nothing at all is its own pass 0."""
    from . import stalls as ST
    from . import track_joint as TJ
    from . import track_views as TV

    args = (match_id, use_appearance, sheet, split, auto_identity, position_offset, identity_source)
    if not (TV.enabled() and TV.strict()):
        return _run(*args)
    od = out_dir(match_id)

    def one(drop=None, views=True) -> Draft:
        old = os.environ.get(TV.ENV)
        if not views:
            os.environ[TV.ENV] = "0"
        t = time.perf_counter()
        try:
            return _run(*args[:2], False, *args[3:], _view_drop=drop, _draft=True)
        finally:
            TM.whole(f"pass {len(passes) + 1}" if views else "pass without the alliance views", time.perf_counter() - t)
            if old is None:
                os.environ.pop(TV.ENV, None)
            else:
                os.environ[TV.ENV] = old

    def top(p: Draft) -> dict:
        return p.speeds.groupby("slot").speed_mps.max().to_dict()

    joint = TJ.active(match_id)
    ref: dict = {}
    drop: frozenset = frozenset()
    every: frozenset | None = None   # set when the next pass is the last: no view observation at all
    passes: list = []
    for k in range(TV.MAX_PASSES + 1):
        TV.LAST_DROP, TV.LAST_SLOT_OBS, TV.LAST_ALL, TJ.LAST_USED = frozenset(), {}, frozenset(), {}
        TV.DETAILS.clear()
        last = every is not None
        this = one(every if last else drop)
        if k == 0 and TV.DETAILS:   # the seen-twice measures of the first views-on pass, for checking the check
            pd.DataFrame(TV.DETAILS, columns=TV.DETAIL_COLUMNS).to_csv(
                work_dir(match_id, "track") / "seen_twice_pass1.csv", index=False)
        sp = top(this)
        checks = set(TV.LAST_DROP) - drop
        slot_obs, all_obs = TV.LAST_SLOT_OBS, TV.LAST_ALL
        if k == 0 and not joint:
            ref = top(one(views=False)) if this.views else sp   # nothing seen in the views: this pass was the one without them
        if joint and not last:   # a repaired chain may be faster: only what no robot can do counts, and only then the
            fast = {s: TJ.near_fast(this.speeds, s) for s, v in sp.items() if v > TV.SPEED_CAP}   # match is
            if fast and not ref:                                                   # tracked without the views
                ref = top(one(views=False))
            rising = sorted(s for s in fast if sp[s] > ref.get(s, np.inf) + TV.SPEED_MARGIN)
        else:
            rising = [] if joint else sorted(s for s, v in sp.items() if np.isfinite(v)
                                             and v > ref.get(s, np.inf) + TV.SPEED_MARGIN)
        speed: set = set()
        for s in rising:
            speed |= fast[s] if joint else slot_obs.get(s, set())
        speed -= drop | checks
        if rising and not speed:   # the slot got faster through other slots' views: its alliance's views go
            for s in slot_obs:
                if s[0] in {r[0] for r in rising}:
                    speed |= slot_obs[s]
            speed -= drop | checks
        s2 = (this.log.get("views_tracker") or {}).get("seen_twice") or {}
        passes.append({"pass": k + 1, "observations_left_out": len(every if last else drop),
                       "seen_twice": {q: s2.get(q) for q in ("explained_colour", "explained_px",
                                                             "tracklets_dropped", "observations_refused")},
                       "all_views_left_out": last, "refused_by_checks": len(checks),
                       "slots_faster_than_without_views": {s: [round(ref[s], 2), round(sp[s], 2)] for s in rising},
                       "refused_for_speed": len(speed), "runtime_s": this.runtime_s})
        if last or not (checks or rising):
            break
        drop = drop | frozenset(checks | speed)
        if (rising and not speed) or k + 1 >= TV.MAX_PASSES:   # still faster without its alliance's views, or too
            every = drop | all_obs                              # many passes: tracked without any view observation
    rep = this.finish()
    rep.setdefault("pipeline_log", {}).setdefault("views_tracker", {})["passes"] = passes
    rep["pipeline_log"]["views_tracker"]["top_speed_without_views_mps"] = {s: round(v, 3) for s, v in ref.items() if np.isfinite(v)}      # (none for a robot that did not play)
    (od / "track_report.json").write_text(json.dumps(rep, indent=2, default=_json_default))
    if sheet:
        from .track_appearance import identity_sheet

        with TM.part("sheet of robot pictures"):
            ident = json.loads((od / "identities.json").read_text())
            tr = pd.read_csv(od / "tracks.csv")
            fm = ST.frame_map(match_id)
            identity_sheet(match_id, tr if fm.empty else tr[~fm.in_cut(tr.frame.to_numpy())], ident)
    return rep


@TM.part("detections and tracklets")
def _run(match_id: str, use_appearance: bool = True, sheet: bool = True, split: bool = True,
         auto_identity: bool | None = None, position_offset: float | None = None,
         identity_source: str | None = None, _view_drop: frozenset | None = None, _draft: bool = False) -> "dict | Draft":
    """auto_identity: use automatic team reads (identity.py) besides bumper_reads.json; None = the
    FRC_IDENTITY_AUTO environment variable (off when unset).
    position_offset: metres each detection is moved away from the camera (see POSITION_OFFSET_M); None = the
    FRC_POSITION_OFFSET_M setting, 0 = off.
    identity_source (with auto_identity): "reader" = the reader's auto_reads.json, as before;
    "matcher" = the matcher's match_reads.json (matcher first, identity_match.py): its reads label tracklets like
    automatic reads, slots they name get named_by "matcher", and there is no vote fill (no scores file);
    "combined" = the reader's reads plus the matcher's by experiment 71's rule (identity_combine.py). None means
    "combined" when FRC_IDENTITY_MODE is combined (the default, also unset or empty), else "reader". In combined,
    a match the matcher cannot serve is named by the reader's reads alone, the reason in the combine log
    (identity_combine.fallback_reason).
    _draft: stop before names, checks and files and give a Draft."""
    if identity_source not in (None, "reader", "matcher", "combined"):
        raise ValueError(f"identity_source must be reader, matcher or combined, not {identity_source!r}")
    if identity_source is None:
        from .identity_combine import enabled as combined_enabled

        if combined_enabled():
            identity_source = "combined"
    if position_offset is None:
        position_offset = position_offset_m()
    if auto_identity is None:
        from .identity import enabled

        auto_identity = enabled()
    cfg.use_match(match_id)
    t_start = time.time()
    od = out_dir(match_id)
    wd = work_dir(match_id, "track")
    from .field import check_camera, composite_camera_limits

    def camera():
        c = load_calibration(match_id)
        return c, check_camera(c.camera, limits=composite_camera_limits(match_id))[1].get("hard")

    cal, hard = _once("camera", camera)
    if hard:   # fail here, readably, not as a non-finite MILP cost later (2026onwat qm52-57)
        raise RuntimeError(f"{match_id}: the calibration (from {cal.meta.get('reused_from') or match_id}) cannot map the "
                           f"field to image points one to one: " + "; ".join(hard) + ". Re-calibrate this camera "
                           f"position (see README, batch calibration).")
    from .overlay import require_events

    ev = require_events(match_id)   # clear error (not a TypeError) when the score bar gave no match period
    m_start, m_end = ev["match_start"], ev["match_end"]
    log: dict = {}
    f_lo, f_end, log["track_window"] = track_window(ev, video_frames(match_id))
    log["end_frame"] = f_end
    print(f"tracking frames {f_lo}..{f_end} (output from {max(m_start, f_lo)}, buzzer at {m_end})", flush=True)
    # broadcast stalls (stalls.py, on by default; FRC_STALL_CUT=0 off): frames that are not match time (a frozen
    # picture and a replay of footage already shown) are left out and the tracker works on MATCH frames, in which the
    # frames on either side of a cut are consecutive. Video frames are kept for the files read (v_* below) and every
    # file written. No cut: fm is empty and nothing below differs from before.
    from . import stalls as ST

    fm = ST.frame_map(match_id)
    v_lo, v_end, v_start, v_mend = f_lo, f_end, m_start, m_end
    if not fm.empty:
        rec = ST.for_match(match_id)
        log["broadcast_stalls"] = {"rule": ST.RULE, **fm.as_dict(), "cut_s": rec.get("cut_s"),
                                   # a hold the rule did not cut has no frames (None here)
                                   "stalls": [{k: x.get(k) for k in ("first_frame", "end_frame", "frozen",
                                                                     "rewind_frame", "offset_frames", "how")}
                                              for x in rec["stalls"]]}
        f_lo, f_end, m_start, m_end = (int(fm.to_m(x)) for x in (f_lo, f_end, m_start, m_end))
        print(f"broadcast stalls: {fm.total} frames cut ({', '.join(f'{a}-{b - 1}' for a, b in fm.cuts)}); tracking "
              f"match frames {f_lo}..{f_end}", flush=True)

    def start():
        lg: dict = {}
        d = prepare_detections(match_id, v_lo, v_end, cal, lg, offset_m=position_offset, fmap=fm)
        if not fm.empty:   # match frames from here on; vframe keeps the video frame
            d["vframe"] = d.frame.to_numpy()
            d["frame"] = fm.to_m(d.frame.to_numpy())
        tracks = build_tracklets(d)
        return d, split_at_events(tracks, d, lg) if split else tracks, lg

    d, tracks, lg = _once("start", start)
    log.update(lg)
    from . import track_joint as TJ

    TM.mark("alliance views in the tracker")
    if not tracks:
        raise RuntimeError(f"{match_id}: no robot seen in the match's frames ({f_lo}-{f_end}): look at detections.csv and the camera fit")
    if split and auto_identity and TJ.relaxed():
        tracks = split_at_reads(tracks, _bumper_reads(match_id, auto_identity, fm), d, load_summary(match_id)["teams"], log)
    joint, jo, jlog = None, None, {}
    use_joint = TJ.active(match_id)
    if use_joint:   # all views as equal witnesses (track_joint.py): field pieces a view shows to be one robot joined
        jo = TJ.observe(match_id, v_lo, v_end, d if fm.empty else d.assign(frame=d.vframe), position_offset, jlog,
                        dropk=_view_drop, fmap=fm)
        if jo is not None and not fm.empty:
            jo["vframe"] = jo.frame.to_numpy()
            jo["frame"] = fm.to_m(jo.frame.to_numpy())
        if jo is not None:
            joint = TJ.Joint(d, tracks, jo, _piece_reads(match_id, tracks, d, auto_identity, fm), jlog)
    tl = summarise_tracklets(tracks, d)
    log["tracklets"] = int(len(tl))
    log["tracklets_seeded"] = int((tl.nseed >= SEED_MIN_N).sum())
    print(f"{len(d)} detections -> {len(tl)} tracklets ({time.time() - t_start:.0f}s)", flush=True)
    # alliance views in the tracker (track_views.py, on unless FRC_VIEWS_TRACKER=0; off: tracks_m/tl_m/d_m are tracks/tl/d and
    # nothing below differs from before the setting existed)
    from . import track_views as TV

    tl_core = None
    tracks_m, tl_m, d_m, view_pairs, dv, n_field = tracks, tl, d, None, None, len(tracks)
    if TV.enabled():
        vlog: dict = jlog
        dv = jo if use_joint else \
            TV.prepare(match_id, v_lo, v_end, d if fm.empty else d.assign(frame=d.vframe), position_offset, vlog,
                       dropk=_view_drop, fmap=fm)
        if dv is not None and not fm.empty and joint is None:
            dv["vframe"] = dv.frame.to_numpy()
            dv["frame"] = fm.to_m(dv.frame.to_numpy())
        if dv is not None:
            vtr = TV.tracklets(dv, len(d)) if joint is None else \
                [{**t, "dets": [j + len(d) for j in t["dets"]]} for t in joint.free]
            dv["det_id"] = np.arange(len(d), len(d) + len(dv))
            d_m = pd.concat([d, dv[[c for c in dv.columns if c in d.columns or c in ("view",)]]], ignore_index=True)
            tracks_m = tracks + vtr
            tl_m = TV.summarise(summarise_tracklets(tracks_m, d_m), n_field)
            if joint is not None:
                tl_core, tl_m = tl_m, joint.extend(tl_m, len(d))
            view_pairs = TV.exclusive_pairs(tracks_m, n_field, d_m)
            vlog.update(view_tracklets=len(vtr), view_tracklet_observations=int(sum(len(t["dets"]) for t in vtr)),
                        exclusive_pairs=len(view_pairs))
        log["views_tracker"] = vlog
        print(f"alliance views in the tracker: {vlog.get('unclaimed', 0)} unclaimed observations -> "
              f"{vlog.get('view_tracklets', 0)} view tracklets"
              + (f" (not used: {w})" if (w := (vlog.get("observations") or {}).get("skipped")) else ""), flush=True)

    TM.mark("names and colours on the tracklets")
    feats = None
    app_cost = None
    app, app_mode = None, "q"
    teams = load_summary(match_id)["teams"]
    commodities = [(al, int(t)) for al in ALLIANCES for t in teams[al]]
    reads = fm.reads_kept(load_reads(match_id))   # video frames, none in a cut (identities, report)
    reads_m = fm.reads_to_match(reads)              # match frames (the tracker)
    # second go: names proven by the photos (names_again), held like entered reads
    firm = fm.reads_to_match(fm.reads_kept(names_again.labels(match_id)))
    read_team, read_log = reads_to_tracklets([*reads_m, *firm], tracks, d, teams)
    firm_only = set(read_team) - set(reads_to_tracklets(reads_m, tracks, d, teams)[0]) if firm else set()
    from .config import PROJECT_ROOT

    read_log["file"] = (_rel_project(reads_path(match_id), PROJECT_ROOT) if reads_path(match_id).exists()
                        else None)
    log["bumper_reads"] = read_log
    auto = None
    read_source = None
    bumper_team = None   # combined: the tracklet labels from bumper reads alone (the no-show rule counts only these)
    if auto_identity and identity_source == "combined":
        from .identity import load_auto
        from . import identity_combine as IC

        auto = load_auto(match_id)
        if auto is None:
            raise FileNotFoundError(f"{match_id}: identity_source combined but no auto_reads.json (identify not run)")
        auto = _kept_auto(auto, fm)
        read_team, read_source, alog = merge_auto_reads(fm.reads_to_match(auto["reads"]), read_team, read_log, tracks,
                                                        d, teams)
        alog["file"] = _rel_project(Path(auto["file"]), PROJECT_ROOT)
        alog["settings"] = auto["settings"]
        bumper_team = {t: tm for t, tm in read_team.items() if t not in firm_only}
        conflicts = {int(t): v for t, v in {**read_log.get("tracklets_with_conflicting_reads", {}),
                                            **alog.get("tracklets_with_conflicting_reads", {})}.items()}
        try:
            mr = _once("matcher_reads", lambda: IC.load_matcher_reads(match_id))
        except FileNotFoundError as e:   # the matcher steps did not run or failed: the reader's reads alone
            mr = None
            clog = {"rule": IC.rule_doc(), "tau": IC.TAU, "fallback": f"reader's reads only: {e}",
                    "fallback_code": getattr(e, "code", "not_run"), "matcher_reads": 0,
                    "tracklets_labelled_by_matcher": 0, "pieces_contested": 0, "pieces_with_reads": 0}
        if mr is not None:
            read_team, read_source, clog = IC.merge(fm.reads_to_match(mr["reads"]), read_team, read_source, conflicts,
                                                    tracks, d, teams)
            clog.update(pieces=mr["pieces"], pieces_labelled=mr["pieces_labelled"],
                        file=_rel_project(Path(mr["file"]), PROJECT_ROOT), **{k: mr[k] for k in ("missing", "other_events") if k in mr})
        alog["combine"] = clog
        if dv is not None and TV.reads_enabled():   # after the combined rule (field tracklets only); bumper evidence
            read_team, read_source = _view_reads(match_id, dv, tracks_m, n_field, len(d), teams, auto, read_team,
                                                 read_source, log, fm)
            bumper_team.update({t: tm for t, tm in read_team.items() if t >= n_field})
        auto = {**auto, "source": "combined", "combine": clog}
        log["auto_reads"] = alog
        print(f"automatic reads: {len(auto['reads'])} -> {alog['auto_tracklets_used']} tracklets; matcher reads "
              f"{clog['matcher_reads']} (margin >= {clog['tau']:g}) -> {clog['tracklets_labelled_by_matcher']} more "
              f"tracklets ({clog['pieces_contested']} of {clog['pieces_with_reads']} pieces contested)", flush=True)
    elif auto_identity and identity_source == "matcher":
        from .identity_match import MATCH_READS_FILE, load_match_reads

        auto = load_match_reads(match_id)
        if auto is None:
            raise FileNotFoundError(f"{match_id}: identity_source matcher but no {MATCH_READS_FILE} (match_decide not run)")
        auto = _kept_auto(auto, fm)
        read_team, read_source, alog = merge_auto_reads(fm.reads_to_match(auto["reads"]), read_team, read_log, tracks,
                                                        d, teams)
        alog["file"] = _rel_project(Path(auto["file"]), PROJECT_ROOT)
        alog["settings"] = auto["settings"]
        alog["source"] = "matcher"
        log["auto_reads"] = alog
        print(f"matcher reads: {len(auto['reads'])} -> {alog['auto_tracklets_used']} tracklets labelled", flush=True)
    elif auto_identity:
        from .identity import load_auto

        auto = load_auto(match_id)
        if auto is None:
            print(f"automatic identity on but no auto_reads.json (run `frc-vision-scout identify {match_id}`); hand "
                  f"reads only", flush=True)
            log["auto_reads"] = {"missing": "auto_reads.json not found (identify stage not run)"}
        else:
            auto = _kept_auto(auto, fm)
            read_team, read_source, alog = merge_auto_reads(fm.reads_to_match(auto["reads"]), read_team, read_log,
                                                            tracks, d, teams)
            alog["file"] = _rel_project(Path(auto["file"]), PROJECT_ROOT)
            alog["settings"] = auto["settings"]
            log["auto_reads"] = alog
            print(f"automatic reads: {len(auto['reads'])} (margin >= {auto['settings']['read_margin_used']:g}) -> "
                  f"{alog['auto_tracklets_used']} tracklets labelled", flush=True)
    rw, rsure = {}, set()
    vreads, vfree = [], {}
    if joint is not None and auto and auto.get("source") != "matcher":   # the alliance views' reads, by view piece
        st = auto.get("settings") or {}
        rlog: dict = {}
        vreads, vfree = TJ.spread_reads(joint, TJ.view_reads(match_id, joint, teams, float(
            st.get("end_read_margin", st.get("read_margin_used", 10.0))), rlog, fm), n_field)
        rlog["evidence_on_field_pieces"], rlog["free_pieces_read"] = len(vreads), len(vfree)
        log["views_tracker"]["view_reads"] = rlog
    if TJ.relaxed() and auto and auto.get("source") != "matcher":
        read_team, read_source, rw, rsure = TJ.weigh_reads(fm.reads_to_match(auto["reads"]), tracks, d, teams,
                                                           read_team, read_source or {}, log, vreads, vfree)
    if not reads and not (auto and auto["reads"]):
        print(f"no bumper reads ({reads_path(match_id)} missing or empty): teams will be left empty", flush=True)
    if use_appearance:
        from .track_appearance import load_or_compute_features

        with TM.part("robots' colours"):
            feats = _once("features", lambda: load_or_compute_features(match_id, d if fm.empty else d.assign(frame=d.vframe), v_lo, v_end))
        app = tracklet_appearance(tracks, d, feats)
        # automatic identity: FRC_IDENTITY_APP = q95 (default) | qNN | q (= q75, the hand-read rule and the
        # automatic one before 2026-12-04) | min | off (no appearance cost); hand reads only: always q
        app_mode = os.environ.get("FRC_IDENTITY_APP", "q95").strip().lower() if auto is not None else "q"
        app_cost, app_log = team_appearance_cost(app, tracks, read_team, commodities,
                                                 unread=app_mode if app_mode != "off" else "q")
        if app_mode == "off":
            app_cost = None
        if auto is not None:
            app_log["unread_team_rule"] = app_mode
        log["appearance"] = app_log
    pic_cost = {}   # experiment 99: the matcher's scores of single crops as a soft cost (off unless set)
    if auto is not None and auto.get("source") == "combined" and not auto["combine"].get("fallback"):
        from . import identity_combine as IC

        if IC.picture_weight() > 0:
            pic_cost = IC.picture_cost(fm.reads_to_match(_once("crop_scores", lambda: IC.crop_scores(match_id))), tracks, d, teams,
                                       IC.picture_weight())
            log["picture_cost"] = {"weight": IC.picture_weight(), "tracklets": len({t for t, _ in pic_cost})}

    if TJ.relaxed() and auto is not None and auto.get("source") != "matcher":
        weak = TJ.weak_cost(match_id, tracks, d, teams, fm)
        log["weak_reads_cost"] = {"tracklets": len({t for t, _ in weak})}
        pic_cost = {k: pic_cost.get(k, 0.0) + weak.get(k, 0.0) for k in {**pic_cost, **weak}}

    def with_pictures(cost):
        return {**(cost or {}), **{k: v + (cost or {}).get(k, 0.0) for k, v in pic_cost.items()}} if pic_cost else cost

    app_cost = with_pictures(app_cost)
    from .track_milp import solve

    relax = None
    if TJ.relaxed():   # reads as strong evidence, overlapping pieces, a wider jump limit (track_milp)
        from .track_milp import Relax

        relax = Relax(weight=rw, sure=rsure)
        if n_field < len(tracks_m):
            relax.known = TV.known(tracks_m, n_field, d_m, read_team, rw)
            relax.ends = {t for t in read_team if t >= n_field and rw.get(t, 1.0) >= 1}
            log["views_tracker"]["named_beside_a_field_piece"] = len(relax.known)
    TM.mark("joining the tracklets (solver)")
    paths = solve(tracks_m, tl_m, d_m, f_lo, f_end, commodities, read_team, app_cost, log, extra_pairs=view_pairs,
                  relax=relax, held=joint.held if joint is not None else None,
                  core=tl_core)
    # no-show rule (track_noshow.py): an alliance whose third robot the detector never sees together with the other
    # two, and whose only unread team has a weak chain, played with two robots; that team's chain is dropped and the
    # alliance stitched again with two chains. Decision "none" for both alliances leaves everything as before.
    # Also: a team the official record disqualified, and a team listed in no_show_checks.json (checked on video).
    TM.mark("no-shows (and joining again)")
    from .track_noshow import (LIST_FILE, absent_teams, alliance_presence, chain_share, checked_doubtful, checked_list, checked_played,
                               decide, disqualified)

    chain_frames = {team: {f for tid in paths[k] if tid < n_field for f in tracks[tid]["frames"]}
                    for k, (_, team) in enumerate(commodities)}   # field tracklets only (view tracklets: track_views)
    no_show_labels = read_team if bumper_team is None else bumper_team   # combined: matcher labels are not reads here
    read_teams = {team for k, (_, team) in enumerate(commodities)
                  if any(no_show_labels.get(t) == team for t in paths[k])}
    noshow = decide(alliance_presence(d, m_start, m_end), {al: [t for a, t in commodities if a == al] for al in ALLIANCES},
                    read_teams, {t: chain_share(dict.fromkeys(fr), m_start, f_end) for t, fr in chain_frames.items()},
                    dq=disqualified(cfg.load_match_info(match_id), cfg.DATA_DIR / "tba"),
                    listed=checked_list(out_dir(match_id) / LIST_FILE),
                    played=checked_played(out_dir(match_id) / LIST_FILE), unsure=checked_doubtful(out_dir(match_id) / LIST_FILE))
    log["no_show"] = noshow
    # flagged alliances (possible_no_show): the teams that may not have played keep their tracks, but are marked
    # "doubtful" in identities.json / identity.json so their numbers stay off the site (dashboard_export.py)
    doubt = {al: {"teams": r["doubtful_teams"], "note": r.get("note"), "reason": r["reason"], "each": r.get("doubt_each")}
             for al, r in noshow.items() if r["decision"] == "flag" and r.get("doubtful_teams")}
    doubt |= {al: r["doubt"] for al, r in noshow.items() if r.get("doubt")}      # one team absent, another nobody could settle
    # one team, or two when the checked list names two
    absent = {al: absent_teams(r) for al, r in noshow.items() if r["decision"] == "empty"}
    if absent:   # reads of an absent team (only possible for a listed team) can no longer constrain a chain
        gone = {t for ts in absent.values() for t in ts}
        read_team = {k: v for k, v in read_team.items() if v not in gone}

    def slot_info(paths, commodities, al):
        info = []
        for k, (al_k, team) in enumerate(commodities):
            if al_k != al:
                continue
            p = paths[k]
            dets = {}
            for tid in p:
                if tid >= n_field:   # a view tracklet (track_views): its observations are not field detections
                    continue
                for i, f in zip(tracks[tid]["dets"], tracks[tid]["frames"]):
                    dets[f] = i
            fs = sorted(dets)
            near_start = [dets[f] for f in fs if f <= m_start + 90] or [dets[fs[0]]]
            info.append((float(np.median(d.fy.to_numpy()[near_start])), dets, p, team))
        return info

    first_rank = {}
    if absent:
        # the first stitching's slot order of the emptied alliance (position at match start), kept for the two robots
        # that played and the absent team, so slot-keyed inputs and analyses (dashboard extras, hand checks) stay valid
        first_sets = {al: [set(r[2]) for r in sorted(slot_info(paths, commodities, al), key=lambda r: r[0])]
                      for al in absent}
        first_paths, first_comm = paths, commodities
        commodities = [(al, t) for al, t in commodities if t not in absent.get(al, {})]
        if app is not None and app_mode != "off":
            app_cost, _ = team_appearance_cost(app, tracks, read_team, commodities, unread=app_mode)
            app_cost = with_pictures(app_cost)
        rlog: dict = {}
        paths = solve(tracks_m, tl_m, d_m, f_lo, f_end, commodities, read_team, app_cost, rlog, extra_pairs=view_pairs,
                      relax=relax, held=joint.held if joint is not None else None,
                  core=tl_core)
        # the alliance that kept three robots keeps its first-stitching chains (the re-stitch is only for the emptied
        # one), unless a tracklet would then sit on two chains
        kept = {k: first_paths[first_comm.index(c)] if c[0] not in absent else paths[k] for k, c in enumerate(commodities)}
        used = [tid for p in kept.values() for tid in p]
        if len(used) == len(set(used)):
            paths = kept
            rlog["other_alliance"] = "first stitching kept"
        else:
            rlog["other_alliance"] = "re-stitched (a tracklet would sit on two chains)"
        log["no_show"]["restitch_log"] = rlog
        # each chain that played takes the first-stitching slot it shares most tracklets with (chain labels of unread
        # teams are arbitrary in the stitching, so this goes by tracklets, not by team); the absent team takes the
        # slot left over
        for al in absent:
            ranks, cand = {}, []
            for k, (al_k, team) in enumerate(commodities):
                if al_k == al:
                    cand += [(-len(set(paths[k]) & fs), i, team) for i, fs in enumerate(first_sets[al])]
            for _, i, team in sorted(cand):
                if team not in ranks and i not in ranks.values():
                    ranks[team] = i
            left = [i for i in range(len(first_sets[al])) if i not in ranks.values()]
            for t in absent[al]:
                ranks[t] = left.pop(0) if left else len(first_sets[al])
            first_rank[al] = ranks
        print(f"no-show rule: {', '.join(f'{al} {t}' for al, ts in absent.items() for t in ts)} judged absent; "
              f"alliance re-stitched with {' and '.join(str(3 - len(ts)) for ts in absent.values())} robot(s)", flush=True)
    TM.mark("smoothing the paths")
    slot_dets, slot_team, slot_paths = {}, {}, {}
    slot_vdets: dict = {}
    absent_slots = {}
    for al in ALLIANCES:
        info = slot_info(paths, commodities, al)
        for t in absent.get(al, {}):   # an absent team keeps a slot without a chain
            info.append((float("inf"), {}, [], t))
        # slot order: position at match start, far side (small y) first; unless match.json pins
        # "slot_teams" (slot -> team), which keeps slot-keyed hand inputs (shots/truth.json,
        # fuel/eye_checks.json) valid when a near tie in start position flips with new detections.
        # An emptied alliance keeps the order of the first stitching (the absent team keeps the slot it had).
        pin = {int(t): s for s, t in cfg.load_match_info(match_id).get("slot_teams", {}).items()
               if s.startswith(al[0].upper())}
        if pin and all(r[3] in pin for r in info):
            info.sort(key=lambda r: pin[r[3]])
            log[f"slot_order_{al}"] = "pinned by match.json slot_teams"
        elif al in first_rank:
            info.sort(key=lambda r: first_rank[al].get(r[3], len(info)))
            log[f"slot_order_{al}"] = "first stitching's order (no-show rule)"
        else:
            info.sort(key=lambda r: r[0])
        for k, (_, dets, p, team) in enumerate(info):
            slot = f"{al[0].upper()}{k + 1}"
            slot_dets[slot], slot_team[slot], slot_paths[slot] = dets, team, p
            if dv is not None:   # the chain's view observations (row index into dv), by frame
                slot_vdets[slot] = TV.by_frame(p, tracks_m, n_field, len(d), dets)
            log[f"{slot}_tracklets"] = len(p)
            if team in absent.get(al, {}):
                absent_slots[slot] = {"team": int(team), "reason": absent[al][team]["reason"],
                                      "basis": absent[al][team].get("basis") or noshow[al].get("basis"), "note": absent[al][team]["note"]}

    slot_tied: dict = {}
    if joint is not None:   # the view boxes tied to the chain's field pieces: frame -> rows of dv
        for slot, p in slot_paths.items():
            slot_tied[slot] = {}
            fld = [tid for tid in p if tid < n_field]
            for a, tid, b in zip([None] + fld[:-1], fld, fld[1:] + [None]):   # a view's look past a piece's own ends
                lo = tracks[a]["frames"][-1] if a is not None else -1       # stops where the chain's next piece is
                hi = tracks[b]["frames"][0] if b is not None else 1 << 60
                f0, f1 = tracks[tid]["frames"][0], tracks[tid]["frames"][-1]
                for f, js in joint.tied[tid].items():
                    if f0 <= f <= f1 or lo < f < hi:
                        slot_tied[slot].setdefault(f, []).extend(js)
    vpieces: dict = {}
    view_refused: set = set()   # dv rows of view tracklets the strict checks refused (left out of a second pass)
    if dv is not None and TV.strict():   # track_views strict mode: each slot's view tracklets, team-checked
        for slot, p in slot_paths.items():
            vpieces[slot] = {int(tid): [(int(f), int(i) - len(d)) for i, f in zip(tracks_m[tid]["dets"], tracks_m[tid]["frames"])]
                             for tid in p if tid >= n_field}
        tlog: dict = {}
        er = TV.load_end_reads(match_id, v_start, v_mend)
        if er is not None and not fm.empty:
            er = fm.to_match_rows(er).reset_index(drop=True)
        gone = TV.team_check(er, vpieces, dv, slot_team, teams, tlog)
        log["views_tracker"]["team_check"] = tlog
        log["views_tracker"]["dropped_team"] = len(gone)
        slog: dict = {}
        from .views import match_views

        s_gone, s_rows = TV.seen_twice(vpieces, dv, slot_dets, d, TV.FITS, match_views(match_id), slog)
        log["views_tracker"]["seen_twice"] = slog
        gone |= s_gone
        for slot in vpieces:   # explained observations of kept tracklets: refused one by one
            for tid, ob in vpieces[slot].items():
                if tid in s_gone:
                    continue
                for f, j in [x for x in ob if x[1] in s_rows]:
                    if slot_vdets[slot].get(f) == j:
                        slot_vdets[slot].pop(f)
                    view_refused.add(j)
                vpieces[slot][tid] = [x for x in ob if x[1] not in s_rows]
            vpieces[slot] = {t: ob for t, ob in vpieces[slot].items() if ob}
        blog: list = []
        gone |= TV.bridge_check(vpieces, slot_dets, d[["fx", "fy"]].to_numpy(float), cfg.FPS, blog)
        log["views_tracker"]["bridge_check"] = blog
        log["views_tracker"]["dropped_bridge"] = len(blog)
        for slot in vpieces:
            for tid in [t for t in vpieces[slot] if t in gone]:
                view_refused |= TV.forget(vpieces[slot].pop(tid), slot_vdets[slot])
    frames = np.arange(f_lo, f_end + 1)
    F = d[["fx", "fy"]].to_numpy(float)
    d_cxx = d.cxx.to_numpy(float) + 0.01
    d_cxy = d.cxy.to_numpy(float)
    d_cyy = d.cyy.to_numpy(float) + 0.01
    if dv is not None:
        dv_F = dv[["fx", "fy"]].to_numpy(float)
        dv_cxx, dv_cxy, dv_cyy = dv.cxx.to_numpy(float), dv.cxy.to_numpy(float), dv.cyy.to_numpy(float)
    rejected = {}
    meas = {}
    XS, USED = {}, {}
    for slot in SLOTS:
        meas[slot] = {}
        if slot in absent_slots:   # no robot: no position (NaN is never inside a hub or near another robot)
            XS[slot], USED[slot] = np.full((len(frames), 4), np.nan), np.zeros(len(frames), bool)
            continue
        for f, i in slot_dets[slot].items():
            cxy_i = d_cxy[i]
            meas[slot][f] = (F[i], np.array([[d_cxx[i], cxy_i], [cxy_i, d_cyy[i]]]))
        for f, j in slot_vdets.get(slot, {}).items():   # view observations (track_views; never in a field frame)
            meas[slot][f] = (dv_F[j], np.array([[dv_cxx[j], dv_cxy[j]], [dv_cxy[j], dv_cyy[j]]]))
        for f, js in slot_tied.get(slot, {}).items():   # every camera that sees the robot at this frame, together
            i = slot_dets[slot].get(f)
            zs = [dv_F[j] for j in js] + ([F[i]] if i is not None else [])
            cs = [(dv_cxx[j] + TJ.FIT_VAR, dv_cxy[j], dv_cyy[j] + TJ.FIT_VAR) for j in js] + \
                ([(d_cxx[i], d_cxy[i], d_cyy[i])] if i is not None else [])
            meas[slot][f] = TJ.fuse(np.array(zs), np.array(cs))
        XS[slot], USED[slot] = smooth_slot(frames, meas[slot], stop_frame=m_end)
    # coasted stretches: physical constraints (not inside a hub, not overlapping another robot)
    pseudo = {s: {} for s in SLOTS}
    cam_xy = camera_ground_xy(cal)
    clog = {}
    for it in range(CONSTRAINT_ITERS):
        new = constraint_pseudo(frames, XS, USED, cam_xy)
        clog[f"pass_{it + 1}"] = {s: len(v) for s, v in new.items() if v}
        if not any(new.values()):
            break
        for s, v in new.items():
            if v:
                pseudo[s].update(v)
                XS[s], USED[s] = smooth_slot(frames, meas[s], pseudo[s], stop_frame=m_end)
    clog["pseudo_measurement_frames"] = {s: len(v) for s, v in pseudo.items()}
    if any(vpieces.values()):   # track_views strict mode: drop view tracklets that make a robot too fast; smooth again
        X0 = {}
        for slot, pcs in vpieces.items():
            if pcs:
                vf = {f for o in pcs.values() for f, _ in o if f in slot_vdets[slot]}
                X0[slot] = smooth_slot(frames, {f: m for f, m in meas[slot].items() if f not in vf}, stop_frame=m_end)[0]
        slog: list = []
        for _ in range(TV.SPEED_ROUNDS):
            gone = TV.speed_check(frames, XS, X0, vpieces, m_start, m_end, slog)
            if not gone:
                break
            for slot in vpieces:
                for tid in [t for t in vpieces[slot] if t in gone]:
                    view_refused |= TV.forget(vpieces[slot].pop(tid), slot_vdets[slot], meas[slot], slot_tied.get(slot, {}))
            pseudo = {s: {} for s in SLOTS}
            for slot in SLOTS:
                if slot not in absent_slots:
                    XS[slot], USED[slot] = smooth_slot(frames, meas[slot], stop_frame=m_end)
            for it in range(CONSTRAINT_ITERS):
                new = constraint_pseudo(frames, XS, USED, cam_xy)
                if not any(new.values()):
                    break
                for s, v in new.items():
                    if v:
                        pseudo[s].update(v)
                        XS[s], USED[s] = smooth_slot(frames, meas[s], pseudo[s], stop_frame=m_end)
        log["views_tracker"]["speed_check"] = slog
        log["views_tracker"]["dropped_speed"] = len(slog)
    log["coast_constraints"] = clog
    filled = None
    if TG.enabled():   # other places for the frames no camera saw (track_gaps.py); off: nothing below differs from before
        boxes = {s: np.full((len(frames), 5), np.nan) for s in SLOTS}
        box = d[["x0", "y0", "x1", "y1", "by"]].to_numpy(float)
        for s in SLOTS:
            for f, i in slot_dets[s].items():
                boxes[s][f - f_lo] = box[i]
        filled = {s: x.copy() for s, x in XS.items()}
        away = TG.camera_away(fm.to_v(frames), fm.to_v(d.frame.unique()), other_camera_frames(match_id))
        log["hidden_places"] = {"version": TG.VERSION, "frames_camera_away": int(away.sum()),
                                **TG.fill(filled, USED, boxes, lambda p: cal.field_to_image(np.c_[p, np.full(len(p), BUMPER_H)]), cfg.FPS, away)}
    TM.mark("making the rows")
    frames_out = frames[frames >= m_start]
    t_out = np.round(fm.to_v(frames_out) / cfg.FPS, 4)   # video time (frames_out are match frames until written)
    out_start = int(np.searchsorted(frames, m_start))
    d_x0 = d.x0.to_numpy(float)
    d_y0 = d.y0.to_numpy(float)
    d_x1 = d.x1.to_numpy(float)
    d_y1 = d.y1.to_numpy(float)
    d_conf = d.conf.to_numpy(float)
    slot_dfs, hidden = [], []
    view_rows: list = []
    from .views import VIEW_STEP
    n_out = len(frames_out)
    for slot in SLOTS:
        dets = slot_dets[slot]
        xs, used = XS[slot], USED[slot]
        rejected[slot] = int(len(meas[slot]) - used.sum())
        al = "red" if slot[0] == "R" else "blue"
        if slot in absent_slots:   # six rows per frame are kept; the absent robot's rows carry no position
            nan_col = np.full(n_out, np.nan)
            slot_dfs.append(pd.DataFrame({
                "frame": frames_out, "t": t_out, "slot": slot, "team": None, "alliance": al,
                "x_m": nan_col, "y_m": nan_col, "vx_mps": nan_col, "vy_mps": nan_col, "speed_mps": nan_col,
                "u_px": nan_col, "v_px": nan_col, "x0": nan_col, "y0": nan_col, "x1": nan_col, "y1": nan_col,
                "det_conf": nan_col, "status": "absent", "zone": None,
            }))
            continue
        xs[:, 0] = np.clip(xs[:, 0], X_MIN, X_MAX)
        xs[:, 1] = np.clip(xs[:, 1], 0.2, FIELD_WIDTH - 0.2)
        uv = cal.field_to_image(np.c_[xs[:, :2], np.full(len(xs), BUMPER_H)])
        zones = zone_of(xs[:, :2])
        xs_o = xs[out_start:]
        uv_o = uv[out_start:]
        used_o = used[out_start:]
        x0_o = np.full(n_out, np.nan)
        y0_o = np.full(n_out, np.nan)
        x1_o = np.full(n_out, np.nan)
        y1_o = np.full(n_out, np.nan)
        cf_o = np.full(n_out, np.nan)
        st_o = np.full(n_out, "coasted", dtype=object)
        for j, f in enumerate(frames_out.tolist()):
            if used_o[j]:
                i = dets.get(f)
                if i is not None:
                    x0_o[j] = d_x0[i]; y0_o[j] = d_y0[i]; x1_o[j] = d_x1[i]; y1_o[j] = d_y1[i]
                    cf_o[j] = d_conf[i]
                    st_o[j] = "detected"
        slot_dfs.append(pd.DataFrame({
            "frame": frames_out, "t": t_out, "slot": slot, "team": None, "alliance": al,
            "x_m": xs_o[:, 0], "y_m": xs_o[:, 1], "vx_mps": xs_o[:, 2], "vy_mps": xs_o[:, 3],
            "speed_mps": np.hypot(xs_o[:, 2], xs_o[:, 3]), "u_px": uv_o[:, 0], "v_px": uv_o[:, 1],
            "x0": x0_o, "y0": y0_o, "x1": x1_o, "y1": y1_o, "det_conf": cf_o,
            "status": st_o, "zone": zones[out_start:],
        }))
        if filled is not None and slot not in absent_slots:   # into a file of their own (track_gaps.py): tracks.csv keeps the smoother's
            g, k = filled[slot][out_start:], ~used_o & (filled[slot] != XS[slot]).any(1)[out_start:]
            g[:, 0], g[:, 1] = np.clip(g[:, 0], X_MIN, X_MAX), np.clip(g[:, 1], 0.2, FIELD_WIDTH - 0.2)
            g_uv = cal.field_to_image(np.c_[g[:, :2], np.full(len(g), BUMPER_H)])
            hidden.append(pd.DataFrame({"frame": fm.to_v(frames_out), "slot": slot, **dict(zip(
                TG.COLUMNS, (*g.T, np.hypot(g[:, 2], g[:, 3]), *g_uv.T, zone_of(g[:, :2]))))})[k])
        if dv is not None:   # track_views: pos_state d / v / c, and the view observations used
            from .side_views import base

            vd = {**{f: js[0] for f, js in slot_tied.get(slot, {}).items() if f not in dets}, **slot_vdets.get(slot, {})}
            vk = np.array([j for j, f in enumerate(frames_out.tolist()) if used_o[j] and f in vd], int)
            seen_v = TV.fill(vk, st_o == "detected", n_out, VIEW_STEP)
            slot_dfs[-1]["pos_state"] = np.where(st_o == "detected", "d", np.where(seen_v, "v", "c"))
            for j in vk.tolist():
                r = dv.iloc[vd[int(frames_out[j])]]
                view_rows.append({"frame": int(fm.to_v(int(frames_out[j]))), "slot": slot, "view": base(str(r.view)), "x0": r.x0, "y0": r.y0,
                                  "x1": r.x1, "y1": r.y1, "conf": r.conf, "fx": round(float(r.fx), 3),
                                  "fy": round(float(r.fy), 3), "cut": int(bool(r.cut))})
    log["innovation_outliers_rejected"] = rejected
    tr = pd.concat(slot_dfs, ignore_index=True)
    if not fm.empty:   # back to video frames; each cut frame holds the last frame before its cut (not match time)
        tr["frame"] = fm.to_v(tr.frame.to_numpy())
        tr = hold_cut_rows(tr, fm)
    for c in COLUMNS:
        if c not in tr:
            tr[c] = None
    if dv is not None and TV.strict():   # the first pass's refusals, for track.run's second pass
        fcol = "frame" if fm.empty else "vframe"   # the next pass's prepare sees video frames

        at = dict(zip(dv.index.tolist(), zip(*(dv[c].tolist() for c in ("view", fcol, "bx", "by")))))      # plain values: a row look-up in pandas takes 0.2 ms

        def keys(rows):
            return frozenset(TV.obs_key(*at[j]) for j in rows)

        TV.LAST_DROP = keys(view_refused)
        TV.LAST_SLOT_OBS = {s: set(keys([j for p in vpieces[s].values() for _, j in p])) for s in vpieces}
        TV.LAST_ALL = keys(range(len(dv)))
        if joint is not None:
            TJ.LAST_USED = {s: [(int(dv[fcol].iat[j]), TV.obs_key(*at[j]))
                                for j in {*[j for js in slot_tied.get(s, {}).values() for j in js],
                                          *slot_vdets.get(s, {}).values()}] for s in SLOTS}
    if dv is None and TV.enabled() and TV.strict():   # strict mode with no view observation left: same columns
        tr["pos_state"] = np.where(tr.slot.isin(list(absent_slots or [])), "",
                                   np.where(tr.status == "detected", "d", "c"))
        log.setdefault("views_tracker", {})["robot_frames_view_seen"] = 0
    if dv is not None:
        tr["pos_state"] = tr["pos_state"].fillna("")
        log["views_tracker"]["robot_frames_view_seen"] = int((tr.pos_state == "v").sum())
        log["views_tracker"]["view_observations_used"] = len(view_rows)

    @TM.part("names, and writing the tracks")
    def finish() -> dict:
        nonlocal d, slot_dets, tr
        # ---- identities
        from .track_identity import assign_identities

        tr_kept = tr if fm.empty else tr[~fm.in_cut(tr.frame.to_numpy())]   # match frames only (identities, summary)
        tracks_v = tracks_m if fm.empty else [{**t, "frames": [int(x) for x in fm.to_v(np.asarray(t["frames"], np.int64))]}
                                              for t in tracks_m]   # tracklet frames as video frames (identities.json)
        if auto is None:
            ident = assign_identities(match_id, tr_kept, slot_team, slot_paths, read_team, reads, tracks_v,
                                      absent=absent_slots or None, doubt=doubt or None)
        else:
            ident = assign_identities(match_id, tr_kept, slot_team, slot_paths, read_team, reads, tracks_v,
                                      auto={**auto, "no_show": noshow, "read_source": {
                                          **(read_source or {}),
                                          **dict.fromkeys(firm_only & set(read_source or {}), "matcher")}},
                                      absent=absent_slots or None, doubt=doubt or None)
        tr["team"] = tr.slot.map(lambda s: ident[s]["team"]).astype("Int64")
        tr = tr[COLUMNS + (["pos_state"] if "pos_state" in tr else [])].sort_values(
            ["frame", "slot"], key=lambda s: s.map(SLOTS.index) if s.name == "slot" else s)
        for c in ("x_m", "y_m", "vx_mps", "vy_mps", "speed_mps"):
            tr[c] = tr[c].astype(float).round(3)
        for c in ("u_px", "v_px", "x0", "y0", "x1", "y1"):
            tr[c] = tr[c].astype(float).round(1)
        tr.to_csv(od / "tracks.csv", index=False)
        TG.write(od, hidden if filled is not None else None)
        # the summary, checks and sheet below read the written rows (rounded, final teams), as before the stall cut
        tr_kept = tr if fm.empty else tr[~fm.in_cut(tr.frame.to_numpy())]
        if dv is not None:
            pd.DataFrame(view_rows, columns=["frame", "slot", "view", "x0", "y0", "x1", "y1", "conf", "fx", "fy", "cut"]).sort_values(
                ["frame", "slot"]).to_csv(od / "view_positions.csv", index=False)
        elif (od / "view_positions.csv").exists() and TV.enabled():
            (od / "view_positions.csv").unlink()
        auto_summary = ident.pop("_automatic", None)
        (od / "identities.json").write_text(json.dumps(ident, indent=2, default=_json_default))
        if auto_summary is not None:
            (od / "identity.json").write_text(json.dumps(auto_summary, indent=2, default=_json_default))
        elif (od / "identity.json").exists():
            # left by an earlier run with automatic identity: it no longer describes these tracks (the dashboard export
            # would otherwise show its flags); only the opt-in ever writes this file
            (od / "identity.json").unlink()
            print("removed identity.json of an earlier automatic-identity run (not used this time)", flush=True)
        print(f"wrote tracks.csv ({len(tr)} rows) ({time.time() - t_start:.0f}s)", flush=True)

        slot_dets_m = slot_dets   # match frames (the joins below)
        # keep intermediate state for verification / debugging (video frames)
        if not fm.empty:
            d = d.assign(frame=d.vframe).drop(columns="vframe")
            slot_dets = {s: {int(fm.to_v(f)): i for f, i in v.items()} for s, v in slot_dets.items()}
        d.to_csv(wd / "detections_prepared.csv", index=False)
        _video_tl(tl, fm).to_csv(wd / "tracklets.csv", index=False)
        json.dump({s: {str(k): int(v) for k, v in slot_dets[s].items()} for s in SLOTS},
                  open(wd / "slot_dets.json", "w"))
        from .identity_certainty import enabled as certainty_enabled, smooth_joins, write_joins

        if certainty_enabled():   # experiment 71 (on by default; FRC_IDENTITY_CERTAINTY=0 turns it off): the chains' joins
            write_joins(od / "identity_joins.json", slot_paths, tracks_m, None if fm.empty else fm.to_v,
                        held=set(joint.held) if joint is not None else None,
                        reads=TJ.reads_on(slot_paths, vreads, vfree) if joint is not None else None,
                        smooth=smooth_joins(slot_paths, tracks_m, slot_dets_m, F, n_field) if TJ.relaxed() else None)
        if dv is not None:
            _video_tl(tl_m[tl_m.tid >= n_field].assign(view=[t["view"] for t in tracks_m[n_field:]]), fm).to_csv(
                wd / "view_tracklets.csv", index=False)

        from .track_report import robot_summary, verify

        TM.mark("checks and report")
        summ = robot_summary(match_id, TG.shown(tr_kept, od), ev,
                             doubtful={s for s in SLOTS if isinstance(ident.get(s), dict) and ident[s].get("doubtful")})
        summ.to_csv(od / "robot_summary.csv", index=False)
        rep = verify(match_id, tr_kept, d, cal, ev, feats, slot_dets, log)
        if reads:
            rep["identity"]["read_holdout"] = read_holdout(tracks_m, tl_m, d_m, f_lo, f_end, commodities, reads_m, teams,
                                                           feats, use_appearance, view_pairs, tl_core)
        else:
            rep["identity"]["read_holdout"] = {"skipped": "no bumper reads"}
        if auto is not None:
            rep["identity"]["read_holdout"]["note_automatic"] = ("hand reads only; automatic reads are not held out "
                                                                 "(see identity.json)")
            rep["identity"]["automatic"] = auto_summary
        rep["version"] = RESULTS
        rep["reproducibility"] = reproducibility(match_id, od / "tracks.csv", extra=auto is not None,
                                                 setting=" ".join(x for x in (f"position_offset_m={position_offset:g}" if position_offset else "", TG.mark()) if x),
                                                 source=(auto or {}).get("source") or "reader")
        rep["pipeline_log"] = log
        rep["runtime_s"] = round(time.time() - t_start, 1)
        rep["peak_rss_mb"] = _peak_rss_mb()
        rep["runtime_note"] = ("runtime_s and peak_rss_mb are measured in-process up to writing this report, "
                               "i.e. excluding the identity sheet (which decodes ~60 video frames)")
        (od / "track_report.json").write_text(json.dumps(rep, indent=2, default=_json_default))
        print(f"tracking done ({rep['runtime_s']:.1f}s, peak RSS {rep['peak_rss_mb']:.0f} MB); "
              f"tracks.csv identical to previous run with same code+inputs: "
              f"{rep['reproducibility']['identical_to_previous_run']}", flush=True)
        if sheet:
            from .track_appearance import identity_sheet

            TM.mark("sheet of robot pictures")
            identity_sheet(match_id, tr_kept, ident)
        print(f"done ({time.time() - t_start:.0f}s, peak RSS {_peak_rss_mb():.0f} MB)", flush=True)
        return rep

    if _draft:
        return Draft(tr[["frame", "slot"]].assign(speed_mps=tr.speed_mps.astype(float).round(3)), dv is not None, log,
                     round(time.time() - t_start, 1), finish)
    return finish()


def _peak_rss_mb() -> float:
    import resource
    import sys

    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / 2 ** 20 if sys.platform == "darwin" else r / 2 ** 10, 1)  # bytes on macOS, KiB on Linux


def _rel_project(p: Path, root: Path) -> str:
    """p relative to the project root (as before); the absolute path when FRC_OUT_DIR / FRC_WORK_DIR point outside it."""
    try:
        return str(Path(p).relative_to(root))
    except ValueError:
        return str(p)


def reproducibility(match_id: str, tracks_csv: Path, extra: bool = False, setting: str = "",
                    source: str = "reader") -> dict:
    """Fingerprint of this run: sha256 of the tracker code + every input file, and of tracks.csv.
    Compared with the previous run's fingerprint (data/work/<match>/track/last_run.json): if code and
    inputs are unchanged, tracks.csv must be byte-identical (the pipeline has no randomness; HiGHS is
    deterministic for a fixed model)."""
    import hashlib

    from .config import PROJECT_ROOT, video_path

    def sha(p: Path) -> str | None:
        return hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.exists() else None

    src = Path(__file__).parent
    od = out_dir(match_id)
    files = [src / f for f in ("track.py", "track_milp.py", "track_appearance.py", "track_identity.py",
                               "track_report.py", "match_window.py", "video.py",
                               "track_joint.py", "track_views.py", "track_noshow.py", "stalls.py", "native.py")]
    files += sorted((src / "native_src").rglob("*.blood"))
    files += [od / f for f in ("detections.csv", "calibration.json", "overlay_summary.json",
                               "bumper_reads.json", "identities_override.json")]
    files += [work_dir(match_id, "track") / "appearance.npz"]
    files += [p for p in (od / f for f in ("box_colours.json", "match.json", "view_cameras.json", "view_detections.csv", "no_show_checks.json"))
              if p.exists()]      # (only where there is one)
    if TG.enabled():
        files.append(src / "track_gaps.py")
    if extra and source == "matcher":   # matcher first: the matcher reads and the code that made them
        files += [src / "identity_match.py", od / "match_reads.json"]
    elif extra:   # automatic identity on (FRC_IDENTITY_AUTO): its code and inputs count too
        files += [src / "identity.py", od / "auto_reads.json", od / "auto_read_scores.csv"]
        if source == "combined":   # experiment 71: the matcher's decision and crops as well
            from .identity_match import matcher_path

            files += [src / "identity_combine.py", src / "names_again.py", matcher_path(match_id, "decide.csv.gz"),
                      matcher_path(match_id, "crops.csv.gz")]
    h = hashlib.sha256()
    for f in files:
        h.update(f"{f.name}:{sha(f)};".encode())
    if setting:   # a setting that changes the tracks is part of the run's identity (empty = nothing added)
        h.update(f"setting:{setting};".encode())
    inputs = h.hexdigest()[:16]
    out = {"code_and_inputs_sha256": inputs, "tracks_csv_sha256": sha(tracks_csv),
           "files_hashed": [_rel_project(f, PROJECT_ROOT) for f in files],
           "video": str(video_path(match_id).name)}
    state = work_dir(match_id, "track") / "last_run.json"
    if (tracks_csv.parent / TG.FILE).exists():
        out["hidden_places_csv_sha256"] = sha(tracks_csv.parent / TG.FILE)
    prev = json.loads(state.read_text()) if state.exists() else None
    if prev and prev.get("code_and_inputs_sha256") == inputs:
        out["identical_to_previous_run"] = prev.get("tracks_csv_sha256") == out["tracks_csv_sha256"]
        out["previous_run_time"] = prev.get("time")
    else:
        out["identical_to_previous_run"] = None
        out["note"] = "no previous run with the same code and inputs; run again to check determinism"
    state.write_text(json.dumps({**{k: out[k] for k in ("code_and_inputs_sha256", "tracks_csv_sha256")},
                                 "time": time.strftime("%Y-%m-%d %H:%M:%S")}))
    return out


def read_holdout(tracks, tl, d, f_lo, f_end, commodities, reads, teams, feats, use_appearance, pairs=None, core=None) -> dict:
    """Identity check that does not grade the reads with themselves: split the reads into two halves
    by alternating 20 s time blocks, re-solve the stitching with one half (constraints + appearance
    references from that half only), and check every read of the other half: is the detection it
    was read on part of the chain of the right team? Also done with no reads at all (pure motion
    + no appearance), where each chain is named after the team most of its reads belong to."""
    from .track_joint import relaxed
    from .track_milp import Relax, solve

    def stitch(robots, labels, cost):      # the rules of the solve that is checked: by the strict ones two pieces read alike at one time can leave a robot without any
        return solve(tracks, tl, d, f_lo, f_end, robots, labels, cost, {}, extra_pairs=pairs, core=core,
                     relax=Relax(weight=dict.fromkeys(labels, 3.0)) if relaxed() else None)      # (a hand read weighs 3: track_joint.weigh_reads)

    def det_of(r):
        s = d[d.frame == r["frame"]]
        if not len(s):
            return None
        dd = np.hypot(s.bx - r["u"], s.by - r["v"])
        return int(s.det_id.iloc[int(dd.argmin())]) if dd.min() <= 25 else None

    def score(paths, test, names):
        owner = {}
        for k, p in paths.items():
            for t in p:
                for i in tracks[t]["dets"]:
                    owner[i] = names[k]
        res = {"n": 0, "correct": 0, "wrong": 0, "not_on_a_track": 0, "wrong_frames": []}
        for r in test:
            i = det_of(r)
            res["n"] += 1
            o = owner.get(i) if i is not None else None
            if o is None:
                res["not_on_a_track"] += 1
            elif o == r["team"]:
                res["correct"] += 1
            else:
                res["wrong"] += 1
                res["wrong_frames"].append([r["frame"], r["team"], o])
        return res

    out = {"method": read_holdout.__doc__.split("\n\n")[0].replace("\n", " ")}
    blocks = np.array([(r["frame"] // int(20 * cfg.FPS)) % 2 for r in reads])
    for half in (0, 1):
        train = [r for r, b in zip(reads, blocks) if b == half]
        test = [r for r, b in zip(reads, blocks) if b != half]
        rt, _ = reads_to_tracklets(train, tracks, d, teams)
        ac = None
        if use_appearance and feats is not None:
            ac, _ = team_appearance_cost(tracklet_appearance(tracks, d, feats), tracks, rt, commodities)
        paths = stitch(commodities, rt, ac)
        out[f"train_half_{half}"] = score(paths, test, {k: c[1] for k, c in enumerate(commodities)})
        out[f"train_half_{half}"]["n_train_reads"] = len(train)
    # no reads, no appearance
    lbl = [(al, f"{al}{j}") for j, (al, _) in enumerate(commodities)]      # as many robots as played
    paths = stitch(lbl, {}, None)
    owner = {i: k for k, p in paths.items() for t in p for i in tracks[t]["dets"]}
    from collections import Counter
    votes = {k: Counter() for k in paths}
    for r in reads:
        i = det_of(r)
        if i is not None and i in owner:
            votes[owner[i]][r["team"]] += 1
    names = {k: (v.most_common(1)[0][0] if v else None) for k, v in votes.items()}
    out["no_reads_baseline"] = score(paths, reads, names)
    out["no_reads_baseline"]["chain_read_votes"] = {str(names[k]): dict(v) for k, v in votes.items()}
    return out


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


def load_tracks(match_id: str) -> pd.DataFrame:
    """Read data/out/<match>/tracks.csv (columns: COLUMNS; team is a nullable integer)."""
    df = pd.read_csv(out_dir(match_id) / "tracks.csv")
    df["team"] = df["team"].astype("Int64")
    return df


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match", default="qm31")
    ap.add_argument("--no-appearance", action="store_true")
    ap.add_argument("--no-sheet", action="store_true")
    ap.add_argument("--no-split", action="store_true", help="do not cut tracklets at merge/emerge events")
    ap.add_argument("--auto-identity", action="store_true", default=None,
                    help="use automatic team reads (auto_reads.json; default: FRC_IDENTITY_AUTO)")
    a = ap.parse_args()
    run(a.match, use_appearance=not a.no_appearance, sheet=not a.no_sheet, split=not a.no_split,
        auto_identity=a.auto_identity)


if __name__ == "__main__":
    main()
