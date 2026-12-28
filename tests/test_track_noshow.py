"""Tests for the no-show rule (frc_vision_scout.track_noshow). Run: python -m pytest tests  (or python tests/test_track_noshow.py)."""
import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout.track_noshow import (EMPTY_GE3, EMPTY_MAX_SHARE, FLAG_GE3, MAX_SHARE, absent_teams, alliance_presence,
                                           chain_share, checked_doubtful, checked_list, checked_played, decide,
                                           disqualified,
                                           doubt_note, doubtful_teams)

TEAMS = {"red": [111, 222, 333], "blue": [444, 555, 666]}


def _dets(n_frames: int, red_per_frame: list[int], blue: int = 3, conf: float = 0.9) -> pd.DataFrame:
    rows = []
    for f in range(n_frames):
        for _ in range(red_per_frame[f]):
            rows.append((f, 0.95, conf))
        for _ in range(blue):
            rows.append((f, 0.05, conf))
    return pd.DataFrame(rows, columns=["frame", "p_red", "conf"])


def test_presence_counts_frames_with_three_robots():
    red = [3] * 10 + [2] * 90
    p = alliance_presence(_dets(100, red), 0, 99)
    assert p["red"]["ge3"] == 0.1 and p["red"]["ge2"] == 1.0
    assert p["blue"]["ge3"] == 1.0
    # low-confidence detections do not count
    d = _dets(100, red)
    d.loc[d.p_red > 0.5, "conf"] = 0.2
    assert alliance_presence(d, 0, 99)["red"]["ge2"] == 0.0


def test_chain_share():
    assert chain_share({f: 0 for f in range(10, 20)}, 0, 99) == 0.1


def _presence(red_ge3, red_ge2=0.9):
    return {"red": {"ge3": red_ge3, "ge2": red_ge2, "frames": 100}, "blue": {"ge3": 0.8, "ge2": 1.0, "frames": 100}}


def test_a_team_never_seen_is_doubtful_until_someone_looks():
    shares = {111: 0.8, 222: 0.7, 333: 0.1, 444: 0.9, 555: 0.9, 666: 0.9}
    r = decide(_presence(EMPTY_GE3 / 2), TEAMS, {111, 222, 444, 555, 666}, shares)
    assert r["red"]["decision"] == "flag" and r["red"]["absent_team"] is None and r["red"]["doubtful_teams"] == [333]
    assert "possible_no_show" in r["red"]["reason"] and "look at the side view" in r["red"]["reason"]
    assert r["blue"]["decision"] == "none"
    assert r["red"]["basis"] == "unseen" and "disqualified" not in r["red"]["note"]
    # the official record is a hint, not an answer
    r = decide(_presence(EMPTY_GE3 / 2), TEAMS, {111, 222, 444, 555, 666}, shares, dq={"red": {333}})
    assert r["red"]["decision"] == "flag" and r["red"]["doubtful_teams"] == [333] and "lists 333 as disqualified" in r["red"]["note"]


def test_two_unread_teams_never_empty_only_flag():
    shares = {111: 0.8, 222: 0.2, 333: 0.1, 444: 0.9, 555: 0.9, 666: 0.9}
    r = decide(_presence(0.0), TEAMS, {111, 444, 555, 666}, shares)
    assert r["red"]["decision"] == "flag" and r["red"]["absent_team"] is None
    assert "possible_no_show" in r["red"]["reason"]


def test_read_team_or_strong_chain_or_three_robots_seen_is_kept():
    shares = {111: 0.8, 222: 0.7, 333: 0.1, 444: 0.9, 555: 0.9, 666: 0.9}
    # the weak team has a bumper read: present
    assert decide(_presence(0.0), TEAMS, {111, 222, 333, 444, 555, 666}, shares)["red"]["decision"] == "none"
    # the unread team's chain is detected often: present
    strong = {**shares, 333: 0.6}
    assert decide(_presence(0.0), TEAMS, {111, 222, 444, 555, 666}, strong)["red"]["decision"] == "none"
    # three robots seen together now and then: flagged, not emptied
    mid = (EMPTY_GE3 + FLAG_GE3) / 2
    assert decide(_presence(mid), TEAMS, {111, 222, 444, 555, 666}, shares)["red"]["decision"] == "flag"
    # three robots seen together often: nothing
    assert decide(_presence(0.5), TEAMS, {111, 222, 444, 555, 666}, shares)["red"]["decision"] == "none"
    # two robots hardly seen either (camera or detector trouble): flagged, not emptied
    assert decide(_presence(0.0, red_ge2=0.1), TEAMS, {111, 222, 444, 555, 666}, shares)["red"]["decision"] == "flag"


def test_empty_needs_a_weaker_chain_than_the_flag():
    mid = (EMPTY_MAX_SHARE + MAX_SHARE) / 2
    shares = {111: 0.8, 222: 0.7, 333: mid, 444: 0.9, 555: 0.9, 666: 0.9}
    r = decide(_presence(0.0), TEAMS, {111, 222, 444, 555, 666}, shares)
    assert r["red"]["decision"] == "flag" and "not below" in r["red"]["reason"]


def test_a_disqualification_is_named_but_settles_nothing():
    # two unread teams: both stay doubtful; the official record is named
    shares = {111: 0.8, 222: 0.2, 333: 0.6, 444: 0.9, 555: 0.9, 666: 0.9}
    r = decide(_presence(0.02), TEAMS, {111, 444, 555, 666}, shares, dq={"red": {333}})
    assert r["red"]["decision"] == "flag" and r["red"]["doubtful_teams"] == [222, 333] and "basis" not in r["red"]
    assert "lists 333 as disqualified" in r["red"]["note"] and "lists 333 as disqualified" in r["red"]["reason"]
    # a disqualified team with a read played: not named
    r = decide(_presence(0.02), TEAMS, {111, 333, 444, 555, 666}, shares, dq={"red": {333}})
    assert r["red"]["doubtful_teams"] == [222] and "disqualified" not in r["red"]["note"]
    # three robots seen together often: nothing, even when disqualified
    assert decide(_presence(0.5), TEAMS, {111, 444, 555, 666}, shares, dq={"red": {333}})["red"]["decision"] == "none"
    # a whole alliance disqualified (playoffs): says nothing about one robot
    r = decide(_presence(0.02), TEAMS, {111, 444, 555, 666}, shares, dq={"red": {111, 222, 333}})
    assert r["red"]["decision"] == "flag" and "disqualified" not in r["red"]["note"]


def test_listed_team_is_emptied_whatever_the_detector_says():
    shares = {111: 0.8, 222: 0.7, 333: 0.9, 444: 0.9, 555: 0.9, 666: 0.9}
    e = {"team": 333, "checked_by": "a Claude agent", "date": "12 Dec 2026", "method": "four full-size video stills"}
    r = decide(_presence(0.9), TEAMS, {111, 222, 333, 444, 555, 666}, shares, listed={333: e})
    assert r["red"]["decision"] == "empty" and r["red"]["absent_team"] == 333 and r["red"]["basis"] == "checked_list"
    assert "not confirmed by a person" in r["red"]["note"] and "Claude agent" in r["red"]["reason"]
    assert "12 Dec 2026" in r["red"]["note"] and r["blue"]["decision"] == "none"
    r = decide(_presence(0.9), TEAMS, {111, 222, 333, 444, 555, 666}, shares,
               listed={333: {**e, "page_note": "Not on the field (short).", "confirmation": "the owner saw two"}})
    assert r["red"]["note"] == "Not on the field (short)." and "the owner saw two" in r["red"]["reason"]


def test_list_may_name_two_robots_of_an_alliance():
    # 2026cahal qm14: one red robot on the field
    shares = {111: 0.9, 222: 0.1, 333: 0.03, 444: 0.9, 555: 0.9, 666: 0.9}
    e = {"checked_by": "Claude agents", "date": "22 Dec 2026", "method": "nine stills"}
    one = decide(_presence(0.0), TEAMS, {444, 555, 666}, shares, listed={222: {"team": 222, **e}})["red"]
    assert "absent_teams" not in one and list(absent_teams(one)) == [222]                  # one: the record as before
    r = decide(_presence(0.0), TEAMS, {444, 555, 666}, shares,
               listed={222: {"team": 222, **e, "note": "n222"}, 333: {"team": 333, **e, "note": "n333"}})
    a = absent_teams(r["red"])
    assert r["red"]["decision"] == "empty" and list(a) == [222, 333] and "doubtful_teams" not in r["red"]
    assert "n222" in a[222]["reason"] and "n333" in a[333]["reason"] and "team 333" in a[333]["reason"]
    assert "Claude agents" in a[333]["note"] and absent_teams(r["blue"]) == {}
    three = decide(_presence(0.0), TEAMS, {444, 555, 666}, shares, listed={t: {"team": t, **e} for t in (111, 222, 333)})
    assert list(absent_teams(three["red"])) == [111, 222] and "2 per alliance" in three["red"]["reason"]
    # the rule alone never empties two
    r = decide(_presence(0.0), TEAMS, {111, 444, 555, 666}, shares)["red"]
    assert r["decision"] == "flag" and absent_teams(r) == {}


def test_reading_the_official_record_and_the_list():
    with tempfile.TemporaryDirectory() as d:
        m = {"key": "2026x_qm1", "alliances": {"red": {"dq_team_keys": ["frc333"]}, "blue": {"dq_team_keys": []}}}
        (Path(d) / "event__2026x__matches.json").write_text(json.dumps({"data": [m]}))
        info = {"event_key": "2026x", "tba_match_key": "2026x_qm1"}
        assert disqualified(info, Path(d)) == {"red": {333}, "blue": set()}
        assert disqualified({**info, "tba_match_key": "2026x_qm2"}, Path(d)) == {"red": set(), "blue": set()}
        assert disqualified({**info, "disqualified": {"blue": [444]}}, Path(d)) == {"red": set(), "blue": {444}}
        f = Path(d) / "no_show_checks.json"
        assert checked_list(f) == {}
        f.write_text(json.dumps({"absent": [{"team": 6725, "checked_by": "x"}]}))
        assert list(checked_list(f)) == [6725]


def test_flag_names_the_doubtful_teams():
    # one team without a read: that team may not have played
    shares = {111: 0.8, 222: 0.7, 333: 0.1, 444: 0.9, 555: 0.9, 666: 0.9}
    mid = (EMPTY_GE3 + FLAG_GE3) / 2
    r = decide(_presence(mid), TEAMS, {111, 222, 444, 555, 666}, shares)["red"]
    assert r["decision"] == "flag" and r["doubtful_teams"] == [333]
    assert "may not have played" in r["reason"] and "May not have played" in r["note"] and "?" not in r["note"]
    # two teams without reads: the rule cannot tell which is missing, so both are doubtful (the strong chain is a real
    # robot, but its number was not read either)
    shares2 = {111: 0.8, 222: 0.7, 333: 0.1, 444: 0.9, 555: 0.9, 666: 0.9}
    r = decide(_presence(0.0), TEAMS, {111, 444, 555, 666}, shares2)["red"]
    assert r["decision"] == "flag" and r["doubtful_teams"] == [222, 333] and "which one" in r["note"]
    # the other alliance and an emptied alliance carry no doubt
    assert "doubtful_teams" not in decide(_presence(mid), TEAMS, {111, 222, 444, 555, 666}, shares)["blue"]
    e = decide(_presence(0.0), TEAMS, {111, 222, 444, 555, 666}, shares, listed={333: {"team": 333}})["red"]
    assert e["decision"] == "empty" and "doubtful_teams" not in e
    assert doubtful_teams([333, 222]) == [222, 333] and "two" not in doubt_note("red", 1)


def test_played_check_clears_the_flag_and_the_rule_but_not_a_listed_absence():
    shares = {111: 0.8, 222: 0.7, 333: 0.1, 444: 0.9, 555: 0.9, 666: 0.9}
    mid = (EMPTY_GE3 + FLAG_GE3) / 2
    chk = {"alliance": "red", "checked_by": "a Claude agent", "date": "14 Dec 2026", "method": "six stills",
           "note": "three red robots at 40 s"}
    r = decide(_presence(mid), TEAMS, {111, 222, 444, 555, 666}, shares, played={"red": chk})["red"]
    assert r["decision"] == "none" and r["cleared"]["rule_alone"] == "flag" and "not confirmed by a person" in r["reason"]
    assert "doubtful_teams" not in r
    # never seen, and disqualified: the check of the video wins
    r = decide(_presence(0.0), TEAMS, {111, 222, 444, 555, 666}, shares, played={"red": chk}, dq={"red": {333}})["red"]
    assert r["decision"] == "none" and r["cleared"]["rule_alone"] == "flag" and "disqualified" in r["cleared"]["rule_reason"]
    # a team listed as absent wins over a "played" entry for the same alliance
    r = decide(_presence(mid), TEAMS, {111, 222, 444, 555, 666}, shares, played={"red": chk},
               listed={333: {"team": 333}})["red"]
    assert r["decision"] == "empty" and r["absent_team"] == 333 and "doubtful_teams" not in r
    # an alliance without a flag is unchanged by a played entry
    assert decide(_presence(0.5), TEAMS, {111, 222, 444, 555, 666}, shares, played={"red": chk})["red"] == \
        decide(_presence(0.5), TEAMS, {111, 222, 444, 555, 666}, shares)["red"]


def test_reading_the_played_list():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "no_show_checks.json"
        assert checked_played(f) == {}
        f.write_text(json.dumps({"absent": [{"team": 1}], "played": [{"alliance": "blue", "checked_by": "x"},
                                                                     {"alliance": "green"}, "junk"]}))
        assert list(checked_played(f)) == ["blue"] and list(checked_list(f)) == [1]


def test_a_robot_listed_as_doubtful_is_flagged_alone():
    shares = {111: 0.8, 222: 0.7, 333: 0.1, 444: 0.9, 555: 0.9, 666: 0.9}
    e = {"red": [{"team": 333, "alliance": "red", "checked_by": "two Claude agents", "note": "may stand behind the hub"}]}
    # the rule alone would doubt the unread partner as well: only the named team is doubtful
    for ge3, read, rule in ((0.0, {111, 222, 444, 555, 666}, "flag"), (0.0, {111, 444, 555, 666}, "flag"),
                            (0.5, {111, 222, 444, 555, 666}, "none")):
        r = decide(_presence(ge3), TEAMS, read, shares, unsure=e)["red"]
        assert r["decision"] == "flag" and r["doubtful_teams"] == [333] and r["absent_team"] is None, rule
        assert r["reason"].startswith("possible_no_show") and f"gives '{rule}'" in r["reason"] and "not confirmed by a person" in r["reason"]
    # it wins over "played", an absence wins over it, another alliance's and a foreign team's entries change nothing
    r = decide(_presence(0.0), TEAMS, {111, 444, 555, 666}, shares, played={"red": {}}, unsure=e)["red"]
    assert r["decision"] == "flag" and r["doubtful_teams"] == [333]
    r = decide(_presence(0.0), TEAMS, {111, 222, 444, 555, 666}, shares, listed={333: {"team": 333}}, unsure=e)["red"]
    assert r["decision"] == "empty" and r["absent_team"] == 333 and "doubtful_teams" not in r
    plain = decide(_presence(0.0), TEAMS, {111, 222, 444, 555, 666}, shares)
    assert decide(_presence(0.0), TEAMS, {111, 222, 444, 555, 666}, shares, unsure={"red": [{"team": 999}]}) == plain
    assert decide(_presence(0.0), TEAMS, {111, 222, 444, 555, 666}, shares, unsure=e)["blue"] == plain["blue"]


def test_reading_the_doubtful_list():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "no_show_checks.json"
        assert checked_doubtful(f) == {}
        f.write_text(json.dumps({"absent": [{"team": 1}], "doubtful": [{"team": 2, "alliance": "blue"}, {"team": 3}, "junk"]}))
        assert list(checked_doubtful(f)) == ["blue"] and checked_doubtful(f)["blue"][0]["team"] == 2 and list(checked_list(f)) == [1]


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v()
    print("ok")


def test_a_robot_listed_as_hidden_gets_no_track_and_is_no_no_show():
    shares = {111: 0.8, 222: 0.7, 333: 0.1, 444: 0.9, 555: 0.9, 666: 0.9}
    e = {"team": 333, "alliance": "red", "hidden": True, "page_note": "On the field, but it stood still."}
    r = decide(_presence(0.0), TEAMS, {111, 222, 444, 555, 666}, shares, unsure={"red": [e]})["red"]
    assert r["decision"] == "empty" and r["basis"] == "checked_hidden" and list(absent_teams(r)) == [333] and r["note"] == e["page_note"]
    assert "on the field but hidden all match" in r["reason"] and "not having played" not in r["reason"]
    # without a sentence of its own; beside a team nobody could settle both are flagged as before; a team listed as absent wins
    r = decide(_presence(0.0), TEAMS, {111, 222}, shares, unsure={"red": [{"team": 333, "hidden": True}]})["red"]
    assert r["note"].startswith("On the field")
    r = decide(_presence(0.0), TEAMS, {111}, shares, unsure={"red": [e, {"team": 222}]})["red"]
    assert r["decision"] == "flag" and r["doubtful_teams"] == [222, 333]
    r = decide(_presence(0.0), TEAMS, {111}, shares, listed={222: {"team": 222}}, unsure={"red": [e]})["red"]
    a = absent_teams(r)
    assert r["decision"] == "empty" and {t: x["basis"] for t, x in a.items()} == {222: "checked_list", 333: "checked_hidden"}
    assert a[222]["note"].startswith("Not on the field") and a[333]["note"] == e["page_note"] and "hidden all match" in a[333]["reason"]
    r = decide(_presence(0.0), TEAMS, {111, 222}, shares, listed={333: {"team": 333}}, unsure={"red": [e]})["red"]      # one team on both lists: absent wins
    assert list(absent_teams(r)) == [333] and r["basis"] == "checked_list"
    # beside an absent team another one nobody could settle: it stays doubtful
    r = decide(_presence(0.0), TEAMS, {111}, shares, listed={222: {"team": 222}}, unsure={"red": [{"team": 333, "page_note": "May not have played."}]})["red"]
    assert list(absent_teams(r)) == [222] and r["doubt"]["teams"] == [333] and r["doubt"]["note"] == "May not have played."


def test_a_hidden_robot_that_drove_keeps_its_track_and_its_partners_their_numbers():
    """2026nhdur qm22: 1922 scored 19 in auto and stood out of sight from 70 s on; as "hidden" alone its 27 fuel went to a partner (43 > 68)."""
    shares = {111: 0.8, 222: 0.7, 333: 0.3, 444: 0.9, 555: 0.9, 666: 0.9}
    everyone = {111, 222, 333, 444, 555, 666}
    e = {"team": 333, "alliance": "red", "hidden": True, "drove": True, "page_note": "It drove at first."}
    assert decide(_presence(0.3), TEAMS, everyone, shares)["red"]["decision"] == "none"
    r = decide(_presence(0.3), TEAMS, everyone, shares, unsure={"red": [e]})["red"]
    assert r["decision"] == "flag" and absent_teams(r) == {} and r["doubtful_teams"] == [333] and r["note"] == e["page_note"]      # nothing is stitched again
    assert "driving but mostly out of sight" in r["reason"]
    r = decide(_presence(0.3), TEAMS, everyone, shares, unsure={"red": [{"team": 333, "hidden": True, "drove": True}]})["red"]
    assert r["note"].startswith("On the field") and "May not" not in r["note"]
    # without the word, and with it set to false: as before
    for x in ({"team": 333, "hidden": True}, {"team": 333, "hidden": True, "drove": False}):
        r = decide(_presence(0.3), TEAMS, everyone, shares, unsure={"red": [x]})["red"]
        assert r["decision"] == "empty" and list(absent_teams(r)) == [333] and r["basis"] == "checked_hidden"
    # beside an absent robot, and beside one that stood hidden all match: those go, this one stays
    r = decide(_presence(0.3), TEAMS, everyone, shares, listed={222: {"team": 222}}, unsure={"red": [e]})["red"]
    assert list(absent_teams(r)) == [222] and r["doubt"]["teams"] == [333] and r["doubt"]["note"] == e["page_note"]
    r = decide(_presence(0.3), TEAMS, everyone, shares, unsure={"red": [e, {"team": 222, "hidden": True}]})["red"]
    assert list(absent_teams(r)) == [222] and r["basis"] == "checked_hidden" and r["doubt"]["teams"] == [333]


def test_two_robots_out_of_sight_in_one_alliance_each_keep_their_own_story():
    """2026mabos qm45: the page told 5459's story for 5735 too."""
    shares = {111: 0.8, 222: 0.3, 333: 0.3, 444: 0.9, 555: 0.9, 666: 0.9}
    a = {"team": 333, "alliance": "red", "hidden": True, "drove": True, "page_note": "On the field, drove until 0:55.", "note": "at the bump"}
    b = {"team": 222, "alliance": "red", "hidden": True, "drove": True, "page_note": "On the field, drove until 0:46.", "note": "at the trench"}
    r = decide(_presence(0.3), TEAMS, {111, 222, 333, 444, 555, 666}, shares, unsure={"red": [a, b]})["red"]
    assert r["doubtful_teams"] == [222, 333] and r["note"] == a["page_note"]
    assert {t: x["note"] for t, x in r["doubt_each"].items()} == {333: a["page_note"], 222: b["page_note"]}
    assert "at the trench" in r["doubt_each"][222]["reason"] and "at the bump" not in r["doubt_each"][222]["reason"]
    assert all(x["reason"].startswith("possible_no_show") for x in r["doubt_each"].values())
    one = decide(_presence(0.3), TEAMS, {111, 222, 333, 444, 555, 666}, shares, unsure={"red": [a]})["red"]
    assert "doubt_each" not in one


def test_an_unknown_word_in_the_checked_list_is_an_error(tmp_path):
    f = tmp_path / "no_show_checks.json"
    good = {"_doc": "x", "absent": [{"team": 1, "alliance": "red", "checked_by": "a", "date": "d", "method": "m", "confirmation": "c", "page_note": "p", "note": "n"}],
            "played": [{"alliance": "blue", "note": "n"}], "doubtful": [{"team": 2, "alliance": "red", "hidden": True, "drove": True}]}
    f.write_text(json.dumps(good))
    assert list(checked_list(f)) == [1] and list(checked_played(f)) == ["blue"] and checked_doubtful(f)["red"][0]["drove"] is True
    for bad, says in (({"doubtful": [{"team": 2, "alliance": "red", "hidden": True, "droev": True}]}, "droev"), ({"absent": [{"team": 1, "hidden": True}]}, "hidden"),
                      ({"doubtfull": []}, "doubtfull"), ({"doubtful": [{"team": 2, "alliance": "red", "hidden": "yes"}]}, "true or false"),
                      ({"doubtful": [{"team": 2, "alliance": "red", "drove": True}]}, "beside")):
        f.write_text(json.dumps(bad))
        for read in (checked_list, checked_played, checked_doubtful):
            with pytest.raises(ValueError, match=says):
                read(f)
    assert checked_list(tmp_path / "none.json") == {} and checked_doubtful(tmp_path / "none.json") == {}
