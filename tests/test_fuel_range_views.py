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


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
    print("ok")
