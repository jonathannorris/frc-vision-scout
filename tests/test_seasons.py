"""The season seam (seasons/, docs/seasons.md): every season gives what the shared code asks for, and 2026 is unchanged. Another season needs a process of its own."""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CODE = """
import json, numpy as np
from frc_vision_scout import batch, cli, field, field_geometry as G, field_landmarks as FL, layout as L, overlay as O, track as T, views as V
from frc_vision_scout.seasons import game, check_match
frame = np.random.default_rng(0).integers(0, 255, (1080, 1920, 3), np.uint8)
out = {"name": game.NAME, "auto": game.AUTO_S, "teleop": game.TELEOP_S, "size": [G.FIELD_LENGTH, G.FIELD_WIDTH], "tags": len(G.TAGS), "zones": list(G.zone_bounds()),
       "boxes": len(T.hub_boxes()), "elements": sorted(G.elements()), "layouts": {}, "stages": [list(batch.STAGES), list(batch.POST_STAGES), cli.STAGES]}
for t in G.TAGS:
    c = G.tag_corners(t)
    assert abs(np.linalg.norm(c["tl"] - c["tr"]) - G.TAG_SIZE) < 1e-9 and abs(np.linalg.norm(c["tl"] - c["bl"]) - G.TAG_SIZE) < 1e-9 and c["tl"][2] > c["bl"][2]
for name in game.LAYOUTS:
    s = L.COMPOSITES[name]; c = L.normalise(frame, s)
    assert L.spec_from(s.as_dict()) == s and c.shape == frame.shape and V.layout_views(s)["name"] == "split"
    out["layouts"][name] = [int((c[:540] == frame[s.field_y0:s.field_y0 + 540]).all(axis=(1, 2)).sum()), len(L.over_views(s))]
cam = field._look_at_camera([G.CENTER_X, -4.9, 3.6], [G.CENTER_X, G.CENTER_Y, 0.0], 1120.0)
seen = [dict(key=f"tag{t}_{k}", uv=cam.project(G.tag_corners(t)[k][None])[0].tolist()) for t in sorted(G.TAGS)[:16] for k in ("tl", "tr", "br", "bl")]
out["walls"] = [field.check_walls(cam, seen, np.full((540, 1920, 3), 90, np.uint8))[0], list(field.WALL_TAGS)]
for m in ("2026onwat_qm1", "2025oncmp1_qm9", "2024oncmp1_qm6", "qm31"):
    try: check_match(m); out[m] = True
    except ValueError: out[m] = False
print(json.dumps(out))
"""


def season(year=None):
    env = {k: v for k, v in os.environ.items() if k != "FRC_SEASON"} | {"PYTHONPATH": str(ROOT / "src")} | ({"FRC_SEASON": str(year)} if year else {})
    r = subprocess.run([sys.executable, "-c", CODE], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.splitlines()[-1])


def test_2026_is_the_default():
    d = season()
    assert (d["name"], d["auto"], d["teleop"], d["size"], d["tags"]) == ("REBUILT", 20, 140, [16.541, 8.069], 32)
    assert d["2026onwat_qm1"] and d["qm31"] and not d["2025oncmp1_qm9"] and not d["2024oncmp1_qm6"]
    assert len(d["zones"]) == 5 and d["boxes"] == 2 and list(d["layouts"]) == ["chezy_split"] and d["walls"][1] == ["red", "blue"]
    assert d["stages"][1:] == [["track", "shots", "fuel", "figures", "export", "trim"], ["overlay", "detect", "track", "shots", "fuel", "render"]]


def test_2025():
    d = season(2025)
    assert (d["name"], d["auto"], d["teleop"], d["size"], d["tags"]) == ("REEFSCAPE", 15, 135, [17.548, 8.052], 22)
    assert d["2025oncmp1_qm9"] and not d["2026onwat_qm1"]
    assert d["walls"] == [[], []]           # 2026's tags 13 to 32 are not asked for: tag 29 does not exist, 13 to 16 hang elsewhere
    # the field window but the bar's rows 90-127; the graphic over the middle falls in two when the views change places
    assert d["layouts"] == {"reef_split": [502, 1], "reef_split_swapped": [502, 2]}


def test_2024():
    d = season(2024)
    assert (d["name"], d["auto"], d["teleop"], d["size"], d["tags"]) == ("CRESCENDO", 15, 135, [16.541, 8.211], 16)
    assert d["layouts"] == {"stage_split": [540, 1]} and d["boxes"] == 0 and d["walls"] == [[], []]
    assert d["stages"] == [["precheck", "overlay", "calibration", "detect", "track"], ["track"], ["overlay", "detect", "track"]]      # ends with the tracks


def test_solids_are_the_hubs_grown_by_the_margin():
    from frc_vision_scout import field_geometry as G, track as T

    h = G.HUB_SIZE / 2 + 0.25
    assert T.hub_boxes(0.25) == [(cx - h, cx + h, cy - h, cy + h, cx, cy) for cx, cy in (G.HUB_BLUE, G.HUB_RED)]
    assert np.allclose(G.landmark_xyz("red_upright_near_top")[2], 0.25 * G.IN + G.TOWER_UPRIGHT_H)
