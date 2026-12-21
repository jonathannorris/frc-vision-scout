"""Per robot-match extras for the dashboard's team rankings: passes toward the own zone and dead time.

    uv run python -m frc_vision_scout.dashboard_extras build     # write data/analysis/robot_match_extras_v1.csv
    uv run python -m frc_vision_scout.dashboard_extras check     # read it back and print a summary, write nothing

`build` reads two finished analyses (read only, never changed) and writes one small, stable file that
dashboard_season.py joins on (match id, slot) when it builds season.json, and follows the team when a later export
has put the same teams in other slots of the alliance: a row whose team differs from the site's team for that slot
is not used there; the site's team takes the row of its own alliance that names it, or gets no value. The season
build uses the site's own team for each slot (meta.json), its own event filter and minimum-match rule.

Sources (2026-12-06b, 758 matches in 12 events; same rules, re-run over the earlier 711 plus Mary Ward, Durham and
the McMaster re-run, in out_20261206b/ of each analysis folder):
  passes     data/work/zone_transfers_20261206/out_20261206b/robot_match_transfers_v3.csv (rules_v3.json)
             pass_own       = toward_own_zone: fuel the robot launched from outside its own alliance zone (neutral
                              zone, a hub band or the opponents' zone) toward its own zone, not aimed at a hub; it
                              need not be seen landing (broad count)
             pass_own_land  = landed_in_own_zone: the subset seen landing inside its own alliance zone (strict)
  dead time  data/work/dead_defence_20261206/out_20261206b/dead_robot_match_v2.csv (rules_v1.json)
             dead_s         = dead_cd_s: seconds the robot sat still for no visible reason (stretches >= 3 s not
                              while launching and not at its tower in the endgame, plus disabled-to-the-end); the
                              auto-teleop pause, frozen-video stretches and time after the match end are left out
Both count only what the software saw: it does not see every launch, so passes are a floor, not a total.

File columns: match, event, slot, alliance, team (analysis attribution, may be empty), pass_own, pass_own_land, dead_s.
Standard library only, so dashboard_season can import it cheaply.
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import sys
from pathlib import Path

EXTRAS_NAME = "robot_match_extras_v1.csv"
COLUMNS = ("match", "event", "slot", "alliance", "team", "pass_own", "pass_own_land", "dead_s")
# 2026-12-07: the defaults are the 20261206b tables with the 2026oncmp2_qm75 rows and then the 2026onwat_f1m2 rows
# replaced after those matches' identity fixes (see data/work/extras_fix_20261207_oncmp2_qm75/NOTE.txt and
# data/work/extras_fix_20261207_onwat_f1m2/NOTE.txt; the onwat_f1m2 tables were built from the qm75 ones). The
# out_20261206b tables, and the qm75 combined tables, hold stale rows for those matches.
# 2026-12-10: the defaults are both analyses re-run (same code and rules, no rule change) over the 727 site matches
# after the reader-version-C site rerun (data/work/site_rerun_readerC_20261209/) and the hand-read re-run of
# 2026oncmp2_qm75 and 2026onwat_f1m2 (see data/work/extras_readerC_20261210/). Every earlier table (20261206b and the
# two 2026-12-07 combined folders) was computed from the old tracks. Previous file:
# data/archive_readerC_20261209/src_before/dashboard_extras.py.
PASS_SRC = Path("data/work/extras_readerC_20261210/passes/robot_match_transfers_v3.csv")
DEAD_SRC = Path("data/work/extras_readerC_20261210/dead/dead_robot_match_v2.csv")


def _root() -> Path:
    from .config import PROJECT_ROOT
    return PROJECT_ROOT


def default_extras_path() -> Path:
    """FRC_DASH_EXTRAS overrides (an empty value turns the extras off)"""
    env = os.environ.get("FRC_DASH_EXTRAS")
    if env is not None:
        return Path(env) if env else Path("/nonexistent/" + EXTRAS_NAME)
    return _root() / "data" / "analysis" / EXTRAS_NAME


def _f(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _team(v) -> str:
    f = _f(v)
    return str(int(f)) if f is not None else ""


def load_extras(path: Path | None = None) -> tuple[dict, dict | None]:
    """({(match, slot): {"alliance", "team", "pass_own", "pass_own_land", "dead_s"}}, info) from the extras file;
    ({}, None) when it does not exist or cannot be read (the season build then gives nulls). "team" is the team the
    analysis measured in that slot ("" when it had none); the season build uses it to follow a team whose slot
    changed in a later export."""
    p = Path(path) if path else default_extras_path()
    out: dict = {}
    try:
        with p.open(newline="") as fh:
            for r in csv.DictReader(fh):
                if not r.get("match") or not r.get("slot"):
                    continue
                out[(r["match"], r["slot"])] = {"alliance": r.get("alliance") or None,
                                                "team": _team(r.get("team")),
                                                "pass_own": _f(r.get("pass_own")),
                                                "pass_own_land": _f(r.get("pass_own_land")),
                                                "dead_s": _f(r.get("dead_s"))}
    except (OSError, csv.Error, UnicodeDecodeError):
        return {}, None
    return out, {"file": p.name, "rows": len(out), "matches": len({m for m, _ in out})}


def build(pass_src: Path, dead_src: Path, dest: Path, force: bool = False) -> dict:
    with pass_src.open(newline="") as fh:
        P = {(r["match"], r["slot"]): r for r in csv.DictReader(fh)}
    with dead_src.open(newline="") as fh:
        D = {(r["match"], r["slot"]): r for r in csv.DictReader(fh)}
    if set(P) != set(D):
        raise SystemExit(f"the two analyses cover different robot-matches ({len(set(P) ^ set(D))} differ)")
    rows, problems = [], []
    for k in sorted(P):
        p, d = P[k], D[k]
        if p["alliance"] != d["alliance"]:
            problems.append(f"{k}: alliance {p['alliance']} vs {d['alliance']}")
        if _team(p["team"]) != _team(d["team"]):
            problems.append(f"{k}: team {p['team']} vs {d['team']}")
        po, pl, ds = _f(p["toward_own_zone"]), _f(p["landed_in_own_zone"]), _f(d["dead_cd_s"])
        rows.append({"match": k[0], "event": p["event"], "slot": k[1], "alliance": p["alliance"],
                     "team": _team(p["team"]),
                     "pass_own": "" if po is None else int(po), "pass_own_land": "" if pl is None else int(pl),
                     "dead_s": "" if ds is None else f"{ds:.2f}"})
    if problems:
        raise SystemExit("the two analyses disagree:\n  " + "\n  ".join(problems[:20]))
    if dest.exists() and not force:
        raise SystemExit(f"{dest} exists; --force to replace it")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.tmp-{os.getpid()}")
    with tmp.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(dest)
    return {"rows": len(rows), "matches": len({r["match"] for r in rows}), "file": str(dest)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Per robot-match passes and dead time for the dashboard season build")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help=f"write data/analysis/{EXTRAS_NAME} from the two analyses")
    b.add_argument("--passes", type=Path, default=None, help=f"default {PASS_SRC}")
    b.add_argument("--dead", type=Path, default=None, help=f"default {DEAD_SRC}")
    b.add_argument("--out", type=Path, default=None, help="default data/analysis/" + EXTRAS_NAME)
    b.add_argument("--force", action="store_true", help="replace an existing file")
    sub.add_parser("check", help="read the file back and print a summary")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        r = build(a.passes or _root() / PASS_SRC, a.dead or _root() / DEAD_SRC, a.out or default_extras_path(), a.force)
        print(f"extras: {r['rows']} robot-matches in {r['matches']} matches -> {r['file']}")
        return 0
    x, info = load_extras()
    if info is None:
        print(f"no extras file at {default_extras_path()}")
        return 1
    n = lambda k: sum(1 for v in x.values() if v[k] is not None)  # noqa: E731
    tot = lambda k: sum(v[k] for v in x.values() if v[k] is not None)  # noqa: E731
    print(f"{info['file']}: {info['rows']} robot-matches in {info['matches']} matches; "
          f"pass_own {n('pass_own')} rows, sum {tot('pass_own'):.0f}; pass_own_land sum {tot('pass_own_land'):.0f}; "
          f"dead_s {n('dead_s')} rows, mean {tot('dead_s') / max(1, n('dead_s')):.2f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
