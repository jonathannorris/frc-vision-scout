"""angle96.py <cuts dir> <out.csv>: per team and event, how the direction to the hub sits on the chassis at launch moments, and which way the robot drives in the same frame"""
import sys, os, glob, pickle, collections, numpy as np, pandas as pd
w180 = lambda a: (np.asarray(a, float) + 180) % 360 - 180
ANG = os.environ.get("ANG", "ang")
def rows(d):
    R = []
    for p in sorted(glob.glob(d + "/*.pkl") + glob.glob(d + "H/*.pkl") + glob.glob(d + "B/*.pkl") + glob.glob(d + "C/*.pkl")):
        c = pickle.load(open(p, "rb")); h, A = c["H"], c["A"]; m = c["match"]; q = d.rstrip("/").rsplit("/", 1)[0] + "/" + ANG + "/" + m + ("_b" if "/cutsB/" in p else "_c" if "/cutsC/" in p else "") + ".pkl"
        if "hc" in c: A = pickle.load(open(q, "rb")) if os.path.exists(q) else A
        elif ANG != "ang" and os.environ.get("ONLYNEW"): continue
        for i in range(len(h)):
            if not np.isfinite(A[i, 0]): continue
            R.append((m, m.split("_")[0], c["teams"][int(h[i, 1])], c["slots"][int(h[i, 1])], int(h[i, 2]), int(h[i, 0]), h[i, 5], h[i, 6], np.degrees(np.arctan2(h[i, 8], h[i, 7])), np.hypot(h[i, 7], h[i, 8]), *A[i], c["ppm"][i], h[i, 3], h[i, 4], h[i, 9]))
    return pd.DataFrame(R, columns="m ev team slot kind f hub dist trav sp a90 c90 a360 c4 ppm x y nl".split())
def stat(rel, n=1):
    z = np.exp(1j * n * np.radians(rel)).mean() if len(rel) else np.nan; return abs(z), np.degrees(np.angle(z)) / n
def table(D, by, minq=.6):
    O = []
    for k, g in D[D.c90 >= minq].groupby(by):
        L, T = g[g.kind == 0], g[(g.kind == 1)]; rl, rt = w180(L.hub - L.a360), w180(T.trav - T.a360)
        r1, m1 = stat(rl); r4, m4 = stat(rl, 4); r2, m2 = stat(rl, 2); q1, n1 = stat(rt); q2, n2 = stat(rt, 2)
        O.append((*(k if isinstance(k, tuple) else (k,)), L.m.nunique(), len(L), r1, m1, r2, m2, r4, m4, len(T), q1, n1, q2, n2))
    return pd.DataFrame(O, columns=(by if isinstance(by, list) else [by]) + "matches n R1 mean1 R2 mean2 R4 mean4 nt T1 tm1 T2 tm2".split())
if __name__ == "__main__":
    D = rows(sys.argv[1]); D.to_pickle(sys.argv[2].replace(".csv", ".pkl")); t = table(D, ["team"]); t.to_csv(sys.argv[2], index=False); print(len(D), t.shape)
