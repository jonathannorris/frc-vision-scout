"""quality_check.py: numbers that show whether something went wrong in a match, and the list of matches worth a look.

  quality_check.py measure DIR [DIR ...] --out measures.csv [--data DIR]    one row per match (folders with <match>/meta.json + frames.json)
  quality_check.py limits measures.csv --out limits.json                    limits from matches we have (see LIMITS)
  quality_check.py list measures.csv --limits limits.json [--out list.csv]  the suspicious ones, the worst first, with the reasons in words

--data: folders with the pipeline's own <match>/ files (lanes/*/data/out), for the camera checks that the export does not hold.
A match on the list is not wrong; it is one to look at. Two kinds of limits: fixed ones, for what cannot be, and the ends of the spread of the
matches on the site (about the worst 2 %, quality_limits.json, 22 Dec 2026), counted per broadcast kind, because one camera sees less than another.
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from itertools import groupby
from pathlib import Path

FT20 = 20 * 0.3048                              # m/s
FIELD = (16.54, 8.07)                           # m
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
# name: (side that is suspicious, fixed limit or None, share of the known matches beyond the limit or None, words)
LIMITS = {
    "files_missing": ("high", 0, None, "files or parts missing"),
    "match_s_off": ("high", 6.0, None, "record is {v:.0f} s off the usual length of this event"),
    "cut_s": ("high", 12.0, None, "{v:.0f} s of broadcast stalls cut out"),
    "seen": ("low", None, 0.02, "robots in sight only {v:.0%} of the time"),
    "seen_worst": ("low", None, 0.02, "one robot in sight only {v:.0%} of the time"),
    "unknown": ("high", None, 0.04, "name unknown {v:.0%} of the time"),
    "confirmed": ("low", None, 0.02, "name confirmed only {v:.0%} of the time"),
    "names_to_check": ("high", 0, None, "{v:.0f} alliance(s) whose names the pipeline itself doubts"),
    "absent": ("high", 0, None, "{v:.0f} robot(s) recorded as absent"),
    "fewer_robots": ("high", 0, None, "{v:.0f} robot(s) without a track although not recorded as absent"),
    "maybe_absent": ("high", 0, None, "{v:.0f} robot(s) in sight under 15 %: absent, or never found"),
    "extra_robot": ("high", 0.05, None, "four or more robots of one colour in {v:.0%} of the frames"),
    "fast_s": ("high", 0.2, None, "faster than 20 ft/s for {v:.1f} s"),
    "outside": ("high", 0.01, None, "{v:.1%} of the seen positions lie off the field"),
    "on_top": ("high", None, 0.02, "two partners on one spot for {v:.0f} s"),
    "launches_per_ball": ("low", None, 0.02, "only {v:.2f} launches at the hub per ball scored"),
    "no_source": ("high", None, 0.02, "{v:.0%} of the balls without a source"),
    "bar_off": ("high", 0.12, None, "score bar and official count {v:.0%} apart"),
    "sum_off": ("high", 0, None, "robots + human player + no source is not the counter ({v:.0f} balls)"),
    "shift_gaps": ("high", 0.10, None, "shift reading empty for {v:.0%} of teleop"),
    "fit_failed": ("high", 0, None, "the camera fit puts robots where robots cannot be"),
    "start_off_m": ("high", 1.0, None, "robots stand {v:.1f} m off the usual line at the start"),
    "view_fit_m": ("high", None, 0.03, "an alliance camera disagrees with the field camera by {v:.2f} m"),
    "views_unused": ("high", 0, None, "{v:.0f} alliance view(s) without a usable camera fit"),
}


def kind(meta: dict) -> str:
    """The kind of broadcast a match is compared within."""
    b = meta.get("broadcast") or {}
    if b.get("bar") == "small_top":
        return "championship"
    if b.get("bar") == "large_full_top":
        return "one camera, tall bar"
    if b and not b.get("end_views"):
        return "one camera"
    return "split"


def runs(mask, least: int) -> int:
    """Frames in unbroken stretches of at least `least`."""
    return sum(n for on, g in groupby(mask) if on and (n := len(list(g))) >= least)


def measure(d: Path, data: Path | None = None) -> dict:
    m = d.name
    r: dict = {"match": m, "event": m.split("_")[0]}
    try:
        meta, fr = json.loads((d / "meta.json").read_text()), json.loads((d / "frames.json").read_text())
    except (OSError, ValueError) as e:
        return {**r, "files_missing": 1, "missing": type(e).__name__}
    miss = [k for k in ("tracks", "overlay", "launches", "fuel") if not fr.get(k)] + [k for k in ("robots", "tables", "events", "official") if not meta.get(k)]
    r.update(kind=kind(meta), files_missing=len(miss), missing=" ".join(miss))
    fps, ev, bs = fr["fps"], meta["events"], meta.get("broadcast_stalls") or {}
    r["cut_s"] = bs.get("cut_s") or 0
    r["match_s"] = round((ev["match_end"] - ev["match_start"]) / fps - r["cut_s"], 2)
    T, info = fr.get("tracks") or {}, meta.get("robots") or {}
    gone = {s for s, x in info.items() if x.get("identity_method") == "absent"}
    r["absent"] = len(gone)
    r["fewer_robots"] = sum(s not in T and s not in gone for s in SLOTS)
    seen_n = all_n = unk = conf = graded = fast = out = 0
    shares = []
    for s, t in T.items():
        if s in gone:
            continue
        st = t.get("pos_state") or t.get("status")
        n = len(st)
        k = n - st.count("c") - st.count("-")      # "-": no place at all
        shares.append(k / max(n, 1))
        seen_n, all_n = seen_n + k, all_n + n
        if t.get("id_state"):
            graded, unk, conf = graded + n, unk + t["id_state"].count("U"), conf + t["id_state"].count("C")
        fast += runs([(v or 0) > FT20 and c != "c" for v, c in zip(t["sp"], st)], max(2, round(0.2 * fps)))
        out += sum(c != "c" and x is not None and not (-0.3 < x < FIELD[0] + 0.3 and -0.3 < y < FIELD[1] + 0.3) for x, y, c in zip(t["x"], t["y"], st))
    r["seen"], r["seen_worst"] = round(seen_n / max(all_n, 1), 4), round(min(shares, default=0), 4)
    r["maybe_absent"] = sum(x < 0.15 for x in shares)
    if graded:
        r["unknown"], r["confirmed"] = round(unk / graded, 4), round(conf / graded, 4)
    r["fast_s"], r["outside"] = round(fast / fps, 2), round(out / max(seen_n, 1), 5)
    top = 0
    for al in "RB":
        P = [t for s, t in T.items() if s[0] == al and s not in gone]
        for i in range(len(P)):
            for j in range(i):
                a, b = P[i], P[j]
                sa, sb = (q.get("pos_state") or q["status"] for q in (a, b))
                top += runs([ca != "c" and cb != "c" and x is not None and u is not None and abs(x - u) < 0.3 and abs(y - v) < 0.3
                             for x, y, u, v, ca, cb in zip(a["x"], a["y"], b["x"], b["y"], sa, sb)], round(0.5 * fps))
    r["on_top"] = round(top / fps, 1)
    r["names_to_check"] = sum(bool((meta.get("identity_check") or {}).get(a, {}).get("needs_check")) for a in ("red", "blue"))
    tot = [x for x in (meta.get("tables") or {}).get("alliance_fuel") or [] if x["period"] == "total"]
    balls = sum(x["counter_balls"] or 0 for x in tot)
    r["balls"] = balls
    r["sum_off"] = sum(abs((x["counter_balls"] or 0) - (x["robots_est"] or 0) - (x["human_player"] or 0) - (x["unattributed"] or 0)) for x in tot)
    F = (fr.get("launches") or {}).get("fields") or []
    if "target" in F and balls >= 40:
        i = F.index("target")
        r["launches_per_ball"] = round(sum(x[i] == "own_hub" for x in fr["launches"]["rows"]) / balls, 3)
    if balls >= 40:
        r["no_source"] = round(sum(x["unattributed"] or 0 for x in tot) / balls, 4)
        off = sum(sum(v or 0 for v in (meta.get("official") or {}).get(a, {}).values()) for a in ("red", "blue"))
        r["bar_off"] = round(abs(off - balls) / max(off, 1), 4) if off else ""
    sh, t0, t1 = (fr.get("overlay") or {}).get("shift_num") or [], ev.get("teleop_start"), ev["match_end"]
    if sh and t0:
        ends = [x[0] for x in sh[1:]] + [fr["frames"]]
        r["shift_gaps"] = round(sum(max(0, min(e, t1) - max(f, t0)) for (f, v), e in zip(sh, ends) if v is None) / max(t1 - t0, 1), 4)
    av = meta.get("alliance_views") or {}
    if av.get("setting") == "on" and r["kind"] == "split":
        r["views_unused"] = sum(not v for v in (av.get("used") or {}).values())
    if data:
        measure_data(r, next((p for p in (data / m, *data.glob(f"*/data/out/{m}")) if p.is_dir()), None), ev)
    return r


def measure_data(r: dict, o: Path | None, ev: dict) -> None:
    """What only the pipeline's own files show: the camera fit against the robots, more robots than there can be."""
    if o is None:
        return
    try:
        c = json.loads((o / "calibration_robot_check.json").read_text())
        r["fit_failed"] = int(not c["passed"])
        s = c.get("start_median_x_m") or {}
        if s.get("red") is not None and s.get("blue") is not None:
            r["start_red_x"], r["start_blue_x"] = s["red"], s["blue"]
    except (OSError, ValueError, KeyError):
        pass
    n = defaultdict(lambda: [0, 0])
    try:
        new = {}
        if (o / "box_colours.json").exists():       # boxes whose colour was corrected (frc_vision_scout/box_colours.py)
            c = json.loads((o / "box_colours.json").read_text())
            if c["detections_bytes"] == (o / "detections.csv").stat().st_size:
                new = {i: al for al, rows in c["rows"].items() for i in rows}
        with open(o / "detections.csv", newline="") as fh:
            for i, x in enumerate(csv.DictReader(fh)):
                f = int(x["frame"])
                if float(x["conf"]) >= 0.5 and ev["match_start"] <= f < ev["match_end"]:
                    n[f][new.get(i, x["alliance"]) == "blue"] += 1
        r["extra_robot"] = round(sum(max(v) > 3 for v in n.values()) / max(ev["match_end"] - ev["match_start"], 1), 4)
    except OSError:
        pass
    try:
        e = json.loads((o.parents[1] / "work" / o.name / "identity" / "end_pose.json").read_text())
        a = [(v.get("agreement") or {}).get("med_m") for v in (e.get("pose") or e).values() if isinstance(v, dict)]
        if any(x is not None for x in a):
            r["view_fit_m"] = max(x for x in a if x is not None)
    except (OSError, ValueError):
        pass


def median(v: list) -> float:
    v = sorted(v)
    return v[len(v) // 2]


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def read(p: Path) -> list[dict]:
    with open(p, newline="") as fh:
        return list(csv.DictReader(fh))


def by_event(rows: list[dict], known: dict | None = None) -> dict:
    """Usual match length per event. With few matches of an event here, the known one, else the median of all."""
    ev = defaultdict(list)
    for x in rows:
        if num(x.get("match_s")):
            ev[x["event"]].append(num(x["match_s"]))
    every = median([v for x in ev.values() for v in x])
    return {e: median(v) if len(v) >= 10 else (known or {}).get(e, (known or {}).get("*", every)) for e, v in ev.items()} | {"*": (known or {}).get("*", every)}


def limits(rows: list[dict]) -> dict:
    out: dict = {"length": by_event(rows), "limits": {}, "from": len(rows)}
    for k, (side, fixed, share, _) in LIMITS.items():
        if share is None:
            continue
        for g in sorted({x["kind"] for x in rows if x.get("kind")}):
            v = sorted(y for x in rows if x.get("kind") == g and (y := num(x.get(k))) is not None)
            if len(v) >= 50:
                i = int(share * len(v))
                out["limits"].setdefault(k, {})[g] = v[i] if side == "low" else v[-1 - i]
        if k in out["limits"]:
            pick = min if side == "low" else max
            out["limits"][k]["*"] = pick(out["limits"][k].values())
    return out


def suspicious(rows: list[dict], lim: dict, least: float = 1.0) -> list[dict]:
    """Matches with at least `least` points. Half a point: a thing the pipeline handles itself (a stall cut out, a robot recorded as absent, names
    it doubts, a view without a fit). One: beyond a limit. Three: broken."""
    usual, out = by_event(rows, lim["length"]), []
    for x in rows:
        if num(x.get("match_s")) is not None:
            x["match_s_off"] = abs(num(x["match_s"]) - usual.get(x["event"], usual["*"]))
        why, points = [], 0.0
        for k, (side, fixed, _, words) in LIMITS.items():
            v = num(x.get(k))
            w = lim["limits"].get(k, {})
            b = fixed if fixed is not None else w.get(x.get("kind"), w.get("*"))
            if v is None or b is None or not (v < b if side == "low" else v > b):
                continue
            why.append(words.format(v=v) + (f" ({x['missing']})" if k == "files_missing" else ""))
            points += 3 if k in ("files_missing", "fit_failed", "sum_off", "fewer_robots") else 0.5 if k in ("names_to_check", "absent", "cut_s", "views_unused") else 1
        if points >= least:
            out.append({"match": x["match"], "points": points, "why": "; ".join(why)})
    return sorted(out, key=lambda r: (-r["points"], r["match"]))


def write(p: Path, rows: list[dict]) -> None:
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, keys)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("measure")
    p.add_argument("dirs", nargs="+", type=Path)
    p.add_argument("--data", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("limits")
    p.add_argument("measures", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("list")
    p.add_argument("measures", type=Path)
    p.add_argument("--limits", type=Path, required=True)
    p.add_argument("--least", type=float, default=1.0, help="points a match needs to be listed; 0.5 lists every remark")
    p.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.cmd == "measure":
        ds = [d for x in a.dirs for d in sorted(x.iterdir()) if d.is_dir() and (d.name[:4].isdigit() and "_" in d.name)]
        rows = [measure(d, a.data) for d in ds]
        write(a.out, rows)
        print(f"{len(rows)} matches measured")
    elif a.cmd == "limits":
        a.out.write_text(json.dumps(limits(read(a.measures)), indent=1))
    else:
        rows = read(a.measures)
        bad = suspicious(rows, json.loads(a.limits.read_text()), a.least)
        for r in bad:
            print(f"{r['match']:<18} {r['points']:.1f}  {r['why']}")
        print(f"{len(bad)} of {len(rows)} matches to look at", file=sys.stderr)
        if a.out and bad:
            write(a.out, bad)


if __name__ == "__main__":
    main()
