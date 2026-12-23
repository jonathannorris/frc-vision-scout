"""relabel95.py <npy folder>...: looks files of the training matches with the networks that never saw them -> r4/<match>/headings/looks.npz; how my readings agree with that course, per team; teams still not trusted -> r4/anchors.json"""
import sys; from hl95 import *; from collections import defaultdict
AN = json.load(open("r3/anchors.json")); R = defaultdict(list); n = 0
for d in sys.argv[1:]:
    for p in sorted(Path(d).glob("2026*.npy")):
        m = p.stem
        if "sim" in m or "ontor" in m: continue
        w = Path("cahal/work" if "cahal" in m else "r3/work") / m / "headings/looks.npz"; z = dict(np.load(w)); P = np.load(p); assert len(P) == len(z["p"]), m; z["p"] = P; q = Path("r4") / m / "headings"; q.mkdir(parents=True, exist_ok=True); np.savez(q / "looks.npz", **z); n += 1; an = [a for a in AN["anchors"] if a["m"] == m]
        if an:
            T, _ = match(m, looks=q / "looks.npz")
            for a in an:
                t = T[(T.slot == a["slot"]) & (T.frame == a["frame"]) & (T.cam == 0)]
                if len(t): t = t.iloc[0]; R[a["team"]].append((abs(float(H.wrap180(t.sa + 90 * t.sq - a["head"]))) < 45, t.sf, a["d"] == 0))
A = np.array([x for v in R.values() for x in v], float); s = A[:, 1] >= .95; print(n, "matches; my readings:", len(A), "old course right", round(A[:, 2].mean(), 3), "new", round(A[:, 0].mean(), 3), "; new, certainty >= .95:", round(A[s, 0].mean(), 3), "of", round(s.mean(), 2))
bad = [t for t, v in R.items() if np.mean([x[0] for x in v]) < .6]; print("not trusted before", AN["bad"]); print("not trusted now", {t: [int(x[0]) for x in R[t]] for t in bad}); json.dump(dict(anchors=AN["anchors"], bad=bad), open("r4/anchors.json", "w"))
