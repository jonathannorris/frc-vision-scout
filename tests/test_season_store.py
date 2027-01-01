"""dashboard/season_store.py: what was recorded of a meta.json, when a match is opened again, and a damaged store. The comparison with the full
rebuild over the real matches is `season_store.py check`."""
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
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


def edit_unseen(p: Path, old: str, new: str) -> None:
    """written in place, the same size, and the time set back"""
    was = p.stat()
    with open(p, "r+b") as f:
        body = f.read().replace(old.encode(), new.encode())
        assert len(body) == was.st_size
        f.seek(0)
        f.write(body)
    os.utime(p, ns=(was.st_atime_ns, was.st_mtime_ns))


def cloned(tmp_path: Path, capsys) -> tuple[Path, Path]:
    data = site(tmp_path)
    for d in data.glob("2026*"):                                  # big enough for blocks of their own
        meta = json.loads((d / "meta.json").read_text())
        (d / "meta.json").write_text(json.dumps({**meta, "pad": "x" * 50000}))
    sizes(data, capsys)
    if subprocess.run(["cp", "-cpR", str(data), str(tmp_path / "clone")], stderr=subprocess.DEVNULL).returncode:
        pytest.skip("no clones here")
    return data, tmp_path / "clone"


def test_a_clone_that_took_the_place_of_the_original_is_known_by_its_own_inode(tmp_path, capsys):
    data, clone = cloned(tmp_path, capsys)
    shutil.rmtree(data)
    clone.rename(data)
    assert "0 of 3" in sizes(data, capsys)[1]
    edit_unseen(data / "2026test_qm1" / "meta.json", '"team": "1"', '"team": "7"')
    teams, said = sizes(data, capsys)
    assert set(teams) == {"0", "7", "2"} and "1 of 3" in said


def test_a_trial_in_a_clone_does_not_make_the_store_forget_the_original(tmp_path, capsys):
    data, clone = cloned(tmp_path, capsys)
    store = S.Store(data.parent / "store.sqlite")
    assert "0 of 3" in (S.Sizes(clone, store, S.Matches(clone, store)).whole() and capsys.readouterr().err)
    store.db.close()
    store.lock.close()
    shutil.rmtree(clone)
    edit_unseen(data / "2026test_qm1" / "meta.json", '"team": "1"', '"team": "7"')
    teams, said = sizes(data, capsys)
    assert set(teams) == {"0", "7", "2"} and "1 of 3" in said


def test_which_matches_count_for_the_sizes_is_asked_of_robot_sizes(tmp_path):
    data = site(tmp_path)
    store = S.Store(data.parent / "store.sqlite")
    part = S.Sizes(data, store, S.Matches(data, store))
    every = part.plain.folders
    part.plain.folders = lambda src: [d for d in every(src) if d.name != "2026test_qm1"]
    assert set(part.whole()["teams"]) == {"0", "2"}


@pytest.mark.parametrize("what", ["types", "index", "export", "fill"])
def test_a_store_found_wrong_stops_every_release(tmp_path, what):
    data, store = site(tmp_path), tmp_path / "store.sqlite"
    (tmp_path / "store.sqlite.wrong").write_text("2026test_qm1: robot sizes")
    with pytest.raises(SystemExit, match="Nothing was changed. Run `season_store.py rebuild` first"):
        S.main([what, "--data", str(data), "--store", str(store), "--out", str(tmp_path / "out")])
    assert not (tmp_path / "out").exists()


def test_the_index_is_not_replaced_when_the_robot_sizes_cannot_be_read(tmp_path, monkeypatch):
    data = site(tmp_path)
    (data / "index.json").write_text("the old one")

    class NoSizes:
        def __init__(self, *a):
            pass

        def whole(self):
            return {n: b'{"matches":[]}' for n in S.RESULTS}
    monkeypatch.setattr(S, "Index", NoSizes)
    with pytest.raises(SystemExit, match="no robot sizes"):
        S.main(["index", "--data", str(data), "--store", str(tmp_path / "store.sqlite")])
    assert (data / "index.json").read_text() == "the old one"


def test_every_match_has_its_turn_in_the_daily_check():
    names = [f"2026test_qm{k}" for k in range(500)]
    parts = [S.in_turn(names, day) for day in range(3, 3 + S.PARTS)]
    assert sorted(m for p in parts for m in p) == sorted(names) and all(25 < len(p) < 80 for p in parts)


def test_an_off_season_match_is_in_the_store_and_in_no_size(tmp_path, capsys):
    data = site(tmp_path)
    for k, mark in (("2026test_qm1", {"offseason": True}), ("2026iri_qm1", {}), ("2026test_qm3", {"event_key": "2026cc"})):
        (data / k).mkdir(exist_ok=True)
        shutil.copy(data / "2026test_qm0" / "frames.json", data / k)
        (data / k / "meta.json").write_text(json.dumps({"robots": {"R1": {"team": "9"}}, **mark}))
    teams, said = sizes(data, capsys)
    assert set(teams) == {"0", "2"} and "5 of 5" in said
    store = S.Store(tmp_path / "other.sqlite")
    assert teams == S.Sizes(data, store, S.Matches(data, store)).plain.team_types(data)["teams"]
    assert sizes(data, capsys) == (teams, "robot sizes: 0 of 5 matches opened\n")
