"""The warning when a broadcast changes its layout during the match (layout_change)."""
import cv2
import numpy as np

from frc_vision_scout import layout_change as C


def picture(seed: int) -> np.ndarray:
    r = np.random.default_rng(seed)
    return cv2.resize(r.integers(0, 255, (54, 96), np.uint8), (1920, 1080), interpolation=cv2.INTER_NEAREST)


def test_nothing_changes():
    a = picture(1)
    noisy = np.clip(a.astype(int) + np.random.default_rng(2).integers(-20, 20, a.shape), 0, 255).astype(np.uint8)
    assert C.compare(a, noisy, 540)["warning"] is None


def test_the_field_picture_jumps_and_the_lower_half_shows_other_cameras():
    a, b = picture(1), picture(3)
    b[:540] = a[90:630]
    r = C.compare(a, b, 540)
    assert abs(r["field_moved_px"][1] + 90) < 1 and "rows" in r["warning"] and "other cameras" in r["warning"]
    b[:540] = a[:540]
    assert C.compare(a, b, 540)["warning"] == "the lower half shows other cameras at the end" and C.compare(a, b, None)["warning"] is None


def test_a_lower_half_that_goes_black():
    a, b = picture(1), picture(1)
    b[540:] = 0
    assert C.compare(a, b, 540)["warning"] == "the lower half shows no picture at the end" and C.compare(a, b, 540)["lower_same"] is None
    assert C.compare(b, b, 540)["warning"] is None


def test_tall_field_shift_is_in_broadcast_pixels():
    a = np.random.default_rng(11).integers(0, 255, (540, 1440), np.uint8)
    r = C.compare(a, np.roll(a, (-15, 9), axis=(0, 1)), None, scale=0.75)
    np.testing.assert_allclose(r["field_moved_px"], [12, -20], atol=0.3)
    assert "lower_same" not in r


def test_a_video_that_lacks_the_end_is_not_looked_at(monkeypatch, tmp_path):
    import json

    from frc_vision_scout import config, layout, video

    (tmp_path / "2026x_qm1").mkdir()
    (tmp_path / "2026x_qm1" / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 0, "match_end": 4920}}))
    monkeypatch.setattr(config, "OUT_DIR", tmp_path)
    monkeypatch.setattr(config, "use_match", lambda m: 30.0)
    monkeypatch.setattr(video, "iter_frames_selected", lambda m, f: [(i, np.dstack([picture(1)] * 3)) for i in f if i < 4000])      # match_end was reckoned from the clock
    r = C.look("2026x_qm1")
    assert r["warning"] is None and "lacks the last seconds" in r["note"]


def test_the_match_list_says_it():
    from frc_vision_scout import batch as B

    st = {"stages": {s: {"status": "ok"} for s in B.STAGES}, "info": {"calibration": {"root": "2099xx_qm1", "layout_change": "the lower half shows other cameras at the end"}}}
    assert any("changes during the match (2099xx_qm1)" in f for f in B.verdict(st, None)[1])
    st["info"]["calibration"].pop("layout_change")
    assert not any("changes during" in f for f in B.verdict(st, None)[1])
