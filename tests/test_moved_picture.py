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
