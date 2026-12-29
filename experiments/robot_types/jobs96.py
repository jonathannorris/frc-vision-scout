"""jobs96.py <tables dir> <grade_h.pkl> <cams.json> <out jobs.pkl>: what to cut from every match with a kept video.
H rows: heading crops (field camera) at launch moments (kind 0) and while driving (kind 1). V rows: pictures to look at (alliance views and field camera).
Only robots whose name is graded confirmed at that frame."""
import os, sys, json, lzma, pickle, collections, numpy as np
WORK = os.environ.get("FVS_WORK") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../data/work"); sys.path.insert(0, WORK + "/exp95_orientation_20261222/scripts"); from orient95 import Cam, Z_C
T, GH, CJ, OUT = sys.argv[1:5]
S = pickle.load(lzma.open(T + "/site96s.pkl.xz")); G = {}
for q in GH.split(","): G.update(pickle.load(open(q, "rb")))
C = json.load(open(CJ))
LIB = json.load(open(T + "/../wt/src/frc_vision_scout/view_camera_library.json"))["cameras"]
PANE = dict(split=dict(red=(0, 540, 956, 1080), blue=(964, 540, 1920, 1080)), cmp2026=dict(blue=(0, 752, 935, 1080), red=(990, 752, 1920, 1080)))
GFX = dict(split=[(450, 905, 1470, 1080), (20, 960, 240, 1022), (1680, 960, 1900, 1022), (290, 955, 362, 1022), (1558, 955, 1632, 1022)], cmp2026=[(505, 980, 1415, 1060), (1660, 1010, 1870, 1070)])
HUB = dict(R=(11.919, 4.035), B=(4.629, 4.035)); rng = np.random.default_rng(96)
HF = json.load(open(T + "/houston_fits.json")) if os.path.exists(T + "/houston_fits.json") else {}
for m, q in HF.items(): C[m]["fits"] = {v: c for v, c in q.items() if c.get("ok") and c.get("dist_ok", True) and c["camera_xyz_m"][2] < 1.4 and -2.5 < c["camera_xyz_m"][1] < 2}
pool = collections.defaultdict(list)
for m, e in C.items():
    for v, c in e.get("fits", {}).items():
        if c.get("ok") and c.get("dist_ok", True) and c.get("K"): pool[m.split("_")[0], v].append(c)
def medoid(l): x = np.array([c["camera_xyz_m"] for c in l]); return l[int(np.linalg.norm(x - np.median(x, 0), axis=1).argmin())]
POOL = {k: medoid(l) for k, l in pool.items()}
for c in LIB:
    k = c["event"], c["view"]
    if k not in POOL: POOL[k] = dict(K=[[c["focal_px"], 0, 478], [0, c["focal_px"], 270], [0, 0, 1]], dist=[c["k1"], c["k2"], 0, 0, 0], rvec=c["rvec"], tvec=c["tvec"], ok=True)
EXTRA = json.load(open(T + "/houston_views.json")) if len(sys.argv) > 5 else {}
for k, c in EXTRA.items(): POOL[tuple(k.split("|"))] = c
def num(m): q = m.split("_")[1]; return int(q[2:]) if q.startswith("qm") else 130 + int("".join(c for c in q.split("m")[0] if c.isdigit()) or 0) + (40 if q[0] == "f" else 0)
NEAR = collections.defaultdict(list)
for m in HF:
    for v, c in C[m]["fits"].items(): NEAR[m.split("_")[0], v].append((num(m), c))
def near(m, v):
    l = NEAR.get((m.split("_")[0], v)); return min(l, key=lambda q: abs(q[0] - num(m)))[1] if l else None
def pick(i, n):
    return i if len(i) <= n else i[np.linspace(0, len(i) - 1, n).round().astype(int)]
J, nov = {}, set(); WIN, NW = 4., 9
for m, r in S.items():
    if not r["video"] or m not in C or "cal" not in C[m]: continue
    ev = m.split("_")[0]; e = C[m]; b = e.get("broadcast") or {}; lay = "split" if not b or (b.get("field_y0", 0) == 0) else ("cmp2026" if b.get("bar") == "small_top" and b.get("side_views", True) else None); fc = Cam(e["cal"]); f0 = r["f0"]; SL = list(r["robots"])
    if b.get("field_tall"):
        lay = None
    views = {}
    for v, box in (PANE.get(lay) or {}).items():
        c = (e.get("fits") or {}).get(v); c = c if c and c.get("ok") else near(m, v) or POOL.get((ev, v))
        if c: views[v] = Cam(c, box[:2])
        else: nov.add((ev, v))
    n = len(r["robots"][SL[0]]["x"]); fr = f0 + 3 * np.arange(n); X = np.stack([np.c_[t["x"], t["y"]] for t in r["robots"].values()], 1).astype(float); H, V = [], []
    vel = np.full_like(X, np.nan); vel[2:-2] = (X[4:] - X[:-4]) / (12 / r["fps"]); sp = np.linalg.norm(vel, axis=2); a0, a1 = r["ev"]["match_start"], r["ev"]["match_end"]
    L_, V_, sh_ = {}, {}, {}
    for k, s in enumerate(SL):
        t = r["robots"][s]
        if t["team"] in ("None", ""): continue
        ok = t["ok"].copy()
        if m in G:
            ok[:] = False
            if s in G[m] and str(G[m][s][3]) == t["team"]: q = np.zeros(3 * n + 3, bool); f = G[m][s][1] - f0; g = (f >= 0) & (f < 3 * n); q[f[g]] = G[m][s][2][g]; ok = q[:3 * n:3]
        ok &= t["det"] & np.isfinite(X[:, k, 0]) & (fr >= a0) & (fr <= a1)
        if not ok.any(): continue
        L = np.array(sorted(l[0] for l in r["launches"] if l[2] == s and l[3] == "own_hub" and l[9] is None and l[10] == "detected"), int); li = (L - f0) // 3; li = li[(li >= 0) & (li < n)]; li = li[ok[li]]; own = X[:, k, 0] >= 11.0 if s[0] == "R" else X[:, k, 0] <= 5.6
        li = li[own[li]]; far = (np.linalg.norm(X - X[:, k:k + 1], axis=2) + 99 * (np.arange(len(SL)) == k)).min(1); li = li[far[li] > .9]
        shoot = np.zeros(n); np.add.at(shoot, li, 1); shoot = np.convolve(shoot, np.ones(7), "same"); cand = []
        for v, cam in views.items():
            x0, y0, x1, y1 = PANE[lay][v]; e2 = X[:, k] - cam.C[:2]; R = np.linalg.norm(e2, axis=1); g = np.where(ok & (R < 7.5) & (R > 1.3) & (sp[:, k] < 1.6))[0]
            if not len(g): continue
            side = np.c_[-e2[g, 1], e2[g, 0]] / R[g, None]; P = lambda q, z: cam.project(np.c_[q, np.full(len(q), z)]); lo, hi, l, rr = P(X[g, k], 0.0), P(X[g, k], .8), P(X[g, k] + .6 * side, .3), P(X[g, k] - .6 * side, .3)
            w = np.abs(l[:, 0] - rr[:, 0]); U0, U1 = np.minimum(l[:, 0], rr[:, 0]), np.maximum(l[:, 0], rr[:, 0]); V0, V1 = hi[:, 1], lo[:, 1]; inn = (U0 > x0) & (U1 < x1) & (V0 > y0 - 5) & (V1 < y1 + 15) & np.isfinite(w); hid = np.zeros(len(g))
            for a, b_, c, d_ in GFX[lay]: hid = np.maximum(hid, np.clip(np.minimum(U1, c) - np.maximum(U0, a), 0, None) * np.clip(np.minimum(V1, d_) - np.maximum(V0, b_), 0, None) / np.maximum(w * (V1 - V0), 1))
            occ = np.zeros(len(g), bool); az = np.arctan2(e2[g, 1], e2[g, 0])
            for j in range(len(SL)):
                if j == k: continue
                q = X[g, j] - cam.C[:2]; rj = np.linalg.norm(q, axis=1); occ |= (rj < R[g]) & (np.abs((np.arctan2(q[:, 1], q[:, 0]) - az + np.pi) % (2 * np.pi) - np.pi) < 1.0 / R[g])
            z = inn & (hid < .12) & ~occ
            for i, W, a, b_, c, d_, h_ in zip(g[z], w[z], U0[z], V0[z], U1[z], V1[z], hid[z]): cand.append((min(W, 260) / 200 * (1.2 if shoot[i] >= 2 else 1.) / (1 + sp[i, k] / 3) * (1 - 3 * h_), i, 1 if v == "red" else 2, a, b_, c, d_))
        uv = fc.project(np.c_[X[:, k], np.zeros(n)]); top = fc.project(np.c_[X[:, k], np.full(n, .8)]); ppm = np.abs(fc.project(np.c_[X[:, k] + [.5, 0], np.full(n, .3)])[:, 0] - fc.project(np.c_[X[:, k] - [.5, 0], np.full(n, .3)])[:, 0]); g = np.where(ok & (far > 1.2) & (sp[:, k] < 1.5) & np.isfinite(ppm + top[:, 1]))[0]
        for i in g: cand.append((min(ppm[i], 200) / 200 * .55 * (1.2 if shoot[i] >= 2 else 1.) / (1 + sp[i, k] / 3), i, 0, uv[i, 0] - .6 * ppm[i], top[i, 1], uv[i, 0] + .6 * ppm[i], uv[i, 1]))
        L_[k] = li; cand.sort(key=lambda c: -c[0]); V_[k] = cand; sh_[k] = shoot
    if not V_: continue
    # windows of WIN s: the greedy choice of NW, by new bursts and by better pictures per robot
    step = int(round(r["fps"] / 3)); wl = int(WIN * r["fps"] / 3); st = np.arange(0, max(1, n - wl), step); nb = {k: 0 for k in V_}; bestv = {k: np.zeros(len(st)) for k in V_}
    bu = {k: np.array([len({int(q) // 15 for q in L_[k][(L_[k] >= a) & (L_[k] < a + wl)]}) for a in st]) for k in V_}
    for k, cd in V_.items():
        t = np.zeros(n)
        for c in cd: t[c[1]] = max(t[c[1]], c[0])
        bestv[k] = np.array([t[a:a + wl].max() for a in st])
    ch = []; got = {k: [] for k in V_}
    for _ in range(NW):
        G_ = sum(np.minimum(bu[k], 3) * .35 / (1 + nb[k] / 4) + bestv[k] / (1 + len(got[k])) for k in V_)
        for a in ch: G_ = np.where(np.abs(st - a) < wl, -1, G_)
        i = int(G_.argmax())
        if G_[i] < .15: break
        ch.append(int(st[i]))
        for k in V_:
            nb[k] += min(bu[k][i], 3)
            if bestv[k][i] > .2: got[k].append(1)
    for k, cd in V_.items():
        used = []
        for c in cd:
            i = c[1]
            if len(used) >= 8: break
            if any(a <= i < a + wl for a in ch) and all(abs(i - j) >= 25 for j in used): used.append(i); V.append((int(fr[i]), k, c[2], *map(float, c[3:7]), int(sh_[k][i]), float(sp[i, k])))
        q = [int(i) for i in np.unique(L_[k]) if any(a <= i < a + wl for a in ch)]; last = -99
        for i in q:
            if i - last < 4: continue
            last = i; hx = np.array(HUB[SL[k][0]]) - X[i, k]; H.append((int(fr[i]), k, 0, X[i, k, 0], X[i, k, 1], np.degrees(np.arctan2(hx[1], hx[0])), np.hypot(*hx), vel[i, k, 0], vel[i, k, 1], 1))
    J[m] = dict(H=np.array(H, np.float32).reshape(-1, 10), V=np.array(V, np.float32).reshape(-1, 9), teams=[r["robots"][s]["team"] for s in SL], slots=SL, layout=lay, cal=e["cal"], broadcast=b, video=e["video"], windows=[(int(fr[a]), int(fr[min(n - 1, a + wl)])) for a in sorted(ch)])
pickle.dump(J, open(OUT, "wb")); print(len(J), "matches; heading rows", sum(len(j["H"]) for j in J.values()), "pictures", sum(len(j["V"]) for j in J.values()), "no view camera:", sorted(nov))
