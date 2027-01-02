"""check_event.periods: the balls' bookkeeping of a re-matched match, period by period."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
import check_event as C  # noqa: E402
import together as T  # noqa: E402


def _meta(fuel=30, shots=40, low=False, robots=30, unattributed=5, bar=40, source="alliance_view"):
    al = [{"alliance": a, "period": "total", "counter_balls": bar, "robots_est": robots, "human_player": 5, "unattributed": unattributed} for a in ("red", "blue")]
    rl = [{"slot": s, "alliance": a, "period": "total", "source": source, "shots": None if source == "none" else shots, "attempts_low": low} for s, a in (("R1", "red"), ("B1", "blue"))]
    return {"tables": {"alliance_fuel": al, "robot_launches": rl, "robot_fuel": [{"slot": "R1", "team": 610, "period": "total", "fuel_est": fuel}]}}


def test_good_match():
    bad, look = C.periods(_meta(unattributed=4, robots=31))
    assert not bad and not look


def test_balls_that_do_not_add_up():
    assert "36 balls given out, the bar has 40" in C.periods(_meta(robots=26))[0][0]


def test_more_fuel_than_attempts():
    assert C.periods(_meta(shots=20))[0] == ["610 total: 30 fuel from 20 attempts"]
    assert not C.periods(_meta(shots=20, low=True))[0]      # too few counted: split the old way, and marked


def test_a_robot_that_may_be_absent_has_rows_without_numbers():
    m = _meta(unattributed=4, robots=31)
    for t in ("robot_launches", "robot_fuel"):
        m["tables"][t].append({"slot": "R2", "team": 9, "alliance": "red", "period": "total", "withheld": True})
    assert C.periods(m) == ([], []) and C.fuel(m) == {"610": 30}


def test_what_only_needs_a_look():
    bad, look = C.periods(_meta(source="none"))
    assert not bad and len([x for x in look if "source none" in x]) == 2 and any("without a source" in x for x in look)


def test_fuel_without_a_source_and_an_odd_delay_are_named():
    usual = {"shape": 4.0, "scale_frames": 10.0, "mean_s": 2.8}                      # a spread of 0.67 s
    m = _meta(unattributed=20, bar=200, robots=175)
    assert C.without_source(m, usual) == (0.1, ["40 of 400 fuel without a source"])
    m = _meta(unattributed=5, bar=200, robots=190)
    assert C.without_source(m, usual) == (0.025, []) and C.without_source(m)[1] == []
    assert "spreads by 0.06 s" in C.without_source(m, {"shape": 3.021, "scale_frames": 1.001, "mean_s": 2.619})[1][0]      # 2026onwin_qm9 before the limit
    assert "spreads by 5" in C.without_source(m, usual | {"shape": 1.4, "scale_frames": 136})[1][0]
    assert "fitted again" in C.without_source(m, usual | {"scale_frames": 6.0, "refitted_from_spread_s": 0.058})[1][0]
    assert C.without_source(m, usual | {"mean_s": 1.2})[1] == ["delay to the score bar 1.2 s"]


def test_reads_against_names():
    t = lambda x, state: {"x": [0, 0], "b0": [x, x], "b1": [100, 100], "b2": [x + 50, x + 50], "b3": [140, 140], "id_state": state}      # noqa: E731
    fr = {"tracks_f0": 10, "tracks": {"R1": t(0, "CC"), "R2": t(200, "CU")}}
    meta = {"robots": {"R1": {"team": "610"}, "R2": {"team": "1241"}}}
    q = lambda f, x, team, margin=15: {"frame": f, "box": [x, 340, x + 50, 380], "team": team, "margin": margin, "source": "automatic"}      # noqa: E731 - 240 px lower
    assert C.reads_against_names([q(10, 0, 610), q(11, 0, 610), q(10, 200, 610), q(11, 200, 610), q(10, 200, 4, 5)], meta, fr) == (2, 1)
    assert C.reads_against_names([], meta, fr) == (0, 0)


def test_an_impossible_number_of_attempts_is_a_fault():
    def match(shots):
        return {"tables": {"robot_fuel": [{"team": t, "fuel_est": 40, "period": "total"} for t in (1, 2, 3)],
                           "robot_launches": [{"team": t, "alliance": "red", "period": "total", "shots": shots} for t in (1, 2, 3)]}}
    assert C.per_fuel(match(60)) == {"red": 1.5} and C.per_fuel(match(None)) == {}
    assert C.attempts_odd([C.per_fuel(match(60))] * 8) is None and C.attempts_odd([C.per_fuel(match(136))] * 8).startswith("3.40 attempts per fuel")
    assert C.attempts_odd([C.per_fuel(match(136))] * 3) is None        # too few to judge an event by


def test_notes_of_the_pipeline_itself_are_not_missed(tmp_path):
    fr = {"tracks": {"R1": {"x": []}}, "launches": {"fields": []}}
    for name, row in (("site", {"fuel_est": 3, "range_method": "x", "_lost_teleop": None}), ("new", {"fuel_est": 3})):
        (tmp_path / name).mkdir()
        (tmp_path / name / "meta.json").write_text(json.dumps({"tables": {"robot_fuel": [row]}}))
        (tmp_path / name / "frames.json").write_text(json.dumps(fr))
    assert T.lacking(tmp_path / "site", tmp_path / "new") == ["meta.json: tables.robot_fuel.range_method"]


def test_an_event_has_one_way_of_placing_hidden_robots():
    assert C.places_mixed({"a": True, "b": True}) is None and C.places_mixed({"a": False}) is None and C.places_mixed({}) is None
    assert "2 matches with hidden_places, 1 without (b)" in C.places_mixed({"a": True, "b": False, "c": True})


def test_an_event_made_two_ways_is_a_fault():
    assert C.finders_mixed([{"finder": "neural"}, {"finder": "neural"}, {}]) is None
    assert C.finders_mixed([{"finder": "neural"}, {"finder": "graphics"}, {"finder": "neural"}]) == \
        "the finder ran on graphics in 1 matches and neural in 2 matches"
    assert [C.mac_way({"pictures": {}}, [], "mps"), C.mac_way({"pictures": {}}, ["cosine"], "mps"), C.mac_way(None, [], "mps"), C.mac_way(None, [], "cuda:0"),
            C.mac_way(None, [], None)] == ["neural", "graphics", "graphics", None, None]
    assert C.finders_mixed([{"finder": "neural", "matcher": "neural"}, {"finder": "neural", "matcher": "graphics"}], "matcher") == \
        "the matcher ran on graphics in 1 matches and neural in 1 matches"


def test_peoples_throws_counted_two_ways_in_one_event_are_a_fault():
    from frc_vision_scout.seasons.y2026 import view_launches as VL

    rep = lambda counts, source=VL.SOURCE_FIELD: {"source": source, "throws": {"red": {"counts": counts}, "blue": {"counts": counts}}}      # noqa: E731
    both, one, view = rep(VL.BOTH), rep("field_camera"), rep("alliance_view", VL.SOURCE)
    assert C.throws_mixed({}) is C.throws_mixed({"a": both, "b": both, "c": view}) is C.throws_mixed({"a": one, "c": view}) is None
    assert C.throws_mixed({"a": both, "b": one, "c": both, "d": {"source": VL.SOURCE_FIELD}}) == "people's throws counted in two ways: 2 matches with both counters, 2 without (a, c)"


def test_an_event_made_with_two_versions_is_a_fault():
    old = {("a", "tracks"): None, ("b", "tracks"): None}
    assert C.versions_mixed({}) == C.versions_mixed(old) == C.versions_mixed({("a", "tracks"): "1", ("a", "fuel"): "1", ("b", "tracks"): "1", ("b", "fuel"): "1"}) == []
    assert C.versions_mixed({**old, ("a", "fuel"): "1", ("b", "fuel"): "1"}) == ["look the steps are of different versions: fuel 1, tracks no mark"]
    # one match made again from the detector or the tracks on, the event's fuel all of one version: no fault; an older version of fuel, or three kinds of tracks, is one
    fuel = {(m, step): "2" for m in "abc" for step in ("fuel", "export")}
    assert C.versions_mixed({**fuel, ("a", "tracks"): "2", ("b", "tracks"): None, ("c", "tracks"): None}) == ["look tracks: 1 matches made again from an earlier step on (a), the others older ones"]
    assert C.versions_mixed({**fuel, ("a", "tracks"): "2", ("b", "tracks"): "1", ("c", "tracks"): None})[0].startswith("FAULT tracks")
    assert C.versions_mixed({**fuel, ("a", "tracks"): "1", ("b", "tracks"): None, ("c", "tracks"): None})[0].startswith("FAULT tracks")
    assert [x[:10] for x in C.versions_mixed({**fuel, ("c", "fuel"): "1", ("a", "tracks"): "2", ("b", "tracks"): None, ("c", "tracks"): None})] == ["FAULT fuel", "FAULT trac"]
    assert C.versions_mixed({**old, ("a", "fuel"): "1", ("b", "fuel"): None}) == ["FAULT fuel made with more than one version: 1 in 1 matches (a); no mark in 1 matches (b)"]


def test_the_finder_of_another_screen_is_a_fault():
    from frc_vision_scout import layout as L

    houston = L.COMPOSITES["cmp2026"].as_dict()
    assert C.wrong_finder("2026dal", houston, "models/robot_pose_cmp2026.pt") is None
    assert C.wrong_finder("2026dal", houston, None).startswith("look its screen needs the finder robot_pose_cmp2026.pt, and the record does not say")
    assert C.wrong_finder("2026dal", houston, "models/robot_pose.pt") == "FAULT its screen needs the finder robot_pose_cmp2026.pt, it was made with robot_pose.pt"
    assert C.wrong_finder("2026dal", None, "models/robot_pose.pt") is None and C.wrong_finder("2026dal", None, None) is None


def test_four_events_keep_the_finder_they_were_made_with():
    from frc_vision_scout import layout as L

    screen = L.COMPOSITES["cmp2026_red_left"].as_dict()
    assert set(C.ACCEPTED_FINDERS) == {"2026mosl", "2026tuak", "2026tuhc", "2026tuis5"}
    for e in C.ACCEPTED_FINDERS:
        assert C.wrong_finder(e, screen, "models/robot_pose.pt").startswith("accepted: made with the finder robot_pose.pt, not robot_pose_cmp2026.pt (2 Jan 2027: eight matches")
        assert C.wrong_finder(e, screen, "models/robot_pose_cmp2026.pt") is None
        assert C.wrong_finder(e, screen, "models/other.pt").startswith("FAULT") and C.wrong_finder(e, screen, None).startswith("look")
    assert C.wrong_finder("2026tuak2", screen, "models/robot_pose.pt").startswith("FAULT")
    notes = {"a": ["accepted: x", "look y"], "b": ["accepted: x"], "event": []}
    assert C.accepted_once(notes) == ({"a": ["look y"], "b": [], "event": []}, ["2 matches accepted: x"])


def test_autonomous_fuel_far_from_the_official_count_is_looked_at():
    meta = {"official": {"red": {"auto": 96}, "blue": {"auto": 40}}, "tables": {"alliance_fuel": [dict(alliance=al, period=p, counter_balls=n) for al, p, n in (
        ("red", "auto", 152), ("blue", "auto", 45), ("red", "total", 300), ("blue", "total", 200))]}}
    assert C.autos_off(meta) == ["look red: autonomous fuel 152, official 96"]
    assert C.autos_off(dict(meta, official=None)) == C.autos_off({"tables": {"alliance_fuel": [dict(alliance="red", period="auto")]}, "official": meta["official"]}) == []
