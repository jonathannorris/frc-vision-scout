"""2024 Einstein final 1. Metres, +X downrange, +Y left, Z up from carpet.

Joint locations are in the drive frame. Positive arm raises the exit ray.
HOLD and EXIT each store a joint-local point and unit direction (ring axis
or initial velocity). Pass --out out/sheet.jpg for the four-view preview.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from y2024.robots24_parts import (
    AL, GR, BK, CF, WH, INK, SM, RD, OR, BL, GN, YL, SH, X, Y, Z, SIDES, ICE,
    JET, BRUSH, plate, pane, line, cable, lamp, truss, drill, ring, pulley, rolls,
    print_blocks, unit, motor, shaft, drive, fasteners, slotted, strip, marking, note_parts,
)
from y2025.robots25_parts import BELT
from y2024.robots24_einstein_parts import (
    MATERIALS, Machine, wheel, band, SKY, NAVY, ROYAL, WINE, FOAM, RUBBER, UV, SNOW,
)

BUILDERS, MOTION, LIMITS, HOLD, EXIT, INTAKE_SIDE = {}, {}, {}, {}, {}, {}


def machine(team, motion, hold, release, intake_side=180, lift=0., arm=(0., 0.), intake=(0., 0.)):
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


def build(team):
    return BUILDERS[str(team)]().finish()


def pose(team, lift=0., arm=0., intake=0., joints=None):
    """Drive-frame translations and XYZ Euler angles in radians, by joint.

    MOTION stores the fraction of vertical travel and the control input.
    Convert the swinging hooks' tip travel and 4522's linked assemblies here
    so the renderer only has to parent each joint to the drive base.
    """
    t = str(team)
    if joints is None:
        joints = build(t)['joints']
    if isinstance(joints, list):
        joints = {q['name']:q['loc'] for q in joints}
    vals = dict(lift=lift, arm=arm, intake=intake)
    for key, (lo, hi) in LIMITS[t].items():
        vals[key] = max(lo, min(hi, vals[key]))
    out = {}
    for j, (share, by) in MOTION[t].items():
        x, y, z = joints[j]
        a = float(np.radians(vals.get(by, 0.)))
        if t == '1323' and j == 'hooks':
            # Lift is vertical travel of the tip along its circular trajectory.
            a = -np.arcsin((vals['lift']-.216)/np.hypot(.628, .216))-np.arctan2(.216, .628)
        if t == '4522':
            x -= share*vals['lift']/7
            if j == 'stays':
                a = np.radians(116.)*vals['lift']/.575
            if j == 'feeder':
                # Second hinge at the throat. Unfold the rear finger when
                # the head rolls over to carry the note up to the chain.
                x -= .024*np.cos(a)
                z -= .024*np.sin(a)
                a += np.radians(.82*min(vals['arm'], 0))
            if j in ('loom_lower', 'loom_upper'):
                # The articulated service loop follows the moving head.
                p = np.array([.026, .317])
                q = np.array([.085-vals['lift']/7, .424+vals['lift']])
                v = q-p
                elbow = (p+q)/2+unit([v[1], -v[0]])*np.sqrt(.352**2-v@v/4)
                root, tip = (p, elbow) if j == 'loom_lower' else (elbow, q)
                x, z = root
                a = np.arctan2(tip[1]-root[1], tip[0]-root[0])
        out[j] = (float(x), y, float(z)+share*vals['lift'], 0., float(-a), 0.)
    return out


def posed(robot, joints):
    """Apply the single-axis poses to the joint meshes, keeping the model reusable."""
    parts = []
    for p in robot['parts']:
        q = joints.get(p.get('joint'))
        if q is not None:
            c, s = np.cos(q[4]), np.sin(q[4])
            R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
            p = dict(p, verts=(np.asarray(p['verts'])@R.T+q[:3]).tolist())
        parts.append(p)
    return parts


# 294 faces out through the illuminated H. The blue X is aft.
@machine('294', dict(head=(0, 'arm')), ('head', (-.075, 0, -.044), pitch(116)),
         ('head', (.164, 0, .073), pitch(26)), arm=(-6., 16.))
def r294():
    r = Machine('294', .708)
    k = r.base
    a = r.joint('head', (.005, 0, .478))
    k.extrude('rb_cream', [(x, y, .196) for x, y in [(-.351, -.125), (-.306, -.184), (-.01, -.184), (-.01, .184), (-.306, .184), (-.351, .125)]], .012*Z)
    k.box('rb_birch', -.176, 0, .185, .338, .366, .011)
    k.box(ROYAL, .273, 0, .163, .15, .432, .013)
    rolls(k, BK, -.309, .153, .395, 4, .029, .043, 2)
    shaft(k, -.333, .167, .273, .009, AL)
    k.extrude('rb_cream', [(x, y, .208) for x, y in [(-.303, -.097), (-.255, -.17), (-.02, -.17), (-.02, .17), (-.255, .17), (-.303, .097)]], .009*Z)
    fasteners(k, [(-.305, y, .208) for y in (-.157, -.095, .095, .157)], Z, .004)
    fasteners(k, [(-.24, y, .217) for y in (-.142, .142)], Z, .004)
    shaft(k, -.068, .283, .213, .009, BK)
    k.bar(CF, (-.077, 0, .218), (.053, 0, .372), .315, .008)
    for y in (-.154, -.083, .083, .154):
        wheel(k, (-.068, y, .283), .035, .042, BK)
        k.bar(BELT, (-.092, y, .26), (.051, y, .406), .021, .005)
        cable(k, OR, [(.021, y, .239), (-.04, y, .28), (-.045, y, .314), (-.012, y, .37), (.032, y, .408)], .006)
    shaft(k, -.025, .345, .213, .013, 'rb_amber')
    k.bar(ROYAL, (-.21, -.248, .283), (-.21, .248, .283), .011, .019)
    k.box(NAVY, -.246, .212, .209, .056, .055, .051)
    k.cyl(JET, (-.274, .212, .236), (-.294, .212, .236), .022, 14)
    a.bar(CF, (.108, 0, -.009), (.003, 0, .057), .406, .009)
    a.bar(AL, (-.109, 0, -.099), (.101, 0, -.015), .371, .006)
    shaft(a, .087, .116, .076, .042, OR)
    for s in SIDES:
        y = .242*s
        k.bar(AL, (-.335, y, .172), (.313, y, .172), .03, .028)
        k.bar(BRUSH, (-.269, y, .175), (-.043, y, .506), .033, .034)
        k.bar(AL, (.185, y, .183), (.022, y, .522), .034, .049)
        k.bar(AL, (.092, y, .177), (.083, y, .595), .024, .027)
        plate(k, GR, [(-.239, .185), (-.033, .494), (.057, .493), (.171, .194), (.059, .155)], y-.017*s, .008)
        plate(k, AL, [(-.16, .23), (-.033, .473), (.028, .47), (.093, .22)], y+.018*s)
        slotted(k, CF, (-.167, y+s*.024, .193), (.121, y+s*.024, .193), Z, .056, count=3)
        fasteners(k, [(x, y+s*.028, z) for x, z in [(-.189, .213), (-.116, .33), (-.056, .421), (.096, .212), (.044, .33)]], s*Y)
        pulley(k, (.005, y, .478), s, .049, OR if s < 0 else BL)
        k.bar(AL, (-.32, s*.32, .17), (-.155, y, .217), .015, .016)
        k.bar(AL, (-.255, s*.321, .159), (.037, y, .24), .012, .016)
        k.bar(BK, (-.008, y+s*.022, .302), (.073, y+s*.022, .205), .032, .038)
        motor(k, (.059, y+s*.025, .31), s*Y, .047, .038)
        for m, dz in ((BK, 0), (BK, .009), (OR, .014), (RD, .019)):
            cable(k, m, [(.065, y+s*.043, .316), (.117, y+s*.049, .303+dz), (.154, y+s*.041, .217+dz),
                       (.02, y+s*.029, .201+dz), (-.083, y+s*.021, .251+dz)], .0035)
        fasteners(k, [(-.257+.028*i, s*.243, .187) for i in range(6)], Z)
        # A diagonal ribbon laid on the sloped rectangular frame.
        d = unit([.226, 0, .331])
        band(k, SKY, (-.208, y, .283), (-.092, -y, .456), np.cross(Y, d), .046, .012)
        k.bar(AL, (-.34, s*.337, .135), (.32, s*.337, .14), .023, .019)
        k.bar(SH, (-.332, s*.257, .17), (-.332, s*.338, .17), .018)
        for x in [-.243, -.191, -.112, .186, .227, .281]:
            fasteners(k, [(x, s*.336, .15)], Z)
        y = s*.22
        k.bar(ROYAL, (.17, y, .191), (.096, y, .322), .024, .026)
        line(k, NAVY, [(.24, y, .186), (.132, y, .316), (.129, y, .608)], .034)
        for p, q in [((.257, y, .194), (.151, y, .32)), ((.151, y, .32), (.148, y, .602))]:
            k.bar(UV, p, q, .023, .015)
            strip(k, p, q, X, ICE, .019, .013)
        # Folded orange feed guide, external chain and lower accelerator wheels.
        cable(k, OR, [(.31, y*.8, .184), (.296, y*.87, .256), (.236, y*.87, .34), (.152, y*.83, .382), (.084, y*.85, .425)], .009)
        drive(k, (.292, .219), (.22, .313), s*.198, .035, .027)
        truss(k, AL, (.307, s*.208, .212), (.197, s*.208, .34), (.067, 0, .018), .011, 3, .007)
        motor(k, (.077, y, .247), s*Y, .075, .04)
        for i, m in enumerate((BK, OR, RD, BK)):
            cable(k, m, [(.09, s*(.27+i*.008), .24), (.16, s*(.278+i*.009), .197), (.22, s*.27, .154), (.22, s*.12, .13)], .0034, Z)
        # Trunnions, toothed sector drive, belt covers.
        plate(a, ROYAL, [(-.118, -.024), (.057, -.061), (.13, .044), (.083, .146), (-.073, .137)], s*.213, .008)
        slotted(a, BL, (-.076, s*.225, .113), (.077, s*.225, .119), Z, .038, count=3)
        drive(a, (-.041, .084), (.086, .118), s*.229, .031, .037)
        fasteners(a, [(x, s*.22, z) for x, z in [(-.091, .034), (.067, -.019), (.083, .075), (-.05, .124)]], s*Y)
        if s < 0:
            slotted(k, OR, (.103, -.285, .239), (-.047, -.285, .509), X, .054, .022, 4)
            drive(k, (.109, .245), (-.04, .495), -.303, .021, .037, OR)
            lamp(k, np.array([.014, -.318, .34]))
        else:
            plate(k, OR, [(-.09, .47), (.122, .456), (.122, .564), (-.09, .541)], .267, .009)
            fasteners(k, [(x, .272, z) for x in np.arange(-.073, .117, .031) for z in (.48, .527)], Y, .003)
    for x, z in ((.292, .219), (.22, .313)):
        rolls(k, RUBBER, x, z, .373, 4, .045, .079, 3)
        shaft(k, x, z, .047, .046, OR)
        for s in SIDES:
            k.cyl('rb_amber', (x, s*.079, z), (x, s*.135, z), .048, 16)
            for d in (.083, .132):
                ring(k, BK, (x, s*d, z), X, Z, .049, .046, .005)
            k.bar(BELT, (x+.036, s*.064, z+.019), (x+.033, s*.064, z+.04), .022, .006)
            ring(k, OR, (x, s*.142, z), X, Z, .048, .029, .006)
            fasteners(k, [(x, s*.212, z)], s*Y, .011, AL)
    k.bar(SKY, (-.208, -.25, .283), (-.208, .25, .283), .02, .02)
    shaft(k, .17, .368, .199, .009, OR)
    k.bar(NAVY, (.126, -.233, .545), (.126, .233, .545), .028, .046)
    k.bar(UV, (.144, -.2, .55), (.144, .2, .55), .014, .023)
    # Punched cross box and clear polycarbonate return above it.
    k.box(NAVY, -.087, 0, .458, .061, .521, .019)
    k.box(CF, -.083, 0, .526, .061, .52, .009)
    k.box(NAVY, -.065, 0, .473, .018, .516, .056)
    for i in range(20):
        y = (i-9.5)*.026
        for j in range(2):
            drill(k, ROYAL, (-.114, y, .486+.026*j), Y, Z, .026, .026, .0047, .005)
            if i%3 == 1:
                fasteners(k, [(-.117, y, .486+.026*j)], -X, .004, AL)
    pane(k, [(-.11, -.254, .532), (-.11, .254, .532), (-.081, .236, .674), (-.081, -.236, .674)])
    u = unit([.029, 0, .142])
    for y, z, w, h in [(-.148, .652, .16, .021), (-.153, .623, .119, .015), (.125, .598, .111, .022), (.185, .55, .115, .016), (-.153, .566, .151, .017)]:
        marking(k, r.rng, np.array([-.116+(z-.532)*.204, y, z]), -Y, u, w, h, WH, 9)
    k.box(BK, -.12, -.027, .567, .037, .07, .038)
    k.cyl(JET, (-.14, -.027, .587), (-.153, -.027, .587), .015, 14)
    for s in SIDES:
        for m, j in ((BK, 0), (OR, 1), (BK, 2), (BK, 3)):
            cable(a, m, [(-.058, -.041*s, .112), (-.085, s*.063, .13+j*.004),
                       (-.076, s*.124, .153+j*.004), (-.041, s*.187, .119+j*.005),
                       (.013, s*.211, .087)], .0034, Z)
        band(a, BL, (.158, s*.213, -.022), (.089, s*.213, .064), Y, .044, .012)
        drive(a, (.158, -.022), (.113, .055), s*.201, .021, .021)
        ring(k, GR, (.018, s*.319, .335), X, Z, .028, .017, .006)
        k.bar(WH, (-.281, s*.235, .177), (-.254, s*.235, .22), .014, .006)
        k.bar(AL, (-.306, s*.31, .168), (-.268, s*.251, .184), .014)
        k.bar(GR, (.241, s*.216, .176), (.303, s*.165, .166), .013, .016)
        k.box(BK, .207, s*.265, .194, .038, .075, .034)
        k.box(NAVY, .204, s*.265, .227, .039, .076, .008)
        fasteners(k, [(.204, s*.286, .235), (.204, s*.241, .235)], Z)
        for z in (.255, .311, .361, .413):
            q = np.array([-.277+(z-.175)*.685, s*.242, z])
            k.cyl(GR, q-.01*X, q-.016*X, .004)
    for x, z in ((.087, .116), (.158, -.022), (-.04, .084)):
        shaft(a, x, z, .219)
        for s in SIDES:
            wheel(a, (x, s*.137, z), .057, .095)
    shaft(a, -.04, .084, .078, .047, OR)
    for s in SIDES:
        motor(a, (.086, s*.086, .118), -s*Y, .08)
    return r


# 1323 faces the tall end with the two short red light strips.
@machine('1323', dict(shooter=(0, 'arm'), hooks=(0, 'lift')),
         ('shooter', (-.137, 0, -.04), pitch(107)), ('shooter', (.267, 0, .083), pitch(17)),
         lift=.66, arm=(-9., 23.))
def r1323():
    r = Machine('1323', .698)
    k = r.base
    a = r.joint('shooter', (.003, 0, .337))
    c = r.joint('hooks', (.277, 0, .451))
    k.box(BK, .022, 0, .173, .616, .616, .012)
    for x, z in ((-.331, .198), (-.254, .22)):
        rolls(k, BK, x, z, .48, 7, .034, .044, 2)
    shaft(k, .261, .292, .309, .013, CF)
    shaft(k, .259, .411, .31, .015, BK)
    for s in SIDES:
        y = s*.289
        k.bar(BK, (.265, y, .16), (.265, y, .501), .039, .041)
        slotted(k, CF, (.26, y, .201), (.25, y, .489), X, .062, count=5)
        truss(k, BK, (.237, y, .194), (.056, y, .315), (.035, 0, .093), .015, 4)
        k.bar(CF, (-.299, y, .176), (.267, y, .192), .049, .036)
        k.bar(BK, (.03, y, .198), (.003, y, .338), .043, .035)
        plate(k, NAVY, [(-.069, .205), (.063, .202), (.025, .361), (-.032, .368)], s*.256, .008)
        pulley(k, (.003, s*.261, .337), s, .052)
        motor(k, (.003, s*.249, .337), -s*Y)
        plate(k, BK, [(-.337, .18), (-.312, .305), (-.235, .29), (-.163, .179)], s*.25, .011)
        drive(k, (-.322, .201), (-.252, .226), s*.267, .028, .031)
        pulley(k, (-.283, s*.298, .239), s, .035, ROYAL)
        k.bar(BK, (.267, y, .474), (.267, .156*s, .474), .055, .032)
        strip(k, (.297, y, .478), (.297, .163*s, .478), X, 'led_hotred', .012, .014)
        k.bar(NAVY, (.247, y, .492), (.129, y, .45), .039, .027)
        strip(k, (.26, s*.311, .481), (.113, s*.311, .435), s*Y, ICE, .009, .014)
        for i, m in enumerate((BK, BK, RD, BK, BL)):
            cable(k, m, [(.315, s*(.291+i*.009), .145), (.3, s*(.27+i*.009), .245),
                       (.277, s*(.269+i*.007), .41), (.206, y, .452-i*.005)], .0033)
        # Lower black belt and linkage, stationary pivot, gearbox.
        drive(k, (-.264, .248), (.069, .257), s*.25, .035, .042)
        drive(k, (.052, .253), (.235, .408), s*.232, .024, .04)
        motor(k, (.183, s*.234, .228), -s*Y)
        fasteners(k, [(.274, s*.312, z) for z in (.201, .254, .366, .453, .493)], s*Y)
        # Waterjet fingers, rooted at the high end, with the tips folded aft.
        y = s*.32
        truss(c, ROYAL, (0, y, 0), (.495, y, .155), (-.016, 0, .055), .011, 11, .008)
        slotted(c, ROYAL, (.217, y, .069), (.35, y, .109), Z, .047, .008, 5, .01)
        line(c, NAVY, [(0, y, .029), (.33, y, .134), (.528, y, .191)], .011, .015)
        plate(c, ROYAL, [(.467, .115), (.568, .17), (.628, .216), (.552, .205), (.482, .178)], y, .011)
        plate(c, ROYAL, [(.55, .196), (.614, .21), (.535, .236)], y, .011)
        band(c, CF, (.028, y-.01*s, 0), (.513, y-.01*s, .157), Y, .018, .006)
        fasteners(c, [(x, y+s*.006, z) for x, z in [(0, 0), (.16, .05), (.288, .089), (.49, .152), (.545, .184)]], s*Y)
        # Inner trusses and side drives of the tilting launcher.
        y = s*.238
        truss(a, NAVY, (-.304, y, .017), (.217, y, .143), (-.011, 0, .058), .012, 9, .008)
        band(a, ROYAL, (-.297, y, .043), (.215, y, .17), Y, .012, .012)
        truss(a, ROYAL, (-.305, y, -.065), (.247, y, .103), (-.012, 0, .035), .009, 8, .009)
        drive(a, (-.21, .003), (-.052, .061), s*.226, .04, .036)
        drive(a, (.049, .093), (.193, .135), s*.224, .032, .035)
        for x, z in ((-.248, .013), (-.101, .05), (.042, .084), (.171, .11)):
            a.cyl(BK, (x, y, z), (x, y+s*.023, z), .029, 14)
            fasteners(a, [(x, y+s*.023, z)], s*Y, .005)
    # Reflect the folded finger blanks end for end about their pivot.
    for vs in c.v.values():
        for v in vs:
            v[0], v[2] = -v[0], -v[2]
    for s in SIDES:
        y = s*.32
        c.bar(ROYAL, (0, y, 0), (-.536, y, -.165), .024, .016)
        strip(c, (-.043, y+s*.011, -.007), (-.191, y+s*.011, -.056), s*Y, ICE, .009, .013)
        c.bar(ROYAL, (-.536, y, -.184), (-.604, y, -.207), .024, .018)
        band(c, ROYAL, (-.582, y, -.194), (-.523, y, -.134), Y, .02, .013)
        k.bar(NAVY, (.302, s*.302, .18), (.302, s*.302, .47), .014)
        for i in range(9):
            p = np.array([.309, s*(.17+.015*i), .478])
            k.cyl('led_hotred', p, p+.003*X, .005, 10)
        c.bar(NAVY, (-.02, y, -.019), (-.57, y, -.192), .019, .009)
        pulley(k, (.276, s*.303, .45), s, .034, CF)
        cable(c, BK, [(-.03, y, .013), (-.319, y, -.081), (-.491, y, -.151), (-.58, y, -.18)], .004)
        drive(k, (.238, .208), (.127, .26), s*.269, .028, .032)
        truss(k, CF, (.303, s*.281, .189), (.303, s*.281, .411), (.036, 0, 0), .008, 6, .009)
        for dz in (0, .011, .018):
            cable(k, BK, [(.291, s*.249, .167+dz), (.322, s*.209, .176+dz), (.334, s*.162, .173+dz), (.32, s*.095, .213+dz), (.3, s*.035, .192+dz)], .004, Z)
        # Gearbox, standoff and wiring to the encoder between the arms.
        k.bar(NAVY, (-.278, s*.305, .172), (.184, s*.305, .183), .024, .014)
        truss(k, CF, (-.203, s*.29, .211), (.014, s*.29, .281), (-.02, 0, .044), .009, 5, .008)
        for i, m in enumerate((BK, RD, BK, BL)):
            cable(k, m, [(-.215, s*.264, .178), (-.177, s*.286, .229+.007*i),
                       (-.038, s*.298, .211+.007*i), (.048, s*.287, .251+.008*i), (.092, s*.25, .207)], .003)
        ring(k, NAVY, (.057, s*.277, .253), X, Z, .042, .029, .005)
        fasteners(k, [(x, s*.316, .187) for x in np.linspace(-.239, .196, 8)], s*Y, .003)
        c.bar(BK, (-.328, .18*s, .009), (-.433, .158*s, -.023), .014)
        c.bar(CF, (-.342, s*.11, .031), (-.096, s*.11, .081), .016, .011)
        c.bar(BELT, (-.424, s*.142, -.008), (-.308, s*.143, .03), .023, .005)
        k.box(CF, .27, y, .208, .044, .044, .102)
        k.box(GR, .295, y, .209, .003, .011, .079)
        # Narrow central yoke and double roller rise with the climber.
        truss(c, BK, (-.087, s*.037, .045), (-.514, s*.037, -.012), (-.007, 0, .048), .011, 6, .012)
        drive(c, (-.327, .012), (-.522, -.024), s*.055, .016, .026)
        plate(c, CF, [(-.551, -.064), (-.421, -.077), (-.46, .013), (-.542, .021)], s*.159, .009)
    for x, z in [(-.519, -.021), (-.466, -.063)]:
        shaft(c, x, z, .163, .023, BK)
        for y in [-.148, -.105, .105, .148]:
            ring(c, CF, (x, y, z), X, Z, .024, .019, .005)
    c.bar(BK, (-.088, 0, .062), (-.327, 0, .012), .382, .027)
    c.bar(CF, (-.087, 0, .079), (-.323, 0, .029), .361, .012)
    print_blocks(c, r.rng, np.array([-.26, 0, .05]), Y, -unit([1, 0, .241]), .262, .044, INK, GR, 1, 3)
    shaft(c, -.09, .061, .309, .012, CF)
    for s in SIDES:
        band(c, CF, (-.084, s*.19, .056), (-.324, s*.19, .014), Y, .061, .009)
        line(c, BK, [(-.002, s*.318, 0), (-.087, s*.28, .061), (-.096, s*.18, .061)], .016)
    c.bar(CF, (-.52, 0, -.04), (-.45, 0, -.061), .308, .014)
    marking(c, r.rng, np.array([-.495, .063, -.041]), Y, -unit([1, 0, -.3]), .136, .013, INK)
    k.bar(BK, (.298, -.316, .459), (.298, .316, .459), .018, .019)
    k.bar(BK, (.281, -.299, .377), (.281, .299, .377), .025, .025)
    k.box(BK, .274, 0, .409, .027, .24, .042)
    marking(k, r.rng, np.array([.29, 0, .434]), Y, Z, .105, .014, WH, 9)
    marking(k, r.rng, np.array([.29, 0, .418]), Y, Z, .144, .009, INK, 16)
    rolls(k, BK, .252, .264, .476, 4, .047, .099, 3)
    for x, z, rad, num in [(-.253, -.025, .035, 5), (-.127, .017, .036, 5), (.042, .09, .047, 4), (.178, .128, .05, 4), (.22, .003, .05, 4)]:
        shaft(a, x, z, .251)
        for y in np.linspace(-.172, .172, num):
            wheel(a, (x, y, z), rad, .065, RUBBER)
    a.bar(CF, (-.24, 0, -.119), (.172, 0, .002), .409, .011)
    a.bar(JET, (-.205, 0, .034), (.115, 0, .14), .393, .008)
    u = unit([.32, 0, .106])
    marking(a, r.rng, np.array([-.031, 0, .099]), Y, -u, .159, .016, WH, 13)
    print_blocks(a, r.rng, np.array([-.098, 0, .075]), Y, -u, .264, .052, INK, GR, 2, 2)
    # Short central black overrun roller and fork.
    for s in SIDES:
        plate(a, CF, [(-.219, .009), (-.118, .052), (-.081, .09), (-.179, .102)], .147*s, .006)
        drive(a, (-.173, .065), (-.12, .026), s*.155, .023, .02)
    for x, z in [(-.173, .065), (-.123, .081)]:
        shaft(a, x, z, .153, .024, BK)
    lamp(k, np.array([.304, -.224, .201]))
    return r


def radial(k, p, outline, m):
    """Printed web with shallow scallops on the three cross ties."""
    points = [np.array([x, p[1], z]) for x, z in outline]
    for a, b in zip(points, points[1:]+points[:1]):
        band(k, m, a, b, Y, .009, .009)
        for frac in (.27, .53, .78):
            l = p+(a-p)*frac
            r = p+(b-p)*frac
            mid = .45*(l+r)+.1*p
            for q in (l, r):
                band(k, m, q, mid, Y, .005, .006)
        band(k, m, p, b, Y, .005, .007)
        k.cyl(m, b-.006*Y, b+.006*Y, .011, 12)
        k.cyl(SH, b-.007*Y, b+.007*Y, .004)
    ring(k, m, p, X, Z, .027, .012, .016)


# 254 faces along the illuminated rails, away from the black double doors.
@machine('254', dict(drum=(0, 'arm')), ('drum', (-.012, 0, 0), pitch(111)),
         ('drum', (.226, 0, .087), pitch(21)), intake_side=0, arm=(-18., 50.))
def r254():
    r = Machine('254', .706)
    k = r.base
    a = r.joint('drum', (.036, 0, .447))
    k.box(BK, -.005, 0, .203, .667, .64, .01)
    k.box(CF, .199, 0, .214, .246, .46, .006)
    rolls(k, RUBBER, .327, .186, .458, 7, .033, .053, 2)
    rolls(k, BK, .246, .228, .425, 6, .031, .047)
    for y in np.linspace(-.196, .196, 6):
        k.bar(BELT, (.23, y, .255), (-.065, y, .228), .023, .005)
    # Folded black enclosure at the trailing edge. Side openings between
    # the upper panel and the slim vertical guides are left clear.
    k.box(BK, -.298, 0, .157, .038, .537, .219)
    k.box(JET, -.32, 0, .184, .007, .48, .188)
    k.box(CF, -.292, .017, .371, .024, .417, .243)
    k.box('rb_graphite', -.306, .017, .394, .006, .405, .202)
    k.box(CF, -.311, .123, .398, .004, .014, .195)
    k.box(CF, -.311, .115, .395, .004, .009, .192)
    k.box('rb_graphite', -.311, -.145, .395, .004, .026, .182)
    for y in (-.234, .234):
        k.bar(CF, (-.333, y, .204), (-.333, y, .348), .014, .008)
        k.box(BK, -.324, y, .428, .021, .015, .118)
        k.bar(GR, (-.341, y, .417), (-.341, y, .546), .006, .005)
        for z in (.194, .283, .356, .442, .531, .592, .618):
            fasteners(k, [(-.346, y, z)], -X, .003)
        k.box(CF, -.297, y, .618, .069, .035, .018)
    k.bar(CF, (-.334, -.246, .196), (-.334, .246, .196), .011, .008)
    k.box(BK, -.317, 0, .573, .017, .404, .021)
    k.box(BK, -.334, 0, .385, .013, .524, .01)
    k.box(GR, -.336, 0, .383, .006, .468, .003)
    k.box(OR, -.302, -.212, .634, .035, .043, .009)
    k.box(OR, -.302, .212, .634, .035, .043, .009)
    k.box(JET, -.31, .032, .48, .006, .052, .069)
    k.box(BK, -.323, 0, .362, .026, .61, .022)
    k.box(BK, -.3, 0, .598, .042, .637, .042)
    shaft(k, -.313, .637, .311, .014, CF)
    shaft(k, -.326, .617, .305, .008, GR)
    for s in SIDES:
        y = s*.302
        k.bar(NAVY, (-.284, y, .144), (-.284, y, .64), .052, .043)
        k.bar(ROYAL, (-.292, s*.327, .16), (-.292, s*.327, .628), .017, .009)
        k.bar(CF, (-.33, y, .166), (-.33, y, .632), .018, .031)
        k.bar(BK, (-.269, s*.278, .17), (-.269, s*.278, .628), .03)
        truss(k, BK, (-.273, s*.277, .622), (-.084, s*.277, .55), (.009, 0, .053), .011, 4)
        k.cyl(BK, (-.302, s*.236, .37), (-.302, s*.236, .621), .009)
        k.box(CF, -.332, s*.252, .22, .029, .05, .063)
        fasteners(k, [(-.346, y, z) for z in (.206, .318, .397, .525, .611)], -X)
        fasteners(k, [(-.284, s*.33, z) for z in (.184, .267, .336, .455, .604)], s*Y)
        # Low rectangular perimeter and lenses in the extrusion.
        k.box(BK, .034, s*.305, .191, .596, .059, .043)
        k.bar(NAVY, (-.169, y, .245), (.356, y, .245), .036, .037)
        k.bar(ROYAL, (-.165, s*.318, .247), (.347, s*.318, .247), .013, .023)
        for x in (-.143, .153, .328):
            k.bar(CF, (x, s*.332, .136), (x-.024, y, .245), .012)
        k.bar(ICE, (-.142, s*.327, .251), (.307, s*.327, .251), .014, .019)
        strip(k, (-.138, s*.33, .254), (.303, s*.33, .254), s*Y, 'led_mint', .018, .015)
        pulley(k, (.344, s*.304, .238), s, .021, NAVY)
        drive(k, (.253, .222), (.33, .19), s*.253, .024, .022)
        k.bar(BK, (-.207, s*.235, .192), (.023, s*.235, .456), .044, .059)
        truss(k, CF, (.089, s*.263, .233), (.196, s*.263, .242), (-.02, 0, .04), .008, 5, .008)
        for i in range(4):
            cable(k, (BK, BK, BL, RD)[i], [(.296, s*.281, .209), (.241, s*.279, .235+i*.006),
                   (.172, s*.284, .225+i*.006), (.117, s*.258, .257), (.136, s*.253, .288)], .0028)
        k.bar(CF, (.194, s*.247, .22), (.012, s*.247, .452), .037, .042)
        drive(k, (-.153, .256), (.036, .447), s*.254, .032, .074)
        ring(k, CF, (.036, s*.248, .447), X, Z, .093, .071, .022, 16)
        k.cyl(CF, (.036, s*.259, .447), (.036, s*.272, .447), .059, 16)
        ring(k, NAVY, (.036, s*.273, .447), X, Z, .055, .046, .004)
        for i in range(6):
            th = i*np.pi/3
            fasteners(k, [(.036+.04*np.cos(th), s*.272, .447+.04*np.sin(th))], s*Y, .003)
        motor(k, (-.165, s*.237, .254), -s*Y)
        for j, m in enumerate((BK, BL, BK, RD, BK)):
            cable(k, m, [(-.228, s*(.244+j*.009), .187), (-.198, s*(.24+j*.008), .3),
                       (-.151, s*(.26+j*.006), .39), (.015, s*.244, .431+j*.01)], .0035)
        # The lower web is stationary, the pivot and upper sprocket turn inside it.
        radial(k, np.array([-.034, s*.282, .331]),
               [(-.087, .24), (.055, .219), (.18, .227), (.176, .323), (.147, .454), (.018, .414), (-.083, .365)], 'rb_web')
        y = s*.219
        plate(a, BK, [(-.164, -.071), (-.177, .081), (-.117, .166), (.08, .161), (.2, .043), (.205, -.041), (.023, -.092)], y, .009)
        truss(a, CF, (-.149, y, .106), (.154, y, .06), (.019, 0, .05), .011, 5, .01)
        drive(a, (-.112, .122), (.135, .126), s*.231, .036, .057)
        drive(a, (.02, -.056), (.166, -.008), s*.233, .028, .044)
        pulley(a, (0, y, 0), s, .059, NAVY)
        for x, z in ((-.112, .122), (.166, -.008), (.02, -.056)):
            a.cyl(BK, (x, s*.237, z), (x, s*.246, z), .028, 14)
            fasteners(a, [(x, s*.246, z)], s*Y)
        p = np.array([.136, s*.255, .124])
        ring(a, ROYAL, p, X, Z, .064, .056, .009)
        for th in np.arange(6)*np.pi/3:
            q = p+.058*(X*np.cos(th)+Z*np.sin(th))
            band(a, ROYAL, p, q, Y, .006, .007)
        pulley(a, p, s, .017)
        for x, z in ((-.123, .09), (.144, .075), (-.141, -.035), (.155, -.03)):
            fasteners(a, [(x, y+s*.006, z)], s*Y, .005)
    for x, z, rad in [(-.11, .046, .04), (-.052, -.088, .04), (.135, .12, .045), (.164, -.016, .04)]:
        shaft(a, x, z, .243)
        for y in (-.161, -.062, .062, .161):
            wheel(a, (x, y, z), rad, .076)
    shaft(a, .056, .196, .214, .013, CF)
    for s in SIDES:
        wheel(a, (.056, s*.095, .196), .04, .09, OR if s < 0 else 'rb_strap')
        motor(a, (-.086, s*.207, .116), -s*Y)
    # Matte curved return shroud with rolled lips and longitudinal flutes.
    for j in range(4):
        a.arc('rb_graphite', 0, 0, .201, 74, 166, -.236+.118*j, -.119+.118*j, 12)
    for y in (-.237, -.119, 0, .119, .237):
        arc = [(.204*np.cos(t), y, .204*np.sin(t)) for t in np.radians(np.linspace(74, 166, 13))]
        line(a, BK, arc, .009, .01)
    a.bar(BK, (-.2, -.236, .043), (-.2, .236, .043), .029, .041)
    a.bar(CF, (-.19, 0, .047), (-.186, 0, -.059), .448, .02)
    a.bar(CF, (.209, 0, -.048), (.215, 0, .025), .426, .021)
    a.bar('rb_graphite', (.05, 0, .21), (.22, 0, .14), .438, .012)
    for y in (-.219, -.079, .079, .219):
        a.bar(BK, (.05, y, .217), (.22, y, .146), .009)
    for s in SIDES:
        a.bar(BK, (.221, s*.224, .138), (.215, s*.224, -.048), .017, .014)
        ring(a, NAVY, (.13, s*.239, .128), X, Z, .071, .057, .009)
    for s in SIDES:
        a.bar(CF, (.233, s*.214, .135), (.233, s*.214, -.036), .014, .009)
        fasteners(a, [(.241, s*.214, z) for z in (-.023, .038, .119)], X, .004)
        for i in range(4):
            fasteners(a, [(.083+i*.036, s*.203, .205-i*.015)], Z, .0035)
    a.bar(BK, (.219, -.23, .135), (.219, .23, .135), .031, .018)
    a.bar(BK, (.202, -.217, .117), (.202, .217, .117), .034, .023)
    a.bar(BK, (.21, -.216, -.006), (.21, .216, -.006), .02, .072)
    a.bar(BK, (.206, -.219, .038), (.206, .219, .038), .025, .015)
    a.bar(BK, (.19, -.209, .115), (.19, .209, .115), .024, .01)
    return r


# 1690 faces the free end of the flip-up lid. The hinge is aft.
@machine('1690', dict(hood=(0, 'arm')), ('hood', (.195, 0, .003), pitch(92)),
         ('hood', (.486, 0, .013), pitch(2)), arm=(0., 54.))
def r1690():
    r = Machine('1690', .692)
    k = r.base
    # Flush-mounted swerve and battery below the belt tunnel.
    for m, vs in k.v.items():
        if not m.startswith('rb_pad') and m != 'rb_sewn':
            for v in vs:
                if v[2] > .103:
                    v[2] = round(.103+(v[2]-.103)*.46, 5)
    a = r.joint('hood', (-.196, 0, .202))
    k.box(BK, 0, 0, .154, .681, .665, .011)
    k.box(CF, 0, 0, .165, .513, .594, .007)
    # Recessed tray visible with the lid up. Thin edge returns leave
    # clearance for the drive belts on the underside of the closed hood.
    k.box(BK, .035, 0, .169, .416, .381, .004)
    k.box(JET, .045, 0, .173, .275, .316, .002)
    for s in SIDES:
        k.bar(CF, (-.166, s*.174, .174), (.246, s*.174, .174), .013, .005)
        k.bar(CF, (.21*s, -.181, .174), (.21*s, .181, .174), .009, .005)
        for x in np.linspace(-.149, .242, 7):
            fasteners(k, [(x, s*.174, .177)], Z, .0026)
        for y in (.049, .106):
            k.bar(BK, (-.128, s*y, .175), (.233, s*y, .175), .011, .003)
        k.box(CF, .131, s*.137, .175, .076, .031, .002)
        k.box(BK, -.142, s*.136, .174, .036, .07, .008)
        for i in range(3):
            cable(k, (BK, GN, BK)[i], [(-.175, s*.127, .175), (-.169, s*.162, .179+i*.001),
                  (-.139, s*(.197+i*.008), .185), (-.074, s*.222, .18)], .0025, Z)
        for x in (.111, .161):
            fasteners(k, [(x, .136*s, .177)], Z, .0025)
    print_blocks(k, r.rng, np.array([.054, 0, .1755]), Y, -X, .122, .049, CF, GR, 2, 2)
    for s in SIDES:
        k.box(BK, 0, s*.291, .154, .667, .094, .036)
        k.box(JET, 0, s*.291, .19, .664, .094, .006)
        k.bar(CF, (-.312, s*.326, .199), (.315, s*.326, .199), .013, .009)
        for x in (-.261, .261):
            k.box(BK, x, s*.256, .174, .129, .136, .024)
            k.box(CF, x, s*.256, .198, .088, .092, .007)
            fasteners(k, [(x+i*.047, s*.257+j*.051, .199) for i in SIDES for j in SIDES], Z, .003)
        slotted(k, CF, (-.295, .239*s, .187), (.31, .239*s, .187), Z, .047, count=9)
        k.bar(BK, (-.26, .218*s, .171), (-.173, .218*s, .218), .037, .022)
        pulley(k, (-.196, .207*s, .202), s, .04)
        drive(k, (-.196, .202), (-.095, .192), .231*s, .028, .017)
        motor(k, (-.105, .225*s, .194), -s*Y, .062, .023)
        for i, m in enumerate([BK, BK, GN, BK]):
            cable(k, m, [(-.19, .247*s, .201), (-.14, .257*s, .215+.003*i), (-.08, s*(.261+i*.004), .188),
                       (.041, s*(.229+i*.006), .178)], .0028)
        # Short slot cut into each rail for the belt tensioner.
        y = s*.198
        slotted(a, CF, (0, y, 0), (.443, y, .009), Z, .067, .006, 6)
        a.bar(BK, (-.015, y, -.017), (.468, y, -.007), .014, .03)
        a.bar(JET, (-.024, y, .045), (.466, y, .057), .012, .016)
        drive(a, (.189, .005), (.402, .009), s*.21, .021, .026)
        drive(a, (.025, .002), (.189, .005), s*.21, .021, .021)
        plate(a, BK, [(-.03, -.019), (.153, -.028), (.438, -.027), (.466, .009), (.439, .053), (.026, .049)], s*.216, .005)
        fasteners(a, [(x, s*.219, z) for x, z in [(0, 0), (.078, .038), (.238, .035), (.403, .005), (.441, .033)]], s*Y)
        ring(a, CF, (.403, s*.222, .005), X, Z, .025, .012, .006)
        for x in (.137, .28):
            a.box(BK, x, s*.188, .066, .016, .022, .027)
            fasteners(a, [(x, s*.199, .08)], s*Y, .003)
    rolls(k, BK, -.318, .18, .401, 6, .027, .054, 2)
    rolls(k, RUBBER, -.258, .185, .407, 5, .026, .052)
    shaft(k, -.196, .202, .227, .01, CF)
    k.box(BK, .297, 0, .165, .094, .425, .039)
    k.box(CF, .297, 0, .204, .094, .425, .006)
    k.box(BK, -.322, 0, .202, .042, .438, .021)
    k.box(JET, -.299, -.277, .197, .055, .059, .015)
    k.box('led_amber', -.302, -.277, .212, .036, .022, .008)
    # Belt run and paired banks of small rollers underneath the lid.
    for x, z in ((.033, .036), (.199, .037), (.357, .042), (.435, .043), (.408, -.024)):
        shaft(a, x, z, .207, .006, CF)
        for y in (-.156, -.064, .064, .156):
            wheel(a, (x, y, z), .023, .064)
    a.bar(CF, (.02, 0, -.031), (.37, 0, -.024), .378, .006)
    for y in (-.178, .178):
        a.bar(BK, (.019, y, -.031), (.357, y, -.024), .019, .007)
        fasteners(a, [(x, y, -.035+x*.019) for x in (.032, .072, .216, .334)], -Z, .003)
    for y in (-.154, -.084, .084, .154):
        a.bar(BELT, (.03, y, -.035), (.371, y, -.028), .022, .003)
    for y in (-.142, -.066, .066, .142):
        a.bar(BELT, (.043, y, -.026), (.406, y, -.021), .036, .003)
    # Clipped carbon sandwich with roll at the leading edge.
    poly = [(-.03, -.158), (.002, -.196), (.394, -.196), (.465, -.159), (.465, .159), (.394, .196), (.002, .196), (-.03, .158)]
    a.extrude(BK, [(x, y, .064) for x, y in poly], .008*Z)
    a.box(JET, .192, 0, .072, .384, .286, .002)
    shaft(a, .46, .063, .164, .014, BK)
    # Rounded, interrupted light guide. White print shows between the rails.
    pts = []
    for i, (x, y) in enumerate(((.368, -.132), (.368, .132), (.057, .132), (.057, -.132)), start=-1):
        for t in np.linspace(i*np.pi/2, (i+1)*np.pi/2, 7):
            pts.append(np.array([x+.036*np.cos(t), y+.036*np.sin(t), .079]))
    pts = [np.array([.284, -.168, .079])]+pts+[np.array([.135, -.168, .079])]
    for p, q in zip(pts, pts[1:]):
        band(a, 'rb_pale', p, q, Z, .032, .006)
        band(a, SNOW, p, q, Z, .029, .009)
        band(a, 'led_mint', p-.015*unit(np.cross(Z, q-p)), q-.015*unit(np.cross(Z, q-p)), Z, .004, .01)
    for j in range(5):
        x = .114+.054*j
        a.cyl(INK, (x, .085, .075), (x, .085, .076), .016, 12)
        a.cyl(BK, (x, .085, .076), (x, .085, .077), .009, 12)
        marking(a, r.rng, np.array([x, -.016, .075]), -Y, X, .098+.025*(j%3), .017, INK, 8)
        marking(a, r.rng, np.array([x-.016, -.01, .075]), -Y, X, .091, .008, GR, 10)
    for y in (-.194, .194):
        a.bar(BK, (.063, y, .076), (.39, y, .076), .008, .01)
        a.bar(CF, (.415, y, -.02), (.448, y, .051), .017, .01)
    a.box(BK, .337, -.044, .079, .072, .038, .017)
    a.box(CF, .339, -.044, .096, .066, .033, .003)
    for s in SIDES:
        a.bar('led_mint', (.042, s*.197, .06), (.351, s*.197, .06), .008, .008)
    return r


# 4522 faces out of the four foam wheels, above the violet strips.
@machine('4522', dict(stage=(.5, None), carriage=(1, None), launcher=(1, 'arm'), feeder=(1, 'arm'), stays=(0, 'lift'),
                     loom_lower=(0, 'lift'), loom_upper=(0, 'lift')),
         ('feeder', (-.161, 0, -.152), pitch(214)), ('launcher', (.22, 0, .122), pitch(30)),
         arm=(-44., 22.), lift=.575)
def r4522():
    r = Machine('4522', .698)
    k = r.base
    h = r.joint('stage', (0, 0, 0))
    c = r.joint('carriage', (0, 0, 0))
    a = r.joint('launcher', (.008, 0, .528))
    b = r.joint('stays', (-.054, 0, .178))
    feeder = r.joint('feeder', (.008, 0, .528))
    for s in SIDES:
        y = s*.169
        band(feeder, GR, (0, y, 0), (-.151, y, -.144), Y, .029, .008)
        drive(feeder, (0, 0), (-.15, -.147), s*.158, .024, .026)
        wheel(feeder, (-.15, s*.13, -.147), .031, .043, 'rb_amber')
        pulley(feeder, (0, y, 0), s, .022)
    shaft(feeder, -.15, -.147, .18, .008, CF)
    for name, x, z in [('loom_lower', .026, .317), ('loom_upper', .085, .424)]:
        g = r.joint(name, (x, .169, z))
        for y in [-.007, 0, .007]:
            cable(g, BK, [(0, y, 0), (.061, y, .006), (.19, y, .017), (.29, y, .012), (.352, y, 0)], .006)
        for i in range(15):
            p = np.array([.022*i+.02, 0, .018*np.sin((i+1)*np.pi/16)])
            g.cyl(CF, p-.004*X, p+.004*X, .013, 12)
    k.bar(CF, (.026, .169, .31), (.035, .273, .317), .021)
    c.bar(BK, (.085, .169, .424), (.027, .227, .488), .026)
    k.box(BK, -.158, 0, .189, .345, .408, .014)
    rolls(k, BK, -.324, .186, .466, 5, .035, .068, 2)
    rolls(k, RUBBER, -.269, .213, .408, 4, .029, .055, 2)
    k.box(AL, -.331, 0, .165, .015, .589, .013)
    shaft(k, .047, .247, .279, .013, CF)
    for s in SIDES:
        y = s*.279
        k.bar(GR, (-.34, y, .17), (.341, y, .17), .028, .027)
        truss(k, GR, (-.305, y, .191), (.23, y, .191), (.0, 0, .046), .01, 10, .006)
        k.bar(BRUSH, (-.272, y, .183), (-.171, s*.329, .174), .029, .012)
        k.bar(AL, (.15, y, .172), (.302, s*.322, .185), .022, .019)
        k.bar(GR, (.312, s*.334, .169), (.337, s*.201, .178), .028, .017)
        plate(k, GR, [(-.252, .156), (-.079, .329), (-.024, .346), (.128, .191), (.128, .156)], y, .009)
        plate(k, AL, [(-.22, .192), (-.073, .311), (-.021, .204)], y+.008*s)
        drive(k, (-.08, .247), (.046, .219), s*.246, .047, .036)
        motor(k, (.064, s*.24, .218), -s*Y)
        motor(k, (-.139, s*.228, .235), -s*Y, .087, .028)
        # Telescoping rails share a shallow rake. The shoe at the head
        # crosses the three nested channels, then the launcher pivots in it.
        k.bar(AL, (.063, y, .161), (.008, y, .546), .049, .054)
        k.bar('rb_cast', (.086, y+s*.026, .185), (.037, y+s*.026, .531), .011, .008)
        k.bar(SH, (.05, y+s*.026, .201), (.0, y+s*.026, .531), .008, .006)
        h.bar(AL, (.045, s*.246, .204), (-.006, s*.246, .559), .025, .04)
        h.bar(SH, (.067, s*.246, .214), (.018, s*.246, .556), .012)
        c.bar(AL, (.047, s*.22, .225), (-.001, s*.22, .556), .021, .031)
        # Guide shoes bridge the nested offsets throughout the stroke.
        for kit, px, py, pz in ((h, .041, .259, .222), (c, .043, .232, .243),
                            (k, .014, .257, .484), (h, .002, .231, .512)):
            kit.box('rb_cast', px, s*py, pz-.024, .056, .013, .048)
            for dz in (-.014, .014):
                pulley(kit, (px, s*(py-.005), pz+dz), s, .012, BK)
            kit.bar(AL, (px-.029, s*py, pz-.013), (px-.029, s*py, pz+.013), .019, .009)
        c.bar(BK, (.064, s*.218, .227), (.022, s*.218, .525), .011, .01)
        for kit, yo, x, z in [(k, y, .009, .53), (h, .245*s, -.004, .54), (c, .219*s, .046, .247)]:
            pulley(kit, (x, yo, z), s, .025, GR)
            kit.bar(BELT, (x+.017, yo, z), (x+.052, yo, z-.27) if kit != c else (x-.023, yo, z+.26), .009, .004)
        plate(c, GR, [(-.079, .49), (-.011, .436), (.076, .475), (.095, .575), (.017, .614), (-.053, .566)], s*.255, .013)
        ring(c, GR, (.008, s*.271, .528), X, Z, .061, .032, .016)
        pulley(c, (.008, s*.279, .528), s, .034, AL)
        for th in np.arange(8)*np.pi/4:
            fasteners(c, [(.008+.047*np.cos(th), s*.281, .528+.047*np.sin(th))], s*Y)
        fasteners(k, [(x, y+.009*s, z) for x, z in [(-.192, .2), (-.087, .275), (-.058, .232), (.086, .21)]], s*Y)
        # Pivoting outboard stay with a milled end, separate from the rails.
        y = .317*s
        b.bar(GR, (0, y, 0), (.311, y, .266), .022, .025)
        b.bar(SH, (0, y+.012*s, .007), (.311, y+.012*s, .273), .006, .006)
        plate(b, GR, [(.25, .237), (.289, .229), (.329, .282), (.321, .302)], y, .009)
        pulley(k, (-.054, s*.304, .178), s, .03, GR)
        # Inboard lighted ramps run up from the electronics well.
        y = s*.142
        k.bar(BK, (.332, y, .18), (.061, y, .358), .039, .027)
        k.bar(UV, (.33, y, .199), (.073, y, .365), .02, .015)
        for u in np.arange(.15, .96, .18):
            p = np.array([.33-.26*u, y, .206+.17*u])
            k.bar(BK, p-X*.008, p+X*.008, .026, .016)
        strip(k, (.332, y, .203), (.07, y, .373), Z, ICE, .016, .022)
        k.bar(BK, (.07, y, .359), (.03, s*.272, .351), .023)
        for i, m in enumerate((BK, RD, BK, OR, BK, BL)):
            cable(k, m, [(.297, s*(.186+i*.015), .164), (.201, s*(.24+i*.01), .183+i*.007), (.114, s*.212, .219),
                       (.084, s*.164, .179), (.052, s*.18, .109)], .004, Z)
        k.box(CF, .163, s*.207, .19, .08, .08, .071)
        k.box('rb_pale', .204, s*.207, .208, .003, .07, .031)
        marking(k, r.rng, np.array([.206, s*.209, .221]), Y, Z, .053, .009, BK, 7)
        # Cut-away launcher sides and stacked bearings.
        y = s*.194
        plate(a, GR, [(-.316, -.128), (-.164, -.167), (-.069, -.126), (.04, -.06), (.041, .045), (-.105, .02), (-.25, -.066)], y, .008)
        truss(a, AL, (-.304, y, -.111), (.044, y, .015), (-.039, 0, .123), .014, 7, .01)
        slotted(a, AL, (-.301, y+s*.008, -.092), (-.033, y+s*.008, -.003), Z, .069, .007, 4, .012)
        plate(a, 'rb_cast', [(-.057, -.058), (.184, -.06), (.216, -.009), (.106, .176), (.035, .185), (-.052, .053)], y, .011)
        band(a, BRUSH, (.218, y, -.014), (.104, y, .179), Y, .012, .022)
        drive(a, (.089, .142), (.18, -.006), s*.206, .037, .044)
        drive(a, (-.204, -.05), (-.104, -.01), s*.21, .03, .039)
        drive(a, (-.086, -.082), (.0, .0), s*.211, .035, .056)
        pulley(a, (-.213, y, -.076), s, .032, GR)
        motor(a, (-.09, y, -.088), -s*Y, .08, .034)
        ring(a, GR, (.18, s*.216, -.006), X, Z, .044, .031, .008)
        for x, z in ((-.29, -.099), (-.252, -.067), (-.187, -.096), (-.149, -.052), (.05, .12), (.144, -.034)):
            fasteners(a, [(x, s*.207, z)], s*Y, .005)
    # Two wide pairs of foam flywheels, with the lighter tread on one side.
    for x, z in ((.089, .142), (.18, -.006)):
        shaft(a, x, z, .217, .011, CF)
        for s in SIDES:
            y = s*.112
            wheel(a, (x, y, z), .067, .094, FOAM if s > 0 else RUBBER, BK)
            for q in (-.042, .042):
                ring(a, CF, (x, y+q, z), X, Z, .066, .06, .005)
            ring(a, GR, (x, s*.165, z), X, Z, .032, .017, .009)
        shaft(a, x, z, .056, .018, BK)
    for x, z in [(-.262, -.077), (-.192, -.045), (-.055, -.068)]:
        rolls(a, BK, x, z, .368, 5, .028, .055, 2)
    shaft(a, -.275, -.061, .217, .014, AL)
    shaft(a, .046, .17, .222, .01, CF)
    a.bar(BK, (-.062, 0, -.096), (.181, 0, .041), .34, .009)
    a.bar(BK, (-.293, 0, -.117), (-.067, 0, -.057), .343, .009)
    shaft(a, -.314, -.125, .201, .016, 'rb_cast')
    shaft(a, -.28, -.082, .184, .019, BK)
    for y in (-.161, -.08, 0, .08, .161):
        wheel(a, (-.276, y, -.059), .029, .056)
    for s in SIDES:
        motor(a, (.031, s*.183, -.036), -s*Y, .085, .031)
        truss(a, GR, (-.248, s*.181, -.087), (.021, s*.181, .116), (.028, 0, -.015), .008, 7)
        line(a, BK, [(-.287, s*.178, -.064), (-.252, s*.178, .007), (-.095, s*.178, .044), (.015, s*.178, .126)], .01)
        ring(a, CF, (.085, s*.222, .136), X, Z, .026, .02, .008)
        for x in (-.285, -.241, -.183, -.119, .178, .22, .261):
            fasteners(k, [(x, s*.28, .189)], Z)
        k.bar(AL, (.305, .269*s, .181), (.321, .187*s, .187), .024, .012)
        plate(k, 'rb_cast', [(.295, .172), (.323, .21), (.34, .215), (.338, .168)], s*.129, .009)
    for u in np.linspace(.02, .96, 14):
        q = np.array([.089+.091*u, -.221, .142-.148*u])
        a.cyl(BK, q, q-.003*Y, .004, 10)
    shaft(a, -.098, .008, .177, .019, 'rb_amber')
    a.bar(CF, (.17, 0, .065), (.085, 0, .021), .34, .007)
    shaft(a, .138, .057, .18, .012, BK)
    for s in SIDES:
        band(a, 'rb_cast', (-.302, s*.193, -.111), (-.141, s*.193, -.151), Y, .038, .012)
        truss(a, 'rb_cast', (-.12, s*.226, -.119), (.014, s*.226, -.04), (.02, 0, .059), .011, 4)
        pulley(a, (.149, s*.216, -.044), s, .035, GR)
        for i in range(5):
            x = -.297+i*.037
            fasteners(a, [(x, s*.207, -.119+.26*(x+.3))], s*Y, .004, BK)
        drive(a, (-.274, -.086), (-.174, -.032), s*.182, .024, .032)
        cable(k, GR, [(.295, s*.231, .176), (.28, s*.265, .215), (.22, s*.298, .212), (.19, s*.266, .198)], .007, Z)
    for i in [-.169, 0, .169]:
        a.bar(BK, (.146, i, .064), (.046, i, .061), .017, .014)
    for y in (-.134, -.067, 0, .067, .134):
        a.bar(BELT, (-.277, y, -.046), (-.086, y, .032), .032, .005)
    # Printed throat dividers and yellow transverse guide.
    for i in range(7):
        y = (i-3)*.05
        drill(a, 'rb_amber', (-.056, y, .041), Y, Z, .05, .066, .014, .018)
        if i%2 == 0:
            plate(a, YL, [(-.121, -.003), (-.008, .022), (.015, .058), (-.046, .091), (-.116, .051)], y, .008)
    shaft(a, -.079, .047, .177, .012, YL)
    c.bar(AL, (-.041, -.258, .568), (-.041, .258, .568), .025)
    lamp(k, np.array([.288, .188, .184]))
    return r


# 321 faces the wine-red tower with four lamps. The low intake is aft.
@machine('321', dict(shooter=(0, 'arm')), ('shooter', (-.096, 0, -.064), pitch(123)),
         ('shooter', (.202, 0, .128), pitch(33)), arm=(-5., 11.))
def r321():
    r = Machine('321', .687)
    k = r.base
    a = r.joint('shooter', (.078, 0, .433))
    k.box(CF, .271, 0, .131, .132, .622, .058)
    k.box(WINE, .198, 0, .186, .282, .645, .019)
    k.box(BK, -.11, 0, .164, .306, .426, .01)
    rolls(k, RUBBER, -.316, .19, .479, 7, .028, .054, 2)
    rolls(k, 'rb_amber', -.234, .244, .405, 5, .034, .059)
    rolls(k, GN, -.127, .317, .411, 6, .037, .046, 2)
    shaft(k, -.161, .296, .194, .017, YL)
    k.bar(CF, (-.301, 0, .161), (.035, 0, .341), .411, .01)
    for y in np.linspace(-.173, .173, 5):
        k.bar(BELT, (-.309, y, .202), (-.037, y, .364), .021, .004)
        k.bar('rb_amber', (-.238, y, .231), (-.162, y, .284), .008, .007)
    for s in SIDES:
        y = .286*s
        k.bar(BK, (-.323, y, .18), (.294, y, .18), .043, .043)
        k.bar(WINE, (-.291, y, .206), (.262, y, .206), .041, .011)
        plate(k, WINE, [(-.296, .191), (-.102, .328), (-.038, .31), (-.11, .205)], s*.235, .009)
        truss(k, GR, (-.311, s*.246, .207), (-.056, s*.246, .335), (-.022, 0, .064), .011, 6)
        drive(k, (-.304, .196), (-.23, .235), s*.26, .027, .025)
        drive(k, (-.212, .247), (-.124, .316), s*.255, .039, .048)
        motor(k, (-.108, s*.236, .269), -s*Y)
        for i, m in enumerate((BK, OR, BK, BK, RD, GN, BK, OR)):
            cable(k, m, [(-.261, s*(.147+.012*i), .168), (-.231, s*(.236+.008*i), .204+i*.005),
                       (-.19, s*(.274+.005*i), .264+i*.007), (-.12, s*(.269+.007*i), .233),
                       (-.041, s*(.265+.004*i), .242), (.054, s*.285, .166)], .004, Z)
        plate(k, SM, [(-.319, .181), (-.267, .245), (-.151, .311), (-.04, .303), (.037, .212), (.037, .164)], s*.303, .004)
        fasteners(k, [(-.278, s*.307, .201), (-.132, s*.307, .277), (-.014, s*.307, .198)], s*Y)
        # Anodised pocketed side cheeks and the square, labelled extrusion.
        y = s*.273
        k.bar(WINE, (.233, y, .174), (.233, y, .577), .032, .035)
        k.bar(BK, (.12, y, .192), (.12, y, .61), .043)
        truss(k, WINE, (.167, y, .22), (.167, y, .57), (.101, 0, 0), .016, 7, .015)
        slotted(k, WINE, (.231, y, .203), (.21, y, .586), X, .064, .011, 6)
        k.bar(AL, (.071, s*.307, .163), (.071, s*.307, .633), .05, .045)
        k.bar(GR, (.09, s*.331, .198), (.09, s*.331, .605), .006)
        k.box(BK, .071, s*.308, .616, .053, .05, .021)
        k.box(WH, .07, s*.331, .222, .038, .004, .213)
        k.bar(CF, (.045, s*.327, .174), (.045, s*.327, .626), .009)
        k.bar(CF, (.095, s*.327, .174), (.095, s*.327, .626), .009)
        k.bar(BK, (.068, s*.28, .619), (.158, s*.27, .625), .025)
        for i, m in enumerate((BK, CF, BK, WINE)):
            q = .209+i*.01
            cable(k, m, [(.112, s*q, .536), (.155, s*q, .593), (.139, s*q, .639),
                       (.07, s*q, .653-i*.004), (.013, s*q, .627), (-.019, s*q, .582)], .005)
        for i in range(4):
            x = .224+.005*i
            cable(k, BK, [(x, s*.156, .191), (.213, s*.199, .214), (.206, s*.215, .342),
                        (.186, s*.212, .529), (.184, s*(.191+i*.007), .602)], .004)
        k.bar(CF, (.294, s*.278, .207), (.261, s*.278, .568), .014, .013)
        for z in (.242, .338, .435, .55):
            k.bar(BK, (.252, s*.251, z), (.252, s*.29, z), .034, .012)
            fasteners(k, [(.27, s*.27, z)], X)
        for x in (-.267, -.232, -.157, -.102):
            fasteners(k, [(x, s*.274, .22)], Z, .003)
        k.bar(CF, (-.19, s*.236, .213), (-.139, s*.221, .303), .021, .021)
        k.box(CF, -.267, s*.173, .214, .044, .037, .042)
        k.box(BK, -.287, s*.173, .246, .035, .05, .009)
        motor(k, (-.281, s*.248, .211), s*Y, .047, .026)
        marking(k, r.rng, np.array([.071, s*.334, .331]), s*Z, X, .195, .024, BK, 12)
        slotted(k, BK, (.062, s*.27, .568), (.23, s*.27, .586), Z, .088, count=3)
        fasteners(k, [(.07, s*.334, z) for z in (.206, .461, .553, .596)], s*Y)
        k.bar(BK, (.058, s*.283, .201), (-.109, s*.29, .194), .04, .027)
        k.bar(GR, (.013, s*.276, .199), (.053, s*.276, .338), .021)
        pulley(k, (.078, s*.268, .433), s, .053, BK)
        for i, m in enumerate((RUBBER, BK, WINE, BK)):
            cable(k, m, [(.142, s*(.24+i*.01), .18), (.151, s*(.261+i*.009), .359), (.191, s*(.263+i*.011), .565),
                       (.178, s*(.255+i*.011), .62+i*.008), (.097, s*.284, .62), (.052, s*.278, .58)], .005)
        # Front ribs with two recessed diffusers each and a fine red edge light.
        for y in (s*.233, s*.122):
            slotted(k, WINE, (.254, y, .213), (.218, y, .595), Y, .065, .008, 6)
            k.bar(WINE, (.279, y, .18), (.239, y, .589), .015, .014)
            k.bar(BK, (.262, y, .185), (.234, y, .59), .022, .019)
        for z in (.294, .516):
            y = .123*s
            x = .313-(z-.19)*.082
            k.bar(BK, (x-.021, y, z-.093), (x-.033, y, z+.085), .049, .029)
            k.bar(WINE, (x-.014, y, z-.084), (x-.025, y, z+.068), .043, .023)
            k.bar('led_hotred', (x-.004, y, z-.055), (x-.015, y, z+.057), .037, .016)
            k.bar(SNOW, (x+.004, y, z-.046), (x-.006, y, z+.053), .03, .016)
            for i in range(6):
                q = np.array([x+.018-i*.0017, y, z-.046+.017*i])
                k.cyl(SNOW, q-.011*X, q, .012, 12)
        k.bar(AL, (.303, s*.123, .197), (.269, s*.123, .566), .01)
        k.bar(CF, (.289, s*.121, .193), (.236, s*.121, .195), .032)
        k.bar(WINE, (.203, s*.175, .59), (.252, s*.163, .578), .021, .015)
        k.bar(BK, (.175, s*.157, .56), (.251, s*.124, .558), .018, .031)
        k.bar(BK, (.243, s*.12, .57), (.283, s*.12, .563), .034)
        k.box(CF, .309, s*.044, .17, .056, .079, .075)
        k.box(GR, .34, s*.044, .183, .009, .065, .053)
        k.box(BK, .347, s*.044, .222, .003, .036, .007)
        k.bar(WINE, (.325, s*.281, .196), (.23, s*.281, .209), .034, .018)
        truss(k, WINE, (.226, s*.016, .229), (.226, s*.208, .229), (0, 0, .047), .011, 4)
        drive(k, (.235, .292), (.211, .483), s*.247, .035, .041, WINE)
        # Launcher side bearing, motor pair, and the large black ribbed duct.
        y = .227*s
        plate(a, CF, [(-.124, .048), (-.041, -.064), (.139, -.029), (.15, .132), (-.051, .181)], y, .009)
        truss(a, WINE, (-.11, y, -.008), (.136, y, .121), (.018, 0, .066), .012, 5, .012)
        drive(a, (-.019, .128), (.114, .079), s*.242, .052, .037)
        motor(a, (.066, y, -.014), -s*Y)
        wheel(a, (-.07, s*.209, .003), .051, .05, BK)
        ring(a, AL, (-.07, s*.232, .003), X, Z, .029, .022, .008)
    # Open grille of horizontal webs and bolted returns across the lamp end.
    for i in range(5):
        z = .253+.067*i
        x = .26-.09*(z-.253)
        slotted(k, WINE, (x, -.241, z), (x, .241, z), Z, .054, .008, 8)
        k.bar(WINE, (x+.004, -.243, z+.023), (x+.004, .243, z+.023), .004)
        fasteners(k, [(x+.005, y, z+.023) for y in (-.229, -.118, 0, .118, .229)], X, .0035, CF)
    k.box(WINE, .183, 0, .194, .008, .461, .274)
    shaft(k, .208, .528, .261, .013, BK)
    shaft(k, .228, .578, .255, .012, CF)
    shaft(a, -.07, .003, .232, .056, RUBBER)
    for y in np.linspace(-.184, .184, 30):
        a.cyl(BK, (-.07, y-.003, .003), (-.07, y+.003, .003), .06, 16)
    shaft(a, -.022, .127, .25, .01)
    for y in np.linspace(-.179, .179, 7):
        wheel(a, (-.022, y, .127), .052, .038, NAVY, CF)
        ring(a, ROYAL, (-.022, y, .127), X, Z, .053, .05, .009)
    rolls(a, RUBBER, .094, .04, .423, 5, .05, .066, 2)
    a.bar(BK, (-.064, -.218, .089), (-.064, .218, .089), .024, .016)
    lamp(k, np.array([.222, .302, .426]))
    return r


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
    # Keep the same four azimuths as the Ontario sheet. Include the raised
    # configurations so the climber, light guide and lift are easy to check.
    show = {'294': (0, 5, 0), '1323': (0, 2, 0), '254': (0, 5, 0), '4522': (0, 9, 0)}
    raised = {'1323': ((.61, 1, 0), [0, 2]), '254': ((0, 38, 0), [2, 3]),
              '1690': ((0, 43, 0), [1, 3]), '4522': ((.535, -31, 0), [3])}
    for t in BUILDERS:
        r = build(t)
        joints = pose(t, *show.get(t, (0, 0, 0)), joints=r['joints'])
        print(t, len(r['parts']), 'parts', sum(len(p['faces']) for p in r['parts']), 'faces')
        if t in ('1323', '4522'):
            r['parts'] += note_parts(HOLD[t])
        row = sheet(posed(r, joints), mats)
        if t in raised:
            controls, columns = raised[t]
            high = sheet(posed(r, pose(t, *controls, joints=r['joints'])), mats)
            size = row.shape[0]
            for i in columns:
                row[:, i*size:(i+1)*size] = high[:, i*size:(i+1)*size]
        cv2.putText(row, t, (9, 24), cv2.FONT_HERSHEY_DUPLEX, .63, (232, 232, 232), 1, cv2.LINE_AA)
        rows.append(row)
    cv2.imwrite(args.out, np.vstack([np.hstack(rows[i:i+2]) for i in range(0, len(rows), 2)]),
                [cv2.IMWRITE_JPEG_QUALITY, 96])


if __name__ == '__main__':
    main()
