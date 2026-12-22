"""The two side views of the Houston and California layout "cmp2026" (experiment 97). No video is read.
Run: python -m pytest tests (or the repository's no-pytest runner)."""
import json

import numpy as np
import pandas as pd

from frc_vision_scout import layout as L, side_views as SV, views as V
from frc_vision_scout.view_tags import object_points

CMP = L.COMPOSITES["cmp2026"]


def _noise():
    return np.random.default_rng(97).integers(0, 255, (1080, 1920, 3), np.uint8)


# ---------------------------------------------------------------------------- the picture of the side views
def test_side_views_are_not_covered_by_the_pasted_bar():
    f = _noise()
    plain, side = L.normalise(f, CMP), L.normalise(f, CMP, side_views=True)
    assert np.array_equal(side[704:], f[704:])            # as broadcast
    assert np.array_equal(side[:704], plain[:704])        # the field window and the rest: the same
    assert not np.array_equal(plain[704:], f[704:])       # the fault: ten bar pieces lie on the views


def test_other_layouts_do_not_change():
    f = _noise()
    assert L.normalise(f, L.STANDARD, side_views=True) is f
    specs = [L.COMPOSITES["cmp2026_full"], L.COMPOSITES["large_full_top"]]
    specs += [L.Spec(field_y0=y, bar=b, bar_swap=s, end_views=y == 0) for y in (0, 250) for b in L.BAR_STYLES for s in (False, True)]
    for s in specs:
        assert np.array_equal(L.normalise(f, s), L.normalise(f, s, side_views=True)), s


def _with_banner(box, n=12):
    """Noisy frames with stone between the views and a dark text box drawn over them."""
    x0, y0, x1, y1 = box
    out = []
    for k in range(n):
        f = np.random.default_rng(k).integers(60, 255, (1080, 1920, 3), np.uint8)
        f[y0:y1, x0:x1] = 18
        f[y0 + 12:y1 - 12, x0 + 40:x0 + 200] = 240      # text
        out.append(f)
    return out


def test_banner_is_measured_in_each_match():
    for box in ((510, 982, 1410, 1057), (623, 1012, 1297, 1064), (398, 1012, 1521, 1064)):   # Houston, Central Valley, Pinnacles
        got = L.side_views_banner(_with_banner(box))
        assert np.abs(np.subtract(got, box)).max() <= 5, (box, got)
        c = L.SIDE_VIEW_BANNER                          # used when nothing is found: covers every known one
        assert c[0] <= box[0] and c[1] <= box[1] and c[2] >= box[2] and c[3] >= box[3]
    assert L.side_views_banner([_noise()] * 8) is None and L.side_views_banner([]) is None


# ---------------------------------------------------------------------------- cameras
def _camera(view, at, look):
    """A camera with the known lens at `at`, looking at field point `look`."""
    x0, y0 = SV.RECTS[view][:2]
    z = np.subtract(look, at) / np.linalg.norm(np.subtract(look, at))
    x = np.cross(z, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    R = np.array([x, np.cross(z, x), z])
    K = [[SV.FOCAL, 0, SV.HALF[view] - x0], [0, SV.FOCAL, SV.CENTRE_ROW - y0], [0, 0, 1.0]]
    import cv2

    return {"ok": True, "K": K, "dist": [SV.K1, SV.K2, 0, 0, 0], "rvec": cv2.Rodrigues(R)[0].ravel().tolist(),
            "tvec": (-R @ np.array(at, float)).tolist(), "rect": list(SV.RECTS[view])}


BLUE = ("blue", (0.7, -0.2, 0.57), (4.6, 3.6, 1.0))      # as the cameras stand at Half Moon Bay
HUB = (18, 25, 26, 27)


def _tags(cam, tags=HUB, noise=0.0, seed=0):
    from frc_vision_scout.identity_endview import project

    r = np.random.default_rng(seed)
    return {t: project(cam, object_points(t))[0] + r.normal(0, noise, (4, 2)) for t in tags}


def test_known_lens_places_a_camera_from_hub_tags():
    c = SV.solve(_tags(_camera(*BLUE), noise=0.3), "blue")
    assert c["ok"] and c["method"] == "known_lens" and c["dist_ok"], c
    assert np.linalg.norm(np.subtract(c["camera_xyz_m"], BLUE[1])) < 0.12, c["camera_xyz_m"]


def test_a_misread_tag_is_left_out_and_nonsense_is_refused():
    q = _tags(_camera(*BLUE), noise=0.2)
    q[27] = q[27] + 40
    c = SV.solve(q, "blue")
    assert c["ok"] and c["tag_left_out"] == 27
    q[26] = q[26] - 60
    assert not SV.solve(q, "blue")["ok"]
    assert not SV.solve({18: q[18]}, "blue")["ok"]


def _moving():
    """Tag reads of a match whose blue camera turns at frame 1000 and is out of sight of tags for a while."""
    a, b = _camera(*BLUE), _camera("blue", BLUE[1], (4.6, 3.2, 1.0))
    r = [(f, _tags(a, noise=0.2, seed=f)) for f in range(0, 1000, 45)] + [(1010, {})]
    return a, b, r + [(f, _tags(b, noise=0.2, seed=f)) for f in range(1100, 2000, 45)]


def test_a_moved_view_gets_a_camera_of_its_own_and_nothing_counts_in_between():
    a, b, reads = _moving()
    cams = SV.place({"blue": reads, "red": []})
    assert set(cams) == {"blue", "blue2", "red"} and not cams["red"]["ok"]
    assert (cams["blue"]["f1"], cams["blue2"]["f0"]) == (990, 1100)
    n = SV.names_at([500, 990, 991, 1050, 1099, 1100, 1500, 1500], ["blue"] * 7 + ["red"], cams)
    assert n.tolist() == ["blue", "blue", "", "", "", "blue2", "blue2", ""]
    for name, true in (("blue", a), ("blue2", b)):
        want = _tags(true)[25]
        from frc_vision_scout.identity_endview import project
        assert np.abs(project(cams[name], object_points(25))[0] - want).max() < 1.0


def test_crowd_boxes_are_dropped_and_robots_kept():
    from frc_vision_scout.identity_endview import project

    c = {**_camera(*BLUE), "f0": 0, "f1": 100}
    x0, y0 = SV.RECTS["blue"][:2]
    u, v = project(c, np.array([[3.0, 3.0, 0.10]]))[0][0] + [x0, y0]
    r = float(np.hypot(3.0 - 0.7, 3.2))
    w = SV.FOCAL * SV.ROBOT_W_M / r

    def box(cu, cv, w):
        return dict(x0=cu - w / 2, x1=cu + w / 2, y0=cv - w, y1=cv + 10, bx=cu, by=cv)

    rows = [box(u, v, w), box(u, v, 0.4 * w), box(u, v, 2 * w), box(u, 900.0, w)]   # robot, too small, too wide, crowd
    d = pd.DataFrame([dict(frame=50, view="blue", **b) for b in rows] + [dict(frame=150, view="blue", **rows[0])])
    keep, name = SV.sift(d, {"blue": c})
    assert keep.tolist() == [True, False, False, False, False] and name.tolist() == ["blue"] * 4 + [""]


def test_switch_and_layouts(monkeypatch, tmp_path):
    from frc_vision_scout import config

    monkeypatch.setattr(config, "OUT_DIR", tmp_path)
    for m, s in (("cmp", CMP), ("full", L.COMPOSITES["cmp2026_full"]), ("top", L.COMPOSITES["large_full_top"])):
        (tmp_path / m).mkdir()
        (tmp_path / m / "match.json").write_text(json.dumps({"broadcast": s.as_dict()}))
    monkeypatch.delenv(SV.ENV, raising=False)
    assert L.has_end_views("cmp") and not L.has_end_views("full") and not L.has_end_views("top") and L.has_end_views("split")
    (tmp_path / "cmp" / "view_cameras.json").write_text(json.dumps({"cameras": {"blue": {}, "blue2": {}, "red": {}}}))
    assert set(V.match_views("cmp")["views"]) == {"blue", "blue2", "red"} and V.match_views("full") is None
    assert "side_views" not in V.match_views("split")
    from frc_vision_scout.identity_endview import VIEWS, geometry
    assert geometry("split")["views"] is VIEWS and geometry("cmp")["side"]
    monkeypatch.setenv(SV.ENV, "off")
    assert not L.has_end_views("cmp") and V.match_views("cmp") is None
