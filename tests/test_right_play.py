"""The video shows the play the official result is of (right_play.py), and the known ones that do not."""
import json
import sys
from pathlib import Path

from frc_vision_scout import right_play as RP

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
import check_event as CE  # noqa: E402


def test_the_rule():
    off = {"red": (79, 197), "blue": (109, 401)}
    assert RP.off({"red": (82, 190), "blue": (104, 380)}, off) == []
    assert RP.off({"red": (82, 300), "blue": (52, 333)}, off) == ["red", "blue"]
    assert RP.off({"red": (None, 197), "blue": (109, 401)}, off) == ["red"] and RP.off({}, {"red": (None, None)}) == []


def test_known_only_with_the_same_video():
    m, x = next(iter(json.loads(RP.TABLE.read_text())["matches"].items()))
    assert RP.known(m, x["video"]) and not RP.known(m, "another") and not RP.known(m, None) and not RP.known("2026onxyz_qm1", x["video"])


def _meta(auto, total, **more):
    return dict(fps=30, events={"teleop_start": 700}, tba={"red": {"hub": {"autoCount": 50, "totalCount": 200}}},
                tables={"alliance_fuel": [dict(alliance="red", period="total", counter_balls=total)]}, **more), {"overlay": {"red_fuel": [[0, 0], [600, auto], [900, total]]}}


def test_check_event_says_so():
    assert CE.other_play(*_meta(50, 190)) == []
    assert "auto 80, official 50" in CE.other_play(*_meta(80, 190))[0]
    assert "known" in CE.other_play(*_meta(50, 190, video_of_replayed_play=True))[0]
    m, f = _meta(80, 190)
    assert CE.other_play({**m, "tba": None}, f) == []
