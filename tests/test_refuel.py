"""refuel.py: the fuel stage (and the counter) once more for finished matches. The stages themselves are replaced by a small stand-in."""
import json
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
import refuel as R  # noqa: E402

M = "2026onxyz_qm1"


def _export(folder: Path, front: str = "f", none: int = 5) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "meta.json").write_text(json.dumps({"fps": 30, "tables": {"alliance_fuel": [{"period": "total", "unattributed": none}]}}))
    (folder / "frames.json").write_text(json.dumps({"headings": {"robots": {"R1": {"sure": "a" + front}}}}))


@pytest.fixture
def root(tmp_path, monkeypatch):
    """a finished match; its stages: write view_launches.csv anew, export with known fronts only when the models are there"""
    for d in (f"data/out/{M}", f"data/work/{M}/shots", "data/work/models/headings"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "data/out" / M / "tracks.csv").write_text("t")
    (tmp_path / "data/out" / M / "view_launches.csv").write_text("old")
    (tmp_path / "data/work/models/headings/team_fronts.json").write_text("{}")
    _export(tmp_path / "staged/2026onxyz" / M)
    ran = []

    def run(cmd, env=None, cwd=None, **k):
        ran.append(cmd[6:])
        if "fuel" == cmd[-1] and "--from" in cmd:                    # the batch's fuel stage counts anew
            (cwd / "out" / M / "view_launches.csv").write_text("new")
        if "--from" in cmd:
            _export(cwd / "dash" / M, "f" if (cwd / "work/models/headings/team_fronts.json").exists() else "a", 2)
        (cwd / "out" / M / "status.json").write_text(json.dumps({"stages": {"fuel": {"status": "ok"}}}))
        return type("P", (), {"returncode": 0})

    monkeypatch.setattr(R.subprocess, "run", run)
    monkeypatch.setattr(R, "env_for", lambda *a: {"FRC_MATCHER_WHOLE_EVENT": "1"})
    return tmp_path, ran


def _again(root, count=False, models=True):
    return R.again(root, {"python": "py"}, {"event": "2026onxyz"}, M, count, R.models_of(root, root / "x/src", None) if models else None)


def test_the_known_fronts_stay(root):
    p, ran = root
    assert ": ok, fuel without a source 5 > 2" in _again(p)
    assert R.fronts(p / "staged/2026onxyz" / M) == 1 and R.fronts(p / "refuel/before/2026onxyz" / M) == 1
    assert not (p / "data/work" / M / "models").exists() and (p / "data/out" / M / "view_launches.csv").read_text() == "old"
    assert [c[0] for c in ran] == ["fuel", "run"]


def test_a_match_that_would_lose_its_fronts_is_kept(root):
    p, _ = root
    assert "KEPT AS IT WAS, the known fronts" in _again(p, models=False)
    assert R.fronts(p / "staged/2026onxyz" / M) == 1 and "5" in (p / "staged/2026onxyz" / M / "meta.json").read_text()


def test_counting_again_needs_the_kept_sightings(root):
    p, ran = root
    assert "no kept sightings" in _again(p, count=True) and not ran
    (p / "data/work" / M / "shots/view_ball_sightings.npz").write_text("x")
    assert ": ok" in _again(p, count=True) and (p / "data/out" / M / "view_launches.csv").read_text() == "new"
    assert ran[0][-2:] == ["--from", "fuel"] and (p / "data/out" / M / "tracks.csv").read_text() == "t"


def test_named_matches_only(root, monkeypatch, capsys):
    p, _ = root
    (p / "queue.json").write_text(json.dumps({"python": "py", "env": {}, "events": [{"event": "2026onxyz"}]}))
    _export(p / "staged/2026onxyz/2026onxyz_qm2")
    for m in (M, "2026onxyz_qm2"):
        (p / "data/out" / m).mkdir(parents=True, exist_ok=True)
        (p / "data/out" / m / "fuel_report.json").write_text(json.dumps({"kernel": {"fit": {"shape": 4.0, "scale_frames": 10.0}}}))
    src = str(Path(__file__).parents[1] / "src")
    monkeypatch.setattr(sys, "argv", ["refuel.py", str(p), "--code", src, "--matches", M, "--dry-run"])
    assert R.main() == 0
    said = capsys.readouterr().out
    assert M in said and "qm2" not in said and "1 matches to do" in said


def test_only_matches_whose_results_screen_adds_fuel(root, tmp_path):
    p, _ = root
    out, scr = p / "data/out" / M, p / "screens"
    scr.mkdir()
    (out / "fuel_report.json").write_text(json.dumps({"bar_vs_official": {"red": {"bar_total": 90}, "blue": {"bar_total": 40}, "note": ""}}))
    assert R.screen_adds(scr, M, out) is None
    side = lambda a, t: {"auto_fuel": a, "teleop_fuel": t}      # noqa: E731
    (scr / f"{M}.json").write_text(json.dumps({"red": side(20, 81), "blue": side(5, 35), "named": True}))
    assert R.screen_adds(scr, M, out) == 11
    assert ": ok" in R.again(p, {"python": "py"}, {"event": "2026onxyz"}, M, False, R.models_of(p, p / "x/src", None), scr)
    assert json.loads((out / "results_screen.json").read_text())["named"]
    (scr / f"{M}.json").write_text(json.dumps({"red": side(20, 81), "blue": side(5, 35), "named": False}))
    assert R.screen_adds(scr, M, out) is None


def test_a_game_ends_the_match_and_it_begins_anew_afterwards(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(R, "POLL_S", 0.05)
    game, began = [], tmp_path / "began"
    g = R.Guard(tmp_path, lambda: bool(game), lambda: 9.0)
    job = [sys.executable, "-c", f"import time; f = open({str(began)!r}, 'a'); f.write('x'); f.close(); time.sleep(30 if len(open({str(began)!r}).read()) < 2 else 0)"]
    got = []
    t = threading.Thread(target=lambda: got.append(R.giving_way(g, lambda run: run(job))))
    t.start()
    for _ in range(200):
        if began.exists():
            break
        time.sleep(0.05)
    game.append(1)
    for _ in range(200):
        if "waiting: a game" in capsys.readouterr().out:
            break
        time.sleep(0.05)
    assert began.read_text() == "x" and not got and g.busy == 0      # ended, and nothing starts while the game runs
    game.clear()
    t.join(20)
    assert got == [0] and began.read_text() == "xx" and g.busy == 0


def test_little_memory_holds_the_next_match_but_never_the_only_one(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "POLL_S", 0.02)
    g = R.Guard(tmp_path, lambda: False, lambda: 1.0)
    g.enter()
    t = threading.Thread(target=g.enter)
    t.start()
    time.sleep(0.2)
    assert t.is_alive() and g.busy == 1
    g.leave()
    t.join(5)
    assert not t.is_alive() and g.busy == 1


def test_videos_are_used_only_when_they_are_the_ones_the_match_was_made_from(root, tmp_path):
    p, ran = root
    v = tmp_path / "videos"
    v.mkdir()
    (v / f"{M}.mp4").write_bytes(b"12345")
    (p / "data/out" / M / "status.json").write_text(json.dumps({"info": {"video": {"bytes": 4}}}))
    go = lambda: R.again(p, {"python": "py"}, {"event": "2026onxyz"}, M, True, R.models_of(p, p / "x/src", None), None, v)      # noqa: E731
    assert "KEPT AS IT WAS, its video" in go() and not ran
    (p / "data/out" / M / "status.json").write_text(json.dumps({"info": {"video": {"bytes": 5}}}))
    assert ": ok" in go() and ran[0][-2:] == ["--from", "fuel"]      # no kept sightings needed


def test_a_finished_match_is_noted_at_once_and_skipped_the_next_time(root, monkeypatch, capsys):
    p, ran = root
    (p / "queue.json").write_text(json.dumps({"python": "py", "env": {}, "events": [{"event": "2026onxyz"}]}))
    (p / "data/out" / M / "fuel_report.json").write_text(json.dumps({"kernel": {"fit": {"shape": 4.0, "scale_frames": 10.0}}}))
    monkeypatch.setattr(R.Guard, "run", lambda self, cmd, **k: R.plain_run(cmd, **k))
    monkeypatch.setattr(R.Guard, "blocked", lambda self: None)
    monkeypatch.setattr(sys, "argv", ["refuel.py", str(p), "--code", str(Path(__file__).parents[1] / "src"), "--all"])
    assert R.main() == 0 and (p / "refuel/done.txt").read_text().split() == [M]
    n = len(ran)
    assert R.main() == 0 and len(ran) == n and "0 matches to do" in capsys.readouterr().out


def test_a_match_named_by_the_reader_alone_keeps_its_tracks(root):
    """2026cahal and 2026new: without this the batch wants the matcher's steps, and tracks the match again"""
    p, ran = root
    (p / "data/work" / M / "shots/view_ball_sightings.npz").write_text("x")
    for stages, mode in (({"track": {}, "identify": {}}, ["--identity-mode", "reader", "--from", "fuel"]), ({"track": {}, "match_decide": {}}, [M, "--from", "fuel"])):
        (p / "data/out" / M / "status.json").write_text(json.dumps({"stages": stages}))
        assert ": ok" in _again(p, count=True) and ran[-1][-len(mode):] == mode
