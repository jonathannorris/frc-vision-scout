"""Ontario provincial final, 2025. The wide camera is on the +Y side.
Foreground people are rigged models. Procedural surfaces fill the
distant tiers. All figures are generic and positions are in field metres.
"""
from __future__ import annotations

import numpy as np

import field25 as F25
import venue as VN
import people_kit
from y2025 import ontario25
from y2025.venue25_einstein import blocking, kit_build
from people import look, person

L, W, CX, CY = F25.L, F25.W, F25.CX, F25.CY
N = -np.pi / 2                                              # facing the far side, as seen from the camera: backs to us
STAFF = "shirt_royal"
QUIET = dict(shirt_black=6., shirt_navy=3., shirt_grey=1.2, shirt_white=.35, shirt_red=.45, shirt_blue=.6, shirt_maroon=.8)   # a crowd mostly in dark clothes

# Concentrate the downlight on the field. Short banks grazing the rails
# give aluminium highlights, long ones reflect in the polished aisle.
LIGHTS = [dict(loc=[x, y, 9.8], size=3.05, size_y=2.3, power=p*f, color=[.963, .974, 1.])
          for x, f in ((1.78, .92), (CX, 1.12), (L-1.78, .92))
          for y, p in ((-1.36, 4280.), (4.07, 6420.), (9.32, 4100.))]
LIGHTS += [dict(loc=[x, y, 5.79], size=1.43, size_y=.52, power=424., color=[.957, .978, 1.])
           for x in (4.4, L-4.4) for y in (2.68, 5.28)]
LIGHTS += [dict(loc=[x, 10.6, 4.7], size=3.5, size_y=.34, angles=[-1., 0, 0], power=355., spread=1.61, color=[.96, .974, 1.])
           for x in (2.6, 7., 11., 15.2)]
LIGHTS += [dict(loc=[CX, -2.55, z], angles=[1.29, 0, 0], size=w, size_y=h, power=p, spread=.89, color=[.984, .963, 1.])
           for z, w, h, p in ((3.26, 16., 1.48, 344.), (4.57, 19., 1.37, 315.))]
LIGHTS += [dict(loc=[x, CY, 4.86], size=.68, size_y=2.86, angles=[0, s*.62, 0], spread=1.55, power=205., color=[.97, .98, 1.])
           for x, s in ((2.34, -1), (L-2.34, 1))]
# Colour reflected from the LEDs on the basket and the inner truss.
LIGHTS += [dict(loc=[CX, 6.24, 1.596], size=.22, size_y=2.76, spread=1.94,
                power=24., color=[.033, .041, 1.]),
           dict(loc=[CX, .78, 1.566], size=.27, size_y=1.38, spread=2.11,
                power=3., color=[1., .22, .23])]
LIGHTS += [dict(loc=[CX, 8.53, 2.09], size=.46, size_y=.14, power=21., angles=[-.34, 0, 0], color=[.15, .255, 1.], spread=1.64),
           dict(loc=[CX, 8.85, 1.19], size=.14, size_y=1.39, power=15.2, angles=[-1.55, 0, 0], color=[.19, .24, 1.], spread=1.72),
           dict(loc=[CX, 12.27, 4.54], size=12., size_y=1.1, power=1116., angles=[-.84, 0, 0], color=[.94, .965, 1.], spread=1.72)]

# Reflected banks above each driver station and a cool shoulder light
# on the audience, facing back towards the camera.
LIGHTS += [dict(loc=[x, CY, 3.78], size=.74, size_y=4.86, angles=[0, s*.976, 0], power=632.,
                spread=1.47, color=[.99, .987, 1.]) for x, s in ((2.83, 1), (L-2.83, -1))]
LIGHTS += [dict(loc=[x, 11.7, 3.06], size=4.95, size_y=.31, angles=[.85, 0, 0], power=274.,
                spread=1.36, color=c) for x, c in ((5.45, [.54, .67, 1.]), (12.75, [1., .69, .65]))]
LIGHTS += [dict(loc=[x, 8.22, 3.1], size=2.43, size_y=.29, angles=[.17, 0, 0], power=173.,
                spread=1.54, color=[1., .976, .96]) for x in (3.75, 7.4, 10.6, 13.88)]

# Grazing fill from behind each reef makes the edges sparkle.
LIGHTS += [dict(loc=[x, CY, 3.93], size=.43, size_y=2.22, spread=1.52, angles=[0, s*1.13, 0],
                power=208., color=[.986, .978, 1.]) for x, s in ((.91, -1), (L-.91, 1))]
MATERIALS = {
    **ontario25.MATERIALS,
    "skirt": dict(color=(.004, .004, .005), rough=.94, specular=.06),
    "tabletop": dict(color=(.025, .024, .026), rough=.57),
    "dark_floor": dict(color=(.016, .016, .018), rough=.46, specular=.19),
    "ramp_yellow": dict(color=(.62, .485, .104), rough=.53),
    "ramp_black": dict(color=(.035, .033, .035), rough=.55),
    "console": dict(color=(.008, .007, .008), specular=.11, rough=.51),
    "braid": dict(color=(.013, .008, .006), rough=.76, specular=.18),
    "cap": dict(color=(.013, .013, .015), rough=.72),
    "trim": dict(color=(.25, .243, .24), metallic=.59, rough=.24),
    "shirt_royal": dict(color=(.042, .127, .698), rough=.77),
    "shirt_ink": dict(color=(.006, .006, .008), rough=.79),
    "small_display": dict(color=(.071, .13, .24), emission=7.),
    "tape_blue_grey": dict(color=(.074, .14, .365), rough=.52),
}

GAIN, DIM = .88, .223


def people_light(job):
    """Separate kit gains for each pool of light. Reuse the same UV images."""
    mats = job['materials']
    gains = dict(fans=.65, farfolk=.51, endfolk=.91, nearfolk=1.096, wing=.72)
    for obj in job['static'] + job['movers']:
        zone = obj['name'].split('_')[0]
        gain = gains.get(zone)
        if gain is None:
            continue
        for i, m in enumerate(obj.get('mats', [])):
            if not m.startswith('kit~'):
                continue
            # Keep denim and black trousers dark independently of the shirts.
            trousers = zone == 'nearfolk' and (
                obj['name'].endswith('pelvis') or '_thigh' in obj['name'] or '_shin' in obj['name']
            ) and ('~ref~' in m or 'shirt_ink' in m or 'shirt_royal' in m)
            key = ('legs' if trousers else zone)+'_'+m
            if key not in mats:
                spec = dict(mats[m]['person'])
                f = gain*(.304 if trousers else 1.)
                if zone == 'nearfolk' and '~hair~' in m:
                    f *= .47
                if zone == 'nearfolk' and '~head~' in m:
                    f *= .74
                if '~body~' in m:
                    f *= .55 if zone == 'nearfolk' else .76
                if '~head~' in m and zone in ('endfolk', 'farfolk'):
                    f *= 1.48 if zone == 'endfolk' else 1.22
                if m.endswith('~far') and zone == 'farfolk':
                    f *= 1.22 if '~head~' in m else 2.43
                spec['gain'] *= f
                if 'dye' in spec:
                    c = np.array(spec['dye'])
                    desat = .09 if zone == 'nearfolk' else .24
                    spec['dye'] = ((c*(1-desat)+c.mean()*desat)*(2.41 if zone == 'nearfolk' else 1.21)).tolist()
                mats[key] = dict(mats[m], person=spec, specular=.047 if zone == 'fans' else .17)
            obj['mats'][i] = key


def field_materials(folder, static, seed):
    return ontario25.field_materials(folder, static, seed)


def crowd(bag, rng, p0, along, back, rows, cols, z0, rise, run=.85, step=.56, fill=.95, shirts=None, face=0., standing=.06, aisle=8.5):
    """Seat rows beginning at p0, with unit vectors along and behind the row."""
    names = list(VN.SHIRTS)
    w = np.array([5. if shirts and s in shirts else 1. for s in names])
    w *= [QUIET.get(q, .30) for q in names]
    w /= w.sum()
    along, back = np.asarray(along, float), np.asarray(back, float)
    for r in range(rows):
        z = z0 + r * rise
        a = np.asarray(p0, float) + back * run * r
        mid, wide = a + along * step * cols / 2, step * cols + .4
        yaw = np.arctan2(along[1], along[0])
        if z > 0:
            bag.box("riser", *(mid + back * run * .5), 0., wide, run, z, yaw)
            bag.box("seat_dark", *(mid + back * .30), z, wide, .38, .41, yaw)
        group, until = None, -1
        for c in range(cols):
            if c >= until:
                until = c + int(rng.integers(2, 9))
                group = str(rng.choice(names, p=w)) if rng.random() < .75 else None
            q = a + along * (c * step + rng.normal(0, .05)) + back * .28
            if (c * step) % aisle < .9 or rng.random() > fill:
                continue
            up = rng.random() < standing
            person(bag, rng, *q, face + rng.normal(0, .16), "stand" if up else "sit", VN.far(look(rng, shirt=group)), z=z, seat=.42, low=True)


def tablet(b, x, y, yaw):
    f = VN.Frame(x, y, yaw)
    b.tube('tripod', [f((0, 0, z)) for z in (.0, 1.01)], [.021]*2)
    b.box('tripod', x, y, .0, .34, .38, .025, yaw)
    b.box('trim', x, y, .955, .075, .395, .145, yaw)
    b.box('console', *f((-.044, 0, .966)), .018, .362, .118, yaw)
    for j in range(2):
        b.box('small_display', *f((-.054, .086*(-1)**j, .989)), .005, .148, .049, yaw)
    b.tube('console', [f(p) for p in ((0, .13, 1.), (-.03, .08, .69), (.02, .05, .15), (-.19, .13, .02))], [.009]*4, 6)


def badge(b, f):
    for s in (-1, 1):
        b.tube('shirt_maroon', [f((.04, s*.1, 1.48)), f((.213, .021, 1.18))], [.009]*2, 5)
    for z, w, x, m in [(1.064, .09, .212, 'paper'), (1.13, .085, .22, 'shirt_blue'), (1.092, .056, .22, 'tripod')]:
        b.box(m, *f((x, .021, z)), .007, w, .113 if m == 'paper' else .019, f.yaw)


def far_side(rng):
    b, folk = VN.Bag(), VN.Bag()
    for x0, x1 in ((1.15, 4.96), (5.08, 8.28), (8.55, 12.55), (12.7, 16.38)):
        VN.table(b, rng, x0, x1, -4.49, depth=.79, h=.93)
        for x in np.arange(x0+.29, x1-.2, .626):
            lk = look(rng, shirt=str(rng.choice([STAFF, STAFF, 'shirt_black', 'shirt_navy', 'shirt_red'])), kind='staff')
            person(folk, rng, x, -5.15, -N+rng.normal(0, .22), 'stand' if rng.random() < .45 else 'sit', lk, seat=.51, low=True)
            b.box('console', x, -4.33, .93, .284, .036, .17, rng.normal(0, .19))
            if rng.random() < .55:
                b.ball('trim', (x-.22, -4.31, 1.044), (.038, .038, .125), 7, 5)
                b.box('paper', x-.22, -4.27, 1.093, .056, .011, .055)
            b.box('trim', x+.075, -4.305, .992, .03, .023, .013)
            b.box('paper', x, -4.197, .934, .26, .155, .014, .276*np.sin(x))
    # People at the rail leave the officials a narrow passage.
    for x in np.r_[np.arange(-.85, 8.45, .538), np.arange(9.32, 18.8, .55)]:
        if rng.random() < .18:
            continue
        shirt = str(rng.choice([STAFF, 'shirt_navy', 'shirt_black', 'shirt_black', 'shirt_red', 'shirt_yellow']))
        person(folk, rng, x, -3.49+rng.normal(0, .123), -N+rng.normal(0, .4), 'sit',
               look(rng, shirt=shirt, pants='pants_black'), seat=rng.uniform(.086, .35))
    for x, y, s, kind, arms in [(11.12, -1.16, STAFF, 'staff', 'tablet'), (12.61, -1.48, None, 'referee', 'down'),
                           (9.98, -1.96, 'shirt_yellow', 'staff', 'folded'), (2.17, -1.17, STAFF, 'staff', 'tablet'),
                           (3.5, -1.44, None, 'referee', 'hips'), (7.47, -1.71, 'shirt_black', 'student', 'down'),
                           (5.23, -2.93, 'shirt_black', None, 'pockets'), (10.25, -3., 'shirt_red', 'staff', 'hips'),
                           (14.6, -2.62, 'shirt_blue', None, 'photo')]:
        lk = look(rng, shirt=s, kind=kind, arms=arms, pants='pants_black')
        lk.update(top='tee', stride=False, h=rng.uniform(1.58, 1.762), lean=rng.uniform(.025, .147))
        p = person(folk, rng, x, y, -N+rng.normal(0, .226), lk=lk)
        if s == STAFF or kind == 'referee':
            badge(b, p.F)
    for x in (9.89, 11.06, 2.19):
        tablet(b, x, -.72, -N)
    # The lowest row, standing team sections at the two edges of the hall.
    for x in np.arange(-6.4, L+6.4, .457):
        c = 'shirt_green' if x > 20.79 else 'shirt_yellow' if x > 18.1 else 'shirt_red' if -1. < x < 1. else 'shirt_black'
        for row in range(2):
            person(folk, rng, x+.235*row, -6.19-row*.69+rng.normal(0, .07), -N+rng.normal(0, .23), 'stand',
                   VN.far(look(rng, shirt=c if rng.random() < .79 else 'shirt_black')), z=.13*row, low=True)
    for x in (16.638, 17.38, 17.92, 18.5, 19.12, 20.086, 20.88, 21.58):
        shirt = 'shirt_yellow' if x < 20.3 else 'shirt_green'
        person(folk, rng, x, -5.01, -N-.346, lk=look(rng, shirt=shirt, kind='student'), low=True)
    b.box('dark_floor', CX, -9., 0., 46, 17.6, .004)
    b.box('skirt', CX, -7.49, 0., 36, .045, .93)
    return b.objects('far')+folk.objects('farfolk')+ontario25.stands()


def ends(rng, teams):
    b, folk, wing = VN.Bag(), VN.Bag(), VN.Bag()
    colour = {'3683': 'shirt_green', '1285': 'shirt_black', '4476': 'shirt_yellow',
              '7902': 'shirt_blue', '4678': 'shirt_black', '2056': 'shirt_blue'}
    for al, s in (('blue', 1), ('red', -1)):
        def place(x, y):
            return (x, y) if s > 0 else (L-x, W-y)
        yaw = 0 if s > 0 else np.pi
        for i, t in enumerate(teams[al]):
            c = CY+(i-1)*1.827
            for j, d in enumerate((-.61, -.041, .509, .362)):
                lk = look(rng, shirt=colour[t] if j != 3 else 'shirt_navy', kind='student',
                        arms=('tablet', 'down', 'hips', 'folded')[j])
                lk.update(h=rng.uniform(1.586, 1.824), lean=rng.uniform(.036, .186), top='tee', stride=False)
                x, y = place(-rng.uniform(.61, .734)-.59*(j == 3), c+d+rng.normal(0, .04))
                fig = person(folk, rng, x, y, yaw+rng.normal(0, .213), lk=lk, motion='watch')
                if j < 3:
                    badge(b, fig.F)
                    # White patches on fabric and a monitor at each station.
                    for e in (-.034, .034):
                        p = fig.F((.165, e, 1.308))
                        b.box('paper', *p, .008, .047, .027, fig.F.yaw)
                    b.box('console', *place(-.344, c+d), .972, .04, .253, .108)
                    b.box('small_display', *place(-.372, c+d), .99, .009, .235, .084)
        for y, turn in ((.35, .95), (W-.35, -.95)):
            for k in range(2):
                person(folk, rng, *place(-.11+k*.75, y+(-.55 if y < 1 else .55)*(1+.3*k)), yaw+turn+rng.normal(0, .1),
                       lk=look(rng, shirt=colour[teams[al][0 if y < 1 else 2]], arms='down'))
        for y in np.arange(-5.58, 13.83, .475):
            for r in range(2):
                lk = VN.far(look(rng, shirt=str(rng.choice(('shirt_black', 'shirt_black', 'shirt_navy', 'shirt_maroon', STAFF)))))
                person(wing, rng, *place(-3.38-r*.67+rng.normal(0, .09), y+r*.24), yaw+rng.normal(0, .32), lk=lk, z=.135*r, low=True)
        b.box('skirt', *place(-3., CY), 0., .04, 23, 1.02)
        # Yellow sill inside each slanted chute.
        for y, a in ((.598, .942), (W-.598, -.942)):
            b.box('ramp_yellow', *place(.786, y), .121, .041, 1.87, .045, a)
        b.box('dark_floor', *place(-6.6, CY), -.014, 11., 23, .009)
        for j in range(7):
            # People waiting just outboard of the coral stations.
            y = -.96-j*.484
            c = 'shirt_yellow' if al == 'red' else 'shirt_navy'
            person(wing, rng, *place(-.36+.6*(j%2), y), yaw+1.07,
                   lk=VN.far(look(rng, shirt=c if j%3 else 'shirt_black')), low=True)
    return b.objects('ends')+folk.objects('endfolk')+wing.objects('wing')+ontario25.windows()


def camera_crew(b, folk, rng):
    for x, y, a, shirt in ((15.99, 9.22, N-.31, 'shirt_ink'), (2.89, 9.11, N+.324, 'shirt_grey')):
        VN.camera_rig(b, x, y, a)
        f = VN.Frame(x, y, a)
        lk = look(rng, shirt=shirt, pants='pants_black', kind='staff', arms='operate')
        lk.update(grips=[f((-.22, .12, 1.48)), f((-.49, -.23, 1.11))], h=1.76, b=1.14, lean=.257, turn=.025,
                  stride=False, top='hoodie', woman=False, patch=None)
        op = person(folk, rng, *f((-.678, .063, 0))[:2], a, lk=lk, motion='operate')
        op.foot0[1][1] += .116
        op.foot0[-1][1] -= .079
        for side in (-1, 1):
            b.ball('tripod', op.F((.154, side*.093, 1.622)), .057)
        b.tube('tripod', [f((-.04, .0, 1.59)), f((.04, 0, 1.693)), f((.31, 0, 1.693))], [.014]*3)
        b.tube('console', [f((.08, 0, 1.693)), f((.31, 0, 1.693))], [.034]*2)
        b.tube('console', [f((-.21+.062*np.sin(11*t), .11, 1.42-1.39*t)) for t in np.linspace(0, 1, 25)], [.011]*25, 6)
    # A kneeling still photographer and a standing shoulder camera operator.
    # Pose the cameras with the torso so the hand grips follow the lens.
    for kneel, x, y, yaw in ((True, 8.046, 9.72, N+.79), (False, 13.09, 10.073, N+.423)):
        lk = look(rng, shirt='shirt_ink', pants='pants_black', kind='staff', arms='photo')
        lk.update(woman=False, b=1.14, h=1.742, top='hoodie', stride=False, turn=0., lean=.156, patch=None)
        fig = person(folk, rng, x, y, yaw, lk=lk, motion='coach')
        # The roving crew change sides in the gaps between plays. Use
        # the Houston pose interpolation with headings measured from -Y.
        if kneel:
            path = [(0, 8.05, .73), (55, 8.05, .46), (61, 8.05, .31), (104, 8.05, .24),
                  (114, 8.05, .61), (124, 8.05, .09), (131, 8.05, -.13), (140, 12.71, -.42),
                  (149, 12.71, -.35), (153, 12.06, -.68), (165, 12.06, -.63)]
        else:
            path = [(0, 13.29, .48), (11.5, 13.29, .27), (19, 16.73, -.52),
                  (70, 16.73, -.96), (114, 16.73, -.52), (166, 16.73, -.58)]
        blocking(fig, [(t, u, a-np.pi) for t, u, a in path])
        fig.step = .159
        rig = VN.Bag()
        if kneel:
            # One foot behind the hip, opposite knee raised.
            fig.knee_pole[-1] = np.array([.61, -.2, -1.])
            base = fig.motion.state

            def crouch(t):
                state = base(t)
                k = np.interp(t, [128., 130.5, 141., 143.], [1., 0., 0., .42])
                state['bob'] -= .459*k
                state['lean'] += .236*(1.-k)
                state['nod'] = -.11-state['lean']
                state['foot'][-1] += k*np.array([-.478, -.076, .045])
                state['foot'][1] += k*np.array([.433, .125, 0.])
                return state
            fig.motion.state = crouch
            rig.tube('shirt_maroon', [(-.151, -.14, .119), (-.19, -.086, .247), (-.112, .139, .53), (.096, .136, .562), (.26, .081, .49)], [.017]*5)
            rig.box('tripod', .225, 0, .568, .132, .207, .145)
            rig.tube('console', [(x_, 0, .64) for x_ in (.28, .392, .514, .531)], [.063, .065, .072, .074], 12)
            rig.tube('trim', [(.442, 0, .64), (.453, 0, .64)], [.071]*2, 12)
        else:
            rig.box('tripod', .11, -.167, .519, .534, .205, .217)
            rig.box('console', -.191, -.167, .54, .116, .198, .183)
            rig.box('trim', -.252, -.167, .602, .009, .143, .021)
            rig.tube('console', [(.35, -.167, .64), (.59, -.167, .64)], [.082, .102], 10)
            rig.tube('tripod', [(0., -.17, .708), (0., -.17, .785), (.346, -.17, .785)], [.013]*3, 6)
            rig.tube('tripod', [(.176, -.17, .785), (.384, -.17, .785)], [.031]*2, 8)
            rig.box('console', .163, -.026, .641, .163, .121, .082)
        for m in rig.v:
            v = np.array(rig.v[m])
            if not kneel:
                v = (v-[0., 0., .63])*[.8, .8, .75]+[.056, -.071, .613]
            fig.pieces.setdefault('torso', {})[m] = (v, rig.f[m])
        # Plain fabric cap with a single rear adjustment tab.
        hat = VN.Bag()
        head = fig.coat.get('head', {}).get('verts')
        top = np.max(head[:, 2]) if head is not None else .276
        hat.ball('cap', (.012, 0., top-.049), (.115, .104, .083), 16, 9, keep=lambda p: p[2] > -.019)
        hat.ball('cap', (.13, 0., top-.071), (.091, .097, .011), 16, 4)
        hat.box('trim', -.102, .0, top-.065, .006, .054, .018)
        for m in hat.v:
            fig.pieces.setdefault('head', {})[m] = (np.array(hat.v[m]), hat.f[m])


def aisle(b, rng):
    # Interlocking cord covers, raised at the centre, and the leads they protect.
    for x in (14.55, 12.42, 9.36, 8.21, 7.15, 5.56, 4.0, 2.15):
        u = np.array([-.33, -.231, .232, .33])
        z = [.012, .069, .069, .012]
        for j in range(3):
            b.add('ramp_yellow', [(x+u[k], W+v, z[k]) for k, v in ((j, .18), (j, .52), (j+1, .52), (j+1, .18))], [[0, 1, 2, 3]])
        for side in (.157, .546):
            b.box('ramp_black', x, W+side, .002, .749, .041, .039)
    for x in (12.85, 4.55):
        b.box('sign_white', x, W+.17, .07, 1.02, .05, .36)
        b.box('trim', x, W+.198, .073, 1.023, .01, .031)
        b.box('trim', x, W+.201, .405, 1.07, .013, .029)
        for k in range(15):
            b.box('ramp_black' if k%2 else 'ramp_yellow', x-.49+k*.07, W+.31, .011, .067, .09, .021, .42)
    for x in (2.935, 15.28, 5.905):
        b.box('sign_white', x, W+.346, .0, .25, .205, .357)
        b.box('ramp_black', x, W+.458, .074, .096, .021, .061)
        b.box('trim', x, W+.459, .228, .174, .014, .046)
        b.box('console', x, W+.467, .245, .102, .014, .015)
    b.box('ramp_black', 8.456, 10.88, -.009, .432, 4.52, .056)
    b.box('ramp_yellow', 8.454, 10.88, .049, .203, 4.5, .013)
    for j in range(17):
        b.box('ramp_black', 8.51, 8.87+j*.251, .061, .021, .109, .003)
    for i in range(8):
        c = np.array([CX+(-.91 if i < 6 else .72)+rng.normal(0, .21), W+.411+rng.normal(0, .087), .019])
        t = np.linspace(.0, 5*np.pi, 51)
        r = rng.uniform(.106, .185)
        pts = c+np.c_[r*np.cos(t)*1.65+rng.normal(0, .013, len(t)), r*np.sin(t)*.836, .014*t/np.pi+.012]
        b.tube('console' if i%4 else 'rubber_mat', pts, [.012]*len(t), 5)
    for x0, x1 in ((1.3, 7.88), (9.52, 16.06)):
        for i in range(4):
            t = np.linspace(0, 1, 76)
            q = np.c_[x0+(x1-x0)*t, W+.298+.033*i+.105*np.sin(18*t+i), .019+.006*np.cos(12*t)]
            b.tube('console' if i != 1 else 'ramp_black', q, [.011]*len(t), 6)
    for x in (15., 13.89, 10.25, 6.43, 5.15, 2.53):
        b.box('edge_mat', x, 8.803, -.006, .607, .36, .013, rng.normal(0, .08))
    for x in (3.61, 6.92, 8.06, 9.92, 11.8, 15.12):
        b.box('ramp_black', x, 10.5, -.019, .012, 3., .001)
    for x in (9.68, 11.94, 3.9):
        b.box('tape_blue_grey', x, 9.02, .011, .058, .924, .005)
    b.box('ramp_black', CX, 9.287, -.019, 14.39, .025, .002)


def near_side(rng):
    b, folk, fans = VN.Bag(), VN.Bag(), VN.Bag()

    def stand(x, y, a, h, arms, shirt=STAFF, lean=.067, woman=False, marks=None):
        lk = look(rng, shirt=shirt, kind='staff' if shirt else 'referee', pants='pants_black', arms=arms)
        lk.update(h=h, b=1.075, woman=woman, top='tee', stride=False, lean=lean, turn=-a*.65, patch=None)
        if shirt == STAFF:
            lk['shirt_print'] = [(.011, .142, .203, .017), (.016, .117, .252, .018), (-.063, .032, .038, .051),
                               (-.021, .022, .043, .017), (.082, .034, .056, .032), (.061, -.024, .062, .013),
                               (-.049, -.094, .066, .027), (.006, -.102, .032, .018), (.031, -.132, .14, .02)]
            lk['shirt_print'] += [(-.085+.025*i, .135, .012, .027) for i in (1, 2, 4, 5, 6, 8)]
            kit_build(lk, x, y, 'Female_Adult_08' if woman else 'Male_Adult_11')
        fig = person(folk, rng, x, y, N+a, lk=lk, motion='coach' if marks else 'watch')
        if marks:
            fig.foot0[1][1] += .079
            fig.foot0[-1][1] -= .042
            blocking(fig, [(t, u, tau-np.pi) for t, u, tau in marks])
        return fig

    stand(13.59, 9.127, -.238, 1.736, 'tablet', None)
    stand(14.71, 9.32, -.36, 1.698, 'tablet', lean=.174)
    tablet(b, 14.356, 8.97, N-.14)
    stand(10.236, 8.889, .448, 1.638, 'down', lean=.221,
          marks=[(0, 10.24, .15), (23, 10.24, -.15), (29, 11.43, .44), (58, 11.43, .36),
                 (65, 10.46, -.31), (106, 10.46, -.52), (122, 10.24, .18), (166, 10.24, .38)])
    stand(6.48, 8.787, -.236, 1.686, 'hips', woman=True)
    stand(5.16, 9.225, .366, 1.781, 'behind', None, lean=.085,
          marks=[(0, 5.16, .25), (45, 5.16, .08), (52, 4.81, .28), (97, 4.81, -.18), (111, 5.08, .18),
                 (137, 5.08, .2), (144, 7.51, .36), (148, 7.51, -.18), (154, 5.57, .23), (166, 5.66, .56)])
    stand(16.41, 8.787, -.616, 1.792, 'tablet', 'shirt_green', lean=.235)
    stand(1.137, 8.934, .832, 1.812, 'tablet', lean=.219)
    stand(2.036, 10.176, .746, 1.643, 'phone', 'shirt_navy', lean=.186)
    camera_crew(b, folk, rng)
    VN.table(b, rng, 16.55, 18.4, 8.75, depth=.8, h=.9, clutter=False)
    VN.table(b, rng, -.85, .95, 8.75, depth=.8, h=.9, clutter=False)
    aisle(b, rng)
    rng = np.random.default_rng(2245)
    for row, y in enumerate((14.124, 14.721)):
        for j, x in enumerate(np.arange(3.14+row*.206, 14.6, .516)):
            if 8.62 < x < 9.31:
                continue
            if not row and 9.31 < x < 9.64:
                x += .139
            x += rng.normal(0, .046)
            yy = y+rng.normal(0, .115)
            s = str(rng.choice(['shirt_navy', 'shirt_black', 'shirt_maroon', 'shirt_black']))
            lk = VN.far(look(rng, shirt=s, pants='pants_black'))
            # Stand-ins share a mesh by pose name. 'phone' would
            # reuse an upright body at some seats.
            lk['sit'] = 'forward' if lk['sit'] == 'phone' else lk['sit']
            p = person(fans, rng, x, yy, N+rng.normal(0, .294), 'sit', lk, low=True, z=rng.uniform(-.074, .049))
            if row:
                continue
            # Use the actual shared seated head, including the shorter
            # spectators and people leaning forward.
            crown = np.array([0., 0., 1.34])
            if people_kit.KIT is not None:
                mesh = np.asarray(people_kit.KIT.crowd[fans.extra[-1]['mesh']])
                h = mesh[:, 2].max()
                crown = mesh[mesh[:, 2] > h-.055].mean(0)
            if j in (2, 7, 12, 16, 19):
                # Longer hair and different collar heights in silhouette.
                c = p.F(crown+[-.068, 0, -.126])
                fans.ball('braid', c, (.107, .127, .213), 11, 7)
            if j == 14:
                # Compact phone raised above the first row.
                phone = VN.Frame(x, yy, N+.05)
                for d in (-1, 1):
                    fans.tube('cap', [phone(q) for q in ((.017, d*.19, .842), (.124, d*.212, 1.13), (.22, d*.075, 1.327))], [.072, .045, .027], 6)
                fans.box('console', *phone((.22, 0, 1.303)), .031, .162, .083, N)
                fans.box('small_display', *phone((.201, 0, 1.315)), .012, .139, .06, N)
            if j in (1, 6, 18):
                c = p.F(crown)
                fans.ball('cap', c, (.107, .094, .066), 10, 6)
                fans.box('cap', c[0], c[1]-.105, c[2]-.018, .162, .158, .016)
    return b.objects('near')+folk.objects('nearfolk')+fans.objects('fans')


def scene(teams, seed=2025, clock=None):
    """Animate the rail crew when a clock with render frames and times is supplied."""
    VN.Bag.clock = clock
    try:
        return far_side(np.random.default_rng([seed, 1])) + ends(np.random.default_rng([seed, 2]), teams) + near_side(np.random.default_rng([seed, 3]))
    finally:
        VN.Bag.clock = None
