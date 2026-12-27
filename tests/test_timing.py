"""Where the time goes (timing.py, timing_report.py): the parts of a stage, tries that were replaced, files from before, the real time of an event, two runs
side by side, and a batch of real worker processes with stand-in stages. No model, no video; about 15 seconds.

    PYTHONPATH=src .venv/bin/python -m pytest tests/test_timing.py
"""
import json
import os
import threading
import time
import types
from pathlib import Path

import pytest

from frc_vision_scout import batch, parallel, season_queue
from frc_vision_scout import timing as TM
from frc_vision_scout import timing_report as TR

A, B = "2026xxtst_qm1", "2026xxtst_qm2"
T0 = 1_800_000_000.0


# ------------------------------------------------------------------ the helper
def test_parts_never_overlap_and_add_up():
    @TM.part("whole step")
    def step():
        time.sleep(.05)
        TM.mark("second half")
        time.sleep(.05)
        with TM.part("inner"):
            time.sleep(.05)
        TM.add("measured already", .02)
    with TM.stage() as c:
        time.sleep(.03)
        step()
        d = c.doc()
    p = d["parts"]
    assert set(p) == {"whole step", "second half", "inner", "measured already"} and p["measured already"] == .02
    assert .02 <= p["second half"] < .05 and p["inner"] >= .045      # the measured seconds came off the part that was open
    assert abs(sum(p.values()) + d["other_s"] - d["wall_s"]) < .04 and d["other_s"] >= .025
    assert TM.seconds(d["end"]) - TM.seconds(d["start"]) == pytest.approx(d["wall_s"], abs=.01) and "." in d["start"]
    assert d["cpu_s"] >= 0 and d["peak_mb"] > 5


def test_other_threads_are_beside_and_not_in_the_sum():
    def helper():
        with TM.part("search"):
            time.sleep(.1)
    with TM.stage() as c:
        with TM.part("network"):
            t = threading.Thread(target=helper)
            t.start()
            assert list(parallel.prefetch(iter(range(5)), 2, "decoding")) == list(range(5))
            t.join()
        TM.whole("pass 1", 1.5)
        d = c.doc()
    assert set(d["parts"]) == {"network"} and d["beside"]["search"] >= .09 and sum(d["parts"].values()) <= d["wall_s"] + .01 and d["passes"] == {"pass 1": 1.5}


def test_an_error_leaves_the_parts_in_order_and_outside_a_stage_nothing_happens():
    with TM.stage() as c:
        with pytest.raises(ValueError), TM.part("breaks"):
            raise ValueError
        with TM.part("after"):
            time.sleep(.02)
        assert "after" in c.doc()["parts"] and c.open[c.owner] == [None]
    with TM.part("x"):
        TM.mark("y")
        TM.add("z", 1)
        TM.beside("z", 1)
    assert TM._NOW is None


def test_a_forked_child_does_not_touch_the_clock():
    with TM.stage() as c:
        c.pid += 1
        with TM.part("x"):
            pass
        assert c.parts == {}


def test_pieces_joined():
    a, b = ({"start": TM.iso(T0 + t), "end": TM.iso(T0 + t + 2), "wall_s": 2.0, "cpu_s": 1.0, "other_s": .5, "parts": {"network": 1.5}} for t in (0, 10))
    d = TM.joined([a, None, b])
    assert d["wall_s"] == 4 and d["parts"] == {"network": 3.0} and d["pieces"] == [[a["start"], a["end"]], [b["start"], b["end"]]]
    assert TM.joined([None, a]) is a and TM.joined([]) is None


# ------------------------------------------------------------------ records
def rec(start, wall, status="ok", parts=None, **kw):
    return {"status": status, "seconds": wall, "at": TM.iso(T0 + start + wall),
            "timing": {"start": TM.iso(T0 + start), "end": TM.iso(T0 + start + wall), "wall_s": wall, "cpu_s": wall, "parts": parts or {}, "other_s": wall - sum((parts or {}).values()), **kw}}


def test_what_a_repeated_stage_replaces_stays():
    st = {"stages": {"fuel": rec(0, 5, "failed"), "shots": {"status": "ok", "seconds": 3.0, "at": TM.iso(T0)}}}
    TM.records(st)
    st["stages"]["fuel"] = {"status": "running"}
    st["stages"]["fuel"] = rec(10, 4)
    st["stages"]["fuel"] = {**st["stages"]["fuel"], "note": "the same try"}
    st["stages"].pop("shots")
    st = json.loads(json.dumps(st))
    assert [(e["stage"], e["status"], e["wall_s"]) for e in st["timing"]["earlier"]] == [("fuel", "failed", 5), ("shots", "ok", 3.0)]
    d = TR.summary([{**st, "match": A}])
    assert d["stages"]["fuel"]["mean_s"] == 4 and d["earlier"] == {"tries": 2, "total_s": 8.0, "by": {"fuel failed": 1, "shots ok": 1}} and d["work_s"] == 12
    assert "earlier tries" in TR.table(d) and "8 s of it in earlier tries" in TR.line({**st, "match": A})


def test_nothing_secret_and_no_folder_among_the_settings(monkeypatch):
    for k in ("FRC_X_KEY", "FRC_OUT_DIR", "FRC_API_TOKEN"):
        monkeypatch.setenv(k, "hidden")
    monkeypatch.setenv("FRC_READ_AHEAD", "2")
    s = TM.setup(workers=3)
    assert "hidden" not in json.dumps(s) and s["settings"]["FRC_READ_AHEAD"] == "2" and s["workers"] == 3 and s["code"]


# ------------------------------------------------------------------ files from before
OLD = {"match": A, "stages": {
    "detect": {"status": "ok", "seconds": 28.7, "at": "2026-12-27T03:03:36+00:00", "result": {"compiled_sizes": ["448x1920"], "settings": {"weights": "/x/robot_pose.pt"}, "seconds_split": {
        "decoder_wait": 1.3, "network_field": 23.64, "hand_on": 0.01, "table": 0.15, "add": 0.02, "network_views": {}, "helper_wait": {"fuel": 1.56}, "finish": {"fuel": 0.78, "all": 1.39}}}},
    "track_matched": {"status": "skipped", "at": "2026-12-27T03:04:00+00:00"}, "fuel": {"status": "ok", "seconds": 7.0, "at": "2026-12-27T03:05:00+00:00"},
    "export": {"status": "ok", "seconds": 2.0, "at": "2026-12-27T03:05:02+00:00"}}}


def test_old_files_show_what_they_have():
    d = TR.summary([OLD])
    det = d["stages"]["detect"]
    assert det["parts"]["network on the field picture"]["mean_s"] == 23.64 and det["other"]["mean_s"] == pytest.approx(2.2, abs=.02)
    assert "track_matched" not in d["stages"] and d["stages"]["fuel"]["parts_known"] == 0 and d["without_timing"] == 1 and d["finished"] == 1
    assert d["event"]["elapsed_s"] == pytest.approx(28.7 + 86, abs=.1) and d["made_with"]["compiled detector"] == ["on"]
    t = TR.table(d)
    assert "(no parts noted)" in t and "made before the times were kept" in t
    assert TR.summary([{"match": A, "stages": {}}])["event"] == {} and TR.table(TR.summary([{"match": A}]))


def test_seeded_stages_are_not_this_runs():
    st = {"match": A, "seeded_at": TM.iso(T0 + 100), "stages": {"calibration": rec(0, 5), "fuel": rec(110, 4)}}
    d = TR.summary([st])
    assert set(d["stages"]) == {"fuel"} and d["taken_over"] == {"calibration": 1} and d["event"]["elapsed_s"] == 4


# ------------------------------------------------------------------ an event
def event():
    """qm1 0 to 10 s and 10 to 20 s; qm2 5 to 15 s; a pause of 100 s, then qm2 for 5 s more."""
    return [{"match": A, "stages": {"detect": rec(0, 10, parts={"network": 8.0}), "export": rec(10, 10)}},
            {"match": B, "stages": {"detect": rec(5, 10, parts={"network": 6.0}), "export": rec(120, 5)}}]


def test_event_overlap_pauses_and_rate():
    e = TR.summary(event())["event"]
    assert (e["elapsed_s"], e["busy_s"], e["idle_s"], e["work_s"], e["several_at_once_s"]) == (125, 25, 100, 35, 10)
    assert e["at_once"] == 1.4 and e["matches_per_hour"] == 57.6 and e["pauses_over_a_minute"] == 1
    assert e["pauses"] == [{"from": TM.iso(T0 + 20), "seconds": 100.0}] and e["without_long_pauses"]["elapsed_s"] == 125
    assert TR.event_time([(0, 10), (1000, 1010)], 2)["without_long_pauses"] == {"elapsed_s": 20, "matches_per_hour": 360.0}
    assert TR.several([(0, 10), (10, 20)]) == 0 and TR.union([(5, 6), (0, 5), (8, 9)]) == [[0, 6], [8, 9]]


def test_stage_numbers_shares_and_since():
    d = TR.summary(event())
    s = d["stages"]["detect"]
    assert (s["mean_s"], s["median_s"], s["slowest_s"], s["matches"]) == (10, 10, 10, 2) and s["share"] == round(20 / 35, 4)
    assert s["parts"]["network"]["mean_s"] == 7 and s["parts"]["network"]["slowest_match"] == A and s["other"]["mean_s"] == 3 and s["other"]["share"] == .3
    assert set(TR.summary(event(), since=T0 + 100)["stages"]) == {"export"}


def test_compare_and_the_command(tmp_path, capsys):
    for name, more in (("a", 0), ("b", 4)):
        for st in event() if name == "b" else [*event(), {"match": "2026xxtst_qm3", "stages": {"detect": rec(0, 90)}}]:
            st["stages"]["detect"] = rec(0, 10 + more, parts={"network": 8.0 + more})
            p = tmp_path / name / "out" / st["match"] / "status.json"
            p.parent.mkdir(parents=True)
            p.write_text(json.dumps(st))
    a, b = str(tmp_path / "a"), str(tmp_path / "b")
    assert TR.main(["2026xxtst", "--root", a, "--compare", b, "--json"]) == 0
    got = capsys.readouterr()
    c = json.loads(got.out)
    assert "only the 2 matches both have" in got.err and c["matches"] == [2, 2]
    assert c["stages"]["detect"]["more_s"] == 4 and c["stages"]["detect"]["parts"]["network"] == {"a_s": 8.0, "b_s": 12.0, "more_s": 4.0, "ratio": 1.5}
    for more in ([], ["--csv"], ["--json"], ["--all"], ["--compare", b], ["--compare", b, "--csv"]):
        assert TR.main(["--root", a, *more]) == 0 and "network" in capsys.readouterr().out
    assert TR.main(["2026other", "--root", a]) == 1
    (tmp_path / "a" / "timing").mkdir()                      # an event whose folders are gone: the kept summary
    (tmp_path / "a" / "timing" / "2026other.json").write_text(json.dumps({"summary": TR.summary(event(), title="kept"), "queue": {}}))
    assert TR.main(["2026other", "--root", a]) == 0 and "kept: 2 matches" in capsys.readouterr().out
    assert TR.main([str(tmp_path / "a" / "timing" / "2026other.json"), "--root", a]) == 0


def test_words():
    """The table is for people: attempts and fuel."""
    st = {"match": A, "stages": {s: rec(0, 3) for s in batch.STAGES_MF}}
    t = TR.table(TR.summary([st]))
    assert "attempts (shots)" in t and "balls" not in t.lower()
    src = "".join(p.read_text() for p in Path(TM.__file__).parent.rglob("*.py"))
    import re

    names = re.findall(r'TM\.(?:part|mark|add|beside|task)\((?:[^"()]*(?:\([^)]*\))?[^"()]*, )?f?"([^"]+)"', src)
    assert len(names) > 40 and not [n for n in names if re.search(r"\b(shots?|balls?|launch(es)?)\b", n)]


# ------------------------------------------------------------------ the batch and the queue
def fake_post(m, todo, *_):
    res = {}
    with batch.match_log(m, "test"):
        def fn():
            with TM.part("the work"):
                time.sleep(.1)
        for s in todo:
            def broken():
                fn()
                raise ValueError("no luck")
            if not batch.run_stage_fn(s, broken if (batch.WORK_DIR / m / "break").exists() and s == "fuel" else fn, res):
                break
        if (batch.WORK_DIR / m / "die").exists():
            os._exit(3)
    return {"stages": res}


def runner(tmp_path, monkeypatch, ms):
    for k, d in (("FRC_OUT_DIR", "out"), ("FRC_WORK_DIR", "work")):
        monkeypatch.setenv(k, str(tmp_path / d))      # for the workers
        monkeypatch.setattr(batch, k[4:], tmp_path / d)
        monkeypatch.setattr(batch.cfg, k[4:], tmp_path / d)
        for m in ms:
            (tmp_path / d / m).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "0")
    monkeypatch.setattr(batch, "task_post", fake_post)
    r = batch.Runner(ms, types.SimpleNamespace(
        until=None, force=False, from_stage=None, no_export=True, trim="off", redo_calibration=False, workers=1, pre_first=False,
        threads_per_worker=1, detect_threads=None, detect_restarts=0, detect_stop=None, detect_band=None, detect_device=None,
        detect_cudnn=None, detect_half=None, detect_batch=None, detect_fast=None, detect_prefetch=None))

    def start(m):
        r.phase[m] = "post"
        r.push(0, "post", (m, ["track", "fuel"], "off", False, False))
    monkeypatch.setattr(r, "start", start)
    return r


def test_batch_keeps_failed_tries_waiting_and_a_summary(tmp_path, monkeypatch):
    r = runner(tmp_path, monkeypatch, [A, B])
    (tmp_path / "work" / A / "break").write_text("")
    assert r.run() == 0
    st = json.loads((tmp_path / "out" / A / "status.json").read_text())
    t = st["stages"]["fuel"]["timing"]
    assert st["stages"]["fuel"]["status"] == "failed" and t["parts"]["the work"] >= .09
    late = json.loads((tmp_path / "out" / B / "status.json").read_text())["stages"]["track"]["timing"]
    assert late["waited_s"] > .2 and late["begin_s"] > 0      # one worker: the second match waited for the first
    (tmp_path / "work" / A / "break").unlink()
    r = runner(tmp_path, monkeypatch, [A])
    assert r.run() == 0
    st = json.loads((tmp_path / "out" / A / "status.json").read_text())
    assert [(e["stage"], e["status"]) for e in st["timing"]["earlier"]] == [("track", "ok"), ("fuel", "failed")] and st["stages"]["fuel"]["status"] == "ok"
    assert len(st["timing"]["setups"]) == 1 and st["timing"]["bookkeeping_s"] >= 0
    kept = json.loads((tmp_path / "work/batch/events/2026xxtst/timing.json").read_text())
    assert kept["matches"] == 2 and kept["earlier"]["tries"] == 2 and kept["stages"]["fuel"]["matches"] == 2
    log = (tmp_path / "work/batch/events/2026xxtst/batch.log").read_text()
    assert f"{A}: " in log and "s of work in" in log and "where the time went in this run" in log


def test_a_worker_that_dies_leaves_its_time(tmp_path, monkeypatch):
    r = runner(tmp_path, monkeypatch, [A])
    (tmp_path / "work" / A / "die").write_text("")
    r.run()
    t = r.st[A]["stages"]["track"]
    assert t["status"] == "failed" and t["timing"]["wall_s"] >= .2 and "could not say" in t["timing"]["note"]


def test_a_stopped_batch_leaves_the_time_of_what_ran(tmp_path, monkeypatch):
    r = runner(tmp_path, monkeypatch, [A])
    for s in ("track", "fuel"):
        r.st[A]["stages"][s] = {"status": "running", "at": batch.now()}
    r.begun[("post", A)] = (time.time() - 7, 0.0, ["track", "fuel"])
    r.mark_interrupted(A)
    S = r.st[A]["stages"]
    assert S["track"]["status"] == S["fuel"]["status"] == "interrupted" and 6.9 < S["track"]["timing"]["wall_s"] < 9 and "timing" not in S["fuel"]


def test_queue_keeps_the_times_of_an_entry_whose_folders_go(tmp_path):
    root = tmp_path / "q"
    root.mkdir()
    ev = {"event": "2026xxtst", "run": "second", "matches": [A, B]}
    (root / "queue.json").write_text(json.dumps({"events": [ev]}))
    q = season_queue.Queue(root)
    for st in event():
        p = q.out / st["match"] / "status.json"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps(st))
    q.ev, q.ev_t0 = ev, time.time() - 50
    q.spent("step: detect", 30)
    q.spent("step: detect", 5)
    got = q.event_times(ev)
    for m in (A, B):
        (q.out / m / "status.json").unlink()
    q.keep_times(ev, got)
    q.spent("beside: pack", 12, "second")                    # after the end: into the file
    d = json.loads((root / "timing" / "second.json").read_text())
    assert d["queue"]["spent"] == {"step: detect": [35, 2], "beside: pack": [12, 1]} and 50 <= d["queue"]["whole_s"] < 60 and d["summary"]["finished"] == 2
    assert "second" not in q.state["timing"] and "second" not in json.loads((root / "state.json").read_text())["timing"]
    assert TR.gather(root, ["second"])[0]["finished"] == 2
    q.state["timing"]["second"] = {}                         # run again: the first run's numbers stay beside
    q.ev_t0 = time.time()
    q.keep_times(ev, got)
    assert len(list((root / "timing").glob("second*.json"))) == 2 and json.loads((root / "timing" / "second.json").read_text())["queue"].get("spent") is None


def test_a_record_without_a_time_of_day_still_gives_a_line():
    from frc_vision_scout import timing_report as TR

    assert TR.line({"stages": {"fuel": {"status": "ok", "timing": {"wall_s": 3.0}}}}).startswith("3 s of work in 0 s")
