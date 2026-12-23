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


def test_switch(monkeypatch):
    monkeypatch.delenv(PS.ENV, raising=False)
    assert PS.enabled()
    monkeypatch.setenv(PS.ENV, "0")
    assert not PS.enabled()


def test_a_hidden_flight_widens_the_range_upward():
    lo, hi = PS.span(100, 1.0)
    lo2, hi2 = PS.span(100, 0.6)
    assert lo == lo2 == 83 and hi == 119 and hi2 > 180 and PS.span(0, 1.0) == (0, 2)


def test_shots_can_stay_version_two(monkeypatch):
    monkeypatch.delenv("FRC_VIEW_SHOTS", raising=False)
    assert VL.shots_version() == 3
    monkeypatch.setenv("FRC_VIEW_SHOTS", "2")
    assert VL.shots_version() == 2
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
