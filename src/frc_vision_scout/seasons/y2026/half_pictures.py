"""The two half pictures of an interlaced field camera whose picture was enlarged after the weaving, for the passes (view_passes.py, version 3.3).

Durham's field camera (2026onosh) is a 486-line picture stretched to 1080 rows: a half picture has a line every 4.44 rows. interlace.py compares
neighbouring rows and cannot see that, and undo() could not mend it. A fast ball is then two striped ghosts half a frame apart, and in a stream the
ghosts of neighbours melt together. Here the stripes are measured (stripes()), the two half pictures are drawn apart (Half), and the balls are searched in
each. Each is a whole video of its own with 30 pictures a second, the second one half a frame later.

It switches itself on by what it measures, not by the event: the stripes must agree in place all over the match (AGREE), be strong (POWER) and wider than
the rows themselves (WIDEST): in a picture woven row by row (McMaster, Waterloo, Niagara) the usual search copes, and a second reading brought as many
wrong passes as right ones.
Tried on 27 Dec 2026 with 2026onosh_sf7m1 and sf2m1 (experiment 94, part 8). It needs the video: kept sightings hold no half pictures.
"""
from __future__ import annotations

from typing import NamedTuple

import cv2
import numpy as np

from . import view_balls as VB

ROWS, TALL = (160, 535), 36          # rows looked at (below any bar and banner), rows of one piece
PAIRS, MOVES, OFTEN, LEAST = 30, 25, 0.35, 3      # pairs of frames; grey levels; share of a piece's column that moved; columns
PERIODS = np.arange(0.12, 0.40, 0.0006)          # stripes per row: 2.5 to 8.3 rows wide
AGREE, POWER = 0.5, 0.15             # Durham 0.68 to 0.71 and 0.41 to 0.48; Barrie, North Bay, Humber at most 0.40 and 0.05, McMaster, Niagara, Waterloo 0.16 agreement
HALF = 0.5                           # frames from the first half picture to the second


class Stripes(NamedTuple):
    rows: float                      # from line to line of one half picture
    first: float                     # the row of a line of the half picture that was taken first (0 <= first < rows)
    agree: float
    power: float

    @property
    def shown(self) -> bool:
        return self.agree >= AGREE and self.power >= POWER


def _grey(x: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(x, cv2.COLOR_BGR2GRAY).astype(np.float32)


def _look(a: np.ndarray, b: np.ndarray) -> tuple:
    """The moving pieces of picture b (a = the one before), at every width of stripes: the sum of the squared amplitudes (their sign, which half is the
    brighter, falls out), of their sizes, and the pieces' own strength."""
    lo, hi = ROWS
    A, B = _grey(a[lo:hi]), _grey(b[lo:hi])
    s, q, e = np.zeros(len(PERIODS), complex), np.zeros(len(PERIODS)), 0.0
    t = np.arange(TALL)
    T, w = np.vander(t, 4).astype(float), np.hanning(TALL + 2)[1:-1]
    M = (np.eye(TALL) - T @ np.linalg.pinv(T)) * w[:, None]                  # without what changes slowly down the piece
    for y in range(0, len(A) - TALL + 1, TALL // 2):
        m = (abs(A[y:y + TALL] - B[y:y + TALL]) > MOVES).mean(0) > OFTEN
        if m.sum() < LEAST:
            continue
        X = M @ B[y:y + TALL][:, m]
        F = np.exp(-2j * np.pi * (lo + y + t)[None] * PERIODS[:, None]) @ X
        s, q, e = s + (F ** 2).sum(1), q + (abs(F) ** 2).sum(1), e + float((X ** 2).sum())
    return s, q, e


def measure(pairs: list) -> Stripes | None:
    """pairs: (frame, the next one), canonical, spread over the match. None without enough movement."""
    got = [_look(a, b) for a, b in pairs]
    s, q, e = (sum(g[k] for g in got) for k in range(3)) if got else (0, 0, 0.0)
    if not e:
        return None
    k = int(np.argmax(abs(s)))
    rows, line = 1 / PERIODS[k], -np.angle(s[k]) / (4 * np.pi * PERIODS[k])          # a crest or a hollow: a line of either half
    lines = [float((line + h * rows / 2) % rows) for h in (0, 1)]
    out = Stripes(float(rows), lines[0], float(abs(s[k]) / q[k]), float(q[k] / e))
    if out.shown:
        P, Q, near = Half(rows, lines[0]), Half(rows, lines[1]), np.zeros(2)       # the second half of one frame lies nearer the first of the next one
        for a, b in pairs:
            near += [cv2.absdiff(P(b), Q(a)).mean(), cv2.absdiff(Q(b), P(a)).mean()]
        out = out._replace(first=lines[int(near[1] < near[0])])
    return out


class Half:
    """One half picture of the field window, its missing rows filled in from its own lines."""

    def __init__(self, rows: float, first: float, height: int = VB.FIELD.rows[1], width: int = 1920):
        at = np.arange(first % rows, height - 0.5, rows)
        place = np.clip((np.arange(height) - at[0]) / rows, 0, len(at) - 1)
        x = np.arange(width, dtype=np.float32)
        self.height = height
        self.take, self.fill = (cv2.convertMaps(*np.meshgrid(x, y.astype(np.float32)), cv2.CV_16SC2) for y in (at, place))

    def __call__(self, frame: np.ndarray) -> np.ndarray:
        return cv2.remap(cv2.remap(frame[:self.height], *self.take, cv2.INTER_LINEAR), *self.fill, cv2.INTER_LINEAR)


def stripes(match_id: str, start: int, end: int) -> Stripes | None:
    """Measured on the match's video; None without a video."""
    from ...config import video_path
    from ...video import read_frame

    if not video_path(match_id).exists():
        return None
    pairs = []
    for f in np.linspace(start, end - 2, PAIRS).astype(int):
        try:
            pairs.append((read_frame(match_id, int(f)), read_frame(match_id, int(f) + 1)))
        except IndexError:
            continue
    return measure(pairs)


def search(match_id: str, start: int, end: int, s: Stripes) -> list[tuple[np.ndarray, np.ndarray, float]]:
    """(balls, yellow masks, frames later than the frame's number) of the two half pictures, as view_balls.search gives them for the whole picture."""
    from ...video import iter_frames

    halves = [Half(s.rows, s.first), Half(s.rows, s.first + s.rows / 2)]
    runs = [VB.Finder(start, end, VB.FIELD) for _ in halves]
    for i, fr in iter_frames(match_id, start=max(0, start - VB.LONG - VB.SHORT - 1), stop=end + VB.LONG + VB.SHORT + 2):
        for run, half in zip(runs, halves):
            run.add(i, half(fr))
    return [(*run.done(), k * HALF) for k, run in enumerate(runs)]
