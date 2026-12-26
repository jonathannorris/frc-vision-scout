"""Ontario provincial final 1, 2024. Robot origin is at carpet level.
+x is the shooting end, +y to the left. All joint frames are relative to the base.
Team keys are strings. Each MOTION entry gives a share of vertical travel
and an optional angular input. LIMITS are estimates from the video, in metres
and degrees. Zero angle is the normal low shooting pose. The floor rollers
are fixed in the base, 180 degrees from the muzzle. The two vectors in HOLD
and EXIT are a local point and a unit axis or outgoing direction. Transform
the point with the named joint, and rotate the vector without translation.

Run with --out out/sheet.jpg for a four-view contact sheet.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from y2024.robots24_parts import (
    AL, GR, BK, CF, WH, INK, PC, SM, RD, OR, BL, GN, YL, CY, SH, X, Y, Z, SIDES,
    PINK, SUN, TIRE, ICE, JET, BRUSH, SATIN, MATERIALS, Robot, plate, pane, line, cable, lamp,
    truss, drill, ring, pulley, rolls, print_blocks, unit, motor, shaft, drive, fasteners,
    slotted, strip, marking, stencil, channel, note_parts,
)

BUILDERS, MOTION, LIMITS, HOLD, EXIT, INTAKE_SIDE = {}, {}, {}, {}, {}, {}


def machine(team, motion, hold, release, intake_side=180, lift=0., arm=(0., 0.), intake=(0., 0.)):
    """Register a builder with its motion and note geometry."""
    def register(fn):
        BUILDERS[team] = fn
        MOTION[team] = motion
        LIMITS[team] = dict(lift=(0., lift), arm=arm, intake=intake)
        HOLD[team], EXIT[team], INTAKE_SIDE[team] = hold, release, intake_side
        return fn
    return register


def pitch(deg):
    a = np.radians(deg)
    return (float(np.cos(a)), 0., float(np.sin(a)))


# 2056 shoots out of the open, pocketed end, opposite the white billboard.
@machine('2056', dict(arm=(0, 'arm')), ('arm', (.042, 0, .019), pitch(106)),
         ('arm', (.26, 0, .082), pitch(16)), arm=(-5., 29.))
def r2056():
    r = Robot('2056', .688)
    k = r.base
    a = r.joint('arm', (.045, 0, .39))
    slope = unit([.31, 0, .351])
    n = np.cross(slope, Y)
    p = np.array([-.328, 0, .20])
    k.bar('rb_panel', p+slope*.092, p+slope*.445, .54, .012)
    k.bar(AL, p-.028*slope, p+.085*slope, .581, .01)
    for s in SIDES:
        y = s*.26
        plate(k, WH, [(-.30, .209), (.085, .228), (.097, .406), (.016, .548), (-.038, .54)], y, .009)
        k.bar(WH, (-.30, y, .19), (-.017, y, .56), .029, .019)
        k.bar(AL, (.059, y, .147), (.045, y, .411), .031, .04)
        k.bar(AL, (-.26, y, .14), (-.236, y, .244), .02)
        pulley(k, (.045, y, .39), s, .072)
        slotted(k, SATIN, (.008, y, .45), (.046, y, .613), X, .089, .009, 3)
        ring(k, SH, (.046, y, .613), X, Z, .047, .031, .011)
        k.box(CF, .257, s*.251, .203, .128, .115, .011)
    # Polished glazing retainers, distinct inset panels and three patches of print.
    k.bar(GR, p+.087*slope+ .009*n-.287*Y, p+.087*slope+.009*n+.287*Y, .009, .008)
    k.bar(INK, p+.109*slope+.008*n, p+.43*slope+.008*n, .499, .003)
    for u, v, w, h, m in ((.12, .374, .192, .031, BK), (-.12, .284, .188, .018, GR),
                      (.087, .145, .234, .026, 'rb_strap')):
        c = p+v*slope+u*Y+.011*n
        marking(k, r.rng, c, -Y, slope, w, h, m, 9)
        marking(k, r.rng, c-.024*slope, -Y, slope, w*.88, .006, GR, 18)
    for j in range(3):
        k.bar(OR, p+(.321+j*.011)*slope-.092*Y+.012*n,
              p+(.331+j*.006)*slope-(.181-.016*j)*Y+.012*n, .004)
    fasteners(k, [p+x*slope+y*Y+.006*n for y in (-.26, -.22, -.14, 0, .14, .22, .26)
                 for x in (.003, .058)], n, .0056, BK)
    for s in SIDES:
        y = s*.274
        # Riveted lower rails, belt from the drive motor to the arm pivot.
        k.bar(GR, (-.26, y, .171), (.26, y, .171), .022, .01)
        slotted(k, AL, (-.233, y, .186), (.228, y, .186), Z, .043, .009, 9)
        k.bar(BK, (-.226, y-.012*s, .194), (.184, y-.012*s, .194), .011)
        k.bar(AL, (.046, y, .203), (.143, y, .313), .014)
        for j in range(3):
            cable(k, (BK, RD, CF)[j], [(.05, y, .217), (.134, y, .236+j*.009), (.193, y, .207),
                  (.21, s*(.128+.016*j), .162), (.216, s*.092, .131)], .004)
        k.bar(GR, (.144, s*.12, .156), (.228, s*.198, .193), .015)
        k.box(BK, .233, s*.122, .121, .073, .123, .048)
        print_blocks(k, r.rng, np.array([.232, s*.117, .17]), X, Y, .067, .099, INK, GR, 2, 1)
        k.bar(BK, (.203, s*.292, .215), (.305, s*.292, .215), .014, .006)
        fasteners(k, [(x, s*.219, .214) for x in (.215, .299)], Z, .004)
        drive(k, (.102, .188), (.045, .39), s*.242, .026, .066)
        motor(k, (.105, s*.223, .20), -s*Y)
        k.bar(BK, p+.085*slope+y*Y, p+.47*slope+y*Y, .019, .02)
        strip(k, p+.099*slope+y*Y+.01*n, p+.464*slope+y*Y+.01*n, n, ICE, .014)
        strip(k, p+.103*slope+(y+s*.011)*Y, p+.445*slope+(y+s*.011)*Y, s*Y, 'led_hotred', .006, .024)
        c = np.array([.045, y, .414])
        plate(k, JET, [(-.034, .482), (.081, .482), (.111, .431), (.105, .36), (.081, .314),
                      (.057, .315), (-.032, .376)], y, .009)
        for rad, m, j in ((.065, CF, .008), (.057, GR, .011), (.051, JET, .014), (.034, GR, .016),
                        (.026, AL, .018), (.011, CF, .021), (.006, SH, .024)):
            k.cyl(m, c, c+j*s*Y, rad, 16)
        ring(k, BRUSH, c+.017*s*Y, X, Z, .048, .044, .002)
        # Different decal constellations on the two cheeks.
        y = s*.266
        if s>0:
            ring(k, BL, (-.122, y, .287), X, Z, .054, .038, .002, 32, True)
            marking(k, r.rng, np.array([-.122, y, .287]), -X, Z, .061, .012, BL, 6)
            k.cyl(YL, (-.066, y, .396), (-.066, y+.002, .396), .031, 16)
            k.box(WH, -.066, y+.003, .393, .058, .001, .008)
            k.box(CY, .028, y, .243, .068, .002, .062)
            k.box(INK, .028, y+.002, .249, .059, .002, .051)
            marking(k, r.rng, np.array([.028, y+.004, .273]), -X, Z, .045, .021, GN, 4)
        else:
            k.box(CF, -.099, y, .341, .10, .002, .101)
            k.box(WH, -.099, y-.002, .348, .087, .002, .087)
            for j in (0, 1, 2):
                ring(k, CF, (-.126+j*.026, y-.004, .414-j*.023), X, Z, .019, .013, .002)
            print_blocks(k, r.rng, np.array([-.073, y, .276]), X, Z, .312, .095, BL, RD, 1, 2)
        fasteners(k, [(x, y, z) for x, z in ((.063, .235), (-.23, .224), (-.024, .506), (-.173, .332))], s*Y)
        y = s*.232
        slotted(k, AL, (-.053, y, .516), (.034, y, .622), Z, .047, .008, 3)
        shaft_end = np.array([.046, y, .613])
        k.cyl(SH, shaft_end, shaft_end+s*.041*Y, .018, 16)
        ring(k, AL, shaft_end+s*.038*Y, X, Z, .038, .025, .009)
        fasteners(k, [shaft_end+s*.039*Y+x*X+z*Z for x, z in [(-.03, 0), (.03, 0), (0, .03), (0, -.03)]], s*Y)
        k.bar(AL, (-.046, y, .505), (-.008, s*.035, .563), .012, .012)
        # The swinging assembly has two skins, spaced with turned standoffs.
        y = s*.212
        for dy in (0, .033*s):
            for j in (-1, 1):
                slotted(a, BRUSH, (-.056-j*.021, y+dy, j*.071), (.249-j*.021, y+dy, .086+j*.071),
                        Z, .041, .005, 6, .005)
            slotted(a, AL, (.27, y+dy, .011), (.228, y+dy, .157), X, .044, .006, 3, .005)
            truss(a, SH, (-.05, y+dy, -.004), (.24, y+dy, .082), (-.034, 0, .108), .008, 7, .004)
        for x, z in ((.265, .018), (.224, .154), (.115, .032), (.021, .075), (0, 0)):
            a.cyl(AL, (x, y, z), (x, y+s*.039, z), .008, 12)
            pulley(a, (x, y+s*.034, z), s, .016, GR)
        drive(a, (.233, .154), (.121, .124), s*.202, .032, .022)
        motor(a, (.105, y, .108), -s*Y)
        cable(k, BK, [(.10, y, .207), (.14, y, .281), (.132, y, .346), (.078, y, .409)], .006)
        pane(a, [(.01, y, -.031), (.245, y, .022), (.262, y, .073), (.02, y, .042)], 'rb_guard', None)
        slotted(a, SH, (-.058, y, -.074), (.026, y, .086), X, .044, .006, 3, .006)
        drive(a, (.256, .004), (.04, -.068), s*.199, .03, .021)
        a.bar(BRUSH, (.108, y, .098), (.163, y, .169), .012)
        a.bar(AL, (.207, y, .155), (.249, y, .109), .016)
        a.cyl(GR, (0, s*.184, 0), (0, s*.257, 0), .013, 14)
    shaft(a, .097, .112, .207, .014, SH)
    shaft(a, .212, .183, .214, .01, AL)
    shaft(k, .046, .613, .234, .013, BK)
    k.box(CF, -.009, 0, .522, .098, .086, .048)
    k.box(BK, -.028, 0, .57, .044, .06, .047)
    k.cyl(JET, (-.048, 0, .588), (-.062, 0, .588), .016, 14)
    line(k, SH, [(-.007, -.042, .585), (-.007, -.044, .656), (-.012, .032, .633), (-.012, .04, .571)], .008)
    cable(k, BK, [(-.032, .01, .574), (-.007, .068, .592), (.022, .085, .524), (.053, .128, .5)], .005)
    rolls(a, TIRE, .255, .002, .396, 4, .052, .06, 2)
    rolls(a, TIRE, .209, .149, .396, 4, .052, .061, 2)
    rolls(a, BK, .034, -.063, .375, 5, .031, .03)
    a.bar(SM, (-.13, 0, -.10), (.19, 0, -.006), .36, .004)
    rolls(k, BK, -.29, .15, .39, 6, .04, .038, 2)
    return r


# 9785: forward is the striped, high mouth between the rose uprights.
@machine('9785', dict(arm=(0, 'arm')), ('arm', (-.154, 0, -.123), pitch(114)),
         ('arm', (.119, 0, -.009), pitch(24)), arm=(-19., 6.))
def r9785():
    r = Robot('9785', .709)
    k = r.base
    a = r.joint('arm', (.154, 0, .522))
    for s in SIDES:
        y = s*.248
        k.box(PINK, .154, y, .125, .05, .034, .406)
        k.bar(PINK, (.068, y, .245), (.154, y, .521), .024, .036)
        pulley(k, (.154, y, .522), s, .067)
        plate(a, 'rb_tint', [(-.494, -.231), (.093, .017), (.078, .048), (-.38, .048)], s*.211)
        a.bar(PINK, (-.478, y, -.212), (-.128, y, -.058), .019, .018)
        a.bar(BK, (-.364, y, .038), (.022, y, .038), .028)
        drive(a, (-.21, -.106), (0, 0), y, .038, .054)
    a.bar(CF, (-.49, 0, -.237), (.08, 0, .016), .434, .022)
    a.box(JET, -.142, 0, .019, .471, .425, .024)
    a.box(PINK, .096, 0, .017, .012, .464, .049)
    k.box(AL, .202, 0, .325, .025, .527, .018)
    k.box(GR, .233, 0, .063, .133, .162, .163)
    # Feed deck and lifting rollers below the black hood. Striped fascia wraps the hubs.
    a.bar(JET, (-.415, 0, -.266), (.09, 0, -.053), .393, .014)
    a.box(SH, -.49, 0, -.248, .013, .454, .011)
    a.box(INK, .103, 0, .015, .004, .457, .05)
    a.box(PINK, .105, 0, .019, .004, .344, .042)
    for y in (-.143, 0, .143):
        ring(a, INK, (.108, y, .04), Y, Z, .018, .013, .002)
    for x, z in ((.035, -.126), (-.172, -.21), (-.381, -.30)):
        rolls(a, TIRE, x, z, .402, 4, .045, .059, 2)
    rolls(a, CF, .009, .023, .402, 4, .044, .065)
    rolls(k, BK, -.296, .18, .397, 6, .042, .043, 1)
    shaft(a, -.346, .042, .229, .008)
    a.box('rb_tint', -.156, 0, .052, .423, .452, .003)
    for s in SIDES:
        y = s*.248
        # Bolted gussets, belt reduction, and the motor at the foot of each post.
        plate(k, PINK, [(.106, .399), (.182, .398), (.189, .508), (.119, .508), (.087, .45)], y+s*.023, .007)
        plate(k, PINK, [(.107, .174), (.188, .174), (.189, .282), (.125, .242)], y+s*.022, .008)
        fasteners(k, [(x, y+s*.028, z) for x, z in ((.135, .427), (.161, .49), (.166, .252),
                   (.13, .196), (.151, .212), (.172, .414), (.157, .324))], s*Y, .0048, BK)
        k.bar(PINK, (.074, y, .246), (.144, y, .178), .024, .031)
        motor(k, (.067, y, .252), -s*Y)
        k.bar(CF, (-.276, y, .17), (.161, y, .187), .061, .023)
        drive(k, (-.096, .189), (.066, .248), s*.217, .04, .031)
        drive(k, (.07, .249), (.154, .522), s*.218, .021, .059)
        for r0, offset, mat in ((.069, .026, JET), (.06, .031, BK), (.043, .036, CF), (.02, .04, GR), (.012, .045, SH)):
            k.cyl(mat, (.154, y, .522), (.154, y+s*offset, .522), r0, 16)
        ring(k, GR, (.154, y+.036*s, .522), X, Z, .051, .047, .003)
        fasteners(k, [(.154+.033*np.cos(t), y+s*.037, .522+.033*np.sin(t))
                     for t in np.arange(6)*np.pi/3], s*Y, .0032, AL)
        k.box(BK, .154, y, .306, .064, .055, .025)
        k.bar(CF, (.05, y, .19), (.15, y, .203), .044, .027)
        k.box(CF, -.27, y, .199, .115, .114, .012)
        k.box(JET, .246, y, .202, .14, .113, .014)
        k.box(GR, .171, s*.17, .195, .043, .051, .036)
        for j, m in enumerate((BK, BK, RD, CF, 'wire_yellow', BK)):
            f = r.rng.uniform(-.036, .04)
            cable(k, m, [(.153, y, .36), (.112+f, y+.014*s, .319), (.063+f, y, .227),
                       (-.006, s*.21, .182), (-.092, s*(.152+f), .14)], .0029 if j>2 else .005)
        # Pink shear webs under the smoked side sheets and metal edging.
        a.bar(PINK, (-.426, y, -.278), (-.112, y, -.14), .02, .022)
        truss(a, CF, (-.399, s*.224, -.222), (-.041, s*.224, -.066), (-.028, 0, .066), .01, 6)
        a.bar(JET, (-.47, y, -.235), (-.066, y, -.056), .026, .039)
        drive(a, (-.39, -.269), (-.176, -.179), s*.214, .037, .032)
        drive(a, (-.14, -.079), (-.009, -.017), s*.25, .032, .049)
        a.bar(CF, (-.386, s*.219, .048), (.06, s*.219, .048), .023, .012)
        a.bar(GR, (-.493, s*.219, -.218), (-.38, s*.219, .048), .006)
        a.box(JET, .097, s*.195, .018, .024, .057, .048)
        fasteners(a, [(.109, s*.195, .034), (.109, s*.205, .05)], X, .004)
        motor(a, (-.17, s*.198, -.213), -s*Y)
        cable(a, BK, [(-.32, y, -.208), (-.286, y, -.251), (-.177, y, -.209), (-.16, s*.157, -.203)], .005)
        k.bar(BK, (.016, y, .171), (-.215, y, .187), .021, .017)
        k.box(CF, -.165, s*.159, .143, .094, .054, .061)
        k.box(GR, -.165, s*.159, .201, .097, .059, .006)
        for j in range(4):
            cable(k, (BK, RD, BK, 'wire_yellow')[j], [(-.17, y, .177), (-.131, y, .236+.008*j),
                (-.072, s*(.19+.01*j), .259), (-.023, s*.128, .18)], .004)
        # Folded hems, edge screws and return roller mounting tabs.
        a.bar(CF, (-.49, s*.211, -.236), (-.379, s*.211, .043), .011)
        a.bar(SH, (-.477, s*.22, -.241), (-.19, s*.221, -.112), .008)
        for x in np.linspace(-.355, .042, 8):
            fasteners(a, [(x, s*.231, .046)], s*Y, .0032)
        plate(a, BK, [(-.42, -.23), (-.321, -.236), (-.328, -.276), (-.397, -.295)], s*.208)
        fasteners(a, [(-.396, s*.212, -.259), (-.361, s*.212, -.256)], s*Y)
        a.bar(PINK, (-.481, s*.238, -.226), (-.247, s*.238, -.12), .009)
        motor(a, (-.043, s*.177, -.158), -s*Y)
    a.bar(BK, (-.463, -.228, -.229), (-.463, .228, -.229), .012)
    shaft(a, -.283, .06, .226, .006, GR)
    shaft(a, -.345, .061, .228, .005, CF)
    shaft(a, -.011, -.037, .231, .009, JET)
    # Breaker, battery strap, terminals and a low distribution panel.
    k.box(BK, .234, 0, .226, .138, .174, .014)
    k.box(BK, .301, 0, .078, .005, .019, .163)
    k.box(AL, .301, .035, .175, .004, .044, .031)
    marking(k, r.rng, np.array([.304, .035, .191]), Y, Z, .041, .018, BK, 5)
    k.box(CF, .028, 0, .167, .13, .289, .041)
    for j in range(10):
        k.box(GR, .03, (j-4.5)*.024, .208, .094, .019, .012)
    for s in SIDES:
        k.box(RD if s==1 else BK, .248, s*.057, .241, .027, .026, .012)
        for j, m in enumerate((BK, RD, BK, GR, CF)):
            cable(k, m, [(.248, s*.057, .247), (.237, s*.102, .273+.005*j),
                       (.164, s*(.077+j*.019), .265), (.081, s*.16, .223), (.04, s*.097, .19)], .0045)
    k.box(BK, .195, .215, .34, .047, .046, .009)
    k.cyl('led_amber', (.195, .215, .349), (.195, .215, .363), .016, 14)
    k.box('led_amber', .181, .249, .347, .004, .017, .069)
    return r


# 4678: orange roller pairs forward, the grey camera plate faces backwards.
@machine('4678', dict(arm=(0, 'arm')), ('arm', (.265, 0, .102), pitch(110)),
         ('arm', (.478, 0, .175), pitch(20)), arm=(-9., 24.))
def r4678():
    r = Robot('4678', .656)
    k = r.base
    a = r.joint('arm', (-.233, 0, .247))
    for s in SIDES:
        y = s*.241
        k.box(AL, .039, y, .166, .081, .025, .462)
        k.box('rb_frost', .018, y, .277, .045, .041, .352)
        plate(k, JET, [(-.332, .17), (-.329, .199), (-.11, .333), (.077, .296), (.303, .222), (.306, .17)], s*.298, .008)
        k.bar(JET, (-.319, s*.299, .196), (-.115, s*.254, .33), .05, .011)
        k.bar(AL, (-.22, s*.155, .221), (-.119, s*.159, .41), .021)
        k.bar(AL, (-.116, s*.15, .407), (.04, y, .61), .013)
        k.bar(BRUSH, (.035, y, .619), (.045, y, .17), .018)
        a.bar(AL, (0, s*.184, 0), (.493, s*.184, .145), .018, .037)
        a.bar(AL, (.413, s*.184, .254), (.438, s*.184, .111), .016, .024)
    shaft(k, .039, .626, .263, .009, SH)
    k.box(GR, -.325, 0, .201, .014, .318, .094)
    for y in [-.136, .136]:
        k.box(BK, -.33, y, .208, .03, .054, .075)
    rolls(a, 'rb_amber', .446, .08, .342, 2, .053, .092)
    rolls(a, 'rb_amber', .385, .243, .342, 2, .054, .092)
    motor(k, (.039, 0, .595), -Y, .12)
    k.bar(AL, (.039, 0, .597), (-.125, 0, .39), .04)
    # Rear camera bar with two recessed optics and a dark centre medallion.
    k.box('rb_pale', -.335, 0, .204, .004, .219, .085)
    stencil(k, '4678', np.array([-.338, 0, .254]), -Y, Z, .045, CF)
    k.cyl(BK, (-.339, 0, .254), (-.342, 0, .254), .015, 16)
    marking(k, r.rng, np.array([-.338, 0, .218]), -Y, Z, .157, .011, GR, 16)
    k.box(JET, 0, 0, .165, .642, .59, .017)
    k.box(CF, 0, 0, .183, .36, .409, .029)
    shaft(k, -.126, .419, .186, .009)
    shaft(k, -.228, .246, .214, .013)
    shaft(k, .039, .625, .224, .013, GR)
    k.box(AL, .026, 0, .565, .052, .056, .068)
    motor(k, (-.09, 0, .432), unit([.157, 0, .207]), .122, .026)
    k.bar(SH, (-.13, 0, .405), (-.192, 0, .267), .028, .055)
    k.bar(BRUSH, (-.117, 0, .398), (-.163, 0, .235), .044, .028)
    cable(k, BK, [(.038, -.02, .61), (.018, .045, .569), (.027, .15, .555), (.059, .194, .591), (.032, .216, .628)], .005)
    cable(k, BK, [(-.014, .005, .524), (-.047, .052, .565), (-.035, .052, .607), (.03, .012, .62)], .005)
    for s in SIDES:
        y = .136*s
        for rad, x, mat in ((.021, -.348, GR), (.015, -.352, JET), (.009, -.355, 'rb_cobalt')):
            k.cyl(mat, (-.342, y, .245), (x, y, .245), rad, 16)
        k.cyl(AL, (-.356, y, .245), (-.357, y, .245), .004)
        fasteners(k, [(-.339, y*.71, z) for z in (.212, .283)], -X, .0035)
        k.bar(BK, (-.321, y, .215), (-.259, y, .18), .023)
        k.box(CF, .245, s*.243, .197, .112, .107, .016)
        k.box(JET, -.228, s*.235, .203, .14, .115, .018)
        k.bar(JET, (-.307, s*.275, .188), (.285, s*.275, .187), .052, .044)
        # Skirt print, swept white strokes and fine type.
        u = -s*X
        c = np.array([.142, .304*s, .217])
        marking(k, r.rng, c, u, Z, .124, .032, INK, 7)
        marking(k, r.rng, c-.122*u, u, Z, .064, .013, WH, 8)
        print_blocks(k, r.rng, np.array([-.055, s*.304, .208]), u, Z, .223, .08, WH, INK, 2, 2)
        ring(k, WH, c+.10*u, u, Z, .018, .014, .002)
        for j in range(3):
            b = np.array([-.068+.021*j, s*.304, .266])
            k.bar(WH, b, b+.031*X+.033*Z, .009)
        k.bar(SH, (-.145, s*.241, .291), (-.19, s*.203, .227), .018)
        k.bar(BK, (-.127, s*.26, .329), (.029, s*.287, .288), .072, .015)
        y = .241*s
        # Extrusion, diffuser, diagonal stays and the two-tone diode tape.
        k.box(AL, .035, y, .611, .089, .049, .023)
        k.box(GR, .041, y, .634, .064, .029, .009)
        pulley(k, (.045, y, .617), s, .017, AL)
        pane(k, [(-.038, y, .293), (.004, y, .607), (.077, y, .617), (.126, y, .283)], 'rb_frost')
        for j, mat in enumerate(('led_mint', ICE, 'led_hotred')):
            p = np.array([-.031+j*.01, y+s*.022, .205+j*.132])
            strip(k, p, p+.01*X+.131*Z, s*Y, mat, .017, .015)
            strip(k, p-.015*s*Y-.008*X, p-.015*s*Y+.002*X+.131*Z, -X, mat, .014, .015)
        fasteners(k, [(.041, y+s*.017, z) for z in np.linspace(.324, .591, 6)], s*Y)
        k.cyl(SH, (.035, s*.231, .619), (-.071, s*.134, .401), .006)
        k.cyl(SH, (-.147, s*.16, .415), (-.313, s*.14, .289), .007)
        k.bar(GR, (-.234, s*.189, .236), (-.125, s*.192, .411), .018, .028)
        slotted(k, BRUSH, (-.234, s*.202, .237), (-.121, s*.202, .418), Z, .037, .006, 4, .006)
        for x, z in ((-.12, .421), (-.228, .245), (-.172, .341)):
            pulley(k, (x, s*.178, z), s, .025, AL)
        motor(k, (-.221, s*.177, .252), -s*Y)
        cable(k, BK, [(-.224, y, .208), (-.242, y, .294), (-.204, s*.19, .361), (-.135, s*.181, .429), (-.084, s*.129, .402)], .0045)
        # Machined cheeks of the cradle and separate timing belts.
        y = s*.183
        a.bar(AL, (.225, y, .04), (.39, y, .243), .02, .036)
        for p, q in [((.246, y, .056), (.449, y, .078)), ((.451, y, .082), (.387, y, .25)),
                    ((.14, y, .045), (.369, y, .252))]:
            slotted(a, AL, p, q, Z, .045, .006, 4, .006)
        a.bar(SH, (.46, y, .08), (.498, y, .145), .018)
        drive(a, (.446, .08), (.385, .243), s*.196, .032, .035)
        drive(a, (.225, .066), (.446, .08), s*.196, .027, .029)
        for x, z in ((.446, .08), (.385, .243), (.225, .066), (.489, .148)):
            pulley(a, (x, s*.202, z), s, .021, AL)
        motor(a, (.213, s*.167, .009), -s*Y)
        a.bar(BRUSH, (.111, y, .045), (.315, y, .108), .031, .013)
        for x, z in ((.446, .08), (.385, .243)):
            for j in [-1, 1]:
                v = s*.0855+j*.047
                a.cyl(GR, (x, v, z), (x, v+j*.006, z), .041, 16)
                a.cyl(BK, (x, v, z), (x, v+j*.012, z), .022, 12)
            for j in range(5):
                v = s*.0855+(j-2)*.017
                a.cyl('rb_amber', (x, v, z), (x, v+.004, z), .055, 16)
    shaft(a, .486, .149, .204, .009, BRUSH)
    shaft(a, .386, .302, .193, .007, SH)
    a.bar(PC, (.01, 0, -.033), (.405, 0, .104), .342, .004)
    rolls(a, BK, .178, .005, .319, 4, .032, .032, 2)
    rolls(k, TIRE, -.289, .152, .384, 4, .036, .064)
    for s in SIDES:
        y = s*.147
        k.bar(GR, (.068, y, .189), (.12, y, .305), .021)
        k.bar(AL, (.201, y, .197), (.081, y, .316), .025, .033)
        slotted(k, AL, (.196, y, .215), (.084, y, .323), Z, .039, .005, 3)
        pulley(k, (.091, y, .3), s, .031, BK)
        motor(k, (.166, y, .224), -s*Y)
        cable(k, BK, [(.183, y, .227), (.238, y, .196), (.267, y, .241), (.147, y, .313), (.089, y, .312)], .006)
        k.box(GR, .23, s*.203, .204, .072, .041, .024)
    lamp(k, np.array([.212, -.237, .204]))
    return r


def leo(k):
    """Raised dark slab serifs on the end board. Widths in the YZ plane."""
    def stroke(y, z, w, h):
        k.box('rb_cobalt', .311, y, z-h/2, .002, w, h)
    for y in (-.113, -.02):
        stroke(y, .358, .023, .108)
        stroke(y, .412, .046, .012)
        stroke(y+.019, .304, .085, .014)
        stroke(y+.054, .316, .014, .036)
    stroke(.001, .412, .083, .014)
    stroke(.035, .402, .014, .028)
    stroke(-.003, .36, .049, .011)
    stroke(.019, .36, .008, .031)
    first = len(k.v['rb_cobalt'])
    ring(k, 'rb_cobalt', (.311, .106, .358), Y, Z, .054, .03, .002, 24)
    # The O has the same cap height and a smaller advance than its circular blank.
    for p in k.v['rb_cobalt'][first:]:
        p[1] = .106+.85*(p[1]-.106)
        p[2] = .358+1.12*(p[2]-.358)


def spider(k, y, outline):
    """Waterjet-like radiating ribs. The short inner ties bow in between spokes."""
    center = np.array([-.106, y, .084])
    edge = np.array([(x, y, z) for x, z in outline])
    line(k, SUN, edge, .012, .011)
    spokes = []
    for p, q in zip(edge, edge[1:]):
        spokes.append(p)
        if np.linalg.norm(q-p)>.103:
            spokes.append(.55*p+.45*q)
    for p, q in zip(spokes, spokes[1:]+spokes[:1]):
        k.bar(SUN, center, p, .008, .006)
        for u in (.38, .72):
            a, b = center+u*(p-center), center+u*(q-center)
            line(k, SUN, [a, .45*(a+b)+.1*center, b], .006, .005)
    ring(k, SUN, center, X, Z, .031, .017, .011)
    for p in spokes:
        ring(k, SUN, p, X, Z, .012, .005, .013, 12)
        k.cyl(GR, p-.008*Y, p+.008*Y, .004, 10)


# 4476: shoot through the paired rollers over LEO. The white funnel faces -x.
@machine('4476', dict(stage=(.5, None), carriage=(1, None), arm=(1, 'arm')),
         ('arm', (-.041, 0, .045), pitch(104)), ('arm', (.197, 0, .101), pitch(14)),
         lift=.62, arm=(-23., 23.))
def r4476():
    r = Robot('4476', .714)
    k = r.base
    h = r.joint('stage', (0, 0, 0))
    c = r.joint('carriage', (0, 0, 0))
    a = r.joint('arm', (.038, 0, .431))
    for s in SIDES:
        y = s*.247
        k.bar(BK, (.17, y, .129), (.095, y, .62), .032, .044)
        h.bar(CF, (.151, y-s*.032, .169), (.086, y-s*.032, .589), .027, .029)
        c.bar(BK, (.131, y-s*.064, .204), (.078, y-s*.064, .554), .022, .034)
        k.bar('led_lilac', (.226, y, .189), (.18, y, .487), .018, .015)
        plate(k, SUN, [(.037, .18), (.21, .18), (.18, .452), (.028, .452)], s*.277, .007)
        outline = [(-.29, -.031), (-.185, .163), (-.137, .197), (-.022, .191),
                   (.105, .066), (.075, -.035), (-.029, -.115), (-.089, -.046), (-.29, -.031)]
        y = s*.211
        spider(a, y, outline)
        plate(a, WH, [(-.342, -.054), (-.106, .099), (-.125, -.008)], s*.189)
        for j in range(5):
            drill(k, BRUSH, (-.309+j*.053, s*.268, .198), X, Z, .053, .06, .016, .008)
    a.bar(WH, (-.34, 0, -.054), (-.088, 0, -.002), .395, .007)
    for x, z in ((-.133, .137), (.125, .157), (.157, .018), (-.322, -.065)):
        rolls(a, 'rb_amber', x, z, .384, 2, .046, .041)
    k.box(SUN, .306, 0, .168, .009, .409, .276)
    shaft(c, .096, .51, .264, .011)
    shaft(a, .135, .161, .089, .024, 'rb_amber')
    leo(k)
    print_blocks(k, r.rng, np.array([.3114, 0, .229]), Y, Z, .354, .085, CF, BK, 2, 3)
    marking(k, r.rng, np.array([.3114, 0, .274]), Y, Z, .266, .014, CF, 16)
    k.box(BK, .297, 0, .157, .014, .451, .286)
    k.box(BK, .28, 0, .424, .056, .436, .016)
    k.box(CF, .265, 0, .386, .05, .451, .022)
    for s in SIDES:
        # The fixed tower is behind the small printed board. Two sliding sections
        # extend on its inboard side, with the lower yoke travelling with the head.
        y = s*.247
        k.bar(AL, (.174, y, .164), (.105, y, .613), .017, .013)
        k.bar(BK, (.223, y, .177), (.173, y, .489), .023, .032)
        k.bar(BK, (.305, y, .179), (.305, y, .443), .028, .025)
        strip(k, (.32, y, .187), (.32, y, .434), X, 'led_lilac', .023, .015)
        strip(k, (.316, y+s*.014, .187), (.316, y+s*.014, .441), s*Y, ICE, .015)
        strip(k, (.195, y+s*.024, .193), (.161, y+s*.024, .454), s*Y, 'led_lilac', .017)
        k.bar(BK, (.185, y, .452), (.303, y, .436), .028)
        k.bar(CF, (.105, y, .592), (.204, y, .451), .037, .022)
        k.bar(BK, (.052, y, .152), (.095, y, .583), .025, .016)
        plate(k, SUN, [(.023, .161), (.231, .156), (.195, .231), (.067, .244)], s*.269, .009)
        fasteners(k, [(x, s*.281, z) for x, z in ((.052, .196), (.172, .44), (.043, .44), (.183, .199))], s*Y)
        u = -s*X
        marking(k, r.rng, np.array([.103, .281*s, .409]), u, Z, .131, .026, BK, 8)
        marking(k, r.rng, np.array([.117, .281*s, .248]), u, Z, .119, .023, CF, 6)
        print_blocks(k, r.rng, np.array([.106, .281*s, .327]), u, Z, .146, .096, BK, GR, 2, 1)
        ring(k, CF, np.array([.106, .281*s, .333])-.05*u, u, Z, .022, .011, .002)
        k.bar(BK, (.059, y, .155), (.065, y, .438), .012, .013)
        pulley(k, (.091, y, .564), s, .036, CF)
        pulley(k, (.177, y, .197), s, .031, BK)
        drive(k, (.18, .2), (.099, .559), s*.254, .027, .032)
        motor(k, (.156, y, .214), -s*Y)
        h.bar(AL, (.165, s*.214, .182), (.101, s*.214, .581), .01, .01)
        h.bar(BK, (.143, s*.217, .196), (.084, s*.217, .579), .019, .032)
        for x, z in ((.141, .195), (.088, .57)):
            pulley(h, (x, s*.215, z), s, .021, GR)
        c.bar(CF, (.103, s*.184, .251), (.036, s*.227, .43), .026)
        c.bar(CF, (.042, s*.227, .43), (.094, s*.195, .511), .031)
        c.bar(BK, (.095, s*.2, .25), (-.063, s*.23, .252), .022)
        truss(c, SUN, (-.09, s*.232, .238), (.038, s*.232, .416), (.085, 0, 0), .01, 6, .007)
        motor(c, (.089, s*.197, .282), -s*Y)
        drive(c, (.09, .268), (.038, .43), s*.233, .025, .056)
        cable(c, BK, [(.099, y, .284), (.052, y, .229), (-.06, y, .261), (-.081, y, .328), (.034, y, .41)], .005)
        # Open intake between rounded drilled rails. Hubs and cap screws.
        y = s*.269
        k.bar(GR, (-.327, y, .168), (-.055, y, .168), .023)
        k.bar(BRUSH, (-.311, y, .229), (-.095, y, .229), .012)
        k.bar(BK, (-.134, y, .184), (.081, y, .177), .021)
        for x in (-.313, -.205, -.092):
            k.cyl(BK, (x, y, .199), (x, y+s*.011, .199), .013, 12)
            fasteners(k, [(x+.023*np.cos(t), y+s*.004, .199+.023*np.sin(t))
                         for t in np.arange(10)*np.pi/5], s*Y, .0034, BK)
        k.box(CF, -.23, s*.211, .207, .067, .067, .011)
        drive(k, (-.284, .187), (-.12, .19), s*.212, .028, .031)
        k.bar(BK, (-.28, s*.203, .215), (-.119, s*.203, .228), .04, .019)
        cable(k, RD, [(-.034, y, .168), (.111, y, .218), (.155, s*.195, .264), (.21, s*.234, .165)], .004)
        # Webbed side panels around the chute and the black exit cheeks.
        y = s*.192
        plate(a, CF, [(-.085, .17), (.115, .191), (.185, .153), (.185, .02), (.135, -.016), (-.061, .013)], y, .006)
        slotted(a, SUN, (-.104, y, .172), (.136, y, .179), Z, .039, .006, 5, .005)
        slotted(a, SUN, (.148, y, .174), (.164, y, .029), X, .036, .007, 3, .005)
        a.bar(BK, (-.304, y, -.048), (.034, y, -.051), .017, .023)
        a.bar(SH, (-.332, y, -.038), (-.132, y, .141), .011, .014)
        a.bar(GR, (-.344, y, -.054), (-.086, y, -.002), .009)
        drive(a, (-.327, -.06), (-.142, .129), y, .034, .038)
        drive(a, (-.127, .112), (.119, .156), s*.202, .034, .036)
        for x, z in ((-.133, .137), (.125, .157), (.157, .018), (-.322, -.065)):
            b = np.array([x, s*.096, z])
            a.cyl(BK, b-s*Y*.026, b+s*Y*.026, .036, 16)
            a.cyl(GR, b-s*Y*.029, b+s*Y*.029, .015, 14)
            pulley(a, (x, y, z), s, .021, CF)
        motor(a, (-.229, s*.175, -.081), -s*Y, .086)
        a.bar(AL, (-.237, s*.179, -.08), (-.207, s*.185, -.049), .018)
        a.bar(BK, (-.256, s*.179, -.075), (-.308, s*.185, -.038), .021)
        a.bar(CF, (-.239, y, -.088), (-.135, y, -.033), .027)
        pulley(a, (-.255, y, -.069), s, .028, GR)
        fasteners(a, [(x, s*.168, -.054+(x+.34)*.207+.004) for x in (-.326, -.257, -.195, -.114)], Z)
    rolls(k, TIRE, -.293, .158, .392, 5, .032, .039)
    shaft(k, -.307, .194, .245, .012, SH)
    k.bar(BRUSH, (-.223, -.234, .21), (-.223, .234, .21), .038, .007)
    k.bar(PC, (-.29, 0, .203), (-.078, 0, .226), .382, .007)
    rolls(k, BK, -.104, .195, .403, 3, .036, .078, 3)
    shaft(k, .099, .571, .267, .012, BK)
    shaft(c, .093, .267, .213, .013, CF)
    shaft(h, .095, .522, .223, .011, CF)
    shaft(h, .138, .278, .222, .013, GR)
    for s in SIDES:
        # Sliding guide blocks on the inner extrusion with return drums.
        h.bar(BK, (.144, s*.185, .252), (.104, s*.185, .526), .017)
        h.bar(AL, (.144, s*.183, .235), (.104, s*.183, .533), .006)
        h.bar(CF, (.104, s*.182, .54), (.084, s*.212, .59), .017)
        c.bar(AL, (.061, s*.19, .361), (.031, s*.194, .405), .014)
        c.bar(CF, (.05, s*.172, .315), (.104, s*.143, .25), .019)
        c.bar(SUN, (.071, s*.199, .282), (.021, s*.207, .346), .012)
        for z0 in (.276, .384):
            pulley(c, (.099, s*.17, z0), s, .024, GR)
        cable(h, BK, [(.159, s*.205, .218), (.189, s*.179, .286), (.125, s*.162, .403),
                     (.091, s*.178, .496), (.084, s*.202, .559)], .006)
        k.box(CF, .142, s*.126, .222, .115, .096, .042)
        cable(k, BK, [(.133, s*.163, .251), (.175, s*.174, .284), (.205, s*.107, .251),
                    (.218, s*.057, .197)], .005)
        k.bar(SH, (.205, s*.193, .458), (.266, s*.193, .438), .014)
        k.bar(CF, (.266, s*.193, .438), (.288, s*.134, .398), .029)
    for s in SIDES:
        c.cyl(GR, (.039, s*.184, .428), (.039, s*.246, .428), .015, 14)
    shaft(a, .206, .155, .207, .009, SH)
    shaft(a, .148, -.038, .211, .009, SH)
    shaft(a, -.129, .132, .214, .012, SH)
    a.bar(BK, (-.112, 0, .068), (.135, 0, .126), .299, .007)
    a.box(CF, -.129, 0, .047, .046, .077, .046)
    a.cyl(JET, (-.184, 0, .069), (-.127, 0, .069), .02, 14)
    shaft(a, -.107, .185, .229, .012, BK)
    shaft(a, .189, -.012, .201, .008, SH)
    for s in SIDES:
        a.bar(SH, (.206, s*.19, .155), (.125, s*.19, .157), .012)
        a.bar(AL, (.189, s*.193, -.012), (.157, s*.193, .018), .014)
        a.bar(BK, (.164, s*.184, .021), (.208, s*.184, .099), .017)
        a.bar(AL, (.206, s*.184, .09), (.124, s*.184, .168), .014)
        a.bar(AL, (.157, s*.186, .015), (.148, s*.186, -.038), .016)
        a.bar(CF, (-.106, s*.195, .182), (.165, s*.195, .168), .015)
        a.bar(BK, (-.092, s*.184, .184), (-.132, s*.179, .142), .019)
        fasteners(a, [(.196, s*.185, .086), (.157, s*.189, .169)], X)
        h.bar(CF, (.153, s*.211, .162), (.083, s*.211, .619), .029, .027)
        h.bar(SH, (.174, s*.215, .171), (.105, s*.215, .58), .012, .009)
        truss(h, CF, (.137, s*.218, .266), (.081, s*.218, .584), (.081, 0, 0), .008, 7)
        h.bar(BK, (.116, s*.202, .163), (.06, s*.202, .581), .011)
        cable(h, BK, [(.098, s*.192, .587), (.048, s*.182, .553), (.091, s*.184, .34), (.126, s*.181, .193)], .005)
        k.bar('led_lilac', (.229, s*.25, .191), (.187, s*.25, .449), .021, .018)
        k.bar(ICE, (.213, s*.264, .186), (.191, s*.264, .441), .009)
        k.bar(BK, (.169, s*.251, .442), (.285, s*.251, .441), .037, .021)
    return r


# 8729: the high square window and orange-rimmed wheels point forward.
@machine('8729', dict(climb=(1, None)), (None, (.073, 0, .34), pitch(141)),
         (None, (.325, 0, .606), pitch(51)), lift=.51)
def r8729():
    r = Robot('8729', .657)
    k = r.base
    h = r.joint('climb', (0, 0, 0))
    for s in SIDES:
        y = s*.256
        pane(k, [(-.12, y, .191), (.288, y, .191), (.288, y, .594), (.123, y, .652), (-.088, y, .312)])
    # A perforated window frame with a sheet just behind it.
    for z in (.209, .479):
        channel(k, (.302, -.31, z), (.302, .31, z), Z, BRUSH)
    for s in SIDES:
        y = s*.261
        channel(k, (.31, s*.207, .138), (.31, s*.207, .49), -Y, BRUSH)
        channel(k, (.291, s*.302, .171), (.291, s*.302, .628), -Y)
        channel(k, (.278, s*.312, .187), (.278, s*.312, .62), s*X)
        channel(k, (-.081, y, .192), (.283, y, .192), -s*Z)
        channel(k, (-.075, y, .212), (.149, y, .627), s*X)
        channel(k, (.143, y, .627), (.273, y, .595), -s*Z)
        channel(k, (-.066, y, .166), (-.066, y, .444), s*X)
        channel(k, (.22, y, .207), (.22, y, .599), s*X)
        # Triangular corner plates with visible rivets.
        for z, t in ((.499, 1), (.19, -1)):
            p = np.array([.306, s*.286, z])
            k.extrude(AL, [p, p-.061*s*Y, p+.072*t*Z], X*.004)
            fasteners(k, [p+.004*X-s*u*Y+t*z0*Z for u, z0 in ((.01, .01), (.01, .043), (.039, .011))], X)
        for z in (.212, .479):
            for yy in (.206, .291):
                k.box(AL, .313, s*yy, z-.021, .004, .051, .042)
                fasteners(k, [(.316, s*yy+i*.015, z+j*.011) for i in SIDES for j in SIDES], X, .0035)
        # Mirrored mountain silhouette, dark mask and white wing feathers.
        y = s*.27
        plate(k, 'rb_pale', [(-.046, .211), (.237, .21), (.235, .589), (.146, .611), (-.041, .29)], y, .004)
        plate(k, 'rb_cobalt', [(-.019, .305), (.121, .525), (.206, .482), (.233, .314)], y+s*.003, .002)
        for i in range(4):
            x = .092+.033*i
            plate(k, WH, [(x-.044, .356), (x+.018, .476-i*.012), (x+.03, .423), (x+.004, .364)], y+s*.006, .002)
        plate(k, 'rb_cobalt', [(.094, .422), (.124, .412), (.142, .381), (.15, .424)], y+s*.008, .001)
        plate(k, CY, [(-.058, .201), (.241, .202), (.217, .243), (-.031, .231)], y+s*.007, .002)
        for i in range(6):
            x = -.023+.043*i
            plate(k, WH, [(x-.026, .231), (x, .249+.013*(i%2)), (x+.022, .231)], y+s*.008, .002)
        for side in SIDES:
            x = .123+.029*side
            k.cyl(WH, (x, y, .428), (x, y+s*.009, .428), .018, 12)
            k.cyl('rb_cobalt', (x, y+s*.009, .428), (x, y+s*.01, .428), .008, 12)
            plate(k, WH, [(.124, .45), (x+.021*side, .476), (x+.014*side, .449)], y+s*.009, .001)
        k.box(CF, .093, y+s*.009, .294, .269, .002, .067)
        stencil(k, '8729', np.array([.093, y+s*.011, .329]), -s*X, Z, .052, WH)
        marking(k, r.rng, np.array([.103, y+s*.003, .277]), -s*X, Z, .188, .009, BK, 18)
        # Lower intake towers with slotted gussets and shaft collars.
        k.bar(GR, (-.319, s*.196, .154), (-.064, s*.196, .172), .025, .028)
        plate(k, AL, [(-.328, .145), (-.302, .231), (-.276, .239), (-.164, .186), (-.12, .153)], s*.193, .006)
        fasteners(k, [(x, s*.197, z) for x, z in ((-.293, .214), (-.228, .188), (-.18, .174))], s*Y, .006)
        drive(k, (-.283, .197), (-.149, .183), s*.169, .025, .021)
        motor(k, (-.081, s*.245, .285), -s*Y, .045, .029)
        k.bar(AL, (-.163, s*.19, .187), (-.085, s*.19, .301), .018)
        pulley(k, (-.083, s*.215, .294), s, .023, AL)
        cable(k, 'wire_yellow', [(.198, s*.199, .157), (.231, s*.228, .217), (.218, s*.224, .389),
                             (.121, s*.206, .539), (.108, s*.154, .585)], .003)
        cable(k, BK, [(.17, s*.148, .15), (.11, s*.211, .227), (.157, s*.242, .423), (.16, s*.197, .526)], .005)
        # Draw tubes and the return line on the inboard side of the slide.
        k.box(GR, .241, s*.298, .188, .039, .032, .43)
        k.box(SH, .242, s*.318, .204, .027, .003, .413)
        for z in (.256, .56):
            k.box(AL, .243, s*.298, z, .047, .044, .049)
            fasteners(k, [(.243, s*.321, z+.009), (.243, s*.321, z+.039)], s*Y)
        h.box(SH, .244, s*.301, .062, .027, .026, .571)
        h.bar(AL, (.244, s*.301, .628), (.176, s*.301, .628), .023)
        h.bar(AL, (.177, s*.301, .629), (.163, s*.301, .596), .019)
        h.box(GR, .243, s*.301, .636, .034, .031, .007)
        k.cyl(BK, (.265, s*.302, .161), (.265, s*.302, .611), .003, 10)
        k.bar(SH, (.243, s*.298, .589), (.215, y, .585), .016)
        pulley(k, (.24, s*.307, .598), s, .013, AL)
        # Four wheels running on axes normal to the ramp.
        axis = unit([.847, 0, .532])
        for x, z in ((.206, .569), (.121, .49)):
            p = np.array([x, s*.128, z])
            for mat, rad, lo, hi in [('rb_amber', .044, -.021, .02), (CF, .039, .02, .025), (BK, .033, .025, .032),
                                  (AL, .014, .032, .043), (SH, .009, .043, .057), (GR, .004, .057, .062)]:
                k.cyl(mat, p+axis*lo, p+axis*hi, rad, 16)
            ring(k, GR, p+axis*.034, Y, np.cross(axis, Y), .028, .025, .003)
            motor(k, p-.02*axis, -axis, .063, .029)
    rolls(k, GN, -.083, .29, .38, 1, .034, .322)
    for y in np.linspace(-.154, .154, 21):
        k.cyl(GN, (-.083, y-.003, .29), (-.083, y+.003, .29), .039, 16)
    rolls(k, GR, -.282, .195, .358, 3, .023, .085, 2)
    shaft(k, -.309, .213, .185, .009)
    shaft(k, -.111, .229, .212, .012)
    k.bar(AL, (.203, -.246, .307), (.203, .246, .307), .024, .046)
    k.bar(SM, (.184, -.226, .247), (.184, .226, .247), .015, .067)
    k.bar('rb_strap', (.171, -.211, .234), (.171, .211, .234), .01, .046)
    for s in SIDES:
        k.bar(AL, (.19, s*.224, .219), (.214, s*.232, .324), .013)
        fasteners(k, [(.205, s*.221, .29), (.205, s*.221, .317)], X)
    k.bar(AL, (.186, -.224, .614), (.186, .224, .614), .057, .015)
    k.bar(GR, (.109, -.21, .517), (.109, .21, .517), .03, .017)
    k.bar(AL, (.287, -.294, .634), (.287, .294, .634), .012)
    pane(k, [(.27, -.295, .226), (.27, .295, .226), (.27, .295, .616), (.27, -.295, .616)])
    pane(k, [(-.077, -.237, .314), (-.077, .237, .314), (.144, .237, .636), (.144, -.237, .636)])
    pane(k, [(.113, -.238, .659), (.29, -.238, .62), (.29, .238, .62), (.113, .238, .659)])
    k.bar(SM, (-.039, 0, .137), (.243, 0, .495), .385, .008)
    cable(k, YL, [(-.038, -.182, .383), (-.022, -.121, .41), (-.02, -.061, .444),
                (-.02, 0, .455), (-.02, .072, .438), (-.026, .151, .389), (-.04, .193, .39)], .007, X)
    # Translucent cheek shields over the loader. The clear lid overhangs the frame.
    pane(k, [(-.186, -.252, .673), (.169, -.252, .647), (.169, .252, .647), (-.186, .252, .673)], 'rb_guard')
    for s in SIDES:
        y = s*.25
        pane(k, [(-.187, y, .674), (.154, y, .644), (.132, y, .526), (-.018, y, .357)], 'rb_guard')
        k.bar(AL, (-.19, y, .671), (-.19, y, .624), .009)
        k.bar(GR, (-.189, y, .67), (-.105, y, .667), .013)
        k.bar(SH, (-.189, y, .667), (.146, y, .642), .005)
        k.bar(GR, (.133, y, .622), (.031, y, .403), .016)
        k.bar(BK, (.113, y, .562), (.035, y, .411), .012)
        k.bar(AL, (.184, s*.221, .606), (.096, s*.228, .488), .028)
        k.bar(AL, (.16, s*.203, .542), (.103, s*.114, .49), .015)
        k.bar(GR, (.09, s*.14, .535), (.209, s*.133, .614), .014)
        k.bar(GR, (.206, y, .165), (.263, y, .253), .015)
        k.bar(BRUSH, (.116, y, .601), (.218, y, .632), .033)
        k.bar(BK, (-.07, y, .308), (.004, y, .383), .011)
        fasteners(k, [(x, y+.003*s, z) for x, z in ((-.17, .67), (-.049, .656), (.09, .65), (.06, .476), (.125, .616))], s*Y)
        for i in range(5):
            x = -.061+.069*i
            k.box(AL, x, s*.256, .158, .032, .026, .04)
    shaft(k, .187, .632, .228, .009)
    k.bar(GR, (.248, -.218, .64), (.248, .218, .64), .02, .011)
    k.bar(SM, (.22, -.228, .418), (.22, .228, .418), .009, .162)
    return r

# 4039: the high copper roller end is forward. The low crossbar feeds from -x.
@machine('4039', dict(arm=(0, 'arm')), ('arm', (.225, 0, .126), pitch(123)),
         ('arm', (.553, 0, .333), pitch(33)), arm=(-22., 50.))
def r4039():
    r = Robot('4039', .636)
    k = r.base
    a = r.joint('arm', (-.23, 0, .244))
    for s in SIDES:
        y = s*.18
        a.bar(OR, (-.032, y, -.02), (.477, y, .311), .026, .041)
        a.bar(BK, (.004, y, -.044), (.498, y, .273), .023, .018)
        a.bar('rb_birch', (.043, y+s*.022, .013), (.348, y+s*.022, .207), .029, .029)
        truss(a, SUN, (.0, s*.226, 0), (.225, s*.226, .144), (-.038, 0, .062), .008, 6)
        pulley(k, (-.23, s*.206, .244), s, .054, BK)
        k.box(CY, .117, s*.281, .137, .037, .039, .141)
    a.bar(SM, (.026, 0, -.047), (.505, 0, .266), .368, .007)
    shaft(a, .446, .347, .191, .047, 'rb_amber')
    shaft(a, .373, .278, .184, .016, WH)
    shaft(a, .419, .369, .214, .011, CF)
    shaft(k, -.294, .242, .212, .014, SH)
    k.box(BK, -.328, 0, .169, .016, .364, .054)
    shaft(a, .063, -.011, .184)
    for s in SIDES:
        a.cyl('rb_lime', (.063, s*.119, -.011), (.063, s*.158, -.011), .03, 16)
    rolls(a, BK, .235, .20, .312, 2, .028, .071)
    # Dark belt lanes leave a narrow clear window down the middle of the bed.
    a.bar(PC, (.018, 0, -.041), (.481, 0, .257), .35, .004)
    for s in SIDES:
        a.bar(JET, (.015, s*.111, -.036), (.489, s*.111, .27), .092, .007)
        a.bar(OR, (.007, s*.163, -.034), (.485, s*.163, .273), .018, .009)
        a.bar(GR, (.009, s*.158, -.025), (.485, s*.158, .28), .004)
        a.bar(BK, (.012, s*.07, -.029), (.489, s*.07, .277), .011)
        # Squared motor mounts, lower shoe, tensioner, belt and output block.
        y = s*.208
        plate(a, OR, [(.381, .23), (.531, .262), (.506, .327), (.471, .377), (.412, .373), (.365, .283)], y, .008)
        slotted(a, AL, (.274, y, .155), (.512, y, .275), Z, .039, .007, 5, .006)
        drive(a, (.359, .211), (.478, .256), s*.219, .026, .039, RD)
        motor(a, (.359, y, .211), -s*Y, .091)
        motor(a, (.488, s*.232, .209), -s*Y, .094, .024)
        a.bar(SH, (.485, y, .205), (.49, y, .269), .02)
        a.cyl('motor', (.318, s*.233, .168), (.412, s*.233, .229), .028, 16)
        a.cyl(SH, (.328, s*.233, .176), (.402, s*.233, .224), .029, 16)
        drive(a, (.425, .36), (.446, .347), s*.218, .013, .036)
        ring(a, OR, (.446, s*.232, .347), X, Z, .043, .036, .008)
        fasteners(a, [(.446+.029*np.cos(t), s*.232, .347+.029*np.sin(t))
                    for t in np.arange(6)*np.pi/3], s*Y, .003, AL)
        a.bar('rb_birch', (.042, y, .057), (.27, y, .207), .029, .026)
        a.bar(INK, (.067, y, .087), (.247, y, .203), .019, .004)
        a.bar(BK, (.049, y, .035), (.271, y, .181), .026, .009)
        truss(a, SUN, (-.026, s*.215, -.017), (.172, s*.215, .12), (-.013, 0, .058), .008, 5)
        truss(a, SUN, (.001, s*.24, .002), (.185, s*.24, .133), (-.032, 0, .047), .006, 6)
        line(a, AL, [(.029, y, .022), (.091, y, .091), (.402, y, .297)], .008)
        fasteners(a, [(.082+j*.055, s*.223, .083+j*.036) for j in range(4)], s*Y, .0045, BK)
        a.bar('led_mint', (.315, s*.263, .143), (.315, s*.263, .211), .012, .015)
        a.bar(GN, (.315, s*.248, .145), (.315, s*.248, .218), .021, .021)
        a.bar(BK, (.319, s*.235, .148), (.311, s*.192, .184), .025)
        for j, m in enumerate((GN, BK, BK, RD)):
            cable(a, m, [(.469, y, .218), (.363, y, .139-.008*j), (.275, y, .123-.01*j),
                    (.204, s*(.178+.009*j), .054), (.078, y, -.001), (.013, y, .011)], .0035)
        # Stacked flanges and a yellow timing pulley at the chassis pivot.
        p = np.array([-.23, s*.245, .244])
        k.cyl(BK, p-s*.061*Y, p+s*.019*Y, .053, 16)
        ring(k, SH, p+.02*s*Y, X, Z, .052, .046, .005)
        ring(k, SUN, p+.024*s*Y, X, Z, .046, .037, .005)
        ring(k, SUN, p-.057*s*Y, X, Z, .057, .042, .006)
        ring(k, GR, p+.024*s*Y, X, Z, .027, .014, .009, 24, True)
        fasteners(k, [p+.024*s*Y+X*.031*np.cos(t)+Z*.031*np.sin(t)
                    for t in np.arange(8)*np.pi/4], s*Y, .0038, AL)
        k.cyl(SH, p, p+.035*s*Y, .012)
        k.bar(BK, (-.226, y, .169), (-.229, y, .246), .029, .037)
        truss(k, SUN, (-.218, s*.273, .227), (-.111, s*.273, .169), (.016, 0, .046), .007, 4)
        drive(k, (-.218, .218), (-.116, .177), s*.195, .032, .021)
        k.bar('rb_lime', (-.306, s*.183, .166), (-.287, s*.183, .26), .012)
        k.bar(BK, (-.291, s*.188, .231), (-.236, s*.188, .24), .014)
        pulley(k, (-.291, s*.186, .241), s, .018, AL)
        motor(k, (-.098, s*.227, .181), -s*Y, .08)
        # Blue enclosures, terminal covers and controller harness.
        k.box('rb_cobalt', .115, s*.283, .162, .029, .041, .095)
        k.box(BL, .115, s*.305, .176, .04, .004, .067)
        k.box(CY, .115, s*.287, .259, .041, .04, .017)
        k.box(BK, .115, s*.287, .276, .024, .024, .009)
        fasteners(k, [(.115, s*.308, z) for z in (.184, .23)], s*Y)
        k.box(GN, .015, s*.198, .148, .122, .062, .043)
        k.box(BK, .021, s*.232, .157, .046, .029, .019)
        k.box(BK, .221, s*.24, .202, .117, .113, .008)
        for j in range(6):
            k.box(SH, -.023+.014*j, s*.216, .191, .005, .023, .005)
        for j, m in enumerate((BK, GN, BK, INK, RD, GN, 'wire_yellow', CF, GR, BK)):
            dy = r.rng.uniform(-.03, .03)
            cable(k, m, [(-.143, s*(.221+dy), .171), (-.079, s*(.26+dy), .163+r.rng.uniform(.004, .05)),
                       (-.02, s*(.25+dy), .207+r.rng.uniform(0, .028)), (.056, s*(.234+dy), .2),
                       (.145, s*.179, .151)], .0038, Z)
        cable(k, WH, [(-.185, y, .194), (-.159, s*.296, .151), (-.042, s*.29, .193), (.061, s*.29, .163)], .003)
    a.bar('rb_birch', (.429, 0, .392), (.484, 0, .355), .31, .008)
    shaft(a, .399, .382, .207, .012, BK)
    shaft(a, .44, .329, .23, .008, AL)
    shaft(a, .521, .217, .216, .009)
    shaft(a, .552, .148, .174, .012, CF)
    shaft(a, .559, .148, .163, .005, 'led_lilac')
    for s in SIDES:
        a.bar(CF, (.552, s*.17, .148), (.52, s*.17, .216), .018)
    shaft(a, .521, .217, .162, .048, 'rb_amber')
    for s in SIDES:
        a.bar(OR, (.481, s*.199, .282), (.521, s*.199, .217), .017, .041)
        a.bar(GR, (.444, s*.199, .231), (.518, s*.199, .215), .021)
        a.bar(BK, (.457, s*.224, .186), (.521, s*.224, .217), .019)
        a.bar(SH, (.366, s*.247, .235), (.469, s*.247, .277), .014)
        pulley(a, (.521, s*.168, .217), s, .043, RD)
        pulley(a, (.446, s*.168, .347), s, .043, RD)
        drive(a, (.478, .256), (.521, .217), s*.215, .031, .029, CF)
        a.bar(CF, (.53, s*.176, .212), (.449, s*.176, .347), .01)
        a.bar(GR, (.213, s*.198, .117), (.327, s*.198, .204), .021)
        a.bar('led_amber' if s<0 else 'led_mint', (.282, s*.253, .157), (.337, s*.253, .198), .009)
        a.bar('rb_birch', (.068, s*.236, .088), (.28, s*.236, .228), .024, .018)
        a.bar(INK, (.073, s*.237, .1), (.283, s*.237, .237), .016, .006)
        a.bar(GR, (.042, s*.221, .033), (.084, s*.232, .104), .009)
        a.bar(AL, (.241, s*.201, .167), (.253, s*.234, .216), .011)
        k.bar(BK, (-.194, s*.241, .157), (-.103, s*.249, .172), .013)
        k.box(GR, .24, s*.225, .209, .081, .094, .006)
        print_blocks(k, r.rng, np.array([.24, s*.219, .216]), X, Y, .067, .072, INK, BK, 2, 1)
    rolls(a, BK, .042, -.039, .192, 5, .029, .025, 1)
    shaft(a, .32, .146, .189, .011, JET)
    shaft(k, -.23, .243, .209, .01)
    rolls(k, BK, -.303, .195, .344, 6, .028, .04, 1)
    # Abstract print at the intake lip.
    for s in SIDES:
        p = np.array([-.337, s*.097, .188])
        marking(k, r.rng, p, -Y, Z, .129, .018, WH, 9)
        marking(k, r.rng, p+.021*Z, -Y, Z, .113, .008, INK, 14)
        k.box(INK, -.337, s*.019, .182, .003, .006, .019)
    k.box(WH, -.337, 0, .187, .004, .012, .012)
    for s in SIDES:
        y = s*.21
        # Open gearbox covers, bolted top roller brackets and the diagonal lift cable.
        ring(k, SUN, (-.23, y, .244), X, Z, .057, .049, .009, 16)
        ring(k, GR, (-.23, y-.028*s, .244), X, Z, .055, .046, .006, 16)
        ring(k, SUN, (-.23, y-.032*s, .244), X, Z, .056, .047, .004, 16)
        k.bar(AL, (-.292, y, .231), (-.21, y, .231), .013)
        k.bar(BK, (-.285, y, .154), (-.292, y, .244), .019)
        k.bar(GR, (.131, y, .174), (.233, y, .163), .011)
        k.bar(AL, (.13, y, .149), (.018, y, .18), .011)
        k.bar(BK, (.17, s*.238, .124), (.233, s*.263, .201), .018)
        for i in range(3):
            cable(k, (BK, RD, GN)[i], [(.186, y, .153), (.16, s*.242, .181), (.143, s*.266, .202+i*.007),
                                   (.124, s*.288, .216)], .0037)
        a.bar(CF, (.398, y, .382), (.478, y, .361), .014)
        a.bar(CF, (.398, y, .382), (.385, y, .302), .014)
        a.bar(OR, (.372, y, .285), (.396, y, .369), .019)
        a.bar(SH, (.378, y, .28), (.327, y, .194), .016)
        ring(a, AL, (.446, s*.239, .347), X, Z, .033, .027, .004)
        a.bar(GR, (.405, y, .289), (.249, y, .163), .019)
        a.bar('rb_birch', (.238, s*.23, .173), (.363, s*.23, .262), .015, .015)
        a.bar(INK, (.089, s*.227, .086), (.26, s*.227, .2), .014, .008)
        a.bar(SH, (.028, s*.219, -.038), (.365, s*.219, .177), .008)
        a.cyl(AL, (.334, s*.224, .163), (.393, s*.224, .134), .006)
        a.cyl(GR, (.393, s*.224, .134), (.491, s*.224, .215), .009)
    k.box(BK, .078, 0, .148, .11, .113, .063)
    k.box(INK, .078, 0, .211, .096, .10, .004)
    k.box(GR, .074, 0, .215, .023, .025, .003)
    lamp(k, np.array([.211, .263, .196]))
    return r



def build(team):
    return BUILDERS[str(team)]().finish()


def pose(team, lift=0., arm=0., intake=0., joints=None):
    """Map joint names to (x,y,z,rx,ry,rz) in metres and radians.
    Positive arm raises the muzzle. HOLD axes and EXIT rays turn with their joints.
    """
    t = str(team)
    if joints is None:
        joints = build(t)['joints']
    if isinstance(joints, list):
        joints = {j['name']:j['loc'] for j in joints}
    vals = dict(lift=lift, arm=arm, intake=intake)
    for key, (lo, hi) in LIMITS[t].items():
        vals[key] = max(lo, min(hi, vals[key]))
    out = {}
    for j, (share, by) in MOTION[t].items():
        x, y, z = joints[j]
        if t == '4476':
            x -= .15*share*vals['lift']  # raked linear guides
        a = float(np.radians(vals.get(by, 0.)))
        out[j] = (x, y, z+share*vals['lift'], 0., a if by=='intake' else -a, 0.)
    return out


def posed(robot, joints):
    """Return base-frame meshes without changing the reusable model."""
    parts = []
    for p in robot['parts']:
        q = joints.get(p.get('joint'))
        if q is not None:
            c, s = np.cos(q[4]), np.sin(q[4])
            R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
            p = dict(p, verts=(np.asarray(p['verts'])@R.T+q[:3]).tolist())
        parts.append(p)
    return parts


def main():
    import cv2
    import robot_kit, field_model
    from y2024.robots24_preview import sheet
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    mats = {**field_model.MATERIALS, **robot_kit.MATERIALS, **MATERIALS}
    cv2.setNumThreads(1)
    rows = []
    show = {'4476':(.32, 10, 0), '8729':(.36, 0, 0), '2056':(0, 12, 0)}
    for t in BUILDERS:
        r = build(t)
        joints = pose(t, *show.get(t, (0, 0, 0)), joints=r['joints'])
        print(t, len(r['parts']), 'parts', sum(len(p['faces']) for p in r['parts']), 'faces')
        if t == '8729':
            r['parts'] += note_parts(HOLD[t])
        row = sheet(posed(r, joints), mats)
        cv2.putText(row, t, (9, 24), cv2.FONT_HERSHEY_DUPLEX, .63, (232, 232, 232), 1, cv2.LINE_AA)
        rows.append(row)
    cv2.imwrite(args.out, np.vstack([np.hstack(rows[i:i+2]) for i in range(0, len(rows), 2)]),
                [cv2.IMWRITE_JPEG_QUALITY, 96])


if __name__=='__main__':
    main()
