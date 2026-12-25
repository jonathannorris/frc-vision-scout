"""The screen layout of the 2025 Ontario provincial championship's broadcast, drawn over the simulated pictures.

Measured by Claude on frames of 2025oncmp_f1m1 (1920 x 1080): the field picture in rows 0-633, an end view of each reef below
it, a painted line between them, the score bar at the top and the event's name at the bottom. The coral drawings, bubbles and
lines are redrawn here. Logos, team icons and the two counter marks are small crops from one real frame when --marks points at
a local folder (never in the repository); without it they are left as plain boxes.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
FIELD_ROWS = (0, 634)
RED, DARK_RED, ROW_RED = (237, 28, 36), (128, 12, 16), (138, 8, 16)
BLUE, DARK_BLUE, ROW_BLUE = (0, 101, 179), (1, 61, 107), (2, 58, 104)
INK = (35, 31, 32)
ICONS = dict(red=(461, 566, 671), blue=(1217, 1323, 1429))               # left edges of the team icons, 30 px boxes at y 132
NUMBERS = dict(red=(528, 634, 739), blue=(1181, 1286, 1391))              # middles of the team numbers
MARKS = dict(first=(450, 15, 630, 60), game=(1290, 15, 1470, 60), coral_red=(15, 72, 60, 116), algae_red=(165, 72, 210, 116),
             algae_blue=(1710, 72, 1755, 116), coral_blue=(1860, 72, 1905, 116))


def font(size, heavy=True):
    try:
        return ImageFont.truetype("/System/Library/Fonts/HelveticaNeue.ttc", size, index=1 if heavy else 10)
    except OSError:
        from broadcast import FONTS
        for p in FONTS["bold" if heavy else "regular"]:
            if Path(p).exists():
                return ImageFont.truetype(p, size)
        return ImageFont.load_default()


def mark_boxes(teams):
    yield from MARKS.items()
    for al in ("red", "blue"):
        for t, x in zip(teams[al], ICONS[al], strict=True):
            yield f"icon_{t}", (x, 132, x + 30, 162)


def cut_marks(still, teams, out):
    """Small static marks from one real frame, for local use only."""
    out.mkdir(parents=True, exist_ok=True)
    pic = Image.open(still).convert("RGB")
    if pic.size != (W, H):
        raise ValueError("a 1920 x 1080 frame is needed")
    for name, box in mark_boxes(teams):
        pic.crop(box).save(out / f"{name}.png")
    (out / "index.json").write_text(json.dumps(dict(source=Path(still).name, teams=teams, note="small static marks of one real frame; local use only")))


def _fronds(d, base, seed, colour, dark, side):
    """The painted corals in the two lower corners of the field picture."""
    rng = np.random.default_rng(seed)
    bx, by = base
    if side == "red":                                                   # three wavy leaves
        for x0, x1, top, c in ((bx + 38, bx + 40, by - 112, dark), (bx + 22, bx + 8, by - 100, colour), (bx + 40, bx + 64, by - 98, colour)):
            t = np.linspace(0, 1, 40)
            mid = x0 + (x1 - x0) * t + 5 * np.sin(t * 9 + x0)
            wide = (5 + 7 * np.abs(np.sin(t * 7.5 + .4))) * np.clip((1 - t) * 6, 0, 1) * np.clip(t * 9 + .5, 0, 1)
            y = by + (top - by) * t
            d.polygon([*zip(mid - wide, y), *zip((mid + wide)[::-1], y[::-1])], fill=(*c, 250))
            d.line([*zip(mid, y)], fill=(*(dark if c == colour else colour), 255), width=2)
        return

    def branch(x, y, a, n, r):
        x1, y1 = x + n * np.cos(a), y - n * np.sin(a)
        d.line([(x, y), (x1, y1)], fill=(*colour, 250), width=round(2 * r))
        d.ellipse([x1 - r, y1 - r, x1 + r, y1 + r], fill=(*colour, 250))
        if n > 12:
            for da in (-.62, .1, .7):
                branch(x1, y1, a + da + rng.normal(0, .12), n * rng.uniform(.55, .72), max(2.4, r * .72))
    branch(bx, by, 1.75, 40, 8)
    branch(bx - 6, by - 6, 2.7, 34, 6)
    branch(bx + 8, by - 30, 1.2, 40, 7)


def _art():
    """Everything that never changes, as one RGBA picture at double size, brought down once."""
    S = 2
    big = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    shade = np.zeros((H, W, 4), np.float32)                              # colour that fades away from the painted lines and corners
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    k = np.clip((xx - 460) / 1000, 0, 1)
    hue = np.stack([np.interp(k, [0, .25, .5, .74, 1], c) for c in ((238, 205, 162, 105, 18), (45, 58, 73, 84, 100), (38, 85, 137, 163, 190))], -1)
    away = np.where(yy < 637, 637 - yy, (yy - 642) * .8)
    shade[..., :3] = hue * .55
    side = np.clip(np.abs(xx - 960) / 960, 0, 1)
    shade[..., 3] = np.clip(np.exp(-np.clip(away, 0, None) / (10 + 26 * side)) * (.25 + .5 * side), 0, .8)
    corner = np.exp(-(np.minimum(xx, W - 1 - xx) / 70)) * np.exp(-np.abs(yy - 700) / 260) * .30
    shade[..., 3] = np.maximum(shade[..., 3], corner)
    d = ImageDraw.Draw(big)
    rng = np.random.default_rng(11)

    def painted(p, q, wide, col):
        n = 90
        t = np.linspace(0, 1, n)
        P = np.array(p) + (np.array(q) - p) * t[:, None]
        nrm = np.array([-(q[1] - p[1]), q[0] - p[0]], float)
        nrm /= np.hypot(*nrm)
        rough = [np.convolve(rng.normal(0, 1, n + 8), np.ones(9) / 5, 'valid') for _ in range(2)]
        a, b = P + nrm * (wide / 2 + rough[0])[:, None], P - nrm * (wide / 2 + rough[1])[:, None]
        for i in range(n - 1):
            d.polygon([tuple(v * S) for v in (a[i], a[i + 1], b[i + 1], b[i])], fill=(*col((P[i] + P[i + 1]) / 2), 255))
    colour = lambda p: tuple(int(v) for v in hue[640, int(np.clip(p[0], 0, W - 1))])  # noqa: E731
    painted((0, 639), (W, 639), 9.5, colour)
    painted((961.5, 640), (961.5, 990), 10, lambda p: (161, 73, 137))
    small = big.resize((W, H), Image.LANCZOS)
    layer = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    e = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    q = ImageDraw.Draw(e)
    _fronds(q, (0, 628), 3, (226, 42, 38), (120, 14, 14), "red")
    _fronds(q, (1872, 626), 4, (18, 92, 158), (10, 50, 100), "blue")
    q.polygon([(1800, 650), (1815, 632), (1850, 628), (1868, 612), (1900, 606), (W, 604), (W, 650)], fill=(70, 100, 118, 235))
    q.polygon([(0, 650), (0, 628), (30, 626), (60, 636), (110, 634), (160, 638), (170, 650)], fill=(122, 70, 70, 235))
    # the cluster of little tubes over the event's name
    for x, y, r, top in ((925, 1020, 11, 1004), (947, 1020, 15, 976), (969, 1020, 9, 990), (984, 1020, 8, 1004), (1003, 1020, 11, 1000), (914, 1020, 9, 1010), (958, 1080, 10, 1062)):
        q.polygon([(x - r * .72, y), (x - r, top), (x + r, top), (x + r * .72, y)], fill=(222, 34, 44, 255))
        q.line([(x - r * .8, (y + top) / 2), (x + r * .8, (y + top) / 2 + 3)], fill=(45, 80, 170, 255), width=2)
        q.ellipse([x - r, top - r * .45, x + r, top + r * .45], fill=(52, 92, 184, 255))
        q.ellipse([x - r * .55, top - r * .24, x + r * .55, top + r * .24], fill=(26, 40, 92, 255))
    for i in range(34):                                                  # bubbles, thicker toward the corners
        left = i % 2 == 0
        off = rng.exponential(90) + 6
        x = off if left else W - off
        y = rng.uniform(655, 1070)
        r = rng.uniform(1.6, 5)
        c = (214, 34, 40) if left else (24, 90, 190)
        q.ellipse([x - r, y - r, x + r, y + r], fill=(*c, int(rng.uniform(120, 230))))
    for x, y, r, c in ((910, 970, 7, 1), (932, 1001 - 50, 5, 1), (886, 957, 3, 1), (928, 874, 4, 1), (1019, 975, 4, 0), (996, 870, 4, 0), (1025, 988, 3, 0), (976, 660, 6, 0), (952, 782, 5, 0),
                       (85, 620, 8, 0), (122, 599, 7, 0), (180, 648, 8, 0), (12, 491, 7, 0), (1800, 598, 8, 1), (1676, 628, 8, 1), (1808, 630, 6, 1)):
        q.ellipse([x - r, y - r, x + r, y + r], fill=(*((48, 118, 205) if c else (205, 40, 60)), 190))
    e = e.filter(ImageFilter.GaussianBlur(.6))
    return shade, np.asarray(small, np.float32), np.asarray(e, np.float32)


@functools.lru_cache(1)
def art():
    shade, *over = _art()
    keep = 1 - shade[..., 3:]
    add = shade[..., :3] * shade[..., 3:]
    for o in over:
        a = o[..., 3:] / 255
        keep, add = keep * (1 - a), add * (1 - a) + o[..., :3] * a
    return keep.astype(np.float32), add.astype(np.float32)


@functools.lru_cache(8)
def bar(state, marks):
    s = json.loads(state)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    box = lambda x0, y0, x1, y1, c: d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=(*c, 255))  # noqa: E731

    def mid(x, y, t, f, c=(255, 255, 255), narrow=1.):
        """Centred text, pressed sideways: the broadcast's letters are narrower than the ones at hand."""
        w = int(f.getlength(t)) + 12
        m = Image.new("L", (w * 2, 160), 0)
        ImageDraw.Draw(m).text((w, 80), t, font=f.font_variant(size=f.size * 2), fill=255, anchor="mm")
        m = m.resize((max(1, round(w * narrow)), 80), Image.LANCZOS)
        im.paste(Image.new("RGBA", m.size, (*c, 255)), (round(x - m.width / 2), round(y - 40)), m)
    box(630, 15, 1290, 60, INK)
    mid(960, 38, s["names"]["match"], font(24, False), narrow=.86)
    for al, x0, x1, sx, c, dark, row in (("red", 450, 780, 780, RED, DARK_RED, ROW_RED), ("blue", 1140, 1470, 1020, BLUE, DARK_BLUE, ROW_BLUE)):
        box(x0, 60, x1, 68, c)
        box(sx, 60, sx + 120, 127, c)
        box(x0, 68, x1, 127, dark)
        box(x0, 127, x1, 164, row)
        mid((x0 + x1) / 2, 97, s["names"][al], font(46), narrow=.885)
        mid(sx + 60, 94, str(s["bar"][al]), font(53))
        for t, x in zip(s["teams"][al], NUMBERS[al]):
            mid(x, 147, t, font(23, False), narrow=.93)
    box(900, 60, 1020, 127, (255, 255, 255))
    mid(960, 94, s["bar"]["clock"], font(44, False), INK, narrow=1.04)
    for name, x0, number, tail, c in (("red_coral", 15, 105, 0, RED), ("red_algae", 165, 255, 0, RED), ("blue_algae", 1620, 1665, 1, BLUE), ("blue_coral", 1770, 1815, 1, BLUE)):
        d.rounded_rectangle([x0, 72, x0 + 134, 115], 2, fill=(*c, 255))
        box(x0 + 90 * tail, 72, x0 + 45 + 90 * tail, 116, (255, 255, 255))
        mid(number, 94, str(s["bar"][name]), font(26))
    box(450, 15, 630, 60, (255, 255, 255))
    box(1290, 15, 1470, 60, (255, 255, 255))
    if marks:
        for name, (x, y, _, _) in mark_boxes(s["teams"]):
            im.paste(Image.open(Path(marks) / f"{name}.png"), (x, y))
    box(623, 1013, 1297, 1065, INK)
    mid(960, 1038, s["title"], font(30, False), narrow=.855)
    a = np.asarray(im, np.float32)
    return a[..., 3:] / 255, a[..., :3]


def compose(field, views, state, marks=None):
    """field: the field camera's 1920 x 634 picture; views: [(place, picture)]; all RGB uint8. state: names, teams, title, bar."""
    out = np.zeros((H, W, 3), np.float32)
    out[FIELD_ROWS[0]:FIELD_ROWS[1]] = field
    for (x, y), pic in views:
        out[y:y + pic.shape[0], x:x + pic.shape[1]] = pic
    keep, add = art()
    out = out * keep + add
    a, rgb = bar(json.dumps(state, sort_keys=True), str(marks) if marks else None)
    return np.clip(out * (1 - a) + rgb * a, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="cut the small marks out of one real frame (local use)")
    ap.add_argument("--still", required=True)
    ap.add_argument("--scenes", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    A = ap.parse_args()
    cut_marks(A.still, json.loads(A.scenes.read_text())["bar"], A.out)
