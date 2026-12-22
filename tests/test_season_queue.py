"""Tests for the season queue (season_queue.py) with a stand-in for the pipeline: a script that writes status.json stage by
stage as the batch does, leaves half-written files when it is cut off, and logs every stage it finishes. Checked: a
whole event; pause file, foreign lock, a "game" and SIGKILL in mid-step, each without repeating a finished stage; the lock
is only ever removed by its owner; a failing match is left out; a GPU error halts the queue for good; low disk pauses.
Run: python tests/test_season_queue.py (prints ok) or with pytest."""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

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
        ["detect"] if until == "detect" else \
        ["match_decide", "track", "shots", "fuel", "figures", "export", "trim"]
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
            for f in ("meta.json", "frames.json"): (dash / m / f).write_text(json.dumps([m, f]))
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
    code = "import sys; from frc_vision_scout import season_queue as S; S.POLL_S = 0.05; sys.exit(S.main(sys.argv[1:]))"
    return subprocess.Popen([sys.executable, "-c", code, "--root", str(root), "run"], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": str(SRC)})


def did(root: Path) -> list[str]:
    p = root / "did.txt"
    return p.read_text().splitlines() if p.exists() else []


def until(fn, s=20.0):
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


def test_whole_event(tmp_path):
    root = setup(tmp_path, pack=True)
    assert start(root).wait(60) == 0
    check_whole(root, tmp_path)
    for x in did(root):                       # GPU steps see the GPU, CPU steps do not
        m, s, gpu = (x + " ").split(" ")[:3]
        assert (gpu == "gpu") == (s in ("views", "identify", "track_noreads", "match")), x
    order = [x.split()[0] for x in did(root) if " match_decide" in x]
    assert order == MS
    if sys.platform.startswith("linux"):      # needs GNU tar's compare; without it the folders just stay
        assert (root / "packs/2026test.tar.gz").exists() and not list((root / "data/out").glob("2026test_*"))
    n = len(did(root))
    assert start(root).wait(60) == 0 and len(did(root)) == n      # finished: nothing runs again


def interrupted(tmp_path, on, off, at=(3, 9, 20)):
    root = setup(tmp_path, env={"FAKE_S": 0.15})
    p = start(root)
    for k in at:
        until(lambda: len(did(root)) >= k)
        on(root)
        time.sleep(0.4)
        n = len(did(root))
        own = SQ.GpuLock(tmp_path / "gpu-lock", root.resolve()).mine()
        time.sleep(0.5)
        assert len(did(root)) == n and not own, "it kept working"
        assert "paused" in SQ.Queue(root).status()
        off(root)
    assert p.wait(60) == 0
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
    assert start(root).wait(60) == 0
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
    assert start(root).wait(60) == 0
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
    assert start(root).wait(60) == 0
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
    assert start(root).wait(60) == 0
    check_whole(root, tmp_path)


def test_stopping_daemon_and_child_together_is_no_failure(tmp_path):
    root = setup(tmp_path, env={"FAKE_S": 0.3})
    p = start(root)
    until(lambda: any(" identify " in x for x in did(root)))
    kids = subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()
    for k in kids:
        os.kill(int(k), signal.SIGTERM)
    p.send_signal(signal.SIGTERM)                     # as systemd does with KillMode=control-group
    assert kids and p.wait(10) == 0
    assert not json.loads((root / "state.json").read_text())["tries"]
    assert start(root).wait(60) == 0
    check_whole(root, tmp_path)


def test_event_with_fits_but_no_detections(tmp_path):
    root = setup(tmp_path, env={"FAKE_ROBOTS": MS[2]})
    c = json.loads((root / "queue.json").read_text())
    c["events"][0]["seed_until"] = "calibration"
    (root / "queue.json").write_text(json.dumps(c))
    for m in MS:
        (tmp_path / "seed" / m / "detections.csv").unlink()
    assert start(root).wait(60) == 0
    check_whole(root, tmp_path, [m for m in MS if m != MS[2]])
    assert [x.split()[0] for x in did(root) if " detect gpu" in x] == MS
    assert "robots check" in json.loads((root / "state.json").read_text())["left_out"][MS[2]]


def test_failed_match_left_out(tmp_path):
    root = setup(tmp_path, env={"FAKE_FAIL": "2026test_qm2:shots"})
    assert start(root).wait(60) == 0
    check_whole(root, tmp_path, [m for m in MS if m != "2026test_qm2"])
    assert not (root / "staged/2026test/2026test_qm2").exists()
    assert "3 done, 1 failed, 0 left" in SQ.Queue(root).status()


def test_a_slow_hold_goes_on_in_the_next_one(tmp_path):
    root = setup(tmp_path, env={"FAKE_S": 0.5}, hold_max_s=1.6, views_group=4)
    assert start(root).wait(90) == 0
    check_whole(root, tmp_path)
    assert "over its time limit" in (root / "logs/queue.log").read_text()


def test_a_hold_without_any_progress_halts(tmp_path):
    root = setup(tmp_path, env={"FAKE_S": 5}, hold_max_s=0.6)
    assert start(root).wait(60) == 0
    assert (root / "HALTED").exists() and not (tmp_path / "gpu-lock").exists() and not did(root)


def test_gpu_error_halts(tmp_path):
    root = setup(tmp_path, env={"FAKE_FAIL": "2026test_qm1:identify", "FAKE_ERR": "RuntimeError: HIP error: x"})
    assert start(root).wait(60) == 0
    n = len(did(root))
    assert (root / "HALTED").exists() and not (tmp_path / "gpu-lock").exists()
    assert start(root).wait(60) == 0 and len(did(root)) == n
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


if __name__ == "__main__":
    import tempfile

    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(Path(tempfile.mkdtemp()))
            print(name, "passed", flush=True)
    print("ok")
