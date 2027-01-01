"""The match window: published records cover the match only, from the start of autonomous to the final buzzer.

    uv run python -m frc_vision_scout.match_window trim                  # every published match, in place, then the
                                                                         # season files and index.json
    uv run python -m frc_vision_scout.match_window trim --match 2026oncmp2_qm75 [--match ...] [--no-index]
    uv run python -m frc_vision_scout.match_window trim --dry-run --report out.csv   # what would change; write nothing
    FRC_DASH_DIR=<folder> ... trim                                       # a copy of data/dashboard (as the exporter)
    uv run python -m frc_vision_scout.match_window install --from <staged folder> [--match ...] [--dry-run]
        # put exported matches made elsewhere (<staged folder>/<match>/meta.json + frames.json) in data/dashboard,
        # each replacing its published folder whole, then rebuild season.json, season_matches.json and index.json
        # in the same run (--no-index: leave them); --report: per-match CSV and the per-robot changes
    uv run python -m frc_vision_scout.match_window retrim --pretrim <folder of untrimmed copies> [--to <folder>]
        [--match ...] [--dry-run] [--report out.csv] [--no-index]
        # bring published matches trimmed under match_time_v1 to this rule from copies made before any trim (the
        # untrimmed exports they were trimmed from): each copy is trimmed here and replaces its published match when
        # the result differs (in place, then the season files and index.json in the same run), or is written to
        # --to <folder> for install (no index then). A published match that is not its copy trimmed (re-exported
        # since: other tracks or launches) is skipped and listed; re-export it instead.

The rule (RULE, recorded in every trimmed meta.json as "match_window"):
  The window is the score bar's own match: overlay_summary.json events match_start and match_end (overlay.py).
  match_start is the first frame of autonomous (one second before the clock first shows 0:19); match_end is the
  first frame at which the clock shows 0:00 at the end of teleop, i.e. the buzzer. The window is half-open,
  [match_start, match_end), as in robot_summary.csv and the shots and fuel periods, so in video frames:
      first kept frame  = max(match_start, 0)                 (the first video frame when the video starts later)
      last kept frame   = min(match_end, frames) - 1          (the last frame before the buzzer; the last video frame
                                                               if the video ends before the buzzer)
  Frame numbers stay video frames (the page seeks the video by frame and fps): data outside the window is left out,
  nothing is renumbered.
  Cases:
    - match_start or match_end missing (the score bar was not read, or not far enough): no window; the in-place
      command skips the match and lists it, unchanged; the exporter writes it as before with "match_window":
      {"rule", "applied": false, "reason"} and a warning.
    - match_start < 0 (the video starts during autonomous; overlay.py extrapolates the start from the clock): the
      first kept frame is 0. Statistics the pipeline computed over [match_start, match_end) keep those unseen
      seconds (they are match time); per-frame data has nothing before frame 0.
    - match_end beyond the video (bar extrapolated after it leaves the screen, or the video ends early): the last
      kept frame is the last video frame.
    - a replayed match, or a bar read wrongly: the events are those of the analysed video; when they give a match
      length outside MIN_S..MAX_S seconds (the official match is about 163 s; published windows are 154 to 189 s)
      the window is not trusted: skipped and listed, like a missing event.

The score (match_time_v2, 18 Dec 2026): robots, tracks, shooting flags and launches after the buzzer stay out, but
the score bar's fuel count is the match's score whenever the bar showed it. Balls the bar counts after the buzzer
were launched before it (robots and human players are disabled at the buzzer); they are the match's. So:
  - the alliance strip (frames.json alliance_fuel: [counter, robots, human player, unattributed]) keeps every
    in-match value as it is and gains one closing step at the last kept frame carrying the fuel stage's count of
    the bar's final reading; each robot's fuel series (fuel: [estimate, low, high]) gains the same closing step with
    the fuel stage's attribution of those balls, so its last value is the robot's total, range included;
  - the fuel stage reads the bar's counter through its final reading, at most FINAL_MAX_S after the buzzer
    (fuel.load_inputs). Over the 1,830 published matches the last change of the counter after the buzzer came at
    most 5.0 s after it (n = 743 alliance rows with balls after the buzzer; 2026ontor_qm15 blue, which the 5 s read
    of experiment 63 would miss by one frame); FINAL_MAX_S is twice that and shorter than the time the bar stays on
    screen after the buzzer in every published video (at least 10 s). A change after the limit is not taken: it is
    a correction or another screen, not balls in flight; it is recorded as "late_balls" and left out of the
    totals (an untrimmed export whose timelines run past the limit is cut at the limit, exactly, from its series);
  - the tables keep the fuel stage's totals over every ball the bar counted (fuel estimate, range, share, grade:
    the fuel stage's own numbers, nothing "not recomputed" for those balls). Their "post" rows (balls the fuel
    stage placed, by estimated launch time, after the buzzer: an artefact of the lag model, always human-player or
    unattributed balls in the published matches) are folded into the in-match period that runs to the buzzer (the
    last shift, as the bar's own per-period count does) and dropped; their launch fields (launches after the
    buzzer) are dropped as before. A robot's own launches after the buzzer (the fuel stage's 6-frame slack) still
    come off its launch counts, shooting seconds and coasted / shared shares, and its grade is re-derived;
  - the counter never goes down in the strip (the fuel stage keeps the running maximum). A bar final below the
    in-match count (a misread, or a correction downward) gives no closing step; it is recorded ("bar_final").
  Recorded per alliance in meta.match_window.closing: "balls" (closing minus in-match count; 0 = no closing step),
  "in_match", "counter", "source" ("timeline": the fuel stage's per-frame timeline ran past the buzzer, an old
  export; "totals": its tables, a fresh export whose timelines stop with the tracks), "late_balls", "post_balls"
  and "post_period" (the "post" balls folded, and where), the bar's own "bar_in_match", "bar_final" and
  "bar_final_frame" (the first frame after the buzzer that showed meta.final; null when the bar showed it before
  the buzzer) and "bar_final_after_limit" (it rose to it only after the limit);
  and per match "frame" (the closing step's frame; null when no alliance has one), "limit_s" and "bar":
  the bar's clock before the buzzer, so the page can say when it did not see the bar live:
    "last_tick_frame"  the last frame before match_end at which the bar's clock changed (it steps once a second
                       while live), "clock_s" the time it showed there;
    "blind_s"          video seconds from that tick to the buzzer beyond one tick (0 for a live bar; Waterloo
                       qm10: 52 s, the bar froze at 0:53 and showed the final 117 / 439 26 frames after match_end);
    "clock_vs_video_s" the clock's seconds left at that tick minus the video seconds to match_end: about +12 where
                       the recording skips the end of the match (2026onwin qualifications that cut from 0:12 to
                       the final bar), about -5 where a frozen bar showed 0:00 only after its own count (2026onwin
                       playoffs: match_end may then be up to that late), about 0 otherwise;
    "video_after_buzzer_s" video seconds after match_end (negative: the video ends before the buzzer, then nothing
                       after its last frame is read and there is no closing step).
  The score bar's points (red_score / blue_score) also change after the buzzer for reasons other than fuel (fouls,
  the endgame tower, a referee's correction): only the fuel counter is used, so those never enter the strip. A fuel
  counter change after the buzzer within FINAL_MAX_S is taken as balls; one after it, or a fall, is not (above).
  "noteworthy(bar)" says when the page should mark the closing step as not seen live (blind_s over
  BAR_LIVE_GAP_S - 1, |clock_vs_video_s| of 2 s or more, or a video that ends within FINAL_MAX_S of the buzzer).
  A match trimmed under match_time_v1 (which dropped the balls counted after the buzzer from the strip, the series
  and the "post" rows) cannot be repaired from its own files: match_trim leaves it unchanged and says so when the
  fuel stage counted any ball after the buzzer (retrim from the untrimmed copy, or re-export); when it counted
  none and the bar was live to the buzzer, its v1 record means the same as a v2 one and the match is left as it is
  (no new version); otherwise the record alone is brought to v2 (closing 0, the bar note).

What changes (match_trim): frames.json tracks, shooting flags, per-robot and alliance fuel series and launches keep
only the window (tracks_f0 / tracks_f1 become the window's ends), plus the closing step above; the score bar series
("overlay") is kept whole: it is the broadcast's own clock and score, from which the window is found, and the page
labels the video outside the match from it (pre-match, match over). meta.json: heat grids, 10 Hz paths, zone
seconds and the Auto view are recomputed from the trimmed per-frame data with the exporter's own functions; the
fuel tables as above (see trim_tables for what is exact and what is marked "not_recomputed"); meta.exported_at
changes when anything changed (the page and the hosted cache version match files by it). Running it again changes
nothing. dashboard_export.export_match applies the same function to every freshly exported match, so a trimmed old
match and a fresh export come out the same.
Standard library only, plus the exporter (numpy via field_geometry).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

RULE = "match_time_v2"           # v2 (18 Dec 2026): + the closing step (the bar's final fuel count); see the docstring
RULE_V1 = "match_time_v1"        # the first rule: the fuel counted after the buzzer was dropped
FINAL_MAX_S = 10.0               # s after the buzzer: the bar's counter is read through its final reading, no longer
BAR_LIVE_GAP_S = 2.5             # s: a live bar's clock changes once a second; a longer gap before the buzzer is blind
MIN_S, MAX_S = 120.0, 240.0      # plausible match length (s) between match_start and match_end
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
TRACK_KEYS = ("x", "y", "u", "v", "b0", "b1", "b2", "b3", "sp")
GRADE_WIDTH = (0.3, 0.6, 1.0)    # fuel.py GRADE_WIDTH / GRADE_SMALL / GRADE_MIN_BALLS / GRADE_COAST (range_width_v1);
GRADE_SMALL, GRADE_MIN_BALLS, GRADE_COAST = 0.10, 5, 0.3   # tests/test_match_window.py checks they agree
COAST_TEXT = "launcher position estimated (coasted) for "
SPLIT_TEXT = " of its evidence is shared ambiguous launches"
# fields of a fuel "total" row that rest on the range's fractional shares (not published)
RANGE_FIELDS = ("fuel_low", "fuel_high", "share_low", "share_high", "confidence", "confidence_reason")
SCOUT_OF_TOTAL = {"seconds_shooting": "seconds_shooting", "total_fuel_est": "fuel_est", "total_fuel_low": "fuel_low",
                  "total_fuel_high": "fuel_high", "share_of_alliance_fuel": "share", "share_low": "share_low",
                  "share_high": "share_high", "hub_launches_detected": "hub_launches_detected",
                  "wasted_hub_launches": "wasted_hub_launches",
                  "after_buzzer_hub_launches": "after_buzzer_hub_launches", "confidence": "confidence"}


# ============================================================================ the rule
def _int(v) -> int | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or float(v) != int(v):
        return None
    return int(v)


def match_window(events: dict | None, n_frames: int, fps: float | None = None) -> tuple[dict | None, str]:
    """(window, "") or (None, why not). window: {"rule", "match_start", "match_end", "first_frame", "last_frame"}
    with first_frame = max(match_start, 0) and last_frame = min(match_end, n_frames) - 1 (both kept)."""
    ev = events or {}
    ms, me = _int(ev.get("match_start")), _int(ev.get("match_end"))
    if ms is None or me is None:
        miss = [k for k, v in (("match_start", ms), ("match_end", me)) if v is None]
        return None, f"no {' or '.join(miss)} event (score bar not read)"
    if me <= ms:
        return None, f"match_end {me} is not after match_start {ms}"
    if fps:
        length = (me - ms) / fps
        if not MIN_S <= length <= MAX_S:
            return None, f"match length {length:.1f} s is not {MIN_S:.0f} to {MAX_S:.0f} s (events misread or a replay?)"
    first, end = max(0, ms), min(me, int(n_frames))
    if end <= first:
        return None, "the match is not inside the video"
    return {"rule": RULE, "match_start": ms, "match_end": me, "first_frame": first, "last_frame": end - 1}, ""


# ============================================================================ per-frame helpers
def expand(steps_list, n: int) -> list:
    """change points [[frame, value], ...] -> per-frame values (None before the first)"""
    out = [None] * n
    for k, (f, v) in enumerate(steps_list or []):
        end = steps_list[k + 1][0] if k + 1 < len(steps_list) else n
        for i in range(max(0, f), min(end, n)):
            out[i] = v
    return out


def keep_window_steps(steps_list, first: int, last: int, n: int) -> list:
    from .dashboard_export import steps
    vals = expand(steps_list, n)
    for i in range(0, min(first, n)):
        vals[i] = None
    for i in range(last + 1, n):
        vals[i] = None
    return steps(vals)


def value_at(steps_list, f: int):
    """the last non-None value of a step list at or before frame f (a stretch without data keeps the value before
    it, as the fuel stage's counter does), or None"""
    out = None
    for g, v in steps_list or []:
        if g > f:
            break
        if v is not None:
            out = v
    return out


def _beyond(steps_list, last: int) -> bool:
    """True when the series has a value at a frame after last (an export whose timeline runs past the window)"""
    st = [x for x in steps_list or []]
    if not st:
        return False
    end = st[-1][0] - 1 if st[-1][1] is None else 10 ** 9      # the last frame with a value
    while st and st[-1][1] is None:
        st.pop()
    return bool(st) and end > last


def _total_row(rows, **key) -> dict | None:
    return next((r for r in rows or [] if r.get("period") == "total" and all(r.get(k) == v for k, v in key.items())),
                None)


def _ints(xs) -> list | None:
    return [int(x) for x in xs] if all(_int(x) is not None for x in xs) else None


def closing_values(meta: dict, frames: dict, win: dict, lim: int) -> dict:
    """The closing step of each alliance (module docstring): {al: {"in_match": [c, robots, hp, un] at the last kept
    frame, "closing": the fuel stage's count to the bar's final reading, at most frame lim (None if unknown),
    "balls": closing minus in-match counter when positive (else 0: no closing step), "late_balls": balls its
    timeline counted after lim, "source": "timeline" | "totals", "robots": {slot: ([est, low, high] in match,
    [est, low, high] closing)} for every robot with a published series}}. lim = match_end - 1 + FINAL_MAX_S."""
    last = win["last_frame"]
    tabs = meta.get("tables") or {}
    afs, fus = frames.get("alliance_fuel") or {}, frames.get("fuel") or {}
    out = {}
    for al in ("red", "blue"):
        st = afs.get(al) or []
        inm = value_at(st, last)
        late = 0
        if _beyond(st, last):          # an old export: the fuel stage's timeline runs past the buzzer
            src, clo = "timeline", value_at(st, lim)
            end = value_at(st, 10 ** 9)
            if clo is not None and end is not None and end[0] > clo[0]:
                late = int(end[0] - clo[0])
        else:                          # a fresh export: the tables hold the fuel stage's count to its last frame
            t = _total_row(tabs.get("alliance_fuel"), alliance=al) or {}
            src = "totals"
            clo = _ints([t.get("counter_balls"), t.get("robots_est"), t.get("human_player"), t.get("unattributed")])
        robots = {}
        for s in (SLOTS[:3] if al == "red" else SLOTS[3:]):
            rs = fus.get(s) or []
            r_in = value_at(rs, last)
            if not rs or r_in is None:
                continue                # no series published (a robot whose numbers are withheld, or none at all)
            if _beyond(rs, last):
                r_clo = value_at(rs, lim)
            else:
                t = _total_row(tabs.get("robot_fuel"), slot=s) or {}
                r_clo = None if t.get("withheld") else _ints([t.get("fuel_est"), t.get("fuel_low"), t.get("fuel_high")])
            if r_clo is not None:
                robots[s] = (list(r_in), list(r_clo))
        balls = int(clo[0] - inm[0]) if inm is not None and clo is not None and clo[0] > inm[0] else 0
        out[al] = {"in_match": list(inm) if inm is not None else None, "closing": list(clo) if clo is not None else None,
                   "balls": balls, "late_balls": late, "source": src, "robots": robots}
    return out


def bar_notes(meta: dict, frames: dict, win: dict, fps: float | None, lim: int) -> tuple[dict, dict]:
    """(match note, {al: bar facts}) from the score bar's own series (frames.json overlay, kept whole): the bar's
    clock before the buzzer (module docstring: last_tick_frame, clock_s, blind_s, clock_vs_video_s) and, per alliance,
    the bar's fuel at the last kept frame, its final reading (meta.final) and the first frame after the buzzer at
    which it showed it."""
    ov = frames.get("overlay") or {}
    me, last = win["match_end"], win["last_frame"]
    tick, prev = None, None
    for f, v in ov.get("timer_s") or []:
        if f >= me:
            break
        if v is not None and v != prev:
            tick = (f, v)
        if v is not None:
            prev = v
    n = int(frames.get("frames") or meta.get("frames") or 0)
    note = {"last_tick_frame": None, "clock_s": None, "blind_s": None, "clock_vs_video_s": None,
            "video_after_buzzer_s": round((n - me) / fps, 1) if fps else None}
    if tick and fps:
        gap = (me - tick[0]) / fps
        note.update(last_tick_frame=int(tick[0]), clock_s=tick[1], blind_s=round(max(0.0, gap - 1.0), 1),
                    clock_vs_video_s=round(tick[1] - gap, 1) if isinstance(tick[1], (int, float)) else None)
    fin = meta.get("final") or {}
    facts = {}
    for al in ("red", "blue"):
        bar = ov.get(f"{al}_fuel") or []
        b_in, b_fin = value_at(bar, last), _int(fin.get(f"{al}_fuel"))
        ff = next((f for f, v in bar if f >= me and v is not None and b_fin is not None and v == b_fin), None)
        facts[al] = {"bar_in_match": b_in, "bar_final": b_fin, "bar_final_frame": ff,
                     "bar_final_after_limit": bool(ff is not None and ff > lim and b_in is not None and b_fin > b_in)}
    return note, facts


def with_closing(steps_list, first: int, last: int, n: int, value) -> list:
    """keep_window_steps, with value at the last kept frame (the closing step)"""
    from .dashboard_export import steps
    vals = expand(steps_list, n)
    for i in range(0, min(first, n)):
        vals[i] = None
    for i in range(last + 1, n):
        vals[i] = None
    if value is not None and 0 <= last < n:
        vals[last] = list(value)
    return steps(vals)


def pipeline_fps(meta: dict) -> float | None:
    """frames per second of the pipeline's own clock (cfg.FPS when the fuel stage ran): frame / t of the latest
    event (overlay.csv t = frame / FPS, rounded to ms). The exporter's meta fps can differ (video header)."""
    ev, et = meta.get("events") or {}, meta.get("events_t") or {}
    for k in ("match_end", "teleop_start", "auto_end"):
        f, t = _int(ev.get(k)), et.get(k)
        if f and isinstance(t, (int, float)) and t > 0:
            return f / t
    return meta.get("fps")


# ============================================================================ fuel launch evidence (fuel.contributions)
def _alliance_of(src: str) -> str:
    if src.startswith("HP_") or src.startswith("HUBX_"):
        return src.split("_")[1]
    return "red" if src[:1] == "R" else "blue"


def contributions(launches: list[dict], f0: int, f1: int, false_slots: set) -> list[tuple]:
    """fuel.contributions() with the best-estimate settings (candidates split, human-player launches as detected,
    low-precision robots' launches false when the estimate says so), from published launch rows, in the same order:
    [(src, weight, launch_frame, coasted, split), ...]"""
    rows = []
    for r in launches:
        lf = r.get("launch_frame")
        if (r.get("target") != "own_hub" or r.get("unassigned_reason") == "robots_disabled" or lf is None
                or not f0 <= lf <= f1):
            continue
        coasted = r.get("launcher_status") == "coasted"
        if r.get("slot"):
            rows.append((r["slot"], 1.0, lf, coasted, False))
            continue
        best = r.get("best_slot")
        if not best or best.startswith("HUBX"):
            continue
        al = _alliance_of(best)
        cands = [c for c in str(r.get("candidates") or "").split(";") if c and _alliance_of(c) == al]
        if r.get("unassigned_reason") == "human_player" and len(cands) <= 1:
            rows.append(("HP", 1.0, lf, False, False))
            continue
        k = len(cands)
        for c in cands:
            if c.startswith("HUBX"):
                continue
            rows.append(("HP" if c.startswith("HP_") else c, 1.0 / k, lf,
                         coasted or r.get("unassigned_reason") == "coasted", True))
    return [r for r in rows if r[0] not in false_slots]


def _fsum(xs: list[float]) -> float:
    """sum as pandas / numpy sum it (pairwise), so rounding matches the fuel stage's numbers"""
    if not xs:
        return 0.0
    import numpy as np
    return float(np.sum(np.asarray(xs, dtype=float)))


def coast_split(C: list[tuple], slot: str, f_end: int) -> tuple[float, float, float]:
    """(coasted share, shared weight, shared share) of a robot's launch evidence with launch frame < f_end"""
    cc = [c for c in C if c[0] == slot and c[2] < f_end]
    w = _fsum([c[1] for c in cc])
    if w <= 0:
        return 0.0, 0.0, 0.0
    sh = _fsum([c[1] for c in cc if c[4]])
    return _fsum([c[1] for c in cc if c[3]]) / w, sh, sh / w


# ============================================================================ grade (fuel.confidence, range_width_v1)
def grade_letter(est: int, low: int, high: int, coast: float, lowprec: bool, counted: int) -> str:
    small = max(GRADE_SMALL * counted, GRADE_MIN_BALLS)
    rel = (high - low) / max(est, small)
    g = "A" if rel <= GRADE_WIDTH[0] else "B" if rel <= GRADE_WIDTH[1] else "C" if rel <= GRADE_WIDTH[2] else "D"
    if g == "A" and coast >= GRADE_COAST:
        g = "B"
    return "D" if lowprec else g


def reason_with(reason: str, coast: float, split: float) -> str:
    """the grade reason with its coasted and shared-evidence clauses for new shares (fuel.confidence's wording and
    order: ..., coasted >= 20%, shared >= 20%, range ...)"""
    parts = [p for p in str(reason).split("; ") if not p.startswith(COAST_TEXT) and not p.endswith(SPLIT_TEXT)]
    add = []
    if coast >= 0.2:
        add.append(f"{COAST_TEXT}{coast:.0%} of its launches")
    if split >= 0.2:
        add.append(f"{split:.0%}{SPLIT_TEXT}")
    i = next((k for k, p in enumerate(parts) if p.startswith("range ")), len(parts))
    return "; ".join(parts[:i] + add + parts[i:])


def range_clause(est: int, low: int, high: int, counted: int) -> str:
    """fuel.confidence's range clause (its last part) for a graded estimate"""
    width = high - low
    small = max(GRADE_SMALL * counted, GRADE_MIN_BALLS)
    rel = width / max(est, small)
    if est >= small:
        return f"range {low}-{high} is {width} balls wide, {rel:.0%} of the estimate"
    return (f"range {low}-{high} is {width} balls wide; a small scorer, so judged against a tenth of the alliance's "
            f"{counted} balls")


def with_range(reason: str, clause: str) -> str:
    """the reason with its range clause (and the small-scorer note that follows it) replaced"""
    parts = [p for p in str(reason).split("; ") if not p.startswith(("range ", "a small scorer, so judged"))]
    return "; ".join(parts + [clause])


# ============================================================================ tables
def _seconds(sh: str, old, k_post: int, f0: int, f1: int, fps: float) -> float | None:
    """a robot's seconds shooting without k_post flagged frames after the buzzer, exact or None. old = the fuel
    stage's round(k / fps, 1) over its frames f0..f1; k = the flags in the published string over max(0, f0)..f1,
    plus up to -f0 unseen frames when the track starts before the video (only then can k be ambiguous)."""
    if not isinstance(old, (int, float)) or not fps:
        return None
    k_vis = sh[max(0, f0):f1 + 1].count("1")
    ks = [k for k in range(k_vis, k_vis + max(0, -f0) + 1) if round(k / fps, 1) == old]
    new = {round((k - k_post) / fps, 1) for k in ks}
    return new.pop() if len(new) == 1 else None


def trim_tables(meta: dict, frames: dict, win: dict, nr: list, cl: dict | None = None,
                folded: dict | None = None) -> dict:
    """meta["tables"] under the rule (module docstring). cl: closing_values(); folded (out): {alliance: {"period",
    "balls"}}, the "post" balls added to an in-match period. robot_fuel / alliance_fuel "total" rows (and the scouting
    summary, which copies them):
      balls    fuel_est, fuel_low, fuel_high, alliance_counted, share and its range, the alliance's counter / robots /
               human-player / unattributed balls: the fuel stage's, over every ball the bar counted to its final
               reading, as published (nothing comes off). Only where the fuel stage's timeline counted balls after
               FINAL_MAX_S (late_balls, an old export) are they its series at the limit (exact); that robot's grade
               and reason and the alliance's human-player / unattributed low / high are then listed in nr.
      launches hub_launches_detected and after_buzzer_hub_launches (minus the robot's own-hub launches at or after
               match_end, from frames.json); seconds_shooting (shooting flags); coasted_launcher_frac and
               hub_launches_shared (launch evidence, fuel.contributions); end_frame; and the grade and its reason,
               re-derived for the new coasted / shared shares (grade method range_width_v1 only).
    "post" rows (balls by estimated launch time after the buzzer, and launches after it): their balls are added to
    the period row that ends at match_end (the last shift), whose share, grade and reason follow; their launch
    fields are not; then they are dropped. With no period ending at match_end (shifts not read) the balls stay in
    the totals only. Rows of robots that did not play or whose numbers are withheld are left as they are."""
    cl = cl or {}
    folded = {} if folded is None else folded
    tables = {k: [dict(r) for r in v] for k, v in (meta.get("tables") or {}).items()}
    me, ms = win["match_end"], win["match_start"]
    tr_f0, tr_f1 = frames.get("tracks_f0"), frames.get("tracks_f1")
    f0 = min(ms, tr_f0) if isinstance(tr_f0, int) else ms        # the fuel stage's first frame (tracks.csv)
    f1 = tr_f1 if isinstance(tr_f1, int) else me - 1
    fps = pipeline_fps(meta)
    F = (frames.get("launches") or {}).get("fields") or []
    launches = [dict(zip(F, r)) for r in (frames.get("launches") or {}).get("rows") or []]
    false_slots = set(meta.get("launches_false_slots") or [])
    C = contributions(launches, f0, f1, false_slots)
    shoot = frames.get("shooting") or {}
    fm = (meta.get("fuel_method") or {}).get("grade")
    lowprec = set(meta.get("low_precision_slots") or [])
    late = {al: bool((cl.get(al) or {}).get("late_balls")) for al in ("red", "blue")}

    rf = tables.get("robot_fuel")
    end_period = {}
    if rf:
        post = {r.get("slot"): r for r in rf if r.get("period") == "post"}
        endp = {r.get("slot"): r for r in rf if r.get("period") not in ("post", "total") and r.get("end_frame") == me}
        for r in endp.values():
            end_period.setdefault(r.get("alliance") or _alliance_of(str(r.get("slot"))), r.get("period"))
        for t in rf:
            s = t.get("slot")
            if t.get("fuel_not_known") and isinstance(t.get("end_frame"), int) and t["end_frame"] > me:
                t["end_frame"] = me                # no fuel to cut, but its period ends with the match all the same
            if t.get("period") != "total" or t.get("withheld") or t.get("absent") or t.get("fuel_est") is None:
                continue
            al = t.get("alliance") or _alliance_of(str(s))
            c = cl.get(al) or {}
            if late[al]:          # the totals as the fuel stage's series show them at the limit
                rc = (c.get("robots") or {}).get(s)
                if rc and c.get("closing"):
                    t["fuel_est"], t["fuel_low"], t["fuel_high"] = rc[1]
                    t["alliance_counted"] = c["closing"][0]
                    tot = t["alliance_counted"]
                    t["share_low"] = round(t["fuel_low"] / tot, 3) if tot else 0.0
                    t["share_high"] = round(t["fuel_high"] / tot, 3) if tot else 0.0
                nr.append({"table": "robot_fuel", "row": f"{s} total", "fields": ["confidence", "confidence_reason"],
                           "why": f"{c.get('late_balls')} ball(s) counted more than {FINAL_MAX_S:.0f} s after the "
                                  f"buzzer for {al} are left out: the grade is not re-derived for the cut range"})
            if isinstance(t.get("end_frame"), int) and t["end_frame"] > me:
                t["end_frame"] = me
            tot = t.get("alliance_counted") or 0
            t["share"] = round(t["fuel_est"] / tot, 3) if tot else 0.0
            ph = sum(1 for r in launches if r.get("slot") == s and r.get("target") == "own_hub"
                     and r.get("unassigned_reason") != "robots_disabled" and r.get("launch_frame") is not None
                     and me <= r["launch_frame"] <= f1)
            if ph:
                t["hub_launches_detected"] -= ph
                if isinstance(t.get("after_buzzer_hub_launches"), int):   # launch + lag after the bar stops counting
                    t["after_buzzer_hub_launches"] = max(0, t["after_buzzer_hub_launches"] - ph)
            k_post = shoot.get(s, "")[me:f1 + 1].count("1") if shoot.get(s) else 0
            if k_post:
                v = _seconds(shoot[s], t.get("seconds_shooting"), k_post, f0, f1, fps)
                if v is None:
                    nr.append({"table": "robot_fuel", "row": f"{s} total", "fields": ["seconds_shooting"],
                               "why": "shooting seconds before the first video frame are not in the published flags"})
                else:
                    t["seconds_shooting"] = v
            coast_new = split_new = None
            if any(c_[0] == s and c_[2] >= me for c_ in C):
                c_old, sh_old, _ = coast_split(C, s, f1 + 1)
                if (round(c_old, 2) == t.get("coasted_launcher_frac")
                        and round(sh_old, 1) == t.get("hub_launches_shared")):
                    coast_new, sh_new, split_new = coast_split(C, s, me)
                    t["coasted_launcher_frac"], t["hub_launches_shared"] = round(coast_new, 2), round(sh_new, 1)
                else:
                    nr.append({"table": "robot_fuel", "row": f"{s} total",
                               "fields": ["coasted_launcher_frac", "hub_launches_shared"],
                               "why": "the published launch rows do not reproduce the fuel stage's shares"})
            if coast_new is None or late[al]:   # nothing after the buzzer changed the grade's inputs (or listed)
                continue
            old_g = t.get("confidence")
            if fm != "range_width_v1" or old_g == "-":
                if fm != "range_width_v1" and old_g != "-":
                    nr.append({"table": "robot_fuel", "row": f"{s} total", "fields": ["confidence", "confidence_reason"],
                               "why": "older grade method: not re-derived"})
                continue
            args = (t["fuel_est"], t["fuel_low"], t["fuel_high"])
            if grade_letter(*args, c_old, s in lowprec, tot) != old_g:
                nr.append({"table": "robot_fuel", "row": f"{s} total", "fields": ["confidence", "confidence_reason"],
                           "why": "the published grade is not reproduced from the published numbers"})
                continue
            t["confidence"] = grade_letter(*args, coast_new, s in lowprec, tot)
            t["confidence_reason"] = reason_with(t.get("confidence_reason") or "", coast_new, split_new)
        # the balls of the "post" rows go to the period that ends at the buzzer
        for s, p in post.items():
            add = {k: p[k] for k in ("fuel_est", "fuel_low", "fuel_high", "alliance_counted")
                   if isinstance(p.get(k), (int, float)) and not isinstance(p.get(k), bool) and p[k]}
            e, al = endp.get(s), p.get("alliance") or _alliance_of(str(s))
            if not add or p.get("withheld") or p.get("absent"):
                continue
            if e is None or e.get("withheld") or e.get("absent") or late[al]:
                if e is not None and late[al]:
                    nr.append({"table": "robot_fuel", "row": f"{s} {e.get('period')}",
                               "fields": ["fuel_est", "fuel_low", "fuel_high", "alliance_counted", "share"],
                               "why": "balls after the limit: the period's share of them is not known"})
                continue
            for k, v in add.items():
                e[k] = (e.get(k) or 0) + v
            tot = e.get("alliance_counted") or 0
            for k, kk in (("share", "fuel_est"), ("share_low", "fuel_low"), ("share_high", "fuel_high")):
                if k in e:
                    e[k] = round((e.get(kk) or 0) / tot, 3) if tot else 0.0
            _regrade_period(e, C, lowprec, fm, nr)
        tables["robot_fuel"] = [r for r in rf if r.get("period") != "post"]
        # the scouting summary copies the total rows
        tot_rows = {r.get("slot"): r for r in tables["robot_fuel"] if r.get("period") == "total"}
        for r in tables.get("scouting_summary") or []:
            t = tot_rows.get(r.get("slot"))
            if not t or r.get("withheld") or t.get("withheld") or r.get("total_fuel_est") is None:
                continue
            for k, tk in SCOUT_OF_TOTAL.items():
                if k in r and tk in t:
                    r[k] = t[tk]
    af = tables.get("alliance_fuel")
    if af:
        post = {r.get("alliance"): r for r in af if r.get("period") == "post"}
        lohi = ("human_player_low", "human_player_high", "unattributed_low", "unattributed_high")
        for t in af:
            al = t.get("alliance")
            c = cl.get(al) or {}
            if t.get("period") != "total" or not late.get(al) or not c.get("closing"):
                continue
            for k, v in zip(("counter_balls", "robots_est", "human_player", "unattributed"), c["closing"]):
                t[k] = v
            nr.append({"table": "alliance_fuel", "row": f"{al} total", "fields": list(lohi),
                       "why": f"{c.get('late_balls')} ball(s) counted more than {FINAL_MAX_S:.0f} s after the buzzer "
                              "are left out; the low / high over the fuel stage's alternative assumptions are not "
                              "published for the cut count"})
        for al, p in post.items():
            balls = p.get("counter_balls") or 0
            name = end_period.get(al)
            e = next((r for r in af if r.get("alliance") == al and r.get("period") == name), None) if name else None
            if not balls:
                continue
            folded[al] = {"period": name if e is not None and not late.get(al) else None, "balls": int(balls)}
            if e is None or late.get(al):
                continue
            for k in ("counter_balls", "robots_est", "human_player", "unattributed", "robots_in_doubt") + lohi:
                if isinstance(e.get(k), (int, float)) and isinstance(p.get(k), (int, float)):
                    e[k] += p[k]
        tables["alliance_fuel"] = [r for r in af if r.get("period") != "post"]
    return tables


def _regrade_period(e: dict, C: list, lowprec: set, fm, nr: list) -> None:
    """a period row's grade and reason after balls were added to it (fuel.confidence, range_width_v1)"""
    s, g = e.get("slot"), e.get("confidence")
    est, low, high, tot = e.get("fuel_est"), e.get("fuel_low"), e.get("fuel_high"), e.get("alliance_counted") or 0
    if g is None or None in (est, low, high):
        return
    if fm != "range_width_v1":
        nr.append({"table": "robot_fuel", "row": f"{s} {e.get('period')}", "fields": ["confidence", "confidence_reason"],
                   "why": "older grade method: not re-derived"})
        return
    if g == "-":
        if est == 0:
            e["confidence_reason"] = "no hub shooting detected" + (
                f"; range 0-{high} allows for launches the software did not see" if high > 0 else "")
        else:
            nr.append({"table": "robot_fuel", "row": f"{s} {e.get('period')}",
                       "fields": ["confidence", "confidence_reason"],
                       "why": "an ungraded period gained balls: not re-graded"})
        return
    a, b = e.get("start_frame"), e.get("end_frame")
    cc = [c for c in C if c[0] == s and isinstance(a, int) and isinstance(b, int) and a <= c[2] < b]
    w = _fsum([c[1] for c in cc])
    coast = _fsum([c[1] for c in cc if c[3]]) / w if w > 0 else 0.0
    if round(coast, 2) != e.get("coasted_launcher_frac"):
        nr.append({"table": "robot_fuel", "row": f"{s} {e.get('period')}", "fields": ["confidence", "confidence_reason"],
                   "why": "the published launch rows do not reproduce the period's coasted share"})
        return
    e["confidence"] = grade_letter(est, low, high, coast, s in lowprec, tot)
    e["confidence_reason"] = with_range(e.get("confidence_reason") or "", range_clause(est, low, high, tot))


# ============================================================================ one match
def _decode(frames: dict, n: int) -> tuple[dict, dict, dict]:
    """per-frame track arrays (length n) from frames.json: per[s][k], status[s] (seen by any camera, else estimated: dashboard_export.seen_codes), zone[s]"""
    from . import dashboard_export as E

    f0 = frames.get("tracks_f0") or 0
    per = {s: {k: [None] * n for k in TRACK_KEYS} for s in SLOTS}
    status = {s: ["-"] * n for s in SLOTS}
    zone = {s: ["-"] * n for s in SLOTS}
    for s in SLOTS:
        t = (frames.get("tracks") or {}).get(s) or {}
        pos = t.get("pos_state") or ""
        for i, c in enumerate(E.seen_codes(pos) if len(pos) == len(t.get("status") or "") else t.get("status") or ""):
            f = f0 + i
            if 0 <= f < n:
                status[s][f] = c
                zone[s][f] = (t.get("zone") or "")[i] if i < len(t.get("zone") or "") else "-"
                for k in TRACK_KEYS:
                    a = t.get(k)
                    if a is not None and i < len(a):
                        per[s][k][f] = a[i]
    return per, status, zone


V_ONLY_KEYS = ("pos_view", "pos_vbox")   # one entry per "v" of pos_state (dashboard_export.views_fields), not per frame


def slice_track(t: dict, a: int, b: int) -> dict:
    """One slot's frames.json track arrays kept for indexes a..b-1 (frame - tracks_f0). Per-frame arrays are sliced;
    pos_view / pos_vbox (one entry per "v" of pos_state) keep the entries of the v frames kept."""
    out = {k: (v[a:b] if b > a else v[:0]) for k, v in t.items() if k not in V_ONLY_KEYS}
    ps = t.get("pos_state")
    if isinstance(ps, str):
        k0 = ps[:max(a, 0)].count("v")
        k1 = k0 + (ps[a:b].count("v") if b > a else 0)
        for k in V_ONLY_KEYS:
            if k in t:
                out[k] = t[k][k0:k1]
    return out


REMOVED = ("track_frames_before", "track_frames_after", "launches_before", "launches_after", "hub_launches_after", "shooting_frames_before",
           "shooting_frames_after")      # what match_trim counts


def match_trim(meta: dict, frames: dict) -> tuple[dict, dict, dict]:
    """(meta, frames, info) with only the match window kept (see the module docstring). Inputs are not changed.
    info: {"applied": bool, "reason", "changed": bool, "removed": {...}, "not_recomputed": [...]}"""
    from . import dashboard_export as E

    n = int(frames.get("frames") or meta.get("frames") or 0)
    win, why = match_window(meta.get("events"), n, pipeline_fps(meta))
    if win is None:
        return meta, frames, {"applied": False, "reason": why, "changed": False}
    first, last, me = win["first_frame"], win["last_frame"], win["match_end"]
    prev = meta.get("match_window") or {}
    if prev.get("rule") == RULE_V1 and prev.get("applied", True):
        return _from_v1(meta, frames, win)
    again = prev.get("rule") == RULE and prev.get("applied", True)    # trimmed under this rule before
    if again and (meta.get("partial") or (meta.get("not_shown") or {}).get("periods")):
        # not_shown.apply came after that trim: built again here, auto, zone time and the fuel series would be back as if they had been seen
        return meta, frames, {"applied": True, "reason": "", "changed": False, "window": win, "not_recomputed": [], "closing": prev.get("closing"),
                              "bar": prev.get("bar"), "removed": dict.fromkeys(REMOVED, 0)}
    lim = _limit(meta, win)
    cl = {} if again else closing_values(meta, frames, win, lim)
    fr = dict(frames)
    removed = dict.fromkeys(REMOVED, 0)
    # ---- tracks: keep first..last
    f0, f1 = frames.get("tracks_f0"), frames.get("tracks_f1")
    tracks = frames.get("tracks") or {}
    has_tracks = any(len((t or {}).get("status") or "") for t in tracks.values())
    if isinstance(f0, int) and isinstance(f1, int):
        lo, hi = max(first, f0), min(last, f1)
        if has_tracks:
            removed["track_frames_before"] = max(0, min(lo, f1 + 1) - f0)
            removed["track_frames_after"] = max(0, f1 - max(hi, f0 - 1))
            a, b = lo - f0, hi - f0 + 1
            fr["tracks"] = {s: slice_track(t or {}, a, b) for s, t in tracks.items()}
        fr["tracks_f0"], fr["tracks_f1"] = lo, hi
    # ---- shooting flags: "-" (no data) outside the window
    if frames.get("shooting"):
        sh = {}
        for s, v in frames["shooting"].items():
            removed["shooting_frames_before"] += v[:first].count("1")
            removed["shooting_frames_after"] += v[last + 1:].count("1")
            sh[s] = "-" * min(first, len(v)) + v[first:last + 1] + "-" * max(0, len(v) - last - 1)
        fr["shooting"] = sh
    # ---- fuel series (counter time), with the closing step at the last kept frame
    step = {al: c for al, c in cl.items() if c["balls"] > 0}
    rstep = {s: v[1] for c in step.values() for s, v in c["robots"].items() if v[1] != v[0]}
    if frames.get("fuel"):
        fr["fuel"] = {s: with_closing(v, first, last, n, rstep.get(s)) for s, v in frames["fuel"].items()}
    if frames.get("alliance_fuel"):
        fr["alliance_fuel"] = {a: with_closing(v, first, last, n, (step.get(a) or {}).get("closing"))
                               for a, v in frames["alliance_fuel"].items()}
    # ---- launches
    if frames.get("launches"):
        F = frames["launches"]["fields"]
        i_lf = F.index("launch_frame") if "launch_frame" in F else None
        keep = []
        for r in frames["launches"]["rows"]:
            lf = r[i_lf] if i_lf is not None else None
            if lf is not None and lf < first:
                removed["launches_before"] += 1
            elif lf is not None and lf > last:
                removed["launches_after"] += 1
                d = dict(zip(F, r))
                removed["hub_launches_after"] += d.get("target") == "own_hub"
            else:
                keep.append(r)
        fr["launches"] = {**frames["launches"], "rows": keep}

    # ---- meta
    m = dict(meta)
    nr: list = []
    folded: dict = {}
    m["tables"] = trim_tables(meta, frames, win, nr, cl, folded)
    if isinstance(fr.get("tracks_f0"), int):
        m["track_frames"] = [fr["tracks_f0"], fr["tracks_f1"]]
    if m.get("tba") and m["tba"].get("periods"):
        # the fuel stage's launch-time count per period (alliance_fuel): the total, and the period "post" balls joined
        cnt = {(r.get("alliance"), r.get("period")): r.get("counter_balls")
               for r in m["tables"].get("alliance_fuel") or []}
        per = {f.get("period") for f in folded.values() if f.get("period")}
        rows = []
        for r in m["tba"]["periods"]:
            p = r.get("period")
            if p == "total" or p in per:
                r = {**r, **{al: {**(r.get(al) or {}), "launch": cnt.get((al, p))} for al in ("red", "blue")
                             if (al, p) in cnt and (p == "total" or (folded.get(al) or {}).get("period") == p)}}
            rows.append(r)
        m["tba"] = {**m["tba"], "periods": rows}
    ovd = {k: expand(v, n) for k, v in (frames.get("overlay") or {}).items() if k in ("phase", "shift_num")}
    fps, ev = meta.get("fps"), meta.get("events") or {}
    robots = {s: dict(r) for s, r in (meta.get("robots") or {}).items()}
    # broadcast stalls (stalls.py; meta broadcast_stalls from the export): cut frames are not match time
    from . import stalls as ST

    cut = ST.frame_map_of(meta.get("broadcast_stalls"))
    if has_tracks:
        per, status, zone = _decode(fr, n)
        period = E.period_of_frames(ovd, n)
        if not cut.empty:
            period = [None if cut.in_cut(f) else p for f, p in enumerate(period)]
        for s in SLOTS:
            if s in robots:
                robots[s].update(E.robot_window_stats(per[s], status[s], zone[s], period, win["match_start"], me,
                                                      fps, n, cut))
        auto = E.auto_section(per, status, zone, {s: (robots.get(s) or {}).get("alliance") or E_alliance(s)
                                                 for s in SLOTS},
                              {s: (robots.get(s) or {}).get("team") for s in SLOTS}, fr.get("shooting"),
                              fr.get("launches"), m["tables"], ovd, ev, fps, n,
                              set(meta.get("launches_false_slots") or []), cut)
        if auto is not None:
            for s in SLOTS:
                if (robots.get(s) or {}).get("doubtful") and s in (auto.get("robots") or {}):
                    auto["robots"][s] = {"slot": s, "team": robots[s].get("team"), "alliance": robots[s].get("alliance"),
                                         "has_track": False, "doubtful": True}
        m["auto"] = auto
    else:   # no track arrays published (older exports): keep the meta sections, cut the paths at the window
        for s, r in robots.items():
            p = r.get("path")
            if not p or not isinstance(p.get("f0"), int):
                continue
            k0 = max(0, -(-(first - p["f0"]) // p["step"]))
            k1 = min(len(p["x"]), (last - p["f0"]) // p["step"] + 1)
            r["path"] = {**p, "f0": p["f0"] + k0 * p["step"], "x": p["x"][k0:k1], "y": p["y"][k0:k1],
                         "status": p["status"][k0:k1]}
        nr.append({"table": "robots", "row": "all", "fields": ["heat", "zone_seconds_by_period", "auto"],
                   "why": "frames.json has no track arrays (an older export): kept as published"})
    m["robots"] = robots
    if again:
        for k, v in (prev.get("removed") or {}).items():
            removed[k] = removed.get(k, 0) + v
        seen = {json.dumps(x, sort_keys=True) for x in nr}
        nr = nr + [x for x in prev.get("not_recomputed") or [] if json.dumps(x, sort_keys=True) not in seen]
        closing, bar = prev.get("closing"), prev.get("bar")
    else:
        bar, facts = bar_notes(meta, frames, win, pipeline_fps(meta) or meta.get("fps"), lim)
        closing = closing_record(cl, facts, folded, last)
    m["match_window"] = {**win, "applied": True, "removed": removed, "not_recomputed": nr, "closing": closing,
                         "bar": bar}
    if not cut.empty:   # the frames inside the window that are not match time, and the match's length without them
        pf = pipeline_fps(meta) or meta.get("fps")
        m["match_window"].update(cuts=[list(c) for c in cut.cuts], cut_rule=(meta.get("broadcast_stalls") or {}).get("rule"),
                                 match_frames=cut.kept(first, last + 1),
                                 match_s=round(cut.kept(first, last + 1) / pf, 2) if pf else None)
    changed = _body(m) != _body(meta) or json.dumps(fr, sort_keys=True) != json.dumps(frames, sort_keys=True)
    if changed:
        m["exported_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    else:
        m, fr = meta, frames
    return m, fr, {"applied": True, "reason": "", "changed": changed, "window": win, "removed": removed,
                   "not_recomputed": nr, "closing": closing, "bar": bar}


def _limit(meta: dict, win: dict) -> int:
    """the last frame at which the bar's counter is taken: match_end - 1 + FINAL_MAX_S (pipeline frames)"""
    fps = pipeline_fps(meta) or meta.get("fps") or 30.0
    n = int(meta.get("frames") or 0)
    lim = win["match_end"] - 1 + int(round(FINAL_MAX_S * fps))
    return min(lim, n - 1) if n > 0 else lim         # nothing is read after the last video frame


def closing_record(cl: dict, facts: dict, folded: dict, last: int) -> dict:
    """meta.match_window["closing"]: per alliance what the closing step carries (module docstring)"""
    out = {"frame": last if any(c.get("balls") for c in cl.values()) else None, "limit_s": FINAL_MAX_S}
    for al in ("red", "blue"):
        c, b, f = cl.get(al) or {}, facts.get(al) or {}, folded.get(al) or {}
        inm = (c.get("in_match") or [None])[0]
        out[al] = {"balls": c.get("balls", 0), "in_match": inm,
                   "counter": inm + c["balls"] if inm is not None and c.get("balls") else inm,
                   "source": c.get("source"), "late_balls": c.get("late_balls", 0),
                   "post_balls": f.get("balls", 0), "post_period": f.get("period"), **b}
    return out


def noteworthy(bar: dict | None) -> bool:
    """True when the bar was not seen live to the buzzer (blind longer than BAR_LIVE_GAP_S), the video and the clock
    disagree by 2 s or more (the recording skips the end of the match, or the bar's 0:00 came late), or the video
    ends less than FINAL_MAX_S after the buzzer (the bar's final reading may not be in it)"""
    b = bar or {}
    va = b.get("video_after_buzzer_s")
    return bool((b.get("blind_s") or 0) > BAR_LIVE_GAP_S - 1.0 or abs(b.get("clock_vs_video_s") or 0) >= 2.0
                or (va is not None and va < FINAL_MAX_S))


def _from_v1(meta: dict, frames: dict, win: dict) -> tuple[dict, dict, dict]:
    """match_trim of a match trimmed under match_time_v1 (module docstring): left unchanged, and said so, when the
    fuel stage counted balls after the buzzer (v1 dropped them); unchanged when it counted none and the bar was live
    to the buzzer (the v1 record means the same); else the record alone is brought to this rule."""
    prev = meta["match_window"]
    lim = _limit(meta, win)
    cl = closing_values(meta, frames, win, lim)
    bar, facts = bar_notes(meta, frames, win, pipeline_fps(meta) or meta.get("fps"), lim)
    v1 = sorted({str(x.get("row", ""))[:1] for x in prev.get("not_recomputed") or []
                 if "counted after the buzzer" in str(x.get("why"))})
    lost = {al: c["balls"] for al, c in cl.items() if c["balls"]}
    for al in ("red", "blue"):
        if al[0].upper() in v1:
            lost.setdefault(al, None)
    base = {"window": win, "removed": prev.get("removed"), "not_recomputed": prev.get("not_recomputed") or []}
    if lost:
        what = ", ".join(f"{al}{'' if n is None else f' {n}'}" for al, n in sorted(lost.items()))
        return meta, frames, {**base, "applied": False, "changed": False, "v1_dropped": lost,
                              "reason": f"trimmed under {RULE_V1}, which left out the balls the score bar counted after "
                                        f"the buzzer ({what}): repair it from its untrimmed copy (retrim --pretrim) "
                                        "or re-export it"}
    if not noteworthy(bar):
        return meta, frames, {**base, "applied": True, "reason": "", "changed": False, "v1_equivalent": True}
    m = dict(meta)
    m["match_window"] = {**prev, "rule": RULE, "closing": closing_record(cl, facts, {}, win["last_frame"]),
                         "bar": bar}
    m["exported_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return m, frames, {**base, "applied": True, "reason": "", "changed": True, "upgraded_from_v1": True,
                       "closing": m["match_window"]["closing"], "bar": bar}


def E_alliance(s: str) -> str:
    return "red" if s[0] == "R" else "blue"


def _body(meta: dict) -> str:
    return json.dumps({k: v for k, v in meta.items() if k != "exported_at"}, sort_keys=True)


def not_applied(meta: dict, why: str) -> dict:
    """meta for a match the rule cannot window (exporter): the reason recorded and a warning"""
    return {**meta, "match_window": {"rule": RULE, "applied": False, "reason": why},
            "warnings": list(meta.get("warnings") or []) + [f"not limited to the match window: {why}"]}


# ============================================================================ the command
def _dash_dir() -> Path:
    from .dashboard_export import DASH_DIR
    return DASH_DIR


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def compare(old: dict, new: dict) -> list[dict]:
    """per-robot changes of the published numbers (scouting summary, robot summary), for the report"""
    out = []
    def by(m, name):
        return {r.get("slot"): r for r in (m.get("tables") or {}).get(name) or []}
    for name in ("scouting_summary", "robot_summary"):
        a, b = by(old, name), by(new, name)
        for s in SLOTS:
            ra, rb = a.get(s) or {}, b.get(s) or {}
            for k in sorted(set(ra) | set(rb)):
                va, vb = ra.get(k), rb.get(k)
                if va != vb:
                    out.append({"match": old.get("id"), "slot": s, "team": (old.get("robots") or {}).get(s, {}).get("team"),
                                "table": name, "field": k, "before": va, "after": vb,
                                "delta": (vb - va) if _num(va) is not None and _num(vb) is not None else None})
    return out


def trim_one(mid: str, dry_run: bool = False) -> dict:
    from .dashboard_export import swap_in, write_json
    d = _dash_dir() / mid
    meta = json.loads((d / "meta.json").read_text())
    frames = json.loads((d / "frames.json").read_text())
    m, fr, info = match_trim(meta, frames)
    rep = {"match": mid, "event": meta.get("event_key"), "applied": info["applied"], "reason": info.get("reason", ""),
           "changed": info.get("changed", False)}
    if info["applied"]:
        fps = meta.get("fps") or 30.0
        w, rm = info["window"], info["removed"]
        rep.update(first_frame=w["first_frame"], last_frame=w["last_frame"], match_start=w["match_start"],
                   match_end=w["match_end"], fps=fps,
                   s_before=round(rm["track_frames_before"] / fps, 2), s_after=round(rm["track_frames_after"] / fps, 2),
                   **rm, not_recomputed=len(info["not_recomputed"]),
                   not_recomputed_fields=";".join(sorted({f"{x['table']}:{x['row']}:{','.join(x['fields'])}"
                                                          for x in info["not_recomputed"]})))
        rep["robot_changes"] = compare(meta, m)
        if info["changed"] and not dry_run:
            tmp = d.parent / f".{mid}.trim-{os.getpid()}"
            if tmp.exists():
                shutil.rmtree(tmp)
            tmp.mkdir()
            write_json(tmp / "frames.json", fr)
            write_json(tmp / "meta.json", m)
            swap_in(tmp, d)
    return rep


def install_one(mid: str, src: Path, dry_run: bool = False) -> dict:
    """one staged match (src/<mid>/meta.json + frames.json, written by dashboard_export.export_match elsewhere) in
    place of the published folder: the window rule is applied again (a staged export is already within it, so
    nothing changes; an older one is trimmed here) and the two files replace the published folder whole. Not
    installed: a v1 match that lost its late fuel, and a match without a window over a published one that has it"""
    from .dashboard_export import swap_in, write_json
    s = Path(src) / mid
    meta = json.loads((s / "meta.json").read_text())
    frames = json.loads((s / "frames.json").read_text())
    if meta.get("id") != mid:
        raise ValueError(f"{s / 'meta.json'} is match {meta.get('id')!r}, not {mid}")
    m, fr, info = match_trim(meta, frames)
    d = _dash_dir() / mid
    old = json.loads((d / "meta.json").read_text()) if (d / "meta.json").is_file() else None
    pub = (old or {}).get("match_window") or {}
    if not info["applied"] and (info.get("v1_dropped") or pub.get("rule") and pub.get("applied", True)):
        return {"match": mid, "event": m.get("event_key"), "applied": False, "reason": info.get("reason", ""), "changed": False}
    teams = lambda x: ";".join(f"{k}:{(v or {}).get('team')}" for k, v in sorted((x.get("robots") or {}).items()))
    rep = {"match": mid, "event": m.get("event_key"), "applied": True, "reason": "", "changed": True,
           "replaces_published": old is not None, "window_applied": info["applied"],
           "trimmed_on_install": info.get("changed", False), "exported_at": m.get("exported_at"),
           "teams_before": teams(old) if old else "", "teams_after": teams(m),
           "robot_changes": compare(old, m) if old else []}
    if not dry_run:
        d.parent.mkdir(parents=True, exist_ok=True)
        tmp = d.parent / f".{mid}.install-{os.getpid()}"
        if tmp.exists():
            shutil.rmtree(tmp)
        tmp.mkdir()
        write_json(tmp / "frames.json", fr)
        write_json(tmp / "meta.json", m)
        swap_in(tmp, d)
    return rep


FRAME_KEYS_SAME = ("frames", "tracks_f0", "tracks_f1", "tracks", "shooting", "launches", "overlay")


def _teams(m: dict) -> dict:
    return {s: (r or {}).get("team") for s, r in (m.get("robots") or {}).items()}


def _write_match(d: Path, meta: dict, frames: dict, tag: str) -> None:
    from .dashboard_export import swap_in, write_json
    d.parent.mkdir(parents=True, exist_ok=True)
    tmp = d.parent / f".{d.name}.{tag}-{os.getpid()}"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    write_json(tmp / "frames.json", frames)
    write_json(tmp / "meta.json", meta)
    swap_in(tmp, d)


def retrim_one(mid: str, pre: Path, to: Path | None = None, dry_run: bool = False) -> dict:
    """one published match brought to this rule from its untrimmed copy (pre/<mid>/meta.json + frames.json): the
    copy is trimmed here; when the published match is that copy trimmed (the same tracks, shooting flags, launches,
    score bar, teams and events within the window) and its files differ from the result in more than a v1 record
    that means the same, the result is written to the published folder (or to <to>/<mid>/)."""
    s = Path(pre) / mid
    meta = json.loads((s / "meta.json").read_text())
    frames = json.loads((s / "frames.json").read_text())
    if meta.get("id") != mid:
        raise ValueError(f"{s / 'meta.json'} is match {meta.get('id')!r}, not {mid}")
    rep = {"match": mid, "event": meta.get("event_key"), "applied": False, "reason": "", "changed": False}
    d = _dash_dir() / mid
    if not (d / "meta.json").is_file() or not (d / "frames.json").is_file():
        return {**rep, "reason": "not published"}
    pub_m = json.loads((d / "meta.json").read_text())
    pub_f = json.loads((d / "frames.json").read_text())
    m, fr, info = match_trim(meta, frames)
    if not info["applied"]:
        return {**rep, "reason": info.get("reason", "")}
    diff = [k for k in FRAME_KEYS_SAME if json.dumps(pub_f.get(k), sort_keys=True) != json.dumps(fr.get(k), sort_keys=True)]
    diff += [k for k, f in (("teams", _teams), ("events", lambda x: x.get("events"))) if f(pub_m) != f(m)]
    if diff:
        return {**rep, "reason": f"the published match is not this copy trimmed ({', '.join(diff)} differ): "
                                 "re-export it"}
    _, _, pinfo = match_trim(pub_m, pub_f)
    rep.update(applied=True, published_rule=(pub_m.get("match_window") or {}).get("rule"))
    c = info.get("closing") or {}
    for al in ("red", "blue"):
        rep[f"{al}_balls"] = (c.get(al) or {}).get("balls")
        rep[f"{al}_post_balls"] = (c.get(al) or {}).get("post_balls")
    rep["blind_s"] = (info.get("bar") or {}).get("blind_s")
    rep["clock_vs_video_s"] = (info.get("bar") or {}).get("clock_vs_video_s")
    if pinfo.get("applied") and not pinfo.get("changed"):
        return {**rep, "reason": "unchanged (" + ("a v1 record that means the same" if pinfo.get("v1_equivalent")
                                                 else "already this rule") + ")"}
    rep.update(changed=True, robot_changes=compare(pub_m, m))
    if not dry_run:
        _write_match((Path(to) / mid) if to else d, m, fr, "retrim")
    return rep


def _retrim_worker(args):
    mid, pre, to, dry = args
    try:
        return retrim_one(mid, pre, to, dry)
    except Exception as e:  # noqa: BLE001 - listed; nothing is written for it
        return {"match": mid, "applied": False, "reason": f"error {type(e).__name__}: {e}", "changed": False}


def _install_worker(args):
    mid, src, dry = args
    try:
        return install_one(mid, src, dry)
    except Exception as e:  # noqa: BLE001 - listed; the published folder is left as it was
        return {"match": mid, "applied": False, "reason": f"error {type(e).__name__}: {e}", "changed": False}


def _worker(args):
    mid, dry = args
    try:
        return trim_one(mid, dry)
    except Exception as e:  # noqa: BLE001 - one bad match must not stop the run; it is listed
        return {"match": mid, "applied": False, "reason": f"error {type(e).__name__}: {e}", "changed": False}


def main(argv=None) -> int:
    from .config import event_excluded
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trim", help="keep only the match window in published matches (in place)")
    t.add_argument("--match", action="append", help="match id (repeatable); default: every published match")
    t.add_argument("--dry-run", action="store_true", help="compute and report; write nothing")
    t.add_argument("--workers", type=int, default=1, help="processes (default 1)")
    t.add_argument("--report", help="write a per-match CSV here (and <name>_robots.csv: per-robot changes)")
    t.add_argument("--no-index", action="store_true", help="do not rebuild season.json, season_matches.json, index.json")
    i = sub.add_parser("install", help="put staged exported matches in the published folder (replacing them whole), "
                                       "then rebuild the season files and index.json")
    i.add_argument("--from", dest="src", required=True, help="folder of <match>/meta.json + frames.json")
    i.add_argument("--match", action="append", help="match id (repeatable); default: every match in --from")
    i.add_argument("--dry-run", action="store_true", help="compare and report; write nothing")
    i.add_argument("--report", help="write a per-match CSV here (and <name>_robots.csv: per-robot changes)")
    i.add_argument("--no-index", action="store_true", help="do not rebuild season.json, season_matches.json, index.json")
    r = sub.add_parser("retrim", help="bring published matches to this rule from their untrimmed copies (in place, "
                                      "then the season files and index.json; or into --to <folder>)")
    r.add_argument("--pretrim", required=True, help="folder of untrimmed <match>/meta.json + frames.json")
    r.add_argument("--to", help="write the changed matches here (for install) instead of the published folder")
    r.add_argument("--match", action="append", help="match id (repeatable); default: every published match with a copy")
    r.add_argument("--dry-run", action="store_true", help="compute and report; write nothing")
    r.add_argument("--workers", type=int, default=1, help="processes (default 1)")
    r.add_argument("--report", help="write a per-match CSV here (and <name>_robots.csv: per-robot changes)")
    r.add_argument("--no-index", action="store_true", help="do not rebuild season.json, season_matches.json, index.json")
    a = ap.parse_args(argv)
    dd = _dash_dir()
    pre = Path(a.pretrim) if a.cmd == "retrim" else None
    if a.cmd == "retrim":
        if pre.resolve() == dd.resolve():
            ap.error("--pretrim is the published folder itself")
        if a.to and Path(a.to).resolve() == pre.resolve():
            ap.error("--to is the --pretrim folder: the untrimmed copies would be replaced")
        if a.to and Path(a.to).resolve() == dd.resolve():
            ap.error("--to is the published folder: leave --to out to write there and rebuild the index")
        listed = lambda q: not q.name.startswith(".") and (q / "meta.json").is_file() and (q / "frames.json").is_file()
        ids = a.match or sorted(q.name for q in pre.iterdir() if listed(q) and listed(dd / q.name))
        missing = [m for m in ids if not listed(pre / m)]
        if missing:
            ap.error(f"not in {pre}: {', '.join(missing)}")
    elif a.cmd == "install":
        root = Path(a.src)
        if root.resolve() == dd.resolve():
            ap.error("--from is the published folder itself")
        listed = lambda q: not q.name.startswith(".") and (q / "meta.json").is_file() and (q / "frames.json").is_file()
        ids = a.match or sorted(q.name for q in root.iterdir() if listed(q))
        missing = [m for m in ids if not listed(root / m)]
        if missing:
            ap.error(f"not in {root}: {', '.join(missing)}")
    else:
        ids = a.match or sorted(p.name for p in dd.iterdir() if not p.name.startswith(".") and
                                (p / "meta.json").is_file() and (p / "frames.json").is_file())
    todo, left = [], []
    for mid in ids:
        try:
            ek = json.loads(({"install": root if a.cmd == "install" else None, "retrim": pre}.get(a.cmd) or dd)
                            .joinpath(mid, "meta.json").read_text()).get("event_key")
        except (OSError, json.JSONDecodeError):
            ek = None
        (left if event_excluded(ek) else todo).append(mid)
    if left:
        print(f"left as they are: {len(left)} matches of offseason events")
    if a.cmd == "install":
        reps = [_install_worker((m, root, a.dry_run)) for m in todo]
        skipped = [r for r in reps if not r.get("applied")]
        print(f"{len(reps)} matches: {len(reps) - len(skipped)} {'would be installed' if a.dry_run else 'installed'} "
              f"({sum(1 for r in reps if r.get('replaces_published'))} replacing a published match, "
              f"{sum(1 for r in reps if r.get('teams_before') and r['teams_before'] != r['teams_after'])} with other "
              f"teams), {len(skipped)} not")
    elif a.cmd == "retrim":
        jobs = [(m, pre, Path(a.to) if a.to else None, a.dry_run) for m in todo]
        if a.workers > 1:
            with ProcessPoolExecutor(max_workers=a.workers) as ex:
                reps = list(ex.map(_retrim_worker, jobs, chunksize=4))
        else:
            reps = [_retrim_worker(j) for j in jobs]
        skipped = [r for r in reps if not r.get("applied")]
        ch = sum(1 for r in reps if r.get("changed"))
        print(f"{len(reps)} matches: {ch} {'would change' if a.dry_run else 'written'}"
              f"{f' to {a.to}' if a.to else ''}, {sum(1 for r in reps if r.get('applied') and not r.get('changed'))} "
              f"unchanged, {len(skipped)} skipped")
    else:
        jobs = [(m, a.dry_run) for m in todo]
        if a.workers > 1:
            with ProcessPoolExecutor(max_workers=a.workers) as ex:
                reps = list(ex.map(_worker, jobs, chunksize=4))
        else:
            reps = [_worker(j) for j in jobs]
        changed = sum(1 for r in reps if r.get("changed"))
        skipped = [r for r in reps if not r.get("applied")]
        print(f"{len(reps)} matches: {changed} {'would change' if a.dry_run else 'trimmed'}, "
              f"{sum(1 for r in reps if r.get('applied') and not r.get('changed'))} already within the window, "
              f"{len(skipped)} skipped")
    for r in skipped:
        print(f"  skipped {r['match']}: {r['reason']}")
    if a.report:
        rp = Path(a.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rows = [{k: v for k, v in r.items() if k != "robot_changes"} for r in reps]
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with rp.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
        ch = [c for r in reps for c in r.get("robot_changes") or []]
        with rp.with_name(rp.stem + "_robots.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["match", "slot", "team", "table", "field", "before", "after", "delta"])
            w.writeheader()
            w.writerows(ch)
        print(f"report: {rp} ({len(rows)} matches), {rp.with_name(rp.stem + '_robots.csv').name} ({len(ch)} changes)")
    if not a.dry_run and not a.no_index and not (a.cmd == "retrim" and a.to):
        from .dashboard_export import write_index
        idx = write_index()
        print(f"index: {len(idx['matches'])} matches, {len(idx['teams'])} teams; season "
              f"{(idx.get('season') or {}).get('version')}, season_matches {(idx.get('season_matches') or {}).get('version')}")
    return 1 if any(str(r.get("reason", "")).startswith("error") for r in reps) or a.cmd == "install" and skipped else 0


if __name__ == "__main__":
    sys.exit(main())
