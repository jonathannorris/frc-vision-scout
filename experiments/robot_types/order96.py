"""order96.py <E> <cap>: order of the matches to cut: (1) test teams at non-Houston events, (2) every team evenly. Teams' pictures and launch bursts already cut count."""
import sys, json, pickle, collections, os, numpy as np
E, CAP = sys.argv[1], float(sys.argv[2]); J = pickle.load(open(E + "/tables/jobs.pkl", "rb")); J.pop("_order", None); D = set(json.load(open(E + "/tables/truth96.json"))); HOU = ("2026arc", "2026cur", "2026dal", "2026gal", "2026hop", "2026joh", "2026mil", "2026new", "2026cmptx"); done = [f[:-4] for f in os.listdir(E + "/cuts") if f.endswith(".pkl") and f[:-4] in J]
def per(m): e = m.split("_")[0]; return "H" if e in HOU else "P" if e.startswith("2026oncmp") else e
val = {}
for m, j in J.items():
    v = collections.defaultdict(float); l = collections.Counter()
    for r in j["V"]: v[int(r[1])] += min(r[5] - r[3], 220) / 220 * (1 if r[2] else .6)
    for r in j["H"]: l[int(r[1])] += 1
    val[m] = {j["teams"][k]: min(v[k], 3) / 3 * .6 + min(l[k], 8) / 8 * .4 for k in set(v) | set(l)}
have = collections.Counter()
def add(m):
    for t, v in val[m].items(): have[t, per(m)] += v
for m in done: add(m)
def greedy(ok, teams, cap, stop):
    out = []; left = {m for m in J if ok(m) and m not in done and m not in order}
    while left:
        g = lambda m: sum(v * max(0., 1 - have[t, per(m)] / cap) ** 1.5 for t, v in val[m].items() if teams is None or t in teams)
        b = max(sorted(left), key=g)
        if g(b) < stop: break
        out.append(b); left.remove(b); add(b)
    return out
order = []; a = greedy(lambda m: per(m) != "H", D, 2., .35); order += a; b = greedy(lambda m: per(m) == "H", None, CAP, .3); order += b; c = greedy(lambda m: per(m) != "H", None, CAP, .35); order += c
print("test teams", len(a), "Houston", len(b), "others", len(c)); print(collections.Counter(per(m) for m in order)); J["_order"] = a + c
S = {m: J[m] for m in a + c}; S["_order"] = a + c; pickle.dump(S, open(E + "/tables/jobs_o.pkl", "wb")); open(E + "/tables/houston_order.txt", "w").write("\n".join(b))
h = collections.Counter(p for (t, p), v in have.items() if v > .4); print("teams with something per event group:", h)
