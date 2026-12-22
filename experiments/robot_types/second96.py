"""second96.py <E> <prefix> <cap>: sheets for the second, blind reading: every "medium" answer plus some "high" ones as controls (not marked), only pictures not shown before, from matches not shown before where there are any"""
import sys, json, glob, random, pandas as pd, numpy as np
E, PRE = sys.argv[1], sys.argv[2]; sys.path.insert(0, E + "/scripts"); from mksheet96 import choose
W = pd.read_csv(E + "/tables/teams96.csv", dtype={"team": str}); D = pd.concat([pd.read_pickle(E + "/tables/picsO.pkl"), pd.read_pickle(E + "/tables/picsH.pkl"), pd.read_pickle(E + "/tables/picsD.pkl")], ignore_index=True); D = D[(D.bump > .012) & (D.hid < .1)]; used, um = set(), {}
for f in glob.glob(E + "/tables/on?_sheets.json") + glob.glob(E + "/tables/h?_sheets.json"):
    k = json.load(open(f.replace("_sheets", "_key")))
    for rows in json.load(open(f)).values():
        for lab, p in rows:
            for m, i, _ in p: used.add((m, i)); um.setdefault(k[str(lab)]["team"], set()).add(m)
D = D[[(m, i) not in used for m, i in zip(D.m, D.i)]]; D["new"] = [m not in um.get(t, ()) for m, t in zip(D.m, D.team)]
g = D.groupby("team").agg(n=("i", "size"), new=("new", "sum"), nm=("m", lambda x: x.nunique())); med = list(W[W.confidence == "medium"].team); print("medium", len(med), "with 3+ fresh pictures from a new match", sum(g.new.get(t, 0) >= 3 for t in med), "with 3+ fresh at all", sum(g.n.get(t, 0) >= 3 for t in med))
if len(sys.argv) > 3:
    miss = [t for t in med if g.new.get(t, 0) < 3]; json.dump(miss, open(f"{E}/tables/{PRE}_missing.json", "w"))
    rng = random.Random(96); hi = [t for t in W[W.confidence == "high"].team if g.new.get(t, 0) >= 3]; ctl = rng.sample(hi, min(int(sys.argv[3]), len(hi))); L = [t for t in med if g.n.get(t, 0) >= 2] + ctl; rng.shuffle(L); rows, key = [], {}
    for t in L:
        q = D[D.team == t]; ev = q.ev.map(lambda e: 0 if e.startswith("2026on") or e in ("2026cahal", "2026nccab") else 1); n = q[q.new]; q = n if len(n) >= 3 else q; p = choose(q, 6)
        if len(p) < 2: continue
        k = len(rows) + 1; key[k] = dict(team=t, periods=["-"], fresh=bool(len(n) >= 3), control=t in ctl); rows.append((k, [(m, i, "") for m, i in p]))
    json.dump(key, open(f"{E}/tables/{PRE}_key.json", "w")); json.dump({f"{PRE}{a // 8 + 1:03d}": rows[a:a + 8] for a in range(0, len(rows), 8)}, open(f"{E}/tables/{PRE}_sheets.json", "w")); print(len(rows), "rows,", sum(v["fresh"] for v in key.values()), "from a new match", sum(v["control"] for v in key.values()), "controls")
