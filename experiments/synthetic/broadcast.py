"""Put the whole 1920 x 1080 broadcast frame together: field view on top, the two hub views under it in their
coloured borders, and the broadcast's bars drawn over them.

The bars' boxes, colours and positions were measured by Claude on one real frame (Ontario championship, Technology
division, qualification 75). What they show comes from the job: the event's name, the match's label, the teams, and
the pipeline's read of the real match's bars (timer, scores, fuel counts and targets, shift and its countdown, the
arrows), each value holding from its source frame until the next. Where the job has no read, only the timer is drawn,
from the match's events.

Drawn here in a system font. By default the two logo boxes carry plain words,
the team boxes plain numbers. The optional local Ontario marks supplied by
finish.py add small fixed graphics to the bar after checking the lineup.

Other broadcasts lay the frame out differently. LAYOUTS (at the end) holds one record per measured layout: where the
field view, the bottom views, the bar and the fixed graphics sit, the bar's side and style, the fixed graphics'
colours. build_job.py picks the record by the match's event (layout_for) and writes its name into job["layout"]; a
job without that key is the Ontario layout, drawn by the code below exactly as before, so every earlier job finishes
byte for byte the same.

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
    if ov.get("shift_box") is False:                 # a broadcast without the shift counter under its clock
        s.update(shift_num=None, shift_total=None, shift_timer_s=None)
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
    if job.get("layout"):                            # another broadcast's layout (LAYOUTS); none: Ontario, below
        return layout_bars(job, s, LAYOUTS[job["layout"]])
    ov = job.get("overlay") or {}
    if ov.get("bar_style") == "large_top":
        import district_bar
        return district_bar.draw(job, s)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # the event's name
    d.rectangle(ov.get("title_bounds", [398, 15, 1522, 67]), fill=INK + (242,))
    _text(d, (960, 42), ov.get("title", ""), font("regular", 27), WHITE)
    if not job.get("single_field"):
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
    if ov.get("playoff_style"):
        # Provincials finals have a name above the three teams and no side boxes.
        for al, x0, colour, dark, centres in (
                ("red", 450, RED, RED_DARK, (522, 632, 742)),
                ("blue", 1140, BLUE, BLUE_DARK, (1213, 1323, 1432))):
            d.rectangle([x0, 960, x0+329, 967], fill=colour)
            d.rectangle([x0, 968, x0+329, 1064], fill=dark)
            _text(d, (x0+165, 997), ov["alliance_names"][al], font("bold", 44), WHITE)
            for cx, team in zip(centres, teams[al]):
                _text(d, (cx, 1047), str(team), font("regular", 22), WHITE)
    if job.get("bar_marks"):
        d.rectangle([450,960,779,967],fill=RED)
        d.rectangle([1140,960,1469,967],fill=BLUE)
        for where,icon in job["bar_marks"]:
            if ov.get("playoff_style") and where[1] == 980:
                where = (where[0], 1029)
            img.paste(icon,where)
    return img


_CACHE: dict = {}


def _patches(rgba):
    """Precompute the same float32 alpha blend on non-empty screen tiles.

    Merge horizontal spans across rows. A thin border otherwise turns
    the whole lower half into work. No content or antialiasing threshold.
    """
    stride = 24
    spans = {}
    regions = []
    for y in range(0,len(rgba),stride):
        active = np.any(rgba[y:y+stride,:,3],axis=0)
        ends = np.flatnonzero(np.diff(active,prepend=False,append=False))
        for left,right in ends.reshape(-1,2):
            pair = (left,right)
            last = spans.get(pair)
            if last and last[1]==y:
                last[1] += stride
            else:
                spans[pair] = [y,y+stride,left,right]
                regions.append(spans[pair])
    out = []
    for y,v,x,u in regions:
        part = rgba[y:v,x:u]
        rgb = part[:,:,2::-1].astype(np.float32)
        alpha = part[:,:,3:4].astype(np.float32)/255
        out.append((y,v,x,u,1-alpha,rgb*alpha))
    return out


def _over(out, parts):
    for y,v,x,u,behind,front in parts:
        part = out[y:v,x:u]
        if np.any(behind):
            part[:] = np.clip(part.astype(np.float32)*behind+front,0,255)
        else:
            part[:] = front
    return out


def _apply(out, key, job, state):
    compact = job.get("compact_bars",False)
    key = (key,compact)
    if key not in _CACHE:
        if len(_CACHE) > 16:
            _CACHE.clear()
        rgba = np.asarray(bars(job,state))
        _CACHE[key] = _patches(rgba) if compact else (
            rgba[:,:,2::-1].astype(np.float32),rgba[:,:,3:4].astype(np.float32)/255)
    if compact:
        return _over(out,_CACHE[key])
    bgr, al = _CACHE[key]
    return np.clip(out.astype(np.float32)*(1-al)+bgr*al,0,255).astype(np.uint8)


def compose(field: np.ndarray, views: dict, job: dict, frame: int) -> np.ndarray:
    """field: the 1920 x 540 field view (BGR); views: {view name: picture at the view's size}. With job["layout"] the
    field picture is that layout's field rows (taller than 540 at the championship)."""
    if job.get("layout"):
        return layout_compose(field, views, job, frame, LAYOUTS[job["layout"]])
    if job.get("single_field"):
        if field.shape != (H,W,3) or job.get("views"):
            raise ValueError("Expected a single 1920 by 1080 picture")
        s = state(job, frame)
        return _apply(field.copy(), (id(job), "wide", tuple(sorted(s.items()))), job, s)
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
    return _apply(out,key,job,s)


def view_picture(raw: np.ndarray, v: dict, scale: float) -> np.ndarray:
    """A rendered view (possibly smaller than planned, possibly padded) -> its picture at the view's size."""
    x, y, w, h = [int(round(c * scale)) for c in v["lens"]["crop"]]
    img = raw[y:y + h, x:x + w, :3]
    W_, H_ = v["size"]
    if img.shape[1] != W_ or img.shape[0] != H_:
        img = cv2.resize(img, (W_, H_), interpolation=cv2.INTER_CUBIC if img.shape[1] < W_ else cv2.INTER_AREA)
    return img


# ---------------------------------------------------------------------------- other broadcast layouts
# One record per measured layout. Boxes are [x0, y0, x1, y1] (inclusive) or place / size in pixels of the 1920 x 1080
# frame, colours RGB. "events": the event keys that use it (layout_for). "pipeline": the same layout as the pipeline
# reads it (frc_vision_scout.layout.spec_from), so bar_check.py can read the bar the way the pipeline does. "field":
# the rows the field camera's picture fills and the row where the pipeline's 1920 x 540 field window (the window the
# camera fit, the truth and field_<i>.png are in) starts inside it. "views": the bottom views' places and sizes;
# "view_fit": their cameras (hub_cams.VIEW_CAMERAS). "bar": the small bar of the Ontario layout, drawn dy rows up or
# down, with blue on the left when swap; "playoff" adds the playoff bar's alliance names, team-number row and the two
# boxes beside the names. The rest are fixed graphics drawn as plain stand-ins: the stone strip, pillar and arches are
# flat colours where the real ones are a stone picture; the banner carries plain text; no icon, logo or sponsor mark.
_CMP_NOTE = ("measured by Claude on 18 Dec 2026 on eight real frames each of 2026dal_qm45 and 2026cmptx_sf5m1 (start, "
             "auto, the pause before teleop, a shift change, late teleop, endgame): data/work/synth_20261212/"
             "champs_layout_20261218/NOTES.md")
def _cmp_fixed(strip, pillar, arch):
    """The championship's stone frame, in the colours measured on that broadcast (mean over the eight frames)."""
    return dict(
        strip=dict(box=[0, 703, 1919, 745], colour=strip),
        shadow=dict(box=[0, 746, 1919, 750], colour=(40, 30, 20), alpha=0.55),
        pillar=dict(box=[936, 746, 989, 1079], colour=pillar),
        # the arches' corners each side of the pillar: stone outside a quarter ellipse from the strip down to the pillar
        arches=dict(colour=arch, left=dict(centre=(800, 856), radii=(136, 110), corner=(935, 746)),
                    right=dict(centre=(1125, 856), radii=(136, 110), corner=(990, 746))),
    )
LAYOUTS = {
    "ontario": dict(
        note="Ontario district events and the Ontario championship (measured on 2026oncmp2_qm75); drawn by bars() and "
             "compose() above, and by hub_cams.PLACE / VIEW_W / VIEW_H",
        events=[], pipeline=None, field=dict(rows=[0, 540], window_y0=0),
        views=dict(red=dict(place=[0, 545], size=[955, 535]), blue=dict(place=[965, 545], size=[955, 535]))),
    "cmp2026": dict(
        note="2026 FIRST Championship divisions (Houston): " + _CMP_NOTE,
        events=["2026arc", "2026cur", "2026dal", "2026gal", "2026hop", "2026joh", "2026mil", "2026new"],
        pipeline=dict(field_y0=160, bar="small_top", bar_swap=True, end_views=False),
        field=dict(rows=[0, 703], window_y0=160),
        views=dict(blue=dict(place=[0, 746], size=[935, 334]), red=dict(place=[990, 746], size=[930, 334])),
        view_fit="2026dal",
        # team numbers' centres as drawn on this broadcast (Daly qm45, five frames, to 0.5 px): left as Ontario's to
        # 3 px, right 5 to 6 px further left (Ontario's 1219, 1328, 1437 put them off the pipeline's team slots)
        bar=dict(style="small", dy=-900, swap=True, logos=["FRC", "REBUILT"],
                 teams_cx=dict(left=[523.5, 633, 742.5], right=[1212.5, 1323, 1430.5])),
        banner=dict(box=[510, 983, 1408, 1056], colour=(17, 15, 13), text="{title}", left=662, y=1019, size=40),
        **_cmp_fixed(strip=(153, 121, 87), pillar=(167, 130, 91), arch=(100, 66, 42))),
    "cmp2026_einstein": dict(
        note="2026 FIRST Championship, Einstein (playoffs): " + _CMP_NOTE,
        events=["2026cmptx"],
        pipeline=dict(field_y0=160, bar="small_top", bar_swap=True, end_views=False),
        field=dict(rows=[0, 703], window_y0=160),
        views=dict(blue=dict(place=[0, 746], size=[935, 334]), red=dict(place=[990, 746], size=[930, 334])),
        view_fit="2026cmptx",
        bar=dict(style="playoff", dy=-900, swap=True, logos=["CHAMPIONSHIP", "REBUILT"],
                 names=dict(red=(131, 12, 15), blue=(0, 61, 115)), rows=dict(red=(127, 12, 16), blue=(0, 62, 111)),
                 side_box=(31, 30, 31)),
        banner=dict(box=[510, 983, 1408, 1056], colour=(32, 30, 28), text="Einstein Playoffs", left=845, y=1021, size=40),
        **_cmp_fixed(strip=(158, 127, 96), pillar=(173, 137, 101), arch=(113, 80, 56))),
}


def layout_for(match_key: str) -> str:
    """The layout of a match's broadcast, by its event key ("ontario" unless a record lists the event)."""
    ev = match_key.split("_")[0]
    return next((n for n, L in LAYOUTS.items() if ev in L.get("events", ())), "ontario")


def _fixed(d, L: dict, ov: dict) -> None:
    """The layout's fixed graphics as plain stand-ins (see LAYOUTS)."""
    if "strip" in L:
        d.rectangle(L["strip"]["box"], fill=tuple(L["strip"]["colour"]) + (255,))
    if "shadow" in L:
        d.rectangle(L["shadow"]["box"], fill=tuple(L["shadow"]["colour"]) + (int(round(255 * L["shadow"]["alpha"])),))
    if "arches" in L:
        a = L["arches"]
        t = np.linspace(0, np.pi / 2, 48)
        for side, sgn in (("left", 1), ("right", -1)):
            (cx, cy), (rx, ry), corner = a[side]["centre"], a[side]["radii"], a[side]["corner"]
            arc = [(float(cx + sgn * rx * np.sin(u)), float(cy - ry * np.cos(u))) for u in t]
            d.polygon([tuple(corner)] + arc, fill=tuple(a["colour"]) + (255,))
    if "pillar" in L:
        d.rectangle(L["pillar"]["box"], fill=tuple(L["pillar"]["colour"]) + (255,))
    if "banner" in L:
        b = L["banner"]
        d.rectangle(b["box"], fill=tuple(b["colour"]) + (255,))
        text = b["text"].format(title=ov.get("title", ""))
        d.text((b["left"], b["y"]), text, font=font("bold", b["size"]), fill=WHITE, anchor="lm")


def _small_bar(job: dict, s: dict, L: dict) -> Image.Image:
    """The Ontario small bar at its own place (rows 916-1066), with blue on the left when the layout swaps sides and
    the playoff bar's names when it has them. The same boxes, fonts and digit shapes as bars() (the pipeline's reader
    is fitted to them)."""
    ov = job.get("overlay") or {}
    b = L["bar"]
    left, right = ("blue", "red") if b.get("swap") else ("red", "blue")
    pal = {"red": (RED, RED_DARK, RED_DARKER), "blue": (BLUE, BLUE_DARK, BLUE_DARKER)}
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # top strip: a word box each side, the match's label between
    d.rectangle([450, 916, 629, 959], fill=WHITE)
    d.rectangle([630, 916, 1289, 959], fill=INK)
    d.rectangle([1290, 916, 1469, 959], fill=WHITE)
    lw, rw = b.get("logos", ["FRC", "REBUILT"])
    _text(d, (540, 938), lw, font("italic", 30 if len(lw) <= 7 else 20), INK)
    _text(d, (1380, 938), rw, font("italic", 28 if len(rw) <= 7 else 20), INK)
    _text(d, (960, 938), ov.get("label", ""), font("regular", 22), WHITE)
    # main bar: teams, scores, timer
    teams = ov.get("teams") or {"red": [], "blue": []}
    tcx = b.get("teams_cx") or {}
    sides = ((left, (450, 565, 675), (565, 675, 780), tcx.get("left", (526, 634, 747))),
             (right, (1140, 1255, 1365), (1255, 1365, 1470), tcx.get("right", (1219, 1328, 1437))))
    for al, x0s, x1s, cxs in sides:
        for i, x0 in enumerate(x0s):
            d.rectangle([x0, 960, x1s[i] - 1, 1025], fill=(pal[al][1], pal[al][2], pal[al][1])[i])
            if i < len(teams.get(al, [])):
                _number(d, cxs[i], teams[al][i], "team", WHITE)
    d.rectangle([780, 960, 899, 1025], fill=pal[left][0])
    d.rectangle([1020, 960, 1139, 1025], fill=pal[right][0])
    d.rectangle([900, 960, 1019, 1025], fill=WHITE)
    _number(d, 839, s[f"{left}_score"] if s[f"{left}_score"] is not None else 0, "score", WHITE)
    _number(d, 1080.5, s[f"{right}_score"] if s[f"{right}_score"] is not None else 0, "score", WHITE)
    t = s["timer_s"]
    if t is not None:
        _number(d, 961, f"{int(t) // 60}:{int(t) % 60:02d}", "timer", INK)
    if s["shift_num"] is not None and s["shift_total"]:
        d.rectangle([900, 1026, 974, 1066], fill=WHITE)
        d.rectangle([975, 1030, 1019, 1066], fill=GREY)
        _number(d, 938, f"{s['shift_num']} / {s['shift_total']}", "shift", INK)
        if s["shift_timer_s"] is not None:
            _number(d, 996, f":{int(s['shift_timer_s']):02d}", "shift_timer", (60, 60, 60))
    # fuel counters and the arrows: the left counter and arrow belong to the left alliance
    for al, x0 in ((left, 36), (right, 1690)):
        fuel, target = s[f"{al}_fuel"], s[f"{al}_fuel_target"]
        if fuel is None and target is None:
            continue
        d.rectangle([x0, 968, x0 + 43, 1011], fill=WHITE)
        _dots(d, x0, 968, x0 + 43, 1011, pal[al][0])
        d.rectangle([x0 + 46, 968, x0 + 191, 1011], fill=pal[al][0])
        _number(d, x0 + 118, f"{fuel or 0} / {target}" if target else f"{fuel or 0}", "fuel", WHITE)
    if s[f"{left}_arrow"]:
        _arrow(d, 302, 968, 346, 1011, right=False)
    if s[f"{right}_arrow"]:
        _arrow(d, 1573, 968, 1617, 1011, right=True)
    names = ov.get("alliance_names") or {}
    if b.get("style") == "playoff" and names.get("red") and names.get("blue"):
        # the playoff bar: the alliance's name where the qualification bar has its teams, the three team numbers in a
        # row under it, a box beside each name (the real one holds the division's icon)
        for al, (x0, x1), cxs, (bx0, bx1) in ((left, (450, 779), (526, 634, 747), (382, 449)),
                                               (right, (1140, 1469), (1219, 1328, 1437), (1470, 1537))):
            d.rectangle([bx0, 960, bx1, 1027], fill=tuple(b["side_box"]))
            d.rectangle([x0, 960, x1, 1027], fill=tuple(b["names"][al]))
            _text(d, ((x0 + x1) / 2, 995), str(names[al]).upper(), font("bold", 42), WHITE)
            d.rectangle([x0, 1028, x1, 1065], fill=tuple(b["rows"][al]))
            for cx, tm in zip(cxs, teams.get(al, [])):
                _text(d, (cx, 1047), tm, font("regular", 24), WHITE)
    return img


def layout_bars(job: dict, s: dict, L: dict) -> Image.Image:
    """bars() for a layout of LAYOUTS: the fixed graphics, then the small bar moved by the layout's dy."""
    ov = job.get("overlay") or {}
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _fixed(ImageDraw.Draw(img), L, ov)
    bar = _small_bar(job, s, L)
    dy = int(L["bar"].get("dy", 0))
    img.alpha_composite(bar, dest=(0, 900 + dy), source=(0, 900))   # the small bar lies in rows 900-1079
    if job.get("bar_marks"):
        d = ImageDraw.Draw(img)
        for x,colour in ((450,BLUE),(1140,RED)):
            d.rectangle([x,960+dy,x+329,967+dy],fill=colour)
        for where,icon in job["bar_marks"]:
            img.paste(icon,where)
    return img


def layout_compose(field: np.ndarray, views: dict, job: dict, frame: int, L: dict) -> np.ndarray:
    """compose() for a layout of LAYOUTS: the field picture in the layout's field rows, the views at their places,
    the fixed graphics and the bar over them."""
    out = np.zeros((H, W, 3), np.uint8)
    r0, r1 = L["field"]["rows"]
    out[r0:r1] = field[:r1 - r0, :W]
    for v in job.get("views") or []:
        img = views.get(v["name"])
        if img is None:
            continue
        x, y = v["place"]
        w, h = v["size"]
        out[y:y + h, x:x + w] = img[:h, :w]
    s = state(job, frame)
    key = (id(job), job["layout"], tuple(sorted(s.items(), key=lambda kv: kv[0])))
    return _apply(out,key,job,s)
