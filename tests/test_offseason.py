"""dashboard/offseason.py, and the scripts that must keep off-season events out of the season's numbers."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
import landing_bake  # noqa: E402
import offseason  # noqa: E402
import site_lists  # noqa: E402
import sitemap  # noqa: E402

OFF = {"name": "Made-up Invitational ", "short_name": "Made-up", "start_date": "2026-10-10", "end_date": "2026-10-11", "offseason": True, "unofficial_teams": [150]}


def row(match, slot="R1"):
    return {"match": match, "slot": slot, "alliance": "red"}


def index():
    teams = {"R1": "610", "R2": "9980"}
    return {"generated_at": "x", "events": {"2026aa": {"name": "Aa Regional", "short_name": "Aa", "start_date": "2026-03-05", "end_date": "2026-03-07"}, "2026zz": dict(OFF)},
            "matches": [{"id": f"{e}_qm1", "event_key": e, "tba_match_key": f"{e}_qm1", "exported_at": "x", "teams": teams} for e in ("2026aa", "2026zz")],
            "teams": {"610": [row("2026aa_qm1"), row("2026zz_qm1")], "9980": [row("2026zz_qm1", "R2")], "12000": [row("2026zz_qm1", "R3")]}}


def test_what_is_off_season_and_who_is_no_official_team():
    for e in ({"offseason": True}, {"event_type": 99}, {"event_type": 100}, {"type": "Offseason"}, {"type": "Preseason"}):
        assert offseason.is_offseason(e)
    for e in (None, {}, {"type": "Regional"}, {"event_type": 0}, {"offseason": False, "event_type": 99}):
        assert not offseason.is_offseason(e)
    assert [t for t in ("150", 9970, "9999", "610B", "610", "10000", "9969") if offseason.is_unofficial_team(t, OFF)] == ["150", 9970, "9999", "610B"]
    assert not offseason.is_unofficial_team("9980", {}) and not offseason.is_unofficial_team("9980", None)


def test_the_first_list_counts_official_matches_and_names_every_event():
    start = json.loads(site_lists.build(index())["lists/start.json"])
    events = list(start["events"])
    assert {t: [n, *(events[i] for i in at)] for t, (n, *at) in start["teams"].items()} == {
        "610": [1, "2026aa", "2026zz"], "9980": [0, "2026zz"], "12000": [0, "2026zz"]}
    assert start["events"]["2026zz"]["offseason"] is True and start["events"]["2026zz"]["unofficial_teams"] == [150]


def test_the_sitemap_has_the_event_but_no_page_for_a_number_that_is_no_team():
    paths = sitemap.paths(index(), {2026: {"2026aa": {}}})
    assert {"/event/2026zz", "/match/2026zz_qm1", "/team/610", "/team/12000"} <= set(paths) and "/team/9980" not in paths


def test_the_homepage_counts_the_season_and_lists_the_event():
    one = landing_bake.latest(index())
    assert [m["id"] for m in one["matches"]] == ["2026aa_qm1"] and one["teams"] == {"610"} and list(one["events"]) == ["2026aa"]
    assert landing_bake.recent_events(one, {"2026aa": {"week": 0}}) == [("2026zz", "Made-up Invitational"), ("2026aa", "Aa")]
    card = landing_bake.event_card("2026zz", "Made-up Invitational", index(), {"matches": []}, {"2026aa": {"week": 0}})
    assert "Off-season" in card and "Week" not in card
