"""Einstein final 1, REEFSCAPE 2025. Dimensions and joint ranges estimated
from the field and end cameras. +X places coral, +Y is left, +Z is up.
All joint origins and returned Euler transforms are relative to the drive
base. Lift is travel along the slides (metres). Arm and intake are elevation
in degrees, increasing upwards. For tilting lifts arm is measured from flat.
The held point and coral axis are local to the named wrist. As in clip25,
an algae centre is another .155 m along that axis.

PLACE stores (lift, arm, forward reach) for each named level and stow.
INTAKE_SIDE gives the pickup bearing in degrees. These are estimated
kinematic presets, including for shots not seen in this match.
Run python y2025/robots25_einstein.py --out out/sheet.jpg to preview.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from y2025.robots25 import posed
from y2025.robots25_einstein_parts import (
    AL, GR, BK, CF, INK, ED, SM, RD, OR, BL, GN, SH, BELT, X, Y, Z, SIDES,
    MATERIALS, Robot, plate, pane, cable, lamp, truss, drill, ring, pulley, rolls, chain,
    print_blocks, terminal, mount, loom, shaft, bolts, motor, wheel, stars, drive, louvre, led, VIO, JADE,
    TEAL, INDIGO, TOMATO, TRAY,
)

BUILDERS, MOTION, TOP_LIFT, LIMITS, HOLD, INTAKE_SIDE, PLACE = {}, {}, {}, {}, {}, {}, {}
_SHOW, _ANGLES = {}, {}
# Neutral origins in assembly order. Slide meshes share an origin where
# they nest. Wrist offsets are along the unrotated parent axis.
_REST = {
    '2910': dict(shoe=(-.218, 0, .287), boom=(-.218, 0, .287), lower=(-.218, 0, .287),
                 upper=(-.218, 0, .287), tip=(-.218, 0, .287),
                 wrist=(-.218+.565, 0, .287), intake=(.259, 0, .224)),
    '1323': dict(boom=(-.213, 0, .257), slide=(-.213, 0, .257),
                 head=(-.213, 0, .257), wrist=(-.213+.704, 0, .257),
                 intake=(.037, 0, .238), gate=(.345, 0, .238)),
    '4272': dict(slide=(0, 0, 0), inner=(0, 0, 0),
                 carriage=(0, 0, .509), feed=(.124, 0, .509),
                 wrist=(.124, 0, .509), intake=(-.234, 0, .261)),
    '2073': dict(boom=(-.273, 0, .345), middle=(-.273, 0, .345),
                 inner=(-.273, 0, .345), end=(-.273, 0, .345),
                 wrist=(-.273+.583, 0, .345), intake=(-.273+.583, 0, .345)),
    '4414': dict(slide=(0, 0, 0), inner=(0, 0, 0),
                 carriage=(-.011, 0, .875), arm=(.091, 0, .875),
                 wrist=(.580, 0, .875), intake=(-.204, 0, .244)),
    '1690': dict(slide=(0, 0, 0), shuttle=(0, 0, .827),
                 arm=(.063, 0, .827), wrist=(.447, 0, .827),
                 intake=(-.201, 0, .246)),
}


def machine(team, motion, top, arm, intake, hold, angles, show, side=180):
    """MOTION maps joints to slide fractions and angle controls.
    The six arm presets run from L4 down to L1, followed by net and stow.
    """
    def register(builder):
        BUILDERS[team] = builder
        MOTION[team] = motion
        TOP_LIFT[team] = top
        LIMITS[team] = dict(lift=(0., top), arm=arm, intake=intake)
        HOLD[team] = hold
        INTAKE_SIDE[team] = side
        _ANGLES[team], _SHOW[team] = angles, show
        return builder
    return register


def pitch(deg):
    a = np.radians(deg)
    return np.array([np.cos(a), 0., np.sin(a)])


def build(team, scoring=False):
    return BUILDERS[str(team)](scoring).finish()


def pose(team, lift=0., arm=0., intake=0., joints=None):
    """Resolve the sibling transforms, including the rotating slide axes
    and counter-rotating wrists. The neutral joint locations are also in build().
    """
    t = str(team)
    lift, arm, intake = (float(np.clip(v, *LIMITS[t][key])) for key, v in
                     zip(('lift', 'arm', 'intake'), (lift, arm, intake)))
    rest = _REST[t] if joints is None else joints
    out = {}
    for name, (share, control) in MOTION[t].items():
        p = np.array(rest[name], float)
        angle = 0.
        if control == 'intake' and t != '2073':
            angle = intake if INTAKE_SIDE[t] == 0 else -intake
            if t == '1323':
                # The outer section drops past the bumper while the first
                # link stays high enough to clear the fabric.
                angle = max(-2., intake)
                if name == 'gate':
                    p += .308*(pitch(angle)-X)
                    angle = np.interp(intake, [-19, 8, 52, 103], [-45, 21, 85, 112])
        elif t in ('2910', '1323', '2073'):
            base = np.array(rest['boom'])
            if t == '2910':
                # The foot moves forward between the two guide plates as
                # the boom rises. Keep the carriage and mast on one axis.
                p[0] += .332*np.clip((arm-30)/45, 0, 1)
            p += (rest[name][0]-base[0])*(pitch(arm)-X)+share*lift*pitch(arm)
            angle = 0. if name == 'shoe' else arm
            if name == 'wrist' or (t == '2073' and name == 'intake'):
                if t == '2910':
                    angle = np.interp(arm, [0, 30, 55, 84], [-32, 0, 4, -17])
                    angle += np.interp(lift, [.96, 1.30], [0, 48])
                elif t == '2073':
                    angle = np.interp(arm, [-4, 0, 7, 18, 30, 65, 84, 96], [-37, -24, 32, 0, 1, 12, -14, -6])
                    angle += np.interp(lift, [.36, .85, 1.28], [0, -29, 72])*np.interp(arm, [42, 60, 80], [0, 1, 1])
                    if name == 'intake':
                        angle += intake
                elif t == '1323':
                    angle = np.interp(arm, [25, 45, 72, 100], [0, 28, 75, 133])
                    angle += np.interp(lift, [.06, .42, 1.0, 1.21], [0, -63, -82, -38])
        else:
            p += share*lift*Z
            if t == '4272' and name in ('wrist', 'feed'):
                p += .144*np.clip((lift-.185)/.43, 0, 1)*X
            if t == '1690' and name == 'wrist':
                p += .384*(pitch(arm)-X)
                angle = np.interp(arm, [-94, -55, 2, 34, 67, 86], [4, 0, 0, -45, -10, 0])
            if t == '4414':
                p -= share*lift*.058*X
                if name == 'wrist':
                    p += .489*(pitch(arm)-X)
                    angle = np.interp(arm, [-96, -75, -16, 47, 89], [-89, -63, -8, -26, 38])
            if control == 'arm' and (name != 'wrist' or t == '4272'):
                angle = arm
        out[name] = (*map(float, p), 0., float(-np.radians(angle)), 0.)
    return out


# 2910. Forward is the folding finger roller end with the large offset
# numbers. The short violet strips and the copper winch are at the heel.
@machine('2910', dict(shoe=(0, 'arm'), boom=(0, 'arm'), lower=(1/3, 'arm'), upper=(2/3, 'arm'),
                     tip=(1, 'arm'), wrist=(1, 'arm'), intake=(0, 'intake')),
         1.34, (0, 86), (-34, 92), ('wrist', (.166, 0, -.012), (1, 0, 0)),
         (76, 68, 48, 26, 81, 5), (.32, 61, 6), 0)
def r2910(scoring=False):
    r = Robot('2910', .659)
    k = r.base
    shoe, boom, lower, upper, tip, a, i = r.moving(_REST[r.team])
    for s in SIDES:
        # Silver electronics covers and the two guide tracks.
        k.box('rb_mica', .005, s*.231, .176, .61, .166, .008)
        for x in (-.243, .246):
            k.box(AL, x, s*.247, .211, .143, .134, .004)
            bolts(k, [(x+u*.06, s*.247+v*.055, .216) for u in SIDES for v in SIDES], Z)
            for j in range(4):
                k.box(CF, x+.019*(j-1.5), s*.245, .215, .009, .065, .002)
        y = s*.115
        k.box(AL, -.054, y, .171, .512, .03, .033)
        k.box(SH, -.054, y, .204, .499, .018, .008)
        truss(k, AL, (-.27, y, .237), (.153, y, .237), (0, 0, .057), .009, 8, .007)
        for x in np.arange(-.265, .17, .045):
            k.cyl(SH, (x, y, .197), (x, y+.021*s, .197), .004)
        for y0 in (.093, .162):
            p = np.array([-.28, s*y0, .192])
            q = p+[.092, 0, .195]
            k.bar(GR, p, q, .027, .044)
            # Double-sided diffuser on the outer face of each strut.
            k.bar(VIO, p-.022*X, q-.022*X, .021, .012)
            k.bar(VIO, p+.022*X, q+.022*X, .022, .012)
            if y0 > .13:
                k.bar(VIO, p+s*.016*Y, q+s*.016*Y, .009, .021)
            pulley(k, q, s, .024)
        k.bar(AL, (-.202, s*.139, .38), (-.032, s*.145, .183), .023, .019)
        motor(k, (-.23, s*.126, .265), s*Y, .088, .038, 'rb_copper')
        # Sliding shoe and thrust plates. The shaft sits between
        # independent pillow blocks at the tops of the linear guides.
        shoe.box(GR, 0, s*.115, -.078, .129, .038, .039)
        shoe.box(BK, 0, s*.115, -.08, .117, .026, .009)
        plate(shoe, AL, [(-.058, -.058), (-.026, .021), (.011, .034), (.056, -.061)], s*.112, .009)
        pulley(shoe, (0, s*.1, 0), s, .031, CF)
        for x in (-.045, .045):
            pulley(shoe, (x, s*.111, -.054), s, .015, GR)
        # Pivot bearings attached to the sliding shoe.
        pulley(boom, (0, s*.069, 0), s, .061, GR)
        ring(boom, AL, (0, s*.093, 0), X, Z, .057, .043, .008, 24, True)
        truss(boom, AL, (0, s*.065, 0), (.19, s*.065, 0), (0, 0, .087), .01, 6, .007)
        bolts(boom, [(x, s*.07, z) for x in (.04, .101, .17) for z in (-.04, .04)], s*Y)
        # The hand has raised, black, bent retaining fingers above two
        # discs of urethane and a separate set of lower feed rollers.
        y = s*.093
        plate(a, GR, [(-.032, -.033), (-.021, .043), (.056, .091), (.177, .036),
                    (.189, -.041), (.089, -.089), (.021, -.078)], y, .008)
        truss(a, AL, (0, y+s*.01, 0), (.175, y+s*.01, -.042), (.013, 0, .048), .007, 5)
        drive(a, y+s*.018, (.018, 0), (.126, -.06), .018)
        wheel(a, .129, s*.058, -.086 if scoring else -.069, .048, .036, GN, BL)
        wheel(a, .124, s*.062, .077 if scoring else .064, .045, .025, BL, GN)
        a.bar(SH, (.047, y, .048), (.074, y, .177), .014, .018)
        a.bar(BK, (.074, y, .177), (.118, y, .196), .022, .018)
        a.cyl(BK, (.118, y, .196), (.118, s*.006, .196), .014, 12)
        pulley(a, (.07, y, .179), s, .016)
        cable(a, BK, [(-.048, y, 0), (-.067, y, .088), (.027, y, .108), (.063, y, .054)])
        # Inboard pickup arms tuck along the sides of the folded mast.
        truss(i, AL, (0, s*.147, 0), (.285, s*.147, 0), (0, 0, .047), .009, 7)
        drive(i, s*.161, (.0, 0), (.278, 0), .024)
        k.box(GR, .259, s*.148, .166, .05, .023, .068)
        for j in range(5):
            x = -.127+.046*j
            k.box(CF, x, s*.235, .186, .041, .107, .019)
            k.box(GR, x, s*.224, .205, .038, .054, .002)
            for l, m in enumerate((BK, BK, GR, RD)):
                cable(k, m, [(x+.006*l, s*.265, .201), (x-.009, s*.29, .213+.006*l),
                    (x-.041, s*.247, .227+.003*l), (x-.036, s*.182, .187)], .003, Z)
        motor(k, (.10, s*.172, .221), -X, .096, .029, GR)
        for j in range(3):
            k.box(SH, -.22, s*.114, .214+j*.024, .108, .013, .013)
        # Shaft, brake and winch drum at the rear of the heel.
        motor(k, (-.244, s*.085, .365), -s*Y, .078, .031)
        k.bar(GR, (-.244, s*.095, .362), (-.271, s*.095, .242), .022, .016)
        drive(k, s*.115, (-.244, .365), (-.228, .259), .022)
    lamp(k, np.array([-.226, -.227, .273]))
    k.box(BK, -.23, -.232, .214, .086, .071, .068)
    for j in range(6):
        k.box(OR, -.284+.02*j, .204, .215, .013, .033, .022)
    terminal(k, (-.276, 0, .19), Y, X*-1, 7)
    for s in SIDES:
        # Gear cases, cable clamps and winch mounting straps.
        mount(k, -.167, s*.152, .185, 'rb_mica')
        loom(k, (-.246, s*.089, .237), (-.084, s*.162, .205), .048)
        loom(k, (.149, s*.153, .211), (.259, s*.166, .236), .024, 3)
        for x in (.186, .263):
            k.bar(GR, (x, s*.18, .146), (x, s*.18, .227), .023)
        k.box('rb_mica', .219, s*.166, .182, .11, .031, .028)
        # Diffusers on the two forward struts.
        p = np.array([-.188, s*.152, .37])
        q = np.array([-.044, s*.152, .199])
        k.bar(CF, p, q, .019, .034)
        k.bar('led_violet', p+s*.012*Y, q+s*.012*Y, .006, .019)
        k.bar(VIO, p+.012*X+.015*Z, q+.012*X+.015*Z, .018, .007)
        for j in range(3):
            cable(k, CF, [(-.246, .094*s, .377), (-.219, .115*s, .403+.004*j),
                  (-.179, .123*s, .387), (-.113, .14*s, .276)], .0035)
        a.bar(CF, (.042, s*.1, .054), (.083, s*.1, .174), .01, .013)
        a.box(BK, .087, s*.092, .17, .031, .031, .025)
        bolts(a, [(.084, s*.109, .181), (.069, s*.109, .121)], s*Y, .003)
        a.cyl(GR, (.114, s*.05, .19), (.128, s*.05, .19), .011, 12)
        a.bar(BK, (.061, s*.11, -.074), (.143, s*.105, -.069), .012)
    shaft(boom, 0, 0, .124, .023)
    # Successively smaller, channelled square telescoping sections.
    for j, b in enumerate((boom, lower, upper, tip)):
        w = .104-.019*j
        end = .481+.026*j
        b.bar('rb_mica' if j < 2 else AL, (.011, 0, 0), (end, 0, 0), w, w)
        for s in SIDES:
            b.bar(AL, (.02, s*w*.5, -.27*w), (end, s*w*.5, -.27*w), .004, .009)
            b.bar('rb_mica', (.02, s*w*.5, .31*w), (end, s*w*.5, .31*w), .004, .006)
            b.box(SH, end-.012, s*w*.48, -w*.54, .025, .015, w*1.08)
            bolts(b, [(end-.012, s*(w*.5+.007), z*w) for z in (-.34, .34)], s*Y, .003)
        for y in (-w*.19, w*.19):
            b.bar(GR, (.035, y, -.5*w), (end, y, -.5*w), .009, .004)
        for x in np.arange(.045, end, .054):
            bolts(b, [(x, 0, -w*.5)], -Z, .003)
        # UHMW wear pads between consecutive telescoping sections.
        if j:
            for s in SIDES:
                for x in (.038, .073):
                    b.box(CF, x, s*(w/2+.004), -.014, .029, .009, .028)
        if j < 3:
            for s in SIDES:
                for x in np.arange(.056, end-.012, .028):
                    b.box(GR, x, s*(w/2+.001), -.011, .025, .004, .016)
            # The bright castellated cable carrier is very conspicuous
            # against the grey mast even in the distant field camera.
            b.bar(CF, (.025, 0, w*.55), (end, 0, w*.55), .036, .022)
            for x in np.arange(.03, end, .023):
                b.box(AL, x, 0, w*.5, .016, .041, .023)
                b.cyl(GR, (x, -.023, w*.5+.012), (x, .023, w*.5+.012), .005, 10)
    if scoring:
        # Crosswise trough feed, beyond the side plates.
        for side in SIDES:
            rolls(a, GN, .257, side*.080, .172, 3, .026, .029)
            a.bar(GR, (.124, side*.091, .064), (.257, side*.091, .080), .014)
            a.bar(GR, (.129, side*.091, -.069), (.257, side*.091, -.080), .014)
    shaft(a, .0, 0, .127, .02)
    for x, z in ((.129, -.069), (.124, .064)):
        shaft(a, x, z, .099)
    motor(a, (.012, -.055, -.04), Y, .101, .025)
    for s in SIDES:
        a.bar(CF, (.024, s*.107, .06), (.174, s*.107, .025), .016, .024)
        bolts(a, [(.024, s*.117, .058), (.149, s*.117, .031)], s*Y)
        for z in (-.069, .064):
            wheel(a, .124, s*.081, z, .043, .012, BL if z < 0 else GN, CF)
        cable(a, CF, [(-.01, s*.062, -.027), (-.074, s*.041, -.036), (-.116, s*.037, .035), (-.141, 0, .032)], .006)
    stars(i, .278, 0, .144, 7, .051)
    rolls(i, GR, .163, 0, .29, 6, .023, .031)
    shaft(i, 0, 0, .178, .014)
    motor(i, (.066, -.135, .005), Y, .078, .026)
    drive(i, -.116, (.066, 0), (.169, 0), .017)
    i.box(SM, .116, 0, -.027, .14, .275, .003)
    return r


# 1323. The broad folding collector faces the reef in the low coral
# sequence. +X is that end, away from the blue-backed elevator pivot.
@machine('1323', dict(boom=(0, 'arm'), slide=(.5, 'arm'), head=(1, 'arm'),
                     wrist=(1, 'arm'), intake=(0, 'intake'), gate=(0, 'intake')),
         1.21, (24, 107), (-19, 103), ('wrist', (.169, 0, 0), (1, 0, 0)),
         (68, 60, 42, 24, 77, 56), (.05, 65, 43), 0)
def r1323(scoring=False):
    r = Robot('1323', .711)
    k = r.base
    b, m, c, a, i, g = r.moving(_REST[r.team])
    shaft(k, -.213, .257, .258, .019, GR)
    shaft(b, .033, 0, .20, .037, CF)
    shaft(b, .566, 0, .202, .017, BK)
    shaft(m, .671, 0, .133, .015, GR)
    shaft(c, .704, 0, .143, .025, BK)
    shaft(i, 0, 0, .246, .014)
    for s in SIDES:
        y = .206*s
        # Black bearing cheeks, sprung belt tensioner and corner lamps.
        k.box(CF, 0, s*.283, .19, .667, .097, .019)
        k.box(BK, -.206, y, .139, .227, .043, .105)
        plate(k, CF, [(-.336, .175), (-.324, .272), (-.21, .321), (-.051, .176)], s*.245, .009)
        print_blocks(k, r.rng, np.array([-.232, s*.251, .224]), -s*X, Z, .138, .068, INK, INDIGO, 2, 2)
        pulley(k, (-.213, s*.251, .257), s, .046)
        motor(k, (-.184, s*.195, .207), -s*Y, .094)
        k.bar(BK, (-.305, s*.19, .18), (-.292, s*.19, .294), .028)
        lamp(k, np.array([-.292, s*.19, .277]))
        k.box('led_amber', .293, s*.294, .21, .026, .013, .006)
        # Fluted anodized uprights. The pockets between the black
        # cheek webs expose the individual blue channels.
        b.box(CF, .255, y, -.074, .531, .029, .143)
        for j in range(4):
            z = -.053+j*.035
            b.bar(INDIGO, (.062, s*.225, z), (.475, s*.225, z), .024, .031)
            b.bar(BL, (.068, s*.238, z+.009), (.471, s*.238, z+.009), .003, .003)
            b.bar(INDIGO, (.082, s*.181, z), (.462, s*.181, z), .026, .031)
        for z in (-.081, .081):
            b.bar(BK, (0, y, z), (.504, y, z), .057, .027)
            for x in (.076, .17, .28, .414, .484):
                bolts(b, [(x, s*.237, z)], s*Y, .0034)
        for x in (.042, .478):
            b.box(BK, x, y, -.1, .065, .081, .197)
            pulley(b, (x, s*.237, 0), s, .032)
        b.bar(CF, (.128, s*.239, 0), (.414, s*.239, 0), .022, .094)
        led(b, (.151, s*.254, 0), (.397, s*.254, 0), s*Y, JADE, .031)
        b.box('led_ice', .273, s*.294, -.009, .234, .004, .018)
        b.box(INDIGO, .271, s*.135, -.087, .462, .055, .051)
        truss(b, BK, (.03, s*.118, -.12), (.503, s*.118, -.12), (0, .085, 0), .012, 7, .01)
        # Trailing blue ribs are visible edge-on in the rear camera.
        for j in range(3):
            b.box(INDIGO, .265, s*(.135+.03*j), -.116, .345, .027, .036)
        plate(b, BK, [(.447, -.088), (.488, -.086), (.553, -.032), (.508, .101), (.468, .086)], s*.207, .015)
        for x in (.514, .548, .581, .614):
            m.bar(CF, (x, s*.198, -.065), (x, s*.198, .06), .018)
            m.bar(BK, (x, s*.198, .058), (x, s*.15, .058), .014)
        for j in range(3):
            cable(m, BK, [(.129, s*.116, .042), (.432, s*.138, .049),
                  (.504, s*(.208+.004*j), .071), (.647, s*.132, .064), (.65, s*.109, -.018)], .004)
        # Inner slides behind the tapered cap.
        b.box(BK, .348, s*.188, -.02, .68, .018, .046)
        b.box(CF, .62, s*.19, -.037, .126, .021, .012)
        pulley(b, (.658, s*.191, 0), s, .019, CF)
        c.box(CF, .354, s*.093, -.034, .681, .029, .061)
        c.bar(GR, (.036, s*.11, -.022), (.685, s*.11, -.022), .004, .006)
        for x in (.053, .538):
            pulley(c, (x, s*.101, 0), s, .021, BK)
        # Guide rollers at the foot of each stage and wear strips
        # on the inboard edge of the previous extrusion.
        for kit, y0 in ((m, .157), (c, .107)):
            for x in (.035, .064):
                pulley(kit, (x, s*y0, 0), s, .018, GR)
        for x in np.arange(.065, .693, .032):
            b.box(GR, x, s*.177, -.018, .021, .006, .014)
            m.box(CF, x, s*.13, -.015, .023, .009, .026)
        m.box(CF, .356, s*.148, -.048, .68, .035, .089)
        m.box(INDIGO, .343, s*.127, -.033, .641, .009, .061)
        m.bar(BK, (.05, s*.147, -.061), (.658, s*.147, -.061), .033)
        truss(m, BK, (.069, s*.169, .012), (.676, s*.169, .012), (0, 0, .105), .009, 11, .01)
        drive(m, s*.115, (.041, 0), (.65, 0), .018)
        c.box(BK, .648, s*.097, -.054, .165, .032, .103)
        truss(c, CF, (.564, s*.116, .011), (.708, s*.061, 0), (0, 0, .106), .015, 4, .009)
        pulley(c, (.704, s*.11, 0), s, .036)
        # Pairs of exposed rollers on long parallel forks.
        y = s*.089
        for z in (-.033, .033):
            a.bar(CF, (.0, y, z*.4), (.202, y, z), .026, .022)
            a.bar(BK, (.074, y, z*.65), (.208, y, z*1.8), .016)
            wheel(a, .197, s*.098, z*1.53, .032, .025, 'tyre', CF)
            wheel(a, .163, s*(.055 if scoring else .067), z*1.48, .029, .019, BK, GR)
        louvre(a, (.045, y, 0), Z, X, .067, .131, 3, BK, .011)
        drive(a, s*.119, (.03, 0), (.196, .051), .013, .008)
        a.bar(BK, (.03, y, 0), (.058, y, -.052), .034)
        cable(a, BK, [(0, .13*s, 0), (.029, .137*s, -.065), (.138, .118*s, -.082), (.197, y, -.05)])
        a.bar(BK, (.065, s*.092, -.029), (.068, s*.06, .046), .021)
        wheel(a, .055, s*.103, .014, .039, .026, CF, BK)
        # The scoop folds a second time at the roller carrier.
        y = s*.237
        k.box(BK, .04, y, .175, .08, .029, .078)
        k.bar(CF, (.058, y, .216), (.242, y, .208), .042)
        truss(i, BK, (0, y, 0), (.312, y, 0), (0, 0, .089), .02, 5, .011)
        drive(i, y+s*.02, (.0, 0), (.308, 0), .032, .015)
        plate(i, CF, [(0, -.043), (.218, -.055), (.318, .018), (.295, .068), (.088, .052)], y, .01)
        motor(i, (.223, y, -.024), -s*Y, .095, .023)
        plate(g, BK, [(-.027, -.038), (.197, -.029), (.236, .012), (.201, .071), (.067, .133),
                    (.005, .089)], y, .011)
        truss(g, CF, (0, y+s*.008, 0), (.205, y+s*.008, .025), (0, 0, .059), .011, 4)
        drive(g, s*.26, (.0, 0), (.203, .012), .023)
        pulley(g, (.061, .242*s, .095), s, .023)
        bolts(g, [(.127, s*.25, .067), (.068, s*.25, .052)], s*Y)
    for x in (.592, .634, .666):
        c.bar(BK, (x, -.112, -.049), (x, .112, -.049), .018)
    # Black belly pan, router, breaker and the electronics behind the
    # wrist return. Dark fillets separate the ribbed blue extrusions.
    k.box(BK, -.246, 0, .171, .13, .38, .013)
    k.box(CF, .224, 0, .134, .164, .354, .015)
    terminal(k, (.212, -.077, .15), X, Y, 8)
    k.box(BK, .219, .118, .149, .127, .078, .046)
    k.box(GR, .219, .121, .195, .073, .056, .003)
    print_blocks(k, r.rng, np.array([.222, .123, .199]), X, Y, .064, .043, BK, INK)
    for s in SIDES:
        mount(k, -.21, s*.193, .173, CF)
        loom(k, (-.286, s*.177, .194), (-.206, s*.089, .197), .037)
        loom(k, (-.067, s*.222, .164), (.172, s*.191, .164), .051, 5)
        k.box(CF, -.284, s*.262, .218, .064, .055, .023)
        k.box(GR, -.282, s*.262, .241, .037, .039, .005)
        bolts(k, [(x, s*.273, .21) for x in (.069, .172, .233, .318, -.123)], Z)
        b.box(INDIGO, .267, s*.121, -.123, .391, .052, .036)
        for y in (.106, .126, .146):
            b.box(BL, .267, s*y, -.127, .354, .008, .006)
        for j in range(5):
            x = .102+.071*j
            b.bar(CF, (x, s*.104, -.127), (x, s*.155, -.127), .005)
        b.box(BK, .473, s*.155, -.087, .047, .112, .156)
        bolts(b, [(.473, s*y, -.09) for y in (.139, .159, .179)], -Z, .003)
        b.bar(CF, (.443, s*.19, -.115), (.573, s*.146, -.045), .025)
        pulley(b, (.466, s*.241, -.033), s, .023, BK)
        for j in range(3):
            cable(i, BK, [(.022, s*.211, .049), (.115, s*.202, .059+.006*j),
                  (.255, s*.2, .042), (.302, s*.216, .025)], .004)
        # The broad white panel is also visible below the raised scoop.
        i.box('rb_label', .157, s*.085, -.028, .111, .141, .003)
        print_blocks(i, r.rng, np.array([.154, s*.085, -.029]), -s*Y, -s*X, .135, .103, BK, GR, 3, 2)
    for x in (.074, .356, .485):
        b.bar(BK, (x, -.211, -.095), (x, .211, -.095), .034, .032)
    louvre(b, (.088, 0, -.114), Y, X, .128, .396, 5, CF, .011)
    for j in range(5):
        cable(b, BK, [(.043, .108, -.122), (.142, .074+.01*j, -.126), (.28, .063, -.129-j*.004),
                    (.526, .028, -.107), (.562, 0, -.031)], .0045)
    chain(m, (.055, -.063, -.063), (.612, -.063, -.063))
    motor(c, (.675, -.09, -.02), Y, .101, .035)
    shaft(a, .031, 0, .117, .024, CF)
    for s in SIDES:
        for y in (.174, .201, .224):
            b.box(INDIGO, .27, y*s, -.126, .341, .021, .025)
        b.bar(INDIGO, (.1, .169*s, -.118), (.463, .171*s, -.118), .046, .019)
        b.box(CF, .096, .19*s, -.128, .045, .101, .045)
    i.box(BK, .161, 0, -.025, .29, .462, .016)
    i.box('rb_label', .154, 0, -.008, .132, .323, .004)
    print_blocks(i, r.rng, np.array([.154, 0, -.003]), Y, -X, .307, .12, BK, GR, 3, 2)
    g.box(CF, .051, 0, -.023, .128, .467, .017)
    shaft(g, .203, .012, .255, .023, CF)
    rolls(g, BK, .201, .012, .45, 10, .031, .038)
    shaft(g, .064, .094, .253, .018, GR)
    rolls(g, GR, .064, .094, .434, 6, .024, .061)
    shaft(g, .0, 0, .256, .016, BK)
    for s in SIDES:
        g.bar(BK, (.089, s*.226, .104), (.2, s*.226, .117), .019)
        g.bar(CF, (.19, s*.226, .114), (.218, s*.226, .003), .019)
        g.bar(CF, (.064, s*.221, .097), (.067, s*.221, -.007), .029)
    shaft(g, .2, .117, .239, .013, BK)
    return r

# 4272. +X is out through the green wheels, away from the station
# funnel. The rear roller and tray are the assumed pickup side.
@machine('4272', dict(slide=(.39, None), inner=(.78, None), carriage=(1, None),
                     wrist=(1, 'arm'), feed=(1, None), intake=(0, 'intake')),
         1.59, (-49, 42), (-32, 85), ('wrist', (.235, 0, 0), (1, 0, 0)),
         (-31, -17, -17, -4, 26, -34), (.41, -21, 38))
def r4272(scoring=False):
    r = Robot('4272', .723)
    k = r.base
    m, b, c, feed, a, i = r.moving(_REST[r.team])
    k.box(TRAY, 0, 0, .196, .674, .677, .006)
    k.box(TOMATO, 0, 0, .203, .658, .646, .003)
    for s in SIDES:
        # Main hoist has channels with two polished lips, thin stays
        # behind the tube, and translucent aprons around the lower bay.
        y = s*.252
        for kit, x, w, z0, z1, half in ((k, .078, .049, .142, 1.019, .252),
                                    (m, .065, .041, .203, .995, .208),
                                    (b, .076, .034, .228, .946, .17)):
            kit.box(AL, x, s*half, z0, w, .032, z1-z0)
            kit.box('rb_mica', x, s*(half+.017), z0, .017, .003, z1-z0)
            for t in SIDES:
                kit.box(SH, x+t*w*.44, s*(half+.017), z0, .006, .004, z1-z0)
                kit.cyl(CF, (x+t*w*.67, s*half, z0), (x+t*w*.67, s*half, z1), .003, 10)
            for z in (z0+.041, z1-.025):
                kit.box(GR, x, s*half, z-.024, w+.015, .039, .052)
                pulley(kit, (x, s*(half+.015), z), s, .017, AL)
            bolts(kit, [(x-.012, s*(half+.019), z) for z in np.arange(z0+.09, z1-.055, .103)], s*Y, .0033)
        k.cyl('rb_pale', (-.234, s*.314, .186), (.083, y, .991), .011, 12)
        k.cyl(GR, (.311, s*.291, .192), (.079, y, .817), .007, 12)
        k.bar(AL, (-.197, s*.303, .185), (.083, s*.267, .398), .019)
        plate(k, AL, [(.035, .892), (.098, .942), (.113, 1.019), (.018, 1.035), (-.03, .988)], s*.28)
        bolts(k, [(.071, s*.284, .956), (.09, s*.284, 1.003), (.012, s*.284, .99)], s*Y)
        pane(k, [(-.265, s*.285, .211), (.304, s*.285, .211), (.127, s*.285, .367),
                (-.081, s*.285, .538), (-.221, s*.285, .463)], TOMATO)
        truss(k, AL, (-.252, s*.289, .236), (.063, s*.289, .416), (-.021, 0, .045), .008, 6)
        # Bent polycarbonate funnel. The clear lips project past the
        # smaller throat and catch light edge-on from the field camera.
        pane(k, [(-.34, s*.255, .81), (-.034, s*.25, .79), (-.055, s*.112, .53), (-.304, s*.115, .51)])
        pane(k, [(-.355, s*.29, .855), (-.015, s*.287, .827), (-.034, s*.25, .79), (-.34, s*.255, .81)])
        pane(k, [(-.304, s*.115, .51), (-.055, s*.112, .53), (.011, s*.11, .376), (-.185, s*.113, .301)], TOMATO)
        pane(k, [(-.352, s*.232, .616), (-.342, s*.305, .719), (-.145, s*.305, .71),
                (-.065, s*.232, .571), (-.142, s*.232, .442), (-.294, s*.232, .451)])
        for x in (-.311, -.202, -.092):
            k.bar(ED, (x, s*.27, .804), (x, s*.12, .523), .006)
        # Forked gussets with open triangular lightening holes.
        truss(k, AL, (-.316, s*.317, .701), (-.101, s*.317, .619), (.045, 0, .108), .01, 5)
        k.bar(AL, (-.287, s*.304, .27), (-.278, s*.317, .669), .018)
        bolts(k, [(x, s*.322, z) for x, z in ((-.273, .652), (-.134, .682), (-.167, .599))], s*Y)
        # Moving carriage on four bearing blocks per side.
        c.box(GR, .066, s*.14, -.117, .061, .023, .218)
        for z in (-.093, .086):
            pulley(c, (.081, s*.135, z), s, .019, BK)
        truss(c, AL, (.065, s*.13, -.095), (.165, s*.116, .036), (.04, 0, -.025), .012, 4)
        motor(c, (.032, s*.132, .055), -s*Y)
        c.box(AL, .114, s*.109, -.046, .136, .029, .037)
        c.box('rb_mica', .138, s*.109, -.049, .111, .018, .006)
        c.box(GR, .179, s*.109, -.057, .031, .037, .061)
        # Two opposing belt runs, supported by clear cheek plates.
        y = s*.107
        pane(a, [(-.056, y, -.066), (-.047, y, .094), (.093, y, .146), (.248, y, .123),
                (.265, y, .044), (.253, y, -.115), (.133, y, -.143), (.019, y, -.107)])
        for t in SIDES:
            drive(a, s*.058, (.051, t*.099), (.215, t*.098), .041, .018, GN)
            truss(a, AL, (.013, y, t*.08), (.238, y, t*.107), (-.004, 0, .031), .007, 7)
            for x in (.051, .215):
                wheel(a, x, s*(.036 if scoring else .081), t*.099, .049, .023, GN, BK)
                pulley(a, (x, s*.11, t*.099), s, .018, GR)
        drive(a, s*.131, (.0, 0), (.051, -.099), .018)
        motor(a, (.057, s*.048, .091), -s*Y, .046, .021)
        # Silver receiving roller on the short hinged tray.
        y = s*.182
        pulley(k, (-.234, s*.172, .261), s, .026, GR)
        k.box(AL, -.234, y, .202, .049, .018, .102)
        truss(i, GR, (0, y, 0), (-.306, y, 0), (0, 0, .062), .011, 6)
        drive(i, y+s*.014, (0, 0), (-.304, 0), .018)
        pane(i, [(0, y, -.025), (-.305, y, -.024), (-.318, y, .066), (-.178, y, .114), (.006, y, .051)])
        mount(k, .078, s*.251, .206, AL)
        # Slotted deck, corner shields, fairleads and routing around
        # the clear floor. Leave the two feed paths open.
        k.box('rb_mica', 0, s*.344, .139, .69, .009, .052)
        k.box(AL, 0, s*.344, .19, .69, .01, .008)
        k.box(TOMATO, -.036, s*.326, .208, .497, .037, .009)
        k.box(GR, .326, s*.192, .211, .014, .189, .009)
        k.box(TRAY, .281, s*.256, .216, .097, .096, .003)
        pane(k, [(.129, .263*s, .205), (.323, .274*s, .205), (.312, .271*s, .273), (.181, .267*s, .317)])
        for j in range(7):
            k.cyl(GR, (.225-j*.077, s*.315, .204), (.225-j*.077, s*.315, .211), .004)
        for x in (.18, .262):
            bolts(k, [(x, s*.301, .215), (x, s*.219, .215)], Z, .0032)
        loom(k, (.165, s*.251, .211), (.299, s*.222, .216), .027, 3)
        for x in (-.263, -.19, -.117):
            drill(k, ED, (x, s*.31, .678), X, Z, .073, .076, .022, .005)
        k.cyl(SH, (-.172, s*.303, .695), (-.172, s*.131, .648), .005, 10)
        truss(k, AL, (-.312, s*.29, .829), (-.069, s*.29, .8), (.006, 0, .041), .005, 6, .003)
        bolts(k, [(-.278, s*.317, .694), (-.119, s*.317, .681)], s*Y)
        bolts(k, [(.085, s*.291, .96), (.032, s*.291, .975)], s*Y)
        drive(c, s*.156, (.081, -.091), (.088, .064), .021)
        loom(c, (.064, s*.106, -.071), (.132, s*.114, -.026), .029, 3)
        cable(a, BK, [(.019, s*.118, .007), (.013, s*.129, .08), (.103, s*.133, .134),
                    (.175, s*.127, .139), (.218, s*.119, .096)], .004)
        for j in range(3):
            a.bar(GR, (.121, s*.074, .102+j*.012), (.156, s*.075, .102+j*.012), .008)
        bolts(a, [(.241, s*.111, .095), (.241, s*.111, -.093), (.017, s*.111, -.091)], s*Y)
    # A U return at the bottom of the energy chain and a small coil pack.
    cable(k, BK, [(.034, .115, .278), (.034, .115, .229), (.041, .125, .218), (.061, .151, .219),
          (.094, .171, .224), (.136, .16, .243)], .011, X)
    motor(k, (.082, .181, .244), -Y, .126, .037, GR)
    shaft(k, .081, .249, .208, .016)
    rolls(k, GR, .081, .249, .29, 4, .023, .039)
    terminal(k, (-.137, -.157, .209), X, Y, 5)
    for j in range(7):
        x = .18+.019*j
        k.box(TOMATO, x, .0, .207, .012, .35, .003)
    # Backboard and abstract label panels seen through the railings.
    pane(k, [(-.335, -.269, .305), (-.335, .269, .305), (-.335, .269, .689), (-.335, -.269, .689)], SM)
    for s in SIDES:
        for j in range(4):
            k.box('rb_label', -.341, s*.113, .358+j*.08, .004, .167-.014*j, .052)
            print_blocks(k, r.rng, np.array([-.344, s*.113, .385+j*.08]), -Y, Z, .14-.012*j, .04, BK, TRAY, 1, 2)
    pane(k, [(-.341, -.256, .815), (-.341, .256, .815), (-.289, .109, .499), (-.289, -.109, .499)])
    pane(k, [(-.034, -.25, .79), (-.034, .25, .79), (-.055, .112, .53), (-.055, -.112, .53)], TOMATO)
    for z, x, w in ((.697, -.331, .238), (.493, -.28, .151), (.349, -.165, .144)):
        shaft(k, x, z, w, .017, AL)
        rolls(k, GR, x, z, w*2, 7, .021, .037)
    # Stagger the return beams behind the moving carriage.
    for kit, x, y, z, h in ((k, -.067, .297, 1.023, .252), (m, -.032, .223, .985, .208), (b, .002, .189, .938, .17)):
        for s in SIDES:
            kit.bar(AL, (x, s*h, z), (.088, s*h, z), .023, .027)
            bolts(kit, [(x+.037, s*h, z+.014)], Z)
        kit.bar(AL, (x, -y, z), (x, y, z), .031, .026)
        kit.bar(GR, (x+.016, -y, z), (x+.016, y, z), .005, .016)
        for j in range(-4, 5):
            kit.cyl(BK, (x, j*.039, z+.012), (x, j*.039, z+.014), .005, 10)
    chain(k, (.034, .115, .22), (.034, .115, .984))
    chain(m, (.013, .082, .215), (.013, .082, .967))
    cable(m, BK, [(.021, .114, .288), (.01, .109, .197), (.01, .078, .173), (.01, .055, .206), (.016, .056, .86)], .009, X)
    chain(b, (.035, .054, .24), (.035, .054, .895))
    for j in range(4):
        cable(b, BK, [(.04, .058, .888), (.022, .034, .92), (.01, .016+j*.006, .88),
                    (.019, .008+j*.007, .31), (.045, .065, .248), (.046, .117, .304)], .0039, X)
    for s in SIDES:
        k.box(AL, .294, s*.285, .205, .105, .121, .01)
        motor(k, (.317, s*.249, .239), -X, .102, .03)
        k.box(GR, -.302, s*.267, .21, .089, .081, .023)
        cable(k, BK, [(.287, s*.251, .252), (.225, s*.292, .26), (.143, s*.277, .244),
                    (.105, s*.269, .381), (.1, s*.276, .774)], .005)
        pane(k, [(.034, s*.136, .225), (.034, s*.22, .694), (-.191, s*.22, .694),
                (-.185, s*.136, .225)], TOMATO)
        c.bar(GR, (.05, s*.104, .074), (.105, s*.104, .112), .03)
        cable(c, BK, [(.055, s*.126, .084), (.017, s*.13, .119), (.021, s*.109, .147),
                    (.117, s*.08, .136), (.134, s*.086, .01)])
        bolts(c, [(.068, s*.154, z) for z in (-.06, -.037, .052)], s*Y)
        feed.bar(SH, (-.136, s*.109, -.012), (.013, s*.109, -.012), .018, .019)
        pulley(feed, (0, s*.131, 0), s, .024, GR)
    lamp(k, np.array([.083, -.209, 1.006]))
    shaft(feed, 0, 0, .139, .016)
    shaft(c, .06, -.103, .144, .027, GR)
    for x in (.051, .215):
        for z in (-.099, .099):
            shaft(a, x, z, .122, .009)
    shaft(i, -.304, 0, .193, .035, SH)
    rolls(i, GN, -.172, .011, .352, 6, .024, .024)
    shaft(i, 0, 0, .19, .019)
    i.box(TOMATO, -.138, 0, -.031, .272, .355, .004)
    return r

# 2073. +X is the end opposite the transverse pivot shaft, where the
# pipe rollers come down to the carpet. Intake articulates the lower jaw.
@machine('2073', dict(boom=(0, 'arm'), middle=(1/3, 'arm'), inner=(2/3, 'arm'),
                     end=(1, 'arm'), wrist=(1, 'arm'), intake=(1, 'intake')),
         1.348, (-2, 96), (-35, 32), ('wrist', (.136, 0, 0), (1, 0, 0)),
         (63, 51, 35, 19, 84, 0), (.108, 33, 3), 0)
def r2073(scoring=False):
    r = Robot('2073', .708)
    k = r.base
    b, m, n, e, a, i = r.moving(_REST[r.team])
    k.box(CF, 0, 0, .209, .674, .679, .012)
    k.box('rb_mat', .063, 0, .222, .549, .602, .009)
    for s in SIDES:
        # Flat black felt over the electronics, retaining clips, smoked
        # perimeter deflectors and the short printed side board.
        y = .329*s
        pane(k, [(-.33, y, .172), (.299, y, .172), (.337, y, .254), (.214, y, .3), (-.328, y, .361)], SM)
        plate(k, CF, [(-.338, .168), (-.041, .168), (-.089, .322), (-.327, .363)], s*.337, .005)
        print_blocks(k, r.rng, np.array([-.221, .341*s, .305]), -s*X, Z, .16, .049, TEAL, TEAL, 1, 1)
        for j, color in enumerate((BL, 'rb_copper', 'anod_gold')):
            print_blocks(k, r.rng, np.array([-.273+j*.068, .341*s, .245]), -s*X, Z, .062, .064, color, color, 1, 1)
        for x in (-.294, .29):
            k.box(GR, x, y, .187, .019, .012, .096)
            bolts(k, [(x, s*.337, .195), (x, s*.337, .273)], s*Y)
            k.box(SH, x, .248*s, .232, .058, .058, .004)
            k.box(BK, x, .248*s, .236, .042, .026, .008)
        # Bearings and reduction drive for the pair of pivoting rails.
        plate(k, 'rb_mica', [(-.34, .166), (-.171, .169), (-.192, .306), (-.24, .386), (-.326, .375)], s*.275, .015)
        motor(k, (-.248, s*.27, .269), -s*Y, .095, .036)
        drive(k, s*.289, (-.21, .264), (-.273, .345), .044, .021)
        ring(k, SH, (-.273, s*.296, .345), X, Z, .052, .035, .014, 24, True)
        for j in range(4):
            cable(k, (BK, RD, CF, BK)[j], [(-.264, s*.233, .239), (-.188, s*(.254+.013*j), .277),
                  (-.078, s*.294, .234+j*.004), (.117, s*.311, .232), (.286, s*.293, .209)], .0035, Z)
        # Four nested sections. The paired black belts and narrow raised
        # rails leave a bright stripe along each polished extrusion.
        for j, kit in enumerate((b, m, n, e)):
            y = s*(.236-.036*j)
            length = .52+.021*j
            z = .064-.006*j
            kit.box(SH if j%2 else AL, length/2, y, -z/2, length, .033, z)
            kit.bar('rb_brushed', (.021, y, z/2), (length, y, z/2), .031, .006)
            kit.bar(GR, (.029, y+s*.016, 0), (length, y+s*.016, 0), .005, .012)
            kit.bar(SH, (.027, y+s*.017, -z*.31), (length, y+s*.017, -z*.31), .006, .009)
            for x in (.025, length-.022):
                kit.box(GR, x, y, -z*.61, .044, .035, z*1.22)
                pulley(kit, (x, y+s*.013, 0), s, .019, SH)
            if j > 0:
                for x in (.037, .072):
                    pulley(kit, (x, y+s*.011, -.006), s, .013, GR)
            if j < 3:
                for x in np.arange(.061, length-.01, .028):
                    kit.box(GR, x, y-s*.016, -.012, .019, .004, .011)
            for x in np.arange(.063, length-.033, .064):
                kit.cyl(GR, (x, y, z*.51), (x, y, z*.51+.005), .0038)
            if j in (0, 2):
                drive(kit, y, (.038, 0), (length-.018, 0), .041 if not j else .035, .019)
        y = .257*s
        drive(b, s*.274, (.014, 0), (.487, 0), .043, .019)
        b.box(BELT, .255, s*.274, .04, .465, .02, .019)
        b.bar(GR, (.023, s*.286, .018), (.49, s*.286, .018), .011, .013)
        for x in (.018, .484):
            b.cyl(CF, (x, s*.266, 0), (x, s*.284, 0), .054, 16)
            ring(b, GR, (x, s*.286, 0), X, Z, .053, .046, .004)
            bolts(b, [(x+.036*np.cos(t), s*.29, .036*np.sin(t)) for t in np.arange(5)*1.257], s*Y, .003)
        b.box(AL, .263, s*.24, .038, .434, .023, .006)
        for x in (.015, .487):
            pulley(b, (x, s*.286, 0), s, .03, GR)
        for j in range(3):
            cable(b, (BK, 'rb_copper', BK)[j], [(.019, s*.242, -.033), (.085, s*.263, -.046),
                (.143, s*.252, -.037-.004*j), (.419, s*.25, -.037), (.464, s*.26, -.007)], .003)
        bolts(b, [(x, s*.247, .034) for x in np.arange(.022, .49, .05)], Z, .003)
        for j in range(3):
            k.box(CF, .244, s*(.17+.042*j), .233, .084, .035, .008)
            k.box(SH, .279, s*(.17+.042*j), .241, .013, .029, .003)
        louvre(b, (.046, y, 0), Z, X, .085, .221, 4, AL, .006)
        bolts(b, [(.041, y+s*.004, .025), (.232, y+s*.004, -.024)], s*Y)
        plate(e, AL, [(.483, -.027), (.563, -.049), (.603, -.03), (.606, .028), (.552, .054), (.479, .033)], s*.151, .009)
        drive(e, s*.163, (.429, 0), (.582, 0), .026)
        motor(e, (.43, s*.135, .0), -s*Y, .079, .023)
        # Claw is open between the two thin triangular tube frames.
        y = s*.147
        a.bar(SH, (0, y, 0), (.084, y, .079), .019)
        a.bar(GR, (.084, y, .079), (.182, y, .078), .013)
        a.cyl(AL, (.183, y, .078), (.19, y, -.066), .008, 12)
        pane(a, [(.004, y, -.039), (-.027, y, .029), (.092, y, .104), (.184, y, .079), (.159, y, -.014)], SM)
        drive(a, s*.161, (.003, .001), (.091, .071), .017, .009)
        pulley(a, (.0, y, .0), s, .03, GR)
        for yy in ((.044, .125) if scoring else (.065, .125)):
            wheel(a, .099, s*yy, .079, .035, .037, 'tyre', GR)
            wheel(i, .121, s*yy, -.079 if scoring else -.068, .032, .026, BK, CF)
        i.bar(AL, (.0, y, 0), (.12, y, -.068), .018)
        i.bar(GR, (.12, y, -.068), (.202, y, -.081), .013)
        drive(i, s*.155, (0, 0), (.122, -.068), .014, .01)
        i.cyl(BK, (.19, s*.145, -.081), (.213, s*.186, -.095), .014, 12)
        a.box(BK, .095, s*.184, .068, .027, .046, .022)
        cable(e, BK, [(.401, y, -.013), (.461, s*.182, .021), (.516, s*.18, .076), (.569, s*.152, .041)])
        # Deck cutouts, internal wiring, small captive fasteners and
        # radius blocks along both sides of the fabric-covered panel.
        loom(k, (-.25, s*.126, .224), (-.17, s*.231, .228), .036, 3)
        loom(k, (.104, s*.269, .22), (.225, s*.299, .231), .039, 4)
        terminal(k, (-.162, s*.201, .231), -s*Y, s*X, 5)
        k.bar(CF, (-.156, s*.236, .234), (.136, s*.236, .234), .009)
        k.box('rb_mica', .145, s*.217, .228, .026, .092, .009)
        k.box(GR, .312, s*.14, .226, .039, .153, .009)
        k.box(BK, .313, s*.14, .234, .033, .142, .009)
        bolts(k, [(x, s*.222, .233) for x in (-.084, .023, .114, .198)], Z, .0031)
        bolts(k, [(.312, s*y, .245) for y in (.083, .201)], Z)
        # Pair of turned-over lips next to the cross shaft. These are
        # fixed to the outside stage in the folded cage configuration.
        plate(b, 'rb_mica', [(.034, .004), (.053, .002), (.139, .104), (.125, .142),
              (.08, .144), (.079, .127), (.109, .116), (.102, .102)], s*.207, .011)
        b.bar(SH, (.082, s*.207, .131), (.121, s*.207, .137), .012)
        b.bar(CF, (.041, s*.206, .018), (.104, s*.206, .105), .018)
        pulley(b, (.069, s*.218, .023), s, .017, GR)
        # Thin return runs and bright cable ferrules visible edge-on.
        for j, kit in enumerate((m, n, e)):
            y = s*(.199-.036*j)
            kit.cyl('rb_mica', (.01, y, -.042), (.538, y, -.042), .004, 10)
            for x in (.035, .331, .514):
                kit.box(GR, x, y, -.047, .026, .035, .013)
                bolts(kit, [(x, y, -.048)], -Z, .0032)
        for j in range(6):
            y = s*(.284+.002*(j%2))
            b.box(CF, .183+j*.051, y, -.016, .016, .008, .032)
        for j in range(3):
            cable(a, BK, [(.015, s*.112, .025), (.049, s*.119, .099+j*.004),
                  (.094, s*.125, .117), (.146, s*.123, .093)], .0035)
        a.cyl(BK, (.152, s*.15, .095), (.161, s*.177, .095), .007, 12)
        a.bar(SH, (.124, s*.154, .07), (.155, s*.17, .095), .012)
        i.bar(GR, (.201, s*.144, -.075), (.139, s*.116, -.064), .009)
    k.box('rb_mat', -.036, 0, .233, .234, .345, .002)
    k.box(CF, -.11, 0, .235, .017, .273, .002)
    for y in (-.139, .139):
        k.box('rb_mica', -.118, y, .237, .039, .024, .004)
        bolts(k, [(-.106, y, .242)], Z, .003)
    shaft(k, -.273, .345, .324, .028, GR)
    rolls(k, 'rb_mica', -.273, .345, .541, 9, .033, .049)
    for s in SIDES:
        pane(k, [(-.331, .322*s, .29), (-.323, .322*s, .429), (-.244, .322*s, .425), (-.106, .322*s, .299)], SM)
        a.bar(GR, (.084, .147*s, .079), (.153, s*.192, .105), .013)
        wheel(a, .16, s*.177, .098, .025, .029, BK, CF)
    k.box(CF, .145, 0, .232, .048, .28, .007)
    for y in (-.125, .125):
        bolts(k, [(.145, y, .24)], Z)
    k.box(GR, .236, .284, .213, .084, .058, .039)
    lamp(k, np.array([.246, .284, .252]))
    pane(k, [(.328, -.317, .171), (.328, .317, .171), (.328, .317, .281), (.328, -.317, .281)], SM)
    for j in range(11):
        y = (j-5)*.052
        k.box(GR, -.308, y, .174, .048, .045, .094)
        k.box(CF, -.333, y, .178, .006, .042, .048)
        bolts(k, [(-.336, y, .218)], -X, .003)
    for kit, x, w in ((b, .041, .255), (b, .506, .251), (m, .078, .216), (m, .524, .221),
                    (n, .108, .18), (n, .535, .176), (e, .556, .149)):
        kit.bar('rb_brushed', (x, -w, -.018), (x, w, -.018), .024, .022)
        for y in (-w+.034, w-.034):
            kit.box(GR, x, y, -.031, .029, .02, .03)
            bolts(kit, [(x, y, 0)], Z)
    for j in range(3):
        y = (j-1)*.028
        b.bar(CF, (.037, y, .018), (.12, y, .018), .014)
    shaft(a, 0, 0, .168, .019)
    shaft(a, .099, .079, .178, .008)
    shaft(a, .188, .078, .163, .012, CF)
    shaft(i, .121, -.068, .166, .007)
    shaft(i, .196, -.081, .19, .009, GR)
    motor(a, (.016, -.08, .002), Y, .1, .024, GR)
    return r

# 4414. +X on the open arm side, opposite the banks of star rollers.
@machine('4414', dict(slide=(.5, None), inner=(.94, None), carriage=(1, None),
                     arm=(1, 'arm'), wrist=(1, 'arm'), intake=(0, 'intake')),
         1.02, (-96, 89), (-31, 86), ('wrist', (.117, 0, 0), (1, 0, 0)),
         (38, 18, -18, -36, 69, -90), (.09, 37, -30))
def r4414(scoring=False):
    r = Robot('4414', .69)
    k = r.base
    passive = scoring == "passive"
    rest = _REST[r.team]
    if passive:
        import scoring25 as score
        rest = dict(rest, wrist=(.681, 0, .875))
    m, n, c, a, w, i = r.moving(rest)
    if passive:
        score.fork(w, 'tyre', CF, GR)
    for s in SIDES:
        # Slightly raked carbon lift with a teal end plate. Little
        # triangular outriggers carry the outboard camera blocks.
        y = s*.177
        for j, kit in enumerate((k, m, n)):
            z0 = .148+.037*j
            z1 = 1.019-.036*j
            y = s*(.177-.045*j)
            p = np.array([.03-.058*z0, y, z0])
            q = np.array([.03-.058*z1, y, z1])
            kit.bar(BK, p, q, .044-.007*j, .062-.009*j)
            for t in SIDES:
                d = t*(.032-.004*j)*X
                kit.bar(CF, p+d, q+d, .034-.008*j, .006)
            kit.cyl(BELT, p-.038*X, q-.038*X, .004, 12)
            kit.bar('rb_mica', p+s*(.021-.003*j)*Y, q+s*(.021-.003*j)*Y, .005, .009)
            for v in (p+.032*Z, q-.028*Z):
                kit.box(CF, v[0], y, v[2]-.025, .079-.008*j, .05-.006*j, .046)
                pulley(kit, v+s*.012*Y, s, .02, CF)
            for z in (.39, .69, .938-j*.037):
                kit.box(CF, .03-.058*z, y, z, .072-.01*j, .051-.006*j, .016)
                bolts(kit, [(.048-.058*z, y+s*(.026-j*.003), z+.008)], s*Y, .003)
        y = s*.177
        k.box(AL, -.025, y, .984, .092, .059, .05)
        k.box(TEAL, -.026, y, 1.028, .084, .076, .018)
        truss(k, AL, (-.028, y, .968), (-.031, s*.305, .998), (0, 0, .049), .009, 4)
        k.box(TEAL, -.031, s*.243, 1.012, .081, .129, .011)
        k.box(BK, -.037, s*.281, .958, .059, .073, .041)
        k.cyl(GR, (-.009, s*.282, .979), (.006, s*.282, .979), .017, 12)
        k.cyl('rb_gloss', (.006, s*.282, .979), (.009, s*.282, .979), .012, 12)
        bolts(k, [(-.049, s*.173, 1.046), (-.006, s*.173, 1.046)], Z)
        # Bearing trucks and split pocketed carriage around the computer.
        y = s*.104
        c.box(GR, .038, y, -.146, .044, .022, .204)
        louvre(c, (.066, y, -.162), Y, Z, .054, .206, 4, AL, .014)
        plate(c, GR, [(.022, -.017), (.095, .052), (.144, .019), (.137, -.067), (.043, -.099)], s*.086, .009)
        for z in (-.133, .019):
            pulley(c, (.018, s*.097, z), s, .026, GR)
        pulley(c, (.102, y, 0), s, .047, AL)
        drive(c, s*.128, (.064, -.111), (.102, 0), .027)
        cable(c, BK, [(.064, y, -.145), (.041, y, -.194), (.033, s*.134, -.24), (.021, s*.181, -.183),
                    (.026, s*.182, -.044)], .007, X)
        if passive:
            # The last section of the black boom straddles the pipe.
            a.bar(CF, (0, s*.079, 0), (.59, s*.079, 0), .017, .046)
            drive(a, s*.095, (.014, 0), (.59, 0), .019, .009)
            for x in (.045, .177, .312, .454, .559):
                a.box(BK, x, s*.08, -.016, .014, .022, .042)
                bolts(a, [(x, s*.095, 0)], s*Y, .0033)
        else:
            # Chain drive runs along the boom to the small articulating jaw.
            a.bar(CF, (0, s*.024, 0), (.489, s*.024, 0), .018, .047)
            drive(a, s*.037, (.014, 0), (.489, 0), .019, .009)
            for x in (.045, .177, .312, .454):
                a.box(BK, x, s*.024, -.026, .014, .028, .052)
                bolts(a, [(x, s*.039, 0)], s*Y, .0033)
            y = s*.085
            w.bar(BK, (0, 0, 0), (.032, y, 0), .023)
            plate(w, CF, [(.014, .006), (.05, .053), (.162, .066), (.181, .033), (.068, -.019), (.024, -.016)], y, .009)
            w.bar(BK, (.022, y, 0), (.132, y, -.065), .016)
            w.bar(GR, (.06, y, .04), (.135, y, .067), .009)
            for z in (-.065, .064):
                wheel(w, .14, s*(.057 if scoring else .067), z, .036, .023, 'tyre', CF)
                pulley(w, (.14, y, z), s, .015, BK)
            drive(w, s*.092, (.029, 0), (.14, -.065), .013, .009)
        # Cable bundle, rigging lines and compact gearboxes at the foot.
        k.cyl(BK, (.307, s*.305, .184), (.001, s*.178, .689), .0055, 10)
        truss(k, CF, (.312, s*.236, .189), (.033, s*.182, .373), (.026, 0, .049), .009, 6)
        motor(k, (.041, s*.195, .214), -s*Y, .096, .037)
        motor(k, (-.172, s*.227, .245), -s*Y, .088, .035)
        drive(k, s*.231, (-.016, .213), (-.201, .244), .048, .018)
        ring(k, GR, (-.031, s*.249, .223), X, Z, .048, .035, .012, 26, True)
        for j in range(12):
            rng = r.rng
            x = rng.uniform(.089, .29)
            cable(k, (BK, CF, BK, BK, GR, 'rb_mica', BK, CF, RD, BK, BK, GR)[j],
                  [(.023, s*.166, .31+.009*j), (.056, s*(.173+.008*j), .267+.008*j),
                   (x, s*.264, rng.uniform(.238, .306)), (.21, s*rng.uniform(.12, .28), .22),
                   (.087, s*.149, rng.uniform(.15, .234))], rng.uniform(.0024, .0046), Z)
        y = s*.289
        # Waterjet cheek plates wrap over both rows of compliant wheels.
        k.box(BK, -.204, y, .151, .084, .022, .114)
        k.bar(GR, (-.204, y, .244), (-.084, y, .191), .023)
        plate(i, CF, [(.034, .033), (-.059, .101), (-.218, .133), (-.33, .067),
                    (-.367, -.003), (-.348, -.043), (-.272, -.035), (-.11, .013), (.027, -.053)], y, .011)
        truss(i, BK, (-.05, y+s*.01, .041), (-.307, y+s*.01, .05), (0, 0, .066), .012, 5)
        drive(i, s*.31, (-.014, 0), (-.202, .074), .033)
        drive(i, s*.318, (-.202, .074), (-.342, 0), .026)
        for x, z in ((-.014, 0), (-.202, .074), (-.342, 0)):
            pulley(i, (x, s*.324, z), s, .02)
        cable(i, BK, [(0, y, 0), (-.038, y, .09), (-.166, y, .121), (-.244, y, .106)])
        # Chassis-mounted controls, pneumatic lines and encoder tails.
        mount(k, .018, s*.18, .164, CF)
        terminal(k, (.182, s*.127, .182), X, Y, 6)
        loom(k, (-.15, s*.172, .226), (.037, s*.216, .254), .106)
        loom(k, (.084, s*.236, .238), (.208, s*.22, .283), .073, 3)
        k.box(BK, .254, s*.27, .213, .113, .092, .009)
        bolts(k, [(x, s*.282, .222) for x in (.216, .291)], Z)
        k.box('rb_mica', .237, s*.221, .263, .046, .037, .013)
        truss(k, GR, (.191, s*.232, .187), (.251, s*.222, .376), (.053, 0, -.009), .007, 4, .007)
        # Axle supports, belt tensioner, sensor leads and cable ties.
        i.box(CF, -.115, s*.263, .046, .091, .041, .079)
        i.cyl(BK, (-.09, s*.285, .083), (-.09, s*.319, .083), .042, 14)
        pulley(i, (-.09, s*.317, .083), s, .024)
        bolts(i, [(x, s*.295, z) for x, z in ((-.136, .069), (-.262, .058), (-.225, .015), (-.041, .031))], s*Y)
        for j in range(3):
            cable(i, (BK, CF, GR)[j], [(0, s*.26, 0), (-.032, s*.27, .102+j*.005),
                   (-.084, s*.272, .139+j*.005), (-.204, s*.275, .132),
                   (-.311, s*.28, .068)], .0035)
        # Black anodized pivot covers and two side rails on the bridge.
        pulley(c, (.102, s*.139, .0), s, .032, CF)
        a.box(BK, .071, s*.029, 0, .048, .03, .032)
        if passive:
            cable(a, BK, [(.011, .081*s, -.013), (.227, s*.08, -.029), (.59, s*.085, .006)], .003)
        else:
            cable(a, BK, [(.011, .049*s, -.013), (.075, .038*s, -.026), (.227, s*.032, -.029),
                  (.363, s*.036, -.023), (.489, s*.057, .006)], .003)
        for x in (.028, .157, .337):
            bolts(a, [(x, s*(.081 if passive else .034), .021)], Z, .003)
        k.bar(TEAL, (-.137, s*.178, 1.024), (-.025, s*.178, 1.024), .048, .03)
        k.box('rb_mica', -.119, s*.15, 1.04, .038, .031, .004)
        bolts(k, [(-.119, s*.15, 1.044)], Z, .003)
        # Laced loop above the pivot shaft.
        cable(k, BK, [(.058, s*.168, .222), (.098, s*.189, .391), (.152, s*.213, .422),
              (.197, s*.242, .418), (.208, s*.251, .379), (.171, s*.219, .313)], .005, Y)
        k.bar(CF, (.218, s*.201, .211), (.231, s*.199, .348), .018)
    k.box(TEAL, -.137, 0, 1.007, .06, .374, .034)
    for s in SIDES:
        louvre(c, (.019, s*.077, -.375), Y, Z, .048, .216, 4, GR, .009)
        c.box(CF, .021, s*.106, -.372, .023, .018, .204)
        cable(c, BK, [(.062, s*.053, -.136), (.062, s*.127, -.249), (.053, s*.098, -.394),
                   (.035, s*.084, -.434), (.028, 0, -.446)], .008)
        k.bar(CF, (.136, s*.195, .161), (.009, s*.182, .455), .024)
        k.bar(CF, (-.197, s*.169, .174), (-.023, s*.164, .392), .023)
        for j in range(7):
            x = .1+.015*j
            cable(k, (BK, GR, CF, BK, GR, BK, CF)[j], [(.023, s*.163, .429), (.087, s*.167, .38),
                  (x, s*.212, .276+.018*j), (.184, s*.256, .231), (.117, s*.29, .163)], .004)
        k.cyl(SH, (.046, s*.25, .22), (.231, s*.162, .36), .008, 10)
        if not passive:
            w.bar(BK, (.144, s*.069, .064), (.149, s*.069, -.039), .017)
    k.bar(AL, (.231, -.234, .36), (.231, .234, .36), .025, .014)
    print_blocks(k, r.rng, np.array([-.106, 0, 1.02]), Y, Z, .226, .018, BK, INK, 1, 3)
    for kit, z, h, x in ((m, .939, .136, -.089), (n, .886, .093, -.063)):
        kit.bar(CF, (x, -h, z), (x, h, z), .019)
        for s in SIDES:
            kit.bar(CF, (x, s*h, z), (-.021, s*h, z), .018)
    c.box(CF, -.021, 0, -.215, .011, .147, .248)
    louvre(c, (-.029, 0, -.208), Y, Z, .129, .223, 5, 'rb_mica', .006)
    c.box('rb_mica', .061, 0, -.167, .04, .167, .169)
    motor(c, (.076, -.096, -.057), Y, .169, .034)
    shaft(c, .102, 0, .118, .019)
    shaft(c, .102, 0, .049, .024, GR)
    shaft(a, 0, 0, .041, .026, CF)
    c.box(BK, .097, 0, -.144, .027, .144, .096)
    c.box(CF, .115, 0, -.136, .012, .124, .081)
    c.box('rb_label', .123, 0, -.099, .002, .075, .033)
    for j in range(10):
        c.box(GR, .128, (j-4.5)*.01, -.127, .004, .004, .016)
    for z in (-.178, -.222):
        for j in range(6):
            drill(c, AL, (.067, (j-2.5)*.042, z), Y, Z, .042, .044, .015, .007)
    chain(m, (-.066, -.115, .228), (-.11, -.115, .926))
    lamp(k, np.array([.209, .297, .197]))
    if passive:
        for mat, verts in c.v.items():
            pts = np.asarray(verts)
            pts[:, 2] = np.maximum(pts[:, 2], -.18+.35*(pts[:, 2]+.18))
            c.v[mat] = pts.tolist()
    else:
        shaft(w, 0, 0, .088, .016)
        shaft(w, .14, .064, .094, .007)
        shaft(w, .14, -.065, .094, .007)
        motor(w, (.035, -.06, .041), Y, .095, .018)
    shaft(i, 0, 0, .324, .02, GR)
    stars(i, -.342, 0, .286, 12, .056)
    stars(i, -.203, .078, .285, 11, .055)
    shaft(i, -.096, .081, .288, .032, SH)
    shaft(i, -.29, .064, .289, .024, GR)
    rolls(i, BK, -.096, .081, .546, 9, .034, .032, 2)
    rolls(i, BK, -.29, .064, .545, 10, .025, .026)
    shaft(i, -.159, .124, .283, .016, AL)
    for y in (-.27, .27):
        i.bar(BK, (-.166, y, .079), (-.159, y, .129), .02)
    k.box('rb_mica', .237, 0, .316, .052, .088, .039)
    k.cyl('rb_gloss', (.26, 0, .342), (.275, 0, .342), .022, 14)
    rolls(i, BK, -.095, .018, .56, 8, .019, .044)
    return r

# 1690. +X is the suction cup side of the A frame. Green rollers
# fold down over the rear bumper. The cup grips the side of the pipe.
@machine('1690', dict(slide=(.48, None), shuttle=(1, None), arm=(1, 'arm'),
                     wrist=(1, 'arm'), intake=(0, 'intake')),
         1.06, (-94, 86), (-29, 92), ('wrist', (.114, 0, 0), (0, 0, 1)),
         (29, 10, -12, -54, 67, -88), (.045, 5, 78))
def r1690(scoring=False):
    r = Robot('1690', .706)
    k = r.base
    m, c, a, w, i = r.moving(_REST[r.team])
    for s in SIDES:
        # The centre column is very narrow head-on. The two diagonal
        # stays in side view fan out to the corners of the chassis.
        y = s*.088
        for z in (.772, .887, .963):
            pulley(k, (.017, s*.073, z), s, .015, GR)
        for z in (.252, .377):
            pulley(m, (.004, s*.063, z), s, .017, CF)
        k.box(CF, -.017, y, .134, .049, .026, .892)
        truss(k, CF, (-.017, s*.104, .182), (-.017, s*.104, 1.014), (.045, 0, 0), .007, 27, .007)
        truss(k, AL, (-.046, y, .216), (-.046, y, 1.017), (0, .024, 0), .005, 32, .005)
        k.bar(BK, (-.05, s*.109, .17), (-.05, s*.109, .999), .011, .016)
        m.box('rb_mica', .011, s*.064, .217, .029, .021, .769)
        m.box(CF, .022, s*.055, .213, .014, .006, .775)
        m.cyl(SH, (.023, s*.064, .245), (.023, s*.064, .982), .003, 10)
        drive(m, s*.046, (.015, .249), (.015, .962), .012, .009)
        c.box(BK, .024, s*.043, -.53, .03, .017, .605)
        louvre(c, (.029, s*.053, -.519), X, Z, .036, .529, 13, CF, .005)
        for z in (-.497, -.026):
            pulley(c, (.033, s*.051, z), s, .021, GR)
        for j in range(10):
            bolts(k, [(-.017, s*.107, .21+.082*j)], s*Y, .0027)
        k.cyl(BK, (.323, s*.303, .172), (.119, s*.061, 1.014), .0095, 12)
        k.cyl(CF, (-.321, s*.295, .186), (-.117, s*.065, 1.01), .01, 12)
        k.bar(BK, (-.013, y, .174), (.009, s*.319, .207), .032)
        k.bar(CF, (-.018, s*.09, .413), (.009, s*.301, .179), .021)
        k.cyl(GR, (-.084, s*.08, 1.011), (-.134, s*.073, .883), .008, 12)
        pulley(k, (-.107, s*.086, .91), s, .024, BK)
        plate(k, CF, [(-.328, .175), (-.209, .179), (-.287, .339), (-.323, .295)], s*.289, .008)
        # Printed black skirts in two banks, separated by the mast foot.
        for t in SIDES:
            x = t*.171
            k.box(BK, x, s*.324, .16, .293, .008, .146)
            k.bar(CF, (x-.147, s*.314, .307), (x+.147, s*.314, .307), .012)
            for j in range(2):
                p = np.array([x, s*.329, .214+j*.055])
                print_blocks(k, r.rng, p, -s*X, Z, .276, .055, 'rb_label', INK, 1, 2+j)
                for h in range(2+j):
                    width = .276/(2+j)
                    v = p+s*X*(h-(1+j)/2)*width+Z*.011
                    k.box(INK, v[0], v[1]+s*.001, v[2], width*.61, .001, .006)
            bolts(k, [(x+d*.13, s*.33, .288) for d in SIDES], s*Y, .003)
        # Cantilever and the two paired white sensor plates.
        for z in (.531, .857):
            k.bar(GR, (.028, y, z), (.086, y, z), .013, .018)
            k.box('rb_label', .083, y, z, .031, .046, .008)
            k.box('led_ice', .083, y, z+.008, .017, .029, .002)
        # Low side mechanisms, controllers and wiring around the winch.
        motor(k, (-.128, s*.153, .204), -s*Y, .102)
        k.box(CF, .226, s*.246, .204, .117, .132, .013)
        k.box(BK, .221, s*.252, .217, .061, .085, .036)
        k.box(GR, .211, s*.282, .253, .027, .012, .007)
        for j in range(5):
            cable(k, (BK, CF, BK, RD, BK)[j], [(.208, s*.244, .237), (.194, s*.17, .261),
                   (.081, s*(.127+j*.017), .273), (.045, s*.173, .224), (-.089, s*.154, .166)], .0038, Z)
        a.bar(CF, (0, s*.01, 0), (.378, s*.008, 0), .01, .016)
        a.cyl(BK, (.034, s*.012, -.011), (.379, s*.013, -.009), .003, 10)
        # Green illuminated magazine with blue fingers and black side chain.
        y = .223*s
        plate(i, BK, [(.043, -.042), (-.217, -.059), (-.322, -.042), (-.364, .016), (-.319, .089),
                    (-.141, .122), (-.018, .084)], y, .01)
        truss(i, CF, (-.03, y+s*.008, .016), (-.309, y+s*.008, .032), (0, 0, .119), .014, 6, .008)
        drive(i, s*.245, (.0, 0), (-.271, -.014), .035)
        drive(i, s*.253, (-.27, -.014), (-.307, .071), .026)
        for x, z in ((0, 0), (-.268, -.014), (-.307, .071)):
            pulley(i, (x, s*.258, z), s, .023)
        motor(k, (-.201, s*.249, .246), -s*Y, .079, .032)
        k.bar(BK, (-.218, s*.236, .247), (-.308, s*.274, .191), .021)
        # Cable harness, breaker, vacuum pump and the thin vacuum hose.
        terminal(k, (.123, s*.108, .188), X, Y, 5)
        mount(k, -.017, s*.09, .168, CF)
        loom(k, (.11, s*.141, .213), (.222, s*.201, .211), .054, 5)
        k.box(BK, -.107, s*.261, .172, .115, .071, .042)
        for j in range(4):
            k.box(GR, -.135+.019*j, s*.26, .214, .009, .057, .003)
        pulley(k, (-.018, s*.124, .242), s, .052, CF)
        ring(k, GR, (-.018, s*.151, .242), X, Z, .041, .034, .006, 28, True)
        drive(k, s*.164, (-.126, .214), (-.018, .241), .034)
        k.cyl(GR, (.26, s*.287, .208), (.284, s*.305, .173), .009, 10)
        k.bar(CF, (-.319, s*.199, .164), (-.254, s*.265, .218), .024)
        bolts(k, [(.252, s*.281, .214), (-.256, s*.271, .213)], Z)
        m.bar(BK, (.023, s*.068, .216), (.023, s*.068, .968), .005)
        cable(c, CF, [(.04, s*.044, -.163), (.03, s*.088, -.065), (.026, s*.08, -.02),
                  (.07, s*.053, .027), (.107, s*.018, .024)], .004)
        for x in (.041, .193, .318):
            a.box(CF, x, s*.012, -.015, .014, .012, .027)
        bolts(i, [(x, s*.23, z) for x, z in ((-.146, .085), (-.231, .07), (-.332, .021))], s*Y)
        truss(i, BK, (-.039, s*.19, .096), (-.311, s*.19, .089), (0, .038, 0), .006, 7)
        i.box(CF, -.187, s*.2, -.073, .196, .029, .019)
    cable(a, BK, [(0, -.013, 0), (.022, -.034, .009), (.086, -.025, -.009),
          (.226, -.018, -.013), (.363, -.022, -.007), (.391, -.013, 0)], .0045, Y)
    for j in range(2):
        cable(k, CF, [(-.115, .121, .219), (-.078, .187, .253+j*.01), (.017, .134, .346),
             (.024, .109, .544), (.005, .093, .88), (-.033, .066, .974)], .004)
    # U-shaped cap with a passage for the shuttle and vacuum wand.
    contour = [(.17, .091), (.146, .122), (-.142, .122), (-.17, .091)]
    for mat, z, h in ((CF, 1.004, .013), ('rb_panel', 1.017, .009), ('led_ice', 1.026, .003)):
        k.box(mat, -.112, 0, z, .115, .182, h)
        for s in SIDES:
            k.extrude(mat, [(x, y*s, z) for x, y in contour], Z*h)
    for s in SIDES:
        k.bar('rb_panel', (-.13, .065*s, 1.002), (-.019, .104*s, 1.002), .039, .014)
        k.bar('rb_panel', (.12, .06*s, 1.003), (.12, .107*s, 1.003), .017)
        bolts(k, [(x, s*.107, 1.028) for x in (-.11, .117)], Z, .003)
    k.box(GR, -.117, 0, 1.029, .052, .136, .004)
    k.box(BK, -.117, 0, 1.033, .026, .102, .003)
    shaft(k, -.019, .328, .102, .013)
    shaft(m, .01, .962, .076, .012)
    shaft(c, .063, 0, .084, .026, GR)
    shaft(c, .063, 0, .024, .028, CF)
    shaft(a, 0, 0, .026, .025, BK)
    shaft(c, .023, -.466, .069, .017, BK)
    motor(c, (.039, -.042, -.06), Y, .079, .026)
    a.bar(BK, (.015, 0, 0), (.386, 0, 0), .018)
    shaft(a, .377, 0, .026, .014, BK)
    # Conical bellows on the end of the thin black wand, concentric
    # lips, through bore and four small black contact pads.
    w.cyl(GR, (-.011, 0, 0), (.033, 0, 0), .021, 12)
    w.tube(BK, [X*x for x in (.021, .032, .037, .048, .052, .059)],
           [.024, .05, .04, .071, .06, .08], 16, Y)
    ring(w, 'tyre', (.061, 0, 0), Y, Z, .081, .057, .009)
    for y in SIDES:
        for z in SIDES:
            w.cyl(BK, (.054, .043*y, .043*z), (.07, .043*y, .043*z), .012, 10)
    lamp(k, np.array([.247, .156, .224]))
    for j in range(6):
        u = .072*(Y*np.cos(j*np.pi/3)+Z*np.sin(j*np.pi/3))
        w.cyl(CF, .048*X+u, .064*X+u, .008, 10)
    shaft(i, 0, 0, .246, .02)
    shaft(i, -.079, .047, .223, .022, AL)
    stars(i, -.31, .059, .209, 10, .057, BL)
    stars(i, -.315, -.013, .212, 10, .049, 'rb_strap')
    for x in (-.146, -.204, -.262):
        shaft(i, x, -.038, .219, .026, GN)
        shaft(i, x, -.038, .166, .0268, 'led_lime')
        for y in (-.132, -.075, 0, .075, .132):
            i.cyl(GN, (x, y-.004, -.038), (x, y+.004, -.038), .028, 12)
        rolls(i, BK, x, .046, .416, 7, .021, .034)
    for x in (-.177, -.235):
        shaft(i, x, -.067, .194, .004, 'rb_strap')
    i.box(SM, -.205, 0, -.073, .189, .408, .002)
    i.box('rb_cobalt', -.187, 0, .095, .203, .417, .003)
    shaft(i, -.075, -.042, .217, .021, AL)
    for x in (-.284, -.329):
        shaft(i, x, -.047, .222, .022, 'rb_strap')
    for s in SIDES:
        i.box(CF, -.196, s*.186, -.077, .204, .012, .006)
    return r


def _register_poses():
    """Solve for lift at each chosen arm angle and record actual piece reach."""
    for team in BUILDERS:
        joint, center, axis = HOLD[team]
        levels = {}
        for key, height, arm in zip(('L4', 'L3', 'L2', 'L1', 'net', 'stow'),
                                  (1.83, 1.21, .81, .55, 2.20, None), _ANGLES[team]):
            def locate(lift):
                x, y, z, _, a, _ = pose(team, lift, arm)[joint]
                point = np.array(center)+(.155 if key == 'net' else 0)*np.array(axis)
                return np.array([x, y, z])+point[0]*pitch(-np.degrees(a))+point[2]*pitch(90-np.degrees(a))
            lo, hi = 0., TOP_LIFT[team]
            if height is not None:
                for _ in range(36):
                    mid = (lo+hi)/2
                    if locate(mid)[2] < height:
                        lo = mid
                    else:
                        hi = mid
            levels[key] = (round(lo, 6), arm, round(float(locate(lo)[0]), 5))
        PLACE[team] = levels


_register_poses()


def main():
    import cv2
    import robot_kit
    import field_model
    from y2025.robots25_preview import sheet
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    cv2.setNumThreads(1)
    rows = []
    mats = {**field_model.MATERIALS, **robot_kit.MATERIALS, **MATERIALS}
    for team in BUILDERS:
        r = build(team)
        print(team, len(r['parts']), 'parts', sum(len(p['faces']) for p in r['parts']), 'faces', flush=True)
        row = sheet(posed(r, pose(team, *_SHOW[team])), mats, 520)
        cv2.putText(row, team, (18, 35), cv2.FONT_HERSHEY_DUPLEX, .81, (246, 245, 241), 1, cv2.LINE_AA)
        rows.append(row)
    if not cv2.imwrite(args.out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 96]):
        raise OSError(f'Could not write {args.out}')


if __name__ == '__main__':
    main()
