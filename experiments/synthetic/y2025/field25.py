"""The 2025 field (REEFSCAPE) as the renderer's still objects: what the CAD does not have. WPILib blue-origin metres, z up.

The structure comes from FIRST's CAD (cad25.py). Here: carpet, tags, driver station sheets and displays, the prints on the
barge, game piece shapes, where every piece can sit, and the surfaces. Sizes are from the 2025 game manual and FIRST's field
drawings; colours were set by Claude against the broadcast of the 2025 Ontario provincial final.
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(ROOT / "src")]
import field_model as FM  # noqa: E402
from frc_vision_scout.seasons.y2025 import field as F  # noqa: E402

IN = .0254
L, W = F.FIELD_LENGTH, F.FIELD_WIDTH
CX, CY = L / 2, W / 2
REEF = dict(blue=np.array(F.REEF_BLUE), red=np.array(F.REEF_RED))
CORAL_L, CORAL_R, CORAL_HOLE = 11.875 * IN, 4.5 * IN / 2, 4.0 * IN / 2
ALGAE_R = 16.25 * IN / 2
CARPET = (22.56, 9.14)                                     # two 12 ft rolls and what lies beyond the rails
TIP_R, TIP_SIDE = .781, .164                               # the reef's pipe ends: from its axis, to either side of a face's middle
LEVELS = {2: (.792, 35.), 3: (1.195, 35.), 4: (1.827, 90.)}  # height of the pipe's end, its rise

MATERIALS = {
    "floor25": dict(color=(0.128, 0.130, 0.126), rough=0.85),
    "concrete": dict(color=(0.42, 0.41, 0.41), rough=0.30, carpet=True, grain=2.1, pile=0.08, depth=0.002),
    "edge_mat": dict(color=(0.05, 0.05, 0.055), rough=0.8),
    "seam_tape": dict(color=(0.028, 0.027, 0.032), rough=0.6),
    "tape_red": dict(color=(0.70, 0.075, 0.06), rough=0.5),
    "tape_blue": dict(color=(0.045, 0.16, 0.72), rough=0.5),
    "rail_alu": dict(color=(0.60, 0.60, 0.64), rough=0.36, metallic=0.75, worn=dict(rough=.3, tone=.3)),
    "truss_alu": dict(color=(0.66, 0.66, 0.69), rough=0.33, metallic=0.8),
    "diamond_plate": dict(color=(0.72, 0.72, 0.74), rough=0.42, metallic=0.45, tread=dict(pitch=0.034, relief=0.0025, strength=0.8, edge=0)),
    "hdpe_black": dict(color=(0.014, 0.014, 0.016), rough=0.38),
    "fence_black": dict(color=(0.012, 0.012, 0.014), rough=0.5),
    "reef_purple": dict(color=(0.30, 0.065, 0.40), rough=0.33),
    "reef_red": dict(color=(0.34, 0.012, 0.012), rough=0.3),
    "reef_blue": dict(color=(0.008, 0.04, 0.27), rough=0.3),
    "rib_red": dict(color=(0.80, 0.05, 0.04), rough=0.4),
    "rib_blue": dict(color=(0.03, 0.12, 0.70), rough=0.4),
    "cage_red": dict(color=(0.72, 0.045, 0.03), rough=0.3),
    "cage_blue": dict(color=(0.02, 0.075, 0.62), rough=0.3),
    "chain": dict(color=(0.62, 0.62, 0.64), rough=0.3, metallic=0.9),
    "polycarb": dict(color=(0.70, 0.73, 0.80), rough=0.07, alpha=0.11),
    "tag_plate": dict(color=(0.80, 0.80, 0.80), rough=0.5),
    "reef_clear": dict(color=(0.75, 0.78, 0.84), rough=0.05, alpha=0.03),
    "station_clear": dict(color=(0.75, 0.79, 0.85), rough=0.05, alpha=0.09),
    "barge_clear": dict(color=(0.78, 0.82, 0.90), rough=0.06, alpha=0.05),
    "barge_red": dict(color=(1.0, 0.20, 0.15), rough=0.5, emission=26.0),
    "barge_blue": dict(color=(0.20, 0.38, 1.0), rough=0.5, emission=30.0),
    "barge_face": dict(color=(0.55, 0.80, 0.95), rough=0.5, emission=13.0),
    "barge_wave": dict(color=(0.16, 0.52, 1.0), rough=0.5, emission=13.0),
    "barge_back": dict(color=(0.05, 0.05, 0.06), rough=0.6),
    "barge_vinyl": dict(color=(0.20, 0.45, 0.58), rough=0.5, emission=3.0),
    "barge_vinyl_dark": dict(color=(0.03, 0.14, 0.26), rough=0.5),
    "barge_ink": dict(color=(0.006, 0.012, 0.03), rough=0.5),
    "barge_net": dict(color=(0.55, 0.57, 0.62), rough=0.8, net=dict(cell=0.05, cord=0.0022)),
    "net_tie": dict(color=(0.85, 0.85, 0.85), rough=0.6),
    "coral": dict(color=(0.83, 0.81, 0.77), rough=0.42),
    "coral_in": dict(color=(0.62, 0.50, 0.40), rough=0.6),
    "algae": dict(color=(0.07, 0.43, 0.25), rough=0.55, person=dict(image="algae.png", gain=1.0)),
    "sign_white": dict(color=(0.74, 0.74, 0.76), rough=0.5),
    "red_led": dict(color=(1.0, 0.025, 0.015), rough=0.5, emission=95.0),
    "blue_led": dict(color=(0.10, 0.50, 1.0), rough=0.5, emission=110.0),
    "timer_led": dict(color=(0.85, 0.92, 1.0), rough=0.5, emission=80.0),
    "laptop": dict(color=(0.03, 0.03, 0.035), rough=0.4),
}


def mirror(p):
    """Blue to red: the 2025 field is the same turned half way round."""
    q = np.array(p, float)
    q[..., 0], q[..., 1] = L - q[..., 0], W - q[..., 1]
    return q


def tag_quad(tag, out=.004):
    """Corners tl, tr, br, bl of a tag's print (8 cells and a white border), seen from its front, and the corners of its plate."""
    x, y, z, yaw, *pitch = F.TAGS[tag]
    a, b = np.radians(yaw), np.radians(pitch[0] if pitch else 0)
    n = np.array([np.cos(a) * np.cos(b), np.sin(a) * np.cos(b), -np.sin(b)])       # the barge's tags look down
    right = np.array([-np.sin(a), np.cos(a), 0])
    up = np.cross(n, right)
    s, c = F.TAG_SIZE * 10 / 16, np.array([x, y, z]) + n * out
    p, k = 10.6 * IN / 2, .84
    plate = [(c - n * .002 + i * p * right + j * p * up).tolist() for i, j in ((-k, -1), (k, -1), (1, -k), (1, k), (k, 1), (-k, 1), (-1, k), (-1, -k))]
    return [(c + i * s * right + j * s * up).tolist() for i, j in ((-1, 1), (1, 1), (1, -1), (-1, -1))], plate


def write_tags(folder):
    """The printed tags stand half a turn round against OpenCV's own pictures (seen in the broadcast)."""
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for t in F.TAGS:
        name = FM.write_tag_png(t, folder)
        img = cv2.imread(str(folder / name))
        cv2.imwrite(str(folder / name), img[::-1, ::-1])
        q, plate = tag_quad(t)
        out += [dict(kind="mesh", name=f"tag{t}_panel", verts=np.round(plate, 5).tolist(), faces=[list(range(8))], mat="tag_plate", role="field"),
                dict(kind="quad", name=f"tag{t}", corners=q, image=name, role="field", idkey="tag")]
    return out


def carpet_map(path, seed=2025, scale=170):
    """Linear reflectance of the two rolls: nap at four scales, wheel marks, worn lanes between reef and stations."""
    rng = np.random.default_rng(seed)
    w, h = round(CARPET[0] * scale), round(CARPET[1] * scale)
    grain = np.ones((h, w), "f")

    def noise(span, across):
        s = rng.standard_normal((max(2, round(CARPET[1] / across)), max(2, round(CARPET[0] / span))), dtype=np.float32)
        return cv2.resize(s, (w, h), interpolation=cv2.INTER_CUBIC)
    for amp, size in ((.045, (.9, .6)), (.045, (.16, .09)), (.035, (.03, .025)), (.05, (.012, .006))):
        grain += amp * noise(*size)
    marks = np.zeros((h, w), "f")
    lanes = [(REEF[a], 1.45) for a in REEF] + [((1.9, 1.5), .9), ((1.9, W - 1.5), .9), ((L - 1.9, 1.5), .9), ((L - 1.9, W - 1.5), .9), ((CX, CY), 2.0)]
    for i in range(900):
        (cx, cy), r = lanes[int(rng.integers(len(lanes)))]
        if i % 4 == 0:
            x, y = rng.uniform(.3, L - .3), rng.uniform(.3, W - .3)
        else:
            q = rng.uniform(0, 2 * np.pi)
            d = r + rng.normal(0, .35)
            x, y = cx + d * np.cos(q), cy + d * np.sin(q)
        a, n = rng.uniform(-np.pi, np.pi), min(1.1, rng.exponential(.28) + .04)
        t = np.linspace(-.5, .5, 13)
        hook = rng.normal(0, .5) * n * t * t
        for k in range(int(rng.integers(1, 5))):
            off = hook + rng.uniform(-.02, .02)
            u = (x - CX + np.cos(a) * t * n - np.sin(a) * off) * scale + w / 2
            v = (CY - y - np.sin(a) * t * n - np.cos(a) * off) * scale + h / 2
            cv2.polylines(marks, [np.rint(np.c_[u, v]).astype(np.int32)], False, float(rng.uniform(-.24, .06)), int(rng.integers(1, 4)), cv2.LINE_AA)
    grain += cv2.GaussianBlur(marks, (0, 0), 1.0) * 1.2
    base = np.array(MATERIALS["floor25"]["color"], "f")[None, None] * np.clip(grain, .35, 1.8)[:, :, None]
    enc = np.where(base < .0031308, 12.92 * base, 1.055 * np.maximum(base, 1e-6) ** (1 / 2.4) - .055)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.rint(255 * np.clip(enc[:, :, ::-1], 0, 1)).astype(np.uint8))
    return dict(image=path.name, size=[w, h], span=list(CARPET), centre=[CX, CY])


def plate_map(path, w=1536, h=752):
    """Bright tread plate, 1.82 x 0.89 m: rows of small raised diamonds that catch the light, turned in alternate directions."""
    rng = np.random.default_rng(9)
    yy, xx = np.mgrid[0:h, 0:w].astype("f")
    p = 44.
    a, b = (xx + yy) / p, (xx - yy) / p
    u, v = (a % 1) - .5, (b % 1) - .5
    turn = (np.floor(a) + np.floor(b)) % 2 > 0
    s, t = np.where(turn, u + v, u - v), np.where(turn, u - v, u + v)
    lug = np.exp(-(s / .16) ** 2 - (t / .52) ** 2)
    broad = cv2.resize(rng.normal(0, 1, (5, 9)).astype("f"), (w, h), interpolation=cv2.INTER_CUBIC)
    img = 158 + 9 * broad + 105 * lug * (1 + .25 * broad) - 46 * np.exp(-((s - .26) / .13) ** 2 - (t / .5) ** 2) + rng.normal(0, 3, (h, w))
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.clip(img[..., None] * np.array([1.03, .99, 1.]), 0, 255).astype(np.uint8))


def algae_map(path):
    """The ball's skin on a longitude and latitude picture: teal rubber, a fine pattern, FIRST printed twice."""
    from PIL import Image, ImageDraw, ImageFont
    w, h = 1024, 512
    rng = np.random.default_rng(5)
    base = np.empty((h, w, 3), "f")
    base[:] = (104, 190, 158)
    yy, xx = np.mgrid[0:h, 0:w]
    base *= (1 + .035 * np.sin(xx * .55 + yy * .3) * np.sin(yy * .55) + .02 * rng.standard_normal((h, w)))[:, :, None]
    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold Italic.ttf", 62)
    except OSError:
        f = ImageFont.load_default()
    ink = (8, 60, 58)
    for cx in (256, 768):
        d.text((cx, 292), "FIRST", font=f, fill=ink, anchor="mm")
        d.polygon([(cx - 60, 246), (cx - 34, 194), (cx - 8, 246)], outline=ink, width=9)       # triangle, circle and square
        d.ellipse([cx - 26, 200, cx + 26, 246], outline=ink, width=9)
        d.polygon([(cx + 6, 206), (cx + 50, 198), (cx + 58, 242), (cx + 14, 250)], outline=ink, width=9)
        d.text((cx + 150, 330), "Baden", font=f.font_variant(size=22) if hasattr(f, "font_variant") else f, fill=ink, anchor="mm")
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)


# ------------------------------------------------------------------------------------------------ shapes
def tube_mesh(n=24, bevel=.004):
    """The coral: a PVC pipe along x, its middle at the origin. (verts, faces, surface per face)."""
    a = np.arange(n) * 2 * np.pi / n
    rings = [(-CORAL_L / 2, CORAL_HOLE), (-CORAL_L / 2, CORAL_R - bevel), (-CORAL_L / 2 + bevel, CORAL_R), (CORAL_L / 2 - bevel, CORAL_R),
             (CORAL_L / 2, CORAL_R - bevel), (CORAL_L / 2, CORAL_HOLE)]
    v = np.vstack([np.c_[np.full(n, x), r * np.cos(a), r * np.sin(a)] for x, r in rings])
    f, m = [], []
    for i in range(6):
        for j in range(n):
            k, q = (i + 1) % 6, (j + 1) % n
            f.append([i * n + j, i * n + q, k * n + q, k * n + j])
            m.append(1 if i == 5 else 0)
    return np.round(v, 5).tolist(), f, m


def ball_mesh(seg=32, rings=16, r=ALGAE_R):
    v, f, uv = [], [], []
    for i in range(rings + 1):
        t = np.pi * i / rings
        for j in range(seg + 1):
            p = 2 * np.pi * j / seg
            v.append([r * np.sin(t) * np.cos(p), r * np.sin(t) * np.sin(p), r * np.cos(t)])
    n = seg + 1
    for i in range(rings):
        for j in range(seg):
            q = [i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1]
            c = [(j / seg, 1 - i / rings), (j / seg, 1 - (i + 1) / rings), ((j + 1) / seg, 1 - (i + 1) / rings), ((j + 1) / seg, 1 - i / rings)]
            keep = [0, 1, 2] if i == 0 else [0, 1, 3] if i == rings - 1 else [0, 1, 2, 3]
            f.append([q[k] for k in keep])
            uv += [w for k in keep for w in c[k]]
    return np.round(v, 5).tolist(), f, np.round(uv, 4).tolist()


def chain_mesh(length, r=.0045, wide=.013, pitch=.030):
    """Links hanging down from the origin: each an eight-sided loop of round bar, every other one turned."""
    V, F = [], []
    n = int(length / pitch)
    for i in range(n):
        z = -pitch * (i + .5)
        loop = [(wide * np.cos(q), z + (pitch * .62) * np.sin(q)) for q in np.arange(8) * np.pi / 4]
        ring = []
        for k, (a, b) in enumerate(loop):
            out = np.array([a, b - z]) / np.hypot(a, b - z)
            for s in range(4):
                c, t = r * np.cos(s * np.pi / 2), r * np.sin(s * np.pi / 2)
                p = [a + out[0] * c, t, b + out[1] * c]
                ring.append(p if i % 2 else [p[1], p[0], p[2]])
        o = len(V)
        V += ring
        F += [[o + k * 4 + s, o + ((k + 1) % 8) * 4 + s, o + ((k + 1) % 8) * 4 + (s + 1) % 4, o + k * 4 + (s + 1) % 4] for k in range(8) for s in range(4)]
    return V, F


GLYPH = {  # strokes on a 0..1 by 0..1 box; E is three bars, as the game's lettering has it
    "R": [[(0, 0), (0, 1), (.75, 1), (.95, .85), (.95, .6), (.75, .45), (.1, .45)], [(.5, .45), (1, 0)]],
    "E": [[(0, 1), (.9, 1)], [(0, .5), (.9, .5)], [(0, 0), (.9, 0)]],
    "F": [[(0, 0), (0, 1), (.9, 1)], [(0, .5), (.75, .5)]],
    "S": [[(.95, .95), (.2, 1), (0, .8), (.1, .58), (.85, .45), (1, .2), (.8, 0), (0, .04)]],
    "C": [[(1, .9), (.7, 1), (.2, 1), (0, .75), (0, .25), (.2, 0), (.7, 0), (1, .1)]],
    "A": [[(0, 0), (.5, 1), (1, 0)], [(.2, .32), (.8, .32)]],
    "P": [[(0, 0), (0, 1), (.8, 1), (1, .85), (1, .58), (.8, .42), (.05, .42)]],
}


def lettering(name, word, height, centre, right, normal, mat, weight=.17, wide=.72, gap=.22):
    """A word drawn with flat strokes, standing clear of what it is printed on."""
    c, r, n = (np.asarray(q, float) for q in (centre, right, normal))
    up = np.array([0, 0, 1.])
    V, Fc = [], []
    step = height * (wide + gap)
    x0 = -(step * len(word) - height * gap) / 2
    for i, ch in enumerate(word):
        for line in GLYPH[ch]:
            P = np.array([(x0 + i * step + a * wide * height, (b - .5) * height) for a, b in line])
            for a, b in zip(P[:-1], P[1:]):
                d = (b - a) / np.linalg.norm(b - a)
                s = np.array([-d[1], d[0]]) * weight * height / 2
                a, b = a - d * weight * height * .25, b + d * weight * height * .25
                k = len(V)
                V += [(c + r * q[0] + up * q[1] + n * .002).round(5).tolist() for q in (a - s, b - s, b + s, a + s)]
                Fc.append([k, k + 1, k + 2, k + 3])
    return dict(kind="mesh", name=name, verts=V, faces=Fc, mat=mat, role="field")


def text(name, body, height, at, normal, mat):
    n = np.asarray(normal, float)
    M = np.eye(4)
    M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = np.cross([0, 0, 1.], n), [0, 0, 1], n, at
    return dict(kind="text", name=name, body=body, height=height, matrix=np.round(M, 5).tolist(), mat=mat, role="field")


# ------------------------------------------------------------------------------------------------ scenery that belongs to the field
def stations(teams):
    """Clear sheets, team numbers, stack lamps, timers and laptops of both alliance walls. teams: blue and red, each from the
    station nearest y = 0 (blue) or y = W (red), which is station 1 seen from the drivers' right."""
    o = []
    for al in ("blue", "red"):
        put = (lambda x, y, z: [x, y, z]) if al == "blue" else (lambda x, y, z: [L - x, W - y, z])
        n = np.array([1., 0, 0]) * (1 if al == "blue" else -1)
        led = f"{al}_led"
        for i, team in enumerate(teams[al]):
            c = CY + (i - 1) * 1.827
            y0, y1 = c - .89, c + .89
            q = [put(-.03, y0, .95), put(-.03, y1, .95), put(-.03, y1, 1.93), put(-.03, y0, 1.93)]
            o.append(dict(kind="quad", name=f"{al}_sheet{i}", corners=q, mat="station_clear", role="field"))
            for side, x in ((1, .012), (-1, -.012)):                                # the diamond plate under the glass, both faces
                q = [put(x, y, z) for y, z in ((c - .912, .012), (c + .912, .012), (c + .912, .905), (c - .912, .905))]
                o.append(dict(kind="quad", name=f"{al}_plate{i}_{side}", corners=q if side > 0 else [q[1], q[0], q[3], q[2]], image="plate.png", role="field"))
            for side, x in ((1, .032), (-1, -.075)):
                o.append(text(f"{al}_number{i}_{side}", team, .122, put(x, c + .49, 1.905), n * side, led))
            o.append(dict(kind="box", name=f"{al}_display{i}", loc=put(-.02, c + .49, 1.905), size=[.085, .60, .16], mat="black", role="field"))
            for k, z in enumerate((1.99, 2.045)):
                o.append(dict(kind="box", name=f"{al}_stack{i}_{k}", loc=put(-.02, c - .12, z), size=[.05, .05, .035], mat=led, role="field"))
            for s in (-.45, .32):
                o += [dict(kind="box", name=f"{al}_laptop{i}{s}", loc=put(-.24, c + s, .885), size=[.24, .34, .02], mat="laptop", role="field"),
                      dict(kind="box", name=f"{al}_lid{i}{s}", loc=put(-.13, c + s, 1.0), size=[.015, .34, .22], mat="laptop", role="field")]
        for side, x in ((1, .032), (-1, -.075)):
            o.append(text(f"{al}_timer_{side}", "00:00", .115, put(x, CY - .43, 1.905), n * side, "timer_led"))
        o.append(dict(kind="box", name=f"{al}_timer_box", loc=put(-.02, CY - .43, 1.905), size=[.085, .60, .16], mat="black", role="field"))
    return o


def barge_prints():
    o = [dict(kind="box", name=f"barge_back{k}", loc=[CX, y, 1.902], size=[1.0, 3.62, .006], mat="barge_back", role="field") for k, y in enumerate((2.03, 6.02))] + \
        [dict(kind="box", name=f"barge_rail{i}{k}", loc=[CX + x, y, 2.224], size=[.028, 3.73, .028], mat="truss_alu", role="field")
         for i, x in enumerate((-.511, .511)) for k, y in enumerate((2.01, 6.04))]
    for y, s in ((7.912, 1), (.138, -1)):                          # the two ends, facing out
        r = np.array([-s, 0, 0.])
        o.append(lettering(f"end_word{s}", "REEFSCAPE", .092, (CX, y + s * .012, 2.165), r, (0, s, 0), "barge_ink"))
        xs = np.linspace(-.50, .50, 21)
        top = [1.985 + .035 * np.sin(x * 5.2 + .6) for x in xs]
        low = [1.885 + .24 * max(0, (abs(x) / .56) - .42) ** 1.6 * 1.6 for x in xs]
        V = [[CX + r[0] * x, y + s * .008, z] for x, z in zip(xs, top)] + [[CX + r[0] * x, y + s * .008, min(z, t - .002)] for x, z, t in zip(xs, low, top)]
        o.append(dict(kind="mesh", name=f"end_wave{s}", verts=np.round(V, 4).tolist(), faces=[[i, 21 + i, 22 + i, 1 + i] for i in range(20)], mat="barge_wave", role="field"))
    for x, s in ((CX + .168, 1), (CX - .166, -1)):                 # the banner over the middle, both sides
        r = np.array([0, s, 0.])
        o.append(lettering(f"side_word{s}", "REEFSCAPE", .085, (x + s * .006, CY, 1.765), r, (s, 0, 0), "barge_ink"))
        xs = np.linspace(-.455, .455, 15)
        V = [[x + s * .004, CY + r[1] * q, 1.665 + .02 * np.sin(q * 9)] for q in xs] + [[x + s * .004, CY + r[1] * q, 1.585] for q in xs]
        o.append(dict(kind="mesh", name=f"side_wave{s}", verts=np.round(V, 4).tolist(), faces=[[i, 15 + i, 16 + i, 1 + i] for i in range(14)], mat="barge_vinyl_dark", role="field"))
    return o


def floor():
    o = [dict(kind="box", name="hall_floor", loc=[CX, CY, -.06], size=[70, 70, .08], mat="concrete", role="venue"),
         dict(kind="box", name="edge_mat", loc=[CX, W + .72, -.012], size=[L + 1.5, .55, .02], mat="edge_mat", role="venue"),
         dict(kind="box", name="carpet", loc=[CX, CY, -.0065], size=[CARPET[0], CARPET[1], .011], mat="floor25", role="field"),
         dict(kind="box", name="seam_middle", loc=[CX, CY, .0005], size=[L - 2.2, .095, .002], mat="seam_tape", role="field")]
    return o


def scene(tag_dir, teams):
    return floor() + write_tags(tag_dir) + stations(teams) + barge_prints()


# ------------------------------------------------------------------------------------------------ where pieces sit
def quat(axis_from, axis_to):
    a, b = np.asarray(axis_from, float), np.asarray(axis_to, float)
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    w = 1 + a @ b
    if w < 1e-8:
        return np.array([0, 0, 0, 1.])
    q = np.r_[w, np.cross(a, b)]
    return q / np.linalg.norm(q)


def node(al, n, level):
    """(place, axis) of a coral on branch n (0..11, A..L as FIRST names them, from the face that looks at the alliance's own wall)."""
    face, side = divmod(n, 2)
    own = np.pi if al == "blue" else 0.
    a = own + face * np.pi / 3                                       # A/B look at the alliance wall; then anticlockwise from above
    out, along = np.array([np.cos(a), np.sin(a), 0]), np.array([-np.sin(a), np.cos(a), 0])
    s = 1 if side == 1 else -1                                       # seen from outside, looking at the face: A is on the left
    z, rise = LEVELS[level]
    tip = np.r_[REEF[al], 0] + out * TIP_R + along * TIP_SIDE * s + [0, 0, z]
    if level == 4:
        t = np.radians(68)                                           # it hangs on the bend and leans outward
        ax = out * np.cos(t) + np.array([0, 0, 1.]) * np.sin(t)
        return tip + ax * .015 + out * .012, ax
    ax = out * np.cos(np.radians(rise)) + np.array([0, 0, 1.]) * np.sin(np.radians(rise))
    return tip - ax * .02 - np.cross(ax, along) * 0 - np.array([0, 0, .029]), ax


def reef_algae(al):
    """Six places between the branches, high and low in turn."""
    out = []
    own = np.pi if al == "blue" else 0.
    for face in range(6):
        a = own + face * np.pi / 3
        z = 1.313 if face % 2 == 0 else .909
        out.append(np.r_[REEF[al] + .679 * np.array([np.cos(a), np.sin(a)]), z])
    return out


def staged():
    """The three coral standing in front of each alliance wall, an algae on each: places on the floor."""
    return [np.array([x, y]) for x in (1.219, L - 1.219) for y in (2.197, CY, 5.855)]
