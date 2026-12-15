"""The per-match tracking numbers in status.json leave out robots recorded as not playing.

    PYTHONPATH=src .venv/bin/python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py \
        tests/test_tracking_info.py
"""
from frc_vision_scout import batch


def test_played_robot_share_and_gap():
    s = batch._slot_tracking(["detected"] * 6 + ["coast"] * 3 + ["detected"], fps=3.0)
    assert s["detected_share_match"] == 0.7
    assert s["longest_gap_s"] == 1.0
    assert "absent" not in s


def test_absent_robot_has_no_share_or_gap():
    s = batch._slot_tracking(["absent"] * 20, fps=30.0, n_gaps=0)
    assert s == {"detected_share_match": None, "longest_gap_s": None, "n_gaps": 0, "absent": True}


def test_extremes_ignore_absent_robot():
    slots = {"R1": batch._slot_tracking(["detected"] * 9 + ["coast"], fps=1.0),
             "R2": batch._slot_tracking(["absent"] * 10, fps=1.0),
             "R3": batch._slot_tracking(["detected"] * 7 + ["coast"] * 3, fps=1.0)}
    ex = batch._tracking_extremes(slots)
    assert ex == {"min_detected_share": 0.7, "max_gap_s": 3.0}


def test_extremes_with_no_robots():
    assert batch._tracking_extremes({}) == {"min_detected_share": None, "max_gap_s": None}


def test_partly_absent_rows_still_count():
    s = batch._slot_tracking(["detected"] * 5 + ["absent"] * 5, fps=5.0)
    assert s["detected_share_match"] == 0.5 and s["longest_gap_s"] == 1.0
