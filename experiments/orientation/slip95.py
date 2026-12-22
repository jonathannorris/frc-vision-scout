"""slip95.py <tag> <sim match>...: following the angle through time. (1) error of the smoothed heading with field camera only / all cameras; (2) quarter turns: how long the smoothed track stays on one quarter turn
relative to the truth (a slip = the offset from truth jumps to another multiple of 90 deg), with and without the network's own guess of the front; (3) turning rates"""
import sys; from track95 import *; O = []; SR = []
for m in sys.argv[2:]:
    d = load(m, corners=False); T, P, a, b = get(sys.argv[1], m); T = slots(d, T); t = truth_rows(T)
    for nm, cams, kw in (("field", ("field",), {}), ("all", ("field", "red", "blue"), {}), ("field, angle only", ("field",), dict(quarter=False)), ("all, angle only", ("field", "red", "blue"), dict(quarter=False))):
        R = run(d, T, P, a, b, cams, **kw).merge(t, on=["slot", "frame"], how="left").sort_values(["slot", "frame"]); g = R[R.t_yaw.notna()]
        if kw:       # continuity only: start on the true quarter turn, then always the nearest quarter turn
            for s, x in g.groupby("slot"):
                f, q, y, ti = x.frame.to_numpy(), x.a90.to_numpy(), x.t_yaw.to_numpy(), x.ti.to_numpy(); cur = y[0]; h0 = f[0]; good = 0; n = 0
                for i in range(len(f)):
                    if i and ti[i] != ti[i - 1]: cur = y[i]; h0 = f[i]          # the pipeline's track changed robots: start again, not counted as a slip
                    cur = cur + float(wrap90(q[i] - cur)); n += 1
                    if abs(float(wrap180(cur - y[i]))) > 45: SR.append(dict(m=m, how=nm, slot=s, hold=(f[i] - h0) / 30, slipped=True)); cur = y[i]; h0 = f[i]
                SR.append(dict(m=m, how=nm, slot=s, hold=(f[-1] - h0) / 30, slipped=False))
        e = np.abs(wrap90(g.a90 - g.t_yaw)); r = dict(m=m, how=nm, med=np.median(e), w10=(e <= 10).mean(), w15=(e <= 15).mean())
        if not kw:
            z = np.abs(wrap180(g.a360 - g.t_yaw)); r.update(front=(z < 45).mean(), half=(z > 135).mean(), sure=(g.c360 > .95).mean(), front_sure=(z[(g.c360 > .95).to_numpy()] < 45).mean()); k = np.asarray(z >= 45); s = g.slot.to_numpy(); f = g.frame.to_numpy(); ch = np.r_[True, (k[1:] != k[:-1]) | (s[1:] != s[:-1])]; st = np.where(ch)[0]; en = np.r_[st[1:], len(k)]; bad = [(f[j - 1] - f[i]) / 30 + .1 for i, j in zip(st, en) if k[i]]; r.update(wrong_spells=len(bad), wrong_spell_med_s=np.median(bad) if bad else 0)
        O.append(r)
D = pd.DataFrame(O); S = pd.DataFrame(SR); pd.set_option("display.width", 220); print(D.groupby("how").mean(numeric_only=True).round(3).to_string()); D.to_csv(E + f"/tables/time_{sys.argv[1]}_sim.csv", index=False)
for h, g in S.groupby("how"): tot = g.hold.sum(); n = g.slipped.sum(); print(h, "| slips", n, "in", round(tot), "robot-seconds = one per", round(tot / max(n, 1), 1), "s | median spell", round(g.hold[g.hold > 0].median(), 1), "s")
S.to_csv(E + f"/tables/slips_{sys.argv[1]}_sim.csv", index=False)
