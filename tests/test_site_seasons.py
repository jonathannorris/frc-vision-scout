"""The calendar uses only saved public fields and the matches actually published."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
import landing_bake  # noqa: E402
import pack  # noqa: E402
import seasons  # noqa: E402
import server  # noqa: E402
import site_lists  # noqa: E402


def match(year):
    return {"event_key": f"{year}aa", "id": f"{year}aa_qm1"}


@pytest.fixture
def answers(tmp_path):
    for year in seasons.GAMES:
        d = {"key": f"{year}ont", "abbreviation": "ont"}
        rows = [{"key": f"{year}aa", "name": "ONT District A Event", "short_name": "A", "address": "Private",
                 "week": 0, "district": d, "event_type": 1, "city": "Montréal", "start_date": f"{year}-03-01"}]
        rows += [{"key": f"{year}bb{i}", "name": "Division", "event_type": i, "parent_event_key": f"{year}aa"}
                 for i in (0, 2, 3, 4, 5, 6, 7, 99, 100, -1)]
        (tmp_path / f"events_{year}.json").write_text(json.dumps(rows))
        (tmp_path / f"districts_{year}.json").write_text(json.dumps([d]))
    return tmp_path


def test_every_official_type_and_only_public_fields(answers):
    index = {"events": {"2027aa": {}}, "matches": [match(2026), match(2026), match(2025)]}
    result = seasons.build(answers, index)
    assert result == seasons.build(answers, index)
    assert len(result) == 6
    manifest = json.loads(result["lists/seasons.json"])
    assert manifest["default"] == 2026
    assert [y["game"] for y in manifest["years"].values()] == ["CRESCENDO", "REEFSCAPE", "REBUILT", None]
    for y, meta in manifest["years"].items():
        events = json.loads(result[f"lists/season-{y}.json"])
        assert meta["events"] == len(events) == 7
        assert {e["event_type"] for e in events.values()} == set(range(7))
        assert meta["tracked"] == int(y in ("2025", "2026"))
        e = events[y + "aa"]
        assert (e["district"], e["week"], e["city"]) == ("ont", 0, "Montréal")
        assert e["tracked"] == bool(meta["tracked"])
        assert events[y + "bb5"]["parent_event_key"] == y + "aa"
    assert b"Private" not in b"".join(result.values())
    search = json.loads(result[seasons.SEARCH])
    assert search["default"] == 2026 and len(search["events"]) == 28
    assert "tracked" not in search["events"]["2026aa"]


def test_refresh_on_local_preview_and_next_export(answers, monkeypatch):
    root = answers / "data"
    data = root / "dashboard"
    data.mkdir(parents=True)
    index = {"events": {"2026aa": {}, "2027aa": {}}, "matches": [match(2026)]}
    (data / "index.json").write_text(json.dumps(index))
    monkeypatch.setattr(server, "DATA_DIR", data)
    monkeypatch.setattr(server, "_lists", {"of": None, "files": {}})
    assert server.site_list(seasons.MANIFEST) is None
    monkeypatch.setattr(sys, "argv", ["seasons.py", str(answers), "--data", str(data), "--out", str(root)])
    seasons.main()
    result = seasons.build(answers, index)
    for k, v in result.items():
        assert (root / k).read_bytes() == v == server.site_list(k)
    assert list(data.iterdir()) == [data / "index.json"]
    old = site_lists.build(index, root=root)
    assert not json.loads(old[seasons.filename(2027)])["2027aa"]["tracked"]
    index["matches"].append(match(2027))
    new = site_lists.build(index, root=root)
    assert json.loads(new[seasons.MANIFEST])["default"] == 2027
    assert json.loads(new[seasons.filename(2027)])["2027aa"]["tracked"]
    assert new[seasons.filename(2026)] == old[seasons.filename(2026)]
    assert json.loads(seasons.build(answers, {"matches": []})[seasons.MANIFEST])["default"] is None


def test_packer_includes_the_same_calendars_as_the_server(answers, monkeypatch):
    root = answers / "data"
    data = root / "dashboard"
    data.mkdir(parents=True)
    index = {"events": {"2026aa": {}}, "matches": [match(2026)]}
    (data / "index.json").write_text(json.dumps(index))
    (root / "lists").mkdir()
    calendars = seasons.build(answers, index)
    for name, body in calendars.items():
        (root / name).write_bytes(body)
    seen = set()
    monkeypatch.setattr(pack.os, "nice", lambda _: None)
    monkeypatch.setattr(pack, "packed", lambda body, out: seen.add(body) or b"packed")
    assert pack.main(["--data", str(data), "--out", str(root / "packed")]) == 0
    assert set(calendars.values()) <= seen


def test_homepage_only_counts_the_latest_tracked_year():
    index = {"events": {"2025aa": {}, "2026aa": {"short_name": "A", "start_date": "2026-03-05"}, "2026iscmp": {}, "2027aa": {}},
             "matches": [match(2025), match(2026), {"event_key": "2026iscmp"}],
             "teams": {"610": [{"match": "2026aa_qm1"}], "1114": [{"match": "2025aa_qm1"}]}}
    one = landing_bake.latest(index)
    assert one["teams"] == {"610"} and len(one["matches"]) == 2
    assert landing_bake.recent_events(one, {"2026aa": {"week": 0}}) == [("2026aa", "A")]
    index["matches"].append(match(2027))
    assert list(landing_bake.latest(index)["events"]) == ["2027aa"]


def test_bad_keys_and_incomplete_snapshots_stop_the_build(answers):
    file = answers / "events_2027.json"
    for key in ("2026aa", "2027../aa", "2027aa"):
        rows = json.loads(file.read_text())
        file.write_text(json.dumps([*rows, {**rows[0], "key": key}]))
        with pytest.raises(ValueError, match="Invalid or duplicate"):
            seasons.build(answers, {"matches": []})
        file.write_text(json.dumps(rows))
    file.write_text("[]")
    with pytest.raises(ValueError, match="No official"):
        seasons.build(answers, {"matches": []})


def test_a_release_without_the_calendars_stops(tmp_path):
    with pytest.raises(SystemExit, match="run dashboard/seasons.py"):
        seasons.needed(tmp_path)
