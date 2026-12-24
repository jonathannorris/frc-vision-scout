"""The results screen after a match: the fuel that counts, read from the video.

The score bar stops at 0:00, but fuel on its way still counts: at Houston up to 47 per alliance, about 9 on average over 23 events. From 12 to 25 s after the
buzzer the broadcast shows the match's results with AUTO FUEL and TELEOP FUEL per alliance. Their sum is the count with that tail (experiment 108).

A screen is taken only when all of this holds (read(), agrees()):
  * the white and grey rows and the red and blue head are where the screen has them, not half faded;
  * for both alliances the five numbers add up to the big score;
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

from .overlay import feature_distance, glyph_feature, segment, text_mask

FILE = "results_screen.json"
TEMPLATE_PATH = Path(__file__).with_name("results_templates.npz")
FROM_S, STEP_S = 8.0, 0.2             # seconds after the end from which it is looked for, and how often
REJECT = 0.24                         # a digit further from every template is not read
AUTO_SLACK = 5                        # fuel by which the screen's auto may differ from the bar's
COUNT_S = 3.0                         # seconds after the end in which fuel on its way still counts
MOST = 60                             # more than this cannot be on its way at the buzzer (47 the most seen): something else is wrong
SIDES = ((600, 960), (960, 1320))     # the two halves (px of a 1920x1080 picture)
CELL = {"left": (606, 746), "right": (1174, 1316)}
ROWS = {"auto_fuel": (371, 421), "auto_tower": (425, 475), "teleop_fuel": (533, 583), "teleop_tower": (587, 637), "penalty": (641, 691)}
SCORE = (186, 308)
HEAD = (16, 66, 600, 1610)            # y0, y1, x0, x1 of the line that names the match
WHITE, GREY = ((395, 408), (447, 460), (556, 569), (609, 622)), ((338, 349), (500, 511), (660, 671))
CLEAR = ((760, 860), (1060, 1160))    # columns without text in the rows
_templates: dict = {}


def enabled() -> bool:
    return os.environ.get("FRC_RESULTS_SCREEN", "1").strip().lower() not in ("0", "off", "no", "false")


def sides(frame: np.ndarray) -> tuple[str, str] | None:
    """(alliance on the left, on the right) when the frame is a results screen that is fully shown, else None"""
    if frame.shape[:2] != (1080, 1920):
        return None
    f = frame.astype(np.int16)
    for x0, x1 in CLEAR:
        for y0, y1 in WHITE:
            q = f[y0:y1, x0:x1].reshape(-1, 3)
            if q.min(1).mean() < 236 or q.std(0).max() > 9:
                return None
        for y0, y1 in GREY:
            q = f[y0:y1, x0:x1].reshape(-1, 3).mean(0)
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


def head_words(img: np.ndarray) -> list[list]:
    """the glyphs of the line that names the match, word by word. The championship's line has sponsors on the left, up to a white rule."""
    m = text_mask(img, "w")
    rule = np.flatnonzero((m > 0.5).mean(0) > 0.97)
    m = m[:, rule[-1] + 3:] if len(rule) and rule[-1] < 0.6 * m.shape[1] else m
    words: list[list] = []
    for g in segment(m, min_mass=3.0):
        if words and g[0] - words[-1][-1][1] < 12:
            words[-1].append(g)
        else:
            words.append([g])
    return words


def head_numbers(img: np.ndarray) -> list[int]:
    """the numbers among those words: 'Qualification 20 of 50' [20, 50], 'Upper Bracket - Round 1 - Match 2' [1, 2], 'Final 1' [1]"""
    out = []
    for w in head_words(img):
        if len(w) <= 3 and all(g[3] - g[2] > 0.3 * img.shape[0] for g in w):
            s, worst = _digits(w, img.shape[0], "head")
            if worst <= REJECT:
                out.append(int(s))
    return out


def names(numbers: list[int], words: int, match_id: str) -> bool:
    """whether the line names this match"""
    m = re.fullmatch(r"\d{4}[a-z0-9]+_(qm|sf|f)(\d+)(?:m(\d+))?", match_id)
    if not m:
        return False
    level, n, k = m[1], int(m[2]), int(m[3] or 0)
    if level == "qm":                   # Qualification 20 of 50
        return words == 4 and len(numbers) == 2 and numbers[0] == n and numbers[1] >= n
    if level == "sf":                   # Upper Bracket - Round 1 - Match 2
        return words >= 6 and len(numbers) >= 1 and numbers[-1] == n
    return words == 2 and (numbers == [k] if k <= 2 else numbers == [])      # Final 1, Final Tiebreaker


def read(frame: np.ndarray, match_id: str) -> dict | None:
    """{"red": {auto_fuel, auto_tower, teleop_fuel, teleop_tower, penalty, score}, "blue": ..., "named": bool} of a results screen whose numbers add up"""
    s = sides(frame)
    if s is None:
        return None
    out: dict = {}
    for al, place, (x0, x1) in zip(s, ("left", "right"), SIDES):
        c0, c1 = CELL[place]
        v = {k: number(frame[y0:y1, c0:c1], "d", "cell") for k, (y0, y1) in ROWS.items()}
        v["score"] = number(frame[SCORE[0]:SCORE[1], x0 + 20:x1 - 20], "w", "score")
        if None in v.values() or sum(v[k] for k in ROWS) != v["score"]:
            return None
        out[al] = v
    y0, y1, x0, x1 = HEAD
    head = frame[y0:y1, x0:x1]
    out["named"] = names(head_numbers(head), len(head_words(head)), match_id)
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


def bar_lost(timer: np.ndarray, fuel: np.ndarray, end: int, fps: float) -> int:
    """Index of the first frame from which the bar no longer told the fuel: the end of the match, or earlier when its clock stood still to
    the end or the number could not be read any more. timer, fuel: the display per frame, nan = not read"""
    k = np.flatnonzero(~np.isnan(timer[:end]))
    a = end
    if len(k) and timer[k[-1]] > 2:                       # a second or two are the clock's rounding
        a = int(k[np.flatnonzero(np.diff(timer[k]) != 0)[-1] + 1] + fps) if (np.diff(timer[k]) != 0).any() else end
    k = np.flatnonzero(~np.isnan(fuel[:end]))
    return max(0, min(a, end, int(k[-1]) + 1 if len(k) else end))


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


def find(frames, match_id: str) -> dict:
    """The first screen read the same twice. frames: (index, picture as broadcast)"""
    before, seen = None, 0
    for i, f in frames:
        if sides(f) is None:
            continue
        seen += 1
        r = read(f, match_id)
        if r is not None and r == before:
            return {**r, "frame": int(i)}
        before = r if r is not None else before
    return {"why": "the results screen could not be read" if seen else "no results screen in the video"}


def run(match_id: str, match_end: int | None = None) -> dict:
    """Look through the end of the match's video and write FILE."""
    from . import config as cfg
    from .video import _iter_raw

    od = cfg.out_dir(match_id)
    if match_end is None:
        match_end = json.loads((od / "overlay_summary.json").read_text())["events"].get("match_end")
    if match_end is None:
        out = {"why": "the end of the match was not found"}
    else:
        out = find(_iter_raw(match_id, max(1, round(STEP_S * cfg.FPS)), int(match_end + FROM_S * cfg.FPS), None, as_broadcast=True), match_id)
    (od / FILE).write_text(json.dumps(out))
    return out


# ---------------------------------------------------------------------------- templates
def build(pictures: dict[str, tuple[np.ndarray, dict]]) -> list[str]:
    """TEMPLATE_PATH from screens read by eye. pictures: {name: (1920x1080 picture, {"head": [numbers as text], "left": [score, 5 rows], "right": [...]})}.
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
        words = head_words(f[y0:y1, x0:x1])
        for k, text in lab["head"].items():
            add("head", words[int(k)] if int(k) < len(words) else [], y1 - y0, text, f"{name} head")
    np.savez_compressed(TEMPLATE_PATH, **{f"{k}_X": np.stack(X).astype(np.float32) for k, (X, _) in data.items()}, **{f"{k}_y": np.array(y) for k, (_, y) in data.items()})
    return skipped


def main() -> int:
    """python -m frc_vision_scout.results_screen <match> ...: read (again) the results screen from the match's video"""
    import sys

    for m in sys.argv[1:]:
        r = run(m)
        print(m, r.get("why") or r, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
