"""dashboard/season_teams.py: the teams of a season without tracking, from saved official results."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
import season_teams  # noqa: E402
import seasons  # noqa: E402
import site_lists  # noqa: E402

from frc_vision_scout import epa  # noqa: E402


def team(n, **more):
    return {"team_number": n, "nickname": f"T{n}", "city": "Toronto", "state_prov": "Ontario", "country": "Canada", "rookie_year": 2000, "address": "Private", **more}


def match(red, blue, r, b, key="2025ona_qm1", elim=False):
    return {"key": key, "elim": elim, "red": {"teams": red, "score": r}, "blue": {"teams": blue, "score": b}}


@pytest.fixture
def saved(tmp_path, monkeypatch):
    A, B = [1, 2, 3], [4, 5, 9970]
    events = [{"key": "2025aaa", "district": "fim", "matches": [match(A, B, 10, 5)]},            # 1 to 5 are guests in Michigan
              {"key": "2025ona", "district": "ont", "matches": [match(A, B, 10, 5), match(B, A, 7, 7)]},
              {"key": "2025oncmp", "district": "ont", "matches": [match([1, 2, 4], [3, 5, 9970], 1, 2)]},
              {"key": "2025arc", "district": None, "matches": [match([1, 6, 7], [8, 9, 10], 50, 60)]},
              {"key": "2025off", "district": None, "matches": [match([1, 6, 7], [8, 9, 11], 50, 60)]}]
    kinds = {"2025aaa": 1, "2025ona": 1, "2025oncmp": 2, "2025arc": 3, "2025off": 99}
    (tmp_path / "events_2025.json").write_text(json.dumps([{"key": k, "event_type": v} for k, v in kinds.items()]))
    (tmp_path / "teams_2025.json").write_text(json.dumps([team(n) for n in (*range(1, 12), 9970)]))
    (tmp_path / "teams_2027.json").write_text(json.dumps([team(7, rookie_year=2027), team(3, country="Israel", city="Haifa", state_prov="HA"), team(5, city=None), team(9985)]))
    (tmp_path / "playoff_winners.json").write_text("{}")
    ratings = {"teams": {n: [n + 0.25, 0] for n in (*range(1, 12), 9970)}}
    monkeypatch.setattr(epa, "rate", lambda year, results: (ratings, events))
    return tmp_path


def test_record_events_district_and_houston(saved):
    d = season_teams.played(saved, 2025, saved)
    rows = {r[0]: dict(zip(d["fields"], r)) for r in d["teams"]}
    assert d["events"] == 4 and set(rows) == set(range(1, 11))          # no placeholder, and not the team that only played off season
    assert rows[1] == {"team": 1, "name": "T1", "place": "Toronto, Ontario", "epa": 1.2, "wins": 2, "losses": 2, "ties": 1, "events": 4, "district": "ont", "houston": 1}
    assert [rows[5][k] for k in ("wins", "losses", "ties", "events", "district", "houston")] == [1, 2, 1, 3, "ont", 0]
    assert rows[8]["district"] is None and rows[8]["houston"] == 1


def test_a_playoff_match_with_equal_scores_goes_to_the_winner_of_the_tiebreak():
    tied = [match([1], [2], 9, 9, k, True) for k in ("sf", "f")]
    assert [season_teams.sides(m, {"sf": "blue", "f": ""}) for m in tied] == [{"red": "losses", "blue": "wins"}, {"red": "ties", "blue": "ties"}]
    assert season_teams.sides(match([1], [2], 9, 9), {}) == {"red": "ties", "blue": "ties"}
    with pytest.raises(KeyError):                # a new tied playoff match whose winner was not asked for
        season_teams.sides(tied[0], {})


def test_registered_teams_only_with_public_fields(saved):
    d = season_teams.registered(saved, 2027)
    assert d["teams"] == [[3, "T3", "Haifa, Israel", 2000], [5, "T5", "Ontario", 2000], [7, "T7", "Toronto, Ontario", 2027]]
    assert "Private" not in json.dumps(d)


def test_an_empty_answer_stops(saved):
    (saved / "teams_2027.json").write_text("[]")
    with pytest.raises(ValueError, match="No teams"):
        season_teams.registered(saved, 2027)


def test_the_lists_go_with_the_calendars_and_a_release_without_them_stops(tmp_path):
    (tmp_path / "lists").mkdir()
    (tmp_path / seasons.MANIFEST).write_text("{}")
    for y in seasons.GAMES:
        (tmp_path / seasons.filename(y)).write_text("{}")
    for y in seasons.TEAM_YEARS[:-1]:
        (tmp_path / seasons.teams_filename(y)).write_text(f'{{"year":{y}}}')
    with pytest.raises(SystemExit, match="lists/teams-2027.json.*run dashboard/season_teams.py"):
        seasons.needed(tmp_path)
    (tmp_path / seasons.teams_filename(2027)).write_text("{}")
    assert set(seasons.needed(tmp_path)) == set(seasons.GAMES)
    made = site_lists.build({"events": {}, "matches": []}, root=tmp_path)
    assert made["lists/teams-2024.json"] == b'{"year":2024}' and "lists/teams-2026.json" not in made
