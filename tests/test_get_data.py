"""dashboard/get_data.py: puts an event's ZIP where the local website looks for it, and never writes over an own export. No network."""
import importlib.util
import io
import json
import zipfile
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("get_data", Path(__file__).resolve().parent.parent / "dashboard" / "get_data.py")


@pytest.fixture
def tool(tmp_path, monkeypatch):
    mod = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(mod)
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        for name in ("2026x/README.txt", "2026x/field.json", "2026x/2026x_qm1/meta.json", "2026x/2026x_qm1/frames.json", "2026x/../meta.json"):
            f.writestr(name, name)
    index = {"season": {"file": "season.json"}, "season_matches": {"file": "season_matches.json"}, "events": {"2026x": {"file": "tba/2026x.json"}}}
    site = {"downloads/index.json": json.dumps({"events": {"2026x": {"file": "2026x.zip", "matches": 1}}}).encode(),
            "index.json": json.dumps(index).encode(), "downloads/2026x.zip": z.getvalue()}
    monkeypatch.setattr(mod, "get", lambda path: site.get(path, b"{}"))
    monkeypatch.setattr(mod, "OUT", tmp_path / "dashboard")
    monkeypatch.setattr(mod, "MARK", tmp_path / "dashboard" / "fetched_from_frcscout.txt")
    return mod


def test_files_land_where_the_website_looks(tool, tmp_path):
    tool.main("2026x")
    tool.main("2026x")  # again: over its own files it may write
    out = tmp_path / "dashboard"
    assert (out / "2026x_qm1" / "meta.json").read_text() == "2026x/2026x_qm1/meta.json"
    for name in ("index.json", "field.json", "season.json", "season_matches.json", "tba/2026x.json", "2026x_qm1/frames.json"):
        assert (out / name).is_file()
    assert not (tmp_path / "meta.json").exists() and not (out / "2026x").exists()


def test_own_export_is_left_alone(tool):
    tool.OUT.mkdir()
    (tool.OUT / "index.json").write_text("mine")
    with pytest.raises(SystemExit):
        tool.main("2026x")
    assert (tool.OUT / "index.json").read_text() == "mine"


def test_unknown_event_fetches_nothing(tool):
    with pytest.raises(SystemExit, match="no event"):
        tool.main("2026nope")
    assert not tool.OUT.exists()


def test_an_own_export_made_after_a_download_is_left_alone_too(tool):
    tool.main("2026x")
    (tool.OUT / "index.json").write_text("mine")
    with pytest.raises(SystemExit, match="holds an export"):
        tool.main("2026x")
    assert (tool.OUT / "index.json").read_text() == "mine"


def test_the_mark_of_the_first_version_does_not_give_an_own_export_away(tool):
    tool.main("2026x")
    tool.MARK.write_text("Files here come from frcscout.app (dashboard/get_data.py).\n")
    (tool.OUT / "index.json").write_text("mine")
    with pytest.raises(SystemExit, match="holds an export"):
        tool.main("2026x")
    assert (tool.OUT / "index.json").read_text() == "mine"


def test_a_list_cannot_name_a_file_outside_the_folder(tool, tmp_path):
    with pytest.raises(SystemExit, match="not a file of the site"):
        tool.save("../elsewhere.json")
    assert not (tmp_path / "elsewhere.json").exists()
