"""Dead time from an exported match (frc_vision_scout.dead_time) on small made-up tracks."""
import json

import pytest

from frc_vision_scout.dead_time import DeadTimeCache, dead_time

FPS, N = 30, 1800                        # auto 0-299, pause to 389, teleop to 1799
EV = {"match_start": 0, "auto_end": 300, "teleop_start": 390, "match_end": N}


def _dead(stops, *, at=(8.0, 4.0), launches=(), status=None, timer=(), cuts=None, slot="R1", pos=None):
    """slot drives up and down but for the frames in `stops` [(first, end)]"""
    x, v = [], 0.0
    for i in range(N):
        if not any(a <= i < b for a, b in stops):
            v += 0.05 if (i // 40) % 2 else -0.05
        x.append(at[0] + v)
    tr = {slot: {"x": x, "y": [at[1]] * N, "status": status or "d" * N, **({"pos_state": pos} if pos else {})}}
    meta = {"fps": FPS, "events": EV, "broadcast_stalls": {"cuts": cuts or []}}
    fr = {"tracks_f0": 0, "tracks": tr, "overlay": {"timer_s": list(timer)},
          "launches": {"fields": ["launch_frame", "slot", "best_slot"], "rows": [[f, slot, slot] for f in launches]}}
    return dead_time(meta, fr)[slot]


def test_a_robot_that_moves_has_none():
    assert _dead([])["dead_s"] == 0


def test_a_long_stop_counts_and_a_short_one_does_not():
    assert _dead([(600, 900)])["dead_s"] == pytest.approx(10, abs=1.2)
    assert _dead([(600, 660)])["dead_s"] == 0


def test_standing_while_launching_does_not_count():
    assert _dead([(600, 900)], launches=range(600, 900, 60))["dead_s"] == 0


def test_the_pause_after_auto_does_not_count():
    assert _dead([(300, 390)])["dead_s"] == 0


def test_the_tower_counts_only_before_the_end_of_the_match():
    tower = (1.2, 8.069 - 170.22 * 0.0254)                                     # blue's
    clock = [(390 + 30 * i, 140 - i) for i in range(47)]                       # an early part of teleop
    assert _dead([(1000, 1400)], at=tower, slot="B1", timer=clock)["dead_s"] > 11
    assert _dead([(1000, 1400)], at=tower, slot="B1", timer=[(f, v - 110) for f, v in clock])["dead_s"] == 0


def test_a_frozen_clock_and_cut_frames_do_not_count():
    assert _dead([(600, 900)], timer=[(390, 100), (595, 99), (905, 98)])["dead_s"] == 0
    assert _dead([(600, 900)], cuts=[[590, 910]])["dead_s"] == 0


def test_the_clock_held_over_a_cut_is_no_stall_beside_it():
    """The export holds the clock through a cut (99 from 595 to 685 here): the second it stood at 99 is match time on both sides of the cut."""
    clock = [(390 + 30 * i, 140 - i) for i in range(7)] + [(600, 99)] + [(690 + 30 * i, 98 - i) for i in range(37)]
    got = _dead([(480, 900)], timer=clock, cuts=[[615, 675]])["dead_s"]
    assert got == _dead([(480, 900)], cuts=[[615, 675]])["dead_s"] > 11      # as with a clock nobody can read; it was a second less


def test_a_stop_goes_on_over_a_cut():
    """2.3 s before a cut and 1.7 s after it are one stop of 4 s; 1.7 and 1 are none. The cut's own frames count for nothing."""
    assert _dead([(530, 750)], cuts=[[600, 700]])["dead_s"] == pytest.approx(4, abs=1.2)
    assert _dead([(549, 730)], cuts=[[600, 700]])["dead_s"] == 0


def test_stopped_to_the_end_counts_whole_also_where_it_is_not_seen():
    st = "d" * 1500 + "c" * 90 + "d" * (N - 1590)
    assert _dead([(1200, N)], status=st)["dead_s"] == pytest.approx(20, abs=0.6)


def test_a_robot_hardly_seen_is_not_counted(tmp_path):
    assert _dead([], status="c" * N)["usable"] == 0
    (tmp_path / "m").mkdir()
    tr = {"R1": {"x": [8.0] * N, "y": [4.0] * N, "status": "c" * N}, "R2": {"x": [8.0] * N, "y": [6.0] * N, "status": "d" * N}}
    (tmp_path / "m" / "frames.json").write_text(json.dumps({"tracks_f0": 0, "tracks": tr}))
    c = DeadTimeCache(tmp_path / "c.json")
    meta = {"id": "m", "fps": FPS, "events": EV, "exported_at": "1"}
    assert c.match(tmp_path / "m", meta) == {"R1": None, "R2": pytest.approx(57, abs=0.1)}
    c.save()
    again = DeadTimeCache(tmp_path / "c.json")
    again.match(tmp_path / "m", meta)
    assert (again.new, again.kept) == (0, 1)


def test_a_robot_an_alliance_view_sees_is_seen():
    """status "c": the field camera lost it behind the hub; pos_state "v": an alliance camera saw it there. v counts as seen, as in every display."""
    behind = lambda c: "d" * 500 + c * 900 + "d" * (N - 1400)      # noqa: E731
    lost = _dead([(600, 1200)], status=behind("c"))
    assert lost["usable"] < 0.6 and _dead([(600, 1200)], status=behind("c"), pos=behind("c")) == lost
    seen = _dead([(600, 1200)], status=behind("c"), pos=behind("v"))
    assert seen["usable"] == 1.0 and seen["dead_s"] == pytest.approx(20, abs=1.2)
