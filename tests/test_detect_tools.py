"""The detector's evaluation and training tools (detect_eval.py, detect_train.py): no model, no video."""
import pandas as pd
import pytest

from frc_vision_scout import detect_eval as DE
from frc_vision_scout import detect_train as DT


def robot(bx, flag="", alliance="red"):
    return dict(x0=bx - 50, x1=bx + 50, y0=60, y1=120, bx=bx, by=100, alliance=alliance, flag=flag)


def found(*bx):
    return pd.DataFrame([dict(frame=1, bx=x, by=100, alliance="red", conf=0.9) for x in bx])


def test_a_hidden_robot_takes_no_detection_from_a_visible_one():
    """The one detection lies between them, nearer to the hidden one: the visible robot was found."""
    out, _, _ = DE.evaluate(found(140), {1: [robot(100), robot(150, "hidden")]})
    assert (out["recall"], out["precision"], out["n_fp"]) == (1.0, 1.0, 0)
    out, _, _ = DE.evaluate(found(100, 150, 400), {1: [robot(100), robot(150, "hidden")]})
    assert (out["n_pred_scored"], out["n_fp"]) == (2, 1)                    # the one on the hidden robot counts neither way
    assert DE.evaluate(found(150), {1: [robot(150, "hidden")]})[0]["n_gt"] == 0


def test_the_evaluation_takes_the_weights_the_match_is_detected_with(monkeypatch):
    from frc_vision_scout import detect

    seen = []
    monkeypatch.setattr(detect, "weights_for", lambda m: f"weights of {m}")
    monkeypatch.setattr(detect, "detect_band", lambda m: (0, 540))
    monkeypatch.setattr(detect, "YoloRobotDetector", lambda w, band: seen.append(w))
    monkeypatch.setattr("frc_vision_scout.video.iter_frames", lambda m, stop: [])
    DE.run_on_frames("m", [1])
    DE.run_on_frames("m", [1], weights="mine.pt")
    assert seen == ["weights of m", "mine.pt"]


def test_compare_keeps_the_boxes_of_two_files_of_the_same_name(tmp_path, monkeypatch):
    monkeypatch.setattr(DE, "work_dir", lambda m, n="": tmp_path)
    monkeypatch.setattr(DE, "load_labels", lambda m, n: {1: [robot(100)]})
    monkeypatch.setattr("frc_vision_scout.field.load_calibration", lambda m: None)
    monkeypatch.setattr(DE, "extended_metrics", lambda det, labels, c, cal: DE.evaluate(det, labels, c)[:2])
    monkeypatch.setattr(DE, "run_models_on_frames", lambda m, f, w: {"a/last.pt": found(100), "b/last.pt": found(100, 400), "c/new.pt": found(100)})
    DE.compare("m", ["a/last.pt", "b/last.pt", "c/new.pt"], "x")
    assert {p.name: len(pd.read_csv(p)) for p in tmp_path.iterdir()} == {"cmp_pred_last_1.csv": 1, "cmp_pred_last_2.csv": 2, "cmp_pred_new.csv": 1}


@pytest.mark.parametrize("name", ["", ".", "..", "../m", "/tmp/x", "a/b"])
def test_a_set_name_that_leaves_the_folder_is_refused(name, tmp_path, monkeypatch):
    monkeypatch.setattr(DT, "WORK_DIR", tmp_path)
    (tmp_path / "m" / "yolo").mkdir(parents=True)
    with pytest.raises(ValueError, match="plain folder name"):
        DT.build_combined([], name)
    assert (tmp_path / "m" / "yolo").exists() and DT.combined_dir("v3").parent == tmp_path / "combined"


def test_no_install_does_not_replace_the_weights_of_a_layout(tmp_path, monkeypatch):
    monkeypatch.setattr(DT, "MODELS_DIR", tmp_path)
    (tmp_path / "robot_pose_cmp2026.pt").write_text("in use")
    with pytest.raises(ValueError, match="another --name"):
        DT.train("m", install=False, out_name="cmp2026")
    assert (tmp_path / "robot_pose_cmp2026.pt").read_text() == "in use"
