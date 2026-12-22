"""feat96.py: angle features per team (or team and event). Launches of one robot within 1.5 s are one burst and count once."""
import numpy as np, pandas as pd
w180 = lambda a: (np.asarray(a, float) + 180) % 360 - 180; w90 = lambda a: (np.asarray(a, float) + 45) % 90 - 45
def feats(D, by=("team",), minc=.7, vmax=1.6, tol=15):
    by = list(by); L = D[(D.kind == 0) & (D.c90 >= minc)].copy(); L = L[(L.sp.fillna(0) < vmax) & (L.dist > 1.0)]; L["rel"] = w180(L.hub - L.a360); L["r90"] = w90(L.hub - L.a90); L = L.sort_values(["m", "slot", "f"])
    L["b"] = ((L.f.diff().abs() > 45) | (L.slot != L.slot.shift()) | (L.m != L.m.shift())).cumsum(); O = []
    for k, g in L.groupby(by):
        w = 1 / g.groupby("b").b.transform("size"); n = w.sum(); s = (w * (g.r90.abs() <= tol)).sum() / n; z = (w * np.exp(4j * np.radians(g.r90))).sum() / n; z1 = (w * np.exp(1j * np.radians(g.rel))).sum() / n
        back = (w * (np.abs(g.rel) > 135)).sum(); front = (w * (np.abs(g.rel) < 45)).sum(); O.append((*(k if isinstance(k, tuple) else (k,)), g.m.nunique(), len(g), n, s, abs(z), np.degrees(np.angle(z)) / 4, front / n, back / n, 1 - (front + back) / n, abs(z1)))
    return pd.DataFrame(O, columns=by + "matches n bursts S R4 mean4 front back side R1".split())
