"""Passes from the field camera and both alliance views (view_passes.py, experiment 94 part 4). Drawn data, no video."""
import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import view_balls as VB
from frc_vision_scout import view_launches as VL
from frc_vision_scout import view_passes as PS
from frc_vision_scout.seasons.y2026 import half_pictures as HP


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


def test_nearer_the_opponents_hub_only_in_a_series():
    near = (14.0, 4.0), (-6.5, 0.0, 5.5)                                                       # blue, down about 3 m from the red hub
    d = _flights(*[(10 + 30 * k, 3, 0.9, 0, *near) for k in range(3)])
    assert not PS.can_be(d).any() and PS.can_be(d, hub=PS.HUB_ALIKE).all()
    assert PS.could_be(d).all() and not PS.could_be(d.iloc[:2]).any()                           # two others like it, or not
    assert not PS.could_be(d.assign(i=[3, 4, 3])).any()                                         # of the same robot
    assert not PS.could_be(d.assign(vy=[0.0, 0.0, 2.5])).any() and not PS.could_be(d.assign(f=[10, 40, 400])).any()       # alike; near in time
    assert not PS.could_be(d.assign(ax=15.5)).any()                                             # down at that hub


SERIES = [(100 + 30 * k, 0, 0.9, 0, (8, 4), HOME) for k in range(3)]


def _refused(monkeypatch, robot=(8.0, 4.0), scoring=False, field=False, seen=True):
    """vouched() for drawn flights: of an alliance view (hidden start, few sightings), or of the field camera"""
    monkeypatch.setattr(VL.Counter, "take", lambda self, cand, how, *a, **k: None)
    side = Open().cam
    r = dict(k=0, f0=115.0, A=np.array([8.0, 4.0, 0.6]), V=np.array(HOME), n=9, expected=40, rms=2.5, cover=0.3, late=9, lead=30.0, r=5.0, missed=9, det=np.arange(9))

    def found(*cand, sure=SERIES, shows=False, counted=(), whole=False):
        src = _at(robot, scoring)
        c, v = PS.Weighed([Open(shows)], src), PS.Weighed([], src)
        pic = type("Pic", (), dict(view=9 if field else 0, cam=side))()
        w = c if field else v
        w.take([(pic, x) for x in cand], "arc")
        w.rows = [dict(pic=pic, flight=dict(det=x["det"])) for x in cand if whole] + [dict(pic=pic, flight=dict(det=np.array(b))) for b in counted]
        return PS.vouched(c, v, _flights(*sure)).f.tolist()
    return r, found


def test_a_robots_counted_passes_vouch_for_a_flight_like_them(monkeypatch):
    r, found = _refused(monkeypatch)
    assert found(r) == [115.0] and found() == []
    assert found(r, sure=SERIES[:2]) == found(r, sure=[]) == []                                 # too few
    assert found(r, sure=[(f, 1, *x) for f, _, *x in SERIES]) == []                             # another robot's
    assert found(r | {"V": np.array([5.5, 2.5, 5.5])}) == [] and found(r | {"f0": 400.0}) == []  # unlike them; long after
    assert found(r, shows=True) == []                                                           # the field camera should have seen it
    assert found(r | {"n": 7}) == found(r | {"k": 7}) == []                                     # hardly seen; a person's
    assert found(r | {"f0": 102.0}) == []                                                       # that pass is counted
    assert found(r, counted=[range(3)]) == [] and found(r, counted=[range(1)]) == [115.0]       # another flight has those balls
    assert found(r, r | {"f0": 119.0, "n": 12}) == [119.0]                                      # two readings of one ball: the longer
    assert _refused(monkeypatch, robot=(10.0, 4.0))[1](r) == [] and _refused(monkeypatch, scoring=True)[1](r) == []      # not from the robot; it scored


def test_a_pass_over_the_side_wall_counts_in_a_series(monkeypatch):
    r, found = _refused(monkeypatch, robot=(8.0, 7.0), field=True)
    out = r | {"A": np.array([8.0, 7.0, 0.6]), "V": np.array([5.5, 2.8, 5.5])}                  # down 2 m past the wall
    series = [(f, i, p, v, (8, 7), HOME) for f, i, p, v, *_ in SERIES]
    assert not PS.can_be(_flights((115, 0, 0.9, 0, (8, 7), out["V"]))).any()
    assert found(out, sure=series, whole=True) == [115.0]                                       # 2.8 m/s unlike them
    assert found(out, sure=series) == [] and found(out, sure=series[:2], whole=True) == []      # the counter did not take it; too few
    assert found(out | {"V": np.array([5.5, 3.2, 5.5])}, sure=series, whole=True) == []
    assert found(out | {"V": np.array(HOME)}, sure=series, whole=True) == []                    # down on the field: refused for something else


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


EXIT = (float(VL.HUBS[0, 0]) - 1.9, float(VL.HUBS[0, 1]))      # where a blue robot stands at the red hub's exit to the middle


def _there(V, z, *f, view=1, p=0.95):
    return _flights(*[(k, 3, p, view, EXIT, V) for k in f]).assign(az=z)


def test_fuel_falling_out_of_the_opponents_hub_is_no_pass_of_the_robot_there():
    out, throw = ((-6.0, 0.0, 2.9), 0.0), ((-5.0, 0.0, 6.5), 0.6)                               # bounces off the robot, up to 0.43 m; thrown, up to 2.75 m
    src, f = _at(EXIT), (100, 111, 119, 130)
    fuel, passes = _there(*out, *f), _there(*throw, *f)
    assert PS.can_be(fuel).all() and not PS.thrown(fuel).any() and PS.thrown(passes).all()       # it goes where a pass goes
    assert not len(PS.join(_flights(), fuel, src))
    assert not len(PS.join(_flights(), pd.concat([fuel, _there(*out, *f, view=0)]), src))        # nor when both views saw it
    assert PS.join(_flights(), passes, src).f.tolist() == list(f)                                # the same robot in the same place does throw
    assert PS.join(_flights(), pd.concat([fuel, _there(*throw, 105, 125)]), src).f.tolist() == [105, 125]


def test_such_fuel_vouches_for_nothing(monkeypatch):
    fuel, weak = _there((-5.5, 0.0, 3.6), 0.0, 100, 110, 120), _there((-5.0, 0.0, 4.6), 0.6, 115, p=0.6)       # alike within 2 m/s
    assert (PS.twins(weak, fuel, PS.STREAM, PS.TWIN) >= PS.BESIDES).all() and PS.thrown(weak).all()
    assert not len(PS.join(_flights(), pd.concat([fuel, weak]), _at(EXIT)))
    r, found = _refused(monkeypatch)
    low = r | {"A": np.array([8.0, 4.0, 0.0]), "V": np.array([5.5, 0.0, 4.4])}                  # up to 1 m: like the robot's passes, yet none
    assert found(low | {"A": np.array([8.0, 4.0, 0.6])}) == [115.0] and found(low) == []
    near = _flights(*[(10 + 30 * k, 3, 0.9, 0, (14.0, 4.0), (-6.5, 0.0, 5.5)) for k in range(3)])
    assert PS.could_be(near).all() and not PS.could_be(near.assign(az=[0.0, 0.0, 0.6], vz=[3.6, 3.6, 5.5]))[2]       # two low ones do not bring the third nearer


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


class Open:
    """A field camera that shows everything (side view, 100 px a metre), or nothing."""

    def __init__(self, shows=True):
        self.cam = type("Cam", (), dict(project=lambda self, X: X[:, [0, 2]], radius=lambda self, X: np.full(len(X), 5.0)))()
        self.pane = type("Pane", (), dict(shows=lambda self, uv, q: np.full(len(uv), shows)))()


def _at(where, scoring=False):
    """Sources whose robots all stand here"""
    return type("Src", (), dict(scoring=lambda self, k, f, A, V: scoring, at=lambda self, f: np.full((len(f), 6, 2), where)))()


@pytest.mark.parametrize("rate", [30.0, 25.0])
def test_how_much_of_a_flight_the_field_camera_could_show(monkeypatch, rate):
    monkeypatch.setattr(VL.cfg, "FPS", rate)
    d = _flights((100, 0, 0.9, 0, (8, 4), HOME))
    down = (HOME[2] + np.sqrt(HOME[2] ** 2 + 2 * 9.81 * 0.6)) / 9.81 * 30
    assert abs(PS.shown(Open(), d)[0] - down) <= 1.3 and PS.shown(Open(False), d).tolist() == [0] and len(PS.shown(Open(), d.iloc[:0])) == 0


def test_a_flight_a_view_saw_well_counts_where_the_field_camera_could_not_show_it(monkeypatch):
    monkeypatch.setattr(VL.Counter, "take", lambda self, cand, how, *a, **k: None)
    monkeypatch.setattr(PS, "partners", lambda pic, balls, src, i: {i: (5.0, 115.0, np.zeros(3), np.zeros(3))})
    r = dict(k=0, f0=115.0, A=np.array([8.0, 4.0, 0.6]), V=np.array(HOME), n=20, expected=40, rms=1.6, cover=0.5, late=6, lead=30.0, r=5.0, missed=6, det=np.arange(20))
    red = type("Pic", (), dict(view=0))()

    def found(*cand, where=(8.0, 4.0), field=False, scoring=False, counted=()):
        c = PS.Weighed([red], _at(where, scoring))
        c.take([(red, x) for x in cand], "arc")
        c.rows = [dict(view=0, flight=dict(det=np.array(counted)))] if len(counted) else []
        return PS.well_seen(c, Open(field)).f.tolist()
    assert found(r) == [115.0] and found() == []
    assert found(r, field=True) == []                                                          # that camera should have shown it: somebody else's ball
    assert found(r | {"n": 14}) == found(r | {"rms": 2.1}) == found(r | {"k": 7}) == []         # seldom, badly; a person's
    assert found(r | {"A": np.array([10.0, 4.0, 0.6])}) == []                                   # not from where the robot stands
    assert found(r | {"V": r["V"] * [-1, 1, 1]}) == [] and found(r, scoring=True) == []         # away from home; into its own hub
    far = r | {"A": np.array([6.0, 4.0, 0.6])}
    assert found(far, where=(6.0, 4.0)) == []                                                   # 35 ft from this view's wall
    assert found(r, counted=range(5)) == [] and found(r, counted=range(3)) == [115.0]           # another flight has those balls
    assert found(r, r | {"f0": 116.5, "n": 25, "det": np.arange(25)}) == [116.5]                # two readings of one ball: the longer


def test_distant_flight_needs_a_clear_source_and_support_when_the_track_is_lost(monkeypatch):
    monkeypatch.setattr(VL.cfg, "FPS", 30.0)
    fits = {0: (1.0, 100, None, None)}
    monkeypatch.setattr(PS, "partners", lambda *args: fits)
    src = _at((5.0, 4.0))
    src.f0, src.carried = 0, np.zeros((200, 6), bool)
    pic = type("Pic", (), dict(view=0))()
    views = PS.Weighed([pic], src)
    r = dict(k=0, f0=100.0, A=np.array([5.0, 4.0, 0.6]), V=np.array(HOME), n=20, expected=40,
             rms=1.6, cover=0.5, late=6, lead=PS.SURE_LEAD, r=5.0, det=np.arange(20))
    views.clear = [(pic, r)]

    def added(*rows, visible=False):
        passes = _flights(*rows).assign(seen_by="field camera")
        return PS.approaching(views, Open(visible), passes).iloc[len(passes):].f.tolist()

    assert added() == [100] and added(visible=True) == []
    fits[1] = (2.0, 100, None, None)
    assert added() == []
    del fits[1]
    r["lead"] -= 1
    assert added() == []
    r["lead"] += 1
    assert added((101, 0, 0.9, 0, (5, 4), HOME)) == []
    src.carried[100:, 0] = True
    assert added() == [] and added((80, 1, 0.9, 0, (5, 4), HOME)) == []
    assert added((80, 0, 0.9, 0, (5, 4), HOME)) == [100]
    views.clear.append((pic, r | {"f0": 150.0, "det": np.arange(20, 40)}))
    assert added((80, 0, 0.9, 0, (5, 4), HOME)) == [100]  # a recovered pass cannot support the next one


def test_such_a_flight_is_joined_like_the_others():
    field = _flights((100, 0, 0.9, 0, (8, 4), HOME))
    views = pd.concat([_flights((130, 0, 0.6, 0, (8, 4), HOME)).assign(well=False),
                       _flights((102, 0, 0.2, 0, (8, 4), HOME), (160, 0, 0.2, 0, (8, 4), HOME)).assign(well=True)], ignore_index=True)
    out = PS.join(field, views)
    assert out.f.tolist() == [100, 160] and "well" not in out                                  # the ball counted already; the new one; the weak one stays out


def test_a_far_robots_pass_that_one_view_saw_is_none_if_the_field_camera_should_have_seen_it():
    near, far = ((x, 4.0) for x in (8.0, 6.0))                                                  # 28 and 35 ft from the red wall (view 0)
    for where, shows, n in ((near, True, 1), (far, True, 0), (far, False, 1)):
        d = _flights((100, 0, 0.99, 0, where, HOME))
        assert len(PS.join(_flights(), d, _at(where), Open(shows))) == n
    both = _flights((100, 0, 0.99, 0, far, HOME), (101, 0, 0.99, 1, far, HOME))
    assert len(PS.join(_flights(), both, _at(far), Open())) == 1                                # two cameras saw it


def test_for_the_passes_every_robot_may_be_the_source():
    xy = np.tile([[2.0, 4.0], [9.0, 4.0], [np.nan, 4.0], [3.0, 4.0], [14.0, 4.0], [15.0, 4.0]], (5, 1, 1))
    red = type("Cam", (), dict(ends=(0,)))()
    assert VL.Sources(xy, 0).near(red, 2.0).tolist() == [1, 4, 5, 6, 8]
    assert VL.Sources(xy, 0, reach=PS.EVERYWHERE).near(red, 2.0).tolist() == [0, 1, 3, 4, 5, 6, 8]


def test_a_busy_passers_low_flights_count():
    n = PS.MANY
    busy = [(100 + 15 * k, 0, 0.9, 0, (8, 4), HOME) for k in range(n)]
    low = (110, 0, 0.9, 0, (8, 4), (4.0, 1.6, 4.4))                                            # rises 5.1 ft, unlike the others, 11 ft homeward
    short = (118, 0, 0.9, 0, (8, 4), (2.0, 1.6, 4.4))                                          # not homeward enough
    j = _with_fits([*busy, low, short], [{0: 50.0}] * (n + 2)).assign(seen_by="field camera")
    assert not PS.burst(j)[n:].any()
    assert sorted(PS.decide(j, j.iloc[:0]).f) == sorted([b[0] for b in busy] + [110])
    fewer = j.drop(index=0).reset_index(drop=True)
    assert 110 not in PS.decide(fewer, j.iloc[:0]).f.tolist()


def test_what_a_bar_covers_is_hidden_not_empty(monkeypatch):
    from frc_vision_scout import field, layout

    monkeypatch.setattr(VB, "search", lambda *a, **k: (np.zeros((0, len(VB.COLUMNS)), np.float32), np.zeros((1, 32400), np.uint8)))
    monkeypatch.setattr(PS, "banner", lambda *a: ())
    monkeypatch.setattr(VL, "FieldViewCamera", lambda c: type("Cam", (), dict(ends=(0, 1)))())
    monkeypatch.setattr(field, "load_calibration", lambda m: type("Cal", (), dict(camera=None))())
    ball = np.array([[900.0, 100.0], [900.0, 149.0], [900.0, 160.0]])
    for spec, seen in ((layout.STANDARD, [True] * 3), (layout.Spec(bar="large_top"), [False, False, True])):
        monkeypatch.setattr(layout, "match_spec", lambda m, s=spec: s)
        assert PS.field_picture("2026test_qm1", 0, 1, 1).pane.shows(ball, np.full(3, 4.0)).tolist() == seen


CAM = type("Cam", (), dict(project=lambda self, X: np.c_[100 * X[:, 0], 540 - 100 * X[:, 2]]))()          # 100 px a metre, from the side


def test_a_ball_read_twice_is_one_ball():
    a = _flights((100, 0, 0.9, 0, (8, 4), HOME))
    b = _flights((100.5, 1, 0.9, 0, (8.05, 4), HOME), (103, 0, 0.9, 0, (8, 4), HOME), (100.5, 3, 0.9, 0, (8, 4), HOME))
    assert PS.read_again(a, b, CAM).f.tolist() == [100, 103, 100.5]                            # the same ball, the next one, another alliance's
    assert PS.read_again(a, b.iloc[:0], CAM).f.tolist() == [100] and len(PS.read_again(a.iloc[:0], b, CAM)) == 3


def _woven(rows, first, amount=1.0, seed=0):
    """Two frames on end of a picture whose lines lie rows / 2 apart, every other line half a frame later; something wide moves across."""
    rng = np.random.default_rng(seed)
    x, y = np.arange(1920), np.arange(1080)
    look = np.convolve(rng.normal(size=3000), np.ones(41) / 6, "same") * 60 + 120
    second = np.clip(0.5 - np.cos(2 * np.pi * (y - first) / rows), 0, 1) * amount              # 0 at the first half's lines, 1 at the second's

    def frame(t):
        p, q = (look[(x + int(24 * v)) % 3000] for v in (t, t + 0.5))
        im = p[None] * (1 - second[:, None]) + q[None] * second[:, None]
        return np.repeat(np.clip(im, 0, 255).astype(np.uint8)[..., None], 3, 2)
    return frame(1), frame(2)


def test_a_woven_and_enlarged_picture_is_known_by_its_stripes():
    s = HP.measure([_woven(4.444, 1.74, seed=k) for k in range(4)])
    assert s.shown and abs(s.rows - 4.444) < 0.03 and abs(s.first - 1.74) < 0.25
    turned = HP.measure([_woven(4.444, 1.74 + 2.222, seed=k) for k in range(4)])
    assert turned.shown and abs(turned.first - 1.74 - 2.222) < 0.25                            # the other half was taken first
    plain = HP.measure([_woven(4.444, 1.74, amount=0.0, seed=k) for k in range(4)])
    assert plain is None or not plain.shown
    still = np.zeros((1080, 1920, 3), np.uint8)
    assert HP.measure([(still, still)]) is None and HP.measure([]) is None


def test_the_half_pictures_are_drawn_apart():
    a, _ = _woven(4.444, 1.74)
    one, two = HP.Half(4.444, 1.74)(a), HP.Half(4.444, 1.74 + 2.222)(a)
    assert one.shape == (540, 1920, 3)
    inner = slice(10, 530)
    assert np.ptp(one[inner].astype(int), axis=0).max() < 40 and np.ptp(two[inner].astype(int), axis=0).max() < 40      # no stripes left
    assert abs(one[200].astype(int) - two[200]).mean() > 10


def test_only_such_a_video_is_read_a_second_time(monkeypatch, capsys):
    pic = type("P", (), dict(cam=None, pane=None))()
    monkeypatch.setattr(HP, "search", lambda *a: pytest.fail("searched"))
    for s in (None, HP.Stripes(2.0, 0.0, 0.16, 0.3)):
        monkeypatch.setattr(HP, "stripes", lambda *a, s=s: s)
        assert PS.second_reading("2026test_qm1", pic, None, [], 0, 1, 1) == []
    assert "no video" in capsys.readouterr().out


def _with_fits(rows, fits):
    """fits: per flight {robot: chi2}; the flight itself is the same for each, a frame later for another robot"""
    d = _flights(*rows)
    return d.assign(fits=pd.Series([{k: (c, r[0] + (k != r[1]), np.array([7.0, 3.0, 0.6]), np.array(HOME)) for k, c in x.items()} for r, x in zip(rows, fits)], dtype=object))


@pytest.fixture
def returning(monkeypatch):
    """Two partners fit the descent. Only the second has sure passes in this stream."""
    monkeypatch.setattr(VL.cfg, "FPS", 30.0)
    pic = object.__new__(PS.FieldPicture)
    pic.cam, pic.view, pic.d = CAM, 0, np.zeros((30, 4))
    pic.pane = type("Pane", (), dict(over=PS.OVER))()
    r = dict(k=0, n=10, det=np.arange(10), expected=21, missed=9, cover=10 / 21, late=28, rms=1.1, lead=2.0, r=6.0)

    def found(*candidates, names=(1, 1), f=120, cost=2, where=(8, 4), scoring=False, rolling=False, used=(), drop=False, vel=HOME):
        rows = [(90 + 10 * k, i, 0.2, 0, (8, 4), HOME) for k, i in enumerate(names)]
        joined = _with_fits(rows, [{i: 0, 1-i: 20} for i in names])
        if drop:
            joined.fits.iloc[0][0] = (1, 90, None, None)
        fits = {0: (0, f-1, np.array([8.2, 4, 0.6]), np.array(HOME)), 1: (cost, f, np.array([8, 4, 0.6]), np.array(vel))}
        monkeypatch.setattr(PS, "partners", lambda *args: fits)
        monkeypatch.setattr(VL, "rolls", lambda *args: rolling)
        c = PS.Weighed([pic], _at(where, scoring))
        c.rows = [dict(flight=dict(det=used))]
        c.weighed = [(pic, x) for x in candidates]
        passes = joined.drop(columns="fits").assign(seen_by="one alliance view")
        return PS.returned(c, joined, passes).iloc[len(passes):]
    return r, found


def test_return_needs_two_sure_passes_and_no_competing_partner(returning):
    r, found = returning
    x = found(r)
    assert x.i.tolist() == [1] and x.f.tolist() == [120] and x.ax.tolist() == [8]
    assert x.seen_by.tolist() == ["field camera"] and x.p.iloc[0] < PS.EVIDENCE
    assert found(r, names=()).empty and found(r, names=(1,)).empty and found(r, drop=True).empty
    assert found(r, names=(1, 1, 0)).empty and found(r, cost=PS.SURE_LEAD+1).empty
    assert found(r, f=155).empty and found(r, vel=(5.5, 2.5, 5.5)).empty
    assert found(r, r | {"det": np.arange(10, 20)}, names=(1,)).empty


def test_return_needs_a_clear_late_segment_from_a_passer(returning):
    r, found = returning
    assert found(r | {"late": 3}).empty and found(r | {"expected": 25}).empty
    assert found(r | {"rms": 2.1}).empty and found(r | {"n": 7, "expected": 16, "det": np.arange(7)}).empty
    assert found(r, rolling=True).empty and found(r, scoring=True).empty and found(r, where=(10, 4)).empty
    assert found(r, vel=(4.0, 0, 3.6)).empty


def test_returns_need_their_own_sightings_and_room_between_counted_passes(returning):
    r, found = returning
    assert found(r, f=102).empty and found(r, used=range(3)).empty
    assert len(found(r, used=range(2))) == 1
    assert len(found(r, r | {"det": np.arange(4, 14)})) == 1
    assert len(found(r, r | {"det": np.arange(10, 20)})) == 2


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
    monkeypatch.setattr(PS, "count", lambda *a: (found, None))
    shares = []
    monkeypatch.setattr(PS, "open_share", lambda pic, passes: shares.append(passes.f.tolist()) or np.ones(6))
    monkeypatch.setattr(VL, "count", lambda *a: None)
    ev = pd.DataFrame(dict(launch_frame=[5], t=[0.2], slot=["R1"], team=[1], alliance="red", target=["own_hub"], evidence=[0.9], seen_by="arc",
                           points=[20], maybe_two=[1]))
    robots = pd.DataFrame(dict(slot=list(VL.SLOTS), launches=0, passes=0))
    for stalls, want in ((None, [30, 55, 75, 90]), (FrameMap([(50, 60)], [(70, 80)]), [30, 90])):
        m = NS(pics=[], sources=lambda homeward, reach: VL.Sources(np.zeros((100, 6, 2)), 0, np.ones((100, 6), bool)), seen_before=[], start=0, end=100, n=1, teams={}, stalls=stalls)
        e, r = PS.add("m", m, ev, robots)
        assert shares.pop() == want                                                             # what is dropped has no say in how much could be seen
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
    monkeypatch.setattr(PS, "count", lambda *a: (found, None))
    monkeypatch.setattr(PS, "open_share", lambda pic, passes: np.array([np.nan, 0.5] + [np.nan] * 4))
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
    assert lo == lo2 == 88 and hi == 118 and hi2 > 170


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
