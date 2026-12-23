"""What stands around the field: floor, scoring table, chairs, barriers, boards, stands, and the people.

Two venues, each laid out by Claude from one real picture of that event's field camera (positions read off the
picture through the fitted camera, so they are estimates to about a foot, not a survey):

    arena   the Ontario championship, Technology division (data/out/2026oncmp2_qm27/reference_prematch.png): a
            concrete arena floor, the scoring table on the far side with a row of seated people behind it, drive teams
            behind both alliance walls, field staff and a broadcast camera at the near rail, a cable ramp, a black
            drape barrier with chairs on both sides, a row of sponsor boards nearest the camera, and tiered stands
            with a seated crowd beyond the far side.
    gym     the Waterloo district event (images/real_prematch_median.jpg): a wooden gym floor, the scoring table,
            pulled-out bleachers with a crowd on the far side, people standing round the field.

    build(venue, seed, tex_dir) -> list of job["static"] entries (role "venue")

The people come from people.py (lofted figures in random heights, builds, clothes and postures). Those near the
field move when the job gives the render frames' times (build(..., clock=...)); the far crowd is still.
The arena also has the hall the broadcast's bottom cameras look into (hall(): ceiling, lights, walls, tiered seats),
drawn in those views only. Everything is merged into one mesh per surface, so a venue adds about
forty objects to the scene however many people it holds; each mesh asks the renderer for an instance of its own
("instance": True) so that Cycles builds its search structure once and not on every frame.

The boards' print is made here (plain blocks and bars): no sponsor's or FIRST's artwork is used.

    uv run --no-sync python experiments/synthetic/venue.py --match 2026oncmp2_qm27 --venue arena --out preview.jpg

draws a flat-shaded preview of the venue through the match's fitted camera under the real picture, for placing
things without a render.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

import field_model as FM
import people as PP
from people import HAIR, PANTS, SHIRTS, SKIN, Frame, look, person  # noqa: F401  (the figures themselves)

L, W, CX, CY = FM.L, FM.W, FM.CX, FM.CY
V = "venue"

MATERIALS = {
    **PP.MATERIALS,
    "concrete": dict(color=(0.27, 0.27, 0.28), rough=0.32),             # sealed arena floor: it shows the lights
    "rubber_mat": dict(color=(0.035, 0.035, 0.04), rough=0.8),
    "floor_board": dict(color=(0.72, 0.72, 0.70), rough=0.5),            # light boards laid on the floor by the rail
    "ramp_orange": dict(color=(0.85, 0.20, 0.03), rough=0.5),
    "tape_blue_floor": dict(color=(0.05, 0.25, 0.65), rough=0.5),
    "drape": dict(color=(0.004, 0.004, 0.005), rough=0.95, alpha=0.82),          # mesh scrim: chairs show through it
    "chair_white": dict(color=(0.78, 0.78, 0.76), rough=0.4),
    "chair_dark": dict(color=(0.03, 0.03, 0.035), rough=0.5),
    "skirt": dict(color=(0.008, 0.008, 0.010), rough=0.9),
    "tabletop": dict(color=(0.55, 0.55, 0.57), rough=0.5),
    "device_dark": dict(color=(0.02, 0.02, 0.025), rough=0.35),
    "device_grey": dict(color=(0.30, 0.30, 0.32), rough=0.4),
    "paper": dict(color=(0.85, 0.85, 0.82), rough=0.7),
    "screen": dict(color=(0.35, 0.55, 0.85), rough=0.3, emission=6.0),
    "cone": dict(color=(0.90, 0.25, 0.02), rough=0.5),
    "steel_rail": dict(color=(0.55, 0.55, 0.57), rough=0.35, metallic=0.9),
    "riser": dict(color=(0.03, 0.03, 0.035), rough=0.8),
    "seat_dark": dict(color=(0.02, 0.03, 0.06), rough=0.6),
    "bleacher": dict(color=(0.015, 0.015, 0.018), rough=0.6),
    "board_edge": dict(color=(0.75, 0.75, 0.75), rough=0.5),
    "cart_red": dict(color=(0.50, 0.03, 0.03), rough=0.4),
    "cart_grey": dict(color=(0.18, 0.18, 0.19), rough=0.5),
    "tripod": dict(color=(0.015, 0.015, 0.018), rough=0.45),
    "banner_orange": dict(color=(0.85, 0.30, 0.03), rough=0.6),
}
# The crowd beyond the field's own lights is dim on the broadcast; the scene's lights are broad and would light it
# like the field, so its figures get darkened copies of the surfaces (far_<name>).
MATERIALS.update({
    # the hall the bottom cameras look into. Its surfaces glow by themselves (the scene's lights are the field's, and
    # these surfaces neither light nor shade anything): at the scene's exposure of -5 stops a glow of 32 is full white.
    "hall_ceiling": dict(color=(0.42, 0.37, 0.16), rough=0.9, emission=11.0),
    "hall_beam": dict(color=(0.30, 0.27, 0.13), rough=0.9, emission=5.0),
    "hall_wall": dict(color=(0.20, 0.19, 0.15), rough=0.9, emission=3.0),
    "hall_back": dict(color=(0.22, 0.20, 0.13), rough=0.9, emission=4.5),
    "hall_black": dict(color=(0.004, 0.004, 0.004), rough=0.95),
    "hall_fixture": dict(color=(1.0, 0.98, 0.92), rough=0.5, emission=260.0),
    "hall_spot": dict(color=(1.0, 1.0, 1.0), rough=0.5, emission=900.0),
    "hall_banner": dict(color=(0.85, 0.85, 0.85), rough=0.8, emission=14.0),
    "hall_riser": dict(color=(0.03, 0.03, 0.035), rough=0.9, emission=0.6),
})
FAR = 0.30
MATERIALS.update({f"far_{k}": dict(color=tuple(v * FAR for v in MATERIALS[k]["color"]), rough=0.9)
                  for k in (*SHIRTS, *PANTS, *SKIN, *HAIR, "chair_white")})
SMOOTH = PP.SMOOTH + ("cone",)
SMOOTH += tuple(f"far_{k}" for k in SMOOTH)


def far(lk):
    return {k: (f"far_{v}" if isinstance(v, str) and v in MATERIALS and f"far_{v}" in MATERIALS else v) for k, v in lk.items()}


def lights(venue: str) -> list[dict]:
    """Lights the venue adds to the field's own: a row above and behind the near side, so that what faces the
    camera (the boards, chair backs, people's backs) is lit as the hall's own lighting does."""
    row = dict(arena=(19.0, 10.0, 7000.0), gym=(17.0, 11.0, 5000.0))[venue]
    return [dict(loc=[x, row[0], row[1]], size=5.0, power=row[2], color=[1.0, 0.97, 0.92]) for x in (-1.0, CX, L + 1.0)]


# ------------------------------------------------------------------------------------------------ geometry
class Bag:
    """Triangles and quads collected by surface, written out as one mesh per surface."""

    def __init__(self):
        self.v: dict[str, list] = {}
        self.f: dict[str, list] = {}
        self.extra: list[dict] = []        # whole objects that are not part of a merged mesh (lettering)
        self.figures: list = []            # people.Figure: the cast, put into the scene by objects()

    precision = 3     # decimal places in metres for packed meshes
    clock = None      # dict(bf=[render frames], t=[seconds]) while a job is being built: people with a motion then
                      # come out as moving pieces with keys; without it everyone is still, as at t = 0
    sink = None       # a list, while someone wants the cast itself (the motion preview): figures go there instead

    def add(self, mat, verts, faces):
        vs, fs = self.v.setdefault(mat, []), self.f.setdefault(mat, [])
        n = len(vs)
        vs.extend(np.round(np.asarray(verts, float), self.precision).tolist())
        fs.extend([[n + i for i in f] for f in faces])

    def box(self, mat, cx, cy, z0, sx, sy, sz, yaw=0.0):
        c, s = np.cos(yaw), np.sin(yaw)
        P = [(cx + c * x * sx - s * y * sy, cy + s * x * sx + c * y * sy, z0 + z * sz)
             for x in (-.5, .5) for y in (-.5, .5) for z in (0, 1)]
        self.add(mat, P, [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]])

    def tube(self, mat, pts, radii, n=8, ref=(1.0, 0, 0), caps=(True, True)):
        """A tube through pts; radii[i] = (across, along ref) half-widths of the oval at point i."""
        pts = np.asarray(pts, float)
        ref = np.asarray(ref, float)
        rings = []
        for i, p in enumerate(pts):
            t = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
            t = t / np.linalg.norm(t)
            r = ref if abs(t @ ref) < 0.9 else np.eye(3)[int(np.argmin(np.abs(t)))]     # the tube runs along ref: any other axis
            u = np.cross(t, r)
            u /= np.linalg.norm(u)
            w = np.cross(t, u)
            a = np.arange(n) * 2 * np.pi / n
            ru, rw = radii[i] if np.ndim(radii[i]) else (radii[i], radii[i])
            rings.append(p + np.outer(np.cos(a), u) * ru + np.outer(np.sin(a), w) * rw)
        faces = [[i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j]
                 for i in range(len(pts) - 1) for j in range(n)]
        if caps[0]:
            faces.append(list(range(n))[::-1])
        if caps[1]:
            faces.append([(len(pts) - 1) * n + j for j in range(n)])
        self.add(mat, np.vstack(rings), faces)

    def striped_tube(self, mats, pts, radii, n=12, ref=(1.0, 0, 0)):
        """The same tube with its lengthwise strips in alternating surfaces (a referee's shirt)."""
        pts = np.asarray(pts, float)
        ref = np.asarray(ref, float)
        rings = []
        for i, p in enumerate(pts):
            t = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
            t = t / np.linalg.norm(t)
            u = np.cross(t, ref)
            u /= np.linalg.norm(u)
            w = np.cross(t, u)
            a = np.arange(n) * 2 * np.pi / n
            rings.append(p + np.outer(np.cos(a), u) * radii[i][0] + np.outer(np.sin(a), w) * radii[i][1])
        for j in range(n):
            vs = [rings[i][k] for i in range(len(pts)) for k in (j, (j + 1) % n)]
            self.add(mats[j % 2], vs, [[2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2] for i in range(len(pts) - 1)])

    def ball(self, mat, c, r, seg=8, rings=5, keep=None):
        """An ellipsoid (r may be three radii); keep(point - centre) -> bool leaves out the faces it rejects."""
        r = np.broadcast_to(np.asarray(r, float), (3,))
        v, f = [[0, 0, 1.0]], []
        for i in range(1, rings):
            t = np.pi * i / rings
            v += [[np.sin(t) * np.cos(p), np.sin(t) * np.sin(p), np.cos(t)] for p in np.arange(seg) * 2 * np.pi / seg]
        v.append([0, 0, -1.0])
        f += [[0, 1 + j, 1 + (j + 1) % seg] for j in range(seg)]
        for i in range(rings - 2):
            for j in range(seg):
                a, b = 1 + i * seg + j, 1 + i * seg + (j + 1) % seg
                f.append([a, a + seg, b + seg, b])
        last, base = len(v) - 1, 1 + (rings - 2) * seg
        f += [[last, base + (j + 1) % seg, base + j] for j in range(seg)]
        P = np.array(v) * r
        if keep is not None:
            f = [q for q in f if keep(P[q].mean(0))]
        self.add(mat, P + np.asarray(c, float), f)

    def objects(self, prefix, camera_only=False, views_only=False):
        """One mesh per surface. camera_only: cameras see it, nothing else does (it neither lights nor shades).
        views_only: drawn in the broadcast's bottom views only, hidden while the field view renders."""
        movers = []
        if Bag.sink is not None:
            Bag.sink.extend(self.figures)
        else:
            for i, fig in enumerate(self.figures):
                movers += fig.emit(self, f"{prefix}_p{i}", Bag.clock, SMOOTH)
        self.figures = []
        return movers + [dict(kind="mesh", name=f"{prefix}_{m}", verts=self.v[m], faces=self.f[m], mat=m, role=V,
                     smooth=m in SMOOTH, instance=True, camera_only=camera_only, views_only=views_only) for m in self.v] + \
               [dict(e, name=f"{prefix}_{e['name']}", **(dict(camera_only=camera_only, views_only=views_only) if e["kind"] == "person" else {}))
                for e in self.extra]


# ------------------------------------------------------------------------------------------------ furniture
def chair(bag: Bag, x, y, yaw, mat="chair_white", slots=False):
    """A stacking chair: seat 0.45 m up, back to 0.82 m."""
    F = Frame(x, y, yaw)
    bag.box(mat, *F([0, 0, 0])[:2], 0.42, 0.44, 0.44, 0.03, yaw)
    if slots:
        for u in np.linspace(-.206,.206,6):
            bag.box(mat, *F([-.212,u,0])[:2],.473,.028,.027,.369,yaw)
        bag.box(mat, *F([-.209,0,0])[:2],.829,.035,.461,.041,yaw)
    else:
        bag.box(mat, *F([-0.21, 0, 0])[:2], 0.48, 0.03, 0.42, 0.34, yaw)
    for dx in (-0.20, 0.20):
        for dy in (-0.20, 0.20):
            bag.box(mat, *F([dx, dy, 0])[:2], 0.0, 0.03, 0.03, 0.42 if dx > 0 else 0.50, yaw)


def seated(bag, rng, x, y, yaw, lk=None, mat="chair_white", z=0.0, slots=False):
    chair(bag, x, y, yaw, mat, slots=slots)
    F = Frame(x, y, yaw)
    person(bag, rng, *F([-0.06, 0, 0])[:2], yaw, "sit", lk, z=z)


def table(bag: Bag, rng, x0, x1, y, depth=0.76, h=0.76, clutter=True, behind=-1):
    """A skirted table from x0 to x1 with its middle at y; the people it serves sit on the side `behind` (-1: -y)."""
    bag.box("skirt", (x0 + x1) / 2, y, 0.0, x1 - x0, depth, h)
    bag.box("tabletop", (x0 + x1) / 2, y, h, x1 - x0 + 0.02, depth + 0.02, 0.02)
    if not clutter:
        return
    x = x0 + 0.3
    while x < x1 - 0.3:
        kind = rng.choice(["monitor", "laptop", "box", "paper", "gap"], p=[.3, .25, .15, .15, .15])
        if kind == "monitor":                      # the screen faces the people behind the table; the camera sees its back
            bag.box("device_dark", x, y, h + 0.02, 0.22, 0.18, 0.02)
            bag.box("device_dark", x, y, h + 0.04, 0.04, 0.04, 0.12)
            bag.box("device_dark", x, y, h + 0.14, 0.55, 0.035, 0.33)
            bag.box("screen", x, y + behind * 0.02, h + 0.16, 0.51, 0.004, 0.29)
        elif kind == "laptop":
            bag.box("device_grey", x, y + behind * 0.1, h + 0.02, 0.33, 0.23, 0.015)
            bag.box("device_grey", x, y + behind * 0.1 - behind * 0.115, h + 0.02, 0.33, 0.012, 0.21)
            bag.box("screen", x, y + behind * 0.1 - behind * 0.105, h + 0.03, 0.30, 0.004, 0.18)
        elif kind == "box":
            bag.box(str(rng.choice(["device_dark", "device_grey", "cart_red", "paper"])), x, y + rng.uniform(-0.15, 0.15), h + 0.02,
                    rng.uniform(0.2, 0.4), rng.uniform(0.2, 0.35), rng.uniform(0.08, 0.3), rng.uniform(-0.3, 0.3))
        elif kind == "paper":
            bag.box("paper", x, y + rng.uniform(-0.2, 0.2), h + 0.02, 0.22, 0.28, 0.004, rng.uniform(-0.5, 0.5))
        x += rng.uniform(0.45, 0.85)


def cone(bag: Bag, x, y):
    bag.box("cone", x, y, 0.0, 0.36, 0.36, 0.03)
    bag.tube("cone", [[x, y, 0.03], [x, y, 0.70]], [0.13, 0.025], 10)


def camera_rig(bag: Bag, x, y, yaw):
    """A broadcast camera on a tripod and wheeled dolly, lens toward yaw."""
    F = Frame(x, y, yaw)
    top = F([0, 0, 1.25])
    for a in (0, 2 * np.pi / 3, 4 * np.pi / 3):
        foot = F([0.55 * np.cos(a), 0.55 * np.sin(a), 0.08])
        bag.tube("tripod", [foot, top], [0.022, 0.022], 6, (0, 0, 1.0))
        bag.tube("tripod", [foot, F([0, 0, 0.08])], [0.018, 0.018], 6, (0, 0, 1.0))
        bag.ball("tripod", foot - [0, 0, 0.03], 0.05, 6, 4)
    bag.box("tripod", *top[:2], 1.25, 0.16, 0.16, 0.12, yaw)
    bag.box("tripod", *F([0.08, 0, 0])[:2], 1.37, 0.48, 0.20, 0.24, yaw)          # body
    bag.tube("tripod", [F([0.32, 0, 1.49]), F([0.62, 0, 1.49])], [0.07, 0.085], 8, (0, 0, 1.0))   # lens and hood
    bag.box("tripod", *F([-0.22, 0, 0])[:2], 1.55, 0.16, 0.22, 0.14, yaw)         # viewfinder
    bag.tube("tripod", [F([-0.05, -0.12, 1.30]), F([-0.55, -0.25, 1.05])], [0.013, 0.013], 6, (0, 0, 1.0))   # pan handle


def barricade(bag: Bag, x0, y0, x1, y1, h=1.05):
    """A steel crowd barrier: top and bottom rail, uprights every 15 cm, two feet."""
    a, b = np.array([x0, y0, 0.0]), np.array([x1, y1, 0.0])
    d = b - a
    n = max(int(np.linalg.norm(d) / 0.15), 2)
    for z in (0.18, h):
        bag.tube("steel_rail", [a + [0, 0, z], b + [0, 0, z]], [0.02, 0.02], 6, (0, 0, 1.0))
    for i in range(n + 1):
        p = a + d * i / n
        bag.tube("steel_rail", [p + [0, 0, 0.18], p + [0, 0, h]], [0.008, 0.008] if 0 < i < n else [0.02, 0.02], 4, (1.0, 0, 0))
    side = np.array([-d[1], d[0], 0]) / np.linalg.norm(d)
    for p in (a, b):
        bag.tube("steel_rail", [p - side * 0.3 + [0, 0, 0.02], p + [0, 0, 0.18], p + side * 0.3 + [0, 0, 0.02]], [0.018] * 3, 4, (0, 0, 1.0))


def board_texture(path: Path, length_m=6.0, height_m=1.07, px=260, seed=3):
    """Print for the boards nearest the camera: a white board with a repeating row of plain marks (a coloured bar,
    a dark block of 'lettering', an outlined badge) along its top, the part the camera sees. Invented here; it
    copies no sponsor's artwork."""
    rng = np.random.default_rng(seed)
    w, h = int(length_m * px), int(height_m * px)
    img = np.full((h, w, 3), 236, np.uint8)
    y0, y1 = int(0.05 * px), int(0.29 * px)              # the band the marks sit in, from the top edge
    bh = y1 - y0
    x = int(0.12 * px)
    while x < w - int(1.6 * px):
        cv2.rectangle(img, (x, y0 - int(0.02 * px)), (x + int(0.11 * px), y1 + int(0.05 * px)), (40, 40, 190), -1)   # red bar
        x += int(0.34 * px)
        for i in range(5):                                                                          # 'lettering'
            cv2.rectangle(img, (x + i * int(0.13 * px), y0 + int(0.30 * bh)), (x + i * int(0.13 * px) + int(0.095 * px), y0 + int(0.80 * bh)), (35, 35, 35), -1)
        x += int(0.92 * px)
        c = x + int(0.20 * px)
        pts = np.int32([[c - 0.20 * px, y0 + 0.62 * bh], [c - 0.10 * px, y0 + 0.02 * bh], [c, y0 + 0.40 * bh],
                        [c + 0.10 * px, y0 + 0.02 * bh], [c + 0.20 * px, y0 + 0.62 * bh]])
        cv2.polylines(img, [pts], True, (30, 30, 30), max(int(0.03 * px), 2), cv2.LINE_AA)           # badge
        cv2.rectangle(img, (c - int(0.20 * px), y0 + int(0.74 * bh)), (c + int(0.20 * px), y1), (30, 30, 30), -1)
        x += int(0.62 * px) + int(rng.integers(0, int(0.06 * px)))
    cv2.imwrite(str(path), img)
    return path.name


# ------------------------------------------------------------------------------------------------ shared pieces
def field_side(rng, *, displays=True):
    """Things that belong to the field kit wherever it is set up: cable covers at the near rail, a display on a stand
    by each trench."""
    o = [FM.box(f"cable_cover{i}", x, W + 0.80, 0.0, 0.9, 0.35, 0.03, "cable_cover", role=V)
         for i, x in enumerate(np.linspace(1.2, L - 1.2, 9))]
    for k, x in enumerate((FM.HX - 0.80, L - FM.HX + 0.80) if displays else ()):
        o += [FM.box(f"display{k}_post", x, W + 0.32, 0.0, 0.04, 0.04, 0.95, "black", role=V),
              FM.box(f"display{k}", x, W + 0.32, 0.95, 0.50, 0.10, 0.32, "white_panel", role=V),
              FM.box(f"display{k}_screen", x, W + 0.375, 0.98, 0.42, 0.004, 0.26, "steel_dark", role=V)]
    return o


def drive_teams(bag, rng, shirts=None, teams=None, outpost=False):
    """Three people behind each driver station, facing the field, in one shirt colour per team: two students at the
    controls and a coach behind them. With teams ({"red": [...], "blue": [...]}), the team's number is on their backs."""
    for al, x_wall, yaw in (("blue", 0.0, 0.0), ("red", L, np.pi)):
        for i in range(3):
            yc = W * (2 * i + 1) / 6
            if outpost:
                # Match the actual openings and leave the chute and throwers clear.
                yc = FM.STATIONS[i][1]
                if al == "red":
                    yc = W - yc
            shirt = (shirts or {}).get((al, i)) or str(rng.choice(list(SHIRTS)))
            number = (teams or {}).get(al, [None] * 3)[i] if teams else None
            for j in range(3):
                coach = j == 1
                back = rng.uniform(1.0, 1.5) if coach else rng.uniform(0.40, 0.65)
                lk = look(rng, shirt=shirt, kind="staff" if coach else "student", number=number,
                          arms=str(rng.choice(["folded", "hips", "down", "behind"])) if coach else "tablet")
                lk["stride"] = False
                person(bag, rng, x_wall - np.cos(yaw) * back, yc + (j - 1) * 0.62 + rng.normal(0, 0.08), yaw, lk=lk,
                       motion=dict(kind="coach", axis=(0, 1), limits=(-0.45, 0.45)) if coach else "watch")


def trusses(bag, rng, ceiling, row):
    """Long fluorescent strips and the separate black stage truss above the field."""
    x0, x1, y0, y1, z = ceiling
    bays = row.get('bays',np.arange(y0+5.,y1-1.,row.get('spacing',7.9)))
    for y in bays:
        for x in np.arange(x0+3., x1-1., row.get('pitch',3.1)):
            if abs(x-CX) > row.get('half_span',float('inf')):
                continue
            if rng.random() < row.get('density',.81):
                if row.get('lengthwise'):
                    length = row.get('length',2.3)
                    if row.get('drops'):
                        # Suspended strips under the transverse beam. The
                        # visible face has a short angled lower return.
                        drop = row['drops']
                        def strip(mat, dx, dy):
                            bag.tube(mat,[(x,y+length*.5+dy,z-.31),
                                          (x,y+dy,z-.41),(x,y-length*.12+dy,z-.41-drop)],
                                     [(.044,dx)]*3,6)
                        strip('hall_beam',.131,-.094)
                        strip('hall_fixture',.089,0.)
                    else:
                        bag.box('hall_fixture', x, y, z-.64, .157, length, .067)
                        bag.box('hall_beam', x, y, z-.57, .208,length+.19,.080)
                else:
                    bag.box('hall_fixture', x, y, z-.46, row.get('length',2.46), .18, .067)
                    bag.box('hall_beam', x, y, z-.39, 2.5,.31,.08)
        for x in np.arange(-18.,37.,4.2):
            bag.tube('hall_beam',[(x,y-2,z-.85),(x+2.1,y-2,z-.14),(x+4.2,y-2,z-.85)],
                     [.072]*3,5,(0.,1.,0.))
    for x,y in row.get('floods',[]):
        bag.box('hall_black',x,y,z-.83,1.52,.85,.18)
        bag.box('hall_fixture',x,y,z-.87,1.2,.723,.054)
    # The bright faces hang below the cross beams. They are visible only
    # to the end cameras. Real area lights illuminate the field separately.
    for x,y,h,radius in row.get('spots',[]):
        bag.tube('hall_black',[(x,y,h+.09),(x,y,z-.08)],[.023,.023],5)
        bag.box('hall_black',x,y,h+.045,.37,.42,.44)
        bag.ball('hall_spot',[x,y+.15,h-.025],(radius,radius,radius*.69),9,5)
    # An open web looks different from a painted beam across the lights.
    for x in row.get('webs',[]):
        for height in (z-1.35,z-.24):
            bag.box('hall_beam',x,-12,height,.12,34.,.102)
        for y in np.arange(-28.5,3.9,2.4):
            bag.tube('hall_beam',[(x,y,z-1.32),(x,y+1.2,z-.19),(x,y+2.4,z-1.32)],
                     [.047]*3,5,(1.,0.,0.))
    for y in row.get('truss_y',[-7,12]):
        for ddy, dz in [(-.31,.0),(.31,.0),(0,.48)]:
            bag.box('hall_black',CX,y+ddy,z-2.25+dz,31.,.085,.079)
        for x in np.arange(-6,23,1.25):
            bag.tube('hall_black',[(x,y-.31,z-2.2),(x+.63,y,z-1.75),(x+1.25,y-.31,z-2.2)],
                     [.041]*3,4,(0.,1.,0.))
        for x in np.arange(-9.,27.,2.9):
            bag.box('hall_black',x,y,z-2.79,.41,.43,.67)
            bag.ball('hall_spot',[x,y+.07,z-2.82],(.162,.178,.113),9,5)
            if rng.random()<.29:
                bag.box('hall_black',x+.48,y,z-3.08,.49,.48,.85)
    for x in (-3.,19.):
        for y in np.arange(-16.,15.,7.3):
            bag.ball('hall_spot',[x,y,z-2.75],.12,8,5)
            bag.tube('hall_black',[(x,y,z-2.66),(x,y,z-.32)],[.043]*2,5)


def fan_sections(bag, rng, x0, x1, y0, cfg, *, tiers=False):
    """Clusters of team shirts, with room for stairs and standing spectators."""
    y_step = .85 if tiers else 1.
    rise = cfg['rise'] if tiers else 0.
    rows = cfg['rows'] if tiers else cfg['floor_rows']
    aisles = cfg['stairs'] if tiers else cfg['aisles']
    fill = cfg['upper_fill'] if tiers else cfg['floor_fill']
    colours = cfg['groups']
    for r in range(rows):
        y = y0 - y_step*r
        z = cfg['first'] + r*rise if tiers else 0.
        if tiers:
            bag.box("hall_riser",(x0+x1)*.5,y-y_step/2,0.,x1-x0,y_step,z)
            # Stair nosing is visible between the groups.
            for a in aisles:
                bag.box("hall_beam",a,y-.06,z,1.08,.091,.031)
        x = x0 + rng.uniform(.29,.67)
        end = x
        while x < x1-.23:
            if x >= end:
                end = x + rng.uniform(1.12,4.13)
                shirt = str(rng.choice(colours))
                busy = fill + rng.uniform(-.38,.35)
                upright = rng.random() < cfg['standing']
            if all(abs(x-a) > .76 for a in aisles):
                here = y + rng.normal(-.326, .044)
                seated_here = rng.random() < busy
                standing = seated_here and rng.random() < (.68 if upright else .071)
                if tiers:
                    bag.box("hall_riser",x,here,z,.475,.399,.419)
                else:
                    bag.box("far_chair_white",x,here,.406,.449,.43,.027)
                    bag.box("far_chair_white",x,here-.207,.431,.426,.034,.368)
                if seated_here:
                    lk = look(rng, shirt=shirt if rng.random()<.56 else str(rng.choice(colours)))
                    lk.update(crowd=True, turn=rng.normal(0,.39))
                    if rng.random() < (.17 if standing else .036):
                        lk['cheering'] = 'both' if rng.random()<.22 else lk['weight']
                    yaw = np.pi/2 + rng.normal(0,.23) + np.clip((x-CX)/51.,-.36,.36)
                    person(bag, rng, x, here+(.37 if standing else 0.), yaw,
                           'stand' if standing else 'sit', far(lk), z=z, seat=.42, low=True)
            x += rng.uniform(.499,.623)


def hall(rng, layout=None):
    """What the bottom cameras see beyond the field camera's picture: the ceiling with its beams and rows of lights,
    walls, tiered seats with a dim crowd behind the far floor seats, a black drape with a blank banner beyond the
    red end. Laid out by eye from the championship's hub views, not measured. Drawn in those views only."""
    bag = Bag()
    X0, X1, Y0, Y1, ZC = -46.0, 64.0, -58.0, 30.0, 11.0
    bag.box("hall_ceiling", (X0 + X1) / 2, (Y0 + Y1) / 2, ZC, X1 - X0, Y1 - Y0, 0.2)
    depth = (layout or {}).get("beam_depth", .9)
    for y in np.arange(Y0 + 4, Y1, 8.0):                                   # beams across the hall, lights hung under the bays
        bag.box("hall_beam", (X0 + X1) / 2, y, ZC - depth, X1 - X0, 0.35, depth)
    for x in np.arange(X0 + 5, X1, 11.0):
        bag.box("hall_beam", x, (Y0 + Y1) / 2, ZC - 0.55, 0.30, Y1 - Y0, 0.55)
    if layout:
        trusses(bag, rng, (X0,X1,Y0,Y1,ZC), layout)
    for y in (() if layout else np.arange(Y0 + 8, Y1 - 2, 8.0)):
        for x in np.arange(X0 + 2.5, X1 - 2, 5.5):
            if rng.random() < 0.9:
                bag.box("hall_fixture", x + rng.normal(0, 0.05), y, ZC - 0.50, 0.35, 1.5, 0.08)
    for i in range(0 if layout else 16):                                     # a few spotlights aimed at the field
        bag.ball("hall_spot", [rng.uniform(-6, 24), rng.choice([-13.0, -6.0, 15.0]) + rng.normal(0, 0.3), ZC - 1.3], 0.16, 8, 5)
    for nm, cx, cy, sx, sy in (("far", (X0 + X1) / 2, Y0, X1 - X0, 0.3), ("near", (X0 + X1) / 2, Y1, X1 - X0, 0.3),
                               ("left", X0, (Y0 + Y1) / 2, 0.3, Y1 - Y0), ("right", X1, (Y0 + Y1) / 2, 0.3, Y1 - Y0)):
        bag.box("hall_wall", cx, cy, 0.0, sx, sy, ZC)
    # tiered seats behind the floor seats, and the wall above them
    crowd = Bag()
    audience = (layout or {}).get('audience')
    if (layout or {}).get('behind') is False:                     # every camera has its back to them (see across)
        pass
    elif audience:
        fan_sections(crowd, rng, -25., 44., -20.5, audience, tiers=True)
    else:
        stands(crowd, rng, -30.0, 48.0, -20.5, 0.7, 14, fill=(layout or {}).get("fill",0.42), rise=0.42, run=0.85, seat="hall_riser", dim=True,
               crowd_shirts=("shirt_red", "shirt_orange", "shirt_blue", "shirt_black", "shirt_green"), riser="hall_riser")
    bag.box("hall_back", 9.0, -33.2, 0.0, 78.0, 0.3, ZC)
    # the black drape across the hall beyond the red end, with a blank banner hung in front of it (no logo is drawn)
    bag.box("hall_black", 27.0, -5.5, 0.0, 0.1, 28.0, 7.5)
    if not audience:
        bag.box("hall_banner", 26.8, -5.0, 4.4, 0.03, 1.5, 2.0)
    if audience:
        return bag.objects("hall", camera_only=True, views_only=True) + crowd.objects("hallcrowd", camera_only=True, views_only=True)
    for x in (layout or {}).get("aisles",[]):
        for off in (-.56,.56):
            for j in range(13):
                y,z = -20.5-j*.85, .72+j*.42
                if j%3==0:
                    bag.box("hall_beam",x+off,y,z,.054,.058,.91)
                bag.tube("hall_beam",[(x+off,y,z+.91),(x+off,y-.85,z+1.33)],
                         [.033,.033],5,(1.,0.,0.))
        bag.box("hall_beam",x,-31.5,6.87,2.18,.072,.08)
    return bag.objects("hall", camera_only=True, views_only=True) + crowd.objects("hallcrowd", camera_only=True, views_only=True)


def stands(bag, rng, x0, x1, y_front, z0, rows, fill=0.6, rise=0.40, run=0.85, toward=1, crowd_shirts=None, seat="seat_dark", dim=False,
           riser="riser"):
    """Rows of seats starting at y_front and going away from the field, each `rise` higher than the one in front
    (0: rows of chairs on the floor); seated people face the field. Far away, so the figures are the plain kind."""
    yaw = np.pi / 2 * toward
    names, p = list(SHIRTS), None
    if crowd_shirts:                              # a few colours much more often: teams sit together
        p = np.array([6.0 if n in crowd_shirts else 1.0 for n in names])
        p /= p.sum()
    for r in range(rows):
        y, z = y_front - toward * r * run, z0 + r * rise
        if z > 0:
            bag.box(riser, (x0 + x1) / 2, y - toward * run / 2, 0.0, x1 - x0, run, z)
            bag.box(seat, (x0 + x1) / 2, y - toward * 0.30, z, x1 - x0, 0.40, 0.42)
        block = None
        x = x0 + 0.35
        while x < x1 - 0.3:
            if block is None or rng.random() < 0.08:           # a new group: its colour, and whether it is there at all
                block = (str(rng.choice(names, p=p)) if rng.random() < 0.6 else None, rng.random() < fill + 0.25)
            if z <= 0:                                         # a chair of its own: seat and back
                bag.box(seat, x, y - toward * 0.30, 0.40, 0.44, 0.44, 0.03)
                bag.box(seat, x, y - toward * 0.52, 0.45, 0.42, 0.03, 0.36)
            if block[1] and rng.random() < fill / (fill + 0.25) + 0.15:
                lk = look(rng, shirt=block[0])
                person(bag, rng, x, y - toward * 0.30, yaw, "sit", far(lk) if dim else lk, z=z, seat=0.42, low=True)
            x += rng.uniform(0.50, 0.60)


# ------------------------------------------------------------------------------------------------ the two venues
def across(rng, room):
    """The stands opposite a main camera that stands on the scoring table's side, as at the Houston championship. All
    three cameras look at them, so they are drawn in every view. Each side has its own crowd colours (Einstein's stands
    are lit blue on one side and red on the other)."""
    bag = Bag()
    x0, x1 = room["x"]
    for a, b, shirts in ((x0, room["split"], room["left"]), (room["split"], x1, room["right"])):
        stands(bag, rng, a, b-.6, room["y"], room["z"], room["rows"], fill=room["fill"], rise=.42, run=.85, toward=-1,
               crowd_shirts=shirts, seat="seat_dark", riser="chair_dark")
    for x in np.arange(x0+3., x1, 7.5):                           # rails up the aisles
        bag.tube("device_dark", [(x, room["y"], room["z"]+.95), (x, room["y"]+.85*room["rows"], room["z"]+.95+.42*room["rows"])],
                 [.03, .03], 5, (1., 0., 0.))
    return bag.objects("across")


def rail_cast(bag, rng, layout):
    """Place rail-side roles, with optional team slot, height and walking range."""
    x,y = layout["camera"]
    camera_rig(bag, x, y, -np.pi/2)
    bag.tube("tripod",[(x-.20,y+.32,1.25),(x-.20,y+.32,.41),(x-.14,y+.24,.16),
                       (x+.15,y+.37,.03),(x+.66,y+.59,.03)],[.016]*5,5)
    for p in layout["people"]:
        lk = look(rng, shirt=p.get('shirt','shirt_black'), kind=p.get('kind','staff'),
                  number=layout['numbers'].get(p.get('slot')), arms=p.get('arms','down'),
                  pants=p.get('pants','pants_black'))
        lk.update(p.get('dress',{}))
        motion = p.get('motion','watch')
        if 'pace' in p:
            motion = dict(kind=p.get('motion','pacer'), axis=(1,0), limits=p['pace'])
        person(bag, rng, p['x'], p['y'], np.radians(p.get('yaw',-90)), lk=lk, motion=motion)
    # Irregular chair backs and cables below the scorers are visible through the boards.
    for x in np.arange(2.,15.,.76):
        bag.box("chair_dark", x, -2.78, .0, .037,.045,.76)
        bag.box("chair_dark", x, -2.79, .74, .44,.044,.027)
    for y in (-2.7,10.7):
        for x in np.arange(.48,16.,1.6):
            bag.box("device_grey", x,y,-.029,.012,2.32,.001)
    for x in (3.8,12.6):
        bag.box("device_dark",x,-3.16,.75,.56,.08,.42)
        bag.box("screen",x,-3.108,.79,.49,.01,.33)
    # Tread on the rubber cable protector.
    for i,y in enumerate(np.arange(8.69,13.4,.102)):
        for s in (-1,1):
            bag.box("device_dark",8.68+s*.191,y,.006,.046,.071,.005)
        if i%7==0:
            bag.box('rubber_mat',8.68,y,.006,.37,.008,.007)
    if layout.get('rail_trim'):
        # Chair sockets, cases and coiled leads just outside the low clear rail.
        for x in np.arange(1.,16.,1.21):
            bag.box('device_dark',x,8.245,.039,.044,.036,.117)
            bag.box('steel_rail',x,8.252,.071,.029,.023,.042)
        for x in (1.95,5.17,10.68,14.96):
            for j in range(3):
                lead=[(x+u+.038*j,8.377+.071*np.sin(u*6.+j),.014+.009*j) for u in np.linspace(-.56,.56,18)]
                bag.tube('rubber_mat',lead,[.008]*len(lead),5,(0.,0.,1.))
        for x in np.arange(1.05,16.1,.598):
            if 7.3 < x < 10.1:
                continue
            bag.tube('chair_white',[(x-.19,13.06,.83),(x-.19,13.06,.983),
                                    (x,13.06,1.003),(x+.19,13.06,.983),(x+.19,13.06,.83)],
                     [.021]*5,5,(0.,1.,0.))
            for xx in (-.13,-.056,.056,.13):
                bag.box('chair_white',x+xx,13.06,.836,.028,.029,.144)
    if layout.get('rail_equipment'):
        # The near guardrail carries a short receiver, two upright posts
        # and two displays. These mask a small part of a passing bumper.
        for s in (-1,1):
            x = CX+s*1.15
            bag.box('steel_rail',x,8.13,.442, .046,.056,.117)
            bag.box('device_dark',x,8.152,.45, .08,.041,.035)
            bag.box('cart_red',x,8.176,.464, .032,.029,.026)
        bag.box('paper',CX,8.125,.431,2.37,.023,.082)
        bag.box('steel_rail',CX,8.137,.427,2.49,.038,.021)
        for x in (W*.025,12.33):
            bag.box('device_dark',x,8.24,0,.032,.039,.67)
            bag.box('device_grey',x,8.247,.606,.049,.064,.047)
            bag.box('steel_rail',x,8.3,.021,.266,.313,.019)
        for x in (() if layout.get('sideline') else (FM.HX-.8,L-FM.HX+.8)):
            bag.box('screen',x,W+.381,1.029,.375,.003,.175)
            bag.box('chair_dark',x,W+.384,1.056,.302,.002,.116)
            for j in range(4):
                bag.box('paper',x+.159-.039*j,W+.387,1.038,.017,.002,.005)
        # A flight case, a crate of leads and brackets on the far side.
        for x,y,length,c in ((15.41,-.59,.881,'cart_red'),(.91,-.636,.946,'cart_grey')):
            bag.box(c,x,y,.09,length,.467,.475)
            for h in (.086,.472,.552):
                bag.box('steel_rail',x,y+.243,h,length+.016,.026,.018)
            for s in (-1,1):
                bag.box('steel_rail',x+s*length*.48,y+.247,.089,.022,.027,.467)
                bag.box('device_dark',x+s*length*.375,y+.171,.006,.071,.075,.083)
                bag.box('device_grey',x+s*.219,y+.252,.421,.037,.01,.077)
        for xx in (7.62,8.11):
            bag.box('steel_rail',xx,-1.18,.02,.022,.025,1.026)
            bag.box('device_dark',xx,-1.156,.853,.078,.038,.103)
        for h in (.112,.527,.961):
            bag.box('steel_rail',7.868,-1.179,h,.502,.019,.022)
        bag.box('cart_red',7.865,-1.223,.021,.395,.217,.36)
        bag.box('device_grey',7.87,-1.223,.598,.401,.14,.283)
        bag.box('screen',7.87,-1.15,.627,.366,.018,.208)
        # Low seats in the two breaks in the crowd.
        cast_rng = np.random.default_rng(layout.get('seed',1)+637)
        for row in layout.get('seated',[]):
            lk = look(cast_rng,shirt=row['shirt'],number=layout["numbers"].get(row.get('slot')))
            lk.update(row.get('dress',{}))
            seated(bag,cast_rng,row['x'],row['y'],-np.pi/2,lk,mat='chair_dark')


def arena(rng, tex_dir: Path, teams=None, layout=None):
    """The Ontario championship's Technology division field, as its camera shows it."""
    outpost = (layout or {}).get("outpost", False)
    if outpost and "camera" not in layout:
        layout = None
    sideline = (layout or {}).get('sideline', False)
    audience = (layout or {}).get('audience')
    bag = Bag()
    o = [FM.box("arena_floor", CX, CY - 2.0, -0.05, 90, 70, 0.02, "concrete", role=V)]
    # near side, between the rail and the drape: dark mats by the rail, light boards, the cable ramp to the camera
    o += [FM.box("rail_mat", CX, W + 0.42, -0.03, L + 2.4, 0.85, 0.012, "rubber_mat", role=V),
          FM.box("floor_board_l", 10.45, 9.05, -0.03, 3.0, 0.72, 0.012, "floor_board", role=V),
          FM.box("floor_board_l2", 13.3, 10.3, -0.03, 2.2, 1.3, 0.012, "floor_board", role=V),
          FM.box("floor_mat_r", 4.3, 9.6, -0.03, 2.3, 0.75, 0.012, "rubber_mat", role=V),
          FM.box("floor_board_r", 6.9, 9.5, -0.03, 1.6, 0.9, 0.012, "floor_board", role=V),
          FM.box("ramp_mat", 8.70, 11.9, -0.03, 2.5, 3.0, 0.015, "rubber_mat", role=V),
          FM.box("ramp", 8.68, 10.8, -0.03, 0.46, 5.4, 0.035, "ramp_orange", role=V),
          FM.box("ramp_tape_l", 10.02, 11.9, -0.03, 0.06, 3.0, 0.016, "tape_blue_floor", role=V),
          FM.box("ramp_tape_r", 7.40, 11.9, -0.03, 0.06, 3.0, 0.016, "tape_blue_floor", role=V)]
    if layout:
        rail_cast(bag,rng,layout)
    else:
        camera_rig(bag, 8.15, 8.95, -np.pi / 2)
    # field staff and waiting students at the near rail
    for x, y, shirt, kw in (() if layout else ((14.2, 10.0, "shirt_grey", {}), (13.6, 10.1, "shirt_red", {}), (12.8, 10.15, "shirt_sky", {}),
                            (5.3, 10.0, "shirt_pink", {}), (4.25, 10.1, "shirt_black", {}), (3.9, 9.05, None, dict(stripes=True)),
                            (3.2, 10.2, "shirt_black", {}), (11.2, 8.75, None, dict(stripes=True)), (0.9, 9.4, "shirt_navy", {}))):
        # the two referees pace along the rail and stop to watch; the others stand and look about
        pace = dict(kind="pacer", axis=(1, 0), limits=(-1.6, 1.8) if x < 8 else (-1.5, 1.9))
        person(bag, rng, x, y, -np.pi / 2, lk=look(rng, kind="referee") if kw else look(rng, shirt=shirt, kind="staff"),
               motion=pace if kw else "auto")
    # one of the field crew walks back and forth behind them
    if not sideline:
        person(bag, rng, 2.8, 10.9, -np.pi / 2, lk=look(rng, shirt="shirt_black", kind="staff", arms="down"),
               motion=dict(kind="walker", axis=(1, 0), limits=(0.0, 12.0)))
    # the drape, open at the ramp, with chairs on its field side and a full row on the camera side
    for x0, x1 in ((-9.0, 7.35), (10.05, 26.0)):
        o.append(FM.box(f"drape_{int(x0)}", (x0 + x1) / 2, 13.3, 0.0, x1 - x0, 0.02, 1.0, "drape", role=V))
        for x in np.arange(x0, x1 + 0.1, 3.0):
            bag.box("chair_dark", x, 13.3, 0.0, 0.05, 0.05, 1.04)
    for x in (16.4, 15.8, 1.7, 0.9, 0.2):
        seated(bag, rng, x, 11.0, -np.pi / 2, look(rng, shirt="shirt_white"))
    for x in (12.3, 11.6, 10.9, 6.6, 3.0, 2.3):
        chair(bag, x, 12.6, -np.pi / 2)
    for x in np.arange(-5.0, 22.0, 0.56):
        if 7.6 < x < 9.8:
            continue
        if audience:
            yaw = -np.pi/2 + rng.normal(0,.127)
            yy = 13.84 + rng.normal(0,.065)
            if rng.random() < layout['near_seats']:
                lk = look(rng, shirt=str(rng.choice(audience['rail'])))
                lk.update(patch=None,top=str(rng.choice(['hoodie','long','tee'])))
                seated(bag,rng,x,yy,yaw,lk,slots=True)
            else:
                chair(bag,x,yy,yaw,slots=True)
        elif rng.random() < (layout or {}).get('near_seats',.14):
            seated(bag, rng, x, 13.85, -np.pi / 2, look(rng, shirt=str(rng.choice(["shirt_white", "shirt_black", "shirt_navy"]))))
        else:
            chair(bag, x, 13.85, -np.pi / 2)
    # boards nearest the camera, and a steel barrier in the corner
    tex = board_texture(tex_dir / "venue_board.png")
    for i, x in enumerate(np.arange(-4.0, 22.0, 6.0)):
        o.append(FM.quad(f"board_{i}", [[x + 6.0, 15.1, 1.07], [x, 15.1, 1.07], [x, 15.1, 0.0], [x + 6.0, 15.1, 0.0]], "white_panel", role=V, image=tex))
        bag.box("board_edge", x + 3.0, 15.13, 1.07, 6.0, 0.06, 0.03)
    barricade(bag, 16.6, 16.6, 14.3, 16.9)
    barricade(bag, 14.1, 17.2, 12.0, 17.6)
    # far side: scoring table and its people, rows of seated students either side, things on the floor
    table(bag, rng, 4.5, 12.0, -3.55)
    for x in np.arange(5.0, 11.8, 0.95):
        if rng.random() < 0.8:
            seated(bag, rng, x + rng.normal(0, 0.1), -4.45, np.pi / 2, look(rng, shirt=str(rng.choice(["shirt_black", "shirt_white", "shirt_grey", "shirt_navy"]))), "chair_dark")
    for x0, x1, shirt in ((12.9, 17.6, "shirt_white"), (0.3, 2.6, "shirt_navy"), (-4.5, -1.0, "shirt_red"), (18.6, 22.0, "shirt_grey")):
        for x in np.arange(x0, x1, 0.58):
            if rng.random() < 0.85:
                seated(bag, rng, x, -5.0 + rng.normal(0, 0.05), np.pi / 2, look(rng, shirt=shirt if rng.random() < 0.7 else None))
    cone(bag, 11.95, -1.55)
    cone(bag, 4.4, -1.7)
    bag.box("cart_red", 8.55, -1.9, 0.0, 0.22, 0.22, 0.55)                    # a red bin by the middle of the table
    bag.box("floor_board", 11.4, -1.25, -0.03, 2.6, 1.0, 0.012)               # light floor panels by the far rail
    bag.box("floor_board", 3.2, -1.3, -0.03, 1.6, 0.9, 0.012)
    bag.box("cart_grey", 13.0, -1.9, 0.0, 1.1, 0.7, 0.55)
    # a standing group behind the far right corner, and people walking the far aisle
    for i in range(6):
        shirt = audience['corner'][i] if audience else 'shirt_red'
        person(bag, rng, rng.uniform(-0.8, 1.2), rng.uniform(-6.6, -5.9), np.pi / 2, lk=look(rng, shirt=shirt))
    for i in range(10):
        x = rng.uniform(-8, 24)
        person(bag, rng, x, rng.uniform(-8.4, -6.9), np.pi / 2, lk=look(rng, arms=str(rng.choice(["down", "down", "pockets", "phone"]))),
               motion=dict(kind="walker", axis=(1, 0), limits=(-8.0 - x, 24.0 - x)))
    shirts = {(al,i):shirt for al,group in (layout or {}).get('drive',{}).items() for i,shirt in enumerate(group)}
    drive_teams(bag, rng, shirts=shirts, teams=teams, outpost=outpost)
    # behind the alliance walls: carts, a tool chest, people waiting
    for x, y in ((-2.6, 1.0), (-2.9, 6.2), (19.2, 2.0), (19.4, 7.0)):
        bag.box("cart_grey", x, y, 0.25, 0.75, 1.1, 0.06, rng.uniform(-0.3, 0.3))
        bag.box("cart_grey", x, y, 0.0, 0.6, 0.9, 0.25, 0.0)
    bag.box("cart_red", -3.4, -2.2, 0.0, 0.7, 1.1, 1.05)
    for i in range(7):
        person(bag, rng, rng.uniform(-4.5, -2.0), rng.uniform(-1.5, 9.5), rng.uniform(-0.6, 0.6))
        if audience:
            # Leave a path beyond the red station. Exiting teams queue
            # behind the barrier at the end of that path.
            qx,qy = audience['line'][i]
            person(bag,rng,qx,qy,np.pi+rng.uniform(-.78,.78),lk=look(rng,shirt=audience['waiting'][i]))
        else:
            person(bag, rng, rng.uniform(18.6, 21.5), rng.uniform(-1.5, 9.5), np.pi + rng.uniform(-0.6, 0.6))
    # beyond the far aisle: rows of chairs on the floor with the crowd, and people standing among them (the arena's
    # own stands are above the top of this camera's picture)
    if (layout or {}).get('across'):
        other = np.random.default_rng(rng.integers(1 << 31))
        return (o + field_side(rng, displays=not sideline) + bag.objects("arena") + across(other, layout['across']) +
                hall(other, dict(layout['hall'], behind=False)))
    if audience:
        lower = audience.get('lower_tiers')
        if lower:
            fan_sections(bag, rng, *lower['bounds'], dict(audience, **lower), tiers=True)
        else:
            fan_sections(bag, rng, -21., 38., -8.6, audience)
        room = dict(layout['hall'], audience=audience)
        return o + field_side(rng, displays=not sideline) + bag.objects("arena") + hall(np.random.default_rng(rng.integers(1 << 31)),room)
    stands(bag, rng, -24.0, 42.0, -8.6, 0.0, 10, fill=0.5, rise=0.0, run=1.0, seat="far_chair_white", dim=True,
           crowd_shirts=("shirt_red", "shirt_orange", "shirt_blue", "shirt_black"))
    for i in range(40):
        person(bag, rng, rng.uniform(-24, 42), -8.1 - rng.integers(0, 10) + rng.normal(0, 0.1), rng.uniform(0, 2 * np.pi),
               lk=far(look(rng)), low=True)
    return o + field_side(rng, displays=not sideline) + bag.objects("arena") + hall(np.random.default_rng(rng.integers(1 << 31)), (layout or {}).get('hall'))


def gym(rng, tex_dir: Path, teams=None):
    """The Waterloo district event: a wooden gym floor, the scoring table, pulled-out bleachers on the far side."""
    bag = Bag()
    o = [FM.box("gym_floor", CX, CY, -0.05, 70, 44, 0.02, "gym_floor", role=V),
         FM.box("near_mats", CX, CY + FM.CARPET_W / 2 + 8.0, -0.03, 70, 16, 0.02, "mat", role=V),
         FM.box("back_wall", CX, -16.5, 0.0, 70, 0.3, 8.0, "wall", role=V)]
    table(bag, rng, 3.6, 13.0, -3.3)
    for x in np.arange(4.2, 12.8, 0.9):
        if rng.random() < 0.75:
            seated(bag, rng, x + rng.normal(0, 0.1), -4.2, np.pi / 2, look(rng), "chair_dark")
    bag.box("banner_orange", 8.4, -5.0, 0.0, 1.1, 0.08, 2.0)                  # a pop-up banner behind the table
    for i in range(14):                                                       # people standing behind the far rail
        person(bag, rng, rng.uniform(-3, 20), rng.uniform(-2.4, -1.2) if rng.random() < 0.5 else rng.uniform(-5.6, -4.9), np.pi / 2)
    for x, y in ((8.3, 9.2), (11.0, 9.0), (2.5, 9.1), (-1.5, 6.0), (18.2, 5.5)):   # staff at the near rail and the ends
        person(bag, rng, x, y, -np.pi / 2 if 0 < x < L else (0.0 if x < 0 else np.pi))
    camera_rig(bag, 8.25, 8.85, -np.pi / 2)
    drive_teams(bag, rng)
    stands(bag, rng, -14.0, 30.0, -6.4, 0.35, 14, fill=0.6, rise=0.30, run=0.75, seat="bleacher")
    return o + field_side(rng) + bag.objects("gym")


VENUES = {"arena": arena, "gym": gym}
BY_EVENT = {"2026onwat": "gym", "2026oncmp2": "arena"}


def pick(match_key: str) -> str:
    """The venue laid out for this match's event, or the arena for an event nobody has laid out yet."""
    return next((v for k, v in BY_EVENT.items() if match_key.startswith(k)), "arena")


def build(venue: str, seed: int, tex_dir: Path, teams=None, clock=None, layout=None) -> list[dict]:
    """job["static"] entries for the venue. Its random choices have their own generator, so adding or changing a
    venue never changes the robots, the fuel or the truth of a job.
    clock: dict(bf=[the job's render frames], t=[their times in seconds]): people then move, and their moving
    pieces come back among the entries with kind "mover" (see people.Figure.emit). Without it everyone is still."""
    Bag.clock = clock
    try:
        params = {} if layout is None else dict(layout=layout)
        return VENUES[venue](np.random.default_rng([seed, 20261213]), Path(tex_dir), teams, **params)
    finally:
        Bag.clock = None


def cast(venue: str, seed: int, tex_dir: Path, teams=None):
    """The venue with its people kept apart: (entries without the people who move, the moving figures)."""
    Bag.sink = []
    try:
        return VENUES[venue](np.random.default_rng([seed, 20261213]), Path(tex_dir), teams), Bag.sink
    finally:
        Bag.sink = None


# ------------------------------------------------------------------------------------------------ preview
def preview(static, materials, cam, size=(1920, 540)):
    """A flat-shaded picture of the still scene through a fitted camera, with a depth buffer (cv_render's): each
    face in its surface's colour under one fixed light. No shadows, nothing clear, straight edges where the lens
    would bend them. For placing things, not for judging the look."""
    import cv_render as CVR
    import synth_camera as SC
    R, t = SC.rodrigues(cam["rvec"]), np.asarray(cam["tvec"], float)
    light = np.array([0.2, 0.5, 1.0]) / np.linalg.norm([0.2, 0.5, 1.0])
    unit = np.array([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)])
    bf = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tone = lambda c, k=1.6: tuple(int(v) for v in (np.clip(np.asarray(c, float) * k, 0, 1) ** (1 / 2.2) * 255)[::-1])   # noqa: E731
    floor_spec = materials.get(next(s["mat"] for s in static if s["role"] == V), {})
    cv = CVR.Canvas(size[0], size[1], tone(floor_spec.get("color", (0.2, 0.2, 0.2))))      # the floor runs behind the camera
    for s in static:
        spec = materials.get(s.get("mat"), {})
        if spec.get("alpha", 1.0) < 1.0 or spec.get("net"):
            continue
        col = np.array(spec.get("color", (0.8, 0.8, 0.8)), float)
        if s["kind"] == "box":
            c, sn = np.cos(s.get("yaw", 0.0)), np.sin(s.get("yaw", 0.0))
            P = (unit * s["size"]) @ np.array([[c, -sn, 0], [sn, c, 0], [0, 0, 1.0]]).T + s["loc"]
            faces = bf
        elif s["kind"] == "quad":
            P, faces = np.array(s["corners"], float), [(0, 1, 2, 3)]
            if s.get("image"):
                col = np.array((0.75, 0.75, 0.75))
        elif s["kind"] == "mesh":
            P, faces = np.array(s["verts"], float), s["faces"]
        else:
            continue
        uv = SC.project(cam, P)
        Xc = P @ R.T + t
        zc = Xc[:, 2]
        uv[np.hypot(Xc[:, 0], Xc[:, 1]) > np.maximum(zc, 0) * 1.5] = np.nan     # far off the lens's axis its formula folds back: leave out
        for f in faces:
            f = list(f)
            if not np.isfinite(uv[f]).all() or (uv[f, 0].max() < 0 or uv[f, 0].min() > size[0] or uv[f, 1].max() < 0 or uv[f, 1].min() > size[1]):
                continue
            n = np.cross(P[f[1]] - P[f[0]], P[f[2]] - P[f[0]])
            ln = np.linalg.norm(n)
            shade = 0.45 + 0.55 * abs(n @ light) / ln if ln > 0 else 1.0
            cv.poly(uv[f], zc[f], tone(col * shade, 4.0 if spec.get("emission") else 1.6), (0, 0, 0))
    return cv.img


def main():
    import argparse
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", required=True, help="match whose fitted camera and real picture to use")
    ap.add_argument("--venue", default=None, choices=list(VENUES))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tex", default="/tmp", help="folder for the boards' print")
    ap.add_argument("--motion", type=float, default=0.0, help="seconds: write --out as a clip (.mp4) of the people moving, half size")
    ap.add_argument("--start", type=float, default=30.0, help="with --motion: the match-video time the clip starts at (s)")
    ap.add_argument("--fps", type=int, default=10)
    a = ap.parse_args()
    cam = json.loads((FM.ROOT / "data/out" / a.match / "calibration.json").read_text())["camera"]
    if a.motion > 0:
        # the near furniture and the people who move, flat-shaded through the field camera; the far crowd and the hall
        # (still, and most of the faces) are left out to keep a frame to a few seconds
        import subprocess
        static, figs = cast(a.venue or pick(a.match), a.seed, Path(a.tex))
        static = FM.floor() + [s for s in static if not (s["name"].startswith("hall") or str(s.get("mat", "")).startswith("far_"))]
        half = dict(cam, fx=cam["fx"] / 2, fy=cam["fy"] / 2, cx=cam["cx"] / 2, cy=cam["cy"] / 2)
        pr = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "960x270", "-framerate", str(a.fps),
                               "-i", "-", "-c:v", "libx264", "-crf", "21", "-pix_fmt", "yuv420p", a.out], stdin=subprocess.PIPE)
        for i in range(int(a.motion * a.fps)):
            bag = Bag()
            for f in figs:
                f.bake(bag, a.start + i / a.fps)
            pr.stdin.write(preview(static + bag.objects("cast"), {**FM.MATERIALS, **MATERIALS}, half, size=(960, 270)).tobytes())
        pr.stdin.close()
        pr.wait()
        print(f"{len(figs)} moving people, {a.motion:g} s -> {a.out}")
        return
    static = FM.floor() + build(a.venue or pick(a.match), a.seed, Path(a.tex))
    img = preview(static, {**FM.MATERIALS, **MATERIALS}, cam)
    real = cv2.imread(str(FM.ROOT / "data/out" / a.match / "reference_prematch.png"))
    if real is not None:
        img = np.vstack([real, img])
    cv2.imwrite(a.out, img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    tris = sum(len(s["faces"]) for s in static if s["kind"] == "mesh")
    print(f"{len(static)} still objects, {tris:,} faces in merged meshes -> {a.out}")


if __name__ == "__main__":
    main()
