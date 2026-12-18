"""Fill the gaps in a real match's score-bar clock, as the simulated bar draws it.

A job's bar values (job["overlay"]["read"]) are what the pipeline read off the real match's bar: lists of
[source frame, value], each value holding until the next entry. Where the reader got no clock for a while (the bar
was covered, the video froze, the export ends early), the last value holds, and the simulated bar shows a clock
standing still: Waterloo qm10 at 0:53 for its last 53 s, McMaster qm47 at 0:02 through the transition, at 1:02 and
0:48 for 12-13 s each, and at 0:03 for its last 3 s.

The clock, as the pipeline's reader describes it (frc_vision_scout.overlay.derive_phases) and these jobs' readings
show: 0:20 before the match, 0:20 -> 0:00 in autonomous, 0:00 for a frame and then a static 2:20 in the transition,
2:20 -> 0:00 in teleop (2:19 first shows one second after teleop starts), then 0:00. Within a gap:

  - from the reading before the gap, the clock counts down at real time (one second every fps frames), to zero or
    the period's end;
  - from the reading after the gap, it counts back up the same way, to the period's start value (0:20 auto, 2:20
    teleop);
  - where the two overlap the larger is shown, so the clock never goes up within a period and meets both readings;
  - outside the running periods the bar's static values (0:20 before, 2:20 in the transition, or the 0:00 auto
    ended on, 0:00 after).
A gap is a stretch of more than 1.5 s without a new reading, or the end of the readings before the match's end.

The shift counter and its countdown follow the teleop clock T in every frame that has readings (tba.py's
BAR_SHIFT_S, 10 / 25 / 25 / 25 / 25 / 30 s): shift 1 while T > 130 (countdown T - 130), shift 2 while T > 105
(T - 105), 3 while T > 80, 4 while T > 55, 5 while T > 30, then 6 (countdown T). They are filled from the filled clock
where the clock was filled, when the job's own readings agree with that rule; the hub arrows swap at the start of
each of shifts 2-5 and are both on in shift 6. Readings that exist are never changed.

    fill(job) -> record     changes job["overlay"]["read"] in place; the record lists what was filled
"""
from __future__ import annotations

import bisect
import math

AUTO_S, TELEOP_S = 20, 140          # the clock's start values: 0:20 autonomous, 2:20 teleop
SHIFT_S = (10, 25, 25, 25, 25, 30)  # the bar's teleop shifts 1-6 (frc_vision_scout.tba.BAR_SHIFT_S)
SHIFT_ENDS = [TELEOP_S - sum(SHIFT_S[:k + 1]) for k in range(len(SHIFT_S))]   # T at which shift k+1 ends: 130, 105, 80, 55, 30, 0


def shift_of(T: int) -> tuple[int, int]:
    """The bar's shift number and countdown at teleop clock T (seconds left)."""
    for k, end in enumerate(SHIFT_ENDS):
        if T > end or k == len(SHIFT_S) - 1:
            return k + 1, T - end
    raise AssertionError


def _at(series, f):
    i = bisect.bisect_right([e[0] for e in series], f) - 1
    return series[i][1] if i >= 0 else None


def _period(ev: dict, f: int) -> str:
    if f < ev["match_start"]:
        return "pre"
    if f < ev["auto_end"]:
        return "auto"
    if f < ev["teleop_start"]:
        return "transition"
    if f <= ev["match_end"]:
        return "teleop"
    return "post"


def _clock(ev, fps, f, a, b):
    """The filled clock at source frame f between reading a = (frame, value) and the next reading b (or None)."""
    p = _period(ev, f)
    if p == "pre":
        return AUTO_S
    if p == "post":
        return 0
    if p == "transition":                                # 0:00 for a moment, then a static 2:20: either is right
        return 0 if a is not None and a[1] == 0 and f < ev["auto_end"] + 3 else TELEOP_S
    start = AUTO_S if p == "auto" else TELEOP_S
    p_end = ev["auto_end"] if p == "auto" else ev["match_end"]
    a_in = a is not None and _period(ev, a[0]) == p
    b_in = b is not None and _period(ev, b[0]) == p
    top = a[1] if a_in else start
    down = a[1] - (f - a[0]) // fps if a_in else None
    up = min(start, b[1] + math.ceil((b[0] - f) / fps)) if b_in else None
    if down is None and up is None:                       # no reading in this period on either side: the events' clock
        return min(start, max(0, math.ceil((p_end - f) / fps)))
    cands = [v for v in (down, up) if v is not None]
    return int(max(0, min(top, max(cands))))


def fill(job: dict) -> dict | None:
    """Fill the gaps in job["overlay"]["read"]'s clock (and shift counter and arrows, when their rule holds) over the
    job's source frames. Returns the record of what was filled, or None when the job has no clock readings."""
    ov = job.get("overlay") or {}
    rd, ev = ov.get("read") or {}, ov.get("events") or {}
    tm = rd.get("timer_s")
    if not tm or not ev or not all(ev.get(k) is not None for k in ("match_start", "auto_end", "teleop_start", "match_end")):
        return None
    fps = int(round(float(job["fps"])))
    src = job["source_frames"]
    lo, hi = src[0], src[-1]
    # filled value per frame, frame by frame between consecutive readings (a None entry ends a reading too)
    filled, gaps = {}, []
    ents = [e for e in tm]
    for k, (fa, va) in enumerate(ents):
        if va is None:
            continue
        nxt = ents[k + 1] if k + 1 < len(ents) else None
        b = (nxt[0], nxt[1]) if nxt is not None and nxt[1] is not None else None
        f_end = min(nxt[0] - 1 if nxt is not None else hi, hi)
        if nxt is not None and nxt[0] - fa <= 1.5 * fps:   # another entry a second later, give or take a frame: no gap
            continue
        diff = []
        for f in range(max(fa, lo), f_end + 1):
            v = _clock(ev, fps, f, (fa, int(va)), b and (b[0], int(b[1])))
            if v != va:
                filled[f] = v
                diff.append(f)
        if diff:
            gaps.append(dict(last_reading=[fa, int(va)], next_reading=list(b) if b else None,
                             interval_s=round(((b[0] if b else f_end + 1) - fa) / fps, 2),
                             filled_source_frames=[diff[0], diff[-1]], frames_changed=len(diff)))
    if not filled:
        return dict(gaps=[], frames_changed=0, shift="nothing to fill")
    _apply(tm, filled)
    rec = dict(rule="clock_fill.py: count down from the reading before a gap and back up from the reading after it at "
                    f"{fps} frames a second, larger of the two, never rising within a period",
               gaps=gaps, frames_changed=len(filled),
               tail_filled=bool(gaps and gaps[-1]["next_reading"] is None and gaps[-1]["filled_source_frames"][1] == hi))
    rec["shift"] = _fill_shift(rd, ev, fps, filled, lo, hi)
    return rec


def _apply(series: list, values: dict) -> None:
    """Insert change points for the per-frame values (frame -> value) into a [frame, value] series, keeping its
    other entries. At the end of each filled run the original value is put back if it differs."""
    if not values:
        return
    fs = sorted(values)
    add = []
    for f in fs:
        prev = values[f - 1] if f - 1 in values else _at(series, f - 1)
        if values[f] != prev:
            add.append([f, values[f]])
        if f + 1 not in values:                          # the run ends: the series' own value resumes
            after = _at(series, f + 1)
            if after != values[f] and not any(e[0] == f + 1 for e in series):
                add.append([f + 1, after])
    series.extend(add)
    series.sort(key=lambda e: e[0])


def _fill_shift(rd: dict, ev: dict, fps: int, clock: dict, lo: int, hi: int) -> str:
    sn, st, sto = rd.get("shift_num"), rd.get("shift_timer_s"), rd.get("shift_total")
    if not sn or not st or all(e[1] is None for e in sn):
        return "left as read: the bar shows no shift counter"
    tm = rd["timer_s"]
    # does the rule hold where the job has readings? (frames with a real clock, shift and countdown, not filled)
    ok = bad = 0
    for f in range(max(lo, ev["teleop_start"]), min(hi, ev["match_end"]) + 1, 7):
        if f in clock:
            continue
        T, n, w = _at(tm, f), _at(sn, f), _at(st, f)
        if T is None or n is None or w is None or T >= TELEOP_S:
            continue
        ok += (n, w) == shift_of(int(T))
        bad += (n, w) != shift_of(int(T))
    if ok + bad < 50 or ok < 0.95 * (ok + bad):
        return f"left as read: the shift rule holds on only {ok} of {ok + bad} read frames"
    nums, timers = {}, {}
    for f, T in clock.items():
        if _period(ev, f) != "teleop":
            continue
        n, w = shift_of(int(T))
        if _at(sn, f) != n:
            nums[f] = n
        if _at(st, f) != w:
            timers[f] = w
    starts = sorted(f for f in nums if (nums[f - 1] if f - 1 in nums else _at(sn, f - 1)) != nums[f])
    _apply(sn, nums)
    _apply(st, timers)
    # the arrows: at each new shift inside a filled stretch, swap (shifts 2-5) or both on (shift 6), unless the arrow
    # has a reading of its own in that stretch
    arrows = 0
    for al in ("red", "blue"):
        ar = rd.get(f"{al}_arrow")
        if ar is None:
            continue
        read_at = [e[0] for e in ar]
        for f in starts:
            n = _at(sn, f)
            run0 = f
            while run0 - 1 in clock:
                run0 -= 1
            if any(run0 <= g <= f for g in read_at):
                continue
            cur = _at(ar, f)
            want = 1 if n == len(SHIFT_S) else (0 if cur else 1)
            if n >= 2 and want != cur:
                ar.append([f, want])
                ar.sort(key=lambda e: e[0])
                arrows += 1
    return (f"filled by the shift rule ({ok} of {ok + bad} read frames follow it): {len(nums)} frames' counter, "
            f"{len(timers)} frames' countdown, new shifts at source frames {starts}, {arrows} arrow changes")
