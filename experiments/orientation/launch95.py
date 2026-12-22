"""launch95.py <tag> <match>...: launch direction against the measured heading, per robot. Bearing expected from the simulated-video session's descriptions (0 = over the intake side, 180 = over the back, None = turret)"""
import sys, glob; from track95 import *
SYN = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "synthetic")
def profiles():
    R = {}
    for f in sorted(glob.glob(SYN + "/robot_profiles*.json")):
        ev = os.path.basename(f)[15:-5].strip("_") or "2026oncmp2"
        for t, p in json.load(open(f)).items(): s = p.get("shooter") or {}; R.setdefault(t, {})[ev] = (s.get("kind"), s.get("bearing_deg"))
    return R
def expected(t, ev, R):
    v = R.get(str(t));
    if not v: return None, None, "none"
    if ev in v: return (*v[ev], "same event")
    u = set(v.values()); return (*list(u)[0], "other event") if len(u) == 1 or len({x[1] for x in u}) == 1 else (None, None, "contradicting")
def conc(a, n=1): z = np.exp(1j * n * np.radians(a)).mean(); return abs(z), np.degrees(np.angle(z)) / n
def table(tag, m, minq=.6):
    d = load(m, corners=False); T, P, a, b = get(tag, m); T = slots(d, T); R = run(d, T, P, a, b); L = d["launches"]; L = L[L.slot.isin(SL) & np.isfinite(L.vx)].copy(); L["dir"] = np.degrees(np.arctan2(L.vy, L.vx)); L["frame"] = (L.launch_frame // STEP) * STEP; q = L.merge(R, on=["slot", "frame"]); q = q[q.c90 >= minq]; q["rel"] = wrap180(q.dir - q.a360); q["m"] = m; q["team"] = pd.to_numeric(q.team).fillna(0).astype(int).astype(str); return q, d
if __name__ == "__main__":
    prof = profiles(); O = []
    for m in sys.argv[2:]:
        q, d = table(sys.argv[1], m); ev = m.split("_")[0].replace("sim", "on") if "sim" in m else m.split("_")[0]; ev = {"2026oncmptx": "2026cmptx", "2026ondal": "2026dal"}.get(ev, ev)
        for (s, t), g in q.groupby(["slot", "team"]):
            k, br, src = expected(t, ev, prof); r4, _ = conc(g.rel, 4); r1, mu = conc(g.rel, 1); O.append(dict(m=m, slot=s, team=t, kind=k, bearing=br, src=src, n=len(g), R90=r4, off90=float(wrap90(_)), R360=r1, mean360=mu, within45=np.nan if br is None else (np.abs(wrap180(g.rel - br)) < 45).mean(), opposite=np.nan if br is None else (np.abs(wrap180(g.rel - br)) > 135).mean()))
    D = pd.DataFrame(O); pd.set_option("display.width", 220); print(D.round(2).to_string()); D.to_csv(E + f"/tables/launch_{sys.argv[1]}_{'sim' if 'sim' in sys.argv[2] else 'real'}.csv", index=False)
