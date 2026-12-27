"""Time limit per stage (FRC_STAGE_LIMIT, stage_limit.py): a hanging stage is stopped and recorded as failed, the rest goes on.
Real worker processes, no model, no video; about 20 seconds.

    PYTHONPATH=src .venv/bin/python -m pytest tests/test_stage_limit.py
"""
import json
import os
import subprocess
import sys
import time
import types
from pathlib import Path

import psutil

from frc_vision_scout import batch, season_queue, stage_limit

HANG, OTHER, LATER = "2026xxtst_qm1", "2026xxtst_qm2", "2026xxtst_qm3"


def _wait_for_ever(m):
    p = subprocess.Popen(["sleep", "600"])      # stands for the forked children of a hung stage
    (batch.WORK_DIR / m / "child").write_text(str(p.pid))
    p.wait()


def fake_post(m, todo, *_):
    """In a worker: qm1 hangs in its second stage; qm2 is at work then, but no stage of it is over the limit."""
    n = batch.WORK_DIR / m / "runs"
    n.write_text(str(int(n.read_text()) + 1 if n.exists() else 1))
    res = {}
    with batch.match_log(m, "test"):
        for s in todo:
            fn = {HANG: (lambda: _wait_for_ever(m)) if s == "shots" else (lambda: {"n": 1}),
                  OTHER: lambda: time.sleep(2.5)}.get(m, lambda: None)
            if not batch.run_stage_fn(s, fn, res):
                break
    return {"stages": res}


def fake_detect(m, stop):
    res = {}
    with batch.match_log(m, "test"):
        batch.run_stage_fn("detect", (lambda: _wait_for_ever(m)) if m == HANG else (lambda: {"n": 1}), res)
    return {"stages": res}


def _runner(tmp_path, monkeypatch, ms, gpu=False):
    for k, d in (("FRC_OUT_DIR", "out"), ("FRC_WORK_DIR", "work")):
        monkeypatch.setenv(k, str(tmp_path / d))      # for the workers
        monkeypatch.setattr(batch, k[4:], tmp_path / d)
        monkeypatch.setattr(batch.cfg, k[4:], tmp_path / d)
        for m in ms:
            (tmp_path / d / m).mkdir(parents=True)
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "0")
    monkeypatch.setenv("FRC_STAGE_LIMIT", "4")
    monkeypatch.setattr(stage_limit, "LEAST_S", 6.0)
    monkeypatch.setattr(stage_limit, "USUAL_S", {})
    monkeypatch.setattr(batch, "WATCH_S", 0.3)
    monkeypatch.setattr(batch, "task_post", fake_post)
    monkeypatch.setattr(batch, "task_detect", fake_detect)
    r = batch.Runner(ms, types.SimpleNamespace(
        until=None, force=False, from_stage=None, no_export=True, trim="off", redo_calibration=False, workers=2, pre_first=False,
        threads_per_worker=1, detect_threads=None, detect_restarts=0, detect_stop=None, detect_band=None, detect_device=None,
        detect_cudnn=None, detect_half=None, detect_batch=None, detect_fast=None, detect_prefetch=None))

    def start(m):
        r.phase[m] = "detect" if gpu else "post"
        if gpu:
            r.det_q.append(("detect", m))
        else:
            r.push(0, "post", (m, ["track", "shots", "fuel"], "off", False, False))
    monkeypatch.setattr(r, "start", start)
    monkeypatch.setattr(r, "after_detect", lambda m: r.phase.__setitem__(m, "done"))
    monkeypatch.setattr(r, "refresh", lambda m: None)
    for m in ms:
        r.st[m].setdefault("verdict", None)
    return r


def _gone(tmp_path):
    pid = int((tmp_path / "work" / HANG / "child").read_text())
    for _ in range(50):
        try:
            gone = psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
        except psutil.NoSuchProcess:
            gone = True
        if gone:
            return True
        time.sleep(0.1)
    return False


def test_hung_cpu_stage_fails_and_the_others_run(tmp_path, monkeypatch):
    r = _runner(tmp_path, monkeypatch, [HANG, OTHER, LATER])
    t = time.time()
    assert r.run() == 0 and time.time() - t < 60
    st = {m: r.st[m]["stages"] for m in r.matches}
    assert st[HANG]["track"]["status"] == "ok" and st[HANG]["track"]["result"] == {"n": 1}      # finished before: counts
    assert st[HANG]["shots"]["status"] == "failed" and "over its time limit of 6 s" in st[HANG]["shots"]["error"]
    assert st[HANG]["fuel"]["status"] == "not_run"
    for m in (OTHER, LATER):
        assert [st[m][s]["status"] for s in ("track", "shots", "fuel")] == ["ok"] * 3
    runs = {m: (tmp_path / "work" / m / "runs").read_text() for m in r.matches}
    assert runs[HANG] == "1" and runs[OTHER] == "2"      # the innocent one lost its worker and ran again
    assert _gone(tmp_path)


def test_hung_gpu_stage_fails_and_the_next_match_runs(tmp_path, monkeypatch):
    r = _runner(tmp_path, monkeypatch, [HANG, OTHER], gpu=True)
    assert r.run() == 0      # with --detect-restarts 0: a stopped stage is no dead GPU process
    assert "over its time limit" in r.st[HANG]["stages"]["detect"]["error"]
    assert r.st[OTHER]["stages"]["detect"]["status"] == "ok"
    assert _gone(tmp_path)


def fake_autocal(m, pin, peers):
    res = {}
    with batch.match_log(m, "test"):
        time.sleep(1.5)
        batch.run_stage_fn("calibration", (lambda: _wait_for_ever(m)) if m == HANG else (lambda: {"pin": pin}), res)
    return {"stages": res}


def test_an_automatic_camera_fit_is_watched_too(tmp_path, monkeypatch):
    """Its task has no pin for the first fit of an event: that stopped the whole batch (experiment 101, rehearsal)."""
    r = _runner(tmp_path, monkeypatch, [HANG, OTHER])
    monkeypatch.setattr(batch, "task_autocal", fake_autocal)
    monkeypatch.setattr(r, "after_cal", lambda m: r.phase.__setitem__(m, "done"))
    monkeypatch.setattr(batch, "set_calibration_from", lambda *a: None)

    def start(m):
        r.phase[m] = "autocal"
        r.autocal_pending[batch.event_of(m)].add(m)
        r.push(1, "autocal", (m, None, []))
    monkeypatch.setattr(r, "start", start)
    assert r.run() == 0
    assert "over its time limit" in r.st[HANG]["stages"]["calibration"]["error"]
    assert r.st[OTHER]["stages"]["calibration"]["status"] == "ok"
    assert _gone(tmp_path)


def test_first_stage():
    f = batch.first_stage
    assert f("autocal", ("m", None, [])) == "calibration" and f("fitrule", ("2026xxtst", [])) == "fit_rule"
    assert f("pre", ("m", ["precheck", "overlay"], True)) == "precheck" and f("pre", ()) == "precheck" and f("pretrack", ("m",)) == "pretrack" and f("identify_end", ()) == "identify"
    assert f("trk", ("m", "track_matched")) == "track_matched" and f("post", ("m", ["shots", "fuel"])) == "shots"


def test_limits(monkeypatch):
    monkeypatch.delenv("FRC_STAGE_LIMIT", raising=False)
    monkeypatch.delenv("FRC_GPU_SHARED", raising=False)
    assert stage_limit.seconds("identify") is None      # unset: no limits
    monkeypatch.setenv("FRC_STAGE_LIMIT", "4")
    assert stage_limit.seconds("export") == 600 and stage_limit.seconds("identify") == 1100
    monkeypatch.setenv("FRC_GPU_SHARED", "1")            # waiting for room on a shared card is not hanging
    assert stage_limit.seconds("identify") == 1580 and stage_limit.seconds("export") == 600
    # one stage at its limit still ends well inside a rented lane's hold, so that the lane does not halt
    assert max(stage_limit.seconds(s) for s in stage_limit.USUAL_S) < 0.8 * 3600


def test_frozen_time_does_not_count(monkeypatch):
    monkeypatch.setenv("FRC_STAGE_LIMIT", "4")
    now = [100.0]
    monkeypatch.setattr(stage_limit.time, "monotonic", lambda: now[0])
    w = stage_limit.Watch()
    assert w.over("a", "shots") is None
    now[0] += 5000                                       # the queue froze the step on a strained PC
    w.tick()
    assert w.over("a", "shots") is None
    for _ in range(61):
        now[0] += 10
        w.tick()
    assert w.over("a", "shots") == 600.0
    assert w.over("a", "fuel") is None                   # the next stage starts at zero


def test_view_pass_stops_itself_and_only_its_match_fails(tmp_path, monkeypatch):
    code = ("from frc_vision_scout import stage_limit as s; import time; s.LEAST_S, s.USUAL_S = 1.0, {}\n"
            "with s.alarm('views'): pass\n"
            "time.sleep(1.5); print('one match done', flush=True)\n"
            "with s.alarm('views'): time.sleep(60)\n")
    t = time.time()
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=50,
                       env={**os.environ, "FRC_STAGE_LIMIT": "4", "FRC_GPU_SHARED": "0",
                            "PYTHONPATH": str(Path(batch.__file__).parents[1])})
    assert p.returncode == 1 and time.time() - t < 30 and "one match done" in p.stdout
    assert stage_limit.ALARM_RE.search(p.stderr)

    ms, failed, rounds = [HANG, OTHER, LATER], [], []
    q = season_queue.Queue.__new__(season_queue.Queue)   # only views(): no lock, no daemon
    q.cfg, q.out = {**season_queue.DEFAULTS, "python": "python"}, tmp_path
    q.state = {"views_done": {}, "open_step": {"log_at": 0}}
    out = ["", f"{HANG}: no alliance views in this layout\n" + p.stderr]
    for k, f in dict(matches=lambda ev: ms, left_out=lambda m: m in failed, hold=lambda go: go(lambda: 100.0),
                     same_detector=lambda: None, open_step=lambda *a: None, close_step=lambda: None, fallback_check=lambda t_: None,
                     step=lambda name, args, *a: rounds.append(args[-1]), failed=lambda m, *a: failed.append(m),
                     step_text=lambda at: out[1] if len(rounds) == 1 else
                     f"{LATER}: no alliance views in this layout\n").items():
        setattr(q, k, f)
    q.views({})
    assert failed == [OTHER] and rounds == [",".join(ms), LATER]


def test_off_leaves_no_note(tmp_path, monkeypatch):
    monkeypatch.delenv("FRC_STAGE_LIMIT", raising=False)
    p = tmp_path / "stage_now.json"
    with stage_limit.noting(p):
        stage_limit.started("shots", {})
    assert not p.exists()
    monkeypatch.setenv("FRC_STAGE_LIMIT", "4")
    with stage_limit.noting(p):
        stage_limit.started("shots", {"track": {"status": "ok"}})
    assert json.loads(p.read_text())["stage"] == "shots"
