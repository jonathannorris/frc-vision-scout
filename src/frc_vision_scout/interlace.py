"""Interlaced material inside a video of full frames: found and undone, per picture part.

Some broadcasts weave a camera's two half pictures into one frame: the even rows show one instant, the odd rows the next one, 1/60 s later. Whatever moves is
then striped, and a number on a moving bumper cannot be read. In the 2026 season (one match of each of 23 events looked at, experiment 101): the Curie Division
throughout, and the field camera, not the alliance views, of McMaster, Waterloo and Niagara.

video._iter_raw and video.read_frame pass every frame through undo() when parts(match) names rows. A part is a camera picture of the broadcast layout: the field
camera, or the two alliance views below it. Whether a part is woven is measured once per match on the video itself (view_balls.row_comb over PAIRS pairs of
frames, median over COMB) and kept in work/<match>/interlace.json with the video's name and size. A match without woven parts gets its frames untouched: the
same array, so every output stays byte for byte the same. FRC_DEINTERLACE=0 switches it off.

undo() keeps the even rows as they are and replaces an odd row's pixels only where the picture is striped, by the rows above and below. What stands still keeps
its full height. It looks at one frame alone, so a frame is the same whether it is read in passing or by a seek.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

import cv2
import numpy as np

PAIRS, COMB = 14, 1.0      # pairs of frames looked at; view_balls.COMB, about 0.5 for a normal picture and over 1.6 for a woven one
LEAST = 4                  # pairs with movement a part needs before it can be called woven
STRIPE = 8                 # grey levels by which an odd row must lie on one side of both its neighbours to count as striped
AROUND = (9, 5)            # width, height (in rows of one half picture) replaced around a striped pixel


def enabled() -> bool:
    return os.environ.get("FRC_DEINTERLACE", "").strip().lower() not in ("0", "off", "false", "no")


def layout_parts(spec) -> dict[str, tuple[tuple[int, int], tuple[int, int]]]:
    """{part: (its rows in the file's frame, the rows measured: no title, no score bar)}."""
    from .layout import COMPOSITES, FIELD_ROWS, SIDE_VIEW_ROWS

    if spec.standard:
        return {"field": ((0, FIELD_ROWS), (60, FIELD_ROWS)), "views": ((FIELD_ROWS, 1080), (FIELD_ROWS + 20, 905))}
    if spec.field_y0 == COMPOSITES["cmp2026"].field_y0 and spec.side_views:
        y = SIDE_VIEW_ROWS[0]
        return {"field": ((0, y), (176, y - 4)), "views": ((y, 1080), (y + 50, 980))}
    return {"field": ((0, 1080), (176, 800))}


def measure(match_id: str) -> dict[str, float | None]:
    """The comb of each part, None without enough movement."""
    from .config import video_frame_step, video_path
    from .layout import match_spec
    from .video import open_video
    from .view_balls import row_comb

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


@lru_cache(maxsize=8)
def _known(match_id: str, video: str, size: int) -> tuple[tuple[int, int], ...]:
    from .config import WORK_DIR
    from .layout import match_spec

    f = WORK_DIR / match_id / "interlace.json"
    try:
        d = json.loads(f.read_text())
        assert (d["video"], d["bytes"]) == (video, size)
    except (OSError, ValueError, KeyError, AssertionError):
        d = {"video": video, "bytes": size, "comb": measure(match_id)}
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
    rows = layout_parts(match_spec(match_id))
    return tuple(rows[p][0] for p in d["woven"] if p in rows)


def parts(match_id: str) -> tuple[tuple[int, int], ...]:
    """Rows (y0, y1) of the file's frames that are woven from two instants; () for nearly every match."""
    from .config import video_path

    if not enabled():
        return ()
    p = video_path(match_id)
    try:
        return _known(match_id, p.name, p.stat().st_size)
    except OSError:                 # no video: whoever reads it will say so
        return ()


def undo(frame: np.ndarray, rows: tuple[tuple[int, int], ...]) -> np.ndarray:
    """The frame with the striped places of these rows taken from the even rows alone (a copy; the frame itself without rows)."""
    if not rows:
        return frame
    out = frame.copy()
    for y0, y1 in rows:
        y0 += y0 % 2                                                  # an even row first, as the weaving counts from the frame's top
        a = frame[y0:y1]
        n = len(a[1::2])
        up, odd = a[0::2][:n], a[1::2]
        down = np.concatenate([a[2::2], up[-1:]])[:n]
        lo, hi = cv2.min(up, down), cv2.max(up, down)
        off = cv2.max(cv2.subtract(odd, hi), cv2.subtract(lo, odd))   # how far outside its two neighbours, 0 when between them
        b, g, r = cv2.split(cv2.compare(off, STRIPE, cv2.CMP_GT))
        m = cv2.dilate(cv2.max(cv2.max(b, g), r), np.ones((AROUND[1], AROUND[0]), np.uint8))
        out[y0 + 1:y1:2] = cv2.copyTo(cv2.addWeighted(up, 0.5, down, 0.5, 0), m, odd.copy())
    return out
