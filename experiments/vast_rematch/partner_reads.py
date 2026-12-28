"""partner_reads.py <event folder> [match ...] [--least 8]: names swapped between two robots of an alliance, seen in the bumper reads; run before an event is staged.

A line for every run of clear reads of one partner's number on the track that carries another partner's name: match, track, name, number read, how often, first and last
second of the match, how many clear reads of its own name the track has in that time, and how many of its own number the partner's track has. A number read on both tracks at
the same time is a reading mistake: a run is a hit only when --least of its reads follow each other with no read of that number on the partner's own track between them. Runs shorter than --least are only counted: two numbers that look alike give a few.
<event folder> is a queue folder with data/out/<match>; when it has staged/<event>/, only those matches are looked at. Nothing is changed.
"""
import argparse
import csv
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

FPS = 30      # tracks and reads count frames of the 30 fps timeline
GAP = 15.0      # seconds without a read of the partner's number: a new run


def clear_reads(scores: Path, need: float, alliance: dict[str, str]) -> dict[int, list]:
    """Frame -> [(box, team read)], the reads the tracker itself may use."""
    out: dict[int, list] = {}
    for r in csv.DictReader(scores.open()):
        team = (r.get("counts_as") or "").strip() or r["pred"]
        if float(r["margin"] or 0) >= need and team in alliance and not any(r.get(k) == "1" for k in ("doubt", "other", "unlikely")):
            out.setdefault(int(r["frame"]), []).append(([float(r[k]) for k in ("x0", "y0", "x1", "y1")], team))
    return out


def runs(match: Path) -> list[dict] | None:
    """Runs of a partner's number on one track, longest first; None without reads or tracks."""
    if not (match / "auto_read_scores.csv").exists() or not (match / "tracks.csv").exists():
        return None
    auto = json.loads((match / "auto_reads.json").read_text())
    start = json.loads((match / "overlay_summary.json").read_text())["events"]["match_start"]
    alliance = {str(t): a for a, teams in auto["teams"].items() for t in teams}
    reads = clear_reads(match / "auto_read_scores.csv", auto["settings"]["read_margin"], alliance)
    tracks: dict[tuple, list] = {}
    for r in csv.DictReader((match / "tracks.csv").open()):
        here = reads.get(int(r["frame"]))
        if not here or r["status"] != "detected" or not r["x0"]:
            continue
        box = [float(r[k]) for k in ("x0", "y0", "x1", "y1")]
        for b, team in here:
            if max(abs(p - q) for p, q in zip(box, b)) < 2 and alliance.get(r["team"]) == alliance[team]:
                tracks.setdefault((r["slot"], r["team"]), []).append(((int(r["frame"]) - start) / FPS, team))
    out = []
    for (slot, name), seen in tracks.items():
        for other in {t for _, t in seen} - {name}:
            run: list[float] = []
            for s in sorted(s for s, t in seen if t == other) + [float("inf")]:
                if run and s - run[-1] > GAP:
                    own = sum(t == name and run[0] <= u <= run[-1] for u, t in seen)
                    there = [u for (_, n), v in tracks.items() if n == other for u, t in v if t == other and run[0] <= u <= run[-1]]
                    alone = max(Counter(sum(u <= t for u in there) for t in run).values())      # reads between two of the partner's own
                    out.append({"slot": slot, "name": name, "read": other, "n": len(run), "from": run[0], "to": run[-1], "own": own, "partner": len(there), "alone": alone})
                    run = []
                run.append(s)
    return sorted(out, key=lambda x: -x["n"])


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder", type=Path)
    a.add_argument("matches", nargs="*")
    a.add_argument("--least", type=int, default=8)
    a.add_argument("--procs", type=int, default=8)
    a = a.parse_args()
    out = a.folder / "data" / "out"
    ids = a.matches or sorted(p.name for p in a.folder.glob("staged/*/*_*") if p.is_dir()) or sorted(p.name for p in out.iterdir() if p.is_dir())
    hits = short = mistakes = without = 0
    with ProcessPoolExecutor(a.procs) as pool:
        for m, found in zip(ids, pool.map(runs, [out / m for m in ids])):
            if found is None:
                without += 1
                continue
            for x in found:
                if x["n"] < a.least:
                    short += 1
                    continue
                hit = x["alone"] >= a.least
                hits += hit
                mistakes += not hit
                print(f"{'PARTNER READS' if hit else 'no hit:'} {m}: track {x['slot']} named {x['name']}, read as {x['read']} {x['n']} times, {x['from']:.1f} to {x['to']:.1f} s; "
                      f"in that time {x['own']} reads of its own name there and {x['partner']} of {x['read']} on the track of that name, {x['alone']} reads with none of those between them")
    print(f"PARTNER READS: {len(ids)} matches, {hits} hits of {a.least} reads or more, {mistakes} runs that are reading mistakes, {short} shorter ones" + (f", {without} without reads or tracks" if without else ""))


if __name__ == "__main__":
    main()
