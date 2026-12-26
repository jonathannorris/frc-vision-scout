"""1310, Ontario final 2, 2024. Metres from the carpet, +X out over the
black decal board, +Y left. The six green pickup wheels are at the -X end.

The pickup swings out on links. 'intake' is their travel in degrees and
'arm' changes the launch angle from the tucked pose. 'lift' is travel of
the two chain hooks in metres. The note is supplied by the match.

Approximate (lift, arm, intake) from the two blue-end views of deployment:
(.0, -21, 29) at frame 790, (.0, 0, 51) at floor pickup. Full extension
of the hooks is (.46, 0, 0). Move the drive base itself for the hang.
"""
import numpy as np

from robot_kit import BUMPER_T, MATERIALS as HARDWARE
from y2024.robots24 import pitch, posed
from y2024.robots24_parts import (
    AL, GR, BK, CF, WH, INK, PC, RD, GN, SH, BELT, X, Y, Z, SIDES,
    TIRE, ICE, JET, BRUSH, SATIN, MATERIALS as STOCK, Robot, Shop, chassis,
    plate, pane, cable, ring, pulley, rolls, unit, motor, shaft, drive,
    fasteners, slotted, marking, finish,
)

CLOTH = 'rb_pad_1310'
GREEN = 'rb_apple'
MATERIALS = {
    **STOCK,
    **{m: HARDWARE[m] for m in (TIRE, BELT, 'motor', 'wire_yellow')},
    CLOTH: dict(STOCK['rb_pad_blue'], color=(.068, .14, .526), emission=.49),
    GREEN: finish((.206, .766, .056), .66, emission=.19, worn=dict(tone=.56)),
}

LINK = (.092, 0., .165)
PIVOT = (.092, 0., .643)
PITCH = 52.
TRAVEL = .46
DEPLOY = 51.
POCKET = .401
MOTION = {'1310': dict(intake=(0, 'intake'), arm=(0, 'arm'), stage=(1, None),
                       carriage=(.5, None), feed=(.39, 'arm'))}
LIMITS = {'1310': dict(lift=(0., TRAVEL), arm=(-28., 2.), intake=(0., DEPLOY))}
INTAKE_SIDE = {'1310': 180}
HOLD = {'1310': ('feed', (0., 0., 0.), pitch(PITCH+90))}
EXIT = {'1310': ('arm', tuple(.063*d for d in pitch(PITCH)), pitch(PITCH))}


def pad_shell(r):
    """Continuous cloth with a fold at each corner and two split side covers."""
    k = r.base
    face = r.frame/2 + BUMPER_T
    h, end = face-.043, face-.097
    profile = np.array([(-43, -41), (-37, -55), (-23, -63), (15, -64), (32, -61),
                        (40, -53), (43, -41), (44, -25), (43, 0), (44, 26),
                        (42, 44), (39, 53), (31, 61), (13, 64), (-24, 62),
                        (-39, 54), (-43, 34)])*.001
    verts, faces = [], []
    for i, n in enumerate((X, Y, -X, -Y)):
        t = np.cross(Z, n)
        seam = -.024*n[1] if i%2 else -.26
        us = list(np.linspace(-end, end, 29))
        us.extend(seam+d for d in (-.012, -.006, -.002, .002, .006, .012))
        for s in SIDES:
            us.extend(s*(end-d) for d in (.009, .016, .022, .032))
        path = [(h*n+u*t, n, u) for u in sorted(set(us))]
        for a in np.arange(1, 10)*np.pi/20:
            q = np.cos(a)*n+np.sin(a)*t
            path.append((end*(n+t)+.054*q, q, end+.054*a))
        for p, axis, u in path:
            corner = np.clip((abs(u)-end+.041)/.041, 0, 1)
            for j, (rad, z) in enumerate(profile):
                dart = np.exp(-((abs(u)-end+.017-.19*z)/.007)**2)
                fold = np.exp(-((u-seam+.02*z)/.005)**2)
                ridge = np.sin(72*u+41*z+2*i)*np.exp(-((abs(u)-end+.06)/.062)**2)
                f = 1+.065*corner-.146*dart-.156*fold+.048*ridge
                sag = -.003*np.cos(7*u)+.0017*np.sin(28*u+.37*j+i)
                dz = .104+sag+z*f+r.rng.uniform(-.0006, .0006)
                verts.append(p+axis*rad*f+Z*dz)
        for d in (-.006, .006):
            cable(k, CLOTH, [n*(h+rad)+t*(seam+d)+Z*(.101+z)
                             for rad, z in profile[4:14]], .0017, t)
        cable(k, 'rb_pad_indigo', [n*(h+.905*rad)+t*seam+Z*(.103+.94*z)
                                   for rad, z in profile[4:14]], .002, t)
        if n[0] > 0:
            # Thin, exposed edge of the wrap on the two front corners.
            for s in SIDES:
                p = (n+s*t)*end
                path = [p+.107*(n*np.cos(a)+s*t*np.sin(a))+z*Z
                        for a, z in ((.96, .055), (.91, .093), (.79, .127), (.72, .148))]
                cable(k, INK, path, .0023, t)
        numbers(k, n, t, face, -.167*n[1] if i%2 else .009)
    m, count = len(profile), len(verts)
    for a in range(count):
        b = a-a%m+(a+1)%m
        faces.append([a, (a+m)%count, (b+m)%count, b])
    k.add(CLOTH, verts, faces)


def numbers(k, n, t, face, offset):
    """Narrow ones, square counters and a short middle stroke on the three."""
    def strip(points):
        verts = []
        for x, z in points:
            u = offset+.001*(x-121)
            d = face+.003-.0013*(z/50)**2
            verts.append(d*n+u*t+(.105+.001*z-.003*np.cos(7*u))*Z)
        k.extrude('rb_sewn', verts, n*.0009)

    for x in (0, 128):
        strip([(x, 49), (x+21, 49), (x+21, 41), (x+3, 41)])
        strip([(x+3, 41), (x+21, 41), (x+21, -49), (x+3, -49)])
    for s in SIDES:
        strip([(30, s*49), (101, s*49), (111, s*33), (34, s*33)])
        strip([(101, s*49), (114, s*37), (114, s*9), (107, 0),
               (94, 0), (94, s*29)])
    strip([(48, -8), (104, -8), (104, 8), (46, 8)])
    outer = [(169, -49), (230, -49), (241, -39), (241, 39),
             (230, 49), (169, 49), (159, 39), (159, -39)]
    inner = [(181, -33), (219, -33), (222, -30), (222, 30),
             (219, 33), (181, 33), (178, 30), (178, -30)]
    for i in range(8):
        strip([outer[i-1], outer[i], inner[i], inner[i-1]])


class Machine(Robot):
    """Use the shared swerve chassis and batches with 1310's own sleeves."""
    def __init__(self):
        self.team, self.alliance, self.frame = '1310', 'blue', .69
        self.rng = np.random.default_rng(1310)
        self.kits, self.at = {None: Shop()}, {}
        self.base = self.kits[None]
        pad_shell(self)
        chassis(self)


def punched(k, mat, p, u, v, width, height, bore, th=.002):
    """One rectangular cell of a drilled web. Adjacent cells share edges.
    Only the bore gets a return, so there are no partitions inside the tube.
    """
    a = np.arange(12)*np.pi/6 + np.pi/12
    circle = np.c_[np.cos(a), np.sin(a)]
    square = circle/np.max(abs(circle), axis=1)[:, None]
    rim = np.vstack([square*[width/2, height/2], bore*circle])@np.array([u, v])
    n = np.cross(u, v)
    faces, inside = [], []
    for i in range(12):
        j = (i+1)%12
        faces.append([i, j, j+12, i+12])
        inside.extend([[i+12, i+24, j+24, j+12], [i, j, j+24, i+24]])
    k.add(mat, p+rim, faces)
    k.add(GR, p+np.vstack([rim[12:], rim-th*n]), inside)


def tube(k, x, y, z, size, count, inner=False):
    """Square telescoping spar with aligned holes on opposite walls."""
    pitch = .026
    w, th = size/2, .002
    for i, n in enumerate((X, Y, -X, -Y)):
        t = np.cross(Z, n)
        p = np.array([x, y, z])+w*n
        for j in range(count):
            r = .0086 if (j+i)%2 == 0 else .005
            punched(k, AL if i%2 else BRUSH, p+(j+.5)*pitch*Z,
                    t, Z, size, pitch, r*(.94 if inner else 1), th)
        for a in (0, count*pitch):
            q = p+a*Z
            poly = [q-w*t, q+w*t, q+(w-th)*t-th*n, q-(w-th)*t-th*n]
            k.sheet(SH, poly if a else poly[::-1])


def elevator(r, stage, carriage):
    k = r.base
    for s in SIDES:
        y = s*.284
        # The runners slide inside the perforated sleeves. Two cheeks on
        # each hook, with a clear opening below the turned-over tip.
        tube(k, .079, y, .122, .051, 19)
        tube(stage, .079, y, .122, .043, 22, True)
        for d in (-.018, .018):
            plate(stage, AL, [(.084, .694), (.035, .694), (.044, .673), (.084, .673)], y+d, .004)
            plate(stage, AL, [(.035, .694), (-.014, .66), (.001, .647), (.044, .673)], y+d, .004)
            plate(stage, SH, [(-.014, .66), (.001, .649), (-.004, .625),
                              (-.011, .623), (-.018, .643)], y+d, .004)
        stage.cyl(GR, (.028, y-.022, .677), (.028, y+.022, .677), .007)
        fasteners(stage, [(.079, y+s*.022, z) for z in (.656, .682)], s*Y)
        for z in (.169, .596):
            for d in SIDES:
                k.box(GR, .079, y+d*.027, z, .054, .003, .006)
                k.box(AL, .079, y+d*.027, z+.006, .058, .003, .013)
                k.box(AL, .079+.027*d, y, z, .003, .051, .019)
        k.bar(GR, (.117, y, .153), (.117, y, .626), .015, .029)
        k.bar(BELT, (.128, y, .159), (.128, y, .609), .005, .021)
        k.cyl(BK, (.113, y-s*.014, .614), (.113, y+s*.014, .614), .017, 14)
        k.bar(AL, (.079, y, .266), (-.131, y, .147), .024, .023)
        k.bar(CF, (.072, y, .229), (-.104, y, .141), .013)
        k.bar(AL, (.079, y, .288), (.243, y, .15), .021)
        plate(k, BRUSH, [(.015, .163), (.138, .163), (.169, .202),
                         (.124, .266), (.054, .266), (.015, .209)], s*.313, .005)
        fasteners(k, [(x, s*.316, z) for x, z in
                   ((.036, .193), (.073, .246), (.107, .247), (.143, .199),
                    (.079, .182), (.109, .182))], s*Y, .006)
        pulley(k, np.array([.121, .315*s, .214]), s, .02, GR)
        k.bar(AL, (.244, y, .159), (.244, y, .58), .018, .024)
        k.bar(SH, (.244, y, .258), (.317, y, .168), .022, .012)
        k.box(BK, .244, y, .401, .024, .029, .016)
        k.box('rb_strap', .244, y, .413, .025, .031, .018)
        k.box(INK, .244, y, .433, .025, .03, .045)
        marking(k, r.rng, np.array([.244, s*.3, .455]), -s*X, Z, .022, .011, BK, 4)
        # Upper note guides on the intermediate carriage.
        yy = s*.194
        slotted(carriage, AL, (.135, yy, .413), (.135, yy, .584), X, .069, .006, 3, .013)
        carriage.box(BRUSH, .135, yy, .538, .068, .014, .039)
        carriage.bar(AL, (.136, yy, .548), (.08, y, .54), .017)
        carriage.bar(AL, (.15, yy, .423), (.079, y, .489), .016)
        carriage.box(GR, .131, y, .486, .046, .061, .057)
        for d in SIDES:
            carriage.box(AL, .102, y+d*.03, .494, .108, .004, .039)
        fasteners(carriage, [(.134, y+s*.032, .511), (.082, y+s*.032, .511)], s*Y, .007)
        for z0, z1, rad, m in ((.572, .579, .027, GR), (.579, .624, .031, TIRE),
                               (.624, .628, .026, JET), (.628, .632, .008, SH)):
            carriage.cyl(m, (.138, yy, z0), (.138, yy, z1), rad, 18)
        hose(carriage, s)
    carriage.box(AL, .130, 0, .414, .028, .41, .022)
    carriage.box(BK, .143, 0, .431, .011, .37, .027)


def hose(k, s):
    """Loop of black corrugated conduit between the carriage and the lamps."""
    y = s*.266
    arc = np.linspace(np.pi, 0, 18)
    path = [(.118, y, .303), (.118, y, .491), (.123, y, .563)]
    path += [(.191+.066*np.cos(a), y, .594+.075*np.sin(a)) for a in arc]
    path += [(.255, y, .549), (.239, y, .474), (.224, y, .322)]
    cable(k, BK, path, .009)
    for i in range(2, len(path)-2):
        p, q = map(np.array, path[i:i+2])
        k.cyl(CF, p, p+.004*unit(q-p), .0102, 9)
    for i in (1, 18):
        p, q = map(np.array, path[i:i+2])
        k.cyl(RD, p, p+.018*unit(q-p), .0108, 12)


def base_details(r):
    k = r.base
    # White guards over the back pair of swerve modules, and the exposed
    # loom along the inside of the rails where the pickup folds away.
    for s in SIDES:
        y = s*.277
        k.box(AL, -.236, y, .192, .169, .102, .013)
        k.box(BRUSH, -.236, s*.327, .162, .166, .007, .041)
        k.box(SH, -.236, y, .205, .145, .092, .006)
        fasteners(k, [(-.30, y, .211), (-.182, y, .211)], Z)
        k.bar(AL, (-.153, y, .136), (.239, y, .136), .022, .019)
        k.bar(AL, (.197, y, .17), (.138, s*.241, .203), .023)
        motor(k, (LINK[0], s*.23, LINK[2]), -s*Y, .078, .028)
        k.box(CF, .011, s*.245, .133, .086, .044, .063)
        k.box(GR, .011, s*.245, .196, .074, .046, .005)
        for i, mat in enumerate((BK, CF, RD, BK, INK, RD, BK)):
            j = .007*i
            cable(k, mat, [(-.269, y, .159), (-.194, s*(.237+j), .146),
                  (-.113, s*(.245+j), .157+.5*j), (-.038, s*(.252+j), .167+.73*j),
                  (.033, s*(.228+j), .201+.51*j), (.111, s*.256, .189)], .0037, Z)
        k.bar(SH, (-.119, s*.315, .136), (.049, s*.315, .232), .012)
        k.box(CF, .226, s*.117, .064, .132, .176, .068)
        k.box(GR, .226, s*.117, .132, .128, .174, .007)
        k.box(INK, .227, s*.117, .139, .068, .142, .002)
        marking(k, r.rng, np.array([.24, s*.108, .142]), Y, -X, .11, .021, GR, 14)
        cable(k, RD, [(.24, y, .18), (.265, s*.213, .161), (.217, s*.19, .153),
              (.183, s*.084, .168), (.115, s*.055, .126)], .005, Z)
    k.box(AL, .28, 0, .148, .029, .478, .017)
    k.box(CF, .281, 0, .169, .05, .156, .035)
    k.box(GR, .309, 0, .175, .007, .159, .02)
    for y in (-.06, .06):
        k.cyl(JET, (.312, y, .185), (.32, y, .185), .009)
        ring(k, SH, (.321, y, .185), Y, Z, .0095, .0065, .003)


def decals(r):
    """The visible white patches on the black face. All print is broken
    strokes, bars and registration rings, with no lettering or logos.
    """
    k = r.base
    k.box(CF, .3, 0, .235, .008, .352, .335)
    k.box(JET, .305, 0, .244, .002, .338, .319)
    fasteners(k, [(.305, y, z) for y in (-.169, .169) for z in (.247, .555)], X)
    for y, z, w, h in ((-.066, .535, .191, .047), (-.079, .448, .154, .10),
                       (-.017, .357, .103, .052), (-.066, .291, .185, .038),
                       (.097, .316, .121, .086)):
        k.box(WH, .307, y, z-h/2, .002, w, h)
        c = np.array([.3083, y, z])
        marking(k, r.rng, c, Y, Z, w*.83, .52*h if h<.05 else .16*h,
                BK if h<.05 else GR, 9)
        if h>.05:
            for s in SIDES:
                marking(k, r.rng, c+s*h*.29*Z, Y, Z, w*.68, .09*h, GR, 13)
    for y, z, rad in ((.092, .463, .087), (-.116, .352, .037)):
        p = np.array([.309, y, z])
        k.cyl(WH, p-.001*X, p+.001*X, rad, 32)
        for d in (.33, .47, .82, .958):
            ring(k, CF, p+.0015*X, Y, Z, rad*d, rad*(d-.055), .001, 32)
        for i in range(17):
            a = 2*np.pi*i/17
            u, v = np.cos(a)*Y+np.sin(a)*Z, -np.sin(a)*Y+np.cos(a)*Z
            q = p+.002*X+rad*.62*u
            k.sheet(GR, [q+rad*(.088*u*m+.046*v*n)
                         for m, n in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def lights(k, s):
    y = s*.27
    p = np.array([.174, y, .6])
    k.bar(BK, p-.06*X, p+.075*X, .036, .022)
    k.bar(SH, p-.047*X-.014*Z, p+.061*X-.014*Z, .033, .007)
    # Row of lenses on the hinge bracket, with a red pilot at the end.
    for i in range(7):
        q = p+(.015*i-.044)*X+.017*s*Y
        k.cyl(JET, q, q+.007*s*Y, .011)
        m = ('led_blue25', 'led_blue25', ICE, ICE, ICE, 'led_hotred', 'led_hotred')[i]
        k.cyl(m, q+.007*s*Y, q+.012*s*Y, .009, 12)
    # Blue halo just behind the row, inside the black conduit loop.
    center = p+.014*Z+.016*s*Y
    ring(k, BK, center, X, Z, .038, .024, .008, 24)
    ring(k, 'led_blue25', center+.005*s*Y, X, Z, .034, .028, .003, 24)
    k.cyl(ICE, center, center+.007*s*Y, .017, 18)
    q = p+.073*X-.007*Z
    k.cyl(BK, q-.021*Z, q+.018*Z, .022, 16)
    k.cyl('led_hotred', q+.009*Z, q+.029*Z, .018, 16)
    k.cyl('led_amber', q+.029*Z, q+.031*Z, .013, 16)
    cable(k, RD, [p-.019*Z, p-.066*Z+.042*X, p-.139*Z+.013*X,
                  p-.211*Z+.021*X], .0035)
    cable(k, BK, [p-.019*Z, p-.063*Z+.05*X, p-.131*Z+.03*X,
                  p-.219*Z+.047*X], .0055)


def front(r):
    k = r.base
    decals(r)
    for s in SIDES:
        y = s*.204
        # Exposed black drums and the narrow silver straps across their hubs.
        p = np.array([.224, y, .307])
        k.cyl(TIRE, p-s*.053*Y, p+s*.028*Y, .096, 28)
        k.cyl(JET, p+s*.028*Y, p+s*.033*Y, .089, 28)
        ring(k, BK, p+s*.033*Y, X, Z, .085, .073, .004, 28)
        q = p+.036*s*Y
        k.bar(AL, q-.11*X-.078*Z, q+.038*X+.026*Z, .006, .034)
        k.cyl(BK, q, q+s*.006*Y, .018, 18)
        k.cyl(SH, q+.006*s*Y, q+.009*s*Y, .008, 12)
        fasteners(k, [q-.086*X-.061*Z+.004*s*Y, q+.023*X+.016*Z+.004*s*Y], s*Y, .005)
        k.bar(AL, (.14, y, .165), (.26, y, .604), .02, .03)
        k.bar(AL, (.236, y, .207), (.282, y, .576), .017)
        k.bar(AL, (.259, y, .545), (.303, s*.163, .499), .017)
        k.bar(AL, (.248, y, .211), (.301, s*.161, .255), .014)
        plate(k, GR, [(.114, .522), (.231, .4), (.301, .414), (.294, .56),
                      (.236, .613), (.124, .597)], y, .006)
        slotted(k, AL, (.139, y+s*.007, .566), (.263, y+s*.007, .425), X, .048, .005, 4)
        motor(k, (.204, y, .47), -s*Y, .082)
        drive(k, (.197, .468), (.262, .597), y+s*.016, .024, .054, CF)
        q = np.array([.262, y+s*.03, .597])
        k.cyl(GR, q-s*.012*Y, q, .059, 24)
        ring(k, AL, q, X, Z, .057, .023, .006, 24)
        ring(k, SH, q+s*.004*Y, X, Z, .052, .049, .003, 24)
        pulley(k, q+.004*s*Y, s, .018, SH)
        fasteners(k, [q+.004*s*Y+.034*(X*np.cos(t)+Z*np.sin(t))
                      for t in np.arange(6)*np.pi/3], s*Y, .0058, BK)
        k.box(BK, .181, s*.255, .342, .059, .046, .071)
        k.box(RD, .194, s*.282, .354, .017, .009, .041)
        for i in range(4):
            cable(k, (BK, RD, CF, INK)[i], [(.184, s*.249, .362),
                  (.205+i*.003, s*.265, .277), (.173, s*(.301-.006*i), .187),
                  (.113, s*.285, .144)], .004)
        lights(k, s)
    shaft(k, .262, .597, .214, .022, SH)
    shaft(k, .218, .305, .206, .013, GR)
    for y in (-.113, .113):
        k.cyl(BK, (.262, y-.032, .597), (.262, y+.032, .597), .032, 16)
    k.box(AL, .281, 0, .221, .025, .358, .022)
    k.box(BK, .264, 0, .18, .086, .12, .039)


def pickup(a):
    """Three pairs of compliant green wheels with radial webs and dark spacers."""
    shaft(a, -.532, .067, .227, .011)
    for s in SIDES:
        for y in (.025, .103, .153):
            p = np.array([-.532, s*y, .067])
            ring(a, GREEN, p, X, Z, .043, .035, .037, 24)
            ring(a, GN, p, X, Z, .0352, .033, .032, 20)
            for d in (-.011, .011):
                ring(a, GREEN, p+d*Y, X, Z, .044, .042, .006, 24)
            a.cyl(GN, p-.02*Y, p+.02*Y, .017, 16)
            a.cyl(JET, p-.024*Y, p+.024*Y, .012, 14)
            for j in range(7):
                v = np.array(pitch(j*360/7))
                u = np.cross(v, Y)
                q = p+.015*v+.003*u
                a.bar(GREEN, q, q+.021*v-.012*u, .031, .004)
        p = np.array([-.532, s*.204, .067])
        a.cyl(GR, p-.023*s*Y, p, .017)
        pulley(a, p, s, .02, TIRE)
        ring(a, SH, p+.016*s*Y, X, Z, .018, .014, .004)


def cheeks(a, s):
    y = s*.206
    # Folded sides at the open mouth. The lower tip just clears the carpet.
    plate(a, BRUSH, [(-.521, -.024), (-.493, -.042), (-.282, -.044),
                     (-.235, -.038), (-.32, .009), (-.484, .006)], y, .007)
    plate(a, AL, [(-.546, .055), (-.51, .085), (-.295, .09),
                  (-.246, .036), (-.51, .028)], y, .006)
    plate(a, SH, [(-.546, .057), (-.519, -.029), (-.487, -.024),
                  (-.494, .071), (-.528, .088)], y, .007)
    a.bar(SH, (-.501, y, -.035), (-.304, y, -.036), .018, .012)
    a.bar(AL, (-.508, y, .082), (-.295, y, .085), .02, .009)
    a.bar(BRUSH, (-.327, y, -.04), (-.335, y, .084), .011, .026)
    a.bar(AL, (-.489, y+s*.005, -.004), (-.332, y+s*.005, -.005), .008, .016)
    pane(a, [(-.487, y, .042), (-.318, y, .069), (-.31, y, -.035),
             (-.479, y, -.025)], PC, None, .002)
    for x, z in ((-.51, -.017), (-.336, .067), (-.32, -.046)):
        p = np.array([x, y, z])
        a.cyl(AL, p, p+.018*s*Y, .007)
        fasteners(a, [p+.018*s*Y], s*Y, .005)
    a.cyl(BK, (-.512, y, -.019), (-.512, y+s*.016, -.019), .014, 14)
    # The channel is open through the round pockets between the bearing lands.
    for x in (-.221, -.146, -.071):
        punched(a, AL, np.array([x, y+.004*s, 0]), -s*X, Z, .075, .082, .023, .008)
    for d in SIDES:
        plate(a, BRUSH, [(-.298, .041*d), (-.27, .082*d), (-.074, .11*d),
                         (.019, .093*d), (.026, .041*d)], y, .008)
        a.bar(SH, (-.249, y, d*.084), (-.063, y, d*.108), .021, .008)
        a.bar(GR, (-.247, y+s*.009, .043*d), (-.14, y+s*.009, .043*d), .006)
    plate(a, AL, [(-.035, -.086), (.039, -.073), (.051, -.017),
                  (.021, .088), (-.035, .095)], y, .008)
    plate(a, AL, [(-.285, -.093), (-.25, -.093), (-.253, .089),
                  (-.289, .076), (-.317, .012)], y, .007)
    # Inner and outer skins are separated on shoulder bolts.
    for x, z in ((-.298, -.014), (-.237, -.067), (-.235, .069),
                 (-.114, .083), (-.104, -.079), (-.015, .065), (0, -.052)):
        p = np.array([x, y, z])
        a.cyl(GR, p, p+.022*s*Y, .007)
        fasteners(a, [p+.023*s*Y], s*Y, .0055, BK)
    cy = s*.228
    drive(a, (-.532, .067), (-.267, .059), s*.216, .019, .028)
    drive(a, (-.267, -.059), (-.049, -.071), s*.216, .022, .03)
    drive(a, (-.192, .112), (-.049, .071), s*.216, .019, .033)
    slotted(a, BRUSH, (-.298, cy, .065), (-.055, cy, .076), Z, .037, .005, 4, .008)
    slotted(a, AL, (-.277, cy, -.069), (-.045, cy, -.069), Z, .032, .005, 6, .008)
    a.bar(AL, (-.251, cy, .056), (-.113, cy, -.072), .008, .023)
    plate(a, BRUSH, [(-.309, .086), (-.286, -.088), (-.25, -.088),
                      (-.232, .081)], cy, .006)
    plate(a, AL, [(-.145, .048), (-.214, .142), (-.233, .128),
                  (-.222, .046)], cy, .005)
    for x, z, rad in ((-.267, -.059, .022), (-.267, .059, .021),
                      (-.192, .112, .018), (-.049, .071, .026), (-.049, -.071, .026)):
        p = np.array([x, cy, z])
        a.cyl(BK, p, p+s*.009*Y, rad, 16)
        a.cyl(SH, p+.009*s*Y, p+.013*s*Y, rad*.6, 12)
        a.cyl(CF, p+.013*s*Y, p+.016*s*Y, rad*.28, 8)
    motor(a, (-.192, y, .112), -s*Y, .089, .029)
    motor(a, (-.169, y, -.111), -s*Y, .083, .028)
    a.bar(AL, (-.169, y, -.111), (-.133, y, -.062), .009, .04)
    drive(a, (-.169, -.111), (-.267, -.059), y, .018, .023)
    a.bar(AL, (-.243, s*.198, .105), (-.191, s*.195, .113), .014)
    for d in SIDES:
        cable(a, BK if d>0 else RD, [(-.19, s*.125, .128), (-.216, s*.128, .147),
              (-.225, s*(.161+.006*d), .143), (-.19, s*.193, .131),
              (-.156, s*.213, .104)], .0035, Z)


def shoulder(links, s):
    """Link from the low pivot to the axis of the moving head."""
    y = s*.248
    length = PIVOT[2]-LINK[2]
    links.bar(GR, (0, y, 0), (0, y, length), .027, .014)
    links.bar(AL, (.013, y, .027), (.013, y, length-.013), .008, .014)
    plate(links, AL, [(-.023, length+.013), (-.014, length-.063),
                       (.016, length-.063), (.028, length-.006), (.012, length+.018)], y, .02)
    for z in (0, length):
        p = np.array([0, y, z])
        links.cyl(GR, p-.045*s*Y, p+.01*s*Y, .017, 16)
        ring(links, SH, p+.012*s*Y, X, Z, .022, .011, .006)
        links.cyl(CF, p+.009*s*Y, p+.017*s*Y, .009)
    cable(links, BK, [(.027, y, -.014), (.022, y, .094), (.019, y, .259),
          (.02, y, .405), (.014, y, length)], .005)


def shooter(a, links):
    """Build in the note plane, then incline the entire head at rest."""
    for s in SIDES:
        shoulder(links, s)
        cheeks(a, s)
    pickup(a)
    # Shallow folded pan with a polished leading edge and clear side fences.
    a.box(AL, -.404, 0, -.033, .21, .408, .006)
    a.box('rb_pale', -.409, 0, -.027, .17, .373, .002)
    a.box(SH, -.507, 0, -.033, .014, .416, .007)
    a.box(GR, -.35, 0, -.038, .016, .41, .007)
    fasteners(a, [(x, s*.17, -.025) for x in (-.49, -.32) for s in SIDES], Z, .004)
    a.box(CF, -.164, 0, -.031, .138, .398, .006)
    rolls(a, TIRE, -.267, .059, .382, 4, .035, .036, 2)
    rolls(a, TIRE, -.267, -.059, .382, 4, .035, .047, 1)
    for y in (-.143, .143):
        for dy in (-.014, .014):
            a.cyl('rb_pale', (-.267, y+dy-.004, .059), (-.267, y+dy+.004, .059), .037, 18)
    for z in (-.071, .071):
        rolls(a, BK, -.049, z, .388, 4, .048, .055, 2)
    # Turned lip and bright top shroud above the launch wheels.
    a.box(BRUSH, -.083, 0, .125, .14, .396, .004)
    a.box(SH, -.151, 0, .114, .008, .399, .016)
    a.box(AL, -.021, 0, .121, .018, .409, .012)
    a.bar(AL, (-.012, -.205, .126), (.035, -.205, .075), .015)
    a.bar(AL, (-.012, .205, .126), (.035, .205, .075), .015)
    for y in (-.144, -.071, 0., .071, .144):
        a.box(SATIN, -.085, y, .129, .06, .026, .001)
    fasteners(a, [(x, s*.171, .129) for x in (-.136, -.032) for s in SIDES], Z, .005)
    shaft(a, -.225, .094, .208, .01, SH)
    shaft(a, -.12, -.093, .207, .008, AL)
    for s in SIDES:
        a.bar(AL, (-.098, s*.19, .126), (-.099, s*.19, .089), .012)
    u = np.asarray(pitch(PITCH))
    for m, verts in a.v.items():
        a.v[m] = np.round(np.array(verts)@np.array([u, Y, np.cross(u, Y)]), 5).tolist()


def r1310():
    r = Machine()
    links = r.joint('intake', LINK)
    a = r.joint('arm', PIVOT)
    stage = r.joint('stage', (0, 0, 0))
    carriage = r.joint('carriage', (0, 0, 0))
    # A reference frame for the external game piece as it passes from the
    # pickup to the upper pair of guides. No orange geometry in the robot.
    r.joint('feed', np.asarray(PIVOT)-POCKET*np.asarray(pitch(PITCH)))
    base_details(r)
    elevator(r, stage, carriage)
    front(r)
    shooter(a, links)
    return r


BUILDERS = {'1310': r1310}


def build(team):
    return BUILDERS[str(team)]().finish()


def pose(team, lift=0., arm=0., intake=0., joints=None):
    """Flatten the linkage into sibling joints as expected by build24."""
    team = str(team)
    if joints is None:
        joints = build(team)['joints']
    if isinstance(joints, list):
        joints = {j['name']: j['loc'] for j in joints}
    values = dict(lift=lift, arm=arm, intake=intake)
    for key, (lo, hi) in LIMITS[team].items():
        values[key] = max(lo, min(hi, values[key]))
    h = values['lift']
    motion = MOTION[team]
    out = {}
    for name in ('stage', 'carriage'):
        x, y, z = joints[name]
        out[name] = (x, y, z+motion[name][0]*h, 0., 0., 0.)
    b = np.radians(values['intake'])
    c, s = np.cos(b), np.sin(b)
    x, y, z = joints['intake']
    out['intake'] = (x, y, z, 0., -float(b), 0.)
    dx, _, dz = np.subtract(joints['arm'], joints['intake'])
    pivot = np.array([x+c*dx-s*dz, y, z+s*dx+c*dz])
    # Flatten the pickup while it crosses the back bumper, then let the
    # six wheels drop over its far edge. Both controls are in degrees.
    reach = values['intake']/DEPLOY
    clearance = (1-reach)*LIMITS[team]['arm'][1]-8*np.sin(np.pi*reach)**2
    theta = min(values['arm'], clearance)
    a = np.radians(theta)
    out['arm'] = (*pivot.tolist(), 0., -float(a), 0.)
    note = pivot-POCKET*np.asarray(pitch(PITCH+theta))
    # Estimate the handoff to the upper guides at the start of the climb.
    # The lower pickup remains visible below the note in frames 4280-4580.
    feed = min(h/.09, 1.)
    feed = feed*feed*(3-2*feed)
    note = (1-feed)*note+feed*np.array([.18, 0, .622+motion['feed'][0]*h])
    # The ring flattens as the upper guides come down during the hang.
    guide_pitch = 8+47*h/TRAVEL
    angle = (1-feed)*a+feed*np.radians(guide_pitch-PITCH)
    out['feed'] = (*note.tolist(), 0., -float(angle), 0.)
    return out
