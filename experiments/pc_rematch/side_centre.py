"""side_centre.py <event> <left box> <right box> <lowest row> <highest row> <match,match,...>: on the PC, no card: the centre row of an event's side views. Tags alone hold it badly in one match (a camera that looks a little further down looks the
same), so the known lens (side_views.py: focal length, curve, centre column held as there) is fitted with the centre row fixed at every candidate, and the error is summed over the matches. Prints per side the rms for each row and per match the best row."""
import sys, cv2, numpy as np
from pathlib import Path
cv2.setNumThreads(1)      # PYTHONPATH=<code>/src
from scipy.optimize import least_squares
from frc_vision_scout import side_views as SV, field_geometry as G
from frc_vision_scout.view_tags import object_points
B = Path.home() / "nas/Backup/FRC Match Tracker Data/videos_r2_2026"; e, l, r, lo, hi, ms = sys.argv[1:7]; C = list(range(int(lo), int(hi) + 1, 20))
def cost(q, ox, oy, cx, cy):
    X = np.concatenate([object_points(t) for t in q]); U = np.concatenate(list(q.values())) + [ox, oy]; pr = np.array([SV.FOCAL, cx, cy, SV.K1, SV.K2]); sg = np.array([SV.SIGMA_F, SV.SIGMA_C, 1, SV.SIGMA_K, SV.SIGMA_K]); K = np.array([[pr[0], 0, cx], [0, pr[0], cy], [0, 0, 1.]])
    un = cv2.undistortPoints(U.reshape(-1, 1, 2), K, np.array([SV.K1, SV.K2, 0, 0, 0.]), P=K).reshape(-1, 2); best = None; _, rs, ts, _ = cv2.solvePnPGeneric(X, un, K, None, flags=cv2.SOLVEPNP_SQPNP)
    for a, t in zip(rs, ts):
        s = least_squares(lambda p: np.r_[(SV._project(p, X) - U).ravel(), (p[:5] - pr) / sg], np.r_[pr, a.ravel(), t.ravel()], x_scale=np.r_[50, 50, 50, .1, .1, .2, .2, .2, 1, 1, 1], max_nfev=100)
        if best is None or s.cost < best.cost: best = s
    return 2 * best.cost, len(U)
S = {"left": [], "right": []}
for m in ms.split(","):
    p = next(next(B.glob(f"2026{e} *")).glob(f"2026{e}_{m}.*")); v = cv2.VideoCapture(str(p), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1]); fr = []
    for s in np.linspace(20, 150, 14): v.set(0, s * 1000); ok, f = v.read(); fr.append(cv2.resize(f, (1920, 1080))) if ok else None
    for side, box in (("left", l), ("right", r)):
        x0, y0, x1, y1 = map(int, box.split(",")); T = {}
        for f in fr:
            for t, q in SV.read_tags(f[y0:y1, x0:x1]).items(): T.setdefault(t, []).append(q)
        q = {t: np.median(z, 0) for t, z in T.items() if t in G.TAGS and len(z) >= 3 and np.median(np.linalg.norm(np.array(z) - np.median(z, 0), axis=2)) < 1.2}
        if len(q) < 4: continue
        k = [cost(q, x0, y0, 480 if x0 < 400 else 1440, c) for c in C]; S[side].append((m, len(q), [a[0] for a in k], k[0][1])); a = np.array([z[0] for z in k]); print(e, m, side, len(q), "tags, best row", C[int(a.argmin())], "rms %.2f" % np.sqrt(a.min() / k[0][1]), flush=True)
for side, z in S.items():
    if z: a = np.sum([x[2] for x in z], 0); n = sum(x[3] for x in z); print("==", e, side, len(z), "matches:", " ".join(f"{c}:{np.sqrt(v / n):.2f}" for c, v in zip(C, a)), flush=True)
