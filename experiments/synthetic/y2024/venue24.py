"""The hall around the 2024 Ontario provincial final, as its broadcast shows it: a dark hall, black-skirted tables and packed
stands behind the far rail, volunteers and two camera crews at the near rail, the audience's heads against a bright floor in
front. Places were read by Claude from the broadcast through the fitted cameras; nobody is a likeness."""
from __future__ import annotations

import numpy as np

import venue as VN
import y2024.field24 as F24
from people import look, person
from y2025.venue25 import crowd

L, W, CX, CY = F24.L, F24.W, F24.CX, F24.CY
N = -np.pi / 2                                              # facing the field from the camera's side: backs to us

LIGHTS = [dict(loc=[x, y, 9.5], size=3.2, power=p, color=[.97, .985, 1.0]) for x in (2.2, CX, L - 2.2) for y, p in ((-1.6, 6000.), (3.2, 7200.), (7.6, 3400.))]

MATERIALS = {
    "dark_floor": dict(color=(0.022, 0.022, 0.024), rough=0.75),
    "hall_dark": dict(color=(0.010, 0.010, 0.012), rough=0.95),
    "hall_wood": dict(color=(0.30, 0.22, 0.12), rough=0.9, emission=2.4),
    "hall_lamp": dict(color=(1.0, 0.93, 0.80), rough=0.5, emission=420.0),
    "hall_beams": dict(color=(0.20, 0.17, 0.11), rough=0.9, emission=1.1),
    "wood_board": dict(color=(0.62, 0.45, 0.22), rough=0.6),
    "ramp_yellow": dict(color=(0.62, 0.44, 0.03), rough=0.55),
    "banner_black": dict(color=(0.014, 0.014, 0.016), rough=0.8),
    "cap_orange": dict(color=(0.95, 0.16, 0.03), rough=0.7, emission=1.0),
}


def cap(bag, x, y, h, mat="cap_orange"):
    bag.ball(mat, (x, y, h - .045), .112, 12, 8)


def far_side(rng):
    bag, folk = VN.Bag(), VN.Bag()
    up = np.pi / 2
    for x0, x1 in ((4.6, 7.7), (7.9, 11.0), (13.2, 16.6), (-1.4, 2.2)):         # black-skirted tables behind the far rail
        VN.table(bag, rng, x0, x1, -4.9, depth=.76, h=.76)
        for x in np.arange(x0 + .4, x1 - .2, .85):
            if rng.random() < .8:
                VN.seated(folk, rng, x, -5.7, up + rng.normal(0, .1), look(rng, shirt=str(rng.choice(["shirt_black", "shirt_red", "shirt_navy", "shirt_green"])), kind="staff"))
    for x, w in ((8.55, 1.15), (6.75, 1.5)):                                    # dark banners with light lettering hung on the tables
        bag.box("banner_black", x, -4.49, .08, w, .012, .62)
        for k in range(5):
            bag.box("paper", x - w * .32 + k * w * .16, -4.48, .42, w * .11, .006, .13)
        for k in range(3):
            bag.box("paper", x - w * .12 + k * w * .13, -4.48, .24, w * .10, .006, .06)
    for x in np.arange(11.2, 12.9, .5):                                        # a team in red sitting on the floor
        person(folk, rng, x + rng.normal(0, .08), -4.7 + rng.normal(0, .3), up + rng.normal(0, .25), "sit", look(rng, shirt="shirt_red"), seat=.10)
    for x, y, s, kind in ((14.06, -3.45, "shirt_green", "staff"), (7.15, -4.1, "shirt_yellow", "staff"), (8.7, -4.0, "shirt_red", "staff"), (6.05, -4.0, "shirt_green", "staff"),
                          (9.9, -4.2, "shirt_navy", None), (3.1, -3.9, "shirt_green", "staff"), (1.2, -4.1, "shirt_green", None), (12.6, -4.0, "shirt_black", None)):
        person(folk, rng, x, y, up + rng.normal(0, .2), "stand", look(rng, shirt=s, kind=kind))
    for x in (9.7, 6.4):                                                       # tall thin pipes that hold the lights
        bag.tube("steel_rail", [(x, -7.2, 0), (x, -7.2, 5.5)], [.03, .03], 8)
    crowd(folk, rng, (-4.6, -8.0), (1, 0), (0, -1), 12, 48, .30, .36, run=.74, step=.54, fill=.95, face=up, shirts=("shirt_black", "shirt_navy"), aisle=12.)
    crowd(folk, rng, (-9.8, -6.8), (1, 0), (0, -1), 4, 10, .0, .0, face=up, shirts=("shirt_black", "shirt_grey", "shirt_green"), standing=1.)
    crowd(folk, rng, (21.4, -6.8), (1, 0), (0, -1), 4, 10, .0, .0, face=up, shirts=("shirt_black", "shirt_yellow"), standing=1.)
    bag.box("hall_dark", CX, -19.0, 0., 70, .2, 10.)
    bag.box("dark_floor", CX, -9.0, .0, 46, 17.6, .004)
    bag.box("hall_dark", CX, -7.35, 0., 30, .04, .95)
    return bag.objects("far") + folk.objects("farfolk")


COLOUR = {"2056": "shirt_blue", "9785": "shirt_grey", "4678": "shirt_black", "4476": "shirt_yellow", "8729": "shirt_white", "4039": "shirt_green"}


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
                person(folk, rng, m(-.62 - rng.uniform(0, .2)), c + d + rng.normal(0, .06), yaw + rng.normal(0, .12), "stand", lk)
        # human player and feeder at the source of the other alliance, behind the clear front
        for k in range(2):
            person(folk, rng, m(.55 + k * .75), -.55 + .42 * -k + rng.normal(0, .05), np.pi / 2 - (.5 if al == "blue" else -.5), "stand",
                   look(rng, shirt=str(rng.choice(["shirt_red", "shirt_blue", "shirt_green"])), arms="down"))
        bag.tube("steel_rail", [(m(-1.35), 1.2, 1.0), (m(-1.35), 7.9, 1.0)], [.02, .02], 6)
        bag.box("hall_dark", m(-15.), CY, 0., .2, 46, 9.5)
        for y in np.arange(-3.0, 12.0, 1.1):                                    # a thin row of people standing far behind
            if rng.random() < .55:
                person(folk, rng, m(-6.5 - rng.uniform(0, 2.5)), y, yaw + rng.normal(0, .3), "stand", VN.far(look(rng)), low=True)
    for x, y, z in ((-9.5, 3.2, 5.6), (-11, 5.6, 6.4), (-8.5, 7.4, 5.0), (-12, 0.6, 5.8), (-9, -1.6, 5.2), (-6.5, 9.0, 6.2)):
        bag.ball("hall_lamp", (x, y, z), .16, 10, 6)
    bag.box("hall_wood", -10.5, -1.8, 0., .3, 5.6, 3.4)
    bag.box("wood_board", -.12, 4.95, .90, .03, .13, .42)
    for k in range(4):                                                         # roof beams of the hall, far above the blue end
        bag.box("hall_beams", -6. - 2.4 * k, CY, 6.6 + .1 * k, .22, 40, .3)
        bag.box("hall_beams", -13., -4. + 4.5 * k, 6.5, 16., .16, .2)
    bag.box("hall_screen", L + 5.2, 9.1, 2.35, .1, 3.6, 2.0)
    for k in range(3):
        bag.box("hall_screen_bar", L + 5.14, 9.1, 2.40 + .001 * k, .01, 3.4, .30)
    return bag.objects("ends") + folk.objects("endfolk")


MATERIALS["hall_screen"] = dict(color=(0.55, 0.52, 0.50), rough=0.6, emission=20.0)
MATERIALS["hall_screen_bar"] = dict(color=(0.62, 0.10, 0.09), rough=0.6, emission=20.0)


def near_side(rng):
    bag, folk = VN.Bag(), VN.Bag()

    def stand(x, y, yaw, kind=None, shirt=None, **k):
        person(folk, rng, x, y, yaw, "stand", look(rng, shirt=shirt, kind=kind, **k))
    stand(15.0, 9.05, N, "staff", "shirt_blue", arms="down", pants="pants_khaki")            # beside the red amp
    stand(.98, 8.95, N, "student", "shirt_yellow", arms="behind", pants="pants_black")
    stand(12.24, 8.98, N, "referee" if False else "staff", "shirt_yellow", arms="behind", pants="pants_black")
    stand(3.94, 9.10, N, "staff", "shirt_yellow", arms="tablet", pants="pants_black")
    for x, y, s in ((13.99, 9.22, "shirt_green"), (2.69, 9.10, "shirt_black")):               # volunteers kneeling beside their tablets
        person(folk, rng, x, y, N + rng.normal(0, .15), "sit", look(rng, shirt=s, kind="staff", arms="tablet"), seat=.17)
    for x, y, yaw in ((8.38, 9.05, N - .05), (5.50, 9.45, N + .5)):
        VN.camera_rig(bag, x, y - .45, yaw)
        stand(x + .09, y + .20, yaw, "staff", "shirt_black", arms="tablet", pants="pants_black")
    for x, turn in ((13.5, .1), (2.93, -.1)):                                                 # score tablets on stands
        bag.tube("tripod", [(x, 8.55, 0), (x, 8.55, .95)], [.014, .014], 8)
        bag.box("tripod", x, 8.55, 0., .34, .30, .03)
        bag.box("device_grey", x, 8.55, .95, .44, .07, .30, turn)
        bag.box("device_dark", x, 8.588, .985, .37, .006, .23, turn)
        bag.box("screen", x, 8.592, 1.05, .26, .004, .09, turn)
        bag.box("paper", x + .02, 8.60, .68, .24, .008, .25, turn)
    for x in (10.71, 5.95):                                                                   # black poles at the rail
        bag.tube("tripod", [(x, 8.42, 0), (x, 8.42, 1.0)], [.017, .017], 8)
    VN.chair(bag, 9.75, 8.95, N, "chair_white")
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
    # the audience in the first rows, backs to the camera and out of the light
    for y, step, x0, x1 in ((14.0, .72, 8.0, 11.2), (15.4, .92, 3.4, 13.9), (16.5, .85, 4.2, 12.8)):
        for x in np.arange(x0, x1, step):
            if rng.random() < .86:
                lk = VN.far(look(rng, shirt=str(rng.choice(["shirt_black", "shirt_navy", "shirt_black", "shirt_maroon"])), pants="pants_black"))
                if y < 14.5 or rng.random() < .10:
                    person(folk, rng, x + rng.normal(0, .15), y + rng.normal(0, .1), N + rng.normal(0, .15), "stand", lk)
                else:
                    VN.seated(folk, rng, x + rng.normal(0, .12), y + rng.normal(0, .06), N + rng.normal(0, .12), lk, mat="chair_dark")
    return bag.objects("near") + folk.objects("nearfolk")


def scene(teams, seed=2024, clock=None):
    """clock: dict(bf=[render frames], t=[seconds], step): people near the field then move; without it everybody is still."""
    VN.Bag.clock = clock
    try:
        return far_side(np.random.default_rng([seed, 1])) + ends(np.random.default_rng([seed, 2]), teams) + near_side(np.random.default_rng([seed, 3]))
    finally:
        VN.Bag.clock = None
