"""The hall around the 2025 Ontario provincial final, as its broadcast shows it: tables behind the far rail, full stands behind
them, drive teams, referees, volunteers and camera crew at the near rail, the audience's heads in front. Places were read by
Claude from the broadcast through the fitted cameras; nobody is a likeness."""
from __future__ import annotations

import numpy as np

import field25 as F25
import venue as VN
from people import look, person

L, W, CX, CY = F25.L, F25.W, F25.CX, F25.CY
N = -np.pi / 2                                              # facing the far side, as seen from the camera: backs to us
STAFF = "shirt_blue"
QUIET = dict(shirt_black=6., shirt_navy=3., shirt_grey=1.2, shirt_white=.35, shirt_red=.45, shirt_blue=.6, shirt_maroon=.8)   # a crowd mostly in dark clothes

LIGHTS = [dict(loc=[x, y, 11.0], size=4.5, power=p, color=[.96, .97, 1.0]) for x in (1.6, CX, L - 1.6) for y, p in ((-2.0, 6500.), (4.0, 6200.), (10.2, 6600.))] + \
         [dict(loc=[x, 10.6, 6.2], size=1.3, size_y=.9, angles=[-.75, 0, 0], spread=1.9, power=1500., color=[1, .96, .98]) for x in (3.0, 14.6)]


MATERIALS = {
    "hall_beige": dict(color=(0.33, 0.315, 0.255), rough=0.9, emission=7.0),
    "dark_floor": dict(color=(0.075, 0.075, 0.08), rough=0.45),
    "ramp_yellow": dict(color=(0.62, 0.44, 0.03), rough=0.55),
}


def crowd(bag, rng, p0, along, back, rows, cols, z0, rise, run=.85, step=.56, fill=.95, shirts=None, face=0., standing=.06, aisle=8.5):
    """Rows of seated people. p0: the first seat; along and back: unit steps on the floor along a row and to the row behind."""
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


def far_side(rng):
    bag, folk = VN.Bag(), VN.Bag()
    up = np.pi / 2
    for x0, x1 in ((3.0, 5.4), (5.6, 9.6), (9.8, 12.9)):                       # black-skirted tables behind the far rail
        VN.table(bag, rng, x0, x1, -5.3, depth=.76, h=.80)
        for x in np.arange(x0 + .4, x1 - .2, .85):
            if rng.random() < .85:
                VN.seated(folk, rng, x, -6.1, up + rng.normal(0, .1), look(rng, shirt=str(rng.choice([STAFF, "shirt_red", "shirt_black"])), kind="staff"))
    for x in np.r_[np.arange(1.4, 7.4, .72), np.arange(9.6, 16.6, .62)]:        # people waiting low beside the rail
        if rng.random() < .62:
            team = str(rng.choice([STAFF, STAFF, "shirt_yellow", "shirt_red", "shirt_black", "shirt_green"]))
            person(folk, rng, x + rng.normal(0, .1), rng.uniform(-3.3, -1.6), up + rng.normal(0, .3), "sit", look(rng, shirt=team), seat=.16)
    stand = [(10.95, -2.1, STAFF, "staff"), (11.75, -2.6, "shirt_grey", "referee"), (9.7, -2.7, "shirt_red", "staff"), (3.55, -1.9, STAFF, "staff"),
             (4.7, -2.6, "shirt_white", "referee"), (7.35, -2.4, "shirt_black", "student"), (5.75, -2.9, "shirt_black", None), (2.4, -2.9, "shirt_blue", None),
             (13.3, -2.6, "shirt_white", "referee")]
    for x, y, s, kind in stand:
        person(folk, rng, x, y, up + rng.normal(0, .2), "stand", look(rng, shirt=s, kind=kind))
    for x in (9.85, 11.05):                                                     # score tablets on stands
        bag.tube("steel_rail", [(x, -1.05, 0), (x, -1.05, 1.02)], [.02, .02], 6)
        bag.box("sign_white", x, -1.05, 1.02, .46, .20, .13)
    for x in (4.75, 12.2):                                                      # white signs leaning on the far rail
        bag.box("sign_white", x, -.16, .08, .92, .03, .36)
    crowd(folk, rng, (-3.9, -8.2), (1, 0), (0, -1), 15, 47, .30, .37, run=.72, step=.53, fill=.97, face=up, shirts=("shirt_black",), aisle=12.)
    crowd(folk, rng, (-8.6, -7.2), (1, 0), (0, -1), 3, 9, .0, .0, face=up, shirts=("shirt_black", "shirt_grey"), standing=1.)
    crowd(folk, rng, (21.2, -7.2), (1, 0), (0, -1), 3, 9, .0, .0, face=up, shirts=("shirt_black", "shirt_yellow"), standing=1.)
    bag.box("hall_beige", CX, -21.5, 0., 70, .2, 10.)
    bag.box("dark_floor", CX, -9.0, .0, 46, 17.6, .004)
    bag.box("skirt", CX, -7.45, 0., 34, .04, 1.02)
    return bag.objects("far") + folk.objects("farfolk")


def ends(rng, teams):
    """Drive teams behind the glass, the coral feeders, and dark rows of people behind them."""
    bag, folk = VN.Bag(), VN.Bag()
    colour = {"3683": "shirt_green", "1285": "shirt_black", "4476": "shirt_yellow", "7902": "shirt_blue", "4678": "shirt_black", "2056": "shirt_blue"}
    for al in ("blue", "red"):
        sx = (lambda x: x) if al == "blue" else (lambda x: L - x)
        sy = (lambda y: y) if al == "blue" else (lambda y: W - y)
        yaw = 0. if al == "blue" else np.pi
        for i, t in enumerate(teams[al]):
            c = CY + (i - 1) * 1.827
            for j, d in enumerate((-.62, -.15, .33, .75)):
                lk = look(rng, shirt=colour[t], kind="student", arms="tablet" if j < 3 else "folded")
                person(folk, rng, sx(-.62 - .45 * (j == 3) - rng.uniform(0, .15)), sy(c + d + rng.normal(0, .05)), yaw + rng.normal(0, .1), "stand", lk)
        for y, turn in ((.35, .95), (W - .35, -.95)):                            # the human players at the two coral stations
            for k in range(2):
                person(folk, rng, sx(-.05 + k * .75), sy(y + (-.55 if y < 1 else .55) * (1 + .3 * k)), yaw + turn + rng.normal(0, .1), "stand",
                       look(rng, shirt=colour[teams[al][0 if y < 1 else 2]], arms="down"))
        face = 0. if al == "blue" else np.pi
        for y0, cols in ((-6.5, 40),):
            crowd(folk, rng, (sx(-5.2), y0), (0, 1), (-1 if al == "blue" else 1, 0), 6, cols, .25, .34, face=face, shirts=("shirt_black", "shirt_navy", "shirt_green", "shirt_yellow"), standing=.25)
        bag.box("skirt", sx(-4.65), CY, 0., .04, 24, 1.0)
        bag.box("hall_black", sx(-13.), CY, 0., .2, 46, 9.)
    return bag.objects("ends") + folk.objects("endfolk")


def near_side(rng, moment=0):
    bag, folk = VN.Bag(), VN.Bag()
    def stand(x, y, yaw, kind=None, shirt=None, **k):
        person(folk, rng, x, y, yaw, "stand", look(rng, shirt=shirt, kind=kind, **k))
    stand(14.16, 8.95, N, "referee", arms="behind")
    stand(15.02, 8.75, N, "staff", STAFF, arms="behind")
    stand(10.23, 8.86, N, "staff", STAFF, arms="down", pants="pants_black")
    stand(6.34, 8.76, N, "staff", STAFF, arms="tablet", pants="pants_black")
    stand(4.88, 9.75, N, "referee", arms="behind")
    stand(16.75, 9.1, N - .3, "student", "shirt_green", arms="hips")
    stand(17.35, 9.5, N, "student", "shirt_yellow", arms="folded")
    stand(1.6, 9.7, N - .5, "student", STAFF, arms="phone")
    stand(.75, 9.35, N + .3, "student", STAFF, arms="hips")
    for x, y, yaw, shirt in ((12.75, 9.62, N + .35, "shirt_black"), (3.15, 9.55, N - .25, "shirt_grey")):
        VN.camera_rig(bag, x, y - .45, yaw)
        stand(x + .05, y + .22, yaw, "staff", shirt, arms="tablet", pants="pants_black" if shirt == "shirt_black" else "pants_jeans")
    VN.table(bag, rng, 16.55, 18.4, 8.75, depth=.8, h=.9, clutter=False)
    VN.table(bag, rng, -.85, .95, 8.75, depth=.8, h=.9, clutter=False)
    for x in (14.55, 7.55, 6.15, 5.35, 3.95, 2.25, 13.45):                       # yellow ends of the cable ramps on the floor
        bag.box("ramp_yellow", x, W + .62, 0., .34, .22, .04)
        bag.box("device_dark", x + .30, W + .62, 0., .28, .22, .04)
    for x in (12.85, 4.55):                                                    # the white boards hung low on the near rail
        bag.box("sign_white", x, W + .17, .07, 1.02, .05, .36)
        bag.box("ramp_yellow", x, W + .30, .0, 1.02, .05, .03)
    bag.box("sign_white", 5.92, W + .45, 0., .27, .27, .52)                      # field electronics case
    bag.box("device_dark", 5.92, W + .59, .08, .16, .01, .10)
    bag.box("device_dark", 5.92, W + .59, .30, .10, .01, .09)
    bag.box("ramp_yellow", 8.42, 10.6, 0., .42, 2.9, .06)
    for k in range(9):
        bag.box("device_dark", 8.42, 9.3 + k * .32, .06, .20, .05, .002)
        bag.box("device_dark", 8.65, 9.3 + k * .32, .0, .04, .14, .062)
    for i in range(5):                                                         # cables in heaps at the foot of the barge
        c = np.array([CX + (.95 if i < 3 else -.75) * (-1) + rng.normal(0, .25), W + .45 + rng.normal(0, .08), .02])
        t = np.linspace(0, 5 * np.pi, 34)
        rad = rng.uniform(.09, .22)
        pts = c + np.c_[rad * np.cos(t) * 1.5 + rng.normal(0, .01, 34), rad * np.sin(t) * .8, .012 * t / np.pi + .008]
        bag.tube(["rubber_mat", "ramp_yellow", "device_dark"][i % 3], pts, [.011] * 34, 5)
    # the audience in the first rows, backs to the camera and out of the light
    for y, step, x0 in ((14.0, .95, 3.2), (15.0, .8, 4.0), (16.0, .7, 5.0)):
        for x in np.arange(x0, L - x0 + .1, step):
            if rng.random() < .95:
                lk = VN.far(look(rng, shirt=str(rng.choice(["shirt_black", "shirt_navy", "shirt_navy", "shirt_black", "shirt_maroon"]))))
                VN.seated(folk, rng, x + rng.normal(0, .12), y + rng.normal(0, .06), N + rng.normal(0, .12), lk, mat="chair_dark")
    return bag.objects("near") + folk.objects("nearfolk")


def scene(teams, seed=2025, clock=None):
    """clock: dict(bf=[render frames], t=[seconds], step): people near the field then move; without it everybody is still."""
    VN.Bag.clock = clock
    try:
        return far_side(np.random.default_rng([seed, 1])) + ends(np.random.default_rng([seed, 2]), teams) + near_side(np.random.default_rng([seed, 3]))
    finally:
        VN.Bag.clock = None
