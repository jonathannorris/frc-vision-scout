"""What the score bar counts from the start of teleop on is never autonomous fuel (fuel.period_of_ball). Drawn tables, no video."""
import json

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import config as cfg
from frc_vision_scout import fuel
from frc_vision_scout import fuel_views as FV
from test_fuel_from_views import match, split  # noqa: F401

PERIODS = ["auto", "shift1"]


def before(m, monkeypatch):
    """split() as it was: by the launch alone"""
    with monkeypatch.context() as k:
        k.setattr(fuel, "counted_in_teleop", lambda shown, *a: np.zeros(len(shown), bool))
        return split(m)


@pytest.mark.parametrize("counted", [False, True])
def test_a_late_counted_stream_goes_to_teleop_and_nothing_else_moves(match, monkeypatch, counted):
    m, views = match
    if counted:
        views()
        monkeypatch.setenv(FV.ENV, "1")
    _, e0, old, a0 = before(m, monkeypatch)
    inp, e1, new, a1 = split(m)
    bar = {al: int(inp.counter[al][299]) for al in fuel.ALLIANCES}      # what the bar shows when teleop starts at frame 300
    for al in fuel.ALLIANCES:
        assert a0.loc[(al, "auto"), "counter_balls"] > bar[al] == a1.loc[(al, "auto"), "counter_balls"]
        assert a1.loc[(al, PERIODS), "counter_balls"].sum() == a0.loc[(al, PERIODS), "counter_balls"].sum()
        pd.testing.assert_frame_equal(e0.balls[al], e1.balls[al])      # the same robot has every ball, launched at the same moment
        assert (e0.cum[al] == e1.cum[al]).all()
    assert a1.check_sum_ok.all()
    same = ["fuel_est", "fuel_low", "fuel_high", "alliance_counted", "confidence"]
    pd.testing.assert_frame_equal(old.xs("total", level="period")[same], new.xs("total", level="period")[same])
    for s in ("R1", "R2", "B1"):
        assert new.loc[(s, PERIODS), "fuel_est"].sum() == old.loc[(s, PERIODS), "fuel_est"].sum()
        assert new.loc[(s, "auto"), "fuel_est"] < old.loc[(s, "auto"), "fuel_est"]
    assert ((new.fuel_low <= new.fuel_est) & (new.fuel_est <= new.fuel_high) & (new.fuel_high <= new.alliance_counted)).all()
    for s in fuel.SLOTS:
        e, lo, hi = fuel.teleop_range(inp, fuel.robot_tables(inp, {"est": e1}, e1.med_lag)[0], s, fuel._limits_split(inp, e1))
        assert e == new.loc[(s, "shift1"), "fuel_est"] and lo <= e <= hi
    if counted:      # an attempt goes with its fuel
        late = fuel.late_auto(inp, e1)
        n = {(r["slot"], r["period"]): r["shots"] for r in FV.robot_launches(inp.extra["views"], inp.periods, inp.teams, moved=late)}
        assert late["R1"] == old.loc[("R1", "auto"), "fuel_est"] - new.loc[("R1", "auto"), "fuel_est"] > 5
        assert (n["R1", "auto"], n["R1", "shift1"], n["R1", "teleop"], n["R1", "total"]) == (34 - late["R1"], 6 + late["R1"], 6 + late["R1"], 40)


def test_a_bar_gone_or_still_around_the_start_of_teleop_leaves_it_to_the_launch(match, monkeypatch, tmp_path):
    m, _ = match
    monkeypatch.setattr(cfg, "FPS", 30.0)
    p = tmp_path / m / "overlay.csv"
    ov = pd.read_csv(p)
    _, _, old, _ = before(m, monkeypatch)
    for al in fuel.ALLIANCES:      # the graphic is away from 280 to 319 and shows at once what was counted meanwhile
        ov.loc[280:319, f"{al}_fuel"] = np.nan
    ov.to_csv(p, index=False)
    _, _, was, a0 = before(m, monkeypatch)
    inp, _, new, a1 = split(m)
    for al in fuel.ALLIANCES:
        late = inp.extra["teleop"][al]
        assert not late[:326].any() and late[326:].all()
    k = int(inp.counter["red"][320] - inp.counter["red"][279])      # what came in with the graphic: by its launch, as before
    assert k > 5 and a1.loc[("red", "auto"), "counter_balls"] >= inp.counter["red"][279] + k
    assert a1.loc[("red", "auto"), "counter_balls"] <= a0.loc[("red", "auto"), "counter_balls"]


def test_which_frames_count_as_teleop(monkeypatch):
    monkeypatch.setattr(cfg, "FPS", 30.0)
    bar = np.arange(100.0)
    on = lambda *a, **k: np.flatnonzero(fuel.counted_in_teleop(*a, **k)).tolist()      # noqa: E731
    assert on(bar, 40) == list(range(40, 100))
    short = bar.copy()
    short[37:42] = np.nan                          # a reading or two missing says nothing
    assert on(short, 40) == list(range(40, 100))
    gone = bar.copy()
    gone[30:60] = np.nan
    assert on(gone, 40) == list(range(66, 100))
    gone[:] = np.nan
    assert on(gone, 40) == []
    assert on(bar, 40, None, [(35, 70)]) == list(range(71, 100))      # stood still since autonomous
    assert on(bar, 40, None, [(50, 70)]) == list(range(40, 100))      # stood still in teleop only
    jump = np.zeros(100, bool)
    jump[40:45] = True
    assert on(bar, 40, jump) == list(range(45, 100))


def test_without_any_shift_and_without_the_bar_s_word(match, monkeypatch, tmp_path):
    m, _ = match
    p = tmp_path / m / "overlay_summary.json"
    d = json.loads(p.read_text())
    p.write_text(json.dumps({**d, "shift_changes": []}))
    inp, est, rf, af = split(m)      # no period after auto but "post": late fuel is in none, and not in auto
    assert [n for n, _, _ in inp.periods] == ["auto", "post"]
    assert af.loc[("red", "auto"), "counter_balls"] == inp.counter["red"][299]
    inp.extra.pop("teleop")          # inputs made without the bar's word: by the launch
    assert fuel.per_period(inp, est).query("alliance == 'red' and period == 'auto'").balls.sum() > inp.counter["red"][299]


def test_a_recording_that_begins_before_the_tracks(match, tmp_path):
    """frames of the video, not of the tracks"""
    m, _ = match
    for name in ("tracks.csv", "shooting.csv"):
        d = pd.read_csv(tmp_path / m / name)
        d[d.frame >= 90].to_csv(tmp_path / m / name, index=False)
    inp, _, _, af = split(m)
    assert inp.f0 == 90 and inp.frames[np.argmax(inp.extra["teleop"]["red"])] == 300
    assert af.loc[("red", "auto"), "counter_balls"] == inp.counter["red"][300 - 90 - 1]
