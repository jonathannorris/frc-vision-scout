"""What the distance and the speeds of a robot rest on: how much of the match it was seen.

    python -m frc_vision_scout.distance_seen [folder] [--match <id>]           # the two fields per robot, writes nothing
    python -m frc_vision_scout.distance_seen <folder> --match <id> --write     # give them to exported matches in place (from their frames.json)

Between two detections the tracker carries a robot on, so distance_m, mean_speed_mps and p95_speed_mps of robot_summary come from the whole path, the
carried parts too. That is on purpose: leaving them out makes the speeds worse (docs/pipeline.md, "Speeds keep the whole path"). The row says beside them:
  distance_seen_frac       share of the match time in which a camera saw the robot (the field camera, or a side view that placed it)
  distance_long_gap_frac   share of it in gaps of more than LONG_GAP_S: there the path is a guess
Matches exported before have neither. Season figure: dashboard_season.py ("dist_gap").
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

LONG_GAP_S = 5.0          # a gap longer than this is named beside the distance
KEYS = ("distance_seen_frac", "distance_long_gap_frac")


def shares(seen, fps: float) -> dict:
    """The two KEYS of one robot. seen: per frame of the match, detected by the field camera or placed by a side view."""
    seen = np.asarray(seen, bool)
    if not len(seen):
        return dict.fromkeys(KEYS)
    d = np.diff(np.r_[0, ~seen, 0].astype(int))
    gaps = np.where(d == -1)[0] - np.where(d == 1)[0]
    return {"distance_seen_frac": round(float(seen.mean()), 3), "distance_long_gap_frac": round(float(gaps[gaps > LONG_GAP_S * fps].sum()) / len(seen), 3)}


def of_export(meta: dict, frames: dict, slot: str) -> dict | None:
    """shares() from an exported match; None for a robot without a track"""
    from . import stalls as ST

    t, ev = (frames.get("tracks") or {}).get(slot) or {}, meta.get("events") or {}
    if not t.get("status") or ev.get("match_start") is None or ev.get("match_end") is None:
        return None
    f0 = frames.get("tracks_f0") or 0
    a, b = max(0, ev["match_start"] - f0), min(len(t["status"]), ev["match_end"] - f0)
    keep = ~np.asarray(ST.frame_map_of(meta.get("broadcast_stalls")).in_cut(np.arange(a, b) + f0), bool)      # a replay cut in is no match time
    seen = np.array(list(t["status"][a:b])) == "d"
    if isinstance(t.get("pos_state"), str) and len(t["pos_state"]) == len(t["status"]):
        seen |= np.array(list(t["pos_state"][a:b])) == "v"
    return shares(seen[keep], meta.get("fps") or 30.0)


def apply(meta: dict, frames: dict) -> dict:
    """meta with the two fields in tables.robot_summary; a new dict, the given one is not changed. Rows without a distance stay as they are. A match
    that has the fields already comes back itself."""
    old = (meta.get("tables") or {}).get("robot_summary") or []
    if not old or any(KEYS[0] in r for r in old):
        return meta
    rows = [{**r, **((of_export(meta, frames, r.get("slot")) if r.get("distance_m") is not None else None) or {})} for r in old]
    return {**meta, "tables": {**meta["tables"], "robot_summary": rows}}


def main(argv=None) -> int:
    from .dashboard_season import default_dash_dir

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", nargs="?", type=Path, default=None, help="folder of exported matches (default: the site's data)")
    ap.add_argument("--match", action="append", help="only this match (may be given more than once)")
    ap.add_argument("--write", action="store_true", help="write the fields into the matches of the folder (needs the folder)")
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
            _write_match(p.parent, new, frames, "distance-seen")
        elif a.match:
            for r in new["tables"]["robot_summary"]:
                print(p.parent.name, r["slot"], r["team"], {k: r.get(k) for k in KEYS})
    print(f"{n} matches, {done} without the fields before" + (", written" if a.write else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
