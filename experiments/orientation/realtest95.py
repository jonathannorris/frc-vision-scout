"""realtest95.py <tag> <out csv> <match>...: the pass rule of PROGRESS.md on real matches (gate 0.70, frozen)"""
import sys; from pairs95 import *
tag, out = sys.argv[1:3]; Q = pd.concat([pairs(tag, m) for m in sys.argv[3:]], ignore_index=True); Q["ev"] = Q.m.str.split("_").str[0]; Q.to_pickle(PC + f"/pairs_{tag}.pkl"); qf = .7
R = pd.DataFrame([report(g, qf, qf, m) for m, g in Q.groupby("m")] + [report(Q, 0, 0, "ALL, no gate"), report(Q, qf, qf, "ALL")]).set_index("name"); R.round(3).to_csv(out); pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); print(R.round(2).to_string())
a = R.loc["ALL"]; one = R.iloc[:-2]
print("rule 1:", a.medD <= 10 and a.D15 >= .65, "| rule 2:", a.D15 - a.shuf15 >= .25 and (one.D15 > one.shuf15).all(), "| rule 3:", min(a.off15_fv, a.off15_vf) >= .5 and min(a.nearer_fv, a.nearer_vf) >= .7, "| rule 4:", a.kept >= .4, "| size:", a.n >= 1000 and len(one) >= 6)
g = Q[(Q.q_f >= qf) & (Q.q_v >= qf)]; print("by event", g.groupby("ev").D.agg(["size", "median", lambda x: (x <= 15).mean()]).round(2).T.to_string()); s = wrap90(g.a90_f - g.a90_v); print("signed median", round(float(np.median(s)), 1), "by view", g.assign(s=s).groupby("view").s.median().round(1).to_dict())
rng = np.random.default_rng(0); ms = g.m.unique(); bt = [np.concatenate([g.D[g.m == m].to_numpy() for m in rng.choice(ms, len(ms))]) for _ in range(500)]; print("95 % range over matches: median", np.percentile([np.median(x) for x in bt], [2.5, 97.5]).round(1), "within 15", np.percentile([(x <= 15).mean() for x in bt], [2.5, 97.5]).round(2))
