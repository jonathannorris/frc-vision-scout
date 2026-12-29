"""Broadcast stalls inside the match: the picture freezes, then resumes a few seconds EARLIER (a rewind).

    uv run python -m frc_vision_scout.stalls --match 2026onwat_f1m1            # what the rule finds, as JSON
    uv run python -m frc_vision_scout.stalls survey --root data/out [--root ...] --csv stalls.csv   # read only

The fault (experiment 85, 21 Dec 2026; 26 of the 78 Waterloo matches, qm32-qm44 and every playoff): the broadcast
picture stops for 6-9 s and then plays on from a moment 2-4 s BEFORE the one it stopped on, so the video holds a frozen
stretch plus a short replay of footage already shown. Nothing of the match is lost; the match takes about 20 s more
video than match time. 2026onwat_f1m1: the picture is frozen from frame 1816 to 2059 (it shows frame 1815's moment),
frame 2060 shows the moment of frame 1754 (306 frames earlier), and frame 2122 the moment of frame 1816; the match clock
sits at 1:45 from frame 1799 and reads 1:47 at frame 2060. Records are kept only for match time (the owner's rule), so
those frames are cut.

The rule (RULE). In each running period of the match window (auto: match_start..auto_end, teleop: teleop_start..
match_end) the score bar's clock (overlay.csv timer_s) counts down once a second. Readings held for fewer than
MIN_RUN_F frames are misreads. Two kinds of stall are cut:
  A. stall_rewind. The clock's reading goes UP by at least REWIND_MIN_S between two steady readings of the same
     period; r = the first frame after the lower (frozen) reading V. Confirmed by the clock counting down again from
     the resumed value W through W - 1, ..., V (each step one second, readings of fewer than NOISE_F frames skipped)
     within MAX_REWIND_S. The offset o (how far back the picture went, frames) comes from those ticks: each value u in
     W - 1 .. V changed at frame t_u before r and at t'_u after it; o = median(t'_u - t_u), all within TICK_SPREAD_F
     of each other. The frozen picture is found in the field camera's detections (detections.csv; the same image
     gives the same boxes): the freeze starts at s, the first frame of the run of frames up to r - 1 whose boxes did
     not move from the frame before (STATIC_SHARE of the boxes within STATIC_PX; single re-encoded frames allowed),
     with s >= the first frame of V and s >= r - o. The live clock had left V by t - o, where t is the replay's tick
     to V - 1: when the unmoved picture starts more than HOLD_SLACK_S after that, s = t - o (the picture stuttered with
     the clock already standing; 2026oncmp2_qm95, 2026onwat_qm40, 2026onwat_f1m3), or, inside that second, at the first
     frame whose boxes no longer match the replay's o frames later (median over SPLIT_RUN frames over SPLIT_PX, or
     three times the distance on the live frames before). o is refined to the offset in o +- REFINE_F at which the replayed
     frames' boxes best match the frames shown o earlier. Without detections, s = max(r - o, the first frame after
     the score bar's last change before r). A rise whose higher reading shows for only NOISE_F to MIN_RUN_F - 1
     frames (the picture went back less than a second before V's tick) counts only after V held 1 s + HOLD_MIN_S or
     longer, with detections showing a frozen picture of HOLD_MIN_S or more before r and the replayed frames clearly
     matching the frames o earlier (2026oncmp2_qm46); otherwise it is a misread and the held clock is handled as B.
  B. stall_pause. A steady reading V that began with a tick (the reading before was V + 1) holds 1 s + HOLD_MIN_S or
     longer and is followed by V - 1 (no rewind): the clock's delay D = (tick of V - 1) - (tick of V) - 1 s. Only
     with a frozen picture: the longest unmoved stretch [s, r) inside the held reading must be at least D - HOLD_SLACK_S
     long. When r - s is within HOLD_SLACK_S of D the picture resumed where it stopped and o = r - s; else o = D.
     A freeze that is shorter still counts when the picture went back less than a second after it (small_replay): the clock then never
     rises, and the replayed frames must match the frames shown before (2026onwin sf1m1, sf3m1, sf4m1, qm46).
     Without detections a held clock is not cut (listed in notes).
The cut is [s, s + o): frame s - 1 and frame s + o show consecutive moments of the match. The frames cut are the
frozen stretch plus any replay of footage already shown. When the picture resumed later than it stopped (s + o < r:
match moments never shown) only [s, s + o) is cut and the frozen frames [s + o, r) stay match time without a picture
("unseen": no detections are used there). A held clock followed by a jump down (V to less than V - 1) with a frozen
picture is a freeze that resumed live (kind freeze_skip): nothing is cut, its frozen frames are unseen match time.
The same holds for a picture that froze before the buzzer and never came back (kind freeze_end; 29 matches of 2026onwin).
It does not fire on: a misread (shorter than MIN_RUN_F frames, or no matching countdown after it); a real field stop
or a paused clock (the clock holds but the picture moves); the pause from auto to teleop (another period); robots
standing still while the clock runs. clock_check() checks a result against the clock: per period, the match frames
between the first and the last tick minus the clock seconds between them times fps (about 0 when the cuts took out
exactly the time the stalls added; negative where the broadcast skipped match time, see skips()).
The survey (read only) also lists freezes outside the cuts (unmoved boxes for FREEZE_MIN_S or more) and skips.

Where the cut acts (one FrameMap per match, from cuts(match_id); FRC_STALL_CUT=0 turns it all off and every stage
behaves as before): the tracker works on match time (track.py: the cut frames' detections, view observations and
reads are left out and the frames on either side are consecutive for linking, stitching and smoothing; tracks.csv
keeps one row per video frame, the cut frames holding the last frame before the cut); robot_summary, shots (launches
launched in a cut and shooting flags there are dropped), fuel (it runs on match time), identity certainty and the
dashboard export count only match frames; frame numbers stay video frames everywhere (the page seeks the video by
frame), and meta.json records the stalls (broadcast_stalls) and the cut frames (match_window.cuts).
Standard library plus numpy / pandas.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

RULE = "broadcast_stall_v1"
ENV = "FRC_STALL_CUT"
MIN_RUN_F = 9            # frames: a clock reading held for fewer frames is a misread (the clock shows each value ~1 s)
NOISE_F = 3              # frames: readings this short are skipped when following the countdown after a rewind
REWIND_MIN_S = 1         # s: the clock goes up by at least this
MAX_REWIND_S = 30.0      # s: the countdown after a rewind must reach the frozen value within this (and o is below it)
TICK_SPREAD_F = 8        # frames: the offsets from different ticks agree within this
STATIC_PX = 1.0          # px: a detection box that moved less than this (every corner) is unmoved
STATIC_SHARE = 0.8       # a frame is unmoved when this share of its boxes is (frozen f1m1: 99% of frames; live: 1-5%)
STATIC_BREAK = 2         # the freeze search back from the rewind stops at this many moved frames in a row (a frozen
                         # picture has single re-encoded frames: f1m1 frames 1902 and 2000)
REFINE_F = 8             # frames: o is refined from the detections within +- this of the clock's offset
MATCH_CAP_PX = 60.0      # px: a replayed box with no box this near in the frame o earlier counts this much
SPLIT_PX = 8.0           # px: the picture before a stall stops matching its replay where boxes are this far apart
SPLIT_RUN = 5            # frames: ... as the median over this many frames (single noisy frames ignored)
HOLD_MIN_S = 1.0         # s: a held clock (a pause without a rewind) holds its value at least this much longer than 1 s
HOLD_SLACK_S = 0.5       # s: the frozen picture of a held clock is at most this much shorter than the clock's delay
REPLAY_MAX_S = 1.2       # s: ... unless the picture then went back by at most this much (small_replay): the clock's delay holds that replay too
REPLAY_SIDE_F = 6        # frames: ... its replayed frames match at the clock's offset at least 1.8 times better than this much beside it
FREEZE_MIN_S = 1.5       # s: survey only, a freeze without a rewind: boxes unmoved this long with the clock standing
FREEZE_MIN_BOXES = 3     # ... and at least this many boxes in the picture
BAR_FIELDS = ("timer_s", "red_score", "blue_score", "red_fuel", "blue_fuel", "shift_num", "shift_timer_s")


def enabled() -> bool:
    """FRC_STALL_CUT: on when unset, empty, 1, true, yes or on (the default since experiment 85); off for 0, off,
    false or no (every stage as before the rule existed); anything else is an error."""
    v = os.environ.get(ENV, "").strip().lower()
    if v in ("", "1", "true", "yes", "on"):
        return True
    if v in ("0", "off", "false", "no"):
        return False
    raise ValueError(f"{ENV}={v!r}: must be on (1, true, yes, on; the default) or off (0, off, false, no)")


# ============================================================================ the frame map
class FrameMap:
    """Video frames <-> match frames for a list of cuts [(s, e), ...] (frames s..e-1 are not match time).
    Match frame of a kept video frame f: f minus the cut frames before it. Every method works on ints or arrays."""

    def __init__(self, cuts=(), unseen=()):
        cs = sorted((int(a), int(b)) for a, b in cuts if int(b) > int(a))
        for (a0, b0), (a1, _) in zip(cs, cs[1:]):
            if a1 < b0:
                raise ValueError(f"overlapping cuts {cs}")
        self.cuts = cs
        self.unseen = sorted((int(a), int(b)) for a, b in unseen if int(b) > int(a))
        self._s = np.array([a for a, _ in cs], np.int64)
        self._e = np.array([b for _, b in cs], np.int64)
        self._len = self._e - self._s
        self._cum = np.concatenate([[0], np.cumsum(self._len)]).astype(np.int64)   # cut frames before cut k
        self._ms = self._s - self._cum[:-1]                                         # match frame where cut k sits

    @property
    def empty(self) -> bool:
        return not self.cuts and not self.unseen

    @property
    def total(self) -> int:
        return int(self._len.sum())

    def in_cut(self, f):
        """True where f lies in a cut"""
        f = np.asarray(f, np.int64)
        if not self.cuts:
            return np.zeros(f.shape, bool)
        k = np.searchsorted(self._s, f, side="right") - 1
        return (k >= 0) & (f < np.where(k >= 0, self._e[np.clip(k, 0, None)], 0))

    def in_unseen(self, f):
        f = np.asarray(f, np.int64)
        out = np.zeros(f.shape, bool)
        for a, b in self.unseen:
            out |= (f >= a) & (f < b)
        return out

    def dropped(self, f):
        """frames whose picture is not used: cut frames and frozen frames kept as match time (unseen)"""
        return self.in_cut(f) | self.in_unseen(f)

    def to_m(self, f):
        """match frame of video frame f; a frame inside a cut maps to the first match frame after it (use in_cut to
        leave such frames out)"""
        f = np.asarray(f, np.int64)
        if not self.cuts:
            return f.copy() if f.ndim else int(f)
        k = np.searchsorted(self._s, f, side="right")          # cuts starting at or before f
        before = self._cum[k]                                    # their frames, if f is past them all
        inside = self.in_cut(f)
        kk = np.clip(k - 1, 0, None)
        out = np.where(inside, self._s[kk] - self._cum[kk], f - before)
        return out if out.ndim else int(out)

    def to_v(self, m):
        """video frame of match frame m (the kept frame it numbers)"""
        m = np.asarray(m, np.int64)
        if not self.cuts:
            return m.copy() if m.ndim else int(m)
        k = np.searchsorted(self._ms, m, side="right")          # cuts sitting at or before m
        out = m + self._cum[k]
        return out if out.ndim else int(out)

    def held(self, f):
        """the frame a cut frame holds (the last frame before its cut); other frames themselves"""
        f = np.asarray(f, np.int64)
        if not self.cuts:
            return f.copy() if f.ndim else int(f)
        k = np.clip(np.searchsorted(self._s, f, side="right") - 1, 0, None)
        out = np.where(self.in_cut(f), self._s[k] - 1, f)
        return out if out.ndim else int(out)

    def kept(self, a: int, b: int) -> int:
        """match frames in video frames [a, b)"""
        if b <= a:
            return 0
        return int(b - a - sum(max(0, min(b, e) - max(a, s)) for s, e in self.cuts))

    def hold_list(self, values: list) -> list:
        """values (one per video frame from 0) with every cut frame holding the value before its cut"""
        out = list(values)
        for s, e in self.cuts:
            if 0 < s <= len(out):
                v = out[s - 1]
                for f in range(s, min(e, len(out))):
                    out[f] = v
        return out

    def hold_string(self, text: str, f0: int = 0) -> str:
        """a per-frame string indexed from video frame f0, each cut frame holding the character before its cut"""
        if not self.cuts or not text:
            return text
        c = list(text)
        for s, e in self.cuts:
            i0 = s - f0
            if 0 < i0 <= len(c):
                for i in range(i0, min(e - f0, len(c))):
                    c[i] = c[i0 - 1]
        return "".join(c)

    def drop_rows(self, df, col: str = "frame"):
        """df without the rows whose col lies in a cut (or in an unseen stretch)"""
        if self.empty or not len(df):
            return df
        return df[~self.dropped(df[col].to_numpy())]

    def to_match_rows(self, df, col: str = "frame", keep_video: str | None = None, keep_unseen: bool = False):
        """df without the dropped rows, col converted to match frames (keep_video: also keep the video frame there).
        keep_unseen: only the cut rows go. For tables with one row per match frame (tracks, score bar, shooting):
        frozen frames kept as match time (unseen) are match frames too, only their picture is not used."""
        out = (df[~self.in_cut(df[col].to_numpy())] if keep_unseen and len(df) else self.drop_rows(df, col)).copy()
        if keep_video:
            out[keep_video] = out[col]
        if not self.empty and len(out):
            out[col] = self.to_m(out[col].to_numpy())
        return out

    def reads_to_match(self, reads: list, key: str = "frame") -> list:
        """reads (dicts with a frame) without those in dropped frames, frames as match frames"""
        if self.empty:
            return list(reads)
        out = []
        for r in reads:
            f = r.get(key)
            if f is None or bool(self.dropped(int(f))):
                continue
            out.append({**r, key: int(self.to_m(int(f)))})
        return out

    def reads_kept(self, reads: list, key: str = "frame") -> list:
        """reads without those in dropped frames (video frames)"""
        if self.empty:
            return list(reads)
        return [r for r in reads if r.get(key) is None or not bool(self.dropped(int(r[key])))]

    def as_dict(self) -> dict:
        return {"cuts": [list(c) for c in self.cuts], "unseen": [list(c) for c in self.unseen],
                "cut_frames": self.total}


IDENTITY = FrameMap()


# ============================================================================ the clock
def runs(frames, values) -> list[tuple[float, int, int, int]]:
    """(value, first frame, last frame + 1, readings) of each run of equal readings (NaN readings left out)"""
    out = []
    f = np.asarray(frames, np.int64)
    v = np.asarray(values, float)
    ok = np.isfinite(v)
    f, v = f[ok], v[ok]
    i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[j + 1] == v[i]:
            j += 1
        out.append((float(v[i]), int(f[i]), int(f[j]) + 1, j - i + 1))
        i = j + 1
    return out


def _tick_before(rs: list, k: int, u: float) -> int | None:
    """frame at which the clock changed to u, at or before run k (searching back from run k): the start of the latest
    run of u at or before k whose preceding steady value was u + 1"""
    for j in range(k, -1, -1):
        v, a, _, n = rs[j]
        if v == u and n >= NOISE_F:
            p = j - 1
            while p >= 0 and rs[p][3] < NOISE_F:
                p -= 1
            return a if p >= 0 and rs[p][0] == u + 1 else None
    return None


def find_rewinds(frames, timer, lo: int, hi: int, fps: float) -> list[dict]:
    """Rewinds of the clock inside frames [lo, hi) of one running period (module docstring, steps 1-2): [{"r", "V",
    "W", "stuck_from", "o_clock", "ticks": [[u, t_u, t'_u], ...], "spread"}]"""
    f = np.asarray(frames, np.int64)
    m = (f >= lo) & (f < hi)
    rs = runs(f[m], np.asarray(timer, float)[m])
    out = []
    max_f = MAX_REWIND_S * fps
    for i in range(len(rs)):
        V, a, b, n = rs[i]
        if n < MIN_RUN_F:
            continue
        # the next steady reading
        j = i + 1
        while j < len(rs) and rs[j][3] < MIN_RUN_F:
            j += 1
        short = False
        if j >= len(rs) or rs[j][0] < V + REWIND_MIN_S:
            # a short rise after a long hold: the picture went back less than a second before V's tick, so the
            # higher reading shows for fewer than MIN_RUN_F frames (2026oncmp2_qm46: 106 held 5.3 s, 107 for 6
            # frames, then 106 and 105 a second apart). Kept only as a candidate: detect() cuts it only when the
            # picture was frozen and the replayed frames match the frames shown o earlier.
            k = i + 1
            while k < len(rs) and rs[k][3] < NOISE_F:
                k += 1
            if k >= len(rs) or rs[k][0] < V + REWIND_MIN_S or b - a < (1 + HOLD_MIN_S) * fps:
                continue
            short = True
        r = b   # the first frame after the frozen clock's last reading
        # the countdown after r: values W, W-1, ..., V (short readings skipped)
        seq = [x for x in rs[i + 1:] if x[3] >= NOISE_F]
        if not seq or seq[0][0] < V + REWIND_MIN_S:
            continue
        W = seq[0][0]   # the resumed clock (its first reading held NOISE_F frames or more)
        chain, ok = {}, False
        want = W
        k_v = None
        for k, (v, a2, _, _) in enumerate(seq[1:], 1):
            if a2 - r > max_f:
                break
            if v == want:
                continue
            if v == want - 1:
                want = v
                chain[v] = a2
                if v == V:
                    ok, k_v = True, k
                    break
                continue
            break   # anything else: not a countdown through to V
        if not ok or W <= V:
            continue
        # the replay's next tick, to V - 1: the moment the live clock left V (the freeze began by then)
        next_tick = None
        for v, a2, _, _ in seq[k_v + 1:]:
            if v == V:
                continue
            if v == V - 1 and a2 < hi:
                next_tick = int(a2)
            break
        ticks = []
        for u in sorted(chain, reverse=True):
            t = _tick_before(rs, i if u == V else i - 1, u)
            if t is not None:
                ticks.append([int(u), int(t), int(chain[u])])
        if not ticks:
            continue
        offs = np.array([b2 - a2 for _, a2, b2 in ticks])
        if offs.max() - offs.min() > TICK_SPREAD_F or not 0 < np.median(offs) <= max_f:
            continue
        out.append({"r": int(r), "V": V, "W": W, "stuck_from": int(a), "o_clock": int(round(float(np.median(offs)))),
                    "ticks": ticks, "spread": int(offs.max() - offs.min()), "next_tick": next_tick,
                    "short_rise": short})
    return out


def steady_runs(frames, values) -> list[tuple[float, int, int]]:
    """(value, first frame, end frame) of the clock's steady readings: runs shorter than MIN_RUN_F frames (misreads)
    left out and neighbouring runs of the same value joined"""
    out: list = []
    for v, a, b, n in runs(frames, values):
        if n < MIN_RUN_F:
            continue
        if out and out[-1][0] == v:
            out[-1] = (v, out[-1][1], b)
        else:
            out.append((v, a, b))
    return out


def find_holds(frames, timer, lo: int, hi: int, fps: float) -> list[dict]:
    """Held clocks inside frames [lo, hi) of one running period: a steady reading V that began with a tick (the
    reading before it was V + 1), lasted at least 1 s + HOLD_MIN_S, and was followed by V - 1 (the countdown goes on,
    no rewind). The clock's delay D = (tick of V - 1) - (tick of V) - 1 s, in frames: how much later than the
    countdown the picture shows the moment after the hold. [{"V", "tick", "next_tick", "delay"}]. A held clock is
    only a stall when the picture froze too (detect(); a real field stop or a paused clock moves the picture)."""
    f = np.asarray(frames, np.int64)
    m = (f >= lo) & (f < hi)
    rs = steady_runs(f[m], np.asarray(timer, float)[m])
    out = []
    for i in range(1, len(rs) - 1):
        V, a, b = rs[i]
        nxt = rs[i + 1][0]
        if rs[i - 1][0] != V + 1 or nxt >= V:
            continue
        # the clock's delay: positive = the picture shows the moment after the hold later than the countdown would
        # (nxt = V - 1: video time added); a jump down (nxt < V - 1) after a hold: the picture resumed live, the
        # frozen frames were match time without a picture (delay about 0 or negative)
        delay = rs[i + 1][1] - a - (V - nxt) * fps
        held = rs[i + 1][1] - a - fps
        if held >= HOLD_MIN_S * fps:
            out.append({"V": V, "next": nxt, "tick": int(a), "next_tick": int(rs[i + 1][1]),
                        "delay": int(round(delay)), "held": int(round(held))})
    return out


def skips(frames, timer, lo: int, hi: int, fps: float) -> list[dict]:
    """Survey only: the clock jumps down by more than one second between two steady readings of about 1 s, inside
    frames [lo, hi): match time that is not on the video (the broadcast skipped ahead). [{"frame", "from", "to",
    "lost_s"}]"""
    f = np.asarray(frames, np.int64)
    m = (f >= lo) & (f < hi)
    rs = steady_runs(f[m], np.asarray(timer, float)[m])
    out = []
    for i in range(1, len(rs)):
        V, a, b = rs[i - 1]
        nv, na, _ = rs[i]
        if nv < V - 1 and (na - a) <= 1.5 * fps:
            out.append({"frame": int(na), "from": V, "to": nv,
                        "lost_s": round((V - nv) - (na - a) / fps, 2)})
    return out


# ============================================================================ the picture (detections)
class Boxes:
    """detections per frame: {frame: (k, 4) corners array} (field camera, detections.csv)"""

    def __init__(self, det):
        self.by = {}
        if det is None or not len(det):
            return
        fr = det["frame"].to_numpy(np.int64)
        B = det[["x0", "y0", "x1", "y1"]].to_numpy(float)
        order = np.argsort(fr, kind="stable")
        fr, B = fr[order], B[order]
        cut = np.flatnonzero(np.diff(fr)) + 1
        for g_f, g_b in zip(np.split(fr, cut), np.split(B, cut)):
            self.by[int(g_f[0])] = g_b

    def get(self, f: int) -> np.ndarray:
        return self.by.get(int(f), np.zeros((0, 4)))

    def unmoved(self, f: int, g: int) -> bool:
        """frame f shows the picture of frame g: STATIC_SHARE of f's boxes have a box in g with every corner within
        STATIC_PX (no boxes in either: unmoved; boxes in one only: moved)"""
        a, b = self.get(f), self.get(g)
        if not len(a) or not len(b):
            return not len(a) and not len(b)
        d = np.abs(a[:, None, :] - b[None, :, :]).max(2).min(1)
        return bool((d <= STATIC_PX).mean() >= STATIC_SHARE)

    def setdist(self, f: int, g: int) -> float:
        """mean over the boxes of frame f of the distance (px, box centre) to the nearest box of frame g, capped"""
        a, b = self.get(f), self.get(g)
        if not len(a) and not len(b):
            return 0.0
        if not len(a) or not len(b):
            return MATCH_CAP_PX
        ca = np.c_[(a[:, 0] + a[:, 2]) / 2, (a[:, 1] + a[:, 3]) / 2]
        cb = np.c_[(b[:, 0] + b[:, 2]) / 2, (b[:, 1] + b[:, 3]) / 2]
        d = np.hypot(ca[:, None, 0] - cb[None, :, 0], ca[:, None, 1] - cb[None, :, 1]).min(1)
        return float(np.minimum(d, MATCH_CAP_PX).mean())


def freeze_start(boxes: Boxes, lo: int, r: int) -> int:
    """the first repeated frame of the freeze that ends at r - 1: the earliest frame f >= lo that shows the picture of
    f - 1, searching back from r - 1 until STATIC_BREAK moved frames in a row (r: no freeze)"""
    s, bad, f = r, 0, r - 1
    while f >= lo:
        if boxes.unmoved(f, f - 1):
            s, bad = f, 0
        else:
            bad += 1
            if bad >= STATIC_BREAK:
                break
        f -= 1
    return s


def longest_freeze(boxes: Boxes, a: int, b: int) -> tuple[int, int] | None:
    """the longest stretch [s, r) inside frames [a, b) whose frames show the picture of the frame before (single moved
    frames inside it allowed, as freeze_start); None when there is none"""
    best, f = None, b - 1
    while f >= a:
        if boxes.unmoved(f, f - 1) and len(boxes.get(f)):
            s = max(a, freeze_start(boxes, a, f + 1))
            if best is None or f + 1 - s > best[1] - best[0]:
                best = (s, f + 1)
            f = s - 1
        else:
            f -= 1
    return best


def small_replay(boxes: Boxes, fz: tuple[int, int] | None, D: int, fps: float, jump: bool = False) -> dict | None:
    """A freeze after which the picture went back by less than a second: the clock holds V for the freeze and the replay together and never shows a higher
    value (2026onwin_sf1m1: 1:55 held 9.8 s, the picture frozen 7.9 s of it, then 28 frames shown again). fz: the freeze; D: the clock's delay. The
    replayed frames must match the frames D earlier, and clearly worse the frames REPLAY_SIDE_F more or fewer earlier: a sharp minimum at the offset the
    clock gives on its own. A paused clock with robots that stand has no such minimum.
    jump: the clock came back at a lower value than V - 1, because the score bar stood still while the match went on: a replay of any length up to MAX_REWIND_S can
    hide behind it, and D is up to a second too long (the new value was already running; 2026onham_qm33: 0:57 stood 40 s). {"offset", "frames", "cost_px", "side_px"} or None."""
    if fz is None:
        return None
    s, r = fz
    left = D - (r - s)
    if r - s < HOLD_MIN_S * fps or not HOLD_SLACK_S * fps < left <= (MAX_REWIND_S if jump else REPLAY_MAX_S) * fps:
        return None
    def cost(o: int) -> float:
        fs = [f for f in range(r, min(r + 60, s + o)) if len(boxes.get(f)) and len(boxes.get(f - o))]
        return float(np.mean([boxes.setdist(f, f - o) for f in fs])) if len(fs) >= 5 else math.inf

    o = min(range(max(r - s + 1, D - int(fps) - 3) if jump else D - 3, D + 4), key=lambda x: (cost(x), abs(x - D)))
    here, side = cost(o), min(cost(o - REPLAY_SIDE_F), cost(o + REPLAY_SIDE_F))
    if not here <= SPLIT_PX or side == math.inf or side < 1.8 * here:
        return None
    return {"offset": int(o), "frames": int(s + o - r), "cost_px": round(here, 2), "side_px": round(side, 2)}


def freeze_to_end(frames, timer, boxes: Boxes | None, lo: int, hi: int, fps: float) -> dict | None:
    """A picture that froze in the last seconds and never came back before the buzzer (the recording jumps to a moment after the match): the clock's last
    steady reading stands until hi (match_end; overlay.clock_runs_out puts it where that reading runs out) and the boxes do not move. Nothing is cut;
    the frozen frames are match time without a picture."""
    f = np.asarray(frames, np.int64)
    m = (f >= lo) & (f < hi)
    rs = steady_runs(f[m], np.asarray(timer, float)[m])
    if boxes is None or not boxes.by or not rs or hi - rs[-1][1] < (1 + HOLD_MIN_S) * fps:
        return None
    s = freeze_start(boxes, rs[-1][1], hi)
    if hi - s < HOLD_MIN_S * fps or not len(boxes.get(hi - 1)):
        return None
    return {"kind": "freeze_end", "period": "teleop", "applied": True, "first_frame": int(s), "end_frame": int(s), "frames": 0, "seconds": 0.0, "frozen": [int(s), int(hi)],
            "unseen": [int(s), int(hi)], "clock": {"held_value": rs[-1][0], "held_from": int(rs[-1][1])},
            "how": "the picture froze before the buzzer and did not come back: match time without a picture (unseen: no detections used), nothing cut"}


def replay_split(boxes: Boxes, a: int, b: int, o: int, base_from: int) -> int | None:
    """the first frame f in [a, b] from which the picture no longer shows what the replay shows o frames later: the
    median box distance between f .. f + SPLIT_RUN - 1 and the frames o later is over max(SPLIT_PX, 3 x the distance
    on live frames [base_from, a)); None when it stays under that to b"""
    base = [boxes.setdist(f, f + o) for f in range(base_from, a)]
    lim = max(SPLIT_PX, 3 * float(np.median(base))) if base else SPLIT_PX
    d = [boxes.setdist(f, f + o) for f in range(a, b + SPLIT_RUN)]
    for k in range(0, b - a + 1):
        if float(np.median(d[k:k + SPLIT_RUN])) > lim:
            return a + k
    return None


def refine_offset(boxes: Boxes, r: int, s: int, o: int) -> tuple[int, dict]:
    """the offset in o +- REFINE_F whose replayed frames [r, min(r + 60, s + o')) best match the frames o' earlier"""
    cost = {}
    for oo in range(max(1, o - REFINE_F), o + REFINE_F + 1):
        fs = [f for f in range(r, min(r + 60, s + oo)) if boxes.get(f).size or boxes.get(f - oo).size]
        if len(fs) >= 5:
            cost[oo] = float(np.mean([boxes.setdist(f, f - oo) for f in fs]))
    if not cost:
        return o, {"used": False, "why": "fewer than 5 replayed frames with detections"}
    best = min(cost, key=lambda k: (cost[k], abs(k - o)))
    others = sorted(v for k, v in cost.items() if abs(k - best) > 1)
    clear = bool(others) and cost[best] < 0.5 * others[0]
    return (best if clear else o), {"used": clear, "best": int(best), "cost_px": round(cost[best], 2),
                                    "next_px": round(others[0], 2) if others else None,
                                    "clock_offset_cost_px": round(cost.get(o, float("nan")), 2)}


def bar_last_change(ov_frames, ov_cols: dict, r: int) -> int | None:
    """the last frame before r at which any score-bar reading changed"""
    f = np.asarray(ov_frames, np.int64)
    m = f < r
    last = None
    for c in ov_cols.values():
        v = np.asarray(c, float)[m]
        ff = f[m]
        ok = np.isfinite(v)
        v, ff = v[ok], ff[ok]
        ch = np.flatnonzero(np.diff(v) != 0)
        if len(ch):
            x = int(ff[ch[-1] + 1])
            last = x if last is None else max(last, x)
    return last


# ============================================================================ one match
def detect(ov, events: dict, fps: float, det=None) -> dict:
    """The rule (module docstring) on a match's score bar (overlay.csv as a DataFrame) and detections (detections.csv,
    or None): {"rule", "stalls": [...], "cuts": [[s, e], ...], "unseen": [...], "cut_frames", "cut_s", "notes"}"""
    ev = events or {}
    out = {"rule": RULE, "stalls": [], "cuts": [], "unseen": [], "cut_frames": 0, "cut_s": 0.0, "notes": []}
    need = ("match_start", "auto_end", "teleop_start", "match_end")
    if ov is None or not len(ov) or any(ev.get(k) is None for k in need):
        out["notes"].append("no match period or no score bar: nothing to look for")
        return out
    fr = ov["frame"].to_numpy(np.int64)
    tm = ov["timer_s"].to_numpy(float) if "timer_s" in ov else np.full(len(fr), np.nan)
    boxes = Boxes(det) if det is not None else None
    cols = {k: ov[k].to_numpy(float) for k in BAR_FIELDS if k in ov}
    periods = [("auto", int(ev["match_start"]), int(ev["auto_end"])),
               ("teleop", int(ev["teleop_start"]), int(ev["match_end"]))]
    for name, lo, hi in periods:
        short_cuts: list = []   # (first frame of V, r) of the short-rise rewinds cut: their held clock is not a pause
        for rw in find_rewinds(fr, tm, max(0, lo), hi, fps):
            r, o = rw["r"], rw["o_clock"]
            lo_s = max(rw["stuck_from"] + 1, r - o)
            pic: dict = {"source": None}
            if boxes is not None and boxes.by:
                s = freeze_start(boxes, lo_s, r)
                o2, ref = refine_offset(boxes, r, s, o)
                if o2 != o:
                    o = o2
                    lo_s = max(rw["stuck_from"] + 1, r - o)
                    s = max(lo_s, freeze_start(boxes, lo_s, r))
                pic = {"source": "detections.csv", "frozen_from": int(s), "frozen_frames": int(r - s),
                       "offset_refined": ref}
                how = "clock rewind; freeze start and offset from the field camera's detections"
                if rw.get("short_rise") and not (r - s >= HOLD_MIN_S * fps and ref.get("used")):
                    out["notes"].append(f"clock rose to {rw['W']:g} for under {MIN_RUN_F} frames at {r} after "
                                        f"holding {rw['V']:g}: the picture does not show a rewind (frozen {r - s} "
                                        "frames, replay match not clear), not cut")
                    continue
            elif rw.get("short_rise"):
                out["notes"].append(f"clock rose to {rw['W']:g} for under {MIN_RUN_F} frames at {r} and no "
                                    "detections to check the picture: not cut")
                continue
            else:
                lc = bar_last_change(fr, cols, r)
                s = max(lo_s, (lc + 1) if lc is not None else lo_s)
                pic = {"source": "score bar", "bar_last_change": lc}
                how = "clock rewind; freeze start from the score bar's last change (no detections)"
            # the picture may stutter (moving a little, so not unmoved) for a while before it stands still, with the
            # clock already held: the freeze began by the moment the live clock left V, which the replay shows at
            # next_tick (2026oncmp2_qm95: clock held from 1808, picture unmoved only from 2002)
            lim = None if rw.get("next_tick") is None else rw["next_tick"] - o
            if lim is not None and s - lim > HOLD_SLACK_S * fps:
                pic["frozen_from_picture"] = int(s)
                s = max(lo_s, lim)
                how_s = "where the replayed clock leaves the frozen value"
                if boxes is not None and boxes.by:   # within that second: where the picture stops matching the replay
                    s2 = replay_split(boxes, max(lo_s, rw["stuck_from"]), s, o, max(r - o, rw["stuck_from"] - int(fps)))
                    if s2 is not None:
                        s, how_s = s2, ("where the picture stops matching the replay, inside the second before the "
                                        "replayed clock leaves the frozen value")
                pic["frozen_from"] = int(s)
                pic["moved_from_clock"] = f"the clock stood still before the picture did: the freeze starts {how_s}"
            e = s + o
            if rw.get("short_rise"):
                how += "; the resumed (higher) reading shows for under MIN_RUN_F frames, confirmed by the picture"
                short_cuts.append((rw["stuck_from"], r))
            st = {"kind": "stall_rewind", "period": name, "first_frame": int(s), "end_frame": int(e),
                  "frames": int(e - s), "seconds": round((e - s) / fps, 2),
                  "frozen": [int(s), int(r)], "rewind_frame": int(r), "offset_frames": int(o),
                  "replay": [int(r), int(max(r, e))], "how": how,
                  "clock": {"frozen_value": rw["V"], "resumed_value": rw["W"], "frozen_value_from": rw["stuck_from"],
                            "offset_frames": rw["o_clock"], "ticks": rw["ticks"], "spread_frames": rw["spread"],
                            "next_tick": rw.get("next_tick")},
                  "picture": pic}
            if e < r:   # the picture resumed later than it stopped: [e, r) is match time with no picture
                st["unseen"] = [int(e), int(r)]
                out["unseen"].append([int(e), int(r)])
            if e > hi:
                st["note"] = "the cut runs past the period's end: not cut"
                out["notes"].append(f"rewind at {r}: cut {s}-{e} runs past the {name} period (ends {hi}); not cut")
                out["stalls"].append({**st, "applied": False})
                continue
            st["applied"] = True
            out["stalls"].append(st)
            out["cuts"].append([int(s), int(e)])
        for hd in find_holds(fr, tm, max(0, lo), hi, fps):
            if any(a0 <= hd["tick"] < r0 for a0, r0 in short_cuts):
                continue
            D = hd["delay"]
            base = {"kind": "stall_pause" if hd["next"] == hd["V"] - 1 else "freeze_skip", "period": name,
                    "clock": {"held_value": hd["V"], "next_value": hd["next"], "held_from": hd["tick"],
                              "next_tick": hd["next_tick"], "delay_frames": D}}
            if D < HOLD_MIN_S * fps:   # no video time added: a frozen picture that resumed live (or a field stop)
                if hd["next"] != hd["V"] - 1 and boxes is not None and boxes.by:
                    fz = longest_freeze(boxes, hd["tick"], hd["next_tick"] + 1)
                    if fz is not None and fz[1] - fz[0] >= HOLD_MIN_S * fps:
                        out["unseen"].append([int(fz[0]), int(fz[1])])
                        out["stalls"].append({**base, "applied": True, "first_frame": int(fz[0]),
                                              "end_frame": int(fz[0]), "frames": 0, "seconds": 0.0,
                                              "frozen": list(map(int, fz)), "unseen": list(map(int, fz)),
                                              "how": "held clock then a jump down: the picture froze and resumed "
                                                     "live; the frozen frames are match time without a picture "
                                                     "(unseen: no detections used), nothing cut"})
                continue
            if boxes is None or not boxes.by:
                out["notes"].append(f"clock held at {hd['V']:g} from frame {hd['tick']} ({D} frames late) and no "
                                    "detections to check the picture: not cut")
                out["stalls"].append({**base, "applied": False, "note": "no detections"})
                continue
            fz = longest_freeze(boxes, hd["tick"], hd["next_tick"] + 1)
            back = small_replay(boxes, fz, D, fps, hd["next"] != hd["V"] - 1)      # the picture went back less than a second: the clock never rose
            if fz is None or (fz[1] - fz[0] < D - HOLD_SLACK_S * fps and back is None):
                out["notes"].append(f"clock held at {hd['V']:g} from frame {hd['tick']} ({D} frames late) with a "
                                    f"moving picture (frozen {0 if fz is None else fz[1] - fz[0]} frames): a paused "
                                    "clock or a field stop, not cut")
                out["stalls"].append({**base, "applied": False, "frozen": list(fz) if fz else None,
                                      "note": "picture not frozen for the clock's delay"})
                continue
            s, r = fz
            pure = back is None and abs((r - s) - D) <= HOLD_SLACK_S * fps
            o = back["offset"] if back else (r - s) if pure else D
            e = s + o
            st = {**base, "first_frame": int(s), "end_frame": int(e), "frames": int(e - s),
                  "seconds": round((e - s) / fps, 2), "frozen": [int(s), int(r)], "rewind_frame": int(r),
                  "offset_frames": int(o), "replay": [int(r), int(max(r, e))],
                  "how": ("held clock; frozen picture from the field camera's detections, which resumes where it "
                          "stopped (cut = the frozen frames)" if pure else
                          "held clock; the frozen picture resumed earlier than it stopped without a higher reading (under a second, or behind a score bar that "
                          "stood still): the replayed frames match the frames shown before" if back else
                          "held clock; frozen picture from the detections; cut length from the clock's delay"),
                  "picture": {"source": "detections.csv", "frozen_from": int(s), "frozen_frames": int(r - s), **({"replay": back} if back else {})}}
            if e < r:
                st["unseen"] = [int(e), int(r)]
                out["unseen"].append([int(e), int(r)])
            if e > hi:      # as for a rewind
                st["note"] = "the cut runs past the period's end: not cut"
                out["notes"].append(f"clock held at {hd['V']:g} from frame {hd['tick']}: cut {s}-{e} runs past the {name} period (ends {hi}); not cut")
                out["stalls"].append({**st, "applied": False})
                continue
            st["applied"] = True
            out["stalls"].append(st)
            out["cuts"].append([int(s), int(e)])
        end = freeze_to_end(fr, tm, boxes, max(0, lo), hi, fps) if name == "teleop" else None
        if end is not None:
            out["unseen"].append([end["first_frame"], hi])
            out["stalls"].append(end)
    out["stalls"].sort(key=lambda x: x.get("first_frame") or x["clock"].get("held_from") or 0)
    cs = sorted(out["cuts"])
    for (a0, b0), (a1, b1) in zip(cs, cs[1:]):
        if a1 < b0:
            raise ValueError(f"overlapping stall cuts {cs}")
    out["cuts"] = cs
    out["cut_frames"] = int(sum(b - a for a, b in cs))
    out["cut_s"] = round(out["cut_frames"] / fps, 2)
    return out


def clock_check(ov, events: dict, fps: float, cuts=()) -> dict:
    """A check of the result against the clock: per running period, the match frames (cut frames left out) between
    the first tick of the period's first whole second and the last tick, minus the clock seconds between them times
    fps. About 0 (a few frames of reading jitter) when the cuts took out exactly the video time the stalls added;
    positive: video time still added (a stall not found, or a score bar that stood still); negative: match time not
    on the video (a skip) or too much cut. {"auto": frames, "teleop": frames} (None: no ticks)."""
    ev = events or {}
    fm = FrameMap(cuts)
    out = {}
    fr = ov["frame"].to_numpy(np.int64)
    tm = ov["timer_s"].to_numpy(float)
    for name, a, b in (("auto", ev.get("match_start"), ev.get("auto_end")),
                       ("teleop", ev.get("teleop_start"), ev.get("match_end"))):
        if a is None or b is None:
            out[name] = None
            continue
        m = (fr >= max(0, a)) & (fr < b)
        rs = steady_runs(fr[m], tm[m])
        if len(rs) < 3:
            out[name] = None
            continue
        v1, t1 = rs[1][0], rs[1][1]
        vl = rs[-1][0]
        tl = max(x[1] for x in rs if x[0] == vl)
        out[name] = int(round(fm.kept(t1, tl) - (v1 - vl) * fps))
    return out


def freezes(ov, events: dict, fps: float, det, cuts=()) -> list[dict]:
    """Survey only: stretches of FREEZE_MIN_S or more inside the running periods where the field camera's boxes did
    not move (at least FREEZE_MIN_BOXES of them) and the clock stood still, outside the cuts: [{"first", "end", "s"}]"""
    if det is None or not len(det):
        return []
    ev = events or {}
    if any(ev.get(k) is None for k in ("match_start", "auto_end", "teleop_start", "match_end")):
        return []
    boxes = Boxes(det)
    fm = FrameMap(cuts)
    tm = dict(zip(ov["frame"].to_numpy(np.int64).tolist(), ov["timer_s"].to_numpy(float).tolist()))
    out = []
    for lo, hi in ((int(ev["match_start"]), int(ev["auto_end"])), (int(ev["teleop_start"]), int(ev["match_end"]))):
        f = max(lo, 1)
        while f < hi:
            if fm.in_cut(f) or len(boxes.get(f)) < FREEZE_MIN_BOXES or not boxes.unmoved(f, f - 1):
                f += 1
                continue
            g, bad, k = f, 0, f + 1
            while k < hi and not fm.in_cut(k) and bad < STATIC_BREAK:
                if boxes.unmoved(k, k - 1):
                    g, bad = k, 0
                else:
                    bad += 1
                k += 1
            if (g + 1 - f) >= FREEZE_MIN_S * fps:
                vals = {tm.get(x) for x in range(f, g + 1)}
                vals = {v for v in vals if v is not None and np.isfinite(v)}
                out.append({"first": int(f), "end": int(g + 1), "s": round((g + 1 - f) / fps, 2),
                            "clock_values": sorted(vals)})
            f = g + 1
    return out


# ============================================================================ per match, for the stages
_CACHE: dict = {}


def no_picture(entries: list | None) -> list[dict]:
    """match.json "no_picture", entered by hand: stretches of the match in which the camera's fit does not hold, such as a broadcast camera that
    still zooms in when the match starts (2026nytr_qm6). [{"frames": [first, end), "why": ..., "checked_by": ...}]. They stay match time, but
    nothing is measured there: no detections, positions, speeds or attempts of the field camera. "page_note": a finished sentence for the match
    page, in place of picture_note()'s."""
    out = []
    for e in entries or []:
        a, b = (int(x) for x in e["frames"])
        if b <= a or not e.get("why") or not e.get("checked_by"):
            raise ValueError(f"no_picture: frames [first, end), why and checked_by are needed: {e}")
        out.append({"kind": "no_picture", "period": None, "first_frame": a, "end_frame": a, "frames": 0, "seconds": 0.0, "unseen": [a, b], "applied": True,
                    "clock": {}, "how": f"{e['why']} (checked by {e['checked_by']}): match time without a usable picture, nothing cut",
                    **({"page_note": str(e["page_note"])} if e.get("page_note") else {})})
    return out


NOTE_MIN_S = 5.0     # a shorter stretch without a picture gets no sentence on the match page
START_NOTE_MIN_S = 2.0     # ... at the start of a match, where 5 seconds are a quarter of auto (2026brba_sf5m1: 4 s, and the page said nothing)


def picture_note(stall: dict, events: dict, fps: float) -> str:
    """The match page's sentence about a stretch without a usable picture (no_picture), "" for a short one and for the other kinds of stall."""
    if stall.get("kind") != "no_picture" or stall.get("applied") is False:
        return ""
    (a, b), ms = stall["unseen"], events.get("match_start") or 0
    s = (min(b, events.get("match_end") or b) - max(a, ms)) / fps
    if s < (START_NOTE_MIN_S if a <= ms else NOTE_MIN_S):
        return ""
    if stall.get("page_note"):
        return stall["page_note"]
    what = f"did not show the first {round(s)} seconds" if a <= ms else f"did not show a usable picture for {round(s)} seconds"
    return f"The broadcast {what} of this match. What the robots did in that time is not recorded."


def late_start_note(stalls: list[dict], events: dict, fps: float) -> str:
    """The same sentence for a video that begins after the match did (match_start below 0) when no stall reaches back to the start and says it.
    "" where half of auto or more is missing: the page says then that auto was not shown (not_shown.py)."""
    ms = events.get("match_start")
    if ms is None or not START_NOTE_MIN_S <= (s := -ms / fps) < 10.0:
        return ""
    if any(x.get("kind") == "no_picture" and x.get("applied") is not False and x["unseen"][0] <= ms for x in stalls):
        return ""
    return f"The broadcast did not show the first {round(s)} seconds of this match. What the robots did in that time is not recorded."


def for_match(match_id: str, od: Path | None = None) -> dict:
    """The rule's result for a match from its output folder (overlay.csv, overlay_summary.json, detections.csv):
    detect()'s dict plus "applied" (False with FRC_STALL_CUT off, or when the inputs are missing) and "reason".
    Cached per process by the files' sizes and times."""
    import pandas as pd
    from .config import OUT_DIR

    d = Path(od) if od is not None else OUT_DIR / match_id
    if not enabled():
        return {"rule": RULE, "applied": False, "reason": f"{ENV} off", "stalls": [], "cuts": [], "unseen": [],
                "cut_frames": 0, "cut_s": 0.0, "notes": []}
    files = [d / "overlay.csv", d / "overlay_summary.json", d / "detections.csv", d / "match.json"]
    key = (str(d), tuple((p.stat().st_size, p.stat().st_mtime_ns) if p.exists() else None for p in files))
    if key in _CACHE:
        return _CACHE[key]
    if not files[0].exists() or not files[1].exists():
        res = {"rule": RULE, "applied": False, "reason": "no overlay.csv / overlay_summary.json", "stalls": [],
               "cuts": [], "unseen": [], "cut_frames": 0, "cut_s": 0.0, "notes": []}
    else:
        ov = pd.read_csv(files[0], usecols=lambda c: c in ("frame",) + BAR_FIELDS)
        summ = json.loads(files[1].read_text())
        det = pd.read_csv(files[2], usecols=["frame", "x0", "y0", "x1", "y1"]) if files[2].exists() else None
        fps = _fps(summ)
        res = {**detect(ov, summ.get("events"), fps, det), "applied": True, "reason": "", "fps": fps}
        hand = no_picture(json.loads(files[3].read_text()).get("no_picture") if files[3].exists() else None)
        if hand:
            res["stalls"], res["unseen"] = res["stalls"] + hand, sorted(res["unseen"] + [x["unseen"] for x in hand])
            res["notes"] = res["notes"] + [f"frames {x['unseen'][0]} to {x['unseen'][1] - 1}: {x['how']}" for x in hand]
    _CACHE.clear()
    _CACHE[key] = res
    return res


def _fps(summ: dict) -> float:
    """the pipeline's frame rate for the match: frame / t of its latest event (overlay.csv t = frame / FPS)"""
    ev, et = summ.get("events") or {}, summ.get("events_t") or {}
    for k in ("match_end", "teleop_start", "auto_end"):
        f, t = ev.get(k), et.get(k)
        if isinstance(f, (int, float)) and isinstance(t, (int, float)) and t > 0 and f:
            return float(f) / float(t)
    from . import config as cfg
    return float(cfg.FPS)


def frame_map(match_id: str, od: Path | None = None) -> FrameMap:
    """The match's FrameMap (empty when nothing is cut or the rule is off)"""
    res = for_match(match_id, od)
    return FrameMap(res.get("cuts") or [], res.get("unseen") or []) if res.get("applied") else IDENTITY


def frame_map_of(rec: dict | None) -> FrameMap:
    """A FrameMap from a recorded result (meta.json broadcast_stalls or match_window.cuts)"""
    rec = rec or {}
    return FrameMap(rec.get("cuts") or [], rec.get("unseen") or [])


def clean_shift_changes(changes: list | None, fm: FrameMap) -> list:
    """overlay_summary.json shift_changes without the changes read inside a cut (the replay's repeated, flapping
    shift numbers); unchanged when nothing is cut"""
    if fm.empty or not changes:
        return list(changes or [])
    return [c for c in changes if c.get("frame") is None or not bool(fm.in_cut(int(c["frame"])))]


def hold_overlay(ov, fm: FrameMap):
    """overlay.csv rows (DataFrame, one per frame) with every reading in a cut frame replaced by the reading of the
    last frame before the cut: the score bar as it was when the picture froze (counters, arrows, clock, shift)"""
    if fm.empty or not len(ov):
        return ov
    o = ov.copy()
    fr = o["frame"].to_numpy(np.int64)
    src = fm.held(fr)
    if not (src != fr).any():
        return o
    pos = {int(f): i for i, f in enumerate(fr)}
    idx = np.array([pos.get(int(s), i) for i, s in enumerate(src)])
    cols = [c for c in o.columns if c not in ("frame", "t")]
    o[cols] = o[cols].to_numpy(object)[idx] if len(cols) else o[cols]
    for c in cols:   # keep the column types (object round trip)
        try:
            o[c] = o[c].astype(ov[c].dtype)
        except (TypeError, ValueError):
            pass
    return o


# ============================================================================ survey / command
def survey(roots: list[Path]) -> list[dict]:
    """Every match folder under the roots with overlay.csv + overlay_summary.json (read only): one row per match"""
    import pandas as pd

    rows = []
    for root in roots:
        for d in sorted(p for p in Path(root).iterdir() if p.is_dir() and not p.name.startswith(".")):
            if not (d / "overlay.csv").exists() or not (d / "overlay_summary.json").exists():
                continue
            row = {"root": str(root), "match": d.name}
            try:
                summ = json.loads((d / "overlay_summary.json").read_text())
                ov = pd.read_csv(d / "overlay.csv", usecols=lambda c: c in ("frame",) + BAR_FIELDS)
                det = (pd.read_csv(d / "detections.csv", usecols=["frame", "x0", "y0", "x1", "y1"])
                       if (d / "detections.csv").exists() else None)
                fps = _fps(summ)
                res = detect(ov, summ.get("events"), fps, det)
                ev = summ.get("events") or {}
                fz = freezes(ov, ev, fps, det, res["cuts"])
                ck0 = clock_check(ov, ev, fps)
                ck = clock_check(ov, ev, fps, res["cuts"])
                win = ((ev["match_end"] - max(0, ev["match_start"])) / fps
                       if ev.get("match_end") is not None and ev.get("match_start") is not None else None)
                row.update(detections=det is not None, window_s=round(win, 2) if win else None,
                           stalls=sum(1 for x in res["stalls"] if x.get("applied") and x["frames"]),
                           cut_s=res["cut_s"],
                           match_s=round(win - res["cut_s"], 2) if win else None,
                           cuts=";".join(f"{a}-{b}" for a, b in res["cuts"]),
                           detail=json.dumps([{k: s.get(k) for k in ("kind", "applied", "first_frame", "end_frame",
                                                                      "frozen", "offset_frames", "period")}
                                              | {"ticks": len(s["clock"].get("ticks") or []),
                                                 "delay": s["clock"].get("delay_frames"),
                                                 "refined": ((s.get("picture") or {}).get("offset_refined")
                                                             or {}).get("used")}
                                              for s in res["stalls"]]),
                           kinds=";".join(sorted({x["kind"] for x in res["stalls"] if x.get("applied")})),
                           skips=json.dumps([x for nm, a, b in (("auto", ev.get("match_start"), ev.get("auto_end")),
                                                                ("teleop", ev.get("teleop_start"), ev.get("match_end")))
                                             if a is not None and b is not None
                                             for x in skips(ov.frame, ov.timer_s, max(0, a), b, fps)]),
                           unseen=json.dumps(res["unseen"]), freezes=len(fz), freeze_detail=json.dumps(fz),
                           clock_auto_f=ck.get("auto"), clock_teleop_f=ck.get("teleop"),
                           clock_teleop_before_f=ck0.get("teleop"),
                           not_cut=json.dumps([x.get("note") for x in res["stalls"] if not x.get("applied")]),
                           notes="; ".join(res["notes"]))
            except Exception as e:   # noqa: BLE001 - listed, the survey goes on
                row["error"] = f"{type(e).__name__}: {e}"
            rows.append(row)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("survey", help="run the rule read-only over match folders")
    s.add_argument("--root", action="append", required=True, help="a folder of <match>/ output folders (repeatable)")
    s.add_argument("--csv", help="write the rows here")
    ap.add_argument("--match", help="one match (data/out/<match>/): print the rule's result as JSON")
    a = ap.parse_args(argv)
    if a.cmd == "survey":
        import csv
        rows = survey([Path(r) for r in a.root])
        keys = list(dict.fromkeys(k for r in rows for k in r))
        if a.csv:
            with open(a.csv, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=keys)
                w.writeheader()
                w.writerows(rows)
        hit = [r for r in rows if r.get("stalls") or r.get("freezes") or r.get("error")]
        print(f"{len(rows)} matches, {sum(1 for r in rows if r.get('stalls'))} with stalls, "
              f"{sum(1 for r in rows if r.get('freezes'))} with freezes outside them, "
              f"{sum(1 for r in rows if r.get('error'))} errors")
        for r in hit:
            print(f"  {r['match']}: {r.get('stalls')} stalls, cut {r.get('cut_s')} s ({r.get('cuts')}), "
                  f"freezes {r.get('freezes')} {r.get('error', '')}")
        return 0
    if a.match:
        print(json.dumps(for_match(a.match), indent=1, default=str))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
