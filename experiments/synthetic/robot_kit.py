"""Robots built from parts to look like the real teams' robots, from the project's robot photo library.

Each team's entry in PROFILES was written by Claude after looking at that team's photos in
data/dashboard/library/<event>/<team>/ (small stills cut from match video): how tall the robot is, what stands on
the drive base (a mechanism tower, a hopper of fuel, a tube cage, an intake), and the colours that stand out. The
sizes are read off the pictures by eye against the bumper, not measured, and the mechanisms are stand-ins built
from the kind of parts a real robot has: this makes a robot recognisable at broadcast size, not a copy.

Second version of the kit (13 December 2026). What changed from the first, which drew a robot as a few clean boxes:
a bumper with rounded corners and bolder numbers; a drive base with frame rails, four swerve modules with their
motors, a battery, control boards and wires; mechanism towers made of side plates with a sloped top, shafts with
rollers and wheels, belts on pulleys, motors, gearboxes and wires; hoppers whose walls can lean outward, in clear
sheet, black sheet or net, with fuel lying in a jumbled heap instead of rows; an intake that reaches over the
bumper; a shooter with a wheel row and a curved hood; the orange signal light every robot carries. A team without
an entry is put together from the same parts with sizes, layout and colours drawn at random.

Everything but the fuel and the numbers is merged into one mesh per surface, so a robot stays a few dozen objects.

A robot is described in its own frame: x forward, y left, z up, origin on the floor under its centre.

    uv run --no-sync python experiments/synthetic/robot_kit.py --teams 10554,2852,2935,610,9098 --out kit.jpg

draws each robot flat-shaded from three sides, without a render (no numbers, no shadows).
"""
from __future__ import annotations

import numpy as np

from venue import Bag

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
    "led_red": dict(color=(1.0, 0.08, 0.05), rough=0.4, emission=6.0),
    "led_white": dict(color=(1.0, 0.95, 0.9), rough=0.4, emission=4.0),
    "led_green": dict(color=(0.15, 1.0, 0.2), rough=0.4, emission=4.0),
    # second version
    "wheel_green": dict(color=(0.08, 0.50, 0.10), rough=0.75),
    "wheel_blue": dict(color=(0.04, 0.22, 0.65), rough=0.75),
    "wheel_orange": dict(color=(0.85, 0.28, 0.03), rough=0.75),
    "wheel_grey": dict(color=(0.28, 0.28, 0.29), rough=0.8),
    "belt": dict(color=(0.02, 0.02, 0.02), rough=0.85),
    "motor": dict(color=(0.02, 0.02, 0.022), rough=0.3, metallic=0.6),
    "gearbox": dict(color=(0.42, 0.42, 0.44), rough=0.45, metallic=0.9),
    # tube and plate as they look on a robot under hall lights: duller than the field's bright rails
    "alu_tube": dict(color=(0.43, 0.43, 0.45), rough=0.45, metallic=0.85),
    "bumper_number": dict(color=(1.0, 1.0, 1.0), rough=0.6, emission=0.3),
    "wire_red": dict(color=(0.65, 0.02, 0.02), rough=0.6),
    "wire_yellow": dict(color=(0.80, 0.65, 0.03), rough=0.6),
    "wire_blue": dict(color=(0.03, 0.15, 0.60), rough=0.6),
    "fabric_black": dict(color=(0.018, 0.018, 0.02), rough=0.95),
    "battery": dict(color=(0.03, 0.03, 0.03), rough=0.4),
    "board_red": dict(color=(0.45, 0.03, 0.03), rough=0.5),
    "board_grey": dict(color=(0.32, 0.33, 0.35), rough=0.5),
    "rsl": dict(color=(1.0, 0.42, 0.04), rough=0.4, emission=10.0),
    "anod_red": dict(color=(0.60, 0.03, 0.04), rough=0.35, metallic=0.8),
    "anod_blue": dict(color=(0.04, 0.16, 0.62), rough=0.35, metallic=0.8),
    "anod_purple": dict(color=(0.30, 0.06, 0.50), rough=0.35, metallic=0.8),
    "anod_gold": dict(color=(0.75, 0.52, 0.08), rough=0.35, metallic=0.8),
    "anod_green": dict(color=(0.05, 0.42, 0.12), rough=0.35, metallic=0.8),
    "print_pink": dict(color=(0.80, 0.16, 0.28), rough=0.6),
    "print_red": dict(color=(0.70, 0.05, 0.04), rough=0.6),
    "print_orange": dict(color=(0.85, 0.30, 0.03), rough=0.6),
}
ACCENTS = ["accent_orange", "accent_yellow", "accent_green", "accent_purple", "anod_red", "anod_blue", "anod_gold",
           "print_pink", "silver"]
WHEELS = ["wheel_green", "wheel_blue", "wheel_orange", "wheel_grey", "tyre"]
WIRES = ["wire_red", "black", "wire_yellow", "wire_blue", "black", "wire_red"]

# What stands on the drive base, per team. Lengths in metres; x and y ranges are in the robot's frame.
PROFILES = {
    "5409": dict(
        seen="23 photos, 2026onwat and 2026oncmp1",
        look="black mechanism tower with orange belts and rollers on the back half; big clear hopper of fuel on the "
             "front, reaching past the bumper",
        frame=0.70,
        parts=[
            dict(kind="mech", x=(-0.34, 0.02), y=(-0.31, 0.31), z=(DECK, 0.60), plate="black", accent="accent_orange",
                 wheels="wheel_orange", slope=0.10, rows=3, motors=3),
            dict(kind="hopper", x=(0.02, 0.50), y=(-0.33, 0.33), z=(0.20, 0.62), wall="polycarb", rim="alu_tube",
                 fuel=30, heap=0.04),
            dict(kind="rsl", at=(-0.30, 0.26, 0.62)),
        ]),
    "11227": dict(
        seen="22 photos, 2026onwat and 2026oncmp1",
        look="tall aluminium frame around a dark tower with rows of silver rollers and a yellow belt on each side; "
             "fuel standing in the tower; a clear basket of fuel folds out over one bumper",
        frame=0.68,
        parts=[
            dict(kind="cage", x=(-0.33, 0.08), y=(-0.32, 0.32), z=(DECK, 0.68), mat="alu_tube", t=0.025, mid=0.42),
            dict(kind="mech", x=(-0.31, 0.06), y=(-0.29, 0.29), z=(DECK, 0.64), plate="black", accent="accent_yellow",
                 roller="silver", wheels=None, slope=0.0, rows=6, motors=2, fuel_face=10),
            dict(kind="hopper", x=(0.08, 0.60), y=(-0.30, 0.30), z=(0.22, 0.54), wall="polycarb", rim="alu_tube", fuel=18),
            dict(kind="light", at=(-0.25, 0.0, 0.70), mat="led_red"),
            dict(kind="rsl", at=(-0.30, -0.28, 0.70)),
        ]),
    "3683": dict(
        seen="21 photos, 2026onwat, 2026onwel and 2026oncmp2",
        look="low open aluminium frame; a wide clear basket of fuel; a small dark mechanism at the back; a white "
             "card on the side and a pink light strip",
        frame=0.72,
        parts=[
            dict(kind="cage", x=(-0.34, 0.36), y=(-0.34, 0.34), z=(DECK, 0.37), mat="alu_tube", t=0.025),
            dict(kind="hopper", x=(-0.08, 0.36), y=(-0.33, 0.33), z=(0.17, 0.37), wall="polycarb", rim=None, fuel=22, heap=0.05),
            dict(kind="mech", x=(-0.34, -0.10), y=(-0.26, 0.26), z=(DECK, 0.42), plate="dark", accent="silver",
                 wheels="wheel_grey", slope=0.06, rows=2, motors=3, belts=False),
            dict(kind="panel", x=(-0.22, -0.06), y=0.345, z=(0.18, 0.36), mat="white_panel"),
            dict(kind="strip", p0=(-0.30, -0.345, 0.30), p1=(0.34, -0.345, 0.30), mat="led_pink"),
            dict(kind="rsl", at=(-0.30, 0.20, 0.44)),
        ]),
    "4308": dict(
        seen="16 photos, 2026onwat, 2026onham and 2026oncmp1",
        look="low and flat: a clear cover over a white deck with fuel under it, a small dark turret with a hood on "
             "top, loose wiring",
        frame=0.74,
        parts=[
            dict(kind="panel_flat", x=(-0.33, 0.33), y=(-0.33, 0.33), z=0.165, mat="white_panel"),
            dict(kind="hopper", x=(-0.30, 0.36), y=(-0.34, 0.34), z=(0.17, 0.35), wall="polycarb", rim=None, lid=True, fuel=12),
            dict(kind="turret", at=(-0.12, 0.0), z=(0.18, 0.42), r=0.11, mat="dark", wheels="wheel_grey", hood="black"),
            dict(kind="clutter", x=(-0.30, 0.10), y=(-0.30, 0.30), z=0.17, n=8),
            dict(kind="light", at=(0.28, 0.20, 0.30), mat="led_white"),
            dict(kind="rsl", at=(-0.28, -0.26, 0.38)),
        ]),
    "8089": dict(
        seen="8 photos, 2026onwat and 2026oncmp2",
        look="red painted tube cage with white lower panels and dark mesh above; an orange roller along the top of "
             "one side; red printed parts; fuel inside",
        frame=0.70,
        parts=[
            dict(kind="cage", x=(-0.33, 0.33), y=(-0.33, 0.33), z=(DECK, 0.43), mat="frame_red", t=0.03, mid=0.29),
            dict(kind="walls", x=(-0.32, 0.32), y=(-0.32, 0.32), z=(0.16, 0.28), mat="white_panel"),
            dict(kind="walls", x=(-0.32, 0.32), y=(-0.32, 0.32), z=(0.29, 0.42), mat="mesh_dark"),
            dict(kind="roller", p0=(0.33, -0.30, 0.44), p1=(0.33, 0.30, 0.44), r=0.03, mat="accent_orange"),
            dict(kind="mech", x=(-0.30, -0.06), y=(-0.28, 0.28), z=(DECK, 0.40), plate="print_red", accent="silver",
                 wheels="wheel_grey", slope=0.05, rows=2, motors=2, belts=False),
            dict(kind="fuel", x=(-0.04, 0.29), y=(-0.29, 0.29), z=0.18, n=14),
            dict(kind="rsl", at=(-0.28, 0.26, 0.47)),
        ]),
    # the championship match's teams
    "10554": dict(
        seen="32 photos, 2026oncmp2, 2026onham and 2026ontor",
        look="an open black bin, wider at the top, with white labels on its sides and fuel heaped in it; in front of "
             "it a lower grey and silver shooter with an orange light",
        frame=0.70,
        parts=[
            dict(kind="hopper", x=(-0.34, 0.08), y=(-0.31, 0.31), z=(0.16, 0.50), wall="fabric_black", rim=None,
                 flare=0.06, fuel=26, heap=0.07, labels=3),
            dict(kind="shooter", x=(0.08, 0.34), y=(-0.24, 0.24), z=(DECK, 0.38), plate="gearbox", wheels="wheel_grey",
                 hood="black"),
            dict(kind="clutter", x=(0.10, 0.32), y=(-0.30, 0.30), z=DECK, n=7),
            dict(kind="rsl", at=(0.30, -0.27, 0.34)),
        ]),
    "2852": dict(
        seen="25 photos, 2026oncmp2, 2026onham and 2026onwel",
        look="tall aluminium frame packed with silver mechanism and pink printed parts; a clear hopper of fuel on "
             "one half; a white part low on one side",
        frame=0.70,
        parts=[
            dict(kind="cage", x=(-0.33, 0.33), y=(-0.32, 0.32), z=(DECK, 0.60), mat="alu_tube", t=0.025, mid=0.38),
            dict(kind="mech", x=(-0.31, 0.10), y=(-0.29, 0.29), z=(DECK, 0.58), plate="gearbox", accent="print_pink",
                 roller="print_pink", wheels="wheel_grey", core="dark", slope=0.08, rows=4, motors=5, top_rollers=3),
            dict(kind="hopper", x=(0.10, 0.40), y=(-0.30, 0.30), z=(0.19, 0.52), wall="polycarb", rim="alu_tube",
                 fuel=12, heap=0.03),
            dict(kind="panel", x=(-0.26, -0.10), y=0.325, z=(0.17, 0.30), mat="white_panel"),
            dict(kind="panel", x=(-0.28, -0.06), y=-0.325, z=(0.34, 0.48), mat="print_pink"),
            dict(kind="rsl", at=(-0.29, 0.27, 0.62)),
        ]),
    "2935": dict(
        seen="36 photos, 2026oncmp2, 2026onnob and 2026ontor",
        look="a net hopper heaped high with fuel on the front two thirds; behind it a dark grey mechanism under a "
             "large flat black cover in a silver frame",
        frame=0.72,
        parts=[
            dict(kind="mech", x=(-0.35, -0.10), y=(-0.30, 0.30), z=(DECK, 0.50), plate="steel_dark", accent="silver",
                 wheels="wheel_grey", slope=0.0, rows=2, motors=2, belts=False),
            dict(kind="cover", x=(-0.37, -0.20), y=(-0.26, 0.26), z=(0.20, 0.52), mat="black", rim="alu_tube"),
            dict(kind="hopper", x=(-0.10, 0.37), y=(-0.33, 0.33), z=(0.18, 0.42), wall="net", rim="alu_tube",
                 flare=0.03, fuel=40, heap=0.14),
            dict(kind="rsl", at=(-0.31, -0.27, 0.53)),
        ]),
    "610": dict(
        seen="16 photos, 2026onnob and 2026onwat",
        look="low and wide: dark mechanism with silver shafts and black rollers across the whole base, fuel riding "
             "on top; a clear panel with a white card at one end; a bright red light at one corner",
        frame=0.72,
        parts=[
            dict(kind="cage", x=(-0.34, 0.34), y=(-0.34, 0.34), z=(DECK, 0.38), mat="alu_tube", t=0.022),
            dict(kind="mech", x=(-0.32, 0.32), y=(-0.31, 0.31), z=(DECK, 0.33), plate="black", accent="silver",
                 roller="belt", wheels="wheel_grey", slope=0.0, rows=2, motors=4, top_rollers=5),
            dict(kind="fuel", x=(-0.28, 0.28), y=(-0.29, 0.29), z=0.29, n=9),
            dict(kind="panel", x=(-0.345, -0.345), y=(-0.30, 0.30), z=(0.20, 0.46), mat="polycarb", across=True),
            dict(kind="panel", x=(-0.350, -0.350), y=(0.04, 0.24), z=(0.24, 0.40), mat="white_panel", across=True),
            dict(kind="light", at=(0.33, -0.30, 0.24), mat="led_red"),
            dict(kind="rsl", at=(0.28, 0.28, 0.41)),
        ]),
}


# ---- shapes ------------------------------------------------------------------------------------------------------------

class Kit(Bag):
    """The venue's mesh bag with the shapes a robot needs."""

    def cyl(self, mat, p0, p1, r, n=10):
        self.tube(mat, [p0, p1], [r, r], n=n)

    def bar(self, mat, p0, p1, w, h=None):
        """A rectangular tube between two points: w across, h the other way (up, for a level bar)."""
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        t = (p1 - p0) / np.linalg.norm(p1 - p0)
        side = np.cross([0, 0, 1.0], t)
        side = np.array([1.0, 0, 0]) if np.linalg.norm(side) < 1e-6 else side / np.linalg.norm(side)
        up = np.cross(t, side)
        h = w if h is None else h
        ring = [side * a * w / 2 + up * b * h / 2 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        self.add(mat, [p0 + q for q in ring] + [p1 + q for q in ring],
                 [[3, 2, 1, 0], [4, 5, 6, 7]] + [[i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i] for i in range(4)])

    def extrude(self, mat, poly, vec):
        """A flat polygon (corner points in order) pushed along vec into a solid."""
        poly = np.asarray(poly, float)
        n = len(poly)
        self.add(mat, np.vstack([poly, poly + np.asarray(vec, float)]),
                 [list(range(n))[::-1], list(range(n, 2 * n))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)])

    def sheet(self, mat, pts):
        self.add(mat, pts, [list(range(len(pts)))])

    def arc(self, mat, cx, cz, R, a0, a1, y0, y1, n=8):
        """A curved sheet about a line along y: angles in degrees from +x toward +z."""
        a = np.radians(np.linspace(a0, a1, n + 1))
        v = [(cx + R * np.cos(q), y, cz + R * np.sin(q)) for q in a for y in (y0, y1)]
        self.add(mat, v, [[2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2] for i in range(n)])

    def wire(self, mat, p0, p1, sag, r=0.004):
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        s = np.linspace(0, 1, 5)
        pts = p0 + np.outer(s, p1 - p0) - np.outer(4 * s * (1 - s) * sag, [0, 0, 1.0])
        self.tube(mat, pts, [r] * 5, n=5)

    def parts(self):
        return [dict(kind="mesh", verts=self.v[m], faces=self.f[m], mat=m) for m in self.v if self.f[m]]


def _heap(bounds, z0, n, rng, r, z_cap=None, tries=7):
    """n balls dropped one at a time into a box whose sides may lean: each takes the lowest of a few random spots,
    resting on the floor or on the balls already there. bounds(z) -> (x0, x1, y0, y1) at that height."""
    P = np.zeros((0, 3))
    for _ in range(n):
        best = None
        for _ in range(tries):
            x0, x1, y0, y1 = bounds(z0 + 4 * r)
            x, y = rng.uniform(x0 + r, max(x1 - r, x0 + r + 1e-6)), rng.uniform(y0 + r, max(y1 - r, y0 + r + 1e-6))
            z = z0 + r
            if len(P):
                d2 = (P[:, 0] - x) ** 2 + (P[:, 1] - y) ** 2
                near = d2 < (2 * r) ** 2
                if near.any():
                    z = max(z, float((P[near, 2] + np.sqrt((2 * r) ** 2 - d2[near])).max()))
            bx0, bx1, by0, by1 = bounds(z)
            if not (bx0 + r * 0.9 <= x <= bx1 - r * 0.9 and by0 + r * 0.9 <= y <= by1 - r * 0.9):
                continue
            if best is None or z < best[2]:
                best = (x, y, z)
        if best is None or (z_cap is not None and best[2] > z_cap):
            continue
        P = np.vstack([P, best])
    return [dict(kind="ball", loc=[float(v) for v in p], r=r, mat="fuel") for p in P]


def _roller(k, mat, p0, p1, r, wheels=None, wheel_r=None, n=None):
    """A shaft or roller across the robot, with wheels threaded on it."""
    k.cyl(mat, p0, p1, r)
    if wheels:
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        L = np.linalg.norm(p1 - p0)
        d = (p1 - p0) / L
        n = n or max(int(L / 0.10), 2)
        for s in (np.arange(n) + 0.5) / n:
            c = p0 + d * L * s
            k.cyl(wheels, c - d * 0.014, c + d * 0.014, wheel_r or r + 0.018, n=12)


def _motor(k, c, axis, L=0.085, r=0.03, cap="gearbox"):
    """A drive motor: a black can with a bright end plate."""
    c, a = np.asarray(c, float), np.asarray(axis, float)
    k.cyl("motor", c, c + a * L, r)
    k.cyl(cap, c - a * 0.012, c, r * 1.05)


def _bumper(k, frame, mat):
    """One padded bumper all the way round: a rounded section swept round a square with rounded corners."""
    hc, rc = frame / 2 + BUMPER_T / 2, BUMPER_T / 2 + 0.012
    path = []                                           # (point on the centre line, outward direction)
    for i, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for a in np.radians(np.linspace(0, 90, 5)) + i * np.pi / 2:
            n = np.array([np.cos(a), np.sin(a)])
            path.append((np.array([sx, sy]) * (hc - rc) + n * rc, n))
    a, h, cr = BUMPER_T / 2, BUMPER_H / 2, 0.028
    prof = []
    for i, (sa, sb) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for q in np.radians(np.linspace(0, 90, 4)) + i * np.pi / 2:
            prof.append((sa * (a - cr) + cr * np.cos(q), sb * (h - cr) + cr * np.sin(q)))
    m, zc = len(prof), BUMPER_Z0 + BUMPER_H / 2
    v = [(p[0] + n[0] * u, p[1] + n[1] * u, zc + w) for p, n in path for u, w in prof]
    N = len(path)
    k.add(mat, v, [[i * m + j, ((i + 1) % N) * m + j, ((i + 1) % N) * m + (j + 1) % m, i * m + (j + 1) % m]
                   for i in range(N) for j in range(m)])


def _base(k, frame, rng, accent):
    """The drive base: frame rails, belly pan, four swerve modules with their motors, battery, boards, wires."""
    h = frame / 2
    for s in (-1, 1):
        k.bar("alu_tube", (-h, s * (h - 0.0125), 0.085), (h, s * (h - 0.0125), 0.085), 0.025, 0.05)
        k.bar("alu_tube", (s * (h - 0.0125), -h, 0.085), (s * (h - 0.0125), h, 0.085), 0.025, 0.05)
    k.box("dark", 0, 0, 0.055, frame - 0.05, frame - 0.05, 0.008)                     # belly pan
    a = h - 0.075
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = sx * a, sy * a
            k.box("black", cx, cy, 0.06, 0.125, 0.125, DECK - 0.06)                   # module body
            yaw = rng.uniform(0, np.pi)
            d = np.array([-np.sin(yaw), np.cos(yaw), 0]) * 0.02
            k.cyl("tyre", np.array([cx, cy, 0.05]) - d, np.array([cx, cy, 0.05]) + d, 0.05, n=12)
            _motor(k, (cx - sx * 0.028, cy - sy * 0.005, DECK), (0, 0, 1), L=0.075, r=0.03, cap=accent)
            _motor(k, (cx + sx * 0.012, cy - sy * 0.045, DECK), (0, 0, 1), L=0.055, r=0.022)
    bx, by = rng.uniform(-0.08, 0.08), rng.uniform(-0.10, 0.10)
    k.box("battery", bx, by, 0.065, 0.18, 0.076, 0.085)
    k.box("board_red", bx + 0.02, by, 0.150, 0.05, 0.03, 0.006)                       # its connector
    k.box("board_red", bx - 0.01, by + 0.17 * rng.choice([-1, 1]), 0.065, 0.19, 0.12, 0.035)
    k.box("board_grey", bx + rng.uniform(-0.15, 0.15), by - 0.16, 0.065, 0.14, 0.13, 0.03)
    for i in range(6):
        p0 = (rng.uniform(-a, a), rng.uniform(-a, a), 0.10)
        p1 = (rng.uniform(-a, a), rng.uniform(-a, a), 0.10)
        k.wire(WIRES[i % len(WIRES)], p0, p1, sag=0.03, r=0.0035)


def _cage(k, x, y, z, mat, t, mid=None):
    for cx in x:
        for cy in y:
            k.bar(mat, (cx, cy, z[0]), (cx, cy, z[1]), t)
    for zz in [z[1]] + ([mid] if mid else []):
        for cy in y:
            k.bar(mat, (x[0], cy, zz), (x[1], cy, zz), t)
        for cx in x:
            k.bar(mat, (cx, y[0], zz), (cx, y[1], zz), t)


def _walls(k, x, y, z, mat, lid=False, floor=False, flare=0.0):
    """Four sheet walls, leaning outward by flare at the top. Returns the eight corners (bottom four, top four)."""
    f = np.broadcast_to(np.asarray(flare, float), (4,))            # -x, +x, -y, +y
    lo = [(x[0], y[0], z[0]), (x[1], y[0], z[0]), (x[1], y[1], z[0]), (x[0], y[1], z[0])]
    hi = [(x[0] - f[0], y[0] - f[2], z[1]), (x[1] + f[1], y[0] - f[2], z[1]),
          (x[1] + f[1], y[1] + f[3], z[1]), (x[0] - f[0], y[1] + f[3], z[1])]
    for i in range(4):
        j = (i + 1) % 4
        k.sheet(mat, [lo[i], lo[j], hi[j], hi[i]])
    if lid:
        k.sheet(mat, hi)
    if floor:
        k.sheet(mat, lo[::-1])
    return lo, hi


def _clutter(k, rng, x, y, z, n, accent="gearbox"):
    """Loose detail standing on a surface: motors, gearboxes, small boards and the wires between them."""
    pts = []
    for i in range(n):
        cx, cy = rng.uniform(*x), rng.uniform(*y)
        what = rng.integers(4)
        if what == 0:
            ax = [(1, 0, 0), (0, 1, 0), (0, 0, 1)][int(rng.integers(3))]
            _motor(k, (cx, cy, z + (0.0 if ax[2] else 0.03)), ax, L=rng.uniform(0.06, 0.09), cap=accent)
        elif what == 1:
            k.box("gearbox", cx, cy, z, rng.uniform(0.04, 0.08), rng.uniform(0.04, 0.08), rng.uniform(0.03, 0.07), rng.uniform(0, 1.5))
        elif what == 2:
            k.box(str(rng.choice(["board_grey", "board_red", "black", "white_panel"])), cx, cy, z,
                  rng.uniform(0.05, 0.11), rng.uniform(0.04, 0.08), 0.02, rng.uniform(0, 1.5))
        pts.append((cx, cy, z + 0.03))
    for i in range(len(pts) - 1):
        k.wire(WIRES[i % len(WIRES)], pts[i], pts[i + 1], sag=-rng.uniform(0.0, 0.03))


def _mech(k, s, rng, ball_r):
    """A mechanism tower: two side plates with a sloped top, a dark core, shafts with rollers and wheels across the
    front and the top, a belt on pulleys outside each plate, motors and wires on top."""
    (x0, x1), (y0, y1), (z0, z1) = s["x"], s["y"], s["z"]
    slope = min(s.get("slope", 0.0), (z1 - z0) * 0.5)
    zf, xm = z1 - slope, x0 + (x1 - x0) * 0.45
    side = [(x0, z0), (x1, z0), (x1, zf)] + ([(xm, z1)] if slope > 0 else []) + [(x0, z1)]
    t = 0.006
    for yy in (y0, y1 - t):
        k.extrude(s["plate"], [(px, yy, pz) for px, pz in side], (0, t, 0))
    top = lambda px: z1 if px <= xm or slope == 0 else z1 - slope * (px - xm) / (x1 - xm)             # noqa: E731
    core = [(x0 + 0.02, z0), (x1 - 0.03, z0), (x1 - 0.03, top(x1 - 0.03) - 0.05)] \
        + ([(xm, z1 - 0.05)] if slope > 0 else []) + [(x0 + 0.02, z1 - 0.05)]
    k.extrude(s.get("core", "dark"), [(px, y0 + 0.03, pz) for px, pz in core], (0, (y1 - y0) - 0.06, 0))
    for cx, cz in ((x0 + 0.012, z1 - 0.012), (x1 - 0.012, zf - 0.012), (x0 + 0.012, z0 + 0.05)):       # cross tubes
        k.bar("alu_tube", (cx, y0, cz), (cx, y1, cz), 0.025)
    roller, wheels, accent = s.get("roller", s["accent"]), s.get("wheels"), s["accent"]
    rows = s.get("rows", 3)
    for i, zz in enumerate(np.linspace(z0 + 0.07, zf - 0.06, rows)):                                    # front face
        _roller(k, roller if i % 2 == 0 else "silver", (x1 - 0.012, y0 + 0.012, zz), (x1 - 0.012, y1 - 0.012, zz),
                0.019 if i % 2 else 0.024, wheels if i % 2 == 0 else None)
    for px in np.linspace(x0 + 0.07, x1 - 0.08, s.get("top_rollers", 2)):                               # top
        _roller(k, "silver", (px, y0 + 0.012, top(px) - 0.025), (px, y1 - 0.012, top(px) - 0.025), 0.012, wheels, wheel_r=0.038)
    xb_ = x0 - 0.004                                           # the back: a board, a gearbox, a shaft and wires
    k.box(str(rng.choice(["board_grey", "black", "white_panel", "gearbox"])), xb_, rng.uniform(y0 + 0.12, y1 - 0.12),
          z0 + (z1 - z0) * rng.uniform(0.25, 0.5), 0.012, rng.uniform(0.10, 0.18), rng.uniform(0.07, 0.12))
    k.box("gearbox", xb_ - 0.02, rng.uniform(y0 + 0.08, y1 - 0.08), z0 + 0.03, 0.05, 0.09, 0.07)
    _roller(k, "silver", (xb_ - 0.012, y0 + 0.012, z1 - 0.10), (xb_ - 0.012, y1 - 0.012, z1 - 0.10), 0.012,
            wheels, wheel_r=0.03, n=3)
    _motor(k, (xb_, rng.uniform(y0 + 0.06, y1 - 0.06), z0 + (z1 - z0) * 0.62), (-1, 0, 0), L=0.06, cap=accent if accent != "silver" else "gearbox")
    for i in range(3):
        k.wire(WIRES[i + 1], (xb_ - 0.006, rng.uniform(y0 + 0.04, y1 - 0.04), rng.uniform(z0 + 0.04, z1 - 0.06)),
               (xb_ - 0.006, rng.uniform(y0 + 0.04, y1 - 0.04), rng.uniform(z0 + 0.04, z1 - 0.06)), sag=rng.uniform(0.01, 0.05))
    if s.get("fuel_face"):                                    # fuel standing in the tower, seen between the rollers
        zs_ = np.linspace(z0 + 0.10, zf - 0.09, 3)
        for zz in zs_:
            for yy in np.linspace(y0 + 0.07, y1 - 0.07, max(s["fuel_face"] // 3, 2)):
                k.ball("fuel", (x1 - 0.045, yy + rng.uniform(-0.01, 0.01), zz + rng.uniform(-0.02, 0.02)), ball_r, seg=10, rings=6)
    if s.get("belts", True):
        for yy, out in ((y0, -1), (y1, 1)):
            ya = yy + out * 0.014
            pa, pb = np.array([x0 + 0.07, ya, z0 + 0.08]), np.array([xm if slope > 0 else x1 - 0.08, ya, z1 - 0.07])
            d = (pb - pa) / np.linalg.norm(pb - pa)
            nrm = np.array([-d[2], 0, d[0]])
            for c, r in ((pa, 0.032), (pb, 0.026)):
                k.cyl("gearbox", c - [0, 0.008, 0], c + [0, 0.008, 0], r, n=12)
            for sg in (-1, 1):
                k.bar(accent if accent != "silver" else "belt", pa + sg * nrm * 0.030, pb + sg * nrm * 0.025, 0.012, 0.006)
    n_m = s.get("motors", 2)
    for i in range(n_m):                                      # motors lying across the top, and one low on each side
        px = x0 + (x1 - x0) * (i + 0.5) / n_m * 0.8 + 0.03
        sgn = 1 if i % 2 else -1
        _motor(k, (px, sgn * 0.02 + (y0 + y1) / 2, top(px) - 0.045 + 0.03), (0, sgn, 0), L=min(0.085, (y1 - y0) / 2 - 0.05),
               cap=accent if accent != "silver" else "gearbox")
        k.box("gearbox", px, (y0 + y1) / 2, top(px) - 0.05, 0.05, 0.06, 0.05)
    pts = [(rng.uniform(x0 + 0.04, x1 - 0.06), rng.uniform(y0 + 0.04, y1 - 0.04)) for _ in range(5)]
    for i in range(4):
        (ax, ay), (bx, by) = pts[i], pts[i + 1]
        k.wire(WIRES[i], (ax, ay, top(ax) - 0.04), (bx, by, top(bx) - 0.04), sag=-rng.uniform(0.005, 0.03))


def _shooter(k, s, rng):
    """Two plates carrying a row of launch wheels under a curved hood, with a motor on each side."""
    (x0, x1), (y0, y1), (z0, z1) = s["x"], s["y"], s["z"]
    xc, R = (x0 + x1) / 2, 0.05
    zc = z1 - R - 0.045
    side = [(x0, z0), (x1, z0), (x1, zc - 0.02), (xc + 0.03, z1 - 0.02), (x0, z1 - 0.02)]
    for yy in (y0, y1 - 0.006):
        k.extrude(s["plate"], [(px, yy, pz) for px, pz in side], (0, 0.006, 0))
    _roller(k, "silver", (xc, y0, zc), (xc, y1, zc), 0.012, s["wheels"], wheel_r=R, n=max(int((y1 - y0) / 0.075), 3))
    _roller(k, "silver", (x1 - 0.03, y0, z0 + 0.09), (x1 - 0.03, y1, z0 + 0.09), 0.02, s["wheels"])
    k.arc(s["hood"], xc, zc, R + 0.04, 25, 185, y0 + 0.006, y1 - 0.006)
    for yy, sg in ((y0, -1), (y1, 1)):
        _motor(k, (xc, yy - sg * 0.006, zc), (0, -sg, 0), L=0.08)
    k.box("dark", xc, (y0 + y1) / 2, z0, (x1 - x0) - 0.04, (y1 - y0) - 0.03, (zc - R) - z0 - 0.01)
    k.bar("alu_tube", (x0 + 0.012, y0, z1 - 0.035), (x0 + 0.012, y1, z1 - 0.035), 0.025)


def _intake(k, s, frame):
    """An intake over one bumper: two arms out past it, a wheeled roller at the end and a second behind, a clear guard."""
    sx, (y0, y1), zr = s.get("side", 1), s["y"], s["z"]
    xe = sx * (frame / 2 + BUMPER_T + s.get("reach", 0.10))
    xb = sx * (frame / 2 - 0.10)
    for yy in (y0, y1):
        k.bar(s.get("arm", "alu_tube"), (xb, yy, DECK + 0.05), (xe, yy, zr), 0.008, 0.05)
    _roller(k, s.get("roller", "silver"), (xe, y0, zr), (xe, y1, zr), 0.014, s.get("wheels", "wheel_green"), wheel_r=0.036)
    xm_ = xe - sx * 0.10
    zm = zr + (DECK + 0.05 - zr) * 0.10 / abs(xe - xb) + 0.045
    _roller(k, "belt", (xm_, y0, zm), (xm_, y1, zm), 0.022)
    k.sheet(s.get("guard", "polycarb"), [(xb, y0, DECK + 0.10), (xb, y1, DECK + 0.10), (xe, y1, zr + 0.045), (xe, y0, zr + 0.045)])


def _superstructure(k, s, rng, ball_r, frame, z_cap):
    """One profile entry into the bag; returns the loose fuel it carries."""
    kind, balls = s["kind"], []
    if kind == "mech":
        _mech(k, s, rng, ball_r)
    elif kind == "shooter":
        _shooter(k, s, rng)
    elif kind == "intake":
        _intake(k, s, frame)
    elif kind == "hopper":
        x, y, z = s["x"], s["y"], s["z"]
        lo, hi = _walls(k, x, y, z, s["wall"], lid=s.get("lid", False), floor=True, flare=s.get("flare", 0.0))
        if s.get("rim"):
            for i in range(4):
                k.bar(s["rim"], lo[i], hi[i], 0.02)
                k.bar(s["rim"], hi[i], hi[(i + 1) % 4], 0.02)
        fl = s.get("flare", 0.0)

        def bounds(zz, x=x, y=y, z=z, fl=fl):
            u = float(np.clip((zz - z[0]) / (z[1] - z[0]), 0, 1.6)) * fl
            return x[0] - u + 0.008, x[1] + u - 0.008, y[0] - u + 0.008, y[1] + u - 0.008
        top = z[1] - 1.3 * ball_r if s.get("lid") else z[1] + s.get("heap", 0.0)
        balls += _heap(bounds, z[0], s["fuel"], rng, ball_r, z_cap=min(top, z_cap) if z_cap else top)
        for i in range(s.get("labels", 0)):                                   # white labels on the outside
            j = int(rng.integers(4))
            a, b, c, d = (np.array(p) for p in (lo[j], lo[(j + 1) % 4], hi[(j + 1) % 4], hi[j]))
            u0, v0 = rng.uniform(0.1, 0.6), rng.uniform(0.25, 0.6)
            u1, v1 = u0 + rng.uniform(0.15, 0.3), v0 + rng.uniform(0.12, 0.22)
            P = lambda u, v, a=a, b=b, c=c, d=d: (a + (b - a) * u) * (1 - v) + (d + (c - d) * u) * v   # noqa: E731
            nrm = np.cross(b - a, d - a)
            nrm = nrm / np.linalg.norm(nrm) * 0.004
            k.sheet("white_panel", [P(u0, v0) + nrm, P(u1, v0) + nrm, P(u1, v1) + nrm, P(u0, v1) + nrm])
    elif kind == "cage":
        _cage(k, s["x"], s["y"], s["z"], s["mat"], s["t"], s.get("mid"))
    elif kind == "walls":
        _walls(k, s["x"], s["y"], s["z"], s["mat"])
    elif kind == "panel":
        if s.get("across"):                                     # standing across the robot, at x
            y, z = s["y"], s["z"]
            k.box(s["mat"], s["x"][0], (y[0] + y[1]) / 2, z[0], 0.006, y[1] - y[0], z[1] - z[0])
        else:                                                   # standing along one side, at y
            x, z = s["x"], s["z"]
            k.box(s["mat"], (x[0] + x[1]) / 2, s["y"], z[0], x[1] - x[0], 0.006, z[1] - z[0])
    elif kind == "panel_flat":
        x, y = s["x"], s["y"]
        k.box(s["mat"], (x[0] + x[1]) / 2, (y[0] + y[1]) / 2, s["z"] - 0.004, x[1] - x[0], y[1] - y[0], 0.008)
    elif kind == "cover":                                       # a flat cover leaning back, in a frame
        (x0, x1), (y0, y1), (z0, z1) = s["x"], s["y"], s["z"]
        c = [(x0, y0, z0), (x0, y1, z0), (x1, y1, z1), (x1, y0, z1)]
        nrm = np.cross(np.subtract(c[1], c[0]), np.subtract(c[3], c[0]))
        k.extrude(s["mat"], c, nrm / np.linalg.norm(nrm) * 0.012)
        if s.get("rim"):
            for i in range(4):
                k.bar(s["rim"], c[i], c[(i + 1) % 4], 0.022)
    elif kind == "turret":
        (cx, cy), z = s["at"], s["z"]
        k.cyl(s["mat"], (cx, cy, z[0]), (cx, cy, z[0] + 0.05), s["r"], n=16)
        k.cyl("gearbox", (cx, cy, z[0] + 0.05), (cx, cy, z[0] + 0.062), s["r"] * 0.92, n=16)
        w = s["r"] * 0.75
        _shooter(k, dict(x=(cx - 0.09, cx + 0.09), y=(cy - w, cy + w), z=(z[0] + 0.06, z[1]), plate=s["mat"],
                         wheels=s.get("wheels", "wheel_grey"), hood=s.get("hood", "black")), rng)
    elif kind == "roller":
        k.cyl(s["mat"], s["p0"], s["p1"], s["r"])
    elif kind == "strip":
        k.bar(s["mat"], s["p0"], s["p1"], 0.012)
    elif kind == "light":
        x, y, z = s["at"]
        k.box(s["mat"], x, y, z - 0.02, 0.04, 0.04, 0.04)
    elif kind == "rsl":                                         # the orange signal light, on a short post
        x, y, z = s["at"]
        k.cyl("black", (x, y, z - 0.07), (x, y, z - 0.035), 0.012, n=6)
        k.cyl("rsl", (x, y, z - 0.035), (x, y, z), 0.021, n=10)
    elif kind == "clutter":
        _clutter(k, rng, s["x"], s["y"], s["z"], s["n"])
    elif kind == "fuel":
        x, y = s["x"], s["y"]
        balls += _heap(lambda zz: (x[0], x[1], y[0], y[1]), s["z"], s["n"], rng, ball_r, z_cap=z_cap, tries=10)
    return balls


def _generic(rng):
    """A robot for a team with no photos, put together from the kit: a mechanism tower on one part of the base, a
    hopper on the rest, often an intake over the front bumper, with sizes and colours drawn at random."""
    frame = float(rng.uniform(0.66, 0.74))
    h = frame / 2 - 0.02
    accent, wheels = str(rng.choice(ACCENTS)), str(rng.choice(WHEELS))
    plate = str(rng.choice(["black", "black", "gearbox", "steel_dark", "polycarb_smoke"]))
    top = float(rng.uniform(0.40, 0.62))
    split = float(rng.uniform(-0.10, 0.06))
    wall = str(rng.choice(["polycarb", "polycarb", "net", "fabric_black", "mesh_dark"]))
    parts = []
    if rng.random() < 0.5:
        parts.append(dict(kind="cage", x=(-h, h), y=(-h, h), z=(DECK, top), mat=str(rng.choice(["alu_tube", "alu_tube", "black"])), t=0.025))
    parts.append(dict(kind="mech", x=(-h, split), y=(-h + 0.02, h - 0.02), z=(DECK, top - 0.02), plate=plate, accent=accent,
                      wheels=wheels, slope=float(rng.uniform(0.0, 0.14)), rows=int(rng.integers(2, 5)), motors=int(rng.integers(2, 5))))
    hz = float(rng.uniform(0.34, min(top + 0.02, 0.56)))
    parts.append(dict(kind="hopper", x=(split, h + float(rng.choice([0.0, 0.0, 0.08]))), y=(-h, h), z=(0.18, hz), wall=wall,
                      rim=str(rng.choice(["alu_tube", "black"])) if wall != "fabric_black" or rng.random() < 0.3 else None,
                      flare=float(rng.choice([0.0, 0.03, 0.06])), fuel=int(rng.integers(8, 30)), heap=float(rng.uniform(0.0, 0.08))))
    if rng.random() < 0.6:
        parts.append(dict(kind="intake", side=1, y=(-h + 0.03, h - 0.03), z=float(rng.uniform(0.20, 0.27)), reach=float(rng.uniform(0.06, 0.14)),
                          arm=str(rng.choice(["alu_tube", "black", "polycarb_smoke"])), wheels=wheels))
    if rng.random() < 0.4:
        side = float(rng.choice([-1, 1])) * (h + 0.005)
        parts.append(dict(kind="strip", p0=(-h, side, 0.30), p1=(split, side, 0.30),
                          mat=str(rng.choice(["led_pink", "led_white", "led_green", "led_red"]))))
    parts.append(dict(kind="rsl", at=(-h + 0.04, float(rng.choice([-1, 1])) * (h - 0.06), top + 0.03)))
    return dict(seen="none", look=f"from the kit, no photos: {plate} mechanism with {accent.split('_')[-1]} parts, {wall} hopper",
                frame=frame, parts=parts)


def _squeezed(spec, zs):
    """A profile entry with its heights run through zs (a robot built to fit under a trench arm)."""
    out = dict(spec)
    if "z" in out:
        out["z"] = tuple(zs(v) for v in out["z"]) if isinstance(out["z"], (tuple, list)) else zs(out["z"])
    for key in ("at", "p0", "p1"):
        if key in out and len(out[key]) == 3:
            out[key] = (out[key][0], out[key][1], zs(out[key][2]))
    for key in ("mid", "slope", "heap"):
        if out.get(key):
            out[key] = zs(DECK + out[key]) - DECK if key != "mid" else zs(out[key])
    return out


def _assemble(prof, alliance, seed, ball_r, f, z_cap):
    rng = np.random.default_rng(seed)
    zs = lambda z: DECK + (z - DECK) * f if z > DECK else z                                               # noqa: E731
    k, balls = Kit(), []
    accent = next((p["accent"] for p in prof["parts"] if p.get("accent") not in (None, "silver")), "gearbox")
    _bumper(k, prof["frame"], f"bumper_{alliance}")
    _base(k, prof["frame"], rng, accent)
    for p in prof["parts"]:
        balls += _superstructure(k, _squeezed(p, zs) if f < 1 else p, rng, ball_r, prof["frame"], z_cap)
    return k, balls


def build(team, alliance, rng, ball_r, max_top=None, *, frame_m=None):
    """The robot as the job's part list: one mesh per surface, the loose fuel, and the bumper numbers."""
    prof = PROFILES.get(str(team)) or _generic(rng)
    if frame_m is not None:
        if not .52 <= frame_m <= .80:
            raise ValueError("Expected a square chassis width in metres, without bumpers")
        prof = dict(prof, frame=frame_m)
    frame = prof["frame"]
    outer = frame + 2 * BUMPER_T
    seed = int(rng.integers(2 ** 31))

    def top_of(k, balls):
        return max([max(v[2] for v in vs) for vs in k.v.values()] + [b["loc"][2] + b["r"] for b in balls])
    k, balls = _assemble(prof, alliance, seed, ball_r, 1.0, None)
    if max_top is not None and top_of(k, balls) > max_top:
        f = (max_top - 0.015 - DECK) / (top_of(k, balls) - DECK)
        k, balls = _assemble(prof, alliance, seed, ball_r, f, max_top - ball_r)
    parts = k.parts() + balls

    h_num = 0.105
    zc = BUMPER_Z0 + BUMPER_H / 2
    for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        n = np.array([nx, ny, 0.0])
        right = np.cross(-n, [0, 0, 1.0])
        M = np.eye(4)
        M[:3, 0], M[:3, 1], M[:3, 2] = right, [0, 0, 1], n
        M[:3, 3] = n * (outer / 2 + 0.002) + [0, 0, zc]
        parts.append(dict(kind="text", body=str(team), height=h_num, matrix=M.tolist(), mat="bumper_number", bold=0.0035))

    # extent for the amodal truth box: the corners of every part's bounding box
    los, his = [], []
    for p in parts:
        if p["kind"] == "ball":
            c = np.array(p["loc"])
            los.append(c - p["r"])
            his.append(c + p["r"])
        elif p["kind"] == "mesh":
            V = np.array(p["verts"])
            los.append(V.min(0))
            his.append(V.max(0))
    lo, hi = np.min(los, 0), np.max(his, 0)
    box8 = [[float(x), float(y), float(z)] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return dict(team=str(team), alliance=alliance, frame=frame, outer=outer, top=float(hi[2]), parts=parts, corners=box8,
                look=prof["look"], photos=prof["seen"])


# ---- a quick look without a render -----------------------------------------------------------------------------------

def preview(robot, materials, az_deg, size=380, el_deg=27.0, dist=3.2):
    """The robot flat-shaded from one side at about the field camera's height: for shaping parts, not for the look."""
    import cv_render as CVR
    k = Kit()
    for p in robot["parts"]:
        if p["kind"] == "mesh":
            k.add(p["mat"], p["verts"], p["faces"])
        elif p["kind"] == "ball":
            k.ball(p["mat"], p["loc"], p["r"], seg=10, rings=6)
    az, el = np.radians(az_deg), np.radians(el_deg)
    eye = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)]) * dist + [0, 0, 0.25]
    fwd = (np.array([0, 0, 0.25]) - eye) / dist
    right = np.cross(fwd, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    foc = size * 2.6
    light = np.array([0.3, 0.4, 1.0]) / np.linalg.norm([0.3, 0.4, 1.0])
    tone = lambda c, g=1.5: tuple(int(v) for v in (np.clip(np.asarray(c, float) * g, 0, 1) ** (1 / 2.2) * 255)[::-1])   # noqa: E731
    cv = CVR.Canvas(size, size, (92, 92, 92))
    clear = []
    for mat in k.v:
        spec = materials.get(mat, {})
        P = np.array(k.v[mat], float)
        X = P - eye
        zc = X @ fwd
        uv = np.c_[X @ right, X @ down] / zc[:, None] * foc + size / 2
        col = np.array(spec.get("color", (0.8, 0.8, 0.8)), float)
        for f in k.f[mat]:
            n = np.cross(P[f[1]] - P[f[0]], P[f[2]] - P[f[0]])
            ln = np.linalg.norm(n)
            shade = 0.45 + 0.55 * abs(n @ light) / ln if ln > 0 else 1.0
            c = tone(col * shade, 4.0 if spec.get("emission") else 1.5)
            if spec.get("alpha", 1.0) < 1.0 or spec.get("net"):
                clear.append((uv[f], zc[f], c, spec.get("alpha", 0.5)))
            else:
                cv.poly(uv[f], zc[f], c, (0, 0, 0))
    solid = cv.img.copy()
    for uv, z, c, al in sorted(clear, key=lambda q: -q[1].mean()):            # clear sheets, far to near, blended
        before = cv.img.copy()
        iz = cv.invz.copy()
        cv.poly(uv, z, c, (1, 1, 1))
        drawn = (cv.img != before).any(2)
        cv.img[drawn] = (before[drawn] * (1 - al) + np.array(c) * al).astype(np.uint8)
        cv.invz = iz
    del solid
    return cv.img


def main():
    import argparse
    import cv2
    import field_model as FM
    ap = argparse.ArgumentParser()
    ap.add_argument("--teams", required=True, help="comma-separated team numbers")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--low", action="store_true", help="also build each robot to fit under a trench arm")
    a = ap.parse_args()
    mats = {**FM.MATERIALS, **MATERIALS}
    rows = []
    for i, team in enumerate(a.teams.split(",")):
        al = "red" if i % 2 == 0 else "blue"
        r = build(team, al, np.random.default_rng([a.seed, int(team)]), 0.075)
        tiles = [preview(r, mats, az) for az in (35, 155, 275)]
        if a.low:
            lowr = build(team, al, np.random.default_rng([a.seed, int(team)]), 0.075, max_top=FM.TRENCH_OPEN_H - 0.04)
            tiles.append(preview(lowr, mats, 35))
        row = np.hstack(tiles)
        faces = sum(len(p["faces"]) for p in r["parts"] if p["kind"] == "mesh")
        cv2.putText(row, f"{team}: {len(r['parts'])} objects, {faces} faces, top {r['top'] / IN:.0f} in", (8, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        print(f"{team}: {len(r['parts'])} objects, {faces} faces, top {r['top'] / IN:.1f} in; {r['look']}")
        rows.append(row)
    cv2.imwrite(a.out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
