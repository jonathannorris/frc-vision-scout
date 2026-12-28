"""A team number the score bar did not show and no schedule gives: a clear error before the tracker starts (2026nyro_qm27)."""
import json

import pytest

from frc_vision_scout import overlay


def _summary(tmp_path, monkeypatch, teams):
    (tmp_path / "overlay_summary.json").write_text(json.dumps({"teams": teams}))
    monkeypatch.setattr(overlay, "out_dir", lambda match_id: tmp_path)


def test_whole_numbers(tmp_path, monkeypatch):
    _summary(tmp_path, monkeypatch, {"red": [4458, 3044, "10223"], "blue": [353, 1511, 340]})
    assert overlay.require_teams("m") == {"red": [4458, 3044, 10223], "blue": [353, 1511, 340]}


def test_gap_is_named(tmp_path, monkeypatch):
    _summary(tmp_path, monkeypatch, {"red": [4458, 3044, None], "blue": [353, 1511, 340]})
    with pytest.raises(overlay.MissingTeams, match="red 3"):
        overlay.require_teams("m")
