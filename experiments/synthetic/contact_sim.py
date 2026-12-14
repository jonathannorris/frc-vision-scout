"""Keep robots out of each other and out of the field's solid structures.

The real tracks are measurements: they jitter, they place a raised robot too far from the camera, and two tracks can
overlap. Drawn as they are, bumpers pass through hubs and through each other. Here each robot chases its track
position within a top speed and a top acceleration, and after every step anything overlapping is pushed apart along
the shortest way out:
a robot against a robot (each moves half), a robot against a structure or the field's edge (only the robot moves).
So a robot whose track runs into a hub presses against the hub and slides along it, and two robots whose tracks
cross shove past each other bumper to bumper.

Robots are their square bumper outline turned to their heading; structures are rectangles on the floor plan (what
stands in the height band of the bumpers). Headings are not changed, nothing bounces and nothing is slowed by a hit
other than by being held back. The result replaces the track for everything that follows (ride, fuel, truth).
"""
from __future__ import annotations

import math

import numpy as np

import field_model as FM

VMAX = 4.5          # m/s, the fastest a robot may move (about 15 ft/s); the real match's 95th percentile is 8 to 10 ft/s
AMAX = 7.0          # m/s2, the hardest it may speed up, slow down or turn its motion
GAP = 0.004         # m, left between surfaces after pushing apart
ITER = 8


def structures():
    """Rectangles (cx, cy, half x, half y, name) of what a bumper can run into, both alliances."""
    G = FM.G
    out = []
    for al in ("blue", "red"):
        P = FM.place(al)

        def add(name, cx, cy, sx, sy):
            x, y, _ = P([cx, cy, 0.0])
            out.append((x, y, sx / 2, sy / 2, f"{al}_{name}"))
        add("hub", FM.HX, FM.CY, FM.HUB, FM.HUB)
        for side, s in (("near", 1), ("far", -1)):
            rail = FM.CY + s * FM.W / 2
            inner = rail - s * FM.TRENCH_OPEN_W
            add(f"trench_base_{side}", FM.HX, inner - s * FM.TRENCH_BASE_W / 2, FM.TRENCH_D, FM.TRENCH_BASE_W)
        yb = FM.W - G.TOWER_RED_Y
        off = G.TOWER_UPRIGHT_GAP / 2 + G.TOWER_UPRIGHT_T / 2
        for side, s in (("near", 1), ("far", -1)):
            add(f"tower_upright_{side}", G.TOWER_UPRIGHT_X, yb + s * off, G.TOWER_UPRIGHT_DEPTH, G.TOWER_UPRIGHT_T)
    return out


def trench_openings():
    """Rectangles (x0, y0, x1, y1) of the four trench openings, where only a low robot fits under the arm."""
    out = []
    for xc in (FM.HX, FM.L - FM.HX):
        for y0, y1 in ((0.0, FM.TRENCH_OPEN_W), (FM.W - FM.TRENCH_OPEN_W, FM.W)):
            out.append((xc - FM.TRENCH_D / 2, y0, xc + FM.TRENCH_D / 2, y1))
    return out


def _push(c1, h1, a1, c2, h2x, h2y, a2):
    """Shortest move of box 1 (centre, half side, heading) out of box 2, or None when they do not overlap."""
    best, vec = 1e9, None
    dx, dy = c1[0] - c2[0], c1[1] - c2[1]
    c1c, c1s, c2c, c2s = math.cos(a1), math.sin(a1), math.cos(a2), math.sin(a2)
    for ax, ay in ((c1c, c1s), (-c1s, c1c), (c2c, c2s), (-c2s, c2c)):
        r1 = h1 * (abs(ax * c1c + ay * c1s) + abs(-ax * c1s + ay * c1c))
        r2 = h2x * abs(ax * c2c + ay * c2s) + h2y * abs(-ax * c2s + ay * c2c)
        d = dx * ax + dy * ay
        ov = r1 + r2 - abs(d)
        if ov <= 0:
            return None
        if ov < best:
            sgn = 1.0 if d >= 0 else -1.0
            best, vec = ov, (sgn * ax * (ov + GAP), sgn * ay * (ov + GAP))
    return vec


def _settle(P, yaw, half, boxes, field):
    """Push everything apart in place. Returns how many pushes were needed."""
    slots = list(P)
    Lf, Wf = field
    n = 0
    for _ in range(ITER):
        moved = False
        for s in slots:
            c, a, h = P[s], yaw[s], half[s]
            for bx, by, hx, hy, _ in boxes:
                v = _push(c, h, a, (bx, by), hx, hy, 0.0)
                if v:
                    c[0] += v[0]
                    c[1] += v[1]
                    moved = True
                    n += 1
            e = h * (abs(math.cos(a)) + abs(math.sin(a)))            # reach of the turned square along x and y
            cx, cy = min(max(c[0], e), Lf - e), min(max(c[1], e), Wf - e)
            if cx != c[0] or cy != c[1]:
                c[0], c[1] = cx, cy
                moved = True
                n += 1
        for i, s in enumerate(slots):
            for t in slots[i + 1:]:
                v = _push(P[s], half[s], yaw[s], P[t], half[t], half[t], yaw[t])
                if v:
                    P[s][0] += v[0] / 2
                    P[s][1] += v[1] / 2
                    P[t][0] -= v[0] / 2
                    P[t][1] -= v[1] / 2
                    moved = True
                    n += 1
        if not moved:
            break
    return n


def overlaps(P, yaw, half, boxes, field, tol=0.002):
    """Names of the overlaps deeper than tol in one frame: for checking, before and after."""
    slots = list(P)
    Lf, Wf = field
    out = []
    for i, s in enumerate(slots):
        c, a, h = P[s], yaw[s], half[s] - tol
        for bx, by, hx, hy, name in boxes:
            if _push(c, h, a, (bx, by), hx, hy, 0.0):
                out.append((s, name))
        e = h * (abs(math.cos(a)) + abs(math.sin(a)))
        if c[0] < e or c[0] > Lf - e or c[1] < e or c[1] > Wf - e:
            out.append((s, "field_edge"))
        for t in slots[i + 1:]:
            if _push(c, h, a, P[t], half[t] - tol, half[t] - tol, yaw[t]):
                out.append((s, t))
    return out


def resolve(tracks, outer, fps, i1=None):
    """tracks: {slot: (x, y, yaw, ...)} arrays per track frame. outer: {slot: bumper outline side, m}.
    Returns {slot: (x, y)} with contact applied on frames 0..i1 (later frames keep the track), and a report."""
    slots = list(tracks)
    n = min(len(tracks[s][0]) for s in slots)
    i1 = n - 1 if i1 is None else min(i1, n - 1)
    boxes = structures()
    field = (FM.L, FM.W)
    half = {s: outer[s] / 2 for s in slots}
    X = {s: np.array(tracks[s][0], float).copy() for s in slots}
    Y = {s: np.array(tracks[s][1], float).copy() for s in slots}
    V = {s: [0.0, 0.0] for s in slots}
    dv_max = AMAX / fps
    before, after, pushes = {}, {}, 0
    P = {s: [float(X[s][0]), float(Y[s][0])] for s in slots}
    for i in range(i1 + 1):
        yaw = {s: float(tracks[s][2][i]) for s in slots}
        raw = {s: [float(tracks[s][0][i]), float(tracks[s][1][i])] for s in slots}
        for k in overlaps(raw, yaw, half, boxes, field):
            before[k] = before.get(k, 0) + 1
        for s in slots:
            if i == 0:
                P[s] = list(raw[s])
                continue
            # Drive like a robot, not like the track. The exported tracks jump where the tracker swapped or lost a
            # robot, and a robot drawn at 20 ft/s or more to catch up is not a robot (the fifth match's blind test).
            # Wanted velocity: the track's own (a jump's spike cut to the top speed) plus a pull toward the track that
            # can still stop in time; then no more change of velocity in one frame than the acceleration allows.
            ux, uy = (raw[s][0] - float(tracks[s][0][i - 1])) * fps, (raw[s][1] - float(tracks[s][1][i - 1])) * fps
            u = math.hypot(ux, uy)
            if u > VMAX:
                ux, uy = ux * VMAX / u, uy * VMAX / u
            dx, dy = float(tracks[s][0][i - 1]) - P[s][0], float(tracks[s][1][i - 1]) - P[s][1]   # how far behind it was
            d = math.hypot(dx, dy)
            if d > 1e-9:
                pull = min(d * fps, math.sqrt(2 * 0.8 * AMAX * d))
                ux, uy = ux + dx / d * pull, uy + dy / d * pull
            u = math.hypot(ux, uy)
            if u > VMAX:
                ux, uy = ux * VMAX / u, uy * VMAX / u
            ax, ay = ux - V[s][0], uy - V[s][1]
            a_ = math.hypot(ax, ay)
            if a_ > dv_max:
                ax, ay = ax * dv_max / a_, ay * dv_max / a_
            V[s][0] += ax
            V[s][1] += ay
            P[s][0] += V[s][0] / fps
            P[s][1] += V[s][1] / fps
        pushes += _settle(P, yaw, half, boxes, field)
        if i:                                     # what a robot was pushed or held back by is part of its motion
            for s in slots:
                vx, vy = (P[s][0] - X[s][i - 1]) * fps, (P[s][1] - Y[s][i - 1]) * fps
                v = math.hypot(vx, vy)
                V[s] = [vx, vy] if v <= VMAX else [vx * VMAX / v, vy * VMAX / v]
        for k in overlaps(P, yaw, half, boxes, field):
            after[k] = after.get(k, 0) + 1
        for s in slots:
            X[s][i], Y[s][i] = P[s]
    moved = {s: float(np.hypot(X[s][:i1 + 1] - np.asarray(tracks[s][0])[:i1 + 1],
                               Y[s][:i1 + 1] - np.asarray(tracks[s][1])[:i1 + 1]).max()) for s in slots}
    top = {s: float((np.hypot(np.diff(X[s][:i1 + 1]), np.diff(Y[s][:i1 + 1])) * fps).max()) for s in slots}
    report = dict(frames=i1 + 1, pushes=pushes, top_speed_mps=top, limits=dict(vmax_mps=VMAX, amax_mps2=AMAX), overlap_frames_before={f"{a}/{b}": c for (a, b), c in sorted(before.items())},
                  overlap_frames_after={f"{a}/{b}": c for (a, b), c in sorted(after.items())}, max_moved_m=moved)
    return {s: (X[s], Y[s]) for s in slots}, report
