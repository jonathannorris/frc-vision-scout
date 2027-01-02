"""Which robots have a turret, and which fixed shooters are wide, from all exported matches of a season. No video is read.

    python experiments/robot_types/season/season_types.py measure <work folder>          # reads data/dashboard, some 5 minutes with 3 processes
    python experiments/robot_types/season/season_types.py decide <work folder> [list.json] # verdicts, table, and the list the 3D replay uses

measure writes one line per robot and match: every scoring attempt at the own hub with a confirmed name and a detected robot:
frame, angle from the chassis to the hub (only where the heading pass is sure of the angle), speed, distance.
decide:
  turret   a fixed shooter aims by turning the robot, so the hub lies on one of the chassis's four axes; for a turret it lies
           anywhere. Per team: the share of bursts (attempts closer than 1.5 s) with the hub within 15 degrees of an axis (chance:
           33 %), counting bursts of 5 or more attempts with the robot standing (under 0.4 m/s) and over 1 m from the hub; a team with
           under 10 such bursts is judged on all its bursts under 1.6 m/s. Two beta-binomial groups are fitted to all teams;
           "turns" = 95 % sure of the turret group and a share of 0.50 or less, "does not turn" = 95 % sure of the other (97 %
           for teams judged on all bursts).
  wide     a fixed shooter whose fuel leaves fast and side by side. Logistic fit on the described fixed robots (fuel a second
           within a run of attempts, share of attempts within 45 ms of the one before); "wide" at 90 % or more. A low value
           does not prove a single shooter: those teams stay "fixed".
The angle is right to a quarter turn only, which is enough here. Truth for the fit: robot_profiles*.json, described by a Claude
agent from match video, not confirmed by a person. Standard library only."""
from __future__ import annotations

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
TURN_MAX = 0.50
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


def on_axis(all_bursts: list, vmax: float, least: int) -> tuple[float, int]:
    total = n = 0
    for b in all_bursts:
        g = [r for r in b if r[2] < vmax and r[3] > 1]
        if len(g) >= least:
            total += sum(abs((r[1] + 45) % 90 - 45) <= 15 for r in g) / len(g)
            n += 1
    return (total / n if n else 0.0), n


def groups(x: dict) -> dict:
    """Probability of the turret group per team; x: {team: (bursts on an axis, bursts)}."""
    lg = math.lgamma

    def like(k, n, mu, s):
        a, b = mu * s, (1 - mu) * s
        return lg(k + a) + lg(n - k + b) - lg(n + s) + lg(s) - lg(a) - lg(b)
    par, w, r = [(.35, 20.), (.8, 10.)], .2, {}
    for _ in range(60):
        for t, (k, n) in x.items():
            d = math.log(1 - w) + like(k, n, *par[1]) - math.log(w) - like(k, n, *par[0])
            r[t] = 1 / (1 + math.exp(min(700, d)))
        w, new = sum(r.values()) / len(r), []
        for j, (mu, s) in enumerate(par):
            tries = [(m, c) for m in (mu - .02, mu - .005, mu, mu + .005, mu + .02) for c in (s * .8, s * .95, s, s * 1.05, s * 1.25) if 0 < m < 1]
            new.append(max(tries, key=lambda q: sum((r[t] if j == 0 else 1 - r[t]) * like(k, n, *q) for t, (k, n) in x.items())))
        if new == par:
            break
        par = new
    print("turret group: mean share, tightness", par[0], "fixed", par[1], "share of teams", round(w, 3), "teams", len(x))
    return r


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
    per, runs, matches = collections.defaultdict(list), collections.defaultdict(list), set()
    for line in open(work / "attempts.jsonl"):
        m, _, t, fps, rows = json.loads(line)
        per[t] += bursts(rows, fps)
        runs[t].append((fps, rows))
        matches.add(m)
    strict = {t: on_axis(b, .4, 5) for t, b in per.items()}
    loose = {t: on_axis(b, 1.6, 1) for t, b in per.items()}
    count = lambda d: {t: (s * n, n) for t, (s, n) in d.items() if n >= 10}  # noqa: E731
    first, second, verdict = groups(count(strict)), groups(count(loose)), {}
    for t in second.keys() | first.keys():
        p, sure, share = (first[t], .95, strict[t][0]) if t in first else (second[t], .97, loose[t][0])
        verdict[t] = "turns" if p > sure and share <= TURN_MAX else "fixed" if p < 1 - sure else "not_clear"
    truth, feat = described(), {}
    for t, r in runs.items():
        v = speed_of(r)
        if v and sum(len(x) for _, x in r) >= 100:
            feat[t] = (1, math.log(v[0]) - 1.7, math.log(v[1] + .02) + 1.4, *v)
    data = {t: (feat[t][:3], int(k == {"wide"})) for t, k in truth.items() if k in ({"wide"}, {"fixed"}) and t in feat and t not in DISPUTED}
    w = logistic(list(data.values()))
    left = [(chance(logistic([d for u, d in data.items() if u != t]), v), y) for t, (v, y) in data.items()]
    print("wide, each robot left out of its own fit: called wide", sum(p >= WIDE_MIN and y for p, y in left), "of", sum(y for _, y in left),
          "wide and", sum(p >= WIDE_MIN and not y for p, y in left), "of", sum(not y for _, y in left), "single")
    print("described robots:", dict(collections.Counter((" ".join(sorted(k)), verdict.get(t, "too few")) for t, k in truth.items())))
    lists = {"turns": [], "wide": [], "fixed": []}
    with open(work / "season_types.csv", "w") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow("team,verdict,share_on_axis,bursts,bursts_used,fuel_per_s,share_together,p_wide".split(","))
        for t in sorted(verdict, key=int):
            v, p = verdict[t], chance(w, feat[t][:3]) if t in feat else None
            if v == "fixed" and p is not None and p >= WIDE_MIN:
                v = "wide"
            if v in lists:
                lists[v].append(int(t))
            s, n = strict[t] if t in first else loose[t]
            out.writerow([t, v, round(s, 3), n, "standing" if t in first else "all", *(map(lambda q: round(q, 3), feat[t][3:]) if t in feat else ("", "")),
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
