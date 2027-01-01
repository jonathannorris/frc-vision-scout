"""Chezy Champs' score bar (2026cc, 1 Jan 2027).

layout.normalise puts the bar's pieces into the canonical frame (BARS["chezy"] in seasons/y2026/__init__.py). Reader takes the place of overlay.GlyphClassifier and answers
in the same form, so everything behind the reading (cleaning, phases, summary) is the usual code: the clock, both scores, both fuel counters with their targets (in the
playoffs the bar shows none), the three teams of each side, and which hub is active. The ring beside an active hub's score takes the place of the FIRST bar's yellow arrow.
The bar names no shift; the shifts follow from the match clock (standstill.from_clock), as for every bar without them.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ... import overlay as O
from . import BARS

TEMPLATES = Path(__file__).with_name("chezy_templates.npz")
BAR = "chezy"
AT = {k: dst for k, (dst, _) in BARS[BAR]["more"].items()}
LINE, LINE_MIN = 110, 0.9        # the line between fuel and target, one row thin: lightness of its darkest channel (130 to 160 over grounds of 30 and 65), share of the columns
RING_MIN = 0.04       # share of light pixels in an active hub's ring and its number


def light(p: np.ndarray) -> np.ndarray:
    return p.min(2) > 170


class Reader(O.GlyphClassifier):
    """overlay.GlyphClassifier for this bar: overlay.read_frame_values takes what quick() says for the whole answer."""

    def __init__(self):
        with np.load(TEMPLATES, allow_pickle=False) as z:
            self.kinds = {k[:-2]: (z[k], z[k[:-2] + "_y"]) for k in z.files if k.endswith("_X")}
        self.memo_on, self.memo, self.bar = O.fast_enabled(), {}, None

    def piece(self, frame: np.ndarray, name: str, mode: str, kind: str) -> str | None:
        x0, y0, x1, y1 = AT[name]
        img = frame[y0:y1, x0:x1]
        if not self.memo_on:
            return self._read(img, mode, kind)[0]
        b, hit = img.tobytes(), self.memo.get(name)
        if hit is None or hit[0] != b:
            hit = self.memo[name] = b, self._read(img, mode, kind)[0]
        return hit[1]

    def fuel(self, frame: np.ndarray, al: str) -> str | None:
        x0, y0, x1, y1 = AT[f"{al}_line"]
        if (frame[y0:y1, x0 + 7:x1 - 7].min(2).max(0) > LINE).mean() < LINE_MIN:
            return self.piece(frame, f"{al}_alone", "w", "fuel")
        n, of = self.piece(frame, f"{al}_fuel", "w", "fuel"), self.piece(frame, f"{al}_target", "w", "fuel")
        return f"{n}/{of}" if n and of else n

    def quick(self, frame: np.ndarray):
        # before the match the bar is narrow, with the teams' logos where the numbers will be: it says nothing yet
        there = O.bar_visible(frame) and all(light(frame[y0:y1, x0:x1]).mean() > 0.5 for x0, y0, x1, y1 in (AT["red_team2"], AT["blue_team2"]))
        ring = [float(light(frame[y0:y1, x0:x1]).mean() > RING_MIN) if there else 0.0 for x0, y0, x1, y1 in (AT["red_ring"], AT["blue_ring"])]
        if not there:
            return False, tuple(ring), {}
        return True, tuple(ring), {"timer": self.piece(frame, "timer", "d", "timer"), "shift": None,
                                   **{f"{al}_score": self.piece(frame, f"{al}_score", "w", "score") for al in ("red", "blue")},
                                   **{f"{al}_fuel": self.fuel(frame, al) for al in ("red", "blue")}}

    def read_shift(self, img: np.ndarray, mode: str) -> None:
        return None

    def teams(self, frame: np.ndarray) -> dict:
        say = {al: [O.parse("team", self.piece(frame, f"{al}_team{k}", "d", "team")) for k in (1, 2, 3)] for al in ("red", "blue")}
        return {al: [v[0] if v else None for v in x] for al, x in say.items()}
