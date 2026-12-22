"""orient95: cameras, square-footprint fits and small helpers of experiment 95 (numpy only).

Angles are degrees in the field frame (x along the field from the blue wall, y toward the main camera). "mod 90" = chassis angle to within a quarter turn."""
import math
import numpy as np

Z_TOP, Z_BOT, Z_C = 0.167, 0.04, 0.10
SIDE = 0.87                     # typical bumper outer side, m (real profiles 0.82-0.89; simulated 0.79-0.91)
M_FT = 3.28084


def rodrigues(r):
    r = np.asarray(r, float).reshape(3); th = np.linalg.norm(r)
    if th < 1e-12: return np.eye(3)
    k = r / th; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K


class Cam:
    """field camera (Kannala-Brandt, full-frame pixels) or an alliance camera (pin-hole with k1 k2, or the render's own KB), always in broadcast pixels"""

    def __init__(self, d, off=(0., 0.)):
        self.off = np.asarray(off, float); self.R = rodrigues(d["rvec"]); self.t = np.asarray(d["tvec"], float).reshape(3)
        if "K" in d:
            K = np.asarray(d["K"], float); self.fx, self.fy, self.cx, self.cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]; self.k, self.kb = np.r_[np.asarray(d["dist"], float).ravel()[:2]], False
        else:
            self.fx, self.fy, self.cx, self.cy = (float(d[a]) for a in ("fx", "fy", "cx", "cy")); self.k, self.kb = np.asarray(d.get("k", [0, 0, 0]), float), True
        self.C = -self.R.T @ self.t
        # radius table: undistorted slope r -> distorted slope (monotone part only)
        r = np.linspace(0, 6 if self.kb else 2.5, 6000)
        th = np.arctan(r); q = self._poly(th if self.kb else r) ; dd = np.diff(q); n = len(q) if (dd > 0).all() else int(np.argmax(dd <= 0))
        self.r, self.q = r[:n + 0], q[:n + 0]

    def _poly(self, a):
        s, p = np.ones_like(a), np.ones_like(a)
        for c in self.k: p = p * a * a; s = s + c * p
        return a * s

    def project(self, X):
        """(..., 3) field points -> (..., 2) broadcast pixels; nan behind the camera or past the lens model"""
        X = np.asarray(X, float); P = X @ self.R.T + self.t; z = P[..., 2]
        with np.errstate(all="ignore"):
            a, b = P[..., 0] / z, P[..., 1] / z; r = np.hypot(a, b); s = np.interp(r, self.r, self.q, right=np.nan) / np.maximum(r, 1e-9)
        uv = np.stack([self.fx * a * s + self.cx + self.off[0], self.fy * b * s + self.cy + self.off[1]], -1); uv[~(z > .05)] = np.nan
        return uv

    def to_plane(self, uv, z):
        uv = np.asarray(uv, float); x, y = (uv[..., 0] - self.off[0] - self.cx) / self.fx, (uv[..., 1] - self.off[1] - self.cy) / self.fy; q = np.hypot(x, y)
        r = np.interp(q, self.q, self.r, right=np.nan); s = np.where(q > 1e-9, r / np.maximum(q, 1e-9), 1.)
        d = np.stack([x * s, y * s, np.ones_like(x)], -1) @ self.R
        with np.errstate(all="ignore"): t = (z - self.C[2]) / d[..., 2]
        p = self.C + t[..., None] * d; p[~(t > 0)] = np.nan
        return p[..., :2]


def wrap90(a): return (np.asarray(a, float) + 45.) % 90. - 45.
def wrap180(a): return (np.asarray(a, float) + 180.) % 360. - 180.


ANG = np.arange(0, 360, 3.)             # tested headings
CORN = np.radians([45., -45., -135., 135.])   # FL FR BR BL from the heading


def square_fit(cam, uv, w, side=SIDE, dsig=3., iters=4, chunk=2000, z=Z_TOP, xy0=None, xsig=None):
    """Fit a level square of known side to the four marked corners in the PICTURE. uv (n, 4, 2), w (n, 4) weights 0..1.
    For every tested heading the best floor position is found (Gauss-Newton), corner order as the model gives it (clockwise), so cost (n, 120) keeps the model's own quarter-turn choice;
    folding it over the four quarter turns gives the mod-90 cost. cost = robust mean squared pixel distance / (dsig^2), with dsig scaled by the robot's size in the picture.
    -> dict cost (n, 120), xy (n, 120, 2), size_px (n,)"""
    n = len(uv); h = side / 2 * math.sqrt(2); a = np.radians(ANG); D = np.stack([np.cos(a[:, None] + CORN), np.sin(a[:, None] + CORN)], -1) * h   # (120, 4, 2)
    C, XY, S = [], [], []
    for s in range(0, n, chunk):
        q, wt = uv[s:s + chunk], w[s:s + chunk]; c0 = np.nanmean(cam.to_plane(q, z), 1) if xy0 is None else xy0[s:s + chunk]; m = len(q)
        # start from the picture centre of the corners put on the floor: steadier than the mean of the floor points
        c1 = cam.to_plane(q.mean(1), z); c0 = np.where(np.isfinite(c1), c1, c0); xy = np.repeat(c0[:, None], len(a), 1)
        ex = cam.project(np.concatenate([c0 + [0.5, 0], np.full((m, 1), z)], 1)) - cam.project(np.concatenate([c0 - [0.5, 0], np.full((m, 1), z)], 1))
        ey = cam.project(np.concatenate([c0 + [0, 0.5], np.full((m, 1), z)], 1)) - cam.project(np.concatenate([c0 - [0, 0.5], np.full((m, 1), z)], 1))
        ppm = np.maximum(np.hypot(*ex.T), np.hypot(*ey.T)); sg = np.maximum(dsig, .03 * ppm)
        for it in range(iters + 1):
            P = np.concatenate([xy[:, :, None] + D[None], np.full((m, len(a), 4, 1), z)], -1); p = cam.project(P); e = q[:, None] - p                                  # (m, 120, 4, 2)
            r2 = (e ** 2).sum(-1) / sg[:, None, None] ** 2; rw = wt[:, None] / (1 + r2 / 9.)
            if it == iters: break
            J = np.stack([cam.project(P + [.02, 0, 0]) - p, cam.project(P + [0, .02, 0]) - p], -1) / .02
            A = np.einsum("nakij,nak,nakil->najl", J, rw, J) + 1e-6 * np.eye(2); b = np.einsum("nakij,nak,naki->naj", J, rw, e)
            A = np.nan_to_num(A) + 1e-6 * np.eye(2); b = np.nan_to_num(b); d = np.linalg.solve(A, b[..., None])[..., 0]; nd = np.linalg.norm(d, axis=-1, keepdims=True); xy = xy + d * np.minimum(1, .5 / np.maximum(nd, 1e-9))
        c = (wt[:, None] * 9. * np.log1p(r2 / 9.)).sum(-1) / np.maximum(wt.sum(1), 1e-6)[:, None]
        if xsig is not None and xy0 is not None: c = c + ((xy - xy0[s:s + chunk][:, None]) ** 2).sum(-1) / xsig ** 2
        C.append(np.where(np.isfinite(c), c, 99.)); XY.append(xy); S.append(ppm)
    return dict(cost=np.concatenate(C), xy=np.concatenate(XY), ppm=np.concatenate(S))


def fold90(cost): return cost.reshape(len(cost), 4, -1).min(1)          # (n, 30): 0, 3 .. 87 deg


def best90(c30):
    """sub-step minimum of a mod-90 cost: angle, cost, sigma-like width (deg), margin to the opposite angle"""
    n = len(c30); k = c30.argmin(1); i = np.arange(n); a, b, c = c30[i, (k - 1) % 30], c30[i, k], c30[i, (k + 1) % 30]; den = a - 2 * b + c
    d = np.where(den > 1e-9, .5 * (a - c) / np.maximum(den, 1e-9), 0); curv = np.maximum(den / 9., 1e-6)
    far = np.stack([c30[i, (k + j) % 30] for j in range(5, 26)], 1).min(1)          # best other angle at least 15 deg away
    return (3 * (k + np.clip(d, -.5, .5))) % 90, b, 1 / np.sqrt(curv), far - b


def iou(A, B):
    x0 = np.maximum(A[:, None, 0], B[None, :, 0]); y0 = np.maximum(A[:, None, 1], B[None, :, 1]); x1 = np.minimum(A[:, None, 2], B[None, :, 2]); y1 = np.minimum(A[:, None, 3], B[None, :, 3])
    I = np.clip(x1 - x0, 0, None) * np.clip(y1 - y0, 0, None); a = (A[:, 2] - A[:, 0]) * (A[:, 3] - A[:, 1]); b = (B[:, 2] - B[:, 0]) * (B[:, 3] - B[:, 1])
    return I / np.maximum(a[:, None] + b[None] - I, 1e-9)
