"""Tests for experiment 99: the matcher's stretches cut at risky joins (identity_match.risky_cut) and the matcher's
scores as a soft cost (identity_combine.picture_cost). Light: no model, no video."""
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd

from frc_vision_scout import config as cfg
from frc_vision_scout import identity_combine as IC
from frc_vision_scout import identity_match as IM

TEAMS = {"red": [11, 12, 13], "blue": [21, 22, 23]}


def _match(tmp_path, monkeypatch, joins, apart=1.0):
    """Two partners, 100 frames, each one stretch as the match step made it; R2 stands `apart` metres from R1."""
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path)
    fr = np.arange(100)
    tr = pd.concat([pd.DataFrame(dict(frame=fr, slot=s, alliance="red", x_m=5.0, y_m=2.0 + i * apart,
                                      status="detected")) for i, s in enumerate(("R1", "R2"))])
    d = tmp_path / "2026x_qm1" / "matcher" / "track_noreads"
    d.mkdir(parents=True)
    if joins is not None:
        (d / IM.JOINS_FILE).write_text(json.dumps({"slots": joins}))
    C = pd.DataFrame([dict(slot=s, frame=f, stretch=0) for s in ("R1", "R2") for f in (10, 40, 70)])
    return SimpleNamespace(m="2026x_qm1", tr=tr, C=C, sid={s: pd.Series(0, index=fr) for s in ("R1", "R2")})


def test_setting(monkeypatch):
    monkeypatch.delenv(IM.RISKY_CUT_ENV, raising=False)
    monkeypatch.delenv(IM.MODE_ENV, raising=False)
    assert IM.risky_cut_on()   # combined naming, the default
    monkeypatch.setenv(IM.MODE_ENV, "matcher_first")
    assert not IM.risky_cut_on()
    monkeypatch.setenv(IM.RISKY_CUT_ENV, "0")
    assert not IM.risky_cut_on()
    monkeypatch.setenv(IM.RISKY_CUT_ENV, "1")
    assert IM.risky_cut_on()
    monkeypatch.setenv(IM.RISKY_CUT_ENV, "maybe")
    try:
        IM.risky_cut_on()
        raise AssertionError("a wrong value must be an error")
    except ValueError:
        pass


def test_short_gap_beside_a_partner_cuts_both(tmp_path, monkeypatch):
    X = _match(tmp_path, monkeypatch, {"R1": [[50, 11]], "R2": []})   # 0.4 s gap, partner 1 m away
    got = IM.risky_cut(X)
    assert (got["stretches_before"], got["stretches_after"]) == (2, 4)
    assert list(X.C.stretch) == [0, 0, 1, 0, 0, 1] and list(X.C.stretch_uncut) == [0] * 6
    assert X.sid["R1"][49] == 0 and X.sid["R1"][50] == 1


def test_harmless_join_does_not_cut(tmp_path, monkeypatch):
    X = _match(tmp_path, monkeypatch, {"R1": [[50, 11]], "R2": []}, apart=3.0)   # partner 3 m away, gap under 0.5 s
    assert IM.risky_cut(X)["stretches_after"] == 2 and set(X.C.stretch) == {0}


def test_long_gap_cuts_only_that_robot_and_break_frames_stay(tmp_path, monkeypatch):
    X = _match(tmp_path, monkeypatch, {"R1": [[50, 20]], "R2": []}, apart=3.0)
    X.sid["R1"].iloc[20:30] = -1   # a break of the match step's own
    X.sid["R1"].iloc[30:] = 1
    IM.risky_cut(X)
    assert list(X.sid["R1"].iloc[[0, 25, 30, 49, 50]]) == [0, -1, 1, 1, 2] and set(X.sid["R2"]) == {0}


def test_without_joins_file_uses_the_fallback(tmp_path, monkeypatch):
    X = _match(tmp_path, monkeypatch, None)
    X.tr.loc[(X.tr.slot == "R1") & X.tr.frame.between(30, 49), "status"] = "coasted"
    assert IM.risky_cut(X)["joins"].startswith("fallback") and X.sid["R1"][50] == 1


def test_picture_cost(monkeypatch):
    tracks = [{"dets": [0, 1], "frames": [0, 10]}, {"dets": [2], "frames": [20]}]
    d = pd.DataFrame(dict(frame=[0, 10, 20], bx=[5.0, 5.0, 50.0], by=[5.0] * 3, p_red=[1.0] * 3))
    row = lambda f, u, a, b, c: dict(frame=f, u=u, v=5.0, team=11, scores={11: a, 12: b, 13: c})
    got = IC.picture_cost([row(0, 5, 0.8, 0.2, 0.0), row(10, 5, 0.6, 0.2, 0.0), row(20, 50, 0.1, 0.5, 0.1)], tracks, d,
                          TEAMS, 2.0)
    assert got[0, 11] == 0 and abs(got[0, 12] - 2 * 2 ** 0.5 * 0.5) < 1e-9   # mean of two crops, sqrt(2) of them
    assert got[1, 12] == 0 and abs(got[1, 11] - 2 * 0.4) < 1e-9
    monkeypatch.delenv(IC.PICTURE_ENV, raising=False)
    assert IC.picture_weight() == IC.PICTURE_W
    monkeypatch.setenv(IC.PICTURE_ENV, "0")
    assert IC.picture_weight() == 0
