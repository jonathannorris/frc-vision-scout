"""Tests for the broadcast-stall rule (stalls.py, experiment 85): synthetic score-bar clocks and field-camera boxes.
A stall with a rewind is found and cut exactly; a held clock with a frozen picture (a pause) is cut; a misread, a real
field stop (clock held, picture moving), the pause between auto and teleop and a paused clock with a moving picture are
not; the frame map, the holds and the clock check; FRC_STALL_CUT=0 turns the rule off.
Run: python tests/test_broadcast_stalls.py (prints ok) or with pytest."""
import json

import numpy as np
import pandas as pd

from frc_vision_scout import stalls as ST

FPS = 30.0
MS, AE, TS, ME = 0, 600, 720, 5520     # auto 20 s, a 4 s pause, teleop 160 s of clock (only 140 shown below)


# ============================================================================ a synthetic match
def moment_clock(m: int) -> int:
    """the clock a live broadcast shows at match moment m (frames from match start; teleop shows 140 at TS)"""
    if m < AE:
        return 20 - m // 30
    if m < TS:
        return 0
    return 140 - (m - TS) // 30


def build(edits=(), misreads=(), n_extra=0, still=()):
    """overlay + detections of a synthetic match. edits: [(at, kind, length, offset)] applied in video order:
    'rewind' freezes `length` frames at video frame `at` and then replays from `offset` frames before the moment it
    stopped on; 'pause' freezes `length` frames and resumes where it stopped; 'stop' holds the clock for `length`
    frames with a moving picture (field stop / paused clock). misreads: [(frame, value)] single-frame clock values.
    still: [(a, b)] video frames where the robots really stand still (picture moving elsewhere is not needed).
    Returns (overlay DataFrame, detections DataFrame, events, the true cut list)."""
    moments, cuts = [], []
    m = 0
    clock_hold = {}
    edits = sorted(edits)
    k = 0
    while m < ME:
        f = len(moments)
        if k < len(edits) and f == edits[k][0]:
            at, kind, length, off = edits[k]
            last = moments[-1]
            if kind == "stop":   # the clock holds, the picture moves on (robots move), the match clock is paused
                for j in range(length):
                    moments.append(("stop", last, j))
                clock_hold[len(moments)] = None
                k += 1
                continue
            if kind == "stutter_rewind":   # the clock stands, the picture still moves a little, then a rewind
                st_len = off[1]
                for j in range(st_len):
                    moments.append(("stop", last, j))
                length_all, off = st_len + length, off[0]
            else:
                length_all = length
            for _ in range(length):
                moments.append(("frozen", last))
            if kind == "stutter_rewind":
                m = last - off + 1
                cuts.append((at, at + length_all + off))
                k += 1
                continue
            if kind == "rewind":
                m = last - off + 1
                cuts.append((at, at + length + off))
            else:
                m = last + 1
                cuts.append((at, at + length))
            k += 1
            continue
        moments.append(m)
        m += 1
    n = len(moments) + n_extra
    rows, dets = [], []
    rng = np.random.default_rng(3)
    base = rng.uniform(100, 1800, (6, 2))

    def boxes_at(mm, j=0):
        out = []
        for i in range(6):
            x = base[i, 0] + 40 * np.sin(mm / 23 + i) + (3 * j if j else 0)
            y = 300 + base[i, 1] / 10 + 20 * np.cos(mm / 31 + i)
            out.append((x, y, x + 60, y + 50))
        return out

    for f, mo in enumerate(moments):
        if isinstance(mo, tuple) and mo[0] == "frozen":
            clock, bx = moment_clock(mo[1]), boxes_at(mo[1])
        elif isinstance(mo, tuple) and mo[0] == "stop":
            clock, bx = moment_clock(mo[1]), boxes_at(mo[1], mo[2] + 1)
        else:
            clock, bx = moment_clock(mo), boxes_at(mo)
        for a, b in still:
            if a <= f < b:
                bx = boxes_at(a)
        rows.append({"frame": f, "timer_s": float(clock), "red_score": 0, "blue_score": 0})
        for b in bx:
            dets.append({"frame": f, "x0": b[0], "y0": b[1], "x1": b[2], "y1": b[3]})
    for f, v in misreads:
        rows[f]["timer_s"] = float(v)
    end = next(f for f, mo in enumerate(moments) if not isinstance(mo, tuple) and mo == ME - 1) + 1
    ae = next(f for f, mo in enumerate(moments) if not isinstance(mo, tuple) and mo == AE)
    ts = next(f for f, mo in enumerate(moments) if not isinstance(mo, tuple) and mo == TS)
    ev = {"match_start": 0, "auto_end": ae, "teleop_start": ts, "match_end": end}
    return pd.DataFrame(rows), pd.DataFrame(dets), ev, cuts


# ============================================================================ found and cut
def test_stall_with_rewind_is_cut_exactly():
    ov, det, ev, truth = build([(1816, "rewind", 244, 62), (3922, "rewind", 194, 113)])
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [list(c) for c in truth], (r["cuts"], truth)
    assert [s["kind"] for s in r["stalls"]] == ["stall_rewind", "stall_rewind"]
    assert r["cut_frames"] == 244 + 62 + 194 + 113 and not r["unseen"]
    # after the cut the match is as long as the clock says
    ck = ST.clock_check(ov, ev, FPS, r["cuts"])
    assert abs(ck["teleop"]) <= 2 and abs(ck["auto"]) <= 2, ck
    assert ST.clock_check(ov, ev, FPS)["teleop"] > 600


def test_rewind_after_a_stuttering_picture_starts_where_the_clock_stood():
    """2026oncmp2_qm95: the clock stands at 1:46 from frame 1808 while the picture still moves a little (not unmoved)
    until 2002, stands still to 2059 and then replays from 504 frames back. The cut starts where the clock stood (by
    the replayed clock, then where the boxes stop matching the replay), not where the picture stood still; its length
    is the offset."""
    ov, det, ev, truth = build([(1808, "stutter_rewind", 57, (250, 194))])
    (ts, te), = truth
    r = ST.detect(ov, ev, FPS, det)
    (s, e), = r["cuts"]
    assert e - s == te - ts, (r["cuts"], truth)
    assert ts <= s <= ts + 3, (r["cuts"], truth)    # where the picture stops matching the replay
    st, = [x for x in r["stalls"] if x["applied"]]
    assert ts + 194 <= st["picture"]["frozen_from_picture"] <= ts + 196   # where the picture stood still
    ck = ST.clock_check(ov, ev, FPS, r["cuts"])
    assert abs(ck["teleop"]) <= 31, ck


def test_short_rewind_after_a_long_hold_is_cut():
    """2026oncmp2_qm46: the picture freezes 29 frames after the clock ticked to V, then replays from 6 frames before
    that tick, so the higher reading shows for only 6 frames (under MIN_RUN_F) before V and V - 1. The frozen picture
    and the replayed boxes confirm the rewind: cut exactly, and the held clock is not also listed as a pause."""
    at = TS + 30 * 40 + 29
    ov, det, ev, truth = build([(at, "rewind", 130, 35)])
    V = float(ov.timer_s.iloc[at - 1])
    assert (ov.timer_s.iloc[at + 130:at + 136] == V + 1).all() and ov.timer_s.iloc[at + 136] == V
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [list(truth[0])], (r["cuts"], truth)
    assert [s["kind"] for s in r["stalls"]] == ["stall_rewind"], r["stalls"]
    ck = ST.clock_check(ov, ev, FPS, r["cuts"])
    assert abs(ck["teleop"]) <= 2, ck
    # without the picture the short rise is not trusted
    r0 = ST.detect(ov, ev, FPS, None)
    assert not any(s.get("kind") == "stall_rewind" and s.get("applied") for s in r0["stalls"])
    assert any("under" in n and "no detections" in n for n in r0["notes"])


def test_a_pause_whose_cut_would_leave_its_period_is_not_cut(monkeypatch):
    """a replay behind a standing score bar can be up to 30 s long: at the end of auto it must not cut into teleop"""
    ov, det, ev, _ = build([(450, "pause", 90, 0)])
    assert ST.detect(ov, ev, FPS, det)["cuts"] == [[450, 540]]
    monkeypatch.setattr(ST, "small_replay", lambda *a: {"offset": 300, "frames": 210, "cost_px": 1.0, "side_px": 9.0})
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [] and any("runs past the auto period" in n for n in r["notes"]) and [s["applied"] for s in r["stalls"]] == [False]


def test_short_rise_after_a_field_stop_is_not_cut():
    # the clock holds for 10 s with a moving picture and reads one higher for 6 frames near the end of the hold (a
    # misread), then V again and V - 1: no frozen picture, so neither a rewind nor a pause
    ov, det, ev, _ = build([(3000, "stop", 300, 0)])
    V = ov.timer_s.iloc[3100]
    ov.loc[3270:3275, "timer_s"] = V + 1
    assert ST.find_rewinds(ov.frame, ov.timer_s, ev["teleop_start"], ev["match_end"], FPS)[0]["short_rise"]
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [], r
    assert any("does not show a rewind" in n for n in r["notes"]), r["notes"]


def test_rewind_found_from_the_clock_alone():
    ov, det, ev, truth = build([(2000, "rewind", 200, 100)])
    r = ST.detect(ov, ev, FPS, None)
    (s, e), = r["cuts"]
    assert e - s == truth[0][1] - truth[0][0] or abs((e - s) - (truth[0][1] - truth[0][0])) <= 3, (r["cuts"], truth)
    assert abs(s - truth[0][0]) <= 30   # the freeze start from the score bar's last change: within the frozen second


def test_rewind_longer_than_the_freeze():
    ov, det, ev, truth = build([(2500, "rewind", 60, 400)])
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [list(truth[0])], (r["cuts"], truth)


def test_held_clock_with_frozen_picture_is_a_pause():
    ov, det, ev, truth = build([(1900, "pause", 150, 0)])
    r = ST.detect(ov, ev, FPS, det)
    assert [s["kind"] for s in r["stalls"] if s["applied"]] == ["stall_pause"]
    (s, e), = r["cuts"]
    assert (s, e) == truth[0], (r["cuts"], truth)


def test_pause_needs_the_picture():
    ov, det, ev, truth = build([(1900, "pause", 150, 0)])
    r = ST.detect(ov, ev, FPS, None)
    assert r["cuts"] == [] and any("no detections" in n for n in r["notes"])


# ============================================================================ not stalls
def test_misread_is_not_a_stall():
    ov, det, ev, _ = build(misreads=[(2000, 120), (2001, 120), (3000, 99), (3500, 140)])
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [] and r["stalls"] == []


def test_field_stop_with_moving_picture_is_not_cut():
    # the clock holds for 10 s while the picture moves (a real field stop, or a paused clock): not a stall
    ov, det, ev, _ = build([(3000, "stop", 300, 0)])
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [], r
    assert any("moving picture" in n for n in r["notes"])


def test_robots_standing_still_with_the_clock_running_is_not_cut():
    ov, det, ev, _ = build(still=[(2000, 2300)])
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [] and r["stalls"] == []


def test_auto_to_teleop_pause_is_not_a_stall():
    ov, det, ev, _ = build()
    # the bar holds 0 through the pause and then shows 140: a rise, but across the two periods
    assert ov.timer_s.iloc[ev["auto_end"] + 10] == 0 and ov.timer_s.iloc[ev["teleop_start"]] == 140
    r = ST.detect(ov, ev, FPS, det)
    assert r["cuts"] == [] and r["stalls"] == []
    assert ST.clock_check(ov, ev, FPS) == {"auto": 0, "teleop": 0}


# ============================================================================ the frame map
def test_frame_map():
    fm = ST.FrameMap([(10, 15), (20, 22)])
    f = np.arange(0, 30)
    assert fm.total == 7 and fm.kept(0, 30) == 23 and fm.kept(12, 21) == 5
    assert list(fm.in_cut([9, 10, 14, 15, 19, 20, 21, 22])) == [False, True, True, False, False, True, True, False]
    kept = f[~fm.in_cut(f)]
    m = fm.to_m(kept)
    assert list(m) == list(range(len(kept)))          # kept video frames are consecutive match frames
    assert list(fm.to_v(m)) == list(kept)              # and back
    assert fm.held(12) == 9 and fm.held(21) == 19 and fm.held(25) == 25
    assert fm.hold_list(list(range(30)))[10:16] == [9, 9, 9, 9, 9, 15]
    assert fm.hold_string("abcdefghijklmnopqrstuvwxyz0123", 0)[10:16] == "jjjjjp"
    e = ST.FrameMap()
    assert e.empty and e.to_m(5) == 5 and e.to_v(5) == 5 and e.kept(3, 9) == 6


def test_frozen_frames_kept_as_match_time_keep_their_rows():
    """2026onwel qm46: a picture frozen for 32 frames with the clock running on. Per-frame tables of the fuel model
    must have one row per match frame there; only what was read from the picture is left out."""
    fm = ST.FrameMap(cuts=[(20, 25)], unseen=[(10, 13)])
    df = pd.DataFrame({"frame": np.arange(0, 40), "v": np.arange(0, 40)})
    kept = fm.to_match_rows(df, keep_unseen=True)
    assert kept.frame.tolist() == list(range(35)) and kept.v.tolist() == [*range(0, 20), *range(25, 40)]
    assert len(fm.to_match_rows(df)) == 32                       # detections, launches: as before
    cuts_only = ST.FrameMap(cuts=[(20, 25)])
    assert cuts_only.to_match_rows(df).equals(cuts_only.to_match_rows(df, keep_unseen=True))


def test_hold_overlay_and_shift_changes():
    fm = ST.FrameMap([(5, 8)])
    ov = pd.DataFrame({"frame": range(10), "t": [f / 30 for f in range(10)], "timer_s": [9, 9, 8, 8, 7, 7, 8, 8, 6, 6],
                       "shift_num": [1, 1, 1, 1, 1, 1, 2, 1, 2, 2]})
    h = ST.hold_overlay(ov, fm)
    assert list(h.timer_s) == [9, 9, 8, 8, 7, 7, 7, 7, 6, 6] and list(h.shift_num[5:8]) == [1, 1, 1]
    assert list(h.t) == list(ov.t)
    sc = [{"shift": 2, "frame": 6}, {"shift": 1, "frame": 7}, {"shift": 2, "frame": 8}]
    assert ST.clean_shift_changes(sc, fm) == [{"shift": 2, "frame": 8}]


def test_switch(monkeypatch):
    monkeypatch.setenv(ST.ENV, "0")
    assert ST.enabled() is False
    monkeypatch.setenv(ST.ENV, "")
    assert ST.enabled() is True
    monkeypatch.setenv(ST.ENV, "maybe")
    try:
        ST.enabled()
        raise AssertionError("no error")
    except ValueError:
        pass


def test_no_picture_by_hand_is_match_time_without_detections(monkeypatch, tmp_path):
    """match.json no_picture: the broadcast camera still moved when the match started"""
    from frc_vision_scout import config
    from frc_vision_scout.seasons.y2026 import shots

    monkeypatch.setattr(config, "OUT_DIR", tmp_path)
    monkeypatch.setenv(ST.ENV, "")
    d = tmp_path / "2026onxyz_qm1"
    d.mkdir()
    pd.DataFrame({"frame": range(50), **{c: 0 for c in ST.BAR_FIELDS}}).to_csv(d / "overlay.csv", index=False)
    (d / "overlay_summary.json").write_text(json.dumps({"events": {}, "events_t": {}}))
    (d / "match.json").write_text("{}")
    assert ST.frame_map("2026onxyz_qm1").empty
    (d / "match.json").write_text(json.dumps({"no_picture": [{"frames": [10, 20], "why": "the camera zooms in", "checked_by": "Claude"}]}))
    fm, rec = ST.frame_map("2026onxyz_qm1"), ST.for_match("2026onxyz_qm1")
    assert fm.unseen == [(10, 20)] and not fm.cuts and fm.total == 0
    assert list(fm.drop_rows(pd.DataFrame({"frame": [9, 10, 19, 20]})).frame) == [9, 20]
    assert any("zooms in" in x for x in rec["notes"])
    L = pd.DataFrame({"launch_frame": [5, 12, 30], "slot": ["R1", "B2", "R1"]})
    st: dict = {}
    assert list(shots.drop_stall_launches("2026onxyz_qm1", L, st).launch_frame) == [5, 30] and st["broadcast_stalls"]["launches_in_cuts_dropped"] == 1
    for bad in ({"frames": [20, 10], "why": "x", "checked_by": "y"}, {"frames": [1, 2]}):
        try:
            ST.no_picture([bad])
        except ValueError:
            continue
        raise AssertionError(bad)


def test_a_long_stretch_without_a_picture_gets_a_sentence_for_the_match_page():
    from frc_vision_scout import dashboard_export as DE

    E, who = {"match_start": 200, "match_end": 5000}, {"why": "black", "checked_by": "Claude"}

    def notes(*entries):
        rec = {"rule": ST.RULE, "stalls": ST.no_picture([{**who, **e} for e in entries]) + [{"kind": "stall_rewind", "applied": True}]}
        return [x.get("note") for x in DE.stall_export(rec, ST.FrameMap(), E, 30.0)["stalls"]]

    assert notes({"frames": [200, 1526]}) == ["The broadcast did not show the first 44 seconds of this match. What the robots did in that time is not recorded.", None]
    assert notes({"frames": [1000, 1217]})[0].startswith("The broadcast did not show a usable picture for 7 seconds of this match.")
    assert notes({"frames": [1000, 1140]}) == [None, None]      # under 5 s of the match
    # at the start, a quarter of auto is too much to keep quiet about: from 2 s on
    assert notes({"frames": [200, 320]})[0] == notes({"frames": [0, 320]})[0] == "The broadcast did not show the first 4 seconds of this match. What the robots did in that time is not recorded."
    assert notes({"frames": [200, 255]}) == [None, None]
    assert notes({"frames": [200, 1526], "page_note": "The main camera was black."})[0] == "The main camera was black."


def test_a_video_that_begins_late_says_so_on_the_match_page():
    from frc_vision_scout import dashboard_export as DE

    def remarks(match_start, *entries):
        rec = {"rule": ST.RULE, "stalls": ST.no_picture([{"why": "black", "checked_by": "Claude", **e} for e in entries])}
        return [x["note"] for x in DE.stall_export(rec, ST.FrameMap(), {"match_start": match_start, "match_end": 5000}, 30.0)["stalls"] if x["kind"] == "remark"]

    assert remarks(-120) == ["The broadcast did not show the first 4 seconds of this match. What the robots did in that time is not recorded."]
    assert remarks(-30) == [] and remarks(40) == [] and remarks(None) == []      # under 2 s, not late, start not found
    assert remarks(-330) == []                                                   # over half of auto: not_shown.py says it
    assert remarks(-60, {"frames": [-60, 60]}) == []                             # the stall that reaches back to the start says it


def test_a_start_the_broadcast_did_not_show_is_not_a_starting_place():
    """the field first shown more than half a second after the match start (another picture, or a video that begins late): the export gives no
    starting place, not the first place seen later"""
    from frc_vision_scout import dashboard_export as E

    n, a0, a1 = 120, 10, 100
    x = [None if f < 40 else 13.0 + f / 100 for f in range(n)]
    per = {s: {"x": x, "y": [4.0 if v is not None else None for v in x], "sp": [0.0] * n} for s in E.SLOTS}
    ovd = {"phase": ["auto" if a0 <= f < a1 else "x" for f in range(n)]}

    def start(unseen, match_start=a0):
        out = E.auto_section(per, {s: "d" * n for s in E.SLOTS}, {s: "0" * n for s in E.SLOTS}, {s: "red" if s[0] == "R" else "blue" for s in E.SLOTS},
                             {s: 1 for s in E.SLOTS}, None, None, {}, ovd, {"match_start": match_start}, 30.0, n, set(), ST.FrameMap([], unseen))
        return out["robots"]["R1"]["start"]

    assert start([(10, 40)]) == {"x": None, "y": None, "status": "-", "lane": None, "depth_m": None, "zone": None, "not_shown_s": 1.0}
    assert start([(10, 25), (25, 40)])["not_shown_s"] == 1.0
    for shown in ([], [(50, 60)], [(0, 10)], [(10, 25)]):      # shown at the start, or within half a second: as ever
        assert start(shown)["x"] == 13.4 and "not_shown_s" not in start(shown)
    ovd["phase"][:10] = ["auto"] * 10       # the video begins during auto
    assert start([], -81)["not_shown_s"] == 2.7 and start([], -81)["x"] is None and start([(0, 9)], -81)["not_shown_s"] == 3.0
    assert start([], -15)["x"] == 13.4


def test_a_start_on_the_other_alliances_half_is_not_a_starting_place():
    """every robot starts on its own side: a first place beyond the middle line is a guess or another robot, so none is given; the path stays"""
    from frc_vision_scout import dashboard_export as E

    n, mid = 60, E.G.FIELD_LENGTH / 2

    def auto(x):
        per = {s: {"x": [x] * n, "y": [4.0] * n, "sp": [0.0] * n} for s in E.SLOTS}
        return E.auto_section(per, {s: "d" * n for s in E.SLOTS}, {s: "0" * n for s in E.SLOTS}, {s: "red" if s[0] == "R" else "blue" for s in E.SLOTS},
                              {s: 1 for s in E.SLOTS}, None, None, {}, {"phase": ["auto"] * n}, {"match_start": 0}, 30.0, n, set())["robots"]

    none = {"x": None, "y": None, "status": "-", "lane": None, "depth_m": None, "zone": None, "other_half": True}
    left, right = auto(mid - 0.1), auto(mid + 0.1)      # red's own wall is at x = length, blue's at 0
    assert left["R1"]["start"] == none and right["B1"]["start"] == none
    assert left["B1"]["start"]["x"] == mid - 0.1 and right["R1"]["start"]["x"] == mid + 0.1 and "other_half" not in right["R1"]["start"]
    assert left["R1"]["has_track"] and left["R1"]["path"]["x"][0] == round(mid - 0.1, 2)


def test_off_switch_gives_an_empty_map(monkeypatch, tmp_path):
    ov, det, ev, _ = build([(1816, "rewind", 244, 62)])
    d = tmp_path / "m"
    d.mkdir()
    ov.to_csv(d / "overlay.csv", index=False)
    det.to_csv(d / "detections.csv", index=False)
    (d / "overlay_summary.json").write_text(json.dumps({"events": ev, "events_t": {k: v / FPS for k, v in ev.items()}}))
    assert ST.frame_map("m", d).cuts == [[1816, 1816 + 306]] or ST.frame_map("m", d).cuts == [(1816, 2122)]
    monkeypatch.setenv(ST.ENV, "off")
    assert ST.frame_map("m", d).empty


if __name__ == "__main__":
    import os
    import tempfile
    from pathlib import Path

    class MP:
        def __init__(self):
            self.old = {}

        def setenv(self, k, v):
            self.old.setdefault(k, os.environ.get(k))
            os.environ[k] = v

        def undo(self):
            for k, v in self.old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            mp = MP()
            args = []
            for p in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
                args.append(mp if p == "monkeypatch" else Path(tempfile.mkdtemp()))
            try:
                fn(*args)
            finally:
                mp.undo()
    print("ok")
