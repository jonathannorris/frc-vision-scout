"""launch_check95.py <out root>: cross-check of the front without readers. A fixed shooter leaves the robot on one side only, so the angle from the front to the own hub at its launches is the same in every match.
Per team and match: bursts at the own hub, robot nearly still, front marked at 0.94 or more -> mean direction and concentration; fixed = concentrated in every match; jump = two matches more than 60 degrees apart, or one match with two clear groups a quarter turn or more apart"""
import sys, json, glob, os, collections, numpy as np, pandas as pd; from frc_vision_scout import headings as H; from frc_vision_scout.field_geometry import HUB_BLUE, HUB_RED
R = collections.defaultdict(dict); LIM = float(sys.argv[2]) if len(sys.argv) > 2 else .94
for p in sorted(glob.glob(sys.argv[1] + "/*/headings.csv")):
    d = os.path.dirname(p); m = os.path.basename(d); rep = json.load(open(d + "/headings.json"))["robots"]; D = pd.read_csv(p); L = pd.read_csv(d + "/launches.csv")
    if "target" not in L or not len(D): continue
    L = L[L.target == "own_hub"]; T = pd.read_csv(d + "/tracks.csv", usecols=["frame", "slot", "x_m", "y_m"]).set_index(["slot", "frame"])
    for s, v in rep.items():
        g = D[(D.slot == s) & (D.sure == 1) & (D.front_p >= LIM)]; f = np.sort(L[L.slot == s].launch_frame.to_numpy(int))
        if not len(g) or not len(f) or not v["team"]: continue
        xy = T.reindex([(s, q) for q in g.frame]).to_numpy(float); hub = np.asarray(HUB_BLUE if s[0] == "B" else HUB_RED, float)[:2] - xy; sp = np.r_[0, np.hypot(*np.diff(xy, axis=0).T) / np.maximum(np.diff(g.frame) / 30, .1)]; ok = (np.hypot(*hub.T) > 1) & (sp < H.AIM_MPS); a = H.wrap180(np.degrees(np.arctan2(hub[:, 1], hub[:, 0])) - (g.angle + 90 * g.quarter).to_numpy(float)); fr = g.frame.to_numpy(int); B = []
        for b in np.split(f, np.where(np.diff(f) > H.BURST_S * 30)[0] + 1):
            j = ok & (fr >= b[0] - 6) & (fr <= b[-1] + 6)
            if j.any(): z = np.exp(1j * np.radians(a[j])).mean(); B.append(np.degrees(np.angle(z)))
        if B: R[v["team"]][m] = B
O = []
for t, M in R.items():
    al = np.concatenate(list(M.values())); n = len(al)
    if n < 5: continue
    c = {m: (np.degrees(np.angle(np.exp(1j * np.radians(b)).mean())), abs(np.exp(1j * np.radians(b)).mean()), len(b)) for m, b in M.items()}; big = {m: v for m, v in c.items() if v[2] >= 3}; mod = abs(np.exp(4j * np.radians(al)).mean())      # near 1: always on one of the four sides, whatever the front says
    fixed = mod >= .6; tight = {m: v for m, v in big.items() if v[1] >= .8}; far = max([abs(float(H.wrap180(x[0] - y[0]))) for x in tight.values() for y in tight.values()] or [0]); q = np.rint(np.asarray(H.wrap180(al - np.degrees(np.angle(np.exp(4j * np.radians(al)).mean())) / 4)) / 90).astype(int) % 4; sides = np.bincount(q, minlength=4)
    O.append(dict(team=t, bursts=n, matches=len(M), square=round(mod, 2), sides=sides.tolist(), top=round(sides.max() / n, 2), far=round(far), verdict="turret or loose" if not fixed else "JUMP" if far > 60 or (sides.max() / n < .75) else "steady", per_match={m[4:]: (round(float(v[0])), round(float(v[1]), 2), v[2]) for m, v in c.items()}))
O = pd.DataFrame(O).sort_values(["verdict", "bursts"], ascending=[True, False]); print(O.verdict.value_counts().to_dict()); print(O.to_string(index=False)); O.to_json("launch7.json", orient="records")
