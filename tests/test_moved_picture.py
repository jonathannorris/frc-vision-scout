"""dashboard_export.moved_picture: a match measured from a straightened copy of its video is drawn on the original video."""
import pytest

from frc_vision_scout.dashboard_export import moved_picture

SHIFT = [[1.0, 0.0, 0.0], [0.0, 1.0, 60.0], [0.0, 0.0, 1.0]]
ZOOM = [[2.0, 0.0, 10.0], [0.0, 2.0, 0.0], [0.0, 0.0, 2.0]]      # the same as a shift of 5 to the right: the last row counts
TURN = [[0.0, -1.0, 500.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]


def test_only_the_moved_frames_go_back():
    point, box = moved_picture({"steadied": [{"frames": [100, 200], "usual_to_moved": SHIFT}]})
    assert point(99, 10, 300) == (10, 300) and point(201, 10, 300) == (10, 300)
    assert point(100, 10, 300) == (10, 360) and point(200, 10, 300) == (10, 360)
    assert box(150, 1, 2, 3, 4) == (1, 62, 3, 64) and box(99, 1, 2, 3, 4) == (1, 2, 3, 4)


def test_missing_values_stay_missing():
    point, box = moved_picture({"steadied": [{"frames": [0, 9], "usual_to_moved": SHIFT}]})
    assert point(5, None, None) == (None, None) and point(None, 1, 2) == (1, 2) and box(5, None, 1, 2, 3) == (None, 1, 2, 3)


def test_a_mapping_that_is_more_than_a_shift():
    point, box = moved_picture({"steadied": [{"frames": [0, 9], "usual_to_moved": ZOOM}, {"frames": [10, 19], "usual_to_moved": TURN}]})
    assert point(5, 100, 40) == pytest.approx((105, 40))
    assert box(12, 10, 20, 30, 50) == pytest.approx((450, 10, 480, 30))      # corners in order again after the turn


@pytest.mark.parametrize("m", [None, {}, {"steadied": None}, {"steadied": []}])
def test_nothing_changes_without_the_entry(m):
    point, box = moved_picture(m)
    assert point(5, 1.5, 2.5) == (1.5, 2.5) and box(5, 1, 2, 3, 4) == (1, 2, 3, 4)


def _camera():
    """A camera beside the middle of the field, 5 m in front of it and 3.6 m high, looking down at it."""
    import numpy as np

    from frc_vision_scout.field import Camera
    place, down = np.array([8.27, -5.0, 3.6]), np.radians(22)
    look = np.array([0.0, np.cos(down), -np.sin(down)])
    right = np.array([1.0, 0.0, 0.0])
    r = np.stack([right, np.cross(look, right), look])
    import cv2
    return Camera(cv2.Rodrigues(r)[0].ravel(), -r @ place, 1150.0, 1150.0, 960.0, 270.0, np.array([-0.04, 0.01, 0.0])), r, place


def test_a_turned_camera_is_followed_over_the_floor():
    import cv2
    import numpy as np

    from frc_vision_scout.field import Camera
    usual, r, place = _camera()
    turns, stood = [[0.0, 0.0, 0.0], [0.01, 0.05, 0.02]], (place + [-0.15, 0.0, 0.0]).tolist()
    point, box = moved_picture({"steadied": [{"frames": [7, 8], "rows": [160, 700], "turned": {
        "camera": usual.to_dict(), "place": [place.tolist(), stood], "turn": turns}}]})
    tall_point, _ = moved_picture({"broadcast": {"field_tall": [120, 840]}, "steadied": [{
        "frames": [7, 8], "rows": [120, 840], "turned": {"camera": usual.to_dict(), "place": [place.tolist(), stood], "turn": turns}}]})
    r2 = cv2.Rodrigues(np.array(turns[1]))[0] @ r
    turned = Camera(cv2.Rodrigues(r2)[0].ravel(), -r2 @ np.array(stood), usual.fx, usual.fy, usual.cx, usual.cy, usual.k)
    spots = np.array([[2.0, 1.0, 0.1], [8.0, 4.0, 0.1], [14.0, 7.5, 0.1]])
    for (u, v), (u2, v2) in zip(usual.project(spots), turned.project(spots)):
        assert point(7, u, v + 160) == pytest.approx((u, v + 160), abs=1e-4)      # not turned in this frame
        assert point(8, u, v + 160) == pytest.approx((u2, v2 + 160), abs=1e-4)
        assert tall_point(8, (u - 240) / .75, v / .75 + 120) == pytest.approx(((u2 - 240) / .75, v2 / .75 + 120), abs=1e-4)
        assert abs(u2 - u) > 30
        assert point(9, u, v + 160) == (u, v + 160)
    x0, y0, x1, y1 = box(8, 900, 400, 960, 450)
    assert x0 < x1 and y0 < y1 and 40 < x1 - x0 < 80


def test_one_place_for_all_frames():
    usual, _, place = _camera()
    point, _ = moved_picture({"steadied": [{"frames": [0, 1], "rows": [0, 540], "turned": {
        "camera": usual.to_dict(), "place": place.tolist(), "turn": [[0.0, 0.0, 0.0]] * 2}}]})
    assert point(1, 700, 380) == pytest.approx((700, 380), abs=1e-4)
    assert point(1, 700, 5) == pytest.approx((700, 5), abs=1e-3)      # above the field: the edge behind it
