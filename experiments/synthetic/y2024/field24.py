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
import y2025.field25 as F25  # noqa: E402
from frc_vision_scout.seasons.y2024 import field as F  # noqa: E402

IN = .0254
L, W = F.FIELD_LENGTH, F.FIELD_WIDTH
CX, CY = L / 2, W / 2
NOTE_R, NOTE_T = 12 * IN / 2, 1 * IN                       # middle of the tube, its half thickness: 14 in outside, 10 in hole
CARPET = (22.56, 9.14)
quat, text = F25.quat, F25.text

MATERIALS = {
    **{k: F25.MATERIALS[k] for k in ("concrete", "edge_mat", "seam_tape", "diamond_plate", "hdpe_black", "fence_black",
                                     "tag_plate", "red_led", "blue_led", "timer_led", "laptop", "sign_white")},
    "floor24": dict(color=(0.150, 0.152, 0.140), rough=0.85),
    "rail_alu": dict(color=(0.80, 0.80, 0.82), rough=0.36, metallic=0.45, worn=dict(rough=.25, tone=.15)),
    "truss_alu": dict(color=(0.86, 0.86, 0.88), rough=0.34, metallic=0.40, worn=dict(rough=.25, tone=.12)),
    "chain": dict(color=(0.80, 0.80, 0.82), rough=0.3, metallic=0.6),
    "polycarb": dict(color=(0.55, 0.60, 0.68), rough=0.05, alpha=0.055),
    "station_clear": dict(color=(0.10, 0.10, 0.11), rough=0.05, alpha=0.10),
    "chute_red": dict(color=(0.30, 0.020, 0.030), rough=0.4),
    "chute_blue": dict(color=(0.020, 0.055, 0.42), rough=0.4),
    "tape_red": dict(color=(0.60, 0.07, 0.06), rough=0.5),
    "tape_blue": dict(color=(0.07, 0.15, 0.62), rough=0.5),
    "tape_white": dict(color=(0.70, 0.70, 0.70), rough=0.5),
    "sheet_alu": dict(color=(0.62, 0.62, 0.65), rough=0.40, metallic=0.7, worn=dict(rough=.3, tone=.25)),
    "base_plate": dict(color=(0.55, 0.55, 0.56), rough=0.45, metallic=0.3),
    "board_black": dict(color=(0.012, 0.012, 0.014), rough=0.30),
    "hood_white": dict(color=(0.74, 0.73, 0.70), rough=0.5),
    "panel_red": dict(color=(0.44, 0.028, 0.026), rough=0.30),
    "panel_blue": dict(color=(0.028, 0.065, 0.46), rough=0.30),
    "panel_white": dict(color=(0.78, 0.78, 0.77), rough=0.4),
    "pipe_white": dict(color=(0.75, 0.75, 0.77), rough=0.4),
    "sign_black": dict(color=(0.018, 0.022, 0.018), rough=0.45),
    "foot_yellow": dict(color=(0.78, 0.60, 0.03), rough=0.5),
    "yellow_strip": dict(color=(0.70, 0.55, 0.02), rough=0.5),
    "lamp_red": dict(color=(0.7, 0.03, 0.02), rough=0.3, emission=3.0),
    "lamp_blue": dict(color=(0.03, 0.12, 0.75), rough=0.3, emission=3.0),
    "lamp_yellow": dict(color=(0.60, 0.45, 0.03), rough=0.3),
    "note": dict(color=(0.86, 0.125, 0.022), rough=0.52),
    "fence_wire": dict(color=(0.02, 0.02, 0.022), rough=0.5, net=dict(cell=0.10, cord=0.006)),
    "print_sign": dict(color=(1, 1, 1), rough=0.45, person=dict(image="sign.png", gain=1.7)),
    "print_dial": dict(color=(1, 1, 1), rough=0.4, person=dict(image="dial.png", gain=1.0, cut=True)),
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
    """sign.png, dial.png and wing.png: drawn here, no artwork copied."""
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(4)
    im = Image.new("RGBA", (1024, 512), (16, 19, 17, 255))                    # the stage signs
    d = ImageDraw.Draw(im)
    green = (92, 222, 122)
    d.rectangle([0, 0, 1023, 511], outline=green, width=26)
    w = word("CRESCENDO", 150, (118, 236, 128))
    w = w.resize((760, int(w.height * 760 / w.width)), Image.LANCZOS)
    im.paste(w, (132, 215 - w.height // 2), w)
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
    turned = 120 + 88 * np.abs(np.cos(2 * t + .5)) ** 5 + 22 * np.cos(4 * t)
    disc = np.dstack([turned, turned, turned * 1.02, 255 * (np.hypot(xx, yy) < 1)]).clip(0, 255).astype(np.uint8)
    disc = Image.fromarray(disc, "RGBA")
    im.paste(disc, (int(c[0] - disc.width / 2), int(c[1] - disc.height / 2)), disc)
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
    for i, s in enumerate(("FIRST", "ROBOTICS", "COMPETITION")):
        d.text((256, 150 + 80 * i), s, font=f, fill=white, anchor="mm")
    d.line([(190, 105), (190, 40), (245, 25), (330, 45), (318, 95), (190, 95)], fill=white, width=9)
    d.ellipse([228, 40, 276, 88], outline=white, width=8)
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
            o.append(board(f"sign_{al}{i}", q, "print_sign"))
    return o


def speaker_prints():
    o = []
    for al, m in (("red", lambda x: x), ("blue", lambda x: L - x)):
        s = 1 if al == "red" else -1
        lo, hi = np.array([m(15.631), CY + 1.4415, .221]), np.array([m(16.539), CY + 1.4415, .947])      # the middle of the subwoofer's front
        d = (hi - lo) / np.linalg.norm(hi - lo)
        n = np.array([-s * d[2], 0, abs(d[0])])
        right = np.array([0, -s, 0.])                                          # to the right of somebody looking at the wall
        a, b = lo + n * .0035, lo + d * 1.166 + n * .0035
        o.append(board(f"dial_{al}", [b - right * .583, b + right * .583, a + right * .583, a - right * .583], "print_dial"))
        for side in (-1, 1):
            c = np.array([m(16.520), CY + 1.4415 + side * .845, 2.125])
            u = np.array([0, 0, 1.])
            o.append(board(f"wing_{al}{side}", [c - right * .20 + u * .15, c + right * .20 + u * .15, c + right * .20 - u * .15, c - right * .20 - u * .15], "print_wing"))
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
            for side, x in ((1, -.0005), (-1, -.012)):
                q = [[m(x), y, z] for y, z in ((y0 + .02, .012), (y1 - .02, .012), (y1 - .02, .905), (y0 + .02, .905))]
                o.append(dict(kind="quad", name=f"{al}_plate{i}_{side}", corners=q if (side > 0) == (al == "blue") else [q[1], q[0], q[3], q[2]], image="plate.png", role="field"))
            for side, x in ((1, .045), (-1, -.055)):
                o.append(text(f"{al}_number{i}_{side}", team, .125, [m(x), ny, 1.852], n * side, led))
            o.append(dict(kind="box", name=f"{al}_display{i}", loc=[m(-.005), ny, 1.852], size=[.085, .56, .17], mat="black", role="field"))
            for k, z in enumerate((1.775, 1.835, 1.895)):
                o.append(dict(kind="box", name=f"{al}_stack{i}_{k}", loc=[m(-.02), sy, z], size=[.055, .055, .042], mat=led if k else "lamp_yellow", role="field"))
            for d in (-.45, .32):
                o += [dict(kind="box", name=f"{al}_laptop{i}{d}", loc=[m(-.24), c + d, .885], size=[.24, .34, .02], mat="laptop", role="field"),
                      dict(kind="box", name=f"{al}_lid{i}{d}", loc=[m(-.13), c + d, 1.0], size=[.015, .34, .22], mat="laptop", role="field")]
            o.append(dict(kind="box", name=f"{al}_shelf{i}", loc=[m(-.18), c, .862], size=[.32, y1 - y0 - .06, .02], mat="rail_alu", role="field"))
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
    for amp, size in ((.05, (.9, .6)), (.05, (.16, .09)), (.06, (.03, .025)), (.09, (.012, .006))):
        grain += amp * noise(*size)
    marks = np.zeros((h, w), "f")
    lanes = [((3.6, 3.4), 1.6), ((L - 3.6, 3.4), 1.6), ((CX, CY), 2.4), ((5.0, 6.3), 1.2), ((L - 5.0, 6.3), 1.2), ((1.9, 2.2), 1.0), ((L - 1.9, 2.2), 1.0), ((2.2, 5.6), 1.0), ((L - 2.2, 5.6), 1.0)]
    for i in range(9000):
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
            cv2.polylines(marks, [np.rint(np.c_[u, v]).astype(np.int32)], False, float(rng.uniform(-.55, -.06)), int(rng.choice([1, 1, 1, 1, 2])), cv2.LINE_AA)
    grain += cv2.GaussianBlur(marks, (0, 0), .9)
    base = np.array(MATERIALS["floor24"]["color"], "f")[None, None] * np.clip(grain, .22, 1.8)[:, :, None]
    enc = np.where(base < .0031308, 12.92 * base, 1.055 * np.maximum(base, 1e-6) ** (1 / 2.4) - .055)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.rint(255 * np.clip(enc[:, :, ::-1], 0, 1)).astype(np.uint8))
    return dict(image=path.name, size=[w, h], span=list(CARPET), centre=[CX, CY])


def floor():
    o = [dict(kind="box", name="hall_floor", loc=[CX, CY, -.06], size=[70, 70, .08], mat="concrete", role="venue"),
         dict(kind="box", name="edge_mat", loc=[CX, W + .80, -.012], size=[L + 1.5, .55, .02], mat="edge_mat", role="venue"),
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
        x = m(4.03)
        o.append(dict(kind="quad", name=f"{al}_gate_plate", corners=[[x + d * .56, W + .10 + e, z] for d, e, z in ((1, 0, .50), (-1, 0, .50), (-1, .16, .06), (1, .16, .06))], image="gate.png", role="field"))
        o.append(dict(kind="quad", name=f"{al}_gate_back", corners=[[x + d * .56, W + .095 + e, z] for d, e, z in ((-1, 0, .50), (1, 0, .50), (1, .16, .06), (-1, .16, .06))], mat="board_black", role="field"))
        for k, x in enumerate((9.24, 11.07, 12.91, 1.9 if al == "blue" else 99.)):    # yellow feet of the rail's posts, a low roof each
            if x > 90:
                continue
            x = m(L - x) if k < 3 else x
            for d in (-1, 1):
                q = [[x, W + .10, .075], [x, W + .42, .075], [x + d * .42, W + .50, .012], [x + d * .42, W + .10, .012]]
                o.append(dict(kind="quad", name=f"{al}_roof{k}{d}", corners=q if d > 0 else q[::-1], mat="foot_yellow", role="field"))
        o.append(dict(kind="box", name=f"{al}_hose", loc=[m(1.62), W + .53, .37], size=[.62, .035, .03], yaw=.12 if al == "red" else -.12, mat="pipe_white", role="field"))
    return o


def scene(job_folder, teams):
    prints(job_folder / "surfaces")
    return floor() + write_tags(job_folder / "tags") + stations(teams) + signs() + speaker_prints() + extras()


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
