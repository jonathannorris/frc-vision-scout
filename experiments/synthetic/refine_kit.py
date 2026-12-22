"""Second look at the robots: parts and finishes added on request by competition_kit.build(refine=...).

The settings live in refine_2026.json. Surfaces and covers are shared by all
teams. The named extras below are chosen per team from pictures of the real
machine. Nothing here moves a ball, an outlet, a joint or the contact size.
"""
from __future__ import annotations

from math import cos, pi, sin

import numpy as np

# Changing these would disagree with the physics run or with the stored load.
HOPPER_KEYS = {'cord', 'pitch', 'weave', 'sag', 'ruffle', 'edge_sag', 'drawstring', 'veil', 'rim'}

PANEL_EXTRAS = ('side_patches', 'small_emblem', 'bold_sponsors', 'plain_roller', 'clear_sides')      # drawn by the kit with the part itself


def select(refine, team):
    """The settings for one machine. Refuse anything that would alter the simulation."""
    row = refine.get('teams', {}).get(str(team), {})
    if not row.keys() <= {'hopper', 'remove', 'add', 'finishes', 'shroud', 'opacity', 'seen'}:
        raise ValueError(f'Unknown refinement for {team}: {sorted(row)}')
    if not row.get('hopper', {}).keys() <= HOPPER_KEYS:
        raise ValueError(f'Refinement of {team} may not move the load')
    return row


def adjust(spec, refine, team):
    """Profile with the cosmetic changes applied. The caller's profile stays as it was."""
    row = select(refine, team)
    spec = dict(spec)
    details = list(spec.get('details', ()))     # not every profile lists any
    for name in row.get('remove', ()):
        details.remove(name)                    # an unknown name is an error
    # Two of the extras are drawn with the panel they sit on.
    details += [n for n in row.get('add', ()) if n in PANEL_EXTRAS]
    spec['details'] = details
    if 'shroud' in row:
        spec['shroud'] = {**spec.get('shroud', {}), **row['shroud']}
    fin = {k: dict(v) for k, v in spec.get('finishes', {}).items()}
    for name, change in row.get('finishes', {}).items():
        if change is None:
            del fin[name]                       # its part is gone
        else:
            fin[name] = {**fin.get(name, {}), **change}
    # Glow was a stand-in for highlights on polished parts. Lamps keep theirs.
    for name, value in fin.items():
        if 'emission' in value and not name.startswith('lamp'):
            value['emission'] = round(value['emission']*refine.get('finish_glow', 1.), 4)
    spec['finishes'] = fin
    return spec


def cords(hp, refine, team):
    """Thinner cord than the first round. A real basket net is about 2 mm string."""
    row = select(refine, team).get('hopper', {})
    out = {**hp, **row}
    if 'cord' not in row and hp.get('cord'):
        out['cord'] = max(refine['net']['min_cord'], hp['cord']*refine['net']['cord_scale'])
    if 'front_mesh' in out:
        out['front_mesh'] = {**out['front_mesh'], 'cord': out['front_mesh']['cord']*refine['net']['cord_scale']}
    return out


def fasteners(k, mat, path, r=.0042, normal=(0, 0, 1.)):
    n = np.asarray(normal, float)
    for p in path:
        p = np.asarray(p, float)
        k.cyl(mat, p, p+n*.004, r, 6)


def ring(k, mat, centre, radius, r, axis='y', n=22, turns=1, squash=1.):
    """A loose coil of hose or cable hanging against a side plate."""
    x, y, z = centre
    for t in range(turns):
        a = np.linspace(0, 2*pi, n)
        rr = radius*(1-.13*t)
        wob = .006*np.sin(3*a+t)
        pts = [(x+rr*cos(q)+.008*t, y+(.007*t+w)*np.sign(y or 1), z+squash*rr*sin(q)) if axis == 'y' else
               (x, y+rr*cos(q), z+squash*rr*sin(q)) for q, w in zip(a, wob)]
        k.tube(mat, pts, [r]*len(pts), 6)


def finned(k, mat, x, z, y0, y1, r, fins=9):
    """Printed roller: a core with raised strakes running along it."""
    k.cyl(mat, (x, y0, z), (x, y1, z), r*.86, 16)
    for a in np.linspace(0, 2*pi, fins, endpoint=False):
        cx, cz = x+cos(a)*r*.9, z+sin(a)*r*.9
        k.bar(mat, (cx, y0+.003, cz), (cx, y1-.003, cz), r*.22, r*.22)
    for y in (y0, y1):
        k.cyl('black_oxide', (x, y-.004, z), (x, y+.004, z), r*.97, 16)


def electronics(k, rng, x, y, z, w, h, side, accent='print_red'):
    """Boards, breakers and a small forest of wires on a side plate, seen from outside."""
    s = side
    k.box('abs', x, y, z, w, .012, h)
    rows = max(2, round(h/.05))
    for j in range(rows):
        zz = z+.012+j*(h-.03)/max(1, rows-1)
        cx = x+rng.uniform(-.2, .2)*w
        k.box(str(rng.choice([accent, 'board_grey', 'black_oxide', 'board_red'])), cx, y+s*.013, zz,
              rng.uniform(.35, .7)*w, .016, rng.uniform(.018, .03))
        k.cyl('machined', (cx-.2*w, y+s*.02, zz+.01), (cx-.2*w, y+s*.026, zz+.01), .004, 6)
    for j in range(11):
        a = np.array([x+rng.uniform(-.5, .5)*w, y+s*.022, z+rng.uniform(.05, .95)*h])
        b = np.array([x+rng.uniform(-.75, .75)*w, y+s*rng.uniform(.012, .034), z+rng.uniform(-.05, 1.1)*h])
        k.wire(str(rng.choice(['wire_red', 'coax', 'coax', 'wire_yellow', 'powder'])), a, b,
               rng.uniform(.01, .05), rng.uniform(.0018, .0036))


def lattice(k, mat, x0, x1, y, z0, z1, side, cell=.052, t=.007):
    """Printed honeycomb side guard."""
    h = cell*np.sqrt(3)/2
    row = 0
    z = z0
    seen = set()
    while z <= z1+1e-6:
        x = x0 + (cell*.75 if row % 2 else 0)
        while x <= x1+1e-6:
            pts = [(x+cell/2*cos(a), z+cell/2*sin(a)) for a in np.linspace(0, 2*pi, 7)]
            for p, q in zip(pts, pts[1:]):
                p = (np.clip(p[0], x0, x1), np.clip(p[1], z0, z1))
                q = (np.clip(q[0], x0, x1), np.clip(q[1], z0, z1))
                key = tuple(sorted((tuple(np.round(p, 3)), tuple(np.round(q, 3)))))
                if key in seen or np.hypot(p[0]-q[0], p[1]-q[1]) < .008:
                    continue
                seen.add(key)
                k.bar(mat, (p[0], y, p[1]), (q[0], y, q[1]), t, t*.8)
            x += cell*1.5
        z += h/2
        row += 1
    for a, b in (((x0, z0), (x1, z0)), ((x1, z0), (x1, z1)), ((x1, z1), (x0, z1)), ((x0, z1), (x0, z0))):
        k.bar(mat, (a[0], y, a[1]), (b[0], y, b[1]), .012, .012)


def hood_side_works(k, spec, rng):
    """The drive beside an off-centre canvas hood, and pierced plates on both flanks with hoses over them."""
    lo, hi = spec['shroud']['span']
    for s in (-1, 1):
        y = .338*s
        outline = [(-.36, .168), (-.07, .168), (-.045, .30), (-.075, .485), (-.19, .522), (-.335, .47)]
        k.sheet('tinted', [(x, y+.003*s, z) for x, z in outline])
        for p, q in zip(outline, outline[1:]+outline[:1]):
            k.bar('sheet_edge', (p[0], y+.003*s, p[1]), (q[0], y+.003*s, q[1]), .003, .003)
        # What shows through: a dark gearbox wall, its shafts and a pale bearing or two.
        k.extrude('abs', [(x, y-.045*s, z) for x, z in outline], [0, .004*s, 0])
        for j in range(16):
            x, z = rng.uniform(-.33, -.09), rng.uniform(.19, .47)
            m = str(rng.choice(['fabricator', 'black_oxide', 'motor', 'brushed', 'anod_red', 'board_grey']))
            k.cyl(m, (x, y-.041*s, z), (x, y-rng.uniform(.006, .03)*s, z), rng.uniform(.008, .028), 12)
        for x, z, r in [(-.33, .21, .012), (-.33, .30, .012), (-.325, .40, .012), (-.29, .455, .010), (-.24, .20, .009),
                        (-.21, .495, .009), (-.12, .20, .012), (-.10, .46, .010), (-.075, .33, .009), (-.28, .35, .013),
                        (-.165, .43, .018)]:
            k.cyl('black_oxide', (x, y+.004*s, z), (x, y+.0065*s, z), r, 10)
        for x, z, r, m in [(-.255, .275, .024, 'anod_red'), (-.135, .345, .014, 'rib_red'), (-.29, .41, .013, 'orange_print'),
                           (-.185, .305, .017, 'abs'), (-.225, .40, .020, 'motor')]:
            k.cyl('black_oxide', (x, y, z), (x, y+.012*s, z), r*1.25, 14)
            k.cyl(m, (x, y+.012*s, z), (x, y+.030*s, z), r, 14)
            k.cyl('machined', (x, y+.030*s, z), (x, y+.034*s, z), r*.35, 8)
        electronics(k, rng, -.165, y+.004*s, .185, .105, .17, s, 'board_red')
        for j in range(9):
            k.wire(('coax', 'wire_red', 'black_oxide')[j % 3], (-.31+.028*j, y+.012*s, rng.uniform(.20, .30)),
                   (-.10-.02*j, y+.014*s, rng.uniform(.34, .47)), rng.uniform(-.02, .05), .0034)
        pts = [(-.07, y+.017*s, .47), (-.112, y+.024*s, .41), (-.095, y+.025*s, .31), (-.14, y+.022*s, .24), (-.20, y+.018*s, .18)]
        k.tube('wire_red', pts, [.0058]*5, 6)
        k.tube('coax', [(p[0]+.02, p[1]+.004*s, p[2]-.012) for p in pts], [.005]*5, 6)
        ring(k, 'coax', (.045, .343*s, .375), .072, .0082, turns=2, squash=1.12)
        ring(k, 'coax', (.145, .341*s, .392), .046, .0068, squash=1.25)
        k.wire('coax', (-.06, y+.012*s, .47), (.20, y, .455), -.012, .0065)
        k.cyl('lamp_amber', (-.352, .325*s, .445), (-.366, .325*s, .445), .019, 10)
    # Open bay next to the canvas: stacked motors, white tape rolls and a silver rail.
    y0, y1 = sorted((-.33, lo-.012)) if hi > -lo else sorted((hi+.012, .33))
    mid = (y0+y1)/2
    for x in (-.375, -.30):
        for y in (y0, y1):
            k.bar('brushed', (x, y, .165), (x, y, .49), .012, .018)
    k.bar('machined', (-.372, y0, .492), (-.372, y1, .492), .016)
    for j, (z, m) in enumerate(((.215, 'anod_red'), (.300, 'abs'), (.392, 'abs'))):
        k.cyl('motor', (-.36, y0+.018, z), (-.36, y1-.018, z), .031, 14)
        k.cyl(m, (-.36, y0+.012, z), (-.36, y0+.018, z), .032, 14)
        k.cyl('powder', (-.36, mid-.016, z), (-.36, mid+.012, z), .0318, 14)
        k.cyl('machined', (-.36, y1-.018, z), (-.36, y1-.006, z), .013, 10)
    k.bar('machined', (-.392, y0+.01, .345), (-.392, y1-.01, .345), .008, .014)
    for j in range(6):
        k.wire(('coax', 'wire_red', 'coax', 'powder')[j % 4], (-.394, y0+.02+.018*j, .455), (-.392, y1-.012*j-.02, .185), .02, .0032)


def red_frame(k, spec, rng):
    """Printed red top drums between black posts, red caps with webs, a dark bay and loose white leads."""
    for y0, y1 in ((-.205, -.040), (.040, .205)):
        finned(k, 'rib_red', -.350, .445, y0, y1, .043, 8)
        for y in (y0-.022, y1+.022):
            k.cyl('black_oxide', (-.352, y-.007, .447), (-.352, y+.007, .447), .021, 14)
            k.cyl('machined', (-.352, y+.007, .447), (-.352, y+.011, .447), .015, 10)
    for s in (-1, 1):
        k.box('rib_red', -.338, .278*s, .418, .062, .040, .056)
        k.box('abs', -.330, .300*s, .395, .070, .016, .100)
    k.cyl('black_oxide', (-.352, -.30, .447), (-.352, .30, .447), .011, 10)
    k.cyl('black_oxide', (-.318, -.30, .402), (-.318, .30, .402), .010, 8)
    k.bar('rib_red', (-.348, -.318, .513), (-.348, .318, .513), .020, .014)
    for y in (-.252, .252):
        k.extrude('rib_red', [(-.386, y-.007, .400), (-.300, y-.007, .400), (-.300, y-.007, .512), (-.386, y-.007, .512)], [0, .014, 0])
    k.sheet('shroud', [(-.296, -.30, .18), (-.296, .30, .18), (-.296, .30, .50), (-.296, -.30, .50)])
    k.box('rib_red', -.362, .02, .352, .016, .052, .062)
    for s in (-1, 1):
        y = .322*s
        k.bar('black_oxide', (-.365, y, .16), (-.365, y, .50), .021)
        k.gusset(y+.012*s, [(-.375, .40), (-.375, .512), (-.255, .512)], 'rib_red', s)
        k.gusset(y+.012*s, [(-.378, .168), (-.378, .255), (-.325, .168)], 'rib_red', s)
        k.bar('rib_red', (-.366, .30*s, .415), (-.366, .235*s, .50), .010, .012)
        k.bar('black_oxide', (-.36, .115*s, .17), (-.36, .115*s, .43), .014)
    k.sheet('tinted', [(-.374, -.30, .185), (-.374, .30, .185), (-.374, .30, .41), (-.374, -.30, .41)])
    k.cyl('machined', (-.352, -.31, .318), (-.352, .31, .318), .0065, 8)
    for s, y in ((1, .21), (-1, -.05)):
        k.cyl('motor', (-.345, y-.045, .235), (-.345, y+.045, .235), .030, 14)
        k.cyl('powder', (-.345, y+.045*s, .235), (-.345, y+.052*s, .235), .031, 14)
    k.tube('powder', [(-.372, .285, .42), (-.382, .262, .36), (-.384, .285, .29), (-.383, .245, .235), (-.374, .175, .215)], [.0058]*5, 6)
    k.tube('coax', [(-.372, -.285, .42), (-.385, -.262, .33), (-.383, -.215, .22), (-.372, -.12, .18)], [.0052]*4, 6)
    k.wire('wire_red', (-.375, .12, .40), (-.375, -.11, .21), .03, .0036)
    for y in np.linspace(-.27, .27, 10):
        k.cyl('machined', (-.374, y, .188), (-.379, y, .188), .0045, 6)


def red_flanks(k, spec, rng):
    """Tall flank with a red vessel, a wall of electronics and a printed honeycomb."""
    for s in (-1, 1):
        y = .329*s
        for x in (-.21, -.075, .075):
            k.bar('black_oxide', (x, y, .15), (x, y, .475), .016, .020)
            k.bar('rib_red', (x-.021, y, .478), (x+.021, y, .478), .024, .022)
        k.bar('black_oxide', (-.33, y, .486), (.10, y, .468), .013)
        k.tube('rib_red', [(-.142, y-.006*s, .215), (-.142, y-.006*s, .235), (-.142, y-.006*s, .385), (-.142, y-.006*s, .405)],
               [.026, .046, .046, .026], 16)
        k.cyl('black_oxide', (-.142, y-.006*s, .405), (-.142, y-.006*s, .428), .018, 10)
        electronics(k, rng, .0, y-.002*s, .175, .118, .26, s, 'rib_red')
        lattice(k, 'black_oxide', -.32, -.225, y+.003*s, .19, .45, s, .046, .006)
        k.box('lamp_blue', .012, y+.022*s, .245, .012, .010, .010)


def corner_blades(k, spec, bounds):
    """Flat silver uprights and clear front of an open bin. The front stays low and see-through."""
    x0, x1, width, top, lip = bounds
    low = spec['hopper']['bottom']
    y = width
    for s in (-1, 1):
        k.extrude('plate_alu', [(x1+.016, (y+.006)*s, low+.02), (x1+.020, (y+.006)*s, low+.02),
                                (x1+.020, (y+.006)*s, lip+.012), (x1+.016, (y+.006)*s, lip+.012)], [0, -.038*s, 0])
        k.sheet('clear_guard', [(x0, (y+.014)*s, low+.01), (x1+.014, (y+.014)*s, low+.01),
                                (x1+.014, (y+.014)*s, lip+.01), (x0, (y+.014)*s, top)])
        k.bar('sheet_edge', (x0, (y+.014)*s, top), (x1+.014, (y+.014)*s, lip+.01), .005, .005)
        k.bar('sheet_edge', (x1+.014, (y+.014)*s, low+.01), (x1+.014, (y+.014)*s, lip+.01), .005, .005)
    k.sheet('clear_guard', [(x1+.013, -y, low+.075), (x1+.013, y, low+.075), (x1+.013, y, lip-.02), (x1+.013, -y, lip-.02)])
    k.bar('sheet_edge', (x1+.013, -y, lip-.02), (x1+.013, y, lip-.02), .005, .005)


def box_trim(k, spec, bounds, rng):
    """Black sheet body: rows of bright screws, hinge knuckles and white cord loops along the rim."""
    x0, x1, width, top, lip = bounds
    low = spec['hopper']['bottom']
    front = x1+.012
    for y in np.linspace(-width+.02, width-.02, 9):
        fasteners(k, 'machined', [(front, y, lip-.022)], .0038, (1, 0, 0))
    for s in (-1, 1):
        for z in np.linspace(low+.05, lip-.05, 5):
            fasteners(k, 'machined', [(front, s*(width-.012), z)], .0036, (1, 0, 0))
        y = s*(width+.005)
        for z in (low+.10, low+.24):
            k.box('abs', .02+rng.uniform(-.02, .02), y+.005*s, z, .075, .008, .022)
        for x in np.linspace(x0+.02, x1-.03, 8):
            k.tube('powder', [(x, y+.003*s, top-.028), (x+.006, y+.007*s, top-.010), (x+.012, y+.003*s, top-.028)], [.0017]*3, 4)


def side_stickers(k, x, y, z, w, h, side, rng):
    """Coloured sponsor patches: abstract blocks, bars and discs. No words and no marks of any company."""
    c = np.array([x, y, z])
    u = np.array([-1. if side > 0 else 1., 0, 0])
    v = np.array([0, 0, 1.])
    n = np.array([0, side, 0.])

    def patch(mat, a, b, ww, hh, lift):
        q = c+u*a*w+v*b*h+n*(.0012*lift)
        k.sheet(mat, [q+u*i*ww*w/2+v*j*hh*h/2 for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])

    def disc(mat, a, b, r, lift, sides=14):
        q = c+u*a*w+v*b*h+n*(.0012*lift)
        k.sheet(mat, [q+u*r*cos(t)+v*r*sin(t) for t in np.linspace(0, 2*pi, sides, endpoint=False)])

    def words(a, b, ww, hh, count, mat, lift=4):
        edge = a-ww/2
        for j in range(count):
            step = ww/count
            patch(mat, edge+step*(j+.5), b+rng.uniform(-.06, .06)*hh, step*rng.uniform(.55, .85), hh*rng.uniform(.7, 1.), lift)

    patch('patch_navy', -.31, .13, .25, .30, 1)
    words(-.31, .19, .19, .075, 5, 'patch_red', 3)
    words(-.31, .08, .20, .06, 6, 'newsprint', 3)
    for j in range(6):
        patch('newsprint', -.395+.034*j, -.005, .014, .05, 3)
    words(.02, .30, .24, .08, 8, 'newsprint')
    patch('newsprint', .03, .14, .23, .15, 1)
    words(.03, .14, .17, .09, 3, 'patch_red')
    disc('patch_purple', .30, .29, .036, 1)
    disc('newsprint', .30, .29, .027, 2)
    disc('patch_purple', .30, .29, .023, 3)
    words(.30, .29, .07, .035, 3, 'newsprint', 4)
    patch('newsprint', .30, .11, .20, .062, 1)
    words(.31, .11, .15, .034, 6, 'patch_navy')
    patch('newsprint', -.17, -.26, .23, .08, 1)
    words(-.18, -.26, .15, .035, 6, 'patch_navy')
    disc('newsprint', .10, -.24, .026, 1, 6)
    disc('patch_blue', .10, -.24, .020, 2, 6)
    disc('newsprint', .10, -.24, .010, 3)


def apply(k, base, spec, bounds, refine, team, rng):
    """Named extras of one team. k moves with the tray, base stays on the chassis."""
    done = []
    for name in select(refine, team).get('add', ()):
        if name == 'hood_works':
            hood_side_works(base, spec, rng)
        elif name == 'red_frame':
            red_frame(base, spec, rng)
        elif name == 'red_flanks':
            red_flanks(base, spec, rng)
        elif name == 'corner_blades':
            corner_blades(k, spec, bounds)
        elif name in PANEL_EXTRAS:
            pass
        elif name == 'box_trim':
            box_trim(k, spec, bounds, rng)
        else:
            raise ValueError(f'Unknown extra {name} for {team}')
        done.append(name)
    return done
