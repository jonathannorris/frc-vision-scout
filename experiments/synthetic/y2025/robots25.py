"""The six robots of the 2025 Ontario provincial final, modelled by hand from what the broadcast shows of them.

Robot frame: x forward (the side that places coral), y left, z up, the origin on the carpet under the middle. Every robot has
moving parts ("joints", one level under the drive base): `pose(team, lift, arm, intake)` gives each joint's place for a lift
height in metres, an arm angle and an intake angle in degrees, so the truth can carry the same three numbers.

    python y2025/robots25.py --out sheet.jpg        draws all six from three sides, flat shaded, without a render
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import robot_kit as RK  # noqa: E402
from robot_kit import BUMPER_H, BUMPER_T, BUMPER_Z0, DECK, Kit, _base, _bumper, _clutter, _motor, _roller  # noqa: E402

MATERIALS = {
    "rb_silver": dict(color=(0.60, 0.60, 0.63), rough=0.34, metallic=0.85, worn=dict(rough=.35, tone=.5)),
    "rb_dull": dict(color=(0.40, 0.40, 0.43), rough=0.45, metallic=0.7, worn=dict(rough=.3, tone=.5)),
    "rb_white": dict(color=(0.86, 0.86, 0.86), rough=0.5),
    "rb_black": dict(color=(0.016, 0.016, 0.018), rough=0.42),
    "rb_carbon": dict(color=(0.03, 0.03, 0.034), rough=0.3, metallic=0.2),
    "rb_smoke": dict(color=(0.045, 0.047, 0.05), rough=0.3, alpha=0.88),
    "rb_clear": dict(color=(0.80, 0.84, 0.90), rough=0.07, alpha=0.16),
    "rb_green": dict(color=(0.06, 0.55, 0.06), rough=0.65),
    "rb_yellow": dict(color=(0.88, 0.60, 0.02), rough=0.45),
    "rb_cyan": dict(color=(0.25, 0.62, 0.68), rough=0.6),
    "rb_red": dict(color=(0.66, 0.03, 0.03), rough=0.45),
    "rb_blue": dict(color=(0.03, 0.10, 0.62), rough=0.45),
    "rb_orange": dict(color=(0.80, 0.22, 0.02), rough=0.5),
    "rb_print": dict(color=(0.90, 0.90, 0.90), rough=0.6),
    "led_violet": dict(color=(0.42, 0.25, 1.0), rough=0.4, emission=170.0),
    "led_ice": dict(color=(0.55, 0.70, 1.0), rough=0.4, emission=110.0),
    "led_hotred": dict(color=(1.0, 0.13, 0.11), rough=0.4, emission=110.0),
    "led_amber": dict(color=(1.0, 0.36, 0.03), rough=0.4, emission=190.0),
}


class Robot:
    """Parts by joint; None is the drive base."""

    def __init__(self, team, alliance, frame):
        self.team, self.alliance, self.frame = team, alliance, frame
        self.kits, self.at, self.texts = {None: Kit()}, {}, []
        self.rng = np.random.default_rng(int(team))
        k = self.kits[None]
        _bumper(k, frame, f"bumper_{alliance}")
        _base(k, frame, self.rng, "gearbox")

    def joint(self, name, loc):
        self.at[name] = tuple(map(float, loc))
        self.kits[name] = Kit()
        return self.kits[name]

    def text(self, body, height, at, normal, up, mat="rb_print", joint=None, bold=0.0):
        n, u = np.asarray(normal, float), np.asarray(up, float)
        n, u = n / np.linalg.norm(n), u / np.linalg.norm(u)
        M = np.eye(4)
        M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = np.cross(u, n), u, n, at
        self.texts.append(dict(kind="text", body=body, height=height, matrix=M.tolist(), mat=mat, bold=bold, **({"joint": joint} if joint else {})))

    def finish(self):
        outer = self.frame + 2 * BUMPER_T
        zc = BUMPER_Z0 + BUMPER_H / 2
        for n in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)):
            self.text(self.team, .105, np.array(n) * (outer / 2 + .002) + [0, 0, zc], n, (0, 0, 1), "bumper_number", bold=.0035)
        parts = []
        for j, k in self.kits.items():
            parts += [dict(p, **({"joint": j} if j else {})) for p in k.parts()]
        parts += self.texts
        return dict(team=self.team, alliance=self.alliance, frame=self.frame, outer=outer, parts=parts,
                    joints=[dict(name=j, loc=list(p)) for j, p in self.at.items()])


def lattice(k, mat, p0, p1, across, t=.018, n=5):
    """Two rails with a zigzag between them: a pocketed plate or an open truss, as FRC arms and lifts are built."""
    p0, p1, w = (np.asarray(v, float) for v in (p0, p1, across))
    k.bar(mat, p0 - w / 2, p1 - w / 2, t)
    k.bar(mat, p0 + w / 2, p1 + w / 2, t)
    d = p1 - p0
    for i in range(n):
        s = 1 if i % 2 else -1
        k.bar(mat, p0 + d * i / n + w / 2 * s, p0 + d * (i + 1) / n - w / 2 * s, t * .72)
    for q in (p0, p1):
        k.bar(mat, q - w / 2, q + w / 2, t)


def plate(k, mat, xz, y, th=.006):
    k.extrude(mat, [(x, y - th / 2, z) for x, z in xz], (0, th, 0))


def scribble(rob, k, mat, x, y, z, rng, rows=3, wide=.16, mat_z=.0015):
    """Lettering too small to read: short raised bars on a flat cover."""
    for r in range(rows):
        u = 0.
        while u < wide:
            w = rng.uniform(.012, .035)
            k.box(mat, x - r * .034, y + u - wide / 2, z, .013, w, mat_z)
            u += w + .008


def boards(k, rng, x, y, z, w, d):
    """A white sponsor panel standing on its edge: the panel and rows of dark print."""
    k.box("rb_white", x, y, z, .006 if w == 0 else w, d if w == 0 else .006, .15)


# ------------------------------------------------------------------------------------------------ the robots
def r3683():
    r = Robot("3683", "red", .71)
    k, rng = r.kits[None], r.rng
    for s in (-1, 1):
        k.bar("rb_carbon", (.02, s * .175, DECK), (.02, s * .175, 1.0), .035, .05)
        k.bar("rb_silver", (.055, s * .175, DECK), (.055, s * .175, 1.0), .016, .045)
        k.cyl("rb_silver", (-.30, s * .30, DECK - .01), (.01, s * .20, .99), .013, 8)
        k.cyl("rb_silver", (.32, s * .30, DECK - .01), (.06, s * .20, .99), .013, 8)
        k.box("rb_black", .02, s * .175, .985, .07, .07, .055)
    k.bar("rb_silver", (.07, -.27, 1.02), (.07, .25, 1.02), .03, .05)
    k.bar("rb_silver", (-.02, -.23, 1.02), (-.02, .23, 1.02), .025, .04)
    k.cyl("led_ice", (.075, -.185, .42), (.075, -.185, .93), .006, 6)
    k.wire("rb_black", (.0, .20, 1.0), (-.05, .22, .3), .0, .014)
    _clutter(k, rng, (-.28, .0), (-.27, .27), DECK - .05, 16)
    _clutter(k, rng, (.08, .30), (-.24, .24), DECK - .05, 9)
    lattice(k, "rb_white", (-.25, -.05, DECK + .05), (-.02, .06, DECK + .10), (.02, .09, .05), .012, 5)
    k.box("rb_carbon", .20, 0, DECK, .20, .46, .05)
    m = r.joint("stage", (0, 0, 0))                      # the lift's inner frame
    for s in (-1, 1):
        m.bar("rb_silver", (.045, s * .135, .20), (.045, s * .135, .97), .028, .034)
    m.bar("rb_silver", (.045, -.14, .96), (.045, .14, .96), .03, .03)
    c = r.joint("lift", (0, 0, 0))                       # carriage and claw: slides on the inner frame
    c.box("rb_dull", .075, 0, .30, .03, .30, .10)
    for s in (-1, 1):
        plate(c, "rb_silver", [(.07, .28), (.20, .23), (.31, .20), (.33, .25), (.21, .33), (.10, .41)], s * .115)
        c.cyl("rb_black", (.12, s * .125, .345), (.12, s * .14, .345), .05, 14)
    _roller(c, "rb_dull", (.18, -.13, .29), (.18, .13, .29), .012, "rb_green", .032, 5)
    _roller(c, "rb_dull", (.29, -.13, .24), (.29, .13, .24), .012, "rb_green", .032, 5)
    a = r.joint("arm", (.05, 0, .72))                    # the black algae roller that swings out at the top
    for s in (-1, 1):
        a.bar("rb_black", (0, s * .19, 0), (.17, s * .19, .10), .018, .03)
    a.cyl("rb_black", (.17, -.18, .10), (.17, .18, .10), .033, 14)
    i = r.joint("intake", (-.26, 0, .24))                # ground intake, folded up at the back
    for s in (-1, 1):
        lattice(i, "rb_silver", (0, s * .20, 0), (-.05, s * .20, .52), (.07, 0, 0), .016, 6)
        lattice(i, "rb_black", (-.05, s * .23, .44), (-.16, s * .23, .62), (.08, 0, .05), .012, 3)
    _roller(i, "rb_dull", (-.09, -.2, .56), (-.09, .2, .56), .02, "rb_green", .036, 9)
    i.sheet("rb_clear", [(-.02, -.19, .05), (-.02, .19, .05), (-.14, .19, .66), (-.14, -.19, .66)])
    i.box("rb_white", -.045, .222, .22, .15, .004, .17)
    k.box("led_amber", -.24, -.22, DECK + .02, .035, .035, .04)
    return r


def r4476():
    r = Robot("4476", "red", .71)
    k, rng = r.kits[None], r.rng
    k.box("rb_yellow", -.12, -.02, DECK + .035, .40, .56, .012)
    k.box("rb_yellow", -.12, -.02, DECK - .05, .37, .53, .085)
    r.text("ALEX", .085, (.02, -.05, DECK + .049), (0, 0, 1), (1, 0, 0), "rb_black", bold=.004)
    scribble(r, k, "rb_black", -.10, -.10, DECK + .047, rng, 5, .20)
    k.box("rb_black", .23, 0, DECK - .02, .19, .60, .03)
    k.sheet("rb_yellow", [(.20, -.18, DECK + .012), (.29, -.12, DECK + .012), (.25, .0, DECK + .012), (.20, -.04, DECK + .012)])
    for s in (-1, 1):
        k.bar("rb_black", (.10, s * .15, DECK), (.10, s * .15, .93), .05, .028)
        k.bar("rb_silver", (.13, s * .165, DECK), (.13, s * .165, .92), .012, .02)
        lattice(k, "rb_yellow", (.12, s * .15, DECK), (.04, s * .27, DECK + .16), (.07, 0, 0), .012, 3)
    lattice(k, "rb_yellow", (.13, -.24, .93), (.13, .24, .93), (0, 0, .06), .012, 8)
    lattice(k, "rb_yellow", (.06, -.20, .93), (.06, .20, .93), (0, 0, .06), .012, 7)
    k.cyl("led_violet", (.15, -.20, DECK + .02), (.15, -.20, .82), .012, 8)
    k.box("rb_carbon", .16, .235, .50, .012, .07, .40)
    for z in np.arange(.52, .88, .045):
        k.box("rb_silver", .167, .235, z, .004, .03, .012)
    # the funnel at the back: a clear sheet with black netting down both sides
    k.sheet("rb_clear", [(-.36, -.27, .72), (-.36, .27, .72), (-.05, .21, .52), (-.05, -.21, .52)])
    k.sheet("rb_clear", [(-.36, -.27, .72), (-.36, .27, .72), (-.41, .27, .92), (-.41, -.27, .92)])
    for s in (-1, 1):
        A, B, C, D = np.array([-.40, s * .28, .92]), np.array([.05, s * .20, .95]), np.array([.05, s * .20, .55]), np.array([-.36, s * .28, .72])
        for u in np.linspace(0, 1, 9):
            k.cyl("rb_black", A + (B - A) * u, D + (C - D) * min(1, u * 1.12), .0042, 5)
            k.cyl("rb_black", A + (B - A) * u, D + (C - D) * max(0, u * 1.0 - .13), .0042, 5)
        for v in np.linspace(0, 1, 5):
            k.cyl("rb_black", A + (D - A) * v, B + (C - B) * v, .0042 if 0 < v < 1 else .008, 5)
    k.cyl("rb_silver", (-.36, -.28, .72), (-.36, .28, .72), .009)
    for s in (-1, 1):
        k.cyl("rb_white", (-.30, s * .26, DECK), (-.36, s * .27, .70), .010)
    _roller(k, "rb_dull", (-.17, -.18, .50), (-.17, .18, .50), .014, "rb_black", .045, 6)
    _clutter(k, rng, (-.30, -.10), (.12, .27), DECK + .04, 7, "accent_yellow")
    c = r.joint("lift", (0, 0, 0))                       # second stage, with its own yellow cap
    for s in (-1, 1):
        c.bar("rb_black", (.11, s * .105, .22), (.11, s * .105, .99), .035, .024)
    lattice(c, "rb_yellow", (.13, -.15, 1.0), (.13, .15, 1.0), (0, 0, .055), .012, 5)
    c.box("rb_yellow", .10, -.13, .80, .012, .10, .13)
    h = r.joint("claw", (.15, 0, .55))                   # the coral wrist on the third stage
    for s in (-1, 1):
        lattice(h, "rb_yellow", (-.03, s * .08, -.04), (.16, s * .08, .06), (0, 0, .07), .011, 4)
        h.cyl("rb_black", (.04, s * .088, .03), (.04, s * .10, .03), .045, 14)
        h.cyl("rb_black", (.17, s * .088, .07), (.17, s * .10, .07), .035, 14)
    _roller(h, "rb_dull", (.17, -.08, .07), (.17, .08, .07), .01, "rb_black", .032, 3)
    k.box("led_amber", -.33, .20, DECK + .05, .03, .03, .035)
    return r


def r1285():
    r = Robot("1285", "red", .71)
    k, rng = r.kits[None], r.rng
    for s in (-1, 1):
        k.bar("rb_black", (.06, s * .13, DECK), (.06, s * .13, 1.03), .05, .035)
        for z in np.arange(.25, 1.0, .09):
            k.box("rb_silver", .087, s * .13, z, .004, .02, .014)
        k.bar("rb_dull", (.02, s * .17, DECK), (.02, s * .17, .95), .02, .02)
        # the dark sponsor plates either side of the funnel
        plate(k, "rb_smoke", [(-.36, .52), (-.36, .88), (-.03, .90), (.0, .55), (-.10, .40), (-.27, .40)], s * .27, .006)
        y = s * .275
        k.box("rb_print", -.10, y, .80, .10, .003, .020)
        k.box("rb_print", -.13, y, .77, .05, .003, .012)
        for dx, dz, w, h in ((-.12, .61, .11, .010), (-.12, .72, .11, .010), (-.17, .61, .010, .12), (-.07, .61, .010, .12), (-.12, .655, .07, .028)):
            k.box("rb_print", dx - .06, y, dz, w, .003, h)
        k.box("rb_print", -.28, y, .73, .08, .003, .03)
        k.box("rb_print", -.29, y, .66, .05, .003, .035)
        k.box("rb_print", -.10, y, .50, .05, .003, .03)
        k.cyl("rb_silver", (.30, s * .29, DECK), (.10, s * .22, .72), .013, 8)
        k.bar("rb_silver", (-.30, s * .30, DECK), (-.30, s * .28, .45), .022, .022)
    k.sheet("rb_clear", [(-.36, -.26, .80), (-.36, .26, .80), (-.02, .2, .50), (-.02, -.2, .50)])
    k.bar("rb_silver", (-.36, -.27, .90), (-.36, .27, .90), .018, .03)
    k.bar("rb_silver", (.06, -.17, 1.03), (.06, .17, 1.03), .04, .025)
    k.bar("rb_silver", (.33, -.28, .22), (.33, .28, .22), .025, .05)
    _clutter(k, rng, (-.28, .30), (-.27, .27), DECK - .05, 22)
    k.box("rb_white", .20, .22, .55, .05, .05, .05)
    k.cyl("rb_black", (.228, .22, .575), (.24, .22, .575), .012)
    c = r.joint("lift", (0, 0, 0))
    for s in (-1, 1):
        c.bar("rb_black", (.075, s * .09, .20), (.075, s * .09, .98), .03, .022)
    c.bar("rb_dull", (.075, -.10, .98), (.075, .10, .98), .03, .03)
    h = r.joint("claw", (.12, 0, .45))
    for s in (-1, 1):
        plate(h, "rb_dull", [(-.04, -.06), (.17, -.12), (.19, -.05), (.05, .09), (-.04, .09)], s * .08)
        h.cyl("rb_black", (.05, s * .085, .0), (.05, s * .10, .0), .04, 12)
    _roller(h, "rb_dull", (.12, -.08, -.05), (.12, .08, -.05), .01, "rb_orange", .028, 3)
    k.box("led_amber", .27, -.24, DECK + .02, .035, .035, .04)
    return r


def r4678():
    r = Robot("4678", "blue", .71)
    k, rng = r.kits[None], r.rng
    k.box("rb_black", 0, 0, DECK + .01, .64, .64, .012)
    for x, y in ((-.02, .20), (-.02, -.20), (.20, -.15), (.22, .20), (-.24, -.05)):
        scribble(r, k, "rb_print", x, y, DECK + .022, rng, 2, .15)
    k.bar("rb_dull", (0, 0, DECK), (0, 0, 1.0), .075, .075)
    k.bar("rb_black", (-.05, 0, DECK + .1), (-.05, 0, .98), .022, .03)
    for a in (45, 135, 225, 315):
        c, s = np.cos(np.radians(a)), np.sin(np.radians(a))
        k.cyl("rb_silver", (.21 * c, .21 * s, DECK + .02), (.035 * c, .035 * s, .40), .010, 8)
    # the frame half way up that carries the funnel
    lattice(k, "rb_silver", (.05, -.11, .47), (.05, .11, .47), (0, 0, .12), .016, 3)
    lattice(k, "rb_silver", (-.06, -.11, .47), (-.06, .11, .47), (0, 0, .12), .016, 3)
    k.bar("rb_silver", (-.02, -.33, .36), (-.02, .33, .36), .02, .03)
    k.cyl("rb_black", (.12, -.26, .56), (.12, .26, .56), .010)
    for s in (-1, 1):
        k.cyl("rb_orange", (.12, s * .26, .56), (.12, s * .29, .56), .022, 12)
        k.cyl("rb_silver", (-.24, s * .23, DECK + .02), (-.13, s * .2, .46), .010, 8)
        k.cyl("led_violet", (-.23, s * .16, .47), (-.27, s * .17, .80), .010, 8)
    k.sheet("rb_clear", [(-.36, -.24, .86), (-.36, .24, .86), (-.10, .16, .48), (-.10, -.16, .48)])
    k.sheet("rb_clear", [(-.36, -.24, .86), (-.36, .24, .86), (-.42, .22, .70), (-.42, -.22, .70)])
    for n in range(8):
        k.box("rb_red" if n % 2 else "rb_white", -.17, -.18 + n * .051, .44, .035, .051, .05)
    k.box("rb_red", -.27, 0, .82, .03, .20, .03)
    k.box("led_amber", -.27, -.24, DECK + .03, .035, .035, .045)
    lift = r.joint("lift", (0, 0, 0))                    # the mast's inner tube with the shoulder on top
    lift.bar("rb_silver", (.0, 0, .45), (.0, 0, 1.0), .055, .055)
    lift.box("rb_dull", .0, 0, .95, .11, .13, .10)
    lift.cyl("rb_black", (.0, -.10, 1.0), (.0, .10, 1.0), .035, 14)
    _motor(lift, (-.02, .07, 1.0), (0, 1, 0), .08)
    arm = r.joint("arm", (.0, 0, 1.0))                   # one long square tube, straight along +x at 0 degrees
    arm.bar("rb_dull", (-.10, 0, 0), (.60, 0, 0), .06, .06)
    for x in np.arange(.02, .58, .08):
        arm.box("rb_silver", x, 0, .031, .006, .062, .004)
    for s in (-1, 1):
        arm.arc("rb_silver", .66, 0, .075, 60, 300, s * .055 - .006, s * .055 + .006, 10)
        plate(arm, "rb_dull", [(.56, -.05), (.72, -.065), (.76, -.02), (.72, .0), (.70, .06), (.56, .05)], s * .06)
    _roller(arm, "rb_dull", (.71, -.06, -.05), (.71, .06, -.05), .008, "rb_white", .022, 3)
    _roller(arm, "rb_dull", (.70, -.06, .055), (.70, .06, .055), .008, "rb_white", .022, 3)
    return r


def r2056():
    r = Robot("2056", "blue", .71)
    k, rng = r.kits[None], r.rng
    for s in (-1, 1):
        lattice(k, "rb_silver", (.02, s * .155, DECK), (.02, s * .155, 1.02), (.06, 0, 0), .016, 11)
        k.bar("rb_carbon", (.055, s * .135, DECK + .05), (.055, s * .135, 1.0), .02, .03)
        k.cyl("rb_silver", (.29, s * .24, DECK), (.05, s * .165, .62), .011, 8)
        k.cyl("led_hotred", (.302, s * .247, DECK + .02), (.062, s * .172, .63), .0055, 6)
        plate(k, "rb_silver", [(-.06, DECK), (.10, DECK), (.07, .40), (-.02, .40)], s * .19, .006)
        k.box("rb_white", .20, s * .335, DECK + .01, .28, .006, .12)
        for u, w in ((.10, .05), (.18, .035), (.25, .05)):
            k.box("rb_red" if u == .18 else "rb_black", u, s * .3385, DECK + .075, w * .7, .002, .03)
            k.box("rb_black", u, s * .3385, DECK + .045, w, .002, .010)
    k.extrude("rb_white", [(.335, -.33, DECK + .01), (.335, -.10, DECK + .01), (.335, -.14, DECK + .13), (.335, -.33, DECK + .13)], (.006, 0, 0))
    k.extrude("rb_white", [(.335, .33, DECK + .01), (.335, .10, DECK + .01), (.335, .14, DECK + .13), (.335, .33, DECK + .13)], (.006, 0, 0))
    k.bar("rb_silver", (.02, -.17, 1.03), (.02, .17, 1.03), .05, .02)
    k.bar("rb_silver", (.02, -.17, .60), (.02, .17, .60), .03, .02)
    k.wire("rb_black", (-.03, .10, .98), (-.05, .08, .25), .0, .018)
    k.wire("rb_black", (-.03, .06, .98), (-.06, .02, .25), .0, .014)
    _clutter(k, rng, (-.25, .28), (-.25, .25), DECK - .05, 18)
    k.box("rb_carbon", -.05, 0, DECK - .03, .52, .48, .035)
    k.box("led_amber", -.03, -.19, .72, .05, .05, .06)
    c = r.joint("lift", (0, 0, 0))
    for s in (-1, 1):
        lattice(c, "rb_silver", (.03, s * .105, .25), (.03, s * .105, .99), (.045, 0, 0), .013, 9)
    lattice(c, "rb_silver", (.03, -.13, 1.0), (.03, .13, 1.0), (.07, 0, 0), .014, 4)
    a = r.joint("arm", (.05, 0, .96))                    # a short pocketed arm with the coral and algae rollers
    for s in (-1, 1):
        lattice(a, "rb_silver", (0, s * .07, 0), (.32, s * .07, 0), (0, 0, .06), .012, 6)
    _roller(a, "rb_dull", (.31, -.08, .03), (.31, .08, .03), .010, "rb_black", .032, 4)
    _roller(a, "rb_dull", (.25, -.08, -.05), (.25, .08, -.05), .010, "rb_black", .026, 4)
    a.box("rb_black", .04, 0, -.03, .09, .11, .06)
    i = r.joint("intake", (-.31, 0, .20))                # wide ground intake; at 0 degrees it lies flat behind the robot
    for s in (-1, 1):
        lattice(i, "rb_silver", (0, s * .30, 0), (-.34, s * .30, -.02), (0, 0, .06), .012, 6)
    for x, mat in ((-.10, "rb_black"), (-.21, "rb_black"), (-.32, "rb_blue")):
        i.cyl("rb_dull", (x, -.30, .0), (x, .30, .0), .010, 8)
        for y in np.linspace(-.28, .28, 15):
            for q in range(5):
                t = 2 * np.pi * q / 5 + y * 9
                i.bar(mat, (x, y, 0), (x + .052 * np.cos(t), y, .052 * np.sin(t)), .012, .010)
    i.sheet("rb_clear", [(-.02, -.29, .06), (-.02, .29, .06), (-.34, .29, .075), (-.34, -.29, .075)])
    return r


def r7902():
    r = Robot("7902", "blue", .71)
    k, rng = r.kits[None], r.rng
    for s in (-1, 1):
        k.bar("rb_silver", (.20, s * .285, DECK - .04), (.20, s * .285, 1.02), .045, .09)
        k.bar("rb_black", (.248, s * .285, .20), (.248, s * .285, 1.0), .018, .010)
        for z in np.arange(.22, 1.0, .055):
            k.cyl("rb_carbon", (.20, s * .3095, z), (.20, s * .311, z), .011, 8)
        lattice(k, "rb_silver", (-.02, s * .29, DECK), (-.02, s * .29, 1.0), (.09, 0, 0), .014, 9)
        k.bar("rb_silver", (-.02, s * .29, .98), (.20, s * .29, .98), .02, .03)
        k.box("rb_white", -.16, s * .335, DECK + .01, .30, .008, .145)
        k.box("rb_black", -.22, s * .3405, DECK + .085, .07, .002, .035)
        k.box("rb_red", -.10, s * .3405, DECK + .045, .08, .002, .018)
        k.box("rb_black", -.08, s * .3405, DECK + .10, .07, .002, .022)
    k.bar("rb_silver", (.20, -.30, 1.02), (.20, .30, 1.02), .05, .035)
    k.bar("rb_silver", (.21, -.28, .80), (.21, .28, .80), .025, .03)
    k.bar("rb_silver", (.21, -.28, .52), (.21, .28, .52), .025, .025)
    for z, x in ((.17, .28), (.58, .235)):
        k.cyl("rb_white", (x, -.25, z), (x, .25, z), .020, 12)
        for y in np.linspace(-.22, .22, 7):
            k.cyl("rb_cyan" if abs(y) > .15 else "rb_dull", (x, y - .02, z), (x, y + .02, z), .0215, 12)
    # belly: a pink algae catcher seen behind bars, red boxes, cables
    k.box("rb_red", .02, .10, .24, .16, .10, .16)
    k.box("rb_dull", .05, -.10, .20, .18, .16, .10)
    for n, a in enumerate(np.linspace(0, np.pi, 9)):
        if n:
            k.cyl("rb_black" if n % 2 else "rb_orange", (-.30 + .0 * n, -.18 + .13 * np.cos(b0), .30 + .33 * np.sin(b0)),
                  (-.30, -.18 + .13 * np.cos(a), .30 + .33 * np.sin(a)), .017, 7)
        b0 = a
    _clutter(k, rng, (-.30, .15), (-.24, .24), DECK - .05, 20)
    # clear funnel standing up behind the lift
    for s in (-1, 1):
        k.bar("rb_black", (-.08, s * .27, .98), (-.12, s * .28, 1.30), .012, .03)
        lattice(k, "rb_silver", (-.14, s * .28, .98), (-.16, s * .28, 1.29), (.06, 0, 0), .011, 4)
    k.sheet("rb_clear", [(-.10, -.27, .92), (-.10, .27, .92), (-.13, .27, 1.30), (-.13, -.27, 1.30)])
    k.sheet("rb_clear", [(-.12, -.27, 1.05), (.10, -.05, .80), (.10, .05, .80), (-.12, .27, 1.05)])
    c = r.joint("lift", (0, 0, 0))
    for s in (-1, 1):
        c.bar("rb_silver", (.215, s * .235, .18), (.215, s * .235, .96), .035, .045)
    c.bar("rb_silver", (.215, -.24, .96), (.215, .24, .96), .03, .03)
    h = r.joint("claw", (.24, 0, .66))
    h.box("rb_dull", -.02, 0, -.10, .03, .30, .22)
    for s in (-1, 1):
        plate(h, "rb_red" if s > 0 else "rb_dull", [(-.02, -.12), (.10, -.11), (.13, .02), (.07, .12), (-.02, .12)], s * .115)
        h.cyl("rb_cyan", (.09, s * .12, .05), (.09, s * .135, .05), .040, 14)
        h.cyl("rb_cyan", (.10, s * .12, -.06), (.10, s * .135, -.06), .034, 14)
    _roller(h, "rb_dull", (.09, -.11, .05), (.09, .11, .05), .012, "rb_black", .034, 4)
    _roller(h, "rb_dull", (.10, -.11, -.06), (.10, .11, -.06), .012, "rb_black", .028, 4)
    k.box("led_amber", -.28, .28, .40, .035, .035, .045)
    return r


BUILDERS = {"3683": r3683, "1285": r1285, "4476": r4476, "2056": r2056, "4678": r4678, "7902": r7902}
# how each robot's joints follow the three numbers of the truth: (dx, dy, dz per metre of lift, angle that turns it)
MOTION = {
    "3683": dict(stage=(.5, None), lift=(1, None), arm=(0, "arm"), intake=(0, "intake")),
    "4476": dict(lift=(.5, None), claw=(1, "arm")),
    "1285": dict(lift=(.5, None), claw=(1, "arm")),
    "2056": dict(lift=(1, None), arm=(1, "arm"), intake=(0, "intake")),
    "4678": dict(lift=(1, None), arm=(1, "arm")),
    "7902": dict(lift=(.5, None), claw=(1, "arm")),
}
TOP_LIFT = {"3683": 1.4, "4476": 1.45, "1285": 1.3, "2056": .95, "4678": .62, "7902": 1.25}       # metres, as far as the video shows
HOLD = {                                                                    # where a held piece sits: joint, place, axis (coral) in its frame
    "3683": ("lift", (.27, 0, .33), (.94, 0, -.34)), "4476": ("claw", (.17, 0, .11), (.90, 0, .43)), "1285": ("claw", (.16, 0, .0), (.9, 0, -.43)),
    "2056": ("arm", (.36, 0, .03), (1, 0, 0)), "4678": ("arm", (.80, 0, 0), (1, 0, 0)), "7902": ("claw", (.10, 0, .0), (.94, 0, -.34)),
}


def build(team):
    return BUILDERS[team]().finish()


def pose(team, lift=0., arm=0., intake=0., joints=None):
    """{joint: (x, y, z, yaw, ry, rx)} in the robot frame. Angles are degrees, up is positive (about -y)."""
    joints = joints or {j["name"]: j["loc"] for j in build(team)["joints"]}
    turn = dict(arm=arm, intake=intake)
    out = {}
    for j, (share, by) in MOTION[team].items():
        x, y, z = joints[j]
        a = -np.radians(turn[by]) if by else 0.
        if by == "intake":
            a = -a                                       # it hangs off the back: up is the other way round
        out[j] = (x, y, z + share * lift, 0., a, 0.)
    return out


def posed(robot, joints):
    """The robot's parts with the joints' motion worked in, for boxes and quick looks."""
    out = []
    for p in robot["parts"]:
        q = joints.get(p.get("joint"))
        if q is None:
            out.append(p)
            continue
        c, s = np.cos(q[4]), np.sin(q[4])
        R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        if p["kind"] == "mesh":
            out.append(dict(p, verts=(np.asarray(p["verts"]) @ R.T + q[:3]).tolist()))
        elif p["kind"] == "text":
            M = np.eye(4)
            M[:3, :3], M[:3, 3] = R, q[:3]
            out.append(dict(p, matrix=(M @ np.array(p["matrix"])).tolist()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import cv2
    mats = {**RK.MATERIALS, **MATERIALS}
    import field_model as FM
    mats = {**FM.MATERIALS, **mats}
    show = {"3683": (.2, 20, 15), "4476": (.7, 10, 0), "1285": (.4, 0, 0), "2056": (.3, 30, 10), "4678": (.2, 50, 0), "7902": (.3, 0, 0)}
    rows = []
    for t in BUILDERS:
        r = build(t)
        q = dict(r, parts=[p for p in posed(r, pose(t, *show[t])) if p["kind"] != "text"])
        q["corners"] = [[-.5, -.5, 0], [.5, .5, 1.6]]
        rows.append(np.hstack([RK.preview(q, mats, az, size=420) for az in (35, 125, 215, 305)]))
        print(t, len(r["parts"]), "parts", sum(len(p["faces"]) for p in r["parts"] if p["kind"] == "mesh"), "faces")
    cv2.imwrite(a.out, np.vstack([np.hstack(rows[i:i + 2]) for i in range(0, 6, 2)]))


if __name__ == "__main__":
    main()
