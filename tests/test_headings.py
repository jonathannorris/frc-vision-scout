"""Robot headings (headings.py): geometry, smoothing, linking, the option and the export key. No torch, no video."""
import json

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import headings as H


def test_on_by_default(monkeypatch):
    monkeypatch.delenv(H.ENV, raising=False)
    assert H.enabled()
    monkeypatch.setenv(H.ENV, "0")
    assert not H.enabled() and H.looker_or_none() is None
    assert H.run_extra("no_such_match") is False
    monkeypatch.setenv(H.ENV, "1")
    assert H.enabled()
    monkeypatch.setenv(H.ENV, "maybe")
    with pytest.raises(ValueError):
        H.enabled()


def test_missing_weights_give_a_message_and_no_angle(monkeypatch, tmp_path, capsys):
    from frc_vision_scout import config

    monkeypatch.setattr(config, "OUT_DIR", tmp_path)
    monkeypatch.setenv("FRC_HEADINGS_WEIGHTS", str(tmp_path / "none.pt"))
    monkeypatch.setattr(H, "looks_current", lambda m: False)
    (tmp_path / "any").mkdir()
    (tmp_path / "any" / H.CSV_FILE).write_text("of an earlier run")
    for v in ("", "1"):
        monkeypatch.setenv(H.ENV, v)
        assert H.run_extra("any") is True and H.looker_or_none() is None
        assert "none.pt" in capsys.readouterr().out
    assert not (tmp_path / "any" / H.CSV_FILE).exists()
    with pytest.raises(FileNotFoundError):      # the module's own command stops
        H.require_weights()


@pytest.mark.parametrize("system,mps,setting,asked,want", [
    ("darwin", True, None, None, "mps"), ("darwin", False, None, None, "cpu"), ("linux", True, None, None, "cpu"),
    ("darwin", True, "cpu", None, "cpu"), ("darwin", True, None, "cpu", "cpu"), ("linux", False, "cuda:0", None, "cuda:0")])
def test_where_the_networks_run(monkeypatch, tmp_path, system, mps, setting, asked, want):
    """A Mac's own graphics without being asked; on a PC nothing changes: unset stays the processor."""
    import sys

    import torch

    monkeypatch.setattr(sys, "platform", system)
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: mps)
    monkeypatch.delenv("FRC_DETECT_DEVICE", raising=False)
    if setting:
        monkeypatch.setenv("FRC_DETECT_DEVICE", setting)
    monkeypatch.setenv("FRC_HEADINGS_WEIGHTS", str(tmp_path / "w.pt"))
    (tmp_path / "w.pt").write_bytes(b"x")
    monkeypatch.setattr(torch, "load", lambda *a, **k: {"field": {}, "view": {}})
    monkeypatch.setattr(H, "widths", lambda d: None)

    class Net:
        load_state_dict = eval = lambda self, *a: self
        to = lambda self, d: moved.append(d)

    moved = []
    monkeypatch.setattr(H, "build_net", lambda w: Net())
    monkeypatch.setattr(H, "_fuse", lambda n: n)
    assert H.Looker(asked).device == want and moved == [want, want]


def test_the_detectors_cpu_flag_holds_for_the_headings_too():
    from frc_vision_scout import batch

    assert batch.cpu_only("cpu") == {"FRC_DETECT_DEVICE": "cpu"}
    assert batch.cpu_only(None) == batch.cpu_only("auto") == batch.cpu_only("cuda:0") == batch.cpu_only("mps") == {}


def test_camera_round_trip():
    C = H.Cam(dict(rvec=[0, 2.38, -2.03], tvec=[8.5, 1.24, 25.9], fx=2022, fy=2035, cx=934, cy=143, k=[.0995, 1.19, .163]))
    xy = np.array([[3.0, 2.0], [8.0, 4.0], [14.0, 7.0]])
    uv = C.project(np.c_[xy, np.full(3, H.Z_POINT)])
    assert np.abs(C.to_plane(uv, H.Z_POINT) - xy).max() < 1e-3


def profile(rel, width=4.0):
    d = H.wrap180(np.arange(H.NB) * 3.0 - rel)
    p = np.exp(-.5 * (d / width) ** 2)
    return p / p.sum()


def track_of(true, az, step=6, miss=()):
    n = len(true)
    E = np.zeros((n, H.NB))
    see = [i for i in range(n) if i not in miss]
    E[see] = H._evidence(np.array([profile(true[i] - az[i]) for i in see]), np.array([az[i] for i in see]), step)
    return H.summary(*H.smooth(E, step / 30))


def test_follows_a_turning_robot_and_its_front():
    t = np.arange(60) / 5.0
    true, az = 30 + 70 * t, 200 + 3 * t           # turning 70 deg/s, several times round
    a, sure, q, fp = track_of(true, az, miss=(20, 21, 40))
    assert np.abs(H.wrap180(a + 90 * q - true)).max() < 4
    assert sure[[i for i in range(60) if i not in (20, 21, 40)]].min() >= H.ANGLE_SURE
    assert fp.min() > .95


def test_angle_just_below_a_quarter_turn():
    """89.6 deg must not come out as 0 deg of the wrong quarter"""
    for true in (89.6, 0.4, 179.7, 359.8):
        a, _, q, _ = track_of(np.full(10, true), np.zeros(10))
        assert np.abs(H.wrap180(a + 90 * q - true)).max() < 2
        assert ((a >= 0) & (a < 90)).all()


def test_wrong_front_in_one_look_does_not_flip_the_track():
    true = np.full(30, 40.0)
    E = H._evidence(np.array([profile(130 if i == 12 else 40) for i in range(30)]), np.zeros(30), 6)
    a, _, q, _ = H.summary(*H.smooth(E, .2))
    assert (q == 0).all() and np.abs(a - 40).max() < 3


def test_no_turn_faster_than_a_robot_can_make():
    """half a match of front 0, then clear looks a quarter turn away 0.2 s later: the course may not jump"""
    true = np.r_[np.full(50, 30.0), np.full(50, 120.0)]
    a, _, q, _ = track_of(true, np.zeros(100))
    assert np.abs(H.wrap180(np.diff(a + 90 * q))).max() <= H.TURN_MAX * .2 + 6


def test_a_parked_robot_is_one_picture():
    f, still = np.arange(0, 600, 6), np.zeros((100, 2))
    n = H._news(f, np.full(100, 20.0) + np.tile([0, 5], 50), still)
    assert n[0] == 1 and (n[1:] == H.STILL).all()
    assert (H._news(f, np.full(100, 20.0), np.c_[np.arange(100) * .3, np.zeros(100)]) == 1).all()


def test_support_falls_where_the_looks_disagree():
    f = np.arange(0, 6000, 6)
    n, z = len(f), np.zeros(len(f), int)
    xy, own = np.c_[np.arange(n) * .3, np.zeros(n)], np.where(f < 3000, 10.0, 100.0)
    s = H.support(f, z, xy, np.full(n, 10.0), own, np.ones(n), np.full(n, 10.0), 6, 30.0)
    assert s[:300].min() > .9 and s[-300:].max() < .1


def test_widths_come_from_the_weights():
    assert H.widths(H.build_net((40, 72, 128, 192)).state_dict()) == (40, 72, 128, 192)


def test_fronts_file_default_and_untrusted_team(tmp_path, monkeypatch):
    p = tmp_path / "fronts.json"
    p.write_text('{"version": "r1", "default": {"turn": 0, "settled": true}, "teams": {"9": {"turn": 0, "settled": false}}}')
    monkeypatch.setenv("FRC_HEADINGS_FRONTS", str(p))
    f = H.load_fronts()
    assert H.team_front(f, "1114") == (0, True) and H.team_front(f, "9") == (0, False)
    assert H.team_front({}, "1114") == (0, False)               # no file: never a sure front
    assert H.load_fronts(H.WEIGHTS) == {} and H.load_fronts(H.FIRST_WEIGHTS) == f     # made for the first network
    p.write_text('{"version": "r2", "weights": "%s", "teams": {}}' % H.WEIGHTS)
    assert H.load_fronts(H.WEIGHTS)["version"] == "r2" and H.team_front(H.load_fronts(H.WEIGHTS), "1114") == (0, False)


def test_any_team_at_a_tested_event_but_not_an_unsteady_one(tmp_path, monkeypatch):
    p = tmp_path / "fronts.json"
    p.write_text('{"weights": "%s", "events": {"2026arc": {"turn": 0, "settled": true}}, '
                 '"teams": {"7": {"turn": 0, "settled": true}, "9": {"turn": 0, "settled": false}}}' % H.WEIGHTS)
    monkeypatch.setenv("FRC_HEADINGS_FRONTS", str(p))
    f = H.load_fronts(H.WEIGHTS)
    assert H.team_front(f, "123", "2026arc") == (0, True)                  # tested event: any team
    assert H.team_front(f, "123", "2026onwin") == (0, False)               # elsewhere: only a team that was read
    assert H.team_front(f, "7", "2026onwin") == (0, True)
    assert H.team_front(f, "9", "2026arc") == (0, False)                   # listed as not steady: nowhere


def test_link_needs_the_same_colour_and_a_clear_nearest():
    tr = pd.DataFrame([(6, "R1", "red", 3.0, 3.0), (6, "R2", "red", 3.4, 3.0), (6, "R3", "red", 9.0, 3.0),
                       (6, "B1", "blue", 9.1, 3.0)], columns=["frame", "slot", "alliance", "x_m", "y_m"])
    xy = np.array([[9.2, 3.1], [3.2, 3.0], [9.2, 3.1], [3.0, 7.0]])
    s = H.link(np.full(4, 6), np.array([0, 0, 1, 0]), np.zeros(4, int), xy, tr)
    assert s.tolist() == [2, -1, 3, -1]           # R3; between R1 and R2: nobody's; B1; nobody there


def test_export_key(tmp_path):
    assert H.export_fields(H.SLOTS, tmp_path) is None
    D = pd.DataFrame([(120, "R1", 10.2, 1, "f", 2, 1, .99), (126, "R1", 89.8, 1, "fr", 3, 0, .6),
                      (138, "R1", 5.0, 0, "f", 0, 0, .4)],
                     columns=["frame", "slot", "angle", "sure", "cams", "quarter", "front_sure", "front_p"])
    D.to_csv(tmp_path / H.CSV_FILE, index=False)
    (tmp_path / H.REPORT_FILE).write_text(json.dumps({"first_frame": 120, "step": 6}))
    h = H.export_fields(H.SLOTS, tmp_path)
    assert h == {"f0": 120, "step": 6, "robots": {"R1": {"deg": [190, 0, None, 5], "sure": "fa-u"}}}


def test_trim_leaves_the_key_alone():
    from frc_vision_scout.match_window import slice_track

    assert "headings" not in slice_track({"x": [1, 2, 3], "status": "ddd"}, 1, 2)


def test_stored_pictures_come_back(tmp_path):
    cv2 = pytest.importorskip("cv2")
    import pickle

    T = pd.DataFrame(dict(frame=[3, 6, 9, 12], cam=0))
    X = np.random.default_rng(0).integers(0, 255, (4, H.TILE_H, H.TILE_W, 3), np.uint8)
    jpg = [cv2.imencode(".jpg", x)[1].tobytes() for x in X]
    with open(tmp_path / f"m{H.CROPS_SUFFIX}", "wb") as f:
        pickle.dump({"format": 1, "info": {"step": 3}, "table": {c: T[c].to_numpy() for c in T}, "jpg": jpg}, f)
    t, x, info = H.load_crops("m", tmp_path, 6)
    assert t.frame.tolist() == [6, 12] and x.shape == (2, H.TILE_H, H.TILE_W, 3) and info["step"] == 6
    with pytest.raises(ValueError):
        H.load_crops("m", tmp_path, 4)


def test_the_grid_meets_the_view_pass(tmp_path, monkeypatch):
    """a view pass that starts at frame 100 has detections on 100, 103, ..: never on a frame divisible by 6 only"""
    from frc_vision_scout import config as cfg
    from frc_vision_scout import views as V

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path)
    d = tmp_path / "m"
    d.mkdir()
    (d / "overlay_summary.json").write_text(json.dumps({"events": {
        "match_start": 400, "auto_end": 900, "teleop_start": 990, "match_end": 1000}}))
    cal = dict(rvec=[0, 2.38, -2.03], tvec=[8.5, 1.24, 25.9], fx=2022, fy=2035, cx=934, cy=143, k=[.0995, 1.19, .163])
    (d / "calibration.json").write_text(json.dumps({"camera": cal}))
    pd.DataFrame(dict(frame=range(380, 1010), x0=900., y0=200., x1=1000., y1=270., alliance="red", conf=.9, bx=950.,
                      by=250.)).to_csv(d / "detections.csv", index=False)
    T, info = H.boxes("m", 6, views=False)
    lo = V.window(400, 1000)[0]
    assert info["phase"] == lo % V.VIEW_STEP == 1
    assert T.frame.min() >= 400 and T.frame.max() < 1000 and len(T) == 100
    assert ((T.frame - lo) % V.VIEW_STEP == 0).all()
    with pytest.raises(ValueError):
        H.boxes("m", 5)


def test_the_pictures_of_a_broadcast_stall_say_nothing(tmp_path, monkeypatch):
    """The track stands still through a replay while the replay shows the robot turned: the seconds before and after keep their own angle."""
    import json

    from frc_vision_scout import config as cfg, stalls as ST

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")
    fr = np.arange(0, 240, 6)
    turned = (fr >= 90) & (fr < 180)
    p = np.zeros((len(fr), 120), np.uint8)
    p[np.arange(len(fr)), np.where(turned, 15, 0)] = 255                       # 45 degrees in the replay, else 0
    H.looks_path("m").parent.mkdir(parents=True)
    n = len(fr)
    np.savez(H.looks_path("m"), p=p, meta=json.dumps({"start": 0, "end": 240, "step": 6, "weights": "w", "sha256": ""}), frame=fr, cam=np.zeros(n, int), al=np.zeros(n, int),
             x=np.full(n, 4.0), y=np.full(n, 4.0), az=np.zeros(n), ppm=np.full(n, 90.0), conf=np.ones(n))
    pd.DataFrame({"frame": np.arange(240), "t": np.arange(240) / 30, "slot": "R1", "team": 1, "alliance": "red", "x_m": 4.0, "y_m": 4.0}).to_csv(cfg.out_dir("m") / "tracks.csv", index=False)

    def track(cuts, unseen=()):
        monkeypatch.setattr(ST, "frame_map", lambda m, od=None: ST.FrameMap(cuts, unseen))
        D, rep = H.track("m", write=False)
        return D, rep["looks_on_a_robot"]

    D, on = track([(90, 180)])
    assert on == 25 and D.frame.tolist() == [f for f in fr if not 90 <= f < 180]
    off = np.abs((D.angle + 45) % 90 - 45)
    assert off.max() < 1.5
    D, _ = track([], [(90, 180)])                                              # a frozen picture kept as match time: no angle where only it was seen
    assert D.frame[(D.frame >= 90 + 30) & (D.frame < 180 - 30)].empty and (np.abs((D.angle + 45) % 90 - 45) < 1.5).all()


def test_a_robot_cut_off_where_the_picture_of_a_view_ends_is_not_looked_at(tmp_path, monkeypatch):
    """Chesapeake shows the upper 335 rows of the alliance views, black below: what ends at row 875 has its bumper cut away."""
    from frc_vision_scout import config as cfg, layout as L, views as V

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path)
    d = tmp_path / "m"
    d.mkdir()
    (d / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 400, "auto_end": 900, "teleop_start": 990, "match_end": 1000}}))
    (d / "calibration.json").write_text(json.dumps({"camera": dict(rvec=[0, 2.38, -2.03], tvec=[8.5, 1.24, 25.9], fx=2022, fy=2035, cx=934, cy=143, k=[.0995, 1.19, .163])}))
    pd.DataFrame(columns=V.COLUMNS).to_csv(d / "detections.csv", index=False)
    cam = dict(ok=True, rms_px=1.0, K=[[672, 0, 478], [0, 672, 270], [0, 0, 1]], dist=[-0.364, 0.094, 0, 0, 0],
               rvec=[0.4916, 1.9402, -1.8412], tvec=[9.16, 0.7027, 15.6947], camera_xyz_m=[16.07, 8.49, 0.73])
    (d / V.CAMERAS_FILE).write_text(json.dumps({"layout": "split", "views": {}, "cameras": {"red": cam, "blue": {"ok": False}}}))
    pd.DataFrame([dict(frame=k, view="red", x0=400., y0=y - 110, x1=560., y1=y, alliance="red", conf=.9, bx=480., by=y - 15) for k, y in ((403, 860.), (409, 875.), (415, 888.))],
                 columns=V.COLUMNS).to_csv(d / V.DETECTIONS_FILE, index=False)
    for spec, want in ((L.COMPOSITES["large_low_views"], [860.]), (L.Spec(bar="large_top"), [860., 875., 888.])):
        (d / "match.json").write_text(json.dumps({"broadcast": spec.as_dict()}))
        assert H.boxes("m", 6)[0].y1.tolist() == want
