"""check_event.periods: the balls' bookkeeping of a re-matched match, period by period."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
import check_event as C  # noqa: E402


def _meta(fuel=30, shots=40, low=False, robots=30, unattributed=5, bar=40, source="alliance_view"):
    al = [{"alliance": a, "period": "total", "counter_balls": bar, "robots_est": robots, "human_player": 5, "unattributed": unattributed} for a in ("red", "blue")]
    rl = [{"slot": s, "alliance": a, "period": "total", "source": source, "shots": None if source == "none" else shots, "attempts_low": low} for s, a in (("R1", "red"), ("B1", "blue"))]
    return {"tables": {"alliance_fuel": al, "robot_launches": rl, "robot_fuel": [{"slot": "R1", "team": 610, "period": "total", "fuel_est": fuel}]}}


def test_good_match():
    bad, look = C.periods(_meta(unattributed=4, robots=31))
    assert not bad and not look


def test_balls_that_do_not_add_up():
    assert "36 balls given out, the bar has 40" in C.periods(_meta(robots=26))[0][0]


def test_more_fuel_than_attempts():
    assert C.periods(_meta(shots=20))[0] == ["610 total: 30 fuel from 20 attempts"]
    assert not C.periods(_meta(shots=20, low=True))[0]      # too few counted: split the old way, and marked


def test_what_only_needs_a_look():
    bad, look = C.periods(_meta(source="none"))
    assert not bad and len([x for x in look if "source none" in x]) == 2 and any("without a source" in x for x in look)
