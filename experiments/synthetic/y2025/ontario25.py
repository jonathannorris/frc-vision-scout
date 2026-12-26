"""Ontario 2025 surfaces and distant stands. All maps use synthetic marks."""
from __future__ import annotations

import random

import cv2
import numpy as np

from y2025 import houston25, surfaces25
from y2025.field25 import CX, CY, L, W
import venue as VN

# Front edge, direction along seats as seen by spectators opposite, width,
# number of rows, rise and tread. The end banks turn the corners.
BANKS = [
    ((CX+12.48, -8.05, .73), (-1, 0), 24.96, 13, .311, .132),
    ((-5.7, -4.1, .23), (0, 1), 16.25, 9, .3, .32),
    ((L+5.7, 12.15, .23), (0, -1), 16.25, 9, .3, .32),
]

MATERIALS = {
    **{f'hall_bank{i}': dict(color=(.025, .023, .024), emission=1.46, rough=1.,
                             specular=.014, person=dict(image=f'bank{i}.png', gain=g))
       for i, g in enumerate((.41, .109, .109))},
    'hall_wall': dict(color=(.192, .187, .142), rough=.92, emission=2.4,
                     wall_pool=dict(center=[CX, -11.5, 5.], radii=[21., 1.7, 1.57], strength=24.)),
    'hall_door': dict(color=(.088, .09, .101), rough=.88, emission=.71),
    'hall_void': dict(color=(.003, .003, .004), rough=.96, specular=.06),
    'hall_edge': dict(color=(.58, .62, .68), emission=4.1, alpha=.314, rough=.14),
    'hall_reflection': dict(color=(.39, .445, .53), emission=9., alpha=.26, rough=.21),
    'hall_panel': dict(color=(.176, .163, .194), rough=.137, alpha=.164,
                      sheet=dict(gain=.45, power=3, wave=.063, haze=.384)),
    'hall_liner': dict(color=(.005, .009, 1.), emission=40., rough=.41),
    'hall_score': dict(color=(.581, .626, .745), emission=15., rough=.41),
    'hall_score_red': dict(color=(.7, .084, .077), emission=12.4),
    'hall_score_blue': dict(color=(.118, .225, .64), emission=15.),
    'hall_exit': dict(color=(.31, .347, .424), emission=11.),
}


def bank_image(i, seed):
    """Adapt the individual Houston spectators to much dimmer house light."""
    rng = random.Random(608*int(seed)+i)
    noise = np.random.default_rng([seed, 803, i])
    _, _, length, rows, _, _ = BANKS[i]
    count = round(length/.385)
    w, h = count*40, rows*34+17
    im = np.full((h, w, 3), (13, 12, 17), np.uint8)
    palette = houston25.INKS
    weights = [31, 20, 17, 12, 13, 6, 4, 4, 4, 2, 1, 1, 2, 3, 3, 4, 3, 2, 1, 2]
    for row in range(rows+1):
        end = -1
        shift = rng.uniform(-.47, .47)
        for j in range(-1, count+1):
            if j >= end:
                group = rng.choices(palette, weights)[0]
                end = j+rng.randrange(3, 11)
            c = group if rng.random() < .69 else rng.choices(palette, weights)[0]
            u = (j+.5+shift+rng.uniform(-.1, .1))/count
            if i == 0 and rng.random() < .77:
                for x, y, dx, dy, colour in [(.14, .86, .038, .137, (171, 126, 31)),
                                             (.089, .85, .03, .094, (46, 118, 65)),
                                             (.79, .77, .044, .107, (155, 31, 32)),
                                             (.80, .49, .04, .11, (185, 139, 61)),
                                             (.68, .82, .028, .08, (48, 73, 163))]:
                    if ((u-x)/dx)**2+((row/rows-y)/dy)**2 < 1:
                        c = colour
            y = round(18+row*34+rng.uniform(-9, 9))
            houston25.fan(im, rng, round(u*w), y, houston25.shade(c, rng.uniform(.52, 1.16)))
    a = im.astype('f')
    # Dark shirts and warm points of skin. Light falls unevenly across sections.
    y = a @ np.array([.33, .55, .12], 'f')
    a = .36*a + .64*y[:, :, None]
    f = cv2.resize(noise.normal(1, .22, (rows, count//4)).astype('f'), (w, h), interpolation=cv2.INTER_CUBIC)
    f *= noise.normal(1, .137, (h, w)).astype('f')
    f *= np.linspace(1.26, .81, h, dtype='f')[:, None]
    a = (a+4)*f[:, :, None]*np.array([.821, .939, 1.021], 'f')
    return cv2.GaussianBlur(np.clip(a[:, :, ::-1], 0, 255).astype('uint8'), (7, 7), 1.04)


def stands():
    b = VN.Bag()
    for i, (origin, along, length, rows, rise, run) in enumerate(BANKS):
        a = np.array(origin)
        u = np.r_[along, 0.]
        t = a+rows*np.array([-u[1]*run, u[0]*run, rise])
        b.extra.append(dict(kind='quad', name=f'seats{i}', role='venue', mat=f'hall_bank{i}',
                            corners=np.round([t, t+length*u, a+length*u, a], 4).tolist()))
        b.box('hall_void', *(a+u*length*.5)[:2], 0, length, .09, a[2], np.arctan2(u[1], u[0]))
    b.box('hall_wall', CX, -11.6, 0., 70., .15, 11.)
    for d in (-1, 1):
        b.box('hall_void', CX+d*(CX+12.), CY, 0., .2, 54, 11.)
        for x in (13.5, 14.52, 16.5):
            b.box('hall_door', CX+d*x, -11.49, 0., .082, .07, 8.)
        b.box('hall_door', CX+d*14.3, -11.2, 0., 1.69, .17, 2.6)
    for x in (CX-12.31, CX+12.31):
        for z in (1.4, 2., 2.6, 3.2, 3.8):
            b.tube('hall_door', [(x, -8.11, z), (x, -9.37, z+.7)], [.033]*2, 5)
        b.tube('hall_door', [(x, -8.05, .56), (x, -9.74, 5.)], [.062]*2, 6)
    b.box('hall_exit', CX-14.26, -11.07, .43, .516, .13, 1.31)
    return b.objects('stands')+overhead()


def field_materials(folder, static, seed):
    """Build repeatable venue maps and apply the Ontario material overrides."""
    folder = folder / 'surfaces'
    for i in range(len(BANKS)):
        cv2.imwrite(str(folder/f'bank{i}.png'), bank_image(i, seed))
    surfaces25.maps(folder, seed)
    surfaces25.prints(static)
    for ob in static:
        if ob['name'] == 'edge_mat':
            ob.update(loc=[CX, W+.435, -.012], size=[L+1.5, .276, .02])
    rubber = cv2.imread(str(folder/'algae.png')).astype('f')
    rubber *= np.array([.93, 1.01, 2.08], 'f')
    cv2.imwrite(str(folder/'algae.png'), np.clip(rubber, 0, 255).astype('uint8'))
    floor = cv2.imread(str(folder/'floor.png')).astype('f')
    # Keep seams and curved tyre marks while limiting contrast at the fibre scale.
    soft = cv2.GaussianBlur(floor, (7, 7), 1.16)
    floor = (soft-88.)*1.243 + .612*(floor-soft) + 98.6
    # Slightly brighter station aprons than the narrow central run.
    u = np.linspace(-1, 1, floor.shape[1], dtype='f')
    floor *= (.964+.179*u*u)[None, :, None]
    # Patchy compression of the pile, larger than the individual scuffs.
    rng = np.random.default_rng([seed, 641])
    h, w = floor.shape[:2]
    for rows, cols, sd in ((15, 41, 3.32), (54, 152, 1.96)):
        patches = rng.normal(0, sd, (rows, cols)).astype('f')
        floor += cv2.resize(patches, (w, h), interpolation=cv2.INTER_CUBIC)[:, :, None]
    cv2.imwrite(str(folder/'floor.png'), np.clip(floor, 0, 255).astype('uint8'))
    return {
        **surfaces25.FIELD_MATERIALS,
        'algae': dict(color=(.107, .377, .288), person=dict(image='algae.png', gain=.906),
                     emission=1.14, rough=.496, specular=.39),
        'mesh_plate': dict(surfaces25.FIELD_MATERIALS['mesh_plate'], metallic=.36, rough=.26),
        'blue_led': dict(color=(.027, .197, 1.), emission=83.),
        'red_led': dict(color=(1., .055, .038), emission=72.),
        'polycarb': dict(color=(.147, .154, .187), alpha=.066, rough=.094),
        'reef_purple': dict(color=(.325, .13, .271), rough=.38, coat=.194),
        'cage_red': dict(color=(.75, .049, .03), rough=.345, metallic=.103, coat=.253, emission=1.87),
        'cage_blue': dict(color=(.018, .047, .58), rough=.245, metallic=.183, coat=.33),
        'concrete': dict(color=(.309, .297, .31), rough=.246, metallic=.046, coat=.212, coat_rough=.213,
                        worn=dict(scale=3.63, rough=.162, tone=1.01)),
        'edge_mat': dict(color=(.312, .308, .332), rough=.77),
        'seam_tape': dict(color=(.07, .069, .069), rough=.86, specular=.2, worn=dict(rough=.21, tone=.46)),
        'tape_red': dict(color=(.586, .094, .091), rough=.58),
        'tape_blue': dict(color=(.057, .135, .439), rough=.56),
        'barge_face': dict(color=(.239, .561, .842), rough=.55, emission=11.1),
        'barge_wave': dict(color=(.065, .283, .74), rough=.51, emission=12.),
        'barge_blue': dict(color=(.003, .006, .56), rough=.46, emission=21.),
        'barge_red': dict(color=(.372, .089, .095), rough=.47, emission=13.),
        'barge_clear': dict(color=(.044, .058, .14), rough=.111, alpha=.238),
        'net_red': dict(color=(.16, .068, .081), rough=.536, emission=2.19),
        'net_blue': dict(color=(.029, .072, .29), rough=.56, emission=3.6),
        'led_violet': dict(color=(.125, .027, 1.), emission=471.),
        'led_blue25': dict(color=(.061, .109, 1.), emission=397.),
        'led_ice': dict(color=(.113, .12, 1.), emission=263.),
    }


def windows():
    """Protective windows at the end lenses. Adapt the Houston clear
    wings to the positions and elevations of the Ontario housings."""
    b = VN.Bag()
    for x, s in [(9.64, 1), (8.02, -1)]:
        for d in (-1, 1):
            def point(u, h):
                return np.array([x+s*(-.069+h*.098), CY+d*(.456+u), 1.19+h])
            b.add('hall_panel', [point(u, h) for u, h in [(0, 0), (.57, 0), (.57, 1.26), (0, 1.26)]], [[0, 1, 2, 3]])
            b.tube('hall_edge', [point(0, 0), point(0, 1.26)], [.0022]*2, 5)
            b.tube('hall_reflection', [point(.004, 0), point(.004, 1.26)], [.0016]*2, 5)
            for u in (.094, .174, .249):
                b.add('hall_reflection', [point(u+j, h)+[s*.003, 0, 0] for j, h in
                      ((0, .741), (.008, .741), (.084, .931), (.069, .931))], [[0, 1, 2, 3]])
    # Curved edge of each lens guard at the side rail.
    for x, y, a in [(7.99, -.215, 1), (9.51, W+.108, -1)]:
        b.tube('console', [(x, y, .124), (x, y, 1.74)], [.064]*2, 10)
        if a < 0:
            b.tube('hall_liner', [(x+.033, y-.055, .15), (x+.033, y-.055, 1.59)], [.0058]*2, 6)
        b.tube('hall_panel', [(x, y+a*.067, .124), (x, y+a*.067, 1.74)], [.029]*2, 8)
        b.tube('hall_reflection', [(x-a*.027, y+a*.045, .124), (x-a*.027, y+a*.045, 1.74)], [.009]*2, 6)
    return b.objects('port', camera_only=True, views_only=True)


def overhead():
    """The scoreboard behind red and the narrow LED channels under the net."""
    b = VN.Bag()
    x, y = L+1.66, 2.13
    b.box('console', x, y, 2.25, .102, 4.66, .907)
    b.box('hall_score', x-.054, y, 2.768, .012, 4.514, .343)
    for d, team in ((1, 'red'), (-1, 'blue')):
        b.box('hall_score_'+team, x-.054, y+d*1.09, 2.342, .015, 2.142, .365)
        for k in range(4):
            b.box('hall_score', x-.065, y+d*(.263+k*.216), 2.453, .009, .161, .113)
    for k in range(5):
        b.box('trim', x-.063, y+1.73-.85*k, 2.856, .008, .531, .044)
    display = b.objects('display', views_only=True, camera_only=True)
    b = VN.Bag()
    for d in (-1, 1):
        b.box('hall_liner', CX+.158*d, 6.189, 1.568, .032, 3.415, .021)
        for j in range(10):
            b.box('hall_score', CX+.178*d, 4.642+j*.331, 1.576, .009, .161, .011)
    # Thin polished edges at the top of each station sheet and a
    # nearly invisible lip on the driver shelf.
    for s in (-1, 1):
        x = CX-s*CX
        for i in range(3):
            y = CY+(i-1)*1.827
            b.box('rail_alu', x+s*.017, y, 1.938, .019, 1.805, .024)
            b.box('rail_alu', x+s*.022, y, .912, .012, 1.795, .016)
            for d in (-1, 1):
                b.box('rail_alu', x+s*.018, y+d*.903, .938, .019, .014, 1.02)
                b.box('trim', x+s*.031, y+d*.848, 1.889, .014, .041, .067)
                b.box('hall_score', x+s*.044, y+d*.848, 1.931, .007, .027, .008)
    return display+b.objects('ribbon')

