"""REBUILT (FRC 2026) field geometry in the WPILib blue-origin frame (metres).

Frame: origin at the blue ALLIANCE WALL's right-hand corner as seen from the blue driver
stations, +x toward the red alliance wall, +y to the left (seen from blue), z up.
In the WPILib layout +y = 0 is the scoring-table side of the field (blue OUTPOST / red DEPOT side).

Every number below is taken from one of these sources (no invented dimensions):

[WPILIB]  WPILib AprilTag field layout, welded field, allwpilib v2026.2.2
          https://raw.githubusercontent.com/wpilibsuite/allwpilib/v2026.2.2/apriltag/src/main/native/resources/edu/wpi/first/apriltag/2026-rebuilt-welded.json
          (field length 16.541 m, width 8.069 m, 32 tag poses)
[MANUAL]  2026 FRC Game Manual (REBUILT), section 5 "ARENA"
          https://firstfrc.blob.core.windows.net/frc2026/Manual/HTML/2026GameManual.htm
[DWG]     2026 Field Dimension Drawings, FE-2026 rev B sheet 3 "Reference dimensions: welded perimeter"
          and sheet 11 (AprilTag table)
          https://firstfrc.blob.core.windows.net/frc2026/FieldAssets/2026-field-dimension-dwgs.pdf
[ACCEPT]  2026 Field Acceptance Checklist - Welded Field (v1, 2026-02-27)
          https://firstfrc.blob.core.windows.net/frc2026/FieldAssets/2026-field-acceptance-welded.pdf
"""
from __future__ import annotations

import numpy as np

from ..parts import IN, rect

SOURCES = {
    "WPILIB": "https://raw.githubusercontent.com/wpilibsuite/allwpilib/v2026.2.2/apriltag/src/main/native/resources/edu/wpi/first/apriltag/2026-rebuilt-welded.json",
    "MANUAL": "https://firstfrc.blob.core.windows.net/frc2026/Manual/HTML/2026GameManual.htm",
    "DWG": "https://firstfrc.blob.core.windows.net/frc2026/FieldAssets/2026-field-dimension-dwgs.pdf",
    "ACCEPT": "https://firstfrc.blob.core.windows.net/frc2026/FieldAssets/2026-field-acceptance-welded.pdf",
}

# ---- overall field ---------------------------------------------------------------------------
FIELD_LENGTH = 16.541            # [WPILIB] field.length (651.22 in to diamond plate [DWG])
FIELD_WIDTH = 8.069              # [WPILIB] field.width (317.69 in [DWG])
CENTER_X = FIELD_LENGTH / 2      # CENTER LINE, white 2 in tape, bisects NEUTRAL ZONE [MANUAL 5.3]
CENTER_Y = FIELD_WIDTH / 2
TAPE_W = 2.0 * IN                # line tape width [MANUAL 5.3]
GUARDRAIL_H = 20.0 * IN          # guardrail height [MANUAL 5.2]

# ---- AprilTags: id -> (x, y, z, yaw_deg)  [WPILIB]; 36h11, 8.125 in panel, 6.5 in black square
TAG_SIZE = 6.5 * IN              # black-square edge (8.125 in tag incl. white border [MANUAL 5.11])
TAG_PANEL = 10.5 * IN            # polycarbonate panel the tag is centred on [MANUAL 5.11]
TAGS = {
    1: (11.877980, 7.424776, 0.889000, 180),
    2: (11.915419, 4.638040, 1.123950, 90),
    3: (11.311865, 4.390238, 1.123950, 180),
    4: (11.311865, 4.034638, 1.123950, 180),
    5: (11.915419, 3.431235, 1.123950, 270),
    6: (11.877980, 0.644500, 0.889000, 180),
    7: (11.952884, 0.644500, 0.889000, 0),
    8: (12.271019, 3.431235, 1.123950, 270),
    9: (12.519177, 3.679038, 1.123950, 0),
    10: (12.519177, 4.034638, 1.123950, 0),
    11: (12.271019, 4.638040, 1.123950, 90),
    12: (11.952884, 7.424776, 0.889000, 0),
    13: (16.533317, 7.403313, 0.552450, 180),
    14: (16.533317, 6.971513, 0.552450, 180),
    15: (16.532962, 4.323563, 0.552450, 180),
    16: (16.532962, 3.891763, 0.552450, 180),
    17: (4.663084, 0.644500, 0.889000, 0),
    18: (4.625619, 3.431235, 1.123950, 270),
    19: (5.229174, 3.679038, 1.123950, 0),
    20: (5.229174, 4.034638, 1.123950, 0),
    21: (4.625619, 4.638040, 1.123950, 90),
    22: (4.663084, 7.424776, 0.889000, 0),
    23: (4.588180, 7.424776, 0.889000, 180),
    24: (4.270019, 4.638040, 1.123950, 90),
    25: (4.021861, 4.390238, 1.123950, 180),
    26: (4.021861, 4.034638, 1.123950, 180),
    27: (4.270019, 3.431235, 1.123950, 270),
    28: (4.588180, 0.644500, 0.889000, 180),
    29: (0.007747, 0.665963, 0.552450, 0),
    30: (0.007747, 1.097763, 0.552450, 0),
    31: (0.008077, 3.745713, 0.552450, 0),
    32: (0.008077, 4.177513, 0.552450, 0),
}
WALL_FEET = {al: tuple(f"{al}_upright_{p}_bottom" for p in ("near", "far")) for al in ("red", "blue")}      # hand-read points at the foot of what stands at each wall
WALL_TAGS = {"red": (13, 14, 15, 16), "blue": (29, 30, 31, 32)}      # on the alliance walls, two pairs each: what field.check_walls judges a fit by

# ---- HUB [MANUAL 5.4], [DWG] sheet 3, [ACCEPT] ------------------------------------------------
HUB_SIZE = 47.0 * IN             # 47 x 47 in footprint [MANUAL 5.4][DWG]
HUB_FROM_WALL = 182.11 * IN      # wall -> hub centre [DWG sheet 3]; tags 18/21 x = 4.6256 [WPILIB]
HUB_TOP_H = 72.0 * IN            # carpet -> top edge of opening, 72 in [MANUAL 5.4][ACCEPT]
HUB_BODY_H = 49.75 * IN          # height of the 47x47 in box body (funnel/net sit above it)
                                 # [DWG] HUB GE-26300 sheet 4 "(49.75)"
HUB_BLUE = (HUB_FROM_WALL, CENTER_Y)
HUB_RED = (FIELD_LENGTH - HUB_FROM_WALL, CENTER_Y)

# ---- BUMP [MANUAL 5.5]: 73.0 in wide (y), 44.4 in deep (x), 6.513 in tall, centred on the hub x,
# spanning from the hub side plastic outward 73 in ([ACCEPT] "hub side plastic to trench base 6ft1in")
BUMP_W = 73.0 * IN
BUMP_D = 44.4 * IN
BUMP_H = 6.513 * IN

# ---- TRENCH [MANUAL 5.6]: 47.0 in deep (x), 40.25 in tall, from the guardrail to the bump
TRENCH_D = 47.0 * IN
TRENCH_H = 40.25 * IN
TRENCH_INNER_Y = (158.84 - 23.5 - 73.0) * IN  # = 62.34 in from guardrail to trench/bump boundary

# ---- TOWER [MANUAL 5.8], [DWG] sheet 3 (tower centre 11.38 in off the field centreline),
#      [ACCEPT] (40 in wall -> near side of upright)
TOWER_W = 49.25 * IN
TOWER_D = 45.0 * IN
TOWER_H = 78.25 * IN
TOWER_BASE_W = 39.0 * IN
TOWER_BASE_D = 45.18 * IN
TOWER_UPRIGHT_GAP = 32.25 * IN   # between uprights [MANUAL]
TOWER_UPRIGHT_T = 1.5 * IN       # upright thickness (y) [MANUAL]
TOWER_UPRIGHT_DEPTH = 3.5 * IN   # upright depth (x) [MANUAL]
TOWER_UPRIGHT_H = 72.1 * IN      # upright height above the tower base [MANUAL]
TOWER_UPRIGHT_X = 40.0 * IN + TOWER_UPRIGHT_DEPTH / 2  # wall -> upright centre [ACCEPT]+[MANUAL]
TOWER_RED_Y = 170.22 * IN        # = tag 15 y (centred tag) [DWG sheet 3, 11.38 in from centre]
TOWER_BLUE_Y = FIELD_WIDTH - TOWER_RED_Y  # = tag 31 y (point symmetric field)

# ---- DEPOT [MANUAL 5.7]: 42 in wide (y) x 27 in deep (x) along the alliance wall;
#      centre 75.93 in from field centreline [DWG sheet 3]
DEPOT_W = 42.0 * IN
DEPOT_D = 27.0 * IN
DEPOT_RED_Y = (158.84 - 75.93) * IN
DEPOT_BLUE_Y = FIELD_WIDTH - DEPOT_RED_Y

# ---- OUTPOST [MANUAL 5.9.2]: 32 in wide floor opening centred on tag 13 (red) / 29 (blue)
OUTPOST_OPEN_W = 32.0 * IN
OUTPOST_RED_Y = TAGS[13][1]
OUTPOST_BLUE_Y = TAGS[29][1]

# ---- zones along the field length [MANUAL 5.3] ------------------------------------------------
# ALLIANCE ZONE: 158.6 in deep from the alliance wall, includes the ROBOT STARTING LINE.
ALLIANCE_ZONE_DEPTH = 158.6 * IN
# NEUTRAL ZONE: "formed by the BUMPS, TRENCHES, HUBS, and guardrails". The manual states it is
# 283 in deep, but the drawings put the neutral-side faces of hub/trench 120 in from the centreline
# ([DWG] sheet 3 "(120.00)"; [ACCEPT] centreline tape -> hub polycarbonate 9ft11in), i.e. 240 in deep.
# We use the drawing geometry (hub centre + 23.5 in).
NEUTRAL_HALF = CENTER_X - (HUB_FROM_WALL + HUB_SIZE / 2)


def zone_bounds() -> dict[str, tuple[float, float]]:
    L = FIELD_LENGTH
    a = ALLIANCE_ZONE_DEPTH
    n0, n1 = CENTER_X - NEUTRAL_HALF, CENTER_X + NEUTRAL_HALF
    return {
        "blue_alliance_zone": (0.0, a),
        "blue_hub_bump_trench": (a, n0),     # band occupied by HUB/BUMPS/TRENCHES (no manual name)
        "neutral_zone": (n0, n1),
        "red_hub_bump_trench": (n1, L - a),
        "red_alliance_zone": (L - a, L),
    }


def elements() -> dict[str, dict]:
    """Footprints (and heights) of fixed field elements: name -> {poly (N,2), h, alliance}."""
    L, W = FIELD_LENGTH, FIELD_WIDTH
    out = {}
    for al, (hx, hy) in (("blue", HUB_BLUE), ("red", HUB_RED)):
        out[f"{al}_hub"] = dict(poly=rect(hx, hy, HUB_SIZE, HUB_SIZE), h=HUB_BODY_H, alliance=al)
        for side, s in (("far", -1), ("near", 1)):
            yb = hy + s * (HUB_SIZE / 2 + BUMP_W / 2)
            out[f"{al}_bump_{side}"] = dict(poly=rect(hx, yb, BUMP_D, BUMP_W), h=BUMP_H, alliance=al)
            yt = TRENCH_INNER_Y / 2 if s < 0 else W - TRENCH_INNER_Y / 2
            out[f"{al}_trench_{side}"] = dict(poly=rect(hx, yt, TRENCH_D, TRENCH_INNER_Y), h=TRENCH_H,
                                              alliance=al)
    out["blue_tower"] = dict(poly=rect(TOWER_D / 2, TOWER_BLUE_Y, TOWER_D, TOWER_W), h=TOWER_H, alliance="blue")
    out["red_tower"] = dict(poly=rect(L - TOWER_D / 2, TOWER_RED_Y, TOWER_D, TOWER_W), h=TOWER_H, alliance="red")
    out["blue_depot"] = dict(poly=rect(DEPOT_D / 2, DEPOT_BLUE_Y, DEPOT_D, DEPOT_W), h=1.125 * IN, alliance="blue")
    out["red_depot"] = dict(poly=rect(L - DEPOT_D / 2, DEPOT_RED_Y, DEPOT_D, DEPOT_W), h=1.125 * IN, alliance="red")
    return out


def tower_uprights(alliance: str) -> dict[str, np.ndarray]:
    """Upright centre (x, y) for 'near' (larger y) and 'far' upright."""
    off = TOWER_UPRIGHT_GAP / 2 + TOWER_UPRIGHT_T / 2
    if alliance == "red":
        x, y = FIELD_LENGTH - TOWER_UPRIGHT_X, TOWER_RED_Y
    else:
        x, y = TOWER_UPRIGHT_X, TOWER_BLUE_Y
    return {"near": np.array([x, y + off]), "far": np.array([x, y - off])}


# what a robot on the floor cannot be inside of: (centre x, centre y, half side) of square boxes (track.hub_boxes)
SOLIDS = [(*HUB_BLUE, HUB_SIZE / 2), (*HUB_RED, HUB_SIZE / 2)]
# elements too low to hide a rail or the floor behind them; height that hides, where it is not the element's "h"
LOW = ("bump", "depot")
SPANS: dict = {}               # line -> the part of it that is there (field_geometry.LINES); not named: all of it
NO_LINE = ()                  # lines this field does not have
HIDES_TO = {"hub": HUB_TOP_H}


def landmark(key: str) -> np.ndarray:
    """This field's own hand-picked landmarks: <red|blue>_upright_<near|far>_<bottom|top>."""
    p = key.split("_")
    if p[1] == "upright":
        xy = tower_uprights(p[0])[p[2]]
        z = 0.25 * IN + (TOWER_UPRIGHT_H if p[3] == "top" else 0.0)
        return np.array([xy[0], xy[1], z])
    raise KeyError(key)


# thin upright posts drawn on the camera overlay: (x, y, height)
POSTS = [(p[0], p[1], TOWER_UPRIGHT_H) for al in ("red", "blue") for p in tower_uprights(al).values()]


def draw_more(ax, RED, BLUE, lw, show_labels) -> None:
    """The small parts and the labels of this field on field.draw_field's top-down drawing."""
    L, W = FIELD_LENGTH, FIELD_WIDTH
    for al in ("red", "blue"):
        for p in tower_uprights(al).values():
            ax.plot(*p, "s", color=RED if al == "red" else BLUE, ms=3, zorder=7)
    # outpost openings on the alliance walls
    for x, y, c in ((L, OUTPOST_RED_Y, RED), (0.0, OUTPOST_BLUE_Y, BLUE)):
        ax.plot([x, x], [y - OUTPOST_OPEN_W / 2, y + OUTPOST_OPEN_W / 2], color="#ffbf00", lw=lw * 4, zorder=7)
    if show_labels:
        kw = dict(ha="center", va="center", fontsize=7, zorder=8)
        ax.text(*HUB_RED, "HUB", color="w", **kw)
        ax.text(*HUB_BLUE, "HUB", color="w", **kw)
        ax.text(L - 2.0, W - 0.25, "RED ALLIANCE ZONE", color=RED, **kw)
        ax.text(2.0, W - 0.25, "BLUE ALLIANCE ZONE", color=BLUE, **kw)
        ax.text(CENTER_X, W - 0.25, "NEUTRAL ZONE", color="0.25", **kw)
        for hub in (HUB_RED, HUB_BLUE):
            for yy, lab in ((0.8, "TRENCH"), (2.5, "BUMP"), (W - 2.5, "BUMP"), (W - 0.8, "TRENCH")):
                ax.text(hub[0], yy, lab, rotation=90, ha="center", va="center", fontsize=6, color="0.2", zorder=8,
                        bbox=dict(fc="w", ec="none", alpha=0.6, pad=0.5))
        ax.text(L - 0.9, TOWER_RED_Y, "TOWER", color=RED, rotation=90, **kw)
        ax.text(0.9, TOWER_BLUE_Y, "TOWER", color=BLUE, rotation=90, **kw)
        ax.text(L - 0.6, DEPOT_RED_Y, "DEPOT", rotation=90, **kw)
        ax.text(0.6, DEPOT_BLUE_Y, "DEPOT", rotation=90, **kw)
        ax.text(L + 0.25, OUTPOST_RED_Y, "OUTPOST", rotation=90, fontsize=6, ha="center", va="center", zorder=8)
        ax.text(-0.25, OUTPOST_BLUE_Y, "OUTPOST", rotation=90, fontsize=6, ha="center", va="center", zorder=8)
        ax.text(CENTER_X, -0.25, "far side (scoring table, y = 0)", fontsize=7, ha="center", va="center")
        ax.text(0.0, -0.25, "origin", fontsize=6, ha="center", va="center", color=BLUE)
