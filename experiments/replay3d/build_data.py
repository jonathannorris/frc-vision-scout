"""The old command for the robot sizes (python3 experiments/replay3d/build_data.py --team-types [--out DIR]), passed on
to src/frc_vision_scout/robot_sizes.py. Everything else moved to github.com/jonathannorris/frc-match-3d-replay."""
import runpy
import sys
from pathlib import Path

if "--team-types" not in sys.argv:
    sys.exit("the 3D replay moved to its own repository: github.com/jonathannorris/frc-match-3d-replay")
sys.argv.remove("--team-types")
runpy.run_path(str(Path(__file__).resolve().parents[2] / "src" / "frc_vision_scout" / "robot_sizes.py"), run_name="__main__")
