"""dashboard_library.check_out: the photo exporter replaces its --out folder as a whole, so that must never be the library itself."""
import json

import pytest

from frc_vision_scout import dashboard_library as DL


@pytest.fixture
def lib(tmp_path):
    d = tmp_path / "photos" / "library"
    (d / "2026aa" / "610").mkdir(parents=True)
    (d / "index.csv").write_text("file\n")
    (d / "2026aa" / "610" / "1.png").write_bytes(b"the only copy")
    return d


@pytest.mark.parametrize("out", [".", "2026aa", "..", "../../photos/library", "2026aa/../new"])
def test_the_photos_are_never_replaced(lib, out, capsys):
    before = sorted(str(p) for p in lib.parent.rglob("*"))
    assert DL.main([str(lib), "--out", str(lib / out)]) == 1 and "error: --out" in capsys.readouterr().err
    assert sorted(str(p) for p in lib.parent.rglob("*")) == before


def test_through_a_link_too(lib, tmp_path):
    (tmp_path / "link").symlink_to(lib)
    with pytest.raises(DL.LibraryError, match="same folder"):
        DL.check_out(lib, tmp_path / "link")


def test_only_an_earlier_export_is_replaced(lib, tmp_path):
    out = tmp_path / "site"
    DL.check_out(lib, out)
    out.mkdir()
    DL.check_out(lib, out)
    (out / "holiday.jpg").write_text("mine")
    with pytest.raises(DL.LibraryError, match="no earlier export"):
        DL.check_out(lib, out)
    (out / "index.json").write_text(json.dumps({"matches": []}))      # the dashboard's own data folder
    with pytest.raises(DL.LibraryError, match="no earlier export"):
        DL.check_out(lib, out)
    (out / "index.json").write_text(json.dumps({"library": "x", "counts": {}, "events": [], "jpeg": {}}))
    DL.check_out(lib, out)
    with pytest.raises(DL.LibraryError, match="--backup"):
        DL.check_out(lib, out, out / "old")
