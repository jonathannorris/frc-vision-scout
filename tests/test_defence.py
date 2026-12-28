"""Close defence (frc_vision_scout.defence) on small made-up tracks, and how the season build uses it."""
import json
import math

import pytest

from frc_vision_scout.defence import DefenceCache, close_defence
from frc_vision_scout.field_geometry import FIELD_LENGTH, zone_bounds

FPS, N = 30, 1200                       # 40 s of teleop
NEUTRAL = zone_bounds()["neutral_zone"]
FT = 0.3048
DEEP = NEUTRAL[0] - 2.0                 # on the blue alliance's side


def _match(robots, *, clock=None, cuts=None, status=None, pos=None, still=()):
    """robots: {slot: (x, y)}; everyone else stands apart on their own side. status: {slot: string}; everyone sways
    together (the distances stay) but for the robots in `still`"""
    home = {"R1": (15, 1), "R2": (15, 4), "R3": (15, 7), "B1": (1, 1), "B2": (1, 4), "B3": (1, 7)}
    tracks = {}
    for s in home:
        x, y = {**home, **robots}[s]
        sway = [0.0] * N if s in still else [0.5 * math.sin(i / 20) for i in range(N)]
        tracks[s] = {"x": [x] * N, "y": [y + d for d in sway], "status": (status or {}).get(s, "d" * N)}
        if pos and s in pos:
            tracks[s]["pos_state"] = pos[s]
    if clock is None:                   # one step a second
        clock = [[100 + i * FPS, 140 - i] for i in range(N // FPS)]
    meta = {"id": "m", "fps": FPS, "events": {"teleop_start": 100, "match_end": 100 + N}, "exported_at": "t1"}
    if cuts:
        meta["broadcast_stalls"] = {"cuts": cuts}
    return meta, {"tracks_f0": 100, "tracks": tracks, "overlay": {"timer_s": clock}}


def _def(*a, **k):
    return {s: v["def_s"] for s, v in close_defence(*_match(*a, **k), NEUTRAL).items()}


def _mirror(robots):
    swap = {"R": "B", "B": "R"}
    return {swap[s[0]] + s[1]: (FIELD_LENGTH - x, y) for s, (x, y) in robots.items()}


CLOSE = {"R1": (DEEP, 2), "B1": (DEEP, 2 + 4 * FT)}


def test_close_on_the_opponents_side_counts_for_the_visitor_only():
    d = _def(CLOSE)
    assert d["R1"] == 40.0 and [d[s] for s in ("R2", "R3", "B1", "B2", "B3")] == [0] * 5


def test_the_same_for_the_other_alliance():
    d = _def(_mirror(CLOSE))
    assert d["B1"] == 40.0 and d["R1"] == 0


def test_further_than_five_feet_does_not_count():
    assert _def({"R1": (DEEP, 2), "B1": (DEEP, 2 + 5.1 * FT)})["R1"] == 0


@pytest.mark.parametrize("x", [NEUTRAL[0] + 0.1, (NEUTRAL[0] + NEUTRAL[1]) / 2])
def test_the_same_distance_in_the_neutral_zone_does_not_count(x):
    assert _def({"R1": (x, 2), "B1": (x, 2 + 4 * FT)})["R1"] == 0


def test_both_must_be_past_the_neutral_zone():
    assert _def({"R1": (NEUTRAL[0] - 0.2, 2), "B1": (NEUTRAL[0] + 0.2, 2)})["R1"] == 0


def test_a_partner_nearby_is_not_defended():
    assert _def({"R1": (DEEP, 2), "R2": (DEEP, 2.5)})["R1"] == 0


def test_a_clock_that_stands_still_does_not_count():
    clock = [[100 + i * FPS, 140 - i] for i in range(20)]   # stops at 20 s for the rest
    assert _def(CLOSE, clock=clock)["R1"] == pytest.approx(19.0, abs=0.1)   # the last value's own second is in the stop


def test_the_clock_that_stands_before_teleop_and_over_a_cut_takes_nothing_from_play():
    m, f = _match(CLOSE, clock=[[0, 140]] + [[130 + i * FPS, 139 - i] for i in range(N // FPS)])      # 2:20 from long before teleop to 1 s into it
    f["tracks_f0"] = 0
    for t in f["tracks"].values():
        t["x"], t["y"], t["status"] = t["x"][:1] * 100 + t["x"], t["y"][:1] * 100 + t["y"], "d" * 100 + t["status"]
    d = close_defence(m, f, NEUTRAL)["R1"]
    assert d["def_s"] == 40.0 and d["usable"] == 1.0
    clock = [[100 + i * FPS, 140 - i] for i in range(10)] + [[400, 130]] + [[490 + i * FPS, 129 - i] for i in range(27)]
    assert _def(CLOSE, clock=clock, cuts=[[415, 475]])["R1"] == 38.0                                      # the two seconds of the cut, nothing beside it


def test_a_robot_seen_all_the_time_counts_however_long_the_clock_stood():
    clock = [[100 + i * FPS, 140 - i] for i in range(15)]
    d = close_defence(*_match(CLOSE, clock=clock), NEUTRAL)["R1"]
    assert d["usable"] == 1.0 and d["def_s"] == pytest.approx(14, abs=0.1)


def test_an_unread_clock_still_counts():
    assert _def(CLOSE, clock=[])["R1"] == 40.0


def test_a_broadcast_stall_is_not_match_time():
    r = close_defence(*_match(CLOSE, cuts=[[400, 700]]), NEUTRAL)["R1"]
    assert r == {"def_s": 30.0, "defd_s": 0.0, "usable": 1.0}


def test_positions_held_over_a_cut_make_nobody_stopped_or_unseen():
    """The tracks hold the last place through a cut; those 14 s with the match around them were 15 s at one place, and a short gap beside it a long one."""
    m, f = _match(CLOSE, cuts=[[400, 820]])
    for t in f["tracks"].values():
        for k in "xy":
            t[k][300:720] = [t[k][299]] * 420
    assert close_defence(m, f, NEUTRAL)["R1"]["def_s"] == 26.0
    for t in f["tracks"].values():
        t["status"] = "d" * 285 + "c" * 435 + "d" * (N - 720)
    assert close_defence(m, f, NEUTRAL)["R1"] == {"def_s": 26.0, "defd_s": 0.0, "usable": 1.0}


def test_gaps_up_to_two_seconds_are_bridged_longer_ones_are_not():
    gap = lambda n: "d" * 300 + "c" * n + "d" * (N - 300 - n)  # noqa: E731
    assert _def(CLOSE, status={"R1": gap(60)})["R1"] == 40.0
    assert _def(CLOSE, status={"R1": gap(90)})["R1"] == 37.0
    assert _def(CLOSE, status={"B1": gap(90)})["R1"] == 37.0      # the opponent must be seen too


def test_a_stopped_robot_does_not_defend_a_moving_one_beside_a_stopped_opponent_does():
    assert _def(CLOSE, still=("R1", "B1"))["R1"] == 0
    wide = {"R1": (DEEP, 2), "B1": (DEEP, 2.6)}
    assert _def(wide, still=("R1",))["R1"] == 0
    assert _def(wide, still=("B1",))["R1"] == 40.0


def test_a_defender_that_holds_its_place_is_not_stopped():
    meta, frames = _match({"R1": (DEEP, 2), "B1": (DEEP, 2.6)}, still=("R1",))
    y = frames["tracks"]["R1"]["y"]
    frames["tracks"]["R1"]["y"] = [v + (1.1 * FT if (i // (12 * FPS)) % 2 else 0) for i, v in enumerate(y)]   # a foot aside every 12 s
    assert close_defence(meta, frames, NEUTRAL)["R1"]["def_s"] == 40.0


def test_seen_in_an_alliance_camera_is_seen():
    assert _def(CLOSE, status={"R1": "c" * N}, pos={"R1": "v" * N})["R1"] == 40.0


def _defd(*a, **k):
    return {s: v["defd_s"] for s, v in close_defence(*_match(*a, **k), NEUTRAL).items()}


def test_the_robot_in_its_own_zone_is_the_defended_one():
    d = _defd(CLOSE)
    assert d["B1"] == 40.0 and [d[s] for s in ("R1", "R2", "R3", "B2", "B3")] == [0] * 5
    d = _defd(_mirror(CLOSE))
    assert d["R1"] == 40.0 and d["B1"] == 0


def test_two_defenders_at_once_count_once_and_one_defender_can_hold_two():
    d = _defd({**CLOSE, "R2": (DEEP, 2 + 6 * FT)})
    assert d["B1"] == 40.0
    d = _defd({**CLOSE, "B2": (DEEP, 2 - 4 * FT)})
    assert d["B1"] == d["B2"] == 40.0


def test_a_stopped_opponent_does_not_defend_and_a_stopped_robot_can_be_defended():
    wide = {"R1": (DEEP, 2), "B1": (DEEP, 2.6)}
    assert _defd(wide, still=("R1",))["B1"] == 0
    assert _defd(wide, still=("B1",))["B1"] == 40.0


def _export(tmp_path, exported_at="t1", **k):
    meta, frames = _match(CLOSE, **k)
    meta["exported_at"] = exported_at
    d = tmp_path / "2026x_qm1"
    d.mkdir(exist_ok=True)
    (d / "meta.json").write_text(json.dumps(meta))
    (d / "frames.json").write_text(json.dumps(frames))
    return d, meta


def test_seen_too_little_is_none_not_zero(tmp_path):
    d, meta = _export(tmp_path, status={"R1": "d" * 480 + "c" * (N - 480), "R2": "d" * 780 + "c" * (N - 780)})
    r = DefenceCache(tmp_path / "c.json").match(d, meta)
    assert r["R1"] is None and r["R2"] == 0


def test_the_cache_reads_a_match_again_only_when_it_was_exported_again(tmp_path):
    d, meta = _export(tmp_path)
    a = DefenceCache(tmp_path / "c.json")
    assert a.match(d, meta)["R1"] == 40.0
    a.save()
    (d / "frames.json").write_text("x" * (d / "frames.json").stat().st_size)   # unreadable: a second look would fail
    b = DefenceCache(tmp_path / "c.json")
    assert b.match(d, meta)["R1"] == 40.0 and (b.new, b.kept) == (0, 1)
    d, meta = _export(tmp_path, "t2", clock=[], status={"B1": "c" * N})
    assert b.match(d, meta)["R1"] == 0 and b.new == 1


def test_a_match_without_frames_has_no_numbers(tmp_path):
    (tmp_path / "m").mkdir()
    assert DefenceCache(tmp_path / "c.json").match(tmp_path / "m", {"id": "m"}) == {}


def test_season_files(tmp_path, monkeypatch):
    from frc_vision_scout import dashboard_season as S
    monkeypatch.setenv("FRC_DEFENCE_CACHE", str(tmp_path / "cache.json"))
    monkeypatch.setenv("FRC_DASH_EXTRAS", "")
    dash = tmp_path / "dash"
    for i, (lv, st) in enumerate((("qm1", None), ("qm2", {"R1": "c" * N}), ("f1m1", None))):
        meta, frames = _match(CLOSE, status=st)
        meta.update(id=f"2026x_{lv}", event_key="2026x", tba_match_key=f"2026x_{lv}", exported_at=str(i),
                    robots={s: {"team": str(n + 1), "alliance": "red" if s[0] == "R" else "blue"} for n, s in enumerate(S.SLOTS)})
        if lv == "f1m1":
            meta["robots"]["R1"]["doubtful"] = True
        (dash / meta["id"]).mkdir(parents=True)
        (dash / meta["id"] / "meta.json").write_text(json.dumps(meta))
        (dash / meta["id"] / "frames.json").write_text(json.dumps(frames))
    S.write_season(dash)
    m, s = (json.loads((dash / f).read_text()) for f in ("season_matches.json", "season.json"))
    at = m["fields"].index("def_s")
    assert [m["matches"][k]["s"][0][at] for k in ("2026x_qm1", "2026x_qm2", "2026x_f1m1")] == [40.0, None, None]
    one = s["teams"]["1"]["events"]["2026x"]
    assert (one["n"], one["def_n"], one["def_s"], one["def_played"]) == (2, 1, 40.0, 1)
    assert s["events"]["2026x"]["defence"] == {"qm": [1, 11], "playoff": [0, 5], "s_match": 15.0} == s["season"]["defence"]
    at = m["fields"].index("defd_s")                         # R1 is unseen in qm2 and withheld in f1m1, B1 is defended by it in the others
    assert [m["matches"][k]["s"][3][at] for k in ("2026x_qm1", "2026x_qm2", "2026x_f1m1")] == [40.0, 0.0, 40.0]
    assert m["matches"]["2026x_f1m1"]["s"][0][at] is None
    four = s["teams"]["4"]["events"]["2026x"]
    assert (four["defd_n"], four["defd_s"], one["defd_n"], one["defd_s"]) == (3, 26.7, 1, 0.0)
    assert s["season"]["defended"] == {"qm": [1, 11], "playoff": [1, 5]} == s["events"]["2026x"]["defended"]
