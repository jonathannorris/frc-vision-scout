"""tba.match_input: a match folder with a name of its own says which match of The Blue Alliance it is."""
import json

import pytest

from frc_vision_scout import tba


class Client:
    log: list = []

    def get(self, path):
        m = {"key": "2026aa_qm7", "score_breakdown": {"red": {}}, "alliances": {a: {"team_keys": [f"frc{i}"] * 3} for i, a in enumerate(("red", "blue"), 1)}}
        return [m] if path.endswith("/matches") else m


@pytest.fixture
def out(tmp_path, monkeypatch):
    monkeypatch.setattr(tba, "OUT_DIR", tmp_path)
    monkeypatch.setattr(tba, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(tba, "print_log", lambda c: None)
    return tmp_path


@pytest.mark.parametrize("mid,said", [("test_clip", "2026aa_qm7"), ("qm8", "2026aa_qm7"), ("2026aa_qm7", None), ("qm7", None), (None, None)])
def test_the_folder_leads_back_to_its_match(out, mid, said):
    assert tba.match_input(Client(), "2026aa", "qm7", mid, False) == 0
    d = json.loads((out / (mid or "qm7") / "match.json").read_text())
    assert d.get("tba_match_key") == said and tba.match_key_for(mid or "qm7", d) == "2026aa_qm7"


def test_an_older_file_gets_the_key_and_a_different_one_is_named(out, capsys):
    p = out / "test_clip" / "match.json"
    p.parent.mkdir()
    p.write_text(json.dumps({"event_key": "2026aa", "teams": {"red": [1] * 3, "blue": [2] * 3}}))
    assert tba.match_input(Client(), "2026aa", "qm7", "test_clip", False) == 0
    d = json.loads(p.read_text())
    assert d["tba_match_key"] == "2026aa_qm7"
    p.write_text(json.dumps({**d, "tba_match_key": "2026aa_qm9"}))
    assert tba.match_input(Client(), "2026aa", "qm7", "test_clip", False) == 3
    assert json.loads(p.read_text())["tba_match_key"] == "2026aa_qm9" and "tba_match_key" in capsys.readouterr().out
