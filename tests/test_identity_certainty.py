"""Tests for experiment 71's certainty grades (identity_certainty.py, FRC_IDENTITY_CERTAINTY, off by default).
Light: no model, no video.

    PYTHONPATH=src .venv/bin/python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py \
        tests/test_identity_certainty.py
"""
import json

import numpy as np
import pandas as pd

from frc_vision_scout import identity_certainty as IC


def _tracks(n=200, near_at=None):
    """Three red robots far apart (B side empty), 1 px = 0.01 m; optional R2 next to R1 on frames near_at."""
    rows = []
    for f in range(n):
        for s, team, x in (("R1", 11, 2.0), ("R2", 12, 6.0), ("R3", 13, 10.0)):
            xx = x
            if near_at is not None and s == "R2" and f in near_at:
                xx = 3.5   # 1.5 m from R1: within 2 m, not within 1 m
            rows.append(dict(frame=f, slot=s, team=team, alliance="red", x_m=xx, y_m=4.0, u_px=xx * 100, v_px=400.0,
                             status="detected"))
    return pd.DataFrame(rows)


def _read(f, slot_x, team):
    return {"frame": f, "u": slot_x * 100, "v": 400.0, "team": team, "margin": 20.0, "alliance": "red"}


def test_on_by_default(monkeypatch):
    monkeypatch.delenv("FRC_IDENTITY_CERTAINTY", raising=False)
    monkeypatch.delenv("FRC_IDENTITY_CERTAINTY_RULES", raising=False)
    assert IC.enabled() and IC.variant() == "segment"   # on by default since 19 Dec 2026
    assert IC.rules() == 3 and IC.bar() == "abcn"       # rules 3 by default since experiment 100
    monkeypatch.setenv("FRC_IDENTITY_CERTAINTY_RULES", "2")
    assert IC.rules() == 2 and IC.bar() == "abcn"
    monkeypatch.setenv("FRC_IDENTITY_CERTAINTY_RULES", "1")
    assert IC.rules() == 1 and IC.bar() == "abc"
    monkeypatch.setenv("FRC_IDENTITY_CERTAINTY", "0")
    assert not IC.enabled()
    monkeypatch.setenv("FRC_IDENTITY_CERTAINTY", "1")
    assert IC.enabled()


def test_classes_reads_and_carried():
    T = _tracks()
    G = IC.grade(T, [_read(50, 2.0, 11), _read(60, 2.0, 11), _read(70, 6.0, 12)], None, joins={})
    c = G.groupby("slot").cls.first().to_dict()
    assert c["R1"] == "b" and c["R2"] == "h" and c["R3"] == "d"   # both partners read: elimination
    c = IC.grade(T, [_read(50, 2.0, 11)], None, joins={}).groupby("slot").cls.first().to_dict()
    assert c == {"R1": "h", "R2": "e", "R3": "e"}


def test_risky_join_splits_both_robots():
    T = _tracks(near_at={100})
    # R1 joins two pieces at frame 100 with R2 1.5 m away: both robots start a new segment there
    G = IC.grade(T, [_read(50, 2.0, 11), _read(60, 2.0, 11), _read(20, 6.0, 12)], None,
                 joins={"R1": [[100, 0]], "R2": [], "R3": [[150, 3]]})
    g = G.set_index(["slot", "frame"]).cls
    assert g[("R1", 99)] == "b" and g[("R1", 100)] == "f" and g[("R1", 199)] == "f"
    assert g[("R2", 99)] == "h" and g[("R2", 120)] == "f"
    # R3: a join with a 3-frame gap and nobody near is not risky
    assert G[G.slot == "R3"].seg.nunique() == 1
    # a gap of 15 frames is risky on its own
    G2 = IC.grade(T, [], None, joins={"R3": [[150, 15]]})
    assert G2[(G2.slot == "R3") & (G2.frame >= 150)].seg.min() == 1


def test_forward_variant_waits_for_fresh_evidence():
    T = _tracks()
    G = IC.grade(T, [_read(120, 2.0, 11)], None, joins={"R1": [[100, 20]]}, mode="forward")
    g = G.set_index(["slot", "frame"]).cls
    assert g[("R1", 110)] == "f" and g[("R1", 120)] == "h" and g[("R1", 50)] == "e"


def test_conflict_and_runner_up():
    T = _tracks()
    G = IC.grade(T, [_read(50, 2.0, 12), _read(60, 2.0, 11)], None, joins={})
    assert G[G.slot == "R1"].cls.iloc[0] == "g"
    # a read halfway between two robots (runner-up too close) is not attached
    R = IC.attach_reads(T.assign(u_px=np.where(T.slot == "R2", 230.0, T.u_px)), [_read(5, 2.15, 11)])
    assert R.empty


def test_matcher_strong_needs_three_over_a_second_and_gate():
    T = _tracks()
    D = pd.DataFrame([dict(frame=f, slot="R1", x_m=2.0, y_m=4.0, team=11, smargin=0.3, stretch=0, gallery_base=5,
                           gallery_own=0) for f in (10, 25, 40, 55)])
    C = pd.DataFrame([dict(slot="R1", frame=f, gate_pass=True) for f in (10, 25, 40, 55)])
    assert IC.grade(T, [], D, C, joins={}).query("slot == 'R1'").cls.iloc[0] == "c"
    # two strong answers only: weak
    assert IC.grade(T, [], D.iloc[:2], C, joins={}).query("slot == 'R1'").cls.iloc[0] == "w"
    # gate failed on two of them: weak
    C2 = C.assign(gate_pass=[True, False, False, True])
    assert IC.grade(T, [], D, C2, joins={}).query("slot == 'R1'").cls.iloc[0] == "w"
    # and when no crop of the whole match passed; without a gate table nothing is known against them
    assert IC.grade(T, [], D, C.assign(gate_pass=False), joins={}).query("slot == 'R1'").cls.iloc[0] == "w"
    assert IC.grade(T, [], D, None, joins={}).query("slot == 'R1'").cls.iloc[0] == "c"
    # margin below 0.25: weak; no reference: weak
    assert IC.grade(T, [], D.assign(smargin=0.2), C, joins={}).query("slot == 'R1'").cls.iloc[0] == "w"
    assert IC.grade(T, [], D.assign(gallery_base=0), C, joins={}).query("slot == 'R1'").cls.iloc[0] == "w"
    # with a read too: a
    assert IC.grade(T, [_read(70, 2.0, 11)], D, C, joins={}).query("slot == 'R1'").cls.iloc[0] == "a"


def test_elimination_and_fill():
    T = _tracks()
    reads = [_read(50, 2.0, 11), _read(60, 2.0, 11), _read(50, 6.0, 12), _read(60, 6.0, 12)]
    G = IC.grade(T, reads, None, joins={})
    assert G[G.slot == "R3"].cls.iloc[0] == "d"
    G = IC.grade(T, reads[:2], None, joins={}, fills={"R2": "v", "R3": "z"})
    assert G[G.slot == "R2"].cls.iloc[0] == "v" and G[G.slot == "R3"].cls.iloc[0] == "z"
    ij = {"slots": {"R2": {"team": 12, "named_by": "fill", "crop_votes": {"12": 3, "13": 1}},
                    "R3": {"team": 13, "named_by": "fill", "crop_votes": {"12": 3}},
                    "R1": {"team": 11, "named_by": "auto_read"}}}
    assert IC.fills_of(ij) == {"R2": "v", "R3": "z"}


def test_a_partner_in_doubt_proves_nothing_by_elimination():
    """R2's number was read on another robot for a while (doubt): then nobody knows that the third robot is the third team."""
    T = _tracks()
    reads = [_read(50, 2.0, 11), _read(60, 2.0, 11), _read(50, 6.0, 12), _read(60, 6.0, 12)]
    G = IC.grade(T, reads, None, joins={}, doubt={("R2", f) for f in range(20, 40)})
    c = {s: g.set_index("frame").cls for s, g in G.groupby("slot")}
    assert set(c["R2"].loc[20:39]) == {"g"} and set(c["R3"].loc[20:39]) == {"e"} and c["R3"].loc[19] == c["R3"].loc[40] == "d"


def test_states_and_joins_file(tmp_path):
    assert IC.STATE["a"] == "C" and IC.STATE["h"] == "P" and IC.STATE["d"] == "P" and IC.STATE["f"] == "U" and IC.STATE["z"] == "U"
    assert set(IC.STATE2) == set(IC.CLASSES) | {"-"} and set(IC.STATE) == set(IC.CLASSES) - {"n", "k"} | {"-"}
    assert all(IC.STATE2[k] == "U" for k in "vefgz") and IC.STATE2["n"] == "C" and IC.STATE2["k"] == IC.STATE2["h"] == "P"
    tracks = [{"frames": [0, 1, 2]}, {"frames": [10, 11]}, {"frames": [5, 6]}]
    IC.write_joins(tmp_path / "j.json", {"R1": [0, 1], "R2": [2]}, tracks)
    j = json.loads((tmp_path / "j.json").read_text())["slots"]
    assert j == {"R1": [[10, 7]], "R2": []}
    T = _tracks(n=10)
    T.loc[(T.slot == "R1") & T.frame.between(3, 5), "status"] = "coasted"
    assert IC.fallback_joins(T)["R1"] == [[6, 3]]


# ------------------------------------------------------------------ rules 2 (experiment 87): weaker crops as votes
def _votes(*rows):
    """(frame, slot, team, weight, n): n votes on consecutive frames"""
    return pd.DataFrame([(f + i, s, t, w) for f, s, t, w, n in rows for i in range(n)], columns=IC.VOTE_COLS)


def _cls2(T, reads, votes, **kw):
    return IC.grade(T, reads, None, joins=kw.pop("joins", {}), votes=votes, **kw).groupby("slot").cls.first().to_dict()


def test_every_class_has_a_grade_in_each_rule_set():
    assert set(IC.STATE2) == set(IC.CLASSES + "-") == set(IC.DESCRIPTION)
    assert set(IC.STATE) == set(IC.CLASSES + "-") - {"n", "k"}


def test_votes_support_a_name(monkeypatch):
    monkeypatch.setenv("FRC_IDENTITY_CERTAINTY_RULES", "2")
    T, one = _tracks(), [_read(50, 2.0, 11)]
    assert _cls2(T, one, _votes())["R1"] == "h"                                   # no votes: as rules 1
    assert _cls2(T, one, _votes((60, "R1", 11, 2, 2)))["R1"] == "n"               # one read + weight 4
    assert _cls2(T, one, _votes((60, "R1", 11, 1, 3)))["R1"] == "h"               # weight 3 is not enough
    assert _cls2(T, one, _votes((60, "R1", 11, 2, 2), (80, "R1", 12, 2, 1)))["R1"] == "h"   # 4 of 6 < 3/4
    assert _cls2(T, one, _votes((60, "R1", 12, 3, 5)))["R1"] == "h"               # weak votes against do not undo a read
    assert _cls2(T, [], _votes((60, "R1", 11, 2, 4)))["R1"] == "k"                # no read, weight 8
    assert _cls2(T, [], _votes((60, "R1", 11, 2, 3)))["R1"] == "e"
    assert _cls2(T, [_read(50, 2.0, 11), _read(60, 2.0, 12)], _votes((60, "R1", 11, 3, 9)))["R1"] == "g"   # a read against stays a conflict


def test_a_vote_fill_name_needs_twice_the_votes():
    T = _tracks()
    assert _cls2(T, [], _votes((60, "R1", 11, 2, 7)), fills={"R1": "v"})["R1"] == "v"     # weight 14: v, unknown
    assert _cls2(T, [], _votes((60, "R1", 11, 2, 8)), fills={"R1": "v"})["R1"] == "k"     # weight 16


def test_votes_count_on_their_own_segment_only():
    T = _tracks()
    G = IC.grade(T, [], None, joins={"R1": [[100, 20]]}, votes=_votes((20, "R1", 11, 3, 4)))
    g = G.set_index(["slot", "frame"]).cls
    assert g[("R1", 50)] == "k" and g[("R1", 150)] == "f"


def test_elimination_with_votes_never_over_a_contested_fill():
    T = _tracks()
    v = _votes((20, "R1", 11, 3, 4), (20, "R2", 12, 3, 4))
    assert _cls2(T, [], v) == {"R1": "k", "R2": "k", "R3": "d"}
    assert _cls2(T, [], v, fills={"R3": "v"})["R3"] == "d"
    assert _cls2(T, [], v, fills={"R3": "z"})["R3"] == "z"


def test_attach_votes_by_box_overlap_and_margin():
    T = _tracks(20)
    T["x0"], T["y0"], T["x1"], T["y1"] = T.u_px - 30, T.v_px - 40, T.u_px + 30, T.v_px
    S = pd.DataFrame([dict(frame=5, alliance="red", x0=171., y0=360., x1=231., y1=400., pred=11, margin=m) for m in (3.9, 4.0, 6.0, 9.9, 10.0)]
                     + [dict(frame=6, alliance="blue", x0=171., y0=360., x1=231., y1=400., pred=11, margin=6.0),
                        dict(frame=7, alliance="red", x0=300., y0=360., x1=360., y1=400., pred=11, margin=6.0)])
    V = IC.attach_votes(T, S)
    assert V.slot.tolist() == ["R1"] * 3 and sorted(V.weight) == [1, 2, 3] and set(V.ev_team) == {11}
    V = IC.attach_votes(T, S.assign(doubt=1))   # doubted crops: the read (margin 10) votes too, all with weight 1
    assert len(V) == 4 and set(V.weight) == {1}
    assert IC.attach_votes(T, None).empty


def test_doubted_reads_are_votes_only():
    T = _tracks()
    d = [{**_read(50, 2.0, 11), "doubt": 1}, {**_read(60, 2.0, 11), "doubt": 1}]
    assert _cls2(T, d, _votes((50, "R1", 11, 1, 2)))["R1"] == "e"          # two doubted reads confirm nothing
    assert _cls2(T, d + [_read(70, 2.0, 11)], _votes())["R1"] == "h"
    assert _cls2(T, [{**_read(50, 2.0, 12), "doubt": 1}, _read(60, 2.0, 11)], _votes())["R1"] == "h"   # and contradict nothing
    assert set(IC.grade(T, d, None, joins={}).query("slot == 'R1'").cls) == {"b"}   # rules 1 as before


# ------------------------------------------------------------------ lone reads (FRC_IDENTITY_LONE_READ, 26 Dec 2026)
def _pics(slot, frames, team, other=0.3, own=0.8):
    """One picture of a red robot at each frame that looks like team (11, 12 or 13)."""
    s = {t: own if t == team else other for t in (11, 12, 13)}
    return pd.DataFrame([dict(frame=f, slot=slot, s0=s[11], s1=s[12], s2=s[13], t0=11, t1=12, t2=13) for f in frames], columns=IC.PIC_COLS)


def _lone(reads, pics, n=1200, M=None):
    G = IC.grade(_tracks(n), reads, M, joins={}, votes=pd.DataFrame(columns=IC.VOTE_COLS), pics=pics)
    return G[G.slot == "R1"].set_index("frame").cls


def test_lone_read_is_on_by_default(monkeypatch):
    monkeypatch.delenv("FRC_IDENTITY_LONE_READ", raising=False)
    assert IC.lone_reads()
    monkeypatch.setenv("FRC_IDENTITY_LONE_READ", "0")
    assert not IC.lone_reads()
    monkeypatch.setenv("FRC_IDENTITY_LONE_READ", "1")
    assert IC.lone_reads()
    monkeypatch.setenv("FRC_IDENTITY_LONE_READ", "maybe")
    try:
        IC.lone_reads()
        raise AssertionError("a typing mistake must not pass")
    except ValueError:
        pass
    c = _lone([_read(50, 2.0, 11), _read(60, 2.0, 11), _read(600, 2.0, 12)], None)
    assert c[60] == "b" and set(c[61:]) == {"g"}      # today: one contrary read, no read of its own after it


def test_lone_read_between_pictures_of_the_team_counts_for_nothing():
    r = [_read(50, 2.0, 11), _read(60, 2.0, 11), _read(600, 2.0, 12)]
    assert set(_lone(r, _pics("R1", range(5, 1200, 30), 11))) == {"b"}
    assert set(_lone(r + [_read(615, 2.0, 12)], _pics("R1", range(5, 1200, 30), 11))) == {"b"}      # half a second later: the same look


def test_lone_read_far_from_the_pictures_costs_the_time_between_them():
    r = [_read(50, 2.0, 11), _read(60, 2.0, 11), _read(600, 2.0, 12), _read(1000, 2.0, 11), _read(1100, 2.0, 11)]
    c = _lone(r, _pics("R1", [*range(5, 500, 30), *range(700, 1200, 30)], 11))
    assert c[485] == "b" and set(c[486:699]) == {"g"} and c[700] == "b"


def test_exchange_shown_by_one_read_stays_unknown():
    r = [_read(50, 2.0, 11), _read(60, 2.0, 11), _read(600, 2.0, 12)]
    P = pd.concat([_pics("R1", range(5, 500, 30), 11), _pics("R1", range(515, 1200, 30), 12)])
    c = _lone(r, P)
    assert c[485] == "b" and set(c[486:]) == {"g"}
    # two pictures of the team by chance do not end the doubt, nor three with an undecided one among them; three in a row do
    for lead, ends in (((1, 1), False), ((1, 1, 0, 1), False), ((1, 1, 1), True)):
        f = [815 + 30 * i for i in range(len(lead))]
        c = _lone(r, pd.concat([P[~P.frame.isin(f)]] + [_pics("R1", [x], 11, other=0.3 if k else 0.75) for x, k in zip(f, lead)]))
        assert set(c[486:815]) == {"g"} and (c[815] != "g") == ends and c[1000] == "g"


def test_pictures_of_another_robot_are_in_doubt_on_a_stretch_with_a_contrary_read():
    r = [_read(50, 2.0, 11), _read(60, 2.0, 11), _read(1000, 2.0, 12)]
    P = pd.concat([_pics("R1", [*range(5, 300, 30), *range(515, 1200, 30)], 11), _pics("R1", range(305, 500, 30), 12)])
    c = _lone(r, P)      # the read itself counts for nothing; the pictures at 305-485 do
    assert c[275] == "b" and set(c[276:514]) == {"g"} and set(c[515:]) == {"b"}
    assert set(_lone(r[:2], P)) == {"b"}      # no contrary read: as before


def test_two_voices_and_no_pictures_are_as_before():
    r = [_read(50, 2.0, 11), _read(60, 2.0, 11), _read(600, 2.0, 12), _read(640, 2.0, 12)]
    assert _lone(r, _pics("R1", range(5, 1200, 30), 11)).equals(_lone(r, None))
    r = [_read(50, 2.0, 11), _read(300, 2.0, 12), _read(700, 2.0, 11), _read(900, 2.0, 13)]
    assert _lone(r, _pics("R1", [], 11)).equals(_lone(r, None))
    assert _lone(r, _pics("R1", range(5, 1200, 30), 11, other=0.75)).equals(_lone(r, None))      # nobody leads clearly


def test_attach_pictures_by_place_and_only_where_the_matcher_answered():
    T = _tracks(100)
    C = pd.DataFrame([dict(slot="R2", frame=f, gate_pass=f != 40, score0=.7, score1=.2, score2=.1) for f in (10, 40, 70, 80)])
    D = pd.DataFrame([dict(slot="R2", frame=f, x_m=x, y_m=4.0, team=t) for f, x, t in ((10, 2.1, 11), (40, 2.0, 11), (70, 2.0, np.nan), (80, 4.0, 11))])
    P = IC.attach_pictures(T, D, C, {"red": [11, 12, 13], "blue": [21, 22, 23]})
    assert P[["frame", "slot", "t0", "s0"]].values.tolist() == [[10, "R1", 11, .7]]      # 40 failed the gate, 70 no answer, 80 nobody near
    assert IC.attach_pictures(T, None, C, None).empty and IC.attach_pictures(T, D, C.drop(columns="score0"), {"red": [11, 12, 13]}).empty


def test_a_side_view_crop_with_another_robot_over_the_number_gives_no_vote(monkeypatch):
    """side_checks marks it; the reads and the tracker's team check leave it out, so must the votes."""
    monkeypatch.setattr("frc_vision_scout.identity_endview.assign", lambda E, pose, t: E.assign(slot="R1", **{"assign": "ok"}))
    T = _tracks()
    E = pd.DataFrame(dict(frame=[10, 20, 30, 40], view="blue", alliance="red", pred=11, margin=5.0, doubt=0, left_out=["partner", "graphic", "lone", ""]))
    pose = {"blue": {"ok": True}}
    assert IC.attach_votes(T, None, E, pose).frame.tolist() == [30, 40]
    assert IC.attach_votes(T, None, E.assign(left_out=[*E.left_out[:3], np.nan]), pose).frame.tolist() == [30, 40]      # as read from the file
    assert IC.attach_votes(T, None, E.drop(columns="left_out"), pose).frame.tolist() == [10, 20, 30, 40]      # end views: no such marks
