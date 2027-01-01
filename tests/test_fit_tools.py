"""experiments/pc_rematch: points read by hand, and the test with tags left out of a fit."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).parents[1] / "experiments/pc_rematch"


def load(name):
    mod = importlib.util.module_from_spec(s := importlib.util.spec_from_file_location("ft_" + name, HERE / f"{name}.py"))
    s.loader.exec_module(mod)
    return mod


picks, tags = load("make_picks"), load("left_out_tags")


def test_points_by_hand(tmp_path):
    f = tmp_path / "landmark_picks.json"
    f.write_text(json.dumps({"points": [], "wall_tags_elsewhere": {"event": "2026xx"}}))
    picks.main([str(tmp_path), "--by", "a Claude agent", "tag27_c,800.5,300,1,d", "blue_upright_far_bottom,203,390,1.5"])
    d = json.loads(f.read_text())
    assert d["points"] == [["tag27_c", 800.5, 300.0, 1.0, "tag decoded, middle"], ["blue_upright_far_bottom", 203.0, 390.0, 1.5, "read off an enlarged picture"]]
    assert "Not confirmed by a person" in d["_doc"] and d["wall_tags_elsewhere"] == {"event": "2026xx"} and (tmp_path / "landmark_picks_before1.json").exists()


def test_bad_points_stop():
    with pytest.raises(SystemExit):
        picks.points(["tag27_c,1,2", "tag27_c,3,4"])
    with pytest.raises(Exception):
        picks.points(["tag99_c,1,2"])


class Flat:
    """A camera that looks straight down, a pixel an inch, and is `off` inches beside the truth."""
    def __init__(self, off):
        self.off = off

    def to_plane_z(self, uv, z):
        return uv * .0254 + np.array([[self.off * .0254, 0]])


def test_tags_are_judged_while_they_are_left_out():
    points = [dict(key=f"tag{t}_{c}", uv=[t, 0], xyz=[t * .0254, 0, 1.0], check_only=t == 30) for t in (13, 14, 17, 30) for c in ("c", "tl")]
    given = []

    def solve(p, lines):
        given.append({tags.number(q["key"]) for q in p})
        return Flat(len(lines))

    assert tags.left_out(points, ["a", "b"], solve) == pytest.approx({13: 2, 14: 2, 17: 2})      # 30 is only compared: not in the fit, not in the test
    assert given == [{17}, {13, 14}]                                                            # the pair of an outpost together
