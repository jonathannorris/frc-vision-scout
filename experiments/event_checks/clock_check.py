"""clock_check.py <staged event folder> --data <data/out>: the match clock (overlay.csv) against the time of the video. Reads tables only, no video.

Finds recordings at double speed, cuts the page does not mention, a clock that stands still, and how much of the match is missing. One line per finding, quiet on good matches.
  out     10 s windows are more than 5 % off in the middle, or more than 10 % of them are over 20 % off: speeds and times would be wrong, leave the match out
  LOOK    a jump or a standstill of more than 3 s that meta.json's clock_gaps does not hold, or more than 25 s missing in all"""
import argparse
import csv
import json
from pathlib import Path
from statistics import median

AUTO_S, END_S = 20, 160         # clock at the start of autonomous; match seconds at the end of teleop
WINDOW_S, MIDDLE, FAR, MANY = 10, 0.05, 0.20, 0.10
JUMP_S, PAUSE_S, MISSING_S = 3, 9, 25       # between autonomous and teleop the clock pauses


def seconds(rows) -> list[tuple[float, float, str]]:
    """(video second, match second, auto | teleop): the middle reading of each second of video."""
    by: dict = {}
    for r in rows:
        phase = (r.get("phase") or "").lower()
        part = "auto" if "auto" in phase else "teleop" if "tele" in phase else ""
        if part and r.get("timer_s") not in (None, ""):
            k = float(r["timer_s"])
            by.setdefault(int(float(r["t"])), []).append((float(r["t"]), (AUTO_S if part == "auto" else END_S) - k, part))
    return [sorted(v)[len(v) // 2] for _, v in sorted(by.items())]


def jumps(s: list[tuple]) -> list[tuple[float, float]]:
    """(video second, seconds the clock gained on the video), where that is more than 3 s; negative: it stood still."""
    out = []
    for a, b in zip(s, s[1:]):
        d = (b[1] - a[1]) - (b[0] - a[0])
        if d > JUMP_S or d < (-JUMP_S if a[2] == b[2] else -PAUSE_S):
            out.append((a[0], d))
    return out


def speed(s: list[tuple], jump: list[tuple]) -> list[float]:
    """Clock seconds for each video second, in windows of 10 s without a jump or a change of period."""
    out = []
    for i, a in enumerate(s):
        b = next((q for q in s[i:] if q[0] - a[0] >= WINDOW_S), None)
        if b and a[2] == b[2] and not any(a[0] - 1 <= t <= b[0] + 1 for t, _ in jump):
            out.append((b[1] - a[1]) / (b[0] - a[0]))
    return out


def check(rows, gaps: list[dict]) -> list[str]:
    s = seconds(rows)
    if len(s) < 20:
        return ["LOOK hardly any clock reading"]
    j, out = jumps(s), []
    v = speed(s, j)
    if v and (abs(median(v) - 1) > MIDDLE or sum(abs(x - 1) > FAR for x in v) > MANY * len(v)):
        out.append(f"out: the clock runs {median(v):.2f} times as fast as the video in the middle, {sum(abs(x - 1) > FAR for x in v)} of {len(v)} windows are far off")
    left = [g.get("missing_s") or 0 for g in gaps]
    for t, d in j:
        near = min(left, key=lambda g: abs(g - d), default=None)
        if near is not None and abs(near - d) < 5:
            left.remove(near)
        else:
            out.append(f"LOOK video second {t:.0f}: {abs(d):.0f} s {'missing' if d > 0 else 'too long'}, not on the page")
    lost = max(sum(d for _, d in j if d > 0), sum(g.get("missing_s") or 0 for g in gaps))
    if lost > MISSING_S:
        out.append(f"LOOK {lost:.0f} s of the match missing in all")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("staged", type=Path)
    ap.add_argument("--data", type=Path, required=True)
    a, n, found = ap.parse_args(argv), 0, []
    for p in sorted(a.staged.glob("*/meta.json")):
        f = a.data / p.parent.name / "overlay.csv"
        if not f.exists():
            print(f"NOT CHECKED {p.parent.name}: no overlay.csv")
            continue
        n += 1
        with open(f, newline="") as fh:
            found += [f"{p.parent.name.split('_')[-1]} {x}" for x in check(csv.DictReader(fh), json.loads(p.read_text()).get("clock_gaps") or [])]
    print(f"{a.staged.name}: {n} matches, {len(found)} findings", *found, sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
