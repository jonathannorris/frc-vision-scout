"""colour_check.py <data/out> <event>: is a team seen much less in one alliance colour than in the other? A fixed check of every event before it goes out.

Per team the share of robot time with a box in tracks.csv, separately for its red and its blue matches. Named are teams with two matches or more in both colours that are seen at least
10 points less in one than the event's teams usually are (one end of the field is often harder to see), together with single matches below half. Bumpers the detector takes for the other colour show up here (67 at the Michigan DTE division: 94 % in red, 50 % in blue);
box_colours.py repairs them (docs/pipeline.md)."""
import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

LESS, FEW = 0.10, 0.5


def shares(out: Path, event: str) -> dict:
    """{team: {colour: {match: share}}}"""
    S: dict = defaultdict(lambda: defaultdict(dict))
    for p in sorted(out.glob(f"{event}_*/tracks.csv")):
        n: dict = defaultdict(lambda: [0, 0])
        with open(p, newline="") as fh:
            for r in csv.DictReader(fh):
                if r["team"] and r["status"] != "absent":
                    c = n[int(float(r["team"])), r["alliance"]]
                    c[0] += r["status"] == "detected"
                    c[1] += 1
        for (t, a), (k, m) in n.items():
            S[t][a][p.parent.name.split("_")[1]] = k / m
    return S


def uneven(S: dict) -> list:
    """[(team, red, blue, red matches, blue matches, much less in one, matches below half)], the largest difference first"""
    out, both = [], [c for c in S.values() if min(len(c["red"]), len(c["blue"])) >= 2]
    usual = median(sum(c["red"].values()) / len(c["red"]) - sum(c["blue"].values()) / len(c["blue"]) for c in both) if both else 0.0
    for t, c in S.items():
        r, b = (sum(c[a].values()) / len(c[a]) if c[a] else None for a in ("red", "blue"))
        low = sorted((round(100 * x), m, a) for a in ("red", "blue") for m, x in c[a].items() if x < FEW)
        far = min(len(c["red"]), len(c["blue"])) >= 2 and abs(r - b - usual) >= LESS
        if far or low:
            out.append((t, r, b, len(c["red"]), len(c["blue"]), far, low))
    return sorted(out, key=lambda x: -abs((x[1] or 0) - (x[2] or 0)) if x[5] else 1)


def main() -> None:
    S = shares(Path(sys.argv[1]), sys.argv[2])
    def pc(x):
        return "  - " if x is None else f"{x:4.0%}"
    for t, r, b, nr, nb, far, low in uneven(S):
        print(f"{t:>6}  red {pc(r)} of {nr:2}  blue {pc(b)} of {nb:2}  {'LOOK: one colour seen less' if far else ''}  {'below half: ' + ', '.join(f'{m} {a} {x} %' for x, m, a in low) if low else ''}")
    print(sys.argv[2], len(S), "teams,", sum(x[5] for x in uneven(S)), "seen much less in one colour")


if __name__ == "__main__":
    main()
