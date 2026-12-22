"""band95: chassis angle from the bumper's colour alone (no trained model). The two or so bumper faces a camera sees are drawn for every tested angle and nearby floor position,
and the drawing that covers most bumper-coloured pixels and fewest others wins. Works in the picture, so also for the low alliance cameras (experiment 27 worked on the floor)."""
import numpy as np, cv2
from orient95 import *
T30 = np.arange(0, 90, 3.)


def weights(crop, al, lam=.45):
    """+ on bumper colour, 0 on white (numbers), - elsewhere"""
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV); h, s, v = hsv[..., 0].astype(int), hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    if al == "red": c = ((h <= 7) | (h >= 168)) & (s >= 105) & (v >= 45)
    else: c = (h >= 98) & (h <= 128) & (s >= 95) & (v >= 35)
    wh = (s < 70) & (v > 150)
    return np.where(c, 1 - lam, np.where(wh, 0., -lam)).astype(np.float32), c


MASKS = [(450, 905, 1470, 1080), (20, 960, 240, 1022), (1680, 960, 1900, 1022), (290, 955, 362, 1022), (1558, 955, 1632, 1022), (0, 536, 1920, 546), (952, 536, 968, 1080)]   # graphics over the alliance views


def _score(S, w0, cam, base, O, th, side, zt, zb, org, sc, U):
    """O (m, 2) floor offsets, th (m,) angles -> score sum and drawn area of the camera-facing faces, both (m,)"""
    H = len(S) - 1; a = np.radians(th)[:, None] + np.radians([45., 135., 225., 315.]); P = base + O[:, None] + np.stack([np.cos(a), np.sin(a)], -1) * side / math.sqrt(2)
    Z = lambda z: (cam.project(np.concatenate([P, np.full((len(P), 4, 1), z)], -1)) - org) * sc
    top, bot = Z(zt), Z(zb); sm, ar = np.zeros(len(P), np.float32), np.zeros(len(P), np.float32)
    for i in range(4):
        j = (i + 1) % 4; n = np.radians(th + 90 * (i + 1)); mid = (P[:, i] + P[:, j]) / 2
        see = np.cos(n) * (cam.C[0] - mid[:, 0]) + np.sin(n) * (cam.C[1] - mid[:, 1]) > 0
        if not see.any(): continue
        A, B, a2, b2 = top[see, i], top[see, j], bot[see, i], bot[see, j]
        with np.errstate(all="ignore"):
            t = (U - A[:, :1]) / (B[:, :1] - A[:, :1]); vt = A[:, 1:] + t * (B[:, 1:] - A[:, 1:]); t2 = (U - a2[:, :1]) / (b2[:, :1] - a2[:, :1]); vb = a2[:, 1:] + t2 * (b2[:, 1:] - a2[:, 1:])
            ok = (t >= 0) & (t <= 1) & (t2 >= 0) & (t2 <= 1)
        it, ib = (np.clip(np.nan_to_num(np.rint(q)), 0, H).astype(np.int32) for q in (vt, vb)); u = np.broadcast_to(U.astype(int), it.shape)
        sm[see] += np.where(ok, S[ib, u] - S[it, u], 0).sum(1); ar[see] += np.where(ok, vb - vt, 0).sum(1)
    return sm, ar


def band_fit(img, cam, al, xy, side=SIDE, reach=.45, clip=(0, 0, 1920, 1080), off=(0, 0), zt=Z_TOP, zb=Z_BOT, masks=(), prior=.35, dbg=False):
    """img: broadcast picture (or a part whose top-left is `off`), xy: floor position to start from; prior: how far (m, one sigma) the robot may be from it.
    -> dict score (30,) for 0, 3 .. 87 deg (1 = every drawn bumper pixel has the bumper's colour), xy (30, 2), npx, cov, hid; or None"""
    X = np.array([xy[0], xy[1], .1]); vd = X - cam.C; e = vd[:2] / np.linalg.norm(vd[:2]); sd = np.array([-e[1], e[0]])
    p0 = cam.project(X); pr = cam.project(np.r_[X[:2] + .5 * sd, .1]) - cam.project(np.r_[X[:2] - .5 * sd, .1])
    if not np.isfinite(p0).all() or not np.isfinite(pr).all(): return None
    ppm = np.hypot(*pr); r = ppm * (.72 + reach)
    x0, x1 = int(max(clip[0], p0[0] - r)), int(min(clip[2], p0[0] + r)); y0, y1 = int(max(clip[1], p0[1] - .75 * r)), int(min(clip[3], p0[1] + .75 * r))
    if x1 - x0 < 12 or y1 - y0 < 8: return None
    sc = min(1., 80. / ppm); crop = img[y0 - off[1]:y1 - off[1], x0 - off[0]:x1 - off[0]]; g = np.zeros(crop.shape[:2], np.uint8)
    for a, b, c, d in masks:
        if a < x1 and c > x0 and b < y1 and d > y0: g[max(0, b - y0):max(0, d - y0), max(0, a - x0):max(0, c - x0)] = 1
    if sc < 1: crop = cv2.resize(crop, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA); g = cv2.resize(g, (crop.shape[1], crop.shape[0]), interpolation=cv2.INTER_NEAREST)
    w, c = weights(crop, al); w[g > 0] = 0; c &= g == 0; H, W = w.shape; npx = int(c.sum())
    if npx < 25: return None
    S = np.zeros((H + 1, W), np.float32); np.cumsum(w, 0, out=S[1:]); G = np.zeros((H + 1, W), np.float32); np.cumsum(g, 0, out=G[1:])
    dv = abs((cam.project(np.r_[X[:2] + .2 * e, .1]) - cam.project(np.r_[X[:2] - .2 * e, .1]))[1]) / .4; org = np.array([x0, y0]); U = np.arange(0, W, 2) + .5
    sa, sl = max(.10, 2.4 / (ppm * sc)), min(.3, max(.14, 2.4 / max(dv * sc, 1e-3))); run = lambda o, t: _score(S, w, cam, X[:2], o @ np.stack([sd, e]), t, side, zt, zb, org, sc, U)
    pen = lambda o: 1 - .12 * (o ** 2).sum(-1) / prior ** 2
    n1, n2 = int(reach / sa), int(reach / sl); g1, g2 = np.arange(-n1, n1 + 1) * sa, np.arange(-n2, n2 + 1) * sl; o = np.stack(np.meshgrid(g1, g2, indexing="ij"), -1).reshape(-1, 2); th = np.arange(0, 90, 6.)
    OO, TT = np.repeat(o[None], 15, 0).reshape(-1, 2), np.repeat(th, len(o)); sm, ar = run(OO, TT); A = np.median(ar[ar > 0]) if (ar > 0).any() else 1.
    q = (np.where(sm > 0, sm * pen(OO), sm)).reshape(15, -1); k = q.argmax(1); best = o[k]                                         # best offset for each coarse angle
    d1, d2 = np.meshgrid(np.array([-.5, 0, .5]) * sa, np.array([-.5, 0, .5]) * sl, indexing="ij"); fine = np.stack([d1, d2], -1).reshape(-1, 2)
    near = np.stack([best, np.roll(best, -1, 0)], 1); st = np.concatenate([np.repeat(best[:, None], 2, 1), near], 1).reshape(15, 4, 2)   # even angle: own; odd angle: own and next
    O2 = (np.stack([st[:, [0, 0]], st[:, [2, 3]]], 1).reshape(30, 2, 1, 2) + fine).reshape(30, -1, 2); T2 = np.repeat(T30, O2.shape[1]); sm, ar = run(O2.reshape(-1, 2), T2); o2 = O2.reshape(-1, 2)
    v = np.where(sm > 0, sm * pen(o2), sm).reshape(30, -1); k = v.argmax(1); i = np.arange(30); s = v[i, k] / (.55 * A); b = O2[i, k]
    j = int(s.argmax()); z = np.zeros(1); hid, _ = _score(G, None, cam, X[:2], b[j:j + 1] @ np.stack([sd, e]), T30[j:j + 1], side, zt, zb, org, sc, U)
    out = dict(score=s, xy=X[:2] + b @ np.stack([sd, e]), npx=npx / sc ** 2, ppm=ppm, hid=float(hid[0] / A))
    if dbg: out.update(crop=crop, mask=c, origin=(x0, y0), sc=sc)
    return out
