#!/usr/bin/env python3
"""Print today's counts of the exported site data, for the docs. Read only, standard library, about 10 seconds.

    python3 hosting/site_counts.py [data/dashboard]

Matches, teams and events come from index.json, official match counts from tba/<event>.json, the rest from each match's
meta.json. "Grades": matches with name certainty grades and their shares of named time (confirmed / probable / unknown).
"Both": of those, matches the visual matcher helped to name (the rest: the bumper reader alone). "Views": matches
whose final tracks use an alliance view. It counts what is on this Mac; that is the live site only once it is synced.
See docs/keeping-docs-current.md.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def shares(sec: Counter) -> str:
    total = sum(sec.values())
    return " / ".join(f"{100 * sec[k] / total:.0f}" for k in "CPU") if total else "-"


def main() -> None:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "data/dashboard"
    idx = load(root / "index.json")
    n, secs = defaultdict(Counter), defaultdict(Counter)
    for m in idx["matches"]:
        meta, ev = load(root / m["id"] / "meta.json"), m["event_key"]
        robots = meta["robots"].values()
        absent, doubt = sum(bool(r.get("absent")) for r in robots), sum(bool(r.get("doubtful")) for r in robots)
        cert, views = meta.get("identity_certainty"), (meta.get("alliance_views") or {}).get("used") or {}
        n[ev].update(on=1, flagged=any(a["needs_check"] for a in meta["identity_check"].values()), absent=absent,
                     absent_m=absent > 0, doubt=doubt, doubt_m=doubt > 0, views=any(views.values()))
        if cert:
            n[ev].update(graded=1, both=bool(cert.get("matcher_decision")))
            for r in cert["robots"].values():
                for cls, s in r["by_class_s"].items():
                    secs[ev][cert["class_state"][cls]] += s
    for ev in n:
        n[ev]["official"] = len(load(root / "tba" / f"{ev}.json")["matches"])
    t, ts = sum(n.values(), Counter()), sum(secs.values(), Counter())

    print(f"index.json of {idx['generated_at']}")
    print(f"{t['on']:,} matches of {t['official']:,} official, {len(idx['teams'])} teams, {len(n)} events")
    print(f"{t['graded']} matches with name grades: confirmed / probable / unknown {shares(ts)} % of named time; "
          f"{t['both']} of them named by reader and matcher together")
    print(f"{t['flagged']} matches flagged for a check; {t['absent']} absent robots in {t['absent_m']} matches; "
          f"{t['doubt']} that may not have played in {t['doubt_m']}")
    extras = load(root / "season.json")["season"].get("extras") or {}
    print(f"passes and dead time for {extras.get('matches', 0)} matches")
    files = [p for p in root.rglob("*") if p.suffix in (".json", ".jpg") and p.is_file()]
    print(f"{len(files):,} files, {sum(p.stat().st_size for p in files) / 1e6:,.0f} MB\n")
    print(f"{'event':12}{'on site':>10}{'grades':>8}{'C / P / U %':>14}{'both':>6}{'views':>7}{'flagged':>9}{'absent':>8}")
    for ev in sorted(n):
        c = n[ev]
        print(f"{ev:12}{c['on']:>4} of {c['official']:<3}{c['graded']:>7}{shares(secs[ev]):>14}{c['both']:>6}"
              f"{c['views']:>7}{c['flagged']:>9}{c['absent']:>8}")


if __name__ == "__main__":
    main()
