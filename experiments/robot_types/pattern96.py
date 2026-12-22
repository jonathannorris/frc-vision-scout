"""pattern96.py: can the launches measured in the alliance views (exp 94, frozen output) tell the kind of shooter? Simulated matches, truth known; no team numbers printed"""
import json, glob, sys, os, numpy as np, pandas as pd
D = sys.argv[1]; SL = ["R1", "R2", "R3", "B1", "B2", "B3"]; R = []
def feats(f):
    f = np.sort(f); g = np.diff(f); b = g[g <= 30]
    return dict(n=len(f), pair=np.mean(b <= 1.0) if len(b) > 5 else np.nan, near=np.mean(b <= 2.0) if len(b) > 5 else np.nan, med=np.median(b) if len(b) > 5 else np.nan, cv=b.std() / b.mean() if len(b) > 5 else np.nan, rate=30 / b.mean() if len(b) > 5 else np.nan)
for p in sorted(glob.glob(D + "/truth/*.json")):
    d = json.load(open(p)); m = os.path.basename(p)[:-5]; M = pd.read_csv(f"{D}/out/mod94_{m}.csv"); f0 = 0
    for k, s in enumerate(SL):
        L = [l for l in d["launches"] if l["slot"] == s and l["target"] == "own_hub"]
        if len(L) < 15: continue
        t = feats(np.array([l["launch_frame"] for l in L], float)); q = M[(M.i == k) & (M.target.isin(["own_hub", "shot"]) | (M.i == k) & (M.target != "pass"))]; e = feats(q.f.to_numpy(float))
        R.append(dict(m=m[7:], kind=L[0]["shooter_kind"], no=len({l["outlet"] for l in L}), vol=np.mean([l["volley_size"] for l in L]), **{"t_" + a: b for a, b in t.items()}, **{"e_" + a: b for a, b in e.items()}))
T = pd.DataFrame(R); T = T.sort_values(["no", "kind"]).reset_index(drop=True); pd.set_option("display.width", 250); print(T.drop(columns="m").round(2).to_string())
from itertools import product
def auc(a, b): return np.mean([(x > y) + .5 * (x == y) for x, y in product(a, b)])
for c in ("t_pair", "t_near", "t_cv", "t_rate", "e_pair", "e_near", "e_cv", "e_rate", "e_med"):
    a, b = T[(T.no > 1)][c].dropna(), T[(T.no == 1)][c].dropna(); print(c, "several outlets against one: AUC", round(auc(a, b), 2), len(a), len(b))
