"""Placing the alliance-view cameras from few tags (view_tags.py, experiment 92)."""
import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import identity_endview as IE
from frc_vision_scout import view_tags as VT

SIZE = (956, 540)
MATCH = "2026onxyz_qm1"


def _camera(shift=0.05, f=672.0):
    """A camera near the library's blue end, not one of its own."""
    c = next(c for c in VT.library(MATCH) if c["event"] == "2026onwel" and c["end"] == "blue")
    return np.r_[f, c["k1"], c["k2"], np.array(c["rvec"]) + 0.01, np.array(c["tvec"]) + shift]


def _quads(p, tags=None):
    q = VT.expected(p, SIZE)
    return {t: x for t, x in q.items() if tags is None or t in tags}


def _reads(quads, frames=range(24), gamma=1.0, scale=2):
    """as the detector hands them on: it starts at the corner its pattern begins with, half a turn from the upright tag's (field_landmarks.named_corners)"""
    return [(k, gamma, scale, t, np.roll(q, 2, axis=0)) for k in frames for t, q in quads.items()]


def _off(fit, p):
    """largest distance (px) between hub and trench tags through the fit and through the true camera"""
    return max(np.linalg.norm(IE.project(fit, VT.object_points(t))[0] - q, axis=1).max() for t, q in _quads(p).items())


def test_switch(monkeypatch):
    monkeypatch.delenv(VT.ENV, raising=False)
    assert VT.enabled()
    monkeypatch.setenv(VT.ENV, "normal")
    assert not VT.enabled()
    monkeypatch.setenv(VT.ENV, "maybe")
    with pytest.raises(ValueError):
        VT.enabled()


def test_library_never_has_the_matches_own_event():
    assert VT.venue("2026onwel_qm7") == VT.venue("2026simwel_qm7") == "wel"
    assert VT.venue("2026oncmp1_qm1") == VT.venue("2026simcmp_f1m1") == "cmp"   # the provincials' fields count as one
    ev = lambda m: {c["event"] for c in VT.library(m)}
    assert "2026onwel" not in ev("2026simwel_qm7") and "2026onwat" in ev("2026simwel_qm7")
    assert not any("cmp" in e for e in ev("2026simcmp1_qm60"))


def test_a_frame_never_counts_twice():
    q = np.array([[10.0, 10], [30, 10], [30, 30], [10, 30]])
    # two frames, each read in both pictures at both scales: two frames, not usable
    r = [(k, g, s, 21, np.roll(q, 2, axis=0)) for k in (3, 4) for g in (1.0, 2.0) for s in (2, 3)]
    t = VT.pooled_tags([x for x in r if x[1] == 2.0])[21]
    assert t["n_detections"] == 2 and not VT.usable({21: t})
    t = VT.pooled_tags([x for x in r if not (x[1] == 1.0 and x[0] == 4)])[21]   # frame 3 normal twice, frame 4 dark only
    assert t["n_detections"] == 2 and t["how"] == "darkened"
    t = VT.pooled_tags(r + [(9, 2.0, 2, 21, q)])[21]   # the normal picture's four reads are enough: they stay as they are
    assert t["n_detections"] == 4 and t["how"] == "normal"
    # a tag usable in the normal picture keeps its corners whatever the darkened copy says
    far = q + 5
    t = VT.pooled_tags(_reads({21: q}, range(3)) + _reads({21: far}, range(3, 20), 2.0))[21]
    assert t["tl"] == [10.0, 10.0] and t["how"] == "normal"


def test_a_leaning_tags_corners_are_named_by_its_pattern():
    """a lower corner stands above an upper one: named by their place in the picture they came out one place off, and the tag was thrown out or bent the camera"""
    import cv2

    from frc_vision_scout import side_views as SV

    m = cv2.rotate(cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11), 10, 160), cv2.ROTATE_180)
    m = cv2.copyMakeBorder(m, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)
    for q in ([[300, 150], [340, 180], [336, 204], [296, 174]], [[300, 150], [380, 240], [376, 320], [296, 234]], [[300, 150], [360, 150], [360, 210], [300, 210]]):
        q = np.array(q, np.float32)                       # tl, tr, br, bl of the black square
        H = cv2.getPerspectiveTransform(np.array([[40, 40], [200, 40], [200, 200], [40, 200]], np.float32), q)
        pic = cv2.cvtColor(cv2.warpPerspective(m, H, (640, 420), flags=cv2.INTER_AREA, borderValue=128), cv2.COLOR_GRAY2BGR)
        got = [SV.read_tags(pic)[10], SV.read_tags_tolerant(pic)[10], np.array([VT.pooled_tags(VT.scan([pic])["reads"])[10][k] for k in VT.CORNERS])]
        assert all(np.abs(g - q).max() < 2.5 for g in got), (q, got)


def test_three_tags_with_the_other_events_lens():
    p = _camera()
    q = _quads(p)
    assert len(q) >= 4
    three = dict(sorted(q.items())[:3])
    fit = VT.decide({"ok": False, "why": "2 tags"}, _reads(three, gamma=2.0), [], MATCH, IE.solve_view, "split", SIZE)
    assert fit["ok"] and fit["method"] == "darkened" and fit["tags_darkened"] == sorted(three) and "normal_fit" not in fit
    assert _off(fit, p) < 3


def test_location_finds_the_unread_tags_and_ignores_other_squares():
    p = _camera()
    q = _quads(p)
    t0 = sorted(q)[0]
    rng = np.random.default_rng(1)
    junk = [np.array([[0, 0], [22, 0], [22, 22], [0, 22]]) + rng.uniform(0, 500, 2) for _ in range(25)]
    sq = [(k, x + rng.normal(0, 0.3, (4, 2))) for k in range(6) for x in [*(q[t] for t in q if t != t0), *junk]]
    fit = VT.decide({"ok": False}, _reads({t0: q[t0]}), sq, MATCH, IE.solve_view, "split", SIZE)
    assert fit["ok"] and fit["method"] == "location" and fit["tags_normal"] == [t0] and fit["tags_located"]
    assert _off(fit, p) < 4


def test_refusals():
    p = _camera()
    q = _quads(p)
    sq = [(k, x) for k in range(6) for x in q.values()]
    none = VT.decide({"ok": False, "why": "0 tags"}, [], sq, MATCH, IE.solve_view, "split", SIZE)
    assert not none["ok"] and none["tried"] == "no readable tag"      # the field looks the same from both ends
    t0 = sorted(q)[0]
    alone = VT.decide({"ok": False, "why": "1 tags"}, _reads({t0: q[t0]}), [], MATCH, IE.solve_view, "split", SIZE)
    assert not alone["ok"] and "location" in alone["tried"]
    moved = {t: x + (40 * (i % 2), 0) for i, (t, x) in enumerate(q.items())}   # tags that fit no camera
    bad = VT.decide({"ok": False, "why": "x"}, _reads(moved), [], MATCH, IE.solve_view, "split", SIZE)
    assert not bad["ok"] and "off their place" in bad["tried"]


def test_one_misread_tag_is_left_out():
    p = _camera()
    q = _quads(p)
    t0 = sorted(q)[-1]
    fit = VT.decide({"ok": False}, _reads({**q, t0: q[t0] + 25}), [], MATCH, IE.solve_view, "split", SIZE)
    assert fit["ok"] and fit["tag_left_out"] == t0 and _off(fit, p) < 3


def test_a_folding_lens_is_held_not_paid_for_with_a_tag(monkeypatch):
    p = _camera()
    q = _quads(p)
    real, seen = VT.check, []

    def check(fit, lib, size=SIZE):   # the first fit "folds"
        seen.append(fit)
        return VT.FOLDS if len(seen) == 1 else real(fit, lib, size)

    monkeypatch.setattr(VT, "check", check)
    fit, why = VT.fit_quads(q, VT.library(MATCH), SIZE)
    assert why is None and sorted(fit["tags"]) == sorted(q) and "tag_left_out" not in fit and _off(fit, p) < 3


def _robots(p, n=300):
    rng = np.random.default_rng(3)
    fit = VT.as_fit(p, _quads(p), SIZE)
    xy = np.c_[rng.uniform(1.5, 7, n), rng.uniform(1, 7, n)]
    uv, ok = IE.project(fit, np.c_[xy, np.full(n, 0.10)])
    k = ok & (uv[:, 0] > 0) & (uv[:, 0] < 956) & (uv[:, 1] > 0) & (uv[:, 1] < 540)
    return np.nonzero(k)[0], uv[k], {int(i): xy[i:i + 1] for i in np.nonzero(k)[0]}


def test_settle():
    p = _camera()
    new = {"ok": True, **VT.as_fit(p, _quads(p), SIZE), "method": "darkened"}
    off = p.copy()
    off[6:9] += (1.5, 0, 0)
    wrong = {"ok": True, **VT.as_fit(off, _quads(p), SIZE), "method": "darkened"}
    fr, uv, field = _robots(p)
    pts = {"blue": (fr, uv)}
    good = VT.settle({"blue": new}, pts, field, 60)["blue"]
    assert good["ok"] and good["agreement"]["med_m"] < 0.05
    assert not VT.settle({"blue": wrong}, pts, field, 60)["blue"]["ok"]
    # with a normal fit: whichever agrees better, and the normal one is left exactly as it was
    normal = {k: v for k, v in new.items() if k != "method"}
    back = VT.settle({"blue": {**wrong, "normal_fit": normal}}, pts, field, 60)["blue"]
    assert back["ok"] and back["method"] == "normal" and back["K"] == normal["K"] and back["tvec"] == normal["tvec"]
    keep = VT.settle({"blue": {**new, "normal_fit": {**wrong, "method": "normal"}}}, pts, field, 60)["blue"]
    assert keep["method"] == "darkened" and "normal_fit" not in keep
    # location without enough robots to compare is refused, readable tags are not; old files pass untouched
    few = {"blue": (fr[:10], uv[:10])}
    assert not VT.settle({"blue": {**new, "method": "location"}}, few, field, 60)["blue"]["ok"]
    assert VT.settle({"blue": new}, few, field, 60)["blue"]["ok"]
    assert VT.settle({"blue": normal, "red": {"ok": False, "why": "1 tags"}}, pts, field, 60) == \
        {"blue": normal, "red": {"ok": False, "why": "1 tags"}}


def test_settle_pose_from_tables():
    p = _camera()
    fr, uv, field = _robots(p)
    x0, y0 = IE.VIEWS["blue"][:2]
    d = pd.DataFrame(dict(frame=fr, view="blue", bx=uv[:, 0] + x0, by=uv[:, 1] + y0))
    d = d.assign(x0=d.bx.clip(x0 + 40, 1900) - 30, x1=d.bx.clip(x0 + 40, 1880) + 30, y0=d.by - 40, y1=d.by + 5)
    tr = pd.DataFrame([dict(frame=f, status="detected", x_m=v[0, 0], y_m=v[0, 1]) for f, v in field.items()])
    pose = {"blue": {"ok": True, **VT.as_fit(p, _quads(p), SIZE), "method": "darkened"}, "red": {"ok": False, "why": "0 tags"}}
    out = IE.settle_pose(pose, d, tr)
    assert out["blue"]["ok"] and out["blue"]["agreement"]["n"] > 60 and out["red"] == pose["red"]
    old = {"red": {"ok": False}, "blue": {"ok": True}}
    assert IE.settle_pose(old, d, tr) is old


def test_place_reads_glaring_tags_only_after_darkening(monkeypatch):
    """Real pixels: tags drawn through a camera, then the white bleeding into the black squares."""
    import cv2

    p = _camera()
    q = _quads(p)
    dic = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    img = np.full((540, 956), 120, np.uint8)
    for t, c in q.items():
        m = cv2.copyMakeBorder(cv2.rotate(cv2.aruco.generateImageMarker(dic, t, 80), cv2.ROTATE_180), 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
        H = cv2.getPerspectiveTransform(np.float32([[10, 10], [90, 10], [90, 90], [10, 90]]), np.float32(c + 0.0))
        w = cv2.warpPerspective(m, H, (956, 540), flags=cv2.INTER_AREA)
        k = cv2.warpPerspective(np.full_like(m, 255), H, (956, 540)) > 127
        img[k] = w[k]
    frames = [cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)] * 4
    fit, seen = VT.place(frames, MATCH, IE.solve_view)
    assert fit["ok"] and len(fit["tags"]) >= 3 and _off(fit, p) < 4
    monkeypatch.setenv(VT.ENV, "normal")
    old, seen2 = VT.place(frames, MATCH, IE.solve_view)
    assert old == IE.solve_view(seen2) and "method" not in old


def _place_of(p):
    import cv2

    return (-cv2.Rodrigues(p[3:6])[0].T @ p[6:9]).ravel().tolist()


def test_one_tag_is_enough_when_the_cameras_place_is_known():
    p, lib = _camera(), VT.library(MATCH)
    at = _place_of(p)
    far = [16.54 - at[0], 8.07 - at[1], at[2]]      # the other alliance's corner is offered too
    for tags in ((26,), (25,), (25, 26)):
        fit = VT.held_fit(_quads(p, tags), lib, [far, at], SIZE)
        assert VT.check(fit, lib, SIZE, min_tags=1) is None and VT.check(fit, lib, SIZE) is not None      # fewer than three tags: only this step may use it
        assert np.linalg.norm(np.subtract(fit["camera_xyz_m"], at)) < 0.1 and _off(fit, p) < 3.0, tags
    assert VT.held_fit(_quads(p, (26,)), lib, [[8.0, 4.0, 3.0]], SIZE) is None                  # no such camera stands there


def test_place_uses_the_events_places_last(monkeypatch):
    p = _camera()
    q = _quads(p, (26,))
    blank = np.zeros((4, 540, 956, 3), np.uint8)
    glare = lambda frames: {"reads": _reads(q, range(4), VT.GLARE_GAMMA), "squares": []}      # noqa: E731
    solve = lambda tags: {"ok": False, "why": f"{len(tags)} tags"}      # noqa: E731
    monkeypatch.setattr(VT, "scan", lambda frames: {"reads": [], "squares": []})
    monkeypatch.setattr(VT, "scan_glare", glare)
    monkeypatch.setattr(VT, "view_places", lambda m: [])
    assert not VT.place(blank, MATCH, solve, "split", SIZE)[0]["ok"]                              # one tag and no place: no camera, as before
    monkeypatch.setattr(VT, "view_places", lambda m: [_place_of(p)])
    fit = VT.place(blank, MATCH, solve, "split", SIZE)[0]
    assert fit["ok"] and fit["method"] == "place" and fit["glare"] and _off(fit, p) < 3.0
    out = VT.settle({"blue": fit}, {}, {}, 30)["blue"]                                            # and no robots to compare: not used
    assert not out["ok"] and "only 0 robots" in out["why"]


def test_glare_reading_sees_the_red_channel():
    """White that has run over a tag's black squares in blue and green, but not in red."""
    import cv2

    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    tag = cv2.copyMakeBorder(cv2.resize(cv2.aruco.generateImageMarker(d, 26, 8), (40, 40), interpolation=cv2.INTER_NEAREST), 8, 8, 8, 8, cv2.BORDER_CONSTANT, value=255)
    f = np.full((120, 160, 3), 60, np.uint8)
    f[30:86, 50:106] = np.dstack([np.full_like(tag, 255), np.full_like(tag, 250), np.where(tag > 0, 255, 150)])
    got = VT.scan_glare([f])
    assert {r[3] for r in got["reads"]} == {26}


def test_no_camera_is_borrowed_where_the_cameras_are_turned(tmp_path, monkeypatch):
    import json

    from frc_vision_scout import config as cfg, views

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path)
    monkeypatch.setenv(views.POOL_ENV, str(tmp_path))
    d = tmp_path / "2026xx_qm2"
    d.mkdir()
    (d / views.CAMERAS_FILE).write_text(json.dumps({"layout": "split", "cameras": {"blue": {"ok": True, "dist_ok": True, "camera_xyz_m": [1, 8, 1]}}}))
    monkeypatch.setattr(VT, "view_places", lambda m: [])
    assert set(views.event_camera_pool("2026xx_qm1", "split")) == set(views.event_cameras("2026xx_qm1", "split")) == {"blue"}
    monkeypatch.setattr(VT, "view_places", lambda m: [[1, 8, 1]])
    assert not views.event_camera_pool("2026xx_qm1", "split") and not views.event_cameras("2026xx_qm1", "split")


# ------------------------------------------------------------------ one search for everybody (Search)
def _drawn(p, noise=0, seed=0):
    """A view's picture with the tags the camera p shows."""
    import cv2

    dic = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    img = np.full((540, 956), 120, np.uint8)
    for t, c in _quads(p).items():
        m = cv2.copyMakeBorder(cv2.rotate(cv2.aruco.generateImageMarker(dic, t, 80), cv2.ROTATE_180), 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
        H = cv2.getPerspectiveTransform(np.float32([[10, 10], [90, 10], [90, 90], [10, 90]]), np.float32(c + 0.0))
        w, k = cv2.warpPerspective(m, H, (956, 540), flags=cv2.INTER_AREA), cv2.warpPerspective(np.full_like(m, 255), H, (956, 540)) > 127
        img[k] = w[k]
    img = np.clip(img + np.random.default_rng(seed).normal(0, noise, img.shape), 0, 255).astype(np.uint8)
    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)


def _counted(monkeypatch):
    real, n = VT.scan, []
    monkeypatch.setattr(VT, "scan", lambda frames, **k: n.append(len(frames)) or real(frames, **k))
    return n


@pytest.mark.parametrize("offload", ["", "off"])
def test_the_views_and_the_end_views_search_each_picture_once(monkeypatch, tmp_path, offload):
    """Alliance views and end views of one pass: the cameras each of them finds alone, from half the pictures and one search of each."""
    from frc_vision_scout import views as V
    from frc_vision_scout.layout import STANDARD

    monkeypatch.setenv("FRC_DETECT_OFFLOAD", offload)
    monkeypatch.setenv("FRC_VIEWS_HALF", "0")
    monkeypatch.setattr(IE, "geometry", lambda m: {"views": IE.VIEWS, "rows": (540, 1080), "pad": 4, "split": IE.SPLIT, "hidden": IE.OVERLAY, "side": False, "open": False})
    p, frames = _camera(), {}
    for i in range(0, 240, 10):
        frames[i] = np.zeros((1080, 1920, 3), np.uint8)
        frames[i][540:, 964:] = _drawn(p, 6, i)
        frames[i][540:, :956] = _drawn(p, 9, i + 1)

    class Det:
        fast = False
        detect_crops = staticmethod(lambda crops, y0: [[] for _ in crops])
        _detect_batch_fast = staticmethod(lambda crops: [np.zeros((0, 8), np.float32) for _ in crops])

    def run(shared):
        od = tmp_path / MATCH
        od.mkdir(exist_ok=True)
        at = (0, 230)
        n = _counted(monkeypatch)
        search = VT.Search() if shared else None
        vp = V.ViewPass(Det, V.layout_views(STANDARD), at, at, 16, search)
        ev = IE.EndViews(MATCH, *at, Det, search)
        for i, f in frames.items():
            g = f.copy()
            vp.add(i, g)
            ev.add(i, g)
            g[:] = 0                    # the frame is somebody else's afterwards
        vp.finish(od)
        pose = ev.finish()[2]
        return (od / V.CAMERAS_FILE).read_bytes(), repr(pose), sum(n)

    a, b = run(True), run(False)
    assert a[:2] == b[:2] and b'"ok": true' in a[0] and (a[2], b[2]) == (2 * 24, 2 * 2 * 24)


def test_one_scan_reads_what_detect_tags_reads(monkeypatch):
    from frc_vision_scout.field_landmarks import detect_tags

    monkeypatch.delenv(VT.ENV, raising=False)
    fr = [_drawn(_camera(), 25, i) for i in range(5)]
    seen = {}
    VT.place(fr, MATCH, lambda t: seen.update(got=t) or {"ok": False, "why": "x"})
    want = detect_tags(np.asarray(fr), scales=VT.SCALES)
    assert want and repr(seen["got"]) == repr(want) and list(seen["got"]) == list(want)
    whole = VT.scan(fr)
    one = VT.joined([VT.scan([f]) for f in fr])
    assert repr(whole) == repr(one) and whole["squares"]
