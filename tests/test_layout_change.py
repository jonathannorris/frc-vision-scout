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


def test_the_match_list_says_it():
    from frc_vision_scout import batch as B

    st = {"stages": {s: {"status": "ok"} for s in B.STAGES}, "info": {"calibration": {"root": "2099xx_qm1", "layout_change": "the lower half shows other cameras at the end"}}}
    assert any("changes during the match (2099xx_qm1)" in f for f in B.verdict(st, None)[1])
    st["info"]["calibration"].pop("layout_change")
    assert not any("changes during" in f for f in B.verdict(st, None)[1])
