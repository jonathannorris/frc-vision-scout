"""not_on_field.py <event folder> [--videos DIR --stills DIR]: robots that were perhaps never on the field, in an event that is home (<event folder>/data/out/<match>).

Two kinds: in sight for less than 35 % of the match (--least) while their number was never read there; and those the tracker marked absent by its own rule, which nobody has looked at.
With --stills it cuts the pictures for the check. What to do with them: docs/pipeline.md, "Checking a possible no-show on stills". An absence is entered only when two agents agree, the second
without knowing the first one's answer, and it is certain; where a corner of the field lies outside the picture (the Houston cameras) it is not. Many of those listed did play.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
from pathlib import Path


def doubtful(out: Path, least: float = 0.35) -> list[dict]:
    rows = []
    for d in sorted(p for p in out.iterdir() if (p / "robot_summary.csv").exists()):
        ids = json.loads((d / "identities.json").read_text())
        ids, teams = ids.get("slots") or ids, json.loads((d / "match.json").read_text())["teams"]
        for s in csv.DictReader(open(d / "robot_summary.csv")):
            i, v = ids.get(s["slot"]) or {}, s.get("detected_frac")
            rule = bool(i.get("absent")) and i.get("absent_basis") not in ("checked_list", "checked_hidden")
            if rule or (v and float(v) < least and i.get("method") != "auto_read"):
                rows.append({"match": d.name, "alliance": s["alliance"], "team": s["team"], "why": f"absent by the tracker alone ({i.get('absent_basis')})" if rule
                             else f"in sight {float(v):.0%}, named by {i.get('method')}" + (", numbers already withheld" if i.get("doubtful") else ""), "teams": teams})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("event", type=Path)
    ap.add_argument("--least", type=float, default=0.35)
    ap.add_argument("--videos", type=Path)
    ap.add_argument("--stills", type=Path)
    a = ap.parse_args()
    out = a.event / "data" / "out"
    rows = doubtful(out, a.least)
    for r in rows:
        print(r["match"], r["alliance"], r["team"], r["why"], "| red", *r["teams"]["red"], "| blue", *r["teams"]["blue"])
        if a.stills:
            env = {**os.environ, "FRC_OUT_DIR": str(out.resolve()), "FRC_WORK_DIR": str((a.stills / "work").resolve()), **({"FRC_NAS_DIR": str(a.videos)} if a.videos else {})}
            subprocess.run([sys.executable, "-m", "frc_vision_scout.noshow_stills", r["match"], r["alliance"], "--out", str(a.stills / r["match"])], env=env, check=True, stdout=subprocess.DEVNULL)
    print(len(rows), "to look at")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
