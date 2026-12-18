"""Put the whole 1920 x 1080 broadcast frame together: field view on top, the two hub views under it in their
coloured borders, and the broadcast's bars drawn over them.

The bars' boxes, colours and positions were measured by Claude on one real frame (Ontario championship, Technology
division, qualification 75). What they show comes from the job: the event's name, the match's label, the teams, and
the pipeline's read of the real match's bars (timer, scores, fuel counts and targets, shift and its countdown, the
arrows), each value holding from its source frame until the next. Where the job has no read, only the timer is drawn,
from the match's events.

Drawn here in a system font: no logo, avatar or artwork of FIRST's, a sponsor's or a team's is used. The two logo
boxes carry plain words, the team boxes plain numbers.

    compose(field, views, job, source_frame) -> the frame (BGR)
"""
from __future__ import annotations

import bisect
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
RED, RED_DARK, RED_DARKER = (234, 27, 35), (130, 14, 20), (110, 12, 16)
BLUE, BLUE_DARK, BLUE_DARKER = (3, 102, 179), (0, 65, 116), (1, 56, 100)
INK, WHITE, GREY, YELLOW = (33, 30, 31), (255, 255, 255), (219, 219, 219), (253, 244, 2)
# The Mac's fonts first (the earlier matches were drawn with them, so the Mac's output stays the same); on Linux,
# Liberation Sans (Arial's metrics) where installed, else DejaVu Sans (the home PC, SteamOS, has only DejaVu).
FONTS = {"bold": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                  "/usr/share/fonts/liberation/LiberationSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"],
         "regular": ["/System/Library/Fonts/Supplemental/Arial.ttf",
                     "/usr/share/fonts/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf"],
         "italic": ["/System/Library/Fonts/Supplemental/Arial Bold Italic.ttf",
                    "/usr/share/fonts/liberation/LiberationSans-BoldItalic.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf", "/usr/share/fonts/TTF/DejaVuSans-BoldOblique.ttf"]}


# The numbers the pipeline reads off the bar. Its reader matches each digit against shapes cut from real broadcasts,
# so the digits here have to be the broadcast's shapes, sizes and heights in their cells. Of every font on the Mac,
# Noto Sans Bold's digits are the nearest to those shapes in the score, clock, shift and fuel cells; in the team
# cells Noto Sans Medium reads best after video compression (bar_check.py measures it). Arial's 3 and 5 were read as
# 8 and 6 in the big cells. macOS carries Noto Sans's Latin digits inside its Kannada font file (index 6 Bold, 4
# Medium); on Linux the same family and styles come as separate files (SteamOS keeps Noto in /usr/share/fonts/noto/).
NUM_FONTS = {"num": [("/System/Library/Fonts/NotoSansKannada.ttc", 6), ("/usr/share/fonts/noto/NotoSansKannada-Bold.ttf", 0),
                     ("/usr/share/fonts/noto/NotoSans-Bold.ttf", 0), ("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", 0),
                     ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0), ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0)],
             "team": [("/System/Library/Fonts/NotoSansKannada.ttc", 4), ("/usr/share/fonts/noto/NotoSansKannada-Medium.ttf", 0),
                      ("/usr/share/fonts/noto/NotoSans-Medium.ttf", 0), ("/usr/share/fonts/truetype/noto/NotoSans-Medium.ttf", 0),
                      ("/System/Library/Fonts/Supplemental/Arial.ttf", 0), ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0)]}
# cell: (font, digit height in pixels, the digits' centre line y). From the reader's own templates: digit height over
# cell height, and where the digit's middle sits in the cell. The shift cell's "4 / 6" is taller than its countdown.
CELLS = {"score": ("num", 37.8, 997.3), "timer": ("num", 31.1, 996.6), "shift": ("num", 16.5, 1047.0), "shift_timer": ("num", 14.4, 1047.0),
         "fuel": ("num", 18.2, 991.0), "team": ("team", 14.0, 999.1)}


@lru_cache(maxsize=None)
def num_font(cell: str):
    """The font for a cell's numbers, sized so a digit is the cell's height, and the offset that centres a digit on y 0."""
    kind, px, _cy = CELLS[cell]
    for p, index in NUM_FONTS[kind]:
        try:
            b = ImageFont.truetype(p, 200, index=index).getbbox("0")
            f = ImageFont.truetype(p, 200 * px / (b[3] - b[1]), index=index)
        except OSError:
            continue
        b = f.getbbox("0")
        return f, -(b[1] + b[3]) / 2
    return ImageFont.load_default(), 0.0


# The slash and the colon are drawn as shapes: (width, height, centre line y, stroke across a slash or height of a
# colon's dot), again fitted to the reader's templates. The fonts' own are the wrong height for the cells (a slash 24
# pixels tall where the broadcast's is 18).
MARKS = {("shift", "/"): (9.3, 18.0, 1048.4, 2.1), ("shift_timer", ":"): (2.0, 9.0, 1049.0, 1.5), ("fuel", "/"): (10.8, 21.1, 992.9, 2.3),
         ("timer", ":"): (7.0, 21.5, 1001.2, 5.2)}


def _number(d, cx, body, cell, fill):
    """Numbers in one of the cells the pipeline reads: the cell's font, digit height and centre line; centred on x."""
    f, dy = num_font(cell)
    body = str(body)
    gap = CELLS[cell][1] * 0.16
    parts = []                                            # (kind, text or mark, width)
    for ch in body:
        if (cell, ch) in MARKS:
            parts.append(("mark", ch, MARKS[(cell, ch)][0] + 2 * gap))
        elif ch == " ":
            parts.append(("gap", ch, gap))
        elif parts and parts[-1][0] == "text":
            parts[-1] = ("text", parts[-1][1] + ch, d.textlength(parts[-1][1] + ch, font=f))
        else:
            parts.append(("text", ch, d.textlength(ch, font=f)))
    x = cx - sum(w for _, _, w in parts) / 2
    for kind, body, w in parts:
        if kind == "text":
            d.text((x, CELLS[cell][2] + dy), body, font=f, fill=fill)
        elif kind == "mark":
            mw, mh, my, t = MARKS[(cell, body)]
            x0 = x + gap
            if body == "/":
                d.polygon([(x0, my + mh / 2), (x0 + t, my + mh / 2), (x0 + mw, my - mh / 2), (x0 + mw - t, my - mh / 2)], fill=fill)
            else:
                d.rectangle([x0, my - mh / 2, x0 + mw, my - mh / 2 + t], fill=fill)
                d.rectangle([x0, my + mh / 2 - t, x0 + mw, my + mh / 2], fill=fill)
        x += w


@lru_cache(maxsize=None)
def font(kind: str, size: int):
    for p in FONTS[kind]:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default()


def at(series, frame):
    """Value of a [[source frame, value], ...] list at a frame (the last entry at or before it)."""
    if not series:
        return None
    i = bisect.bisect_right([s[0] for s in series], frame) - 1
    return series[i][1] if i >= 0 else None


def state(job: dict, frame: int) -> dict:
    """What the bars show at a source frame."""
    ov = job.get("overlay") or {}
    rd = ov.get("read") or {}
    ev = ov.get("events") or {}
    s = {k: at(rd.get(k), frame) for k in ("timer_s", "red_score", "blue_score", "red_fuel", "red_fuel_target", "blue_fuel",
                                           "blue_fuel_target", "shift_num", "shift_total", "shift_timer_s", "red_arrow", "blue_arrow")}
    if s["timer_s"] is None and ev:                  # no read: the timer from the match's events
        fps = job["fps"]
        if frame < ev["match_start"]:
            s["timer_s"] = 20
        elif frame < ev["auto_end"]:
            s["timer_s"] = min(int(np.ceil((ev["auto_end"] - frame) / fps)), 20)
        elif frame < ev["teleop_start"]:
            s["timer_s"] = 140
        else:
            s["timer_s"] = max(int(np.ceil((ev["match_end"] - frame) / fps)), 0)
    return s


def _text(d, xy, body, f, fill, anchor="mm"):
    d.text(xy, str(body), font=f, fill=fill, anchor=anchor)


def _dots(d, x0, y0, x1, y1, col):
    """The fuel counter's mark: six dots in a triangle."""
    cx, w = (x0 + x1) / 2, (x1 - x0)
    r, dx, dy = w * 0.105, w * 0.25, w * 0.22
    top = (y0 + y1) / 2 - dy
    for row, n in enumerate((1, 2, 3)):
        for i in range(n):
            x, y = cx + (i - (n - 1) / 2) * dx, top + row * dy
            d.ellipse([x - r, y - r, x + r, y + r], fill=col)


def _arrow(d, x0, y0, x1, y1, right: bool):
    d.rectangle([x0, y0, x1, y1], fill=YELLOW)
    cx, cy, a = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * 0.28
    s = 1 if right else -1
    d.line([cx - s * a, cy, cx + s * a, cy], fill=(0, 0, 0), width=4)
    d.line([cx + s * a, cy, cx + s * (a - 11), cy - 11], fill=(0, 0, 0), width=4)
    d.line([cx + s * a, cy, cx + s * (a - 11), cy + 11], fill=(0, 0, 0), width=4)


def bars(job: dict, s: dict) -> Image.Image:
    """The bars alone, on a clear background (RGBA), showing the values s (see state)."""
    ov = job.get("overlay") or {}
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # the event's name
    d.rectangle([398, 15, 1522, 67], fill=INK + (242,))
    _text(d, (960, 42), ov.get("title", ""), font("regular", 27), WHITE)
    # the borders round the two hub views
    d.rectangle([0, 540, 959, 544], fill=RED)
    d.rectangle([955, 540, 959, H], fill=RED)
    d.rectangle([960, 540, W, 544], fill=BLUE)
    d.rectangle([960, 540, 964, H], fill=BLUE)
    # top strip: a word box each side, the match's label between
    d.rectangle([450, 916, 629, 959], fill=WHITE)
    d.rectangle([630, 916, 1289, 959], fill=INK)
    d.rectangle([1290, 916, 1469, 959], fill=WHITE)
    _text(d, (540, 938), "FRC", font("italic", 30), INK)
    _text(d, (1380, 938), "REBUILT", font("italic", 28), INK)
    _text(d, (960, 938), ov.get("label", ""), font("regular", 22), WHITE)
    # main bar: teams, scores, timer
    teams = ov.get("teams") or {"red": [], "blue": []}
    for i, x0 in enumerate((450, 565, 675)):
        x1 = (565, 675, 780)[i] - 1
        d.rectangle([x0, 960, x1, 1025], fill=(RED_DARK, RED_DARKER, RED_DARK)[i])
        if i < len(teams["red"]):
            _number(d, (526, 634, 747)[i], teams["red"][i], "team", WHITE)
    for i, x0 in enumerate((1140, 1255, 1365)):
        x1 = (1255, 1365, 1470)[i] - 1
        d.rectangle([x0, 960, x1, 1025], fill=(BLUE_DARK, BLUE_DARKER, BLUE_DARK)[i])
        if i < len(teams["blue"]):
            _number(d, (1219, 1328, 1437)[i], teams["blue"][i], "team", WHITE)
    d.rectangle([780, 960, 899, 1025], fill=RED)
    d.rectangle([1020, 960, 1139, 1025], fill=BLUE)
    d.rectangle([900, 960, 1019, 1025], fill=WHITE)
    _number(d, 839, s["red_score"] if s["red_score"] is not None else 0, "score", WHITE)
    _number(d, 1080.5, s["blue_score"] if s["blue_score"] is not None else 0, "score", WHITE)
    t = s["timer_s"]
    if t is not None:
        _number(d, 961, f"{int(t) // 60}:{int(t) % 60:02d}", "timer", INK)
    # under the timer: which shift, and its countdown
    if s["shift_num"] is not None and s["shift_total"]:
        d.rectangle([900, 1026, 974, 1066], fill=WHITE)
        d.rectangle([975, 1030, 1019, 1066], fill=GREY)
        _number(d, 938, f"{s['shift_num']} / {s['shift_total']}", "shift", INK)
        if s["shift_timer_s"] is not None:
            _number(d, 996, f":{int(s['shift_timer_s']):02d}", "shift_timer", (60, 60, 60))
    # fuel counters and the arrows
    for al, x0, col in (("red", 36, RED), ("blue", 1690, BLUE)):
        fuel, target = s[f"{al}_fuel"], s[f"{al}_fuel_target"]
        if fuel is None and target is None:
            continue
        d.rectangle([x0, 968, x0 + 43, 1011], fill=WHITE)
        _dots(d, x0, 968, x0 + 43, 1011, col)
        d.rectangle([x0 + 46, 968, x0 + 191, 1011], fill=col)
        _number(d, x0 + 118, f"{fuel or 0} / {target}" if target else f"{fuel or 0}", "fuel", WHITE)
    if s["red_arrow"]:
        _arrow(d, 302, 968, 346, 1011, right=False)
    if s["blue_arrow"]:
        _arrow(d, 1573, 968, 1617, 1011, right=True)
    return img


_CACHE: dict = {}


def compose(field: np.ndarray, views: dict, job: dict, frame: int) -> np.ndarray:
    """field: the 1920 x 540 field view (BGR); views: {view name: picture at the view's size}."""
    out = np.zeros((H, W, 3), np.uint8)
    out[:540] = field[:540, :W]
    for v in job.get("views") or []:
        img = views.get(v["name"])
        if img is None:
            continue
        x, y = v["place"]
        w, h = v["size"]
        out[y:y + h, x:x + w] = img[:h, :w]
    s = state(job, frame)
    key = (id(job), tuple(sorted(s.items(), key=lambda kv: kv[0])))
    if key not in _CACHE:                            # the bars change about once a second: draw them once per change
        if len(_CACHE) > 16:
            _CACHE.clear()
        rgba = np.asarray(bars(job, s))
        _CACHE[key] = (rgba[:, :, 2::-1].astype(np.float32), rgba[:, :, 3:4].astype(np.float32) / 255)
    bgr, al = _CACHE[key]
    return np.clip(out.astype(np.float32) * (1 - al) + bgr * al, 0, 255).astype(np.uint8)


def view_picture(raw: np.ndarray, v: dict, scale: float) -> np.ndarray:
    """A rendered view (possibly smaller than planned, possibly padded) -> its picture at the view's size."""
    x, y, w, h = [int(round(c * scale)) for c in v["lens"]["crop"]]
    img = raw[y:y + h, x:x + w, :3]
    W_, H_ = v["size"]
    if img.shape[1] != W_ or img.shape[0] != H_:
        img = cv2.resize(img, (W_, H_), interpolation=cv2.INTER_CUBIC if img.shape[1] < W_ else cv2.INTER_AREA)
    return img
