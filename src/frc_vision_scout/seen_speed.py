"""Speeds from the time a robot was seen, and what its distance rests on.

    python -m frc_vision_scout.seen_speed [folder] [--match <id>]           # how the speeds would change, writes nothing
    python -m frc_vision_scout.seen_speed <folder> --match <id> --write     # bring exported matches to this rule in place (from their frames.json)

Between two detections the tracker carries a robot on, and its smoothed path may run there faster than the robot did, above all where it is found again.
But a robot is lost most often while it drives fast behind something: over gaps of 6 to 30 frames the straight line between the places seen before and
after is 1.7 to 2.0 m/s, against 1.2 m/s on average (12,000 gaps of 500 matches, 26 Dec 2026). Leaving all gaps out would make those robots slower than
they are. So the mean and the 95 % speed of a robot (robot_summary mean_speed_mps, p95_speed_mps) rest on places the field camera saw on both sides:
  - a gap of up to SIDE_S keeps the smoothed speed: there is no difference to the frames beside it
  - a gap of up to GAP_S, with SIDE_S on both sides, counts with the straight line between the places at its ends, over the time: never too fast
  - a longer gap, SIDE_S on both sides of it, and a gap at the start or the end of the match do not count
Under MIN_S of time both are null: nobody can say how fast it was.

The distance keeps the whole path, the carried parts too: leaving them out would make a robot shorter that was hidden while it drove. The row says
what the distance rests on instead:
  speed_time_s             seconds of the match the two speeds come from
  distance_seen_frac       share of the match time in which a camera saw the robot (the field camera, or a side view that placed it)
  distance_long_gap_frac   share of it in gaps of more than LONG_GAP_S: there the path is a guess
Matches exported before have none of the three. Season figures: dashboard_season.py ("spd_p95", "dist_gap").
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

SIDE_S = 1 / 6            # s (5 frames at 30 fps): the longest gap that is none, and what goes with a longer one before and after it
GAP_S = 1.0               # s: the longest gap that counts with its straight line; longer ones are "not seen" on the site too
MIN_S = 10.0              # s of such time a robot needs for a speed
LONG_GAP_S = 5.0          # a gap longer than this is named beside the distance
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
KEYS = ("mean_speed_mps", "p95_speed_mps", "speed_time_s", "distance_seen_frac", "distance_long_gap_frac")


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(first, end) of the runs of True"""
    d = np.diff(np.r_[0, np.asarray(mask, int), 0])
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def seen_path(speed, x, y, field_seen, fps: float) -> tuple[np.ndarray, np.ndarray]:
    """(speed per frame, which frames count) by the rule above. speed: m/s per frame of the match, NaN where there is no track; x, y: m"""
    v, x, y = (np.array(a, float) for a in (speed, x, y))
    n, k = len(v), round(SIDE_S * fps)
    use = np.isfinite(v)
    for a, b in _runs(~np.asarray(field_seen, bool)):
        if b - a <= k:
            continue
        i, j = a - k, b + k - 1      # the places on both sides
        line = np.hypot(x[j] - x[i], y[j] - y[i]) / ((j - i) / fps) if b - a <= GAP_S * fps and i >= 0 and j < n else np.nan
        if np.isfinite(line):
            v[i:j + 1] = line
        else:
            use[max(0, i):j + 1] = False
    return v, use


def figures(speed, x, y, field_seen, any_seen, fps: float) -> dict:
    """The five KEYS of one robot. field_seen: detected by the field camera; any_seen: that, or placed by a side view."""
    any_seen = np.asarray(any_seen, bool)
    if not len(any_seen):
        return dict.fromkeys(KEYS)
    v, use = seen_path(speed, x, y, field_seen, fps)
    long = sum(b - a for a, b in _runs(~any_seen) if b - a > LONG_GAP_S * fps)
    some = use.sum() >= MIN_S * fps
    return {"mean_speed_mps": round(float(v[use].mean()), 2) if some else None, "p95_speed_mps": round(float(np.quantile(v[use], 0.95)), 2) if some else None,
            "speed_time_s": round(float(use.sum()) / fps, 1), "distance_seen_frac": round(float(any_seen.mean()), 3), "distance_long_gap_frac": round(long / len(any_seen), 3)}


def of_export(meta: dict, frames: dict, slot: str) -> dict | None:
    """figures() from an exported match; None for a robot without a track"""
    from . import stalls as ST

    t, ev = (frames.get("tracks") or {}).get(slot) or {}, meta.get("events") or {}
    if not t.get("status") or ev.get("match_start") is None or ev.get("match_end") is None:
        return None
    f0, cut = frames.get("tracks_f0") or 0, ST.frame_map_of(meta.get("broadcast_stalls"))
    a, b = max(0, ev["match_start"] - f0), min(len(t["status"]), ev["match_end"] - f0)
    keep = ~np.asarray(cut.in_cut(np.arange(a, b) + f0), bool)      # a replay cut in is no match time
    st = np.array(list(t["status"][a:b]))[keep]
    ps = np.array(list(t["pos_state"][a:b]))[keep] if isinstance(t.get("pos_state"), str) and len(t["pos_state"]) == len(t["status"]) else st
    v, x, y = (np.array([np.nan if q is None else q for q in t[k][a:b]], float)[keep] for k in ("sp", "x", "y"))
    return figures(v, x, y, st == "d", (st == "d") | (ps == "v"), meta.get("fps") or 30.0)


def apply(meta: dict, frames: dict) -> dict:
    """meta with this rule in tables.robot_summary; a new dict, the given one is not changed. Rows without numbers stay as they are. A match whose rows
    have the rule already (tracked with it) comes back itself."""
    old, rows = (meta.get("tables") or {}).get("robot_summary") or [], []
    if not old or any("speed_time_s" in r for r in old):
        return meta
    for r in old:
        x = of_export(meta, frames, r.get("slot")) if r.get("p95_speed_mps") is not None else None
        rows.append({**r, **x} if x else r)
    return {**meta, "tables": {**(meta.get("tables") or {}), "robot_summary": rows}}


def main(argv=None) -> int:
    from .dashboard_season import default_dash_dir

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", nargs="?", type=Path, default=None, help="folder of exported matches (default: the site's data)")
    ap.add_argument("--match", action="append", help="only this match (may be given more than once)")
    ap.add_argument("--write", action="store_true", help="apply the rule to the matches of the folder (needs the folder)")
    a = ap.parse_args(argv)
    if a.write and not a.folder:
        ap.error("--write needs the folder")
    n = done = 0
    for p in sorted((a.folder or default_dash_dir()).glob("*/meta.json")):
        if p.parent.name.startswith(".") or a.match and p.parent.name not in a.match:
            continue
        meta, frames = json.loads(p.read_text()), json.loads((p.parent / "frames.json").read_text())
        new, n = apply(meta, frames), n + 1
        if new is meta:
            continue
        done += 1
        if a.write:
            from .match_window import _write_match

            new["exported_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")      # a changed match: the season build's caches go by it
            _write_match(p.parent, new, frames, "seen-speed")
        elif a.match:
            for o, r in zip(meta["tables"]["robot_summary"], new["tables"]["robot_summary"]):
                print(p.parent.name, o["slot"], o["team"], {k: (o.get(k), r.get(k)) for k in KEYS})
    print(f"{n} matches, {done} not on this rule before" + (", written" if a.write else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
