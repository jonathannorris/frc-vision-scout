"""track_report: a robot without any appearance is no partner to compare another one's colours with."""
import numpy as np

from frc_vision_scout import track_report as R


def test_a_robot_without_looks_is_left_out():
    look = np.full(4, 0.25)
    assert R._with_looks({"R1": look, "R2": None, "R3": look}, ["R2", "R3"]) == ["R3"]
    assert R._with_looks({"R1": look, "R2": None, "R3": None}, ["R2", "R3"]) == []      # no partner left: the window is skipped, as with a single robot
    assert R._feat_mean({0: look}, []) is None                                          # where the None comes from
