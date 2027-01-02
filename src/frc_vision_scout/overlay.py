"""Scoreboard overlay reader for the FRC 2026 "Full Field" broadcast layout.

Reads, for every frame of a match video, the values drawn in the score bar at the bottom
of the frame: match timer, alliance scores, per-alliance fuel counters (``N / target``),
the teleop "shift" indicator (``k / 6`` plus a ``:SS`` countdown), the yellow arrow boxes
next to each fuel counter, and (sparsely) the six team numbers.

Method (deterministic, no OCR library):
  * fixed pixel rectangles per element (measured on qm31, 1920x1080);
  * a text mask per rectangle (white-on-colour or dark-on-white);
  * glyph segmentation by column projection of the mask;
  * each glyph is normalised to 14x22 and classified by nearest neighbour against
    templates cut from this video's own frames (see ``overlay_templates.py``);
  * a glyph whose best distance is above a threshold makes the whole field unreadable (NaN).
Then a temporal cleaning pass removes isolated misreads (``*_raw`` columns keep the raw
per-frame values) and phases are derived from the timer.

Run:  uv run python -m frc_vision_scout.overlay --match qm31
API:  load_overlay(match_id) -> DataFrame,  load_summary(match_id) -> dict
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from .config import DEFAULT_MATCH_ID, out_dir
from . import bar_video
from . import config as cfg
from . import interlace
from . import timing as TM
from .seasons import game
from .video import iter_frames

# ----------------------------------------------------------------------------- geometry
# (x0, y0, x1, y1), x1/y1 exclusive. mode "w" = light text on coloured box, "d" = dark text on light box.
REGIONS: dict[str, tuple[tuple[int, int, int, int], str, str]] = {
    # name: (rect, mode, template kind)
    "red_fuel": ((84, 972, 226, 1010), "w", "fuel"),
    "blue_fuel": ((1740, 972, 1878, 1010), "w", "fuel"),
    "red_score": ((781, 962, 897, 1024), "w", "score"),
    "blue_score": ((1023, 962, 1138, 1024), "w", "score"),
    "timer": ((906, 976, 1017, 1018), "d", "timer"),
    "shift": ((906, 1035, 1017, 1063), "d", "shift"),
}
TEAM_SLOTS = {
    "red": [(490, 978, 562, 1016), (604, 978, 664, 1016), (718, 978, 776, 1016)],
    "blue": [(1182, 978, 1256, 1016), (1294, 978, 1362, 1016), (1408, 978, 1466, 1016)],
}
ARROW_BOXES = {"red": (304, 966, 346, 1012), "blue": (1574, 966, 1616, 1012)}
# solid-colour patches used to decide whether the score bar is on screen
BAR_PATCHES = {
    "timer_bg": ((906, 962, 1016, 975), "white"),
    "red_bg": ((781, 962, 897, 975), "red"),
    "blue_bg": ((1023, 962, 1138, 975), "blue"),
}

GLYPH_W, GLYPH_H = 20, 30
TEMPLATE_PATH = Path(__file__).with_name("overlay_templates.npz")
REJECT_DIST = 0.30  # max allowed nearest-template distance for a glyph (tuned on qm31)
COLON_DIST = 0.45   # the same for the ":" of the shift's countdown alone (GlyphClassifier.read_shift): 0.36-0.38 at two of nine events with the large top bar

# Speed settings (outputs byte-identical either way; see docs/pipeline.md "Faster overlay").
#   FRC_OVERLAY_FAST unset / empty  the default: reuse the previous read of a byte-identical crop (GlyphClassifier.read)
#   FRC_OVERLAY_FAST=0 (or off)     the original code: every crop read afresh (for checks)
#   FRC_OVERLAY_THREADS=N           OpenCV threads while run() reads the video (unset = CV_THREADS; 0 = leave
#                                   OpenCV's own count). The previous count is restored when run() returns.
CV_THREADS = 1   # one thread: with three matches in flight 29 matches took 187 s instead of 227 s (experiment 26)


def fast_enabled() -> bool:
    """True unless FRC_OVERLAY_FAST is 0 / no / off / false (read at call time; unset or empty = on)."""
    return os.environ.get("FRC_OVERLAY_FAST", "").strip().lower() not in ("0", "no", "off", "false")


def cv_threads() -> int:
    v = os.environ.get("FRC_OVERLAY_THREADS", "").strip()
    return int(v) if v else CV_THREADS


def speed_label() -> str:
    """For logs: which overlay speed settings this process uses."""
    n = cv_threads()
    return (f"{'on' if fast_enabled() else 'off'} (FRC_OVERLAY_FAST={os.environ.get('FRC_OVERLAY_FAST', '')!r}), "
            f"OpenCV threads {n if n > 0 else 'default'}")

COLUMNS = [
    "frame", "t", "timer_s", "red_score", "blue_score", "red_fuel", "red_fuel_target",
    "blue_fuel", "blue_fuel_target", "shift_num", "shift_total", "shift_timer_s",
    "red_arrow", "blue_arrow", "phase",
]
VALUE_COLS = [
    "timer_s", "red_score", "blue_score", "red_fuel", "red_fuel_target", "blue_fuel",
    "blue_fuel_target", "shift_num", "shift_total", "shift_timer_s",
]


# ----------------------------------------------------------------------------- glyphs
def text_mask(img: np.ndarray, mode: str) -> np.ndarray:
    """Soft text mask in [0,1]."""
    img = img.astype(np.float32)
    if mode == "w":
        v = img.min(axis=2)  # white text: all channels high; red/blue box: some channel low
        m = np.clip((v - 90.0) / 130.0, 0, 1)
    else:
        v = img.max(axis=2)  # dark text: all channels low
        m = np.clip((170.0 - v) / 110.0, 0, 1)
    return m


def segment(mask: np.ndarray, min_mass: float = 6.0) -> list[np.ndarray]:
    """Split a soft mask into glyph crops (left to right) using column projection."""
    hard = (mask > 0.5).astype(np.uint8)
    # drop specks
    n, lab, stats, _ = cv2.connectedComponentsWithStats(hard, connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= 4
    hard = keep[lab].astype(np.uint8)
    cols = hard.sum(axis=0) > 0
    glyphs = []
    x = 0
    W = len(cols)
    while x < W:
        if not cols[x]:
            x += 1
            continue
        x0 = x
        while x < W and cols[x]:
            x += 1
        for a, b in _split_touching(mask, hard, x0, x):
            sub = hard[:, a:b]
            rows = np.nonzero(sub.sum(axis=1))[0]
            if len(rows) == 0:
                continue
            g = mask[rows[0]:rows[-1] + 1, a:b]
            if g.sum() >= min_mass:
                glyphs.append((a, b, rows[0], rows[-1] + 1, g))
    return glyphs


def _split_touching(mask: np.ndarray, hard: np.ndarray, a: int, b: int) -> list[tuple[int, int]]:
    """Digits that touch (e.g. "44" in the small fuel font) form one wide run. Every digit is
    narrower than ~0.7x its height, so a run wider than its height is split at the weakest
    column of the soft mask in its middle part, recursively."""
    rows = np.nonzero(hard[:, a:b].sum(axis=1))[0]
    if len(rows) == 0:
        return [(a, b)]
    h = rows[-1] - rows[0] + 1
    w = b - a
    if w <= 1.0 * h or w < 6:
        return [(a, b)]
    prof = mask[:, a:b].sum(axis=0)
    lo, hi = int(w * 0.3), int(w * 0.7) + 1
    cut = a + lo + int(np.argmin(prof[lo:hi]))
    return _split_touching(mask, hard, a, cut) + _split_touching(mask, hard, cut, b)


def glyph_feature(g: tuple, region_h: int) -> np.ndarray:
    x0, x1, y0, y1, m = g
    h, w = m.shape
    img = cv2.resize(m.astype(np.float32), (GLYPH_W, GLYPH_H), interpolation=cv2.INTER_AREA)
    # shape descriptors: aspect, relative height, vertical centre (":" and "/" differ from digits)
    extra = np.array([w / h, h / region_h, (y0 + y1) / 2 / region_h], np.float32)
    return np.concatenate([img.ravel(), extra])


def feature_distance(feats: np.ndarray, tmpl: np.ndarray) -> np.ndarray:
    n = GLYPH_W * GLYPH_H
    d_img = np.abs(feats[:, None, :n] - tmpl[None, :, :n]).mean(axis=2)
    d_ext = np.abs(feats[:, None, n:] - tmpl[None, :, n:]).sum(axis=2)
    return d_img + 0.5 * d_ext


class GlyphClassifier:
    def __init__(self, path: Path = TEMPLATE_PATH):
        self.kinds: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        own = Path(game.__file__).with_name("overlay_templates.npz")      # a season whose bar has other letters: its kinds replace these
        for z in (np.load(p, allow_pickle=False) for p in (path, own) if p == path or p.exists()):
            for k in z.files:
                if k.endswith("_X"):
                    kind = k[:-2]
                    self.kinds[kind] = (z[k], z[kind + "_y"])
        self.memo_on = fast_enabled()
        self.memo: dict = {}
        self.bar = None                 # native.BarReader, made at the first frame

    def quick(self, frame: np.ndarray):
        """native.read_bar's answer for a whole frame (experiment 106); None without the kernel or with FRC_OVERLAY_FAST=0."""
        from . import native

        if not self.memo_on or not native.enabled():
            return None
        if self.bar is None:
            self.bar = native.use("BarReader", self) or False
        return native.use("read_bar", self.bar, frame) if self.bar else None

    def read(self, img: np.ndarray, mode: str, kind: str) -> tuple[str | None, float]:
        """Return (string, worst glyph distance); string None if nothing or unreadable.

        By default a crop that is byte-identical to the previous crop read with the same mode, kind and shape
        returns the previous result (the read is a pure function of the pixels; static score-bar areas repeat
        exactly in many H.264 frames). FRC_OVERLAY_FAST=0 reads every crop afresh (the original code)."""
        if not self.memo_on:
            return self._read(img, mode, kind)
        key = (mode, kind, img.shape)
        b = img.tobytes()
        hit = self.memo.get(key)
        if hit is not None and hit[0] == b:
            return hit[1]
        r = self._read(img, mode, kind)
        self.memo[key] = (b, r)
        return r

    def _read(self, img: np.ndarray, mode: str, kind: str) -> tuple[str | None, float]:
        mask = text_mask(img, mode)
        glyphs = segment(mask)
        if not glyphs:
            return None, 0.0
        feats = np.stack([glyph_feature(g, mask.shape[0]) for g in glyphs])
        X, y = self.kinds[kind]
        d = feature_distance(feats, X)
        best = d.argmin(axis=1)
        dist = d[np.arange(len(best)), best]
        s = "".join(str(y[b]) for b in best)
        worst = float(dist.max())
        if worst > REJECT_DIST:
            return None, worst
        return s, worst

    def read_shift(self, img: np.ndarray, mode: str) -> str | None:
        """A shift text ("k/6:SS") that read() refused because of its ":" alone: two dots a few pixels high, which a bar drawn a fraction
        of a pixel lower squares off. Every digit and the "/" still have to be within REJECT_DIST, and k/n plus two digits say all without it."""
        mask = text_mask(img, mode)
        glyphs = segment(mask)
        if len(glyphs) != 6:
            return None
        X, y = self.kinds["shift"]
        d = feature_distance(np.stack([glyph_feature(g, mask.shape[0]) for g in glyphs]), X)
        best, dist = d.argmin(axis=1), d.min(axis=1)
        s = "".join(str(y[b]) for b in best)
        return s if s[3] == ":" and dist[3] <= COLON_DIST and np.delete(dist, 3).max() <= REJECT_DIST else None


# ----------------------------------------------------------------------------- per-frame reading
def _patch_fraction(frame: np.ndarray, rect, colour: str) -> float:
    x0, y0, x1, y1 = rect
    p = frame[y0:y1, x0:x1].astype(np.int16)
    B, G, R = p[..., 0], p[..., 1], p[..., 2]
    if colour == "white":
        m = (B > 200) & (G > 200) & (R > 200)
    elif colour == "red":
        m = (R > 170) & (G < 110) & (B < 110)
    else:
        m = (B > 140) & (R < 80)
    return float(m.mean())


def bar_visible(frame: np.ndarray) -> bool:
    return all(_patch_fraction(frame, r, c) > 0.6 for r, c in BAR_PATCHES.values())


_ARROW_REF: dict[str, np.ndarray] = {}


def _yellow(p: np.ndarray) -> np.ndarray:
    p = p.astype(np.int16)
    B, G, R = p[..., 0], p[..., 1], p[..., 2]
    return (R > 190) & (G > 170) & (B < 110) & (R - B > 120)


def arrow_score(frame: np.ndarray, side: str) -> float:
    """Fraction of the box's border ring that is saturated yellow (box present -> ~1)."""
    x0, y0, x1, y1 = ARROW_BOXES[side]
    y = _yellow(frame[y0:y1, x0:x1])
    ring = np.ones_like(y)
    ring[5:-5, 5:-5] = False
    ring[:1, :] = ring[-1:, :] = False
    ring[:, :1] = ring[:, -1:] = False
    inner = y[8:-8, 8:-8]
    # yellow ring AND a non-yellow (black arrow) region inside
    return float(y[ring].mean()) if (1 - inner.mean()) > 0.15 else 0.0


def _num(s):
    return float(s) if s is not None else np.nan


def parse(kind: str, s: str | None):
    if s is None:
        return None
    if kind == "score":
        return (int(s),) if re.fullmatch(r"\d{1,3}", s) else None
    if kind == "timer":
        m = re.fullmatch(r"(\d):([0-5]\d)", s)
        return (int(m[1]) * 60 + int(m[2]),) if m else None
    if kind == "fuel":
        m = re.fullmatch(r"(\d{1,3})/(\d{1,3})", s)
        if m:
            return (int(m[1]), int(m[2]))
        # playoff bars (division names in the team boxes) show the counter alone, without "/ target"
        m = re.fullmatch(r"\d{1,3}", s)
        return (int(s), np.nan) if m else None
    if kind == "shift":
        # the ":" of the countdown is two small dots that a soft/blurred encode can lose; "k/n" + 2 digits is
        # unambiguous without it
        m = re.fullmatch(r"(\d)/(\d):?(\d\d)", s)
        return (int(m[1]), int(m[2]), int(m[3])) if m else None
    if kind == "team":
        return (int(s),) if re.fullmatch(r"\d{1,5}", s) else None
    return None


def read_frame_values(frame: np.ndarray, clf: GlyphClassifier) -> dict:
    row: dict = {k: np.nan for k in VALUE_COLS}
    quick = clf.quick(frame)
    if quick:
        row["bar"], (row["red_arrow_score"], row["blue_arrow_score"]), said = quick
    else:
        row["bar"], said = bar_visible(frame), {}
        row["red_arrow_score"] = arrow_score(frame, "red")
        row["blue_arrow_score"] = arrow_score(frame, "blue")
    row["read_ok"] = {}
    if not row["bar"]:
        return row
    for name, (rect, mode, kind) in REGIONS.items():
        x0, y0, x1, y1 = rect
        s = said.get(name, ...)
        if s is ...:                    # no kernel, or it was too close to call
            s, _ = clf.read(frame[y0:y1, x0:x1], mode, kind)
        if s is None and name == "shift":
            s = clf.read_shift(frame[y0:y1, x0:x1], mode)
        v = parse(kind, s)
        if name == "timer" and v:
            row["timer_s"] = v[0]
        elif name.endswith("_score") and v:
            row[name] = v[0]
        elif name.endswith("_fuel") and v:
            row[name], row[name + "_target"] = v
        elif name == "shift" and v:
            row["shift_num"], row["shift_total"], row["shift_timer_s"] = v
    return row


def reader(match_id: str) -> GlyphClassifier:
    """The bar's reader: a bar of another maker has one of its own (seasons/y2026/chezy_bar.py)."""
    from .layout import match_spec

    if match_spec(match_id).bar == "chezy":
        from .seasons.y2026.chezy_bar import Reader

        return Reader()
    return GlyphClassifier()


def read_teams(frame: np.ndarray, clf: GlyphClassifier) -> dict:
    if own := getattr(clf, "teams", None):
        return own(frame)
    out = {}
    for side, slots in TEAM_SLOTS.items():
        nums = []
        for x0, y0, x1, y1 in slots:
            s, _ = clf.read(frame[y0:y1, x0:x1], "w", "team")
            v = parse("team", s)
            nums.append(v[0] if v else None)
        out[side] = nums
    return out


# ----------------------------------------------------------------------------- cleaning
def _mode_filter(v: np.ndarray, half: int = 3, min_votes: int | None = None) -> np.ndarray:
    """Replace each value by the window majority when a clear majority exists.

    Fixes isolated misreads and fills short NaN gaps; leaves the value alone where the
    window has no majority (e.g. right at a genuine change)."""
    n = len(v)
    win = 2 * half + 1
    min_votes = min_votes or half + 2
    out = v.copy()
    for i in range(n):
        lo, hi = max(0, i - half), min(n, i + half + 1)
        w = v[lo:hi]
        w = w[~np.isnan(w)]
        if len(w) == 0:
            continue
        vals, cnt = np.unique(w, return_counts=True)
        j = cnt.argmax()
        if cnt[j] >= min(min_votes, (hi - lo) // 2 + 1) and (np.isnan(v[i]) or cnt[j] > (w == v[i]).sum()):
            # only fill a NaN when neighbours on both sides agree
            if np.isnan(v[i]):
                left = v[lo:i][~np.isnan(v[lo:i])]
                right = v[i + 1:hi][~np.isnan(v[i + 1:hi])]
                if not (len(left) and len(right) and vals[j] in left and vals[j] in right):
                    continue
            out[i] = vals[j]
    return out


def _monotone_fix(v: np.ndarray, decreasing: bool = False, half: int = 6) -> np.ndarray:
    """For counters that should not go down: a value that breaks monotonicity relative to
    the robust neighbourhood (median of the previous and next `half` readings) and is
    contradicted on both sides is replaced by NaN-free interpolation of its neighbours."""
    out = v.copy()
    n = len(v)
    sgn = -1 if decreasing else 1
    for i in range(n):
        if np.isnan(v[i]):
            continue
        prev = v[max(0, i - half):i]
        nxt = v[i + 1:i + 1 + half]
        prev, nxt = prev[~np.isnan(prev)], nxt[~np.isnan(nxt)]
        if len(prev) < 2 or len(nxt) < 2:
            continue
        p, q = np.median(prev), np.median(nxt)
        if sgn * (q - p) >= 0 and not (min(p, q) <= v[i] <= max(p, q)):
            out[i] = np.nan  # outside the bracket formed by its neighbours: a misread
    return out


def _fill_gaps(v: np.ndarray, max_gap: int = 8) -> np.ndarray:
    """Fill a run of <= max_gap NaNs when the readings on both sides of it are equal
    (the value cannot have changed in between). Gaps across a change stay NaN."""
    out = v.copy()
    n = len(v)
    i = 0
    while i < n:
        if not np.isnan(out[i]):
            i += 1
            continue
        j = i
        while j < n and np.isnan(out[j]):
            j += 1
        if i > 0 and j < n and j - i <= max_gap and out[i - 1] == out[j]:
            out[i:j] = out[j]
        i = j
    return out


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Temporal cleaning. Raw values are kept in *_raw columns.

    counters (scores, fuel): drop readings outside the bracket of their neighbourhood
    medians (they should not decrease), majority filter, then fill short gaps whose two
    sides agree. timers: same with "should not increase". targets/shift number: majority
    filter + gap fill. Arrows: majority filter over 5 frames."""
    df = df.copy()
    for c in VALUE_COLS:
        df[c + "_raw"] = df[c]
    for c in ["red_score", "blue_score", "red_fuel", "blue_fuel"]:
        v = _monotone_fix(df[c].to_numpy(float))
        df[c] = _fill_gaps(_mode_filter(v))
    for c in ["red_fuel_target", "blue_fuel_target", "shift_num", "shift_total"]:
        df[c] = _fill_gaps(_mode_filter(df[c].to_numpy(float), half=4))
    for c in ["timer_s", "shift_timer_s"]:
        v = _monotone_fix(df[c].to_numpy(float), decreasing=True, half=4)
        df[c] = _fill_gaps(_mode_filter(v))
    for side in ["red", "blue"]:
        raw = (df[f"{side}_arrow_score"] > 0.8).astype(float).to_numpy()
        df[f"{side}_arrow_raw"] = raw.astype(bool)
        df[f"{side}_arrow"] = _mode_filter(raw, half=2).astype(bool)
    # nothing is readable without the bar
    nobar = ~df["bar"]
    df.loc[nobar, VALUE_COLS] = np.nan
    return df


# ----------------------------------------------------------------------------- phases
def _first_run(mask: np.ndarray, start: int = 0, min_len: int = 5) -> int | None:
    """Index of the first run of at least min_len consecutive True values at/after start."""
    run = 0
    for i in range(start, len(mask)):
        run = run + 1 if mask[i] else 0
        if run >= min_len:
            return i - min_len + 1
    return None


def _late_auto_start(t: np.ndarray, fr: np.ndarray, i_teleop: int) -> int | None:
    """For a video that begins after 0:19 of auto: index of the first auto timer change (value v shown for >= 5
    frames right after v + 1), before teleop's first 2:19. The match started (20 - v) s before that frame."""
    prev = None
    for i in range(i_teleop):
        v = t[i]
        if np.isnan(v):
            continue
        if prev is not None and v == prev - 1 and 0 <= v <= game.AUTO_S - 2 and i + 5 <= len(t) and np.all(t[i:i + 5] == v):
            return i
        prev = v
    return None


def _last_change(t: np.ndarray, start: int) -> int | None:
    """Index of the last timer decrement (value v right after v + 1) at/after start."""
    prev, last = None, None
    for i in range(start, len(t)):
        v = t[i]
        if np.isnan(v):
            continue
        if prev is not None and v == prev - 1 and v > 0:
            last = i
        prev = v
    return last


CLOCK_FIT_CHANGES = 10     # clock-only fallback: teleop countdown changes used for the teleop start
CLOCK_FIT_MAX_SPREAD = 2   # ... their estimates must agree within this many seconds, else no fallback


def _clock_changes(t: np.ndarray, start: int, stop: int, lo: float, hi: float, min_len: int = 5) -> list[int]:
    """Indices in [start, stop) where the timer steps down by exactly one second to a value v in [lo, hi] that is
    then shown for >= min_len frames (single-frame misreads do not count)."""
    out, prev = [], None
    for i in range(start, min(stop, len(t))):
        v = t[i]
        if np.isnan(v):
            continue
        if prev is not None and v == prev - 1 and lo <= v <= hi and i + min_len <= len(t) and np.all(t[i:i + min_len] == v):
            out.append(i)
        prev = v
    return out


def _clock_only_teleop(t: np.ndarray, fr: np.ndarray, i19: int, i_auto0: int) -> dict | None:
    """Fallback when the auto -> teleop transition graphic is never read (no 0:00 / static 2:20: the timer jumps
    from the auto countdown straight into the running teleop countdown, e.g. 2026onham qm2/qm32/qm47).
    Teleop value v first shown at frame f means (140 - v) s of teleop have passed (the same 1 s convention as the
    normal path, where 2:19 first appears 1 s after teleop starts), so teleop_start = f - (140 - v) s, taken as the
    median over the first CLOCK_FIT_CHANGES countdown changes, which must agree within CLOCK_FIT_MAX_SPREAD s.
    Auto ends v s after the last auto countdown change to v. Returns the events or None (no fallback)."""
    ch = _clock_changes(t, i_auto0, len(t), 1, game.TELEOP_S - 2)[:CLOCK_FIT_CHANGES]
    if len(ch) < 3:
        return None
    est = np.array([fr[j] - (game.TELEOP_S - t[j]) * cfg.FPS for j in ch])
    if est.max() - est.min() > CLOCK_FIT_MAX_SPREAD * cfg.FPS:
        return None
    out = {"teleop_start": int(round(float(np.median(est)))), "i_first": ch[0], "n": len(ch)}
    auto = _clock_changes(t, i19, i_auto0, 1, game.AUTO_S - 2, min_len=1)
    if auto:
        j = auto[-1]
        out["auto_end"] = min(int(fr[j] + t[j] * cfg.FPS), out["teleop_start"])
    return out


END_LATE_S = 1.0      # s: 0:00 may show at most this much after the moment the clock's last reading runs out
END_RUN_F = 9         # frames: a reading held for fewer is a misread (stalls.MIN_RUN_F)


def clock_runs_out(t: np.ndarray, fr: np.ndarray, start: int, i_end: int) -> tuple[int, int, int] | None:
    """The latest moment the match can have ended by its own clock: the last steady reading v before 0:00 came up at frame a, so v s later the
    clock is at zero, whatever the picture shows. (frame, v, a), or None without a steady reading. Only readings after the last rise of the clock
    count (a stall that goes back shows a value twice)."""
    v0 = a = None
    n, last = 0, None
    for i in range(start, i_end):
        v = t[i]
        if np.isnan(v) or v <= 0:
            continue
        if v == last:
            n += 1
        else:
            last, n, first = v, 1, i
        if n == END_RUN_F and v != v0:
            v0, a = v, first
    return None if v0 is None else (int(fr[a] + v0 * cfg.FPS), int(v0), int(fr[a]))


def _limit_end(ev: dict, t: np.ndarray, fr: np.ndarray, start: int, i_end: int) -> None:
    """match_end where the clock ran out, when 0:00 shows more than END_LATE_S later: a picture that froze in the last seconds stands until the
    recording jumps to a moment after the match (29 matches of 2026onwin: 3 to 6 s too long)."""
    z = clock_runs_out(t, fr, start, i_end)
    if z is not None and ev["match_end"] - z[0] > END_LATE_S * cfg.FPS:
        ev["match_end_note"] = (f"0:00 shows at frame {ev['match_end']}, {(ev['match_end'] - z[0]) / cfg.FPS:.1f} s after the clock's last reading (0:{z[1]:02d} from "
                                f"frame {z[2]}) ran out; match_end set there")
        ev["match_end"] = z[0]


def _limit_auto(ev: dict, t: np.ndarray, fr: np.ndarray, start: int, i_end: int) -> None:
    """auto_end where auto's clock ran out, when the bar was unreadable until teleop had begun (2026onham_qm37: 0:04, then 2:19; auto 5 s too long)."""
    if ev["auto_end"] > ev["teleop_start"]:
        z = clock_runs_out(t, fr, start, i_end)
        ev["auto_end"] = min(ev["teleop_start"], z[0] if z is not None else ev["auto_end"])


START_OFF_S = 0.2         # s: the start follows the whole countdown of auto only where that is earlier than the first change says by more than this
START_SPREAD_S = 0.5      # s: ... and only if its changes agree: from the 10th to the 90th percentile. A clock that ran unevenly, or a recording with pieces missing, says nothing
START_CHANGES = 6         # ... and so many were seen


def start_by_countdown(t: np.ndarray, fr: np.ndarray, teleop: int) -> int | None:
    """The start of the match as every change of the auto clock gives it: v seconds left first show at frame f, so the match began AUTO_S - v s before. Their median;
    None when too few changes were read or they do not agree. The first change alone is late where the bar was not readable before it (2026cc_qm34: 0:19 was
    partly over); where it says an earlier start than the countdown the clock ran slowly (_limit_start)."""
    i = np.flatnonzero((t[1:] == t[:-1] - 1) & (np.diff(fr) == 1) & (t[1:] >= 1) & (t[1:] < game.AUTO_S) & (fr[1:] < teleop)) + 1
    if len(i) < START_CHANGES:
        return None
    at = fr[i] - (game.AUTO_S - t[i]) * cfg.FPS
    if np.ptp(np.percentile(at, [10, 90])) > START_SPREAD_S * cfg.FPS:
        return None
    return int(round(float(np.median(at))))


def _limit_start(ev: dict, t: np.ndarray, fr: np.ndarray) -> None:
    """match_start where the whole countdown has it, when that is more than START_OFF_S before what the first change says. Never later: there the clock ran slowly in auto
    (2026miche_qm48), and the robots of 646 such matches set off where the first change has the start, 0.25 s before the countdown's."""
    if ev.get("match_start") is None or ev.get("teleop_start") is None:
        return
    at = start_by_countdown(t, fr, ev["teleop_start"])
    if at is not None and ev["match_start"] - at > START_OFF_S * cfg.FPS:
        ev["match_start_note"] = (f"the first change of the auto clock gives frame {ev['match_start']}, its whole countdown {at} "
                                  f"({(at - ev['match_start']) / cfg.FPS:+.2f} s); match_start set there" + (", before the video begins" if at < fr[0] else ""))
        ev["match_start"] = at


def derive_phases(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Timer semantics (observed; 0:20 and 2:20 are those of 2026, see game.AUTO_S and TELEOP_S): it shows 0:20 before the match, counts down 0:20->0:00 in
    auto, then shows 2:20 (static) until teleop counts down 2:20->0:00, then stays at 0:00.
    The display changes once per second; we take a period start as the first frame of the
    first decremented value minus one second (cfg.FPS frames)."""
    t = df["timer_s"].to_numpy(float)
    fr = df["frame"].to_numpy()
    n = len(df)
    ev: dict = {}
    # auto: first frame showing 0:19
    i19 = _first_run(t == game.AUTO_S - 1)
    i219_any = _first_run(t == game.TELEOP_S - 1)
    if i219_any is not None and (i19 is None or i19 > i219_any):
        # no 0:19 but teleop's, or not even that one (the bar was gone or stood still then): the video starts after 0:19 of auto (a recording that begins mid-auto)
        i19 = _late_auto_start(t, fr, i219_any)
        if i19 is not None:
            ev["match_start_note"] = "video starts during auto; match_start extrapolated from the first auto timer change"
    elif i19 is not None and fr[i19] < cfg.FPS:
        # the video starts within the first two seconds of auto: 0:20 was read up to 0:19, or the next change says when the match began
        if not (t[:i19] == game.AUTO_S).any():
            later = _late_auto_start(t, fr, len(t) if i219_any is None else i219_any)
            i19 = i19 if later is None else later
        if t[i19] < game.AUTO_S - 1 or (t[:i19] == game.AUTO_S).any():
            ev["match_start_note"] = "video starts during auto; match_start extrapolated from the first auto timer change"
    if i19 is not None and "match_start_note" in ev:
        v = int(t[i19])
        ev["match_start"] = int(fr[i19] - (game.AUTO_S - v) * cfg.FPS)   # may be < 0 (before the first video frame)
    else:
        ev["match_start"] = int(max(0, fr[i19] - cfg.FPS)) if i19 is not None else None
    # auto ends when the auto countdown reaches 0:00 (shown for only ~2 frames before the
    # display jumps to 2:20), i.e. the first frame after 0:19 that is 0 or above 20 s
    i_auto0 = _first_run((t == 0) | (t > game.AUTO_S), start=i19, min_len=1) if i19 is not None else None
    ev["auto_end"] = int(fr[i_auto0]) if i_auto0 is not None else None
    i219 = _first_run(t == game.TELEOP_S - 1, start=i_auto0) if i_auto0 is not None else None
    ev["teleop_start"] = int(max(0, fr[i219] - cfg.FPS)) if i219 is not None else None
    if i219 is not None and i_auto0 is not None:
        _limit_auto(ev, t, fr, i19, i_auto0)
    if i219 is None and i_auto0 is not None:
        # no transition graphic read: the timer went from the auto countdown straight to the teleop countdown; or 0:00 was read, but the clock
        # jumped over the first value of the countdown (2026vtbur_qm59: 2:19 for 3 frames)
        zero = t[i_auto0] <= game.AUTO_S
        ck = _clock_only_teleop(t, fr, i19, i_auto0)
        if ck is not None:
            ev["teleop_start"] = ck["teleop_start"]
            if zero:
                ck.pop("auto_end", None)
            if "auto_end" in ck:
                ev["auto_end"] = ck["auto_end"]
            i219 = ck["i_first"]   # the countdown search below starts at the first teleop change used
            ev["clock_only_note"] = (
                f"{'the first value of the teleop countdown not read' if zero else 'no 0:00 / 2:20 transition read'}; teleop_start from the median of the first {ck['n']} teleop countdown "
                f"changes" + (", auto_end from the last auto countdown change" if "auto_end" in ck else "")
                + "; match_end as usual from the countdown")
    i_end = _first_run(t == 0, start=i219) if i219 is not None else None
    ev["match_end"] = int(fr[i_end]) if i_end is not None else None
    if i_end is None and i219 is not None:
        # the bar leaves the screen before 0:00 (the broadcast cuts away): extrapolate from the last teleop
        # countdown change (value v first shown at frame f -> buzzer at f + v s)
        j = _last_change(t, i219)
        if j is not None:
            ev["match_end"] = int(fr[j] + t[j] * cfg.FPS)
            ev["match_end_note"] = (f"score bar leaves the video at timer 0:{int(t[j]):02d}; match_end extrapolated "
                                    f"from the last timer change")
    elif i_end is not None:
        _limit_end(ev, t, fr, i219, i_end)

    _limit_start(ev, t, fr)
    phase = np.array(["pre"] * n, dtype=object)
    f = fr
    if ev["match_start"] is not None:
        phase[f >= ev["match_start"]] = "auto"
    if ev["auto_end"] is not None:
        phase[f >= ev["auto_end"]] = "transition"
    if ev["teleop_start"] is not None:
        phase[f >= ev["teleop_start"]] = "teleop"
    if ev["match_end"] is not None:
        phase[f >= ev["match_end"]] = "post"
    df = df.copy()
    df["phase"] = phase
    return df, ev


AFTER_S = 10.0             # so long after the buzzer the bar still says something about its match
READ_MIN_S = 45.0          # seconds of a teleop countdown that make a match


def first_match_until(df: pd.DataFrame) -> int | None:
    """The frame from which the recording no longer shows its first match (AFTER_S after its buzzer), or None when no match can be told. Every value of the teleop
    countdown says when its match ended; the first end that READ_MIN_S of readings agree on, within a few seconds, is the one. A single transition
    that was not read, as 0:00, does not matter then."""
    t, fr = df["timer_s"].to_numpy(float), df["frame"].to_numpy(float)
    on = (t > game.AUTO_S) & (t < game.TELEOP_S)      # 0:20 and less is auto as well, and 2:20 stands still before teleop
    end = np.sort(fr[on] + t[on] * cfg.FPS)
    step = float(np.median(np.diff(fr))) if len(fr) > 1 else 1.0
    need, wide = int(READ_MIN_S * cfg.FPS / step), 8 * cfg.FPS
    for i in range(len(end) - need + 1):
        if end[i + need - 1] - end[i] <= wide:
            return int(end[i + need - 1] + AFTER_S * cfg.FPS)
    return None


def without_bar(df: pd.DataFrame, until: int) -> pd.DataFrame:
    """The readings with no bar from that frame on."""
    off = df["frame"] >= until
    if not off.any():
        return df
    df = df.copy()
    df.loc[off, [c for x in VALUE_COLS for c in (x, x + "_raw") if c in df]] = np.nan
    df.loc[off, "bar"] = False
    return df


# ----------------------------------------------------------------------------- main pipeline
@TM.part("reading the bar, with its video")
def run(match_id: str = DEFAULT_MATCH_ID, step: int = 1, verbose: bool = True) -> pd.DataFrame:
    cfg.use_match(match_id)
    clf = reader(match_id)
    n_cv, n_prev = cv_threads(), cv2.getNumThreads()
    if n_cv > 0:
        cv2.setNumThreads(n_cv)
    t0 = time.time()
    share = None
    if step == 1:
        from .seasons.y2026 import shots_detect

        if shots_detect.shared_enabled() and not interlace.parts(match_id):   # FRC_SHARE_BLOBS: shots blobs from this video pass, whose frames keep an interlaced picture's stripes
            share = shots_detect.BlobCollector(match_id)
    complete = False

    def read(frames):
        rows, team_reads = [], []
        for i, frame in frames:
            r = read_frame_values(frame, clf)
            r["frame"] = i
            r.pop("read_ok", None)
            rows.append(r)
            if r["bar"] and i % 150 == 0:
                team_reads.append((i, read_teams(frame, clf)))
            if verbose and i % 1000 == 0:
                print(f"frame {i}  {time.time() - t0:.1f}s", flush=True)
        return rows, team_reads

    try:
        got = None
        if step == 1 and share is None and fast_enabled() and bar_video.enabled():      # only the bar's rows of the video
            try:
                got = read(bar_video.frames(match_id))
            except bar_video.Unusable as e:
                print(f"the bar's rows alone cannot be used ({e}): whole frames", flush=True)
        if got is None:
            frames = iter_frames(match_id, step=step, as_broadcast=True)      # the bar is drawn over the picture: no stripes in it
            got = read(share.tee(frames) if share else frames)
        rows, team_reads = got
        complete = True
    finally:
        if share is not None:
            sp = share.close(complete)
            if verbose:
                print(f"shared shots blobs: {sp}", flush=True)
        if n_cv > 0:
            cv2.setNumThreads(n_prev)
    elapsed = time.time() - t0
    TM.mark("clock, phases and files")
    df = pd.DataFrame(rows)
    df["t"] = df["frame"] / cfg.FPS
    one = cfg.offseason_match(match_id)      # the recording may go on with a replay or the next match: only the first match is read
    until = first_match_until(df) if one else None
    df = clean(df if until is None else without_bar(df, until))
    df, ev = derive_phases(df)
    if one and ev.get("match_end") is not None:
        df = without_bar(df, int(ev["match_end"] + AFTER_S * cfg.FPS))
    team_reads = [r for i, r in team_reads if not one or ev.get("match_end") is None or i < ev["match_end"] + AFTER_S * cfg.FPS]
    start_note = ev.pop("match_start_note", None)
    end_note = ev.pop("match_end_note", None)
    clock_note = ev.pop("clock_only_note", None)
    by_clock = None
    if "fuel" in game.STAGES:
        from .seasons.y2026 import standstill

        by_clock = standstill.from_clock(df, ev, cfg.FPS)      # the bar shows no shift at all: the shifts of the match clock
        df = df if by_clock is None else by_clock

    od = out_dir(match_id)
    raw_cols = [c + "_raw" for c in VALUE_COLS] + ["red_arrow_raw", "blue_arrow_raw"]
    extra = ["bar", "red_arrow_score", "blue_arrow_score"]
    out = df[COLUMNS + raw_cols + extra]
    part = "" if step == 1 else f"_step{step}"      # a sampled read goes to files of its own: every later stage takes overlay.csv for one row per frame
    cfg.write_atomic(od / f"overlay{part}.csv", out.assign(t=out["t"].map("{:.4f}".format)).to_csv(index=False, float_format="%.4g"))      # t in full: later stages take the frame rate from it

    summary = build_summary(df, ev, team_reads, step, elapsed)
    if by_clock is not None:   # key only present when no shift was read
        summary["shifts_from"] = "clock"
        if verbose:
            print("no shift is shown on the bar: the shifts follow from the match clock", flush=True)
    if start_note:
        summary["match_start_note"] = start_note
    if end_note:
        summary["match_end_note"] = end_note
    if clock_note:   # key only present when the clock-only fallback set the teleop start
        summary["teleop_start_note"] = clock_note
    gaps = video_gaps(df, ev)
    if gaps:   # key only present when the recording skips match time (qm27/qm31 have none)
        summary["video_gaps"] = gaps
        if verbose:
            print("WARNING: the video skips match time:", gaps, flush=True)
    apply_match_teams(match_id, summary, verbose)
    cfg.write_atomic(od / f"overlay_summary{part}.json", json.dumps(summary, indent=2))
    if step == 1:
        from .seasons.y2026 import results_screen

        if "fuel" in game.STAGES and results_screen.enabled():      # the fuel that still counts after the bar has stopped
            with TM.part("results screen"):
                screen = results_screen.run(match_id, ev.get("match_end"))
            if verbose:
                print("results screen:", screen.get("why") or {al: screen[al]["auto_fuel"] + screen[al]["teleop_fuel"] for al in ("red", "blue")}, flush=True)
    if verbose:
        print(f"read {len(df)} frames in {elapsed:.1f}s -> {od}")
        print(json.dumps({k: summary[k] for k in ("events", "final")}, indent=2))
    return out


def recheck_end(folder) -> dict | None:
    """The clock's rules for the end of auto and of the match (_limit_auto, _limit_end) on a score bar read before they existed: stored overlay.csv and
    overlay_summary.json are brought to them, without the video. {"from", "to", "note"} (match_end) or None when nothing changed. Doing it again
    changes nothing."""
    from pathlib import Path

    d = Path(folder)
    ps, pc = d / "overlay_summary.json", d / "overlay.csv"
    if not ps.exists() or not pc.exists():
        return None
    summ = json.loads(ps.read_text())
    ev, et = summ.get("events") or {}, summ.get("events_t") or {}
    if any(ev.get(k) is None for k in ("auto_end", "teleop_start", "match_end")) or not et.get("match_end"):
        return None
    df = pd.read_csv(pc, usecols=["frame", "timer_s"])
    fr, t = df["frame"].to_numpy(), df["timer_s"].to_numpy(float)
    fps, keep = ev["match_end"] / et["match_end"], cfg.FPS
    usual = min((30.0, 30000 / 1001, 25.0, 24.0), key=lambda x: abs(x - fps))      # events_t has three decimals
    new = {k: int(ev[k]) for k in ("auto_end", "teleop_start", "match_end")}
    at = lambda f: int(np.searchsorted(fr, f))      # noqa: E731
    cfg.FPS = usual if abs(usual - fps) < 0.01 else fps
    try:
        _limit_auto(new, t, fr, at(max(0, ev.get("match_start") or 0)), at(ev["auto_end"]))
        if not summ.get("match_end_note"):      # else it was reckoned from the last tick already
            _limit_end(new, t, fr, at(ev["teleop_start"]), at(ev["match_end"]))
        moved = [k for k in ("auto_end", "match_end") if new[k] != ev[k]]
        sec = {k: round(new[k] / cfg.FPS, 3) for k in moved}
    finally:
        cfg.FPS = keep
    if not moved:
        return None
    old = int(ev["match_end"])
    with open(pc, newline="") as fh:
        lines = fh.readlines()
    head = lines[0].rstrip("\r\n").split(",")
    i_f, i_p = head.index("frame"), head.index("phase")
    for k in range(1, len(lines)):
        body = lines[k].rstrip("\r\n")
        x = body.split(",")
        f = int(float(x[i_f]))
        ph = ("post" if f >= new["match_end"] else "teleop" if f >= new["teleop_start"] else "transition" if f >= new["auto_end"] else x[i_p])
        if ph != x[i_p]:
            x[i_p] = ph
            lines[k] = ",".join(x) + lines[k][len(body):]
    summ["events"].update({k: new[k] for k in moved})
    summ["events_t"].update(sec)
    note = new.get("match_end_note") or f"auto_end {ev['auto_end']} -> {new['auto_end']}: where auto's clock ran out"
    if "match_end" in moved:
        summ["match_end_note"] = note
        if isinstance(summ.get("frames_in_match"), int):
            summ["frames_in_match"] -= old - new["match_end"]
    for p, text in ((pc, "".join(lines)), (ps, json.dumps(summ, indent=2))):      # the summary last: it marks the pair as done
        cfg.write_atomic(p, text)
    return {"from": old, "to": new["match_end"], "note": note}


def recheck_start(folder) -> dict | None:
    """The rule for the start (_limit_start) on a score bar read before it existed, as recheck_end() does for the end: overlay.csv and overlay_summary.json are
    brought to it, without the video. {"from", "to", "note"} or None when nothing changed; doing it again changes nothing. What was made with the earlier
    start (detections of the alliance views, headings, tracks, fuel) no longer fits: the caller has the match done again from the detector on."""
    from pathlib import Path

    d = Path(folder)
    ps, pc = d / "overlay_summary.json", d / "overlay.csv"
    if not ps.exists() or not pc.exists():
        return None
    summ = json.loads(ps.read_text())
    ev, et = summ.get("events") or {}, summ.get("events_t") or {}
    if any(ev.get(k) is None for k in ("match_start", "auto_end", "teleop_start")) or not et.get("teleop_start"):
        return None
    df = pd.read_csv(pc, usecols=["frame", "timer_s"])
    fps, keep = ev["teleop_start"] / et["teleop_start"], cfg.FPS
    usual = min((30.0, 30000 / 1001, 25.0, 24.0), key=lambda x: abs(x - fps))      # events_t has three decimals
    new = {k: int(ev[k]) for k in ("match_start", "teleop_start")}
    cfg.FPS = usual if abs(usual - fps) < 0.01 else fps
    try:
        _limit_start(new, df["timer_s"].to_numpy(float), df["frame"].to_numpy())
        sec = round(new["match_start"] / cfg.FPS, 3)
    finally:
        cfg.FPS = keep
    old, at = int(ev["match_start"]), new["match_start"]
    if at == old:
        return None
    with open(pc, newline="") as fh:
        lines = fh.readlines()
    head = lines[0].rstrip("\r\n").split(",")
    i_f, i_p = head.index("frame"), head.index("phase")
    for k in range(1, len(lines)):
        body = lines[k].rstrip("\r\n")
        x = body.split(",")
        ph = "auto" if int(float(x[i_f])) >= at else "pre"
        if x[i_p] in ("pre", "auto") and ph != x[i_p]:
            x[i_p] = ph
            lines[k] = ",".join(x) + lines[k][len(body):]
    summ["events"]["match_start"], summ["events_t"]["match_start"] = at, sec
    summ["match_start_note"] = new["match_start_note"]
    if isinstance(summ.get("frames_in_match"), int):
        first = int(df["frame"].iloc[0])
        summ["frames_in_match"] += max(old, first) - max(at, first)
    for p, text in ((pc, "".join(lines)), (ps, json.dumps(summ, indent=2))):      # the summary last: it marks the pair as done
        cfg.write_atomic(p, text)
    return {"from": old, "to": at, "note": new["match_start_note"]}


def video_gaps(df: pd.DataFrame, ev: dict) -> list[dict]:
    """Places where the recording skips match time: between two consecutive readable in-match timer values the
    clock drops by more than the video time elapsed + 1.5 s (e.g. 0:11 -> 0:00 in one frame). What a reading stood longer than its second is video time too:
    a bar that held while the match went on (standstill.py) skips nothing. Teleop only (the
    auto -> teleop jump 0:00 -> 2:20 is normal); each gap is reported with the missing seconds."""
    if ev.get("teleop_start") is None:
        return []
    d = df[(df["frame"] >= ev["teleop_start"]) & df["timer_s"].notna()]
    f, t = d["frame"].to_numpy(), d["timer_s"].to_numpy(float)
    out, since = [], 0                                       # since: where the reading before began
    for i in range(1, len(d)):
        if t[i] == t[i - 1]:
            continue
        dt_video = max((f[i] - f[i - 1]) / cfg.FPS, (f[i] - f[since]) / cfg.FPS - 1)
        drop, since = t[i - 1] - t[i], i
        if drop > dt_video + 1.5:
            out.append({"frame": int(f[i]), "timer_before_s": float(t[i - 1]), "timer_after_s": float(t[i]),
                        "missing_s": round(drop - dt_video, 1)})
    return out


def _no_bar_teams(match_id: str, read: dict) -> bool:
    """True when no team number at all was read from the bar of a match in a composite layout (layout.COMPOSITES):
    its playoff bars carry alliance or division names instead (experiment 48). Other layouts keep the DISAGREES
    message for an empty read, as before."""
    from . import layout as LAYOUT

    if any(x is not None for al in ("red", "blue") for x in (read or {}).get(al) or []):
        return False
    return LAYOUT.is_composite(LAYOUT.match_spec(match_id))


def apply_match_teams(match_id: str, summary: dict, verbose: bool = True) -> None:
    """Team numbers: the score-bar read (OCR, voted over frames) is checked against data/out/<match>/match.json
    "teams" (from the match schedule) when that file gives them; the schedule wins. Without match.json the
    score-bar read is used as is (it was wrong for 3 of 6 teams on qm27 before '9' had a team template)."""
    read = summary["teams"]
    summary["teams_read_from_bar"] = read
    given = cfg.load_match_info(match_id).get("teams")
    if not given:
        summary["teams_source"] = "score bar (OCR); no teams in match.json to check against"
        return
    given = {al: [int(x) for x in given[al]] for al in ("red", "blue")}
    summary["teams"] = given
    summary["teams_source"] = "match.json"
    if given == read:
        summary["teams_check"] = "score-bar read agrees with match.json"
    elif _no_bar_teams(match_id, read):
        # composite layouts (2026 Championship) show "ALLIANCE n" / division names in playoffs: nothing to compare
        summary["teams_check"] = "score bar shows no team numbers (composite-layout playoff); match.json used"
    else:
        summary["teams_check"] = f"score-bar read {read} DISAGREES with match.json {given}; match.json used"
        if verbose:
            print("WARNING:", summary["teams_check"], flush=True)


def _vote(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    u, c = np.unique(vals, return_counts=True)
    return int(u[c.argmax()])


FADE_FRAMES = 2     # so few last readings may be those of a bar that fades out


def final_values(df: pd.DataFrame) -> dict:
    """The last readable score and fuel while the bar still shows after the buzzer; without such a frame the last ones of the match. A bar that has been
    set back to 0 : 0 for the next match says nothing about this one (2026nhdur qm71, 2026iscmp qm57): from there on it is not read. Nor does a
    number below the one FADE_FRAMES readings earlier: a bar that fades out loses digits (2026cc qm19: 441, and 44 in the very last frame)."""
    inmatch = df["phase"].isin(["auto", "transition", "teleop"])
    post_bar = (df["phase"] == "post") & df["bar"]

    def last_valid(col, mask):
        s = df.loc[mask, col].dropna()
        return None if s.empty else int(s.iloc[-1])

    def last_steady(col, mask):
        s = df.loc[mask, col].dropna()
        before = None if s.empty else int(s.iloc[max(0, len(s) - 1 - FADE_FRAMES)])
        return before if before is not None and before > s.iloc[-1] else last_valid(col, mask)

    if any(last_valid(c, inmatch) for c in ("red_fuel", "blue_fuel")):
        reset = df.index[post_bar & (df["red_fuel"] == 0) & (df["blue_fuel"] == 0)]
        if len(reset):
            back = pd.concat([(df[c] == 0) & bool(last_valid(c, inmatch)) for c in ("red_score", "blue_score", "red_fuel", "blue_fuel")], axis=1).any(axis=1)      # the four can be set back one after the other
            reset = df.index[post_bar & back]
            read = df[["red_score", "blue_score", "red_fuel", "blue_fuel"]].notna().any(axis=1)
            post_bar &= (df.index < reset[0]) & read
    mask = post_bar if post_bar.any() else inmatch
    return {c: last_steady(c, mask) for c in ("red_score", "blue_score", "red_fuel", "red_fuel_target", "blue_fuel", "blue_fuel_target")}


def build_summary(df: pd.DataFrame, ev: dict, team_reads: list[dict], step: int, elapsed: float) -> dict:
    inmatch = df["phase"].isin(["auto", "transition", "teleop"])
    bar = df["bar"]
    final = final_values(df)
    teams = {
        side: [_vote([tr[side][k] for tr in team_reads]) for k in range(3)] for side in ("red", "blue")
    }
    # shift changes: first frame of each new (non-NaN) shift number
    shifts = []
    prev = None
    for f, s in zip(df["frame"], df["shift_num"]):
        if np.isnan(s):
            continue
        if s != prev:
            shifts.append({"frame": int(f), "t": round(f / cfg.FPS, 3), "shift": int(s)})
            prev = s
    tele = df["phase"] == "teleop"
    unreadable = {}
    for c in VALUE_COLS:
        # shift fields are only expected during teleop
        scope = tele if c.startswith("shift") else inmatch
        unreadable[c] = {
            "scope": "teleop" if c.startswith("shift") else "auto+transition+teleop",
            "raw": int(df.loc[scope, c + "_raw"].isna().sum()),
            "clean": int(df.loc[scope, c].isna().sum()),
            "raw_any_bar_frame": int(df.loc[bar, c + "_raw"].isna().sum()),
        }
    unreadable["frames_without_bar"] = int((~bar).sum())
    cleaned = {c: int(((df[c] != df[c + "_raw"]) & ~(df[c].isna() & df[c + "_raw"].isna())).sum()) for c in VALUE_COLS}
    return {
        "events": {k: v for k, v in ev.items()},
        "events_t": {k: (None if v is None else round(v / cfg.FPS, 3)) for k, v in ev.items()},
        "final": final,
        "final_note": "last readable value while the score bar is still shown after the teleop timer hits 0:00, before it is set back to 0 : 0",
        "teams": teams,
        "team_reads": len(team_reads),
        "shift_changes": shifts,
        "unreadable_frames": unreadable,
        "cells_changed_by_cleaning": cleaned,
        "frames_total": int(len(df)),
        "frames_with_bar": int(bar.sum()),
        "frames_in_match": int(inmatch.sum()),
        "sample_step": step,
        "runtime_s": round(elapsed, 1),
        "phase_values": {
            "pre": "before match_start (timer static at 0:20, or no bar)",
            "auto": "match_start <= frame < auto_end",
            "transition": "auto_end <= frame < teleop_start: auto timer at 0:00 then static 2:20",
            "teleop": "teleop_start <= frame < match_end",
            "post": "frame >= match_end (timer 0:00, then bar disappears and results screen)",
        },
    }


def load_overlay(match_id: str = DEFAULT_MATCH_ID) -> pd.DataFrame:
    return pd.read_csv(out_dir(match_id) / "overlay.csv")


def load_summary(match_id: str = DEFAULT_MATCH_ID) -> dict:
    with open(out_dir(match_id) / "overlay_summary.json") as fh:
        return json.load(fh)


class MissingMatchEvents(RuntimeError):
    """The score bar did not give the match period (overlay_summary.json events are None)."""


REQUIRED_EVENTS = ("match_start", "auto_end", "teleop_start", "match_end")


def require_events(match_id: str = DEFAULT_MATCH_ID, keys: tuple[str, ...] = REQUIRED_EVENTS) -> dict:
    """overlay_summary.json "events", or MissingMatchEvents naming what the score bar did not give. The tracking,
    shot and fuel stages need the match period; without a readable score bar (another broadcast graphic, a cut
    without the bar) they cannot run."""
    ev = load_summary(match_id)["events"]
    missing = [k for k in keys if ev.get(k) is None]
    if missing:
        raise MissingMatchEvents(
            f"{match_id}: the score bar gave no {', '.join(missing)} (overlay_summary.json events {ev}); the match "
            f"period is unknown, so tracking, shots and fuel cannot run. Check the video has the usual broadcast "
            f"score bar (frames_with_bar in overlay_summary.json).")
    return ev


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--match", default=DEFAULT_MATCH_ID)
    ap.add_argument("--step", type=int, default=1, help="only every so many frames, to look at: written to overlay_step<n>.csv and overlay_summary_step<n>.json, which no stage reads")
    ap.add_argument("--fast", default=None, help="sets FRC_OVERLAY_FAST (unset = on; '0' = the original code)")
    a = ap.parse_args()
    if a.fast is not None:
        os.environ["FRC_OVERLAY_FAST"] = a.fast
    run(a.match, step=a.step)


if __name__ == "__main__":
    main()
