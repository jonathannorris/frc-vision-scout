"""The scripts of experiments/ that remove or replace matches' folders: a wrong argument, a half finished run or a missing check must not cost data. Whole scripts are run in a
home folder of their own; nothing of the pipeline is started."""
import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

EXP = Path(__file__).resolve().parents[1] / "experiments"
sys.path.insert(0, str(EXP / "vast_rematch"))
import bring_events as B  # noqa: E402
import first_matches as FM  # noqa: E402

M = "2026demo_qm1"


def run(home: Path, script: str, *args, opt=(), **env):
    return subprocess.run([sys.executable, *opt, str(EXP / script), *args], env={**os.environ, "HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1", **env}, capture_output=True, text=True)


@pytest.fixture
def pc(tmp_path):
    R = tmp_path / "frc-rematch"
    (R / "code_first/experiments").mkdir(parents=True)
    (R / "code_first/experiments/vast_rematch").symlink_to(EXP / "vast_rematch")
    (R / "queue.json").write_text(json.dumps({"events": [{"event": "2026demo"}], "env": {}, "python": "false"}))
    (R / "state.json").write_text(json.dumps({"events_done": {"2026demo": {}}}))
    for d in ("data/out", "data/work", "staged/2026demo"):
        (R / d / M).mkdir(parents=True)
        (R / d / M / "keep").write_text(d)
    return R


@pytest.mark.parametrize("script", ["pc_rematch/complete.py", "pc_rematch/undo_second.py"])
def test_a_path_in_place_of_a_match_removes_nothing(pc, tmp_path, script):
    other = tmp_path / "2026demo_results"
    other.mkdir()
    (other / "precious").write_text("x")
    for arg in (str(other), "../../2026demo_results"):
        r = run(tmp_path, script, "2026demo", arg)
        assert r.returncode and "not a match" in r.stderr and (other / "precious").exists()


def test_put_without_a_whole_export_changes_nothing(pc, tmp_path):
    for d in ("out", "work", "dash"):
        (pc / "complete" / M / d / M).mkdir(parents=True)
    (pc / "complete" / M / "dash" / M / "meta.json").write_text("{}")
    r = run(tmp_path, "pc_rematch/complete.py", "2026demo", M, "--put")
    assert r.returncode and "no whole export" in r.stderr and (pc / "data/out" / M / "keep").exists() and (pc / "data/work" / M / "keep").exists()
    (pc / "complete" / M / "dash" / M / "frames.json").write_text("{}")
    assert run(tmp_path, "pc_rematch/complete.py", "2026demo", M, "--put").returncode == 0
    assert (pc / "staged/2026demo" / M / "frames.json").exists() and not (pc / "data/out" / M / "keep").exists()


def test_all_new_folders_are_there_before_the_first_is_replaced(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a / "new", a / "old", b / "old"):
        d.mkdir(parents=True)
        (d / "f").write_text(d.name)
    with pytest.raises(RuntimeError):
        FM.replace_folders([(a / "new", a / "old"), (b / "new", b / "old")])
    assert (a / "old/f").read_text() == (b / "old/f").read_text() == "old"
    os.replace(b / "old", b / ".old.old")                       # cut off between the two renames: the old one goes back before anything else
    with pytest.raises(OSError):
        (b / "file").write_text("")
        FM.replace_folders([(a / "new", b / "old"), (a / "new", b / "file" / "x")])
    assert (b / "old/f").read_text() == "old"


def test_the_checks_before_removing_do_not_depend_on_assert(pc, tmp_path):
    N = tmp_path / "nas/Backup/FRC Match Tracker Data/exp91_season_queue_20261221/pc_work_20261224"
    N.mkdir(parents=True)
    (N / "2026demo_work.tar").write_text("the whole one")
    r = run(tmp_path, "pc_rematch/pack_work.py", "2026demo", opt=("-O",))
    assert r.returncode and "is there already" in r.stderr
    assert (N / "2026demo_work.tar").read_text() == "the whole one" and (pc / "data/work" / M / "keep").exists()


def test_a_take_that_was_cut_off_goes_on(pc, tmp_path):
    B2 = tmp_path / "frc-rematch2/data/out" / M
    B2.mkdir(parents=True)                                       # work/ was handed over, out/ was not
    (B2 / "status.json").write_text(json.dumps({"stages": {"overlay": {"status": "ok"}, "calibration": {"status": "ok"}}}))
    (B2 / "overlay.csv").write_text("")
    r = run(tmp_path, "pc_rematch/lane2.py", "take", "2026demo")
    assert r.returncode == 0, r.stderr
    assert (pc / "data/work" / M / "keep").exists() and (pc / "data/out" / M / "overlay.csv").exists()


class Shell:
    """A rented machine that is this one: its commands are really run, with stand-ins for the two Linux tools macOS lacks."""

    def __init__(self, tmp_path):
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        (self.bin / "xargs").write_text(f"#!{sys.executable}\nimport hashlib, sys\nfor f in sys.stdin.read().splitlines(): print(hashlib.sha256(open(f, 'rb').read()).hexdigest() + '  ' + f)\n")
        (self.bin / "xargs").chmod(0o755)
        self.packed = 0

    def ssh(self):
        self.packed += 1
        return ["bash", "-c"]

    def run(self, cmd):
        return subprocess.run(["bash", "-c", f"export PATH={shlex.quote(str(self.bin))}:$PATH; {cmd}"], capture_output=True, text=True)


def lane(tmp_path, ms):
    L = tmp_path / "lanes/L"
    for m in ms:
        for f in (f"staged/2026demo/{m}/meta.json", f"staged/2026demo/{m}/frames.json", f"data/out/{m}/status.json", *(f"data/work/{m}/{i}" for i in range(6))):
            (L / f).parent.mkdir(parents=True, exist_ok=True)
            (L / f).write_text(m + f)
    for f in ("queue.json", "state.json", "daemon.out"):
        (L / f).write_text("{}")
    return L


def test_an_event_that_is_not_whole_does_not_come_home(tmp_path):
    ms, home = [M, "2026demo_qm2"], tmp_path / "home"
    L, box, bring = lane(tmp_path, ms), Shell(tmp_path), lambda **k: B.bring(box, str(tmp_path / "lanes"), "L", "2026demo", "2026demo", home, matches=ms, **k)
    (L / "staged/2026demo/2026demo_qm2/frames.json").rename(tmp_path / "f")
    with pytest.raises(RuntimeError, match="1 of 2 matches without"):
        bring()
    (L / "staged").rename(tmp_path / "staged")                    # the list alone says so: a folder it cannot read
    with pytest.raises(RuntimeError, match="no list of files"):
        B.bring(box, str(tmp_path / "lanes"), "L", "2026demo", "2026demo", home)
    assert not (home / "2026demo").exists()
    (tmp_path / "staged").rename(L / "staged")
    (tmp_path / "f").rename(L / "staged/2026demo/2026demo_qm2/frames.json")
    box.packed = 0
    assert bring(copy=L) == len(list(L.rglob("*.json"))) - 1 + 12 and box.packed == 0      # the safety copy has everything: nothing to pack
    got = (home / "2026demo/staged/2026demo/2026demo_qm2/frames.json").read_bytes()
    assert hashlib.sha256(got).hexdigest() in (home / "2026demo/SHA256").read_text()


def test_a_second_controller_touches_no_lane(tmp_path, monkeypatch):
    import run_lanes as RL

    r = tmp_path / "lanes/L"
    (r / "gpu-lock").mkdir(parents=True)
    (r / "queue.json").write_text(json.dumps({"events": [], "env": {}}))
    (tmp_path / "lanes/DONE").write_text("")
    monkeypatch.setattr(RL, "alone", lambda: None)
    monkeypatch.setattr(sys, "argv", ["run_lanes.py", str(tmp_path / "lanes")])
    with pytest.raises(SystemExit, match="another"):
        RL.main()
    assert (r / "gpu-lock").exists() and (tmp_path / "lanes/DONE").exists()


def test_a_match_is_prepared_with_the_settings_of_its_own_event(tmp_path, monkeypatch):
    import prep

    from frc_vision_scout import season_queue as SQ

    ev = [{"event": e, "matches": [f"{e}_qm1", f"{e}_qm2"], "env": x} for e, x in (("2026aaa", {}), ("2026bbb", {"FRC_SIDE_VIEWS": "off"}))]
    (tmp_path / "queue.json").write_text(json.dumps({"events": ev, "python": "py"}))
    for e in ev:
        (tmp_path / "videos" / e["event"]).mkdir(parents=True)
        for m in e["matches"]:
            (tmp_path / "videos" / e["event"] / f"{m}.mp4").write_text("")
    ran = {}

    def fake(args, env, **k):
        for m in args[args.index("--matches") + 1:]:
            ran[m] = env.get("FRC_SIDE_VIEWS")
            (tmp_path / "data/out" / m).mkdir(parents=True, exist_ok=True)
            (tmp_path / "data/out" / m / "status.json").write_text(json.dumps({"stages": {s: {"status": "ok"} for s in ("overlay", "calibration", "detect")}}))
    monkeypatch.setattr(prep.subprocess, "run", fake)
    monkeypatch.setattr(SQ.Queue, "fits_open", lambda self, ev: [])
    monkeypatch.setattr(sys, "argv", ["prep.py", str(tmp_path), "--procs", "1", "--videos", str(tmp_path / "videos")])
    assert prep.main() == 0
    assert ran == {"2026aaa_qm1": None, "2026aaa_qm2": None, "2026bbb_qm1": "off", "2026bbb_qm2": "off"}


def test_the_pieces_of_a_part_stay_until_all_have_arrived(tmp_path):
    S, u = tmp_path / "set2", "2026demo_qm1-0"
    crops = S / "work_3" / u / "crops"
    crops.mkdir(parents=True)
    (S / "vast_plan.json").write_text(json.dumps([[u]]))
    (crops / "sheet.jpg").write_text("")
    for i in range(3):
        (crops / f"{i}.png").write_text("x")
    (crops / "labels.jsonl").write_text("{}\n" * 4)              # one picture is missing
    feed = lambda: subprocess.run(["bash", str(EXP / "synthetic/vast/bumper_feed.sh"), "0"], env={**os.environ, "BUMPERS": str(tmp_path), "HOST": "nowhere.invalid"}, capture_output=True, text=True)      # noqa: E731
    r = feed()
    assert r.returncode == 1 and "NOT WHOLE" in r.stdout and (crops / "0.png").exists() and not (S / "part03").exists()
    (crops / "3.png").write_text("x")
    r = feed()
    assert r.returncode == 0 and not (S / "work_3").exists() and len(list((S / "part03").glob("*.png"))) == 4, r.stdout + r.stderr
