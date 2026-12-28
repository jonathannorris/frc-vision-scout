"""The final score of a match: the last thing the bar shows after the buzzer, but not the 0 : 0 it is set back to for the next match."""
import pandas as pd

from frc_vision_scout.overlay import final_values


def bar(rows):
    c = ["phase", "bar", "red_score", "blue_score", "red_fuel", "red_fuel_target", "blue_fuel", "blue_fuel_target"]
    return pd.DataFrame(rows, columns=c)


def match(*post):
    return bar([("teleop", True, 90, 330, 90, 100, 330, 360), ("teleop", True, 99, 338, 94, 100, 338, 360), *post])


def test_the_bar_after_the_buzzer_counts():
    f = final_values(match(("post", True, 102, 350, 97, 100, 350, 360), ("post", False, None, None, None, None, None, None)))
    assert (f["red_fuel"], f["blue_fuel"], f["red_score"]) == (97, 350, 102)


def test_a_bar_set_back_for_the_next_match_does_not():
    zero = [("post", True, None, None, 0, 100, 0, 100), ("post", True, 0, 0, 0, 100, 0, 100)]
    f = final_values(match(*zero))
    assert (f["red_fuel"], f["blue_fuel"], f["red_fuel_target"]) == (94, 338, 100)
    f = final_values(match(("post", True, 102, 350, 97, 100, 350, 360), *zero))
    assert (f["red_fuel"], f["blue_fuel"], f["blue_score"]) == (97, 350, 350)


def test_nothing_readable_before_the_reset_gives_the_match_itself():
    f = final_values(match(("post", True, None, None, None, None, None, None), ("post", True, 0, 0, 0, 100, 0, 100)))
    assert (f["red_fuel"], f["blue_fuel"]) == (94, 338)


def test_one_side_that_really_has_nothing_stays():
    f = final_values(bar([("teleop", True, 0, 12, 0, 100, 12, 100), ("post", True, 0, 13, 0, 100, 13, 100)]))
    assert (f["red_fuel"], f["blue_fuel"]) == (0, 13)
    f = final_values(bar([("teleop", True, 0, 0, 0, 100, 0, 100), ("post", True, 0, 0, 0, 100, 0, 100)]))
    assert (f["red_fuel"], f["blue_fuel"]) == (0, 0)


def test_the_four_values_can_be_set_back_one_after_the_other():
    """2026iscmp qm57: both scores at 0 three frames before blue's fuel; the last real reading is 419 / 552."""
    f = final_values(match(("post", True, 424, 567, 419, 360, 552, 360), ("post", False, None, None, None, None, None, None), ("post", True, 0, 0, None, 240, None, 240),
                           ("post", True, 0, 0, 0, 240, None, 240), ("post", True, 0, 0, 0, 240, 0, 240)))
    assert [f[c] for c in ("red_score", "blue_score", "red_fuel", "blue_fuel")] == [424, 567, 419, 552]
