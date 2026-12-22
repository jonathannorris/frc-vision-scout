"""assign95.py <tag> <sim match>...: launches the pipeline found, given to a robot; does the measured heading (with the robot's known launch side) tell a wrong robot from the right one?
Truth: the simulated launch nearest in time and place. Only robots whose shooter does not turn (bearing known) can be tested."""
import sys; from launch95 import *
prof = profiles(); O = []
for m in sys.argv[2:]:
    q, d = table(sys.argv[1], m, minq=0.); ev = "2026" + {"cmptx": "cmptx", "dal": "dal"}.get(m[7:].split("_")[0], "on" + m[7:].split("_")[0]); t = [x for x in d["truth"]["launches"] if not x["human_player"]]; tf = np.array([x["launch_frame"] for x in t]) - d["truth"]["first_source_frame"]; txy = np.array([x["launch_xy"] for x in t]); tv = np.array([x["velocity_xyz_mps"][:2] for x in t]); ts = np.array([x["slot"] for x in t])
    dd = load(m, corners=False); T, P, a, b = get(sys.argv[1], m); T = slots(dd, T); R = run(dd, T, P, a, b).set_index(["slot", "frame"]); tr = dd["tracks"].set_index(["slot", "frame"]); rob = dd["truth"]["robots"]
    # track slot -> true robot at each moment, by position
    for _, r in q.iterrows():
        f = int(r.launch_frame); c = np.abs(tf - f) + 6 * np.linalg.norm(txy - [r.launch_x, r.launch_y], axis=1) + 4 * np.linalg.norm(tv - [r.vx, r.vy], axis=1); k = c.argmin()
        if abs(tf[k] - f) > 6 or np.linalg.norm(txy[k] - [r.launch_x, r.launch_y]) > 1.0: continue
        al = r.alliance; cand = {}
        for s in SL:
            if (s[0] == "R") != (al == "red"): continue
            fr = (f // 3) * 3
            if (s, fr) not in tr.index or (s, fr) not in R.index: continue
            w = tr.loc[(s, fr)]; h = R.loc[(s, fr)]; D = [np.hypot(rob[z]["x"][f] - w.x_m, rob[z]["y"][f] - w.y_m) for z in SL if z[0] == s[0]]; z = [z for z in SL if z[0] == s[0]][int(np.argmin(D))]
            if min(D) > 1.2: continue
            br = expected(rob[z]["team"], ev, prof)[1]; cand[s] = dict(true=z, dist=np.hypot(w.x_m - r.launch_x, w.y_m - r.launch_y), br=br, c90=h.c90, c360=h.c360, off=np.nan if br is None else abs(float(wrap180(r.dir - h.a360 - br))), off_true=np.nan if br is None else abs(float(wrap180(r.dir - np.degrees(rob[z]["yaw"][f]) - br))))
        if r.slot not in cand: continue
        me = cand[r.slot]; oth = [(v["dist"], s) for s, v in cand.items() if s != r.slot and v["dist"] < 2.5]; right = me["true"] == ts[k]; o = min(oth)[1] if oth else None
        O.append(dict(m=m, right=right, fixed=me["br"] is not None, off=me["off"], off_true=me["off_true"], near=o is not None, o_right=o is not None and cand[o]["true"] == ts[k], o_fixed=o is not None and cand[o]["br"] is not None, o_off=cand[o]["off"] if o else np.nan, o_off_true=cand[o]["off_true"] if o else np.nan))
D = pd.DataFrame(O); D.to_csv(E + f"/tables/assign_{sys.argv[1]}.csv", index=False); print(len(D), "launches; right robot", D.right.mean().round(3), "| fixed share", D.fixed.mean().round(2), "| another robot of the alliance within 2.5 m", D.near.mean().round(3))
F = D[D.fixed]; print("fixed shooters, launch off the expected side by more than 45 deg: right robot", (F[F.right].off > 45).mean().round(3), "wrong robot", (F[~F.right].off > 45).mean().round(3), "n wrong", (~F.right).sum(), "| with the TRUE heading:", (F[F.right].off_true > 45).mean().round(3), (F[~F.right].off_true > 45).mean().round(3))
G = D[D.near]; sw = lambda g, a, b: (g[a] > 45) & ~(g[b] > 45)
for a, b, nm in (("off", "o_off", "measured heading"), ("off_true", "o_off_true", "true heading")): s = sw(G, a, b) & G.fixed; print(nm, ": launches with a partner near", len(G), "right before", G.right.mean().round(3), "| moved to the partner", s.sum(), "of them now right", G[s].o_right.sum(), "were right before", G[s].right.sum(), "| right after", (np.where(s, G.o_right, G.right)).mean().round(3))
