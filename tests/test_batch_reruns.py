"""What a batch run may take for finished: results older than what they were made from, measurements of an earlier try, half an export, and whose failure a dead worker is."""
import json
import types

import numpy as np
import pytest

from frc_vision_scout import batch

A = "2026xxtst_qm1"


@pytest.fixture
def out(tmp_path, monkeypatch):
    for k in ("OUT_DIR", "WORK_DIR"):
        monkeypatch.setattr(batch, k, tmp_path / k)
        monkeypatch.setattr(batch.cfg, k, tmp_path / k)
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "0")
    monkeypatch.setattr(batch, "stage_outputs", lambda m, s: [])
    monkeypatch.setattr(batch, "calibration_meta", lambda m: {"root": m, "reused_from": None, "auto": False, "approved": False, "trusted": True, "approved_by": None})
    (tmp_path / "OUT_DIR" / A).mkdir(parents=True)
    return tmp_path / "OUT_DIR" / A


def runner(**kw):
    return batch.Runner([A], types.SimpleNamespace(**{**dict(until=None, force=False, from_stage=None, no_export=False, trim="light", redo_calibration=False, workers=1), **kw}))


def finished(out, **info):
    (out / "status.json").write_text(json.dumps({"match": A, "stages": {s: {"status": "ok"} for s in batch.STAGES}, "info": info}))


def ok(*stages):
    return {"stages": {s: {"status": "ok"} for s in stages}}


def test_what_was_made_from_a_stage_done_again_runs_again_in_a_later_run(out):
    finished(out)
    assert runner().post_todo(A) == []
    r = runner(from_stage="detect", until="detect")
    r.update(A, ok("detect"))
    after = runner()
    assert after.post_todo(A) == list(batch.POST_STAGES) and not after.needs(A, "detect") and not after.needs(A, "overlay")
    assert json.loads((out / "status.json").read_text())["stages"]["track"]["status"] == "outdated"
    after.update(A, ok(*batch.POST_STAGES))                          # one task: none of them makes another outdated
    assert runner().post_todo(A) == [] and runner().st[A]["verdict"].startswith("ok")


def test_the_names_of_the_final_track_come_from_the_matcher_too():
    assert "track" in batch.after("match_decide") and "export" in batch.after("track_noreads")
    assert batch.after("figures") == set() and batch.after("trim") == set()


@pytest.mark.parametrize("start,again", [(300, True), (700, False)])
def test_a_match_time_outside_the_frames_looked_at_asks_for_a_new_detection(out, start, again):
    finished(out, overlay={"events": {"match_start": 900, "match_end": 5700}})
    r = runner()
    (out / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": start, "match_end": start + 4800}}))
    r.update(A, ok("overlay"))
    assert r.needs(A, "detect") is again


def test_an_old_measurement_does_not_stand_in_for_a_failed_one(out, monkeypatch):
    from frc_vision_scout import field

    old = batch.match_batch_dir(A) / "reuse_measure.npz"
    np.savez(old, early_median=np.zeros(1), frames_sampled=1, step=1)

    def fails(m):
        raise RuntimeError("no picture")
    monkeypatch.setattr(field, "reuse_measure", fails)
    assert batch.task_pre(A, [], True)["stages"]["calibration_measure"]["status"] == "failed"
    assert batch.load_measure(A) is None


def test_a_task_is_known_by_the_stage_it_begins_with():
    assert batch.first_stage("pre", (A, [], True)) == "calibration" and batch.first_stage("pre", (A, ["overlay"], True)) == "overlay"
    assert batch.first_stage("post", (A, ["shots", "fuel"])) == "shots" and batch.first_stage("autocal", (A, None, [])) == "calibration"


def test_files_without_a_record_are_older_than_a_stage_done_again(out, monkeypatch):
    shots = out / "shots.csv"
    shots.write_text("made by hand before the batch ran")
    monkeypatch.setattr(batch, "stage_outputs", lambda m, s: [shots] if s == "shots" else [])
    (out / "status.json").write_text(json.dumps({"match": A, "stages": {s: {"status": "ok"} for s in batch.STAGES[:batch.STAGES.index("track")]}}))
    r = runner(from_stage="track", until="track")
    r.update(A, ok("track"))
    assert runner().needs(A, "shots")


def test_a_match_time_corrected_twice_is_compared_with_the_frames_looked_at(out):
    finished(out, overlay={"events": {"match_start": 700, "match_end": 5700}})      # the first correction was within the 300 frames kept before the match
    r = runner()
    r.st[A]["stages"]["detect"] = {"status": "ok", "result": {"match_frames": {"match_start": 900, "match_end": 5700}}}
    (out / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 500, "match_end": 5700}}))
    r.update(A, ok("overlay"))
    assert r.needs(A, "detect")


@pytest.mark.parametrize("views,again", [("ok", True), ("layout has none", False)])
def test_the_alliance_views_were_seen_up_to_the_buzzer_only(out, views, again):
    finished(out, overlay={"events": {"match_start": 900, "match_end": 5700}})
    r = runner()
    r.st[A]["stages"]["detect"] = {"status": "ok", "result": {"one_pass": {"views": views}}}
    (out / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 900, "match_end": 5850}}))
    r.update(A, ok("overlay"))
    assert r.needs(A, "detect") is again


@pytest.mark.parametrize("after,later,again", [(None, 200, False), (None, 310, True), (160, 150, False), (160, 200, True), (300, 200, False)])
def test_a_later_buzzer_is_measured_by_the_frames_read_after_the_old_one(out, after, later, again):
    finished(out, overlay={"events": {"match_start": 900, "match_end": 5700}})
    r = runner()
    r.st[A]["stages"]["detect"] = {"status": "ok", "result": {"frames_after": after} if after else {}}      # none noted: a detection from before 28 Dec 2026, 300 frames
    (out / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 900, "match_end": 5700 + later}}))
    r.update(A, ok("overlay"))
    assert r.needs(A, "detect") is again
