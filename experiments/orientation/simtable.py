"""simtable.py <tag> <sim match>...: every method on the same simulated robots, and where the network fails (size, cover, contact, speed). Field picture and alliance views apart"""
import sys; from evalnet import *; from evalband import bget
tag = sys.argv[1]; A = pd.concat([table(tag, m) for m in sys.argv[2:]], ignore_index=True); A = A[(A.ti >= 0) & (A.iou > .35)]; A["e"] = A.err.abs(); pd.set_option("display.width", 200)
# share visible: visible pixels over the whole box, against this robot's own 90th percentile
A["vis"] = A.fill / A.groupby(["m", "ti"]).fill.transform(lambda x: x.quantile(.9)); A["w"] = A.x1 - A.x0; A["ft_s"] = A.t_speed * M_FT; o = []
def row(nm, x): o.append(dict(cut=nm, n=len(x), median=x.e.median(), w10=(x.e <= 10).mean(), w20=(x.e <= 20).mean(), square10=(x.sqoff.abs() <= 10).mean(), gate=(x.q >= .7).mean(), gate_w10=(x.e[x.q >= .7] <= 10).mean(), front45=(x.ef.abs() < 45).mean()))
for c, g in A.groupby("c"):
    row(f"{c}: all", g)
    if c == "field":
        for a, b, n in ((.8, 9, "80 % or more visible"), (.5, .8, "50-80 % visible"), (.33, .5, "33-50 %"), (0, .33, "under 33 %")): row(f"{c}: {n}", g[(g.vis >= a) & (g.vis < b)])
        for a, b in ((0, 75), (75, 95), (95, 120), (120, 999)): row(f"{c}: {a}-{b} px wide", g[(g.w >= a) & (g.w < b)])
    else:
        for a, b in ((0, 60), (60, 90), (90, 140), (140, 999)): row(f"{c}: {a}-{b} px wide", g[(g.w >= a) & (g.w < b)])
        row(f"{c}: partly under a score graphic", g[g.hid > .05])
    row(f"{c}: another robot within 3.3 ft", g[g.near_m < 1.0]); 
    for a, b in ((0, 1.6), (1.6, 6), (6, 10), (10, 99)): row(f"{c}: {a}-{b} ft/s", g[(g.ft_s >= a) & (g.ft_s < b)])
D = pd.DataFrame(o).set_index("cut"); print(D.round(3).to_string()); D.round(4).to_csv(E + f"/tables/sim_{tag}.csv")
if os.path.exists(PC + "/band/" + sys.argv[2] + ".pkl"):
    B = pd.concat([bget(m) for m in sys.argv[2:] if os.path.exists(f"{PC}/band/{m}.pkl")], ignore_index=True); B = B[B.ti >= 0]; B["eb"] = np.abs(wrap90(B.a90 - B.t_yaw)); q = B.merge(A[["m", "frame", "cam", "bu", "bv", "e"]], on=["m", "frame", "cam", "bu", "bv"]); print("same robots:"); print(q.groupby("c").apply(lambda x: pd.Series(dict(n=len(x), colour_med=x.eb.median(), colour_w10=(x.eb <= 10).mean(), net_med=x.e.median(), net_w10=(x.e <= 10).mean(), square_w10=(x.sqoff.abs() <= 10).mean()))).round(3))
