"""The screen layout of the 2025 Einstein finals' broadcast, drawn over the simulated pictures.

Measured by Claude on frames of 2025cmptx_f1m1 (1920 x 1080): the same graphics as the Ontario final's (layout25.py) with blue on
the left, a taller field picture (rows 0-724), and in the last twenty seconds a third picture of the cages between two narrower
end views. Logos, team icons and marks are small crops from one real frame when --marks points at a local folder (never in the
repository); without it they are left as plain boxes.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from layout25 import BLUE, DARK_BLUE, DARK_RED, INK, RED, ROW_BLUE, ROW_RED, _fronds, font

W, H = 1920, 1080
FIELD_ROWS = (0, 725)
ICONS = dict(blue=(461, 566, 671), red=(1217, 1323, 1429))
NUMBERS = dict(blue=(528, 634, 739), red=(1181, 1286, 1391))
MARKS = dict(first=(450, 15, 630, 60), game=(1290, 15, 1470, 60), coral_blue=(15, 72, 60, 116), algae_blue=(165, 72, 210, 116),
             algae_red=(1710, 72, 1755, 116), coral_red=(1860, 72, 1905, 116), apple=(384, 60, 450, 127), rocket=(1470, 60, 1536, 127), atom=(784, 1002, 834, 1056))
LINE = 729.5


def mark_boxes(teams):
    yield from MARKS.items()
    for al in ("blue", "red"):
        for t, x in zip(teams[al], ICONS[al], strict=True):
            yield f"icon_{t}", (x, 132, x + 30, 162)


def cut_marks(still, teams, out):
    """Small static marks from one real frame, for local use only."""
    out.mkdir(parents=True, exist_ok=True)
    pic = Image.open(still).convert("RGB")
    for name, box in mark_boxes(teams):
        pic.crop(box).save(out / f"{name}.png")
    (out / "index.json").write_text(json.dumps(dict(source=Path(still).name, teams=teams, note="small static marks of one real frame; local use only")))


@functools.lru_cache(2)
def art(late):
    S = 2
    big = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    shade = np.zeros((H, W, 4), np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    k = np.clip((xx - 460) / 1000, 0, 1)
    hue = np.stack([np.interp(k, [0, .25, .5, .74, 1], c) for c in ((18, 105, 162, 205, 238), (100, 84, 73, 58, 45), (190, 163, 137, 85, 38))], -1)
    away = np.where(yy < LINE, LINE - 2 - yy, (yy - LINE - 3) * .8)
    shade[..., :3] = hue * .55
    side = np.clip(np.abs(xx - 960) / 960, 0, 1)
    shade[..., 3] = np.clip(np.exp(-np.clip(away, 0, None) / (10 + 22 * side)) * (.25 + .5 * side), 0, .8)
    d = ImageDraw.Draw(big)
    rng = np.random.default_rng(12)

    def painted(p, q, wide, col):
        n = 90
        t = np.linspace(0, 1, n)
        P = np.array(p) + (np.array(q) - p) * t[:, None]
        nrm = np.array([-(q[1] - p[1]), q[0] - p[0]], float)
        nrm /= np.hypot(*nrm)
        rough = [np.convolve(rng.normal(0, 1, n + 8), np.ones(9) / 5, "valid") for _ in range(2)]
        a, b = P + nrm * (wide / 2 + rough[0])[:, None], P - nrm * (wide / 2 + rough[1])[:, None]
        for i in range(n - 1):
            d.polygon([tuple(v * S) for v in (a[i], a[i + 1], b[i + 1], b[i])], fill=(*col((P[i] + P[i + 1]) / 2), 255))
    mix = lambda a, b: lambda p: tuple(int(a[j] + (b[j] - a[j]) * np.clip((p[1] - 730) / 330, 0, 1)) for j in range(3))  # noqa: E731
    if late:
        painted((570.5, 730), (570.5, H), 10, mix((40, 88, 176), (112, 78, 158)))
        painted((1354.5, 730), (1354.5, H), 10, mix((236, 38, 40), (176, 62, 130)))
    else:
        painted((958.5, 730), (958.5, 990), 10, lambda p: (168, 72, 146))
        painted((958.5, 1065), (958.5, H), 10, lambda p: (168, 72, 146))
    painted((0, LINE), (W, LINE), 9.5, lambda p: tuple(int(v) for v in hue[730, int(np.clip(p[0], 0, W - 1))]))
    small = big.resize((W, H), Image.LANCZOS)
    e = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    q = ImageDraw.Draw(e)
    _fronds(q, (1852, 716), 3, (236, 34, 34), (150, 14, 18), "red")
    _fronds(q, (22, 706), 4, (14, 80, 148), (10, 50, 100), "blue")
    q.polygon([(0, 736), (0, 704), (30, 706), (46, 722), (110, 722), (170, 732)], fill=(64, 92, 112, 235))
    q.polygon([(1760, 736), (1790, 722), (1840, 728), (1870, 716), (1905, 722), (W, 718), (W, 736)], fill=(122, 66, 62, 235))
    for i in range(40):                                                  # bubbles, blue at the left and red at the right
        left = i % 2 == 0
        x = (rng.exponential(80) + 6) if left else W - rng.exponential(80) - 6
        y = rng.uniform(580, 720) if i % 3 else rng.uniform(745, 1070)
        r = rng.uniform(1.6, 6)
        c = (40, 100, 200) if left else (220, 40, 48)
        q.ellipse([x - r, y - r, x + r, y + r], fill=(*c, int(rng.uniform(90, 200))))
    if late:
        for x, y, r in ((1332, 778, 9), (1317, 747, 3), (1330, 926, 7), (1337, 950, 4), (1320, 885, 2.5), (1377, 1053, 9), (1340, 1040, 4), (1331, 808, 3), (1376, 1010, 3)):
            q.ellipse([x - r, y - r, x + r, y + r], fill=(206, 50, 78, 190))
    e = e.filter(ImageFilter.GaussianBlur(.6))
    keep = 1 - shade[..., 3:]
    add = shade[..., :3] * shade[..., 3:]
    for o in (np.asarray(small, np.float32), np.asarray(e, np.float32)):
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
        w = int(f.getlength(t)) + 12
        m = Image.new("L", (w * 2, 160), 0)
        ImageDraw.Draw(m).text((w, 80), t, font=f.font_variant(size=f.size * 2), fill=255, anchor="mm")
        m = m.resize((max(1, round(w * narrow)), 80), Image.LANCZOS)
        im.paste(Image.new("RGBA", m.size, (*c, 255)), (round(x - m.width / 2), round(y - 40)), m)
    box(630, 15, 1290, 60, INK)
    mid(960, 38, s["names"]["match"], font(24, False), narrow=.86)
    for al, x0, x1, sx, c, dark, row in (("blue", 450, 780, 780, BLUE, DARK_BLUE, ROW_BLUE), ("red", 1140, 1470, 1020, RED, DARK_RED, ROW_RED)):
        box(x0, 60, x1, 68, c)
        box(sx, 60, sx + 120, 127, c)
        box(x0, 68, x1, 127, dark)
        box(x0, 127, x1, 164, row)
        mid((x0 + x1) / 2, 97, s["names"][al], font(46), narrow=.885)
        mid(sx + 60, 94, str(s["bar"][al]), font(53))
        for t, x in zip(s["teams"][al], NUMBERS[al], strict=True):
            mid(x, 147, t, font(23, False), narrow=.93)
    box(384, 60, 450, 127, INK)
    box(1470, 60, 1536, 127, INK)
    box(900, 60, 1020, 127, (255, 255, 255))
    mid(960, 94, s["bar"]["clock"], font(44, False), INK, narrow=1.04)
    for name, x0, number, tail, c in (("blue_coral", 15, 105, 0, BLUE), ("blue_algae", 165, 255, 0, BLUE), ("red_algae", 1620, 1665, 1, RED), ("red_coral", 1770, 1815, 1, RED)):
        d.rounded_rectangle([x0, 72, x0 + 134, 115], 2, fill=(*c, 255))
        box(x0 + 90 * tail, 72, x0 + 45 + 90 * tail, 116, (255, 255, 255))
        mid(number, 94, str(s["bar"][name]), font(26))
    box(450, 15, 630, 60, (255, 255, 255))
    box(1290, 15, 1470, 60, (255, 255, 255))
    box(585, 990, 1335, 1065, INK)
    mid(992, 1030, s["title"], font(43, False), narrow=.865)
    if marks:
        for name, (x, y, _, _) in mark_boxes(s["teams"]):
            im.paste(Image.open(Path(marks) / f"{name}.png"), (x, y))
    a = np.asarray(im, np.float32)
    return a[..., 3:] / 255, a[..., :3]


def compose(field, views, state, marks=None, late=False):
    """field: the field camera's 1920 x 725 picture; views: [(place, picture)]; all RGB uint8. state: names, teams, title, bar."""
    out = np.zeros((H, W, 3), np.float32)
    out[FIELD_ROWS[0]:FIELD_ROWS[1]] = field
    for (x, y), pic in views:
        out[y:y + pic.shape[0], x:x + pic.shape[1]] = pic
    keep, add = art(bool(late))
    out = out * keep + add
    a, rgb = bar(json.dumps(state, sort_keys=True), str(marks) if marks else None)
    return np.clip(out * (1 - a) + rgb * a, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="cut the small marks out of one real frame (local use)")
    ap.add_argument("--still", required=True)
    ap.add_argument("--teams", required=True, help='{"red": [...], "blue": [...]} as the bar shows them')
    ap.add_argument("--out", required=True, type=Path)
    A = ap.parse_args()
    cut_marks(A.still, json.loads(A.teams), A.out)
