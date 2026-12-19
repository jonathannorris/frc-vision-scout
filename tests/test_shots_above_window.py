"""Tests for the launch finder's two championship-camera settings (experiment 68), both off by default:
FRC_SHOTS_ABOVE_WINDOW (the blob finder also reads the camera picture above the 540-row field window, rows in
canonical pixels, v < 0 above the window) and FRC_SHOTS_AREA_MAX (another largest blob area). No video is read.
Run: python -m pytest tests"""
import numpy as np

from frc_vision_scout import layout as L
from frc_vision_scout import shots_detect as SD

CMP = L.COMPOSITES["cmp2026"]


def test_rows_above_only_for_layouts_with_measured_bar_masks():
    assert L.above_rows(L.STANDARD) == 0
    assert L.above_rows(CMP) == 160
    assert L.above_rows(L.Spec(field_y0=250, bar="small")) == 0          # Ontario full-frame camera: not measured
    assert L.above_rows(L.Spec(field_y0=250, bar="large_top")) == 0


def test_above_strip_blacks_out_the_bar_and_keeps_the_stands():
    f = np.random.default_rng(1).integers(1, 255, (1080, 1920, 3), dtype=np.uint8)
    s = L.above_strip(f, CMP, 160)
    assert s.shape == (160, 1920, 3)
    for x0, y0, x1, y1 in L.ABOVE_MASKS["small_top"]:
        assert not s[y0:min(y1, 160), x0:x1].any()
    assert (s[150:160, 0:20] == f[150:160, 0:20]).all()              # stands left of the counters
    assert (s[0:8, 1700:1900] == f[0:8, 1700:1900]).all()            # above the red counter
    s40 = L.above_strip(f, CMP, 40)                                   # a shorter strip is the bottom of the long one
    assert (s40 == s[120:]).all()


def test_setting_is_off_by_default(monkeypatch):
    monkeypatch.setattr(L, "match_spec", lambda m: CMP)
    monkeypatch.delenv(SD.ABOVE_ENV, raising=False)
    assert SD.above_window_rows("x") == 0
    monkeypatch.setenv(SD.ABOVE_ENV, "0")
    assert SD.above_window_rows("x") == 0
    monkeypatch.setenv(SD.ABOVE_ENV, "1")
    assert SD.above_window_rows("x") == 160
    monkeypatch.setattr(L, "match_spec", lambda m: L.STANDARD)
    assert SD.above_window_rows("x") == 0


def _ball_frames(n, rows, path):
    """n grey frames of `rows` rows with a yellow 6x6 ball at path(i) (strip pixels)."""
    out = []
    for i in range(n):
        f = np.full((rows, 1920, 3), 90, np.uint8)
        x, y = path(i)
        f[y - 3:y + 3, x - 3:x + 3] = (0, 210, 230)                 # BGR yellow (hue ~ 27)
        out.append((i, f))
    return out


def test_blob_rows_above_the_window_are_negative_canonical_rows(monkeypatch):
    monkeypatch.setenv("FRC_SHOTS_FAST", "0")
    path = lambda i: (300 + 8 * i, 60 + 3 * i)                       # noqa: E731  strip rows 60.. = canonical -100..
    got = dict(SD._blobs_from_frames(iter(_ball_frames(40, 700, path)), 0, above=160))
    # the same ball read without rows above, drawn at the same strip rows of a 540-row window: same blob, 160 rows lower
    ref = dict(SD._blobs_from_frames(iter(_ball_frames(40, 540, path)), 0))
    assert got.keys() == ref.keys() and len(got) == 40 - 2 * SD.H
    for i in got:
        (u, v, a, w, h), = got[i]
        (u0, v0, a0, w0, h0), = ref[i]
        assert (u, v + 160, a, w, h) == (u0, v0, a0, w0, h0)
        assert v < 0 and abs(u - path(i)[0]) < 3 and abs(v + 160 - path(i)[1]) < 3


def test_window_rows_are_the_same_with_and_without_rows_above(monkeypatch):
    monkeypatch.setenv("FRC_SHOTS_FAST", "0")
    path = lambda i: (400 + 7 * i, 100 + 4 * i)                      # noqa: E731  canonical rows, inside the window
    plain = dict(SD._blobs_from_frames(iter(_ball_frames(40, 540, path)), 0))
    strip = [(i, np.vstack([np.full((160, 1920, 3), 90, np.uint8), f])) for i, f in _ball_frames(40, 540, path)]
    above = dict(SD._blobs_from_frames(iter(strip), 0, above=160))
    assert plain.keys() == above.keys() and all(plain[k] == above[k] for k in plain)


def test_area_cap_setting(monkeypatch):
    monkeypatch.delenv(SD.AREA_ENV, raising=False)
    assert SD.area_max() == SD.AREA_MAX
    st = np.array([[0, 0, 1920, 540, 0], [10, 10, 25, 25, 500]])
    cen = np.array([[0.0, 0.0], [17.0, 17.0]])
    assert SD.components_list(st, cen, SD.area_max()) == []
    monkeypatch.setenv(SD.AREA_ENV, "900")
    assert SD.area_max() == 900
    assert SD.components_list(st, cen, SD.area_max()) == [(17.0, 17.0, 500, 25, 25)]
