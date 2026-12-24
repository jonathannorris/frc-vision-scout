"""carry.py <out root> <event> <base match> [match...]: the base match's hand-read points (landmark_picks.json) carried to every other match of the same camera
position. Each point's patch is searched in the match's reference_field.png round a common shift; a point is kept when it matches well (>= .75) and moved like
the others (within 3 px of the median). Writes landmark_picks.json (never over an existing one); prints what was kept."""
import json, sys
from pathlib import Path
import cv2, numpy as np
O, ev, b = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
P = json.loads((O / b / "landmark_picks.json").read_text())["points"]; A = cv2.imread(str(O / b / "reference_field.png"), 0).astype(np.float32)
def sub(a, m, e): d = a + e - 2 * m; return 0.0 if d == 0 else .5 * (a - e) / d
def find(B, u, v, h, r, sx=0, sy=0):
    x, y = round(u), round(v); hx0, hy0, hx1, hy1 = min(h, x), min(h, y), min(h, 1919 - x), min(h, 539 - y); t = A[y - hy0:y + hy1 + 1, x - hx0:x + hx1 + 1]
    X, Y = x + round(sx), y + round(sy); xa, ya = max(0, X - hx0 - r), max(0, Y - hy0 - r); w = B[ya:Y + hy1 + r + 1, xa:X + hx1 + r + 1]
    if w.shape[0] < t.shape[0] + 2 or w.shape[1] < t.shape[1] + 2: return 0, 0, 0
    c = cv2.matchTemplate(w, t, cv2.TM_CCOEFF_NORMED); _, s, _, (i, j) = cv2.minMaxLoc(c)
    dx = sub(c[j, i - 1], c[j, i], c[j, i + 1]) if 0 < i < c.shape[1] - 1 else 0; dy = sub(c[j - 1, i], c[j, i], c[j + 1, i]) if 0 < j < c.shape[0] - 1 else 0
    return xa + i + hx0 - x + float(dx), ya + j + hy0 - y + float(dy), float(s)
def pic(m):                                     # the reference picture, or before any fit the match-time median the reuse measurement keeps
    g, z = O / m / "reference_field.png", O.parent / "work" / m / "batch/reuse_measure.npz"
    return cv2.imread(str(g)) if g.exists() else np.load(z, allow_pickle=True)["early_median"] if z.exists() else None
ms = sys.argv[4:] or sorted(p.name for p in O.glob(f"{ev}_*") if p.is_dir())
for m in ms:
    f = O / m / "landmark_picks.json"
    if m == b or f.exists() or (B := pic(m)) is None: continue
    B = cv2.cvtColor(B, cv2.COLOR_BGR2GRAY).astype(np.float32); big = [find(B, 925, 300, 260, 60)] + [find(B, *p[1:3], 45, 60) for p in P]; big = [z for z in big if z[2] > .6]
    if len(big) < 3: print("NONE", m, len(big)); continue
    sx, sy = np.median([z[0] for z in big]), np.median([z[1] for z in big]); R = [find(B, *p[1:3], 12, 8, sx, sy) for p in P]; ok = [z[2] >= .75 for z in R]
    if sum(ok) >= 3: mx, my = (np.median([z[i] for z, o in zip(R, ok) if o]) for i in (0, 1)); ok = [o and np.hypot(z[0] - mx, z[1] - my) < 4 for z, o in zip(R, ok)]
    out = [[p[0], round(p[1] + z[0], 1), round(p[2] + z[1], 1), p[3], f"carried from {b}, match {z[2]:.2f}"] for p, z, o in zip(P, R, ok) if o]; L = {q[0][3:-2] for q in out}
    print(m, f"shift {sx:.1f},{sy:.1f} kept {len(out)} of {len(P)}, missing", [p[0][:-2] for p, o in zip(P, ok) if not o], "" if len(out) >= 8 else "<<<")
    f.write_text(json.dumps({"_doc": f"Tag centres read by a Claude agent on {b} (experiment 91), carried to this match by matching the picture round each point (carry.py). Not confirmed by the owner.", "points": out}, indent=1))
