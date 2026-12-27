"""Practice pictures for the bumper number reader: robots of the simulated matches with random numbers on their bumpers.

    python bumper_set.py job  --look <look job of a match> --out <new folder> --pictures 220 --seed 1
    (draw part0.json .. of the job, frames as in part0.txt .., field pictures and masks only)
    python bumper_set.py cut  --job <folder> --render <render folder> --out <folder for crops, labels.jsonl and sheet.jpg>

Six robots stand on the field in every picture, where the simulated match had them at that moment, so poses, fuel, people and
occlusion are the match's own. The machines are swapped: each is a random model of robot_profiles*.json turned by a random
quarter, with a random number in a random style. The model is drawn apart from the number, so its looks say nothing about it.
Labels come from the geometry and the drawn mask, never from reading the picture.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import competition_kit as CK
import finish_camera as FC
import modular_rack
import refine
import render_prep as RP
import ride_sim as RS
import sleeve
import synth_camera as SC

HERE = Path(__file__).resolve().parent
FACES = ("front", "left", "back", "right")
RESERVED = set("""2026oncmp1_sf1m1 2026onwel_sf11m1 2026onham_qm59 2026oncmp2_qm13 2026oncmp2_qm8 2026oncmp2_qm71 2026onosh_qm20 2026onwel_qm1
2026onwel_sf1m1 2026oncmp1_qm49 2026oncmp1_qm67 2026onwat_sf1m1""".split())     # kept back for the final test: not even their robots' places are used
SHARE = {1: .12, 2: .13, 3: .15, 4: .35, 5: .25}                     # how many digits
MIN_W, MAX_W = 48, 200                                               # robot box in the 1080p picture, pixels
SUP = "/System/Library/Fonts/Supplemental/"
SYS = "/System/Library/Fonts/"
FONTS = {                                                            # family -> share, (font or the kit's own cut, digit width / height)
    "block": (.24, [(SUP+"Arial Black.ttf", (.66, .86)), (SUP+"Arial Bold.ttf", (.56, .74)), (SUP+"Verdana Bold.ttf", (.62, .8)),
                    (SUP+"Tahoma Bold.ttf", (.58, .74)), (SUP+"Arial Rounded Bold.ttf", (.56, .72)), (SYS+"Avenir Next.ttc#8", (.56, .74)),
                    (SUP+"Futura.ttc#2", (.56, .72)), (SUP+"GillSans.ttc#1", (.5, .7)), ("round", (.6, .8)), ("wide", (.7, .92))]),
    "slab": (.18, [("athletic", (.62, .98)), ("athletic", (.62, .98)), ("sport", (.6, .95)), (SUP+"Rockwell.ttc#2", (.58, .8)),
                   (SUP+"SuperClarendon.ttc#7", (.6, .85)), (SUP+"AmericanTypewriter.ttc#2", (.55, .75)), (SUP+"Courier New Bold.ttf", (.55, .75))]),
    "square": (.18, [("square", (.5, .98))]),
    "narrow": (.13, [(SUP+"Impact.ttf", (.40, .54)), (SUP+"DIN Condensed Bold.ttf", (.36, .48)), (SUP+"Arial Narrow Bold.ttf", (.40, .52)), ("tall", (.40, .54)),
                     (SYS+"Avenir Next Condensed.ttc#8", (.4, .55))]),
    "thin": (.14, [(SUP+"Arial.ttf", (.52, .66)), (SUP+"Tahoma.ttf", (.50, .62)), (SUP+"DIN Alternate Bold.ttf", (.48, .6)), (SUP+"Trebuchet MS.ttf", (.5, .62)),
                   (SYS+"HelveticaNeue.ttc#0", (.5, .64)), (SUP+"Futura.ttc#0", (.5, .64))]),
    "odd": (.13, [(SYS+"MarkerFelt.ttc#1", (.5, .7)), (SUP+"Comic Sans MS Bold.ttf", (.55, .72)), (SUP+"ChalkboardSE.ttc#2", (.5, .7)), (SUP+"Krungthep.ttf", (.6, .8)),
                  (SUP+"Silom.ttf", (.55, .75)), (SUP+"Phosphate.ttc#1", (.5, .75)), (SYS+"SFNSRounded.ttf", (.52, .7))]),
}
CLOTH = {                                                            # linear colours, share
    "red": [("red", (.86, .036, .045), .55), ("bright red", (.95, .07, .05), .15), ("dark red", (.36, .012, .02), .22), ("maroon", (.17, .010, .018), .08)],
    "blue": [("blue", (.011, .064, .31), .27), ("royal", (.02, .11, .55), .22), ("navy", (.008, .022, .10), .22), ("near black", (.006, .010, .030), .08),
             ("light blue", (.05, .22, .62), .21)],
}
RACING = {1: .22, 2: .22, 3: .28, 4: .4, 5: .6}                      # share of sports lettering by number of digits
ROWS = 44                                                            # strips a figure is cut into, bottom to top


def square(ch, w, H, t, slab):
    """A figure of straight strokes on a grid, as cut by many teams: `t` is the stroke, all in pixels."""
    if ch == "1":
        w = int(w*.86) if slab else t+int(.09*H)                     # a short flag, or it reads as a 7
        out = np.zeros((H, w), np.uint8)
        x = (w-t)//2 if slab else w-t
        out[:, x:x+t] = 255
        out[:t, :w if slab else x+t] = 255                           # a flag, or a bar on top and at the foot
        if slab:
            out[-t:] = 255
        return out
    out = np.zeros((H, w), np.uint8)
    m = (H-t)//2
    for k, r in dict(a=(0, t, 0, w), g=(m, m+t, 0, w), d=(H-t, H, 0, w), f=(0, m+t, 0, t), b=(0, m+t, w-t, w), e=(m, H, 0, t), c=(m, H, w-t, w)).items():
        if k in {"0": "abcdef", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}[ch]:
            out[r[0]:r[1], r[2]:r[3]] = 255
    return out


def text_raster(text, style, squeeze, grow=0.):
    """The number as a black and white picture 400 pixels tall per figure height: figures `squeeze` wide for 1 high, no margin at the sides."""
    H, font = 400, style["font"]
    tiles = []
    for ch in text:
        w = int(round(H*squeeze*(.62 if ch == "1" and "/" in font and style["family"] != "slab" else .5 if ch == "1" and style["family"] == "racing" and font != "square" else 1)))
        if font == "square" or ch == "1" and style["slab"]:
            tile = square(ch, w, H, int(H*style["stroke"]), style["slab"])
        elif "/" in font:
            path, _, n = font.partition("#")
            f = ImageFont.truetype(path, 500, index=int(n or 0))
            x0, y0, x1, y1 = f.getbbox(ch)
            im = Image.new("L", (x1-x0, y1-y0))
            ImageDraw.Draw(im).text((-x0, -y0), ch, font=f, fill=255)
            tile = cv2.resize(np.array(im), (w, H), interpolation=cv2.INTER_AREA)
        else:
            loops = [np.round(np.array([[x*w, (1-y)*H] for x, y in ring])).astype(np.int32) for ring in sleeve.outlines(ch, font, .24*style["thick"])]
            tile = np.zeros((H, w), np.uint8)
            cv2.fillPoly(tile, loops, 255)
        if style["stencil"] and ch not in "17":                      # bridges, as a cut stencil needs them
            c = int(H*style["stencil"]/2)
            if ch == "4":
                tile[int(.3*H)-c:int(.3*H)+c] = 0
            else:
                tile[:, tile.shape[1]//2-c:tile.shape[1]//2+c] = 0
        tiles.append(tile)
    gap = int(round(H*style["gap"]))
    pad = 80
    side = pad+int(abs(style["slant"])*H)
    out = np.zeros((H+2*pad, sum(t.shape[1] for t in tiles)+gap*(len(tiles)-1)+2*side), np.uint8)
    x = side
    for t in tiles:
        out[pad:pad+H, x:x+t.shape[1]] = np.maximum(out[pad:pad+H, x:x+t.shape[1]], t)
        x += t.shape[1]+gap
    ell = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*r+1, 2*r+1))
    if style["round"]:
        out = cv2.morphologyEx(out, cv2.MORPH_OPEN, ell(int(H*style["round"])))
    r = int(round((grow+style["weight"])*H))
    if r:
        out = (cv2.dilate if r > 0 else cv2.erode)(out, ell(abs(r)))
    if style["slant"]:
        out = cv2.warpAffine(out, np.array([[1, -style["slant"], style["slant"]*out.shape[0]/2], [0, 1, 0]], float), out.shape[::-1])
    on = np.flatnonzero((out > 127).any(0))
    return out[:, on[0]:on[-1]+1] > 127, pad, H


def strips(mask, pad, H):
    """Flat pieces (x0, x1, y0, y1) covering the figures; 1 is the figure height, 0, 0 the middle of the number."""
    h, w = mask.shape
    edges = np.linspace(0, h, int(ROWS*h/H)+1).round().astype(int)
    for a, b in zip(edges, edges[1:]):
        row = mask[(a+b)//2].astype(np.int8)
        d = np.flatnonzero(np.diff(np.r_[0, row, 0]))
        for x0, x1 in zip(d[::2], d[1::2]):
            yield (x0-w/2)/H, (x1-w/2)/H, (h/2-b)/H, (h/2-a)/H


def draw_style(rng, digits):
    """How a team might have cut its number. Nothing here looks at the robot model."""
    family = str(rng.choice(list(FONTS), p=[share for share, _ in FONTS.values()]))
    fonts = FONTS[family][1]
    font, (a, b) = fonts[rng.integers(len(fonts))]
    size = str(rng.choice(["large", "medium", "small"], p=[.36, .36, .28]))
    height = rng.uniform(*dict(large=(.112, .124), medium=(.097, .112), small=(.072, .095))[size])
    trim = str(rng.choice(["plain", "dark edge", "white edge", "double", "shadow"], p=[.55, .13, .20, .06, .06]))      # white edge: coloured or hollow figures outlined in white
    where = str(rng.choice(["middle", "end", "loose"], p=[.3, .5, .2] if digits < 3 else [.46, .32, .22]))
    stencil = float(rng.uniform(.045, .085)) if family in ("block", "slab", "narrow") and rng.random() < .17 else 0.
    spacing = str(rng.choice(["tight", "usual", "wide"], p=[.6, .35, .05] if family in ("slab", "square") else [.3, .58, .12]))
    slab = bool(family == "slab" and ("/" not in font) or font == "square" and rng.random() < .3)
    gap = rng.uniform(*dict(tight=(0., .03) if slab else (.025, .05), usual=(.05, .12), wide=(.14, .28))[spacing])
    weight = {"thin": rng.uniform(-.012, .003), "block": rng.uniform(-.005, .024), "square": 0.}.get(family, rng.uniform(-.006, .012))
    if trim != "plain":
        gap += .02
    return dict(family=family, font=font, squeeze=float(rng.uniform(a, b)), height=float(height), size=size, trim=trim, where=where,
                edge=float(rng.uniform(.045, .075) if trim in ("dark edge", "shadow") else rng.uniform(.06, .11)), fill=str(rng.choice(["cloth", "cloth", "black", "black", "gold"])),
                thick=float(rng.uniform(.75, 1.3)), stroke=float(rng.uniform(.12, .235)), slab=slab, gap=float(gap), spacing=spacing, stencil=stencil, weight=float(weight),
                slant=float(rng.uniform(.10, .34)*(1 if rng.random() < .88 else -.6)) if rng.random() < (.4 if family == "square" else .2) else 0.,
                round=float(rng.uniform(.02, .055)) if font == "square" and rng.random() < .4 else 0.,
                ink=str(rng.choice(["white", "dull", "grey"], p=[.62, .25, .13])))


def racing_style(rng):
    """Sports lettering: wide, heavy, slanted figures that touch, a narrow 1, often on one joined white backing with a thin line round each figure."""
    font, (a, b) = [("square", (.72, 1.05)), ("square", (.72, 1.05)), ("wide", (.72, 1.0)), ("sport", (.7, .98)), (SUP+"Arial Black.ttf", (.78, 1.0)), (SYS+"Avenir Next.ttc#8", (.72, .95))][rng.integers(6)]
    trim = str(rng.choice(["backing", "dark edge", "plain"], p=[.6, .22, .18]))
    line = float(rng.uniform(.016, .034)) if trim != "plain" else 0.
    return dict(family="racing", font=font, squeeze=float(rng.uniform(a, b)), height=float(rng.uniform(.082, .122)), size="medium", trim=trim, where=str(rng.choice(["middle", "end", "loose"], p=[.4, .4, .2])),
                edge=float(rng.uniform(.055, .085)) if trim == "backing" else line, line=line, fill=str(rng.choice(["black", "black", "cloth"])), thick=float(rng.uniform(.95, 1.3)),
                stroke=float(rng.uniform(.19, .27)), slab=False, gap=float(2*line+rng.uniform(-.004, .02)+(.02 if trim == "plain" else 0.)), spacing="tight", stencil=0., weight=0.,
                slant=float(rng.uniform(.17, .47)), round=float(rng.uniform(.02, .06)) if font == "square" and rng.random() < .75 else 0., ink=str(rng.choice(["white", "dull"], p=[.75, .25])))


def digits_deck(rng, avoid=()):
    """Endless numbers with the wanted share of each length, dealt from a shuffled deck so that small sets keep the shares too."""
    while True:
        deck = [n for n, share in SHARE.items() for _ in range(round(share*100))]
        for n in rng.permutation(deck):
            while (v := int(rng.integers(10000, 12000) if n == 5 else rng.integers(10**(n-1), 10**n))) in avoid:      # no team has a number above 11999
                pass
            yield str(v)


def numerals(k, style, text, outer, gap, opening, rng, cloth_mat, ink):
    """Put the number on the four pads. Returns what is on each: text, place along the pad and the figures' corners."""
    corner, h = .019, outer/2
    flat = h-corner-.006
    prof_z = [.0, .004, .012, .049, .065, .081, .126, .1335, .137]
    prof_d = [.010, .0035, .0, .0004, .0016, .0004, .0, .0032, .0095]
    out = []
    blank = int(rng.integers(4)) if rng.random() < .12 else -1
    for face, n in enumerate(sleeve.NORMALS):
        along = sleeve.NORMALS[(face+1) % 4]
        pads = [(-flat, flat)]
        if gap and face == opening:
            pads = [(-flat, -gap/2-.012), (gap/2+.012, flat)]
        rows = []
        if face != blank:
            if len(pads) == 2:                                       # split round the intake, or on one side of it
                m = len(text)//2 if len(text) % 2 == 0 or rng.random() < .5 else len(text)//2+1
                m = m if len(text) > 1 else int(rng.integers(2))
                chunks = [(text[:m], pads[0]), (text[m:], pads[1])]
            else:
                chunks = [(text, pads[0])]
            for word, (a, b) in chunks:
                if not word:
                    continue
                size = style["height"]
                grow = style["edge"] if style["trim"] not in ("plain", "shadow") else 0.
                squeeze = style["squeeze"]
                broad = lambda: text_raster(word, style, squeeze, grow)[0].shape[1]/400*size
                if broad() > 1.6*(b-a):
                    rows = None                                      # no room beside a wide intake: this side stays blank, as on real robots
                    break
                for _ in range(3):
                    if (wide := broad()) > b-a:
                        squeeze *= (b-a)/wide*.96
                if wide > b-a:
                    rows = None
                    break
                fits = wide
                room = (b-a-fits)/2
                place = style["where"] if len(chunks) == 1 else "middle"
                u = (a+b)/2+(0 if place == "middle" else room*rng.choice([-1, 1])*(rng.uniform(.93, 1) if place == "end" else rng.uniform(.2, .8)))
                z0 = sleeve.HEIGHT/2+rng.uniform(-1, 1)*max(0, (.133-size*(1+2*grow))/2)
                fill = cloth_mat if style["fill"] == "cloth" else "vinyledge_"+style["fill"]
                layers = {"plain": [(ink, 0., .0040, 0.)], "dark edge": [("vinyledge_black", grow, .0034, 0.), (ink, 0., .0046, 0.)],
                          "white edge": [(ink, grow, .0034, 0.), (fill, 0., .0046, 0.)],
                          "double": [(ink, grow, .0030, 0.), ("vinyledge_black", grow*.5, .0040, 0.), (ink, 0., .0050, 0.)],
                          "backing": [(ink, grow, .0030, 0.), (fill, style.get("line", 0.), .0040, 0.), (ink, 0., .0050, 0.)],
                          "shadow": [("vinyledge_black", 0., .0034, style["edge"]), (ink, 0., .0046, 0.)]}[style["trim"]]
                for mat, g, lift, drop in layers:
                    for x0, x1, y0, y1 in strips(*text_raster(word, style, squeeze, g)):
                        x0, x1, y0, y1 = x0+drop, x1+drop, y0-drop*.8, y1-drop*.8
                        q = []
                        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                            z = z0+y*size
                            q.append(n*(h-np.interp(z, prof_z, prof_d)+lift)+along*(u+x*size)+sleeve.UP*(sleeve.Z0+z))
                        k.sheet(mat, q)
                w = fits/2-grow*size
                rows.append(dict(text=word, u=round(float(u), 4), corners=[(n*(h+.004)+along*(u+x)+sleeve.UP*(sleeve.Z0+z0+y*size/2)).tolist()
                                                                           for x, y in ((-w, -1), (w, -1), (w, 1), (-w, 1))]))
        out.append(rows or [])
    return out


def body(models, rng, alliance, outer_max, extra, r_ball):
    """One robot without its bumper cover: parts with joints and load fixed, and what sew() needs to dress it."""
    fits = [(t, s) for t, s in models if s.get("bumper_width_m", .88) <= outer_max+.07]          # a little wider than the machine that stood there is no matter
    team, spec = fits[rng.integers(len(fits))]
    outer = spec.get("bumper_width_m", .88)
    dress = {}
    sew, small, badge = sleeve.sew, CK.tray_print, modular_rack.badge
    sleeve.sew = lambda k, sp, out_w, _team, al, r, materials, cover=None: dress.update(spec=sp, cover=cover)
    # some machines carry their own number elsewhere too: it would contradict the label, so it is left off
    CK.tray_print = modular_rack.badge = lambda *_: None
    try:
        mats, parts, joints = CK.build(spec, team, alliance, outer, r_ball, seed=int(rng.integers(1 << 30)), team_shooters="shooter" in spec, refine=extra)
    finally:
        sleeve.sew, CK.tray_print, modular_rack.badge = sew, small, badge
    # a random load and a random reach of whatever moves, worked into the vertices
    held = int(rng.integers(0, spec["hopper"].get("capacity", 20)+1)) if rng.random() < .8 else 0
    move = {}
    for j in joints:
        aim = rng.uniform(-math.pi, math.pi) if j["motion"] == "aim" else 0.
        slide = [rng.uniform(0, .6)*j["travel"], 0, 0] if j["motion"] == "slide" else [0, 0, 0]
        move[j["name"]] = (RS.rotation(aim, 0, 0), np.array(j["loc"], float)+slide)
    fixed = []
    for p in parts:
        if p.get("feed_at") is not None or not p.get("load_from", 0) <= held < p.get("load_until", 1e9):
            continue
        joint = p.get("joint")
        p = {k: v for k, v in p.items() if k not in ("load_from", "load_until", "joint", "outlet")}
        if joint:
            R, t = move[joint]
            if p["kind"] == "mesh":
                p["verts"] = np.round(np.asarray(p["verts"])@R.T+t, 4).tolist()
            else:
                p["loc"] = (R@np.asarray(p["loc"], float)+t).tolist()
        fixed.append(p)
    return dict(model=f"{team}/{spec['launcher']}", outer=outer, alliance=alliance, parts=fixed, mats=mats, base=mats, dress=dress, solid=solid(fixed), points=points(fixed))


def points(parts):
    corners = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])*.6
    return np.vstack([np.asarray(p["verts"]) if p["kind"] == "mesh" else np.asarray(p["loc"])+p["r"]*corners for p in parts])


def solid(parts):
    """All opaque triangles and balls of a robot. Clear sheets hide nothing."""
    T, B = [], []
    for p in parts:
        if p.get("through"):
            continue
        if p["kind"] == "ball":
            B.append([*p["loc"], p["r"]])
        else:
            V = np.asarray(p["verts"])
            T.append(V[np.array([(f[0], f[i], f[i+1]) for f in p["faces"] for i in range(1, len(f)-1)])])
    return np.vstack(T), np.array(B).reshape(-1, 4)


def cover(b, rng, tag, text):
    """A bumper cover with a number for one body. Returns its parts, surfaces and record."""
    style = racing_style(rng) if rng.random() < RACING[len(text)] else draw_style(rng, len(text))
    names, _, shares = zip(*CLOTH[b["alliance"]])
    c = CLOTH[b["alliance"]][rng.choice(len(names), p=np.array(shares)/sum(shares))]
    k, sp, materials = CK.Assembly(), b["dress"]["spec"], dict(b["base"])
    gap, opening = sp["intake"].get("bumper_gap") or 0, sp["intake"].get("gap_face", 0)
    bare = {**sp, "number": {**sp["number"], "positions": [None]*4, "by_alliance": {}}}
    sleeve.sew(k, bare, b["outer"], tag, b["alliance"], rng, materials, b["dress"]["cover"])
    color = np.array(c[1])*rng.uniform(.75, 1.25)
    if rng.random() < .25:                                           # sun and wear take the colour out of the cloth
        color = color+(max(color.mean(), .08)-color)*rng.uniform(.15, .45)
    for end, f in (("", 1.), ("_edge", .8), ("_fade", 1.05)):
        m = materials[f"sleeve_{tag}{end}"]
        m["color"] = [round(float(min(.98, v*f)), 4) for v in color]
        m["emission"] = round(m.get("emission", 0)*float(rng.uniform(.3, 1.)), 3)
    mats = {f"sleeve_{tag}{e}": materials[f"sleeve_{tag}{e}"] for e in ("", "_edge", "_fade")}
    mats["vinyledge_black"] = dict(color=[.012, .012, .014], rough=.6)
    mats["vinyledge_gold"] = dict(color=[.80, .50, .05], rough=.6)
    white = CK.MATERIALS["vinyl"] if hasattr(CK, "MATERIALS") else b["base"]["vinyl"]
    ink = f"sleeve_{tag}_ink"                                        # the white of the figures: fresh, dull or grey vinyl
    tone = dict(white=rng.uniform(.9, 1.), dull=rng.uniform(.6, .85), grey=rng.uniform(.3, .55))[style["ink"]]
    mats[ink] = {**white, "color": [round(v*tone, 4) for v in white["color"]], "emission": round(white.get("emission", 0)*float(tone*rng.uniform(.35, 1.)), 3)}
    faces = numerals(k, style, text, b["outer"], gap, opening, rng, f"sleeve_{tag}", ink)
    return dict(parts=k.parts(), mats=mats, faces=faces,
                rec=dict(number=text, model=b["model"], outer=b["outer"], cloth=c[0], gap=float(gap), style={k: v for k, v in style.items() if k != "font"} | {"font": Path(style["font"]).stem}))


GRID = [(u, v) for u in np.linspace(.03, .97, 16) for v in np.linspace(.1, .9, 5)]


def grid(corners):
    c0, c1, c2, c3 = np.array(corners)
    return np.array([(c0*(1-u)+c1*u)*(1-v)+(c3*(1-u)+c2*u)*v for u, v in GRID])


def own_parts(solids, corners, normal, eye):
    """Which points of a number its own robot leaves open to the camera. Everything in the robot's frame."""
    P = grid(corners)+np.asarray(normal)*.012
    d = eye-P.mean(0)
    d /= np.linalg.norm(d)                                           # the camera is 15 m and more away: one direction for the whole number
    a = np.cross(d, [0, 0, 1.])
    a /= np.linalg.norm(a)
    M = np.array([a, np.cross(d, a), d])
    P = P@M.T
    lo, hi, near = P[:, :2].min(0), P[:, :2].max(0), P[:, 2].min()
    hid = np.zeros(len(P), bool)
    tri, balls = solids
    for *c, rad in balls:
        c = M@c
        hid |= (np.hypot(*(P[:, :2]-c[:2]).T) < rad) & (c[2] > P[:, 2])
    T = tri@M.T
    T = T[(T[..., 2].max(1) > near) & (T[..., 0].max(1) > lo[0]) & (T[..., 0].min(1) < hi[0]) & (T[..., 1].max(1) > lo[1]) & (T[..., 1].min(1) < hi[1])]
    if len(T):
        A, e, f = T[:, 0], T[:, 1]-T[:, 0], T[:, 2]-T[:, 0]
        det = e[:, 0]*f[:, 1]-e[:, 1]*f[:, 0]
        ok = abs(det) > 1e-9
        A, e, f, det = A[ok], e[ok], f[ok], det[ok]
        q = P[:, None, :2]-A[None, :, :2]
        u = (q[..., 0]*f[:, 1]-q[..., 1]*f[:, 0])/det
        v = (e[:, 0]*q[..., 1]-e[:, 1]*q[..., 0])/det
        hid |= ((u >= 0) & (v >= 0) & (u+v <= 1) & (A[:, 2]+u*e[:, 2]+v*f[:, 2] > P[:, 2:3])).any(1)
    return (~hid).astype(int).tolist()


def around(frames, wanted):
    """Rows of a key list that decide the wanted moments: those within three pictures and the ones just before and after."""
    f = np.asarray(frames)
    keep = np.zeros(len(f), bool)
    for a, b in zip(np.searchsorted(f, wanted-3)-1, np.searchsorted(f, wanted+3, "right")):
        keep[max(0, a):b+1] = True
    return np.flatnonzero(keep)


STEP = 3


def pack(part, wanted):
    """Put a part's moments side by side: picture k is Blender frame 2+3k, with the frame before and after it as they were.

    The renderer then draws them as one clip and keeps the scene on the card, instead of loading it for every picture. Between two
    pictures everything jumps, outside every shutter."""
    w = np.asarray(wanted)
    old = (w[:, None]+[-1, 0, 1]).ravel()
    new = (2+STEP*np.arange(len(w))[:, None]+[-1, 0, 1]).ravel()

    def rows(R):
        last = {q[0]: q for q in R}                                  # one key a frame, the last written, as the renderer has it
        R = [last[f] for f in sorted(last)]
        width = max(map(len, R))
        A = np.array([list(q)+[0.]*(width-len(q)) for q in R], float)
        return [[int(t), *v] for t, v in zip(new, np.column_stack([np.interp(old, A[:, 0], A[:, c]) for c in range(1, width)]).round(5).tolist())]
    out = {**part, "blender_frames": new[1::3].tolist(), "source_frames": [part["source_frames"][part["blender_frames"].index(f)] for f in wanted]}
    out["keys"] = {n: rows(v) for n, v in part["keys"].items()}
    where = {}
    for o, t in zip(old.tolist(), new.tolist()):
        where.setdefault(o, []).append(t)
    out["visible"] = {n: sorted(t for f in v for t in where.get(f, [])) for n, v in part["visible"].items()}
    out["movers"] = []
    for m in part["movers"]:
        if len(m["frames"]) > 1:
            R = rows([[f, *a, *b] for f, a, b in zip(m["frames"], m["loc"], m["quat"])])
            m = {**m, "frames": [q[0] for q in R], "loc": [q[1:4] for q in R], "quat": [q[4:] for q in R]}
        out["movers"].append(m)
    fb = part["floor_balls"]
    first = lambda g: next((int(new[3*k+1])-1 for k, f in enumerate(w) if f >= g), None)      # gone from the first picture on that is later
    out["floor_balls"] = {**fb, "tracks": {i: rows(v) for i, v in fb.get("tracks", {}).items()},
                          "gone_at": [None if g is None else first(g) for g in fb["gone_at"]]}
    hub = part["hub_lights"]
    dark = {al: set(v) for al, v in hub["off"].items()}
    out["hub_lights"] = {**hub, "off": {al: [int(t) for o, t in zip(old, new) if int(o) in v] for al, v in dark.items()}}
    out["dynamic_text"] = {n: {str(int(t)): by[str(int(o))] for o, t in zip(old, new) if str(int(o)) in by} for n, by in part.get("dynamic_text", {}).items()}
    return out


def make_job(a):
    rng = np.random.default_rng(a.seed)
    look = Path(a.look)
    job, truth = json.loads((look/"job.json").read_bytes()), json.loads((look/"truth3d.json").read_bytes())
    if truth["match"] in RESERVED:
        raise SystemExit(f"error: {truth['match']} is a reserved test match: take the robots' places from another match")
    extra = refine.load(HERE/"refine_2026.json", job["event_look"]["event"])
    models = [(t, s) for f in sorted(HERE.glob("robot_profiles*.json")) for t, s in json.loads(f.read_text()).items()
              if isinstance(s, dict) and "number" in s and "launcher" in s]
    cam, frames, bf = truth["camera"], truth["frames"], job["blender_frames"]
    eye = np.array(job["camera"]["matrix_world"])[:3, 3]
    chosen, avoid = [], set(map(int, json.loads(Path(a.avoid).read_text()))) if a.avoid else set()
    used = json.loads((Path(a.fresh)/"set.json").read_text())["frames"] if a.fresh else []
    # hard moments come up more often: fast robots, and robots that cover each other
    weight = []
    for i, f in enumerate(frames):
        old = {q["slot"]: q for q in frames[max(0, i-1)]["robots"]}
        fast = np.mean([min(1., math.dist((q["x"], q["y"]), (old[q["slot"]]["x"], old[q["slot"]]["y"]))*job["fps"]/3.) if q["slot"] in old else 0. for q in f["robots"]])
        B = np.array([q["box_amodal"] for q in f["robots"]], float)
        over = np.mean([any(j != k and min(p[2], q[2])-max(p[0], q[0]) > .15*(p[2]-p[0]) and min(p[3], q[3])-max(p[1], q[1]) > .15*(p[3]-p[1]) for k, q in enumerate(B)) for j, p in enumerate(B)])
        weight.append(.4+fast+.8*over)
    span = np.arange(40, len(frames)-40)
    order = span[np.argsort(-np.log(rng.random(len(span)))/np.array(weight)[span])]
    for i in map(int, order):
        if any(abs(i-j) < 4 for j in used):
            continue
        if len(chosen) == a.pictures:
            break
        good = sum(MIN_W <= q["box_amodal"][2]-q["box_amodal"][0] <= MAX_W and q["box_amodal"][0] > 4 and q["box_amodal"][2] < 1916 and q["box_amodal"][1] > 4 and q["box_amodal"][3] < 536
                   for q in frames[i]["robots"])
        if good >= a.at_least and all(abs(i-j) >= a.apart for j in chosen):
            chosen.append(i)
    if len(chosen) < a.pictures:
        print("only", len(chosen), "moments fit")
    slots = [(q["slot"], q["alliance"], q["outer"]) for q in frames[chosen[0]]["robots"]]
    colors = [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [1, 0, 1], [0, 1, 1]]
    old = {r["name"] for r in job["robots"]}
    keys = {n: k for n, k in job["keys"].items() if n not in old and not any(n.startswith(o+"_") for o in old)}
    far = [0, 0, -300., 0, 0, 0]
    bodies, covers, numbers = {}, {}, digits_deck(rng, avoid)
    for n, (slot, alliance, outer) in enumerate(slots):
        bodies[n] = []
        while len(bodies[n]) < a.bodies:
            try:
                b = body(models, rng, alliance, outer, extra, job["floor_balls"]["r"])
            except (ValueError, KeyError) as e:
                print("another model:", str(e)[:90])
                continue
            b["name"] = f"robot_b{n}{len(bodies[n]):02d}"
            bodies[n].append(b)
            covers[b["name"]] = []
    robots, rows = {}, []

    def stand(name, n, parts, mats, i, near):
        if name not in robots:
            robots[name] = dict(name=name, slot=name[6:], id=n+1, team="0", alliance=slots[n][1], parts=parts, joints=[])
            job["materials"].update(mats)
            job["id_colors"][name] = colors[n]
            keys[name] = []
        keys[name] += [[bf[i]-3, *far], [bf[i]-2, *far], *near, [bf[i]+2, *far], [bf[i]+3, *far]]

    for i in sorted(chosen):
        for n, (slot, _, _) in enumerate(slots):
            q = next(q for q in frames[i]["robots"] if q["slot"] == slot)
            b = bodies[n][rng.integers(a.bodies)]
            mine = covers[b["name"]]
            if not mine or mine[-1]["used"] >= a.uses:                 # a new number after a few pictures with the last one
                tag = f"{b['name'][6:]}c{len(mine):02d}"
                mine.append(cover(b, rng, tag, next(numbers)) | dict(name="robot_"+tag, used=0))
            c = mine[-1]
            c["used"] += 1
            turn = float(rng.integers(4))*math.pi/2
            near = []
            three = [next(w for w in frames[f]["robots"] if w["slot"] == slot) for f in (i-1, i, i+1)]
            v = math.dist((three[0]["x"], three[0]["y"]), (three[2]["x"], three[2]["y"]))/2*job["fps"]
            quick = min(float(rng.uniform(1.2, 2.2)), max(1., 5./v)) if v > .3 and rng.random() < .25 else 1.      # some go faster than they did, up to 5 m/s: longer streaks
            for f, w in zip((i-1, i, i+1), three):
                w = {**w, "x": q["x"]+(w["x"]-q["x"])*quick, "y": q["y"]+(w["y"]-q["y"])*quick}
                R = RS.rotation(w["yaw"], w["pitch"], w["roll"])@RS.rotation(turn, 0, 0)
                near.append([bf[f], w["x"], w["y"], w["z"], math.atan2(R[1, 0], R[0, 0]), math.asin(max(-1, min(1, -R[2, 0]))), math.atan2(R[2, 1], R[2, 2])])
            stand(b["name"], n, b["parts"], b["mats"], i, near)
            stand(c["name"], n, c["parts"], c["mats"], i, near)
            R = RS.rotation(q["yaw"], q["pitch"], q["roll"])@RS.rotation(turn, 0, 0)
            at = np.array([q["x"], q["y"], q["z"]])
            uv = SC.project(cam, np.vstack([b["points"], points(c["parts"])])@R.T+at)
            faces = []
            for side, blocks, normal in zip(FACES, c["faces"], sleeve.NORMALS):
                mid = at+R@(normal*b["outer"]/2+[0, 0, .1])
                facing = float((R@normal)@((eye-mid)/np.linalg.norm(eye-mid)))
                faces.append(dict(side=side, facing=round(facing, 3), number=[
                    dict(text=t["text"], u=t["u"], open=own_parts(b["solid"], t["corners"], normal, (eye-at)@R) if facing > 0 else [0]*len(GRID),
                         xyz=np.round(np.array(t["corners"])@R.T+at, 4).tolist()) for t in blocks]))
            rows.append(dict(index=i, robot=c["name"], n=n, alliance=q["alliance"], heading_deg=round(math.degrees(near[1][4]) % 360, 1), x=q["x"], y=q["y"], z=q["z"],
                             speed_fps=round(math.dist(near[0][1:3], near[2][1:3])/2*job["fps"]/.3048, 1), box_whole=np.r_[uv.min(0), uv.max(0)].round(1).tolist(),
                             bumper_uv=q["bumper_uv"], faces=faces, **c["rec"]))
    # only what these moments need: everything else goes
    job["robots"] = list(robots.values())
    # the people beside the field can stand in front of a robot; the audience cannot, and is most of the job's size
    ring = lambda m: -1.5 < m["loc"][0][0] < 18. and -2.5 < m["loc"][0][1] < 11.5 and not m["name"].startswith("arena_person_")
    beside = {m["name"].rsplit("_", 1)[0] for m in job["movers"] if m["name"].endswith("_pelvis") and ring(m)}
    job["movers"] = [m for m in job["movers"] if m["name"].rsplit("_", 1)[0] in beside]
    job["static"] = [s for s in job["static"] if s["kind"] != "person"]
    job.pop("people_meshes", None), job.pop("people_bodies", None)
    job["views"] = []
    job["border_plan"] = SC.render_border(job["camera"], a.percentage)
    print("people beside the field:", len(beside), "; rigid parts", RP.merge_rigid(job))
    text = json.dumps([job["robots"], job["static"], job["movers"]])
    job["materials"] = {n: m for n, m in job["materials"].items() if not n.startswith(("sleeve_", "team_")) or f'"{n}"' in text}
    if a.cad:
        job["cad"]["path"] = a.cad
    out = Path(a.out)
    out.mkdir(parents=True)
    for d in ("tags", "surfaces"):
        subprocess.run(["cp", "-R", str(look/d), str(out/d)], check=True)
    moves, flights, seen = job["movers"], job["flight_balls"], job["visible"]
    for k in range(a.parts):                                         # the pictures in a few smaller jobs: less memory, and a crash costs one of them
        mine = sorted(chosen)[k::a.parts]
        wanted = np.array([bf[i] for i in mine])
        near_f = {int(f)+d for f in wanted for d in range(-3, 4)}
        vis = {n: [f for f in v if f in near_f] for n, v in seen.items()}
        live = {n for n, v in vis.items() if v}
        there = {name for name in robots if any(r[3] > -200 and r[0] in near_f for r in keys[name])}
        part = {**job, "robots": [q for q in job["robots"] if q["name"] in there], "flight_balls": [b for b in flights if b["name"] in live],
                "visible": {n: v for n, v in vis.items() if n in live}, "keys": {}, "movers": []}
        for n, v in keys.items():
            if n in robots:
                if n in there:
                    part["keys"][n] = [r for r in v if r[0] in near_f]
            elif not n.startswith("flight_") or n in live:
                part["keys"][n] = [v[j] for j in around([r[0] for r in v], wanted)]
        for m in moves:
            at = around(m["frames"], wanted)
            part["movers"].append({**m, **{f: [m[f][j] for j in at] for f in ("frames", "loc", "quat")}})
        part["id_colors"] = {n: v for n, v in job["id_colors"].items() if n in there or n not in robots and n not in old}
        (out/f"part{k}.json").write_text(json.dumps(pack(part, wanted.tolist()), separators=(",", ":")))
        (out/f"part{k}.txt").write_text(",".join(map(str, mine)))
    small = {k: job[k] for k in ("camera", "event_look", "match", "fps")}
    (out/"set.json").write_text(json.dumps(dict(match=job["match"], seed=a.seed, camera=cam, event=job["event_look"]["event"], frames=sorted(chosen), source={i: job["source_frames"][i] for i in chosen},
                                                near={i: frames[i-1:i+2] for i in chosen}, slots=[s[0] for s in slots], id_colors=colors, job=small, robots=rows)))
    print(job["match"], len(chosen), "pictures,", len(rows), "robots,", len({r["robot"] for r in rows}), "covers,", len({r["number"] for r in rows}), "numbers;",
          [round((out/f"part{k}.json").stat().st_size/1e6) for k in range(a.parts)], "MB")


def field_picture(job, timing, raw, nearest, cache={}):
    """The render through the broadcast's lens: the 1920 x 540 window the truth is given in."""
    screen = job["camera"].get("screen")
    if "maps" not in cache:
        plan = SC.PinholePlan(**{k: job["camera"]["pinhole"][k] for k in ("width", "height", "f_px", "supersample")})
        mx, my = SC.warp_maps(screen["fitted"], plan, out_size=tuple(screen["size"])) if screen else SC.warp_maps(job["camera"]["fitted"], plan)
        scale, border = float(timing["scale"]), timing.get("border_px")
        size = tuple(timing.get("raster_px") or [int(round(plan.width*scale, 6)), int(round(plan.height*scale, 6))])
        mx, my = SC.raster_maps(mx, my, plan, size, border)
        cache["maps"] = mx.astype(np.float32), my.astype(np.float32)
    out = cv2.remap(raw, *cache["maps"], cv2.INTER_NEAREST if nearest else cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    return out[int(screen["window_y0"]):][:540] if screen else out


def broadcast_look(pictures, crf, folder):
    """Each picture through the video encoder on its own, as a 1920 x 1080 frame with the Ontario profile of finish.py."""
    out = []
    for n, img in enumerate(pictures):
        full = np.zeros((1080, 1920, 3), np.uint8)
        full[:540] = img
        full[540:] = img
        p = folder/f"tmp_{n}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1920x1080", "-framerate", "30", "-i", "-", "-vf",
                        "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-crf", str(crf[n]), "-pix_fmt", "yuv420p", str(p)], input=full.tobytes(), check=True)
        cap = cv2.VideoCapture(str(p))
        ok, got = cap.read()
        cap.release()
        p.unlink()
        assert ok
        out.append(got[:540])
    return out


def streak(meta, r, cam):
    """How far the robot smears in the picture while the shutter is open, in pixels (half a video frame)."""
    slot = meta["slots"][r["n"]]
    p = np.array([[next(q[c] for q in f["robots"] if q["slot"] == slot) for c in "xy"]+[.1] for f in meta["near"][str(r["index"])]])
    went = math.dist(p[0][:2], p[2][:2])/2
    if went < 1e-4:
        return 0.
    uv = SC.project(cam, p[[0, 2]])
    drawn = r["speed_fps"]*.3048/meta["job"]["fps"]                    # some were drawn faster than they went
    return float(np.linalg.norm(uv[1]-uv[0]))/2*drawn/went*.5


def cut(a):
    jd, rd, out = Path(a.job), Path(a.render), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    meta, timing = json.loads((jd/"set.json").read_text()), json.loads((rd/"timing.json").read_text())
    job = meta["job"]
    cam = meta["camera"]
    rng = np.random.default_rng(a.seed)
    base = (job.get("event_look") or {}).get("finish", {})

    def looks():
        """The event's colours with a sharpness, grain and row smear of its own: real crops of this camera run from crisp to soft."""
        if not base:
            return {}
        field = {**base["field"], "soft": float(rng.uniform(.0, .45)), "sharp": float(rng.uniform(.35, 1.1)), "sharp_radius": float(rng.uniform(.9, 1.3)),
                 "grain": float(rng.uniform(1., 2.8)), "quality": 0, "line_mix": float(rng.uniform(.4, .87))}
        common = {**base.get("common", {}), "glow": base.get("common", {}).get("glow", 0)*float(rng.uniform(.2, 1.))}
        if rng.random() < .15:
            field["soft"] = float(rng.uniform(.45, .8))
        if rng.random() < .2:                                        # washed out: less contrast, blacks lifted
            style = {**common, **field}
            k, lift = float(rng.uniform(.7, .92)), float(rng.uniform(8, 36))
            field["gain"] = [v*k for v in style.get("gain", [1., 1., 1.])]
            field["offset"] = [v*k+lift for v in style.get("offset", [0., 0., 0.])]
        return {"common": common, "field": field}
    cols = [np.array(v[::-1])*255 for v in meta["id_colors"]]
    raw, ids = [], []
    drawn = [i for i in meta["frames"] if (rd/f"beauty_{i:05d}.png").exists() and (rd/f"id_{i:05d}.png").exists()]
    print(len(drawn), "of", len(meta["frames"]), "pictures drawn")
    meta["frames"], meta["robots"] = drawn, [r for r in meta["robots"] if r["index"] in drawn]
    for i in drawn:
        img = field_picture(job, timing, cv2.imread(str(rd/f"beauty_{i:05d}.png"), cv2.IMREAD_COLOR), False)
        lab = field_picture(job, timing, cv2.imread(str(rd/f"id_{i:05d}.png")), True)
        near = meta["near"][str(i)]
        moving = FC.velocities(near, 1)
        c = {"robot_"+slot: cols[n] for n, slot in enumerate(meta["slots"])} | {"ball": np.array([255]*3), "tag": np.array([127.5]*3)}
        look = looks()
        raw.append(FC.finish_view(img, look, "field", meta["source"][str(i)], lab, c, moving) if look else img)
        ids.append(lab)
    crf = rng.integers(20, 31, len(raw)).tolist()
    seen = dict(zip(meta["frames"], zip(broadcast_look(raw, crf, out), ids, crf)))
    labels, tiles, blind, dim = [], [], [], []
    for r in sorted(meta["robots"], key=lambda r: (r["index"], r["n"])):
        img, lab, q = seen[r["index"]]
        d = np.abs(lab.astype(int)-cols[r["n"]]).sum(2) < 120
        if d.sum() < 200:
            continue
        ys, xs = np.nonzero(d)
        box = [int(xs.min()), int(ys.min()), int(xs.max())+1, int(ys.max())+1]
        w, h = box[2]-box[0], box[3]-box[1]
        if not MIN_W <= w <= MAX_W:
            continue
        sides = []
        for f in r["faces"]:
            tot = hit = 0
            px = []
            for b in f["number"]:
                g = grid(b["xyz"])
                uv = SC.project(cam, g)
                px.append(SC.project(cam, np.array(b["xyz"])))
                x, y = np.floor(uv).astype(int).T
                inside = (x >= 0) & (y >= 0) & (x < 1920) & (y < 540)
                tot += len(g)
                if f["facing"] > 0:
                    hit += int((d[y[inside], x[inside]] & (np.array(b["open"])[inside] > 0)).sum())
            p = np.vstack(px) if px else None
            sides.append(dict(side=f["side"], facing=f["facing"], number=[b["text"] for b in f["number"]], visible=round(hit/tot, 2) if tot else 0.,
                              px=[round(float(np.ptp(p[:, 0])), 1), round(float(max(np.linalg.norm(q[0]-q[3]) for q in px)), 1)] if px else None))
        mx, my = .15*w, .15*h
        x0, y0, x1, y1 = max(0, int(box[0]-mx)), max(0, int(box[1]-my)), min(1920, int(box[2]+mx+1)), min(540, int(box[3]+my+1))
        name = f"{meta['event']}_{a.seed}_{r['index']:05d}_{r['n']}.png"
        crop = img[y0:y1, x0:x1]
        best = max((s["visible"] for s in sides if s["facing"] > .2), default=0)
        shows = max((s["visible"] for s in sides if s["facing"] > 0), default=0)
        if best < a.min_visible and shows > .02:                     # half hidden: neither a fair example nor an empty one
            continue
        # the best side's digits: width and height in pixels, and how much of a digit the movement smears over
        size = [(s["px"][0]/max(1, sum(map(len, s["number"]))), s["px"][1]) for s in sides if s["px"] and s["visible"] == best and s["facing"] > .2]
        dw, dh = max(size, default=(0., 0.))
        smear = streak(meta, r, cam)
        clear = bool(best >= a.min_visible and dw >= 3.8 and dh >= 6.5 and smear < .85*dw)
        (blind if best < a.min_visible else labels if clear else dim).append((best, crop, dict(file=name, simulated=True, match_poses=meta["match"], readable=bool(best >= a.min_visible), clear=clear, digit_px=[round(dw, 1), round(dh, 1)], smear_px=round(smear, 1), number=r["number"], alliance=r["alliance"], cloth=r["cloth"], box=box, box_whole=r["box_whole"], crop=[x0, y0, x1, y1],
                           heading_deg=r["heading_deg"], bumper_uv=r["bumper_uv"], field_xy_m=[round(r["x"], 3), round(r["y"], 3)], speed_fps=r["speed_fps"],
                           visible=best, sides=sides, style=r["style"], intake_gap_m=r["gap"], model=r["model"], crf=q)))
    keep = min(len(dim), round(len(labels)*a.dim/(1-a.dim)))         # most pictures nobody could read are left out
    print(len(labels), "clear,", len(dim), "too small or smeared, of these kept", keep)
    labels += [dim[i] for i in rng.permutation(len(dim))[:keep]]
    few = min(len(blind), round(len(labels)*a.hidden/(1-a.hidden)))
    labels += [blind[i] for i in rng.permutation(len(blind))[:few]]
    for best, crop, row in labels:
        cv2.imwrite(str(out/row["file"]), crop)
        tiles.append((best, row, crop))
    tiles = [tiles[i] for i in rng.permutation(len(tiles))]
    labels = [row for _, _, row in labels]
    (out/"labels.jsonl").write_text("".join(json.dumps(r)+"\n" for r in labels))
    sheet(tiles[:a.sheet], out/"sheet.jpg")
    print(len(labels), "crops;", "digits", np.bincount([len(r["number"]) for r in labels])[1:].tolist(), "; no readable number on",
          few)


def sheet(tiles, path, cols=8, W=230, H=215):
    font = ImageFont.truetype(SUP+"Arial Bold.ttf", 17)
    small = ImageFont.truetype(SUP+"Arial.ttf", 12)
    n = math.ceil(len(tiles)/cols)
    im = Image.new("RGB", (cols*W, n*(H+42)), (24, 24, 26))
    d = ImageDraw.Draw(im)
    for i, (_, r, crop) in enumerate(tiles):
        x, y = i % cols*W, i//cols*(H+42)
        s = min((W-8)/crop.shape[1], (H-6)/crop.shape[0])
        t = cv2.resize(crop, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)[:, :, ::-1]
        im.paste(Image.fromarray(t), (x+(W-t.shape[1])//2, y+4+(H-6-t.shape[0])//2))
        d.text((x+6, y+H), r["number"], font=font, fill=(255, 120, 110) if r["alliance"] == "red" else (120, 170, 255))
        d.text((x+72, y+H+1), f"{r['box'][2]-r['box'][0]} px, number {round(100*r['visible'])}% seen", font=small, fill=(215, 215, 215))
        d.text((x+6, y+H+20), f"{r['cloth']}, {r['style']['family']}, {r['style']['trim']}, {r['style']['where']}", font=small, fill=(150, 150, 150))
    im.save(path, quality=93)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    j = sub.add_parser("job")
    j.add_argument("--look", required=True)
    j.add_argument("--out", required=True)
    j.add_argument("--pictures", type=int, default=220, help="moments to draw; about 4.6 crops come of each")
    j.add_argument("--at-least", type=int, default=5, help="robots of the wanted size a moment must have")
    j.add_argument("--apart", type=int, default=12, help="pictures between two moments")
    j.add_argument("--bodies", type=int, default=8, help="different machines for each of the six places")
    j.add_argument("--uses", type=int, default=1, help="pictures one number is used in")
    j.add_argument("--seed", type=int, default=1)
    j.add_argument("--percentage", type=int, default=100, help="size it will be drawn at: 100 is 1.3 times the broadcast's own scale")
    j.add_argument("--parts", type=int, default=4, help="write the job in this many smaller parts")
    j.add_argument("--avoid", help="json list of numbers never to use (a reader's test numbers)")
    j.add_argument("--fresh", help="folder of an earlier set of the same match: none of its moments again")
    j.add_argument("--cad", help="path of the field mesh as the drawing machine sees it")
    c = sub.add_parser("cut")
    c.add_argument("--job", required=True)
    c.add_argument("--render", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--seed", type=int, default=1)
    c.add_argument("--min-visible", type=float, default=.35, help="leave out robots whose number shows less than this on its best side")
    c.add_argument("--hidden", type=float, default=.10, help="share of crops with no part of the number showing, marked readable: false")
    c.add_argument("--dim", type=float, default=.12, help="share of crops whose digits are too small or too smeared to read, marked clear: false")
    c.add_argument("--sheet", type=int, default=48)
    a = ap.parse_args()
    (make_job if a.do == "job" else cut)(a)


if __name__ == "__main__":
    main()
