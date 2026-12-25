"""Fabric, lettering, drive modules and shop parts used by the six 2025 machines.
All dimensions in metres. Kit.box takes the bottom Z, unlike the centred X and Y.
"""
import numpy as np
from robot_kit import Kit, BUMPER_T

AL, GR, BK, CF = "rb_silver", "rb_dull", "rb_black", "rb_carbon"
WH, INK, PC, SM = "rb_white", "rb_print", "rb_clear", "rb_smoke"
RD, OR, BL, GN, YL, CY = ("rb_" + m for m in ("red", "orange", "blue", "green", "yellow", "cyan"))
SH, BELT, ED = "rb_bright", "belt", "rb_edge"
Z = np.array([0., 0., 1.])
X, Y = np.eye(3)[:2]
SIDES = (-1, 1)


def finish(color, rough=.44, **surface):
    return dict(color=color, rough=rough, **surface)


MATERIALS = {
    AL: finish((.765, .78, .81), .394, metallic=.51, worn=dict(rough=.35, tone=.62, scale=43)),
    SH: finish((.88, .88, .9), .265, metallic=.64, worn=dict(rough=.19, tone=.3)),
    GR: finish((.397, .417, .449), .425, metallic=.51, worn=dict(rough=.32, tone=.7)),
    BK: finish((.012, .013, .018), .43, worn=dict(tone=.52)),
    CF: finish((.029, .03, .037), .29, metallic=.36, coat=.18),
    WH: finish((.919, .918, .958), .45, coat=.1, emission=.85),
    INK: finish((.93, .93, .95), .5),
    SM: finish((.149, .147, .18), .185, alpha=.154, sheet=dict(haze=.5, wave=.12, gain=.84)),
    PC: finish((.65, .688, .745), .13, alpha=.092, sheet=dict(haze=.32, wave=.14, gain=.9)),
    ED: finish((.48, .54, .58), .18, alpha=.54),
    GN: finish((.124, .489, .096), .64), YL: finish((.926, .728, .116), .445, coat=.14),
    CY: finish((.19, .66, .73)), RD: finish((.67, .027, .025)), OR: finish((.91, .19, .009)),
    BL: finish((.018, .074, .45), .64),
    "rb_gloss": finish((.011, .012, .021), .2, coat=.5, coat_rough=.13),
    "rb_pad_red": finish((.455, .089, .095), .91, cloth=.66, specular=.13, sheen=.075),
    "rb_pad_sky": finish((.064, .158, .465), .89, cloth=.77, specular=.14, sheen=.12, emission=1.02),
    "rb_pad_navy": finish((.033, .066, .247), .91, cloth=.74, specular=.15, sheen=.11),
    "rb_guard": finish((.535, .61, .69), .15, alpha=.034, sheet=dict(gain=.32, haze=.15, wave=.081)),
    "rb_cobalt": finish((.02, .065, .234), .68, worn=dict(rough=.25, tone=.58)),
    "rb_brushed": finish((.76, .78, .834), .395, metallic=.48, emission=.55, worn=dict(rough=.31, tone=.43)),
    "rb_satin": finish((.79, .818, .884), .348, metallic=.48, emission=1.63, worn=dict(rough=.27, tone=.49)),
    "rb_panel": finish((.90, .915, .98), .51, emission=2.65),
    "rb_pad_blue": finish((.035, .069, .292), .92, cloth=.7, specular=.13, sheen=.07),
    "rb_sewn": finish((.98, .975, .951), .8, cloth=.39, specular=.17, emission=1.85),
    "rb_pale": finish((.81, .825, .86), .49, metallic=.21, worn=dict(rough=.19, tone=.39)),
    "rb_label": finish((.72, .739, .784), .44, emission=1.45),
    "rb_strap": finish((.023, .29, .16), .77, cloth=.55),
    "rb_frost": finish((.9, .91, .95), .45, alpha=.32),
    "led_violet": finish((.25, .136, 1.), emission=374.),
    "led_blue25": finish((.083, .23, 1.), emission=126.),
    "led_ice": finish((.61, .74, 1.), emission=130.),
    "led_hotred": finish((1., .075, .065), emission=110.),
    "led_amber": finish((1., .235, .012), emission=330.),
}


class Shop(Kit):
    precision = 5

    def extrude(self, mat, poly, vec):
        p = np.asarray(poly, float)
        if np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0) @ vec < 0:
            p = p[::-1]
        super().extrude(mat, p, vec)

    def bar(self, mat, p0, p1, w, h=None):
        """Long square tubing with narrow highlights on the milled edges."""
        h = h or w
        if min(w, h) < .013:
            super().bar(mat, p0, p1, w, h)
            return
        d = np.subtract(p1, p0)
        u = np.cross(Z, d)
        u = u/np.linalg.norm(u) if np.linalg.norm(u) > 1e-7 else X
        v = np.cross(d/np.linalg.norm(d), u)
        a, b, r = w/2, h/2, min(.002, min(w, h)*.095)
        self.extrude(mat, [p0 + u*x + v*y for x, y in (
            (-a + r, -b), (a - r, -b), (a, -b + r), (a, b - r), (a - r, b), (-a + r, b), (-a, b - r), (-a, -b + r))], d)

    def box(self, mat, cx, cy, z0, sx, sy, sz, yaw=0.):
        if min(sx, sy, sz) < .011 or yaw:
            # Winding of the six faces of the shared Bag's box isn't uniform.
            a = np.array([np.cos(yaw), np.sin(yaw), 0])*sx/2
            b = np.array([-np.sin(yaw), np.cos(yaw), 0])*sy/2
            self.extrude(mat, [[cx, cy, z0] + i*a + j*b for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], Z*sz)
        else:
            self.bar(mat, (cx, cy, z0), (cx, cy, z0 + sz), sx, sy)


def plate(k, mat, xz, y, th=.005):
    k.extrude(mat, [(x, y - th/2, z) for x, z in xz], Y*th)


def pane(k, poly, mat=PC, rim=ED, th=.0026):
    p = np.array(poly)
    n = np.cross(p[1] - p[0], p[-1] - p[0])
    k.extrude(mat, p, th*n/np.linalg.norm(n))
    if rim:
        for a, b in zip(p, np.roll(p, 1, axis=0)):
            k.bar(rim, a, b, .0045)


def cable(k, mat, points, r=.004, ref=Y):
    k.tube(mat, points, [r]*len(points), n=10, ref=ref)


def line(k, mat, points, w, h=None):
    for a, b in zip(points, points[1:]):
        k.bar(mat, a, b, w, h)


def lamp(k, p):
    for a, b, r, m in ((0, .019, .021, BK), (.019, .022, .019, SH), (.022, .056, .016, OR),
                    (.026, .052, .017, "led_amber"), (.056, .06, .013, OR)):
        k.cyl(m, p + Z*a, p + Z*b, r, 14)


def ring(k, m, center, u, v, radius, hole, thick, n=16, teeth=False):
    """Through bore between two concentric contours. u, v are unit directions."""
    a = np.arange(n)*2*np.pi/n
    d = np.outer(np.cos(a), u) + np.outer(np.sin(a), v)
    normal = np.cross(u, v)
    outer = radius*(1 - .135*(np.arange(n)%2) if teeth else np.ones(n))
    rim = np.vstack([outer[:, None]*d, hole*d])
    V = np.vstack([rim - thick/2*normal, rim + thick/2*normal]) + center
    faces = []
    for j in range(n):
        t = (j + 1)%n
        faces.extend([[j, j + n, t + n, t], [j + 2*n, t + 2*n, t + 3*n, j + 3*n],
                      [j, t, t + 2*n, j + 2*n], [t + n, j + n, j + 3*n, t + 3*n]])
    k.add(m, V, faces)


def drill(k, mat, center, u, v, width, height, r, th, gear=False):
    """Rectangular plate cell with a round or castellated through hole."""
    n = 24 if gear else 12
    a = np.arange(n)*np.pi*2/n
    # Sample the four edges in order, with explicit corners.
    edge = np.array([(.5, -.5), (.5, .5), (-.5, .5), (-.5, -.5), (.5, -.5)])
    outer = np.array([np.interp(np.arange(n)*4/n, np.arange(5), q) for q in edge.T]).T
    a -= np.pi/4
    d = (1 - .25*(np.arange(n)%2) if gear else 1)*r
    inner = np.column_stack((d*np.cos(a), d*np.sin(a)))
    normal = np.cross(u, v)
    def contour(points):
        return np.array(center) + points@np.array([u, v]) - normal*th/2
    o, i = contour(outer*[width, height]), contour(inner)
    for j in range(n):
        k.extrude(mat, [o[j - 1], o[j], i[j], i[j - 1]], normal*th)


def truss(k, m, a, b, across, w=.009, n=5, th=.005):
    """Open zigzag web. The thickness is normal to the plane of the truss."""
    a, b, d = map(np.asarray, (a, b, across))
    normal = np.cross(b - a, d)
    normal /= np.linalg.norm(normal)
    def web(p, q):
        v = np.cross(normal, q - p)
        v *= w*.5/np.linalg.norm(v)
        k.extrude(m, np.array([p - v, p + v, q + v, q - v]) - normal*th/2, normal*th)
    for s in SIDES:
        web(a + s*d/2, b + s*d/2)
    for p in (a, b):
        web(p - d/2, p + d/2)
    path = [a + (b - a)*j/n + d*.5*(-1)**j for j in range(n + 1)]
    for p, q in zip(path, path[1:]):
        web(p, q)


def pulley(k, p, s, r=.032, mat=BK):
    for m, a, b, f in ((mat, 0, .019, 1), (GR, .019, .022, .69), (SH, .022, .026, .33), (CF, .026, .028, .14)):
        k.cyl(m, p + Y*s*a, p + Y*s*b, f*r, 14)


def rolls(k, m, x, z, span, count, r, width, ribs=0):
    k.cyl(SH, (x, -span/2 - .014, z), (x, span/2 + .014, z), .009, 12)
    for y in (np.arange(count) - (count - 1)/2)*span/count:
        k.cyl(m, (x, y - width/2, z), (x, y + width/2, z), r, 16)
        for d in np.linspace(-.39, .39, ribs)*width:
            k.cyl(m, (x, y + d - width*.055, z), (x, y + d + width*.055, z), r + .0026, 16)


def chain(k, p, q, width=.026):
    """Segmented energy chain running up the side of a column."""
    p, q = np.array(p), np.array(q)
    k.bar(BK, p, q, width*.8, width*.68)
    for v in np.linspace(p, q, max(2, int(np.linalg.norm(q - p)/.021))):
        k.box(CF, *v[:2], v[2] - .008, width, width, .016)
        k.cyl(GR, v - Y*width*.55, v + Y*width*.55, .0028, 10)


def print_blocks(k, rng, p, u, v, w, h, m=BK, accent=RD, rows=2, cols=3):
    """Small broken type and abstract colour chips, facing u cross v."""
    def mark(x, y, a, b, color):
        c = p + x*u + y*v
        k.sheet(color, [c - u*a - v*b, c + u*a - v*b, c + u*a + v*b, c - u*a + v*b])
    dx, dy = w/cols, h/rows
    for i in range(cols):
        for j in range(rows):
            x, y = (i - cols/2)*dx, (j + .5 - rows/2)*dy
            color = accent if (i + 3*j)%4 == 1 else m
            mark(x + .16*dx, y, .084*dx, .21*dy, color)
            mark(x + .16*dx, y, .058*dx, .055*dy, WH if m == BK else BK)
            for b in range(2):
                a = .3
                while a < .81 - b*.15:
                    n = rng.uniform(.032, .107)
                    mark(x + (a + n*.5)*dx, y + (.12 - .22*b)*dy, n*.45*dx, (.079 - .04*b)*dy, color)
                    a += n + .015


# Centrelines in a unit em. The strokes are actual raised strips on the pad.
def digit(ch, squared):
    a = .075 if squared else .20
    def oval(lo, hi):
        if not squared:
            angles = np.linspace(-np.pi/2, 1.5*np.pi, 17)
            path = [(.5 + .5*np.cos(t), (hi + lo)/2 + (hi - lo)*.5*np.sin(t)) for t in angles]
            path[-1] = path[0]
            return path
        b = min(a, (hi - lo)*.39)
        return [(a, lo), (1 - a, lo), (.98, lo + b*.45), (1, lo + b), (1, hi - b), (.96, hi - b*.38),
                (1 - a, hi), (a, hi), (.04, hi - b*.38), (0, hi - b), (0, lo + b), (.03, lo + b*.4), (a, lo)]
    if ch == '0': return [oval(0, 1)]
    if ch == '8': return [oval(0, .49), oval(.49, 1)]
    if ch == '6': return [oval(0, .49), [(0, .27), (0, .56), (.10, .79), (.33, .93), (.62, 1), (.84, 1)]]
    if ch == '9': return [oval(.505, 1), [(1, .77), (1, .19), (.9, .05), (.7, 0), (.12, 0)]]
    if ch == '4': return [[(.81, -.05), (.81, 1.02), (.62, 1.02), (-.06, .32), (-.06, .27), (1.15, .27)]]
    if ch == '7': return [[(0, .78), (0, 1), (1, 1), (1, .93), (.29, -.05)]]
    if ch == '1': return [[(.09, .78), (.55, 1), (.64, 1), (.64, -.09)]]
    if ch == '2' and not squared:
        return [[(0, .78), (.06, .91), (.25, 1), (.72, 1), (.94, .92), (1, .8), (.94, .66), (.02, .065), (.02, 0), (1.09, 0)]]
    if ch == '2':
        return [[(-.06, 1), (.91, 1), (1, .94), (1, .57), (.91, .5), (.09, .5), (0, .44), (0, .05), (.09, 0), (1.07, 0)]]
    if ch == '5':
        return [[(1.06, 1), (0, 1), (0, .54), (.82, .54), (1, .45), (1, .1), (.85, 0), (0, 0)]]
    return [[(0, .87), (.19, 1), (.74, 1), (.96, .92), (1, .76), (.88, .60), (.62, .52), (.31, .52)],
            [(.52, .52), (.82, .49), (1, .36), (1, .17), (.9, .06), (.69, 0), (.16, 0), (-.04, .13)]]


def numbers(k, team, normal, tangent, face, offset):
    # glyph width, height, stroke, pitch and shear
    width, height, stroke, pitch, lean = {
        '3683':(.045, .075, .016, .07, 0), '7902':(.052, .082, .019, .082, 0),
        '1285':(.04, .077, .023, .066, 0), '4678':(.046, .078, .026, .074, .27),
        '2056':(.071, .071, .02, .098, .105), '4476':(.052, .068, .023, .081, .20)
    }[team]
    for j, ch in enumerate(team):
        mid = offset + (j - 1.5)*pitch
        paths = digit(ch, team in ('2056', '4678'))
        if team == '4476' and ch == '4':
            paths.append([(.43, 0), (1.13, 0)])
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
    mat = {'7902':'rb_pad_sky', '2056':'rb_pad_navy'}.get(r.team, 'rb_pad_' + r.alliance)
    f = r.frame/2 + BUMPER_T
    h = f - .043
    # Sweep a padded profile along each straight and around the next corner.
    profile = [(-.044, -.034), (-.039, -.053), (-.026, -.062), (.012, -.064),
               (.028, -.061), (.038, -.053), (.042, -.041), (.0435, -.024), (.044, 0),
               (.0435, .027), (.042, .041), (.038, .052), (.029, .061), (.012, .064),
               (-.027, .062), (-.04, .053), (-.044, .034)]
    for i, n in enumerate((X, Y, -X, -Y)):
        t = np.cross(Z, n)
        off = {'3683':.20, '1285':.201, '7902':.018, '2056':.009, '4678':-.014, '4476':.027}[r.team]
        seam = .015 if off > .1 else -.233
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
                factor = 1 + .064*corner - .119*crease - .12*fold
                dz = sag + .0009*np.sin(48*u + l*.4 + i) + r.rng.uniform(-.00065, .00065)
                verts.append(p + axis*(factor*radius) + Z*(.104 + dz + z*factor))
                if j:
                    b = (j - 1)*m + l
                    c = (j - 1)*m + (l + 1)%m
                    faces.append([b, b + m, c + m, c])
        k.add(mat, verts, faces)
        for d in (-.008, .008):
            u = seam + d
            cable(k, mat, [n*(h + a + .0006) + t*u + Z*(.103 + z - .003*np.cos(7*u)) for a, z in profile[4:14]], .00145, t)
        numbers(k, r.team, n, t, f, off)


def chassis(r):
    k, rng = r.kits[None], r.rng
    h = r.frame/2
    k.box(CF, 0, 0, .048, 2*h - .04, 2*h - .04, .008)
    for s in SIDES:
        k.box(GR, 0, s*(h - .013), .059, 2*h, .025, .066)
        k.box(GR, s*(h - .013), 0, .059, .025, 2*h - .05, .066)
        for t in SIDES:
            x, y = s*(h - .075), t*(h - .075)
            k.cyl('tyre', (x, y - .022, .05), (x, y + .022, .05), .05, 16)
            k.box(BK, x, y, .081, .134, .134, .039)
            for dx, dy, rad, top in ((-.023, .017, .034, .207), (.023, -.034, .024, .184)):
                p = np.array([x + s*dx, y + t*dy, 0])
                for m, a, b, f in ((GR, .12, .134, 1.1), (SH if r.team == '1285' else 'motor', .134, top - .009, 1),
                                (CF, top - .009, top, 1.04), (GR, top, top + .002, .53)):
                    k.cyl(m, p + a*Z, p + b*Z, f*rad, 14)
                for a in np.arange(4)*np.pi/2:
                    q = p + rad*.83*np.array([np.cos(a), np.sin(a), 0])
                    k.cyl(SH, q + top*Z, q + (top + .003)*Z, .003, 10)
            if r.team == '3683':
                k.box(BK, x, y, .201, .113, .103, .01)
                k.box(RD, x, y, .211, .07, .01, .001, .58*s*t)
                print_blocks(k, rng, np.array([x + .018*s, y, .212]), X, Y, .041, .032, INK, WH, 1, 1)
            if r.team == '1285':
                for j in range(2):
                    truss(k, SH, (x - .062, y - .06 + .12*j, .187), (x + .062, y + .06 - .12*j, .187), (.018, 0, .023), .006, 4)
    # Wiring looms routed between each module and its distribution board.
    bx = -.243 if r.team == '1285' else -.085
    k.box(WH if r.team == '1285' else BK, bx, 0, .057, .118, .192, .112)
    k.box(GR, bx, 0, .169, .12, .194, .009)
    k.box('rb_strap', bx, 0, .178, .132, .026, .005)
    for t in SIDES:
        k.box(RD if t > 0 else BK, bx + .031, t*.071, .178, .029, .025, .016)
        k.box(CF, .054, t*.157, .058, .20, .105, .049)
        for j in range(9):
            k.box(GR, .055 + .019*(j - 4), t*.157, .107, .013, .075, .01)
        for s in SIDES:
            for j, m in enumerate((BK, RD, BK, GR, BK, "wire_yellow", BL, BK)):
                p = np.array([s*.24, t*(.25 + .008*j), .155])
                q = np.array([.054 + s*.02*j, .149*t, .118])
                points = [p, (s*.19, t*rng.uniform(.19, .28), rng.uniform(.12, .166)),
                          (s*rng.uniform(.09, .16), t*rng.uniform(.13, .22), rng.uniform(.096, .145)), q]
                cable(k, m, points, .0048 if j < 3 else .0027, Z)
    for j in range(8):
        s = (-1)**j
        cable(k, (BK, RD, GR, BK)[j%4], [(bx, s*.069, .189), (bx + .07, s*.087, .204),
              (bx + .13, s*rng.uniform(.06, .125), .145), (.10, s*.144, .122)], .0047, Z)
