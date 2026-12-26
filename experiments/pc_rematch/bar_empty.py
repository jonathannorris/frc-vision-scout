"""bar_empty.py <venue/out> <event>: matches whose score bar is not read for a while inside the match (another screen, bar elsewhere): stretches of 15 frames or more without a clock outside the pause after autonomous; length of the match against the event's middle."""
import csv, json, sys, statistics as S
from pathlib import Path
L = {}; H = {}
for d in Path(sys.argv[1]).glob(sys.argv[2] + "_*"):
    if not (d / "overlay.csv").exists(): continue
    e = json.loads((d / "overlay_summary.json").read_text())["events"]; m = d.name.split("_")[1]; a, z, t, b = (e.get(k) for k in ("match_start", "auto_end", "teleop_start", "match_end"))
    if None in (a, z, t, b): print(m, "no window", e); continue
    L[m] = (z - a, b - t); r = []; last = None
    for x in csv.DictReader(open(d / "overlay.csv")):
        f = int(float(x["frame"]))
        if not (a <= f < b) or z - 5 <= f <= t + 5 or x["timer_s"] != "": continue
        if last is not None and f - last <= 6 and r: r[-1][1] = f
        else: r.append([f, f])
        last = f
    r = [x for x in r if x[1] - x[0] >= 15]
    if r: H[m] = r
A, B = S.median(x[0] for x in L.values()), S.median(x[1] for x in L.values()); print(len(L), "matches; autonomous", A, "teleop", B, "frames; off by more than 12:", {m: (x[0] - A, x[1] - B) for m, x in L.items() if abs(x[0] - A) > 12 or abs(x[1] - B) > 20}); print("clock not read:", H)
