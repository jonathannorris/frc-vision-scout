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

import cv2
import numpy as np

ROWS = (540, 905)
RIGHT_X0 = 964                                   # first column of the right view (views._SPLIT)
LOW, HIGH = (12, 70, 80), (37, 255, 255)         # OpenCV hue, saturation, value
SHORT, SHORT_MAX = 7, 14                         # +-frames; yellow this often of 15 = standing still
LONG, LONG_STEP, LONG_SHARE, LONG_MIN = 150, 5, 0.85, 20
PIECE_MIN = 20                                   # px: smaller pieces are specks no flight can use
DIFFERS = 38                                     # grey levels (largest of B, G, R) from the pixel's own average
COLUMNS = ("frame", "view", "u", "v", "radius", "length", "cos", "sin", "area", "width", "height", "cores")
MASK_SHAPE = (182, 960)
_K3 = np.ones((3, 3), np.uint8)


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


def _frame_balls(f: int, fg: np.ndarray) -> tuple[np.ndarray, list]:
    """(packed half-size mask, balls) of one frame's moving yellow."""
    out: list = []
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, _K3)
    half = cv2.resize(fg[:364] * 255, (MASK_SHAPE[1], MASK_SHAPE[0]), interpolation=cv2.INTER_AREA)
    n, lab, st, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    for k in range(1, n):
        x, y, w, h, area = st[k]
        if area < PIECE_MIN or w > 330 or h > 330:
            continue
        right = int(x + w / 2 >= 960)
        balls = split((lab[y:y + h, x:x + w] == k).astype(np.uint8))
        for u, v, r, length, c, s in balls:
            out.append((f, right, u + x - RIGHT_X0 * right, v + y, r, length, c, s, area, w, h, len(balls)))
    return np.packbits(half >= 120), out


def find(frames, first: int, last: int) -> tuple[np.ndarray, np.ndarray]:
    """(detections, masks) for frames first..last (inclusive). frames: iterator of (frame index, BGR canonical frame) in
    order, starting at max(0, first - LONG) and running to last + LONG or the end of the video."""
    h = ROWS[1] - ROWS[0]
    ring: deque = deque()          # (frame, yellow, small picture) of the 15 newest frames
    samples: deque = deque()       # every LONG_STEP-th frame within +-LONG
    todo: deque = deque()          # frames whose 5 s to come are not read yet
    n_short, n_long = np.zeros((h, 1920), np.uint8), np.zeros((h, 1920), np.uint8)
    total = np.zeros((h // 5, 480, 3), np.float32)
    rows: list = []
    masks: dict = {}
    begun = False
    newest = -1

    def emit(f, m, moving, small):
        n = len(samples)
        fg = m
        if n >= LONG_MIN:
            other = (cv2.absdiff(small, total / n).max(2) > DIFFERS).astype(np.uint8)
            other = cv2.resize(other, (1920, h), interpolation=cv2.INTER_NEAREST)
            fg = cv2.bitwise_and(m, moving | other)
            fg = cv2.bitwise_and(fg, (n_long < LONG_SHARE * n).astype(np.uint8) | other)
        else:
            fg = cv2.bitwise_and(m, moving)
        masks[f], balls = _frame_balls(f, fg)
        rows.extend(balls)

    def flush(everything: bool):
        nonlocal n_long, total
        while todo and (everything or todo[0][0] <= newest - LONG):
            f, m, moving, small = todo.popleft()
            while samples and samples[0][0] < f - LONG:
                _, a, b = samples.popleft()
                n_long -= a
                total -= b
            if f <= last:
                emit(f, m, moving, small)

    def moving_now():
        return (n_short < SHORT_MAX).astype(np.uint8)

    for i, fr in frames:
        if i > last + LONG:
            break
        band = fr[ROWS[0]:ROWS[1]]
        m = cv2.inRange(cv2.cvtColor(band, cv2.COLOR_BGR2HSV), LOW, HIGH) & 1
        m[:, 952:966] = 0                        # the line between the views
        small = cv2.resize(band, (480, h // 5), interpolation=cv2.INTER_AREA).astype(np.float32)
        ring.append((i, m, small))
        n_short += m
        if i % LONG_STEP == 0:
            samples.append((i, m, small))
            n_long += m
            total += small
        if len(ring) > 2 * SHORT + 1:
            n_short -= ring.popleft()[1]
        if len(ring) == 2 * SHORT + 1:
            mv = moving_now()
            if not begun:                        # the first frames of the video share the first full window
                begun = True
                todo.extend((g, k, mv, s) for g, k, s in list(ring)[:SHORT] if g >= first)
            g, k, s = ring[SHORT]
            if g >= first:
                todo.append((g, k, mv, s))
        newest = i
        flush(False)
    if len(ring) == 2 * SHORT + 1:               # and the last ones the last window
        mv = moving_now()
        todo.extend((g, k, mv, s) for g, k, s in list(ring)[SHORT + 1:] if g >= first)
    flush(True)
    empty = np.zeros(MASK_SHAPE[0] * MASK_SHAPE[1] // 8, np.uint8)
    d = np.array(rows, np.float32).reshape(-1, len(COLUMNS))
    return d, np.stack([masks.get(f, empty) for f in range(first, last + 1)])


def halves(first: int, last: int) -> list[tuple[int, int]]:
    """The match in two parts of about equal length, to be searched at the same time."""
    mid = (first + last) // 2
    return [(first, mid), (mid + 1, last)] if last - first > 4 * LONG else [(first, last)]


KEPT_FILE = "view_ball_sightings.npz"


def _kept_signature(match_id: str) -> dict:
    """The settings the sightings depend on (JSON types, as read back)."""
    from .config import video_frame_step
    from .layout import match_spec

    return {"k": int(video_frame_step(match_id)), "layout": match_spec(match_id).as_dict(), "rows": list(ROWS), "right_x0": RIGHT_X0, "colour": [list(LOW), list(HIGH)],
            "background": [SHORT, SHORT_MAX, LONG, LONG_STEP, LONG_SHARE, LONG_MIN, DIFFERS], "piece_min": PIECE_MIN, "columns": list(COLUMNS), "mask": list(MASK_SHAPE)}


def _load_kept(match_id: str, first: int, last: int) -> tuple[np.ndarray, np.ndarray] | None:
    import json

    from .config import video_path, work_dir

    p = work_dir(match_id, "shots") / KEPT_FILE
    if not p.exists():
        return None
    with np.load(p, allow_pickle=False) as z:
        meta, v = json.loads(str(z["meta"])), video_path(match_id)
        if (meta["signature"] != json.loads(json.dumps(_kept_signature(match_id))) or meta["first"] > first or meta["last"] < last
                or v.exists() and v.stat().st_size != meta["video_bytes"]):
            return None
        d, m = z["balls"], z["masks"]
    return d[(d[:, 0] >= first) & (d[:, 0] <= last)], m[first - meta["first"]:last - meta["first"] + 1]


def _save_kept(match_id: str, first: int, last: int, d: np.ndarray, masks: np.ndarray) -> None:
    import json
    import os

    from .config import video_path, work_dir

    p = work_dir(match_id, "shots") / KEPT_FILE
    tmp = p.with_name(f".{p.stem}.{os.getpid()}.npz")
    meta = {"signature": _kept_signature(match_id), "first": int(first), "last": int(last), "video_bytes": video_path(match_id).stat().st_size}
    np.savez_compressed(tmp, meta=np.array(json.dumps(meta)), balls=d, masks=masks)
    tmp.replace(p)


def search(match_id: str, first: int, last: int, workers: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """_search(), all the counter ever needs from the video. With FRC_KEEP_SIGHTINGS=1 the result is kept with the match's work files (docs/vast-rematch.md)
    and used again while settings and video are the same; a match whose video is gone is read from there."""
    from .shots_detect import _video_gone, keep_enabled

    keep = keep_enabled()
    got = _load_kept(match_id, first, last) if keep or _video_gone(match_id) else None
    if got is not None:
        print(f"  balls of the alliance views: kept ones ({KEPT_FILE})", flush=True)
        return got
    d, masks = _search(match_id, first, last, workers)
    if keep:
        _save_kept(match_id, first, last, d, masks)
    return d, masks


def _search(match_id: str, first: int, last: int, workers: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """find() on a match's video; with two workers each half of the match in a process of its own. A half reads 5 s into
    the other one, so it sees the same background; the joined result equals the single search."""
    from .parallel import fork_map
    from .video import iter_frames

    def part(ab):
        a, b = ab
        return find(iter_frames(match_id, start=max(0, a - LONG - SHORT - 1), stop=b + LONG + SHORT + 2), a, b)

    got = fork_map(part, halves(first, last) if workers > 1 else [(first, last)], workers)
    return np.concatenate([d for d, _ in got]), np.concatenate([m for _, m in got])
