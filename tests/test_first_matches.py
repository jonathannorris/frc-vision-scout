"""first_matches.py: an event's first matches named again with the whole event's photos; what fails stays as it was. The batch itself is replaced by a stand-in."""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
import first_matches as FM  # noqa: E402

from frc_vision_scout import identity_library as IL  # noqa: E402

EV = "2026aaa"
STANDIN = r'''
import json, os, sys
from pathlib import Path
a = sys.argv; m = a[a.index("--matches") + 1]; o = Path(os.environ["FRC_OUT_DIR"]) / m; d = Path(os.environ["FRC_DASH_DIR"]) / m
assert os.environ["FRC_MATCHER_WHOLE_EVENT"] == "1" and os.environ["CUDA_VISIBLE_DEVICES"] == "" and not Path(os.environ["FRC_NAS_DIR"]).exists()
s = json.loads((o / "status.json").read_text())
if a[a.index("--from") + 1] == "track":
    if m.endswith("qm2"): s["stages"]["shots"] = {"status": "failed", "error": "no luck"}
    else:
        d.mkdir(parents=True); (d / "meta.json").write_text("{}"); (d / "frames.json").write_text(json.dumps({"tracks": {"R1": {"id_state": "CCCU"}}, "pool": os.environ.get("FRC_VIEWS_CAMERA_POOL"), "lib": os.environ.get("FRC_MATCHER_EARLIER_EVENTS"), "own": os.environ.get("FRC_OF_EVENT")}))
        (o / "tracks.csv").write_text("new")
(o / "status.json").write_text(json.dumps(s))
'''


def _root(tmp_path):
    root, pkg = tmp_path / "lane", tmp_path / "pkg" / "frc_vision_scout"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "batch.py").write_text(STANDIN)
    (pkg / "identity_library.py").write_text("# FRC_MATCHER_WHOLE_EVENT")
    (root / "data" / "work" / "models").mkdir(parents=True)
    (root / "data" / "work" / "library_match" / EV).mkdir(parents=True)
    for i in range(1, 5):
        m = f"{EV}_qm{i}"
        for d in (root / "data" / "out" / m, root / "data" / "work" / m, root / "staged" / EV / m):
            d.mkdir(parents=True)
        (root / "data" / "out" / m / "status.json").write_text(json.dumps({"stages": {"track": {"status": "ok"}}}))
        (root / "data" / "out" / m / "tracks.csv").write_text("old")
        (root / "staged" / EV / m / "meta.json").write_text("{}")
        (root / "staged" / EV / m / "frames.json").write_text(json.dumps({"tracks": {"R1": {"id_state": "CUUU"}}}))
    (root / "queue.json").write_text(json.dumps({"python": sys.executable, "env": {"PYTHONPATH": str(tmp_path / "pkg")}, "events": [{"event": EV, "env": {"FRC_OF_EVENT": 7}}, {"event": "2026bbb"}]}))
    (root / "state.json").write_text(json.dumps({"events_done": {EV: {}}}))
    return root


def test_first_matches_are_replaced_and_failures_stay(tmp_path, monkeypatch, capsys):
    root = _root(tmp_path)
    base = tmp_path / "base"
    base.mkdir()
    pd.DataFrame({"event": [EV, "2026zzz", "2026bbb"]}).to_csv(base / "library.csv")
    monkeypatch.setattr(sys, "argv", ["first_matches.py", str(root), "--first", "3", "--base", str(base), "--any-event", "--at-once", "2"])
    FM.main()
    rows = {r["match"]: r for r in csv.DictReader(open(root / "first" / "matches.csv"))}
    assert set(rows) == {f"{EV}_qm{i}" for i in (1, 2, 3)}      # the first three in playing order, of the finished event only
    f = json.loads((root / "staged" / EV / f"{EV}_qm1" / "frames.json").read_text())
    assert f["tracks"]["R1"]["id_state"] == "CCCU" and f["lib"] == "2026bbb,2026zzz"
    assert f["own"] == "7"                                      # the event's own settings count, as in the queue
    assert rows[f"{EV}_qm1"]["C_before"] == "25.0" and rows[f"{EV}_qm1"]["C_after"] == "75.0"
    assert (root / "data" / "out" / f"{EV}_qm1" / "tracks.csv").read_text() == "new"
    assert "CUUU" in (root / "first" / "before" / EV / f"{EV}_qm1" / "frames.json").read_text()
    assert "no luck" in rows[f"{EV}_qm2"]["result"] and (root / "data" / "out" / f"{EV}_qm2" / "tracks.csv").read_text() == "old"
    assert "CUUU" in (root / "staged" / EV / f"{EV}_qm2" / "frames.json").read_text()
    capsys.readouterr()
    FM.main()                                                   # again: only what failed
    assert "1 matches, 1 kept as they were" in capsys.readouterr().out


def test_matches_named_without_photos_are_included(tmp_path, monkeypatch, capsys):
    root = _root(tmp_path)
    for q, code in (("qm3", None), ("qm4", "no_reference")):
        (root / "data" / "out" / f"{EV}_{q}" / "identity.json").write_text(json.dumps({"combined": {"fallback_code": code} if code else {}}))
    done = lambda *a: (monkeypatch.setattr(sys, "argv", ["first_matches.py", str(root), "--first", "1", *a]), FM.main(),      # noqa: E731
                       {r["match"][-3:]: r for r in csv.DictReader(open(root / "first" / "matches.csv"))})[2]
    assert set(done("--only-first")) == {"qm1"}
    assert set(done("--matches", f"{EV}_qm3")) == {"qm1", "qm3"}                 # only the one named, whatever its place and its photos
    rows = done()
    assert set(rows) == {"qm1", "qm3", "qm4"}                                    # by default the one without photos too
    assert rows["qm4"]["result"] == "ok" and rows["qm4"]["no_photos"] == "still"      # the stand-in names nothing: the reason is still there
    f = json.loads((root / "staged" / EV / f"{EV}_qm4" / "frames.json").read_text())
    assert f["pool"] == str(root.resolve() / "data" / "out")                               # borrowed cameras come from the whole event
    capsys.readouterr()
    assert set(done()) == {"qm1", "qm3", "qm4"} and "0 matches" in capsys.readouterr().out


def test_a_version_without_the_switch_is_refused(tmp_path, monkeypatch):
    root = _root(tmp_path)
    old = tmp_path / "old" / "frc_vision_scout"
    old.mkdir(parents=True)
    (old / "identity_library.py").write_text("")
    monkeypatch.setattr(sys, "argv", ["first_matches.py", str(root), "--code", str(tmp_path / "old")])
    with pytest.raises(SystemExit, match="older than this pass"):
        FM.main()


def test_whole_event_switch(tmp_path, monkeypatch):
    base = tmp_path / "base"
    base.mkdir()
    pd.DataFrame(columns=["file", "team", "event", "match", "alliance"]).to_csv(base / "library.csv", index=False)
    np.savez(base / "library.npz", e=np.zeros((0, 4), np.float32))
    s = IL.Store(EV, "m1", tmp_path / "own")
    for i in (1, 2, 3):
        s.write(f"{EV}_qm{i}", pd.DataFrame({"team": [11], "source": "read", "slot0": ["R1"], "frame": [1]}), np.ones((1, 4), np.float32), {})
    lib = lambda: [x for x, _ in IL.Library(EV, {"model_id": "m1", "base_library": str(base)}, as_of=f"{EV}_qm2", store=s).used]      # noqa: E731
    monkeypatch.delenv("FRC_MATCHER_WHOLE_EVENT", raising=False)
    assert lib() == [f"{EV}_qm1"]
    monkeypatch.setenv("FRC_MATCHER_WHOLE_EVENT", "1")
    assert lib() == [f"{EV}_qm1", f"{EV}_qm3"]
