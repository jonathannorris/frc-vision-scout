"""EPA ratings worked out here (frc_vision_scout.epa): the update by hand, the starting values, what is left out, the files."""
import json
import types

import pytest

from frc_vision_scout import epa
from frc_vision_scout.dashboard_season import load_statbotics


def side(teams, score, auto=0, tele=0, foul=0, dq=0):
    return {"teams": teams, "dq": dq, "score": score, "foul": foul, "auto_fuel": auto, "teleop_fuel": tele}


def event(key="2026aaa", week=1, district="ont", matches=()):
    return {"key": key, "name": key, "week": week, "district": district, "fetched_at": "2026-12-24T00:00:00+00:00", "matches": list(matches)}


def match(t, red, blue, elim=False, key="2026aaa"):
    return {"key": f"{key}_m{t}", "time": t, "elim": elim, "red": red, "blue": blue}


A, B = [1, 2, 3], [4, 5, 6]


def test_step_falls_from_a_third_to_a_fifth():
    assert [round(epa.step(n), 4) for n in (0, 6, 9, 12, 60)] == [0.3333, 0.3333, 0.2667, 0.2, 0.2]


def test_one_match_by_hand():
    ev = [event(matches=[match(1, side(A, 100, 20, 80), side(B, 40, 10, 20, foul=10))])]
    mean, sd = epa.week_one(ev, 2026)
    assert mean == [65, 15, 50] and sd == 42.43
    start = epa.start_values([], mean, sd)
    S = epa.rate_season(2026, ev, {})
    assert S["teams"][1][0] == pytest.approx(start[0] + (100 - 3 * start[0]) / 3 / 3)
    assert S["teams"][4][0] == pytest.approx(start[0] + (30 - 3 * start[0]) / 3 / 3)
    assert S["teams"][4][1] == pytest.approx(start[1] + (10 - 3 * start[1]) / 3 / 3)


def test_a_playoff_match_counts_a_third_and_does_not_shorten_the_step():
    q = match(1, side(A, 90), side(B, 30))
    one = epa.rate_season(2026, [event(matches=[q])], {})["teams"][1][0]
    ev = [event(matches=[q]), event("2026bbb", 2, matches=[match(9, side(A, 300), side(B, 30), elim=True, key="2026bbb")])]
    S = epa.rate_season(2026, ev, {})
    assert S["teams"][1][0] == pytest.approx(one + (300 - 3 * one) / 3 / 3 / 3)
    assert S["events"]["2026aaa"][1][0] == pytest.approx(one)   # the event keeps what the rating was at its end


def test_rate_writes_every_post_match_rating_in_play_order(tmp_path):
    first = match(1, side(A, 90, 10, 60), side(B, 30, 3, 17))
    second = match(2, side(A, 200, 35, 120), side(B, 35, 5, 10), key="2026bbb")
    skipped = match(3, side(A, 0, dq=3), side(B, 300, 30, 230), elim=True, key="2026bbb")
    last = match(4, side([1, 2, 7], 70, 15, 40), side(B, 180, 20, 140), elim=True, key="2026bbb")
    events = [event(matches=[first]), event("2026bbb", 2, matches=[last, skipped, second])]
    keys = [e["key"] for e in events]
    for e in events:
        epa.write_json(tmp_path / "2026" / f"{e['key']}.json", e)
    epa.write_json(tmp_path / "index.json", {"events": dict.fromkeys(keys)})
    assert epa.main(["rate", "--dash", str(tmp_path), "--results", str(tmp_path)]) == 0

    before = epa.rate_season(2026, events, {}, keep_matches=False)
    views, season = epa.views(2026, before, events, keys)
    assert json.loads((tmp_path / "epa/season_2026.json").read_bytes()) == season
    files = {ek: json.loads((tmp_path / "epa" / f"{ek}.json").read_bytes()) for ek in keys}
    for ek, rating in files.items():
        assert {**rating, "matches": {}} == views[ek]
        final = {team: pair for teams in rating["matches"].values() for team, pair in teams.items()}
        assert final == {team: {"fuel": v["fuel"], "epa": v["epa"]} for team, v in rating["teams"].items()}
    history = files["2026bbb"]["matches"]
    assert list(history) == [second["key"], skipped["key"], last["key"]]
    assert history[skipped["key"]] == history[second["key"]]
    assert history[second["key"]]["1"] != history[last["key"]]["1"]
    assert history[second["key"]]["1"]["fuel"] != history[second["key"]]["1"]["epa"]
    assert set(history[last["key"]]) == {"1", "2", "7", "4", "5", "6"}


def test_left_out_all_fouls_disqualified_and_placeholder_teams():
    q = match(1, side(A, 90), side(B, 30))
    base = epa.rate_season(2026, [event(matches=[q])], {})["teams"]
    for m in (match(2, side(A, 5, foul=5), side(B, 7, foul=7)), match(2, side(A, 0, dq=3), side(B, 200), elim=True),
              match(2, side([1, 2, 9990], 300), side(B, 200))):
        S = epa.rate_season(2026, [event(matches=[q]), event("2026bbb", 2, matches=[m])], {})
        assert S["teams"][1] == base[1] and S["teams"][4] == base[4]


def test_placeholder_teams_stay_in_match_history_only():
    q = match(1, side(A, 90, 10, 60), side(B, 30, 3, 17))
    skipped = match(2, side([1, 9970, 9999], 300), side([4, 9969, 10000], 200))
    away = match(3, side(A, 50), side([7, 8, 9], 100), key="2026bbb")
    events = [event(matches=[q, skipped]), event("2026bbb", 2, "fim", [away])]
    S = epa.rate_season(2026, events, {})
    views, season = epa.views(2026, S, events, ["2026aaa"])
    local = views["2026aaa"]
    teams = A + B + [9969, 10000]
    assert local["status"] == season["status"] == "8 teams"
    assert set(local["teams"]) == set(season["teams"]) == set(map(str, teams))
    for m in (q, skipped):
        assert local["matches"][m["key"]] == {str(t): epa.match_row(S["matches"]["2026aaa"][m["key"]][t])
                                             for t in m["red"]["teams"] + m["blue"]["teams"]}
    assert local["matches"][skipped["key"]]["1"] == local["matches"][q["key"]]["1"]

    def ranks(pool, ratings):
        return {t: i for i, t in enumerate(sorted(pool, key=lambda t: (-ratings[t][0], t)), 1)}

    at = S["events"]["2026aaa"]
    event_rank = ranks(teams, at)
    district = ranks(teams, S["teams"])
    world = ranks(teams + [7, 8, 9], S["teams"])
    for t in teams:
        assert local["teams"][str(t)] == {**epa.row(at[t]), "n": S["event_n"]["2026aaa"][t], "rank": event_rank[t], "of": 8}
        assert season["teams"][str(t)] == {**epa.row(S["teams"][t]), "n": S["n"][t], "rank_w": world[t], "of_w": 11,
                                          "district": "ont", "rank_d": district[t], "of_d": 8}


def test_a_start_leans_on_the_last_two_seasons_and_is_never_below_zero():
    strong, new = epa.start_values([1900, 1800], [60, 15, 45], 40), epa.start_values([], [60, 15, 45], 40)
    assert strong[0] > new[0] and new[0] == pytest.approx(20 - 40 * 0.2)
    assert epa.start_values([500, 500], [60, 15, 45], 40)[0] == pytest.approx(0)


def test_which_events_count():
    e = lambda t, w=0, k="2026aaa": {"key": k, "event_type": t, "week": w}  # noqa: E731
    assert [epa.rated_event(x) for x in (e(0), e(5), e(4, None), e(99), e(0, None), e(99, 3, "2026isrtp"))] == [True, True, True, False, False, True]
    assert (epa.week_of(e(1, 0)), epa.week_of(e(3, None))) == (1, 8)


def test_matches_are_reduced():
    al = lambda ts, s: {"team_keys": [f"frc{t}" for t in ts], "score": s, "dq_team_keys": []}  # noqa: E731
    m = {"key": "2026aaa_qm1", "comp_level": "qm", "time": 5, "match_number": 1, "set_number": 1, "alliances": {"red": al(A, 50), "blue": al(B, 9)},
         "score_breakdown": {"red": {"foulPoints": 5, "hubScore": {"autoPoints": 10, "shift1Points": 20, "endgamePoints": 15}}, "blue": {}}}
    ev = {"key": "2026aaa", "start_date": "2026-03-01"}
    r = epa.slim_matches([m, {**m, "alliances": {"red": al(A, -1), "blue": al(B, -1)}}, {**m, "alliances": {"red": al([1, 2], 3), "blue": al(B, 3)}}], ev)
    assert len(r) == 1 and (r[0]["red"]["auto_fuel"], r[0]["red"]["teleop_fuel"], r[0]["red"]["foul"]) == (10, 35, 5)


def test_the_site_takes_our_files_first_and_statbotics_only_without_them(tmp_path):
    def put(d, v):
        (tmp_path / d).mkdir(exist_ok=True)
        for n in ("2026aaa", "season_2026"):
            (tmp_path / d / f"{n}.json").write_text(json.dumps({"ok": True, "status": "", "fetched_at": "2026-12-24", "teams": {"1": {"epa": v}}}))
    put("statbotics", 7)
    s, season, per = load_statbotics(tmp_path, ["2026aaa"])
    assert (s["source"], season["1"]["epa"], per["2026aaa"]["1"]["epa"]) == ("statbotics.io", 7, 7)
    put("epa", 8)
    s, season, per = load_statbotics(tmp_path, ["2026aaa"])
    assert (s["source"], season["1"]["epa"], per["2026aaa"]["1"]["epa"]) == ("computed", 8, 8)


def test_results_fetched_during_an_event_are_fetched_again_after_it(tmp_path, monkeypatch):
    evs = [{"key": f"2026{k}", "event_type": 0, "week": 1, "start_date": "2026-03-01", "end_date": "2026-03-03"} for k in ("early", "late")]
    asked = []

    class Client:
        has_key, requests, key_problem = True, 0, None

        def __init__(self, **k):
            pass

        def _request(self, path, _):
            asked.append(path)
            return 200, json.dumps(evs if path == "/events/2026" else [path])

    monkeypatch.setattr(epa.tba, "Client", Client)
    monkeypatch.setattr(epa, "slim_matches", lambda ms, ev: ms)
    for k, day in (("early", "2026-03-03T20:00:00+00:00"), ("late", "2026-03-05T08:00:00+00:00")):
        epa.write_json(tmp_path / "2026" / f"2026{k}.json", {"fetched_at": day, "matches": ["had"]})
    assert epa.fetch([2026], tmp_path) == 0
    assert asked == ["/events/2026", "/event/2026early/matches"]
    assert json.loads((tmp_path / "2026" / "2026late.json").read_text())["matches"] == ["had"]


def test_without_a_year_it_is_the_latest_season_with_results(tmp_path, monkeypatch):
    for y in (2025, 2026):
        epa.write_json(tmp_path / str(y) / f"{y}aa.json", {})
    (tmp_path / "2027").mkdir()
    monkeypatch.setattr(epa, "date", types.SimpleNamespace(today=lambda: types.SimpleNamespace(year=2027)))
    seen = []
    monkeypatch.setattr(epa, "rate", lambda year, d: seen.append((year, d)) or (_ for _ in ()).throw(SystemExit(0)))
    with pytest.raises(SystemExit):
        epa.main(["--results", str(tmp_path), "rate"])
    assert seen[0][0] == 2026


def test_the_evening_of_the_last_day_is_not_after_the_event(tmp_path):
    p = tmp_path / "2026casf.json"
    ev = {"key": "2026casf", "end_date": "2026-04-05"}
    for at, done in (("2026-04-06T00:30:00+00:00", False), ("2026-04-06T23:00:00+00:00", False), ("2026-04-07T01:00:00+00:00", True)):      # half past five in San Francisco
        p.write_text(json.dumps({"fetched_at": at}))
        assert epa.whole(p, ev) is done


def test_a_season_rated_in_other_parts_has_no_fuel():
    assert epa.row([10.0, 2.0]) == {"epa": 10.0, "auto": None, "tele": None, "fuel": None}
    assert epa.row([10.0, 2.0, 3.0]) == {"epa": 10.0, "auto": 2.0, "tele": 3.0, "fuel": 5.0}
