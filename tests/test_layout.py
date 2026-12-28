"""Tests for the other broadcast layouts (frc_vision_scout.layout, experiment 35): the canonical rectangles match the
score-bar reader's, the standard layout is untouched, the field window and the bar elements land where the pipeline
reads them, swapped alliances, and the batch precheck's layout recognition on synthetic frames. No video is read.
Run: python -m pytest tests"""
import json
from dataclasses import replace

import cv2
import numpy as np
import pytest

from frc_vision_scout import layout as L
from frc_vision_scout import overlay as O


def test_canonical_rectangles_are_the_readers():
    for k, (rect, _, _) in O.REGIONS.items():
        assert L.CANON[k] == rect
    for side, slots in O.TEAM_SLOTS.items():
        for i, r in enumerate(slots, 1):
            assert L.CANON[f"{side}_team{i}"] == r
    for side, r in O.ARROW_BOXES.items():
        assert L.CANON[f"{side}_arrow"] == r
    for k, (r, _) in O.BAR_PATCHES.items():
        assert L.CANON[k] == r
    assert set(L.PASTE_ORDER) == set(L.CANON)
    for style, geo in L.SOURCE.items():
        assert set(geo) == set(L.CANON), style


def test_standard_layout_is_the_frame_itself():
    f = np.random.default_rng(0).integers(0, 255, (1080, 1920, 3), dtype=np.uint8)
    assert L.normalise(f, L.STANDARD) is f
    assert L.spec_from(None) is L.STANDARD and L.spec_from({}) is L.STANDARD
    assert L.spec_from({"field_y0": 0, "bar": "small"}).standard


def test_spec_defaults_and_validation():
    s = L.spec_from({"field_y0": 250})
    assert (s.field_y0, s.bar, s.bar_swap, s.end_views) == (250, "small", False, False)
    assert L.spec_from({"bar": "large_top"}).end_views is True
    assert L.spec_from({"field_y0": 250, "end_views": True}).end_views is True
    assert L.spec_from(s.as_dict()) == s
    with pytest.raises(ValueError):
        L.spec_from({"bar": "huge"})
    with pytest.raises(ValueError):
        L.spec_from({"field_y0": 600})


def _rows_frame():
    """Each row filled with its own row number (mod 251) so rows can be traced through normalise."""
    f = np.zeros((1080, 1920, 3), np.uint8)
    f[:] = (np.arange(1080) % 251).astype(np.uint8)[:, None, None]
    return f


def test_full_frame_window_moves_rows_and_keeps_the_small_bar():
    f = _rows_frame()
    out = L.normalise(f, L.spec_from({"field_y0": 250}))
    assert np.array_equal(out[:540], f[250:790])
    assert np.array_equal(out[540:], f[540:])   # the small bar is drawn where the reader looks
    assert np.array_equal(f, _rows_frame())     # the input is not modified


def _paint(geo, colours):
    f = np.zeros((1080, 1920, 3), np.uint8)
    for k, c in colours.items():
        x0, y0, x1, y1 = geo[k]
        f[y0:y1, x0:x1] = c
    return f


def test_bar_elements_land_in_the_canonical_rectangles():
    for bar in ("large", "large_top"):
        col = {k: (10 + 7 * i, 200 - 5 * i, 40 + 9 * i) for i, k in enumerate(L.CANON)}
        f = _paint(L.SOURCE[bar], col)
        out = L.normalise(f, L.spec_from({"bar": bar}))
        for k in L.CANON:
            x0, y0, x1, y1 = L.CANON[k]
            cut = out[y0:y1, x0:x1].reshape(-1, 3)
            if k in ("red_score", "blue_score"):   # their top strip is the colour patch (pasted last)
                cut = out[y0 + 14:y1, x0:x1].reshape(-1, 3)
            assert (cut == col[k]).all(axis=1).mean() > 0.9, (bar, k)


def test_bar_rows_are_blacked_out():
    f = np.full((1080, 1920, 3), 255, np.uint8)
    top = L.normalise(f, L.spec_from({"bar": "large_top"}))
    assert top[:L.TOP_ROWS[1]].max() == 0 and top[L.TOP_ROWS[1]:540].min() == 255
    low = L.normalise(f, L.spec_from({"bar": "large"}))
    assert low[:L.LARGE_ROWS[0]].min() == 255
    assert low[L.LARGE_ROWS[0]:, :80].max() == 0      # left of every canonical element: black
    # full-frame window with the large bar at the bottom: the window (rows 250-789) is above the bar, untouched
    ff = L.normalise(f, L.spec_from({"field_y0": 250, "bar": "large"}))
    assert ff[:540].min() == 255


def test_swapped_bar_reads_blue_from_the_left():
    col = {"red_fuel": (0, 0, 255), "blue_fuel": (255, 0, 0)}
    f = _paint(L.SOURCE["large_top"], col)
    out = L.normalise(f, L.spec_from({"bar": "large_top", "bar_swap": True}))
    x0, y0, x1, y1 = L.CANON["red_fuel"]
    assert (out[y0:y1, x0:x1] == (255, 0, 0)).all()   # canonical red counter <- where the bar draws blue (right)
    x0, y0, x1, y1 = L.CANON["blue_fuel"]
    assert (out[y0:y1, x0:x1] == (0, 0, 255)).all()


def test_top_bar_geometry_inside_the_top_rows():
    for k, (x0, y0, x1, y1) in L.SOURCE["large_top"].items():
        assert L.TOP_ROWS[0] <= y0 < y1 <= L.TOP_ROWS[1], k
    for k, (x0, y0, x1, y1) in L.LARGE.items():
        assert L.LARGE_ROWS[0] <= y0 < y1 <= L.LARGE_ROWS[1], k


def _bar_frame(spec_bar, swap=False):
    """A frame whose bar colour patches (the ones bar_visible tests) are painted where `spec_bar` draws them."""
    geo = L.SOURCE[spec_bar] if spec_bar != "small" else L.CANON
    if swap:
        geo = L._swapped(geo)
    col = {"timer_bg": (255, 255, 255), "red_bg": (30, 30, 230), "blue_bg": (220, 100, 20)}
    return _paint(geo, col)


def test_recognise_layout_finds_the_bar():
    from frc_vision_scout import batch

    for bar, swap in (("large", False), ("large_top", False), ("large_top", True)):
        raw = [_bar_frame(bar, swap) for _ in range(4)]
        spec, ev = batch.recognise_layout("2026xxxx_qm1", raw, split_ok=True)
        assert spec is not None and spec.bar == bar and spec.bar_swap == swap and spec.field_y0 == 0, ev
        assert ev["bar_shares"][bar + ("_swap" if swap else "")] == 1.0


def test_recognise_layout_without_a_bar():
    from frc_vision_scout import batch

    spec, ev = batch.recognise_layout("2026xxxx_qm1", [np.zeros((1080, 1920, 3), np.uint8)] * 3, split_ok=True)
    assert spec is None and "no known score bar" in ev["reason"]


def test_full_frame_needs_a_reference(monkeypatch):
    from frc_vision_scout import batch

    monkeypatch.setattr(batch, "event_roots", lambda ek: [])
    spec, ev = batch.recognise_layout("2026xxxx_qm1", [np.zeros((1080, 1920, 3), np.uint8)] * 3, split_ok=False)
    assert spec is None and ev["field"] == "full_frame" and "no calibrated match" in ev["reason"]


def test_best_field_y0_finds_the_window():
    rng = np.random.default_rng(1)
    img = rng.integers(0, 255, (1080, 1920)).astype(np.float32)
    img = (img + np.roll(img, 1, 0) + np.roll(img, 1, 1)) / 3   # some spatial correlation
    ref = img[250:790].copy()
    y0, c = L.best_field_y0(img, ref)
    assert y0 == 250 and c > 0.99


def test_export_shift_helper():
    from frc_vision_scout import dashboard_export as D

    assert D._yshift(None, 250) is None and D._yshift(10.0, 0) == 10.0 and D._yshift(10.0, 250) == 260.0


def test_iter_frames_applies_the_match_layout(monkeypatch, tmp_path):
    from frc_vision_scout import video as V

    class Cap:
        def isOpened(self):
            return True

        def __init__(self, *_):
            self.n = 0

        def get(self, prop):
            return {cv2.CAP_PROP_FRAME_WIDTH: 1920, cv2.CAP_PROP_FRAME_HEIGHT: 1080}.get(prop, 0)

        def set(self, *_):
            pass

        def grab(self):
            self.n += 1
            return self.n <= 2

        def retrieve(self):
            return True, _rows_frame()

        def read(self):
            return True, _rows_frame()

        def release(self):
            pass

    monkeypatch.setattr(V.cv2, "VideoCapture", Cap)
    monkeypatch.setattr(V, "video_frame_step", lambda m: 1)
    monkeypatch.setattr(V, "match_spec", lambda m: L.spec_from({"field_y0": 250}))
    frames = list(V.iter_frames("x"))
    assert len(frames) == 2 and np.array_equal(frames[0][1][:540], _rows_frame()[250:790])
    assert np.array_equal(V.read_frame("x", 0)[:540], _rows_frame()[250:790])
    monkeypatch.setattr(V, "match_spec", lambda m: L.STANDARD)
    assert np.array_equal(list(V.iter_frames("x"))[0][1], _rows_frame())


def test_match_spec_reads_match_json(monkeypatch, tmp_path):
    from frc_vision_scout import config as C

    d = tmp_path / "m1"
    d.mkdir()
    (d / "match.json").write_text(json.dumps({"broadcast": {"field_y0": 250, "bar": "small"}}))
    monkeypatch.setattr(C, "OUT_DIR", tmp_path)
    assert L.match_spec("m1").field_y0 == 250 and not L.has_end_views("m1")
    assert L.match_spec("m2") is L.STANDARD
    # a slip in a layout written by hand: said with the match's name, never read as the standard rows
    for bad in ({"field_y0": "abc"}, {"bar": "no_such_bar"}, {"field_y0": 160, "later": {"field_dy": 3}}, {"field_y0": 160, "side_place": {"rows": [752, 1080]}},
                {"feild_y0": 90, "bar": "small"}, {"bar": "large_top", "end_veiws": True}, {"later": {"from_frame": 4000, "feild_dy": 90}}, {"side_place": {"rows": [752, 1080], "centre": 900, "swop": True}}):
        (d / "match.json").write_text(json.dumps({"broadcast": bad}))
        with pytest.raises(ValueError, match="m1"):
            L.match_spec("m1")


def test_export_drops_frames_before_the_video_start():
    from frc_vision_scout import dashboard_export as D

    tr = D.Table("tracks.csv", ["frame", "slot"], [["-2", "R1"], ["-1", "R1"], ["0", "R1"], ["1", "R1"]])
    ov = D.Table("overlay.csv", ["frame", "phase"], [["0", "auto"], ["1", "auto"]])
    src = {"tracks.csv": tr, "overlay.csv": ov, "overlay_summary.json": {"events": {"match_start": -2}}}
    out, dropped = D.drop_negative_frames(src)
    assert dropped == 2 and out["tracks.csv"].col("frame") == ["0", "1"] and out["overlay.csv"] is ov
    assert out["overlay_summary.json"] is src["overlay_summary.json"]
    same, d0 = D.drop_negative_frames({"tracks.csv": D.Table("t", ["frame"], [["0"], ["5"]]), "overlay.csv": ov})
    assert d0 == 0 and same["overlay.csv"] is ov


def test_field_rows_black_out_what_is_beside_the_picture():
    s = L.COMPOSITES["large_low_strip"]
    f = np.full((1080, 1920, 3), 90, np.uint8)
    c = L.normalise(f, s)
    assert not c[:412 - 285].any() and (c[412 - 285:540] == 90).all()      # the strip and the side views above are gone, the field stays
    t = L.COMPOSITES["large_top_short"]
    d = L.normalise(f, t)
    assert (d[:736 - 256] == 90).all() and not d[736 - 256:540].any()
    assert L.spec_from(s.as_dict()) == s and L.spec_from(t.as_dict()) == t
    assert "field_rows" not in L.COMPOSITES["cmp2026"].as_dict() and L.spec_from({"field_y0": 256, "bar": "large_full_top"}).field_rows is None
    for bad in ([200, 700], [500, 400], [300, 900]):
        try:
            L.spec_from({"field_y0": 285, "bar": "large", "field_rows": bad})
        except ValueError:
            continue
        raise AssertionError(bad)


@pytest.mark.parametrize("field_y0, rows, band, want", [
    (256, (256, 703), (92, 540), (92, 476)),            # 93 black rows below: 64 of them go
    (256, (256, 701), (64, 480), (64, 448)),
    (285, (412, 825), (28, 540), (124, 540)),           # 127 above: 96 go
    (285, (388, 725), (0, 512), (96, 448)),
    (256, (256, 736), (0, 480), (0, 480)),              # nothing black in the band
    (256, (256, 701), (450, 540), (450, 540)),          # nothing but black, by hand: left alone
    (256, (256, 701), (100, 460), (100, 452)),          # by hand, no whole number of cells before
    (256, (256, 701), (100, 450), (100, 450)),          # and less than a cell of black
])
def test_black_rows_are_left_out_in_whole_cells(field_y0, rows, band, want):
    from frc_vision_scout.detect import picture_band

    s = L.Spec(field_y0=field_y0, bar="large", end_views=False, side_views=False, field_rows=rows)
    a, b = picture_band(band, s)
    assert (a, b) == want and (a - band[0]) % 32 == 0 and ((b - a) % 32 == 0 or b == band[1])
    f = L.normalise(np.full((1080, 1920, 3), 90, np.uint8), s)
    if (a, b) != band:
        assert not f[band[0]:a].any() and not f[b:band[1]].any()          # only black goes
    assert picture_band(band, L.STANDARD) == picture_band(band, L.COMPOSITES["cmp2026"]) == band


def test_the_network_sees_the_black_rows_unless_asked_not_to_and_always_on_the_card(monkeypatch):
    from frc_vision_scout import detect

    monkeypatch.setattr(detect, "detect_band", lambda m: (92, 540))
    monkeypatch.setattr(L, "match_spec", lambda m: L.Spec(field_y0=256, bar="large_full_top", end_views=False, side_views=False, field_rows=(256, 703)))
    monkeypatch.delenv("FRC_DETECT_SKIP_BLACK", raising=False)
    assert detect.network_band("m", False) == detect.network_band("m", True) == (92, 540)
    monkeypatch.setenv("FRC_DETECT_SKIP_BLACK", "1")
    assert detect.network_band("m", False) == (92, 476) and detect.network_band("m", True) == (92, 540)      # compiled programs hold for fixed sizes


def test_a_strip_tells_two_layouts_with_one_bar():
    import cv2

    for name, hsv in (("large_low_views", (18, 120, 150)), ("large_low_strip", (18, 120, 150)), ("large_top_short", (99, 200, 160)), ("large_top_stone", (18, 120, 150))):
        (a, b), *_ = L.STRIPS[name]
        f = np.full((1080, 1920, 3), 90, np.uint8)
        assert not L.strip_shown(f, name)
        f[a:b] = cv2.cvtColor(np.uint8([[hsv]]), cv2.COLOR_HSV2BGR)[0, 0]
        assert L.strip_shown(f, name) and L.strip_shown(f, "large_full_top")
    assert set(L.STRIPS) == {n for n, s in L.COMPOSITES.items() if s.field_rows}


def test_alliance_views_drawn_above_the_field():
    """2026chcmp: the upper part of the split layout's alliance views at the top of the frame. normalise() puts them where the split layout has them, clear of the score bar's pieces."""
    s = L.COMPOSITES["large_low_views"]
    f = np.full((1080, 1920, 3), 90, np.uint8)
    f[:335, :934], f[:335, 1000:] = 40, 60
    c, v = L.normalise(f, s), L.normalise(f, s, side_views=True)
    assert (c[388 - 285:540] == 90).all() and not c[:388 - 285].any()                        # the field's rows only
    assert (c[620:875, :934] == 40).all() and (c[620:875, 1000:] == 60).all()                  # red left, blue right
    assert not c[555:605, 300:900].any() and not c[540:875, 936:998].any()                     # under the event's name and the stone
    assert not c[875:955].any() and c[962:1024, 781:897].any() and not v[875:].any()           # the bar's pieces below them, none for the stages that look at the views
    assert L.spec_from(s.as_dict()) == s and L.open_end_views(s) and "views_rows" not in L.STANDARD.as_dict() and L.camera_rows(s) == (388, 824)
    order = list(L.COMPOSITES)
    assert order.index("large_low_views") < order.index("large_low_strip")
    from frc_vision_scout import views
    lay = views.layout_views(s)
    assert lay["name"] == "split" and lay["masks"] == L.over_views(s) and lay["views"]["red"][0] == 0
    assert lay["masks"][-1] == (0, 875, 1920, 1080)          # a robot cut off there has no ground point, as at the lower edge of a whole view
    for bad in ([-1, 300], [300, 200], [0, 700]):
        try:
            L.spec_from({**s.as_dict(), "views_rows": bad})
        except ValueError:
            continue
        raise AssertionError(bad)


def test_live_captions_over_the_strip_do_not_matter():
    import cv2

    name = "large_top_stone"
    (a, b), *_ = L.STRIPS[name]
    f = np.full((1080, 1920, 3), 90, np.uint8)
    f[701:746] = cv2.cvtColor(np.uint8([[(18, 120, 150)]]), cv2.COLOR_HSV2BGR)[0, 0]
    f[683:790, 499:1441] = 0                                   # the captions' black box
    assert L.strip_shown(f, name) and not L.strip_shown(np.full_like(f, 90), name)
    order = list(L.COMPOSITES)                                 # the bar is Cabarrus's: the layout with the strip is asked first
    assert order.index(name) < order.index("large_full_top") and L.COMPOSITES[name].bar == L.COMPOSITES["large_full_top"].bar
    c = L.normalise(f + 1, L.COMPOSITES[name])
    assert c[:445].any() and not c[445:540].any()              # the strip, the captions below it and the side views are gone


def test_a_broadcast_that_changes_during_the_match():
    """The field picture 90 rows higher and other cameras in the lower half from frame 100 on (2025, Technology Division)."""
    d = {"field_y0": 90, "bar": "large_top", "end_views": True, "views_y0": 646, "later": {"from_frame": 100, "field_dy": 90, "views": False}}
    spec = L.spec_from(d)
    assert spec.as_dict()["later"] == d["later"] and "later" not in L.STANDARD.as_dict()
    before = np.random.default_rng(1).integers(1, 255, (1080, 1920, 3), np.uint8)
    after = before.copy()
    after[:540] = before[90:630]
    assert L.as_before(after, 99, spec) is after and L.as_before(before, 5000, L.STANDARD) is before
    got = L.as_before(after, 100, spec)
    assert not got[90:90 + 150].any() and (got[240:630] == before[240:630]).all()               # the bar over the picture (150 rows) came along with it: black
    assert not got[646:].any() and (after[:540] == before[90:630]).all()                       # the frame given stays as it is


@pytest.mark.parametrize("name, views", [("cmp2026", (752, 1080)), ("large_low_views", (0, 335)), ("cmp2026_full", (0, 0))])
def test_other_cameras_in_the_views_leave_the_field_alone(name, views):
    f = np.full((1080, 1920, 3), 90, np.uint8)
    got = L.as_before(f, 100, replace(L.COMPOSITES[name], later=(100, 0, False)))
    assert not got[views[0]:views[1]].any() and (np.delete(got, np.s_[views[0]:views[1]], axis=0) == 90).all()


def test_a_box_in_a_view_goes_back_to_where_the_broadcast_draws_it():
    box, at = [100, 700, 200, 800], lambda s: L.view_box_as_broadcast([100, 700, 200, 800], s)      # noqa: E731
    assert at(L.STANDARD) == at(L.COMPOSITES["cmp2026"]) == at(L.Spec(bar="large_top")) == box
    assert at(L.COMPOSITES["large_low_views"]) == [100, 160, 200, 260]
    assert at(L.Spec(views_y0=646, views_swap=True)) == [1060, 700, 1160, 800]
    assert at(replace(L.COMPOSITES["cmp2026"], side_place=L.SidePlace(700, 1040, 900, 900))) == [100, 660, 200, 760]


def test_large_bar_clock_box_misses_the_red_edge():
    """The red field's edge at columns 849-854 is not part of the clock (2026orwil, 2026orsal: read as one more "1"); only the bar at the bottom is cut there."""
    f = np.full((1080, 1920, 3), 255, np.uint8)
    f[L.LARGE_ROWS[0]:, 849:855] = 20
    x0, y0, x1, y1 = L.CANON["timer"]
    assert L.normalise(f, L.spec_from({"field_y0": 190, "bar": "large", "end_views": False}))[y0:y1, x0:x1].min() == 255
    assert L.SOURCE["large_full_top"]["timer"] == (850, 163, 1076, 249) and L.SOURCE["large_top"]["timer"][::2] == (850, 1076)
