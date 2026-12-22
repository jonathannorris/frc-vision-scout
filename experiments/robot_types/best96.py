"""best96.py <E>: one best picture per read team -> best_pictures/<team>.jpg and index.csv; and the plain angle tables for experiment 95"""
import sys, os, json, pickle, shutil, numpy as np, pandas as pd
E = sys.argv[1]; sys.path.insert(0, E + "/scripts"); from feat96 import feats, w90, w180; from join96 import angle, fires
D = pd.concat([pd.read_pickle(f"{E}/tables/pics{x}.pkl").assign(d=x) for x in "OHD"], ignore_index=True); D = D[(D.bump > .012) & (D.hid < .06)]; W = pd.read_csv(E + "/tables/teams96.csv", dtype={"team": str}).set_index("team"); O = E + "/best_pictures"; shutil.rmtree(O, ignore_errors=True); os.makedirs(O)
D["q"] = np.log(np.clip(D.w, 30, 260)) + .35 * np.log(np.clip(D.sharp, 50, 4000)) + .6 * np.clip(D.bump, 0, .12) / .12 + .3 * (D.cam > 0) - .15 * D.sp; R, c = [], {}
b = D.sort_values("q", ascending=False).drop_duplicates("team"); b = b[b.team.isin(W.index)].sort_values("m")
for r in b.itertuples():
    p = f"{E}/cuts{'' if r.d == 'O' else r.d}/{r.m}.pkl"
    if p not in c: c = {p: pickle.load(open(p, "rb"))}
    open(f"{O}/{r.team}.jpg", "wb").write(c[p]["jpg"][r.i]); w = W.loc[r.team]; R.append(dict(team=r.team, match=r.m, frame=r.f, camera=["field", "red side view", "blue side view"][r.cam], type=w.type, read_as=w.read_as, confidence=w.confidence))
R = pd.DataFrame(R); R["n"] = R.team.astype(int); R.sort_values("n").drop(columns="n").to_csv(O + "/index.csv", index=False); print(len(R), "best pictures")
A = pd.read_pickle(E + "/tables/launch_angles.pkl")
def tab(by):
    F = feats(A, by=by); F["shooter"] = [{"fixed": "does not turn", "turret": "turns"}.get(angle(s, n), "not clear") for s, n in zip(F.S, F.bursts)]; F["side"] = [fires(f) or "" for f in F.itertuples()]; F = F.rename(columns=dict(n="launches", S="share_on_axis", R4="concentration_mod90", mean4="mean_offset_mod90_deg", front="share_front", back="share_back", side="side")); return F
def out(by, f):
    F = feats(A, by=by); F["verdict"] = [{"fixed": "does_not_turn", "turret": "turns"}.get(angle(s, n), "not_clear") for s, n in zip(F.S, F.bursts)]; F["fires"] = [fires(f_) or "unknown" for _, f_ in F.iterrows()]
    F = F.rename(columns=dict(n="launches", S="share_on_axis", R4="concentration_mod90", mean4="mean_offset_mod90_deg", front="share_front", back="share_back", side="share_sideways", R1="concentration_360")); F["k"] = F.team.astype(int); F.sort_values(["k"] + [b for b in by if b != "team"]).drop(columns="k").round(3).to_csv(f"{E}/tables/{f}", index=False); return F
T = out(("team",), "team_angles.csv"); V = out(("team", "ev"), "team_event_angles.csv"); print(len(T), T.verdict.value_counts().to_dict(), len(V))
L = A[["team", "ev", "m", "slot", "f", "x", "y", "hub", "dist", "sp", "a90", "c90", "a360", "c4", "a360_b", "c4_b"]].rename(columns=dict(ev="event", m="match", f="frame", hub="bearing_to_hub_deg", dist="hub_m", sp="speed_mps", a90="chassis_mod90_deg", c90="share_mod90", a360="heading_d4a_deg", c4="quarter_share_d4a", a360_b="heading_d12_deg", c4_b="quarter_share_d12")); L.round(3).to_csv(E + "/tables/launch_angles.csv", index=False); print(len(L), "launch rows", os.path.getsize(E + "/tables/launch_angles.csv") >> 10, "kB")
