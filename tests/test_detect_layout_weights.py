"""Detector weights per broadcast layout (experiment 49): a 2026 Championship ("cmp2026") match uses
robot_pose_cmp2026.pt, and stops when that file is missing; every other match (standard layout, the Ontario full-frame and large-bar
variants) keeps robot_pose.pt. No model is loaded and no video is read.
Run: python -m pytest tests (or the repository's no-pytest runner)."""
from pathlib import Path

import pytest

from frc_vision_scout import config, detect, layout as L

CMP = L.COMPOSITES["cmp2026"].as_dict()
ONT_FULL = {"field_y0": 250, "bar": "small", "bar_swap": False, "end_views": False}
ONT_TOP = {"field_y0": 250, "bar": "large_top", "bar_swap": True, "end_views": False}


def _setup(monkeypatch, tmp_path, broadcast_by_match, files=("robot_pose.pt", "robot_pose_cmp2026.pt")):
    models = Path(tmp_path) / "models"
    models.mkdir()
    for f in files:
        (models / f).write_bytes(b"x")
    monkeypatch.setattr(detect, "DEFAULT_WEIGHTS", models / "robot_pose.pt")
    info = {m: ({"broadcast": b} if b is not None else {}) for m, b in broadcast_by_match.items()}
    monkeypatch.setattr(config, "load_match_info", lambda m: info.get(m, {}))
    monkeypatch.delenv(detect.LAYOUT_WEIGHTS_ENV, raising=False)
    return models


def test_layout_name():
    import frc_vision_scout.config as C

    old = C.load_match_info
    try:
        C.load_match_info = lambda m: {"broadcast": CMP} if m == "c" else {"broadcast": ONT_FULL} if m == "o" else {}
        assert detect.layout_name("c") == "cmp2026"
        assert detect.layout_name("o") is None
        assert detect.layout_name("s") is None
    finally:
        C.load_match_info = old


def test_championship_match_gets_its_own_weights(monkeypatch, tmp_path):
    models = _setup(monkeypatch, tmp_path, {"2026hop_qm5": CMP})
    assert detect.weights_for("2026hop_qm5") == models / "robot_pose_cmp2026.pt"


def test_other_layouts_keep_robot_pose(monkeypatch, tmp_path):
    models = _setup(monkeypatch, tmp_path, {"2026onham_qm1": None, "2026onosh_qm17": ONT_FULL,
                                            "2026onosh_f1m2": ONT_TOP})
    for m in ("2026onham_qm1", "2026onosh_qm17", "2026onosh_f1m2", "qm31"):
        assert detect.weights_for(m) == models / "robot_pose.pt", m


@pytest.mark.parametrize("value", [None, "", "on", "require"])
def test_missing_layout_weights_are_an_error(monkeypatch, tmp_path, value):
    models = _setup(monkeypatch, tmp_path, {"2026hop_qm5": CMP, "2026onham_qm1": None}, files=("robot_pose.pt",))
    if value is not None:
        monkeypatch.setenv(detect.LAYOUT_WEIGHTS_ENV, value)
    with pytest.raises(FileNotFoundError, match="missing: .*robot_pose_cmp2026.pt .2026hop_qm5: the screen cmp2026 has") as e:
        detect.weights_for("2026hop_qm5")
    from frc_vision_scout import season_queue

    assert season_queue.NO_WEIGHTS_RE.search(f"FileNotFoundError: {e.value}")       # the queue stops the event on it
    assert detect.weights_for("2026onham_qm1") == models / "robot_pose.pt"
    (models / "robot_pose_cmp2026.pt").write_bytes(b"x")
    assert detect.weights_for("2026hop_qm5") == models / "robot_pose_cmp2026.pt"


def test_the_layout_without_side_views_uses_the_same_weights(monkeypatch, tmp_path):
    models = _setup(monkeypatch, tmp_path, {"2026cahal_qm40": L.COMPOSITES["cmp2026_full"].as_dict()})
    assert detect.weights_for("2026cahal_qm40") == models / "robot_pose_cmp2026.pt"


def test_switched_off_a_missing_file_does_not_matter(monkeypatch, tmp_path):
    models = _setup(monkeypatch, tmp_path, {"2026hop_qm5": CMP}, files=("robot_pose.pt",))
    monkeypatch.setenv(detect.LAYOUT_WEIGHTS_ENV, "off")
    assert detect.weights_for("2026hop_qm5") == models / "robot_pose.pt"


def test_switch_off_and_explicit_default(monkeypatch, tmp_path):
    models = _setup(monkeypatch, tmp_path, {"2026hop_qm5": CMP})
    monkeypatch.setenv(detect.LAYOUT_WEIGHTS_ENV, "off")
    assert detect.weights_for("2026hop_qm5") == models / "robot_pose.pt"
    other = models / "robot_pose_v2.pt"
    assert detect.weights_for("2026hop_qm5", default=other) == other
    monkeypatch.setenv(detect.LAYOUT_WEIGHTS_ENV, "on")
    assert detect.weights_for("2026hop_qm5") == models / "robot_pose_cmp2026.pt"
    assert detect.weights_for("2026onham_qm1", default=other) == other


def test_batch_keeps_one_detector_per_weights_file():
    from frc_vision_scout import batch

    assert isinstance(batch._DET, dict)


def test_a_change_later_in_the_match_keeps_the_layouts_weights(monkeypatch, tmp_path):
    full = {**L.COMPOSITES["cmp2026_full"].as_dict(), "later": {"from_frame": 3000}}
    models = _setup(monkeypatch, tmp_path, {"m": full, "n": {**CMP, "later": {"from_frame": 3000}}})
    assert detect.layout_name("m") == "cmp2026_full" and detect.layout_name("n") == "cmp2026"
    monkeypatch.setenv(detect.LAYOUT_WEIGHTS_ENV, "require")
    assert detect.weights_for("m") == models / "robot_pose_cmp2026.pt"
