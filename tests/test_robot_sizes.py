"""Robot sizes: which teams drove under the trench (robot_sizes.py), and the old command that release scripts still call."""
import json
import subprocess
import sys
from pathlib import Path

from frc_vision_scout import robot_sizes as S

TRENCH = {"kind": "trench", "poly": [[4, 0], [5, 0], [5, 1.3], [4, 1.3]]}


def export(folder, team, passes, matches):
    """`matches` matches of one team that drives from x 2 to x 7, under the arm in the first `passes` of them, else past it"""
    (folder / "field.json").write_text(json.dumps({"width": 8.07, "elements": [TRENCH]}))
    for k in range(matches):
        d = folder / f"2026test_qm{team}{k}"
        d.mkdir()
        x = [2 + i * 0.05 for i in range(101)]
        track = {"x": x, "y": [0.7 if k < passes else 3.0] * len(x), "status": "d" * len(x)}
        (d / "frames.json").write_text(json.dumps({"tracks_f0": 0, "tracks": {"R1": track}}))
        (d / "meta.json").write_text(json.dumps({"events": {}, "robots": {"R1": {"team": team}}}))


def test_low_needs_two_matches_and_a_tenth(tmp_path):
    export(tmp_path, "10", 2, 5)
    export(tmp_path, "11", 1, 5)
    export(tmp_path, "12", 0, 5)
    export(tmp_path, "13", 2, 21)
    got = S.team_types(tmp_path)["teams"]
    assert {t: v["type"] for t, v in got.items()} == {"10": "low", "11": "tall", "12": "tall", "13": "tall"}
    assert (got["10"]["matches_with_pass"], got["10"]["matches"]) == (2, 5)


def test_a_coasted_track_is_no_pass():
    x = [2 + i * 0.05 for i in range(101)]
    field = {"width": 8.07, "elements": [TRENCH]}
    assert len(S.trench_passes(field, x, [0.7] * 101, "d" * 101, 0, 101)) == 1
    assert S.trench_passes(field, x, [0.7] * 101, "c" * 101, 0, 101) == []


def test_the_old_command_still_works(tmp_path):
    (tmp_path / "in").mkdir()
    export(tmp_path / "in", "10", 2, 3)
    old = Path(__file__).resolve().parents[1] / "experiments" / "replay3d" / "build_data.py"
    subprocess.run([sys.executable, str(old), "--team-types", "--out", str(tmp_path / "out")], check=True, env={"FRC_DASH_DIR": str(tmp_path / "in")})
    assert json.loads((tmp_path / "out" / "team_types.json").read_text())["low"] == 1
