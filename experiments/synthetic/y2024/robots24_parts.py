"""Shared fabrication details for the Ontario 2024 machines. Distances in metres."""
import numpy as np
from robot_kit import BUMPER_T
from y2025.robots25_parts import (
    AL, GR, BK, CF, WH, INK, PC, SM, RD, OR, BL, GN, YL, CY, SH, BELT, ED, X, Y, Z, SIDES,
    Shop, chassis, plate, pane, line, cable, lamp, truss, drill, ring, pulley, rolls, chain,
    print_blocks, digit, finish, MATERIALS as STOCK,
)

PINK, SUN, TIRE, ICE = 'rb_rose', 'rb_lemon', 'tyre', 'led_ice'
JET, BRUSH, SATIN = 'rb_gloss', 'rb_brushed', 'rb_satin'
MATERIALS = {
    **STOCK,
    'rb_pad_fold': dict(STOCK['rb_pad_red'], color=(.205, .012, .021)),
    'rb_pad_claret': dict(STOCK['rb_pad_red'], color=(.455, .027, .043)),
    'rb_pad_cornflower': dict(STOCK['rb_pad_sky'], color=(.091, .207, .514), emission=.66),
    'rb_pad_indigo': dict(STOCK['rb_pad_navy'], color=(.032, .037, .267)),
    'rb_pad_royal': dict(STOCK['rb_pad_blue'], color=(.032, .076, .334)),
    'rb_pad_patch': dict(STOCK['rb_pad_sky'], color=(.056, .143, .44), emission=.22),
    PINK: finish((.863, .318, .532), .41, coat=.18),
    SUN: finish((.96, .78, .084), .49, emission=.44),
    'rb_lime': finish((.38, .74, .047), .6),
    'rb_amber': finish((.62, .162, .042), .59, worn=dict(tone=.45)),
    'rb_birch': finish((.67, .425, .214), .56, worn=dict(tone=.63, scale=61)),
    'rb_tint': finish((.025, .016, .043), .23, alpha=.39, sheet=dict(haze=.4, wave=.1, gain=.81)),
    'led_mint': finish((.087, 1., .49), emission=120.),
    'led_lilac': finish((.46, .15, 1.), emission=236.),
}
PAD = {'4476':'rb_pad_cornflower', '8729':'rb_pad_indigo', '4039':'rb_pad_royal'}


class Robot:
    """Material batches are separate per rigid body, all joints are siblings."""
    def __init__(self, team, frame):
        self.team, self.frame = team, frame
        self.alliance = 'blue' if team in PAD else 'red'
        self.rng = np.random.default_rng(int(team))
        self.kits, self.at = {None: Shop()}, {}
        self.base = self.kits[None]
        bumpers(self.base, self)
        chassis(self)

    def joint(self, name, loc):
        self.at[name] = list(loc)
        self.kits[name] = Shop()
        return self.kits[name]

    def finish(self):
        parts = []
        for j, k in self.kits.items():
            for p in k.parts():
                if p['mat'].startswith('rb_pad_'):
                    p['smooth'] = True
                if j:
                    p['joint'] = j
                parts.append(p)
        return dict(team=self.team, alliance=self.alliance, frame=self.frame, outer=self.frame+2*BUMPER_T,
                    parts=parts, joints=[dict(name=j, loc=p) for j, p in self.at.items()])


def unit(a):
    return np.asarray(a)/np.linalg.norm(a)


def motor(k, p, axis=Y, length=.083, r=.031):
    """Brushless motor with a stepped gearbox, ventilation ribs and rear encoder."""
    p = np.asarray(p)
    for a, b, f, m in ((0, .17, 1.04, GR), (.17, .23, 1.07, AL), (.23, .89, 1, 'motor'),
                    (.28, .31, 1.02, BK), (.78, .81, 1.02, BK), (.89, .97, .94, CF), (.97, 1, .7, GR)):
        k.cyl(m, p+axis*(length*a), p+axis*(length*b), r*f, 16)
    for s in SIDES:
        q = p+axis*(.965*length)+s*X*.76*r
        k.cyl(SH, q, q+.003*axis, .0026)


def shaft(k, x, z, half, r=.009, mat=SH):
    k.cyl(mat, (x, -half, z), (x, half, z), r, 14)


def drive(k, p, q, y, r=.024, b=.024, mat=BK):
    """Two equal-plane sprockets and the straight runs of their belt."""
    p, q = [np.array([x, y, z]) for x, z in (p, q)]
    normal = unit(np.cross(q-p, Y))
    for point, rad in ((p, r), (q, b)):
        k.cyl(mat, point-.006*Y, point+.006*Y, rad, 16)
        for s in SIDES:
            k.cyl(GR, point+s*.006*Y, point+s*.008*Y, rad*.64, 14)
            k.cyl(SH, point+s*.008*Y, point+s*.011*Y, rad*.26)
    for s in SIDES:
        k.bar(BELT, p+s*normal*r, q+s*normal*b, .011, .004)


def fasteners(k, pts, normal, r=.004, m=GR):
    for p in np.asarray(pts):
        k.cyl(m, p, p+.0024*normal, r, 10)
        k.cyl(SH if m!=SH else BK, p+.0024*normal, p+.0035*normal, r*.53, 10)


def slotted(k, m, start, end, v, width, th=.006, count=4, margin=.007):
    """Plate strip with actual rounded slots milled through. v runs across the strip."""
    a, b = np.asarray(start), np.asarray(end)
    u = unit(b-a)
    v = unit(v-u*(v@u))
    normal = np.cross(u, v)
    l, h = np.linalg.norm(b-a)/count/2, width/2
    rx, ry = l-margin, h-margin
    r = min(rx, ry)
    assert r>0
    # Four quarter circles, with intervening flats for elongated apertures.
    phi = np.concatenate([np.linspace(i*np.pi/2, (i+1)*np.pi/2, 5) for i in range(4)])
    corner = np.repeat([[1, 1], [-1, 1], [-1, -1], [1, -1]], 5, axis=0)
    inner = corner*[rx-r, ry-r]+r*np.c_[np.cos(phi), np.sin(phi)]
    outer = inner/np.max(np.abs(inner/[l, h]), axis=1)[:, None]
    outer[2::5]=corner[2::5]*[l, h]
    keep = np.linalg.norm(inner-np.roll(inner, 1, axis=0), axis=1)>1e-8
    loop = np.vstack((outer[keep], inner[keep]))@np.array([u, v])
    n = len(loop)//2
    faces = []
    for i in range(n):
        j = (i+1)%n
        faces.extend([[i, i+n, j+n, j], [i+2*n, j+2*n, j+3*n, i+3*n],
                      [i, j, j+2*n, i+2*n], [i+n, i+3*n, j+3*n, j+n]])
    for i in range(count):
        k.add(m, np.vstack((loop-normal*th/2, loop+normal*th/2))+a+u*(2*i+1)*l, faces)


def strip(k, p, q, n, mat, width=.013, pitch=.018):
    """Flush LED tape with discrete lenses."""
    p, q = np.asarray(p), np.asarray(q)
    k.bar('rb_pale', p, q, width, .004)
    v = unit(q-p)
    for c in np.linspace(p+.006*v, q-.006*v, max(2, int(np.linalg.norm(q-p)/pitch))):
        k.bar(mat, c+.003*n-v*.005, c+.003*n+v*.005, width*.78, .005)


def glyphs(team, ch):
    if team in ('4039', '2056', '4678'):
        if ch=='6':
            return [digit('6', True)[0], [(0, .34), (0, .91), (.08, 1), (1, 1)]]
        if ch=='9':
            return [digit('9', True)[0], [(1, .66), (1, .08), (.92, 0), (0, 0)]]
        if ch=='3':
            return [[(-.09, 1), (.88, 1), (1, .93), (1, .59), (.85, .5), (.18, .5)],
                    [(.55, .5), (.88, .5), (1, .41), (1, .07), (.89, 0), (-.09, 0)]]
        if ch=='7': return [[(-.09, 1), (1, 1), (1, .92), (.47, -.09)]]
        return digit(ch, True)
    if ch=='7':
        return [[(-.09, 1), (1, 1), (1, .91), (.28, -.07)]]
    if ch=='9':
        return [digit(ch, False)[0], [(1, .78), (1, .39), (.94, .22), (.8, .08), (.56, 0), (.27, 0), (.06, .07), (-.02, .17)]]
    return digit(ch, False)


def numbers(k, team, normal, tangent, face, offset):
    width, height, stroke, pitch, lean = {
        '2056':(.071, .071, .0165, .098, .15), '9785':(.042, .077, .018, .071, 0),
        '4678':(.05, .077, .024, .085, .33), '4476':(.051, .073, .023, .084, .19),
        '8729':(.052, .075, .021, .081, .045), '4039':(.056, .08, .021, .091, .31),
    }[team]
    for j, ch in enumerate(team):
        mid = offset + (j - 1.5)*pitch
        paths = glyphs(team, ch)
        if team == '4476' and ch == '4':
            paths.append([(.43, 0), (1.13, 0)])
        def place(x, z, layer):
            u = mid + x + lean*z
            return ((face + .0031 + layer*.0003 - .0013*(z/.051)**2)*normal
                    + u*tangent + (.103 + z - .003*np.cos(7*u))*Z)

        for layer, path in enumerate(paths):
            if team in ('2056', '4039', '4678') and path[0]==path[-1]:
                # Independent inside/outside corner radii keep the counters open
                # on the heavy 4678 vinyl, even where the stroke turns tightly.
                lo, hi = (np.array([min(z for x, z in path), max(z for x, z in path)])-.5)*height
                def rounded(inset, r):
                    V = []
                    for k0, (i, l) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
                        for a in np.linspace(k0*np.pi/2, (k0+1)*np.pi/2, 4):
                            x = i*(width*.5+inset-r)+r*np.cos(a)
                            z = (hi+lo)/2+l*((hi-lo)/2+inset-r)+r*np.sin(a)
                            V.append(place(x, z, layer))
                    return V
                outside = rounded(stroke/2, .011 if team=='2056' else .008)
                inside = rounded(-stroke/2, .003)
                for i in range(len(inside)):
                    k.extrude('rb_sewn', [outside[i-1], outside[i], inside[i], inside[i-1]], normal*.0008)
                continue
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
                sections.append([place(x, z, layer) for x, z in (center-side, center+side)])
            for left, right in zip(sections, sections[1:]):
                k.extrude('rb_sewn', [*left, *right[::-1]], normal*.0008)


def bumpers(k, r):
    mat = PAD.get(r.team, 'rb_pad_claret')
    f = r.frame/2 + BUMPER_T
    h = f - .043
    # Sweep a padded profile along each straight and around the next corner.
    profile = [(-.044, -.034), (-.039, -.053), (-.026, -.062), (.012, -.064),
               (.028, -.061), (.038, -.053), (.042, -.041), (.0435, -.024), (.044, 0),
               (.0435, .027), (.042, .041), (.038, .052), (.029, .061), (.012, .064),
               (-.027, .062), (-.04, .053), (-.044, .034)]
    for i, n in enumerate((X, Y, -X, -Y)):
        t = np.cross(Z, n)
        off = {'2056':.0, '9785':-.174 if i==3 else -.155, '4678':-.106 if i==2 else -.116, '4476':-.061, '8729':.159, '4039':0}[r.team]
        seam = {'9785':.034, '4678':.035, '8729':-.044, '4476':.169}.get(r.team, -.233)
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
        if r.team == '4039':
            # Wrapped repair patches stop just short of the top and bottom welts.
            patch, rest = [], []
            for quad in faces:
                j, l = divmod(quad[0], m)
                (patch if abs(path[j][2]) > end-.012 and 4<=l<12 else rest).append(quad)
            for fabric, quads in (('rb_pad_patch', patch), (mat, rest)):
                used, remap = np.unique(quads, return_inverse=True)
                k.add(fabric, np.array(verts)[used], remap.reshape(-1, 4).tolist())
        else:
            k.add(mat, verts, faces)
        for d in (-.008, .008):
            u = seam + d
            cable(k, mat, [n*(h + a + .0006) + t*u + Z*(.103 + z - .003*np.cos(7*u)) for a, z in profile[4:14]], .00145, t)
        if r.alliance=='red':
            # Exposed dark fold recessed in the groove between the two sleeves.
            cable(k, 'rb_pad_fold', [n*(h+.89*a)+t*seam+Z*(.104+.9*z)
                                   for a, z in profile[4:14]], .0022, t)
        numbers(k, r.team, n, t, f, off)


def marking(k, rng, p, u, v, w, h, mat, count=10):
    """Unlettered short strokes suggesting a line of type at broadcast scale."""
    a = w/count
    for j in range(count):
        c = p + (j-(count-1)*.5)*a*u
        if rng.uniform()<.12:
            continue
        for x, y, b, d in ((-.27, 0, .17, .45), (.22, 0, .11, .34), (.03, rng.choice([.32, 0, -.31]), .32, .117)):
            q = c + x*a*u + h*y*v
            k.sheet(mat, [q+u*a*b*i+v*h*d*l for i, l in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def stencil(k, team, p, u, v, h, mat):
    """Small, planar version of the racing digits on a rigid plate."""
    for j, ch in enumerate(team):
        for i, path in enumerate(glyphs(team, ch)):
            for a, b in zip(path, path[1:]):
                def point(x, z):
                    return p + h*((j-1.5)*.88+(x-.5)*.56+(.24 if team=='4678' else 0)*(z-.5)
                                  + (np.sign(j-1.5)*.22 if team=='4678' else 0))*u+h*(z-.5)*v
                start, end = point(*a), point(*b)
                d = unit(end-start)
                w = np.cross(np.cross(u, v), d)*h*.129
                k.sheet(mat, [start+w-d*h*.068, end+w+d*h*.068, end-w+d*h*.068, start-w-d*h*.068][::-1])


def channel(k, a, b, v, mat=AL):
    """Two rows of punched holes in formed C channel. u cross v faces out.
    Batch the perforated web with open cell boundaries and continuous returns.
    """
    a, b = np.asarray(a), np.asarray(b)
    u = unit(b-a)
    v = unit(v-u*(u@v))
    n = np.cross(u, v)
    length = np.linalg.norm(b-a)
    count = int(round(length/.014))
    pitch = length/count
    w, th = .039, .0024
    angle = np.arange(8)*np.pi/4
    circle = np.c_[np.cos(angle), np.sin(angle)]
    cell = circle/np.max(np.abs(circle), axis=1)[:, None]*[pitch*.5, w*.25]
    d = np.vstack((cell, .00365*circle))@np.array([u, v])
    shape = np.vstack((d, d-th*n))
    faces = []
    for i in range(8):
        j = (i+1)%8
        faces.extend([[i, j, j+8, i+8], [i+16, i+24, j+24, j+16], [i+8, j+8, j+24, i+24]])
    for s in SIDES:
        base = a+v*s*w/4
        for i in range(count):
            k.add(mat, shape+base+u*(pitch*(i+.5)), faces)
        p = a+v*s*w*.49
        k.extrude(mat, [p, p+u*length, p+u*length-.019*n, p-.019*n], s*v*.002)
    for p in (a, b):
        k.sheet(mat, [p+v*s*w/2-n*t*th for s, t in ((-1, 0), (1, 0), (1, 1), (-1, 1))])


def note_parts(hold):
    """Preview-only dynamic game piece. The simulator supplies its own notes."""
    j, p, axis = hold
    u, v = Y, np.cross(axis, Y)
    k = Shop()
    angles = np.arange(49)*np.pi/24
    centers = p+.1525*(np.outer(np.cos(angles), u)+np.outer(np.sin(angles), v))
    k.tube(OR, centers, [.0255]*len(angles), n=14, ref=axis, caps=(False, False))
    parts = k.parts()
    if j:
        parts[0]['joint'] = j
    return parts
