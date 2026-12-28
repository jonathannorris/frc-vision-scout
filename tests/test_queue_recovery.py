"""What the season queue does when something is not as it should be: videos that cannot be listed, a reboot in the middle of a file, half an export, a second process on the card
while the queue only waits. No daemon, no video."""
import json
import os
import subprocess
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


def beside(q, text=""):
    """a second process on the card, as beside_start() leaves it"""
    log = q.root / "logs" / "steps_beside.log"
    log.parent.mkdir(exist_ok=True)
    log.write_text("===== GPU Hang of an earlier one\n")
    at = log.stat().st_size
    with open(log, "a") as fh:
        fh.write(text)
    q.two = {"p": types.SimpleNamespace(poll=lambda: None, pid=0), "ev": q.ev, "ms": MS[:1], "kind": "detect", "at": at, "t0": time.time(), "fh": open(log, "a")}


def test_the_second_process_gives_way_while_the_queue_only_waits(q, monkeypatch):
    ended = []
    monkeypatch.setattr(q, "end_group", lambda p: ended.append(p))
    beside(q)
    q.sleep(0.03)
    assert q.two and not ended                        # a pause between two holds alone does not stop it
    (q.root / "PAUSE").write_text("")
    q.sleep(0.03)
    assert q.two is None and len(ended) == 1 and q.fault is None


def test_a_gpu_fault_of_a_stopped_second_process_halts_the_queue(q, monkeypatch):
    monkeypatch.setattr(q, "end_group", lambda p: open(q.root / "logs" / "steps_beside.log", "a").write("the GPU process died\n"))
    beside(q, "all well\n")
    q.beside_end("a test")
    q.check_stop()                                    # what it says of being stopped is no fault, nor is what an earlier one said
    beside(q, "HIP error: unknown\n")
    q.beside_end("a test")
    with pytest.raises(SQ.Halt, match="HIP error"):
        q.check_stop()


def test_a_fault_found_while_the_queue_ends_is_kept(q, monkeypatch):
    monkeypatch.setattr(q, "next_event", lambda: (_ for _ in ()).throw(SQ.Stop()))
    monkeypatch.setattr(q, "end_group", lambda p: None)
    monkeypatch.setattr(q, "recover", lambda: beside(q, "HIP error: unknown\n"))
    monkeypatch.setattr(SQ.signal, "signal", lambda *a: None)
    q.run()
    assert "HIP error" in json.loads((q.root / "HALTED").read_text())["why"]


def test_the_progress_page_is_replaced_whole(tmp_path):
    from frc_vision_scout import season_page as SP

    src, dst = tmp_path / "text", tmp_path / "nas" / "QUEUE.md"
    dst.parent.mkdir()
    dst.write_text("old")
    src.write_text("new")
    with open(dst) as reader:                         # whoever reads the old page goes on reading the old one
        assert SP.put(src, str(dst)) is None and reader.read() == "old"
    assert dst.read_text() == "new" and [x.name for x in dst.parent.iterdir()] == ["QUEUE.md"]
    src.unlink()
    assert SP.put(src, str(dst)) and dst.read_text() == "new"


def test_a_copy_that_hangs_is_ended_with_everything_it_started(tmp_path):
    from frc_vision_scout import season_page as SP

    os.mkfifo(tmp_path / "pipe")                      # cp waits for a writer for ever
    t = time.time()
    assert "no answer" in SP.put(tmp_path / "pipe", str(tmp_path / "page"), 0.3) and time.time() - t < 3
    time.sleep(0.2)
    assert not subprocess.run(["pgrep", "-f", str(tmp_path / "pipe")], capture_output=True, text=True).stdout.strip()


def test_a_gpu_fault_that_stands_only_in_a_match_record_halts_the_queue(q, monkeypatch):
    def step(error):
        def run(*a, **k):
            put(q, MS[0], detect={"status": "failed", "error": error, "at": time.time()})
            return 0, "detect failed 3 s"
        monkeypatch.setattr(q, "step", run)
        q._gpu_batch("detect", MS[:1], [], {}, ("detect",), lambda: 100)
    put(q, MS[0])
    step("RuntimeError: HIP out of memory")
    step("the GPU process died during detect (GPU or driver error?); re-run the batch to retry")
    q.state["left_out"].clear()
    with pytest.raises(SQ.Halt, match="qm1, detect: HIP error"):
        step("RuntimeError: HIP error: the operation cannot be performed in the present state")
    was = q.records(MS[:1], ("detect",))
    q.check_records(was)                                         # the record of an earlier step says nothing about this one


def test_a_pack_holds_the_folders_of_its_own_entry_only(q, monkeypatch):
    first, more = {"event": "2026demo", "matches": MS[:1], "keep_folders": True}, {"event": "2026demo", "run": "2026demo-more", "matches": MS[1:]}
    q.cfg["events"] = [first, more]
    for m in MS:
        put(q, m, track=OK)
        (q.work / m).mkdir(parents=True)
    q.save()
    monkeypatch.setattr(q, "step", lambda name, args, *a, **k: (0 if name.startswith("check") else subprocess.run(args).returncode, ""))      # macOS' tar cannot compare
    q.pack(more)
    assert (q.root / "packs/2026demo-more.tar.gz").exists() and not (q.out / MS[1]).exists() and not (q.work / MS[1]).exists()
    assert (q.out / MS[0]).exists() and (q.work / MS[0]).exists()
    assert q.folders(first) == [f"out/{MS[0]}", f"work/{MS[0]}"]


def test_an_event_without_a_list_of_matches_gets_it_before_it_goes_group_by_group(q, monkeypatch):
    q.cfg.update(overlap=True)
    q.ev.update(one_camera=True, seed_from=str(q.root))
    asked = []
    monkeypatch.setattr(q, "step", lambda name, *a, **k: asked.append(name) or (0, ""))
    with pytest.raises(RuntimeError, match="no video of this event"):
        q.run_event(q.ev)
    assert asked == ["prepare"] and not q.state["events_done"]


def test_a_season_without_scoring_is_finished_with_its_tracks(q, monkeypatch):
    from frc_vision_scout import timing_report as TR

    monkeypatch.setattr(SQ, "FINAL_STAGES", ("match_decide", "track"))
    monkeypatch.setattr(TR, "LAST", "track")
    put(q, MS[0], match_decide=OK, track={**OK, "timing": {"start": "2026-12-27T10:00:00+00:00", "end": "2026-12-27T10:01:00+00:00", "parts": {}}})
    q.stage(MS[:1])
    assert q.staged(MS[0]) and not q.staged(MS[1]) and not q.state["tries"] and not q.state["left_out"]
    assert q.env(False)["FRC_SEASON"] == str(SQ.YEAR)
