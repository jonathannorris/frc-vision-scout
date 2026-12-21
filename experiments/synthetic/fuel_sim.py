"""A simple floor-fuel simulation: robots driving along their tracks push, scatter and collect the balls.

Flat-floor, top-down physics made for looks and for exact truth, not for accuracy: balls are discs that roll with a
constant slowing-down, bounce off each other, the guardrails, the alliance walls and the hubs, and are shoved out of
the way by a robot's bumper outline. A ball met by the leading side of a moving robot is collected with a set chance
(it leaves the floor for good). Trenches, towers and depots do not stop a ball (but see the last paragraph), and fuel that robots launch
does not come back to the floor.

The bumps (surface=, the default in build_job.py since 19 Dec 2026): a ball stands on field_model's bump surface, the
shape drawn (FM.ball_rest_height gives its centre's height, on the faces, the ridge and against the lip's edge at the
foot). On a slope it rolls as a ball does, (5/7) g sin(a) along the slope, so it cannot rest on the 15 degree faces
(the push is 1.75 m/s^2 against 0.7 for the carpet's rolling resistance): it runs down to the foot unless other balls
hold it; going up it slows and a slow ball rolls back. Climbing the 0.61 in lip costs 15% of its speed (a rolling
ball meeting a step of 0.21 of its radius). The bump's plastic is taken to roll more freely than carpet (0.35 m/s^2).
Balls still meet each other as discs on the floor plan, so a ball beside one on a slope is kept a little further
away than it need be, never closer. Without surface= every ball stays on the flat floor as before, number for number.

The rest of the field (surface=field_model.FieldSurface and boxes=hubs + field_model.ball_walls(), build_job's
--fuel-floor field, the default since the second change of 19 Dec 2026): the depots' 1 in tubes and the tower bases' 0.2 in plates are low
parts a ball rolls onto or rests against, the same way as the bumps' lip (meeting an edge h high keeps 1 - (5/7) h / r
of the speed: a ball needs about 2.6 ft/s to get over a depot tube); a flat raised top holds a ball still as the
carpet does. The trench bases, the tower uprights and the alliance wall's faces stop a ball like the hubs do.
"""
from __future__ import annotations

import numpy as np

try:
    from scipy.spatial import cKDTree
    from scipy.spatial.distance import cdist
except Exception:  # noqa: BLE001
    cKDTree = None

DECEL = 0.7          # m/s^2, rolling resistance of a foam ball on carpet (estimate tuned by eye against Waterloo)
REST_BALL = 0.7      # ball-ball bounce
REST_WALL = 0.35
SUB = 3              # physics steps per video frame
G_ACC = 9.81
DECEL_BUMP = 0.35    # m/s^2 on the bump's plastic (estimate: harder and smoother than carpet)
LIP_KEEP = 0.85      # share of a rolling ball's speed kept on meeting the lip: 1 - (5/7) h / r for h = 0.61 in
MICRO = 4            # finer steps for balls on or by a bump within each physics step


def _pairs(P, alive, d):
    """Index pairs of alive balls closer than d (SciPy's tree when it is there, a grid hash otherwise)."""
    idx = np.flatnonzero(alive)
    if len(idx) < 2:
        return np.zeros((0, 2), int)
    if cKDTree is not None:
        pr = cKDTree(P[idx]).query_pairs(d, output_type="ndarray")
        return idx[pr] if len(pr) else np.zeros((0, 2), int)
    cell = np.floor(P[idx] / d).astype(np.int64)
    key = cell[:, 0] * 100003 + cell[:, 1]
    order = np.argsort(key, kind="stable")
    skey = key[order]
    out = []
    for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1), (1, -1)):
        nk = (cell[:, 0] + dx) * 100003 + (cell[:, 1] + dy)
        lo, hi = np.searchsorted(skey, nk, "left"), np.searchsorted(skey, nk, "right")
        for a in np.flatnonzero(hi > lo):
            for b in order[lo[a]:hi[a]]:
                if (dx, dy) != (0, 0) or b > a:
                    out.append((idx[a], idx[b]))
    if not out:
        return np.zeros((0, 2), int)
    pr = np.array(out)
    dist = np.linalg.norm(P[pr[:, 0]] - P[pr[:, 1]], axis=1)
    return pr[dist < d]


def _roll(P, V, alive, dt, surface, *, active_only=False):
    """One physics step of rolling, with the bumps: balls away from them as on the flat floor; balls on or by a bump
    in MICRO finer steps, pushed down the slope of the surface their centre rides on and slowed by rolling."""
    nb = alive & surface.near(P[:, 0], P[:, 1])
    far = np.flatnonzero(alive & ~nb if active_only else ~nb)
    sp = np.hypot(*V[far].T)
    new = np.maximum(sp - DECEL * dt, 0.0)
    V[far] *= np.where(sp > 0, new / np.maximum(sp, 1e-9), 0.0)[:, None]
    P[far] += V[far] * dt
    j = np.flatnonzero(nb)
    if not len(j):
        return
    h = dt / MICRO
    r = surface.r
    steps = getattr(surface, "steps", False)    # FieldSurface: low parts too, and the speed kept depends on the edge
    for _ in range(MICRO):
        z0, gx, gy = surface.height_grad(P[j, 0], P[j, 1])
        top = z0 > r + 1e-4                                         # resting on the bump, not the carpet
        sp = np.hypot(V[j, 0], V[j, 1])
        k = (5.0 / 7.0) * G_ACC / (1.0 + gx * gx + gy * gy)         # rolling ball: (5/7) g sin(a), its level part
        # rolling resistance; on the bump it never holds a ball still on a slope, however slight (the ridge is a
        # balance point a ball rolls off, as none is seen resting there in the real broadcasts)
        push = k * np.hypot(gx, gy)
        if steps:       # a flat raised top (a tube, the tower plate) holds a ball like the carpet: only slopes tip it
            dec = np.where(top, np.where((sp < 0.02) & (push > 1e-3), np.minimum(DECEL_BUMP, 0.5 * push), DECEL_BUMP),
                           DECEL)
        else:
            dec = np.where(top, np.where(sp < 0.02, np.minimum(DECEL_BUMP, 0.5 * push), DECEL_BUMP), DECEL)
        new = np.maximum(sp - dec * h, 0.0)
        V[j] *= np.where(sp > 0, new / np.maximum(sp, 1e-9), 0.0)[:, None]
        V[j, 0] -= k * gx * h
        V[j, 1] -= k * gy * h
        Pn = P[j] + V[j] * h
        z1 = surface.height(Pn[:, 0], Pn[:, 1])
        hit = ~top & (z1 > z0 + 1e-5)                               # from the carpet onto the lip's edge
        if hit.any():
            if steps:
                V[j[hit]] *= surface.keep(Pn[hit, 0], Pn[hit, 1])[:, None]
            else:
                V[j[hit]] *= LIP_KEEP
        P[j] = P[j] + V[j] * h


def simulate(P0, robots, f_start, f_end, fps, ball_r, field, boxes=(), launches=None, seed=0, p_collect=0.45,
             preload=8, capacity=45, spawns=(), log=None, surface=None, *, exchange=None):
    """P0: (N, 2) starting positions. robots: {slot: dict(x, y, yaw arrays indexed from f_start, outer)}.
    field: (length, width). boxes: [(x0, y0, x1, y1)] solid obstacles. launches: {slot: sorted frames}.
    spawns: [(frame, x, y, vx, vy) or None], balls that join the floor at that frame already rolling (launched fuel that
    has come down, from shot_sim.py); they follow the N starting balls in the output, one column each, absent until then.
    log: a list that gets one (frame, slot, ball index) per ball collected.
    exchange: optional frame callback that debits the live hopper for actual
    releases and supplies newly rolling balls as (flight index, x/y/vx/vy).
    A robot that supplies 'intake_width' scoops only at its +X mouth,
    including a half-radius at either edge. It can catch a ball rolling
    into a stationary intake. Other edges still deflect the ball.
    surface: field_model.BallSurface (the bumps); None keeps every ball on the flat floor (the behaviour before 19 Dec
    2026, number for number).
    Returns xy (F, N, 2) and present (F, N) for frames f_start..f_end inclusive, and collected {slot: count}; with
    surface= also z (F, N), the height of each ball's centre."""
    rng = np.random.default_rng(seed)
    if exchange is not None:
        if launches or len(spawns):
            raise ValueError("Live feeds replace precomputed releases and arrivals")
        spawns = [None] * exchange.count
    P = np.array(P0, float).reshape(-1, 2).copy()
    n0 = len(P)
    P = np.vstack([P, np.full((len(spawns), 2), -50.0) + 0.4 * np.arange(len(spawns))[:, None]])   # parked far away, apart
    N = len(P)
    V = np.zeros((N, 2))
    alive = np.ones(N, bool)
    alive[n0:] = False
    spawn_at = {}
    for i, sp_ in enumerate(spawns):
        if sp_ is not None:
            spawn_at.setdefault(int(sp_[0]), []).append((n0 + i, sp_[1:]))
    F = f_end - f_start + 1
    xy = np.zeros((F, N, 2), np.float32)
    present = np.zeros((F, N), bool)
    zf = np.zeros((F, N), np.float32) if surface is not None else None
    Lf, Wf = field
    D = 2 * ball_r
    dt = 1.0 / fps / SUB
    hopper = {s: preload for s in robots}
    limits = capacity if isinstance(capacity, dict) else {s: capacity for s in robots}
    collected = {s: 0 for s in robots}
    launches = {s: list(v) for s, v in (launches or {}).items()}
    for fi in range(F):
        if exchange is not None:
            for i, (x_, y_, vx_, vy_) in exchange.step(f_start + fi, hopper):
                P[n0+i], V[n0+i], alive[n0+i] = (x_, y_), (vx_, vy_), True
        for j, (x_, y_, vx_, vy_) in spawn_at.get(f_start + fi, ()):
            P[j], V[j], alive[j] = (x_, y_), (vx_, vy_), True
        xy[fi], present[fi] = P, alive
        if zf is not None:
            zf[fi] = surface.height(P[:, 0], P[:, 1])
        if fi == F - 1:
            break
        for s in robots:                                    # launched fuel leaves the hopper
            while launches.get(s) and launches[s][0] <= f_start + fi:
                launches[s].pop(0)
                hopper[s] = max(0, hopper[s] - 1)
        for k in range(SUB):
            a = (k + 1) / SUB
            for s, r in robots.items():
                i0, i1 = min(fi, len(r["x"]) - 1), min(fi + 1, len(r["x"]) - 1)
                x = r["x"][i0] + a * (r["x"][i1] - r["x"][i0])
                y = r["y"][i0] + a * (r["y"][i1] - r["y"][i0])
                dyaw = (r["yaw"][i1] - r["yaw"][i0] + np.pi) % (2 * np.pi) - np.pi
                yaw = r["yaw"][i0] + a * dyaw
                vel = np.array([r["x"][i1] - r["x"][i0], r["y"][i1] - r["y"][i0]]) * fps
                c, sn = np.cos(yaw), np.sin(yaw)
                h = r["outer"] / 2 + ball_r
                d = P - [x, y]
                lx, ly = d[:, 0] * c + d[:, 1] * sn, -d[:, 0] * sn + d[:, 1] * c
                inside = (np.abs(lx) < h) & (np.abs(ly) < h)
                powered = not r.get("no_intake") and ("intake_stop" not in r or f_start + fi + 1 < r["intake_stop"])
                if "tray_reach" in r and powered and hopper[s] < limits[s]:
                    # The spinning roller can pick up a ball in front of the
                    # bumper. If it passes over it, only the bumper deflects it.
                    lip = h + min(r["tray_reach"][i0],r["tray_reach"][i1])
                    inside |= ((lx >= h) & (lx < lip) & (np.abs(ly)<.5*(r["intake_width"]+ball_r)))
                hit = np.flatnonzero(alive & inside)
                if not len(hit):
                    continue
                sp = np.hypot(*vel)
                for j in hit:
                    px, py = h - abs(lx[j]), h - abs(ly[j])          # how deep the ball is inside, per side
                    nl = np.array([np.sign(lx[j]) or 1.0, 0.0]) if px < py else np.array([0.0, np.sign(ly[j]) or 1.0])
                    n = np.array([nl[0] * c - nl[1] * sn, nl[0] * sn + nl[1] * c])      # outward, field frame
                    leading = sp > 0.3 and (vel @ n) / sp > 0.5
                    if "intake_width" in r:
                        approach = (vel - V[j]) @ n
                        mouth = nl[0] > 0 and abs(ly[j]) < .5*(r["intake_width"] + ball_r)
                        leading = mouth and (approach > .12 or vel @ n > .18)
                        if exchange is not None and mouth:
                            # The tip sweeps sideways as well as translating.
                            # A powered roller can also draw in a resting ball
                            # touching it, even while the driver stands still.
                            closing = approach - dyaw * fps * ly[j]
                            leading = closing > -.07 or leading
                    if leading and powered and hopper[s] < limits[s] and rng.random() < p_collect:
                        alive[j] = False
                        hopper[s] += 1
                        collected[s] += 1
                        if log is not None:
                            log.append((f_start + fi + 1, s, int(j)))
                        continue
                    if px < 0:     # uncollected ball under a tray
                        continue
                    P[j] += n * (min(px, py) + 1e-3)
                    vn = (V[j] - vel) @ n
                    if vn < 0:                                       # moving into the robot: bounce off it
                        V[j] -= (1 + 0.4) * vn * n
                    V[j] += n * rng.uniform(0.3, 1.2) * min(1.0, sp)
            # ball against ball
            for iteration in range(2):
                pr = _pairs(P, alive, D * 0.985)
                if not len(pr):
                    break
                i, j = pr[:, 0], pr[:, 1]
                dv = P[j] - P[i]
                dist = np.maximum(np.linalg.norm(dv, axis=1), 1e-6)
                n = dv / dist[:, None]
                awake = (np.hypot(*V[i].T) > 0.03) | (np.hypot(*V[j].T) > 0.03) | (dist < D * 0.93)
                if not awake.any():
                    break
                i, j, n, dist = i[awake], j[awake], n[awake], dist[awake]
                push = ((D - dist) / 2)[:, None] * n
                np.add.at(P, i, -push)
                np.add.at(P, j, push)
                vrel = ((V[j] - V[i]) * n).sum(1)
                app = vrel < 0
                imp = ((1 + REST_BALL) / 2 * vrel[app])[:, None] * n[app]
                np.add.at(V, i[app], imp)
                np.add.at(V, j[app], -imp)
                # Only these balls moved or changed speed. If none can touch
                # another live ball, all remaining pairs are still asleep.
                # For a small contact set this check costs less than a new
                # tree. Leave dense piles and collision ordering unchanged.
                if iteration == 0 and cKDTree is not None and len(i) <= 5:
                    touched = np.concatenate((i, j))
                    close = cdist(P[touched], P[alive], "sqeuclidean") <= (D * 0.985) ** 2 + 1e-12
                    if np.count_nonzero(close) == len(touched):  # each sees only itself
                        break
            # roll and slow down
            if surface is None:
                sp = np.hypot(*V.T)
                new = np.maximum(sp - DECEL * dt, 0.0)
                V *= np.where(sp > 0, new / np.maximum(sp, 1e-9), 0.0)[:, None]
                P += V * dt
            else:
                _roll(P, V, alive, dt, surface, active_only=exchange is not None)
            # walls
            for ax, hi in ((0, Lf), (1, Wf)):
                lo_hit, hi_hit = P[:, ax] < ball_r, P[:, ax] > hi - ball_r
                P[lo_hit, ax], P[hi_hit, ax] = ball_r, hi - ball_r
                V[lo_hit | hi_hit, ax] *= -REST_WALL
            for x0, y0, x1, y1 in boxes:
                ins = alive & (P[:, 0] > x0 - ball_r) & (P[:, 0] < x1 + ball_r) & (P[:, 1] > y0 - ball_r) & (P[:, 1] < y1 + ball_r)
                for j in np.flatnonzero(ins):
                    gaps = [P[j, 0] - (x0 - ball_r), (x1 + ball_r) - P[j, 0], P[j, 1] - (y0 - ball_r), (y1 + ball_r) - P[j, 1]]
                    g = int(np.argmin(gaps))
                    ax = g // 2
                    P[j, ax] = (x0 - ball_r, x1 + ball_r, y0 - ball_r, y1 + ball_r)[g]
                    V[j, ax] *= -REST_WALL
    if zf is not None:
        return xy, present, collected, zf
    return xy, present, collected
