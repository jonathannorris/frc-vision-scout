"""How a robot rides over the bumps: its height, pitch and roll while its track carries it across the field.

The track gives where the robot is on the floor plan (x, y, heading) at every frame; that part is not simulated. What
is simulated is the vertical motion of the chassis as a rigid body: gravity, four tyres that push up only while they
are pressed into the surface under them (a stiff spring with damping each), and the underside of the chassis, which
scrapes the ridge if the robot straddles it, as does the bottom edge of the bumpers on the ramp. So a robot climbs the 15 degree ramp nose up, tips over the ridge, drops
its front wheels down the far side, and bounces a little when it lands; taken fast, wheels leave the surface.

Not modelled: the drive forces (the robot never slows down, slips or gets stuck, because the track says where it is),
and anything but the bumps (hubs, trench bases and towers are not surfaces here;
a robot whose track overlaps a hub is treated as standing on the ramp beside it).
"""
from __future__ import annotations

import numpy as np

import field_model as FM

G_ACC = 9.81
MASS = 55.0                 # kg: about 120 lb of robot with bumpers and battery
TYRE_K = 30000.0            # N/m per tyre: about 4.5 mm of sag at rest
TYRE_ZETA = 0.35            # damping ratio of one tyre carrying a quarter of the robot
BELLY_CLEAR = 0.045         # m, underside of the chassis above the bottom of the tyres
BUMPER_T, BUMPER_CLEAR = 0.085, 0.04   # bumper thickness and its bottom edge above the floor, as build_job draws them
WHEEL_R = 0.05              # m, used only to round off the 0.61 in step at the foot of the ramp
SUB = 40                    # physics steps per video frame


def floor_height(x, y):
    """Height of the surface a tyre stands on at field point (x, y), metres: the four bumps, 0 elsewhere.
    The ramp faces are field_model's (FM.bump_ramp, the shape drawn and the CAD's), the same surface the fuel rolls on
    (FM.ball_rest_height); two things differ, for tyres only: the 0.61 in step at the foot is rounded off over the
    length a 2 in wheel needs to climb it, and the ramp runs on under the hub (below)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    half = FM.BUMP_HALF
    lip = FM.BUMP_LIP
    dx = np.minimum(np.abs(x - FM.HX), np.abs(x - (FM.L - FM.HX)))
    dy = np.abs(y - FM.CY)
    # The ramp is taken to run on under the hub: a track that overlaps the hub (the pipeline places a raised robot
    # too far from the camera) then keeps the robot level across the ramp instead of dropping one side to the floor.
    in_y = dy <= FM.HUB / 2 + FM.BUMP_W
    ramp = FM.bump_ramp(dx)
    run = np.sqrt(max(2 * WHEEL_R * lip - lip * lip, 1e-9))          # a tyre starts to lift this far before the step
    foot = lip * np.clip(1 - (dx - half) / run, 0, 1)
    return np.where(in_y, np.where(dx <= half, ramp, foot), 0.0)


def apply_lift(ride, marks, first):
    """Add observed tower motion before computing ball poses and labels."""
    samples = np.asarray(marks, float)
    if (samples.ndim != 2 or samples.shape[1] != 4 or len(samples) < 3
            or not np.isfinite(samples).all() or np.any(samples[[0, -1], 1:] != 0)
            or np.any(samples[:, 1] < 0) or np.any(np.abs(samples[:, 2:]) >= 90)):
        raise ValueError("Expected [frame, lift_m, pitch_deg, roll_deg] with zero endpoints")
    frames = samples[:, 0] - first
    if (np.any(frames % 1) or np.any(np.diff(frames) <= 0)
            or frames[0] < 0 or frames[-1] >= len(ride[0])):
        raise ValueError("Unordered or out-of-range lift marks")
    for curve, values in zip(ride, (samples[:, 1], np.radians(samples[:, 2]), np.radians(samples[:, 3]))):
        curve += np.interp(np.arange(len(curve)), frames, values)


def ride(x, y, yaw, fps, frame, i0=0, i1=None):
    """x, y, yaw: the track, one value per video frame. frame: the robot's frame side, m.
    Returns z (height of the robot's floor origin), pitch (nose up) and roll (left side up), radians, per frame;
    frames outside i0..i1 are left at rest on the flat floor."""
    n = len(x)
    i1 = n - 1 if i1 is None else min(i1, n - 1)
    i0 = max(i0, 0)
    z_out, p_out, r_out = np.zeros(n), np.zeros(n), np.zeros(n)
    a, b = frame / 2 - 0.07, frame / 2 - 0.04                        # tyre contact points: forward, left
    pts = np.array([(a, b), (a, -b), (-a, b), (-a, -b),              # tyres
                    (0, 0), (0, b), (0, -b), (a / 2, 0), (-a / 2, 0)])   # underside of the chassis
    o = frame / 2 + BUMPER_T                                         # the bumper ring's bottom edge scrapes too
    ring = np.array([(sx * o, sy * o) for sx in (-1, 0, 1) for sy in (-1, 0, 1) if sx or sy])
    pts = np.vstack([pts, ring])
    clear = np.array([0.0] * 4 + [BELLY_CLEAR] * 5 + [BUMPER_CLEAR] * len(ring))
    k = np.full(len(pts), TYRE_K)
    c = 2 * TYRE_ZETA * np.sqrt(TYRE_K * MASS / 4)
    I_p = MASS * (frame ** 2 + 0.3 ** 2) / 12
    I_r = I_p
    sag = MASS * G_ACC / (4 * TYRE_K)
    dt = 1.0 / fps / SUB
    s = np.array([-sag, 0.0, 0.0])                                   # z, pitch, roll
    v = np.zeros(3)
    yw = np.unwrap(np.asarray(yaw, float))

    def heights(xc, yc, th):
        cs, sn = np.cos(th), np.sin(th)
        return floor_height(xc + pts[:, 0] * cs - pts[:, 1] * sn, yc + pts[:, 0] * sn + pts[:, 1] * cs)

    def step(h, hd):
        nonlocal s, v
        zi = s[0] + pts[:, 0] * np.sin(s[1]) + pts[:, 1] * np.sin(s[2]) + clear
        zid = v[0] + pts[:, 0] * v[1] + pts[:, 1] * v[2]
        d = h - zi
        F = np.where(d > 0, np.maximum(k * d + c * (hd - zid), 0.0), 0.0)
        F = np.minimum(F, 40 * MASS * G_ACC)
        acc = np.array([F.sum() / MASS - G_ACC, (pts[:, 0] * F).sum() / I_p, (pts[:, 1] * F).sum() / I_r])
        v = v + acc * dt
        s = s + v * dt

    h_prev = heights(x[i0], y[i0], yw[i0])
    if np.any(h_prev > 0):
        # Starting on a bump: set the robot down on the surface (tilted to its tyres, lowest part just touching)
        # instead of at flat-floor height inside the bump, where the tyre springs launched it, sometimes end over end.
        tf, tr = h_prev[0] + h_prev[1] - h_prev[2] - h_prev[3], h_prev[0] + h_prev[2] - h_prev[1] - h_prev[3]
        s[1], s[2] = np.arcsin(np.clip(tf / (4 * a), -0.5, 0.5)), np.arcsin(np.clip(tr / (4 * b), -0.5, 0.5))
        s[0] = np.max(h_prev - (pts[:, 0] * np.sin(s[1]) + pts[:, 1] * np.sin(s[2]) + clear)) - sag
    for _ in range(int(fps * SUB)):                                  # a second to settle where it starts
        step(h_prev, 0.0)
    for i in range(i0, i1 + 1):
        z_out[i], p_out[i], r_out[i] = s[0] + sag, s[1], s[2]
        if i == i1:
            break
        for j in range(1, SUB + 1):
            t = j / SUB
            h = heights(x[i] + t * (x[i + 1] - x[i]), y[i] + t * (y[i + 1] - y[i]), yw[i] + t * (yw[i + 1] - yw[i]))
            step(h, (h - h_prev) / dt)
            h_prev = h
    return z_out, p_out, r_out


def rotation(yaw, pitch, roll):
    """Body-to-field rotation: roll about the robot's forward axis, then pitch nose up, then heading."""
    cy, sy, cp, sp, cr, sr = np.cos(yaw), np.sin(yaw), np.cos(pitch), np.sin(pitch), np.cos(roll), np.sin(roll)
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    Ry = np.array([[cp, 0, -sp], [0, 1, 0], [sp, 0, cp]])            # nose up: the forward axis gains +z
    Rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    return Rz @ Ry @ Rx
