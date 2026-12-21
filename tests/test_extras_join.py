"""The season build joins pass / dead-time extras to the site's slots by match and slot, and follows the team when
a later export has put the same teams in other slots (found 21 Dec 2026: 24 rebuilt district matches)."""
from frc_vision_scout.dashboard_season import _join_extras


def _rows(teams):
    return [{"slot": s, "team": t, "alliance": "red" if s.startswith("R") else "blue"} for s, t in teams.items()]


def _x(alliance, team, n):
    return {"alliance": alliance, "team": team, "pass_own": float(n), "pass_own_land": float(n), "dead_s": n / 10}


EXTRAS = {("m", "R1"): _x("red", "111", 1), ("m", "R2"): _x("red", "222", 2), ("m", "R3"): _x("red", "333", 3),
          ("m", "B1"): _x("blue", "610", 4), ("m", "B2"): _x("blue", "555", 5), ("m", "B3"): _x("blue", "7476", 6)}


def _by_team(rows):
    return {r["team"]: (r["xtra"], r["pass_own"]) for r in rows}


def test_same_slots_join_as_before():
    rows = _rows({"R1": "111", "R2": "222", "R3": "333", "B1": "610", "B2": "555", "B3": "7476"})
    _join_extras("m", rows, EXTRAS)
    assert _by_team(rows) == {"111": (True, 1.0), "222": (True, 2.0), "333": (True, 3.0),
                              "610": (True, 4.0), "555": (True, 5.0), "7476": (True, 6.0)}


def test_swapped_slots_follow_the_team():
    rows = _rows({"R1": "111", "R2": "222", "R3": "333", "B1": "7476", "B2": "555", "B3": "610"})
    _join_extras("m", rows, EXTRAS)
    got = _by_team(rows)
    assert got["610"] == (True, 4.0) and got["7476"] == (True, 6.0) and got["555"] == (True, 5.0)


def test_team_not_in_the_file_gets_nothing():
    rows = _rows({"R1": "111", "R2": "222", "R3": "333", "B1": "9999", "B2": "555", "B3": "7476"})
    _join_extras("m", rows, EXTRAS)
    got = _by_team(rows)
    assert got["9999"] == (False, None) and got["7476"] == (True, 6.0)


def test_team_is_never_taken_from_the_other_alliance():
    extras = dict(EXTRAS)
    extras[("m", "R3")] = _x("red", "610", 3)      # a row naming 610 on red must not reach blue's 610
    extras[("m", "B1")] = _x("blue", "444", 4)
    rows = _rows({"R1": "111", "R2": "222", "R3": "333", "B1": "610", "B2": "555", "B3": "7476"})
    _join_extras("m", rows, extras)
    got = _by_team(rows)
    assert got["610"] == (False, None) and got["333"] == (False, None)


def test_rows_without_a_team_in_the_file_keep_the_slot_join():
    extras = {k: {**v, "team": ""} for k, v in EXTRAS.items()}
    rows = _rows({"R1": "111", "R2": "222", "R3": "333", "B1": "7476", "B2": "555", "B3": "610"})
    _join_extras("m", rows, extras)
    assert _by_team(rows)["7476"] == (True, 4.0)


def test_old_style_entries_without_the_team_key_still_join():
    extras = {k: {kk: vv for kk, vv in v.items() if kk != "team"} for k, v in EXTRAS.items()}
    rows = _rows({"R1": "111", "R2": "222", "R3": "333", "B1": "610", "B2": "555", "B3": "7476"})
    _join_extras("m", rows, extras)
    assert _by_team(rows)["610"] == (True, 4.0)


def test_absent_and_doubt_rows_get_nothing():
    rows = _rows({"R1": "111", "R2": "222", "R3": "333", "B1": "610", "B2": "555", "B3": "7476"})
    rows[3]["absent"] = True
    rows[4]["doubt"] = True
    _join_extras("m", rows, EXTRAS)
    got = _by_team(rows)
    assert got["610"] == (False, None) and got["555"] == (False, None)
