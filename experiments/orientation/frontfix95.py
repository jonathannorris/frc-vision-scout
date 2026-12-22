"""frontfix95.py <tag> <match>...: robots with a non-turning shooter: share of launches on the described side as the network calls the front, and after turning that robot's front by the one quarter turn that fits its first half of
launches best, scored on the second half"""
import sys; from launch95 import *; prof = profiles(); O = []
for m in sys.argv[2:]:
    q, d = table(sys.argv[1], m); ev = m.split("_")[0].replace("sim", "on"); ev = {"2026oncmptx": "2026cmptx", "2026ondal": "2026dal"}.get(ev, ev)
    for (s, t), g in q.groupby(["slot", "team"]):
        br = expected(t, ev, prof)[1]
        if br is None or len(g) < 16: continue
        g = g.sort_values("frame"); r = wrap180(g.rel.to_numpy() - br); h = len(r) // 2; f = [np.mean(np.abs(wrap180(r[:h] + 90 * k)) < 45) for k in range(4)]; k = int(np.argmax(f)); O.append(dict(m=m, team=t, n=len(r), asis=np.mean(np.abs(r[h:]) < 45), turn=90 * k, fixed=np.mean(np.abs(wrap180(r[h:] + 90 * k)) < 45), first=max(f)))
D = pd.DataFrame(O); w = lambda c, x: round((x[c] * x.n).sum() / x.n.sum(), 3); print(len(D), "robots; as is", w("asis", D), "after the turn", w("fixed", D), "| robots needing no turn", (D.turn == 0).sum(), "half turn", (D.turn == 180).sum(), "quarter", D.turn.isin([90, 270]).sum(), "| over 75 % right after:", (D.fixed > .75).sum(), "as is:", (D.asis > .75).sum()); D.round(3).to_csv(E + f"/tables/front_launch_{sys.argv[1]}_{'sim' if 'sim' in sys.argv[2] else 'real'}.csv", index=False)
