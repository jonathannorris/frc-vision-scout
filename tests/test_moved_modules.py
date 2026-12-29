"""The scoring modules live in seasons/y2026; their old names go on working (frc_vision_scout.moved)."""
import importlib
import subprocess
import sys

import frc_vision_scout
from frc_vision_scout.moved import MOVED, check


def test_an_old_name_is_the_same_module():
    for old, new in MOVED.items():
        a, b = importlib.import_module(f"frc_vision_scout.{old}"), importlib.import_module(new)
        assert a is b and a.__name__ == new and a.__spec__.name == new and getattr(frc_vision_scout, old) is b


def test_the_usual_ways_to_write_it():
    code = """
import frc_vision_scout.shots_fit as A
from frc_vision_scout import shots_fit as B, right_play
from frc_vision_scout.shots_fit import BALL_R
from frc_vision_scout.seasons.y2026 import shots_fit as C
assert A is B is C and BALL_R == C.BALL_R and right_play.TABLE.exists()
"""
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


def test_an_unknown_name_is_still_an_error():
    try:
        importlib.import_module("frc_vision_scout.no_such_module")
    except ModuleNotFoundError as e:
        assert "no_such_module" in str(e)
    else:
        raise AssertionError("imported something")


def test_python_m_with_the_old_name():
    out = subprocess.run([sys.executable, "-m", "frc_vision_scout.fuel", "--help"], capture_output=True, text=True)
    assert out.returncode == 0 and "usage" in out.stdout.lower(), out.stderr[-500:]


def test_a_file_left_in_the_old_place_stops_the_import(tmp_path):
    (tmp_path / "track.py").touch()
    (tmp_path / "shots.pyc").touch()
    check(str(tmp_path))
    for f in ("shots.py", "fuel.py"):
        (tmp_path / f).touch()
    try:
        check(str(tmp_path))
    except ImportError as e:
        assert "fuel.py, shots.py: delete them, they live in seasons/y2026 now" in str(e) and "track.py" not in str(e)
    else:
        raise AssertionError("not noticed")
