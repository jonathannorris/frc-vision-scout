"""Repairs of the review of 27 Dec 2026 in the naming stages: old files, empty matches, other frame rates, interrupted writes."""
import json

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import config as cfg
from frc_vision_scout import identity as I
from frc_vision_scout import identity_endview as EV

TEAMS = {"red": [1, 2, 3], "blue": [4, 5, 6]}


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(cfg, "FPS", 30.0)
    return tmp_path


def detections(n):
    return pd.DataFrame({"frame": 20 * np.arange(n), "alliance": "red", "conf": 0.9, "x0": 10.0, "y0": 10.0, "x1": 90.0, "y1": 70.0, "bx": 50.0, "by": 60.0,
                         "overlap": 0.0})


def read_match(monkeypatch, n, **over):
    """identity.run on n crops, without a model and without a video."""
    class Reader:
        device, dtype, adapter_info, load_s = "cpu", "torch.float32", None, 0.0

        def set_candidates(self, c, splits="own"):
            pass

    monkeypatch.setattr(cfg, "use_match", lambda m: 30.0)
    monkeypatch.setattr(I, "match_teams", lambda m: TEAMS)
    monkeypatch.setattr(I, "select_crops", lambda m, s: (detections(n), {"candidates": n, "match_start": 0, "match_end": 4000}))
    monkeypatch.setattr(I, "get_reader", lambda s: Reader())
    monkeypatch.setattr(I, "cut_crops", lambda m, d: [np.zeros((60, 80, 3), np.uint8)] * len(d))
    monkeypatch.setattr(I, "score_windows", lambda r, d, crops, wset, batch: (np.tile([9.0, 0, 0, 0, 0, 0], (len(d), 1)) * np.arange(len(d))[:, None],
                                                                              [(i, "w0.45_0.00") for i in range(len(d))], {"model_calls_s": 0.0}))
    monkeypatch.setattr("frc_vision_scout.kept_crops.take", lambda *a: None)
    return I.run("m", force=True, **{"windows": "few4", "splits": "own", "doubt": 0, **over})


def test_a_new_reading_does_not_keep_the_end_views_of_an_earlier_one(dirs, monkeypatch):
    wd = cfg.work_dir("m", "identity")
    old = ("end_scored.csv.gz", "end_pose.json", "end_crops.csv", "end_scores.npz")
    for f in old:
        (wd / f).write_text("of an earlier reading")
    read_match(monkeypatch, 3, endview=0)
    assert [f for f in old if (wd / f).exists()] == []
    assert (wd / "window_scores.npz").exists()


def test_a_match_without_a_crop_gives_empty_files(dirs, monkeypatch):
    doc = read_match(monkeypatch, 0)
    assert doc["n_reads"] == 0 and set(I.SCORE_COLS) <= set(pd.read_csv(cfg.out_dir("m") / I.SCORES_FILE).columns)
    assert I.load_auto("m")["reads"] == [] and len(I.load_auto("m")["scores"]) == 0
