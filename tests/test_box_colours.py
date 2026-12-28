"""box_colours.py: which pieces of the detector count as the other alliance's colour, and what the match's files get from it."""
import json

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import box_colours as BC, config as cfg, identity as I
from frc_vision_scout.detect import load_detections

RED, BLUE = [1, 2, 3], [67, 51, 6002]


def piece(al, frames, own=0, read_own=0, other=0, read_other=0, total=None, top=0.0, agree=1.0, away=0.0, sure_of_it=0.7):
    """A row of pieces(): total for the box's own colour."""
    total = 15.0 * read_own - 15.0 * read_other if total is None else total
    return dict(alliance=al, frames=np.asarray(frames), sure=len(frames), f0=int(frames[0]), f1=int(frames[-1]), crops=5, own=own, read_own=read_own,
                read_other=read_other, sum=total, top=top, number=other, agree=agree, away=away, sure_of_it=sure_of_it)


def turned(*rows):
    G = BC.decide(pd.DataFrame([dict(r, piece=i) for i, r in enumerate(rows)]))
    return {int(r.piece): r.why for r in G.itertuples()}


F = np.arange(100)


def test_a_number_of_the_other_side_read_twice_turns_the_piece():
    assert turned(piece("red", F, other=67, read_other=2)) == {0: "number"}
    assert turned(piece("blue", F, other=2, read_other=2)) == {0: "number"}                               # the other way round too


@pytest.mark.parametrize("change", [dict(read_own=1, own=1), dict(top=5.0), dict(agree=0.6), dict(total=-12.0)])
def test_a_piece_with_anything_against_it_stays(change):
    assert turned(piece("red", F, **{"other": 67, "read_other": 2, "total": -40.0, **change})) == {}


def test_a_misread_number_does_not_turn_a_robot():
    """Texas, Apollo: the small numbers of a clearly red robot read twice as a blue team's."""
    twice, blue = dict(other=67, read_other=2), [piece("blue", F, own=t, read_own=1) for t in BLUE]
    assert turned(piece("red", F, **twice), *blue) == {} and turned(piece("red", F, **twice), *blue[:2]) == {0: "number"}      # blue has its three
    assert turned(piece("red", F, **twice), *blue[:2], piece("blue", F[:15])) == {}
    assert turned(piece("red", F, sure_of_it=1.0, **twice), *blue[:2]) == {}                  # certainly red, and a red robot may be hidden
    assert turned(piece("red", F, sure_of_it=1.0, **twice), *[piece("red", F[:30], own=t, read_own=1) for t in RED]) == {0: "number"}


@pytest.mark.parametrize("al,number,reads,total,top,agree,sure_of_it,short", [
    ("red", 9128, 2, -38.6, 2.9, 1.0, 1.0, 77), ("blue", 10385, 2, -55.9, 1.5, 0.8, 1.0, 63),         # qm29, qm31
    ("blue", 8177, 3, -39.3, 2.7, 1.0, 0.986, 30), ("blue", 6357, 2, -40.7, 3.3, 1.0, 0.999, 8)])     # qm32, sf8m1
def test_the_four_wrong_pieces_of_apollo(al, number, reads, total, top, agree, sure_of_it, short):
    """2026txcmp2, looked at in the video: the colour was right and the number misread. short: share of the piece (%) with at most two boxes of the other side."""
    p = piece(al, F, other=number, read_other=reads, total=total, top=top, agree=agree, sure_of_it=sure_of_it)
    foes = [piece(BC.other(al), F[:100 - short if k == 2 else 100]) for k in range(3)]
    assert turned(p, *foes) == {}
    assert turned(p, *foes[:2]) == {}                                                         # each of the two conditions alone keeps it
    assert turned({**p, "sure_of_it": 0.7}, *foes) == {} and turned({**p, "sure_of_it": 0.7}, *foes[:2]) == {0: "number"}


def test_one_read_needs_three_more_robots_of_the_colour():
    one = piece("red", F, other=67, read_other=1, total=-25.0)
    others = [piece("red", F, own=t, read_own=1) for t in RED]
    assert turned(one) == {} and turned(one, *others[:2]) == {} and turned(one, *others) == {0: "number"}
    assert turned(one, *others[:2], piece("red", F[:20], own=3, read_own=1)) == {}


def test_a_piece_without_a_read_turns_only_where_no_robot_of_its_colour_is_left():
    known = piece("red", F, other=67, read_other=3)                       # what the rest of the match knows: 67 looks red here
    late = np.arange(200, 260)
    mute, others = piece("red", late, total=-3.0), [piece("red", late, own=t, read_own=1) for t in RED]
    assert turned(known, mute, *others) == {0: "number", 1: "full"}
    assert turned(mute, *others) == {}                                     # nobody of the other side was ever seen in this colour
    assert turned(known, mute, *others[:2]) == {0: "number"}               # it can be the third red robot
    assert turned(known, mute, *others[:2], piece("red", late)) == {0: "number"}                          # a fourth box, but nobody knows whose the third is
    assert turned(known, mute, *others[:2], piece("red", late, own=2, read_own=1)) == {0: "number"}       # one number on two boxes is one robot
    assert turned(known, piece("red", late, other=51, total=-6.0), *others) == {0: "number"}              # its crops say another number
    assert turned(known, piece("red", late, total=3.0), *others) == {0: "number"}                         # or speak for red
    assert turned(known, mute, *others, *[piece("blue", late, own=t, read_own=1) for t in BLUE]) == {0: "number"}     # blue has its three
    assert turned(known, piece("red", late[:10]), *others) == {0: "number"}
    said = dict(other=67, total=-6.0)
    assert turned(known, piece("red", late, away=0.7, **said)) == {0: "number", 1: "full"} and turned(known, piece("red", late, away=0.5, **said)) == {0: "number"}
    assert turned(known, piece("red", late, away=1.0)) == {0: "number"}      # crops that say nothing: perhaps the second box of a red robot


def test_three_robots_of_the_colour_on_other_boxes():
    d = pd.DataFrame([dict(frame=f, x0=x, y0=300.0, x1=x + 80, y1=360.0, conf=.9, p_red=1.0) for f in range(10) for x in (100.0, 400.0)])
    tracks = [{"dets": list(range(0, 20, 2))}, {"dets": list(range(1, 20, 2))}]
    T = pd.DataFrame([dict(frame=f, x0=x, y0=300.0, x1=x + 80, y1=360.0, status="detected" if f < 8 else "coasted", alliance="red") for f in range(10) for x in (100.0, 700.0, 900.0)])
    assert BC.elsewhere(d, tracks, T).tolist() == [0.0, 0.8]              # the first is one of the three itself
    assert BC.elsewhere(d, tracks, T[T.x0 < 900]).tolist() == [0.0, 0.0] and BC.elsewhere(d, tracks, T.assign(alliance="blue")).tolist() == [0.0, 0.0]
    assert BC.elsewhere(d, tracks, T.replace({"x0": {700.0: 460.0}, "x1": {780.0: 540.0}})).tolist() == [0.0, 0.0]      # one of them touches the box: the same robot twice
    assert BC.elsewhere(d, tracks, None).tolist() == [0.0, 0.0]


@pytest.fixture
def match(tmp_path, monkeypatch):
    """Two boxes a frame over 200 frames: red 1, and blue 67 whose box is red (with a second box the tracker merges, and a weak blue one, so the detector is not certain)."""
    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(cfg, "use_match", lambda m: None)
    od, wd = cfg.out_dir("m"), cfg.work_dir("m", "identity")
    od.mkdir(parents=True, exist_ok=True)
    L = []
    for f in range(200):
        for x, al, c in ((300, "red", .9), (900, "red", .8), (905, "red", .1), (902, "blue", .2)):
            L.append(dict(frame=f, x0=x + f, y0=300.0, x1=x + f + 80.0, y1=360.0, alliance=al, conf=c, bx=x + f + 40.0, by=350.0))
    D = pd.DataFrame(L)
    D.to_csv(od / "detections.csv", index=False)
    (od / "match.json").write_text(json.dumps({"teams": {"red": RED, "blue": BLUE}}))
    d = D[D.conf >= .5].reset_index(drop=True)
    d = d[d.frame % 20 == 0].reset_index(drop=True)
    S = np.full((len(d), 6), -30.0)
    S[(d.x0 - d.frame == 300).to_numpy(), 0] = -5.0
    S[(d.x0 - d.frame == 900).to_numpy(), 3] = -5.0
    S[np.arange(len(d)), 5] += np.arange(len(d)) % 3                       # the scores are never all the same
    np.savez(wd / "window_scores.npz", scores=S.astype(np.float32), crop=np.arange(len(d)), window=np.array(["strip"] * len(d)), teams=np.array(RED + BLUE),
             frame=d.frame.to_numpy(), box=d[["x0", "y0", "x1", "y1"]].to_numpy(float), alliance=d.alliance.to_numpy().astype(str), conf=d.conf.to_numpy(float))
    sc = I.summarise(d.assign(overlap=0.0), S, [(i, "strip") for i in range(len(d))], {"red": RED, "blue": BLUE})
    sc[I.SCORE_COLS + [f"s{t}" for t in RED + BLUE]].to_csv(od / I.SCORES_FILE, index=False)
    (od / I.READS_FILE).write_text(json.dumps({"teams": {"red": RED, "blue": BLUE}, "settings": {"read_margin": 10.0}, "n_reads": 0, "reads_per_team": {},
                                               "reads": I.reads_from_scores(sc, 10.0)}, indent=1))
    from frc_vision_scout import field, overlay, track as TR

    class Cal:
        class camera:
            center = np.array([8.0, -10.0, 5.0])

        @staticmethod
        def image_to_field(uv, z):
            return np.c_[uv[:, 0] / 100.0, uv[:, 1] / 100.0]

    monkeypatch.setattr(field, "load_calibration", lambda m: Cal)
    monkeypatch.setattr(overlay, "load_summary", lambda m: {"events": {"match_start": 0, "match_end": 200}})
    monkeypatch.setattr(TR, "position_offset_m", lambda: 0.0)
    return od


def test_the_files_of_a_match(match):
    names = ("detections.csv", I.SCORES_FILE, I.READS_FILE)
    before = {n: (match / n).read_bytes() for n in names}
    r = BC.apply("m", dry=True)
    assert [(p["from"], p["to"], p["why"], p["number"]) for p in r["pieces"]] == [("red", "blue", "number", 67)] and r["boxes"] == 400
    assert not (match / BC.FILE).exists() and {n: (match / n).read_bytes() for n in names} == before
    r = BC.apply("m")
    assert r["changed"] and r["answers"] == 10
    d = load_detections("m")
    assert set(d.alliance[d.x0 - d.frame >= 900]) == {"blue"} and set(d.alliance[d.x0 - d.frame == 300]) == {"red"}
    assert (match / "detections.csv").read_bytes() == before["detections.csv"]
    sc, doc = pd.read_csv(match / I.SCORES_FILE), json.loads((match / I.READS_FILE).read_text())
    assert set(sc.pred[sc.alliance == "blue"]) == {67} and set(sc.pred[sc.alliance == "red"]) == {1} and doc["reads_per_team"]["67"] == 10
    assert {(q["team"], q["alliance"]) for q in doc["reads"]} == {(1, "red"), (67, "blue")}
    old = pd.read_csv(pd.io.common.BytesIO(before[I.SCORES_FILE]))
    pd.testing.assert_frame_equal(sc[sc.alliance == "red"], old[sc.alliance == "red"])                    # the other rows are what they were
    after = {n: (match / n).read_bytes() for n in (*names, BC.FILE)}
    assert not BC.apply("m")["changed"] and {n: (match / n).read_bytes() for n in after} == after          # a second call changes nothing
    r = BC.apply("m", undo=True)
    assert r["changed"] and not (match / BC.FILE).exists()
    assert set(pd.read_csv(match / I.SCORES_FILE).alliance) == {"red"} and json.loads((match / I.READS_FILE).read_text())["reads_per_team"]["67"] == 0


def test_a_piece_the_look_refused_stays(match):
    (match / BC.REFUSED).write_text(json.dumps({"refused": [[0, 199]], "checked_by": "a Claude agent", "note": "the neighbour's number"}))
    r = BC.apply("m")
    assert r["pieces"] == [] and not r["changed"] and not (match / BC.FILE).exists()
    (match / BC.REFUSED).write_text(json.dumps({"refused": [[0, 150]]}))
    with pytest.raises(SystemExit, match="1 pieces refused, 0 of them found"):
        BC.apply("m", dry=True)


def test_the_file_counts_only_for_its_own_detections(match):
    BC.apply("m")
    p = match / "detections.csv"
    p.write_text(p.read_text() + "0,1.0,1.0,2.0,2.0,red,0.1,1.0,1.0\n")
    assert set(load_detections("m").alliance[lambda s: s.index < 3]) == {"red"}


def test_the_headings_looks_get_the_colour_that_counts(match, monkeypatch):
    from frc_vision_scout import headings as HD

    class Cam:
        def __init__(self, c):
            pass

        def to_plane(self, uv, z):
            return uv / 100.0

    monkeypatch.setattr(HD, "Cam", Cam)
    (match / "calibration.json").write_text(json.dumps({"camera": {}}))
    fr, cam, xy = np.array([50, 50, 50]), np.array([0, 0, 1]), np.array([[3.9, 3.5], [9.9, 3.5], [9.9, 3.5]])
    assert BC.looks(match, fr, np.zeros(3, int), cam, xy).tolist() == [0, 0, 0]
    BC.apply("m")
    assert BC.looks(match, fr, np.zeros(3, int), cam, xy).tolist() == [0, 1, 0]                            # only the field camera's


def test_a_crop_answered_again_goes_through_the_check_of_the_other_alliance(match):
    """The reading's settings do not name the check of the small reader, its column does. The turned boxes say 67, and red 1 is far ahead of the other red numbers:
    back in red they gave ten reads of 1 that the reading itself had refused."""
    wp = cfg.work_dir("m", "identity") / "window_scores.npz"
    z = dict(np.load(wp))
    on = z["box"][:, 0] - z["frame"] == 900
    z["scores"][on] = [-12, -24, -30, -0.5, -20, -30]
    np.savez(wp, **z)
    d = pd.DataFrame(z["box"], columns=["x0", "y0", "x1", "y1"]).assign(frame=z["frame"], alliance=z["alliance"], conf=z["conf"], overlap=0.0)
    d = d.assign(bx=d.x0 + 40.0, by=350.0)
    teams = {"red": RED, "blue": BLUE}
    sc = I.mark_other_alliance(I.summarise(d, z["scores"], [(i, "strip") for i in range(len(d))], teams), teams)
    sc[I.SCORE_COLS + ["other"] + [f"s{t}" for t in RED + BLUE]].to_csv(match / I.SCORES_FILE, index=False)
    doc = json.loads((match / I.READS_FILE).read_text())
    (match / I.READS_FILE).write_text(json.dumps({**doc, "reads": I.reads_from_scores(sc, 10.0)}))
    reads = lambda: [(r["frame"], r["team"], r["alliance"]) for r in json.loads((match / I.READS_FILE).read_text())["reads"]]      # noqa: E731
    marks = lambda: pd.read_csv(match / I.SCORES_FILE)[["alliance", "margin", "other"]]      # noqa: E731
    first, was = reads(), marks()
    assert {t for _, t, _ in first} == {1} and len(first) == 10 and was.other.sum() == 10
    BC.apply("m")
    assert sorted(t for _, t, _ in reads()) == [1] * 10 + [67] * 10 and marks().other.sum() == 0
    BC.apply("m", undo=True)
    assert sorted(reads()) == sorted(first)
    pd.testing.assert_frame_equal(marks(), was)


def test_a_correction_that_was_stopped_is_finished_by_the_next_call(match, monkeypatch):
    from frc_vision_scout import identity_weak as IW

    real, stop = IW.replace, [I.SCORES_FILE]
    monkeypatch.setattr(IW, "replace", lambda p, w: real(p, w) if p.name not in stop else (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        BC.apply("m")
    stop.clear()
    BC.apply("m")
    got = {n: (match / n).read_bytes() for n in (I.SCORES_FILE, I.READS_FILE, BC.FILE)}
    BC.apply("m", undo=True)
    BC.apply("m")
    assert got == {n: (match / n).read_bytes() for n in got}
    assert json.loads(got[I.READS_FILE])["reads_per_team"] == {"1": 10, "2": 0, "3": 0, "67": 10, "51": 0, "6002": 0}


def test_the_scores_keep_their_teams_when_the_schedule_is_put_in_another_order(match):
    (match / "match.json").write_text(json.dumps({"teams": {"red": RED[::-1], "blue": BLUE[::-1]}}))
    c = BC.stored_crops("m")
    assert set(c.s67[c.x0 - c.frame == 900]) == {-5.0} and set(c.s1[c.x0 - c.frame == 300]) == {-5.0}


def test_a_correction_taken_back_leaves_the_doubt_as_it_was(match):
    """Strip and dark are measured once, while the picture is there, in the colour of that time. They were wiped with the first turn, and a doubted number came back as a sure one."""
    p = match / I.SCORES_FILE
    sc = pd.read_csv(p)
    turned = (sc.x0 - sc.frame == 900).to_numpy()
    sc.assign(strip=np.where(turned, .1, .8), dark=.5, doubt=turned.astype(int)).to_csv(p, index=False)
    was = pd.read_csv(p)
    BC.apply("m")
    now = pd.read_csv(p)
    assert now.alliance[turned].eq("blue").all() and now.doubt.sum() == 0 and now.strip.equals(was.strip)
    BC.apply("m", undo=True)
    cols = ["alliance", "pred", "strip", "dark", "doubt"]
    pd.testing.assert_frame_equal(pd.read_csv(p)[cols], was[cols])
