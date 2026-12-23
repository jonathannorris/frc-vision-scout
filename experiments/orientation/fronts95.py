"""fronts95.py --out team_fronts.json [--tap tap_list.csv] <folder of finished matches (out)>...

One front per team, from every match that has a headings.json (its "evidence", headings.evidence), plus the launch
sides written down for some teams in experiments/synthetic (robot_profiles*.json, estimates by agents) and, with
--launch-angles, experiment 96's table of chassis angles at launches (tables/launch_angles.csv, its heading_d12_deg), for
matches that have no headings of their own. Run it again whenever more matches have headings.

Everything is counted in the network's own quarters (0 = the side the network calls the front). The question is how many
quarter turns lie between that side and the team's real front, the side of the intake:
  drive    the side that leads when the robot drives fast. Says d when one side leads in DRIVE_SHARE or more of the
           looks, DRIVE_RATIO times the next side, over DRIVE_MIN looks and 2 matches. On 54 simulated robots this was
           right every time it spoke (44 of 54).
  launch   for a shooter that does not turn: the side its launches leave from (one side in LAUNCH_SHARE of
           LAUNCH_MIN or more bursts), against the side written down for that team (0 = over the intake, 180 = over
           the back). Says the difference. Without a written side it only shows that the network is steady.
Settled: drive or launch speaks, the two do not contradict each other, and
  - what they say is the network's own side (turn 0), or
  - both say the same other side.
Everything else stays unsettled with turn 0: the angle is good, the front is not claimed.
Steady: the network keeps to one side for this team (its launches leave from one side, or one side leads when driving).
An owner's word (--owner owner_fronts.json, {team: turn}) beats every other source, but settles only a steady team: where
the network jumps between sides, no fixed turn can repair it.
--tap: the list for the owner's one tap: unsettled, steady teams (one tap settles them for good), those that already have
headings first, then by bursts seen; then, marked "no", unsettled teams with headings that are not steady; last, marked
"check", settled teams with headings: taps on those show whether "settled" can be believed."""
import argparse
import csv
import glob
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np

DRIVE_SHARE, DRIVE_RATIO, DRIVE_MIN = .45, 1.5, 60
LAUNCH_SHARE, LAUNCH_MIN = .6, 6
SYN = Path(__file__).resolve().parents[1] / "synthetic"


def written_sides() -> dict:
    """team -> 0 or 180, only where every description of the team agrees"""
    d = defaultdict(set)
    for f in glob.glob(str(SYN / "robot_profiles*.json")):
        for t, p in json.loads(Path(f).read_text()).items():
            b = (p.get("shooter") or {}).get("bearing_deg")
            if b in (0, 180):
                d[t].add(b)
    return {t: next(iter(s)) for t, s in d.items() if len(s) == 1}


def decide(drive, launch, matches: int, written, owner=None) -> dict:
    """{"turn", "settled", "why", ...} for one team (drive, launch: counts per network quarter)"""
    out = {"turn": 0, "settled": False, "drive": [int(v) for v in drive], "launch": [int(v) for v in launch],
           "matches": int(matches)}
    says = {}
    d, la = np.asarray(drive, float), np.asarray(launch, float)
    if d.sum() >= DRIVE_MIN and matches >= 2:
        k, s = int(d.argmax()), np.sort(d)[::-1]
        if s[0] >= DRIVE_SHARE * d.sum() and s[0] >= DRIVE_RATIO * s[1]:
            says["drive"] = k
    if la.sum() >= LAUNCH_MIN and la.max() >= LAUNCH_SHARE * la.sum():
        out["launch_side"] = int(la.argmax())
        if written is not None:
            says["launch"] = int((la.argmax() - written // 90) % 4)
    out["steady"] = "launch_side" in out or "drive" in says
    if owner is not None:
        return {**out, "turn": int(owner) % 4, "settled": out["steady"],
                "why": "owner" if out["steady"] else "owner, but the network does not keep to one side"}
    v = set(says.values())
    if not v:
        return {**out, "why": "no side leads when driving, no written launch side"}
    if len(v) > 1:
        return {**out, "says": says, "why": "driving and launches disagree"}
    t = v.pop()
    if t == 0:
        return {**out, "says": says, "settled": True, "why": " and ".join(["network", *says])}
    if len(says) == 2:
        return {**out, "says": says, "turn": t, "settled": True, "why": "driving and launches agree against the network"}
    return {**out, "says": says, "why": f"{next(iter(says))} against the network"}


def collect(folders, leave_out=()) -> dict:
    T = defaultdict(lambda: {"drive": np.zeros(4), "launch": np.zeros(4), "m": set(), "other": set()})
    for f in folders:
        for p in sorted(Path(f).glob("*/headings.json")):
            if p.parent.name in leave_out:
                continue
            for r in json.loads(p.read_text())["robots"].values():
                e = r.get("evidence")
                if r["team"] and e:
                    t = T[r["team"]]
                    t["drive"] += e["drive"]
                    t["launch"] += e["launch"]
                    t["m"].add(p.parent.name)
    return T


def add_launch_angles(T: dict, path: str, leave_out=()) -> None:
    """experiment 96's launches, one vote per burst (1.5 s), counted as headings.evidence counts them"""
    import pandas as pd

    a = pd.read_csv(path, dtype={"team": str})
    a = a[~a.match.isin(leave_out)]
    a = a[(a.share_mod90 >= .6) & (a.quarter_share_d12 >= .8) & (a.speed_mps.fillna(0) < 1.6) & (a.hub_m > 1)]
    rel = (a.bearing_to_hub_deg - a.heading_d12_deg + 180) % 360 - 180
    a = a.assign(side=((rel + 45) // 90 % 4).astype(int))[((rel + 45) % 90 - 45).abs() <= 20]
    a = a.sort_values(["match", "slot", "frame"])
    new = (a.frame.diff().abs() > 45) | (a.slot != a.slot.shift()) | (a.match != a.match.shift())
    done = {m for t in T.values() for m in t["m"]}
    for (t, m, _), g in a.assign(b=new.cumsum()).groupby(["team", "match", "b"]):
        if m not in done:
            T[t]["launch"][g.side.mode().iloc[0]] += 1
            T[t]["other"].add(m)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tap", default=None)
    ap.add_argument("--owner", default=None)
    ap.add_argument("--launch-angles", default=None)
    ap.add_argument("--leave-out", nargs="*", default=[], help="matches kept for a final test")
    a = ap.parse_args()
    T, W = collect(a.folders, a.leave_out), written_sides()
    if a.launch_angles:
        add_launch_angles(T, a.launch_angles, a.leave_out)
    own = json.loads(Path(a.owner).read_text()) if a.owner else {}
    teams = {t: decide(v["drive"], v["launch"], len(v["m"]), W.get(t), own.get(t)) for t, v in T.items()}
    teams = dict(sorted(teams.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0))
    n = sum(len(v["m"]) for v in T.values())
    Path(a.out).write_text(json.dumps({"_doc": "experiments/orientation/fronts95.py", "version": str(date.today()),
                                       "robot_matches": n, "teams": teams}, indent=1))
    ok = [t for t in teams if teams[t]["settled"]]
    print(f"{len(teams)} teams, {len(ok)} settled ({sum(teams[t]['turn'] != 0 for t in ok)} with a turn)")
    if a.tap:
        rows = sorted((t for t in teams if not teams[t]["settled"] and (teams[t]["steady"] or teams[t]["matches"])),
                      key=lambda t: (not teams[t]["steady"], -teams[t]["matches"], -sum(teams[t]["launch"])))
        check = sorted((t for t in teams if teams[t]["settled"] and teams[t]["matches"]), key=lambda t: -teams[t]["matches"])
        mark = {t: "check" for t in check}
        with open(a.tap, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["team", "one_tap_settles_it", "matches_with_headings", "why", "says", "drive", "launch"])
            for t in rows + check:
                r = teams[t]
                w.writerow([t, mark.get(t) or ("yes" if r["steady"] else "no"), r["matches"], r["why"], json.dumps(r.get("says") or {}),
                            r["drive"], r["launch"]])
        print(f"tap list: {len(rows)} teams, one tap settles {sum(teams[t]['steady'] for t in rows)}, "
              f"and {len(check)} settled ones to check")


if __name__ == "__main__":
    main()
