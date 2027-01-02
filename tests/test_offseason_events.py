"""Off-season events (config.OFFSEASON_EVENTS, offseason.py): the looser rules, and that no official match takes another step because of them."""
import json

import cv2
import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import batch_matcher as BM, box_colours as BC, config as cfg, dashboard_export as DE, dashboard_season as DS
from frc_vision_scout import field as FD, identity as I, identity_short as SH, identity_small as SM, offseason as OFF, tba, track_identity as TI

RED, BLUE = [1, 2, 3], [67, 51, 6002]
TEAMS = {"red": RED, "blue": BLUE}
OFFICIAL, OFF_M = "2026onwel_qm1", "2026iri_qm1"


# ---------------------------------------------------------------------------- which events
def test_only_the_named_events_are_used(monkeypatch):
    monkeypatch.delenv("FRC_INCLUDE_OFFSEASON", raising=False)
    monkeypatch.setattr(cfg, "event_type", lambda k: {"2026onwel": 1, None: None}.get(k, 99))
    for ek in cfg.OFFSEASON_EVENTS:
        assert not cfg.event_excluded(ek) and cfg.offseason_event(ek) and cfg.after_season(ek) and cfg.offseason_match(f"{ek}_qm1")
    assert cfg.event_excluded("2026mirr") and not cfg.offseason_event("2026mirr") and cfg.match_excluded("2026mirr_qm1")
    assert not cfg.event_excluded("2026onwel") and not cfg.offseason_match(OFFICIAL) and not cfg.after_season("2026onwel")
    monkeypatch.setenv("FRC_INCLUDE_OFFSEASON", "1")      # lets the others in, but not into the season's numbers, and not with the looser rules
    assert not cfg.event_excluded("2026mirr") and cfg.after_season("2026mirr") and not cfg.offseason_event("2026mirr")


def test_demo_numbers():
    assert all(OFF.not_official(t) for t in (9980, "9981", 9999)) and not any(OFF.not_official(t) for t in (610, 10015, None, "", "x"))


# ---------------------------------------------------------------------------- numbers
def _look(*numbers, sure=-0.01):
    """Log probabilities of the look-and-read network for strips that say these numbers."""
    lp = np.full((len(numbers), SM.DIGITS, 11), -8.0)
    for i, n in enumerate(numbers):
        for k, c in enumerate(str(n)):
            lp[i, k, int(c)] = sure
        lp[i, len(str(n)):, SM.BLANK] = sure
    return lp


def test_the_number_a_strip_says_by_itself():
    lp = _look(67, 9999, 10015)
    assert OFF.free_numbers(lp, SM.DIGITS, SM.BLANK).tolist() == [67, 9999, 10015]
    ctc = np.full((1, 12, 11), -8.0)
    for k, c in enumerate([SM.BLANK, 6, 6, SM.BLANK, 6, 1, 1, SM.BLANK, 0, SM.BLANK, SM.BLANK, SM.BLANK]):
        ctc[0, k, c] = -0.01
    assert OFF.free_numbers(ctc, SM.DIGITS, SM.BLANK).tolist() == [6610]
    s = OFF.free_scores(lp, np.array([67, 9999, 0]), SM.number_scores)
    assert s[0] > -1 and s[1] > -1 and s[2] == -np.inf


def _scores(*best):
    """One crop a row, all red: (the best listed score, the number read freely, its score)."""
    rows = [dict(alliance="red", pred=1, margin=20.0, s1=a, s2=a - 20, s3=a - 30, s67=-60.0, s51=-60.0, s6002=-60.0, free=n, free_score=f) for a, n, f in best]
    return pd.DataFrame(rows)


def test_a_number_nobody_has_is_no_read():
    sc = OFF.mark_unlisted(_scores((-40.0, 9999, -1.0), (-5.0, 7, -1.0), (-1.0, 1, -1.0), (-40.0, 67, -1.0), (-3.0, 0, -np.inf)), TEAMS)
    assert sc.margin.tolist() == [0.0, 0.0, 20.0, 20.0, 20.0] and sc.unlisted.tolist() == [9999, 0, 0, 0, 0]


def _entry(**more):
    (cfg.out_dir(OFF_M) / "match.json").write_text(json.dumps({"teams": TEAMS, "also_worn": [{"team": 67, "number": 7520, "why": "on three sides", "checked_by": "a test", **more}]}))


def test_another_number_that_a_listed_robot_carries(tmp_path, monkeypatch):
    sc = _scores((-40.0, 7520, -0.1), (-40.0, 7520, -0.1), (-40.0, 9999, -0.1), (-0.5, 1, -0.5))
    sc.loc[1, "alliance"] = "blue"
    plain = OFF.mark_unlisted(sc, TEAMS)
    assert plain.unlisted.tolist() == [7520, 7520, 9999, 0] and OFF.count_worn(sc, TEAMS, {}) is sc
    _entry()
    assert OFF.also_worn(OFF_M) == {7520: 67}
    got = OFF.mark_unlisted(OFF.count_worn(sc, TEAMS, OFF.also_worn(OFF_M)), TEAMS)
    assert got.unlisted.tolist() == [0, 0, 9999, 0] and got.worn_number.tolist() == [7520, 7520, 0, 0] and got.s67.tolist() == [-0.1, -0.1, -60.0, -60.0]
    assert (got.pred[1], got.margin[1]) == (67, 59.9)                                     # a read on a box of its own alliance's colour
    assert I.mark_other_alliance(got, TEAMS).margin.tolist() == [0.0, 59.9, 0.0, 20.0]      # on the other colour no read, but it says whose robot this is
    assert got.iloc[3][sc.columns].equals(plain.iloc[3][sc.columns])
    assert OFF.robot_notes(OFF_M, {"B1": {"team": "67", "alliance": "blue"}, "B2": {"team": "51", "alliance": "blue"}}) == {"B1": {"bumper_number": 7520}}
    for bad in (dict(team=68), dict(number=1), dict(why="")):
        _entry(**bad)
        with pytest.raises(ValueError, match="also_worn"):
            OFF.also_worn(OFF_M)


def test_a_carried_number_keeps_the_readers_floor():
    sc = _scores((-40.0, 7520, -14.0), (-40.0, 7520, -0.2), (-40.0, 7520, -14.0)).assign(alliance=["blue", "blue", "red"])
    sc = I.mark_unlikely(sc, TEAMS, -9.0)
    assert sc.unlikely.tolist() == [1, 1, 1]
    got = OFF.count_worn(sc, TEAMS, {7520: 67}, -9.0)
    assert got.unlikely.tolist() == [1, 0, 1] and got.margin.tolist() == [0.0, 59.8, 0.0]      # -14 is no read, as for a number on the list
    assert got.worn_number.tolist() == [7520] * 3
    again = I.mark_unlikely(OFF.count_worn(sc, TEAMS, {7520: 67}), TEAMS, -9.0)                   # the colour step puts the floor on afterwards
    assert again.margin.tolist() == [0.0, 59.8, 0.0]


def test_a_carried_number_like_a_listed_one_is_refused():
    """752 may be the listed 7520 with its last digit hidden."""
    teams = {"red": [7520, 2, 3], "blue": [9990, 51, 6002]}

    def entry(number):
        (cfg.out_dir(OFF_M) / "match.json").write_text(json.dumps({"teams": teams, "also_worn": [{"team": 9990, "number": number, "why": "x", "checked_by": "a test"}]}))
        return OFF.also_worn(OFF_M)

    for number in (752, 75, 7521, 7420, 600, 9980, 75201):
        with pytest.raises(ValueError, match="also_worn"):
            entry(number)
    assert entry(8044) == {8044: 9990} and entry(7205) == {7205: 9990}


def test_an_entry_from_after_the_reading_stops_the_match():
    """Half used, the kept answers would call those crops unlisted while the site names the number."""
    reads, scores = (cfg.out_dir(OFF_M) / f for f in (I.READS_FILE, I.SCORES_FILE))
    (cfg.out_dir(OFF_M) / "match.json").write_text(json.dumps({"teams": TEAMS}))
    sc = pd.DataFrame([dict(frame=1, alliance="red", conf=.9, x0=1.0, y0=1.0, x1=2.0, y1=2.0, bx=1.5, by=2.0, overlap=0.0, n_windows=1, pred=1, second=2, margin=20.0,
                            cand1_score=-1.0, cand2_score=-21.0, cand3_score=-30.0, s1=-1.0, s2=-21.0, s3=-30.0, s67=-60.0, s51=-60.0, s6002=-60.0)])
    assert "also_worn" not in I.write_outputs(OFF_M, sc, TEAMS, {**I.DEFAULTS, "model": "x"}, {}) and OFF.worn_when_read(OFF_M) == {}
    slots = {"B1": {"team": "67", "alliance": "blue"}}
    _entry()
    for step in (OFF.worn_when_read, lambda m: OFF.robot_notes(m, slots)):
        with pytest.raises(RuntimeError, match="--from identify"):
            step(OFF_M)
    assert I.write_outputs(OFF_M, sc, TEAMS, {**I.DEFAULTS, "model": "x"}, {})["also_worn"] == {"7520": 67}      # read again
    assert OFF.worn_when_read(OFF_M) == {7520: 67} and OFF.robot_notes(OFF_M, slots) == {"B1": {"bumper_number": 7520}}
    _entry(team=51)
    with pytest.raises(RuntimeError, match="also_worn"):
        OFF.worn_when_read(OFF_M)
    (cfg.out_dir(OFF_M) / "match.json").write_text(json.dumps({"teams": TEAMS}))                       # taken out again
    with pytest.raises(RuntimeError, match="also_worn"):
        OFF.worn_when_read(OFF_M)
    _entry()                                                                                        # a reading from before it was written down
    reads.write_text("{}")
    scores.write_text("frame,worn_number\n1,0\n2,7520\n")
    assert OFF.worn_when_read(OFF_M) == {7520: 67}


def test_the_colour_step_counts_the_carried_number_too():
    wd = cfg.work_dir(OFF_M, "identity")
    wd.mkdir(parents=True, exist_ok=True)
    (cfg.out_dir(OFF_M) / I.READS_FILE).write_text("{}")
    np.savez_compressed(wd / "window_scores.npz", scores=np.array([[-50.0, -50, -50, -40, -50, -50], [-1.0, -50, -50, -50, -50, -50]], np.float32), crop=np.array([0, 1]), window=np.array([SH.SMALL] * 2),
                        teams=np.array(RED + BLUE), frame=np.array([5, 5]), box=np.array([[0.0, 0, 9, 9], [50.0, 0, 59, 9]]), alliance=np.array(["red", "red"]),
                        free_crop=np.array([0, 1]), free=np.array([7520, 1]), free_score=np.array([-0.1, -1.0]))
    (cfg.out_dir(OFF_M) / "match.json").write_text(json.dumps({"teams": TEAMS}))
    assert BC.stored_crops(OFF_M).free.tolist() == [7520, 1]
    _entry()
    (cfg.out_dir(OFF_M) / I.READS_FILE).write_text(json.dumps({"also_worn": {"7520": 67}}))
    c = BC.stored_crops(OFF_M)
    assert c.free.tolist() == [67, 1] and c.s67.tolist() == [pytest.approx(-0.1), -50.0] and len(OFF.evidence(c, TEAMS, -30.0)) == 2


def test_a_reader_without_a_floor_is_refused_off_season_only():
    class Big:
        pass

    assert OFF.arm(Big(), OFFICIAL) is False
    with pytest.raises(RuntimeError, match="small bumper reader"):
        OFF.arm(Big(), OFF_M)
    r = SM.SmallReader.__new__(SM.SmallReader)
    r.floor = -30.0
    assert OFF.arm(r, OFF_M) and r.want_free and not OFF.arm(r, OFFICIAL) and not r.want_free      # the same reader goes back to normal


def test_what_is_painted_on_a_bumper():
    free = pd.DataFrame(dict(frame=np.arange(0, 600, 30), unlisted=9999, free_score=-0.5, margin=0.0))
    one = ["R1"] * 20
    assert OFF.painted(free, one, TEAMS, 30.0) == {"R1": {"number": 9999, "crops": 20}}
    assert OFF.painted(free[:11], one[:11], TEAMS, 30.0) == {}                                   # too few
    assert OFF.painted(free.assign(frame=np.arange(20)), one, TEAMS, 30.0) == {}                 # one moment
    assert OFF.painted(free.assign(free_score=-3.0), one, TEAMS, 30.0) == {}                     # the reader is not sure itself
    assert OFF.painted(free.assign(unlisted=600), one, TEAMS, 30.0) == {}                        # part of 6002
    assert OFF.painted(free.assign(unlisted=6082), one, TEAMS, 30.0) == {}                       # 6002, one digit misread
    own = pd.concat([free, free.assign(unlisted=0, margin=20.0)], ignore_index=True)
    assert OFF.painted(own, one * 2, TEAMS, 30.0) == {}                                          # its own number as often
    assert [OFF.edits(a, b) for a, b in (("3642", "3045"), ("9999", "9980"), ("10", "610"), ("67", "67"))] == [2, 2, 1, 0]


# ---------------------------------------------------------------------------- colours
F = np.arange(100)


def piece(al, frames, own=0, read_own=0, other=0, read_other=0, total=None, top=0.0, agree=1.0, away=0.0, sure_of_it=0.7, home="", when=None):
    total = 15.0 * read_own - 15.0 * read_other if total is None else total
    return dict(alliance=al, frames=np.asarray(frames), sure=len(frames), f0=int(frames[0]), f1=int(frames[-1]), crops=5, own=own, read_own=read_own,
                read_other=read_other, sum=total, top=top, number=other, agree=agree, away=away, sure_of_it=sure_of_it, home=home,
                when=np.asarray(frames)[:read_other] if when is None else np.asarray(when))


def turned(*rows, loose={**TEAMS, "fps": 30.0}):
    G = BC.decide(pd.DataFrame([dict(r, piece=i) for i, r in enumerate(rows)]), loose)
    return {int(r.piece): r.why for r in G.itertuples()}


def test_a_team_that_wears_the_other_colour_all_match():
    """The detector is right about the colour (certain), which the usual rule takes as a reason to keep it."""
    a = piece("red", F, other=67, read_other=2, sure_of_it=1.0, home="blue")
    b = piece("red", F + 200, other=67, read_other=1, total=-12.0, top=6.0, sure_of_it=1.0)
    assert turned(a, b) == {0: "worn", 1: "worn"} and turned(a, b, loose=None) == {}
    assert turned({**a, "home": ""}) == {}                                                                       # two reads in a match can be misread ones
    assert turned({**a, "home": ""}, b, piece("blue", F + 400, own=67, read_own=3)) == {}                        # seen in its own colour as well
    assert turned(a, b, *[piece("blue", np.arange(400), own=t, read_own=1) for t in BLUE]) == {}      # its alliance has its three


def test_the_same_misread_again_and_again_turns_nobody():
    """Three misread numbers on a robot of the red alliance: nothing else says that it is a blue one, or its own number was read on it as well."""
    a, b = piece("red", F, other=67, read_other=2, sure_of_it=1.0), piece("red", F + 200, other=67, read_other=1, sure_of_it=1.0)
    assert turned(a, b) == {}
    assert turned(a, {**b, "read_own": 1, "own": 2, "home": "blue"}) == {}                       # its own number, once
    often = piece("red", F + 200, other=67, read_other=12, read_own=1, own=2, total=-170.0, sure_of_it=1.0, home="blue")
    assert turned(often) == {0: "worn"} and turned({**often, "read_own": 2}) == {}               # one misread in thirteen does not undo it, two do
    many = piece("red", np.arange(600), other=67, read_other=8, sure_of_it=1.0, when=np.arange(0, 600, 75))
    assert turned(many) == {0: "worn"}                                                           # eight reads over 17 s
    assert turned({**many, "when": np.arange(8)}) == {}                                          # within one look
    four = [piece("red", F, own=t, read_own=1) for t in RED]
    assert set(turned(a, b, *four)) == {0, 1}                                         # a fourth red robot


def test_one_robot_of_each_alliance_in_the_other_colour():
    """Three boxes of each colour the whole match: neither alliance is a robot short, and both pieces are turned or neither."""
    T = np.arange(600)
    mine = [piece("red", T, own=t, read_own=3, home="red") for t in RED[:2]] + [piece("blue", T, own=t, read_own=3, home="blue") for t in BLUE[:2]]
    swap = [piece("red", T, other=6002, read_other=4, sure_of_it=1.0, home="blue"), piece("blue", T, other=3, read_other=4, sure_of_it=1.0, home="red")]
    got = turned(*mine, *swap)
    assert set(got) == {4, 5} and turned(*mine, *swap, loose=None) == {}
    blank = [{**x, "number": 0, "read_other": 0, "sum": 0.0, "when": T[:0]} for x in swap]      # no number to read on either: the line-up alone
    assert turned(*mine, *blank) == {4: "start", 5: "start"}
    assert turned(*mine, swap[0], {**swap[1], "number": 0, "read_other": 0, "sum": 0.0, "home": "blue", "own": 51, "read_own": 3}) == {}      # then blue would have four


def test_the_robot_in_the_line_up_of_the_other_colour():
    reds, blues = [piece("red", F, home="red") for _ in RED], [piece("blue", F, home="blue") for _ in range(2)]
    odd = piece("red", F, home="blue")
    assert turned(*reds, *blues, odd) == {5: "start"} and turned(*reds, *blues, odd, loose=None) == {}
    assert turned(*reds, *blues, {**odd, "read_own": 1, "own": 2}) == {}                          # its number is a red one
    assert turned(*reds, *blues) == {}
    there = {**odd, "number": 51, "read_other": 1, "sum": -15.0}                                   # its number is on a blue robot at the same time
    assert turned(*reds, *blues, there) == {5: "start"} and turned(*reds, *blues[1:], piece("blue", F, own=51, read_own=2, home="blue"), there) == {}
    assert turned(*reds, *blues, odd, piece("red", F, home="blue")) == {}                         # two of them on one half: the fit or the clock is wrong


def test_the_line_up_says_enough_with_robots_out_of_sight():
    """2026iri_qm60: four of six in sight, black bumpers taken for red on the blue half. A referee there neither drives nor has a number."""
    reds, blues = [piece("red", F, home="red") for _ in range(2)], [piece("blue", F, home="blue")]
    def start(ends, **k):
        rows = [dict(r, ends=((12, 4), (12, 4))) for r in (*reds, *blues)] + [dict(piece("red", F, home="blue", **k), ends=ends)]
        return turned(*rows)
    assert start(((4.8, 0.8), (8.0, 1.7))) == {3: "start"} and start(((3.5, 4.5), (3.4, 4.4))) == {}
    assert start(((3.5, 4.5), (3.4, 4.4)), other=67, read_other=1) == {3: "start"}
    assert start(((4.8, 0.8), (8.0, 1.7)), own=2, read_own=1) == {}
    assert turned(*[dict(r, ends=((12, 4), (12, 4))) for r in (*reds, *blues)], dict(piece("red", F[:12], home="blue"), ends=((4, 1), (8, 1)))) == {}      # hardly seen there


def test_the_line_up_piece_of_a_robot_read_as_its_own_colour_right_after():
    """A red robot that starts on the blue half: the piece that goes on where the line-up piece ends says a red number again and again."""
    T, still = np.arange(600), lambda x: ((x, 4), (x, 4))
    rest = [dict(piece(a, T, home=a), ends=still(x)) for a, x in (("red", 13), ("red", 14), ("blue", 3), ("blue", 2))]
    first = dict(piece("red", T[:200], home="blue"), ends=((7.5, 4), (5, 4)))
    after = lambda a, b, **k: dict(piece("red", T[a:b], **k), ends=((5, 4), (5, 4)))      # noqa: E731
    assert turned(*rest, first)[4] == "start"
    assert 4 not in turned(*rest, first, after(202, 600, own=1, read_own=9))
    assert 4 not in turned(*rest, first, after(202, 300), after(302, 600, own=1, read_own=9))      # with a piece nobody could read in between
    assert turned(*rest, first, after(202, 600, own=1, read_own=1))[4] == "start"                  # one read can be a misread
    assert turned(*rest, first, after(400, 600, own=1, read_own=9))[4] == "start"                  # long after
    assert turned(*rest, first, dict(after(202, 600, own=1, read_own=9), ends=((9, 7), (9, 7))))[4] == "start"      # elsewhere


def _way(*rows):
    """Pieces with the places where they begin and end: (colour, first frame, last frame, (x, y), (x, y), what was read ...)."""
    return pd.DataFrame([dict(piece(al, np.arange(a, b + 1), **{"home": "", **k}), ends=((p), (q))) for al, a, b, p, q, k in rows])


def _same(P, turned):
    return OFF.same_robot(P.assign(short=1.0), P.loc[turned].assign(why="worn"), 30.0)


def test_pieces_nobody_could_read_go_with_the_robot_they_belong_to():
    read = dict(other=67, read_other=3)
    chain = _way(("red", 0, 100, (3, 3), (4, 3), {}), ("red", 110, 200, (4, 4), (8, 4), {}), ("red", 210, 400, (8, 5), (9, 5), read))
    assert sorted(_same(chain, [2])) == [0, 1]                                                   # backwards in time as well, piece by piece
    far = _way(("red", 0, 100, (3, 3), (4, 3), {}), ("red", 110, 400, (15, 7), (9, 5), read))
    assert _same(far, [1]) == []
    assert _same(far.assign(home=["blue", ""]), [1]) == [0]                                      # the line-up of its own alliance settles it
    two = _way(("red", 0, 400, (3, 3), (4, 3), read), ("red", 0, 400, (5, 3), (5, 3), {}), ("red", 410, 600, (4, 4), (8, 4), {}))
    assert _same(two, [0]) == []                                                                 # two robots of the colour were there: nobody knows which
    beside = _way(("red", 0, 400, (3, 3), (4, 3), read), ("red", 410, 600, (4, 4), (8, 4), {}), ("red", 610, 900, (8, 4), (9, 4), dict(own=1, read_own=3)))
    assert _same(beside, [0]) == []
    there = _way(("red", 405, 605, (9, 4), (8, 4), dict(own=1, read_own=3)))                     # the same number on another robot all that time
    assert _same(pd.concat([beside, there], ignore_index=True), [0]) == [1]
    blues = [("blue", 110, 200, (9, y), (9, y), {}) for y in (1, 3, 5)]
    assert _same(_way(*[tuple(r) for r in (("red", 0, 100, (3, 3), (4, 3), read), ("red", 110, 200, (4, 4), (8, 4), {}))], *blues), [0]) == []      # nobody is missing


def test_a_piece_with_a_weak_word_for_the_robot_or_right_where_it_was():
    """2026onsca1_qm13: 9990 in red, playing blue; its crops lean to 9990 without being reads, and one of them leans the other way."""
    read, poor = dict(other=67, read_other=3), dict(other=67, total=-23.3, top=8.4)
    assert _same(_way(("red", 0, 100, (3, 3), (3.4, 4.4), read), ("red", 102, 600, (3.5, 4.3), (3, 1), poor)), [0]) == [1]      # it goes on there
    alone = _way(("red", 0, 100, (3, 3), (3, 3), read), ("red", 400, 600, (9, 7), (3, 1), dict(poor, top=-2.0)))
    assert _same(alone, [0]) == [1]                                                              # enough of it together, with no neighbour
    assert _same(alone.assign(sum=[-45.0, -12.0]), [0]) == [] and _same(alone.assign(number=[67, 51]), [0]) == []
    jump = (("red", 0, 100, (2, 3.7), (2, 3.7), read), ("red", 101, 300, (2.1, 3.8), (3, 3), {}))
    other = ("red", 0, 80, (2, 2), (2, 2), dict(own=2, read_own=2))                                # 1.8 m away, seen last 0.7 s before
    assert _same(_way(*jump, other), [0]) == [1]
    assert _same(_way(*jump, (*other[:4], (2, 3), other[5])), [0]) == []                            # both near: nobody knows which


def test_what_goes_on_after_a_piece_found_by_the_full_rule():
    T = np.arange(600)
    rows = [piece("red", T, own=t, read_own=3) for t in RED] + [piece("red", T[:200], other=67, read_other=4, home="blue"), piece("red", T[250:400], away=1.0), piece("red", T[405:410])]
    got = turned(*[dict(r, ends=((3, 3), (3, 3)) if k > 2 else ((14, k), (14, k))) for k, r in enumerate(rows)])
    assert set(got) == {3, 4, 5}


def test_where_a_piece_stood_at_the_start():
    d = pd.DataFrame([dict(frame=f, fx=x, conf=.9) for f in range(100, 200) for x in (2.0, 14.0)])
    tracks = [{"dets": list(range(0, 200, 2))}, {"dets": list(range(1, 200, 2))}, {"dets": list(range(150, 200, 2))}]
    assert OFF.homes(d, tracks, 100, 30.0, 8.27) == ["blue", "red", ""]


def test_side_view_boxes_follow_the_robot():
    o = pd.DataFrame([dict(frame=f, view="red", alliance=a, fx=x, fy=1.0) for f, a, x in
                      ((10, "red", 5.2), (10, "red", 9.0), (10, "blue", 5.2), (50, "red", 5.2), (50, "blue", 3.0))])
    log = {}
    out = OFF.turn_views(o, np.array([11]), np.array(["red"]), np.array([[5.0, 1.0]]), log)
    assert out.alliance.tolist() == ["blue", "red", "blue", "blue"] and out.frame.tolist() == [10, 10, 10, 50]
    assert log["offseason_colour"] == {"turned": 1, "left_out": 1}


# ---------------------------------------------------------------------------- names
def _named(monkeypatch, match, read, scores=None, doubt=None, hide=(), wrong=None, n_reads=6, view=(), by="auto", combined=False, at_most=None):
    """assign_identities for six robots; read: the slots with reads of their own team; hide: slots in sight in the first two frames only;
    wrong: {slot: (another team, first frame, last frame)} of reads that contradict the slot's name."""
    monkeypatch.setattr(TI, "load_summary", lambda m: {"teams": TEAMS})
    slots, at = dict(zip(TI.SLOTS, RED + BLUE)), range(0, 300, 15)
    tr = pd.DataFrame([dict(frame=f, t=f / 30, slot=s, team=t, alliance="red" if s[0] == "R" else "blue", status="coasted" if s in hide and f > 15 else "detected",
                            u_px=100.0 * k, v_px=50.0, x0=100.0 * k - 20, y0=30.0, x1=100.0 * k + 20, y1=60.0) for f in at for k, (s, t) in enumerate(slots.items())])
    tr["pos_state"] = ["d" if st == "detected" else "v" if s in view else "c" for st, s in zip(tr.status, tr.slot)]      # view: followed in a side view meanwhile
    tracks = [{"frames": list(at)[:at_most], "dets": [k]} for k in range(6)]
    reads = [dict(frame=15 * f, u=100.0 * k, v=50.0, team=t, margin=20.0) for f in range(n_reads) for k, (s, t) in enumerate(slots.items()) if s in read]
    for s, (t, a, b) in (wrong or {}).items():
        reads += [dict(frame=f, u=100.0 * TI.SLOTS.index(s), v=50.0, team=t, margin=20.0) for f in at if a <= f <= b]
    out = TI.assign_identities(match, tr, slots, {s: [k] for k, s in enumerate(TI.SLOTS)}, {k: slots[s] for k, s in enumerate(TI.SLOTS) if s in read}, [], tracks,
                               auto={"reads": reads, "scores": scores, "settings": {}, "read_source": {k: by for k in range(6)}, **({"source": "combined"} if combined else {})}, doubt=doubt)
    return {s: (out[s]["team"], out[s]["method"]) for s in TI.SLOTS}, out


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")


def test_the_last_name_is_given_only_beside_five_certain_ones(monkeypatch):
    five = [s for s in TI.SLOTS if s != "B3"]
    assert _named(monkeypatch, OFF_M, five)[0]["B3"] == (6002, "elimination")
    got, out = _named(monkeypatch, OFF_M, ["R1", "R2", "B1", "B2"])
    assert got["R3"] == got["B3"] == (None, "unassigned") and out["R3"]["why_unnamed"] == OFF.WHY["five"]
    assert out["_automatic"]["slots"]["B3"]["why_unnamed"] == OFF.WHY["five"]
    got, out = _named(monkeypatch, OFFICIAL, ["R1", "R2", "B1", "B2"])      # an official match: as ever
    assert got["R3"] == (3, "elimination") and got["B3"] == (6002, "elimination") and not any("why_unnamed" in out[s] for s in TI.SLOTS)


def test_the_last_name_comes_after_the_doubts_and_the_corrections(monkeypatch):
    """One of the five is in doubt, renamed, contradicted by other reads, read hardly at all or out of sight: then nothing is left over for certain."""
    five = [s for s in TI.SLOTS if s != "B3"]
    none = (None, "unassigned")
    red = {"red": {"teams": [1], "note": "n", "reason": "r"}}
    assert _named(monkeypatch, OFF_M, five, doubt=red)[0]["B3"] == none
    assert _named(monkeypatch, OFF_M, five, doubt={"blue": {"teams": [6002], "note": "n", "reason": "r"}})[0]["B3"] == none      # the robot itself is in doubt
    assert _named(monkeypatch, OFF_M, five, wrong={"R1": (2, 150, 285)})[0]["B3"] == none
    assert _named(monkeypatch, OFF_M, five, n_reads=2)[0]["B3"] == none
    assert _named(monkeypatch, OFF_M, five, hide=("R2",))[0]["B3"] == none
    p = cfg.out_dir(OFF_M) / "identities_override.json"
    p.write_text(json.dumps({"B2": None}))
    assert _named(monkeypatch, OFF_M, five)[0]["B3"] == none                                     # a name taken away
    p.write_text(json.dumps({"B2": 6002}))
    got, out = _named(monkeypatch, OFF_M, five)
    assert got["B2"] == (6002, "override") and got["B3"] == (51, "elimination") and out["_automatic"]["slots"]["B3"]["team"] == 51      # a name corrected
    p.unlink()
    assert _named(monkeypatch, OFFICIAL, five, doubt=red, hide=("R2",))[0]["B3"] == (6002, "elimination")      # an official match: as ever


def test_a_robot_that_says_another_number_does_not_get_the_listed_one(monkeypatch):
    """B1 is read as 67 six times, but most of its crops say 9967 by themselves."""
    def crops(*free):
        return pd.DataFrame([dict(frame=15 * i, alliance="blue", pred=67, margin=12.0, x0=280.0, y0=30.0, x1=320.0, y1=60.0, free=n, free_score=-0.5) for i, n in enumerate(free)])
    got, out = _named(monkeypatch, OFF_M, TI.SLOTS, crops(9967, 9967, 9967, 67))
    assert got["B1"] == (None, "unassigned") and out["B1"]["why_unnamed"] == OFF.WHY["number"]
    assert _named(monkeypatch, OFF_M, TI.SLOTS, crops(9967, 9967, 9967, 67, 67, 67))[0]["B1"] == (67, "auto_read")
    assert _named(monkeypatch, OFF_M, TI.SLOTS, crops(9967, 9968, 9969))[0]["B1"] == (67, "auto_read")      # misreads are many different numbers
    assert _named(monkeypatch, OFFICIAL, TI.SLOTS, crops(9967, 9967, 9967, 67))[0]["B1"] == (67, "auto_read")
    assert _named(monkeypatch, OFF_M, TI.SLOTS, crops(*[87] * 20))[0]["B1"] == (67, "auto_read")      # one digit away: the team's number misread
    assert _named(monkeypatch, OFF_M, TI.SLOTS, crops(*[51] * 4))[0]["B1"] == (67, "auto_read")      # another listed number: the reads' own conflict rules


def test_a_track_hardly_on_a_robot_gets_no_name_and_no_numbers(monkeypatch):
    """2026onham2_qm16: 5032 stood behind a hub all match; its track was a referee, guesses and a piece of another robot, named by three reads."""
    faint = dict(hide=("R2",), n_reads=4, at_most=1)      # its name on one short piece
    got, out = _named(monkeypatch, OFF_M, TI.SLOTS, **faint)
    assert got["R2"] == (None, "unassigned")
    assert out["R2"]["doubtful"] and out["R2"]["doubt_note"] and out["R2"]["why_unnamed"] == OFF.WHY["faint"] and out["_automatic"]["slots"]["R2"]["doubtful"]
    assert not out["R1"].get("doubtful") and got["R1"] == (1, "auto_read")                         # as few reads, but seen
    assert _named(monkeypatch, OFF_M, TI.SLOTS, hide=("R2",))[0]["R2"] == (2, "auto_read")          # hardly seen, but read often enough
    assert _named(monkeypatch, OFF_M, [s for s in TI.SLOTS if s != "R2"], hide=("R2",))[1]["R2"]["doubtful"]      # no name was left over for it either
    (cfg.out_dir(OFF_M) / "identities_override.json").write_text(json.dumps({"R2": 2}))
    got, out = _named(monkeypatch, OFF_M, TI.SLOTS, **faint)
    assert got["R2"] == (2, "override") and not out["R2"].get("doubtful")
    got, out = _named(monkeypatch, OFFICIAL, TI.SLOTS, **faint)
    assert got["R2"] == (2, "auto_read") and not out["R2"].get("doubtful")


def test_what_somebody_looked_up_stays_on_a_robot_hardly_seen(monkeypatch):
    """An entry in no_show_checks.json wins over hardly_seen: a robot listed as hidden that also drove keeps its team, and "played" keeps all three."""
    faint, p = dict(hide=("R2",), n_reads=4, at_most=1), cfg.out_dir(OFF_M) / "no_show_checks.json"
    assert _named(monkeypatch, OFF_M, TI.SLOTS, **faint)[0]["R2"] == (None, "unassigned")
    p.write_text(json.dumps({"doubtful": [{"team": 2, "alliance": "red", "hidden": True, "drove": True}]}))
    said = {"red": {"teams": [2], "note": "looked up", "reason": "checked_doubtful"}}
    got, out = _named(monkeypatch, OFF_M, TI.SLOTS, doubt=said, **faint)
    assert got["R2"] == (2, "auto_read") and out["R2"]["doubtful"] and out["R2"]["doubt_note"] == "looked up" and "why_unnamed" not in out["R2"]
    assert DE.hidden_slots(DE.doubt_slots(out, out["_automatic"]), {s: {"team": got[s][0]} for s in TI.SLOTS}, cfg.out_dir(OFF_M)) == ["R2"]
    p.write_text(json.dumps({"played": [{"alliance": "red"}]}))
    got, out = _named(monkeypatch, OFF_M, TI.SLOTS, **faint)
    assert got["R2"] == (2, "auto_read") and not out["R2"].get("doubtful")
    p.write_text(json.dumps({"played": [{"alliance": "blue"}]}))
    assert _named(monkeypatch, OFF_M, TI.SLOTS, **faint)[0]["R2"] == (None, "unassigned")


def test_photos_and_side_views_count_for_a_robot_hardly_seen(monkeypatch):
    photos = dict(hide=("R2",), n_reads=0, by="matcher", combined=True)
    assert _named(monkeypatch, OFF_M, TI.SLOTS, **photos)[0]["R2"] == (2, "matcher")
    assert _named(monkeypatch, OFF_M, TI.SLOTS, at_most=2, **photos)[0]["R2"] == (None, "unassigned")      # photos of a tenth of the match: the robots that were not there had as many
    faint = dict(hide=("R2",), n_reads=4, at_most=1)
    assert _named(monkeypatch, OFF_M, TI.SLOTS, view=("R2",), **faint)[0]["R2"] == (2, "auto_read")
    assert _named(monkeypatch, OFF_M, TI.SLOTS, **faint)[0]["R2"] == (None, "unassigned")


def test_a_number_one_digit_away_is_noted(monkeypatch):
    def crops(*free):
        return pd.DataFrame([dict(frame=15 * i, alliance="blue", pred=6002, margin=12.0, x0=480.0, y0=30.0, x1=520.0, y1=60.0, free=n, free_score=-0.5) for i, n in enumerate(free)])
    got, out = _named(monkeypatch, OFF_M, TI.SLOTS, crops(6003, 6003, 6003, 6002))
    assert got["B3"] == (6002, "auto_read") and out["B3"]["also_read"] == {"number": 6003, "crops": 3}
    for free in ((6003, 6003, 6002), (6003, 6003, 6003, 6002, 6002, 6002), (51, 51, 51)):
        assert "also_read" not in _named(monkeypatch, OFF_M, TI.SLOTS, crops(*free))[1]["B3"]
    assert "also_read" not in _named(monkeypatch, OFFICIAL, TI.SLOTS, crops(6003, 6003, 6003))[1]["B3"]


def test_the_grade_asks_for_five_confirmed_ones_in_sight():
    from frc_vision_scout import identity_certainty as IC

    T = pd.DataFrame([dict(frame=f, slot=s, team=t, alliance="red" if s[0] == "R" else "blue", x_m=2.5 * k, y_m=4.0, u_px=250.0 * k, v_px=400.0,
                           status="coasted" if s == "R1" and 100 <= f < 300 else "detected") for f in range(400) for k, (s, t) in enumerate(zip(TI.SLOTS, RED + BLUE))])
    votes = pd.DataFrame(dict(slot=pd.Series(dtype=object), frame=pd.Series(dtype=int), ev_team=pd.Series(dtype=int), weight=pd.Series(dtype=float)))
    reads = [dict(frame=f, u=250.0 * k, v=400.0, team=t, margin=20.0) for f in (50, 60, 70, 350, 360, 370) for k, t in enumerate((RED + BLUE)[:5])]
    c = lambda five: IC.grade(T, reads, None, joins={}, votes=votes, five=five).query("slot == 'B3'").set_index("frame").cls      # noqa: E731
    assert set(c(False)) == {"d"} and c(True).loc[50] == "d" and c(True).loc[200] != "d" and c(True).loc[380] == "d"


def _votes(team, n, k=5):
    return pd.DataFrame([dict(frame=f % 10 * 15, alliance="blue", pred=team, margin=6.0, x0=100.0 * k - 20, y0=30.0, x1=100.0 * k + 20, y1=60.0) for f in range(n)])


def test_a_vote_counts_only_when_it_is_clear(monkeypatch):
    read = ["R1", "R2", "B1"]
    assert _named(monkeypatch, OFF_M, read, _votes(6002, 6))[0]["B3"] == (6002, "fill")
    got, out = _named(monkeypatch, OFF_M, read, pd.concat([_votes(6002, 6), _votes(51, 4)]))
    assert got["B3"] == (None, "unassigned") and out["B3"]["why_unnamed"] == OFF.WHY["vote"]
    got, out = _named(monkeypatch, OFFICIAL, read)
    assert got["B2"][1] == got["B3"][1] == "fill" and {got["B2"][0], got["B3"][0]} == {51, 6002}      # an official match: the fill gives the names that are left


def test_no_photo_of_another_event_for_a_demo_number():
    from frc_vision_scout.identity_library import Library

    def lib(ev):
        L = Library.__new__(Library)
        L.ev, L.season, L.sources, L.allowed, L.e = ev, False, {}, {"2026txmca"}, np.ones((2, 4), np.float32)
        L.G = pd.DataFrame(dict(team=[9996, 610], event="2026txmca", alliance="red"))
        return L
    assert lib("2026onham1").base(9996, "red") == (None, 0) and lib("2026onham1").base(610, "red")[1] == 1
    assert lib("2026txfor").base(9996, "red")[1] == 1


@pytest.mark.parametrize("mode", ["season", "earlier", "2026iri,2026txmca"])
def test_an_official_match_never_sees_a_photo_of_an_off_season_event(tmp_path, monkeypatch, mode):
    from frc_vision_scout import identity_library as IL

    monkeypatch.setenv("FRC_MATCHER_EARLIER_EVENTS", mode)
    monkeypatch.setattr(IL, "_event_dates", lambda e: {"2026txmca": ("2026-03-01", "2026-03-03"), "2026iri": ("2026-03-05", "2026-03-06")}.get(e, ("2026-04-01", "2026-04-03")))
    (tmp_path / "base").mkdir()
    pd.DataFrame([("2026txmca", 610), ("2026iri", 610)], columns=["event", "team"]).assign(alliance="red", match="").to_csv(tmp_path / "base" / "library.csv", index=False)
    np.savez(tmp_path / "base" / "library.npz", e=np.eye(2, dtype=np.float32))
    lib = lambda ev: IL.Library(ev, {"model_id": "m", "base_library": str(tmp_path / "base")}, store=IL.Store(ev, "m", tmp_path))      # noqa: E731
    assert lib("2026onwel").allowed == {"2026txmca"} and lib("2026onwel").base(610, "red")[1] == 1
    assert lib("2026cc").allowed == {"2026txmca", "2026iri"}                                    # an off-season match may look at both


def test_robot_sizes_leave_the_event_out_without_the_flag_too(tmp_path):
    import test_robot_sizes as TS

    for name, ek in (("2026test", "2026test"), ("2026iri", "2026iri"), ("2026cc", None)):
        d = tmp_path / name
        d.mkdir()
        TS.export(d, "10", 2, 3)
        for p in d.glob("2026test_*"):
            m = json.loads((p / "meta.json").read_text())
            (p / "meta.json").write_text(json.dumps({**m, **({"event_key": ek} if ek else {})}))
            if ek is None:
                p.rename(d / p.name.replace("2026test", name))
    assert [TS.S.team_types(tmp_path / n)["teams"].keys() for n in ("2026test", "2026iri", "2026cc")] == [{"10"}, set(), set()]


# ---------------------------------------------------------------------------- the batch: colours found after the matcher had looked
def _runner(now, went_by, off=True):
    """A match whose reading ended with the colours `now` (None: no box turned; off False: an official match) and whose matcher pass had gone by `went_by`."""
    result = {} if not off else {"colours": {"boxes": 9, "changed": False, "now": now}}

    class R(BM.MatcherFirstMixin):
        def __init__(self):
            self.st = {"m": {"stages": {"identify": {"status": "ok", "result": result}, "track_noreads": {"status": "ok", "result": went_by},
                                        "match": {"status": "ok"}, "match_decide": {"status": "ok"}}}}
            self.ran, self.mf_settled_reading = {"m": {"track_noreads", "match", "match_decide", "identify"}}, set()
            self.mf_failed_now = {}

        def log(self, x):
            pass
    return R()


def test_the_matcher_looks_again_when_colours_changed_after_it():
    """`changed` is False everywhere here: the second of the reading's two passes finds the file the first one wrote, and says that nothing changed."""
    r = _runner("abc", {"colours": None})
    assert r.mf_recoloured("m") and r.ran["m"] == {"identify"} and r.st["m"]["stages"]["match"]["status"] == "outdated"
    assert not r.mf_recoloured("m")                                                              # once: nothing is ok before it has run again
    assert _runner("abc", {}).mf_recoloured("m") and _runner("abc", {"colours": "old"}).mf_recoloured("m")
    assert _runner(None, {"colours": "old"}).mf_recoloured("m")                                    # turned back
    assert not _runner("abc", {"colours": "abc"}).mf_recoloured("m")                             # the matcher came after the reading (season queue)
    assert not _runner(None, {"colours": None}).mf_recoloured("m") and not _runner(None, {"colours": "x"}, off=False).mf_recoloured("m")


def test_both_passes_of_the_reading_tell_the_same_colours(monkeypatch):
    """colours() twice, as the split reading does: the first call turns boxes, the second finds them turned. Both name the state that counts now."""
    calls = iter([True, False])

    def apply(m):
        (cfg.out_dir(m) / BC.FILE).write_text(json.dumps({"rows": {"blue": [3, 4]}}))
        return {"pieces": [{}], "boxes": 2, "changed": next(calls)}
    monkeypatch.setattr(BC, "apply", apply)
    assert OFF.colours_now(OFF_M) is None
    a, b = OFF.colours(OFF_M), OFF.colours(OFF_M)
    assert (a["changed"], b["changed"]) == (True, False) and a["now"] == b["now"] == OFF.colours_now(OFF_M) is not None
    assert _runner(b["now"], {"colours": None}).mf_recoloured("m")


def test_the_whole_chain_once_more_and_then_on(tmp_path, monkeypatch):
    """The batch's real scheduler (tests/test_read_ahead.py): at two matches the reading finds turned robots. Each gets its matcher's steps twice, its reading
    once, one final track, and the decisions keep their order."""
    import test_read_ahead as RA
    from frc_vision_scout import batch

    real, now, odd = batch.Runner.finish, {}, ("2099tst_qm2", "2099tst_qm3")

    def finish(self, kind, m, result):
        for s, rec in (result.get("stages") or {}).items():
            if s == "track_noreads":
                rec["result"] = {**(rec.get("result") or {}), "colours": now.get(m)}
            if s == "identify" and m in odd:
                now[m] = "abc"
                if not rec["result"].get("pending_end_view"):
                    rec["result"] = {**rec["result"], "colours": {"boxes": 9, "changed": False, "now": "abc"}}
        return real(self, kind, m, result)
    monkeypatch.setattr(batch.Runner, "finish", finish)
    x = RA._run(tmp_path, monkeypatch, 0)
    n = lambda kind, m: sum((w, k, y) == ("end", kind, m) for _, w, k, y in x.log)      # noqa: E731
    for m in RA.MS:
        k = 2 if m in odd else 1
        assert (n("trk", m), n("match", m), n("decide", m), n("identify", m), n("identify_end", m), n("track", m), n("library", m)) == (k, k, k, 1, 1, 1, 1), m
    assert x.store == RA.MS and all(x.seen[m] == RA.MS[:i] for i, m in enumerate(RA.MS))


# ---------------------------------------------------------------------------- a recording that goes on
def _bar(teams, fuel, clock):
    return {"bar": clock is not None, "timer_s": np.nan if clock is None else clock, **{f"{a}_{k}": fuel for a in ("red", "blue") for k in ("fuel", "score")}, "teams": teams}


def _long_video(f):
    """A match (buzzer at 180 s) whose bar leaves at 0:03 and comes back with its final counts at 185 s; from 300 s on the next match, with more fuel."""
    for t0, teams, base in ((20.0, TEAMS, 0), (300.0, {"red": [7, 8, 9], "blue": [4, 5, 6]}, 400)):
        t = f / 30 - t0
        if -5 <= t < 0:
            return _bar(teams, base, 20)
        if 0 <= t < 20:
            return _bar(teams, base + int(t), 20 - int(t) - 1 if t > 0 else 20)
        if 20 <= t < 23:
            return _bar(teams, base + 20, 140)
        if 23 <= t < (163 if base else 160):
            return _bar(teams, base + 20 + int(t - 20), 140 - int(t - 23) - 1)
        if 165 <= t < 169:
            return _bar(teams, base + 200, 0)
    return _bar(None, np.nan, None)


@pytest.mark.parametrize("match, final, team", [(OFF_M, 200, 67), (OFFICIAL, None, None)])
def test_a_recording_that_goes_on_says_nothing_about_the_first_match(monkeypatch, match, final, team):
    from frc_vision_scout import overlay as O

    monkeypatch.setattr(cfg, "use_match", lambda m: None)
    monkeypatch.setattr(cfg, "FPS", 30.0)
    monkeypatch.setattr(O, "reader", lambda m: None)
    monkeypatch.setattr(O, "iter_frames", lambda m, step, as_broadcast: ((f, f) for f in range(0, 480 * 30, step)))
    row = {**{k: np.nan for k in O.VALUE_COLS}, "red_arrow": False, "blue_arrow": False, "red_arrow_score": 0.0, "blue_arrow_score": 0.0}
    monkeypatch.setattr(O, "read_frame_values", lambda f, c: {**row, **{k: v for k, v in _long_video(f).items() if k != "teams"}})
    monkeypatch.setattr(O, "read_teams", lambda f, c: _long_video(f)["teams"])
    monkeypatch.setattr(O, "apply_match_teams", lambda *a: None)
    seen = []
    real = O.build_summary
    monkeypatch.setattr(O, "build_summary", lambda df, ev, reads, *a: seen.append(reads) or real(df, ev, [], *a))
    df = O.run(match, step=5, verbose=False)
    ev = json.loads((cfg.out_dir(match) / "overlay_summary_step5.json").read_text())["events"]
    late = df[df.frame > 195 * 30]
    if final is None:      # an official match: as ever
        assert late.timer_s.notna().any() and len(seen[0]) > 50
        return
    assert abs(ev["match_start"] - 20 * 30) <= 30 and 183 * 30 <= ev["match_end"] <= 185 * 30
    assert late.red_fuel.isna().all() and late.timer_s.isna().all() and not late.bar.any()
    assert df.red_fuel.max() == final
    assert seen[0] and all(r["blue"][0] == team for r in seen[0])


# ---------------------------------------------------------------------------- what the site gets
def test_notes_about_the_robots(tmp_path, monkeypatch):
    od = cfg.out_dir(OFF_M)
    raw = pd.DataFrame([dict(frame=f, x0=x, y0=30.0, x1=x + 40, y1=60.0, alliance="red", conf=.9, bx=x + 20, by=60.0) for f in range(400) for x in (100.0, 500.0)])
    raw.to_csv(od / "detections.csv", index=False)
    (od / "match.json").write_text(json.dumps({"teams": {"red": [1, 2, 9980], "blue": BLUE}}))
    T = pd.DataFrame([dict(frame=f, slot=s, alliance=a, status="detected", x0=x, y0=30.0, x1=x + 40, y1=60.0) for f in range(400) for s, a, x in (("R1", "red", 100.0), ("B1", "blue", 500.0))])
    T.to_csv(od / "tracks.csv", index=False)
    (od / "identities.json").write_text(json.dumps({"R2": {"why_unnamed": "why"}}))
    pd.DataFrame([dict(frame=f, x0=500.0, y0=30.0, margin=0.0, unlisted=9999, free_score=-0.5) for f in range(0, 400, 20)]).to_csv(od / "auto_read_scores.csv", index=False)
    slots = {"R1": {"team": "1", "alliance": "red"}, "R2": {"team": None, "alliance": "red"}, "R3": {"team": "9980", "alliance": "red"}, "B1": {"team": "67", "alliance": "blue"}}
    say = {"R2": {"unnamed": "why"}, "R3": {"not_official": True}, "B1": {"bumper_number": 9999}}
    assert OFF.robot_notes(OFF_M, slots, od, 30.0) == say                                        # nobody turned the boxes: the detector's word alone is not enough
    (od / BC.FILE).write_text(json.dumps({"detections_bytes": (od / "detections.csv").stat().st_size, "pieces": [],
                                          "rows": {"blue": [int(i) for i in raw.index[raw.x0 == 500.0]]}}))
    sc = pd.read_csv(od / "auto_read_scores.csv")
    for strip, note in ((0.41, True), (0.0, False), (0.23, False)):                                  # red, black (67 in 2026iri_qm60), half red half blue (9785)
        sc.assign(strip=strip).to_csv(od / "auto_read_scores.csv", index=False)
        assert OFF.robot_notes(OFF_M, slots, od, 30.0) == {**say, "B1": {**({"bumper_colour": "red"} if note else {}), "bumper_number": 9999}}
    sc.assign(strip=[0.41, 0.41] + [np.nan] * (len(sc) - 2)).to_csv(od / "auto_read_scores.csv", index=False)
    assert OFF.robot_notes(OFF_M, slots, od, 30.0) == say                                            # measured twice only


def test_the_index_marks_the_event():
    ms = [{"event_key": "2026onsca1", "teams": {"R1": "9980", "R2": "610", "R3": None}}, {"event_key": "2026onwel", "teams": {"R1": "9999"}}]
    assert DE.offseason_keys("2026onsca1", ms) == {"offseason": True, "unofficial_teams": [9980]} and DE.offseason_keys("2026onwel", ms) == {}


def _meta(mid, teams, fuel, **robot):
    return {"id": mid, "event_key": mid.split("_")[0], "fps": 30, "exported_at": mid, "events": {"match_start": 0, "auto_end": 9, "teleop_start": 9, "match_end": 90},
            "robots": {s: {"team": t, "alliance": "red" if s[0] == "R" else "blue", **(robot if s == "R1" else {})} for s, t in zip(DS.SLOTS, teams)},
            "tables": {"scouting_summary": [{"slot": s, "total_fuel_est": fuel} for s in DS.SLOTS]}}


def _season(tmp_path, monkeypatch, name, metas):
    for k in ("DEFENCE", "DEAD_TIME"):
        monkeypatch.setenv(f"FRC_{k}_CACHE", str(tmp_path / f"{name}{k}.json"))
    monkeypatch.setenv("FRC_DASH_EXTRAS", str(tmp_path / "none.csv"))
    for m in metas:
        d = tmp_path / name / m["id"]
        d.mkdir(parents=True)
        (d / "meta.json").write_text(json.dumps(m))
        (d / "frames.json").write_text(json.dumps({"tracks_f0": 0, "tracks": {}, "overlay": {"timer_s": []}, "launches": {"fields": [], "rows": []}}))
    return DS.build_season(tmp_path / name)


def test_off_season_matches_are_in_no_number_of_the_season(tmp_path, monkeypatch):
    six = ["1", "2", "3", "67", "51", "6002"]
    official = [_meta(f"2026onwel_qm{k}", six, 50) for k in (1, 2, 3)] + [_meta("2026onwel_qm4", six, 50, doubtful=True)]
    after = [_meta(f"2026iri_qm{k}", ["1", "2", "3", "67", "51", "9980"], 500) for k in (1, 2, 3)]
    after += [_meta("2026iri_qm4", six, 500, doubtful=True), _meta("2026iri_qm5", six, 500, absent=True)]
    a, b = _season(tmp_path, monkeypatch, "a", official), _season(tmp_path, monkeypatch, "b", official + after)
    assert b["season"] == a["season"] and b["events"]["2026onwel"] == a["events"]["2026onwel"]
    for t in six:
        assert b["teams"][t]["season"] == a["teams"][t]["season"] and b["teams"][t]["events"]["2026onwel"] == a["teams"][t]["events"]["2026onwel"]
    assert b["events"]["2026iri"]["offseason"] is True and b["events"]["2026iri"]["matches"] == 5 and "offseason" not in b["events"]["2026onwel"]
    assert b["teams"]["1"]["events"]["2026iri"]["fuel"] == 500 and b["teams"]["9980"]["season"] is None
    monkeypatch.setenv("FRC_INCLUDE_OFFSEASON", "1")
    assert _season(tmp_path, monkeypatch, "c", official + after)["season"] == a["season"]


def test_a_second_robot_of_a_team_stays_apart():
    assert tba.team_num("frc1114") == 1114 and tba.team_num("frc1114B") == "1114B" and tba.team_num("x") is None
    m = {"key": "2026iri_qm1", "alliances": {"red": {"team_keys": ["frc1114", "frc1114B", "frc2"]}, "blue": {"team_keys": ["frc3", "frc4", "frc5"]}}}
    with pytest.raises(ValueError, match="1114B"):
        tba.tba_match_input(m)
    assert tba.compact_match(m)["red"]["teams"] == [1114, "1114B", 2]
    assert set(tba.compact_teams([{"key": "frc1114", "team_number": 1114}, {"key": "frc1114B", "team_number": 1114}], 2026)) == {"1114", "1114B"}


# ---------------------------------------------------------------------------- an official match
def test_an_official_match_asks_for_nothing_of_this(tmp_path, monkeypatch):
    """Every rule of offseason.py fails here, and the files of an official match come out as before."""
    for name in ("mark_unlisted", "also_worn", "count_worn", "add_free", "colours", "worn", "at_start", "homes", "evidence", "settle", "elsewhere_too", "settle_views", "another_number", "not_this_team", "hardly_seen", "shows", "last_names", "colours_now", "clear_vote", "robot_notes", "free_numbers"):
        monkeypatch.setattr(OFF, name, lambda *a, _n=name, **k: pytest.fail(f"offseason.{_n} at an official match"))
    _named(monkeypatch, OFFICIAL, ["R1", "R2", "B1"])
    BC.decide(pd.DataFrame([dict(piece("red", F, other=67, read_other=2), piece=0)]))
    sc = pd.DataFrame([dict(frame=1, alliance="red", conf=.9, x0=1.0, y0=1.0, x1=2.0, y1=2.0, bx=1.5, by=2.0, overlap=0.0, n_windows=1, pred=1, second=2, margin=20.0,
                            cand1_score=-1.0, cand2_score=-21.0, cand3_score=-30.0, s1=-1.0, s2=-21.0, s3=-30.0, s67=-60.0, s51=-60.0, s6002=-60.0)])
    doc = I.write_outputs(OFFICIAL, sc, TEAMS, {**I.DEFAULTS, "model": "x"}, {})
    assert list(pd.read_csv(cfg.out_dir(OFFICIAL) / I.SCORES_FILE).columns) == I.SCORE_COLS + [f"s{t}" for t in RED + BLUE] and "colours" not in doc



class _Flat:
    """A camera that puts the tags on a grid over the whole picture."""

    def project(self, p):
        n = {tuple(np.round(FD.G.tag_corners(t)["c"], 6)): i for i, t in enumerate(sorted(FD.G.TAGS))}[tuple(np.round(np.asarray(p)[0], 6))]
        return np.array([[100.0 + 210 * (n % 9), 80.0 + 110 * (n // 9)]])


def _moved(a, dx, dy):
    return cv2.warpAffine(a, np.array([[1.0, 0, dx], [0, 1.0, dy]]), (1920, 540), borderMode=cv2.BORDER_REPLICATE)


def test_a_camera_that_stood_still_is_known_without_reading_a_tag(tmp_path, monkeypatch):
    rng = np.random.default_rng(4)
    a = cv2.GaussianBlur(cv2.resize(rng.integers(0, 256, (135, 480, 3), np.uint8), (1920, 540), interpolation=cv2.INTER_NEAREST), (0, 0), 1.5)
    monkeypatch.setattr(FD, "load_calibration", lambda m: type("C", (), {"camera": _Flat()}))
    monkeypatch.setattr(FD, "check_camera", lambda *a, **k: ([], {}))
    monkeypatch.setattr(FD, "composite_camera_limits", lambda m: {})
    root = "2026iri_qm9"
    cv2.imwrite(str(cfg.out_dir(root) / "reference_field.png"), a)
    FD.calibration_path(root).write_text("{}")      # a fit by hand

    def check(med, match=OFF_M, tags=None):
        return FD.reuse_check(dict(match_id=match, step=30, frames_sampled=40, tag_centres=tags or {}, early_median=med), root)

    c = check(_moved(a, 0.6, -0.3))
    assert c["passed"] and c["worst_tag_error_px"] is None and c["without_tags"]["worst_moved_px"] == pytest.approx(0.67, abs=0.1)
    assert not check(_moved(a, 1.5, 0))["passed"]                                                      # the limit of the whole picture
    bent = a.copy()
    bent[:, 1500:] = _moved(a, 3.0, 0)[:, 1500:]
    assert check(bent)["without_tags"]["worst_moved_px"] > 2 and not check(bent)["passed"]            # one end of the field moved: zoomed or turned a little
    half = a.copy()
    half[:, 700:] = rng.integers(0, 256, half[:, 700:].shape, np.uint8)
    assert check(half)["without_tags"]["worst_moved_px"] is None and not check(half)["passed"]        # one half tells nothing about the other
    c = check(a, OFFICIAL)
    assert not c["passed"] and "without_tags" not in c                                                 # official matches: no tag, no reuse, as before
    t = {tid: np.array([_Flat().project(FD.G.tag_corners(tid)["c"][None])[0] + 9] * 5) for tid in sorted(FD.G.TAGS)[:3]}
    assert not check(a, tags=t)["passed"]                                                              # tags that were read have the last word


def test_without_tags_only_a_fit_somebody_looked_at_goes_to_other_matches(tmp_path, monkeypatch):
    """Two pictures alike say that the camera stood still, not that the fit is right: a 2026cc fit made 5 % too long was taken over all the same."""
    rng = np.random.default_rng(4)
    a = cv2.GaussianBlur(cv2.resize(rng.integers(0, 256, (135, 480, 3), np.uint8), (1920, 540), interpolation=cv2.INTER_NEAREST), (0, 0), 1.5)
    monkeypatch.setattr(FD, "load_calibration", lambda m: type("C", (), {"camera": _Flat()}))
    monkeypatch.setattr(FD, "check_camera", lambda *a, **k: ([], {}))
    monkeypatch.setattr(FD, "composite_camera_limits", lambda m: {})
    root, copy, second, live = "2026onham1_qm2", "2026onham1_qm3", "2026onham1_qm4", "2026onham1_qm9"      # the same for an event that is already on the site, when a match is calibrated again
    assert cfg.offseason_match(live)
    for m in (root, copy, second):
        cfg.out_dir(m).mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(cfg.out_dir(m) / "reference_field.png"), a)
    FD.calibration_path(root).write_text("{}")
    FD.calibration_path(copy).write_text(json.dumps({"reused_from": root}))
    FD.calibration_path(second).write_text(json.dumps({"reused_from": copy}))

    def passed(source, **rec):
        p = cfg.out_dir(root) / "calibration_batch.json"
        p.write_text(json.dumps(rec)) if rec else p.unlink(missing_ok=True)
        c = FD.reuse_check(dict(match_id=live, step=30, frames_sampled=40, tag_centres={}, early_median=a), source)
        assert c["without_tags"]["source_looked_at"] == c["passed"] and c["without_tags"]["worst_moved_px"] < 0.1
        return c["passed"]

    for source in (root, copy, second):                                                               # a copy, or a copy of a copy, is as good as the first fit
        assert passed(source)                                                                         # by hand
        assert passed(source, needs_review=False, approved=True, approved_by="a Claude agent")
        assert not passed(source, needs_review=True)                                                  # automatic, nobody has looked
        assert not passed(source, needs_review=False, approved=True, approved_by_rule=True)
    FD.calibration_path(copy).write_text(json.dumps({"reused_from": second}))                         # a ring has no first fit that anybody made
    (cfg.out_dir(copy) / "calibration_batch.json").write_text(json.dumps({"needs_review": True}))
    (cfg.out_dir(second) / "calibration_batch.json").write_text(json.dumps({"needs_review": True}))
    assert not FD.looked_at(copy) and not FD.looked_at(second)
    FD.calibration_path(copy).unlink()
    assert not FD.looked_at(second)                                                                   # the fit it came from is gone


def test_a_side_view_whose_camera_was_knocked_round_is_left_out():
    ag = {"red": {"n": 186, "paired": 0.581}, "blue": {"n": 784, "paired": 0.925}, "few": {"n": 40, "paired": 0.2}}
    assert OFF.turned_away(ag) == ["red"] and OFF.turned_away({}) == []


def test_the_scoring_counter_goes_by_the_trackers_answer_about_the_side_views(monkeypatch):
    from frc_vision_scout import views
    from frc_vision_scout.seasons.y2026 import view_launches as VL

    fit = {"ok": True, "K": [[670, 0, 478], [0, 670, 270], [0, 0, 1]], "dist": [-.37, .1, 0, 0, 0], "rvec": [.42, 1.96, -2.04], "tvec": [11.4, 1.1, 14.1], "camera_xyz_m": [16.1, 8.4, .7]}
    monkeypatch.setattr(views, "load_cameras", lambda m: {"layout": "split", "cameras": {"red": fit, "blue": fit}})
    monkeypatch.setattr(VL.VB, "search", lambda *a, **k: (np.zeros((0, 6)), None))
    monkeypatch.setattr(VL, "Picture", lambda v, *a: v)
    for m, refused, want in ((OFF_M, ["red"], [1]), (OFF_M, [], [0, 1]), (OFFICIAL, ["red"], [0, 1])):
        (cfg.out_dir(m) / "track_report.json").write_text(json.dumps({"pipeline_log": {"views_tracker": {"offseason_fit_refused": refused}}}))
        assert VL._end_views(m, 0, 10, 1)[0] == want, (m, refused)
