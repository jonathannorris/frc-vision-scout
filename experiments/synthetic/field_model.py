"""The REBUILT (2026) field as a list of drawable primitives, in the pipeline's field frame (metres, z up).

Positions come from the pipeline's own `field_geometry.py`; shapes and sizes of the parts come from the official
sources listed in `data/work/synth_20261212/field_research/FIELD_REFERENCE.md` (game manual section 5, field
drawings); colours were sampled from the real Waterloo broadcast picture. Anything that is an estimate from pictures
rather than a drawing says so beside it.

Everything is built once in an "alliance frame" (own alliance wall at x = 0, the blue layout) and placed for blue as
it is and for red rotated half a turn about the field centre, which is how the real field is laid out.
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from frc_vision_scout import field_geometry as G  # noqa: E402

IN = G.IN
L, W = G.FIELD_LENGTH, G.FIELD_WIDTH
CX, CY = G.CENTER_X, G.CENTER_Y
BALL_D = 5.91 * IN               # FUEL diameter [manual 5.10]
BALL_R = BALL_D / 2

# linear colours; field colours sampled from the Waterloo median picture (sRGB -> linear), see README
MATERIALS = {
    "carpet": dict(color=(0.19, 0.19, 0.18), rough=0.95, carpet=True),      # mottled pile, see the renderer
    "seam_tape": dict(color=(0.03, 0.03, 0.03), rough=0.8),
    "tape_white": dict(color=(0.82, 0.82, 0.80), rough=0.6),
    "tape_red": dict(color=(0.60, 0.04, 0.04), rough=0.6),
    "tape_blue": dict(color=(0.04, 0.10, 0.60), rough=0.6),
    "aluminium": dict(color=(0.62, 0.62, 0.64), rough=0.35, metallic=0.9),
    "steel_dark": dict(color=(0.10, 0.10, 0.11), rough=0.5, metallic=0.6),
    "diamond_plate": dict(color=(0.55, 0.55, 0.57), rough=0.45, metallic=0.8),
    "polycarb": dict(color=(0.80, 0.84, 0.88), rough=0.08, alpha=0.14),
    "station_clear": dict(color=(0.80, 0.84, 0.88), rough=0.05, alpha=0.07),   # driver station sheet: nearly invisible, as in the video
    "polycarb_smoke": dict(color=(0.30, 0.30, 0.32), rough=0.15, alpha=0.45),
    "black": dict(color=(0.012, 0.012, 0.014), rough=0.6),
    "hub_body": dict(color=(0.035, 0.035, 0.045), rough=0.5),
    "dark": dict(color=(0.03, 0.03, 0.035), rough=0.5),
    "red": dict(color=(0.58, 0.07, 0.06), rough=0.45),
    "blue": dict(color=(0.04, 0.13, 0.56), rough=0.45),
    "red_light": dict(color=(0.75, 0.30, 0.27), rough=0.35),
    "blue_light": dict(color=(0.32, 0.40, 0.85), rough=0.35),
    "red_clear": dict(color=(0.75, 0.10, 0.08), rough=0.2, alpha=0.55),
    "blue_clear": dict(color=(0.08, 0.16, 0.75), rough=0.2, alpha=0.55),
    "sign_teal": dict(color=(0.22, 0.33, 0.42), rough=0.5),          # vinyl graphic panels (colour from the picture)
    # The hub's lights, matched by Claude to a Waterloo broadcast frame (README section 8, "The hub's glow"). At the
    # scene's exposure (-5 stops) an emission near 1 adds almost nothing, so the roof panels (_lit) are seen by the
    # venue's light on their colour; the parts inside the funnel (_inner), which that light does not reach, and the
    # diffuser panels (_glow) carry emissions strong enough to show.
    "red_lit": dict(color=(0.90, 0.30, 0.27), rough=0.4, emission=1.2),
    "blue_lit": dict(color=(0.22, 0.40, 1.0), rough=0.4, emission=1.2),
    "red_inner": dict(color=(0.90, 0.30, 0.27), rough=0.4, emission=20.0),
    "blue_inner": dict(color=(0.18, 0.36, 1.0), rough=0.4, emission=28.0),
    "sign_ink": dict(color=(0.02, 0.04, 0.16), rough=0.5),
    "roof_grey": dict(color=(0.62, 0.62, 0.62), rough=0.5),
    "steel_grey": dict(color=(0.33, 0.33, 0.35), rough=0.45, metallic=0.7),
    "red_glow": dict(color=(1.0, 0.75, 0.72), rough=0.4, emission=18.0),    # diffusers: near white, tinted
    "blue_glow": dict(color=(0.60, 0.95, 1.0), rough=0.4, emission=20.0),
    # black cord in a diamond mesh, open between the cords (cell and cord in metres; the real one is about 2 in)
    "net": dict(color=(0.03, 0.03, 0.03), rough=0.9, net=dict(cell=0.04, cord=0.010)),
    "timer_led": dict(color=(0.85, 0.92, 1.0), rough=0.5, emission=30.0),    # the match timer's digits [GM 5.9.1: white]
    "amber_off": dict(color=(0.45, 0.20, 0.03), rough=0.4),                 # a light stack's stop lamp, unlit
    "red_stack": dict(color=(1.0, 0.10, 0.08), rough=0.4, emission=12.0),    # light stacks at each driver station
    "blue_stack": dict(color=(0.10, 0.25, 1.0), rough=0.4, emission=12.0),
    "red_led": dict(color=(1.0, 0.12, 0.08), rough=0.5, emission=30.0),      # team number displays
    "blue_led": dict(color=(0.15, 0.35, 1.0), rough=0.5, emission=30.0),
    "sign_aqua": dict(color=(0.24, 0.50, 0.58), rough=0.5),                 # the game graphic on the tower wall
    "sign_aqua_dark": dict(color=(0.05, 0.16, 0.20), rough=0.5),
    "logo_yellow": dict(color=(0.95, 0.72, 0.08), rough=0.5),
    "logo_orange": dict(color=(0.90, 0.38, 0.05), rough=0.5),
    "logo_rust": dict(color=(0.55, 0.20, 0.04), rough=0.5),
    "bumper_red": dict(color=(0.60, 0.015, 0.02), rough=0.8),
    "bumper_blue": dict(color=(0.015, 0.05, 0.50), rough=0.8),
    "number": dict(color=(0.9, 0.9, 0.9), rough=0.7, emission=0.15),
    "fuel": dict(color=(0.90, 0.78, 0.04), rough=0.6),
    "white_panel": dict(color=(0.85, 0.85, 0.85), rough=0.5),
    "cable_cover": dict(color=(0.85, 0.70, 0.05), rough=0.6),
    "gym_floor": dict(color=(0.37, 0.29, 0.23), rough=0.45),
    "mat": dict(color=(0.02, 0.02, 0.02), rough=0.9),
    "wall": dict(color=(0.015, 0.015, 0.02), rough=0.9),
    "crowd": dict(color=(0.05, 0.05, 0.05), rough=0.9, crowd=True),
    "table": dict(color=(0.01, 0.01, 0.012), rough=0.8),
    "silver": dict(color=(0.5, 0.5, 0.52), rough=0.4, metallic=0.8),
    "poly_grey": dict(color=(0.3, 0.3, 0.32), rough=0.2, alpha=0.5),
    "accent_green": dict(color=(0.05, 0.4, 0.08), rough=0.5),
    "accent_orange": dict(color=(0.7, 0.25, 0.02), rough=0.5),
    "accent_purple": dict(color=(0.25, 0.05, 0.45), rough=0.5),
}


# ------------------------------------------------------------------------------------------------ primitives
def place(al):
    """Alliance frame -> field frame: blue as is, red half a turn about the field centre."""
    if al == "blue":
        return lambda p: [float(p[0]), float(p[1]), float(p[2])]
    return lambda p: [float(L - p[0]), float(W - p[1]), float(p[2])]


def box(name, cx, cy, z0, sx, sy, sz, mat, yaw=0.0, role="field", al="blue"):
    c = place(al)([cx, cy, z0 + sz / 2])
    return dict(kind="box", name=name, loc=c, size=[sx, sy, sz], yaw=yaw, mat=mat, role=role)


def solid(name, verts, faces, mat, role="field", al="blue"):
    """Any solid from corner points and faces; faces are turned to point away from the middle."""
    V = np.array([place(al)(v) for v in verts], float)
    mid = V.mean(0)
    out = []
    for f in faces:
        P = V[list(f)]
        n = np.zeros(3)
        for i in range(len(P)):                                   # Newell's method, works for any flat polygon
            a, b = P[i], P[(i + 1) % len(P)]
            n += np.cross(a, b)
        out.append(list(f) if n @ (P.mean(0) - mid) >= 0 else list(f)[::-1])
    return dict(kind="mesh", name=name, verts=V.tolist(), faces=out, mat=mat, role=role)


def extrude(name, profile, axis, a0, a1, mat, role="field", al="blue"):
    """A flat outline pushed along an axis. axis 'y': outline is (x, z); axis 'x': outline is (y, z);
    axis 'z': outline is (x, y)."""
    def pt(u, v, a):
        return {"y": (u, a, v), "x": (a, u, v), "z": (u, v, a)}[axis]
    n = len(profile)
    verts = [pt(u, v, a0) for u, v in profile] + [pt(u, v, a1) for u, v in profile]
    faces = [list(range(n)), list(range(n, 2 * n))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
    return solid(name, verts, faces, mat, role, al)


def beam(name, p0, p1, t, mat, role="field", al="blue"):
    """A straight square bar of thickness t between two points (poles, braces)."""
    p0, p1 = np.array(p0, float), np.array(p1, float)
    d = (p1 - p0) / np.linalg.norm(p1 - p0)
    u = np.cross(d, [0, 0, 1.0] if abs(d[2]) < 0.95 else [1.0, 0, 0])
    u /= np.linalg.norm(u)
    w = np.cross(d, u)
    ring = [(+u + w), (-u + w), (-u - w), (+u - w)]
    verts = [p0 + r * t / 2 for r in ring] + [p1 + r * t / 2 for r in ring]
    faces = [[0, 1, 2, 3], [4, 5, 6, 7]] + [[i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i] for i in range(4)]
    return solid(name, verts, faces, mat, role, al)


def quad(name, corners, mat, role="field", al="blue", image=None):
    """Flat panel; corners are top-left, top-right, bottom-right, bottom-left seen from the front."""
    c = [place(al)(p) for p in corners]
    d = dict(kind="quad", name=name, corners=c, mat=mat, role=role)
    if image:
        d["image"] = image
    return d


def write_tag_png(tag_id: int, folder: Path, cell: int = 16) -> str:
    """36h11 tag image as printed: 8x8-cell marker with a one-cell white border (8.125 in outside, 6.5 in black)."""
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    m = cv2.aruco.generateImageMarker(d, tag_id, 8 * cell, borderBits=1)
    img = np.full((10 * cell, 10 * cell), 255, np.uint8)
    img[cell:9 * cell, cell:9 * cell] = m
    p = folder / f"tag{tag_id}.png"
    cv2.imwrite(str(p), img)
    return p.name


# ------------------------------------------------------------------------------------------------ dimensions
# Sources: GM = 2026 game manual section; FDD = field dimension drawings sheet; GE-26xxx = element drawing;
# FM = field manual; "picture" = estimated from the Waterloo broadcast. Full list in FIELD_REFERENCE.md.
HX = G.HUB_FROM_WALL                     # alliance wall -> hub centre, 182.11 in [FDD sht 3]
HUB = G.HUB_SIZE                         # 47 in square body [GM 5.4]
HUB_BODY_H = G.HUB_BODY_H                # 49.75 in, where the sloped roof begins [GE-26300 sht 4]
HUB_TOP_H = G.HUB_TOP_H                  # 72 in to the rim of the opening [GE-26300 sht 4]
HUB_HEX = 41.932 * IN                    # hexagonal rim, outside across flats [GE-26300 sht 4]
HUB_ROOF_RISE = 6.0 * IN                 # eave to the flat top: picture, not dimensioned
HUB_ROOF_TOP = 31.0 * IN                 # side of the flat top around the funnel base: picture
HUB_BAND_Z = 38.0 * IN                   # bottom of the black band that carries the tags: picture
NET_TOP = 120.36 * IN                    # [GE-26300 sht 4]
NET_W = 58.41 * IN
NET_OUT = 10.26 * IN                     # beyond the hub's neutral-zone face
BUMP_W, BUMP_D = G.BUMP_W, G.BUMP_D      # 73.0 x 44.40 in [GM 5.5]
BUMP_PEAK = 6.56 * IN                    # ridge, to the sharp peak [GE-26100 sht 2]
BUMP_RAMP_DEG = 15.0
TRENCH_OPEN_W = 50.34 * IN               # guardrail to the base [GM 5.6, FDD sht 8]
TRENCH_OPEN_H = 22.25 * IN               # under the arm
TRENCH_BASE_W = 12.0 * IN                # sheet-metal base beside the bump [FDD sht 4]
TRENCH_D = G.TRENCH_D                    # 47 in along the field
TRENCH_ARM_H = 4.0 * IN                  # arm section, scaled off FDD sht 4 (not printed)
RUNGS = (27.0 * IN, 45.0 * IN, 63.0 * IN)   # rung centres [GE-26500 sht 2]
RUNG_D = 1.66 * IN
RUNG_LEN = 47.0 * IN
DEPOT_W, DEPOT_D = G.DEPOT_W, G.DEPOT_D  # 42 x 27 in [GM 5.7]
DEPOT_TUBE = (3.0 * IN, 1.0 * IN)        # U frame of 3 x 1 in tube [GE-26600]
WALL_PLATE_H = 36.8 * IN                 # diamond plate base [GM 5.9.1]
WALL_H = 78.8 * IN                       # plate + 42 in clear sheet
SPONSOR = (36.9 * IN, 42.9 * IN)         # sponsor panel band, top 42.9 in above the carpet
OUTPOST_W = 49.84 * IN                   # of the end wall, from the guardrail [FDD sht 3]
CARPET_L, CARPET_W = 888.0 * IN, 360.0 * IN   # two 180 x 888 in rolls [FDD FE-2026-01]
N_NEUTRAL = (12, 30)                     # starting fuel block: 71.9 x 181.9 in drawn [FDD sht 3] = 12 x 30 balls
NEUTRAL_GAP = 2.0 * IN                   # left by the divider along the carpet seam [GM 6.3.4.1, picture]
N_DEPOT = (4, 6)                         # 24 per depot [GM 6.3.4]


# ------------------------------------------------------------------------------------------------ elements
def floor():
    """Two grey carpet rolls with a black taped seam down the middle of the field, and the lines."""
    o = [box("carpet", CX, CY, -0.02, CARPET_L, CARPET_W, 0.02, "carpet"),
         box("carpet_seam", CX, CY, 0.0, CARPET_L, 3.0 * IN, 0.0015, "seam_tape"),
         box("centre_line", CX, CY, 0.0, G.TAPE_W, W, 0.002, "tape_white")]
    for k, sgn in (("a", -1), ("b", 1)):                     # fuel staging guide lines, left down in matches [FM 3.13]
        o.append(box(f"fuel_guide_{k}", CX + sgn * 40.0 * IN, CY, 0.0, G.TAPE_W, W, 0.0015, "seam_tape"))   # guardrail to guardrail, as at Waterloo
    for al, mat in (("blue", "tape_blue"), ("red", "tape_red")):
        o.append(box(f"start_line_{al}", CX - 168.0 * IN, CY, 0.0, G.TAPE_W, W, 0.002, mat, al=al))
        o.append(box(f"human_line_{al}", -25.0 * IN, CY, 0.0, G.TAPE_W, W, 0.002, "tape_white", al=al))
    return o


def guardrails():
    """Clear panels in aluminium extrusion, 20 in tall, posts about every 72 in (scaled off FDD sht 3), with feet
    outside the field."""
    o = []
    n = int(round(L / (72 * IN))) + 1
    for nm, y, out in (("far", -0.02, -1), ("near", W + 0.02, 1)):
        o.append(box(f"rail_{nm}_bottom", L / 2, y, 0.0, L, 0.04, 0.05, "aluminium"))
        o.append(box(f"rail_{nm}_panel", L / 2, y, 0.05, L, 0.006, G.GUARDRAIL_H - 0.09, "polycarb"))
        o.append(box(f"rail_{nm}_top", L / 2, y, G.GUARDRAIL_H - 0.04, L, 0.04, 0.04, "aluminium"))
        for i, x in enumerate(np.linspace(0, L, n)):
            o.append(box(f"rail_{nm}_post{i}", x, y, 0.0, 0.04, 0.04, G.GUARDRAIL_H, "aluminium"))
            o.append(box(f"rail_{nm}_foot{i}", x, y + out * 0.22, 0.0, 0.05, 0.40, 0.03, "aluminium"))
    return o


def alliance_wall(al):
    """Three driver stations between the outpost and the far guardrail, with the tower wall among them: diamond
    plate to 36.8 in, clear sheet above, sponsor band, team sign and lights on top [GM 5.9.1]."""
    x = -0.03
    y0 = OUTPOST_W                                           # the outpost takes the first 49.84 in (blue layout)
    yt = W - G.TOWER_RED_Y                                   # tower wall centre
    tw = G.TOWER_W / 2
    o = []
    for k, (a, b) in enumerate(((y0, yt - tw), (yt + tw, W))):          # wall runs either side of the tower wall
        c, w = (a + b) / 2, b - a
        o += [box(f"wall_{al}_plate{k}", x, c, 0.0, 0.02, w, WALL_PLATE_H, "diamond_plate", al=al),
              box(f"wall_{al}_clear{k}", x, c, WALL_PLATE_H, 0.008, w, WALL_H - WALL_PLATE_H - 0.04, "polycarb", al=al),
              box(f"wall_{al}_sponsor{k}", x + 0.012, c, SPONSOR[0], 0.004, w, SPONSOR[1] - SPONSOR[0], "white_panel", al=al),
              box(f"wall_{al}_top{k}", x, c, WALL_H - 0.04, 0.05, w, 0.04, "aluminium", al=al),
              box(f"wall_{al}_shelf{k}", x - 0.17, c, WALL_PLATE_H - 0.03, 12.25 * IN, w - 0.1, 0.03, "aluminium", al=al)]
    posts = [0.0, y0, yt - tw, yt + tw, W] + [yt + tw + (W - yt - tw) * f for f in (1 / 3, 2 / 3)] + [(y0 + yt - tw) / 2]
    for i, y in enumerate(sorted(posts)):
        o.append(box(f"wall_{al}_post{i}", x, y, 0.0, 0.05, 0.05, WALL_H, "aluminium", al=al))
    return o


# Driver stations along the alliance wall, blue layout: (station number, centre across the field), from the clear
# sheets in FIRST's CAD (FE-00012). Station 1 is on the drivers' left as they face the field, station 3 beside the
# outpost [Field Manual fig. 3-16, drawn from behind the wall; GM 5.8: the tower is between stations 2 and 3].
STATIONS = ((1, 7.114), (2, 5.2855), (3, 2.206))
WALL_TOP = 1.984
# The team sign, the timer and the light stack are not in FIRST's public CAD or its drawings; the Field Manual
# (section 3.4.4.2, figures 3-10 to 3-12) shows where they hang, and these sizes are scaled off those figures against
# the 72 in station: sign and timer 0.41 m wide, 0.19 m tall, hung under the top rail on the drivers' side of the
# clear sheet with their centres 0.50 m either side of the station's middle; the light stack hangs at the middle.
SIGN_W, SIGN_H, SIGN_OFF, SIGN_TOP = 0.41, 0.19, 0.50, 1.93
STACK_D, STACK_H = 0.08, 0.22
TOWER_ART = (1.01, 0.85, 1.92)          # the game graphic on the tower wall: width, height, top edge above the carpet
HUB_ART = (0.10, 1.06, 0.29, 0.90)      # on a hub side panel: from the panel's left edge (seen from outside), and heights


def _wall_text(name, body, height, y, z, mat, al, x=-0.0135):
    """Text on the alliance wall, read from the field."""
    s = 1 if al == "blue" else -1                            # read from the field: left to right is +y at the blue wall
    M = np.eye(4)
    M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = [0, s, 0], [0, 0, 1], [s, 0, 0], place(al)([x, y, z])
    return dict(kind="text", name=name, body=body, height=height, matrix=M.tolist(), mat=mat, role="field")


def _digits_height(body):
    """Digit height that fills the display: 4 digits at 115 mm, more characters smaller."""
    width = sum(0.35 if c == ":" else 0.785 for c in body)
    return min(0.115, (SIGN_W - 0.04) / width)


def team_signs(schedule):
    """At each driver station: the team number display at the drivers' left end, the light stack at the middle, and
    in station 2 the match timer at the other end [GM 5.9.1, Field Manual 3.4.4.2]. Seen from the field the number is
    in the alliance colour and the timer is white. schedule: {"red": [team at station 1, 2, 3], "blue": [...]}.
    The timer's text is "00:00" here; build_job sets it frame by frame (timer_text)."""
    o = []
    x, zc = -0.04, SIGN_TOP - SIGN_H / 2                     # under the rail, behind the clear sheet
    for al in ("blue", "red"):
        for (n, y), team in zip(STATIONS, schedule[al]):
            o.append(box(f"team_sign_{al}{n}_case", x, y + SIGN_OFF, SIGN_TOP - SIGN_H, 0.05, SIGN_W, SIGN_H, "black", al=al))
            o.append(_wall_text(f"team_sign_{al}{n}_number", str(team), _digits_height(str(team)), y + SIGN_OFF, zc, f"{al}_led", al))
            z = SIGN_TOP + 0.02 - STACK_H                    # two alliance lamps over the amber stop lamp, which is off in play
            seg = (STACK_H - 0.02) / 3
            o.append(box(f"team_sign_{al}{n}_stack_stop", x, y, z, STACK_D, STACK_D, seg, "amber_off", al=al))
            o.append(box(f"team_sign_{al}{n}_stack", x, y, z + seg + 0.01, STACK_D, STACK_D, 2 * seg, f"{al}_stack", al=al))
            o.append(box(f"team_sign_{al}{n}_stack_cap", x, y, z + 3 * seg + 0.01, STACK_D, STACK_D, 0.01, "black", al=al))
            if n == 2:
                o.append(box(f"match_timer_{al}_case", x, y - SIGN_OFF, SIGN_TOP - SIGN_H, 0.05, SIGN_W, SIGN_H, "black", al=al))
                o.append(_wall_text(f"match_timer_{al}_digits", "00:00", _digits_height("00:00"), y - SIGN_OFF, zc, "timer_led", al))
    return o


def timer_text(frame, events, fps):
    """What the match timer shows at a source frame: time left in the period, as mm:ss [GM 5.9.1; FIRST's photo
    full-field-high4.jpg shows "00:20" before a match]."""
    if frame < events["match_start"]:
        left = 20
    elif frame < events["auto_end"]:
        left = min(int(np.ceil((events["auto_end"] - frame) / fps)), 20)
    elif frame < events["teleop_start"]:
        left = 0
    else:
        left = max(int(np.ceil((events["match_end"] - frame) / fps)), 0)
    return f"{left // 60:02d}:{left % 60:02d}"


def field_graphics(art, out=0.012):
    """The printed graphics, as pictures: the game graphic on each tower wall and on the two side panels of each hub,
    and the sponsor band of each driver station. art: the texture names field_art.write() returned."""
    o = []
    w, h, top = TOWER_ART
    yb = W - G.TOWER_RED_Y
    for al in ("blue", "red"):
        o.append(quad(f"{al}_tower_graphic", [(out, yb - w / 2, top), (out, yb + w / 2, top), (out, yb + w / 2, top - h),
                                              (out, yb - w / 2, top - h)], None, al=al, image=art["tower"]))
        for n, y in STATIONS:
            hw = 1.778 / 2                                   # 70 in panel [CAD GE-26901]
            o.append(quad(f"wall_{al}_sponsor_art{n}", [(out, y - hw, SPONSOR[1]), (out, y + hw, SPONSOR[1]),
                                                         (out, y + hw, SPONSOR[0]), (out, y - hw, SPONSOR[0])], None, al=al, image=art["sponsor"]))
        u0, u1, z0, z1 = HUB_ART
        half = 1.182 / 2                                     # the side panel [CAD GE-26305]
        for s, nm in ((1, "near"), (-1, "far")):             # seen from outside, left to right runs along -s * x
            y = CY + s * (HUB / 2 + out)
            xa, xb = HX + s * (half - u0), HX + s * (half - u1)
            o.append(quad(f"{al}_hub_graphic_{nm}", [(xa, y, z1), (xb, y, z1), (xb, y, z0), (xa, y, z0)], None, al=al, image=art["hub"]))
    return o


def tower_graphic(out=0.004):
    """The game graphic on the tower wall behind the rungs: an aqua panel with a darker edge, a block mark and the
    word, drawn after FIRST's photo red-tower.jpg (a stand-in for the real artwork, not a copy of it)."""
    yb, hw = W - G.TOWER_RED_Y, G.TOWER_W / 2
    o = []
    for al in ("blue", "red"):
        n = f"{al}_tower_graphic"

        def q(tag, h0, h1, z0, z1, mat, d):                  # a panel from h0 to h1 across (seen from the field) and z0..z1
            x = out + d
            return quad(f"{n}_{tag}", [(x, yb + h0, z1), (x, yb + h1, z1), (x, yb + h1, z0), (x, yb + h0, z0)], mat, al=al)

        def poly(tag, pts, mat, d):
            x = out + d
            return quad(f"{n}_{tag}", [(x, yb + h, z) for h, z in pts], mat, al=al)
        o.append(q("edge", -hw + 0.05, hw - 0.05, 0.96, 1.95, "sign_aqua_dark", 0.0))
        o.append(q("panel", -hw + 0.085, hw - 0.085, 0.995, 1.915, "sign_aqua", 0.001))
        c, zc, r = 0.0, 1.60, 0.17                           # the block mark: a cube seen corner on
        a = 0.866 * r
        o.append(poly("top", [(c, zc + r), (c + a, zc + r / 2), (c, zc), (c - a, zc + r / 2)], "logo_yellow", 0.002))
        o.append(poly("left", [(c - a, zc + r / 2), (c, zc), (c, zc - r), (c - a, zc - r / 2)], "logo_orange", 0.002))
        o.append(poly("right", [(c, zc), (c + a, zc + r / 2), (c + a, zc - r / 2), (c, zc - r)], "logo_rust", 0.002))
        p = place(al)([out + 0.003, yb, 1.21])
        s = 1 if al == "blue" else -1
        M = np.eye(4)
        M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = [0, s, 0], [0, 0, 1], [s, 0, 0], p
        o.append(dict(kind="text", name=f"{n}_word", body="REBUILT", height=0.15, matrix=M.tolist(), mat="sign_ink", role="field"))
    return o


def hub(al):
    """Blue layout: +x is the neutral-zone side, -x the alliance wall side."""
    h, zb = HUB / 2, HUB_BODY_H
    n = f"{al}_hub"
    o = [box(n + "_skirt", HX, CY, 0.0, HUB, HUB, 0.10, "steel_grey", al=al)]
    for i, (sx, sy) in enumerate(((1, 1), (1, -1), (-1, 1), (-1, -1))):
        o.append(box(f"{n}_post{i}", HX + sx * (h - 0.025), CY + sy * (h - 0.025), 0.10, 0.05, 0.05, zb - 0.10, "steel_grey", al=al))
    for s, nm in ((1, "near"), (-1, "far")):                 # faces that look at the guardrails: black, teal graphic
        y = CY + s * h
        o.append(box(f"{n}_side_{nm}", HX, y - s * 0.005, 0.10, HUB, 0.01, zb - 0.10, "black", al=al))
        a, b = HX + s * 0.50, HX - s * 0.50
        yq = y + s * 0.003
        o.append(quad(f"{n}_sign_{nm}", [(a, yq, 0.92), (b, yq, 0.92), (b, yq, 0.22), (a, yq, 0.22)], "sign_teal", al=al))
    for s, nm in ((1, "neutral"), (-1, "alliance")):         # the other two: clear below a black band
        x = HX + s * (h - 0.005)
        o.append(box(f"{n}_clear_{nm}", x, CY, 0.10, 0.008, HUB - 0.1, HUB_BAND_Z - 0.10, "polycarb", al=al))
        o.append(box(f"{n}_band_{nm}", x, CY, HUB_BAND_Z, 0.01, HUB, zb - HUB_BAND_Z, "black", al=al))
    # ramp inside that feeds the exits on the neutral-zone side, seen through the clear panels
    o.append(quad(n + "_ramp", [(HX - h + 0.05, CY + h - 0.05, 0.85), (HX - h + 0.05, CY - h + 0.05, 0.85),
                                (HX + h - 0.05, CY - h + 0.05, 0.22), (HX + h - 0.05, CY + h - 0.05, 0.22)], "white_panel", al=al))
    # roof: light panels sloping in from the eave to a flat alliance-coloured top, light bar along each eave
    t, zt = HUB_ROOF_TOP / 2, zb + HUB_ROOF_RISE
    eave = [(HX + sx * h, CY + sy * h, zb) for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
    top = [(HX + sx * t, CY + sy * t, zt) for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
    o.append(solid(n + "_roof", eave + top, [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [0, 3, 2, 1]], f"{al}_light", al=al))   # alliance-coloured at Waterloo (picture); drawings show light panels
    o.append(box(n + "_roof_top", HX, CY, zt, HUB_ROOF_TOP, HUB_ROOF_TOP, 0.006, al, al=al))
    for i, (cx, cy, sx, sy) in enumerate(((HX, CY + h, 40 * IN, 0.04), (HX, CY - h, 40 * IN, 0.04),
                                          (HX + h, CY, 0.04, 40 * IN), (HX - h, CY, 0.04, 40 * IN))):
        o.append(box(f"{n}_lightbar{i}", cx, cy, zb - 0.02, sx, sy, 0.04, f"{al}_glow", al=al))
    # funnel: six clear panels widening up to the hexagonal rim, a corner pointing along the field
    r_top = HUB_HEX / 2 / np.cos(np.pi / 6)
    r_bot = t * 0.95
    ang = np.arange(6) * np.pi / 3
    rim = [(HX + r_top * np.cos(q), CY + r_top * np.sin(q), HUB_TOP_H) for q in ang]
    low = [(HX + r_bot * np.cos(q), CY + r_bot * np.sin(q), zt) for q in ang]
    for i in range(6):
        j = (i + 1) % 6
        o.append(quad(f"{n}_funnel{i}", [rim[i], rim[j], low[j], low[i]], "polycarb", al=al))
        o.append(beam(f"{n}_rim{i}", rim[i], rim[j], 0.02, "aluminium", al=al))
    # backstop net on the neutral-zone side: two slanted poles from the upper corners, dark net between them
    xf = HX + h
    tops = []
    for i, s in enumerate((1, -1)):
        p0, p1 = (xf, CY + s * h, zb), (xf + NET_OUT, CY + s * NET_W / 2, NET_TOP)
        o.append(beam(f"{n}_net_pole{i}", p0, p1, 0.035, "steel_grey", al=al))
        f = (HUB_TOP_H - zb) / (NET_TOP - zb)
        tops.append((p1, tuple(np.array(p0) + f * (np.array(p1) - np.array(p0)))))
    o.append(beam(n + "_net_bar", tops[0][0], tops[1][0], 0.03, "steel_grey", al=al))
    o.append(quad(n + "_net", [tops[0][0], tops[1][0], tops[1][1], tops[0][1]], "net", al=al))
    return o


def hub_net_panels():
    """The net behind each hub's opening as three flat sheets: one across the back, on the neutral-zone side, and one
    down each side under the slanted poles. Pole positions from FIRST's CAD (GE-26324, GE-26326, GE-26330); the CAD's
    own net part is a decoration that does not hang like this, so it is left out. shot_sim.py stops balls on the same
    three sheets."""
    u0, u1, v, z0 = 0.174, 0.855, 0.706, 1.665
    z1 = 1.317 + 2.0 * u1
    o = []
    for al in ("blue", "red"):
        n = f"{al}_hub_net"
        o.append(quad(n + "_back", [(HX + u1, CY - v, z1), (HX + u1, CY + v, z1), (HX + u1, CY + v, z0), (HX + u1, CY - v, z0)], "net", al=al))
        for tag, s in (("near", 1), ("far", -1)):
            o.append(solid(f"{n}_side_{tag}", [(HX + u0, CY + s * v, z0), (HX + u1, CY + s * v, z0), (HX + u1, CY + s * v, z1)],
                           [[0, 1, 2]], "net", al=al))
    return o


def hub_sign_text(out=0.006):
    """The word on the teal graphic on the two hub faces that look at the guardrails. out: how far off the face."""
    o = []
    for al in ("blue", "red"):
        cx = place(al)([HX, CY, 0.0])[0]
        for s, nm in ((1, "near"), (-1, "far")):             # near: faces +y, read from the camera side
            M = np.eye(4)
            M[:3, 0], M[:3, 1], M[:3, 2] = [-s, 0, 0], [0, 0, 1], [0, s, 0]
            M[:3, 3] = [cx, CY + s * (HUB / 2 + out), 0.58]
            o.append(dict(kind="text", name=f"{al}_hub_word_{nm}", body="REBUILT", height=0.13, matrix=M.tolist(),
                          mat="sign_ink", role="field"))
    return o


def bump(al, side):
    """Ridge-shaped ramp between the hub and the trench base: two 15 degree ramps meeting on the hub's line."""
    s = 1 if side == "near" else -1
    y0, y1 = sorted((CY + s * HUB / 2, CY + s * (HUB / 2 + BUMP_W)))
    half = BUMP_D / 2
    lip = BUMP_PEAK - half * np.tan(np.radians(BUMP_RAMP_DEG))          # 0.61 in
    prof = [(HX - half, 0.0), (HX - half, lip), (HX, BUMP_PEAK), (HX + half, lip), (HX + half, 0.0)]
    return [extrude(f"{al}_bump_{side}", prof, "y", y0, y1, al, al=al)]


# ------------------------------------------------------------------------------------------------ the bumps' surface
# One description of the bumps' top for everything that stands or rolls on them: the robots' ride (ride_sim), the
# fuel on the floor (fuel_sim) and in flight (shot_sim), and the checks (ball_cut_check.py). It is the shape drawn by
# bump() above and the one in FIRST's CAD (GE-26100, "Bump Plastic"): measured on the converted CAD mesh on 19 Dec
# 2026, the two ramp faces lie within 0.005 in of this profile, the ridge is sharp at 6.56 in, the lip at the foot is a
# vertical step of 0.61 in, and each bump runs from the hub's face 73 in toward the guardrail (to the trench base).
BUMP_HALF = BUMP_D / 2                                              # ridge line to the foot, along the field
BUMP_LIP = BUMP_PEAK - BUMP_HALF * np.tan(np.radians(BUMP_RAMP_DEG))   # 0.61 in, the step at the foot


def bump_ramp(dx):
    """Height of a ramp face at distance dx (m, 0 to BUMP_HALF) from the ridge line. ride_sim uses the same expression."""
    return BUMP_LIP + (BUMP_PEAK - BUMP_LIP) * (1 - dx / BUMP_HALF)


def bump_spans():
    """The four bumps on the floor plan: (ridge x, y0, y1), y0 < y1, both alliances."""
    out = []
    for xc in (HX, L - HX):
        for s in (-1, 1):
            y0, y1 = sorted((CY + s * HUB / 2, CY + s * (HUB / 2 + BUMP_W)))
            out.append((xc, y0, y1))
    return out


def _span_d(y, y0, y1):
    return np.maximum(np.maximum(y0 - y, y - y1), 0.0)


def bump_surface(x, y):
    """Height of the drawn surface (carpet or bump top) at floor point (x, y), m; 0 off the bumps."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    h = np.zeros(np.broadcast(x, y).shape)
    for xc, y0, y1 in bump_spans():
        u = np.abs(x - xc)
        on = (u <= BUMP_HALF) & (y >= y0) & (y <= y1)
        h = np.where(on, np.maximum(h, bump_ramp(np.minimum(u, BUMP_HALF))), h)
    return h


def ball_rest_height(x, y, r=BALL_R):
    """Height of the centre of a ball of radius r standing at floor point (x, y) on the carpet or a bump, m: the
    lowest centre height at which it touches and does not cut the bump (its faces, the ridge, the lip's edge at the
    foot and the ends). r on the flat carpet. A ball on a ramp face sits r / cos(15 deg) above the face below its
    centre; against the foot it rests on the lip's edge."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    z = np.full(np.broadcast(x, y).shape, float(r))
    th = np.radians(BUMP_RAMP_DEG)
    s, c = np.sin(th), np.cos(th)
    for xc, y0, y1 in bump_spans():
        dy = _span_d(y, y0, y1)
        near = (dy < r) & (np.abs(x - xc) < BUMP_HALF + r)
        if not near.any():
            continue
        rr = np.sqrt(np.maximum(r * r - dy * dy, 0.0))               # the ball's circle in the bump's end plane
        u = np.abs(x - xc)                                            # the profile is symmetric about the ridge
        cand = [np.full(z.shape, -np.inf)]
        for vu, vz in ((0.0, BUMP_PEAK), (BUMP_HALF, BUMP_LIP)):     # the ridge and the lip's edge
            d = u - vu
            cand.append(np.where(np.abs(d) <= rr, vz + np.sqrt(np.maximum(rr * rr - d * d, 0.0)), -np.inf))
        uf = u - rr * s                                               # foot of the contact on the face
        cand.append(np.where((uf >= 0) & (uf <= BUMP_HALF), bump_ramp(np.clip(uf, 0, BUMP_HALF)) + rr * c, -np.inf))
        zc = np.max(np.stack(cand), axis=0)
        z = np.where(near, np.maximum(z, zc), z)
    return z


def ball_rest_grad(x, y, r=BALL_R, e=1e-3):
    """Slope (dz/dx, dz/dy) of ball_rest_height, by central differences over e metres."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    return ((ball_rest_height(x + e, y, r) - ball_rest_height(x - e, y, r)) / (2 * e),
            (ball_rest_height(x, y + e, r) - ball_rest_height(x, y - e, r)) / (2 * e))


def near_bump(x, y, margin=BALL_R):
    """True where floor point (x, y) is on a bump or within margin of one (where ball_rest_height can exceed r)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    m = np.zeros(np.broadcast(x, y).shape, bool)
    for xc, y0, y1 in bump_spans():
        m |= (np.abs(x - xc) < BUMP_HALF + margin) & (y > y0 - margin) & (y < y1 + margin)
    return m


class BallSurface:
    """The floor as a ball of radius r feels it, for fuel_sim.py and shot_sim.py: the height its centre rests at, the
    slope of that, and where the bumps are near enough to matter."""

    def __init__(self, r=BALL_R):
        self.r = float(r)

    def height(self, x, y):
        return ball_rest_height(x, y, self.r)

    def grad(self, x, y):
        return ball_rest_grad(x, y, self.r)

    def height_grad(self, x, y, e=1e-3):
        """Evaluate the same five rolling samples in one pass over the field."""
        x, y = np.asarray(x, float), np.asarray(y, float)
        if x.shape != y.shape:
            x, y = np.broadcast_arrays(x, y)
        z, xp, xm, yp, ym = self.height(np.stack((x, x+e, x-e, x, x)), np.stack((y, y, y, y+e, y-e)))
        return z, (xp-xm)/(2*e), (yp-ym)/(2*e)

    def near(self, x, y):
        return near_bump(x, y, self.r + 0.01)


def bump_cut(p, r=BALL_R):
    """How deep a ball of radius r centred at p (..., 3) cuts into a bump, m (0 or less: clear). Exact for the drawn
    shape: each bump is its 5-sided profile (floor, lip, ridge, lip, floor) swept across its width."""
    p = np.asarray(p, float)
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    best = np.full(x.shape, -np.inf)
    poly = np.array([(-BUMP_HALF, 0.0), (-BUMP_HALF, BUMP_LIP), (0.0, BUMP_PEAK), (BUMP_HALF, BUMP_LIP), (BUMP_HALF, 0.0)])
    for xc, y0, y1 in bump_spans():
        u = x - xc
        # signed distance to the convex profile in the (u, z) plane: inside negative
        dist_out = np.full(x.shape, np.inf)
        inside_d = np.full(x.shape, -np.inf)
        for i in range(len(poly)):
            a, b = poly[i], poly[(i + 1) % len(poly)]
            ab = b - a
            t = np.clip(((u - a[0]) * ab[0] + (z - a[1]) * ab[1]) / (ab @ ab), 0, 1)
            dist_out = np.minimum(dist_out, np.hypot(u - a[0] - t * ab[0], z - a[1] - t * ab[1]))
            n = np.array([-ab[1], ab[0]]) / np.hypot(*ab)             # outward (the polygon runs clockwise)
            inside_d = np.maximum(inside_d, (u - a[0]) * n[0] + (z - a[1]) * n[1])
        d_xz = np.where(inside_d <= 0, inside_d, dist_out)
        dy = np.maximum(y0 - y, y - y1)                               # signed: inside the width negative
        out = np.where((d_xz > 0) | (dy > 0), np.hypot(np.maximum(d_xz, 0), np.maximum(dy, 0)), np.maximum(d_xz, dy))
        best = np.maximum(best, r - out)
    return best


# ------------------------------------------------------------------------------------------------ the field's other solids
# What else a ball on the floor or in flight meets, beside the hubs, the bumps and the field's edge: one description for
# the fuel (fuel_sim, shot_sim with build_job --fuel-floor field), the robots (contact_sim's trench bases) and the
# checks. Measured on FIRST's converted field CAD on 19 Dec 2026 (the parts drawn when a job renders with the CAD), red
# instances in the field frame, m; the blue ones are the same turned half a turn about the field's centre, as place()
# turns a whole alliance.
#  - Trench base (GE-26200, the fixed and hinged assemblies' skirts): a closed sheet-metal box beside each bump's outer
#    end, TRENCH_D x TRENCH_BASE_W on the floor (as trench() and contact_sim had it; the CAD agrees within 1 mm), its
#    skirts down to the carpet. Its roof slopes from 8.5 in at the two ends up to 19.84 in beside the riser (22.25 in,
#    the arm's foot, 6 in along the field). A ball cannot pass through or under it: it stops against it. The bump's
#    own frame (GE-26103 to -26109) runs on under it, hidden.
#  - Trench arm over the trench opening (GE-26223), 22.03 to 26.25 in up, and its tag mount above (to 40.25 in).
#  - Depot (GE-26601): a U of 3 x 1 in tube lying on the carpet, top 1.12 in up. A ball can roll over it if fast enough,
#    rest against it, or sit on its 3 in wide top.
#  - Tower base (GE-26501): a plate 0.20 in thick, 46 x 39 in, its two long edges and the angle under each upright
#    0.275 in; each upright stands between two 1.57 in gussets (a block a ball stops against).
#  - The alliance wall's faces at the tower (lower plastic, GE-26505) and the outpost (lower panel, GE-26002) stand 1 to
#    2 mm inside the field's end line L.
TRENCH_ROOF_END = 8.5 * IN               # the trench base's roof at its two ends
TRENCH_ROOF_TOP = 19.84 * IN             # ... and at its highest, beside the riser
TRENCH_ROOF_SLOPE = 22.2 * IN            # rise per metre toward the riser (8.5 to 19 in over 0.47 m)
TRENCH_RISER = (0.0765, 22.25 * IN)      # half length along the field, height
TRENCH_ARM_Z = (22.03 * IN, 26.25 * IN)
STEPS_RED = (                            # (x0, y0, x1, y1, top) parts low enough to roll onto, red, field frame
    (15.396, 3.828, L, 4.819, 0.200 * IN),                   # tower base plate (runs on under the wall)
    (15.396, 3.825, L, 3.844, 0.275 * IN), (15.396, 4.803, L, 4.819, 0.275 * IN),     # its long edges
    (15.396, 3.844, 15.5615, 3.872, 0.275 * IN), (15.396, 3.918, 15.5615, 3.946, 0.275 * IN),   # angles by the
    (15.396, 4.701, 15.5615, 4.729, 0.275 * IN), (15.396, 4.775, 15.5615, 4.803, 0.275 * IN),   # uprights
    (15.855, 1.571, 15.931, 2.638, 1.12 * IN),               # depot front tube
    (15.931, 1.571, L, 1.6472, 1.12 * IN), (15.931, 2.5618, L, 2.638, 1.12 * IN),       # depot side tubes
)
WALLS_RED = (                            # (x0, y0, x1, y1) parts a ball stops against, red, field frame
    (15.3964, 3.872, 15.5615, 3.918), (15.3964, 4.729, 15.5615, 4.775),  # tower uprights with their gussets
    (16.539, 3.704, L + 0.10, 4.943),                        # the tower's lower plastic
    (16.540, 6.778, L + 0.10, 8.029),                        # the outpost's lower panel
)
TOWER_UPRIGHT_H = 72.12 * IN


def _turn(rect):
    """A red floor-plan rectangle (x0, y0, x1, y1, ...) turned to the blue alliance's."""
    x0, y0, x1, y1, *rest = rect
    return (L - x1, W - y1, L - x0, W - y0, *rest)


def trench_bases(al):
    """The two trench bases of an alliance as (centre x, centre y, half x, half y, name): what contact_sim keeps the
    robots out of, and what ball_walls() keeps the balls out of."""
    P = place(al)
    out = []
    for side, s in (("near", 1), ("far", -1)):
        rail = CY + s * W / 2
        inner = rail - s * TRENCH_OPEN_W
        x, y, _ = P([HX, inner - s * TRENCH_BASE_W / 2, 0.0])
        out.append((x, y, TRENCH_D / 2, TRENCH_BASE_W / 2, f"{al}_trench_base_{side}"))
    return out


def ball_steps():
    """Low parts a ball can roll onto, both alliances: [(x0, y0, x1, y1, top height)]."""
    return [s for s in STEPS_RED] + [_turn(s) for s in STEPS_RED]


def ball_walls():
    """Parts a ball on the floor stops against, both alliances (the hubs aside): [(x0, y0, x1, y1)]."""
    out = []
    for al in ("blue", "red"):
        out += [(x - hx, y - hy, x + hx, y + hy) for x, y, hx, hy, _ in trench_bases(al)]
    return out + [w for w in WALLS_RED] + [_turn(w) for w in WALLS_RED]


def flight_solids():
    """Parts a ball in flight bounces off (the hubs aside), both alliances: [(x0, y0, x1, y1, z0, z1, xc, e, k)], a
    box from z0 to its roof, the roof min(z1, e + k (half length - |x - xc|)): the trench bases' sloping roofs (k > 0),
    the risers, arms and tag mounts, the tower uprights."""
    out = []
    hr, zr = TRENCH_RISER
    for al in ("blue", "red"):
        for x, y, hx, hy, _ in trench_bases(al):
            out.append((x - hx, y - hy, x + hx, y + hy, 0.0, TRENCH_ROOF_TOP, x, TRENCH_ROOF_END, TRENCH_ROOF_SLOPE))
            out.append((x - hr, y - hy, x + hr, y + hy, 0.0, zr, x, zr, 0.0))
            rail = 0.0 if y < CY else W                     # the arm spans the opening, base to guardrail
            y0, y1 = sorted((rail, y - hy if y < CY else y + hy))
            out.append((x - hr, y0, x + hr, y1, TRENCH_ARM_Z[0], TRENCH_ARM_Z[1], x, TRENCH_ARM_Z[1], 0.0))
            ym = (y0 + y1) / 2                              # the tag mount on top of the arm, mid-opening
            out.append((x - 0.037, ym - 0.146, x + 0.037, ym + 0.146, TRENCH_ARM_Z[1], 40.25 * IN, x, 40.25 * IN, 0.0))
    for w in WALLS_RED[:2]:
        for x0, y0, x1, y1 in (w, _turn(w)):
            out.append((x0, y0, x1, y1, 0.0, TOWER_UPRIGHT_H, (x0 + x1) / 2, TOWER_UPRIGHT_H, 0.0))
    return out


def _rect_d(x, y, x0, y0, x1, y1):
    return np.hypot(np.maximum(np.maximum(x0 - x, x - x1), 0.0), np.maximum(np.maximum(y0 - y, y - y1), 0.0))


_STEPS = np.asarray(ball_steps()).T


def step_rest_height(x, y, r=BALL_R):
    """Height of a ball's centre resting on or against the low parts (ball_steps), m; r where none is near. A ball whose
    centre is over a part sits on its top; one beside it, closer than r, rests on its top edge."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    # Evaluate all 20 rectangles together for simulation batches. Bound
    # the temporaries for callers passing entire histories or grids.
    batch = np.broadcast(x, y)
    if batch.size <= 8192:
        x0, y0, x1, y1, h = _STEPS.reshape(5, -1, *([1]*batch.ndim))
        d = _rect_d(x, y, x0, y0, x1, y1)
        z = np.where(d < r, h + np.sqrt(np.maximum(r * r - d * d, 0.0)), -np.inf)
        return np.maximum(r, z.max(axis=0))
    z = np.full(batch.shape, float(r))
    for x0, y0, x1, y1, h in ball_steps():
        d = _rect_d(x, y, x0, y0, x1, y1)
        z = np.maximum(z, np.where(d < r, h + np.sqrt(np.maximum(r * r - d * d, 0.0)), -np.inf))
    return z


def near_steps(x, y, margin=BALL_R):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if x.ndim == y.ndim == 1 and max(x.size, y.size) <= 8192:
        x0, y0, x1, y1, _ = _STEPS[:, :, None]
        return np.any((x > x0-margin) & (x < x1+margin) & (y > y0-margin) & (y < y1+margin), axis=0)
    m = np.zeros(np.broadcast(x, y).shape, bool)
    for x0, y0, x1, y1, _ in ball_steps():
        m |= (x > x0 - margin) & (x < x1 + margin) & (y > y0 - margin) & (y < y1 + margin)
    return m


def step_met(x, y, r=BALL_R):
    """Height of the highest edge a ball at (x, y) touches (a low part's top or the bumps' lip), m; 0 if none."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    h = np.where(near_bump(x, y, r), BUMP_LIP, 0.0)
    for x0, y0, x1, y1, t in ball_steps():
        h = np.where(_rect_d(x, y, x0, y0, x1, y1) < r, np.maximum(h, t), h)
    return h


class FieldSurface(BallSurface):
    """The floor as a ball feels it with the bumps and the low parts (depots, tower bases): BallSurface plus
    step_rest_height. keep(x, y): the share of a rolling ball's speed kept on meeting the edge it touches there,
    1 - (5/7) h / r for an edge h high (0.85 for the bumps' lip, 0.73 for a depot tube, 0.95 for the tower plate)."""

    steps = True

    def height(self, x, y):
        return np.maximum(ball_rest_height(x, y, self.r), step_rest_height(x, y, self.r))

    def grad(self, x, y, e=1e-3):
        x, y = np.asarray(x, float), np.asarray(y, float)
        return ((self.height(x + e, y) - self.height(x - e, y)) / (2 * e),
                (self.height(x, y + e) - self.height(x, y - e)) / (2 * e))

    def near(self, x, y):
        return near_bump(x, y, self.r + 0.01) | near_steps(x, y, self.r + 0.01)

    def keep(self, x, y):
        return 1.0 - (5.0 / 7.0) * np.minimum(step_met(x, y, self.r), self.r) / self.r


def trench(al, side):
    """A steel base beside the bump (47 x 12 in, sloped front and back) with one aluminium tube arm lying on it and
    reaching over the opening to the guardrail, where a small levelling foot holds its end. The two tags stand back
    to back in a grey mount on top of the arm. Robots drive under the arm; nothing else is in the opening.
    Scoring-table side: fixed arm, 6 x 4 in tube with black bracket plates. Other side: hinged arm, 4 x 4 in tube on
    a grey pivot [GM 5.6; GE-26201, GE-26202, GE-26224, GE-26214]."""
    s = 1 if side == "near" else -1                          # "near" = the camera side at Waterloo = hinged
    rail = CY + s * W / 2
    inner = rail - s * TRENCH_OPEN_W                         # guardrail-side face of the base
    outer = inner - s * TRENCH_BASE_W
    n = f"{al}_trench_{side}"
    y0, y1 = sorted((inner, outer))
    hb, ht = TRENCH_D / 2, 7.0 * IN                          # top length scaled off the render, not printed
    prof = [(HX - hb, 0.0), (HX + hb, 0.0), (HX + ht, TRENCH_OPEN_H), (HX - ht, TRENCH_OPEN_H)]
    o = [extrude(n + "_base", prof, "y", y0, y1, al, al=al)]
    fixed = side == "far"
    aw = (6.0 if fixed else 4.0) * IN
    a0, a1 = sorted((rail - s * 0.02, outer))
    o.append(box(n + "_arm", HX, (a0 + a1) / 2, TRENCH_OPEN_H, aw, a1 - a0, TRENCH_ARM_H, al, al=al))
    o.append(box(n + "_foot", HX, rail - s * 0.07, 0.0, 0.03, 0.03, TRENCH_OPEN_H, "aluminium", al=al))
    ym = (inner + outer) / 2
    if fixed:
        for k, sx in enumerate((-1, 1)):
            o.append(box(f"{n}_bracket{k}", HX + sx * (aw / 2 + 0.003), ym, TRENCH_OPEN_H - 4.0 * IN, 0.005, TRENCH_BASE_W,
                         8.0 * IN, "black", al=al))
    else:
        o.append(box(n + "_pivot", HX, ym, TRENCH_OPEN_H + TRENCH_ARM_H, 6.0 * IN, 8.0 * IN, 3.0 * IN, "steel_grey", al=al))
    yt = inner + s * 24.97 * IN                              # tag centre from the base's inner face [GE-26202 sht 2]
    t = 2 * abs(G.TAGS[17][0] - HX)                          # 2.95 in between the two tag faces
    o.append(box(n + "_tag_mount", HX, yt, TRENCH_OPEN_H + TRENCH_ARM_H, t * 0.8, 0.22, 3.6 * IN, "steel_grey", al=al))
    return o


def tower(al):
    yb = W - G.TOWER_RED_Y                                   # tower centre across the field, blue layout
    off = G.TOWER_UPRIGHT_GAP / 2 + G.TOWER_UPRIGHT_T / 2
    ux = G.TOWER_UPRIGHT_X                                   # as the pipeline has it (see README: 3.5 in question)
    n = f"{al}_tower"
    o = [box(n + "_base", 5.13 * IN + G.TOWER_BASE_D / 2, yb, 0.0, G.TOWER_BASE_D, G.TOWER_BASE_W, 0.25 * IN, "black", al=al)]
    for k, s in (("near", 1), ("far", -1)):
        o.append(box(f"{n}_upright_{k}", ux, yb + s * off, 0.25 * IN, G.TOWER_UPRIGHT_DEPTH, G.TOWER_UPRIGHT_T,
                     G.TOWER_UPRIGHT_H, al, al=al))
        o.append(beam(f"{n}_support_{k}", (ux, yb + s * off, 39.0 * IN), (0.0, yb + s * off, 39.0 * IN), 0.05, "aluminium", al=al))
    for i, z in enumerate(RUNGS):
        o.append(box(f"{n}_rung{i}", ux, yb, z - RUNG_D / 2, RUNG_D, RUNG_LEN, RUNG_D, al, al=al))
    # the tower wall: black lower panel with the two tags, black upper panel with the teal graphic [GE-26500]
    ya, yc = yb - G.TOWER_W / 2, yb + G.TOWER_W / 2
    o.append(box(n + "_wall_low", -0.02, yb, 0.0, 0.02, G.TOWER_W, 36.0 * IN, "black", al=al))
    o.append(box(n + "_wall_up", -0.02, yb, 36.0 * IN, 0.02, G.TOWER_W, 78.25 * IN - 36.0 * IN, "black", al=al))
    o.append(box(n + "_wall_top", -0.02, yb, 78.25 * IN - 0.04, 0.05, G.TOWER_W, 0.04, "aluminium", al=al))
    return o


def depot(al):
    """U-shaped frame of 3 x 1 in tube on the carpet, open towards the alliance wall [GE-26600]."""
    yb = W - G.DEPOT_RED_Y
    tw, th = DEPOT_TUBE
    return [box(f"{al}_depot_front", DEPOT_D - tw / 2, yb, 0.0, tw, DEPOT_W, th, al, al=al),
            box(f"{al}_depot_side0", (DEPOT_D - tw) / 2, yb - DEPOT_W / 2 + tw / 2, 0.0, DEPOT_D - tw, tw, th, al, al=al),
            box(f"{al}_depot_side1", (DEPOT_D - tw) / 2, yb + DEPOT_W / 2 - tw / 2, 0.0, DEPOT_D - tw, tw, th, al, al=al)]


def outpost(al):
    """Corner station for the human player: a clear wall with a floor-level corral opening, a chute opening above
    it, the sloped chute full of fuel behind, and a low clear corral on the floor outside [GM 5.9.2, GE-26000]."""
    yc = 26.22 * IN                                          # opening centre from the guardrail (blue layout)
    n = f"{al}_outpost"
    x = -0.03
    o = [box(n + "_wall", x, OUTPOST_W / 2, 35.13 * IN, 0.008, OUTPOST_W, WALL_H - 35.13 * IN - 0.04, "polycarb", al=al),
         box(n + "_wall_mid", x, OUTPOST_W / 2, 8.88 * IN, 0.008, OUTPOST_W, 28.13 * IN - 8.88 * IN, "polycarb", al=al),
         box(n + "_frame_low", x, OUTPOST_W / 2, 0.0, 0.05, OUTPOST_W, 1.88 * IN, "aluminium", al=al),
         box(n + "_frame_a", x, OUTPOST_W / 2, 8.88 * IN - 0.03, 0.05, OUTPOST_W, 0.03, "aluminium", al=al),
         box(n + "_frame_b", x, OUTPOST_W / 2, 28.13 * IN - 0.03, 0.05, OUTPOST_W, 0.03, "aluminium", al=al),
         box(n + "_frame_c", x, OUTPOST_W / 2, 35.13 * IN, 0.05, OUTPOST_W, 0.03, "aluminium", al=al),
         box(n + "_frame_top", x, OUTPOST_W / 2, WALL_H - 0.04, 0.05, OUTPOST_W, 0.04, "aluminium", al=al),
         box(n + "_pipe", x, yc, 1.88 * IN, RUNG_D, RUNG_D, 7.0 * IN, "aluminium", al=al)]
    for i, y in enumerate((0.0, OUTPOST_W)):
        o.append(box(f"{n}_post{i}", x, y, 0.0, 0.05, 0.05, WALL_H, "aluminium", al=al))
    for k, tid in enumerate((29, 30)):                       # dark plate behind each tag, as at Waterloo (picture)
        ty, tz = G.TAGS[tid][1], G.TAGS[tid][2]
        o.append(quad(f"{n}_tag_plate{k}", [(0.003, ty + 0.17, tz + 0.21), (0.003, ty - 0.17, tz + 0.21),
                                             (0.003, ty - 0.17, tz - 0.21), (0.003, ty + 0.17, tz - 0.21)], "black", al=al))
    # chute: 15 degrees up and away from the wall, 24 fuel staged in it
    cw, clen, tan = 31.8 * IN, 0.95, np.tan(np.radians(15.0))
    z0 = 28.13 * IN
    o.append(solid(n + "_chute", [(x, yc - cw / 2, z0), (x, yc + cw / 2, z0), (x - clen, yc + cw / 2, z0 + clen * tan),
                                  (x - clen, yc - cw / 2, z0 + clen * tan), (x, yc - cw / 2, z0 - 0.02), (x, yc + cw / 2, z0 - 0.02),
                                  (x - clen, yc + cw / 2, z0 + clen * tan - 0.02), (x - clen, yc - cw / 2, z0 + clen * tan - 0.02)],
                   [[0, 1, 2, 3], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]], "polycarb_smoke", al=al))
    for i in range(24):
        d = 0.10 + (i // 5) * BALL_D * 1.01
        c = place(al)([x - d, yc + ((i % 5) - 2) * BALL_D * 1.01, z0 + d * tan + BALL_R])
        o.append(dict(kind="ball", name=f"{n}_fuel{i}", loc=c, r=BALL_R, mat="fuel", role="field"))
    # corral outside the field: 35.8 x 37.6 in, 8.13 in clear walls
    kw, kd, kh = 35.8 * IN, 37.6 * IN, 8.13 * IN
    o += [box(n + "_corral_back", x - kd, yc, 0.0, 0.006, kw, kh, "polycarb", al=al),
          box(n + "_corral_s0", x - kd / 2, yc - kw / 2, 0.0, kd, 0.006, kh, "polycarb", al=al),
          box(n + "_corral_s1", x - kd / 2, yc + kw / 2, 0.0, kd, 0.006, kh, "polycarb", al=al)]
    return o


def tags(tag_dir: Path):
    o = []
    s, sp = 8.125 * IN / 2, G.TAG_PANEL / 2
    for tid, (x, y, z, yaw) in G.TAGS.items():
        n = np.array([np.cos(np.radians(yaw)), np.sin(np.radians(yaw)), 0.0])
        left, up, c = np.array([n[1], -n[0], 0.0]), np.array([0, 0, 1.0]), np.array([x, y, z])

        def q(h, off):
            cc = c + off * n
            return [(cc + h * left + h * up).tolist(), (cc - h * left + h * up).tolist(),
                    (cc - h * left - h * up).tolist(), (cc + h * left - h * up).tolist()]   # tl, tr, br, bl
        o.append(dict(kind="quad", name=f"tag{tid}_panel", corners=q(sp, 0.006), mat="white_panel", role="field"))
        o.append(dict(kind="quad", name=f"tag{tid}", corners=q(s, 0.008), image=write_tag_png(tid, tag_dir), role="field",
                      idkey="tag"))
    return o


# ------------------------------------------------------------------------------------------------ fuel
def settle_fuel(pen):
    """Lay out the 360 central balls after the two rails and divider lift.

    Each half of the reset pen has 180 balls. Start with roughly parallel
    rows, relax the centres against each other and the guides. Use a
    separate seed so the depot layout and robot design do not change.
    """
    from scipy.optimize import minimize
    from scipy.spatial.distance import pdist

    rng = np.random.default_rng(pen["seed"])
    span_x, span_y = np.asarray(pen["span_in"],float)*IN
    box = np.array([span_x,(span_y-NEUTRAL_GAP)/2])
    if not (0 < span_x <= 72*IN and 0 < span_y <= 206*IN):
        raise ValueError("Expected a reset rectangle up to 72 by 206 in")
    nx,ny = N_NEUTRAL
    if ny % 2:
        raise ValueError("Unequal reset halves")
    n = nx*(ny//2)
    lo,hi = np.triu_indices(n,1)

    def contact(q):
        p = q.reshape(-1,2)
        delta = p[lo]-p[hi]
        sq = np.einsum("ij,ij->i",delta,delta)
        near = sq < diameter**2
        d = np.sqrt(sq[near]+1.e-20)
        overlap = d-diameter
        normal = (overlap/d)[:,None]*delta[near]
        g = np.zeros_like(p)
        np.add.at(g,lo[near],normal)
        np.add.at(g,hi[near],-normal)
        return .5*(overlap@overlap),g.ravel()

    # Optimise in ball diameters, keeping centres half a diameter
    # away from the boundaries. Leave a little margin for roundoff.
    free = box/BALL_D-1
    bounds = [(-v/2,v/2) for v in free]*n
    rows = np.mgrid[0:nx,0:ny//2].reshape(2,-1).T
    target = (rows/[nx-1,ny//2-1]-.5)*free
    result = []
    for side in (-1,1):
        for _ in range(6):
            p = target + rng.normal(0,.192,size=target.shape)
            for diameter in (.978,1.002):
                sol = minimize(contact,p.ravel(),method="L-BFGS-B",jac=True,bounds=bounds,
                               options=dict(gtol=1e-8,ftol=1e-11,maxiter=480))
                p = sol.x.reshape(-1,2)
            if pdist(p).min() > 1.0001:
                break
        else:
            raise ValueError("Fuel does not fit in the reset pen without overlap")
        p = p*BALL_D + [CX,CY + side*(box[1]+NEUTRAL_GAP)/2]
        result.extend([[float(x),float(y),BALL_R] for x,y in p])
    return result


def starting_fuel(rng=None, jitter=0.003):
    """Floor fuel as staged before the match: the block in the neutral zone (12 x 30, split by the divider gap
    along the carpet seam) and 24 in each depot. Returns [[x, y, z], ...]. The outposts' fuel is in their chutes
    and preloads are in the robots."""
    rng = rng or np.random.default_rng(0)
    pts = []
    nx, ny = N_NEUTRAL
    for i in range(nx):
        for j in range(ny):
            y = (j - (ny - 1) / 2) * BALL_D
            pts.append([CX + (i - (nx - 1) / 2) * BALL_D, CY + y + np.sign(y) * NEUTRAL_GAP / 2])
    dx, dy = N_DEPOT
    yb = W - G.DEPOT_RED_Y
    for al in ("blue", "red"):
        for i in range(dx):
            for j in range(dy):
                p = place(al)([BALL_R + 0.01 + i * BALL_D * 0.99, yb + (j - (dy - 1) / 2) * BALL_D, 0])
                pts.append(p[:2])
    pts = np.array(pts) + rng.normal(0, jitter, (len(pts), 2))
    return [[float(a), float(b), BALL_R] for a, b in pts]


# ------------------------------------------------------------------------------------------------ venue
def venue_waterloo():
    """Surroundings as seen in the Waterloo broadcast: a light wooden floor around the carpet, the scoring table on
    the far side, dark mats and cable covers on the camera side. Estimated from the picture, not surveyed."""
    v = "venue"
    return [box("gym_floor", CX, CY, -0.05, 70, 44, 0.02, "gym_floor", role=v),
            box("near_mats", CX, CY + CARPET_W / 2 + 8.0, -0.03, 70, 16, 0.02, "mat", role=v),
            box("scoring_table", CX, -3.3, 0.0, 9.5, 0.8, 0.76, "table", role=v),
            box("table_top", CX, -3.3, 0.76, 9.5, 0.8, 0.02, "white_panel", role=v),
            box("back_wall", CX, -9.5, 0.0, 70, 0.3, 6.0, "wall", role=v),
            box("stands", CX, -8.0, 0.0, 60, 2.0, 1.2, "crowd", role=v)] + \
           [box(f"cable_cover{i}", x, W + 0.80, 0.0, 0.9, 0.35, 0.03, "cable_cover", role=v)
            for i, x in enumerate(np.linspace(1.2, L - 1.2, 9))] + \
           [o for k, x in enumerate((HX - 0.80, L - HX + 0.80)) for o in (          # a display on a stand by each trench
               box(f"display{k}_post", x, W + 0.32, 0.0, 0.04, 0.04, 0.95, "black", role=v),
               box(f"display{k}", x, W + 0.32, 0.95, 0.50, 0.10, 0.32, "white_panel", role=v),
               box(f"display{k}_screen", x, W + 0.375, 0.98, 0.42, 0.004, 0.26, "steel_dark", role=v))]


def field_scene(tag_dir: Path) -> list[dict]:
    o = floor() + guardrails()
    for al in ("blue", "red"):
        o += alliance_wall(al) + hub(al) + tower(al) + depot(al) + outpost(al)
        for side in ("near", "far"):
            o += bump(al, side) + trench(al, side)
    return o + tags(tag_dir)
