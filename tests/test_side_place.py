"""Side views of layouts other than cmp2026 (layout.SidePlace, broadcast.side_place): their rows, their centre and whose view is the left one come from the match's layout. No video is read.
Run: python -m pytest tests (or the repository's no-pytest runner)."""
import json

import numpy as np
import pytest

from frc_vision_scout import layout as L, side_views as SV, views as V
from frc_vision_scout.view_tags import object_points

CMP = L.COMPOSITES["cmp2026"]
USUAL = {"field_y0": 160, "bar": "small_top", "bar_swap": True, "end_views": False}
RED_LEFT = {**USUAL, "bar_swap": False, "side_place": {"rows": [752, 1080], "centre": 1002, "swap": True}}
LOWER = {**USUAL, "field_y0": 192, "side_place": {"rows": [784, 1080], "centre": 1034}}
LARGE_BAR = {"field_y0": 256, "bar": "large_full_top", "bar_swap": True, "end_views": False, "field_rows": [256, 701], "side_place": {"rows": [752, 1080], "centre": 825}}
HIGHER = {"field_y0": 2, "bar": "large", "end_views": False, "field_rows": [2, 356], "side_place": {"rows": [376, 825], "centre": 650, "swap": True, "name_box": False}}
OWN_CENTRE = {**USUAL, "side_place": {"rows": [752, 1080], "centre": 840}}          # cmp2026, but the views show another part of the cameras' pictures
TWO_CENTRES = {**USUAL, "side_place": {"rows": [752, 1080], "centre": {"blue": 920, "red": 840}}}
NEW = (OWN_CENTRE, TWO_CENTRES, RED_LEFT, LOWER, LARGE_BAR, HIGHER)


def _noise():
    return np.random.default_rng(91).integers(1, 255, (1080, 1920, 3), np.uint8)


def _match(monkeypatch, tmp_path, broadcast):
    from frc_vision_scout import config

    monkeypatch.delenv(SV.ENV, raising=False)
    monkeypatch.setattr(config, "OUT_DIR", tmp_path)
    (tmp_path / "m").mkdir(exist_ok=True)
    (tmp_path / "m" / "match.json").write_text(json.dumps({"broadcast": broadcast}))


def test_the_usual_screen_keeps_its_place(monkeypatch, tmp_path):
    assert SV.place_of(CMP) is SV.USUAL and L.side_band(CMP, L.USUAL_SIDE_PLACE) == L.SIDE_VIEW_ROWS and L.side_shift(L.USUAL_SIDE_PLACE) == 0
    assert SV.USUAL.rects == {"blue": (0, 752, 935, 1080), "red": (990, 752, 1920, 1080)} and SV.USUAL.band == L.SIDE_VIEW_ROWS
    assert "side_place" not in CMP.as_dict() and L.spec_from(CMP.as_dict()) == CMP
    _match(monkeypatch, tmp_path, CMP.as_dict())
    lay = V.match_views("m")
    assert lay["views"] == SV.RECTS and lay["band"] == (704, 1080) and lay["masks"] == [L.SIDE_VIEW_BANNER] and lay["name"] == "cmp2026"


def test_a_layout_without_a_measured_place_is_not_read(monkeypatch, tmp_path):
    for b in NEW:
        plain = {k: v for k, v in b.items() if k != "side_place"}
        if L.spec_from(plain) == CMP:
            continue
        _match(monkeypatch, tmp_path, plain)
        assert not L.has_end_views("m") and V.match_views("m") is None, plain
        f = _noise()
        assert np.array_equal(L.normalise(f, L.spec_from(plain)), L.normalise(f, L.spec_from(plain), side_views=True))
    _match(monkeypatch, tmp_path, {**RED_LEFT, "side_views": False})          # switched off for the match
    assert not L.has_end_views("m") and V.match_views("m") is None


def test_the_place_is_written_and_read_back():
    for b in NEW:
        s = L.spec_from(b)
        assert L.spec_from(json.loads(json.dumps(s.as_dict()))) == s and s != CMP
    s = L.spec_from(TWO_CENTRES)
    assert (s.side_place.blue, s.side_place.red) == (920, 840) and s.as_dict()["side_place"]["centre"] == {"blue": 920, "red": 840}
    assert L.spec_from(OWN_CENTRE).as_dict()["side_place"]["centre"] == 840 and SV.place_of(s).centre == {"blue": 920.0, "red": 840.0}
    with pytest.raises(ValueError):
        L.spec_from({**RED_LEFT, "side_place": {"rows": [752, 1100], "centre": 1002}})


def test_views_come_as_broadcast_clear_of_the_field(monkeypatch, tmp_path):
    f = _noise()
    for b in NEW:
        _match(monkeypatch, tmp_path, b)
        s, lay = L.spec_from(b), V.match_views("m")
        assert L.has_end_views("m")
        out, plain, dy = L.normalise(f, s, side_views=True), L.normalise(f, s), 1080 - s.side_place.bottom
        for v, (x0, y0, x1, y1) in lay["views"].items():
            assert np.array_equal(out[y0:y1, x0:x1], f[y0 - dy:y1 - dy, x0:x1]), (b, v)
            assert y1 == 1080 and (x0 == 0) == (v == ("red" if s.side_place.swap else "blue"))
        assert np.array_equal(out[:L.FIELD_ROWS], plain[:L.FIELD_ROWS])       # the field picture: the same
        assert lay["band"][0] >= L.FIELD_ROWS and lay["band"][1] == 1080 and bool(lay["masks"]) == s.side_place.name_box
        from frc_vision_scout.identity_endview import geometry
        g = geometry("m")
        assert g["side"] and g["views"] == lay["views"] and g["rows"] == lay["band"] and g["split"] == (935, 990)


def test_only_the_side_cameras_differ_on_the_usual_screen_with_its_own_centre(monkeypatch, tmp_path):
    from frc_vision_scout import detect
    from frc_vision_scout.seasons.y2026 import view_balls as VB, view_passes as PS

    s, f = L.spec_from(OWN_CENTRE), _noise()
    assert L.is_cmp2026(s) and L.is_cmp2026(CMP) and [b for b in NEW if L.is_cmp2026(L.spec_from(b))] == [OWN_CENTRE, TWO_CENTRES, RED_LEFT]
    assert all(np.array_equal(L.normalise(f, s, q), L.normalise(f, CMP, q)) for q in (False, True)) and VB.field_area(s) == VB.field_area(CMP)
    at = SV.place_of(s)
    assert at.centre == {"blue": 840, "red": 840} and (at.rects, at.half, at.band, at.name_box, at.left) == (SV.RECTS, SV.HALF, (704, 1080), True, "blue")
    for b, name in ((OWN_CENTRE, "cmp2026"), (CMP.as_dict(), "cmp2026"), (RED_LEFT, "cmp2026_red_left"), (LOWER, None)):
        _match(monkeypatch, tmp_path, b)
        assert detect.layout_name("m") == name
        (tmp_path / "m" / "calibration.json").write_text("{}")
        assert PS.possible("m") == (name is None)


def test_the_rules_for_the_field_camera_do_not_go_by_the_side_views(monkeypatch, tmp_path):
    """fy/fx 1.036, as at Curie, is fine on this screen, and stays fine once the views' centre row has been entered"""
    from frc_vision_scout import field as F, fit_rule as FR, overlay as O

    for b, yes in ((CMP.as_dict(), True), (OWN_CENTRE, True), (TWO_CENTRES, True), ({**CMP.as_dict(), "later": {"from_frame": 4000, "views": True}}, True), (RED_LEFT, True), (LOWER, False)):
        _match(monkeypatch, tmp_path, b)
        assert (F.composite_camera_limits("m") == F.COMPOSITE_LIMITS, FR.applies("m"), O._no_bar_teams("m", {})) == (yes, yes, yes), b


def test_a_change_later_in_the_match_keeps_the_views():
    late = {"later": {"from_frame": 4000, "field_dy": 0, "views": True}}
    for b in ({}, CMP.as_dict(), L.COMPOSITES["large_low_views"].as_dict()):
        a, s = L.spec_from(b), L.spec_from({**b, **late})
        assert s.later and V.layout_views(s) == V.layout_views(a) and V.layout_views(s) is not None and L.camera_rows(s) == L.camera_rows(a) and L.is_cmp2026(s) == L.is_cmp2026(a)


def test_the_field_camera_ends_above_the_views():
    assert L.camera_rows(L.spec_from(RED_LEFT)) == L.camera_rows(CMP) == (0, 704)
    assert L.camera_rows(L.spec_from(LOWER)) == (0, 736)
    assert L.camera_rows(L.spec_from(LARGE_BAR))[1] <= 701 and L.camera_rows(L.spec_from(HIGHER)) == (2, 356)


# ---------------------------------------------------------------------------- cameras
def _camera(at, view, pos, look):
    import cv2

    x0, y0 = at.rects[view][:2]
    z = np.subtract(look, pos) / np.linalg.norm(np.subtract(look, pos))
    x = np.cross(z, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    R = np.array([x, np.cross(z, x), z])
    K = [[SV.FOCAL, 0, at.half[view] - x0], [0, SV.FOCAL, at.centre[view] - y0], [0, 0, 1.0]]
    return {"ok": True, "K": K, "dist": [SV.K1, SV.K2, 0, 0, 0], "rvec": cv2.Rodrigues(R)[0].ravel().tolist(), "tvec": (-R @ np.array(pos, float)).tolist(), "rect": list(at.rects[view])}


def test_the_camera_is_placed_with_the_layouts_own_centre():
    from frc_vision_scout.identity_endview import project

    where = {"blue": ((0.7, -0.2, 0.57), (4.6, 3.6, -0.1), (18, 25, 26, 27)), "red": ((15.84, 8.27, 0.57), (11.94, 4.47, -0.1), (2, 9, 10, 11))}
    for b in NEW:
        at = SV.place_of(L.spec_from(b))
        for view, (pos, look, tags) in where.items():
            cam, r = _camera(at, view, pos, look), np.random.default_rng(3)
            q = {t: project(cam, object_points(t))[0] + r.normal(0, 0.2, (4, 2)) for t in tags}
            c = SV.solve(q, view, at)
            assert c["ok"] and np.linalg.norm(np.subtract(c["camera_xyz_m"], pos)) < 0.12, (b, view, c)
            placed = SV.place({view: [(f, q) for f in range(0, 200, 45)]}, None, at)[view]
            assert placed["ok"] and placed["rect"] == list(at.rects[view])


def test_a_layout_that_draws_no_name_has_no_box_and_no_mark(monkeypatch):
    import pandas as pd

    from frc_vision_scout import identity as I
    from frc_vision_scout.identity_endview import side_checks

    at = SV.place_of(L.spec_from(HIGHER))
    assert SV.TagReader(at).banner() is None and SV.TagReader().banner() == L.SIDE_VIEW_BANNER
    left = sorted((n for n in I._WINDOW_XW if I._WINDOW_XW[n][1] < 0.6), key=lambda n: I._WINDOW_XW[n][0])[0]
    x0 = float(L.SIDE_VIEW_MARK[0]) - 10
    d = pd.DataFrame([dict(view="blue", alliance="blue", conf=0.8, x0=x0, x1=x0 + 140, y0=940.0, y1=1040.0, bx=x0 + 70, by=1010.0, frame=0)])
    sc = d.assign(pred=5, margin=12.0, slot="B1", slot_team=5, assign="ok")
    tr = pd.DataFrame([dict(frame=0, slot="B1", team=5, alliance="blue", x_m=3.0, y_m=3.0, status="detected", u_px=0.0, v_px=0.0, det_conf=0.9, x0=0.0, y0=0.0, x1=1.0, y1=1.0)])
    cam = {**_camera(at, "blue", (0.7, -0.2, 0.57), (4.6, 3.6, -0.1)), "f0": 0, "f1": 9}
    got = [side_checks(sc, np.arange(1), d, np.zeros((1, 6)), [(0, left)], {"red": [1, 2, 3], "blue": [4, 5, 6]}, {"blue": {**cam, "banner": q}}, tr)[0] for q in (None, [394, 978, 1526, 1068])]
    assert got == ["", "graphic"]


def test_the_launch_counter_keeps_to_the_field_camera(monkeypatch, tmp_path):
    from frc_vision_scout.seasons.y2026 import view_launches as VL

    for b in NEW:
        _match(monkeypatch, tmp_path, b)
        s = L.spec_from(b)
        assert VL._field_only("m", s) and VL.one_camera(s) == (b in (OWN_CENTRE, TWO_CENTRES, RED_LEFT, LARGE_BAR))
    _match(monkeypatch, tmp_path, None)
    assert not VL._field_only("m", L.STANDARD) and VL._field_only("m", CMP)


def test_only_tested_screens_are_counted_in_the_field_camera():
    from frc_vision_scout.seasons.y2026 import view_launches as VL

    top = {"bar": "large_full_top", "field_y0": 256, "end_views": False, "side_views": False}
    yes = [{**top, "bar_swap": False, "field_rows": [256, 671]}, {**top, "bar_swap": True, "field_rows": [256, 703]}, top,
           {"bar": "small_top", "field_y0": 160, "bar_swap": True, "end_views": False, "side_views": False}, {"bar": "small_top", "field_y0": 160, "end_views": False, "side_views": False, "field_rows": [160, 615]}]
    yes += [{**top, "field_y0": 400}, {**top, "field_y0": 420}, {**top, "field_y0": 440}, {**top, "field_y0": 440, "field_rows": [470, 930]}, {**top, "field_y0": 500, "field_rows": [600, 1015]}]
    no = [{**top, "field_rows": [256, 617]}, {**top, "field_y0": 430}, {**top, "field_y0": 440, "field_rows": [470, 929]}, {**top, "field_y0": 450, "field_rows": [480, 930]}, {**top, "bar": "large", "field_y0": 285}, {"bar": "large", "field_y0": 285, "field_rows": [405, 825]},
          {"bar": "small_top", "field_y0": 160, "bar_swap": True, "end_views": True, "side_views": False}, {"bar": "small_top", "field_y0": 160, "end_views": False, "side_views": False, "field_rows": [160, 614]},
          {"bar": "small_top", "field_y0": 140, "end_views": False, "side_views": False}, {"bar": "small", "field_y0": 150}]
    assert [VL.one_camera(L.spec_from(b)) for b in yes + no] == [True] * len(yes) + [False] * len(no)
    assert not VL.one_camera(L.STANDARD)


def test_the_small_bar_is_counted_only_where_the_picture_begins_at_the_first_row():
    from frc_vision_scout.seasons.y2026 import view_launches as VL

    bar = {"field_y0": 160, "bar": "small_top", "bar_swap": True, "end_views": False}
    rows = {"2026ctwat": [210, 700], "2026caasv": [210, 700], "2026cacac": [225, 700]}          # as in their match.json
    assert not any(VL.one_camera(L.spec_from({**bar, "side_views": False, "field_rows": r})) for r in rows.values())
    assert VL.one_camera(L.spec_from({**bar, "field_rows": [160, 666]}))                          # 2026brsp
    top = {**bar, "bar": "large_full_top", "side_views": False}
    assert VL.one_camera(L.spec_from({**top, "field_y0": 440, "field_rows": [470, 930]}))         # the large bar's pictures may begin lower


def test_the_parts_looked_at_for_weaving():
    from frc_vision_scout.interlace import layout_parts

    assert layout_parts(CMP) == {"field": ((0, 704), (176, 700)), "views": ((704, 1080), (754, 980))}
    odd = L.spec_from({**RED_LEFT, "side_place": {"rows": [784, 1080], "centre": 1034}})          # the usual window with lower views
    assert layout_parts(odd)["views"] == ((736, 1080), (786, 980))
    assert layout_parts(L.spec_from(LOWER)) == {"field": ((0, 736), (176, 732)), "views": ((736, 1080), (786, 980))}
    assert layout_parts(L.spec_from(HIGHER)) == {"field": ((0, 356), (2, 352)), "views": ((356, 825), (406, 821))}


def test_red_on_the_left_has_no_side_views_until_their_place_is_named(monkeypatch, tmp_path):
    """Turkey's side views come from raised cameras: never read at Houston's place unasked. The field camera's picture ends above them all the same."""
    from frc_vision_scout import detect
    from frc_vision_scout.seasons.y2026 import view_launches as VL

    s = L.COMPOSITES["cmp2026_red_left"]
    assert L.side_place(s) is None and SV.place_of(s) is None and V.layout_views(s) is None and L.camera_rows(s) == (0, 704)
    assert L.is_cmp2026(s) and VL.one_camera(s) and L.bar_boxes(s, "2026tuis_qm1") == L.bar_boxes(CMP, "2026tuis_qm1")
    assert L.spec_from(s.as_dict()) == s and not L.is_cmp2026(L.COMPOSITES["cmp2026_red_left_full"])
    models = tmp_path / "models"
    models.mkdir()
    (models / "robot_pose_cmp2026.pt").write_text("x")
    monkeypatch.setattr(detect, "DEFAULT_WEIGHTS", models / "robot_pose.pt")
    monkeypatch.delenv(detect.LAYOUT_WEIGHTS_ENV, raising=False)
    for b in (s.as_dict(), RED_LEFT, L.COMPOSITES["cmp2026_red_left_full"].as_dict()):
        _match(monkeypatch, tmp_path, b)
        assert detect.weights_for("m").name == "robot_pose_cmp2026.pt"


def _queue(tmp_path, matches):
    from frc_vision_scout import season_queue as SQ

    (tmp_path / "queue.json").write_text(json.dumps({"events": []}))
    q = SQ.Queue(tmp_path)
    q.ev = {"event": "2026mosl"}
    q.matches, q.left_out, q.ok, q.log = lambda ev: list(matches), lambda m: False, lambda m, *s: False, lambda *a: None
    for m, (b, weights) in matches.items():
        d = q.out / m
        d.mkdir(parents=True, exist_ok=True)
        (d / "match.json").write_text(json.dumps({"broadcast": b}))
        (d / "status.json").write_text(json.dumps({"info": {"detector": {"weights": weights}} if weights else {}}))
    return SQ, q


def test_new_code_may_not_change_how_a_running_event_is_read(monkeypatch, tmp_path):
    left = L.COMPOSITES["cmp2026_red_left"].as_dict()
    SQ, q = _queue(tmp_path, {"2026mosl_qm1": (left, "/x/robot_pose_cmp2026.pt"), "2026mosl_qm2": (left, None)})
    q.same_screen()
    q.same_screen()
    assert set(q.state["screens"]["2026mosl"].values()) == {"cmp2026_red_left"} and not (tmp_path / "PAUSE").exists()
    monkeypatch.setitem(L.COMPOSITES, "cmp2026_red_left", L.COMPOSITES["large_full_top"])            # code that does not know this screen
    with pytest.raises(SQ.Yield):
        q.same_screen()
    assert "2026mosl" in (tmp_path / "PAUSE").read_text()


def test_an_event_begun_before_the_note_is_judged_by_its_detections(tmp_path):
    left = L.COMPOSITES["cmp2026_red_left"].as_dict()
    SQ, q = _queue(tmp_path, {"2026mosl_qm1": (left, "/x/robot_pose.pt")})          # detected by code that took it for no known screen
    with pytest.raises(SQ.Yield):
        q.same_screen()
    q.ev = {"event": "2026mosl", "run": "2026mosl-2", "env": {"FRC_DETECT_LAYOUT_WEIGHTS": "off"}}      # one detector for all, on purpose
    q.same_screen()


def test_an_entrys_side_place_goes_into_either_order(tmp_path):
    left, there = L.COMPOSITES["cmp2026_red_left"].as_dict(), {"rows": [752, 1080], "centre": 1070, "swap": True}
    SQ, q = _queue(tmp_path, {"2026mosl_qm1": (left, None), "2026mosl_qm2": (RED_LEFT, None), "2026mosl_qm3": (USUAL, None)})
    q.side_places({"event": "2026mosl", "side_place": there})
    got = [json.loads((q.out / f"2026mosl_qm{i}" / "match.json").read_text())["broadcast"].get("side_place") for i in (1, 2, 3)]
    assert got == [there, RED_LEFT["side_place"], there]
