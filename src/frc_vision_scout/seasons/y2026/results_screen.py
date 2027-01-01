"""The results screen after a match: the fuel that counts, read from the video.

The score bar stops at 0:00, but fuel on its way still counts: at Houston up to 47 per alliance, about 9 on average over 23 events. From 12 to 25 s after the
buzzer the broadcast shows the match's results with AUTO FUEL and TELEOP FUEL per alliance. Their sum is the count with that tail (experiment 108).

A screen is taken only when all of this holds (read(), agrees()):
  * the white and grey rows and the red and blue head are where the screen has them, not half faded;
  * for both alliances the five numbers add up to the big score. One may have the score 0 with fuel in its rows: a red card in the playoffs takes
    the score, not the fuel (2026tuhc_sf9m1). The other one must add up;
  * the match named on it is this match (a preview or another match's screen is not);
  * its auto fuel is the bar's (within AUTO_SLACK) and its total is not below the bar's last value.
Nothing here uses the official count.

FRC_RESULTS_SCREEN=0 leaves it out. Files: results_screen.json per match; results_templates.npz, digits cut from 12 screens read by eye (build())."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import cv2
import numpy as np

from ...overlay import feature_distance, glyph_feature, segment, text_mask

FILE = "results_screen.json"
TEMPLATE_PATH = Path(__file__).with_name("results_templates.npz")
FROM_S, STEP_S = 8.0, 0.2             # seconds after the end from which it is looked for, and how often
REJECT = 0.24                         # a digit further from every template is not read
AUTO_SLACK = 5                        # fuel by which the screen's auto may differ from the bar's
COUNT_S = 3.0                         # seconds after the end in which fuel on its way still counts
MOST = 60                             # more than this cannot be on its way at the buzzer (47 the most seen): something else is wrong
FALL, FALL_S = 5, 5.0                  # a counter that shows so much less for good, so long before the end, is no count any more
SIDES = ((600, 960), (960, 1320))     # the two halves (px of a 1920x1080 picture)
CELL = {"left": (606, 746), "right": (1174, 1316)}
ROWS = {"auto_fuel": (371, 421), "auto_tower": (425, 475), "teleop_fuel": (533, 583), "teleop_tower": (587, 637), "penalty": (641, 691)}
SCORE = (186, 308)
HEAD = (16, 66, 600, 1610)            # y0, y1, x0, x1 of the line that names the match
WHITE, GREY = ((395, 408), (447, 460), (556, 569), (609, 622)), ((338, 349), (500, 511), (660, 671))
CLEAR = ((760, 860), (1060, 1160))    # columns without text in the rows
BESIDE = ((750, 768), (1152, 1170))   # the same in the grey rows: Turkey's screen has "UZAKTAN KONTROL" (773 to 1148) where the others have "TELEOP"
_templates: dict = {}


def enabled() -> bool:
    return os.environ.get("FRC_RESULTS_SCREEN", "1").strip().lower() not in ("0", "off", "no", "false")


def sides(frame: np.ndarray) -> tuple[str, str] | None:
    """(alliance on the left, on the right) when the frame is a results screen that is fully shown, else None"""
    if frame.shape[:2] != (1080, 1920):
        return None
    f = frame.astype(np.int16)
    for (x0, x1), (g0, g1) in zip(CLEAR, BESIDE):
        for y0, y1 in WHITE:
            q = f[y0:y1, x0:x1].reshape(-1, 3)
            if q.min(1).mean() < 236 or q.std(0).max() > 9:
                return None
        for y0, y1 in GREY:
            q = f[y0:y1, g0:g1].reshape(-1, 3).mean(0)
            if not (195 < q.min() and q.max() < 238 and q.max() - q.min() < 14):
                return None
    out = []
    for x0, x1 in ((606, 640), (1280, 1314)):
        b, _, r = f[84:96, x0:x1].reshape(-1, 3).mean(0)
        out.append("red" if r > 170 and b < 90 else "blue" if b > 120 and r < 90 else "")
    return (out[0], out[1]) if sorted(out) == ["blue", "red"] else None


def _kind(kind: str) -> tuple[np.ndarray, np.ndarray]:
    if not _templates:
        with np.load(TEMPLATE_PATH, allow_pickle=False) as z:
            _templates.update({k[:-2]: (z[k], z[k[:-2] + "_y"]) for k in z.files if k.endswith("_X")})
    return _templates[kind]


def _digits(glyphs: list, height: int, kind: str) -> tuple[str, float]:
    X, y = _kind(kind)
    d = feature_distance(np.stack([glyph_feature(g, height) for g in glyphs]), X)
    return "".join(str(y[i]) for i in d.argmin(1)), float(d.min(1).max())


def number(img: np.ndarray, mode: str, kind: str) -> int | None:
    m = text_mask(img, mode)
    g = [x for x in segment(m) if x[3] - x[2] > 0.4 * m.shape[0]]
    if not 1 <= len(g) <= 4:
        return None
    s, worst = _digits(g, m.shape[0], kind)
    return int(s) if worst <= REJECT else None


def head_glyphs(img: np.ndarray) -> tuple[list, list[int]]:
    """(glyphs, gaps in px between them) of the line that names the match. The championship's line has sponsors on the left, up to a white rule."""
    m = text_mask(img, "w")
    rule = np.flatnonzero((m > 0.5).mean(0) > 0.97)
    m = m[:, rule[-1] + 3:] if len(rule) and rule[-1] < 0.6 * m.shape[1] else m
    g: list = []
    for x in segment(m, min_mass=3.0):          # a round small letter is cut in two when it is as wide as high: put together again
        if g and x[0] <= g[-1][1] and max(x[3] - x[2], g[-1][3] - g[-1][2]) < 0.5 * m.shape[0]:
            y0, y1 = min(x[2], g[-1][2]), max(x[3], g[-1][3])
            g[-1] = (g[-1][0], x[1], y0, y1, m[y0:y1, g[-1][0]:x[1]])
        else:
            g.append(x)
    return g, [int(b[0] - a[1]) for a, b in zip(g, g[1:])]


def names(img: np.ndarray, match_id: str) -> bool:
    """whether the line names this match: "Qualification 20 of 50", "Upper Bracket - Round 1 - Match 2", "Final 1", "Einstein Final 1",
    "Final Tiebreaker", in Turkey "Sıralama 20 / 50", "Alt Kademe - 2. Tur - Maç 5". A space is 11 to
    17 px, two ones stand up to 12 apart: so the glyphs are counted, not cut into words."""
    m = re.fullmatch(r"\d{4}[a-z0-9]+_(qm|sf|f)(\d+)(?:m(\d+))?", match_id)
    g, gap = head_glyphs(img)
    if not m or len(g) < 5:
        return False
    level, k = m[1], len(m[2])

    def says(glyphs: list, text: str) -> bool:
        s, worst = _digits(glyphs, img.shape[0], "head")
        return s == text and worst <= REJECT

    wide = [i + 1 for i, w in enumerate(gap) if w >= 13]                       # where a word begins, for certain
    if level == "qm":
        a = wide[0] if wide else len(g)
        rest, w = g[a:], gap[a:]
        for n in (2, 1):                                                       # "20 of 50", in Turkey "20 / 50"
            if k + n + 2 <= len(rest) <= k + n + 3 and says(rest[:k], m[2]) and min(w[k - 1], w[k + n - 1]) >= 11:
                s, worst = _digits(rest[k + n:], img.shape[0], "head")         # of how many
                if worst <= REJECT and int(s) >= int(m[2]):
                    return True
        return False
    if level == "sf":
        # a 4 stands 12 px from the word before it ("Maç 4"), as two ones do: then that glyph must be no digit
        apart = gap[-k] >= 13 or gap[-k] >= 11 and _digits(g[-k - 1:-k], img.shape[0], "head")[1] > REJECT
        return len(wide) >= 5 and apart and says(g[-k:], m[2])
    if len(wide) not in (1, 2):                                                # "Einstein Final 1"
        return False
    return says(g[wide[-1]:], m[3]) if m[3] in ("1", "2") else len(g) - wide[-1] > 5


def read(frame: np.ndarray, match_id: str) -> dict | None:
    """{"red": {auto_fuel, auto_tower, teleop_fuel, teleop_tower, penalty, score}, "blue": ..., "named": bool} of a results screen whose numbers add up"""
    s = sides(frame)
    if s is None:
        return None
    out: dict = {}
    carded = 0
    for al, place, (x0, x1) in zip(s, ("left", "right"), SIDES):
        c0, c1 = CELL[place]
        v = {k: number(frame[y0:y1, c0:c1], "d", "cell") for k, (y0, y1) in ROWS.items()}
        v["score"] = number(frame[SCORE[0]:SCORE[1], x0 + 20:x1 - 20], "w", "score")
        if None in v.values():
            return None
        if sum(v[k] for k in ROWS) != v["score"]:
            carded += 1
            if v["score"] or carded > 1:
                return None
        out[al] = v
    y0, y1, x0, x1 = HEAD
    out["named"] = names(frame[y0:y1, x0:x1], match_id)
    return out


def agrees(screen: dict | None, bar: dict[str, tuple[int, int]]) -> str:
    """"" when the screen is this match's and fits the bar, else why not. bar: {alliance: (auto fuel, last value)}"""
    if not screen or not screen.get("red"):
        return (screen or {}).get("why") or "no results screen in the video"
    if not screen["named"]:
        return "the results screen does not name this match"
    for al, (auto, last) in bar.items():
        s = screen[al]
        if abs(s["auto_fuel"] - auto) > AUTO_SLACK:
            return f"{al}: auto fuel {s['auto_fuel']} on the results screen, {auto} on the score bar"
        if s["auto_fuel"] + s["teleop_fuel"] < last:
            return f"{al}: {s['auto_fuel'] + s['teleop_fuel']} fuel on the results screen, {last} on the score bar"
    return ""


def load(folder: Path) -> dict | None:
    p = Path(folder) / FILE
    return json.loads(p.read_text()) if enabled() and p.exists() else None


def fell_back(fuel: np.ndarray, end: int, fps: float) -> int | None:
    """Index from which a counter that had counted further showed less and never came back (2026oncmp1_qm1: 0 to the end, with 68 before), else
    None. fuel: the display per frame, nan = not read. A misread digit comes back, and a correction of up to FALL is no loss."""
    k = np.flatnonzero(~np.isnan(fuel))
    if not len(k):
        return None
    top = np.maximum.accumulate(fuel[k])
    if top[-1] - fuel[k[-1]] <= FALL:
        return None
    a = int(k[np.flatnonzero(top - fuel[k] <= FALL)[-1] + 1])
    return a if end - a >= FALL_S * fps else None


def bar_lost(timer: np.ndarray, fuel: np.ndarray, end: int, fps: float) -> int:
    """Index of the first frame from which the bar no longer told the fuel: the end of the match, or earlier when its clock stood still to
    the end, the number could not be read any more or it fell back for good. timer, fuel: the display per frame, nan = not read"""
    k = np.flatnonzero(~np.isnan(timer[:end]))
    a = end
    if len(k) and timer[k[-1]] > 2:                       # a second or two are the clock's rounding
        a = int(k[np.flatnonzero(np.diff(timer[k]) != 0)[-1] + 1] + fps) if (np.diff(timer[k]) != 0).any() else end
    k = np.flatnonzero(~np.isnan(fuel[:end]))
    fell = fell_back(fuel, end, fps)
    return max(0, min(a, end, int(k[-1]) + 1 if len(k) else end, end if fell is None else fell))


def tail(total: int, inc: np.ndarray, due: np.ndarray, lost: int, end: int, fps: float, slack: int = 0) -> tuple[np.ndarray, int, str]:
    """(increments with the fuel the bar did not show any more, how much, why not). total: the screen's; due: standstill.expected() of the attempts
    before the buzzer; lost: bar_lost(); end: index of the match's end. It is put where those attempts should have counted, up to COUNT_S after
    the end, so that the split sees it like any other fuel. slack: frames after the end that still belong to the bar's own count (the delay is
    fitted on them)."""
    n = int(total - inc.sum())
    if n <= 0:
        return inc, 0, ""
    if n > MOST and lost >= end - fps:
        return inc, 0, f"{n} fuel more on the results screen than on the score bar: more than can be on its way at the buzzer"
    from .standstill import spread

    b = min(len(inc), end + int(COUNT_S * fps))
    a = min(lost if lost < end else end + slack + 1, b - 1)
    out = inc.copy()
    out[a:b] += spread(n, due[a:b])
    return out, n, ""


def find(frames, match_id: str, sides=sides, read=read) -> dict:
    """The first screen of this match read the same twice; one that names another match (a recording can show the one before or after) only when no other comes.
    frames: (index, picture as broadcast); sides, read: of another maker's screen (chezy_bar.py)"""
    before, seen, other = None, 0, None
    for i, f in frames:
        if sides(f) is None:
            continue
        seen += 1
        r = read(f, match_id)
        if r is not None and r == before:
            if r["named"]:
                return {**r, "frame": int(i)}
            other = other or {**r, "frame": int(i)}
        before = r if r is not None else before
    return other or {"why": "the results screen could not be read" if seen else "no results screen in the video"}


def run(match_id: str, match_end: int | None = None) -> dict:
    """Look through the end of the match's video and write FILE."""
    from ... import config as cfg
    from ...layout import match_spec
    from ...video import _iter_raw

    od = cfg.out_dir(match_id)
    if match_end is None:
        match_end = json.loads((od / "overlay_summary.json").read_text())["events"].get("match_end")
    if match_end is None:
        out = {"why": "the end of the match was not found"}
    else:
        own = {}
        if match_spec(match_id).bar == "chezy":
            from . import chezy_bar

            own = {"sides": chezy_bar.sides, "read": chezy_bar.read_screen}
        out = find(_iter_raw(match_id, max(1, round(STEP_S * cfg.FPS)), int(match_end + FROM_S * cfg.FPS), None, as_broadcast=True), match_id, **own)
    (od / FILE).write_text(json.dumps(out))
    return out


# ---------------------------------------------------------------------------- templates
def build(pictures: dict[str, tuple[np.ndarray, dict]]) -> list[str]:
    """TEMPLATE_PATH from screens read by eye. pictures: {name: (1920x1080 picture, {"head": {}, "left": [score, 5 rows], "right": [...]})}; head: {first glyph, from the end: digits}.
    Returns what could not be used."""
    data: dict[str, tuple[list, list]] = {k: ([], []) for k in ("cell", "score", "head")}
    skipped = []

    def add(kind: str, glyphs: list, height: int, text: str, where: str) -> None:
        if len(glyphs) != len(text):
            skipped.append(f"{where}: {text!r} has {len(glyphs)} glyphs")
            return
        data[kind][0].extend(glyph_feature(g, height) for g in glyphs)
        data[kind][1].extend(text)

    for name, (f, lab) in pictures.items():
        for place, (x0, x1) in zip(("left", "right"), SIDES):
            m = text_mask(f[SCORE[0]:SCORE[1], x0 + 20:x1 - 20], "w")
            add("score", [g for g in segment(m) if g[3] - g[2] > 0.4 * m.shape[0]], m.shape[0], str(lab[place][0]), f"{name} {place} score")
            for (row, (y0, y1)), v in zip(ROWS.items(), lab[place][1:]):
                m = text_mask(f[y0:y1, CELL[place][0]:CELL[place][1]], "d")
                add("cell", [g for g in segment(m) if g[3] - g[2] > 0.4 * m.shape[0]], m.shape[0], str(v), f"{name} {place} {row}")
        y0, y1, x0, x1 = HEAD
        glyphs = head_glyphs(f[y0:y1, x0:x1])[0]
        for k, text in lab["head"].items():                                    # counted from the end
            add("head", glyphs[int(k):][:len(text)], y1 - y0, text, f"{name} head")
    np.savez_compressed(TEMPLATE_PATH, **{f"{k}_X": np.stack(X).astype(np.float32) for k, (X, _) in data.items()}, **{f"{k}_y": np.array(y) for k, (_, y) in data.items()})
    return skipped


def main() -> int:
    """python -m frc_vision_scout.results_screen <match> ...: read (again) the results screen from the match's video"""
    import sys

    from ... import config as cfg

    for m in sys.argv[1:]:
        cfg.use_match(m)
        r = run(m)
        print(m, r.get("why") or r, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
