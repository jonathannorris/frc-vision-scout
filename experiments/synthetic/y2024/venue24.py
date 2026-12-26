"""The hall around the 2024 Ontario provincial final, as its broadcast shows it: a dark hall, black-skirted tables and packed
stands behind the far rail, volunteers and two camera crews at the near rail, the audience's heads against a bright floor in
front. Places were read by Claude from the broadcast through the fitted cameras; nobody is a likeness."""
from __future__ import annotations

import numpy as np

import venue as VN
import y2024.field24 as F24
from people import look, person
from y2024.action24 import actor
from y2025.venue25 import crowd

L, W, CX, CY = F24.L, F24.W, F24.CX, F24.CY
N = -np.pi / 2                                              # facing the field from the camera's side: backs to us

# Compact banks over the two stages and broad overhead fill. The long low
# bank across the field is aimed at the varnished aisle, behind the officials.
LIGHTS = [dict(loc=[x, y, 9.5], size=2.5, power=p * (.75 if x == CX else 1.), color=[.94, .975, 1.])
          for x in (2.5, CX, L - 2.5) for y, p in ((-1., 3650.), (3.65, 6500.), (7., 1750.))]
LIGHTS += [dict(loc=[x, 3.86, 6.3], size=1.15, size_y=.52, spread=1.58, power=p, color=[.955, .98, 1.])
           for x, p in ((3.52, 1840.), (L - 3.52, 1490.))]
LIGHTS += [
    dict(loc=[8.7, -2.3, 3.75], angles=[1.28, 0, 0], size=17.1, size_y=2.62, power=504., spread=.86, color=[1., .97, .92]),
    dict(loc=[8.7, -2.3, 5.9], angles=[1.28, 0, 0], size=24., size_y=.85, power=403., spread=.86, color=[1., .97, .92]),
    dict(loc=[CX, 12.6, 4.85], angles=[-.92, 0, 0], size=14., size_y=1., power=1250., spread=1.56, color=[1., .97, .95]),
    dict(loc=[L + 2.85, 4.55, 3.55], angles=[0, -np.pi / 2, 0], size=1.8, size_y=3.9, power=185., spread=1.5, color=[1., .97, 1.]),
]
# Grazing kickers break up the flat faces of the aluminium box section.
for sign in (-1, 1):
    LIGHTS += [
        dict(loc=[CX, 2.51, 3.71], angles=[0, -sign * 1.04, 0], size=.24, size_y=1.65, power=30., spread=1.23, color=[.89, .94, 1.]),
        dict(loc=[CX + sign * 3.82, 10., 3.44], angles=[-1.26, 0, 0], size=3.55, size_y=.20, power=440., spread=1.01, color=[.99, .965, .96]),
        dict(loc=[CX + sign * 3.32, 7.56, 3.02], angles=[-1.18, 0, 0], size=.18, size_y=.11, power=42., spread=1.34, color=[1., .985, .96]),
    ]
LOOK = dict(detail=dict(field=dict(panels=dict(other=dict(base=.084, gain=.90, metal=.55, rough=.083, tint=[.69, .76, .9])))),
            view_exposure=dict(view_blue=-4.02, view_red=-4.29),
            view_shutter=dict(view_red=.59, view_blue=.59))
DIM = .205
GAIN = .83

MATERIALS = {
    "dark_floor": dict(color=(.012, .011, .012), rough=.84, specular=.08),
    "skirt": dict(color=(.006, .005, .008), rough=.93, specular=.12),
    "tabletop": dict(color=(.032, .029, .032), rough=.58),
    "bottle": dict(color=(.22, .28, .32), metallic=.26, rough=.18),
    "tape_label": dict(color=(.27, .25, .22), rough=.58),
    "screen_dim": dict(color=(.061, .041, .086), rough=.25, emission=1.22),
    "screen_amber": dict(color=(.87, .20, .08), rough=.3, emission=3.74),
    "bezel": dict(color=(.47, .46, .48), rough=.3, metallic=.43, emission=.67),
    "wristband": dict(color=(.31, .122, .115), rough=.7),
    "fabric_blue": dict(color=(.04, .064, .18), rough=.82),
    "stand_screen": dict(color=(.96, .92, 1.), rough=.6, emission=19.),
    "device_led": dict(color=(.08, .52, 1.), rough=.4, emission=32.),
    "fan_light": dict(color=(.68, .61, 1.), rough=.5, emission=57.),
    "hall_dark": dict(color=(0.010, 0.010, 0.012), rough=0.95),
    "hall_wood": dict(color=(0.30, 0.22, 0.12), rough=0.9, emission=.97),
    "hall_lamp": dict(color=(1., .86, .75), rough=.5, emission=520.),
    "hall_beams": dict(color=(0.20, 0.17, 0.11), rough=0.9, emission=.82),
    "wood_board": dict(color=(0.62, 0.45, 0.22), rough=0.6),
    "ramp_yellow": dict(color=(0.62, 0.44, 0.03), rough=0.55),
    "banner_black": dict(color=(0.014, 0.014, 0.016), rough=0.8),
    "cap_orange": dict(color=(0.95, 0.16, 0.03), rough=0.7, emission=1.0),
}


def cap(bag, x, y, h, mat="cap_orange"):
    bag.ball(mat, (x, y, h - .045), .112, 12, 8)


def equipment(bag, rng, x0, x1):
    """AV equipment, heads of cables, tape labels, loose leads and bottles."""
    for j, x in enumerate(np.arange(x0 + .23, x1 - .17, .47)):
        y = rng.uniform(-4.81, -4.63)
        a = rng.normal(0, .14)
        h = .78
        if j % 4 == 0:
            bag.box("device_dark", x, y, h, .38, .23, .19, a)
            for z in (.81, .915):
                bag.box("steel_rail", x, y + .116, z, .37, .008, .013, a)
            bag.box("tape_label", x + .09, y + .12, .86, .075, .012, .037, a)
        elif j % 4 == 2:
            bag.box("device_dark", x, y, h, .34, .2, .018, a)
            bag.box("device_dark", x, y + .1, h, .34, .016, .21, a)
            bag.box("tape_label", x, y + .11, .89, .063, .008, .025, a)
        else:
            bag.tube("bottle", [(x, y, h), (x, y, h + .16), (x, y, h + .19), (x, y, h + .21)], [.037, .037, .014, .014], 7)
            bag.box("cap_orange" if j == 1 else "device_dark", x, y, h + .21, .03, .03, .014)
            for k in range(2):
                bag.box("paper", x + .16, y, h + .005 * k, .15, .11, .004, rng.uniform(-.4, .4))
        for k in range(2):
            t = np.linspace(0, 1, 12)
            lead = np.c_[x + t * .36, -4.49 + .04 * np.sin(3 * t), .8 - rng.uniform(.06, .44) * np.sin(t * np.pi)]
            bag.tube("device_dark", lead, [.008] * len(t), 5)
    for x in np.arange(x0 + .15, x1, .3):
        bag.box("skirt", x, -4.52, .012, .28, .042, .73, rng.uniform(-.16, .16))


def live():
    return bool(VN.Bag.clock and "tracks" in VN.Bag.clock)


def far_side(rng):
    bag, folk = VN.Bag(), VN.Bag()
    up = np.pi / 2
    props = np.random.default_rng(372)
    for x0, x1 in ((4.6, 7.7), (7.9, 11.0), (13.2, 16.6), (-1.4, 2.2)):         # black-skirted tables behind the far rail
        VN.table(bag, rng, x0, x1, -4.9, depth=.76, h=.76)
        equipment(bag, props, x0, x1)
        for x in np.arange(x0 + .4, x1 - .2, .85):
            if rng.random() < .8:
                VN.seated(folk, rng, x, -5.7, up + rng.normal(0, .1), look(rng, shirt=str(rng.choice(["shirt_black", "shirt_red", "shirt_navy", "shirt_green"])), kind="staff"))
    bag.box("device_dark", 7.58, -4.57, .78, .51, .035, .31)
    bag.box("stand_screen", 7.58, -4.55, .81, .46, .008, .25)
    for j in range(32):
        bag.box("device_led", props.uniform(4.8, 10.9), -4.51, props.uniform(.83, .96), .014, .005, .009)
    for x, w in ((8.55, 1.15), (6.75, 1.5)):                                    # dark banners with light lettering hung on the tables
        bag.box("banner_black", x, -4.49, .08, w, .012, .62)
        for k in range(13):
            bag.box("tape_label", x - w * .36 + k * w * .059, -4.48, .4, w * props.uniform(.016, .05), .006, props.uniform(.06, .14))
        for k in range(3):
            bag.box("tape_label", x - w * .12 + k * w * .13, -4.48, .24, w * .10, .006, .06)
    for x in np.arange(11.2, 12.9, .5):                                        # a team in red sitting on the floor
        person(folk, rng, x + rng.normal(0, .08), -4.7 + rng.normal(0, .3), up + rng.normal(0, .25), "sit", look(rng, shirt="shirt_red"), seat=.10)
    for x, y, s, kind in ((14.06, -3.45, "shirt_green", "staff"), (8.77, -3.54, "shirt_yellow", "staff"), (10.33, -3.31, "shirt_red", "staff"), (6.27, -3.83, "shirt_green", "staff"),
                          (3.1, -3.9, "shirt_green", "staff"), (1.2, -4.1, "shirt_green", None), (12.6, -4.0, "shirt_black", None)):
        yaw = up + rng.normal(0, .69)
        lk = look(rng, shirt=s, kind=kind)
        if s == "shirt_red":
            yaw = .52
            lk.update(lean=.13, pants="pants_khaki", arms="down", stride=True)
        elif s == "shirt_yellow":
            lk.update(lean=.19, turn=.37, arms="tablet", top="tee")
        elif kind:
            lk.update(lean=-.055, arms="folded")
        badge = bag
        if live() and s == "shirt_red":
            # The aisle in front of the scorer's table, clear of its cart.
            crew = actor(folk,rng,x,y,up,lk,"marshal","4678",limits=(-.84,1.13))
            badge = VN.Bag()
        elif live() and s=="shirt_yellow":
            crew = actor(folk,rng,x,y,up,lk,"desk","4039")
            badge = VN.Bag()
        else:
            crew = person(folk, rng, x, y, yaw, "stand", lk)
        if kind:
            h = crew.lk["h"]
            path = [crew.F((.085, -.08, h * .82)), crew.F((.169, 0, h * .64)), crew.F((.085, .08, h * .82))]
            badge.tube("device_dark", path, [.012] * 3)
            badge.box("tape_label", *path[1][:2], h * .64 - .13, .094, .019, .134, crew.F.yaw - up)
            if badge is not bag:
                crew.wear("torso",badge)
    # The rolling console in front of the scoring table. Uneven stacks,
    # hanging credentials and cables interrupt the straight edge of the table.
    for x in (7.97, 8.62):
        for y in (-2.97, -2.65):
            bag.ball("tripod", (x, y, .07), .07)
            bag.box("device_dark", x, y, .07, .043, .042, .8)
    bag.box("device_dark", 8.30, -2.81, .78, .84, .48, .074)
    bag.box("skirt", 8.30, -2.81, .17, .72, .36, .57)
    bag.box("device_grey", 8.34, -2.82, .85, .38, .19, .13, .23)
    for k in range(4):
        bag.box("paper", 8.04, -2.73, .856 + .009 * k, .22, .13, .008, .12 * k)
    for k in range(6):
        bag.box("tape_label" if k % 3 else "wristband", 8.2 + k * .066, -2.574, .38 + .05 * np.sin(k), .056, .012, .19)
        t = np.linspace(0, 1, 20)
        line = np.c_[8.04 + .43 * t + .025 * k, -2.51 + .04 * np.sin(t * 5.), .85 - (.33 + .035 * k) * np.sin(np.pi * t)]
        bag.tube("device_dark", line, [.012] * len(line), 5)
    for k in range(4):
        t = np.linspace(0, 1, 34)
        run = np.c_[8.24 + .075 * k + .045 * np.sin(11 * t), -.18 - 2.56 * t, np.full_like(t, .017)]
        bag.tube("ramp_yellow" if k == 1 else "device_dark", run, [.014] * len(t), 5)
    for x in (9.7, 6.4):                                                       # tall thin pipes that hold the lights
        bag.tube("steel_rail", [(x, -7.2, 0), (x, -7.2, 5.5)], [.03, .03], 8)
    crowd(folk, rng, (-5.3, -6.25), (1, 0), (0, -1), 4, 54, .025, .225, run=.68, step=.51, fill=.99, face=up, shirts=("shirt_red", "shirt_blue", "shirt_navy"), aisle=40.)
    crowd(folk, rng, (-9.8, -6.8), (1, 0), (0, -1), 2, 10, .0, .0, face=up, shirts=("shirt_black", "shirt_grey", "shirt_green"), standing=1.)
    crowd(folk, rng, (21.4, -6.8), (1, 0), (0, -1), 2, 10, .0, .0, face=up, shirts=("shirt_black", "shirt_yellow"), standing=1.)
    bag.box("hall_dark", CX, -19.0, 0., 70, .2, 10.)
    bag.box("dark_floor", CX, -9.0, .0, 46, 17.6, .004)
    for j in range(14):
        bag.ball("fan_light", (props.uniform(-4., 20.), -6.25, props.uniform(.99, 1.66)), props.uniform(.012, .039), 6, 4)
    for j in range(8):
        x = props.uniform(2., 15.)
        bag.box("device_dark", x, -.83, .01, .48, .46, .36, props.uniform(-.3, .3))
        bag.box("tape_label", x, -.58, .14, .085, .005, .038)
    # Keep whole seated meshes in the still instance collection. The
    # distant movements are applied upstream of the wide lens response.
    return bag.objects("far") + folk.objects("farfolk")


COLOUR = {"2056": "shirt_blue", "9785": "shirt_grey", "4678": "shirt_black", "4476": "shirt_yellow", "8729": "shirt_white", "4039": "shirt_green", "1310": "shirt_red"}


def ends(rng, teams):
    """Drive teams behind the glass, the feeders at the sources, and a dark hall behind them: lamps and a timber wall at the
    blue end, a big screen high at the red end."""
    bag, folk = VN.Bag(), VN.Bag()
    for al in ("blue", "red"):
        m = (lambda x: x) if al == "blue" else (lambda x: L - x)
        yaw = 0. if al == "blue" else np.pi
        for t, st in zip(teams[al], F24.STATIONS):
            c = sum(st["sheet"]) / 2
            for j, d in enumerate((-.55, -.05, .5)):
                lk = look(rng, shirt=COLOUR[t] if j or t != "4039" else "shirt_red", kind="student", arms="tablet" if j < 2 else "folded")
                lk.update(lean=(.04, .18, -.035)[j], turn=(.26, -.12, -.36)[j])
                if t == "4039" and j == 2:
                    lk.update(shirt="shirt_red", hat="shirt_red", style="cap")
                if t == "8729":
                    lk.update(top="tee", h=min(1.69, lk["h"]))
                at = m(-.62 - rng.uniform(0, .2)), c + d + rng.normal(0, .06), yaw + rng.normal(0, .12)
                if live():
                    if j == 2:
                        lk["arms"] = "down"
                    actor(folk, rng, *at, lk, "coach" if j==2 else "drive", t)
                else:
                    person(folk, rng, *at, "stand", lk)
        # human player and feeder at the source of the other alliance, behind the clear front
        for k in range(2):
            person(folk, rng, m(.55 + k * .75), -.55 + .42 * -k + rng.normal(0, .05), np.pi / 2 - (.5 if al == "blue" else -.5), "stand",
                   look(rng, shirt=str(rng.choice(["shirt_red", "shirt_blue", "shirt_green"])), arms="down"))
        bag.tube("steel_rail", [(m(-1.35), 1.2, 1.0), (m(-1.35), 7.9, 1.0)], [.02, .02], 6)
        bag.box("hall_dark", m(-15.), CY, 0., .2, 46, 9.5)
        for y in np.arange(-3.0, 12.0, 1.1):                                    # a thin row of people standing far behind
            if rng.random() < .55:
                person(folk, rng, m(-6.5 - rng.uniform(0, 2.5)), y, yaw + rng.normal(0, .3), "stand", VN.far(look(rng)), low=True)
    for x, y, z in ((-9., -3.22, 4.53), (-9., -7.23, 3.95), (-9., 1.24, 4.87), (-9., 5.18, 4.67), (-10., 3.98, 4.59)):
        bag.tube("hall_lamp", [(x, y, z), (x, y, z + .11)], [.265, .228], 12)
        bag.tube("hall_beams", [(x, y, z + .11), (x, y, z + .19)], [.246, .09], 12)
        bag.tube("steel_rail", [(x, y, z + .18), (x, y, 6.74)], [.017, .017], 6)
    for x in (-8.7, -6.1, -11.3):
        for k in range(4):
            y = -3. + 3. * k
            bag.tube("hall_beams", [(x, y, 6.55), (x - 2.2, y + 2.7, 6.31)], [.046, .046], 5)
    bag.box("hall_wood", -10.5, -14., 0., .3, 8., 4.66)
    for k in range(5):
        bag.box("hall_beams", -10.33, -11.3 - k, 0., .12, .112, 4.65)
    # A second row behind the drivers and an open equipment rack below
    # the screen, seen between the station mullions.
    extra = np.random.default_rng(319)
    for y in np.arange(6.33, 8.33, .39):
        person(folk, extra, -2.7 + extra.normal(0, .14), y, extra.normal(0, .4), "stand",
               VN.far(look(extra)), low=True, z=extra.uniform(.06, .28))
    for z in (.17, .68, 1.21):
        bag.box("device_grey", L + 1.72, 7.38, z, .59, 1.16, .026)
    for y in (6.83, 7.93):
        bag.box("steel_rail", L + 1.45, y, 0., .032, .034, 1.23)
    bag.box("stand_screen", L + 1.54, 7.44, 1.243, .19, .28, .012)
    bag.box("wood_board", -.12, 4.95, .90, .03, .13, .42)
    for k in range(4):                                                         # roof beams of the hall, far above the blue end
        bag.box("hall_beams", -6. - 2.4 * k, CY, 6.6 + .1 * k, .22, 40, .3)
        bag.box("hall_beams", -13., -4. + 4.5 * k, 6.5, 16., .16, .2)
    x = L + 5.2
    face = dict(kind="quad", name="projection", mat="projection", role="venue",
                corners=[[x, y, z] for y, z in ((6.62, 4.97), (2.38, 4.97), (2.38, 2.97), (6.62, 2.97))])
    return [face] + bag.objects("ends") + folk.objects("endfolk")


def near_side(rng):
    bag, folk = VN.Bag(), VN.Bag()

    def stand(x, y, yaw, kind=None, shirt=None, **k):
        return person(folk, rng, x, y, yaw, "stand", look(rng, shirt=shirt, kind=kind, **k))
    if live():
        for x, y, team, shirt in ((14.85, 9.19, "2056", "shirt_blue"), (1.57, 9.14, "4476", "shirt_yellow")):
            lk = look(rng, kind="staff", shirt=shirt, arms="down", pants="pants_black")
            lk.update(h=1.75, top="tee", hair="hair_black", dark=True)
            actor(folk, rng, x, y, N, lk, "feed", team)
        pack = VN.Bag()
        lk = look(rng, kind="staff", shirt="shirt_yellow", arms="down", pants="pants_black")
        lk.update(h=1.74, top="tee", hair="hair_black", dark=True)
        official = actor(folk, rng, 12.12, 9.04, N, lk, "marshal", "2056", limits=(-1.46,.82))
    else:
        pack = bag
        stand(15.83, 9.12, N + .83, "staff", "shirt_black", arms="down", pants="pants_black")
        stand(.98, 8.95, N - .25, "student", "shirt_yellow", arms="behind", pants="pants_black")
        official = stand(12.24, 8.98, N, "staff", "shirt_yellow", arms="behind", pants="pants_black")
    # Soft radio pack, harness and headset on the rail official.
    frame = official.F
    h = official.lk["h"]
    pack.tube("tripod", [frame((-.16, 0, h * t)) for t in (.51, .55, .74, .80)], [.087, .154, .159, .083], 12)
    for side in (-1, 1):
        path = [frame((x, side * d, h * t)) for x, d, t in ((-.23, .11, .6), (-.14, .128, .735), (-.03, .119, .84), (.068, .121, .821), (.123, .136, .75))]
        pack.tube("device_dark", path, [.022] * len(path))
        if not live():
            pack.ball("tripod", frame((0, side * .083, h * .926)), .057)
    pack.box("tape_label", frame.o[0], frame.o[1]+.32, h * .586, .07, .006, .017)
    if live():
        official.wear("torso",pack)
        lk = look(rng, kind="staff", shirt="shirt_yellow", arms="down", pants="pants_black")
        lk.update(h=1.79, top="tee", hair="hair_black", dark=True)
        actor(folk, rng, 3.91, 9.08, N, lk, "marshal", "4476", limits=(-.69,.63))
    else:
        stand(3.94, 9.10, N + .30, "staff", "shirt_yellow", arms="tablet", pants="pants_black")
    for x, y, s in ((13.99, 9.22, "shirt_green"), (2.69, 9.10, "shirt_black")):
        # Volunteers perched on low padded cases beside their tablets.
        yaw = N + rng.normal(0, .15) + (.42 if x > CX else -.55)
        lk = look(rng, shirt=s, kind="staff", arms="tablet")
        lk.update(sit="forward", top="hoodie", b=1.17)
        if live():
            actor(folk,rng,x,y,yaw,lk,"desk","2056" if x>CX else "4476",pose="sit",seat=.23)
        else:
            person(folk, rng, x, y, yaw, "sit", lk, seat=.23)
        bag.box("device_dark", x, y, .007, .30, .37, .189, yaw)
        bag.box("rubber_mat", x, y, .196, .31, .38, .036, yaw)
        for side in (-1, 1):
            pt = VN.Frame(x, y, yaw)((-.152, side * .097, .109))
            bag.box("bezel", *pt, .009, .027, .041, yaw)
    for x, y, yaw in ((8.32, 9.04, N - .28), (5.21, 9.30, N - .77)):
        if live():
            yaw = N + (.46 if x > 7 else -.42)
            mount = VN.Frame(x,y-.45,yaw)
            top = mount((0,0,1.30))
            for theta in np.arange(3)*2*np.pi/3:
                foot = mount((.48*np.cos(theta),.48*np.sin(theta),.064))
                bag.tube("tripod", [foot, top], [.015,.022], 6, (0,0,1))
                bag.tube("tripod", [foot, mount((0,0,.064))], [.011,.011], 6, (0,0,1))
                bag.ball("tripod", foot-[0,0,.022], .042, 6, 4)
            bag.box("tripod",x,y-.45,1.26,.15,.15,.11,yaw)
        else:
            VN.camera_rig(bag, x, y - .45, yaw)
        frame = VN.Frame(x, y - .45, yaw)
        grips = [frame((-.21, .115, 1.46)), frame((-.49, -.23, 1.11))]
        lk = look(rng, kind="staff", shirt="shirt_black", pants="pants_black", arms="operate")
        lk.update(grips=grips, lean=.21, h=1.76, top="tee", woman=False, stride=False, turn=0.)
        if live():
            actor(folk,rng,*frame((-.68,.044,0))[:2],yaw,lk,"camera","9785" if x>7 else "4476",tripod=(x,y-.45))
            bag.tube("device_dark",[frame((-.05+.054*np.sin(t*10),.055,1.34-1.32*t))
                                    for t in np.linspace(0,1,26)],[.009]*26,6)
            continue
        operator = person(folk, rng, *frame((-.69, .06, 0))[:2], yaw, "stand", lk, motion="operate")
        for side in (-1, 1):
            bag.ball("tripod", operator.F((.155, side * .093, 1.622)), .057)
        bag.tube("tripod", [operator.F((.15, side * .108, z)) for side, z in
                             ((-1, 1.63), (-.84, 1.74), (0, 1.765), (.84, 1.74), (1, 1.63))], [.014] * 5)
        bag.tube("tripod", [frame((-.05, .0, 1.60)), frame((.04, 0, 1.69)), frame((.31, 0, 1.69))], [.014, .014, .014])
        bag.tube("device_dark", [frame((.08, .0, 1.69)), frame((.31, 0, 1.69))], [.033, .033])
        cable = [frame((-.21 + .057 * np.sin(10 * t), .11, 1.41 - 1.39 * t)) for t in np.linspace(0, 1, 25)]
        bag.tube("device_dark", cable, [.01] * len(cable), 6)
    for x, turn in ((13.5, .1), (2.93, -.1)):                                                 # score tablets on stands
        bag.tube("tripod", [(x, 8.55, 0), (x, 8.55, .95)], [.014, .014], 8)
        bag.box("tripod", x, 8.55, 0., .34, .30, .03)
        bag.box("bezel", x, 8.55, .95, .40, .054, .265)
        bag.box("screen_dim", x, 8.579, .985, .34, .007, .184)
        for j in range(3):
            u = x + (j - 1) * .098
            bag.box("screen" if j % 2 == 0 else "screen_amber", u, 8.584, 1.02, .073, .006, .032)
            bag.box("tape_label", u, 8.584, 1.093, .056, .006, .016)
        bag.box("bezel", x + .02, 8.60, .68, .16, .008, .24, turn)
        for j in (-1, 1):
            cable = [(x, 8.55, .96), (x - .045, 8.66, .72), (x + .09 * j, 8.69, .14), (x + .13 * j, 8.73, .028)]
            bag.tube("device_dark", cable, [.009] * len(cable), 6)
    for x in (10.71, 5.95):                                                                   # black poles at the rail
        bag.tube("tripod", [(x, 8.42, 0), (x, 8.42, 1.0)], [.017, .017], 8)
    # Velcro ties on the rail and the bundled cables behind the diamond plates.
    for x in (4.18, 4.85, 5.97, 8.4, 10.67, 11.5, 12.12):
        bag.box("device_dark", x, W + .022, .49, .068, .045, .039)
    for x in (4.6, 11.94):
        for j in range(3):
            t = np.linspace(0, 1, 33)
            lead = np.c_[x - .62 + 1.21 * t, W + .52 + .04 * j + .11 * np.sin(t * 5 + j), .017 + .006 * np.sin(t * 9)]
            bag.tube("device_dark", lead, [.011] * len(t), 5)
    # A folding chair, seen at an angle through the camera crew.
    bag.box("tape_label", 9.85, 8.99, .44, .41, .39, .029, .65)
    for side in (-.18, .18):
        chair = VN.Frame(9.85, 8.99, .65)
        for a, b in ((chair((side, -.25, .02)), chair((side, .25, .88))), (chair((side, .22, .02)), chair((side, -.19, .49)))):
            bag.tube("device_dark", [a, b], [.012, .012], 6)
    bag.box("device_dark", 9.7, 9.181, .79, .42, .035, .112, .65)
    for x, y in ((5.37, 9.46), (8.52, 9.18), (3.96, 9.18), (12.1, 9.09)):
        # Cable slack and black gaffer tape around stands and operators.
        for k in range(3):
            t = np.linspace(.25 * k, np.pi * 2.3 + .25 * k, 38)
            points = np.c_[x + (.46 + .032 * k) * np.sin(t), y + .115 * np.cos(t), .017 + .005 * np.sin(2 * t)]
            bag.tube("device_dark", points, [.008] * len(t), 5)
    # Fine repair seams and tape along the near aisle.
    for x in (2.4, 7.86, 11.37, 15.7):
        bag.box("rubber_mat", x, 10.71, -.019, .008, 3.34, .001)
    bag.box("fabric_blue", CX, 9.10, -.0195, 13.6, .052, .002)
    # Tape on the polished aisle and a loop of camera cable leading off the mat.
    for x in (1.4, 14.5):
        bag.box("tape_label", x, 9.63, -.019, .45, .045, .001)
    for k in range(3):
        t = np.linspace(0, 1, 60)
        cable = np.c_[4.7 + 6 * t, 9.15 + k * .05 + .17 * np.cos(12 * t + k), np.full_like(t, .008)]
        bag.tube("device_dark", cable, [.008] * len(t), 5)
    for x0, x1, y in ((11.4, 13.3, 8.62), (3.2, 5.1, 8.60), (6.6, 8.2, 8.66)):                 # cables along the rail
        for k in range(3):
            t = np.linspace(0, 1, 30)
            pts = np.c_[x0 + (x1 - x0) * t, y + .05 * k + .07 * np.sin(t * (7 + 3 * k) + k) + rng.normal(0, .008, 30), np.full(30, .014)]
            bag.tube(["rubber_mat", "device_dark", "ramp_yellow"][k], pts, [.010] * 30, 5)
    for k in range(9):                                                                        # spare notes heaped by the blue amp
        folk_x, folk_y = 1.05 + rng.uniform(-.55, .55), 8.62 + rng.uniform(-.14, .14)
        t = np.linspace(0, 2 * np.pi, 26)
        r = F24.NOTE_R
        tilt = rng.normal(0, .12)
        pts = np.c_[folk_x + r * np.cos(t), folk_y + r * np.sin(t), .03 + .045 * (k // 3) + tilt * r * np.sin(t) + abs(tilt) * r]
        bag.tube("note", pts, [F24.NOTE_T] * 26, 8)
    for x in np.r_[np.arange(12.6, 16.4, 1.1), np.arange(.6, 3.4, 1.1)]:                       # dark mats under the volunteers' feet
        bag.box("rubber_mat", x, 8.98, 0., 1.05, .62, .008)
    # Dense staggered rows against the light. One small group stands up.
    fans = VN.Bag()
    rng = np.random.default_rng(67)
    for row, (y, x0, x1, step) in enumerate(((14.27, 7.93, 9.67, .54), (15.25, 2.55, 13.15, .62), (15.95, 2.85, 13.1, .55))):
        for j, x in enumerate(np.arange(x0, x1, step)):
            if row and rng.random() < .085:
                continue
            x += rng.uniform(-.09, .09) - (.24 if not row else 0.)
            yy = y + rng.uniform(-.15, .15)
            rising = not row or (row == 1 and 8.22 < x < 9.72)
            lk = VN.far(look(rng, shirt=str(rng.choice(["shirt_black", "shirt_navy", "shirt_black", "shirt_maroon"])),
                             pants="pants_black", arms="tablet" if j % 3 == 0 else "folded"))
            if row == 0 and j == 3:
                lk["cheering"] = 1
            yaw = N + rng.normal(0, .33)
            z = rng.uniform(-.03, .105) if row else 0.
            if row == 0 and j in (0, 2):
                lk["arms"] = "photo"
            if live() and row < 2:
                # Give each spectator an independent stream without moving the rows.
                role = "watch"
                if not row:
                    role = ("phone","clap","watch","phone")[j]
                elif j in (3,13):
                    role, rising = "rise",True
                elif j in (1,10):
                    role = "clap"
                elif j == 4:
                    role = "phone"
                lk.pop("cheering",None)
                lk.update(arms="down" if role in ("phone","clap") else "folded",sit="lap")
                actor(fans,np.random.default_rng([67,row,j]),x,yy,yaw,lk,role,
                      ("2056","4476","4678","4039","9785","8729")[j%6],
                      pose="stand" if rising else "sit", z=z)
                continue
            who = person(fans, rng, x, yy, yaw, "stand" if rising else "sit", lk, low=True, z=z)
            if row == 0 and j == 3:
                hand = who.F(who.rest["j"][1]["Wr"])
                bag.box("device_dark", *hand[:2], hand[2] - .06, .158, .042, .095)
                bag.box("screen", hand[0], hand[1] + .023, hand[2] - .045, .13, .004, .067)
                for k in (-1, 1):
                    bag.box("screen_amber" if k == -1 else "device_led", hand[0] + k * .044, hand[1] + .026, hand[2] - .031, .027, .003, .013)
            if not rising and j % 7 == 3:
                cap(bag, x, yy, z + 1.36, "fabric_blue" if j > 4 else "ramp_yellow")
                bag.box("tripod", x, yy - .09, z + 1.293, .17, .18, .015, yaw)
    return bag.objects("near") + folk.objects("nearfolk") + fans.objects("fans")


def scene(teams, seed=2024, clock=None):
    """clock: dict(bf=[render frames], t=[seconds], step): people near the field then move; without it everybody is still."""
    VN.Bag.clock = clock
    try:
        return far_side(np.random.default_rng([seed, 1])) + ends(np.random.default_rng([seed, 2]), teams) + near_side(np.random.default_rng([seed, 3]))
    finally:
        VN.Bag.clock = None


def people_light(job):
    """Control spill separately at the desks, driver line and front row.
    Keep the kit images shared, including between lit and shaded instances.
    """
    if any(m["name"].endswith("_pan") for m in job["movers"]):
        fixed_instances(job)
    mats = job["materials"]
    for obj in job["static"] + job["movers"]:
        prefix = obj["name"].split("_")[0]
        if prefix not in ("fans", "farfolk", "endfolk", "nearfolk") or "mats" not in obj:
            continue
        for i, name in enumerate(obj["mats"]):
            if not name.startswith("kit~"):
                continue
            new = prefix + "_" + name
            if new not in mats:
                person = dict(mats[name]["person"])
                gain = dict(fans=.37, farfolk=.57, endfolk=.68, nearfolk=1.11)[prefix]
                if prefix == "nearfolk" and "~body~" in name:
                    gain *= .55
                if prefix == "endfolk":
                    gain *= 1.29
                    # The red side catches light from a large projection screen.
                    if "shirt_blue" in name or "shirt_grey" in name:
                        gain *= 1.23
                    elif "shirt_white" in name:
                        gain *= .59
                if name.endswith("~far") and prefix == "farfolk":
                    gain = 1.39 if "~head~" in name else .62
                person["gain"] *= gain
                if "dye" in person:
                    c = np.array(person["dye"])
                    amount = 2.43 if prefix == "nearfolk" else 1.
                    person["dye"] = ((c * .84 + c.mean() * .16) * amount).tolist()
                mats[new] = dict(mats[name], person=person, specular=.035 if prefix == "fans" else .17)
            obj["mats"][i] = new


def fixed_instances(job):
    """Use the still instance table for rigid holds and sample moving soles
    at each picture. Other animation and game piece keys are unchanged."""
    for piece in job["movers"]:
        if not piece["name"].startswith(("nearfolk_", "farfolk_", "endfolk_", "fans_")):
            continue
        if all(rows.count(rows[0]) == len(rows) for rows in (piece["loc"], piece["quat"])):
            for field in ("frames", "loc", "quat"):
                piece[field] = piece[field][:1]
        elif "_boot" in piece["name"]:
            # At the first moving shutter after a dead hold the sequence
            # renderer can compound the world transform of an instance.
            # Bake the fixed shoe rotation into the mesh. Keep transforms
            # distinct through a hold with sub-millimetre sole compression.
            # The planted X,Y coordinates remain exactly as solved by IK.
            w, _, _, z = piece["quat"][0]
            yaw = 2.*np.arctan2(z,w)
            c,s = np.cos(yaw),np.sin(yaw)
            piece["verts"] = (np.asarray(piece["verts"]) @ [[c,s,0],[-s,c,0],[0,0,1]]).round(6).tolist()
            times = piece["frames"]
            grid = np.arange(times[0], times[-1]+1)
            loc = np.array([np.interp(grid,times,v) for v in np.asarray(piece["loc"]).T]).T
            loc[:,2] += .00012*(1.+np.sin(grid*.41+loc[0,0]))
            piece.update(frames=grid.tolist(),loc=loc.round(7).tolist(),quat=[[1.,0.,0.,0.]]*len(grid))


def robot_surfaces(mats):
    """Key the emitters in linear RGB. The camera restores the variable
    diffuser colours from these saturated, visibility-tested sources."""
    for name, color, power in (
        ("led_lilac", [.041,.0025,1.], 355.),
        ("led_ice", [.046,.108,1.], 234.),
        ("led_mint", [.002,1.,.067], 305.),
        ("led_hotred", [1.,.003,.007], 277.),
        ("led_amber", [1.,.146,.009], 491.),
    ):
        mats[name].update(color=color, emission=power)
    # Narrow the highlight on cut edges and keep a broader lobe on the
    # brushed flats. Use the existing worn/coat and angle-dependent shaders.
    for name, rough, metal in (("rb_silver",.296,.57), ("rb_bright",.154,.74),
                               ("rb_brushed",.273,.60), ("rb_satin",.222,.59)):
        mat = mats[name]
        mat.update(rough=rough, metallic=metal)
        mat["worn"]["rough"] *= .72
    for name in ("rb_clear","rb_smoke","rb_guard","rb_tint"):
        mat = mats[name]
        mat["rough"] *= .66
        mat["sheet"].update(power=2.65, gain=.98, wave=.085)
        mat.update(coat=.43, coat_rough=.075)
