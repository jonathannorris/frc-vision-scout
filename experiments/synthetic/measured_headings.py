"""Turn a match's heading file towards the headings measured on its real video (experiments/orientation, experiment 95).

The study's network gives each robot's chassis angle, 120 headings with a likelihood, ten looks a second. It is sure of the
square, less so of which side is the front. The file we have knows the front (descriptions, launches) and is about 14
degrees off. So the two go into one hidden-state filter: the network's evidence for the square alone (its four quarters
made equal), plus a weak pull towards the file's own heading, which picks the quarter. Where nothing was measured the
file's heading stands. Output has the same form, for build_job.py --headings-file.

E=<study folder> python measured_headings.py --match KEY --tag d12 --headings OLD.json --out NEW.json
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"orientation"))
FASTEST = 190.                         # degrees a second; build_job.py refuses 210


def limit(yaw, fps):
    """The nearest curve that never turns faster than FASTEST: mean of a pass from each end, repeated."""
    step = np.radians(FASTEST)/fps
    y = yaw.copy()
    for _ in range(60):
        if np.abs(np.diff(y)).max() <= step*1.02:
            return y
        a, b = y.copy(), y.copy()
        for i in range(1, len(y)):
            a[i] = np.clip(a[i], a[i-1]-step, a[i-1]+step)
            b[-1-i] = np.clip(b[-1-i], b[-i]-step, b[-i]+step)
        y = (a+b)/2
    raise ValueError("the headings turn too fast")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--match", required=True)
    ap.add_argument("--tag", default="d12")
    ap.add_argument("--headings", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--pull", type=float, default=.35, help="weight of the file's own heading in each tenth of a second")
    a = ap.parse_args()
    import track95 as TR
    from lib95 import load
    study = json.loads(a.headings.read_bytes())
    fps, first = float(study["fps"]), int(study["first"])
    d = load(a.match, corners=False)
    T, P, lo, hi = TR.get(a.tag, a.match)
    T = TR.slots(d, T)
    grid = np.radians(np.arange(120)*3.)
    report = {}
    for s, row in study["tracks"].items():
        old = np.asarray(row["yaw"], float)
        g = T[(T.slot == s) & (T.frame >= lo) & (T.frame <= hi) & (T.hid < .5) & ~T.edge]
        g = g[(g.frame-first >= 0) & (g.frame-first < len(old))]
        start = first - first % TR.STEP + (TR.STEP if first % TR.STEP else 0)
        n = (first+len(old)-1-start)//TR.STEP+1
        frames = start+TR.STEP*np.arange(n)
        pull = a.pull*np.cos(grid[None]-old[frames-first][:, None])
        at, L = list(frames), list(pull)
        if len(g):
            at += list(g.frame)
            L += list(TR.evidence(P[g.i], g.az.to_numpy(), quarter=False))
        keep = [(f, e) for f, e in zip(at, L) if (f-start) % TR.STEP == 0 and f >= start]
        f, post = TR.smooth([e for _, e in keep], [f for f, _ in keep], start, start+TR.STEP*(n-1))
        a90, sure, a360, _ = TR.summary(post)
        yaw = np.unwrap(np.radians(a360))
        yaw += 2*np.pi*np.round((old[frames[0]-first]-yaw[0])/(2*np.pi))
        k = np.exp(-.5*(np.arange(-4, 5)/1.6)**2)
        yaw = np.convolve(np.pad(yaw, 4, "edge"), k/k.sum(), "valid")
        new = limit(np.interp(np.arange(len(old)), frames-first, yaw), fps)
        q = T[(T.slot == s) & (T.cam == "field") & (T.q >= .7) & (T.hid < .5)]
        q = q[(q.frame >= first) & (q.frame < first+len(old))]
        off = lambda y: np.abs((q.a90.to_numpy()-np.degrees(y[q.frame-first])+45) % 90-45)
        turn = np.abs((np.degrees(new-old)+180) % 360-180)
        report[s] = dict(team=row["team"], sure_looks=len(q), old_off_deg=round(float(np.median(off(old))), 1) if len(q) else None,
                         new_off_deg=round(float(np.median(off(new))), 1) if len(q) else None,
                         changed_median_deg=round(float(np.median(turn)), 1), share_over_60=round(float((turn > 60).mean()), 3))
        row["yaw"] = [round(float(v), 6) for v in new]
        print(s, report[s])
    study["measured"] = dict(tag=a.tag, pull=a.pull, robots=report)
    a.out.write_text(json.dumps(study))


if __name__ == "__main__":
    main()
