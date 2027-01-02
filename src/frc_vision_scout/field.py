"""Field calibration for the broadcast wide-angle field camera, and a top-down REBUILT field diagram.

Coordinate system (WPILib "blue origin", same as the 2026 AprilTag layout), metres:
  origin = corner of the blue ALLIANCE WALL on the blue drivers' right-hand side,
  +x toward the red alliance wall (0 .. 16.541), +y to the blue drivers' left (0 .. 8.069), z up.
In the qm31 field-camera image (camera at mid-field behind the y = 8.069 guardrail, looking toward
-y, i.e. toward the scoring table) the origin is the FAR-RIGHT field corner (where the far guardrail
meets the blue alliance wall, at pixel ~(1553, 248)), +x runs right-to-left (red wall on the
left), +y runs from the far guardrail toward the camera, and the far guardrail is y = 0. The other
corners: far-red ~(362, 249), near-red ~(54, 452), near-blue ~(1870, 452) (the near corners are
hidden behind spectators). The camera centre is at about (8.21, 16.80, 3.96) m, i.e. on the
centre line, 8.7 m behind the near guardrail and 4 m up.

Camera model: Kannala-Brandt fisheye (equidistant-type theta polynomial, k1..k3) with separate
fx/fy and free principal point, plus a 6-DoF pose, fitted by robust least squares to landmarks with
known 3D positions (AprilTag corners at 1.12 m, wall tags at 0.55 m, tower uprights 0-1.84 m,
guardrail top rails at 0.51 m, floor edges and the centre line at 0 m). Field geometry and its
sources are in field_geometry.py; pixel picks are in data/out/<match>/landmarks.json (built by
field_landmarks.py).

API
  load_calibration(match_id) -> Calibration
  Calibration.image_to_field(uv, height_m=0.0) -> (N,2) field x,y
  Calibration.field_to_image(xyz) -> (N,2) pixels (canonical frame)
  field_floor_polygon(match_id) -> (N,2) image polygon of the carpet
  zone_of(xy) -> zone name(s)
  draw_field(ax) -> draws the field top-down, red end on the left, far side (y=0) at the top

CLI
  uv run python -m frc_vision_scout.field --match qm31     # fit + write calibration.json and images
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field as dc_field
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

from . import field_geometry as G
from . import timing as TM
from .config import DEFAULT_MATCH_ID, FIELD_VIEW, FRAME_W, offseason_match, out_dir, write_atomic

FIELD_LENGTH, FIELD_WIDTH = G.FIELD_LENGTH, G.FIELD_WIDTH
N_DIST = 3  # Kannala-Brandt k1..k3


# ============================================================================ camera model
def _rodrigues(rvec):
    R, _ = cv2.Rodrigues(np.asarray(rvec, float).reshape(3, 1))
    return R


def _kb_distort(theta, k):
    t2 = theta * theta
    poly = 1.0
    tp = 1.0
    for ki in k:
        tp = tp * t2
        poly = poly + ki * tp
    return theta * poly


@lru_cache(maxsize=256)
def _kb_turn(k):
    """The largest ray angle the lens polynomial can be inverted for: where it stops increasing (at most 90 degrees)."""
    t = np.linspace(0.0, np.pi / 2 - 1e-6, 4001)
    down = np.flatnonzero(np.diff(_kb_distort(t, k)) <= 0)
    return float(t[down[0]] if len(down) else t[-1])


def _kb_undistort(theta_d, k, iters=20):
    """The ray angle for a distorted angle. Newton's method, and halving of the interval for the values it misses: from a
    start past the point where the polynomial turns back (a lens that spreads the edge of the picture) it runs away from
    a root that exists. A pixel farther out than the lens polynomial reaches gets the outermost angle it does reach."""
    th = theta_d.copy()
    for _ in range(iters):
        t2 = th * th
        f = _kb_distort(th, k) - theta_d
        # derivative: 1 + sum (2i+1) k_i theta^(2i)
        d = np.ones_like(th)
        tp = np.ones_like(th)
        for i, ki in enumerate(k, start=1):
            tp = tp * t2
            d = d + (2 * i + 1) * ki * tp
        th = th - f / d
        th = np.clip(th, 0, np.pi / 2 - 1e-6)
    turn = _kb_turn(tuple(float(x) for x in k))
    miss = ~(np.abs(_kb_distort(th, k) - theta_d) < 1e-7) | (th > turn)
    miss &= np.isfinite(theta_d)
    if miss.any():
        want = theta_d[miss]
        lo, hi = np.zeros_like(want), np.full_like(want, turn)
        for _ in range(50):
            mid = 0.5 * (lo + hi)
            low = _kb_distort(mid, k) < want
            lo, hi = np.where(low, mid, lo), np.where(low, hi, mid)
        th[miss] = 0.5 * (lo + hi)
    return th


@dataclass
class Camera:
    rvec: np.ndarray
    tvec: np.ndarray
    fx: float
    fy: float
    cx: float
    cy: float
    k: np.ndarray = dc_field(default_factory=lambda: np.zeros(N_DIST))

    # ---- packing for the optimiser
    def pack(self):
        return np.r_[self.rvec, self.tvec, np.log(self.fx), np.log(self.fy / self.fx), self.cx, self.cy, self.k]

    @classmethod
    def unpack(cls, p):
        fx = float(np.exp(p[6]))
        return cls(np.array(p[0:3]), np.array(p[3:6]), fx, fx * float(np.exp(p[7])), float(p[8]), float(p[9]),
                   np.array(p[10:10 + N_DIST]))

    @property
    def R(self):
        return _rodrigues(self.rvec)

    @property
    def center(self):
        return -self.R.T @ self.tvec

    def project(self, xyz):
        xyz = np.atleast_2d(np.asarray(xyz, float))
        Xc = xyz @ self.R.T + self.tvec
        z = Xc[:, 2]
        a, b = Xc[:, 0] / z, Xc[:, 1] / z
        r = np.sqrt(a * a + b * b)
        th = np.arctan(r)
        thd = _kb_distort(th, self.k)
        s = np.where(r > 1e-12, thd / np.maximum(r, 1e-12), 1.0)
        uv = np.c_[self.fx * a * s + self.cx, self.fy * b * s + self.cy]
        uv[z <= 0] = np.nan
        return uv

    def rays(self, uv):
        """World-frame unit ray directions for pixels."""
        uv = np.atleast_2d(np.asarray(uv, float))
        xd = (uv[:, 0] - self.cx) / self.fx
        yd = (uv[:, 1] - self.cy) / self.fy
        thd = np.sqrt(xd * xd + yd * yd)
        th = _kb_undistort(thd, self.k)
        r = np.tan(th)
        s = np.where(thd > 1e-12, r / np.maximum(thd, 1e-12), 1.0)
        d = np.c_[xd * s, yd * s, np.ones_like(xd)]
        d = d @ self.R  # R^T d  (row-vector form)
        return d / np.linalg.norm(d, axis=1, keepdims=True)

    def to_plane_z(self, uv, h):
        C = self.center
        d = self.rays(uv)
        t = (h - C[2]) / d[:, 2]
        p = C + t[:, None] * d
        p[t <= 0] = np.nan
        return p

    def to_dict(self):
        return dict(model="kannala_brandt_fisheye", rvec=self.rvec.tolist(), tvec=self.tvec.tolist(),
                    fx=self.fx, fy=self.fy, cx=self.cx, cy=self.cy, k=self.k.tolist(),
                    camera_position_m=self.center.tolist())

    @classmethod
    def from_dict(cls, d):
        return cls(np.array(d["rvec"]), np.array(d["tvec"]), d["fx"], d["fy"], d["cx"], d["cy"], np.array(d["k"]))


# ============================================================================ public API
@dataclass
class Calibration:
    match_id: str
    camera: Camera
    meta: dict

    def image_to_field(self, uv, height_m: float = 0.0) -> np.ndarray:
        """Full-frame pixel(s) (N,2) -> field x,y (N,2) in metres on the plane z = height_m."""
        p = self.camera.to_plane_z(np.atleast_2d(np.asarray(uv, float)), height_m)
        return p[:, :2]

    def field_to_image(self, xyz) -> np.ndarray:
        """Field points (N,3) (or (N,2), taken at z = 0) -> full-frame pixels (N,2)."""
        xyz = np.atleast_2d(np.asarray(xyz, float))
        if xyz.shape[1] == 2:
            xyz = np.c_[xyz, np.zeros(len(xyz))]
        return self.camera.project(xyz)


def calibration_path(match_id: str = DEFAULT_MATCH_ID) -> Path:
    return out_dir(match_id) / "calibration.json"


def load_calibration(match_id: str = DEFAULT_MATCH_ID) -> Calibration:
    p = calibration_path(match_id)
    if not p.exists():
        raise FileNotFoundError(f"{p} missing; run: uv run python -m frc_vision_scout.field --match {match_id}")
    d = json.loads(p.read_text())
    return Calibration(match_id, Camera.from_dict(d["camera"]), d)


def _perimeter(n=400, z=0.0):
    L, W = FIELD_LENGTH, FIELD_WIDTH
    t = np.linspace(0, 1, n, endpoint=False)
    edges = [((0, 0), (L, 0)), ((L, 0), (L, W)), ((L, W), (0, W)), ((0, W), (0, 0))]
    pts = [np.c_[a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t] for a, b in edges]
    p = np.vstack(pts)
    return np.c_[p, np.full(len(p), z)]


def field_floor_polygon(match_id: str = DEFAULT_MATCH_ID, cal: Calibration | None = None) -> np.ndarray:
    """Image-space polygon (N,2, full-frame pixels) outlining the carpet, clipped to FIELD_VIEW."""
    cal = cal or load_calibration(match_id)
    uv = cal.field_to_image(_perimeter())
    uv = uv[np.isfinite(uv).all(1)]
    x0, y0, x1, y1 = FIELD_VIEW
    uv[:, 0] = np.clip(uv[:, 0], x0, x1 - 1)
    uv[:, 1] = np.clip(uv[:, 1], y0, y1 - 1)
    return uv.astype(np.float32)


def zone_of(xy):
    """Zone name for field point(s) using the game-manual zones along the field length:
    'blue_alliance_zone', 'neutral_zone', 'red_alliance_zone', plus 'blue_hub_bump_trench' /
    'red_hub_bump_trench' for the band occupied by the HUB, BUMPS and TRENCHES between them
    (no zone name in the manual), and 'outside' off the carpet."""
    a = np.asarray(xy, float)
    single = a.ndim == 1
    a = np.atleast_2d(a)
    zb = G.zone_bounds()
    out = []
    for x, y in a[:, :2]:
        if not (0 <= x <= FIELD_LENGTH and 0 <= y <= FIELD_WIDTH) or not np.isfinite(x + y):
            out.append("outside")
            continue
        for name, (lo, hi) in zb.items():
            if lo <= x <= hi:
                out.append(name)
                break
    return out[0] if single else out


# ============================================================================ top-down diagram
RED, BLUE = "#d62728", "#1f5fd6"
RED_L, BLUE_L = "#f6c9c9", "#c9d8f6"


def draw_field(ax, show_labels: bool = True, alpha: float = 1.0, carpet: bool = True, lw: float = 1.2):
    """Draw REBUILT top-down in field metres. Oriented like the qm31 camera: red end on the LEFT
    (x axis decreasing to the right), far guardrail y = 0 at the TOP."""
    from matplotlib.patches import Polygon, Rectangle

    L, W = FIELD_LENGTH, FIELD_WIDTH
    zb = G.zone_bounds()
    if carpet:
        ax.add_patch(Rectangle((0, 0), L, W, fc="#e9e9e6", ec="none", alpha=alpha, zorder=0))
        ax.add_patch(Rectangle((0, 0), zb["blue_alliance_zone"][1], W, fc=BLUE_L, ec="none", alpha=0.6 * alpha, zorder=0))
        x0 = zb["red_alliance_zone"][0]
        ax.add_patch(Rectangle((x0, 0), L - x0, W, fc=RED_L, ec="none", alpha=0.6 * alpha, zorder=0))
    ax.add_patch(Rectangle((0, 0), L, W, fill=False, ec="k", lw=lw * 1.5, zorder=5))
    ax.plot([0, 0], [0, W], color=BLUE, lw=lw * 4, zorder=6, solid_capstyle="butt")
    ax.plot([L, L], [0, W], color=RED, lw=lw * 4, zorder=6, solid_capstyle="butt")
    ax.plot([G.CENTER_X] * 2, [0, W], color="0.35", lw=lw, zorder=3)
    for name, (lo, hi) in zb.items():
        for x in (lo, hi):
            if 0 < x < L and abs(x - G.CENTER_X) > 1e-6:
                col = BLUE if x < G.CENTER_X else RED
                ax.plot([x, x], [0, W], color=col, lw=lw * 0.8, ls="--", zorder=3)
    for name, e in G.elements().items():
        al = e["alliance"]
        c, cl = (BLUE, BLUE_L) if al == "blue" else (RED, RED_L)
        if "hub" in name:
            kw = dict(fc=c, ec="k", alpha=0.9 * alpha)
        elif "bump" in name:
            kw = dict(fc=cl, ec=c, hatch="//", alpha=alpha)
        elif "trench" in name:
            kw = dict(fc="none", ec="0.3", hatch="xx", alpha=alpha)
        elif "tower" in name:
            kw = dict(fc=cl, ec=c, alpha=alpha)
        else:  # depot
            kw = dict(fc="#fff2a8", ec=c, alpha=alpha)
        ax.add_patch(Polygon(e["poly"], closed=True, lw=lw, zorder=4, **kw))
    G.draw_more(ax, RED, BLUE, lw, show_labels)      # the small parts and labels of the season's field
    m = 0.5
    ax.set_xlim(L + m, -m)
    ax.set_ylim(W + m, -m)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)  <- toward red")
    ax.set_ylabel("y (m)  (far guardrail at top)")
    return ax


# ============================================================================ fitting
def _line_point(line, s):
    fixed, free = G.LINES[line]
    p = {"x": 0.0, "y": 0.0, "z": 0.0, **fixed}
    p[free] = s
    return np.array([p["x"], p["y"], p["z"]])


def _initial_free(cam: Camera, line, uv):
    fixed, free = G.LINES[line]
    p = cam.to_plane_z(np.asarray(uv), fixed["z"])
    return p[:, "xyz".index(free)]


# Weak prior on the intrinsics for the automatic path (field_landmarks.build_auto): there, the landmarks are hub tags and
# long lines, which leave distortion / aspect / principal point poorly constrained. Values: square pixels, principal
# point near the field-view centre, Kannala-Brandt k near 0 (the home qm31 fit has |k| <= 0.51, aspect 1.003).
# Used only for landmarks.json files written before 2026-12-05 (no "fit_prior" key), so their fits reproduce.
AUTO_PRIOR = dict(log_aspect=(0.0, 0.005), cx=(960.0, 40.0), cy=(270.0, 60.0), k=(0.0, 0.5))

# Since 2026-12-05 build_auto writes "fit_prior": "rectilinear" and the fit uses AUTO_PRIOR_RECT instead. k = 0 is an
# equidistant FISHEYE in this model; a rectilinear (pinhole) lens is k ~ (1/3, 2/15, 17/315) (the series of tan). The
# Ontario broadcast cameras fitted so far are near-rectilinear (2026onwat/onham qm22, onham qm46, ontor qm23 depart from
# a pinhole of the same focal length by 0.1-2.7 % of the radius at the edge of the view) but the home qm31 camera, a
# wide-angle close to the field, is a strong barrel lens (-11 % at 0.5 rad), so the prior is weak: it penalises the
# relative radial departure from tan(theta), (theta_d(t) / tan(t) - 1) / rect, at fixed angles RECT_PRIOR_T (beyond the
# view of a narrow lens too, which keeps the polynomial from folding just outside the data). The old prior pulled k
# toward 0, i.e. toward a fisheye. The aspect prior stays at 0.005: the McMaster camera really has fy/fx ~1.008 (hand
# fit, approved fit and three first fits agree), and holding it to 0.001 moved that first fit 0.4 m from the hand fit.
# See data/work/calibration_fix_20261205.
AUTO_PRIOR_RECT = dict(log_aspect=(0.0, 0.005), cx=(960.0, 40.0), cy=(270.0, 60.0), rect=0.05)
RECT_PRIOR_T = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7])   # rad
RECTILINEAR_K = np.array([1 / 3, 2 / 15, 17 / 315])
# Composite broadcasts (layout.COMPOSITES, the 2026 Championship; experiment 48): the playoff framing is zoomed so far
# that the field runs past the left and right image edges, the lines constrain the lens only near the middle, and two
# of the first automatic fits (2026cmptx_f1m1, 2026dal_f1m1) came out with a lens polynomial that folds back at 44 deg
# inside the 57 deg the field reaches (check_camera refuses that). For composite layouts only, the batch tries a refused
# first fit once more (batch.NOFOLD_TRY) with landmarks.json "fit_prior": "rectilinear_nofold": the same prior plus a
# "fold" term that is zero while the polynomial rises with slope at least
# FOLD_MIN_SLOPE at the angles FOLD_PRIOR_T and grows as (slope - FOLD_MIN_SLOPE) / fold below it. Other fits are
# unchanged.
AUTO_PRIOR_RECT_NOFOLD = dict(AUTO_PRIOR_RECT, fold=0.01)
FOLD_PRIOR_T = np.linspace(0.05, 1.1, 22)   # rad (the composite fields reach 0.97-0.99 rad)
FOLD_MIN_SLOPE = 0.1
FIT_PRIORS = {"rectilinear": AUTO_PRIOR_RECT, "rectilinear_nofold": AUTO_PRIOR_RECT_NOFOLD}


def scaled_prior(prior, scale: float):
    """The tall picture's midpoint still lands at (960, 270). Pixel distances from it shrink with the picture."""
    if scale == 1 or prior is None:
        return prior
    return {**prior, **{k: (prior[k][0], prior[k][1] * scale) for k in ("cx", "cy")}}


# Camera parameters in "centre form" (camera centre instead of tvec), used when some of them are held fixed (`pin`):
#  * event pin (field_landmarks.build_auto with a trusted fit of the same event): the broadcast camera sits on a fixed
#    mount for the whole event and only pans, tilts and zooms, so a re-aimed / re-zoomed match keeps the trusted fit's
#    centre, distortion k, aspect and principal point and solves only the rotation (3) and focal length (1);
#  * focal profile (first fit of an event): log_fx, k and log_aspect held, rotation, centre and principal point free.
# pin = {key: value} for any of PIN_KEYS (extra keys such as "source" are ignored); the rest is free.
FORM = (("rvec", 3), ("center", 3), ("log_fx", 1), ("log_aspect", 1), ("cx", 1), ("cy", 1), ("k", N_DIST))
PIN_KEYS = tuple(k for k, _ in FORM)


def centre_form(cam: Camera) -> dict:
    return dict(rvec=np.asarray(cam.rvec, float), center=cam.center, log_fx=np.log(cam.fx),
                log_aspect=np.log(cam.fy / cam.fx), cx=cam.cx, cy=cam.cy, k=np.asarray(cam.k, float))


def camera_from_form(d: dict) -> Camera:
    rvec = np.asarray(d["rvec"], float).ravel()
    R = _rodrigues(rvec)
    fx = float(np.exp(float(np.ravel(d["log_fx"])[0])))
    return Camera(rvec, -R @ np.asarray(d["center"], float).ravel(), fx,
                  fx * float(np.exp(float(np.ravel(d["log_aspect"])[0]))), float(np.ravel(d["cx"])[0]),
                  float(np.ravel(d["cy"])[0]), np.asarray(d["k"], float).ravel())


def pin_from_camera(cam: Camera, source: str) -> dict:
    """Event pin: everything but rotation and focal length from a trusted camera."""
    f = centre_form(cam)
    return dict(source=source, center=f["center"].tolist(), k=f["k"].tolist(), log_aspect=float(f["log_aspect"]),
                cx=float(cam.cx), cy=float(cam.cy))


def _prior_len(prior, free_keys=None) -> int:
    if not prior:
        return 0
    free_keys = free_keys if free_keys is not None else PIN_KEYS
    n = sum(1 for k in ("log_aspect", "cx", "cy") if k in free_keys)
    if "k" in free_keys:
        n += len(RECT_PRIOR_T) if "rect" in prior else N_DIST
        if "fold" in prior:
            n += len(FOLD_PRIOR_T)
    return n


class _Problem:
    def __init__(self, pts, lines, prior=None, pin=None):
        self.prior = prior
        self.pin = {k: v for k, v in pin.items() if k in PIN_KEYS} if pin else None   # None = Camera.pack form
        self.free_keys = [k for k, _ in FORM if not self.pin or k not in self.pin]
        self.ncam = sum(n for k, n in FORM if k in self.free_keys) if self.pin else 10 + N_DIST
        self.n_prior = _prior_len(prior, self.free_keys)
        self.pts = pts      # list of dict(key, uv, xyz, sigma)
        self.lines = lines  # list of dict(line, uv (n,2), sigma)
        self.P = np.array([p["xyz"] for p in pts]) if pts else np.zeros((0, 3))
        self.Puv = np.array([p["uv"] for p in pts]) if pts else np.zeros((0, 2))
        self.Ps = np.array([p["sigma"] for p in pts]) if pts else np.zeros(0)
        self.nl = [len(l["uv"]) for l in lines]

    def cam_vec(self, cam: Camera) -> np.ndarray:
        if not self.pin:
            return cam.pack()
        f = centre_form(cam)
        return np.concatenate([np.atleast_1d(np.asarray(f[k], float)) for k in self.free_keys])

    def sub(self, pts, lines):
        return _Problem(pts, lines, self.prior, self.pin)

    def _form(self, x) -> dict:
        d, i = dict(self.pin), 0
        for k, n in FORM:
            if k in self.free_keys:
                d[k] = x[i:i + n]
                i += n
        return d

    def unpack(self, x):
        if self.pin:
            return camera_from_form(self._form(x[:self.ncam])), x[self.ncam:]
        cam = Camera.unpack(x[:10 + N_DIST])
        return cam, x[10 + N_DIST:]

    def _prior_res(self, x):
        pr = self.prior
        if self.pin:
            d = self._form(x[:self.ncam])
            vals = dict(log_aspect=float(np.ravel(d["log_aspect"])[0]), cx=float(np.ravel(d["cx"])[0]),
                        cy=float(np.ravel(d["cy"])[0]), k=np.asarray(d["k"], float).ravel())
        else:
            p = x[:10 + N_DIST]
            vals = dict(log_aspect=p[7], cx=p[8], cy=p[9], k=p[10:10 + N_DIST])
        out = [(vals[k] - pr[k][0]) / pr[k][1] for k in ("log_aspect", "cx", "cy") if k in self.free_keys]
        if "k" in self.free_keys:
            if "rect" in pr:
                t = RECT_PRIOR_T
                out += list((_kb_distort(t, vals["k"]) / np.tan(t) - 1.0) / pr["rect"])
            else:
                out += list((vals["k"] - pr["k"][0]) / pr["k"][1])
            if "fold" in pr:
                t, h = FOLD_PRIOR_T, 1e-4
                slope = (_kb_distort(t + h, vals["k"]) - _kb_distort(t - h, vals["k"])) / (2 * h)
                out += list(np.minimum(slope - FOLD_MIN_SLOPE, 0.0) / pr["fold"])
        return np.asarray(out, float)

    def residuals(self, x):
        cam, free = self.unpack(x)
        res = []
        if len(self.P):
            r = (cam.project(self.P) - self.Puv) / self.Ps[:, None]
            res.append(r.ravel())
        i = 0
        for l, n in zip(self.lines, self.nl):
            fixed, fr = G.LINES[l["line"]]
            X = np.tile([fixed.get("x", 0.0), fixed.get("y", 0.0), fixed.get("z", 0.0)], (n, 1))
            X[:, "xyz".index(fr)] = free[i:i + n]
            r = (cam.project(X) - np.asarray(l["uv"])) / l["sigma"]
            res.append(r.ravel())
            i += n
        if self.prior and self.n_prior:
            res.append(self._prior_res(x))
        r = np.concatenate(res) if res else np.zeros(0)
        return np.nan_to_num(r, nan=1e3)

    def solve(self, cam0: Camera, free0=None, loss="soft_l1"):
        if free0 is None:
            free0 = np.concatenate([_initial_free(cam0, l["line"], l["uv"]) for l in self.lines]) if self.lines else np.zeros(0)
            free0 = np.nan_to_num(free0, nan=FIELD_LENGTH / 2)
        x0 = np.r_[self.cam_vec(cam0), free0]
        sol = least_squares(self.residuals, x0, loss=loss, f_scale=2.0, x_scale="jac", max_nfev=3000)
        cam, free = self.unpack(sol.x)
        return cam, free, sol


def _look_at_camera(C, T, f, cx=960.0, cy=270.0):
    C, T = np.asarray(C, float), np.asarray(T, float)
    z = T - C
    z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.vstack([x, y, z])
    rvec, _ = cv2.Rodrigues(R)
    return Camera(rvec.ravel(), -R @ C, f, f, cx, cy, np.zeros(N_DIST))


def load_landmarks(match_id: str, path: Path | None = None):
    path = path or out_dir(match_id) / "landmarks.json"
    d = json.loads(Path(path).read_text())
    pts = []
    for p in d["points"]:
        if p.get("disabled"):
            continue
        xyz = p.get("xyz") or G.landmark_xyz(p["key"]).tolist()
        pts.append(dict(key=p["key"], uv=list(map(float, p["uv"])), xyz=list(map(float, xyz)),
                        sigma=float(p.get("sigma_px", 1.0)), how=p.get("how", ""),
                        check_only=bool(p.get("check_only", False))))
    lines = [dict(line=l["line"], uv=np.asarray(l["uv"], float), sigma=float(l.get("sigma_px", 1.0)),
                  how=l.get("how", ""), check_only=bool(l.get("check_only", False)))
             for l in d["lines"] if len(l["uv"])]
    return d, pts, lines


def fit(pts, lines, verbose=True, cam_init: Camera | None = None, prior=None, pin: dict | None = None, scale: float = 1.0):
    # 1) pose/intrinsics from point landmarks only, multi-start (plus cam_init, e.g. a PnP camera from
    #    field_landmarks.build_auto, for camera positions far from the centre-line starts below)
    #    With cam_init the points-only stage is skipped: when the point landmarks are (nearly) coplanar, e.g. only
    #    hub-face AprilTags, focal length vs distance is free along a valley and the points-only optimum is arbitrary;
    #    the joint fit with the line samples starts from cam_init instead.
    #    prior: None = AUTO_PRIOR with cam_init (as before 2026-12-05), else the prior dict to use (AUTO_PRIOR_RECT).
    #    pin: hold camera centre, distortion, aspect and principal point (see PIN_KEYS); needs cam_init.
    if pin is not None and cam_init is None:
        raise ValueError("a pinned fit needs cam_init")
    best = None
    pp = _Problem(pts, [])
    for dist in (4.0, 8.0, 14.0) if cam_init is None else ():
        for h in (3.0, 6.0, 9.0):
            for f in (600.0, 900.0, 1300.0):
                cam0 = _look_at_camera([G.CENTER_X, FIELD_WIDTH + dist, h], [G.CENTER_X, G.CENTER_Y, 0.0], f * scale)
                try:
                    cam, _, sol = pp.solve(cam0)
                except Exception:
                    continue
                if best is None or sol.cost < best[1].cost:
                    best = (cam, sol)
    if cam_init is not None:
        cam = cam_init
        if verbose:
            print(f"start from cam_init; camera at {np.round(cam.center, 2)}")
    else:
        cam = best[0]
        if verbose:
            print(f"points-only fit cost {best[1].cost:.2f}; camera at {np.round(cam.center, 2)}")
    # 2) joint fit with line samples, then reject gross outliers (> 5 sigma) and refit
    if prior is None:
        prior = AUTO_PRIOR if cam_init is not None else None
    prior = scaled_prior(prior, scale)
    prob = _Problem(pts, lines, prior, pin)
    cam, free, sol = prob.solve(cam)
    r = prob.residuals(np.r_[prob.cam_vec(cam), free])
    r = r[:len(r) - prob.n_prior].reshape(-1, 2)
    rn = np.hypot(r[:, 0], r[:, 1])
    keep_p = rn[:len(pts)] < 5
    off = len(pts)
    lines2 = []
    for l, n in zip(lines, prob.nl):
        k = rn[off:off + n] < 5
        lines2.append(dict(l, uv=l["uv"][k], rejected=l["uv"][~k].tolist()))
        off += n
    pts2 = [p for p, k in zip(pts, keep_p) if k]
    rejected_pts = [p["key"] for p, k in zip(pts, keep_p) if not k]
    prob = _Problem(pts2, lines2, prior, pin)
    cam, free, sol = prob.solve(cam)
    if verbose:
        print(f"joint fit cost {sol.cost:.2f}; rejected points {rejected_pts}, "
              f"rejected line samples {sum(len(l['rejected']) for l in lines2)}")
    return cam, free, prob, pts2, lines2, rejected_pts


# ============================================================================ evaluation
def _px_to_line_dist(cam, line, uv, s0):
    """Pixel distance from observed uv to the projected 3D line (search free coord around s0)."""
    ss = s0 + np.linspace(-1.0, 1.0, 801)
    X = np.array([_line_point(line, s) for s in ss])
    P = cam.project(X)
    d = np.hypot(P[:, 0] - uv[0], P[:, 1] - uv[1])
    return float(np.nanmin(d))


def evaluate(cam, free, prob, pts, lines, loo=True, kfold=10, verbose=True):
    """Per-landmark residuals and held-out errors (pixels and metres)."""
    rows = []
    x_all = np.r_[prob.cam_vec(cam), free]
    proj = cam.project(prob.P) if len(prob.P) else np.zeros((0, 2))
    for i, p in enumerate(pts):
        rows.append(dict(kind="point", key=p["key"], uv=p["uv"], xyz=p["xyz"], sigma_px=p["sigma"], how=p["how"],
                         projected_uv=proj[i].tolist(), residual_px=float(np.hypot(*(proj[i] - p["uv"])))))
    i0 = 0
    for l, n in zip(lines, prob.nl):
        for j in range(n):
            s = free[i0 + j]
            X = _line_point(l["line"], s)
            pr = cam.project(X)[0]
            rows.append(dict(kind="line", key=l["line"], uv=l["uv"][j].tolist(), xyz=X.tolist(), sigma_px=l["sigma"],
                             how=l["how"], projected_uv=pr.tolist(),
                             residual_px=float(np.hypot(*(pr - l["uv"][j])))))
        i0 += n
    if not loo:
        return rows
    # leave-one-out for point landmarks
    for i, p in enumerate(pts):
        sub = prob.sub([q for j, q in enumerate(pts) if j != i], lines)
        sol = least_squares(sub.residuals, x_all, loss="soft_l1", f_scale=2.0, x_scale="jac", max_nfev=500)
        c2, _ = sub.unpack(sol.x)
        pr = c2.project(np.array([p["xyz"]]))[0]
        g = c2.to_plane_z(np.array([p["uv"]]), p["xyz"][2])[0]
        rows[i].update(heldout_px=float(np.hypot(*(pr - p["uv"]))),
                       heldout_m=float(np.hypot(g[0] - p["xyz"][0], g[1] - p["xyz"][1])))
    # k-fold over line samples
    flat = [(li, j) for li, n in enumerate(prob.nl) for j in range(n)]
    rng = np.random.default_rng(0)
    fold = rng.integers(0, kfold, len(flat))
    for f in range(kfold):
        held = {k for k, ff in zip(flat, fold) if ff == f}
        lines_tr, free_tr = [], []
        i0 = 0
        for li, (l, n) in enumerate(zip(lines, prob.nl)):
            k = np.array([(li, j) not in held for j in range(n)], bool)
            lines_tr.append(dict(l, uv=l["uv"][k]))
            free_tr.append(free[i0:i0 + n][k])
            i0 += n
        sub = prob.sub(pts, lines_tr)
        sol = least_squares(sub.residuals, np.r_[prob.cam_vec(cam), np.concatenate(free_tr)], loss="soft_l1",
                            f_scale=2.0, x_scale="jac", max_nfev=500)
        c2, _ = sub.unpack(sol.x)
        for idx, (li, j) in enumerate(flat):
            if fold[idx] != f:
                continue
            l = lines[li]
            fixed, fr = G.LINES[l["line"]]
            uv = l["uv"][j]
            g = c2.to_plane_z(uv[None], fixed["z"])[0]
            # error in the constrained horizontal coordinate
            ax = "x" if "x" in fixed else "y"
            err_m = abs(g["xyz".index(ax)] - fixed[ax])
            row = rows[len(pts) + sum(prob.nl[:li]) + j]
            row.update(heldout_px=_px_to_line_dist(c2, l["line"], uv, g["xyz".index(fr)]), heldout_m=float(err_m))
    return rows


def evaluate_checks(cam, pts, lines):
    """Landmarks that were NOT used in the fit (independent checks)."""
    rows = []
    for p in pts:
        pr = cam.project(np.array([p["xyz"]]))[0]
        g = cam.to_plane_z(np.array([p["uv"]]), p["xyz"][2])[0]
        e = float(np.hypot(*(pr - p["uv"])))
        rows.append(dict(kind="check_point", key=p["key"], uv=p["uv"], xyz=p["xyz"], sigma_px=p["sigma"], how=p["how"],
                         projected_uv=pr.tolist(), residual_px=e, heldout_px=e,
                         heldout_m=float(np.hypot(g[0] - p["xyz"][0], g[1] - p["xyz"][1]))))
    for l in lines:
        fixed, fr = G.LINES[l["line"]]
        ax = "x" if "x" in fixed else "y"
        for uv in l["uv"]:
            g = cam.to_plane_z(uv[None], fixed["z"])[0]
            s = g["xyz".index(fr)]
            X = _line_point(l["line"], s)
            e = _px_to_line_dist(cam, l["line"], uv, s)
            rows.append(dict(kind="check_line", key=l["line"], uv=uv.tolist(), xyz=X.tolist(), sigma_px=l["sigma"],
                             how=l["how"], projected_uv=cam.project(X[None])[0].tolist(), residual_px=e,
                             heldout_px=e, heldout_m=float(abs(g["xyz".index(ax)] - fixed[ax]))))
    return rows


def summarize(rows):
    def stats(sel, key):
        v = np.array([r[key] for r in sel if key in r and np.isfinite(r[key])])
        if not len(v):
            return None
        return dict(n=int(len(v)), rms=float(np.sqrt(np.mean(v ** 2))), median=float(np.median(v)),
                    max=float(v.max()))

    out = {"all": {k: stats(rows, k) for k in ("residual_px", "heldout_px", "heldout_m")}}
    W2 = FIELD_WIDTH / 2
    halves = {"far_half(y<W/2)": [r for r in rows if r["xyz"][1] < W2],
              "near_half(y>=W/2)": [r for r in rows if r["xyz"][1] >= W2]}
    for name, sel in halves.items():
        out[name] = {k: stats(sel, k) for k in ("residual_px", "heldout_px", "heldout_m")}
    groups = {}
    for r in rows:
        g = r["key"] if r["kind"] in ("line", "check_line") else ("tag_corner" if r["key"].startswith("tag") and not r["key"].endswith("_c")
                                                  else "wall_tag_centre" if r["key"].startswith("tag") else
                                                  "upright" if "upright" in r["key"] else "corner")
        groups.setdefault(g, []).append(r)
    out["by_group"] = {g + (" (check only)" if any(r["kind"].startswith("check") for r in sel) else ""): {k: stats(sel, k) for k in ("residual_px", "heldout_px", "heldout_m")}
                       for g, sel in groups.items()}
    return out


# ============================================================================ camera sanity check
# A fitted camera is refused (CalibrationRefused, before calibration.json is written) when it cannot map the field one
# to one or lies outside physically plausible ranges. 2026onwat_qm52's automatic fit (k = 0.52, -1.61, -0.26) had a
# lens polynomial that turns back at theta = 0.66 rad (theta_d max 0.594) while the field reaches theta_d 0.80: pixels
# there have no ray, image_to_field returned NaN for 85 bumper points' 1-px neighbours, the tracker's position
# covariances became NaN and the MILP stopped with "`c` must be a one-dimensional array of finite numbers" (qm52 and the
# four matches reusing it). The ranges are wide on purpose: Ontario cameras seen so far are 12.8-22 m from the field
# centre and 4-9.2 m up (qm31 home, Humber, Waterloo, McMaster), focal 1372-2181 px.
PLAUSIBLE = dict(height_m=(1.5, 25.0), distance_m=(6.0, 70.0), fx=(400.0, 9000.0), abs_log_aspect=0.03,
                 pp_dx_px=300.0, pp_dy_px=250.0, residual_rms_px=1.5, min_field_visible=0.5)
CHECK_HEIGHTS = (0.0, 0.10, 0.5)   # floor, bumper point (track.BUMPER_H), robot top: planes the pipeline maps to
LENS_MARGIN_RAD = 0.05             # the lens polynomial must keep increasing this far beyond the largest field angle
                                   # (qm52: field to 0.64 rad, polynomial turns at 0.66; qm31 hand fit: 0.77 vs 0.88)


# Composite broadcasts (layout.COMPOSITES) redraw the field camera's picture into their own frame, and the 2026
# Championship's fits come out with a consistent non-square pixel aspect per division (fy/fx 1.036 and 1.037 on both
# 2026cur pilot matches, 1.014 at 2026arc; experiment 48), so the square-pixel limit is widened for them only.
COMPOSITE_LIMITS = dict(abs_log_aspect=0.06)


# The tags on the two alliance walls are the only points that hold the lens at the left and right edge of the picture. A
# fit that misses them is still good in the middle and has a small residual, because it threw them out: 2026arc_qm38 had
# four of them 250 px away and more among its rejected landmarks, went live, and put robots 8 to 24 in off within 3 ft
# of the walls (26 Dec 2026). So every wall tag that was read, and every white plate found (wall_plates.py), is judged
# here, used in the fit or not: by what the miss means on the floor at the foot of that wall.
WALL_MISS_MAX_IN = 6.0      # refused above this ...
WALL_MISS_LOOK_IN = 4.0     # ... and named for a look above this
# At a few events a wall tag hangs in another place than the rules say. The fit is then right and the tag is off, which
# looks the same as a wrong fit; so such a tag is named with its reason (landmark_picks.json "wall_tags_elsewhere"), and
# is left out only where the rest of the picture proves the fit (_elsewhere).
ELSEWHERE_PX = 4.0          # every other tag, and the feet of the tower at that wall, no farther off than this ...
ELSEWHERE_TAGS = 3          # ... with this many tags off the walls (hubs, trenches) in each half of the field ...
ELSEWHERE_WALL = 3          # ... and this many points at the same wall: other tags and feet of the tower, at least one of each
ELSEWHERE_TIMES = 3.0       # a tag that was moved stands out: off by this many times the worst of the other points at its wall
WALL_TAGS = G.WALL_TAGS         # the season's: {} where the tags on the alliance walls have not been measured, and nothing is judged


def wall_tag_points(pts: list[dict], wall: bool = True) -> dict[int, tuple[float, float]]:
    """{tag: (u, v)}: the middle of every alliance wall tag (wall=False: of every other tag) among the point landmarks (rejected and check-only ones too),
    from its four corners or its "_c" landmark: a tag whose corners were read in the wrong order still has the right
    middle; three corners or fewer have none."""
    got: dict[int, dict] = {}
    for p in pts:
        tag, _, corner = str(p.get("key", "")).removeprefix("tag").partition("_")
        if tag.isdigit() and any(int(tag) in v for v in WALL_TAGS.values()) == wall and corner in ("tl", "tr", "br", "bl", "c"):
            got.setdefault(int(tag), {})[corner] = np.asarray(p["uv"], float).ravel()
    out = {}
    for tag, v in sorted(got.items()):
        if "c" in v or len(v) == 4:
            out[tag] = tuple(float(x) for x in (v["c"] if "c" in v else np.mean(list(v.values()), axis=0)))
    return out


def wall_miss(cam: Camera, tag: int, uv) -> tuple[float, float]:
    """(px, inches) between a wall tag seen at `uv` and where the camera puts it. The inches are on the floor at the foot
    of the wall below the tag: how far a robot there would be put from its place."""
    c = G.tag_corners(tag)["c"]
    foot = np.array([c[0], c[1], 0.10])
    tag_uv, foot_uv = cam.project(np.array([c, foot]))
    d = np.asarray(uv, float) - tag_uv
    on_floor = cam.to_plane_z((foot_uv + d)[None], foot[2])[0][:2]
    inch = float(np.hypot(*(on_floor - foot[:2]))) / 0.0254
    return round(float(np.hypot(*d)), 1), round(inch, 1) if np.isfinite(inch) else float("inf")


def _elsewhere(cam: Camera, pts: list[dict], seen: dict, named: dict, event: str | None, pinned: bool) -> tuple[list[str], dict]:
    """(problems, record) of the wall tags named as hanging in another place: {"event": key, "tags": {tag: reason}}. A name
    alone passes nothing. The other tags on that wall, the tags on the hubs and trenches in both halves of the field and
    the feet of the tower at that wall must have been read and lie where the fit puts them. A fit pinned to an approved one
    of the event has its place and lens from there: one point fewer will do, and the feet may be hidden, but not wrong."""
    tags = {int(t): str(why).strip() for t, why in (named.get("tags") or {}).items()}
    faults = []
    if not event or named.get("event") != event:
        faults.append(f"named for event {named.get('event')}, not {event}")
    if no := [t for t, why in tags.items() if not why]:
        faults.append(f"no reason given for {no}")
    if no := [t for t in tags if not any(t in v for v in WALL_TAGS.values())]:
        faults.append(f"{no} are not wall tags")
    off = {t: float(np.hypot(*(np.asarray(uv) - cam.project(G.tag_corners(t)["c"][None])[0]))) for t, uv in wall_tag_points(pts, wall=False).items()}
    halves = [[t for t in off if (G.TAGS[t][0] < G.CENTER_X) == left] for left in (True, False)]
    if min(map(len, halves)) < ELSEWHERE_TAGS:
        faults.append(f"only {len(halves[0])} and {len(halves[1])} tags off the walls read in the two halves of the field, {ELSEWHERE_TAGS} needed in each")
    if bad := {t: round(v, 1) for t, v in off.items() if not v <= ELSEWHERE_PX}:
        faults.append(f"other tags are off too (px): {bad}")
    feet = {}
    for side, wall in WALL_TAGS.items():
        if not set(wall) & set(tags):
            continue
        rest = {t: seen[t] for t in wall if t in seen and t not in tags and seen[t][2] == "read"}
        if bad := {t: (px, inch) for t, (px, inch, _) in rest.items() if px > ELSEWHERE_PX or inch > WALL_MISS_LOOK_IN}:
            faults.append(f"other tags on the {side} wall are off too (px, in): {bad}")
        at = {}
        for p in pts:
            if p.get("key") in getattr(G, "WALL_FEET", {}).get(side, ()):
                at[p["key"]] = round(float(np.hypot(*(np.asarray(p["uv"], float).ravel() - cam.project(G.landmark_xyz(p["key"])[None])[0]))), 1)
        if not rest or not (at or pinned) or len(rest) + len(at) < ELSEWHERE_WALL - pinned:
            faults.append(f"only {len(rest)} other tags and {len(at)} feet of the tower read at the {side} wall; {ELSEWHERE_WALL - pinned} points needed, "
                          + ("one of them a tag" if pinned else "one of each at least"))
        if bad := {k: v for k, v in at.items() if not v <= ELSEWHERE_PX}:
            faults.append(f"the tower's feet are off (px): {bad}")
        worst = max([px for px, _, _ in rest.values()] + list(at.values()), default=0.0)
        if bad := {t: seen[t][0] for t in tags if t in wall and t in seen and seen[t][0] < ELSEWHERE_TIMES * worst}:
            faults.append(f"named tags do not stand out from the other points at the {side} wall, which are up to {worst} px off (px): {bad}")
        feet |= at
    record = dict(event=named.get("event"), left_out=not faults,
                  tags={t: dict(reason=why, **(dict(px=seen[t][0], floor_in=seen[t][1], how=seen[t][2]) if t in seen else {})) for t, why in tags.items()},
                  other_tags_px={t: round(v, 1) for t, v in sorted(off.items())}, feet_px=feet)
    return [f"wall tags {sorted(tags)} are named as hanging elsewhere, but the rest does not prove the fit: {f}" for f in faults], record


def check_walls(cam: Camera, pts: list[dict], picture=None, misread=(), elsewhere=None, event=None, pinned=False) -> tuple[list[str], dict]:
    """(problems, numbers) of the alliance walls. The tags hang in pairs, and a pair is judged by the mean of its misses on
    the floor (wall_miss). A problem: a pair, read or found by its plates in `picture` (the field view,
    reference_field.png) near its place, that is more than WALL_MISS_MAX_IN off. numbers["walls_to_look_at"] = {wall: why}
    is not "fine", somebody looks at it: a pair more than WALL_MISS_LOOK_IN off, a tag that should be in the picture where
    nothing was found, or only plates far away, which may be something else. `misread`: tags somebody has looked at and
    found read wrongly (landmarks.json "wall_tags_misread"). `elsewhere`: tags that hang in another place at this event,
    with the reason; left out only when the rest proves the fit, and always in numbers["tags_elsewhere"] (_elsewhere)."""
    from . import wall_plates

    misread = {int(t) for t in misread}
    seen = {}
    if picture is not None:
        for t, (u, v, radius) in wall_plates.find(picture, cam).items():
            seen[t] = (*wall_miss(cam, t, (u, v)), "plate" if radius == wall_plates.RADIUS_PX[0] else "far plate")
    seen |= {t: (*wall_miss(cam, t, uv), "read") for t, uv in wall_tag_points(pts).items()}
    seen = {t: v for t, v in sorted(seen.items()) if t not in misread}
    named_problems, record = [], None
    if elsewhere:
        named_problems, record = _elsewhere(cam, pts, seen, elsewhere, event, pinned)
        if not named_problems:
            seen = {t: v for t, v in seen.items() if t not in record["tags"]}
    due = wall_plates.expected(picture, cam) if picture is not None else [t for v in WALL_TAGS.values() for t in v]
    look, bad = {}, []
    for side, tags in WALL_TAGS.items():
        near = [t for t in tags if t in seen and seen[t][2] != "far plate"]
        if not near and any(t in seen for t in tags):
            look[side] = "plates found only far from where the fit puts them"
        elif not near and set(tags) & set(due):
            look[side] = "no tag read and no plate found where the fit puts them"
        for pair in (tags[:2], tags[2:]):
            v = [seen[t][1] for t in pair if t in near]
            if v and WALL_MISS_LOOK_IN < np.mean(v) <= WALL_MISS_MAX_IN:
                look[side] = max(float(np.mean(v)), look.get(side, 0.0))
            if v and np.mean(v) > WALL_MISS_MAX_IN:
                bad.append(" and ".join(f"{t} ({seen[t][0]:.0f} px, {seen[t][1]:.0f} in on the floor)" for t in pair if t in near))
    look = {side: f"the floor at the wall is {w:.1f} in off" if isinstance(w, float) else w for side, w in look.items()}
    num = dict(tags={t: dict(px=px, floor_in=inch, how=how) for t, (px, inch, how) in seen.items()}, walls_to_look_at=look)
    if record:
        num["tags_elsewhere"] = record
    return named_problems + [f"alliance wall tags {b} missed by more than {WALL_MISS_MAX_IN:.0f} in: look at the tower feet. If the fit "
            "puts them beside the feet in the picture, the lens is wrong at the edge; if it puts them on the feet, the tags "
            "were misread (then name them in landmarks.json \"wall_tags_misread\") or hang elsewhere at this event (then "
            "name them with the reason in landmark_picks.json \"wall_tags_elsewhere\")" for b in bad], num


def composite_camera_limits(match_id: str) -> dict | None:
    """check_camera limits that differ for a match drawn in a composite layout (COMPOSITE_LIMITS), else None."""
    from . import layout as LAYOUT

    spec = LAYOUT.match_spec(match_id)
    if spec is not None and spec.field_tall:
        field = LAYOUT.FieldMap(spec)
        return dict(fx=tuple(f * field.scale for f in PLAUSIBLE["fx"]),
                    pp_dx_px=PLAUSIBLE["pp_dx_px"] * field.scale, pp_dy_px=PLAUSIBLE["pp_dy_px"] * field.scale,
                    field_view=(field.x_off, 0, field.x_off + field.width, LAYOUT.FIELD_ROWS))
    # "field_rows": the field picture is one of several drawn into the frame, also when the layout is written by hand into match.json (2026txcmp2)
    return dict(COMPOSITE_LIMITS) if spec is not None and (LAYOUT.is_composite(spec) or spec.field_rows) else None


class CalibrationRefused(RuntimeError):
    """A fitted camera failed check_camera; calibration.json was not written (see calibration_refused.json)."""


def check_camera(cam: Camera, residual_rms_px: float | None = None, limits: dict | None = None) -> tuple[list[str], dict]:
    """(problems, numbers). Empty problems = usable; numbers["hard"] lists the ones that make the camera unusable for
    any match (no one-to-one field mapping), the others are plausibility limits for a new fit. Checks: finite parameters; plausible position / focal / aspect /
    principal point (PLAUSIBLE); at least half the carpet inside the field view; the lens polynomial increasing up to the
    largest field angle in view; every field point in view (0.25 m grid on the planes CHECK_HEIGHTS, 0.3 m beyond the
    carpet) maps back to itself through image_to_field within 1 cm, and its 1-px neighbours map to finite points."""
    probs, num, hard = [], {}, []
    vals = np.r_[cam.rvec, cam.tvec, cam.fx, cam.fy, cam.cx, cam.cy, cam.k]
    if not np.isfinite(vals).all():
        return ["camera parameters are not finite"], dict(hard=["camera parameters are not finite"])
    C = cam.center
    lim = PLAUSIBLE if not limits else {**PLAUSIBLE, **limits}
    num.update(camera_m=np.round(C, 3).tolist(), height_m=round(float(C[2]), 2),
               distance_m=round(float(np.hypot(C[0] - G.CENTER_X, C[1] - G.CENTER_Y)), 2), fx=round(cam.fx, 1),
               log_aspect=round(float(np.log(cam.fy / cam.fx)), 4), cx=round(cam.cx, 1), cy=round(cam.cy, 1))
    for key, val in (("height_m", num["height_m"]), ("distance_m", num["distance_m"]), ("fx", num["fx"])):
        lo, hi = lim[key]
        if not lo <= val <= hi:
            probs.append(f"{key} {val} outside the plausible range {lo}-{hi}")
    if abs(num["log_aspect"]) > lim["abs_log_aspect"]:
        probs.append(f"pixel aspect fy/fx {np.exp(num['log_aspect']):.3f} is not square")
    if abs(cam.cx - FRAME_W / 2) > lim["pp_dx_px"] or abs(cam.cy - 270.0) > lim["pp_dy_px"]:
        probs.append(f"principal point ({cam.cx:.0f}, {cam.cy:.0f}) far from the field-view centre (960, 270)")
    if residual_rms_px is not None:
        num["residual_rms_px"] = round(float(residual_rms_px), 3)
        if residual_rms_px > lim["residual_rms_px"]:
            probs.append(f"fit residual RMS {residual_rms_px:.2f} px > {lim['residual_rms_px']} px")
    x0, y0, x1, y1 = lim.get("field_view", FIELD_VIEW)
    m = 0.3
    xs, ys = np.meshgrid(np.arange(-m, FIELD_LENGTH + m + 1e-9, 0.25), np.arange(-m, FIELD_WIDTH + m + 1e-9, 0.25))
    worst_rt, n_bad_nb, vis_floor, max_th = 0.0, 0, None, 0.0
    for h in CHECK_HEIGHTS:
        X = np.c_[xs.ravel(), ys.ravel(), np.full(xs.size, h)]
        Xc = X @ cam.R.T + cam.tvec
        uv = cam.project(X)
        vis = np.isfinite(uv).all(1) & (uv[:, 0] >= x0) & (uv[:, 0] < x1) & (uv[:, 1] >= y0) & (uv[:, 1] < y1)
        if h == 0.0:
            carpet = (X[:, 0] >= 0) & (X[:, 0] <= FIELD_LENGTH) & (X[:, 1] >= 0) & (X[:, 1] <= FIELD_WIDTH)
            vis_floor = float(vis[carpet].mean())
        if not vis.any():
            continue
        th = np.arctan2(np.hypot(Xc[vis, 0], Xc[vis, 1]), Xc[vis, 2])
        max_th = max(max_th, float(th.max()))
        back = cam.to_plane_z(uv[vis], h)
        rt = np.hypot(back[:, 0] - X[vis, 0], back[:, 1] - X[vis, 1])
        rt = np.where(np.isfinite(rt), rt, np.inf)
        worst_rt = max(worst_rt, float(rt.max()))
        for d in ([1.0, 0.0], [0.0, 1.0], [-1.0, 0.0], [0.0, -1.0]):
            nb = cam.to_plane_z(uv[vis] + d, h)
            n_bad_nb += int((~np.isfinite(nb).all(1)).sum())
    num.update(field_visible_share=None if vis_floor is None else round(vis_floor, 3),
               max_field_angle_deg=round(float(np.degrees(max_th)), 2), round_trip_max_m=round(worst_rt, 4)
               if np.isfinite(worst_rt) else "inf", nonfinite_neighbours=n_bad_nb)
    if vis_floor is not None and vis_floor < lim["min_field_visible"]:
        probs.append(f"only {vis_floor:.0%} of the carpet is inside the field view")
    # pixel scan: every pixel of the field view (4 px grid) whose ray meets a check plane within 1 m of the carpet must
    # have 1-px neighbours that meet it too (detections sit anywhere in the image, the tracker differentiates there)
    u, v = np.meshgrid(np.arange(x0, x1, 4.0), np.arange(y0, y1, 4.0))
    uvg = np.c_[u.ravel(), v.ravel()]
    n_px_bad = 0
    for h in CHECK_HEIGHTS:
        g = cam.to_plane_z(uvg, h)
        near = np.isfinite(g).all(1) & (g[:, 0] > -1) & (g[:, 0] < FIELD_LENGTH + 1) & (g[:, 1] > -1) & \
            (g[:, 1] < FIELD_WIDTH + 1)
        for d in ([1.0, 0.0], [0.0, 1.0], [-1.0, 0.0], [0.0, -1.0]):
            nb = cam.to_plane_z(uvg[near] + d, h)
            n_px_bad += int((~np.isfinite(nb).all(1)).sum())
    n_bad_nb += n_px_bad
    num["nonfinite_neighbours"] = n_bad_nb
    t = np.linspace(0.0, max(max_th, 1e-3) + LENS_MARGIN_RAD, 400)
    dtd = np.diff(_kb_distort(t, cam.k))
    if (dtd <= 0).any():
        t_turn = float(t[np.argmax(dtd <= 0)])
        num["lens_turns_at_deg"] = round(float(np.degrees(t_turn)), 2)
        hard.append(f"lens polynomial turns back at {np.degrees(t_turn):.1f} deg, inside the field's "
                     f"{np.degrees(max_th):.1f} deg: part of the field has no unique ray (k = {np.round(cam.k, 3).tolist()})")
    if not np.isfinite(worst_rt) or worst_rt > 0.01:
        hard.append(f"field points do not map back to themselves (worst {worst_rt:.3g} m): image_to_field is not the "
                     f"inverse of the projection over the field")
    if n_bad_nb:
        hard.append(f"{n_bad_nb} field pixels have a 1-px neighbour that maps to no field point (NaN)")
    num["hard"] = hard   # the camera cannot be used at all (tracking would get NaN positions / costs)
    return hard + probs, num


# ============================================================================ robots-on-the-field check
# check_camera cannot tell a camera that sits in the wrong part of the distance / height / zoom valley: such a fit has
# plausible numbers, a small residual and maps the field one to one, yet puts the floor several feet off (the nine old
# 2026onwat fits with the camera at 15-18 m instead of 26 m and the old 2026onwin_qm24 fit at 23.5 m instead of 34 m
# all pass check_camera). The robots are evidence that needs no truth: mapped to the floor with the camera, the places
# where robots were confidently detected during a match must lie on the carpet, keep off the end walls and the far
# guardrail by about half a robot, cover the field's width, and start with red robots at the red end and blue at
# the blue end. The limits were set on 2026-12-14 from the raw detections of the 752 matches on the site with the
# calibrations they use; the measured range behind each limit is given next to it (experiment 39,
# data/work/exp39_camera_check_20261214/RESULTS.md).
ROBOT_CHECK = dict(
    min_conf=0.7,          # detections this confident: people, carts and field parts rarely are
    cell_px=16,            # detections are reduced to the image cells (this size) they fell in ...
    min_cell_n=12,         # ... a cell counts when at least this many detections fell in it (every analysis frame) ...
    min_cells=100,         # ... and with fewer cells than this the match is not judged (site: 159 to 621 cells)
    wall_m=0.35,           # a cell this close to an end wall or the far guardrail (or beyond) is where no robot centre
    near_beyond_m=0.10,    # can be; at the near guardrail only beyond it by this much (bumper points there sit low)
    max_wall_share=0.02,   # share of such cells (site: at most 0.014; old Waterloo fits 0.028 to 0.148)
    pct=(2.0, 98.0),       # the robots' extent along x and y: these percentiles of the cells' floor points
    span_x_m=(10.0, 15.45),  # extent along the 16.54 m field (site: 11.41 to 15.24; old Waterloo fits 15.39 to 19.13)
    span_y_m=(4.6, 7.4),   # extent across the 8.07 m field (site: 5.05 to 7.01; old Windsor fit 3.97)
    start_s=3.0,           # first seconds of the match used for the alliance ends
    start_margin_m=1.0,    # both alliances must start this far inside the wrong half to call the ends swapped
)


def check_robots_on_field(cam: Camera, uv, conf=None, red=None, frame=None, fps: float = 30.0) -> tuple[list[str], dict]:
    """(problems, numbers) for a camera against one match's robot detections: uv (N,2) bumper points in the pixel frame
    of the camera (standard layout), conf (N,), red (N,) bool = red-alliance class, frame (N,) analysis frame (only
    the first ROBOT_CHECK["start_s"] seconds after the smallest one matter). Pass match-time detections only. Empty
    problems = the robots are where robots can be. numbers["judged"] is False when there are too few confident
    detections to say anything (problems is empty then too)."""
    lim = ROBOT_CHECK
    BUMPER_H = CHECK_HEIGHTS[1]   # the plane the tracker maps bumper points to (track.BUMPER_H)
    uv = np.atleast_2d(np.asarray(uv, float)).reshape(-1, 2)
    keep = np.isfinite(uv).all(1)
    if conf is not None:
        keep &= np.asarray(conf, float) >= lim["min_conf"]
    uv = uv[keep]
    # where robots have been, not for how long: one point per image cell with enough confident detections. A robot on
    # a cart or a sign at the frame edge that stands in one spot all match is then one cell among the few hundred the
    # moving robots visit (2026onham qm9 / qm10: 15-17 % of the confident detections sit on one object at the right
    # frame edge, 3.8 m beyond the blue wall), and a stray detection is no cell at all.
    c = lim["cell_px"]
    key = np.floor(uv[:, 0] / c).astype(np.int64) * 100000 + np.floor(uv[:, 1] / c).astype(np.int64)
    _, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    cells = (np.c_[np.bincount(inv, uv[:, 0]) / cnt, np.bincount(inv, uv[:, 1]) / cnt][cnt >= lim["min_cell_n"]]
             if len(uv) else np.zeros((0, 2)))
    num: dict = dict(detections=int(len(uv)), cells=int(len(cells)), judged=bool(len(cells) >= lim["min_cells"]),
                     limits={k: (list(v) if isinstance(v, tuple) else v) for k, v in lim.items()})
    if not num["judged"]:
        num["note"] = (f"robots confidently detected in only {len(cells)} image cells (fewer than {lim['min_cells']}): "
                       f"not judged")
        return [], num
    g = cam.to_plane_z(cells, BUMPER_H)
    x, y = g[:, 0], g[:, 1]
    ok = np.isfinite(x) & np.isfinite(y)
    w = lim["wall_m"]
    if cam.center[1] >= G.CENTER_Y:   # the usual side (every Ontario camera): far guardrail y = 0, near y = FIELD_WIDTH
        at_wall = ~ok | (x < w) | (x > FIELD_LENGTH - w) | (y < w) | (y > FIELD_WIDTH + lim["near_beyond_m"])
    else:   # a camera on the other long side (2026 Championship): the guardrails' roles swap
        at_wall = ~ok | (x < w) | (x > FIELD_LENGTH - w) | (y > FIELD_WIDTH - w) | (y < -lim["near_beyond_m"])
        num["camera_side"] = "other (y < field centre): far guardrail y = FIELD_WIDTH"
    num["wall_share"] = round(float(at_wall.mean()), 4)
    probs = []
    if at_wall.mean() > lim["max_wall_share"]:
        probs.append(f"{at_wall.mean():.1%} of the places robots were detected map onto or beyond a wall (within "
                     f"{w} m of an end wall or the far guardrail, or past the near guardrail; limit "
                     f"{lim['max_wall_share']:.0%})")
    if ok.sum() >= 2:
        x_lo, x_hi = (float(v) for v in np.percentile(x[ok], lim["pct"]))
        y_lo, y_hi = (float(v) for v in np.percentile(y[ok], lim["pct"]))
        num.update(x_extent_m=[round(x_lo, 2), round(x_hi, 2)], y_extent_m=[round(y_lo, 2), round(y_hi, 2)],
                   span_x_m=round(x_hi - x_lo, 2), span_y_m=round(y_hi - y_lo, 2))
        for name, span, (lo, hi), size in (("along", x_hi - x_lo, lim["span_x_m"], FIELD_LENGTH),
                                           ("across", y_hi - y_lo, lim["span_y_m"], FIELD_WIDTH)):
            if not lo <= span <= hi:
                probs.append(f"the robots cover {span:.2f} m {name} the {size:.2f} m field (every match seen is "
                             f"between {lo} and {hi} m): the floor is scaled wrongly")
    if red is not None and frame is not None and len(uv):
        red = np.asarray(red, bool)[keep]
        fr = np.asarray(frame, float)[keep]
        first = fr <= np.nanmin(fr) + lim["start_s"] * fps
        xs = cam.to_plane_z(uv[first], BUMPER_H)[:, 0]
        ends = {}
        for name, sel in (("red", red[first]), ("blue", ~red[first])):
            v = xs[sel & np.isfinite(xs)]
            if len(v) >= 20:
                ends[name] = round(float(np.median(v)), 2)
        num["start_median_x_m"] = ends
        # WPILib blue origin: the blue wall is x = 0, the red wall x = FIELD_LENGTH. Both alliances must sit in the
        # wrong half by more than start_margin_m (one colour alone can be a misread start: 2026onwel_qm5)
        mid, sm = FIELD_LENGTH / 2, lim["start_margin_m"]
        if "red" in ends and "blue" in ends and ends["red"] < mid - sm and ends["blue"] > mid + sm:
            probs.append(f"at match start the red robots map to x {ends['red']} m and the blue robots to x "
                         f"{ends['blue']} m: the field ends are swapped")
    return probs, num


# ============================================================================ same camera as the event's other fits
# A broadcast camera stays on its mount for an event: it pans, tilts and zooms, it does not walk. A new fit whose camera
# centre is far from the event's accepted fits is therefore wrong, or they are; either way a person has to look. Good
# fits of one camera scatter along the line of sight (the 14 first fits of 2026onwin: up to 2.05 m apart at 29-31 m
# from the field centre, yet within a few inches of each other on the floor); the wrong ones seen so far sit 9 to
# 11 m from the right place (old 2026onwat fits, old 2026onwin_qm24 fit).
EVENT_CAMERA = dict(max_move_m=3.0, max_move_share=0.15)   # allowed: the larger of 3 m and 15 % of the camera distance


def check_event_camera(cam: Camera, peers: dict) -> tuple[list[str], dict]:
    """(problems, numbers): cam's centre against the cameras of other fits of the same event (peers: {match: Camera}).
    The nearest peer counts (an event may have more than one camera position). No peers: nothing to say."""
    if not peers:
        return [], dict(peers=0)
    C = cam.center
    d = {m: float(np.linalg.norm(C - p.center)) for m, p in peers.items()}
    near = min(d, key=d.get)
    rng = float(np.hypot(peers[near].center[0] - G.CENTER_X, peers[near].center[1] - G.CENTER_Y))
    limit = max(EVENT_CAMERA["max_move_m"], EVENT_CAMERA["max_move_share"] * rng)
    num = dict(peers=len(peers), nearest=near, moved_m=round(d[near], 2), limit_m=round(limit, 2))
    if d[near] > limit:
        return [f"the camera would be {d[near]:.1f} m from where the event's other fits put it (nearest: {near}; "
                f"limit {limit:.1f} m): a broadcast camera stays on its mount, so this fit or those are wrong"], num
    return [], num


# ============================================================================ verification images
def _poly3d(cam, pts3, img, color, thick=1, closed=False, step=0.05):
    pts3 = np.asarray(pts3, float)
    if closed:
        pts3 = np.vstack([pts3, pts3[:1]])
    dense = []
    for a, b in zip(pts3[:-1], pts3[1:]):
        n = max(2, int(np.linalg.norm(b - a) / step))
        t = np.linspace(0, 1, n)[:, None]
        dense.append(a + (b - a) * t)
    dense = np.vstack(dense)
    uv = cam.project(dense)
    ok = np.isfinite(uv).all(1)
    seg = []
    for p, o in zip(uv, ok):
        if o and -2000 < p[0] < 4000 and -2000 < p[1] < 3000:
            seg.append(p)
        elif seg:
            cv2.polylines(img, [np.round(np.array(seg) * 4).astype(np.int32)], False, color, thick, cv2.LINE_AA, shift=2)
            seg = []
    if len(seg) > 1:
        cv2.polylines(img, [np.round(np.array(seg) * 4).astype(np.int32)], False, color, thick, cv2.LINE_AA, shift=2)


def _box(poly, h):
    poly = np.asarray(poly)
    bot = np.c_[poly, np.zeros(len(poly))]
    top = np.c_[poly, np.full(len(poly), h)]
    return bot, top


def render_overlay(cam, ref, rows, path):
    L, W = FIELD_LENGTH, FIELD_WIDTH
    img = ref.copy()
    grid = img.copy()
    for x in np.arange(0, L + 1e-6, 1.0):
        _poly3d(cam, [[x, 0, 0], [x, W, 0]], grid, (255, 255, 0), 1)
    for y in np.arange(0, W + 1e-6, 1.0):
        _poly3d(cam, [[0, y, 0], [L, y, 0]], grid, (255, 255, 0), 1)
    img = cv2.addWeighted(grid, 0.45, img, 0.55, 0)
    per = [[0, 0, 0], [L, 0, 0], [L, W, 0], [0, W, 0]]
    _poly3d(cam, per, img, (0, 255, 0), 2, closed=True)
    _poly3d(cam, [[p[0], p[1], G.GUARDRAIL_H] for p in per], img, (0, 200, 0), 1, closed=True)
    _poly3d(cam, [[G.CENTER_X, 0, 0], [G.CENTER_X, W, 0]], img, (255, 255, 255), 2)
    for name, (lo, hi) in G.zone_bounds().items():
        for x in (lo, hi):
            if 0 < x < L:
                col = (255, 80, 0) if x < G.CENTER_X else (0, 0, 255)
                _poly3d(cam, [[x, 0, 0], [x, W, 0]], img, col, 1)
    for name, e in G.elements().items():
        col = (255, 120, 0) if e["alliance"] == "blue" else (40, 40, 255)
        if "trench" in name:
            col = (200, 200, 200)
        bot, top = _box(e["poly"], e["h"])
        _poly3d(cam, bot, img, col, 1, closed=True)
        if not any(k in name for k in G.LOW):
            _poly3d(cam, top, img, col, 1, closed=True)
            for a, b in zip(bot, top):
                _poly3d(cam, [a, b], img, col, 1)
    for x, y, h in G.POSTS:
        _poly3d(cam, [[x, y, 0], [x, y, h]], img, (0, 255, 255), 1)
    for tid in G.TAGS:
        c = G.tag_corners(tid)
        _poly3d(cam, [c["tl"], c["tr"], c["br"], c["bl"]], img, (255, 0, 255), 1, closed=True, step=0.01)
    for r in rows:
        u, v = r["uv"]
        pu, pv = r["projected_uv"]
        col = (0, 165, 255) if r["kind"].startswith("check") else (0, 255, 0)
        cv2.circle(img, (int(round(u)), int(round(v))), 2 if "line" in r["kind"] else 3, col, 1, cv2.LINE_AA)
        if np.isfinite(pu):
            cv2.drawMarker(img, (int(round(pu)), int(round(pv))), (0, 0, 255), cv2.MARKER_CROSS, 5, 1)
    cv2.putText(img, "green o = fitted landmark, orange o = check-only landmark, red + = model projection; cyan = 1 m floor grid",
                (10, 530), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imwrite(str(path), img)
    big = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    return img, big


def warp_topdown(cam, ref, ppm=50, margin=0.5, height=0.0):
    """Top-down floor image; columns run x from L+margin (left) to -margin (right), rows y from -margin."""
    L, W = FIELD_LENGTH, FIELD_WIDTH
    xs = np.linspace(L + margin, -margin, int((L + 2 * margin) * ppm))
    ys = np.linspace(-margin, W + margin, int((W + 2 * margin) * ppm))
    X, Y = np.meshgrid(xs, ys)
    P = np.c_[X.ravel(), Y.ravel(), np.full(X.size, height)]
    uv = cam.project(P).reshape(X.shape + (2,)).astype(np.float32)
    uv = np.nan_to_num(uv, nan=-1)
    top = cv2.remap(ref, uv[..., 0], uv[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    return top, (L + margin, -margin, W + margin, -margin)


def render_topdown(cam, ref, path, rows=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    top, extent = warp_topdown(cam, ref)
    fig, ax = plt.subplots(figsize=(16, 8.6), dpi=110)
    ax.imshow(cv2.cvtColor(top, cv2.COLOR_BGR2RGB), extent=extent, origin="upper", zorder=0)
    draw_field(ax, carpet=False, alpha=0.35, lw=1.0)
    for e in G.elements().values():
        from matplotlib.patches import Polygon
        ax.add_patch(Polygon(e["poly"], closed=True, fill=False, ec="yellow", lw=0.8, zorder=9))
    if rows:
        for r in rows:
            if r["xyz"][2] == 0.0 and "heldout_m" in r:
                ax.plot(r["xyz"][0], r["xyz"][1], ".", color="lime", ms=3, zorder=10)
    ax.set_title("Field view warped to the floor plane (z = 0) with official REBUILT outlines; "
                 "objects above the floor (hubs, people, walls) smear away from the camera")
    ax.grid(True, color="w", alpha=0.25, lw=0.5)
    ax.set_xticks(np.arange(0, 17, 1))
    ax.set_yticks(np.arange(0, 9, 1))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def render_diagram(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(14, 7.5), dpi=110)
    draw_field(ax)
    ax.set_title("REBUILT field (WPILib blue-origin metres), oriented as seen from the qm31 field camera")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ============================================================================ stability check
def stability_check(match_id: str, cam: Camera, n_windows: int = 6):
    """Detect the hub AprilTags in short windows across the video and report drift of their
    centres relative to the calibration's projection."""
    from .field_landmarks import detect_tags
    from .config import work_dir

    npy = work_dir(match_id, "field") / "samples_step30.npy"
    if not npy.exists():   # field_landmarks.build_auto keeps no frame samples; its tags.json has the drift per tag
        tp = work_dir(match_id, "field") / "tags.json"
        tags = json.loads(tp.read_text()) if tp.exists() else {}
        return dict(note="no samples_step30.npy (build_auto); per-tag early-minus-late corner drift from tags.json",
                    tag_early_minus_late_px={k: v.get("early_minus_late_px") for k, v in tags.items()},
                    tag_corner_std_px={k: v.get("corner_std_px") for k, v in tags.items()})
    frames = np.load(npy)
    idx = np.array_split(np.arange(len(frames)), n_windows)
    out = []
    for w in idx:
        det = detect_tags(frames[w], scales=(3,))
        cents = {}
        for tid, t in det.items():
            if tid not in G.TAGS:
                continue
            c = np.mean([t["tl"], t["tr"], t["br"], t["bl"]], axis=0)
            pr = cam.project(G.tag_corners(tid)["c"][None])[0]
            cents[str(tid)] = dict(centre_px=c.round(2).tolist(), minus_model_px=(c - pr).round(2).tolist())
        out.append(dict(frames=[int(w[0] * 30), int(w[-1] * 30)], tags=cents))
    # guardrail top rails (image edges, far from the hubs): trace on early and late medians
    from .field_landmarks import TRACE_SPECS, trace_line
    n = len(frames)
    early = np.median(frames[: n // 3], axis=0).astype(np.uint8)
    late = np.median(frames[2 * n // 3:], axis=0).astype(np.uint8)
    rails = {}
    for name in ("far_rail_top", "near_rail_top", "center_line"):
        spec = TRACE_SPECS.get(match_id, {}).get(name)
        if not spec:
            continue
        _, mode, samples, hint, half, mc = spec[:6]
        a = {tuple(np.round(p, 0))[0 if mode != "bright_col" else 1]: p for p in trace_line(early, mode, samples, hint, half, mc)}
        b = {tuple(np.round(p, 0))[0 if mode != "bright_col" else 1]: p for p in trace_line(late, mode, samples, hint, half, mc)}
        k = 1 if mode != "bright_col" else 0
        d = np.array([b[s][k] - a[s][k] for s in a if s in b])
        if len(d):
            rails[name] = dict(n=int(len(d)), median_shift_px=float(np.median(d)), max_abs_shift_px=float(np.abs(d).max()))
    return dict(hub_tags_by_window=out, rails_late_minus_early=rails)


# ============================================================================ reuse for another match
REUSE_MAX_TAG_PX = 2.0     # hub AprilTag centres must lie this close to the reused model's projection ...
REUSE_MAX_SHIFT_PX = 1.0   # ... and the field image must not have shifted more than this (phase correlation)
REUSE_MIN_TAG_FRAMES = 3   # a tag seen in fewer sampled frames is reported but not judged (one stray detection of a
                           # tag 250 px off refused 2026onham_qm14, whose camera had not moved)


def reuse_calibration(match_id: str, from_match: str, step: int = 30) -> dict:
    """Reuse another match's calibration (same fixed camera) after checking it on THIS match's video:
    hub AprilTags detected on every `step`-th field frame (median centre per tag) against the model's projection,
    and the global image shift of an early median frame against the source match's reference image. Writes
    data/out/<match>/calibration.json (a copy with `reused_from` and `reuse_check`) and calibration_overlay.png
    (the model drawn on a frame of this match, to be looked at). Raises if the check fails: then pick landmarks
    and fit this camera position (see README)."""
    meas = reuse_measure(match_id, step=step)
    check = reuse_check(meas, from_match)
    return reuse_apply(match_id, meas, check)


PLATE_ALIKE, PLATE_MIN, PLATE_SIDE, PLATE_APART = 0.8, 6, 2, 40      # plates(): a place counts when it looks this much alike; so many of them, so many on each half; px between two
PLATE_HALF, PLATE_REACH = (38, 28), 10      # px: half the cut-out, and how far off it is looked for


def plates(cam, ref: np.ndarray, med: np.ndarray) -> dict[str, dict]:
    """How far the field's tags have moved from one median picture (ref, of the match whose fit cam is) to another (med), without reading them: the surroundings of every tag
    that cam puts into the picture are cut out of ref and looked for in med. {tag: {"moved_px": [dx, dy], "alike"}}; a place that somebody stands in front of is not alike."""
    a, b = (cv2.cvtColor(x[:540], cv2.COLOR_BGR2GRAY) for x in (ref, med))
    (w, h), r, out, at = PLATE_HALF, PLATE_REACH, {}, []

    def part(v) -> float:      # the top of the parabola through three neighbours
        return 0.0 if len(v) < 3 or v[0] - 2 * v[1] + v[2] == 0 else float((v[0] - v[2]) / (2 * (v[0] - 2 * v[1] + v[2])))
    for tid in sorted(G.TAGS):
        u, v = cam.project(G.tag_corners(tid)["c"][None])[0]
        if not (np.isfinite([u, v]).all() and w + r <= u < a.shape[1] - w - r and h + r <= v < a.shape[0] - h - r):
            continue
        x, y = int(round(u)), int(round(v))
        if any(np.hypot(x - p, y - q) < PLATE_APART for p, q in at):
            continue
        cut = a[y - h:y + h, x - w:x + w]
        if cut.std() < 8:
            continue
        m = cv2.matchTemplate(b[y - h - r:y + h + r, x - w - r:x + w + r], cut, cv2.TM_CCOEFF_NORMED)
        _, best, _, (i, j) = cv2.minMaxLoc(m)
        at.append((x, y))
        out[str(tid)] = {"at_px": [x, y], "moved_px": [round(i - r + part(m[j, max(i - 1, 0):i + 2].tolist()), 2), round(j - r + part(m[max(j - 1, 0):j + 2, i].tolist()), 2)],
                         "alike": round(float(best), 2)}
    return out


def plates_moved(P: dict[str, dict], width: int = 1920) -> float | None:
    """The largest move of plates() in px, None when too few places are alike to say anything."""
    got = [p for p in P.values() if p["alike"] >= PLATE_ALIKE]
    left = sum(p["at_px"][0] < width / 2 for p in got)
    if len(got) < PLATE_MIN or min(left, len(got) - left) < PLATE_SIDE:
        return None
    return max(float(np.hypot(*p["moved_px"])) for p in got)


SHIFT_MAX_FRAMES = 40      # match-time frames (evenly spread) in the median used for the image-shift test


def match_period(match_id: str) -> tuple[int, int] | None:
    """(match_start, match_end) analysis frames from overlay_summary.json, or None when the overlay stage has not run
    or found no match period."""
    p = out_dir(match_id) / "overlay_summary.json"
    if not p.exists():
        return None
    ev = (json.loads(p.read_text()) or {}).get("events") or {}
    if ev.get("match_start") is None or ev.get("match_end") is None:
        return None
    return max(0, int(ev["match_start"])), int(ev["match_end"])


@TM.part("reading the video, looking for the tags")
def reuse_measure(match_id: str, step: int = 30) -> dict:
    """The part of the reuse check that reads THIS match's video (one pass): per hub AprilTag the centres detected
    on every `step`-th field frame, and the median image for the image-shift test. Independent of the source
    calibration, so one measurement can be checked against several candidate calibrations (reuse_check).

    The shift median (key `early_median`, name kept for the saved batch measurements) is taken over match time
    (match_start..match_end from the overlay stage, up to SHIFT_MAX_FRAMES sampled frames spread evenly): broadcasts
    often open on the stands with the camera tilted up and only aim at the field for the match (2026onwat qm1-31:
    tags within 0.3 px of the model but a 250 px "shift" against the first seconds of video). Without a match period
    (no overlay summary) it falls back to the first 12 sampled frames, as before; `shift_frames` says which."""
    from .field_landmarks import detect_tags
    from .video import iter_frames

    per = match_period(match_id)
    every = 1
    if per is not None:
        n_in = max(1, (per[1] - per[0]) // step)
        every = max(1, -(-n_in // SHIFT_MAX_FRAMES))
    cents: dict[int, list] = {}
    early, in_match = [], []
    n = k = 0
    for i, fr in iter_frames(match_id, step=step):
        f = fr[:540]
        for tid, t in detect_tags(f[None], scales=(3,)).items():
            if tid in G.TAGS:
                cents.setdefault(tid, []).append(np.mean([t["tl"], t["tr"], t["br"], t["bl"]], axis=0))
        if n < 12:
            early.append(f.copy())
        if per is not None and per[0] <= i < per[1]:
            if k % every == 0:
                in_match.append(f.copy())
            k += 1
        n += 1
    TM.mark("median picture")
    if in_match:
        med = np.median(np.array(in_match), axis=0).astype(np.uint8)
        src = f"match time: {len(in_match)} frames from analysis frames {per[0]}-{per[1]}"
    else:
        med = np.median(np.array(early), axis=0).astype(np.uint8)
        src = "video start: first 12 sampled frames (no match period from the overlay stage)"
    return dict(match_id=match_id, step=step, frames_sampled=n,
                tag_centres={int(t): np.array(v) for t, v in sorted(cents.items())}, early_median=med,
                shift_frames=src)


def looked_at(match_id: str) -> bool:
    """Has somebody looked at this match's camera fit (of the first one, when it is a copy)? A fit by hand, or an automatic one that was approved; not one
    that only the fit rule passed, nor one that waits for its review."""
    root, way = match_id, set()
    while root not in way:      # a copy may come from a copy: what counts is the first fit
        way.add(root)
        p = calibration_path(root)
        if not p.exists():
            return False
        root = json.loads(p.read_text()).get("reused_from") or root
    b = out_dir(root) / "calibration_batch.json"
    if not b.exists():
        return True
    d = json.loads(b.read_text()) or {}
    return not d.get("needs_review") and not d.get("approved_by_rule")


def reuse_check(meas: dict, from_match: str) -> dict:
    """Check one measurement (reuse_measure) against another match's calibration: hub tag centres (median per tag)
    against the model's projection, and the global image shift of the match-time median frame (reuse_measure)
    against the source match's reference_field.png (a median over the source video: whole video for hand fits,
    match time for batch automatic fits). Returns the reuse_check dict (passed = within REUSE_MAX_TAG_PX /
    _SHIFT_PX). The shift test applies whatever the phase-correlation response: a weak peak can only refuse a reuse
    (an automatic fit, flagged for review, follows), never pass one that the tag test refuses."""
    cam = load_calibration(from_match).camera
    tags = {}
    for tid, v in sorted(meas["tag_centres"].items()):
        c = np.median(np.array(v), axis=0)
        pr = cam.project(G.tag_corners(tid)["c"][None])[0]
        tags[str(tid)] = dict(n_frames=len(v), centre_px=c.round(2).tolist(), minus_model_px=(c - pr).round(2).tolist())
        if len(v) < REUSE_MIN_TAG_FRAMES:
            tags[str(tid)]["ignored"] = f"seen in fewer than {REUSE_MIN_TAG_FRAMES} sampled frames"
    med = meas["early_median"]
    ref = cv2.imread(str(out_dir(from_match) / "reference_field.png"))
    shift = None
    if ref is not None:
        a = cv2.cvtColor(ref[:540], cv2.COLOR_BGR2GRAY).astype(np.float32)
        b = cv2.cvtColor(med, cv2.COLOR_BGR2GRAY).astype(np.float32)
        (dx, dy), resp = cv2.phaseCorrelate(a, b, cv2.createHanningWindow(a.shape[::-1], cv2.CV_32F))
        shift = dict(dx_px=round(dx, 3), dy_px=round(dy, 3), response=round(resp, 3))
    judged = [t for t in tags.values() if "ignored" not in t]
    worst = max((float(np.hypot(*t["minus_model_px"])) for t in judged), default=None)
    ok = (worst is not None and worst <= REUSE_MAX_TAG_PX and len(judged) >= 2 and
          (shift is None or np.hypot(shift["dx_px"], shift["dy_px"]) <= REUSE_MAX_SHIFT_PX))
    extra = {}
    if not judged and ref is not None and offseason_match(meas.get("match_id") or ""):      # a broadcast whose tags are too small to be read (2026cc): the same limits on the places of the tags
        places = plates(cam, ref, med)
        far = plates_moved(places)
        seen = looked_at(from_match)      # two pictures alike say that the camera stood still, nothing of the fit: a wrong one would go from match to match
        ok = seen and far is not None and far <= REUSE_MAX_TAG_PX and np.hypot(shift["dx_px"], shift["dy_px"]) <= REUSE_MAX_SHIFT_PX
        extra["without_tags"] = {"source_looked_at": seen, "why": "no hub tag was read; the surroundings of the tags in both median pictures are compared instead", "worst_moved_px": None if far is None else round(far, 2),
                                 "places": places}
    hard = check_camera(cam, limits=composite_camera_limits(from_match))[1].get("hard") or []
    if hard:   # a source camera that cannot map the field is never copied (2026onwat_qm52 -> qm53-57)
        ok = False
        extra["source_camera_unusable"] = hard
    return dict(**extra, from_match=from_match, frames_sampled=meas["frames_sampled"], step=meas["step"], hub_tags=tags,
                worst_tag_error_px=worst, image_shift_vs_source_reference=shift,
                shift_measured_on=meas.get("shift_frames", "video start: first 12 sampled frames"), passed=bool(ok),
                limits=dict(max_tag_px=REUSE_MAX_TAG_PX, max_shift_px=REUSE_MAX_SHIFT_PX,
                            min_tag_frames=REUSE_MIN_TAG_FRAMES),
                overlay="calibration_overlay.png: the reused model drawn on an early median frame of this match")


def reuse_apply(match_id: str, meas: dict, check: dict) -> dict:
    """Write the outcome of reuse_check for this match: calibration_overlay.png (the source model drawn on this
    match's early median frame); if passed, calibration.json (a copy of the source's with `reused_from` and
    `reuse_check`), else calibration_reuse_check.json and a RuntimeError."""
    from_match = check["from_match"]
    cam = load_calibration(from_match).camera
    med = meas["early_median"]
    ok = check["passed"]
    od = out_dir(match_id)
    render_overlay(cam, med, [], od / "calibration_overlay.png")
    print(json.dumps({k: check[k] for k in ("worst_tag_error_px", "image_shift_vs_source_reference", "passed")}))
    if not ok:
        (od / "calibration_reuse_check.json").write_text(json.dumps(check, indent=1))
        raise RuntimeError(f"calibration of {from_match} does not fit {match_id} (see {od / 'calibration_reuse_check.json'}"
                           f" and calibration_overlay.png); calibrate this camera position: pick landmarks, then "
                           f"uv run python -m frc_vision_scout.field --match {match_id}")
    d = json.loads(calibration_path(from_match).read_text())
    d["reused_from"] = from_match
    d["reuse_check"] = check
    write_atomic(calibration_path(match_id), json.dumps(d, indent=1, default=float))
    return check


def ensure_calibration(match_id: str) -> bool:
    """If calibration.json is missing and match.json names `calibration_from`, reuse (and check) that one."""
    from .config import load_match_info

    if calibration_path(match_id).exists():
        return True
    src = load_match_info(match_id).get("calibration_from")
    if not src:
        return False
    print(f"[calibration] reusing {src}'s calibration for {match_id} (match.json calibration_from); checking ...",
          flush=True)
    reuse_calibration(match_id, src)
    return True


def compared_lines(match_id: str) -> tuple[str, ...]:
    """Field lines that were only compared, not fitted, in a match's camera fit: a guardrail that bows at an event lies on no camera that fits
    the tags. A fit that starts from this one must leave them out too (28 Dec 2026: sixteen fits of one event had taken such a rail in again)."""
    c = json.loads(calibration_path(match_id).read_text())
    end = " (check only)"
    return tuple(sorted(g[:-len(end)] for g in (c.get("fit_summary") or {}).get("checks_not_in_fit") or {} if g.endswith(end) and g[:-len(end)] in G.LINES))


# ============================================================================ CLI
@TM.part("solving the camera")
def run(match_id: str, landmarks: Path | None = None, loo: bool = True):
    from .layout import FieldMap, match_spec

    od = out_dir(match_id)
    meta, pts_all, lines_all = load_landmarks(match_id, landmarks)
    pts = [p for p in pts_all if not p["check_only"]]
    lines = [l for l in lines_all if not l["check_only"]]
    cam_init = Camera.from_dict(meta["camera_init"]) if meta.get("camera_init") else None
    prior = FIT_PRIORS.get(meta.get("fit_prior"))   # None (no key: older landmarks.json): AUTO_PRIOR
    pin = meta.get("pin")
    cam, free, prob, pts2, lines2, rejected = fit(pts, lines, cam_init=cam_init, prior=prior, pin=pin,
                                                 scale=FieldMap(match_spec(match_id)).scale)
    if not sum(prob.nl):
        # 2026-12-06 (2026onsca_qm4): no guardrail / floor / centre-line sample in the fit (the automatic traces found
        # none along a wrong starting camera) left the camera undetermined and evaluate() crashed with "need at least
        # one array to concatenate". Refuse cleanly instead; nothing is written.
        raise CalibrationRefused(f"{match_id}: calibration refused: no line samples in the fit (guardrail tops, floor "
                                 f"edge, centre line); {len(rejected)} of {len(pts)} point landmarks rejected")
    rows = evaluate(cam, free, prob, pts2, lines2, loo=loo)
    checks = evaluate_checks(cam, [p for p in pts_all if p["check_only"]], [l for l in lines_all if l["check_only"]])
    summ = summarize(rows)
    summ["checks_not_in_fit"] = summarize(checks)["by_group"]
    summ["n_fit_point_landmarks"] = len(pts2)
    summ["n_fit_line_samples"] = int(sum(prob.nl))
    rows = rows + checks
    TM.mark("drawing the check pictures")
    ref = cv2.imread(str(od / meta.get("reference_image", "reference_field.png")))
    full = np.zeros((1080, FRAME_W, 3), np.uint8)
    full[:ref.shape[0], :ref.shape[1]] = ref
    img, _ = render_overlay(cam, ref, rows, od / "calibration_overlay.png")
    render_topdown(cam, full, od / "calibration_topdown.png", rows)
    render_diagram(od / "field_diagram.png")
    TM.mark("does the camera stand still (reads the video)")
    stab = stability_check(match_id, cam)
    TM.mark("checks and files of the fit")
    cal = dict(
        match_id=match_id,
        coordinate_system="WPILib blue origin (m): origin = blue alliance wall, blue drivers' right-hand corner "
                          "(far-right field corner in this camera view); +x toward red wall; +y toward the camera "
                          "(far guardrail y=0 = scoring-table side); z up",
        image_size=[FRAME_W, ref.shape[0]], pixel_frame="full-frame pixels of the 1920x1080 video (field view rows 0-539)",
        camera=cam.to_dict(),
        field=dict(length_m=FIELD_LENGTH, width_m=FIELD_WIDTH, zones=G.zone_bounds()),
        sources=G.SOURCES,
        fit_summary=summ,
        rejected_point_landmarks=rejected,
        rejected_line_samples={l["line"]: l["rejected"] for l in lines2 if l["rejected"]},
        stability=stab,
        landmarks=rows,
    )
    limits = composite_camera_limits(match_id)
    problems, numbers = check_camera(cam, (summ["all"].get("residual_px") or {}).get("rms"), limits)
    if limits:
        numbers["limits_changed"] = limits
    wall_problems, numbers["walls"] = check_walls(cam, pts_all, ref, meta.get("wall_tags_misread") or (),
                                                  meta.get("wall_tags_elsewhere"), match_id.split("_")[0], bool(pin))
    if odd := numbers["walls"].get("tags_elsewhere"):
        print(f"{match_id}: wall tags named as hanging elsewhere at {odd['event']}, {'left out' if odd['left_out'] else 'NOT left out'}: "
              + "; ".join(f"{t} ({v['reason']})" for t, v in odd["tags"].items()), flush=True)
    problems = problems + wall_problems
    cal["camera_check"] = dict(problems=problems, **numbers)
    if pin:
        cal["pinned_to"] = {k: v for k, v in pin.items()}
    if problems:
        # refused: calibration.json is not written; the fit and the overlay stay for a person to look at
        (od / "calibration_refused.json").write_text(json.dumps(cal, indent=1, default=float))
        raise CalibrationRefused(f"{match_id}: calibration refused: " + "; ".join(problems) +
                                 f" (fit kept in {od / 'calibration_refused.json'}, look at calibration_overlay.png)")
    write_atomic(calibration_path(match_id), json.dumps(cal, indent=1, default=float))
    print(json.dumps({k: summ[k] for k in ("all", "far_half(y<W/2)", "near_half(y>=W/2)")}, indent=1))
    print("camera", json.dumps(cam.to_dict()))
    return cal


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--match", default=DEFAULT_MATCH_ID)
    ap.add_argument("--landmarks", type=Path, default=None)
    ap.add_argument("--no-loo", action="store_true")
    ap.add_argument("--reuse-from", default=None, metavar="MATCH",
                    help="reuse MATCH's calibration (same fixed camera) after checking it on this match's video")
    a = ap.parse_args()
    if a.reuse_from:
        reuse_calibration(a.match, a.reuse_from)
        return
    run(a.match, a.landmarks, loo=not a.no_loo)


if __name__ == "__main__":
    main()
