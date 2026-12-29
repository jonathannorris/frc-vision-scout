"""A stretch with a partner's name is found, and tracked once more with its sights as labels. Drawn tracks."""
import json

import pandas as pd
import pytest

from frc_vision_scout import config as cfg
from frc_vision_scout import names_again as NA

FPS = 30


def tracks():
    """R1 (team 1) and R2 (team 2), each in its own corner of the picture, for 40 s."""
    return pd.DataFrame([dict(frame=f, slot=s, team=t, x0=x, y0=10., x1=x + 50, y1=60.)
                         for f in range(0, 40 * FPS, 5) for s, t, x in (("R1", 1, 100.), ("R2", 2, 500.), ("B1", 9, 900.))])


def sight(f, team, x):
    return dict(frame=f, u=x + 25, v=60., team=team, box=[x, 10., x + 50, 60.])


def swapped(a=10, b=20):
    """Each robot named as the other from a to b seconds, one sight a second."""
    return [sight(s * FPS, (2 if a <= s <= b else 1), 100.) for s in range(40)] + \
           [sight(s * FPS, (1 if a <= s <= b else 2), 500.) for s in range(40)]


def test_stretch_and_its_labels():
    tr, seen = tracks(), swapped()
    on = NA.on_tracks(tr, seen)
    found = NA.stretches(tr, on, FPS)
    assert [(x["slot"], x["named"], x["seen"], x["seconds"], x["own"]) for x in found] == [("R1", 1, 2, 10.0, 0), ("R2", 2, 1, 10.0, 0)]
    extra = NA.firm(found, on, tr, FPS)
    assert len(extra) == 22 and {(r["team"], r["u"]) for r in extra} == {(2, 125.), (1, 525.)}


@pytest.mark.parametrize("seen", [
    swapped(10, 13),                                                             # too short
    [r for r in swapped() if r["frame"] % (3 * FPS) == 0],                       # too few
    swapped() + [sight(s * FPS + 5, t, x) for s in range(10, 20) for t, x in ((1, 100.), (2, 500.))],   # its own name as often
    [sight(s * FPS, 9, 100.) for s in range(10, 20)],                            # a robot of the other alliance
    [sight(s * FPS, 2, 300.) for s in range(10, 20)],                            # on no track
])
def test_no_stretch(seen):
    tr = tracks()
    assert NA.stretches(tr, NA.on_tracks(tr, seen), FPS) == []


def test_middle_margin():
    D = pd.DataFrame([dict(slot="R1", stretch=k, team=t, smargin=m) for k, t, m in
                      ((0, 2, .15), (0, 2, .3), (0, 2, .4), (1, 2, .1), (1, 2, .3), (1, 2, .1), (2, 2, .9), (2, 1, .9), (-1, 1, .9))])
    assert NA.middle_labels(D, 0.2) == {("R1", 0): 2}


@pytest.mark.parametrize("helps", [True, False])
def test_settle(tmp_path, monkeypatch, helps):
    monkeypatch.setattr(cfg, "FPS", FPS)
    monkeypatch.setattr(NA, "out_dir", lambda m: tmp_path)
    monkeypatch.setattr(NA, "sights", lambda m: swapped())
    tr, goes = tracks(), []
    tr.to_csv(tmp_path / "tracks.csv", index=False)

    def again():
        goes.append(len(NA.labels("m")))
        q = tr.copy()
        if goes[-1] and helps:
            mid = q.frame.between(10 * FPS, 20 * FPS) & q.slot.isin(["R1", "R2"])
            q.loc[mid, ["x0", "x1"]] = (600 - q.loc[mid, ["x0", "x1"]].to_numpy()[:, ::-1]) + 50
        q.to_csv(tmp_path / "tracks.csv", index=False)
        return {}

    rep = NA.settle("m", {}, again)
    assert goes == ([22] if helps else [22, 22, 22, 0]) and NA.labels("m") == []
    got = json.loads((tmp_path / "track_report.json").read_text())["pipeline_log"]["names_again"]
    assert got == rep["pipeline_log"]["names_again"] and got["seconds_by_go"][0] == 20.0
    assert (got["kept_go"], got["seconds_by_go"]) == ((1, [20.0, 0]) if helps else (0, [20.0] * 4))


def test_a_clean_match_is_left_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(NA, "out_dir", lambda m: tmp_path)
    monkeypatch.setattr(NA, "sights", lambda m: swapped(50, 60))
    tracks().to_csv(tmp_path / "tracks.csv", index=False)
    rep = {}
    assert NA.settle("m", rep, lambda: pytest.fail("tracked twice")) is rep and rep == {}
