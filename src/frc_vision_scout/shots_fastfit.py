"""Faster, equivalent versions of the shots stage's hot spots (numpy on the CPU, optionally torch on a GPU).

On by default since 2026-12-13 (experiment 25: every shots and fuel output byte-identical to the original code on
53 matches; see docs/pipeline.md "Shots speed settings"):
    FRC_SHOTS_FAST unset / empty  DEFAULT: fit, batch, link, prefetch, cc, pipe, mpool, fitpool
    FRC_SHOTS_FAST=0 (or off)     the original code (one tracklet at a time, Python loops), for checks
    FRC_SHOTS_FAST=1 (or "all")   every fast path below except blobs (the same set as DEFAULT today)
    FRC_SHOTS_FAST=fit,link       a comma list of: fit, batch, link, prefetch, cc, pipe, mpool, fitpool, blobs
    (`frc-vision-scout shots --fast OPTS` / `python -m frc_vision_scout.shots --fast OPTS` set the variable)
    FRC_SHOTS_DEVICE=cuda         torch device for the batched fits and the blob masks (unset: numpy on the CPU;
                                  "torch-cpu" runs the torch code on the CPU, for testing)
    FRC_SHOTS_FIT_THREADS=4       threads of "fitpool"
    FRC_SHOTS_MASK_THREADS=4      frames masked at once by "mpool"
  fit    every robot-anchored fit (shots_fit.fit_anchored, incl. the hub-constrained fits of classify) goes through
         _solve_batch: the same weighted least-squares problem, two depth-weight iterations and grid argmin, but the
         normal equations are built from per-point sums with Q = I - d d^T written out (no (G, 3n, 6) design
         matrix, no einsum), and all launch hypotheses of a tracklet are solved in one stacked call.
  batch  (implies fit) shots.extract collects the tracklets of the whole match first and fits all of them in
         stacked batches of equal length (fit_points_many) instead of one tracklet at a time.
  cc     the connected-component list of each frame is filtered by area with arrays (same values).
  blobs  (only when named) with FRC_SHOTS_DEVICE set: the moving-yellow masks of shots_detect.detect_blobs on that torch device
         (shots_gpu.py; bit-identical masks, connected components stay on the CPU); no effect without a device.
         Measured on the PC it is no faster than OpenCV (the per-frame CPU work around it dominates), so off in "1".
  link   shots_detect.Linker: the triplet search and the search for a pending chain to continue use arrays instead
         of Python loops (same elementwise arithmetic, same candidates, same tie-breaking; chains identical on qm31).
  prefetch  shots_detect.detect_blobs decodes the video in a background thread (the same OpenCV frames), so decoding
         overlaps the image processing and linking.
  pipe   the yellow masks, temporal background and connected components of detect_blobs run in a second background
         thread, up to 256 frames ahead, while the caller links (the same operations in the same order).
  mpool  the per-frame mask and component steps of detect_blobs run for MASK_THREADS frames at once, each OpenCV
         call single-threaded (the OpenCV thread count is restored afterwards); the same values per frame.
  fitpool  the stacked solves of the batched fits (fit_anchored_many, fit_anchored_hub_many) run in FIT_THREADS threads;
         every solve is the same chunk of tracklets as without it, so the numbers are the same (numpy only).
Equivalence: link, cc, prefetch, pipe, mpool and fitpool do exactly the original operations. fit and batch use the same
model and arithmetic up to floating-point summation order (relative differences ~1e-8 in chi2 on qm31), so a grid
argmin or an acceptance threshold could only flip on an exact near-tie; none did on the 53 matches checked in
experiment 25. Measurements: data/work/gpuport/results.txt, data/work/exp25_shots_speed_20261213/.
"""
from __future__ import annotations

import os
import queue
import threading

import numpy as np

from . import config as cfg
from . import native

_OPTS = ("fit", "batch", "link", "prefetch", "cc", "pipe", "mpool", "fitpool", "blobs")
_ALL = ("fit", "batch", "link", "prefetch", "cc", "pipe", "mpool", "fitpool")   # what 1 / all turns on ("blobs" only when named)
DEFAULT = _ALL             # FRC_SHOTS_FAST unset or empty: these (outputs byte-identical to the original code, exp. 25)
_ROW_POINTS = 400_000      # rows x points per stacked solve (memory ~ 100 bytes each)
_ROW_POINTS_GPU = int(os.environ.get("FRC_SHOTS_GPU_ROWPOINTS", 4_000_000))   # per GPU solve (~2 kB each in VRAM)
FIT_THREADS = int(os.environ.get("FRC_SHOTS_FIT_THREADS", 4))                 # "fitpool": threads for the stacked fits
MASK_THREADS = int(os.environ.get("FRC_SHOTS_MASK_THREADS", 4))               # "mpool": frames masked at once
# (kept here, not in shots_detect: shots_report.json lists every upper-case number of shots_detect as a parameter)


def enabled(opt: str) -> bool:
    """True when FRC_SHOTS_FAST turns on the fast path `opt` (read at call time). Unset or empty = DEFAULT;
    0 / off = none (the original code)."""
    v = os.environ.get("FRC_SHOTS_FAST", "").strip().lower()
    if not v:
        return opt in DEFAULT
    if v in ("0", "no", "off", "false"):
        return False
    if v in ("1", "all", "yes", "on", "true"):
        return opt in _ALL
    parts = {p.strip() for p in v.split(",") if p.strip()}
    unknown = parts - set(_OPTS)
    if unknown:
        raise ValueError(f"FRC_SHOTS_FAST: unknown option(s) {sorted(unknown)}; use 1/all or a list of {_OPTS}")
    if opt == "fit" and "batch" in parts:
        return True
    return opt in parts


_PAIRS = ((0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2))


def prefetch(it, depth=32):
    """Run iterator `it` (e.g. video.iter_frames: OpenCV decodes without the GIL) in a thread, `depth` items ahead."""
    q: queue.Queue = queue.Queue(maxsize=depth)
    END = object()
    stop = threading.Event()   # set when the consumer stops early (error): the thread then ends and closes `it`

    def put(x):
        while not stop.is_set():
            try:
                q.put(x, timeout=0.2)
                return True
            except queue.Full:
                pass
        return False

    def run():
        try:
            for x in it:
                if not put(x):
                    break
        except BaseException as e:   # pragma: no cover - re-raised in the consumer
            put(e)
        finally:
            close = getattr(it, "close", None)
            if close is not None:
                close()               # runs the finally blocks of a generator `it` (e.g. the mpool clean-up)
        put(END)

    th = threading.Thread(target=run, daemon=True)
    th.start()
    try:
        while True:
            x = q.get()
            if x is END:
                break
            if isinstance(x, BaseException):
                raise x
            yield x
    finally:
        stop.set()


def _map(fn, jobs, dev=None):
    """fn over jobs, results in job order. With the "fitpool" fast path (numpy only) the jobs run in FIT_THREADS
    threads, at most 2 * FIT_THREADS ahead of the caller (numpy releases the GIL in its array loops). Each job is the
    same stacked solve either way, so the results are the same."""
    if dev is not None or not enabled("fitpool") or len(jobs) < 2 or FIT_THREADS < 2:
        yield from map(fn, jobs)
        return
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=FIT_THREADS) as ex:
        pend: deque = deque()
        for job in jobs:
            pend.append(ex.submit(fn, job))
            if len(pend) >= 2 * FIT_THREADS:
                yield pend.popleft().result()
        while pend:
            yield pend.popleft().result()


def _lo(i, j):
    return (i, j) if i >= j else (j, i)


def _chol_solve6(M, b, sqrt=np.sqrt, stack=np.stack):
    """Solve M x = b for stacks of symmetric positive definite 6x6 systems, elementwise over the stack.
    M: {(i, j): array} holding at least the lower triangle i >= j; b (..., 6). Returns x (..., 6).
    sqrt / stack: torch.sqrt / torch.stack for torch tensors."""
    n = 6
    L = {}
    for j in range(n):
        acc = M[(j, j)]
        for k in range(j):
            acc = acc - L[(j, k)] * L[(j, k)]
        L[(j, j)] = sqrt(acc)
        inv = 1.0 / L[(j, j)]
        for i in range(j + 1, n):
            acc = M[(i, j)]
            for k in range(j):
                acc = acc - L[(i, k)] * L[(j, k)]
            L[(i, j)] = acc * inv
    y = []
    for i in range(n):
        acc = b[..., i]
        for k in range(i):
            acc = acc - L[(i, k)] * y[k]
        y.append(acc / L[(i, i)])
    x = [None] * n
    for i in range(n - 1, -1, -1):
        acc = y[i]
        for k in range(i + 1, n):
            acc = acc - L[(k, i)] * x[k]
        x[i] = acc / L[(i, i)]
    return stack(x, -1)


def _solve_batch(d, frames, C, f, fl, xy, priors, hub=None, th_h=None):
    """Stacked robot-anchored fits (the model of shots_fit.fit_anchored).

    d (T,n,3) unit rays and frames (T,n) of T tracklets of equal length n; per tracklet R hypothesis rows:
    fl (T,R) launch frame, xy (T,R,2) robot centre, priors (T,R,3) (sig_xy, z0_mu, sig_z0); optional hub (T,R,3)
    point and th_h (T,R) flight time of the hub-pass constraint.
    Returns th (T,R,6), A (T,R,3), X (T,R,n,3) (None with FRC_NATIVE: see _X_row), res = chi2 (T,R), rms_px (T,R).
    """
    if (lang := native.language()) is not None:
        th, res, rms = native.solve_batch(lang, d, frames, C, f, cfg.FPS, fl, xy, priors, hub, th_h)
        A = th[..., :3].copy()
        A[..., :2] += xy
        return th, A, None, res, rms
    from .shots_fit import G, SIG_HUB, SIG_PX
    T, n, _ = d.shape
    R = fl.shape[1]
    s = 2.0 - (d * d).sum(2)                                         # (T,n): Q^T Q = I - s d d^T (s = 1: unit rays)
    sD = np.stack([s * d[..., a] * d[..., b] for a, b in _PAIRS], axis=2)   # (T,n,6) unique entries of s d d^T
    tau = (frames[:, None, :] - fl[:, :, None]) / cfg.FPS            # (T,R,n)
    hz = 0.5 * G * tau ** 2                                          # gravity drop
    Rp = np.zeros((T, R, 3))
    Rp[..., :2] = xy
    CmR = C - Rp                                                     # (T,R,3)
    dC = d @ C                                                       # (T,n)
    dr = dC[:, None, :] - xy @ d[:, :, :2].transpose(0, 2, 1) - hz * d[:, None, :, 2]   # d_i . (C - R - hz e_z)
    sdr_base = s[:, None, :] * dr
    sig_xy, z0_mu, sig_z0 = priors[..., 0], priors[..., 1], priors[..., 2]
    # prior (and hub-pass) part of the normal equations, upper triangle {(i, j): (T,R) array}
    PtP = {(0, 0): 1 / sig_xy ** 2, (1, 1): 1 / sig_xy ** 2, (2, 2): 1 / sig_z0 ** 2}
    Ptb = np.zeros((T, R, 6))
    Ptb[..., 2] = z0_mu / sig_z0 ** 2
    if hub is not None:
        Hb = hub - Rp
        Hb[..., 2] -= 0.5 * G * th_h ** 2
        k = 1 / SIG_HUB ** 2
        for j in range(3):
            PtP[(j, j)] = PtP.get((j, j), 0.0) + k
            PtP[(3 + j, j)] = k * th_h
            PtP[(3 + j, 3 + j)] = k * th_h ** 2
        Ptb[..., :3] += k * Hb
        Ptb[..., 3:] += k * th_h[..., None] * Hb
    dep0 = np.linalg.norm(np.concatenate([xy, np.full((T, R, 1), 1.5)], axis=2) - C, axis=2)   # (T,R)
    w = np.broadcast_to((f / dep0 / SIG_PX)[..., None], (T, R, n))
    for it in range(2):
        W = w * w
        Wt = W * tau
        Wtt = Wt * tau
        M = {}
        for bi, bj, Wc in ((0, 0, W), (0, 1, Wt), (1, 1, Wtt)):
            sw = Wc.sum(2)
            P = Wc @ sD                                              # (T,R,6): sum_i Wc s d d^T
            for q, (a, b) in enumerate(_PAIRS):                      # block = sum_i Wc (I - s D_i), symmetric
                e = -P[..., q]
                if a == b:
                    e = e + sw
                M[_lo(3 * bi + a, 3 * bj + b)] = e                    # lower-triangle keys
                if a != b:
                    M[_lo(3 * bi + b, 3 * bj + a)] = e
        for key, v in PtP.items():
            M[key] = M[key] + v
        for j in range(6):
            M[(j, j)] = M[(j, j)] + 1e-9
        Atb = np.empty((T, R, 6))
        for bi, Wc in ((0, W), (1, Wt)):
            # sum_i Wc Q^T Q r_i = sum_i Wc r_i - sum_i Wc s (d.r) d_i,  r_i = C - R - hz_i e_z
            sr = Wc.sum(2)[..., None] * CmR
            sr[..., 2] -= (Wc * hz).sum(2)
            Atb[..., 3 * bi:3 * bi + 3] = sr - (Wc * sdr_base) @ d
        Atb += Ptb
        th = _chol_solve6(M, Atb)                                    # (T,R,6)
        A = Rp + th[..., :3]
        X = A[:, :, None, :] + th[:, :, None, 3:] * tau[..., None]
        X[..., 2] += hz
        if it == 0:
            dep = np.maximum(np.linalg.norm(X - C, axis=3), 1.0)
            w = f / dep / SIG_PX
    v = X - C
    dv = (v * d[:, None]).sum(3)
    q2 = (v * v).sum(3) - s[:, None, :] * dv * dv                     # |Q_i (X_i - C)|^2
    W = w * w
    res = (W * q2).sum(2)
    pr = np.stack([th[..., 0] / sig_xy, th[..., 1] / sig_xy, (th[..., 2] - z0_mu) / sig_z0], axis=-1)
    res = res + (pr * pr).sum(2)
    if hub is not None:
        e = (th[..., :3] + th[..., 3:] * th_h[..., None] - Hb) / SIG_HUB
        res = res + (e * e).sum(2)
    rms = np.sqrt((W * (SIG_PX * SIG_PX) * q2).mean(2))
    return th, A, X, res, rms


def _solve_batch_torch(d, frames, C, f, fl, xy, priors, device, hub=None, th_h=None):
    """_solve_batch on a torch device in float64: the same operations as the numpy version.
    Inputs are numpy arrays; returns numpy th (T,R,6), A (T,R,3), res (T,R), rms (T,R) (X is rebuilt on the CPU
    for the chosen rows only, see _X_rows)."""
    import torch
    from .shots_fit import G, SIG_HUB, SIG_PX
    t = (lambda a: torch.as_tensor(np.ascontiguousarray(a), dtype=torch.float64, device=device))
    d, frames, fl, xy, priors, C = t(d), t(frames), t(fl), t(xy), t(priors), t(C)
    if hub is not None:
        hub, th_h = t(hub), t(th_h)
    T, n, _ = d.shape
    R = fl.shape[1]
    s = 2.0 - (d * d).sum(2)
    sD = torch.stack([s * d[..., a] * d[..., b] for a, b in _PAIRS], dim=2)
    tau = (frames[:, None, :] - fl[:, :, None]) / cfg.FPS
    hz = 0.5 * G * tau ** 2
    Rp = torch.zeros((T, R, 3), dtype=torch.float64, device=device)
    Rp[..., :2] = xy
    CmR = C - Rp
    dC = d @ C
    dr = dC[:, None, :] - xy @ d[:, :, :2].transpose(1, 2) - hz * d[:, None, :, 2]
    sdr_base = s[:, None, :] * dr
    sig_xy, z0_mu, sig_z0 = priors[..., 0], priors[..., 1], priors[..., 2]
    PtP = {(0, 0): 1 / sig_xy ** 2, (1, 1): 1 / sig_xy ** 2, (2, 2): 1 / sig_z0 ** 2}
    Ptb = torch.zeros((T, R, 6), dtype=torch.float64, device=device)
    Ptb[..., 2] = z0_mu / sig_z0 ** 2
    if hub is not None:
        Hb = hub - Rp
        Hb[..., 2] -= 0.5 * G * th_h ** 2
        k = 1 / SIG_HUB ** 2
        for j in range(3):
            PtP[(j, j)] = PtP.get((j, j), 0.0) + k
            PtP[(3 + j, j)] = k * th_h
            PtP[(3 + j, 3 + j)] = k * th_h ** 2
        Ptb[..., :3] += k * Hb
        Ptb[..., 3:] += k * th_h[..., None] * Hb
    dep0 = torch.linalg.norm(torch.cat([xy, torch.full((T, R, 1), 1.5, dtype=torch.float64, device=device)], 2) - C,
                             dim=2)
    w = (f / dep0 / SIG_PX)[..., None].expand(T, R, n)
    for it in range(2):
        W = w * w
        Wt = W * tau
        Wtt = Wt * tau
        M = {}
        for bi, bj, Wc in ((0, 0, W), (0, 1, Wt), (1, 1, Wtt)):
            sw = Wc.sum(2)
            P = Wc @ sD
            for q, (a, b) in enumerate(_PAIRS):
                e = -P[..., q]
                if a == b:
                    e = e + sw
                M[_lo(3 * bi + a, 3 * bj + b)] = e
                if a != b:
                    M[_lo(3 * bi + b, 3 * bj + a)] = e
        for key, v in PtP.items():
            M[key] = M[key] + v
        for j in range(6):
            M[(j, j)] = M[(j, j)] + 1e-9
        Atb = torch.empty((T, R, 6), dtype=torch.float64, device=device)
        for bi, Wc in ((0, W), (1, Wt)):
            sr = Wc.sum(2)[..., None] * CmR
            sr[..., 2] -= (Wc * hz).sum(2)
            Atb[..., 3 * bi:3 * bi + 3] = sr - (Wc * sdr_base) @ d
        Atb += Ptb
        th = _chol_solve6(M, Atb, torch.sqrt, torch.stack)
        A = Rp + th[..., :3]
        X = A[:, :, None, :] + th[:, :, None, 3:] * tau[..., None]
        X[..., 2] += hz
        if it == 0:
            dep = torch.clamp(torch.linalg.norm(X - C, dim=3), min=1.0)
            w = f / dep / SIG_PX
    v = X - C
    dv = (v * d[:, None]).sum(3)
    q2 = (v * v).sum(3) - s[:, None, :] * dv * dv
    W = w * w
    res = (W * q2).sum(2)
    pr = torch.stack([th[..., 0] / sig_xy, th[..., 1] / sig_xy, (th[..., 2] - z0_mu) / sig_z0], dim=-1)
    res = res + (pr * pr).sum(2)
    if hub is not None:
        e = (th[..., :3] + th[..., 3:] * th_h[..., None] - Hb) / SIG_HUB
        res = res + (e * e).sum(2)
    rms = torch.sqrt((W * (SIG_PX * SIG_PX) * q2).mean(2))
    return th.cpu().numpy(), A.cpu().numpy(), res.cpu().numpy(), rms.cpu().numpy()


def _device():
    """FRC_SHOTS_DEVICE: torch device for the batched fits (e.g. 'cuda' on the PC's ROCm GPU). Unset / 'cpu' = numpy."""
    v = os.environ.get("FRC_SHOTS_DEVICE", "").strip()
    if v == "torch-cpu":          # the torch code path on the CPU (for testing it without a GPU)
        return "cpu"
    return None if v in ("", "cpu", "numpy") else v


def _rows(fl_grid, xy_fns, priors, hubs=None, tau_h=None):
    """Hypothesis rows of one tracklet: per source the grid rows with a finite robot position (in grid order;
    with a hub, each launch frame repeated over tau_h as fit_anchored does). Returns (segments, fl, xy, pr, hub, th)."""
    from .shots_fit import SIG_XY, SIG_Z0, Z0_MU
    segs, fls, xys, prs, hbs, ths = [], [], [], [], [], []
    start = 0
    for j, (fn, pr) in enumerate(zip(xy_fns, priors)):
        xy = fn(fl_grid)
        ok = np.isfinite(xy).all(1)
        flg, xy = fl_grid[ok], xy[ok]
        if hubs is not None and len(flg):
            th = np.tile(np.asarray(tau_h, float), len(flg))
            flg = np.repeat(flg, len(tau_h))
            xy = np.repeat(xy, len(tau_h), axis=0)
            hbs.append(np.broadcast_to(np.asarray(hubs[j], float), (len(flg), 3)))
            ths.append(th)
        m = len(flg)
        segs.append((start, start + m))
        start += m
        fls.append(flg)
        xys.append(xy.reshape(-1, 2))
        prs.append(np.broadcast_to(np.asarray(pr if pr is not None else (SIG_XY, Z0_MU, SIG_Z0), float), (m, 3)))
    cat = (lambda a: np.concatenate(a) if a else None)
    return segs, np.concatenate(fls), np.concatenate(xys), np.concatenate(prs), cat(hbs), cat(ths)


def _pick(segs, fl, th, A, X, res, rms, th_h=None, frames=None):
    out = []
    for a, b in segs:
        if a == b:
            out.append(None)
            continue
        k = a + int(np.argmin(res[a:b]))
        r = dict(chi2=float(res[k]), rms_px=float(rms[k]), fL=int(fl[k]), theta=th[k].copy(), A=A[k].copy(),
                 V=th[k, 3:].copy(), X=X[k].copy() if X is not None else _X_row(A[k], th[k, 3:], frames, fl[k]))
        if th_h is not None:
            r["tau_h"] = float(th_h[k])
        out.append(r)
    return out


def fit_anchored_multi(d, frames, C, f, xy_fns, fl_grid, priors, hubs=None, tau_h=None):
    """shots_fit.fit_anchored for several sources of ONE tracklet in one stacked solve.

    xy_fns / priors (None = default prior) / hubs (hub point per source, optional): one per source.
    Returns a list with, per source, what fit_anchored would return (None when it has no finite position).
    """
    fl_grid = np.asarray(fl_grid)
    segs, fl, xy, pr, hb, th_h = _rows(fl_grid, xy_fns, priors, hubs, tau_h)
    if not len(fl):
        return [None] * len(xy_fns)
    d = np.asarray(d, float)
    th, A, X, res, rms = _solve_batch(d[None], np.asarray(frames)[None], np.asarray(C, float), f, fl[None],
                                      xy[None], pr[None], None if hb is None else hb[None],
                                      None if th_h is None else th_h[None])
    return _pick(segs, fl, th[0], A[0], None if X is None else X[0], res[0], rms[0], th_h, frames)


def fit_anchored_fast(d, frames, C, f, robot_xy_at, fl_grid, hub=None, tau_h=None, prior=None):
    """Drop-in replacement for shots_fit.fit_anchored (same arguments, same result keys)."""
    return fit_anchored_multi(d, frames, C, f, [robot_xy_at], fl_grid, [prior],
                              None if hub is None else [hub], tau_h)[0]


def _X_row(A, V, frames, fl):
    """Trajectory points of one chosen hypothesis (as X[k] of fit_anchored)."""
    from .shots_fit import G
    tau = (np.asarray(frames) - fl) / cfg.FPS
    X = A[None, :] + V[None, :] * tau[:, None]
    X[:, 2] += 0.5 * G * tau ** 2
    return X


def fit_anchored_many(tracklets, rays_list, C, f, xy_fns, priors, fl_max):
    """Anchored fits of many tracklets: per tracklet (frames array) the list fit_anchored_multi would return for the
    launch grid frames[0]-fl_max .. frames[0]. Tracklets are stacked by length (no padding)."""
    from .shots_fit import SIG_XY, SIG_Z0, Z0_MU
    dev = _device()
    out = [None] * len(tracklets)
    by_n: dict[int, list[int]] = {}
    for i, fr in enumerate(tracklets):
        by_n.setdefault(len(fr), []).append(i)
    S = len(xy_fns)
    # row layout per tracklet: source-major, grid rows; rows with no finite position are masked (res = inf)
    G = fl_max + 1
    R = S * G
    jobs = []
    for n, idx in sorted(by_n.items()):
        chunk = max(1, (_ROW_POINTS if dev is None else _ROW_POINTS_GPU) // (R * n))
        jobs += [idx[c0:c0 + chunk] for c0 in range(0, len(idx), chunk)]

    def solve(ids):
        T = len(ids)
        fr = np.stack([tracklets[i] for i in ids])                  # (T,n)
        d = np.stack([rays_list[i] for i in ids])                   # (T,n,3)
        grid = fr[:, :1] + np.arange(-fl_max, 1)[None]             # (T,G)
        xy = np.stack([fn(grid.ravel()).reshape(T, G, 2) for fn in xy_fns], axis=1).reshape(T, R, 2)
        pr = np.stack([np.asarray(p if p is not None else (SIG_XY, Z0_MU, SIG_Z0), float) for p in priors])
        pr = np.broadcast_to(np.repeat(pr, G, axis=0)[None], (T, R, 3))
        fl = np.broadcast_to(grid[:, None, :], (T, S, G)).reshape(T, R)
        ok = np.isfinite(xy).all(2)
        xy0 = np.where(ok[..., None], xy, 0.0)
        if dev is None:
            th, A, X, res, rms = _solve_batch(d, fr, np.asarray(C, float), f, fl, xy0, pr)
        else:
            th, A, res, rms = _solve_batch_torch(d, fr, np.asarray(C, float), f, fl, xy0, pr, dev)
            X = None
        return fr, fl, ok, th, A, X, np.where(ok, res, np.inf), rms

    for ids, (fr, fl, ok, th, A, X, res, rms) in zip(jobs, _map(solve, jobs, dev)):
        for j, i in enumerate(ids):
            lst = []
            for s in range(S):
                a, b = s * G, (s + 1) * G
                if not ok[j, a:b].any():
                    lst.append(None)
                    continue
                k = a + int(np.argmin(res[j, a:b]))
                lst.append(dict(chi2=float(res[j, k]), rms_px=float(rms[j, k]), fL=int(fl[j, k]),
                                theta=th[j, k].copy(), A=A[j, k].copy(), V=th[j, k, 3:].copy(),
                                X=X[j, k].copy() if X is not None else _X_row(A[j, k], th[j, k, 3:], fr[j],
                                                                                fl[j, k])))
            out[i] = lst
    return out


def fit_anchored_hub_many(items, C, f, fl_max, step, tau_h):
    """Hub-constrained anchored fits (shots.hub_fits) for many flights at once.

    items: list of (frames (n,), rays (n,3), sources) with sources a list of (robot_xy_at, prior, hub point);
    launch grid frames[0]-fl_max .. frames[0] every `step` frames, crossed with the flight times tau_h, in the order
    fit_anchored uses. Returns per item the list fit_anchored(..., hub=, tau_h=) would return per source."""
    from .shots_fit import SIG_XY, SIG_Z0, Z0_MU
    dev = _device()
    tau_h = np.asarray(tau_h, float)
    Th = len(tau_h)
    offs = np.arange(-fl_max, 1, step)
    G1 = len(offs)
    out = [None] * len(items)
    groups: dict = {}
    for i, (fr, _, srcs) in enumerate(items):
        groups.setdefault((len(fr), len(srcs)), []).append(i)
    C = np.asarray(C, float)
    jobs = []
    for (n, S), idx in sorted(groups.items()):
        if S == 0:
            for i in idx:
                out[i] = []
            continue
        chunk = max(1, (_ROW_POINTS if dev is None else _ROW_POINTS_GPU) // (S * G1 * Th * n))
        jobs += [(S, idx[c0:c0 + chunk]) for c0 in range(0, len(idx), chunk)]

    def solve(job):
        S, ids = job
        R = S * G1 * Th
        T = len(ids)
        fr = np.stack([np.asarray(items[i][0]) for i in ids])
        d = np.stack([np.asarray(items[i][1], float) for i in ids])
        grid = fr[:, :1] + offs[None]                                    # (T,G1)
        xy = np.empty((T, S, G1, 2))
        pr = np.empty((T, S, 3))
        hb = np.empty((T, S, 3))
        for j, i in enumerate(ids):
            for k, (fn, p, h) in enumerate(items[i][2]):
                xy[j, k] = fn(grid[j])
                pr[j, k] = p if p is not None else (SIG_XY, Z0_MU, SIG_Z0)
                hb[j, k] = h
        ok = np.isfinite(xy).all(3)                                      # (T,S,G1)
        xy = np.where(ok[..., None], xy, 0.0)
        # rows: source-major, then launch frame, then flight time (np.repeat / np.tile of fit_anchored)
        xyr = np.repeat(xy, Th, axis=2).reshape(T, R, 2)
        okr = np.repeat(ok, Th, axis=2).reshape(T, R)
        flr = np.broadcast_to(np.repeat(grid, Th, axis=1)[:, None, :], (T, S, G1 * Th)).reshape(T, R)
        thr = np.broadcast_to(np.tile(tau_h, G1)[None, None, :], (T, S, G1 * Th)).reshape(T, R)
        prr = np.broadcast_to(pr[:, :, None, :], (T, S, G1 * Th, 3)).reshape(T, R, 3)
        hbr = np.broadcast_to(hb[:, :, None, :], (T, S, G1 * Th, 3)).reshape(T, R, 3)
        if dev is None:
            th, A, _, res, rms = _solve_batch(d, fr, C, f, flr.astype(float), xyr, prr, hbr.copy(), thr)
        else:
            th, A, res, rms = _solve_batch_torch(d, fr, C, f, flr, xyr, prr, dev, hbr, thr)
        return okr, flr, thr, th, A, np.where(okr, res, np.inf), rms

    for (S, ids), (okr, flr, thr, th, A, res, rms) in zip(jobs, _map(solve, jobs, dev)):
        for j, i in enumerate(ids):
            lst = []
            for k in range(S):
                a, b = k * G1 * Th, (k + 1) * G1 * Th
                if not okr[j, a:b].any():
                    lst.append(None)
                    continue
                q = a + int(np.argmin(res[j, a:b]))
                lst.append(dict(chi2=float(res[j, q]), rms_px=float(rms[j, q]), fL=int(flr[j, q]),
                                A=A[j, q].copy(), V=th[j, q, 3:].copy(), tau_h=float(thr[j, q])))
            out[i] = lst
    return out
