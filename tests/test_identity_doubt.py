"""Doubted crops: hardly any bumper colour, many dark pixels (experiment 87, FRC_IDENTITY_DOUBT, on by default).
No model, no video."""
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd

from frc_vision_scout import identity as ID

BLUE, SHIRT, FLOOR = (150, 60, 20), (25, 22, 20), (150, 150, 150)   # BGR


def _crop(patch):
    c = np.full((100, 100, 3), FLOOR, np.uint8)
    c[60:95] = patch
    return c


def _row(alliance="blue"):
    return NS(x0=0., y0=0., x1=100., y1=100., cx0=0, cy0=0, alliance=alliance)


def test_bumper_colour_tells_a_bumper_from_a_dark_shirt():
    s, d = ID.bumper_colour(_crop(BLUE), _row(), "full")
    assert s > .9 and d < .1
    s, d = ID.bumper_colour(_crop(SHIRT), _row(), "full")
    assert s < .1 and d > .5
    s, d = ID.bumper_colour(_crop(FLOOR), _row(), "full")   # a washed-out bumper: no colour, but not dark either
    assert s < .1 and d < .1
    assert ID.bumper_colour(_crop(BLUE), _row("red"), "full")[0] < .1
    assert np.isnan(ID.bumper_colour(np.zeros((4, 4, 3), np.uint8), NS(x0=0., y0=0., x1=4., y1=4., cx0=0, cy0=0, alliance="red"), "full")[0])


def test_mark_changes_nothing_for_the_tracker():
    sc = pd.DataFrame([dict(frame=10, alliance="blue", x0=0., y0=0., x1=100., y1=100., bx=50., by=100., cx0=0, cy0=0,
                            conf=.9, pred=4, margin=20.) for _ in range(3)])
    crops = [_crop(BLUE), _crop(SHIRT), _crop(FLOOR)]
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    items = [(i, "full") for i in range(3)]
    S = np.zeros((3, 6))
    m = ID.mark_doubt(sc, crops, S, items, teams, 4.0)
    assert m.doubt.tolist() == [0, 1, 0]
    a, b = ID.reads_from_scores(m, 10.0), ID.reads_from_scores(sc, 10.0)
    assert [r.pop("doubt", 0) for r in a] == [0, 1, 0] and a == b
    tr = pd.DataFrame([dict(frame=10, slot="B1", alliance="blue", status="detected", x0=0., y0=0., x1=100., y1=100.)])
    assert ID.chain_votes(m, tr, 4.0)["B1"][4] == 3 and ID.chain_votes(sc, tr, 4.0)["B1"][4] == 3
    weak = ID.mark_doubt(sc.assign(margin=[20., 3., 20.]), crops, S, items, teams, 4.0)
    assert weak.doubt.sum() == 0 and np.isnan(weak["strip"][1])


def test_setting(monkeypatch):
    monkeypatch.delenv("FRC_IDENTITY_DOUBT", raising=False)
    assert ID.settings()["doubt"] == 1
    monkeypatch.setenv("FRC_IDENTITY_DOUBT", "0")
    assert ID.settings()["doubt"] == 0
