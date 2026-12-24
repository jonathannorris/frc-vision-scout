"""hosting/add_event.py: a new event gets its ratings on the first run, before the index lists it."""
import importlib.util
import json
from pathlib import Path

from frc_vision_scout import epa

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("add_event", ROOT / "hosting" / "add_event.py")
add_event = importlib.util.module_from_spec(spec)
spec.loader.exec_module(add_event)


def test_a_new_event_is_rated_with_the_ones_in_the_index(tmp_path, monkeypatch):
    (tmp_path / "index.json").write_text(json.dumps({"events": {"2026aa": {}, "2025zz": {}}}))
    asked, rated = [], []
    monkeypatch.setattr(epa, "fetch", lambda years: asked.append(years) or 0)
    monkeypatch.setattr(epa, "rate", lambda year: ({}, []))
    monkeypatch.setattr(epa, "views", lambda y, s, e, keys: (rated.append(keys) or {k: {"ok": True} for k in keys}, {"teams": {}}))
    add_event.write_ratings(["2026bb"], tmp_path, offline=False)
    assert asked == [[2026]] and rated == [["2026aa", "2026bb"]]
    assert sorted(p.name for p in (tmp_path / "epa").iterdir()) == ["2026aa.json", "2026bb.json", "season_2026.json"]
    add_event.write_ratings(["2026bb"], tmp_path, offline=True)
    assert asked == [[2026]]
