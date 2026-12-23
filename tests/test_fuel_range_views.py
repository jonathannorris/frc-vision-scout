"""Tests for the fuel range where attempts were counted in the alliance views (fuel_range.py, method shared_v1).
Run: python tests/test_fuel_range_views.py (prints ok) or with pytest."""
import types

import numpy as np

from frc_vision_scout import fuel_range as FR
from frc_vision_scout.fuel_views import FIELD_SOURCE


def test_half_width_grows_with_shared_balls_and_is_small_without_any():
    none = FR.half(np.zeros(3), 0.0, 0, FR.MATCH)
    some = FR.half(np.array([2.0, 2.0, 0.0]), 0.0, 0, FR.MATCH)
    many = FR.half(np.array([20.0, 20.0, 0.0]), 0.0, 0, FR.MATCH)
    assert none == 0.5 and none < some < many
    c = (6.0, 0.7, 1.0, 0.0, 0.0)            # periods taken together: the plain sum, so wider
    assert FR.half(np.array([20.0, 20.0, 0.0]), 0.0, 0, c) > many


def test_balls_the_bar_proves_make_a_period_wider():
    assert FR.half(np.array([1.0]), 0.0, 5, FR.PERIOD) == FR.half(np.array([1.0]), 0.0, 0, FR.PERIOD) + 5 * FR.PERIOD[4]


def test_range_keeps_the_estimate_the_limit_and_the_bar():
    est = {"R1": 50, "R2": 20, "R3": 0}
    r = FR.around(est, {"R1": 10.0, "R2": 5.0, "R3": 0.5}, {"R1": 55, "R2": 90, "R3": 0}, 72)
    assert r["R1"] == (40, 55)               # its own limit
    assert r["R2"] == (15, 25)
    assert r["R3"] == (0, 0)
    r = FR.around(est, {"R1": 30.0, "R2": 5.0, "R3": 0.5}, {s: 999 for s in est}, 72)
    assert r["R1"] == (20, 57)               # 72 counted, R2 has at least 15
    assert all(lo <= est[s] <= hi for s, (lo, hi) in r.items())
    r = FR.around(est, {s: 0.0 for s in est}, {s: 10 for s in est}, 70)
    assert r["R1"] == (50, 50)               # a limit below the estimate does not push the range under it


def test_only_alliances_counted_in_their_own_view():
    est = types.SimpleNamespace(cells={"red": 1})
    inp = lambda src: types.SimpleNamespace(extra=dict(views=dict(source=src, alliances=["red"])))
    assert FR.used(inp("alliance_view"), est, "red") and not FR.used(inp("alliance_view"), est, "blue")
    assert not FR.used(inp(FIELD_SOURCE), est, "red")
    assert not FR.used(types.SimpleNamespace(extra={}), types.SimpleNamespace(cells={}), "red")


def _alliance(attempts, scored, n=1800, lag=80):
    """an inp and est with the bar's balls at these frames and one ball a counted attempt; reach: everybody"""
    y, e = np.zeros(n, int), np.zeros(n)
    np.add.at(y, np.asarray(scored), 1)
    np.add.at(e, np.asarray(attempts, int), 1)
    return types.SimpleNamespace(inc={"red": y}, n=n), types.SimpleNamespace(med_lag=lag), e


def test_a_jump_of_the_bar_is_spread_over_its_standstill():
    y = np.zeros(100, int)
    y[10], y[60], y[61], y[70] = 2, 25, 3, 5
    s = FR.steady(y)
    assert s.sum() == 35 and s[10] == 2 and np.allclose(s[11:61], 0.5) and s[61] == 3 and np.allclose(s[62:71], 5 / 9)


def test_only_stretches_with_hardly_any_attempt_are_uncounted():
    shots = np.arange(100, 1300, 6)                             # five a second
    inp, est, e = _alliance(shots, shots + 80)
    assert not FR.uncounted(inp, est, "red", e).any()
    hidden = shots[(shots < 600) | (shots > 900)]               # ten seconds without a counted attempt
    inp, est, e = _alliance(hidden, shots + 80)
    u = FR.uncounted(inp, est, "red", e)
    assert 45 <= u[640:1020].sum() <= 60 and u.sum() < 70       # a few more elsewhere: a tenth of the balls has no attempt
    short = shots[(shots < 600) | (shots > 700)]                # three seconds: a short gap changes nothing
    inp, est, e = _alliance(short, shots + 80)
    assert not FR.uncounted(inp, est, "red", e).any()
    late = np.r_[shots[shots < 600] + 80, np.full(50, 980), shots[shots > 900] + 80]      # the bar stood still and caught up at once
    inp, est, e = _alliance(shots, late)
    assert not FR.uncounted(inp, est, "red", e).any()


def test_uncounted_balls_raise_the_high_and_lower_the_low():
    est, half = {"R1": 50, "R2": 20, "R3": 0}, {"R1": 5.0, "R2": 5.0, "R3": 0.5}
    most = {"R1": 55, "R2": 25, "R3": 0}
    before = FR.around(est, half, most, 100)
    after = FR.around(est, half, most, 100, {"R1": (0.0, 20.0), "R2": (25.0, 0.0), "R3": (10.0, 0.0)})
    assert before == {"R1": (45, 55), "R2": (15, 25), "R3": (0, 0)}
    assert after == {"R1": (25, 55), "R2": (15, 50), "R3": (0, 10)}
    assert FR.around(est, half, most, 72, {"R1": (0.0, 20.0), "R2": (25.0, 0.0), "R3": (0.0, 0.0)})["R2"] == (15, 47)     # the bar, less R1's low


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
    print("ok")
