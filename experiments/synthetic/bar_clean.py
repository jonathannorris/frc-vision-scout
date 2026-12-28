"""Take moments of misread score bar out of a built job.

    python experiments/synthetic/bar_clean.py <job folder> [...] [--write]

The simulated bar shows the simulated fuel plus the match's other points (tower, fouls), and those are the real bar's
score minus its fuel as they were read. A digit misread for a few pictures so shows as a jump of the score that goes
away again. Other points are therefore taken as what the bar mostly said within HOLD pictures, a jump that goes back to the
same value within BACK pictures is left out, and a goal ("/360") that is missing for a while and then comes back the same
is kept on. Without --write it only says what it would change.
The bar is put on the picture by finish.py, so a job already drawn needs finishing again, not drawing."""
import bisect
import json
import sys
from collections import Counter
from pathlib import Path

HOLD, BACK = 30, 120


def at(steps, frame):
    i = bisect.bisect_right([s[0] for s in steps], frame) - 1
    return steps[i][1] if i >= 0 else None


def clean(read, end):
    """The bar's series with short-lived other points and gaps in the goals taken out, and how many of each."""
    out, n = dict(read or {}), {}
    read = out.copy()
    for al in ("red", "blue"):
        score, fuel = read.get(f"{al}_score"), read.get(f"{al}_fuel")
        if not score or not fuel:
            n[al] = 0
            continue
        frames = sorted({s[0] for s in score + fuel})
        other = []
        for f in frames:
            a, b = at(score, f), at(fuel, f)
            v = None if a is None or b is None else a - b
            if not other or other[-1][1] != v:
                other.append([f, v])
        # what the bar mostly said within a second of each picture: outlasts a misread, and a value that misreads interrupt
        series = [at(other, f) for f in range(end + HOLD)]
        kept = []
        for f in range(end + 1):
            near = Counter(series[max(0, f - HOLD):f + HOLD + 1])
            top = max(near.values())
            v = series[f] if near[series[f]] == top else next(k for k, c in near.items() if c == top)
            if not kept or kept[-1][1] != v:
                kept.append([f, v])
        # a longer misread: up and back to the very same value within BACK pictures
        i = 1
        while i < len(kept) - 1:
            if kept[i - 1][1] == kept[i + 1][1] and kept[i + 1][0] - kept[i][0] < BACK:
                del kept[i:i + 2]
            else:
                i += 1
        n[al] = len(other) - len(kept)
        if n[al]:
            new = []
            for f in sorted({s[0] for s in fuel + kept}):
                a, b = at(fuel, f), at(kept, f)
                v = None if a is None or b is None else a + b
                if not new or new[-1][1] != v:
                    new.append([f, v])
            out[f"{al}_score"] = new
        goal, new = read.get(f"{al}_fuel_target") or [], []
        for i, (f, v) in enumerate(goal):
            if v is None and new and new[-1][1] is not None and i + 1 < len(goal) and goal[i + 1][1] == new[-1][1]:
                n[al] += 1
            elif not new or new[-1][1] != v:
                new.append([f, v])
        out[f"{al}_fuel_target"] = new or goal
    return out, n


def main():
    write = "--write" in sys.argv
    for folder in (Path(a) for a in sys.argv[1:] if not a.startswith("--")):
        path = folder / "job.json"
        job = json.loads(path.read_text())
        ov = job["overlay"]
        ov["read"], n = clean(ov["read"], ov["events"]["match_end"])
        print(folder.name, "red", n["red"], "blue", n["blue"], "left out")
        if write and any(n.values()):
            new = path.with_suffix(".new")                 # a finish may be reading the old one
            new.write_text(json.dumps(job, separators=(",", ":")))
            new.replace(path)
            truth = folder / "scoring_truth.json"
            if truth.exists():
                t = json.loads(truth.read_text())
                for k in ("red_score", "blue_score"):
                    if k in t.get("bar", {}):
                        t["bar"][k] = ov["read"][k]
                truth.write_text(json.dumps(t, indent=1))


if __name__ == "__main__":
    main()
