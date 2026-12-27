"""The shots stage's fast paths (shots_fastfit.py) against the original code, on synthetic data.

Real-match equivalence (byte-identical launches and fuel outputs) was measured on the PC in experiment 25; these
tests guard the pieces that must give exactly the same values: the option switch, the array linker, the component
filter, the threaded mask pipeline and the threaded stacked fits.
"""
import os

import numpy as np

from frc_vision_scout import shots_detect as SD
from frc_vision_scout import shots_fastfit as FAST


class _Patch:
    """A small stand-in for pytest's monkeypatch (the tests also run as a plain script, without pytest)."""

    def __init__(self):
        self.undo = []

    def setenv(self, k, v):
        self.undo.append(("env", k, os.environ.get(k)))
        os.environ[k] = v

    def delenv(self, k, raising=False):
        self.undo.append(("env", k, os.environ.get(k)))
        os.environ.pop(k, None)

    def setattr(self, obj, name, v):
        self.undo.append(("attr", (obj, name), getattr(obj, name)))
        setattr(obj, name, v)

    def close(self):
        for kind, k, old in reversed(self.undo):
            if kind == "attr":
                setattr(k[0], k[1], old)
            elif old is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = old


def test_report_parameters_unchanged(monkeypatch=None):
    """shots_report.json lists the upper-case numbers of shots_detect and shots_fit: the fast paths add none."""
    from frc_vision_scout import shots_fit
    det = sorted(k for k, v in vars(SD).items() if k.isupper() and isinstance(v, (int, float, tuple, list)))
    fit = sorted(k for k, v in vars(shots_fit).items() if k.isupper() and isinstance(v, (int, float)))
    assert det == ["ACC_V", "AREA_MAX", "AREA_MIN", "BG_MIN", "GAP_R0", "GAP_RV", "H", "H_HI", "H_LO", "MASK_RECTS",
                   "PENDING_GAP", "SPD_MAX", "SPD_MIN", "SPD_PREF", "S_MIN", "TOL0", "TOL_V", "TOP", "V_MIN"], det
    assert fit == ["BALL_R", "FL_MAX", "G", "SIG_HUB", "SIG_PX", "SIG_XY", "SIG_Z0", "Z0_MU"], fit


def test_enabled_defaults(monkeypatch):
    monkeypatch.delenv("FRC_SHOTS_FAST", raising=False)
    assert all(FAST.enabled(o) for o in FAST.DEFAULT)
    assert not FAST.enabled("blobs")
    monkeypatch.setenv("FRC_SHOTS_FAST", "0")
    assert not any(FAST.enabled(o) for o in FAST._OPTS)
    monkeypatch.setenv("FRC_SHOTS_FAST", "1")
    assert all(FAST.enabled(o) for o in FAST._ALL) and not FAST.enabled("blobs")
    monkeypatch.setenv("FRC_SHOTS_FAST", "link,pipe")
    assert FAST.enabled("link") and FAST.enabled("pipe") and not FAST.enabled("batch")
    monkeypatch.setenv("FRC_SHOTS_FAST", "batch")
    assert FAST.enabled("fit")
    monkeypatch.setenv("FRC_SHOTS_FAST", "nonsense")
    try:
        FAST.enabled("fit")
        raise AssertionError("unknown option accepted")
    except ValueError:
        pass


def _blob_frames(seed=3, n=120):
    """Per frame a blob list: a few ballistic balls in the image plus random clutter."""
    rs = np.random.RandomState(seed)
    balls = [(rs.uniform(100, 1800), rs.uniform(200, 500), rs.uniform(-12, 12), rs.uniform(-20, -5), rs.randint(0, 60))
             for _ in range(25)]
    out = []
    for f in range(n):
        bl = []
        for u0, v0, vu, vv, t0 in balls:
            t = f - t0
            if 0 <= t < 40 and rs.rand() > 0.1:
                bl.append((u0 + vu * t + rs.normal(0, 0.7), v0 + vv * t + 0.5 * SD.ACC_V * t * t + rs.normal(0, 0.7),
                           int(rs.randint(8, 40)), 5, 5))
        for _ in range(rs.randint(0, 15)):
            bl.append((rs.uniform(0, 1920), rs.uniform(0, 540), int(rs.randint(6, 50)), 4, 4))
        out.append((f, bl))
    return out


def _link(frames):
    lk = SD.Linker()
    chains = []
    for f, b in frames:
        chains += lk.step(f, b)
    chains += lk.flush()
    return [(c["f"], c["u"], c["v"], c["a"], c.get("gaps", 0)) for c in chains]


def test_linker_fast_equals_original(monkeypatch):
    for seed in (1, 2, 3):
        frames = _blob_frames(seed)
        monkeypatch.setenv("FRC_SHOTS_FAST", "0")
        ref = _link(frames)
        monkeypatch.setenv("FRC_SHOTS_FAST", "link")
        assert _link(frames) == ref
        assert len(ref) > 10


def test_components_list_equals_loop(monkeypatch):
    import cv2
    rs = np.random.RandomState(0)
    m = ((rs.rand(540, 1920) > 0.995) * 255).astype(np.uint8)
    m = cv2.dilate(m, np.ones((3, 3), np.uint8))
    bg = np.zeros_like(m)
    k3, k2 = np.ones((3, 3), np.uint8), np.ones((2, 2), np.uint8)
    monkeypatch.setenv("FRC_SHOTS_FAST", "0")
    ref = SD.frame_blobs(m, bg, k3, k2)
    monkeypatch.setenv("FRC_SHOTS_FAST", "cc")
    assert SD.frame_blobs(m, bg, k3, k2) == ref and len(ref) > 100


def test_components_single_thread_equal(monkeypatch=None):
    """mpool runs OpenCV single-threaded: the component labels and stats must be the same as multi-threaded."""
    import cv2
    rs = np.random.RandomState(4)
    m = ((rs.rand(540, 1920) > 0.97) * 255).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_DILATE, np.ones((2, 2), np.uint8))
    n0 = cv2.getNumThreads()
    try:
        cv2.setNumThreads(max(4, n0))
        a = cv2.connectedComponentsWithStats(m, connectivity=8)
        cv2.setNumThreads(1)
        b = cv2.connectedComponentsWithStats(m, connectivity=8)
    finally:
        cv2.setNumThreads(n0)
    assert a[0] == b[0] > 1000 and all(np.array_equal(x, y) for x, y in zip(a[1:], b[1:]))


def _video(n=40, seed=5):
    """Synthetic broadcast frames: grey carpet, a static yellow logo and moving yellow balls."""
    rs = np.random.RandomState(seed)
    out = []
    for i in range(n):
        fr = np.full((1080, 1920, 3), 90, np.uint8)
        fr[300:330, 900:1000] = (0, 220, 230)                       # static yellow: background
        for k in range(12):
            u = int(100 + 140 * k + 9 * i)
            v = int(450 - 6 * i + 0.25 * i * i + 3 * k) % 520
            fr[v:v + 6, u % 1900:u % 1900 + 6] = (10, 200, 220)
        fr[:540] = np.clip(fr[:540].astype(int) + rs.randint(-3, 4, fr[:540].shape), 0, 255).astype(np.uint8)
        out.append((i, fr))
    return out


def test_pipe_and_prefetch_equal_original(monkeypatch):
    vid = _video()

    def fake_iter_frames(match_id, start=0, stop=None, step=1):
        for i, fr in vid:
            if i >= start and (stop is None or i < stop):
                yield i, fr

    monkeypatch.setattr(SD, "iter_frames", fake_iter_frames)
    monkeypatch.setattr(SD, "_video_gone", lambda m: False)
    import cv2
    n_cv = cv2.getNumThreads()
    res = {}
    monkeypatch.setattr(FAST, "MASK_THREADS", 3)
    for opts in ("0", "pipe", "prefetch,pipe,cc", "prefetch", "mpool", "prefetch,pipe,mpool,cc"):
        monkeypatch.setenv("FRC_SHOTS_FAST", opts)
        res[opts] = list(SD.detect_blobs("synthetic", 8, 30))
    ref = res["0"]
    import cv2
    assert cv2.getNumThreads() == n_cv          # mpool restores OpenCV's thread count
    assert len(ref) == 22 and sum(len(b) for _, b in ref) > 50
    for k, v in res.items():
        assert v == ref, k


def test_early_stop_cleans_up(monkeypatch):
    """A caller that stops early (an error in linking or fitting) must not leave OpenCV single-threaded or a decode
    thread blocked: the background threads end and the mask pool restores OpenCV's thread count."""
    import gc
    import threading
    import time

    import cv2
    vid = _video()

    def fake_iter_frames(match_id, start=0, stop=None, step=1):
        for i, fr in vid:
            if i >= start and (stop is None or i < stop):
                yield i, fr

    monkeypatch.setattr(SD, "iter_frames", fake_iter_frames)
    monkeypatch.setattr(SD, "_video_gone", lambda m: False)
    monkeypatch.setattr(FAST, "MASK_THREADS", 3)
    monkeypatch.setenv("FRC_SHOTS_FAST", "prefetch,pipe,mpool")
    n_cv, n_th = cv2.getNumThreads(), threading.active_count()
    g = SD.detect_blobs("synthetic", 8, 30)
    next(g)
    g.close()
    del g
    gc.collect()
    for _ in range(50):
        if cv2.getNumThreads() == n_cv and threading.active_count() <= n_th:
            break
        time.sleep(0.1)
    assert cv2.getNumThreads() == n_cv and threading.active_count() <= n_th


def test_fitpool_equals_serial(monkeypatch):
    rs = np.random.RandomState(1)
    C = np.array([8.0, -6.0, 9.0])
    tracklets, rays = [], []
    for k in range(300):
        n = int(rs.randint(5, 12))
        f0 = int(rs.randint(60, 400))
        tracklets.append(np.arange(f0, f0 + n))
        d = rs.normal(size=(n, 3)) * 0.05 + np.array([0.3, 0.9, -0.3])
        rays.append(d / np.linalg.norm(d, axis=1, keepdims=True))
    tab = rs.uniform(1, 15, size=(500, 2))
    tab[100:120] = np.nan

    def fn(fl):
        return tab[np.clip(np.asarray(fl), 0, 499)]

    fns, priors = [fn, fn], [None, (0.6, 1.9, 0.35)]
    monkeypatch.setattr(FAST, "_ROW_POINTS", 20_000)                # many small jobs
    monkeypatch.setattr(FAST, "FIT_THREADS", 4)
    monkeypatch.setenv("FRC_SHOTS_FAST", "batch")
    ref = FAST.fit_anchored_many(tracklets, rays, C, 1500.0, fns, priors, 50)
    items = [(t, r, [(fn, None, (4.0, 4.0, 1.9)), (fn, (0.6, 1.9, 0.35), (12.0, 4.0, 1.9))]) for t, r in
             zip(tracklets, rays)]
    href = FAST.fit_anchored_hub_many(items, C, 1500.0, 50, 2, np.arange(4, 80, 2) / 30.0)
    monkeypatch.setenv("FRC_SHOTS_FAST", "batch,fitpool")
    got = FAST.fit_anchored_many(tracklets, rays, C, 1500.0, fns, priors, 50)
    hgot = FAST.fit_anchored_hub_many(items, C, 1500.0, 50, 2, np.arange(4, 80, 2) / 30.0)

    def same(a, b):
        if a is None or b is None:
            return a is b
        return all(np.array_equal(np.asarray(a[k]), np.asarray(b[k])) for k in a) and a.keys() == b.keys()

    assert all(same(x, y) for lr, lg in zip(ref, got) for x, y in zip(lr, lg))
    assert all(same(x, y) for lr, lg in zip(href, hgot) for x, y in zip(lr, lg))
    assert sum(x is not None for lr in ref for x in lr) > 400


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            mp = _Patch()
            try:
                v(mp)
            finally:
                mp.close()
            print(k, "ok", flush=True)
    print("ok")
