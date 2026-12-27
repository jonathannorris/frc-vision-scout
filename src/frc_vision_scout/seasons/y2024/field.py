"""CRESCENDO (FRC 2024) field in the WPILib blue-origin frame (metres).

[WPILIB]  AprilTag layout, allwpilib v2025.3.2, 2024-crescendo.json (16.541 x 8.211 m, 16 tags)
[MANUAL]  2024 Game Manual section 5, from memory: the wing is 231.2 in deep. Only zone names use it
[TAGS]    worked out from the tag places, no drawing read
[LOOK]    estimated, only used to keep line traces off the element or to draw it
"""
from __future__ import annotations

import numpy as np

from ..parts import IN, rect  # noqa: F401

SOURCES = {"WPILIB": "https://raw.githubusercontent.com/wpilibsuite/allwpilib/v2025.3.2/apriltag/src/main/native/resources/edu/wpi/first/apriltag/2024-crescendo.json"}
FIELD_LENGTH, FIELD_WIDTH = 16.541, 8.211      # [WPILIB]
CENTER_X, CENTER_Y = FIELD_LENGTH / 2, FIELD_WIDTH / 2
GUARDRAIL_H = 20.0 * IN                        # the perimeter all recent fields share (2026 manual 5.2)
TAG_SIZE = 6.5 * IN
TAGS = {                                       # [WPILIB]
    1: (15.079472, 0.245872, 1.355852, 120), 2: (16.185134, 0.883666, 1.355852, 120), 3: (16.579342, 4.982718, 1.451102, 180),
    4: (16.579342, 5.547868, 1.451102, 180), 5: (14.700758, 8.204200, 1.355852, 270), 6: (1.841500, 8.204200, 1.355852, 270),
    7: (-0.038100, 5.547868, 1.451102, 0), 8: (-0.038100, 4.982718, 1.451102, 0), 9: (0.356108, 0.883666, 1.355852, 60),
    10: (1.461516, 0.245872, 1.355852, 60), 11: (11.904726, 3.713226, 1.320800, 300), 12: (11.904726, 4.498340, 1.320800, 60),
    13: (11.220196, 4.105148, 1.320800, 180), 14: (5.320792, 4.105148, 1.320800, 0), 15: (4.641342, 4.498340, 1.320800, 120),
    16: (4.641342, 3.713226, 1.320800, 240),
}
WALL_TAGS: dict = {}                           # no tags hang in pairs on the alliance walls: field.check_walls has nothing to judge
WING = 231.2 * IN                              # [MANUAL]
STAGE_BLUE = (float(np.mean([TAGS[t][0] for t in (14, 15, 16)])), CENTER_Y)                   # [TAGS] middle of the core
STAGE_RED = (float(np.mean([TAGS[t][0] for t in (11, 12, 13)])), CENTER_Y)
STAGE_R, STAGE_H = 1.9, 2.3                    # [LOOK] core -> legs, top of the truss
SPANS = {"far_rail_top": (2.1, FIELD_LENGTH - 2.1), "far_floor": (2.1, FIELD_LENGTH - 2.1), "near_rail_top": (2.6, FIELD_LENGTH - 2.6)}      # [TAGS] between sources, between amps
NO_LINE = ()


def zone_bounds() -> dict[str, tuple[float, float]]:
    return {"blue_alliance_zone": (0.0, WING), "neutral_zone": (WING, FIELD_LENGTH - WING), "red_alliance_zone": (FIELD_LENGTH - WING, FIELD_LENGTH)}


def _legs(c, turn):
    a = np.radians(np.array([0, 120, 240]) + turn)
    return np.c_[c[0] + STAGE_R * np.cos(a), c[1] + STAGE_R * np.sin(a)]


def elements() -> dict[str, dict]:
    """The stages, whose legs stand opposite their tags: one toward the speaker, two toward the middle."""
    return {"blue_stage": dict(poly=_legs(STAGE_BLUE, 180), h=STAGE_H, alliance="blue"), "red_stage": dict(poly=_legs(STAGE_RED, 0), h=STAGE_H, alliance="red")}


SOLIDS: list = []                              # robots drive under the stages; the legs are thin
LOW, HIDES_TO = (), {}


def landmark(key: str) -> np.ndarray:
    raise KeyError(key)


POSTS: list = []


def draw_more(ax, RED, BLUE, lw, show_labels) -> None:
    """No small parts or labels on the drawing."""
