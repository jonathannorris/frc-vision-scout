"""build96.py <E>: everything -> team_types_pipeline.json, tables/teams96.csv, tables/score_final.txt (rule v3, PROGRESS.md)"""
import sys, os, json, glob, collections; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import angle96 as A, numpy as np, pandas as pd
from join96 import readings, angle, fires, COL, FIXED; from feat96 import feats, w90
E = sys.argv[1]; K = ["m", "slot", "f", "x"]
def merged():
    c = E + "/tables/launch_angles.pkl"
    if os.path.exists(c): return pd.read_pickle(c)
    A.ANG = "ang"; a = A.rows(E + "/cuts").drop_duplicates(K); A.ANG = "ang12"; b = A.rows(E + "/cuts").drop_duplicates(K)[K + ["a90", "c90", "a360", "c4"]]; j = a[a.kind == 0].merge(b, on=K, how="left", suffixes=("", "_b")); new = j.a90_b.notna() & (j.a90 != j.a90_b); d = np.abs(w90(j.a90 - j.a90_b))
    j["c90"] = np.where(new, np.where(d <= 12, np.maximum(j.c90, j.c90_b), 0.), j.c90); j["a90"] = np.where(new, (j.a90 + w90(j.a90_b - j.a90) / 2) % 90, j.a90); j.to_pickle(c); return j
def v3(pic, su, S, n):
    a = angle(S, n) if n else "silent"; sure_turret = S <= .35 and n >= 20
    if pic in FIXED:
        if su == "h": return (pic, "high") if a != "turret" else (pic, "low")
        if su == "m": return ("turret", "medium") if sure_turret else (pic, "low") if a == "turret" else (pic, "medium")
    if pic in ("turret", "twin"):
        if a == "fixed": return pic, "low"
        if su == "h": return pic, "high"
        if su == "m": return pic, "high" if a == "turret" else "medium" if n >= 8 else "low"
    if S <= .42 and n >= 15: return ("twin" if pic == "twin" else "turret"), "medium"
    return ("plain" if pic == "plain" else pic), "low"
PER = lambda e: "prov" if e.startswith("2026oncmp") else "houston" if e in ("2026arc", "2026cur", "2026dal", "2026gal", "2026hop", "2026joh", "2026mil", "2026new", "2026cmptx") else e
CHANGED = {"6975": ["1"], "772": ["b"], "9062": ["b"], "8081": ["b"]}      # another robot seen at the older event
if __name__ == "__main__":
    D = merged(); D["per"] = D.ev.map(PER); F = feats(D).set_index("team"); FE = feats(D, by=("team", "per")).set_index(["team", "per"]); T = json.load(open(E + "/tables/truth96.json")); H = json.load(open(E + "/tables/held.json"))
    Z = readings(E, "z") if os.path.exists(E + "/tables/z_key.json") else {}; ZK = {v["team"]: v for v in json.load(open(E + "/tables/z_key.json")).values()} if Z else {}
    R = {}
    for pre in ("onA", "onB", "hA", "hB", "hC", "hD", "hE"):       # later sheets show the later event: they win
        for t, r in readings(E, pre).items(): r["sheet"] = pre; R.setdefault(t, []).append(r)
    s = pd.read_csv(E + "/tables/robots96.csv", dtype={"team": str}); evs = s[s.team.notna()].groupby("team").ev.unique(); pics = pd.concat([pd.read_pickle(E + "/tables/picsO.pkl"), pd.read_pickle(E + "/tables/picsH.pkl")]); pics = pics[pics.bump > .012]; O, rows_ = {}, []
    names = dict(wide="wide shooter", single="single narrow shooter", turret="turret", twin="two turrets", plain="shooter not made out")
    for t in sorted(R, key=int):
        r = R[t][-1]; f = F.loc[t] if t in F.index else None; S, n = (float(f.S), float(f.bursts)) if f is not None else (0., 0.); ty, c = v3(r["pic"], r["sure"], S, n); z = Z.get(t); second = "not read again"
        if z: second = "same" if z["pic"] == ty else f"differs ({z['pic']})"
        if c == "medium" and second != "same": c = "low"                # rule v4: medium only when a second, blind reading of other pictures agrees
        nets = [x["hopper"] for x in [r] + ([z] if z else [])]; hop = "n" if "n" in nets else r["hopper"]      # my misses on the test teams were nets not noticed, never the other way
        six = ("wide_net" if hop == "n" else "wide_clear") if ty == "wide" else ty; fi = fires(f) if ty in FIXED else None
        dis = len({x["pic"] for x in R[t]}) > 1; a = angle(S, n) if n else "silent"
        m = sorted(set(pics[pics.team == t].m) | set(D[D.team == t].m)); note = f"picture: {names[r['pic']]} ({dict(h='plainly seen', m='partly seen', l='a guess')[r['sure']]}); " + (f"hub on a chassis axis in {100 * S:.0f} % of {n:.0f} launch bursts" + ({"fixed": " = does not turn", "turret": " = turns", "silent": ""}[a]) if n >= 5 else "too few launches for the angle") + (f"; second reading {second}" if z else "")
        e = dict(type=six, fires=fi or "unknown", hopper={"c": "clear", "n": "net", "k": "black"}.get(hop, "unknown"), frame=COL.get(r["frame"]), accent=COL.get(r["accent"]), confidence=c, by="pipeline", note=note, matches=len(m), turns={"fixed": False, "turret": True}.get(a)); X = {}
        for p in FE.loc[t].index if t in FE.index.get_level_values(0) else []:
            g = FE.loc[(t, p)]; ga = angle(g.S, g.bursts); per_ev = [x for x in evs[t] if PER(x) == p]
            if len({PER(x) for x in evs[t]}) < 2 or not (g.bursts >= 8 or p in r["periods"]): continue
            q = dict(e); q["matches"] = len({x for x in m if PER(x.split("_")[0]) == p})
            if ga == "turret" and ty in FIXED and g.bursts >= 10 or ga == "fixed" and ty in ("turret", "twin"): q.update(confidence="low", note="the angle at launch says " + ("it turns" if ga == "turret" else "it does not turn") + f" at this event ({100 * g.S:.0f} % of {g.bursts:.0f} bursts), unlike the default")
            elif t in CHANGED and p != r["periods"][0]: q.update(type="plain", confidence="low", note="another robot is seen at this event")
            fe = fires(g) if ty in FIXED else None
            if fe: q["fires"] = fe
            q["turns"] = {"fixed": False, "turret": True}.get(ga)
            for x in per_ev: X[x] = q
        O[t] = dict(default=e, **({"events": X} if X else {})); rows_.append(dict(team=t, type=six if c != "low" else "plain", read_as=six, confidence=c, matches=len(m), picture=r["pic"], sure=r["sure"], hopper=e["hopper"], bursts=round(n, 1), S=round(S, 2), angle=a, second=second, fires=e["fires"], events=" ".join(X), note=r["note"]))
    json.dump(O, open(E + "/team_types_pipeline.json", "w"), indent=0); W = pd.DataFrame(rows_); W.to_csv(E + "/tables/teams96.csv", index=False)
    print(len(W), "teams; confidence", W.confidence.value_counts().to_dict()); print(pd.crosstab(W.read_as, W.confidence).to_string()); print("angle speaks:", W.angle.value_counts().to_dict(), " fires:", W[W.confidence != "low"].fires.value_counts().to_dict())
    print("\n== held-back teams, rule v3 (set after they were open)"); Z = []
    for pre in ("heldA", "heldB"):
        for t, r in readings(E, pre).items():
            d = list(T[t].values())[-1]; f = F.loc[t] if t in F.index else None; S, n = (float(f.S), float(f.bursts)) if f is not None else (0., 0.); ty, c = v3(r["pic"], r["sure"], S, n); k = {"fixed": "single"}.get(d["kind"], d["kind"]); Z.append(dict(t=t, kind=k, pic=r["pic"], su=r["sure"], S=round(S, 2), n=round(n), ang=angle(S, n), ty=ty, c=c, ok=ty == k, fi=fires(f), tf={0: "front", 180: "back"}.get(d["bearing"])))
    Z = pd.DataFrame(Z); print(Z.to_string()); u = Z[Z.t != "2702"]; print(u.groupby("c").ok.agg(["sum", "size"]).to_string())
    print("\n== angle alone, all described teams"); Q = []
    for t, v in T.items():
        if t in F.index:
            f = F.loc[t]; k = {x["kind"] for x in v.values()}; b = {x["bearing"] for x in v.values()}; Q.append(dict(t=t, held=t in H, turns="turret" in k, ang=angle(f.S, f.bursts), S=round(f.S, 2), n=round(f.bursts, 1), fi=fires(f), tf={0: "front", 180: "back"}.get(list(b)[0]) if len(b) == 1 else None))
    Q = pd.DataFrame(Q); q = Q[(Q.ang != "silent") & ~Q.t.isin(["2609", "2702"])]; print(q.assign(ok=(q.ang == "turret") == q.turns).groupby(["held", "turns"]).ok.agg(["sum", "size"]).to_string()); print("wrong:", q[(q.ang == "turret") != q.turns].to_string()); q = Q[~Q.turns & Q.fi.notna() & Q.tf.notna()]; print("front/back", q.assign(ok=q.fi == q.tf).groupby("held").ok.agg(["sum", "size"]).to_string()); print("disputed", Q[Q.t.isin(["2609", "2702"])].to_string())
