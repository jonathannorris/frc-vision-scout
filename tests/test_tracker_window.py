"""The tracker's window (since 18 Dec 2026, experiments 61 and 63): a lead-in of 2 s before the match start, never
before frame 0, for stitching and slot order only; nothing tracked or launched after the last match frame; tracks.csv
from the match start. And video.iter_frames numbers frames truthfully when asked to start before the video.
Run: python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py tests/test_tracker_window.py"""
import json
import tempfile
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from frc_vision_scout import config as cfg
from frc_vision_scout import match_window as MW
from frc_vision_scout import shots as S
from frc_vision_scout import track
from frc_vision_scout import track_appearance as TA
from frc_vision_scout import video


class _Patch:
    def __init__(self):
        self.undo = []

    def setattr(self, obj, name, v):
        self.undo.append((obj, name, getattr(obj, name)))
        setattr(obj, name, v)

    def close(self):
        for obj, name, v in reversed(self.undo):
            setattr(obj, name, v)


# ============================================================================ video.iter_frames
N_VID = 40


def _video(path: Path) -> Path:
    """A small MJPG video whose frame i is a flat grey of level 5 * i (so a frame says which one it is)."""
    import cv2

    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30.0, (64, 48))
    assert w.isOpened()
    for i in range(N_VID):
        w.write(np.full((48, 64, 3), 5 * i, np.uint8))
    w.release()
    return path


def _which(frame) -> int:
    return int(round(float(frame.mean()) / 5))


def _with_video(fn):
    p = _Patch()
    try:
        with tempfile.TemporaryDirectory() as td:
            vp = _video(Path(td) / "v.avi")
            p.setattr(video, "video_path", lambda m: vp)
            p.setattr(video, "video_frame_step", lambda m: 1)
            p.setattr(video, "match_spec", lambda m: SimpleNamespace(standard=True, later=None))
            return fn()
    finally:
        p.close()


def test_iter_frames_numbers_frames_truthfully_from_a_negative_start():
    def run():
        # the bug of experiment 61: start=-5 decoded frame 0 and called it -5
        got = [(i, _which(f)) for i, f in video.iter_frames("t", start=-5, stop=6)]
        assert got == [(k, k) for k in range(6)], got
        # a positive start seeks as before
        assert [(i, _which(f)) for i, f in video.iter_frames("t", start=7, stop=10)] == [(7, 7), (8, 8), (9, 9)]
        # the step keeps its phase from the requested start: start -3, step 2 -> frames -3, -1, 1, 3, ... -> 1, 3, 5
        assert [i for i, _ in video.iter_frames("t", step=2, start=-3, stop=7)] == [1, 3, 5]
        assert [i for i, f in video.iter_frames("t", step=2, start=-3, stop=7)] == \
            [_which(f) for _, f in video.iter_frames("t", step=2, start=-3, stop=7)]
        # a window wholly before the video yields nothing; stop past the end stops at the last frame
        assert list(video.iter_frames("t", start=-10, stop=0)) == []
        assert [i for i, _ in video.iter_frames("t", start=N_VID - 2, stop=N_VID + 50)] == [N_VID - 2, N_VID - 1]
        assert video.first_frame(-53) == 0 and video.first_frame(0) == 0 and video.first_frame(12) == 12
    _with_video(run)


def test_read_frame_refuses_a_frame_before_the_video():
    def run():
        assert _which(video.read_frame("t", 4)) == 4
        try:
            video.read_frame("t", -1)
        except IndexError:
            return
        raise AssertionError("read_frame(-1) returned a frame")
    _with_video(run)


# ============================================================================ the window rule
def test_track_window_lead_in_clamped_and_end_at_the_last_match_frame():
    ev = {"match_start": 100, "match_end": 5000}
    f_lo, f_end, log = track.track_window(ev, 6000)
    assert (f_lo, f_end) == (40, 4999) and log["lead_in_frames"] == 60 and log["first_written_frame"] == 100
    # lead-in clamped at the first video frame (experiment 61: 141 published matches start under 60 frames in)
    for ms, lo in ((59, 0), (15, 0), (0, 0), (-10, 0), (60, 0), (61, 1)):
        f_lo, f_end, log = track.track_window({"match_start": ms, "match_end": ms + 4900}, 6000)
        assert f_lo == lo and f_lo >= 0, (ms, f_lo)
        assert log["first_written_frame"] == max(ms, 0) and log["lead_in_frames"] == ms - lo
    # the end is match_window.py's last frame (the export's cut), also when the video ends before the buzzer
    for me, n in ((5000, 6000), (5000, 5000), (5000, 4800), (5000, None)):
        f_end = track.track_window({"match_start": 100, "match_end": me}, n)[1]
        win = MW.match_window({"match_start": 100, "match_end": me}, n or me)[0]
        assert f_end == win["last_frame"] == min(me, n or me) - 1, (me, n, f_end)
    # no window: a clear error, not a negative range
    try:
        track.track_window({"match_start": 5000, "match_end": 100}, 6000)
    except RuntimeError:
        pass
    else:
        raise AssertionError("an end before the start was accepted")


def test_appearance_cache_decoded_from_before_frame_0_is_recomputed():
    """A cache written with the old negative lead-in (range starting below 0) holds features cut from the wrong
    frames: it is not reused even when its range covers the new window."""
    p = _Patch()
    try:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            p.setattr(cfg, "WORK_DIR", td / "work")
            m = "t"
            p.setattr(TA, "video_path", lambda mid: td)      # (the frames are made up)
            det = pd.DataFrame({"det_id": [0, 1], "frame": [0, 2], "conf": [0.9, 0.9], "x0": [10.0, 10.0],
                                "y0": [10.0, 10.0], "x1": [40.0, 40.0], "y1": [40.0, 40.0],
                                "bx": [25.0, 25.0], "by": [35.0, 35.0]})
            p.setattr(TA, "load_detections", lambda mid: det.copy())
            decoded = []

            def frames(mid, start=0, stop=None, step=1):
                decoded.append((start, stop))
                rng = np.random.default_rng(1)
                for i in range(max(0, start), stop):
                    yield i, rng.integers(0, 255, (48, 64, 3), dtype=np.uint8)
            p.setattr(TA, "iter_frames", frames)
            path = cfg.work_dir(m, "track") / "appearance.npz"
            keys = np.array([[0, 250, 350], [2, 250, 350]], np.int64)
            F = np.ones((2, 42), np.float32)
            np.savez_compressed(path, keys=keys, feat=F, range=np.array([-45, 100]), version=TA.FEATURE_VERSION)
            assert TA.cache_misnumbered([-45, 100]) and not TA.cache_misnumbered([0, 100])
            TA.load_or_compute_features(m, det, 0, 10)
            assert decoded == [(0, 11)], decoded          # recomputed from frame 0
            z = np.load(path)
            assert list(z["range"]) == [0, 10]
            # a cache that starts at or after frame 0 and covers the window is reused (no decode)
            TA.load_or_compute_features(m, det, 0, 8)
            assert decoded == [(0, 11)], decoded
    finally:
        p.close()


# ============================================================================ tracker end to end (synthetic)
def _camera():
    import cv2

    from frc_vision_scout.field import Camera
    C = np.array([8.3, 27.0, 5.5])
    z = np.array([8.27, 4.03, 0.0]) - C
    z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.stack([x, y, z])
    rvec, _ = cv2.Rodrigues(R)
    return Camera(rvec.ravel(), -R @ C, 2000.0, 2000.0, 960.0, 270.0, np.zeros(4))


START = {"R1": (13.5, 1.5), "R2": (13.5, 4.0), "R3": (13.5, 6.5), "B1": (3.0, 1.5), "B2": (3.0, 4.0),
         "B3": (3.0, 6.5)}


def _robot_xy(s, f):
    x0, y0 = START[s]
    v = 0.01 if s[0] == "B" else -0.01      # m per frame (0.3 m/s), toward the centre
    return x0 + v * max(0, f), y0


def _run_tracker(match_start: int, match_end: int, n_video: int):
    """track.run on six synthetic robots detected in EVERY video frame (also before the start and after the
    buzzer); returns (tracks.csv, track_report.json, detection frames handed to the tracker)."""
    from frc_vision_scout.field import Calibration

    cal = Calibration("t", _camera(), {})
    rows = []
    for f in range(n_video):
        for s in track.SLOTS:
            if s == "B3" and f % 50 in (7, 8):   # a few short gaps, as real detections have
                continue
            x, y = _robot_xy(s, f)
            (u, v), = cal.field_to_image(np.array([[x, y, track.BUMPER_H]]))
            rows.append(dict(frame=f, x0=u - 30, y0=v - 50, x1=u + 30, y1=v + 10,
                             alliance="red" if s[0] == "R" else "blue", conf=0.9, bx=u, by=v))
    det = pd.DataFrame(rows)
    seen = {}
    p = _Patch()
    try:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            m = "testmatch_window"
            p.setattr(cfg, "OUT_DIR", td / "out")
            p.setattr(cfg, "WORK_DIR", td / "work")
            p.setattr(cfg, "DATA_DIR", td / "data")
            cfg._FPS_CACHE[m] = 30
            od = cfg.out_dir(m)
            (od / "overlay_summary.json").write_text(json.dumps({
                "events": {"match_start": match_start, "auto_end": match_start + 100,
                           "teleop_start": match_start + 120, "match_end": match_end},
                "teams": {"red": [11, 12, 13], "blue": [21, 22, 23]}, "frames_total": n_video}))
            (od / "bumper_reads.json").write_text(json.dumps([]))
            pd.DataFrame(dict(frame=range(n_video), phase="teleop", shift_num=0, red_fuel=0, blue_fuel=0)).to_csv(
                od / "overlay.csv", index=False)

            def load(mid):
                return det.copy()
            p.setattr(track, "load_detections", load)
            p.setattr(track, "load_calibration", lambda mid: cal)
            orig = track.prepare_detections

            def prep(mid, f_lo, f_hi, *a, **k):
                seen["window"] = (f_lo, f_hi)
                return orig(mid, f_lo, f_hi, *a, **k)
            p.setattr(track, "prepare_detections", prep)
            track.run(m, use_appearance=False, sheet=False, auto_identity=False, position_offset=0.0)
            tr = pd.read_csv(od / "tracks.csv")
            rep = json.loads((od / "track_report.json").read_text())
            seen["summary"] = pd.read_csv(od / "robot_summary.csv")
            return tr, rep, seen
    finally:
        p.close()
        cfg._FPS_CACHE.pop("testmatch_window", None)


def test_tracker_writes_the_match_only_with_a_lead_in_inside_the_video():
    ms, me, n = 100, 400, 520          # detections run 120 frames past the buzzer (people walking on, frozen robots)
    tr, rep, seen = _run_tracker(ms, me, n)
    assert seen["window"] == (40, me - 1)                  # 2 s lead-in for stitching; nothing after the buzzer
    assert tr.frame.min() == ms and tr.frame.max() == me - 1   # records start at the match start, end at the buzzer
    assert (tr.groupby("frame").size() == 6).all() and tr.frame.nunique() == me - ms
    win = rep["pipeline_log"]["track_window"]
    assert win["rule"] == MW.RULE and win["first_tracked_frame"] == 40 and win["last_tracked_frame"] == me - 1
    assert rep["pipeline_log"]["end_frame"] == me - 1
    # slot order from the start positions: far side first
    first = tr[tr.frame == ms].set_index("slot")
    assert first.loc["R1", "y_m"] < first.loc["R2", "y_m"] < first.loc["R3", "y_m"]


def test_robot_summary_reads_the_written_tracks():
    """robot_summary.csv is computed from the rows tracks.csv holds (rounded to 1 mm, 1 mm/s), as before the stall
    cut: experiment 85 found the summary taken from the unrounded rows, 0.1 m off in some distances"""
    from frc_vision_scout import track_report as TR
    got = {}
    orig = TR.robot_summary

    def spy(mid, tr, ev, **k):
        got["tr"] = tr.copy()
        return orig(mid, tr, ev, **k)
    p = _Patch()
    try:
        p.setattr(TR, "robot_summary", spy)
        tr, rep, seen = _run_tracker(100, 400, 520)
    finally:
        p.close()
    a = got["tr"].sort_values(["frame", "slot"]).reset_index(drop=True)
    b = tr.sort_values(["frame", "slot"]).reset_index(drop=True)
    for c in ("x_m", "y_m", "speed_mps"):
        assert np.array_equal(a[c].to_numpy(float), b[c].to_numpy(float)), c


def test_tracker_runs_with_a_cut_beside_a_hold_that_was_not_cut():
    """a match with one cut and also a held clock the rule did not cut (its record has no frames: 2026oncmp2_qm46,
    "picture not frozen for the clock's delay") tracks, and the report lists both records (experiment 85 part 2:
    the tracker stopped with KeyError 'first_frame' there)"""
    from frc_vision_scout import stalls as ST
    cut = {"kind": "stall_rewind", "period": "teleop", "first_frame": 200, "end_frame": 230, "frames": 30,
           "frozen": [200, 220], "rewind_frame": 220, "offset_frames": 30, "how": "test", "applied": True}
    held = {"kind": "stall_pause", "period": "teleop", "applied": False, "frozen": [300, 310],
            "clock": {"held_value": 50.0, "next_value": 49.0, "held_from": 295, "next_tick": 330, "delay_frames": 5},
            "note": "picture not frozen for the clock's delay"}
    res = {"rule": ST.RULE, "applied": True, "reason": "", "stalls": [held, cut], "cuts": [[200, 230]], "unseen": [],
           "cut_frames": 30, "cut_s": 1.0, "notes": [], "fps": 30}
    p = _Patch()
    try:
        p.setattr(ST, "for_match", lambda mid, od=None: res)
        tr, rep, seen = _run_tracker(100, 400, 520)
    finally:
        p.close()
    got = rep["pipeline_log"]["broadcast_stalls"]["stalls"]
    assert [x["first_frame"] for x in got] == [None, 200] and got[1]["offset_frames"] == 30
    assert tr.frame.min() == 100 and tr.frame.max() == 399 and tr.frame.nunique() == 300   # video frames, cut held


def test_tracker_lead_in_clamped_when_the_video_starts_late():
    for ms in (15, -10):               # 0.5 s into the video (like 2026oncmp2_qm85), and before the video
        me, n = ms + 300, ms + 420
        tr, rep, seen = _run_tracker(ms, me, n)
        assert seen["window"] == (0, me - 1), (ms, seen)
        assert tr.frame.min() == max(ms, 0) and tr.frame.max() == me - 1, ms
        assert rep["pipeline_log"]["track_window"]["lead_in_frames"] == ms - 0


# ============================================================================ shots: nothing launched after the buzzer
def _launch_row(lf, slot):
    return dict(launch_frame=lf, t=lf / 30.0, slot=slot, team=None, alliance="", u0=1.0, v0=2.0, target="own_hub",
                end_frame=lf + 30, u1=3.0, v1=4.0, n_points=8, conf=0.5, land_zone="", candidates=slot,
                best_slot=slot, unassigned_reason="", dchi2=9.0, hub_margin=20.0, rms_px=1.0, first_frame=lf + 4,
                parts=1, launch_x=0.0, launch_y=0.0, launch_z=0.5, vx=1.0, vy=0.0, vz=5.0, speed_mps=5.1,
                apex_m=2.0, hub_dist_m=np.nan, land_x=8.0, land_y=4.0, extrap_s=0.0, launcher_status="detected",
                launcher_coast_frames=0, stream_px=np.nan, dupes=0)


def test_no_launch_after_the_last_match_frame_and_balls_in_flight_are_followed():
    ms, me, n = 100, 400, 700
    tracks = pd.DataFrame([dict(frame=f, t=f / 30.0, slot=s, team=11 + i, alliance="red" if s[0] == "R" else "blue",
                                x_m=START[s][0], y_m=START[s][1], status="detected")
                           for f in range(ms, me) for i, s in enumerate(track.SLOTS)])
    tracks["team"] = tracks["team"].astype("Int64")
    flights = [_launch_row(me - 40, "B1"), _launch_row(me - 2, "R1"),   # in the match (the second lands after it)
               _launch_row(me, "R2"), _launch_row(me + 3, "B2")]       # launched at or after the buzzer
    seen = {}
    p = _Patch()
    try:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            m = "testmatch_shots_window"
            p.setattr(cfg, "OUT_DIR", td / "out")
            cfg._FPS_CACHE[m] = 30
            (cfg.out_dir(m) / "overlay_summary.json").write_text(json.dumps({
                "events": {"match_start": ms, "auto_end": ms + 100, "teleop_start": ms + 120, "match_end": me},
                "frames_total": n}))
            p.setattr(S, "load_calibration", lambda mid: None)
            p.setattr(S, "RayModel", lambda cal: None)
            p.setattr(S, "load_tracks", lambda mid: tracks.copy())

            def extract(mid, f_start, f_stop, rm, rob, verbose=True):
                seen.update(f_start=f_start, f_stop=f_stop, tail=rob.tail,
                            in_range=[rob.in_range(f) for f in (ms, me - 1, me + 20, f_stop - 1, f_stop)])
                return [], {}
            p.setattr(S, "extract", extract)
            p.setattr(S, "merge_fragments", lambda frags, rm, rob, cal: [dict(r) for r in flights])
            p.setattr(S, "rolling", lambda fl, rm: False)
            p.setattr(S.FAST, "enabled", lambda opt: False)
            p.setattr(S, "classify", lambda fl, rob, rm, hf=None: fl)
            p.setattr(S, "resolve_by_stream", lambda fl, rows, cal: None)
            L, stats = S.detect_launches(m, verbose=False)
    finally:
        p.close()
        cfg._FPS_CACHE.pop("testmatch_shots_window", None)
    tail = int(round(S.FLIGHT_TAIL_S * 30))
    # the ball stream runs past the last tracked frame so balls in flight at the buzzer are still seen
    assert seen["f_start"] == ms and seen["f_stop"] == me + tail and seen["tail"] == tail
    assert seen["in_range"] == [True, True, True, True, False]
    # launches after the last match frame (me - 1) are not recorded; the in-match ones keep their robot
    assert list(L.launch_frame) == [me - 40, me - 2] and list(L.slot) == ["B1", "R1"]
    assert stats["match_window"] == {"last_match_frame": me - 1, "after_buzzer_launches_dropped": 2,
                                     "after_buzzer_attributed_dropped": 2}   # inside DISABLED_SLACK: still credited
    # the same cut as the export: match_window keeps exactly these launch frames
    win = MW.match_window({"match_start": ms, "match_end": me}, n)[0]
    assert all(win["first_frame"] <= f <= win["last_frame"] for f in L.launch_frame)
    assert not any(win["first_frame"] <= r["launch_frame"] <= win["last_frame"] for r in flights[2:])


def test_a_cut_changes_nothing_beside_it(tmp_path, monkeypatch):
    """The replay's flights are gone before one of them can settle an ambiguous flight after the cut, and a robot last seen just before the cut was not
    lost for the length of it."""
    from frc_vision_scout import stalls as ST

    m, fm = "testmatch_cut", ST.FrameMap([(150, 330)])
    monkeypatch.setattr(ST, "frame_map", lambda mid: fm)
    monkeypatch.setattr(ST, "for_match", lambda mid: {"stalls": []})
    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path)
    monkeypatch.setitem(cfg._FPS_CACHE, m, 30)
    (cfg.out_dir(m) / "overlay_summary.json").write_text(json.dumps({"events": dict(match_start=0, auto_end=50, teleop_start=60, match_end=400)}))
    tracks = pd.DataFrame([dict(frame=f, slot=s, team=1, alliance="red" if s[0] == "R" else "blue", x_m=2.0, y_m=2.0,
                                status="coasted" if s == "B1" and 140 <= f < 345 else "detected") for f in range(400) for s in track.SLOTS])
    rob = S.RobotTable(tracks, fm)
    assert rob.age["B1"][149] == 10 and rob.age["B1"][335] == 10 and S.RobotTable(tracks).age["B1"][155] == 16
    monkeypatch.setattr(S, "load_calibration", lambda mid: None)
    monkeypatch.setattr(S, "RayModel", lambda cal: None)
    monkeypatch.setattr(S, "load_tracks", lambda mid: tracks.copy())
    monkeypatch.setattr(S, "extract", lambda *a, **k: ([], {}))
    monkeypatch.setattr(S, "merge_fragments", lambda *a: [_launch_row(f, s) for f, s in ((100, "R1"), (320, "R2"), (335, "R3"))])
    monkeypatch.setattr(S, "rolling", lambda fl, rm: False)
    monkeypatch.setattr(S.FAST, "enabled", lambda opt: False)
    monkeypatch.setattr(S, "classify", lambda fl, rob, rm, hf=None: fl)
    asked = []
    monkeypatch.setattr(S, "resolve_by_stream", lambda fl, rows, cal: asked.append([r["launch_frame"] for r in rows]))
    L, stats = S.detect_launches(m, verbose=False)
    assert asked == [[100, 335]] and list(L.launch_frame) == [100, 335] and stats["broadcast_stalls"]["launches_in_cuts_dropped"] == 1


def test_robot_table_tail_only_widens_where_ball_tracklets_may_start():
    tracks = pd.DataFrame([dict(frame=f, slot=s, team=1, alliance="red", x_m=1.0 + f, y_m=2.0, status="detected")
                           for f in range(10, 20) for s in track.SLOTS])
    rob = S.RobotTable(tracks)
    assert rob.tail == 0 and rob.in_range(19) and not rob.in_range(20)
    rob.tail = 5
    assert rob.in_range(24) and not rob.in_range(25) and not rob.in_range(9)
    # robot positions after the last tracked frame are held there
    assert rob.xy_fn("R1")(np.array([19, 23]))[:, 0].tolist() == [20.0, 20.0]


@mock.patch.dict("os.environ", {"FRC_FUEL_FROM_VIEWS": "0"})      # tracks without the columns the counted attempts need
def test_fuel_reads_the_counter_past_the_tracks_and_robots_hold_their_place():
    """the tracks now end on the last frame before the buzzer; the score bar still counts balls after it (2026oncmp2
    sf6m1: blue +14 on the buzzer frame; 2026ontor qm15 blue: its final reading 5.0 s after it), so
    fuel.load_inputs reads the counter FINAL_MAX_S past it (match_time_v2)"""
    from frc_vision_scout import fuel as F
    from frc_vision_scout import overlay as O
    from frc_vision_scout.match_window import FINAL_MAX_S
    ms, me, n_ov = 10, 100, 700
    tail = int(round(FINAL_MAX_S * cfg.FPS))
    late = me + int(round(7.0 * cfg.FPS))                                              # 7 s after the buzzer
    tr = pd.DataFrame([dict(frame=f, t=f / cfg.FPS, slot=s, team=1000 + i, alliance="red" if s[0] == "R" else "blue",
                            x_m=1.0 + 0.01 * f, y_m=2.0 + i) for f in range(ms, me) for i, s in enumerate(track.SLOTS)])
    red = (np.where(np.arange(n_ov) >= 50, 5, 0) + np.where(np.arange(n_ov) >= me, 14, 0)   # +14 at the buzzer
           + np.where(np.arange(n_ov) >= late, 3, 0))                                      # +3 at 7 s
    ov = pd.DataFrame(dict(frame=np.arange(n_ov), red_fuel=red, blue_fuel=0, red_arrow=True, blue_arrow=True))
    L = pd.DataFrame([dict(launch_frame=60, target="own_hub", unassigned_reason="", slot="R1")])
    undo = [(O, "load_overlay", O.load_overlay), (O, "load_summary", O.load_summary), (S, "load_launches", S.load_launches),
            (S, "load_shooting", S.load_shooting), (cfg, "OUT_DIR", cfg.OUT_DIR)]
    try:
        with tempfile.TemporaryDirectory() as td:
            cfg.OUT_DIR = Path(td)
            (Path(td) / "m1").mkdir()
            tr.to_csv(Path(td) / "m1" / "tracks.csv", index=False)
            O.load_overlay = lambda m: ov
            O.load_summary = lambda m: {"events": {"match_start": ms, "auto_end": 40, "teleop_start": 45,
                                                   "match_end": me},
                                        "shift_changes": [{"shift": 1, "frame": 50}, {"shift": 2, "frame": 70}]}
            S.load_launches = lambda m: L
            S.load_shooting = lambda m: pd.DataFrame()
            inp = F.load_inputs("m1")
            assert (inp.f0, inp.f1) == (ms, me - 1 + tail) and inp.n == me - ms + tail
            assert inp.counter["red"][-1] == 22 and inp.inc["red"].sum() == 22          # the balls after it counted
            xy = inp.extra["xy"]["R1"]
            assert len(xy) == inp.n and (xy[me - ms:] == xy[me - ms - 1]).all()           # held after the tracks
            m = inp.tracks_meta
            assert len(m) == 6 * inp.n and m.frame.max() == inp.f1
            after = m[m.frame > me - 1].groupby("slot").team.agg(set).to_dict()
            assert after == {s: {v} for s, v in m[m.frame == me - 1].set_index("slot").team.items()}
            assert inp.extra["tracks_last"] == me - 1
            assert F.held(np.zeros((0, 2)), 3).shape == (3, 2) and np.isnan(F.held(np.zeros((0, 2)), 3)).all()
    finally:
        for obj, k, v in undo:
            setattr(obj, k, v)


def test_fuel_timelines_and_plot_keep_the_tracked_frames_when_the_counter_runs_past_them():
    """fuel reads the counter past the last tracked frame; the per-frame timelines (and fuel.png) stay on the
    tracked frames, so the exporter sees fuel_timeline.csv cover the frames of tracks.csv"""
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    import test_fuel_range as FR
    from frc_vision_scout import fuel as F
    from frc_vision_scout.fuel_plot import plot_fuel
    inp = FR._mixed()
    est = F.attribute(inp, F.Config(), FR.KP)
    rb = F.range_bounds(inp, est)
    rf = F.robot_tables(inp, {"est": est}, est.med_lag, rb)[0]
    last = inp.f1 - 150
    inp.extra["tracks_last"] = last
    tl, atl = F.timelines(inp, {"est": est}, rb)
    assert tl.frame.max() == last and atl.frame.max() == last and len(tl) == 6 * (last + 1)
    with tempfile.TemporaryDirectory() as td:
        plot_fuel(inp, tl, atl, rf, Path(td) / "fuel.png")
        assert (Path(td) / "fuel.png").stat().st_size > 0



def test_colours_that_do_not_fit_are_made_again_once(tmp_path, monkeypatch):
    """Boxes without a feature (too small) never match: the file used to be deleted and made again without end. Without the video it must stay."""
    import pytest

    m = "t"
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(cfg, "VIDEO_DIR", tmp_path)
    monkeypatch.delenv("FRC_NAS_DIR", raising=False)
    det = pd.DataFrame({"det_id": range(4), "frame": [0, 2, 4, 6], "conf": 0.9, "x0": 10.0, "y0": 10.0, "x1": [40.0, 15.0, 15.0, 15.0],
                        "y1": 40.0, "bx": 25.0, "by": 35.0})
    monkeypatch.setattr(TA, "load_detections", lambda mid: det.copy())
    decoded = []

    def frames(mid, start=0, stop=None, step=1):
        decoded.append(start)
        for i in range(start, stop):
            yield i, np.random.default_rng(1).integers(0, 255, (48, 64, 3), dtype=np.uint8)
    monkeypatch.setattr(TA, "iter_frames", frames)
    path = cfg.work_dir(m, "track") / "appearance.npz"
    np.savez_compressed(path, keys=np.array([[0, 1, 1]], np.int64), feat=np.ones((1, 42), np.float32), range=np.array([0, 100]), version=TA.FEATURE_VERSION)
    before = path.read_bytes()
    with pytest.raises(RuntimeError, match="no video"):
        TA.load_or_compute_features(m, det, 0, 10)
    assert path.read_bytes() == before and not decoded
    (tmp_path / f"{m}.mp4").write_bytes(b"video")
    assert set(TA.load_or_compute_features(m, det, 0, 10)) == {0} and decoded == [0]
    assert [f.name for f in path.parent.iterdir()] == ["appearance.npz"]


def test_a_match_without_a_single_robot_in_sight_says_so(monkeypatch):
    import pytest

    monkeypatch.setattr(track, "video_frames", lambda m: 520)      # detections only before the match
    with pytest.raises(RuntimeError, match="no robot seen"):
        _run_tracker(100, 400, 30)


def test_the_check_of_the_hand_reads_knows_who_played(monkeypatch):
    """read_holdout: as many robots as played, and pieces that are one robot seen twice stay apart, as in the solve it checks."""
    from frc_vision_scout import track_milp

    asked = []
    monkeypatch.setattr(track_milp, "solve", lambda tr, tl, d, a, b, comm, *x, extra_pairs=None, **k: asked.append((comm, extra_pairs)) or {})
    played = [("red", 1), ("red", 2), ("blue", 4), ("blue", 5), ("blue", 6)]
    track.read_holdout([], None, pd.DataFrame(columns=["frame", "bx", "by", "fx", "fy", "conf", "p_red"], dtype=float), 0, 9, played, [], {}, None, False, [(3, 7)])
    assert all([al for al, _ in c] == ["red"] * 2 + ["blue"] * 3 and p == [(3, 7)] for c, p in asked) and len(asked) == 3


def test_the_check_of_the_hand_reads_survives_two_pieces_read_alike():
    """By the strict rules two of red's three robots may not have either piece read as team 1, and one robot is left without any."""
    from test_track_joint import FULL, pieces

    d, tr = pieces([(0, 299, 2, 3, 1, 1.0), (0, 299, 14, 13, 6, 1.0), (0, 299, 8, 9, 2, 1.0)] + FULL[2:])
    d["det_id"] = np.arange(len(d))
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    reads = [{"frame": f, "u": d.bx[tr[t]["dets"][f]], "v": d.by[tr[t]["dets"][f]], "team": 1} for t in (0, 1) for f in (10, 40)]
    got = track.read_holdout(tr, track.summarise_tracklets(tr, d), d, 0, 299, [(al, t) for al in teams for t in teams[al]], reads, teams, None, False)
    assert got["train_half_0"]["n_train_reads"] == 4 and got["no_reads_baseline"]["n"] == 4


def test_the_rates_are_per_second_at_any_frame_rate(monkeypatch):
    monkeypatch.setattr(S.cfg, "FPS", 25.0)
    one = np.zeros(200)
    one[100] = 1
    r = S.box_rate(one)
    assert r.max() == 1 and (r > 0).sum() == 25         # one attempt in a second; it was 0.83 over 1.2 s


def test_a_window_shorter_than_the_rates_window():
    n = 12
    one = np.zeros(n)
    one[4] = 1
    long = np.zeros(200)
    long[4] = 1
    assert len(S.box_rate(one)) == n and np.array_equal(S.box_rate(one), S.box_rate(long)[:n])
    L = pd.DataFrame(dict(launch_frame=[104], conf=[0.5]))
    assert np.allclose(S._mean_conf(L, n, 100), 0.5)
