"""mksheet96.py <E> <name prefix> <teams.json> <rows per sheet> <seed>: one row per team, shuffled numbers; the latest event's pictures first; every picture carries its event's letter (a = latest). Key: tables/<prefix>_key.json"""
import sys, json, random, pandas as pd, numpy as np
ORD = "2026cahal 2026nccab 2026onwel 2026onnob 2026onosh 2026onbar 2026ontor 2026onham 2026onwin 2026onwat 2026oncmp1 2026oncmp2 2026oncmp 2026arc 2026cur 2026dal 2026gal 2026hop 2026joh 2026mil 2026new 2026cmptx".split(); RANK = {e: i for i, e in enumerate(ORD)}
def period(e): return "prov" if e.startswith("2026oncmp") else "houston" if RANK[e] >= 13 else e
def choose(g, n):
    g = g[g.bump > .012].copy(); out = []; nm = {}; nf = 0
    if not len(g): return out
    g["q"] = np.log(np.clip(g.w, 30, 260)) + .35 * np.log(np.clip(g.sharp, 50, 4000)) + .15 * (g.shoot >= 2) + .6 * np.clip(g.bump, 0, .12) / .12 - 5 * g.hid
    while len(out) < n and len(g):
        s = g.q - .45 * g.m.map(lambda m: nm.get(m, 0)) - np.where(g.cam == 0, .25 * nf, 0); i = s.idxmax(); r = g.loc[i]; out.append((r.m, int(r.i))); nm[r.m] = nm.get(r.m, 0) + 1; nf += r.cam == 0; g = g.drop(i)
    return out
def row(D, t, n=8):
    g = D[D.team == t].copy(); g["p"] = g.ev.map(period); P = sorted(g.p.unique(), key=lambda p: -max(RANK[e] for e in g[g.p == p].ev))[:4]; quota = {1: [n], 2: [5, 3], 3: [4, 2, 2], 4: [3, 2, 2, 1]}[len(P)]; out = []
    for a, (p, q) in enumerate(zip(P, quota)): out += [(m, i, "abcd"[a]) for m, i in choose(g[g.p == p], q)]
    if len(out) < n:
        have = {(m, i) for m, i, _ in out}
        for m, i in choose(g, n + len(out)):
            if len(out) < n and (m, i) not in have: out.append((m, i, "abcd"[P.index(period(m.split("_")[0]))] if period(m.split("_")[0]) in P else "e"))
        out.sort(key=lambda x: x[2])
    return out, P
if __name__ == "__main__":
    E, NAME, TF, PER, SEED = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]); D = pd.read_pickle(E + "/tables/pics.pkl"); teams = json.load(open(TF)); random.Random(SEED).shuffle(teams); key, rows, k = {}, [], int(sys.argv[6]) if len(sys.argv) > 6 else 0
    for t in teams:
        p, P = row(D, t)
        if p: k += 1; key[k] = dict(team=t, periods=P); rows.append((k, p))
    json.dump(key, open(f"{E}/tables/{NAME}_key.json", "w")); json.dump({f"{NAME}{a // PER + 1:03d}": rows[a:a + PER] for a in range(0, len(rows), PER)}, open(f"{E}/tables/{NAME}_sheets.json", "w")); print(len(rows), "teams", -(-len(rows) // PER), "sheets")
