"""Hot spots of the shots, fuel and tracker stages written in Blood (experiment 106), used by default.

    FRC_NATIVE unset / blood    the kernels, from the libraries in native_src/lib (after a change of the sources: native_src/build.sh)
    FRC_NATIVE=off              the Python code

    solve_batch   shots_fastfit._solve_batch, the stacked robot-anchored flight fits
    free_fits     shots_fit.fit_free and fit_floor, a chain without a robot
    link_blobs    shots_detect.Linker over a whole range of frames
    fit_arc       view_launches.fit, the best flight per source through one arc
    follow_arcs   view_launches._follow_arcs, the chains of balls that move smoothly
    look          the project and radius of view_launches' cameras
    found_at, places, share, explain    view_launches.Picture: balls and yellow along a flight
    areas         view_launches.Counter._areas, the yellow around each counted flight
    smooth_slot   track.smooth_slot, a robot's path
    PathNet       prices for track_milp._fast, so that the solver gets few links or none (path_order, path_prices)
    read_bar      overlay.read_frame_values, the score bar of one frame
    BallFinder    view_balls.Finder and _frame_balls, moving yellow and the balls in it (ball_step, ball_moving, ball_open, ball_pieces)
    piece_links, piece_pairs    track_milp.candidate_links and coincident_pairs, pieces of track two by two

The Python code stays the reference and the fall back: same model and same choices; the numbers differ in the last digits,
because sums run in another order. Each spot asks use(kernel, ...) first and goes on in Python when that gives None: switched
off, no library (or one built from other sources), or an error inside the kernel. The last two are said once on stderr.
ctypes lets go of Python's lock during a call, so "fitpool" threads still help.
"""
from __future__ import annotations

import ctypes as ct
import functools
import hashlib
import os
import re
import sys
from pathlib import Path

import numpy as np

ENV, SRC = "FRC_NATIVE", Path(__file__).parent / "native_src"
LIB = SRC / "lib" / f"libkern_blood.{'dylib' if sys.platform == 'darwin' else 'so'}"
_LINK = ("big", "sbig", "seed_big", "vmin", "vmax", "seed_a", "seed_av", "gravity", "s0", "sr", "sv", "drift", "gate", "miss", "rlo", "rhi", "nmin")
# a: array (address, length), l / i: 64 / 32 bit integer, d: number; then what it returns
_TYPES = {"a": (ct.c_void_p, ct.c_size_t), "l": (ct.c_int64,), "i": (ct.c_int32,), "d": (ct.c_double,)}
_KERNELS = {"solve_batch": ("lllaaadddddaaaaaaaa", None), "fit_arc": ("laaaaialdaaaiaalaliaaaaa", "i"), "follow_arcs": ("aaaaaaa", "l"),
            "found_at": ("aaaaaaalaaaaa", "l"), "places": ("aaaaaaaaaaaa", "i"), "share": ("aaaaaaaa", "i"), "explain": ("aaaaaa", "i"),
            "look": ("aaaaa", "i"), "areas": ("aaaaaaaaaa", "i"),
            "link_blobs": ("aaaaaaa", "l"), "free_fits": ("aaadaaa", "i"),
            "piece_links": ("aaaaaaaaaa", "l"), "piece_pairs": ("aaaaaaaaaddaa", "l"), "smooth_slot": ("aaaaaallaa", "i"),
            "read_bar": ("alaaaaaaaaaa", "i"), "ball_step": ("aaaalaaaaaaaa", None), "ball_moving": ("aaalaaalda", None), "ball_open": ("aaa", None), "ball_colours": ("aa", None), "ball_count": ("aaa", None), "ball_distance": ("alla", None),
            "ball_pieces": ("aaaaaa", "l"), "path_order": ("aaaaaa", "l"), "path_prices": ("aaaaaaaaaalaaaaaaaaaaaaaaa", None)}


@functools.lru_cache(None)
def _language(v: str) -> str | None:
    v = v.strip().lower()
    if v in ("0", "off", "no", "false"):
        return None
    if v not in ("", "blood"):
        raise ValueError(f"{ENV}={v!r}: use blood or off")
    return "blood"


class KernelError(RuntimeError):
    """An error inside a kernel; its results are worthless."""


@functools.lru_cache(None)
def _warn(text: str) -> None:
    print(f"{ENV}: {text}; going on in Python", file=sys.stderr, flush=True)


def enabled() -> bool:
    """Not switched off (read at call time) and usable."""
    return _language(os.environ.get(ENV, "")) is not None and _lib() is not None


def use(name: str, *args):
    """What the kernel `name` below gives, or None: the caller goes on in Python."""
    if not enabled():
        return None
    try:
        return globals()[name](*args)
    except KernelError as e:
        _warn(f"{e}")
        return None


def attempt(what):
    """what(), or None like use()."""
    if not enabled():
        return None
    try:
        return what()
    except KernelError as e:
        _warn(f"{e}")
        return None


def sources() -> str:
    """What build.sh writes beside a library: the checksum of the sources it was built from."""
    return hashlib.sha256(b"".join(p.read_bytes() for p in sorted((SRC / "blood").glob("[a-z]*.blood")))).hexdigest()


def _avx2(info: Path = Path("/proc/cpuinfo")) -> bool:
    """The Linux library needs it; other systems have no such file and a library for their own processor."""
    try:
        return re.search(r"\bavx2\b", info.read_text()) is not None
    except OSError:
        return sys.platform != "linux"


@functools.lru_cache(None)
def _lib():
    mark = LIB.with_name(LIB.name + ".sources")
    if not LIB.exists() or not mark.exists() or mark.read_text().split()[0] != sources():
        _warn(f"{LIB} is {'built from other sources' if LIB.exists() else 'missing'}, run {SRC / 'build.sh'}")
        return None
    if not _avx2():                                            # it would load, and then end the whole process
        _warn("this processor has no AVX2")
        return None
    try:
        lib = ct.CDLL(str(LIB))
    except OSError as e:
        _warn(f"{LIB} does not load ({e})")
        return None
    for name, (args, back) in _KERNELS.items():
        fn = getattr(lib, name)
        fn.argtypes = [t for a in args for t in _TYPES[a]]
        fn.restype = None if back is None else _TYPES[back][0]
    lib.blood_last_trap_msg.restype = ct.c_char_p
    return lib


def _call(name: str, *args):
    """One kernel call. After an error (a bad index) a Blood function returns 0 as if all were well and only leaves a mark:
    look at it every time."""
    lib, flat = _lib(), []
    for a in args:
        if type(a) is np.ndarray:
            flat += (a.__array_interface__["data"][0], a.size)
        elif a is None:
            flat += (None, 0)
        else:
            flat.append(a)
    got = getattr(lib, name)(*flat)
    if lib.blood_cdylib_last_trap():
        raise KernelError(f"{name} (blood): {(lib.blood_last_trap_msg() or b'').decode()}")
    return got


def _f(a) -> np.ndarray:
    return np.ascontiguousarray(a, dtype=np.float64)


# ------------------------------------------------------------------------------------------------ score bar
class BarReader:
    """What read_bar needs besides the picture: boxes and templates of an overlay.GlyphClassifier."""

    def __init__(self, clf):
        from . import overlay as O
        self.y0, self.y1 = 952, 1072
        kinds = list(clf.kinds)
        box = [*(r for r, _ in O.BAR_PATCHES.values()), O.ARROW_BOXES["red"], O.ARROW_BOXES["blue"]]
        self.fields = [(name, kind) for name, (_, _, kind) in O.REGIONS.items()]
        field = [(*r, int(mode == "d"), kinds.index(kind)) for r, mode, kind in O.REGIONS.values()]
        self.box, self.field = np.array(box, np.int32), np.array(field, np.int32)
        assert min(self.box[:, 1].min(), self.field[:, 1].min()) >= self.y0 and max(self.box[:, 3].max(), self.field[:, 3].max()) <= self.y1
        for a in (self.box, self.field):
            a[:, [1, 3]] -= self.y0
        X, y = [np.ascontiguousarray(clf.kinds[k][0], np.float32) for k in kinds], [clf.kinds[k][1] for k in kinds]
        if any(x.shape[1] != O.GLYPH_W * O.GLYPH_H + 3 for x in X) or any(len(str(c)) != 1 or ord(str(c)) > 126 for t in y for c in t) or O.REJECT_DIST != 0.30:
            raise KernelError("read_bar: other templates than it was written for")
        self.tx, self.ty = np.concatenate(X), np.array([ord(str(c)) for t in y for c in t], np.uint8)
        self.kind = np.cumsum([0] + [len(t) for t in y], dtype=np.int64)
        self.area = [(x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in box[:3]]
        w, h = np.array([(x1 - x0, y1 - y0) for x0, y0, x1, y1 in box[3:]]).T
        self.ring, self.inner = (w - 2) * (h - 2) - (w - 10) * (h - 10), (w - 16) * (h - 16)
        self.seen, self.chars, self.n = np.zeros(7, np.int64), np.zeros(16 * len(field), np.uint8), np.full(len(field), -9, np.int32)
        self.won = np.zeros(16 * len(field), np.int32)
        self.last = np.zeros(sum(3 * (x1 - x0) * (y1 - y0) for (x0, y0, x1, y1), _, _ in O.REGIONS.values()), np.uint8)


def read_bar(b: BarReader, frame: np.ndarray):
    """(bar there, (arrow scores red, blue), {field: text, None = unreadable, ... = unsure})"""
    if frame.shape != (1080, 1920, 3) or not frame.flags.c_contiguous:
        raise KernelError("read_bar: another kind of picture")
    there = _call("read_bar", frame[b.y0:b.y1], 5760, b.box, b.field, b.tx, b.ty, b.kind, b.last, b.won, b.seen, b.chars, b.n)
    arrows = tuple(float(b.seen[3 + 2 * i] / b.ring[i]) if (1 - b.seen[4 + 2 * i] / b.inner[i]) > 0.15 else 0.0 for i in (0, 1))
    if not there:
        return False, arrows, {}
    s = b.chars.tobytes()
    return True, arrows, {name: s[16 * i:16 * i + k].decode() if k > 0 else ... if k == -2 else None for i, ((name, _), k) in enumerate(zip(b.fields, b.n.tolist()))}


# ------------------------------------------------------------------------------------------------ balls
@functools.lru_cache(None)
def ball_tables(low: tuple, high: tuple) -> tuple:
    """What OpenCV does here, looked up from OpenCV itself, because its builds differ (Intel's library on x86): (one bit a colour: inside low..high of
    HSV; the average of 20 bytes by their sum; half the width of every round shape, row by row; are distances counted in whole numbers)."""
    import cv2
    from .seasons.y2026 import view_balls as V
    bits = []
    for r in range(0, 256, 32):                   # 32 values of red at a time: 6 MB
        c = np.arange(r << 16, (r + 32) << 16, dtype=np.uint32)
        im = np.stack([c & 255, c >> 8 & 255, c >> 16], -1).astype(np.uint8).reshape(1024, 2048, 3)
        y = cv2.inRange(cv2.cvtColor(im, cv2.COLOR_BGR2HSV), low, high) > 0
        bits.append(np.packbits(y, bitorder="little"))
    bits = np.concatenate(bits)
    sure, may = np.empty_like(bits), np.empty_like(bits)
    _call("ball_colours", sure, may)
    if (sure & ~bits).any() or (bits & ~may).any():
        raise KernelError("ball_step: another yellow than it looks for")
    mean = np.clip(np.rint(np.arange(5101, dtype=np.float32) * np.float32(0.05)), 0, 255).astype(np.uint8)
    wide = []
    for rad in range(V.SPLIT.biggest * 3 // 4 + 4):
        n, k = 2 * rad + 1, V._ellipse(rad)[0]
        half = (k.sum(1).astype(np.int32) - 1) // 2
        x = np.abs(np.arange(n) - rad)
        if not np.array_equal(k > 0, x[None] <= half[:, None]):
            raise KernelError("ball_pieces: another round shape")
        wide.append(half)
    rng = np.random.default_rng(3)
    whole = None
    for _ in range(12):
        m = cv2.copyMakeBorder((cv2.GaussianBlur(rng.random((40, 60)).astype(np.float32), (0, 0), 3) > .47).astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT)
        d = cv2.distanceTransform(m, cv2.DIST_L2, 5)
        q = d * 65536
        now = bool((q == np.rint(q)).all() and _chamfer(m, True, d)), _chamfer(m, False, d)
        whole = now if whole is None else (whole[0] and now[0], whole[1] and now[1])
    if not any(whole):
        raise KernelError("ball_pieces: OpenCV measures distances in another way")
    return bits, mean, np.concatenate(wide), whole[0]


def _chamfer(m: np.ndarray, whole: bool, want: np.ndarray) -> bool:
    """Does the kernel's distance (whole numbers or not) equal OpenCV's?"""
    got = np.empty(m.shape, np.float32)
    _call("ball_distance", m, m.shape[1], int(whole), got)
    return np.array_equal(got, want)


def _area_rows(h: int) -> tuple:
    """OpenCV's INTER_AREA from h rows to h // 5: (row, row it goes to, its weight), in order."""
    n, got = h // 5, []
    k = h / n
    for d in range(n):
        a, b = d * k, d * k + k
        cell = min(k, h - a)
        s2 = min(int(np.floor(b)), h - 1)
        s1 = min(int(np.ceil(a)), s2)
        if s1 - a > 1e-3:
            got.append((s1 - 1, d, (s1 - a) / cell))
        got += [(s, d, 1.0 / cell) for s in range(s1, s2)]
        if b - s2 > 1e-3:
            got.append((s2, d, min(min(b - s2, 1.0), cell) / cell))
    f, t, w = zip(*got)
    return np.array(f, np.int32), np.array(t, np.int32), np.array(w, np.float32)


class BallFinder:
    """The kernels behind view_balls.Finder for one area of h rows."""

    def __init__(self, h: int, blank: tuple):
        from .seasons.y2026 import view_balls as V
        import cv2
        self.shrink = (None, None, None) if h % 5 == 0 else _area_rows(h)
        self.rows = np.ascontiguousarray(cv2.resize(np.arange(h // 5, dtype=np.float32)[:, None], (1, h), interpolation=cv2.INTER_NEAREST)[:, 0], np.int32)
        self.h, self.blank, self.V = h, np.array(blank, np.int32).reshape(-1, 4).clip(0, None), V
        self.blank[:, [1, 3]], self.blank[:, [0, 2]] = self.blank[:, [1, 3]].clip(0, h), self.blank[:, [0, 2]].clip(0, 1920)
        self.table, self.mean = ball_tables(V.LOW, V.HIGH)[:2]
        im = np.random.default_rng(4).integers(0, 256, (h, 1920, 3), dtype=np.uint8)
        self.mv = np.full(h * 240, 255, np.uint8)
        self.short, self.long = np.zeros((4, h * 240), np.uint8), np.zeros((7, h * 240), np.uint8)      # how often yellow, in bit planes
        if self.V.SHORT_MAX > 15 or 2 * self.V.SHORT + 1 > 15 or 2 * (self.V.LONG + self.V.SHORT + 1) // self.V.LONG_STEP + 2 > 127:
            raise KernelError("ball_step: longer windows than it can count")
        if not np.array_equal(self.step(im, None, True)[2], cv2.resize(im, (480, h // 5), interpolation=cv2.INTER_AREA)):
            raise KernelError("ball_step: OpenCV shrinks pictures in another way")
        self.mv[:], self.short[:] = 255, 0            # nothing has been yellow yet

    def step(self, band: np.ndarray, old, want_small: bool) -> tuple:
        """(the frame's yellow, what moves in the window it completes, small picture or None). old: the yellow of the frame that leaves the window."""
        if band.shape != (self.h, 1920, 3) or band.dtype != np.uint8:
            raise KernelError("ball_step: another kind of picture")
        n = self.h * 240
        now, small = np.empty(n, np.uint8), np.empty((self.h // 5, 480, 3), np.uint8) if want_small else None
        _call("ball_step", np.ascontiguousarray(band), self.table, self.blank.ravel(), old, self.V.SHORT_MAX, self.mean, *self.shrink, self.short, now, self.mv,
              small)
        return now, self.mv.copy(), small

    def sample(self, come, go) -> None:
        """The yellow of a frame that is now one of the samples, and of one that no longer is (None: none)."""
        _call("ball_count", come, go, self.long)

    def moving(self, now, moving, small, total, n: int) -> np.ndarray:
        """The packed yellow that is not background; n: samples in long and total, 0 = too few."""
        import math
        out = np.empty_like(now)
        _call("ball_moving", now, moving, self.long, math.ceil(self.V.LONG_SHARE * n), small, total, self.rows, n, float(self.V.DIFFERS), out)
        return out


def ball_open(fg: np.ndarray, mask: tuple) -> tuple[np.ndarray, np.ndarray]:
    """(the packed picture opened by 3 x 3, its half-size mask) as view_balls._frame_balls makes them."""
    h = fg.size // 240
    if mask[1] != 960 or 2 * mask[0] > h:
        raise KernelError("ball_open: another mask")
    out, half = np.empty(fg.size, np.uint8), np.empty(mask[0] * 120, np.uint8)
    _call("ball_open", np.ascontiguousarray(fg), out, half)
    return out, half


def ball_pieces(opened: np.ndarray, area) -> tuple[np.ndarray, np.ndarray] | None:
    """The balls of an opened picture: (rows u, v, radius, piece x, y, area, width, height, cores in it; core length, cos, sin of each). None: a
    piece in it is for Python."""
    from .seasons.y2026 import view_balls as V
    h, (_, _, wide, whole) = opened.size // 240, ball_tables(V.LOW, V.HIGH)
    room, pixels = 4096, max(int(np.bitwise_count(opened).sum()) * 3, 1)
    while True:
        core, px, at = np.empty((room, 13)), np.empty((pixels, 2), np.int32), np.empty(room + 1, np.int64)
        n = _call("ball_pieces", opened, np.array([h, V.PIECE_MIN, area.biggest, int(whole), room, pixels], np.int64), wide, core, px, at)
        if n != -1:
            break
        room *= 4
    if n == -3:
        return None
    if n < 0:
        raise KernelError("ball_pieces: a piece larger than it has round shapes for")
    core, c = core[:n], core[:n, [9, 10, 10, 11]].copy()
    if not n:
        return core[:, :9], np.zeros((0, 3))

    def exact(rows):
        for i in rows:                            # as view_balls._cores: the last digits depend on the order of the sums
            q = px[at[i]:at[i + 1]]
            z = np.empty((len(q), 2))
            z[:, 0], z[:, 1] = q[:, 0], q[:, 1]
            z -= (float(q[:, 0].sum()) / len(q), float(q[:, 1].sum()) / len(q))
            c[i] = (np.dot(z.T, z) * (1.0 / (len(q) - 1))).ravel()

    exact(np.flatnonzero(core[:, 12]))
    s = V._shape(c)
    f = s.astype(np.float32)                      # what is stored: is a number so close to the middle between two that the digits decide?
    near = np.abs(np.abs(s - f) - np.spacing(np.abs(f)).astype(float) / 2) < 1e-10 * np.maximum(np.abs(s), 1e-3)
    if len(again := np.flatnonzero(near.any(1) & (core[:, 12] == 0) & (np.diff(at[:n + 1]) > 2))):
        exact(again)
        s[again] = V._shape(c[again])
    return core[:, :9], s


# ------------------------------------------------------------------------------------------------ shots
def solve_batch(d, frames, C, f, fps, fl, xy, priors, hub=None, th_h=None):
    """shots_fastfit._solve_batch without its trajectory points: th (T,R,6), res (T,R), rms (T,R)."""
    from .seasons.y2026.shots_fit import G, SIG_HUB, SIG_PX
    T, n, _ = d.shape
    R = fl.shape[1]
    th, res, rms = np.empty((T, R, 6)), np.empty((T, R)), np.empty((T, R))
    _call("solve_batch", T, n, R, _f(d), _f(frames), _f(C), f, fps, G, SIG_PX, SIG_HUB, _f(fl), _f(xy), _f(priors),
          *((None, None) if hub is None else (_f(hub), _f(th_h))), th, res, rms)
    return th, res, rms


def free_fits(rays, tau, C, f) -> tuple[float, float, np.ndarray]:
    """shots_fit: (fit_free's rms, fit_floor's rms, the rolling ball's x, y a point)."""
    from .seasons.y2026.shots_fit import BALL_R, G
    out, floor = np.empty(2), np.empty((len(tau), 2))
    _call("free_fits", _f(rays), _f(tau), _f(C), f, np.array([G, BALL_R]), out, floor)
    return float(out[0]), float(out[1]), floor


def link_blobs(frames: list, blobs: list) -> list[dict]:
    """The chains that shots_detect.Linker gives for these frames (step after step, then flush), in its order."""
    from .seasons.y2026 import shots_detect as S
    if not frames:
        return []
    b = np.array([x for rows in blobs for x in rows], float).reshape(-1, 5)
    start = np.cumsum([0] + [len(rows) for rows in blobs], dtype=np.int64)
    k = np.array([S.SPD_MIN, S.SPD_MAX, S.ACC_V, S.TOL0, S.TOL_V, S.SPD_PREF, S.PENDING_GAP, S.GAP_R0, S.GAP_RV], float)
    chains, points = len(b) + 1, 3 * len(b) + 3               # a blob is the middle of one triplet at most
    cs, pf, pb = np.empty(chains + 1, np.int64), np.empty(points, np.int64), np.empty(points, np.int64)
    n = _call("link_blobs", np.array(frames, np.int64), start, b[:, :2].copy(), k, cs, pf, pb)
    if n < 0:
        raise KernelError("link_blobs: more chains than there is room for")
    s, u, v, a = cs[:n + 1].tolist(), *(b[pb[:cs[n]], c] for c in range(3))
    return [dict(f=pf[p:q], u=u[p:q], v=v[p:q], a=a[p:q]) for p, q in zip(s, s[1:])]


# ------------------------------------------------------------------------------------------------ fuel from the views
def _constants(src=None) -> np.ndarray:
    from .seasons.y2026 import view_launches as V
    return _constants_at(V.fps(), V.REACH if src is None else src.reach)


@functools.lru_cache(8)
def _constants_at(fps: float, reach: float) -> np.ndarray:    # by the rate: a process may work on matches of several
    from .seasons.y2026 import view_launches as V
    return np.array([V.G, V.BALL_R, fps, *V.HUBS[0], *V.HUBS[1], V.HUB_Z, *V.OWN_X, V.T_HUB, V.RISE, V.RISE_SD, V.PASS_TO, V.PASS_S, V.PASS_MAX,
                     *V.PASS_SD, V.HUB_NEAR, V.NOT_THEIRS, reach, *V.SPEEDS, V.SIZE_SD, V.SIZE_MAX, V.GEO.FIELD_LENGTH, *V.ROBOT[:2]], float)


@functools.lru_cache(None)
def _gates() -> tuple:
    from .seasons.y2026 import view_launches as V
    return np.array([V.GATE, V.GATE_NEAR, V.GATE_PX, V.SIZE_LO, V.SIZE_HI], float), _f(V._DISC)


def _camera(cam) -> np.ndarray:
    """kind (0 alliance view, 1 field camera), f, C, R, then k1, k2 or t, k, then fx, fy, cx, cy; kept on the camera."""
    if (got := getattr(cam, "_native", None)) is None:
        if field := hasattr(cam, "cam"):
            lens = (*cam.t, *cam.cam.k[:3], cam.cam.fx, cam.cam.fy, cam.cam.cx, cam.cam.cy + cam.down)
        else:
            lens = (cam.k1, cam.k2, cam.K[0, 0], cam.K[1, 1], cam.K[0, 2], cam.K[1, 2])
        got = cam._native = np.array([float(field), cam.f, *cam.C, *cam.R.ravel(), *lens], float)
    return got


def _sources(src):
    """(arrays, first frame, homeward) of a view_launches.Sources, kept on it."""
    if (got := getattr(src, "_native", None)) is None:
        got = src._native = (tuple(_f(x) for x in (src.xy, src.loose, src.fixed, src.sd)), float(src.f0),
                             int(not isinstance(src.expected, functools.partial)))
    return got


@functools.lru_cache(None)
def _leads(field: bool) -> np.ndarray:
    from .seasons.y2026 import view_launches as V
    return _f(V.LEADS_FIELD if field else V.LEADS)


def fit_arc(arc, cam, src, prior, leads, only, planes) -> dict:
    """view_launches.fit. prior: None or src.expected (toward the hub), or a view_launches.like."""
    from .seasons.y2026 import view_launches as V
    like = None
    if prior is not None and prior is not src.expected:
        k, vel, spread = prior.like
        like = np.array([k, *vel, *spread], float)
    every = _leads(len(cam.ends) > 1)
    (xy, loose, fixed, sd), f0, homeward = _sources(src)
    planes = V.ray_planes(cam, arc[:, 1:3]) if planes is None else planes
    leads = None if leads is None else _f(leads)
    chi, at, rms, A, Ve = np.empty(10), np.empty(10), np.empty(10), np.empty((10, 3)), np.empty((10, 3))
    if _call("fit_arc", len(arc), _f(arc), _f(planes), _constants(src), _camera(cam), sum(1 << e for e in cam.ends), xy, len(xy), f0,
             loose, fixed, sd, homeward, like, every, len(every), leads, 0 if leads is None else len(leads),
             -1 if only is None else int(only), chi, at, rms, A, Ve):
        raise KernelError("fit_arc: more hypotheses than it has room for")
    if only is None and len(cam.ends) == 2:       # the kernel knows the line of the own side, not which positions were only carried on
        for z in range(6):
            if chi[z] < 1e6 and src.maybe_home(z, at[z]) and src.scoring(z, at[z], A[z], Ve[z]):
                chi[z] -= V.NOT_THEIRS
    return dict(chi=chi, f0=at, A=A, V=Ve, rms=rms)


def follow_arcs(f, X, r, p) -> list:
    """view_launches._follow_arcs."""
    q, f, X, r = np.array([p[k] for k in _LINK], float), np.ascontiguousarray(f, np.int64), _f(X), _f(r)
    chains, balls = len(f) + 64, 8 * len(f) + 1024
    while True:                                   # -1: more chains than there is room for
        err, start, det = np.empty(chains), np.empty(chains + 1, np.int64), np.empty(balls, np.int64)
        n = _call("follow_arcs", f, X, r, q, err, start, det)
        if n >= 0:
            break
        chains, balls = 2 * chains, 2 * balls
    s = start[:n + 1].tolist()
    return [(det[a:b], x) for a, b, x in zip(s, s[1:], err[:n].tolist())]


def _balls(pic) -> tuple:
    """(balls, first ball of every frame, first frame, pane) of a view_launches.Picture, kept on it."""
    if (got := getattr(pic, "_native", None)) is None:
        d, w = _f(pic.d), pic.pane
        f = d[:, 0].astype(np.int64)
        if (np.diff(f) < 0).any():
            raise KernelError("found_at: the balls are not in the order of their frames")
        start = np.searchsorted(f, np.arange(f[0], f[-1] + 2)).astype(np.int64)
        pane = np.array([w.left, w.right, w.top, w.bottom, *(x for box in w.hidden for x in box)], float)
        got = pic._native = d, start, int(f[0]), pane
    return got


def _blind(pic) -> tuple:
    """(the places where balls are never found, px a cell, limits of the depths, rows, columns) of a picture that has learned
    them (Picture.learn_blind)."""
    if (b := getattr(pic, "blind", None)) is None:
        return None, None
    from .seasons.y2026 import view_launches as V
    if V.BLIND != -2 or len(V.BLIND_DEPTH) != 2 or b.dtype != bool:
        raise KernelError("found_at: another kind of blind places")
    return np.ascontiguousarray(b).view(np.uint8), np.array([V.BLIND_CELL, *V.BLIND_DEPTH, *b.shape[1:]], float)


def _yellow(y, first: int) -> tuple:
    """(yellow, taken, shape) of a view_launches.Yellow; `taken` is written to, so it must be the array itself."""
    if not (y.any.flags.c_contiguous and y.taken.flags.c_contiguous and y.any.dtype == y.taken.dtype == np.uint8):
        raise KernelError("the yellow masks are not one block of bytes")
    return y.any, y.taken, np.array([*y.any.shape, y.x0, y.shape[2], first], np.int64)


def _flight(A, V, f0) -> np.ndarray:
    return np.array([*A, *V, f0], float)


def look(cam, X) -> tuple[np.ndarray, np.ndarray]:
    """(project(X), radius(X)) of a view_launches camera."""
    X = np.ascontiguousarray(np.atleast_2d(X), np.float64)
    uv, q = np.empty((len(X), 2)), np.empty(len(X))
    _call("look", X, _constants(), _camera(cam), uv, q)
    return uv, q


def found_at(pic, A, V, f0, t):
    """Picture.found_at."""
    (d, start, first, pane), t = _balls(pic), _f(t)
    to, jo = np.empty(len(t)), np.empty(len(t), np.int64)
    n = _call("found_at", t, _flight(A, V, f0), _constants(), _camera(pic.cam), pane, _gates()[0], start, first, d, *_blind(pic), to, jo)
    return to[:n], jo[:n]


def places(pic, A, V, f0, t, j, motion: bool):
    """Picture.places, or Picture.hidden without the motion."""
    n, (any_, _, ys) = len(t), _yellow(pic.yellow, pic.first)
    uv, q, lump, move = np.empty((n, 2)), np.empty(n), np.empty(n, np.uint8), np.empty((n, 2)) if motion else None
    _call("places", _f(t), np.ascontiguousarray(j, np.int64), _flight(A, V, f0), _constants(), _camera(pic.cam), _gates()[1], any_, ys, uv, q, lump, move)
    return (uv, move, q, lump.astype(bool)) if motion else (uv, q, lump.astype(bool))


def share(pic, t, uv, q, free: bool) -> np.ndarray:
    """Picture.share."""
    (any_, taken, ys), out = _yellow(pic.yellow, pic.first), np.empty(len(q))
    _call("share", _f(t), _f(uv), _f(q), _gates()[1], any_, taken if free else None, ys, out)
    return out


def explain(pic, r: dict) -> bool:
    """Picture.explain: the yellow part."""
    _, taken, ys = _yellow(pic.yellow, pic.first)
    _call("explain", _f(r["t"]), _f(r["uv"]), _f(r["move"]), _f(r["q"]), ys, taken)
    return True


def areas(pic, flights: list[dict]) -> np.ndarray:
    """Counter._areas of these flights (NaN: too few frames clear of the others)."""
    any_, _, ys = _yellow(pic.yellow, pic.first)
    at, out = np.cumsum([0] + [len(r["t"]) for r in flights], dtype=np.int64), np.empty(len(flights))
    t, uv, move, q, seen, j = (np.concatenate([r[k] for r in flights]) for k in ("t", "uv", "move", "q", "seen", "j"))
    mid = np.where((j >= 0)[:, None], pic.d[j, 1:3], uv)
    _call("areas", at, _f(t), _f(uv), _f(move), _f(q), np.ascontiguousarray(seen, np.uint8), _f(mid), any_, ys, out)
    return out


# ------------------------------------------------------------------------------------------------ tracker
def smooth_slot(frames, meas: dict, pseudo: dict, stop: int, steps, noise):
    """track.smooth_slot. steps: F in the match and after `stop`; noise: Q in the match, while coasting, after `stop`."""
    n, at = len(frames), {f: k for k, f in enumerate(frames.tolist())}

    def rows(m: dict):
        flag, z = np.zeros(n, np.uint8), np.zeros((n, 6))
        got = [(at[f], zR) for f, zR in m.items() if f in at]
        if got:
            i = [k for k, _ in got]
            flag[i] = 1
            z[i, :2], z[i, 2:] = np.array([zR[0] for _, zR in got]), np.array([zR[1] for _, zR in got]).reshape(-1, 4)
        return flag, z

    seen, z = rows(meas)
    forced, zf = rows(pseudo) if pseudo else (None, None)
    z0 = np.zeros((1, 6))
    z0[0, :2] = meas[min(meas)][0]                            # it may lie outside `frames`
    x, used = np.empty((n, 4)), np.empty(n, np.uint8)
    _call("smooth_slot", seen, np.r_[z, z0], forced, zf, _f(steps), _f(noise), stop, n, x, used)
    return x, used.astype(bool)


def _i(a) -> np.ndarray:
    return np.ascontiguousarray(a, dtype=np.int64)


def piece_links(f0, f1, ends, cov0, cov1, order, relax):
    """The loop of track_milp.candidate_links: cost, first and second piece of every link."""
    from . import config as cfg, track_milp as M
    k = [cfg.FPS, M.MAXGAP_S * cfg.FPS, M.VMAX, *((0, 0, 0, 0, 0, 0, 0.6) if relax is None else (
        1, relax.overlap, relax.overlap_share, relax.slack, relax.slack_cost, relax.overlap_cost, relax.jump))]
    room = 64 * len(f0) + 1024
    while True:
        c, a, b = np.empty(room), np.empty(room, np.int64), np.empty(room, np.int64)
        n = _call("piece_links", _i(f0), _i(f1), _f(ends), *(_f(x.reshape(-1, 4)[:, [0, 1, 3]]) for x in (cov0, cov1)), _i(order), np.array(k, float), c, a, b)
        if n <= room:
            return c[:n], a[:n], b[:n]
        room = n


def piece_pairs(tracks, tl, F, P, W) -> list[tuple[int, int]]:
    """track_milp.coincident_pairs."""
    from . import track_milp as M
    f0, tid = _i(tl.f0), tl.tid.tolist()
    at = np.cumsum([0] + [len(t["frames"]) for t in tracks], dtype=np.int64)
    fr, det = (np.array([x for t in tracks for x in t[k]], np.int64) for k in ("frames", "dets"))
    up = np.diff(fr) > 0
    up[at[1:-1][(at[1:-1] > 0) & (at[1:-1] < len(fr))] - 1] = True
    if not up.all():
        raise KernelError("piece_pairs: the frames of a piece do not rise")
    room = 16 * len(tracks) + 1024
    while True:
        a, b = np.empty(room, np.int64), np.empty(room, np.int64)
        n = _call("piece_pairs", f0, _i(tl.f1), _i(np.argsort(tl.f0.to_numpy())), at, fr, det, _f(F), _f(P), _f(W), M.SAME_M, M.SAME_BOX, a, b)
        if n <= room:
            return [(int(tid[x]), int(tid[y])) for x, y in zip(a[:n].tolist(), b[:n].tolist())]
        room = n


ROUNDS = 2000                                                  # steps for the prices at most; 300 to 600 do


class PathNet:
    """The stitching model (track_milp._build) as what it is, robots' paths through pieces that exclude each other.

    Give every row "at most one of these" a price; then each robot takes its cheapest path on its own, and the paths' cost less
    the prices is a lower bound on the model's cost (Lagrange). search() looks for the prices with the highest bound. Often the
    paths themselves break no row at the end: a solution as cheap as the bound is the best one, without a solver."""
    FAR = 1e6                                                  # cost of "no way"; costs are far below it

    def __init__(self, c, is_u, A_eq, b_eq, A_ub, group):
        A, u, n = A_eq.tocsc(), np.flatnonzero(is_u), int(is_u.sum())
        g, self.group = len(b_eq) // 2 - n, np.asarray(group)
        # every other column has two rows: 2k (into piece k) and 2k' + 1 (out of k'), or one of these and a group's source or sink
        rest = np.flatnonzero(~is_u)
        rows = np.sort(A[:, rest].indices.reshape(-1, 2), axis=1)
        inner = rows[:, 1] < 2 * n
        ends, link = rows[~inner, 0], rows[inner]
        first = ends % 2 == 0
        self.u, self.link, self.s, self.e = u, rest[inner], *(np.full(n, -1) for _ in range(2))
        self.s[ends[first] // 2], self.e[ends[~first] // 2] = rest[~inner][first], rest[~inner][~first]
        odd = link[:, 0] % 2
        a, b = np.where(odd, link[:, 0], link[:, 1]) // 2, np.where(odd, link[:, 1], link[:, 0]) // 2
        place = np.empty(n, np.int64)
        if _call("path_order", _i(a), _i(b), place, np.empty(n, np.int64), np.empty(n + 1, np.int64), np.empty(len(a) + n, np.int64)) != n:
            raise KernelError("path_order: links go round in a circle")
        self.order = np.lexsort((place, self.group))           # group after group, links forward
        self.pos = np.empty(n, np.int64)
        self.pos[self.order] = np.arange(n)
        a, b = self.pos[a], self.pos[b]
        self.sorted = np.argsort(b, kind="stable")             # the links into the first node, the second, ...
        self.frm, self.cost = _i(a[self.sorted]), _f(c[self.link[self.sorted]])
        self.ptr = np.concatenate([[0], np.cumsum(np.bincount(b, minlength=n))]).astype(np.int64)
        self.gp = _i(np.searchsorted(self.group[self.order], np.arange(g + 1)))
        self.cap = _f(b_eq[2 * n::2])
        self.costs = [_f(np.where(j >= 0, c[j], self.FAR)[self.order]) for j in (u, self.s, self.e)]
        rows = A_ub[:, u]
        self.rn, self.rp = _i(self.pos[rows.indices]), _i(rows.indptr)
        self.n, self.cols = n, len(c)

    def search(self, z, rounds: int):
        """From prices z (None: all 0), `rounds` steps at most. Returns (bound, cost of a solution or None, prices, the solution)."""
        n, g = self.n, len(self.cap)
        z = np.zeros(len(self.rp) - 1) if z is None else np.maximum(_f(z), 0.0)
        f, i = (lambda k=n: np.empty(k)), (lambda k=n: np.empty(k, np.int64))
        self.come, self.upto, self.onward, self.best, on, by, out = f(), f(), f(), f(g), i(), i(), f(3)
        _call("path_prices", self.gp, self.cap, self.ptr, self.frm, self.cost, *self.costs, self.rp, self.rn, rounds, np.array([self.FAR, 0.1, 0.5, 2000.0, 1e-8]),
              z := z.copy(), self.come, self.upto, self.onward, self.best, i(g), i(), f(), f(), f(), f(len(z)), on, by, out)
        self.rounds = int(out[2])
        if out[1] >= self.FAR:
            return out[0], None, z, None
        x, used = np.zeros(self.cols), np.flatnonzero(on)
        x[self.u[self.order[used]]] = 1
        x[self.link[self.sorted[by[used[by[used] >= 0]]]]] = 1
        x[self.s[self.order[used[by[used] < 0]]]] = 1
        more = np.zeros(n, bool)                               # goes on to another piece
        more[self.frm[by[used[by[used] >= 0]]]] = True
        x[self.e[self.order[used[~more[used]]]]] = 1
        return out[0], float(out[1]), z, x

    def duals(self, z) -> tuple[np.ndarray, np.ndarray]:
        """The solver's prices of the model's rows (A_eq, A_ub) that belong to z after search()."""
        y = np.zeros(2 * self.n + 2 * len(self.cap))
        y[0:2 * self.n:2], y[1:2 * self.n:2] = -self.come[self.pos], self.upto[self.pos]
        y[2 * self.n + 1::2] = self.best
        return y, -z

    def dearer(self) -> np.ndarray:
        """For every column, by how much the best path through it costs more than its group's best path. A solution that uses it
        costs at least the bound and this much."""
        gain, node = np.zeros(self.cols), (self.upto - self.come)  # node: a piece's own cost with its prices
        best = self.best[self.group[self.order]]
        b = np.repeat(np.arange(self.n), np.diff(self.ptr))
        gain[self.link[self.sorted]] = self.upto[self.frm] + self.cost + node[b] + self.onward[b] - best[b]
        for cols, way in ((self.u, self.upto + self.onward), (self.s, self.costs[1] + node + self.onward), (self.e, self.upto + self.costs[2])):
            j = cols[self.order]
            gain[j[j >= 0]] = (way - best)[j >= 0]
        return gain


def stitch(c, is_u, A_eq, b_eq, A_ub, group, core: bool, info: dict):
    """Prices for track_milp._fast: (x, prices of the rows of A_eq, of A_ub, dearer), or None: not found this way.
    x: the optimum of the LP relaxation, or None: the paths go on breaking rows, as far as the prices go (then mostly there is no
    0/1 optimum of the LP; only with core). The caller checks bound and x against every column, as it checks the solver's.
    Not for groups of several robots: their cheapest paths are all the same one."""
    if len(c) == 0 or (b_eq[2 * int(is_u.sum())::2] != 1).any():
        return None
    net = PathNet(c, is_u, A_eq, b_eq, A_ub, group)
    bound, cost, z, x = net.search(None, ROUNDS)
    info["price_rounds"] = net.rounds
    if x is None or cost - bound > 1e-7:
        if not core:
            return None
        x = None
    return x, *net.duals(z), net.dearer()
