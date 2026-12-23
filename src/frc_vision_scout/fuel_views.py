"""Fuel per robot from the launches counted in the alliance views (OPT-IN: FRC_FUEL_FROM_VIEWS=1; off = nothing changes).

The fuel stage shares each ball the score bar counts among the alliance's robots by the launches seen a moment before
(fuel.py). The field camera's launch finder (shots.py) misses most balls of a fast shooter. The launch counter of the
alliance views (view_launches.py) finds about nine in ten. With this switch
  - the batch runs the counter BEFORE the fuel stage (FRC_VIEW_LAUNCHES is not needed), and
  - for every alliance whose own alliance camera could be placed (view_fitted), the robots' launches come from
    view_launches.csv; a flight marked maybe_two counts as two balls. Human throws still come from the field camera, which
    is the better of the two there. An alliance without a usable view, or a match without the counter's files, is split as
    before from launches.csv.
Everything else of the model is unchanged: the delay between launch and count is fitted per match, partners share by
their launches (one hit rate per alliance: a rate per robot, fitted on the bar, was no better in simulation), balls with
no launch before them stay unattributed, and robots + human player + unattributed = the bar. One rule is new: a robot is
never given more balls than the high of its launch count (caps()); what is left goes to the others who launched, or stays
unattributed.
The passes (view_passes.py, FRC_VIEW_PASSES) play no part in the split; with_passes() puts them into the export's table.
The stage also writes launches per robot at the own hub (robot_launches()), with a low and a high, for the whole match and
every period. They go to fuel_report.json "robot_launches" and from there to the export's meta.json tables.robot_launches.
There, where the names' certainty is known (identity_certainty.py), with_unsure() fills shots_unsure: how many of the shots were
fired while the robot's name was unknown.
Experiment 103 (docs/pipeline.md, "Fuel from the alliance views").
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

from .config import out_dir

ENV = "FRC_FUEL_FROM_VIEWS"
METHOD = "alliance_views_v1"      # fuel_report.json / meta.json: how the robots' launches were counted
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
ALLIANCES = ("red", "blue")
DOUBT_FUEL, DOUBT_RATIO = 100, 2.0   # in Ontario at most 1.74 times the bar on real matches, 1.96 in simulation (experiment 102)


def enabled() -> bool:
    """FRC_FUEL_FROM_VIEWS: 1/on/true/yes = on; unset, empty or 0/off/false/no = off (the default)."""
    v = os.environ.get(ENV, "").strip().lower()
    if v in ("", "0", "off", "false", "no"):
        return False
    if v in ("1", "on", "true", "yes"):
        return True
    raise ValueError(f"{ENV}={v!r}: use 1/on or 0/off")


def count_launches(match_id: str) -> bool:
    """The launch counter before the fuel stage (batch). A failure is printed and leaves no files, so the match is split
    from the field camera's launches as without the switch."""
    from . import view_launches as VL

    for f in (VL.EVENTS_FILE, VL.ROBOTS_FILE, VL.REPORT_FILE):   # never the files of an earlier run on other tracks
        (out_dir(match_id) / f).unlink(missing_ok=True)
    try:
        return VL.run(match_id) is not None
    except Exception as e:  # noqa: BLE001 - the fuel stage has its fallback
        print(f"  view launches: skipped, fuel from the field camera's launches ({type(e).__name__}: {e})", flush=True)
        for f in (VL.EVENTS_FILE, VL.ROBOTS_FILE, VL.REPORT_FILE):
            (out_dir(match_id) / f).unlink(missing_ok=True)
        return False


def _al(slot: str) -> str:
    return "red" if slot[0] == "R" else "blue"


def read(match_id: str, fm, f0: int, f1: int, unknown=None) -> dict:
    """The counter's rows of the alliances it can be used for, in the frames the fuel model works on (broadcast stalls
    cut). {"alliances": [], "events": empty} when the counter did not run or no alliance camera was placed.
    unknown(slot, video frame): adds the column unsure, whether the robot's name was unknown when it launched."""
    from . import view_launches as VL

    od = out_dir(match_id)
    none = dict(alliances=[], source=VL.SOURCE, events=pd.DataFrame(columns=["launch_frame", "slot", "alliance", "target", "evidence",
                                                           "maybe_two"]))
    if not (od / VL.EVENTS_FILE).exists() or not (od / VL.ROBOTS_FILE).exists():
        return none
    rob = pd.read_csv(od / VL.ROBOTS_FILE)
    als = [a for a in ALLIANCES if (rob.alliance == a).any() and (rob[rob.alliance == a].view_fitted == 1).all()]
    if not als:
        return none
    ev = pd.read_csv(od / VL.EVENTS_FILE, keep_default_na=False)
    if unknown is not None:
        ev["unsure"] = np.array([unknown(s, int(f)) for s, f in zip(ev.slot, ev.launch_frame)], bool)
    if fm is not None and not fm.empty and len(ev):
        ev = fm.to_match_rows(ev, "launch_frame")
    ev = ev[ev.alliance.isin(als) & (ev.slot != "") & (ev.launch_frame >= f0) & (ev.launch_frame <= f1)]
    rep = od / VL.REPORT_FILE
    source = json.loads(rep.read_text()).get("source", VL.SOURCE) if rep.exists() else VL.SOURCE
    return dict(alliances=als, source=source, events=ev.reset_index(drop=True))


def evidence_rows(hub: pd.DataFrame, views: dict, tr: pd.DataFrame) -> pd.DataFrame:
    """hub (own-hub launches of launches.csv) with the robots' launches of every alliance in views replaced by the
    counter's. Column balls: how many balls the row stands for."""
    als = views["alliances"]
    al = hub.best_slot.fillna("").map(lambda s: "" if not s else s.split("_")[1] if "_" in s else _al(s))
    keep = hub[~al.isin(als) | (hub.unassigned_reason == "human_player")].assign(balls=1.0)
    v = views["events"]
    v = v[v.target == "own_hub"]
    where = set()
    if "status" in tr:
        t = tr[tr.status != "detected"]
        where = set(zip(t.frame.astype(int), t.slot))
    new = pd.DataFrame(dict(
        launch_frame=v.launch_frame.astype(int), slot=v.slot, best_slot=v.slot, candidates=v.slot, target="own_hub",
        unassigned_reason="", balls=1.0 + v.maybe_two.astype(float),
        launcher_status=["coasted" if (int(f), s) in where else "detected" for f, s in zip(v.launch_frame, v.slot)]))
    if not len(new):
        return keep.reset_index(drop=True)
    return pd.concat([keep, new], ignore_index=True).sort_values("launch_frame", kind="stable", ignore_index=True)


def shots_of(views: dict, slot: str, a: int, b: int) -> tuple[int, int, int]:
    """(count, low, high) of a robot's launches at its own hub in frames a..b-1, by the counter's own range rule."""
    from .view_launches import SOURCE_FIELD, span

    e = views["events"]
    e = e[(e.slot == slot) & (e.target == "own_hub") & (e.launch_frame >= a) & (e.launch_frame < b)]
    two = int(e.maybe_two.sum())
    lo, hi = span(len(e), float((1 - e.evidence.astype(float)).sum()), two, views.get("source") == SOURCE_FIELD)
    return len(e) + two, lo, hi


def caps(views: dict) -> dict:
    """slot -> the most balls it can have scored: the high of its launch count. Alliances without a view: no limit."""
    return {s: shots_of(views, s, -10 ** 9, 10 ** 9)[2] for s in SLOTS if _al(s) in views["alliances"]}


def _with_sums(periods: list) -> list[tuple[str, int, int]]:
    """auto, shift1.., teleop, total from the fuel model's periods."""
    per = [(n, a, b) for n, a, b in periods if n != "post"]
    end = per[-1][2]
    return per + [("teleop", per[0][2], end), ("total", per[0][1], end)]


def doubtful(views: dict, periods: list, scored: dict) -> dict:
    """alliance -> share its low ends are taken down to, where a field-camera count (Houston, California) is hard to believe:
    more launches than DOUBT_RATIO times the fuel on the bar. scored: alliance -> (fuel on the bar, human throws seen).
    The low ends of its robots then add up to no more than the bar. The counts stay."""
    from .view_launches import SOURCE_FIELD

    out = {}
    if views.get("source") != SOURCE_FIELD:
        return out
    _, a, b = _with_sums(periods)[-1]
    for al in views["alliances"]:
        fuel, human = scored.get(al, (0, 0))
        n = sum(shots_of(views, s, a, b)[0] for s in SLOTS if _al(s) == al) + human
        if fuel >= DOUBT_FUEL and n > DOUBT_RATIO * fuel:
            out[al] = fuel / n
    return out


def robot_launches(views: dict, periods: list, teams: dict, scored: dict | None = None) -> list[dict]:
    """One row per robot and period (auto, shift1.., teleop, total): launches at the own hub (shots) with a low and a high.
    source: "alliance_view" (Ontario), "field_camera_v3" (Houston and California: the same counter in the field camera), or
    "none" without numbers for robots of an alliance without a usable view. passes, passes_low,
    passes_high and passes_open are filled by the export (with_passes), and so is shots_unsure (with_unsure)."""
    per = _with_sums(periods)
    down = doubtful(views, periods, scored or {})
    rows = []
    for s in SLOTS:
        seen = _al(s) in views["alliances"]
        for n, a, b in per:
            k, lo, hi = shots_of(views, s, a, b) if seen else (None, None, None)
            if seen and _al(s) in down:
                lo = min(lo, int(k * down[_al(s)]))
            rows.append(dict(slot=s, team=teams.get(s), alliance=_al(s), period=n,
                             source=views.get("source", "alliance_view") if seen else "none", shots=k, shots_low=lo, shots_high=hi,
                             shots_unsure=None, passes=None, passes_low=None, passes_high=None, passes_open=None))
    return rows


def with_unsure(tables: dict, match_id: str, fm, frames: dict | None, states: dict | None, tf0: int) -> dict:
    """tables with shots_unsure in robot_launches: the shots fired while the robot's name was unknown, for the export.

    states: slot -> identity state per track frame from tf0 on (identity_certainty id_state: C, P, U), None without grades;
    frames: fuel_report.json "launch_frames". Without either the column stays None. Such a shot was fired, but perhaps by a
    partner. It only is counted apart: the range does not use it, because on six simulated matches a low end without these
    shots was a quarter wider and held the truth no more often (32 of 34 robots both ways)."""
    rows = tables.get("robot_launches")
    if not rows or states is None or not frames:
        return tables

    def unknown(slot, f):
        t = states.get(slot) or ""
        return 0 <= f - tf0 < len(t) and t[f - tf0] == "U"

    ev = read(match_id, fm, *frames["window"], unknown=unknown)["events"]
    if "unsure" not in ev:
        return tables
    ev = ev[ev.unsure.astype(bool) & (ev.target == "own_hub")]
    bounds = {n: (a, b) for n, a, b in _with_sums(frames["periods"])}

    def n_unsure(r):
        a, b = bounds[r["period"]]
        return int((1 + ev.maybe_two[(ev.slot == r["slot"]) & (ev.launch_frame >= a) & (ev.launch_frame < b)]).sum())

    return dict(tables, robot_launches=[r if r.get("shots") is None or r["period"] not in bounds else
                                        r | {"shots_unsure": n_unsure(r)} for r in rows])


def with_passes(tables: dict, match_id: str, fm, frames: dict | None) -> dict:
    """tables with the passes in robot_launches, for the export: per robot and period the count with its range, and per robot
    passes_open, the share of an expected pass the field camera could show from where it passed (view_passes.open_share; a
    robot without a pass has the match's median). Low shares mean many missed passes: the count is then a lower bound.

    They stay None with FRC_VIEW_PASSES off, for a match whose files hold no passes of view_passes.py (Houston, California,
    no field calibration, counted without them) and for an alliance whose own view could not be placed: never tested."""
    from . import view_launches as VL
    from . import view_passes as PS

    rows, rep = tables.get("robot_launches"), out_dir(match_id) / VL.REPORT_FILE
    if not rows or not frames or not PS.enabled() or not rep.exists() or not json.loads(rep.read_text()).get("passes"):
        return tables
    ev = read(match_id, fm, *frames["window"])["events"]
    ev = ev[ev.target == "pass"]
    share = pd.read_csv(out_dir(match_id) / VL.ROBOTS_FILE).set_index("slot").passes_open
    bounds = {n: (a, b) for n, a, b in _with_sums(frames["periods"])}

    def filled(r):
        a, b = bounds[r["period"]]
        n = int(((ev.slot == r["slot"]) & (ev.launch_frame >= a) & (ev.launch_frame < b)).sum())
        k = float(share[r["slot"]])
        lo, hi = PS.span(n, k)
        return r | {"passes": n, "passes_low": lo, "passes_high": hi, "passes_open": round(k, 3) if np.isfinite(k) else None}

    return dict(tables, robot_launches=[r if r.get("shots") is None or r["period"] not in bounds else filled(r) for r in rows])
