"""Alliance views inside the tracker (track_views.py, FRC_VIEWS_TRACKER; experiment 76)."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import track_views as TV


def _obs(rows):
    o = pd.DataFrame(rows, columns=["frame", "view", "alliance", "fx", "fy", "cxx", "cxy", "cyy", "bx", "by",
                                    "x0", "y0", "x1", "y1", "conf"])
    return o


def _det(rows):
    return pd.DataFrame(rows, columns=["frame", "fx", "fy", "p_red", "conf", "cxx", "cxy", "cyy"])


def test_switches(monkeypatch):
    monkeypatch.delenv(TV.ENV, raising=False)
    monkeypatch.delenv(TV.READS_ENV, raising=False)
    assert TV.enabled() and not TV.reads_enabled()      # on by default since 22 Dec 2026
    monkeypatch.setenv(TV.ENV, "1")
    assert TV.enabled()
    monkeypatch.setenv(TV.ENV, "off")
    assert not TV.enabled()
    monkeypatch.setenv(TV.ENV, "maybe")
    with pytest.raises(ValueError):
        TV.enabled()
    for env, fn in ((TV.BORROW_ENV, TV.borrow_enabled), (TV.STRICT_ENV, TV.strict)):   # unset = on
        monkeypatch.delenv(env, raising=False)
        assert fn()
        monkeypatch.setenv(env, "0")
        assert not fn()
    # bearings (part 3): unset = off in strict mode, on with strict off; set explicitly = as set
    monkeypatch.delenv(TV.STRICT_ENV, raising=False)
    monkeypatch.delenv(TV.BEARING_ENV, raising=False)
    assert not TV.bearing_enabled()
    monkeypatch.setenv(TV.STRICT_ENV, "0")
    assert TV.bearing_enabled()
    monkeypatch.setenv(TV.BEARING_ENV, "0")
    assert not TV.bearing_enabled()
    monkeypatch.delenv(TV.STRICT_ENV, raising=False)
    monkeypatch.setenv(TV.BEARING_ENV, "1")
    assert TV.bearing_enabled()


def test_the_view_pass_knows_the_frame_rate_and_ends_its_threads(monkeypatch):
    """a 50 frames/s video: the side views' tags are looked for every so many seconds, so the rate must be the match's; a video that fails midway leaves no thread"""
    from types import SimpleNamespace

    from frc_vision_scout import config, overlay, video, views as V

    said = []

    class Pass:
        def __init__(self, *a):
            said.append(config.FPS)

        def drop(self):
            said.append("dropped")

    def broken(*a, **k):
        raise OSError("the video ends here")
        yield

    monkeypatch.setattr(config, "FPS", 30.0)
    monkeypatch.setattr(config, "match_fps_fraction", lambda m: 25.0)
    monkeypatch.setattr(overlay, "require_events", lambda m: {"match_start": 0, "match_end": 4000})
    monkeypatch.setattr(video, "iter_frames", broken)
    monkeypatch.setattr(V, "match_views", lambda m: {"views": {}})
    monkeypatch.setattr(V, "ViewPass", Pass)
    with pytest.raises(OSError):
        V.run("2026x_qm1", det=SimpleNamespace(default_batch=lambda: 8))
    assert said == [25.0, "dropped"]


def test_claim_rules():
    o = _obs([
        # 0: same-alliance field detection 0.8 m away -> claimed
        (10, "red", "red", 5.0, 4.0, 0.1, 0.0, 0.1, 400, 800, 350, 760, 450, 840, 0.9),
        # 1: same alliance 2.5 m away along a depth-poor axis (big cxx) -> claimed by Mahalanobis
        (10, "red", "red", 9.0, 2.0, 4.0, 0.0, 0.1, 600, 800, 550, 760, 650, 840, 0.9),
        # 2: nothing near -> kept
        (10, "red", "red", 12.0, 7.0, 0.1, 0.0, 0.1, 800, 800, 750, 760, 850, 840, 0.9),
        # 3: other-alliance detection 0.4 m away -> claimed (the same robot coloured differently)
        (11, "red", "red", 3.0, 3.0, 0.1, 0.0, 0.1, 300, 800, 250, 760, 350, 840, 0.9),
        # 4: same-alliance detection 0.8 m away but conf below CLAIM_CONF -> kept
        (12, "red", "red", 3.0, 3.0, 0.1, 0.0, 0.1, 300, 800, 250, 760, 350, 840, 0.9),
    ])
    d = _det([(10, 5.8, 4.0, 1.0, 0.9, 0.01, 0.0, 0.01), (10, 6.5, 2.0, 1.0, 0.9, 0.01, 0.0, 0.01),
              (11, 3.3, 3.25, 0.0, 0.9, 0.01, 0.0, 0.01), (12, 3.8, 3.0, 1.0, 0.05, 0.01, 0.0, 0.01)])
    assert TV.claim(o, d).tolist() == [True, True, False, True, False]


def test_fill():
    n = 12
    field = np.zeros(n, bool)
    field[10] = True
    out = TV.fill(np.array([0, 3, 9]), field, n, 3)
    # 0..3 filled (gap of 3), 3..9 not (gap of 6), 9 itself, 10 is a field frame
    assert out.tolist() == [True, True, True, True, False, False, False, False, False, True, False, False]
    assert not TV.fill(np.array([], int), field, n, 3).any()


def test_exclusive_pairs():
    # field tracklet 0 and view tracklets 1 (same spot as 0), 2 (2 m away), 3 (same spot as 1, other view)
    D = pd.DataFrame({"fx": [1.0, 1.0, 1.0, 1.2, 1.2, 3.0, 3.0, 1.3, 1.3],
                      "fy": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]})
    tracks = [{"dets": [0, 1, 2], "frames": [10, 13, 16]},
              {"dets": [3, 4], "frames": [13, 16]},
              {"dets": [5, 6], "frames": [13, 16]},
              {"dets": [7, 8], "frames": [13, 16]}]
    assert TV.exclusive_pairs(tracks, 1, D) == [(0, 1), (0, 3), (1, 3)]


def test_summarise_view_tracklets_never_seed():
    tl = pd.DataFrame({"tid": [0, 1, 2], "sumc": [4.0, 4.0, 2.0], "nseed": [5, 5, 3]})
    out = TV.summarise(tl, 1)
    assert out.sumc.tolist() == [4.0, 4.0 * TV.VIEW_REWARD, 2.0 * TV.VIEW_REWARD]
    assert out.nseed.tolist() == [5, 0, 0]


def test_end_view_reads(tmp_path, monkeypatch):
    from frc_vision_scout import config as cfg

    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path)
    (tmp_path / "m1" / "identity").mkdir(parents=True)
    pd.DataFrame({"frame": [30, 30, 33, 60], "view": ["red"] * 4, "alliance": ["red", "red", "red", "red"],
                  "bx": [400.0, 900.0, 410.0, 400.0], "by": [800.0, 800.0, 800.0, 800.0],
                  "pred": [254, 254, 1114, 1114], "margin": [12.0, 15.0, 3.0, 20.0]}).to_csv(
        tmp_path / "m1" / "identity" / "end_scored.csv.gz", index=False)
    o = pd.DataFrame({"frame": [30, 33, 60], "alliance": ["red"] * 3, "bx": [405.0, 410.0, 402.0],
                      "by": [802.0, 800.0, 800.0], "w": [100.0, 100.0, 100.0]})
    # view rows 0..2 carry dets 500..502 (500 field detections); view tracklets get ids 10 and 11 (10 field tracklets)
    vtr = [{"dets": [500, 501], "frames": [30, 33]}, {"dets": [502], "frames": [60]}]
    log = {}
    lab = TV.end_view_reads("m1", o, vtr, 10, {"red": [254, 1114, 33], "blue": [1, 2, 3]}, 10.0, log, det_offset=500)
    # frame 30: the crop at 400 sits on tracklet 10 (the one at 900 on nothing); frame 33 below the margin;
    # frame 60: tracklet 11
    assert lab == {10: 254, 11: 1114}
    assert log["end_crops_on_view_tracklets"] == 2


def test_distortion_fold_check():
    from frc_vision_scout import views as V

    K = [[670, 0, 478], [0, 670, 270], [0, 0, 1]]
    size = (956, 540)
    assert V.distortion_ok(K, [-0.36, 0.09], size)           # the usual barrel lens: monotonic to the corners
    assert V.distortion_ok(K, [0.0, 0.0], size)
    assert V.distortion_ok(K, V.LENS_PRIOR["split"], size)
    assert not V.distortion_ok(K, [-0.062, -0.606], size)     # 2026oncmp2_qm96 red, 19 Dec: folds near the edge
    assert not V.distortion_ok(K, [0.14, -2.6], size)


def test_observation_cut_rules(tmp_path, monkeypatch):
    """Side-cut boxes kept (cut_sd), bottom-cut boxes (view bottom or graphic top) dropped; cut_sd None = as before."""
    import json

    from frc_vision_scout import config as cfg
    from frc_vision_scout import views as V

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path)
    (tmp_path / "m1").mkdir()
    lay = {"name": "t", "views": {"red": (0, 540, 956, 1080)}, "masks": [(450, 905, 1470, 1080)]}
    monkeypatch.setattr(V, "match_views", lambda m: lay)
    cam = {"ok": True, "K": [[670, 0, 478], [0, 670, 270], [0, 0, 1]], "dist": [0, 0, 0, 0, 0],
           "rvec": [0, 0, 0], "tvec": [0, 0, 0]}
    (tmp_path / "m1" / V.CAMERAS_FILE).write_text(json.dumps({"cameras": {"red": cam}}))
    rows = [  # frame, x0, y0, x1, y1, bx, by
        (1, 300, 800, 400, 860, 350, 850),    # inside
        (2, 0, 800, 100, 860, 50, 850),       # cut at the left edge: kept as cut
        (3, 600, 850, 700, 905, 650, 890),    # bottom on the score graphic's top: dropped
        (4, 100, 1000, 200, 1080, 150, 1060),  # bottom on the view's bottom: dropped
    ]
    lay["masks"].append((20, 960, 240, 1022))
    rows.append((5, 60, 900, 260, 1050, 160, 1040))      # reaches from above a graphic to below it: its bottom is seen, kept
    pd.DataFrame([dict(frame=f, view="red", x0=a, y0=b, x1=c, y1=d, alliance="red", conf=0.9, bx=e, by=g)
                  for f, a, b, c, d, e, g in rows]).to_csv(tmp_path / "m1" / V.DETECTIONS_FILE, index=False)
    monkeypatch.setattr(V, "to_field", lambda po, uv, z: np.c_[np.asarray(uv, float)[:, 0] / 100 + 2,
                                                              np.asarray(uv, float)[:, 1] / 100 - 1])
    monkeypatch.setattr(V, "camera_xy", lambda po: np.array([0.0, 0.0]))
    log = {}
    o = V.observations("m1", 0, 10, 0.0, log, cut_sd=0.6)
    assert sorted(o.frame.tolist()) == [1, 2, 5] and o.set_index("frame").cut.to_dict() == {1: False, 2: True, 5: False}
    assert log["bottom_cut_dropped"] == 2
    o0 = V.observations("m1", 0, 10, 0.0, {})
    assert sorted(o0.frame.tolist()) == [1, 3, 5]
    # bearing mode: bottom-cut boxes kept at the middle of [BOTTOM_RMIN_M, projected range] on the ray, spread along it
    ob = V.observations("m1", 0, 10, 0.0, {}, cut_sd=0.6, bottom_ray=True).set_index("frame")
    assert sorted(ob.index.tolist()) == [1, 2, 3, 4, 5] and ob.cut_bottom.to_dict() == {1: False, 2: False, 3: True, 4: True, 5: False}
    p3 = np.array([650 / 100 + 2, 350 / 100 - 1])              # frame 3's projected bumper point (camera at 0, 0)
    r3 = np.hypot(*p3)
    mid = (V.BOTTOM_RMIN_M + r3) / 2
    assert np.allclose([ob.fx[3], ob.fy[3]], p3 * mid / r3)
    u = p3 / r3
    Cb = np.array([[ob.cxx[3], ob.cxy[3]], [ob.cxy[3], ob.cyy[3]]])
    assert np.isclose(u @ Cb @ u, (r3 - V.BOTTOM_RMIN_M) ** 2 / 12 + V.FLOOR_SD ** 2)


def test_a_robot_cut_off_where_chesapeakes_views_end(tmp_path, monkeypatch):
    """the broadcast shows the views' upper 335 rows: below row 875 is black, and 36 % of the boxes of 2026chcmp_qm20 end there"""
    import json

    from frc_vision_scout import config as cfg, layout as L, views as V

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path)
    (tmp_path / "m1").mkdir()
    (tmp_path / "m1" / "match.json").write_text(json.dumps({"broadcast": L.COMPOSITES["large_low_views"].as_dict()}))
    cam = {"ok": True, "K": [[670, 0, 478], [0, 670, 270], [0, 0, 1]], "dist": [0, 0, 0, 0, 0], "rvec": [0, 0, 0], "tvec": [0, 0, 0]}
    (tmp_path / "m1" / V.CAMERAS_FILE).write_text(json.dumps({"cameras": {"red": cam}}))
    pd.DataFrame([dict(frame=f, view="red", x0=300, y0=700, x1=400, y1=y1, alliance="red", conf=0.9, bx=350, by=y1 - 10) for f, y1 in ((1, 860), (2, 874.6))]
                 ).to_csv(tmp_path / "m1" / V.DETECTIONS_FILE, index=False)
    monkeypatch.setattr(V, "to_field", lambda po, uv, z: np.asarray(uv, float) / 100 + 2)
    monkeypatch.setattr(V, "camera_xy", lambda po: np.array([0.0, 0.0]))
    o = V.observations("m1", 0, 10, 0.0, {}, cut_sd=0.6, bottom_ray=True).set_index("frame")
    assert o.cut_bottom.to_dict() == {1: False, 2: True}


def test_a_place_on_the_floor_comes_back_from_the_picture():
    """2025's blue view, whose picture lies far below the lens's middle: OpenCV's own inverse of the lens put this place 21 cm off"""
    import cv2

    from frc_vision_scout import views as V

    c = next(c for c in json.loads((Path(V.__file__).parent / "seasons/y2025/view_cameras.json").read_text())["cameras"] if c["match"] == "2025oncmp1_qm83" and c["view"] == "blue")
    po = dict(K=[[c["focal_px"], 0, 478], [0, c["focal_px"], -145], [0, 0, 1]], dist=[c["k1"], c["k2"], 0, 0, 0], rvec=c["rvec"], tvec=c["tvec"])
    xy = np.array([[2.25, 7.5], [4.0, 5.0], [6.0, 6.0]])
    uv = cv2.projectPoints(np.c_[xy, np.full(3, .1)], np.array(po["rvec"]), np.array(po["tvec"]), np.array(po["K"]), np.array(po["dist"], float))[0].reshape(-1, 2)
    assert np.abs(V.to_field(po, uv, .1) - xy).max() < 1e-3


def test_event_cameras_borrow(tmp_path, monkeypatch):
    import json
    from frc_vision_scout import views as V

    monkeypatch.setenv(V.POOL_ENV, str(tmp_path))

    def put(m, layout, cams):
        (tmp_path / m).mkdir()
        (tmp_path / m / V.CAMERAS_FILE).write_text(json.dumps({"layout": layout, "cameras": cams}))

    ok = lambda x: {"ok": True, "dist_ok": True, "camera_xyz_m": [x, 8.4, 0.75]}   # noqa: E731
    put("2026ev_qm1", "split", {"red": ok(16.0), "blue": {"ok": False, "why": "2 tags"}})
    put("2026ev_qm2", "split", {"red": ok(15.9), "blue": ok(0.8)})
    put("2026ev_qm3", "split", {"red": ok(17.5), "blue": {**ok(0.7), "dist_ok": False}})   # folding lens: not lent
    put("2026ev_qm4", "cmp2026", {"red": ok(16.0)})                                       # other layout
    put("2026other_qm1", "split", {"red": ok(10.0)})                                     # other event
    ev = V.event_cameras("2026ev_qm9", "split")
    assert ev["red"]["borrowed_from"] == "2026ev_qm1" and ev["red"]["borrow_pool"] == 3   # medoid of 16.0, 15.9, 17.5
    assert ev["blue"]["borrowed_from"] == "2026ev_qm2" and ev["blue"]["borrow_pool"] == 1
    assert V.event_cameras("2026ev_qm4", "cmp2026") == {}                                  # only itself in that layout


def test_a_box_behind_a_graphic_does_not_choose_the_borrowed_camera(tmp_path, monkeypatch):
    """Its lower edge is the graphic's, not the floor (views.observations and settled_cameras leave such boxes out)."""
    from frc_vision_scout import config as cfg
    from frc_vision_scout import views as V

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path)
    m = "2026ev_qm9"
    row = lambda f, y1: dict(frame=f, view="red", x0=400, y0=y1 - 60, x1=460, y1=y1, bx=430, by=y1 - 5, conf=0.9)      # noqa: E731
    pd.DataFrame([row(f, 700) for f in range(5)] + [row(f, 799) for f in range(5, 20)]).to_csv(cfg.out_dir(m) / V.DETECTIONS_FILE, index=False)
    monkeypatch.setattr(V, "match_views", lambda _: {"name": "split", "views": {"red": (0, 540, 960, 1080)}, "masks": [(300, 800, 600, 900)]})
    monkeypatch.setattr(V, "event_camera_pool", lambda *a: {"red": [("2026ev_qm1", {"ok": True})]})
    seen = []
    monkeypatch.setattr(TV, "_agree", lambda c, uv, fr, *a: seen.append(list(fr)) or (len(fr), 1.0, 0.1))
    d = pd.DataFrame(dict(frame=range(20), fx=5.0, fy=4.0))
    got = TV.pick_borrowed(m, 0, 19, d, 0.0, {}, {"cameras": {"red": {"ok": False}}})
    assert got["red"]["borrowed_from"] == "2026ev_qm1" and seen == [[0, 1, 2, 3, 4]]


def test_static_spots():
    from frc_vision_scout import views as V

    f = np.arange(0, 3000, V.VIEW_STEP)
    rows = [("blue", 1890.0 + (i % 3), 1060.0, fr) for i, fr in enumerate(f[::2])]          # fixed thing, half the frames
    rows += [("blue", 1400.0 + fr / 10, 850.0, fr) for fr in f[:300]]                          # a moving robot
    rows += [("red", 500.0, 800.0, fr) for fr in f[:400]]                                      # a robot parked early on
    d = pd.DataFrame(rows, columns=["view", "bx", "by", "frame"])
    st = V.static_spots(d, 0, 3000)
    n1 = len(f[::2])
    assert (st[:n1] == 0).all() and (st[n1:] == -1).all()


# ---- part 3: strict checks
def test_fit_agreement_passes_a_fit_that_matches_the_field_camera():
    rng = np.random.default_rng(0)
    n = 400
    fr = np.repeat(np.arange(n), 1)
    d = _det([(f, 5.0 + 0.01 * f, 4.0, 1.0, 0.9, 0.04, 0.0, 0.04) for f in fr])
    good = pd.DataFrame({"frame": fr, "view": "red", "fx": d.fx + rng.normal(0, 0.3, n), "fy": d.fy + rng.normal(0, 0.3, n),
                         "cut": False, "cut_bottom": False})
    bad = good.assign(view="blue", fx=good.fx + 1.4)
    ag = TV.fit_agreement(pd.concat([good, bad], ignore_index=True), d)
    assert ag["red"]["pass"] and ag["red"]["med_m"] < 0.5
    assert not ag["blue"]["pass"] and ag["blue"]["med_m"] > 1.0
    few = good.iloc[:TV.BORROW_N_MIN - 1]
    assert not TV.fit_agreement(few, d)["red"]["pass"]            # too few to judge
    cut = good.assign(cut=True)
    assert TV.fit_agreement(cut, d)["red"]["n"] == 0              # cut boxes are not used for the check


def _dv(rows):
    return pd.DataFrame(rows, columns=["frame", "view", "bx", "by", "x0", "x1"])


def test_team_check_drops_a_piece_read_as_another_team():
    dv = _dv([(100, "red", 400, 800, 360, 440), (103, "red", 402, 800, 362, 442), (200, "red", 600, 800, 560, 640)])
    teams = {"red": [610, 854, 4917], "blue": [1, 2, 3]}
    pieces = {"R3": {50: [(100, 0), (103, 1)]}, "R1": {51: [(200, 2)]}}
    m = TV.TEAM_MARGIN
    sc = pd.DataFrame([(101, "red", 401, 800, 854, m + 1), (102, "red", 401, 801, 854, m + 2),   # 854 on R3's piece
                       (101, "red", 401, 800, 610, m - 1),                                          # below the margin
                       (200, "red", 600, 800, 854, m + 1), (201, "red", 600, 800, 4917, m + 1)],    # R1: 854 vs 4917
                      columns=["frame", "view", "bx", "by", "pred", "margin"])
    log: dict = {}
    gone = TV.team_check(sc[sc.margin >= m], pieces, dv, {"R3": 610, "R1": 854}, teams, log)
    assert gone == {50, 51} and log["with_reads"] == 2             # R1: one read of 854, one of 4917: a tie drops
    # one more read of its own team: R1 is kept
    log2: dict = {}
    sc2 = pd.concat([sc, pd.DataFrame([(200, "red", 600, 800, 854, m + 3)], columns=sc.columns)])
    assert TV.team_check(sc2[sc2.margin >= m], pieces, dv, {"R3": 610, "R1": 854}, teams, log2) == {50}
    # no end-view reads file: nothing can be checked, every piece is dropped
    assert TV.team_check(None, pieces, dv, {"R3": 610, "R1": 854}, teams, {}) == {50, 51}


def test_speed_check_drops_pieces_that_make_a_robot_too_fast():
    frames = np.arange(0, 100)
    x0 = np.zeros((100, 4)); x0[:, 2] = 2.0                            # 2 m/s without views
    xs = x0.copy(); xs[40:46, 2] = 4.0                                 # 4 m/s near the piece at 42-44
    pieces = {"R1": {7: [(42, 0), (44, 1)], 8: [(80, 2)]}}
    log: list = []
    assert TV.speed_check(frames, {"R1": xs}, {"R1": x0}, pieces, 0, 99, log) == {7}
    xs2 = x0.copy(); xs2[40:46, 2] = 2.0 + TV.SPEED_MARGIN / 2
    assert TV.speed_check(frames, {"R1": xs2}, {"R1": x0}, pieces, 0, 99, []) == set()
    x0f = x0.copy(); x0f[:, 2] = 7.0                                    # above the cap even without views
    assert TV.speed_check(frames, {"R1": x0f}, {"R1": x0f}, pieces, 0, 99, []) == {7, 8}


def test_bridge_check_refuses_a_join_no_robot_can_make():
    F = np.array([[1.0, 1.0], [1.5, 1.0], [12.0, 1.0]])                 # field detections
    slot_dets = {"R1": {100: 0, 130: 1, 160: 2}}
    near = {"R1": {5: [(110, 0), (120, 1)]}}                             # bridges 100 -> 130: 0.5 m in 1 s
    far = {"R1": {6: [(140, 0), (150, 1)]}}                               # bridges 130 -> 160: 10.5 m in 1 s
    log: list = []
    assert TV.bridge_check(near, slot_dets, F, 30.0, log) == set()
    assert TV.bridge_check(far, slot_dets, F, 30.0, log) == {6} and len(log) == 1
    assert TV.bridge_check({"R1": {7: [(170, 0)]}}, slot_dets, F, 30.0, []) == set()   # nothing after it: not a bridge


def test_obs_key_is_stable():
    assert TV.obs_key("red", 12.0, 401.04, 800.26) == TV.obs_key("red", 12, 401.0, 800.3)


def test_seen_twice_refuses_a_view_box_that_is_another_robot():
    # a view whose camera looks along +x from (0, 4): fake fit = pinhole with no distortion
    import cv2
    R = np.array([[0, -1, 0], [0, 0, -1], [1, 0, 0]], float)            # camera x = -field y, y = -z, z = field x
    cam = np.array([0.0, 4.0, 1.0])
    po = {"K": [[500, 0, 300], [0, 500, 150], [0, 0, 1]], "dist": [0, 0, 0, 0, 0],
          "rvec": cv2.Rodrigues(R)[0].ravel().tolist(), "tvec": (-R @ cam).tolist(), "ok": True}
    lay = {"views": {"red": (0, 700, 600, 1000)}}
    from frc_vision_scout.identity_endview import project
    uv, _ = project(po, np.array([[6.0, 4.0, 0.10]]))                   # robot Y at (6, 4), seen by the field camera
    bx, by = uv[0, 0], uv[0, 1] + 700
    dv = pd.DataFrame([dict(frame=f, view="red", alliance="red", bx=bx, by=by, x0=bx - 40, x1=bx + 40, y0=by - 60,
                            y1=by, fx=9.0, fy=4.0, cxx=4.0, cxy=0.0, cyy=0.05) for f in (10, 13, 16)] +
                      [dict(frame=f, view="red", alliance="blue", bx=100, by=900, x0=60, x1=140, y0=840, y1=900,
                            fx=3.0, fy=1.0, cxx=1.0, cxy=0.0, cyy=0.05) for f in (40, 43)])
    d = _det([(f, 6.0, 4.0, 1.0, 0.9, 0.04, 0.0, 0.04) for f in range(0, 50)])
    slot_dets = {"R2": {f: f for f in range(0, 50)}, "R1": {}}
    pieces = {"R1": {7: [(10, 0), (13, 1), (16, 2)]}, "R3": {8: [(40, 3), (43, 4)]}}
    log: dict = {}
    gone, refused = TV.seen_twice(pieces, dv, slot_dets, d, {"red": po}, lay, log)
    assert gone == {7, 8} and refused == {0, 1, 2, 3, 4}
    assert log["explained_colour"] == 2 and log["explained_px"] == 3
    far = dv.assign(bx=dv.bx + 300, x0=dv.x0 + 300, x1=dv.x1 + 300)    # beside Y across the line of sight
    assert TV.seen_twice({"R1": {7: [(10, 0), (13, 1), (16, 2)]}}, far, slot_dets, d, {"red": po}, lay, {}) == (set(), set())
    big = dv.assign(x0=dv.bx - 120, x1=dv.bx + 120)   # in line, but the box is a robot much nearer than Y (X in front)
    assert TV.seen_twice({"R1": {7: [(10, 0), (13, 1), (16, 2)]}}, big, slot_dets, d, {"red": po}, lay, {}) == (set(), set())
    part = pd.concat([far.iloc[:2], dv.iloc[2:3]], ignore_index=True)    # 1 of 3 explained: only that one refused
    assert TV.seen_twice({"R1": {7: [(10, 0), (13, 1), (16, 2)]}}, part, slot_dets, d, {"red": po}, lay, {}) == (set(), {2})


def test_a_view_piece_takes_no_frame_of_the_field_camera():
    """Pieces of one robot may share up to 12 frames: the view's box replaced the field detection there, and refusing the piece took the frame away."""
    tracks = [{"dets": [0, 1, 2], "frames": [10, 11, 12]}, {"dets": [100, 101, 102], "frames": [12, 13, 14]}, {"dets": [103, 104], "frames": [14, 15]}]
    dets = {10: 0, 11: 1, 12: 2}
    v = TV.by_frame([0, 1, 2], tracks, 1, 100, dets)
    assert v == {13: 1, 14: 3, 15: 4}
    meas = dict.fromkeys(range(10, 16), "place")
    assert TV.forget([(12, 0), (13, 1), (14, 2)], v, meas, {}) == {0, 1, 2}
    assert v == {14: 3, 15: 4} and sorted(meas) == [10, 11, 12, 14, 15]
    TV.forget([(14, 3), (15, 4)], v, meas, {15: [9]})
    assert not v and sorted(meas) == [10, 11, 12, 15]
