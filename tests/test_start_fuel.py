"""Autonomous scoring with only starting fuel. Drawn tracks and counters."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import config as cfg
from frc_vision_scout import fuel, fuel_views
from frc_vision_scout.seasons.y2026 import field
from test_fuel_from_views import match, split  # noqa: F401


@pytest.mark.parametrize("side", ["R", "B"])
def test_supply_and_visibility(side, monkeypatch):
    monkeypatch.setattr(cfg, "FPS", 30)
    s = side + "1"
    ev = dict(match_start=0, auto_end=600)
    summary = pd.DataFrame([dict(slot=s, distance_auto_m=0.2, detected_frac_auto=1.)])
    passes = pd.DataFrame([dict(slot=side + "2", target="pass", launch_frame=610, land_x=0., land_y=0.)])

    def limited(x, y, missing=0, jump=0):
        if side == "R":
            x, y = field.FIELD_LENGTH - x, field.FIELD_WIDTH - y
        tr = pd.DataFrame(dict(slot=s, frame=np.arange(600), x_m=x, y_m=y, status="detected"))
        tr.loc[tr.frame < missing, "status"] = "coasted"
        tr.loc[300:, "x_m"] += jump
        return s in fuel.start_limits(tr, summary, passes, ev)

    assert limited(3., 4., 120)
    assert not limited(3., 4., 121)
    assert not limited(3., 4., jump=2.)
    assert not limited(0.5, field.OUTPOST_BLUE_Y)
    assert not limited(1., field.DEPOT_BLUE_Y)
    assert not limited(5., 4.)
    assert limited(1., 3.5)
    passes.loc[0, ["launch_frame", "land_x", "land_y"]] = [100, 3., 4.] if side == "B" else [100, 13.5, 4.]
    assert not limited(3., 4.)
    passes.loc[0, "slot"] = s
    assert limited(3., 4.)
    summary.loc[0, "distance_auto_m"] = 1.5
    assert not limited(3., 4.)


@pytest.mark.parametrize("counted", [False, True])
def test_supply_split(match, tmp_path, monkeypatch, counted):
    m, views = match
    if counted:
        views()
        monkeypatch.setenv(fuel_views.ENV, "1")
    monkeypatch.setattr(cfg, "FPS", 14)
    _, _, old, totals = split(m)
    pd.DataFrame([dict(slot=s, distance_auto_m=0., detected_frac_auto=1.) for s in ("R1", "B1")]).to_csv(
        tmp_path / m / "robot_summary.csv", index=False)
    inp, est, rf, af = split(m)
    for s in ("R1", "B1"):
        r = rf.loc[s, "auto"]
        assert r.fuel_low <= r.fuel_est == r.fuel_high == 8
    assert rf.loc[("R2", "auto"), "fuel_est"] > old.loc[("R2", "auto"), "fuel_est"]
    assert af.loc[("blue", "auto"), "unattributed"] == totals.loc[("blue", "auto"), "counter_balls"] - 8 > 0
    assert af.counter_balls.equals(totals.counter_balls)
    assert af.human_player.equals(totals.human_player)
    assert rf.fuel_est.xs("shift1", level=1).equals(old.fuel_est.xs("shift1", level=1))
    assert (rf.fuel_low <= rf.fuel_est).all() and (rf.fuel_est <= rf.fuel_high).all()
    tl, at = fuel.timelines(inp, {"est": est})
    assert (at.robots_est + at.human_player + at.unattributed == at.counter).all()
    assert tl[(tl.frame < 300) & tl.slot.isin(["R1", "B1"])].fuel_high.max() <= 8


def test_excess_uses_only_current_partners_with_room():
    inp = SimpleNamespace(f0=0, periods=[("auto", 0, 2)], extra={"start_limits": {"R1"}})
    rows = [(0, "R1", 0, 1., 1.)] * 14 + [(1, "R1", 1, 1., 1.)]
    inc = np.zeros((5, 2), int)
    inc[0] = [14, 1]
    weights = np.array([[10., 1.], [2., 0.], [1., 0.], [5., 1.]])
    fuel._limit_auto(inp, "red", rows, inc, weights)
    assert inc[:, 0].tolist() == [8, 4, 2, 0, 0]
    assert inc[:, 1].tolist() == [0, 0, 0, 0, 1]
    assert rows[-1][1] == "unattributed"

    inp.extra["start_limits"].add("R2")
    inc[:, 0] = [14, 7, 0, 0, 0]
    rows = [(0, "R1", 0, 1., 1.)] * 14 + [(0, "R2", 0, 1., 1.)] * 7
    fuel._limit_auto(inp, "red", rows, inc, weights)
    assert inc[:, 0].tolist() == [8, 8, 5, 0, 0]
