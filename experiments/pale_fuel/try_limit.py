"""PYTHONPATH=src python experiments/pale_fuel/try_limit.py MATCH_ID [MATCH_ID ...]"""
import json
import sys
from contextlib import redirect_stdout

from frc_vision_scout.seasons.y2026.shots_detect import s_min_info


if __name__ == "__main__":
    for match_id in sys.argv[1:]:
        with redirect_stdout(None):  # frame readers can announce corrections to the broadcast
            info = s_min_info(match_id)
        print(json.dumps({"match_id": match_id, **info}), flush=True)
