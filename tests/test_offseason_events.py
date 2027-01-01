"""Off-season events (config.OFFSEASON_EVENTS, offseason.py): the looser rules, and that no official match takes another step because of them."""
import json

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import batch_matcher as BM, box_colours as BC, config as cfg, dashboard_export as DE, dashboard_season as DS
from frc_vision_scout import identity as I, identity_small as SM, offseason as OFF, tba, track_identity as TI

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
    assert sc.margin.tolist() == [0.0, 20.0, 20.0, 20.0, 20.0] and sc.unlisted.tolist() == [9999, 0, 0, 0, 0]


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


def piece(al, frames, own=0, read_own=0, other=0, read_other=0, total=None, top=0.0, agree=1.0, away=0.0, sure_of_it=0.7, home=""):
    total = 15.0 * read_own - 15.0 * read_other if total is None else total
    return dict(alliance=al, frames=np.asarray(frames), sure=len(frames), f0=int(frames[0]), f1=int(frames[-1]), crops=5, own=own, read_own=read_own,
                read_other=read_other, sum=total, top=top, number=other, agree=agree, away=away, sure_of_it=sure_of_it, home=home)


def turned(*rows, loose=TEAMS):
    G = BC.decide(pd.DataFrame([dict(r, piece=i) for i, r in enumerate(rows)]), loose)
    return {int(r.piece): r.why for r in G.itertuples()}


def test_a_team_that_wears_the_other_colour_all_match():
    """The detector is right about the colour (certain), which the usual rule takes as a reason to keep it."""
    a = piece("red", F, other=67, read_other=2, sure_of_it=1.0)
    b = piece("red", F + 200, other=67, read_other=1, total=-12.0, top=6.0, sure_of_it=1.0)
    assert turned(a, b) == {0: "worn", 1: "worn"} and turned(a, b, loose=None) == {}
    assert turned(a) == {}                                                                       # two reads in a match can be misread ones
    assert turned(a, b, piece("blue", F + 400, own=67, read_own=3)) == {}                        # seen in its own colour as well
    assert turned(a, b, *[piece("blue", np.arange(400), own=t, read_own=1) for t in BLUE]) == {}      # its alliance has its three


def test_the_robot_in_the_line_up_of_the_other_colour():
    reds, blues = [piece("red", F, home="red") for _ in RED], [piece("blue", F, home="blue") for _ in range(2)]
    odd = piece("red", F, home="blue")
    assert turned(*reds, *blues, odd) == {5: "start"} and turned(*reds, *blues, odd, loose=None) == {}
    assert turned(*reds, *blues, {**odd, "read_own": 1, "own": 2}) == {}                          # its number is a red one
    assert turned(*reds, *blues) == {} and turned(*reds, *blues, piece("blue", F, home="red")) == {}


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
    blues = [("blue", 110, 200, (9, y), (9, y), {}) for y in (1, 3, 5)]
    assert _same(_way(*[tuple(r) for r in (("red", 0, 100, (3, 3), (4, 3), read), ("red", 110, 200, (4, 4), (8, 4), {}))], *blues), [0]) == []      # nobody is missing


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
def _named(monkeypatch, match, read, scores=None):
    """assign_identities for six robots; read: the slots with a read of their own team."""
    monkeypatch.setattr(TI, "load_summary", lambda m: {"teams": TEAMS})
    slots = dict(zip(TI.SLOTS, RED + BLUE))
    tr = pd.DataFrame([dict(frame=f, t=f / 30, slot=s, team=t, alliance="red" if s[0] == "R" else "blue", status="detected", u_px=100.0 * k, v_px=50.0,
                            x0=100.0 * k - 20, y0=30.0, x1=100.0 * k + 20, y1=60.0) for f in range(10) for k, (s, t) in enumerate(slots.items())])
    tracks = [{"frames": list(range(10)), "dets": [k]} for k in range(6)]
    reads = [dict(frame=f, u=100.0 * k, v=50.0, team=t, margin=20.0) for f in range(6) for k, (s, t) in enumerate(slots.items()) if s in read]
    out = TI.assign_identities(match, tr, slots, {s: [k] for k, s in enumerate(TI.SLOTS)}, {k: slots[s] for k, s in enumerate(TI.SLOTS) if s in read}, [], tracks,
                               auto={"reads": reads, "scores": scores, "settings": {}, "read_source": {k: "auto" for k in range(6)}})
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


def _votes(team, n, k=5):
    return pd.DataFrame([dict(frame=f % 10, alliance="blue", pred=team, margin=6.0, x0=100.0 * k - 20, y0=30.0, x1=100.0 * k + 20, y1=60.0) for f in range(n)])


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


# ---------------------------------------------------------------------------- the batch: colours found after the matcher had looked
def _runner(result, noreads_at, at="2027-01-01T10:05:00"):
    class R(BM.MatcherFirstMixin):
        def __init__(self):
            self.st = {"m": {"stages": {"identify": {"status": "ok", "at": at, "result": result}, "track_noreads": {"status": "ok", "at": noreads_at},
                                        "match": {"status": "ok"}, "match_decide": {"status": "ok"}}}}
            self.ran, self.mf_settled_reading = {"m": {"track_noreads", "match", "match_decide", "identify"}}, set()
            self.mf_failed_now = {}

        def log(self, x):
            pass
    return R()


def test_the_matcher_looks_again_when_colours_changed_after_it():
    r = _runner({"colours": {"changed": True}}, "2027-01-01T10:00:00")
    assert r.mf_recoloured("m") and r.ran["m"] == {"identify"} and r.st["m"]["stages"]["match"]["status"] == "outdated"
    assert not r.mf_recoloured("m")                                                              # once: nothing is ok before it has run again
    assert not _runner({"colours": {"changed": True}}, "2027-01-01T10:09:00").mf_recoloured("m")      # the matcher came after the reading (season queue)
    assert not _runner({"colours": {"changed": False}}, "2027-01-01T10:00:00").mf_recoloured("m")
    assert not _runner({}, "2027-01-01T10:00:00").mf_recoloured("m")                             # an official match has no such entry


def test_the_whole_chain_once_more_and_then_on(tmp_path, monkeypatch):
    """The batch's real scheduler (tests/test_read_ahead.py): at two matches the reading finds turned robots. Each gets its matcher's steps twice, its reading
    once, one final track, and the decisions keep their order."""
    import test_read_ahead as RA
    from frc_vision_scout import batch

    real, tick, odd = batch.Runner.finish, [0], ("2099tst_qm2", "2099tst_qm3")

    def finish(self, kind, m, result):
        for s, rec in (result.get("stages") or {}).items():
            tick[0] += 1
            rec["at"] = f"{tick[0]:05d}"
            if s == "identify" and m in odd and not rec["result"].get("pending_end_view"):
                rec["result"] = {**rec["result"], "colours": {"boxes": 9, "changed": True}}
        return real(self, kind, m, result)
    monkeypatch.setattr(batch.Runner, "finish", finish)
    x = RA._run(tmp_path, monkeypatch, 0)
    n = lambda kind, m: sum((w, k, y) == ("end", kind, m) for _, w, k, y in x.log)      # noqa: E731
    for m in RA.MS:
        k = 2 if m in odd else 1
        assert (n("trk", m), n("match", m), n("decide", m), n("identify", m), n("identify_end", m), n("track", m), n("library", m)) == (k, k, k, 1, 1, 1, 1), m
    assert x.store == RA.MS and all(x.seen[m] == RA.MS[:i] for i, m in enumerate(RA.MS))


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
    assert OFF.robot_notes(OFF_M, slots, od, 30.0) == {**say, "B1": {"bumper_colour": "red", "bumper_number": 9999}}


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
    for name in ("mark_unlisted", "add_free", "colours", "worn", "at_start", "homes", "evidence", "settle_views", "five_certain", "clear_vote", "robot_notes", "free_numbers"):
        monkeypatch.setattr(OFF, name, lambda *a, _n=name, **k: pytest.fail(f"offseason.{_n} at an official match"))
    _named(monkeypatch, OFFICIAL, ["R1", "R2", "B1"])
    BC.decide(pd.DataFrame([dict(piece("red", F, other=67, read_other=2), piece=0)]))
    sc = pd.DataFrame([dict(frame=1, alliance="red", conf=.9, x0=1.0, y0=1.0, x1=2.0, y1=2.0, bx=1.5, by=2.0, overlap=0.0, n_windows=1, pred=1, second=2, margin=20.0,
                            cand1_score=-1.0, cand2_score=-21.0, cand3_score=-30.0, s1=-1.0, s2=-21.0, s3=-30.0, s67=-60.0, s51=-60.0, s6002=-60.0)])
    doc = I.write_outputs(OFFICIAL, sc, TEAMS, {**I.DEFAULTS, "model": "x"}, {})
    assert list(pd.read_csv(cfg.out_dir(OFFICIAL) / I.SCORES_FILE).columns) == I.SCORE_COLS + [f"s{t}" for t in RED + BLUE] and "colours" not in doc
