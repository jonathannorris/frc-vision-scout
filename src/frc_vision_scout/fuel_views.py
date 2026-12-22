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
The stage also writes launches per robot (robot_launches()), shots and passes, with a low and a high, for the whole match and
every period. They go to fuel_report.json "robot_launches" and from there to the export's meta.json tables.robot_launches.
Experiment 103 (docs/pipeline.md, "Fuel from the alliance views").
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from .config import out_dir

ENV = "FRC_FUEL_FROM_VIEWS"
METHOD = "alliance_views_v1"      # fuel_report.json / meta.json: how the robots' launches were counted
SAME_PASS = 3                     # frames: a pass both cameras saw
PASS_LOW, PASS_HIGH = (4.0, 0.30), (5.0, 0.60)   # range of a robot's passes: count -/+ (balls, share); experiment 103
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
ALLIANCES = ("red", "blue")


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


def read(match_id: str, fm, f0: int, f1: int) -> dict:
    """The counter's rows of the alliances it can be used for, in the frames the fuel model works on (broadcast stalls
    cut). {"alliances": [], "events": empty} when the counter did not run or no alliance camera was placed."""
    from . import view_launches as VL

    od = out_dir(match_id)
    none = dict(alliances=[], events=pd.DataFrame(columns=["launch_frame", "slot", "alliance", "target", "evidence",
                                                           "maybe_two"]))
    if not (od / VL.EVENTS_FILE).exists() or not (od / VL.ROBOTS_FILE).exists():
        return none
    rob = pd.read_csv(od / VL.ROBOTS_FILE)
    als = [a for a in ALLIANCES if (rob.alliance == a).any() and (rob[rob.alliance == a].view_fitted == 1).all()]
    if not als:
        return none
    ev = pd.read_csv(od / VL.EVENTS_FILE, keep_default_na=False)
    if fm is not None and not fm.empty and len(ev):
        ev = fm.to_match_rows(ev, "launch_frame")
    ev = ev[ev.alliance.isin(als) & (ev.slot != "") & (ev.launch_frame >= f0) & (ev.launch_frame <= f1)]
    return dict(alliances=als, events=ev.reset_index(drop=True))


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
    from .view_launches import span

    e = views["events"]
    e = e[(e.slot == slot) & (e.target == "own_hub") & (e.launch_frame >= a) & (e.launch_frame < b)]
    two = int(e.maybe_two.sum())
    lo, hi = span(len(e), float((1 - e.evidence.astype(float)).sum()), two)
    return len(e) + two, lo, hi


def caps(views: dict) -> dict:
    """slot -> the most balls it can have scored: the high of its launch count. Alliances without a view: no limit."""
    return {s: shots_of(views, s, -10 ** 9, 10 ** 9)[2] for s in SLOTS if _al(s) in views["alliances"]}


def _passes(view: list, field: list) -> int:
    """Passes seen by either camera; one seen by both (within SAME_PASS frames) counts once."""
    free, n = list(view), len(view)
    for f in field:
        near = [x for x in free if abs(x - f) <= SAME_PASS]
        if near:
            free.remove(min(near, key=lambda x: abs(x - f)))
        else:
            n += 1
    return n


def robot_launches(views: dict, launches: pd.DataFrame, periods: list, teams: dict) -> list[dict]:
    """One row per robot and period (auto, shift1.., teleop, total): shots and passes with low and high. Robots of an
    alliance without a usable view have a source of "none" and no numbers."""
    per = [(n, a, b) for n, a, b in periods if n != "post"]
    end = per[-1][2]
    per += [("teleop", per[0][2], end), ("total", per[0][1], end)]
    e = views["events"]
    rows = []
    for s in SLOTS:
        al = _al(s)
        seen = al in views["alliances"]
        for n, a, b in per:
            r = dict(slot=s, team=teams.get(s), alliance=al, period=n, source="alliance_view" if seen else "none",
                     shots=None, shots_low=None, shots_high=None, passes=None, passes_low=None, passes_high=None)
            if seen:
                r["shots"], r["shots_low"], r["shots_high"] = shots_of(views, s, a, b)
                v = e[(e.slot == s) & (e.target == "pass") & (e.launch_frame >= a) & (e.launch_frame < b)].launch_frame
                f = launches[(launches.slot == s) & (launches.target == "pass") & (launches.launch_frame >= a) &
                             (launches.launch_frame < b)].launch_frame
                k = _passes([int(x) for x in v], [int(x) for x in f])
                r.update(passes=k, passes_low=int(max(0, np.floor(k - PASS_LOW[0] - PASS_LOW[1] * k))),
                         passes_high=int(np.ceil(k + PASS_HIGH[0] + PASS_HIGH[1] * k)))
            rows.append(r)
    return rows
