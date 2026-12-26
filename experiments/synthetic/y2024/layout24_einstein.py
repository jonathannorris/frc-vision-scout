"""The screen layout of the 2024 Einstein finals' broadcast, drawn over the simulated pictures.

Measured by Claude on frames of 2024cmptx_f1m1 (1920 x 1080): three pictures in thin white frames on black, the field camera on
top, the blue end view at the left and the red one at the right below it, the event's name over the crowd, and the score bar at
the foot with an "Amplified!" flag on either side. Marks are small crops from one real frame when --marks points at a local
folder (never in the repository); without it they are left out.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from y2024.layout24 import font

W, H = 1920, 1080
RED, DARK_RED, BLUE, DARK_BLUE, INK = (255, 35, 18), (143, 10, 2), (1, 92, 194), (0, 44, 109), (20, 17, 20)
PICTURES = dict(field=(13, 13, 1914, 517), blue=(17, 526, 947, 1067), red=(956, 526, 1912, 1067))
MARKS = dict(first=(480, 923, 660, 967), game=(1260, 923, 1440, 967), pad=(943, 972, 977, 998), atom=(797, 22, 842, 70), left=(710, 972, 762, 1030), right=(1158, 972, 1212, 1030))
NUMBERS = dict(blue=(534, 604, 679), red=(1240, 1315, 1380))                    # middles of the team numbers


def cut_marks(still, out, auto=None):
    """auto: a frame of the autonomous period, for its own little mark."""
    out.mkdir(parents=True, exist_ok=True)
    im = Image.open(still).convert("RGB")
    if auto:
        Image.open(auto).convert("RGB").crop(MARKS["pad"]).save(out / "auto.png")
    for name, box in MARKS.items():
        im.crop(box).save(out / f"{name}.png")
    (out / "index.json").write_text(json.dumps(dict(source=Path(still).name, note="small static marks of one real frame; local use only")))


@functools.lru_cache(16)
def bar(state, marks):
    s = json.loads(state)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    d = ImageDraw.Draw(im)
    box = lambda x0, y0, x1, y1, c, a=255: d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=(*c, a))  # noqa: E731

    def put(x, y, t, f, c=(255, 255, 255), narrow=1., anchor="m"):
        w = int(f.getlength(t)) + 12
        m = Image.new("L", (w * 2, 200), 0)
        ImageDraw.Draw(m).text((w, 100), t, font=f.font_variant(size=f.size * 2), fill=255, anchor="mm")
        m = m.resize((max(1, round(w * narrow)), 100), Image.LANCZOS)
        ink = round(f.getlength(t) * narrow)
        left = x - m.width / 2 if anchor == "m" else x - (m.width - ink) / 2 if anchor == "l" else x - ink - (m.width - ink) / 2
        im.paste(Image.new("RGBA", m.size, (*c, 255)), (round(left), round(y - 50)), m)
    for x0, y0, x1, y1 in PICTURES.values():                                        # white frames, then holes for the pictures
        box(max(8, x0 - 9), y0 - 7 if y0 < 100 else y0 - 9, min(W - 6, x1 + 7), y1 + 7, (252, 254, 255))
    for x0, y0, x1, y1 in PICTURES.values():
        box(x0, y0, x1, y1, (0, 0, 0), 0)
    box(631, 13, 1290, 75, INK)
    put(854, 45, "Einstein Playoffs", font(41), narrow=.885, anchor="l")
    box(660, 923, 1260, 967, INK)
    put(960, 945, s["names"]["match"], font(23), narrow=.90)
    box(480, 967, 780, 1035, DARK_BLUE)
    box(1140, 967, 1440, 1035, DARK_RED)
    box(780, 967, 915, 1035, BLUE)
    box(1005, 967, 1140, 1035, RED)
    box(915, 967, 1005, 1035, (255, 255, 255))
    put(697, 986, s["names"]["blue"], font(28), narrow=.90, anchor="r")
    put(1222, 986, s["names"]["red"], font(28), narrow=.90, anchor="l")
    for al in ("blue", "red"):
        put(847 if al == "blue" else 1072, 1001, str(s["bar"][al]), font(49, True), narrow=.98)
        for t, x in zip(s["teams"][al], NUMBERS[al], strict=True):
            put(x, 1018, t, font(22), narrow=.95)
        left = s["bar"].get(f"{al}_amp")                                            # seconds of amplification left
        if left:
            a, b, n = (180, 480, 112) if al == "blue" else (1440, 1740, 1740)
            box(a, 967, b, 1035, BLUE if al == "blue" else RED)
            put((a + b) / 2, 1001, "Amplified!", font(36, True), narrow=.96)
            box(n, 967, n + 68, 1035, (255, 255, 255))
            put(n + 34, 1005, str(int(np.ceil(max(.1, left - .15)))), font(29, True), INK)
            d.arc([n + 5, 973, n + 61, 1029], 140 if al == "blue" else 40, (140 if al == "blue" else 40) + 360 * min(1, left / 10.) * .75, fill=(*(BLUE if al == "blue" else RED), 255), width=6)
    put(960, 1020, s["bar"]["clock"], font(30, True), INK, narrow=.90)
    box(480, 923, 660, 967, (255, 255, 255))
    box(1260, 923, 1440, 967, (255, 255, 255))
    if marks:
        for name, (x, y, _, _) in MARKS.items():
            if name == "pad" and s["bar"].get("auto") and (Path(marks) / "auto.png").exists():      # a small robot instead of the game pad
                name = "auto"
            im.paste(Image.open(Path(marks) / f"{name}.png"), (x, y))
    a = np.asarray(im, np.float32)
    return a[..., 3:] / 255, a[..., :3]


def compose(field, views, state, marks=None):
    """field: the field camera's 1920 x 520 picture; views: [(place, picture)]; all RGB uint8. state: names, teams, bar."""
    out = np.zeros((H, W, 3), np.float32)
    out[:field.shape[0]] = field
    for (x, y), pic in views:
        out[y:y + pic.shape[0], x:x + pic.shape[1]] = pic
    a, rgb = bar(json.dumps(state, sort_keys=True), str(marks) if marks else None)
    return np.clip(out * (1 - a) + rgb * a, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="cut the small marks out of one real frame (local use)")
    ap.add_argument("--still", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--auto", help="a frame of the autonomous period")
    A = ap.parse_args()
    cut_marks(A.still, A.out, A.auto)
