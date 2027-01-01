"""experiments/pc_rematch/all_starts.py: one small picture of every match, from a folder or from the archive."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("all_starts", Path(__file__).parents[1] / "experiments/pc_rematch/all_starts.py")
starts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(starts)


def test_order_of_the_matches(tmp_path):
    for n in ("2026xx_f1m1.mp4", "2026xx_qm10.mp4", "2026xx_sf2m1.webm", "2026xx_qm9.mkv", "2026xx_qm9.jpg", "._2026xx_qm9.mkv", "notes.mp4"):
        (tmp_path / n).touch()
    assert [p.stem.split("_")[1] for p in starts.videos(tmp_path)] == ["qm9", "qm10", "sf2m1", "f1m1"]


def test_where_the_videos_are(tmp_path, monkeypatch):
    monkeypatch.setattr(starts, "PLACES", [tmp_path])
    (tmp_path / "2026xx - Some Event").mkdir()
    assert starts.folder("2026xx").name == "2026xx - Some Event" and starts.folder(str(tmp_path)) == tmp_path
    with pytest.raises(SystemExit):
        starts.folder("2026x")
