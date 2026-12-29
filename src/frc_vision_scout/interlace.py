"""Interlaced material inside a video of full frames: found and undone, per picture part.

Some broadcasts weave a camera's two half pictures into one frame: the even rows show one instant, the odd rows the next one, 1/60 s later. Whatever moves is
then striped, and a number on a moving bumper cannot be read. In the 2026 season (one match of each of 23 events looked at, experiment 101): the Curie Division
throughout, and the field camera, not the alliance views, of McMaster, Waterloo and Niagara.

video._iter_raw and video.read_frame pass every frame through undo() when parts(match) names rows. A part is a camera picture of the broadcast layout: the field
camera, or the two alliance views below it. Whether a part is woven is measured once per match on the video itself (view_balls.row_comb over PAIRS pairs of
frames, median over COMB) and kept in work/<match>/interlace.json with the video's name and size and the rows measured: a corrected layout is measured again. A match without woven parts gets its frames untouched: the
same array, so every output stays byte for byte the same. FRC_DEINTERLACE=0 switches it off.

undo() is the method of ffmpeg's bwdif filter (first half picture, one frame out for one in): the even rows stay as they are; an odd row is wanted at their instant
and lies between the odd rows of the frame before and of this one, so where nothing moves it is their mean, and where something moves it is filled in from the rows
around it, held within what the movement allows. The frames before and after are needed for that, so whoever reads a frame reads its neighbours too
(video.py); a frame is the same whether it is read in passing or by a seek. A simpler rule that looked at one frame alone gave a third of the gain in accepted reads.
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import cv2
import numpy as np

PAIRS, COMB = 14, 1.0      # pairs of frames looked at; view_balls.COMB, about 0.5 for a normal picture and over 1.6 for a woven one
LEAST = 4                  # pairs with movement a part needs before it can be called woven
THREADS, BANDS = 4, 3      # threads a frame is worked on with; parts of a picture done side by side
STILL = 8                  # grey levels of change between the frames below which a place counts as standing still


def enabled() -> bool:
    return os.environ.get("FRC_DEINTERLACE", "").strip().lower() not in ("0", "off", "false", "no")


def layout_parts(spec) -> dict[str, tuple[tuple[int, int], tuple[int, int]]]:
    """{part: (its rows in the file's frame, the rows measured: no title, no score bar)}."""
    from .layout import COMPOSITES, FIELD_ROWS, SIDE_VIEW_ROWS, SMALL_BAR, camera_rows, side_band

    if spec.field_tall:
        a, b = camera_rows(spec)
        if spec.bar == "small":
            b = min(b, SMALL_BAR[1])
        return {"field": (spec.field_tall, (a, b))}
    if spec.standard:
        return {"field": ((0, FIELD_ROWS), (60, FIELD_ROWS)), "views": ((FIELD_ROWS, 1080), (FIELD_ROWS + 20, 905))}
    if spec.side_place:
        (y, b), top = side_band(spec, spec.side_place), spec.field_rows[0] if spec.field_rows else 176
        return {"field": ((0, y), (top, y - 4)), "views": ((y, b), (y + 50, min(980, b - 4)))}
    if spec.field_y0 == COMPOSITES["cmp2026"].field_y0 and spec.side_views:
        y = SIDE_VIEW_ROWS[0]
        return {"field": ((0, y), (176, y - 4)), "views": ((y, 1080), (y + 50, 980))}
    return {"field": ((0, 1080), (176, 800))}


def row_comb(a: np.ndarray, b: np.ndarray) -> float:
    """How striped the moving parts of picture b are (a = the frame before): difference of a row to the next rows over its
    difference to the rows after them. About 0.5 for a normal picture, over 1.6 for one woven from two instants."""
    a, b = (cv2.cvtColor(x, cv2.COLOR_BGR2GRAY).astype(np.float32) for x in (a, b))
    moving = abs(a - b)[2:-2] > 25
    if moving.sum() < 500:
        return float("nan")
    near = abs(b[2:-2] - 0.5 * (b[1:-3] + b[3:-1]))[moving].sum()
    return float(near / max(abs(b[2:-2] - 0.5 * (b[:-4] + b[4:]))[moving].sum(), 1e-6))


def measure(match_id: str) -> dict[str, float | None]:
    """The comb of each part, None without enough movement."""
    from .config import video_frame_step, video_path
    from .layout import match_spec
    from .video import open_video

    cap, k = open_video(video_path(match_id)), video_frame_step(match_id)
    n, parts_, got = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), layout_parts(match_spec(match_id)), {}
    for f in np.linspace(0.15 * n, 0.85 * n, PAIRS).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(f))
        ok, a = cap.read()
        for _ in range(k - 1):
            cap.grab()
        ok2, b = cap.read()
        if ok and ok2:
            for name, (_, (y0, y1)) in parts_.items():
                got.setdefault(name, []).append(row_comb(a[y0:y1], b[y0:y1]))
    cap.release()
    out = {}
    for name in parts_:
        v = [x for x in got.get(name, []) if np.isfinite(x)]
        out[name] = round(float(np.median(v)), 3) if len(v) >= LEAST else None
    return out


def _same(d: dict, video: str, size: int, rows: dict) -> bool:
    """whether a kept measurement is of this file and these rows (one from before 27 Dec 2026 does not say the rows: measured again)"""
    return (d["video"], d["bytes"], d.get("rows")) == (video, size, _plain(rows))


def _plain(rows: dict) -> dict:
    return {p: [list(a), list(b)] for p, (a, b) in rows.items()}


@lru_cache(maxsize=8)
def _known(match_id: str, video: str, size: int, parts_: tuple) -> tuple[tuple[int, int], ...]:
    from .config import WORK_DIR

    f, rows = WORK_DIR / match_id / "interlace.json", dict(parts_)
    try:
        d = json.loads(f.read_text())
        assert _same(d, video, size, rows)
    except (OSError, ValueError, KeyError, AssertionError):
        d = {"video": video, "bytes": size, "rows": _plain(rows), "comb": measure(match_id)}
        d["woven"] = [p for p, c in d["comb"].items() if c is not None and c > COMB]
        if d["woven"]:
            print(f"{match_id}: interlaced picture ({', '.join(d['woven'])}), undone in every frame", flush=True)
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            t = f.with_name(f".{f.name}.{os.getpid()}")
            t.write_text(json.dumps(d, indent=1))
            os.replace(t, f)
        except OSError:
            pass                    # a folder that cannot be written: measured again next time
    return tuple(rows[p][0] for p in d["woven"] if p in rows)


def parts(match_id: str) -> tuple[tuple[int, int], ...]:
    """Rows (y0, y1) of the file's frames that are woven from two instants; () for nearly every match."""
    from .config import video_path
    from .layout import match_spec

    if not enabled():
        return ()
    p = video_path(match_id)
    try:
        return _known(match_id, p.name, p.stat().st_size, tuple(layout_parts(match_spec(match_id)).items()))
    except OSError:                 # no video: whoever reads it will say so
        return ()


PLAIN = 0.8                # a comb under this is a normal picture's without a doubt


def plain(match_id: str, part: str = "field") -> bool:
    """Has parts() measured this part of the match's video, and was it a normal picture without a doubt?"""
    from .config import WORK_DIR, video_path
    from .layout import match_spec

    if not enabled():
        return False
    parts(match_id)
    try:
        d, p = json.loads((WORK_DIR / match_id / "interlace.json").read_text()), video_path(match_id)
        c = d["comb"].get(part)
        return _same(d, p.name, p.stat().st_size, layout_parts(match_spec(match_id))) and c is not None and c < PLAIN
    except (OSError, ValueError, KeyError):
        return False


def _odd_rows(e: np.ndarray, e0: np.ndarray, e2: np.ndarray, odd0: np.ndarray, odd1: np.ndarray) -> np.ndarray:
    """The odd rows at the instant of the even ones. e, e0, e2: the even rows of this frame, the one before and the one after; odd0, odd1: the odd rows
    of the frame before and of this one."""
    n, w = e.shape[:2]
    below = lambda a: np.concatenate([a[1:], a[-1:]])         # noqa: E731 - the next row of the same half picture
    d0, d2, t0 = cv2.absdiff(e0, e), cv2.absdiff(e2, e), cv2.absdiff(odd0, odd1)
    still = cv2.addWeighted(odd0, 0.5, odd1, 0.5, 0)
    diff = cv2.max(cv2.max(cv2.addWeighted(d0, 0.5, below(d0), 0.5, 0), cv2.addWeighted(d2, 0.5, below(d2), 0.5, 0)), cv2.convertScaleAbs(t0, alpha=0.5))
    e1 = below(e)
    off = cv2.max(cv2.subtract(still, cv2.max(e, e1)), cv2.subtract(cv2.min(e, e1), still))      # the mean of two instants that fits neither neighbour
    b, g, r = cv2.split(cv2.max(diff, off))
    q = np.flatnonzero(cv2.max(cv2.max(b, g), r) > STILL)
    if len(q):
        y, x = q // w, q % w
        row = {k: np.clip(y + k, 0, n - 1) * w + x for k in (-2, -1, 1, 2)}
        row[0] = q
        flat = {id(a): a.reshape(-1, 3) if a.flags.c_contiguous else np.ascontiguousarray(a).reshape(-1, 3) for a in (e, odd0, odd1, diff, t0)}
        at = lambda a, k: flat[id(a)].take(row[k], 0).astype(np.int16)            # noqa: E731
        c, f, c3, f3 = at(e, 0), at(e, 1), at(e, -1), at(e, 2)                    # the even rows above and below the odd row
        p2 = {k: at(odd0, k) + at(odd1, k) for k in (-2, -1, 0, 1, 2)}
        d, dif = p2[0] >> 1, at(diff, 0)
        up2, dn2, dc, de = (p2[-1] >> 1) - c, (p2[1] >> 1) - f, d - c, d - f
        most = np.maximum(np.maximum(de, dc), np.minimum(up2, dn2))
        least = np.minimum(np.minimum(de, dc), np.maximum(up2, dn2))
        lim = np.maximum(np.maximum(dif, least), -most)
        v = (c + f).astype(np.float32) * (5077 / 8192) - (c3 + f3).astype(np.float32) * (981 / 8192)
        edge = np.flatnonzero((np.abs(c - f) > at(t0, 0)).any(1))
        if len(edge):
            part = lambda a: a[edge].astype(np.float32)                              # noqa: E731
            sharp = ((part(p2[0]) * 5570 - (part(p2[-1]) + part(p2[1])) * 3801 + (part(p2[-2]) + part(p2[2])) * 1016) * (0.25 / 8192)
                     + part(c + f) * (4309 / 8192) - part(c3 + f3) * (213 / 8192))
            v[edge] = np.where(np.abs(c[edge] - f[edge]) > at(t0, 0)[edge], sharp, v[edge])
        v = np.minimum(np.maximum(v, d - lim), d + lim)
        still.reshape(-1, 3)[q] = np.clip(v, 0, 255)
    return still


@lru_cache(maxsize=1)
def _pool(pid: int) -> ThreadPoolExecutor:      # one per process: a pool does not survive a fork
    return ThreadPoolExecutor(THREADS, thread_name_prefix="interlace")


def undo(before: np.ndarray, frame: np.ndarray, after: np.ndarray, rows: tuple[tuple[int, int], ...]) -> np.ndarray:
    """The frame with these rows as they were at the instant of its even rows (a copy; the frame itself without rows). before, after: the
    file's frames next to it, the frame itself where there is none."""
    if not rows:
        return frame
    out, jobs = frame.copy(), []
    for y0, y1 in rows:
        y0 += y0 % 2                                              # an even row first, as the weaving counts from the frame's top
        n = (y1 - y0) // 2
        cut = [n * i // BANDS for i in range(BANDS + 1)] if n >= 40 * BANDS else [0, n]
        jobs += [(y0, n, a, b) for a, b in zip(cut, cut[1:])]

    def band(j):
        y0, n, a, b = j
        lo, hi = max(0, a - 3), min(n, b + 3)                     # the method looks two rows of a half picture up and down
        even, odd = slice(y0 + 2 * lo, y0 + 2 * hi, 2), slice(y0 + 2 * lo + 1, y0 + 2 * hi, 2)
        out[y0 + 2 * a + 1:y0 + 2 * b:2] = _odd_rows(frame[even], before[even], after[even], before[odd], frame[odd])[a - lo:b - lo]

    list(_pool(os.getpid()).map(band, jobs))
    return out
