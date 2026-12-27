"""A part of the match of which the broadcast showed less than half: what the robots did in it is not known, which is not 0.

    python -m frc_vision_scout.not_shown [folder]                    # list: parts that are not known, and parts with a gap, with the seconds
    python -m frc_vision_scout.not_shown <folder> --match <id> --write      # bring exported matches to this rule in place

Seen at Apollo 2026 qualification 6: the main camera was black for the first 44 s, and all six robots were listed with 0 fuel in auto
(officially 42 and 97), which then counted in their averages. At Rocket City 2026 qualification 11 the first 14.6 of auto's 20 s are missing: what
the robots scored in the 5 s that were shown is no auto figure either. The exporter calls apply() last, on the finished meta.json and frames.json.

The parts are auto and shift1 (the transition) to shift6 (the end game). One counts as not shown when more than half of it was not: its
frames lie in stretches without a usable picture (meta.json broadcast_stalls "unseen"), before the video's first frame, or in a piece
missing from the recording (clock_gaps). Then, and only for robots that played:
  - its rows in robot_fuel, robot_launches and shots_summary keep only who and when; every number is null and "not_shown" is true
    (robot_fuel rows say "fuel_not_known" too, the key the match page already draws as a dash);
  - so do the sums that need it: "teleop" when a shift is missing, "total" when anything is, and the same fields of scouting_summary and
    robot_summary (fuel, seconds, distance, speeds, zones, grade). What the camera did see stays: detected_frac, and the shown parts;
  - there are no places in its frames without a picture: positions in frames.json are null with status "-", and the heat grid and path are made
    without them (places the camera did see stay); it has no zone seconds, and auto has "has_track": false with start.not_shown_s;
  - the running fuel per robot ends where the first such part begins.
meta.json gets "not_shown": {"rule", "periods": [...], "shown_s": {period: s}}. The score bar's and the official numbers stay, and so does
alliance_fuel: its fuel of that part is in "unattributed", which is right.

A part of which half or less is missing (partly()) is listed and counted, nothing is changed.

Season figures (dashboard_season.py): a null is in no average. So a robot's auto average leaves out a match whose auto was not shown, and every
whole-match average leaves out a match with any part not shown; STATS "not_shown" counts these matches.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

RULE = "not_shown_v1"
MISSING = 0.5                 # more than this share of a part not shown: nobody can say what was done in it (before 26 Dec 2026, evening: less than 1 s shown)
END_S = 2.0                   # as the page's skippedNote: a recording that skips so much of the end
PARTLY_S = 1.0                # from this many seconds missing on, a part is listed as shown in part
AUTO_S, TELEOP_S = 20.0, 140.0
LENGTH = {"auto": 20.0, "shift1": 10.0, "shift2": 25.0, "shift3": 25.0, "shift4": 25.0, "shift5": 25.0, "shift6": 30.0}      # s, 2026
WHO = ("slot", "team", "alliance", "period", "start_frame", "end_frame", "source", "launch_source", "alliance_counted", "range_method", "grade_method")
SUMMARY_KEEP = ("slot", "team", "alliance", "note", "detected_frac", "longest_coasted_gap_s", "fuel_range_method", "fuel_grade_method")
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")


def _frames(meta: dict) -> dict[str, list[tuple[int, int]]]:
    """{period: [(first frame, end), ...]} as the video has them; the first may lie before the video (negative). More than one stretch where
    the score bar's shift number was misread for a moment."""
    ev = meta.get("events") or {}
    ms, ae, me = (ev.get(k) for k in ("match_start", "auto_end", "match_end"))
    out = {}
    if ms is not None and ae is not None and ae > ms:
        out["auto"] = [(ms, ae)]
    ch = [(x["frame"], x["shift"]) for x in meta.get("shift_changes") or [] if x.get("frame") is not None and x.get("shift")]
    for i, (f, k) in enumerate(ch):
        end = ch[i + 1][0] if i + 1 < len(ch) else me
        if end is not None and end > f:
            out.setdefault(f"shift{k}", []).append((f, end))
    return out


def _since_start(v: float, tele: bool) -> float:
    return AUTO_S + TELEOP_S - v if tele else AUTO_S - v


def _gaps(meta: dict) -> list[tuple[int, dict[str, float]]]:
    """[(first frame after a gap in the recording, {period: s of it that are missing})] from meta.json clock_gaps. What is missing ends where the new
    reading begins and is missing_s long: the reading before the gap was on screen for a while, and that time was shown. (Over the end of auto missing_s
    has the pause too, which is no part's time; so never from before the old reading.)"""
    ts, out = (meta.get("events") or {}).get("teleop_start"), []
    for g in meta.get("clock_gaps") or []:
        v0, v1 = g["clock"]
        t1 = v1 > AUTO_S or (ts is not None and g["frame"] >= ts)
        t0 = v0 > AUTO_S or (t1 and v0 >= v1)
        a, b, at, by = _since_start(v0, t0), _since_start(v1, t1), 0.0, {}
        if g.get("missing_s") is not None:
            a = max(a, b - g["missing_s"])
        for p, s in LENGTH.items():
            k = min(b, at + s) - max(a, at)
            if k > 0:
                by[p] = k
            at += s
        out.append((g["frame"], by))
    return out


def _lost(meta: dict) -> dict[str, float]:
    """{period: s of it that are missing from the recording} (meta.json clock_gaps; the clock before and after each). Matches exported before
    there were clock_gaps say only how much of the end the video lacks (match_window.bar.clock_vs_video_s)."""
    out: dict[str, float] = {}
    for _, by in _gaps(meta):
        for p, k in by.items():
            out[p] = out.get(p, 0.0) + k
    end = ((meta.get("match_window") or {}).get("bar") or {}).get("clock_vs_video_s") or 0
    if not meta.get("clock_gaps") and end >= END_S:
        out["shift6"] = min(end, LENGTH["shift6"])
    return out


def shown(meta: dict) -> dict[str, tuple[float, float]]:
    """{period: (s shown, s not shown)}. A part without frames is listed only when the recording lacks it (clock_gaps): a shift number that was
    merely not read has its time under the shift before."""
    from . import stalls as ST

    cut, fps, out, lost = ST.frame_map_of(meta.get("broadcast_stalls")), meta.get("fps") or 30.0, {}, _lost(meta)
    n = meta.get("frames") or 10 ** 9
    for p, runs in _frames(meta).items():
        yes = no = 0
        for a, b in runs:
            for f in range(a, b) if not cut.empty or a < 0 or b > n else ():
                if not cut.in_cut(f):      # a replay cut in is no match time
                    dark = f < 0 or f >= n or bool(cut.in_unseen(f))
                    yes, no = yes + (not dark), no + dark
            if cut.empty and a >= 0 and b <= n:
                yes += b - a
        out[p] = (yes / fps, no / fps + lost.get(p, 0.0))
    for p, s in lost.items():
        if p not in out and s > LENGTH[p] * MISSING:
            out[p] = (0.0, s)
    return out


def wholly(meta: dict) -> list[str]:
    """the parts of a match of which more than half was not shown, in order: half of the part's own length, not of the frames that carry its
    name (a stretch of a few frames in which the shift number was misread is no part of the match)."""
    return [p for p, (_, no) in ((p, v) for p, v in shown(meta).items() if p in LENGTH) if no > LENGTH[p] * MISSING]


def partly(meta: dict) -> dict[str, float]:
    """{period: s not shown} for the parts shown in part, from PARTLY_S on"""
    gone = wholly(meta)
    return {p: round(no, 1) for p, (_, no) in shown(meta).items() if p not in gone and no >= PARTLY_S}


def _tables(tables: dict, gone: list[str], out_of_play) -> dict:
    tele = any(p != "auto" for p in gone)
    dark = {*gone, "total", *(["teleop"] if tele else [])}

    def row(r: dict, extra: dict) -> dict:
        return r if out_of_play(r) or r.get("period") not in dark else {**{k: v if k in WHO else None for k, v in r.items()}, "not_shown": True, **extra}

    def lacks(k: str) -> bool:      # a field of the per-robot summaries that needs a part nobody saw
        if k in SUMMARY_KEEP:
            return False
        part = "auto" if k.startswith("auto_") or k.endswith("_auto") or "_auto_" in k else "teleop" if k.startswith("teleop_") or k.endswith("_teleop") or "_teleop_" in k else ""
        return part == "" or part == "auto" and "auto" in gone or part == "teleop" and tele

    out = dict(tables)
    for name, extra in (("robot_fuel", {"fuel_not_known": True}), ("robot_launches", {}), ("shots_summary", {})):
        if name in tables:
            out[name] = [row(r, extra) for r in tables[name]]
    for name in ("scouting_summary", "robot_summary"):
        if name in tables:
            out[name] = [r if out_of_play(r) else {**{k: None if lacks(k) else v for k, v in r.items()}, "not_shown": list(gone)} for r in tables[name]]
    return out


def _blank(t: dict, i0: int, i1: int) -> dict:
    """one slot's per-frame arrays of frames.json without places in indexes i0 .. i1 - 1"""
    from .match_window import V_ONLY_KEYS

    n, out = len(t.get("status") or ""), dict(t)
    i0, i1 = max(0, i0), min(n, i1)
    if i1 <= i0:
        return out
    ps = t.get("pos_state")
    for k, v in t.items():
        if k in ("status", "zone", "pos_state") and isinstance(v, str):
            out[k] = v[:i0] + "-" * (i1 - i0) + v[i1:]
        elif k in V_ONLY_KEYS and isinstance(ps, str):      # one entry per "v" of pos_state
            a = ps[:i0].count("v")
            out[k] = v[:a] + v[a + ps[i0:i1].count("v"):]
        elif isinstance(v, list) and len(v) == n:
            out[k] = v[:i0] + [None] * (i1 - i0) + v[i1:]
    return out


def _dark(spans: list[tuple[int, int]], cut, n: int) -> list[tuple[int, int]]:
    """the stretches of spans in which the video has no usable picture: [(first frame, end)]"""
    out: list[tuple[int, int]] = []
    for a, b in spans:
        at = None
        for f in range(a, b + 1):
            d = f < b and (f >= n or bool(cut.in_unseen(f)))
            if d and at is None:
                at = f
            elif not d and at is not None:
                out.append((at, f))
                at = None
    return out


def apply(meta: dict, frames: dict) -> tuple[dict, dict, list[str]]:
    """(meta, frames, the parts not shown): new dicts, the given ones are not changed. No such part: both as they were."""
    from . import dashboard_export as E
    from . import stalls as ST
    from .match_window import _decode, expand

    gone = wholly(meta)
    if not gone or (meta.get("not_shown") or {}).get("rule") == RULE:
        return meta, frames, gone
    robots = {s: dict(r) for s, r in (meta.get("robots") or {}).items()}
    idle = lambda r: r.get("withheld") or r.get("absent") or any((robots.get(r.get("slot")) or {}).get(k) for k in ("absent", "doubtful"))  # noqa: E731
    at, fps, n = _frames(meta), meta["fps"], meta["frames"]
    spans = [(max(0, a), b) for p in gone for a, b in at.get(p, [])]
    if "auto" in gone and "shift1" in gone and "auto" in at and "shift1" in at and at["shift1"][0][0] > at["auto"][0][1]:
        spans.append((at["auto"][0][1], at["shift1"][0][0]))      # the pause between two parts nobody saw
    m, fr = {**meta, "tables": _tables(meta.get("tables") or {}, gone, idle)}, dict(frames)
    f0 = frames.get("tracks_f0") or 0
    if frames.get("tracks") and spans:
        fr["tracks"], cut = dict(frames["tracks"]), ST.frame_map_of(meta.get("broadcast_stalls"))
        dark = _dark(spans, cut, n)
        for s, t in frames["tracks"].items():
            for a, b in dark:
                t = _blank(t, a - f0, b - f0)
            fr["tracks"][s] = t
        per, status, zone = _decode(fr, n)
        ovd = {k: expand(v, n) for k, v in (frames.get("overlay") or {}).items() if k in ("phase", "shift_num")}
        period = [None if not cut.empty and cut.in_cut(f) else p for f, p in enumerate(E.period_of_frames(ovd, n))]
        for s in SLOTS:
            if s in robots:
                robots[s].update(E.robot_window_stats(per[s], status[s], zone[s], period, meta["events"]["match_start"], meta["events"]["match_end"], fps, n, cut))
                for p in gone:      # the pause after auto is counted under auto
                    robots[s]["zone_seconds_by_period"].pop(p, None)
    m["robots"] = robots
    if frames.get("fuel"):
        # a part without a frame of its own is missing from the recording: the running number stands on nothing from its gap on, and without a gap
        # (the video ends before the part) from the end of the match on
        skipped = [p for p in gone if p not in at]
        first = min([a for a, _ in spans] + [f for f, by in _gaps(meta) if any(p in by for p in skipped)], default=meta["events"]["match_end"])
        fr["fuel"] = {s: ([x for x in v if x[0] < first] + [[first, None]]) if v else v for s, v in frames["fuel"].items()}
    if "auto" in gone and (meta.get("auto") or {}).get("robots"):
        start = {"x": None, "y": None, "status": "-", "lane": None, "depth_m": None, "zone": None, "not_shown_s": round(shown(meta)["auto"][1], 2)}
        m["auto"] = {**meta["auto"], "robots": {s: r if idle({"slot": s}) else {"slot": s, "team": r.get("team"), "alliance": r.get("alliance"), "has_track": False,
                                                                                "not_shown": True, "start": start} for s, r in meta["auto"]["robots"].items()}}
    m["not_shown"] = {"rule": RULE, "periods": gone, "shown_s": {p: round(v[0], 1) for p, v in shown(meta).items() if p in gone}}
    return m, fr, gone


def main(argv=None) -> int:
    from .dashboard_season import default_dash_dir

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", nargs="?", type=Path, default=None, help="folder of exported matches (default: the site's data)")
    ap.add_argument("--match", action="append", help="only this match (may be given more than once)")
    ap.add_argument("--write", action="store_true", help="apply the rule to the matches named with --match")
    a = ap.parse_args(argv)
    if a.write and not (a.match and a.folder):
        ap.error("--write needs the folder and --match")
    d = a.folder or default_dash_dir()
    n = whole = 0
    part: list[tuple[str, dict]] = []
    for p in sorted(d.glob("*/meta.json")):
        if p.parent.name.startswith(".") or a.match and p.parent.name not in a.match:
            continue
        meta = json.loads(p.read_text())
        n += 1
        gone, some = (meta.get("not_shown") or {}).get("periods") or wholly(meta), partly(meta)
        if gone:
            whole += 1
            print(f"{p.parent.name}: not shown {', '.join(gone)}" + (" (marked)" if meta.get("not_shown") else " (NOT MARKED)"))
        if some:
            part.append((p.parent.name, some))
        if gone and a.write and not meta.get("not_shown"):
            from .match_window import _write_match

            m, fr, _ = apply(meta, json.loads((p.parent / "frames.json").read_text()))
            m["exported_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")      # a changed match: the season build's caches go by it
            _write_match(p.parent, m, fr, "not-shown")
            print("  written")
    for mid, some in part:
        print(f"{mid}: in part, s missing: " + ", ".join(f"{k} {v}" for k, v in some.items()))
    print(f"{n} matches; {whole} with a part that is not known; {len(part)} with {sum(len(x) for _, x in part)} parts with a gap, {sum(sum(x.values()) for _, x in part):.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
