import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dashboard"))
import site_lists  # noqa: E402


def index():
    def m(i, t):
        return {"id": i, "event_key": i.split("_")[0], "exported_at": "2026-01-01", "teams": {"R1": t}}

    def p(i):
        return {"match": i, "slot": "R1", "alliance": "red"}
    return {"generated_at": "now", "season_matches": {"file": "season_matches.json", "version": "v1"},
            "matches": [m("2026aa_qm1", "10"), m("2026aa_qm2", "10"), m("2026bb_qm1", "20"), m("2026bb_qm2", "10")],
            "teams": {"10": [p("2026aa_qm1"), p("2026aa_qm2"), p("2026bb_qm2")], "20": [p("2026bb_qm1")]},
            "events": {"2026aa": {"name": "A"}, "2026bb": {"name": "B"}, "2026cc": {"name": "C"}}}


FIGS = {"version": "v1", "fields": ["fuel"], "slots": ["R1"], "matches": {"2026aa_qm1": {"s": [[5]]}, "2026bb_qm1": {"s": [[7]]}}}


def test_the_lists_hold_the_whole_index():
    out = {k: json.loads(v) for k, v in site_lists.build(index(), FIGS).items()}
    start = out[site_lists.START]
    assert start["teams"] == {"10": [3, 0, 1], "20": [1, 1]}
    assert [e["n"] for e in start["events"].values()] == [2, 2, 0]
    assert "matches" not in start and start["season_matches"] == index()["season_matches"]
    assert [m for ek in start["events"] for m in out[f"lists/{ek}.json"]["matches"]] == index()["matches"]
    assert out["lists/2026bb.json"]["figures"]["matches"] == {"2026bb_qm1": {"s": [[7]]}}
    for ek, e in start["events"].items():
        assert e["list"] == {"file": f"lists/{ek}.json", "version": out[f"lists/{ek}.json"]["version"]}


def test_only_the_changed_event_gets_a_new_version():
    a, changed = site_lists.build(index(), FIGS), index()
    changed["matches"][3]["exported_at"] = "2026-02-02"
    b = site_lists.build(changed, FIGS)
    assert {k for k in a if a[k] != b[k]} == {site_lists.START, "lists/2026bb.json"}
    assert a == site_lists.build(index(), FIGS)


def test_numbers_of_another_version_are_refused_and_none_are_fine_without_an_entry():
    with pytest.raises(ValueError):
        site_lists.build(index(), {**FIGS, "version": "v0"})
    held = index()
    del held["season_matches"]
    assert "figures" not in json.loads(site_lists.build(held)["lists/2026aa.json"])


def test_a_match_of_an_unknown_event_is_refused():
    bad = index()
    bad["matches"][0]["event_key"] = "2026zz"
    with pytest.raises(ValueError):
        site_lists.build(bad, FIGS)


def test_only_fuel_goes_in_the_list_including_official_matches_without_video():
    plain = site_lists.build(index(), FIGS)
    assert plain == site_lists.build(index(), FIGS, {"2026aa": {"teams": {}}})
    ratings = {"2026aa": {"event": "2026aa", "matches": {
        "2026aa_qm1": {"10": {"fuel": 0, "epa": 17}, "20": {"fuel": 5.25, "epa": 8}},
        "2026aa_qm3": {"10": {"fuel": 4.56, "epa": 20}},
    }}, "2026bb": {"matches": {"2026bb_qm1": {"20": {"fuel": None, "epa": 2}}}}}
    out = site_lists.build(index(), FIGS, ratings)
    assert {k for k in plain if plain[k] != out[k]} == {site_lists.START, "lists/2026aa.json"}
    aa = json.loads(out["lists/2026aa.json"])
    assert aa["fuel_epa"] == {"2026aa_qm1": {"10": 0, "20": 5.25}, "2026aa_qm3": {"10": 4.56}}
    assert aa["version"] == json.loads(out[site_lists.START])["events"]["2026aa"]["list"]["version"]
    ratings["2026aa"]["matches"]["2026aa_qm3"]["10"]["epa"] += 10
    assert out == site_lists.build(index(), FIGS, ratings)
    ratings["2026aa"]["matches"]["2026aa_qm3"]["10"]["fuel"] += 10
    assert out != site_lists.build(index(), FIGS, ratings)


def test_local_lists_pick_up_ratings_when_rate_replaces_files(tmp_path, monkeypatch):
    import server

    monkeypatch.setattr(server, "DATA_DIR", tmp_path)
    monkeypatch.setattr(server, "_lists", {"of": None, "files": {}})
    (tmp_path / "index.json").write_text(json.dumps(index()))
    (tmp_path / "season_matches.json").write_text(json.dumps(FIGS))
    key = "lists/2026aa.json"
    assert server.site_list(key) == site_lists.build(index(), FIGS)[key]
    folder = tmp_path / "epa"
    folder.mkdir()
    (folder / "2026bb.json").write_text("incomplete")
    row = {"event": "2026aa", "matches": {"2026aa_qm7": {"10": {"epa": 30, "fuel": 17}}}}
    (folder / "2026aa.json").write_text(json.dumps(row))
    assert json.loads(server.site_list(key))["fuel_epa"] == {"2026aa_qm7": {"10": 17}}
    assert "fuel_epa" not in json.loads(server.site_list("lists/2026bb.json"))
    (folder / "new.tmp").write_text('{"event":"2026aa"}')
    (folder / "new.tmp").replace(folder / "2026aa.json")
    assert "fuel_epa" not in json.loads(server.site_list(key))


def test_official_lists_version_only_the_fields_the_pages_read():
    data = index()
    data["events"]["2026aa"]["file"] = "tba/2026aa.json"
    data["season"] = {"file": "season.json", "version": "s"}
    event = {"event": {"name": "A", "type": "Regional"}, "teams": {"10": {"nickname": "Ten", "city": "Home"}},
             "rankings": {"count": 2, "teams": {"10": {"rank": 1, "wins": 1, "losses": 0, "ties": 0}}},
             "matches": [{"key": "2026aa_qm1", "comp_level": "qm", "set": 1, "number": 1, "played": True,
                          "red": {"score": 12}, "blue": {"score": 10}, "winner": "red", "label": "Qual 1"}]}

    def build():
        files = {"season.json": {"version": "s", "teams": {"10": {"season": {"n": 1}}}}, "tba/2026aa.json": event}
        out = site_lists.build(data, FIGS, read=lambda key: json.dumps(files[key]))
        start = json.loads(out[site_lists.START])
        for name, entry in start["summaries"].items():
            assert entry["file"] == f"lists/{name}.json"
            assert json.loads(out[entry["file"]])["version"] == entry["version"]
        return out

    first = build()
    assert json.loads(first["lists/data.json"])["data"]["sheets"][""]["robots"] == 2
    event["generated_at"] = "later"
    assert first == build()
    event["rankings"]["teams"]["10"]["rank"] = 2
    second = build()
    assert {k for k in first if first[k] != second[k]} == {"lists/start.json", "lists/teams.json"}
    event["matches"][0]["red"]["score"] = 15
    third = build()
    assert second["lists/scores.json"] != third["lists/scores.json"]
    assert second["lists/teams.json"] == third["lists/teams.json"]
