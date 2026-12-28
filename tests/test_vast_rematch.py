"""experiments/vast_rematch: the lane builder and the folders it makes for the season queue on a rented machine."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1] / "experiments" / "vast_rematch"
pytestmark = pytest.mark.skipif(not HERE.is_dir(), reason="without the experiments folder")


def load(name, monkeypatch, base):
    monkeypatch.setenv("FVS_BASE", str(base))
    spec = importlib.util.spec_from_file_location(f"vast_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def queue_json(tmp_path, **extra):
    ev = [{"event": "2026aaa", "matches": [f"2026aaa_qm{i}" for i in range(1, 6)], "seed_from": "/home/someone/x", "pack": True, "hold": "GO"},
          {"event": "2026bbb", "run": "2026bbb-v4", "matches": ["2026bbb_qm1", "2026bbb_qm2"], "seed_from": "/home/someone/y", "seed_until": "calibration"},
          {"event": "2026ccc", "matches": ["2026ccc_qm1"], "library_from": "/home/someone/z"}, {"event": "2026ddd", "matches": ["2026ddd_qm1"], **extra}]
    (tmp_path / "queue.json").write_text(json.dumps({"events": ev}))
    return tmp_path / "queue.json"


def test_events_stay_whole_and_are_dealt_out(tmp_path, monkeypatch):
    M = load("make_lanes", monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["x", "--queue", str(queue_json(tmp_path)), "--machines", "2", "--to", str(tmp_path / "s")])
    M.main()
    a, b = (json.loads((tmp_path / "s" / f"m{i}.json").read_text())["lanes"] for i in (1, 2))
    assert [x["name"] for x in a] == ["2026aaa"] and sorted(x["name"] for x in b) == ["2026bbb-v4", "2026ddd"]
    e = a[0]["events"][0]
    assert len(e["matches"]) == 5 and e["seed_from"] == "{base}/seeds/2026aaa" and not {"pack", "hold"} & set(e)


def test_a_place_on_the_pc_is_refused(tmp_path, monkeypatch):
    M = load("make_lanes", monkeypatch, tmp_path)
    q = queue_json(tmp_path, env={"FRC_VIEWS_CAMERA_POOL": "/home/someone/pool"})
    monkeypatch.setattr(sys, "argv", ["x", "--queue", str(q), "--machines", "1", "--to", str(tmp_path / "s")])
    with pytest.raises(SystemExit, match="FRC_VIEWS_CAMERA_POOL"):
        M.main()


def test_lane_folder_is_a_season_queue(tmp_path, monkeypatch):
    from frc_vision_scout.season_queue import DEFAULTS, Queue

    R = load("make_roots", monkeypatch, tmp_path)
    spec = {"lanes": [{"name": "2026aaa", "detector": "robot_pose_v4_20261222.pt", "env": {"FRC_VIEWS_TAGS": "normal"},
                       "events": [{"event": "2026aaa", "matches": ["2026aaa_qm1"], "seed_from": "{base}/seeds/2026aaa"}]}]}
    (tmp_path / "lanes.json").write_text(json.dumps(spec))
    R.main(str(tmp_path / "lanes.json"), str(tmp_path / "lanes"))
    root = tmp_path / "lanes" / "2026aaa"
    q = json.loads((root / "queue.json").read_text())
    assert set(q) <= set(DEFAULTS) | {"wait_poll_s"} and not q["kernel_log"]
    assert q["events"][0]["seed_from"] == f"{tmp_path}/seeds/2026aaa"
    assert q["env"]["FRC_VIEWS_TAGS"] == "normal" and q["env"]["FRC_GPU_SHARED"] == 1 and q["env"]["FRC_HEADINGS"] == 1 and (root / "data/work/models/headings").is_symlink()
    assert "/home/someone" not in json.dumps(q) and Queue(root).lock.path == root / "gpu-lock"
    assert (root / "data/work/models/robot_pose.pt").readlink().name == "robot_pose_v4_20261222.pt"


def test_a_lane_waits_for_its_videos(tmp_path, monkeypatch):
    L = load("run_lanes", monkeypatch, tmp_path)
    root = tmp_path / "lanes" / "a"
    root.mkdir(parents=True)
    (root / "queue.json").write_text(json.dumps({"events": [{"event": "2026aaa", "matches": ["2026aaa_qm1", "2026aaa_qm2"]}]}))
    v = tmp_path / "videos" / "2026aaa"
    v.mkdir(parents=True)
    (v / "2026aaa_qm1.mp4").write_bytes(b"x")
    (v / "2026aaa_qm2.webm.part").write_bytes(b"x")
    assert not L.here(root)
    (v / "2026aaa_qm2.webm.part").rename(v / "2026aaa_qm2.webm")
    assert L.here(root)


def export(folder, tracks, teams):
    """A tiny meta.json + frames.json: tracks {slot: [(x, y, state, grade), ...]}."""
    folder.mkdir(parents=True)
    T = {s: {"x": [p[0] for p in v], "y": [p[1] for p in v], "sp": [0.5] * len(v), "status": "".join(p[2] for p in v), "pos_state": "".join(p[2] for p in v),
             "id_state": "".join(p[3] for p in v)} for s, v in tracks.items()}
    n = len(next(iter(tracks.values())))
    fr = {"fps": 30.0, "frames": n, "tracks_f0": 0, "tracks_f1": n - 1, "tracks": T, "fuel": {"R1": [[0, 0]]}, "overlay": {"shift_num": [[0, 1]]},
          "launches": {"fields": ["target"], "rows": [["own_hub"]] * 50}}
    al = [{"alliance": a, "period": "total", "counter_balls": 50, "robots_est": 50, "human_player": 0, "unattributed": 0} for a in ("red", "blue")]
    meta = {"robots": {s: {"team": t, "identity_method": "auto_read"} for s, t in teams.items()}, "tables": {"alliance_fuel": al}, "final": {},
            "events": {"match_start": 0, "teleop_start": 10, "match_end": n}, "official": {"red": {"auto": 0, "teleop": 50}, "blue": {"auto": 0, "teleop": 50}}}
    (folder / "frames.json").write_text(json.dumps(fr))
    (folder / "meta.json").write_text(json.dumps(meta))
    return folder


SIX = {s: [(2.0 + 2 * i, 4.0, "d", "C")] * 300 for i, s in enumerate(("R1", "R2", "R3", "B1", "B2", "B3"))}
TEAMS = dict(zip(SIX, (101, 102, 103, 201, 202, 203)))


def test_quality_check_names_what_is_wrong(tmp_path, monkeypatch):
    Q = load("quality_check", monkeypatch, tmp_path)
    lim = {"length": {"*": 10.0}, "limits": {"unknown": {"*": 0.4}, "seen": {"*": 0.7}}}
    good = Q.measure(export(tmp_path / "2026aaa_qm1", SIX, TEAMS))
    assert Q.suspicious([good], lim) == [] and good["match_s"] == 10.0 and good["seen"] == 1.0
    bad = {**SIX, "R1": [(2.0, 4.0, "c", "U")] * 300, "B3": SIX["B2"]}
    r = Q.suspicious([Q.measure(export(tmp_path / "2026aaa_qm2", bad, TEAMS))], lim)[0]
    assert "under 15 %" in r["why"] and "robot(s) in sight" in r["why"]
    assert Q.measure(tmp_path / "2026aaa_qm3")["files_missing"] == 1
    del bad["B3"]
    r = Q.suspicious([Q.measure(export(tmp_path / "2026aaa_qm4", bad, TEAMS))], lim)[0]
    assert "without a track" in r["why"] and r["points"] >= 3


def test_a_robot_without_a_place_is_not_seen(tmp_path, monkeypatch):
    Q = load("quality_check", monkeypatch, tmp_path)
    r = Q.measure(export(tmp_path / "2026aaa_qm1", {**SIX, "R1": SIX["R1"][:30] + [(None, None, "-", "U")] * 270}, TEAMS))
    assert r["seen_worst"] == 0.1 and r["maybe_absent"] == 1


def test_renamed_finds_a_swap_and_only_that(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    G = load("together", monkeypatch, tmp_path)
    a = export(tmp_path / "a" / "2026aaa_qm1", SIX, TEAMS)
    other = {**SIX, "R1": SIX["R1"][:100] + SIX["R2"][:60] + SIX["R1"][:140], "R2": SIX["R2"][:100] + SIX["R1"][:60] + SIX["R2"][:140]}
    b = export(tmp_path / "b" / "2026aaa_qm1", other, TEAMS)
    assert G.renamed("2026aaa_qm1", a, a) == []
    r = G.renamed("2026aaa_qm1", a, b)
    assert {(x["name_a"], x["name_b"]) for x in r} == {(101, 102), (102, 101)} and all(x["seconds"] == 2.0 and x["grade_b"] == "C" for x in r)
    assert G.lacking(a, b) == []


def test_both_arms_run_the_same_matches(tmp_path, monkeypatch):
    G = load("together", monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["x", "lanes", str(HERE / "together_matches.json"), "--to", str(tmp_path / "l.json"), "--new-env", '{"FRC_X": 1}'])
    G.main()
    L = json.loads((tmp_path / "l.json").read_text())["lanes"]
    arm = {k: sorted(m for x in L if x["name"].startswith(k) for e in x["events"] for m in e["matches"]) for k in ("main", "new")}
    assert arm["main"] == arm["new"] and len(arm["main"]) == len(set(arm["main"])) == 32
    assert all((x["code"] == "code_new") == (x["env"] == {"FRC_X": 1}) for x in L)
    assert all(x["env"] == {"FRC_HEADINGS": 0} for x in L if x["code"] == "code")
    R = load("make_roots", monkeypatch, tmp_path)
    R.main(str(tmp_path / "l.json"), str(tmp_path / "lanes"))
    path = {k: json.loads((tmp_path / "lanes" / k / "queue.json").read_text())["env"]["PYTHONPATH"] for k in ("main1", "new1")}
    assert path == {"main1": f"{tmp_path}/kit/code/src", "new1": f"{tmp_path}/kit/code_new/src"}


def test_a_first_row_without_numbers_is_not_a_missing_field(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(HERE))
    G = load("together", monkeypatch, tmp_path)
    fr = {"tracks": {"R1": {"x": []}}, "launches": {"fields": ["t"]}}
    full, bare = {"slot": "R1", "team": 1, "fuel": 3}, {"slot": "R1", "team": 1, "withheld": True}
    for n, rows in (("site", [full, full]), ("new", [bare, full]), ("none", [bare, bare])):
        (tmp_path / n).mkdir()
        (tmp_path / n / "meta.json").write_text(json.dumps({"tables": {"robot_fuel": rows}}))
        (tmp_path / n / "frames.json").write_text(json.dumps(fr))
    assert G.lacking(tmp_path / "site", tmp_path / "new") == []
    assert G.lacking(tmp_path / "site", tmp_path / "none") == ["meta.json: tables.robot_fuel.fuel"]


def test_quality_check_counts_the_corrected_colours(tmp_path, monkeypatch):
    Q = load("quality_check", monkeypatch, tmp_path)
    (o := tmp_path / "out" / "2026aaa_qm1").mkdir(parents=True)
    (o / "detections.csv").write_text("frame,conf,alliance\n" + "".join(f"{f},0.9,red\n" for f in range(10) for _ in range(4)))
    ev, r = {"match_start": 0, "match_end": 10}, {}
    Q.measure_data(r, o, ev)
    assert r["extra_robot"] == 1.0
    doc = {"detections_bytes": (o / "detections.csv").stat().st_size, "rows": {"blue": list(range(0, 40, 4))}}
    (o / "box_colours.json").write_text(json.dumps(doc))
    Q.measure_data(r, o, ev)
    assert r["extra_robot"] == 0.0
    (o / "box_colours.json").write_text(json.dumps({**doc, "detections_bytes": 1}))      # made for other detections
    Q.measure_data(r, o, ev)
    assert r["extra_robot"] == 1.0
