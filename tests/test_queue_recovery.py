"""What the season queue does when something is not as it should be: videos that cannot be listed, a reboot in the middle of a file, half an export, a second process on the card
while the queue only waits. No daemon, no video."""
import json
import os
import time
import types

import pytest

from frc_vision_scout import batch
from frc_vision_scout import season_queue as SQ

MS = ["2026demo_qm1", "2026demo_qm2"]
OK = {"status": "ok"}


@pytest.fixture
def q(tmp_path, monkeypatch):
    (tmp_path / "queue.json").write_text(json.dumps({"events": [{"event": "2026demo"}], "kernel_log": False, "game_pattern": f"[s]tandin-{os.getpid()}", "lock": str(tmp_path / "gpu"),
                                                     "min_free_gb": 0, "load_max": 1e6, "gpu_pause_s": 0}))
    monkeypatch.setattr(SQ.os, "sync", lambda: None)
    monkeypatch.setattr(SQ, "POLL_S", 0.01)
    q = SQ.Queue(tmp_path)
    q.ev = q.cfg["events"][0]
    monkeypatch.setattr(q, "wait_clear", lambda: None)
    return q


def put(q, m, **stages):
    (q.out / m).mkdir(parents=True, exist_ok=True)
    (q.out / m / "status.json").write_text(json.dumps({"match": m, "stages": stages}))


def stages(q, m):
    return json.loads((q.out / m / "status.json").read_text())["stages"]


@pytest.mark.parametrize("ms", [None, MS])
def test_an_event_does_not_end_without_its_matches_when_they_could_not_be_prepared(q, monkeypatch, ms):
    if ms:
        q.ev["matches"] = ms
    monkeypatch.setattr(q, "step", lambda *a, **k: (2, "no NAS manifest"))
    with pytest.raises(RuntimeError, match="could not be prepared"):
        q.fresh(q.ev)
    assert not q.state["left_out"] and not (q.root / "lists").exists()


def test_an_event_without_a_single_video_is_an_error(q, monkeypatch):
    monkeypatch.setattr(q, "step", lambda *a, **k: (0, ""))
    with pytest.raises(RuntimeError, match="no video of this event"):
        q.fresh(q.ev)
    assert not (q.root / "lists").exists()


def test_after_a_reboot_the_file_of_a_cut_off_stage_is_not_taken_for_a_finished_one(q, monkeypatch):
    m = MS[0]
    put(q, m, overlay=OK, detect={"status": "running"}, views=OK)
    q.save(open_beside={"boot": "an earlier boot", "done": {m: ["overlay"]}})
    q.recover()
    S = stages(q, m)
    assert S["overlay"] == OK and S["detect"]["status"] == S["views"]["status"] == "interrupted"
    monkeypatch.setattr(batch, "OUT_DIR", q.out)      # the batch: a file without a record is adopted, one with this record is not
    (q.out / m / "detections.csv").write_text("frame,x0\n1,")
    assert not q.ok(m, "detect") and "interrupted" not in batch.DONE


def test_what_the_process_beside_has_finished_by_the_end_of_a_step_is_safe(q):
    m, n = MS
    put(q, m, detect=OK)
    put(q, n, detect={"status": "running"})
    q.save(open_beside={"boot": SQ.boot_id(), "done": {m: [], n: []}}, open_step={"name": "names", "boot": SQ.boot_id(), "done": {}, "log_at": 0})
    q.close_step()
    assert q.state["open_beside"]["done"] == {m: ["detect"], n: []} and q.state["open_step"] is None


def test_half_an_export_is_made_again_and_does_not_keep_the_queue_going_for_ever(q):
    m = MS[0]
    put(q, m, **{s: OK for s in SQ.FINAL_STAGES})
    (q.dash / m).mkdir(parents=True)
    (q.dash / m / "meta.json").write_text("{}")
    for i in range(q.cfg["max_tries"]):
        q.stage([m])
        assert stages(q, m)["export"]["status"] == "interrupted" and q.left_out(m) == (i + 1 == q.cfg["max_tries"])
        put(q, m, **{s: OK for s in SQ.FINAL_STAGES})      # exported again, and again without frames.json


def test_half_a_staged_folder_makes_room(q, monkeypatch):
    m = MS[0]
    put(q, m, **{s: OK for s in SQ.FINAL_STAGES})
    for d in (q.dash / m, q.staged_dir(m)):
        d.mkdir(parents=True)
        (d / "meta.json").write_text('"old"' if d == q.staged_dir(m) else '"new"')
    (q.dash / m / "frames.json").write_text("{}")
    monkeypatch.setattr(q, "say_times", lambda m: None)
    monkeypatch.setattr(q, "long_gaps", lambda d: None)
    q.stage([m])
    assert q.staged(m) and (q.staged_dir(m) / "meta.json").read_text() == '"new"' and not (q.dash / m).exists()
    (aside,) = q.staged_dir(m).parent.glob(f".{m}.incomplete-*")
    assert (aside / "meta.json").read_text() == '"old"'
