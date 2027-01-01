"""name_check.py <staged event folder> --data <data/out> [--least 5] [--all]: stretches in which a robot's track shows a partner's number. Reads tables only, no video.

partner_reads.py (experiments/vast_rematch) goes by clear bumper reads alone. This one also takes doubted reads from a margin of 15 on (black bumpers) and the photo matcher's answers,
which found two exchanges it had passed. A hit is a stretch of 4 s or more, with no gap over 4 s, in which the partner is seen 8 times or more and the robot's own number at most a quarter
as often. A hit is no proof: the partner may only stand behind the robot. Look at the video (.claude/skills/check-robot-names). --least: hide stretches with less fuel than this."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

READ, DOUBTED, GAP_S, LONG_S, SIGHTS = 10, 15, 4, 4, 8
BOX = ("x0", "y0", "x1", "y1")


def sights(teams: dict, scores: list[dict], photos: list[dict]) -> dict[int, list]:
    """Frame -> [(box, team, number | photo)]"""
    out = defaultdict(list)
    for r in scores:
        team = (r.get("counts_as") or "").strip() or r["pred"]
        if team in teams and float(r["margin"] or 0) >= (DOUBTED if r.get("doubt") == "1" else READ) and "1" not in (r.get("other"), r.get("unlikely")):
            out[int(r["frame"])].append(([float(r[k]) for k in BOX], team, "number"))
    for r in photos:
        if r["margin"] >= READ and str(r["team"]) in teams:
            out[int(r["frame"])].append((r["box"], str(r["team"]), "photo"))
    return out


def on_tracks(seen: dict, rows, teams: dict) -> dict:
    """(slot, the track's team) -> [(frame, team seen, number | photo)], where the box is the track's own."""
    out = defaultdict(list)
    for r in rows:
        here = seen.get(int(r["frame"]))
        if not here or not r["x0"]:
            continue
        name = r["team"].split(".")[0]
        for box, team, how in here:
            if teams.get(name) == teams[team] and max(abs(float(r[k]) - b) for k, b in zip(BOX, box)) < 3:
                out[r["slot"], name].append((int(r["frame"]), team, how))
    return out


def stretches(track: list[tuple], own: str, fps: float) -> list[tuple]:
    """(partner, first frame, last frame, numbers, photos, own sights) for every hit on one track."""
    out = []
    for partner in sorted({t for _, t, _ in track} - {own}):
        run = []
        for f, how in sorted((f, h) for f, t, h in track if t == partner) + [(float("inf"), "")]:
            if run and f - run[-1][0] > GAP_S * fps:
                a, b = run[0][0], run[-1][0]
                mine = sum(a <= x <= b and t == own for x, t, _ in track)
                if b - a >= LONG_S * fps and len(run) >= SIGHTS and mine * 4 <= len(run):
                    out.append((partner, a, b, sum(h == "number" for _, h in run), sum(h == "photo" for _, h in run), mine))
                run = []
            run.append((f, how))
    return out


def fuel_at(steps: list, frame: int) -> int:
    """The robot's fuel at a frame, from frames.json's steps [frame, [estimate, ...]]."""
    return next((v[0] for f, v in reversed(steps or []) if f <= frame and v and v[0] is not None), 0)


def match(page: Path, data: Path) -> list[tuple]:
    reads, meta = (json.loads(p.read_text()) for p in (data / "auto_reads.json", page / "meta.json"))
    teams = {str(t): side for side, v in reads["teams"].items() for t in v}
    photos = data / "match_reads.json"
    with open(data / "auto_read_scores.csv", newline="") as fh:
        seen = sights(teams, list(csv.DictReader(fh)), json.loads(photos.read_text())["reads"] if photos.exists() else [])
    with open(data / "tracks.csv", newline="") as fh:
        tracks = on_tracks(seen, csv.DictReader(fh), teams)
    start, fps, fuel, out = meta["events"]["match_start"], meta["fps"], None, []
    for (slot, own), track in tracks.items():
        r = meta["robots"].get(slot) or {}
        if str(r.get("team")) != own:
            raise ValueError(f"tables of another run: {slot} is {own} in tracks.csv and {r.get('team')} on the page")
        if any(r.get(k) for k in ("absent", "doubtful", "withheld")):
            continue
        for partner, a, b, n, p, mine in stretches(track, own, fps):
            if a < meta["events"]["match_end"]:
                fuel = fuel or json.loads((page / "frames.json").read_text())["fuel"]
                out.append((fuel_at(fuel.get(slot), b) - fuel_at(fuel.get(slot), a), slot, own, partner, (a - start) / fps, (b - start) / fps, n, p, mine))
    return sorted(out, reverse=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("staged", type=Path)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--least", type=int, default=5)
    ap.add_argument("--all", action="store_true")
    a, n, hits = ap.parse_args(argv), 0, []
    for p in sorted(a.staged.glob("*/meta.json")):
        try:
            hits += [(h[0], p.parent.name.split("_")[-1], *h[1:]) for h in match(p.parent, a.data / p.parent.name)]
            n += 1
        except (FileNotFoundError, ValueError) as err:
            print(f"NOT CHECKED {p.parent.name}: {err}")
    print(f"{a.staged.name}: {n} matches, {len(hits)} stretches with a partner's number, in {len({h[1] for h in hits})} matches")
    for fuel, m, slot, own, partner, s, e, num, pho, mine in sorted(hits, reverse=True):
        if a.all or fuel >= a.least:
            print(f"LOOK {m} {slot} named {own}, seen as {partner} from {s:.0f} to {e:.0f} s: {num} numbers, {pho} photos, its own {mine}; {fuel} fuel in it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
