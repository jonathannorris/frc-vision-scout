"""Tests for experiment 71's combined naming (FRC_IDENTITY_MODE=combined, identity_combine.py): the setting, the
piece labels, the merge rule, the read attachment refactor and the slot method. Light: no model, no video.

    PYTHONPATH=src .venv/bin/python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py \
        tests/test_identity_combine.py
"""
import numpy as np
import pandas as pd

from frc_vision_scout import batch
from frc_vision_scout import identity_combine as IC
from frc_vision_scout import identity_match as IM
from frc_vision_scout import track as T
from frc_vision_scout import track_identity as TID

TEAMS = {"red": [11, 12, 13], "blue": [21, 22, 23]}


def test_mode_combined_by_default(monkeypatch):
    monkeypatch.delenv("FRC_IDENTITY_MODE", raising=False)
    monkeypatch.delenv(IC.FALLBACK_ENV, raising=False)
    assert IM.identity_mode() == "combined" and IC.enabled() and IM.combined_mode()   # the default since 19 Dec 2026
    monkeypatch.setenv("FRC_IDENTITY_MODE", "reader")
    assert not IC.enabled() and not IM.combined_mode() and not IM.matcher_chain()
    monkeypatch.setenv("FRC_IDENTITY_MODE", "combined")
    assert IC.enabled() and IM.combined_mode() and IM.matcher_chain() and IM.reader_allowed()
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    assert batch.matcher_first_enabled()   # the matcher's steps run in the batch (batch_matcher, self.cb)
    monkeypatch.setenv("FRC_IDENTITY_MODE", "matcher_first")
    assert not IC.enabled()


def test_piece_labels():
    D = pd.DataFrame([
        # piece R1|0: one team, every second >= tau -> labelled
        ("R1", 0, 11, 0.30), ("R1", 0, 11, 0.26), ("R1", 0, np.nan, 0.0),
        # R1|1: one second under tau -> not labelled
        ("R1", 1, 12, 0.40), ("R1", 1, 12, 0.20),
        # R2|0: two teams -> not labelled
        ("R2", 0, 12, 0.50), ("R2", 0, 13, 0.50),
        # break rows (stretch -1) never count
        ("R3", -1, 13, 0.90),
        ("B1", 0, 21, 0.25),
    ], columns=["slot", "stretch", "team", "smargin"])
    assert IC.piece_labels(D) == {("R1", 0): 11, ("B1", 0): 21}
    assert IC.piece_labels(D, tau=0.10) == {("R1", 0): 11, ("R1", 1): 12, ("B1", 0): 21}


def test_matcher_reads_tie_to_detections():
    C = pd.DataFrame([dict(slot="R1", frame=10, stretch=0, gate_pass=True, x0=0, y0=0, x1=10, y1=10),
                      dict(slot="R1", frame=20, stretch=0, gate_pass=False, x0=0, y0=0, x1=10, y1=10),
                      dict(slot="R1", frame=30, stretch=0, gate_pass=True, x0=50, y0=0, x1=60, y1=10),
                      dict(slot="R2", frame=10, stretch=0, gate_pass=True, x0=100, y0=0, x1=110, y1=10)])
    det = pd.DataFrame([dict(frame=10, x0=0.5, y0=0, x1=10, y1=10, bx=5, by=10, conf=0.9),
                        dict(frame=30, x0=0, y0=0, x1=10, y1=10, bx=5, by=10, conf=0.9),
                        dict(frame=10, x0=100, y0=0, x1=110, y1=10, bx=105, by=10, conf=0.8)])
    D = pd.DataFrame([("R1", 0, 11, 0.3)], columns=["slot", "stretch", "team", "smargin"])
    r = IC.matcher_reads(C, {("R1", 0): 11}, det, D)
    # gate-failed crop and the crop 50 px from any detection are left out; R2 has no label
    assert len(r) == 1 and r[0]["frame"] == 10 and r[0]["team"] == 11 and r[0]["piece"] == "R1|0"
    assert r[0]["source"] == "matcher" and r[0]["margin"] == 99.0 and r[0]["piece_min_margin"] == 0.3


def _scene():
    """Four red tracklets: 0 and 1 back to back (one robot), 2 alongside them, 3 later. One detection per frame each."""
    rows, tracks = [], []
    spans = [(0, 9, 100), (10, 19, 100), (0, 19, 300), (30, 39, 500)]
    for k, (a, b, u) in enumerate(spans):
        dets = []
        for f in range(a, b + 1):
            dets.append(len(rows))
            rows.append(dict(frame=f, bx=float(u), by=50.0, p_red=0.95))
        tracks.append({"dets": dets, "frames": list(range(a, b + 1))})
    return tracks, pd.DataFrame(rows)


def _read(f, u, team, piece):
    return {"frame": f, "u": float(u), "v": 50.0, "team": team, "margin": 99.0, "piece": piece}


def test_attach_reads_same_as_reads_to_tracklets():
    tracks, d = _scene()
    reads = [_read(5, 101, 11, "x"), _read(5, 299, 12, "x"), _read(15, 200, 11, "x"), _read(99, 100, 11, "x"),
             _read(35, 500, 21, "x")]   # 200 px: too far; frame 99: none; 21 is blue on a red box
    assert T.attach_reads(reads, tracks, d, TEAMS) == [0, 2, None, None, None]
    lab, log = T.reads_to_tracklets(reads, tracks, d, TEAMS)
    assert lab == {0: 11, 2: 12} and log["reads_not_attached_frames"] == [15, 99, 35]


def test_merge_rule():
    tracks, d = _scene()
    # bumper: tracklet 1 read as 11
    read_team, src = {1: 11}, {1: "auto"}
    m = [_read(5, 100, 11, "R1|0"), _read(15, 100, 11, "R1|0"),   # piece agrees with the read on 1: labels 0 only
         _read(5, 300, 12, "R2|0"),                                # unread piece: labels 2
         _read(35, 500, 13, "R3|0")]                               # unread: labels 3
    out, s, log = IC.merge(m, read_team, src, {}, tracks, d, TEAMS)
    assert out == {1: 11, 0: 11, 2: 12, 3: 13} and s[1] == "auto" and s[0] == s[2] == s[3] == "matcher"
    assert log["pieces_contested"] == 0 and log["pieces_agreeing_with_a_bumper_read"] == 1

    # a piece whose tracklets carry a bumper read of ANOTHER team is contested: no labels from it at all
    m2 = [_read(5, 100, 12, "R1|0"), _read(15, 100, 12, "R1|0")]
    out, s, log = IC.merge(m2, read_team, src, {}, tracks, d, TEAMS)
    assert out == {1: 11} and log["pieces_contested"] == 1 and log["contested_pieces"] == ["R1|0"]

    # conflicting bumper reads on a tracklet contest the piece too
    out, s, log = IC.merge([_read(5, 300, 12, "R2|0")], {}, {}, {2: [11, 12]}, tracks, d, TEAMS)
    assert out == {} and log["pieces_contested"] == 1

    # same team as a bumper-labelled tracklet overlapping in time: the matcher label gives way
    out, s, log = IC.merge([_read(5, 300, 11, "R2|0")], read_team, src, {}, tracks, d, TEAMS)
    assert 2 not in out and log["dropped_same_team_overlapping_bumper"] == [2]

    # one tracklet, two pieces naming different teams: not labelled
    out, s, log = IC.merge([_read(31, 500, 12, "R3|0"), _read(36, 500, 13, "R3|1")], {}, {}, {}, tracks, d, TEAMS)
    assert out == {} and log["tracklets_two_teams"] == [3]


def test_slot_method_matcher_in_combined(tmp_path, monkeypatch):
    """assign_identities: a slot whose chain has only matcher labels is named by "matcher"; a slot with a bumper
    read stays "auto_read"; elimination counts matcher-named slots as named."""
    tracks, d = _scene()
    rows = []
    for f in range(0, 40):
        for s, al, u in (("R1", "red", 100), ("R2", "red", 300), ("R3", "red", 500),
                         ("B1", "blue", 900), ("B2", "blue", 1000), ("B3", "blue", 1100)):
            rows.append(dict(frame=f, slot=s, status="detected", u_px=u, v_px=50.0, x0=u - 5, y0=40, x1=u + 5,
                             y1=60))
    tr = pd.DataFrame(rows)
    from frc_vision_scout import config as cfg

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path)
    monkeypatch.setattr(TID, "load_summary", lambda m: {"teams": TEAMS})
    monkeypatch.setattr(TID, "automatic_fill_and_flags", lambda *a, **k: {"slots": {}})
    slot_team = {"R1": 11, "R2": 12, "R3": 13, "B1": 21, "B2": 22, "B3": 23}
    slot_paths = {"R1": [0, 1], "R2": [2], "R3": [3], "B1": [], "B2": [], "B3": []}
    read_team = {1: 11, 0: 11, 2: 12}
    src = {1: "auto", 0: "matcher", 2: "matcher"}
    auto = {"reads": [], "source": "combined", "read_source": src, "settings": {}}
    out = TID.assign_identities("m", tr, slot_team, slot_paths, read_team, [], tracks, auto=auto)
    assert out["R1"]["method"] == "auto_read" and out["R1"]["read_labelled_tracklets_matcher"] == 1
    assert out["R2"]["method"] == "matcher" and out["R3"]["method"] == "elimination"
    # R3's chain holds a piece read as R1's number, which the chain overruled: that is no read of R3 (docstring: "of that team")
    out = TID.assign_identities("m", tr, slot_team, slot_paths, {**read_team, 3: 11}, [], tracks, auto={**auto, "read_source": {**src, 3: "auto"}})
    assert out["R3"]["method"] == "elimination" and out["R3"]["team"] == 13 and out["R3"]["read_labelled_tracklets"] == 0
    # the same labels without the combined source: matcher labels count as automatic reads (method auto_read)
    auto2 = {**auto, "source": None}
    out2 = TID.assign_identities("m", tr, slot_team, slot_paths, read_team, [], tracks, auto=auto2)
    assert out2["R2"]["method"] == "auto_read" and "read_labelled_tracklets_matcher" not in out2["R2"]


def test_track_run_rejects_unknown_source():
    try:
        T.run("nope", identity_source="both")
    except ValueError as e:
        assert "combined" in str(e)
    else:
        raise AssertionError("no error")


def test_batch_accepts_combined_mode():
    from frc_vision_scout.batch import build_parser

    a = build_parser().parse_args(["run", "2026oncmp2", "--identity", "--identity-mode", "combined"])
    assert a.identity_mode == "combined"
