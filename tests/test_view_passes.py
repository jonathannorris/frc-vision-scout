"""Passes from the field camera and both alliance views (view_passes.py, experiment 94 part 4). Drawn data, no video."""
import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import view_balls as VB
from frc_vision_scout import view_launches as VL
from frc_vision_scout import view_passes as PS


def _flights(*rows):
    """rows: launch frame, robot (0-5), evidence, view, position (x, y), velocity"""
    return pd.DataFrame([(f, i, i // 3, p, 20, v, x, y, 0.6, *V) for f, i, p, v, (x, y), V in rows], columns=PS.COLUMNS)


HOME = (5.5, 0.0, 5.5)               # a red robot's pass from the middle: about 6.5 m toward x = 16.5


def test_only_flights_that_go_where_a_pass_goes():
    d = _flights((10, 0, 0.9, 0, (8.0, 4.0), HOME),                    # red, homeward
                 (20, 3, 0.9, 0, (8.0, 4.0), HOME),                    # blue: the same flight goes the wrong way
                 (30, 3, 0.9, 0, (8.0, 4.0), (-5.5, 0.0, 5.5)),        # blue, homeward
                 (40, 0, 0.9, 0, (8.0, 4.0), (1.5, 0.0, 5.5)),         # under 10 ft of gain
                 (50, 0, 0.9, 0, (8.0, 4.0), (5.5, 9.0, 5.5)),         # comes down beside the field
                 (60, 3, 0.9, 0, (14.5, 4.0), (-2.9, 0.0, 6.0)),       # down at the red hub: the red robot's shot
                 (70, 0, 0.3, 0, (8.0, 4.0), HOME))                    # hardly seen
    assert PS.can_be(d).tolist() == [True, False, True, False, False, False, False]
    short = _flights(*[(10, 0, p, 0, (10.5, 4.0), (2.0, 0.0, 5.5)) for p in (0.99, 0.9)])         # about 2.4 m of gain
    assert PS.can_be(short, field=True).tolist() == [True, False] and not PS.can_be(short).any()


def test_every_ball_counts_once_whoever_saw_it():
    field = _flights((100, 0, 0.9, 0, (8, 4), HOME), (107, 0, 0.9, 0, (8, 4), HOME))
    views = _flights((101, 0, 0.99, 0, (8, 4), HOME), (99, 0, 0.99, 1, (8, 4), HOME),       # the field camera's first ball twice
                     (150, 1, 0.8, 0, (8, 4), HOME), (152, 2, 0.7, 1, (8, 4), HOME),         # both views, not the field camera
                     (200, 0, 0.95, 1, (8, 4), HOME), (220, 0, 0.6, 1, (8, 4), HOME))        # one view alone, sure and unsure
    out = PS.join(field, views)
    assert out.f.tolist() == [100, 107, 150, 200]
    assert out.seen_by.tolist() == ["field camera"] * 2 + ["both alliance views", "one alliance view"]
    assert out.i.tolist() == [0, 0, 1, 0]                                                    # the surer view names the robot


def test_nothing_seen_gives_no_passes():
    none = _flights()
    assert len(PS.join(none, none)) == 0 and PS.can_be(none).tolist() == []


def test_alliances_never_share_a_ball():
    a, b = _flights((100, 0, 0.9, 0, (8, 4), HOME)), _flights((100, 3, 0.9, 0, (8, 4), HOME))
    assert len(PS.match(a, b)[0]) == 0


LOW, HOP = (5.0, 0.0, 4.6), (2.0, 1.5, 4.5)      # both rise about 1.65 m; a pass (HOME) 2.1 m


def test_a_low_flight_counts_only_in_a_burst_of_its_robot():
    d = _flights((10, 0, 0.9, 0, (8, 4), LOW), (100, 0, 0.9, 0, (8, 4), HOME), (110, 0, 0.9, 0, (8, 4), LOW), (120, 0, 0.9, 0, (8, 4), HOME),   # alone; in a burst
                 (115, 0, 0.9, 0, (8, 4), HOP), (112, 1, 0.9, 0, (8, 4), LOW),                                  # unlike the burst; another robot's
                 (300, 2, 0.9, 0, (8, 4), HOP), (301, 2, 0.9, 0, (8, 4), HOP), (500, 2, 0.9, 0, (8, 4), HOME))  # two balls that bounce side by side; one high pass alone
    assert PS.burst(d).tolist() == [False, True, True, True, False, False, False, False, True]


def test_weaker_flights_count_when_the_robot_passes_like_that():
    field = _flights((100, 0, 0.9, 0, (8, 4), HOME), (107, 0, 0.9, 0, (8, 4), HOME), (400, 0, 0.9, 0, (8, 4), HOME))
    views = _flights(*[(f, i, p, 1, (8, 4), V) for f, i, p, V in (
        (120, 0, 0.6, HOME), (113, 1, 0.6, HOME), (126, 0, 0.6, (5.5, 0.0, 7.5)), (410, 0, 0.6, HOME), (131, 0, 0.95, HOME))])
    out = PS.join(field, views)                                                                # like two; a partner; another speed; one alone; sure by itself
    assert out.f.tolist() == [100, 107, 120, 131, 400]


def test_a_pass_of_one_view_starts_at_its_robot():
    xy = np.full((300, 6, 2), np.nan)
    xy[:, 0] = 8.0, 4.0
    src = VL.Sources(xy, 0)
    views = _flights((100, 0, 0.95, 1, (8, 5), HOME), (120, 0, 0.95, 1, (8, 6), HOME), (140, 1, 0.95, 1, (8, 6), HOME))      # 1 m off; 2 m off; no track
    assert PS.join(_flights(), views, src).f.tolist() == [100, 140]
    assert PS.join(_flights((121, 0, 0.9, 0, (8, 6), HOME)), views, src).f.tolist() == [100, 121, 140]                        # another camera saw it too


def test_the_own_wall_stops_a_long_pass():
    far = _flights((10, 0, 0.9, 0, (12.0, 4.0), HOME), (10, 0, 0.9, 0, (13.0, 4.0), HOME), (10, 3, 0.9, 0, (12.0, 4.0), HOME), (10, 3, 0.9, 0, (4.5, 4.0), (-5.5, 0.0, 5.5)))
    assert PS.can_be(far).tolist() == [True, False, False, True]                               # 2 m past it; 3 m; the wrong way; blue, 2 m past its own


def test_a_flight_with_a_hidden_stretch_needs_company_and_balls_of_its_own(monkeypatch):
    monkeypatch.setattr(VL, "rolls", lambda cam, d, rms: False)
    r = dict(k=0, f0=115.0, A=np.array([8.0, 4.0, 0.6]), V=np.array(HOME), n=12, expected=20, rms=1.0, cover=0.6, late=1, lead=30.0, r=5.0, missed=0, det=np.arange(12))
    pic = type("Pic", (), dict(view=0, cam=None, d=np.zeros((60, 5)), ends=(0, 1)))()
    c = PS.Weighed([pic], type("Src", (), dict(scoring=lambda self, k, f, A, V: False))())
    monkeypatch.setattr(VL.Counter, "take", lambda self, cand, how, *a, **k: None)
    c.take([(pic, r), (pic, r | {"cover": 0.4}), (pic, r | {"cover": 0.9}), (pic, r | {"k": 7})], "arc")
    assert len(c.unseen) == 1                                                                  # hardly seen; not refused for that; a person's
    mine = _flights((100, 0, 0.9, 0, (8, 4), HOME), (107, 0, 0.9, 0, (8, 4), HOME))
    assert PS.patchy(c, mine).f.tolist() == [115.0]
    assert not len(PS.patchy(c, mine.iloc[:1])) and not len(PS.patchy(c, mine.iloc[:0]))
    assert not len(PS.patchy(c, pd.concat([mine, _flights((116, 0, 0.9, 0, (8, 4), HOME))])))  # the same launch is counted already
    c.rows = [dict(flight=dict(det=np.arange(4)))]
    assert not len(PS.patchy(c, mine))                                                         # a third of its balls belong to another
    c.rows, c.unseen = [], [r, r | {"f0": 118.0, "det": np.arange(3, 15)}]
    assert len(PS.patchy(c, mine)) == 1                                                        # two readings of one ball


def _with_fits(rows, fits):
    """fits: per flight {robot: chi2}; the flight itself is the same for each, a frame later for another robot"""
    d = _flights(*rows)
    return d.assign(fits=pd.Series([{k: (c, r[0] + (k != r[1]), np.array([7.0, 3.0, 0.6]), np.array(HOME)) for k, c in x.items()} for r, x in zip(rows, fits)], dtype=object))


def test_an_unclear_ball_goes_to_the_partner_who_is_passing():
    rows = [(f, i, 0.9, 0, (8, 4), HOME) for f, i in ((100, 0), (110, 0), (120, 1), (130, 1), (900, 1))]
    sure, unsure, other = {0: 50.0, 1: 90.0}, {0: 55.0, 1: 50.0}, {0: 90.0, 1: 50.0}
    out = PS.settle(_with_fits(rows, [sure, sure, unsure, unsure, unsure]))
    assert out.i.tolist() == [0, 0, 0, 0, 1] and out.f.tolist() == [100, 110, 121, 131, 900] and out.ax.tolist() == [8, 8, 7, 7, 8]      # the last is another stream
    assert PS.settle(_with_fits(rows, [sure, sure, unsure, other, unsure])).i.tolist() == [0, 0, 1, 1, 1]       # robot 1 has a sure pass of its own there
    assert PS.settle(_with_fits(rows, [sure, unsure, unsure, unsure, unsure])).i.tolist() == [0, 0, 1, 1, 1]    # one sure pass is no stream


def test_the_other_alliance_does_not_keep_a_stream_going():
    late = 110 + int(1.5 * PS.PAUSE * VL.fps())
    rows = [(100, 0, 0.9, 0, (8, 4), HOME), (110, 0, 0.9, 0, (8, 4), HOME), ((110 + late) // 2, 4, 0.9, 1, (8, 4), HOME), (late, 1, 0.9, 0, (8, 4), HOME)]
    assert PS.settle(_with_fits(rows, [{0: 50.0}, {0: 50.0}, {4: 50.0}, {0: 52.0, 1: 50.0}])).i.tolist() == [0, 0, 4, 1]


def test_the_partners_fits_come_from_the_flights_own_balls():
    xy = np.full((100, 6, 2), (8.0, 4.0))
    xy[:, 2] = 12.0, 4.0                                                # red's third robot stands on its own side: it would score, not pass
    src = VL.Sources(xy, 0)
    chi = np.array([50.0, 60, 40, 1, 1, 1, 1, 1, 1, 1])
    tight = np.array([-2.9, 0.0, 6.0])                                  # from (14.8, 4.0) down in red's hub: a robot outside its side does not score
    A, V = np.tile([8.0, 4.0, 0.6], (10, 1)), np.tile(HOME, (10, 1))
    V[0] = 6.5, 2.5, 5.5                                                # beside the hub
    A[1], V[1] = (14.8, 4.0, 0.6), tight

    class Pic:
        cam = type("Cam", (), {"ends": (0, 1)})()

        def fit(self, det, s):
            assert det == [3, 4] and s is src
            return dict(chi=chi, f0=np.arange(10.0) + 20, A=A, V=V)
    row = dict(f0=20.0, i=0, al=0, evidence=0.9, n=20, view=0, target="pass", flight=dict(A=A[0], V=V[0], det=[3, 4]), pic=Pic())
    c = type("C", (), dict(rows=[row, row | {"target": "own_hub"}], src=src, pics=[]))()
    (fits,) = PS.with_fits(c).fits
    assert VL._into_hub(A[1], V[1], VL.HUBS[0]) and set(fits) == {0, 1} and fits[0][0] == 50 and fits[1][0] == 60 - VL.NOT_THEIRS and fits[1][1] == 21


def test_nothing_found_goes_through():
    none = _with_fits([], [])
    assert len(PS.settle(none)) == 0 and PS.burst(none).tolist() == []


def test_banner_is_a_steady_dark_grey_box():
    rng = np.random.default_rng(0)
    frames = [rng.integers(60, 200, (1080, 1920, 3)).astype(np.uint8) for _ in range(6)]
    share = lambda: sum(VB.banner_grey(im).astype(int) for im in frames) * 255 // len(frames)      # noqa: E731
    assert PS.banner_in(share()) == ()
    for im in frames:
        im[15:68, 400:1520] = 32
        im[30:50, 700:1200:7] = 230                                     # its lettering
    (box,) = PS.banner_in(share())
    assert abs(box[0] - 400) < 12 and abs(box[2] - 1520) < 12 and box[1] <= 15 and abs(box[3] - 68) < 12


def test_a_passer_is_expected_to_send_the_ball_home():
    P = np.array([[8.0, 4.0, 0.6], [13.5, 4.0, 0.6], [13.0, 4.0, 0.6]])
    mean, sd = VL.toward_hub(P, np.array([0, 3, 0]))                    # red in the middle, blue far out, red at home
    assert mean[0, 0] > 4 and mean[1, 0] < -8 and mean[2, 0] < 0        # (at home: toward the red hub)
    assert (sd[:2, 0] < 5).all()


def test_tables_take_the_joined_passes():
    ev = pd.DataFrame(dict(launch_frame=[5, 9], t=[0.2, 0.3], slot=["R1", "R1"], team=[1, 1], alliance="red", target=["own_hub", "pass"],
                           evidence=[0.9, 0.99], seen_by="arc", points=[20, 20], maybe_two=[1, 0]))
    robots = pd.DataFrame(dict(slot=["R1", "R2"], launches=[2, 0], passes=[1, 0]))
    out = PS.join(_flights((30, 1, 0.9, 0, (8, 4), HOME), (31, 1, 0.9, 0, (8, 4), HOME)), _flights())
    e, r = PS.into_tables(ev, robots, out, np.ones(6), {"R2": 7})
    assert r.passes.tolist() == [0, 2] and r.passes_low.tolist()[1] <= 2 <= r.passes_high.tolist()[1] and r.launches.tolist() == [2, 0]
    assert e.target.tolist() == ["own_hub", "pass", "pass"] and e.team.tolist() == [1, 7, 7]


def test_passes_in_a_stretch_shown_twice_do_not_count(monkeypatch):
    from types import SimpleNamespace as NS

    from frc_vision_scout.stalls import FrameMap

    found = PS.join(_flights((30, 1, 0.9, 0, (8, 4), HOME), (55, 1, 0.9, 0, (8, 4), HOME), (75, 1, 0.9, 0, (8, 4), HOME), (90, 1, 0.9, 0, (8, 4), HOME)), _flights())
    monkeypatch.setattr(PS, "count", lambda *a: (found, np.ones(6)))
    ev = pd.DataFrame(dict(launch_frame=[5], t=[0.2], slot=["R1"], team=[1], alliance="red", target=["own_hub"], evidence=[0.9], seen_by="arc",
                           points=[20], maybe_two=[1]))
    robots = pd.DataFrame(dict(slot=list(VL.SLOTS), launches=0, passes=0))
    for stalls, want in ((None, [30, 55, 75, 90]), (FrameMap([(50, 60)], [(70, 80)]), [30, 90])):
        m = NS(sources=lambda homeward: VL.Sources(np.zeros((100, 6, 2)), 0, np.ones((100, 6), bool)), seen_before=[], start=0, end=100, n=1, teams={}, stalls=stalls)
        e, r = PS.add("m", m, ev, robots, views=object())
        assert e[e.target == "pass"].launch_frame.tolist() == want and r.passes.tolist() == [0, len(want), 0, 0, 0, 0]


def test_old_passes_go_even_when_nothing_else_is_left():
    ev = pd.DataFrame(dict(launch_frame=[9], t=[0.3], slot=["R1"], team=[1], alliance="red", target=["pass"], evidence=[0.99], seen_by="arc", points=[20], maybe_two=[0]))
    robots = pd.DataFrame(dict(slot=list(VL.SLOTS), launches=0, passes=1))
    e, r = PS.into_tables(ev, robots, PS.join(_flights(), _flights()), np.full(6, np.nan), {})
    assert len(e) == 0 and r.passes.sum() == 0


def test_a_lost_robots_ball_that_scored_is_no_pass_as_well():
    seen = np.ones((100, 6), bool)
    seen[5:, 0] = False
    xy = np.full((100, 6, 2), (10.5, 4.0))                              # red's line is at 10.92 m
    src = VL.Sources(xy, 0, seen)
    ev = pd.DataFrame(dict(launch_frame=[30, 60], slot=["R1", "R2"], target="own_hub"))
    out = PS.join(_flights((31, 0, 0.99, 0, (8, 4), HOME), (45, 0, 0.99, 0, (8, 4), HOME), (61, 1, 0.99, 0, (8, 4), HOME)), _flights())
    assert PS.without_scoring(out, ev, src).f.tolist() == [45, 61]      # R2 was seen outside: nothing changes for it


def test_the_open_share_of_a_robot_without_a_pass_is_the_matchs_median():
    ev = pd.DataFrame(columns=["launch_frame", "t", "slot", "team", "alliance", "target", "evidence", "seen_by", "points", "maybe_two"])
    robots = pd.DataFrame(dict(slot=list(VL.SLOTS), launches=0, passes=0))
    out = PS.join(_flights((30, 1, 0.9, 0, (8, 4), HOME)), _flights())
    _, r = PS.into_tables(ev, robots, out, np.array([np.nan, 0.5, np.nan, 0.7, 0.9, np.nan]), {})
    assert np.allclose(r.passes_open, [0.7, 0.5, 0.7, 0.7, 0.9, 0.7])
    _, r = PS.into_tables(ev, robots, PS.join(_flights(), _flights()), np.full(6, np.nan), {})
    assert r.passes_open.isna().all() and (r.passes == 0).all() and (r.passes_high == 1).all()


def _scene(field=False):
    return VL.Scene(0, 100, 1, field, [], 0, np.zeros((100, 6, 2)), 0, np.ones((100, 6), bool), {"R2": 7}, [])


def test_houstons_field_camera_never_expects_homeward_throws(monkeypatch):
    seen = []

    class Stop(Exception):
        pass

    def count(pics, src, *a):
        seen.append(src.expected is VL.toward_hub)
        assert VL.fps() == 25.0                                                        # the match's own rate, whatever ran before
        raise Stop
    monkeypatch.setattr(VL.cfg, "FPS", 30.0)
    monkeypatch.setitem(VL.cfg._FPS_CACHE, "2026test_qm1", 25)
    monkeypatch.setattr(VL, "count", count)
    monkeypatch.setattr(PS, "possible", lambda m: False)
    for field, version in ((True, "3"), (True, "2"), (False, "3"), (False, "2")):
        monkeypatch.setenv("FRC_VIEW_SHOTS", version)
        monkeypatch.setattr(VL, "scene", lambda m, passes=False, f=field: _scene(f))
        with pytest.raises(Stop):
            VL.run("2026test_qm1")
    assert seen == [False, False, True, False]


def test_passes_can_be_added_afterwards_and_leave_the_shots_alone(tmp_path, monkeypatch):
    from frc_vision_scout import config

    monkeypatch.setattr(config, "out_dir", lambda m, *a: tmp_path)
    monkeypatch.setattr(config, "FPS", 30.0)
    monkeypatch.setitem(config._FPS_CACHE, "2026test_qm1", 25)
    ev = pd.DataFrame(dict(launch_frame=[5, 9, 40], t=[0.167, 0.3, 1.333], slot=["R1", "R1", ""], team=["1", "1", ""], alliance="red",
                           target=["own_hub", "pass", "human_player"], evidence=[0.9, 0.99, 1.0], seen_by="arc", points=20, maybe_two=[1, 0, 0]))
    ev.to_csv(tmp_path / VL.EVENTS_FILE, index=False)
    pd.DataFrame(dict(slot=list(VL.SLOTS), launches=[2, 0, 0, 0, 0, 0], passes=[1, 0, 0, 0, 0, 0])).to_csv(tmp_path / VL.ROBOTS_FILE, index=False)
    before = (tmp_path / VL.EVENTS_FILE).read_text().splitlines()
    monkeypatch.setattr(PS, "possible", lambda m: True)
    assert PS.run("2026test_qm1") is None                                              # no report: never counted
    (tmp_path / VL.REPORT_FILE).write_text('{"source": "alliance_view"}')
    monkeypatch.setattr(PS, "possible", lambda m: False)                               # Houston
    assert PS.run("2026test_qm1") is None and (tmp_path / VL.EVENTS_FILE).read_text().splitlines() == before
    found = PS.join(_flights((30, 1, 0.9, 0, (8, 4), HOME)), _flights())
    monkeypatch.setattr(PS, "possible", lambda m: True)
    monkeypatch.setattr(VL, "scene", lambda m, passes=False: _scene())
    monkeypatch.setattr(VL, "count", lambda *a: None)
    monkeypatch.setattr(PS, "count", lambda *a: (found, np.array([np.nan, 0.5] + [np.nan] * 4)))
    for _ in range(2):                                                                 # a second time changes nothing more
        rep = PS.run("2026test_qm1")
        after = (tmp_path / VL.EVENTS_FILE).read_text().splitlines()
        assert [x for x in after if ",pass," not in x] == [x for x in before if ",pass," not in x]
        assert [x.split(",")[:3] for x in after if ",pass," in x] == [["30", "1.2", "R2"]]             # 30 frames at 25 a second
        assert rep["source"] == "alliance_view" and rep["passes"]["robots"]["R2"] == 1 and rep["passes"]["robots"]["R1"] == 0
    assert (pd.read_csv(tmp_path / VL.ROBOTS_FILE).passes_open == 0.5).all()


def test_switch(monkeypatch):
    monkeypatch.delenv(PS.ENV, raising=False)
    assert not PS.enabled()
    for v, want in (("0", False), ("off", False), ("1", True), ("on", True)):
        monkeypatch.setenv(PS.ENV, v)
        assert PS.enabled() is want
    monkeypatch.setenv(PS.ENV, "maybe")
    with pytest.raises(ValueError):
        PS.enabled()


def test_a_hidden_flight_widens_the_range_upward():
    lo, hi = PS.span(100, 1.0)
    lo2, hi2 = PS.span(100, 0.6)
    assert lo == lo2 == 92 and hi == 118 and hi2 > 170


def test_a_robot_with_nothing_counted_has_a_narrow_range():
    assert PS.span(0, 1.0) == PS.span(0, np.nan) == (0, 1) and PS.span(0, 0.5) == (0, 2)      # wider only where much is hidden
    assert PS.span(4, 1.0)[0] == 0                                                             # four counted may be none


def test_shots_are_version_two_unless_three_is_asked_for(monkeypatch):
    monkeypatch.delenv("FRC_VIEW_SHOTS", raising=False)
    assert VL.shots_version() == 2
    monkeypatch.setenv("FRC_VIEW_SHOTS", "3")
    assert VL.shots_version() == 3
    monkeypatch.setenv("FRC_VIEW_SHOTS", "1")
    with pytest.raises(ValueError):
        VL.shots_version()
    P, who = np.array([[8.0, 4.0, 0.6], [13.0, 4.0, 0.6]]), np.array([0, 0])          # a red robot in the middle, and at home
    xy = np.zeros((5, 6, 2))
    (m2, s2), (m3, s3) = (VL.Sources(xy, 0, homeward=h).expected(P, who) for h in (False, True))
    assert (m2[0] == 0).all() and (s2[0] == 30).all() and m3[0, 0] > 4                # version 2 expects nothing of a passer
    assert (m2[1] == m3[1]).all() and (s2[1] == s3[1]).all()                          # a shooter is the same in both


def test_a_picture_can_be_counted_again():
    d = np.array([[f, 0, 100 + 5 * f, 100, 6, 6, 1, 0, 100, 12, 12, 1] for f in range(8)], np.float32)
    cam = VL.ViewCamera(dict(K=[[672, 0, 478], [0, 672, 270], [0, 0, 1]], dist=[0, 0, 0, 0, 0], rvec=[1.2, 0.1, 0.1], tvec=[0, 0, 5]))
    p = VL.Picture(0, cam, d, np.full((8, VB.MASK_SHAPE[0] * VB.MASK_SHAPE[1] // 8), 255, np.uint8), 0)
    p.used[:], p.yellow.taken[:] = True, 255
    q = p.again()
    assert not q.used.any() and not q.yellow.taken.any() and p.used.all() and (p.yellow.taken == 255).all() and q.d is p.d
