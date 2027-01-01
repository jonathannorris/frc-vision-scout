"""The split layout with its large bar along the top of the frame (2026onosh qm52-qm56 and playoffs, experiment 104): the
two alliance views are used, as broadcast. No video is read. Run: python -m pytest tests"""
import json

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import identity_endview as EV
from frc_vision_scout import layout as L
from frc_vision_scout import views as V

TOP = L.Spec(bar="large_top")
SWAP = L.Spec(bar="large_top", bar_swap=True)
VIEWS_ABOVE = L.COMPOSITES["large_low_views"]      # 2026chcmp: open as well, but normalise() moves its views (tests/test_layout.py)
CHEZY = L.COMPOSITES["chezy_split"]      # 2026cc, an off-season event: a bar of its own, and open (tests/test_chezy_bar.py)
OTHERS = [L.STANDARD, *(s for s in L.COMPOSITES.values() if s not in (VIEWS_ABOVE, CHEZY)), L.Spec(field_y0=250, end_views=False), L.Spec(bar="large"),
          L.Spec(field_y0=250, bar="large_top", end_views=False), L.Spec(bar="large_top", end_views=False)]


def _frame():
    return np.random.default_rng(104).integers(0, 255, (1080, 1920, 3), np.uint8)


def _match(tmp_path, monkeypatch, spec, m="2026test_qm1"):
    (tmp_path / m).mkdir(exist_ok=True)
    (tmp_path / m / "match.json").write_text(json.dumps({"broadcast": spec.as_dict()}))
    from frc_vision_scout import config as C

    monkeypatch.setattr(C, "OUT_DIR", tmp_path)
    return m


@pytest.mark.parametrize("spec", [TOP, SWAP])
def test_views_stay_as_broadcast_and_the_rest_is_unchanged(spec):
    f = _frame()
    plain, seen = L.normalise(f, spec), L.normalise(f, spec, side_views=True)
    assert np.array_equal(seen[540:], f[540:])          # nothing pasted over the views
    assert np.array_equal(seen[:540], plain[:540])      # the field window: the same, with the bar blacked out
    assert not seen[:150].any()
    x0, y0, x1, y1 = L.CANON["red_fuel"]
    assert not np.array_equal(plain[y0:y1, x0:x1], f[y0:y1, x0:x1])   # the score-bar stage still gets its pasted pieces


def test_only_these_layouts_are_open():
    assert L.open_end_views(TOP) and L.open_end_views(SWAP) and L.open_end_views(VIEWS_ABOVE)
    assert not any(L.open_end_views(s) for s in OTHERS)
    f = _frame()
    for s in OTHERS:
        if s != L.COMPOSITES["cmp2026"]:
            assert np.array_equal(L.normalise(f, s), L.normalise(f, s, side_views=True)), s


def test_the_view_pass_gets_the_split_views_without_masks():
    split, top = V.layout_views(L.STANDARD), V.layout_views(TOP)
    assert top["name"] == split["name"] == "split"      # same cameras as the event's other matches: borrowing, lens, launch counter
    assert {k: top[k] for k in ("views", "band", "pad")} == {k: split[k] for k in ("views", "band", "pad")}
    assert top["masks"] == [] and len(split["masks"]) == 5
    assert V.layout_views(SWAP) == top                  # only the bar's sides are swapped, not the views
    for s in (L.Spec(bar="large"), L.Spec(field_y0=250, end_views=False), L.Spec(field_y0=250, bar="large_top", end_views=False)):
        assert V.layout_views(s) is None


def test_the_band_for_the_detector_is_the_broadcasts():
    f = L.normalise(_frame(), TOP, side_views=True)
    vp = V.ViewPass(None, V.layout_views(TOP), (0, 30), (0, 30), 4)
    band = vp._band(f)
    assert band.shape[0] == 544 and np.array_equal(band[:540], f[540:])
    masked = V.ViewPass(None, V.layout_views(L.STANDARD), (0, 30), (0, 30), 4)._band(f)
    assert not masked[400:500, 500:1400].any()          # the split layout keeps its black boxes


def test_robots_low_in_the_picture_become_observations(tmp_path, monkeypatch):
    """a box whose bumper is where the split layout has its score bar"""
    m = _match(tmp_path, monkeypatch, TOP)
    od = tmp_path / m
    pd.DataFrame([dict(frame=5, view="red", x0=500, y0=900, x1=700, y1=1010, alliance="red", conf=0.9, bx=600, by=1000)],
                 columns=V.COLUMNS).to_csv(od / V.DETECTIONS_FILE, index=False)
    cam = dict(ok=True, rms_px=1.0, K=[[672, 0, 478], [0, 672, 270], [0, 0, 1]], dist=[-0.364, 0.094, 0, 0, 0],
               rvec=[0.4916, 1.9402, -1.8412], tvec=[9.16, 0.7027, 15.6947], camera_xyz_m=[16.07, 8.49, 0.73])
    (od / V.CAMERAS_FILE).write_text(json.dumps({"layout": "split", "views": {}, "cameras": {"red": cam, "blue": {"ok": False}}}))
    log = {}
    assert len(V.observations(m, 0, 10, 0.0, log)) == 1
    _match(tmp_path, monkeypatch, L.STANDARD)
    under_the_bar = V.observations(m, 0, 10, 0.0, {})
    assert under_the_bar is None or not len(under_the_bar)


def test_the_reader_drops_nothing_for_a_bar_that_is_not_there(tmp_path, monkeypatch):
    g = EV.geometry(_match(tmp_path, monkeypatch, TOP))
    assert g["open"] and g["hidden"] == [] and not g["side"] and g["views"] == EV.VIEWS
    g = EV.geometry(_match(tmp_path, monkeypatch, L.STANDARD))
    assert not g["open"] and g["hidden"] == [EV.OVERLAY]
    g = EV.geometry(_match(tmp_path, monkeypatch, L.Spec(bar="large")))
    assert not g["open"] and g["hidden"] == [EV.OVERLAY]


def test_settling_uses_boxes_under_the_place_of_the_bar(monkeypatch):
    seen = {}
    monkeypatch.setattr("frc_vision_scout.view_tags.settle", lambda pose, pts, *a: seen.update(pts) or pose)
    pose = {"red": dict(method="darkened", ok=True)}
    d = pd.DataFrame([dict(frame=1, view="red", x0=500, y0=850, x1=700, y1=1000, bx=600, by=980),
                      dict(frame=2, view="red", x0=100, y0=700, x1=200, y1=800, bx=150, by=790)])
    tr = pd.DataFrame([dict(frame=1, status="detected", x_m=1.0, y_m=1.0)])
    EV.settle_pose(pose, d, tr)
    assert len(seen["red"][0]) == 1
    EV.settle_pose(pose, d, tr, [])
    assert len(seen["red"][0]) == 2


def test_robots_below_the_events_name_are_read(tmp_path, monkeypatch):
    """Chesapeake: a box with the event's name at the top of both views, the stone between them, black under row 875. Only what lies under one of them is left out;
    until 27 Dec 2026 everything below the name was."""
    import types

    m = _match(tmp_path, monkeypatch, L.COMPOSITES["large_low_views"])
    hidden = EV.geometry(m)["hidden"]
    assert hidden[0] == (206, 552, 1714, 609) and len(hidden) == 3
    at = [(100, 580), (300, 580), (440, 725), (1240, 725), (1240, 840)]      # the second is the event's name itself
    det = types.SimpleNamespace(fast=True, _detect_batch_fast=lambda b: [np.array([(x - 40, y - 540 - 25, x + 40, y - 540 + 25, .9, 0, x, y - 540 + 15) for x, y in at], np.float32)] * len(b))
    ev = EV.EndViews(m, 0, 9, det, types.SimpleNamespace(add=lambda *a: None))
    ev.add(0, np.zeros((1080, 1920, 3), np.uint8))
    ev._flush()
    assert [(r["view"], (r["x0"] + r["x1"]) / 2, (r["y0"] + r["y1"]) / 2) for r in ev.rows] == [("red", 100, 580), ("red", 440, 725), ("blue", 1240, 725), ("blue", 1240, 840)]
    seen = {}
    monkeypatch.setattr("frc_vision_scout.view_tags.settle", lambda pose, pts, *a: seen.update(pts) or pose)
    d = pd.DataFrame([dict(frame=k, view="red", x0=400, y0=y - 80, x1=500, y1=y, bx=450, by=y - 10) for k, y in enumerate((590, 760, 875))])
    EV.settle_pose({"red": dict(method="darkened", ok=True)}, d, pd.DataFrame([dict(frame=1, status="detected", x_m=1.0, y_m=1.0)]), hidden)
    assert seen["red"][0].tolist() == [1]                                    # under the name, whole, cut off at the black
