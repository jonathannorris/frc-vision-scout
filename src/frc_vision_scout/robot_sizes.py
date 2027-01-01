"""Which robots fit under the trench: every team "low" or "tall", worked out over all matches of the site's export.

    python3 src/frc_vision_scout/robot_sizes.py            # rescan (2 minutes for 4,375 matches) -> data/analysis/team_types.json
    python3 src/frc_vision_scout/robot_sizes.py --out DIR  # -> DIR/team_types.json

The 3D replay draws each robot by this. dashboard_replay3d.py checks the file and publishes it with the site; run both
after every added event, because a team without an entry is drawn tall.

A "trench pass" is a stretch of the measured track that enters a TRENCH footprint from one side (alliance side or
neutral side), stays in the lane under the arm (robot centre within LANE_M of the guardrail) and leaves on the other
side, with at least DET_MIN of the frames around it detected rather than coasted (a coasted track is a straight line and
can cut through anything). A team is "low" (fits under the 22.25 in arm) when it has such passes in at least
LOW_MIN_MATCHES matches and in at least LOW_MIN_SHARE of its tracked matches; otherwise "tall". On 28 Dec 2026 (1,470
teams) only 7 low teams were under 20% of matches, and 263 of 292 tall teams had no pass; a tall team's occasional pass
is most likely a tracking error or a wrong team label and is only counted.

Reads data/dashboard (or FRC_DASH_DIR) and changes nothing there. Standard library only. The 3D replay
(github.com/jonathannorris/frc-match-3d-replay) counts a match's own passes with the same rule.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "src"))      # it runs as a plain script
from frc_vision_scout.config import after_season  # noqa: E402

SRC = Path(os.environ.get("FRC_DASH_DIR") or PROJECT / "data" / "dashboard")     # as dashboard_export.py
OUT = PROJECT / "data" / "analysis"
LANE_M = 1.40            # robot centre within this of the guardrail = under the arm (arm span 50.34 in = 1.28 m)
DET_MIN = 0.6            # share of detected frames in the crossing +-5 frames
LOW_MIN_MATCHES = 2
LOW_MIN_SHARE = 0.10


def trench_passes(field: dict, x: list, y: list, st: str, a: int, b: int) -> list[tuple]:
    """Trench passes in frames a..b-1 of one track: (first frame index, frames under, detected share, lane)."""
    W = field["width"]
    out = []
    for e in field["elements"]:
        if e["kind"] != "trench":
            continue
        xs = [p[0] for p in e["poly"]]
        far = min(p[1] for p in e["poly"]) < 0.1
        x0, x1 = min(xs), max(xs)
        def lane(v: float) -> bool:
            return v < LANE_M if far else v > W - LANE_M
        i = a
        while i < b:
            if not (x0 <= x[i] <= x1):
                i += 1
                continue
            j = i
            while j + 1 < b and x0 <= x[j + 1] <= x1:
                j += 1
            if i - 1 >= a and j + 1 < b:
                xa, xb = x[i - 1], x[j + 1]
                through = (xa < x0 and xb > x1) or (xa > x1 and xb < x0)
                if through and all(lane(y[k]) for k in range(i - 1, j + 2)):
                    w0, w1 = max(a, i - 5), min(b, j + 6)
                    det = sum(1 for k in range(w0, w1) if st[k] == "d") / (w1 - w0)
                    if det >= DET_MIN:
                        out.append((i, j - i + 1, round(det, 2), "far" if far else "near"))
            i = j + 1
    return out


def match_passes(field: dict, fr: dict, me: dict) -> dict:
    """One match: its event, the mark of an off-season match, and "robots": [team, trench passes] of every robot that played and has a track."""
    out = []
    f0 = fr["tracks_f0"]
    ev = me.get("events") or {}
    for s, r in (me.get("robots") or {}).items():
        team, t = r.get("team"), fr["tracks"].get(s)
        if not team or not t or r.get("absent"):   # absent: the team did not play this match, not a tracked match
            continue
        n = len(t["x"])
        a = max(1, (ev.get("match_start") or f0) - f0)
        b = min(n - 1, (ev.get("match_end") or (f0 + n)) - f0 + 1)
        xs = [v if v is not None else -99.0 for v in t["x"]]
        ys = [v if v is not None else -99.0 for v in t["y"]]
        out.append([str(team), len(trench_passes(field, xs, ys, t["status"], a, b))])
    return {"event": me.get("event_key"), "offseason": bool(me.get("offseason")), "robots": out}


def folders(src: Path) -> list[Path]:
    """the match folders that are counted, in the order of their names (dashboard/season_store.py asks here too)"""
    return [d for d in sorted(src.iterdir()) if (d / "frames.json").exists()]


def team_types(src: Path = SRC) -> dict:
    """Scan every match on the site and classify each team as tall or low from its measured trench passes."""
    field = json.loads((src / "field.json").read_text())
    return classify((d.name, match_passes(field, json.loads((d / "frames.json").read_text()), json.loads((d / "meta.json").read_text())))
                    for d in folders(src))


def classify(matches) -> dict:
    """team_types.json from (match, match_passes()) of every match, in the order of their names."""
    per: dict = {}
    for name, m in matches:
        if m["offseason"] or after_season(m["event"] or name.split("_")[0]):      # the types are the season's robots: a demo number, or a robot rebuilt since, is another one
            continue
        for team, passes in m["robots"]:
            q = per.setdefault(team, {"matches": 0, "matches_with_pass": 0, "passes": 0, "pass_matches": []})
            q["matches"] += 1
            q["passes"] += passes
            if passes:
                q["matches_with_pass"] += 1
                q["pass_matches"].append(name)
    teams = {}
    for team, q in sorted(per.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
        low = q["matches_with_pass"] >= LOW_MIN_MATCHES and q["matches_with_pass"] >= LOW_MIN_SHARE * q["matches"]
        teams[team] = {"type": "low" if low else "tall", "passes": q["passes"], "matches_with_pass": q["matches_with_pass"],
                       "matches": q["matches"]}
        if not low and q["passes"]:
            teams[team]["passes_in"] = q["pass_matches"]
    out = {"rule": (f"low = measured trench passes (enter one side, leave the other, centre within {LANE_M} m of the "
                    f"guardrail, >= {int(DET_MIN * 100)}% detected frames) in >= {LOW_MIN_MATCHES} matches and >= "
                    f"{int(LOW_MIN_SHARE * 100)}% of the team's tracked matches; otherwise tall"),
           "low": sum(1 for v in teams.values() if v["type"] == "low"), "tall": sum(1 for v in teams.values() if v["type"] == "tall"),
           "tall_passes": sum(v["passes"] for v in teams.values() if v["type"] == "tall"),
           "low_passes": sum(v["passes"] for v in teams.values() if v["type"] == "low"),
           "teams": teams}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=OUT, help=f"folder for team_types.json (default: {OUT})")
    a = ap.parse_args(argv)
    types = team_types()
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / "team_types.json"
    path.write_text(json.dumps(types, separators=(",", ":")))
    print(f"{path}: {types['low']} low, {types['tall']} tall teams; trench passes by low teams "
          f"{types['low_passes']}, by tall teams {types['tall_passes']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
