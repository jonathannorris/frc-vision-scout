"""Scoring with only starting fuel. Drawn tracks and counters."""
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
    ev = dict(match_start=10, auto_end=610, match_end=910)
    summary = pd.DataFrame([dict(slot=s, team=1)])
    passes = pd.DataFrame([dict(slot=side + "2", target="pass", launch_frame=630, end_frame=650,
                                extrap_s=0.5, land_x=3., land_y=4.)])

    def track(x, y):
        if side == "R":
            x, y = field.FIELD_LENGTH - x, field.FIELD_WIDTH - y
        return pd.DataFrame(dict(slot=s, team=1, frame=np.arange(10, 910), x_m=x, y_m=y, status="detected"))

    def until(tr, **kwargs):
        return fuel.start_limits(tr, summary, passes, ev, **kwargs).get(s)

    t = track(3., 4.)
    passes.loc[0, ["land_x", "land_y"]] = t.x_m[0], t.y_m[0]
    assert until(t) >= 910  # It never moved to the pass that came down beside it
    leaves = track(3., 4. + np.clip((t.frame - 700) / 30, 0., 1.))
    assert until(leaves) == 716  # Half a metre away from where the pass came down
    assert until(leaves.drop(index=range(653, 659))) == 716  # Pass arrives during a short gap
    moving = track(3., np.clip(4. + (t.frame - 300) / 30, 4., 6.))
    assert until(moving) >= 910  # Earlier visit to the landing point
    assert until(moving.iloc[::-1]) >= 910
    passes.loc[0, "slot"] = s
    assert until(t) >= 910
    assert until(track(0.5, field.OUTPOST_BLUE_Y)) is None
    assert until(track(1., field.DEPOT_BLUE_Y)) is None
    assert until(track(5., 4.)) >= 910  # At the edge of the neutral zone, as at the starting line, without moving
    assert until(track(np.clip(4.4 + (t.frame - 300) / 30, 4.4, 8.), 4.)) == 316
    assert until(track(1., 3.5)) >= 910
    assert until(track(np.clip(3. + (t.frame - 700) / 30, 3., 5.), 4.)) == 747
    assert until(t, gaps=[dict(frame=710)]) == 710
    assert until(t.iloc[100:]) is None
    assert until(t.iloc[:-100]) == 810
    assert until(t.drop(index=range(200, 250))) >= 910  # Hidden where it stood
    glimpse = t.drop(index=[*range(200, 300), *range(301, 400)])
    assert until(glimpse) >= 910
    rolls = track(3. + np.clip(np.minimum(t.frame - 180, 440 - t.frame) / 30, 0., 4.), 4.)
    assert until(rolls.drop(index=range(200, 390))) == 210  # Moving when last seen, and again when it comes back
    away = track(np.where(t.frame < 740, 3., 3.8), 4.)
    assert until(away.drop(index=range(700, 750))) == 710
    assert until(away.drop(index=range(720, 740))) >= 910  # Too short to load
    assert until(t.drop(index=range(700, 702))) >= 910
    assert until(t, identities={s: dict(doubtful=True)}) is None
    assert until(t.assign(team=2)) is None
    t.loc[700:, "x_m"] += 2
    assert until(t) == 710


def test_opening_and_autonomous_floor(monkeypatch):
    monkeypatch.setattr(cfg, "FPS", 30)
    ev = dict(match_start=0, auto_end=600, match_end=900)
    t = pd.DataFrame(dict(slot="B1", frame=np.arange(900), x_m=3., y_m=4., status="detected"))
    summary = pd.DataFrame([dict(slot="B1", distance_auto_m=2., detected_frac_auto=.9)])
    passes = pd.DataFrame([dict(slot="B2", target="pass", launch_frame=300, end_frame=320,
                                land_x=3., land_y=4., extrap_s=.5)])

    def until(tr, feeds=passes.iloc[:0], **kwargs):
        return fuel.start_limits(tr, summary, feeds, ev, auto_until=680, **kwargs).get("B1")

    # Enough time for one leg at speed, too little to leave from rest and return.
    assert until(t.iloc[22:]) >= 900
    assert until(t.iloc[60:]) is None
    gap = t.assign(x_m=np.where(t.frame < 150, 3., 3.7)).drop(index=range(120, 180))
    assert until(gap) == 120
    assert until(t.drop(index=range(120, 180))) >= 900
    summary.loc[0, "distance_auto_m"] = .5
    assert until(t.iloc[60:]) == 680
    assert until(gap) == 680
    assert until(gap, passes) == 680
    assert until(t, passes) >= 900
    assert until(t) >= 900
    assert until(t.iloc[60:], identities={"B1": dict(doubtful=True)}) is None
    assert until(t.iloc[60:], gaps=[dict(frame=410)]) is None
    assert until(t.iloc[125:]) is None
    assert until(t.assign(x_m=1., y_m=field.DEPOT_BLUE_Y)) is None
    summary.loc[0, "detected_frac_auto"] = .79
    assert until(gap) == 120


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
        r, late = rf.loc[s, "auto"], rf.loc[s, "shift1"].fuel_est      # late: of the eight, what the bar counted in teleop
        assert r.fuel_low <= r.fuel_est == r.fuel_high == 8 - late and late == fuel.late_auto(inp, est)[s] <= 1
    assert rf.loc[("R2", "auto"), "fuel_est"] > old.loc[("R2", "auto"), "fuel_est"]
    assert af.loc[("blue", "auto"), "unattributed"] == totals.loc[("blue", "auto"), "counter_balls"] - rf.loc[("B1", "auto"), "fuel_est"]
    assert af.loc[("blue", "total"), "unattributed"] == totals.loc[("blue", "total"), "counter_balls"] - 8 > 0
    assert af.counter_balls.equals(totals.counter_balls)
    assert af.human_player.equals(totals.human_player)
    assert rf.loc[("R1", "total"), "fuel_high"] == 8
    assert rf.loc[("R1", "shift1"), "fuel_high"] == 0
    assert rf.loc[("R2", "shift1"), "fuel_est"] > old.loc[("R2", "shift1"), "fuel_est"]
    assert (rf.fuel_low <= rf.fuel_est).all() and (rf.fuel_est <= rf.fuel_high).all()
    tl, at = fuel.timelines(inp, {"est": est})
    assert (at.robots_est + at.human_player + at.unattributed == at.counter).all()
    assert tl[tl.slot.isin(["R1", "B1"])].fuel_high.max() <= 8


def test_excess_uses_only_current_partners_with_room():
    inp = SimpleNamespace(f0=0, periods=[("auto", 0, 2)], extra={"start_limits": {"R1": 2}})
    rows = [(0, "R1", 0, 1., 1.)] * 14 + [(1, "R1", 1, 1., 1.)]
    inc = np.zeros((5, 2), int)
    inc[0] = [14, 1]
    weights = np.array([[10., 1.], [2., 0.], [1., 0.], [5., 1.]])
    fuel._limit_start(inp, "red", rows, inc, None, None, weights[:, None])
    assert inc[:, 0].tolist() == [8, 4, 2, 0, 0]
    assert inc[:, 1].tolist() == [0, 0, 0, 0, 1]
    assert rows[-1][1] == "unattributed"

    inp.extra["start_limits"]["R2"] = 2
    inc[:, 0] = [14, 7, 0, 0, 0]
    rows = [(0, "R1", 0, 1., 1.)] * 14 + [(0, "R2", 0, 1., 1.)] * 7
    fuel._limit_start(inp, "red", rows, inc, None, None, weights[:, None])
    assert inc[:, 0].tolist() == [8, 8, 5, 0, 0]


def test_one_allowance_until_landing_in_launch_time():
    inp = SimpleNamespace(f0=0, periods=[("auto", 0, 2), ("shift1", 2, 10)],
                          extra={"start_limits": {"B1": 4, "B2": 3}})
    rows = [(3, "B1", 1, 1., 1.)] * 6 + [(4, "B2", 2, 1., 1.)] * 8
    rows += [(5, "B1", 2, 1., 1.)] * 4 + [(6, "B1", 3, 1., 1.)] * 2 + [(7, "B1", 4, 1., 1.)] * 9
    inc = np.zeros((5, 8), int)
    inc[0, [3, 5, 6, 7]] = [6, 4, 2, 9]
    inc[1, 4] = 8
    weights = np.ones((4, 2, 8))
    weights[2, 1] = 0  # Only autonomous evidence for the third robot
    fuel._limit_start(inp, "blue", rows, inc, None, None, weights)
    assert inc[0].tolist() == [0, 0, 0, 6, 0, 2, 0, 9]
    assert inc[1, 6] == inc[-1, 5] == 2
    assert inc.sum() == len(rows)


@pytest.mark.parametrize("counted", [False, True])
def test_partial_period_and_late_counter(match, monkeypatch, counted):
    m, views = match
    if counted:
        views()
        monkeypatch.setenv(fuel_views.ENV, "1")
    inp, base, _, _ = split(m)
    end = 265
    inp.extra["start_limits"] = {"R1": end}
    est = fuel.attribute(inp, fuel.Config(), (9.0, 9.0, 0.0))
    # The bar continues crediting earlier attempts after the supply frame.
    early = end + 25
    assert base.cum["red"][0, early] > base.cum["red"][0, end] >= 8
    assert est.cum["red"][0, early] == 8
    assert np.array_equal(np.diff(est.cum["red"][:, 400:]), np.diff(base.cum["red"][:, 400:]))
    tl, _ = fuel.timelines(inp, {"est": est})
    t = tl[tl.slot == "R1"]
    assert t[t.frame < end].fuel_high.max() <= 8
    assert (t.fuel_low <= t.fuel_est).all() and (t.fuel_est <= t.fuel_high).all()
    assert t.fuel_est.max() > 8
