"""Swept sewn bumper sleeves with cut vinyl figures. No textures or installed fonts.

The four face offsets are metres right of centre, looking directly at each
face, starting at the intake (+X) and walking towards +Y, -X, -Y. A null
offset is an unnumbered face. A face may also specify a list of [text,
offset] pairs for split numbers. Width refers to the complete team number.
"""
from __future__ import annotations

import math
import numpy as np

Z0, HEIGHT = .035, .137
UP = np.array([0., 0., 1.])
NORMALS = np.array([(1., 0., 0.), (0., 1., 0.), (-1., 0., 0.), (0., -1., 0.)])


def rectangle(x, y, w, h, r):
    r = min(r, h / 2, w / 2)
    return [(x+r, y), (x+w-r, y), (x+w, y+r), (x+w, y+h-r),
            (x+w-r, y+h), (x+r, y+h), (x, y+h-r), (x, y+r)]


def outlines(digit, style, stroke):
    """One or more contours in a 1 x 1 unit box, y increasing up. Even/odd fill."""
    c = dict(athletic=.149, tall=.088, round=.218, sport=.129, wide=.063)[style]
    x = stroke
    y = stroke * dict(athletic=.68, tall=.60, round=.81, sport=.89, wide=1.06)[style]
    mid, inner = .505, c*.52
    h, l = mid + y/2, mid - y/2
    if digit == '0':
        return [rectangle(0, 0, 1, 1, c), rectangle(x, y, 1-2*x, 1-2*y, inner)]
    if digit == '1':
        post = .55 - .56*x
        return [[(.046, .785), (post, 1), (.55+.56*x, 1), (.55+.56*x, y*.91), (.918, y*.91),
                 (.918, 0), (.16, 0), (.16, y*.91), (post, y*.91), (post, .737), (.046, .60)]]
    if digit == '2':
        return [[(0, 0), (1, 0), (1, y), (x, y), (x, l-inner), (x+inner, l), (1-c, l), (1, l+c),
                 (1, 1-c), (1-c, 1), (c, 1), (0, 1-c), (0, .71), (x, .71),
                 (x, 1-y-inner), (x+inner, 1-y), (1-x-inner, 1-y), (1-x, 1-y-inner),
                 (1-x, h+inner), (1-x-inner, h), (c, h), (0, h-c)]]
    if digit == '3':
        return [[(0, .23), (0, c), (c, 0), (1-c, 0), (1, c), (1, mid-.076),
                 (1-c, mid), (1, mid+.076), (1, 1-c), (1-c, 1), (c, 1), (0, 1-c),
                 (0, .76), (x, .76), (x, 1-y), (1-x, 1-y), (1-x, h),
                 (.22, h), (.22, l), (1-x, l), (1-x, y), (x, y), (x, .23)]]
    if digit == '4':
        return [[(.55, 0), (.8, 0), (.8, .22), (1, .22), (1, .38), (.8, .38), (.8, 1),
                 (.54, 1), (0, .365), (0, .22), (.55, .22)], [(.55, .38), (.55, .73), (.25, .38)]]
    if digit == '5':
        return [[(0, 1), (1, 1), (1, 1-y), (x, 1-y), (x, h), (1-c, h), (1, h-c),
                 (1, c), (1-c, 0), (c, 0), (0, c), (0, .26), (x, .26), (x, y+inner),
                 (x+inner, y), (1-x-inner, y), (1-x, y+inner), (1-x, l-inner), (1-x-inner, l), (0, l)]]
    if digit in '69':
        rings = [[(0, c), (c, 0), (1-c, 0), (1, c), (1, h-c), (1-c, h), (x, h),
                  (x, 1-y-inner), (x+inner, 1-y), (1-x, 1-y), (1-x, .746), (1, .746),
                  (1, 1-c), (1-c, 1), (c, 1), (0, 1-c)], rectangle(x, y, 1-2*x, l-y, inner)]
        return rings if digit == '6' else [[(1-u, 1-v) for u, v in ring] for ring in rings]
    if digit == '7':
        return [[(0, 1), (1, 1), (1, .83), (.52, 0), (.225, 0), (.731, .834), (0, .834)]]
    if digit == '8':
        return [[(0, c), (c, 0), (1-c, 0), (1, c), (1, mid-.064), (1-c*.96, mid), (1, mid+.064),
                 (1, 1-c), (1-c, 1), (c, 1), (0, 1-c), (0, mid+.064), (c*.96, mid), (0, mid-.064)],
                rectangle(x, y, 1-2*x, l-y, inner), rectangle(x, h, 1-2*x, 1-y-h, inner)]
    raise ValueError(digit)


def vinyl(digit, style, stroke):
    """Cut contours into ruled strips that can bend round the sleeve."""
    paths = outlines(digit, style, stroke)
    if style == 'round' and digit in '05':
        # Soften the stamped chamfers. Keep the other families square.
        paths = [[(.77*a[0]+.23*b[0], .77*a[1]+.23*b[1]) for i, a in enumerate(ring)
                  for b in (ring[i-1], ring[(i+1) % len(ring)])] for ring in paths]
    levels = sorted({round(y, 6) for loop in paths for _, y in loop} | {i/12 for i in range(13)})
    for bot, top in zip(levels, levels[1:]):
        if top - bot < 1e-5:
            continue
        mid = .5*(bot+top)
        pairs = []
        for loop in paths:
            for (xa, ya), (xb, yb) in zip(loop, loop[1:]+loop[:1]):
                if (ya < mid) != (yb < mid):
                    pairs.append([xa + (xb-xa)*(y-ya)/(yb-ya) for y in (mid, bot, top)])
        pairs.sort()
        assert len(pairs) % 2 == 0
        for (_, xa, xb), (_, xc, xd) in zip(pairs[::2], pairs[1::2]):
            if xc-xa + xd-xb > .002:
                yield [(xa, bot), (xc, bot), (xd, top), (xb, top)]


def sew(k, spec, outer, team, alliance, rng, materials, refine=None):
    """refine (off by default): the second look at real covers. Fabric pulled tight over square boards has
    small corner radii, a crisp upper edge, folded corner flaps and hardly any mottling."""
    band, mark = spec["cloth"], spec["number"]
    tight = refine or {}
    # The two sets of bumpers need not carry identical graphics. Most
    # use a shared cut pattern. Keep just the differences by colour.
    mark = {**mark, **mark.get("by_alliance", {}).get(alliance, {})}
    h, corner = outer/2, tight.get("corner", .046)
    flat, zc = h-corner, Z0+HEIGHT/2
    # Trim the pad at its junctions. Two very slightly different half-rolls show in grazing light.
    mat = f"sleeve_{team}"
    color = [.662, .070, .079] if alliance == "red" else [.082, .161, .395]
    color = band.get(alliance, color)
    materials[mat] = dict(color=[round(a*band['gain'], 4) for a in color], rough=.89,
                          cloth=band['wear'], emission=.27)
    materials[mat+'_edge'] = dict(color=[a*.68 for a in color], rough=.92)
    materials[mat+'_fade'] = dict(color=[min(1, a*1.12+.043) for a in color], rough=.95)
    if tight:
        # Keep a trace of each team's own dye lot.
        color = [(1-tight['own'])*a+tight['own']*b for a, b in zip(tight[alliance], color)]
        gain = 1 + .5*(band['gain']-1)
        base = [round(min(.98, a*gain), 4) for a in color]
        fabric = dict(rough=tight['rough'], sheen=tight['sheen'], emission=tight['emission'][alliance])
        materials[mat] = dict(color=base, cloth=round(tight['mottle']*band['wear'], 4), **fabric)
        materials[mat+'_edge'] = dict(color=[a*.80 for a in base], **fabric)
        materials[mat+'_fade'] = dict(color=[min(1, a*1.05+.012) for a in base], **fabric)
    profiles = [(.0, .016), (.008, .006), (.020, .0), (.049, .0), (.065, .0036),
                (.079, .0), (.117, .0), (.129, .005), (HEIGHT, .017), (HEIGHT, .074),
                (HEIGHT-.014, .085), (.012, .085), (.0, .075)]
    if tight:
        # Two foam rounds behind the cloth leave the faintest waist. The
        # top turns over in under half an inch and carries a bright line.
        profiles = [(.0, .010), (.004, .0035), (.012, .0), (.049, .0004), (.065, .0016),
                    (.081, .0004), (.126, .0), (.1335, .0032), (HEIGHT, .0095), (HEIGHT, .074),
                    (HEIGHT-.014, .085), (.012, .085), (.0, .075)]
    side_phase = rng.uniform(0, 6.28, 4)

    def outward(side, u, z):
        # Sleeve wrinkles are anchored to the pad, including the lettering.
        phase = side_phase[side]
        if tight:
            # Tension runs lengthwise. Pulls fan out from the corners and
            # die away in a hand's width.
            pull = math.exp(-(flat-min(abs(u), flat))/.055)
            return (-.0009 + .0007*math.cos(17*u+phase+2*z)
                    - tight['pucker']*pull*(.5+.5*math.sin(95*z+31*u+phase))
                    - .0006*math.exp(-((abs(u)-band['seam'])/.004)**2))
        return (-.0016 + .00105*math.cos(31*u+phase+3*z)
                + .00067*math.sin(102*u+9*z+phase)
                - .0022*math.exp(-((abs(u)-band['seam'])/.006)**2))

    def surface(side, u, z, lift=0):
        d = float(np.interp(z, [a for a, _ in profiles[:9]], [b for _, b in profiles[:9]]))
        normal = NORMALS[side]
        tangent = NORMALS[(side+1) % 4]
        return normal*(h-d+outward(side, u, z)+lift) + tangent*u + UP*(Z0+z)

    verts, skip = [], set()
    m = len(profiles)
    # The roller opening controls pickups. A raised tray can collect
    # over a continuous numbered bumper. Only cut an actual pad gap.
    gap = spec['intake'].get('bumper_gap', 0)/2
    opening = spec['intake'].get('gap_face', 0)
    if gap and (opening not in range(4) or gap >= flat or mark['positions'][opening] is not None):
        raise ValueError('Bumper opening needs two short pads and no central number')
    for side, n in enumerate(NORMALS):
        r = NORMALS[(side+1) % 4]
        along = np.linspace(-flat, flat, 69)
        if side == opening and gap:
            # Keep a real aperture under the roller, cap both ends of the cut sleeve.
            along = np.r_[np.linspace(-flat, -gap, 10), np.linspace(gap, flat, 10)]
            skip.add(len(verts)//m+9)
        for u in along:
            for z, offset in profiles:
                verts.append(n*(h-offset+outward(side, u, z)) + r*u + UP*(Z0+z))
        for t in np.linspace(0, np.pi/2, 9)[1:-1]:
            direction = n*math.cos(t) + r*math.sin(t)
            for z, offset in profiles:
                # The return under the cap has its own smaller radius.
                radius = max(.009, corner - offset) - .002
                origin = (n+r)*(min(flat, h-offset-.009))
                verts.append(origin+direction*radius+UP*(z+Z0))
    count = len(verts)//m
    faces = [[i*m+j, ((i+1) % count)*m+j, ((i+1) % count)*m+(j+1) % m, i*m+(j+1) % m]
             for i in range(count) if i not in skip for j in range(m)]
    for i in skip:
        faces.extend([list(range(i*m,(i+1)*m)),list(range((i+1)*m,(i+2)*m))[::-1]])
    k.add(mat, verts, faces)
    if tight.get('flap'):
        # Corner of the cover folded round and stapled. It ends in a clean
        # vertical edge on one face, a little proud of the cloth below.
        side_of = rng.integers(0, 2, 4)
        for i, n in enumerate(NORMALS):
            face, s = (i, 1.) if side_of[i] else ((i+1) % 4, -1.)
            u1 = s*(flat-tight['flap']*rng.uniform(.75, 1.2))
            pts = [surface(face, u1+s*.0015*math.sin(40*z), z, .0009) for z, _ in profiles[1:9]]
            k.tube(mat+'_edge', pts, [.0011]*len(pts), 4)
    for face, offset in enumerate(mark["positions"]):
        seams = [-band['seam'],band['seam']]
        if tight:
            seams = []
        if 'join' in band:
            seams.append(band['join'])
        for u in seams:
            if face == opening and gap and abs(u) <= gap+.005:
                continue
            for shift, label, r in [(0, "_edge", .0021), (.0038, "_fade", .0013)]:
                if u == band.get('join'):
                    r *= 1.85
                pts = [surface(face, u+shift, z, .0011) for z, _ in profiles[:9]]
                k.tube(mat+label, pts, [r]*len(pts), 5)
        # Loose threads, a few areas of broken nap and a small dark rub on the lower edge.
        for i in range(int(13*band['wear']*tight.get('threads', 1.))):
            u = rng.uniform(-flat+.04, flat-.04)
            z = rng.choice([.013, .023, .034, .108, .123]) + rng.uniform(-.005, .005)
            length = rng.uniform(.004, .034)
            if face == opening and gap and -gap-length <= u <= gap:
                continue
            k.bar(mat+('_fade' if rng.random() < .7 else '_edge'), surface(face, u, z, .001),
                  surface(face, u+length, z+rng.uniform(-.004,.004), .001), .0013, rng.uniform(.001,.004))
        if offset is None:
            continue
        chunks = offset if isinstance(offset, list) else [(str(team), offset)]
        spacing, height = mark["spacing"], mark["height"]
        width = (mark["width"]-(len(str(team))-1)*spacing)/len(str(team))
        for text, center in chunks:
            face_scale = mark.get('scale', [1.]*4)[face]
            dh = mark.get('lift', [0.]*4)[face]
            if mark.get("number_patch"):
                half=(len(text)*(width+spacing)-spacing)*face_scale/2+.023
                for lo,hi in zip(profiles[1:8],profiles[2:9]):
                    k.sheet("vinyl",[surface(face,center+sign*half,z,.002) for sign,z in
                                      [(-1,lo[0]),(1,lo[0]),(1,hi[0]),(-1,hi[0])]])
            for j, char in enumerate(text):
                u0 = center + (j-.5*(len(text)-1))*(width+spacing)*face_scale
                dy = rng.uniform(-.0018, .0018)
                slope = mark["slant"] + rng.uniform(-.015, .015)
                for strip in vinyl(char, mark["shape"], mark["thickness"]):
                    points = []
                    for x, y in strip:
                        u = u0+face_scale*(width*(x-.5)+height*(y-.5)*slope)
                        z = zc-Z0+(y-.5)*height*face_scale+dy+dh
                        if abs(u) > flat+.001:
                            raise ValueError(f"{team} vinyl runs past corner: {u} vs {flat}")
                        p = surface(face, u, z, .0031)
                        if not points or np.linalg.norm(p-points[-1]) > .00005:
                            points.append(p)
                    if len(points) >= 3:
                        k.sheet(mark.get('number_patch','vinyl'), points)
