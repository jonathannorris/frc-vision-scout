"""Houston, 2025. Metres from the blue corner, main camera on the -Y side."""
from __future__ import annotations

import numpy as np

import venue as VN
from people import look, person
from y2025 import houston25 as hall, surfaces25 as surfaces
from y2025.field25 import L, W, CX, CY

N = np.pi/2
GAIN, DIM = 1.016, .441
LOOK = dict(exposure=-4.25, view_exposure={f'view_{k}':-3.74 for k in
            ('blue', 'red', 'blue_late', 'red_late', 'mid_late')}, tag_gain=4.86)
LIGHTS = [dict(loc=[x, y, 9.55], size=3., size_y=2., power=p*f, color=[1., .99, .988])
          for x, f in [(1.5, .86), (CX, 1.24), (L-1.5, .86)]
          for y, p in [(-1.8, 4330.), (4.28, 6840.), (9.6, 4720.)]] + hall.LIGHTS
# Reflected tubes in polished rails. Fill from in front of the first rows.
LIGHTS += [dict(loc=[x, -3.2, 4.4], size=2.44, size_y=.47, angles=[.56, 0, 0], power=368.,
                spread=1.68, color=[1., .937, .904]) for x in (3.4, 8., 12.)]
LIGHTS += [dict(loc=[x, 7.34, 5.73], size=2.9, size_y=1.05, angles=[.61, 0, 0], power=260.,
                spread=1.62, color=[1., .976, .955]) for x in (1.6, 6., 11.5, 16.4)]
# Hot reflections from the overhead banks, particularly in the reef cameras.
LIGHTS += [dict(loc=[x, y, 5.54], size=1.34, size_y=.68, power=469., color=[.955, .966, 1.])
           for x in (4.5, L-4.5) for y in (2.86, 5.13)]
LIGHTS += [dict(loc=[x, -3., 3.46], size=1.64, size_y=.19, angles=[1.32, 0, 0], power=86.,
                color=[.96, .971, 1.]) for x in (6.39, 10.48)]
# Each reef has a bank behind its upper branches. The end lenses see
# a wide highlight there and a smaller blue or red reflection at the base.
LIGHTS += [dict(loc=[x, CY, 4.8], size=.82, size_y=2.87, angles=[0., tilt, 0.],
                spread=1.45, power=189., color=[.94, .956, 1.])
           for x, tilt in ((2.722, -.39), (L-2.722, .39))]
LIGHTS += [dict(loc=[CX, -.62, 2.12], size=.34, size_y=.129, power=1.71,
                angles=[1.39, 0., 0.], color=[.74, .88, 1.], spread=1.04)]
MATERIALS = {
    **hall.MATERIALS,
    'console':dict(color=(.009, .009, .014), rough=.62),
    'antenna':dict(color=(.003, .003, .004), rough=.54, specular=.14),
    'trim':dict(color=(.28, .27, .3), rough=.33, metallic=.68),
    'hall_display':dict(color=(.21, .31, .52), emission=16.),
    'hall_ui':dict(color=(.016, .033, .061), emission=9.),
    'hall_aqua':dict(color=(.044, .46, .87), emission=22.),
    'hall_pink':dict(color=(.87, .14, .245), emission=16.),
    'hall_white':dict(color=(.81, .83, .9), emission=26.),
    'hall_green':dict(color=(.009, .98, .57), emission=49.),
    'shirt_gold':dict(color=(.875, .512, .019), rough=.7),
    'shirt_vol':dict(color=(.003, .274, .386), rough=.78),
    'shirt_jade':dict(color=(.004, .164, .086), rough=.79),
    'shirt_ink':dict(color=(.005, .005, .009), rough=.83),
    'shirt_royal':dict(color=(.027, .12, .386), rough=.79),
    'shirt_flame':dict(color=(.73, .046, .027), rough=.79),
    'cap':dict(color=(.023, .026, .036), rough=.74),
    'apron_yellow':dict(color=(.65, .393, .028), rough=.61),
    'hall_reflect':dict(color=(.92, .93, 1.), alpha=.228, emission=23.),
    'hall_scratch':dict(color=(.66, .72, .81), alpha=.194, emission=6.),
    'hall_panel':dict(color=(.082, .068, .113), rough=.093, alpha=.123,
                      sheet=dict(gain=.34, power=3, wave=.073, haze=.49)),
}
# Without the optional kit, low detail figures use these colours directly.
MATERIALS.update({'far_'+m:dict(color=tuple(DIM*v for v in q['color']), rough=.88)
                  for m, q in MATERIALS.items() if m.startswith('shirt_')})
FIELD_MATERIALS = surfaces.FIELD_MATERIALS


def field_materials(folder, static, seed):
    """Called once, after the season's standard surfaces have been written."""
    hall.write_surfaces(folder/'surfaces', seed)
    surfaces.maps(folder/'surfaces', seed)
    surfaces.prints(static)
    return FIELD_MATERIALS


def monitor(bag, x, y, yaw, far=False, second=False):
    """Aluminium stand, tilted tablet with a small live scoring display."""
    a = np.array([np.cos(yaw), np.sin(yaw), 0])
    d = np.array([-a[1], a[0], 0])
    tip = .37
    n = -np.cos(tip)*d+[0, 0, np.sin(tip)]
    v = np.sin(tip)*d+[0, 0, np.cos(tip)]
    o = np.array([x, y, 1.115 if far else 1.25])
    s = 1.05 if far else .86
    def panel(mat, i, j, w, h, t):
        p = o+s*(i*a+j*v+t*n)
        bag.add(mat, [p+s*(u*w*a+k*h*v)*.5 for u, k in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [[0, 1, 2, 3]])
    base = o+.066*d
    bag.tube('trim', [base-[0, 0, 1.22], base], [.014, .012], 8)
    bag.box('console', x, y, 0., .32, .28, .026)
    for w, h, t, m in [(.414, .344, -.014, 'trim'), (.39, .32, -.018, 'device_grey'),
                    (.414, .344, .01, 'console'), (.39, .32, .012, 'trim'), (.365, .29, .014, 'antenna'),
                    (.277, .207, .016, 'hall_display'), (.264, .197, .017, 'hall_ui')]:
        panel(m, 0, 0, w, h, t)
    for k in (-1, 1):
        p = o+k*.205*s*a
        bag.tube('console', [p-.173*s*v, p+.173*s*v], [.009]*2, 4)
        for j in (-1, 1):
            bag.ball('hall_white', o+s*(k*.187*a+j*.15*v+.017*n), .005)
    # Small match controls with a status strip, columns of values and
    # inactive cells in the bottom row. Vary the page at each console.
    panel('hall_white', 0, .079, .245, .009, .022)
    panel('hall_display', 0, .052, .245, .009, .022)
    if not far:
        panel('hall_aqua', -.175, .078, .09, .139, -.025)
        panel('console', -.176, .070, .071, .118, -.024)
    for i in range(6):
        u = (i-2.5)*.036
        colour = 'hall_aqua' if second or i < 3 else 'hall_pink'
        panel(colour, u, .022, .033, .024, .022)
        for k in range(5):
            m = 'hall_white' if (i+k)%4 else colour
            if not (k == 4 and i in (0, 1, 5)):
                panel(m, u, -.004-.017*k, .011+.004*((k+i*3)%4), .007, .023)
        panel('hall_white', u, .019, .009, .019, .023)
    t = np.linspace(0., 1., 18)
    p = np.c_[x-.07*np.sin(t*np.pi)-.1*t, y+.025*np.sin(t*np.pi), 1.11*(1-t)]
    bag.tube('antenna', p, [.004]*len(p), 5)


def antennas(b, x, y):
    b.box('antenna', x, y, 0., .032, .035, 1.18)
    b.box('console', x, y, 1.13, .166, .076, .116)
    b.box('antenna', x-.148, y, 1.25, .039, .032, .258)
    b.box('trim', x-.016, y-.02, .10, .01, .01, 1.09)
    for s in (-1, 1):
        b.tube('antenna', [(x+s*.059, y, 1.225), (x+s*.111, y, 1.46)], [.014, .007])
        b.box('antenna', x+s*.071, y, 1.18, .037, .092, .045)
        t = np.linspace(0., 1., 24)
        pts = np.c_[x+s*(.11*t+.062*np.sin(t*np.pi)), y-.04*np.sin(np.pi*t), .84+.4*t]
        b.tube('antenna', pts, [.006]*len(pts), 6)
    for i in range(3):
        t = np.linspace(0, 5*np.pi, 32)
        b.tube('console', np.c_[x+.32+.24*np.cos(t), y+.11*np.sin(t), .02+.02*i+.003*t], [.009]*len(t), 5)


def kit_build(lk, x, y, choice):
    """Pick a short-sleeved kit with a dye channel. The people kit varies
    the template with girth. Keep close to the requested build."""
    from types import SimpleNamespace
    import people_kit
    kit = people_kit.KIT
    if kit is None or choice not in kit.people:
        return
    lk['hair'] = 'hair_blond' if kit.people[choice]['fair'] else 'hair_brown'
    sample = SimpleNamespace(F=SimpleNamespace(o=[x, y, 0.]), lk=lk, motion=None)
    b = lk['b']
    for step in range(45):
        lk['b'] = b+(.001*step if step%2 else -.001*step)
        if kit.choose(sample) == choice:
            return
    lk['b'] = b


def uniform(b, rng, x, y, yaw, h, near=True, woman=False, motion=None):
    """Select panels on the kit's cloth in the rest pose (also used in 2024).
    The technical crew wear black across the chest on the opposite apron."""
    shirt, side = ('shirt_gold', 'shirt_ink') if near else ('shirt_ink', 'shirt_gold')
    lk = look(rng, kind='staff', shirt=shirt, arms='down', pants='pants_black')
    lk.update(h=h, top='tee', woman=woman, patch=None, stride=False, turn=.04, b=1.05, hair='hair_brown')
    kit_build(lk, x, y, 'Female_Adult_01' if woman else 'Male_Adult_11' if near else 'Male_Adult_16')
    fig = person(b, rng, x, y, yaw, lk=lk, motion=motion)
    for piece, coat in fig.coat.items():
        mats = coat['mats']
        idx = next(i for i, m in enumerate(mats) if '~body~' in m)
        T = fig.rest[piece]
        pts = coat['verts'][coat['faces']].mean(1) @ T[:3, :3].T + T[:3, 3] - fig.hip0
        v, z = abs(pts[:, 1]), pts[:, 2]
        use = (v > h*.079) & (v < h*.115) & (z < .322) & (z > 0)
        # Follow the ring of vertices at the neckline. A height threshold
        # alone leaves a sawtooth edge across the sloping shoulders.
        if near and piece == 'torso':
            tri = coat['verts'][coat['faces']]
            radius = np.hypot(tri[:, :, 0]+(.034 if woman else .0), tri[:, :, 1])
            use |= (radius.max(axis=1) < .134) & (tri[:, :, 2].min(axis=1) > .522)
        if not near:
            use = (z > h*.211) | ((v > h*.1) & (z > .15))
        coat['mats'] = mats+[mats[idx].replace('~'+shirt+'~', '~'+side+'~')]
        coat['fmat'] = np.where(use & (coat['fmat'] == idx), len(mats), coat['fmat'])
    if fig.coat and fig.rig is None:
        coat = fig.coat['pelvis']
        b.extra[-1].update(mats=[m+'far' if '~head~' in m else m for m in coat['mats']], fmat=coat['fmat'].tolist())
    if not near:
        for d in (-.096, .096):
            b.tube('console', [(x+d, y-.068, h-.268), (x-.03, y-.162, h-.627)], [.012]*2, 5)
        b.box('paper', x-.036, y-.17, h-.717, .083, .007, .128, .12)
        b.box('console', x-.036, y-.176, h-.648, .071, .009, .032, .12)
    if woman:
        tie_hair(fig, twist=False)
    return fig


def cap(fig, mat='cap'):
    """Small cap riding on the head. The brim points along local +X."""
    b = VN.Bag()
    verts = fig.coat.get('head', {}).get('verts')
    high = np.max(verts[:, 2]) if verts is not None else .276
    center = np.array([.012, 0., high-.049])
    b.ball(mat, center, [.115, .104, .083], 16, 9, keep=lambda p:p[2] > -.019)
    b.ball(mat, center+[.118, 0., -.022], [.091, .097, .011], 16, 4)
    b.ball('trim', center+[0, 0, .081], .012)
    for i in range(16):
        a = 1.4+i*.22
        e = .048+.172*((i*3)%5)
        n = np.array([np.cos(a)*np.cos(e), np.sin(a)*np.cos(e), np.sin(e)])
        p = center+n*[.114, .103, .082]
        b.tube('paper' if i%4 == 1 else 'trim', [p, p+n*.007], [.016+.004*(i%3)]*2, 8)
        b.tube('cap' if i%3 else 'paper', [p+n*.008, p+n*.009], [.006+.002*(i%3)]*2, 7)
    for m in b.v:
        fig.pieces.setdefault('head', {})[m] = (np.array(b.v[m]), b.f[m])


def blocking(fig, marks, depth=(), crouch=(), reach=(), brace=False):
    """Guide the kit's sidestep and gaze with landmarks on the apron.
    Marks are video seconds, position along the rail and heading from +Y.
    Allow a volunteer to step back as two people pass one another."""
    fig.motion.gest = None
    path = fig.motion.path
    path.K = [(t, x-fig.F.o[0], N+turn-fig.F.yaw, i > 0 and abs(x-marks[i-1][1]) > .06)
              for i, (t, x, turn) in enumerate(marks)]
    path.t = np.array([p[0] for p in path.K])
    path.D = np.r_[0., np.cumsum(np.abs(np.diff([p[1] for p in path.K])))]
    if brace:
        # The official braces both hands against the top rail at the buzzer.
        goal = fig._goal
        def on_rail(side, hip, rotation, shoulder, state):
            hand, pole, visible = goal(side, hip, rotation, shoulder, state)
            k = state.get('brace', 0.)
            target = shoulder + [.302, side*.249, -.300 if side > 0 else -.246]
            elbow = np.array([-.24, side*.36, -.94])
            return hand+k*(target-hand), pole+k*(elbow-pole), visible
        fig._goal = on_rail
    base = fig.motion.state
    def pose(t):
        st = base(t)
        if reach:
            st['gest'] = {1:(np.interp(t, *zip(*reach)), 'point')}
        if brace:
            st['brace'] = np.interp(t, [157, 159, 163, 165], [0., 1., 1., 0.])
        if depth:
            st['root'][0][1] = np.interp(t, *zip(*depth))
        if crouch:
            k = np.interp(t, *zip(*crouch))
            st['lean'] += .29*k
            st['bob'] -= .182*k
            st['nod'] -= .21*k
        return st
    fig.motion.state = pose


def tie_hair(fig, twist=True):
    """Use the same hair UVs. Gather the ponytail upwards around the band."""
    if not fig.coat or fig.kit != 'Female_Adult_01':
        return
    head = fig.coat['head']
    v = head['verts']
    fn = v[head['faces']].mean(1)
    mats = list(head['mats'])
    idx = next(i for i, m in enumerate(mats) if '~head~' in m)
    shade = (head['fmat'] == idx) & ((fn[:, 2] > .206) | (fn[:, 0] < -.06))
    head['mats'] = [m+'far' if '~hair~' in m else m for m in mats]+[mats[idx]+'far']
    head['fmat'] = np.where(shade, len(mats), head['fmat'])
    if twist:
        # Coordinates relative to the hair elastic at the back of the head.
        x, y, z = (v-[-.113, 0., .166]).T
        t = np.clip((-x+.045)/.031, 0., 1.)*np.clip(-z/.069, 0., 1.)
        v[:, 0] += t*(-.037*z-.75*x)
        v[:, 1] += t*(.26*y+.012*np.sin(24*z))
        v[:, 2] += t*(-1.38*z+.093*x)


def near_side(rng):
    b = VN.Bag()
    rail_detail(b)
    antennas(b, 8.592, -.22)
    monitor(b, 9.894, -.462, -.15)
    monitor(b, 11.506, -.477, .07, second=True)
    lk = look(rng, kind='staff', shirt='shirt_ink', arms='behind')
    lk.update(h=1.712, woman=False, b=.945, hair='hair_black', top='tee', turn=-.24,
              stride=False, number='FIELD CREW', number_size=.026, number_rise=.114,
              shirt_print=[(.0, .084, .203, .004), (.0, .029, .069, .014), (.0, .008, .090, .016), (.0, -.024, .054, .041), (.0, -.082, .122, .011), (.0, -.103, .189, .007), (.0, -.124, .151, .006)])
    kit_build(lk, 7.334, -.91, 'Male_Adult_16')
    f = person(b, rng, 7.334, -.91, N, lk=lk, motion='coach')
    cap(f)
    blocking(f, [(0, 7.36, .02), (18, 7.36, -.12), (19.4, 7.32, -.75), (50, 7.32, -.82),
                (52, 7.38, -.06), (69, 7.38, -.17), (72, 7.41, -.78), (92, 7.41, -.43),
                (95, 7.29, -.51), (118, 7.29, -.38), (122, 7.35, -.07), (145, 7.35, -.42),
                (148, 7.25, -1.1), (154, 7.25, -.92), (156, 6.96, -.21), (180, 6.96, -.22)])
    f = uniform(b, rng, 9.31, -1.03, N, 1.679, motion='coach')
    blocking(f, [(0, 9.52, .2), (11, 9.52, .03), (12.5, 9.25, .04), (21, 9.25, .08), (23, 9.56, -.07),
                (42, 9.56, .4), (44, 9.19, .1), (64, 9.19, .12), (68, 9.33, -.68), (83, 9.33, -.88),
                (86, 8.46, -.12), (94, 8.46, .1), (96, 8.47, .0), (112, 8.47, .2), (117, 9.38, .1),
                (132, 9.38, -.15), (135, 9.67, -.05), (145, 9.67, -.16), (148, 9.06, .04),
                (153, 9.06, .0), (158, 8.46, -.26), (180, 8.46, -.12)], crouch=[(145, 0), (148, 1), (180, 1)])
    f = uniform(b, rng, 12.02, -1.08, N, 1.676, woman=True, motion='coach')
    blocking(f, [(0, 11.76, .22), (16, 11.76, .35), (20, 12.66, .04), (45, 12.66, .45), (48, 11.99, .02),
                (69, 11.99, .09), (72, 12.41, .33), (93, 12.41, .36), (96, 12.08, .13), (117, 12.08, .2),
                (124, 10.61, .07), (145, 10.61, -.08), (148, 10.61, .0), (180, 10.61, .1)],
                crouch=[(137, 0), (140, .89), (180, .89)], brace=True)
    lk = look(rng, shirt='shirt_vol', arms='down', kind='staff')
    lk.update(h=1.668, b=1.122, top='tee', woman=True, hair='hair_brown', patch=None, turn=.23, stride=False,
              number='VOLUNTEER', number_size=.036, number_rise=.126,
              shirt_print=[(.0, .157, .256, .011), (.0, .091, .256, .011), (.0, .049, .207, .011), (.0, .030, .179, .006), (.0, .012, .164, .014), (.0, -.067, .105, .01)])
    kit_build(lk, 11.16, -.95, 'Female_Adult_01')
    f = person(b, rng, 11.16, -.95, N, lk=lk, motion='coach')
    tie_hair(f)
    blocking(f, [(0, 11.2, -.23), (20, 11.2, -.16), (23, 11.38, .32), (51, 11.38, .16), (54, 11.22, .23),
                (68, 11.22, .14), (73, 11.45, .27), (88, 11.45, .1), (92, 11.27, .18), (118, 11.27, .16),
                (123, 11.61, .53), (142, 11.61, .38), (147, 11.69, .66), (180, 11.69, .67)],
                depth=[(118, 0), (120, -.65), (123, -.65), (125, 0)],
                reach=[(21, 0), (24, .39), (43, .45), (47, .32), (54, 0), (65, 0), (68, .38), (92, .36), (100, 0), (109, .38), (116, .35), (117, 0)])
    # Technician crossing behind the officials at the start.
    lk = look(rng, shirt='shirt_navy', arms='tablet', kind='staff')
    lk.update(h=1.775, woman=False, top='tee', stride=False, patch=None, number='TECH', number_size=.061)
    kit_build(lk, 8.25, -1.587, 'Male_Adult_01')
    f = person(b, rng, 8.25, -1.587, N, lk=lk, motion='coach')
    blocking(f, [(0, 8.25, -.55), (10, 8.25, -.3), (13, 9.61, .57), (15, 9.61, .46), (21, 13.91, -1.2), (180, 13.91, -1.2)],
             depth=[(10, 0), (14, -.061), (19, -.12)], reach=[(12, 0.), (13.6, .96), (14.71, .95), (15.65, 0.)])
    # Power loom, lens and short cable loop attached to the processor.
    for i in range(3):
        p = np.array([6.47, -.094, 1.29])
        t = np.linspace(-.7, 5.2, 24)+i*.21
        b.tube('antenna', p+np.c_[.094*np.cos(t), .006*t, .082*np.sin(t)-.016*i], [.005]*len(t), 5)
    b.box('console', 6.45, -.112, 1.226, .095, .07, .067, .16)
    return b.objects('near')


def far_side(rng):
    b = VN.Bag()
    # Floor seats with low knees, against the foot of black portable stands.
    for j, x in enumerate(np.arange(-3.6, 21.65, .542)):
        if -3.1 < x < 1.91 or 7.7 < x < 9.6 or 12.3 < x < 13.65 or rng.random() < .08:
            continue
        shirt = rng.choice(['black', 'jade', 'vol', 'flame', 'royal', 'ink'])
        if 2.58 < x < 6.14:
            shirt = rng.choice(['jade', 'jade', 'jade', 'ink'])
        if 6.14 < x < 8.:
            shirt = 'flame'
        if x > 15.:
            shirt = rng.choice(['ink', 'vol', 'flame'])
        lk = look(rng, shirt='shirt_'+shirt)
        lk.update(shirt='far_'+lk['shirt'], sit='forward' if j%4 == 0 else 'lap', top='tee')
        person(b, rng, x, 11.86+rng.normal(0, .08), -N+rng.normal(0, .28), 'sit', lk, seat=.036, low=True)
        # Kit instances share a bench-height pose. Lower the hips and bring
        # the ankles forward to meet the floor in this row.
        if b.extra and b.extra[-1]['kind'] == 'person':
            floor_pose(b.extra[-1])
            if j%3:
                pass_badge(b, x, 11.689, .665, 1.)
    for j in range(3):
        z, y = .26+j*.34, 12.12+j*.56
        b.box('hall_deck', CX, y, 0, 26., .57, z+.18)
        b.box('hall_fence', CX, y-.286, z+.118, 26., .07, .059)
        b.box('hall_chair', CX, y, z+.17, 26., .37, .041)
        for x in np.arange(-4., 21.64, .537):
            if (j == 2 and rng.random() < .11) or (x < 1.4 and j < 2) or 7. < x < 8.55 or rng.random() < .06:
                continue
            shirt = rng.choice(['black', 'black', 'navy', 'vol', 'jade', 'red', 'orange', 'grey', 'royal'])
            if 3.4 < x < 6.4 and j == 0:
                shirt = 'jade'
            if 13.8 < x < 15.95 and j == 0:
                shirt = 'flame'
            lk = look(rng, shirt='shirt_'+shirt)
            lk['shirt'] = 'far_'+lk['shirt']
            person(b, rng, x+rng.normal(0, .045), y, -N+rng.normal(0, .21), 'sit', lk, z=z-.195, seat=.42, low=True)
    for x in (-2.78, -1.98, -.32, .52):
        person(b, rng, x, 12.86, -N-.11, 'sit', VN.far(look(rng, shirt='shirt_black')), z=.304, seat=.42, low=True)
    # Handrail on the short staircase and strips of raw aluminium along
    # the black steps. Leave gaps for spectators seated low on the floor.
    for k in range(3):
        b.box('hall_fence', -.57, 11.85+.54*k, .41+.34*k, 3.12, .033, .045)
    for x in (5.83, 13.52):
        uniform(b, rng, x, 8.947, -N, 1.686, near=False)
    for x in (6.79, 14.71):
        monitor(b, x, 8.63, np.pi, far=True)
        lk = look(rng, shirt='shirt_vol', arms='tablet', pants='pants_denim_light')
        lk.update(h=1.738, top='tee', woman=False)
        person(b, rng, x+.105, 9.14, -N+.13, lk=lk, low=True)
    for x, y, c in [(1.1, 9.87, 'ink'), (10.52, 9.15, 'jade'), (15.5, 9.83, 'ink'), (17.1, 9.67, 'vol')]:
        person(b, rng, x, y, -N+.36, lk=look(rng, shirt='shirt_'+c, arms='folded'), low=True)
    for x in (5.56, 6.9, 13.83):
        b.box('apron_yellow', x, W+.59, 0., .57, .13, .019, .15)
    b.box('hall_green', 13.03, W+.18, .015, .233, .068, .018)
    for y0 in (8.53, 8.61):
        b.box('console', CX, y0, .011, 14.38, .026, .019)
    for dx in (0., .024):
        b.tube('console', [(10.02, 8.42+dx, .06), (10.45, 8.4+dx, .096), (10.84, 8.535+dx, .053), (11.1, 8.6+dx, .08)], [.014]*4, 5)
    VN.barricade(b, 6.59, 12.08, 8.52, 12.08, 1.29)
    return b.objects('apron')


def floor_pose(ob):
    import people_kit
    kit = people_kit.KIT
    key = ob['mesh']+'~floor'
    if key not in kit.crowd:
        v = np.array(kit.crowd[ob['mesh']])
        # Flex feet around the shins instead of cutting them off at ground.
        k = np.clip((.6-v[:, 2])/.48, 0, 1)
        v[:, 2] += -.314+.32*k
        v[:, 0] += .187*k
        v[:, 1] *= 1.+.43*k
        kit.crowd[key] = v.round(4).tolist()
    ob['mesh'] = key


def pass_badge(b, x, y, z, scale, sign=0):
    # Two narrow woven tapes and a plastic credential.
    f = np.array([sign, 0., 0.]) if sign else np.array([0., -1., 0.])
    r = np.array([-f[1], f[0], 0.])
    p = np.array([x, y, z])
    for d in (-1, 1):
        b.tube('shirt_maroon' if sign else 'console', [p+d*.093*r-.034*f+[0, 0, .178], p+.013*f-[0, 0, .113]], [.009]*2, 4)
    for h, w, d, m in [(-.122, .082, 0., 'paper'), (-.102, .072, .005, 'shirt_royal'), (-.149, .063, .005, 'trim')]:
        a = p+f*(.013+d)+[0, 0, h]
        b.add(m, [a+scale*(r*w*u+[0, 0, (.115 if d == 0 else .017)*v])*.5 for u, v in [(-1, -1), (1, -1), (1, 1), (-1, 1)]], [[0, 1, 2, 3]])


def ends(rng, teams):
    b = VN.Bag()
    dress = {'4272':'flame flame maroon', '1323':'royal royal royal', '2910':'jade jade jade',
             '1690':'royal navy royal', '4414':'ink vol white', '2073':'black flame ink'}
    for al, s in [('blue', 1), ('red', -1)]:
        yaw = 0 if s > 0 else np.pi
        def place(x, y):
            return (x, y) if s > 0 else (L-x, W-y)
        for i, t in enumerate(teams[al]):
            y = CY+(i-1)*1.827
            for j, c in enumerate(dress[str(t)].split()):
                x, v = place(-rng.uniform(.69, .81), y+(j-1)*.54+rng.normal(0, .024))
                lk = look(rng, shirt='shirt_'+c, arms=('tablet', 'down', 'hips')[(i+2*j+int(s))%3], pants='pants_black')
                lk.update(h=rng.uniform(1.572, 1.836), top='tee' if c != 'white' else 'hoodie', lean=.042+.05*((i+2*j)%4), stride=False)
                if lk['woman'] and c != 'white':
                    kit_build(lk, x, v, 'Female_Adult_01')
                hat = (al == 'blue' and ((i == 0 and j == 1) or (i == 2 and j == 2))) or (al == 'red' and i == 2 and j == 1)
                f = person(b, rng, x, v, yaw+rng.normal(0, .197), lk=lk, low=not hat, motion='idle' if hat else None)
                if hat:
                    cap(f, 'apron_yellow' if i == 0 else 'cap')
                if j != 2:
                    pass_badge(b, x+s*.169, v, 1.32, .98, s)
                b.box('console', x+s*.341, v, .956, .195, .24, .014)
                b.box('hall_display', x+s*.332, v, .972, .119, .19, .003)
                if j == 1 or i == j:
                    b.box('console', x+s*.355, v, .965, .025, .261, .124)
                    b.box('hall_display', x+s*.338, v, .977, .012, .235, .104)
            person(b, rng, *place(-1.314, y+.225), yaw-.15, lk=look(rng, shirt='shirt_navy', arms='folded'), low=True)
        for y, angle in [(.19, .75), (W-.19, -.75)]:
            c = 'ink' if y < 1 else 'vol'
            person(b, rng, *place(-.26, y), yaw+angle, lk=look(rng, shirt='shirt_'+c, arms='tablet'), low=True)
            person(b, rng, *place(.72, -.411 if y < 1 else W+.411), yaw+angle, lk=look(rng, shirt='shirt_'+c, arms='down'), low=True)
        for y in (-.98,):
            x, v = place(2.33, y)
            person(b, rng, x, v, yaw+(1.24 if y < 1 else -1.22), lk=look(rng, shirt='shirt_vol', arms='tablet'), low=True)
            monitor(b, x, v+(.36 if v < 0 else -.36), N if v < 0 else -N, far=True)
        for u, ang in [(.63, .942), (W-.63, -.942)]:
            x, v = place(.818, u)
            b.box('apron_yellow', x, v, .122, .041, 1.84, .046, ang)
        for y in np.arange(-3.3, 11.75, .693):
            if 1.5 < y < 6.6:
                continue
            person(b, rng, *place(rng.uniform(-3., -2.), y), yaw, lk=VN.far(look(rng)), low=True)
    return b.objects('stations')


def scene(teams, seed=1, clock=None):
    old = VN.Bag.clock
    VN.Bag.clock = clock
    try:
        b = VN.Bag()
        b.box('hall_deck', CX, CY, -.016, 64., 53., .012)
        return (b.objects('floor')+hall.stands()+hall.windows(seed)+far_side(np.random.default_rng([seed, 1]))+
                ends(np.random.default_rng([seed, 2]), teams)+near_side(np.random.default_rng([seed, 3])))
    finally:
        VN.Bag.clock = old


def rail_detail(b):
    """Clear return chute, safety bottle and cable drops along the scoring rail."""
    x = 9.75
    b.tube('shirt_flame', [(x, -.29, .01), (x, -.29, .385), (x, -.29, .44), (x, -.29, .465)], [.076, .076, .05, .029], 12)
    b.box('console', x-.019, -.29, .46, .128, .035, .026, -.19)
    b.box('trim', x+.014, -.291, .492, .104, .016, .014, .12)
    b.ball('paper', [x+.015, -.317, .445], .021)
    t = np.linspace(0., 1., 19)
    b.tube('antenna', np.c_[x-.02-.111*np.sin(2.*t), -.29-.04*np.sin(t*2), .48-.23*t+.079*np.sin(np.pi*t)], [.008]*19, 6)
    # Highlights on the clear processor return box over the CAD sides.
    for x in [5.57, 6.53]:
        b.box('trim', x, -.235, .568, .023, .461, .021)
        b.box('trim', x, -.46, .12, .019, .021, .468)
        for y in [-.439, -.05]:
            b.ball('rail_alu', (x, y, .595), .017)
    b.box('trim', 6.05, -.457, .574, .955, .011, .011)
    b.box('polycarb', 6.05, -.454, .137, .956, .006, .431)
    for y in (-.312, -.128):
        t = np.linspace(0, 2*np.pi, 27)
        b.tube('rail_alu', np.c_[6.462+.066*np.cos(t), y+.065*np.sin(t), .602+t*0], [.005]*len(t), 6)
    b.box('antenna', 6.16, -.419, .12, .64, .031, .031)
    b.tube('rail_alu', [(6.485, -.376, .124), (6.286, -.088, .54)], [.012]*2, 6)
    for x in [4.55, 5.91, 7.13, 8.77, 10.24, 11.55, 13.28]:
        b.box('console', x, -.02, .506, .105, .019, .018)
        b.box('antenna', x, -.02, .48, .022, .016, .056)
