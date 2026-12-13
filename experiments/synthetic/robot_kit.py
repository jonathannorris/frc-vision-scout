"""Robots built from parts to look like the real teams' robots, from the project's robot photo library.

Each team's entry in PROFILES was written by Claude after looking at that team's photos in
data/dashboard/library/<event>/<team>/ (small stills cut from match video): how tall the robot is, what stands on
the drive base (a dark mechanism block, a clear hopper box full of fuel, a tube cage), and the colours that stand
out (belts, rollers, painted tube, lights). The sizes are read off the pictures by eye against the bumper, not
measured, and the mechanisms are stand-in shapes: this makes a robot recognisable at broadcast size, not a copy.

A team without an entry gets one of the known layouts with its sizes and accent colours varied.

A robot is described in its own frame: x forward, y left, z up, origin on the floor under its centre.
"""
from __future__ import annotations

import numpy as np

IN = 0.0254
BUMPER_T, BUMPER_Z0, BUMPER_H = 0.085, 0.04, 0.127
DECK = 0.14                       # top of the drive base, where the superstructure starts

MATERIALS = {
    "accent_yellow": dict(color=(0.80, 0.62, 0.02), rough=0.5),
    "accent_orange": dict(color=(0.75, 0.24, 0.02), rough=0.5),
    "frame_red": dict(color=(0.55, 0.04, 0.03), rough=0.4, metallic=0.3),
    "tyre": dict(color=(0.015, 0.015, 0.015), rough=0.9),
    "mesh_dark": dict(color=(0.04, 0.04, 0.04), rough=0.8, alpha=0.45),
    "led_pink": dict(color=(1.0, 0.25, 0.35), rough=0.4, emission=4.0),
    "led_red": dict(color=(1.0, 0.08, 0.05), rough=0.4, emission=4.0),
    "led_white": dict(color=(1.0, 0.95, 0.9), rough=0.4, emission=4.0),
}

# What stands on the drive base, per team. Lengths in metres; x and y ranges are in the robot's frame.
PROFILES = {
    "5409": dict(
        seen="23 photos, 2026onwat and 2026oncmp1",
        look="black mechanism tower with orange belts on the back half; big clear hopper box full of fuel on the front, "
             "reaching past the bumper",
        frame=0.70,
        parts=[
            dict(kind="block", x=(-0.34, 0.02), y=(-0.31, 0.31), z=(DECK, 0.60), mat="black",
                 belts="accent_orange", rollers=dict(mat="accent_orange", x=0.03, z=(0.24, 0.38, 0.52), r=0.028)),
            dict(kind="hopper", x=(0.02, 0.50), y=(-0.33, 0.33), z=(0.20, 0.62), wall="polycarb", rim="aluminium", fuel=30),
        ]),
    "11227": dict(
        seen="22 photos, 2026onwat and 2026oncmp1",
        look="tall black block with rows of silver rollers and a yellow belt loop on each side, inside an aluminium "
             "frame; a clear basket of fuel folds out over one bumper",
        frame=0.68,
        parts=[
            dict(kind="cage", x=(-0.33, 0.08), y=(-0.32, 0.32), z=(DECK, 0.68), mat="aluminium", t=0.025),
            dict(kind="block", x=(-0.31, 0.06), y=(-0.29, 0.29), z=(DECK, 0.64), mat="black", belts="accent_yellow",
                 bars=dict(mat="silver", n=6)),
            dict(kind="hopper", x=(0.08, 0.60), y=(-0.30, 0.30), z=(0.22, 0.54), wall="polycarb", rim="aluminium", fuel=18),
            dict(kind="light", at=(-0.25, 0.0, 0.70), mat="led_red"),
        ]),
    "3683": dict(
        seen="21 photos, 2026onwat, 2026onwel and 2026oncmp2",
        look="low open aluminium frame; a wide clear basket of fuel; small dark mechanism at the back; a white card "
             "on the side and a pink light strip",
        frame=0.72,
        parts=[
            dict(kind="cage", x=(-0.34, 0.36), y=(-0.34, 0.34), z=(DECK, 0.37), mat="aluminium", t=0.025),
            dict(kind="hopper", x=(-0.08, 0.36), y=(-0.33, 0.33), z=(0.17, 0.37), wall="polycarb", rim=None, fuel=22),
            dict(kind="block", x=(-0.34, -0.10), y=(-0.26, 0.26), z=(DECK, 0.42), mat="dark", belts=None),
            dict(kind="panel", x=(-0.22, -0.06), y=0.345, z=(0.18, 0.36), mat="white_panel"),
            dict(kind="strip", p0=(-0.30, -0.345, 0.30), p1=(0.34, -0.345, 0.30), mat="led_pink"),
        ]),
    "4308": dict(
        seen="16 photos, 2026onwat, 2026onham and 2026oncmp1",
        look="low and flat: a clear cover over a white deck with fuel under it, and a small dark turret on top",
        frame=0.74,
        parts=[
            dict(kind="panel_flat", x=(-0.33, 0.33), y=(-0.33, 0.33), z=0.165, mat="white_panel"),
            dict(kind="hopper", x=(-0.30, 0.36), y=(-0.34, 0.34), z=(0.17, 0.35), wall="polycarb", rim=None, lid=True, fuel=12),
            dict(kind="turret", at=(-0.12, 0.0), z=(0.18, 0.40), r=0.11, mat="dark"),
            dict(kind="light", at=(0.28, 0.20, 0.30), mat="led_white"),
        ]),
    "8089": dict(
        seen="8 photos, 2026onwat and 2026oncmp2",
        look="red painted tube cage with white lower panels and dark mesh above; an orange roller along the top of "
             "one side; fuel inside",
        frame=0.70,
        parts=[
            dict(kind="cage", x=(-0.33, 0.33), y=(-0.33, 0.33), z=(DECK, 0.43), mat="frame_red", t=0.03, mid=0.29),
            dict(kind="walls", x=(-0.32, 0.32), y=(-0.32, 0.32), z=(0.16, 0.28), mat="white_panel"),
            dict(kind="walls", x=(-0.32, 0.32), y=(-0.32, 0.32), z=(0.29, 0.42), mat="mesh_dark"),
            dict(kind="roller", p0=(0.33, -0.30, 0.44), p1=(0.33, 0.30, 0.44), r=0.03, mat="accent_orange"),
            dict(kind="fuel", x=(-0.28, 0.28), y=(-0.28, 0.28), z=0.18, n=14),
        ]),
}


# ---- shapes ------------------------------------------------------------------------------------------------------------

def _box(x, y, z, mat):
    return dict(kind="box", loc=[(x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2],
                size=[abs(x[1] - x[0]), abs(y[1] - y[0]), abs(z[1] - z[0])], mat=mat)


def _cyl(p0, p1, r, mat, n=12):
    """A round bar between two points, as a mesh."""
    p0, p1 = np.array(p0, float), np.array(p1, float)
    d = (p1 - p0) / np.linalg.norm(p1 - p0)
    u = np.cross(d, [0, 0, 1.0] if abs(d[2]) < 0.95 else [1.0, 0, 0])
    u /= np.linalg.norm(u)
    w = np.cross(d, u)
    ring = [np.cos(a) * u + np.sin(a) * w for a in np.linspace(0, 2 * np.pi, n, endpoint=False)]
    verts = [(p0 + r * q).tolist() for q in ring] + [(p1 + r * q).tolist() for q in ring]
    faces = [list(range(n))[::-1], list(range(n, 2 * n))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
    return dict(kind="mesh", verts=verts, faces=faces, mat=mat)


def _bar(p0, p1, t, mat):
    """A straight bar along one axis, as a box."""
    lo, hi = np.minimum(p0, p1) - t / 2, np.maximum(p0, p1) + t / 2
    return _box((lo[0], hi[0]), (lo[1], hi[1]), (lo[2], hi[2]), mat)


def _cage(x, y, z, mat, t, mid=None):
    out = []
    for cx in x:
        for cy in y:
            out.append(_bar((cx, cy, z[0]), (cx, cy, z[1]), t, mat))
    for zz in [z[1]] + ([mid] if mid else []):
        for cy in y:
            out.append(_bar((x[0], cy, zz), (x[1], cy, zz), t, mat))
        for cx in x:
            out.append(_bar((cx, y[0], zz), (cx, y[1], zz), t, mat))
    return out


def _walls(x, y, z, mat, t=0.004, lid=False, floor=False):
    out = [_box((x[0], x[1]), (y[0] - t / 2, y[0] + t / 2), z, mat), _box((x[0], x[1]), (y[1] - t / 2, y[1] + t / 2), z, mat),
           _box((x[0] - t / 2, x[0] + t / 2), y, z, mat), _box((x[1] - t / 2, x[1] + t / 2), y, z, mat)]
    if lid:
        out.append(_box(x, y, (z[1] - t / 2, z[1] + t / 2), mat))
    if floor:
        out.append(_box(x, y, (z[0] - t / 2, z[0] + t / 2), mat))
    return out


def _fuel(x, y, z0, z_max, n, rng, ball_r):
    """Up to n balls stacked in layers inside a box, loosely, as fuel lies in a hopper. z_max: highest ball centre."""
    d = 2 * ball_r * 1.02
    out, layer = [], 0
    while len(out) < n and layer < 7:
        zc = z0 + ball_r + layer * d * 0.82
        if z_max is not None and zc > z_max + 0.3 * ball_r:      # the top layer may stand a little proud of the rim
            break
        off = d / 2 if layer % 2 else 0.0
        cells = [(px, py) for px in np.arange(x[0] + ball_r + off, x[1] - ball_r + 1e-6, d)
                 for py in np.arange(y[0] + ball_r + off, y[1] - ball_r + 1e-6, d)]
        if not cells:
            break
        order = rng.permutation(len(cells))
        for i in order[:n - len(out)]:
            px, py = cells[int(i)]
            out.append(dict(kind="ball", loc=[float(px + rng.uniform(-0.006, 0.006)), float(py + rng.uniform(-0.006, 0.006)), float(zc)],
                            r=ball_r, mat="fuel"))
        layer += 1
    return out


def _superstructure(spec, rng, ball_r, zs):
    """Parts for one profile entry. zs(z) squeezes heights when the robot has to fit under a trench arm."""
    k = spec["kind"]
    Z = lambda v: tuple(zs(q) for q in v) if isinstance(v, (tuple, list)) else zs(v)   # noqa: E731
    out = []
    if k == "block":
        x, y, z = spec["x"], spec["y"], Z(spec["z"])
        out.append(_box(x, y, z, spec["mat"]))
        if spec.get("belts"):
            for cy in (y[0] - 0.006, y[1] + 0.006):          # a belt loop on each side: front run, top run, back run
                w = 0.035
                xa, xb, za, zb = x[0] + 0.05, x[1] - 0.05, z[0] + 0.06, z[1] - 0.05
                out += [_box((xa, xa + w), (cy - 0.006, cy + 0.006), (za, zb), spec["belts"]),
                        _box((xb - w, xb), (cy - 0.006, cy + 0.006), (za, zb), spec["belts"]),
                        _box((xa, xb), (cy - 0.006, cy + 0.006), (za, za + w), spec["belts"])]
        bars = spec.get("bars")
        if bars:                                                 # rows of rollers showing on the front and back faces
            for zz in np.linspace(z[0] + 0.06, z[1] - 0.05, bars["n"]):
                for cx in (x[0] - 0.004, x[1] + 0.004):
                    out.append(_box((cx - 0.004, cx + 0.004), (y[0] + 0.03, y[1] - 0.03), (zz - 0.012, zz + 0.012), bars["mat"]))
        r = spec.get("rollers")
        if r:
            for zz in r["z"]:
                out.append(_cyl((r["x"], y[0] + 0.02, zs(zz)), (r["x"], y[1] - 0.02, zs(zz)), r["r"], r["mat"]))
    elif k == "hopper":
        x, y, z = spec["x"], spec["y"], Z(spec["z"])
        out += _walls(x, y, z, spec["wall"], lid=spec.get("lid", False), floor=True)
        if spec.get("rim"):
            out += [p for p in _cage(x, y, z, spec["rim"], 0.02)]
        out += _fuel((x[0] + 0.01, x[1] - 0.01), (y[0] + 0.01, y[1] - 0.01), z[0], z[1] - 1.3 * ball_r if spec.get("lid") else z[1], spec["fuel"], rng, ball_r)
    elif k == "cage":
        out += _cage(spec["x"], spec["y"], Z(spec["z"]), spec["mat"], spec["t"], zs(spec["mid"]) if spec.get("mid") else None)
    elif k == "walls":
        out += _walls(spec["x"], spec["y"], Z(spec["z"]), spec["mat"])
    elif k == "panel":
        out.append(_box(spec["x"], (spec["y"] - 0.004, spec["y"] + 0.004), Z(spec["z"]), spec["mat"]))
    elif k == "panel_flat":
        out.append(_box(spec["x"], spec["y"], (zs(spec["z"]) - 0.004, zs(spec["z"]) + 0.004), spec["mat"]))
    elif k == "turret":
        (cx, cy), z = spec["at"], Z(spec["z"])
        out.append(_cyl((cx, cy, z[0]), (cx, cy, z[1] - 0.06), spec["r"], spec["mat"], n=16))
        out.append(_box((cx - 0.02, cx + spec["r"] + 0.04), (cy - 0.08, cy + 0.08), (z[1] - 0.10, z[1]), spec["mat"]))
    elif k == "roller":
        p0, p1 = list(spec["p0"]), list(spec["p1"])
        p0[2], p1[2] = zs(p0[2]), zs(p1[2])
        out.append(_cyl(p0, p1, spec["r"], spec["mat"]))
    elif k == "strip":
        p0, p1 = np.array(spec["p0"], float), np.array(spec["p1"], float)
        p0[2], p1[2] = zs(p0[2]), zs(p1[2])
        out.append(_bar(p0, p1, 0.012, spec["mat"]))
    elif k == "light":
        x, y, z = spec["at"]
        out.append(_box((x - 0.02, x + 0.02), (y - 0.02, y + 0.02), (zs(z) - 0.02, zs(z) + 0.02), spec["mat"]))
    elif k == "fuel":
        out += _fuel(spec["x"], spec["y"], zs(spec["z"]), None, spec["n"], rng, ball_r)
    return out


def _generic(rng):
    """A layout for a team with no photos: one of the known ones, with sizes and accent colours varied."""
    base = PROFILES[str(rng.choice(sorted(PROFILES)))]
    swap = {"accent_orange": str(rng.choice(["accent_orange", "accent_yellow", "accent_green", "accent_purple", "silver"])),
            "accent_yellow": str(rng.choice(["accent_orange", "accent_yellow", "accent_green", "accent_purple", "silver"])),
            "frame_red": str(rng.choice(["frame_red", "aluminium", "black"]))}
    parts = []
    for p in base["parts"]:
        q = {k: (swap.get(v, v) if isinstance(v, str) else v) for k, v in p.items()}
        if isinstance(q.get("rollers"), dict):
            q["rollers"] = dict(q["rollers"], mat=swap.get(q["rollers"]["mat"], q["rollers"]["mat"]))
        parts.append(q)
    return dict(seen="none", look="generic: " + base["look"], frame=float(base["frame"] + rng.uniform(-0.04, 0.03)), parts=parts)


def build(team, alliance, rng, ball_r, max_top=None):
    """The robot as the job's part list: bumpers with numbers, drive base, and the team's superstructure."""
    prof = PROFILES.get(str(team)) or _generic(rng)
    frame = prof["frame"]
    outer = frame + 2 * BUMPER_T
    bm = f"bumper_{alliance}"
    parts = []
    for sx, sy, cx, cy in ((outer, BUMPER_T, 0, (frame + BUMPER_T) / 2), (outer, BUMPER_T, 0, -(frame + BUMPER_T) / 2),
                           (BUMPER_T, frame, (frame + BUMPER_T) / 2, 0), (BUMPER_T, frame, -(frame + BUMPER_T) / 2, 0)):
        parts.append(dict(kind="box", loc=[cx, cy, BUMPER_Z0 + BUMPER_H / 2], size=[sx, sy, BUMPER_H], mat=bm))
    parts.append(_box((-frame / 2, frame / 2), (-frame / 2, frame / 2), (0.035, DECK), "dark"))          # drive base
    a = frame / 2 - 0.07
    for sx in (-1, 1):                                                                                   # four wheels
        for sy in (-1, 1):
            parts.append(_cyl((sx * a, sy * (a - 0.02), 0.05), (sx * a, sy * (a + 0.02), 0.05), 0.05, "tyre"))

    raw_top = DECK
    for p in prof["parts"]:
        for key in ("z",):
            v = p.get(key)
            if v is not None:
                raw_top = max(raw_top, max(v) if isinstance(v, (tuple, list)) else v)
        if p["kind"] in ("light", "roller", "strip"):
            raw_top = max(raw_top, p.get("at", p.get("p0"))[2] + 0.03)
    has_open_fuel = any(p["kind"] in ("hopper", "fuel") and not p.get("lid") for p in prof["parts"])
    full = raw_top + (ball_r if has_open_fuel else 0.0)
    f = 1.0 if max_top is None or full <= max_top else (max_top - DECK) / (full - DECK)
    zs = lambda z: DECK + (z - DECK) * f if z > DECK else z                                               # noqa: E731
    for p in prof["parts"]:
        parts += _superstructure(p, rng, ball_r, zs)

    h_num = 0.095
    zc = BUMPER_Z0 + BUMPER_H / 2
    for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        n = np.array([nx, ny, 0.0])
        right = np.cross(-n, [0, 0, 1.0])
        M = np.eye(4)
        M[:3, 0], M[:3, 1], M[:3, 2] = right, [0, 0, 1], n
        M[:3, 3] = n * (outer / 2 + 0.002) + [0, 0, zc]
        parts.append(dict(kind="text", body=str(team), height=h_num, matrix=M.tolist(), mat="number"))

    # extent for the amodal truth box: the corners of every part's bounding box
    corners = []
    for p in parts:
        if p["kind"] == "box":
            c, s = np.array(p["loc"]), np.array(p["size"]) / 2
        elif p["kind"] == "ball":
            c, s = np.array(p["loc"]), np.full(3, p["r"])
        elif p["kind"] == "mesh":
            V = np.array(p["verts"])
            c, s = (V.min(0) + V.max(0)) / 2, (V.max(0) - V.min(0)) / 2
        else:
            continue
        corners += [(c + s * [i, j, k]).tolist() for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    C = np.array(corners)
    lo, hi = C.min(0), C.max(0)
    box8 = [[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return dict(team=str(team), alliance=alliance, frame=frame, outer=outer, top=float(hi[2]), parts=parts, corners=box8,
                look=prof["look"], photos=prof["seen"])
