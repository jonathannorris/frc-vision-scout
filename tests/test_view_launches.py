"""Launches counted from the alliance views (view_launches.py, view_balls.py, experiment 94). Drawn balls, no video."""
import json

import cv2
import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import view_balls as VB
from frc_vision_scout import view_launches as VL
from frc_vision_scout import view_tags as VT

FRAMES = 240


def _camera(end="blue"):
    c = next(c for c in VT.library("2026onxyz_qm1") if c["event"] == "2026onwel" and c["end"] == end)
    return VL.ViewCamera(dict(K=[[672, 0, 478], [0, 672, 270], [0, 0, 1]], dist=[c["k1"], c["k2"], 0, 0, 0],
                              rvec=c["rvec"], tvec=c["tvec"]))


def _still(xy=(3.0, 2.6), other=(7.5, 1.0)):
    """tracks: B1 stands at xy, everyone else is far from the blue hub"""
    t = np.full((FRAMES, 6, 2), np.nan)
    t[:, :3] = (12.0, 4.0)
    t[:, 3], t[:, 4], t[:, 5] = xy, other, other
    return t


def _shot(f0, xy, hub=VL.HUBS[1], rise=5.8, side=0.0):
    A = np.array([xy[0], xy[1] + side, 0.6])
    dur = (rise + np.sqrt(rise ** 2 - 2 * 9.81 * (VL.HUB_Z - 0.6))) / 9.81
    return A, np.r_[(np.asarray(hub) - A[:2]) / dur, rise], float(f0)


def _scene(shots, cam, view=1, blur=0.0):
    """detections and yellow masks of balls flying from their launch frame until the hub (blur: frames the shutter is open)"""
    rows, masks = [], np.zeros((FRAMES, *VB.MASK_SHAPE), np.uint8)
    for A, V, f0 in shots:
        t = np.arange(f0 + 1, min(f0 + 33, FRAMES))
        X = VL.path(A, V, f0, t)
        uv, q = cam.project(X), cam.radius(X)
        ends = [(cam.project(VL.path(A, V, f0, t + s * blur / 2)) + (964 * view, 0)) / 2 for s in (-1, 1)]
        for f, (u, v), r, a, b in zip(t.astype(int), uv, q, *ends):
            if not (np.isfinite(u) and 5 < u < 940 and 5 < v < 350):
                continue
            rows.append((f, view, u, v, r * VL.found_size(r), r, 1, 0, 3 * r * r, 2 * r, 2 * r, 1))
            cv2.circle(masks[f], (int((u + 964 * view) / 2), int(v / 2)), max(1, int(round(r / 2))), 1, -1)
            if blur and np.isfinite([*a, *b]).all():
                cv2.line(masks[f], tuple(int(x) for x in a), tuple(int(x) for x in b), 1, max(1, int(round(r))))
    d = np.array(sorted(rows), np.float32).reshape(-1, len(VB.COLUMNS))
    return d, np.stack([np.packbits(m) for m in masks])


def _count(shots, xy=(3.0, 2.6), tracks=None, field=()):
    cam = _camera()
    d, masks = _scene(shots, cam)
    c = VL.count([VL.Picture(1, cam, d, masks, 0)], VL.Sources(_still(xy) if tracks is None else tracks, 0), list(field))
    return VL.tables(c, 0, FRAMES, {"B1": 1111})


def test_switch(monkeypatch):
    monkeypatch.delenv(VL.ENV, raising=False)
    assert not VL.enabled()
    monkeypatch.setenv(VL.ENV, "1")
    assert VL.enabled()
    monkeypatch.setenv(VL.ENV, "maybe")
    with pytest.raises(ValueError):
        VL.enabled()


def test_camera_agrees_with_opencv_and_itself():
    cam = _camera()
    X = np.array([[3.0, 3.0, 0.6], [4.6, 4.0, 2.5], [2.0, 5.0, 1.0]])
    uv = cam.project(X)
    rvec = cv2.Rodrigues(cam.R)[0]
    ref = cv2.projectPoints(X, rvec, -cam.R @ cam.C, cam.K, np.array([cam.k1, cam.k2, 0, 0, 0]))[0][:, 0]
    assert np.allclose(uv, ref, atol=1e-6)
    ray = X - cam.C
    assert np.allclose(np.cross(cam.rays(uv), ray / np.linalg.norm(ray, axis=1, keepdims=True)), 0, atol=1e-3)
    assert cam.C[0] < 8.27
    r = cam.radius(X)
    assert (r > 4).all() and r[2] != r[1]


def test_touching_balls_are_two_and_a_blurred_ball_is_one():
    m = np.zeros((60, 90), np.uint8)
    cv2.circle(m, (25, 30), 12, 1, -1)
    cv2.circle(m, (47, 30), 12, 1, -1)
    two = VB.split(m)
    assert len(two) == 2 and sorted(round(b[0]) for b in two) == [25, 47]
    m[:] = 0
    cv2.line(m, (25, 30), (45, 30), 1, 24)
    assert len(VB.split(m)) == 1


def test_exact_pixels_give_back_the_launch():
    cam, tr = _camera(), _still()
    A, V, f0 = _shot(40, (3.0, 2.6))
    t = np.arange(43.0, 66)
    X = VL.path(A, V, f0, t)
    arc = np.c_[t, cam.project(X), cam.radius(X) * VL.found_size(cam.radius(X))]
    L = VL.fit(arc[np.isfinite(arc).all(1)], cam, VL.Sources(tr, 0))
    k = int(L["chi"].argmin())
    assert k == 3 and abs(L["f0"][k] - f0) <= 1
    assert np.linalg.norm(L["V"][k] - V) < 0.5


@pytest.mark.parametrize("native_", ["off", "blood"])
@pytest.mark.parametrize("rate", [25.0, 27.0, 29.0, 30.0])
def test_flights_are_fitted_at_the_matchs_own_rate(monkeypatch, native_, rate):
    """One after the other in the same process, as in a batch: nothing may be left of the rate before."""
    from frc_vision_scout import native

    monkeypatch.setenv(native.ENV, native_)
    cam = _camera()
    for fps in (30.0, rate):
        monkeypatch.setattr(VL.cfg, "FPS", fps)
        A, V, f0 = _shot(40, (3.0, 2.6))
        t = np.arange(43.0, 40 + 0.85 * fps)
        s = (t - f0)[:, None] / fps                         # (not VL.path: it is under test too)
        X = A + s * V + [0, 0, -9.81 / 2] * s * s
        assert np.allclose(VL.path(A, V, f0, t), X)
        arc = np.c_[t, cam.project(X), cam.radius(X) * VL.found_size(cam.radius(X))]
        L = VL.fit(arc[np.isfinite(arc).all(1)], cam, VL.Sources(_still(), 0))
        assert L["chi"].argmin() == 3 and abs(L["f0"][3] - f0) <= 1 and L["rms"][3] < 0.1
        assert np.linalg.norm(L["V"][3] - V) < 0.5
    assert VL.link(np.c_[t, arc[:, 1:]])[0].tolist() == list(range(len(t)))


@pytest.mark.parametrize("native_", ["off", "blood"])
def test_a_far_robot_is_a_source_only_when_asked(monkeypatch, native_):
    from frc_vision_scout import native

    monkeypatch.setenv(native.ENV, native_)
    cam, tr = _camera(), _still()
    tr[:, 3], tr[:, 0] = (10.5, 4.0), (6.0, 7.0)                 # B1 34 ft from the blue wall, a red robot nearer
    A, V, t = np.array([10.5, 4.0, 0.62]), np.array([-5.5, 0.0, 6.5]), np.arange(43.0, 78)
    X = VL.path(A, V, 40.0, t)
    arc = np.c_[t, cam.project(X), cam.radius(X) * VL.found_size(cam.radius(X))]
    arc = arc[np.isfinite(arc).all(1)]
    near, all_ = (VL.fit(arc, cam, VL.Sources(tr, 0, **k)) for k in ({}, dict(reach=np.inf)))
    assert near["chi"][3] > 1e5 and all_["chi"].argmin() == 3 and np.linalg.norm(all_["V"][3] - V) < 0.5


def test_the_rate_near_30_counts_as_30(monkeypatch):
    for fps, want in ((30.0, 30.0), (30000 / 1001, 30.0), (29.75, 30.0), (29.556, 30.0), (29.0, 29.0), (25.0, 25.0), (31.0, 31.0)):
        monkeypatch.setattr(VL.cfg, "FPS", fps)
        assert VL.fps() == want


def test_a_picture_that_stood_still_is_found_at_any_rate(monkeypatch):
    for fps in (25.0, 26.853, 29.0, 30.0):
        monkeypatch.setattr(VL.cfg, "FPS", fps)
        first, end = 100, 100 + int(160 * fps)
        f = np.repeat(np.arange(first, end), 5)
        a, b = first + 100 * fps, first + 130 * fps         # nothing moves from second 100 to 130
        got = VL.still(f[(f < a) | (f >= b)], first, end)
        assert len(got) == 1 and abs(got[0][0] - a) <= 1.1 * fps and abs(got[0][1] - b) <= 1.1 * fps


@pytest.mark.parametrize("gap", [15, 4, 3])     # 2, 7.5 and 10 balls a second
def test_a_stream_is_counted_ball_by_ball(gap):
    at = np.arange(30, 150, gap)
    ev, rob = _count([_shot(f, (3.0, 2.6), rise=5.8 + 0.1 * np.sin(f)) for f in at])
    b1 = rob.set_index("slot").loc["B1"]
    assert abs(b1.launches - len(at)) <= max(1, 0.06 * len(at))
    assert b1.low <= len(at) <= b1.high and b1.team == 1111
    assert rob.launches.sum() == b1.launches                # nobody else is given any


def test_a_launch_from_outside_the_own_side_is_a_pass_not_a_shot():
    xy = (6.6, 2.2)                                         # past the hub band: neutral zone
    shots = [_shot(f, xy, hub=(2.0, 4.0)) for f in range(30, 150, 20)]
    ev, rob = _count(shots, xy)
    assert (ev.target == "own_hub").sum() == 0


def test_nothing_after_the_buzzer():
    cam = _camera()
    d, masks = _scene([_shot(f, (3.0, 2.6)) for f in (30, 60, 90, 120)], cam)
    c = VL.count([VL.Picture(1, cam, d, masks, 0)], VL.Sources(_still(), 0), [])
    ev, _ = VL.tables(c, 40, 100, {})
    assert ev.launch_frame.between(40, 99).all() and len(ev) == 2


def test_two_shooters_keep_their_own_balls():
    tr = _still((3.0, 2.2), (2.6, 5.6))
    tr[:, 5] = (7.5, 1.0)
    shots = [_shot(f, (3.0, 2.2)) for f in range(30, 130, 10)] + [_shot(f + 4, (2.6, 5.6)) for f in range(30, 130, 20)]
    _, rob = _count(shots, tracks=tr)
    rob = rob.set_index("slot").launches
    assert abs(rob["B1"] - 10) <= 1 and abs(rob["B2"] - 5) <= 1


def test_a_field_launch_the_picture_should_have_shown_is_not_counted():
    A, V, f0 = _shot(60, (3.0, 2.6))
    lone = dict(al=1, ks=[3], sure=True, n=20, f0=f0, A=A, V=V)
    _, rob = _count([_shot(120, (3.0, 2.6))], field=[lone])
    assert rob.set_index("slot").launches["B1"] == 1
    red = dict(lone, al=0, ks=[0], A=np.array([12.6, 4.0, 0.6]))    # no red picture at all: the field camera counts
    _, rob = _count([_shot(120, (3.0, 2.6))], field=[red])
    assert rob.set_index("slot").launches["R1"] == 1
    assert rob.set_index("slot").from_field_camera["R1"] == 1


def test_field_launch_table():
    d = pd.DataFrame(dict(launch_frame=[10, 11, 12, 13], slot=["B1", None, None, "R1"], candidates=[None, "B2;R3", None, None],
                          best_slot=["B1", "B2", "R1", "R1"], unassigned_reason=[None, "ambiguous", "human_player", None],
                          n_points=[9, 9, 9, 9], launch_x=[3.0, 3, 3, np.nan], launch_y=1.0, launch_z=0.6, vx=1.0, vy=1.0, vz=5.0))
    x = VL.field_launches(d)
    assert [(a["al"], a["ks"], a["sure"]) for a in x] == [(1, [3], True), (0, [2], False), (1, [4], False)]


def test_standing_yellow_is_background_and_a_passing_ball_is_not():
    def frames():
        for i in range(120):
            fr = np.zeros((1080, 1920, 3), np.uint8)
            cv2.circle(fr, (300, 700), 14, (20, 190, 230), -1)                     # lies there all the time
            if 50 <= i < 70:
                cv2.circle(fr, (1100 + 9 * (i - 50), 760 - 6 * (i - 50)), 11, (20, 190, 230), -1)
            yield i, fr
    d, masks = VB.find(frames(), 0, 119)
    assert masks.shape == (120, VB.MASK_SHAPE[0] * VB.MASK_SHAPE[1] // 8)
    assert set(d[:, 1]) == {1.0} and set(d[:, 0].astype(int)) == set(range(50, 70))
    u = d[np.argsort(d[:, 0]), 2]
    assert np.allclose(u, 1100 - VB.RIGHT_X0 + 9 * np.arange(20), atol=1.5)


def test_range():
    assert VL.span(0, 0.0, 0) == (0, 4)
    lo, hi = VL.span(100, 2.0, 5)
    assert lo == 83 and hi == 129


def test_a_maybe_pair_counts_twice_but_not_in_the_low_end():
    class Two(VL.Counter):
        def pairs(self):
            return {0: 1}
    row = dict(f0=50.0, i=3, al=1, target="own_hub", own=True, how="arc", evidence=1.0, n=20)
    c = Two([], None)
    c.rows = [dict(row), dict(row, f0=60.0)]
    ev, rob = VL.tables(c, 0, FRAMES, {})
    b1 = rob.set_index("slot").loc["B1"]
    assert (b1.launches, b1.flights, b1.maybe_pairs) == (3, 2, 1) and ev.maybe_two.tolist() == [1, 0]
    assert (b1.low, b1.high) == VL.span(2, 0.0, 1)


def test_a_robot_the_tracker_lost_still_gets_its_shots():
    where, tracked = (3.0, 2.6), _still((3.0, 4.0))              # carried on for 1.4 m too far
    shots = [_shot(40 + 12 * n, where) for n in range(6)]
    cam = _camera()
    d, masks = _scene(shots, cam)
    seen = np.ones((FRAMES, 6), bool)
    seen[5:, 3] = False
    src = VL.Sources(tracked, 0, seen)
    assert src.loose[4, 3] == VL.ROBOT[0] and src.loose[60, 3] == VL.CARRIED_MAX and src.loose[60, 4] == VL.ROBOT[0]
    c = VL.count([VL.Picture(1, cam, d, masks, 0)], src, [])
    _, rob = VL.tables(c, 0, FRAMES, {})
    assert rob.set_index("slot").loc["B1"].flights == 6


def _lost_beyond_the_line(where, x, seen_until=5):
    """tracks and seen: B1 stands at `where`, the tracker lost it and has it at x, outside its own side (5.62 m)"""
    seen = np.ones((FRAMES, 6), bool)
    seen[seen_until:, 3] = False
    return _still((x, where[1])), seen


def test_where_the_tracker_lost_a_robot_near_its_line_the_flight_says_whether_it_scored():
    """2026onnob_qm48: 610 carried on at 6.25 m, 0.6 m outside, while it scored from inside."""
    where = (4.9, 6.2)
    tracks, seen = _lost_beyond_the_line(where, 6.25)
    src = VL.Sources(tracks, 0, seen)
    A, V, f0 = _shot(60, where)
    pass_ = V * (1.9, 0.2, 1.0)                                                                      # over the wall's corner, not into the hub
    assert not src.own_side(3, f0) and src.maybe_home(3, f0) and src.scoring(3, f0, A, V) and not src.scoring(3, f0, A, pass_)
    known = VL.Sources(tracks, 0, np.ones_like(seen))                                                # the tracker sees it out there: the owner's rule
    assert not known.maybe_home(3, f0) and not known.scoring(3, f0, A, V)
    far = VL.Sources(_still((9.5, 6.2)), 0, seen)                                                    # too far outside to have been at home
    assert not far.maybe_home(3, f0) and not far.scoring(3, f0, A, V)
    beside = tracks.copy()
    beside[:, 4] = (4.0, 5.4)                                                                        # a partner the tracker sees stands 1.2 m from that launch
    assert not VL.Sources(beside, 0, seen).scoring(3, f0, A, V)
    seen_too = seen.copy()
    seen_too[5:, 4] = False                                                                          # lost as well: nothing speaks for one of them
    assert VL.Sources(beside, 0, seen_too).scoring(3, f0, A, V)
    home = VL.Sources(_still(where), 0, seen)
    assert not home.maybe_home(3, f0) and home.scoring(3, f0, A, pass_)                              # from the own side never a pass


def test_a_lost_robots_stream_counts_as_scoring():
    where, cam = (4.4, 2.4), _camera()
    tracks, seen = _lost_beyond_the_line(where, 6.0)
    d, masks = _scene([_shot(40 + 12 * n, where) for n in range(6)], cam)
    count = lambda s: VL.tables(VL.count([VL.Picture(1, cam, d, masks, 0)], VL.Sources(tracks, 0, s), []), 0, FRAMES, {})[0].target.tolist()      # noqa: E731
    assert count(seen).count("own_hub") >= 5
    assert "own_hub" not in count(np.ones_like(seen))


@pytest.mark.parametrize("native_", ["off", ""])
def test_the_field_camera_believes_a_lost_robots_launches(monkeypatch, native_):
    monkeypatch.setenv("FRC_NATIVE", native_)
    where = (4.9, 2.4)
    tracks, seen = _lost_beyond_the_line(where, 6.1)
    pic = _field_scene([_shot(f, where) for f in range(40, 130, 9)])
    n = {k: VL.tables(VL.count([pic.again()], VL.Sources(tracks, 0, s), []), 0, FRAMES, {})[1].set_index("slot").launches["B1"] for k, s in (("lost", seen), ("seen", np.ones_like(seen)))}
    assert n["lost"] >= 8 and n["seen"] == 0


def test_a_broadcast_stall_is_no_match_time():
    """2026onwin_qm32: 10 s frozen and replayed. Nobody is lost during it, and what is launched in it counts nowhere."""
    from frc_vision_scout.stalls import FrameMap

    stall, seen = FrameMap([(50, 90)]), np.ones((FRAMES, 6), bool)
    seen[48:92, 3] = False                                           # found up to the cut and 2 frames after it
    cut = stall.in_cut(np.arange(FRAMES))
    away = VL.Sources(_still(), 0, seen)
    src = VL.Sources(_still(), 0, seen, cut=cut)
    assert away.carried[70, 3] and not src.carried[:, 3].any() and (src.loose == VL.ROBOT[0]).all()
    seen[90:110, 3] = False
    assert VL.Sources(_still(), 0, seen, cut=cut).carried[100, 3]     # lost after it all the same
    cam = _camera()
    d, masks = _scene([_shot(f, (3.0, 2.6)) for f in (20, 60, 75, 100)], cam)
    c = VL.count([VL.Picture(1, cam, d, masks, 0)], VL.Sources(_still(), 0), [])
    ev, rob = VL.tables(c, 0, FRAMES, {}, stall)
    assert len(ev) == 2 and not stall.in_cut(ev.launch_frame.to_numpy()).any() and rob.set_index("slot").launches["B1"] == 2
    assert len(VL.tables(c, 0, FRAMES, {})[0]) == 4


def test_a_ball_into_this_hub_is_never_the_other_alliances_pass():
    tracks = _still()
    tracks[:, 0] = (3.0, 2.6)                                      # a red robot stands where the blue shooter is
    tracks[:, 3] = (3.6, 2.2)
    ev, rob = _count([_shot(40 + 15 * n, (3.0, 2.6)) for n in range(5)], tracks=tracks)
    assert rob.set_index("slot").loc["B1"].flights == 5 and not (ev.target == "pass").any()


def test_balls_that_stay_one_lump_are_counted_twice():
    cam, where = _camera(), (3.0, 2.6)
    d, _ = _scene([_shot(20 + 15 * n, where) for n in range(12)], cam)                     # one ball found per launch,
    _, masks = _scene([_shot(20 + 15 * n, where, side=s) for n in range(12)
                       for s in ((-0.15, 0.15) if n % 2 else (0.0,))], cam, blur=0.9)      # every other is two of them
    c = VL.count([VL.Picture(1, cam, d, masks, 0)], VL.Sources(_still(where), 0), [])
    b1 = VL.tables(c, 0, FRAMES, {})[1].set_index("slot").loc["B1"]
    assert b1.flights == 12 and 4 <= b1.maybe_pairs <= 7 and b1.low <= 18 <= b1.high


def test_halves_and_forked_work_give_the_same():
    assert VB.halves(0, 9) == [(0, 9)] and VB.halves(100, 4000) == [(100, 2050), (2051, 4000)]
    from frc_vision_scout.parallel import fork_map
    k = 3
    assert fork_map(lambda x: x * k, [1, 2, 5], 2) == fork_map(lambda x: x * k, [1, 2, 5], 1) == [3, 6, 15]


def test_batch_runs_it_only_when_asked_and_survives_its_failure(monkeypatch):
    from frc_vision_scout import batch

    calls = []

    def boom(m):
        calls.append(m)
        raise FileNotFoundError("view_cameras.json")

    monkeypatch.setattr(VL, "run", boom)
    monkeypatch.delenv(VL.ENV, raising=False)
    assert batch.view_launches_extra("2026onxyz_qm1") is False and calls == []
    monkeypatch.setenv(VL.ENV, "1")
    assert batch.view_launches_extra("2026onxyz_qm1") is True and calls == ["2026onxyz_qm1"]


# ---------------------------------------------------------------- the field camera (Houston and California layout)
def _field_camera():
    """like Houston's: at the scoring-table side, 5 m behind the rail, 3.8 m up"""
    from frc_vision_scout.field import Camera

    k = dict(rvec=[1.953665, -0.003406, 0.028166], tvec=[-8.282179, 1.480662, 6.043604], fx=1133.3, fy=1160.0, cx=959.5,
             cy=312.9, k=[-0.15, 0.14, -0.09])
    return VL.FieldViewCamera(Camera.from_dict(k), 160)


def _field_scene(shots, floor=()):
    cam, pane, area = _field_camera(), VL.field_pane(), VB.field_area()
    rows, masks = [], np.zeros((FRAMES, *area.mask), np.uint8)
    paths = [(np.arange(f0 + 1, min(f0 + 33, FRAMES)), A, V, f0) for A, V, f0 in shots]
    pts = [(t, VL.path(A, V, f0, t)) for t, A, V, f0 in paths] + list(floor)
    for t, P in pts:
        uv, q = cam.project(P), cam.radius(P)
        for f, (u, v), r, ok in zip(t.astype(int), uv, q, pane.shows(uv, q)):
            if ok:
                rows.append((f, 0, u, v, r * VL.found_size(r), r, 1, 0, 3 * r * r, 2 * r, 2 * r, 1))
                cv2.circle(masks[f], (int(u / 2), int(v / 2)), int(round(r / 2)), 1, -1)
    d = np.array(sorted(rows), np.float32).reshape(-1, len(VB.COLUMNS))
    return VL.Picture(0, cam, d, np.stack([np.packbits(m) for m in masks]), 0, pane, area.mask)


def _field_count(shots, tracks, floor=()):
    c = VL.count([_field_scene(shots, floor)], VL.Sources(tracks, 0), [])
    return c, VL.tables(c, 0, FRAMES, {})[1].set_index("slot").launches


def test_field_camera_projects_and_looks_back():
    cam = _field_camera()
    X = np.array([[3.0, 3.0, 0.6], [12.0, 4.0, 2.5], [8.0, 7.5, 1.0]])
    uv = cam.project(X)
    assert np.allclose(uv - [0, 160], cam.cam.project(X))
    assert np.allclose(np.cross(cam.rays(uv), X - cam.C), 0, atol=1e-2)
    e = np.array([0.0, 0.0, VL.BALL_R])
    assert np.allclose(np.linalg.norm(cam.project(X + e) - uv, axis=1), cam.radius(X), rtol=0.12)
    assert (VL.smallest(cam, uv) <= cam.radius(X)).all()


def test_the_field_camera_counts_both_alliances():
    tr = _still((3.0, 2.6))
    tr[:, 0], tr[:, 1:3] = (13.4, 5.4), (8.0, 1.0)
    shots = [_shot(f, (3.0, 2.6)) for f in range(30, 150, 6)] + [_shot(f + 3, (13.4, 5.4), hub=VL.HUBS[0]) for f in range(30, 150, 12)]
    _, n = _field_count(shots, tr)
    assert abs(n["B1"] - 20) <= 1 and abs(n["R1"] - 10) <= 1 and n.sum() == n["B1"] + n["R1"]


def test_balls_bouncing_on_the_floor_are_no_launches():
    t = np.arange(40, 90)
    hop = 0.3 * abs(np.sin((t - 40) / 6))
    floor = [(t, np.c_[3.0 + 0.04 * (t - 40), np.full(len(t), 2.6 + 0.3 * k), 0.08 + hop]) for k in range(4)]
    _, n = _field_count([], _still((3.0, 2.6)), floor)
    assert n.sum() == 0


def _high_camera():
    """Utah's (2026utwv): 9 m up and near, so that it looks down on the floor"""
    from frc_vision_scout.field import Camera

    k = dict(rvec=[2.405392, 0.018101, 0.015093], tvec=[-8.222069, 1.51334, 10.822245], fx=1358.987, fy=1381.947, cx=951.377, cy=358.872,
             k=[-0.15527, 1.168149, -0.743018])
    return VL.FieldViewCamera(Camera.from_dict(k), 160)


def _rolling(n, seed=3):
    """fuel that robots push over the floor: straight, 0.5 to 3 m/s, from places all over the middle"""
    rng, out = np.random.default_rng(seed), []
    for _ in range(n):
        t, a, v = np.arange(12) + rng.integers(20, 150), rng.uniform(0, 2 * np.pi), rng.uniform(0.5, 3) / 30
        out.append((t, np.c_[rng.uniform(3, 9) + np.cos(a) * v * (t - t[0]), rng.uniform(1.5, 6.5) + np.sin(a) * v * (t - t[0]), np.full(len(t), VL.BALL_R)]))
    return out


# 2026utwv_qm40, sightings (frame, u, v, radius): two pieces of rolling fuel that were counted as launches of 4175, and a real flight
ROLLED = ([[1357, 1609.3, 473.3, 7.2], [1358, 1614.3, 474.1, 7.2], [1359, 1617.4, 473.4, 7.6], [1360, 1622.3, 474.0, 7.6], [1361, 1625.8, 473.6, 7.6],
           [1362, 1630.0, 473.8, 7.6], [1363, 1634.3, 473.8, 7.6], [1364, 1638.2, 474.4, 7.4], [1365, 1642.7, 475.5, 7.6]],
          [[1557, 1103.0, 402.3, 6.0], [1558, 1105.4, 401.2, 6.0], [1559, 1107.2, 399.5, 6.0], [1560, 1109.8, 397.5, 6.0], [1561, 1111.0, 395.8, 6.6],
           [1562, 1112.6, 394.0, 7.0], [1563, 1114.0, 392.2, 7.0], [1564, 1115.7, 390.3, 7.0], [1565, 1116.9, 389.0, 7.0]])
FLEW = [[5019, 1606.0, 393.8, 9.0], [5020, 1603.5, 373.3, 8.0], [5021, 1602.4, 355.1, 8.6], [5022, 1599.9, 328.9, 8.0], [5024, 1594.0, 296.2, 8.4],
        [5026, 1587.1, 264.8, 8.6], [5028, 1577.7, 234.8, 8.4], [5030, 1566.3, 209.2, 8.0], [5032, 1551.8, 183.7, 8.4], [5034, 1536.4, 165.6, 8.0]]


def test_fuel_rolling_over_the_floor_is_no_launch(monkeypatch):
    """2026utwv_qm40: 4175, lost by the tracker, was given 540 such pieces."""
    cam = _high_camera()
    assert all(VL.rolls(cam, np.array(a)) for a in ROLLED) and not VL.rolls(cam, np.array(FLEW), 1.3)
    monkeypatch.setitem(globals(), "_field_camera", _high_camera)
    shots, floor, seen = [_shot(f, (3.6, 2.6)) for f in range(30, 150, 10)], _rolling(40), np.ones((FRAMES, 6), bool)
    seen[5:, 3] = False
    n = lambda q: VL.tables(VL.count([_field_scene(q, floor)], VL.Sources(_still((4.4, 2.6)), 0, seen), []), 0, FRAMES, {})[1].launches.sum()      # noqa: E731
    assert n([]) == 0 and abs(n(shots) - 12) <= 1                                # the launches between them stay


def test_a_flight_does_not_roll():
    for cam in (_field_camera(), _high_camera()):
        for f, where in ((20, (3.0, 2.6)), (20, (1.5, 6.0))):
            t, (A, V, f0) = np.arange(22.0, 46), _shot(f, where)
            assert not VL.rolls(cam, np.c_[t, cam.project(VL.path(A, V, f0, t))], 1.5)
        t, P = _rolling(1)[0]
        heap = np.c_[t, cam.project(np.array([[4.0 + 0.3 * np.sin(k), 3.0 + 0.3 * np.cos(2 * k), 0.4] for k in t]))]      # fuel tumbling in a hopper
        assert VL.rolls(cam, heap, 3.2) and not VL.rolls(cam, heap, 1.5)
        assert VL.rolls(cam, np.c_[t, cam.project(P)]) and VL.rolls(cam, np.c_[t, cam.project(P)] + np.r_[0, 1, -1] * np.sin(t)[:, None], 1.0)


def test_two_and_three_balls_in_one_lump_count_by_their_yellow():
    shots = []
    for f in range(20, 200, 12):                                   # singles, then every third time a pair side by side
        shots += [_shot(f, (3.0, 2.6))] + ([_shot(f, (3.0, 2.6), side=0.1)] if f % 36 == 20 else [])
    pic = _field_scene(shots)
    c = VL.Counter([pic], VL.Sources(_still((3.0, 2.6)), 0))
    c.rows = [dict(i=3, al=1, own=True, target="own_hub", pic=pic) for _ in range(12)]
    c._areas = lambda p: {n: 0.8 * (1.0 if n < 8 else 1.9 if n < 11 else 2.9) for n in range(12)}
    more = c.pairs()
    assert set(more) == {8, 9, 10, 11} and more[11] == 2 and more[8] == 1


def test_a_layout_without_a_picture_to_count_in_is_left_alone(tmp_path, monkeypatch):
    import json

    from frc_vision_scout import config
    from frc_vision_scout import layout as LY
    from frc_vision_scout import views as VW

    monkeypatch.setattr(config, "out_dir", lambda m: tmp_path)
    monkeypatch.setattr(config, "use_match", lambda m: 30.0)
    (tmp_path / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 0, "match_end": 100}}))
    monkeypatch.setattr(LY, "match_spec", lambda m: LY.COMPOSITES["large_full_top"])
    monkeypatch.setattr(VW, "load_cameras", lambda m: None)
    assert VL.run("x") is None                                     # another composite: no views
    monkeypatch.setattr(LY, "match_spec", lambda m: LY.COMPOSITES["cmp2026"])
    assert VL.run("x") is None                                     # no field calibration yet
    assert not (tmp_path / VL.ROBOTS_FILE).exists()


def test_an_interlaced_picture_is_found_and_reduced_to_one_instant():
    rng = np.random.default_rng(1)
    back = cv2.GaussianBlur(rng.integers(0, 90, (200, 400, 3), np.uint8), (9, 9), 3)

    def ball(x):
        im = back.copy()
        for k in range(5):
            cv2.circle(im, (int(x + 70 * k), 60 + 20 * k), 12, (0, 220, 250), -1)
        return im
    before, a, b = ball(20), ball(34), ball(46)
    mixed = a.copy()
    mixed[1::2] = b[1::2]                                          # even rows one instant, odd rows the next
    assert VB.row_comb(before, a) < 0.8 < VB.COMB < 1.3 < VB.row_comb(before, mixed)
    one = VB.one_instant(mixed)
    assert np.array_equal(one[0::2], a[0::2]) and VB.row_comb(before, one) < 0.8


def test_forked_work_goes_on_after_the_parent_used_opencvs_threads():
    from frc_vision_scout import parallel

    im = np.random.default_rng(0).integers(0, 255, (1080, 1920, 3), np.uint8)
    n = cv2.getNumThreads()
    cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2HSV), (9, 9), 2)      # wakes the pool a forked child would wait for
    got = parallel.fork_map(lambda k: cv2.cvtColor(im, cv2.COLOR_BGR2HSV)[:, :, k].sum(), [0, 1], 2)
    assert got == [cv2.cvtColor(im, cv2.COLOR_BGR2HSV)[:, :, k].sum() for k in (0, 1)] and cv2.getNumThreads() == n


def test_the_balls_can_be_found_ahead_with_the_counters_own_arguments(tmp_path, monkeypatch):
    from frc_vision_scout import config, layout, shots_detect

    (tmp_path / "overlay_summary.json").write_text('{"events": {"match_start": 30, "match_end": 900}}')
    monkeypatch.setattr(config, "out_dir", lambda m, *a: tmp_path)
    monkeypatch.setenv("FRC_VIEW_LAUNCHES_WORKERS", "2")
    calls = []
    monkeypatch.setattr(VB, "search", lambda m, first, last, workers=1, area=VB.SPLIT, raw=False, field_too=False: calls.append((first, last, workers, area, raw, field_too)) or (np.zeros((0, 12)), None))
    top = layout.COMPOSITES["large_full_top"]                       # one camera under a bar: not counted yet, searched all the same
    from frc_vision_scout import views
    monkeypatch.setattr(views, "match_views", lambda m: None if layout.match_spec(m) == top else {"name": "x"})
    for spec, area, raw in ((layout.COMPOSITES["cmp2026"], VB.field_area(None, "2026test_qm1"), True), (top, VB.field_area(top), True), (layout.STANDARD, VB.SPLIT, False)):
        monkeypatch.setattr(layout, "match_spec", lambda m, s=spec: s)
        monkeypatch.setattr(shots_detect, "keep_enabled", lambda: False)
        VL.find_balls("2026test_qm1")
        assert not calls                                               # nothing would be kept
        monkeypatch.setattr(shots_detect, "keep_enabled", lambda: True)
        VL.find_balls("2026test_qm1")
        assert calls == [(30, 900, 2, area, raw, False)]
        calls.clear()


def test_the_rows_of_the_field_camera_in_every_layout():
    from frc_vision_scout import layout as L

    C = L.COMPOSITES
    assert VB.field_area() == VB.field_area(C["cmp2026"]) == VB.Area(rows=(0, 704), left=(0,), blank=tuple(L.ABOVE_MASKS["small_top"]), mask=(352, 960))
    assert L.camera_rows(C["cmp2026_full"]) == (0, 1080) and L.camera_rows(C["large_full_top"]) == (256, 1080) and L.camera_rows(C["large_low_strip"]) == (412, 824)
    assert L.camera_rows(L.Spec(field_y0=250, bar="large", end_views=False)) == (0, 824) and L.camera_rows(L.STANDARD) == (0, 540)
    small = VB.field_area(L.Spec(field_y0=250, bar="small", end_views=False))
    assert small.rows == (0, 1080) and small.blank == (L.SMALL_BAR,)
    for s in C.values():
        a = VB.field_area(s)
        assert (a.rows[1] - a.rows[0]) % 2 == 0 and a.mask == ((a.rows[1] - a.rows[0]) // 2, 960) and all(0 <= y0 < y1 <= a.rows[1] - a.rows[0] for _, y0, _, y1 in a.blank)


def test_the_bar_hides_only_what_it_covers_in_that_match(monkeypatch):
    from frc_vision_scout import layout as L

    monkeypatch.delenv(L.BAR_MASK_ENV, raising=False)
    cmp, wide = L.COMPOSITES["cmp2026"], VB.field_area()
    qm, sf = VL.field_pane(cmp, "2026arc_qm38"), VL.field_pane(cmp, "2026arc_sf5m1")
    at = lambda pane, u, v: bool(pane.shows(np.array([[u, v]], float), np.array([6.0]))[0])      # noqa: E731
    assert at(qm, 1440, 150) and not at(sf, 1440, 150) and not at(VL.field_pane(cmp), 1440, 150)         # beside the shift box: open only without team rows
    assert at(qm, 1080, 150) and at(sf, 1080, 150) and at(sf, 1440, 174)
    for p in (qm, sf):
        assert not any(at(p, u, v) for u, v in ((960, 150), (1440, 110), (600, 40), (130, 90), (1595, 90)))   # shift box, bar, title row, counter, arrow
    assert VB.field_area(cmp, "2026arc_f1m1").blank == VB.field_area(cmp, "2026arc_sf1m1").blank != VB.field_area(cmp, "2026arc_qm1").blank
    assert VB.field_area(cmp, "2026cmptx_f1m1") == VB.field_area(cmp, "practice") == wide                     # the divisions' logos; unknown
    for m in ("2026arc_qm38", "2026arc_sf5m1"):                                                                # never more than before
        old, new = (np.zeros((200, 1920), bool) for _ in range(2))
        for z, a in ((old, wide), (new, VB.field_area(cmp, m))):
            for x0, y0, x1, y1 in a.blank:
                z[y0:y1, x0:x1] = True
        assert new.sum() < old.sum() and not (new & ~old).any()
    top = L.COMPOSITES["large_full_top"]
    assert VB.field_area(top, "2026arc_qm1") == VB.field_area(top)
    monkeypatch.setenv(L.BAR_MASK_ENV, "wide")
    assert VB.field_area(cmp, "2026arc_qm38") == wide
    monkeypatch.setenv(L.BAR_MASK_ENV, "narrow")
    with pytest.raises(ValueError):
        VB.field_area(cmp, "2026arc_qm38")


def test_balls_are_found_in_a_camera_under_a_bar():
    from frc_vision_scout import layout as L

    area = VB.field_area(L.COMPOSITES["large_full_top"])
    rng = np.random.default_rng(2)
    floor = rng.integers(60, 75, (1080, 1920, 3)).astype(np.uint8)
    frames = []
    for i in range(200):
        f = floor.copy()
        cv2.circle(f, (400 + 9 * (i % 100), 700 - 5 * (i % 100)), 7, (30, 220, 240), -1)
        cv2.circle(f, (900, 200 - i % 9), 7, (30, 220, 240), -1)                      # moves on the bar: not seen
        frames.append((i, f))
    d, _ = VB.find(frames, 60, 160, area)
    ok = [abs(u - (400 + 9 * (int(n) % 100))) < 2 and abs(v + area.rows[0] - (700 - 5 * (int(n) % 100))) < 2 for n, _, u, v in d[:, :4]]
    assert len(d) >= 88 and np.mean(ok) > 0.95


def test_an_uncounted_match_keeps_its_sightings(monkeypatch, tmp_path):
    from frc_vision_scout import config

    calls, there = [], tmp_path / "v.mp4"
    monkeypatch.setattr(config, "video_path", lambda m: there)
    monkeypatch.setattr(VL, "find_balls", lambda m: calls.append(m))
    VL.keep_sightings("m")
    there.write_text("x")
    VL.keep_sightings("m")
    monkeypatch.setattr(VL, "find_balls", lambda m: 1 / 0)
    VL.keep_sightings("m")                                                               # only said
    assert calls == ["m"]


# ---- places of an alliance view where balls are never found (behind the tower, pale before a lamp): experiment 102, Durham
FAR = (1.3, 1.9)                         # behind the tower, seen from the blue camera


def _with_holes(shots, holes):
    """_scene() without the balls and the yellow inside the boxes (u0, v0, u1, v1) of the picture"""
    cam = _camera()
    d, masks = _scene(shots, cam)
    m = np.unpackbits(masks, axis=1).reshape(FRAMES, *VB.MASK_SHAPE)
    for a, b, c, e in holes:
        d = d[~((d[:, 2] > a) & (d[:, 2] < c) & (d[:, 3] > b) & (d[:, 3] < e))]
        m[:, b // 2:e // 2, (a + 964) // 2:(c + 964) // 2] = 0
    pic = VL.Picture(1, cam, d, np.stack([np.packbits(x) for x in m]), 0)
    c = VL.count([pic], VL.Sources(_still(FAR), 0), [])
    return VL.tables(c, 0, FRAMES, {})[1].set_index("slot").launches, c


def _lobs(n=16, rise=7.0):
    return [_shot(10 + 12 * i, FAR, rise=rise, side=0.04 * (i % 3 - 1)) for i in range(n)]


def _boxes(shots, parts):
    """boxes over these parts (first, last frame after the launch) of the flights"""
    cam, out = _camera(), []
    for a, b in parts:
        uv = np.concatenate([cam.project(VL.path(A, V, f, f + np.arange(a, b + 1.0))) for A, V, f in shots])
        out.append((*(np.nanmin(uv, 0) - 4).astype(int), *(np.nanmax(uv, 0) + 4).astype(int)))
    return out


def test_a_robot_whose_flights_are_hidden_at_the_same_places_is_counted(monkeypatch):
    shots = _lobs()
    holes = _boxes(shots, [(1, 5), (11, 14), (27, 31)])
    n, c = _with_holes(shots, holes)
    assert abs(n["B1"] - len(shots)) <= 1 and n.sum() == n["B1"] and c.pics[0].blind.any()
    monkeypatch.setattr(VL, "LOOKS", 0)                                  # without the knowledge: the flights look half missed
    assert _with_holes(shots, holes)[0]["B1"] < 0.5 * len(shots)


def test_two_processes_know_the_same_blind_places():
    shots = _lobs()
    cam = _camera()
    d, masks = _scene(shots, cam)
    for u0, v0, u1, v1 in _boxes(shots, [(1, 5), (11, 14), (27, 31)]):
        d = d[~((d[:, 2] > u0) & (d[:, 2] < u1) & (d[:, 3] > v0) & (d[:, 3] < v1))]
    left, right = _camera("red"), VL.Picture(1, cam, d, masks * 0, 0)
    got = []
    for workers in (1, 2):
        c = VL.count([VL.Picture(0, left, d[:0], masks * 0, 0), right.again()], VL.Sources(_still(FAR), 0), [], workers)
        got.append((VL.tables(c, 0, FRAMES, {})[1].launches.tolist(), c.pics[1].blind))
    assert got[0][0] == got[1][0] and got[0][1].any() and (got[0][1] == got[1][1]).all()


def test_flights_seen_whole_teach_no_blind_place():
    n, c = _with_holes(_lobs(rise=5.8), [])                              # (higher ones leave the top of the picture)
    assert abs(n["B1"] - 16) <= 1 and not c.pics[0].blind.any()


def test_only_a_strong_flight_into_the_own_hub_gets_the_benefit_of_the_doubt():
    A, V, _ = _shot(10, FAR, rise=7.0)
    assert VL._strong(12, 1.0, 20, 3, A, V)
    assert not VL._strong(11, 1.0, 20, 3, A, V) and not VL._strong(12, 2.5, 20, 3, A, V) and not VL._strong(12, 1.0, 5, 3, A, V)
    assert not VL._strong(12, 1.0, 20, 3, A, V * 0.6)                     # comes down short of it
    assert not VL._strong(12, 1.0, 20, 0, A, V) and not VL._strong(20, 0.5, 99, VL.HUMAN + 1, A, V)      # the other alliance's; a person


def test_a_blind_place_is_neither_for_nor_against():
    t = np.arange(10)
    j = np.array([VL.BLIND] * 4 + [3, 4, 5, 6, 7, 8])
    assert VL.judged(t, j).all()
    t = np.r_[np.arange(6), np.arange(12, 18)]                           # leaves the picture; nothing to see where it comes back
    assert list(VL.judged(t, np.r_[np.arange(6), [VL.BLIND] * 6])) == [True] * 6 + [False] * 6


def test_pale_flights_do_not_make_the_others_look_like_two_balls():
    def row(area, hidden, i):
        r = dict(i=i, own=True, al=1, target="own_hub", pic="view", flight=dict(open=np.array([True] * 9 + [not hidden])))
        return r, area

    rows = [row(1.0, False, 3) for _ in range(20)] + [row(0.5, True, 4) for _ in range(20)]
    c = VL.Counter([], None)
    c.pics, c.rows, areas = ["view"], [r for r, _ in rows], {n: a for n, (_, a) in enumerate(rows)}
    c._areas = lambda pic: areas
    with_pale = c.volley()
    c.rows, areas = c.rows[:20], {n: 1.0 for n in range(20)}
    alone = c.volley()
    assert all(with_pale[n] == pytest.approx(alone[n]) for n in range(20)) and max(alone.values()) < 0.2


# ---- human players' throws at the hub in an alliance view (experiment 109)
def test_which_camera_counts_the_throws():
    assert VL.throws_from(23, 24) == "field_camera"                  # both show them: the field camera, as before
    assert VL.throws_from(6, 22) == "alliance_view"
    assert VL.throws_from(9, 6) == VL.throws_from(6, None) == "field_camera"


def test_a_throw_that_broke_in_two_is_one():
    r = lambda f, a, b, n, al="blue": dict(launch_frame=f, alliance=al, points=n, first=a, last=b, rms=1.0, better_by=50.0)      # noqa: E731
    got = VL._one_throw([r(100, 110, 122, 12), r(102, 126, 136, 9), r(101, 112, 130, 15), r(100, 126, 136, 9, "red")])
    assert sorted((x["alliance"], x["points"]) for x in got) == [("blue", 15), ("blue", 21), ("red", 9)]


def _throw(f0, up=5.1):
    A = np.array([*VL.HP_XY["HP_blue"], VL.PERSON[1]])
    s = (up + np.sqrt(up ** 2 - 2 * 9.81 * (VL.HUB_Z - A[2]))) / 9.81
    return A, np.r_[(VL.HUBS[1] - A[:2]) / s, up], float(f0)


def test_throws_from_the_outpost_are_found_and_robots_launches_are_none():
    cam = _camera()
    d, masks = _scene([_throw(20), _throw(60, 5.6), _throw(100, 4.7)] + [_shot(f, (3.0, 2.6)) for f in (30, 75, 130, 160)], cam)
    pic = VL.Picture(1, cam, d, masks, 0)
    got = VL.human_throws(pic, VL.Sources(_still(), 0))
    assert [abs(r["launch_frame"] - f) <= 4 for r, f in zip(got, (20, 60, 100))] == [True] * 3 and len(got) == 3
    assert VL.throw_shown(cam, VL.RIGHT, 1) >= VL.VIEW_ENOUGH > VL.throw_shown(_camera("red"), VL.LEFT, 0)


def test_a_throws_length_is_measured_in_the_limits_own_frames(monkeypatch):
    """FIELD_ENOUGH and VIEW_ENOUGH are frames at 30 a second: at 25 the same camera shows the same throw as long."""
    from frc_vision_scout import config as cfg

    at30 = VL.throw_shown(_camera(), VL.RIGHT, 1)
    monkeypatch.setattr(cfg, "FPS", 25.0)
    assert VL.throw_shown(_camera(), VL.RIGHT, 1) == pytest.approx(at30, abs=1.5)


def test_the_views_throws_replace_the_field_cameras(tmp_path, monkeypatch):
    import json

    import pandas as pd

    from frc_vision_scout import fuel_views as FV

    monkeypatch.setattr(FV, "out_dir", lambda m: tmp_path)
    hub = pd.DataFrame(dict(launch_frame=[10, 20, 30], slot=["", "", "R1"], best_slot=["HP_blue", "HP_red", "R1"], candidates=["HP_blue", "HP_red", "R1"],
                            target="own_hub", unassigned_reason=["human_player", "human_player", ""], launcher_status="detected"))
    same, none = FV.human_rows("m", hub, None, 0, 100)
    assert FV.throws_not_shown("m") == []
    assert same is hub and none == {}                                 # a match counted before: nothing changes
    pd.DataFrame(dict(launch_frame=[12, 15, 500], alliance="blue")).to_csv(tmp_path / VL.THROWS_FILE, index=False)
    (tmp_path / VL.REPORT_FILE).write_text(json.dumps({"throws": {"red": {"counts": "field_camera", "field_shows": 9.3}, "blue": {"counts": "alliance_view", "field_shows": 6.0}}}))
    assert FV.throws_not_shown("m") == ["red"]                         # neither camera shows red's
    got, told = FV.human_rows("m", hub, None, 0, 100)
    assert told == {"blue": (1, 2)} and got.launch_frame.tolist() == [12, 15, 20, 30] and got.best_slot.tolist() == ["HP_blue", "HP_blue", "HP_red", "R1"]


def test_throws_of_both_counters_are_joined_and_the_robots_rows_stay(tmp_path, monkeypatch):
    """A throw of launches.csv is the newer counter's own, another flight's ball, or new; what only the newer one saw stays (FRC_THROWS_BOTH)."""
    from types import SimpleNamespace

    import pandas as pd

    from frc_vision_scout.seasons.y2026 import fuel_views as FV

    def flight(f0, target, al, u):
        t = np.arange(f0, f0 + 20)
        return dict(f0=float(f0), i=-1 if target != "own_hub" else 3, al=al, target=target, flight=dict(t=t, uv=np.c_[u + 5.0 * (t - f0), np.full(20, 300.0)]))

    rows = [flight(100, "human_player", 1, 400), flight(200, "own_hub", 1, 400), flight(300, "human_player", 1, 400), flight(600, "human_player", 0, 400)]
    hp = lambda f, u, who="HP_blue": dict(launch_frame=f, target="own_hub", unassigned_reason="human_player", best_slot=who, first_frame=f + 2, end_frame=f + 12, u0=u + 10.0, v0=100.0,      # noqa: E731
                                          u1=u + 60.0, v1=100.0, n_points=9)
    d = pd.DataFrame([hp(100, 400), hp(200, 400), hp(303, 900), hp(400, 400), hp(596, 900), hp(5000, 400), dict(hp(150, 400), unassigned_reason="", best_slot="B1")])
    ev = pd.DataFrame(dict(launch_frame=[100, 200, 300, 600], t=0.0, slot=["", "B1", "", ""], team=["", 7, "", ""], alliance=["blue", "blue", "blue", "red"],
                           target=["human_player", "own_hub", "human_player", "human_player"], evidence=0.9, seen_by="arc", points=20, maybe_two=0))
    got, by = VL.both_counters(d, SimpleNamespace(rows=rows), ev, 0, 1000, lambda u, v: (u, v + 200))
    assert list(zip(by.launch_frame, by.alliance, by.by)) == [(100, "blue", "both"), (200, "blue", "another flight"), (303, "blue", "both"), (400, "blue", "older"), (596, "blue", "older"), (600, "red", "newer")]
    assert got.launch_frame.tolist() == [100, 200, 300, 400, 596, 600] and got.seen_by.tolist().count("older counter") == 2
    pd.testing.assert_frame_equal(got[got.target == "own_hub"].reset_index(drop=True), ev[ev.target == "own_hub"].reset_index(drop=True), check_dtype=False)

    monkeypatch.setattr(FV, "out_dir", lambda m: tmp_path)
    by.to_csv(tmp_path / VL.THROWS_FILE, index=False)
    (tmp_path / VL.REPORT_FILE).write_text(json.dumps({"throws": {al: {"counts": VL.BOTH, "field_shows": 20.0} for al in ("red", "blue")}}))
    hub, told = FV.human_rows("m", d[d.launch_frame < 1000].reset_index(drop=True), None, 0, 1000)
    assert hub.launch_frame.tolist() == [100, 150, 303, 400, 596, 600] and told == {"red": (0, 1), "blue": (5, 4)}


def test_two_throws_close_together_are_two_not_three():
    """Without a common path the releases decide: the nearest first, each throw of the newer counter once; what is left over shares one and is not added."""
    from types import SimpleNamespace

    import pandas as pd

    throw = lambda f0, al=1: dict(f0=float(f0), i=-1, al=al, target="human_player", flight=dict(t=np.arange(f0, f0 + 20), uv=np.c_[np.full(20, 400.0 + f0), np.full(20, 300.0)]))      # noqa: E731
    ev = lambda rows: pd.DataFrame([dict(launch_frame=int(r["f0"]), t=0.0, slot="", team="", alliance=("red", "blue")[r["al"]], target="human_player", evidence=0.9, seen_by="arc", points=20,      # noqa: E731
                                         maybe_two=0) for r in rows])
    old = lambda *fs: pd.DataFrame([dict(launch_frame=f, target="own_hub", unassigned_reason="human_player", best_slot="HP_blue", first_frame=f + 2, end_frame=f + 12, u0=1500.0, v0=300.0,      # noqa: E731
                                         u1=1500.0, v1=300.0, n_points=9) for f in fs])
    place = lambda u, v: (u, v)      # noqa: E731
    rows = [throw(100), throw(103)]
    assert VL.same_flights(rows, old(101, 104), place) == [0, 1] and VL.same_flights(rows, old(99, 102), place) == [0, 1]
    got, by = VL.both_counters(old(101, 104), SimpleNamespace(rows=rows), ev(rows), 0, 1000, place)
    assert by.by.tolist() == ["both", "both"] and len(got) == 2
    assert VL.same_flights(rows[:1], old(101, 104), place) == [0, 0]                     # one throw for two: the second is not added
    assert VL.same_flights([throw(100, al=0)], old(101), place) == [None]                # the other alliance's


def test_the_throws_of_both_counters_are_off_by_default(monkeypatch):
    monkeypatch.delenv(VL.BOTH_ENV, raising=False)
    assert not VL.enabled(VL.BOTH_ENV)
    monkeypatch.setenv(VL.BOTH_ENV, "1")
    assert VL.enabled(VL.BOTH_ENV)


def test_after_autonomous_only_throws_beside_no_robots_stream():
    import pandas as pd

    fires = pd.DataFrame(dict(launch_frame=[100, 1000, 2000], alliance=["blue", "blue", "red"], target=["own_hub", "own_hub", "own_hub"]))
    r = lambda f, al="blue": dict(launch_frame=f, alliance=al)      # noqa: E731
    got = VL.alone([r(105), r(970), r(1010), r(1100), r(1990), r(1990, "red")], fires, teleop=700)
    assert [(x["launch_frame"], x["alliance"]) for x in got] == [(105, "blue"), (1100, "blue"), (1990, "blue")]


def test_where_an_alliance_camera_stands_still_the_field_camera_counts(tmp_path, monkeypatch):
    """2026chcmp_qm5: red's side picture is frozen for the first 43 s, but for a frame now and then."""
    from frc_vision_scout.seasons.y2026 import fuel_views as FV

    busy = np.repeat(np.arange(100, 100 + 30 * 120), 40)
    pause = busy[(busy < 100 + 30 * 20) | (busy >= 100 + 30 * 23)]                                      # 3 s after autonomous
    frozen = np.r_[busy[(busy >= 100 + 30 * 43)], np.arange(100, 100 + 30 * 43, 8)]
    renewed = np.r_[frozen, busy[(busy >= 100 + 30 * 24) & (busy < 100 + 30 * 25)]]
    assert VL.still(busy, 100, 3700) == VL.still(pause, 100, 3700) == [] and VL.still(np.array([]), 100, 3700) == []
    assert VL.still(frozen, 100, 3700) == VL.still(renewed, 100, 3700) == [[100, 100 + 30 * 43]]

    monkeypatch.setattr(FV, "out_dir", lambda m: tmp_path)
    row = lambda f, s, **k: dict(launch_frame=f, t=f / 30, slot=s, team=1, alliance="blue" if s[:1] == "B" else "red", target="own_hub") | k      # noqa: E731
    pd.DataFrame([row(f, s, evidence=0.9, seen_by="arc", points=9, maybe_two=0) for f, s in ((200, "R1"), (200, "B1"), (2000, "R1"))]).to_csv(tmp_path / VL.EVENTS_FILE)
    pd.DataFrame([row(f, s, n_points=9) for f, s in ((300, "R2"), (301, "R3"), (302, "B2"), (2001, "R2"))]
                 + [row(303, "R2") | dict(target="unknown"), row(304, "")]).to_csv(tmp_path / "launches.csv")
    pd.DataFrame([dict(slot=s, alliance=a, view_fitted=1) for s, a in (("R1", "red"), ("B1", "blue"))]).to_csv(tmp_path / VL.ROBOTS_FILE)
    says = lambda **k: (tmp_path / VL.REPORT_FILE).write_text(json.dumps(dict(source=VL.SOURCE) | k))      # noqa: E731
    got = lambda: [(int(f), s) for f, s in zip(*[FV.read("m", None, 0, 9999)["events"][c] for c in ("launch_frame", "slot")])]      # noqa: E731
    says()
    assert got() == [(200, "R1"), (200, "B1"), (2000, "R1")]
    says(still={"red": [[100, 1390]]})
    assert got() == [(200, "B1"), (300, "R2"), (301, "R3"), (2000, "R1")]


def test_a_robot_nobody_saw_all_match_is_no_source(monkeypatch):
    monkeypatch.setattr(VL, "fps", lambda: 30.0)
    xy, seen = np.full((400, 6, 2), (12.0, 4.0)), np.ones((400, 6), bool)
    xy[:, 1], seen[:, 1], seen[:, 2] = np.nan, False, False                 # no track at all; seen for 29 frames of the match, and after it
    seen[50:79, 2], seen[350:, 2] = True, True
    seen[:, 3] = False
    seen[50:80, 3] = True                                                   # one second: stays
    assert VL.leave_out_unseen(xy, seen, 20, 350) == ["R3"]
    assert np.isnan(xy[:, 2]).all() and not seen[:, 2].any() and np.isfinite(xy[:, [0, 3, 4, 5]]).all()
    p, sd, cost = VL.Sources(xy, 0, seen).starts(np.array([0, 2]), np.array([60., 60.]))
    assert p[0, 0] == 12.0 and p[1, 0] == 1e3                               # too far away for any flight


def test_peoples_throws_of_both_counters_go_by_the_screen_unless_the_switch_says(monkeypatch):
    from frc_vision_scout import layout as L

    now = {}
    monkeypatch.setattr(L, "match_spec", lambda m: now["spec"])
    spec = lambda bar, y0, **kw: L.spec_from({"field_y0": y0, "bar": bar, "bar_swap": False, "end_views": False, **kw})      # noqa: E731
    screens = [spec("large_full_top", 256), spec("large_full_top", 420), spec("small_top", 160), L.COMPOSITES["cmp2026"]]

    def wanted(switch):
        monkeypatch.setenv(VL.BOTH_ENV, switch) if switch is not None else monkeypatch.delenv(VL.BOTH_ENV, raising=False)
        out = []
        for s in screens:
            now["spec"] = s
            out.append(VL.both_wanted("2026xx_qm1"))
        return out

    assert wanted(None) == wanted("") == [True, False, False, False] and wanted("1") == [True] * 4 and wanted("0") == [False] * 4
