"""FRC_IDENTITY_SHORT (identity_short.py, experiment 106): which slices are read, and that nothing else changes."""
import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import identity as I
from frc_vision_scout import identity_short as SH

TEAMS = {"red": [1, 2, 3], "blue": [4, 5, 6]}
NAMES = [w[0] for w in I.WINDOW_SETS["few4"]]


def crops_of(n, alliance="red", conf=0.9):
    return pd.DataFrame({"frame": np.arange(n) * 20, "alliance": alliance, "conf": conf, "x0": 10.0, "y0": 10.0,
                         "x1": 110.0 - np.arange(n), "y1": 90.0, "bx": 60.0, "by": 80.0, "overlap": 0.0})


def play(monkeypatch, d, gaps, group, rule=SH.RULE):
    """gaps[crop, slice] = margin of team 1 (red) in that slice; both scorings alike."""
    calls = []

    def fake(reader, dd, cr, wset, batch):
        S, items = [], []
        for j, c in enumerate(cr):
            for w in wset:
                v = np.zeros(12)
                v[[0, 6]] = gaps[c, NAMES.index(w[0])]
                S.append(v)
                items.append((j, w[0]))
                calls.append((c, w[0]))
        return np.array(S).reshape(-1, 12), items, {"model_calls_s": 0.1, "preprocess_cpu_s": 0.0, "score_wall_s": 0.1}

    monkeypatch.setattr(I, "score_windows", fake)
    S, items, tm = SH.score(None, d, list(range(len(d))), I.WINDOW_SETS["few4"], 48, np.asarray(group), rule)
    assert items == calls and len(S) == len(items) and tm["short"]["slices"] == len(items)
    return S, items, tm


def test_switch(monkeypatch):
    for k in ("FRC_IDENTITY_SHORT", "FRC_IDENTITY_WINDOWS", "FRC_IDENTITY_CASCADE", "FRC_IDENTITY_ADAPTER"):
        monkeypatch.delenv(k, raising=False)
    assert I.settings()["short"] == ""
    monkeypatch.setenv("FRC_IDENTITY_SHORT", "1")
    with pytest.raises(ValueError, match="few4"):
        I.settings()
    assert I.settings(windows="few4")["short"] == SH.RULE
    monkeypatch.setenv("FRC_IDENTITY_SHORT", "0")
    assert I.settings(windows="few4")["short"] == ""
    monkeypatch.setenv("FRC_IDENTITY_SHORT", "3:1:8:3:4")
    with pytest.raises(ValueError, match="FRC_IDENTITY_SHORT"):
        I.settings(windows="few4")


def test_three_clear_reads_end_a_group_and_the_best_crops_come_first(monkeypatch):
    # many blank crops of no robot keep the medians at 0; they get the wide slice once
    d = crops_of(30)
    gaps = np.zeros((30, 4))
    gaps[:10] = 20.0
    S, items, tm = play(monkeypatch, d, gaps, [5] * 10 + [-1] * 20)
    assert [i for i, _ in items if i < 10] == [0, 1, 2, 3] and all(w == SH.WIDE for _, w in items)
    assert sum(i >= 10 for i, _ in items) == 20 and tm["short"]["rounds"] == 2


def test_no_hint_ends_a_group_and_a_hint_gets_the_other_slices(monkeypatch):
    d = crops_of(30)
    gaps = np.zeros((30, 4))
    gaps[10:20, NAMES.index(SH.WIDE)] = 5.0            # a hint in every crop: all of them are read, with all slices
    S, items, _ = play(monkeypatch, d, gaps, [1] * 10 + [2] * 10 + [-1] * 10)
    assert sorted(i for i, _ in items if i < 10) == [0, 1, 2, 3, 4, 5]     # five tries, two at a time
    assert sorted(i for i, _ in items if 10 <= i < 20) == sorted(list(range(10, 20)) * 4)


def test_a_lone_clear_read_gets_the_other_slices(monkeypatch):
    d = crops_of(30)
    gaps = np.zeros((30, 4))
    gaps[0, NAMES.index(SH.WIDE)] = 20.0               # one clear read in group 1, two that agree in group 2, one of no robot
    gaps[10:12, NAMES.index(SH.WIDE)] = 20.0
    gaps[25, NAMES.index(SH.WIDE)] = 20.0
    _, items, tm = play(monkeypatch, d, gaps, [1] * 10 + [2] * 10 + [-1] * 10)
    n = pd.Series([i for i, _ in items]).value_counts()
    assert n[0] == 4 and n[25] == 4 and n[10] == n[11] == 1 and tm["short"]["checked"] == 2


def test_reads_that_disagree_do_not_end_a_group():
    S = np.zeros((2, 12))
    S[0, [0, 6]], S[1, [1, 7]] = 20, 20
    g, p = SH.margins(S, np.array([0, 1]), np.zeros(12), np.array([True, True]))
    assert g.tolist() == [20, 20] and p.tolist() == [0, 1]
    g, p = SH.margins(S[:1], np.array([0]), np.zeros(12), np.array([True, False]))
    assert g.tolist() == [20, -1]


def test_medians_come_from_the_wide_slices_and_nothing_changes_without_the_switch():
    rng = np.random.default_rng(0)
    d = crops_of(20)
    items = [(i, w) for i in range(20) for w in NAMES]
    S = rng.normal(0, 5, (80, 12))
    np.testing.assert_array_equal(SH.medians(S, items, ""), np.median(S, 0))
    wide = np.array([w == SH.WIDE for _, w in items])
    np.testing.assert_array_equal(SH.medians(S, items, SH.RULE), np.median(S[wide], 0))
    pd.testing.assert_frame_equal(I.read_scores(d, S, items, TEAMS), I.read_scores(d, S, items, TEAMS, 10.0, ""))
    a = I.read_scores(d, S, items, TEAMS, 10.0, SH.RULE)
    g, p = SH.margins(S, np.array([i for i, _ in items]), np.median(S[wide], 0), np.ones(20, bool))
    np.testing.assert_allclose(a.margin, g, atol=1e-3)
    assert (a.pred.to_numpy() == p + 1).all()


def test_nothing_to_read(monkeypatch):
    S, items, tm = play(monkeypatch, crops_of(0), np.zeros((0, 4)), np.zeros(0, int))
    assert len(S) == 0 and items == []


def test_groups_from_a_track(tmp_path):
    d = crops_of(4)
    t = d.assign(slot=["R1", "R1", "R2", "R1"], status=["detected", "detected", "detected", "interpolated"], x0=d.x0 + 0.3)
    t.to_csv(tmp_path / "tracks.csv", index=False)
    g = SH.track_groups(d, tmp_path / "tracks.csv", 30.0, 1.0)
    assert g[0] == 0 and g[1] == 0 and g[2] == 10001 and g[3] == -1
    assert (SH.track_groups(d, tmp_path / "none.csv", 30.0, 1.0) == -1).all()
    a = pd.DataFrame({"assign": ["ok", "far"], "slot": ["B1", ""], "frame": [300, 300]})
    assert SH.tie_groups(a, 30.0, 8.0).tolist()[1] == -1


def test_on_by_default_in_the_batch_and_off_on_request(monkeypatch):
    import os
    names = [v for v, _ in I._ENV.values()]

    def with_env(**env):
        for k in names:
            monkeypatch.delenv(k, raising=False)
        for k, v in {"FRC_IDENTITY_SMALL": "off", **env}.items():      # the small reader, the default where its file lies, reads whole
            monkeypatch.setenv(k, v)
        added = I.apply_pipeline_defaults()
        s = I.settings()["short"]
        for k in added:
            os.environ.pop(k)
        return s

    assert with_env() == SH.RULE
    assert with_env(FRC_IDENTITY_SHORT="0") == "" and with_env(FRC_IDENTITY_SHORT="") == ""
    assert with_env(FRC_IDENTITY_WINDOWS="all") == ""          # other windows: read whole, no error
