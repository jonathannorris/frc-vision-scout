"""The screen layout of the 2024 Ontario provincial championship's broadcast, drawn over the simulated pictures.

Measured by Claude on frames of 2024oncmp_f1m1 (1920 x 1080): the field picture in rows 5-528, a red-framed and a blue-framed
end view below it, the score bar at the foot with an "Amplified!" flag on either side while an amplification runs. The two
game marks are small crops from one real frame when --marks points at a local folder (never in the repository); without it
they are left white.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
RED, DARK_RED, BLUE, DARK_BLUE, INK = (237, 28, 36), (128, 12, 16), (0, 101, 179), (1, 61, 107), (35, 31, 32)
MARKS = dict(first=(555, 923, 735, 967), game=(1185, 923, 1365, 967), pad=(943, 972, 977, 998))
NUMBERS = dict(red=(609, 679, 749), blue=(1171, 1241, 1311))                    # middles of the team numbers


def ontario_feed(state, frame):
    """Timing measured on the programme output, independent of the field timers.
    frame is the source picture, so a partial render uses the same clock.
    """
    i = frame - 162
    if i < 452:
        seconds = 0 if i < 30 else max(0, 15-i//30)
    else:
        # The feed loses twelve pictures in small steps during driver control.
        delay = sum(n for start,n in ((1714,1),(2016,2),(2587,1),(2619,2),
                                      (2890,1),(2922,2),(3553,1),(3825,2)) if i >= start-n)
        seconds = min(135, max(0, 135-(i-543-delay)//30))
    # The score operator clears the mode icon during the pause.
    q = dict(state, clock=f"{seconds//60}:{seconds%60:02}", ontario=True,
             hide_mode=452<=i<543)
    for al,windows in (("red", ((1067,1367),(2147,2451),(3040,3344),(3985,4289))),
                       ("blue", ((1697,2001),(3006,3314),(3898,4203)))):
        key = al+"_amp"
        q.pop(key,None)
        for start,end in windows:
            if start <= i < end+7:
                age, remain = i-start, end-i
                extend = (75,149,217,274,320,352,367)
                retract = (328,254,183,118,65,26,7)
                q[key+"_width"] = extend[min(age,6)] if remain>0 else retract[-remain]
                q[key+"_opacity"] = min(1.,max(0.,min(age-6.5,remain-.5)/4.5))
                q[key] = max(0.,min(10.,(remain-7)/30.))
    return q


def font(size, heavy=False):
    for p, i in (("/System/Library/Fonts/HelveticaNeue.ttc", 1 if heavy else 0), ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0)):
        if Path(p).exists():
            return ImageFont.truetype(p, size, index=i)
    return ImageFont.load_default()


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
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    box = lambda x0, y0, x1, y1, c: d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=(*c, 255))  # noqa: E731

    def put(x, y, t, f, c=(255, 255, 255), narrow=1., anchor="m"):
        w = int(f.getlength(t)) + 12
        m = Image.new("L", (w * 2, 200), 0)
        ImageDraw.Draw(m).text((w, 100), t, font=f.font_variant(size=f.size * 2), fill=255, anchor="mm")
        m = m.resize((max(1, round(w * narrow)), 100), Image.LANCZOS)
        ink = round(f.getlength(t) * narrow)
        left = x - m.width / 2 if anchor == "m" else x - (m.width - ink) / 2 if anchor == "l" else x - ink - (m.width - ink) / 2
        im.paste(Image.new("RGBA", m.size, (*c, 255)), (round(left), round(y - 50)), m)
    box(0, 0, W, 5, (0, 0, 0))
    box(0, 529, W, 540, (0, 0, 0))
    for x0, x1, c in ((0, 960, (255, 0, 0)), (960, W, (0, 0, 255))):                # the frames of the end views
        box(x0, 540, x1, 549, c)
        box(x0, 1075, x1, H, c)
        box(x0, 540, x0 + 5, H, c)
        box(x1 - 5, 540, x1, H, c)
    box(555, 923, 1365, 967, (255, 255, 255))
    box(735, 923, 1185, 967, INK)
    put(960, 945, s["names"]["match"], font(23), narrow=.87)
    box(555, 967, 780, 1034, DARK_RED)
    box(1140, 967, 1365, 1034, DARK_BLUE)
    box(780, 967, 915, 1034, RED)
    box(1005, 967, 1140, 1034, BLUE)
    box(915, 967, 1005, 1034, (255, 255, 255))
    put(772, 987, s["names"]["red"], font(28), narrow=.90, anchor="r")
    put(1148, 987, s["names"]["blue"], font(28), narrow=.90, anchor="l")
    for al in ("red", "blue"):
        put(847 if al == "red" else 1072, 1002, str(s["bar"][al]), font(49, True), narrow=.98)
        for t, x in zip(s["teams"][al], NUMBERS[al], strict=True):
            put(x, 1016, t, font(23), narrow=.93)
        left = s["bar"].get(f"{al}_amp")                                            # seconds of amplification left
        if left is not None and (left or s["bar"].get(al+"_amp_width")):
            a, b, n = (255, 555, 188) if al == "red" else (1365, 1665, 1665)
            color = RED if al=="red" else BLUE
            width = s["bar"].get(al+"_amp_width",367)
            opacity = s["bar"].get(al+"_amp_opacity",1.)
            if al=="red":
                a,n = min(b,b-width+67),b-width
            else:
                b = min(b,a+width)
            if b>a:
                box(a,967,b,1034,color)
            if al=="red" or width>300:
                box(n,967,min(n+67,555 if al=="red" else 1365+width),1034,(255,255,255))
            if opacity:
                def fade(c,bg):
                    return tuple(round(u*opacity+v*(1-opacity)) for u,v in zip(c,bg))
                white = (255,255,255)
                put((a+b)/2,1001,"Amplified!",font(35,True),fade(white,color),narrow=.96)
                put(n+33,1002,str(int(np.ceil(left))),font(29,True),fade(INK,white))
                if left>0:
                    d.arc([n+4,970,n+63,1029],135,135+270*min(1,left/10.),
                          fill=(*fade(color,white),255),width=6)
    put(960, 1019, s["bar"]["clock"], font(28, True), INK, narrow=.93)
    if marks:
        for name, (x, y, _, _) in MARKS.items():
            if name == "pad" and s["bar"].get("hide_mode"):
                continue
            if name == "pad" and s["bar"].get("auto") and (Path(marks) / "auto.png").exists():      # a small robot instead of the game pad
                name = "auto"
            im.paste(Image.open(Path(marks) / f"{name}.png"), (x, y))
    a = np.asarray(im, np.float32)
    return a[..., 3:] / 255, a[..., :3]


def compose(field, views, state, marks=None):
    """field: the field camera's 1920 x 540 picture; views: [(place, picture)]; all RGB uint8. state: names, teams, bar."""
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
