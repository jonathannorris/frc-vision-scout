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


# ------------------------------------------------------------------------------------------ other frame rates
def test_the_weak_reads_count_seconds_of_their_own_match(dirs, monkeypatch):
    """A batch worker starts with 30 frames a second; the tracker sets the match's own rate only after this step."""
    from frc_vision_scout import identity_weak as IW

    seen = []
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    monkeypatch.setattr(IW, "apply", lambda m: seen.append(cfg.FPS) or {})
    monkeypatch.setattr(cfg, "match_fps_fraction", lambda m: 25)
    monkeypatch.setattr("frc_vision_scout.seasons.check_match", lambda m: None)
    IW.before_track("m")
    assert seen == [25.0]
    assert [cfg.rule_fps(x) for x in (29.6, 29.97, 30.0, 25.0, 50.0)] == [30.0, 30.0, 30.0, 25.0, 50.0]      # the usual videos: as ever


@pytest.mark.parametrize("fps, drives", [(30.0, 0), (25.0, 0), (29.8, 0), (30.0, 1), (25.0, 1), (29.8, 1)])
def test_the_side_that_leads_by_metres_a_second(dirs, fps, drives):
    """2.0 m/s is driving and 1.7 is not (DRIVE_MPS 1.8), whatever the video's rate."""
    from frc_vision_scout import headings as H

    speed = 2.0 if drives else 1.7
    fr = np.arange(200)
    pd.DataFrame({"frame": fr, "slot": "R1", "x_m": 2 + speed * fr / (30 if fps > 26 else fps), "y_m": 4.0}).to_csv(cfg.out_dir("m") / "tracks.csv", index=False)
    D = pd.DataFrame({"frame": [60, 90], "slot": "R1", "angle": 0.0, "sure": 1, "quarter": 0, "front_p": 0.9})
    assert H.evidence("m", D, {}, fps)["R1"]["drive"] == [2 * drives, 0, 0, 0]
