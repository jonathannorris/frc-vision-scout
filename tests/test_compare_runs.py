"""experiments/vast_rematch/compare.py: two exports of a match, frame by frame of the video."""
import importlib.util
import json
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("compare_runs", Path(__file__).resolve().parents[1] / "experiments" / "vast_rematch" / "compare.py")
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)


def export(d, f0, xs, pos=None, fuel=10, team=610):
    d.mkdir(parents=True)
    n = len(xs)
    t = {"x": xs, "y": [None if x is None else 1.0 for x in xs], "status": pos or "d" * n, "pos_state": pos or "d" * n, "id_state": "C" * n}
    (d / "frames.json").write_text(json.dumps({"fps": 1, "tracks_f0": f0, "tracks": {"R1": t}, "launches": {"rows": []}, "overlay": {}}))
    (d / "meta.json").write_text(json.dumps({"robots": {"R1": {"team": team}}, "final": 1, "tables": {"robot_fuel": [{"period": "match", "team": team, "fuel_est": fuel}]}}))
    return {"dash": str(d)}


def test_the_same_path_with_another_first_frame_is_the_same(tmp_path):
    a, b = export(tmp_path / "a", 10, [float(i) for i in range(10, 30)]), export(tmp_path / "b", 13, [float(i) for i in range(13, 30)])
    for x, y in ((a, b), (b, a)):
        r = C.compare({"match": "m", "a": x, "b": y})
        assert r["robot_s"] == 17 and r["pos_over_0_3m"] == 0 == r["pos_one_only"]


def test_missing_places_are_counted_by_themselves(tmp_path):
    a, b = export(tmp_path / "a", 0, [1.0, 1.0, None, None], "dd--"), export(tmp_path / "b", 0, [3.0, None, 1.0, None], "d-d-")
    r = C.compare({"match": "m", "a": a, "b": b})
    assert r["pos_over_1m"] == 100 and r["pos_over_0_3m_seen"] == 100 and r["pos_one_only"] == 50


def test_withheld_fuel_is_not_the_same_as_none(tmp_path):
    a, b = export(tmp_path / "a", 0, [1.0], fuel=None), export(tmp_path / "b", 0, [1.0], fuel=0)
    r = C.compare({"match": "m", "a": a, "b": b})
    assert r["fuel_one_only"] == 1 and r["fuel_moved"] == 0 and r["fuel_teams"] == "610:None>0"


def test_no_team_in_common_is_no_crash(tmp_path):
    r = C.compare({"match": "m", "a": export(tmp_path / "a", 0, [1.0]), "b": export(tmp_path / "b", 0, [1.0], team=1114)})
    assert r["robot_s"] <= 1 and not r["same_teams"]


def test_boxes_without_one_pair_give_no_number(tmp_path):
    import pandas as pd
    a = pd.DataFrame([dict(frame=1, x0=0, y0=0, x1=9, y1=9)])
    b = a.assign(x0=100, x1=109)
    share, med, q, *_ = C.match_boxes(a, b, ["frame"])
    assert share == 0 and np.isnan(med) and np.isnan(q)


def test_each_run_has_its_own_views_folder(tmp_path):
    a, b = export(tmp_path / "a", 0, [1.0]), export(tmp_path / "b", 0, [1.0])
    for r, x in ((a, 0.0), (b, 0.5)):
        for n in ("out", "views"):
            r[n] = r["dash"] + "_" + n
            Path(r[n]).mkdir()
        (Path(r["out"]) / "auto_reads.json").write_text("{}")
        (Path(r["views"]) / "view_cameras.json").write_text(json.dumps({"cameras": {"red": {"ok": True, "camera_xyz_m": [x, 0, 0]}}}))
    assert C.compare({"match": "m", "a": a, "b": b})["view_cam_m"] == "red:0.500"
