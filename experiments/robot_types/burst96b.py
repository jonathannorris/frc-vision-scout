"""burst96.py <E> <out jobs> <order out> <want>: the second, angle-only pass. For every team with fewer than <want> launch bursts measured: 4 s windows at its uncovered bursts (confirmed name, own hub, own side), no pictures."""
import sys, json, lzma, pickle, collections, os, numpy as np
E, OUT, ORD, WANT = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]); T = E + "/tables"; S = pickle.load(lzma.open(T + "/site96s.pkl.xz")); G = {}
for q in ("grade_h.pkl", "grade_o.pkl"): G.update(pickle.load(open(f"{T}/{q}", "rb")))
C = json.load(open(T + "/cams.json")); HUB = dict(R=(11.919, 4.035), B=(4.629, 4.035)); HOU = ("2026arc", "2026cur", "2026dal", "2026gal", "2026hop", "2026joh", "2026mil", "2026new", "2026cmptx"); have = collections.Counter(); done = collections.defaultdict(set)
for d in ("cuts", "cutsH", "cutsB"):
    for f in (os.listdir(f"{E}/{d}") if os.path.isdir(f"{E}/{d}") else []):
        if not f.endswith(".pkl"): continue
        c = pickle.load(open(f"{E}/{d}/{f}", "rb")); h = c["H"][c["H"][:, 2] == 0] if len(c["H"]) else c["H"]; 
        for k in set(h[:, 1].astype(int)):
            q = np.sort(h[h[:, 1] == k, 0].astype(int)); have[c["teams"][k]] += 1 + int((np.diff(q) > 45).sum()); done[f[:-4]] |= {(k, int(b)) for b in q}
print("teams measured", len(have), "with", WANT, "or more bursts", sum(v >= WANT for v in have.values())); B = {}
for m, r in S.items():
    if not r["video"] or m not in C or "cal" not in C[m]: continue
    f0 = r["f0"]; SL = list(r["robots"]); X = np.stack([np.c_[t["x"], t["y"]] for t in r["robots"].values()], 1).astype(float); n = len(X); vel = np.full_like(X, np.nan); vel[2:-2] = (X[4:] - X[:-4]) / (12 / r["fps"]); L = collections.defaultdict(list)
    for k, s in enumerate(SL):
        t = r["robots"][s]; ok = t["ok"].copy()
        if m in G:
            ok[:] = False
            if s in G[m] and str(G[m][s][3]) == t["team"]: q = np.zeros(3 * n + 3, bool); f = G[m][s][1] - f0; g = (f >= 0) & (f < 3 * n); q[f[g]] = G[m][s][2][g]; ok = q[:3 * n:3]
        ok &= t["det"] & np.isfinite(X[:, k, 0]); far = (np.linalg.norm(X - X[:, k:k + 1], axis=2) + 99 * (np.arange(len(SL)) == k)).min(1); own = X[:, k, 0] >= 11.0 if s[0] == "R" else X[:, k, 0] <= 5.6
        for l in r["launches"]:
            if l[2] == s and l[3] == "own_hub" and l[9] is None and l[10] == "detected" and r["ev"]["match_start"] <= l[0] <= r["ev"]["match_end"]:
                i = (l[0] - f0) // 3
                if 0 <= i < n and ok[i] and own[i] and far[i] > .9 and np.hypot(*vel[i, k]) < 1.6 and not any((k, b) in done[m] for b in range(f0 + 3 * i - 45, f0 + 3 * i + 46)): L[k].append(i)
    if L: B[m] = (r, SL, X, vel, L)
J, order = {}, []; ev = lambda m: "H" if m.startswith(HOU) else "O"
need = lambda t: max(0., 1 - have[t] / WANT)
def value(m):      # windows by greedy choice
    r, SL, X, vel, L = B[m]; wl = int(4 * r["fps"] / 3); n = len(X); st = np.arange(0, max(1, n - wl), 10); tot = 0; ch = []; nb = collections.Counter()
    bu = {k: np.array([(lambda q: 0 if not len(q) else 1 + int((np.diff(q) > 15).sum()))(np.array(sorted({i for i in l if a <= i < a + wl}))) for a in st]) for k, l in L.items() if need(SL and r["robots"][SL[k]]["team"]) > 0}
    if not bu: return 0, [], nb
    for _ in range(9):
        g = sum(b * need(r["robots"][SL[k]]["team"]) / (1 + nb[k] / 6) for k, b in bu.items())
        for a in ch: g = np.where(np.abs(st - a) < wl, -1, g)
        i = int(np.argmax(g))
        if g[i] < .35: break
        ch.append(int(st[i])); tot += g[i]
        for k, b in bu.items(): nb[k] += b[i]
    return tot, ch, nb
vals = {m: value(m) for m in B}
while vals and len(order) < 400:
    m = max(vals, key=lambda q: vals[q][0]); v = value(m)      # lazy greedy
    if v[0] < vals[m][0] - .3: vals[m] = v; continue
    if v[0] < 1.5: break
    r, SL, X, vel, L = B[m]; wl = int(4 * r["fps"] / 3); H = []
    for k, l in L.items():
        last = -99
        for i in sorted(set(l)):
            if any(a <= i < a + wl for a in v[1]) and i - last >= 5: last = i; hx = np.array(HUB[SL[k][0]]) - X[i, k]; H.append((r["f0"] + 3 * i, k, 0, *X[i, k], np.degrees(np.arctan2(hx[1], hx[0])), np.hypot(*hx), *vel[i, k], 1))
        have[r["robots"][SL[k]]["team"]] += int(v[2][k])
    e = C[m]; J[m] = dict(H=np.array(H, np.float32).reshape(-1, 10), V=np.zeros((0, 9), np.float32), teams=[r["robots"][s]["team"] for s in SL], slots=SL, layout=None, cal=e["cal"], broadcast=e.get("broadcast") or {}, video=e["video"]); order.append(m); del vals[m]
pickle.dump(J, open(OUT, "wb")); open(ORD, "w").write("\n".join(order)); print(len(order), "matches,", sum(len(j["H"]) for j in J.values()), "crops; teams with", WANT, "or more bursts then:", sum(v >= WANT for v in have.values()), "with 8 or more", sum(v >= 8 for v in have.values()))
