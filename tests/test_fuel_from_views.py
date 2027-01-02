"""Fuel split from the launches counted in the alliance views (fuel_views.py, FRC_FUEL_FROM_VIEWS, experiment 103).
Drawn tables, no video. Run with pytest."""
import json
import os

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
    monkeypatch.setenv(FV.ENV, "0")      # the old split, unless a test asks for the counts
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
                       launcher_status="detected", land_zone="", target_rule="", conf=0.9, end_frame=f + 25,
                       launch_x=xy[s][0], launch_y=xy[s][1], land_x=12.0, land_y=4.0, u0=1.0, v0=2.0, u1=3.0, v1=4.0)
                  for f, s, t in rows]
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
    for v, want in (("", True), ("0", False), ("off", False), ("1", True), ("on", True)):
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


def test_the_bar_decides_when_it_has_more_balls_than_launches(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    monkeypatch.setattr(FV, "LOW_RATIO", 0)                            # without the rule for far too few launches
    views([(200, "R1", "own_hub", 0), (260, "R1", "own_hub", 1)])      # 3 balls launched, 50 counted
    inp, est, rf, af = split(m)
    more = fuel.limits(inp, est)
    n = {(r["slot"], r["period"]): r for r in FV.robot_launches(inp.extra["views"], inp.periods, inp.teams, more=more,
                                                              unseen=fuel.FR.beyond(inp, est, fuel.range_bounds(inp, est)),
                                                              fuel={k: r.fuel_low for k, r in rf.iterrows()})}
    r, a = rf.loc[("R1", "total")], n["R1", "total"]
    assert r.fuel_est > 15 and a["shots"] == r.fuel_est and a["shots_added"] == r.fuel_est - 3      # launches were missed
    assert r.fuel_est <= r.fuel_high <= a["shots_high"] and a["shots_low"] <= a["shots"] < a["shots_high"]
    assert af.loc[("red", "total")].unattributed == 50 - r.fuel_est and af.check_sum_ok.all()       # no launch near: nobody's
    tl, atl = fuel.timelines(inp, {"est": est})
    q = tl[tl.slot == "R1"]
    assert (q.fuel_low <= q.fuel_est).all() and (q.fuel_est <= q.fuel_high).all() and q.fuel_high.max() <= n["R1", "total"]["shots_high"]
    a = atl[atl.alliance == "red"]
    assert (a.robots_est + a.human_player + a.unattributed == a.counter).all()


def _both(m, monkeypatch):
    """fuel and launches per robot and period, as the fuel stage writes them"""
    inp, est, rf, af = split(m)
    rows = FV.robot_launches(inp.extra["views"], inp.periods, inp.teams, more=fuel.limits(inp, est), moved=fuel.late_auto(inp, est),
                             fuel={k: r.fuel_low for k, r in rf.iterrows()})
    return rf, {(r["slot"], r["period"]): r for r in rows}, inp, af


def test_fuel_and_launches_mean_the_same_period_and_add_up(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views()
    rf, n, inp, af = _both(m, monkeypatch)
    names = [p[0] for p in inp.periods if p[0] != "post"]
    for s in fuel.SLOTS:
        for p in names + ["total"]:
            f, a = rf.loc[(s, p)], n[s, p]
            assert f.fuel_est <= a["shots"] and f.fuel_high <= a["shots_high"] and a["shots_low"] <= a["shots"] <= a["shots_high"]
        assert sum(rf.loc[(s, p)].fuel_est for p in names) == rf.loc[(s, "total")].fuel_est
        assert sum(n[s, p]["shots"] for p in names) == n[s, "total"]["shots"]
        assert sum(n[s, p]["shots"] for p in names if p != "auto") == n[s, "teleop"]["shots"]
    # R1 fires from frame 100 to 334, the bar counts 78 frames later: autonomous has what it counted before teleop began at frame 300
    assert abs(rf.loc[("R1", "auto")].fuel_est - 21) <= 1 and abs(rf.loc[("R1", "shift1")].fuel_est - 19) <= 1


def test_teleop_fuel_never_promises_more_than_the_teleop_attempts(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views()
    inp, est, _, _ = split(m)
    rf, _, _ = fuel.robot_tables(inp, {"est": est}, est.med_lag, fuel.range_bounds(inp, est))
    caps = fuel._limits_split(inp, est)
    at = {s: fuel.teleop_range(inp, rf, s, caps) for s in fuel.SLOTS}
    low = {(r.slot, r.period): int(r.fuel_low) for r in rf.itertuples()} | {(s, "teleop"): v[1] for s, v in at.items()}
    n = {r["slot"]: r for r in FV.robot_launches(inp.extra["views"], inp.periods, inp.teams, more=fuel.limits(inp, est), moved=fuel.late_auto(inp, est), fuel=low)
         if r["period"] == "teleop"}
    for s, (e, lo, hi) in at.items():
        if s in caps:
            assert lo <= e <= hi <= n[s]["shots_high"] and lo <= n[s]["shots_low"] <= n[s]["shots"]
            assert n[s]["shots_high"] == FV.teleop_high(inp.extra["views"], s, inp.periods, {k: v[0] for k, v in caps[s].items()}) + fuel.late_auto(inp, est)[s]
    # a range far too wide is cut at the high of the attempts
    wide = rf.assign(_range_teleop=[(0, 9999)] * len(rf))
    s = next(iter(caps))
    assert fuel.teleop_range(inp, wide, s, caps)[2] == max(at[s][0], n[s]["shots_high"])


def test_an_alliance_with_far_fewer_launches_than_balls_is_split_as_without_a_view(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    r1 = [(100 + 6 * i, "R1", "own_hub", 0) for i in range(40)]
    b1 = [(100 + 20 * i, "B1", "own_hub", 0) for i in range(12)]
    views(r1 + b1)                                                     # 40 launches for 50 balls: exactly 0.8, still used
    _, n, inp, _ = _both(m, monkeypatch)
    assert inp.extra["views"]["low"] == [] and inp.extra["views"]["alliances"] == ["red", "blue"]
    assert n["R1", "total"]["attempts_low"] is False
    views(r1[:39] + b1)                                                # 39: just below
    rf, n, inp, af = _both(m, monkeypatch)
    assert inp.extra["views"]["low"] == ["red"] and inp.extra["views"]["alliances"] == ["blue"]
    views(fitted=("blue",))
    want = split(m)[2]
    cols = ["fuel_est", "fuel_low", "fuel_high", "hub_launches_detected", "launch_source"]
    red = [s for s in rf.index if s[0][0] == "R"]
    assert rf.loc[red, cols].equals(want.loc[red, cols])               # the same as with no usable view of red
    assert not (rf.loc[red].confidence == "A").any()
    views(r1[:39] + b1)
    inp, est, rf, af = split(m)
    rows = {(r["slot"], r["period"]): r for r in FV.robot_launches(
        inp.extra["views"], inp.periods, inp.teams, more=fuel.limits(inp, est), moved=fuel.late_auto(inp, est), fuel={k: r.fuel_low for k, r in rf.iterrows()},
        bar={k: r.counter_balls for k, r in af.iterrows()})}
    for p in ("auto", "shift1", "teleop", "total"):
        r = rows["R1", p]
        assert r["attempts_low"] is True and r["source"] == "alliance_view" and r["shots"] is not None
        assert r["shots_low"] <= r["shots"] <= r["shots_high"]
    assert all(rows[s, "total"]["shots_high"] >= 50 for s in ("R1", "R2", "R3"))
    assert rows["B1", "total"]["attempts_low"] is False
    views(r1[:39] + b1, fitted=("blue",))
    assert {r["attempts_low"] for r in _both(m, monkeypatch)[1].values() if r["alliance"] == "red"} == {None}


def test_a_robot_hidden_for_a_while_has_a_higher_high_and_its_partner_a_lower_low(match, monkeypatch):
    from frc_vision_scout import fuel_range as FR

    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    seen = [(100 + 6 * i, "R1", "own_hub", 0) for i in range(40)] + [(103 + 24 * i, "R2", "own_hub", 0) for i in range(10)] + \
           [(100 + 20 * i, "B1", "own_hub", 0) for i in range(12)]
    monkeypatch.setattr(FV, "LOW_RATIO", 0)
    views([r for r in seen if r[1] != "R1" or not 130 < r[0] < 300])                   # R1 behind the tower, R2 seen as before
    _, est, rf, _ = split(m)
    inp = fuel.load_inputs(m)
    rb = fuel.range_bounds(inp, est)
    assert set(FR.bare(inp, est)) == {"red"} and rf.loc[("R1", "total")].fuel_high >= 40 and rf.loc[("R2", "total")].fuel_low <= 10
    more = FR.beyond(inp, est, rb)
    a = {(r["slot"], r["period"]): r for r in FV.robot_launches(inp.extra["views"], inp.periods, inp.teams, more=fuel.limits(inp, est), moved=fuel.late_auto(inp, est),
                                                              fuel={k: r.fuel_low for k, r in rf.iterrows()}, unseen=more)}
    for (s, p), r in rf.iterrows():
        assert r.fuel_low <= r.fuel_est <= r.fuel_high
        if (s, p) in a and s[0] == "R":
            assert r.fuel_high <= a[s, p]["shots_high"]
    blue = rf.loc[[("B1", "total"), ("B2", "total")], ["fuel_low", "fuel_high"]]
    monkeypatch.setattr(FR, "UNCOUNTED_FROM", 9.0)                                     # without the widening
    old = split(m)[2]
    assert blue.equals(old.loc[blue.index, ["fuel_low", "fuel_high"]]) and old.loc[("R1", "total")].fuel_high < rf.loc[("R1", "total")].fuel_high
    assert (old.fuel_est == rf.fuel_est).all()                                          # never the estimate


def test_a_match_without_shifts_has_all_of_teleop_in_one_period(match, monkeypatch):
    m, views = match
    od = cfg.out_dir(m)
    doc = json.loads((od / "overlay_summary.json").read_text())
    (od / "overlay_summary.json").write_text(json.dumps(doc | dict(shift_changes=[])))
    monkeypatch.setenv(FV.ENV, "1")
    views()
    rf, n, inp, _ = _both(m, monkeypatch)
    assert [p[0] for p in inp.periods] == ["auto", "teleop", "post"]
    assert rf.loc[("R1", "auto")].fuel_est + rf.loc[("R1", "teleop")].fuel_est == rf.loc[("R1", "total")].fuel_est
    assert n["R1", "auto"]["shots"] + n["R1", "teleop"]["shots"] == n["R1", "total"]["shots"] == 40
    monkeypatch.setenv(FV.ENV, "0")
    assert [p[0] for p in fuel.load_inputs(m).periods] == ["auto", "post"]          # off: as before


def test_launches_seen_badly_weigh_more_and_have_a_higher_high(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views()
    well = fuel.load_inputs(m)
    cam = lambda x, y: dict(ok=True, camera_xyz_m=[x, y, 0.8])                       # noqa: E731
    (cfg.out_dir(m) / "view_cameras.json").write_text(json.dumps(dict(cameras=dict(red=cam(13.9, 5.0), blue=cam(1.0, 0.0)))))
    near = fuel.load_inputs(m)                                                     # R1 stands 1.0 m from the red camera
    e = near.extra["views"]["events"]
    assert (e[e.slot == "R1"].seen < 0.8).all() and (e[e.slot == "B1"].seen > 0.9).all()
    L = near.launches.set_index("slot")
    assert L.loc["R1"].weight.min() > 1.1 and L.loc["B1"].weight.max() == 1 and (L.loc["R1"].balls == 1).all()
    a, b = (i.extra["caps"]["R1"]["total"] for i in (well, near))
    assert a[0] == b[0] == 40 and b[1] == a[1] + 20


def test_the_exports_launches_and_shooting_come_from_the_counter(match, monkeypatch):
    m, views = match
    od = cfg.out_dir(m)
    monkeypatch.setenv(FV.ENV, "1")
    views(fitted=("red",))
    L = pd.read_csv(od / "launches.csv")
    new, sh = FV.launch_tables(m, FV.read(m, None, 0, N))
    assert list(new.columns) == list(L.columns)
    hub = new[new.target == "own_hub"].groupby("slot").size()
    assert hub["R1"] == 40 and hub["R2"] == 10 and hub["B1"] == 12                  # blue: the field camera's, as before
    assert (new[new.slot == "R3"].target == "pass").sum() == 2                      # its passes stay, the counter's do not come in
    r = new[(new.slot == "R1") & (new.target == "own_hub")].iloc[0]
    assert (r.launch_x, r.launch_y, r.end_frame - r.launch_frame, r.best_slot) == (13.9, 4.0, 30, "R1") and r.land_x > 11
    on = sh[(sh.slot == "R1") & sh.shooting].frame
    assert on.min() < 100 and on.max() > 334 and len(on) >= 235                     # one stretch, frames 100 to 334
    T = D.Table("launches.csv", list(L.columns), [[str(x) for x in r] for r in L.itertuples(index=False)])
    old = {"launches.csv": T, "shooting.csv": T, "fuel_report.json": {}}
    assert D.launch_tables_of(m, old) is old                                        # split without the switch: untouched
    src = D.launch_tables_of(m, old | {"fuel_report.json": dict(robot_launches=[dict(source="alliance_view"), dict(source="none")])})
    assert src["launches.csv"].col("slot").count("R1") == 40 and set(src["shooting.csv"].col("shooting")) == {"True", "False"}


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
    assert d[["passes", "passes_low", "passes_high", "passes_open"]].isna().all().all()     # filled by the export (with_passes)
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


def test_counts_older_than_the_field_cameras_attempts_are_not_current(match):
    m, views = match
    views()
    od = cfg.out_dir(m)
    (od / VL.REPORT_FILE).write_text("{}")
    at = lambda f, t: os.utime(od / f, (t, t))      # noqa: E731
    for f, t in (("tracks.csv", 100), ("launches.csv", 200), (VL.EVENTS_FILE, 300), (VL.ROBOTS_FILE, 300), (VL.REPORT_FILE, 300)):
        at(f, t)
    assert FV.counts_current(m)
    at("launches.csv", 400)
    assert not FV.counts_current(m)


def test_a_field_cameras_count_made_with_the_other_switch_is_not_current(match, monkeypatch):
    m, views = match
    views()
    od = cfg.out_dir(m)
    now = max((od / f).stat().st_mtime for f in ("tracks.csv", "launches.csv")) + 10

    def current(rep, switch):
        (od / VL.REPORT_FILE).write_text(json.dumps(rep))
        for f in (VL.EVENTS_FILE, VL.ROBOTS_FILE, VL.REPORT_FILE):
            os.utime(od / f, (now, now))
        monkeypatch.setenv(VL.BOTH_ENV, switch)
        return FV.counts_current(m)

    throws = lambda counts: {al: {"counts": counts, "field_shows": 20.0} for al in ("red", "blue")}      # noqa: E731
    one, both = (dict(source=VL.SOURCE_FIELD, throws=throws(c)) for c in ("field_camera", VL.BOTH))
    assert [current(one, "0"), current(one, "1"), current(both, "0"), current(both, "1")] == [True, False, False, True]
    view = dict(source=VL.SOURCE, throws=throws("alliance_view"))
    assert current(view, "0") and current(view, "1")      # alliance cameras: the switch does nothing there


def test_a_missing_video_stops_the_count(match, monkeypatch):
    """no video, and kept sightings that do not fit: the match would get the field camera's split, and look finished"""
    from frc_vision_scout.seasons.y2026 import shots_detect as SD

    m, views = match
    views()

    def run(mid):
        raise SD.no_picture(mid, "view_ball_sightings.npz")

    monkeypatch.setattr(VL, "run", run)
    ps = [cfg.out_dir(m) / f for f in (VL.EVENTS_FILE, VL.ROBOTS_FILE, VL.REPORT_FILE)]
    ps[2].write_text("{}")
    before = [(p.read_bytes(), p.stat().st_mtime_ns) for p in ps]
    with pytest.raises(SD.NoPicture, match="no video"):
        FV.count_launches(m)
    assert [(p.read_bytes(), p.stat().st_mtime_ns) for p in ps] == before      # the earlier count is not lost, and as old as it was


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


def _unsure(m, inp, tables, states, frames=True):
    rep = dict(window=[inp.f0, inp.f1], periods=[list(p) for p in inp.periods]) if frames else None
    return FV.with_unsure(tables, m, ST.IDENTITY, rep, states, 0)


def test_shots_under_an_unknown_name_are_counted_apart(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    r1 = [100 + 6 * i for i in range(40)]                                       # frames 100 to 334, the first one two balls
    views([(f, "R1", "own_hub", int(f == 100)) for f in r1] + [(204, "R1", "pass", 0), (300, "R2", "own_hub", 0)])
    inp, _, _, _ = split(m)
    rows = FV.robot_launches(inp.extra["views"], inp.periods, inp.teams)
    assert all(r["shots_unsure"] is None for r in rows)
    other = dict(robot_fuel=[dict(slot="R1", period="total", fuel_low=36)])
    states = {s: "C" * N for s in fuel.SLOTS} | {"R1": "U" * 101 + "C" * 99 + "U" * 50 + "P" * (N - 250)}
    new = _unsure(m, inp, dict(other, robot_launches=rows), states)
    late = sum(200 <= f < 250 for f in r1)
    got = {(r["slot"], r["period"]): r["shots_unsure"] for r in new["robot_launches"]}
    assert late >= 8 and got["R1", "total"] == 2 + late and got["R1", "auto"] == 2 + late and got["R1", "teleop"] == 0
    assert got["R2", "total"] == got["B1", "total"] == 0
    assert [{k: v for k, v in r.items() if k != "shots_unsure"} for r in new["robot_launches"]] == \
           [{k: v for k, v in r.items() if k != "shots_unsure"} for r in rows]      # counts and ranges stay
    assert new["robot_fuel"] is other["robot_fuel"]


def test_without_grades_the_column_is_null(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views(fitted=("red",))
    inp, _, _, _ = split(m)
    tables = dict(robot_launches=FV.robot_launches(inp.extra["views"], inp.periods, inp.teams))
    assert _unsure(m, inp, tables, None) == tables                                # certainty switched off
    assert _unsure(m, inp, tables, {}, frames=False) == tables                    # a report from before this
    assert FV.with_unsure({}, m, ST.IDENTITY, None, {}, 0) == {}                  # without the switch there is no such table
    got = {(r["slot"], r["period"]): r for r in _unsure(m, inp, tables, {s: "U" * N for s in fuel.SLOTS})["robot_launches"]}
    assert got["B1", "total"]["shots_unsure"] is None and got["B1", "total"]["shots"] is None      # no view: not counted
    assert got["R1", "total"]["shots_unsure"] == got["R1", "total"]["shots"] == 40
    # an attempt of autonomous that went to teleop with its fuel: never more unsure ones than there are
    fewer = dict(tables, robot_launches=[r | {"shots": r["shots"] - 5} if (r["slot"], r["period"]) == ("R1", "auto") else r for r in tables["robot_launches"]])
    less = {(r["slot"], r["period"]): r for r in _unsure(m, inp, fewer, {s: "U" * N for s in fuel.SLOTS})["robot_launches"]}
    assert less["R1", "auto"]["shots_unsure"] == less["R1", "auto"]["shots"] == got["R1", "auto"]["shots"] - 5


def test_many_more_launches_than_fuel_take_the_low_down_to_the_bar_only_in_the_houston_layout(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views([(100 + 3 * i, "R1", "own_hub", 0) for i in range(200)] + [(101 + 9 * i, "R2", "own_hub", 0) for i in range(60)])
    inp, _, _, _ = split(m)
    v = inp.extra["views"]
    rows = lambda **k: {r["slot"]: r for r in FV.robot_launches(v, inp.periods, inp.teams, **k) if r["period"] == "total"}      # noqa: E731
    assert rows() == rows(scored=dict(red=(110, 5)))                            # the alliance views: never
    v["source"] = VL.SOURCE_FIELD
    plain, low, fine = rows(), rows(scored=dict(red=(110, 5))), rows(scored=dict(red=(140, 5)))
    assert fine == plain and rows(scored=dict(red=(99, 5))) == plain            # believable, or too little fuel to say
    assert low["R1"]["shots"] == 200 and low["R1"]["shots_high"] == plain["R1"]["shots_high"]
    assert 100 <= low["R1"]["shots_low"] + low["R2"]["shots_low"] <= 110 < plain["R1"]["shots_low"]


def test_passes_reach_the_export_only_with_the_switch_and_from_the_pass_counter(match, monkeypatch):
    from frc_vision_scout import view_passes as PS

    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views(fitted=("red",))                                                     # R3 passes in frames 501 and 620
    inp, _, _, _ = split(m)
    tables = dict(robot_launches=FV.robot_launches(inp.extra["views"], inp.periods, inp.teams))
    rep = dict(window=[inp.f0, inp.f1], periods=[list(p) for p in inp.periods])
    od = cfg.out_dir(m)
    robots = pd.read_csv(od / VL.ROBOTS_FILE)
    robots.assign(passes=0, passes_open=[0.5] * 6).to_csv(od / VL.ROBOTS_FILE, index=False)
    done, plain = dict(passes=dict(method=PS.METHOD)), dict(source="alliance_view")
    for switch, report in (("0", done), ("1", plain)):
        monkeypatch.setenv(PS.ENV, switch)
        (od / VL.REPORT_FILE).write_text(json.dumps(report))
        assert FV.with_passes(tables, m, ST.IDENTITY, rep) == tables
    (od / VL.REPORT_FILE).write_text(json.dumps(done))
    assert FV.with_passes(tables, m, ST.IDENTITY, None) == tables              # a fuel report from before this
    new = FV.with_passes(tables, m, ST.IDENTITY, rep)["robot_launches"]
    got = {(r["slot"], r["period"]): r for r in new}
    r = got["R3", "total"]
    assert (r["passes"], r["passes_low"], r["passes_high"], r["passes_open"]) == (2, *PS.span(2, 0.5), 0.5)
    assert got["R3", "auto"]["passes"] == 0 and got["R3", "teleop"]["passes"] == 2 and got["R1", "total"]["passes"] == 0
    assert all(got["B1", "total"][k] is None for k in ("shots", "passes", "passes_low", "passes_high", "passes_open"))    # no view
    keep = lambda rows: [{k: v for k, v in r.items() if not k.startswith("passes")} for r in rows]      # noqa: E731
    assert keep(new) == keep(tables["robot_launches"])
    ev = pd.read_csv(od / VL.EVENTS_FILE)                                       # nobody passed: no share to give
    ev[ev.target != "pass"].to_csv(od / VL.EVENTS_FILE, index=False)
    robots.assign(passes=0, passes_open=[None] * 6).to_csv(od / VL.ROBOTS_FILE, index=False)
    assert all(r["passes_open"] is None for r in FV.with_passes(tables, m, ST.IDENTITY, rep)["robot_launches"])


def test_the_command_counts_only_when_the_counts_are_missing_or_older_than_the_tracks(match, monkeypatch):
    import os

    from frc_vision_scout import cli
    from frc_vision_scout import view_launches as VL

    m, views = match
    views()
    od, done = FV.out_dir(m), []
    monkeypatch.setattr(cli, "check_inputs", lambda *a, **k: None)
    monkeypatch.setattr(FV, "count_launches", lambda mid: done.append("count"))
    monkeypatch.setattr(fuel, "run", lambda mid: done.append("fuel"))
    (od / VL.REPORT_FILE).write_text("{}")
    t = (od / "tracks.csv").stat().st_mtime
    go = lambda: (done.clear(), cli.run_stage("fuel", m, force=True), list(done))[2]      # noqa: E731
    for v in ("", "1"):
        monkeypatch.setenv(FV.ENV, v)
        for dt, want in ((10, ["fuel"]), (-10, ["count", "fuel"])):
            for f in (VL.EVENTS_FILE, VL.ROBOTS_FILE, VL.REPORT_FILE):
                os.utime(od / f, (t + dt, t + dt))
            assert go() == want
    monkeypatch.setenv(FV.ENV, "0")
    assert go() == ["fuel"]
    monkeypatch.setenv(FV.ENV, "")
    (od / VL.EVENTS_FILE).unlink()
    assert go() == ["count", "fuel"]


def test_fuel_of_a_robot_the_tracker_had_lost_may_be_a_partners(match, monkeypatch, tmp_path):
    """R2's 10 balls come from a tracked position outside its own side: only their flight says that it scored (view_launches.Sources.scoring)."""
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views()
    _, _, seen, _ = split(m)
    p = tmp_path / m / "tracks.csv"
    t = pd.read_csv(p)
    t.loc[t.slot == "R2", "x_m"] = 10.5                              # red's own side begins at 10.92 m
    t.loc[t.slot == "R2", "status"] = "coasted"
    t.loc[t.slot == "R1", ["x_m", "y_m"]] = 11.5, 6.0                 # 1.4 m from it: their names may have been swapped
    t.to_csv(p, index=False)
    inp, est, lost, _ = split(m)
    a, b, r1 = seen.loc[("R2", "total")], lost.loc[("R2", "total")], lost.loc[("R1", "total")]
    assert b.fuel_est == a.fuel_est and b.fuel_low <= 1 < b.fuel_est and r1.fuel_high >= r1.fuel_est + 8
    assert "lost it" in b.confidence_reason and b.confidence != "A" and "lost it" not in a.confidence_reason
    _, lo, hi = fuel.teleop_range(inp, lost.reset_index(), "R2")
    assert lo <= 1 and hi >= lost.loc[("R2", "shift1")].fuel_est
    tl = fuel.timelines(inp, {"est": est})[0]
    x = tl[tl.slot == "R2"]
    assert (x.fuel_low.diff().fillna(0) >= 0).all() and (x.fuel_low <= x.fuel_est).all() and x.fuel_low.iloc[-1] <= 1
    n = {(r["slot"], r["period"]): r for r in FV.robot_launches(inp.extra["views"], inp.periods, inp.teams, lost=fuel.LOST.attempts(inp))}
    assert n["R2", "total"]["shots"] == 10 and n["R2", "total"]["shots_low"] == 0 and n["R1", "total"]["shots_high"] >= 50
    assert lost.loc[("R3", "total")].fuel_high <= seen.loc[("R3", "total")].fuel_high                # seen elsewhere: not the one
    blue = [k for k in lost.index if k[0][0] == "B"]
    pd.testing.assert_frame_equal(lost.loc[blue], seen.loc[blue], check_dtype=False)


def test_a_count_that_cannot_be_is_not_used_and_says_so(match, monkeypatch):
    """2026utwv: 775 attempts for 8 fuel. Red's 50 on the bar allow 200 at most."""
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    od = cfg.out_dir(m)
    b1 = [(100 + 20 * i, "B1", "own_hub", 0) for i in range(12)]
    red = lambda n: views([(100 + 3 * i, "R1", "own_hub", 0) for i in range(n)] + b1) or (od / VL.REPORT_FILE).write_text(json.dumps(dict(source=VL.SOURCE_FIELD)))      # noqa: E731
    red(200)
    assert split(m)[0].extra["views"]["many"] == {} and split(m)[0].extra["views"]["alliances"] == ["red", "blue"]
    red(201)
    inp, _, rf, _ = split(m)
    v = inp.extra["views"]
    assert v["many"] == {"red": [201, 50]} and v["alliances"] == ["blue"] and v["low"] == []
    r = rf.loc[("R1", "total")]
    assert r.launch_source == "field_camera" and r.hub_launches_detected == 8 and r.confidence != "A" and "cannot be" in r.confidence_reason
    rows = {(x["slot"], x["period"]): x for x in FV.robot_launches(v, inp.periods, inp.teams)}
    assert rows["R1", "total"]["source"] == "none" and rows["R1", "total"]["shots"] is None and rows["B1", "total"]["shots"] == 12
    assert (FV.read(m, None, 0, 10 ** 9, without=["red"])["events"].alliance == "blue").all()
    (od / VL.REPORT_FILE).write_text(json.dumps(dict(source="alliance_view")))                                  # Ontario's views: never
    assert split(m)[0].extra["views"]["many"] == {}


@pytest.mark.parametrize("red", [201, 30])      # more attempts than there can have been, and far too few
def test_where_the_older_launches_split_the_fuel_they_keep_their_own_throws(match, monkeypatch, red):
    """FRC_THROWS_BOTH: the joined throws go with the newer count; an alliance that falls back is split as without the switch."""
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    od = cfg.out_dir(m)
    L = pd.read_csv(od / "launches.csv", keep_default_na=False)
    hp = [dict(L.iloc[0], launch_frame=f, slot="", team="", best_slot=f"HP_{al}", candidates=f"HP_{al}", unassigned_reason="human_player", launch_x=x, launch_y=4.0)
          for al, x in (("red", 16.4), ("blue", 0.1)) for f in (110, 230)]
    pd.concat([L, pd.DataFrame(hp)], ignore_index=True).sort_values("launch_frame", kind="stable").to_csv(od / "launches.csv", index=False)
    views([(100 + 3 * i, "R1", "own_hub", 0) for i in range(red)] + [(100 + 20 * i, "B1", "own_hub", 0) for i in range(12)])
    joined = [dict(launch_frame=f, alliance=al, points=9, first=f, last=f, by=by) for al in ("red", "blue")
              for f, by in ((110, "another flight"), (230, "both"), (150, "newer"), (170, "newer"), (190, "newer"))]
    pd.DataFrame(joined).to_csv(od / VL.THROWS_FILE, index=False)

    used, keep = [], FV.human_rows
    monkeypatch.setattr(FV, "human_rows", lambda *a, **k: used.append(keep(*a, **k)) or used[-1])

    def made(counts):
        (od / VL.REPORT_FILE).write_text(json.dumps(dict(source=VL.SOURCE_FIELD, throws={al: dict(counts=counts, field_shows=20.0) for al in ("red", "blue")})))
        inp, _, rf, af = split(m)
        h = used[-1][0]
        h = h[h.unassigned_reason == "human_player"]
        return inp, {al: sorted(h.launch_frame[h.best_slot == f"HP_{al}"]) for al in ("red", "blue")}, rf, af

    one, both = made("field_camera"), made(VL.BOTH)
    assert one[0].extra["views"]["alliances"] == both[0].extra["views"]["alliances"] == ["blue"]
    assert one[1] == {"red": [110, 230], "blue": [110, 230]} and both[1] == {"red": [110, 230], "blue": [150, 170, 190, 230]}
    assert both[0].extra["people"] == {"blue": (2, 4)} and "people" not in one[0].extra
    mine = [k for k in one[2].index if k[0][0] == "R"]
    pd.testing.assert_frame_equal(one[2].loc[mine], both[2].loc[mine])
    pd.testing.assert_frame_equal(one[3].loc[["red"]], both[3].loc[["red"]])


def _in_the_field_camera(m, throws=()):
    """the counts as the field camera's counter leaves them, with flights that fit no robot"""
    od = cfg.out_dir(m)
    (od / VL.REPORT_FILE).write_text(json.dumps(dict(source=VL.SOURCE_FIELD)))
    ev = pd.read_csv(od / VL.EVENTS_FILE, keep_default_na=False)
    more = events([(f, "R1", "human_player", 0) for f in throws]).assign(slot="", team="")
    pd.concat([ev, more], ignore_index=True).to_csv(od / VL.EVENTS_FILE, index=False)


def test_fuel_without_an_attempt_goes_to_the_human_player_whose_throw_was_seen(match, monkeypatch):
    """2026flta: 14% of the fuel had no source; the counter had seen people's throws before a good third of it."""
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    ov = pd.read_csv(cfg.out_dir(m) / "overlay.csv")
    for f in (700, 702, 850):                                       # three more on the bar, long after the last attempt
        ov.loc[ov.frame >= f, "red_fuel"] += 1
    ov.to_csv(cfg.out_dir(m) / "overlay.csv", index=False)
    robots = ["fuel_est", "fuel_low"]
    views()
    _in_the_field_camera(m)
    _, _, r0, a0 = split(m)
    assert a0.loc[("red", "total")].unattributed == 3 and a0.loc[("red", "total")].human_player == 0
    views()
    _in_the_field_camera(m, throws=[700 - LAG, 150])                 # one before the first two; one while robots fire: they keep their fuel
    _, _, r1, a1 = split(m)
    assert a1.loc[("red", "total")].human_player == 2 and a1.loc[("red", "total")].unattributed == 1 and a1.check_sum_ok.all()
    pd.testing.assert_frame_equal(r0[robots], r1[robots])
    (cfg.out_dir(m) / VL.REPORT_FILE).write_text(json.dumps(dict(source="alliance_view")))                       # Ontario's views: never
    assert split(m)[3].loc[("red", "total")].unattributed == 3


def test_a_count_of_too_few_is_kept_where_the_older_launches_explain_less(match, monkeypatch):
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    b1 = [(100 + 20 * i, "B1", "own_hub", 0) for i in range(12)]
    few = [(100 + 7 * i, "R1", "own_hub", 0) for i in range(35)]     # 35 of 50: too few, but spread over all of the fuel
    views(few + b1)
    assert split(m)[0].extra["views"]["low"] == ["red"]              # the alliance views fall back as before
    L = pd.read_csv(cfg.out_dir(m) / "launches.csv", keep_default_na=False)
    full, od = L.copy(), cfg.out_dir(m)
    L[~(L.slot.isin(["R1", "R2"]) & (L.launch_frame > 130))].to_csv(od / "launches.csv", index=False)
    _in_the_field_camera(m)
    inp, _, rf, _ = split(m)
    v = inp.extra["views"]
    assert v["low"] == [] and v["few"] == ["red"] and v["alliances"] == ["red", "blue"]
    r = rf.loc[("R1", "total")]
    assert r.launch_source == VL.SOURCE_FIELD and r.confidence != "A" and "fewer scoring attempts" in r.confidence_reason
    n = {(x["slot"], x["period"]): x for x in FV.robot_launches(v, inp.periods, inp.teams)}
    assert n["R1", "total"]["attempts_low"] is True and n["B1", "total"]["attempts_low"] is False
    full.to_csv(od / "launches.csv", index=False)                    # older launches all over the match: they explain as much
    assert split(m)[0].extra["views"]["low"] == ["red"]


def test_a_robot_that_did_not_play_has_no_attempts_at_all(match, monkeypatch, tmp_path):
    """2026onwel_qm17: far fewer attempts than fuel, and the high of the robot that was not there was all of its alliance's fuel, 75."""
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    views([(100 + 7 * i, "R1", "own_hub", 0) for i in range(35)] + [(100 + 20 * i, "B1", "own_hub", 0) for i in range(12)])
    p = tmp_path / m / "tracks.csv"
    t = pd.read_csv(p)
    assert fuel.LOST.absent(split(m)[0]) == set()
    t.loc[t.slot == "R3", ["x_m", "y_m"]] = np.nan
    t.loc[t.slot == "R3", "status"] = "absent"
    t.to_csv(p, index=False)
    inp = split(m)[0]
    assert fuel.LOST.absent(inp) == {"R3"}
    v = {**inp.extra["views"], "low": ["red"], "alliances": ["blue"]}
    kw = dict(bar={("red", n): 25 for n, _, _ in inp.periods}, unseen={("R3", "total"): 9}, lost={("R3", "total"): (0, 4)})
    old, new = ({(r["slot"], r["period"]): r for r in FV.robot_launches(v, inp.periods, inp.teams, **kw, **k)} for k in ({}, dict(absent={"R3"})))
    assert old["R3", "teleop"]["shots_high"] > 0
    gone = [r for (s, _), r in new.items() if s == "R3"]
    assert len(gone) == sum(s == "R3" for s, _ in old) and all((r["shots"], r["shots_low"], r["shots_high"], r["shots_added"]) == (0, 0, 0, 0) for r in gone)
    assert {k: r for k, r in new.items() if k[0] != "R3"} == {k: r for k, r in old.items() if k[0] != "R3"}


def test_an_attempt_belongs_to_the_alliance_of_its_robot(match, monkeypatch):
    """The shots stage may give a flight to a robot of the other alliance than its best fit's. With counts for one alliance only it was in both, or in none."""
    m, views = match
    monkeypatch.setenv(FV.ENV, "1")
    p = cfg.out_dir(m) / "launches.csv"
    L = pd.read_csv(p)
    L.loc[L.slot == "B1", "best_slot"] = "R1"      # blue's 12 and one of red's
    L.loc[L.index[L.slot == "R2"][0], "best_slot"] = "B1"
    L.to_csv(p, index=False)
    views(fitted=("red",))                          # red is counted in its alliance view, blue by the field camera
    inp, _, rf, _ = split(m)
    assert rf.loc[("B1", "total")].hub_launches_detected == 12 and abs(rf.loc[("B1", "total")].fuel_est - 12) <= 1      # were lost: 0
    assert (inp.launches.slot == "R2").sum() == 10                                                                    # one of them was there twice


def test_the_counting_tail_ends_where_the_arrow_comes_on_again(match):
    """The bar counts on for some seconds after a hub's arrow goes off. What it counts once the arrow is on again is no such tail, but made it up to 6 s long."""
    m, _ = match
    p = cfg.out_dir(m) / "overlay.csv"
    o = pd.read_csv(p)
    o["red_arrow"] = ~o.frame.between(200, 229)
    o.to_csv(p, index=False)
    inp = fuel.load_inputs(m)
    assert 20 <= inp.tail < 30
