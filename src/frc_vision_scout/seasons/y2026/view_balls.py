"""Flying balls in the two alliance views, step 1 of view_launches.py (experiment 94, opt-in there).

Per frame, rows ROWS[0]..ROWS[1] of the canonical frame (both views, above the score bar):
  yellow      HSV inside LOW..HIGH.
  background  a pixel yellow in 14 of the 15 frames around, or in 85 % of the frames within 5 s (every LONG_STEP-th),
              is dropped, unless its colour differs clearly from its own average there: at provincials the lit wall is
              itself yellowish, and balls in front of it must stay.
  pieces      connected components, cut into "cores" where the distance to the piece's edge is over 0.7 of its largest:
              two touching balls have two cores, one motion-blurred ball has one long core. What the large cores do not
              cover is searched again for smaller balls.
A fast stream covers the pixels on its path for up to about 80 % of the time, so a short background window alone would
delete it.

detections: float32 rows (frame, view, u, v, radius, core length, cos, sin, piece area, piece width, piece height, cores
in the piece); view 0 = left, 1 = right; u, v in view pixels (views.py: x - view x0, y - 540). masks: the yellow that was
kept, half size, packed bits, one row per frame.
"""
from __future__ import annotations

import math
import os
import zipfile
import zlib
from collections import deque
from dataclasses import asdict, dataclass
from functools import lru_cache

import cv2
import numpy as np

from ... import timing as TM
from ...interlace import row_comb

ROWS = (540, 905)
RIGHT_X0 = 964                                   # first column of the right view (views._SPLIT)
LOW, HIGH = (12, 70, 80), (37, 255, 255)         # OpenCV hue, saturation, value
SHORT, SHORT_MAX = 7, 14                         # +-frames; yellow this often of 15 = standing still
COMB, COMB_FRAMES = 1.0, 14                      # row_comb over this: interlaced; frames it is measured on
LONG, LONG_STEP, LONG_SHARE, LONG_MIN = 150, 5, 0.85, 20
PIECE_MIN = 20                                   # px: smaller pieces are specks no flight can use
DIFFERS = 38                                     # grey levels (largest of B, G, R) from the pixel's own average
COLUMNS = ("frame", "view", "u", "v", "radius", "length", "cos", "sin", "area", "width", "height", "cores")
MASK_SHAPE = (182, 960)
_K3 = np.ones((3, 3), np.uint8)


@dataclass(frozen=True)
class Area:
    """A part of the frame that is searched: one camera picture or two side by side."""
    rows: tuple = ROWS
    left: tuple = (0, RIGHT_X0)              # first column of the left and of the right picture (one picture: (0,))
    middle: int = 960                        # a piece whose centre lies right of this belongs to the right picture
    blank: tuple = ((952, 0, 966, 365),)     # x0, y0, x1, y1 (y from the area's first row): the line between, graphics
    mask: tuple = MASK_SHAPE                 # the kept yellow, half size
    biggest: int = 330                       # px: larger pieces are no balls


SPLIT = Area()
GREY_ROWS, GREY_STEP = 150, 60                    # rows searched for a title banner; every so many frames
FIELD = Area(rows=(0, 540), left=(0,), blank=(), mask=(270, 960))       # the field camera's window in a canonical frame


def field_area(spec=None, match_id: str | None = None) -> Area:
    """The one field camera in a raw frame: all rows that show it (layout.camera_rows), without the score bar. spec: the match's layout; None =
    Houston's and California's, whose camera ends at the stone strip. match_id: the bar as it is in that match (layout.bar_kind)."""
    from . import BARS
    from ...layout import COMPOSITES, FIELD_ROWS, bar_boxes, camera_rows

    spec = COMPOSITES["cmp2026"] if spec is None else spec
    a, b = camera_rows(spec)
    if spec.bar in BARS:      # a bar drawn over the field picture: the field window, with or without the views below it. The rows above it gave no better count
        a, b = spec.field_y0, spec.field_y0 + FIELD_ROWS
    boxes = tuple((x0, max(y0, a) - a, x1, min(y1, b) - a) for x0, y0, x1, y1 in bar_boxes(spec, match_id) if max(y0, a) < min(y1, b))
    return Area(rows=(a, b), left=(0,), blank=boxes, mask=((b - a) // 2, 960))


@lru_cache(maxsize=None)
def _ellipse(rad: int) -> tuple[np.ndarray, np.ndarray]:
    """(the round kernel of this radius, its opposite)"""
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rad + 1, 2 * rad + 1))
    return k, 1 - k


def _clear_round(m: np.ndarray, x: int, y: int, rad: int) -> None:
    """Delete from m what the round kernel covers when it stands on pixel (x, y)."""
    x0, y0 = max(x - rad, 0), max(y - rad, 0)
    part = m[y0:y + rad + 1, x0:x + rad + 1]
    c, r = x0 - x + rad, y0 - y + rad
    part &= _ellipse(rad)[1][r:r + part.shape[0], c:c + part.shape[1]]


def _cores(m: np.ndarray, out: list, covs: list) -> int:
    """The balls of one connected piece m (0/1 with an empty border of one pixel) go to out as (u, v, radius) and to covs as
    the spread of their core; how many there are."""
    found = 0
    for depth in range(3):
        dist = cv2.distanceTransform(m, cv2.DIST_L2, 5)
        top = cv2.minMaxLoc(dist)[1]
        if top < 1.9:
            break
        n, lab = cv2.connectedComponents((dist > max(0.7 * top, 1.2)).view(np.uint8), connectivity=8)
        ys, xs = lab.nonzero()
        cores = []                                             # pixels of each core that counts, in row order
        if n == 2:
            cores.append((ys, xs, top))
        else:
            of, d = lab[ys, xs], dist[ys, xs]
            for k in range(1, n):
                q = of == k
                r = float(d[q].max())
                if r >= 0.78 * top:
                    cores.append((ys[q], xs[q], r))
        for y, x, r in cores:
            c = len(x)
            mx, my = float(x.sum()) / c, float(y.sum()) / c
            if c > 2:                                          # numpy.cov, without its checks
                z = np.empty((c, 2))
                z[:, 0], z[:, 1] = x, y
                z -= (mx, my)
                covs.append(np.dot(z.T, z) * (1.0 / (c - 1)))
            else:
                covs.append(_POINT)
            out.append((mx - 1, my - 1, r))
        found += len(cores)
        if depth == 2:
            break
        rad = int(round(1.45 * top)) + 1
        rest = m.copy()                                        # at least what is left; mostly nothing, and then it is done
        for y, x, _ in cores:
            for k in {0, len(x) // 2, len(x) - 1}:
                _clear_round(rest, int(x[k]), int(y[k]), rad)
        if cv2.countNonZero(rest) < 14:
            break
        used = np.zeros_like(m)
        for y, x, _ in cores:
            used[y, x] = 1
        used = cv2.dilate(used, _ellipse(rad)[0])
        m = cv2.morphologyEx(cv2.bitwise_and(m, 1 - used), cv2.MORPH_OPEN, _K3)
        if cv2.countNonZero(m) < 14:
            break
    return found


_POINT = np.eye(2) * 0.1


def _shape(covs: list) -> np.ndarray:
    """(core length, cos, sin) of each core"""
    w, vec = np.linalg.eigh(np.array(covs).reshape(-1, 2, 2))
    return np.c_[np.sqrt(12 * np.maximum(w[:, 1], 0)), vec[:, 0, 1], vec[:, 1, 1]]


def split(piece: np.ndarray) -> list[tuple]:
    """Balls of one connected piece (0/1 picture): (u, v, radius, core length, cos, sin) in the piece's own pixels."""
    out, covs = [], []
    _cores(cv2.copyMakeBorder(piece, 1, 1, 1, 1, cv2.BORDER_CONSTANT), out, covs)
    return [(*o, *map(float, s)) for o, s in zip(out, _shape(covs))]


def _packed_balls(f: int, bits: np.ndarray, area_: Area) -> tuple[np.ndarray, np.ndarray]:
    """_frame_balls of packed yellow."""
    from ... import native

    def fast():
        b, mask = native.ball_open(bits, area_.mask)
        if (p := native.ball_pieces(b, area_)) is None:
            return None
        o, shape = p
        right = (o[:, 3] + o[:, 6] / 2 >= area_.middle).astype(int) if len(area_.left) > 1 else np.zeros(len(o), int)
        return mask, np.c_[np.full(len(o), float(f)), right, o[:, 0] + o[:, 3] - np.array(area_.left)[right], o[:, 1] + o[:, 4], o[:, 2], shape,
                           o[:, 5:9]].astype(np.float32).reshape(-1, len(COLUMNS))

    if (got := native.attempt(fast)) is not None:
        return got
    return _frame_balls(f, np.unpackbits(bits).reshape(-1, 1920), area_)


def _frame_balls(f: int, fg: np.ndarray, area_: Area = SPLIT) -> tuple[np.ndarray, np.ndarray]:
    """(packed half-size mask, balls) of one frame's moving yellow."""
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, _K3)
    mh, mw = area_.mask
    half = cv2.resize(fg[:2 * mh] * 255, (mw, mh), interpolation=cv2.INTER_AREA)
    mask = np.packbits(half >= 120)
    # 16 bit is three times as fast; after the opening a piece starts with 3 pixels side by side, so this many cannot overflow
    kind = cv2.CV_16U if cv2.countNonZero(fg) < 3 * 65000 else cv2.CV_32S
    _, lab, st, _ = cv2.connectedComponentsWithStats(fg, connectivity=8, ltype=kind)
    out, covs, pieces = [], [], []
    for k, (x, y, w, h, area) in enumerate(st.tolist()):
        if k == 0 or area < PIECE_MIN or w > area_.biggest or h > area_.biggest:
            continue
        m = np.zeros((h + 2, w + 2), np.uint8)
        np.equal(lab[y:y + h, x:x + w], k, out=m[1:-1, 1:-1].view(bool))
        n = _cores(m, out, covs)
        if n:
            right = int(len(area_.left) > 1 and x + w / 2 >= area_.middle)
            pieces += [(right, x, area_.left[right], y, area, w, h, n)] * n
    if not out:
        return mask, np.zeros((0, len(COLUMNS)), np.float32)
    o, q = np.array(out), np.array(pieces, float)
    return mask, np.c_[np.full(len(o), float(f)), q[:, 0], o[:, 0] + q[:, 1] - q[:, 2], o[:, 1] + q[:, 3], o[:, 2], _shape(covs), q[:, 4:]].astype(np.float32)


def _joined(rows: list) -> np.ndarray:
    return np.concatenate(rows) if rows else np.zeros((0, len(COLUMNS)), np.float32)


class Finder:
    """The moving yellow balls of one area, fed with the video's frames in order: from max(0, first - LONG) to last + LONG
    or the end of the video. done() gives (detections, masks) for frames first..last (inclusive)."""

    def __init__(self, first: int, last: int, area: Area = SPLIT, later: bool = False):
        """later: only keep each frame's yellow (packed); cut_kept() finds the balls in it another time."""
        self.first, self.last, self.area, self.later = first, last, area, later
        self.h = h = area.rows[1] - area.rows[0]
        self.ring: deque = deque()          # (frame, yellow, small picture) of the 15 newest frames
        self.samples: deque = deque()       # every LONG_STEP-th frame within +-LONG
        self.todo: deque = deque()          # frames whose 5 s to come are not read yet
        self.total = np.zeros((h // 5, 480, 3), np.float32)
        self.rows: list = []
        self.yellow: dict = {}
        self.masks = None if later else np.zeros((last - first + 1, area.mask[0] * area.mask[1] // 8), np.uint8)      # 100 to 200 MB in the end: only once
        self.begun = False
        self.newest = -1
        from ... import native

        self.fast = native.attempt(lambda: native.BallFinder(h, area.blank))      # the kernels, or None; they count for themselves
        if self.fast is None:
            self.n_short, self.n_long = np.zeros((h, 1920), np.uint8), np.zeros((h, 1920), np.uint8)

    def _emit(self, f, m, moving, small):
        n = len(self.samples)
        if self.fast is not None:
            from ... import native

            bits = self.fast.moving(m, moving, small, self.total, n if n >= LONG_MIN else 0)
            if self.later:
                self.yellow[f] = zlib.compress(native.ball_open(bits, self.area.mask)[0], PACK)
                return
            self.masks[f - self.first], balls = _packed_balls(f, bits, self.area)
            self.rows.append(balls)
            return
        if n >= LONG_MIN:
            alike = cv2.inRange(cv2.absdiff(small.astype(np.float32), self.total / n), (-1, -1, -1), (DIFFERS,) * 3)
            other = cv2.resize((alike == 0).view(np.uint8), (1920, self.h), interpolation=cv2.INTER_NEAREST)
            seldom = (self.n_long < math.ceil(LONG_SHARE * n)).view(np.uint8)
            fg = cv2.bitwise_and(m, cv2.bitwise_and(moving, seldom) | other)
        else:
            fg = cv2.bitwise_and(m, moving)
        if self.later:
            self.yellow[f] = zlib.compress(np.packbits(cv2.morphologyEx(fg, cv2.MORPH_OPEN, _K3)).tobytes(), PACK)
            return
        self.masks[f - self.first], balls = _frame_balls(f, fg, self.area)
        self.rows.append(balls)

    def _flush(self, everything: bool):
        while self.todo and (everything or self.todo[0][0] <= self.newest - LONG):
            f, m, moving, small = self.todo.popleft()
            if self.fast is None:
                m, moving = (np.unpackbits(a).reshape(self.h, 1920) for a in (m, moving))
            while self.samples and self.samples[0][0] < f - LONG:
                _, a, b = self.samples.popleft()
                if self.fast is not None:
                    self.fast.sample(None, a)
                else:
                    self.n_long -= np.unpackbits(a).reshape(self.h, 1920)
                self.total -= b
            if f <= self.last:
                self._emit(f, m, moving, small)

    def _moving_now(self):
        return np.packbits(self.n_short < SHORT_MAX) if self.fast is None else self.fast.mv.copy()

    def add(self, i: int, fr: np.ndarray) -> None:
        if i > self.last + LONG:
            return
        band = fr[self.area.rows[0]:self.area.rows[1]]
        if self.fast is not None:
            return self._add_fast(i, band)
        m = cv2.inRange(cv2.cvtColor(band, cv2.COLOR_BGR2HSV), LOW, HIGH) & 1
        for x0, y0, x1, y1 in self.area.blank:
            m[y0:y1, x0:x1] = 0
        small = None                             # only needed of the frames wanted and of the samples
        if i % LONG_STEP == 0 or self.first <= i <= self.last:
            small = cv2.resize(band, (480, self.h // 5), interpolation=cv2.INTER_AREA)
        bits = np.packbits(m)
        self.ring.append((i, bits, small))
        self.n_short += m
        if i % LONG_STEP == 0:
            self.samples.append((i, bits, small))
            self.n_long += m
            self.total += small
        if len(self.ring) > 2 * SHORT + 1:
            self.n_short -= np.unpackbits(self.ring.popleft()[1]).reshape(self.h, 1920)
        self._queue(self._moving_now)
        self.newest = i
        self._flush(False)

    def _add_fast(self, i: int, band: np.ndarray) -> None:
        full = len(self.ring) == 2 * SHORT + 1
        old = self.ring[0][1] if full else None
        bits, mv, small = self.fast.step(band, old, i % LONG_STEP == 0 or self.first <= i <= self.last)
        self.ring.append((i, bits, small))
        if full:
            self.ring.popleft()
        if i % LONG_STEP == 0:
            self.samples.append((i, bits, small))
            self.fast.sample(bits, None)
            self.total += small
        self._queue(lambda: mv)
        self.newest = i
        self._flush(False)

    def _queue(self, moving_now) -> None:
        """The frame in the middle of a full window can be judged."""
        if len(self.ring) == 2 * SHORT + 1:
            mv = moving_now()
            if not self.begun:                   # the first frames of the video share the first full window
                self.begun = True
                self.todo.extend((g, k, mv, s) for g, k, s in list(self.ring)[:SHORT] if g >= self.first)
            g, k, s = self.ring[SHORT]
            if g >= self.first:
                self.todo.append((g, k, mv, s))

    def done(self) -> tuple[np.ndarray, np.ndarray] | list[bytes]:
        if len(self.ring) == 2 * SHORT + 1:      # and the last ones the last window
            mv = self._moving_now()
            self.todo.extend((g, k, mv, s) for g, k, s in list(self.ring)[SHORT + 1:] if g >= self.first)
        self._flush(True)
        if self.later:
            return [self.yellow.get(f, b"") for f in range(self.first, self.last + 1)]
        return _joined(self.rows), self.masks


def find(frames, first: int, last: int, area: Area = SPLIT) -> tuple[np.ndarray, np.ndarray]:
    """(detections, masks) for frames first..last (inclusive). frames: iterator of (frame index, BGR canonical frame) in
    order, starting at max(0, first - LONG) and running to last + LONG or the end of the video."""
    s = Finder(first, last, area)
    for i, fr in frames:
        if i > last + LONG:
            break
        s.add(i, fr)
    return s.done()


def woven(match_id: str, first: int, last: int, area: Area) -> bool:
    """Are the match's frames interlaced (a whole division of the 2026 Championship is)? A fast ball is then two striped
    ghosts. Decided on COMB_FRAMES frames over the match, unless interlace.py has already found a normal picture."""
    from ... import interlace
    from ...config import video_frame_step, video_path
    from ...video import open_video

    if interlace.plain(match_id):
        return False
    cap, k, got = open_video(video_path(match_id)), video_frame_step(match_id), []
    rows = slice(area.rows[0] + 176, area.rows[1])                # below the score bar
    for f in np.linspace(first, last - 2, COMB_FRAMES).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(f) * k)
        ok, a = cap.read()
        for _ in range(k - 1):
            cap.grab()
        ok2, b = cap.read()
        if ok and ok2:
            got.append(row_comb(a[rows], b[rows]))
    cap.release()
    got = [g for g in got if np.isfinite(g)]
    return bool(got) and float(np.median(got)) > COMB


def one_instant(frame: np.ndarray) -> np.ndarray:
    """An interlaced frame reduced to one of its two instants: the even rows, the rows between filled in from them."""
    out, even = frame.copy(), frame[0::2]
    n = len(frame[1::2])
    out[1::2] = cv2.addWeighted(even[:n], 0.5, np.concatenate([even[1:], even[-1:]])[:n], 0.5, 0)
    return out


def halves(first: int, last: int) -> list[tuple[int, int]]:
    """The match in two parts of about equal length, to be searched at the same time."""
    mid = (first + last) // 2
    return [(first, mid), (mid + 1, last)] if last - first > 4 * LONG else [(first, last)]


PACK = 4                          # zlib: half the time of its usual 6, files 5 % larger
KEPT_FILE, KEPT_FIELD = "view_ball_sightings.npz", "field_ball_sightings.npz"      # the split layout's views; another area
FIELD_ENV = "FRC_KEEP_FIELD_SIGHTINGS"


def field_wanted() -> bool:
    """In the split layout, search the field picture too and keep it (KEPT_FIELD) beside the alliance views' fuel? Only the passes read it (view_passes.py,
    FRC_VIEW_PASSES, off by default); it is kept so that they can be counted later without the video. FRC_KEEP_FIELD_SIGHTINGS=0: not unless passes are counted."""
    from . import view_passes

    return os.environ.get(FIELD_ENV, "").strip().lower() not in ("0", "off", "false", "no") or view_passes.enabled()


def _kept_signature(match_id: str, area: Area = SPLIT) -> dict:
    """The settings the sightings depend on (JSON types, as read back)."""
    from ...config import video_frame_step
    from ...layout import match_spec
    from ...picture_times import mark

    return {"k": int(video_frame_step(match_id)), **mark(match_id), "layout": match_spec(match_id).as_dict(), "rows": list(ROWS), "right_x0": RIGHT_X0, "colour": [list(LOW), list(HIGH)],
            "background": [SHORT, SHORT_MAX, LONG, LONG_STEP, LONG_SHARE, LONG_MIN, DIFFERS], "piece_min": PIECE_MIN, "columns": list(COLUMNS), "mask": list(MASK_SHAPE),
            **({} if area == SPLIT else {"area": asdict(area)})}


def _open_kept(match_id: str, first: int, last: int, area: Area) -> tuple[dict, object] | None:
    """(settings, file) of kept sightings that hold for these frames, settings and video; None without."""
    import json

    from ...config import video_path, work_dir

    p = work_dir(match_id, "shots") / (KEPT_FILE if area == SPLIT else KEPT_FIELD)
    if not p.exists():
        return None
    with np.load(p, allow_pickle=False) as z:
        meta = json.loads(str(z["meta"]))
    v = video_path(match_id)
    if (meta["signature"] != json.loads(json.dumps(_kept_signature(match_id, area))) or meta["first"] > first or meta["last"] < last
            or v.exists() and v.stat().st_size != meta["video_bytes"]):
        return None
    return meta, p


def _load_kept(match_id: str, first: int, last: int, area: Area = SPLIT, workers: int = 1) -> tuple[np.ndarray, np.ndarray] | None:
    kept = _open_kept(match_id, first, last, area)
    if kept is None:
        return None
    meta, p = kept
    with np.load(p, allow_pickle=False) as z:
        if area == FIELD and "yellow" in z.files:
            from ...parallel import fork_map

            y = {"meta_first": meta["first"], "yellow": z["yellow"], "ends": z["ends"]}
            got = fork_map(lambda ab: _cut(y, *ab), halves(first, last) if workers > 1 else [(first, last)], workers)
            return np.concatenate([d for d, _ in got]), np.concatenate([m for _, m in got])
        d, m = z["balls"], z["masks"]
    return d[(d[:, 0] >= first) & (d[:, 0] <= last)], m[first - meta["first"]:last - meta["first"] + 1]


def _save_kept(match_id: str, first: int, last: int, area: Area, **arrays) -> None:
    import json

    from ...config import video_path, work_dir

    p = work_dir(match_id, "shots") / (KEPT_FILE if area == SPLIT else KEPT_FIELD)
    tmp = p.with_name(f".{p.stem}.{os.getpid()}.npz")
    meta = {"signature": _kept_signature(match_id, area), "first": int(first), "last": int(last), "video_bytes": video_path(match_id).stat().st_size}
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=PACK) as z:      # as np.savez_compressed, with less effort
        for k, a in {"meta": np.array(json.dumps(meta)), **arrays}.items():
            name = zipfile.ZipInfo(k + ".npy") if k == "yellow" else k + ".npy"            # (a ZipInfo is stored as it is: yellow is packed already)
            with z.open(name, "w", force_zip64=True) as fh:
                np.lib.format.write_array(fh, np.asanyarray(a), allow_pickle=False)
    tmp.replace(p)


_HELD: dict = {}                  # (match, first, last) -> the field picture's (balls, masks, grey), found with the alliance views


@TM.part("fuel in the views (kept, else from the video)")
def search(match_id: str, first: int, last: int, workers: int = 1, area: Area = SPLIT, raw: bool = False,
           field_too: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """_search(), all the counter ever needs from the video. With FRC_KEEP_SIGHTINGS=1 the result is kept with the match's work files (docs/vast-rematch.md)
    and used again while settings and video are the same; a match whose video is gone is read from there. In the split layout
    the field picture's yellow is then kept too (field_wanted), from the same pass over the video: passes are counted from it.
    field_too (area SPLIT, nothing kept): the field picture is searched in the same pass and held for the next call."""
    from ...config import video_path
    from .shots_detect import _video_gone, keep_enabled, no_picture

    # A raw 541-row picture rounds down to 540 rows for the half-size mask. Only the canonical
    # search shares the split layout's deferred yellow masks. Raw searches store balls directly.
    canonical = not raw and area == FIELD
    if canonical and (match_id, first, last) in _HELD:
        return _HELD[match_id, first, last][:2]
    keep = keep_enabled()
    got = _load_kept(match_id, first, last, area, workers) if keep or _video_gone(match_id) else None
    if got is None and _video_gone(match_id):
        raise no_picture(match_id, KEPT_FILE if area == SPLIT else KEPT_FIELD)
    if field_too and got is None and not keep and area == SPLIT:
        (got, other), _, grey = _search(match_id, first, last, workers, [SPLIT, FIELD], grey=True)
        _HELD.clear()
        _HELD[match_id, first, last] = (*other, grey)
        return got
    if got is not None:
        print(f"  balls of the {'alliance views' if area == SPLIT else 'field camera'}: kept ones", flush=True)
    now = [area] if got is None and not (keep and canonical) else []
    field = keep and (canonical and got is None or area == SPLIT and field_wanted() and not _field_kept(match_id, first, last) and video_path(match_id).exists())
    if now or field:
        found, yellow, grey = _search(match_id, first, last, workers, now, raw, field)
        if keep:
            _keep(match_id, first, last, now, field, found, yellow, grey)
        if now:
            got = found[0]
        elif got is None:
            got = _load_kept(match_id, first, last, area, workers)
    return got


def _keep(match_id: str, first: int, last: int, areas: list, field: bool, found: list, yellow: list, grey) -> None:
    """What _search() found, into the match's work files."""
    if field:
        _save_kept(match_id, first, last, FIELD, yellow=np.frombuffer(b"".join(yellow), np.uint8), ends=np.cumsum([len(x) for x in yellow]), grey=grey)
    for a, (d, m) in zip(areas, found):
        _save_kept(match_id, first, last, a, balls=d, masks=m)


class Pass:
    """_search()'s work on the frames first..last, whoever reads them: add() gets every frame from lo up to (not with) hi, in order, and may get others."""

    def __init__(self, first: int, last: int, areas: list, field: bool = False, grey: bool = False, comb: bool = False):
        self.first, self.last, self.field, self.grey, self.comb = first, last, field, grey, comb
        self.lo, self.hi = max(0, first - LONG - SHORT - 1), last + LONG + SHORT + 2
        self.finders = [Finder(first, last, x) for x in areas] + ([Finder(first, last, FIELD, later=True)] if field else [])
        self.dark, self.n, self.next = np.zeros((GREY_ROWS, 1920), np.uint16), 0, self.lo

    def add(self, i: int, fr: np.ndarray) -> None:
        if not self.lo <= i < self.hi:
            return
        if i != self.next:
            raise ValueError(f"frame {i} came instead of {self.next}")
        self.next = i + 1
        if self.comb:
            fr = one_instant(fr)
        for s in self.finders:
            s.add(i, fr)
        if (self.field or self.grey) and self.first <= i <= self.last and i % GREY_STEP == 0:
            self.dark, self.n = self.dark + banner_grey(fr), self.n + 1

    def done(self) -> tuple:
        return [s.done() for s in self.finders], self.dark, self.n


def _put_together(got: list, areas: list, field: bool, grey: bool) -> tuple:
    """_search()'s answer from what the Passes of the parts of a match gave."""
    found = [tuple(np.concatenate([h[0][k][q] for h in got]) if len(got) > 1 else got[0][0][k][q] for q in (0, 1)) for k in range(len(areas))]
    if not field and not grey:
        return found, [], None
    n = max(sum(h[2] for h in got), 1)
    return found, [x for h in got for x in h[0][-1]] if field else [], (sum(h[1].astype(np.int64) for h in got) * 255 // n).astype(np.uint8)


class Sightings:
    """search(raw=...) with FRC_KEEP_SIGHTINGS=1 for a match of which nothing is kept yet, on frames that somebody else reads (one_pass.Fuel): add() gets each
    frame twice, as broadcast and in its place (layout.normalise). finish() keeps what a search would have kept."""

    def __init__(self, match_id: str, first: int, last: int, area: Area = SPLIT, raw: bool = False):
        self.m, self.first, self.last, self.area, self.raw = match_id, first, last, area, raw
        self.field = area == SPLIT and field_wanted()
        self.run = self.side = None            # the Pass of the area, and that of the field picture beside it

    def _own(self, i: int, raw: np.ndarray, fr: np.ndarray) -> None:
        if self.run is None:
            self.run = Pass(self.first, self.last, [self.area], comb=self.raw and woven(self.m, self.first, self.last, self.area))
        self.run.add(i, raw if self.raw else fr)

    def _field(self, i: int, raw: np.ndarray, fr: np.ndarray) -> None:
        if self.side is None:
            self.side = Pass(self.first, self.last, [], field=True)
        self.side.add(i, fr)

    def feeds(self) -> list:
        """What add() does, in parts that share nothing: each wants every frame in order and may have a thread of its own."""
        return [self._own, self._field] if self.field else [self._own]

    def add(self, i: int, raw: np.ndarray, fr: np.ndarray) -> None:
        for f in self.feeds():
            f(i, raw, fr)

    def finish(self) -> None:
        runs = [self.run, self.side] if self.field else [self.run]
        if any(r is None or r.next <= self.last for r in runs):
            raise ValueError("the frames ended before the match")
        got = [r.done() for r in runs]         # as one Pass over both: the finders in this order, the banner's grey from the field's
        _keep(self.m, self.first, self.last, [self.area], self.field, *_put_together([([x for g in got for x in g[0]], *got[-1][1:])], [self.area], self.field, False))


def _search(match_id: str, first: int, last: int, workers: int, areas: list, raw: bool = False, field: bool = False,
            grey: bool = False):
    """([(detections, masks) of each area], the field picture's yellow of each frame, its banner_grey share) from one pass
    over a match's video (yellow only with field, the share with field or grey); with two workers each half of the match in a process of its own.
    A half reads 5 s into the other one, so it sees the same background; the joined result equals the single search. raw:
    frames as broadcast (rows of the file), not canonical ones; of interlaced ones one instant."""
    from ...parallel import fork_map
    from ...video import _iter_raw, iter_frames

    comb = raw and woven(match_id, first, last, areas[0])
    if comb:
        print(f"{match_id}: interlaced video, one instant of every frame is used", flush=True)

    def part(ab):
        run = Pass(*ab, areas, field, grey, comb)
        for i, fr in _iter_raw(match_id, 1, run.lo, run.hi) if raw else iter_frames(match_id, start=run.lo, stop=run.hi):
            run.add(i, fr)
        return run.done()

    return _put_together(fork_map(part, halves(first, last) if workers > 1 else [(first, last)], workers), areas, field, grey)


def _field_kept(match_id: str, first: int, last: int) -> bool:
    return _open_kept(match_id, first, last, FIELD) is not None


def _cut(z, first: int, last: int) -> tuple[np.ndarray, np.ndarray]:
    """(detections, masks) of frames first..last from the field picture's kept yellow, as find() gives them."""
    h = FIELD.rows[1] - FIELD.rows[0]
    at, yellow, ends = z["meta_first"], z["yellow"], np.r_[0, z["ends"]]
    rows, masks = [], np.zeros((last - first + 1, FIELD.mask[0] * FIELD.mask[1] // 8), np.uint8)
    for f in range(first, last + 1):
        a, b = ends[f - at], ends[f - at + 1]
        if b > a:
            bits = np.frombuffer(zlib.decompress(yellow[a:b].tobytes()), np.uint8)
            masks[f - first], balls = _packed_balls(f, bits, FIELD)          # (opening an opened picture changes nothing)
            rows.append(balls)
    return _joined(rows), masks


def kept_grey(match_id: str) -> np.ndarray | None:
    """How often (0-255 = always) each pixel of the field picture's top rows had a title banner's dark grey, from the kept
    field sightings: where the banner is, a flight is hidden."""
    from ...config import work_dir

    held = [v[2] for k, v in _HELD.items() if k[0] == match_id]
    if held:
        return held[0]
    p = work_dir(match_id, "shots") / KEPT_FIELD
    if not p.exists():
        return None
    with np.load(p, allow_pickle=False) as z:
        return z["grey"] if "grey" in z.files else None


def banner_grey(fr: np.ndarray) -> np.ndarray:
    """The dark grey pixels of a frame's top rows (0/1)."""
    top = fr[:GREY_ROWS].astype(np.int16)
    hi, lo = top.max(2), top.min(2)
    return ((hi <= 46) & (lo >= 18) & (hi - lo <= 9)).astype(np.uint8)
