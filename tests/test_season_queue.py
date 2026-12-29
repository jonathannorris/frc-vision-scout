"""Tests for the season queue (season_queue.py) with a stand-in for the pipeline: a script that writes status.json stage by
stage as the batch does, leaves half-written files when it is cut off, and logs every stage it finishes. Checked: a
whole event; pause file, foreign lock, a "game" and SIGKILL in mid-step, each without repeating a finished stage; the lock
is only ever removed by its owner; a failing match is left out; a GPU error halts the queue for good; low disk pauses.
Run: python tests/test_season_queue.py (prints ok) or with pytest."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

from frc_vision_scout import season_page as SP
from frc_vision_scout import season_queue as SQ

SRC = Path(__file__).resolve().parents[1] / "src"
MS = [f"2026test_qm{i}" for i in range(1, 5)]
FAKE = r'''#!%s
import json, os, sys, time
from pathlib import Path
a = sys.argv[1:]
out, work, dash = (Path(os.environ[k]) for k in ("FRC_OUT_DIR", "FRC_WORK_DIR", "FRC_DASH_DIR"))
root = out.parent.parent
D = float(os.environ.get("FAKE_S", "0.05"))
def put(p, st):                                             # whole or not at all, as batch.save_status
    t = p.with_name(".status.tmp"); t.write_text(json.dumps(st)); t.replace(p)
def did(m, s):
    with open(root / "did.txt", "a") as fh: fh.write(f"{m} {s} {os.environ.get('CUDA_VISIBLE_DEVICES', 'gpu')}\n")
if a[1].endswith("views"):
    for m in a[a.index("--match") + 1].split(","):
        (out / m / "view_cameras.json").write_text("half")
        time.sleep(D); (out / m / "view_cameras.json").write_text("{}"); did(m, "views")
        print(m + ": alliance views {}", flush=True)
    sys.exit(0)
ms = a[a.index("--matches") + 1:]
until = a[a.index("--until") + 1] if "--until" in a else "trim"
order = ["identify"] if until == "identify" else ["track_noreads", "match"] if until == "match" else \
        ["detect"] if until == "detect" else ["precheck", "overlay"] if until == "calibration" else \
        ["match_decide", "identify", "track", "shots", "fuel", "figures", "export", "trim"]
for m in ms:
    p = out / m / "status.json"
    for s in order:
        st = json.loads(p.read_text())
        if (st["stages"].get(s) or {}).get("status") == "ok": continue
        st["stages"][s] = {"status": "running"}; put(p, st)
        (out / m / (s + ".txt")).write_text("half")
        if s == "identify":                                  # as the real one: uses tracks that lie there
            if (out / m / "tracks.csv").exists(): did(m, "STALE")
            (out / m / "tracks.csv").write_text("half")
        time.sleep(D)
        if os.environ.get("FAKE_FAIL") == m + ":" + s:
            st["stages"][s] = {"status": "failed", "error": os.environ.get("FAKE_ERR", "broken")}
            put(p, st); print(os.environ.get("FAKE_ERR", "broken"), flush=True); break
        (out / m / (s + ".txt")).write_text("whole " + m + s)
        if s == "detect" and os.environ.get("FAKE_ROBOTS") == m: st["verdict"] = "needs_calibration"
        if s == "export":
            (dash / m).mkdir(parents=True, exist_ok=True)
            for f in ("meta.json", "frames.json"): (dash / m / f).write_text(json.dumps([m, f] + ([os.environ["MARK"]] if "MARK" in os.environ else [])))
        st["stages"][s] = {"status": "ok", "result": {"device": "cuda"}}; put(p, st); did(m, s)
'''


def setup(t: Path, **kw) -> Path:
    root = t / "q"
    root.mkdir(parents=True)
    src = t / "seed"
    for m in MS:
        d = src / m
        d.mkdir(parents=True)
        for f in SQ.SEED_FILES:
            (d / f).write_text("{}")
        (d / "status.json").write_text(json.dumps({"stages": {
            **{s: {"status": "ok"} for s in SQ.SEED_STAGES}, "identify": {"status": "ok"}, "track": {"status": "ok"}}}))
    fake = root / "fake.py"
    fake.write_text(FAKE % sys.executable)
    fake.chmod(0o755)
    env = {"FAKE_S": 0.05, **kw.pop("env", {})}
    cfg = {"events": [{"event": "2026test", "matches": MS, "seed_from": str(src), "pack": kw.pop("pack", False)}],
           "python": str(fake), "env": env, "lock": str(t / "gpu-lock"), "game_pattern": f"[s]tandin-game-{os.getpid()}",
           "min_free_gb": 0, "load_max": 1e6, "load_resume": 1e6, "gpu_pause_s": 0, "views_group": 2, "reads_group": 2,
           "kernel_log": False, **kw}
    (root / "queue.json").write_text(json.dumps(cfg))
    return root


def start(root: Path) -> subprocess.Popen:
    # no os.sync() after a step: it writes out the whole machine, on a busy Mac 0.7 s, longer than the tests wait
    code = "import sys; from frc_vision_scout import season_queue as S; S.POLL_S = 0.05; S.os.sync = lambda: None; sys.exit(S.main(sys.argv[1:]))"
    return subprocess.Popen([sys.executable, "-c", code, "--root", str(root), "run"], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": str(SRC)})


def did(root: Path) -> list[str]:
    p = root / "did.txt"
    return p.read_text().splitlines() if p.exists() else []


STOP_S = 3        # the queue gives the card back within this after a game, a PAUSE file or another job's lock: 0.2 s on a quiet PC, 0.7 s at a load of 44
WAIT_S = 300      # for a queue of real processes, some twenty of them one after the other: 60 to 76 s on a quiet Mac, more beside other work. Only a cap: a test ends as soon as the queue does


def until(fn, s=60.0):
    end = time.time() + s
    while not fn():
        assert time.time() < end, "waited too long"
        time.sleep(0.02)


def check_whole(root: Path, t: Path, ms=MS) -> None:
    lines = [x.rsplit(" ", 1)[0] for x in did(root)]
    assert len(lines) == len(set(lines)), "a finished stage ran twice"
    assert not [x for x in lines if x.endswith("STALE")], "identify used the tracks of a cut-off run"
    for m in ms:
        assert json.loads((root / "staged/2026test" / m / "frames.json").read_text()) == [m, "frames.json"]
    assert not (t / "gpu-lock").exists()
    assert not [p for p in (root / "staged").rglob(".*")]


def test_a_long_gap_in_the_recording_is_named_on_the_day(tmp_path):
    root = setup(tmp_path)
    q, m, n = SQ.Queue(root), *MS[:2]
    q.ev = q.cfg["events"][0]
    gap = lambda s: {"clock_gaps": [{"frame": 1304, "missing_s": s, "note": f"{s} seconds are missing from the recording."}]}      # noqa: E731

    def finished(m, meta):
        st = {"stages": {s: {"status": "ok"} for s in SQ.FINAL_STAGES}}
        (q.out / m).mkdir(parents=True, exist_ok=True)
        (q.dash / m).mkdir(parents=True, exist_ok=True)
        (q.out / m / "status.json").write_text(json.dumps(st))
        (q.dash / m / "meta.json").write_text(json.dumps(meta))
        (q.dash / m / "frames.json").write_text("{}")
        shutil.rmtree(q.staged_dir(m), ignore_errors=True)
        q.stage([m])
    finished(m, gap(39))
    finished(n, gap(4))
    assert f"look at {m}: 39 seconds are missing" in q.status() and f"look at {n}" not in q.status()
    assert f"{m}: done, LOOK: 39 seconds" in (root / "logs/queue.log").read_text()
    assert SQ.Queue(root).state["looks"] == {m: "39 seconds are missing from the recording."}
    finished(m, {})                                          # run again from a whole recording
    assert "look at" not in q.status()


def test_whole_event(tmp_path):
    root = setup(tmp_path, pack=True)
    assert start(root).wait(WAIT_S) == 0
    check_whole(root, tmp_path)
    for x in did(root):                       # GPU steps see the GPU, CPU steps do not
        m, s, gpu = (x + " ").split(" ")[:3]
        assert (gpu == "gpu") == (s in ("views", "identify", "track_noreads", "match")), x
    order = [x.split()[0] for x in did(root) if " match_decide" in x]
    assert order == MS
    if sys.platform.startswith("linux"):      # needs GNU tar's compare; without it the folders just stay
        assert (root / "packs/2026test.tar.gz").exists() and not list((root / "data/out").glob("2026test_*"))
    n = len(did(root))
    assert start(root).wait(WAIT_S) == 0 and len(did(root)) == n      # finished: nothing runs again


def interrupted(tmp_path, on, off, at=(3, 9, 20)):
    root = setup(tmp_path, env={"FAKE_S": 0.15})
    p = start(root)
    for k in at:
        until(lambda: len(did(root)) >= k)
        lock = SQ.GpuLock(tmp_path / "gpu-lock", root.resolve())
        on(root)
        t0, free = time.time(), 0
        while free < 3 and time.time() - t0 < STOP_S:      # three looks: between two steps the lock is free for a moment too
            free = 0 if lock.mine() else free + 1
            time.sleep(0.1)
        took, n = time.time() - t0, len(did(root))
        assert free == 3, f"the card was not given back within {took:.1f} s"
        time.sleep(0.5)
        assert len(did(root)) == n and not lock.mine(), f"it kept working (the card was free after {took:.1f} s)"
        assert "paused" in SQ.Queue(root).status()
        off(root)
    assert p.wait(WAIT_S) == 0
    check_whole(root, tmp_path)


def test_pause_file(tmp_path):
    interrupted(tmp_path, lambda r: (r / "PAUSE").write_text("test"), lambda r: (r / "PAUSE").unlink())


def test_foreign_lock(tmp_path):
    L = tmp_path / "gpu-lock"

    def on(root):
        until(lambda: SQ.rename_noreplace(mk(), L))

    def mk():
        d = tmp_path / "other"
        d.mkdir(exist_ok=True)
        return d

    def off(root):
        assert L.exists(), "somebody else's lock was removed"
        L.rmdir()
    interrupted(tmp_path, on, off)


def test_game(tmp_path):
    procs = []

    def on(root):
        procs.append(subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", f"standin-game-{os.getpid()}"]))

    def off(root):
        procs[-1].kill()
        procs[-1].wait()
    interrupted(tmp_path, on, off)


def test_killed_and_started_again(tmp_path):
    root = setup(tmp_path, env={"FAKE_S": 0.15})
    for k in (1, 6, 12, 22):
        p = start(root)
        until(lambda: len(did(root)) >= k)
        os.kill(p.pid, signal.SIGKILL)
        p.wait()
        subprocess.run(["pkill", "-KILL", "-f", str(root / "fake.py")])      # systemd does this (KillMode=control-group)
    if (tmp_path / "gpu-lock").exists():
        assert SQ.main(["--root", str(root), "unlock"]) == 0 and not (tmp_path / "gpu-lock").exists()
    assert start(root).wait(WAIT_S) == 0
    check_whole(root, tmp_path)


def test_reboot_redoes_the_cut_off_step(tmp_path):
    root = setup(tmp_path, env={"FAKE_S": 0.15})
    p = start(root)
    until(lambda: any(" track " in x for x in did(root)))
    os.kill(p.pid, signal.SIGKILL)
    p.wait()
    subprocess.run(["pkill", "-KILL", "-f", str(root / "fake.py")])
    st = json.loads((root / "state.json").read_text())
    had = {m: set(v) for m, v in st["open_step"]["done"].items()}
    st["open_step"]["boot"] = "an earlier boot"
    (root / "state.json").write_text(json.dumps(st))
    n = len(did(root))
    assert start(root).wait(WAIT_S) == 0
    again = [x.split()[:2] for x in did(root)[n:]]
    assert [MS[0], "match_decide"] in again and [MS[0], "track"] in again
    assert not [x for x in again if x[1] in had.get(x[0], ())]          # what was safe before the step is not repeated
    assert all((root / "staged/2026test" / m / "meta.json").exists() for m in MS)


def test_unreadable_status_starts_the_match_again(tmp_path):
    root = setup(tmp_path, env={"FAKE_S": 0.15})
    p = start(root)
    until(lambda: any(" identify " in x for x in did(root)))
    p.send_signal(signal.SIGTERM)
    p.wait(10)
    (root / "data/out" / MS[3] / "status.json").write_text("")
    assert start(root).wait(WAIT_S) == 0
    assert all((root / "staged/2026test" / m / "meta.json").exists() for m in MS)
    assert [x.split()[:2] for x in did(root)].count([MS[3], "views"]) == 2


def test_stopped(tmp_path):
    root = setup(tmp_path, env={"FAKE_S": 0.3})
    p = start(root)
    until(lambda: len(did(root)) >= 1)
    p.send_signal(signal.SIGTERM)
    assert p.wait(10) == 0
    assert not (tmp_path / "gpu-lock").exists()
    assert "stopped on request" in SQ.Queue(root).status()
    assert start(root).wait(WAIT_S) == 0
    check_whole(root, tmp_path)


def test_stopping_daemon_and_child_together_is_no_failure(tmp_path):
    root = setup(tmp_path, env={"FAKE_S": 0.3})
    p = start(root)
    until(lambda: any(" identify " in x for x in did(root)))
    kids = subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()
    for k in kids:
        try:
            os.kill(int(k), signal.SIGTERM)
        except ProcessLookupError:                    # ended by itself just now
            pass
    p.send_signal(signal.SIGTERM)                     # as systemd does with KillMode=control-group
    assert kids and p.wait(10) == 0
    assert not json.loads((root / "state.json").read_text())["tries"]
    assert start(root).wait(WAIT_S) == 0
    check_whole(root, tmp_path)


def test_event_with_fits_but_no_detections(tmp_path):
    root = setup(tmp_path, env={"FAKE_ROBOTS": MS[2]})
    c = json.loads((root / "queue.json").read_text())
    c["events"][0]["seed_until"] = "calibration"
    (root / "queue.json").write_text(json.dumps(c))
    for m in MS:
        (tmp_path / "seed" / m / "detections.csv").unlink()
    assert start(root).wait(WAIT_S) == 0
    check_whole(root, tmp_path, [m for m in MS if m != MS[2]])
    assert [x.split()[0] for x in did(root) if " detect gpu" in x] == MS
    assert "robots check" in json.loads((root / "state.json").read_text())["left_out"][MS[2]]


def test_missing_layout_weights_stop_the_queue(tmp_path):
    root = setup(tmp_path, env={"FAKE_FAIL": MS[0] + ":detect",
                                "FAKE_ERR": "FileNotFoundError: layout weights required but missing: a.pt (x)"})
    c = json.loads((root / "queue.json").read_text())
    c["events"][0]["seed_until"] = "calibration"
    (root / "queue.json").write_text(json.dumps(c))
    assert start(root).wait(WAIT_S) == 1
    s = json.loads((root / "state.json").read_text())
    assert "layout weights required but missing: a.pt" in s["stopped_why"] and not s["left_out"]
    assert not (tmp_path / "gpu-lock").exists() and not (root / "staged").exists()
    assert SQ.Queue(root).env(True)["FRC_DETECT_LAYOUT_WEIGHTS"] == "require"
    assert SQ.NO_WEIGHTS_RE.search("2026x_qm1: layout weights /a/b.pt missing; using /a/c.pt")


def test_hand_made_records_are_seeded(tmp_path):
    root = setup(tmp_path)
    for f in ("no_show_checks.json", "bumper_reads.json"):
        (tmp_path / "seed" / MS[0] / f).write_text('{"absent": []}')
    assert start(root).wait(WAIT_S) == 0
    assert (root / "data/out" / MS[0] / "no_show_checks.json").exists() and (root / "data/out" / MS[0] / "bumper_reads.json").exists()
    assert not (root / "data/out" / MS[1] / "no_show_checks.json").exists()


def test_failed_match_left_out(tmp_path):
    root = setup(tmp_path, env={"FAKE_FAIL": "2026test_qm2:shots"})
    assert start(root).wait(WAIT_S) == 0
    check_whole(root, tmp_path, [m for m in MS if m != "2026test_qm2"])
    assert not (root / "staged/2026test/2026test_qm2").exists()
    assert "3 done, 1 failed, 0 left" in SQ.Queue(root).status()


def test_a_slow_hold_goes_on_in_the_next_one(tmp_path):
    root = setup(tmp_path, env={"FAKE_S": 0.5}, hold_max_s=1.6, views_group=4)
    assert start(root).wait(WAIT_S) == 0
    check_whole(root, tmp_path)
    assert "over its time limit" in (root / "logs/queue.log").read_text()


def test_a_hold_without_any_progress_halts(tmp_path):
    root = setup(tmp_path, env={"FAKE_S": 5}, hold_max_s=0.6)
    assert start(root).wait(WAIT_S) == 0
    assert (root / "HALTED").exists() and not (tmp_path / "gpu-lock").exists() and not did(root)


def test_progress_page_text(tmp_path):
    from datetime import datetime

    ev = [{"key": f"e{i}", "total": 10, "done": 0, "set_aside": [], "finished": False, "now": i == 1, "cameras": i == 2} for i in range(6)]
    ev[0].update(done=10, finished=True)
    ev[1].update(done=4, set_aside=["e1_qm46", "e1_sf6m1"])
    d = {k: dict(key=k, name=n, matches=71, with_video=70) for k, n in (("e4", "Queued"), ("x1", "First"), ("x2", "Second"), ("x3", "Third"))}
    pg = {"names": {"e0": "Zero", "e1": "One"}, "site": {"e0": "older"},
          "download_now": [d["e4"], d["x1"]], "later": [d["x1"], d["x2"], d["x3"]], "notes": ["A note."]}
    q = {e["key"] for e in ev}
    n, l, mv = SP.lists(pg, q, 4, [])
    assert ([x["key"] for x in n], [x["key"] for x in l], mv) == (["x1"], ["x2", "x3"], [])     # queued ones and doubles gone
    t = SP.render(ev, pg, n, l, at=datetime(2026, 12, 21, 0, 5))
    assert "Last updated: 21 December 2026, 12:05 AM" in t
    now_, later = t.split("## Later")[0], t.split("## Later")[1].split("## Progress")[0]
    assert "\n- `x1` | First | 71 matches, 70 with a video | https://www.thebluealliance.com/event/x1\n" in now_
    assert "`x2`" in later and "`x1`" not in later and "`e4`" not in now_ + later
    assert "| Zero | `e0` | 10 of 10 | Finished, being checked | Older version |" in t
    assert "| One | `e1` | 4 of 10 | Running now | No |" in t and "| e3 | `e3` | 0 of 10 | Next | No |" in t
    assert "| e2 | `e2` | 0 of 10 | Waiting, cameras being set up | No |" in t and "- A note." in t
    assert "- One: qualification 46, semifinal 6 could not be processed and are set aside." in t
    assert "New tracker" not in t                                 # only what queue_page.json says is published
    assert t.index("## How a finished download") < t.index("## Deleting videos")
    n, l, mv = SP.lists(pg, q, 3, [])                             # three waiting and one being downloaded: enough
    assert [x["key"] for x in n] == ["x1"] and not mv
    n, l, mv = SP.lists(pg, q, 2, [])
    assert [x["key"] for x in n] == ["x1", "x2"] and mv == ["x2"]
    n, l, mv = SP.lists(pg, q, 9, mv)                             # more were queued since: it stays
    assert [x["key"] for x in n] == ["x1", "x2"] and [x["key"] for x in l] == ["x3"]
    n, l, mv = SP.lists(pg, q | {"x1", "x2"}, 9, mv)              # gone once in the queue; "None" when empty
    assert not n and "to download.\n\nNone\n" in SP.render(ev, pg, n, l)
    t = SP.render(ev, {**pg, "site": {"e0": "new"}}, n, l, "It has stopped.")
    assert "**It has stopped.**" in t and "| Finished | New tracker |" in t and "| Stopped | No |" in t


def test_page_names_further_matches_of_an_event():
    e = {"total": 24, "done": 24, "set_aside": [], "finished": True, "now": False, "cameras": False, "key": "e0", "second": True}
    pg = {"downloads": False, "names": {"e0": "Zero", "e0-more": "Zero, 24 further matches"}, "site": {"e0": "new"}}
    t = SP.render([{**e, "run": "e0-more"}, {**e, "run": "e0-v2"}], pg, [], [])
    assert "| Zero, 24 further matches | `e0` | 24 of 24 | Finished, being checked | No |" in t and "| Zero, second pass | `e0` | 24 of 24 | Finished | New tracker |" in t


def test_page_without_the_progress_table():
    d = dict(key="x1", name="First", matches=71, with_video=70); ev = [{"key": "e0", "total": 10, "done": 0, "set_aside": [], "finished": False, "now": False, "cameras": False}]
    pg = {"progress": False, "notes": ["The progress is on another page."]}
    t = SP.render(ev, pg, [d], [], "The run is paused.")
    assert "- `x1` | First | 71 matches" in t and "- The progress is on another page.\n" in t and "How a finished download should look" in t
    assert "| Event |" not in t and "`e0`" not in t and "paused" not in t


def test_progress_page_is_kept_up_to_date(tmp_path):
    nas = tmp_path / "nas"
    nas.mkdir()
    (nas / "other.txt").write_text("mine")
    root = setup(tmp_path, env={"FAKE_S": 0.2})
    (root / "queue_page.json").write_text(json.dumps({"path": str(nas / "QUEUE.md"), "names": {"2026test": "Test"}}))
    p = start(root)
    until(lambda: "| Test | `2026test` | 2 of 4 | Running now | No |" in
          ((nas / "QUEUE.md").read_text() if (nas / "QUEUE.md").exists() else ""), 60)
    assert p.wait(WAIT_S) == 0
    t = (nas / "QUEUE.md").read_text()
    assert "| 4 of 4 | Finished, being checked | No |" in t
    assert str(tmp_path) not in t and sorted(x.name for x in nas.iterdir()) == ["QUEUE.md", "other.txt"]
    assert (nas / "other.txt").read_text() == "mine"


def test_second_pass_over_some_matches(tmp_path):
    """Matches of an event run again from their stored inputs, with the first run's photo store and settings of their own."""
    lib = tmp_path / "first" / "2026test" / "model" / "matches"
    lib.mkdir(parents=True)
    (lib / "2026test_qm1.json").write_text("photos")
    root = setup(tmp_path, pack=True)
    again = [MS[1], MS[3]]
    c = json.loads((root / "queue.json").read_text())
    c["events"].append({"event": "2026test", "run": "2026test-views", "matches": again, "seed_from": str(tmp_path / "seed"),
                        "pack": True, "library_from": str(tmp_path / "first"), "env": {"MARK": "second"}})
    (root / "queue.json").write_text(json.dumps(c))
    later = [{"key": f"n{i}", "name": f"N{i}", "matches": 1, "with_video": 1} for i in range(6)]
    (root / "queue_page.json").write_text(json.dumps({"path": str(tmp_path / "QUEUE.md"), "names": {"2026test": "Test"}, "later": later}))
    if not sys.platform.startswith("linux"):                      # without GNU tar's compare the first pass's folders stay,
        assert start(root).wait(WAIT_S) == 1                          # and a second pass never starts on top of them
        assert "still has folders of an earlier pass" in json.loads((root / "state.json").read_text())["stopped_why"]
        return
    assert start(root).wait(WAIT_S) == 0
    for m in MS:                                                  # the first pass's results are untouched
        assert json.loads((root / "staged/2026test" / m / "meta.json").read_text()) == [m, "meta.json"]
    s2 = root / "staged/2026test-views"
    assert sorted(x.name for x in s2.iterdir()) == again
    assert json.loads((s2 / MS[1] / "meta.json").read_text()) == [MS[1], "meta.json", "second"]
    assert (root / "data/work/library_match/2026test/model/matches/2026test_qm1.json").read_text() == "photos"
    assert [x.split()[0] for x in did(root) if " views" in x] == MS + again
    assert {p.name for p in (root / "packs").glob("*.tar.gz")} == {"2026test.tar.gz", "2026test-views.tar.gz"}
    t = (tmp_path / "QUEUE.md").read_text()
    assert "| Test | `2026test` | 4 of 4 |" in t and "| Test, second pass | `2026test` | 2 of 2 |" in t
    assert "`n3`" in t.split("## Later")[0] and "`n4`" not in t.split("## Later")[0]      # no event waits: four to download
    st = SQ.Queue(root).status()
    assert "2026test: 4 done" in st and "2026test-views: 2 done" in st
    n = len(did(root))
    assert start(root).wait(WAIT_S) == 0 and len(did(root)) == n


def test_page_lists_videos_that_are_here_already():
    """"skip" in queue_page.json: a section of its own behind the two download lists, whose lines stay as another program reads them; only events
    that are to be downloaded, matches in playing order; no section when there is nothing to skip."""
    page = {"skip": {"2026arc": ["2026arc_sf3m1", "2026arc_qm11", "2026arc_f1m1", "2026arc_qm2"], "2026mil": [], "2026gal": ["2026gal_qm1"]}}
    now = [{"key": "2026arc", "name": "Archimedes", "matches": 141, "with_video": 141}, {"key": "2026mil", "name": "Milstein", "matches": 139, "with_video": 138}]
    t = SP.render([], page, now, [])
    a, b, c = (t.index(x) for x in ("## Download now", "## Later", "## Already here"))
    assert a < b < c < t.index("## Progress")
    assert t[a:b].count("\n- `2026") == 2 and SP.line(now[0]) in t[a:b]
    assert "- `2026arc`, 4 videos: qm2, qm11, sf3m1, f1m1\n" in t[c:]
    assert "2026mil" not in t[c:] and "2026gal" not in t                  # nothing to skip; not in the list to download
    assert "Already here" not in SP.render([], {}, now, []) and "Already here" not in SP.render([], page, [], [])


def test_page_says_that_the_queue_is_paused(tmp_path):
    root, page = setup(tmp_path), tmp_path / "QUEUE.md"
    (root / "queue_page.json").write_text(json.dumps({"path": str(page), "paused": "Paused for experiments; downloads can go on.", "download_now": [], "later": []}))
    (root / "PAUSE").write_text("experiments first")
    assert SQ.main(["--root", str(root), "page"]) == 0 and "**Paused for experiments; downloads can go on.**" in page.read_text()
    p = start(root)                                                # as after a reboot: waits, and the sentence stays
    time.sleep(1.5)
    assert p.poll() is None and not did(root) and "**Paused for experiments" in page.read_text()
    (root / "PAUSE").unlink()
    assert p.wait(WAIT_S) == 0 and "Paused for experiments" not in page.read_text()


def test_one_entry_alone_waits(tmp_path):
    """"hold" in an entry: detection-free work ahead in its turn, the entry behind it goes on, the held one follows when its file is there."""
    root = setup(tmp_path, wait_poll_s=0.1)
    c = json.loads((root / "queue.json").read_text())
    e = c["events"][0]
    c["events"] = [{**e, "run": "held", "matches": MS[:2], "hold": "GO_held", "ahead": True, "ahead_gb": 0}, {**e, "matches": MS[2:]}]
    (root / "queue.json").write_text(json.dumps(c))
    p = start(root)
    until(lambda: "waits for the go-ahead (file GO_held)" in ((SQ.read_json(root / "state.json") or {}).get("paused_why") or ""), WAIT_S)
    d = [x.split()[:2] for x in did(root)]
    assert d[:2] == [[MS[0], "views"], [MS[1], "views"]] and [MS[0], "identify"] not in d and (root / "staged/2026test" / MS[3]).exists()
    (root / "GO_held").write_text("")
    assert p.wait(WAIT_S) == 0 and (root / "staged/held" / MS[1] / "meta.json").exists()


def test_reading_and_tracking_overlapped(tmp_path):
    """"overlap": the matcher's own pass first, then everything to the export in one GPU step; cut off by a pause and by SIGKILL without a
    stage twice; the same exports as the two halves."""
    root = setup(tmp_path, overlap=True, overlap_group=3, env={"FAKE_S": 0.1})
    p = start(root)
    until(lambda: any(" track " in x for x in did(root)))
    (root / "PAUSE").write_text("")
    until(lambda: not (tmp_path / "gpu-lock").exists())
    n = len(did(root))
    time.sleep(0.5)
    assert len(did(root)) == n
    (root / "PAUSE").unlink()
    until(lambda: len(did(root)) > n + 3)
    p.kill()
    p.wait()
    subprocess.run(["pkill", "-KILL", "-f", str(root / "fake.py")])      # systemd does this (KillMode=control-group)
    assert start(root).wait(WAIT_S) == 0
    check_whole(root, tmp_path)
    x = [y.split()[:2] for y in did(root)]
    for m in MS:                                      # per match: the pass without views and the matcher, then the reader, then the tracks
        o = [b for a, b in x if a == m]
        assert o.index("track_noreads") < o.index("match") < o.index("match_decide") < o.index("identify") < o.index("track") < o.index("export"), o


def test_only_a_strained_pc_stops_the_cpu_steps(tmp_path, monkeypatch):
    """Load up to 18, 2.5 GB of memory and 90 C are the limits; between a stop and going on there is some room."""
    root = setup(tmp_path, load_max=18, load_resume=15)
    q = SQ.Queue(root)
    now = {"load": 17.0, "mem": 2.6, "temp": 89.0}
    monkeypatch.setattr(SQ.os, "getloadavg", lambda: (now["load"], 0, 0))
    monkeypatch.setattr(SQ, "mem_available_gb", lambda: now["mem"])
    monkeypatch.setattr(SQ, "cpu_temp_c", lambda: now["temp"])
    monkeypatch.setattr(SQ, "POLL_S", 0.05)
    assert q.strained() is None and q.blocked_between() is None          # a busy PC, but the queue keeps to its share
    for k, bad, still, fine in (("load", 18.5, 16.0, 14.0), ("mem", 2.4, 2.8, 3.1), ("temp", 91.0, 87.0, 84.0)):
        ok = dict(load=10.0, mem=6.0, temp=70.0)
        now.update(ok, **{k: bad})
        assert q.strained() and q.blocked_between()[0] == "load"
        now[k] = still
        assert q.strained() is None and q.strained(resting=True)
        now[k] = fine
        assert q.strained(resting=True) is None
    now.update(ok)
    child = [sys.executable, "-u", "-c", "import time\nfor i in range(40): print(i); time.sleep(.05)"]
    seen = []

    def temp():                                       # hot from the 5th to the 15th look
        seen.append(1)
        return 95.0 if 5 <= len(seen) < 15 else 70.0
    monkeypatch.setattr(SQ, "cpu_temp_c", temp)
    code, text = q.step("a CPU step", child, False, 60)
    assert code == 0 and text.split()[-1] == "39"                       # stood still, went on, lost nothing
    log = (root / "logs/queue.log").read_text()
    assert "standing still, processor at 95 C" in log and "goes on after" in log
    seen.clear()
    log0 = log.count("standing still")
    monkeypatch.setattr(SQ, "cpu_temp_c", lambda: 95.0)       # a GPU step with CPU work in it is ended instead of frozen
    try:
        q.step("an overlapped step", child, True, 60, busy=True)
        raise AssertionError("not ended")
    except SQ.Yield as e:
        assert "processor at 95 C" in str(e)
    assert q.step("a GPU step", child, True, 60)[0] == 0 and (root / "logs/queue.log").read_text().count("standing still") == log0


def test_pack_straight_to_the_other_disk(tmp_path):
    if not sys.platform.startswith("linux"):                   # GNU tar's compare
        return
    nas = tmp_path / "nas"
    root = setup(tmp_path, pack=True, packs_to=str(nas), pack_direct=True)
    assert start(root).wait(WAIT_S) == 0
    assert (nas / "2026test.tar.gz").exists() and not list((root / "packs").glob("*")) and not list((root / "data/out").glob("2026test_*"))
    assert "2026test" in json.loads((root / "state.json").read_text())["packs_sent"] and not list((root / "data/dash").glob("*"))
    old = (nas / "2026test.tar.gz").read_bytes()
    for f in ("state.json", "staged"):
        shutil.rmtree(root / f) if (root / f).is_dir() else (root / f).unlink()
    assert start(root).wait(WAIT_S) == 0                           # again: the pack that is there is not touched, the folders stay
    assert (nas / "2026test.tar.gz").read_bytes() == old and list((root / "data/out").glob("2026test_*"))


def test_the_pack_does_not_hold_up_the_next_event(tmp_path):
    """An entry that keeps its folders is packed beside the next entry's work; a stop in the middle leaves no half pack, and the next start makes it again."""
    if not sys.platform.startswith("linux"):                   # GNU tar's compare
        return
    b = tmp_path / "bin"
    b.mkdir()
    (b / "tar").write_text(f"#!/bin/sh\nsleep 1.5\nexec {shutil.which('tar')} \"$@\"\n")      # a slow disk
    (b / "tar").chmod(0o755)
    root = setup(tmp_path, pack=True, packs_to=str(tmp_path / "nas"), pack_direct=True, env={"FAKE_S": 0.2, "PATH": f"{b}:{os.environ['PATH']}"})
    c = json.loads((root / "queue.json").read_text())
    c["events"] = [{**c["events"][0], "keep_folders": True, "matches": MS[:2]}, {**c["events"][0], "run": "second", "pack": False, "event": "2026next", "matches": []}]
    src2 = tmp_path / "seed2"
    for m in MS[:2]:
        shutil.copytree(tmp_path / "seed" / m, src2 / m.replace("2026test", "2026next"))
    c["events"][1].update(seed_from=str(src2), matches=[m.replace("2026test", "2026next") for m in MS[:2]])
    (root / "queue.json").write_text(json.dumps(c))
    p, log, nas = start(root), lambda: (root / "logs/queue.log").read_text() if (root / "logs/queue.log").exists() else "", tmp_path / "nas"      # noqa: E731
    until(lambda: "2026test: pack begun" in log())
    assert "second: start or go on" in log() and "2026test" not in json.loads((root / "state.json").read_text())["packed"]
    p.send_signal(signal.SIGTERM)
    p.wait(20)
    assert "pack stopped, the queue ends" in log() and not list(nas.glob("*")) and not list(nas.glob(".*"))
    assert start(root).wait(WAIT_S) == 0
    s = json.loads((root / "state.json").read_text())
    assert (nas / "2026test.tar.gz").exists() and "2026test" in s["packed"] and "2026test" in s["packs_sent"] and not s["to_pack"]
    assert list((root / "data/out").glob("2026test_*")) and "second: finished, 2 of 2 matches" in log()


def test_kept_crops_are_limited(tmp_path):
    q = SQ.Queue.__new__(SQ.Queue)
    q.cfg, q.work = {**SQ.DEFAULTS, "crops_max": 3, "env": {"FRC_KEEP_CROPS": 1}}, tmp_path
    for m in "ab":
        (tmp_path / m / "identity").mkdir(parents=True)
        (tmp_path / m / "identity" / "kept_crops.pkl").write_text("x")
    assert q.crops_env(1) == {} and q.crops_env(2) == {"FRC_KEEP_CROPS": "0"}
    q.cfg["env"] = {}
    assert q.crops_env(99) == {}


def test_beside_waits_while_its_crops_would_be_too_many(tmp_path, monkeypatch):
    root, more = beside(tmp_path, one_camera=False)
    q, n = SQ.Queue(root), []
    q.cfg.update(crops_max=3, env={"FRC_KEEP_CROPS": 1})
    monkeypatch.setattr(q, "detect_next", lambda: (q.cfg["events"][1], more, "detect"))
    for i in range(3):
        n.append(q.beside_detect() is not None)
        (q.work / f"x{i}" / "identity").mkdir(parents=True)
        (q.work / f"x{i}" / "identity" / "kept_crops.pkl").write_text("x")
    assert n == [True, True, False]                   # two more fit beside none and one, not beside two
    q.cfg["env"] = {}
    assert q.beside_detect() is not None              # nothing is kept, nothing to wait for


def test_tune_counts_again_after_a_restart(tmp_path):
    root = setup(tmp_path)
    (root / "tune.json").write_text(json.dumps({"workers": 3}))
    for _ in range(2):
        q = SQ.Queue(root)
        q.tune()
        assert q.cfg["workers"] == 3
    q.cfg["workers"] = 2
    q.tune()
    assert q.cfg["workers"] == 2                      # taken once while it runs


def test_score_bars_are_read_beside_the_detections(tmp_path):
    """The real processes: an event that starts from its camera fits; a pause stops the reading, and it goes on afterwards."""
    root = setup(tmp_path, env={"FAKE_S": 0.3})
    c = json.loads((root / "queue.json").read_text())
    c["events"][0]["seed_until"] = "cameras"
    (root / "queue.json").write_text(json.dumps(c))
    code = "import sys; from frc_vision_scout import season_queue as S; S.POLL_S = 0.05; S.os.sync = lambda: None; S.mem_available_gb = lambda: 9.0; sys.exit(S.main(sys.argv[1:]))"
    p = subprocess.Popen([sys.executable, "-c", code, "--root", str(root), "run"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": str(SRC)})
    log = lambda: (root / "logs/queue.log").read_text() if (root / "logs/queue.log").exists() else ""      # noqa: E731
    until(lambda: any(x.startswith(MS[0] + " detect") for x in did(root)))
    (root / "PAUSE").write_text("a look")
    until(lambda: "paused" in log())
    n = len(did(root))
    time.sleep(0.8)
    assert len(did(root)) == n                                  # nothing goes on beside a pause
    (root / "PAUSE").unlink()
    assert p.wait(WAIT_S) == 0
    order = [x.split()[:2] for x in did(root)]
    assert order.index([MS[0], "detect"]) < order.index([MS[-1], "overlay"])      # the card began before the last bar was read
    assert "score bars beside" in log() and all((root / "staged/2026test" / m / "meta.json").exists() for m in MS)
    assert json.loads((root / "state.json").read_text())["open_bars"] is None


def test_ready_matches_go_to_the_card_before_more_score_bars():
    """fresh(): what already has its score bar and camera fit is detected before the queue reads the next bars."""
    q = SQ.Queue.__new__(SQ.Queue)
    done, seen = {"a": {"overlay", "calibration"}, "b": {"calibration"}, "c": {"calibration"}}, []
    q.cfg, q.ev, q.out = {**SQ.DEFAULTS, "bars_group": 1, "bars_beside": False, "env": {}}, {}, Path("/nowhere")
    q.matches, q.left_out, q.ok = lambda ev: list(done), lambda m: False, lambda m, *st: set(st) <= done[m]
    q.wait_clear = q.same_detector = lambda: None
    q.side_known = lambda ev, ms: None
    q.cpu_args, q.batch = lambda: [], lambda *a: list(a)
    q.step = lambda name, args, *a, **k: (seen.append(("bar", args[-1])), done[args[-1]].add("overlay"))
    q.gpu_batch = lambda name, ms, *a, **k: [(seen.append(("card", m)), done[m].add("detect")) for m in ms]
    real = Path.exists
    Path.exists = lambda self: str(self).startswith("/nowhere") or real(self)
    try:
        q.fresh({"event": "x"})
    finally:
        Path.exists = real
    assert seen == [("card", "a"), ("bar", "b"), ("card", "b"), ("bar", "c"), ("card", "c")]


def test_new_detection_ahead_and_one_detector_per_event(tmp_path):
    """Seeded without detections: a held entry is detected and gets its views ahead. A detector file that changes in the middle of an event
    pauses the queue; a full second run puts the first run's photo store aside."""
    root = setup(tmp_path, wait_poll_s=0.1, env={"FAKE_S": 0.3}, detect_group=1)
    c = json.loads((root / "queue.json").read_text())
    e = {**c["events"][0], "seed_until": "calibration"}
    unseen = tmp_path / "unseen"                                  # a held event whose fits nobody has looked at is not touched
    shutil.copytree(tmp_path / "seed" / MS[0], unseen / "2026new_qm1")
    (unseen / "2026new_qm1/calibration_batch.json").write_text(json.dumps({"needs_review": True}))
    c.update(events=[{**e, "matches": []}, {"event": "2026new", "matches": ["2026new_qm1"], "seed_from": str(unseen), "seed_until": "calibration", "ahead": True, "ahead_gb": 0}, {**e, "run": "2026test-v4", "ahead": True, "ahead_gb": 0}], hold={"after": "2026test", "hours": 100, "go": "GO"})
    (root / "queue.json").write_text(json.dumps(c))
    w, store = root / "data/work/models/robot_pose.pt", root / "data/work/library_match/2026test"
    w.parent.mkdir(parents=True)
    store.mkdir(parents=True)
    (store / "photo").write_text("old")
    w.write_text("four")
    p = start(root)
    until(lambda: any(" detect" in x for x in did(root)), WAIT_S)
    w.write_text("other")
    until(lambda: (root / "PAUSE").exists())
    assert "robot_pose.pt changed in the middle of 2026test-v4" in (root / "PAUSE").read_text()
    assert not store.exists() and list((root / "data/work/library_match_old").glob("2026test_*/photo"))
    time.sleep(0.5)
    n = len(did(root))
    assert n < 4
    w.write_text("four")
    (root / "PAUSE").unlink()
    until(lambda: (SQ.read_json(root / "state.json") or {}).get("ahead_done"), WAIT_S)
    assert sorted(x.split()[1] for x in did(root)) == ["detect"] * 4 + ["views"] * 4
    assert not (root / "data/out/2026new_qm1").exists()
    (root / "GO").write_text("")
    until(lambda: "2026test-v4" in ((SQ.read_json(root / "state.json") or {}).get("events_done") or {}), WAIT_S)
    (unseen / "2026new_qm1/calibration_batch.json").write_text("{}")
    assert p.wait(WAIT_S) == 0 and all((root / "staged/2026test-v4" / m / "meta.json").exists() for m in MS)
    assert sum(" detect" in x for x in did(root)) == 5


def test_cpu_half_is_not_starved_by_other_jobs(tmp_path):
    """A rival that takes the lock again the moment it is free: the CPU half gives way twice, then runs in the queue's own holds."""
    root, lock = setup(tmp_path, env={"FAKE_S": 0.1}), tmp_path / "gpu-lock"
    p, end = start(root), time.time() + 90
    try:
        while p.poll() is None and time.time() < end:
            t = tmp_path / "rival"
            t.mkdir()
            (t / "owner").write_text("rival 1")
            if SQ.rename_noreplace(t, lock):
                time.sleep(0.3)
                assert (lock / "owner").read_text() == "rival 1"
                shutil.rmtree(lock)
                time.sleep(0.12)                             # the queue looks every 0.05 s
            else:
                shutil.rmtree(t)
                time.sleep(0.01)
        assert p.poll() == 0
    finally:
        p.kill()
        shutil.rmtree(lock, ignore_errors=True)
    check_whole(root, tmp_path)
    st = json.loads((root / "state.json").read_text())
    assert len([y for y in st["yields"] if y["step"].startswith("final") and y["why"].startswith("GPU lock")]) == 2, st["yields"]
    assert SQ.Queue(root).crowded()


def test_hold_before_an_event(tmp_path):
    """Entries behind "after" wait for the go file or the hours; their alliance views may run meanwhile."""
    root = setup(tmp_path, wait_poll_s=0.1)
    c = json.loads((root / "queue.json").read_text())
    first, second = {**c["events"][0], "matches": MS[:2]}, {**c["events"][0], "run": "second", "matches": MS[2:], "ahead": True, "ahead_gb": 0}
    c.update(events=[first, second], hold={"after": "2026test", "hours": 100, "go": "GO"})
    (root / "queue.json").write_text(json.dumps(c))
    p = start(root)
    until(lambda: (SQ.read_json(root / "state.json") or {}).get("ahead_done"), WAIT_S)
    time.sleep(0.5)
    d = [x.split()[:2] for x in did(root)]
    assert [MS[2], "views"] in d and [MS[3], "views"] in d and [MS[2], "identify"] not in d
    assert "waits for the go-ahead" in json.loads((root / "state.json").read_text())["paused_why"]
    (root / "GO").write_text("")
    assert p.wait(WAIT_S) == 0 and (root / "staged/second" / MS[3] / "meta.json").exists()
    assert [x.split()[0] for x in did(root) if " views" in x] == MS                  # not done twice
    q = SQ.Queue(root)                                                             # the hours alone open it too
    (root / "GO").unlink()
    q.cfg["hold"]["hours"] = 0
    assert q.gate(q.cfg["events"][1]) is None
    q.cfg["hold"]["hours"] = 1
    assert "h more" in q.gate(q.cfg["events"][1]) and q.gate(q.cfg["events"][0]) is None


def test_event_waits_until_its_camera_fits_are_looked_at(tmp_path):
    root = setup(tmp_path)
    new = tmp_path / "new"
    for m in ("2026new_qm1", "2026new_qm2"):
        (new / m).mkdir(parents=True)
        for f in SQ.SEED_FILES:
            (new / m / f).write_text("{}")
        (new / m / "status.json").write_text(json.dumps({"stages": {s: {"status": "ok"} for s in SQ.SEED_STAGES[:3]}}))
        (new / m / "calibration_batch.json").write_text(json.dumps({"needs_review": True, "approved": m.endswith("1")}))
    c = json.loads((root / "queue.json").read_text())
    c["events"].insert(0, {"event": "2026new", "matches": ["2026new_qm1", "2026new_qm2"], "seed_from": str(new), "seed_until": "calibration"})
    (root / "queue.json").write_text(json.dumps(c))
    (root / "queue_page.json").write_text(json.dumps({"path": str(tmp_path / "QUEUE.md")}))
    p = start(root)
    log = root / "logs/queue.log"
    until(lambda: log.exists() and "waiting: camera fits to look at: 2026new 1" in log.read_text(), WAIT_S)   # the other event went first
    assert all((root / "staged/2026test" / m).exists() for m in MS) and not (root / "staged/2026new").exists()
    assert "| 0 of 2 | Waiting, cameras being set up |" in (tmp_path / "QUEUE.md").read_text()
    (new / "2026new_qm2/calibration_batch.json").write_text(json.dumps({"needs_review": False, "approved": True}))
    assert p.wait(WAIT_S) == 0 and (root / "staged/2026new/2026new_qm2/meta.json").exists()


def _houston(tmp_path, place=None, ms=("2026new_qm1", "2026new_qm2")):
    """An event on Houston's screen with camera fits and no detections."""
    from frc_vision_scout.layout import COMPOSITES

    new = tmp_path / "new"
    for m in ms:
        (new / m).mkdir(parents=True)
        for f in SQ.SEED_FILES:
            (new / m / f).write_text("{}")
        (new / m / "match.json").write_text(json.dumps({"id": m, "broadcast": {**COMPOSITES["cmp2026"].as_dict(), **({"side_place": place} if place else {})}}))
        (new / m / "status.json").write_text(json.dumps({"stages": {s: {"status": "ok"} for s in SQ.SEED_STAGES[:3]}}))
    return {"event": "2026new", "matches": list(ms), "seed_from": str(new), "seed_until": "calibration"}, new


PLACE = {"rows": [752, 1080], "centre": {"blue": 920, "red": 840}}


def test_an_event_waits_until_its_side_views_are_measured(tmp_path):
    root = setup(tmp_path)
    e, new = _houston(tmp_path)
    c = json.loads((root / "queue.json").read_text())
    c["events"].insert(0, e)
    (root / "queue.json").write_text(json.dumps(c))
    p, log = start(root), root / "logs/queue.log"
    until(lambda: log.exists() and "side views not measured" in log.read_text(), WAIT_S)              # the other event went first
    assert "): 2026new 2" in log.read_text() and not [x for x in did(root) if "2026new" in x] and not (root / "PAUSE").exists()
    assert all((root / "staged/2026test" / m).exists() for m in MS)
    p.terminate()
    p.wait(WAIT_S)
    c["events"][0]["side_place"] = PLACE                                                             # measured: written into every match before it is detected
    (root / "queue.json").write_text(json.dumps(c))
    assert start(root).wait(WAIT_S) == 0 and (root / "staged/2026new/2026new_qm2/meta.json").exists()
    for m in e["matches"]:
        assert json.loads((root / "data/out" / m / "match.json").read_text())["broadcast"]["side_place"] == PLACE
        assert "side_place" not in json.loads((new / m / "match.json").read_text())["broadcast"]      # the seed stays as it was


def test_which_matches_ask_for_their_side_views(tmp_path):
    root = setup(tmp_path)
    q = SQ.Queue(root)
    e, new = _houston(tmp_path)
    assert q.side_open(e) == e["matches"]
    assert not q.side_open({**e, "side_place": PLACE}) and not q.side_open({**e, "env": {"FRC_SIDE_VIEWS": "off"}})
    assert q.side_open({**e, "env": {"FRC_SIDE_VIEWS": "on"}}) == e["matches"]
    assert not q.side_open({**e, "seed_until": "detect"})                                            # a second pass over matches detected before
    assert not q.side_open({"event": "2026test", "matches": MS, "seed_from": str(tmp_path / "seed"), "seed_until": "calibration"})      # another screen
    j = json.loads((new / "2026new_qm1/match.json").read_text())
    (new / "2026new_qm1/match.json").write_text(json.dumps({**j, "broadcast": {**j["broadcast"], "side_place": PLACE}}))
    assert q.side_open(e) == ["2026new_qm2"]
    (new / "2026new_qm2/match.json").write_text(json.dumps({**j, "broadcast": {**j["broadcast"], "side_views": False}}))                # the views are switched off in the broadcast
    assert q.side_open(e) == []
    # recognised only when the queue looked at the video itself: nothing is detected, the queue pauses and says why
    late = {"event": "2026new", "matches": ["2026new_qm1"]}
    (q.out / "2026new_qm1").mkdir(parents=True)
    (q.out / "2026new_qm1/match.json").write_text(json.dumps(j))
    (q.out / "2026new_qm1/status.json").write_text(json.dumps({"stages": {}}))
    try:
        q.side_known(late, ["2026new_qm1"])
        raise AssertionError("detected with a row nobody measured")
    except SQ.Yield:
        assert "side views not measured" in (root / "PAUSE").read_text() and "2026new" in (root / "PAUSE").read_text()
    q.side_known({**late, "side_place": PLACE}, ["2026new_qm1"])
    assert json.loads((q.out / "2026new_qm1/match.json").read_text())["broadcast"]["side_place"] == PLACE
    (q.out / "2026new_qm1/match.json").write_text(json.dumps(j))
    (q.out / "2026new_qm1/status.json").write_text(json.dumps({"stages": {"detect": {"status": "ok"}}}))
    q.side_known(late, ["2026new_qm1"])                                                              # finished ones stay as they are
    assert json.loads((q.out / "2026new_qm1/match.json").read_text()) == j


def test_packs_are_copied_and_compared(tmp_path):
    if not sys.platform.startswith("linux"):                   # GNU tar's compare
        return
    to = tmp_path / "nas" / "packs"
    root = setup(tmp_path, pack=True, packs_to=str(to))
    c = json.loads((root / "queue.json").read_text())
    c["events"][0]["keep_folders"] = True
    (root / "queue.json").write_text(json.dumps(c))
    assert start(root).wait(WAIT_S) == 0
    assert (to / "2026test.tar.gz").read_bytes() == (root / "packs/2026test.tar.gz").read_bytes()
    assert [x.name for x in to.iterdir()] == ["2026test.tar.gz"] and (root / "data/out" / MS[0]).exists()
    s = json.loads((root / "state.json").read_text())             # one that is there already is never overwritten
    s["packs_sent"] = {}
    (root / "state.json").write_text(json.dumps(s))
    (to / "2026test.tar.gz").write_text("older")
    assert start(root).wait(WAIT_S) == 0 and (to / "2026test.tar.gz").read_text() == "older"
    assert "pack not copied" in (root / "logs/queue.log").read_text()


def test_progress_page_failure_does_not_stop_the_queue(tmp_path):
    root = setup(tmp_path)
    (root / "queue_page.json").write_text(json.dumps({"path": str(tmp_path / "gone" / "QUEUE.md")}))
    assert start(root).wait(WAIT_S) == 0
    check_whole(root, tmp_path)
    assert "progress page not written: copy failed" in (root / "logs/queue.log").read_text()
    t0 = time.time()                                              # a target that never answers
    os.mkfifo(tmp_path / ".hang.new")                              # the name it is copied to first
    assert SP.put(root / "QUEUE.md", str(tmp_path / "hang"), 0.5)
    assert time.time() - t0 < 3


def test_progress_page_says_when_the_queue_stopped(tmp_path):
    root = setup(tmp_path, env={"FAKE_FAIL": MS[1] + ":identify", "FAKE_ERR": "HIP error: secret detail"})
    (root / "queue_page.json").write_text(json.dumps({"path": str(tmp_path / "QUEUE.md")}))
    start(root).wait(WAIT_S)
    t = (tmp_path / "QUEUE.md").read_text()
    assert "graphics card problem" in t and "| Stopped |" in t and "secret" not in t


def test_gpu_error_halts(tmp_path):
    root = setup(tmp_path, env={"FAKE_FAIL": "2026test_qm1:identify", "FAKE_ERR": "RuntimeError: HIP error: x"})
    assert start(root).wait(WAIT_S) == 0
    n = len(did(root))
    assert (root / "HALTED").exists() and not (tmp_path / "gpu-lock").exists()
    assert start(root).wait(WAIT_S) == 0 and len(did(root)) == n
    assert SQ.Queue(root).status().startswith("HALTED")
    assert SQ.GPU_KERNEL_RE.search("amdgpu 0000:03:00.0: amdgpu: MES(0) failed to respond to msg=REMOVE_QUEUE")
    assert SQ.GPU_KERNEL_RE.search("amdgpu: ring gfx_0.0.0 timeout, signaled seq=1")
    assert not SQ.GPU_KERNEL_RE.search("amdgpu 0000:03:00.0: [drm] REG_WAIT taking a while")


def test_low_disk_and_missing_nas_pause(tmp_path):
    for i, kw in enumerate(({"min_free_gb": 1e9}, {"need_path": str(tmp_path / "gone")})):
        root = setup(tmp_path / str(i), **kw)
        p = start(root)
        until(lambda: "paused" in SQ.Queue(root).status())
        assert not did(root)
        p.send_signal(signal.SIGTERM)
        assert p.wait(40) == 0


def test_lock_owner(tmp_path):
    a, b = SQ.GpuLock(tmp_path / "L", tmp_path / "a"), SQ.GpuLock(tmp_path / "L", tmp_path / "ab")
    assert a.take() and not b.take()
    assert a.mine() and not b.mine() and b.foreign()
    assert not b.give() and a.owner()
    assert a.give() and a.owner() is None
    (tmp_path / "L").mkdir()                     # another job's lock before it wrote its name
    assert a.foreign() and not a.take() and not a.give() and (tmp_path / "L").exists()


def beside(tmp_path, one_camera=True, **kw):
    """Two events without detections, two matches a group, with the second process on."""
    root = setup(tmp_path, overlap=True, overlap_group=2, detect_group=2, beside=True, beside_group=2, **{"beside_start_mb": 0, "beside_min_mb": 0, **kw})
    q = json.loads((root / "queue.json").read_text())
    more, src = [m.replace("2026test", "2026next") for m in MS[:2]], tmp_path / "seed"
    for m in MS + more:
        if not (src / m).exists():
            shutil.copytree(src / m.replace("2026next", "2026test"), src / m)
        (src / m / "calibration_batch.json").write_text(json.dumps({"approved": True}))
        (src / m / "detections.csv").unlink(missing_ok=True)
    e = {"seed_from": str(src), "seed_until": "calibration", "one_camera": one_camera}
    q["events"] = [{"event": "2026test", "matches": MS, **e}, {"event": "2026next", "matches": more, **e}]
    (root / "queue.json").write_text(json.dumps(q))
    return root, more


def check_beside(root, tmp_path, more):
    check_whole(root, tmp_path)
    L = [x.rsplit(" ", 1)[0] for x in did(root)]
    for m in MS + more:
        assert L.count(f"{m} detect") == 1, "detected twice, or not at all"
    assert all((root / "staged/2026next" / m / "frames.json").exists() for m in more)
    return L, (root / "logs/queue.log").read_text()


def test_beside_the_next_group_is_detected_while_one_is_named(tmp_path):
    root, more = beside(tmp_path, env={"FAKE_S": 0.12})
    assert start(root).wait(WAIT_S) == 0
    L, log = check_beside(root, tmp_path, more)
    assert L.index(f"{MS[2]} detect") < L.index(f"{MS[1]} trim"), "the second group waited for the first"
    assert L.index(f"{more[0]} detect") < L.index(f"{MS[3]} trim"), "the next event waited for this one"
    assert "beside: 2 of 2 detected" in log


def test_beside_reads_the_next_group_when_nothing_is_left_to_detect(tmp_path):
    root, _ = beside(tmp_path, env={"FAKE_S": 0.15}, beside_read=2)
    q = json.loads((root / "queue.json").read_text())
    q["events"] = q["events"][:1]
    (root / "queue.json").write_text(json.dumps(q))
    assert start(root).wait(WAIT_S) == 0
    L, log = check_beside(root, tmp_path, [])
    assert L.index(f"{MS[2]} detect") < L.index(f"{MS[2]} identify") < L.index(f"{MS[1]} trim"), "the second group was not read beside the first"
    assert L.index(f"{MS[2]} identify") < L.index(f"{MS[2]} match") and len(L) == len(set(L)), "read before it was matched, and once"
    assert log.index("beside: detect") < log.index(f"beside: read {MS[2]}..2") and "STALE" not in " ".join(L)


def test_beside_detects_the_next_event_before_it_reads(tmp_path):
    root, more = beside(tmp_path, env={"FAKE_S": 0.15}, beside_read=1)
    assert start(root).wait(WAIT_S) == 0
    _, log = check_beside(root, tmp_path, more)
    assert "beside: read" not in log or log.index(f"beside: detect {more[0]}") < log.index("beside: read")


def test_beside_never_reads_ahead_where_alliance_views_need_the_tracker(tmp_path):
    root, more = beside(tmp_path, one_camera=False, env={"FAKE_S": 0.12}, beside_read=1)
    assert start(root).wait(WAIT_S) == 0
    _, log = check_beside(root, tmp_path, more)
    assert "beside: read" not in log


def test_beside_an_event_with_alliance_views_is_detected_whole_first(tmp_path):
    root, more = beside(tmp_path, one_camera=False, env={"FAKE_S": 0.12})
    assert start(root).wait(WAIT_S) == 0
    L, _ = check_beside(root, tmp_path, more)
    assert max(L.index(f"{m} detect") for m in MS) < min(L.index(f"{m} track_noreads") for m in MS)      # a match may need another's view fit
    assert L.index(f"{more[0]} detect") < L.index(f"{MS[3]} trim")


def test_beside_stops_first_when_memory_gets_short(tmp_path):
    root, more = beside(tmp_path, env={"FAKE_S": 0.12}, beside_min_mb=10 ** 15)
    assert start(root).wait(WAIT_S) == 0
    _, log = check_beside(root, tmp_path, more)
    assert "beside: stopped after" in log and "stopped to give way" not in log      # the names went on


def test_beside_is_not_stopped_by_a_busy_or_warm_processor(tmp_path, monkeypatch):
    root, _ = beside(tmp_path)
    q, ends = SQ.Queue(root), []
    q.two = {"p": types.SimpleNamespace(poll=lambda: None)}
    monkeypatch.setattr(q, "beside_end", lambda why, quick=False: ends.append(why))
    monkeypatch.setattr(SQ, "cpu_temp_c", lambda: 200.0)
    monkeypatch.setattr(SQ.os, "getloadavg", lambda: (500.0, 500.0, 500.0))
    monkeypatch.setattr(SQ, "card_temp_c", lambda: 60.0)
    q.beside_poll()
    assert not ends and q.strained()
    monkeypatch.setattr(SQ, "card_temp_c", lambda: 106.0)
    q.beside_poll()
    assert ends == ["the card at 106 C"]


def test_beside_starts_again_an_hour_after_four_stops(tmp_path, monkeypatch):
    root, _ = beside(tmp_path, beside_min_mb=1800)
    q, starts, t = SQ.Queue(root), [], [10 ** 9]
    q.two_on = True
    monkeypatch.setattr(SQ.time, "time", lambda: t[0])
    monkeypatch.setattr(SQ, "mem_available_gb", lambda: 1.0)
    monkeypatch.setattr(q, "beside_end", lambda why, quick=False: setattr(q, "two", None))
    monkeypatch.setattr(q, "beside_start", lambda: starts.append(t[0]))
    for _ in range(4):                       # stopped for memory every five minutes
        q.two = {"p": types.SimpleNamespace(poll=lambda: None)}
        q.beside_poll()
        t[0] += 300
    q.beside_poll()
    assert q.two is None and not starts and len(q.two_short) == 4
    t[0] = 10 ** 9 + 3599
    q.beside_poll()
    assert not starts
    t[0] += 1                                # the first stop is an hour old
    q.beside_poll()
    assert starts == [10 ** 9 + 3600] and len(q.two_short) == 3


@pytest.mark.parametrize("own", [{}, {"nice": 11, "beside_nice": 5}])
def test_the_priority_of_both_streams_is_a_setting(tmp_path, monkeypatch, own):
    root, more = beside(tmp_path, **own)
    q, ran = SQ.Queue(root), []

    class Ran(Exception):
        pass

    def popen(args, **kw):
        ran.append(args[:3])
        raise Ran

    monkeypatch.setattr(SQ.subprocess, "Popen", popen)
    monkeypatch.setattr(q, "beside_next", lambda: (q.cfg["events"][0], MS[:1], "detect"))
    monkeypatch.setattr(q, "same_detector", lambda: None)
    for f in (lambda: q.step("a step", ["true"], False, 10), q.beside_start):
        with pytest.raises(Ran):
            f()
    assert ran == [["nice", "-n", str(own.get("nice", 10))], ["nice", "-n", str(own.get("beside_nice", 12))]]


def test_beside_gives_way_with_everything_else(tmp_path):
    root, more = beside(tmp_path, env={"FAKE_S": 0.15})
    p = start(root)
    log = root / "logs/queue.log"
    until(lambda: log.exists() and "beside: detect" in log.read_text())
    (root / "PAUSE").write_text("test")
    time.sleep(0.5)
    n = len(did(root))
    time.sleep(0.6)
    assert len(did(root)) == n and "beside: stopped" in log.read_text()
    (root / "PAUSE").unlink()
    assert p.wait(WAIT_S) == 0
    check_beside(root, tmp_path, more)


def test_tune_changes_settings_between_groups(tmp_path):
    root = setup(tmp_path, overlap=True, overlap_group=2)
    (root / "tune.json").write_text(json.dumps({"workers": 3, "env": {"MARK": "x"}, "python": "/no/such"}))
    assert start(root).wait(WAIT_S) == 0
    assert json.loads((root / "staged/2026test" / MS[0] / "meta.json").read_text()) == [MS[0], "meta.json", "x"]
    assert "--workers 3" in (root / "logs/steps.log").read_text()


if __name__ == "__main__":
    import tempfile

    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(Path(tempfile.mkdtemp()))
            print(name, "passed", flush=True)
    print("ok")


def test_page_lists_single_videos():
    one = {"file": "2026onwel_sf13m1__replay", "id": "eEcLZMa3Khw", "name": "Niagara playoff 13, second video"}
    page = {"progress": False, "singles": {"folder": "Replays", "why": "Played again.", "files": [one]}}
    now = [{"key": "2026ncelo", "name": "Elon University", "matches": 73, "with_video": 73}]
    text, plain = (SP.render([], p, now, []) for p in (page, {"progress": False}))
    assert "- `2026onwel_sf13m1__replay` | Niagara playoff 13, second video | https://www.youtube.com/watch?v=eEcLZMa3Khw\n" in text and "folder named `Replays`" in text
    i = text.index("## Single videos to download")
    assert text[:i].splitlines()[4:] == plain[:plain.index("## Progress")].splitlines()[4:]      # the two lists another program reads stay as they are
    assert "Single videos" not in plain and SP.render([], {**page, "singles": {}}, now, []).count("Single videos") == 0
