"""CRESCENDO on Einstein, Houston. The grandstand and roof live in houston.py."""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageDraw

import venue as VN
from people import look, person
from y2024 import houston as hall, field24 as F

L, W, CX, CY = F.L, F.W, F.CX, F.CY
HALF_PI = np.pi / 2
OMIT_MID_LINE = True
GAIN, DIM = .84, .38
LOOK = dict(exposure=-4.53, view_exposure=dict(view_blue=-4.05, view_red=-3.755), tag_gain=3.55)
# Shorter rectangular fixtures leave distinct catch lights on the truss.
LIGHTS = [dict(loc=[x, y, 8.75], size=2.55, size_y=1.35, power=p*boost, color=[.973, .988, 1.])
          for x, boost in ((1.2, .60), (CX, 1.53), (L-1.2, .64))
          for y, p in ((-1.7, 4120.), (4.6, 7100.), (9.7, 4680.))] + hall.floods(CX, W)
LIGHTS += [dict(loc=[x, -3.5, 4.75], size=1.53, size_y=.88, power=525., angles=[.45, 0, 0],
                color=[1., .93, .87], spread=1.26) for x in (4.4, 9.)]
# Reflections of the banks of fixtures on the near side of the field.
LIGHTS += [dict(loc=[x, -4., 3.2], angles=[1.31, 0, 0], size=2.41, size_y=.30, power=137.,
                color=[.9, .95, 1.]) for x in (-3., 2., 6., 10., 14., 20.)]
# Narrow overhead strips at the two stages. Keep the spill on the
# carpet small while letting the polished crosspieces pick them up.
LIGHTS += [dict(loc=[x, y, 5.65], size=2.6, size_y=.33, power=469., spread=1.76,
                color=[.964, .975, 1.]) for x in (5.32, L-5.32) for y in (2.7, 5.46)]
MATERIALS = {
    **hall.MATERIALS,
    'dark_floor': dict(color=(.012, .012, .014), rough=.74),
    'console': dict(color=(.006, .006, .009), rough=.65),
    'antenna': dict(color=(.003, .003, .004), rough=.52),
    'panel_trim': dict(color=(.028, .029, .036), metallic=.37, rough=.5),
    'lanyard': dict(color=(.23, .128, .068), rough=.87),
    'badge': dict(color=(.68, .66, .75), rough=.34, emission=1.05),
    'display_bg': dict(color=(.34, .38, .48), emission=17.),
    'display_blue': dict(color=(.044, .09, .27), emission=11.),
    'display_red': dict(color=(.51, .11, .066), emission=16.),
    'display_line': dict(color=(.84, .82, .8), emission=25.),
    'shirt_royal': dict(color=(.084, .218, .87), rough=.76),
    'shirt_gold': dict(color=(.94, .512, .017), rough=.72),
    'shirt_ink': dict(color=(.007, .007, .011), rough=.72),
    'shirt_trim': dict(color=(.85, .225, .015), rough=.8),
}


def pole(bag, x, y):
    bag.box('antenna', x, y, 0, .047, .048, 1.53)
    bag.box('console', x, y, 1.47, .195, .085, .06)
    bag.box('panel_trim', x, y, 1.798, .29, .008, .005)
    bag.box('antenna', x, y-.20, .45, .022, .022, 1.03)
    for d in [-1, 1]:
        bag.box('antenna', x+d*.15, y, 1.51, .04, .046, .30)
        bag.box('panel_trim', x+d*.062, y, 1.53, .011, .011, .22)
        bag.box('console', x+d*.113, y, 1.489, .12, .032, .023)
        t = np.linspace(0, 1, 18)
        q = np.c_[x+d*(.11*(1-t)+.114*np.sin(np.pi*t)), y-.034-.044*np.sin(t*np.pi), 1.495-.35*t]
        bag.tube('antenna', q, [.006]*len(t), 6)
    bag.box('panel_trim', x-.021, y-.03, 0, .018, .016, 1.49)


def tablet(bag, x, y, yaw, main=False):
    """Small monitor with sun hood. Dimensions are in local screen axes."""
    s = 1. if main else .81
    def block(mat, u, v, z, w, d, h):
        bag.box(mat, x+s*(u*np.cos(yaw)-v*np.sin(yaw)), y+s*(u*np.sin(yaw)+v*np.cos(yaw)),
                1.+s*z, w*s, d*s, h*s, yaw)
    if not main:
        bag.box('antenna', x, y, 0, .035, .035, .905)
        bag.box('console', x, y, 0, .37, .31, .035)
    block('console', 0, 0, -.17, .405, .053, .345)
    block('antenna', 0, -.053, .15, .411, .133, .018)
    for d in [-1, 1]:
        block('panel_trim', d*.196, -.065, .054, .013, .097, .111)
    block('display_bg', 0, -.031, -.117, .315, .007, .234)
    block('antenna', .004, -.038, -.092, .24, .007, .19)
    for d, c in [(-1, 'blue'), (1, 'red')]:
        block('display_'+c, d*.052, -.044, .023, .091, .006, .048)
        block('display_line', d*.052, -.049, -.056, .086, .006, .031)
    block('display_bg', .067, -.052, -.072, .054, .006, .011)
    for j in range(2):
        for i in range(3):
            block('display_line', -.071+j*.103+i*.019, -.056, .037, .012, .004, .015+.008*(i%2))
    block('display_blue', .012, -.056, -.022, .188, .004, .009)
    block('console', -.017, -.056, -.094, .012, .003, .128)
    for d in (-1, 1):
        block('panel_trim', d*.167, -.063, .123, .044, .081, .013)
    t = np.linspace(0, 1, 19)
    bag.tube('antenna', np.c_[x+.22*t+.09*np.sin(t*np.pi), y+.012*t, .998-.94*t], [.006]*len(t), 6)


def uniform(bag, rng, x, y, yaw, shirt, side, h, arms='down', motion=None):
    """Two-tone polo on a kit figure. Dye only the sleeve/side
    triangles differently. Keep the garment folds, skin and hair intact."""
    lk = look(rng, kind='staff', shirt=shirt, arms=arms, pants='pants_black')
    lk.update(h=h, top='tee', woman=h < 1.67, patch=None, stride=False, turn=.07,
              b=1.09 if shirt == 'shirt_gold' and motion else 1.08, hair='hair_brown')
    fig = person(bag, rng, x, y, yaw, lk=lk, motion=motion)
    if not fig.coat:
        return
    # Each mobile piece has local coordinates. Select its sleeve and side
    # triangles in the same rest pose, also across overlapping seam faces.
    for piece, coat in fig.coat.items():
        mats = list(coat['mats'])
        body = next(i for i, m in enumerate(mats) if '~body~' in m)
        mat = mats[body].replace('~'+shirt+'~', '~'+side+'~')
        t = fig.rest[piece]
        pts = coat['verts'][coat['faces']].mean(1) @ t[:3, :3].T + t[:3, 3] - fig.hip0
        use = (np.abs(pts[:, 1]) > h*.095) & (pts[:, 2] > -.02) & (coat['fmat'] == body)
        if not use.any():
            continue
        coat['mats'] = mats+[mat]
        coat['fmat'] = np.where(use, len(mats), coat['fmat'])
    # Static figures are baked by person() itself, so update that copy.
    if fig.rig is None:
        coat = fig.coat['pelvis']
        bag.extra[-1].update(mats=coat['mats'], fmat=coat['fmat'].tolist())


def ring(bag, x, y, z, angle, tip):
    """A spare on the apron, separate from the match's tracked game pieces."""
    t = np.linspace(0, 2*np.pi, 33)
    c, s = np.cos(angle), np.sin(angle)
    r = F.NOTE_R
    u, v = r*np.cos(t), r*np.sin(t)
    q = np.c_[x+c*u-s*v*np.cos(tip), y+s*u+c*v*np.cos(tip), z+v*np.sin(tip)]
    bag.tube('note', q, [F.NOTE_T]*len(t), 9, ref=(-s*np.sin(tip), c*np.sin(tip), -np.cos(tip)))


def ends(bag, rng, teams):
    """Drive teams, human players, note racks and staff at the amps."""
    shirts = {'4522': ('navy', 'maroon', 'black'), '321': ('white', 'navy', 'black'), '1690': ('blue', 'navy', 'blue'),
            '1323': ('blue', 'blue', 'blue'), '294': ('pink', 'black', 'pink'), '254': ('blue', 'navy', 'blue')}
    for al, s in [('blue', 1), ('red', -1)]:
        m = lambda x: CX+s*(x-CX)
        yaw = 0 if s == 1 else np.pi
        for i, (team, st) in enumerate(zip(teams[al], F.STATIONS)):
            y = sum(st['sheet'])/2
            for j, c in enumerate(shirts.get(team, ('white', 'navy', 'black'))):
                x = m(-.65-rng.uniform(.02, .16))
                v = y+.53*(j-1)+rng.normal(0, .04)
                # A pass hanging in front of the shirt, visible through
                # the station window. Keep the back row in shadow.
                for sign in (-1, 1):
                    bag.tube('lanyard', [(x+s*.068, v+sign*.089, 1.44),
                                        (x+s*.194, v+sign*.065, 1.287),
                                        (x+s*.212, v, 1.19)], [.007]*3, 5)
                bag.box('badge', x+s*.213, v, 1.108, .005, .068, .082)
                bag.box('shirt_navy', x+s*.217, v, 1.16, .004, .065, .02)
                if al == 'blue' and i == 1 and j == 2:
                    uniform(bag, rng, x, v+.09, yaw, 'shirt_ink', 'shirt_trim', 1.745, 'tablet')
                    continue
                lk = look(rng, shirt='shirt_'+c, arms='tablet' if j != 1 else 'folded', pants='pants_black')
                lk.update(h=rng.uniform(1.59, 1.8), top='tee', lean=.13)
                person(bag, rng, x, v, yaw+rng.normal(0, .1), lk=VN.far(lk), low=True)
            person(bag, rng, m(-1.26), y-.19, yaw, lk=look(rng, shirt='shirt_black', arms='folded'), low=True)
        bag.box('console', m(-2.12), CY, 0, .05, 9., 1.)
        bag.box('steel_rail', m(-2.12), CY, 1., .037, 9., .036)
        for v in np.arange(1., 10., 1.14):
            person(bag, rng, m(-3.4-rng.uniform(0, 2.6)), v, yaw, lk=VN.far(look(rng)), low=True)
        # Human player at the source, cradling three notes on edge.
        x, y = m(.83), -.28
        hand = np.array([m(1.14), .048, 1.34])
        grips = [hand+[-s*.118, .077, -.07], hand+[s*.118, -.077, -.07]]
        lk = look(rng, shirt='shirt_ink' if s > 0 else 'shirt_maroon', arms='operate', pants='pants_black')
        lk.update(h=1.74, top='tee', grips=grips, patch=None, stride=False)
        person(bag, rng, x, y, HALF_PI-s*.81, lk=lk, motion=None)
        for k in range(-1, 2):
            ring(bag, *(hand+[s*.034*k, .057*k, .044*k]), -s*.53, 1.04+.09*k)
        # Spare notes stacked on edge in a rack behind the human player.
        bag.box('console', m(1.48), -.53, .0, .405, .51, .28)
        for k in range(7):
            ring(bag, m(1.48), -.67+k*.055, .458, .0, HALF_PI)
        for d in (-1, 1):
            bag.box('panel_trim', m(1.48)+d*.172, -.53, .28, .022, .51, .097)
        bag.box('console', m(1.48), -.53, .64, .39, .51, .034)
        for k in range(4):
            ring(bag, m(1.48), -.53, .704+k*.052, .12, .08)
        for k in range(4):
            ring(bag, m(.59+.19*(k%2)), W+.39, .055+.048*k, .14*k, .09)
        for d in (-1, 1):
            bag.box('panel_trim', m(1.48)+d*.184, -.44, .02, .018, .045, .86)
    for u in (2.5, L-2.5):
        bag.box('hall_lip', u, W+.76, .015, 4.95, .062, .016)
    for x, y, c in [(.70, W+.97, 'black'), (15.65, W+.92, 'blue'), (5.18, W+.89, 'gold'), (11.68, W+.95, 'gold')]:
        if c == 'gold':
            uniform(bag, rng, x, y, -HALF_PI, 'shirt_ink', 'shirt_gold', 1.7, 'tablet')
        else:
            lk = look(rng, shirt='shirt_'+c, arms='down')
            lk.update(h=1.77, top='tee', turn=.12)
            if c == 'blue':
                lk.update(shirt='shirt_royal', arms='hips')
            if c == 'black':
                uniform(bag, rng, x, y, -HALF_PI, 'shirt_ink', 'shirt_trim', 1.79)
                for sign in (-1, 1):
                    bag.tube('lanyard', [(x+sign*.104, y-.07, 1.51),
                                         (x+sign*.052, y-.164, 1.36),
                                         (x, y-.182, 1.21)], [.008]*3, 5)
                bag.box('badge', x, y-.184, 1.117, .082, .01, .093)
            else:
                person(bag, rng, x, y, -HALF_PI, lk=lk, low=True)


def near_side(bag, rng):
    """Official positions and rail equipment along the main camera's sight line."""
    pole(bag, 8.127, -.27)
    tablet(bag, 8.18, -.435, .0, True)
    tablet(bag, 3.30, -.76, .62)
    tablet(bag, 13.47, -.45, -.62)
    uniform(bag, rng, 8.40, -1.19, HALF_PI+.04, 'shirt_ink', 'shirt_gold', 1.70,
            motion=dict(kind='coach', limits=(-.65, .43)))
    uniform(bag, rng, 4.20, -1.12, HALF_PI-.13, 'shirt_gold', 'shirt_ink', 1.72,
            motion=dict(kind='coach', limits=(-.26, .54)))
    uniform(bag, rng, 13.5, -.99, HALF_PI+.56, 'shirt_gold', 'shirt_ink', 1.64, 'behind')
    for x, y, yaw, shirt, h in [(1.94, -2.17, .62, 'shirt_pink', 1.65), (3.5, -1.48, HALF_PI, 'shirt_black', 1.59)]:
        lk = look(rng, shirt=shirt, arms='folded', pants='pants_black')
        lk.update(top='tee', h=h, patch=None, woman=False, hair='hair_black')
        person(bag, rng, x, y, yaw, lk=lk, motion=None)
    for x in [3.04, 13.32]:
        # The rail-mounted end cameras sit below sight level.
        bag.box('antenna', x, -.46, 0, .031, .036, .71)
        bag.box('panel_trim', x, -.46, .70, .112, .09, .036)
        bag.box('console', x, -.47, .73, .104, .053, .077)
    for x, y, yaw, c in [(-1.03, .09, .18, 'blue'), (-1.85, .15, .53, 'black'),
                         (L+1.14, -.04, np.pi, 'blue')]:
        person(bag, rng, x, y, yaw, lk=look(rng, shirt='shirt_'+c, arms='down'), low=True)
    # Rubber raceways leading out towards the driver stations.
    for s in (-1, 1):
        bag.box('console', CX+s*(CX+.36), .52, .004, 2.65, .106, .027, .15*s)
        bag.box('steel_rail', CX+s*(CX+.36), .52, .031, 2.65, .013, .006, .15*s)
    # A pair of cable drops from the scoring tablets.
    for x in (2.64, 13.78):
        bag.tube('antenna', [(x, -.11, .48), (x+.023, -.08, .62), (x+.08, -.08, .66)], [.009]*3, 5)
    # Small black two-panel fixture card at the near rail.
    bag.box('console', 3.54, -.21, .15, .92, .025, .40)
    for i in range(2):
        x = 3.32+.44*i
        for j in range(6):
            for k in range(4):
                bag.box('paper' if rng.random() < .27 else 'device_grey', x+(k-1.5)*.093, -.231, .22+.047*j, .076, .008, .024)
        bag.box('paper', x, -.23, .51, .34, .005, .014)


def scene(teams, seed=1, clock=None):
    """Build from independent random streams for the stands and the two aprons."""
    bag = VN.Bag()
    bag.box('dark_floor', CX, CY, -.019, 90, 50, .012)
    # Dark extension of the carpet beyond the short ends.
    for s in (-1, 1):
        bag.box('hall_deck', CX+s*(CX+1.38), CY, .0, 2.64, W+.75, .002)
        bag.box('panel_trim', CX+s*(CX+2.68), CY, .002, .035, W+.75, .008)
    bag.box('hall_deck', CX, W+.53, 0., L, .73, .012)
    ends(bag, np.random.default_rng([seed, 2]), teams)
    near_side(bag, np.random.default_rng([seed, 3]))
    old = VN.Bag.clock
    try:
        VN.Bag.clock = clock
        return hall.stands(CX, W, seed)+hall.structure(CX, W, seed)+bag.objects('apron')
    finally:
        VN.Bag.clock = old


FIELD_MATERIALS = {
    'print_sign': dict(color=(.044, .069, .057), rough=.46, emission=6.9, person=dict(image='sign.png', gain=1.11)),
    'floor24': dict(color=(.049, .05, .052), rough=.95, pile=.25, depth=.002,
                   occlusion=[.09, .4], weave_map=dict(image='floor.png', span=list(F.CARPET), centre=[CX, CY])),
    'panel_blue': dict(color=(.035, .094, .777), rough=.973, emission=3.2),
    'panel_red': dict(color=(.505, .049, .045), rough=.87, emission=2.87),
    'truss_alu': dict(color=(.935, .94, .96), rough=.265, metallic=.737, coat=.38, worn=dict(rough=.38, tone=3., scale=11)),
    'rail_alu': dict(color=(.645, .645, .67), rough=.212, metallic=.795, worn=dict(rough=.21, tone=1.7, scale=11)),
    'sheet_alu': dict(color=(.53, .53, .56), rough=.32, metallic=.82, worn=dict(rough=.24, tone=.15)),
    'hood_white': dict(color=(.87, .89, .95), rough=.28, emission=6.),
    'lamp_red': dict(color=(.76, .021, .012), rough=.29, emission=10.),
    'lamp_blue': dict(color=(.05, .12, .82), rough=.29, emission=13.),
    'blue_led': dict(color=(.139, .19, 1.), rough=.5, emission=104.),
    'chain': dict(color=(.82, .82, .83), rough=.26, metallic=.79),
    'board_black': dict(color=(.005, .005, .0065), rough=.53),
    # The CAD importer separates clear geometry using a constant alpha.
    'polycarb': dict(color=(.31, .34, .428), alpha=.098, rough=.10),
    'station_clear': dict(color=(.066, .074, .097), alpha=.178, rough=.078, sheet=dict(gain=.26, wave=.145, haze=.48)),
    'gate_steel': dict(color=(.64, .62, .6), metallic=.46, rough=.244, emission=8.55, worn=dict(rough=.36, tone=.62)),
    'mesh_plate': dict(color=(.5, .51, .51), metallic=.38, rough=.33, person=dict(image='mesh.png', gain=1.32, cut=True)),
    'base_plate': dict(color=(.26, .26, .27), rough=.44, metallic=.76),
    'fence_wire': dict(color=(.004, .004, .006), rough=.67, net=dict(cell=.069, cord=.006)),
    'foot_yellow': dict(color=(.213, .15, .035), rough=.62),
    'tape_blue': dict(color=(.088, .196, .76), rough=.52),
    'tape_red': dict(color=(.345, .102, .106), rough=.62),
    'note': dict(color=(.89, .128, .055), rough=.51, emission=.5),
}


def carpet(path, seed):
    """Retain the field's scuffs. Reduce broad variations in the nap,
    add fine flecks, joined rolls and tracks, in actual field coordinates."""
    rng = np.random.default_rng([seed, 31])
    floor = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE).astype('f')
    h, w = floor.shape
    sx, sy = w/F.CARPET[0], h/F.CARPET[1]
    floor = (floor-107)*.79+66
    floor += rng.standard_normal((h, w), dtype=np.float32)*9
    floor += cv2.resize(rng.standard_normal((h//2, w//4), dtype=np.float32), (w, h))*5.5
    for x in (2.9, 6.54, 10.18, 13.82):
        u = round((x-CX)*sx+w/2)
        floor[:, u-3:u+3] *= .84
        floor[:, u+3:u+6] += 5.5
    for y in (2.46, 6.11):
        v = round((CY-y)*sy+h/2)
        floor[v-2:v+2] *= .85
        floor[v+2:v+4] += 4
    x = np.arange(w)/sx-w/(2*sx)
    # A joining strip near the middle of the long rolls catches the lamps.
    v = round((CY-3.79)*sy+h/2)
    floor[v-2:v] *= .84
    floor[v:v+4] += 5.
    floor += 6.45*np.exp(-(x/3.3)**2).astype('f')
    floor += rng.normal(0, 1.35, (h, 1)).astype('f')
    floor -= 4.65*np.exp(-((abs(x)-3.0)/1.95)**2).astype('f')
    # The allowance at each end extends behind the driver station.
    edge = np.maximum(abs(np.arange(w)-w/2)/sx-6, 0)
    floor *= np.interp(edge, [0., 1.7, 2.3, 2.51], [1., .90, .8, .55]).astype('f')
    pic = floor[:, :, None]*np.array([.998, 1., 1.], dtype='f')
    cv2.imwrite(str(path), np.clip(pic, 0, 255).astype('uint8'))


def perforations(path):
    """Expanded metal in front of the tinted sheet. A bright edge and
    shadow on each strand keep the diamond pattern as the view recedes."""
    h, w = 768, 1540
    v, u = np.ogrid[:h, :w]
    a, b = u*54./w, v*22./h
    d = np.minimum((a+b) % 1, (a-b) % 1)
    ink = np.interp(d, [0, .05, .145, .20, .245], [71, 255, 241, 84, 39])
    alpha = np.interp(d, [.16, .24, .26, .49], [237, 213, 39, 25])
    pic = np.dstack([ink*1.03, ink, ink, alpha])
    pic = cv2.GaussianBlur(pic, (7, 7), 1.54)
    cv2.imwrite(str(path), np.clip(pic, 0, 255).astype('uint8'))


def wing_label(path):
    """Plain event lettering on the speaker wings, without the badge."""
    panel = Image.new("RGBA", (512, 384), (235, 235, 238, 0))
    ink = (236, 236, 240, 255)
    draw = ImageDraw.Draw(panel)
    for i, word in enumerate(("2024", "HOUSTON", "FINALS")):
        draw.text((256, 108+85*i), word, font=F._font(72), fill=ink, anchor="mm")
    panel.save(path)


def field_materials(folder, static, seed):
    """Write the material maps at the same time as the field maps.
    Both faces already have UVs. Change only the materials on those quads."""
    surfaces = folder/'surfaces'
    hall.write_surfaces(surfaces, seed)
    carpet(surfaces/'floor.png', seed)
    perforations(surfaces/'mesh.png')
    wing_label(surfaces/'wing.png')
    # The stage print fills more of the sign height here.
    sign = cv2.imread(str(surfaces/'sign.png'))
    sign[39:371, 85:939] = cv2.resize(sign[87:345, 85:939], (854, 332))
    sign[:29] = sign[483:] = (20, 25, 22)
    sign[16:489, 16:1008] = cv2.copyMakeBorder(sign[26:479, 26:998], 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=(118, 212, 113))
    sign[:12] = sign[502:] = sign[:, :12] = sign[:, -12:] = (20, 25, 22)
    cv2.imwrite(str(surfaces/'sign.png'), sign)
    for ob in static:
        if ob['name'].endswith('_gate_back'):
            ob['mat'] = 'gate_steel'
        if ob.get('image') == 'plate.png':
            del ob['image']
            ob['mat'] = 'mesh_plate' if ob['name'].endswith('_1') else 'station_clear'
    return FIELD_MATERIALS
