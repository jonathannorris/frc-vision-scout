"""track_report: a robot without any appearance is no partner to compare another one's colours with."""
import numpy as np

from frc_vision_scout import track_report as R


def test_a_robot_without_looks_is_left_out():
    look = np.full(4, 0.25)
    assert R._with_looks({"R1": look, "R2": None, "R3": look}, ["R2", "R3"]) == ["R3"]
    assert R._with_looks({"R1": look, "R2": None, "R3": None}, ["R2", "R3"]) == []      # no partner left: the window is skipped, as with a single robot
    assert R._feat_mean({0: look}, []) is None                                          # where the None comes from


def test_a_match_in_which_every_robot_is_always_in_sight(monkeypatch, tmp_path):
    """Not one gap: the table of gaps is empty, and the report is written all the same."""
    import pandas as pd

    from frc_vision_scout import config

    monkeypatch.setattr(config, "out_dir", lambda m, *a: tmp_path)
    n = 60
    tr = pd.DataFrame([dict(frame=f, slot=s, team=k + 1, status="detected", x_m=2.0 + 2 * k, y_m=4.0, u_px=100.0 * k, v_px=50.0, vx_mps=0.0,
                            vy_mps=0.0, speed_mps=0.0, zone="neutral") for f in range(n) for k, s in enumerate(R.SLOTS)])
    monkeypatch.setattr(R, "load_overlay", lambda m: pd.DataFrame(dict(frame=range(n), shift_num=1)))
    rep = R._physical_and_rest({}, "m", tr, dict(match_start=0, auto_end=20, teleop_start=25, match_end=n), None, {})
    assert rep["coverage"]["ten_longest_gaps"] == [] and set(rep["coverage"]["gap_length_frames_histogram"].values()) == {0}
