"""FRC_IDENTITY_WEAK (identity_weak.py, experiment 111): which weak crops become reads, that it can be taken back, and what the photo store takes."""
import json

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import identity as I
from frc_vision_scout import identity_library as IL
from frc_vision_scout import identity_weak as IW


def test_switch():
    assert IW.parse("1") == IW.parse("on") == "2:3:0.8:4" and IW.parse("2:3:0.8:3") == "2:3:0.8:3" and IW.parse("0") == IW.parse(None) == ""
    for v in ("maybe", "2:3", "2:3:0.4:4", "0:3:0.8:4", "0:0:2:3:0.8:4"):
        with pytest.raises(ValueError, match="FRC_IDENTITY_WEAK"):
            IW.parse(v)


def with_env(monkeypatch, **env):
    for k in (*I.PIPELINE_DEFAULTS, "FRC_IDENTITY_CASCADE"):
        monkeypatch.setenv(k, "")      # taken back after the test, also what apply_pipeline_defaults adds
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return I.apply_pipeline_defaults().get("FRC_IDENTITY_WEAK")


def test_on_by_default_in_the_batch_with_the_four_slices(monkeypatch):
    assert with_env(monkeypatch) == "1"
    assert with_env(monkeypatch, FRC_IDENTITY_WEAK="0") is None
    assert with_env(monkeypatch, FRC_IDENTITY_WINDOWS="all") is None


def crops(rows):
    F = pd.DataFrame(rows, columns=["slot", "seg", "cam", "frame", "pred", "margin", "u"])
    return F.assign(v=100.0)


SPAN = {("B1", 0): (0, 600), ("B2", 0): (0, 600), ("B1", 1): (601, 900)}


def named(rows, reads=None):
    return IW.name_pieces(IW.voices(crops(rows), 60, 3.0, 10.0), reads or {}, SPAN, 3, 0.8)


def test_three_blocks_that_agree_name_a_piece():
    ok = [("B1", 0, "field", 0, 272, 5.0, 0), ("B1", 0, "field", 70, 272, 4.0, 60), ("B1", 0, "field", 130, 272, 8.0, 120)]
    assert named(ok) == {("B1", 0): 272}
    assert named([(*r[:3], 10 + i, *r[4:]) for i, r in enumerate(ok)]) == {}          # one block, however many crops
    assert named([(*r[:6], 50 + i) for i, r in enumerate(ok)]) == {}                  # the number does not move along
    assert named([(*r[:6], 50) for r in ok[:2]] + [("B1", 0, "red", 130, 272, 8.0, 900)]) == {("B1", 0): 272}   # two cameras
    assert named(ok + [("B1", 0, "field", 200, 5408, 5.0, 10)]) == {}                 # 3 of 4 blocks is under the share
    assert named(ok + [("B1", 0, "field", 75, 5408, 3.5, 10)]) == {}                  # a block that names two teams


def test_reads_and_partners_stand_against_it():
    ok = [("B1", 0, "field", f, 272, 5.0, f) for f in (0, 70, 130)]
    assert named(ok, {("B1", 0): {5408}}) == {}
    assert named(ok, {("B2", 0): {272}}) == {}                                       # read on a partner at the same time
    assert named(ok, {("B1", 1): {272}}) == {("B1", 0): 272}                         # the same robot later
    assert named(ok + [("B2", 0, "field", f, 272, 5.0, 5 * f) for f in (0, 70, 130)]) == {}


@pytest.fixture
def match(tmp_path, monkeypatch):
    """Three blue robots side by side over 400 frames; five crops of the first, and nothing read."""
    from frc_vision_scout import config as cfg

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(cfg, "FPS", 30)
    for k in ("FRC_IDENTITY_WEAK", "FRC_IDENTITY_LONE"):      # a folder with the small reader's file has them on by default
        monkeypatch.delenv(k, raising=False)
    od, nr = cfg.out_dir("m"), cfg.work_dir("m", "matcher") / "track_noreads"
    od.mkdir(parents=True, exist_ok=True)
    nr.mkdir()
    fr = np.arange(400)
    T = pd.concat([pd.DataFrame({"frame": fr, "slot": s, "team": t, "alliance": "blue", "x_m": 2.0 + 4 * i, "y_m": 3.0, "u_px": 300.0 * i + fr,
                                 "v_px": 100.0, "status": "detected", "det_conf": 0.9, "x0": 300.0 * i + fr, "y0": 50.0, "x1": 300.0 * i + fr + 80,
                                 "y1": 110.0}) for i, (s, t) in enumerate((("B1", 272), ("B2", 5408), ("B3", 4039)))])
    T.to_csv(nr / "tracks.csv", index=False)
    T.to_csv(od / "tracks.csv", index=False)
    (nr / "identity_joins.json").write_text(json.dumps({"slots": {s: [] for s in ("B1", "B2", "B3")}}))
    f = np.array([0, 20, 60, 120, 200])
    pd.DataFrame({"frame": f, "alliance": "blue", "conf": 0.9, "x0": f.astype(float), "y0": 50.0, "x1": f + 80.0, "y1": 110.0, "bx": f + 40.0, "by": 105.0,
                  "pred": 272, "second": 5408, "margin": [4.0, 6.0, 5.0, 8.9, 2.0], "doubt": 0}).to_csv(od / I.SCORES_FILE, index=False)
    (od / I.READS_FILE).write_text(json.dumps({"teams": {"red": [1, 2, 3], "blue": [272, 5408, 4039]}, "settings": {"read_margin": 10.0}, "n_reads": 0,
                                               "reads_per_team": {}, "reads": []}, indent=1))
    return od


def test_one_crop_per_voice_becomes_a_read_and_can_be_taken_back(match, monkeypatch):
    monkeypatch.delenv("FRC_IDENTITY_WEAK", raising=False)
    files = [match / I.SCORES_FILE, match / I.READS_FILE]
    before = [p.read_bytes() for p in files]
    assert IW.apply("m") == {} and IW.apply("m", "1", dry=True)["reads"] == 3 and [p.read_bytes() for p in files] == before
    log = IW.apply("m", "1")
    assert log["pieces"] == [["B1", 0, 0, 399, 272, 1]] and log["reads"] == 3
    sc, doc = pd.read_csv(files[0]), json.loads(files[1].read_text())
    assert sc.margin.tolist() == [4.0, 6.0, 5.0, 8.9, 2.0] and sc.counts_as.fillna(-1).tolist() == [-1, 10.0, 10.0, 10.0, -1]     # the own gap stays
    assert IW.effective(sc).margin.tolist() == [4.0, 10.0, 10.0, 10.0, 2.0] and I.load_auto("m")["scores"].margin.tolist() == [4.0, 10.0, 10.0, 10.0, 2.0]
    assert sorted((r["frame"], r["team"], r["source"], r["clean"], r["was"]) for r in doc["reads"]) == [(20, 272, "weak", 1, 6.0), (60, 272, "weak", 1, 5.0),
                                                                                                           (120, 272, "weak", 1, 8.9)]
    assert doc["n_reads"] == 3 and doc["reads_per_team"]["272"] == 3
    once = [p.read_bytes() for p in files]
    IW.apply("m", "1")
    assert [p.read_bytes() for p in files] == once      # a second run changes nothing
    IW.apply("m", "0")
    sc = pd.read_csv(files[0])
    assert sc.margin.tolist() == [4.0, 6.0, 5.0, 8.9, 2.0] and "counts_as" not in sc and json.loads(files[1].read_text())["reads"] == []


def test_files_with_the_older_form_are_read_and_taken_back(match):
    IW.apply("m", "1")
    p, new = match / I.SCORES_FILE, (match / I.SCORES_FILE).read_bytes()
    sc = pd.read_csv(p)
    IW.effective(sc).assign(was=sc.margin).to_csv(p, index=False)
    assert IW.effective(pd.read_csv(p)).margin.tolist() == [4.0, 10.0, 10.0, 10.0, 2.0]
    IW.apply("m", "1")
    assert p.read_bytes() == new


def scored(match, pred, margin):
    """Another reading of the five crops, with its strong ones as reads."""
    p = match / I.SCORES_FILE
    sc = pd.read_csv(p).assign(pred=pred, margin=margin)
    sc.to_csv(p, index=False)
    d = json.loads((match / I.READS_FILE).read_text())
    d["reads"] = I.reads_from_scores(sc, 10.0)
    (match / I.READS_FILE).write_text(json.dumps(d, indent=1))


def test_a_lone_read_against_the_other_crops_does_not_count(match, monkeypatch):
    monkeypatch.delenv("FRC_IDENTITY_LONE", raising=False)
    files = [match / I.SCORES_FILE, match / I.READS_FILE]
    scored(match, [272, 272, 5408, 272, 272], [4.0, 6.0, 11.6, 5.0, 2.0])
    before = [p.read_bytes() for p in files]
    assert IW.apply("m", "0") == {} and [p.read_bytes() for p in files] == before      # off
    monkeypatch.setenv("FRC_IDENTITY_LONE", "1")
    assert IW.apply("m", "0") == {"lone": 1}
    sc, doc = pd.read_csv(files[0]), json.loads(files[1].read_text())
    assert sc.margin.tolist() == [4.0, 6.0, 11.6, 5.0, 2.0] and sc.counts_as.tolist()[2] == 9.99 and doc["reads"] == [] and doc["n_reads"] == 0
    assert doc["lone"]["reads"][0][1]["team"] == 5408 and I.load_auto("m")["reads"] == []
    once = [p.read_bytes() for p in files]
    IW.apply("m", "0")
    assert [p.read_bytes() for p in files] == once
    monkeypatch.setenv("FRC_IDENTITY_LONE", "0")
    IW.apply("m", "0")
    assert json.loads(files[1].read_text())["reads"] == json.loads(before[1])["reads"] and pd.read_csv(files[0]).margin.tolist()[2] == 11.6


def end_scored(monkeypatch, frames, pred, margin):
    """end_scored.csv.gz of the match: crops of the blue side view, all of them on the first robot."""
    from frc_vision_scout import config as cfg, identity_endview as EV

    monkeypatch.setattr(EV, "assign", lambda E, pose, T: E.assign(slot="B1", assign="ok"))
    wd = cfg.work_dir("m", "identity")
    wd.mkdir(parents=True, exist_ok=True)
    (wd / "end_pose.json").write_text("{}")
    E = pd.DataFrame({"frame": frames, "view": "blue", "alliance": "blue", "pred": pred, "margin": margin, "bx": 5.0 * np.array(frames), "by": 0.0, "doubt": 0,
                      "slot": "B1", "assign": "ok", "left_out": ""})
    E.to_csv(wd / "end_scored.csv.gz", index=False)
    return E


@pytest.mark.parametrize("old", [False, True])      # old: a file from before the end views' reads said "view"
def test_a_lone_read_of_a_side_view_does_not_count(match, monkeypatch, old):
    from frc_vision_scout import identity_endview as EV

    monkeypatch.setenv("FRC_IDENTITY_LONE", "1")
    scored(match, 272, [4.0, 6.0, 5.0, 8.9, 2.0])
    E = end_scored(monkeypatch, [60, 90], [5408, 5408], [11.6, 3.0])
    p = match / I.READS_FILE
    d = json.loads(p.read_text())
    d["reads"] = EV.end_reads(E, pd.read_csv(match / "tracks.csv"), 10.0)
    assert [r["view"] for r in d["reads"]] == ["blue"]
    if old:
        d["reads"][0].pop("view")
    p.write_text(json.dumps(d, indent=1))
    assert IW.apply("m", "0") == {"lone": 1}
    assert json.loads(p.read_text())["reads"] == [] and I.load_auto("m")["reads"] == []
    monkeypatch.setenv("FRC_IDENTITY_LONE", "0")
    IW.apply("m", "0")
    assert json.loads(p.read_text())["reads"] == d["reads"]


def test_the_read_of_the_other_camera_stays(match, monkeypatch):
    from frc_vision_scout import identity_endview as EV

    monkeypatch.setenv("FRC_IDENTITY_LONE", "1")
    scored(match, [272, 272, 5408, 272, 272], [4.0, 6.0, 11.6, 5.0, 2.0])
    p = match / I.READS_FILE
    d = json.loads(p.read_text())
    E = pd.DataFrame({"frame": [60], "view": "blue", "alliance": "blue", "pred": 5408, "margin": 11.6, "slot": "B1", "assign": "ok"})
    d["reads"] += EV.end_reads(E, pd.read_csv(match / "tracks.csv"), 10.0)      # same frame, number and gap
    p.write_text(json.dumps(d, indent=1))
    assert IW.apply("m", "0") == {"lone": 1}
    assert [r["view"] for r in json.loads(p.read_text())["reads"]] == ["blue"]


@pytest.mark.parametrize("pred, margin", [([272, 272, 5408, 272, 272], [4.0, 3.0, 11.6, 2.0, 2.0]),       # the others do not add up to more
                                          ([272, 272, 5408, 272, 272], [9.0, 9.0, 15.2, 9.0, 2.0]),       # clear enough to stand alone
                                          ([272, 5408, 5408, 272, 272], [9.0, 10.5, 11.6, 9.0, 9.0])])    # two of them
def test_a_read_that_counts(match, monkeypatch, pred, margin):
    monkeypatch.setenv("FRC_IDENTITY_LONE", "1")
    scored(match, pred, margin)
    assert IW.apply("m", "0", dry=True) == {"lone": 0}


def test_the_lone_switch():
    assert IW.lone_max("") == IW.lone_max("off") == 0 and IW.lone_max("1") == IW.LONE_MAX and IW.lone_max("12.5") == 12.5
    with pytest.raises(ValueError, match="FRC_IDENTITY_LONE"):
        IW.lone_max("-3")


def test_doubted_crops_have_no_voice_and_hand_reads_count(match):
    p = match / I.SCORES_FILE
    pd.read_csv(p).assign(doubt=1).to_csv(p, index=False)
    assert IW.apply("m", "1") == {"rule": IW.RULE, "pieces": [], "reads": 0}
    pd.read_csv(p).assign(doubt=0).to_csv(p, index=False)
    (match / "bumper_reads.json").write_text(json.dumps([{"frame": 300, "u": 300, "v": 100, "team": 4039}]))
    assert IW.apply("m", "1", dry=True)["reads"] == 0
    (match / "bumper_reads.json").write_text(json.dumps([{"frame": 300, "u": 600, "v": 100, "team": 272}]))     # on a partner
    assert IW.apply("m", "1", dry=True)["reads"] == 0


def test_without_the_pass_without_names_nothing_happens(match):
    from frc_vision_scout import config as cfg

    (cfg.WORK_DIR / "m" / "matcher" / "track_noreads" / "tracks.csv").unlink()
    assert "skipped" in IW.apply("m", "1") and "weak" not in json.loads((match / I.READS_FILE).read_text())


def test_photos_beside_weak_reads_only_from_clean_pieces(match):
    IW.apply("m", "1")
    T, reads = pd.read_csv(match / "tracks.csv"), json.loads((match / I.READS_FILE).read_text())["reads"]
    C = pd.DataFrame({"frame": [100, 390], "slot": "B1", "x0": [100.0, 390.0], "y0": 50.0, "x1": [180.0, 470.0], "y1": 110.0, "gate_pass": True})
    ids = {"B1": {"team": 272}, "B2": {"team": 5408}, "B3": {"team": 4039}}

    def got(r):
        return [(x["frame"], x["team"], x["source"]) for x in IL.photos_from_reads(C, T, ids, r)]

    assert got(reads) == [(100, 272, "weak")]                                            # the other is over two seconds away
    assert got([{k: v for k, v in r.items() if k != "clean"} for r in reads]) == []
    other = {**reads[0], "frame": 350, "team": 5408, "source": "automatic", "box": [350, 50, 430, 110]}
    assert got([*reads, other]) == []                                                    # another number was read on the piece
    assert got([*reads, {**reads[0], "source": "automatic"}]) == [(100, 272, "read")]
    away = {**reads[0], "source": "automatic", "frame": 350, "box": [350, 50, 430, 110]}
    assert got([*reads, away]) == [(390, 272, "read")]                                   # ordinary ones, where the match has them
    assert got([dict(r, team=5408) for r in reads]) == []                                # the robot carries another name


def test_photos_are_added_to_a_match_in_the_store(match, tmp_path):
    from frc_vision_scout import config as cfg

    md, store = cfg.WORK_DIR / "m" / "matcher", IL.Store("e", "model", tmp_path / "store")
    pd.DataFrame({"frame": [100], "slot": "B1", "x0": 100.0, "y0": 50.0, "x1": 180.0, "y1": 110.0, "gate_pass": True}).to_csv(md / "crops.csv.gz", index=False)
    np.savez(md / "emb.npz", e=np.ones((1, 4), np.float32))
    (match / "identities.json").write_text(json.dumps({"B1": {"team": 272}}))
    IW.apply("m", "1")
    assert "skipped" in IL.add_weak_photos("m", store)
    P = pd.DataFrame({"crop": [7], "team": [5408], "source": "hand", "slot0": "B2", "frame": [5], "x_m": 1.0, "y_m": 2.0, "match": "m"})
    store.write("m", P, np.zeros((1, 4), np.float32), {"source": "read", "reader_ran": True})
    assert IL.add_weak_photos("m", store) == {"photos": 1, "teams": [272]}
    P, e = store.load("m")
    assert P.team.tolist() == [5408, 272] and P.source.tolist() == ["hand", "weak"] and e.sum(1).tolist() == [0, 4]
    rec = store.record("m")
    assert rec["reader_ran"] and rec["weak_teams"] == [272] and rec["photos"] == 2
    assert IL.add_weak_photos("m", store) == {"photos": 0}


def side_view(match, monkeypatch, margins, left_out, pred=272):
    """Five crops of the first robot in a side view, as the identify stage writes them; every crop ties to that robot."""
    from frc_vision_scout import config as cfg, identity_endview as EV

    f = np.array([0, 20, 60, 120, 200])
    E = pd.DataFrame({"frame": f, "view": "blue", "x0": f + 10.0, "y0": 700.0, "x1": f + 90.0, "y1": 760.0, "conf": 0.9, "alliance": "blue", "bx": f + 50.0, "by": 750.0,
                      "pred": pred, "second": 5408, "margin": margins, "doubt": 0, "left_out": left_out})
    wd = cfg.work_dir("m", "identity")
    E.to_csv(wd / "end_scored.csv.gz", index=False)
    (wd / "end_pose.json").write_text(json.dumps({"blue": {"ok": True}}))
    monkeypatch.setattr(EV, "assign", lambda sc, pose, tr: sc.assign(slot="B1", slot_team=-1, d1=1.0, d2=99.0, **{"assign": "ok"}))
    p = match / I.SCORES_FILE
    pd.read_csv(p).assign(margin=1.0).to_csv(p, index=False)      # the field view says nothing
    return wd / "end_scored.csv.gz"


def test_weak_side_view_crops_become_reads_from_the_file(match, monkeypatch):
    """The empty mark `left_out` comes back from the file as NaN: no crop of a side view became a read, though the file said it counts as one."""
    p = side_view(match, monkeypatch, [4.0, 6.0, 5.0, 8.9, 8.0], ["", "", "", "", "partner"])
    assert IW.apply("m", "1")["reads"] == 3
    assert sorted(r["frame"] for r in json.loads((match / I.READS_FILE).read_text())["reads"]) == [20, 60, 120]
    assert pd.read_csv(p).counts_as.fillna(-1).tolist() == [-1, 10.0, 10.0, 10.0, -1]


def test_a_crop_that_gives_no_read_does_not_count_as_one(match, monkeypatch):
    """A crop can tie to a robot the field camera has only carried on: there is no box to put the read on."""
    from frc_vision_scout import config as cfg

    p, tp = side_view(match, monkeypatch, [4.0, 6.0, 5.0, 8.9, 8.0], ""), cfg.WORK_DIR / "m" / "matcher" / "track_noreads" / "tracks.csv"
    T = pd.read_csv(tp)
    T.loc[(T.slot == "B1") & (T.frame == 60), "status"] = "coasted"
    T.to_csv(tp, index=False)
    IW.apply("m", "1")
    reads = [r["frame"] for r in json.loads((match / I.READS_FILE).read_text())["reads"]]
    E = pd.read_csv(p)
    assert 60 not in reads and sorted(reads) == E.frame[E.counts_as.notna()].tolist()


def test_the_lone_rule_holds_for_a_read_of_an_alliance_view(match, monkeypatch):
    """A read of an alliance view did not say so in auto_reads.json, and the rule looks for the read by its view."""
    from frc_vision_scout import identity_endview as EV

    p = side_view(match, monkeypatch, [4.0, 6.0, 11.6, 5.0, 2.0], "", pred=[272, 272, 5408, 272, 272])
    E, T, rp = pd.read_csv(p), pd.read_csv(match / "tracks.csv"), match / I.READS_FILE
    doc = json.loads(rp.read_text())
    doc["reads"] = EV.end_reads(EV.assign(E, {}, T), T, 10.0)
    rp.write_text(json.dumps(doc))
    assert [(r["frame"], r["team"], r["view"]) for r in doc["reads"]] == [(60, 5408, "blue")]
    monkeypatch.setenv("FRC_IDENTITY_LONE", "1")
    assert IW.apply("m", "0") == {"lone": 1} and json.loads(rp.read_text())["reads"] == []
    IW.apply("m", "0", lone_top=0.0)
    assert json.loads(rp.read_text())["reads"] == doc["reads"]


def test_a_frozen_picture_does_not_speak_again(match, monkeypatch):
    """The tracks repeat the last box through a broadcast stall (2 s of it here), so the crops cut there tie to the robot like any other."""
    from frc_vision_scout import stalls

    assert IW.apply("m", "1", dry=True)["reads"] == 3
    monkeypatch.setattr(stalls, "frame_map", lambda m, od=None: stalls.FrameMap([(50, 150)]))
    assert IW.apply("m", "1", dry=True)["reads"] == 0
    monkeypatch.setattr(stalls, "frame_map", lambda m, od=None: stalls.FrameMap([(150, 190)]))
    assert IW.apply("m", "1", dry=True)["reads"] == 3
