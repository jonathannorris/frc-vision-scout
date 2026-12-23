"""add_lanes.py: lanes added to a machine at work start one by one as places get free, and only when their videos are there. The queue itself is a stand-in."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "experiments" / "vast_rematch" / "add_lanes.py"
STANDIN = r'''
import json, sys, time
from pathlib import Path
r = Path(sys.argv[sys.argv.index("--root") + 1]); n = r / "tries"; k = int(n.read_text()) + 1 if n.exists() else 1; n.write_text(str(k))
(r / "state.json").write_text(json.dumps({"stopped_why": "all events finished", "events_done": {}, "left_out": {}}))
(r / "began").write_text(str(time.time())); time.sleep(1.5); (r / "over").write_text(str(time.time()))
if r.name == "x2" and k == 1: sys.exit(3)
'''


def test_lanes_wait_for_a_place_and_their_videos(tmp_path):
    base, lanes = tmp_path / "base", tmp_path / "base" / "lanes"
    (base / "venv" / "bin").mkdir(parents=True)
    py = base / "venv" / "bin" / "python"
    py.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    py.chmod(0o755)
    pkg = tmp_path / "pkg" / "frc_vision_scout"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "season_queue.py").write_text(STANDIN)
    for name in ("old", "x1", "x2"):
        (lanes / name).mkdir(parents=True)
        (lanes / name / "queue.json").write_text(json.dumps({"env": {"PYTHONPATH": str(tmp_path / "pkg")}, "events": [{"event": "2026aaa", "matches": [f"2026aaa_{name}"]}]}))
    (lanes / "old" / "state.json").write_text("{}")                      # at work since before
    (base / "videos" / "2026aaa").mkdir(parents=True)
    (base / "videos" / "2026aaa" / "2026aaa_x2.mp4").write_text("")
    p = subprocess.Popen([sys.executable, str(SCRIPT), str(lanes), "x1", "x2", "--parallel", "2", "--first", "0"], env={**os.environ, "FVS_BASE": str(base)})
    time.sleep(3)
    assert (lanes / "x2" / "began").exists() and not (lanes / "x1" / "began").exists()      # x1's video is not there, x2 does not wait for it
    (base / "videos" / "2026aaa" / "2026aaa_x1.mp4").write_text("")
    assert p.wait(60) == 0
    t = lambda n, f: float((lanes / n / f).read_text())      # noqa: E731
    assert t("x1", "began") > t("x2", "over")                            # two places, one of them taken by the old lane
    assert (lanes / "x2" / "tries").read_text() == "2" and (lanes / "x1" / "tries").read_text() == "1"      # broke off once: again
    assert (lanes / "x1" / "ENDED").exists() and not (lanes / "old" / "ENDED").exists()
    assert "x2: broke off" in (lanes / "run.log").read_text()
