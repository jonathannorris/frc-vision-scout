"""People for the surroundings: standing, walking and seated figures, referees, drive teams.

Second version. The first figures were a tube for each leg, one for the body and straight arms held away from it,
which read as shop dummies. These are still built from lofted tubes and ellipsoids (no scanned or downloaded body, no
texture), but to a person's proportions and in a person's postures:

  body      legs with a thigh, knee, calf and ankle; shoes with a toe; hips, waist, chest and sloping shoulders as one
            loft; shoulder caps; upper arm, forearm and hand placed by where the hand should be (two-bone reach);
            neck; a head with eyes, brow and nose; narrower or wider shoulders and hips, light to heavy builds,
            children to tall adults
  stance    weight on one leg with the other knee eased, feet turned out, a walking stride; arms hanging, in
            pockets, on hips, folded, behind the back, holding a tablet, filming on a phone; head turned a little
  seated    thighs forward and shins down, hands in the lap, on a phone, or leaning forward on the knees
  clothes   T-shirt (bare forearms), long sleeves, hoodie (hood at the neck), shorts or trousers, a print on the
            back (a plain patch, or a team number as real lettering), referee stripes on body and sleeves
  hair      short, cropped, long, ponytail, bun, baseball cap, beanie, headscarf

Third version (13 Dec): people move. A figure is rigid pieces (pelvis, body, head, upper arms, forearms with hands,
thighs, shins with shoes) built in a rest posture; a Motion says where its hips, feet, hands and head are at any
moment and the pieces follow (two-bone reach for arms and legs). Standing and seated people sway from the hips and
look about; referees pace a few steps and stop; coaches shift sideways and point; a few people walk back and forth.
Everything is a fixed function of the match's time and the person's own random numbers, so the same job always
gives the same motion. Far figures (low=True) keep only legs, body, head and hair, and stay still.

    look(rng, ...) -> one person's build, clothes and posture
    person(bag, rng, x, y, yaw, pose="stand", lk=None, motion="auto", ...) adds the figure to a venue.Bag's cast
    people.py --out lineup.jpg [--seconds 10 with a .mp4] draws a row of them flat-shaded, still or moving
"""
from __future__ import annotations

import numpy as np

import people_kit

SHIRTS = {  # linear colours
    "shirt_red": (0.55, 0.03, 0.03), "shirt_blue": (0.04, 0.10, 0.45), "shirt_white": (0.80, 0.80, 0.80),
    "shirt_black": (0.012, 0.012, 0.014), "shirt_grey": (0.22, 0.22, 0.23), "shirt_purple": (0.16, 0.05, 0.30),
    "shirt_green": (0.04, 0.30, 0.07), "shirt_orange": (0.80, 0.22, 0.02), "shirt_yellow": (0.80, 0.60, 0.05),
    "shirt_navy": (0.015, 0.025, 0.09), "shirt_pink": (0.75, 0.30, 0.35), "shirt_sky": (0.25, 0.45, 0.70),
    "shirt_maroon": (0.20, 0.02, 0.04), "shirt_teal": (0.03, 0.25, 0.27),
}
PANTS = {"pants_black": (0.012, 0.012, 0.014), "pants_jeans": (0.03, 0.06, 0.16), "pants_khaki": (0.42, 0.33, 0.20),
         "pants_grey": (0.10, 0.10, 0.11), "pants_denim_light": (0.16, 0.25, 0.40)}
SKIN = {"skin_a": (0.80, 0.52, 0.40), "skin_b": (0.62, 0.38, 0.26), "skin_c": (0.35, 0.19, 0.11), "skin_d": (0.16, 0.08, 0.05)}
HAIR = {"hair_black": (0.010, 0.008, 0.007), "hair_brown": (0.06, 0.03, 0.015), "hair_blond": (0.45, 0.32, 0.12),
        "hair_grey": (0.35, 0.35, 0.35), "hair_red": (0.30, 0.07, 0.02)}
EXTRA = {
    "shoe": dict(color=(0.02, 0.02, 0.022), rough=0.6),
    "shoe_white": dict(color=(0.70, 0.70, 0.70), rough=0.6),
    "eye": dict(color=(0.02, 0.015, 0.012), rough=0.4),
    "print_white": dict(color=(0.85, 0.85, 0.85), rough=0.8),
    "print_black": dict(color=(0.01, 0.01, 0.012), rough=0.8),
    "print_yellow": dict(color=(0.85, 0.65, 0.04), rough=0.8),
    "handheld": dict(color=(0.02, 0.02, 0.025), rough=0.3),
    "handheld_screen": dict(color=(0.45, 0.55, 0.70), rough=0.3, emission=3.0),
}
MATERIALS = {
    **{k: dict(color=c, rough=0.85) for k, c in {**SHIRTS, **PANTS}.items()},
    **{k: dict(color=c, rough=0.55) for k, c in SKIN.items()},
    **{k: dict(color=c, rough=0.6) for k, c in HAIR.items()},
    **EXTRA,
}
SMOOTH = tuple(SHIRTS) + tuple(PANTS) + tuple(SKIN) + tuple(HAIR) + ("shoe", "shoe_white", "eye")
STYLES = ("short", "cropped", "long", "ponytail", "bun", "cap", "beanie", "scarf")
ARMS = ("down", "pockets", "hips", "folded", "behind", "tablet", "phone")
UP = np.array([0.0, 0.0, 1.0])


class Frame:
    """A local frame on the floor: x forward, y left, z up, standing at (x, y) and facing yaw."""

    def __init__(self, x, y, yaw, z=0.0):
        self.o = np.array([x, y, z], float)
        c, s = np.cos(yaw), np.sin(yaw)
        self.R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
        self.yaw = yaw

    def __call__(self, p):
        return np.asarray(p, float) @ self.R.T + self.o

    def dir(self, v):
        return np.asarray(v, float) @ self.R.T

    @property
    def fwd(self):
        return self.R[:, 0]


def look(rng, shirt=None, pants=None, kind=None, number=None, arms=None):
    """One person's build, clothes and posture. kind: None (anyone), "referee", "staff" (dark trousers, a tablet
    more often), "student" (younger, team shirt more often)."""
    woman = bool(rng.random() < 0.45)
    child = kind == "student" and rng.random() < 0.5 or (kind is None and rng.random() < 0.18)
    h = float(np.clip(rng.normal(1.63 if woman else 1.76, 0.065), 1.48, 1.98)) * (rng.uniform(0.86, 0.95) if child else 1.0)
    style_p = np.array([.10, .03, .40, .22, .10, .06, .04, .05]) if woman else np.array([.52, .22, .05, .02, .0, .14, .05, .0])
    top = str(rng.choice(["tee", "long", "hoodie"], p=[.55, .15, .30]))
    lk = dict(
        h=h, b=float(np.clip(rng.normal(1.0, 0.10), 0.82, 1.30)), woman=woman,
        shirt=shirt or str(rng.choice(list(SHIRTS))),
        pants=pants or str(rng.choice(list(PANTS), p=[.40, .25, .10, .15, .10])),
        skin=str(rng.choice(list(SKIN), p=[.45, .30, .15, .10])),
        hair=str(rng.choice(list(HAIR), p=[.42, .36, .10, .08, .04])),
        style=str(rng.choice(STYLES, p=style_p / style_p.sum())), hat=str(rng.choice(list(SHIRTS))),
        top=top, shorts=bool(rng.random() < 0.10), shoe=str(rng.choice(["shoe", "shoe_white"], p=[.6, .4])),
        arms=arms or str(rng.choice(ARMS, p=[.34, .12, .12, .14, .08, .08, .12])),
        lean=float(rng.normal(0.0, 0.03)), turn=float(rng.normal(0.0, 0.25)), weight=int(rng.choice([-1, 1])),
        stride=bool(rng.random() < 0.06), number=number,
        patch=None if rng.random() < 0.72 else str(rng.choice(["print_white", "print_black", "print_yellow"])),
        sit=str(rng.choice(["lap", "phone", "forward"], p=[.5, .25, .25])), stripes=False,
    )
    if kind == "referee":
        lk.update(shirt="shirt_white", pants="pants_black", top="tee", shorts=False, stripes=True, patch=None, shoe="shoe",
                  arms=arms or str(rng.choice(["hips", "behind", "tablet", "down", "folded"], p=[.25, .25, .2, .2, .1])))
    elif kind == "staff":
        lk.update(pants=pants or str(rng.choice(["pants_black", "pants_jeans", "pants_khaki"])), shorts=False,
                  arms=arms or str(rng.choice(["tablet", "down", "folded", "hips", "behind"], p=[.3, .25, .2, .15, .1])))
    if lk["patch"] and lk["patch"].split("_")[1] in lk["shirt"]:
        lk["patch"] = "print_black" if "white" in lk["shirt"] or "yellow" in lk["shirt"] else "print_white"
    return lk


# ------------------------------------------------------------------------------------------------ pieces
def _reach(S, target, l1, l2, pole):
    """Elbow (or knee) for a two-bone limb from S whose end should be at target; pole says which way it bends.
    Returns the joint and the end actually reached (the target, or as far toward it as the limb goes)."""
    d = target - S
    dist = np.linalg.norm(d)
    u = d / max(dist, 1e-9)
    dist = float(np.clip(dist, abs(l1 - l2) + 1e-3, (l1 + l2) * 0.999))
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    h = np.sqrt(max(l1 * l1 - a * a, 0.0))
    p = pole - u * (pole @ u)
    n = np.linalg.norm(p)
    p = p / n if n > 1e-9 else np.cross(u, UP)
    return S + u * a + p * h, S + u * dist


def _ref_for(a, b):
    """An axis well off the line a -> b, for a tube's oval to be measured against."""
    t = np.abs(b - a)
    return np.eye(3)[int(np.argmin(t))]


def _limb(bag, F, mat, pts, radii, n):
    pts = [np.asarray(p, float) for p in pts]
    ref = _ref_for(pts[0], pts[-1])
    bag.tube(mat, F(pts), radii, n, F.dir(ref))


def _turned_ball(bag, F, mat, centre, radii, yaw, seg, rings, keep=None, offset=(0, 0, 0)):
    """An ellipsoid whose own x axis is turned by yaw from the figure's forward (a head looks to one side)."""
    sub = type(bag)()
    sub.ball("s", offset, radii, seg, rings, keep=(lambda p: keep(p - np.asarray(offset, float))) if keep else None)
    if "s" not in sub.v:
        return
    c, s = np.cos(yaw), np.sin(yaw)
    Rz = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
    bag.add(mat, (np.array(sub.v["s"]) @ Rz.T + centre) @ F.R.T + F.o, sub.f["s"])


def _shoe(bag, F, mat, ankle, toe_dir, k):
    d = np.array([toe_dir[0], toe_dir[1], 0.0])
    d /= np.linalg.norm(d)
    heel, mid, toe = ankle - d * 0.075 * k, ankle + d * 0.07 * k, ankle + d * 0.19 * k
    pts = [[*heel[:2], 0.040 * k], [*ankle[:2], 0.048 * k], [*mid[:2], 0.040 * k], [*toe[:2], 0.026 * k]]
    bag.tube(mat, F(pts), [(0.040 * k, 0.040 * k), (0.047 * k, 0.048 * k), (0.050 * k, 0.040 * k), (0.042 * k, 0.026 * k)], 8, UP)


def _hand(bag, F, mat, wrist, along, k):
    """A flat hand continuing the forearm."""
    along = along / max(np.linalg.norm(along), 1e-9)
    pts = [wrist, wrist + along * 0.07 * k, wrist + along * 0.17 * k]
    ref = _ref_for(pts[0], pts[-1])
    bag.tube(mat, F(pts), [(0.030 * k, 0.020 * k), (0.043 * k, 0.020 * k), (0.028 * k, 0.012 * k)], 6, F.dir(ref))


def _head(bag, F, lk, c, k, low):
    """Head, face and hair about centre c (local), turned by the person's own head turn."""
    yaw = lk["turn"]
    seg, rings = (6, 4) if low else (12, 8)
    hr = np.array([0.098, 0.077, 0.118]) * k
    _turned_ball(bag, F, lk["skin"], c, hr, yaw, seg, rings)
    style = lk["style"]
    if not low:
        for s in (-1, 1):                                                           # eyes, with a brow over each
            _turned_ball(bag, F, "eye", c, np.array([0.008, 0.012, 0.008]) * k, yaw, 6, 4, offset=(0.088 * k, s * 0.031 * k, 0.012 * k))
            _turned_ball(bag, F, lk["hair"], c, np.array([0.008, 0.019, 0.005]) * k, yaw, 6, 4, offset=(0.088 * k, s * 0.032 * k, 0.034 * k))
        _turned_ball(bag, F, lk["skin"], c, np.array([0.020, 0.013, 0.024]) * k, yaw, 6, 4, offset=(0.098 * k, 0, -0.018 * k))   # nose
        for s in (-1, 1):                                                           # ears
            _turned_ball(bag, F, lk["skin"], c, np.array([0.014, 0.008, 0.024]) * k, yaw, 6, 4, offset=(-0.005 * k, s * 0.078 * k, -0.005 * k))
    cap = hr * 1.07
    cuts = {"short": lambda p: p[2] > 0.035 * k or p[0] < -0.025 * k, "cropped": lambda p: p[2] > 0.060 * k or (p[0] < -0.05 * k and p[2] > 0.0),
            "long": lambda p: p[2] > 0.030 * k or p[0] < 0.005 * k, "ponytail": lambda p: p[2] > 0.035 * k or p[0] < -0.02 * k,
            "bun": lambda p: p[2] > 0.035 * k or p[0] < -0.02 * k, "cap": lambda p: p[2] < 0.045 * k and p[0] < -0.03 * k and p[2] > -0.05 * k,
            "beanie": lambda p: p[2] < 0.02 * k and p[0] < -0.04 * k and p[2] > -0.06 * k, "scarf": None}
    if style != "scarf":
        _turned_ball(bag, F, lk["hair"], c, cap, yaw, seg, rings, keep=cuts[style], offset=(-0.008 * k, 0, 0.008 * k))
    if low:
        return
    cy, sy = np.cos(yaw), np.sin(yaw)
    back = lambda dx, dz, dy=0.0: c + np.array([cy * dx - sy * dy, sy * dx + cy * dy, dz])      # noqa: E731  head-local -> figure-local
    if style == "long":
        bag.tube(lk["hair"], F([back(-0.050 * k, 0.03 * k), back(-0.078 * k, -0.10 * k), back(-0.088 * k, -0.22 * k), back(-0.080 * k, -0.30 * k)]),
                 [(0.088 * k, 0.062 * k), (0.100 * k, 0.050 * k), (0.095 * k, 0.040 * k), (0.060 * k, 0.022 * k)], 8, F.fwd)
    elif style == "ponytail":
        bag.tube(lk["hair"], F([back(-0.085 * k, 0.045 * k), back(-0.135 * k, 0.02 * k), back(-0.140 * k, -0.10 * k), back(-0.120 * k, -0.20 * k)]),
                 [0.024 * k, 0.034 * k, 0.030 * k, 0.012 * k], 6, F.fwd)
    elif style == "bun":
        bag.ball(lk["hair"], F(back(-0.075 * k, 0.085 * k)), 0.047 * k, 8, 6)
    elif style == "cap":
        _turned_ball(bag, F, lk["hat"], c, hr * np.array([1.10, 1.12, 1.08]), yaw, seg, rings, keep=lambda p: p[2] > 0.040 * k, offset=(0, 0, 0.004 * k))
        _turned_ball(bag, F, lk["hat"], c, np.array([0.075, 0.072, 0.007]) * k, yaw, 8, 4, offset=(0.125 * k, 0, 0.050 * k))    # brim
    elif style == "beanie":
        _turned_ball(bag, F, lk["hat"], c, hr * np.array([1.10, 1.13, 1.12]), yaw, seg, rings, keep=lambda p: p[2] > 0.022 * k, offset=(-0.004 * k, 0, 0.006 * k))
    elif style == "scarf":
        _turned_ball(bag, F, lk["hat"], c, hr * np.array([1.12, 1.16, 1.10]), yaw, seg, rings, keep=lambda p: p[0] < 0.045 * k or p[2] > 0.065 * k, offset=(-0.006 * k, 0, 0.004 * k))
        bag.tube(lk["hat"], F([back(-0.01 * k, -0.07 * k), back(-0.02 * k, -0.15 * k), back(-0.02 * k, -0.22 * k)]),
                 [(0.090 * k, 0.085 * k), (0.125 * k, 0.095 * k), (0.150 * k, 0.090 * k)], 8, F.fwd, caps=(False, False))


def _rz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def _ry(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1.0, 0], [-s, 0, c]])


def _rx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1.0, 0, 0], [0, c, -s], [0, s, c]])


def _m4(R, t):
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, t
    return M


def _reach3(S, target, l1, l2, pole):
    """_reach, and the unit normal of the plane the two bones lie in (the joint's hinge)."""
    S, target, pole = np.asarray(S, float), np.asarray(target, float), np.asarray(pole, float)
    d = target - S
    dist = np.linalg.norm(d)
    u = d / max(dist, 1e-9)
    dist = float(np.clip(dist, abs(l1 - l2) + 1e-3, (l1 + l2) * 0.999))
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    h = np.sqrt(max(l1 * l1 - a * a, 0.0))
    p = pole - u * (pole @ u)
    n = np.linalg.norm(p)
    p = p / n if n > 1e-6 else np.cross(u, UP) / max(np.linalg.norm(np.cross(u, UP)), 1e-9)
    return S + u * a + p * h, S + u * dist, np.cross(u, p)


def _bone(A, B, n):
    """A bone's frame: origin at A, z along A -> B, y the hinge normal, x toward the side the joint bends to."""
    z = B - A
    z = z / np.linalg.norm(z)
    y = n - z * (n @ z)
    y = y / np.linalg.norm(y)
    return _m4(np.column_stack([np.cross(y, z), y, z]), A)


def _quat(R):
    """Rotation matrix -> quaternion (w, x, y, z)."""
    t = np.trace(R)
    if t > 0:
        s = np.sqrt(t + 1.0) * 2
        q = [0.25 * s, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s]
    else:
        i = int(np.argmax(np.diag(R)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = np.sqrt(1.0 + R[i, i] - R[j, j] - R[k, k]) * 2
        q = [0.0] * 4
        q[0], q[1 + i], q[1 + j], q[1 + k] = (R[k, j] - R[j, k]) / s, 0.25 * s, (R[j, i] + R[i, j]) / s, (R[k, i] + R[i, k]) / s
    return np.array(q)


def _smooth(u):
    u = float(np.clip(u, 0.0, 1.0))
    return u * u * (3 - 2 * u)


# ------------------------------------------------------------------------------------------------ motion
T_MAX = 1500.0            # seconds of schedule each moving person carries (a broadcast video is about 200 s)


class Wobble:
    """A smooth wandering value in about -1..1: three sines of unrelated periods."""

    def __init__(self, rng, period):
        self.w = 2 * np.pi / (period * np.array([1.0, 0.43, 0.21]) * rng.uniform(0.8, 1.25, 3))
        self.p = rng.uniform(0, 2 * np.pi, 3)

    def __call__(self, t):
        return float((np.array([0.55, 0.30, 0.15]) * np.sin(self.w * t + self.p)).sum())


class Pulses:
    """Now and then, for a moment: (weight 0..1 that eases in and out, a value -1..1 drawn for that moment)."""

    def __init__(self, rng, gap, dur):
        t, ev = rng.uniform(0, gap[1]), []
        while t < T_MAX:
            d = rng.uniform(*dur)
            ev.append((t, d, rng.uniform(-1, 1)))
            t += d + rng.uniform(*gap)
        self.t0, self.ev = np.array([e[0] for e in ev]), ev

    def __call__(self, t):
        i = int(np.searchsorted(self.t0, t, "right")) - 1
        if i < 0:
            return 0.0, 0.0
        t0, d, v = self.ev[i]
        u = (t - t0) / d
        if u >= 1:
            return 0.0, v
        ramp = min(0.35 / d, 0.5)
        return _smooth(min(u, 1 - u) / ramp), v


class Path:
    """Where a walking person is: back and forth along one line on the floor, with stops.
    axis: the line's direction on the floor (world); limits: how far along it, from the starting place, the person may
    go (m). turn: face the way they walk and turn back to where they faced when they stop (else step sideways)."""

    def __init__(self, rng, fig, axis, limits, speed, pause, min_d, turn, turn_back=1.0):
        self.ax = np.asarray(axis, float) / np.linalg.norm(axis)
        self.turn = turn
        t, s, yaw = float(rng.uniform(0, pause[1])), 0.0, 0.0
        K = [(0.0, 0.0, 0.0, False)]                  # knots: time, place along the line, heading (from the figure's own), walking to it
        while t < T_MAX:
            for _ in range(20):
                s1 = float(rng.uniform(*limits))
                if abs(s1 - s) >= min_d:
                    break
            K.append((t, s, yaw, False))
            if turn:
                head = np.arctan2(self.ax[1], self.ax[0]) + (0.0 if s1 > s else np.pi) - fig.F.yaw
                yaw1 = yaw + (head - yaw + np.pi) % (2 * np.pi) - np.pi
                t += 0.6
                K.append((t, s, yaw1, False))
                yaw = yaw1
            t += abs(s1 - s) / speed * 1.25
            K.append((t, s1, yaw, True))
            s = s1
            if turn and rng.random() < turn_back:
                home = round(yaw / (2 * np.pi)) * 2 * np.pi
                t += 0.6
                K.append((t, s, home, False))
                yaw = home
            t += float(rng.uniform(*pause))
        self.K = K
        self.t = np.array([k[0] for k in K])
        self.D = np.concatenate([[0.0], np.cumsum([abs(K[i + 1][1] - K[i][1]) for i in range(len(K) - 1)])])

    def __call__(self, t):
        """place along the line, heading, distance walked so far, how much this is a walking moment (0..1), which way"""
        i = int(np.clip(np.searchsorted(self.t, t, "right") - 1, 0, len(self.K) - 2))
        a, b = self.K[i], self.K[i + 1]
        u = _smooth((t - a[0]) / max(b[0] - a[0], 1e-6))
        s = a[1] + (b[1] - a[1]) * u
        env = _smooth(min(t - a[0], b[0] - t) / 0.35) if b[3] else 0.0
        return s, a[2] + (b[2] - a[2]) * u, self.D[i] + abs(s - a[1]), env, np.sign(b[1] - a[1])


class Motion:
    """What one person does over time. kinds:
      idle     stands: the body sways a little from the hips, the head looks about (two moving parts)
      watch    the same, livelier: someone following their robot
      seated   the same, calmer
      operate  a camera operator leaning over two fixed grips
      pacer    a referee: walks a few steps along a line, stops facing the field, looks about, now and then raises an arm
      walker   walks back and forth along a longer line with short stops
      coach    shifts sideways a step or two, points at the field now and then"""

    FULL = ("pacer", "walker", "coach", "operate")

    def __init__(self, rng, fig, kind, axis=(1.0, 0.0), limits=(-1.5, 1.5)):
        self.kind, self.fig = kind, fig
        self.amp = dict(idle=1.0, watch=1.7, seated=0.7, pacer=1.0, walker=0.8, coach=1.5, operate=.7)[kind]
        self.w = {n: Wobble(rng, p) for n, p in (("lean", 7.0), ("side", 8.0), ("twist", 10.0), ("turn", 6.0), ("nod", 5.0), ("shift", 9.0))}
        self.glance = Pulses(rng, (6.0, 22.0), (1.0, 2.5))
        self.full = kind in self.FULL
        self.path = self.gest = None
        if kind == "pacer":
            self.path = Path(rng, fig, axis, limits, rng.uniform(0.9, 1.25), (4.0, 12.0), 1.0, True)
            self.gest = Pulses(rng, (12.0, 35.0), (1.2, 2.5))
        elif kind == "walker":
            self.path = Path(rng, fig, axis, limits, rng.uniform(1.0, 1.4), (1.0, 7.0), 3.0, True, turn_back=0.5)
        elif kind == "coach":
            self.path = Path(rng, fig, axis, limits, rng.uniform(0.4, 0.6), (3.0, 10.0), 0.25, False)
            self.gest = Pulses(rng, (6.0, 18.0), (1.2, 3.0))
        self.step = (0.17 if kind != "coach" else 0.06) * fig.lk["h"]        # half a step's length

    def state(self, t):
        a, w = self.amp, self.w
        gw, gv = self.glance(t)
        st = dict(lean=0.020 * a * w["lean"](t), side=0.012 * a * w["side"](t), twist=0.05 * a * w["twist"](t),
                  turn=0.22 * a * w["turn"](t) + 0.6 * gw * gv, nod=0.05 * w["nod"](t))
        if self.kind == "operate":
            # Keep both feet planted. The full rig recomputes elbow bends
            # as the shoulders move, while the grips stay on the tripod.
            st["turn"] *= .26
            st["nod"] += .08
            return st
        if not self.full:
            return st
        s, yaw, D, env, sgn = self.path(t)
        f = self.fig
        way = np.array([1.0, 0.0, 0.0]) if self.path.turn else np.append(f.F.R[:2, :2].T @ self.path.ax, 0.0) * sgn   # figure-local
        ph = D / (4 * self.step)
        foot, hand = {}, {}
        for sd in (1, -1):
            c = (ph + (0.0 if sd > 0 else 0.5)) % 1.0
            if c < 0.5:                                    # on the ground, going back as the body goes forward
                x, z = self.step * (1 - 4 * c), 0.0
            else:
                u = (c - 0.5) * 2
                x, z = self.step * (-1 + 2 * (0.5 - 0.5 * np.cos(np.pi * u))), 0.085 * f.lk["h"] * 0.6 * np.sin(np.pi * u)
            foot[sd] = (way * x + [0, 0, z]) * env
            hand[sd] = -0.6 * self.step * np.cos(2 * np.pi * c) * env * (1.0 if self.path.turn else 0.0)
        st.update(root=(self.path.ax * s, yaw), foot=foot, hand=hand, shift=0.02 * w["shift"](t) * (1 - env),
                  bob=-0.012 * f.lk["h"] * (0.5 - 0.5 * np.cos(4 * np.pi * ph)) * env, lean=st["lean"] + 0.03 * env * (1.0 if self.path.turn else 0.0))
        if self.gest is not None:
            g, v = self.gest(t)
            st["gest"] = {1 if v > 0 else -1: (g * (1 - env), "point" if self.kind == "coach" or abs(v) < 0.6 else "raise")}
        return st


# ------------------------------------------------------------------------------------------------ the figure
ARM_BONES = ("uarm1", "farm1", "uarm-1", "farm-1")
LEG_BONES = ("thigh1", "shin1", "thigh-1", "shin-1")
BONES = ("pelvis", "torso", "head") + ARM_BONES + LEG_BONES


class Figure:
    """One person: rigid pieces (pelvis, body, head, upper arms, forearms with hands, thighs, shins with shoes) and
    where each is at any moment. Built once in a rest posture; a motion, if the person has one, moves the pieces.

    Rigs: a still person is one lump. A swaying person (idle, watch, seated) has two moving pieces, the body with its
    arms and the head, over a still lower half. A walking person (pacer, walker, coach) has all eleven."""

    def __init__(self, rng, x, y, yaw, pose="stand", lk=None, z=0.0, seat=0.45, low=False, stripes=False, motion="auto"):
        lk = dict(lk or look(rng))
        if stripes:
            lk.update(look(rng, kind="referee"), h=lk["h"], b=lk["b"])
        self.lk, self.low, self.sit = lk, low, pose != "stand"
        H = lk["h"]
        self.k = k = H / 1.70
        self.w = w = k * lk["b"]
        self.F = Frame(x, y, yaw + rng.normal(0, 0.12), z)
        self.thigh, self.shin = 0.236 * H, 0.233 * H       # a little more than hip to ankle, so a standing knee is eased, not locked
        self.l1, self.l2, self.T = 0.172 * H, 0.150 * H, 0.320 * H
        self.sw, self.hw = (0.93, 1.07) if lk["woman"] else (1.04, 0.97)
        self.loose = 1.10 if lk["top"] == "hoodie" else 1.0
        self.r = {}                                         # this person's own small random offsets, drawn once
        if not self.sit:
            side = lk["weight"]
            self.stride = bool(lk["stride"] and not low and not isinstance(motion, dict))
            self.hip0 = np.array([0.0, side * 0.022 * k, 0.530 * H - (0.025 * H if self.stride else 0.0)])
            self.foot0, self.toe = {}, {}
            for s in (-1, 1):
                out = s * (0.085 * w + rng.uniform(0.0, 0.045))
                fx = (0.30 * k * s * side if self.stride else rng.normal(0, 0.025)) + (0.0 if s == side or self.stride else rng.uniform(0.02, 0.09))
                self.foot0[s] = np.array([fx, out, 0.075 * k + (0.05 * k if self.stride and s != side else 0.0)])
                self.toe[s] = [1.0, s * rng.uniform(0.08, 0.28), 0.0]
            self.hip_off = {s: np.array([0.0, s * 0.088 * w, -0.03 * H]) for s in (-1, 1)}
            self.knee_pole = {s: np.array([1.0, s * 0.10, 0.0]) for s in (-1, 1)}
            self.lean0 = lk["lean"] + (0.04 if self.stride else 0.0)
            self.r["hang"] = {s: (rng.normal(0, 0.03), rng.uniform(0, 0.02)) for s in (-1, 1)}
        else:
            self.stride = False
            self.hip0 = np.array([0.0, 0.0, seat + 0.085 * w])
            self.hip_off = {s: np.array([0.02, s * 0.090 * w, -0.01]) for s in (-1, 1)}
            self.foot0 = {s: np.array([0.02 + 0.238 * H + rng.uniform(-0.10, 0.10) * k, s * (0.090 * w + rng.uniform(0.0, 0.07) * k + rng.uniform(-0.02, 0.04)),
                                       0.075 * k]) for s in (-1, 1)}
            self.toe = {s: [1.0, s * rng.uniform(0.0, 0.3), 0.0] for s in (-1, 1)}
            self.knee_pole = {s: np.array([1.0, 0.0, 1.2]) for s in (-1, 1)}
            self.lean0 = {"lap": rng.uniform(-0.06, 0.04), "phone": rng.uniform(0.02, 0.10), "forward": rng.uniform(0.22, 0.38)}[lk["sit"]]
            self.r["lap"] = {s: (rng.uniform(0.45, 0.75), rng.uniform(0.04, 0.12)) for s in (-1, 1)}
        self.sh_l = {s: self.spine_l(0.86) + [0, s * 0.198 * self.sw * w * self.loose, 0] for s in (-1, 1)}
        self.neck_l = self.spine_l(1.0)
        self.head_c = np.array([0.018 * k, 0.0, 0.153 * k]) + ([0.02 * k, 0, -0.01 * k] if self.sit and lk["sit"] == "phone" else [0, 0, 0])
        if motion == "auto":
            motion = None if low else ("seated" if self.sit else "idle")
        if isinstance(motion, str):
            motion = dict(kind=motion)
        self.motion = Motion(rng, self, **motion) if motion else None
        self.rig = None if self.motion is None else ("full" if self.motion.full else "sway")
        self.rest = self.solve({})
        self._build(rng)
        self.coat = {}                                      # piece -> modelled clothes and skin (people_kit.py), when in use
        if people_kit.KIT is not None and not (low and self.rig is None):
            people_kit.KIT.dress(self)

    # -- where everything is
    def spine_l(self, f):
        """A point of the spine in the body's own frame (f = 0 at the hips, 1 at the neck's base): straight up, rounded a little."""
        return np.array([-0.015 * self.k * np.sin(np.pi * min(max(f, 0.0), 1.0)), 0.0, f * self.T])

    def _goal(self, s, hipc, Rt, S, st):
        """Where one hand goes, which way its elbow points, and whether the hand shows."""
        lk, k, w, H = self.lk, self.k, self.w, self.lk["h"]
        sp = lambda f: hipc + Rt @ self.spine_l(f)     # noqa: E731
        pole, hand, arms = np.array([-0.5, s * 0.8, -0.3]), True, lk["arms"]
        if lk.get("cheering") in (s, "both"):
            tgt, pole = S + [.161*k, s*.059*k, .42*k], np.array([.3, s*.8, -.3])
        elif self.sit:
            if lk["sit"] == "phone":
                tgt, pole = S + [0.27 * k, -s * 0.13 * k, -0.20 * k], np.array([-0.2, s * 0.6, -0.8])
            elif lk["sit"] == "forward":
                tgt, pole = np.array([hipc[0] + self.thigh * 0.80, s * 0.07 * k, hipc[2] + 0.10 * k]), np.array([0.0, s * 1.0, -0.3])
            else:
                lx, ly = self.r["lap"][s]
                tgt, pole = np.array([hipc[0] + self.thigh * lx, s * ly * k, hipc[2] + 0.105 * w]), np.array([-0.6, s * 0.7, -0.2])
        elif arms == "pockets":
            tgt, hand = hipc + [0.075 * w, s * 0.150 * w, 0.03 * H], False
        elif arms == "hips":
            tgt, pole = hipc + [0.02 * w, s * 0.185 * w, 0.085 * H], np.array([-0.55, s * 1.0, 0.0])
        elif arms == "folded":
            tgt, pole = np.array([sp(0.5)[0] + 0.140 * w, hipc[1] + s * 0.015 * w, S[2] - 0.150 * H + s * 0.016 * k]), np.array([-0.2, s * 1.0, -0.6])
        elif arms == "behind":
            tgt, pole = hipc + [-0.135 * w, s * 0.03 * w, 0.035 * H], np.array([-0.3, s * 1.0, 0.1])
        elif arms == "tablet":
            tgt, pole = sp(0.42) + [0.285 * k, s * 0.105 * k, 0.0], np.array([-0.4, s * 0.8, -0.6])
        elif arms == "operate":
            point = np.asarray(lk["grips"][0 if s == 1 else 1])
            tgt = self.F.R.T @ (point - self.F.o)
            pole = np.array([-.13, s*.39, -1.])
        elif arms == "photo":
            tgt = sp(.98) + [.247*k,s*.083*k,(.097 if s < 0 else .062)*k]
            pole = np.array([-.05, s*.54, -.8])
        elif arms == "phone" and s == lk["weight"]:
            tgt, pole = sp(0.93) + [0.330 * k, s * 0.060 * k, 0.03 * k], np.array([0.0, s * 0.7, -0.9])
        else:                                               # hanging: a little out from the body, the elbow eased
            sway, out = self.r["hang"][s]
            tgt = S + [0.045 * k + sway + (0.14 * k * -s * lk["weight"] if self.stride else 0.0) + st.get("hand", {}).get(s, 0.0),
                       s * (0.040 * w + out), -(self.l1 + self.l2) * 0.985]
            pole = np.array([-1.0, s * 0.25, 0.0])
        g, what = st.get("gest", {}).get(s, (0.0, None))
        if g > 0:
            reach = (self.l1 + self.l2) * 0.93
            t2, p2 = (S + [reach * 0.96, s * 0.06, reach * 0.12], np.array([0.0, s * 0.3, -1.0])) if what == "point" else \
                     (S + [reach * 0.20, s * 0.12, reach * 0.95], np.array([1.0, s * 0.3, 0.0]))
            tgt, pole = tgt + (t2 - tgt) * g, pole + (p2 - pole) * g
        return np.asarray(tgt, float), pole, hand

    def solve(self, st, only=None):
        """Each piece's place in the figure's own frame at one moment: {bone: 4x4}, plus the joints (under "j")."""
        lk = self.lk
        hipc = self.hip0 + [0.0, st.get("shift", 0.0), st.get("bob", 0.0)]
        Rt = _rz(st.get("twist", 0.0)) @ _ry(self.lean0 + st.get("lean", 0.0)) @ _rx(st.get("side", 0.0))
        neck = hipc + Rt @ self.neck_l
        nod0 = -0.8 * self.lean0 if self.sit else 0.0       # a seated person leaning forward still looks ahead
        out = dict(pelvis=_m4(np.eye(3), hipc), torso=_m4(Rt, hipc),
                   head=_m4(Rt @ _rz(lk["turn"] + st.get("turn", 0.0)) @ _ry(nod0 + st.get("nod", 0.0)), neck))
        if only:
            return out
        j = dict(hipc=hipc, Rt=Rt, neck=neck)
        for s in (-1, 1):
            Hj = hipc + self.hip_off[s]
            Kn, An, n = _reach3(Hj, self.foot0[s] + st.get("foot", {}).get(s, 0.0), self.thigh, self.shin, self.knee_pole[s])
            out[f"thigh{s}"], out[f"shin{s}"] = _bone(Hj, Kn, n), _bone(Kn, An, n)
            S = hipc + Rt @ self.sh_l[s]
            tgt, pole, hand = self._goal(s, hipc, Rt, S, st)
            E, Wr, n2 = _reach3(S, tgt, self.l1, self.l2, pole)
            out[f"uarm{s}"], out[f"farm{s}"] = _bone(S, E, n2), _bone(E, Wr, n2)
            j[s] = dict(Hj=Hj, Kn=Kn, An=An, S=S, E=E, Wr=Wr, hand=hand)
        out["j"] = j
        return out

    def root(self, st):
        """The whole figure's move and turn in the world at one moment, as a 4x4 applied after its own frame."""
        off, yaw = st.get("root", ((0.0, 0.0), 0.0))
        return _m4(np.eye(3), [off[0], off[1], 0.0]) @ _m4(self.F.R, self.F.o) @ _m4(_rz(yaw), [0, 0, 0])

    def world(self, t, only=None):
        """{bone: 4x4 in the world} at time t (seconds)."""
        st = self.motion.state(t) if self.motion else {}
        M, W = self.solve(st, only), self.root(st)
        return {b: W @ M[b] for b in M if b != "j"}

    # -- the pieces themselves
    def _build(self, rng):
        from venue import Bag
        lk, k, w, H, low = self.lk, self.k, self.w, self.lk["h"], self.low
        I = Frame(0.0, 0.0, 0.0)
        B = {b: Bag() for b in BONES}
        j = self.rest["j"]
        n, ln = (6, 6) if low else (12, 10)
        full = self.rig == "full"
        shin_mat = lk["skin"] if lk["shorts"] else lk["pants"]
        for s in (-1, 1):
            Hj, Kn, An = j[s]["Hj"], j[s]["Kn"], j[s]["An"]
            top = Hj + [0, 0, 0.04 * H] if not self.sit else Hj
            _limb(B[f"thigh{s}"], I, lk["pants"], [top, Hj + (Kn - Hj) * 0.45, Kn + (Hj - Kn) * 0.06], [0.090 * w, 0.080 * w, 0.060 * w], ln)
            if not (self.sit and low):
                _limb(B[f"shin{s}"], I, shin_mat, [Kn + (Hj - Kn) * 0.06, Kn + (An - Kn) * 0.30, Kn + (An - Kn) * 0.75, An],
                      [0.058 * w, 0.058 * w * (0.92 if lk["shorts"] else 1.0), 0.044 * w, 0.038 * k], ln)
            if not low:
                _shoe(B[f"shin{s}"], I, lk["shoe"], An, self.toe[s], k)
            if full:                                       # a ball in each knee, so a bending joint shows no gap
                B[f"shin{s}"].ball(lk["pants"], Kn, 0.060 * w, 8, 6)
        spine = lambda f: j["hipc"] + j["Rt"] @ self.spine_l(f)      # noqa: E731
        belly = 1.0 + max(lk["b"] - 1.0, 0.0) * 1.6
        sw, hw, loose = self.sw, self.hw, self.loose
        B["pelvis"].tube(lk["pants"], [spine(-0.16), spine(0.0), spine(0.22)],
                         [(0.150 * hw * w, 0.105 * w), (0.172 * hw * w, 0.120 * w), (0.152 * w, 0.110 * w * belly)], n, (1.0, 0, 0))
        radii = [(0.180 * hw * w * loose, 0.128 * w * belly * loose), (0.162 * w * loose, 0.118 * w * belly * loose),
                 (0.186 * sw * w * loose, 0.128 * w * loose), (0.200 * sw * w * loose, 0.112 * w * loose),
                 (0.140 * sw * w, 0.088 * w), (0.060 * k, 0.062 * k)]
        pts = [spine(f) for f in (0.10, 0.30, 0.56, 0.80, 0.92, 1.0)]
        if lk["stripes"]:
            B["torso"].striped_tube(("shirt_black", "shirt_white"), pts, radii, lk.get("stripe_count",16), (1.0, 0, 0))
        else:
            B["torso"].tube(lk["shirt"], pts, radii, n, (1.0, 0, 0))
        if lk["top"] == "hoodie" and n > 6:                # the hood, lying on the back of the neck
            B["torso"].ball(lk["shirt"], spine(0.93) + [-0.075 * k, 0, 0.0], np.array([0.070, 0.105, 0.060]) * k, 8, 6)
        # neck, head and hair, in the head's own frame (its origin is the neck's base)
        hl = dict(lk, turn=0.0)
        _limb(B["head"], I, lk["skin"], [np.array([0, 0, -0.03 * k]), self.head_c - [0.01 * k, 0, 0.07 * k]], [0.050 * k, 0.047 * k], 8)
        _head(B["head"], I, hl, self.head_c, k, low)
        if lk.get("headset"):
            h = self.head_c
            for s in (-1,1):
                B["head"].ball("handheld", h+[0,s*.088*k,.003], [.049*k,.024*k,.055*k], 8, 5)
            B["head"].tube("handheld", [h+[0,.101*k*np.cos(a),.134*k*np.sin(a)]
                                        for a in np.linspace(0,np.pi,9)], [.012*k]*9, 5)
            B["head"].tube("handheld", [h+[0.,-.094,.007],h+[.093,-.085,-.04],
                                        h+[.117,-.024,-.044]],[.005]*3,5)
        self.text = None
        if low and lk.get("crowd"):
            # One bend and four sides are enough at the back of the hall.
            # Keep the elbow solved for this pose, including the hands up
            # in the standing groups. These weld into the static row.
            for s in (-1, 1):
                S, E, Wr = j[s]["S"], j[s]["E"], j[s]["Wr"]
                arm = lk["shirt"] if lk["top"] != "tee" else lk["skin"]
                B["torso"].tube(lk["shirt"], [S, E], [.071*w, .051*w], 4, _ref_for(S, E))
                B["torso"].tube(arm, [E, Wr], [.052*w, .036*w], 4, _ref_for(E, Wr))
                if lk.get("cheering") in (s, "both"):
                    B["torso"].tube(lk["skin"], [Wr, Wr + [0,0,.102*k]], [.04*w, .051*w], 4)
            if lk["style"] in ("ponytail", "long"):
                B["head"].tube(lk["hair"], [self.head_c + [-.05,0,.03],
                                            self.head_c + [-.098,0,-.21]], [.083*k,.044*k], 5, (1,0,0))
        if not low:
            self._back_print(B["torso"], spine)
            if lk.get("radio"):
                belt = spine(.165)
                B["torso"].tube("pants_black",[belt-[0,0,.02],belt+[0,0,.027]],
                                [(.195*w,.139*w*belly)]*2,12,(1,0,0))
                pack = belt+[-.104*w,.136*w,.021*k]
                B["torso"].box("handheld", *pack, .068,.079,.108)
                B["torso"].tube("handheld",[pack+[0,0,.096],pack+[0,.026,.245]], [.008,.005],5)
            if lk.get("strap"):
                B["torso"].tube("tripod",[spine(f)+[-.148*w,(f-.56)*.369*w,0]
                                          for f in (.95,.77,.53,.33,.1)],[(.019,.028)]*5,6)
            hold = None
            for s in (-1, 1):
                S, E, Wr = j[s]["S"], j[s]["E"], j[s]["Wr"]
                shirt, long = lk["shirt"], lk["top"] != "tee"
                B["torso"].ball(shirt if not lk["stripes"] else "shirt_white", S + [0, -s * 0.020 * w, -0.022 * k], 0.052 * w * loose, 8, 6)
                cut = S + (E - S) * 0.62
                ua, fa = B[f"uarm{s}"], B[f"farm{s}"]
                if lk["stripes"]:
                    stripes = 12 if lk.get("stripe_count",16)>16 else 8
                    ua.striped_tube(("shirt_black", "shirt_white"), [S, cut], [(0.051 * w, 0.051 * w), (0.050 * w, 0.050 * w)], stripes, _ref_for(S, cut))
                else:
                    _limb(ua, I, shirt, [S, cut] if not long else [S, cut, E], [0.051 * w * loose, 0.050 * w * loose] + ([0.045 * w * loose] if long else []), 8)
                if long:
                    _limb(fa, I, shirt, [E, E + (Wr - E) * 0.5, Wr], [0.046 * w * loose, 0.043 * w * loose, 0.036 * w * loose], 8)
                else:
                    _limb(ua, I, lk["skin"], [cut, E], [0.044 * w, 0.040 * w], 8)
                    _limb(fa, I, lk["skin"], [E, E + (Wr - E) * 0.35, Wr], [0.040 * w, 0.041 * w, 0.028 * w], 8)
                if full:
                    fa.ball(shirt if long else lk["skin"], E, (0.046 * loose if long else 0.041) * w, 8, 6)
                if j[s]["hand"]:
                    _hand(fa, I, lk["skin"], Wr, Wr - E, k)
                if not self.sit and lk["arms"] == "phone" and s == lk["weight"]:
                    c = Wr + [0.02 * k, 0, 0.09 * k]
                    fa.box("handheld", c[0], c[1], c[2] - 0.075, 0.012, 0.075, 0.15)
            if self.sit and lk["sit"] == "phone":
                hold = (j[1]["S"] + j[-1]["S"]) / 2 + [0.30 * k, 0, -0.19 * k]
                B["torso"].box("handheld", hold[0], hold[1], hold[2], 0.075, 0.15, 0.010)
            elif not self.sit and lk["arms"] == "tablet":
                c = spine(0.42) + [0.330 * k, 0, 0.03 * k]
                B["torso"].box("handheld", c[0], c[1], c[2], 0.19, 0.26, 0.012)
                B["torso"].box("handheld_screen", c[0], c[1], c[2] + 0.012, 0.17, 0.24, 0.002)
            elif not self.sit and lk["arms"] == "photo":
                c = spine(.98)+[.233*k,0,.122*k]
                B["torso"].box("handheld", c[0], c[1], c[2]-.054*k, .084*k,.163*k,.117*k)
                B["torso"].tube("handheld", [c+[u*k,0,0] for u in (.018,.145,.164)],
                                [.052*k,.052*k,.067*k],10,(0,0,1))
                B["torso"].tube("handheld_screen",[c-[.041,0,0],c-[.047,0,0]],[.031*k]*2,6)
        # which piece each bone's geometry rides on
        if self.rig == "full":
            ride = {b: b for b in BONES}
        elif self.rig == "sway":
            ride = {b: "torso" if b in ARM_BONES else ("pelvis" if b in LEG_BONES else b) for b in BONES}
        else:
            ride = {b: "pelvis" for b in BONES}
        self.pieces = {}                                    # piece -> {surface: (verts in the piece's own frame, faces)}
        head_rest = self.rest["head"]
        for b in BONES:
            for mat, vs in B[b].v.items():
                V = np.array(vs, float)
                if b == "head":                             # built in its own frame: to the figure's first
                    V = V @ head_rest[:3, :3].T + head_rest[:3, 3]
                M = self.rest[ride[b]]
                V = (V - M[:3, 3]) @ M[:3, :3]
                grp = self.pieces.setdefault(ride[b], {})
                if mat in grp:
                    v0, f0 = grp[mat]
                    grp[mat] = (np.vstack([v0, V]), f0 + [[len(v0) + i for i in f] for f in B[b].f[mat]])
                else:
                    grp[mat] = (V, [list(f) for f in B[b].f[mat]])
        if self.text is not None:                           # lettering rides on the body
            Mt = self.rest[ride["torso"]]
            self.text["local"] = np.linalg.inv(Mt) @ self.text["rest"]

    def _back_print(self, bag, spine):
        """A print on the back of the shirt: a team number in lettering, or a plain patch."""
        lk, k, w = self.lk, self.k, self.w
        c = spine(0.58)
        depth = 0.128 * w * self.loose + 0.006
        if lk.get("number"):
            M = np.eye(4)
            M[:3, 0], M[:3, 1], M[:3, 2] = [0, -1, 0], [0, 0, 1], [-1, 0, 0]
            M[:3, 3] = c + [-depth, 0, lk.get("number_rise",0.02) * k]
            mat = "print_black" if any(t in lk["shirt"] for t in ("white", "yellow", "sky", "pink", "orange")) else "print_white"
            self.text = dict(body=str(lk["number"]), height=lk.get("number_size",0.105) * k, mat=mat, rest=M)
            if lk.get("shirt_print"):
                # Small bars of ink on the back of a team shirt. Keep them
                # attached to the torso as it leans, turns or walks.
                for x,z,wid,hgt in lk["shirt_print"]:
                    bag.add(mat,[c + [-depth, k*(x+a*wid*.5), k*(z+b*hgt*.5)]
                                 for a,b in ((1,-1),(-1,-1),(-1,1),(1,1))],[[0,1,2,3]])
        elif lk.get("shirt_print"):
            for x,z,wid,hgt in lk["shirt_print"]:
                bag.add(lk.get("patch") or "print_white",
                        [c + [-depth, k*(x+a*wid*.5), k*(z+b*hgt*.5)]
                         for a,b in ((1,-1),(-1,-1),(-1,1),(1,1))],[[0,1,2,3]])
        elif lk.get("patch"):
            hw_, hh = 0.085 * k, 0.050 * k
            bag.add(lk["patch"], [c + [-depth, sy * hw_, 0.03 * k + sz * hh] for sy, sz in ((1, -1), (-1, -1), (-1, 1), (1, 1))], [[0, 1, 2, 3]])

    # -- into the scene
    def bake(self, bag, t=0.0, only=None):
        """Add the figure as it stands at time t to a venue.Bag (only: just these pieces)."""
        if people_kit.KIT is not None and self.low and self.rig is None:
            bag.extra.append(dict(people_kit.KIT.stand_in(self), name=f"person_{len(bag.extra)}", role="venue"))
            return
        W = self.world(t)
        for piece, coat in self.coat.items():
            if not only or piece in only:
                bag.extra.append(dict(people_kit.sewn(coat), kind="mover", name=f"person_{len(bag.extra)}_{piece}", role="venue",
                                      frames=[0], loc=[np.round(W[piece][:3, 3], 4).tolist()],
                                      quat=[np.round(_quat(W[piece][:3, :3]), 5).tolist()], kids=[]))
        for piece, grp in self.pieces.items():
            if only and piece not in only:
                continue
            M = W[piece]
            for mat, (V, faces) in grp.items():
                bag.add(mat, V @ M[:3, :3].T + M[:3, 3], faces)
        piece = "torso" if "torso" in self.pieces else "pelvis"
        if self.text is not None and (not only or piece in only):
            bag.extra.append(dict(kind="text", name=f"backnum_{len(bag.extra)}", body=self.text["body"], height=self.text["height"],
                                  matrix=(W[piece] @ self.text["local"]).tolist(), mat=self.text["mat"], role="venue"))

    def emit(self, bag, name, clock, smooth=()):
        """Still pieces go into the bag; moving ones come back as job entries (kind "mover") with their keys.
        clock: dict(bf=[render frames], t=[seconds]) or None (then everything is still, as at t = 0)."""
        if self.rig is None or not clock:
            self.bake(bag, clock["t"][0] if clock else 0.0)
            return []
        still = ("pelvis",) if self.rig == "sway" else ()
        if still:
            self.bake(bag, 0.0, only=still)
        moving = [p for p in dict.fromkeys([*self.pieces, *self.coat]) if p not in still]
        bf, ts = clock["bf"], clock["t"]
        pick = sorted(set(range(0, len(bf), clock.get("step", 1))) | {len(bf) - 1})
        only = ("torso", "head") if self.rig == "sway" else None
        Ws = [self.world(ts[i], only) for i in pick]
        out = []
        for p in moving:
            vals = np.zeros((len(pick), 7))
            for n_, W in enumerate(Ws):
                q = _quat(W[p][:3, :3])
                if n_ and q @ vals[n_ - 1, 3:] < 0:
                    q = -q
                vals[n_, :3], vals[n_, 3:] = W[p][:3, 3], q
            keep = _thin(np.array([bf[i] for i in pick], float), vals)
            verts, faces, fmat, flat, mats = [], [], [], [], list(self.pieces.get(p, {}))
            for mi, mat in enumerate(mats):
                V, fs = self.pieces[p][mat]
                n0 = len(verts)
                verts += np.round(V, 4).tolist()
                for f in fs:
                    if mat not in smooth:
                        flat.append(len(faces))
                    faces.append([n0 + i for i in f])
                    fmat.append(mi)
            kids = []
            if p == "torso" and self.text is not None:
                kids.append(dict(kind="text", name=f"{name}_num", body=self.text["body"], height=self.text["height"],
                                 matrix=self.text["local"].tolist(), mat=self.text["mat"]))
            sheet = {}
            if p in self.coat:                              # modelled clothes, with their place on the pictures
                n0, m0, coat = len(verts), len(mats), people_kit.sewn(self.coat[p])
                sheet = dict(uv=[0.0] * (2 * sum(len(f) for f in faces)) + coat["uv"])
                verts, mats = verts + coat["verts"], mats + coat["mats"]
                faces, fmat = faces + [[n0 + i for i in f] for f in coat["faces"]], fmat + [m0 + i for i in coat["fmat"]]
            out.append(dict(kind="mover", name=f"{name}_{p}", role="venue", verts=verts, faces=faces, fmat=fmat, mats=mats, flat=flat, **sheet,
                            frames=[int(bf[pick[i]]) for i in keep], loc=np.round(vals[keep, :3], 4).tolist(),
                            quat=np.round(vals[keep, 3:], 5).tolist(), kids=kids))
        return out


def _thin(fr, vals, tol_loc=0.003, tol_q=0.004, reach=40):
    """Indices of the keys worth keeping: the rest lie within the tolerances of a straight line between kept ones."""
    n = len(fr)
    if n <= 2:
        return list(range(n)) if n < 2 or np.abs(vals[0] - vals[-1]).max() > 1e-6 else [0]
    keep, i = [0], 0
    while i < n - 1:
        best = i + 1
        for j in range(i + 2, min(i + reach, n - 1) + 1):
            u = ((fr[i + 1:j] - fr[i]) / (fr[j] - fr[i]))[:, None]
            err = np.abs(vals[i] + u * (vals[j] - vals[i]) - vals[i + 1:j])
            if err[:, :3].max() > tol_loc or err[:, 3:].max() > tol_q:
                break
            best = j
        keep.append(best)
        i = best
    if len(keep) == 2 and np.abs(vals[0] - vals[-1]).max() < 1e-6 and np.abs(vals - vals[0]).max() < 1e-6:
        return [0]
    return keep


def person(bag, rng, x, y, yaw, pose="stand", lk=None, z=0.0, seat=0.45, low=False, stripes=False, motion="auto"):
    """One figure with its feet (or, seated, the floor under its seat) at (x, y, z), facing yaw.
    motion: "auto" (a standing person sways and looks about, a seated one less so, a far plain one is still), None
    (still), or a Motion kind with its settings, e.g. dict(kind="pacer", axis=(1, 0), limits=(-1.5, 1.5)).
    The figure joins the bag's cast and is put into the scene when the bag is written out (venue.Bag.objects)."""
    fig = Figure(rng, x, y, yaw, pose, lk, z, seat, low, stripes, motion)
    if fig.rig is None or not hasattr(bag, "figures"):
        fig.bake(bag)
    else:
        bag.figures.append(fig)
    return fig


# ------------------------------------------------------------------------------------------------ preview
def lineup(seed=3, yaw=-np.pi / 2, y=0.0):
    """A row of figures for looking at: every arm posture and hair style, referees, a coach, someone walking, seated
    ones. Returns the figures (not yet in any scene), the chairs' bag, and the row's length."""
    import venue as VN
    rng = np.random.default_rng(seed)
    bag = VN.Bag()
    x = 0.0
    for i, arms in enumerate(ARMS):
        lk = look(rng, arms=arms, number=(610 if i % 3 == 0 else None))
        lk["style"] = STYLES[i % len(STYLES)]
        person(bag, rng, x, y, yaw, lk=lk, motion="watch" if i % 2 else "idle")
        x += 0.95
    for kind in ("referee", "referee"):
        person(bag, rng, x + 1.0, y, yaw, lk=look(rng, kind=kind), motion=dict(kind="pacer", axis=(1, 0), limits=(-1.2, 1.2)))
        x += 2.6
    person(bag, rng, x, y, yaw, lk=look(rng, kind="staff", arms="folded"), motion=dict(kind="coach", axis=(1, 0), limits=(-0.45, 0.45)))
    x += 1.2
    person(bag, rng, 2.0, y - np.sin(yaw) * 1.6, yaw, lk=look(rng, arms="down"), motion=dict(kind="walker", axis=(1, 0), limits=(-2.0, x - 2.0)))
    for sit in ("lap", "phone", "forward"):
        lk = look(rng)
        lk["sit"] = sit
        VN.seated(bag, rng, x, y, yaw, lk)
        x += 0.95
    figs, bag.figures = bag.figures, []
    return figs, bag, x


def main():
    import argparse
    import subprocess
    import cv2
    import hub_cams as HC
    import venue as VN
    ap = argparse.ArgumentParser(description="Draw a row of figures flat-shaded, from the front and from behind, for shaping them without a render.")
    ap.add_argument("--out", required=True, help="a picture (.jpg), or with --seconds a clip (.mp4) of them moving")
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--seconds", type=float, default=0.0)
    ap.add_argument("--fps", type=int, default=15)
    a = ap.parse_args()
    rows = [lineup(a.seed, yaw) for yaw in (-np.pi / 2, np.pi / 2)]        # facing the viewer, then facing away
    R = HC._rotation(*np.radians([90.0, 2.0, 0.0]))

    def frame(t):
        out = []
        for figs, chairs, length in rows:
            bag = VN.Bag()
            for f in figs:
                f.bake(bag, t)
            static = [dict(kind="box", name="floor", loc=[6, 1, -0.05], size=[40, 30, 0.1], mat="concrete", role="venue")] + chairs.objects("c") + bag.objects("p")
            cam = dict(fx=1000.0, fy=1000.0, cx=959.5, cy=269.5, k=[0.0, 0.0, 0.0], rvec=HC._rvec(R).tolist(),
                       tvec=(-R @ np.array([(length - 0.95) / 2, -8.0, 1.15])).tolist())
            out.append(VN.preview(static, VN.MATERIALS, cam))
        return np.vstack(out)

    if a.seconds <= 0:
        cv2.imwrite(a.out, frame(0.0), [cv2.IMWRITE_JPEG_QUALITY, 92])
    else:
        n = int(a.seconds * a.fps)
        pr = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1920x1080", "-framerate", str(a.fps),
                               "-i", "-", "-vf", "scale=1280:-2", "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", a.out], stdin=subprocess.PIPE)
        for i in range(n):
            pr.stdin.write(frame(i / a.fps).tobytes())
        pr.stdin.close()
        pr.wait()
    print(f"{sum(len(f) for figs, _, _ in rows[:1] for fig in figs for g in fig.pieces.values() for _, f in g.values()):,} faces in the row -> {a.out}")


if __name__ == "__main__":
    main()
