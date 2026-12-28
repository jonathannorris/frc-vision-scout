"""together.py: the all-together test. The same matches with an older main (without the new parts) and with every new part, both on a rented machine, beside the site.

  together.py lanes matches.json --to lanes.json [--new-env '{"FRC_X": 1}'] [--library DIR]    two arms, "main" (kit/code) and "new" (kit/code_new)
  together.py report matches.json --site DIR --results DIR --out DIR                           tables and the list of stretches to look at

report writes: summary.csv (one row per match and arm: quality_check.py's numbers, times), pairs.csv (compare.py: site-main, main-new, site-new), renamed.csv
(stretches of a second or more in which a robot that both runs see carries another name), missing.txt (parts of the site's files that an arm lacks).
matches.json: [{"match": "2026onwat_sf13m1", "why": "two stalls", ...}].
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ARMS = {"main": "code", "new": "code_new"}
LANES = 4                 # per arm; short events share a lane


def lanes(a) -> None:
    ev = defaultdict(list)
    for x in json.loads(a.matches.read_text()):
        ev[x["match"].split("_")[0]].append(x["match"])
    out = []
    for arm, code in ARMS.items():
        box = [[] for _ in range(LANES)]
        for e, ms in sorted(ev.items(), key=lambda t: (-len(t[1]), t[0])):
            entry = {"event": e, "matches": ms, "seed_from": "{base}/part2/seeds", "seed_until": "calibration"}
            if a.library and (a.library / e).is_dir():
                entry["library_from"] = "{base}/part2/library"
            min(box, key=lambda b: sum(len(x["matches"]) for x in b)).append(entry)
        out += [{"name": f"{arm}{i}", "code": code, "detector": "robot_pose_v4_20261222.pt", "env": json.loads(a.new_env if arm == "new" else a.main_env), "events": b}
                for i, b in enumerate(box, 1)]
    a.to.write_text(json.dumps({"lanes": out}, indent=1))
    print({x["name"]: sum(len(e["matches"]) for e in x["events"]) for x in out})


def renamed(m: str, A: Path, B: Path, least_s: float = 1.0) -> list[dict]:
    """Where a robot seen by both runs (within 0.5 m) carries another team: stretches of at least least_s."""
    import numpy as np

    (ma, fa), (mb, fb) = ((json.loads((d / "meta.json").read_text()), json.loads((d / "frames.json").read_text())) for d in (A, B))
    lo, hi, fps = max(fa["tracks_f0"], fb["tracks_f0"]), min(fa["tracks_f1"], fb["tracks_f1"]) + 1, fa["fps"]

    def cut(f, t):
        i = lo - f["tracks_f0"]
        n = hi - lo
        st = np.array(list((t.get("pos_state") or t["status"])[i:i + n]))
        return np.array([[v if v is not None else np.nan for v in t[c][i:i + n]] for c in "xy"], float), st != "c", (t.get("id_state") or "-" * len(t["x"]))[i:i + n]
    a = {int(ma["robots"][s]["team"]): cut(fa, t) for s, t in fa["tracks"].items() if ma["robots"][s].get("team")}
    b = {int(mb["robots"][s]["team"]): cut(fb, t) for s, t in fb["tracks"].items() if mb["robots"][s].get("team")}
    out = []
    for t, (p, seen, grade) in a.items():
        for u, (q, seen_u, grade_u) in b.items():
            if u == t:
                continue
            on = seen & seen_u & (np.hypot(*(p - q)) < 0.5)
            if t in b:                                        # and the other run has team t somewhere else
                on &= ~(b[t][1] & (np.hypot(*(p - b[t][0])) < 0.5))
            i, n = 0, len(on)
            while i < n:
                if not on[i]:
                    i += 1
                    continue
                j = last = i
                while j < n and j - last <= 10:                # gaps of a third of a second do not end a stretch
                    last = j if on[j] else last
                    j += 1
                if (last - i + 1) / fps >= least_s:
                    g = lambda s: max("CPU-", key=s[i:last + 1].count)      # noqa: E731
                    out.append({"match": m, "from_s": round((lo + i) / fps, 1), "to_s": round((lo + last) / fps, 1), "seconds": round((last - i + 1) / fps, 1), "name_a": t,
                                "name_b": u, "grade_a": g(grade), "grade_b": g(grade_u), "x_m": round(float(np.nanmedian(p[0][i:last + 1])), 1), "y_m": round(float(np.nanmedian(p[1][i:last + 1])), 1)})
                i = last + 1
    return out


def lacking(site: Path, d: Path) -> list[str]:
    """What the site's files have for this match and these lack (top level, per robot track, tables). Names that begin with "_" are the pipeline's own notes, which no
    page reads: older files carry some of them, newer ones do not."""
    out = []
    for f in ("meta.json", "frames.json"):
        a, b = (json.loads((x / f).read_text()) for x in (site, d))
        out += [f"{f}: {k}" for k in a if k not in b]
        if f == "meta.json":
            keys = lambda x, t: dict.fromkeys(k for r in x["tables"].get(t) or [] for k in r)      # noqa: E731 - of all rows: the first one may be a robot whose numbers are left out
            out += [f"{f}: tables.{t}.{k}" for t in a["tables"] for k in keys(a, t) if k not in keys(b, t)]
        else:
            ta, tb = next(iter(a["tracks"].values())), next(iter(b["tracks"].values()))
            out += [f"{f}: tracks.{k}" for k in ta if k not in tb] + [f"{f}: launches.{k}" for k in a["launches"]["fields"] if k not in b["launches"]["fields"]]
    return [x for x in out if not x.rsplit(".", 1)[-1].startswith("_")]


def report(a) -> None:
    import compare as C
    import quality_check as Q

    ms, lim = json.loads(a.matches.read_text()), json.loads((HERE / "quality_limits.json").read_text())
    a.out.mkdir(parents=True, exist_ok=True)
    where: dict = {"site": {x["match"]: a.site / x["match"] for x in ms if (a.site / x["match"] / "frames.json").exists()}}
    data: dict = {}
    for arm in ARMS:
        where[arm] = {d.name: d for d in a.results.glob(f"{arm}[0-9]*/staged/*/*") if (d / "frames.json").exists()}
        data[arm] = {d.name: d for d in a.results.glob(f"{arm}[0-9]*/data/out/*") if d.is_dir()}
    summary, pairs, names, miss = [], [], [], []
    for x in ms:
        m = x["match"]
        for arm, w in where.items():
            if m not in w:
                miss.append(f"{m} {arm}: no export")
                continue
            r = Q.measure(w[m])
            if m in data.get(arm, {}):
                o = data[arm][m]
                Q.measure_data(r, o, json.loads((w[m] / "meta.json").read_text())["events"])
                st = json.loads((o / "status.json").read_text())["stages"]
                r.update({f"s_{k}": v.get("seconds") for k, v in st.items() if v.get("seconds") and k not in ("precheck", "overlay", "calibration")})
            look = Q.suspicious([dict(r)], lim)
            summary.append({"arm": arm, "why_chosen": x["why"], "look": look[0]["why"] if look else "", **r})
        for p, q in (("site", "main"), ("main", "new"), ("site", "new")):
            if m in where[p] and m in where[q]:
                pairs.append({"pair": f"{p}-{q}", **C.compare({"match": m, "a": {"dash": where[p][m], "out": data.get(p, {}).get(m)}, "b": {"dash": where[q][m], "out": data[q].get(m)}})})
                names += [{"pair": f"{p}-{q}", **r} for r in renamed(m, where[p][m], where[q][m])]
        for arm in ARMS:
            if m in where["site"] and m in where[arm]:
                miss += [f"{m} {arm}: {k}" for k in lacking(where["site"][m], where[arm][m])]
    Q.write(a.out / "summary.csv", summary)
    Q.write(a.out / "pairs.csv", pairs)
    Q.write(a.out / "renamed.csv", sorted(names, key=lambda r: -r["seconds"]) or [{"match": ""}])
    (a.out / "missing.txt").write_text("\n".join(miss) + "\n")
    keys = ("seen", "unknown", "confirmed", "fast_s", "outside", "on_top", "launches_per_ball", "no_source")
    both = [m for m in where["main"] if m in where["new"]]
    for arm in where:
        R = [r for r in summary if r["arm"] == arm and r["match"] in both]
        mean = lambda k, R=R: round(sum(v) / len(v), 4) if (v := [float(r[k]) for r in R if r.get(k) not in (None, "")]) else None      # noqa: E731
        print(f"{arm:<5}{len(R):>4} matches", {k: mean(k) for k in keys}, "to look at", sum(bool(r["look"]) for r in R), "seconds a match, all stages",
              round(sum(float(v) for r in R for k, v in r.items() if k.startswith("s_")) / max(len(R), 1), 1))
    for p in ("site-main", "main-new", "site-new"):
        R, N = [r for r in pairs if r["pair"] == p], [r for r in names if r["pair"] == p]
        s = sum(r["robot_s"] for r in R)
        if s:
            print(p, {k: round(sum(r[k] * r["robot_s"] for r in R) / s, 2) for k in ("pos_over_0_3m", "pos_over_0_3m_seen", "grade_other")}, "balls credited elsewhere",
                  sum(r["fuel_moved"] for r in R) // 2, "of", sum(r["fuel_all_a"] for r in R), "| another name for a second or more:", len(N), "stretches,", round(sum(r["seconds"] for r in N)), "s, of them confirmed in both",
                  round(sum(r["seconds"] for r in N if r["grade_a"] == r["grade_b"] == "C")), "s")
    print(f"{len(miss)} missing parts, see missing.txt" if miss else "nothing missing")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("lanes")
    p.add_argument("matches", type=Path)
    p.add_argument("--to", type=Path, required=True)
    p.add_argument("--new-env", default="{}")
    p.add_argument("--main-env", default='{"FRC_HEADINGS": 0}', help="the older version: no robot angle, because the kit holds the newest version's weights only")
    p.add_argument("--library", type=Path)
    p = sub.add_parser("report")
    p.add_argument("matches", type=Path)
    for k in ("--site", "--results", "--out"):
        p.add_argument(k, type=Path, required=True)
    a = ap.parse_args()
    {"lanes": lanes, "report": report}[a.cmd](a)


if __name__ == "__main__":
    main()
