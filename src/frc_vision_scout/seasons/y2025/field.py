"""REEFSCAPE (FRC 2025) field in the WPILib blue-origin frame (metres).

[WPILIB]  AprilTag layout, welded field, allwpilib v2025.3.2, 2025-reefscape-welded.json (17.548 x 8.052 m, 22 tags). The AndyMark field differs
          by up to 7 cm at the processors (tags 3, 16) and 3 cm at the coral stations.
[TAGS]    worked out from the tag places, no drawing read
[LOOK]    estimated, only used to keep line traces off the element or to draw it
"""
from __future__ import annotations

import numpy as np

from ..parts import IN, rect

SOURCES = {"WPILIB": "https://raw.githubusercontent.com/wpilibsuite/allwpilib/v2025.3.2/apriltag/src/main/native/resources/edu/wpi/first/apriltag/2025-reefscape-welded.json"}
FIELD_LENGTH, FIELD_WIDTH = 17.548, 8.052      # [WPILIB]
CENTER_X, CENTER_Y = FIELD_LENGTH / 2, FIELD_WIDTH / 2
GUARDRAIL_H = 20.0 * IN                        # the perimeter all recent fields share (2026 manual 5.2)
TAG_SIZE = 6.5 * IN
TAGS = {                                       # [WPILIB]
    1: (16.697198, 0.655320, 1.485900, 126), 2: (16.697198, 7.396480, 1.485900, 234), 3: (11.560810, 8.055610, 1.301750, 270),
    4: (9.276080, 6.137656, 1.867916, 0, 30), 5: (9.276080, 1.914906, 1.867916, 0, 30),
    6: (13.474446, 3.306318, 0.308102, 300), 7: (13.890498, 4.025900, 0.308102, 0), 8: (13.474446, 4.745482, 0.308102, 60),
    9: (12.643358, 4.745482, 0.308102, 120), 10: (12.227306, 4.025900, 0.308102, 180), 11: (12.643358, 3.306318, 0.308102, 240),
    12: (0.851154, 0.655320, 1.485900, 54), 13: (0.851154, 7.396480, 1.485900, 306),
    14: (8.272272, 6.137656, 1.867916, 180, 30), 15: (8.272272, 1.914906, 1.867916, 180, 30), 16: (5.987542, -0.003810, 1.301750, 90),
    17: (4.073906, 3.306318, 0.308102, 240), 18: (3.657600, 4.025900, 0.308102, 180), 19: (4.073906, 4.745482, 0.308102, 120),
    20: (4.904740, 4.745482, 0.308102, 60), 21: (5.321046, 4.025900, 0.308102, 0), 22: (4.904740, 3.306318, 0.308102, 300),
}
WALL_TAGS: dict = {}                           # no tags hang in pairs on the alliance walls: field.check_walls has nothing to judge
REEF_BLUE, REEF_RED = ((TAGS[18][0] + TAGS[21][0]) / 2, CENTER_Y), ((TAGS[7][0] + TAGS[10][0]) / 2, CENTER_Y)      # [TAGS]
REEF_APOTHEM = (TAGS[21][0] - TAGS[18][0]) / 2                                                                    # [TAGS] 0.83 m
REEF_H = 1.8                                   # [LOOK] top of the pipes
BARGE_D, BARGE_H = 1.1, 2.3                    # [LOOK]
STATION_X, STATION_Y = 1.70, 1.27              # [TAGS] where the coral stations cut the corners off (line through tag 12 at yaw 54)
SPANS = {"far_rail_top": (STATION_X + 0.2, FIELD_LENGTH - STATION_X - 0.2), "far_floor": (STATION_X + 0.2, FIELD_LENGTH - STATION_X - 0.2),
         "near_rail_top": (STATION_X + 0.2, FIELD_LENGTH - STATION_X - 0.2)}      # the part of a line that is there; else the whole side
NO_LINE = ("center_line",)                     # no white tape across the middle: the barge stands there


def _hexagon(c):
    r = REEF_APOTHEM / np.cos(np.pi / 6)
    a = np.radians(np.arange(30, 390, 60))
    return np.c_[c[0] + r * np.cos(a), c[1] + r * np.sin(a)]


def zone_bounds() -> dict[str, tuple[float, float]]:
    return {"blue_alliance_zone": (0.0, CENTER_X), "red_alliance_zone": (CENTER_X, FIELD_LENGTH)}


def elements() -> dict[str, dict]:
    return {"blue_reef": dict(poly=_hexagon(REEF_BLUE), h=REEF_H, alliance="blue"), "red_reef": dict(poly=_hexagon(REEF_RED), h=REEF_H, alliance="red"),
            "blue_barge": dict(poly=rect(CENTER_X, FIELD_WIDTH * 0.75, BARGE_D, FIELD_WIDTH / 2), h=BARGE_H, alliance="blue"),
            "red_barge": dict(poly=rect(CENTER_X, FIELD_WIDTH * 0.25, BARGE_D, FIELD_WIDTH / 2), h=BARGE_H, alliance="red")}


SOLIDS = [(*REEF_BLUE, REEF_APOTHEM * 0.87), (*REEF_RED, REEF_APOTHEM * 0.87)]      # a square inside the hexagon
LOW, HIDES_TO = (), {}


def landmark(key: str) -> np.ndarray:
    raise KeyError(key)


POSTS: list = []


def draw_more(ax, RED, BLUE, lw, show_labels) -> None:
    """No small parts or labels on the drawing."""
