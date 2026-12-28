"""Tests for the 2026 Championship (Houston) support of experiment 48: the "cmp2026" composite layout (small score bar
at the top, blue on the left, field window rows 160-699), its recognition by the batch precheck, and a camera on the
other long side of the field (y < the field centre) in the calibration search, the robots check, the detector band and
the tracker's hub constraint. Cameras on the usual side must give exactly what they gave before. No video is read.
Run: python -m pytest tests (or the repository's no-pytest runner)."""
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from frc_vision_scout import batch, detect, field, field_landmarks as FL, layout as L, overlay as O, track
from frc_vision_scout.field import FIELD_LENGTH as FL_LEN, FIELD_WIDTH as W

CMP = L.COMPOSITES["cmp2026"]


# ---------------------------------------------------------------------------- layout
def test_small_top_is_the_small_bar_moved_up():
    for k, (x0, y0, x1, y1) in L.CANON.items():
        assert L.SOURCE["small_top"][k] == (x0, y0 - 900, x1, y1 - 900), k
        a, b = L.SMALL_TOP_ROWS
        assert a <= y0 - 900 < y1 - 900 <= b, k
    assert set(L.SOURCE["small_top"]) == set(L.CANON)


def test_composite_spec_round_trips_and_validates():
    assert L.spec_from(CMP.as_dict()) == CMP
    assert (CMP.field_y0, CMP.bar, CMP.bar_swap, CMP.end_views) == (160, "small_top", True, False)
    assert not CMP.standard


def test_precheck_bar_candidates_unchanged():
    # the reference-window search tries the three bars of experiment 35 only (its evidence keys are unchanged)
    c = L.bar_candidates(250, end_views=False)
    assert [(s.bar, s.bar_swap) for s in c] == [(b, s) for b in ("small", "large", "large_top") for s in (False, True)]


def _rows_frame():
    f = np.zeros((1080, 1920, 3), np.uint8)
    f[:] = (np.arange(1080) % 251).astype(np.uint8)[:, None, None]
    return f


def test_composite_window_and_blackout():
    f = _rows_frame()
    out = L.normalise(f, CMP)
    a, b = L.SMALL_TOP_ROWS
    assert out[:b - 160].max() == 0                      # bar rows inside the window are black
    assert np.array_equal(out[b - 160:540], f[b:700])    # the rest of the window is source rows 168-699
    assert np.array_equal(f, _rows_frame())


def _cmp_frame(blue_left=True, strip=True):
    """A frame with the small bar's colour patches (and coloured fuel boxes) painted where the 2026 Championship draws
    them: 900 rows up, blue on the left; and the sandstone strip above the side views."""
    geo = L.SOURCE["small_top"]
    if blue_left:
        geo = L._swapped(geo)
    f = np.zeros((1080, 1920, 3), np.uint8)
    col = {"timer_bg": (255, 255, 255), "red_bg": (30, 30, 230), "blue_bg": (220, 100, 20),
           "red_fuel": (0, 0, 200), "blue_fuel": (200, 0, 0)}
    for k, c in col.items():
        x0, y0, x1, y1 = geo[k]
        f[y0:y1, x0:x1] = c
    if strip:
        f[703:752] = (110, 160, 200)
    return f


def test_composite_bar_lands_where_the_reader_looks():
    out = L.normalise(_cmp_frame(), CMP)
    assert O.bar_visible(out)
    x0, y0, x1, y1 = L.CANON["red_fuel"]
    assert (out[y0:y1, x0:x1] == (0, 0, 200)).all()     # canonical red counter <- the right-hand (red) box
    x0, y0, x1, y1 = L.CANON["blue_fuel"]
    assert (out[y0:y1, x0:x1] == (200, 0, 0)).all()
    # the red score patch is where the source draws it on the right (red on the right of the timer)
    rx = L._swapped(L.SOURCE["small_top"])["red_bg"][0]
    assert rx > L.CANON["timer"][0]


def test_precheck_recognises_the_composite_without_a_reference(monkeypatch):
    monkeypatch.setattr(batch, "event_roots", lambda ek: [])
    spec, ev = batch.recognise_layout("2026arc_qm3", [_cmp_frame() for _ in range(4)], split_ok=False)
    assert spec == CMP, ev
    assert ev["composites"]["cmp2026"] == 1.0 and ev["chosen"] == CMP.as_dict()
    assert "no calibrated match" in ev["window_search_reason"] and "reason" not in ev


def test_composite_without_side_views(monkeypatch):
    """One match of 2026cahal: the same bar and field window, the camera's picture where the side views would be."""
    from frc_vision_scout import views

    monkeypatch.setattr(batch, "event_roots", lambda ek: [])
    full = L.COMPOSITES["cmp2026_full"]
    spec, ev = batch.recognise_layout("2026cahal_qm40", [_cmp_frame(strip=False)] * 4, split_ok=False)
    assert spec == full != CMP and L.spec_from(full.as_dict()) == full, ev
    assert "side_views" not in CMP.as_dict()             # what earlier matches carry in match.json is unchanged
    assert views.layout_views(CMP) is not None and views.layout_views(full) is None
    f = _cmp_frame()
    assert np.array_equal(L.normalise(f, CMP), L.normalise(f, full))


def test_large_bar_at_full_size_at_the_top(monkeypatch):
    """2026nccab: the large bar moved up unchanged, red on the left, one camera below it."""
    monkeypatch.setattr(batch, "event_roots", lambda ek: [])
    S = L.COMPOSITES["large_full_top"]
    geo = L.SOURCE["large_full_top"]
    for k, (x0, y0, x1, y1) in L.LARGE.items():
        assert k == "shift" or geo[k] == (x0, y0 - 825, x1, y1 - 825), k
        assert geo[k][1] >= 0 and geo[k][3] <= L.LARGE_FULL_TOP_ROWS[1], k
    f = np.zeros((1080, 1920, 3), np.uint8)
    f[256:] = 90
    for k, c in {"timer_bg": (255, 255, 255), "red_bg": (30, 30, 230), "blue_bg": (220, 100, 20)}.items():
        x0, y0, x1, y1 = geo[k]
        f[y0:y1, x0:x1] = c
    spec, ev = batch.recognise_layout("2026nccab_qm1", [f] * 4, split_ok=False)
    assert spec == S and ev["composites"]["cmp2026"] == 0.0, ev
    out = L.normalise(f, S)
    assert O.bar_visible(out) and out[:540].min() == 90  # the field window starts right below the bar
    # the same bar at the bottom of the frame is another layout
    assert batch.recognise_layout("2026nccab_qm1", [np.roll(f, 825, 0)] * 4, split_ok=False)[0] is None


def test_large_full_top_shift_box_is_read(monkeypatch):
    """Real crops (x 840-1079, y 72-171) of 2026nccab_qm5: the shift number and countdown are read with room to spare; with the
    large bar's own rectangle moved up most of them were not."""
    crops = cv2.imread(str(Path(__file__).parent / "nccab_shift_box.png")).reshape(5, 100, 240, 3)
    want = [(1, 6, 5), (2, 6, 19), (3, 6, 23), (5, 6, 14), (6, 6, 2)]
    (x0, y0, x1, y1), mode, kind = O.REGIONS["shift"]
    clf = O.GlyphClassifier()

    def read(c):
        f = np.zeros((1080, 1920, 3), np.uint8)
        f[72:172, 840:1080] = c
        s, d = clf.read(L.normalise(f, L.COMPOSITES["large_full_top"])[y0:y1, x0:x1], mode, kind)
        return O.parse(kind, s), d
    got = [read(c) for c in crops]
    assert [g[0] for g in got] == want and max(g[1] for g in got) < 0.26, got
    x, y, x2, y2 = L.LARGE["shift"]
    monkeypatch.setitem(L.SOURCE["large_full_top"], "shift", (x, y - 825, x2, y2 - 825))
    assert sum(read(c)[0] is None for c in crops) >= 3


@pytest.mark.parametrize("quick", [True, False])
def test_shift_with_a_square_colon_is_read(monkeypatch, quick):
    """Real crops (x 840-1079, y 72-171): Michigan's Aptiv (qm19, qm31, qm2) and Vermont (qm50 twice) draw the bar a fraction of a pixel lower, and
    only the ":" is over the limit. The digits keep theirs: a text whose digit or "/" is refused stays unread."""
    if not quick:
        monkeypatch.setenv("FRC_OVERLAY_FAST", "0")
    crops = cv2.imread(str(Path(__file__).parent / "aptiv_vermont_shift_box.png")).reshape(5, 100, 240, 3)
    want = [(2, 6, 21), (3, 6, 15), (4, 6, 17), (2, 6, 6), (5, 6, 21)]
    S = L.COMPOSITES["large_full_top"]
    (x0, y0, x1, y1), mode, kind = O.REGIONS["shift"]
    clf, geo = O.GlyphClassifier(), L.source_geometry(S)

    def frame(c):
        f = np.zeros((1080, 1920, 3), np.uint8)
        for k, col in {"timer_bg": (255, 255, 255), "red_bg": (30, 30, 230), "blue_bg": (220, 100, 20)}.items():
            a, b, c2, d = geo[k]
            f[b:d, a:c2] = col
        f[72:172, 840:1080] = c
        a, b, c2, d = geo["timer_bg"]
        f[b:d, a:c2] = 255
        return L.normalise(f, S)
    for c, w in zip(crops, want):
        n = frame(c)
        assert clf.read(n[y0:y1, x0:x1], mode, kind)[0] is None       # the ":" alone is refused
        r = O.read_frame_values(n, clf)
        assert r["bar"] and (r["shift_num"], r["shift_total"], r["shift_timer_s"]) == w
        bad = c.copy()
        bad[30:42, 20:52] = 255                                       # a hole in the shift's number
        assert np.isnan(O.read_frame_values(frame(bad), clf)["shift_num"])


def test_other_layouts_keep_their_shift_box():
    assert L.CANON["shift"] == (906, 1035, 1017, 1063) and L.LARGE["shift"] == (855, 920, 1064, 967)
    assert L.SOURCE["large"]["shift"] == L.LARGE["shift"] and L.SOURCE["large_top"]["shift"] == (855, 54, 1064, 80)
    assert L.SOURCE["small_top"]["shift"] == (906, 135, 1017, 163)


def test_full_size_bar_is_not_taken_for_the_half_height_one(monkeypatch):
    """With a calibrated match of the event the window search runs, and the half-height bar shows on the full-size one."""
    S = L.COMPOSITES["large_full_top"]
    half = L.Spec(field_y0=255, bar="large_top", end_views=False)
    monkeypatch.setattr(batch, "recognise_window_layout", lambda m, raw, split: (half, {"chosen": half.as_dict()}))

    def frame(bar, whole):
        f = np.zeros((1080, 1920, 3), np.uint8)
        if whole:                                        # the real bar's coloured fields, rows 75-254
            f[75:255, 606:846], f[75:255, 846:1072], f[75:255, 1072:1312] = (30, 30, 230), (255, 255, 255), (220, 100, 20)
        else:
            for k, c in {"timer_bg": (255, 255, 255), "red_bg": (30, 30, 230), "blue_bg": (220, 100, 20)}.items():
                x0, y0, x1, y1 = L.SOURCE[bar][k]
                f[y0:y1, x0:x1] = c
        return f
    full = frame("large_full_top", True)
    assert O.bar_visible(L.normalise(full, half)) and O.bar_visible(L.normalise(full, S))      # both show: the trap
    assert batch.recognise_layout("2026nccab_qm1", [full] * 3, split_ok=False)[0] == S
    assert batch.recognise_layout("2026onosh_sf5m1", [frame("large_top", False)] * 3, split_ok=False)[0] == half


def test_precheck_composite_needs_its_bar(monkeypatch):
    monkeypatch.setattr(batch, "event_roots", lambda ek: [])
    blank = [np.zeros((1080, 1920, 3), np.uint8)] * 3
    spec, ev = batch.recognise_layout("2026arc_qm3", blank, split_ok=False)
    assert spec is None and ev["composites"]["cmp2026"] == 0.0 and "no calibrated match" in ev["reason"]
    # red on the left (St. Louis, Turkey): the same screen under a name of its own, told apart by the strip above the side views as Houston's
    spec, ev = batch.recognise_layout("2026arc_qm3", [_cmp_frame(blue_left=False)] * 3, split_ok=False)
    assert spec == L.COMPOSITES[ev["composites"]["chosen"]] and ev["composites"]["cmp2026"] == 0.0 and not spec.bar_swap and L.is_composite(spec)
    monkeypatch.setattr(L, "side_views_shown", lambda f: True)
    assert batch.recognise_layout("2026arc_qm3", [_cmp_frame(blue_left=False)] * 3, split_ok=False)[0] == L.COMPOSITES["cmp2026_red_left"]
    monkeypatch.setattr(L, "side_views_shown", lambda f: False)
    assert batch.recognise_layout("2026arc_qm3", [_cmp_frame(blue_left=False)] * 3, split_ok=False)[0] == L.COMPOSITES["cmp2026_red_left_full"]
    # a split frame is never sent to the composites
    spec, ev = batch.recognise_layout("2026arc_qm3", [_cmp_frame()] * 3, split_ok=True)
    assert spec is None and "composites" not in ev


# ---------------------------------------------------------------------------- camera on the other side
def camera(y, z=4.0, f=1200.0):
    cam = field._look_at_camera([field.G.CENTER_X, y, z], [field.G.CENTER_X, field.G.CENTER_Y, 0.3], f)
    cam.k = field.RECTILINEAR_K.copy()
    return cam


def test_camera_side_and_lines():
    near, other = camera(W + 5.0), camera(-5.0)
    assert FL.camera_side(near) == 1 and FL.camera_side(other) == -1
    assert FL.auto_lines(near) is FL.AUTO_LINES
    lo = FL.auto_lines(other)
    assert list(lo) == ["far_rail_top", "near_rail_top", "near_floor", "center_line"]
    assert lo["near_floor"] == FL.AUTO_LINES["far_floor"] and set(lo) <= set(FL.AUTO_SIGMA)


def _robot_dets(cam, mirror):
    """Robots all over the field (bumper height), red starting at the red end; mirror=True reflects every point
    across the long centre line (y -> W - y)."""
    gx, gy = np.meshgrid(np.arange(0.6, FL_LEN - 0.6 + 1e-9, 0.25), np.arange(0.9, W - 0.4 + 1e-9, 0.25))
    P = np.repeat(np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, 0.10)], 15, axis=0)
    start = np.array([[FL_LEN - 2.0, 2.0, 0.10]] * 40 + [[2.0, 6.0, 0.10]] * 40)
    pts = np.vstack([start, P])
    if mirror:
        pts[:, 1] = W - pts[:, 1]
    red = np.r_[np.ones(40, bool), np.zeros(40, bool), pts[80:, 0] > FL_LEN / 2]
    frame = np.r_[np.arange(80) % 60, 200 + np.arange(len(P)) // 6]
    return cam.project(pts), np.full(len(pts), 0.9), red, frame


def test_robot_check_mirrors_for_the_other_side():
    near, other = camera(W + 6.0, z=5.0), camera(-6.0, z=5.0)
    pn, nn = field.check_robots_on_field(near, *_robot_dets(near, mirror=False))
    po, no = field.check_robots_on_field(other, *_robot_dets(other, mirror=True))
    assert pn == [] and po == [], (pn, po)
    assert nn["wall_share"] == no["wall_share"] == 0.0 and "camera_side" in no and "camera_side" not in nn
    assert abs(nn["span_y_m"] - no["span_y_m"]) < 0.05
    # robots hugging the guardrail away from the other-side camera (y near W) are refused, as y near 0 is for the
    # usual side
    uv, conf, red, frame = _robot_dets(other, mirror=True)
    far = np.c_[np.linspace(1, FL_LEN - 1, 400), np.full(400, W - 0.1), np.full(400, 0.10)]
    far = np.repeat(far, 15, axis=0)
    uv2 = np.vstack([uv, other.project(far)])
    probs, num = field.check_robots_on_field(other, uv2, np.full(len(uv2), 0.9), np.r_[red, np.zeros(len(far), bool)],
                                             np.r_[frame, np.full(len(far), 5000)])
    assert num["wall_share"] > 0.02 and any("onto or beyond a wall" in p for p in probs)


class _Cal:
    def __init__(self, cam):
        self.camera = cam

    def field_to_image(self, xyz):
        return self.camera.project(np.asarray(xyz, float))


def test_detect_band_uses_the_far_guardrail_of_the_camera():
    near, other = camera(W + 6.0, z=5.0), camera(-6.0, z=5.0)
    bn, bo = detect.band_from_calibration(_Cal(near)), detect.band_from_calibration(_Cal(other))
    assert bn is not None and bo is not None
    assert bn == bo   # mirror-image cameras see the mirror-image field: the same rows
    # the old rule (far edge y = 0) on the other-side camera would start the band below the far edge
    far_edge = other.project(np.c_[np.linspace(0, FL_LEN, 50), np.full(50, W), np.full(50, 0.8)])
    assert bo[0] <= np.nanmin(far_edge[:, 1])


def test_hub_constraint_pushes_to_the_far_side_of_the_camera():
    from frc_vision_scout.field_geometry import HUB_BLUE, HUB_SIZE

    half = HUB_SIZE / 2 + track.HUB_MARGIN
    frames = np.arange(3)

    def run(y, cam_y):
        XS, USED = {}, {}
        for i, s in enumerate(track.SLOTS):
            p = np.zeros((3, 4))
            p[:, 0], p[:, 1] = 1.0 + 2.5 * i, 0.6   # well apart, outside the hubs
            XS[s], USED[s] = p, np.ones(3, bool)
        XS["R1"][:, :2] = [HUB_BLUE[0], y]          # a coasted point inside the blue hub's grown footprint
        USED["R1"][:] = False
        return track.constraint_pseudo(frames, XS, USED, np.array([8.27, cam_y]))["R1"][0][0]

    # just inside the y- edge: the usual-side camera moves it out there (its far side) ...
    p = run(HUB_BLUE[1] - half + 0.1, W + 20.0)
    assert abs(p[1] - (HUB_BLUE[1] - half - 0.02)) < 1e-9 and p[0] == HUB_BLUE[0]
    # ... the other-side camera never uses the y- edge (its near side): an x edge is nearer than y+
    p = run(HUB_BLUE[1] - half + 0.1, -5.0)
    assert abs(abs(p[0] - HUB_BLUE[0]) - (half + 0.02)) < 1e-9
    # just inside the y+ edge: the other-side camera moves it out there (its far side), the usual one does not
    p = run(HUB_BLUE[1] + half - 0.1, -5.0)
    assert abs(p[1] - (HUB_BLUE[1] + half + 0.02)) < 1e-9 and p[0] == HUB_BLUE[0]
    p = run(HUB_BLUE[1] + half - 0.1, W + 20.0)
    assert abs(abs(p[0] - HUB_BLUE[0]) - (half + 0.02)) < 1e-9


def test_position_search_mirrors_the_grid(monkeypatch):
    seen = []

    class P:
        def __init__(self, pts, lines, prior, pin):
            seen.append(pin["center"])
            self.P, self.Puv = np.zeros((0, 3)), np.zeros((0, 2))

        def solve(self, c0):
            raise RuntimeError("stop")   # only the grid's camera centres are under test

    monkeypatch.setattr(FL, "SEARCH_Y", (9.0, 11.0, 1.0))
    monkeypatch.setattr(FL, "SEARCH_Z", (2.0, 2.5, 0.75))
    monkeypatch.setattr(field, "_Problem", P)
    assert FL.position_search({}, [], 8.0, side=1) == []
    assert FL.position_search({}, [], 8.0, side=-1) == []
    ys = [c[1] for c in seen]
    assert ys == [9.0, 10.0, W - 9.0, W - 10.0]


def test_composite_matches_allow_a_wider_pixel_aspect(monkeypatch):
    cam = camera(-5.0, z=3.5, f=1300.0)
    cam.fy = cam.fx * 1.036
    probs, num = field.check_camera(cam)
    assert any("not square" in p for p in probs)
    probs2, _ = field.check_camera(cam, limits=field.COMPOSITE_LIMITS)
    assert not any("not square" in p for p in probs2)
    monkeypatch.setattr(L, "match_spec", lambda m: CMP)
    assert field.composite_camera_limits("2026cur_qm5") == {"abs_log_aspect": 0.06}
    monkeypatch.setattr(L, "match_spec", lambda m: L.STANDARD)
    assert field.composite_camera_limits("2026onbar_qm1") is None
    monkeypatch.setattr(L, "match_spec", lambda m: L.spec_from({"field_y0": 250, "bar": "large"}))
    assert field.composite_camera_limits("2026onosh_qm17") is None


def test_nofold_prior_acts_only_on_a_folding_lens():
    folding = np.array([0.004, 1.133, -2.077])          # 2026dal_f1m1's refused first fit: turns back at 44 deg
    good = np.array([-0.135, 0.112, -0.067])             # 2026arc_qm3: a barrel lens that keeps rising
    pr = field.AUTO_PRIOR_RECT_NOFOLD
    prob = field._Problem([], [], pr, dict(center=[8.3, -5.0, 3.6], log_aspect=0.0, cx=960.0, cy=270.0))

    def fold_res(k):
        x = np.r_[np.zeros(3), np.log(1200.0), k]       # free keys: rvec, log_fx, k
        return prob._prior_res(x)[-len(field.FOLD_PRIOR_T):]

    assert list(prob.free_keys) == ["rvec", "log_fx", "k"]
    assert np.all(fold_res(good) == 0.0)
    assert np.any(fold_res(folding) < -10)
    assert field._prior_len(pr, prob.free_keys) == len(field.RECT_PRIOR_T) + len(field.FOLD_PRIOR_T)
    assert field._prior_len(field.AUTO_PRIOR_RECT, prob.free_keys) == len(field.RECT_PRIOR_T)
    assert field.FIT_PRIORS["rectilinear"] is field.AUTO_PRIOR_RECT


def test_batch_retries_a_refused_first_fit_without_fold_only_for_composites(monkeypatch, tmp_path):
    import contextlib
    from frc_vision_scout import config as cfg
    calls = []

    def fake_build(m, trusted=None, trusted_source=None, fit_prior="rectilinear", compared=()):
        calls.append(fit_prior)

    def refuse(m):
        raise field.CalibrationRefused("refused for the test")

    monkeypatch.setattr(FL, "build_auto", fake_build)
    monkeypatch.setattr(field, "run", refuse)
    monkeypatch.setattr(batch, "match_log", lambda m, what: contextlib.nullcontext())
    monkeypatch.setattr(cfg, "out_dir", lambda m: tmp_path)
    monkeypatch.setattr(L, "match_spec", lambda m: L.STANDARD)
    r = batch.task_autocal("2026onham_qm1")
    assert calls == ["rectilinear"]
    assert r["stages"]["calibration"]["status"] == "needs_calibration"
    calls.clear()
    monkeypatch.setattr(L, "match_spec", lambda m: CMP)
    r = batch.task_autocal("2026dal_f1m1")
    assert calls == ["rectilinear", "rectilinear_nofold"]
    assert [a["fit"] for a in r["stages"]["calibration"]["attempts"]] == [
        "first fit (camera position search)", batch.NOFOLD_TRY]


def test_a_fit_stopped_before_its_checks_is_no_hand_fit(monkeypatch, tmp_path):
    """calibration.json is there before the batch's record of it (it looks at the video in between): without any record it would count as a hand fit, trusted
    and copied to other matches"""
    import contextlib
    from frc_vision_scout import config as cfg, layout_change

    m = "2026onham_qm1"
    od = tmp_path / m
    od.mkdir()

    def fitted(_m):
        c = {"camera": {"camera_position_m": [8.0, -9.0, 4.0], "fx": 1500.0}, "fit_summary": {"all": {}}}
        (od / "calibration.json").write_text(json.dumps(c))
        return c

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path)
    monkeypatch.setattr(batch, "OUT_DIR", tmp_path)
    monkeypatch.setattr(FL, "build_auto", lambda *a, **k: None)
    monkeypatch.setattr(field, "run", fitted)
    monkeypatch.setattr(batch, "match_log", lambda m, what: contextlib.nullcontext())
    monkeypatch.setattr(layout_change, "look", lambda m: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        batch.task_autocal(m)
    assert batch.calibration_meta(m)["trusted"] is False
    monkeypatch.setattr(field, "run", lambda m: (_ for _ in ()).throw(field.CalibrationRefused("refused for the test")))
    (od / "calibration.json").unlink()
    batch.task_autocal(m)
    assert not (od / "calibration_batch.json").exists()          # a hand fit made afterwards is one


def test_composite_playoff_bar_without_team_numbers_is_not_a_disagreement(monkeypatch):
    from frc_vision_scout import config as cfg
    given = {"red": [1114, 27, 4096], "blue": [7407, 5940, 9470]}
    monkeypatch.setattr(cfg, "load_match_info", lambda m: {"teams": given})
    empty = {"red": [None] * 3, "blue": [None] * 3}
    monkeypatch.setattr(L, "match_spec", lambda m: CMP)
    s = {"teams": dict(empty)}
    O.apply_match_teams("2026arc_f1m1", s, verbose=False)
    assert "DISAGREES" not in s["teams_check"] and s["teams"] == given
    s = {"teams": {"red": [1114, None, None], "blue": [None] * 3}}
    O.apply_match_teams("2026arc_f1m1", s, verbose=False)
    assert "DISAGREES" in s["teams_check"]
    monkeypatch.setattr(L, "match_spec", lambda m: L.STANDARD)
    s = {"teams": dict(empty)}
    O.apply_match_teams("2026onham_f1m1", s, verbose=False)
    assert "DISAGREES" in s["teams_check"]
