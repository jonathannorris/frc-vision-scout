"""The six robots of the 2025 Ontario provincial final, modelled by hand from what the broadcast shows of them.

Robot frame: x forward (the side that places coral), y left, z up, the origin on the carpet under the middle. Every robot has
moving parts ("joints", one level under the drive base): `pose(team, lift, arm, intake)` gives each joint's place for a lift
height in metres, an arm angle and an intake angle in degrees, so the truth can carry the same three numbers.

    python y2025/robots25.py --out sheet.jpg        draws all six from four sides, flat shaded, without a render
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import robot_kit as RK  # noqa: E402
from robot_kit import BUMPER_T
from y2025.robots25_parts import (
    AL, GR, BK, CF, WH, INK, PC, SM, RD, OR, BL, GN, YL, CY, SH, BELT, X, Y, Z, SIDES,
    MATERIALS, Shop, bumpers, chassis, plate, pane, line, cable, lamp, truss, drill, ring,
    pulley, rolls, chain, print_blocks,
)


class Robot:
    """Collect meshes by joint and material. None is the drive base."""

    def __init__(self, team, alliance, frame):
        self.team, self.alliance, self.frame = team, alliance, frame
        self.kits, self.at, self.texts = {None: Shop()}, {}, []
        self.rng = np.random.default_rng(int(team))
        bumpers(self.kits[None], self)
        chassis(self)

    def joint(self, name, loc):
        self.at[name] = tuple(map(float, loc))
        self.kits[name] = Shop()
        return self.kits[name]

    def text(self, body, height, at, normal, up, mat="rb_print", joint=None, bold=0.0):
        n, u = np.asarray(normal, float), np.asarray(up, float)
        n, u = n / np.linalg.norm(n), u / np.linalg.norm(u)
        M = np.eye(4)
        M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = np.cross(u, n), u, n, at
        self.texts.append(dict(kind="text", body=body, height=height, matrix=M.tolist(), mat=mat, bold=bold, **({"joint": joint} if joint else {})))

    def finish(self):
        outer = self.frame + 2 * BUMPER_T
        parts = []
        for j, k in self.kits.items():
            for p in k.parts():
                if p["mat"].startswith("rb_pad_"):
                    p["smooth"] = True
                if j:
                    p["joint"] = j
                parts.append(p)
        parts += self.texts
        return dict(team=self.team, alliance=self.alliance, frame=self.frame, outer=outer, parts=parts,
                    joints=[dict(name=j, loc=list(p)) for j, p in self.at.items()])


def r3683(scoring=False):
    r = Robot("3683", "red", .71)
    k = r.kits[None]
    m = r.joint("stage", (0, 0, 0))
    c = r.joint("lift", (0, 0, 0))
    a = r.joint("arm", (.061, 0, .745))
    i = r.joint("intake", (-.263, 0, .225))
    for s in SIDES:
        # Wide, triangulated lift. Cable return just behind the left guide.
        y = s*.203
        k.box(AL, .051, y, .119, .056, .034, .924)
        k.box(SH, .081, y, .164, .009, .038, .86)
        k.box(CF, .023, y, .156, .016, .022, .854)
        k.box(BK, .056, y, .994, .068, .052, .047)
        k.cyl(GR, (.047, y - .033, 1.009), (.047, y + .033, 1.009), .022, 14)
        for x in (-.318, .321):
            k.cyl("rb_pale", (x, s*.306, .155), (.057, s*.223, 1.019), .0125, 12)
            plate(k, GR, [(x - .02, .15), (x + .022, .15), (x, .234)], s*.306)
        k.box("led_blue25", .052, y + s*.019, .553, .012, .004, .421)
        # Moving white diodes emerge as the inner stage clears the blue strip.
        m.box("led_ice", .068, s*.181, .312, .013, .004, .622)
        for z in np.arange(.24, .907, .041):
            m.box(SH, .053, s*.181, z, .011, .005, .009)
        k.box(GN, .05, y + s*.018, .421, .021, .003, .182)
        for z in np.arange(.27, .95, .068):
            k.cyl(SH, (.069, y, z), (.069, y + s*.021, z), .004)
        m.box(AL, .064, s*.164, .183, .044, .031, .8)
        m.box(GR, .043, s*.144, .193, .012, .012, .77)
        m.cyl(BK, (.083, s*.14, .202), (.083, s*.14, .963), .004)
        # Carriage cheeks and pinch wheels around the angled exit.
        c.box(GR, .078, s*.134, .222, .082, .022, .182)
        truss(c, AL, (.086, s*.116, .357), (.322, s*.116, .254), (.036, 0, .098), .012, 6, .007)
        for x, z in ((.1, .365), (.092, .259), (.284, .264)):
            pulley(c, (x, s*.121, z), s, .028)
        truss(a, CF, (0, s*.18, 0), (.16, s*.18, .077), (.01, 0, .045), .009, 4)
        # Tilted second frame and the black triangular webs over the chute.
        i.bar(AL, (0, s*.181, -.068), (-.056, s*.208, .483), .028, .026)
        i.bar(SH, (-.054, s*.205, .437), (.212, s*.153, .19), .018, .023)
        pane(i, [(-.075, s*.207, .505), (-.04, s*.204, .415), (.217, s*.15, .201), (.19, s*.151, .292)])
        y = s*.185
        line(i, BK, [(-.115, y, .491), (-.047, y, .64), (-.016, y, .646), (.06, y, .353), (-.115, y, .491)], .009)
        line(i, BK, [(-.076, y, .555), (.031, y, .466), (-.054, y, .616)], .007)
        i.bar(BK, (-.041, y, .567), (-.102, y, .714), .012, .021)
        pulley(i, (-.042, y, .624), s, .027)
        k.box(GR, -.26, s*.179, .11, .032, .026, .128)
    k.bar(AL, (.049, -.254, 1.039), (.049, .254, 1.039), .037, .031)
    m.bar(GR, (.061, -.18, .934), (.061, .18, .934), .027, .013)
    for s in SIDES:
        pulley(m, (.059, s*.172, .951), s, .026)
        pulley(m, (.056, s*.17, .209), s, .02)
        # Bearing rails and the slotted outer cheek of the claw.
        c.box(AL, .047, s*.131, .205, .054, .025, .226)
        for z in (.224, .326, .416):
            pulley(c, (.043, s*.143, z), s, .023, GR)
        c.cyl(SH, (.252, s*.096, .264), (.252, s*.147, .264), .012)
        truss(c, SH, (.068, s*.102, .435), (.242, s*.102, .413), (0, 0, .056), .007, 5)
        c.cyl("motor", (.109, s*.109, .403), (.109, s*.158, .403), .027, 12)
        c.bar(BELT, (.1, s*.143, .382), (.283, s*.143, .286), .007, .006)
        k.box("rb_label", -.25, s*.26, .213, .032, .012, .001)
        k.box("rb_label", -.25, s*.246, .213, .018, .005, .001)
    chain(k, (.007, .229, .22), (.007, .229, 1.016), .027)
    cable(k, BK, [(.014, .224, .999), (-.012, .226, 1.056), (-.048, .222, 1.049), (-.078, .218, .811), (-.051, .211, .32), (.025, .21, .221)], .009)
    c.bar(AL, (.088, -.134, .327), (.088, .134, .327), .032, .05)
    if scoring:
        # Tilt the pinch wheels together, with the exit still on the carriage.
        head = r.joint("outlet", (.106, 0, .404))
        rolls(head, GN, .116, -.087, .22, 4, .031, .029, 3)
        rolls(head, GN, .227, -.088, .22, 4, .032, .034, 3)
        rolls(head, BK, .116, .082, .212, 3, .026, .032)
        for side in SIDES:
            head.bar(AL, (.116, side*.092, .082), (.227, side*.092, -.088), .013, .012)
    else:
        rolls(c, GN, .204, .302, .22, 4, .031, .029, 3)
        rolls(c, GN, .31, .256, .22, 4, .032, .034, 3)
        rolls(c, BK, .176, .418, .212, 3, .026, .032)
    rolls(a, BK, .16, .077, .35, 3, .023, .113)
    rolls(i, GN, -.042, .624, .307, 6, .043, .025, 4)
    i.bar(AL, (-.042, -.215, .412), (-.042, .215, .412), .029, .026)
    i.bar(AL, (-.021, -.185, .347), (-.021, .185, .347), .027, .018)
    pane(i, [(-.124, -.21, .567), (-.124, .21, .567), (-.044, .205, .41), (-.044, -.205, .41)])
    pane(i, [(-.044, -.205, .41), (-.044, .205, .41), (.215, .153, .199), (.215, -.153, .199)])
    i.box("rb_label", -.036, 0, .102, .005, .354, .218)
    print_blocks(i, r.rng, np.array([-.041, 0, .204]), -Y, Z, .319, .113, BK, RD, 2, 3)
    print_blocks(i, r.rng, np.array([-.041, 0, .272]), -Y, Z, .184, .041, BK, BK, 1, 1)
    for s in SIDES:
        for j in range(11):
            y = (j - 5)*.031
            z = .211 + s*.108
            end = z - s*r.rng.uniform(.017, .04)
            line(i, GR, [(-.041, y, z), (-.041, y, z - s*.011), (-.041, y + .011, end)], .0017)
            i.cyl(GR, (-.04, y + .011, end), (-.038, y + .011, end), .004)
    for j in range(10):
        k.box(GR, -.17 + j*.016, .148, .13, .011, .048, .024)
    for s in SIDES:
        for x in (-.148, .138):
            pulley(k, (x, s*.204, .199), s, .046, GR)
            k.cyl("motor", (x, s*.204, .199), (x, s*.119, .199), .037, 14)
            k.cyl(SH, (x, s*.172, .199), (x, s*.165, .199), .038, 14)
            k.box(AL, x, s*.202, .101, .10, .009, .104)
        for y in (.147, .182):
            k.cyl(BELT, (.04, y*s, .183), (.026, y*s, 1.021), .005)
        k.box(BK, .227, s*.135, .112, .15, .156, .043)
        c.bar(AL, (.04, s*.124, .302), (.144, s*.124, .424), .015, .027)
        pulley(c, (.17, s*.105, .417), s, .034)
        c.cyl("motor", (.14, s*.146, .308), (.14, s*.21, .308), .032, 12)
    for j in range(16):
        y = r.rng.uniform(-.19, .19)
        cable(k, (BK, RD, GR, CF)[j%4], [(-.142, y, .185), (-.204, y + .04, .213),
              (-.29, y*.55, .163), (-.311, -y*.66, .142), (-.215, -y, .171), (-.12, -y, .194)], .0035, Z)
    k.box(BK, -.141, .231, .126, .068, .049, .104)
    k.box("rb_pale", -.098, 0, .181, .148, .178, .02)
    k.box("rb_strap", -.098, 0, .201, .15, .019, .004)
    for j in range(10):
        y = r.rng.uniform(-.202, .19)
        cable(k, (RD, CF, BK, GR)[j%4], [(-.025, y, .182), (-.083, y - .038, .241),
              (-.174, .37*y, .228), (-.223, -y, .176)], .004)
    for s in SIDES:
        for j in range(4):
            k.box(OR, -.264 + .022*j, s*.15, .123, .017, .042, .048)
        k.box(CF, -.176, s*.087, .129, .067, .067, .066)
        k.cyl(SH, (-.178, s*.088, .195), (-.178, s*.088, .206), .023)
        k.box(AL, -.275, s*.103, .099, .082, .035, .051)
        k.box("rb_label", -.251, s*.103, .15, .023, .031, .001)
    lamp(k, np.array([-.141, .231, .23]))
    return r


def funnel_cheek(k, s):
    """Curved honeycomb wing. Map a clipped hex grid between the two curved edges."""
    def point(x, z):
        # Parametric length from the back lip to the fork at the lift.
        bottom = .803 - .19*np.sin(1.63*x) - .022*np.sin(3*x)
        top = .837 + .054*x + .172*x**6
        return np.array([-.361 + x*.435 + z*(.024*x - .015), s*(.299 - .031*x), bottom + (top - bottom)*z])
    for h in (0., 1.):
        line(k, BK, [point(x, h) for x in np.linspace(0, 1, 23)], .0065, .009)
        line(k, BK, [point(h, z) for z in (0., 1.)], .007, .008)
    for j in range(4):
        for l in range(7):
            u, v = (l + .5*(j%2))/6, j/3
            pts = [(u + np.cos(a)/10.4, v + np.sin(a)*2/9) for a in np.arange(6)*np.pi/3 + np.pi/6]
            for a, b in zip(pts[:3], pts[1:4]):
                x, y = np.clip([a, b], 0, 1)
                if np.linalg.norm(x - y) > .008:
                    k.bar(BK, point(*x), point(*y), .005, .0055)


def alex(k):
    # Slab serifs cut out of black vinyl, on the yellow belly cover.
    paths = [[[(0, 0), (.45, 1), (.55, 1), (1, 0)], [(.21, .38), (.79, .38)], [(0, 0), (.37, 0)], [(.65, 0), (1, 0)]],
             [[(.16, 1), (.16, 0), (.9, 0), (.9, .3)], [(0, 1), (.49, 1)]],
             [[(.87, .77), (.87, 1), (.13, 1), (.13, 0), (.9, 0), (.9, .26)], [(.13, .5), (.74, .5)]],
             [[(.06, 1), (.92, 0)], [(.06, 0), (.92, 1)], [(0, 0), (.33, 0)], [(.62, 1), (1, 1)]]]
    for j, letter in enumerate(paths):
        for path in letter:
            line(k, BK, [(-.128 + .069*v, .16 - .084*j - .064*u, .217) for u, v in path], .014, .0015)


def r4476(scoring=False):
    r = Robot("4476", "red", .71)
    k = r.kits[None]
    m = r.joint("lift", (0, 0, 0))
    d = r.joint("shuttle", (0, 0, 0))
    h = r.joint("claw", (.13, 0, .564))
    k.box(CF, .157, 0, .119, .322, .462, .048)
    k.box(YL, -.088, 0, .192, .266, .61, .018)
    k.box(YL, -.233, 0, .178, .17, .31, .016)
    alex(k)
    print_blocks(k, r.rng, np.array([-.176, 0, .214]), -Y, X, .426, .059, BK, BK, 2, 4)
    print_blocks(k, r.rng, np.array([-.255, 0, .196]), -Y, X, .273, .074, BK, GR, 2, 3)
    for s in SIDES:
        k.box(YL, -.251, s*.265, .209, .164, .108, .008)
        print_blocks(k, r.rng, np.array([-.241, s*.265, .22]), X, Y, .154, .089, BK, GR, 2, 1)
        for y in (.204, .302):
            k.cyl(CF, (-.197, s*y, .207), (-.197, s*y, .215), .007)
        k.box(BK, .085, s*.24, .14, .057, .04, .912)
        k.box(CF, .111, s*.24, .165, .018, .046, .867)
        k.box(AL, .078, s*.21, .202, .021, .014, .833)
        k.box("led_violet" if s > 0 else "led_ice", .073, s*.263, .218, .022, .006, .783)
        k.box("led_violet", .116, s*.255, .211, .011, .006, .78)
        for z in (.207, .448, .74, 1.02):
            k.box(CF, .079, s*.24, z, .066, .051, .009)
            k.cyl(SH, (.091, s*.213, z), (.091, s*.269, z), .004)
        for j in range(2):
            y = s*(.247 + .034*j)
            truss(k, YL, (.081, y, .16), (.081, y, .329), (.048, 0, 0), .0095, 5)
            truss(k, YL, (-.064, y, .164), (.061, y, .313), (.038, 0, .005), .009, 4)
        truss(k, YL, (.006, s*.271, 1.009), (.184, s*.271, 1.009), (0, 0, .055), .008, 6, .009)
        k.bar(AL, (-.279, s*.246, .21), (-.351, s*.297, .821), .012, .017)
        k.bar(WH, (-.329, s*.289, .481), (-.344, s*.296, .608), .009, .018)
        truss(k, YL, (-.301, s*.26, .208), (-.262, s*.254, .328), (.038, 0, .016), .008, 3)
        funnel_cheek(k, s)
        pane(k, [(-.36, s*.293, .801), (-.36, 0, .725), (-.103, 0, .522), (-.103, s*.211, .595)])
        pane(k, [(-.36, s*.293, .801), (-.103, s*.211, .595), (-.041, s*.064, .506), (-.25, s*.04, .77)])
        k.bar(CF, (-.101, s*.213, .515), (.075, s*.232, .58), .011, .018)
        pulley(k, (-.129, s*.21, .515), s, .035)
        cable(k, BK, [(.076, s*.269, .964), (.103, s*.276, .752), (.132, s*.276, .56), (.125, s*.28, .31), (.045, s*.269, .193)], .006)
        m.box(CF, .091, s*.191, .186, .05, .033, .84)
        m.box(SH, .114, s*.202, .211, .007, .01, .784)
        m.box(BELT, .076, s*.172, .191, .025, .006, .822)
        pulley(m, (.095, s*.206, .992), s, .026)
        truss(m, YL, (.03, s*.215, 1.01), (.205, s*.215, 1.01), (0, 0, .061), .009, 6)
        d.box(BK, .11, s*.153, .124, .041, .028, .548)
        d.box(AL, .128, s*.14, .187, .012, .009, .435)
        truss(d, YL, (.129, s*.171, .485), (.129, s*.171, .76), (.105, 0, 0), .011, 6, .009)
        pulley(d, (.126, s*.18, .563), s, .048, YL)
        ring(d, YL, (.127, s*.212, .564), X, Z, .043, .035, .005)
        truss(h, YL, (0, s*.078, .02), (.176, s*.078, .064), (0, 0, .054), .009, 6, .006)
        h.bar(CF, (0, s*.063, 0), (.16, s*.063, -.067), .012, .021)
        pulley(h, (.169, s*.084, .065), s, .044)
        pulley(h, (.148, s*.074, -.066), s, .018)
        h.cyl("motor", (.04, s*.093, .024), (.04, s*.163, .024), .029, 12)
    for x, z in ((.077, 1.031), (.139, 1.048)):
        k.bar(BK, (x, -.264, z), (x, .264, z), .027, .019)
    k.bar("led_violet", (.059, -.269, 1.037), (.059, .269, 1.037), .014, .023)
    for y in np.linspace(-.269, .269, 33):
        k.box("led_ice", .052, y, 1.031, .004, .007, .01)
    truss(k, YL, (.079, -.117, 1.074), (.079, .117, 1.074), (0, 0, .057), .007, 4)
    m.bar(BK, (.104, -.212, 1.003), (.104, .212, 1.003), .041, .026)
    truss(m, YL, (.135, -.204, 1.031), (.135, .204, 1.031), (0, 0, .043), .008, 9)
    d.bar(AL, (.109, -.167, .586), (.109, .167, .586), .045, .042)
    rolls(h, BK, .17, .092 if scoring else .065, .161, 2, .036, .045, 3)
    rolls(h, OR, .14, -.071 if scoring else -.064, .122, 3, .015, .021)
    rolls(k, BK, -.128, .515, .416, 1, .035, .412)
    # Continuous, wound black spring.
    u = np.linspace(0, 1, 241)
    cable(k, CF, np.c_[-.128 + .044*np.sin(46*np.pi*u), .406*u - .203, .515 + .044*np.cos(46*np.pi*u)], .008, X)
    k.bar(AL, (-.235, -.176, .37), (-.235, .176, .37), .024, .039)
    for s in SIDES:
        k.bar(BK, (.141, s*.209, .15), (.29, s*.212, .157), .04, .023)
        truss(k, YL, (.099, s*.238, .174), (.223, s*.198, .177), (.01, .064, 0), .009, 4)
        k.cyl("motor", (.031, s*.178, .196), (.031, s*.105, .196), .03, 14)
        k.box(BK, .052, s*.234, .209, .029, .035, .81)
        k.box("led_ice", .036, s*.234, .251, .006, .014, .729)
        k.bar(GR, (-.268, s*.17, .321), (-.236, s*.17, .383), .012)
        k.box(BK, .164, s*.233, .699, .024, .043, .3)
        for z in np.arange(.71, .99, .029):
            k.box(AL, .169, s*.256, z, .011, .003, .011)
        k.bar(CF, (.165, s*.235, .99), (.098, s*.235, 1.01), .015)
        d.bar(BK, (.112, s*.061, .553), (.111, s*.061, .709), .026)
        pulley(d, (.114, s*.05, .703), s, .039)
    d.cyl(YL, (.114, -.055, .7), (.114, .055, .7), .019, 12)
    for s in SIDES:
        k.bar(GR, (-.242, s*.17, .197), (-.272, s*.17, .35), .014)
    lamp(k, np.array([-.195, .229, .21]))
    for s in SIDES:
        # Open yellow crown, double cable return, hose end collars.
        line(m, YL, [(.108, s*.057, 1.003), (.108, s*.057, 1.11), (.108, s*.197, 1.11), (.108, s*.197, 1.004)], .024)
        m.box(SH, .121, s*.106, 1.01, .009, .097, .009)
        d.cyl(BK, (.11, s*.025, .68), (.11, s*.067, .68), .045)
        d.cyl(GR, (.116, s*.054, .586), (.116, s*.123, .586), .038, 14)
        d.box(YL, .092, s*.148, .524, .072, .053, .043)
        pulley(h, (.057, s*.116, .012), s, .038, YL)
        ring(h, YL, (.057, s*.147, .012), X, Z, .035, .026, .006)
        h.bar(BELT, (.045, s*.112, .033), (.166, s*.112, .103), .008)
        h.bar(BELT, (.045, s*.112, -.02), (.166, s*.112, .027), .008)
        h.cyl(SH, (.17, s*.104, .065), (.17, s*.116, .065), .006)
        k.cyl(AL, (-.128, s*.17, .515), (-.128, s*.202, .515), .041)
        k.bar(BK, (-.304, s*.254, .217), (-.289, s*.276, .479), .012)
        k.bar(GR, (-.223, s*.18, .197), (-.118, s*.22, .485), .013)
        for j in range(4):
            k.cyl(SH, (-.21 + j*.058, s*.28, .209), (-.21 + j*.058, s*.28, .216), .004)
        cable(k, BK, [(.139, s*.209, .222), (.188, s*.233, .32), (.233, s*.194, .23), (.256, s*.182, .177)], .006)
        print_blocks(k, r.rng, np.array([.203, s*.139, .169]), X, Y, .143, .072, YL, YL, 1, 2)
        k.box(YL, -.049, s*.235, .216, .096, .109, .003)
        print_blocks(k, r.rng, np.array([-.049, s*.235, .221]), X, Y, .093, .094, BK, GR, 2, 1)
    return r


def r1285(scoring=False):
    r = Robot("1285", "red", .71)
    k = r.kits[None]
    m = r.joint("lift", (0, 0, 0))
    d = r.joint("shuttle", (0, 0, 0))
    h = r.joint("claw", (.102, 0, .464))
    # Drilled face of the stationary bridge, with a toothed relief by each pulley.
    k.box("rb_pale", .039, 0, .966, .044, .327, .061)
    for s in SIDES:
        for j in range(3):
            for row in range(2):
                y = s*(.239 + .026*j)
                drill(k, "rb_pale", (.039, y, .98125 + .0305*row), Y, Z, .026, .0305, .007, .044)
        drill(k, "rb_pale", (.039, s*.19475, .9965), Y, Z, .0625, .061, .024, .044, True)
        k.box("rb_pale", .039, s*.308, .966, .044, .06, .061)
        k.box(AL, .073, s*.286, .131, .063, .038, .874)
        k.box(CF, .105, s*.289, .17, .021, .033, .839)
        k.box(BK, .055, s*.253, .158, .043, .018, .841)
        k.box(BELT, .061, s*.223, .198, .021, .009, .78)
        k.cyl(SH, (.065, s*.256, .989), (.065, s*.343, .989), .008)
        pulley(k, (.067, s*.305, .981), s, .041)
        k.bar(GR, (.304, s*.285, .126), (.106, s*.288, .564), .031, .039)
        k.bar(AL, (-.285, s*.305, .131), (-.315, s*.323, .702), .021, .023)
        truss(k, AL, (.285, s*.295, .14), (.103, s*.295, .29), (.061, 0, 0), .009, 4)
        k.cyl(GR, (.3, s*.271, .139), (.112, s*.247, .741), .007)
        for z in np.arange(.23, .96, .056):
            k.cyl(SH, (.049, s*.295, z), (.049, s*.31, z), .0046)
        # Side graphics, lower trailing cut and studded cap rail.
        y = s*.333
        plate(k, "rb_gloss", [(-.354, .625), (-.354, .851), (.018, .912), (.038, .86),
                            (.033, .428), (-.052, .423), (-.234, .546)], y, .007)
        k.bar(GR, (-.354, y, .856), (.018, y, .917), .018, .014)
        for j in range(17):
            p = np.array([-.346 + j*.022, y, .864 + j*.0036])
            k.cyl(WH, p, p + Z*.004, .0044)
        y += s*.005
        # Thin linework and blocks in place of branding.
        for j in range(2):
            a, b = .083 - .013*j, .095 - .013*j
            line(k, INK, [(-.101 + x, y, .658 + z) for x, z in
                 ((-a, -b + .016), (-a, b - .016), (-a + .012, b), (a - .012, b), (a, b - .016),
                  (a, -b + .016), (a - .012, -b), (-a + .012, -b), (-a, -b + .016))], .0025, .005)
        print_blocks(k, r.rng, np.array([-.101, y, .66]), -s*X, Z, .125, .104, INK, WH, 2, 1)
        print_blocks(k, r.rng, np.array([-.144, y, .82]), -s*X, Z, .303, .064, INK, INK, 1, 2)
        print_blocks(k, r.rng, np.array([-.261, y, .704]), -s*X, Z, .123, .093, INK, WH, 2, 1)
        ring(k, INK, (-.211, y, .591), X, Z, .021, .015, .002)
        for j in range(4):
            k.box(INK, -.095, y, .464 + .012*j, .091 - .015*j, .002, .006)
        for z in (.422, .513, .71, .897):
            k.cyl(SH, (.023, s*.29, z), (.023, s*.344, z), .007)
        pane(k, [(-.339, s*.327, .826), (-.094, s*.328, .829), (-.012, s*.081, .536), (-.163, s*.11, .546)], SM)
        pane(k, [(-.337, s*.327, .803), (-.337, 0, .728), (-.164, 0, .528), (-.164, s*.112, .543)], SM)
        for j in range(3):
            k.cyl(CF, (-.32, s*(.221 + j*.042), .716), (-.235, s*(.202 + j*.047), .26), .002)
        k.box("led_blue25", -.227, s*.297, .19, .013, .012, .086)
        m.box(AL, .079, s*.235, .171, .041, .025, .824)
        m.box(BK, .085, s*.211, .201, .025, .012, .767)
        m.box(SH, .099, s*.238, .173, .008, .023, .793)
        d.box(GR, .09, s*.182, .153, .032, .021, .41)
        d.box(BK, .094, s*.196, .194, .021, .012, .34)
        truss(d, AL, (.099, s*.057, .419), (.099, s*.195, .419), (0, 0, .087), .011, 4)
        plate(h, CF, [(-.038, -.055), (.133, -.112), (.18, -.053), (.13, .067), (-.04, .072)], s*.084)
        truss(h, AL, (.01, s*.089, .04), (.158, s*.089, -.061), (0, 0, .062), .009, 4)
        pulley(h, (.029, s*.095, .019), s, .044)
        pulley(h, (.141, s*.095, -.053), s, .026, BL)
        h.cyl("motor", (0, s*.108, .009), (0, s*.169, .009), .03, 12)
    for s in SIDES:
        pane(k, [(-.344, 0, .716), (-.344, s*.322, .791), (-.34, s*.322, .672), (-.34, 0, .604)], SM)
        truss(k, AL, (.056, s*.306, .165), (.065, s*.306, .43), (.076, 0, 0), .007, 6)
        k.cyl("motor", (.202, s*.123, .171), (.202, s*.217, .171), .041, 14)
        for j in range(6):
            cable(k, (BK, GR, RD)[j%3], [(.212, s*.207, .17), (.236, s*(.176 - .019*j), .233),
                  (.167, s*(.157 - .013*j), .255), (.116, s*.206, .13)], .0037, Z)
        for y in (.217, .267):
            x = -.291
            ring(k, SH, (x, s*y, .208), X, Y, .031, .02, .006)
            truss(k, SH, (x - .048, s*y, .191), (x + .053, s*(y + .065), .208), (.023, 0, .022), .005, 4)
    chain(k, (.116, .247, .19), (.116, .247, .985))
    k.box("rb_label", -.237, 0, .166, .109, .183, .016)
    k.box("rb_strap", -.237, 0, .182, .12, .024, .005)
    for s in SIDES:
        k.box("led_blue25", -.236, s*.244, .196, .008, .011, .011)
    k.box(AL, -.214, 0, .244, .048, .64, .039)
    k.box(GR, .306, 0, .145, .048, .639, .024)
    pane(k, [(-.225, -.328, .895), (-.225, .328, .895), (-.034, .323, .879), (-.034, -.323, .879)])
    pane(k, [(-.224, -.326, .895), (-.224, .326, .895), (-.34, .325, .778), (-.34, -.325, .778)], SM)
    for s in SIDES:
        k.bar(SH, (-.317, s*.33, .842), (-.214, s*.33, .894), .012)
        k.box("rb_pale", -.342, s*.329, .562, .027, .02, .297)
        k.box(SH, -.338, s*.327, .781, .043, .032, .078)
        k.cyl(GR, (-.365, s*.33, .842), (-.358, s*.33, .842), .008)
        for j in range(4):
            k.cyl(SH, (-.015, s*(.23 + j*.024), .923), (-.015, s*(.23 + j*.024), .93), .0035)
        cable(d, BK, [(.073, s*.146, .413), (.092, s*.105, .46), (.102, s*.072, .57),
              (.075, s*.023, .574), (.06, s*.01, .469)], .004)
        for j in range(4):
            cable(k, (BK, GR, RD, CF)[j], [(-.227, s*.09, .196), (-.203, s*.106, .219),
                  (-.088, s*(.14 + .025*j), .199), (-.017, s*.152, .151)], .004)
    pane(k, [(-.327, -.308, .724), (-.327, .308, .724), (-.226, .292, .289), (-.226, -.292, .289)], SM)
    pane(k, [(-.303, -.294, .286), (-.303, .294, .286), (-.077, .269, .275), (-.077, -.269, .275)], PC)
    for x, z in ((-.121, .495), (-.029, .55)):
        k.cyl(SH, (x, -.305, z), (x, .305, z), .009, 12)
        for y in np.arange(-.063, .07, .027):
            k.cyl(BL, (x, y - .008, z), (x, y + .008, z), .029, 14)
            for a in np.arange(7)*np.pi*2/7 + y*22:
                k.bar(BL, (x, y, z), (x + .058*np.cos(a), y, z + .058*np.sin(a)), .012, .013)
    for j in range(4):
        for a in range(4):
            k.box(OR, -.275 + j*.026, -.117 - a*.022, .139, .023, .019, .04)
            k.box(GR, -.275 + j*.026, -.117 - a*.022, .179, .012, .008, .002)
    k.box(CF, -.271, -.277, .143, .049, .048, .088)
    lamp(k, np.array([-.271, -.277, .231]))
    m.box(AL, .076, 0, .973, .039, .541, .029)
    for s in SIDES:
        for y in np.linspace(.18, .254, 4):
            m.cyl(BK, (.053, s*y, .988), (.058, s*y, .988), .0045)
    d.bar(GR, (.096, -.185, .466), (.096, .185, .466), .028, .043)
    for z in ((-.084, .084) if scoring else (-.075, .072)):
        rolls(h, BL, .105, z, .156, 5, .029, .019, 2)
    return r


def deck_script(k, p, s):
    # Unreadable linked pen strokes and the tail of a swash.
    u = -s*X
    v = -s*Y
    t = np.linspace(0, 1, 75)
    x = .164*t + .012*np.sin(12*np.pi*t)
    y = (.017 + .012*np.cos(3*np.pi*t))*np.sin(12*np.pi*t + .6)
    pts = [p + u*(a + .31*b - .079) + v*b for a, b in zip(x, y)]
    line(k, INK, pts, .005, .0008)
    line(k, INK, [p - .071*u - .022*v, p + .015*u - .013*v, p + .096*u - .009*v], .003, .001)


REACH_4678 = .652  # shoulder to wrist shaft


def r4678(scoring=False):
    r = Robot("4678", "blue", .71)
    k = r.kits[None]
    m = r.joint("lift", (0, 0, 0))
    a = r.joint("arm", (.028, 0, .985))
    w = r.joint("wrist", (.028 + REACH_4678, 0, .985))
    # Two black gloss pods with the center rail between them.
    for s in SIDES:
        k.box("rb_gloss", s*.192, 0, .151, .28, .664, .062)
        for y in (-.273, -.161, .215):
            if s < 0 and y < - .26:
                deck_script(k, np.array([-.221, y, .215]), 1)
            else:
                print_blocks(k, r.rng, np.array([s*.206, y, .215]), -X, -Y, .182, .062, INK, WH, 1, 1)
        for y in (-.317, -.02, .318):
            k.cyl(SH, (s*.31, y, .212), (s*.31, y, .216), .004)
        k.box(GR, .023, s*.227, .114, .073, .199, .08)
        for t in SIDES:
            k.cyl(GR, (.028 + t*.154, s*.29, .211), (.028 + t*.026, s*.07, .399), .0105, 12)
            k.cyl(SH, (.028 + t*.154, s*.29, .211), (.028 + t*.135, s*.252, .237), .013, 12)
            k.bar(AL, (.028 + t*.065, s*.093, .442), (.028 + t*.065, s*.093, .59), .016, .022)
        # Two open X faces of the bearing cage.
        for z in (.445, .585):
            k.bar("rb_pale", (-.047, s*.094, z), (.103, s*.094, z), .017, .019)
            k.bar(AL, (.028 + s*.065, -.105, z), (.028 + s*.065, .105, z), .02)
        for t in SIDES:
            k.bar("rb_pale", (-.036, s*.095, .515 + t*.065), (.092, s*.095, .515 - t*.065), .016, .018)
            pulley(k, (.028 + s*.056, t*.096, .403), t, .03, GR)
        k.box(GR, .029, s*.09, .36, .146, .015, .075)
        k.bar(AL, (.028, s*.281, .344), (.028, s*.068, .42), .026)
        k.box(BK, .028, s*.268, .298, .031, .039, .056)
    k.bar(AL, (-.312, -.218, .359), (.348, -.218, .359), .022, .02)
    k.cyl(BK, (-.285, .103, .554), (.352, .103, .554), .008, 12)
    for x in (-.302, .351):
        k.cyl(BK, (x - .014, -.218, .359), (x + .012, -.218, .359), .015)
        k.cyl(OR, (x - .003, .103, .554), (x + .003, .103, .554), .024)
    k.box(GR, .028, 0, .094, .068, .067, .825)
    k.box(AL, .029, -.034, .426, .053, .008, .49)
    k.box(CF, -.021, 0, .273, .015, .067, .64)
    k.box(SH, .065, 0, .411, .008, .056, .503)
    k.box(BK, .019, -.052, .229, .023, .012, .16)
    m.box("rb_pale", .026, 0, .168, .063, .058, .82)
    m.box(AL, .055, 0, .188, .008, .056, .773)
    chain(m, (-.017, -.043, .186), (-.017, -.043, .965), .025)
    cable(m, BK, [(-.02, -.027, .925), (-.04, -.02, .991), (-.014, -.008, 1.05),
                (.056, -.008, 1.065), (.128, -.008, 1.003)], .012)
    for s in SIDES:
        plate(m, GR, [(-.058, .92), (-.059, 1.032), (.079, 1.041), (.175, .956), (.126, .886), (.046, .906)], s*.048, .009)
        truss(m, SH, (-.041, s*.055, .982), (.129, s*.055, .957), (0, 0, .066), .008, 5)
        pulley(m, (.025, s*.058, .985), s, .043)
        pulley(m, (.138, s*.056, .931), s, .031)
        cable(m, RD, [(.022, s*.061, .967), (.085, s*.061, 1.019), (.169, s*.056, .96)], .003)
    m.cyl("motor", (-.046, -.072, .999), (-.046, .087, .999), .031, 14)
    reach = REACH_4678
    a.bar("rb_pale", (-.052, 0, 0), (reach, 0, 0), .052, .056)
    a.bar(SH, (.105, -.021, .029), (reach - .016, -.021, .029), .008, .003)
    a.bar(BELT, (.061, .02, -.028), (reach, .02, -.028), .012, .005)
    for s in SIDES:
        for x in (.09, .169, .51, .555):
            a.cyl(GR, (x, 0, 0), (x, s*.029, 0), .004)
        # Forked jaw and gear drive with a visible open throat.
        a.cyl(SH, (reach, 0, 0), (reach, s*.061, 0), .016)
        pulley(a, (reach, s*.052, .0), s, .039, BL)
        ring(w, SH, (0, s*.083, 0), X, Z, .031, .021, .006, 16, True)
        for t in SIDES:
            truss(w, SH, (-.022, s*.052, t*.018), (.078, s*.052, t*.094), (.05, 0, 0), .009, 4, .007)
            w.bar(AL, (.061, s*.052, t*.097), (.145, s*.052, t*.072), .013, .017)
            pulley(w, (.114, s*.062, t*.084), s, .019, WH)
    for t in SIDES:
        rolls(w, WH, .12, t*(.079 if scoring else .078), .11, 3, .023, .024, 2)
    a.cyl("motor", (reach - .039, -.056, .018), (reach - .039, .062, .018), .03, 14)
    # Narrow sloping chute with striped end cheeks.
    for s in SIDES:
        y = s*.166
        k.bar(SH, (-.306, y, .215), (-.196, y, .444), .018)
        k.bar(GR, (-.185, y, .451), (-.278, y, .891), .015, .018)
        pane(k, [(-.41, y, .979), (-.254, y, .96), (-.114, y, .473), (-.214, y, .437)])
        k.bar("led_violet", (-.197, y + s*.011, .462), (-.271, y + s*.011, .89), .018, .022)
        k.box(RD, -.268, y, .883, .077, .029, .024)
        for j in range(9):
            x = -.227 + j*.012
            plate(k, RD if j%2 == 0 else WH, [(x, .45), (x + .012, .45), (x - .036, .571), (x - .048, .571)], s*.173, .006)
        k.bar(AL, (-.061, s*.101, .432), (-.191, y, .446), .017)
        k.cyl(SH, (-.144, s*.141, .47), (-.144, s*.193, .47), .011)
    pane(k, [(-.412, -.171, .984), (-.412, .171, .984), (-.226, .164, .443), (-.226, -.164, .443)])
    pane(k, [(-.25, -.166, .952), (-.25, .166, .952), (-.12, .16, .475), (-.12, -.16, .475)])
    k.bar(AL, (-.401, -.177, .98), (-.401, .177, .98), .014)
    rolls(k, BK, -.167, .457, .326, 5, .025, .034)
    for s in SIDES:
        k.bar(GR, (-.405, s*.166, .983), (-.242, s*.166, .958), .009)
        k.bar(AL, (-.216, s*.166, .497), (-.401, s*.166, .976), .007)
        k.bar("rb_pale", (-.291, s*.172, .648), (-.342, s*.172, .776), .012)
        k.cyl(BK, (-.061, s*.093, .613), (.074, s*.093, .613), .008)
        k.bar(AL, (-.049, s*.094, .582), (-.049, s*.094, .627), .015)
        pulley(k, (.093, s*.091, .559), s, .026, GR)
        pulley(m, (-.036, s*.046, 1.01), s, .034, BK)
        for j in range(4):
            k.cyl(SH, (.028 + s*.062, -.104, .445 + .045*j), (.028 + s*.062, -.109, .445 + .045*j), .005)
        k.box("rb_pale", .026, s*.088, .589, .104, .025, .021)
        k.bar(CF, (-.081, s*.057, .578), (-.146, s*.156, .43), .018)
    lamp(k, np.array([-.314, -.192, .213]))
    return r


def op_cap(k, x, z, half):
    # Rounded return ends, open middle and lightened flanges.
    for s in SIDES:
        for j in range(11):
            drill(k, AL, (x + s*.049, (j - 5)*2*half/11, z), X, Y, .046, 2*half/11, .009, .015)
        k.box(SH, x + s*.049, 0, z - .021, .011, 2*half, .014)
        ring(k, AL, (x, s*half, z), X, Y, .07, .043, .016)
        for dx in (-.041, .041):
            k.cyl(CF, (x + dx, s*half, z + .008), (x + dx, s*half, z + .013), .006)


def star_row(k, x, z, count):
    k.cyl(AL, (x, -.32, z), (x, .32, z), .011, 12)
    for j, y in enumerate(np.linspace(-.287, .287, count)):
        # Seven swept rubber fingers moulded into the central hub.
        k.cyl(BK, (x, y - .008, z), (x, y + .008, z), .023, 14)
        for a in np.arange(7)*2*np.pi/7 + j*.7:
            d = np.array([np.cos(a), np.sin(a)])
            v = np.array([-d[1], d[0]])
            plate(k, BK, [(x, z) + d*l + v*b for l, b in ((.015, -.007), (.042, -.005), (.055, .004),
                   (.052, .011), (.038, .006), (.015, .008))], y, .012)


def r2056(scoring=False):
    r = Robot("2056", "blue", .71)
    k = r.kits[None]
    m = r.joint("middle", (0, 0, 0))
    c = r.joint("lift", (0, 0, 0))
    a = r.joint("arm", (.052, 0, .61))
    i = r.joint("intake", (-.288, 0, .259))
    op_cap(k, .007, 1.005, .182)
    for s in SIDES:
        y = s*.187
        # Bearing blocks bolt the rounded cap to both webs.
        k.box(GR, .023, y, .953, .081, .039, .047)
        pulley(k, (.029, y, .973), s, .023, AL)
        for x in (-.022, .048):
            k.cyl(SH, (x, y, .988), (x, y, 1.014), .006)
        for z in np.arange(.265, .934, .05):
            k.cyl(GR, (.049, y, z), (.049, y + s*.006, z), .003)
        # Pair of through-cut webs with a perforated rear flange.
        for v in (y, y - s*.032):
            truss(k, "rb_brushed", (.025, v, .133), (.025, v, .982), (.062, 0, 0), .0095, 22, .005)
        for x in (-.009, .058):
            for j in range(16):
                drill(k, "rb_brushed", (x, s*.171, .17 + .051*j), Y, Z, .035, .051, .011, .005)
        k.box(SH, .056, y, .15, .009, .011, .812)
        k.box(CF, -.025, y, .173, .018, .022, .779)
        k.box("led_violet", -.041, y, .676, .012, .024, .265)
        for z in np.arange(.69, .946, .015):
            k.box("led_ice", -.049, y, z, .005, .018, .005)
        k.box("led_violet", -.026, y + s*.012, .684, .011, .004, .252)
        k.box(BK, .032, s*.139, .155, .027, .013, .821)
        m.box(CF, .03, s*.121, .184, .042, .025, .782)
        m.box(SH, .05, s*.128, .204, .007, .014, .74)
        m.box(BELT, -.002, s*.119, .17, .014, .02, .788)
        truss(m, AL, (.019, s*.134, .206), (.019, s*.134, .971), (.043, 0, 0), .006, 23, .004)
        pulley(m, (.022, s*.128, .941), s, .022)
        c.box(BK, .033, s*.095, .182, .049, .019, .501)
        truss(c, AL, (.031, s*.105, .198), (.031, s*.105, .654), (.054, 0, 0), .008, 11)
        pulley(c, (.051, s*.111, .61), s, .044)
        # Two swept aluminum stays and a circular, spoked shoulder gusset.
        k.bar(AL, (.288, s*.272, .184), (.057, y, .587), .024, .024)
        k.bar("led_hotred", (.295, s*.284, .199), (.064, y + s*.011, .586), .007, .008)
        truss(k, "rb_brushed", (.023, y, .179), (.037, y, .492), (.116, 0, 0), .012, 7, .008)
        center = np.array([.043, s*.205, .505])
        ring(k, AL, center, X, Z, .108, .093, .009, 24)
        ring(k, SH, center, X, Z, .033, .017, .013)
        for j in range(10):
            u = X*np.cos(j*np.pi/5) + Z*np.sin(j*np.pi/5)
            v = X*np.cos(j*np.pi/5 + .24) + Z*np.sin(j*np.pi/5 + .24)
            k.bar(AL, center + .028*u, center + .101*v, .009, .012)
            k.cyl(GR, center + .1*u, center + .1*u + s*Y*.007, .004)
        k.box("motor", -.03, s*.221, .234, .069, .062, .142)
        # Low printing boards wrap the two front corners.
        # Board leans inboard over the controllers. Keep all the ink on that plane.
        across, up = -s*X, .797*Z - .604*s*Y
        origin = np.array([.0, .342*s, .164])
        normal = np.cross(across, up)
        panel = [origin + x*X + z*up for x, z in ((-.043, 0), (.34, 0), (.33, .102), (.263, .165), (-.029, .165))]
        k.extrude("rb_panel", panel, normal*.004)
        print_blocks(k, r.rng, origin + X*.144 + .08*up + .005*normal, across, up, .325, .14, BK, RD, 2, 3)
        k.extrude(WH, [(.339, s*u, z) for u, z in ((.095, .162), (.334, .162), (.334, .241),
                    (.26, .321), (.184, .321), (.095, .241))], X*.006)
        print_blocks(k, r.rng, np.array([.347, s*.213, .223]), Y, Z, .167, .083, BK, OR, 1, 2)
        ring(k, CF, (.347, s*.218, .276), Y, Z, .023, .011, .002, 12)
        cable(k, BK, [(.003, y, .905), (-.061, y, .96), (-.081, y, .926),
                    (-.082, s*.183, .618), (-.123, s*.149, .357), (-.115, s*.23, .178)], .007)
        truss(a, AL, (0, s*.072, 0), (.421, s*.072, .013), (0, 0, .071), .01, 11, .008)
        truss(a, SH, (.383, s*.078, .014), (.501, s*.078, -.011), (0, 0, .107), .009, 4, .006)
        for x in (.035, .174, .321, .458):
            pulley(a, (x, s*.08, 0), s, .022)
        a.bar(BELT, (.014, s*.105, -.023), (.461, s*.105, -.023), .012, .004)
        a.bar(BELT, (.014, s*.105, .023), (.461, s*.105, .023), .012, .004)
        # Fold-out intake, opposite the scoring side. The axle drops below the hinge.
        k.box(GR, -.286, s*.307, .122, .044, .025, .138)
        pulley(k, (-.287, s*.309, .259), s, .041)
        truss(i, AL, (0, s*.313, 0), (-.414, s*.313, -.136), (.011, 0, .081), .01, 10, .006)
        truss(i, AL, (0, s*.317, 0), (-.185, s*.317, .017), (.026, 0, .102), .008, 5, .006)
        pane(i, [(-.033, s*.297, .091), (-.19, s*.297, .056), (-.428, s*.297, -.104),
                (-.396, s*.297, -.157), (-.042, s*.297, -.028)])
        for x, z in ((0, 0), (-.122, -.024), (-.254, -.071), (-.408, -.133)):
            pulley(i, (x, s*.318, z), s, .025)
        i.bar(BELT, (-.026, s*.339, -.036), (-.408, s*.339, -.157), .009, .004)
    m.bar(AL, (.023, -.136, .951), (.023, .136, .951), .042, .018)
    c.bar(GR, (.027, -.114, .61), (.027, .114, .61), .049, .052)
    c.cyl("motor", (.036, -.091, .548), (.036, .09, .548), .035, 14)
    k.box(CF, .014, 0, .905, .059, .062, .10)
    k.cyl(GR, (-.015, 0, .935), (-.025, 0, .935), .017, 12)
    k.cyl(BK, (-.022, 0, .935), (-.027, 0, .935), .011, 12)
    for s in SIDES:
        k.bar(AL, (.262, s*.269, .149), (.262, s*.337, .211), .017)
        k.bar(AL, (.032, s*.271, .121), (.032, s*.337, .237), .016)
        k.bar(GR, (.271, s*.27, .123), (.336, s*.248, .213), .016)
        k.bar(AL, (-.28, s*.309, .224), (-.077, s*.224, .302), .017)
        pulley(k, (-.136, s*.266, .276), s, .037, GR)
        k.cyl("motor", (-.155, s*.216, .228), (-.155, s*.135, .228), .034, 14)
        for j in range(3):
            cable(k, (RD, BK, GR)[j], [(-.151, s*.145, .219), (-.121, s*(.154 + .012*j), .27),
                  (-.065, s*.202, .274), (-.015, s*.235, .238)], .003, Z)
        cable(c, BK, [(.049, s*.119, .628), (-.012, s*.118, .64), (-.096, s*.11, .539),
              (-.135, s*.113, .351), (-.099, s*.122, .266), (.014, s*.11, .245)], .007)
    k.box(CF, .035, .211, .631, .061, .051, .056)
    lamp(k, np.array([.035, .215, .687]))
    k.box(CF, -.059, 0, .114, .34, .574, .052)
    truss(k, "rb_brushed", (.051, -.185, .218), (.051, .185, .218), (0, 0, .079), .01, 9)
    if scoring == "passive":
        import scoring25 as score
        score.fork(r.joint("outlet", (.522, 0, .61)), BK, SH, GR)
    elif scoring:
        # The tube turns across the arm as the shoulder swings down.
        head = r.joint("outlet", (.522, 0, .61))
        rolls(head, BK, .012, .091, .156, 2, .035, .042, 4)
        rolls(head, BK, .012, -.083, .156, 3, .028, .027)
        for side in SIDES:
            head.bar(SH, (.012, side*.096, .091), (.012, side*.096, -.083), .024, .01)
    else:
        rolls(a, BK, .468, .066, .156, 2, .035, .042, 4)
        rolls(a, BK, .477, -.066, .156, 3, .028, .027)
    a.cyl("motor", (.08, -.066, 0), (.08, .066, 0), .035, 14)
    rolls(i, "rb_cobalt", -.408, -.133, .603, 20, .032, .021, 3)
    for y in np.linspace(-.276, .276, 10):
        i.cyl(BK, (-.408, y - .006, -.133), (-.408, y + .006, -.133), .037, 12)
    star_row(i, -.30, -.045, 17)
    star_row(i, -.146, .006, 15)
    for y in np.linspace(-.255, .255, 9):
        i.bar(GR, (-.037, y, .065), (-.401, y, -.046), .009, .012)
    for x, z in ((-.042, .049), (-.181, .01), (-.384, -.063)):
        i.cyl(SH, (x, -.313, z), (x, .313, z), .007)
    # The intake guard is a comb with a solid lip. Thin strips leave
    # the star wheels exposed and avoid an opaque reflection over the mouth.
    for y in np.linspace(-.255, .255, 9):
        pane(i, [(-.059, y - .012, .07), (-.059, y + .012, .07), (-.372, y + .012, -.026),
                (-.372, y - .012, -.026)], "rb_guard", None)
    pane(i, [(-.304, -.294, -.009), (-.304, .294, -.009), (-.392, .294, -.036),
            (-.392, -.294, -.036)], "rb_guard", None)
    rolls(i, "rb_cobalt", -.353, -.074, .617, 10, .019, .055)
    for s in SIDES:
        truss(i, SH, (-.051, s*.311, .004), (-.339, s*.311, -.035), (.022, 0, .086), .007, 7)
        k.bar(AL, (-.005, s*.191, .154), (-.211, s*.266, .247), .017)
        k.bar(GR, (-.108, s*.156, .187), (-.275, s*.312, .193), .017)
        i.cyl(GR, (-.066, s*.285, .025), (-.066, s*.347, .025), .031, 14)
    # The intake uses a dogleg link. Mount it so that the zero-angle
    # reference runs along the link rather than along its sloping cover.
    theta = np.radians(25.)
    cs, sn = np.cos(theta), np.sin(theta)
    for mat, v in i.v.items():
        i.v[mat] = np.round(np.asarray(v) @ [[cs, 0, -sn], [0, 1, 0], [sn, 0, cs]], 5).tolist()
    return r


def hex_print(k, p, u, v, cols, rows, r):
    # Sparse screen print on the inside face of the clear guards.
    for j in range(rows):
        for i in range(cols - (j%2)):
            q = p + u*((i + .5*(j%2) - (cols - 1)/2)*r*1.732) + v*(j*r*1.5)
            line(k, "rb_frost", [q + u*r*np.sin(t) + v*r*np.cos(t) for t in np.arange(7)*np.pi/3], .0016)


def r7902(scoring=False):
    r = Robot("7902", "blue", .71)
    k = r.kits[None]
    m = r.joint("lift", (0, 0, 0))
    d = r.joint("shuttle", (0, 0, 0))
    h = r.joint("claw", (.226, 0, .675))
    f = r.joint("funnel", (-.112, 0, .885))
    # Broad double lift. The two carriage guides run inside the outer box tubes.
    for s in SIDES:
        y = s*.30
        k.box("rb_satin", .245, y, .128, .059, .036, .874)
        k.box(GR, .211, y, .164, .009, .046, .813)
        k.box(BELT, .282, y, .148, .013, .022, .842)
        k.box(CF, .241, s*.265, .173, .023, .017, .771)
        k.box(CF, .274, s*.317, .139, .057, .034, .116)
        k.box(CY, .279, s*.335, .179, .046, .006, .046)
        k.box(GR, .266, s*.279, .129, .072, .06, .032)
        m.box("rb_satin", .183, s*.27, .169, .033, .032, .804)
        m.box(SH, .193, s*.228, .186, .024, .019, .766)
        m.box(BK, .153, s*.247, .172, .017, .024, .787)
        m.cyl(CY, (.188, s*.207, .947), (.188, s*.279, .947), .022, 14)
        d.box(GR, .188, s*.205, .178, .039, .021, .631)
        d.box(CF, .197, s*.219, .234, .021, .011, .532)
        for j in range(24):
            z = .256 + .03*j
            k.cyl(GR, (.261, s*.319, z), (.261, s*.325, z), .005)
            k.cyl(SH, (.261, s*.325, z), (.261, s*.328, z), .003)
        for z in (.159, .489, .811, .975):
            pulley(k, (.232, s*.315, z), s, .023, GR)
        k.bar(AL, (-.121, y, .848), (.218, y, .848), .029, .021)
        k.bar(SH, (-.006, y, .606), (.212, y, .606), .029, .024)
        truss(k, AL, (-.088, y, .845), (.195, y, .845), (0, 0, .057), .01, 7)
        k.bar(GR, (-.122, y, .847), (.067, y, .608), .016)
        for j in range(7):
            drill(k, AL, (.221 - .044*j, s*.316, .552), X, Z, .044, .045, .011, .017)
        k.bar(AL, (.186, s*.286, .555), (.186, s*.316, .555), .02)
        k.bar(CF, (-.306, y, .191), (-.306, y, .833), .023)
        k.bar(AL, (-.306, y, .829), (-.12, y, .85), .021)
        for j in range(14):
            k.box(OR if j%3 else RD, -.306, y, .257 + .04*j, .025, .025, .009)
        cable(k, BK, [(.206, s*.325, .965), (.175, s*.333, .987), (.146, s*.331, .966),
                   (.132, s*.337, .851), (.123, s*.342, .466), (.129, s*.335, .213),
                   (.157, s*.334, .162), (.206, s*.318, .186), (.202, s*.312, .303)], .009)
        cable(k, BK, [(.184, s*.326, .856), (.16, s*.331, .796), (.152, s*.333, .36),
                     (.177, s*.32, .259), (.224, s*.309, .228)], .006)
        plate(k, "rb_panel", [(-.346, .163), (.017, .163), (.206, .218), (.206, .319), (-.346, .377)], s*.347, .006)
        print_blocks(k, r.rng, np.array([-.069, s*.352, .271]), -s*X, Z, .48, .125, BK, CF, 1, 2)
        print_blocks(k, r.rng, np.array([-.122, s*.352, .203]), -s*X, Z, .332, .062, RD, GR, 1, 2)
        k.bar(AL, (-.273, y, .187), (-.273, s*.346, .209), .017)
        k.bar(AL, (.163, y, .251), (.163, s*.346, .26), .018)
        # Funnel wings, hinges and thin black edging.
        pulley(k, (-.111, s*.282, .883), s, .031, BL)
        k.bar(AL, (-.111, y, .839), (-.111, y, .895), .022)
        pane(f, [(0, y, 0), (-.205, y, .082), (-.163, y, .441), (-.033, y, .431)])
        f.bar(BK, (0, y, 0), (-.032, y, .444), .014, .017)
        f.bar(BK, (-.203, y, .085), (-.166, y, .449), .009, .013)
        f.bar(SH, (-.032, y, .105), (-.15, y, .417), .009)
        pane(f, [(-.026, s*.06, .048), (-.027, y, .421), (-.176, y, .42), (-.2, s*.06, .065)])
        # The moving cheeks carry compound pulleys and a pair of drive belts.
        plate(h, "rb_label", [(-.093, -.116), (.062, -.115), (.12, -.078), (.133, .083), (.054, .119), (-.081, .086)], s*.095, .008)
        truss(h, SH, (-.054, s*.103, -.059), (.096, s*.103, .069), (0, 0, .083), .009, 5)
        h.box(OR, .047, s*.104, -.026, .053, .009, .042)
        for z in (-.076, .077):
            pulley(h, (.101, s*.112, z), s, .032, CY)
            pulley(h, (-.044, s*.113, z*.44), s, .022, GR)
            for t in SIDES:
                h.bar(BK, (.102, s*.121, z + t*.031), (-.044, s*.121, z*.44 + t*.022), .011, .006)
        h.cyl("motor", (-.022, s*.122, -.011), (-.022, s*.183, -.011), .033, 14)
        cable(h, BL, [(.018, s*.129, .042), (-.059, s*.158, .085), (-.091, s*.167, .023), (-.038, s*.184, -.015)], .004)
    for s in SIDES:
        for z in np.arange(.115, .44, .044):
            f.cyl(WH, (-.19 + .1*z, s*.29, z), (-.19 + .1*z, s*.295, z), .0045)
    pane(f, [(-.185, -.289, .07), (-.185, .289, .07), (-.163, .295, .445), (-.163, -.295, .445)])
    hex_print(f, np.array([-.183, 0, .123]), Y, Z, 7, 5, .045)
    f.bar(CF, (-.163, -.299, .445), (-.163, .299, .445), .013)
    f.bar(AL, (0, -.297, .009), (0, .297, .009), .029, .027)
    pane(k, [(-.258, -.274, .796), (-.258, .274, .796), (.082, .198, .46), (.082, -.198, .46)], "rb_guard")
    pane(k, [(.268, -.222, .184), (.268, .222, .184), (.268, .222, .503), (.268, -.222, .503)], "rb_guard", GR)
    hex_print(k, np.array([.271, 0, .243]), Y, Z, 4, 3, .062)
    for j in range(15):
        drill(k, WH, (.245, (j - 7)*.04, .992), Y, Z, .04, .034, .006, .045)
    k.box(OR, .272, 0, .978, .012, .037, .027)
    k.box(BELT, .266, 0, .716, .009, .018, .27)
    m.box(AL, .186, 0, .941, .042, .536, .025)
    for z in (.512, .803):
        d.box(AL, .192, 0, z - .016, .057, .466, .032)
        d.cyl(SH, (.227, -.244, z), (.227, .244, z), .021, 16)
        for y in (-.206, -.091, 0, .091, .206):
            d.cyl(CY if abs(y) > .16 else GR, (.227, y - .016, z), (.227, y + .016, z), .022, 14)
        d.box(BL, .22, 0, z - .019, .052, .071, .039)
    d.box(GR, .164, 0, .526, .048, .146, .27)
    h.box(RD, .008, 0, -.088, .081, .17, .186)
    h.box(GR, -.051, 0, -.096, .053, .183, .192)
    for z in (-.076, .077):
        rolls(h, BK, .102, np.sign(z)*.094 if scoring else z, .19, 2, .038, .079, 2)
    k.cyl(AL, (.301, -.264, .188), (.301, .264, .188), .027, 16)
    for y in np.linspace(-.217, .217, 7):
        k.cyl(CY if abs(y) > .2 else SH if abs(y) < .1 else GR, (.301, y - .028, .188), (.301, y + .028, .188), .029, 16)
    for s in SIDES:
        k.bar(AL, (.258, s*.194, .17), (.258, s*.208, .506), .014)
        k.bar(BL, (.258, s*.167, .153), (-.233, s*.166, .164), .023)
        truss(k, AL, (.211, s*.229, .167), (.207, s*.229, .494), (.06, 0, 0), .006, 5)
        k.bar(AL, (-.169, s*.237, .225), (-.177, s*.237, .792), .013)
        k.cyl(GR, (.217, s*.211, .22), (.217, s*.211, .466), .007)
        k.box(CF, .054, s*.212, .175, .048, .02, .289)
        for j in range(6):
            cable(k, (RD, BK, GR, BL)[j%4], [(.165, s*.228, .157), (.066, s*.17, .301),
                (.052, s*(.15 + .014*j), .412), (-.031, s*(.181 + .01*j), .431), (-.223, s*.183, .233)], .0036)
        k.bar(BK, (.274, s*.324, .19), (.27, s*.33, .885), .011)
        for j in range(3):
            cable(h, CF, [(.094, s*.14, .073 - j*.018), (.095, s*.143, .108), (.041, s*.161, .111),
                       (-.091, s*.147, .058), (-.055, s*.162, -.028)], .0036)
        k.box(BK, .244, s*.301, .944, .056, .023, .017)
        k.box(CY, .254, s*.297, .976, .044, .043, .031)
        k.box(GR, .236, s*.293, .996, .039, .046, .014)
        k.cyl(SH, (.274, s*.26, .98), (.274, s*.33, .98), .007)
        k.bar(AL, (.166, s*.297, .976), (.266, s*.297, .976), .034)
        k.bar(CF, (-.306, s*.288, .828), (-.111, s*.296, .88), .013)
        k.bar(AL, (-.203, s*.2, .208), (-.195, s*.242, .548), .018)
    # Perforated uprights with turned lower flanges. One of the return
    # belts runs on the inboard side, the other outboard of the bearings.
    for s in SIDES:
        k.box("rb_satin", .274, s*.305, .226, .009, .024, .743)
        k.box("rb_satin", .245, s*.32, .186, .047, .006, .786)
        # Reflective front lip, stranded cable and two drilled roller supports.
        k.box("rb_satin", .29, s*.288, .24, .007, .019, .703)
        for j in range(15):
            k.cyl(GR, (.293, s*.289, .31 + j*.041), (.297, s*.289, .31 + j*.041), .004)
        k.bar("rb_satin", (.268, s*.224, .213), (.268, s*.224, .503), .013)
        truss(k, "rb_satin", (.258, s*.22, .21), (.258, s*.128, .48), (0, .052, 0), .0065, 6)
        cable(k, BK, [(.238, s*.219, .483), (.241, s*.134, .411), (.196, s*.062, .254),
                      (.165, s*.129, .171)], .005)
        cable(k, BL, [(.239, s*.177, .208), (.226, s*.212, .291), (.211, s*.149, .401),
                      (.132, s*.18, .319), (.088, s*.135, .152)], .004)
        d.bar("rb_satin", (.253, s*.23, .504), (.253, 0, .504), .016, .019)
        for u in (.095, .143, .198):
            d.cyl(GR, (.261, s*u, .504), (.265, s*u, .504), .0045)
        k.bar("rb_satin", (-.258, s*.272, .798), (-.058, s*.199, .58), .014)
        k.bar("rb_satin", (-.176, s*.239, .204), (-.167, s*.262, .724), .018)
        for z in np.arange(.265, .943, .031):
            k.cyl(GR, (.252, s*.322, z), (.252, s*.325, z), .0045)
        pulley(k, (.25, s*.322, .24), s, .025)
        pulley(k, (.25, s*.322, .957), s, .02)
        k.box(CY, .271, s*.342, .183, .051, .008, .042)
        k.bar("rb_pale", (.24, s*.218, .198), (.245, s*.23, .51), .011)
        truss(k, "rb_brushed", (-.247, s*.297, .362), (-.073, s*.297, .633), (.059, 0, 0), .008, 6)
        truss(k, AL, (-.216, s*.295, .624), (.091, s*.295, .624), (0, 0, .051), .008, 7)
        k.bar(AL, (-.216, s*.295, .624), (-.273, s*.285, .814), .013)
        k.box("rb_brushed", -.157, s*.292, .42, .022, .015, .374)
        pane(k, [(-.274, s*.28, .803), (-.083, s*.28, .837), (-.075, s*.279, .352),
             (-.281, s*.283, .362)], "rb_guard")
        k.bar(CY, (-.283, s*.29, .771), (-.182, s*.29, .784), .012)
        k.box(OR, -.252, s*.22, .318, .028, .026, .063)
        for z in (.19, .515, .805):
            k.cyl("rb_pale", (.298 if z == .19 else .225, s*.176, z),
                  (.298 if z == .19 else .225, s*.197, z), .03 if z == .19 else .023)
        for z in (-.076, .077):
            ring(h, CY, (.1, s*.134, z), X, Z, .035, .025, .005)
            ring(h, WH, (.1, s*.138, z), X, Z, .019, .012, .003)
        h.box(OR, .054, s*.112, -.018, .047, .009, .043)
        cable(h, BL, [(.087, s*.12, -.094), (.032, s*.163, -.047),
                    (-.029, s*.177, .053), (-.047, s*.164, .023)], .005)
        k.box(BL, .015, s*.185, .163, .078, .041, .063)
        k.box(GR, .173, s*.134, .127, .079, .076, .084)
        k.cyl(BK, (.173, s*.134, .204), (.173, s*.134, .253), .034, 14)
        k.cyl(SH, (.173, s*.134, .253), (.173, s*.134, .256), .03, 14)
    k.bar(AL, (-.245, -.276, .351), (-.245, .276, .351), .011)
    k.bar(AL, (-.274, -.286, .806), (-.274, .286, .806), .014)
    k.box(BL, .017, 0, .142, .075, .477, .032)
    k.box(GR, -.214, 0, .13, .057, .39, .059)
    for s in SIDES:
        k.cyl("motor", (-.233, s*.17, .144), (-.233, s*.17, .283), .042, 14)
        k.box(RD, -.235, s*.179, .235, .101, .101, .024)
        cable(k, RD, [(-.229, s*.18, .273), (-.116, s*.204, .367), (-.109, s*.162, .378), (.036, s*.192, .156)], .007)
    k.box(GR, -.233, -.239, .146, .031, .033, .237)
    lamp(k, np.array([-.233, -.239, .383]))
    return r


BUILDERS = {"3683": r3683, "1285": r1285, "4476": r4476, "2056": r2056, "4678": r4678, "7902": r7902}
# Each joint follows (fraction of lift travel, angle input). All locations are relative to the drive base.
MOTION = {
    "3683": dict(stage=(.5, None), lift=(1, None), arm=(0, "arm"), intake=(0, "intake")),
    "4476": dict(lift=(.5, None), shuttle=(1, None), claw=(1, "arm")),
    "1285": dict(lift=(.5, None), shuttle=(1, None), claw=(1, "arm")),
    "2056": dict(middle=(.5, None), lift=(1, None), arm=(1, "arm"), intake=(0, "intake")),
    "4678": dict(lift=(1, None), arm=(1, "arm"), wrist=(1, "arm")),
    "7902": dict(lift=(.5, None), shuttle=(1, None), claw=(1, "arm"), funnel=(0, "intake")),
}
TOP_LIFT = {"3683": 1.4, "4476": 1.45, "1285": 1.3, "2056": .95, "4678": .62, "7902": 1.25}       # metres, as far as the video shows
# Held piece location and coral axis, both in the named joint frame.
HOLD = {
    "3683": ("lift", (.271, 0, .354), (.94, 0, -.34)),
    "4476": ("claw", (.191, 0, .005), (.998, 0, .063)),
    "1285": ("claw", (.16, 0, .0), (.9, 0, -.43)),
    "2056": ("arm", (.508, 0, .0), (1, 0, 0)),
    "4678": ("wrist", (.164, 0, 0), (1, 0, 0)),
    "7902": ("claw", (.10, 0, .0), (.94, 0, -.34)),
}


def build(team, scoring=False):
    return BUILDERS[team](scoring).finish()


def pose(team, lift=0., arm=0., intake=0., joints=None):
    """Return (x, y, z, yaw, ry, rx) per joint, relative to the drive base.

    Supply lift in metres and arm/intake in degrees, positive up for a
    forward arm or rear intake. Returned Euler rotations are in radians.
    """
    joints = joints or {j["name"]: j["loc"] for j in build(team)["joints"]}
    # Mechanical stops. The back of the 3683 cradle meets the tower, and
    # 2056's intake shoes touch down at -35 degrees.
    if team == "3683":
        intake = np.clip(intake, -90., 16.)
    if team == "2056":
        intake = np.clip(intake, -35., 86.)
    turn = dict(arm=arm, intake=intake)
    out = {}
    for j, (share, by) in MOTION[team].items():
        x, y, z = joints[j]
        a = -np.radians(turn[by]) if by else 0.
        if by == "intake":
            a = -a                                       # it hangs off the back: up is the other way round
        if j == "wrist":
            # Keep the wrist a sibling of the arm. The broadcast shows
            # the tube pitching down as the arm rises to the top branch.
            x += REACH_4678 * (np.cos(a) - 1)
            z -= REACH_4678 * np.sin(a)
            a += np.radians(25. + 1.78 * np.clip(arm, -14., 57.))
        out[j] = (x, y, z + share * lift, 0., a, 0.)
    return out


def posed(robot, joints):
    """Transform moving meshes and lettering into the robot coordinate frame."""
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
    from y2025.robots25_preview import sheet
    import field_model as FM

    mats = {**FM.MATERIALS, **RK.MATERIALS, **MATERIALS}
    show = {"3683": (.47, 20, -6), "4476": (.7, 10, 0), "1285": (.4, 0, 0), "2056": (.12, 39, -33), "4678": (.12, 28, 0), "7902": (.3, 0, 0)}
    rows = []
    for t in BUILDERS:
        r = build(t)
        joints = pose(t, *show[t], joints={j["name"]: j["loc"] for j in r["joints"]})
        row = sheet(posed(r, joints), mats)
        cv2.putText(row, t, (15, 34), cv2.FONT_HERSHEY_DUPLEX, .77, (232, 232, 232), 1, cv2.LINE_AA)
        rows.append(row)
        print(t, len(r["parts"]), "parts", sum(len(p["faces"]) for p in r["parts"] if p["kind"] == "mesh"), "faces")
    cv2.imwrite(a.out, np.vstack([np.hstack(rows[i:i + 2]) for i in range(0, 6, 2)]))


if __name__ == "__main__":
    main()
