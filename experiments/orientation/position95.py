"""position95.py <tag> <match>...: does knowing the angle put the robot's centre better on the floor? Bumper point against the true centre, along and across the line of sight, before and after a correction
that depends on the angle. The correction is fitted on the other matches of the list (leave one match out)."""
import sys; from pairs95 import *
A = []
for m in sys.argv[2:]: A.append(get(sys.argv[1], m)[0])
T = pd.concat(A, ignore_index=True); T = T[(T.ti >= 0) & (T.iou > .5) & (T.q >= .7) & ~T.edge & (T.hid < .2)]; u = np.radians(T.az); ex, ey = T.t_x - T.x, T.t_y - T.y; T["al_"] = ex * np.cos(u) + ey * np.sin(u); T["ac"] = -ex * np.sin(u) + ey * np.cos(u); r = np.radians(T.rel)
B = np.c_[np.ones(len(T)), T.rng / 20, np.cos(4 * r), np.sin(4 * r), np.cos(8 * r), np.sin(8 * r)]
for c in ("field", "view"):
    g = ((T.cam == "field") == (c == "field")).to_numpy(); X, Y, M = B[g], T.loc[g, ["al_", "ac"]].to_numpy(), T.m[g].to_numpy(); out = {}
    for nm, k in (("constant + range", [0, 1]), ("with angle", list(range(6)))):
        e = np.zeros_like(Y)
        for m in set(M):
            tr = M != m
            for j in range(2): e[~tr, j] = Y[~tr, j] - X[~tr][:, k] @ np.linalg.lstsq(X[tr][:, k], Y[tr, j], rcond=None)[0]
        out[nm] = e
    raw = np.hypot(*Y.T); print(c, "n", len(Y), "| raw median", round(np.median(raw) * M_FT, 2), "ft p90", round(np.percentile(raw, 90) * M_FT, 2), *[f"| {nm}: median {np.median(np.hypot(*e.T)) * M_FT:.2f} p90 {np.percentile(np.hypot(*e.T), 90) * M_FT:.2f} (along {np.median(np.abs(e[:, 0])) * M_FT:.2f}, across {np.median(np.abs(e[:, 1])) * M_FT:.2f})" for nm, e in out.items()])
