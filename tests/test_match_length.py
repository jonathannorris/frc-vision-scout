"""The record ends at the buzzer (experiment 101): a picture that freezes before the end and never comes back, a freeze that goes back less than a second,
and score bars stored before the rule. Synthetic clocks and boxes as in test_broadcast_stalls.py, numbers after 2026onwin qm46, qm30 and sf1m1."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import config as cfg
from frc_vision_scout import overlay as OV
from frc_vision_scout import stalls as ST

_s = importlib.util.spec_from_file_location("stall_cases", Path(__file__).with_name("test_broadcast_stalls.py"))
B = importlib.util.module_from_spec(_s)
_s.loader.exec_module(B)
FPS, TS = B.FPS, B.TS


@pytest.fixture(autouse=True)
def fps(monkeypatch):
    monkeypatch.setattr(cfg, "FPS", FPS)


def tail(ov, det, at, stands, after=200):
    """The picture of frame at - 1 stands for `stands` frames, then the recording shows a moment after the match (0:00, other boxes)."""
    ov, det = ov[ov.frame < at], det[det.frame < at]
    v, last = ov.timer_s.iloc[-1], det[det.frame == at - 1]
    more = pd.DataFrame({"frame": range(at, at + stands + after), "timer_s": [v] * stands + [0.0] * after, "red_score": 0, "blue_score": 0})
    d = pd.concat([last.assign(frame=f) if f < at + stands else last.assign(frame=f, x0=last.x0 + 300, x1=last.x1 + 300) for f in more.frame])
    return pd.concat([ov, more], ignore_index=True), pd.concat([det, d], ignore_index=True)


def end_of(ov, zero_at):
    ev = {"match_end": zero_at}
    OV._limit_end(ev, ov.timer_s.to_numpy(float), ov.frame.to_numpy(), TS, zero_at)
    return ev


def test_frozen_to_the_end_ends_when_the_clock_runs_out():
    ov, det, ev, _ = B.build()
    at = TS + 30 * 136 + 14                                   # 0:04 has shown for 14 frames when the picture stops
    ov, det = tail(ov, det, at, 234)
    e = end_of(ov, at + 234)
    assert e["match_end"] == TS + 30 * 140 and "0:04" in e["match_end_note"]      # not at 0:00, 4.3 s later
    r = ST.detect(ov, {**ev, "match_end": e["match_end"]}, FPS, det)
    assert r["cuts"] == [] and r["unseen"] == [[at, e["match_end"]]] and [s["kind"] for s in r["stalls"]] == ["freeze_end"]


def test_an_ordinary_end_and_a_skipped_end_stay():
    ov, _, _, _ = B.build()
    zero = int(ov.frame[(ov.frame > TS) & (ov.timer_s == 0)].iloc[0])
    assert end_of(ov, zero) == {"match_end": zero}
    ov2 = ov.copy()                                           # 0:13 and then the scene after the match: those seconds are not on the video
    cut = TS + 30 * 127 + 20
    ov2.loc[ov2.frame >= cut, "timer_s"] = 0.0
    assert end_of(ov2, cut) == {"match_end": cut}
    ov3 = ov.copy()                                           # a wrong 7 for five frames near the end is no reading
    ov3.loc[zero - 40:zero - 36, "timer_s"] = 7.0
    assert end_of(ov3, zero) == {"match_end": zero}


def test_a_stall_that_goes_back_near_the_end_keeps_its_end():
    at = TS + 30 * 137 + 10                                   # 0:03, frozen 8 s, then 2 s shown again: the clock's last run counts
    ov, _, _, _ = B.build([(at, "rewind", 240, 70)])
    zero = int(ov.frame[(ov.frame > at) & (ov.timer_s == 0)].iloc[0])
    assert end_of(ov, zero) == {"match_end": zero}


def test_a_freeze_that_goes_back_less_than_a_second_is_cut():
    at = TS + 30 * 25 + 27                                    # the last frames of a second: 24 frames back stay inside it, the clock never rises
    ov, det, ev, truth = B.build([(at, "rewind", 236, 24)])
    assert not ST.find_rewinds(ov.frame, ov.timer_s, TS, ev["match_end"], FPS)
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [list(truth[0])], (r["cuts"], truth)
    assert abs(ST.clock_check(ov, ev, FPS, r["cuts"])["teleop"]) <= 2


def test_a_paused_clock_with_standing_robots_is_not_cut():
    at = TS + 30 * 25 + 27                                    # clock held 8.5 s, the robots stand for 7.8 s of it and then drive on: a field stop
    ov, det, ev, _ = B.build([(at, "stop", 256, 0)], still=[(at, at + 235)])
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [], r["stalls"]


def test_stored_score_bars_are_brought_to_the_rule(tmp_path):
    ov, _, ev, _ = B.build()
    at = TS + 30 * 138 + 5
    ov, _ = tail(ov, pd.DataFrame({"frame": [at - 1], "x0": 0.0, "y0": 0.0, "x1": 9.0, "y1": 9.0}), at, 240)
    zero = at + 240
    ov["phase"] = np.where(ov.frame < TS, "auto", np.where(ov.frame < zero, "teleop", "post"))
    ov.to_csv(tmp_path / "overlay.csv", index=False)
    s = {"events": {**ev, "match_end": zero}, "events_t": {"match_end": round(zero / FPS, 3)}, "frames_in_match": 1000}
    (tmp_path / "overlay_summary.json").write_text(json.dumps(s))
    c = OV.recheck_end(tmp_path)
    want = TS + 30 * 140
    assert (c["from"], c["to"]) == (zero, want)
    n, t = json.loads((tmp_path / "overlay_summary.json").read_text()), pd.read_csv(tmp_path / "overlay.csv")
    assert n["events"]["match_end"] == want and n["events_t"]["match_end"] == round(want / FPS, 3) and n["frames_in_match"] == 1000 - (zero - want)
    assert (t.phase[t.frame >= want] == "post").all() and (t.phase[(t.frame >= TS) & (t.frame < want)] == "teleop").all()
    assert OV.recheck_end(tmp_path) is None                   # a second time changes nothing


def test_auto_ends_before_teleop_starts(tmp_path):
    """2026onham_qm37: the bar is unreadable from 0:04 of auto until teleop's 2:19, so auto seemed to end after teleop had begun."""
    ov, _, ev, _ = B.build()
    ov.loc[(ov.frame > 490) & (ov.frame < TS + 30), "timer_s"] = np.nan        # 0:04 came up at frame 480
    d, e = OV.derive_phases(ov.assign(shift_num=np.nan))
    assert (e["auto_end"], e["teleop_start"]) == (600, TS) and (d.phase[(d.frame >= 600) & (d.frame < TS)] == "transition").all()
    zero = e["match_end"]
    ov["phase"] = np.where(ov.frame < TS + 30, "auto", np.where(ov.frame < zero, "teleop", "post"))
    ov.to_csv(tmp_path / "overlay.csv", index=False)
    s = {"events": {"match_start": 0, "auto_end": TS + 30, "teleop_start": TS, "match_end": zero}, "events_t": {"match_end": round(zero / FPS, 3)}}
    (tmp_path / "overlay_summary.json").write_text(json.dumps(s))
    OV.recheck_end(tmp_path)
    n, t = json.loads((tmp_path / "overlay_summary.json").read_text()), pd.read_csv(tmp_path / "overlay.csv")
    assert n["events"]["auto_end"] == 600 and n["events"]["match_end"] == zero and list(t.phase) == list(d.phase)


def test_a_replay_behind_a_frozen_score_bar_is_cut():
    """2026onham_qm33: the score bar stands at 0:57 for 40 s while the match goes on; the picture's freeze and replay lie behind it, so the clock shows neither."""
    at = TS + 30 * 100 + 10
    ov, det, ev, truth = B.build([(at, "rewind", 240, 66)])
    a, b = TS + 30 * 83, at + 306 + 200                       # the bar stands from 0:57 until well after the replay
    ov.loc[(ov.frame >= a) & (ov.frame < b), "timer_s"] = 57.0
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [list(truth[0])], (r["cuts"], truth)


def test_a_clock_that_skips_the_first_teleop_value():
    """2026vtbur_qm59: 0:00 and 2:20 were read, but the picture jumped a second and 2:19 stood for 3 frames only; the match had no teleop and no end."""
    n = 30
    t = [np.nan] * 60 + [20.0] * n + [v for v in range(19, 0, -1) for _ in range(n)] + [0.0] + [140.0] * 175 + [139.0] * 3 + [v for v in range(138, 0, -1) for _ in range(n)] + [0.0] * 90
    df = pd.DataFrame({"frame": range(len(t)), "timer_s": t, "shift_num": np.nan, "red_score": 0, "blue_score": 0})
    _, ev = OV.derive_phases(df)
    f138 = t.index(138.0)
    assert ev["match_start"] == 60 and ev["auto_end"] == t.index(0.0) and ev["teleop_start"] == f138 - 60 and ev["match_end"] == f138 + 138 * n
    assert "not read" in ev["clock_only_note"]


def test_a_video_that_starts_in_auto_and_lost_0_19_of_teleop_too():
    """the bar gone for the last 20 s: with no 0:19 anywhere the match had no start, though auto's countdown was read from 0:12 on"""
    ov, _, _, _ = B.build()
    ov = ov[ov.frame >= 230].assign(frame=lambda d: d.frame - 230, shift_num=np.nan).reset_index(drop=True)      # 0:12 comes up at frame 240 of the match
    whole = OV.derive_phases(ov)[1]
    ov.loc[ov.timer_s == 19, "timer_s"] = np.nan
    e = OV.derive_phases(ov)[1]
    assert e["match_start"] == whole["match_start"] == -230 and "video starts during auto" in e["match_start_note"] and e["teleop_start"] == whole["teleop_start"]


def test_a_video_that_starts_within_the_first_second_of_the_match():
    """115 published matches (98 of 2026mrcmp) had match_start 0, up to 1.8 s late: frame 0 is not where the match began"""
    whole = B.build()[0]
    ev = OV.derive_phases(whole.assign(shift_num=np.nan))[1]
    for cut in (0, 10, 20, 29, 30, 45, 55):                # 0:19 comes up at frame 30 of the match
        ov = whole[whole.frame >= cut].assign(frame=lambda d: d.frame - cut, shift_num=np.nan).reset_index(drop=True)
        e = OV.derive_phases(ov)[1]
        assert (e["match_start"], e["teleop_start"], e["match_end"]) == (-cut, TS - cut, ev["match_end"] - cut), (cut, e)
        assert cut == 0 or "video starts during auto" in e["match_start_note"]


def test_a_bar_that_stood_still_skips_no_match_time():
    """1:40 for five seconds, then 1:35: the graphic held, nothing is missing. 1:40 for its second, then 1:35: some are"""
    for held, want in ((5, []), (1, [5])):
        t = np.repeat([102.0, 101.0, 100.0, 95.0, 94.0], [int(n * FPS) for n in (1, 1, held, 1, 1)])
        got = OV.video_gaps(pd.DataFrame({"frame": np.arange(len(t)), "timer_s": t}), {"teleop_start": 0})
        assert [round(g["missing_s"]) for g in got] == want


def test_every_team_number_can_be_read():
    assert [OV.parse("team", s) for s in ("8", "27", "10252", "", "123456")] == [(8,), (27,), (10252,), None, None]


def test_the_start_follows_the_whole_countdown_of_auto():
    """2026cc_qm34: nothing readable before 0:19, which had stood for a third of a second by then; 0:18 and all others come on time"""
    whole = B.build()[0].assign(shift_num=np.nan)
    pre = whole.iloc[:60].assign(timer_s=20.0)
    ov = pd.concat([pre, whole], ignore_index=True).assign(frame=lambda d: range(len(d)))      # the match begins at frame 60, 0:19 comes up at 90
    usual = OV.derive_phases(ov)[1]
    assert usual["match_start"] == 60 and "match_start_note" not in usual
    for late, want in ((5, 65), (6, 66), (7, 60), (12, 60), (25, 60)):      # up to START_OFF_S the first change stands
        x = ov.copy()
        x.loc[x.frame < 90 + late, "timer_s"] = np.nan
        d, e = OV.derive_phases(x)
        assert e["match_start"] == want, late
        assert ("whole countdown" in e.get("match_start_note", "")) == (want == 60)
        assert (d.phase[d.frame < want] == "pre").all() and (d.phase[(d.frame >= want) & (d.frame < e["auto_end"])] == "auto").all()
        assert (e["auto_end"], e["teleop_start"], e["match_end"]) == (usual["auto_end"], usual["teleop_start"], usual["match_end"])
    early = ov.copy()
    early.loc[(early.frame >= 78) & (early.frame < 90), "timer_s"] = 19.0      # the first change before the countdown's: never moved to a later start
    assert OV.derive_phases(early)[1]["match_start"] == 48


def test_a_clock_that_ran_slowly_does_not_move_the_start():
    """2026miche_qm48: the seconds of auto grow longer, and the median of its changes lies within autonomous"""
    n = [30] * 5 + [32] * 15
    t = [20.0] * 60 + [20.0] * 30 + [float(v) for v, k in zip(range(19, 0, -1), n[1:]) for _ in range(k)] + [0.0] * 30 + [140.0] * 90 + [float(v) for v in range(139, 0, -1) for _ in range(30)] + [0.0] * 60
    fr = np.arange(len(t))
    assert OV.start_by_countdown(np.array(t), fr, t.index(140.0)) > 60 + OV.START_OFF_S * FPS
    ev = OV.derive_phases(pd.DataFrame({"frame": fr, "timer_s": t, "shift_num": np.nan, "red_score": 0, "blue_score": 0}))[1]
    assert ev["match_start"] == 60 and "match_start_note" not in ev


def test_an_uneven_clock_says_nothing_about_the_start():
    """2026txbel, 2026nccmp: seconds of auto are missing or the clock ran slowly: its changes do not agree, and the first one stands"""
    n = [30] * 9 + [12] * 11
    t = [20.0] * 60 + [float(v) for v, k in zip(range(19, 0, -1), n) for _ in range(k)] + [0.0] + [140.0] * 90 + [float(v) for v in range(139, 0, -1) for _ in range(30)] + [0.0] * 60
    fr = np.arange(len(t))
    assert OV.start_by_countdown(np.array(t), fr, t.index(139.0)) is None
    ev = OV.derive_phases(pd.DataFrame({"frame": fr, "timer_s": t, "shift_num": np.nan, "red_score": 0, "blue_score": 0}))[1]
    assert ev["match_start"] == 30 and "match_start_note" not in ev
    few = np.array([20.0] * 30 + [19.0] * 30 + [18.0] * 30 + [np.nan] * 500)
    assert OV.start_by_countdown(few, np.arange(len(few)), 500) is None


def test_stored_score_bars_are_brought_to_the_rule_for_the_start(tmp_path):
    whole = B.build()[0].assign(shift_num=np.nan)
    ov = pd.concat([whole.iloc[:60].assign(timer_s=20.0), whole], ignore_index=True).assign(frame=lambda d: range(len(d)))
    ov.loc[ov.frame < 102, "timer_s"] = np.nan
    new, e = OV.derive_phases(ov)
    old = new.assign(phase=np.where(new.frame < 72, "pre", new.phase))
    old.to_csv(tmp_path / "overlay.csv", index=False)
    ev = {**{k: v for k, v in e.items() if "note" not in k}, "match_start": 72}
    s = {"events": ev, "events_t": {k: round(v / FPS, 3) for k, v in ev.items()}, "frames_in_match": 1000}
    (tmp_path / "overlay_summary.json").write_text(json.dumps(s))
    c = OV.recheck_start(tmp_path)
    assert (c["from"], c["to"]) == (72, 60)
    n, t = json.loads((tmp_path / "overlay_summary.json").read_text()), pd.read_csv(tmp_path / "overlay.csv")
    assert n["events"] == {**ev, "match_start": 60} and n["events_t"]["match_start"] == 2.0 and n["frames_in_match"] == 1012 and "-0.40 s" in n["match_start_note"]
    assert list(t.phase) == list(new.phase)
    assert OV.recheck_start(tmp_path) is None and OV.recheck_end(tmp_path) is None      # a second time changes nothing
