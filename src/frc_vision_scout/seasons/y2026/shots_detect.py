"""Shot detection, step 1: moving yellow blobs in the field camera, linked into short image tracks.

Used by shots.py; streams the video (a rolling buffer of 2*H+1 binary masks, ~15 MB).

Per frame t (top half of the broadcast, the fixed field camera):
  Y_t      = yellow mask (fuel hue 19-34 in OpenCV units; the orange shirts are hue 7-11), opened 2x2
  BG_t     = pixels yellow in >= BG_MIN of the 2H+1 frames t-H..t+H (temporal majority = static yellow:
             floor balls at rest, the yellow wall logo, the floor tape)
  M_t      = Y_t AND NOT dil(BG_t)
             A ball moving faster than ~1 px/frame survives. A pixel on the path of a dense stream is
             covered by a ball only ~30-50% of the time, so streams are not absorbed into the background
             (a 2-frame difference was tried first: balls in a stream with ~2.5-frame spacing cancelled
             against their neighbours).
  blobs    = connected components of M_t with area in [AREA_MIN, AREA_MAX] (bigger = robot hoppers full of
             balls moving with the robot, or piles being bulldozed: dropped).
Linking: triplets of smoothly moving blobs in consecutive frames, chained, with short gaps bridged
(see Linker).
"""
from __future__ import annotations

import os
import time
from collections import deque

import cv2
import numpy as np

from .shots_fastfit import enabled as _fast_enabled
from ...video import iter_frames, iter_frames_above

H_LO, H_HI = 19, 34
S_MIN, V_MIN = 70, 90
AREA_MIN, AREA_MAX = 6, 360
H = 7                      # half window of the temporal background
BG_MIN = 10                # of 2H+1 frames: yellow this often = background
TOP = 540                  # field camera rows
# broadcast graphics over the field camera (title box) -> ignored
MASK_RECTS = [(615, 10, 1300, 70)]

# linking (see Linker)
SPD_MIN, SPD_MAX = 2.0, 60.0   # px/frame
ACC_V = 1.0                # px/frame^2 downward image acceleration (gravity at ~10-15 m)
TOL0, TOL_V = 5.5, 0.15    # second-difference tolerance, px (blob centroids of partly masked balls are noisy)
SPD_PREF = 0.03            # cost per px/frame of speed: among smooth triplets prefer the slowest (a dense
                           # stream along one path also forms aliased triplets that skip one ball)
PENDING_GAP = 5            # frames a chain may be continued after it stops
GAP_R0, GAP_RV = 6.0, 0.25


def s_min_info(match_id: str) -> dict:
    """The field camera's saturation limit, number of sampled fuel pixels and percentiles."""
    from . import shots_colour

    return shots_colour.info(match_id, [H_LO, H_HI, S_MIN, V_MIN], TOP, MASK_RECTS)


def s_min(match_id: str) -> int:
    return s_min_info(match_id)["s_min"]


def yellow_mask(top_bgr: np.ndarray, ignore: np.ndarray | None, s_min: int = S_MIN) -> np.ndarray:
    hsv = cv2.cvtColor(top_bgr, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, (H_LO, s_min, V_MIN), (H_HI, 255, 255))
    if ignore is not None:
        m[ignore] = 0
    return m


def frame_blobs(m_cur, bg, ker3, ker2, amax: int | None = None):
    amax = AREA_MAX if amax is None else amax
    mv = cv2.bitwise_and(m_cur, cv2.bitwise_not(cv2.dilate(bg, ker3)))
    mv = cv2.morphologyEx(mv, cv2.MORPH_OPEN, ker2)
    n, lab, st, cen = cv2.connectedComponentsWithStats(mv, connectivity=8)
    if _fast_enabled("cc"):
        return components_list(st, cen, amax)
    out = []
    for k in range(1, n):
        a = int(st[k, 4])
        if AREA_MIN <= a <= amax:
            w, h = int(st[k, 2]), int(st[k, 3])
            out.append((float(cen[k, 0]), float(cen[k, 1]), a, w, h))
    return out


def components_list(st, cen, amax: int | None = None):
    """The blob list of frame_blobs from connectedComponentsWithStats output, filtered with arrays (same values)."""
    amax = AREA_MAX if amax is None else amax
    a = st[1:, 4]
    k = np.nonzero((a >= AREA_MIN) & (a <= amax))[0] + 1
    return list(zip(cen[k, 0].tolist(), cen[k, 1].tolist(), st[k, 4].tolist(), st[k, 2].tolist(), st[k, 3].tolist()))


# Rows above the field window (experiment 68, off by default): FRC_SHOTS_ABOVE_WINDOW=1 lets the launch finder also
# read the camera picture above the 540-row field window on a layout that has one and whose score-bar graphics there
# are masked (layout.above_rows / ABOVE_MASKS: today the championship's "cmp2026", rows 0-159). Blob rows stay in
# canonical-frame pixels (v < 0 above the window), so the fits, launches.csv and the dashboard export's field_y0 shift
# work unchanged. Every other stage, and every other layout, is unaffected; unset / 0 is the earlier behaviour.
ABOVE_ENV = "FRC_SHOTS_ABOVE_WINDOW"
# Largest blob area (experiment 68): FRC_SHOTS_AREA_MAX=<px> replaces AREA_MAX for the blob finder. On
# the championship camera (low and close) a ball in flight with its motion blur covers about 380-780 px (Einstein
# simulated match: 10th-90th percentile of the components AREA_MAX dropped), so the 360-px cap of the Ontario cameras
# drops most of every near-side arc. Unset = "auto" since experiment 70 (below); 0 / off = AREA_MAX.
AREA_ENV = "FRC_SHOTS_AREA_MAX"
# FRC_SHOTS_AREA_MAX=auto (experiment 69): the match's own camera fit picks the cap. The fit gives the area in px a
# ball covers anywhere in the picture; the rule takes the median of that area over the field's floor plan at 2 m
# (6.6 ft) above the floor, on every 0.25 m grid point whose image falls inside the 1920 x 540 field window. Above
# threshold_px it is the championship's low, close camera and the cap is low_camera_cap; below, the cap follows the ball's area (auto_area_cap, since
# 24 Dec 2026, experiment 109: 2026utwv's 257 px kept 360 px and lost most human throws beside its camera). Measured
# over every stored fit (experiment 69): Ontario cameras 132-219 px, championship day-1 camera 183-318 px, low camera
# 361-678 px (matches with tracks; 354 px counting fits refused later). low_camera_cap 900: on the simulated Einstein
# match caps of 500 / 700 / 900 / 1,200 / 1,600 px found 457 / 595 / 635 / 640 / 640 of 828 launches; 900 is where the
# gain stops. A match with no camera fit keeps AREA_MAX. A dict (not upper-case numbers) so that shots_report.json's
# parameter list stays as it was.
# Default since 19 Dec 2026 (experiment 70): unset is "auto", so every run (site runs included) gets the camera's own
# cap.
# FRC_SHOTS_AREA_MAX=0 / off is the fixed AREA_MAX of before (no rule, no record); a number of px is used as given.
_AUTO = {"height_m": 2.0, "grid_m": 0.25, "threshold_px": 335.0, "low_camera_cap": 900, "default": "auto",
         "off": ("0", "off", "fixed", "none")}


def ball_area_median(cam) -> float:
    """Median area in px of a ball's image at _AUTO height over the field grid points seen in the field window.

    Area = pi * a * b of the ellipse the ball's outline projects to: a, b = image lengths of two ball radii across the
    line of sight (one level, one tilted), projected with the fit's own fisheye model. No blur. NaN if no grid point
    falls inside the window."""
    from ...field import FIELD_LENGTH, FIELD_WIDTH
    from .shots_fit import BALL_R

    g, z = _AUTO["grid_m"], _AUTO["height_m"]
    xs, ys = np.meshgrid(np.arange(0.0, FIELD_LENGTH + 1e-9, g), np.arange(0.0, FIELD_WIDTH + 1e-9, g))
    P = np.c_[xs.ravel(), ys.ravel(), np.full(xs.size, z)]
    d = P - cam.center
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    e1 = np.cross(d, [0.0, 0.0, 1.0])
    e1 /= np.linalg.norm(e1, axis=1, keepdims=True)
    e2 = np.cross(d, e1)
    e2 /= np.linalg.norm(e2, axis=1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        u0 = cam.project(P)
        a = np.linalg.norm(cam.project(P + BALL_R * e1) - u0, axis=1)
        b = np.linalg.norm(cam.project(P + BALL_R * e2) - u0, axis=1)
    ok = np.isfinite(u0).all(1) & (u0[:, 0] >= 0) & (u0[:, 0] < 1920) & (u0[:, 1] >= 0) & (u0[:, 1] < TOP)
    ok &= np.isfinite(a) & np.isfinite(b)
    return float(np.median(np.pi * a[ok] * b[ok])) if ok.any() else float("nan")


def auto_area_cap(cam) -> int:
    """The cap FRC_SHOTS_AREA_MAX=auto gives a camera. It grows with the ball's size, low_camera_cap / threshold_px times its area (a ball that moves 3 of
    its radii during the exposure covers that much), from AREA_MAX up to low_camera_cap, which it reaches where the low camera begins: no jump."""
    a = ball_area_median(cam)
    top = int(_AUTO["low_camera_cap"])
    return AREA_MAX if not np.isfinite(a) else int(min(top, max(AREA_MAX, round(a * top / _AUTO["threshold_px"]))))


def low_camera(info: dict) -> bool:
    """Is this the championship's low, close camera, by auto_area_info()?"""
    a = info.get("ball_area_px")
    return info["cap"] == int(_AUTO["low_camera_cap"]) if a is None else a > _AUTO["threshold_px"]


def _area_setting() -> str:
    """FRC_SHOTS_AREA_MAX as given (stripped, lower case), or the default ("auto") when unset or empty."""
    import os

    return os.environ.get(AREA_ENV, "").strip().lower() or str(_AUTO["default"])


def area_auto() -> bool:
    """True when the camera fit picks the cap: FRC_SHOTS_AREA_MAX unset (the default) or "auto"."""
    return _area_setting() == "auto"


def auto_area_info(match_id: str) -> dict:
    """What FRC_SHOTS_AREA_MAX=auto decides for a match: {"cap", "ball_area_px", "threshold_px"} (and "note")."""
    from ...field import calibration_path, load_calibration

    if not calibration_path(match_id).exists():
        return {"cap": AREA_MAX, "ball_area_px": None, "threshold_px": _AUTO["threshold_px"], "note": "no camera fit"}
    cam = load_calibration(match_id).camera
    a = ball_area_median(cam)
    return {"cap": auto_area_cap(cam), "ball_area_px": round(a, 1) if np.isfinite(a) else None,
            "threshold_px": _AUTO["threshold_px"]}


def area_max(match_id: str | None = None) -> int:
    """The blob finder's largest blob area in px. FRC_SHOTS_AREA_MAX unset or "auto" (the default): the match's camera
    fit decides (auto_area_info); "0" / "off": AREA_MAX, the fixed cap of before; a number: that many px.
    Unset without a match id (direct calls of the blob helpers) gives AREA_MAX; an explicit "auto" needs the match."""
    import os

    v = _area_setting()
    if v in _AUTO["off"]:
        return AREA_MAX
    if v == "auto":
        if match_id is None:
            if os.environ.get(AREA_ENV, "").strip():
                raise ValueError(f"{AREA_ENV}=auto needs the match id")
            return AREA_MAX
        return int(auto_area_info(match_id)["cap"])
    a = int(float(v))
    if a < AREA_MIN:
        raise ValueError(f"{AREA_ENV}={v}: expected a number of px >= AREA_MIN ({AREA_MIN}), auto, or 0 / off")
    return a


# FRC_SHOTS_ABOVE_WINDOW=auto (experiment 72): read the rows above the window only where the camera fit's ball image at
# _AUTO height is at least min_ball_px (the close, low championship cameras whose window cuts the far half's arcs).
_ABOVE_AUTO = {"min_ball_px": 335.0}


def above_window_rows(match_id: str) -> int:
    """Rows above the field window the blob finder reads for this match: 0 unless FRC_SHOTS_ABOVE_WINDOW is on, or
    is auto and the match's camera fit gives a ball image of at least _ABOVE_AUTO["min_ball_px"] (auto_area_info)."""
    import os

    v = os.environ.get(ABOVE_ENV, "").strip().lower()
    if v == "auto":
        a = auto_area_info(match_id).get("ball_area_px")
        if a is None or a < float(_ABOVE_AUTO["min_ball_px"]):
            return 0
    elif v not in ("1", "true", "yes", "on"):
        return 0
    from ...layout import above_rows, match_spec

    return above_rows(match_spec(match_id))


def detect_blobs(match_id: str, f_start: int, f_stop: int, progress: int = 0):
    """Yield (frame, [(u, v, area, w, h), ...]) for frames f_start..f_stop-1 (streaming). With FRC_KEEP_SIGHTINGS=1 they are
    also written to KEPT_FILE; a match whose video is gone is read from there."""
    got = load_kept(match_id, f_start, f_stop) if keep_enabled() or _video_gone(match_id) else None
    if got is not None:
        print(f"  blobs: kept ones ({KEPT_FILE})", flush=True)
        yield from got
        return
    if _video_gone(match_id):          # reading on would give no frame, and an empty table that looks like a match without scoring attempts
        raise no_picture(match_id, KEPT_FILE)
    if not keep_enabled():
        yield from _detect_blobs(match_id, f_start, f_stop, progress)
        return
    items = []
    for f, bl in _detect_blobs(match_id, f_start, f_stop, progress):
        items.append((f, bl))
        yield f, bl
    save_kept(match_id, f_start, f_stop, items)


def _detect_blobs(match_id: str, f_start: int, f_stop: int, progress: int = 0):
    above = above_window_rows(match_id)
    amax = area_max(match_id)
    limit = s_min(match_id)
    if above:   # rows above the window: CPU masks on (above + 540)-row strips; no shared or GPU blobs
        frames = iter_frames_above(match_id, above, start=max(0, f_start - H), stop=f_stop + H)
        if _fast_enabled("prefetch"):
            from .shots_fastfit import prefetch
            frames = prefetch(frames)
        from .shots_fastfit import MASK_THREADS
        it = _blobs_from_frames(frames, f_start, progress, MASK_THREADS if _fast_enabled("mpool") else 0, above,
                                amax, s_min=limit)
        if _fast_enabled("pipe"):
            from .shots_fastfit import prefetch
            it = prefetch(it, depth=256)
        yield from it
        return
    if shared_enabled():   # FRC_SHARE_BLOBS: the blobs the score-bar stage computed in its own video pass
        got = load_shared(match_id, f_start, f_stop)
        if got is not None:
            print(f"  blobs: from the score-bar pass ({SHARED_FILE})", flush=True)
            yield from got
            return
    if _fast_enabled("blobs"):
        from .shots_fastfit import _device
        dev = _device()
        if dev is not None:   # GPU masks (shots_gpu.py); without a device the original code below runs
            from .shots_gpu import detect_blobs_gpu
            yield from detect_blobs_gpu(match_id, f_start, f_stop, progress, dev, amax, s_min=limit)
            return
    frames = iter_frames(match_id, start=max(0, f_start - H), stop=f_stop + H)
    if _fast_enabled("prefetch"):
        from .shots_fastfit import prefetch
        frames = prefetch(frames)
    from .shots_fastfit import MASK_THREADS
    threads = MASK_THREADS if _fast_enabled("mpool") else 0
    it = _blobs_from_frames(frames, f_start, progress, threads, amax=amax, s_min=limit)
    if _fast_enabled("pipe"):
        # the mask and component work below runs in its own thread (OpenCV releases the GIL), a few hundred frames
        # ahead of the caller, which links and fits in the meantime; the same operations on the same frames
        from .shots_fastfit import prefetch
        it = prefetch(it, depth=256)
    yield from it


def _blobs_from_frames(frames, f_start: int, progress: int = 0, threads: int = 0, above: int = 0,
                       amax: int | None = None, hold_cv: bool = True, s_min: int = S_MIN):
    """The moving-yellow blobs of detect_blobs from an iterator of (frame index, BGR frame).

    threads > 1 ("mpool"): the per-frame mask and the per-frame component step run for several frames at once in a
    thread pool, each OpenCV call single-threaded (cv2.setNumThreads(1) while this runs; OpenCV's own splitting of
    one 1920x540 image over every core spent about twice the CPU time for the same work). The running background
    count stays in frame order here; every value is the same as without the pool. hold_cv False: OpenCV's threads are the
    caller's business (the setting holds for the whole process, and OpenCV forbids changing it beside other work).

    above > 0 (FRC_SHOTS_ABOVE_WINDOW): each frame is a strip of `above` rows above the field window plus the window
    (video.iter_frames_above); blob rows are returned in canonical pixels (strip row - above).

    amax: largest blob area in px (detect_blobs passes area_max(match_id)); None = area_max() without a match."""
    top = TOP + above
    ignore = np.zeros((top, 1920), bool)
    for x0, y0, x1, y1 in MASK_RECTS:
        ignore[y0 + above:y1 + above, x0:x1] = True
    ker3 = np.ones((3, 3), np.uint8)
    ker2 = np.ones((2, 2), np.uint8)

    amax = area_max() if amax is None else amax

    def shift(bl):
        return bl if not above else [(u, v - above, a, w, h) for u, v, a, w, h in bl]

    def mask(fr):
        m = yellow_mask(fr[:top], ignore, s_min)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, ker2)
        return m, (m > 0).astype(np.uint8)

    pool = None
    if threads > 1:
        from concurrent.futures import ThreadPoolExecutor
        if hold_cv:
            n_cv = cv2.getNumThreads()
            cv2.setNumThreads(1)
        pool = ThreadPoolExecutor(max_workers=threads)
    try:
        if pool is None:
            masks = ((i, *mask(fr)) for i, fr in frames)
        else:
            def masks():
                pend: deque = deque()
                for i, fr in frames:
                    pend.append((i, pool.submit(mask, fr)))
                    if len(pend) >= 2 * threads:
                        j, fu = pend.popleft()
                        yield (j, *fu.result())
                while pend:
                    j, fu = pend.popleft()
                    yield (j, *fu.result())
            masks = masks()
        buf: deque = deque()
        out: deque = deque()
        count = np.zeros((top, 1920), np.uint8)
        for i, m, m01 in masks:
            buf.append((i, m, m01))
            count += m01
            if len(buf) > 2 * H + 1:
                count -= buf.popleft()[2]
            if len(buf) < 2 * H + 1:
                continue
            ci, mc, _ = buf[H]
            if ci < f_start:
                continue
            bg = ((count >= BG_MIN).astype(np.uint8)) * 255
            if pool is None:
                out.append((ci, frame_blobs(mc, bg, ker3, ker2, amax)))
            else:
                out.append((ci, pool.submit(frame_blobs, mc, bg, ker3, ker2, amax)))
            while out and (pool is None or len(out) > 2 * threads):
                ci, b = out.popleft()
                yield ci, shift(b if pool is None else b.result())
                if progress and ci % progress == 0:
                    print(f"  blobs: frame {ci}", flush=True)
        while out:
            ci, b = out.popleft()
            yield ci, shift(b.result())
            if progress and ci % progress == 0:
                print(f"  blobs: frame {ci}", flush=True)
    finally:
        if pool is not None:
            pool.shutdown(wait=True, cancel_futures=True)
            if hold_cv:
                cv2.setNumThreads(n_cv)


class Linker:
    """Online triplet linker.

    A triplet is three blobs in consecutive frames (a@t-1, b@t, c@t+1) moving smoothly: speed
    |c-a|/2 in [SPD_MIN, SPD_MAX] px/frame and second difference |c - 2b + a - g_img| <= TOL0 + TOL_V*speed.
    Each blob takes part in at most one triplet as its centre (best residual first, greedy, unique
    a/b/c). Chains grow by triplets sharing two blobs ((a,b) of the new = last two of the chain).
    A chain that stops is kept PENDING_GAP frames: a new chain whose start continues it (position
    extrapolated with its end velocity, gate GAP_R0 + GAP_RV*speed*gap) is merged into it, bridging
    missed detections and short occlusions. step() returns finished chains as dicts f,u,v,a.
    """

    def __init__(self):
        self.prev = None      # (frame, blobs array) for t-1
        self.cur = None       # for t
        self.active = {}      # key: index of last blob in frame t -> chain
        self.pending = []     # finished chains that may still be continued
        self.next_id = 0
        self.fast = _fast_enabled("link")   # array search in _start (shots_fastfit)
        self._pc = None       # fast: pending-chain arrays of the current step (built once per step, see _best_pending_fast)

    @staticmethod
    def _arr(blobs):
        return np.array(blobs, float).reshape(-1, 5)

    @staticmethod
    def _triplets_fast(A, B, Cn):
        """Array version of _triplets (FRC_SHOTS_FAST=link): all gated (a, b, c) candidates at once, the same
        elementwise arithmetic, the same per-b choice (smallest cost, then smallest a, then smallest c) and the same
        greedy selection."""
        bx, by = B[:, 0][:, None], B[:, 1][:, None]
        ja, ia = np.nonzero(np.hypot(A[None, :, 0] - bx, A[None, :, 1] - by) <= SPD_MAX)
        jc, ic = np.nonzero(np.hypot(Cn[None, :, 0] - bx, Cn[None, :, 1] - by) <= SPD_MAX)
        if not len(ja) or not len(jc):
            return []
        # join on b: for each (b, a) pair every (b, c) pair with the same b (both lists are sorted by b, then index)
        nc = np.bincount(jc, minlength=len(B))
        cs = np.concatenate([[0], np.cumsum(nc)])
        rep = nc[ja]
        keep = rep > 0
        ja, ia, rep = ja[keep], ia[keep], rep[keep]
        if not len(ja):
            return []
        J = np.repeat(ja, rep)
        Ia = np.repeat(ia, rep)
        off = np.arange(len(J)) - np.repeat(np.cumsum(rep) - rep, rep)
        Ic = ic[cs[J] + off]
        pa0, pa1 = A[Ia, 0], A[Ia, 1]
        pc0, pc1 = Cn[Ic, 0], Cn[Ic, 1]
        b0, b1 = B[J, 0], B[J, 1]
        sd0 = pc0 - 2 * b0 + pa0 - 0.0
        sd1 = pc1 - 2 * b1 + pa1 - ACC_V
        res = np.hypot(sd0, sd1)
        spd = np.hypot(pc0 - pa0, pc1 - pa1) / 2
        ok = (spd >= SPD_MIN) & (res <= TOL0 + TOL_V * spd)
        if not ok.any():
            return []
        J, Ia, Ic, res, spd = J[ok], Ia[ok], Ic[ok], res[ok], spd[ok]
        r = res / (TOL0 + TOL_V * spd) + SPD_PREF * spd
        o = np.lexsort((Ic, Ia, r, J))
        first = np.ones(len(o), bool)
        first[1:] = J[o][1:] != J[o][:-1]
        o = o[first]
        out = sorted(zip(r[o].tolist(), Ia[o].tolist(), J[o].tolist(), Ic[o].tolist()))
        ua, ub, uc, sel = set(), set(), set(), []
        for _r, a, b, c in out:
            if a in ua or b in ub or c in uc:
                continue
            ua.add(a), ub.add(b), uc.add(c)
            sel.append((a, b, c))
        return sel

    def _triplets(self, A, B, Cn):
        out = []
        if not len(A) or not len(B) or not len(Cn):
            return out
        if self.fast:
            return self._triplets_fast(A, B, Cn)
        for j in range(len(B)):
            b = B[j, :2]
            da = np.hypot(A[:, 0] - b[0], A[:, 1] - b[1])
            dc = np.hypot(Cn[:, 0] - b[0], Cn[:, 1] - b[1])
            ia = np.nonzero(da <= SPD_MAX)[0]
            ic = np.nonzero(dc <= SPD_MAX)[0]
            if not len(ia) or not len(ic):
                continue
            pa = A[ia, :2][:, None, :]
            pc = Cn[ic, :2][None, :, :]
            sd = pc - 2 * b + pa - np.array([0.0, ACC_V])
            res = np.hypot(sd[..., 0], sd[..., 1])
            spd = np.hypot(*(pc - pa).transpose(2, 0, 1)) / 2
            ok = (spd >= SPD_MIN) & (res <= TOL0 + TOL_V * spd)
            if not ok.any():
                continue
            r = np.where(ok, res / (TOL0 + TOL_V * spd) + SPD_PREF * spd, np.inf)
            k = np.unravel_index(np.argmin(r), r.shape)
            out.append((float(r[k]), int(ia[k[0]]), j, int(ic[k[1]])))
        out.sort()
        ua, ub, uc, sel = set(), set(), set(), []
        for r, a, b, c in out:
            if a in ua or b in ub or c in uc:
                continue
            ua.add(a), ub.add(b), uc.add(c)
            sel.append((a, b, c))
        return sel

    def step(self, f: int, blobs: list) -> list[dict]:
        """Feed blobs of frame f (frames must be consecutive). Triplets centred at f-1 are formed."""
        new = (f, self._arr(blobs))
        finished = []
        if self.prev is not None and self.cur is not None and self.cur[0] == f - 1 and self.prev[0] == f - 2:
            (fa, A), (fb, B), (fc, Cn) = self.prev, self.cur, new
            trip = self._triplets(A, B, Cn)
            self._pc = None
            nxt = {}
            used = set()
            for a, b, c in trip:
                ch = self.active.get(b)
                if ch is not None and ch["last2"] == a:
                    used.add(b)
                else:
                    ch = self._start(fa, A[a], fb, B[b])
                ch["f"].append(fc)
                ch["u"].append(float(Cn[c, 0]))
                ch["v"].append(float(Cn[c, 1]))
                ch["a"].append(float(Cn[c, 2]))
                ch["last2"] = b
                nxt[c] = ch
            for k, ch in self.active.items():
                if k not in used:
                    ch.pop("last2", None)
                    self.pending.append(ch)
            self.active = nxt
        else:
            for ch in self.active.values():
                ch.pop("last2", None)
                self.pending.append(ch)
            self.active = {}
        keep = []
        for ch in self.pending:
            if f - ch["f"][-1] > PENDING_GAP + 1:
                finished.append(ch)
            else:
                keep.append(ch)
        self.pending = keep
        self.prev, self.cur = self.cur, new
        return finished

    def _best_pending_fast(self, fa, pa, pb):
        """Array version of the search loop in _start (FRC_SHOTS_FAST=link): same arithmetic per chain, same
        winner (first chain with the smallest distance).

        Within one step every _start has the same fa and the pending list only loses the chains taken here, so the
        candidate list and its per-chain terms are built once per step (self._pc) and a taken chain is masked out
        (the winner among the remaining chains is the same as over a rebuilt list)."""
        pc = self._pc
        if pc is None or pc[0] != fa:
            P = [ch for ch in self.pending if 1 <= fa - ch["f"][-1] <= PENDING_GAP + 1 and len(ch["f"]) >= 2]
            if P:
                e = np.array([[ch["f"][-1], ch["u"][-1], ch["u"][-2], ch["v"][-1], ch["v"][-2]] for ch in P], float)
                gap = fa - e[:, 0]
                vu = e[:, 1] - e[:, 2]
                vv = e[:, 3] - e[:, 4]
                spd = np.hypot(vu, vv)
                pu = e[:, 1] + vu * gap
                pv = e[:, 3] + vv * gap + 0.5 * ACC_V * gap * gap
                pc = (fa, P, np.ones(len(P), bool), gap, vu, vv, spd, pu, pv,
                      GAP_R0 + GAP_RV * spd * gap, 4.0 + 0.3 * spd, vv + ACC_V * gap)
            else:
                pc = (fa, P)
            self._pc = pc
        if len(pc) == 2:
            return None
        _, P, alive, gap, vu, vv, spd, pu, pv, lim_d, lim_v, vvg = pc
        d = np.hypot(pa[0] - pu, pa[1] - pv)
        nv0, nv1 = pb[0] - pa[0], pb[1] - pa[1]
        dv = np.hypot(nv0 - vu, nv1 - vvg)
        ok = (d <= lim_d) & (dv <= lim_v) & alive
        if not ok.any():
            return None
        k = int(np.argmin(np.where(ok, d, np.inf)))
        alive[k] = False          # _start takes this chain out of self.pending
        return P[k]

    def _start(self, fa, pa, fb, pb):
        """New chain from blobs pa@fa, pb@fb; merged into a pending chain it continues, if any."""
        best, bd = None, np.inf
        if self.fast:
            best = self._best_pending_fast(fa, pa, pb)
        for ch in (() if self.fast else self.pending):
            e = ch["f"][-1]
            gap = fa - e
            if gap < 1 or gap > PENDING_GAP + 1 or len(ch["f"]) < 2:
                continue
            vu = ch["u"][-1] - ch["u"][-2]
            vv = ch["v"][-1] - ch["v"][-2]
            spd = np.hypot(vu, vv)
            pu = ch["u"][-1] + vu * gap
            pv = ch["v"][-1] + vv * gap + 0.5 * ACC_V * gap * gap
            d = np.hypot(pa[0] - pu, pa[1] - pv)
            nv = (pb[0] - pa[0], pb[1] - pa[1])
            dv = np.hypot(nv[0] - vu, nv[1] - (vv + ACC_V * gap))
            if d <= GAP_R0 + GAP_RV * spd * gap and dv <= 4.0 + 0.3 * spd:
                if d < bd:
                    best, bd = ch, d
        if best is not None:
            self.pending.remove(best)
            ch = best
            ch["gaps"] = ch.get("gaps", 0) + 1
        else:
            ch = dict(id=self.next_id, f=[], u=[], v=[], a=[])
            self.next_id += 1
        for ff, p in ((fa, pa), (fb, pb)):
            ch["f"].append(int(ff))
            ch["u"].append(float(p[0]))
            ch["v"].append(float(p[1]))
            ch["a"].append(float(p[2]))
        return ch

    def flush(self) -> list[dict]:
        out = self.pending + list(self.active.values())
        for ch in out:
            ch.pop("last2", None)
        self.pending, self.active = [], {}
        return out


# ============================================================================ frame sharing with the score-bar stage
# FRC_SHARE_BLOBS=1 (off by default; experiment 29): overlay.run hands each decoded frame's field view to a BlobCollector, which runs
# _blobs_from_frames over the whole video in a second thread and stores every frame's blob list in
# data/work/<match>/shots/shared_blobs.npz; detect_blobs then reads the range it needs from there instead of decoding
# the video again. A blob list depends only on frames i-H..i+H, so the stored lists equal detect_blobs' own (the 13 Dec
# prototype, experiment 25, found them equal). The file is used only when the video (name, size, mtime) and the
# detector constants match and it covers the range; otherwise detect_blobs decodes as before.
SHARED_FILE = "shared_blobs.npz"


def shared_enabled() -> bool:
    import os

    return os.environ.get("FRC_SHARE_BLOBS", "").strip().lower() in ("1", "true", "yes", "on")


# FRC_KEEP_SIGHTINGS=1 (off by default; docs/vast-rematch.md): the shots stage keeps the ball sightings it worked with, so that a later version
# can link and fit them again without the video. Used again only with the same finder settings (and, while the video is there, the same video).
KEPT_FILE = "ball_sightings.npz"


def keep_enabled() -> bool:
    import os

    return os.environ.get("FRC_KEEP_SIGHTINGS", "").strip().lower() in ("1", "true", "yes", "on")


class NoPicture(RuntimeError):
    """no_picture()'s error: nobody may go on without the balls (fuel_views.count_launches)."""


def no_picture(match_id: str, name: str) -> NoPicture:
    """The error for a match whose video is gone and whose kept sightings (file name) are missing or made with other settings or frames."""
    from ...config import work_dir

    p = work_dir(match_id, "shots") / name
    return NoPicture(f"{match_id}: no video, and {'the kept sightings do not fit the settings or frames asked for' if p.exists() else 'no kept sightings'} ({p})")


def _video_gone(match_id: str) -> bool:
    from ...config import video_path

    return not video_path(match_id).exists()


def _blob_signature(match_id: str) -> dict:
    """Shared and kept sightings use the same mask. Keep the old key order and HSV format."""
    from ...config import video_frame_step
    from ...layout import match_spec
    from ...picture_times import mark

    return {"k": int(video_frame_step(match_id)), **mark(match_id), "layout": match_spec(match_id).as_dict(), "H": H, "TOP": TOP, "BG_MIN": BG_MIN,
            "mask_rects": [list(r) for r in MASK_RECTS], "hsv": [H_LO, H_HI, s_min(match_id), V_MIN], "area": [AREA_MIN, area_max(match_id)]}


def _kept_signature(match_id: str) -> dict:
    """_signature without what only a video file can tell, plus the rows read above the window."""
    return {**_blob_signature(match_id), "above": above_window_rows(match_id)}


def save_kept(match_id: str, f_start: int, f_stop: int, items: list) -> None:
    import json
    import os

    from ...config import video_path, work_dir

    p = work_dir(match_id, "shots") / KEPT_FILE
    tmp = p.with_name(f".{p.stem}.{os.getpid()}.npz")
    meta = {"signature": _kept_signature(match_id), "start": int(f_start), "stop": int(f_stop), "video_bytes": video_path(match_id).stat().st_size}
    np.savez_compressed(tmp, meta=np.array(json.dumps(meta)), **pack_blobs(items))
    tmp.replace(p)


def load_kept(match_id: str, f_start: int, f_stop: int):
    """The kept sightings of f_start..f_stop-1, or None when there are none that fit."""
    import json

    from ...config import video_path, work_dir

    p = work_dir(match_id, "shots") / KEPT_FILE
    if not p.exists():
        return None
    z = dict(np.load(p, allow_pickle=False))
    meta, v = json.loads(str(z.pop("meta"))), video_path(match_id)
    if (meta["signature"] != json.loads(json.dumps(_kept_signature(match_id))) or meta["start"] > f_start or meta["stop"] < f_stop
            or v.exists() and v.stat().st_size != meta["video_bytes"]):
        return None
    return unpack_blobs(z, f_start, f_stop)


def _signature(match_id: str) -> dict:
    from ...config import video_path

    p = video_path(match_id)
    st = p.stat()
    return {"video": p.name, "size": int(st.st_size), "mtime_ns": int(st.st_mtime_ns), **_blob_signature(match_id)}


def pack_blobs(items: list) -> dict:
    """[(frame, [(u, v, a, w, h), ...]), ...] -> arrays (frames, counts, uv float64, awh int64)."""
    fr = np.array([f for f, _ in items], np.int64)
    cnt = np.array([len(b) for _, b in items], np.int64)
    flat = [x for _, b in items for x in b]
    uv = np.array([(x[0], x[1]) for x in flat], np.float64).reshape(-1, 2)
    awh = np.array([(x[2], x[3], x[4]) for x in flat], np.int64).reshape(-1, 3)
    return {"frames": fr, "counts": cnt, "uv": uv, "awh": awh}


def unpack_blobs(z, f_start: int, f_stop: int):
    """Inverse of pack_blobs for frames f_start..f_stop-1: the same tuples (float, float, int, int, int)."""
    fr, cnt, uv, awh = z["frames"], z["counts"], z["uv"], z["awh"]
    off = np.concatenate([[0], np.cumsum(cnt)])
    for j in np.nonzero((fr >= f_start) & (fr < f_stop))[0]:
        a, b = int(off[j]), int(off[j + 1])
        yield int(fr[j]), list(zip(uv[a:b, 0].tolist(), uv[a:b, 1].tolist(), awh[a:b, 0].tolist(),
                                   awh[a:b, 1].tolist(), awh[a:b, 2].tolist()))


def load_shared(match_id: str, f_start: int, f_stop: int):
    """An iterator over the stored blobs for f_start..f_stop-1, or None when there is no usable file."""
    import json

    from ...config import work_dir

    p = work_dir(match_id, "shots") / SHARED_FILE
    if not p.exists():
        return None
    z = dict(np.load(p, allow_pickle=False))
    meta = json.loads(str(z.pop("meta")))
    if meta.get("signature") != _signature(match_id):
        print(f"  blobs: {SHARED_FILE} is for another video or other settings; decoding", flush=True)
        return None
    last = int(z["frames"][-1]) if len(z["frames"]) else -1
    if not meta.get("eof") and last < f_stop - 1:
        print(f"  blobs: {SHARED_FILE} ends at frame {last} < {f_stop - 1}; decoding", flush=True)
        return None
    return unpack_blobs(z, f_start, f_stop)


class BlobCollector:
    """Runs _blobs_from_frames over the frames a caller hands it (tee), in a background thread. hold_cv: OpenCV works with one
    thread a call from here to end(); False when the caller has set its threads (one_pass.Taps)."""

    def __init__(self, match_id: str, threads: int | None = None, hold_cv: bool = True):
        import queue
        import threading

        from .shots_fastfit import MASK_THREADS

        self.match_id = match_id
        self.limit = s_min(match_id)   # before the first frame, including one_pass.Balls
        self.q: queue.Queue = queue.Queue(maxsize=64)
        self.END = object()
        self.items: list = []
        self.err: list = []
        self.ended, self.waited = False, 0.0      # waited: seconds give() had to wait
        th = MASK_THREADS if (threads is None and _fast_enabled("mpool")) else (threads or 0)
        self.n_cv = cv2.getNumThreads() if hold_cv and th > 1 else None
        if self.n_cv is not None:
            cv2.setNumThreads(1)
        taken = threading.Event()      # the worker has read END: nothing comes after it

        def frames():
            while True:
                x = self.q.get()
                if x is self.END:
                    taken.set()
                    return
                yield x

        def work():
            try:
                self.items.extend(_blobs_from_frames(frames(), 0, 0, th, amax=area_max(match_id), hold_cv=False,
                                                     s_min=self.limit))
            except BaseException as e:  # noqa: BLE001 - reported by close()
                self.err.append(e)
                while not taken.is_set() and self.q.get() is not self.END:   # drain so the producer never blocks
                    pass

        self.th = threading.Thread(target=work, daemon=True)
        self.th.start()

    def give(self, i: int, fr) -> None:
        if not self.ended:            # nobody reads the queue any more
            x, t = (i, fr[:TOP].copy()), time.perf_counter()
            self.q.put(x)
            self.waited += time.perf_counter() - t

    def tee(self, frames):
        for i, fr in frames:
            self.give(i, fr)
            yield i, fr

    def end(self) -> list:
        """No more frames: the blobs of all frames given (one_pass.py saves them itself). May be called again."""
        if not self.ended:
            self.ended = True
            self.q.put(self.END)
            self.th.join()
            if self.n_cv is not None:
                cv2.setNumThreads(self.n_cv)
        return self.items

    def close(self, complete: bool) -> str | None:
        """complete: the caller read the video to its end. Saves the file then; returns its path (or None)."""
        import json

        from ...config import work_dir

        self.end()
        if self.err or not complete:
            return None
        p = work_dir(self.match_id, "shots") / SHARED_FILE
        tmp = p.with_name(f".{p.stem}.{os.getpid()}.npz")        # a name of its own: two runs on one match never write into one file
        meta = {"signature": _signature(self.match_id), "eof": True, "n_frames": len(self.items)}
        np.savez(tmp, meta=np.array(json.dumps(meta)), **pack_blobs(self.items))
        tmp.replace(p)
        return str(p)
