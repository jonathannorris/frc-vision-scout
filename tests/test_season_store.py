"""dashboard/season_store.py: what was recorded of a meta.json, when a match is opened again, and a damaged store. The comparison with the full
rebuild over the real matches is `season_store.py check`."""
import importlib.util
import json
import os
import shutil
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("season_store", ROOT / "dashboard" / "season_store.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

META = {"id": "a", "robots": {"R1": {"team": "610", "path": {"x": [1, 2]}}, "R2": {"team": None}}, "tables": {"rows": [{"slot": "R1", "n": 1.5}, {"slot": "R2", "n": 2}]},
        "empty": {}, "list": [1, 2]}


def replay(seen):
    return json.loads(S.packed(S.recorded(seen)), object_hook=S.stored)


def test_only_what_was_read_is_kept_and_the_rest_stops_the_run():
    seen = S.watched(META)
    assert {k: r.get("team") for k, r in seen["robots"].items()} == {"R1": "610", "R2": None}
    assert seen.get("none") is None and [r["n"] for r in seen["tables"]["rows"]] == [1.5, 2] and seen.get("list") == [1, 2] and seen["empty"] == {}
    got = replay(seen)
    assert {k: r.get("team") for k, r in got["robots"].items()} == {"R1": "610", "R2": None}
    assert got.get("none") is None and "none" not in got and [r["n"] for r in got["tables"]["rows"]] == [1.5, 2] and got["empty"] == {}
    assert "path" not in S.packed(S.recorded(seen))
    for ask in (lambda: got.get("id"), lambda: got["robots"]["R1"].get("path"), lambda: got["tables"]["rows"][0]["slot"], lambda: list(got), lambda: len(got), lambda: dict(got),
                lambda: "id" in got):
        with pytest.raises(S.Unrecorded):
            ask()


def site(folder: Path, n=3) -> Path:
    data = folder / "dashboard"
    data.mkdir(parents=True)
    (data / "field.json").write_text(json.dumps({"width": 8.07, "elements": []}))
    for k in range(n):
        d = data / f"2026test_qm{k}"
        d.mkdir()
        (d / "frames.json").write_text(json.dumps({"tracks_f0": 0, "tracks": {"R1": {"x": [0] * 9, "y": [0] * 9, "status": "d" * 9}}}))
        (d / "meta.json").write_text(json.dumps({"robots": {"R1": {"team": str(k)}}}))
    return data


def sizes(data, capsys):
    store = S.Store(data.parent / "store.sqlite")
    got = S.Sizes(data, store, S.Matches(data, store)).whole()
    store.db.close()
    store.lock.close()
    return got["teams"], capsys.readouterr().err


def test_opens_only_what_changed(tmp_path, capsys):
    data = site(tmp_path)
    teams, said = sizes(data, capsys)
    assert set(teams) == {"0", "1", "2"} and "3 of 3" in said
    assert sizes(data, capsys) == (teams, "robot sizes: 0 of 3 matches opened\n")
    meta = data / "2026test_qm1" / "meta.json"
    was = meta.stat()
    meta.write_text(meta.read_text().replace('"1"', '"7"'))       # the same length, and the time set back: the change still shows
    os.utime(meta, ns=(was.st_atime_ns, was.st_mtime_ns))
    teams, said = sizes(data, capsys)
    assert set(teams) == {"0", "7", "2"} and "1 of 3" in said
    os.utime(meta)                                                # the same content: read, but not worked out again
    assert "0 of 3" in sizes(data, capsys)[1]
    (data / "field.json").write_text(json.dumps({"width": 8.0, "elements": []}))
    assert "3 of 3" in sizes(data, capsys)[1]
    shutil.rmtree(data / "2026test_qm0")
    assert set(sizes(data, capsys)[0]) == {"7", "2"}


def test_damage(tmp_path, capsys):
    data, store = site(tmp_path), tmp_path / "store.sqlite"
    teams, _ = sizes(data, capsys)
    db = sqlite3.connect(store)
    db.execute("""UPDATE result SET body = '[["9",5]]' WHERE match = '2026test_qm2'""")
    db.commit()
    db.close()
    got, said = sizes(data, capsys)
    assert got == teams and "1 of 3" in said
    for body in (b"no database", store.read_bytes()[:5000], b""):
        store.write_bytes(body)
        got, said = sizes(data, capsys)
        assert got == teams and "3 of 3" in said
