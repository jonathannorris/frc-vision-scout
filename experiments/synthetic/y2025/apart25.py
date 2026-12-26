"""Keep robot paths out of the stations, the walls, the reefs and each other, moving them as little as possible.

Tracks read through a camera are off by up to half a metre in the field's far corners, enough to put a robot inside a coral
station. apart() pushes the outlines out along the shortest way, smooths the pushes over time and repeats.
"""
import numpy as np
from scipy.ndimage import gaussian_filter1d

L, W, HALF = 17.548, 8.052, .44
STATION = np.array([.851, .655]), np.array([np.cos(np.radians(54)), np.sin(np.radians(54))])       # the tag on one station and the way it looks
REEF = [np.array([4.489, 4.026]), np.array([13.059, 4.026])]
APOTHEM = .8316


def square(p, s=HALF):
    c, q = np.cos(np.radians(p[2])), np.sin(np.radians(p[2]))
    return np.array([[1, 1], [1, -1], [-1, -1], [-1, 1]]) * s @ np.array([[c, q], [-q, c]]) + p[:2]


def hexagon(c):
    a = np.arange(6) * np.pi / 3 + np.pi / 6
    return c + APOTHEM / np.cos(np.pi / 6) * np.c_[np.cos(a), np.sin(a)]


def planes():
    p, n = STATION
    out = [(np.array([x if n0 > 0 else L - x, y]), np.array([n0, n1])) for x, y, n0, n1 in
           ((p[0], p[1], n[0], n[1]), (p[0], W - p[1], n[0], -n[1]), (p[0], p[1], -n[0], n[1]), (p[0], W - p[1], -n[0], -n[1]))]
    return out + [(np.zeros(2), np.array([1., 0])), (np.array([L, W]), np.array([-1., 0])), (np.zeros(2), np.array([0, 1.])), (np.array([L, W]), np.array([0, -1.]))]


def push(A, B):
    """The shortest move that takes outline A off outline B, or None."""
    best = None
    for P in (A, B):
        e = np.roll(P, -1, 0) - P
        for n in np.c_[e[:, 1], -e[:, 0]] / np.linalg.norm(e, axis=1)[:, None]:
            a, b = A @ n, B @ n
            d = min(a.max() - b.min(), b.max() - a.min())
            if d <= 0:
                return None
            if best is None or d < best[0]:
                best = d, n if A.mean(0) @ n > B.mean(0) @ n else -n
    return best[0] * best[1]


def apart(paths, gap=.01, sigma=5., rounds=60, firm=None):
    """paths: team -> [[x, y, yaw in degrees], ...], one row a frame. firm: team -> how hard it is to move (1), one number or one a frame."""
    X = {t: np.array(p, float) for t, p in paths.items()}
    T, wall, hexes = list(X), planes(), [hexagon(c) for c in REEF]
    n = len(X[T[0]])
    firm = {t: np.broadcast_to(np.asarray((firm or {}).get(t, 1.), float), n) for t in X}
    for k in range(rounds):
        D = {t: np.zeros((n, 2)) for t in T}
        for f in range(n):
            S = {t: square(X[t][f], HALF + gap / 2) for t in T}
            for t in T:
                for p, v in wall:
                    d = ((S[t] - p) @ v).min()
                    if d < 0:
                        D[t][f] -= v * d
                for h in hexes:
                    m = push(S[t], h)
                    if m is not None:
                        D[t][f] += m
            for i, a in enumerate(T):
                for b in T[i + 1:]:
                    if abs(X[a][f, :2] - X[b][f, :2]).max() < 1.3:
                        m = push(S[a], S[b])
                        if m is not None:
                            u = firm[b][f] / (firm[a][f] + firm[b][f])
                            D[a][f] += m * u
                            D[b][f] -= m * (1 - u)
        worst = max(np.linalg.norm(d, axis=1).max() for d in D.values())
        if worst < .004:
            break
        for t in T:
            if k < rounds - 4:                                       # spread each push over the frames round it, then settle
                s = gaussian_filter1d(D[t], sigma, axis=0, mode="nearest")
                g = np.linalg.norm(D[t], axis=1).max() / max(np.linalg.norm(s, axis=1).max(), 1e-9)
                D[t] = s * min(g, 2.)
            X[t][:, :2] += D[t]
    return X, worst

def locked_apart(paths, locked, gap=.006, rounds=110):
    """apart() with fixed scoring frames. Project all pictures at once.
    Rectangles and regular hexagons are centrally symmetric, so on each
    separating axis only the distance and two half widths are needed."""
    xy = {t: p[:, :2].copy() for t, p in paths.items()}
    axes, teams = {}, list(paths)
    for t, p in paths.items():
        a = np.radians(p[:, 2])
        axes[t] = np.stack([np.c_[np.cos(a), np.sin(a)], np.c_[-np.sin(a), np.cos(a)]], 1)
    hexes = np.arange(3)*np.pi/3
    sides = np.c_[np.cos(hexes), np.sin(hexes)]
    verts = hexagon(np.zeros(2))
    wall = planes()
    half = HALF+gap/2

    def width(pair, n):
        return half*abs(n @ pair.transpose(0, 2, 1)).sum(2)

    def delta(d, a, b=None):
        n = np.concatenate([a, b if b is not None else np.broadcast_to(sides, (len(d), 3, 2))], 1)
        h = (n*d[:, None]).sum(2)
        overlap = width(a, n) + (width(b, n) if b is not None else (n @ verts.T).max(2)) - abs(h)
        i = np.arange(len(d))
        k = np.argmin(overlap, 1)
        return n[i, k]*(np.maximum(0, overlap[i, k])*np.where(h[i, k] >= 0, 1, -1))[:, None]

    for k in range(rounds+1):
        shifts = {t: np.zeros_like(x) for t, x in xy.items()}
        for i, t in enumerate(teams):
            x = xy[t]
            for p, v in wall:
                depth = half*abs(axes[t] @ v).sum(1)-(x-p) @ v
                shifts[t] += np.maximum(0, depth)[:, None]*v
            for p in REEF:
                use = np.max(abs(x-p), 1) < 1.7
                shifts[t][use] += delta(x[use]-p, axes[t][use])
            for s in teams[:i]:
                d = x-xy[s]
                use = np.max(abs(d), 1) < 1.35
                if not use.any():
                    continue
                m = delta(d[use], axes[t][use], axes[s][use])
                a = np.where(locked[t][use], 0., np.where(locked[s][use], 1., .5))
                shifts[t][use] += m*a[:, None]
                shifts[s][use] -= m*(1-a[:, None])
        worst = max(np.linalg.norm(d, axis=1).max() for d in shifts.values())
        # A stationary scorer may have to yield immediately after
        # release. Spread the resulting push along the exit path.
        if k < rounds-10:
            for t, x in xy.items():
                step = np.diff(x, axis=0)
                excess = np.linalg.norm(step, axis=1)-.187
                idx = np.flatnonzero(excess > .0001)
                if not len(idx):
                    continue
                worst = max(worst, excess.max())
                move = step[idx]*(excess[idx]/(.187+excess[idx]))[:, None]
                shifts[t][idx] += move*(.35+.35*locked[t][idx+1])[:, None]
                shifts[t][idx+1] -= move*(.35+.35*locked[t][idx])[:, None]
        if worst < .0002 or k == rounds:
            return xy, worst
        for t, d in shifts.items():
            if k < 12:
                d = gaussian_filter1d(d, 3, axis=0)
            xy[t][~locked[t]] += d[~locked[t]]
