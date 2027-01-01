"""scan.py <folder of match folders> [...]: the first look at every match of a finished event before it goes on the site. Tables only, no video; changes nothing.

Each folder holds <match>/meta.json and frames.json: staged/<event>, or with --event the site's data/dashboard.
FAULT  the files are wrong: do not release that match.   LOOK  somebody has to look at pictures.   "noted" is for the check log.
Exit code 1 when there is a FAULT. The limits stand below with what they came from (.claude/skills/check-event/limits.md)."""
import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

ABOVE, SHORT = 1, 25                    # fuel counted above / below the official total
NOBODY_AUTO = 30                        # autonomous fuel of an alliance without a source
NOBODY_EVENT = 0.08                     # the same over the whole event: find the cause first (docs/pipeline.md)
HUMAN_AUTO = 20                         # autonomous fuel with the human player, and more than half of it
STILL_MATCH, STILL_AUTO = (15, 2.5), (12, 0.5)      # fuel on so many metres or less
GAP_S = 15                              # seconds missing from the recording
ATTEMPTS, GRADES_CD = 0.6, 0.5          # assigned attempts for each fuel scored; share of the fuel with grade C or D
DEPOT = ((0.0, 0.75), (5.35, 6.55))     # blue depot in metres, along and across the field; red is turned by 180 degrees
X, Y = 16.541, 8.069
WORDS = ("tipped over", "mostly not recognised", "cannot be told apart", "cannot be shared between", "could not be counted for it",
         "out of the main camera's sight", "out of sight", "hidden")


def left_out(robot: dict) -> bool:
    return any(robot.get(k) for k in ("absent", "doubtful", "hidden", "withheld"))


def faults(folder: Path, m: dict) -> list[str]:
    """What cannot be: another match in the folder, a file missing, parts that do not add up to the alliance's count."""
    out = []
    if m.get("id") != folder.name:
        out.append(f"the file says {m.get('id')}")
    if not (folder / "frames.json").exists():
        out.append("no frames.json")
    for a in m["tables"]["alliance_fuel"]:
        v = [r.get("fuel_est") for r in m["tables"]["robot_fuel"] if r["period"] == a["period"] and r["alliance"] == a["alliance"]]
        parts = v + [a.get("human_player"), a.get("unattributed")]
        if a["period"] in ("auto", "total") and len(v) == 3 and None not in parts + [a.get("counter_balls")] and sum(parts) != a["counter_balls"]:
            out.append(f"{a['alliance']} {a['period']}: parts add up to {sum(parts)}, counted {a['counter_balls']}")
    return out


def on_depot(m: dict) -> list[tuple]:
    """(team, first second, last second): a box that rests 5 s or more on a depot. Robots drive over it; fuel lies there."""
    def inside(x, y):
        return any(DEPOT[0][0] <= a <= DEPOT[0][1] + .15 and DEPOT[1][0] <= b <= DEPOT[1][1] for a, b in ((x, y), (X - x, Y - y)))
    out = []
    for r in m["robots"].values():
        p = r.get("path")
        if not p or left_out(r):
            continue
        i, xs, ys = 0, p["x"], p["y"]
        while i < len(xs):
            j = i
            if xs[i] is not None and inside(xs[i], ys[i]):
                while j + 1 < len(xs) and xs[j + 1] is not None and abs(xs[j + 1] - xs[i]) < .25 and abs(ys[j + 1] - ys[i]) < .25:
                    j += 1
                a, b = ((p["f0"] + k * p["step"] - m["events"]["match_start"]) / m["fps"] for k in (i, j))
                if b - a >= 5:
                    out.append((r["team"], round(a), round(b)))
            i = j + 1
    return out


def looks(m: dict) -> tuple[list[str], list[str]]:
    """(what needs pictures, what is only noted) of one match."""
    look, note, tables, robots = [], [], m["tables"], m["robots"]
    for a in tables["alliance_fuel"]:
        side, n, h, u = a["alliance"], a.get("counter_balls") or 0, a.get("human_player") or 0, a.get("unattributed") or 0
        if a["period"] == "total" and not m.get("video_of_replayed_play"):
            o = (m.get("official") or {}).get(side) or {}
            t = (o.get("auto") or 0) + (o.get("teleop") or 0)
            if t and (n > t + ABOVE or t - n > SHORT):
                look.append(f"{side}: counted {n}, official {t}")
        if a["period"] == "auto":
            if u > NOBODY_AUTO:
                look.append(f"{side}: {u} of {n} autonomous fuel with nobody")
            if h >= HUMAN_AUTO and h > n / 2:
                look.append(f"{side}: {h} of {n} autonomous fuel with the human player")
    way = {r["slot"]: r for r in tables["robot_summary"]}
    for r in tables["robot_fuel"]:
        rule = {"total": ("distance_m", *STILL_MATCH), "auto": ("distance_auto_m", *STILL_AUTO)}.get(r["period"])
        if not rule or r.get("fuel_est") is None or left_out(robots[r["slot"]]):
            continue
        d = way.get(r["slot"], {}).get(rule[0])
        if d is not None and r["fuel_est"] >= rule[1] and d <= rule[2]:
            look.append(f"{r['team']}: {r['fuel_est']} fuel ({r['period']}) on {d / .3048:.1f} ft")
    for team, a, b in on_depot(m):
        look.append(f"{team}: box rests on the depot's fuel from {a} to {b} s")
    for r in robots.values():
        w = r.get("doubt_note") or ""
        if r.get("absent"):
            note.append(f"{r['team']} absent")
        elif left_out(r):
            note.append(f"{r['team']} " + ("on the field, no numbers" if w.startswith("On the field") else "may not have played"))
            if w.startswith("On the field") and not any(k in w for k in WORDS):
                look.append(f"{r['team']}: the page does not know the words of the note: {w[:80]}")
    cut = (m.get("broadcast_stalls") or {}).get("cut_s") or 0
    if cut > 3:
        (look if cut > GAP_S else note).append(f"{cut:.0f} s of repeated or frozen picture cut out")
    lost = sum(g.get("missing_s") or 0 for g in m.get("clock_gaps") or [])
    if lost > 3:
        (look if lost > GAP_S else note).append(f"{lost:.0f} s of the match missing from the recording")
    return look, note


def event(matches: list[dict]) -> tuple[str, list[str]]:
    """One line of shares over the event, and what stands out in them."""
    n, look, count, nobody, human = len(matches), [], defaultdict(int), defaultdict(int), defaultdict(int)
    seen, sure, named, ratio, fuel, weak, may, blind = [], 0, 0, [], 0, 0, defaultdict(list), 0
    for m in matches:
        total = [a for a in m["tables"]["alliance_fuel"] if a["period"] == "total"]
        for a in total:
            for d, k in ((count, "counter_balls"), (nobody, "unattributed"), (human, "human_player")):
                d[a["alliance"]] += a.get(k) or 0
        seen += [r.get("detected_frac") or 0 for r in m["tables"]["robot_summary"]]
        names = m.get("identity_certainty") or {}
        blind += not names.get("matcher_decision")
        for r in (names.get("robots") or {}).values():
            sure, named = sure + (r.get("confirmed_s") or 0), named + (r.get("named_s") or 0)
        rows = [r for r in m["tables"]["robot_fuel"] if r["period"] == "total" and r.get("fuel_est") is not None]
        fuel += sum(r["fuel_est"] for r in rows)
        weak += sum(r["fuel_est"] for r in rows if r.get("confidence") in ("C", "D"))
        balls = sum(a.get("counter_balls") or 0 for a in total)
        if balls and len(rows) == 6:
            ratio.append(sum((r.get("hub_launches_detected") or 0) + (r.get("hub_launches_shared") or 0) for r in rows) / balls)
        for r in m["robots"].values():
            if r.get("doubtful") and not (r.get("doubt_note") or "").startswith("On the field"):
                may[r["team"]].append(m["id"].split("_")[-1])
    allfuel = max(1, sum(count.values()))
    share, cd = sum(nobody.values()) / allfuel, weak / max(1, fuel)
    people = {k: human[k] / max(1, count[k]) for k in count}
    if share > NOBODY_EVENT:
        look.append(f"{100 * share:.1f} % of the event's fuel with nobody: find the cause first")
    if ratio and statistics.median(ratio) < ATTEMPTS:
        look.append(f"only {statistics.median(ratio):.2f} attempts given to a robot for each fuel scored (limit {ATTEMPTS})")
    if cd > GRADES_CD:
        look.append(f"{100 * cd:.0f} % of the fuel has grade C or D (limit {100 * GRADES_CD:.0f})")
    if blind > n / 2:
        look.append(f"the photo matcher is missing in the name grades of {blind} of {n} matches")
    if len(people) == 2 and (min(people.values()) > .15 or max(people.values()) > max(.08, 2.5 * min(people.values()))):
        look.append("human players' share high or uneven: " + ", ".join(f"{k} {100 * v:.0f} %" for k, v in sorted(people.items())))
    look += [f"{t} 'may not have played' in {len(v)} matches ({', '.join(v)}): absent or unreadable?" for t, v in may.items() if len(v) > 2]
    line = (f"{n} matches | seen {100 * sum(seen) / max(1, len(seen)):.0f} % | names confirmed {100 * sure / max(1, named):.0f} % | nobody's fuel {100 * share:.1f} % | "
            + (f"attempts per fuel {statistics.median(ratio):.2f} | " if ratio else "") + f"grade C or D {100 * cd:.0f} %")
    return line, look


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path, nargs="+")
    ap.add_argument("--event", default="", help="only matches of this event, for a folder that holds many")
    a, bad = ap.parse_args(argv), False
    for folder in a.folder:
        matches, lines, noted = [], [], []
        for p in sorted(folder.glob((a.event + "_*" if a.event else "*") + "/meta.json")):
            m = json.loads(p.read_text())
            short = p.parent.name.split("_")[-1]
            f = faults(p.parent, m)
            look, note = looks(m)
            bad |= bool(f)
            lines += [f"FAULT {short} {x}" for x in f] + [f"LOOK {short} {x}" for x in look]
            noted += [f"{short} {x}" for x in note]
            matches.append(m)
        if not matches:
            print(f"{folder}: no matches")
            bad = True
            continue
        line, look = event(matches)
        print(f"== {a.event or folder.name}: {line}", *(f"LOOK event: {x}" for x in look), *lines, "noted: " + ("; ".join(noted) or "-"), sep="\n")
    return int(bad)


if __name__ == "__main__":
    raise SystemExit(main())
