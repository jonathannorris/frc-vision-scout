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


@pytest.mark.parametrize("stage,video,moves", [("fuel", True, False), ("figures", True, False), ("track", True, True), ("detect", True, True), (None, True, False), ("track", False, False)])
def test_a_stored_start_moves_only_where_the_match_is_tracked_again_and_then_from_the_detector_on(out, tmp_path, monkeypatch, stage, video, moves):
    """0:19 was read 12 frames late (2026cc_qm34). The stored start stays when only the fuel is done again, and where there is no video to look at again"""
    fps = batch.cfg.FPS
    change = [round(60 + (20 - v) * fps) for v in range(19, 0, -1)]
    t = np.full(round(60 + 30 * fps), np.nan)
    for v, a, b in zip(range(19, 0, -1), change, [*change[1:], round(60 + 20 * fps)]):
        t[a:b] = v
    t[:change[0] + 12] = np.nan
    f = np.arange(len(t))
    (out / "overlay.csv").write_text("frame,timer_s,phase\n" + "".join(f"{i},{'' if np.isnan(v) else v},{'auto' if i >= 72 else 'pre'}\n" for i, v in zip(f, t)))
    ev = {"match_start": 72, "auto_end": round(60 + 20 * fps), "teleop_start": round(60 + 24 * fps), "match_end": round(60 + 164 * fps)}
    (out / "overlay_summary.json").write_text(json.dumps({"events": ev, "events_t": {k: round(v / fps, 3) for k, v in ev.items()}}))
    before = {p.name: p.read_bytes() for p in out.glob("overlay*")}
    finished(out, overlay={"events": ev})
    path = tmp_path / "video.mp4"
    if video:
        path.write_bytes(b"x")
    monkeypatch.setattr(batch.cfg, "video_path", lambda m: path)
    r = runner(from_stage=stage)
    monkeypatch.setattr(r, "log", lambda *a: None)
    monkeypatch.setattr(r, "after_pre", lambda m: None)
    r.start(A)
    got = json.loads((out / "overlay_summary.json").read_text())
    assert got["events"]["match_start"] == (60 if moves else 72)
    assert r.needs(A, "detect") is moves and ("match_start_note" in got) is moves
    assert (json.loads((out / "status.json").read_text())["stages"]["detect"]["status"] == batch.OUTDATED) is moves      # on disk at once: a run that ends here leaves no old detections marked "ok"
    if not moves:
        assert before == {p.name: p.read_bytes() for p in out.glob("overlay*")}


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


@pytest.mark.parametrize("stage,change,stands", [("fuel", {}, True), ("figures", {}, True), ("track", {}, False), (None, {}, False), ("fuel", {"match_decide": "outdated"}, False),
                                                ("fuel", {"identify": "failed"}, False), ("fuel", {"track": "outdated"}, False), ("fuel", {"track_matched": "skipped"}, True)])
def test_a_run_from_the_fuel_on_leaves_names_and_tracks_alone_where_the_matchers_files_are_gone(out, monkeypatch, stage, change, stands):
    """2026cahal_qm31: its records said "ok", its data/work was packed elsewhere, and the batch tracked and named it anew"""
    finished(out)
    st = json.loads((out / "status.json").read_text())
    st["stages"].update({s: {"status": "ok"} for s in (*batch.MATCHER_STAGES, "identify")})
    st["stages"].update({s: {"status": v} for s, v in change.items()})
    (out / "status.json").write_text(json.dumps(st))
    monkeypatch.setattr(batch, "stage_outputs", lambda m, s: [out / "gone.csv"] if s in batch.MATCHER_STAGES else [])
    monkeypatch.setattr(batch, "camera_robot_check", lambda m: None)
    r = runner(from_stage=stage)
    asked, sent = [], []
    r.mf = True
    monkeypatch.setattr(r, "mf_settle", lambda m: None, raising=False)
    monkeypatch.setattr(r, "mf_after_detect", lambda m: asked.append(m))
    monkeypatch.setattr(r, "push", lambda p, kind, a: sent.append((kind, a[1])))
    r.after_detect(A)
    assert (asked == []) is stands
    assert sent == ([("post", [s for s in batch.AFTER_TRACK if batch.AFTER_TRACK.index(s) >= batch.AFTER_TRACK.index(stage)])] if stands else [])
