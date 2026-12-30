# The 3D match replay has moved

Since 29 December 2026 the replay has its own repository, with its history:
**[jonathannorris/frc-match-3d-replay](https://github.com/jonathannorris/frc-match-3d-replay)**.

- The website uses it as the git submodule `replay3d/` at the top of this project.
- Which robots are low enough for the trench is worked out here, over all matches: [`robot_sizes.py`](../../src/frc_vision_scout/robot_sizes.py).
- `build_data.py` in this folder only passes the old command on to it.
