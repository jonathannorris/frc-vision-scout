"""A first fit's start from many points read by hand finds a wide-angle camera close to the field, on either long side."""
import numpy as np

from frc_vision_scout import field as F
from frc_vision_scout import field_geometry as G
from frc_vision_scout.field_landmarks import start_from_points

NEAR = ["tag11_c", "tag2_c", "tag21_c", "tag24_c"]
FAR = ["tag27_c", "tag18_c", "tag5_c", "tag8_c"]
WALLS = [f"tag{t}_c" for t in (13, 14, 15, 16, 29, 30, 31, 32)] + [f"{c}_upright_{e}_bottom" for c in ("red", "blue") for e in ("near", "far")]


def test_wide_angle_camera_is_found_on_both_sides():
    rng = np.random.default_rng(3)
    for side, y, tags in ((1, G.FIELD_WIDTH + 5.0, NEAR), (-1, -5.0, FAR)):
        cam = F._look_at_camera([8.3, y, 3.8], [G.CENTER_X, G.CENTER_Y, 0.0], 710.0)
        cam.k = np.array([0.15, -0.07, 0.03])
        X = np.array([G.landmark_xyz(k) for k in tags + WALLS])
        uv = cam.project(X) + rng.normal(0, 0.3, (len(X), 2))
        got = start_from_points([dict(key=k, uv=list(u), xyz=list(x), sigma=1.0) for k, u, x in zip(tags + WALLS, uv, X)], side)
        assert np.linalg.norm(got.center - cam.center) < 0.5, (side, got.center)
        floor = np.array([[x, z, 0.0] for x in (1, 5, 8, 12, 16) for z in (1, 4, 7)], float)
        assert np.abs(got.project(floor) - cam.project(floor)).max() < 4.0, side


def test_a_layout_by_hand_with_field_rows_has_the_composite_limits(monkeypatch):
    from frc_vision_scout import layout as L

    by_hand = L.Spec(field_y0=256, bar="large_full_top", bar_swap=False, end_views=False, side_views=False, field_rows=(256, 716))
    for spec, want in ((by_hand, F.COMPOSITE_LIMITS), (L.COMPOSITES["cmp2026"], F.COMPOSITE_LIMITS), (L.Spec(), None)):
        monkeypatch.setattr(L, "match_spec", lambda m, spec=spec: spec)
        assert F.composite_camera_limits("2026txcmp2_qm1") == want
