"""evalnet.py <tag> <match>...: the crop networks against the truth of simulated matches"""
import sys; from lib95 import *
def ang(P):
    q = P.reshape(len(P), 4, 30).sum(1); k = q.argmax(1); i = np.arange(len(P)); w = np.stack([q[i, (k + j) % 30] for j in range(-3, 4)], 1); a = (3 * (k + (w * np.arange(-3, 4)).sum(1) / w.sum(1))) % 90
    s = np.stack([sum(P[i, (k + 30 * z + j) % 120] for j in range(-3, 4)) for z in range(4)], 1); z = s.argmax(1); f = 3. * k + 90 * z; a4 = f + wrap90(a - 3. * k); return a, w.sum(1), a4 % 360, s.max(1) / s.sum(1)
def table(tag, m):
    d = pickle.load(open(f"{PC}/preds/{tag}_{m}.pkl", "rb")); T = d["table"].copy(); P = d["p"].astype(np.float32); T["rel"], T["q"], f, T["qf"] = ang(P); T["a90"] = (T.rel + T.az) % 90; T["a360"] = wrap180(f + T.az); T["m"] = m; T = T[(T.frame >= d["start"])]
    if "t_yaw" in T: T["err"] = wrap90(T.a90 - T.t_yaw); T["ef"] = wrap180(T.a360 - T.t_yaw); T["sqoff"] = wrap90(T.t_yaw)
    T["c"] = np.where(T.cam == "field", "field", "view"); return T
def g(x): return pd.Series(dict(n=len(x), med=x.err.abs().median(), w10=(x.err.abs() <= 10).mean(), w15=(x.err.abs() <= 15).mean(), sq10=(x.sqoff.abs() <= 10).mean(), front45=(x.ef.abs() < 45).mean(), half=(x.ef.abs() > 135).mean()))
if __name__ == "__main__":
    pd.set_option("display.width", 220); A = pd.concat([table(sys.argv[1], m) for m in sys.argv[2:]]); A = A[(A.ti >= 0) & (A.iou > .35)]
    print(A.groupby("c").apply(g).round(3)); print(A.groupby(["c", "m"]).apply(g).round(3)); A["qq"] = pd.cut(A.q, [0, .3, .5, .7, .85, .95, 1.01]); print(A.groupby(["c", "qq"], observed=True).apply(g).round(3))
