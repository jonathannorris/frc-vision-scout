"""Season aggregate for the dashboard's home page: one small file instead of every match.

    uv run python -m frc_vision_scout.dashboard_season            # rebuild data/dashboard/season.json now
    uv run python -m frc_vision_scout.dashboard_season --check    # print the summary, write nothing

Reads every data/dashboard/<match>/meta.json (the same folders write_index() lists: not starting with ".", with a
meta.json, not of an offseason event: config.event_excluded) and writes data/dashboard/season.json (written to a temporary file and renamed, so a reader never sees
half of it). dashboard_export.write_index() calls write_season() just before it writes index.json and records
{"file", "version"} under index.json "season"; the page asks for season.json?v=<version>, a hash of the content, so
a cached copy is never stale. Standard library only (no numpy / pandas), so importing it is cheap.

Shape (distances in metres and speeds in m/s, like the rest of the export; the page converts to ft and ft/s):
  generated_at, version, min_matches, match_ids (every match included)
  season   {events, matches, teams, robot_slots, slots_no_team, matches_with_unknown_slots, totals{...}, identity{...}}
  events   {event_key: {name, short_name, start_date, end_date, matches, levels{qm, playoff}, teams, robot_slots,
            slots_no_team, matches_with_unknown_slots, totals{...}, identity{...}}}
           ("" = matches without an event key)
  teams    {team: {"season": STATS, "events": {event_key: STATS}}}
STATS (per team, over the matches where it was named in a slot; per-match values from meta.json "tables"):
  n         matches tracked
  fuel, fuel_lo, fuel_hi   mean per match of scouting_summary total_fuel_est / _low / _high (balls, estimate)
  auto, tele               mean per match of auto_fuel_est / teleop_fuel_est
  hub       mean per match of hub_launches_detected (launches toward its own hub); in a match with tables.robot_launches its
            count instead (see "Scoring attempts" below)
  pass      mean per match of shots_summary launches_pass, summed over the periods (launches classed as passes); in a match
            with tables.robot_launches its passes, null while they are not counted
  shoot_s   mean per match of seconds_shooting
  dist_m    mean per match of robot_summary distance_m (match_start..match_end)
  dist_gap  mean share of the match time in gaps of more than 5 s, where dist_m is a guess (robot_summary
            distance_long_gap_frac, distance_seen.py); null while no match of the team says it
  spd_p95   median over matches of robot_summary p95_speed_mps (a robust top speed: per match the 95th
            percentile, then the median of those, so a single false spike cannot set it)
  det       mean of robot_summary detected_frac (share of frames the robot was detected, not estimated)
  z_own, z_bump, z_mid, z_opp   share of match time in its own alliance zone, either hub bump/trench, the neutral
            zone, the opponents' alliance zone (robot_summary s_<zone>, own/opponent by the team's alliance)
  grades    {A, B, C, D, "-": count} of the per-match fuel confidence grade
  id_hand   matches where the team was entered by hand (bumper_read / override)
  id_soft   matches where it was named by software (auto_read, elimination, vote fill), shown with the grey "A"
  id_flag   matches where its alliance is flagged for an identity check (identity_check[alliance].needs_check)
  dnp       (only when > 0) matches it was scheduled in but did not play (no-show rule); not in n
  doubt     (only when > 0) matches where it may not have played (possible no-show, meta robots[slot].doubtful):
            its numbers there are withheld, so they are not in n or any average
  not_shown (only when > 0) matches of n of which the broadcast did not show more than half of a part (meta.json "not_shown", not_shown.py). What
            needs that part is null there and in no average: auto when auto was not shown, tele when a shift was not, and every
            whole-match figure when any part was not. det is still counted
  sb        (only when the rating files have the team; added keys, older pages ignore them): epa/ (worked out here with
            Statbotics' method, frc_vision_scout.epa), or statbotics/ (Statbotics' own, same shape) where epa/ is missing
            per event: {epa, auto, tele, fuel, rank, of, n} from data/dashboard/statbotics/<event>.json
            season:    {epa, auto, tele, fuel, rank_w, of_w, rank_d, of_d, district, n} from statbotics/season_<year>.json
            (see frc_vision_scout.statbotics for the definitions; EPA = Statbotics rating from official scores)
statbotics  (top level, only when any Statbotics file exists) {source, events{event_key: {ok, status, fetched}},
            season{year, ok, status, fetched}}; fetched = date only, so the version changes with the data, not hourly.
These files are only read here, never fetched: run `python -m frc_vision_scout.statbotics fetch` to refresh them.

Extras (added keys, from data/analysis/robot_match_extras_v1.csv, see frc_vision_scout.dashboard_extras; joined on match
id + slot, so the site's own team, events and matches decide who gets them; a slot whose alliance differs from the
file's is not joined, and where the file names another team for a slot, the site's team takes the row of its own
alliance that names it, or nothing). Without the file, or for matches it does not cover, the values are null / 0:
  STATS     pass_own        mean per match of passes toward its own alliance zone (broad count), over extras_n
            pass_own_land   mean per match of those seen landing inside its own zone (strict count)
            dead_s          mean seconds per match sitting still for no visible reason
            extras_n        matches with these numbers (<= n)
  season / events  extras {matches, robot_slots, passes_own, passes_own_land, dead_s}: matches covered, slots
            joined, and totals (dead_s = summed seconds)
  extras    (top level, only when the file was read) {file, rows, matches}

Close defence (added keys, worked out from each match's own export by frc_vision_scout.defence and kept in its cache; seconds within
5 ft of an opponent on their side of the field, contact in the neutral zone not counted):
  STATS     def_s           mean seconds per match, over def_n
            def_n           matches counted (<= n): the robot's position was usable for at least 60 % of teleop
            def_played      of those, matches with 10 s or more ("played defence")
            defd_s, defd_n  the same seen from the other robot: mean seconds it was defended itself, and the matches counted
  season / events  defence {qm: [played, counted], playoff: [played, counted], s_match}: robots that played defence of robots
            counted, and seconds of it per match over all six robots (mean per counted robot x 6); only when something was counted
            defended {qm: [n, counted], playoff: [n, counted]}: robots that were defended for 10 s or more, of robots counted

Scoring attempts (added keys, from meta.json tables.robot_launches, fuel_views.py; only matches made with that counter have the table,
"new matches" here). Null, never 0, where nothing was counted: older matches, and robots whose alliance could not be seen
(source "none"):
  STATS     att, att_lo, att_hi   mean per match of the count, its low and its high, over att_n matches; null below MIN_MATCHES
            att_n           matches counted (<= n), without those of att_few
            att_few         (only when > 0) matches where far fewer attempts were seen than fuel scored (attempts_low): the count
                            is known to be too low, so it is in no mean
  season / events  attempts {robots, n, few}: robots counted (those of few included), their attempts, robots with attempts_low; only when > 0

Passes and dead time in new matches never come from the extras file, which belongs to the tracks before: pass_own is
tables.robot_launches' passes (null while they are not counted), pass_own_land null, dead_s is worked out from the match's own export by
frc_vision_scout.dead_time (same rule; kept in its cache). extras_n and "extras" count the file's matches only, so:
  STATS     pass_n, dead_n  matches behind pass_own and dead_s, old and new (<= n)
  season / events  passes {matches, robots, n} and dead {matches, robots, s}: old and new together; only when something was counted

Per-match figures (a second, separate file, data/dashboard/season_matches.json, written by write_season() next to
season.json; season.json itself is unchanged by it). The event and team pages of the site read it to show, per match,
each robot's tracked numbers without loading any meta.json:
  generated_at, version (hash of the content), slots (R1..B3, the order of each "s" list), fields (the order of each
  slot's list: fuel, fuel_lo, fuel_hi, auto, pass_own, pass_own_land, dead_s, dist_m, grade, def_s, att, att_lo,
  att_hi, att_few, defd_s, spd_p95; att_few is 1 where far fewer attempts were seen than fuel scored, else 0; the four are null where not counted.
            spd_p95: files made since 27 Dec 2026; the page takes a median over some events from it)
  matches   {match_id: {"bar": [red, blue] fuel read from the video (counted_fuel), "s": [[...fields] per slot]}}
            plus "off": [red, blue], the official fuel count (The Blue Alliance's, meta.json tba), only when there is one; and
            "video_of_replayed_play": true where "off" is another play's than the video's (right_play.py)
            plus "not_shown": [periods] of which the broadcast showed less than half, only when there are any (their figures are null); and
            "dnp": [slots] (did not play) and "doubt": [slots] (may not have played; all fields null), only when
            the match has one; plus "range_method" / "grade_method" (meta.json "fuel_method"), only for matches whose
            fuel files name them (made since 2026-12-14); older matches have neither key
Added key in totals{...} of the season and of each event, only when at least one of its matches names a range method:
  fuel_range_new_matches   how many of the group's matches have the per-robot range made from what was seen
            (meta.json fuel_method.range). robot_fuel_low / robot_fuel_high still add up every robot's low and
            high; for those matches the sum of highs can exceed the score-bar fuel (three partners cannot all be at
            their high at once), so the page shows no summed range for a group that has this key.
The slot rows are the same ones the season STATS are built from (the site's own team per slot, the extras joined on
match id + slot, following the team where slots changed), so the per-match numbers add up to the team averages. null = no value (e.g. extras not analysed).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

from .config import after_season, event_excluded
from .dashboard_extras import load_extras
from .dead_time import DeadTimeCache
from .defence import PLAYED_S, DefenceCache

SEASON_FILE = "season.json"
MATCHES_FILE = "season_matches.json"   # per-match figures for the event / team pages (see the module docstring)
MATCH_FIELDS = ("fuel", "fuel_lo", "fuel_hi", "auto", "pass_own", "pass_own_land", "dead_s", "dist_m", "grade", "def_s",
                "att", "att_lo", "att_hi", "att_few", "defd_s", "spd_p95")
MIN_MATCHES = 3          # the page marks per-match averages from fewer matches and ranks them after the rest
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
NEEDS_ALL = ("fuel", "fuel_lo", "fuel_hi", "hub", "pass", "shoot_s", "att", "att_lo", "att_hi", "att_few", "dist_m", "dist_gap", "spd_p95", "z_own", "z_opp", "z_mid", "z_bump",
             "pass_own", "pass_own_land", "dead_s", "def_s", "defd_s")   # per-match figures over the whole match (not_shown.py)
HAND_METHODS = ("bumper_read", "override")
PLAYOFF_LEVELS = ("ef", "qf", "sf", "f")


def default_dash_dir() -> Path:
    from .config import PROJECT_ROOT
    return Path(os.environ.get("FRC_DASH_DIR") or PROJECT_ROOT / "data" / "dashboard")


def _num(v) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _mean(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def _r(v, nd):
    return None if v is None else round(v, nd)


def _level(m: dict) -> str:
    key = str(m.get("tba_match_key") or m.get("id") or "").split("_")[-1]
    if key.startswith("qm"):
        return "qm"
    for p in PLAYOFF_LEVELS:
        if key.startswith(p) and key[len(p):len(p) + 1].isdigit():
            return "playoff"
    return "other"


def robot_rows(meta: dict) -> list[dict]:
    """one row per slot of a match: the team (or None) and the per-match numbers the season tables use"""
    tables = meta.get("tables") or {}
    by = lambda name: {r.get("slot"): r for r in tables.get(name) or [] if isinstance(r, dict)}  # noqa: E731
    sc, sm = by("scouting_summary"), by("robot_summary")
    passes: dict[str, float] = {}
    for r in tables.get("shots_summary") or []:
        v = _num(r.get("launches_pass"))
        if v is not None and r.get("slot"):
            passes[r["slot"]] = passes.get(r["slot"], 0.0) + v
    new = bool(tables.get("robot_launches"))   # made with the counter of fuel_views.py: the older numbers do not apply
    shots = {r.get("slot"): r for r in tables.get("robot_launches") or [] if r.get("period") == "total"}
    robots = meta.get("robots") or {}
    check = meta.get("identity_check") or {}
    rows = []
    for s in SLOTS:
        rob = robots.get(s) or {}
        team = rob.get("team")
        team = str(team) if team not in (None, "") else None
        al = rob.get("alliance") or ("red" if s.startswith("R") else "blue")
        opp = "blue" if al == "red" else "red"
        a, b = sc.get(s) or {}, sm.get(s) or {}
        zs = {z: _num(b.get(f"s_{z}")) or 0.0 for z in ("red_alliance_zone", "red_hub_bump_trench", "neutral_zone",
                                                        "blue_hub_bump_trench", "blue_alliance_zone", "outside")}
        ztot = sum(zs.values())
        share = (lambda v: v / ztot) if ztot > 0 else (lambda v: None)
        c = shots.get(s) or {}
        att = _num(c.get("shots"))
        method = rob.get("identity_method") or ("bumper_read" if team else "unassigned")
        if rob.get("absent"):   # no-show (track_noshow.py): the team did not play; no numbers, not a match played
            rows.append({"slot": s, "team": team, "alliance": al, "absent": True, "hand": False, "flag": False,
                         **{k: None for k in ("fuel", "fuel_lo", "fuel_hi", "auto", "tele", "hub", "pass", "shoot_s",
                                              "dist_m", "spd_p95", "det", "z_own", "z_opp", "z_mid", "z_bump")},
                         "grade": "-"})
            continue
        if rob.get("doubtful"):   # possible no-show (track_noshow.py flag): may not have played; no numbers, not averaged
            rows.append({"slot": s, "team": team, "alliance": al, "doubt": True, "hand": False,
                         "flag": bool((check.get(al) or {}).get("needs_check")),
                         **{k: None for k in ("fuel", "fuel_lo", "fuel_hi", "auto", "tele", "hub", "pass", "shoot_s",
                                              "dist_m", "spd_p95", "det", "z_own", "z_opp", "z_mid", "z_bump")},
                         "grade": "-"})
            continue
        rows.append({
            "slot": s, "team": team, "alliance": al,
            "fuel": _num(a.get("total_fuel_est")), "fuel_lo": _num(a.get("total_fuel_low")),
            "fuel_hi": _num(a.get("total_fuel_high")), "auto": _num(a.get("auto_fuel_est")),
            "tele": _num(a.get("teleop_fuel_est")), "hub": att if new else _num(a.get("hub_launches_detected")),
            "pass": _num(c.get("passes")) if new else passes.get(s) if tables.get("shots_summary") else None,
            "att": att, "att_lo": _num(c.get("shots_low")), "att_hi": _num(c.get("shots_high")),
            "att_few": None if att is None else int(bool(c.get("attempts_low"))),
            "shoot_s": _num(a.get("seconds_shooting")),
            "dist_m": _num(b.get("distance_m", a.get("distance_m"))), "spd_p95": _num(b.get("p95_speed_mps")),
            "dist_gap": _num(b.get("distance_long_gap_frac")),
            "det": _num(b.get("detected_frac", a.get("detected_frac"))),
            "z_own": share(zs[f"{al}_alliance_zone"]), "z_opp": share(zs[f"{opp}_alliance_zone"]),
            "z_mid": share(zs["neutral_zone"]),
            "z_bump": share(zs["red_hub_bump_trench"] + zs["blue_hub_bump_trench"]),
            "grade": a.get("confidence") if a.get("confidence") in ("A", "B", "C", "D") else "-",
            "hand": method in HAND_METHODS,
            "flag": bool((check.get(al) or {}).get("needs_check")),
        })
    return rows


def team_stats(rows: list[dict]) -> dict:
    col = lambda k: [r[k] for r in rows]  # noqa: E731
    p95 = [v for v in col("spd_p95") if v is not None]
    counted = [r for r in rows if r.get("att") is not None and not r["att_few"]]
    few = sum(1 for r in rows if r.get("att_few"))
    att = {k: _r(_mean([r[k] for r in counted]), 1) if len(counted) >= MIN_MATCHES else None for k in ("att", "att_lo", "att_hi")}
    grades: dict[str, int] = {}
    for g in col("grade"):
        grades[g] = grades.get(g, 0) + 1
    return {
        "n": len(rows),
        "fuel": _r(_mean(col("fuel")), 1), "fuel_lo": _r(_mean(col("fuel_lo")), 1),
        "fuel_hi": _r(_mean(col("fuel_hi")), 1), "auto": _r(_mean(col("auto")), 1),
        "tele": _r(_mean(col("tele")), 1), "hub": _r(_mean(col("hub")), 1), "pass": _r(_mean(col("pass")), 1),
        "shoot_s": _r(_mean(col("shoot_s")), 1), "dist_m": _r(_mean(col("dist_m")), 1),
        "spd_p95": _r(statistics.median(p95), 2) if p95 else None, "dist_gap": _r(_mean([r.get("dist_gap") for r in rows]), 3), "det": _r(_mean(col("det")), 3),
        "z_own": _r(_mean(col("z_own")), 3), "z_bump": _r(_mean(col("z_bump")), 3),
        "z_mid": _r(_mean(col("z_mid")), 3), "z_opp": _r(_mean(col("z_opp")), 3),
        "grades": dict(sorted(grades.items())),
        "id_hand": sum(1 for r in rows if r["hand"]), "id_soft": sum(1 for r in rows if not r["hand"]),
        "id_flag": sum(1 for r in rows if r["flag"]),
        # extras (added keys): over the matches that have them only
        "pass_own": _r(_mean([r.get("pass_own") for r in rows]), 1),
        "pass_own_land": _r(_mean([r.get("pass_own_land") for r in rows]), 1),
        "dead_s": _r(_mean([r.get("dead_s") for r in rows]), 1),
        "extras_n": sum(1 for r in rows if r.get("xtra")),
        "def_s": _r(_mean([r.get("def_s") for r in rows]), 1),
        "def_n": sum(1 for r in rows if r.get("def_s") is not None),
        "defd_s": _r(_mean([r.get("defd_s") for r in rows]), 1),
        "defd_n": sum(1 for r in rows if r.get("defd_s") is not None),
        "def_played": sum(1 for r in rows if (r.get("def_s") or 0) >= PLAYED_S),
        "pass_n": sum(1 for r in rows if r.get("pass_own") is not None),
        "dead_n": sum(1 for r in rows if r.get("dead_s") is not None),
        **att, "att_n": len(counted), **({"att_few": few} if few else {}),
        **({"not_shown": k} if (k := sum(1 for r in rows if r.get("not_shown"))) else {}),
    }


def _new_totals() -> dict:
    return {"robot_fuel_est": 0, "robot_fuel_low": 0, "robot_fuel_high": 0, "score_bar_fuel": 0,
            "official_fuel": 0, "official_fuel_matches": 0, "distance_m": 0.0, "hub_launches": 0, "passes": 0,
            "shooting_s": 0.0}


def _add_match(group: dict, meta: dict, rows: list[dict]) -> None:
    group["matches"] += 1
    group["levels"][_level(meta)] = group["levels"].get(_level(meta), 0) + 1
    t = group["totals"]
    for r in rows:
        if r.get("absent"):   # added key "absent_slots" (only when a group has one): scheduled, did not play
            group["absent_slots"] = group.get("absent_slots", 0) + 1
            continue
        if r.get("doubt"):   # added key "doubt_slots" (only when a group has one): may not have played, numbers withheld
            group["doubt_slots"] = group.get("doubt_slots", 0) + 1
            continue
        group["robot_slots"] += 1
        if r["team"]:
            group["_teams"].add(r["team"])
            group["identity"]["hand" if r["hand"] else "software"] += 1
            if r["flag"]:
                group["identity"]["flagged"] += 1
        else:
            group["slots_no_team"] += 1
        for k, src in (("robot_fuel_est", "fuel"), ("robot_fuel_low", "fuel_lo"), ("robot_fuel_high", "fuel_hi"),
                       ("distance_m", "dist_m"), ("hub_launches", "hub"), ("passes", "pass"),
                       ("shooting_s", "shoot_s")):
            if r[src] is not None:
                t[k] += r[src]
    if any(not r["team"] and not r.get("absent") and not r.get("doubt") for r in rows):
        group["matches_with_unknown_slots"] += 1
    x = group["extras"]
    if any(r.get("xtra") for r in rows):
        x["matches"] += 1
    for r in rows:
        if r.get("xtra"):
            x["robot_slots"] += 1
            for k, src in (("passes_own", "pass_own"), ("passes_own_land", "pass_own_land"), ("dead_s", "dead_s")):
                v = r.get(src)
                if v is not None:
                    x[k] += v
    for name, k in (("attempts", "att"), ("passes", "pass_own"), ("dead", "dead_s")):   # what was counted, old and new matches
        v = [r[k] for r in rows if r.get(k) is not None]
        c = group["_counted"][name]
        c[0] += bool(v)
        c[1] += len(v)
        c[2] += sum(v)
    group["_few"] += sum(1 for r in rows if r.get("att_few"))
    for r in rows:
        if r.get("def_s") is not None:   # close defence, counted robots only
            d = group["_def"]
            d["s"] += r["def_s"]
            k = d["qm" if _level(meta) == "qm" else "playoff"]
            k[0] += r["def_s"] >= PLAYED_S
            k[1] += 1
        if r.get("defd_s") is not None:   # it was defended itself
            k = group["_defd"]["qm" if _level(meta) == "qm" else "playoff"]
            k[0] += r["defd_s"] >= PLAYED_S
            k[1] += 1
    if (meta.get("fuel_method") or {}).get("range"):   # added key, only when a group has such a match (docstring)
        t["fuel_range_new_matches"] = t.get("fuel_range_new_matches", 0) + 1
    for a in ("red", "blue"):
        v = counted_fuel(meta, a)
        if v is not None:
            t["score_bar_fuel"] += v
    tba = meta.get("tba") or {}
    off = [_num(((tba.get(a) or {}).get("hub") or {}).get("totalCount")) for a in ("red", "blue")]
    if all(v is not None for v in off):
        t["official_fuel"] += sum(off)
        t["official_fuel_matches"] += 1


def _new_group() -> dict:
    return {"matches": 0, "levels": {}, "robot_slots": 0, "slots_no_team": 0, "matches_with_unknown_slots": 0,
            "totals": _new_totals(), "identity": {"hand": 0, "software": 0, "flagged": 0}, "_teams": set(),
            "extras": {"matches": 0, "robot_slots": 0, "passes_own": 0, "passes_own_land": 0, "dead_s": 0.0},
            "_def": {"qm": [0, 0], "playoff": [0, 0], "s": 0.0}, "_defd": {"qm": [0, 0], "playoff": [0, 0]}, "_few": 0,
            "_counted": {k: [0, 0, 0.0] for k in ("attempts", "passes", "dead")}}


def _finish_group(g: dict) -> dict:
    g["teams"] = len(g.pop("_teams"))
    d, defd = g.pop("_def"), g.pop("_defd")
    counted = d["qm"][1] + d["playoff"][1]
    if counted:   # added key "defence"
        g["defence"] = {"qm": d["qm"], "playoff": d["playoff"], "s_match": round(6 * d["s"] / counted, 1)}
    if defd["qm"][1] + defd["playoff"][1]:   # added key "defended"
        g["defended"] = defd
    c, few = g.pop("_counted"), g.pop("_few")
    if c["attempts"][1]:   # added keys "attempts", "passes", "dead"
        g["attempts"] = {"robots": c["attempts"][1], "n": int(c["attempts"][2]), "few": few}
    if c["passes"][1]:
        g["passes"] = {"matches": c["passes"][0], "robots": c["passes"][1], "n": int(round(c["passes"][2]))}
    if c["dead"][1]:
        g["dead"] = {"matches": c["dead"][0], "robots": c["dead"][1], "s": round(c["dead"][2], 1)}
    g["totals"] = {k: (int(v) if float(v).is_integer() else round(v, 1)) for k, v in g["totals"].items()}
    g["extras"] = {k: (int(v) if float(v).is_integer() else round(v, 1)) for k, v in g["extras"].items()}
    return g


def _join_extras(mid: str, rows: list[dict], extras: dict) -> None:
    """add pass_own / pass_own_land / dead_s (None without data) and xtra (joined) to the slot rows of a match"""
    for r in rows:
        x = extras.get((mid, r["slot"]))
        team = str(r["team"]) if r.get("team") not in (None, "") else ""
        if team and (x is None or (x.get("team") and x["team"] != team)):
            # a later export moved the teams between slots: follow the team inside its alliance, never the slot
            named = [e for e in (extras.get((mid, s)) for s in SLOTS)
                     if e and e.get("team") == team and (not e.get("alliance") or e["alliance"] == r["alliance"])]
            x = named[0] if len(named) == 1 else None
        ok = (bool(x) and (not x.get("alliance") or x["alliance"] == r["alliance"]) and not r.get("absent")
              and not r.get("doubt"))
        r["xtra"] = ok
        for k in ("pass_own", "pass_own_land", "dead_s"):
            r[k] = x.get(k) if ok else None


SB_EVENT_KEYS = ("epa", "auto", "tele", "fuel", "rank", "of", "n")
SB_SEASON_KEYS = ("epa", "auto", "tele", "fuel", "rank_w", "of_w", "rank_d", "of_d", "district", "n")


def _read_json(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def load_statbotics(dash_dir: Path, event_keys: list[str]) -> tuple[dict, dict, dict]:
    """the EPA ratings worked out here (epa/, frc_vision_scout.epa rate) or, where a season has none, the cached Statbotics files
    (statbotics/, frc_vision_scout.statbotics fetch); never both, never fetched here: (summary for season.json
    "statbotics", {team: season sb}, {event_key: {team: event sb}}). Missing or unreadable files: no figures."""
    years = sorted({k[:4] for k in event_keys if k[:4].isdigit()})
    own = bool(years) and bool((_read_json(dash_dir / "epa" / f"season_{years[-1]}.json") or {}).get("ok"))
    sdir = dash_dir / ("epa" if own else "statbotics")
    summary: dict = {"source": "computed" if own else "statbotics.io", "events": {}, "season": None}
    per_event: dict[str, dict] = {}
    for ek in event_keys:
        v = _read_json(sdir / f"{ek}.json") if ek else None
        if not isinstance(v, dict):
            continue
        summary["events"][ek] = {"ok": bool(v.get("ok")), "status": v.get("status"),
                                 "fetched": str(v.get("fetched_at") or "")[:10] or None}
        teams = v.get("teams") if isinstance(v.get("teams"), dict) else {}
        per_event[ek] = {str(t): {k: r.get(k) for k in SB_EVENT_KEYS} for t, r in teams.items() if isinstance(r, dict)}
    season_teams: dict[str, dict] = {}
    if years:
        v = _read_json(sdir / f"season_{years[-1]}.json")
        if isinstance(v, dict):
            summary["season"] = {"year": v.get("year"), "ok": bool(v.get("ok")), "status": v.get("status"),
                                 "fetched": str(v.get("fetched_at") or "")[:10] or None}
            teams = v.get("teams") if isinstance(v.get("teams"), dict) else {}
            season_teams = {str(t): {k: r.get(k) for k in SB_SEASON_KEYS} for t, r in teams.items()
                            if isinstance(r, dict)}
    return summary, season_teams, per_event


def counted_fuel(meta: dict, al: str) -> float | None:
    """An alliance's fuel as read from the video: the results screen after the match, which has the fuel that fell after the buzzer
    (meta.json results_screen, results_screen.py), else the score bar's last number. The same rule as the page's (dashboard/js): with "why" the
    alliance's fuel was not added to its robots, so the bar's number stands. The screen shows the official result: agreeing with
    it proves the reading, it is no count of our own."""
    x = (meta.get("results_screen") or {}).get(al) or {}
    if not x.get("why") and _num(x.get("auto")) is not None and _num(x.get("teleop")) is not None:
        return _num(x["auto"]) + _num(x["teleop"])
    return _num((meta.get("final") or {}).get(f"{al}_fuel"))


def _match_figures(meta: dict, rows: list[dict]) -> dict:
    """one match's entry in season_matches.json: score-bar fuel per alliance and each slot's numbers (MATCH_FIELDS)"""
    bar = [counted_fuel(meta, a) for a in ("red", "blue")]
    by = {r["slot"]: r for r in rows}
    nd = {"fuel": 0, "fuel_lo": 0, "fuel_hi": 0, "auto": 0, "pass_own": 0, "pass_own_land": 0, "dead_s": 1, "dist_m": 1, "def_s": 1,
          "att": 0, "att_lo": 0, "att_hi": 0, "att_few": 0, "defd_s": 1, "spd_p95": 2}
    out = []
    for s in SLOTS:
        r = by.get(s) or {}
        vals = []
        for k in MATCH_FIELDS:
            v = r.get(k)
            if k == "grade":
                vals.append(v if v in ("A", "B", "C", "D") else None)
            else:
                v = _num(v)
                vals.append(None if v is None else (int(round(v)) if nd[k] == 0 else round(v, nd[k])))
        out.append(vals)
    res = {"bar": [None if v is None else int(round(v)) for v in bar], "s": out}
    off = [_num((((meta.get("tba") or {}).get(a) or {}).get("hub") or {}).get("totalCount")) for a in ("red", "blue")]
    if any(v is not None for v in off):
        res["off"] = [None if v is None else int(round(v)) for v in off]
    if meta.get("video_of_replayed_play"):
        res["video_of_replayed_play"] = True
    if (meta.get("not_shown") or {}).get("periods"):   # added key (only in matches with one): parts of which the broadcast showed less than half
        res["not_shown"] = meta["not_shown"]["periods"]
    dnp = [s for s in SLOTS if (by.get(s) or {}).get("absent")]
    if dnp:   # added key (only in matches with a no-show): slots whose team did not play
        res["dnp"] = dnp
    doubt = [s for s in SLOTS if (by.get(s) or {}).get("doubt")]
    if doubt:   # added key (only in matches with a possible no-show): slots whose team may not have played
        res["doubt"] = doubt
    fm = meta.get("fuel_method") or {}   # added keys (only in matches whose fuel files name their methods)
    for k in ("range", "grade"):
        if fm.get(k):
            res[f"{k}_method"] = fm[k]
    return res


def build_season(dash_dir: Path | None = None, exclude: set[str] | None = None, figures: dict | None = None) -> dict:
    """the season aggregate as a dict; `exclude` = match ids to leave out (e.g. matches not published); a dict passed
    as `figures` is filled with {match_id: per-match figures} for season_matches.json (the aggregate is unchanged)"""
    dash_dir = Path(dash_dir) if dash_dir else default_dash_dir()
    exclude = set(exclude or ())
    tba_events: dict[str, dict] = {}
    events: dict[str, dict] = {}
    season = _new_group()
    team_rows: dict[str, dict[str, list]] = {}
    team_dnp: dict[str, dict[str, int]] = {}   # team -> event -> matches it was scheduled in but did not play
    team_doubt: dict[str, dict[str, int]] = {}   # team -> event -> matches where it may not have played (withheld)
    ids = []
    try:  # optional per robot-match extras (passes toward own zone, dead time); any trouble: nulls
        extras, extras_info = load_extras()
    except Exception:  # noqa: BLE001
        extras, extras_info = {}, None
    defence, dead = DefenceCache(), DeadTimeCache()
    for d in sorted(dash_dir.iterdir()) if dash_dir.exists() else []:
        mp = d / "meta.json"
        if d.name.startswith(".") or not mp.exists():
            continue
        try:
            meta = json.loads(mp.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        mid = meta.get("id") or d.name
        ek = meta.get("event_key") or ""
        if mid in exclude or event_excluded(ek):   # offseason events are left out (config.event_excluded)
            continue
        if meta.get("partial") and not meta["partial"].get("count"):
            # Keep the match and its official results. Do not turn withheld values into zeroes
            # or run the motion estimators on disconnected observations.
            ids.append(mid)
            if figures is not None:
                figures[mid] = _match_figures(meta, [])
            for robot in meta["robots"].values():
                if robot.get("team"):
                    team_rows.setdefault(str(robot["team"]), {}).setdefault(ek, [])
            own = events.setdefault(ek, _new_group())
            for group in (own,) if after_season(ek) else (season, own):      # an off-season match belongs to its event only
                group["matches"] += 1
                level = _level(meta)
                group["levels"][level] = group["levels"].get(level, 0) + 1
                group["_teams"].update(str(r["team"]) for r in meta["robots"].values() if r.get("team"))
            continue
        rows = robot_rows(meta)
        if (meta.get("tables") or {}).get("robot_launches"):   # new tracks and counts: nothing from the extras file
            still = dead.match(d, meta)
            for r in rows:
                gone = r.get("absent") or r.get("doubt")
                r.update(xtra=False, pass_own=None if gone else r["pass"], pass_own_land=None,
                         dead_s=None if gone else still.get(r["slot"]))
        else:
            _join_extras(mid, rows, extras)
        close = defence.numbers(d, meta)
        for r in rows:   # close defence (None: not counted); never for a robot that did not play or may not have
            c = None if r.get("absent") or r.get("doubt") else close.get(r["slot"])
            r["def_s"], r["defd_s"] = (c["def_s"], c["defd_s"]) if c else (None, None)
        if (meta.get("not_shown") or {}).get("periods"):   # more than half of a part of the match was not shown: what is counted over the whole match is not known
            for r in rows:
                r.update(not_shown=not (r.get("absent") or r.get("doubt")), xtra=False, **{k: None for k in NEEDS_ALL})
        ids.append(mid)
        if figures is not None:
            figures[mid] = _match_figures(meta, rows)
        if ek not in events:
            events[ek] = _new_group()
        _add_match(events[ek], meta, rows)
        if not after_season(ek):      # an off-season match belongs to its event only
            _add_match(season, meta, rows)
        for r in rows:
            if r["team"] and r.get("absent"):   # listed as did not play, never averaged
                dnp = team_dnp.setdefault(r["team"], {})
                dnp[ek] = dnp.get(ek, 0) + 1
            elif r["team"] and r.get("doubt"):   # may not have played: numbers withheld, never averaged
                db = team_doubt.setdefault(r["team"], {})
                db[ek] = db.get(ek, 0) + 1
            elif r["team"]:
                team_rows.setdefault(r["team"], {}).setdefault(ek, []).append(r)
    defence.save()
    dead.save()
    for ek, g in events.items():
        if ek and ek not in tba_events:
            try:
                tba_events[ek] = (json.loads((dash_dir / "tba" / f"{ek}.json").read_text()) or {}).get("event") or {}
            except (OSError, json.JSONDecodeError):
                tba_events[ek] = {}
        e = tba_events.get(ek) or {}
        g.update({"name": e.get("name"), "short_name": e.get("short_name"), "start_date": e.get("start_date"),
                  "end_date": e.get("end_date"), **({"offseason": True} if after_season(ek) else {})})
        _finish_group(g)
    season = _finish_group(season)
    season["events"] = sum(1 for ek in events if not after_season(ek))
    order = sorted(events, key=lambda k: (events[k].get("start_date") or "9999", k))
    try:  # optional Statbotics ratings (cached files only); any trouble here just leaves them out
        sb_summary, sb_season, sb_events = load_statbotics(dash_dir, [ek for ek in order if ek])
    except Exception:  # noqa: BLE001
        sb_summary, sb_season, sb_events = None, {}, {}
    teams = {}
    for t in sorted(team_rows, key=lambda x: (int(x) if x.isdigit() else 10 ** 9, x)):
        per = team_rows[t]
        teams[t] = {"season": None if all(map(after_season, per)) else      # None: no official match, so none of the season's numbers
                    team_stats([r for ek in order if ek in per and not after_season(ek) for r in per[ek]]),
                    "events": {ek: team_stats(per[ek]) for ek in order if ek in per}}
        if t in sb_season and teams[t]["season"]:   # added key "sb" (Statbotics); absent when the team has no record
            teams[t]["season"]["sb"] = sb_season[t]
        for ek, st in teams[t]["events"].items():
            if t in sb_events.get(ek, {}):
                st["sb"] = sb_events[ek][t]
    for t, per in team_dnp.items():   # added key "dnp" (count of no-shows), only for teams with one
        if t not in teams:   # scheduled but never played a tracked match
            teams[t] = {"season": None if all(map(after_season, per)) else team_stats([]), "events": {}}
        if n := sum(k for ek, k in per.items() if not after_season(ek)):
            teams[t]["season"] = {**(teams[t]["season"] or team_stats([])), "dnp": n}
        for ek, k in per.items():
            teams[t]["events"].setdefault(ek, team_stats([]))["dnp"] = k
    for t, per in team_doubt.items():   # added key "doubt" (matches withheld as possible no-shows), only where > 0
        if t not in teams:
            teams[t] = {"season": None if all(map(after_season, per)) else team_stats([]), "events": {}}
        if n := sum(k for ek, k in per.items() if not after_season(ek)):
            teams[t]["season"] = {**(teams[t]["season"] or team_stats([])), "doubt": n}
        for ek, k in per.items():
            teams[t]["events"].setdefault(ek, team_stats([]))["doubt"] = k
    out = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "version": None,
           "min_matches": MIN_MATCHES, "match_ids": ids, "season": season,
           "events": {ek: events[ek] for ek in order}, "teams": teams}
    if sb_summary and (sb_summary["events"] or sb_summary["season"]):
        out["statbotics"] = sb_summary
    if extras_info:
        out["extras"] = extras_info
    body = json.dumps({k: v for k, v in out.items() if k not in ("generated_at", "version")}, sort_keys=True,
                      separators=(",", ":"))
    out["version"] = hashlib.sha1(body.encode()).hexdigest()[:12]
    return out


def matches_doc(figures: dict) -> dict:
    """season_matches.json as a dict, with a content-hash version (like season.json)"""
    body = {"slots": list(SLOTS), "fields": list(MATCH_FIELDS), "matches": figures}
    ver = hashlib.sha1(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:12]
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "version": ver, **body}


def _write_atomic(dash_dir: Path, name: str, data: dict) -> int:
    raw = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    tmp = dash_dir / f".{name}.tmp-{os.getpid()}"
    tmp.write_bytes(raw)
    tmp.replace(dash_dir / name)
    return len(raw)


def write_season(dash_dir: Path | None = None, exclude: set[str] | None = None) -> dict:
    """build and write season.json and season_matches.json atomically; returns {"file", "version", "bytes",
    "matches", "matches_file": {"file", "version", "bytes"}} for index.json"""
    dash_dir = Path(dash_dir) if dash_dir else default_dash_dir()
    figures: dict = {}
    data = build_season(dash_dir, exclude, figures)
    n = _write_atomic(dash_dir, SEASON_FILE, data)
    mdoc = matches_doc(figures)
    mn = _write_atomic(dash_dir, MATCHES_FILE, mdoc)
    return {"file": SEASON_FILE, "version": data["version"], "bytes": n, "matches": len(data["match_ids"]),
            "matches_file": {"file": MATCHES_FILE, "version": mdoc["version"], "bytes": mn}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Write data/dashboard/season.json (the home page's season aggregate)")
    ap.add_argument("--check", action="store_true", help="build and print the summary only; write nothing")
    a = ap.parse_args(argv)
    if a.check:
        d = build_season()
        print(json.dumps({"season": d["season"], "version": d["version"], "teams": len(d["teams"])}, indent=1))
        return 0
    r = write_season()
    print(f"season: {r['matches']} matches, {r['bytes'] / 1e3:.1f} kB, version {r['version']} -> "
          f"{default_dash_dir() / SEASON_FILE}")
    mf = r["matches_file"]
    print(f"per-match figures: {mf['bytes'] / 1e3:.1f} kB, version {mf['version']} -> {default_dash_dir() / MATCHES_FILE}")
    print("note: index.json names the version the page asks for; it is updated by the exporter's write_index(). "
          "Without that the page keeps asking for the version before.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
