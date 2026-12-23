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

from collections import deque
from dataclasses import asdict, dataclass

import cv2
import numpy as np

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


def field_area() -> Area:
    """The field camera in a raw "cmp2026" frame (Houston, California): its window with the rows above, down to the stone
    strip, without the score bar."""
    from .layout import ABOVE_MASKS, SIDE_VIEW_ROWS

    h = SIDE_VIEW_ROWS[0]
    return Area(rows=(0, h), left=(0,), blank=tuple(ABOVE_MASKS["small_top"]), mask=(h // 2, 960))


def split(piece: np.ndarray) -> list[tuple]:
    """Balls of one connected piece (0/1 picture): (u, v, radius, core length, cos, sin) in the piece's own pixels."""
    out: list[tuple] = []
    m = cv2.copyMakeBorder(piece, 1, 1, 1, 1, cv2.BORDER_CONSTANT)
    for depth in range(3):
        dist = cv2.distanceTransform(m, cv2.DIST_L2, 5)
        top = float(dist.max())
        if top < 1.9:
            break
        n, lab = cv2.connectedComponents((dist > max(0.7 * top, 1.2)).astype(np.uint8), connectivity=8)
        used = np.zeros_like(m)
        for k in range(1, n):
            core = lab == k
            r = float(dist[core].max())
            if r < 0.78 * top:
                continue
            ys, xs = np.nonzero(core)
            c = np.cov(np.c_[xs, ys].T) if len(xs) > 2 else np.eye(2) * 0.1
            w, vec = np.linalg.eigh(np.atleast_2d(c))
            out.append((xs.mean() - 1, ys.mean() - 1, r, float(np.sqrt(12 * max(w[1], 0))), vec[0, 1], vec[1, 1]))
            used |= core.astype(np.uint8)
        if depth == 2:
            break
        rad = int(round(1.45 * top)) + 1
        used = cv2.dilate(used, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rad + 1, 2 * rad + 1)))
        m = cv2.morphologyEx(cv2.bitwise_and(m, 1 - used), cv2.MORPH_OPEN, _K3)
        if cv2.countNonZero(m) < 14:
            break
    return out


def _frame_balls(f: int, fg: np.ndarray, area_: Area = SPLIT) -> tuple[np.ndarray, list]:
    """(packed half-size mask, balls) of one frame's moving yellow."""
    out: list = []
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, _K3)
    mh, mw = area_.mask
    half = cv2.resize(fg[:2 * mh] * 255, (mw, mh), interpolation=cv2.INTER_AREA)
    n, lab, st, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    for k in range(1, n):
        x, y, w, h, area = st[k]
        if area < PIECE_MIN or w > area_.biggest or h > area_.biggest:
            continue
        right = int(len(area_.left) > 1 and x + w / 2 >= area_.middle)
        balls = split((lab[y:y + h, x:x + w] == k).astype(np.uint8))
        for u, v, r, length, c, s in balls:
            out.append((f, right, u + x - area_.left[right], v + y, r, length, c, s, area, w, h, len(balls)))
    return np.packbits(half >= 120), out


class Finder:
    """The moving yellow balls of one area, fed with the video's frames in order: from max(0, first - LONG) to last + LONG
    or the end of the video. done() gives (detections, masks) for frames first..last (inclusive)."""

    def __init__(self, first: int, last: int, area: Area = SPLIT):
        self.first, self.last, self.area = first, last, area
        self.h = h = area.rows[1] - area.rows[0]
        self.ring: deque = deque()          # (frame, yellow, small picture) of the 15 newest frames
        self.samples: deque = deque()       # every LONG_STEP-th frame within +-LONG
        self.todo: deque = deque()          # frames whose 5 s to come are not read yet
        self.n_short, self.n_long = np.zeros((h, 1920), np.uint8), np.zeros((h, 1920), np.uint8)
        self.total = np.zeros((h // 5, 480, 3), np.float32)
        self.rows: list = []
        self.masks: dict = {}
        self.begun = False
        self.newest = -1

    def _emit(self, f, m, moving, small):
        n = len(self.samples)
        if n >= LONG_MIN:
            other = (cv2.absdiff(small.astype(np.float32), self.total / n).max(2) > DIFFERS).astype(np.uint8)
            other = cv2.resize(other, (1920, self.h), interpolation=cv2.INTER_NEAREST)
            fg = cv2.bitwise_and(m, moving | other)
            fg = cv2.bitwise_and(fg, (self.n_long < LONG_SHARE * n).astype(np.uint8) | other)
        else:
            fg = cv2.bitwise_and(m, moving)
        self.masks[f], balls = _frame_balls(f, fg, self.area)
        self.rows.extend(balls)

    def _flush(self, everything: bool):
        while self.todo and (everything or self.todo[0][0] <= self.newest - LONG):
            f, m, moving, small = self.todo.popleft()
            m, moving = (np.unpackbits(a).reshape(self.h, 1920) for a in (m, moving))
            while self.samples and self.samples[0][0] < f - LONG:
                _, a, b = self.samples.popleft()
                self.n_long -= np.unpackbits(a).reshape(self.h, 1920)
                self.total -= b
            if f <= self.last:
                self._emit(f, m, moving, small)

    def _moving_now(self):
        return np.packbits(self.n_short < SHORT_MAX)

    def add(self, i: int, fr: np.ndarray) -> None:
        if i > self.last + LONG:
            return
        band = fr[self.area.rows[0]:self.area.rows[1]]
        m = cv2.inRange(cv2.cvtColor(band, cv2.COLOR_BGR2HSV), LOW, HIGH) & 1
        for x0, y0, x1, y1 in self.area.blank:
            m[y0:y1, x0:x1] = 0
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
        if len(self.ring) == 2 * SHORT + 1:
            mv = self._moving_now()
            if not self.begun:                   # the first frames of the video share the first full window
                self.begun = True
                self.todo.extend((g, k, mv, s) for g, k, s in list(self.ring)[:SHORT] if g >= self.first)
            g, k, s = self.ring[SHORT]
            if g >= self.first:
                self.todo.append((g, k, mv, s))
        self.newest = i
        self._flush(False)

    def done(self) -> tuple[np.ndarray, np.ndarray]:
        if len(self.ring) == 2 * SHORT + 1:      # and the last ones the last window
            mv = self._moving_now()
            self.todo.extend((g, k, mv, s) for g, k, s in list(self.ring)[SHORT + 1:] if g >= self.first)
        self._flush(True)
        empty = np.zeros(self.area.mask[0] * self.area.mask[1] // 8, np.uint8)
        d = np.array(self.rows, np.float32).reshape(-1, len(COLUMNS))
        return d, np.stack([self.masks.get(f, empty) for f in range(self.first, self.last + 1)])


def find(frames, first: int, last: int, area: Area = SPLIT) -> tuple[np.ndarray, np.ndarray]:
    """(detections, masks) for frames first..last (inclusive). frames: iterator of (frame index, BGR canonical frame) in
    order, starting at max(0, first - LONG) and running to last + LONG or the end of the video."""
    s = Finder(first, last, area)
    for i, fr in frames:
        if i > last + LONG:
            break
        s.add(i, fr)
    return s.done()


def row_comb(a: np.ndarray, b: np.ndarray) -> float:
    """How striped the moving parts of picture b are (a = the frame before): difference of a row to the next rows over its
    difference to the rows after them. About 0.5 for a normal picture, over 1.6 for one woven from two instants."""
    a, b = (cv2.cvtColor(x, cv2.COLOR_BGR2GRAY).astype(np.float32) for x in (a, b))
    moving = abs(a - b)[2:-2] > 25
    if moving.sum() < 500:
        return float("nan")
    near = abs(b[2:-2] - 0.5 * (b[1:-3] + b[3:-1]))[moving].sum()
    return float(near / max(abs(b[2:-2] - 0.5 * (b[:-4] + b[4:]))[moving].sum(), 1e-6))


def woven(match_id: str, first: int, last: int, area: Area) -> bool:
    """Are the match's frames interlaced (a whole division of the 2026 Championship is)? A fast ball is then two striped
    ghosts. Decided on COMB_FRAMES frames over the match."""
    from .config import video_frame_step, video_path

    cap, k, got = cv2.VideoCapture(str(video_path(match_id))), video_frame_step(match_id), []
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


KEPT_FILE, KEPT_FIELD = "view_ball_sightings.npz", "field_ball_sightings.npz"      # the split layout's views; another area


def _kept_signature(match_id: str, area: Area = SPLIT) -> dict:
    """The settings the sightings depend on (JSON types, as read back)."""
    from .config import video_frame_step
    from .layout import match_spec

    return {"k": int(video_frame_step(match_id)), "layout": match_spec(match_id).as_dict(), "rows": list(ROWS), "right_x0": RIGHT_X0, "colour": [list(LOW), list(HIGH)],
            "background": [SHORT, SHORT_MAX, LONG, LONG_STEP, LONG_SHARE, LONG_MIN, DIFFERS], "piece_min": PIECE_MIN, "columns": list(COLUMNS), "mask": list(MASK_SHAPE),
            **({} if area == SPLIT else {"area": asdict(area)})}


def _load_kept(match_id: str, first: int, last: int, area: Area = SPLIT) -> tuple[np.ndarray, np.ndarray] | None:
    import json

    from .config import video_path, work_dir

    p = work_dir(match_id, "shots") / (KEPT_FILE if area == SPLIT else KEPT_FIELD)
    if not p.exists():
        return None
    with np.load(p, allow_pickle=False) as z:
        meta, v = json.loads(str(z["meta"])), video_path(match_id)
        if (meta["signature"] != json.loads(json.dumps(_kept_signature(match_id, area))) or meta["first"] > first or meta["last"] < last
                or v.exists() and v.stat().st_size != meta["video_bytes"]):
            return None
        d, m = z["balls"], z["masks"]
    return d[(d[:, 0] >= first) & (d[:, 0] <= last)], m[first - meta["first"]:last - meta["first"] + 1]


def _save_kept(match_id: str, first: int, last: int, d: np.ndarray, masks: np.ndarray, area: Area = SPLIT) -> None:
    import json
    import os

    from .config import video_path, work_dir

    p = work_dir(match_id, "shots") / (KEPT_FILE if area == SPLIT else KEPT_FIELD)
    tmp = p.with_name(f".{p.stem}.{os.getpid()}.npz")
    meta = {"signature": _kept_signature(match_id, area), "first": int(first), "last": int(last), "video_bytes": video_path(match_id).stat().st_size}
    np.savez_compressed(tmp, meta=np.array(json.dumps(meta)), balls=d, masks=masks)
    tmp.replace(p)


def search(match_id: str, first: int, last: int, workers: int = 1, area: Area = SPLIT, raw: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """_search(), all the counter ever needs from the video. With FRC_KEEP_SIGHTINGS=1 the result is kept with the match's work files (docs/vast-rematch.md)
    and used again while settings and video are the same; a match whose video is gone is read from there."""
    from .shots_detect import _video_gone, keep_enabled

    keep = keep_enabled()
    got = _load_kept(match_id, first, last, area) if keep or _video_gone(match_id) else None
    if got is not None:
        print(f"  balls of the {'alliance views' if area == SPLIT else 'field camera'}: kept ones", flush=True)
        return got
    d, masks = _search(match_id, first, last, workers, area, raw)
    if keep:
        _save_kept(match_id, first, last, d, masks, area)
    return d, masks


def _search(match_id: str, first: int, last: int, workers: int = 1, area: Area = SPLIT, raw: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """find() on a match's video; with two workers each half of the match in a process of its own. A half reads 5 s into
    the other one, so it sees the same background; the joined result equals the single search. raw: frames as broadcast
    (rows of the file), not canonical ones."""
    from .parallel import fork_map
    from .video import _iter_raw, iter_frames

    comb = raw and woven(match_id, first, last, area)
    if comb:
        print(f"{match_id}: interlaced video, one instant of every frame is used", flush=True)

    def part(ab):
        a, b = ab
        lo, hi = max(0, a - LONG - SHORT - 1), b + LONG + SHORT + 2
        if not raw:
            return find(iter_frames(match_id, start=lo, stop=hi), a, b, area)
        return find(((i, one_instant(f) if comb else f) for i, f in _iter_raw(match_id, 1, lo, hi)), a, b, area)

    got = fork_map(part, halves(first, last) if workers > 1 else [(first, last)], workers)
    return np.concatenate([d for d, _ in got]), np.concatenate([m for _, m in got])
