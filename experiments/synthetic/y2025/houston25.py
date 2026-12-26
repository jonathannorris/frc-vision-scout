"""Steep seats in the Houston hall. Small spectators painted at build time.

The individual fan drawing and palettes are adapted from the local 2024
houston.py. This year's banks start lower, with a red/blue chase of light
over the upper rows. The slope, lights and seats are in world space.
"""
from __future__ import annotations

import random
import cv2
import numpy as np

import venue as VN
from y2025.field25 import CX, CY, L, W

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
    """One seated figure at about 90 px/m, (x,y) at the chin. Paint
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


# Ends of the raked sections in a clockwise loop. Each UV image holds
# several overlapping rows. The lower front riser is solid.
BANKS = [
    ((-7.7, 13.36, 1.026), (1, 0), (0, 1), 15.42, 12, .238, .338),
    ((7.72, 13.36, 1.026), (1, 0), (0, 1), 17.96, 12, .238, .338),
    ((-7.6, -19., .16), (0, 1), (-1, 0), 43., 13, .211, .49),
    ((L+7.6, 27., .16), (0, -1), (1, 0), 43., 13, .211, .49),
    ((L+8., -8., .64), (-1, 0), (0, -1), L+16., 9, .286, .54),
]

# Coloured wash in RGB. Broad, overlapping footprints of stage fixtures.
ROSE = (1.48, .226, .46)
VIOLET = (.62, .365, 1.53)
AZURE = (.37, .58, 1.75)
CHERRY = (1.76, .224, .43)
WASH = [
    [(.0, (.86, .32, .409)), (.18, (.81, .363, .74)), (.31, (.634, .63, 1.27)), (.48, (.696, .647, 1.36)), (.86, AZURE), (1., (.52, .47, 1.68))],
    [(.0, AZURE), (.15, VIOLET), (.32, (1.37, .46, .52)), (.58, (1.65, .406, .53)), (.76, (1.47, .44, .54)), (1., (1.12, .39, 1.18))],
    [(.0, VIOLET), (.26, (1.36, .49, .66)), (.34, (1.62, .53, .85)), (.413, (1.25, .52, 1.58)), (.58, AZURE), (.64, (.93, .39, 1.66)), (.73, (1.49, .44, 1.12)), (.84, (1.32, .42, .76)), (1., VIOLET)],
    [(.0, AZURE), (.33, (.747, .54, 1.64)), (.51, ROSE), (.69, (.95, .67, 1.29)), (.77, AZURE), (1., VIOLET)],
    [(.0, VIOLET), (.32, ROSE), (.55, AZURE), (.75, VIOLET), (1., ROSE)],
]


def bank_image(i, seed):
    _, _, _, span, rows, _, _ = BANKS[i]
    rng = random.Random(int(seed)*8177+i)
    n = round(span/(.347 if i < 2 else .245))
    pitch, step = 41, (31 if i < 2 else 35)
    h, w = rows*step+27, n*pitch
    img = np.empty((h, w, 3), np.uint8)
    img[:] = (16, 12, 22)
    for row in range(rows+1):
        until = -1
        offset = rng.uniform(-.5, .5)
        for j in range(-1, n+1):
            if j >= until:
                group = rng.choices(INKS, WEIGHTS)[0]
                until = j+rng.randrange(3, 13)
            c = group if rng.random() < .66 else rng.choices(INKS, WEIGHTS)[0]
            x = round((j+.5+offset+rng.uniform(-.13, .13))*pitch)
            y = round(24+step*row+rng.uniform(-10, 9))
            fan(img, rng, x, y, shade(c, rng.uniform(.58, 1.23)))
    noise = np.random.default_rng([seed, 12, i])
    uv = np.arange(w)/w
    centers, rgb = zip(*WASH[i])
    light = np.array([np.interp(uv, centers, c) for c in zip(*rgb)], np.float32).T
    depth = np.arange(h, dtype='f')[:, None]/h
    if i < 2:
        # A few uncoloured rows just above the floor.
        f = np.clip((depth-.57)*3, 0, 1)[:, :, None]
        wash = (1-f)*light+f*np.array([.95, .82, .97], 'f')
    else:
        f = np.exp(-((depth-.46)/.195)**2)
        wash = (.293+.72*f[:, :, None])*light + .301
    value = img.astype('f')
    grey = value @ np.array([.42, .44, .14], 'f')
    fill = cv2.resize(noise.normal(1, .16, (rows, n//4)).astype('f'), (w, h), interpolation=cv2.INTER_CUBIC)
    fill *= noise.normal(1, .13, (h, w)).astype('f')
    pic = ((grey[:, :, None]*.64+value*.36)*.81+19)*wash*fill[:, :, None]
    if i == 1:
        pic *= np.array([.873, 1.017, 1.127], 'f')
    if i == 3:
        pic *= np.array([.813, 1.045, 1.078], 'f')
    if i == 2:
        pic *= np.array([1.03, .976, 1.009], 'f')
    if i < 2:
        # A few locally whiter light pools break up the saturated wash.
        pic += .22*np.maximum(grey-104., 0)[:, :, None]
    return cv2.GaussianBlur(np.clip(pic[:, :, ::-1], 0, 255).astype('uint8'), (13, 13), 1.58 if i < 2 else 1.02)


def write_surfaces(folder, seed):
    for i in range(len(BANKS)):
        cv2.imwrite(str(folder/f'seats{i}.png'), bank_image(i, seed))


MATERIALS = {
    **{f'hall_fans{i}':dict(color=(.115, .118, .157) if i == 0 else (.037, .056, .067) if i == 1 else (.101, .098, .21), rough=1., specular=.03, emission=1.4,
                            person=dict(image=f'seats{i}.png', gain=g))
       for i, g in enumerate([.744, .783, 2.37, 1.04, .86])},
    'hall_banner':dict(color=(.052, .046, .283), rough=.92, emission=4.),
    'hall_flare':dict(color=(.21, .213, 1.), rough=.62, emission=5.4),
    'hall_screen':dict(color=(.74, .76, .78), emission=26., rough=.8),
    'hall_void':dict(color=(.002, .002, .004), specular=.05, rough=.99),
    'hall_deck':dict(color=(.008, .007, .01), rough=.76),
    'hall_fence':dict(color=(.37, .34, .38), rough=.38, metallic=.62, emission=.32),
    'hall_chair':dict(color=(.012, .012, .021), rough=.72),
    'hall_light':dict(color=(.83, .85, 1.), emission=62.),
    'aisle_glass':dict(color=(.027, .034, .109), emission=2.82, alpha=.46, rough=.42),
    'hall_indigo':dict(color=(.039, .036, .179), emission=1.8),
    **{f'hall_wall{i}':dict(color=(.0034, .0033, .023), rough=.9, emission=7.,
                            wall_pool=dict(center=[x, CY, 1.081], radii=[2., 1.77, .54], strength=306.))
       for i, x in enumerate([-5., L+5.])},
}

LIGHTS = [dict(loc=[x, 11.6, 6.9], angles=[.56, 0, 0], size=6.1, size_y=1.55,
               spread=1.81, power=865., color=c)
          for x, c in [(-4., [.89, .53, .95]), (2., [.52, .48, 1.]), (8., [.54, .55, 1.]),
                      (15., [1., .5, .65]), (21.8, [1., .46, .7])]]
LIGHTS += [dict(loc=[x, y, 6.4], angles=[0, s*.71, 0], size=1.44, size_y=8.7, spread=1.63,
                power=1610., color=[.93, .72, 1.])
           for x, s in [(-4.2, 1), (L+4.2, -1)] for y in (-4., 5., 12.)]
LIGHTS += [dict(loc=[x, -6.6, 6.5], angles=[-.62, 0, 0], size=8., size_y=1.5, power=1650.,
                color=[.71, .59, 1.], spread=1.9) for x in (-4., L+4.)]


def stands():
    b = VN.Bag()
    for i, (origin, along, away, span, rows, rise, run) in enumerate(BANKS):
        a = np.array(origin)
        u = np.r_[along, 0.]
        v = np.r_[away, 0.]
        d = a + rows*run*v + [0, 0, rows*rise]
        b.extra.append(dict(kind='quad', name=f'seats{i}', role='venue', mat=f'hall_fans{i}',
                            corners=np.round([d, d+span*u, a+span*u, a], 4).tolist()))
        yaw = np.arctan2(*along[::-1])
        c = a + span*.5*u
        b.box('hall_void', *c[:2], 0., span, .18, a[2], yaw)
        if i > 1:
            b.box('hall_indigo', *(c-.13*v)[:2], a[2]-.05, span, .08, .045, yaw)
    # Aisle balustrades at the sides of the main bank.
    for x in (-3., 23.22):
        for side in (-.52, .52):
            a = np.array([x+side, 12.83, 1.731])
            b.add('aisle_glass', [a, a+[0., 0., -.799], a+[0., 4., 1.045], a+[0., 4., 1.844]], [[0, 1, 2, 3]])
            for z in (-.76, 0.):
                b.tube('hall_indigo', [a+[0, 0, z], a+[0, 4., 1.84+z]], [.025]*2, 6)
            for t in np.arange(0., 4., .188):
                b.box('hall_indigo', a[0], a[1]+t, a[2]-.8+t*.46, .015, .015, .8)
    for i, (x, s) in enumerate([(-5., 1.), (L+5., -1.)]):
        # Light spill at the stations. Leave the sightline over the
        # projection screens open to the high rows at both ends.
        b.box(f'hall_wall{i}', x, CY, .01, .04, 5.84, 1.548)
        for j in range(2):
            b.box('hall_void', x+.027*s, CY, 1.535+j*.023, .023, 5.9, .014)
        b.box('hall_banner', x-.28*s, CY, 1.355, .04, 2.17, 1.26)
        for side in (-1, 1):
            # Truss over the aisle, two angled legs, low fence rails.
            y = CY+side*1.06
            b.tube('hall_void', [(x-.21*s, y, 1.42), (x-.21*s, y+.29*side, 2.52)], [.045]*2, 6)
            b.tube('hall_indigo', [(x-.15*s, y, 1.42), (x-.15*s, y+.29*side, 2.52)], [.014]*2, 6)
            b.box('hall_void', x-.18*s, y+side*.56, 2.446, .085, 1.58, .094)
            for z in (1.015, 1.115, 1.215):
                b.box('hall_fence', x+.27*s, y+side*1.12, z, .027, 1.41, .029)
        # A small bright overhead display bracketed by black supports.
        b.box('hall_void', x-.14*s, CY, 2.28, .08, .924, .459)
        b.box('hall_screen', x-.09*s, CY, 2.339, .026, .815, .359)
        b.box('hall_flare', x-.07*s, CY, 2.438, .019, .817, .019)
        for j in (-1, 1):
            for k in range(4):
                b.box('hall_flare', x-.07*s, CY+j*(.081+k*.073), 2.491+.013*(k%2), .019, .051, .042)
            b.box('hall_banner', x-.07*s, CY+j*.365, 2.35, .019, .047, .35)
        for v in [CY-2.74, CY+2.74]:
            for k in range(4):
                b.box('hall_fence', x+.09*s, v, .82+.184*k, .041, .78, .034)
        b.box('hall_indigo', x+s*.086, CY, .915, .039, 5.95, .032)
        for q in (-1, 1):
            b.box('hall_void', x+.04*s, CY+q*2.93, 0, .1, .085, 1.739)
            b.box('hall_indigo', x+.12*s, CY+q*2.93, 0, .05, .027, 1.739)
        # Dark back rails and bleacher nosings visible through the glass.
        for side in (-1, 1):
            for j in range(4):
                b.box('hall_deck', x-.45*s*j, CY+side*5., .03+.25*j, .57, 3.9, .245)
                b.box('hall_fence', x+s*(.3-.45*j), CY+side*5., .247+.25*j, .047, 3.9, .041)
        b.box('hall_deck', x+s*1.88, CY, 0., .08, 11., .87)
        b.box('hall_fence', x+s*1.88, CY, .87, .045, 11., .045)
    # Only the lower cameras can see up under the roof.
    bowl = b.objects('bowl', camera_only=True)
    b = VN.Bag()
    for s in (1, -1):
        x = CX-s*(CX+11.)
        b.box('hall_void', x, CY, 3., 8., 46., .18)
        for y in np.arange(-15., 21., 1.8):
            b.tube('hall_indigo', [(x+3*s, y, 2.89), (x+2*s, y+1.8, 2.49)], [.038]*2, 5)
            b.box('hall_fence', x+2*s, y, 2.53, .039, 1.8, .038)
            if abs(y-CY) < .75:
                b.box('hall_light', x+2*s, y, 2.23, .22, .674, .169)
    return bowl+b.objects('ceiling', camera_only=True, views_only=True)


def windows(seed):
    """Short transparent wings either side of the end camera housings.
    Thin polished edges, linear reflections and the occasional scratch."""
    b = VN.Bag()
    rng = np.random.default_rng([seed, 51])
    for x, y, z, s in [(7.78, 4.11, 2.35, 1), (10.05, 4.04, 2.18, -1)]:
        for d in (-1, 1):
            def point(u, h):
                return np.array([x+(.15-h*.203)*s, y+d*(.512+u), z-.74+h])
            b.add('hall_panel', [point(u, h) for u, h in [(0, 0), (.69, 0), (.69, .98), (0, .98)]], [[0, 1, 2, 3]])
            b.tube('hall_fence', [point(0, 0), point(0, .98)], [.0013]*2, 5)
            b.tube('trim', [point(.003, 0), point(.003, .98)], [.0014]*2, 5)
            for u in (.159, .194):
                b.add('hall_reflect', [point(u+j, h)+[s*.002, 0., 0.] for j, h in ((0, .758), (.011, .758), (.081, .94), (.067, .94))], [[0, 1, 2, 3]])
            for j in range(97):
                u, h = rng.uniform(.099, .49), rng.uniform(.566, .88)
                a = point(u, h)
                b.tube('hall_scratch', [a, a+[s*.003, d*rng.uniform(-.015, .015), rng.uniform(.004, .019)]], [.00065, .00035], 3)
    return b.objects('windows', views_only=True, camera_only=True)
