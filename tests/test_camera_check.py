"""Tests for the camera-fit checks that need no truth: the robots check (field.check_robots_on_field), the event check
(field.check_event_camera) and the batch verdict that stops a match whose fit fails (experiment 39).
Run: python tests/test_camera_check.py (prints ok) or with pytest."""
import json

import numpy as np

from frc_vision_scout import batch, field
from frc_vision_scout.field import FIELD_LENGTH as L, FIELD_WIDTH as W


def good_camera(y=30.0, z=8.0, f=2000.0):
    cam = field._look_at_camera([field.G.CENTER_X, y, z], [field.G.CENTER_X, field.G.CENTER_Y, 0.5], f)
    cam.k = field.RECTILINEAR_K.copy()
    return cam


def robots(cam, x=(0.6, L - 0.6), y=(0.9, W - 0.4), step=0.25, repeat=15):
    """Detections of robots that drove all over the field: (uv, conf, red, frame). The first 90 frames have the red
    robots at the red end (large x) and the blue robots at the blue end."""
    gx, gy = np.meshgrid(np.arange(x[0], x[1] + 1e-9, step), np.arange(y[0], y[1] + 1e-9, step))
    P = np.c_[gx.ravel(), gy.ravel(), np.full(gx.size, 0.10)]
    P = np.repeat(P, repeat, axis=0)
    start = np.array([[L - 2.0, 2.0, 0.10]] * 40 + [[2.0, 6.0, 0.10]] * 40)
    pts = np.vstack([start, P])
    red = np.r_[np.ones(40, bool), np.zeros(40, bool), pts[80:, 0] > L / 2]
    frame = np.r_[np.arange(80) % 60, 200 + np.arange(len(P)) // 6]
    return cam.project(pts), np.full(len(pts), 0.9), red, frame


def moved(cam, d=(0.0, 0.0, 0.0), f=1.0):
    C = cam.center + np.asarray(d, float)
    return field.Camera(cam.rvec.copy(), -cam.R @ C, cam.fx * f, cam.fy * f, cam.cx, cam.cy, cam.k.copy())


def test_robots_where_robots_can_be_pass():
    cam = good_camera()
    probs, num = field.check_robots_on_field(cam, *robots(cam))
    assert probs == [] and num["judged"] and num["wall_share"] == 0.0
    assert 14.5 < num["span_x_m"] < 15.45 and 6.0 < num["span_y_m"] < 7.0
    assert num["start_median_x_m"]["red"] > L / 2 > num["start_median_x_m"]["blue"]


def test_wrong_cameras_are_refused():
    cam = good_camera()
    det = robots(cam)
    for name, bad in (("3 m to the side", moved(cam, (3.0, 0, 0))), ("zoomed 20 % wrong", moved(cam, f=0.8)),
                      ("10 m nearer", moved(cam, (0, -10.0, 0))), ("3 m higher", moved(cam, (0, 0, 3.0)))):
        probs, num = field.check_robots_on_field(bad, *det)
        assert probs, name
    # a floor scaled down (robots cover too little of the width) is named as such
    probs, _ = field.check_robots_on_field(moved(cam, f=2.0), *det)
    assert any("scaled wrongly" in p for p in probs)


def test_swapped_field_ends_are_refused():
    cam = good_camera()
    uv, conf, red, frame = robots(cam)
    probs, num = field.check_robots_on_field(cam, uv, conf, ~red, frame)
    assert len(probs) == 1 and "ends are swapped" in probs[0]
    # one alliance alone in the wrong half is not enough (a late match start, 2026onwel_qm5)
    red2 = red.copy()
    red2[40:80] = True
    assert field.check_robots_on_field(cam, uv, conf, red2, frame)[0] == []


def test_a_parked_object_off_the_field_and_weak_detections_do_not_refuse():
    cam = good_camera()
    uv, conf, red, frame = robots(cam)
    n = len(uv) // 5   # 17 % of all detections on one spot 4 m beyond the blue wall (2026onham qm9 / qm10)
    cart = cam.project(np.array([[-4.0, 2.0, 0.10]])) + np.random.default_rng(0).normal(0, 1.0, (n, 2))
    weak = cam.project(np.c_[np.linspace(-3, 0, 400), np.full(400, -2.0), np.full(400, 0.10)])   # low confidence
    uv2 = np.vstack([uv, cart, weak])
    conf2 = np.r_[conf, np.full(n, 0.9), np.full(400, 0.4)]
    red2 = np.r_[red, np.zeros(n + 400, bool)]
    fr2 = np.r_[frame, np.linspace(frame.min(), frame.max(), n), np.full(400, 500.0)]
    probs, num = field.check_robots_on_field(cam, uv2, conf2, red2, fr2)
    assert probs == [] and num["wall_share"] < 0.02


def test_too_few_detections_are_not_judged():
    cam = good_camera()
    uv, conf, red, frame = robots(cam, step=1.5, repeat=15)
    probs, num = field.check_robots_on_field(moved(cam, (3.0, 0, 0)), uv, conf, red, frame)
    assert probs == [] and num["judged"] is False and "not judged" in num["note"]


def test_event_camera_check():
    cam = good_camera()
    assert field.check_event_camera(cam, {})[0] == []
    probs, num = field.check_event_camera(moved(cam, (0.5, 2.0, 0.5)), {"a": cam})   # valley scatter of a good fit
    assert probs == [] and num["nearest"] == "a" and num["limit_m"] == round(0.15 * (30.0 - field.G.CENTER_Y), 2)
    probs, num = field.check_event_camera(moved(cam, (0, -10.0, 0)), {"a": cam})
    assert probs and num["moved_m"] == 10.0
    # the nearest accepted fit counts: an event with two camera positions
    assert field.check_event_camera(moved(cam, (0, -10.0, 0)), {"a": cam, "b": moved(cam, (0, -9.0, 0))})[0] == []


def _status(robot_check=None):
    st = {"match": "2026test_qm1", "stages": {s: {"status": "ok"} for s in batch.STAGES},
          "info": {"calibration": {"root": "2026test_qm1"}}}
    if robot_check is not None:
        st["info"]["calibration_robot_check"] = robot_check
    return st


def test_verdict_stops_a_match_whose_fit_fails_the_robots_check():
    assert batch.verdict(_status(), None)[0] == "ok_no_identity"
    assert batch.verdict(_status({"passed": True, "problems": []}), None)[0] == "ok_no_identity"
    v, why = batch.verdict(_status({"passed": False, "problems": ["robots cover 4.09 m across"]}), None)
    assert v == "needs_calibration" and "robots cover 4.09 m" in why[0] and "--accept-robot-check" in why[0]
    ok = {"passed": False, "problems": ["x"], "accepted_by": "someone who looked"}
    assert batch.verdict(_status(ok), None)[0] == "ok_no_identity"


def _write_match(od, cam, det):
    uv, conf, red, frame = det
    od.mkdir(parents=True, exist_ok=True)
    (od / "calibration.json").write_text(json.dumps({"match_id": od.name, "camera": cam.to_dict()}))
    (od / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 0, "match_end": 10 ** 6}}))
    rows = ["frame,x0,y0,x1,y1,alliance,conf,bx,by"] + [
        f"{int(f)},{u - 20:.1f},{v - 20:.1f},{u + 20:.1f},{v + 5:.1f},{'red' if r else 'blue'},{c:.3f},{u:.1f},{v:.1f}"
        for (u, v), c, r, f in zip(uv, conf, red, frame)]
    (od / "detections.csv").write_text("\n".join(rows) + "\n")


def test_batch_robot_check_file_and_acceptance(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, "OUT_DIR", tmp_path)
    cam = good_camera()
    det = robots(cam)
    assert batch.camera_robot_check("2026test_qm9") is None            # nothing to judge
    _write_match(tmp_path / "2026test_qm1", cam, det)
    rc = batch.camera_robot_check("2026test_qm1")
    assert rc["passed"] and not batch.robot_check_stops(rc)
    assert json.loads((tmp_path / "2026test_qm1" / batch.ROBOT_CHECK_FILE).read_text())["passed"] is True
    _write_match(tmp_path / "2026test_qm2", moved(cam, (0, -10.0, 0)), det)
    rc = batch.camera_robot_check("2026test_qm2")
    assert rc["passed"] is False and rc["problems"] and batch.robot_check_stops(rc)
    # a person's acceptance is kept while the camera is the same one, and dropped when it changes
    p = tmp_path / "2026test_qm2" / batch.ROBOT_CHECK_FILE
    p.write_text(json.dumps({**json.loads(p.read_text()), "accepted_by": "tester"}))
    rc = batch.camera_robot_check("2026test_qm2")
    assert rc["accepted_by"] == "tester" and not batch.robot_check_stops(rc)
    _write_match(tmp_path / "2026test_qm2", moved(cam, (0, -9.0, 0)), det)
    rc = batch.camera_robot_check("2026test_qm2")
    assert "accepted_by" not in rc and batch.robot_check_stops(rc)


def test_lens_is_inverted_as_far_as_it_reaches():
    """Two wide lenses, fitted on real pictures. The first spreads the edge of the picture so much that Newton's method,
    started at the distorted angle, ran away from a root that exists at 54 degrees. The second turns back at 71 degrees:
    a pixel farther out than that has no ray, and must not come back from a wrong one as a place on the field."""
    for k in ([0.25571485, 0.43174881, -0.19703543], [-0.02877437, 0.03192463, -0.04635843]):
        turn = field._kb_turn(tuple(k))
        th = np.linspace(0.0, turn - 0.01, 2000)
        assert np.abs(field._kb_undistort(field._kb_distort(th, k), k) - th).max() < 1e-6
        out = field._kb_undistort(field._kb_distort(np.array([turn]), k) + np.linspace(0.001, 1.0, 200), k)
        assert np.isfinite(out).all() and np.abs(out - turn).max() < 1e-6
    assert np.isnan(field._kb_undistort(np.array([np.nan]), k)).all()


if __name__ == "__main__":
    import tempfile
    from pathlib import Path

    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            if fn.__code__.co_argcount:
                class MP:
                    def setattr(self, o, n, v):
                        setattr(o, n, v)
                with tempfile.TemporaryDirectory() as d:
                    fn(Path(d), MP())
            else:
                fn()
    print("ok")
