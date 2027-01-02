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


def test_crop_cache_keys_keep_the_old_layout_spelling():
    assert repr(L.STANDARD) == ("Spec(field_y0=0, bar='small', bar_swap=False, end_views=True, side_views=True, "
                                "field_rows=None, views_y0=0, views_swap=False, views_rows=None, side_place=None, later=None)")
    assert repr(L.Spec(field_tall=(30, 780))) != repr(L.Spec(field_tall=(40, 790)))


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
    field = L.FieldMap(L.Spec(field_y0=250))
    assert field.to_frame(20, None) == (20, None)
    assert L.FieldMap(L.STANDARD).to_frame(20, 10.0) == (20, 10.0)
    assert field.to_frame(20, 10.0) == (20, 260.0)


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


@pytest.mark.parametrize("rows", [None, True, 750, "0,750", [], [0], [10, 800, 810], [0.5, 750], [0, "750"],
                                  [False, 750], [-1, 750], [0, 1081], [1, 541], [10, 520], [800, 10]])
def test_bad_tall_rows(rows):
    with pytest.raises(ValueError, match="field_tall"):
        L.spec_from({"field_tall": rows})


@pytest.mark.parametrize("key,value", [("field_y0", 2), ("field_rows", [0, 510]), ("end_views", True), ("side_views", True),
                                       ("side_place", {}), ("views_y0", 0), ("views_rows", [0, 200]), ("views_swap", False),
                                       ("later", {"from_frame": 300})])
def test_tall_excludes_other_windows(key, value):
    with pytest.raises(ValueError, match=f"field_tall.*{key}"):
        L.spec_from({"field_tall": [110, 860], key: value})


@pytest.mark.parametrize("a,b", [(0, 541), (0, 1080), (118, 869), (250, 1000)])
def test_tall_field_map(a, b):
    spec = L.spec_from({"field_tall": [a, b], "field_y0": 0})
    assert spec == L.Spec(field_tall=(a, b)) == L.spec_from(spec.as_dict())
    assert spec.as_dict()["field_tall"] == [a, b]
    assert not spec.standard and not spec.end_views and not spec.side_views
    field = L.FieldMap(spec)
    scale = 540 / (b - a)
    offset = round((1920 - round(1920 * scale)) / 2)
    assert field.to_canonical(0, a) == (offset, 0)
    assert field.to_canonical(1500, b) == pytest.approx((offset + 1500 * scale, 540))
    xy = np.random.default_rng(1).uniform([0, a], [1920, b], (100, 2)).T
    uv = field.to_canonical(*xy)
    np.testing.assert_allclose(field.to_frame(*uv), xy, atol=0.01)
    np.testing.assert_allclose(field.to_canonical(*field.to_frame(*xy)), xy, atol=0.01)
    assert field.to_frame(None, None) == (None, None)
    frame = np.full((1080, 1920, 3), 137, np.uint8)
    out = L.normalise(frame, spec)
    assert not out[:540, :offset].any() and not out[:540, offset + field.width:].any()
    assert (out[50, offset:offset + field.width] == 137).all()
    if b == 1080:
        assert not out[470:540].any() and (out[940:] == 137).all()


@pytest.mark.parametrize("bar,covered", [("small_top", (0, 168)), ("large", (825, 1080)), ("small", (940, 1080))])
def test_tall_bar_mask_before_shrinking_and_paste(bar, covered):
    spec = L.spec_from({"field_tall": [51, 1051], "bar": bar})
    frame = _bar_frame(bar)
    frame[400:450, 200:300] = (40, 60, 80)
    original = frame.copy()
    frame[covered[0]:covered[1]] = 0
    expected = cv2.resize(frame[51:1051], None, fx=.54, fy=.54, interpolation=cv2.INTER_AREA)
    out = L.normalise(original, spec)
    assert np.array_equal(out[:540, 442:1479], expected)
    assert O.bar_visible(out) and O.bar_visible(L.normalise(original, spec, side_views=True))
    assert np.array_equal(original[covered[0]:covered[1]], _bar_frame(bar)[covered[0]:covered[1]])


@pytest.mark.parametrize("broadcast,expected", [({"field_tall": [0, 750]}, "ok"),
                                                ({"field_rows": [0, 356], "field_y0": 0}, "ok"),
                                                ({}, "layout_unsupported")])
def test_precheck_manual_field_without_seam(tmp_path, monkeypatch, broadcast, expected):
    from frc_vision_scout import batch, config, video

    frame = _bar_frame("large")
    video_file = tmp_path / "match.mp4"
    video_file.touch()

    class Cap:
        def get(self, prop):
            return {cv2.CAP_PROP_FRAME_WIDTH: 1920, cv2.CAP_PROP_FRAME_HEIGHT: 1080,
                    cv2.CAP_PROP_FPS: 30, cv2.CAP_PROP_FRAME_COUNT: 90}[prop]

        def set(self, *args):
            pass

        def read(self):
            return True, frame

        def release(self):
            pass

    monkeypatch.setattr(video, "open_video", lambda p: Cap())
    monkeypatch.setattr(config, "video_path", lambda m: video_file)
    monkeypatch.setattr(config, "video_frame_step", lambda m: 1)
    monkeypatch.setattr(config, "load_match_info", lambda m: {"broadcast": {"bar": "large", **broadcast}})
    result = batch.layout_check("m", n=1)
    assert result["seam_ratio_median"] == 0 and result["bar_share"] == 1
    assert result["layout"] == expected


def test_tall_calibration_and_raw_ball_camera(monkeypatch):
    from types import SimpleNamespace
    from frc_vision_scout import field as F
    from frc_vision_scout import interlace, shots_detect, view_balls, view_launches, view_passes, views

    spec = L.spec_from({"field_tall": [100, 820], "bar": "small_top"})
    monkeypatch.setattr(L, "match_spec", lambda m: spec)
    monkeypatch.setenv("FRC_SHOTS_ABOVE_WINDOW", "1")
    assert shots_detect.above_window_rows("m") == 0
    assert not L.has_end_views("m") and views.layout_views(spec) is None
    assert view_launches.one_camera(spec) and not view_passes.possible("m")
    assert view_balls.field_area(spec).rows == (168, 820)
    assert interlace.layout_parts(spec) == {"field": ((100, 820), (168, 820))}

    field = L.FieldMap(spec)
    assert field.to_canonical(960, 460) == (960, 270)
    prior = F.scaled_prior(F.AUTO_PRIOR_RECT, field.scale)
    assert prior["cx"] == (960, 30) and prior["cy"] == (270, 45)
    limits = F.composite_camera_limits("m")
    assert limits["fx"] == (300, 6750) and limits["field_view"] == (240, 0, 1680, 540)
    cam = F._look_at_camera([8, 15, 5], [8, 4, 0], 870, cx=947, cy=249)
    monkeypatch.setattr(F, "load_calibration", lambda m: SimpleNamespace(camera=cam))
    raw = view_launches.field_camera("m")
    points = np.array([[7, 5, 1], [9, 3, 2]])
    uv, radius = view_launches.FieldViewCamera(cam).both(points)
    xy, raw_radius = raw.both(points)
    np.testing.assert_allclose(xy + [0, 168], np.array(field.to_frame(*uv.T)).T, atol=0.01)
    np.testing.assert_allclose(raw_radius * .75, radius)
    np.testing.assert_allclose(raw.rays(xy), cam.rays(uv), atol=1e-6)


def test_what_of_the_field_window_shows_no_field_picture():
    rows = lambda spec: [b[1::2] for b in L.window_covered(spec)]            # noqa: E731
    assert rows(L.STANDARD) == rows(L.Spec(field_y0=250, bar="small", end_views=False)) == rows(L.Spec(bar="large")) == []
    top = L.Spec(bar="large_top")                                            # 2026onosh qm52-qm56 and playoffs
    assert rows(top) == [(-50, 150)]
    assert rows(L.COMPOSITES["large_low_views"]) == [(-50, 103)]             # 2026chcmp: the field picture starts at row 388, the window at 285
    assert rows(L.COMPOSITES["large_top_short"]) == [(480, 540)] and rows(L.COMPOSITES["large_full_top"]) == []
    frame = np.full((1080, 1920, 3), 200, np.uint8)
    for spec in (top, L.COMPOSITES["large_low_views"], L.COMPOSITES["large_top_short"]):
        black = (L.normalise(frame, spec)[:L.FIELD_ROWS] == 0).all((1, 2))
        said = np.zeros(L.FIELD_ROWS, bool)
        for a, b in rows(spec):
            said[max(a, 0):b] = True
        assert (black == said).all()
