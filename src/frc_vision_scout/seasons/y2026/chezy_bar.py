"""Chezy Champs' score bar (2026cc, 1 Jan 2027).

layout.normalise puts the bar's pieces into the canonical frame (BARS["chezy"] in seasons/y2026/__init__.py). Reader takes the place of overlay.GlyphClassifier and answers
in the same form, so everything behind the reading (cleaning, phases, summary) is the usual code: the clock, both scores, both fuel counters with their targets (in the
playoffs the bar shows none), the three teams of each side, and which hub is active. The ring beside an active hub's score takes the place of the FIRST bar's yellow arrow.
The bar names no shift; the shifts follow from the match clock (standstill.from_clock), as for every bar without them.
"""
from __future__ import annotations

import re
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


def carded(p: np.ndarray) -> np.ndarray:
    """The ground of a number whose team carries a card: yellow (qm30: 245, 212, 20 in red, green, blue) or red (not seen yet)."""
    b, g, r = (p[..., k].astype(np.int16) for k in range(3))
    return (r > 180) & (b < 110) & ((g > 170) | (g < 100))


def wide(frame: np.ndarray) -> bool:
    """Do the teams' numbers stand where the wide bar has them? The middle one of each side on white, or, when a card colours one, all six on white or a card's colour."""
    cell = {k: frame[y0:y1, x0:x1] for k, (x0, y0, x1, y1) in AT.items() if "_team" in k}
    white = {k: light(p).mean() > 0.5 for k, p in cell.items()}
    if white["red_team2"] and white["blue_team2"]:
        return True
    return all(white[k] or carded(p).mean() > 0.5 for k, p in cell.items())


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
        there = O.bar_visible(frame) and wide(frame)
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


# ============================================================================ the results screen
# The event's own, 12 s to some minutes after the buzzer: both scores in the red and the blue head, under them five rows per alliance that add up to the score
# (results_screen.read asks for the same), at the foot the match ("Qualification 39", "Match 2 – Round 1 Upper", "Final 1"). Its numbers are in the bar's typeface.
# Measured on 2026cc_qm5, qm39 and f1m1, and on the twelve semifinals that show it. The playoffs' rows stand 18 px lower, beside the alliances' coloured boxes.
HEADS = {"red": (480, 280, 800, 360), "blue": (1120, 280, 1440, 360)}      # x0, y0, x1, y1 of the score
CELLS, ROW_Y, LOWER, HALF = {"red": (742, 814), "blue": (1104, 1180)}, (484, 520, 556, 592, 628), (0, 18), 15
ROW_NAMES = ("auto_fuel", "auto_tower", "teleop_fuel", "teleop_tower", "penalty")
FOOT = (815, 846, 1150, 1440)      # y0, y1, x0, x1
FOOT_SF = (815, 846, 1100, 1440)      # a semifinal's line is longer: it begins at 1118
REJECT, FOOT_REJECT = 0.24, 0.32      # a digit further from every template is not read; the foot is smaller
WORDS = {"qm": (12, 16), "f": (5, 5)}      # glyphs of "Qualification" (two letters fall into pieces) and "Final"
WORD_GAP = 8
SPACE_SHARE = 0.8      # of the widest gap in the foot: a narrower one is no space
MATCH_GLYPHS, DASH_H, TALL = (4, 7), 0.15, 0.5      # glyphs of "Match" (5 or 6 seen); heights in the line's: the dash falls into pieces of 0.06, a small letter has 0.45, a digit 0.7
_reader: list = []


def sides(frame: np.ndarray) -> tuple[str, str] | None:
    """("red", "blue") when the frame is this results screen, fully shown"""
    if frame.shape[:2] != (1080, 1920):
        return None
    f = frame.astype(np.int16)
    flat = lambda y0, y1, x0, x1: f[y0:y1, x0:x1].reshape(-1, 3)      # noqa: E731
    # the white from 440 to 456: in the playoffs the alliances' boxes begin at 459
    for q, want in ((flat(250, 268, 470, 780), (68, 67, 251)), (flat(250, 268, 1160, 1450), (252, 126, 31)), (flat(806, 812, 470, 1450), (68, 68, 68)),
                    (flat(440, 456, 470, 800), (254, 254, 254)), (flat(440, 456, 1110, 1450), (254, 254, 254))):
        if np.abs(q.mean(0) - want).max() > 14 or q.std(0).max() > 9:
            return None
    return "red", "blue"


def _say(img: np.ndarray, mode: str, kind: str) -> tuple[str, float]:
    if not _reader:
        _reader.append(Reader())
    X, y = _reader[0].kinds[kind]
    m = O.text_mask(img, mode)
    g = [x for x in O.segment(m) if x[3] - x[2] > 0.4 * m.shape[0]]
    if not 1 <= len(g) <= 4:
        return "", 9.0
    d = O.feature_distance(np.stack([O.glyph_feature(q, m.shape[0]) for q in g]), X)
    return "".join(str(y[i]) for i in d.argmin(1)), float(d.min(1).max())


def _number(img: np.ndarray, mode: str, kind: str) -> int | None:
    s, worst = _say(img, mode, kind)
    return int(s) if s.isdigit() and worst <= REJECT else None


def names_sf(img: np.ndarray, number: str) -> bool:
    """Does the foot name this semifinal? "Match 11 – Round 4 Upper": the number stands between the first space and the dash. Gaps alone do not tell it: the two ones of 11
    stand 10 px apart, the dash only 7 px behind a 4."""
    light_on_dark = 255 - img
    mask = O.text_mask(light_on_dark, "d")
    g, h = O.segment(mask, min_mass=3.0), mask.shape[0]
    tall = [(x[3] - x[2]) / h for x in g]
    dash = next((i for i, t in enumerate(tall) if t < DASH_H), 0)
    a = dash - len(number)
    spaces = [i + 1 for i, (p, q) in enumerate(zip(g, g[1:])) if q[0] - p[1] >= WORD_GAP]
    if not MATCH_GLYPHS[0] <= a <= MATCH_GLYPHS[1] or not spaces or spaces[0] != a or min(tall[a:dash]) < TALL:
        return False
    if sum(i > dash for i in spaces) != 3:      # before "Round", its number, and "Upper" or "Lower"
        return False
    s, worst = _say(light_on_dark[:, max(0, g[a][0] - 4):g[dash - 1][1] + 3], "d", "team")
    return s == number and worst <= FOOT_REJECT


def names(img: np.ndarray, match_id: str) -> bool:
    """Does the foot name this match? A qualification and a final: the number at its end, and before it one word of the right length. img: foot_of()."""
    m = re.fullmatch(r"\d{4}[a-z0-9]+_(qm|sf|f)(\d+)(?:m(\d+))?", match_id)
    if m and m[1] == "sf":
        return names_sf(img, m[2])
    light_on_dark = 255 - img
    mask = O.text_mask(light_on_dark, "d")
    g = O.segment(mask, min_mass=3.0)
    gap = [int(b[0] - a[1]) for a, b in zip(g, g[1:])]
    wide = [i + 1 for i, w in enumerate(gap) if w >= max(WORD_GAP, SPACE_SHARE * max(gap))]      # between the two ones of 11 lie 9 px, before them 13
    if not m or not wide:
        return False
    number, a = (m[3] if m[1] == "f" else m[2]), wide[-1]
    if len(g) - a != len(number):
        return False
    s, worst = _say(light_on_dark[:, max(0, g[a][0] - 4):], "d", "team")
    if s != number or worst > FOOT_REJECT:
        return False
    lo, hi = WORDS[m[1]]
    return len(wide) == 1 and lo <= a <= hi


def foot_of(frame: np.ndarray, match_id: str) -> np.ndarray:
    y0, y1, x0, x1 = FOOT_SF if "_sf" in match_id else FOOT
    return frame[y0:y1, x0:x1]


def read_screen(frame: np.ndarray, match_id: str) -> dict | None:
    """As results_screen.read: {"red": {the five rows, score}, "blue": ..., "named"} when the foot names this match and the rows add up to the score on both sides, else None"""
    if sides(frame) is None:
        return None
    for down in LOWER:
        out, carded = {}, 0
        for al, (x0, x1) in CELLS.items():
            v = {k: _number(frame[y + down - HALF:y + down + HALF, x0:x1], "d", "team") for k, y in zip(ROW_NAMES, ROW_Y)}
            hx0, hy0, hx1, hy1 = HEADS[al]
            v["score"] = _number(frame[hy0:hy1, hx0:hx1], "w", "score")
            if None in v.values():
                break
            if sum(v[k] for k in ROW_NAMES) != v["score"]:
                carded += 1      # a red card takes the score, not the fuel
                if v["score"] or carded > 1:
                    break
            out[al] = v
        if len(out) == 2:
            return {**out, "named": True} if names(foot_of(frame, match_id), match_id) else None      # these recordings go on for minutes, into other matches
    return None
