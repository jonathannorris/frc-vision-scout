"""Launches per robot counted from the alliance views (OPT-IN: FRC_VIEW_LAUNCHES=1; off = nothing runs, nothing changes).

    uv run python -m frc_vision_scout.view_launches --match <match>

The two low cameras under the field view show nearly the whole flight from a shooter to its hub, larger and less crowded
than the field camera does. This stage counts the balls each robot LAUNCHES at its own hub (misses included). It does
not say which went in, and nothing else in the pipeline reads its output: the fuel split, launches.csv and the site
export are untouched. Experiment 94 (docs/pipeline.md, "Launches per robot from the alliance views").

Needs tracks.csv, launches.csv, overlay_summary.json and view_cameras.json (the view pass), and decodes the video once.
Writes into data/out/<match>/:
  view_launches.csv          one row per counted flight
  view_robot_launches.csv    per robot: launches (flights + maybe pairs) with a low-high range, passes, what saw them
  view_launches_report.json  settings, cameras, times

Method (classical; no training; the constants were chosen on simulated matches, see the experiment):
  1. view_balls.py finds the moving yellow balls of every frame and splits touching ones.
  2. link: smooth triplets are followed forward with a constant image acceleration; the best non-overlapping arcs stay.
  3. fit: an arc is a flight under gravity tied softly to a source: each robot at its launch frame, a human player, or
     the hub's own outflow. A robot on its own side has a soft prior toward its hub. The ball's size in the picture,
     through the lens, helps to tell a near robot from a far one. Where the tracker only carried a robot on without
     seeing it, its launch point may lie further off, the more so the longer ago it was seen. A flight that comes down in
     this end's hub is not given to a robot of the other alliance.
  4. refine / follow: the flight collects the detections along its own path and is fitted again. Where a flight breaks
     off (balls hit each other in the air) its complete first part is enough; where a ball leaves the top of the picture
     its rise is judged alone. Specks and balls lying, held or rolling are not tried.
  5. choose: flights are taken best first, and each must explain yellow that no taken flight explains. Then every robot's
     own flights propose more launches between them, and launches the field camera or the other alliance camera saw are
     tried in the shooter's own picture. A flight counts when its evidence score is at least MIN_EVIDENCE.
     In an alliance view some flights are hidden at the same places every time: behind the tower, or pale before a lamp. Such
     places are learned from the match's own well-fitted flights (Picture.learn_blind), and a ball missing there is no
     evidence against a flight that is strong otherwise and comes down in the robot's own hub (experiment 102).
  6. A field-camera launch with no partner counts alone only where the shooter's own picture could not have shown it.
A launch from the robot's own side (shots.own_zone_rule's line) is a shot, any other a pass (the owner's rule). Where the
tracker had lost the robot and its carried position lies near that line, the flight decides: into the own hub or not. In the split
layout the passes come from view_passes.py: the field camera and both views together.
Two balls fired side by side may never separate in the picture. How much yellow a flight shows against one ball's, and how
often this robot's flights are that large, give the chance that it stands for one ball more; per robot as many flights
count twice (maybe_two) as these chances add up to. The low end of the range counts them once.
Houston and California ("cmp2026", experiment 102): there the side views are cut just above the hub and are of no use to
the count, but the field camera stands close: a ball is 6-13 px in radius and in the picture for its whole flight. The
same method then runs on that one picture, with the rows above the field window (field_pane, FieldViewCamera), for both
alliances. Different there: a launch must rise over OVER m, which removes balls bouncing on the floor and in robots; a
flight from outside the own side into the own hub is not believed; a lump of balls counts by its yellow, up to three;
of an interlaced video one instant per frame is used. It needs calibration.json and no view cameras.
The match is searched in two halves and the two views are fitted side by side, in two processes on Linux
(FRC_VIEW_LAUNCHES_WORKERS, default 2; 1 = one process); the numbers are the same.
"""
from __future__ import annotations

import argparse
import copy
import heapq
import json
import os
import time
from dataclasses import dataclass, replace
from functools import partial

import cv2
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree

from ... import config as cfg
from ... import field_geometry as GEO
from ... import native
from ... import timing as TM
from . import view_balls as VB
from ...parallel import fork_map
from .shots import HP_XY, OWN_SIDE_TOL_M, SLOTS

ENV = "FRC_VIEW_LAUNCHES"
BOTH_ENV = "FRC_THROWS_BOTH"                       # people's throws of both counters where the field camera is counted (both_counters): unset = on BOTH_SCREENS only, 1 = all, 0 = none
EVENTS_FILE, ROBOTS_FILE, REPORT_FILE = "view_launches.csv", "view_robot_launches.csv", "view_launches_report.json"
THROWS_FILE = "view_human_throws.csv"             # human players' throws at the own hub, seen by the alliance views, or of both counters
BOTH = "both_counters"                             # report: throws.<alliance>.counts with FRC_THROWS_BOTH
METHOD = {2: "view_launches_v2 (experiment 94, part 3)", 3: "view_launches_v3 (experiment 94, part 4)"}      # by shots_version
METHOD_FIELD = "view_launches_v2 in the field camera (experiment 102)"
SOURCE, SOURCE_FIELD = "alliance_view", "field_camera_v3"     # which picture the count comes from (tables.robot_launches)
G, BALL_R = -9.81, 0.075
USUAL_FPS, USUAL_WITHIN = 30.0, 0.015           # videos of 29.55 to 30.45 frames a second are worked out as 30 (fps())
EZ, I3 = np.array([0.0, 0.0, 1.0]), np.eye(3)
HUBS = np.array([GEO.HUB_RED, GEO.HUB_BLUE], float)
HUB_Z = 1.83                                      # m, the opening
OWN_X = (11.319 - OWN_SIDE_TOL_M, 5.222 + OWN_SIDE_TOL_M)   # red: x >=, blue: x <= (shots.own_zone_rule)
HUMAN, OUTFLOW = 6, 8                             # sources: 0-5 robots, 6-7 human players, 8-9 hub outflow (red, blue)

# linking (px, frames)
LINK = dict(big=10.0, sbig=0.20, seed_big=0.30, vmin=1.2, vmax=85.0, seed_a=3.0, seed_av=0.10, gravity=0.145, s0=0.9, sr=0.05, sv=0.035, drift=0.22, gate=3.3,
            miss=3, rlo=0.55, rhi=1.8, nmin=5, fresh=0.25)
# launch point (m): spread across the floor, height, its spread; and the same for people and for balls leaving a hub
ROBOT, PERSON, HUB_OUT = (0.38, 0.62, 0.25), (0.6, 1.9, 0.35), (0.7, 1.3, 0.6)
CARRIED, CARRIED_FREE, CARRIED_MAX = 0.035, 5, 1.5  # m more per frame since the tracker last found the robot, after 5
HOME_SD = 2.0                                     # a carried position this many spreads outside the own side may still be inside
NEVER_SEEN = 1.0                                  # s, a robot found for less than this all match has no place and launches nothing
PARTNER = 1.8                                     # m, two robots' widths: a launch this close to a partner the tracker sees is not a lost robot's
T_HUB, RISE, RISE_SD = 1.0, 5.8, 1.1              # a shot reaches its hub after about 1 s, leaving upward at 5.8 m/s
PASS_TO, PASS_S, PASS_MAX = 2.5, 1.15, 9.0         # a pass comes down this far from the own wall (m), after s, m/s at most
PASS_SD = (2.5, 2.0, 1.3)                          # m/s: along the field, across, up
LEADS = np.arange(-1.0, 26.0)                     # launch at most this many frames before the first point
LEADS_FIELD = np.arange(-1.0, 38.0)               # field camera: a shooter past the picture's edge is seen late
OVER, LAUNCH_Z = 1.7, (0.0, 1.8)                   # m, field camera: a launch rises at least this high; heights it starts from
HUB_NEAR, NOT_THEIRS = 1.0, 30.0                   # m; chi2: robots do not fire at the other alliance's hub
REACH = 9.5                                       # m from the alliance wall: farther robots are no source in its view (the passes ask for all: Sources.reach)
SPEEDS = (2.5, 13.5)                              # m/s
SIZE_SD, SIZE_MAX = 0.14, 30.0                    # ln(size ratio) of a flight; most it may cost (chi2)
GATE, GATE_PX, GATE_NEAR = 1.0, 3.5, 0.8          # a ball is on the path within GATE radii + GATE_PX (more when near)
SIZE_LO, SIZE_HI = 0.55, 1.6                      # measured / expected radius of one ball
FLIGHT_MAX = 1.7                                  # s
MIN_NEW, MIN_NEW_SHORT, NEW_SHARE = 6, 5, 0.45    # sightings nobody has explained
MIN_COVER, WHOLE, PART_COVER = 0.70, 0.70, 0.85
MAX_MISSED = 7                                    # visible frames after the launch without the ball
MAX_RMS, MAX_RMS_R, SEED_RMS = 3.0, 0.07, 2.5
SEED_LEN, SEED_STEP = 9, 5
ROLL = (5.0, 3.0, 4.0)                            # m/s at most, px, times the flight's own error: a ball rolling on the floor explains the piece as well
TUMBLE = (2.8, 40.0)                              # px, a flight that fits worse than this over no more than so many times its error
SPECK, STILL, ROLLING, LOW_ROW = 3.2, 1.5, 4.0, 250   # px radius, px a frame, px a frame, row: not worth a fit
GROW, GROW_FOLLOW = (3, 8, 20, 60, 60), (9, 15, 24, 60, 60)
TEMPLATES, OUTLETS = 6, (0.0, 0.09, -0.09, 0.17, -0.17, 0.33, -0.33)      # copies of a robot's nearest launches, m to the side
PER_FRAME = 5                                     # proposals followed per robot and launch frame
BURST, NEAR, ROUNDS = 14, 45, 2                   # frames around a robot's own launches searched for more
FREE, FREE_EARLY = 0.4, 0.35
OTHER_NEW, OTHER_SHARE, OTHER_COVER, SAME_DT = 4, 0.3, 0.5, 2.5   # launches another camera saw
BESIDE = 1.7                                      # m: a shooter this close to the camera sends its balls over the lens
MIN_EVIDENCE, PASS_EVIDENCE = 0.5, 0.97
# blind places of an alliance view, learned from the match (Picture.learn_blind): px a cell, limits of the ball radius (px) between
# the three depths, flights that must have passed, share of them found there at most; and which flights teach: sightings, fit error, lead
BLIND = -2
BLIND_CELL, BLIND_DEPTH, BLIND_PASS, BLIND_SEEN, TEACH = 16, (4.5, 7.0), 8, 0.35, (12, 2.0, 12.0)
BLIND_WIDE, LOOKS = 0.25, 2                       # the same share for a cell with its neighbours; looks after the first
# evidence score: 1, new sightings, expected frames, fit error, cover, late start, lead over the next source, tiny ball
EVIDENCE = (-0.483, 2.12, 1.403, -0.635, 0.238, -3.707, 0.13, -1.295)
# chance of one ball more in a flight: 1, ln(yellow / one ball's), the same above 1.3, the robot's share of large ones
VOLLEY = (-3.94, 4.50, 0.85, 8.47)
# the same in the field camera, whose flights are seen whole: balls more = slope x (yellow / one ball's - start), at most;
# a flight never seen clear of others gets this share of the robot's mean, itself drawn to 0 by so many flights
LUMP, UNSEEN = (1.3, 1.1, 2.0), (0.35, 5)
LOW, HIGH = (3.0, 0.12), (4.0, 0.20)              # range: launches -/+ (balls, share)
HIGH_FIELD = (4.0, 0.40)                          # the high in the field camera: very fast shooters come out up to a fifth short


def enabled(env: str = ENV) -> bool:
    """FRC_VIEW_LAUNCHES: 1/on/true/yes = on; unset, empty or 0/off/false/no = off (the default)."""
    v = os.environ.get(env, "").strip().lower()
    if v in ("", "0", "off", "false", "no"):
        return False
    if v in ("1", "on", "true", "yes"):
        return True
    raise ValueError(f"{env}={v!r}: use 1/on or 0/off")


def workers() -> int:
    """FRC_VIEW_LAUNCHES_WORKERS: processes this stage may use (default 2; 1 = all in this process)."""
    return max(1, int(os.environ.get("FRC_VIEW_LAUNCHES_WORKERS", "").strip() or 2))


def fps() -> float:
    """Frames a second for the flights: the match's own analysis rate (cfg.FPS, set by cfg.use_match), read at call time. Within USUAL_WITHIN of 30 it is
    30: every limit here was measured that way, gravity is then at most 3 % off, and the matches counted so far keep their counts."""
    return USUAL_FPS if abs(cfg.FPS - USUAL_FPS) <= USUAL_WITHIN * USUAL_FPS else cfg.FPS


# ------------------------------------------------------------------------------------------------ camera
class ViewCamera:
    """One alliance view's fit (view_cameras.json: pinhole with k1, k2), in view pixels and field metres."""

    def __init__(self, fit: dict):
        self.K, d = np.array(fit["K"], float), np.array(fit["dist"], float).ravel()
        self.k1, self.k2 = float(d[0]), float(d[1])
        self.R = cv2.Rodrigues(np.array(fit["rvec"], float))[0]
        self.C = -self.R.T @ np.array(fit["tvec"], float).ravel()
        self.f = float(self.K[0, 0])
        self.ends = (int(self.C[0] < GEO.FIELD_LENGTH / 2),)      # the alliances whose shots it is there for (0 red)
        ru = np.linspace(0, 1.3, 2600)
        rd = ru * (1 + self.k1 * ru ** 2 + self.k2 * ru ** 4)
        k = int(np.argmax(np.diff(rd) <= 0)) or len(rd) - 1       # up to where the lens model folds
        self._table = rd[:k + 1], ru[:k + 1]

    def _normal(self, X):
        p = (np.atleast_2d(np.asarray(X, float)) - self.C) @ self.R.T
        z = p[:, 2]
        bad = z < 0.3
        z = np.where(bad, 1.0, z)
        a, b = p[:, 0] / z, p[:, 1] / z
        r2 = a * a + b * b
        return p, a, b, r2, bad | (r2 > 1.1)

    def project(self, X) -> np.ndarray:
        if (got := native.use("look", self, X)) is not None:
            return got[0]
        _, a, b, r2, bad = self._normal(X)
        return self._pixels(a, b, r2, bad)

    def _pixels(self, a, b, r2, bad) -> np.ndarray:
        s, uv = 1 + self.k1 * r2 + self.k2 * r2 * r2, np.empty((len(a), 2))
        uv[:, 0], uv[:, 1] = self.K[0, 0] * a * s + self.K[0, 2], self.K[1, 1] * b * s + self.K[1, 2]
        uv[bad] = np.nan
        return uv

    def both(self, X) -> tuple[np.ndarray, np.ndarray]:
        """(project(X), radius(X))"""
        if (got := native.use("look", self, X)) is not None:
            return got
        p, a, b, r2, bad = self._normal(X)
        return self._pixels(a, b, r2, bad), self._size(p, r2, bad)

    def radius(self, X) -> np.ndarray:
        """Radius in px of a ball at X along the narrower axis of its image (what view_balls measures)."""
        if (got := native.use("look", self, X)) is not None:
            return got[1]
        p, _, _, r2, bad = self._normal(X)
        return self._size(p, r2, bad)

    def _size(self, p, r2, bad) -> np.ndarray:
        q = BALL_R * self.f / np.maximum(np.sqrt((p * p).sum(1)), 0.3)
        w = 1 + r2
        q = q * np.minimum((1 + 3 * self.k1 * r2 + 5 * self.k2 * r2 * r2) * w,
                           (1 + self.k1 * r2 + self.k2 * r2 * r2) * np.sqrt(w))
        q[bad] = np.nan
        return q

    def rays(self, uv) -> np.ndarray:
        q = (np.asarray(uv, float).reshape(-1, 2) - [self.K[0, 2], self.K[1, 2]]) / [self.K[0, 0], self.K[1, 1]]
        h = np.hypot(q[:, 0], q[:, 1])
        p = q * (np.interp(h, *self._table) / np.maximum(h, 1e-9))[:, None]
        d = np.c_[p, np.ones(len(p))] @ self.R
        return d / np.linalg.norm(d, axis=1, keepdims=True)


class FieldViewCamera:
    """The field camera's calibration (field.Camera, a fisheye) with a ViewCamera's functions; its rows are moved down by
    `down` px, so that row 0 is the first row of the searched area."""

    def __init__(self, cam, down: float = 0.0):
        self.cam, self.down = cam, down
        self.R, self.t, self.C = cam.R, np.asarray(cam.tvec, float), cam.center
        self.f = float(np.sqrt(cam.fx * cam.fy))
        self.ends = (0, 1)
        th = np.linspace(0, 1.45, 2900)
        k = np.asarray(cam.k, float)
        td = th * (1 + k[0] * th ** 2 + k[1] * th ** 4 + k[2] * th ** 6)
        n = int(np.argmax(np.diff(td) <= 0)) or len(td) - 1
        self._table = td[:n + 1], np.tan(th[:n + 1])

    def _angles(self, X):
        p = np.atleast_2d(np.asarray(X, float)) @ self.R.T + self.t
        r = np.hypot(p[:, 0], p[:, 1])
        th = np.arctan2(r, p[:, 2])
        k, t2 = self.cam.k, th * th
        return p, r, th, th * (1 + k[0] * t2 + k[1] * t2 ** 2 + k[2] * t2 ** 3), (p[:, 2] < 0.3) | (th > 1.2)

    def both(self, X) -> tuple[np.ndarray, np.ndarray]:
        """(project(X), radius(X))"""
        if (got := native.use("look", self, X)) is not None:
            return got
        got = self._angles(X)
        return self._pixels(got), self._size(got)

    def project(self, X) -> np.ndarray:
        if (got := native.use("look", self, X)) is not None:
            return got[0]
        return self._pixels(self._angles(X))

    def radius(self, X) -> np.ndarray:
        if (got := native.use("look", self, X)) is not None:
            return got[1]
        return self._size(self._angles(X))

    def _pixels(self, got) -> np.ndarray:
        p, r, _, td, bad = got
        s = td / np.maximum(r, 1e-9)
        uv = np.c_[self.cam.fx * p[:, 0] * s + self.cam.cx, self.cam.fy * p[:, 1] * s + self.cam.cy + self.down]
        uv[bad] = np.nan
        return uv

    def _size(self, got) -> np.ndarray:
        p, _, th, td, bad = got
        k, t2 = self.cam.k, th * th
        along = 1 + 3 * k[0] * t2 + 5 * k[1] * t2 ** 2 + 7 * k[2] * t2 ** 3
        q = BALL_R * self.f / np.maximum(np.sqrt((p * p).sum(1)), 0.3) * np.minimum(along, td / np.maximum(np.sin(th), 1e-9))
        q[bad] = np.nan
        return q

    def rays(self, uv) -> np.ndarray:
        q = (np.asarray(uv, float).reshape(-1, 2) - [self.cam.cx, self.cam.cy + self.down]) / [self.cam.fx, self.cam.fy]
        h = np.hypot(q[:, 0], q[:, 1])
        p = q * (np.interp(h, *self._table) / np.maximum(h, 1e-9))[:, None]
        d = np.c_[p, np.ones(len(p))] @ self.R
        return d / np.linalg.norm(d, axis=1, keepdims=True)


@dataclass(frozen=True)
class Pane:
    """Where a camera's picture lies in the searched area (view_balls.Area) and which part of it can show a ball: px of
    the picture, except x0 and cols (columns of the half-size yellow mask)."""
    x0: int = 0
    cols: int = 478
    left: float = 3
    right: float = 948
    top: float = 2
    bottom: float = 358                          # of a whole ball; `low` of a new ball's centre
    low: float = 355
    hidden: tuple = ()                           # graphics drawn over the picture: (u0, v0, u1, v1)
    low_row: float = 250                         # balls that roll are lower than this row
    seen: tuple = ()                             # (first, last frame) the camera's fit holds for; () = all
    over: float | None = None                    # m: a launch must rise at least this high (None: not asked)

    def shows(self, uv, q) -> np.ndarray:
        u, v = uv[:, 0], uv[:, 1]
        ok = np.isfinite(u) & (u > self.left) & (u < self.right) & (v > self.top) & (v <= self.bottom - q)
        for a, b, c, d in self.hidden:
            ok &= ~((u > a - q) & (u < c + q) & (v > b - q) & (v < d + q))
        return ok


LEFT, RIGHT = Pane(), Pane(x0=482)               # the split layout's two views


class Yellow:
    """The kept yellow of one picture in every frame, one bit a mask cell, and which of it a counted launch explains."""

    def __init__(self, masks: np.ndarray, shape: tuple, x0: int, cols: int):
        self.any = masks.reshape(len(masks), shape[0], shape[1] // 8)
        self.taken = np.zeros_like(self.any)
        self.x0, self.shape = x0, (len(masks), shape[0], cols)

    def __len__(self):
        return len(self.any)

    def at(self, k, y, x, free: bool) -> np.ndarray:
        """0/1: is there yellow (free: that no counted launch explains)?"""
        x = x + self.x0
        i, s = (k * self.any.shape[1] + y) * self.any.shape[2] + (x >> 3), 7 - (x & 7)
        v = self.any.ravel()[i]
        if free:
            v = v & ~self.taken.ravel()[i]
        return (v >> s) & 1

    def part(self, k: int, rows: slice, cols: slice) -> np.ndarray:
        a, b, _ = cols.indices(self.shape[2])
        r = self.any[k, rows]
        return np.unpackbits(r, axis=1)[:, self.x0 + a:self.x0 + b] if a < b else np.zeros((len(r), 0), np.uint8)

    def take(self, k: int, r0: int, c0: int, m: np.ndarray) -> None:
        """Cells [r0:, c0:] with m set are explained."""
        full = np.zeros((m.shape[0], self.any.shape[2] * 8), np.uint8)
        full[:, self.x0 + c0:self.x0 + c0 + m.shape[1]] = m
        self.taken[k, r0:r0 + len(m)] |= np.packbits(full, axis=1)


def found_size(q):
    """The ball finder's radius over the true one, by true radius in px."""
    return np.clip(0.93 - 0.009 * (np.asarray(q) - 8), 0.72, 0.95)


def smallest(cam, uv) -> np.ndarray:
    """The ball finder's radius for a ball at each pixel as far away as a ball over the field can be."""
    ray, lo, hi = cam.rays(uv), np.array([-0.5, -0.5, 0.0]), np.array([GEO.FIELD_LENGTH + 0.5, GEO.FIELD_WIDTH + 0.5, 6.0])
    with np.errstate(divide="ignore", invalid="ignore"):
        s = np.where(ray > 0, (hi - cam.C) / ray, np.where(ray < 0, (lo - cam.C) / ray, np.inf)).min(1)
    q = np.nan_to_num(cam.radius(cam.C + ray * np.maximum(s, 0.3)[:, None]), nan=0.0)
    return q * found_size(q)


def path(A, V, f0, t) -> np.ndarray:
    s = (np.asarray(t, float) - f0) / fps()
    X = s[:, None] * V
    X += A
    X[:, 2] += 0.5 * G * s * s
    return X


def _median(x: np.ndarray) -> float:
    """numpy.median of a short array without NaN."""
    x, n = np.sort(x), len(x)
    return float(x[n // 2]) if n % 2 else float((x[n // 2 - 1] + x[n // 2]) / 2)


# ------------------------------------------------------------------------------------------------ 2. arcs
def _follow_arcs(f, X, r, p):
    """Every chain of detections that moves smoothly: [(indices, summed squared error)]."""
    f0, f1 = f[0], f[-1]
    st = np.searchsorted(f, np.arange(f0, f1 + 2))

    def at(t):
        return np.arange(st[t - f0], st[t - f0 + 1]) if f0 <= t <= f1 else np.zeros(0, int)

    def alike(q):
        return (q > p["rlo"]) & (q < p["rhi"])

    F = np.array([[1, 1, 0.5], [0, 1, 1], [0, 0, 1.0]])
    q0 = np.array([1 / 6, 0.5, 1.0])
    Q = p["drift"] ** 2 * np.outer(q0, q0)
    S, C, R, M = np.zeros((0, 3, 2)), np.zeros((0, 3, 3)), np.zeros(0), np.zeros(0, int)
    err, last, H, done = np.zeros(0), np.zeros((0, 2), int), [], []
    size, many, gate2 = np.zeros(0, int), len(f) + 1, p["gate"] ** 2       # size: balls in each chain
    for t in range(f0 + 2, f1 + 1):
        a, b, c = at(t - 2), at(t - 1), at(t)
        if len(R):
            S = np.einsum("ij,njk->nik", F, S)
            C = F @ C @ F.T + Q
            wide = p["sbig"] * np.maximum(R - p["big"], 0)        # a large ball is blurred: its centre jumps
            var = C[:, 0, 0] + (p["s0"] + p["sr"] * R + wide + p["sv"] * np.hypot(*S[:, 1].T)) ** 2
            hit, pick = np.zeros(len(R), bool), np.zeros(len(R), int)
            if len(c):
                rr = r[c][None] / R[:, None]
                off = X[c][None] - S[:, None, 0]
                q = (off[..., 0] ** 2 + off[..., 1] ** 2) / var[:, None]
                near = np.nonzero(alike(rr) & (q < gate2))            # the size only adds to it
                cost = np.full(q.shape, 1e9)
                cost[near] = q[near] + 2 * np.log(rr[near].clip(0.2, 5)) ** 2 * 4
                pick = cost.argmin(1)
                qm = cost[np.arange(len(R)), pick]
                hit = qm < gate2
            K = C[:, :, 0] / var[:, None]
            h = np.nonzero(hit)[0]
            if len(h):
                e = X[c[pick[h]]] - S[h, 0]
                S[h] += K[h, :, None] * e[:, None]
                C[h] -= K[h, :, None] * C[h][:, :1, :]
                R[h] = 0.75 * R[h] + 0.25 * r[c[pick[h]]]
                err[h] += qm[h]
                size[h] += 1
                got = c[pick[h]]
                for k, x in zip(h.tolist(), got.tolist()):
                    H[k].append(x)
                last[h, 0] = last[h, 1]
                last[h, 1] = got
            M = np.where(hit, 0, M + 1)
            keep = M <= p["miss"]
            lab = last[:, 0] * many + last[:, 1]                  # chains with the same last two balls: keep the longest
            o = np.lexsort((-(size - err * 0.05), lab))
            dup = np.zeros(len(R), bool)
            dup[o[1:]] = lab[o[1:]] == lab[o[:-1]]
            done += [(np.array(H[k]), err[k]) for k in np.nonzero(~keep & ~dup & (size >= p["nmin"]))[0].tolist()]
            k = np.nonzero(keep & ~dup)[0]
            if len(k) < len(R):
                S, C, R, M, err, last, size, H = S[k], C[k], R[k], M[k], err[k], last[k], size[k], [H[j] for j in k.tolist()]
        if not (len(a) and len(b) and len(c)):
            continue
        v1 = X[b][None] - X[a][:, None]
        n1 = np.hypot(v1[..., 0], v1[..., 1])
        ia, ib = np.nonzero((n1 > p["vmin"] * 0.5) & (n1 < p["vmax"]) & alike(r[a][:, None] / r[b]))
        if not len(ia):
            continue
        rm, v = 0.5 * (r[a][ia] + r[b][ib]), v1[ia, ib]
        to = X[b][ib] + v
        to[:, 1] += p["gravity"] * rm
        tol = p["seed_a"] + p["seed_av"] * n1[ia, ib] + 0.06 * rm + p["seed_big"] * np.maximum(rm - p["big"], 0)
        j, k = _within(to, X[c], tol)
        ok = alike(r[c][k] / rm[j])
        ok[ok] = ~np.isin(b[ib[j[ok]]] * many + c[k[ok]], last[:, 0] * many + last[:, 1])      # not in a chain already
        j, k = j[ok], k[ok]
        if not len(j):
            continue
        A, B, D = a[ia[j]], b[ib[j]], c[k]
        g = p["gravity"] * rm[j]
        acc = 0.25 * (X[D] - 2 * X[B] + X[A])
        acc[:, 1] += 0.75 * g
        vel = X[D] - X[B] + 0.5 * acc
        sg2 = (p["s0"] + p["sr"] * rm[j] + p["sbig"] * np.maximum(rm[j] - p["big"], 0) + p["sv"] * np.hypot(*vel.T)) ** 2
        P = np.zeros((len(j), 3, 3))
        P[:, 0, 0] = P[:, 0, 1] = P[:, 1, 0] = sg2
        P[:, 1, 1], P[:, 2, 2] = 1.6 * sg2, 0.5 + (0.05 * g) ** 2
        S, C = np.concatenate([S, np.stack([X[D], vel, acc], 1)]), np.concatenate([C, P])
        R, M, err = np.r_[R, rm[j]], np.r_[M, np.zeros(len(j), int)], np.r_[err, np.zeros(len(j))]
        last, size = np.concatenate([last, np.stack([B, D], 1)]), np.r_[size, np.full(len(j), 3)]
        H += [list(x) for x in zip(A.tolist(), B.tolist(), D.tolist())]
    return done + [(np.array(h), q) for h, q in zip(H, err) if len(h) >= p["nmin"]]


def _within(P: np.ndarray, Q: np.ndarray, tol: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pairs (j, k), in that order, with point Q[k] closer than tol[j] to P[j]."""
    o = np.argsort(Q[:, 0], kind="stable")
    x, wide = Q[o, 0], tol + 1e-6
    lo, hi = np.searchsorted(x, P[:, 0] - wide), np.searchsorted(x, P[:, 0] + wide, "right")
    n = hi - lo
    j = np.repeat(np.arange(len(P)), n)
    k = o[np.arange(len(j)) - np.repeat(np.cumsum(n) - n, n) + np.repeat(lo, n)]
    e = Q[k] - P[j]
    ok = np.hypot(e[:, 0], e[:, 1]) < tol[j]
    j, k = j[ok], k[ok]
    s = np.lexsort((k, j))
    return j[s], k[s]


def link(d: np.ndarray, hub_uv=None, p: dict = LINK) -> list[np.ndarray]:
    """Arcs in one view. d: rows (frame, u, v, radius); returns index arrays into d. Arcs that move toward the hub's
    picture point are preferred (a stream at one ball every two frames also links backwards)."""
    if not len(d):
        return []
    order = np.argsort(d[:, 0].astype(int), kind="stable")
    f = d[order, 0].astype(int)
    p = p | {"gravity": p["gravity"] * (USUAL_FPS / fps()) ** 2}          # px a frame twice
    X, r = d[order, 1:3].astype(float), d[order, 3].astype(float)
    if (done := native.use("follow_arcs", f, X, r, p)) is None:
        done = _follow_arcs(f, X, r, p)
    free = np.ones(len(f), bool)

    if hub_uv is not None:
        hub_uv = np.reshape(hub_uv, (-1, 2))

    def away(ix) -> bool:
        """Does it not come nearer to its hub?"""
        if hub_uv is None:
            return False
        hub = hub_uv[0] if len(hub_uv) == 1 else hub_uv[np.hypot(*(hub_uv - X[ix].mean(0)).T).argmin()]
        return not np.hypot(*(X[ix[0]] - hub)) > np.hypot(*(X[ix[-1]] - hub))

    fixed = [(0.12 * q, len(ix), 0.5 * (int(f[ix[-1]]) - int(f[ix[0]]) + 1 - len(ix)), away(ix)) for ix, q in done]

    def score(k):
        n = int(np.count_nonzero(free[done[k][0]]))
        e, size, gaps, wrong = fixed[k]
        s = n - e * n / size - gaps
        return s * 0.8 if wrong else s, n

    heap = [(-score(k)[0], k) for k in range(len(done))]
    heapq.heapify(heap)
    out = []
    while heap:
        s, k = heapq.heappop(heap)
        ix = done[k][0]
        s2, n = score(k)
        if n < p["nmin"] or n < p["fresh"] * len(ix) or s2 < 0.5 * p["nmin"]:
            continue
        if -s > s2 + 1e-9:
            heapq.heappush(heap, (-s2, k))
            continue
        out.append(order[ix])
        free[ix] = False
    return out


# ------------------------------------------------------------------------------------------------ 3. flights in 3D
class Sources:
    """Where a ball can come from: the six robots (tracked centre at the launch frame), people and hubs."""

    def __init__(self, xy: np.ndarray, f0: int, seen: np.ndarray | None = None, homeward: bool = True, cut: np.ndarray | None = None,
                 reach: float = REACH):
        """xy: (frames, 6, 2) from frame f0, NaN = unknown. seen: (frames, 6), whether the tracker found the robot in that
        frame; where it only carried the track on, the launch point may lie further off (None: found everywhere).
        homeward: robots outside their own side are expected to throw toward their own wall.
        cut: (frames,), a broadcast stall is no match time (stalls.py): nobody is lost during it.
        reach: m from an alliance view's wall within which a robot may be the source of a ball there."""
        self.xy, self.f0, self.reach = xy, f0, reach
        self.expected = toward_hub if homeward else partial(toward_hub, homeward=False)      # velocity prior
        self.loose = np.full(xy.shape[:2], ROBOT[0])          # m, spread of the launch point across the floor
        self.carried = np.zeros(xy.shape[:2], bool)           # the tracker had lost the robot and only carried its position on
        if seen is not None:
            n = (np.arange(len(seen)) if cut is None else np.cumsum(~cut) - 1)[:, None]
            last = np.maximum.accumulate(np.where(seen, n, -9999), 0)
            following = np.minimum.accumulate(np.where(seen, n, 9999 + len(seen))[::-1], 0)[::-1]
            unseen = np.minimum(n - last, following - n)       # frames to the nearest detection
            self.loose = np.minimum(np.hypot(ROBOT[0], CARRIED * np.maximum(unseen - CARRIED_FREE, 0)), CARRIED_MAX)
            self.carried = unseen > CARRIED_FREE
        self.fixed = np.array([[*HP_XY["HP_red"], PERSON[1]], [*HP_XY["HP_blue"], PERSON[1]],
                               [*GEO.HUB_RED, HUB_OUT[1]], [*GEO.HUB_BLUE, HUB_OUT[1]]])
        self.sd = np.array([[s[0], s[0], s[2]] for s in [ROBOT] * 6 + [PERSON] * 2 + [HUB_OUT] * 2])

    def at(self, f):
        return self.xy[np.clip(np.round(f).astype(int) - self.f0, 0, len(self.xy) - 1)]

    def starts(self, which: np.ndarray, f: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(launch point of source which[i] at frame f[i], its spread (n, 3) in m, chi2 a wider one costs)"""
        p, sd, cost = np.empty((len(which), 3)), self.sd[which], np.zeros(len(which))
        rob = which < HUMAN
        k = np.minimum(np.maximum(np.round(f[rob]).astype(int) - self.f0, 0), len(self.xy) - 1)
        p[rob, :2], p[rob, 2] = self.xy[k, which[rob]], ROBOT[1]
        p[~rob] = self.fixed[which[~rob] - HUMAN]
        w = self.loose[k, which[rob]]
        sd[rob, 0] = sd[rob, 1] = w
        cost[rob] = 4 * np.log(w / ROBOT[0])
        return np.where(np.isfinite(p), p, 1e3), sd, cost

    def near(self, cam: ViewCamera, f: float) -> np.ndarray:
        """Sources a ball in this camera's picture may come from: robots and people within reach of its wall, its hub."""
        if len(cam.ends) == 2:
            return np.arange(10)
        end = cam.ends[0]
        x = self.at(np.array([f]))[0, :, 0]
        d = x if end else GEO.FIELD_LENGTH - x
        rob = np.nonzero(d < self.reach)[0]
        return np.r_[rob, HUMAN + end, OUTFLOW + end] if len(rob) else np.r_[np.arange(3) + 3 * end, HUMAN + end, OUTFLOW + end]

    def own_side(self, k: int, f: float) -> bool:
        x = self.at(np.array([f]))[0, k, 0]
        return bool(x >= OWN_X[0] if k < 3 else x <= OWN_X[1])

    def maybe_home(self, k: int, f: float) -> bool:
        """Outside its own side by a position that was only carried on, and near enough that it may well have stood inside."""
        q = min(max(int(np.round(f)) - self.f0, 0), len(self.xy) - 1)
        if not self.carried[q, k] or self.own_side(k, f):
            return False
        x = self.xy[q, k, 0]
        return bool((OWN_X[0] - x if k < 3 else x - OWN_X[1]) <= HOME_SD * self.loose[q, k])

    def scoring(self, k: int, f: float, A, V) -> bool:
        """Is this launch of robot k one at its own hub? From its own side always, from outside never (the owner's rule). Where the tracker does not
        know which side of the line it stood on, the flight says it: down in the own hub, or not (experiment 109). Not when it starts where a partner
        stands that the tracker does see: a lost robot fits nearly every flight around it, and took the partner's."""
        return self.own_side(k, f) or (self.maybe_home(k, f) and _into_hub(A, V, HUBS[k // 3]) and not self._partner_there(k, f, A))

    def _partner_there(self, k: int, f: float, A) -> bool:
        q = min(max(int(np.round(f)) - self.f0, 0), len(self.xy) - 1)
        return any(j != k and not self.carried[q, j] and self.own_side(j, f) and np.hypot(*(self.xy[q, j] - A[:2])) < PARTNER for j in range(k // 3 * 3, k // 3 * 3 + 3))


def shots_version() -> int:
    """FRC_VIEW_SHOTS: 2 (default), or 3 = robots outside their own side are expected to throw homeward (split layout only):
    a few more shots found and a few more false ones (experiment 94, part 4). The passes do not depend on it
    (FRC_VIEW_PASSES)."""
    v = os.environ.get("FRC_VIEW_SHOTS", "").strip() or "2"
    if v not in ("2", "3"):
        raise ValueError(f"FRC_VIEW_SHOTS={v!r}: use 2 or 3")
    return int(v)


def toward_hub(P: np.ndarray, which: np.ndarray, homeward: bool = True):
    """Velocity prior of a robot on its own side: a flight that reaches its hub in about T_HUB s; of a robot outside it: a
    pass that comes down in front of its own wall, the faster the farther out it stands (homeward=False: nothing). Others:
    nearly none."""
    mean, sd = np.zeros(P.shape), np.full(P.shape, 30.0)
    red = which < 3
    own = (which < HUMAN) & np.where(red, P[:, 0] >= OWN_X[0], P[:, 0] <= OWN_X[1])
    if homeward:
        out = (which < HUMAN) & ~own & (P[:, 0] < 100)                    # (1000 = position unknown)
        far = np.where(red, GEO.FIELD_LENGTH - P[:, 0], P[:, 0])[out]
        mean[out, 0] = np.where(red, 1, -1)[out] * np.clip((far - PASS_TO) / PASS_S, 0, PASS_MAX)
        mean[out, 2], sd[out] = RISE, PASS_SD
    d = HUBS[(which[own] >= 3).astype(int)] - P[own, :2]
    mean[own, :2], mean[own, 2] = d / T_HUB, RISE
    sd[own, :2], sd[own, 2] = (0.45 + 0.22 * np.hypot(d[:, 0], d[:, 1]))[:, None], RISE_SD
    return mean, sd


def like(k: int, V, spread=(0.45, 0.45, 0.55)):
    """Velocity prior: robot k launches as it did in V."""
    def prior(P, which):
        mean, sd = np.zeros(P.shape), np.full(P.shape, 30.0)
        mean[which == k], sd[which == k] = V, spread
        return mean, sd
    prior.like = k, V, spread
    return prior


def _into_hub(A, V, hub) -> bool:
    """Does this flight come down within HUB_NEAR of the hub?"""
    root = V[2] ** 2 + 2 * G * (HUB_Z - A[2])
    if root < 0:
        return False
    t = (V[2] + np.sqrt(root)) / -G
    return bool(np.hypot(*(A[:2] + V[:2] * t - hub)) < HUB_NEAR)


def ray_planes(cam: ViewCamera, uv) -> np.ndarray:
    """Per pixel I - r r^T (r = its ray) as 9 numbers: a point X lies on the ray when this times (X - camera) is 0."""
    ray = cam.rays(uv)
    return (I3 - ray[:, :, None] * ray[:, None]).reshape(-1, 9)


def _solve(S, b, c, src, prior, which, f0, lead):
    """Least-squares flights for hypotheses (source which[i], launch frame f0[i], lead[i] s before the arc's start): the
    arc's sums S (3 blocks), b, c plus the source's launch point and the velocity prior, which only add to diagonals.
    -> (chi2, A and V at the arc's start as (n, 6))"""
    P, spread, cost = src.starts(which, f0)
    mean, sd = prior(P, which)
    W, Wv = 1 / spread ** 2, 1 / sd ** 2
    y, yv, l1 = P.copy(), mean.copy(), lead[:, None]
    y[:, 2] -= 0.5 * G * lead * lead
    yv[:, 2] -= G * lead
    N = np.empty((len(which), 6, 6))
    N[:, :3, :3], N[:, :3, 3:], N[:, 3:, :3], N[:, 3:, 3:] = S[0], S[1], S[1], S[2]
    flat, lw = N.reshape(-1, 36), l1 * W                          # the four blocks' diagonals
    flat[:, 0:15:7] += W + 1e-6
    flat[:, 3:18:7] += lw
    flat[:, 18:33:7] += lw
    flat[:, 21:36:7] += l1 * l1 * W + Wv + 1e-6
    r = np.empty((len(which), 6))
    r[:, :3], r[:, 3:] = b[:3] + W * y, b[3:] + lw * y + Wv * yv
    th = np.linalg.solve(N, r[..., None])[..., 0]
    return c + cost + (W * y * y).sum(1) + (Wv * yv * yv).sum(1) - (r * th).sum(1), th


def fit(arc: np.ndarray, cam: ViewCamera, src: Sources, prior=None, leads=None, only: int | None = None,
        planes: np.ndarray | None = None) -> dict:
    """Best flight per source through an arc (rows frame, u, v, radius), over launch frames arc start - lead.

    X(t) = A + V t + g t^2 / 2 with every pixel's ray as two linear equations, the launch point drawn to the source and
    the velocity to the prior: one 6 x 6 system per (source, launch frame), all from the same sums over the arc. Without
    leads: every third launch frame first, for the pixel weights and to find each source's place, then every frame near
    it for the sources still in question. only: one source, the launch frames given.
    Returns arrays over the ten sources: chi (with the cost of a wrong ball size), f0 (launch frame), A, V, rms."""
    if (got := native.use("fit_arc", arc, cam, src, prior, leads, only, planes)) is not None:
        return got
    prior = prior or src.expected
    t = (arc[:, 0] - arc[0, 0]) / fps()
    r = arc[:, 3]
    Q = ray_planes(cam, arc[:, 1:3]) if planes is None else planes
    noise = 1.2 + 0.06 * r + 0.12 * np.maximum(r - 13, 0)
    rhs = np.tile(cam.C, (len(t), 1))
    rhs[:, 2] -= 0.5 * G * t * t
    Qr = (Q.reshape(-1, 3, 3) @ rhs[:, :, None])[:, :, 0]
    rQr = (rhs * Qr).sum(1)
    gone = 1e6

    def sums(depth):
        w = (cam.f / depth / noise) ** 2
        w1 = w * t
        w2 = w1 * t
        return ((w @ Q).reshape(3, 3), (w1 @ Q).reshape(3, 3), (w2 @ Q).reshape(3, 3)), np.concatenate((w @ Qr, w1 @ Qr)), w @ rQr

    def weigh(chi, th, which, lead):
        """add what no launch does: too slow, too fast, falling at the start"""
        V = th[:, 3:].copy()
        V[:, 2] += G * lead
        speed = np.sqrt((V * V).sum(1))
        up = np.where(which < OUTFLOW, V[:, 2] < 1.2, V[:, 2] > 2.5)
        return np.where((speed < SPEEDS[0]) | (speed > SPEEDS[1]) | up, chi + 1e4, chi)

    if only is None:
        cand = src.near(cam, arc[0, 0])
        every = LEADS if len(cam.ends) == 1 else LEADS_FIELD
        coarse = every[::3] if leads is None else leads
        which, back = np.repeat(cand, len(coarse)), np.tile(coarse, len(cand))
    else:
        which, back = np.full(len(leads), only), np.asarray(leads, float)
    start = arc[0, 0]
    S, b, c = sums(np.full(len(t), min(max(cam.f * BALL_R / _median(r), 1.0), 16.0)))
    chi, th = _solve(S, b, c, src, prior, which, start - back, -back / fps())
    q = th[np.argmin(chi)]
    X = q[:3] + t[:, None] * q[3:]
    X[:, 2] += 0.5 * G * t * t
    X -= cam.C
    S, b, c = sums(np.maximum(np.sqrt((X * X).sum(1)), 0.8))
    if only is None and leads is None:            # near each source's best launch frame, every frame
        chi = weigh(chi, th, which, -back / fps()).reshape(len(cand), -1)
        k = chi.argmin(1)
        low = chi[np.arange(len(cand)), k]
        keep = low < low.min() + 90
        off = np.arange(-2.0, 3.0)
        which = np.repeat(cand[keep], len(off))
        back = np.clip((coarse[k[keep]][:, None] + off).ravel(), every[0], every[-1])
    lead = -back / fps()
    chi, th = _solve(S, b, c, src, prior, which, start - back, lead)
    chi = weigh(chi, th, which, lead)
    out = dict(chi=np.full(10, gone), f0=np.full(10, start), A=np.zeros((10, 3)), V=np.zeros((10, 3)), rms=np.full(10, 99.0))
    N = np.block([[S[0], S[1]], [S[1], S[2]]])
    best = chi.min()
    for z in np.unique(which):
        i = np.nonzero(which == z)[0]
        i = i[chi[i].argmin()]
        q, l0 = th[i], lead[i]
        out["f0"][z] = start - back[i]
        out["A"][z] = q[:3] + q[3:] * l0 + 0.5 * G * l0 * l0 * EZ
        out["V"][z] = q[3:] + G * l0 * EZ
        out["rms"][z] = np.sqrt(max(c - 2 * q @ b + q @ N @ q, 0) / len(t))
        out["chi"][z] = chi[i]
        if only is None and z < HUMAN and (1 - z // 3) in cam.ends and _into_hub(out["A"][z], out["V"][z], HUBS[1 - z // 3]):
            out["chi"][z] += NOT_THEIRS
        elif (only is None and len(cam.ends) == 2 and z < HUMAN and _into_hub(out["A"][z], out["V"][z], HUBS[z // 3])
              and not src.scoring(z, out["f0"][z], out["A"][z], out["V"][z])):
            out["chi"][z] += NOT_THEIRS                      # scores come from the own side only (owner's rule)
        if only is None and chi[i] < best + 35:
            out["chi"][z] += _size_cost(arc, cam, out["A"][z], out["V"][z], out["f0"][z])
    return out


def _size_cost(arc, cam, A, V, f0) -> float:
    q = cam.radius(path(A, V, f0, arc[:, 0]))
    ok = np.isfinite(q) & (q > 1.5)
    if ok.sum() < 3:
        return 0.0
    ratio = np.log(_median(arc[ok, 3] / (q[ok] * found_size(q[ok]))))
    return min((ratio / SIZE_SD) ** 2 * min(1.0, ok.sum() / 8), SIZE_MAX)


# ------------------------------------------------------------------------------------------------ 4. one picture
_DISC = np.array([(x, y) for x in (-0.8, -0.4, 0, 0.4, 0.8) for y in (-0.8, -0.4, 0, 0.4, 0.8) if x * x + y * y < 0.85])


class Picture:
    """One alliance view of the match: its balls, its yellow, and what the counted launches explain of both."""

    def __init__(self, view: int, cam: ViewCamera, d: np.ndarray, masks: np.ndarray, first: int, pane: Pane | None = None,
                 shape: tuple = VB.MASK_SHAPE):
        self.view, self.cam, self.first = view, cam, first
        self.pane = pane or (RIGHT if view else LEFT)
        self.ends = cam.ends                                  # whose shots are counted here (0 red)
        self.d = d[d[:, 1] == view][:, [0, 2, 3, 4]].astype(float)
        if self.pane.seen:
            self.d = self.d[(self.d[:, 0] >= self.pane.seen[0]) & (self.d[:, 0] <= self.pane.seen[1])]
        if self.pane.over is not None and len(self.d):
            self.d = self.d[self.d[:, 3] >= SIZE_LO * smallest(cam, self.d[:, 1:3])]
        self.planes = ray_planes(cam, self.d[:, 1:3]) if len(self.d) else np.zeros((0, 9))
        self.tree = cKDTree(self.d[:, :3] * [1e4, 1, 1]) if len(self.d) else None
        self.last = self.d[-1, 0] if len(self.d) else 0
        self.yellow = Yellow(masks, shape, self.pane.x0, self.pane.cols)
        self.used = np.zeros(len(self.d), bool)
        self.blind = None                                     # (depth, row, column) cells: places where balls are not found

    def _cells(self, uv, q):
        """index of the blind map's cell for balls at uv (finite) with radius q"""
        c = np.nan_to_num(uv, nan=0.0) // BLIND_CELL
        return (np.digitize(q, BLIND_DEPTH), np.clip(c[:, 1], 0, 23).astype(int), np.clip(c[:, 0], 0, 60).astype(int))

    def learn_blind(self, found: list[dict]) -> bool:
        """Where the balls of well-fitted flights are hardly ever found (behind the tower, pale before a lamp), a missing ball
        says nothing against a flight. found: the flights of a first look; each launch teaches once. True when there are
        such places."""
        passed, seen, have = np.zeros((3, 24, 61)), np.zeros((3, 24, 61)), set()
        for r in sorted(found, key=lambda r: -r["n"]):
            if not _strong(r["n"], r["rms"], r["lead"], r["k"], r["A"], r["V"]):
                continue
            f = int(round(r["f0"]))
            if any((r["k"], f + d) in have for d in (-1, 0, 1)):
                continue
            have.add((r["k"], f))
            at = self._cells(r["uv"], r["q"])
            np.add.at(passed, at, 1.0)
            np.add.at(seen, at, r["seen"])
        near = lambda z: np.stack([cv2.boxFilter(d, -1, (3, 3), normalize=False, borderType=cv2.BORDER_CONSTANT) for d in z])      # noqa: E731
        wide, there = near(passed), near(seen)                # the cells around it too: flights of one robot spread a little
        self.blind = ((passed >= BLIND_PASS) & (seen <= BLIND_SEEN * passed)) | (
            (wide >= BLIND_PASS) & (there <= BLIND_WIDE * wide) & (seen <= BLIND_SEEN * passed))
        return bool(self.blind.any())

    def again(self) -> "Picture":
        """The same picture with nothing explained yet."""
        p = copy.copy(self)
        p.used, p.yellow = np.zeros_like(self.used), copy.copy(self.yellow)
        p.yellow.taken = np.zeros_like(self.yellow.taken)
        return p

    def flies(self, A, V, k: int = 0) -> bool:
        """Can this be a robot's launch by its height? Balls on the floor and in robots never rise over Pane.over."""
        return self.pane.over is None or k >= HUMAN or bool(
            LAUNCH_Z[0] < A[2] < LAUNCH_Z[1] and A[2] - max(V[2], 0) ** 2 / (2 * G) >= self.pane.over)

    def fit(self, ix, src, prior=None, leads=None, only=None) -> dict:
        """fit() of the balls ix."""
        return fit(self.d[ix], self.cam, src, prior, leads, only, self.planes[ix])

    def share(self, t, uv, q, free: bool):
        """How much of a ball's disc lies on yellow (free: on yellow no counted launch explains)."""
        if (got := native.use("share", self, t, uv, q, free)) is not None:
            return got
        P = (np.where(np.isnan(uv), -1e3, uv)[:, None] + _DISC * np.asarray(q)[:, None, None]) / 2
        x = np.minimum(np.maximum(P[..., 0].astype(int), 0), self.yellow.shape[2] - 1)
        y = np.minimum(np.maximum(P[..., 1].astype(int), 0), self.yellow.shape[1] - 1)
        k = np.minimum(np.maximum(np.asarray(t).astype(int) - self.first, 0), len(self.yellow) - 1)
        return self.yellow.at(k[:, None], y, x, free).sum(1) / len(_DISC)

    def on_path(self, A, V, f0):
        """(frames the ball should be in the picture, index of the ball found there or -1)"""
        root = V[2] ** 2 + 2 * G * (HUB_Z - A[2])
        dur = (V[2] + np.sqrt(root)) / -G if root > 0 else 2 * max(V[2], 0) / -G
        t = np.arange(np.ceil(f0) + 1, min(np.floor(f0 + min(dur, FLIGHT_MAX) * fps()), self.last) + 1)
        if not len(t) or self.tree is None:
            return t[:0], np.zeros(0, int)
        return self.found_at(A, V, f0, t)

    def found_at(self, A, V, f0, t):
        """on_path for the frames t. BLIND instead of -1 where a ball could not be found."""
        if not len(t) or self.tree is None:
            return t[:0], np.zeros(0, int)
        if (got := native.use("found_at", self, A, V, f0, t)) is not None:
            return got
        uv, q = self.cam.both(path(A, V, f0, t))
        q = np.where(np.isnan(q), 1.0, q)
        ok = self.pane.shows(uv, q)
        t, uv, q = t[ok], uv[ok], q[ok]
        if not len(t):
            return t, np.zeros(0, int)
        at = np.empty((len(t), 3))
        at[:, 0], at[:, 1:] = t * 1e4, uv
        e, j = self.tree.query(at, distance_upper_bound=200)
        j = np.where(np.isfinite(e), j, 0)
        size = self.d[j, 3] / (q * found_size(q))
        near = e < GATE * (1 + GATE_NEAR * np.clip((q - 14) / 12, 0, 1)) * q + GATE_PX
        j = np.where(near & (size > SIZE_LO) & (size < SIZE_HI), j, -1)
        if self.blind is not None:
            j[(j < 0) & self.blind[self._cells(uv, q)]] = BLIND
        return t, j

    def places(self, A, V, f0, t, j):
        """Per frame: pixel, motion, ball radius, and whether the ball is hidden in a lump of yellow (no ball of its own
        there, but its disc is on yellow: no evidence against the flight)."""
        if (got := native.use("places", self, A, V, f0, t, j, True)) is not None:
            return got
        uv, q, hidden = self.hidden(A, V, f0, t, j)
        return uv, self.cam.project(path(A, V, f0, t + 0.5)) - self.cam.project(path(A, V, f0, t - 0.5)), q, hidden

    def hidden(self, A, V, f0, t, j):
        """places() without the motion."""
        if (got := native.use("places", self, A, V, f0, t, j, False)) is not None:
            return got
        uv, q = self.cam.both(path(A, V, f0, t))
        q = np.where(np.isnan(q), 1.0, q)
        lump = (j < 0) & (q >= 5)
        if lump.any():
            lump[lump] = self.share(t[lump], uv[lump], q[lump], False) >= 0.8
        return uv, q, lump

    def explain(self, r: dict) -> None:
        """Mark a counted launch's balls and pixels (each ball stretched along its motion)."""
        self.used[r["det"]] = True
        if native.use("explain", self, r):
            return
        for t, (u, v), (a, b), q in zip(r["t"], r["uv"], r["move"], r["q"]):
            k = int(t) - self.first
            if not 0 <= k < len(self.yellow) or not np.isfinite([u, v, q]).all():
                continue
            if not np.isfinite(a + b):
                a = b = 0.0
            m = 1.12 * q
            x0, x1, y0, y1 = u - 0.42 * a, u + 0.42 * a, v - 0.42 * b, v + 0.42 * b
            c0, r0 = int(max(min(x0, x1) - m, 0) / 2), int(max(min(y0, y1) - m, 0) / 2)
            z = self.yellow.part(k, slice(r0, int((max(y0, y1) + m) / 2) + 2), slice(c0, int((max(x0, x1) + m) / 2) + 2))
            if z.size:
                self.yellow.take(k, r0, c0, _to_segment(z.shape, r0, c0, (x0, y0), (x1, y1)) < m * m)


def _to_segment(shape, r0: int, c0: int, p, q) -> np.ndarray:
    """Squared distance (px) of half-size mask cells [r0:, c0:] to the segment p-q."""
    yy, xx = np.mgrid[r0:r0 + shape[0], c0:c0 + shape[1]] * 2.0 + 1
    dx, dy = q[0] - p[0], q[1] - p[1]
    s = np.clip(((xx - p[0]) * dx + (yy - p[1]) * dy) / (dx * dx + dy * dy + 1e-9), 0, 1)
    return (xx - p[0] - s * dx) ** 2 + (yy - p[1] - s * dy) ** 2


def _strong(n: int, rms: float, lead: float, k: int, A, V) -> bool:
    """A robot's flight that stands by itself: many sightings, a small fit error, no other source near as good, and it comes
    down in the robot's own hub (balls of the far end that cross this picture do not)."""
    return k < HUMAN and n >= TEACH[0] and rms <= TEACH[1] and lead >= TEACH[2] and _into_hub(A, V, HUBS[k // 3])


def judged(t: np.ndarray, j: np.ndarray) -> np.ndarray:
    """Frames that count for or against a flight: up to where the ball first leaves the picture; its return only when it
    was followed there too."""
    gap = np.nonzero(np.diff(t) > 2)[0]
    if not len(gap):
        return np.ones(len(t), bool)
    before = np.arange(len(t)) <= gap[0]
    after = j[~before]
    after = after[after != BLIND]                                 # (nothing to see there: no return to follow)
    return np.ones(len(t), bool) if len(after) and (after >= 0).mean() >= 0.5 or before.sum() < 4 else before


# ------------------------------------------------------------------------------------------------ 4. flights
def _flight(pic: Picture, k, f0, A, V, chi, rms, t, j, part=0, gone=False) -> dict:
    h = j >= 0
    uv, move, q, lump = pic.places(A, V, f0, t, j)
    seen = h | lump
    two = np.sort(chi)[:2]
    # frames that count for or against the flight; a weak one gets no benefit of the doubt
    open_ = (j != BLIND) | lump if _strong(int(h.sum()), rms, two[1] - two[0], k, A, V) else np.ones(len(t), bool)
    first = int(np.argmax(h))
    # a shooter outside the field picture counts from its edge on, one behind something from where balls can be seen
    begin = f0 if pic.pane.over is None else max(f0, t[0] - 1)
    begin += int((~open_[:first]).sum())
    return dict(k=int(k), f0=float(f0), A=A, V=V, lead=float(two[1] - two[0]), rms=float(rms), det=j[h], t=t, j=j,
                n=int(h.sum()), expected=int(open_.sum()), seen=seen, open=open_, cover=float(seen[open_].mean()), uv=uv, move=move,
                q=q, late=float(t[h][0] - begin), missed=int(open_[:first].sum()), part=part, gone=gone,
                r=_median(pic.d[j[h], 3]))


def refine(pic: Picture, src: Sources, ix: np.ndarray, L: dict | None = None) -> dict | None:
    """The flight of an arc (ball indices ix; L = its fit), taking in the balls along its path from the arc outwards."""
    L = L or pic.fit(ix, src)
    k = int(L["chi"].argmin())
    if k >= HUMAN and L["chi"][:HUMAN].min() < L["chi"][k] + 12:
        k = int(L["chi"][:HUMAN].argmin())
    if pic.pane.over is not None and k < HUMAN and L["A"][k][2] + max(L["V"][k][2], 0) ** 2 / 19.62 < 0.6 * pic.pane.over:
        return None
    a = pic.d[ix]
    if L["rms"][k] > SEED_RMS and len(a) > 6:                     # one point of another ball must not spoil the arc
        e = np.hypot(*(pic.cam.project(path(L["A"][k], L["V"][k], L["f0"][k], a[:, 0])) - a[:, 1:3]).T)
        keep = ~(e > max(2.5 * np.nanmedian(e), 4)) if np.isfinite(e).any() else np.ones(len(e), bool)
        if 5 <= keep.sum() < len(a):
            a = a[keep]
            L = pic.fit(ix[keep], src)
            k = int(L["chi"].argmin())
    lo, hi, last = a[0, 0], a[-1, 0], None
    for grow in GROW:
        t, j = pic.on_path(L["A"][k], L["V"][k], L["f0"][k])
        h = (j >= 0) & (t >= lo - grow) & (t <= hi + grow)
        if h.sum() < 5:
            return None
        lo, hi = min(lo, t[h][0]), max(hi, t[h][-1])
        if tuple(j[h]) != last:
            last = tuple(j[h])
            L = pic.fit(j[h], src)
            k = int(L["chi"].argmin())
    A, V, f0 = L["A"][k], L["V"][k], L["f0"][k]
    t, j = pic.on_path(A, V, f0)
    w = judged(t, j)
    t, j = t[w], j[w]
    if (j >= 0).sum() < 5:
        return None
    if not pic.flies(A, V, k):
        return None
    r = _flight(pic, k, f0, A, V, L["chi"], L["rms"][k], t, j, gone=bool(~w.all()))
    return None if r["cover"] < 0.35 or r["rms"] > MAX_RMS + MAX_RMS_R * r["r"] else r


def _verdict(pic, src, A, V, f0, k, cap=None) -> dict | None:
    """The flight of robot k along (A, V, f0), or its first `cap` frames; None when the picture does not support it."""
    if not pic.flies(A, V, k):
        return None
    t, j = pic.on_path(A, V, f0)
    w = judged(t, j) if cap is None else t <= f0 + cap
    t, j = t[w], j[w]
    h = j >= 0
    if h.sum() < MIN_NEW_SHORT:
        return None
    b = pic.d[j[h]]
    r = _median(b[:, 3])
    e = pic.cam.project(path(A, V, f0, b[:, 0])) - b[:, 1:3]
    rms = float(np.sqrt(np.mean((e ** 2).sum(1)))) / (1.2 + 0.06 * r + 0.12 * max(r - 13, 0))
    if not rms <= MAX_RMS + MAX_RMS_R * r:
        return None
    chi = pic.fit(j[h], src)["chi"]
    if chi[k] > chi.min() + 12:
        return None
    return _flight(pic, k, f0, A, V, chi, rms, t, j, part=cap or 0, gone=bool(~w.all()) and cap is None)


def follow(pic: Picture, src: Sources, A, V, f0: float, k: int, free: np.ndarray, prior=None) -> dict | None:
    """A proposed launch of robot k followed from the robot outwards, steered by balls nobody has explained (free)."""
    prior, start, last, part = prior or like(k, V), f0, None, None
    for grow in GROW_FOLLOW:
        t, j = pic.on_path(A, V, f0)
        near = t <= f0 + grow
        h = (j >= 0) & near
        w = judged(t, j) & near
        hidden = pic.hidden(A, V, f0, t, j)[2] & near
        if (h | hidden)[w].sum() < 0.5 * (w & (j != BLIND)).sum():
            break
        h[h] = free[j[h]]
        if h.sum() >= 4 and tuple(j[h]) != last:                  # with fewer, stay on the proposed path
            last = tuple(j[h])
            L = pic.fit(j[h], src, prior, pic.d[j[h][0], 0] - np.arange(start - 3, start + 3.1), only=k)
            A, V, f0 = L["A"][k], L["V"][k], float(L["f0"][k])
        if grow <= 24:
            r = _verdict(pic, src, A, V, f0, k, cap=grow)
            if r is not None and r["cover"] >= PART_COVER and r["missed"] <= 1 and r["n"] >= MIN_NEW:
                part = r
    r = _verdict(pic, src, A, V, f0, k)
    return part if r is None or (part is not None and r["cover"] < WHOLE) else r


def rolls(cam, a: np.ndarray, rms: float = 0.0) -> bool:
    """Does a ball that rolls straight over the floor at constant speed explain these sightings (rows frame, u, v, ...) too? A camera high above the
    field sees hundreds of them a minute, pushed by the robots, in short pieces that a flight can be fitted to (2026utwv, experiment 109). Seen from
    there a real flight runs over the floor much faster, or bends. rms: the error of the flight fitted to them."""
    ray = cam.rays(a[:, 1:3])
    with np.errstate(divide="ignore", invalid="ignore"):
        s = (BALL_R - cam.C[2]) / ray[:, 2]
    if not (np.isfinite(s) & (s > 0)).all():
        return False
    P, t = cam.C[None, :2] + s[:, None] * ray[:, :2], (a[:, 0] - a[:, 0].mean()) / fps()
    v = (t[:, None] * (P - P.mean(0))).sum(0) / max((t * t).sum(), 1e-9)
    if np.hypot(*v) > ROLL[0]:
        return False
    if rms > TUMBLE[0] and np.hypot(*np.ptp(a[:, 1:3], 0)) <= TUMBLE[1] * rms:       # balls that push each other about or tumble in a robot
        return True
    e = cam.project(np.c_[P.mean(0) + t[:, None] * v, np.full(len(t), BALL_R)]) - a[:, 1:3]
    return bool(np.sqrt((e * e).sum(1).mean()) <= max(ROLL[1], ROLL[2] * rms))


def _clutter(a: np.ndarray, low_row: float = LOW_ROW) -> bool:
    """An arc piece no launch leaves behind: specks, balls at rest or in a robot, balls rolling low in the picture."""
    if _median(a[:, 3]) < SPECK:
        return True
    speed = np.hypot(a[-1, 1] - a[0, 1], a[-1, 2] - a[0, 2]) / (a[-1, 0] - a[0, 0])
    return bool(speed < STILL or (speed < ROLLING and a[:, 2].min() > low_row))


def _of_arc(pic: Picture, src: Sources, arc: np.ndarray, every: np.ndarray) -> list[dict]:
    """The flights one arc and its pieces suggest."""
    if pic.pane.over is not None and rolls(pic.cam, pic.d[arc]):
        return []
    whole, out = None, []
    pieces = [arc]
    if len(arc) >= SEED_LEN + SEED_STEP:
        pieces += [arc[s:s + SEED_LEN] for s in range(0, len(arc) - SEED_LEN + 1, SEED_STEP)]
    for ix in pieces:
        if _clutter(pic.d[ix], pic.pane.low_row):
            continue
        if whole is not None and len(ix) < len(arc) and whole["n"] >= 0.8 * len(arc):
            break
        L = pic.fit(ix, src)
        r = refine(pic, src, ix, L)
        if r is None or r["cover"] < WHOLE:
            k = int(L["chi"].argmin())
            if k < HUMAN and pic.d[ix[0], 0] - L["f0"][k] <= 4:
                r = follow(pic, src, L["A"][k], L["V"][k], float(L["f0"][k]), k, every, src.expected) or r
        if len(ix) == len(arc):
            whole = r
        if r is not None:
            out.append(r)
    return out


def _good(r: dict) -> bool:
    """Would this flight count (take()), were its balls nobody else's?"""
    return r["cover"] >= MIN_COVER and r["missed"] <= MAX_MISSED and evidence(
        r["n"], r["expected"], r["rms"], r["cover"], r["late"], r["lead"], r["r"]) >= MIN_EVIDENCE


def _looks(pic: Picture, src: Sources) -> list[dict]:
    """flights() of an alliance view; when they show places where balls are not found, the arcs without a good flight are
    tried again with that knowledge."""
    arcs, every = _arcs(pic)
    got, before = [_of_arc(pic, src, arc, every) for arc in arcs], None
    for _ in range(LOOKS):
        if not pic.learn_blind([r for rs in got for r in rs]) or before is not None and (pic.blind == before).all():
            break
        got, before = [rs if any(map(_good, rs)) else _of_arc(pic, src, arc, every) for arc, rs in zip(arcs, got)], pic.blind
    return _different(got)


def _arcs(pic: Picture) -> tuple[list, np.ndarray]:
    hub = pic.cam.project([[*HUBS[e], HUB_Z] for e in pic.ends])
    return link(pic.d, hub), np.ones(len(pic.d), bool)


def _different(got) -> list[dict]:
    out, have = [], set()
    for r in (r for rs in got for r in rs):
        if (r["k"], tuple(r["det"])) not in have:
            have.add((r["k"], tuple(r["det"])))
            out.append(r)
    return out


def flights(pic: Picture, src: Sources, workers: int = 1) -> list[dict]:
    """Every flight the view's arcs suggest (they overlap: choose sorts that out)."""
    arcs, every = _arcs(pic)
    parts = [arcs[q:q + 200] for q in range(0, len(arcs), 200)] if workers > 1 else [arcs]
    got = fork_map(lambda part: [_of_arc(pic, src, arc, every) for arc in part], parts, workers)
    return _different(rs for part in got for rs in part)


# ------------------------------------------------------------------------------------------------ 5. choosing
def evidence(new, expected, rms, cover, late, lead, r) -> float:
    """Chance that a flight is a real launch, from how much of it was seen (logistic, five simulated matches)."""
    x = (1.0, min(new, 16) / 10, min(expected, 16) / 10, rms - 1.5, cover, min(late, 8) / 5,
         np.log(max(lead, 0.3)) / 3, float(r < 5))
    return float(1 / (1 + np.exp(-np.dot(EVIDENCE, x))))


class Counter:
    """The counted launches of one match, taken best first from both views."""

    def __init__(self, pics: list[Picture], src: Sources, workers: int = 1):
        self.pics, self.src, self.workers, self.rows = pics, src, workers, []

    def _score(self, pic, r):
        free = pic.share(r["t"], r["uv"], r["q"], True) >= FREE
        fresh = np.zeros(len(r["t"]), bool)
        h = r["j"] >= 0
        fresh[h] = ~pic.used[r["j"][h]]
        new = int((r["seen"] & np.where(r["q"] >= 4, free, fresh)).sum())
        return new - 0.7 * (r["open"] & ~r["seen"]).sum() - 0.04 * r["rms"] * new - (r["k"] >= HUMAN), new

    def take(self, cand: list, how: str, least=MIN_NEW, share=NEW_SHARE, floor=1.0, cover=MIN_COVER) -> None:
        """Count the best candidates (view, flight) whose balls nobody has explained yet."""
        heap = [(-self._score(p, r)[0], q) for q, (p, r) in enumerate(cand)]
        heapq.heapify(heap)
        while heap:
            s, q = heapq.heappop(heap)
            pic, r = cand[q]
            s2, new = self._score(pic, r)
            need = min(MIN_NEW_SHORT, least) if r["gone"] or r["expected"] <= 8 else least
            if new < need or new < share * r["seen"].sum() or s2 <= floor:
                continue
            if -s > s2 + 1e-9:
                heapq.heappush(heap, (-s2, q))
                continue
            if r["cover"] < cover or r["missed"] > MAX_MISSED:
                continue
            if pic.pane.over is not None and r["k"] < OUTFLOW and rolls(pic.cam, pic.d[r["det"]], r["rms"]):
                continue
            ev = evidence(new, r["expected"], r["rms"], r["cover"], r["late"], r["lead"], r["r"])
            if ev < MIN_EVIDENCE:
                continue
            pic.explain(r)
            k = r["k"]
            al = k // 3 if k < HUMAN else (k - HUMAN) % 2
            if k < HUMAN:
                target = "own_hub" if self.src.scoring(k, r["f0"], r["A"], r["V"]) else "pass"
            else:
                target = "human_player" if k < OUTFLOW else "hub_exit"
            self.rows.append(dict(f0=r["f0"], i=k if k < HUMAN else -1, al=al, target=target, own=al in pic.ends, how=how,
                                  view=pic.view, evidence=ev, new=new, n=r["n"], flight=r, pic=pic))

    def between(self) -> list:
        """Launches proposed from each robot's own counted ones: at every frame around them, and from an outlet beside."""
        if len(self.pics) == 1:                               # one picture: robot by robot
            got, have = [r for rs in fork_map(lambda k: self._between(self.pics[0], [k]), range(6), self.workers) for r in rs], set()
            return [(self.pics[0], r) for r in got if not (tuple(r["det"]) in have or have.add(tuple(r["det"])))]
        got = fork_map(self._between, self.pics, self.workers)
        return [(p, r) for p, rs in zip(self.pics, got) for r in rs]

    def _between(self, pic, robots=range(6)) -> list:
        out, have = [], set()
        for k in robots:
            own = sorted((x for x in self.rows if x["pic"] is pic and x["i"] == k and x["n"] >= 12), key=lambda x: x["f0"])
            if len(own) < 2:
                continue
            for A, V, f in self._proposals(pic, k, own):
                r = follow(pic, self.src, A, V, f, k, ~pic.used)
                if r is not None and tuple(r["det"]) not in have:
                    have.add(tuple(r["det"]))
                    out.append(r)
        return out

    def _proposals(self, pic, k: int, own: list) -> list:
        """(A, V, launch frame) copies of a robot's launches whose first frames lie on yellow nobody has explained."""
        tf = np.array([x["f0"] for x in own])
        TA, TV = np.array([x["flight"]["A"] for x in own]), np.array([x["flight"]["V"] for x in own])
        f = np.arange(max(tf.min() - BURST, 0), tf.max() + BURST + 1)
        q = np.argsort(abs(tf[None] - f[:, None]), 1, kind="stable")[:, :TEMPLATES]
        F = np.repeat(f, q.shape[1])
        q = q.ravel()
        ok = abs(tf[q] - F) <= NEAR
        F, q = F[ok], q[ok]
        if not len(F):
            return []
        A = TA[q].copy()
        A[:, :2] += self.src.at(F)[:, k] - self.src.at(tf[q])[:, k]
        V = TV[q]
        side = np.c_[-V[:, 1], V[:, 0], np.zeros(len(V))] / np.maximum(np.hypot(V[:, 0], V[:, 1]), 1e-6)[:, None]
        m = len(OUTLETS)
        A = (A[None] + np.array(OUTLETS)[:, None, None] * side[None]).reshape(-1, 3)
        V, F = np.tile(V, (m, 1)), np.tile(F, m)
        dt = np.arange(1.0, 9.0)
        X = A[:, None] + (dt / fps())[None, :, None] * V[:, None] + (0.5 * G * (dt / fps()) ** 2)[None, :, None] * EZ
        uv = pic.cam.project(X.reshape(-1, 3))
        size = np.maximum(np.nan_to_num(pic.cam.radius(X.reshape(-1, 3)), nan=2.0), 2.0)
        w = pic.pane
        inside = np.isfinite(uv[:, 0]) & (uv[:, 0] > w.left) & (uv[:, 0] < w.right) & (uv[:, 1] > w.top) & (uv[:, 1] < w.low)
        free = np.where(inside, pic.share((F[:, None] + dt).ravel(), uv, size, True), np.nan).reshape(len(A), -1)
        ok = np.nonzero(np.isfinite(free).sum(1) >= 3)[0]
        if not len(ok):
            return []
        good = np.nanmean(free[ok], 1)
        keep = np.nanmedian(free[ok], 1) >= FREE_EARLY
        ok, good = ok[keep], good[keep]
        ok = ok[np.lexsort((-good, F[ok]))]                   # per launch frame the best few
        first = np.searchsorted(F[ok], F[ok])
        ok = ok[np.arange(len(ok)) - first < PER_FRAME]
        return [(A[i], V[i], float(F[i])) for i in ok]

    def others(self, field: list[dict]) -> None:
        """Launches the field camera or the other alliance view saw: they must explain free yellow in the shooter's own
        picture; field launches count alone only where that picture could not have shown them."""
        far = [dict(al=x["al"], ks=[x["i"]], A=x["flight"]["A"], V=x["flight"]["V"], f0=x["f0"])
               for x in self.rows if x["i"] >= 0 and not x["own"]]
        cand = []
        for x in field + far:
            for pic in self.pics:
                if x["al"] in pic.ends:
                    for k in x["ks"]:
                        r = follow(pic, self.src, x["A"], x["V"], x["f0"], k, ~pic.used)
                        if r is not None:
                            cand.append((pic, r))
                    break
        self.take(cand, "other camera", OTHER_NEW, OTHER_SHARE, -1.0, OTHER_COVER)
        for al in (0, 1):
            self._field_alone([x for x in field if x["al"] == al], al)

    def _field_alone(self, field: list[dict], al: int) -> None:
        mine = [x for x in self.rows if x["own"] and x["i"] >= 0 and x["al"] == al]
        left = np.ones(len(field), bool)
        if mine and field:
            dt = abs(np.array([x["f0"] for x in field])[:, None] - [x["f0"] for x in mine])
            other = np.array([x["ks"][0] for x in field])[:, None] != [x["i"] for x in mine]
            z = np.where(dt > SAME_DT, 1e5, dt + 0.3 * other)
            a, b = linear_sum_assignment(z)
            left[a[z[a, b] < 1e4]] = False
        pic = next((p for p in self.pics if al in p.ends), None)
        got: list = []
        for x in sorted((x for x, k in zip(field, left) if k and x["sure"] and x["n"] >= 8), key=lambda x: -x["n"]):
            k = x["ks"][0]
            at = self.src.at(np.array([x["f0"]]))[0, k]
            if pic is not None and not np.hypot(*(at - pic.cam.C[:2])) < BESIDE:
                t, j = pic.on_path(x["A"], x["V"], x["f0"])
                if len(t) and judged(t, j).sum() >= 6:
                    continue
            if any(q["i"] == k and abs(q["f0"] - x["f0"]) <= SAME_DT for q in got):
                continue
            target = "own_hub" if self.src.scoring(k, x["f0"], x["A"], x["V"]) else "pass"
            got.append(dict(f0=x["f0"], i=k, al=al, target=target, own=True, how="field camera alone", view=-1,
                            evidence=0.8, new=0, n=x["n"], flight=None, pic=None))
        self.rows += got

    def volley(self) -> dict:
        """{counted launch: chance that it stands for one ball more than counted}.

        Outlets side by side fire two or three balls within two frames; one behind the other they stay one lump, and one
        flight explains it. What tells: the yellow around the flight against one ball's (the view's own scale: most
        flights are single balls), and how often this robot's flights are that large."""
        rel: dict = {}
        for pic in self.pics:
            area = self._areas(pic)
            for al in (0, 1):
                g = {n: a for n, a in area.items() if self.rows[n]["own"] and self.rows[n]["i"] >= 0 and self.rows[n]["al"] == al}
                if g:
                    # flights with hidden places are often pale: they would make every other look large
                    clear = [a for n, a in g.items() if self.rows[n]["flight"]["open"].all()]
                    base = max(float(np.quantile(clear or list(g.values()), 0.35)), 0.6)
                    rel.update({n: float(np.log(np.clip(a / base, 0.4, 4.0))) for n, a in g.items()})
        out = {}
        for i in range(6):
            mine = [n for n, x in enumerate(self.rows) if x["i"] == i and x["own"] and x["target"] == "own_hub"]
            share = (sum(rel.get(n, 0.0) > np.log(1.45) for n in mine) + 0.6) / (len(mine) + 10)
            for n in mine:
                z = rel.get(n, 0.0)
                out[n] = float(1 / (1 + np.exp(-np.dot(VOLLEY, (1.0, z, max(z - np.log(1.3), 0), share)))))
        return out

    def pairs(self) -> dict:
        """{counted launch: balls more it stands for}: per robot as many as the chances add up to, on the likeliest ones."""
        if len(self.pics) == 1 and len(self.pics[0].ends) == 2:
            return self._lumps(self.pics[0])
        chance, out = self.volley(), {}
        for i in range(6):
            n = sorted((k for k in chance if self.rows[k]["i"] == i), key=lambda k: -chance[k])
            out.update(dict.fromkeys(n[:int(round(sum(chance[k] for k in n)))], 1))
        return out

    def _lumps(self, pic: Picture) -> dict:
        """pairs() in the field camera: a lump of balls fired together counts by its yellow, up to three balls."""
        area, out = self._areas(pic), {}
        for al in (0, 1):
            mine = [n for n, x in enumerate(self.rows) if x["al"] == al and x["i"] >= 0 and x["own"] and x["target"] == "own_hub"]
            seen = [area[n] for n in mine if n in area]
            if not seen:
                continue
            base = max(float(np.quantile(seen, 0.35)), 0.6)
            for i in range(3 * al, 3 * al + 3):
                own = [n for n in mine if self.rows[n]["i"] == i]
                more = {n: float(np.clip(LUMP[0] * (area[n] / base - LUMP[1]), 0, LUMP[2])) for n in own if n in area}
                rest = UNSEEN[0] * sum(more.values()) / (len(more) + UNSEEN[1])
                left = int(round(sum(more.values()) + rest * (len(own) - len(more))))
                places = [(more.get(n, rest) - q, -n) for n in own for q in (0, 1) if more.get(n, rest) > q]
                for _, n in sorted(places, reverse=True)[:left]:
                    out[-n] = out.get(-n, 0) + 1
        return out

    def _areas(self, pic: Picture) -> dict:
        """Median yellow area along each counted flight over one ball's area, where no other counted ball is near."""
        mine = [(n, x["flight"]) for n, x in enumerate(self.rows) if x["pic"] is pic]
        if mine and (got := native.use("areas", pic, [r for _, r in mine])) is not None:
            return {n: a for (n, _), a in zip(mine, got.tolist()) if a == a}
        at: dict = {}
        for n, r in mine:
            for a, t in enumerate(r["t"]):
                at.setdefault(int(t), []).append((n, r["uv"][a], r["q"][a]))
        out = {}
        for n, r in mine:
            z = []
            for a, t in enumerate(r["t"]):
                u, q, k = r["uv"][a], r["q"][a], int(t) - pic.first
                if not r["seen"][a] or q < 4 or not np.isfinite(u).all() or not 0 <= k < len(pic.yellow):
                    continue
                w = np.nan_to_num(r["move"][a])
                half, R = 0.45 * np.hypot(*w), 2.3 * q
                if any(m != n and np.hypot(*(o - u)) < R + half + 1.3 * oq for m, o, oq in at[int(t)]):
                    continue
                c = pic.d[r["j"][a], 1:3] if r["j"][a] >= 0 else u
                x0, x1, y0, y1 = (int(v) for v in ((c[0] - R - half) / 2, (c[0] + R + half) / 2 + 1,
                                                   (c[1] - R - half) / 2, (c[1] + R + half) / 2 + 1))
                if x0 < 1 or y0 < 1 or x1 > pic.pane.cols - 2 or y1 > pic.yellow.shape[1] - 1:
                    continue
                e = w / max(np.hypot(*w), 1e-6) * half
                g = pic.yellow.part(k, slice(y0, y1), slice(x0, x1)) > 0
                inside = _to_segment(g.shape, y0, x0, c - e, c + e) < R * R
                s = q * float(found_size(q))
                z.append(4 * (g & inside).sum() / (np.pi * s * s + 3.2 * s * half))
            if len(z) >= 4:
                out[n] = float(np.median(z))
        return out


# ------------------------------------------------------------------------------------------------ human players' throws at the hub
# The field camera finds them (shots.py) where its picture holds their whole arc. Where it ends just above the hubs (the provincials' Technology
# division) it finds none, but an alliance view shows them. Checked at Science, where the field camera knows them (experiment 109, 11 matches): 78 % of
# blue's in autonomous are found; of 20 finds the field camera did not know, looked at blind (a Claude agent), 18 were throws by a person, 1 was not.
# Red's view hardly shows them there.
THROW_LEADS = np.arange(-1.0, 46.0)               # frames before the first ball: a hand past the picture's edge, a ball small at first
THROW_MIN, THROW_LONG, THROW_RMS = 8, 60.0, 3.5   # balls of the arc, px between its ends, fit
THROW_BETTER = (20.0, 40.0)                       # chi2 by which it must fit better than a launch by any robot, in autonomous / later, when robots fire
# from everywhere (18 finds of teleop looked at with 10 as the limit: 5 were robots' launches, with 10 to 31)
THROW_ALONE = (-15, 45)                           # after autonomous: no robot of the alliance launches at its hub from .. to frames after the release.
# With the margin alone 9 of 32 were still launches of a robot that fired from beside the outpost
THROW_UP = (4.4, 5.1, 5.9)                        # m/s: typical throws leave the hand so fast upward (1,889 of six events: 10, 50 and 90 %)
FIELD_ENOUGH, VIEW_ENOUGH = 12.0, 15.0            # frames of the longest unbroken piece of a typical throw in the picture. Ontario 2026: the field camera
# shows 16 to 32, but 6 of blue's at Technology and North Bay and 9 of red's at Technology; blue's view 20 to 32, red's 5 to 10, Georgian's 28


def throw_shown(cam, pane: Pane, al: int) -> float:
    """Frames (at 30 a second, as FIELD_ENOUGH and VIEW_ENOUGH) of the longest unbroken piece of a typical throw of this alliance's human player in the
    picture: in smaller pieces no arc is found."""
    A = np.array([*HP_XY[("HP_red", "HP_blue")[al]], PERSON[1]])
    out = []
    for up in THROW_UP:
        s = (up + np.sqrt(up * up - 2 * G * (A[2] - HUB_Z))) / -G
        V = np.array([*(HUBS[al] - A[:2]) / s, up])
        uv, q = cam.both(path(A, V, 0.0, np.arange(s * fps())))
        best = run = 0
        for ok in pane.shows(uv, np.nan_to_num(q)):
            run = run + 1 if ok else 0
            best = max(best, run)
        out.append(best)
    return float(np.mean(out)) * USUAL_FPS / fps()


def throws_from(field: float, view: float | None) -> str:
    """Which camera's throws count for an alliance, from throw_shown() of both: never both added. The field camera, unless it cannot show them and
    the alliance view can."""
    return "alliance_view" if view is not None and field < FIELD_ENOUGH and view >= VIEW_ENOUGH else "field_camera"


def human_throws(pic: Picture, src: Sources, teleop: float = np.inf) -> list[dict]:
    """Arcs of an alliance view that fit a throw from the human player's place into the own hub, and better than a launch by any robot. teleop: its
    first frame."""
    al = pic.ends[0]
    k, out = HUMAN + al, []
    for ix in _arcs(pic)[0] if len(pic.d) else []:
        a = pic.d[ix]
        if len(a) < THROW_MIN or np.hypot(*(a[-1, 1:3] - a[0, 1:3])) < THROW_LONG:
            continue
        H = fit(a, pic.cam, src, only=k, leads=THROW_LEADS, planes=pic.planes[ix])
        if H["rms"][k] > THROW_RMS or not _into_hub(H["A"][k], H["V"][k], HUBS[al]):
            continue
        better = float(pic.fit(ix, src)["chi"][:HUMAN].min() - H["chi"][k])
        if better >= THROW_BETTER[int(H["f0"][k] >= teleop)]:
            out.append(dict(launch_frame=int(round(H["f0"][k])), alliance=("red", "blue")[al], points=len(a), first=int(a[0, 0]), last=int(a[-1, 0]),
                            rms=round(float(H["rms"][k]), 2), better_by=round(min(better, 999.0), 1)))
    return _one_throw(out)


def _one_throw(rows: list[dict]) -> list[dict]:
    """Two arcs with the same release and no time in common are one throw that broke in two."""
    out: list[dict] = []
    for r in sorted(rows, key=lambda r: (r["alliance"], r["launch_frame"], -r["points"])):
        old = next((o for o in out if o["alliance"] == r["alliance"] and abs(o["launch_frame"] - r["launch_frame"]) <= 3
                    and (o["last"] < r["first"] or r["last"] < o["first"])), None)
        if old is None:
            out.append(dict(r))
        else:
            old.update(points=old["points"] + r["points"], first=min(old["first"], r["first"]), last=max(old["last"], r["last"]))
    return out


SAME_BALL, SAME_THROW = 15.0, 4                   # px between two paths at one frame; frames (at 30 a second) between two releases


def same_flights(rows: list[dict], old: pd.DataFrame, place) -> list[int | None]:
    """For each throw by people of launches.csv the counted flight (number in rows) of the same ball, or None: at the first or last frame of the throw the two
    paths lie within SAME_BALL, or a throw by the same alliance's people was released at most SAME_THROW frames before or after: the nearest first, each such throw
    once, and only what is left over may share one. A throw by people goes before other flights. place: (u, v) of launches.csv -> the counted picture's."""
    T = [(n, x, np.asarray(x["flight"]["t"]).astype(int), np.asarray(x["flight"]["uv"], float)) for n, x in enumerate(rows) if x.get("flight") is not None]
    near, out, late = SAME_THROW * fps() / USUAL_FPS, [], []
    for k, o in enumerate(old.itertuples()):
        al, hit = int(o.best_slot == "HP_blue"), None
        ends = [(int(o.first_frame), *place(o.u0, o.v0)), (int(o.end_frame), *place(o.u1, o.v1))]
        for n, x, t, uv in T:
            for f, u, v in ends:
                i = np.flatnonzero(t == f)
                if len(i) and np.hypot(*(uv[i[0]] - [u, v])) < SAME_BALL and (hit is None or x["target"] == "human_player"):
                    hit = n
        if hit is None:
            late += [(d, k, n) for n, x, _, _ in T if x["target"] == "human_player" and x["al"] == al and (d := abs(x["f0"] - o.launch_frame)) <= near]
        out.append(hit)
    for taken in (set(out), None):
        for _, k, n in sorted(late):
            if out[k] is None and (taken is None or n not in taken):
                out[k] = n
                if taken is not None:
                    taken.add(n)
    return out


def throws_joined(rep: dict) -> bool | None:
    """Was this count (REPORT_FILE) made with the throws of both counters? None for a count from alliance cameras, which the switch leaves alone."""
    return any(x.get("counts") == BOTH for x in (rep.get("throws") or {}).values()) if rep.get("source") == SOURCE_FIELD else None


def both_counters(d: pd.DataFrame, c: "Counter", ev: pd.DataFrame, start: int, end: int, place) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(ev with the throws by people that only launches.csv has, every throw by people and who saw it). The field camera's older search finds more of the throws
    that begin past the picture's edge; this counter gives some of its balls to robots. by: both, older, newer, or "another flight" = a throw of launches.csv
    whose ball this counter gave to a robot or to a hub's outflow: not a throw. The robots' rows of ev stay as they are."""
    old = d[(d.target == "own_hub") & (d.unassigned_reason == "human_player") & (d.launch_frame >= start) & (d.launch_frame < end)]
    hits = same_flights(c.rows, old, place)
    met = {n for n in hits if n is not None}
    rows = [dict(launch_frame=int(o.launch_frame), alliance=("red", "blue")[int(o.best_slot == "HP_blue")], points=int(o.n_points), first=int(o.first_frame), last=int(o.end_frame),
                 by="older" if n is None else "both" if c.rows[n]["target"] == "human_player" else "another flight") for o, n in zip(old.itertuples(), hits)]
    left = [(int(round(x["f0"])), ("red", "blue")[x["al"]]) for n, x in enumerate(c.rows) if x["target"] == "human_player" and n in met]
    for e in ev[ev.target == "human_player"].itertuples():
        if (int(e.launch_frame), e.alliance) in left:
            left.remove((int(e.launch_frame), e.alliance))
        else:
            rows.append(dict(launch_frame=int(e.launch_frame), alliance=e.alliance, points=int(e.points), first=int(e.launch_frame), last=int(e.launch_frame), by="newer"))
    more = [dict(launch_frame=r["launch_frame"], t=round(r["launch_frame"] / fps(), 3), slot="", team="", alliance=r["alliance"], target="human_player", evidence=0.0, seen_by="older counter",
                 points=r["points"], maybe_two=0) for r in rows if r["by"] == "older"]
    if more:
        ev = pd.concat([ev, pd.DataFrame(more)], ignore_index=True).sort_values(["launch_frame", "slot"], kind="stable", ignore_index=True)
    return ev, pd.DataFrame(rows, columns=["launch_frame", "alliance", "points", "first", "last", "by"]).sort_values(["launch_frame", "alliance"], kind="stable", ignore_index=True)


def _both(match_id: str, od, m: "Scene", c: "Counter", ev: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    from ...layout import FieldMap, match_spec

    spec = match_spec(match_id)
    field, top = FieldMap(spec), VB.field_area(spec, match_id).rows[0]

    def place(u, v):
        u, v = field.to_frame(u, v)
        return u, v - top

    return both_counters(pd.read_csv(od / "launches.csv"), c, ev, m.start, m.end, place)


# ------------------------------------------------------------------------------------------------ in and out
def field_launches(d: pd.DataFrame) -> list[dict]:
    """launches.csv as proposals: every flight fitted by the field camera, named or not (people and hub outflow left out)."""
    out = []
    for x in d.itertuples():
        if not np.isfinite([x.launch_x, x.vx, x.vz]).all():
            continue
        if x.unassigned_reason in ("human_player", "hub_exit", "robots_disabled"):
            continue
        sure = isinstance(x.slot, str)
        names = [x.slot] if sure else [c for c in str(x.candidates).split(";") if c in SLOTS] or [x.best_slot]
        ks = [SLOTS.index(c) for c in names if c in SLOTS]
        for al in (0, 1):
            q = [k for k in ks if k // 3 == al]
            if q:
                out.append(dict(al=al, ks=q, sure=sure, n=int(x.n_points), f0=float(x.launch_frame),
                                A=np.array([x.launch_x, x.launch_y, x.launch_z]), V=np.array([x.vx, x.vy, x.vz])))
    return out


def count(pics: list[Picture], src: Sources, field: list[dict], workers: int = 1, counter: type = Counter) -> Counter:
    """The whole method on prepared inputs. counter: the kind of Counter (view_passes keeps what this one refuses)."""
    c = counter(pics, src, workers)
    if len(pics) == 1 and len(pics[0].ends) == 2:             # the field camera
        got = [flights(pics[0], src, workers) if len(pics[0].d) else []]
    else:
        looked = fork_map(lambda p: (_looks(p, src), p.blind) if len(p.d) else ([], None), pics, workers)
        got = [r for r, _ in looked]
        for p, (_, blind) in zip(pics, looked):               # learned in another process
            p.blind = blind
    c.take([(p, r) for p, rs in zip(pics, got) for r in rs], "arc")
    for _ in range(ROUNDS):
        c.take(c.between(), "between")
    c.others(field)
    return c


def span(shots: int, doubts: float, pairs: int, field: bool = False) -> tuple[int, int]:
    """Low and high of a robot's launch count: shots = flights, doubts = their summed 1 - evidence, pairs = maybe two."""
    high = HIGH_FIELD if field else HIGH                          # field: counted in the field camera (Houston, California)
    return (int(max(0, np.floor(shots - LOW[0] - LOW[1] * shots - doubts))),
            int(np.ceil(shots + high[0] + high[1] * shots + pairs)))


def tables(c: Counter, start: int, end: int, teams: dict, stalls=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(flights, robots). Match time only: launch frames start..end - 1, none in a broadcast stall (stalls.FrameMap): its replayed part would count twice."""
    two = c.pairs()
    rows = []
    for n, x in enumerate(c.rows):
        f = int(round(x["f0"]))
        if not start <= f < end or x["target"] == "hub_exit" or not (x["own"] or x["i"] < 0) or (stalls is not None and stalls.dropped(f)):
            continue
        if x["target"] == "pass" and x["evidence"] < PASS_EVIDENCE:
            continue
        s = SLOTS[x["i"]] if x["i"] >= 0 else ""
        rows.append(dict(launch_frame=f, t=round(f / fps(), 3), slot=s, team=teams.get(s, ""),
                         alliance=("red", "blue")[x["al"]], target=x["target"], evidence=round(x["evidence"], 3),
                         seen_by=x["how"], points=x["n"], maybe_two=two.get(n, 0)))
    ev = pd.DataFrame(rows, columns=["launch_frame", "t", "slot", "team", "alliance", "target", "evidence", "seen_by",
                                     "points", "maybe_two"]).sort_values(["launch_frame", "slot"], ignore_index=True)
    out = []
    cams = {e for p in c.pics for e in p.ends}
    for k, s in enumerate(SLOTS):
        e = ev[(ev.slot == s) & (ev.target == "own_hub")]
        two_ = int(e.maybe_two.sum())
        lo, hi = span(len(e), float((1 - e.evidence).sum()), two_, any(len(p.ends) == 2 for p in c.pics))
        out.append(dict(slot=s, team=teams.get(s, ""), alliance=("red", "blue")[k // 3], launches=len(e) + two_, low=lo,
                        high=hi, flights=len(e), maybe_pairs=two_,
                        from_alliance_view=int((e.seen_by != "field camera alone").sum()),
                        from_field_camera=int((e.seen_by == "field camera alone").sum()),
                        passes=int(((ev.slot == s) & (ev.target == "pass")).sum()), view_fitted=int(k // 3 in cams)))
    return ev, pd.DataFrame(out)


def _end_views(match_id: str, start: int, end: int, n: int, field_too: bool = False) -> tuple[list[Picture], int]:
    """(pictures, balls) of the split layout: the two alliance views with a camera fit. field_too: search the field picture
    in the same pass (view_passes). A view the tracker left out because its camera was knocked round (offseason.refused_views) is left out here too."""
    from ...offseason import refused_views
    from ...views import load_cameras

    doc, out = load_cameras(match_id), refused_views(match_id)
    fits = {} if doc is None or doc.get("layout") != "split" else doc["cameras"]
    cams = [(v, ViewCamera(fits[n_])) for v, n_ in enumerate(("red", "blue")) if n_ not in out and fits.get(n_, {}).get("ok")]
    if not cams:
        return [], 0
    d, masks = VB.search(match_id, start, end, n, field_too=field_too)              # (the same search as in find_balls)
    return [Picture(v, cam, d, masks, start) for v, cam in cams], len(d)


def field_pane(spec=None, match_id: str | None = None) -> Pane:
    """The one field camera of a layout with all rows that show it (view_balls.field_area). spec None: Houston's and California's."""
    area = VB.field_area(spec, match_id)
    h = area.rows[1] - area.rows[0]
    return Pane(cols=960, right=1917, bottom=h - 2, low=h - 5, hidden=area.blank, low_row=np.inf, over=OVER)


def field_camera(match_id: str) -> FieldViewCamera:
    """The match's field camera in the rows of the searched area. The calibration is in the field window's rows (layout.normalise)."""
    from ...field import load_calibration
    from ...layout import FieldMap, match_spec

    spec = match_spec(match_id)
    field = FieldMap(spec)
    cam = load_calibration(match_id).camera
    if spec.field_tall:
        # Both the native and Python searches use these intrinsics for rays and ball radii.
        cx, cy = field.to_frame(cam.cx, cam.cy)
        cam = replace(cam, cx=cx, cy=cy, fx=cam.fx / field.scale, fy=cam.fy / field.scale)
        return FieldViewCamera(cam, -VB.field_area(spec).rows[0])
    return FieldViewCamera(cam, field.first - VB.field_area(spec).rows[0])


def _field_view(match_id: str, start: int, end: int, n: int) -> tuple[list[Picture], int]:
    """(picture, balls) of a layout whose field camera sees whole flights with large balls."""
    from ...layout import match_spec

    spec = match_spec(match_id)
    area = VB.field_area(spec, match_id)
    d, masks = VB.search(match_id, start, end, n, area, raw=True)
    return [Picture(0, field_camera(match_id), d, masks, start, field_pane(spec, match_id), area.mask)], len(d)


@dataclass
class Scene:
    """What a match is counted from: its pictures, tracks and the field camera's own launches."""
    start: int
    end: int                                     # match frames start..end-1
    n: int                                       # processes
    field: bool                                  # counted in the field camera instead of the alliance views
    pics: list
    balls: int
    xy: np.ndarray
    f0: int
    seen: np.ndarray
    teams: dict
    seen_before: list
    stalls: "object" = None                      # stalls.FrameMap: frames that are no match time, or show a frozen picture

    def sources(self, homeward: bool, reach: float = REACH) -> Sources:
        cut = None if self.stalls is None or not self.stalls.cuts else self.stalls.in_cut(np.arange(self.f0, self.f0 + len(self.xy)))
        return Sources(self.xy, self.f0, self.seen, homeward, cut, reach)


def _match_frames(match_id: str) -> tuple[int, int]:
    from ...config import out_dir

    ev = json.loads((out_dir(match_id) / "overlay_summary.json").read_text())["events"]
    return int(ev["match_start"]), int(ev["match_end"])


def find_balls(match_id: str) -> None:
    """The counter's search of the video, ahead of time: it needs the score bar's events and the layout, no tracks. With
    FRC_KEEP_SIGHTINGS=1 the counter later finds its results; without it the work is lost, so nothing is done. In a layout the counter does not
    count in yet its one camera is searched all the same: a later counter then needs no video (docs/vast-rematch.md)."""
    from ...layout import match_spec
    from .shots_detect import keep_enabled

    if not keep_enabled():
        return
    (start, end), spec = _match_frames(match_id), match_spec(match_id)
    if _field_only(match_id, spec):
        VB.search(match_id, start, end, workers(), VB.field_area(spec, match_id), raw=True)
    else:
        VB.search(match_id, start, end, workers())


def sightings(match_id: str) -> VB.Sightings:
    """find_balls() for frames that somebody else reads."""
    from ...layout import match_spec

    (start, end), spec = _match_frames(match_id), match_spec(match_id)
    if _field_only(match_id, spec):
        return VB.Sightings(match_id, start, end, VB.field_area(spec, match_id), raw=True)
    return VB.Sightings(match_id, start, end)


def balls_kept(match_id: str) -> bool:
    """Has find_balls() nothing left to do?"""
    from ...layout import match_spec

    (start, end), spec = _match_frames(match_id), match_spec(match_id)
    if _field_only(match_id, spec):
        return VB._open_kept(match_id, start, end, VB.field_area(spec, match_id)) is not None
    return all(VB._open_kept(match_id, start, end, a) is not None for a in ((VB.SPLIT, VB.FIELD) if VB.field_wanted() else (VB.SPLIT,)))


def _field_only(match_id: str, spec) -> bool:
    """A layout without the split layout's alliance views: its one field camera is searched. Side views placed by broadcast.side_place are low and cut as
    Houston's: for the names, not for the counter."""
    from ...views import match_views

    return one_camera(spec) or bool(spec.side_place) or match_views(match_id) is None


# Other screens with one field camera that are counted, each after a test of its own against the score bar (docs/pipeline.md): bar, first row of the
# field window, fewest rows of the frame the field's picture had in the test. A lower picture cuts off more of the flights: it needs its own test.
# The first row, large_full_top from 256, FAILED the blind test of 2 Jan 2027 (19 of 24 alliances with plausible attempts, 22 wanted) and stays by decision, not by the
# test: on the same matches the older counter has 5 of 24. The others passed theirs.
COUNTED_SCREENS = (("large_full_top", 256, 415), ("small_top", 160, 455),
                   ("large_full_top", 400, 540), ("large_full_top", 420, 540), ("large_full_top", 440, 460), ("large_full_top", 500, 415))
# ... and of these bars only where the field's picture begins at the window's first row: with the small bar, pictures that begin 50 or 65 rows lower were counted worse (docs/pipeline.md, second round)
FROM_FIRST_ROW = ("small_top",)
# ... and screens with alliance views below the field picture that are counted in the field picture all the same: the views of 2026cc end 1 m above the hub, and the
# counter found 22 to 62 % of the bar's fuel in them (six alliances)
COUNTED_ABOVE_VIEWS = ("chezy",)


def one_camera(spec) -> bool:
    """A layout counted in its field camera (Houston, California, a tall field or a tested screen)."""
    from ...layout import FIELD_ROWS, is_cmp2026

    if spec.field_tall is not None or is_cmp2026(spec) or spec.bar in COUNTED_ABOVE_VIEWS:
        return True
    a, b = spec.field_rows or (spec.field_y0, spec.field_y0 + FIELD_ROWS)
    if spec.bar in FROM_FIRST_ROW and a != spec.field_y0:
        return False
    return not spec.end_views and any(spec.bar == bar and spec.field_y0 == y0 and b - a >= rows for bar, y0, rows in COUNTED_SCREENS)


# Screens where people's throws are taken from both counters: the one the rule was tested on (docs/pipeline.md, "People's throws of both counters")
BOTH_SCREENS = COUNTED_SCREENS[:1]


def both_wanted(match_id: str) -> bool:
    """People's throws of both counters for this match, should it be counted in the field camera? FRC_THROWS_BOTH decides where it is set (1 = every screen, 0 = none), else the screen."""
    from ...layout import FIELD_ROWS, is_cmp2026, match_spec

    if os.environ.get(BOTH_ENV, "").strip():
        return enabled(BOTH_ENV)
    spec = match_spec(match_id)
    a, b = spec.field_rows or (spec.field_y0, spec.field_y0 + FIELD_ROWS)
    return spec.field_tall is None and not spec.end_views and not is_cmp2026(spec) and any((spec.bar, spec.field_y0) == (bar, y0) and b - a >= rows for bar, y0, rows in BOTH_SCREENS)


def leave_out_unseen(xy: np.ndarray, seen: np.ndarray, a: int, b: int) -> list[str]:
    """Takes the place of every robot away that the tracker found for less than NEVER_SEEN seconds of the match (frames a..b-1). Its path is a guess all
    match, and a guessed place fits nearly every flight around it: it took its partners' and even the other alliance's launches."""
    gone = np.isfinite(xy[..., 0]).any(0) & (seen[max(a, 0):b].sum(0) < NEVER_SEEN * fps())
    xy[:, gone], seen[:, gone] = np.nan, False
    return [s for s, g in zip(SLOTS, gone) if g]


def scene(match_id: str, passes: bool = False) -> Scene | None:
    """None for a match without a picture to count in. passes: the field picture is searched too (view_passes)."""
    from ...config import out_dir
    from ...layout import match_spec
    from ...stalls import frame_map
    from ...track import load_tracks

    od = out_dir(match_id)
    start, end = _match_frames(match_id)
    n = workers()
    field = one_camera(match_spec(match_id))
    if field and not (od / "calibration.json").exists():
        print(f"{match_id}: no field calibration: launches not counted", flush=True)
        return None
    pics, balls = _field_view(match_id, start, end, n) if field else _end_views(match_id, start, end, n, passes)
    if not pics:
        print(f"{match_id}: no fitted alliance view of the split layout: launches not counted", flush=True)
        return None
    tr = load_tracks(match_id)
    f0, f1 = int(tr.frame.min()), int(tr.frame.max())
    xy, seen = np.full((f1 - f0 + 1, 6, 2), np.nan), np.zeros((f1 - f0 + 1, 6), bool)
    teams = {}
    for k, s in enumerate(SLOTS):
        q = tr[tr.slot == s]
        xy[q.frame.to_numpy(int) - f0, k] = q[["x_m", "y_m"]].to_numpy(float)
        seen[q.frame.to_numpy(int) - f0, k] = (q.status == "detected").to_numpy()
        if len(q) and pd.notna(q.team.iloc[0]):
            teams[s] = int(q.team.iloc[0])
    leave_out_unseen(xy, seen, start - f0, end - f0)
    return Scene(start, end, n, field, pics, balls, xy, f0, seen, teams, field_launches(pd.read_csv(od / "launches.csv")), frame_map(match_id))


def keep_sightings(match_id: str) -> None:
    """For a match that was not counted: its sightings for a later counter (FRC_KEEP_SIGHTINGS=1). A failure is only said."""
    from ...config import video_path

    try:
        if video_path(match_id).exists():
            find_balls(match_id)
    except Exception as e:  # noqa: BLE001
        print(f"  sightings for a later count: not kept ({type(e).__name__}: {e})", flush=True)


def alone(throws: list[dict], launches: pd.DataFrame, teleop: float) -> list[dict]:
    """The throws of autonomous, and later ones with no launch of that alliance's robots at its hub around them. launches: the counter's."""
    q = launches[launches.target == "own_hub"]
    at = {al: np.sort(q.launch_frame[q.alliance == al].to_numpy(float)) for al in ("red", "blue")}
    near = lambda r: np.diff(np.searchsorted(at[r["alliance"]], [r["launch_frame"] + THROW_ALONE[0], r["launch_frame"] + THROW_ALONE[1]]))[0]      # noqa: E731
    return [r for r in throws if r["launch_frame"] < teleop or not near(r)]


STILL_BALLS, STILL_WINDOW, STILL_SHARE = 3.0, 10, 0.6     # sightings a frame over a second (30 to 60 are usual), s, share of the seconds in it
STILL_MOST = 0.8         # of the match: more, and the whole alliance is split without its view as before (fuel_views.too_few)


def still(frames: np.ndarray, first: int, end: int) -> list[list[int]]:
    """Stretches [a, b) of video frames in which an alliance camera's picture stood still while the match ran: over seconds no ball moves in it, except where
    the picture is renewed now and then (2026chcmp_qm5: the first 43 s). frames: those of its sightings. The pause after
    autonomous, about 3 s without anything moving, is none; nor is a picture that stands still nearly all the match (STILL_MOST: qm1 to qm4)."""
    rate = fps()
    n = int(np.ceil((end - first) / rate))
    sec = np.bincount(((np.asarray(frames, int) - first) / rate).astype(int), minlength=n)[:n] / rate < STILL_BALLS
    if len(sec) < STILL_WINDOW:
        return []
    many = np.convolve(sec, np.ones(STILL_WINDOW), "valid") >= STILL_SHARE * STILL_WINDOW
    out = np.zeros(len(sec), bool)
    for i in np.flatnonzero(many):
        q = i + np.flatnonzero(sec[i:i + STILL_WINDOW])
        out[q[0]:q[-1] + 1] = True
    if out.mean() > STILL_MOST:
        return []
    e = np.flatnonzero(np.diff(np.r_[False, out, False].astype(int)))
    return [[int(first + a * rate), int(min(first + b * rate, end))] for a, b in zip(e[::2], e[1::2])]


def field_throws(pic: Picture) -> dict:
    """The report's throws of a match counted in its field camera: no other camera could show them."""
    return {a: dict(field_shows=round(throw_shown(pic.cam, pic.pane, al), 1), view_shows=None, found=0, counts="field_camera") for al, a in enumerate(("red", "blue"))}


def _write_throws(od, match_id: str, m: Scene, launches: pd.DataFrame) -> dict:
    """THROWS_FILE, and for the report how many frames of a typical throw each camera shows and whose throws count."""
    from ...field import load_calibration

    teleop = json.loads((od / "overlay_summary.json").read_text())["events"].get("teleop_start") or np.inf
    src, rows, out = m.sources(homeward=False), [], {}
    window = Pane(left=3, right=1917, bottom=538, low=535)
    field = FieldViewCamera(load_calibration(match_id).camera) if (od / "calibration.json").exists() else None
    for al in (0, 1):
        pic = next((p for p in m.pics if p.ends[0] == al), None)
        f, v = 99.0 if field is None else throw_shown(field, window, al), None if pic is None else throw_shown(pic.cam, pic.pane, al)
        got = alone(human_throws(pic, src, teleop), launches, teleop) if pic is not None and v >= VIEW_ENOUGH else []
        got = [t for t in got if m.stalls is None or not m.stalls.dropped(int(round(t["launch_frame"])))]
        rows += got
        out[("red", "blue")[al]] = dict(field_shows=round(f, 1), view_shows=None if v is None else round(v, 1), found=len(got), counts=throws_from(f, v))
    pd.DataFrame(rows, columns=["launch_frame", "alliance", "points", "first", "last", "rms", "better_by"]).to_csv(od / THROWS_FILE, index=False)
    return out


@TM.part("scoring counter: cameras and tracks")
def run(match_id: str) -> dict | None:
    """Count and write the three files; None (and nothing written) for a match without a picture to count in."""
    from . import view_passes as PS
    from ...config import out_dir

    od, t0 = out_dir(match_id), time.time()
    cfg.use_match(match_id)
    passes = PS.enabled() and PS.possible(match_id)
    m = scene(match_id, passes)
    if m is None:
        keep_sightings(match_id)
        return None
    t1 = time.time()
    version = 2 if m.field else shots_version()
    TM.mark("scoring counter: following the flights")
    c = count(m.pics, m.sources(homeward=version == 3), m.seen_before, m.n)
    TM.mark("scoring counter: tables")
    flights_, robots = tables(c, m.start, m.end, m.teams, m.stalls)
    if passes:
        flights_, robots = PS.add(match_id, m, flights_, robots)
    both = None
    if m.field and both_wanted(match_id):
        flights_, both = _both(match_id, od, m, c, flights_)
    flights_.to_csv(od / EVENTS_FILE, index=False)
    robots.to_csv(od / ROBOTS_FILE, index=False)
    views = {"both": "field camera"} if m.field else {("red", "blue")[p.ends[0]]: ("left", "right")[p.view] for p in m.pics}
    rep = {"method": METHOD_FIELD if m.field else METHOD[version], "source": SOURCE_FIELD if m.field else SOURCE,
           "frames": [m.start, m.end - 1], "balls": int(m.balls), "views": views,
           "launches": {s: int(n) for s, n in zip(robots.slot, robots.launches)},
           "human_throws": {a: int(((flights_.target == "human_player") & (flights_.alliance == a)).sum()) for a in ("red", "blue")},
           "seconds": {"balls": round(t1 - t0, 1), "flights": round(time.time() - t1, 1)},
           "note": "Launches at the own hub, misses included. A count with a range, not a score; nothing else reads it."}
    (od / THROWS_FILE).unlink(missing_ok=True)
    TM.mark("scoring counter: people's throws")
    rep["throws"] = field_throws(m.pics[0]) if m.field else _write_throws(od, match_id, m, flights_)
    if both is not None:
        both.to_csv(od / THROWS_FILE, index=False)
        for al, r in rep["throws"].items():
            r.update(found=int(((both.alliance == al) & (both.by != "another flight")).sum()), counts=BOTH)
    if not m.field and (s := {("red", "blue")[p.ends[0]]: q for p in m.pics if (q := still(p.d[:, 0], m.start, m.end))}):
        rep["still"] = s          # its robots' launches there come from the field camera (fuel_views.read)
    if passes:
        rep["passes"] = PS.report(robots)
    (od / REPORT_FILE).write_text(json.dumps(rep, indent=1))
    print(f"{match_id}: launches {rep['launches']} in {rep['seconds']}", flush=True)
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match", required=True, help="one match or several, separated by commas")
    for m in ap.parse_args().match.split(","):
        run(m)


if __name__ == "__main__":
    main()
