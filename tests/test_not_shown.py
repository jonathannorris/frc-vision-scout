"""A part of the match of which the broadcast showed less than half is not known, not 0 (not_shown.py): in the export, and in the season figures."""
import copy
import json

import pytest

from frc_vision_scout import dashboard_season as S
from frc_vision_scout import match_window as MW
from frc_vision_scout import not_shown as NS
from test_match_window import AE, ME, MS, SLOTS, TS, _export, make_source
from test_season_attempts import _meta, build  # noqa: F401  (build is a fixture)


def _match(monkeypatch, tmp_path, frames=None, **ids):
    """the synthetic match of test_match_window.py, exported whole; frames: the stretch without a picture, entered in match.json"""
    from frc_vision_scout import dashboard_export as E

    if frames:
        def source(od, start=MS):
            make_source(od, start)
            (od / "match.json").write_text(json.dumps({"video_frame_step": 1, "no_picture": [{"frames": frames, "why": "black", "checked_by": "a test"}]}))
        monkeypatch.setattr("test_match_window.make_source", source)
    monkeypatch.setattr(E, "OUT_DIR", tmp_path / "out")
    return _export(tmp_path, "2026x_qm1", monkeypatch.setattr, True)


def _row(meta, table, slot, period=None):
    return next(r for r in meta["tables"][table] if r["slot"] == slot and (period is None or r["period"] == period))


def test_auto_not_shown_is_not_known(monkeypatch, tmp_path):
    whole, _ = _match(monkeypatch, tmp_path / "a")
    m, fr = _match(monkeypatch, tmp_path / "b", [MS, AE])
    assert "not_shown" not in whole and m["not_shown"] == {"rule": NS.RULE, "periods": ["auto"], "shown_s": {"auto": 0.0}}
    a, t, k = (_row(m, "robot_fuel", "R1", p) for p in ("auto", "total", "shift1"))
    for r in (a, t):
        assert (r["fuel_est"], r["fuel_low"], r["fuel_high"], r["confidence"], r["fuel_not_known"], r["not_shown"]) == (None, None, None, None, True, True)
    assert k == _row(whole, "robot_fuel", "R1", "shift1") and k["fuel_est"] is not None             # what was shown stays
    s = _row(m, "scouting_summary", "R1")
    assert (s["total_fuel_est"], s["distance_m"], s["seconds_shooting"], s["detected_frac"], s["not_shown"]) == (None, None, None, 0.86, ["auto"])
    assert "fuel_not_known" not in s                                                                # the page says "the scoreboard broke" for that
    assert m["tables"]["alliance_fuel"] == whole["tables"]["alliance_fuel"] and m["final"] == whole["final"]
    r = m["auto"]["robots"]["R1"]
    assert r["has_track"] is False and r["start"]["x"] is None and r["start"]["not_shown_s"] == AE - MS and "fuel" not in r
    x = fr["tracks"]["R1"]
    n = AE - MS
    assert set(x["status"][:n]) == {"-"} and x["x"][:n] == [None] * n and x["x"][n] is not None and len(x["x"]) == len(x["status"]) == ME - MS
    p = m["robots"]["R1"]
    assert "auto" not in p["zone_seconds_by_period"] and p["path"]["x"][0] is None and p["path"]["x"][n] is not None
    assert fr["fuel"]["R1"] == [[0, None], [MS, None]]


def test_a_shift_not_shown_keeps_auto_and_the_running_fuel_before_it(monkeypatch, tmp_path):
    whole, fw = _match(monkeypatch, tmp_path / "a")
    m, fr = _match(monkeypatch, tmp_path / "b", [150, ME])
    assert m["not_shown"]["periods"] == ["shift6"] and m["auto"]["robots"]["R1"]["has_track"] is True
    assert _row(m, "robot_fuel", "R1", "auto") == _row(whole, "robot_fuel", "R1", "auto") and _row(m, "robot_fuel", "R1", "total")["fuel_est"] is None
    assert fr["fuel"]["R1"][-1] == [150, None] and fr["fuel"]["R1"][:-1] == [x for x in fw["fuel"]["R1"] if x[0] < 150]


def test_half_of_a_part_is_the_limit(monkeypatch, tmp_path):
    whole, fw = _match(monkeypatch, tmp_path / "a")
    m, _ = _match(monkeypatch, tmp_path / "b", [MS, MS + 10])                # the half of auto exactly: as before
    assert "not_shown" not in m and NS.partly(m) == {"auto": 10.0} and _row(m, "robot_fuel", "R1", "auto")["fuel_est"] is not None
    m, fr = _match(monkeypatch, tmp_path / "c", [MS, MS + 11])
    assert m["not_shown"] == {"rule": NS.RULE, "periods": ["auto"], "shown_s": {"auto": AE - MS - 11.0}} and _row(m, "robot_fuel", "R1", "auto")["fuel_est"] is None
    x, y = fr["tracks"]["R1"], fw["tracks"]["R1"]                            # where the camera did see the robot, it keeps its place
    assert x["x"][:11] == [None] * 11 and set(x["status"][:11]) == {"-"} and x["x"][11:] == y["x"][11:] and x["status"][11:] == y["status"][11:]
    r = m["auto"]["robots"]["R1"]
    assert r["has_track"] is False and r["start"]["not_shown_s"] == 11.0 and m["robots"]["R1"]["path"]["x"][12] is not None


def test_the_given_match_is_not_changed_and_a_second_run_does_nothing(monkeypatch, tmp_path):
    m, fr = _match(monkeypatch, tmp_path)
    m["broadcast_stalls"] = {"rule": "x", "cuts": [], "unseen": [[MS, AE]]}
    m0, f0 = copy.deepcopy(m), copy.deepcopy(fr)
    a, b, gone = NS.apply(m, fr)
    assert gone == ["auto"] and (m, fr) == (m0, f0) and a != m
    assert NS.apply(a, b)[:2] == (a, b)


def test_installing_a_marked_match_changes_nothing(monkeypatch, tmp_path):
    m, fr = _match(monkeypatch, tmp_path)
    m["broadcast_stalls"] = {"rule": "x", "cuts": [], "unseen": [[MS, AE - 5]]}      # a little of auto was shown
    a, b, gone = NS.apply(m, fr)
    assert gone == ["auto"]
    x, y, info = MW.match_trim(a, b)
    assert x == a and y == b and info["applied"] and not info["changed"]


def test_robots_that_did_not_or_may_not_have_played_keep_their_mark(monkeypatch, tmp_path):
    m, fr = _match(monkeypatch, tmp_path)
    m["broadcast_stalls"] = {"rule": "x", "cuts": [], "unseen": [[MS, AE]]}
    m["robots"]["R1"]["absent"], m["robots"]["B1"]["doubtful"] = True, True
    m["auto"]["robots"]["B1"] = {"slot": "B1", "has_track": False, "doubtful": True}
    a, _, _ = NS.apply(m, fr)
    for s in ("R1", "B1"):
        assert _row(a, "robot_fuel", s, "auto") == _row(m, "robot_fuel", s, "auto") and a["auto"]["robots"][s] == m["auto"]["robots"][s]
    assert _row(a, "robot_fuel", "R2", "auto")["not_shown"] is True


def _bare(shifts, end=164.0, fps=10, **more):
    f = lambda t: round(t * fps)  # noqa: E731
    return {"fps": fps, "frames": f(end) + 50, "events": {"match_start": 0, "auto_end": f(20), "teleop_start": f(23), "match_end": f(end)},
            "shift_changes": [{"frame": f(t), "shift": k} for k, t in shifts], **more}


ALL = [(0, 23), (1, 24), (2, 34), (3, 59), (4, 84), (5, 109), (6, 134)]


def test_what_counts_as_not_shown():
    assert NS.wholly(_bare(ALL)) == [] and NS.partly(_bare(ALL)) == {}
    m = _bare(ALL)
    m["events"].update(match_start=-195, auto_end=5)                          # the video begins 19.5 s into the match
    assert NS.wholly(m) == ["auto"]
    m["events"].update(match_start=-40, auto_end=160)
    assert NS.wholly(m) == [] and NS.partly(m) == {"auto": 4.0}
    m["events"].update(match_start=-146, auto_end=54)                         # 2026alhu_qm11: 14.6 s of auto are missing
    assert NS.wholly(m) == ["auto"] and NS.partly(m) == {}
    end = {"cuts": [], "unseen": [[1340 + 176, 1640]]}                       # 2026new_qm57: 12.4 of the end game's 30 s
    assert NS.wholly(_bare(ALL, broadcast_stalls=end)) == [] and NS.partly(_bare(ALL, broadcast_stalls=end)) == {"shift6": 12.4}
    # the shift number misread for a moment (seen in 22 published matches): time that was shown, none is missing
    assert NS.wholly(_bare(ALL[:3] + [(5, 40), (2, 40.4)] + ALL[3:])) == []
    assert NS.wholly(_bare([(k, t) for k, t in ALL if k != 3])) == []       # a shift number never read: its time is under the one before
    # a replay cut in is no match time: nothing is missing
    assert NS.wholly(_bare(ALL, broadcast_stalls={"cuts": [[340, 585]], "unseen": []})) == []


def test_missing_from_the_recording():
    # the clock jumps from 1:20 to 0:54: shift 4 is gone with a second to spare on both sides
    left = [(0, 23), (1, 24), (2, 34), (3, 59), (5, 84), (6, 109)]
    gap = {"frame": 840, "clock": [80.0, 54.0], "missing_s": 26.0}
    assert NS.wholly(_bare(left, end=139.0, clock_gaps=[gap])) == ["shift4"]
    assert NS.partly(_bare(left, end=139.0, clock_gaps=[gap])) == {"shift5": 1.0}
    assert NS.wholly(_bare(ALL, clock_gaps=[{"frame": 600, "clock": [100.0, 90.0], "missing_s": 9.0}])) == []
    assert NS._lost({"events": {"teleop_start": 230}, "clock_gaps": [{"frame": 235, "clock": [15.0, 128.0], "missing_s": 27.0}]}) == {"auto": 15.0, "shift1": 10.0, "shift2": 2.0}


def test_the_second_shown_before_a_gap_is_not_missing():
    """Both cases made with clock_gap.find on a drawn clock: 5 of the transition's 10 s and 12 of a shift's 25 s are missing, not 6 and 13."""
    gap = {"frame": 270, "clock": [138.0, 132.0], "missing_s": 5.0}
    assert NS.wholly(_bare(ALL, clock_gaps=[gap])) == [] and NS.partly(_bare(ALL, clock_gaps=[gap])) == {"shift1": 5.0}
    gap = {"frame": 650, "clock": [98.0, 85.0], "missing_s": 12.0}
    assert NS.wholly(_bare(ALL, clock_gaps=[gap])) == [] and NS.partly(_bare(ALL, clock_gaps=[gap])) == {"shift3": 12.0}


def _fuel(monkeypatch, tmp_path, shifts, **more):
    """apply() on a match that lacks parts: R1's running fuel afterwards"""
    m, fr = _match(monkeypatch, tmp_path)
    n = m["events"]["match_end"]
    m.update(shift_changes=[{"frame": f, "shift": k} for k, f in shifts], **more)
    fr["fuel"] = {**fr["fuel"], "R1": [[f, f // 10] for f in range(MS, n, 5)]}
    a, b, gone = NS.apply(m, fr)
    return gone, b["fuel"]["R1"], n


def test_running_fuel_ends_at_the_gap_that_took_the_part(monkeypatch, tmp_path):
    TSH = [(1, TS), (2, TS + 10), (4, TS + 35), (5, TS + 60), (6, TS + 85)]      # one frame a second; shift 3 has no frame
    gaps = [{"frame": TS + 4, "clock": [138.0, 135.0], "missing_s": 3.0}, {"frame": TS + 35, "clock": [106.0, 80.0], "missing_s": 25.0}]
    gone, fuel, _ = _fuel(monkeypatch, tmp_path, TSH, clock_gaps=gaps)
    assert gone == ["shift3"] and fuel[-1] == [TS + 35, None] and fuel[-2][0] > TS + 28      # not at the short gap before it


def test_a_video_that_ends_before_the_end_game(monkeypatch, tmp_path):
    """an export from before clock_gaps: only match_window.bar says how much of the end is missing"""
    m, _ = _match(monkeypatch, tmp_path / "a")
    win = {**m["match_window"], "bar": {**(m["match_window"].get("bar") or {}), "clock_vs_video_s": 40.0}}
    gone, fuel, n = _fuel(monkeypatch, tmp_path / "b", [(1, TS), (2, TS + 10), (3, TS + 35)], match_window=win)
    assert gone == ["shift6"] and fuel[-1] == [n, None] and fuel[-2][1] is not None


def _dark(mid, periods, fuel=50, auto=6, tele=44):
    r = _meta(mid, True, passes=4)
    for x in r["tables"]["scouting_summary"]:
        x.update(total_fuel_est=fuel, auto_fuel_est=auto, teleop_fuel_est=tele, distance_m=100, detected_frac=0.5, confidence="A")
    if periods:
        r["tables"] = NS._tables(r["tables"], periods, lambda x: False)
        r["not_shown"] = {"rule": NS.RULE, "periods": periods}
    return r


def test_season_figures_leave_it_out(build):  # noqa: F811
    a, b = _dark("2026x_qm1", []), _dark("2026x_qm2", [], fuel=70, auto=10, tele=60)
    s0, _, _ = build(a, b)
    s, fig, f = build(a, b, _dark("2026x_qm3", ["auto"], tele=20), _dark("2026x_qm4", ["shift3"], auto=2))
    x, y = s0["teams"]["1"]["season"], s["teams"]["1"]["season"]
    assert (y["n"], y["not_shown"], y["fuel"], y["dist_m"], y["auto"], y["tele"]) == (4, 2, x["fuel"], x["dist_m"], round((6 + 10 + 2) / 3, 1), round((44 + 60 + 20) / 3, 1))
    assert [y[k] for k in ("pass", "pass_own", "dead_s", "def_s", "grades", "det")] == [x[k] if k != "grades" else {"-": 2, "A": 2} for k in ("pass", "pass_own", "dead_s", "def_s", "grades", "det")]
    assert "not_shown" not in x and (y["dead_n"], y["pass_n"], y["att_n"]) == (2, 2, 2)
    assert f["matches"]["2026x_qm3"]["not_shown"] == ["auto"] and "not_shown" not in f["matches"]["2026x_qm1"]
    r, q = fig("2026x_qm3", "R1"), fig("2026x_qm4", "R1")
    assert all(r[k] is None for k in S.MATCH_FIELDS) and q["auto"] == 2 and q["fuel"] is None
    assert s["season"]["totals"]["robot_fuel_est"] == s0["season"]["totals"]["robot_fuel_est"] and s["season"]["matches"] == 4


@pytest.mark.parametrize("mark", ("absent", "doubtful"))
def test_a_no_show_is_not_counted_among_them(build, mark):  # noqa: F811
    m = _dark("2026x_qm1", ["auto"])
    m["robots"]["R1"][mark] = True
    t = build(m, _dark("2026x_qm2", []))[0]["teams"]["1"]["season"]
    assert t["n"] == 1 and "not_shown" not in t


def test_the_command_lists_and_writes_only_what_is_named(monkeypatch, tmp_path, capsys):
    m, fr = _match(monkeypatch, tmp_path)
    m["broadcast_stalls"] = {"rule": "x", "cuts": [], "unseen": [[MS, TS]]}
    d = tmp_path / "dash" / "2026x_qm1"
    (d / "meta.json").write_text(json.dumps(m))
    NS.main([str(tmp_path / "dash")])
    assert "not shown auto (NOT MARKED)" in capsys.readouterr().out and "not_shown" not in json.loads((d / "meta.json").read_text())
    with pytest.raises(SystemExit):
        NS.main([str(tmp_path / "dash"), "--write"])
    NS.main([str(tmp_path / "dash"), "--match", "2026x_qm1", "--write"])
    assert json.loads((d / "meta.json").read_text())["not_shown"]["periods"] == ["auto"] and SLOTS
