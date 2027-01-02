"""Shot detection, step 2: 3D ballistic fits of image tracks, anchored at a robot.

A ball in free flight follows X(tau) = A + V tau + 0.5 g tau^2 e_z (drag ignored: foam balls over
< 2 s; see shots.py for the effect). Every observation i (pixel -> camera ray d_i from the camera
centre C) requires X(tau_i) - C to be parallel to d_i:  Q_i (X(tau_i) - C) = 0,  Q_i = I - d_i d_i^T.
For a fixed launch time this is LINEAR in the unknowns, so each hypothesis is a tiny weighted linear
least-squares problem (residuals scaled by focal/depth = pixels).

Robot-anchored hypothesis (robot r, launch frame fL): A = (x_r(fL) + dx, y_r(fL) + dy, z0), unknowns
theta = (dx, dy, z0, Vx, Vy, Vz) with Gaussian priors dx,dy ~ N(0, SIG_XY), z0 ~ N(Z0_MU, SIG_Z0)
(the shooter sits somewhere on the robot, at some height). fL is searched on a frame grid before the
first observation. The cost is chi^2 = sum (pixel residual / SIG_PX)^2 + prior terms.

Floor hypothesis (a ball rolling on the carpet): X = A + V tau with A_z = V_z = 0 at ball-centre height.
Free hypothesis (any ballistic object, no anchor): A, V free (6 unknowns), used for track splitting
and consistency checks.
"""
from __future__ import annotations

import numpy as np

from ... import config as cfg

G = -9.81
BALL_R = 0.075
SIG_PX = 2.0          # px, observation noise
SIG_XY = 0.40         # m, shooter offset from the tracked robot centre (+ track error)
Z0_MU, SIG_Z0 = 0.65, 0.30
SIG_HUB = 0.35        # m, hub-pass constraint (the opening is 1.19 m square)
FL_MAX = 50           # frames: launch at most this long before the first observation


class RayModel:
    """Precomputes rays for pixels with the calibration camera."""

    def __init__(self, cal):
        self.cam = cal.camera
        self.C = self.cam.center.astype(float)
        self.f = 0.5 * (self.cam.fx + self.cam.fy)

    def rays(self, uv):
        return self.cam.rays(np.asarray(uv, float))

    def project(self, X):
        return self.cam.project(np.asarray(X, float))


def _proj_rows(d):
    """(n,3) unit rays -> (n,3,3) projectors I - d d^T."""
    return np.eye(3)[None] - d[:, :, None] * d[:, None, :]


def fit_free(d, tau, C, f, w=None):
    """Unanchored ballistic fit. d (n,3) rays, tau (n,) s. Returns (A, V, rms_px, X (n,3))."""
    n = len(d)
    Q = _proj_rows(d)
    if w is None:
        w = np.ones(n)
    M = np.zeros((n, 3, 6))
    M[:, :, :3] = Q
    M[:, :, 3:] = Q * tau[:, None, None]
    # Q (A + V tau + 0.5 g tau^2 ez - C) = 0  ->  Q A + Q V tau = Q (C - 0.5 g tau^2 ez)
    b = np.einsum("nij,nj->ni", Q, C[None] - np.outer(0.5 * G * tau ** 2, [0, 0, 1]))
    for _ in range(2):
        Mw = (M * w[:, None, None]).reshape(-1, 6)
        bw = (b * w[:, None]).reshape(-1)
        sol, *_ = np.linalg.lstsq(Mw, bw, rcond=None)
        A, V = sol[:3], sol[3:]
        X = A + np.outer(tau, V) + np.outer(0.5 * G * tau ** 2, [0, 0, 1])
        depth = np.maximum(np.linalg.norm(X - C, axis=1), 1.0)
        w = f / depth
    r = np.einsum("nij,nj->ni", Q, X - C) * w[:, None]
    rms = float(np.sqrt((r ** 2).sum(1).mean()))
    return A, V, rms, X


def fit_floor(d, tau, C, f):
    """Rolling-on-the-floor fit: z = BALL_R, constant horizontal velocity. Returns rms_px."""
    Q = _proj_rows(d)
    n = len(d)
    M = np.zeros((n, 3, 4))
    M[:, :, 0] = Q[:, :, 0]
    M[:, :, 1] = Q[:, :, 1]
    M[:, :, 2] = Q[:, :, 0] * tau[:, None]
    M[:, :, 3] = Q[:, :, 1] * tau[:, None]
    b = np.einsum("nij,nj->ni", Q, C[None] - np.array([0, 0, BALL_R])[None])
    # depth weights from the floor intersection of each ray
    t = (BALL_R - C[2]) / np.where(np.abs(d[:, 2]) > 1e-6, d[:, 2], -1e-6)
    t = np.where(t > 0, t, 60.0)
    w = f / np.clip(t, 1.0, 60.0)
    sol, *_ = np.linalg.lstsq((M * w[:, None, None]).reshape(-1, 4), (b * w[:, None]).reshape(-1), rcond=None)
    X = np.c_[sol[0] + sol[2] * tau, sol[1] + sol[3] * tau, np.full(n, BALL_R)]
    r = np.einsum("nij,nj->ni", Q, X - C) * w[:, None]
    return float(np.sqrt((r ** 2).sum(1).mean())), X


def fit_anchored(d, frames, C, f, robot_xy_at, fl_grid, hub=None, tau_h=None, prior=None):
    """Robot-anchored fits over a grid of launch frames.

    d (n,3) rays; frames (n,) int; robot_xy_at(fL array) -> (G,2) robot centre at each launch frame
    (NaN = unknown). Returns dict with the best hypothesis: chi2, rms_px, fL, theta, X (n,3), A, V.
    With hub=(x, y, z) and tau_h (array of flight times, s): additionally require the trajectory to pass
    the hub point at one of those times after launch (soft, SIG_HUB m per axis); the grid is then
    every (fL, tau_h) pair. Comparing chi2 with and without this constraint tests "aimed at the hub".
    prior = (sig_xy, z0_mu, sig_z0) overrides the launch-point prior (used for human players).
    """
    sig_xy, z0_mu, sig_z0 = prior if prior is not None else (SIG_XY, Z0_MU, SIG_Z0)
    fl_grid = np.asarray(fl_grid)
    xy = robot_xy_at(fl_grid)                             # (G,2)
    ok = np.isfinite(xy).all(1)
    if not ok.any():
        return None
    fl_grid, xy = fl_grid[ok], xy[ok]
    if hub is not None:
        th_grid = np.asarray(tau_h, float)
        fl_grid = np.repeat(fl_grid, len(th_grid))
        xy = np.repeat(xy, len(th_grid), axis=0)
        th_grid = np.tile(th_grid, len(fl_grid) // len(th_grid))
    Gn = len(fl_grid)
    n = len(d)
    Q = _proj_rows(d)                                     # (n,3,3)
    tau = (frames[None, :] - fl_grid[:, None]) / cfg.FPS      # (G,n)
    # unknown theta = (dx, dy, z0, Vx, Vy, Vz); X_i = R + [dx,dy,z0] + V tau_i + 0.5 g tau_i^2 ez, R=(x,y,0)
    M = np.zeros((Gn, n, 3, 6))
    M[:, :, :, :3] = Q[None]
    M[:, :, :, 3:] = Q[None] * tau[:, :, None, None]
    R = np.zeros((Gn, 3))
    R[:, :2] = xy
    rhs_pt = C[None, None, :] - R[:, None, :] - (0.5 * G * tau ** 2)[:, :, None] * np.array([0, 0, 1.0])
    b = np.einsum("nij,gnj->gni", Q, rhs_pt)              # (G,n,3)
    # depth weights: start with distance from camera to the robot at 1.5 m height
    dep0 = np.linalg.norm(np.c_[xy, np.full(Gn, 1.5)] - C, axis=1)
    w = np.repeat((f / dep0 / SIG_PX)[:, None], n, axis=1)  # (G,n)
    prior_rows = np.zeros((3, 6))
    prior_rows[0, 0] = 1 / sig_xy
    prior_rows[1, 1] = 1 / sig_xy
    prior_rows[2, 2] = 1 / sig_z0
    prior_b = np.array([0.0, 0.0, z0_mu / sig_z0])
    P_rows = np.broadcast_to(prior_rows, (Gn, 3, 6))
    P_b = np.broadcast_to(prior_b, (Gn, 3))
    if hub is not None:
        # R + th[:3] + V tau_h + 0.5 g tau_h^2 ez = H
        Hr = np.zeros((Gn, 3, 6))
        Hr[:, :, :3] = np.eye(3)
        Hr[:, :, 3:] = np.eye(3)[None] * th_grid[:, None, None]
        Hb = np.asarray(hub, float)[None] - R - (0.5 * G * th_grid ** 2)[:, None] * np.array([0, 0, 1.0])
        P_rows = np.concatenate([P_rows, Hr / SIG_HUB], axis=1)
        P_b = np.concatenate([P_b, Hb / SIG_HUB], axis=1)
    for it in range(2):
        Mw = (M * w[:, :, None, None]).reshape(Gn, 3 * n, 6)
        bw = (b * w[:, :, None]).reshape(Gn, 3 * n)
        Mw = np.concatenate([Mw, P_rows], axis=1)
        bw = np.concatenate([bw, P_b], axis=1)
        AtA = np.einsum("gki,gkj->gij", Mw, Mw) + 1e-9 * np.eye(6)
        Atb = np.einsum("gki,gk->gi", Mw, bw)
        th = np.linalg.solve(AtA, Atb[:, :, None])[:, :, 0]  # (G,6)
        A = R + th[:, :3]
        X = A[:, None, :] + th[:, None, 3:] * tau[:, :, None] + (0.5 * G * tau ** 2)[:, :, None] * np.array([0, 0, 1.0])
        if it == 0:
            dep = np.maximum(np.linalg.norm(X - C, axis=2), 1.0)
            w = f / dep / SIG_PX
    e = np.einsum("gki,gi->gk", Mw, th) - bw
    res = np.einsum("gk,gk->g", e, e)
    # pixel residual part only
    r_img = np.einsum("nij,gnj->gni", Q, X - C) * (w * SIG_PX)[:, :, None]
    rms = np.sqrt((r_img ** 2).sum(2).mean(1))
    k = int(np.argmin(res))
    out = dict(chi2=float(res[k]), rms_px=float(rms[k]), fL=int(fl_grid[k]), theta=th[k], A=A[k], V=th[k, 3:],
               X=X[k])
    if hub is not None:
        out["tau_h"] = float(th_grid[k])
    return out


def trajectory(A, V, tau):
    tau = np.asarray(tau, float)
    return A + np.outer(tau, V) + np.outer(0.5 * G * tau ** 2, [0, 0, 1.0])


def crossing_time(A, V, z, descending=True):
    """Time (s) after launch when the trajectory crosses height z (descending branch). None if never."""
    a, b, c = 0.5 * G, V[2], A[2] - z
    disc = b * b - 4 * a * c
    if disc < 0:
        return None
    r1 = (-b - np.sqrt(disc)) / (2 * a)
    r2 = (-b + np.sqrt(disc)) / (2 * a)
    t = max(r1, r2) if descending else min(r1, r2)
    return float(t) if t > 0 else None
