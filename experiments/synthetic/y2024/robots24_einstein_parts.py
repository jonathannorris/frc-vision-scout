"""Pads, type and machined parts for the Einstein machines. Metres."""
import numpy as np

from robot_kit import BUMPER_T
from y2025.robots25_parts import Shop, chassis, finish, digit, X, Y, Z, CF, SH
from y2024.robots24_parts import Robot, MATERIALS as STOCK, cable, unit

SKY, NAVY, ROYAL = 'rb_azure', 'rb_deepblue', 'rb_anodized'
WINE, FOAM, RUBBER = 'rb_crimson', 'rb_foam', 'rb_rubber'
UV, SNOW = 'led_indigo', 'led_polar'
PAD = {'294':'scarlet', '1323':'ruby', '254':'carmine', '1690':'lake', '4522':'marine', '321':'union'}
MATERIALS = {
    **STOCK,
    SKY: finish((.16, .333, .88), .49, metallic=.15, emission=.58),
    NAVY: finish((.014, .034, .165), .37, metallic=.32, coat=.18),
    ROYAL: finish((.028, .106, .54), .37, metallic=.35, coat=.25),
    'rb_graphite': finish((.049, .047, .056), .36, metallic=.3, coat=.22),
    'rb_web':finish((.054, .124, .638), .51, emission=.52),
    WINE: finish((.144, .008, .015), .39, metallic=.21, coat=.27),
    'rb_cast': finish((.255, .271, .295), .5, metallic=.45, worn=dict(rough=.4, tone=.69)),
    FOAM: finish((.139, .133, .13), .88, worn=dict(tone=.54)),
    RUBBER: finish((.021, .022, .025), .78),
    'rb_cream': finish((.88, .668, .364), .56, emission=.25, worn=dict(tone=.47, scale=68)),
    'rb_pad_shadow':dict(STOCK['rb_pad_blue'], color=(.008, .023, .113)),
    UV:finish((.32, .29, 1.), emission=245.),
    SNOW:finish((.86, .9, 1.), emission=169.),
}
for name, color in zip(PAD.values(), ((.526, .031, .028), (.462, .022, .027), (.49, .023, .032),
                                      (.025, .112, .58), (.022, .086, .446), (.026, .088, .518))):
    MATERIALS['rb_pad_'+name] = dict(STOCK['rb_pad_red' if color[0] > .4 else 'rb_pad_blue'],
                                     color=color, emission=.13 if color[0] > .4 else .26)


class Machine(Robot):
    def __init__(self, team, frame):
        self.team, self.frame = team, frame
        self.alliance = 'red' if team in ('294', '1323', '254') else 'blue'
        self.rng = np.random.default_rng(int(team))
        self.kits, self.at = {None: Shop()}, {}
        self.base = self.kits[None]
        pads(self)
        chassis(self)


def paths(team, ch):
    if team == '1323':
        if ch == '1':
            return [[(.05, .96), (.6, .96), (.6, 0)], [(-.02, 0), (1.12, 0)]]
        if ch == '3':
            return [[(-.11, 1), (.91, 1), (1, .93), (1, .067), (.91, 0), (-.11, 0)], [(.99, .5), (.18, .5)]]
    if team == '4522':
        if ch == '4': return [[(0, 1.1), (0, .43), (1, .43)], [(1, 1.1), (1, -.11)]]
        if ch == '5': return [[(1.1, 1), (0, 1), (0, .51), (.93, .51), (1, .45), (1, .06), (.94, 0), (-.1, 0)]]
    if ch == '9':
        return [digit(ch, False)[0], [(1, .77), (1, .44), (.94, .26), (.79, .11), (.56, .02), (.32, 0), (.06, 0)]]
    if ch == '5':
        return [[(1.05, 1), (.1, 1), (.04, .54), (.59, .57), (.84, .51), (.98, .37), (1, .23), (.89, .10), (.69, .016), (.45, 0), (.21, .02), (-.02, .11)]]
    if ch == '4':
        return [[(.76, -.11), (.76, 1), (.63, 1), (-.03, .32), (-.03, .27), (1.18, .27)]]
    if ch == '2' and team not in ('1323', '4522'):
        return [[(-.01, .8), (.12, .92), (.34, .99), (.55, 1), (.8, .95), (.95, .84), (.98, .71),
                 (.91, .58), (.76, .45), (.02, .066), (.02, 0), (1.12, 0)]]
    return digit(ch, team in ('1323', '4522'))


def lettering(k, team, n, t, face, off):
    # Width and height are measured on the centre of the vinyl strokes.
    w, h, b, advance, shear = {
        '294': (.051, .073, .027, .095, .075), '1323':(.042, .076, .018, .068, 0),
        '254': (.054, .074, .025, .09, .31), '1690':(.045, .078, .017, .077, .112),
        '4522':(.072, .074, .019, .099, 0), '321':(.041, .071, .0165, .073, 0)
    }[team]
    for j, ch in enumerate(team):
        for layer, path in enumerate(paths(team, ch)):
            p = (np.array(path)-.5)*[w, h]
            d = np.diff(p, axis=0)
            d /= np.linalg.norm(d, axis=1)[:, None]
            a = np.c_[-d[:, 1], d[:, 0]]
            loop = path[0] == path[-1]
            left = np.vstack((a[-1 if loop else 0], a))
            right = np.vstack((a, a[0 if loop else -1]))
            v = (left+right)*(.5*b/np.maximum(.65, 1+(left*right).sum(1)))[:, None]
            def xyz(x, z):
                u = off+(j-(len(team)-1)*.5)*advance+x+z*shear
                return n*(face+.003+layer*.0005-.002*(z/.05)**2)+t*u+Z*(.104+z-.004*np.cos(7*u))
            edges = [[xyz(*a), xyz(*b)] for a, b in zip(p-v, p+v)]
            for idx, (lo, hi) in enumerate(zip(edges, edges[1:])):
                if team == '1690' and ch == '0' and n[1] == 1 and idx in (1, 2, 3):
                    # The loose tail on the camera-facing sleeve in late frames.
                    if idx == 1:
                        q = xyz(.01, -.037)
                        k.bar('rb_sewn', q, q+.007*n+.013*t-.038*Z, .011, .004)
                    continue
                k.extrude('rb_sewn', lo+hi[::-1], .00085*n)


def pads(r):
    """Continuous sweep, with a grooved sleeve joint on opposite sides.
    Sample more closely at the darts where the cover gathers around a corner.
    """
    k = r.base
    f = r.frame/2+BUMPER_T
    h = f-.043
    end = h-.049
    prof = [(-43, -36), (-39, -54), (-25, -62), (10, -64), (28, -61), (38, -54), (42, -44),
          (43, -29), (44, -8), (44, 18), (43, 36), (41, 48), (34, 57), (21, 63), (-22, 63), (-39, 54), (-43, 35)]
    cloth = 'rb_pad_'+PAD[r.team]
    vertices, faces = [], []
    for i, n in enumerate((X, Y, -X, -Y)):
        t = np.cross(Z, n)
        seam = -.218 if i%2 else None
        off = {'294':(-.076 if i == 1 else .048 if i == 2 else .03), '1323':-.029, '254':(.13 if i%2 else -.026), '1690':.0, '4522':.008, '321':-.013}[r.team]
        us = [*np.linspace(-end, end, 32, endpoint=False)]
        for s in (-1, 1):
            us.extend(s*(end-q) for q in (.008, .015, .022, .033, .048))
        if seam is not None:
            us.extend(seam+q for q in (-.013, -.007, -.003, 0, .003, .007, .013))
        path = [(n*h+t*u, n, u) for u in sorted(us)]
        for theta in np.arange(10)*np.pi/20:
            axis = n*np.cos(theta)+t*np.sin(theta)
            path.append(((n+t)*end+.049*axis, axis, end+.049*theta))
        for p, axis, u in path:
            sag = -.004*np.cos(7*u)+.0013*np.sin(31*u+i)
            corner = np.clip((abs(u)-end+.05)/.05, 0, 1)
            for j, (a, z) in enumerate(np.array(prof)*.001):
                fold = np.exp(-((abs(u)-end+.019+.17*z)/.007)**2)
                split = 0 if seam is None else np.exp(-((u-seam+.013*z)/.005)**2)
                bulge = .095 if r.team == '294' else .046
                scale = 1+bulge*corner-.13*fold-.19*split
                noise = .00085*np.sin(j*.73+u*51+i)+r.rng.uniform(-.00048, .00048)
                vertices.append(p+axis*a*scale+Z*(.104+z*scale+sag+noise))
        if seam is not None:
            for du in (-.008, 0, .008):
                m = cloth if du else ('rb_pad_fold' if r.alliance == 'red' else 'rb_pad_shadow')
                cable(k, m, [n*(h+a*(1 if du else .829))+t*(seam+du)+Z*(.104+z*(1 if du else .848))
                           for a, z in np.array(prof[4:14])*.001], .0016 if du else .0024, t)
        lettering(k, r.team, n, t, f, off)
    m = len(prof)
    for i in range(len(vertices)):
        j = i+1 if (i+1)%m else i+1-m
        faces.append([i, (i+m)%len(vertices), (j+m)%len(vertices), j])
    k.add(cloth, vertices, faces)


def wheel(k, p, r, w, mat=RUBBER, hub=CF):
    """Radiused tread and recessed hubs on a transverse shaft."""
    p = np.asarray(p)
    a = w/2
    b = min(.005, .15*w)
    k.tube(mat, [p+q*Y for q in (-a, -a+b, a-b, a)], [r-b, r, r, r-b], n=16)
    for s in (-1, 1):
        k.cyl(hub, p+s*a*Y, p+s*(a+.003)*Y, r*.54, 14)
        k.cyl(SH, p+s*(a+.003)*Y, p+s*(a+.006)*Y, r*.215, 10)


def band(k, m, a, b, normal, width, th):
    """Flat strap in an arbitrary plane, centred on a to b."""
    a, b = np.asarray(a), np.asarray(b)
    v = unit(np.cross(normal, b-a))*width/2
    k.extrude(m, np.array([a-v, b-v, b+v, a+v])-normal*th/2, normal*th)
