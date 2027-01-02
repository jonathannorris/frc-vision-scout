"""Which robots have a turret, and which fixed shooters are wide, from all exported matches of a season. No video is read.

    python experiments/robot_types/season/season_types.py measure <work folder>          # reads data/dashboard, some 5 minutes with 3 processes
    python experiments/robot_types/season/season_types.py decide <work folder> [list.json] # verdicts, table, and the list the 3D replay uses

measure writes one line per robot and match: every scoring attempt at the own hub with a confirmed name and a detected robot:
frame, angle from the chassis to the hub (only where the heading pass is sure of the angle), speed, distance.
decide:
  turret   a fixed shooter aims by turning the robot, so the hub always lies at the same angle to the chassis; for a turret the angle
           changes from burst to burst. A burst: attempts closer than 1.5 s. Within each event and alliance (a shooter mounted at an
           angle, a robot that was rebuilt, or a camera side on which the heading pass is some degrees off must not look like a
           turret) the bursts' mean directions, modulo a quarter turn, are compared pair by pair: 1 = always the same angle, 0 = any
           angle. The groups' values are averaged by their size. Used: bursts of 5 or more attempts with the robot standing (under
           0.4 m/s), over 1 m from the hub, in groups of 5 bursts or more. A team with too few of these is judged on all its bursts
           under 1.6 m/s, which can only say "fixed": there a wrong name or a stray attempt looks like a turret. "Turns"
           must also hold: without any one match (up to HOLD), in each large group by itself, and for an eighth of a turn instead of a
           quarter (a robot with two fixed directions half a quarter apart). LIMITS has the limits; between them: "not clear".
  wide     a fixed shooter whose fuel leaves fast and side by side. Logistic fit on the described fixed robots (fuel a second
           within a run of attempts, share of attempts within 45 ms of the one before); "wide" at 90 % or more. A low value
           does not prove a single shooter: those teams stay "fixed".
The angle is right to a quarter turn only, which is enough here. Truth for the fit: robot_profiles*.json, described by a Claude
agent from match video, not confirmed by a person. Standard library only."""
from __future__ import annotations

import cmath
import collections
import csv
import glob
import json
import math
import os
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "dashboard"
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
# described as fixed from a few frames, but turning in every look at the angles (Dec 2026 and here): not used as truth
DISPUTED = {"2609", "2702"}
# (attempts' greatest speed m/s, least attempts a burst, least weight, "turns" up to, "fixed" from), tried in this order
LIMITS = ((0.4, 5, 10, 0.17, 0.50), (1.6, 1, 25, None, 0.40))
HOLD = 0.25                  # "turns" without any one match: up to this
LARGE, AGAINST = 9, 0.50     # a group of this weight and this much alike speaks against "turns"
WIDE_MIN = 0.90


def one(match: str) -> list:
    """[match, slot, team, fps, [[frame, angle to the hub or None, speed m/s, distance m], ...]] for each robot of a match."""
    try:
        fr = json.loads((DATA / match / "frames.json").read_text())
        me = json.loads((DATA / match / "meta.json").read_text())
    except (OSError, ValueError):
        return []
    la, head, f0, fps, out = fr["launches"], fr.get("headings"), fr["tracks_f0"], fr["fps"], []
    col = {k: i for i, k in enumerate(la["fields"])}
    hub = json.loads((DATA / "field.json").read_text())["hub"]
    for s in SLOTS:
        t, h = fr["tracks"].get(s), ((head or {}).get("robots") or {}).get(s)
        if not t or not t.get("id_ok"):
            continue
        hx, hy = hub["red" if s[0] == "R" else "blue"]
        rows, half = [], round(fps / 2) // 2
        for f in sorted(r[col["launch_frame"]] for r in la["rows"] if r[col["slot"]] == s and r[col["target"]] == "own_hub"):
            i = f - f0
            if not 0 <= i < len(t["x"]) or t["x"][i] is None or t["status"][i] != "d" or t["id_ok"][i] != "1":
                continue
            a, b = max(0, i - half), min(len(t["x"]) - 1, i + half)
            if t["x"][a] is None or t["x"][b] is None:
                continue
            x, y, rel = t["x"][i], t["y"][i], None
            speed = math.hypot(t["x"][b] - t["x"][a], t["y"][b] - t["y"][a]) * fps / max(1, b - a)
            if h:
                k = (f - head["f0"]) / head["step"]
                for j in sorted({math.floor(k), math.ceil(k)}, key=lambda q: abs(q - k)):
                    if 0 <= j < len(h["deg"]) and h["deg"][j] is not None and h["sure"][j] in "fa":
                        rel = round((math.degrees(math.atan2(hy - y, hx - x)) - h["deg"][j]) % 360, 1)
                        break
            rows.append([f, rel, round(speed, 2), round(math.hypot(hx - x, hy - y), 2)])
        if rows:
            out.append([match, s, str((me["robots"].get(s) or {}).get("team")), fps, rows])
    return out


def measure(work: Path) -> None:
    ids = sorted(p.parent.name for p in DATA.glob("*_*/frames.json"))
    with Pool(3) as pool, open(work / "attempts.jsonl", "w") as f:
        for rows in pool.imap_unordered(one, ids, chunksize=20):
            f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    print(len(ids), "matches read")


def bursts(rows: list, fps: float) -> list:
    """Attempts with a known angle, split where more than 1.5 s lie between two; one entry per frame."""
    out, last = [], None
    for r in rows:
        if r[1] is None or (last is not None and r[0] == last):
            continue
        if last is None or r[0] - last > 1.5 * fps:
            out.append([])
        out[-1].append(r)
        last = r[0]
    return out


def sameness(groups: dict, vmax: float, least: int, folds: int = 4, without: str | None = None) -> tuple[float, int]:
    """(how alike the angles are within a group, 0 to 1, slightly under 0 by chance; its weight, bursts less one per group).
    groups: {(event, alliance): [(match, burst), ...]}; folds: 4 = angles modulo a quarter turn; without: leave this match out."""
    total = weight = 0.0
    for bs in groups.values():
        z = []
        for m, b in bs:
            if m == without:
                continue
            g = [r for r in b if r[2] < vmax and r[3] > 1]
            v = sum(cmath.rect(1, math.radians(folds * r[1])) for r in g)
            if len(g) >= least and abs(v) > 1e-6:
                z.append(v / abs(v))
        n = len(z)
        if n >= 5:
            total += (abs(sum(z)) ** 2 - n) / n          # mean of cos(folds x difference) over all pairs, times n - 1
            weight += n - 1
    return (total / weight if weight else 0.0), int(weight)


def holds(groups: dict, vmax: float, least: int) -> bool:
    """Whether "turns" stands without any one match, in every large group, and for two directions an eighth of a turn apart."""
    if any(sameness(groups, vmax, least, without=m)[0] > HOLD for m in {m for bs in groups.values() for m, _ in bs}):
        return False
    if any(c >= AGAINST and n >= LARGE for c, n in (sameness({k: bs}, vmax, least) for k, bs in groups.items())):
        return False
    return sameness(groups, vmax, least, folds=8)[0] < AGAINST


def speed_of(runs: list) -> tuple[float, float] | None:
    """(fuel a second, share together) over the matches with 5 attempts or more and 4 gaps under a second."""
    close = near = 0
    secs = 0.0
    for fps, rows in runs:
        g = [(b[0] - a[0]) / fps for a, b in zip(rows, rows[1:])]
        g = [q for q in g if q < 1]
        if len(rows) >= 5 and len(g) >= 4:
            close, near, secs = close + sum(q < .045 for q in g), near + len(g), secs + sum(g)
    return (near / max(.1, secs), close / near) if near else None


def logistic(data: list, l2: float = .3) -> list:
    w = [0.0, 0.0, 0.0]
    for _ in range(4000):
        g = [0.0, 0.0, 0.0]
        for v, y in data:
            p = chance(w, v)
            g = [a + (y - p) * b for a, b in zip(g, v)]
        w = [a + .05 * (b - (l2 * a if i else 0)) for i, (a, b) in enumerate(zip(w, g))]
    return w


def chance(w: list, v: tuple) -> float:
    return 1 / (1 + math.exp(-sum(a * b for a, b in zip(w, v))))


def described() -> dict:
    out = collections.defaultdict(set)
    for f in glob.glob(str(ROOT / "experiments" / "synthetic" / "robot_profiles*.json")):
        for t, p in json.loads(Path(f).read_text()).items():
            out[t].add(p["shooter"]["kind"])
    return out


def decide(work: Path, listing: str | None) -> None:
    per, runs, matches = collections.defaultdict(lambda: collections.defaultdict(list)), collections.defaultdict(list), set()
    for line in open(work / "attempts.jsonl"):
        m, slot, t, fps, rows = json.loads(line)
        per[t][m.split("_")[0], slot[0]] += [(m, b) for b in bursts(rows, fps)]
        runs[t].append((fps, rows))
        matches.add(m)
    verdict, seen = {}, {}
    for t, g in per.items():
        for vmax, least, enough, turn, fixed in LIMITS:
            c, n = sameness(g, vmax, least)
            if n >= enough:
                seen[t] = (c, n, "standing" if vmax < 1 else "all")
                verdict[t] = "fixed" if c >= fixed else "turns" if turn is not None and c <= turn and holds(g, vmax, least) else "not_clear"
                break
    truth, feat = described(), {}
    for t, r in runs.items():
        v = speed_of(r)
        if v and sum(len(x) for _, x in r) >= 100:
            feat[t] = (1, math.log(v[0]) - 1.7, math.log(v[1] + .02) + 1.4, *v)
    data = {t: (feat[t][:3], int(k == {"wide"})) for t, k in truth.items() if k in ({"wide"}, {"fixed"}) and t in feat and t not in DISPUTED}
    w = logistic(list(data.values()))
    left = [(chance(logistic([d for u, d in data.items() if u != t]), v), y, verdict.get(t) == "fixed") for t, (v, y) in data.items()]
    for name, gate in (("pace alone", False), ("as used, only where fixed", True)):
        hit = [sum(p >= WIDE_MIN and y == k and (f or not gate) for p, y, f in left) for k in (1, 0)]
        print(f"wide, each robot left out of its own fit, {name}: {hit[0]} of {sum(y for _, y, _ in left)} wide, {hit[1]} of {sum(not y for _, y, _ in left)} single")
    print("described robots:", dict(collections.Counter((" ".join(sorted(k)), verdict.get(t, "too few")) for t, k in truth.items())))
    lists = {"turns": [], "wide": [], "fixed": []}
    with open(work / "season_types.csv", "w") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow("team,verdict,same_angle,weight,bursts_used,fuel_per_s,share_together,p_wide".split(","))
        for t in sorted(verdict, key=int):
            v, p = verdict[t], chance(w, feat[t][:3]) if t in feat else None
            if v == "fixed" and p is not None and p >= WIDE_MIN:
                v = "wide"
            if v in lists:
                lists[v].append(int(t))
            out.writerow([t, v, round(seen[t][0], 3), *seen[t][1:], *(map(lambda q: round(q, 3), feat[t][3:]) if t in feat else ("", "")),
                          "" if p is None else round(p, 3)])
    print({k: len(v) for k, v in lists.items()}, "of", len(per), "teams,", len(matches), "matches")
    if listing:
        Path(listing).write_text(json.dumps({"matches": len(matches), **lists}, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("measure", "decide"):
        raise SystemExit(__doc__)
    folder = Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    measure(folder) if sys.argv[1] == "measure" else decide(folder, sys.argv[3] if len(sys.argv) > 3 else None)
