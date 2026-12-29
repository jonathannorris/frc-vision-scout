"""Scoring near a missing robot and overlapping throws."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import config as cfg, fuel
from frc_vision_scout.seasons.y2026 import field
from test_fuel_from_views import match, split  # noqa: F401


@pytest.mark.parametrize("al", ["red", "blue"])
def test_inside_stream(al, monkeypatch):
    monkeypatch.setattr(cfg, "FPS", 30)
    slots = fuel.AL_SLOTS[al]
    x, y = 1.4, 0.8
    if al == "red":
        x, y = field.FIELD_LENGTH - x, field.FIELD_WIDTH - y
    frames = np.array([110, 115, 120, 120, 170, 180])
    t = pd.DataFrame(dict(launch_frame=frames, first_frame=frames, best_slot=f"HP_{al}",
                          unassigned_reason="human_player", launch_x=x, launch_y=y))
    t.loc[3, "launch_x"] = field.FIELD_LENGTH + 0.4 if al == "red" else -0.4
    t.loc[5, "first_frame"] += 24
    found = {s: np.ones(200, bool) for s in slots}
    xy = {s: np.tile([8., 4.], (200, 1)) for s in slots}
    inp = SimpleNamespace(launches=t, f0=10, lowprec=[], extra=dict(found=found, xy=xy))
    found[slots[0]][50:150] = False
    xy[slots[0]][[49, 150]] = [field.FIELD_LENGTH - 6.5 if al == "red" else 6.5, y]
    assert fuel._human_streams(inp) == dict.fromkeys(range(3), slots[0])
    xy[slots[1]][:] = [x, y]
    assert fuel._human_streams(inp) == dict.fromkeys(range(3), "unattributed")
    xy[slots[1]][:] = np.nan
    found[slots[1]][:] = False
    assert fuel._human_streams(inp) == dict.fromkeys(range(3), slots[0])
    t.loc[2, "first_frame"] += 20
    assert not fuel._human_streams(inp)


def test_recover_scoring_without_changing_counter(match):
    m, _ = match
    path = cfg.out_dir(m) / "launches.csv"
    t = pd.read_csv(path, keep_default_na=False)
    blue = t.slot == "B1"
    t.loc[blue, ["slot", "best_slot", "candidates", "unassigned_reason"]] = ["", "HP_blue", "HP_blue", "human_player"]
    t["first_frame"] = t.launch_frame
    t.to_csv(path, index=False)
    inp, est, rf, af = split(m)
    assert rf.loc[("B1", "total")].fuel_est == 12
    assert af.loc[("blue", "total")].human_player == 0
    assert af.check_sum_ok.all()
    tl, at = fuel.timelines(inp, {"est": est})
    assert (at.robots_est + at.human_player + at.unattributed == at.counter).all()
    assert tl[tl.slot == "B1"].fuel_est.iloc[-1] == 12


def test_throw_cannot_explain_a_whole_increase():
    inp = SimpleNamespace(f0=10, extra={})
    c = pd.DataFrame(dict(alliance="blue", src="HP", frame=[10, 11, 25], launch=[0, 1, 2]))
    rows = [(f, "HP", f - 2, 1., 1.) for f in [12, 12, 12, 13, 13, 13, 27]]
    inc = np.zeros((5, 20), int)
    inc[3, [2, 3, 17]] = [3, 3, 1]
    fuel._limit_throws(inp, "blue", c, np.array([0., 0., 0.5, 0.5]), rows, inc)
    assert inc[3, [2, 3, 17]].tolist() == [2, 2, 1]
    assert inc[4].sum() == 2
    assert sum(r[1] == "unattributed" for r in rows) == 2


def test_mixed_stream_preserves_throw_and_partner():
    inp = SimpleNamespace(f0=10, extra={"human_streams": {0: "B2", 2: "unattributed"}})
    c = pd.DataFrame(dict(alliance="blue", src="HP", frame=[10, 10, 10], launch=[0, 1, 2], w=[1., 1., 1.]))
    rows = [(12, s, 10, 1., 1.) for s in ["HP", "B1", "HP", "HP"]]
    inc = np.zeros((5, 3), int)
    inc[:, 2] = [1, 0, 0, 3, 0]
    k = np.array([0., 0., 1.])
    fuel._split_human(inp, "blue", c, k, rows, inc)
    fuel._limit_throws(inp, "blue", c, k, rows, inc)
    assert inc[:, 2].tolist() == [1, 1, 0, 1, 1]
    assert rows[1] == (12, "B1", 10, 1., 1.)
    assert all(r[0] == 12 and r[2] == 10 for r in rows)
