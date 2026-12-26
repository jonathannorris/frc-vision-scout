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


def test_a_number_read_twice_in_one_frame_is_one_read():
    T, r = _tracks(), _read(50, 2.0, 11)
    assert len(IC.attach_reads(T, [r, {**r, "view": "red"}])) == 1
    assert IC.grade(T, [r, dict(r)], None, joins={}).query("slot == 'R1'").cls.iloc[0] == "h"
    assert IC.grade(T, [r, _read(60, 2.0, 11)], None, joins={}).query("slot == 'R1'").cls.iloc[0] == "b"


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


def test_end_view_crops_the_checks_left_out_do_not_vote(monkeypatch):
    from frc_vision_scout import identity_endview as IE

    monkeypatch.setattr(IE, "assign", lambda E, pose, t: E.assign(slot="R1", assign="ok"))
    E = pd.DataFrame({"frame": [5, 6, 7, 8, 9], "alliance": "red", "pred": [11, 12, 12, 12, 11], "margin": 6.0,
                      "left_out": ["", "partner", "graphic", "lone", None]})
    V = IC.attach_votes(_tracks(20), None, E, {"red": {"ok": True}})
    assert V.frame.tolist() == [5, 9] and set(V.ev_team) == {11}
    assert len(IC.attach_votes(_tracks(20), None, E.drop(columns="left_out"), {"red": {"ok": True}})) == 5   # files of layouts without the checks
