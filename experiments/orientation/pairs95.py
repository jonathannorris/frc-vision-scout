"""pairs95: the same robot at the same moment in the field picture and in an alliance picture, and how far apart the two separately measured chassis angles are"""
import sys; from lib95 import *; from evalnet import ang


def get(tag, m):
    d = pickle.load(open(f"{PC}/preds/{tag}_{m}.pkl", "rb")); T = d["table"].reset_index(drop=True); P = d["p"].astype(np.float32); T["rel"], T["q"], f, T["qf"] = ang(P); T["a90"] = (T.rel + T.az) % 90; T["a360"] = wrap180(f + T.az); T["i"] = np.arange(len(T)); T["m"] = m
    if "t_yaw" in T: T["err"] = wrap90(T.a90 - T.t_yaw); T["ef"] = wrap180(T.a360 - T.t_yaw); T["sqoff"] = wrap90(T.t_yaw)
    T["edge"] = (T.cam != "field") & ((T.x0 < 6) | (T.x1 > 1914) | (np.abs(T.x1 - 956) < 8) | (np.abs(T.x0 - 964) < 8) | (T.y1 > 1074))
    return T, P, d["start"], d["end"]


def link(T, near=1.0, alone=1.0):
    """pairs (row of the field picture, row of the alliance picture): same colour, mutual nearest on the floor within `near` m, and no other robot of that colour within `alone` m more of either"""
    F, V = T[T.cam == "field"], T[T.cam != "field"]; bf = F.groupby(["frame", "al"]).indices; fx, vx = F[["x", "y"]].to_numpy(), V[["x", "y"]].to_numpy(); fi, vi = F.i.to_numpy(), V.i.to_numpy(); out = []
    for (f, al, c), j in V.groupby(["frame", "al", "cam"]).indices.items():
        i = bf.get((f, al))
        if i is None: continue
        D = np.linalg.norm(fx[i][:, None] - vx[j][None], axis=-1)
        for b in range(len(j)):
            a = D[:, b].argmin()
            if D[a, b] > near or D[a].argmin() != b: continue
            o = np.delete(D[:, b], a); o2 = np.delete(D[a], b)
            if (len(o) and o.min() < D[a, b] + alone) or (len(o2) and o2.min() < D[a, b] + alone * .6): continue
            out.append((fi[i[a]], vi[j[b]], D[a, b]))
    return np.array(out) if out else np.zeros((0, 3))


def pairs(tag, m):
    T, P, a, b = get(tag, m); T = T[(T.frame >= a) & (T.frame <= b) & ~T.edge & (T.hid < .5)]; L = link(T); T = T.set_index("i"); f, v = L[:, 0].astype(int), L[:, 1].astype(int); q = pd.DataFrame(dict(m=m, frame=T.frame.reindex(f).to_numpy(), view=T.cam.reindex(v).to_numpy(), al=T.al.reindex(f).to_numpy(), dist=L[:, 2]))
    for n, i in (("f", f), ("v", v)):
        for c in ["a90", "a360", "q", "qf", "x", "y", "ppm", "az", "conf"] + (["err", "ef", "t_yaw", "ti", "t_speed"] if "t_yaw" in T else []): q[f"{c}_{n}"] = T[c].reindex(i).to_numpy()
    q["D"] = np.abs(wrap90(q.a90_f - q.a90_v)); q["D4"] = np.abs(wrap180(q.a360_f - q.a360_v)); return q


def shuffled(q, k=20, seed=0, gap=90):
    """agreement of the field angle with the alliance angle of another moment of the same match and view (at least 3 s away)"""
    rng = np.random.default_rng(seed); o = []
    for _, g in q.groupby(["m", "view"]):
        a, v, f = g.a90_f.to_numpy(), g.a90_v.to_numpy(), g.frame.to_numpy()
        for _ in range(k): p = rng.permutation(len(g)); s = np.abs(f - f[p]) >= gap; o.append(np.abs(wrap90(a[s] - v[p][s])))
    return np.concatenate(o) if o else np.zeros(0)


def report(q, qf, qv, name=""):
    g = q[(q.q_f >= qf) & (q.q_v >= qv)]
    if len(g) < 5: return dict(name=name, all=len(q), n=len(g))
    s = shuffled(g); r = dict(name=name, all=len(q), n=len(g), kept=len(g) / len(q), medD=g.D.median(), D10=(g.D <= 10).mean(), D15=(g.D <= 15).mean(), shuf15=(s <= 15).mean())
    for x, y, nm in (("f", "v", "fv"), ("v", "f", "vf")):
        h = g[np.abs(wrap90(g["a90_" + x])) > 20]; d0 = np.abs(wrap90(h["a90_" + y])); r[f"off_n_{nm}"] = len(h); r[f"off15_{nm}"] = (h.D <= 15).mean(); r[f"nearer_{nm}"] = (h.D < d0).mean()
    g4 = g[(g.qf_f > .8) & (g.qf_v > .8)]; r["n4"] = len(g4); r["D4_45"] = (g4.D4 < 45).mean()
    if "err_f" in g: r.update(ef=g.err_f.abs().median(), ev=g.err_v.abs().median(), ef15=(g.err_f.abs() <= 15).mean(), ev15=(g.err_v.abs() <= 15).mean(), wronglink=(g.ti_f != g.ti_v).mean())
    return r


if __name__ == "__main__":
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); tag, qf, qv = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]); Q = [pairs(tag, m) for m in sys.argv[4:]]
    R = [report(q, qf, qv, q.m.iloc[0] if len(q) else "-") for q in Q] + [report(pd.concat(Q), qf, qv, "ALL")]; print(pd.DataFrame(R).set_index("name").round(2).T.to_string())
