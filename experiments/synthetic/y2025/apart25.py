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
