"""The two side views of the Houston and California layout "cmp2026" (experiment 97). No video is read.
Run: python -m pytest tests (or the repository's no-pytest runner)."""
import io
import json
import types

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
    specs += [L.Spec(field_y0=y, bar=b, bar_swap=s, end_views=y == 0) for y in (0, 250) for b in L.BAR_STYLES if b != "chezy" for s in (False, True)]
    for s in specs:
        if not L.open_end_views(s):      # the bar along the top (tests/test_open_end_views.py)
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


BLUE = ("blue", (0.7, -0.2, 0.57), (4.6, 3.6, -0.1))     # as the cameras stand at Half Moon Bay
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
    a, b = _camera(*BLUE), _camera("blue", BLUE[1], (4.6, 3.2, -0.1))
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


def test_tolerant_readings_only_help_a_view_without_a_camera():
    a = _camera(*BLUE)
    few = [(f, _tags(a, tags=HUB[:1], noise=0.1, seed=f)) for f in range(0, 900, 45)]
    more = [(f, _tags(a, noise=0.3, seed=f)) for f in range(0, 900, 45)]
    assert not SV.place({"blue": few})["blue"]["ok"]
    c = SV.place({"blue": few}, {"blue": more})["blue"]
    assert c["ok"] and c["method"] == "tolerant"
    kept = SV.place({"blue": more}, {"blue": few})["blue"]
    assert kept["method"] == "known_lens" and kept == SV.place({"blue": more})["blue"]
    from frc_vision_scout.view_tags import settle                 # and then only with robots that agree
    assert not settle({"blue": c}, {}, {}, 60)["blue"]["ok"] and settle({"blue": kept}, {}, {}, 60)["blue"]["ok"]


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


# ---------------------------------------------------------------------------- through the stages
def _stage_setup(monkeypatch, tmp_path):
    """A cmp2026 match of 40 s whose blue camera turns at frame 600; one robot and one crowd box in every frame."""
    from frc_vision_scout import config, identity_endview as EV, video

    monkeypatch.delenv(SV.ENV, raising=False)
    monkeypatch.setattr(config, "OUT_DIR", tmp_path)
    monkeypatch.setattr(config, "FPS", 30.0)
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / "match.json").write_text(json.dumps({"broadcast": CMP.as_dict()}))
    a, b = {**_camera(*BLUE)}, {**_camera("blue", BLUE[1], (4.6, 3.2, -0.1))}
    from frc_vision_scout.identity_endview import project

    at = lambda f: a if f < 600 else b                                                       # noqa: E731
    robot = (1.5, 4.5)                                                                       # left of the banner

    def frame(f):
        fr = np.random.default_rng(1).integers(60, 255, (1080, 1920, 3), np.uint8)
        fr[1012:1064, 623:1297] = 18
        fr[760:762] = f // 256, f % 256, 0                                                  # the frame's number, for the stubs
        return fr

    num = lambda p: int(p[0, 0, 0]) * 256 + int(p[0, 0, 1])                                  # noqa: E731
    monkeypatch.setattr(SV, "read_tags_tolerant", lambda pic: {})
    monkeypatch.setattr(SV, "read_tags", lambda pic: _tags(at(num(pic[8:])), noise=0.1, seed=num(pic[8:])) if pic.shape[1] == 935 else {})

    def boxes(f):
        (u, v) = project(at(f), np.array([[*robot, 0.10]]))[0][0] + SV.RECTS["blue"][:2]
        w = SV.FOCAL * SV.ROBOT_W_M / np.hypot(robot[0] - BLUE[1][0], robot[1] - BLUE[1][1])
        return [(u - w / 2, v - w, u + w / 2, v + 9, u, v), (700, 850, 820, 930, 760, 915)]   # robot; crowd

    class Det:
        def _detect_batch_fast(self, fs):
            assert all(x.shape == (384, 1920, 3) for x in fs)
            return [np.array([[x0, y0 - 704, x1, y1 - 704, 0.8, 0, u, v - 704] for x0, y0, x1, y1, u, v in boxes(num(x[56:]))]) for x in fs]

        def detect_crops(self, fs, y):
            return [[dict(x0=x0, y0=y0, x1=x1, y1=y1, alliance="red", conf=0.8, bx=u, by=v) for x0, y0, x1, y1, u, v in
                     boxes(num(x[56:]))] for x in fs]

    def frames(m, want, start=None, stop=None, side_views=False):
        assert side_views
        return ((f, frame(f)) for f in sorted(want))

    monkeypatch.setattr(video, "iter_frames_selected", frames)
    monkeypatch.setattr(EV, "detector", lambda m=None: Det())
    return EV, Det(), frame, robot


def test_bumper_reader_ties_side_view_crops_to_the_right_stretch(monkeypatch, tmp_path):
    EV, _, _, robot = _stage_setup(monkeypatch, tmp_path)
    d, crops, pose, _ = EV.detect_and_pose("m", 0, 1199)
    assert len(d) == len(crops) and set(d["view"]) == {"blue", "blue2"} and not pose["red"]["ok"]
    assert abs(pose["blue"]["banner"][0] - 623) <= 5
    end, start = pose["blue"]["f1"], pose["blue2"]["f0"]
    assert end < 600 <= start and not d.frame.between(end + 1, start - 1).any()              # nothing from the unplaced part
    tr = pd.DataFrame([dict(frame=f, slot="R1", team=1, alliance="red", x_m=robot[0], y_m=robot[1], status="detected")
                       for f in range(0, 1200, 10)])
    al = d.alliance.iloc[0]
    out = EV.assign(d, pose, tr.assign(alliance=al))
    assert (out["assign"] == "ok").all() and out.d1.max() < 3
    assert EV.settle_pose(pose, d, tr)["blue"]["ok"]


def test_view_pass_gives_the_tracker_robots_only(monkeypatch, tmp_path):
    _, det, frame, robot = _stage_setup(monkeypatch, tmp_path)
    vp = V.ViewPass(det, V.match_views("m"), (0, 1199), (0, 1199), 16)
    for f in range(1200):
        if f % 3 == 0 or f in vp.tag_at:
            vp.add(f, frame(f))
    vp.finish(tmp_path / "m")
    doc = json.loads((tmp_path / "m" / "view_cameras.json").read_text())
    assert doc["boxes_found"] == 800 and 350 < doc["boxes_kept"] <= 400
    lay = V.match_views("m")
    assert set(lay["views"]) == {"blue", "blue2", "red"} and lay["masks"] == [tuple(doc["banner"])]
    log = {}
    o = V.observations("m", 0, 1199, 0.0, log, cut_sd=0.6, borrow=True, borrowed={})
    assert o is not None, log
    assert np.hypot(o.fx - robot[0], o.fy - robot[1]).max() < 0.1
    assert V.event_cameras("m", "cmp2026") == {} and V.event_camera_pool("m", "cmp2026") == {}


def _read_setup():
    from frc_vision_scout import identity as I

    half = sorted((n for n in I._WINDOW_XW if I._WINDOW_XW[n][1] < 0.6), key=lambda n: I._WINDOW_XW[n][0])
    return {"red": [1, 2, 3], "blue": [4, 5, 6]}, half[0], half[-1]


def _side_crops(frames, x0=400.0, **over):
    row = dict(view="blue", alliance="blue", conf=0.8, x0=x0, x1=x0 + 140, y0=940.0, y1=1040.0, bx=x0 + 70, by=1010.0)
    return pd.DataFrame([dict(row, frame=f, **over) for f in frames])


def _far_tracks(frames, team=5):
    return pd.DataFrame([dict(frame=f, slot="B1", team=team, alliance="blue", x_m=3.0, y_m=3.0, status="detected", u_px=0.0,
                              v_px=0.0, det_conf=0.9, x0=0.0, y0=0.0, x1=1.0, y1=1.0) for f in frames])


def test_a_partners_number_in_the_crop_does_not_count():
    from frc_vision_scout.identity_endview import end_reads, side_checks

    teams, left, right = _read_setup()
    c = {**_camera(*BLUE), "f0": 0, "f1": 100}
    me, partner = _side_crops((0, 10, 20)), _side_crops((0, 10), x0=290.0)                       # over my left side, two frames
    d = pd.concat([me, partner], ignore_index=True)
    items = [(0, left), (0, right), (1, left), (1, right), (2, left), (2, right)]
    S = np.zeros((6, 6))
    S[0, 3] = S[3, 3] = S[4, 3] = 20.0                        # best window: left, right, left
    sc = me.assign(pred=4, margin=12.0, slot="B1", slot_team=4, assign="ok")
    tr = _far_tracks((0, 10, 20), team=4)
    why = side_checks(sc, np.arange(3), d, S, items, teams, {"blue": c}, tr)
    assert why.tolist() == ["partner", "", ""]                # under the partner; beside it; no partner there
    assert [r["frame"] for r in end_reads(sc.assign(left_out=why), tr, 10.0)] == [10, 20]
    vote = side_checks(sc.assign(margin=4.2), np.arange(3), d, S, items, teams, {"blue": c}, tr)
    assert vote.tolist() == ["partner", "", ""]               # no read, but a vote for the name (identity_certainty.VOTE_LO)
    assert len(end_reads(sc, tr, 10.0)) == 3                  # the split layout has no such column: unchanged
    back = pd.read_csv(io.StringIO(sc.assign(left_out=why).to_csv(index=False)))      # from a file the empty ones are NaN
    assert back.left_out.isna().sum() == 2 and [(r["frame"], r["view"]) for r in end_reads(back, tr, 10.0)] == [(10, "blue"), (20, "blue")]


def test_a_lone_read_against_the_name_or_one_under_the_mark_does_not_count():
    from frc_vision_scout.identity_endview import side_checks

    teams, left, right = _read_setup()
    c = {**_camera(*BLUE), "f0": 0, "f1": 900}
    fr = (0, 200, 230, 500)
    d = _side_crops(fr)
    items = [(k, w) for k in range(4) for w in (left, right)]
    S = np.zeros((8, 6))
    sc = d.assign(pred=[4, 4, 4, 5], margin=12.0, slot="B1", slot_team=5, assign="ok")
    why = side_checks(sc, np.arange(4), d, S, items, teams, {"blue": c}, _far_tracks(fr))
    assert why.tolist() == ["lone", "", "", ""]               # 4 on robot 5: alone; twice within 2 s; its own number
    assert not any(side_checks(sc.assign(margin=4.2), np.arange(4), d, S, items, teams, {"blue": c}, _far_tracks(fr)))      # votes are weighed against each other, one alone is no harm
    x0, y0, x1, y1 = L.SIDE_VIEW_MARK
    d = _side_crops((0,), x0=float(x0) - 10)
    sc = d.assign(pred=5, margin=12.0, slot="B1", slot_team=5, assign="ok")
    assert side_checks(sc, np.arange(1), d, S[:2], items[:2], teams, {"blue": c}, _far_tracks((0,))).tolist() == ["graphic"]


def test_only_a_sideways_error_refuses_a_camera_from_three_tags():
    from frc_vision_scout.identity_endview import project
    from frc_vision_scout.view_tags import settle

    c = {**_camera(*BLUE), "f0": 0, "f1": 900, "method": "known_lens"}
    at, cam = np.array([2.6, 5.0]), np.array(BLUE[1][:2])
    ray = (at - cam) / np.hypot(*(at - cam))
    uv = np.repeat(project(c, np.array([[*at, 0.10]]))[0], 100, axis=0)
    pts = {"blue": (np.arange(100), uv)}

    def run(off, method="known_lens", seen=100):
        return settle({"blue": {**c, "method": method}}, pts, {f: (at + off)[None] if f < seen else np.array([[9.0, 1.0]]) for f in range(100)}, 60)["blue"]["ok"]

    side = np.array([-ray[1], ray[0]])
    assert run(1.2 * ray) and not run(0.6 * side)            # depth does not count, sideways does
    assert run(0.1 * side, seen=30)                          # robots only this view sees do not count against it
    assert not run(1.2 * ray, "two_tags") and not run(0.1 * side, "tolerant", seen=30)   # the weaker cameras: old limits


def test_a_crop_does_not_tie_to_a_robot_far_behind_it():
    from frc_vision_scout.identity_endview import assign, project

    c = {**_camera(*BLUE), "f0": 0, "f1": 900, "method": "known_lens"}
    cam, near = np.array(BLUE[1][:2]), np.array([2.2, 5.0])
    behind = cam + 1.5 * (near - cam)
    (u, v), = project(c, np.array([[*near, 0.10]]))[0] + SV.RECTS["blue"][:2]
    d = _side_crops((0, 10)).assign(bx=u, by=v, x0=u - 70, x1=u + 70)
    tr = pd.DataFrame([dict(frame=f, slot="B1", team=5, alliance="blue", x_m=p[0], y_m=p[1], status="detected") for f, p in ((0, near), (10, behind))])
    a = assign(d, {"blue": c}, tr)
    assert a["assign"].tolist() == ["ok", "depth"] and a.d1.iloc[1] < 84     # in the picture both are close enough
    plain = {k: x for k, x in c.items() if k != "rect"}                         # the split layout: as it was
    from frc_vision_scout import identity_endview as EV
    x0, y0 = EV.VIEWS["blue"][0] - SV.RECTS["blue"][0], EV.VIEWS["blue"][1] - SV.RECTS["blue"][1]
    assert assign(d.assign(bx=u + x0, by=v + y0), {"blue": plain}, tr)["assign"].tolist() == ["ok", "ok"]


def test_crops_that_tie_to_no_robot_are_read_for_the_team_check(monkeypatch, tmp_path):
    from frc_vision_scout import identity as I, track_views as TV
    from frc_vision_scout.identity_endview import project

    EV, _, _, robot = _stage_setup(monkeypatch, tmp_path)
    from frc_vision_scout import config
    monkeypatch.setattr(config, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(config, "use_match", lambda m: 30.0)
    d, crops, pose, tm = EV.detect_and_pose("m", 0, 1199)
    al = d.alliance.iloc[0]
    tr = pd.DataFrame([dict(frame=f, slot="R1", team=2 if al == "red" else 5, alliance=al, status="detected", u_px=1.0, v_px=1.0, det_conf=0.9, x0=0.0, y0=0.0,
                            x1=9.0, y1=9.0, x_m=robot[0] + (0 if f < 600 else 6.0), y_m=robot[1]) for f in range(0, 1200, 10)])
    asked = []

    def scores(reader, dd, cc, wset, batch):
        asked.append(len(dd))
        S = np.zeros((2 * len(dd), 6))
        S[::2, 1 if al == "red" else 4] = 30.0                # every crop's first window reads the alliance's second number
        w = next(iter(I._WINDOW_XW))
        return S, [(j, w) for j in range(len(dd)) for _ in range(2)], {"model_calls_s": 0.0}

    monkeypatch.setattr(I, "score_windows", scores)
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    s = {"end_margin": 10.0, "windows": "few4", "end_tied": 1, "batch": 8, "endview_tracks": ""}
    reads, meta = EV.run("m", None, teams, s, {}, tracks=tr, end_data=(d, crops, pose, tm))
    assert asked == [len(d)] and meta["crops_tied"] < len(d)              # after frame 600 the tracked robot is elsewhere
    assert reads and max(r["frame"] for r in reads) < 600                 # such a crop is never a read
    er = TV.load_end_reads("m", 0, 1199)
    assert er is not None and er.frame.max() > 600                        # but it is there for the team check


def test_headings_know_a_view_whose_camera_moved(monkeypatch, tmp_path):
    from frc_vision_scout import headings as H

    _, det, frame, _ = _stage_setup(monkeypatch, tmp_path)
    vp = V.ViewPass(det, V.match_views("m"), (0, 1199), (0, 1199), 16)
    for f in range(1200):
        if f % 3 == 0 or f in vp.tag_at:
            vp.add(f, frame(f))
    vp.finish(tmp_path / "m")
    T = pd.DataFrame(dict(frame=[3], cam=[2], bu=[300.0], bv=[1000.0], ppm=[100.0]))
    c = H.Cutter("m", T)                                       # "blue2" is in the match's views
    assert set(c.rect) == {0, 1, 2}
    c.add(3, frame(3))
    assert c.tiles[0].std() > 0


def test_end_views_without_a_card(monkeypatch):
    """On a Mac or a processor the detector has only its ordinary path (detect_crops); and a band of any height is filled up to whole 32 rows."""
    from frc_vision_scout import identity_endview as EV
    from frc_vision_scout.detect import NAMES

    row = dict(x0=1200.0, y0=20.0, x1=1300.0, y1=90.0, conf=0.7, alliance=NAMES[1], bx=1250.0, by=70.0)

    class Fast:
        def _detect_batch_fast(self, fs):
            return [np.array([[row["x0"], row["y0"], row["x1"], row["y1"], row["conf"], 1, row["bx"], row["by"]]]) for _ in fs]

    class Plain:
        fast = False

        def detect_crops(self, fs, y):
            return [[{**row, "y0": row["y0"] + y, "y1": row["y1"] + y, "by": row["by"] + y}] for _ in fs]

    out = []
    for det in (Fast(), Plain()):
        ev = EV.EndViews.__new__(EV.EndViews)
        ev.det, ev.geo, ev.network_s, ev.rows, ev.crops = det, {"split": (955, 965), "hidden": [], "rows": (540, 1080), "side": False}, 0.0, [], []
        ev.buf_i, ev.buf_f = [(5, np.zeros((1080, 1920, 3), np.uint8))], [np.zeros((544, 1920, 3), np.uint8)]
        ev._flush()
        out.append(ev.rows)
    assert out[0] == out[1] and out[0][0]["y0"] == 560.0 and out[0][0]["view"] == "blue"

    from frc_vision_scout import layout as L

    pads = []
    for a, b in ((704, 1080), (700, 1060), (696, 1080)):
        place = types.SimpleNamespace(rects=SV.RECTS, band=(a, b), left="blue")
        monkeypatch.setattr(SV, "place_of", lambda spec, p=place: p)
        monkeypatch.setattr(L, "match_spec", lambda m: CMP)
        g = EV.geometry("m")
        pads.append(g["pad"])
        assert (b - a + g["pad"]) % 32 == 0
    assert pads == [8, 24, 0]
