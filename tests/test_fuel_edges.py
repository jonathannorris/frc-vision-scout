"""The whole fuel stage on drawn matches at the edges: no fuel at all, attempts that never reach the hub's height, a recording that begins in teleop,
two matches in one process. Run with pytest."""
import json

import numpy as np
import pandas as pd
import pytest
from test_fuel_from_views import match  # noqa: F401 - the drawn match

from frc_vision_scout import config as cfg
from frc_vision_scout import fuel
from frc_vision_scout import fuel_views as FV


@pytest.fixture
def stage(match, monkeypatch, tmp_path):  # noqa: F811
    m, views = match
    od = tmp_path / m
    monkeypatch.setenv(FV.ENV, "1")
    monkeypatch.setattr(cfg, "use_match", lambda m: None)
    monkeypatch.setattr("frc_vision_scout.overlay.require_events", lambda m: None)
    monkeypatch.setattr("frc_vision_scout.fuel_plot.plot_fuel", lambda *a: None)
    monkeypatch.setattr(fuel, "official_fuel", lambda m: {a: dict(auto=3, teleop=9) for a in ("red", "blue")})
    zones = ("red_alliance_zone", "red_hub_bump_trench", "neutral_zone", "blue_hub_bump_trench", "blue_alliance_zone", "outside")
    pd.DataFrame([dict(slot=s, alliance="red" if s[0] == "R" else "blue", distance_m=50.0, detected_frac=0.9, longest_coasted_gap_s=1.0,
                       **{f"s_{z}": 1.0 for z in zones}) for s in fuel.SLOTS]).to_csv(od / "robot_summary.csv", index=False)
    return m, views, od


def test_an_ordinary_match_keeps_no_working_columns(stage):
    m, views, od = stage
    views()
    rep = fuel.run(m, validate=False)
    assert rep["bar_vs_official"]["red"]["bar_auto_at_teleop_start"] > 0 and rep["bar_vs_official"]["red"]["bar_total"] == 50
    assert not [c for c in pd.read_csv(od / "robot_fuel.csv") if c.startswith("_")]


def test_a_match_without_fuel(stage):
    m, views, od = stage
    views()
    o = pd.read_csv(od / "overlay.csv")
    o[["red_fuel", "blue_fuel"]] = 0
    o.to_csv(od / "overlay.csv", index=False)
    fuel.run(m, validate=False)
    assert pd.read_csv(od / "robot_fuel.csv").fuel_est.sum() == 0 and "NaN" not in json.dumps(json.loads((od / "fuel_report.json").read_text())["kernel"])


@pytest.mark.parametrize("vz, some", [(1.0, False), (8.0, True)])
def test_attempts_that_never_come_up_to_the_hub(stage, vz, some):
    """Without a usable counter the kernel's checks read the flights; from the own side an attempt counts at any height (own_zone_rule)."""
    m, _, od = stage
    pd.read_csv(od / "launches.csv").assign(vz=vz, launch_z=0.5, launch_frame_f=0).to_csv(od / "launches.csv", index=False)
    fuel.run(m, validate=False)
    K = json.loads((od / "fuel_report.json").read_text())
    assert (_find(K, "flight_time_aligned") is not None) is some


def test_a_match_without_a_single_attempt(stage):
    m, views, od = stage
    for f in ("launches.csv", "shooting.csv"):
        pd.read_csv(od / f)[:0 if f[0] == "l" else None].to_csv(od / f, index=False)
    o = pd.read_csv(od / "overlay.csv")
    o[["red_fuel", "blue_fuel"]] = 0
    o.to_csv(od / "overlay.csv", index=False)
    fuel.run(m, validate=False)                                   # split by the field camera
    views(rows=[])
    fuel.run(m, validate=False)                                   # and by the counter
    assert pd.read_csv(od / "robot_fuel.csv").fuel_est.sum() == 0


def test_a_robot_whose_flights_never_reach_the_hubs_height_has_no_flight_time(stage):
    """It was NaN in fuel_report.json, which is not JSON (2026mrcmp_qm36, 2026nccab_qm6)."""
    m, _, od = stage
    L = pd.read_csv(od / "launches.csv").assign(launch_z=0.5, launch_frame_f=0)
    L.assign(vz=np.where(L.slot == "R1", 1.0, 8.0)).to_csv(od / "launches.csv", index=False)
    fuel.run(m, validate=False)
    text = (od / "fuel_report.json").read_text()
    got = _find(json.loads(text), "flight_time_s_by_slot")
    assert "NaN" not in text and "R1" not in got and got["B1"] > 0


def test_the_distance_to_the_hub_is_to_that_of_the_robot_the_attempt_went_to(stage):
    m, _, od = stage
    L = pd.read_csv(od / "launches.csv").assign(launch_z=0.5, launch_frame_f=0, vz=8.0)
    L.loc[L.slot == "R1", "best_slot"] = "B1"                     # shots.resolve_by_stream gave them to R1
    L.to_csv(od / "launches.csv", index=False)
    fuel.run(m, validate=False)
    assert _find(json.loads((od / "fuel_report.json").read_text()), "hub_distance_m_by_slot")["R1"] < 4


def test_the_scoreboard_check_counts_an_attempt_for_the_robot_it_went_to_and_has_no_nan(stage, monkeypatch):
    from frc_vision_scout import shots_verify as SV

    m, _, od = stage
    monkeypatch.setattr(SV, "load_overlay", lambda _: pd.read_csv(od / "overlay.csv"))
    monkeypatch.setattr(SV, "load_summary", lambda _: json.loads((od / "overlay_summary.json").read_text()))
    L = pd.read_csv(od / "launches.csv")
    L.loc[L.slot == "R1", "best_slot"] = "B1"
    got = SV.scoreboard(m, L)
    want = SV.scoreboard(m, L.assign(best_slot=L.slot))
    assert got == want and got["red"] != got["blue"]
    assert "NaN" not in json.dumps(SV.scoreboard(m, L[L.slot == "B1"]))      # red without an attempt: no correlation


def _find(d, key):
    if isinstance(d, dict):
        if key in d:
            return d[key]
        return next((x for v in d.values() if (x := _find(v, key)) is not None), None)
    return None


def test_a_recording_that_begins_in_teleop_has_no_auto_on_the_bar(stage):
    m, views, od = stage
    views()
    p = od / "overlay_summary.json"
    d = json.loads(p.read_text())
    d["events"].update(auto_end=0, teleop_start=0)
    p.write_text(json.dumps(d))
    g = fuel.run(m, validate=False)["bar_vs_official"]
    assert g["red"]["bar_auto_at_teleop_start"] == 0 and g["red"]["bar_total"] == 50      # it used to be the whole match's 50


def test_notes_do_not_go_from_one_match_to_the_next(stage, monkeypatch):
    m, views, od = stage
    views()
    monkeypatch.setitem(fuel.NOTES, "R1", "said of the match before")
    fuel.run(m, validate=False)
    assert "match before" not in (od / "scouting_summary.csv").read_text()


def test_nothing_left_for_either_camera_is_an_empty_table(tmp_path):
    """The only attempts lie where the alliance camera's picture stood still, and the field camera saw none there."""
    pd.DataFrame(columns=["launch_frame", "t", "slot", "team", "alliance", "target", "n_points"]).to_csv(tmp_path / "launches.csv", index=False)
    ev = pd.DataFrame(dict(launch_frame=[50], t=[1.7], slot=["R1"], team=[1], alliance=["red"], target=["own_hub"], evidence=[0.9], seen_by=["arc"],
                           points=[20], maybe_two=[0]))
    out = FV.with_field(ev, {"red": [(0, 100)]}, tmp_path)
    assert len(out) == 0 and list(out) == [*ev, "field"] and np.issubdtype(out.launch_frame.dtype, np.integer)
