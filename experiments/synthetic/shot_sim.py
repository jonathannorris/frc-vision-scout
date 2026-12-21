"""Launched fuel as real balls: flight with air drag, bounces, the hub's funnel, the trip through the hub and out.

Each launch the real match's export lists becomes a ball with a mass. It is thrown so that, without any mistake in the
aim, it would reach its target in about the time the real one took; a random aiming error is added, and from then on
only physics decides what happens. In three dimensions, 8 steps per video frame:

  flight      gravity and air drag (a 5.91 in foam ball of about 0.47 lb loses a quarter of its speed over 30 ft)
  bounces     off the carpet and the bumps, the guardrails and alliance walls, the outside of a hub, each other
  the funnel  a cone from the hub's hexagonal rim down to its throat: a ball can rattle around in it, drop through,
              or bounce off the rim and out
  the net     the backstop behind and beside the funnel takes nearly all of a ball's speed, so it drops
  in the hub  a ball through the throat falls down the chute onto the sloping ramp, rolls to the neutral-zone side,
              is taken through one of four lanes by the driven roller and leaves over a lip 30 in above the floor,
              then drops to the carpet and bounces
  handed on   once a ball is rolling on the flat floor inside the field it is handed to fuel_sim.py, which rolls it to
              rest among the other floor fuel, where robots can push or collect it
  the bumps   with surface= (build_job.py's default since 19 Dec 2026) a ball meets the bumps as drawn: its centre
              cannot go below field_model.ball_rest_height (the faces, the ridge, the lip's edge, the ends), it
              bounces off the surface's own slope there, and it is handed on on a bump as well as on the carpet
              (fuel_sim then rolls it down). Without it the old surface is used (ride_sim's, made for tyres: the
              faces the same, the lip rounded off, the ball's centre one radius straight above the surface rather
              than along its normal, so up to 0.24 in into a face or the ridge), and a ball is handed on only off
              the bumps

Sizes of the hub's inside are read from FIRST's field CAD (converted file, part boxes), simplified: the funnel is a
round cone, not six flat panels; the ramp is one surface; the roller is a speed the ball is brought up to.
A human player's throw starts outside the field and is let in over the wall without a check against it.
Not modelled: spin, balls hitting robots, the trenches, towers and outposts (solids= adds the trenches and towers), and a ball in flight hitting fuel that
lies on the floor (that starts only when it is handed on).
"""
from __future__ import annotations

import numpy as np

import field_model as FM
import ride_sim as RS

G_ACC = 9.81
MASS = 0.215               # kg (0.474 lb, middle of the manual's 0.448 to 0.5 lb)
CD, RHO = 0.47, 1.2        # a sphere in air
SUB = 8
E_FLOOR, E_HUB, E_FUNNEL, E_WALL, E_BALL, E_IN = 0.5, 0.45, 0.5, 0.4, 0.6, 0.25
ROLL_DECEL = 0.7           # m/s^2 on carpet, as fuel_sim

# The hub in its own frame: u toward the neutral zone, v across, z up, origin on the floor under its centre. [CAD]
H = FM.HUB / 2                                   # 47 in square body
Z_TOP = 1.50                                     # roof panels
THROAT_R, THROAT_Z, RIM_R, RIM_Z = 0.34, 1.434, 0.57, 1.829
CHUTE_U, CHUTE_Z = (-0.36, 0.34), 1.14           # the two internal walls under the throat
RAMP_U = np.array([-0.49, 0.145, 0.47, 0.597])   # large ramp, counter's bottom plate, small ramp to the lip
RAMP_Z = np.array([1.182, 0.933, 0.778, 0.762])
IN_V = 0.53
LID_U, LID_GAP = 0.20, 0.17                      # from here on a roller and plate close the passage from above
ROLLER_U, ROLLER_SPEED = (0.20, 0.50), 1.6       # m/s the driven roller brings a ball up to (an estimate)
LANES = np.array([-0.40, -0.135, 0.135, 0.40])
NET_U, NET_V, NET_Z = 0.855, 0.706, (1.65, 3.03)
NET_POLE = (1.32, 1.99)                          # the slanted pole: z = a + b * u; side nets hang under it
RAIL_H, WALL_H = 0.53, 1.98
STUCK_S = 6.0


def _solve_launch(p0, target, T, k, n_iter=8):
    """Launch velocities that bring each ball from p0 to target in time T with drag (all arrays, one row per ball)."""
    dt = 1.0 / 240
    v0 = (target - p0) / T[:, None]
    v0[:, 2] += 0.5 * G_ACC * T
    steps = np.ceil(T / dt).astype(int)
    for _ in range(n_iter):
        p, v = p0.copy(), v0.copy()
        end = p.copy()
        for i in range(int(steps.max())):
            sp = np.linalg.norm(v, axis=1, keepdims=True)
            v = v + (np.array([0, 0, -G_ACC]) - k * sp * v) * dt
            p = p + v * dt
            done = steps == i + 1
            end[done] = p[done]
        v0 -= (end - target) / T[:, None]
    return v0


def simulate(shots, hubs, field, fps, f_start, f_end, ball_r, seed=0, surface=None, solids=()):
    """shots: [dict(frame, p0 (x, y, z), target (x, y, z), T seconds, aim_sigma)], hubs: [(x, y, +1 or -1)] with the
    sign of field x that points from the hub to the neutral zone. Frames f_start..f_end inclusive.
    solids: field_model.flight_solids(), boxes with a roof (the trench bases, risers and arms, the tower uprights) that
    a ball bounces off; empty before the second change of 19 Dec 2026 (--fuel-floor bumps or flat), as it was.
    Returns pos (F, N, 3; NaN while a ball is not in play), state (F, N; 0 none, 1 flight, 2 in a hub, 3 handed to the
    floor simulation, 4 at rest outside the field) and events, one dict per shot."""
    return next(trajectory(shots, hubs, field, fps, f_start, f_end, ball_r, seed, surface, solids))


def trajectory(shots, hubs, field, fps, f_start, f_end, ball_r, seed=0, surface=None, solids=(), *,
               coupled=False, returns=None):
    """The same integrator can also work in step with the floor.

    With coupled=True, yield (frame, possible launches, floor arrivals)
    before exposing each frame. The caller sends back only the indices
    which the feeders actually supplied. In either mode the last yield
    is the complete (positions, states, events) result.
    """
    rng = np.random.default_rng(seed)
    N, F = len(shots), f_end - f_start + 1
    if returns is not None:
        # The four exits face the neutral zone. The roller takes a slightly
        # different bite as the ball squeezes through next to its neighbours.
        # Use an independent stream so the return never re-rolls a shot.
        if not (0 <= returns['speed_sd'] <= .45 and 0 <= returns['angle_sd_deg'] <= 40 and
                0 <= returns['pitch_sd_deg'] <= 20 and 0 <= returns['splay_deg'] <= 45):
            raise ValueError('Hub return spread out of range')
        variance = np.random.default_rng([seed, 403]).normal(size=(N,3)).clip(-2.5,2.5)
    Lf, Wf = field
    R = ball_r
    k = 0.5 * RHO * CD * np.pi * R * R / MASS
    dt = 1.0 / fps / SUB
    pos = np.full((F, N, 3), np.nan, np.float32)
    state_f = np.zeros((F, N), np.uint8)
    ev = [dict(launch_frame=int(s["frame"])) for s in shots]
    if N == 0:
        if coupled:
            for f in range(f_start, f_end + 1):
                yield f, (), []
            ev.append(dict(stuck_in_hub=0))
        yield pos, state_f, ev
        return
    p0 = np.array([s["p0"] for s in shots], float)
    tgt = np.array([s["target"] for s in shots], float)
    sig = np.array([s.get("aim_sigma", 0.0) for s in shots])
    tgt[:, :2] += rng.normal(0, 1, (N, 2)) * sig[:, None]
    T = np.array([s["T"] for s in shots], float)
    v0 = _solve_launch(p0, tgt, T, k)
    arrivals = []
    launch = np.array([s["frame"] for s in shots])
    P, V = p0.copy(), v0.copy()
    st = np.zeros(N, int)
    hub_of = np.full(N, -1)
    inside = (p0[:, 0] > 0) & (p0[:, 0] < Lf) & (p0[:, 1] > 0) & (p0[:, 1] < Wf)   # a human player throws from outside
    in_since = np.zeros(N)
    HX = np.array([h[0] for h in hubs]); HY = np.array([h[1] for h in hubs]); HS = np.array([h[2] for h in hubs], float)
    seg = np.array([RIM_R - THROAT_R, RIM_Z - THROAT_Z])
    seg_len2 = seg @ seg
    stuck = 0

    def local(i, kk):
        return HS[kk] * (P[i, 0] - HX[kk]), P[i, 1] - HY[kk]

    def bounce(i, n, e, friction=1.0, rest=0.5):
        """Reflect the velocities of balls i off unit normals n; slow contacts lose their normal speed entirely."""
        vn = (V[i] * n).sum(1)
        hit = vn < 0
        if not hit.any():
            return
        j, nn, vv = i[hit], n[hit], vn[hit]
        soft = vv > -rest
        V[j] -= np.where(soft, 1.0, 1 + e)[:, None] * vv[:, None] * nn
        if friction < 1.0:
            hard = ~soft
            vt = V[j[hard]] - (V[j[hard]] * nn[hard]).sum(1)[:, None] * nn[hard]
            V[j[hard]] -= (1 - friction) * vt

    for fi in range(F):
        f = f_start + fi
        new = np.flatnonzero((st == 0) & (launch == f))
        if coupled:
            new = yield f, new, arrivals
            arrivals = []
            for j in new:
                ev[j]["velocity_xyz_mps"] = v0[j].tolist()
        st[new] = 1
        act = st > 0
        pos[fi, act] = P[act]
        state_f[fi] = st
        if fi == F - 1:
            break
        for _ in range(SUB):
            a = np.flatnonzero((st == 1) | (st == 2))
            if not len(a):
                break
            prev = P[a].copy()
            sp = np.linalg.norm(V[a], axis=1, keepdims=True)
            V[a] += (np.array([0, 0, -G_ACC]) - k * sp * V[a]) * dt
            P[a] += V[a] * dt

            # ---- balls outside any hub
            fl = np.flatnonzero(st == 1)
            if len(fl):
                x, y = P[fl, 0], P[fl, 1]
                infield = inside[fl]
                if surface is None:
                    h = np.where(infield, RS.floor_height(x, y), 0.0)
                    pen = h + R - P[fl, 2]
                else:
                    pen = np.where(infield, surface.height(x, y), R) - P[fl, 2]
                c = pen > 0
                if c.any():
                    j = fl[c]
                    if surface is None:
                        e_ = 0.02
                        hx = (RS.floor_height(P[j, 0] + e_, P[j, 1]) - RS.floor_height(P[j, 0] - e_, P[j, 1])) / (2 * e_)
                        n = np.stack([-hx * inside[j], np.zeros(len(j)), np.ones(len(j))], 1)
                    else:
                        gx, gy = surface.grad(P[j, 0], P[j, 1])
                        n = np.stack([-gx * inside[j], -gy * inside[j], np.ones(len(j))], 1)
                    n /= np.linalg.norm(n, axis=1, keepdims=True)
                    P[j, 2] += pen[c]
                    slow = (V[j] * n).sum(1) > -0.5
                    bounce(j, n, E_FLOOR, friction=0.7)             # foam on carpet: a bounce costs a lot of forward speed
                    r = j[slow]                                    # rolling: the carpet slows it
                    s2 = np.linalg.norm(V[r, :2], axis=1)
                    V[r, :2] *= (np.maximum(s2 - ROLL_DECEL * dt, 0) / np.maximum(s2, 1e-9))[:, None]
                # guardrails and alliance walls, for balls still inside and low enough
                for ax, lim, top in ((1, Wf, RAIL_H), (0, Lf, WALL_H)):
                    j = fl[inside[fl] & (P[fl, 2] < top)]
                    lo, hi = j[P[j, ax] < R], j[P[j, ax] > lim - R]
                    P[lo, ax], P[hi, ax] = R, lim - R
                    V[lo, ax] = np.abs(V[lo, ax]) * E_WALL
                    V[hi, ax] = -np.abs(V[hi, ax]) * E_WALL
                # the field's other solids: out along the shallowest way (a side, the roof or the underside)
                for x0, y0, x1, y1, z0, z1, xc, e0, kr in solids:
                    j = fl[inside[fl] & (P[fl, 0] > x0 - R) & (P[fl, 0] < x1 + R) & (P[fl, 1] > y0 - R) & (P[fl, 1] < y1 + R)
                           & (P[fl, 2] > z0 - R) & (P[fl, 2] < z1 + R)]
                    if not len(j):
                        continue
                    hx = (x1 - x0) / 2
                    xq = np.clip(P[j, 0], x0, x1)
                    roof = np.minimum(z1, e0 + kr * (hx - np.abs(xq - xc)))
                    pens = np.stack([P[j, 0] - (x0 - R), (x1 + R) - P[j, 0], P[j, 1] - (y0 - R), (y1 + R) - P[j, 1],
                                     roof + R - P[j, 2], P[j, 2] - (z0 - R) if z0 > 0 else np.full(len(j), np.inf)], 1)
                    inn = pens.min(1) > 0
                    if not inn.any():
                        continue
                    j, pens, xq = j[inn], pens[inn], xq[inn]
                    m = np.argmin(pens, 1)
                    n = np.zeros((len(j), 3))
                    n[m == 0, 0], n[m == 1, 0], n[m == 2, 1], n[m == 3, 1], n[m == 5, 2] = -1, 1, -1, 1, -1
                    up = m == 4
                    sl = np.where((kr > 0) & (np.minimum(z1, e0 + kr * (hx - np.abs(xq - xc))) < z1), kr, 0.0)
                    n[up, 0] = (sl * np.sign(xq - xc))[up]             # a sloping roof tips a ball off toward its end
                    n[up, 2] = 1.0
                    n /= np.linalg.norm(n, axis=1, keepdims=True)
                    P[j] += n * pens[np.arange(len(j)), m][:, None]
                    bounce(j, n, E_WALL, friction=0.85)
                within = (P[fl, 0] > 0) & (P[fl, 0] < Lf) & (P[fl, 1] > 0) & (P[fl, 1] < Wf)
                inside[fl] = within                # over a wall, either way (a throw from outside is not checked against it)
                for kk in range(len(hubs)):
                    u, v = local(fl, kk)
                    z = P[fl, 2]
                    near = (np.abs(u) < 1.3) & (np.abs(v) < 1.0) & (z < NET_Z[1] + R)
                    if not near.any():
                        continue
                    j, u, v, z = fl[near], u[near], v[near], z[near]
                    rho = np.hypot(u, v)
                    # the funnel, a thin cone
                    w = np.stack([rho - THROAT_R, z - THROAT_Z], 1)
                    t = np.clip(w @ seg / seg_len2, 0, 1)
                    d2 = w - t[:, None] * seg
                    d = np.linalg.norm(d2, axis=1)
                    c = d < R
                    if c.any():
                        jj = j[c]
                        nr, nz = d2[c, 0] / np.maximum(d[c], 1e-9), d2[c, 1] / np.maximum(d[c], 1e-9)
                        ur = np.stack([u[c], v[c]], 1) / np.maximum(rho[c], 1e-9)[:, None]
                        n = np.stack([HS[kk] * nr * ur[:, 0], nr * ur[:, 1], nz], 1)
                        P[jj] += n * (R - d[c])[:, None]
                        bounce(jj, n, E_FUNNEL, friction=0.9, rest=0.3)
                        u, v = local(j, kk)
                        z = P[j, 2]
                        rho = np.hypot(u, v)
                    # through the throat
                    into = (rho < THROAT_R) & (z < THROAT_Z)
                    if into.any():
                        jj = j[into]
                        st[jj], hub_of[jj], in_since[jj] = 2, kk, f + 0.0
                        for q in jj:
                            ev[q].setdefault("scored_frame", f + 1)
                            ev[q]["hub"] = kk
                    keep = ~into
                    j, u, v, z, rho = j[keep], u[keep], v[keep], z[keep], rho[keep]
                    # the outside of the body and its roof (the throat is a hole in the roof)
                    pu, pv, pz = H + R - np.abs(u), H + R - np.abs(v), Z_TOP + R - z
                    c = (pu > 0) & (pv > 0) & (pz > 0) & ~((rho < THROAT_R) & (z > THROAT_Z - R))
                    if c.any():
                        jj = j[c]
                        m = np.argmin(np.stack([pu[c], pv[c], pz[c]], 1), axis=1)
                        n = np.zeros((len(jj), 3))
                        n[m == 0, 0] = HS[kk] * np.sign(u[c][m == 0])
                        n[m == 1, 1] = np.sign(v[c][m == 1])
                        n[m == 2, 2] = 1.0                         # the roof slopes down to the eaves: nothing rests on it
                        top = m == 2
                        side_u = np.abs(u[c]) > np.abs(v[c])
                        n[top & side_u, 0] = 0.25 * HS[kk] * np.sign(u[c][top & side_u])
                        n[top & ~side_u, 1] = 0.25 * np.sign(v[c][top & ~side_u])
                        n /= np.linalg.norm(n, axis=1, keepdims=True)
                        P[jj] += n * np.choose(m, [pu[c], pv[c], pz[c]])[:, None]
                        bounce(jj, n, E_HUB, friction=0.85)
                    # the net: a back panel and two side panels under the slanted poles
                    up = HS[kk] * (prev[np.searchsorted(a, j), 0] - HX[kk])
                    vp = prev[np.searchsorted(a, j), 1] - HY[kk]
                    u, v = local(j, kk)
                    z = P[j, 2]
                    back = ((up - NET_U) * (u - NET_U) <= 0) & (np.abs(v) < NET_V) & (z > NET_Z[0]) & (z < NET_Z[1])
                    side = np.zeros(len(j), bool)
                    for sv in (-NET_V, NET_V):
                        side |= ((vp - sv) * (v - sv) <= 0) & (u > LID_U) & (u < NET_U) & (z > NET_Z[0]) & (z < NET_POLE[0] + NET_POLE[1] * u)
                    for msk, ax in ((back, 0), (side, 1)):
                        if msk.any():
                            jj = j[msk]
                            P[jj, ax] = prev[np.searchsorted(a, jj), ax]
                            V[jj] *= 0.35
                            V[jj, ax] *= -0.15

            # ---- balls inside a hub
            ih = np.flatnonzero(st == 2)
            if len(ih):
                kk = hub_of[ih]
                u, v = HS[kk] * (P[ih, 0] - HX[kk]), P[ih, 1] - HY[kk]
                z = P[ih, 2]
                zs = np.interp(u, RAMP_U, RAMP_Z)
                under = (u > LID_U) & (z - R < zs + LID_GAP - 0.02)
                above = (u > LID_U) & ~under
                surf = np.where(above, 1.06 + 0.4 * (u - LID_U), zs)      # the top of the lid tips balls back
                slope = np.where(above, 0.4, np.gradient(RAMP_Z, RAMP_U)[np.clip(np.searchsorted(RAMP_U, u) - 1, 0, 2)])
                pen = surf + R - z
                c = pen > 0
                if c.any():
                    jj = ih[c]
                    n = np.stack([-slope[c], np.zeros(c.sum()), np.ones(c.sum())], 1)
                    n /= np.linalg.norm(n, axis=1, keepdims=True)
                    n[:, 0] *= HS[kk[c]]
                    P[jj, 2] += pen[c]
                    bounce(jj, n, E_IN, friction=0.8, rest=0.6)
                # the passage's roof, the roller and the lanes
                vu = HS[kk] * V[ih, 0]
                top = zs + LID_GAP - R
                c = under & (P[ih, 2] > top)
                P[ih[c], 2] = top[c]
                V[ih[c], 2] = np.minimum(V[ih[c], 2], 0)
                c = under & (u > ROLLER_U[0]) & (u < ROLLER_U[1])
                vu = np.where(c, vu + (ROLLER_SPEED - vu) * min(1.0, 12 * dt), vu)
                lane = LANES[np.argmin(np.abs(v[:, None] - LANES[None]), axis=1)]
                V[ih[under], 1] += ((-60 * (v - lane) - 12 * V[ih, 1]) * dt)[under]
                # walls: the chute under the throat, the body's sides, the back of the ramp
                lo = np.where(z > CHUTE_Z, CHUTE_U[0], RAMP_U[0]) + R
                hi = np.where(z > CHUTE_Z, CHUTE_U[1] - R, np.inf)
                c = u < lo
                u, vu = np.where(c, lo, u), np.where(c, np.abs(vu) * 0.3, vu)
                c = u > hi
                u, vu = np.where(c, hi, u), np.where(c, -np.abs(vu) * 0.3, vu)
                c = np.abs(v) > IN_V - R
                P[ih[c], 1] = HY[kk[c]] + np.sign(v[c]) * (IN_V - R)
                V[ih[c], 1] *= -0.3
                P[ih, 0] = HX[kk] + HS[kk] * u
                V[ih, 0] = HS[kk] * vu
                late = (f - in_since[ih]) / fps > STUCK_S                  # should not happen; counted if it does
                if late.any():
                    jj = ih[late]
                    P[jj, 0] = HX[kk[late]] + HS[kk[late]] * (H + R)
                    P[jj, 2] = RAMP_Z[-1] + R
                    V[jj] = 0
                    V[jj, 0] = HS[kk[late]] * ROLLER_SPEED
                    stuck += int(late.sum())
                    u = np.where(late, H + R, u)
                gone = (u > H + 0.5 * R) | (P[ih, 2] > THROAT_Z + 0.08)
                if gone.any():
                    jj = ih[gone]
                    st[jj] = 1
                    for q, left in zip(jj, u[gone] > H):
                        if left:
                            if returns is not None and 'exit_frame' not in ev[q]:
                                # The roller's impulse is applied at release, after
                                # crossing the scoring throat. Keep the incoming
                                # lateral drift and the ramp's downward slope.
                                sign = HS[hub_of[q]]
                                prior = V[q].copy()
                                horizontal = np.hypot(prior[0],prior[1])
                                offset = np.clip((P[q,1]-HY[hub_of[q]])/LANES[-1], -1., 1.)
                                dv, da, dp = variance[q]
                                speed = np.linalg.norm(prior) * max(.34,1+dv*returns['speed_sd'])
                                bearing = np.arctan2(prior[1],abs(prior[0])) + np.radians(
                                    da*returns['angle_sd_deg'] + offset*returns['splay_deg'])
                                bearing = np.clip(bearing,-1.17,1.17)
                                pitch = np.arctan2(prior[2],horizontal) + np.radians(dp*returns['pitch_sd_deg'])
                                pitch = np.clip(pitch,-.9,.28)
                                V[q] = speed * np.array([sign*np.cos(bearing)*np.cos(pitch),
                                                        np.sin(bearing)*np.cos(pitch),np.sin(pitch)])
                                ev[q]['exit_xyz'] = P[q].tolist()
                                ev[q]['exit_velocity_mps'] = V[q].tolist()
                            ev[q].setdefault("exit_frame", f + 1)

            # ---- ball against ball
            a = np.flatnonzero((st == 1) | (st == 2))
            if len(a) > 1:
                d = P[a][:, None] - P[a][None]
                dist = np.linalg.norm(d, axis=2)
                ii, jj = np.nonzero(np.triu(dist < 2 * R, 1))
                if len(ii):
                    n = d[ii, jj] / np.maximum(dist[ii, jj], 1e-9)[:, None]         # from j to i
                    push = (2 * R - dist[ii, jj])[:, None] * n / 2
                    np.add.at(P, a[ii], push)
                    np.add.at(P, a[jj], -push)
                    vrel = ((V[a[ii]] - V[a[jj]]) * n).sum(1)
                    app = vrel < 0
                    imp = ((1 + E_BALL) / 2 * vrel[app])[:, None] * n[app]
                    np.add.at(V, a[ii][app], -imp)
                    np.add.at(V, a[jj][app], imp)
                    if returns and returns.get("check_after_contact"):
                        # Separation itself can push a centre down through the hole
                        # after the funnel test on the last substep of a frame.
                        for q in np.unique(a[np.r_[ii, jj]]):
                            if st[q] != 1 or P[q, 2] >= THROAT_Z or prev[np.searchsorted(a, q), 2] < THROAT_Z:
                                continue
                            for kk in range(len(hubs)):
                                if np.hypot(*local(q, kk)) < THROAT_R:
                                    st[q], hub_of[q], in_since[q] = 2, kk, f + 0.0
                                    ev[q].setdefault("scored_frame", f + 1)
                                    ev[q]["hub"] = kk
                                    break

        # ---- end of the frame: hand settled balls on, retire the ones that left the field
        fl = np.flatnonzero(st == 1)
        if len(fl):
            x, y, z = P[fl, 0], P[fl, 1], P[fl, 2]
            clear = np.ones(len(fl), bool)
            # with solids= (the second change of 19 Dec 2026 on): a ball resting against a hub's side, pushed out to exactly H + R, is clear
            # of it; before, it could stay a "flight" at rest there for good, never joining the floor fuel
            hm = H + R - (1e-3 if len(solids) else 0.0)
            for kk in range(len(hubs)):
                clear &= (np.abs(x - HX[kk]) > hm) | (np.abs(y - HY[kk]) > hm)
            if surface is None:
                h = RS.floor_height(x, y)
                low = (z - R < 0.012) & (np.abs(V[fl, 2]) < 0.3)
                done = inside[fl] & low & (h < 0.004) & clear
            else:
                # on the carpet or a bump, rolling on it: close to the surface and not moving into or off it fast
                gx, gy = surface.grad(x, y)
                low = (z - surface.height(x, y) < 0.012) & (np.abs(V[fl, 2] - V[fl, 0] * gx - V[fl, 1] * gy) < 0.3)
                done = inside[fl] & low & clear
            for q in fl[done]:
                st[q] = 3
                ev[q]["handoff_frame"] = f + 1
                ev[q]["handoff"] = [float(P[q, 0]), float(P[q, 1]), float(V[q, 0]), float(V[q, 1])]
                if coupled:
                    arrivals.append((int(q), ev[q]["handoff"]))
            rest = ~inside[fl] & low & (np.linalg.norm(V[fl], axis=1) < 0.08)
            for q in fl[rest]:
                st[q] = 4
                V[q] = 0
                ev[q]["rest_outside_frame"] = f + 1
    for q in range(N):
        ev[q]["final_state"] = int(st[q])
        ev[q]["left_field"] = bool(not inside[q])
    ev.append(dict(stuck_in_hub=stuck))
    yield pos, state_f, ev
