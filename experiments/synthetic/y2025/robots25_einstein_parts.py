"""Einstein shop work. Pads and stitches use the Ontario robots' sweep and
stroke construction, with separate pad ends and six new sets of lettering."""
import numpy as np
from robot_kit import BUMPER_T
from y2025.robots25 import Robot as Frame
from y2025.robots25_parts import (
    AL, GR, BK, CF, INK, ED, SM, RD, OR, BL, GN, SH, BELT, X, Y, Z, SIDES,
    MATERIALS as SHOP, Shop, finish, chassis, plate, pane, cable, lamp, truss, drill,
    ring, pulley, rolls, chain, print_blocks, digit,
)

VIO, JADE, TEAL, INDIGO = 'led_lilac', 'led_jade', 'rb_teal', 'rb_rib'
TOMATO, TRAY = 'rb_flame', 'rb_tray'
MATERIALS = {
    **SHOP,
    'rb_pad_east': dict(SHOP['rb_pad_red'], color=(.565, .031, .048)),
    'rb_pad_west': dict(SHOP['rb_pad_blue'], color=(.022, .071, .383)),
    VIO: finish((.52, .28, 1.), emission=178.),
    JADE: finish((.07, 1., .51), emission=126.),
    'led_lime': finish((.005, .62, .065), emission=5.3),
    TEAL: finish((.021, .306, .298), .44, coat=.15),
    INDIGO: finish((.013, .076, .50), .33, metallic=.28, worn=dict(tone=.38)),
    TOMATO: finish((.97, .098, .046), .22, alpha=.39, sheet=dict(haze=.34, wave=.12, gain=.71)),
    TRAY: finish((.89, .15, .083), .39, coat=.32),
    'rb_mat': finish((.023, .025, .034), .92, cloth=.75, sheen=.1),
    'rb_mica': finish((.25, .27, .33), .34, metallic=.54, worn=dict(rough=.33, tone=.6)),
    'rb_copper': finish((.47, .118, .043), .36, metallic=.45),
}


class Robot(Frame):
    def __init__(self, team, frame):
        self.team, self.frame = team, frame
        self.alliance = 'blue' if team in ('2910', '1323', '4272') else 'red'
        self.base = Shop()
        self.kits, self.at, self.texts = {None: self.base}, {}, []
        self.rng = np.random.default_rng(int(team))
        bumpers(self.base, self)
        chassis(self)

    def moving(self, origins):
        return [self.joint(name, p) for name, p in origins.items()]


def glyph(team, ch):
    paths = digit(ch, team in ('1323', '2073', '4272'))
    if ch == '1':
        if team == '1323':
            return [[(.04, .82), (.39, 1), (.63, 1), (.63, 0)], [(.03, 0), (1.17, 0)]]
        if team == '4414':
            return [[(.03, .76), (.39, 1), (.66, 1), (.66, -.11)]]
    if team == '1323' and ch == '3':
        return [[(-.06, 1), (.87, 1), (1, .9), (1, .58), (.9, .5), (1, .41), (1, .08), (.89, 0), (-.05, 0)],
                [(.97, .5), (.14, .5)]]
    if team == '4272':
        if ch == '2':
            return [[(0, .72), (0, .9), (.16, 1), (.86, 1), (1, .89), (1, .69), (.92, .60),
                     (.05, .17), (.02, 0), (1, 0), (1, .22)]]
        if ch == '4':
            paths += [[(.38, 0), (1.16, 0)]]
        if ch == '7':
            paths += [[(.02, 0), (.7, 0)]]
    if team == '2073' and ch == '3':
        return [[(-.06, 1), (.79, 1), (.96, .935), (1, .84), (1, .62), (.89, .51),
                 (1, .41), (1, .15), (.94, .04), (.81, 0), (-.06, 0)], [(.94, .51), (.26, .51)]]
    if team in ('2910', '1690') and ch == '9':
        paths[1] = [(1, .73), (.99, .38), (.92, .18), (.74, .04), (.51, 0), (.22, .025), (.08, .11)]
    return paths


def numbers(k, team, normal, tangent, face, offset):
    # Width, cap height, stroke, spacing, shear. The carry end of 2910
    # has the larger, off-centre set alongside the intake cutout.
    width, height, stroke, pitch, lean = {
        '2910': (.024, .059, .012, .038, 0) if normal[0] != 1 else (.038, .082, .017, .059, 0),
        '1323': (.043, .080, .021, .071, 0),
        '4272': (.049, .076, .019, .078, .18),
        '2073': (.061, .079, .018, .087, .035),
        '4414': (.049, .075, .024, .072, .34),
        '1690': (.048, .074, .023, .078, .09)
    }[team]
    for j, ch in enumerate(team):
        mid = offset + (j - 1.5)*pitch
        paths = glyph(team, ch)
        for layer, path in enumerate(paths):
            p = (np.array(path) - .5)*[width, height]
            d = np.diff(p, axis=0)
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            n = np.column_stack((-d[:, 1], d[:, 0]))
            loop = path[0] == path[-1]
            a = np.vstack((n[-1] if loop else n[0], n))
            b = np.vstack((n, n[0] if loop else n[-1]))
            v = (a + b)*(stroke*.5/np.maximum(.72, 1 + (a*b).sum(1)))[:, None]
            sections = []
            for center, side in zip(p, v):
                verts = []
                for x, z in (center - side, center + side):
                    u = mid + x + lean*z
                    verts.append((face + .0031 + layer*.0003 - .0013*(z/.051)**2)*normal
                                 + u*tangent + (.103 + z - .003*np.cos(7*u))*Z)
                sections.append(verts)
            for left, right in zip(sections, sections[1:]):
                k.extrude('rb_sewn', [*left, *right[::-1]], normal*.0008)


def bumpers(k, r):
    mat = 'rb_pad_east' if r.alliance == 'red' else 'rb_pad_west'
    f = r.frame/2 + BUMPER_T
    h = f - .043
    # Sweep a padded profile along each straight and around the next corner.
    profile = [(-.044, -.034), (-.039, -.053), (-.026, -.062), (.012, -.064),
               (.028, -.061), (.038, -.053), (.042, -.041), (.0435, -.024), (.044, 0),
               (.0435, .027), (.042, .041), (.038, .052), (.029, .061), (.012, .064),
               (-.027, .062), (-.04, .053), (-.044, .034)]
    for i, n in enumerate((X, Y, -X, -Y)):
        t = np.cross(Z, n)
        off = {'2910': .236, '1323': .01, '4272': -.021, '4414': .12, '1690': .03,
               '2073': -.106}[r.team]
        if r.team == '2910' and n[0] < 0:
            off = .263
        seam = .0 if r.team == '2910' else .209 if off < 0 else -.214
        end = h - .057
        path = []
        for u in sorted([*np.linspace(-end, end, 25), *(seam + d for d in (-.012, -.006, -.002, .002, .006, .012)),
                         *(-end + d for d in (.01, .02, .027)), *(end - d for d in (.01, .02, .027))]):
            path.append((n*h + t*u, n, u))
        for a in np.linspace(0, np.pi/2, 11)[1:-1]:
            q = n*np.cos(a) + t*np.sin(a)
            path.append(((n + t)*end + .057*q, q, end + .057*a))
        path.append((n*end + t*h, t, -end))
        verts, faces = [], []
        m = len(profile)
        for j, (p, axis, u) in enumerate(path):
            corner = np.clip((abs(u) - end + .045)/.045, 0, 1)
            sag = -.003*np.cos(7*u) + .0011*np.sin(27*u + 2*i)
            for l, (radius, z) in enumerate(profile):
                fold = np.exp(-((abs(u) - end + .016 - .18*z)/.006)**2)
                crease = np.exp(-((u - seam + .019*z)/.005)**2)
                factor = 1 + .064*corner - .24*crease - .12*fold
                dz = sag + .0009*np.sin(48*u + l*.4 + i) + r.rng.uniform(-.00065, .00065)
                verts.append(p + axis*(factor*radius) + Z*(.104 + dz + z*factor))
                if j:
                    b = (j - 1)*m + l
                    c = (j - 1)*m + (l + 1)%m
                    faces.append([b, b + m, c + m, c])
        k.add(mat, verts, faces)
        # Tucked selvedge, just inside the narrowed section.
        k.bar('rb_mat', n*(f-.009)+t*seam+.049*Z, n*(f-.009)+t*seam+.155*Z, .003)
        for d in (-.008, .008):
            u = seam + d
            cable(k, mat, [n*(h + a + .0006) + t*u + Z*(.103 + z - .003*np.cos(7*u)) for a, z in profile[4:14]], .00145, t)
        numbers(k, r.team, n, t, f, off)


def shaft(k, x, z, half, r=.008, mat=SH):
    k.cyl(mat, (x, -half, z), (x, half, z), r, 14)


def bolts(k, pts, axis=Y, r=.004):
    for p in pts:
        p = np.array(p)
        k.cyl(GR, p-.002*axis, p+.001*axis, r*1.39, 10)
        k.cyl(SH, p+.001*axis, p+.004*axis, r, 10)
        k.cyl(BK, p+.004*axis, p+.0046*axis, r*.49, 10)


def motor(k, p, axis, span=.087, r=.03, case='motor'):
    """Brushless motor with stepped gearbox, ferrule, end bell and leads."""
    p = np.array(p)
    for m, a, b, f in [(SH, -.01, .01, .26), (GR, .0, .19, .86), (SH, .19, .23, 1), (case, .23, .83, 1),
                    (BK, .83, .87, 1.03), (case, .87, .95, 1), (GR, .95, 1, .73), (BK, 1, 1.06, .44)]:
        k.cyl(m, p+axis*a*span, p+axis*b*span, r*f, 14)
    v = Z if abs(axis[2]) < .85 else X
    for j, m in enumerate((RD, BK, BK)):
        start = p+axis*span+np.cross(axis, v)*.006*(j-1)
        cable(k, m, [start, start+.017*axis, start+.021*axis-v*r, start-.024*axis-v*r*1.14], .0028)


def wheel(k, x, y, z, r=.043, w=.019, tire=BK, hub=GR):
    """Compliant tire with an open six-spoke core, hub and shoulder screw."""
    p = np.array([x, y, z])
    ring(k, tire, p, X, Z, r, .68*r, w)
    k.cyl(hub, p-Y*w*.61, p+Y*w*.61, .37*r, 12)
    for a in np.arange(3)*np.pi/3:
        d = (X*np.cos(a)+Z*np.sin(a))*r*.75
        k.bar(tire, p-d, p+d, r*.195, w*.76)
    k.cyl(SH, p-Y*w*.73, p+Y*w*.73, r*.17, 12)


def stars(k, x, z, half, n, r=.052, mat=BK):
    shaft(k, x, z, half+.016, .009)
    for j, y in enumerate(np.linspace(-half+.014, half-.014, n)):
        k.cyl(mat, (x, y-.01, z), (x, y+.01, z), r*.45, 14)
        k.cyl(GR, (x, y-.012, z), (x, y+.012, z), r*.28, 12)
        for a in np.arange(7)*np.pi*2/7+.56*j:
            u = np.array([np.cos(a), np.sin(a)])*r
            v = np.array([-u[1], u[0]])
            plate(k, mat, [(x, z)+u*l+v*b for l, b in ((.32, -.14), (.77, -.1), (1, .1), (.96, .2),
                                                    (.7, .13), (.3, .16))], y, .015)


def drive(k, y, a, b, r=.022, w=.012, mat=BELT):
    """Closed timing belt with two flanged pulleys."""
    d = np.subtract(b, a)
    n = np.array([-d[1], d[0]])/np.linalg.norm(d)
    for s in SIDES:
        p, q = a+r*s*n, b+r*s*n
        k.bar(mat, (p[0], y, p[1]), (q[0], y, q[1]), w, .004)
    for x, z in (a, b):
        k.cyl(mat, (x, y-w/2, z), (x, y+w/2, z), r, 16)
        for s in SIDES:
            p = np.array([x, y+s*w/2, z])
            k.cyl(GR, p, p+s*Y*.002, r*1.08, 14)
            k.cyl(SH, p+s*Y*.002, p+s*Y*.005, .37*r, 12)


def louvre(k, p, u, v, width, h, n, mat=AL, th=.005):
    """Lightened plate with a row of oblong ports, in local u,v axes."""
    normal = np.cross(u, v)
    step = h/n
    def strip(poly):
        k.extrude(mat, np.array(poly)@np.array([u, v])+p-th*.5*normal, th*normal)
    for s in SIDES:
        a, b = s*width*.5, s*width*.32
        strip([(a, 0), (b, 0), (b, h), (a, h)])
    for j in range(n+1):
        a = width*.32
        b = min(step*.24, width*.23)
        z = step*j
        strip([(-a, z-b), (-a*.65, z-b*.44), (a*.65, z-b*.44), (a, z-b), (a, z+b),
               (a*.65, z+b*.44), (-a*.65, z+b*.44), (-a, z+b)])


def led(k, p, q, d, mat, w=.019):
    p, q = np.array(p), np.array(q)
    k.bar(BK, p, q, w*1.43)
    k.bar(mat, p+d*w*.69, q+d*w*.69, w, .007 if abs(d[2]) > .9 else w)
    for t in np.linspace(0, 1, 10):
        a = p+(q-p)*t+w*d*.94
        k.cyl(mat, a, a+.003*d, w*.32, 10)


def terminal(k, p, u, v, n=6):
    """Low-profile terminal strip. p is the centre of its base."""
    p = np.asarray(p)
    w = np.cross(u, v)
    def block(mat, x, y, z, l, h, d):
        a = p+x*u+y*v+z*w
        k.extrude(mat, [a+i*l/2*u+j*h/2*v for i, j in
                       ((-1, -1), (1, -1), (1, 1), (-1, 1))], d*w)
    block(CF, 0, 0, 0, n*.017+.015, .046, .016)
    for j in range(n):
        x = (j-(n-1)*.5)*.017
        block(GR, x, 0, .016, .013, .032, .008)
        block(OR if j%2 else BK, x, -.01, .024, .01, .007, .002)
        q = p+x*u+.006*v
        k.cyl(BK, q+.024*w, q+.025*w, .0045, 10)
        k.cyl(AL, q+.025*w, q+.026*w, .0031, 10)
        cable(k, RD if j%2 else BK, [q+.011*v+.019*w, q+.043*v+.027*w,
            q+(.053+.002*j)*v+.015*w, p+.073*v+.066*u+.002*w], .0031, w)


def mount(k, x, y, z, mat=GR):
    """Slotted L bracket bolted to the deck and foot of a vertical tube."""
    s = 1 if y > 0 else -1
    k.box(mat, x, y, z, .099, .082, .005)
    for t in SIDES:
        plate(k, mat, [(x-.042, z+.003), (x+.038, z+.003), (x+.023, z+.07), (x-.016, z+.07)], y+t*.034, .004)
        k.bar(BK, (x-.011, y+t*.036, z+.021), (x+.009, y+t*.036, z+.045), .002, .008)
        bolts(k, [(x+.004, y+t*.037, z+.057)], t*Y, .0038)
    bolts(k, [(x-.035, y+s*d, z+.005) for d in (-.02, .02)], Z)


def loom(k, p, q, rise=.046, count=4):
    """A small laced harness laid between two connectors."""
    p, q = np.array(p), np.array(q)
    d = q-p
    normal = np.cross(Z, d)
    normal = normal/np.linalg.norm(normal)
    def at(t):
        return p+t*d+rise*np.sin(np.pi*t)*(Z+.34*normal*np.cos(t*5))
    for j in range(count):
        offset = .006*(j-(count-1)*.5)
        cable(k, (BK, GR, BK, RD, CF)[j%5], [at(t)+offset*normal for t in np.linspace(0, 1, 9)], .0031, normal)
    for t in (.24, .65):
        v = at(t)
        k.bar(CF, v-normal*.0034*count, v+normal*.0034*count, .006, .009)
