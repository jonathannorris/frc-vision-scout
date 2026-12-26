"""The 2024 field (CRESCENDO) as the renderer's still objects: what the CAD does not have. WPILib blue-origin metres, z up.

The structure comes from FIRST's CAD (cad24.py). Here: carpet and its tapes, tags, driver station sheets and displays, the
prints on stage, speaker and subwoofer, and the note. Sizes are from the 2024 field drawings; places of the displays were
measured through the fitted end cameras, colours set by Claude against the broadcast of the 2024 Ontario provincial final.
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(ROOT / "src")]
import field_model as FM  # noqa: E402
import venue as VN  # noqa: E402
import y2024.surfaces24 as surfaces
import y2025.field25 as F25  # noqa: E402
from frc_vision_scout.seasons.y2024 import field as F  # noqa: E402

IN = .0254
L, W = F.FIELD_LENGTH, F.FIELD_WIDTH
CX, CY = L / 2, W / 2
NOTE_R, NOTE_T = 12 * IN / 2, 1 * IN                       # middle of the tube, its half thickness: 14 in outside, 10 in hole
CARPET = (22.56, 9.14)
quat, text = F25.quat, F25.text

MATERIALS = {
    **{k: F25.MATERIALS[k] for k in ("edge_mat", "seam_tape", "diamond_plate", "hdpe_black", "fence_black",
                                     "tag_plate", "timer_led", "laptop", "sign_white")},
    "concrete": dict(color=(.222, .179, .132), rough=.155, metallic=.14, coat=.24, coat_rough=.145,
                     worn=dict(scale=3, rough=.13, tone=.9)),
    "floor24": dict(color=(.161, .162, .145), rough=.87),
    "rail_alu": dict(color=(0.80, 0.80, 0.82), rough=.218, metallic=.7, worn=dict(rough=.34, tone=.17)),
    "truss_alu": dict(color=(.85, .87, .89), rough=.123, metallic=.645,
                      worn=dict(scale=34., rough=.24, tone=.24), coat=.19),
    "fitting": dict(color=(.86, .85, .84), rough=.09, metallic=.53, emission=4.7),
    "chain": dict(color=(.7, .71, .73), rough=.12, metallic=.72),
    "polycarb": dict(color=(0.55, 0.60, 0.68), rough=0.05, alpha=0.055),
    "station_clear": dict(color=(.43, .45, .51), rough=.085, metallic=.88, alpha=.082,
                          sheet=dict(power=4, gain=.56, haze=.25, wave=.14)),
    "station_cover": dict(color=(.84, .82, .76), rough=.097, metallic=.96, alpha=.50,
                          sheet=dict(power=4, gain=.48, haze=.34, wave=.27)),
    # The two inclined kick plates reflect opposite sides of the hall.
    **{f"{end}_gate": dict(color=(.46, .47, .46), rough=.49, metallic=.17, specular=.18,
                           person=dict(image="gate.png", gain=gain))
       for end, gain in (("red", 1.07), ("blue", 3.58))},
    **{f"{end}_metal": dict(color=(.56, .56, .56), rough=.38, metallic=.31, alpha=.8,
                             person=dict(image=f"tread_{end}.png", gain=gain, cut=True))
       for end, gain in (("red", 1.06), ("blue", 2.57))},
    "red_led": dict(color=(1., .038, .016), rough=.4, emission=102.),
    "blue_led": dict(color=(.018, .052, 1.), rough=.4, emission=165.),
    "ring_head": dict(color=(.054, .056, .061), rough=.24, metallic=.67),
    "status_red": dict(color=(1., .014, .009), rough=.32, emission=82.),
    "status_blue": dict(color=(.025, .15, 1.), rough=.32, emission=133.),
    "wing_strip": dict(color=(.012, .095, 1.), rough=.26, emission=188.),
    "projection": dict(color=(1, 1, 1), rough=.85, person=dict(image="screen.png", gain=1.11)),
    "chute_red": dict(color=(0.30, 0.020, 0.030), rough=0.4),
    "chute_blue": dict(color=(0.020, 0.055, 0.42), rough=0.4),
    "tape_red": dict(color=(0.376, 0.067, 0.064), rough=0.5),
    "tape_blue": dict(color=(0.06, 0.11, 0.37), rough=0.5),
    "tape_white": dict(color=(0.70, 0.70, 0.70), rough=0.5),
    "sheet_alu": dict(color=(0.62, 0.62, 0.65), rough=0.40, metallic=0.7, worn=dict(rough=.3, tone=.25)),
    "base_plate": dict(color=(0.55, 0.55, 0.56), rough=0.45, metallic=0.3),
    "board_black": dict(color=(0.012, 0.012, 0.014), rough=0.30),
    "hood_white": dict(color=(0.74, 0.73, 0.70), rough=0.5),
    "panel_red": dict(color=(.276, .039, .035), rough=.30),
    "panel_blue": dict(color=(0.044, 0.080, 0.39), rough=0.30),
    "panel_white": dict(color=(.345, .344, .335), rough=.46),
    "pipe_white": dict(color=(0.75, 0.75, 0.77), rough=0.4),
    "sign_black": dict(color=(0.018, 0.022, 0.018), rough=0.45),
    "foot_yellow": dict(color=(0.78, 0.60, 0.03), rough=0.5),
    "yellow_strip": dict(color=(0.70, 0.55, 0.02), rough=0.5),
    "lamp_red": dict(color=(0.7, 0.03, 0.02), rough=0.3, emission=16.0),
    "lamp_blue": dict(color=(0.03, 0.12, 0.75), rough=0.3, emission=21.0),
    "lamp_yellow": dict(color=(0.60, 0.45, 0.03), rough=0.3),
    "note": dict(color=(0.86, 0.125, 0.022), rough=0.52),
    "fence_wire": dict(color=(0.02, 0.02, 0.022), rough=0.5, net=dict(cell=0.10, cord=0.006)),
    "print_sign": dict(color=(.51, .56, .46), rough=.56, person=dict(image="sign.png", gain=1.27), emission=.82),
    "print_end": dict(color=(.48, .52, .5), rough=.5, person=dict(image="sign.png", gain=.58), emission=.48),
    "print_dial": dict(color=(1, 1, 1), rough=0.4, person=dict(image="dial.png", gain=.45, cut=True)),
    "print_wing": dict(color=(1, 1, 1), rough=0.4, person=dict(image="wing.png", gain=1.0, cut=True)),
}


# ------------------------------------------------------------------------------------------------ pictures
def _font(size):
    for p in ("/System/Library/Fonts/Supplemental/Impact.ttf", "/System/Library/Fonts/Supplemental/Arial Black.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def word(body, h, ink, lively=True):
    """The game's name in uneven letters, each its own height, on a clear ground."""
    f = _font(200)
    tall = [.72, .80, .70, .98, .74, .80, .86, 1.0, 1.24] if lively else [1.] * len(body)
    drop = [.10, .02, .06, -.02, .10, .06, .04, -.02, -.06] if lively else [0.] * len(body)
    out = Image.new("RGBA", (int(len(body) * h * .72) + h, int(h * 1.7)), (*ink, 0))
    x = h * .2
    for i, ch in enumerate(body):
        b = f.getbbox(ch)
        g = Image.new("L", (b[2] - b[0] + 4, b[3] - b[1] + 4), 0)
        ImageDraw.Draw(g).text((2 - b[0], 2 - b[1]), ch, font=f, fill=255)
        t = tall[i % len(tall)] * h
        g = g.resize((max(2, int(g.width / g.height * h * 1.02)), int(t)), Image.LANCZOS)
        y = int(h * .85 - t / 2 + drop[i % len(drop)] * h)
        out.paste(Image.new("RGBA", g.size, (*ink, 255)), (int(x), y), g)
        x += g.width + h * .035
    return out.crop((0, 0, int(x + h * .2), out.height))


def _bars(d, x, y, w, h, ink, rng):
    """Small print stands as broken lines."""
    while x < w[1]:
        n = rng.uniform(.6, 2.2) * h
        d.rectangle([x, y, min(x + n, w[1]), y + h], fill=ink)
        x += n + h * .5


def prints(folder):
    """Draw the projection, metal panels, stage signs and speaker artwork."""
    folder.mkdir(parents=True, exist_ok=True)
    surfaces.screen(folder / "screen.png")
    surfaces.tread(folder)
    rng = np.random.default_rng(4)
    im = Image.new("RGBA", (1024, 512), (32, 36, 34, 255))                    # the stage signs
    d = ImageDraw.Draw(im)
    green = (191, 242, 190)
    d.rectangle([0, 0, 1023, 511], outline=green, width=18)
    w = word("CRESCENDO", 150, (154, 255, 126))
    w = w.resize((721, 336), Image.LANCZOS)
    im.paste(w, (153, 222 - w.height // 2), w)
    _bars(d, 330, 372, (330, 520), 12, (215, 225, 215, 255), rng)
    d.polygon([(560, 366), (690, 366), (680, 388), (550, 388)], fill=(225, 235, 225, 255))
    im.save(folder / "sign.png")
    n = 1024                                                                  # the subwoofer's front: 1.036 m wide, 1.166 m up the slope
    im = Image.new("RGBA", (n, n), (235, 235, 232, 0))
    d = ImageDraw.Draw(im)
    k = n / 1.166
    ink = (14, 14, 16, 255)
    c, r = (n / 2, n - .43 * k), .205 * k
    for a in np.radians(np.arange(-225, 46, 27)):
        p = np.array(c) + 1.42 * r * np.array([np.cos(a), np.sin(a)])
        d.rectangle([p[0] - 5, p[1] - 6, p[0] + 5, p[1] + 6], fill=ink)
    d.arc([c[0] - 1.72 * r, c[1] - 1.72 * r, c[0] + 1.72 * r, c[1] + 1.72 * r], 0, 360, fill=(188, 188, 186, 255), width=4)
    d.ellipse([c[0] - 1.05 * r, c[1] - 1.05 * r, c[0] + 1.05 * r, c[1] + 1.05 * r], fill=ink)
    yy, xx = np.mgrid[-1:1:1j * int(1.72 * r), -1:1:1j * int(1.72 * r)]
    t = np.arctan2(yy, xx)
    turned = 78 + 114 * np.abs(np.cos(2 * t + .5)) ** 5 + 22 * np.cos(4 * t)
    disc = np.dstack([turned, turned, turned * 1.02, 255 * (np.hypot(xx, yy) < 1)]).clip(0, 255).astype(np.uint8)
    disc = Image.fromarray(disc, "RGBA")
    im.paste(disc, (int(c[0] - disc.width / 2), int(c[1] - disc.height / 2)), disc)
    d.ellipse([c[0] - .84 * r, c[1] - .84 * r, c[0] + .84 * r, c[1] + .84 * r], outline=ink, width=9)
    d.ellipse([c[0] - .66 * r, c[1] - .66 * r, c[0] + .66 * r, c[1] + .66 * r], outline=(247, 247, 250, 255), width=11)
    w = word("CRESCENDO", 110, (14, 14, 16))
    w = w.resize((int(.37 * k), int(w.height * .37 * k / w.width)), Image.LANCZOS)
    im.paste(w, (n // 2 - w.width // 2, int(n - .955 * k)), w)
    _bars(d, n // 2 - 40, int(n - .80 * k), (0, n // 2 + 40), 7, ink, rng)
    _bars(d, n // 2 - 46, int(n - .765 * k), (0, n // 2 + 46), 12, ink, rng)
    im.save(folder / "dial.png")
    im = Image.new("RGBA", (512, 384), (235, 235, 238, 0))                     # the speaker's wings
    d = ImageDraw.Draw(im)
    white = (236, 236, 240, 255)
    f = _font(72).font_variant(size=70)
    for i, s in enumerate(("2024", "ROBOTICS", "COMPETITION")):
        d.text((256, 150 + 80 * i), s, font=f, fill=white, anchor="mm")
    _bars(d, 182, 70, (0, 332), 10, white, rng)
    im.save(folder / "wing.png")


def board(name, corners, mat):
    """A print on four corners (top left, top right, bottom right, bottom left as its reader sees it), as a mesh with a picture."""
    tl, tr, br, bl = corners
    return dict(kind="mover", name=name, verts=np.round([bl, br, tr, tl], 5).tolist(), faces=[[0, 1, 2, 3]], fmat=[0], mats=[mat], flat=[0], role="field",
                uv=[0, 0, 1, 0, 1, 1, 0, 1], frames=[1], loc=[[0, 0, 0]], quat=[[1, 0, 0, 0]], size=1.0)


# ------------------------------------------------------------------------------------------------ parts of the field
def signs():
    """Stage signs: two on the arm toward the speaker, one on each of the others, as the drawings place them."""
    o = []
    up = np.array([0, 0, 1.])
    for al, s in (("red", 1), ("blue", -1)):
        for i, (c, n) in enumerate((((12.858, 3.940), (0, -1)), ((12.858, 4.271), (0, 1)), ((10.9385, 5.0495), (-.866, -.5)), ((10.9385, 3.1615), (-.866, .5)))):
            c = np.array([c[0] if s > 0 else L - c[0], c[1], 1.811])
            n = np.array([n[0] * s, n[1], 0.])
            if i > 1:                                                          # the two far arms show their print to the middle of the field
                n = np.array([-abs(n[0]) * s, n[1], 0.])
            right = np.cross(up, n)
            q = [c + n * .005 + a * .457 * right + b * .230 * up for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
            o.append(board(f"sign_{al}{i}", q, "print_sign" if i < 2 else "print_end"))
    return o


def stage_hardware():
    """Black bands, chain loops and rows of fasteners missing from the simplified CAD."""
    bag = VN.Bag()
    # Twelve-inch truss with two-inch uprights. Each arm has four uprights.
    for mirror in (1, -1):
        for angle in (0, 2 * np.pi / 3, -2 * np.pi / 3):
            c, s = np.cos(angle), np.sin(angle)
            for u in (-.127, .127):
                for v in (-.127, .127):
                    x = CX + mirror * (11.685 - CX + (1.467 + u) * c - v * s)
                    y = CY + (1.467 + u) * s + v * c
                    z = 1.30 + .08 * v
                    bag.tube("board_black", [(x, y, z), (x, y, z + .019)], [.032, .032], 12)
                    bag.box("ring_head", x, y + .022, z - .028, .016, .017, .054)
                    if u < 0:
                        # Small steel shackle bearing on the outside of the leg.
                        arc = np.linspace(0, 2 * np.pi, 17)
                        points = [(x + .046 * mirror * s * c1, y - .046 * c * c1, z - .065 + .034 * s1)
                                  for c1, s1 in zip(np.cos(arc), np.sin(arc))]
                        bag.tube("chain", points, [.0065] * len(points), 6)
            # Clear trap corners. A dark washer with a tiny reflective centre.
            for side in (-1, 1):
                x = CX + mirror * (11.685 - CX - .454 * c + side * .355 * s)
                y = CY - .454 * s - side * .355 * c
                for z in (.87, 1.01, 1.185, 1.42, 1.595):
                    bag.ball("ring_head", (x, y, z), .011, 6, 4)
                    bag.ball("fitting", (x - .009 * mirror * c, y - .009 * s, z + .003), .007, 6, 4)
    return [dict(obj, role="field") for obj in bag.objects("stage")]


def speaker_prints():
    o = []
    for al, m in (("red", lambda x: x), ("blue", lambda x: L - x)):
        s = 1 if al == "red" else -1
        lo, hi = np.array([m(15.631), CY + 1.4415, .221]), np.array([m(16.539), CY + 1.4415, .947])      # the middle of the subwoofer's front
        d = (hi - lo) / np.linalg.norm(hi - lo)
        n = np.array([-s * d[2], 0, abs(d[0])])
        right = np.array([0, -s, 0.])                                          # to the right of somebody looking at the wall
        a, b = lo + n * .0035, lo + d * 1.166 + n * .0035
        for j, t in enumerate(np.linspace(.037, 1.12, 7)):
            for side in (-1, 1):
                pt = a + t * d + side * (.493 - .27 * t) * right + .003 * n
                o.append(dict(kind="ball", name=f"fix_{al}_{side}_{j}", loc=pt.tolist(),
                              r=.012, mat="ring_head", role="field"))
        o.append(board(f"dial_{al}", [b - right * .583, b + right * .583, a + right * .583, a - right * .583], "print_dial"))
        for side in (-1, 1):
            c = np.array([m(16.520), CY + 1.4415 + side * .845, 2.125])
            u = np.array([0, 0, 1.])
            o.append(board(f"wing_{al}{side}", [c - right * .20 + u * .15, c + right * .20 + u * .15, c + right * .20 - u * .15, c - right * .20 - u * .15], "print_wing"))
            if al == "blue":
                # Thin light strip set in the upper edge of the speaker wing.
                strip = [[.045, CY + 1.4415 + side * offset, height + dz]
                         for offset, height, dz in ((.569, 2.496, .013), (1.519, 1.981, .013),
                                                    (1.519, 1.981, 0), (.569, 2.496, 0))]
                o.append(dict(kind="quad", name=f"wing_light_{side}", corners=strip, mat="wing_strip", role="field"))
    return o


def write_tags(folder):
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for t, (x, y, z, yaw) in F.TAGS.items():
        a = np.radians(yaw)
        n, right, up = np.array([np.cos(a), np.sin(a), 0]), np.array([-np.sin(a), np.cos(a), 0]), np.array([0, 0, 1.])
        name = FM.write_tag_png(t, folder)
        img = cv2.imread(str(folder / name))
        cv2.imwrite(str(folder / name), img[::-1, ::-1])
        c = np.array([x, y, z]) + n * .006
        stage = t >= 11
        w, h, k = (.115, .128, .97) if stage else (.133, .133, .82)
        ring = [(-k, -1), (k, -1), (1, -k), (1, k), (k, 1), (-k, 1), (-1, k), (-1, -k)]
        plate = [(c - n * .002 + i * w * right + (j * h - (.010 if stage else 0)) * up).tolist() for i, j in ring]
        s = F.TAG_SIZE * 10 / 16
        if t in (5, 6):                                                        # the amps' tags show from the camera's side too
            b = c - n * .016
            out.append(dict(kind="quad", name=f"tag{t}_back", corners=[(b - i * s * right + j * s * up).tolist() for i, j in ((-1, 1), (1, 1), (1, -1), (-1, -1))], image=name, role="field", idkey="tag"))
        out += [dict(kind="mesh", name=f"tag{t}_panel", verts=np.round(plate, 5).tolist(), faces=[list(range(8))], mat="tag_plate", role="field"),
                dict(kind="quad", name=f"tag{t}", corners=[(c + i * s * right + j * s * up).tolist() for i, j in ((-1, 1), (1, 1), (1, -1), (-1, -1))], image=name, role="field", idkey="tag")]
    return out


STATIONS = (dict(sheet=(1.103, 2.931), stack=2.10, number=1.545), dict(sheet=(2.931, 4.760), stack=3.93, number=3.36), dict(sheet=(6.335, 8.164), stack=7.265, number=6.80))


def station_number(name, number, at, normal, mat):
    """The fixed team number is a seven-segment display. Timer text remains dynamic."""
    active = ("abcdef", "bc", "abdeg", "abcdg", "bcfg", "acdfg", "acdefg", "abc", "abcdefg", "abcdfg")
    # Centre and direction of each bar, starting with the top and going clockwise.
    segments = ((0, 2, 0), (1, 1, 1), (1, -1, 1), (0, -2, 0), (-1, -1, 1), (-1, 1, 1), (0, 0, 0))
    up = np.array([0., 0., 1.])
    right = np.cross(up, normal)
    verts, faces = [], []
    for i, digit in enumerate(str(number)):
        offset = .092 * (i - (len(str(number)) - 1) / 2)
        for letter in active[int(digit)]:
            u, v, vertical = segments[ord(letter) - ord("a")]
            centre = at + (offset + .034 * u) * right + .029 * v * up
            along, across = (up, -right) if vertical else (right, up)
            length = .028 if vertical else .031
            faces.append(list(range(len(verts), len(verts) + 6)))
            for dx, dy in ((-1, 0), (-.77, -1), (.77, -1), (1, 0), (.77, 1), (-.77, 1)):
                verts.append(centre + length * dx * along + .007 * dy * across)
    return dict(kind="mesh", name=name, verts=np.round(verts, 6).tolist(), faces=faces, mat=mat, role="field")


def stations(teams):
    """teams: blue and red, each in the order of y (the station farthest from the camera first)."""
    o = []
    for al in ("blue", "red"):
        m = (lambda x: L - x) if al == "red" else (lambda x: x)
        s = 1 if al == "blue" else -1
        n = np.array([1., 0, 0]) * s
        led = f"{al}_led"
        for i, (team, st) in enumerate(zip(teams[al], STATIONS)):
            y0, y1 = st["sheet"]
            c = (y0 + y1) / 2
            # a stack stands to the left of its number, seen from the field; at the blue end left is smaller y
            sy, ny = (st["stack"], st["number"]) if al == "red" else ((2.10, 2.62), (3.93, 4.455), (7.26, 7.81))[i]
            o.append(dict(kind="quad", name=f"{al}_sheet{i}", corners=[[m(-.002), y, z] for y, z in ((y0, .95), (y1, .95), (y1, 1.95), (y0, 1.95))], mat="station_clear", role="field"))
            # Clear shield in front of punched aluminium. Keep the pattern on the
            # backing so a moving reflection sweeps across stationary highlights.
            for mat, x in (("station_cover", .005), (f"{al}_metal", -.001)):
                q = [[m(x), y, z] for y, z in ((y0 + .012, .91), (y1 - .012, .91), (y1 - .012, .01), (y0 + .012, .01))]
                o.append(dict(kind="quad", name=f"{al}_{mat}{i}", corners=q, mat=mat, role="field"))
            for side, x in ((1, .045), (-1, -.055)):
                o.append(station_number(f"{al}_number{i}_{side}", team, [m(x), ny, 1.852], n * side, led))
            o.append(dict(kind="box", name=f"{al}_display{i}", loc=[m(-.005), ny, 1.852], size=[.085, .56, .17], mat="black", role="field"))
            for k, z in enumerate((1.775, 1.835, 1.895)):
                o.append(dict(kind="box", name=f"{al}_stack{i}_{k}", loc=[m(-.02), sy, z], size=[.055, .055, .042], mat=led if k else "lamp_yellow", role="field"))
            for d in (-.45, .32):
                o += [dict(kind="box", name=f"{al}_laptop{i}{d}", loc=[m(-.24), c + d, .885], size=[.24, .34, .02], mat="laptop", role="field"),
                      dict(kind="box", name=f"{al}_lid{i}{d}", loc=[m(-.13), c + d, 1.0], size=[.015, .34, .22], mat="laptop", role="field")]
            for j, dy in enumerate((-.64, -.18, .52)):
                o.append(dict(kind="box", name=f"{al}_tie{i}_{j}", loc=[m(.003), c + dy, .88], size=[.022, .018, .055], mat="board_black", role="field"))
            o.append(dict(kind="box", name=f"{al}_shelf{i}", loc=[m(-.18), c, .862], size=[.32, y1 - y0 - .06, .02], mat="rail_alu", role="field"))
        # Thin indicator on the speaker mouth, visible almost edge-on.
        o.append(dict(kind="box", name=f"{al}_lip", loc=[m(.413), CY + 1.441, 2.31],
                      size=[.012, 1.044, .008], mat=f"status_{al}", role="field"))
        ty = 4.296 if al == "red" else 3.397
        for side, x in ((1, .045), (-1, -.055)):
            o.append(text(f"{al}_timer_{side}", "00:00", .125, [m(x), ty, 1.852], n * side, "timer_led"))
        o.append(dict(kind="box", name=f"{al}_timer_box", loc=[m(-.005), ty, 1.852], size=[.085, .56, .17], mat="black", role="field"))
    return o


def carpet_map(path, seed=2024, scale=170):
    """Linear reflectance: nap at four scales and the many black scuffs of a whole weekend, thickest round the stages."""
    rng = np.random.default_rng(seed)
    w, h = round(CARPET[0] * scale), round(CARPET[1] * scale)
    grain = np.ones((h, w), "f")

    def noise(span, across):
        s = rng.standard_normal((max(2, round(CARPET[1] / across)), max(2, round(CARPET[0] / span))), dtype=np.float32)
        return cv2.resize(s, (w, h), interpolation=cv2.INTER_CUBIC)
    for amp, size in ((.036, (.9, .6)), (.044, (.16, .09)), (.084, (.03, .022)), (.205, (.012, .006))):
        grain += amp * noise(*size)
    marks = np.zeros((h, w), "f")
    lanes = [((3.6, 3.4), 1.6), ((L - 3.6, 3.4), 1.6), ((CX, CY), 2.4), ((5.0, 6.3), 1.2), ((L - 5.0, 6.3), 1.2), ((1.9, 2.2), 1.0), ((L - 1.9, 2.2), 1.0), ((2.2, 5.6), 1.0), ((L - 2.2, 5.6), 1.0)]
    for i in range(4650):
        if i % 3 == 0:
            x, y = rng.uniform(.3, L - .3), rng.uniform(.3, W - .3)
        else:
            (cx, cy), r = lanes[int(rng.integers(len(lanes)))]
            q, d = rng.uniform(0, 2 * np.pi), r * np.sqrt(rng.uniform(0, 1.6))
            x, y = cx + d * np.cos(q), cy + d * np.sin(q)
        a, n = rng.uniform(-np.pi, np.pi), min(1.3, rng.exponential(.30) + .06)
        t = np.linspace(-.5, .5, 13)
        hook = rng.normal(0, .45) * n * t * t
        for _ in range(int(rng.integers(1, 4))):
            off = hook + rng.uniform(-.02, .02)
            u = (x - CX + np.cos(a) * t * n - np.sin(a) * off) * scale + w / 2
            v = (CY - y - np.sin(a) * t * n - np.cos(a) * off) * scale + h / 2
            cv2.polylines(marks, [np.rint(np.c_[u, v]).astype(np.int32)], False, float(rng.uniform(-.65, -.07)), int(rng.choice([1, 1, 1, 1, 2])), cv2.LINE_AA)
    # Long, slightly curving return paths. Each tread has two shoulders,
    # separated rubber skips and a faint wider band of brushed pile.
    rubber = np.zeros_like(marks)
    for j in range(145):
        x = rng.uniform(2.5, L - 2.5)
        y = rng.choice([1.3, 3.9, 6.55, 7.4]) + rng.normal(0, .36)
        a = rng.normal(0, .19)
        length = rng.uniform(.8, 5.)
        if j % 4 == 0:
            x, y = rng.choice([2.3, L - 2.3]) + rng.normal(0, .62), rng.uniform(1.8, 6.3)
            a += rng.choice([.76, -.76, 1.5])
        t = np.linspace(-.5, .5, 55)
        bend = t * t * rng.normal(0, .38) * length
        for track in (-.27, .27):
            for offset, thickness, shade in ((0, 10, .055), (-.016, 1, .24), (.015, 1, .2), (0, 3, .12)):
                off = bend + track + offset + rng.normal(0, .002, len(t))
                u = (x - CX + np.cos(a) * length * t - np.sin(a) * off) * scale + w / 2
                v = (CY - y - np.sin(a) * length * t - np.cos(a) * off) * scale + h / 2
                pts = np.rint(np.c_[u, v]).astype(np.int32)
                for k in range(0, 51, 4):
                    pressure = float(rng.uniform(.3, 1.65) * shade)
                    cv2.polylines(rubber, [pts[k:k + 5]], False, -pressure, thickness)
    grain += cv2.GaussianBlur(marks, (0, 0), .48) + rubber
    # Brushed lanes and worn roll joins. The carpet is darker at the ends,
    # especially the narrow lane against the near dasher boards.
    x = (np.arange(w, dtype="f")[None, :] - w / 2) / scale + CX
    y = (h / 2 - np.arange(h, dtype="f")[:, None]) / scale + CY
    for seam in (1.85, 5.51):
        grain *= 1 - .55 * np.exp(-((y - seam) / .011)**2)
    # The cross-field lanes have a direction even where no individual
    # tread is resolved. Long scratches and pairs of sideways scrub marks.
    grain += .046 * noise(.32, .013) + .079 * noise(.042, .007)
    for y0 in (2.31, 5.99, 6.49, 6.94):
        grain *= 1 - .15 * np.exp(-((y - y0) / .047)**2)
    for j in range(66):
        x0 = rng.choice((3.3, CX, L - 3.3)) + rng.uniform(-1.65, 1.65)
        y0 = rng.uniform(2.2, 7.84)
        length = rng.uniform(.28, 1.76)
        p = np.linspace(0, 1, 34)
        along = x0 + length * p
        across = y0 + p * rng.normal(0, .31) + p * p * rng.normal(0, .15)
        for off in (0, .013, .023):
            coords = np.c_[(along - CX) * scale + w / 2, (CY - across - off) * scale + h / 2]
            pts = np.rint(coords).astype(np.int32)
            cv2.polylines(grain, [pts], False, float(rng.uniform(.17, .42)), 1)
    d = np.minimum(x, L - x)
    lane = .86 + .17 * np.exp(-((y - 4.) / 2.7)**2)
    lane *= 1 - .58 * np.clip((y - 5.33) / 2.1, 0, 1)
    grain *= 1 - .155 * np.exp(-((x - CX) / 2.25)**2)
    grain *= 1 - .36 * np.clip(1 - y / 2.51, 0, 1)
    grain *= 1 + .072 * np.exp(-((y - 3.6) / 1.24)**2)
    grain *= lane * (1 - .70 * np.exp(-(d / 1.76)**2))
    grain *= 1 - .044 * np.exp(-((x - 4.1) / 2.35)**2)

    base = np.array(MATERIALS["floor24"]["color"], "f")[None, None] * np.clip(grain, .09, 1.8)[:, :, None]
    enc = np.where(base < .0031308, 12.92 * base, 1.055 * np.maximum(base, 1e-6) ** (1 / 2.4) - .055)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.rint(255 * np.clip(enc[:, :, ::-1], 0, 1)).astype(np.uint8))
    return dict(image=path.name, size=[w, h], span=list(CARPET), centre=[CX, CY])


def floor():
    o = [dict(kind="box", name="hall_floor", loc=[CX, CY, -.06], size=[70, 70, .08], mat="concrete", role="venue"),
         dict(kind="box", name="edge_mat", loc=[CX, W + .657, -.012], size=[L + 1.5, .265, .02], mat="edge_mat", role="venue"),
         dict(kind="box", name="carpet", loc=[CX, CY, -.0065], size=[CARPET[0], CARPET[1], .011], mat="floor24", role="field")]
    for i, (x, y) in enumerate(floor_notes()):                                 # the little marks where a note starts
        a = "seam_tape" if abs(x - CX) > 1 else "tape_white"
        if a == "seam_tape":
            o.append(dict(kind="box", name=f"note_mark{i}", loc=[x, y, .0012], size=[.33, .05, .0016], mat=a, role="field"))
    return o


def extras():
    """The black wire fence beside each amp, yellow strips at the feet of the sources and rails, tread plates on the two gates."""
    o = []
    for al, m in (("red", lambda x: L - x), ("blue", lambda x: x)):
        q = [[m(x), W + .02, z] for x, z in ((.02, .50), (1.20, .50), (1.20, 1.02), (.02, 1.02))]
        o.append(dict(kind="quad", name=f"{al}_fence", corners=q, mat="fence_wire", role="field"))
        o.append(dict(kind="box", name=f"{al}_foot0", loc=[m(.60), W + .04, .055], size=[1.15, .03, .06], mat="yellow_strip", role="field"))
        a = np.arctan2(1.03, 1.77) if al == "blue" else -np.arctan2(1.03, 1.77)
        o.append(dict(kind="box", name=f"{al}_foot1", loc=[m(.88), .50, .055], size=[1.95, .025, .05], yaw=-a, mat="yellow_strip", role="field"))
        o.append(dict(kind="box", name=f"{al}_foot2", loc=[m(2.45), -.05, .05], size=[1.1, .025, .05], mat="yellow_strip", role="field"))
        x = m(4.62)
        o.append(dict(kind="quad", name=f"{al}_gate_plate", corners=[[x + d * .50, W + .10 + e, z] for d, e, z in ((1, 0, .359), (-1, 0, .359), (-1, .16, .06), (1, .16, .06))], mat=f"{al}_gate", role="field"))
        o.append(dict(kind="quad", name=f"{al}_gate_back", corners=[[x + d * .50, W + .095 + e, z] for d, e, z in ((-1, 0, .359), (1, 0, .359), (1, .16, .06), (-1, .16, .06))], mat="board_black", role="field"))
        for j, z in enumerate((.049, .363)):
            o.append(dict(kind="box", name=f"{al}_gate_edge{j}", loc=[x, W + .26 - .16 * j, z],
                          size=[1.01, .023, .016], mat="rail_alu", role="field"))
        for k, x in enumerate((9.24, 11.07, 12.91, 1.9 if al == "blue" else 99.)):    # yellow feet of the rail's posts, a low roof each
            if x > 90:
                continue
            x = m(L - x) if k < 3 else x
            for d in (-1, 1):
                q = [[x, W + .10, .075], [x, W + .42, .075], [x + d * .42, W + .50, .012], [x + d * .42, W + .10, .012]]
                o.append(dict(kind="quad", name=f"{al}_roof{k}{d}", corners=q if d > 0 else q[::-1], mat="foot_yellow", role="field"))
        o.append(dict(kind="box", name=f"{al}_hose", loc=[m(1.62), W + .53, .37], size=[.62, .035, .03], yaw=.12 if al == "red" else -.12, mat="pipe_white", role="field"))
    # Clamps on the top tube and access slots in the aluminium kick strip.
    for j, x in enumerate(np.arange(3.3, L - 3.1, .61)):
        o.append(dict(kind="box", name=f"slot_{j}", loc=[x, .026, .047], size=[.102, .012, .033], mat="board_black", role="field"))
        if j % 3 == 0 and abs(x - CX) > 1.85:
            o.append(dict(kind="box", name=f"clamp_{j}", loc=[x, W + .016, .515], size=[.112, .038, .016], mat="board_black", role="field"))
    return o


def scene(job_folder, teams):
    prints(job_folder / "surfaces")
    return floor() + write_tags(job_folder / "tags") + stations(teams) + signs() + stage_hardware() + speaker_prints() + extras()


# ------------------------------------------------------------------------------------------------ the note
def floor_notes():
    """Where the match's eleven notes start: three before each stage, five on the middle line."""
    a = [(x, CY + 57 * IN * i) for x in (114 * IN, L - 114 * IN) for i in range(3)]
    return a + [(CX, CY + 66 * IN * (i - 2)) for i in range(5)]


def note_mesh(n=40, m=12):
    """The foam ring, its axis up, its middle at the origin."""
    a, b = np.arange(n) * 2 * np.pi / n, np.arange(m) * 2 * np.pi / m
    v = [[(NOTE_R + NOTE_T * np.cos(q)) * np.cos(p), (NOTE_R + NOTE_T * np.cos(q)) * np.sin(p), NOTE_T * np.sin(q)] for p in a for q in b]
    f = [[i * m + j, ((i + 1) % n) * m + j, ((i + 1) % n) * m + (j + 1) % m, i * m + (j + 1) % m] for i in range(n) for j in range(m)]
    return np.round(v, 5).tolist(), f
