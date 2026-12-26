"""What a robot's distance rests on (distance_seen.py); the speeds and the distance themselves stay as the tracker has them."""
import copy

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import dashboard_season as S
from frc_vision_scout import distance_seen as D
from frc_vision_scout import track_report as TR


def _robot(n=900, *gaps):
    """1 m/s along x all match, 9 m/s in the last frames of every gap"""
    v, seen = np.ones(n), np.ones(n, bool)
    for a, b in gaps:
        seen[a:b] = False
        v[b - 10:b] = 9.0
    return v, seen, np.arange(n) / 30.0


def _export(v, seen, x, pos=None):
    st = "".join("d" if s else "c" for s in seen)
    old = {"slot": "R1", "team": 1, "distance_m": 30.0, "mean_speed_mps": 1.1, "p95_speed_mps": 9.0}
    meta = {"fps": 30.0, "events": {"match_start": 0, "match_end": len(v)}, "tables": {"robot_summary": [old, {"slot": "R2", "team": 2, "withheld": True}], "x": [1]}}
    return meta, {"tracks_f0": 0, "tracks": {s: {"status": st, "sp": v.tolist(), "x": x.tolist(), "y": [0.0] * len(v), "pos_state": pos or st} for s in ("R1", "R2")}}


def test_only_gaps_of_more_than_five_seconds_are_named_beside_the_distance():
    _, seen, _ = _robot(900, (0, 30), (300, 450), (600, 751))          # 1 s, 5 s and one frame more than 5 s
    assert D.shares(seen, 30) == {"distance_seen_frac": round(569 / 900, 3), "distance_long_gap_frac": round(151 / 900, 3)}
    assert D.shares(np.repeat(seen, 2), 60) == D.shares(seen, 30)      # in seconds, not in frames
    assert D.shares(np.zeros(300, bool), 30) == {"distance_seen_frac": 0.0, "distance_long_gap_frac": 1.0} and D.shares([], 30) == dict.fromkeys(D.KEYS)


def test_the_tracker_and_an_exported_match_say_the_same_and_no_speed_changes():
    v, seen, x = _robot(900, (300, 600))
    pos = "".join("d" if s else "v" if i < 400 else "c" for i, s in enumerate(seen))        # a side view placed it for 100 frames
    tr = pd.concat([pd.DataFrame(dict(frame=range(900), slot=s, team="1", alliance="red" if s[0] == "R" else "blue", speed_mps=v, x_m=x, y_m=0.0, zone="neutral_zone",
                                      status=np.where(seen, "detected", "coasted"), pos_state=list(pos))) for s in TR.SLOTS])
    row = TR.robot_summary("x", tr, dict(match_start=0, auto_end=100, teleop_start=150, match_end=900)).iloc[0]
    assert row["distance_seen_frac"] == round(700 / 900, 3) and row["distance_long_gap_frac"] == round(200 / 900, 3)
    assert row["p95_speed_mps"] == round(float(np.quantile(v, .95)), 2) and row["mean_speed_mps"] == round(v.mean(), 2) and row["distance_m"] == pytest.approx(v.sum() / 30, abs=0.06)
    meta, frames = _export(v, seen, x, pos)
    keep = copy.deepcopy(meta)
    new = D.apply(meta, frames)
    r, other = new["tables"]["robot_summary"]
    assert meta == keep and other == keep["tables"]["robot_summary"][1] and new["tables"]["x"] == [1]        # a withheld row stays without numbers
    assert r == {**keep["tables"]["robot_summary"][0], **{k: row[k] for k in D.KEYS}} and D.apply(new, frames) is new


def test_a_replay_cut_in_is_no_match_time():
    v, seen, x = _robot(1000, (300, 500))
    meta, frames = _export(v, seen, x)
    meta["broadcast_stalls"] = {"cuts": [[300, 500]], "unseen": []}
    assert D.of_export(meta, frames, "R1") == {"distance_seen_frac": 1.0, "distance_long_gap_frac": 0.0}


def test_season_rows_take_it():
    meta, frames = _export(*_robot(900, (300, 600)))
    meta = D.apply(meta, frames)
    meta["robots"] = {"R1": {"team": "1", "alliance": "red"}}
    row = S.robot_rows(meta)[0]
    assert row["dist_gap"] == round(300 / 900, 3) and row["spd_p95"] == 9.0
    t = S.team_stats([row, {**row, "dist_gap": None}])
    assert t["dist_gap"] == round(300 / 900, 3) and t["dist_m"] == 30.0


def test_writing_changes_the_two_fields_and_the_date_only(tmp_path):
    import json

    from frc_vision_scout.match_window import _write_match

    v, seen, x = _robot(900, (300, 600))
    for m in ("2026aaa_qm1", "2026aaa_qm2"):
        (tmp_path / m).mkdir()
        meta, frames = _export(v, seen, x)
        _write_match(tmp_path / m, {**meta, "id": m, "exported_at": "2026-01-01T00:00:00+00:00"}, frames, "test")
    read = lambda m, f: json.loads((tmp_path / m / f).read_text())
    before = {(m, f): read(m, f) for m in ("2026aaa_qm1", "2026aaa_qm2") for f in ("meta.json", "frames.json")}
    assert D.main([str(tmp_path), "--match", "2026aaa_qm1"]) == 0 and read("2026aaa_qm1", "meta.json") == before["2026aaa_qm1", "meta.json"]
    assert D.main([str(tmp_path), "--match", "2026aaa_qm1", "--write"]) == 0
    a, b = read("2026aaa_qm1", "meta.json"), before["2026aaa_qm1", "meta.json"]
    assert a["exported_at"] > b["exported_at"] and a["tables"]["robot_summary"][0]["distance_long_gap_frac"] == round(300 / 900, 3)
    for r in a["tables"]["robot_summary"]:
        for k in D.KEYS:
            r.pop(k, None)
    assert {**a, "exported_at": 0} == {**b, "exported_at": 0} and read("2026aaa_qm1", "frames.json") == before["2026aaa_qm1", "frames.json"]
    assert read("2026aaa_qm2", "meta.json") == before["2026aaa_qm2", "meta.json"] and D.main([str(tmp_path), "--write"]) == 0
    assert D.main([str(tmp_path), "--write"]) == 0 and sorted(p.name for p in tmp_path.iterdir()) == ["2026aaa_qm1", "2026aaa_qm2"]
