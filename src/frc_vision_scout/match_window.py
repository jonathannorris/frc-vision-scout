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

What changes (match_trim): frames.json tracks, shooting flags, per-robot and alliance fuel series and launches keep
only the window (tracks_f0 / tracks_f1 become the window's ends); the score bar series ("overlay") is kept whole:
it is the broadcast's own clock and score, from which the window is found, and the page labels the video outside
the match from it (pre-match, match over). meta.json: heat grids, 10 Hz paths, zone seconds and the Auto view are
recomputed from the trimmed per-frame data with the exporter's own functions; the fuel tables lose their "post"
rows (balls by estimated launch time after the buzzer) and their "total" rows, the scouting summary and the
alliance totals are recomputed without them (see trim_tables for what is exact and what is marked
"not_recomputed"); meta.exported_at changes when anything changed (the page and the hosted cache version match
files by it). Running it again changes nothing. dashboard_export.export_match applies the same function to every
freshly exported match, so a trimmed old match and a fresh export come out the same.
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

RULE = "match_time_v1"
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


def trim_tables(meta: dict, frames: dict, win: dict, nr: list) -> dict:
    """meta["tables"] without what lies after the buzzer. robot_fuel / alliance_fuel: "post" rows dropped; "total"
    rows (and the scouting summary, which copies them) recomputed:
      exact   fuel_est, alliance_counted, share (sums of the in-window periods); hub_launches_detected and
              after_buzzer_hub_launches (minus the robot's own-hub launches at or after match_end, from frames.json);
              seconds_shooting (shooting flags); coasted_launcher_frac and hub_launches_shared (launch evidence,
              fuel.contributions); end_frame; alliance counter / robots / human-player / unattributed balls.
      exact when no ball was counted after the buzzer for that alliance (the fuel stage's counter did not rise at or
              after match_end): the range (fuel_low / fuel_high, share_low / share_high), which is then unchanged,
              and the grade and its reason, re-derived for the new coasted / shared shares (grade method
              range_width_v1 only).
      otherwise the field keeps its published value and is listed in nr (meta.match_window.not_recomputed): the
              range's per-ball fractions are not published, so the part of it that fell after the buzzer is unknown.
    Rows of robots that did not play or whose numbers are withheld are left as they are."""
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
    # balls counted after the buzzer, per alliance (fuel stage counter: alliance timeline column 0)
    rose = {}
    for al in ("red", "blue"):
        vals = expand(((frames.get("alliance_fuel") or {}).get(al)) or [], max(frames.get("frames") or 0, f1 + 1))
        at_end = next((v for v in reversed(vals[:f1 + 1]) if v is not None), None)
        before = next((v for v in reversed(vals[:max(0, me)]) if v is not None), None)
        rose[al] = None if at_end is None or before is None else at_end[0] - before[0]
    fm = (meta.get("fuel_method") or {}).get("grade")

    rf = tables.get("robot_fuel")
    if rf:
        post = {r.get("slot"): r for r in rf if r.get("period") == "post"}
        for t in rf:
            s = t.get("slot")
            if t.get("period") != "total" or t.get("withheld") or t.get("absent") or t.get("fuel_est") is None:
                continue
            p, al = post.get(s) or {}, t.get("alliance") or _alliance_of(str(s))
            if p.get("fuel_est"):
                t["fuel_est"] -= p["fuel_est"]
            if p.get("alliance_counted"):
                t["alliance_counted"] -= p["alliance_counted"]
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
            if any(c[0] == s and c[2] >= me for c in C):
                c_old, sh_old, _ = coast_split(C, s, f1 + 1)
                if (round(c_old, 2) == t.get("coasted_launcher_frac")
                        and round(sh_old, 1) == t.get("hub_launches_shared")):
                    coast_new, sh_new, split_new = coast_split(C, s, me)
                    t["coasted_launcher_frac"], t["hub_launches_shared"] = round(coast_new, 2), round(sh_new, 1)
                else:
                    nr.append({"table": "robot_fuel", "row": f"{s} total",
                               "fields": ["coasted_launcher_frac", "hub_launches_shared"],
                               "why": "the published launch rows do not reproduce the fuel stage's shares"})
            exact_range = rose.get(al) == 0 and not p.get("fuel_low") and not p.get("fuel_high")
            if not exact_range:
                nr.append({"table": "robot_fuel", "row": f"{s} total", "fields": list(RANGE_FIELDS),
                           "why": f"{rose.get(al)} ball(s) counted after the buzzer for {al}: the part of the range "
                                  "they carried is not in the published files"})
                continue
            if coast_new is None:      # nothing after the buzzer changed the grade's inputs
                continue
            old_g = t.get("confidence")
            lowprec = s in set(meta.get("low_precision_slots") or [])
            if fm != "range_width_v1" or old_g == "-":
                if fm != "range_width_v1" and old_g != "-":
                    nr.append({"table": "robot_fuel", "row": f"{s} total", "fields": ["confidence", "confidence_reason"],
                               "why": "older grade method: not re-derived"})
                continue
            args = (t["fuel_est"], t["fuel_low"], t["fuel_high"])
            if grade_letter(*args, c_old, lowprec, tot) != old_g:
                nr.append({"table": "robot_fuel", "row": f"{s} total", "fields": ["confidence", "confidence_reason"],
                           "why": "the published grade is not reproduced from the published numbers"})
                continue
            t["confidence"] = grade_letter(*args, coast_new, lowprec, tot)
            t["confidence_reason"] = reason_with(t.get("confidence_reason") or "", coast_new, split_new)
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
        for t in af:
            p = post.get(t.get("alliance"))
            if t.get("period") != "total" or not p:
                continue
            for k in ("counter_balls", "robots_est", "human_player", "unattributed", "robots_in_doubt"):
                if isinstance(t.get(k), (int, float)) and isinstance(p.get(k), (int, float)):
                    t[k] -= p[k]
            lohi = ("human_player_low", "human_player_high", "unattributed_low", "unattributed_high")
            if any(p.get(k) for k in lohi):
                nr.append({"table": "alliance_fuel", "row": f"{t.get('alliance')} total", "fields": list(lohi),
                           "why": "the low / high are over the fuel stage's alternative assumptions, which put balls "
                                  "after the buzzer; their in-match totals are not published"})
        tables["alliance_fuel"] = [r for r in af if r.get("period") != "post"]
    return tables


# ============================================================================ one match
def _decode(frames: dict, n: int) -> tuple[dict, dict, dict]:
    """per-frame track arrays (length n) from frames.json: per[s][k], status[s], zone[s]"""
    f0 = frames.get("tracks_f0") or 0
    per = {s: {k: [None] * n for k in TRACK_KEYS} for s in SLOTS}
    status = {s: ["-"] * n for s in SLOTS}
    zone = {s: ["-"] * n for s in SLOTS}
    for s in SLOTS:
        t = (frames.get("tracks") or {}).get(s) or {}
        for i, c in enumerate(t.get("status") or ""):
            f = f0 + i
            if 0 <= f < n:
                status[s][f] = c
                zone[s][f] = (t.get("zone") or "")[i] if i < len(t.get("zone") or "") else "-"
                for k in TRACK_KEYS:
                    a = t.get(k)
                    if a is not None and i < len(a):
                        per[s][k][f] = a[i]
    return per, status, zone


def match_trim(meta: dict, frames: dict) -> tuple[dict, dict, dict]:
    """(meta, frames, info) with only the match window kept (see the module docstring). Inputs are not changed.
    info: {"applied": bool, "reason", "changed": bool, "removed": {...}, "not_recomputed": [...]}"""
    from . import dashboard_export as E

    n = int(frames.get("frames") or meta.get("frames") or 0)
    win, why = match_window(meta.get("events"), n, pipeline_fps(meta))
    if win is None:
        return meta, frames, {"applied": False, "reason": why, "changed": False}
    first, last, me = win["first_frame"], win["last_frame"], win["match_end"]
    fr = dict(frames)
    removed = {"track_frames_before": 0, "track_frames_after": 0, "launches_before": 0, "launches_after": 0,
               "hub_launches_after": 0, "shooting_frames_before": 0, "shooting_frames_after": 0}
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
            fr["tracks"] = {s: {k: (v[a:b] if b > a else v[:0]) for k, v in (t or {}).items()} for s, t in tracks.items()}
        fr["tracks_f0"], fr["tracks_f1"] = lo, hi
    # ---- shooting flags: "-" (no data) outside the window
    if frames.get("shooting"):
        sh = {}
        for s, v in frames["shooting"].items():
            removed["shooting_frames_before"] += v[:first].count("1")
            removed["shooting_frames_after"] += v[last + 1:].count("1")
            sh[s] = "-" * min(first, len(v)) + v[first:last + 1] + "-" * max(0, len(v) - last - 1)
        fr["shooting"] = sh
    # ---- fuel series (counter time)
    if frames.get("fuel"):
        fr["fuel"] = {s: keep_window_steps(v, first, last, n) for s, v in frames["fuel"].items()}
    if frames.get("alliance_fuel"):
        fr["alliance_fuel"] = {a: keep_window_steps(v, first, last, n) for a, v in frames["alliance_fuel"].items()}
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
    m["tables"] = trim_tables(meta, frames, win, nr)
    if isinstance(fr.get("tracks_f0"), int):
        m["track_frames"] = [fr["tracks_f0"], fr["tracks_f1"]]
    if m.get("tba") and m["tba"].get("periods"):
        tot = {r.get("alliance"): r.get("counter_balls") for r in m["tables"].get("alliance_fuel") or []
               if r.get("period") == "total"}
        rows = []
        for r in m["tba"]["periods"]:
            if r.get("period") == "total":
                r = {**r, **{al: {**(r.get(al) or {}), "launch": tot.get(al)} for al in ("red", "blue") if al in tot}}
            rows.append(r)
        m["tba"] = {**m["tba"], "periods": rows}
    ovd = {k: expand(v, n) for k, v in (frames.get("overlay") or {}).items() if k in ("phase", "shift_num")}
    fps, ev = meta.get("fps"), meta.get("events") or {}
    robots = {s: dict(r) for s, r in (meta.get("robots") or {}).items()}
    if has_tracks:
        per, status, zone = _decode(fr, n)
        period = E.period_of_frames(ovd, n)
        for s in SLOTS:
            if s in robots:
                robots[s].update(E.robot_window_stats(per[s], status[s], zone[s], period, win["match_start"], me,
                                                      fps, n))
        auto = E.auto_section(per, status, zone, {s: (robots.get(s) or {}).get("alliance") or E_alliance(s)
                                                 for s in SLOTS},
                              {s: (robots.get(s) or {}).get("team") for s in SLOTS}, fr.get("shooting"),
                              fr.get("launches"), m["tables"], ovd, ev, fps, n,
                              set(meta.get("launches_false_slots") or []))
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
    prev = meta.get("match_window") or {}
    if prev.get("rule") == RULE and prev.get("applied", True):
        for k, v in (prev.get("removed") or {}).items():
            removed[k] = removed.get(k, 0) + v
        seen = {json.dumps(x, sort_keys=True) for x in nr}
        nr = nr + [x for x in prev.get("not_recomputed") or [] if json.dumps(x, sort_keys=True) not in seen]
    m["match_window"] = {**win, "applied": True, "removed": removed, "not_recomputed": nr}
    changed = _body(m) != _body(meta) or json.dumps(fr, sort_keys=True) != json.dumps(frames, sort_keys=True)
    if changed:
        m["exported_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    else:
        m, fr = meta, frames
    return m, fr, {"applied": True, "reason": "", "changed": changed, "window": win, "removed": removed,
                   "not_recomputed": nr}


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
    nothing changes; an older one is trimmed here) and the two files replace the published folder whole"""
    from .dashboard_export import swap_in, write_json
    s = Path(src) / mid
    meta = json.loads((s / "meta.json").read_text())
    frames = json.loads((s / "frames.json").read_text())
    if meta.get("id") != mid:
        raise ValueError(f"{s / 'meta.json'} is match {meta.get('id')!r}, not {mid}")
    m, fr, info = match_trim(meta, frames)
    d = _dash_dir() / mid
    old = json.loads((d / "meta.json").read_text()) if (d / "meta.json").is_file() else None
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
    a = ap.parse_args(argv)
    dd = _dash_dir()
    if a.cmd == "install":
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
            ek = json.loads(((root if a.cmd == "install" else dd) / mid / "meta.json").read_text()).get("event_key")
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
    if not a.dry_run and not a.no_index:
        from .dashboard_export import write_index
        idx = write_index()
        print(f"index: {len(idx['matches'])} matches, {len(idx['teams'])} teams; season "
              f"{(idx.get('season') or {}).get('version')}, season_matches {(idx.get('season_matches') or {}).get('version')}")
    return 1 if any(str(r.get("reason", "")).startswith("error") for r in reps) else 0


if __name__ == "__main__":
    sys.exit(main())
