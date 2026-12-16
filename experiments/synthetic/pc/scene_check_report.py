"""scene_check_report.py <ba lint result .json>: count the findings by what crosses what.

Groups robot parts by robot (parts of one robot overlap by construction), fuel on the floor, fuel in flight and
named field pieces, and prints for each group the number of pairs, the deepest crossing in mm and how many are in
view. As run on the PC on 16 December 2026 (there named ana.py).
"""
import collections, json, re, sys


def robot(o):
    m = re.match(r"(robot_[BR]\d+)", o)
    return m.group(1) if m else None


def kind(o):
    if robot(o): return "robot"
    if o.startswith("fuel_"): return "floor fuel"
    if o.startswith("flight_"): return "flying fuel"
    return re.sub(r"\d+", "#", o)


def depth(f):
    return (f.get("depth_mm") or {}).get("max") or 0


def group(f):
    obs = f["objects"]
    if len(obs) != 2:
        return f"{f['kind']} ({f['severity']}): " + " ".join(re.sub(r"\d+", "#", o) for o in obs)
    a, b = obs
    if robot(a) and robot(b):
        return "same robot parts" if robot(a) == robot(b) else "two robots"
    return " + ".join(sorted((kind(a), kind(b))))


d = json.load(open(sys.argv[1]))
if "_recovered" in d:
    sys.exit("this result came from an empty scene after the daemon died: not a result")
F = d["findings"]
print(f"{len(F)} listed, {d['errors']} errors, {d['warnings']} warnings, {len(d['frames'])} frames")
n, deep, seen, worst = collections.Counter(), collections.defaultdict(float), collections.Counter(), {}
for f in F:
    g = group(f); n[g] += 1; seen[g] += bool(f.get("visible"))
    if depth(f) >= deep[g]:
        deep[g] = depth(f); worst[g] = (f["objects"], f.get("frame"), f.get("frames_affected"))
for g, c in n.most_common():
    print(f"{c:5d}  {g}: deepest {deep[g]:.0f} mm, in view {seen[g]}, worst {worst[g]}")
