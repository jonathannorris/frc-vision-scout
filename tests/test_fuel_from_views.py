"""Fuel split from the launches counted in the alliance views (fuel_views.py, FRC_FUEL_FROM_VIEWS, experiment 103).
Drawn tables, no video. Run with pytest."""
import json

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import config as cfg
from frc_vision_scout import dashboard_export as D
from frc_vision_scout import fuel
from frc_vision_scout import fuel_views as FV
from frc_vision_scout import stalls as ST
from frc_vision_scout import view_launches as VL

N, LAG = 900, 78


def events(rows):
    """[(frame, slot, target, maybe_two)] as view_launches.csv"""
    return pd.DataFrame([dict(launch_frame=f, t=f / 30, slot=s, team=1, alliance="red" if s[0] == "R" else "blue",
                              target=t, evidence=0.95, seen_by="arc", points=20, maybe_two=two)
                         for f, s, t, two in rows],
                        columns=["launch_frame", "t", "slot", "team", "alliance", "target", "evidence", "seen_by",
                                 "points", "maybe_two"])


@pytest.fixture
def match(tmp_path, monkeypatch):
    """One match folder: red R1 fires 40 balls (8 of them seen by the field camera), R2 10 (all 10 seen); the bar counts
    all 50. Blue B1 fires 12, all seen by the field camera."""
    m, od = "2026test_qm1", tmp_path / "2026test_qm1"
    od.mkdir()
    for mod in (cfg, fuel, FV):
        monkeypatch.setattr(mod, "out_dir", lambda mid, *a: tmp_path / mid)
    monkeypatch.setattr("frc_vision_scout.overlay.out_dir", lambda mid, *a: tmp_path / mid, raising=False)
    monkeypatch.setattr("frc_vision_scout.shots.out_dir", lambda mid, *a: tmp_path / mid, raising=False)
    monkeypatch.setattr(ST, "frame_map", lambda mid, *a: ST.IDENTITY)
    monkeypatch.setattr(cfg, "FPS", 30.0)
    monkeypatch.delenv(FV.ENV, raising=False)
    r1, r2, b1 = [100 + 6 * i for i in range(40)], [103 + 24 * i for i in range(10)], [100 + 20 * i for i in range(12)]
    red, blue = np.zeros(N, int), np.zeros(N, int)
    np.add.at(red, np.array(r1 + r2) + LAG, 1)
    np.add.at(blue, np.array(b1) + LAG, 1)
    pd.DataFrame(dict(frame=range(N), red_fuel=red.cumsum(), blue_fuel=blue.cumsum(), red_arrow=True,
                      blue_arrow=True)).to_csv(od / "overlay.csv", index=False)
    ev = dict(match_start=0, auto_end=280, teleop_start=300, match_end=N)
    (od / "overlay_summary.json").write_text(json.dumps(dict(events=ev, shift_changes=[dict(shift=1, frame=300)])))
    xy = dict(R1=(13.9, 4.0), R2=(14.0, 5.0), R3=(8, 1), B1=(2.6, 4.0), B2=(8, 2), B3=(8, 3))
    pd.DataFrame([dict(frame=f, t=f / 30, slot=s, team=k + 1, alliance="red" if k < 3 else "blue", x_m=xy[s][0],
                       y_m=xy[s][1], status="detected") for f in range(N) for k, s in enumerate(fuel.SLOTS)]
                 ).to_csv(od / "tracks.csv", index=False)
    rows = [(f, "R1", "own_hub") for f in r1[::5]] + [(f, "R2", "own_hub") for f in r2] + \
           [(f, "B1", "own_hub") for f in b1] + [(500, "R3", "pass"), (560, "R3", "pass")]
    pd.DataFrame([dict(launch_frame=f, slot=s, best_slot=s, candidates=s, target=t, team=1, unassigned_reason="",
                       launcher_status="detected", land_zone="", target_rule="") for f, s, t in rows]
                 ).to_csv(od / "launches.csv", index=False)
    pd.DataFrame([dict(frame=f, slot=s, team=1, shooting=False) for f in range(N) for s in fuel.SLOTS]
                 ).to_csv(od / "shooting.csv", index=False)
    seen = [(f, "R1", "own_hub", 0) for f in r1] + [(f, "R2", "own_hub", 0) for f in r2] + \
           [(f, "B1", "own_hub", 0) for f in b1] + [(501, "R3", "pass", 0), (620, "R3", "pass", 0)]

    def views(rows=seen, fitted=("red", "blue")):
        events(rows).to_csv(od / VL.EVENTS_FILE, index=False)
        pd.DataFrame([dict(slot=s, alliance="red" if s[0] == "R" else "blue",
                           view_fitted=int(("red" if s[0] == "R" else "blue") in fitted)) for s in fuel.SLOTS]
                     ).to_csv(od / VL.ROBOTS_FILE, index=False)

    return m, views


def split(m):
    inp = fuel.load_inputs(m)
    est = fuel.attribute(inp, fuel.Config(), (9.0, 9.0, 0.0))
    rf, af, _ = fuel.robot_tables(inp, {"est": est}, est.med_lag)
    return inp, est, rf.set_index(["slot", "period"]), af.set_index(["alliance", "period"])


def test_switch(monkeypatch):
    for v, want in (("", False), ("0", False), ("off", False), ("1", True), ("on", True)):
        monkeypatch.setenv(FV.ENV, v)
        assert FV.enabled() is want
    monkeypatch.setenv(FV.ENV, "maybe")
    with pytest.raises(ValueError):
        FV.enabled()


def test_the_fast_shooter_gets_its_balls_only_with_the_switch(match, monkeypatch):
    m, views = match
    views()
    _, _, off, _ = split(m)
    assert off.loc[("R1", "total")].fuel_est < 30 and "launch_source" not in off
    monkeypatch.setenv(FV.ENV, "1")
    inp, _, on, af = split(m)
    assert abs(on.loc[("R1", "total")].fuel_est - 40) <= 2 and abs(on.loc[("R2", "total")].fuel_est - 10) <= 2
    assert on.loc[("R1", "total")].hub_launches_detected == 40
    assert on.loc[("R1", "total")].launch_source == "alliance_view"
    assert af.check_sum_ok.all() and af.loc[("red", "total")].counter_balls == 50


def test_an_alliance_without_a_usable_view_keeps_the_field_cameras_launches(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views(fitted=("blue",))
    inp, _, rf, _ = split(m)
    assert rf.loc[("R1", "total")].launch_source == "field_camera" and rf.loc[("R1", "total")].hub_launches_detected == 8
    assert rf.loc[("B1", "total")].launch_source == "alliance_view"
    rows = pd.DataFrame(FV.robot_launches(inp.extra["views"], inp.periods, inp.teams))
    red = rows[rows.alliance == "red"]
    assert (red.source == "none").all() and red.shots.isna().all()


def test_no_counter_files_is_the_old_split(match, monkeypatch):
    m, _ = match
    _, _, off, _ = split(m)
    monkeypatch.setenv(FV.ENV, "1")
    inp, _, on, _ = split(m)
    assert inp.extra["views"]["alliances"] == [] and inp.extra["caps"] == {}
    pd.testing.assert_frame_equal(off, on.drop(columns="launch_source"))


def test_no_robot_scores_more_than_its_launches_allow(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views([(200, "R1", "own_hub", 0), (260, "R1", "own_hub", 1)])      # 3 balls launched, 50 counted
    inp, est, rf, af = split(m)
    high = inp.extra["caps"]["R1"]
    r = rf.loc[("R1", "total")]
    assert r.fuel_est <= r.fuel_high <= high < 15
    assert af.loc[("red", "total")].unattributed == 50 - r.fuel_est and af.check_sum_ok.all()
    tl, atl = fuel.timelines(inp, {"est": est})
    q = tl[tl.slot == "R1"]
    assert (q.fuel_low <= q.fuel_est).all() and (q.fuel_est <= q.fuel_high).all() and q.fuel_high.max() <= high
    a = atl[atl.alliance == "red"]
    assert (a.robots_est + a.human_player + a.unattributed == a.counter).all()


def test_launches_per_robot_by_period_with_ranges(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views()
    inp = fuel.load_inputs(m)
    d = pd.DataFrame(FV.robot_launches(inp.extra["views"], inp.periods, inp.teams)
                     ).set_index(["slot", "period"])
    assert set(d.index.get_level_values(1)) == {"auto", "shift1", "teleop", "total"}
    r = d.loc["R1"]
    assert r.shots["auto"] + r.shots["teleop"] == r.shots["total"] == 40
    assert (d.shots_low <= d.shots).all() and (d.shots <= d.shots_high).all()
    assert d[["passes", "passes_low", "passes_high"]].isna().all().all()     # never published from this counter
    assert d.loc[("B2", "total")].shots == 0


def test_the_counters_passes_change_nothing(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views()
    _, _, a, _ = split(m)
    p = cfg.out_dir(m) / VL.EVENTS_FILE
    d = pd.read_csv(p)
    d[d.target != "pass"].to_csv(p, index=False)
    _, _, b, _ = split(m)
    pd.testing.assert_frame_equal(a, b)


def test_a_doubtful_robots_launches_are_withheld():
    t = {"robot_launches": [dict(slot="R1", team=1, alliance="red", period="total", shots=5, shots_low=1, shots_high=9)]}
    out = D.withhold_doubtful(t, {"R1": {}})
    assert out["robot_launches"] == [dict(slot="R1", team=1, alliance="red", period="total", withheld=True)]


def test_a_failed_counter_leaves_no_old_files(match, monkeypatch):
    m, views = match
    views()
    monkeypatch.setattr(VL, "run", lambda mid: 1 / 0)
    assert FV.count_launches(m) is False
    assert FV.read(m, None, 0, N - 1)["alliances"] == []


def test_counts_from_the_houston_layouts_field_camera_carry_their_own_source_and_a_wider_high(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views()
    inp, _, rf, _ = split(m)
    ontario = {r["slot"]: r for r in FV.robot_launches(inp.extra["views"], inp.periods, inp.teams) if r["period"] == "total"}
    (cfg.out_dir(m) / VL.REPORT_FILE).write_text(json.dumps({"source": VL.SOURCE_FIELD}))
    inp, _, rf, _ = split(m)
    houston = {r["slot"]: r for r in FV.robot_launches(inp.extra["views"], inp.periods, inp.teams) if r["period"] == "total"}
    assert ontario["R1"]["source"] == "alliance_view" and houston["R1"]["source"] == "field_camera_v3"
    assert rf.loc[("R1", "total")].launch_source == "field_camera_v3"
    a, b = ontario["R1"], houston["R1"]
    assert (a["shots"], a["shots_low"]) == (b["shots"], b["shots_low"]) and b["shots_high"] >= a["shots_high"] + 7
