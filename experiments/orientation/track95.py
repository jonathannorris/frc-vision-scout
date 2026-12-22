"""track95: one heading per robot through the match from the per-picture profiles (hidden Markov filter over 120 headings, 10 steps a second, turning rates a robot can do)."""
import sys; from lib95 import *; from pairs95 import get
STEP = 3


def slots(d, T):
    """which of the pipeline's six tracks each measurement belongs to (same colour, nearest shown floor position in that frame, within 1.2 m and clearly nearest)"""
    t = d["tracks"]; t = t[t.frame % STEP == 0]; t = t[np.isfinite(t.x_m)]; by = t.groupby(["frame", "alliance"]).indices; X = t[["x_m", "y_m"]].to_numpy(float); S = t.slot.to_numpy(); out = np.full(len(T), "", object); xy = T[["x", "y"]].to_numpy(); dist = np.full(len(T), np.nan)
    for (f, al), i in T.groupby(["frame", "al"]).indices.items():
        j = by.get((f, al))
        if j is None: continue
        D = np.linalg.norm(xy[i][:, None] - X[j][None], axis=-1); k = D.argmin(1); s = np.sort(D, 1); ok = (s[:, 0] < 1.2) & ((s[:, 1] > s[:, 0] + .5) if D.shape[1] > 1 else True)
        for a in range(len(i)):
            if ok[a]: out[i[a]] = S[j[k[a]]]; dist[i[a]] = s[a, 0]
    T["slot"] = out; T["sdist"] = dist
    # one measurement per camera, slot and frame: the nearest
    T["_o"] = T.sdist.fillna(9); u = T[T.slot != ""].sort_values("_o").groupby(["cam", "slot", "frame"]).head(1).index; T.loc[~T.index.isin(u), "slot"] = ""; return T.drop(columns="_o")


def shift(p, az):
    """profile over headings relative to the sight line -> over field headings (0, 3 .. 357)"""
    n = p.shape[1]; k = np.asarray(az, float) / 3.; b = np.arange(n)[None] - k[:, None]; f = np.floor(b).astype(int); w = b - f; i = np.arange(len(p))[:, None]; return (1 - w) * p[i, f % n] + w * p[i, (f + 1) % n]


def kernel(fps=10., s1=60., s2=260., w2=.12):
    """turning: mostly slow (60 deg/s), sometimes fast (260 deg/s, one sigma)"""
    d = wrap180(np.arange(120) * 3.); g = lambda s: (lambda x: x / x.sum())(np.exp(-.5 * (d / max(s / fps, 1.2)) ** 2)); return np.fft.rfft((1 - w2) * g(s1) + w2 * g(s2))


def smooth(L, frames, lo, hi, step=STEP):
    """L: list of (frame, log evidence (120,)) of one robot -> frames grid, posterior (n, 120)"""
    n = (hi - lo) // step + 1; E = np.zeros((n, 120))
    np.add.at(E, (np.asarray(frames) - lo) // step, L); E -= E.max(1, keepdims=True); e = np.exp(E); K = kernel(30. / step); A = np.zeros((n, 120)); a = np.full(120, 1 / 120.)
    con = lambda x: np.maximum(np.fft.irfft(np.fft.rfft(x) * K, 120), 1e-12)
    for t in range(n): a = (con(a) if t else a) * e[t]; a /= a.sum(); A[t] = a
    b = np.ones(120); P = np.zeros_like(A)
    for t in range(n - 1, -1, -1): P[t] = A[t] * b; P[t] /= P[t].sum(); b = con(b * e[t]); b /= b.sum()
    return lo + step * np.arange(n), P


def evidence(P, az, temper=.35, floor=.10, quarter=True):
    q = shift(P, az)
    if not quarter: q = np.tile(q.reshape(len(q), 4, 30).mean(1), (1, 4))
    return temper * np.log((1 - floor) * q + floor / 120.)


def summary(P):
    q = P.reshape(len(P), 4, 30).sum(1); k = q.argmax(1); i = np.arange(len(P)); w = np.stack([q[i, (k + j) % 30] for j in range(-3, 4)], 1); a = 3 * k + 3 * (w * np.arange(-3, 4)).sum(1) / np.maximum(w.sum(1), 1e-9)
    s = np.stack([sum(P[i, (k + 30 * z + j) % 120] for j in range(-3, 4)) for z in range(4)], 1); z = s.argmax(1); return a % 90, w.sum(1), wrap180(a + 90 * z), s.max(1) / np.maximum(s.sum(1), 1e-9)


def run(d, T, P, a, b, cams=("field", "red", "blue"), **k):
    """-> table slot, frame, a90, c90, a360, c360"""
    R = []; lo, hi = (a // STEP) * STEP, b
    for s in SL:
        g = T[(T.slot == s) & T.cam.isin(cams) & (T.frame >= lo) & (T.frame <= hi) & (T.hid < .5) & ~T.edge]
        if len(g) < 5: continue
        f, p = smooth(evidence(P[g.i], g.az.to_numpy(), **k), g.frame.to_numpy(), lo, hi); x = summary(p); R.append(pd.DataFrame(dict(slot=s, frame=f, a90=x[0], c90=x[1], a360=x[2], c360=x[3])))
    return pd.concat(R, ignore_index=True)


def truth_rows(T):
    """for grading: for each slot and frame, the simulated robot its measurement sat on"""
    g = T[(T.slot != "") & (T.ti >= 0)].sort_values("conf").groupby(["slot", "frame"]).tail(1); return g[["slot", "frame", "ti", "t_yaw", "t_speed", "px", "fill", "near_m"]]


if __name__ == "__main__":
    tag = sys.argv[1]; pd.set_option("display.width", 220); O = []
    for m in sys.argv[2:]:
        d = load(m, corners=False); T, P, a, b = get(tag, m); T = slots(d, T); t = truth_rows(T); one = T[(T.cam == "field") & (T.slot != "") & (T.ti >= 0) & (T.frame >= a)]
        r = dict(m=m, one10=(one.err.abs() <= 10).mean(), one360=(one.ef.abs() < 45).mean(), one15=(one.err.abs() <= 15).mean())
        for nm, cams, kw in (("field", ("field",), {}), ("all", ("field", "red", "blue"), {}), ("all_nofront", ("field", "red", "blue"), dict(quarter=False))):
            q = run(d, T, P, a, b, cams, **kw).merge(t, on=["slot", "frame"]); e, f = np.abs(wrap90(q.a90 - q.t_yaw)), np.abs(wrap180(q.a360 - q.t_yaw)); r.update({f"{nm}_med": np.median(e), f"{nm}_10": (e <= 10).mean(), f"{nm}_15": (e <= 15).mean(), f"{nm}_360": (f < 45).mean()})
        O.append(r)
    print(pd.DataFrame(O).set_index("m").round(3).T.to_string())
