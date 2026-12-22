"""evalband.py <tag> <match>...: the colour method against truth (simulation) or against the network and between the two cameras (real)"""
import sys; from pairs95 import *
def bget(m):
    d = pickle.load(open(f"{PC}/band/{m}.pkl", "rb")); T = d["table"]; s = np.nan_to_num(d["s"], nan=-1); k = s.argmax(1); i = np.arange(len(T)); far = np.stack([s[i, (k + z) % 30] for z in range(5, 26)], 1).max(1); T["a90"] = 3. * k; T["top"] = s[i, k]; T["margin"] = T.top - far; T["m"] = m; T["ok"] = (T.top > .55) & (T.margin > .06) & (T.bhid < .25); T["c"] = np.where(T.cam == "field", "field", "view"); return T
if __name__ == "__main__":
    O = []
    for m in sys.argv[2:]:
        T = bget(m); r = dict(m=m, ok_field=T[T.c == "field"].ok.mean(), ok_view=T[T.c == "view"].ok.mean())
        for c in ("field", "view"):
            g = T[T.c == c]
            if "ti" in T: g = g[g.ti >= 0]; e = pd.Series(np.abs(wrap90(g.a90 - g.t_yaw)), g.index); r.update({c + "_med": e.median(), c + "_10": (e <= 10).mean(), c + "_okmed": e[g.ok].median(), c + "_ok10": (e[g.ok] <= 10).mean()})
        N, P, a, b = get(sys.argv[1], m); q = T.merge(N[["frame", "cam", "bu", "bv", "a90", "q"]], on=["frame", "cam", "bu", "bv"], suffixes=("", "_n")); q = q[q.ok & (q.q >= .7)]; D = pd.Series(np.abs(wrap90(q.a90 - q.a90_n)), q.index); r.update({f"net_{c}_med": D[q.c == c].median() for c in ("field", "view")}); r.update({f"net_{c}_15": (D[q.c == c] <= 15).mean() for c in ("field", "view")})
        O.append(r)
    print(pd.DataFrame(O).set_index("m").round(2).T.to_string())
