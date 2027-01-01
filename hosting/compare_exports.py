"""compare_exports.py <folder of new match folders> [--site data/dashboard] [--robots]: what corrected matches change, before they replace the ones on the site. Reads only.

FAULT  must not go out: another team in a slot, another official result, or an export time that is not newer (browsers keep a match file for a year under its old time).
Then every place in meta.json and frames.json that differs, with the number of matches: read the list, every line has to be a change you wanted.
--robots adds one line for each robot whose fuel, distance or marks change."""
import argparse
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
MARKS = ("absent", "doubtful", "hidden")


def places(a, b, at=()):
    """Paths at which two JSON values differ. Lists of rows are compared row by row, other lists as one value."""
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(a.keys() | b.keys()):
            if k not in a or k not in b:
                yield (*at, "S" if k in SLOTS else k)
            else:
                yield from places(a[k], b[k], (*at, "S" if k in SLOTS else k))
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and a and isinstance(a[0], dict):
        for x, y in zip(a, b):
            yield from places(x, y, (*at, "[]"))
    elif a != b:
        yield at


def totals(m: dict) -> dict:
    return {(r["alliance"], r["period"]): r.get("counter_balls") for r in m["tables"]["alliance_fuel"]}


def faults(old: dict, new: dict) -> list[str]:
    out = []
    if {s: r["team"] for s, r in old["robots"].items()} != {s: r["team"] for s, r in new["robots"].items()}:
        out.append("other teams in the slots")
    if old.get("official") != new.get("official"):
        out.append("another official result")
    if datetime.fromisoformat(new["exported_at"]) <= datetime.fromisoformat(old["exported_at"]):
        out.append(f"export time {new['exported_at']} is not newer")
    return out


def robots(old: dict, new: dict) -> list[str]:
    a, b = ({r["slot"]: r for r in m["tables"]["scouting_summary"]} for m in (old, new))
    out = []
    for s, r in new["robots"].items():
        ch = [f"{k} {a.get(s, {}).get(k)} -> {b.get(s, {}).get(k)}" for k in ("total_fuel_est", "distance_m") if a.get(s, {}).get(k) != b.get(s, {}).get(k)]
        ch += [f"{k} {bool(old['robots'][s].get(k))} -> {bool(r.get(k))}" for k in MARKS if bool(old["robots"][s].get(k)) != bool(r.get(k))]
        if ch:
            out.append(f"{s} {r['team']}: " + ", ".join(ch))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("new", type=Path)
    ap.add_argument("--site", type=Path, default=ROOT / "data/dashboard")
    ap.add_argument("--robots", action="store_true")
    a, where, bad, n, fresh, counts = ap.parse_args(argv), defaultdict(set), False, 0, [], []
    for d in sorted(p.parent for p in a.new.glob("*/meta.json")):
        if not (a.site / d.name / "meta.json").exists():
            fresh.append(d.name)
            continue
        n += 1
        old, new = (json.loads((p / "meta.json").read_text()) for p in (a.site / d.name, d))
        for x in faults(old, new):
            bad = True
            print(f"FAULT {d.name}: {x}")
        if totals(old) != totals(new) or old.get("final") != new.get("final"):
            counts.append(d.name)
        for p in places(old, new):
            where["meta/" + "/".join(map(str, p[:4]))].add(d.name)
        for p in places(*(json.loads((q / "frames.json").read_text()) for q in (a.site / d.name, d))):
            where["frames/" + "/".join(map(str, p[:4]))].add(d.name)
        if a.robots:
            for x in robots(old, new):
                print(f"{d.name} {x}")
    print(f"{n} matches compared; not on the site yet: {fresh or 'none'}; alliance totals or end score differ: {counts or 'none'}")
    for k, v in sorted(where.items(), key=lambda q: -len(q[1])):
        print(f"{len(v):5d} {k}" + (f"  {', '.join(sorted(v))}" if len(v) < 4 else ""))
    return int(bad or not n)


if __name__ == "__main__":
    raise SystemExit(main())
