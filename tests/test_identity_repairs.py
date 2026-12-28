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


# ------------------------------------------------------------------------------------------ files of one reading that belong together
def field_scores(margins):
    d = detections(len(margins))
    return d.assign(n_windows=1, pred=1, second=2, margin=margins, cand1_score=0.0, cand2_score=0.0, cand3_score=0.0)


def write(margins, end_reads=None, **s):
    return I.write_outputs("m", field_scores(margins), TEAMS, {**I.DEFAULTS, "read_margin": 10.0, "end_margin": 10.0, "endview": end_reads is not None, **s}, {}, end_reads)


def test_a_reading_that_stops_between_its_files_is_not_taken_for_whole(dirs, monkeypatch):
    write([12.0, 3.0])
    monkeypatch.setattr(I, "reads_from_scores", lambda *a: [])
    monkeypatch.setattr(I.json, "dumps", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        write([2.0, 2.0])
    od = cfg.out_dir("m")
    assert pd.read_csv(od / I.SCORES_FILE).margin.tolist() == [2.0, 2.0]
    assert not (od / I.READS_FILE).exists()                                # run() without force reads the match again
    assert [p.name for p in od.iterdir()] == [I.SCORES_FILE]


def test_marks_left_by_a_weak_step_that_was_stopped_are_taken_back(dirs):
    from frc_vision_scout import identity_weak as IW

    write([12.0, 6.0])
    p = cfg.out_dir("m") / I.SCORES_FILE
    pd.read_csv(p).assign(counts_as=[np.nan, 10.0]).to_csv(p, index=False)       # the scores were written, the list of reads was not
    assert I.load_auto("m")["scores"].margin.tolist() == [12.0, 10.0]
    IW.apply("m", "0", lone_top=0.0)
    assert I.load_auto("m")["scores"].margin.tolist() == [12.0, 6.0]


def test_a_lower_margin_keeps_the_end_views_reads(dirs):
    end = {"frame": 0, "u": 700.0, "v": 90.0, "team": 5, "margin": 15.0, "alliance": "blue", "det_conf": 0.9, "box": [1, 1, 2, 2], "source": "automatic"}
    write([12.0, 8.5, 3.0], [end, {**end, "team": 6, "margin": 11.0}])
    got = lambda m: [(r["frame"], r["team"]) for r in I.load_auto("m", m)["reads"]]      # noqa: E731
    assert got(10.0) == [(0, 1), (0, 5), (0, 6)] and got(8.0) == [(0, 1), (0, 5), (0, 6), (20, 1)] and got(12.0) == [(0, 1), (0, 5)]


@pytest.mark.parametrize("argv, same", [(["identify"], True), (["run"], True), (["track", "--auto-identity"], True), (["track"], False)])
def test_every_command_that_names_robots_has_the_batchs_settings(monkeypatch, argv, same):
    """`track --auto-identity` alone did not have them, and took the weak and lone reads the batch had decided on back."""
    import os

    from frc_vision_scout import cli

    for k in (*I.PIPELINE_DEFAULTS, "FRC_IDENTITY_AUTO", "FRC_IDENTITY_CASCADE", "FRC_IDENTITY_SMALL", "FRC_IDENTITY_LONE"):
        monkeypatch.setenv(k, "")
        monkeypatch.delenv(k)
    seen = []
    monkeypatch.setattr(cli, "cmd_run", lambda a: seen.append(dict(os.environ)))
    monkeypatch.setattr(cli, "run_stage", lambda *a, **k: seen.append(dict(os.environ)))
    cli.main([argv[0], "m", *argv[1:], *(["--auto-identity"] if argv == ["run"] else [])])
    assert ("FRC_IDENTITY_WEAK" in seen[0], "FRC_IDENTITY_WINDOWS" in seen[0]) == (same, same)


# ------------------------------------------------------------------------------------------ the second round
def test_the_main_views_reads_alone_are_not_a_reading(dirs, monkeypatch):
    """Written for the tracker pass inside the reading; a run stopped before the end views leaves them."""
    from frc_vision_scout import batch, cli

    od = cfg.out_dir("m")
    monkeypatch.setattr(cli, "OUT_DIR", dirs / "out")
    monkeypatch.setattr(batch, "OUT_DIR", dirs / "out")
    I.write_outputs("m", field_scores([12.0]), TEAMS, {**I.DEFAULTS, "read_margin": 10.0}, {"pretrack_interim": "main-view reads only"})
    assert not I.read_whole("m") and not batch.stage_done({"match": "m", "stages": {}}, "identify")
    for f in ("tracks.csv", "identities.json", "robot_summary.csv", "track_report.json"):      # what that tracker pass left
        (od / f).write_text("of the pass inside the reading")
    ran = []
    monkeypatch.setattr(cli, "check_inputs", lambda *a, **k: None)
    monkeypatch.setattr(I, "run", lambda m, force: ran.append("identify") or write([12.0]))
    monkeypatch.setattr("frc_vision_scout.identity_weak.before_track", lambda m: None)
    monkeypatch.setattr("frc_vision_scout.track.run", lambda m: ran.append("track"))
    assert cli.run_stage("identify", "m") and I.read_whole("m") and batch.stage_done({"match": "m", "stages": {}}, "identify")
    assert not cli.run_stage("identify", "m")
    assert cli.run_stage("track", "m") and ran == ["identify", "track"]


def test_the_end_views_detector_obeys_the_device_that_was_asked_for(monkeypatch):
    from frc_vision_scout import detect

    seen = []
    monkeypatch.setattr(detect, "YoloRobotDetector", lambda w, conf, device, **k: seen.append((device, k)) or object())
    for v, want in (("cpu", "cpu"), ("cuda:1", "cuda:1"), ("", "auto")):
        monkeypatch.setenv("FRC_DETECT_DEVICE", v)
        EV._DET.clear()
        EV.detector()
        assert seen[-1] == (want, {})
    EV._DET.clear()


def test_the_front_of_a_robot_without_a_hub(dirs, monkeypatch):
    """Seasons before 2026: how a robot drives still says which side leads."""
    import frc_vision_scout.field_geometry as G
    from frc_vision_scout import headings as H

    for n in ("HUB_BLUE", "HUB_RED"):
        monkeypatch.delattr(G, n)
    fr = np.arange(200)
    pd.DataFrame({"frame": fr, "slot": "R1", "x_m": 2 + 2.0 * fr / 30, "y_m": 4.0}).to_csv(cfg.out_dir("m") / "tracks.csv", index=False)
    D = pd.DataFrame({"frame": [60, 90], "slot": "R1", "angle": 0.0, "sure": 1, "quarter": 0, "front_p": 0.9})
    assert H.evidence("m", D, {}, 30.0)["R1"]["drive"] == [2, 0, 0, 0]


def test_nothing_is_read_from_a_broadcast_stall(dirs, monkeypatch):
    """The short reading looks at a few of a robot's crops: frozen ones would use up its looks, and are thrown away afterwards."""
    from frc_vision_scout import stalls as ST

    od = cfg.out_dir("m")
    (od / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 0, "match_end": 200}}))
    detections(11).drop(columns="overlap").to_csv(od / "detections.csv", index=False)
    monkeypatch.setattr(ST, "frame_map", lambda m: ST.FrameMap([(50, 90)], [(150, 170)]))
    d, sel = I.select_crops("m", I.settings())
    assert d.frame.tolist() == [0, 20, 40, 100, 120, 140, 180, 200] and sel["candidates"] == 8
    seen = {}
    monkeypatch.setattr(cfg, "use_match", lambda m: None)
    monkeypatch.setattr(EV, "geometry", lambda m: {"hidden": []})
    monkeypatch.setattr(EV, "settle_pose", lambda pose, d, tr, hidden: pose)
    monkeypatch.setattr(I, "score_windows", lambda r, d, crops, wset, batch: seen.update(frames=d.frame.tolist(), crops=crops) or (np.zeros((0, 6)), [], {"model_calls_s": 0.0}))
    end = detections(11).assign(view="red", cx0=0, cy0=0)
    tr = pd.DataFrame({"frame": [0], "slot": "R1", "team": 1, "alliance": "red", "status": "detected", "x_m": 1.0, "y_m": 1.0})
    EV.run("m", None, TEAMS, {**I.settings(), "end_margin": 10.0, "end_tied": 0}, sel, tracks=tr, end_data=(end, list(range(11)), {"red": {"ok": True}}, {}))
    assert seen == {"frames": [0, 20, 40, 100, 120, 140, 180, 200], "crops": [0, 1, 2, 5, 6, 7, 9, 10]}
