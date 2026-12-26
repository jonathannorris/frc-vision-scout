"""Einstein hall. Origin for the seating plan is the midpoint of the far rail.

Use stands(length/2, width, seed), structure(length/2, width, seed) and
floods(length/2, width) with the season's own field. Merge MATERIALS and
call write_surfaces(job / 'surfaces', seed) at build time. Each bank shares
a texture atlas across upright rows. Only the apron and lowest tier need
individual bodies. No camera images are inputs.
"""
from __future__ import annotations

import math
import random

import cv2
import numpy as np

import venue as VN
from people import look, person

# Left and right limits from midfield, rows, and rise of each successive row.
BANKS = [(-52., -12., 13, .212), (-10.8, -1., 14, .188),
         (-1., 12.9, 19, .223), (14.1, 48., 15, .231)]
RUN, PITCH, BOTTOM = .77, .373, 1.57
FRONT = 4.12

# Shirt inks, not illuminated pixel values. Groups of matching shirts are
# interspersed with dark jackets, white lettering, badges and individual fans.
INKS = [(22, 21, 29), (31, 26, 35), (35, 32, 44), (40, 42, 50), (27, 36, 63),
        (45, 26, 39), (65, 42, 37), (83, 82, 87), (148, 33, 36), (199, 53, 42),
        (155, 55, 87), (202, 85, 39), (174, 127, 42), (174, 162, 154), (38, 69, 133),
        (34, 94, 180), (56, 107, 88), (73, 61, 115), (105, 170, 46), (44, 132, 157)]
WEIGHTS = [17, 11, 7, 6, 8, 6, 3, 4, 6, 4, 3, 3, 2, 6, 6, 4, 3, 3, 2, 2]
SKINS = [(223, 166, 138), (203, 140, 115), (235, 184, 157), (172, 109, 84),
         (123, 80, 63), (93, 57, 48), (225, 161, 121), (188, 143, 120)]
HAIR = [(22, 17, 21), (34, 23, 22), (16, 16, 21), (65, 42, 32), (136, 94, 59),
        (183, 146, 95), (44, 33, 29), (106, 91, 77)]


def shade(c, v):
    return tuple(min(255, int(k*v)) for k in c)


def fan(im, rng, x, y, shirt):
    """One seated figure at about 110 px/m, (x,y) at the chin. Paint
    highlights separately so faces still read after foreshortening."""
    def oval(a, b, w, h, c):
        cv2.ellipse(im, (x+a, y+b), (w, h), 0, 0, 360, c, -1)
    def line(a, b, u, v, t, c):
        cv2.line(im, (x+a, y+b), (x+u, y+v), c, t)
    def poly(points, c):
        cv2.fillConvexPoly(im, np.array(points, np.int32)+[x, y], c)

    pick, prob = rng.choice, rng.random
    skin = shade(pick(SKINS), rng.uniform(.72, 1.1))
    hair = shade(pick(HAIR), rng.uniform(.5, 1.25))
    w = rng.randint(12, 18)
    lean = rng.randint(-4, 4)
    if prob() < .32:
        oval(lean, -6, 12, 16, hair)
        oval(lean, 4, 14, 10, hair)
    # Sloping shoulders, neck, a darker fold along one side.
    skirt = shade(shirt, .52)
    poly([(-w, 9), (-5, 3), (5, 3), (w, 8), (w-2, 47), (-w+2, 47)], shirt)
    poly([(-w, 11), (-w+8, 17), (-w+5, 37), (-w, 35)], skirt)
    poly([(w-3, 14), (w, 9), (w, 42), (2, 41)], shade(shirt, .74))
    line(-w+1, 9, -5, 4, 2, shade(shirt, 1.43))
    oval(0, 5, 5, 5, shade(skin, .58))
    oval(lean, -9, 9, 12, hair)
    off = lean+rng.randint(-3, 3)
    oval(off, -8, 7, 10, shade(skin, .68))
    oval(off+2, -9, 5, 8, skin)
    oval(lean, -17, 8, 4, hair)
    line(lean-7, -18, lean-3, -20, 2, shade(hair, 1.6))
    if prob() < .15:
        oval(lean, -17, 10, 6, shirt)
        line(lean-8, -14, off+10, -14, 2, skirt)
    eyes = shade(hair, .56) if prob() < .23 else shade(skin, .44)
    for d in [-3, 3]:
        line(off+d-1, -9, off+d+1, -9, 1, eyes)
    line(off, -8, off+1, -5, 1, shade(skin, 1.21))
    line(off-2, -3, off+2, -3, 1, shade(skin, .36))
    if prob() < .54:
        # Lanyard and credential
        ink = pick([(141, 118, 85), (34, 82, 139), (154, 49, 45), (155, 139, 144)])
        for d in [-6, 6]:
            line(d, 4, lean, 22, 1, ink)
        line(lean, 22, lean, 26, 4, (159, 165, 179))
    if prob() < .59:
        for i in range(rng.randint(1, 3)):
            line(-8+i, 14+i*3, 7-i, 14+i*3, 2, pick([hair, (161, 157, 160), skin]))
    raised = pick([-1, 1]) if prob() < .09 else 0
    for d in [-1, 1]:
        h = -6 if raised == d else rng.randint(21, 28)
        line(d*(w-3), 11, d*(w+1), h, 8, skirt)
        line(d*(w-3), 11, d*(w+1), (11+h)//2, 7, shade(shirt, 1.14))
        arm = shade(skin, .74) if prob() < .54 else shirt
        a, b = (d*19, -19) if h < 0 else (d*rng.randint(2, 12), rng.randint(18, 36))
        line(d*(w+1), h, a, b, 5, arm)
        oval(a, b, 3, 3, skin)
        if prob() < .11:
            line(a, b-4, a, b+1, 4, (161, 189, 234))


def bank_image(i, seed):
    left, right, rows, _ = BANKS[i]
    rng = random.Random(int(seed)*177+i)
    n = round((right-left)/PITCH)
    pitch, step = 42, 86
    h, w = rows*step, n*pitch
    im = np.zeros((h, w, 3), np.uint8)

    for row in range(rows):
        tile = im[step*row:step*(row+1)]
        tile[49:] = (12, 10, 16)
        until = -1
        offset = rng.uniform(-.47, .47)
        for j in range(-1, n+1):
            if j >= until:
                group = rng.choices(INKS, WEIGHTS)[0]
                until = j+rng.randrange(3, 14)
            c = group if rng.random() < .68 else rng.choices(INKS, WEIGHTS)[0]
            if i == 2 and 8.6 < left+j*PITCH < 12.85 and rows-row in (3, 4) and rng.random() < .84:
                c = INKS[11]
            if i == 2 and 9.5 < left+j*PITCH < 12.65 and row in (0, 1) and j%5 != 0:
                c = INKS[11 if j%2 else 9]
            x = round((j+.5+offset+rng.uniform(-.12, .12))*pitch)
            y = round(32+rng.uniform(-8, 8))
            fan(tile, rng, x, y, shade(c, rng.uniform(.57, 1.15)))
    # Some teams sit in brighter pools. Keep detail inside the shadows.
    noise = np.random.default_rng([seed, 21, i])
    patch = cv2.resize(noise.normal(1, .124, (rows, n//4)).astype('f'), (w, h), interpolation=cv2.INTER_CUBIC)
    patch *= noise.normal(1, .108, (h, w)).astype('f')
    # Mild falloff at the top of the bowl.
    patch *= np.linspace(.945, 1., h, dtype='f')[:, None]
    # Give the darker material a little neutral fill.
    im = np.clip(im*.86+np.array([13, 13, 18], dtype='f')*(im.max(2) > 0)[:, :, None], 0, 255).astype('uint8')
    alpha = (im.max(2) > 0).astype('uint8')*255
    pic = np.dstack([np.clip(im[:, :, ::-1]*patch[:, :, None], 0, 255).astype('uint8'), alpha])
    return cv2.GaussianBlur(pic, (5, 5), .88)


def write_surfaces(folder, seed):
    folder.mkdir(exist_ok=True, parents=True)
    for i in range(len(BANKS)):
        cv2.imwrite(str(folder/f'section{i}.png'), bank_image(i, seed))


MATERIALS = {
    **{f'hall_fans{i}': dict(color=(.02, .018, .021), rough=1., person=dict(image=f'section{i}.png', gain=g, cut=True))
       for i, g in enumerate([1.45, .656, .70, .67])},
    'hall_dark': dict(color=(.004, .004, .005), rough=.98),
    'hall_deck': dict(color=(.009, .008, .011), rough=.73),
    'hall_fence': dict(color=(.25, .245, .26), rough=.48, metallic=.59, emission=.27),
    'hall_rail': dict(color=(.41, .41, .43), rough=.45, metallic=.55, emission=1.32),
    'hall_lip': dict(color=(.24, .19, .106), rough=.45, metallic=.35),
    'hall_chair': dict(color=(.018, .02, .024), rough=.69),
}


def stairs(bag, x, y, rows, rise):
    for j in range(rows*2):
        z = .78+(j+1)*rise*.5
        bag.box('hall_deck', x, y+j*RUN/2, 0, 1.24, RUN/2, z)
        bag.box('hall_rail', x, y+(j-.5)*RUN/2, z-.028, 1.23, .04, .037)
    for u in (x-.58, x+.58):
        a = np.array([u, y-.12, 1.88])
        b = a+[0, rows*RUN, rows*rise]
        for v in (0, -.86):
            bag.tube('hall_rail', [a+[0, 0, v], b+[0, 0, v]], [.024]*2, 6)
        for p in np.linspace(a, b, rows*5+1):
            bag.box('hall_rail', p[0], p[1], p[2]-1.02, .03, .03, 1.02)


def stands(cx, width, seed):
    """Raked banks of crowd cards above two rows of modelled fans."""
    rng = np.random.default_rng([seed, 1])
    bag = VN.Bag()
    y = width+FRONT
    for i, (a, b, n, rise) in enumerate(BANKS):
        # The camera sees even the side sections head on at the face of
        # each riser. Keep their verticals upright in all three views.
        verts, faces, uv = [], [], []
        for row in range(n):
            back = y+row*RUN
            z = BOTTOM+row*rise
            # A dark riser under each card closes the sight line to the
            # concourse under the seats at either side of an aisle.
            bag.box('hall_deck', cx+(a+b)/2, back+.39, 0., b-a, .771, z+.056)
            k = len(verts)
            verts.extend([[cx+a, back, z], [cx+b, back, z], [cx+b, back, z+.742], [cx+a, back, z+.742]])
            faces.append([k, k+1, k+2, k+3])
            lo, hi = (row+.025)/n, (row+.98)/n
            uv.extend([0, lo, 1, lo, 1, hi, 0, hi])
        bag.extra.append(dict(kind='mover', name=f'bank{i}', mats=[f'hall_fans{i}'], role='venue',
                              verts=verts, faces=faces, fmat=[0]*n, flat=list(range(n)), uv=uv,
                              frames=[1], loc=[[0, 0, 0]], quat=[[1, 0, 0, 0]], size=1.))
        bag.box('hall_deck', cx+(a+b)/2, y-.34, 0, b-a, .84, .84)
        for u in np.arange(a, b, 2.15):
            v = min(b, u+2.15)
            bag.box('hall_fence', cx+(u+v)/2, y-.72, 1.647, v-u, .034, .036)
            bag.box('hall_fence', cx+(u+v)/2, y-.72, .99, v-u, .034, .026)
            bag.box('hall_fence', cx+u, y-.72, .84, .045, .045, .83)
            for j in np.arange(u+.14, v, .14):
                bag.box('hall_fence', cx+j, y-.72, 1., .018, .018, .65)
    for x, n, rise in [(-11.4, 14, .188), (13.5, 15, .231)]:
        stairs(bag, cx+x, y, n, rise)
        for k in range(5):
            bag.box('hall_deck', cx+x, y-2.+k*.39, 0, 1.19, .4, .16*(k+1))
            bag.box('hall_rail', cx+x, y-2.2+k*.39, .16*(k+1)-.03, 1.19, .02, .03)
    bag.box('hall_deck', cx, y-1.61, 0, 22, 1.74, .23)
    bag.box('hall_deck', cx, y-2.42, .22, 22, .026, .04)
    # Bags and camera cases underneath the seats.
    for j in range(34):
        u = cx+10.8*math.sin(j*14.)
        bag.box('hall_chair', u, y-1.72, .23, .30, .235, .22, .12*j)
        bag.box('hall_deck', u, y-1.84, .33, .218, .07, .044)
    # The two rows use different pitches and positions. Dark sections
    # share the kit's reduced gain, the floor seats catch the field light.
    for k in range(2):
        for j, x in enumerate(np.arange(-15., 15., .57 if not k else .47)):
            if -12.12 < x < -10.69 or 12.77 < x < 14.24:
                continue
            z = .84 if k else (.23 if abs(x) < 10.89 else 0.)
            q = y-(.31 if k else 1.88)
            u = cx+x+rng.normal(0, .045)
            v = q+rng.normal(0, .093)
            up = rng.random() < (.08 if k else .09)
            if not up:
                bag.box('hall_chair', u, v, z+.38, .424, .41, .044)
                bag.box('hall_chair', u, v+.20, z+.4, .425, .045, .46)
                for d in (-.18, .18):
                    bag.box('hall_fence', u+d, v-.14, z, .024, .024, .39)
                    bag.box('hall_chair', u+d, v+.16, z, .025, .025, .39)
            if not k and (rng.random() < .11 or 1.1 < x < 1.65):
                continue
            c = str(rng.choice(['black', 'black', 'black', 'navy', 'maroon', 'grey', 'red', 'green', 'blue', 'white']))
            if not k and -3.4 < x < 1.:
                c = ['red', 'red', 'white', 'black', 'green', 'red', 'maroon', 'black'][int((x+3.4)/.615)]
            lk = look(rng, shirt='shirt_'+c)
            if k and abs(x) < 10 and c == 'white':
                lk['shirt'] = 'shirt_grey'
            if not k and abs(x) > 4.5 and c == 'white':
                lk['shirt'] = 'shirt_maroon'
            if k and abs(x) > 4.5 and c in ('maroon', 'green', 'red', 'grey'):
                lk['shirt'] = 'shirt_navy' if j%3 == 2 else 'shirt_black'
            if not k and j%2 == 0:
                lk['sit'] = 'forward'
            person(bag, rng, u, v, -math.pi/2+rng.normal(0, .29), 'stand' if up else 'sit',
                   VN.far(lk) if k or abs(x) > 5.3 else lk, z=z, seat=.42, low=True)
    # Photographers on the lower apron, in front of the seats.
    for u, turn in ((cx+.18, -.21), (cx+2.42, .32), (cx-4.4, -.32)):
        v = y-2.61
        lk = look(rng, shirt='shirt_black', pants='pants_black')
        lk.update(sit='forward', top='tee')
        person(bag, rng, u, v, -math.pi/2+turn, 'sit', lk, z=0., low=True)
        bag.box('hall_chair', u, v, 0., .34, .31, .42, turn)
        bag.box('hall_deck', u, v-.50, .84, .18, .084, .11, turn)
        bag.tube('hall_chair', [(u, v-.52, .89), (u+.061*turn, v-.67, .89)], [.044, .061], 8)
        bag.tube('hall_fence', [(u, v-.56, .89), (u, v-.572, .89)], [.052, .052], 9)
        bag.tube('hall_chair', [(u, v-.49, 0), (u, v-.49, .845)], [.012, .012], 6)
    # Openings into the central aisle, and the low barricades at the ends.
    for a, b in [(-10.5, -6.2), (6.6, 10.55)]:
        VN.barricade(bag, cx+a, y-2.34, cx+b, y-2.34, .96)
    return bag.objects('stands')


MATERIALS.update({
    'hall_roof': dict(color=(.006, .007, .009), rough=.97, emission=.8),
    'hall_joist': dict(color=(.044, .046, .056), rough=.7, emission=2.92),
    'hall_blue': dict(color=(.051, .069, .119), rough=.47, metallic=.6, emission=3.34),
    'hall_flange': dict(color=(.078, .125, .23), rough=.46, metallic=.52, emission=3.52),
    'hall_bulb': dict(color=(.93, .935, 1.), emission=163.),
    'hall_marquee': dict(color=(.92, .81, .85), emission=23.),
    'hall_tube': dict(color=(.82, .84, 1.), emission=44.),
    'hall_grille': dict(color=(.014, .012, .014), emission=.8),
    **{f'hall_plaster{i}': dict(color=(.53, .484, .382), rough=.9, emission=v)
       for i, v in enumerate([27., 23., 17., 12.75, 8.5, 4., 1.5, .65, .21])},
    **{f'hall_pixel{i}': dict(color=c, emission=e)
       for i, (c, e) in enumerate([((.97, .85, .83), 24), ((.96, .54, .55), 9), ((.86, .62, .81), 16),
                                 ((.16, .23, .42), 9), ((.08, .06, .08), 4), ((.69, .82, 1.), 31)])}
})


def screen(bag, x, y, z, right, rng):
    """A suspended four-sided video board. Only lower corners are in shot."""
    w, h = 3.35, 1.94
    s = -1 if right else 1
    bag.box('hall_dark', x, y, z-.11, w+.21, w+.21, h+.27)
    for j in range(10):
        bag.box('hall_joist', x-w/2+j*w/9, y, z-.14, .037, w, .036)
    # Different, unbranded feeds on adjacent faces. Bright ribbons below.
    for k in range(2):
        def block(m, a, b, du, dv, layer=0):
            d = w*.5+.115+layer*.007
            if k:
                bag.box(m, x+d*s, y+a, z+b, dv*.015, du, dv)
            else:
                bag.box(m, x+a, y-d, z+b, du, .007, dv)
        block('hall_pixel4', 0, 0, w, h)
        for j in range(14):
            for col in range(23):
                t = rng.choice([0, 0, 1, 2, 3, 3, 4, 4, 4, 4, 5])
                block('hall_pixel'+str(t), (col-11)*w/23, .02+j*.13, w/23, .132, 2)
        if (k == 1 and not right) or (k == 0 and right):
            block('hall_marquee', 0, .005, w, .46, 4)
            for j in range(7):
                block('hall_pixel'+str(rng.choice([1, 2, 3, 4, 5])), (j-3)*.47, .18, .37, .075, 6)
        block('hall_tube', 0, .014, w, .026, 8)
        if not right:
            block('hall_pixel1', -.13, .077, 1.09, .09, 9)
            block('hall_pixel4', -1.03, .094, .38, .071, 9)
        else:
            # The right feed alternates cool shadows and brighter shirt colours.
            for row in range(4):
                for j in range(19):
                    c = rng.choice((0, 1, 2, 2, 3, 4, 4, 5, 5))
                    block(f'hall_pixel{c}', (j-9)*.174, .044+row*.098, .165, .095, 9)


def structure(cx, width, seed):
    """Trussed ceiling, vents on the concourse wall and splayed blue steel."""
    bag = VN.Bag()
    rng = random.Random(seed+812)
    y = width+20.8
    bag.box('hall_roof', cx, y-14, 7.52, 110, 55, .2)
    bag.box('hall_dark', cx, y+.25, 0, 110, .2, 10)
    for d in (-1, 1):
        bag.box('hall_dark', cx+d*49, 6, 0, .15, 65, 12)
    for i in range(9):
        bag.box('hall_plaster'+str(i), cx-12, y, 4.48+i*.22, 71, .2, .22)
    for x in np.r_[np.arange(-47, -32, 2.28), np.arange(-27, -17, 1.87), [-12.2, -10.8, -5.2, -3.45, -1.9, 19., 20.52]]+cx:
        bag.tube('hall_grille', [(x, y-.17, 5.565), (x, y-.1, 5.565)], [.393]*2, 16)
        bag.tube('hall_dark', [(x, y-.20, 5.565), (x, y-.17, 5.565)], [.335]*2, 16)
    for x in np.arange(-46, 49, 2.65)+cx:
        bag.box('hall_joist', x, 9, 7.27, .15, 40, .17)
    for v in np.arange(-4, 30, 3.42):
        bag.box('hall_joist', cx, v, 7.16, 93, .09, .13)
        if 15 < v < 24:
            bag.box('hall_joist', cx, v, 6.71, 93, .092, .12)
            for j, x in enumerate(np.arange(-45, 45, .9)+cx):
                a, b = (6.79, 7.17) if j%2 else (7.17, 6.79)
                bag.tube('hall_joist', [(x, v, a), (x+.9, v, b)], [.049]*2, 4)
    for v in [11., 16., 20., 24.3, 27.5]:
        for x in np.arange(-39, 40, 3.65)+cx:
            if abs(x-cx) > 13 and (v < 24 or rng.random() < .89):
                continue
            if rng.random() < .19:
                continue
            for dx in (0, .41):
                bag.tube('hall_dark', [(x+dx, v, 6.19), (x+dx, v, 7.29)], [.049, .017], 6)
                bag.tube('hall_bulb', [(x+dx, v, 6.145), (x+dx, v, 6.19)], [.081]*2, 9)
    # Smaller pairs of lights above the side sections, visible in the wide shot.
    for u in (-36., -31., -29.5, -26., -23.5, -21., -18., 21., 30., 33.5):
        for dx in (0., .31):
            x = cx+u+dx
            v = 23.5 if u > -31 else 26.75
            bag.tube('hall_bulb', [(x, v, 6.69), (x, v, 6.76)], [.078]*2, 8)
    for x in (-46, -25, -2.5, 19, 42):
        p = np.array([cx+x, y-4.55, 3.21])
        for dx in (-2.83, 0, 2.83):
            q = p+[dx, -.5*abs(dx), 4.52]
            bag.tube('hall_blue', [p, q], [.44, .46], 8)
            bag.tube('hall_flange', [p+[.15, -.39, 0], q+[.15, -.39, 0]], [.067]*2, 4)
    screen(bag, cx-12.86, 1.36, 4.17, False, rng)
    screen(bag, cx+15.11, 3.48, 4.19, True, rng)
    return bag.objects('roof', camera_only=True)


def floods(cx, width):
    # A short warm beam picks out a few orange shirts high on the right.
    spots = [dict(loc=[cx+11., width+15.93, 6.89], angles=[1.11, 0, 0],
                  size=2.35, size_y=.27, power=292., color=[1., .55, .29], spread=.65)]
    return spots+[dict(loc=[cx+x, width+4.25, 10.4], angles=[.73, 0, 0], size=7., size_y=2.8,
                 power=p, color=[1., .888, .825], spread=1.73)
            for x, p in [(-20., 1230.), (-9., 615.), (1., 510.), (11., 418.), (21., 443.)]]
