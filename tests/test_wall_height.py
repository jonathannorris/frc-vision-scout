"""experiments/pc_rematch/wall_height.py: a camera that is right on the floor and wrong above it is seen."""
import sys
from pathlib import Path

import numpy as np

from frc_vision_scout import field as F
from frc_vision_scout import field_geometry as G

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/pc_rematch"))
from wall_height import offsets  # noqa: E402

KEYS = [f"tag{t}_c" for t in (13, 14, 15, 31, 32)] + ["red_upright_near_bottom", "blue_upright_far_bottom"]


def test_height_offset():
    cam = F._look_at_camera([8.3, G.FIELD_WIDTH + 12, 6.0], [G.CENTER_X, G.CENTER_Y, 0.0], 1400.0)
    X = np.array([G.landmark_xyz(k) for k in KEYS], float)
    right = [[k, *u] for k, u in zip(KEYS, cam.project(X))]
    assert offsets(cam, right)["px"] == 0.0
    low = X.copy()
    low[:5, 2] -= 0.05                      # the picture shows the tags 5 cm lower than the model puts them
    got = offsets(cam, [[k, *u] for k, u in zip(KEYS, cam.project(low))])
    assert got["px"] < -1.5 and abs(got["height_m"] - 0.05) < 0.005 and got["feet_px"] == 0.0
    assert offsets(cam, right[:2]) is None
