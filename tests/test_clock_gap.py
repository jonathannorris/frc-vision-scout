"""A piece of the match is missing from the recording (clock_gap.py). A drawn match, no video."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout.seasons.y2026 import clock_gap as CG
from frc_vision_scout.seasons.y2026 import fuel
from frc_vision_scout.seasons.y2026 import standstill as SS

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
import check_event as C  # noqa: E402

F, MS, TS = 30, 60, 60 + 23 * 30
WHOLE = dict(match_start=MS, auto_end=MS + 600, teleop_start=TS, match_end=TS + 4200)


def _clock(cut=None):
    """(clock per frame, events) of a match whose recording lacks the frames cut = (a, b)"""
    f = np.arange(WHOLE["match_end"] + 150)
    s = (f - MS) / F
    v = np.where(f < MS, 20, np.where(f < WHOLE["auto_end"], 20 - np.floor(s), np.where(f < TS, 0, 140 - np.floor((f - TS) / F)))).clip(0).astype(float)
    if cut is None:
        return pd.Series(v), dict(WHOLE)
    a, b = cut
    return pd.Series(np.r_[v[:a], v[b:]]), {k: x - (b - a) if x >= b else min(x, a) for k, x in WHOLE.items()}


def test_a_whole_match_has_none():
    t, ev = _clock()
    assert CG.find(t, ev, F) == []
    v = t.to_numpy().copy()
    v[ev["auto_end"]:ev["teleop_start"]] = 140              # many bars show 2:20 through the pause already
    assert CG.find(pd.Series(v), ev, F) == []


@pytest.mark.parametrize("held", [2.9, 6.2])
def test_an_auto_that_ran_long_is_no_gap(held):
    """2026new_qm18 and qm35: the field's clock stood in auto and its 20 s took 22.9 and 26.2 s. Nothing is missing where 0:00 turns to 2:20."""
    t, ev = _clock()
    v, n = t.to_numpy().copy(), int(held * F)
    v[ev["auto_end"]:ev["teleop_start"]] = 140
    v = np.r_[v[:MS + 300], np.full(n, v[MS + 300]), v[MS + 300:]]
    assert CG.find(pd.Series(v), {k: x + n if x > MS else x for k, x in ev.items()}, F) == []


@pytest.mark.parametrize("zero", [0, 3, 30, 80])
def test_the_pause_after_auto_is_no_gap_and_hides_none(zero):
    """0:00 stands for `zero` frames before 2:20 comes. A whole match has no gap however long that takes; one that lacks auto from 0:12 on has it at 0:00 or 2:20."""
    t, ev = _clock()
    v = t.to_numpy().copy()
    v[ev["auto_end"] + zero:ev["teleop_start"]] = 140
    assert CG.find(pd.Series(v), ev, F) == []
    a, b = MS + 241, ev["auto_end"]
    g = CG.find(pd.Series(np.r_[v[:a], v[b:]]), {k: x - (b - a) if x >= b else x for k, x in ev.items()}, F)
    assert [x["frame"] for x in g] == [a] and g[0]["clock"][0] == 12 and g[0]["missing_s"] == pytest.approx((b - a) / F, abs=1)


def test_a_gap_over_the_end_of_auto_is_found():
    a, b = MS + 400, TS + 300                               # from 0:07 to 2:10
    t, ev = _clock((a, b))
    ev = {**ev, "auto_end": a, "teleop_start": a}           # as overlay.derive_phases has them: neither is in the recording
    g = CG.find(t, ev, F)
    assert [x["frame"] for x in g] == [a] and g[0]["missing_s"] == pytest.approx((b - a) / F - 3, abs=1)      # the pause is not known


@pytest.mark.parametrize("a, s", [(TS + 1000, 40), (TS + 1007, 4), (TS + 2000, 25)])
def test_missing_seconds_are_found(a, s):
    t, ev = _clock((a, a + s * F))
    g = CG.find(t, ev, F)
    assert len(g) == 1 and g[0]["frame"] == a and g[0]["missing_s"] == pytest.approx(s, abs=1)


def test_the_last_seconds_missing_are_found_at_the_buzzer():
    end = WHOLE["match_end"]
    t, ev = _clock((end - 300, end))
    g = CG.find(t, ev, F)
    assert [(x["frame"], x["clock"][1]) for x in g] == [(ev["match_end"], 0.0)] and g[0]["missing_s"] == pytest.approx(10, abs=1)


def test_a_held_clock_and_a_misread_one_are_none():
    t, ev = _clock()
    v = t.to_numpy().copy()
    v[TS + 1500:TS + 1950] = v[TS + 1500]                # the graphic or the picture stood still: no time is missing from the video
    assert CG.find(pd.Series(v), ev, F) == []
    v = t.to_numpy().copy()
    v[TS + 1500:TS + 1510] = 9                            # 90 read as 9 for a moment
    assert CG.find(pd.Series(v), ev, F) == []
    assert CG.find(t * np.nan, ev, F) == [] and CG.find(t, {**ev, "teleop_start": None}, F) == []


def test_fuel_over_a_gap_has_no_source_and_no_shot_reaches_across():
    n = 400
    inc = np.zeros(n, int)
    inc[200], inc[230], inc[320] = 45, 1, 2                # the jump; one just after it; two by a shot after it
    E = np.zeros((4, n))
    E[0, 150:200:10] = 1                                   # R1 fires up to the gap, R2 after it
    E[1, 250] = 1
    K = np.zeros(120)
    K[30:101] = 1 / 71
    skip = CG.jumped(inc, 0, [{"frame": 200}], F)
    W = CG.explained(fuel.conv_k, E, K, skip)
    assert skip.sum() == 4 and not W[:, 200:204].any() and not W[0, 200:].any() and W[1, 320] > 0 and W[0, 199] > 0
    assert np.array_equal(CG.explained(fuel.conv_k, E, K, None), fuel.conv_k(E, K))
    inp = SimpleNamespace(inc={"red": inc}, extra={"over": {"red": skip}})
    assert CG.told(inp, "red").sum() == 3 and CG.told(SimpleNamespace(inc={"red": inc}), "red") is inc


def test_a_graphic_that_held_just_before_a_gap_does_not_catch_up_its_fuel():
    inc = np.zeros(400, int)
    inc[210] = 147
    held = {"from": 120, "to": 200, "since": 120}
    assert SS.catch_up(inc, 0, held, F) == (120, 210, 147)
    assert SS.catch_up(inc, 0, held | {"until": 210}, F) is None


def test_no_throw_takes_the_fuel_of_a_gap():
    rows, inc = [(200, "unattributed", 120, 1.0, 1.0)] * 3, np.zeros((5, 400), int)
    inc[4, 200] = 3
    throws, K = np.zeros(400), np.ones(120)
    throws[150] = 1
    inp, S = SimpleNamespace(frames=np.arange(400)), ["R1", "R2", "R3", "HP"]
    assert fuel._thrown(inp, S, throws, K, rows, inc)[1][3, 200] == 3
    assert fuel._thrown(inp, S, throws, K, rows, inc, np.arange(400) == 200)[1][3, 200] == 0


def test_no_throw_and_no_lost_robots_attempt_reaches_across_a_gap():
    import pandas as pd

    from frc_vision_scout.seasons.y2026 import fuel_lost as FL

    n, K = 400, np.zeros(120)
    K[30:101] = 1 / 71
    skip = CG.jumped(np.zeros(n), 0, [{"frame": 200}], F)
    # a person throws just before the gap; fuel long enough after it that the jump's own frames do not cover it
    rows, inc = [(230, "unattributed", 160, 1.0, 1.0)], np.zeros((5, n), int)
    inc[4, 230] = 1
    throws = np.zeros(n)
    throws[190] = 1
    inp, S = SimpleNamespace(frames=np.arange(n)), ["R1", "R2", "R3", "HP"]
    assert fuel._thrown(inp, S, throws, K, rows, inc)[1][3, 230] == 1
    assert fuel._thrown(inp, S, throws, K, rows, inc, skip)[1][3, 230] == 0
    # R1 fires while lost before the gap, and in sight after it: the fuel at 270 is from the second
    xy = {s: np.full((n, 2), 12.0) for s in ("R1", "R2", "R3")}
    xy["R1"][:200, 0] = 8.0
    ev = pd.DataFrame(dict(launch_frame=[190, 210], slot="R1", target="own_hub", maybe_two=0))
    E = np.zeros((1, n))
    E[0, [190, 210]] = 1
    for over, want in ((None, True), ({"red": skip}, False)):
        inp = SimpleNamespace(n=n, f0=0, extra={"views": {"alliances": ["red"], "events": ev}, "xy": xy, **({"over": over} if over else {})})
        W, cum = np.zeros((5, n)), np.zeros((5, n), int)
        W[:1] = CG.explained(fuel.conv_k, E, K, CG.over(inp, "red"))
        cum[0, 270:] = 1
        assert bool(FL.balls(inp, SimpleNamespace(W={"red": W}, cum={"red": cum}, K=K), {})) is want


def test_a_lost_robots_attempts_are_not_those_of_one_that_did_not_play():
    """An absent robot has no place in any frame. It was never "found" either, so it got the lost partner's attempts as its high."""
    from frc_vision_scout.seasons.y2026 import fuel_lost as FL

    n = 50
    xy = {"B1": np.full((n, 2), 8.0), "B2": np.full((n, 2), np.nan), "B3": np.full((n, 2), 1.0)}
    inp = SimpleNamespace(f0=0, n=n, extra={"xy": xy, "found": {s: np.zeros(n, bool) for s in xy}})
    assert FL.maybe(inp, "B1", "B3", [10, 20]).all() and not FL.maybe(inp, "B1", "B2", [10, 20]).any()


def test_the_lag_is_fitted_without_the_fuel_of_a_gap():
    """The jump of a gap is explained by no attempt, at whatever lag: the fit must not chase it."""
    n = 600
    E, inc = np.zeros((1, n)), np.zeros(n, int)
    at = [50, 90, 100, 130, 300, 320, 380]
    E[0, at] = 1
    inc[[a + 60 for a in at]] = 1
    jump = inc.copy()
    jump[200] = 40
    skip = CG.jumped(np.zeros(n), 0, [{"frame": 200}], F)
    of = lambda y, extra: SimpleNamespace(n=n, f0=0, inc={a: y for a in ("red", "blue")}, counting={a: np.ones(n, bool) for a in ("red", "blue")}, extra=extra)      # noqa: E731
    loss = lambda inp: fuel.kernel_loss((8.0, 4.0, 28.0), inp, {a: E for a in ("red", "blue")})      # noqa: E731
    with_gap = loss(of(jump, {"over": {a: skip for a in ("red", "blue")}}))
    assert with_gap < 1.5 * loss(of(inc, {})) and loss(of(jump, {})) > 100 * with_gap


def test_the_pages_sentence():
    g = {"frame": 1304, "clock": [129.0, 90.0], "missing_s": 39.0, "fuel": {"red": 45, "blue": 50}}
    assert CG.note(g) == ("39 seconds are missing from the recording (clock 2:09 to 1:30). The 45 red and 50 blue fuel scored in that time is not given "
                          "to any robot.")
    assert CG.note({**g, "fuel": {"red": 0, "blue": 0}}).endswith("(clock 2:09 to 1:30).")


def test_the_event_check_stops_at_a_long_gap():
    def lines(cut):
        t, ev = _clock(cut)
        v = t.tolist()
        return C.gaps({"fps": F, "frames": len(v), "events": ev}, {"overlay": {"timer_s": [[i, x] for i, x in enumerate(v) if i == 0 or x != v[i - 1]]}})
    end = WHOLE["match_end"]
    assert lines(None) == []
    assert lines((TS + 1000, TS + 2200))[0].startswith("FAULT 40 s missing") and lines((TS + 1000, TS + 1120))[0].startswith("look 4 s missing")
    assert lines((end - 360, end))[0].startswith("look 1") and "at the buzzer" in lines((end - 360, end))[0]
