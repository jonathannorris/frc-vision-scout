"""Tests for robots that may not have played (possible no-show): the export withholds their numbers, the season
aggregate leaves them out of averages, and the stills check picks sensible frames.
Run: python tests/test_noshow_doubt.py (prints ok) or with pytest."""
import json

from frc_vision_scout.dashboard_export import doubt_slots, hidden_slots, throws_note, withhold_doubtful
from frc_vision_scout.dashboard_season import _match_figures, robot_rows, team_stats
from frc_vision_scout.noshow_stills import pick_frames

IDS = {"R1": {"alliance": "red", "team": 111, "method": "auto_read"},
       "R2": {"alliance": "red", "team": 222, "method": "auto_read"},
       "R3": {"alliance": "red", "team": 333, "method": "elimination", "doubtful": True, "doubt_note": "May not.",
              "doubt_reason": "possible_no_show: 333 ..."},
       "B1": {"alliance": "blue", "team": 444, "method": "auto_read"},
       "B2": {"alliance": "blue", "team": 555, "method": "fill"},
       "B3": {"alliance": "blue", "team": 666, "method": "fill"}}


def test_doubt_from_identities_and_from_an_older_identity_json():
    d = doubt_slots(IDS, {})
    assert list(d) == ["R3"] and d["R3"]["note"] == "May not."
    # older outputs: identity.json flags blue (two teams without reads), identities.json has no per-slot mark
    idj = {"alliances": {"blue": {"reasons": ["possible_no_show: 555, 666 weakly tracked ..."],
                                  "no_show": {"possible": True, "evidence": {"teams_without_reads": [666, 555]}}},
                         "red": {"no_show": {"possible": True, "evidence": {"teams_without_reads": [333]}}}}}
    d = doubt_slots(IDS, idj)
    assert sorted(d) == ["B2", "B3", "R3"] and "which one" in d["B2"]["note"]
    assert d["B2"]["reason"].startswith("possible_no_show")
    # an emptied slot is never doubtful; a cleared alliance (possible false) has none
    ids2 = {**IDS, "R3": {"alliance": "red", "team": 333, "absent": True}}
    assert doubt_slots(ids2, {"alliances": {"red": {"no_show": {"possible": False}}}}) == {}


def test_withheld_rows_keep_no_numbers_and_the_alliance_shows_the_balls_in_doubt():
    tables = {"scouting_summary": [{"slot": "R3", "team": 333, "alliance": "red", "total_fuel_est": 12},
                                   {"slot": "R1", "team": 111, "alliance": "red", "total_fuel_est": 30}],
              "robot_fuel": [{"slot": "R3", "team": 333, "alliance": "red", "period": "total", "fuel_est": 12},
                             {"slot": "R3", "team": 333, "alliance": "red", "period": "auto", "fuel_est": 2},
                             {"slot": "R1", "team": 111, "alliance": "red", "period": "total", "fuel_est": 30}],
              "alliance_fuel": [{"alliance": "red", "period": "total", "robots_est": 42},
                                {"alliance": "red", "period": "shift1", "robots_est": 0},
                                {"alliance": "blue", "period": "total", "robots_est": 50}]}
    out = withhold_doubtful(tables, {"R3": {"note": "", "reason": ""}})
    assert out["scouting_summary"][0] == {"slot": "R3", "team": 333, "alliance": "red", "withheld": True}
    assert out["scouting_summary"][1] == tables["scouting_summary"][1]
    assert out["robot_fuel"][1] == {"slot": "R3", "team": 333, "alliance": "red", "period": "auto", "withheld": True}
    af = {(r["alliance"], r["period"]): r for r in out["alliance_fuel"]}
    assert af[("red", "total")]["robots_in_doubt"] == 12 and af[("red", "shift1")]["robots_in_doubt"] == 0
    assert "robots_in_doubt" not in af[("blue", "total")] and af[("red", "total")]["robots_est"] == 42
    assert tables["scouting_summary"][0]["total_fuel_est"] == 12   # the input is not changed


def test_season_leaves_doubtful_robots_out_of_the_averages():
    meta = {"robots": {"R1": {"team": "111", "alliance": "red", "identity_method": "auto_read"},
                       "R3": {"team": "333", "alliance": "red", "doubtful": True}},
            "tables": {"scouting_summary": [{"slot": "R1", "total_fuel_est": 30}, {"slot": "R3", "withheld": True}]}}
    rows = {r["slot"]: r for r in robot_rows(meta)}
    assert rows["R3"].get("doubt") and rows["R3"]["fuel"] is None and not rows["R1"].get("doubt")
    assert rows["R1"]["fuel"] == 30
    fig = _match_figures(meta, list(rows.values()))
    assert fig["doubt"] == ["R3"] and "dnp" not in fig
    assert team_stats([rows["R1"]])["n"] == 1


def test_still_frames_cover_start_peaks_spread_and_end():
    fps, m0, m1 = 30.0, 100, 100 + 150 * 30
    count = {f: 2 for f in range(m0, m1)}
    count[m0 + 40 * 30] = 3          # three seen together once, at 40 s
    count[m0 + 41 * 30] = 3          # and again a second later (too close: one peak there)
    count[m0 + 90 * 30] = 3
    picks = pick_frames(count, m0, m1, fps)
    frames = [f for f, _ in picks]
    reasons = [r for _, r in picks]
    assert reasons[0] == "start" and reasons[-1] == "end" and frames == sorted(frames)
    assert m0 + 40 * 30 in frames and m0 + 90 * 30 in frames and m0 + 41 * 30 not in frames
    assert reasons.count("spread") == 3 and len(picks) == 7
    assert all(b - a >= fps for a, b in zip(frames, frames[1:]))
    # nothing detected at all: still start, three spread frames and end
    assert [r for _, r in pick_frames({}, m0, m1, fps)] == ["start", "spread", "spread", "spread", "end"]


def test_a_robot_that_stood_hidden_is_told_apart(tmp_path):
    robots = {"R3": {"team": 333}, "B3": {"team": "666"}}
    assert hidden_slots({"R3": {}, "B3": {}}, robots, tmp_path) == []                            # no list
    (tmp_path / "no_show_checks.json").write_text(json.dumps({"doubtful": [{"team": 666, "alliance": "blue", "hidden": True}, {"team": 333, "alliance": "red"}]}))
    assert hidden_slots({"R3": {}, "B3": {}}, robots, tmp_path) == ["B3"] and hidden_slots({"R3": {}}, robots, tmp_path) == []


def test_the_note_on_throws_no_camera_shows():
    assert throws_note(["red"]) == {"red": "No camera shows the red human player's throws here, so red robots' auto fuel may be a little too high."}


def test_the_note_on_throws_the_camera_shows_in_part():
    from frc_vision_scout.dashboard_export import throws_partly_note
    assert throws_partly_note(["blue"]) == {"blue": "The camera shows only part of the blue human player's throws here: people may have scored more than shown, and blue robots' auto fuel may be a little too high."}


def test_the_index_says_where_no_camera_shows_a_human_players_throws(tmp_path, monkeypatch):
    from frc_vision_scout import dashboard_export as D

    table = {"2026abc": {"red": {"matches": "all"}, "blue": {"matches": ["qm2"]}}}
    assert D.not_shown("2026abc_qm2", table) == ["red", "blue"] and D.not_shown("2026abc_qm1", table) == ["red"] and D.not_shown("2026xyz_qm1", table) == []
    monkeypatch.setattr(D, "DASH_DIR", tmp_path)
    monkeypatch.setattr(D, "TBA_DASH_DIR", tmp_path / "tba")
    own = {"red": "No camera shows ..."}
    for m, extra in (("2026dal_qm1", {}), ("2026joh_qm1", {}), ("2026onnew_qm1", {"human_throws_not_shown": own}), ("2026onwat_qm1", {}), ("2026utwv_qm1", {}), ("2026utwv_qm2", {"human_throws_partly_shown": {"red": "The camera shows only part ..."}})):      # Houston, Utah: the table; a new one: its own word
        (tmp_path / m).mkdir()
        (tmp_path / m / "meta.json").write_text(json.dumps({"id": m, "event_key": m.split("_")[0], "robots": {}, **extra}))
    idx = D.write_index()
    got = {x["id"]: x.get("human_throws_not_shown") for x in idx["matches"]}
    assert got["2026joh_qm1"] and set(got["2026joh_qm1"]) <= {"red", "blue"} and got["2026onnew_qm1"] == ["red"] and got["2026onwat_qm1"] is None
    assert got["2026utwv_qm1"] == ["red"] and got["2026utwv_qm2"] is None      # its own word on part of the throws goes before the table
    assert idx["notes"]["human_throws_not_shown"].replace("{alliance}", "red").startswith("No camera shows the red human player's throws here")


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_") and not v.__code__.co_argcount:      # those with a folder run in pytest only
            v()
    print("ok")


def test_a_hidden_robot_without_a_track_is_doubtful_not_absent():
    ids = {"R2": {"team": 333, "alliance": "red", "absent": True, "absent_basis": "checked_hidden", "absent_note": "On the field, but hidden.", "note": "why"},
           "B1": {"team": 444, "alliance": "blue", "absent": True, "absent_basis": "checked_list"}}
    assert doubt_slots(ids, {}) == {"R2": {"note": "On the field, but hidden.", "reason": "why"}}


def test_the_numbers_of_a_robot_that_drove_are_left_out_and_nobody_gets_them():
    fuel = [{"slot": s, "alliance": "blue", "period": "total", "fuel_est": n} for s, n in (("B1", 27), ("B2", 43), ("B3", 4))]
    al = [{"alliance": "blue", "period": "total", "counter_balls": 102, "robots_est": 74, "human_player": 26, "unattributed": 2}]
    out = withhold_doubtful({"robot_fuel": fuel, "alliance_fuel": al}, {"B1": {"note": "It drove at first.", "reason": "why"}})
    assert out["robot_fuel"][1:] == fuel[1:] and "fuel_est" not in out["robot_fuel"][0] and out["robot_fuel"][0]["withheld"] is True
    assert out["alliance_fuel"] == [al[0] | {"robots_in_doubt": 27}]
