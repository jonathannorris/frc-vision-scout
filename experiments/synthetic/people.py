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

Nobody moves. Far figures (low=True) keep only legs, body, head and hair.

    look(rng, ...) -> one person's build, clothes and posture
    person(bag, rng, x, y, yaw, pose="stand", lk=None, ...) adds the figure to a venue.Bag
"""
from __future__ import annotations

import numpy as np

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


def _arm(bag, F, lk, S, target, pole, k, w, side, n, hand=True):
    """Shoulder cap, upper arm, forearm and hand, the hand placed at target."""
    l1, l2 = 0.172 * lk["h"], 0.150 * lk["h"]
    E, Wr = _reach(S, target, l1, l2, pole)
    shirt, long = lk["shirt"], lk["top"] != "tee"
    loose = 1.12 if lk["top"] == "hoodie" else 1.0
    bag.ball(shirt if not lk["stripes"] else "shirt_white", F(S + [0, -side * 0.020 * w, -0.022 * k]), 0.052 * w * loose, 8, 6)
    cut = S + (E - S) * 0.62
    if lk["stripes"]:
        bag.striped_tube(("shirt_black", "shirt_white"), F([S, cut]), [(0.051 * w, 0.051 * w), (0.050 * w, 0.050 * w)], 8, F.dir(_ref_for(S, cut)))
    else:
        _limb(bag, F, shirt, [S, cut] if not long else [S, cut, E], ([0.051 * w * loose, 0.050 * w * loose] + ([0.045 * w * loose] if long else [])), n)
    if long:
        _limb(bag, F, shirt, [E, E + (Wr - E) * 0.5, Wr], [0.046 * w * loose, 0.043 * w * loose, 0.036 * w * loose], n)
    else:
        _limb(bag, F, lk["skin"], [cut, E, E + (Wr - E) * 0.35, Wr], [0.044 * w, 0.040 * w, 0.041 * w, 0.028 * w], n)
    if hand:
        _hand(bag, F, lk["skin"], Wr, Wr - E, k)
    return E, Wr


def _body(bag, F, lk, hipc, spine, k, w, n):
    """Trousers' seat and the shirt from hem to neck, along spine(f) (f = 0 at the hips, 1 at the neck's base).
    Returns the shoulder points and the neck's base."""
    H = lk["h"]
    sw, hw = (0.93, 1.07) if lk["woman"] else (1.04, 0.97)
    belly = 1.0 + max(lk["b"] - 1.0, 0.0) * 1.6
    loose = 1.10 if lk["top"] == "hoodie" else 1.0
    bag.tube(lk["pants"], F([spine(-0.16), spine(0.0), spine(0.22)]),
             [(0.150 * hw * w, 0.105 * w), (0.172 * hw * w, 0.120 * w), (0.152 * w, 0.110 * w * belly)], n, F.fwd)
    fr = [0.10, 0.30, 0.56, 0.80, 0.92, 1.0]
    radii = [(0.180 * hw * w * loose, 0.128 * w * belly * loose), (0.162 * w * loose, 0.118 * w * belly * loose),
             (0.186 * sw * w * loose, 0.128 * w * loose), (0.200 * sw * w * loose, 0.112 * w * loose),
             (0.140 * sw * w, 0.088 * w), (0.060 * k, 0.062 * k)]
    pts = [spine(f) for f in fr]
    if lk["stripes"]:
        bag.striped_tube(("shirt_black", "shirt_white"), F(pts), radii, 16, F.fwd)
    else:
        bag.tube(lk["shirt"], F(pts), radii, n, F.fwd)
    if lk["top"] == "hoodie" and n > 6:                                              # the hood, lying on the back of the neck
        bag.ball(lk["shirt"], F(spine(0.93) + [-0.075 * k, 0, 0.0]), np.array([0.070, 0.105, 0.060]) * k, 8, 6)
    return {s: spine(0.86) + [0, s * 0.198 * sw * w * loose, 0] for s in (-1, 1)}, spine(1.0)


def _back_print(bag, F, lk, spine, k, w):
    """A print on the back of the shirt: a team number in lettering, or a plain patch."""
    c = spine(0.58)
    depth = 0.128 * w * (1.10 if lk["top"] == "hoodie" else 1.0) + 0.006
    if lk.get("number"):
        M = np.eye(4)
        M[:3, 0], M[:3, 1], M[:3, 2] = F.dir([0, -1, 0]), F.dir([0, 0, 1]), F.dir([-1, 0, 0])
        M[:3, 3] = F(c + [-depth, 0, 0.02 * k])
        mat = "print_black" if any(t in lk["shirt"] for t in ("white", "yellow", "sky", "pink", "orange")) else "print_white"
        bag.extra.append(dict(kind="text", name=f"backnum_{len(bag.extra)}", body=str(lk["number"]), height=0.105 * k, matrix=M.tolist(), mat=mat, role="venue"))
    elif lk.get("patch"):
        hw_, hh = 0.085 * k, 0.050 * k
        P = [c + [-depth, sy * hw_, 0.03 * k + sz * hh] for sy, sz in ((1, -1), (-1, -1), (-1, 1), (1, 1))]
        bag.add(lk["patch"], F(P), [[0, 1, 2, 3]])


# ------------------------------------------------------------------------------------------------ the figure
def person(bag, rng, x, y, yaw, pose="stand", lk=None, z=0.0, seat=0.45, low=False, stripes=False):
    """One figure with its feet (or, seated, the floor under its seat) at (x, y, z), facing yaw."""
    lk = dict(lk or look(rng))
    if stripes:
        lk.update(look(rng, kind="referee"), h=lk["h"], b=lk["b"])
    H, k = lk["h"], lk["h"] / 1.70
    w = k * lk["b"]
    F = Frame(x, y, yaw + rng.normal(0, 0.12), z)
    n = 6 if low else 12
    ln = 6 if low else 10
    thigh, shin = 0.236 * H, 0.233 * H           # a little more than hip to ankle, so a standing knee is eased, not locked
    sit = pose != "stand"
    if not sit:
        hip_z = 0.530 * H
        side = lk["weight"]                                    # the leg carrying the weight
        shift = np.array([0.0, side * 0.022 * k, 0.0])
        stride = lk["stride"] and not low
        feet = {}
        for s in (-1, 1):
            out = s * (0.085 * w + rng.uniform(0.0, 0.045))
            fx = (0.30 * k * s * side if stride else rng.normal(0, 0.025)) + (0.0 if s == side or stride else rng.uniform(0.02, 0.09))
            feet[s] = np.array([fx, out, 0.075 * k + (0.05 * k if stride and s != side else 0.0)])
        hipc = np.array([0.0, 0.0, hip_z]) + shift
        if stride:
            hipc[2] -= 0.025 * H
        for s in (-1, 1):
            Hj = hipc + [0, s * 0.088 * w, -0.03 * H]
            ankle = feet[s]
            Kn, ankle = _reach(Hj, ankle, thigh, shin, np.array([1.0, s * 0.10, 0.0]))
            leg_mat, shin_mat = lk["pants"], (lk["skin"] if lk["shorts"] else lk["pants"])
            _limb(bag, F, leg_mat, [Hj + [0, 0, 0.04 * H], Hj + (Kn - Hj) * 0.45, Kn + (Hj - Kn) * 0.06],
                  [(0.090 * w), (0.080 * w), (0.060 * w)], ln)
            _limb(bag, F, shin_mat, [Kn + (Hj - Kn) * 0.06, Kn + (ankle - Kn) * 0.30, Kn + (ankle - Kn) * 0.75, ankle],
                  [0.058 * w, 0.058 * w * (0.92 if lk["shorts"] else 1.0), 0.044 * w, 0.038 * k], ln)
            if not low:
                _shoe(bag, F, lk["shoe"], ankle, [1.0, s * rng.uniform(0.08, 0.28), 0.0], k)
        base = hipc
        lean = lk["lean"] + (0.04 if stride else 0.0)
    else:
        hip_z = seat + 0.085 * w
        hipc = np.array([0.0, 0.0, hip_z])
        for s in (-1, 1):
            Hj = hipc + [0.02, s * 0.090 * w, -0.01]
            Kn = Hj + [0.245 * H * 0.97, s * rng.uniform(0.00, 0.07) * k, 0.015 + rng.uniform(-0.01, 0.02)]
            ankle = np.array([Kn[0] + rng.uniform(-0.10, 0.10) * k, Kn[1] + s * rng.uniform(-0.02, 0.04), 0.075 * k])
            _limb(bag, F, lk["pants"], [Hj, Hj + (Kn - Hj) * 0.5, Kn], [0.092 * w, 0.080 * w, 0.062 * w], ln)
            if not low:
                _limb(bag, F, lk["skin"] if lk["shorts"] else lk["pants"], [Kn, Kn + (ankle - Kn) * 0.35, ankle], [0.060 * w, 0.056 * w, 0.038 * k], ln)
                _shoe(bag, F, lk["shoe"], ankle, [1.0, s * rng.uniform(0.0, 0.3), 0.0], k)
        base = hipc
        lean = {"lap": rng.uniform(-0.06, 0.04), "phone": rng.uniform(0.02, 0.10), "forward": rng.uniform(0.22, 0.38)}[lk["sit"]]
    T = 0.320 * H                                               # hips to the base of the neck

    def spine(f):
        # leans from the hips, and rounds a little toward the shoulders
        return base + np.array([np.sin(lean) * f * T + 0.015 * k * np.sin(np.pi * min(max(f, 0), 1)) * -1.0, 0.0, np.cos(lean) * f * T])

    shoulders, neck = _body(bag, F, lk, hipc, spine, k, w, n)
    head = neck + [0.018 * k + np.sin(lean) * 0.05, 0, 0.118 * k + 0.035 * k]
    if sit and lk["sit"] == "phone":
        head = head + [0.02 * k, 0, -0.01 * k]
    _limb(bag, F, lk["skin"], [neck - [0, 0, 0.02 * k], head - [0.01 * k, 0, 0.07 * k]], [0.050 * k, 0.047 * k], 8)
    _head(bag, F, lk, head, k, low)
    if low:
        return
    _back_print(bag, F, lk, spine, k, w)

    # arms: where each hand goes, and which way its elbow points
    arms = lk["arms"]
    hold = None
    for s in (-1, 1):
        S = shoulders[s]
        pole = np.array([-0.5, s * 0.8, -0.3])
        hand = True
        if sit:
            if lk["sit"] == "phone":
                tgt, pole = S + [0.27 * k, -s * 0.13 * k, -0.20 * k], np.array([-0.2, s * 0.6, -0.8])
                hold = "phone"
            elif lk["sit"] == "forward":
                tgt, pole = np.array([hipc[0] + thigh * 0.80, s * 0.07 * k, hip_z + 0.10 * k]), np.array([0.0, s * 1.0, -0.3])
            else:
                tgt, pole = np.array([hipc[0] + thigh * rng.uniform(0.45, 0.75), s * rng.uniform(0.04, 0.12) * k, hip_z + 0.105 * w]), np.array([-0.6, s * 0.7, -0.2])
        elif arms == "pockets":
            tgt, hand = hipc + [0.075 * w, s * 0.150 * w, 0.03 * H], False
        elif arms == "hips":
            tgt, pole = hipc + [0.02 * w, s * 0.185 * w, 0.085 * H], np.array([-0.55, s * 1.0, 0.0])
        elif arms == "folded":
            tgt, pole = S + [0.140 * w - S[0] + spine(0.5)[0], s * 0.015 * w - S[1], -0.150 * H + s * 0.016 * k], np.array([-0.2, s * 1.0, -0.6])
        elif arms == "behind":
            tgt, pole = hipc + [-0.135 * w, s * 0.03 * w, 0.035 * H], np.array([-0.3, s * 1.0, 0.1])
        elif arms == "tablet":
            tgt, pole = spine(0.42) + [0.285 * k, s * 0.105 * k, 0.0], np.array([-0.4, s * 0.8, -0.6])
            hold = "tablet"
        elif arms == "phone" and s == lk["weight"]:
            tgt, pole = spine(0.93) + [0.330 * k, s * 0.060 * k, 0.03 * k], np.array([0.0, s * 0.7, -0.9])
            hold = "phone_up"
        else:                                                   # hanging: a little out from the body, the elbow eased
            sway = rng.normal(0, 0.03)
            tgt = S + [0.045 * k + sway + (0.14 * k * -s * lk["weight"] if lk["stride"] else 0.0), s * (0.040 * w + rng.uniform(0, 0.02)), -(0.172 + 0.150) * H * 0.985]
            pole = np.array([-1.0, s * 0.25, 0.0])
        E, Wr = _arm(bag, F, lk, S, np.asarray(tgt, float), pole, k, w, s, 8, hand)
        if hold == "phone_up" and s == lk["weight"]:
            c = Wr + [0.02 * k, 0, 0.09 * k]
            bag.box("handheld", *F(c)[:2], F(c)[2] - 0.075, 0.012, 0.075, 0.15, F.yaw)
    if hold == "tablet":
        c = spine(0.42) + [0.330 * k, 0, 0.03 * k]
        bag.box("handheld", *F(c)[:2], F(c)[2], 0.19, 0.26, 0.012, F.yaw)
        bag.box("handheld_screen", *F(c)[:2], F(c)[2] + 0.012, 0.17, 0.24, 0.002, F.yaw)
    elif hold == "phone":
        c = shoulders[1] * 0.5 + shoulders[-1] * 0.5 + [0.30 * k, 0, -0.19 * k]
        bag.box("handheld", *F(c)[:2], F(c)[2], 0.075, 0.15, 0.010, F.yaw)


# ------------------------------------------------------------------------------------------------ preview
def lineup(seed=3, yaw=-np.pi / 2, bag=None, y=0.0):
    """A row of figures for looking at: every arm posture and hair style, referees, staff, someone walking, seated ones."""
    import venue as VN
    rng = np.random.default_rng(seed)
    bag = bag or VN.Bag()
    x = 0.0
    for i, arms in enumerate(ARMS):
        lk = look(rng, arms=arms, number=(610 if i % 3 == 0 else None))
        lk["style"] = STYLES[i % len(STYLES)]
        person(bag, rng, x, y, yaw, lk=lk)
        x += 0.95
    for kind in ("referee", "referee", "staff"):
        person(bag, rng, x, y, yaw, lk=look(rng, kind=kind))
        x += 0.95
    lk = look(rng)
    lk["stride"] = True
    person(bag, rng, x, y, yaw, lk=lk)
    x += 0.95
    for sit in ("lap", "phone", "forward"):
        lk = look(rng)
        lk["sit"] = sit
        VN.seated(bag, rng, x, y, yaw, lk)
        x += 0.95
    return bag, x


def main():
    import argparse
    import cv2
    import hub_cams as HC
    import venue as VN
    ap = argparse.ArgumentParser(description="Draw a row of figures flat-shaded, from the front and from behind, for shaping them without a render.")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=3)
    a = ap.parse_args()
    rows = []
    for yaw in (-np.pi / 2, np.pi / 2):                         # facing the viewer, then facing away
        bag, length = lineup(a.seed, yaw)
        static = [dict(kind="box", name="floor", loc=[6, 1, -0.05], size=[40, 30, 0.1], mat="concrete", role="venue")] + bag.objects("lineup")
        R = HC._rotation(*np.radians([90.0, 2.0, 0.0]))
        cam = dict(fx=1150.0, fy=1150.0, cx=959.5, cy=269.5, k=[0.0, 0.0, 0.0], rvec=HC._rvec(R).tolist(),
                   tvec=(-R @ np.array([(length - 0.95) / 2, -7.5, 1.15])).tolist())
        rows.append(VN.preview(static, VN.MATERIALS, cam))
    cv2.imwrite(a.out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"{sum(len(s['faces']) for s in static if s['kind'] == 'mesh'):,} faces -> {a.out}")


if __name__ == "__main__":
    main()
