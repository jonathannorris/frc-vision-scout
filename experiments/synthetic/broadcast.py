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
FONTS = {"bold": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                  "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"],
         "regular": ["/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                     "/usr/share/fonts/TTF/DejaVuSans.ttf"],
         "italic": ["/System/Library/Fonts/Supplemental/Arial Bold Italic.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf",
                    "/usr/share/fonts/TTF/DejaVuSans-BoldOblique.ttf"]}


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
            _text(d, ((x0 + x1) / 2 + 14, 998), teams["red"][i], font("regular", 23), WHITE)
    for i, x0 in enumerate((1140, 1255, 1365)):
        x1 = (1255, 1365, 1470)[i] - 1
        d.rectangle([x0, 960, x1, 1025], fill=(BLUE_DARK, BLUE_DARKER, BLUE_DARK)[i])
        if i < len(teams["blue"]):
            _text(d, ((x0 + x1) / 2 + 14, 998), teams["blue"][i], font("regular", 23), WHITE)
    d.rectangle([780, 960, 899, 1025], fill=RED)
    d.rectangle([1020, 960, 1139, 1025], fill=BLUE)
    d.rectangle([900, 960, 1019, 1025], fill=WHITE)
    big = font("bold", 50)
    _text(d, (840, 996), s["red_score"] if s["red_score"] is not None else 0, big, WHITE)
    _text(d, (1080, 996), s["blue_score"] if s["blue_score"] is not None else 0, big, WHITE)
    t = s["timer_s"]
    if t is not None:
        _text(d, (960, 996), f"{int(t) // 60}:{int(t) % 60:02d}", font("bold", 46), INK)
    # under the timer: which shift, and its countdown
    if s["shift_num"] is not None and s["shift_total"]:
        d.rectangle([900, 1026, 974, 1066], fill=WHITE)
        d.rectangle([975, 1030, 1019, 1066], fill=GREY)
        _text(d, (937, 1047), f"{s['shift_num']} / {s['shift_total']}", font("bold", 24), INK)
        if s["shift_timer_s"] is not None:
            _text(d, (997, 1048), f":{int(s['shift_timer_s']):02d}", font("bold", 21), (60, 60, 60))
    # fuel counters and the arrows
    for al, x0, col in (("red", 36, RED), ("blue", 1690, BLUE)):
        fuel, target = s[f"{al}_fuel"], s[f"{al}_fuel_target"]
        if fuel is None and target is None:
            continue
        d.rectangle([x0, 968, x0 + 43, 1011], fill=WHITE)
        _dots(d, x0, 968, x0 + 43, 1011, col)
        d.rectangle([x0 + 46, 968, x0 + 191, 1011], fill=col)
        _text(d, (x0 + 118, 990), f"{fuel or 0} / {target}" if target else f"{fuel or 0}", font("bold", 27), WHITE)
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
