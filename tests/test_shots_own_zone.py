"""The own-zone rule (shots.own_zone_rule, since 2026-12-15): a launch that starts with its launcher on its own side
of the neutral zone (own alliance zone or own hub/bump/trench band) is a shot at its own hub, never a pass; and the
relabel path (shots_relabel.relabel) gives the same files as the end of a full shots run.
Run: python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py tests/test_shots_own_zone.py"""
import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from frc_vision_scout import config as cfg
from frc_vision_scout import field_geometry as GEO
from frc_vision_scout import shots as S
from frc_vision_scout import shots_relabel as R
from frc_vision_scout.field import zone_of

XB, XR = S.OWN_SIDE_X_BLUE, S.OWN_SIDE_X_RED
TOL = S.OWN_SIDE_TOL_M
NF = 120  # frames 100..219 (longer than the rate windows)
F0 = 100
# robot centre x per slot (constant over the frames); y mid-field
POS = {"R1": 14.0,           # red alliance zone
       "R2": XR,             # on red's line (hub's neutral-side face): own side
       "R3": XR - TOL - 0.01,  # 1 cm beyond the tolerance: neutral zone
       "B1": 2.0,            # blue alliance zone
       "B2": 4.6,            # blue hub/bump/trench band
       "B3": XB + TOL + 0.01}  # 1 cm beyond the tolerance: neutral zone


class _Patch:
    def __init__(self):
        self.undo = []

    def setattr(self, obj, name, v):
        self.undo.append((obj, name, getattr(obj, name)))
        setattr(obj, name, v)

    def close(self):
        for obj, name, v in reversed(self.undo):
            setattr(obj, name, v)


def _tracks(pos=POS):
    rows = []
    for f in range(F0, F0 + NF):
        for s in S.SLOTS:
            rows.append(dict(frame=f, t=f / 30.0, slot=s, team=100 + S.SLOTS.index(s),
                             alliance="red" if s[0] == "R" else "blue", x_m=pos[s], y_m=GEO.CENTER_Y,
                             status="detected"))
    df = pd.DataFrame(rows)
    df["team"] = df["team"].astype("Int64")
    return df


def _row(i, target, slot="", best="", cands="", why="", land_zone="", land_x=8.0):
    best = best or slot
    return dict(launch_frame=F0 + 2 + i, t=(F0 + 2 + i) / 30.0, slot=slot, team=None, alliance="", u0=1.0 + i, v0=2.0,
                target=target, end_frame=F0 + 20 + i, u1=3.0, v1=4.0, n_points=8, conf=0.5,
                land_zone=land_zone if target == "pass" else "", candidates=cands or best, best_slot=best,
                unassigned_reason=why, dchi2=9.0, hub_margin=20.0, rms_px=1.0, first_frame=F0 + 2 + i, parts=1,
                launch_x=0.0, launch_y=0.0, launch_z=0.5, vx=1.0, vy=0.0, vz=5.0, speed_mps=5.1, apex_m=2.0,
                hub_dist_m=np.nan, land_x=land_x, land_y=4.0, extrap_s=0.0, launcher_status="detected",
                launcher_coast_frames=0, stream_px=np.nan, dupes=0)


CASES = [  # (row kwargs, expected target, expected rule)
    (dict(target="pass", slot="B1", land_zone="neutral_zone"), "own_hub", "own_zone"),      # blue, own alliance zone
    (dict(target="pass", slot="B2", land_zone="neutral_zone"), "own_hub", "own_zone"),      # blue, own hub band
    (dict(target="pass", slot="B3", land_zone="blue_alliance_zone"), "pass", ""),           # blue, neutral zone
    (dict(target="pass", slot="R1", land_zone="neutral_zone"), "own_hub", "own_zone"),      # red, own alliance zone
    (dict(target="pass", slot="R2", land_zone="neutral_zone"), "own_hub", "own_zone"),      # red, on the boundary
    (dict(target="pass", slot="R3", land_zone="red_alliance_zone"), "pass", ""),            # red, 1 cm beyond the tolerance
    (dict(target="pass", best="B1", cands="B1;B2", why="ambiguous"), "own_hub", "own_zone"),  # no launcher, all own
    (dict(target="pass", best="B1", cands="B1;B3", why="ambiguous"), "pass", ""),           # no launcher, one outside
    (dict(target="pass", best="R1", cands="R1;R2", why="robots_disabled"), "own_hub", "own_zone"),
    (dict(target="pass", best="B1", cands="B1;HP_blue", why="ambiguous"), "pass", ""),      # a human player candidate
    (dict(target="pass", best="HP_blue", why="human_player"), "pass", ""),                  # human player
    (dict(target="unknown", slot="B1"), "unknown", ""),                                     # unknown untouched
    (dict(target="unknown", best="R1", cands="R1;R2", why="ambiguous"), "unknown", ""),
    (dict(target="own_hub", slot="B1"), "own_hub", ""),                                     # a shot from the own side stays
    (dict(target="own_hub", slot="B3"), "pass", "outside_zone"),                            # from the middle: never a shot
    (dict(target="own_hub", slot="R3", land_x=12.0), "pass", "outside_zone"),
    (dict(target="own_hub", best="B3", cands="B3;B1", why="ambiguous"), "own_hub", ""),     # who fired is open: as it was
    (dict(target="own_hub", best="B3", why="coasted"), "own_hub", ""),
    (dict(target="own_hub", best="HP_blue", why="human_player"), "own_hub", ""),
    (dict(target="unknown", slot="B3", land_x=XB + TOL + 0.01 - 3.05), "pass", "outside_zone"),   # 10 ft nearer its wall
    (dict(target="unknown", slot="B3", land_x=XB + TOL + 0.01 - 3.04), "unknown", ""),
    (dict(target="unknown", slot="B3", land_x=14.0), "unknown", ""),                        # the other way
    (dict(target="unknown", slot="B3", land_x=float("nan")), "unknown", ""),
    (dict(target="unknown", slot="R3", land_x=XR - TOL - 0.01 + 3.05), "pass", "outside_zone"),
    (dict(target="pass", slot="B1", best="R3", cands="R3;B1", why="stream"), "own_hub", "own_zone"),  # slot decides
]


def _launches():
    L = pd.DataFrame([_row(i, **kw) for i, (kw, _, _) in enumerate(CASES)], columns=S.LAUNCH_COLS[:-2])
    L["team"] = pd.array([100 + S.SLOTS.index(s) if s else None for s in L.slot], dtype="Int64")
    return L


def test_on_own_side_boundaries():
    assert S.on_own_side("blue", 0.0) and S.on_own_side("blue", GEO.ALLIANCE_ZONE_DEPTH + 0.1)
    assert S.on_own_side("blue", XB) and S.on_own_side("blue", XB + TOL) and not S.on_own_side("blue", XB + TOL + 1e-6)
    assert S.on_own_side("red", GEO.FIELD_LENGTH) and S.on_own_side("red", XR)
    assert S.on_own_side("red", XR - TOL) and not S.on_own_side("red", XR - TOL - 1e-6)
    assert abs(TOL - 0.40) < 1e-12   # about half a robot with bumpers (see shots.OWN_SIDE_TOL_M)
    assert not S.on_own_side("red", 2.0) and not S.on_own_side("blue", 14.0)
    assert not S.on_own_side("blue", float("nan")) and not S.on_own_side("", 1.0)
    # the boundary is the neutral-side face of each hub (hub centre + 23.5 in), symmetric about the centre line
    assert abs(XB - (GEO.HUB_BLUE[0] + GEO.HUB_SIZE / 2)) < 1e-9
    assert abs((GEO.FIELD_LENGTH - XR) - XB) < 1e-9


def test_rule_cases():
    rob = S.RobotTable(_tracks())
    L = _launches()
    out = S.own_zone_rule(L, rob)
    for i, (kw, tgt, rule) in enumerate(CASES):
        assert out.target[i] == tgt, (i, kw, out.target[i])
        assert out.target_rule[i] == rule, (i, kw, out.target_rule[i])
        assert out.target_fit[i] == kw["target"], i
        if rule == "outside_zone":
            assert out.land_zone[i] == zone_of(np.array([L.land_x[i], L.land_y[i]])), i
        elif rule:
            assert out.land_zone[i] == "", i
        else:
            assert out.land_zone[i] == L.land_zone[i], i
    # nothing but target / land_zone changes, and the input is not modified
    cols = [c for c in L.columns if c not in ("target", "land_zone")]
    pd.testing.assert_frame_equal(out[cols], L[cols])
    assert (L.target == [kw["target"] for kw, _, _ in CASES]).all()
    # idempotent: applying the rule to its own output gives the same table
    pd.testing.assert_frame_equal(S.own_zone_rule(out, rob), out)


def test_tolerance_edge_both_alliances():
    """Robots a little past their line (up to OWN_SIDE_TOL_M, inclusive) still count as on their own side; 1 cm
    further they do not. Both alliances, attributed and unattributed."""
    pos = {"B1": XB + 0.1,          # like 2026oncmp2_qm75 B1 in auto: against its hub, 0.1 m past the line
           "B2": XB + TOL,          # on the tolerance edge
           "B3": XB + TOL + 0.01,   # beyond it
           "R1": XR - 0.1, "R2": XR - TOL, "R3": XR - TOL - 0.01}
    rob = S.RobotTable(_tracks(pos))
    rows = [(dict(slot="B1"), "own_hub"), (dict(slot="B2"), "own_hub"), (dict(slot="B3"), "pass"),
            (dict(slot="R1"), "own_hub"), (dict(slot="R2"), "own_hub"), (dict(slot="R3"), "pass"),
            (dict(best="B1", cands="B1;B2", why="ambiguous"), "own_hub"),
            (dict(best="B2", cands="B2;B3", why="ambiguous"), "pass"),       # the farthest candidate decides
            (dict(best="R2", cands="R1;R2", why="coasted"), "own_hub"),
            (dict(best="R2", cands="R2;R3", why="robots_disabled"), "pass")]
    L = pd.DataFrame([_row(i, "pass", **kw) for i, (kw, _) in enumerate(rows)], columns=S.LAUNCH_COLS[:-2])
    out = S.own_zone_rule(L, rob)
    assert list(out.target) == [t for _, t in rows], list(out.target)
    assert list(out.target_rule) == ["own_zone" if t == "own_hub" else "" for _, t in rows]


def test_rule_uses_position_at_launch_frame():
    """The launcher's position at the launch frame decides (a robot that drives out of its zone afterwards)."""
    tr = _tracks()
    late = (tr.slot == "B1") & (tr.frame > F0 + 5)
    tr.loc[late, "x_m"] = 8.0
    rob = S.RobotTable(tr)
    L = pd.DataFrame([_row(0, "pass", slot="B1"), _row(10, "pass", slot="B1")], columns=S.LAUNCH_COLS[:-2])
    out = S.own_zone_rule(L, rob)
    assert list(out.target) == ["own_hub", "pass"]


def test_an_estimated_launcher_position_keeps_the_label():
    """From outside, only a launcher the tracker found in that very frame turns a shot into a pass."""
    tr = _tracks()
    tr.loc[tr.frame == F0 + 12, "status"] = "coasted"
    L = pd.DataFrame([_row(10, "own_hub", slot="B3"), _row(11, "own_hub", slot="B3")], columns=S.LAUNCH_COLS[:-2])
    out = S.own_zone_rule(L, S.RobotTable(tr))
    assert list(out.target) == ["own_hub", "pass"] and list(out.target_fit) == ["own_hub", "own_hub"]


def _write_match(od: Path, L: pd.DataFrame, tracks: pd.DataFrame):
    od.mkdir(parents=True, exist_ok=True)
    L.to_csv(od / "launches.csv", index=False)
    tracks.to_csv(od / "tracks.csv", index=False)
    (od / "overlay_summary.json").write_text(json.dumps({
        "events": {"match_start": F0, "auto_end": F0 + 10, "teleop_start": F0 + 12, "match_end": F0 + NF - 1},
        "shift_changes": [{"frame": F0 + 12, "shift": 1}, {"frame": F0 + 25, "shift": 2}]}))
    (od / "shots_report.json").write_text(json.dumps({"frames": [F0, F0 + NF - 1], "detection_stats": {"frames": NF},
                                                      "parameters": {"FPS": 30.0}, "runtime_s": 1.0,
                                                      "peak_rss_mb": 1.0}))


def test_relabel_equals_full_run_tail():
    """shots_relabel on a stored table written WITHOUT the rule gives byte-identical launches.csv, shooting.csv and
    shots_summary.csv to the full run's tail (own_zone_rule on the in-memory table, then write_outputs)."""
    m = "testmatch_own_zone"
    p = _Patch()
    try:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            tracks = _tracks()
            L = _launches()
            # full run: detect_launches ends with own_zone_rule, run() writes through write_outputs
            p.setattr(cfg, "OUT_DIR", td / "full")
            p.setattr(cfg, "WORK_DIR", td / "work")
            _write_match(td / "full" / m, L, tracks)
            cfg._FPS_CACHE[m] = R.fps_from_report(m)
            rob = S.RobotTable(tracks)
            S.write_outputs(m, S.own_zone_rule(L, rob), {"frames": NF}, tracks, rob, frames=[F0, F0 + NF - 1],
                            verify=False)
            # relabel: the stored table as an older shots stage wrote it (no rule columns)
            p.setattr(cfg, "OUT_DIR", td / "relabel")
            _write_match(td / "relabel" / m, L, tracks)
            rep = R.relabel(m, verify=False)
            for n in ("launches.csv", "shooting.csv", "shots_summary.csv"):
                a = (td / "full" / m / n).read_bytes()
                b = (td / "relabel" / m / n).read_bytes()
                assert a == b, n
            assert rep["relabel"]["launches_changed"] == sum(1 for _, _, r in CASES if r)
            assert rep["runtime_s"] == 1.0 and rep["detection_stats"] == {"frames": NF}
            # relabelling twice changes nothing more
            b1 = (td / "relabel" / m / "launches.csv").read_bytes()
            assert R.relabel(m, verify=False)["relabel"]["launches_changed"] == 0
            assert (td / "relabel" / m / "launches.csv").read_bytes() == b1
            # downstream counts follow the new labels
            sm = pd.read_csv(td / "relabel" / m / "shots_summary.csv")
            by = sm.groupby("slot")[["launches_own_hub", "launches_pass"]].sum()
            assert by.loc["B1", "launches_own_hub"] == 3 and by.loc["B1", "launches_pass"] == 0   # incl. the stream row
            assert by.loc["B3", "launches_pass"] == 3 and by.loc["R3", "launches_pass"] == 3
            assert by.loc["B3", "launches_own_hub"] == by.loc["R3", "launches_own_hub"] == 0
            assert by.loc["R2", "launches_own_hub"] == 1
            sh = pd.read_csv(td / "relabel" / m / "shooting.csv")
            assert sh[sh.slot == "B1"].pass_rate_bps.max() == 0 and sh[sh.slot == "B1"].hub_rate_bps.max() > 0
            Ln = S.load_launches(m)
            assert set(Ln.target_rule) == {"", "own_zone", "outside_zone"}
            assert (Ln.target_fit[Ln.target_rule == "own_zone"] == "pass").all()
    finally:
        p.close()
        cfg._FPS_CACHE.pop(m, None)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
