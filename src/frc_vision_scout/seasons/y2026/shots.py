"""Shot detection: which robots launch fuel, when, at what rate, and toward what (own hub or a pass).

    uv run python -m frc_vision_scout.shots --match qm31
    uv run python -m frc_vision_scout.shots --match qm31 --start 400 --stop 560   # a range, for development

Writes into data/out/<match>/:
  launches.csv        one row per detected ball flight leaving a robot
  shooting.csv        six rows per frame (every frame of tracks.csv): shooting flag and rates per robot
  shots_summary.csv   per robot x period (auto, teleop shifts 1-6): seconds shooting, launches by target, rate
  shots_report.json   parameters, verification numbers, runtime, peak memory
Launches are recorded for the match only: none whose launch frame is after the last match frame (FLIGHT_TAIL_S;
match_window.py's rule, the same cut as the dashboard export). Balls launched before the buzzer are followed in
flight past it, so the fuel stage still has the evidence for the score bar's last counts.
API: load_launches(match_id), load_shooting(match_id)

Method (classical image processing, no learning; the video is streamed once):
  1. shots_detect.py: yellow pixels that are not yellow most of the time in a +-7-frame window (moving
     fuel), connected components, linked into image tracks by smooth triplets with short gaps bridged.
  2. shots_fit.py: every track of >= MIN_PTS points is fitted in 3D with the calibrated camera as a
     ballistic flight (gravity, no drag). Hypotheses: launched from each of the six robots (position from
     tracks.csv at the fitted launch frame, shooter offset and height free with priors), rolling on the
     floor, or a free ballistic flight. The robot hypothesis with the lowest chi^2 is the launcher.
  3. A track is a flight when the robot-anchored fit is good (rms <= ACC_RMS px), the floor hypothesis
     is clearly worse (or impossible: the floor point lies off the carpet), and the ball gets high
     (apex >= ACC_ZMAX m, observed above ACC_ZOBS m). Fragments of one flight (ball hidden behind the
     hub net or a person, or lost near the apex) are merged when the earlier fit predicts the later
     fragment, or when both name the same launch and one ballistic trajectory fits both (merge_fragments).
  4. Target: the fitted trajectory's descending crossing of the hub-opening height (72 in) within
     HUB_ACCEPT m of the robot's own hub centre -> own_hub; otherwise, an airborne flight landing
     elsewhere on the carpet -> pass (land_zone from the fitted landing point); otherwise unknown.
     Own-zone rule (own_zone_rule, since 2026-12-15, experiment 51): a launch that starts with its launcher on
     its OWN side of the neutral zone (own alliance zone or own hub/bump/trench band, tracked robot centre at the
     launch frame, boundary inclusive, up to OWN_SIDE_TOL_M = 0.40 m past it) is a shot at its own hub that may
     miss, never a pass: a fit-based 'pass'
     there becomes own_hub. Unattributed robot launches are relabelled only when every candidate robot is on its
     own side. The fit's label stays in target_fit and target_rule says 'own_zone' for every changed launch;
     'unknown' launches from there are not touched. From outside its own side a launch is never a shot (owner's rule of
     2026-12-22, experiment 94): own_hub becomes a pass, and unknown too when it comes down 10 ft or more nearer the own
     wall (target_rule 'outside_zone'); only for a named launcher detected in that frame. land_zone is cleared like any own_hub row (land_x/land_y keep the fitted
     landing point); conf and extrap_s keep the fit's values. It is applied to the final launch table, so
     `python -m frc_vision_scout.shots_relabel` gives an already processed match the same result without video.
  5. Attribution: the best robot hypothesis must beat every other robot by DCHI2_MIN (chi^2 units);
     otherwise slot is left empty and `candidates` lists the robots within that margin. A launcher whose
     tracked position is coasted for a long gap (> COAST_LONG frames from any detection) is only
     accepted when it wins by DCHI2_COASTED; otherwise also left empty.
  6. Per robot and frame: launches are binned at their launch frame; rate_bps = launches in a centred
     1 s box window; shooting = inside a burst (launches of that robot no more than BURST_GAP apart,
     padded by BURST_PAD). Rates are DETECTED launches per second: they undercount dense streams
     (see shots_report.json for the measured detection fraction).
"""
from __future__ import annotations

import argparse
import json
import resource
import sys
import time

import numpy as np
import pandas as pd

from ... import field_geometry as GEO
from ...config import DEFAULT_MATCH_ID, out_dir, work_dir
from ... import config as cfg
from ...field import load_calibration, zone_of
from ... import native
from ... import timing as TM
from . import shots_fastfit as FAST
from .shots_detect import Linker, above_window_rows, area_max, detect_blobs
from .shots_fit import BALL_R, FL_MAX, RayModel, crossing_time, fit_anchored, fit_floor, fit_free, trajectory
from ...track import load_tracks, track_window, video_frames

SLOTS = ["R1", "R2", "R3", "B1", "B2", "B3"]
# Human players throw fuel too (seen in qm31: in auto, arcs into each hub start at the outpost corner,
# outside the field). Each outpost is an extra launch hypothesis: standing behind the alliance wall at the
# OUTPOST opening (tag 13 / tag 29), releasing at ~1.9 m. A flight explained best by it is kept with an
# empty slot and unassigned_reason 'human_player'.
HP_XY = {"HP_red": (GEO.FIELD_LENGTH + 0.4, GEO.OUTPOST_RED_Y), "HP_blue": (-0.4, GEO.OUTPOST_BLUE_Y)}
HP_PRIOR = (0.6, 1.9, 0.35)   # sig_xy, z0_mu, sig_z0
# Scored fuel comes back out of each hub (balls falling out of / rolling off the hub, seen e.g. during the
# auto->teleop transition when no robot can shoot). Each hub is a further hypothesis: start within ~0.7 m
# of the hub centre at 0.4-2 m height, not thrown upward (fitted vz <= HUBX_VZ_MAX). A flight explained best
# by it is not a launch: kept with an empty slot and unassigned_reason 'hub_exit'.
HUBX_XY = {"HUBX_red": GEO.HUB_RED, "HUBX_blue": GEO.HUB_BLUE}
HUBX_PRIOR = (0.7, 1.2, 0.6)
HUBX_VZ_MAX = 2.0
# robots are disabled between auto and teleop and after the match: launches fitted there (beyond a few
# frames of timing slack) are not robot launches (unassigned_reason 'robots_disabled')
DISABLED_SLACK = 6
# match window (since 18 Dec 2026, experiment 63): no launch is recorded whose launch frame is after the last match
# frame (match_window.py's rule, the same cut the dashboard export makes). The tracks end there too (track.py), so the
# ball stream runs on FLIGHT_TAIL_S past the last tracked frame: balls launched before the buzzer are still followed
# in flight and fitted (a robot's position after its last tracked frame is held there, as RobotTable.idx clips), and
# the score bar's own count of them is unchanged. Launches fitted after the last match frame are dropped.
FLIGHT_TAIL_S = 5.0
MIN_PTS = 5                 # tracklet length to be fitted
# flight acceptance
ACC_RMS = 3.0               # px, robot-anchored fit
ACC_RMS_FREE = 2.5          # px, unanchored ballistic fit
FLOOR_RATIO, FLOOR_ADD = 1.5, 0.5   # floor hypothesis wins if rms_floor < FLOOR_RATIO * rms + FLOOR_ADD
ACC_ZMAX = 1.2              # m, fitted apex
ACC_ZOBS = 0.8              # m, highest observed point
SPEED_RANGE = (2.5, 12.0)   # m/s launch speed (faster fits are bounces, hits or mis-linked tracks)
CREEP = (1.5, 2.0)          # m/s over the floor, ball widths in the picture: a flight that rolling explains is dropped below either (rolling)
# merging fragments
MERGE_GAP = 30              # frames between fragments
MERGE_PX = 6.0              # px median reprojection error of the later fragment under the earlier fit
MERGE_DFL = 5               # frames: max difference of the fragments' fitted launch frames (joint test)
MERGE_DV = 1.5              # m/s: max difference of the fragments' fitted launch velocities (joint test)
MERGE_RMS = 2.0             # px: a joint free ballistic fit must explain both fragments this well
# target
HUB_Z = GEO.HUB_TOP_H + 0.10  # m: point of the hub-pass constraint (centre of the opening, just above the rim)
TAU_H_FRAMES = np.arange(4, 80, 2)   # flight times searched for the hub-pass constraint (frames; s = / cfg.FPS)
NONHUB_PEN = 6.0            # chi2 penalty of the not-at-the-hub hypothesis (prior: launches are hub shots)
PASS_MARGIN = 12.0          # hub hypothesis worse by this much (chi2) -> pass
CAND_CHI2 = 30.0            # robots within this chi2 of the best free fit get a hub fit
HUB_ACCEPT = 0.9            # m: free-trajectory crossing this close to the OTHER alliance's hub -> unknown
# attribution
DCHI2_MIN = 6.0
COAST_LONG = 60             # frames (2 s) from the nearest detection of that robot
DCHI2_COASTED = 20.0
STREAM_WIN = 45             # frames: confident flights of a candidate this close in time define its stream
STREAM_PX = 10.0            # px: median distance of the ambiguous flight's points to a candidate's stream path
STREAM_RATIO = 2.0          # every other candidate must be this many times farther (+3 px)
# shooting
# one ball often gives two unlinked fragments: rising near the robot ("early": first seen <= EARLY_F frames
# after the fitted launch) and descending near the target ("late"). Per launcher, each late fragment is
# paired one-to-one with an unpaired early one launched within DUP_DFL frames (closest first) and the pair
# is kept as one launch (the fragment with more points); see dedupe_rows.
EARLY_F = 10
DUP_DFL = 3
BURST_GAP = 30              # frames
BURST_PAD = 8               # frames
BURST_MIN = 2               # launches: a lone launch (often a bounce or a misattributed fragment) is not shooting
# Low-camera attribution (experiment 72, off by default): FRC_SHOTS_ATTRIB=auto applies it on the championship's low,
# close camera (the camera-fit rule of FRC_SHOTS_AREA_MAX=auto: shots_detect.auto_area_info gives the low-camera cap),
# =low on every camera (checks only), unset / off = the attribution above. On the simulated Einstein match (low
# camera) 251 of 255 found launches without a shooter were 'ambiguous' and the best robot was the true shooter in 206;
# the stream rule there gave 36 right and 12 wrong names. dchi2_min: the margin the best robot needs; stream: "on"
# (resolve_by_stream as above), "same" (only among candidates of one alliance) or "off". FRC_SHOTS_ATTRIB_DCHI2 and
# FRC_SHOTS_ATTRIB_STREAM override the two values (for experiments). A dict, so shots_report.json's parameters stay.
_ATTRIB = {"dchi2_min": 4.0, "stream": "off"}
ATTRIB_ENV = "FRC_SHOTS_ATTRIB"
# Join across the window's top edge (experiment 72, off by default): with the rows above the window read, most second
# detections on the simulated Einstein match were the two pieces of one ball meeting on one frame at the window's top
# edge (the same blob, or two blobs ~15 px apart), which merge_fragments' "a ends before b starts" refused.
# FRC_SHOTS_SEAM_MERGE=auto joins them whenever the rows above the window are read (see merge_fragments).
_SEAM = {"overlap": 2, "px": 25.0, "edge_v": 25.0, "rms": 2.5}
SEAM_ENV = "FRC_SHOTS_SEAM_MERGE"


# ============================================================================ robots
class RobotTable:
    """Per-slot lookup of robot field position / status by frame."""

    def __init__(self, tracks: pd.DataFrame, fm=None):
        """fm: the match's stalls.FrameMap; the frames of a cut then do not make a robot's last sighting older."""
        self.f0 = int(tracks.frame.min())
        self.f1 = int(tracks.frame.max())
        self.tail = 0   # frames after f1 in which a ball tracklet may still start (detect_launches' flight tail)
        self.xy, self.det, self.team, self.alliance, self.age = {}, {}, {}, {}, {}
        at = np.arange(self.f0, self.f1 + 1)
        at = at if fm is None else fm.to_m(at)
        for s in SLOTS:
            d = tracks[tracks.slot == s].sort_values("frame")
            assert len(d) == self.f1 - self.f0 + 1, f"{s}: tracks.csv must have one row per frame"
            self.xy[s] = d[["x_m", "y_m"]].to_numpy(float)
            self.det[s] = (d.status.to_numpy() == "detected")
            self.team[s] = int(d.team.iloc[0]) if pd.notna(d.team.iloc[0]) else None
            self.alliance[s] = d.alliance.iloc[0]
            # frames to the nearest detection of this slot (0 when detected)
            n = len(d)
            a = np.full(n, 10 ** 6)
            last = None
            for i in range(n):
                if self.det[s][i]:
                    last = i
                if last is not None:
                    a[i] = at[i] - at[last]
            nxt = None
            for i in range(n - 1, -1, -1):
                if self.det[s][i]:
                    nxt = i
                if nxt is not None:
                    a[i] = min(a[i], at[nxt] - at[i])
            self.age[s] = a
        n = self.f1 - self.f0 + 1
        for s, (x, y) in list(HP_XY.items()) + list(HUBX_XY.items()):
            self.xy[s] = np.tile([x, y], (n, 1)).astype(float)
            self.det[s] = np.ones(n, bool)
            self.age[s] = np.zeros(n, int)
            self.team[s] = None
            self.alliance[s] = "red" if s.endswith("red") else "blue"
        # a no-show slot (tracks.csv status "absent", track_noshow.py) has no robot and launches nothing
        self.absent = [s for s in SLOTS if (tracks[tracks.slot == s].status == "absent").all()]
        self.sources = [s for s in SLOTS if s not in self.absent] + list(HP_XY) + list(HUBX_XY)

    def prior(self, s):
        return HP_PRIOR if s in HP_XY else (HUBX_PRIOR if s in HUBX_XY else None)

    def idx(self, f):
        return np.clip(np.asarray(f), self.f0, self.f1) - self.f0

    def xy_fn(self, s):
        arr = self.xy[s]

        def g(fl):
            return arr[self.idx(fl)]
        return g

    def in_range(self, f):
        return self.f0 <= f <= self.f1 + self.tail


# ============================================================================ tracklets -> fits
def fit_points(fr: np.ndarray, uv: np.ndarray, rm: RayModel, rob: RobotTable, rays: np.ndarray | None = None,
               anchored: list | None = None) -> dict:
    """anchored (optional): precomputed fit_anchored results, one per rob.sources (FRC_SHOTS_FAST=batch)."""
    rays = rm.rays(uv) if rays is None else rays
    tau = (fr - fr[0]) / cfg.FPS
    if (got := native.use("free_fits", rays, tau, rm.C, rm.f)) is not None:
        rms_free, rms_floor, Xfl = got
    else:
        A, V, rms_free, _ = fit_free(rays, tau, rm.C, rm.f)
        rms_floor, Xfl = fit_floor(rays, tau, rm.C, rm.f)
    grid = np.arange(fr[0] - FL_MAX, fr[0] + 1)
    if anchored is None and FAST.enabled("fit"):
        anchored = FAST.fit_anchored_multi(rays, fr, rm.C, rm.f, [rob.xy_fn(s) for s in rob.sources], grid,
                                           [rob.prior(s) for s in rob.sources])
    fits = {}
    for j, s in enumerate(rob.sources):
        if anchored is not None:
            r = anchored[j]
        else:
            r = fit_anchored(rays, fr, rm.C, rm.f, rob.xy_fn(s), grid, prior=rob.prior(s))
        if r is not None and not (s in HUBX_XY and r["V"][2] > HUBX_VZ_MAX):
            r.pop("chi2_grid", None)
            r.pop("fl_grid", None)
            fits[s] = r
    order = sorted(fits, key=lambda s: (fits[s]["chi2"], s))
    b = fits[order[0]]
    X = b["X"] if b["X"] is not None else FAST._X_row(b["A"], b["V"], fr, b["fL"])
    zmax = b["A"][2] + max(0.0, b["V"][2]) ** 2 / (2 * 9.81)
    floor_in = bool(((Xfl[:, 0] > -0.2) & (Xfl[:, 0] < GEO.FIELD_LENGTH + 0.2) &
                     (Xfl[:, 1] > -0.2) & (Xfl[:, 1] < GEO.FIELD_WIDTH + 0.2)).all())
    return dict(f=fr, uv=uv, n=len(fr), rms_free=float(rms_free), rms_floor=float(rms_floor), floor_in=floor_in,
                order=order, chi2={s: float(fits[s]["chi2"]) for s in order}, best=order[0],
                fit={k: b[k] for k in ("chi2", "rms_px", "fL", "A", "V")},
                fits={s: {k: fits[s][k] for k in ("fL", "A", "V", "rms_px")} for s in order},
                zmax=float(zmax), zobs=float(X[:, 2].max()))


def accept(r: dict) -> tuple[bool, str]:
    f = r["fit"]
    if f["rms_px"] > ACC_RMS:
        return False, "rms"
    if r["rms_free"] > ACC_RMS_FREE:
        return False, "rms_free"
    if r["floor_in"] and r["rms_floor"] < FLOOR_RATIO * f["rms_px"] + FLOOR_ADD:
        return False, "floor"
    if r["zmax"] < ACC_ZMAX:
        return False, "low"
    if r["zobs"] < ACC_ZOBS:
        return False, "low_obs"
    sp = float(np.linalg.norm(f["V"]))
    if not (SPEED_RANGE[0] <= sp <= SPEED_RANGE[1]):
        return False, "speed"
    return True, ""


def extract(match_id: str, f_start: int, f_stop: int, rm: RayModel, rob: RobotTable,
            verbose: bool = True) -> tuple[list[dict], dict]:
    """Stream the video over [f_start, f_stop) -> accepted flight fragments (no frames are kept)."""
    link = Linker()
    out = []
    stats = dict(frames=0, blobs=0, tracklets=0, fitted=0, rejected={})

    def take(done):
        for t in done:
            stats["tracklets"] += 1
            fr = np.asarray(t["f"], int)
            if len(fr) < MIN_PTS or not rob.in_range(int(fr[0])):
                continue
            stats["fitted"] += 1
            r = fit_points(fr, np.c_[t["u"], t["v"]].astype(float), rm, rob)
            ok, why = accept(r)
            if ok:
                r["area"] = float(np.median(t["a"]))
                out.append(r)
            else:
                stats["rejected"][why] = stats["rejected"].get(why, 0) + 1

    if FAST.enabled("batch"):
        # same tracklets and the same acceptance, in the same order; only the anchored fits are computed in
        # stacked batches once the whole range has been linked
        pend = []

        def take(done):   # noqa: F811
            for t in done:
                stats["tracklets"] += 1
                fr = np.asarray(t["f"], int)
                if len(fr) < MIN_PTS or not rob.in_range(int(fr[0])):
                    continue
                stats["fitted"] += 1
                pend.append((fr, np.c_[t["u"], t["v"]].astype(float), float(np.median(t["a"]))))
    seen = [] if native.enabled() else None       # Blood links the whole range at once, after the last frame
    for f, blobs in detect_blobs(match_id, f_start, f_stop, progress=500 if verbose else 0):
        stats["frames"] += 1
        stats["blobs"] += len(blobs)
        if seen is not None:
            seen.append((f, blobs))
        else:
            take(link.step(f, blobs))
    done = None if seen is None else native.use("link_blobs", [f for f, _ in seen], [b for _, b in seen])
    take([c for f, blobs in seen or () for c in link.step(f, blobs)] + link.flush() if done is None else done)
    TM.mark("fitting the flights")
    if FAST.enabled("batch"):
        t_fit = time.time()
        # one camera call for all points (elementwise per point, so the same rays as per tracklet)
        cut = np.cumsum([len(uv) for _, uv, _ in pend])[:-1]
        rays = np.split(rm.rays(np.concatenate([uv for _, uv, _ in pend])), cut) if pend else []
        anch = FAST.fit_anchored_many([fr for fr, _, _ in pend], rays, rm.C, rm.f,
                                      [rob.xy_fn(s) for s in rob.sources], [rob.prior(s) for s in rob.sources], FL_MAX)
        for (fr, uv, area), ry, an in zip(pend, rays, anch):
            r = fit_points(fr, uv, rm, rob, rays=ry, anchored=an)
            ok, why = accept(r)
            if ok:
                r["area"] = area
                out.append(r)
            else:
                stats["rejected"][why] = stats["rejected"].get(why, 0) + 1
        if verbose:
            msg = ""
            if FAST._device() not in (None, "cpu"):
                import torch
                if torch.cuda.is_available():
                    msg = f", peak GPU memory {torch.cuda.max_memory_allocated() / 2 ** 30:.2f} GiB"
            print(f"  batched fits: {len(pend)} tracklets in {time.time() - t_fit:.1f}s{msg}", flush=True)
    out.sort(key=lambda r: (int(r["f"][0]), float(r["uv"][0, 0]), float(r["uv"][0, 1])))
    if verbose:
        print(f"  {stats['blobs']} blobs, {stats['tracklets']} tracklets, {stats['fitted']} fitted, "
              f"{len(out)} accepted flight fragments", flush=True)
    return out, stats


def seam_mode(match_id: str | None = None) -> str:
    """FRC_SHOTS_SEAM_MERGE: "off" (unset / off), "edge", "any", or auto = "edge" when the rows above the window are
    read for this match (FRC_SHOTS_ABOVE_WINDOW), else "off"."""
    import os

    v = os.environ.get(SEAM_ENV, "").strip().lower()
    if v in ("", "0", "off", "none"):
        return "off"
    if v == "auto":
        if match_id is None:
            raise ValueError(f"{SEAM_ENV}=auto needs the match id")
        return "edge" if above_window_rows(match_id) else "off"
    if v not in ("edge", "any"):
        raise ValueError(f"{SEAM_ENV}={v!r}: expected off, auto, edge or any")
    return v


def seam_rms_limit(a: dict, b: dict) -> float:
    """Joint free-fit rms (px) a seam join may have: the joint test's min(MERGE_RMS, 1.5 max(rms_free) + 0.5), raised to
    _SEAM["rms"] (the acceptance's ACC_RMS_FREE). On the simulated Einstein match the pieces that met on one frame at
    the edge had a joint rms of 1.9-3.2 px (median 2.2), most of them under the old 2.0."""
    return max(min(MERGE_RMS, 1.5 * max(a["rms_free"], b["rms_free"]) + 0.5), min(float(_SEAM["rms"]), ACC_RMS_FREE))


def seam_join(a: dict, b: dict, mode: str) -> tuple[np.ndarray, np.ndarray] | None:
    """Union of a and b's points when b starts on a's last frames (merge_fragments' seam test), else None.
    Shared frames get the mean of the two points."""
    fa, fb = np.asarray(a["f"]), np.asarray(b["f"])
    ov = int(fa[-1] - fb[0]) + 1
    if ov < 1 or ov > int(_SEAM["overlap"]) or fb[-1] <= fa[-1]:
        return None
    ua, ub = np.asarray(a["uv"], float), np.asarray(b["uv"], float)
    com, ia, ib = np.intersect1d(fa, fb, return_indices=True)
    if len(com) != ov:   # a frame of the overlap missing in one piece
        return None
    if np.any(np.hypot(*(ua[ia] - ub[ib]).T) > float(_SEAM["px"])):
        return None
    if mode == "edge" and np.any(np.abs(np.r_[ua[ia, 1], ub[ib, 1]]) > float(_SEAM["edge_v"])):
        return None
    ka = np.ones(len(fa), bool)
    ka[ia] = False
    kb = np.ones(len(fb), bool)
    kb[ib] = False
    fr = np.r_[fa[ka], com, fb[kb]]
    uv = np.r_[ua[ka], (ua[ia] + ub[ib]) / 2.0, ub[kb]]
    o = np.argsort(fr, kind="stable")
    return fr[o], uv[o]


def merge_fragments(frags: list[dict], rm: RayModel, rob: RobotTable, cal, seam: str = "off") -> list[dict]:
    """Join fragments of one flight (a ball hidden for a while, or lost near its apex).

    A later fragment b joins an earlier flight a (a ends before b starts, gap <= MERGE_GAP) when
      - the earlier fit predicts b (median reprojection error <= MERGE_PX), or
      - both fits name nearly the same launch (|dfL| <= MERGE_DFL, |dV| <= MERGE_DV) AND one free
        ballistic trajectory fits the union of their points (rms <= MERGE_RMS px, and not much worse
        than the fragments alone). Successive balls of a stream share launch velocity but are 2-3
        frames apart, i.e. ~10-20 px apart in the image, which the joint fit rejects.
    The merged points are refitted and must still be accepted. Among several candidates the one with
    the smallest joint error wins.

    seam "edge" / "any" (FRC_SHOTS_SEAM_MERGE, experiment 72): b may also start on a's last frames (an overlap of
    up to _SEAM["overlap"] frames, b ending later) when every shared frame has the two points within _SEAM["px"]
    ("edge": and the shared points within _SEAM["edge_v"] rows of the window's top edge, v = 0) and one free fit
    takes the union (shared frames averaged) within seam_rms_limit (no launch-frame or velocity gate). With the
    rows above the window read, a ball crossing the edge was seen as two pieces meeting on one frame, the same blob
    or two blobs ~15 px apart.
    """
    flights: list[dict] = []
    for b in frags:
        best = None
        fb = b["fit"]
        for ia in range(len(flights) - 1, -1, -1):
            a = flights[ia]
            if seam != "off" and a["f"][-1] >= b["f"][0]:
                j = seam_join(a, b, seam)
                if j is not None:
                    fr, uv = j
                    _, _, rms, _ = fit_free(rm.rays(uv), (fr - fr[0]) / cfg.FPS, rm.C, rm.f)
                    lim = seam_rms_limit(a, b)
                    if rms <= lim and (best is None or rms / lim < best[0]):
                        best = (rms / lim, ia, j)
                continue
            if a["f"][-1] >= b["f"][0] or b["f"][0] - a["f"][-1] > MERGE_GAP:
                continue
            fa = a["fit"]
            X = trajectory(fa["A"], fa["V"], (b["f"] - fa["fL"]) / cfg.FPS)
            uvp = cal.field_to_image(X)
            e = np.hypot(*(uvp - b["uv"]).T)
            score = None
            if np.isfinite(e).any() and float(np.nanmedian(e)) <= MERGE_PX:
                score = float(np.nanmedian(e)) / MERGE_PX
            elif (abs(fa["fL"] - fb["fL"]) <= MERGE_DFL and
                  float(np.linalg.norm(np.asarray(fa["V"]) - np.asarray(fb["V"]))) <= MERGE_DV):
                fr = np.r_[a["f"], b["f"]]
                uv = np.r_[a["uv"], b["uv"]]
                _, _, rms, _ = fit_free(rm.rays(uv), (fr - fr[0]) / cfg.FPS, rm.C, rm.f)
                lim = min(MERGE_RMS, 1.5 * max(a["rms_free"], b["rms_free"]) + 0.5)
                if rms <= lim:
                    score = rms / lim
            if score is not None and (best is None or score < best[0]):
                best = (score, ia, None)
        merged = False
        if best is not None:
            ia = best[1]
            a = flights[ia]
            if best[2] is not None:   # seam join: shared frames averaged
                fr, uv = best[2]
            else:
                fr = np.r_[a["f"], b["f"]]
                uv = np.r_[a["uv"], b["uv"]]
            u = fit_points(fr, uv, rm, rob)
            ok, _ = accept(u)
            if ok:
                u["area"] = a["area"]
                u["parts"] = a.get("parts", 1) + b.get("parts", 1)
                flights[ia] = u
                merged = True
        if not merged:
            b.setdefault("parts", 1)
            flights.append(b)
    return flights


def rolling(fl: dict, rm: RayModel) -> bool:
    """No launch, asked of a whole flight (its pieces joined): fuel that rolls straight over the floor explains it too (view_launches.rolls), and it
    creeps or hardly moves in the picture (CREEP). accept()'s floor test compares two fits and lets through what both explain badly: people,
    reflections, fuel that bounces. The second half keeps the tops of real flights, which cross the picture slowly."""
    from .view_launches import rolls

    f, uv = fl["f"], fl["uv"]
    if not rolls(rm, np.c_[f, uv], fl["fit"]["rms_px"]):
        return False
    tau = (f - f[0]) / cfg.FPS
    X = fit_floor(rm.rays(uv), tau, rm.C, rm.f)[1]
    width = 2 * BALL_R * rm.f / np.linalg.norm(X - rm.C, axis=1).mean()
    return bool(np.hypot(*(X[-1] - X[0])[:2]) <= CREEP[0] * tau[-1] or np.hypot(*np.ptp(uv, axis=0)) <= CREEP[1] * width)


# ============================================================================ classification
HUBS = {"red": np.array(GEO.HUB_RED), "blue": np.array(GEO.HUB_BLUE)}


def hub_fits(fl: dict, rm: RayModel, rob: RobotTable, slots: list[str]) -> dict:
    """chi2 of the robot-anchored fit constrained to pass through that robot's own hub opening."""
    rays = rm.rays(fl["uv"])
    fr = fl["f"]
    grid = np.arange(fr[0] - FL_MAX, fr[0] + 1, 2)
    out = {}
    if FAST.enabled("fit"):
        rs = FAST.fit_anchored_multi(rays, fr, rm.C, rm.f, [rob.xy_fn(s) for s in slots], grid,
                                     [rob.prior(s) for s in slots],
                                     hubs=[(*HUBS[rob.alliance[s]], HUB_Z) for s in slots], tau_h=TAU_H_FRAMES / cfg.FPS)
        for s, r in zip(slots, rs):
            if r is not None:
                out[s] = {k: r[k] for k in ("chi2", "rms_px", "fL", "A", "V", "tau_h")}
        return out
    for s in slots:
        hx, hy = HUBS[rob.alliance[s]]
        r = fit_anchored(rays, fr, rm.C, rm.f, rob.xy_fn(s), grid, hub=(hx, hy, HUB_Z), tau_h=TAU_H_FRAMES / cfg.FPS,
                         prior=rob.prior(s))
        if r is not None:
            out[s] = {k: r[k] for k in ("chi2", "rms_px", "fL", "A", "V", "tau_h")}
    return out


def classify_candidates(fl: dict) -> list[str]:
    c = fl["chi2"]
    best0 = min(c.values())
    return [s for s in fl["order"] if c[s] - best0 <= CAND_CHI2]


def hub_fits_many(flights: list[dict], rm: RayModel, rob: RobotTable) -> list[dict]:
    """hub_fits of every flight's classify candidates in stacked batches (FRC_SHOTS_FAST=batch)."""
    items = []
    for fl in flights:
        cand = classify_candidates(fl)
        items.append((fl["f"], rm.rays(fl["uv"]),
                      [(rob.xy_fn(s), rob.prior(s), (*HUBS[rob.alliance[s]], HUB_Z)) for s in cand]))
    res = FAST.fit_anchored_hub_many(items, rm.C, rm.f, FL_MAX, 2, TAU_H_FRAMES / cfg.FPS)
    out = []
    for fl, lst in zip(flights, res):
        out.append({s: r for s, r in zip(classify_candidates(fl), lst) if r is not None})
    return out


def near_rivals(score: dict, order: list, dmin: float) -> list:
    """Hypotheses within dmin (chi2 units) of the best one (order[0]): the launch stays unattributed if any."""
    return [o for o in order[1:] if score[o][0] - score[order[0]][0] < dmin]


def classify(fl: dict, rob: RobotTable, rm: RayModel, hf: dict | None = None, ap: dict | None = None) -> dict:
    """Choose launcher and target jointly.

    Hypotheses per robot r: 'hub' (anchored at r and constrained through r's own hub opening, chi2_hub[r])
    and 'free' (anchored at r only, chi2[r] + NONHUB_PEN). The lowest score wins. NONHUB_PEN is the prior
    that a launch is a hub shot unless the track shows otherwise (the free hypothesis also has more
    freedom). A free winner is a 'pass' when the hub hypothesis is worse by >= PASS_MARGIN and the
    ball lands on the carpet; otherwise 'unknown'.
    """
    c = fl["chi2"]
    if hf is None:
        hf = hub_fits(fl, rm, rob, classify_candidates(fl))
    score = {}
    for s in fl["order"]:
        sf = c[s] + NONHUB_PEN
        sh = hf[s]["chi2"] if s in hf else np.inf
        score[s] = (min(sf, sh), "hub" if sh <= sf else "free")
    order = sorted(score, key=lambda s: (score[s][0], s))
    s = order[0]
    kind = score[s][1]
    f = hf[s] if kind == "hub" else fl["fits"][s]
    A, V, fL = np.asarray(f["A"]), np.asarray(f["V"]), int(f["fL"])
    al = rob.alliance[s]
    opp = "blue" if al == "red" else "red"
    # free (unconstrained) trajectory of the winner: hub distance and landing point
    ff = fl["fits"][s]
    Af, Vf = np.asarray(ff["A"]), np.asarray(ff["V"])
    t_hub = crossing_time(Af, Vf, GEO.HUB_TOP_H)
    d_own = d_opp = np.inf
    if t_hub is not None:
        P = trajectory(Af, Vf, [t_hub])[0]
        d_own = float(np.hypot(*(P[:2] - HUBS[al])))
        d_opp = float(np.hypot(*(P[:2] - HUBS[opp])))
    t_land = crossing_time(Af, Vf, BALL_R)
    land = trajectory(Af, Vf, [t_land])[0][:2] if t_land is not None else np.array([np.nan, np.nan])
    on_field = bool(np.isfinite(land).all() and -0.3 <= land[0] <= GEO.FIELD_LENGTH + 0.3
                    and -0.3 <= land[1] <= GEO.FIELD_WIDTH + 0.3)
    hub_margin = (hf[s]["chi2"] - c[s]) if s in hf else np.inf   # how much worse the hub hypothesis fits
    zmax_f = float(Af[2] + max(0.0, Vf[2]) ** 2 / (2 * 9.81))
    if kind == "hub":
        target = "own_hub"
    elif d_opp <= HUB_ACCEPT:
        target = "unknown"           # toward the other alliance's hub (cannot score there)
    elif hub_margin >= PASS_MARGIN and on_field and zmax_f >= ACC_ZMAX:
        target = "pass"
    else:
        target = "unknown"
    t_last = (fl["f"][-1] - fL) / cfg.FPS
    if target == "own_hub":
        t_dec = float(f["tau_h"])
    elif t_land is not None:
        t_dec = t_land
    else:
        t_dec = t_last
    extrap = max(0.0, t_dec - t_last)
    # attribution margin: best score vs the best other robot
    dchi2 = (score[order[1]][0] - score[s][0]) if len(order) > 1 else 99.0
    near = near_rivals(score, order, DCHI2_MIN if ap is None else ap["dchi2_min"])   # attrib_params
    age = int(rob.age[s][rob.idx(fL)])
    coasted = not bool(rob.det[s][rob.idx(fL)])
    slot, why = s, ""
    if s in HP_XY:
        slot, why = "", "human_player"
    elif s in HUBX_XY:
        slot, why, target = "", "hub_exit", "unknown"
    elif near:
        slot, why = "", "ambiguous"
    elif age > COAST_LONG and dchi2 < DCHI2_COASTED:
        slot, why = "", "coasted"
    cands = [s] + near
    # confidence: fit quality x attribution margin x observation length x extrapolation x launcher status
    q_fit = float(np.clip(1.5 - f["rms_px"] / ACC_RMS, 0, 1))
    q_att = float(np.clip(dchi2 / 25.0, 0, 1))
    q_len = float(np.clip((fl["n"] - 3) / 10.0, 0, 1))
    q_ext = float(np.clip(1.0 - extrap / 1.5, 0.2, 1))
    q_st = 1.0 if not coasted else (0.8 if age <= COAST_LONG else 0.6)
    conf = round(q_fit * (0.4 + 0.6 * q_att) * (0.5 + 0.5 * q_len) * q_ext * q_st, 3)
    land_zone = zone_of(land) if target == "pass" else ""
    zmax = float(A[2] + max(0.0, V[2]) ** 2 / (2 * 9.81))
    return dict(
        launch_frame=fL, t=round(fL / cfg.FPS, 4), slot=slot, team=rob.team[s] if slot else None,
        alliance=al if slot else (al if all(rob.alliance[x] == al for x in cands) else ""),
        u0=round(float(fl["uv"][0, 0]), 1), v0=round(float(fl["uv"][0, 1]), 1), target=target,
        end_frame=int(fl["f"][-1]), u1=round(float(fl["uv"][-1, 0]), 1), v1=round(float(fl["uv"][-1, 1]), 1),
        n_points=int(fl["n"]), conf=conf, land_zone=land_zone, candidates=";".join(cands),
        best_slot=s, unassigned_reason=why, dchi2=round(float(min(dchi2, 999)), 2),
        hub_margin=round(float(min(hub_margin, 999)), 2), rms_px=round(float(f["rms_px"]), 2),
        first_frame=int(fl["f"][0]), parts=int(fl.get("parts", 1)),
        launch_x=round(float(A[0]), 2), launch_y=round(float(A[1]), 2), launch_z=round(float(A[2]), 2),
        vx=round(float(V[0]), 3), vy=round(float(V[1]), 3), vz=round(float(V[2]), 3),
        speed_mps=round(float(np.linalg.norm(V)), 2), apex_m=round(zmax, 2),
        hub_dist_m=round(d_own, 2) if np.isfinite(d_own) else np.nan,
        land_x=round(float(land[0]), 2) if np.isfinite(land[0]) else np.nan,
        land_y=round(float(land[1]), 2) if np.isfinite(land[1]) else np.nan,
        extrap_s=round(float(extrap), 2), launcher_status="coasted" if coasted else "detected",
        launcher_coast_frames=age,
    )


def resolve_by_stream(flights: list[dict], rows: list[dict], cal, mode: str = "on") -> None:
    """Attribute ambiguous flights by stream continuity (in place).

    A robot firing a burst sends its balls along nearly the same path. For a flight left unattributed
    because several robots explain it about equally (typically a short fragment seen only while it
    drops into the hub), compare its image points with the paths of the confidently attributed
    flights of each candidate within +-STREAM_WIN frames. If one candidate's paths pass within
    STREAM_PX (median point distance) and every other candidate's are at least STREAM_RATIO times
    farther, the flight is given to that candidate (unassigned_reason 'stream')."""
    if mode == "off":   # FRC_SHOTS_ATTRIB low camera (experiment 72)
        return
    conf_idx = [k for k, r in enumerate(rows) if r["slot"] and r["unassigned_reason"] == ""]
    paths = {}
    for k in conf_idx:
        r = rows[k]
        A = np.array([r["launch_x"], r["launch_y"], r["launch_z"]])
        V = np.array([r["vx"], r["vy"], r["vz"]])
        tt = np.arange(0, (r["end_frame"] - r["launch_frame"]) / cfg.FPS + 0.7, 1 / cfg.FPS)
        uv = cal.field_to_image(trajectory(A, V, tt))
        paths[k] = uv[np.isfinite(uv).all(1)]
    lf = np.array([r["launch_frame"] for r in rows])
    for k, r in enumerate(rows):
        if r["slot"] or r["unassigned_reason"] != "ambiguous":
            continue
        cands = r["candidates"].split(";")
        if mode == "same" and len({c[0] for c in cands if c in SLOTS}) > 1:
            continue   # candidates of both alliances: not resolved by stream (experiment 72)
        pts = flights[k]["uv"]
        dist = {}
        for c in cands:
            best = np.inf
            for j in conf_idx:
                if rows[j]["slot"] != c or abs(lf[j] - lf[k]) > STREAM_WIN or len(paths[j]) < 2:
                    continue
                P = paths[j]
                # distance of each point to the polyline vertices (paths are sampled every frame, dense enough)
                d = np.sqrt(((pts[:, None, :] - P[None, :, :]) ** 2).sum(2)).min(1)
                best = min(best, float(np.median(d)))
            dist[c] = best
        order = sorted(dist, key=lambda c: dist[c])
        if not order or not np.isfinite(dist[order[0]]):
            continue
        d0 = dist[order[0]]
        d1 = dist[order[1]] if len(order) > 1 else np.inf
        if d0 <= STREAM_PX and d1 >= STREAM_RATIO * d0 + 3.0:
            c = order[0]
            r["slot"] = c
            r["unassigned_reason"] = "stream"
            r["stream_px"] = round(d0, 1)


LAUNCH_COLS = ["launch_frame", "t", "slot", "team", "alliance", "u0", "v0", "target", "end_frame", "u1", "v1",
               "n_points", "conf", "land_zone", "candidates", "best_slot", "unassigned_reason", "dchi2", "hub_margin",
               "rms_px",
               "first_frame", "parts", "launch_x", "launch_y", "launch_z", "vx", "vy", "vz", "speed_mps", "apex_m", "hub_dist_m",
               "land_x", "land_y", "extrap_s", "launcher_status", "launcher_coast_frames", "stream_px", "dupes",
               "target_fit", "target_rule"]


# ============================================================================ own-zone rule
# A launch from the launcher's own side of the neutral zone is a shot at its own hub (it may miss), never a pass
# (game rule of thumb stated by the project owner, 2026-12-15). Own side = own ALLIANCE ZONE plus the own
# HUB/BUMP/TRENCH band up to the neutral-side face of the hub (field_geometry.zone_bounds), plus OWN_SIDE_TOL_M.
OWN_SIDE_X_BLUE = GEO.zone_bounds()["neutral_zone"][0]    # m: the blue line (neutral-side face of the blue hub)
OWN_SIDE_X_RED = GEO.zone_bounds()["neutral_zone"][1]     # m: the red line (neutral-side face of the red hub)
# OWN_SIDE_TOL_M: a robot still counts as on its own side while its tracked centre is up to this far past the line
# into the neutral zone (boundary inclusive). 0.40 m is about half a robot with bumpers (no project constant for robot
# size exists), so any part of the robot is still on its own side; the tracked centre is also only good to a few
# tenths of a metre. Season evidence (exp51, 752 matches, launches with fit label pass): with the centre 0-0.4 m past
# the line the fit "passes" look like those from just inside it (about half land in the neutral zone, a third are in
# auto); from 0.5 m out they look like passes far out in the neutral zone (more than half land in the own alliance
# zone, about a tenth in auto); 0.4-0.5 m is mixed. Example: 2026oncmp2_qm75 auto, B1 0.08-0.13 m past the line
# against its hub, 16 fit "passes" among its hub shots.
OWN_SIDE_TOL_M = 0.40


def on_own_side(alliance: str, x: float) -> bool:
    """True when field x (m, robot centre) is in that alliance's zone or its hub/bump/trench band, or at most
    OWN_SIDE_TOL_M past it into the neutral zone."""
    if x is None or not np.isfinite(x):
        return False
    if alliance == "blue":
        return bool(x <= OWN_SIDE_X_BLUE + OWN_SIDE_TOL_M)
    if alliance == "red":
        return bool(x >= OWN_SIDE_X_RED - OWN_SIDE_TOL_M)
    return False


PASS_GAIN_M = 3.048      # an 'unknown' launch from outside is a pass when it comes down 10 ft nearer the own wall


def _outside_target(r, alliance: str, x: float) -> bool:
    """Is this launch, from a launcher outside its own side at x (m), a pass by the owner's rule?"""
    if r.target_fit == "own_hub":
        return True
    if r.target_fit != "unknown" or not np.isfinite(r.land_x):
        return False
    gain = x - r.land_x if alliance == "blue" else r.land_x - x
    return bool(gain >= PASS_GAIN_M)


def own_zone_rule(L: pd.DataFrame, rob: RobotTable) -> pd.DataFrame:
    """Apply the own-zone rule to a launch table (returns a copy with target, land_zone, target_fit, target_rule).

    The fit's label is target_fit (kept from an earlier application, so the rule can be re-applied).
    From the own side: a launch whose target_fit is 'pass' becomes own_hub (target_rule 'own_zone', land_zone '') when
    its launcher is on its own side at the launch frame: the attributed slot, or, for an unattributed robot launch
    (ambiguous, coasted, robots disabled), every candidate, which must all be robots.
    From outside it (owner's rule of 2026-12-22: passes also come from the middle zone, scores only from the alliance
    zone): 'own_hub' becomes a pass, and so does 'unknown' when it comes down at least PASS_GAIN_M nearer the own wall
    (target_rule 'outside_zone', land_zone from the landing point). Only for an attributed launcher the tracker found in
    that very frame: a position that is only estimated, or several possible launchers, change nothing.
    Human-player and hub-exit launches are never changed."""
    L = L.copy()
    if "target_fit" in L.columns and L["target_fit"].notna().all() and len(L):
        L["target_fit"] = L["target_fit"].astype(str)
    else:
        L["target_fit"] = L["target"].astype(str)
    if "target_rule" in L.columns and len(L):                   # a pass made by an earlier application: not a landing seen
        L.loc[L["target_rule"].fillna("") == "outside_zone", "land_zone"] = ""
    L["target"] = L["target_fit"]
    L["target_rule"] = ""
    for i, r in L.iterrows():
        slot = "" if pd.isna(r.slot) else str(r.slot)
        why = "" if pd.isna(r.unassigned_reason) else str(r.unassigned_reason)
        k = rob.idx(int(r.launch_frame))
        if slot and rob.det[slot][k]:
            x = float(rob.xy[slot][k][0])
            if np.isfinite(x) and not on_own_side(rob.alliance[slot], x):
                if _outside_target(r, rob.alliance[slot], x):
                    L.at[i, "target"], L.at[i, "target_rule"] = "pass", "outside_zone"
                    land = np.array([r.land_x, r.land_y], float)
                    L.at[i, "land_zone"] = zone_of(land) if np.isfinite(land).all() else ""
                continue
        if r.target_fit != "pass":
            continue
        if slot:
            launchers = [slot]
        elif why in ("human_player", "hub_exit"):
            continue
        else:
            launchers = [c for c in ("" if pd.isna(r.candidates) else str(r.candidates)).split(";") if c]
            if not launchers or any(c not in SLOTS for c in launchers):
                continue
        if all(on_own_side(rob.alliance[s], float(rob.xy[s][k][0])) for s in launchers):
            L.at[i, "target"] = "own_hub"
            L.at[i, "target_rule"] = "own_zone"
            L.at[i, "land_zone"] = ""
    return L


# ============================================================================ per-frame shooting
def _spread(a: np.ndarray, k: np.ndarray) -> np.ndarray:
    """np.convolve(a, k, "same"), as long as a also where a is shorter than k (numpy gives k's length then)."""
    return np.convolve(np.pad(a, (0, max(0, len(k) - len(a)))), k, mode="same")[:len(a)]


def box_rate(counts: np.ndarray) -> np.ndarray:
    win = int(round(cfg.FPS))      # 1 s at the match's own rate
    return _spread(counts, np.ones(win) / (win / cfg.FPS))


def shooting_table(launches: pd.DataFrame, tracks: pd.DataFrame, rob: RobotTable, fm=None) -> pd.DataFrame:
    """fm: a stalls.FrameMap (broadcast stalls). Its cut frames are not match time: rates, bursts and confidences are
    computed over the match frames only (the frames on either side of a cut consecutive) and the cut frames' rows say
    not shooting, rate 0."""
    vframes = np.arange(rob.f0, rob.f1 + 1)
    keep = np.ones(len(vframes), bool) if fm is None or fm.empty else ~fm.in_cut(vframes)
    kidx = np.flatnonzero(keep)                    # match frame k -> row of the video frame
    pos = np.cumsum(keep) - 1                      # video row -> match frame index (valid where keep)
    n = len(kidx)
    nv = len(vframes)

    def at(f):   # the match-frame index of a launch frame, or -1 (outside the tracked frames, or in a cut)
        i = int(f) - rob.f0
        return int(pos[i]) if 0 <= i < nv and keep[i] else -1

    rows = {}
    shoot_any = {}
    per = {}
    for s in SLOTS:
        L = launches[launches.slot == s]
        cnt = {k: np.zeros(n) for k in ("all", "own_hub", "pass")}
        for _, r in L.iterrows():
            i = at(r.launch_frame)
            if 0 <= i < n:
                cnt["all"][i] += 1
                if r.target in ("own_hub", "pass"):
                    cnt[r.target][i] += 1
        amb = np.zeros(n)
        for _, r in launches[(launches.slot.fillna("") == "") &
                             launches.candidates.str.contains(s, regex=False)].iterrows():
            i = at(r.launch_frame)
            if 0 <= i < n:
                amb[i] += 1
        sh = np.zeros(n, bool)
        if keep.all():
            lf = np.sort(L.launch_frame.to_numpy(int) - rob.f0)
        else:   # match-frame indices (launches in a cut left out); outside the tracked frames: the distance to them
            v = L.launch_frame.to_numpy(int) - rob.f0
            lf = np.sort(np.array([x if x < 0 else (n + x - nv if x >= nv else int(pos[x]))
                                   for x in v if x < 0 or x >= nv or keep[x]], int))
        if len(lf):
            start = prev = lf[0]
            k = 1
            for x in list(lf[1:]) + [None]:
                if x is not None and x - prev <= BURST_GAP:
                    prev = x
                    k += 1
                    continue
                # clamp both ends: a burst wholly before the first tracked frame (launches in the pre-roll)
                # gives a negative end index, which Python slicing would read as "count from the end"
                lo, hi = max(0, start - BURST_PAD), min(n, prev + BURST_PAD + 1)
                if k >= BURST_MIN and hi > lo:
                    sh[lo:hi] = True
                if x is not None:
                    start = prev = x
                    k = 1
        shoot_any[s] = sh
        per[s] = dict(rate=box_rate(cnt["all"]), hub=box_rate(cnt["own_hub"]), pas=box_rate(cnt["pass"]),
                      amb=box_rate(amb), sh=sh, mconf=_mean_conf(L, n, rob.f0, at if not keep.all() else None))

    def full(a, fill):   # match-frame values back on the video frames, cut frames = fill
        if keep.all():
            return a
        out = np.full(nv, fill, dtype=a.dtype)
        out[kidx] = a
        return out

    for s in SLOTS:
        det = rob.det[s][kidx]
        age = rob.age[s][kidx]
        # another robot shooting within 1.5 m at the same time lowers the confidence
        close_shooter = np.zeros(n, bool)
        for o in SLOTS:
            if o == s:
                continue
            dist = np.hypot(*(rob.xy[s][kidx] - rob.xy[o][kidx]).T)
            close_shooter |= (dist < 1.5) & shoot_any[o]
        conf = np.where(det, 1.0, np.where(age <= COAST_LONG, 0.75, 0.5))
        conf = conf * np.where(close_shooter, 0.6, 1.0)
        p = per[s]
        conf = conf * np.where(p["sh"], 0.5 + 0.5 * p["mconf"], 1.0)
        conf = conf * np.where(p["amb"] > 0, 0.7, 1.0)
        rows[s] = pd.DataFrame(dict(
            frame=vframes, slot=s, shooting=full(p["sh"], False), rate_bps=np.round(full(p["rate"], 0.0), 3),
            hub_rate_bps=np.round(full(p["hub"], 0.0), 3), pass_rate_bps=np.round(full(p["pas"], 0.0), 3),
            conf=np.round(full(conf, 0.0), 3), ambiguous_rate_bps=np.round(full(p["amb"], 0.0), 3)))
    sh = pd.concat(rows.values())
    base = tracks[["frame", "t", "slot", "team", "alliance"]]
    out = base.merge(sh, on=["frame", "slot"], how="left")
    out["slot"] = pd.Categorical(out.slot, SLOTS, ordered=True)
    out = out.sort_values(["frame", "slot"]).reset_index(drop=True)
    out["slot"] = out["slot"].astype(str)
    return out[["frame", "t", "slot", "team", "alliance", "shooting", "rate_bps", "hub_rate_bps", "pass_rate_bps",
                "conf", "ambiguous_rate_bps"]]


def _mean_conf(L: pd.DataFrame, n: int, f0: int, at=None) -> np.ndarray:
    s = np.zeros(n)
    c = np.zeros(n)
    for _, r in L.iterrows():
        i = int(r.launch_frame) - f0 if at is None else at(r.launch_frame)
        if 0 <= i < n:
            s[i] += r.conf
            c[i] += 1
    k = np.ones(2 * int(round(cfg.FPS)) + 1)
    S, C = _spread(s, k), _spread(c, k)
    return np.where(C > 0, S / np.maximum(C, 1e-9), 0.0)


# ============================================================================ summary
def periods(match_id: str) -> list[tuple[str, int, int]]:
    """(name, first frame, end frame) of auto and each shift (video frames). Shift changes read in a broadcast
    stall's cut (stalls.py: the replay shows the score bar of moments already shown) are left out."""
    from ... import stalls as ST

    summ = json.loads((out_dir(match_id) / "overlay_summary.json").read_text())
    ev = summ["events"]
    sc = ST.clean_shift_changes(summ["shift_changes"], ST.frame_map(match_id))
    ch = {c["shift"]: c["frame"] for c in sc if c["shift"] >= 1}
    out = [("auto", ev["match_start"], ev["auto_end"])]
    ks = sorted(ch)
    for i, k in enumerate(ks):
        end = ch[ks[i + 1]] if i + 1 < len(ks) else ev["match_end"]
        out.append((f"shift{k}", ch[k], end))
    return out


def summary_table(match_id: str, launches: pd.DataFrame, shooting: pd.DataFrame, rob: RobotTable) -> pd.DataFrame:
    rows = []
    for s in SLOTS:
        for name, a, b in periods(match_id):
            sh = shooting[(shooting.slot == s) & (shooting.frame >= a) & (shooting.frame < b)]
            L = launches[(launches.slot == s) & (launches.launch_frame >= a) & (launches.launch_frame < b)]
            secs = float(sh.shooting.sum()) / cfg.FPS
            rows.append(dict(
                slot=s, team=rob.team[s], alliance=rob.alliance[s], period=name, start_frame=a, end_frame=b,
                seconds_shooting=round(secs, 2), launches=len(L),
                launches_own_hub=int((L.target == "own_hub").sum()), launches_pass=int((L.target == "pass").sum()),
                launches_unknown=int((L.target == "unknown").sum()),
                mean_rate_while_shooting_bps=round(len(L) / secs, 2) if secs > 0 else 0.0,
                ambiguous_launches_involving=int(((launches.slot.fillna("") == "") &
                                                  launches.candidates.str.contains(s, regex=False) &
                                                  (launches.launch_frame >= a) & (launches.launch_frame < b)).sum()),
            ))
    return pd.DataFrame(rows)


# ============================================================================ run
def _peak_rss_mb() -> float:
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / 2 ** 20 if sys.platform == "darwin" else r / 2 ** 10, 1)


def attrib_params(match_id: str | None = None) -> dict:
    """Attribution settings for a match: {"dchi2_min", "stream", "low_camera"} (FRC_SHOTS_ATTRIB, _ATTRIB)."""
    import os

    v = os.environ.get(ATTRIB_ENV, "").strip().lower()
    today = {"dchi2_min": DCHI2_MIN, "stream": "on", "low_camera": None}
    if v in ("", "0", "off", "none"):
        return today
    if v == "auto":
        if match_id is None:
            raise ValueError(f"{ATTRIB_ENV}=auto needs the match id")
        from . import shots_detect as _sd
        low = _sd.low_camera(_sd.auto_area_info(match_id))
    elif v in ("low", "1", "on"):
        low = True
    else:
        raise ValueError(f"{ATTRIB_ENV}={v!r}: expected off, auto or low")
    if not low:
        return dict(today, low_camera=False)
    d = os.environ.get("FRC_SHOTS_ATTRIB_DCHI2", "").strip()
    st = os.environ.get("FRC_SHOTS_ATTRIB_STREAM", "").strip().lower() or _ATTRIB["stream"]
    if st not in ("on", "off", "same"):
        raise ValueError(f"FRC_SHOTS_ATTRIB_STREAM={st!r}: expected on, off or same")
    return {"dchi2_min": float(d) if d else float(_ATTRIB["dchi2_min"]), "stream": st, "low_camera": True}


def stream_window(match_id: str) -> tuple[int, int]:
    """[first, stop) of the frames whose balls detect_launches looks at, known from the score bar before the match is tracked (its tracks run from the
    match's first frame to its last). one_pass.py finds the balls of these; if the tracks ask for others, detect_blobs reads the video itself."""
    first, last, log = track_window(json.loads((out_dir(match_id) / "overlay_summary.json").read_text())["events"], video_frames(match_id))
    stop, n = last + 1 + int(round(FLIGHT_TAIL_S * cfg.FPS)), video_frames(match_id)
    return log["first_written_frame"], max(last + 1, min(stop, n)) if n else stop


def detect_launches(match_id: str, f_start: int | None = None, f_stop: int | None = None,
                    verbose: bool = True) -> tuple[pd.DataFrame, dict]:
    from ... import stalls as ST

    cal = load_calibration(match_id)
    rm = RayModel(cal)
    tracks = load_tracks(match_id)
    rob = RobotTable(tracks, ST.frame_map(match_id))
    ev = json.loads((out_dir(match_id) / "overlay_summary.json").read_text())["events"]
    n_video = video_frames(match_id)
    last = track_window(ev, n_video)[1]   # the last match frame (match_window.py)
    f_start = rob.f0 if f_start is None else f_start
    if f_stop is None:
        f_stop = rob.f1 + 1
        if rob.f1 <= last:   # tracks end at the buzzer (track.py): follow balls already in flight
            f_stop += int(round(FLIGHT_TAIL_S * cfg.FPS))
            if n_video:
                f_stop = max(rob.f1 + 1, min(f_stop, n_video))
            rob.tail = f_stop - 1 - rob.f1
    with TM.part("moving fuel (kept, else from the video)"):
        frags, stats = extract(match_id, f_start, f_stop, rm, rob, verbose)
    TM.mark("joining and judging the flights")
    stats["stream_frames"] = [int(f_start), int(f_stop - 1)]
    ap = attrib_params(match_id)
    if ap["low_camera"] is not None:   # FRC_SHOTS_ATTRIB (experiment 72): what the attribution used
        stats["attribution"] = {k: ap[k] for k in ("dchi2_min", "stream", "low_camera")}
    above = above_window_rows(match_id)
    if above:   # FRC_SHOTS_ABOVE_WINDOW (experiment 68): blobs also read in the rows above the field window
        stats["above_window_rows"] = int(above)
    from . import shots_detect as _sd
    colour = _sd.s_min_info(match_id)
    if colour["s_min"] != _sd.S_MIN:
        stats["s_min"] = colour["s_min"]
        stats["s_min_pixels"] = colour["pixels"]
    amax = area_max(match_id)
    if amax != _sd.AREA_MAX:   # FRC_SHOTS_AREA_MAX (experiment 68): another largest blob area
        stats["blob_area_max"] = int(amax)
    if _sd.area_auto():        # FRC_SHOTS_AREA_MAX unset / auto (experiments 69-70): what the camera fit decided
        stats["blob_area_auto"] = _sd.auto_area_info(match_id)
    seam = seam_mode(match_id)
    if seam != "off":   # FRC_SHOTS_SEAM_MERGE (experiment 72)
        stats["seam_merge"] = seam
    flights = merge_fragments(frags, rm, rob, cal) if seam == "off" else merge_fragments(frags, rm, rob, cal, seam)
    stats["fragments"] = len(frags)
    stats["flights"] = len(flights)
    flights = [fl for fl in flights if not rolling(fl, rm)]
    stats["rolling_dropped"] = stats["flights"] - len(flights)
    if FAST.enabled("batch"):
        hfs = hub_fits_many(flights, rm, rob)
        rows = [classify(fl, rob, rm, hf, ap) if ap["low_camera"] else classify(fl, rob, rm, hf)
                for fl, hf in zip(flights, hfs)]
    else:
        rows = [classify(fl, rob, rm, ap=ap) if ap["low_camera"] else classify(fl, rob, rm) for fl in flights]
    for r in rows:
        r["stream_px"] = np.nan
    # before a flight can settle an ambiguous one beside it, or be taken for the same ball
    left = drop_stall_launches(match_id, pd.DataFrame(rows, columns=["launch_frame", "slot"]).reset_index(), stats)["index"].tolist()
    flights, rows = [flights[i] for i in left], [rows[i] for i in left]
    if ap["stream"] == "on":
        resolve_by_stream(flights, rows, cal)
    else:
        resolve_by_stream(flights, rows, cal, ap["stream"])
    off = [(ev["auto_end"] + DISABLED_SLACK, ev["teleop_start"] - 1), (ev["match_end"] + DISABLED_SLACK, 10 ** 9)]
    for r in rows:
        r.setdefault("dupes", 0)
        if r["best_slot"] in SLOTS and any(a < r["launch_frame"] < b for a, b in off):
            r["slot"], r["unassigned_reason"] = "", "robots_disabled"
    rows, stats["duplicates_dropped"] = dedupe_rows(rows)
    for r in rows:
        if r["slot"]:
            r["team"] = rob.team[r["slot"]]
            r["alliance"] = rob.alliance[r["slot"]]
    L = pd.DataFrame(rows, columns=LAUNCH_COLS)
    L["team"] = L["team"].astype("Int64")
    L = L.sort_values(["launch_frame", "first_frame", "u0", "v0"]).reset_index(drop=True)
    L = own_zone_rule(L, rob)
    late = L.launch_frame > last
    stats["match_window"] = {"last_match_frame": int(last), "after_buzzer_launches_dropped": int(late.sum()),
                             "after_buzzer_attributed_dropped": int((late & (L.slot.fillna("") != "")).sum())}
    return L[~late].reset_index(drop=True), stats


def drop_stall_launches(match_id: str, L: pd.DataFrame, stats: dict) -> pd.DataFrame:
    """Launches whose launch frame lies in a broadcast stall's cut (stalls.py) are dropped: the frozen picture shows
    no flight and the replay shows flights already counted before the freeze. So are those in a stretch without a usable picture
    (match.json no_picture). Recorded in stats["broadcast_stalls"]."""
    from ... import stalls as ST

    fm = ST.frame_map(match_id)
    if fm.empty or not len(L):
        return L
    f = L.launch_frame.to_numpy(int)
    gone = fm.in_cut(f)
    for x in ST.for_match(match_id)["stalls"]:             # entered by hand: the camera's fit does not hold there
        if x["kind"] == "no_picture":
            gone |= (f >= x["unseen"][0]) & (f < x["unseen"][1])
    stats["broadcast_stalls"] = {"rule": ST.RULE, "cuts": [list(c) for c in fm.cuts],
                                 "launches_in_cuts_dropped": int(gone.sum()),
                                 "attributed_dropped": int((gone & (L.slot.fillna("") != "")).sum())}
    return L[~gone].reset_index(drop=True)


def dedupe_rows(rows: list[dict]) -> tuple[list[dict], int]:
    """Count a ball seen as an early (rising) and a late (descending) fragment once (see EARLY_F)."""
    drop = set()
    by_src: dict = {}
    for i, r in enumerate(rows):
        by_src.setdefault(r["best_slot"], []).append(i)
    for src in sorted(by_src, key=str):
        idx = by_src[src]
        early = [i for i in idx if rows[i]["first_frame"] - rows[i]["launch_frame"] <= EARLY_F]
        late = [i for i in idx if rows[i]["first_frame"] - rows[i]["launch_frame"] > EARLY_F]
        pairs = sorted((abs(rows[i]["launch_frame"] - rows[j]["launch_frame"]), rows[j]["launch_frame"],
                        rows[j]["first_frame"], j, i)
                       for j in late for i in early
                       if abs(rows[i]["launch_frame"] - rows[j]["launch_frame"]) <= DUP_DFL
                       and rows[i]["end_frame"] < rows[j]["first_frame"])
        used_e, used_l = set(), set()
        for _, _, _, j, i in pairs:
            if i in used_e or j in used_l:
                continue
            used_e.add(i)
            used_l.add(j)
            keep, gone = (i, j) if rows[i]["n_points"] >= rows[j]["n_points"] else (j, i)
            rows[keep]["dupes"] = rows[keep].get("dupes", 0) + 1
            rows[keep]["first_frame"] = min(rows[i]["first_frame"], rows[j]["first_frame"])
            drop.add(gone)
    return [r for k, r in enumerate(rows) if k not in drop], len(drop)


@TM.part("tracks and camera")
def run(match_id: str = DEFAULT_MATCH_ID, f_start: int | None = None, f_stop: int | None = None,
        verify: bool = True) -> dict:
    cfg.use_match(match_id)
    from ...overlay import require_events

    require_events(match_id)   # clear error when the score bar gave no match period
    t0 = time.time()
    od = out_dir(match_id)
    tracks = load_tracks(match_id)
    rob = RobotTable(tracks)
    L, stats = detect_launches(match_id, f_start, f_stop)
    partial = f_start is not None or f_stop is not None
    TM.mark("writing the tables")
    rep = write_outputs(match_id, L, stats, tracks, rob, frames=[int(f_start or rob.f0), int((f_stop or rob.f1 + 1) - 1)],
                        partial=partial, verify=verify)
    rep["runtime_s"] = round(time.time() - t0, 1)
    rep["peak_rss_mb"] = _peak_rss_mb()
    suffix = "_partial" if partial else ""
    (work_dir(match_id, "shots") if partial else od).joinpath(f"shots_report{suffix}.json").write_text(
        json.dumps(rep, indent=2, default=_json_default))
    print(f"shots: {len(L)} launches ({rep['launches']['by_target']}), {rep['runtime_s']}s, "
          f"peak RSS {rep['peak_rss_mb']} MB", flush=True)
    return rep


def write_outputs(match_id: str, L: pd.DataFrame, stats: dict, tracks: pd.DataFrame, rob: RobotTable, frames: list,
                  partial: bool = False, verify: bool = True) -> dict:
    """Write launches.csv, shooting.csv, shots_summary.csv from a final launch table; return the report (without
    runtime_s / peak_rss_mb, which the caller adds before writing shots_report.json). Shared by run() and
    shots_relabel.relabel() so both produce the same files from the same launch table."""
    od = out_dir(match_id)
    suffix = "_partial" if partial else ""
    wd = work_dir(match_id, "shots")
    L.to_csv((wd if partial else od) / f"launches{suffix}.csv", index=False)
    from ... import stalls as ST

    S = shooting_table(L, tracks, rob, ST.frame_map(match_id))
    S.to_csv((wd if partial else od) / f"shooting{suffix}.csv", index=False)
    summ = summary_table(match_id, L, S, rob)
    summ.to_csv((wd if partial else od) / f"shots_summary{suffix}.csv", index=False)
    rule = L.get("target_rule", pd.Series(dtype=str)).fillna("")
    rep = dict(
        match_id=match_id, frames=frames,
        detection_stats=stats,
        launches=dict(total=int(len(L)), by_target=L.target.value_counts().to_dict(),
                      attributed=int((L.slot.fillna("") != "").sum()),
                      unattributed_by_reason=L[L.slot.fillna("") == ""].unassigned_reason.value_counts().to_dict(),
                      by_slot=L.slot.fillna("").replace("", "none").value_counts().to_dict(),
                      by_target_fit=(L.target_fit.value_counts().to_dict() if "target_fit" in L else {}),
                      relabelled_by_rule=rule[rule != ""].value_counts().to_dict()),
        parameters={k: v for k, v in globals().items() if k.isupper() and isinstance(v, (int, float, tuple))},
    )
    from . import shots_detect, shots_fit
    rep["parameters"].update({f"detect.{k}": v for k, v in vars(shots_detect).items()
                              if k.isupper() and isinstance(v, (int, float, tuple, list))})
    if "s_min" in stats:  # also when relabelling a stored launch table without its video
        rep["parameters"]["detect.S_MIN"] = stats["s_min"]
    rep["parameters"].update({f"fit.{k}": v for k, v in vars(shots_fit).items()
                              if k.isupper() and isinstance(v, (int, float))})
    rep["parameters"].update({"FPS": cfg.FPS, "fit.FPS": cfg.FPS})   # per match (config.use_match)
    if verify and not partial:
        from .shots_verify import verify_all
        with TM.part("checks against hand labels"):
            rep["verification"] = verify_all(match_id, L, S, rob)
    return rep


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def load_launches(match_id: str = DEFAULT_MATCH_ID) -> pd.DataFrame:
    df = pd.read_csv(out_dir(match_id) / "launches.csv", keep_default_na=True)
    df["team"] = df["team"].astype("Int64")
    for c in ("slot", "land_zone", "candidates", "unassigned_reason", "target_rule"):
        if c in df.columns:   # target_rule: tables written since 2026-12-15 (own-zone rule)
            df[c] = df[c].fillna("")
    return df


def load_shooting(match_id: str = DEFAULT_MATCH_ID) -> pd.DataFrame:
    df = pd.read_csv(out_dir(match_id) / "shooting.csv")
    df["team"] = df["team"].astype("Int64")
    return df


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--match", default=DEFAULT_MATCH_ID)
    ap.add_argument("--start", type=int, default=None, help="first frame (development; writes to data/work)")
    ap.add_argument("--stop", type=int, default=None, help="stop frame, exclusive (development)")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--fast", nargs="?", const="1", default=None, metavar="OPTS",
                    help="fast paths (sets FRC_SHOTS_FAST; unset = shots_fastfit.DEFAULT, '0' = the original code, "
                         "'1' = all, or a list such as fit,batch,link; see shots_fastfit.py)")
    a = ap.parse_args()
    if a.fast is not None:
        import os
        os.environ["FRC_SHOTS_FAST"] = a.fast
    run(a.match, a.start, a.stop, verify=not a.no_verify)


if __name__ == "__main__":
    main()
