"""Speeds from seen time only, and what a distance rests on (seen_speed.py)."""
import copy

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import dashboard_season as S
from frc_vision_scout import seen_speed as SS
from frc_vision_scout import track_report as TR


def _robot(n=900, gap=(300, 345), jump=9.0):
    """1 m/s along x all match; a gap whose last frames and the five after it run fast to where the robot is found again"""
    v, seen = np.ones(n), np.ones(n, bool)
    seen[slice(*gap)] = False
    v[gap[1] - 10:gap[1] + 5] = jump
    return v, seen, np.arange(n) / 30.0


def _f(v, seen, x, view=None, fps=30):
    return SS.figures(v, x, np.zeros(len(v)), seen, seen if view is None else view, fps)


def test_a_jump_at_the_end_of_a_long_gap_is_no_speed():
    v, seen, x = _robot()
    f = _f(v, seen, x)
    assert np.quantile(v, 0.99) == 9.0 and (f["mean_speed_mps"], f["p95_speed_mps"]) == (1.0, 1.0)
    assert f["speed_time_s"] == round((900 - 55) / 30, 1) and f["distance_seen_frac"] == round(855 / 900, 3) and f["distance_long_gap_frac"] == 0


def test_a_gap_up_to_a_second_counts_with_its_straight_line():
    v, seen, x = _robot(gap=(300, 330))
    x[330:] += 2.0                                         # it drove 1 m/s and 2 m more while it was not seen
    w, use = SS.seen_path(v, x, np.zeros(900), seen, 30)
    assert use.all() and set(np.round(w[295:335], 6)) == {round((39 / 30 + 2) / (39 / 30), 6)} and w[294] == w[335] == 1.0


def test_short_gaps_are_none_and_a_gap_at_the_end_does_not_count():
    seen = np.ones(900, bool)
    v, x = np.full(900, 1.5), np.arange(900) / 30.0
    seen[100:105] = seen[0] = False
    w, use = SS.seen_path(v, x, x * 0, seen, 30)
    assert use.all() and (w == 1.5).all()
    seen[100:106] = seen[:6] = False                       # one frame more
    w, use = SS.seen_path(v, x, x * 0, seen, 30)
    assert np.where(~use)[0].tolist() == list(range(11)) and np.where(w != 1.5)[0].tolist() == list(range(95, 111))
    x2, s2 = np.arange(1800) / 60.0, np.repeat(seen, 2)    # in seconds, not in frames
    assert SS.seen_path(np.ones(1800), x2, x2 * 0, s2, 60)[1].sum() == 2 * use.sum()


def test_a_robot_hardly_seen_has_no_speed_but_a_distance_share():
    seen = np.zeros(900, bool)
    seen[:299] = True
    v, x = np.ones(900), np.arange(900) / 30.0
    f = _f(v, seen, x)
    assert f["p95_speed_mps"] is None and f["mean_speed_mps"] is None and f["speed_time_s"] == 9.8
    assert f["distance_long_gap_frac"] == round(601 / 900, 3)
    view = seen.copy()
    view[299:800] = True                                   # a side view places it there: seen, but no speed from it
    f = _f(v, seen, x, view)
    assert f["p95_speed_mps"] is None and f["distance_seen_frac"] == round(800 / 900, 3) and f["distance_long_gap_frac"] == 0
    assert SS.figures([], [], [], [], [], 30) == dict.fromkeys(SS.KEYS)


def _tracks(v, seen, x):
    n = len(v)
    return pd.concat([pd.DataFrame(dict(frame=range(n), slot=s, team="1", alliance="red" if s[0] == "R" else "blue", speed_mps=v, x_m=x, y_m=0.0, zone="neutral_zone",
                                        status=np.where(seen, "detected", "coasted"))) for s in TR.SLOTS])


def _export(v, seen, x):
    st = "".join("d" if x else "c" for x in seen)
    old = {"slot": "R1", "team": 1, "distance_m": 30.0, "mean_speed_mps": 1.1, "p95_speed_mps": 9.0}
    meta = {"fps": 30.0, "events": {"match_start": 0, "match_end": len(v)}, "tables": {"robot_summary": [old, {"slot": "R2", "team": 2, "withheld": True}], "x": [1]}}
    return meta, {"tracks_f0": 0, "tracks": {s: {"status": st, "sp": [float(q) for q in v], "x": [float(q) for q in x], "y": [0.0] * len(v), "pos_state": st} for s in ("R1", "R2")}}


def test_the_tracker_and_an_exported_match_say_the_same():
    v, seen, x = _robot()
    row = TR.robot_summary("x", _tracks(v, seen, x), dict(match_start=0, auto_end=100, teleop_start=150, match_end=900)).iloc[0]
    meta, frames = _export(v, seen, x)
    keep = copy.deepcopy(meta)
    new = SS.apply(meta, frames)
    r, other = new["tables"]["robot_summary"]
    assert meta == keep and other == keep["tables"]["robot_summary"][1] and new["tables"]["x"] == [1]        # a withheld row stays without numbers
    assert {k: r[k] for k in SS.KEYS} == {k: row[k] for k in SS.KEYS} and r["p95_speed_mps"] == 1.0
    assert r["distance_m"] == 30.0 and row["distance_m"] == pytest.approx(v.sum() / 30, abs=0.06)              # the whole path, the gap too
    assert SS.apply(new, frames) is new


def test_a_replay_cut_in_is_no_match_time():
    v, seen, x = _robot(1000, gap=(300, 400))
    meta, frames = _export(v, seen, x)
    meta["broadcast_stalls"] = {"cuts": [[300, 405]], "unseen": []}
    r = SS.apply(meta, frames)["tables"]["robot_summary"][0]
    assert r["speed_time_s"] == round(895 / 30, 1) and r["distance_seen_frac"] == 1.0 and r["p95_speed_mps"] == 1.0


def test_season_rows_take_them():
    v, seen, x = _robot(900, gap=(300, 600))
    meta, frames = _export(v, seen, x)
    meta = SS.apply(meta, frames)
    meta["robots"] = {"R1": {"team": "1", "alliance": "red"}}
    row = S.robot_rows(meta)[0]
    assert row["dist_gap"] == round(300 / 900, 3) and row["spd_p95"] == 1.0
    t = S.team_stats([row, {**row, "dist_gap": None, "spd_p95": None}])
    assert t["dist_gap"] == round(300 / 900, 3) and t["spd_p95"] == 1.0 and t["dist_m"] == 30.0
