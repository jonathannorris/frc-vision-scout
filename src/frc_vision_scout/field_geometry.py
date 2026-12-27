"""The field of the season being processed (seasons/y<year>/field.py) in the WPILib blue-origin frame (metres), and what is the same for every field.

Frame: origin at the blue ALLIANCE WALL's right-hand corner as seen from the blue driver
stations, +x toward the red alliance wall, +y to the left (seen from blue), z up.

Every season's field.py gives FIELD_LENGTH, FIELD_WIDTH, CENTER_X, CENTER_Y, GUARDRAIL_H, TAG_SIZE, TAGS (id -> x, y, z, yaw and, for a tag
that leans, pitch), WALL_TAGS, SOURCES, elements(), zone_bounds(), SOLIDS, LOW, HIDES_TO and landmark(); 2026's has the hub, bumps, trenches, towers, depots and
outposts as well, which only the scoring stages and the site's field drawing use.
"""
from __future__ import annotations

import numpy as np

from .seasons import game
from .seasons.parts import IN, rect  # noqa: F401

globals().update({k: v for k, v in vars(game.field).items() if not k.startswith("_") and k not in ("annotations", "np")})


def tag_corners(tag_id: int) -> dict[str, np.ndarray]:
    """3D corners of the black square, named as seen by a viewer in front of the tag:
    tl, tr, br, bl (left/right from the viewer's point of view), plus centre 'c'."""
    x, y, z, yaw = TAGS[tag_id][:4]
    n = np.array([np.cos(np.radians(yaw)), np.sin(np.radians(yaw)), 0.0])
    left = np.array([n[1], -n[0], 0.0])        # viewer looks along -n; their left
    up = np.array([0.0, 0.0, 1.0])
    if len(TAGS[tag_id]) > 4:                  # a tag that leans: it looks down by that angle
        t = np.radians(TAGS[tag_id][4])
        up = np.array([n[0] * np.sin(t), n[1] * np.sin(t), np.cos(t)])
    c = np.array([x, y, z])
    h = TAG_SIZE / 2
    return {"c": c, "tl": c + h * left + h * up, "tr": c - h * left + h * up,
            "br": c - h * left - h * up, "bl": c + h * left - h * up}


def landmark_xyz(key: str) -> np.ndarray:
    """Resolve a symbolic landmark name to field xyz (m).

    tag<ID>_<c|tl|tr|br|bl>; corner_<far|near>_<red|blue>_<floor|rail> (field corners, rail = top of guardrail);
    anything else is the season's own (landmark in its field.py: 2026's tower uprights).
    """
    if key.startswith("tag"):
        tid, part = key[3:].split("_")
        return tag_corners(int(tid))[part]
    p = key.split("_")
    if p[0] == "corner":
        y = 0.0 if p[1] == "far" else FIELD_WIDTH
        x = FIELD_LENGTH if p[2] == "red" else 0.0
        z = GUARDRAIL_H if p[3] == "rail" else 0.0
        return np.array([x, y, z])
    return landmark(key)


# Line landmarks: name -> (fixed {axis: value}, free axis). Samples along these are fitted with a
# free coordinate each, so only the fixed coordinates constrain the camera.
LINES = {
    "far_floor": ({"y": 0.0, "z": 0.0}, "x"),
    "near_floor": ({"y": FIELD_WIDTH, "z": 0.0}, "x"),
    "far_rail_top": ({"y": 0.0, "z": GUARDRAIL_H}, "x"),
    "near_rail_top": ({"y": FIELD_WIDTH, "z": GUARDRAIL_H}, "x"),
    "center_line": ({"x": CENTER_X, "z": 0.0}, "y"),
}
