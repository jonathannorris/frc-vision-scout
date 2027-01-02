"""Fuel per robot from the launches counted in the alliance views (on by default since 22 Dec 2026;
FRC_FUEL_FROM_VIEWS=0 = the split from the field camera's launches alone, as before).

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
no launch before them stay unattributed, and robots + human player + unattributed = the bar. New rules:
  - a ball goes to a robot AND the period of the launches that explain it (fuel._by_period), so fuel and launches of a
    period mean the same balls, launched in it; both add up to the match;
  - a robot gets balls up to its counted launches first, then up to their high (caps(), by period and match). Where the bar
    has more than that, launches were missed: the bar decides, and the robot's launches of that period go up to its fuel,
    their high with them (fuel.limits, shots_added);
  - an alliance with fewer than 0.8 counted launches per ball on the bar is split as without a view (too_few());
  - launches the counter finds less often weigh more (seen_share), and their high is higher.
The export's "launches" and "shooting" come from the same counter (launch_tables); balls only the bar proves are not in them.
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

from ... import config as cfg
from ...config import out_dir

ENV = "FRC_FUEL_FROM_VIEWS"
METHOD = "alliance_views_v2"      # fuel_report.json / meta.json: how the robots' launches were counted
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
ALLIANCES = ("red", "blue")
FIELD_SOURCE = "field_camera_v3"      # view_launches.SOURCE_FIELD
SEEN, CLOSE_M = (0.92, 0.79, 0.80), 1.5   # share of launches found: usually, this near the alliance camera, robot not detected
BAD_HIGH = 0.5        # the high of the launches goes up by this share of those seen badly (either of the last two)
RAISE = True          # more fuel than counted launches in a period: the count goes up to the fuel (False: only its high)
LOW_RATIO = 0.8       # simulated matches: 0.86 at least, 32 real provincials and Niagara matches: 2 of 60 alliances below
COUNTED_AFTER = (1.7, 3.7)                   # s from a launch to the bar: the usual window of the fuel stage's fitted lag
MANY = (2.0, 100)     # times the bar's fuel, and so many more: 137 of 168 alliances at 2026utwv before rolls(), 1 of 2,700 elsewhere in the field camera
DOUBT_FUEL, DOUBT_RATIO = 100, 2.0   # in Ontario at most 1.74 times the bar on real matches, 1.96 in simulation (experiment 102)


def enabled() -> bool:
    """FRC_FUEL_FROM_VIEWS: unset, empty or 1/on/true/yes = on (the default since 22 Dec 2026); 0/off/false/no = off."""
    v = os.environ.get(ENV, "").strip().lower()
    if v in ("0", "off", "false", "no"):
        return False
    if v in ("", "1", "on", "true", "yes"):
        return True
    raise ValueError(f"{ENV}={v!r}: use 1/on or 0/off")


def count_launches(match_id: str) -> bool:
    """The launch counter before the fuel stage (batch). A failure is printed and leaves no files, so the match is split
    from the field camera's launches as without the switch. Not when the video is gone and the kept sightings do not fit: a
    match counted before would get other fuel, and look finished. Its earlier count then stays, with its old times."""
    from . import view_launches as VL
    from .shots_detect import NoPicture

    had = []
    for f in (VL.EVENTS_FILE, VL.ROBOTS_FILE, VL.REPORT_FILE):   # never the files of an earlier run on other tracks
        if (p := out_dir(match_id) / f).exists():
            had.append((p, p.read_bytes(), p.stat()))
            p.unlink()
    try:
        return VL.run(match_id) is not None
    except NoPicture:
        for p, data, st in had:      # the old times too: counts_current() goes by them
            p.write_bytes(data)
            os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
        raise
    except Exception as e:  # noqa: BLE001 - the fuel stage has its fallback
        print(f"  view launches: skipped, fuel from the field camera's launches ({type(e).__name__}: {e})", flush=True)
        for f in (VL.EVENTS_FILE, VL.ROBOTS_FILE, VL.REPORT_FILE):
            (out_dir(match_id) / f).unlink(missing_ok=True)
        return False


def counts_current(match_id: str) -> bool:
    """The counter's files are there and not older than the tracks and the field camera's launches they were counted with, and a count from the field camera has
    people's throws as this screen has them now (view_launches.both_wanted)."""
    from . import view_launches as VL

    od = out_dir(match_id)
    ps = [od / f for f in (VL.EVENTS_FILE, VL.ROBOTS_FILE, VL.REPORT_FILE)]
    if not all(p.exists() for p in ps) or min(p.stat().st_mtime for p in ps) < max((od / f).stat().st_mtime for f in ("tracks.csv", "launches.csv")):
        return False
    both = VL.throws_joined(json.loads(ps[2].read_text()))
    return both is None or both == VL.both_wanted(match_id)


def _al(slot: str) -> str:
    return "red" if slot[0] == "R" else "blue"


def read(match_id: str, fm, f0: int, f1: int, unknown=None, without=()) -> dict:
    """The counter's rows of the alliances it can be used for, in the frames the fuel model works on (broadcast stalls
    cut). {"alliances": [], "events": empty} when the counter did not run or no alliance camera was placed.
    unknown(slot, video frame): adds the column unsure, whether the robot's name was unknown when it launched.
    without: alliances whose count is not believed (too_many)."""
    from . import view_launches as VL

    od = out_dir(match_id)
    none = dict(alliances=[], source=VL.SOURCE, events=pd.DataFrame(columns=["launch_frame", "slot", "alliance", "target", "evidence",
                                                           "maybe_two"]))
    if not (od / VL.EVENTS_FILE).exists() or not (od / VL.ROBOTS_FILE).exists():
        return none
    rob = pd.read_csv(od / VL.ROBOTS_FILE)
    als = [a for a in ALLIANCES if (rob.alliance == a).any() and (rob[rob.alliance == a].view_fitted == 1).all() and a not in without]
    if not als:
        return none
    rep = od / VL.REPORT_FILE
    rep = json.loads(rep.read_text()) if rep.exists() else {}
    ev = with_field(pd.read_csv(od / VL.EVENTS_FILE, keep_default_na=False), {al: q for al, q in (rep.get("still") or {}).items() if al in als}, od)
    if unknown is not None:
        ev["unsure"] = np.array([unknown(s, int(f)) for s, f in zip(ev.slot, ev.launch_frame)], bool)
    if fm is not None and not fm.empty and len(ev):
        ev = fm.to_match_rows(ev, "launch_frame")
    ev = ev[ev.alliance.isin(als) & (ev.slot != "") & (ev.launch_frame >= f0) & (ev.launch_frame <= f1)]
    return dict(alliances=als, source=rep.get("source", VL.SOURCE), events=ev.reset_index(drop=True), still=rep.get("still") or {})


def with_field(ev: pd.DataFrame, still: dict, od) -> pd.DataFrame:
    """ev with the robots' launches at their hub taken from the field camera (launches.csv) where their alliance camera's picture stood still
    (view_launches.still). It misses more of them, so they count as badly seen (seen_share) and as half sure: their range is wide."""
    if not still:
        return ev
    L = pd.read_csv(od / "launches.csv", keep_default_na=False)
    L = L[(L.target == "own_hub") & L.slot.isin(SLOTS)]
    inside = lambda t, al: np.any([(t.launch_frame >= a) & (t.launch_frame < b) for a, b in still[al]], axis=0) & (t.alliance == al).to_numpy()      # noqa: E731
    out = [ev[~np.any([inside(ev, al) for al in still], axis=0) | (ev.target != "own_hub").to_numpy()].assign(field=False)]
    for al in still:
        t = L[inside(L, al)]
        out.append(pd.DataFrame(dict(launch_frame=t.launch_frame.astype(int), t=t.t, slot=t.slot, team=t.team, alliance=al, target="own_hub",
                                     evidence=0.5, seen_by="field camera", points=t.n_points, maybe_two=0, field=True)))
    return pd.concat([x for x in out if len(x)] or out[:1], ignore_index=True).sort_values("launch_frame", kind="stable", ignore_index=True)


def seen_share(match_id: str, slot, frame, tr: pd.DataFrame) -> np.ndarray:
    """Which share of a robot's launches the counter finds where it stood at these launches (simulated matches with exact
    truth, experiment 102): less right beside its alliance camera and where the tracker did not find the robot."""
    out = np.full(len(frame), SEEN[0])
    p = out_dir(match_id) / "view_cameras.json"
    cams = json.loads(p.read_text()).get("cameras", {}) if p.exists() else {}
    at = {("red" if c["camera_xyz_m"][0] > 8.27 else "blue"): c["camera_xyz_m"][:2] for c in cams.values() if c.get("ok")}
    for s in set(slot):
        t = tr[tr.slot == s].set_index("frame").sort_index()
        i = np.flatnonzero(np.asarray(slot, object) == s)
        f = np.clip(np.asarray(frame)[i], t.index.min(), t.index.max())
        gone = (t.status != "detected").rolling(31, center=True, min_periods=1).mean().reindex(f).to_numpy()
        out[i[gone > 0.5]] = SEEN[2]
        if _al(s) in at:
            q = t[["x_m", "y_m"]].reindex(f).to_numpy(float)
            out[i[np.hypot(*(q - at[_al(s)]).T) < CLOSE_M]] = SEEN[1]
    return out


def side_of(L: pd.DataFrame) -> pd.Series:
    """Whose attempt each row of launches.csv is: the alliance of its robot, or for a row without one of its best candidate ("" for none). The two
    differ where the shots stage gave the attempt to another robot than the flight's best fit (shots.resolve_by_stream)."""
    s = L.slot.fillna("").astype(str)
    return s.where(s != "", L.best_slot.fillna("").astype(str)).map(lambda s: "" if not s else s.split("_")[1] if "_" in s else _al(s))


def evidence_rows(hub: pd.DataFrame, views: dict, tr: pd.DataFrame) -> pd.DataFrame:
    """hub (own-hub launches of launches.csv) with the robots' launches of every alliance in views replaced by the
    counter's. Columns balls: how many balls the row stands for; weight: more where the counter misses more of them."""
    als = views["alliances"]
    al = side_of(hub)
    keep = hub[~al.isin(als) | (hub.unassigned_reason == "human_player")].assign(balls=1.0)
    v = views["events"]
    v = v[(v.target == "own_hub") & v.alliance.isin(als)]
    where = set()
    if "status" in tr:
        t = tr[tr.status != "detected"]
        where = set(zip(t.frame.astype(int), t.slot))
    new = pd.DataFrame(dict(
        launch_frame=v.launch_frame.astype(int), slot=v.slot, best_slot=v.slot, candidates=v.slot, target="own_hub",
        unassigned_reason="", balls=1.0 + v.maybe_two.astype(float),
        weight=SEEN[0] / v["seen"].to_numpy(float) if "seen" in v else 1.0,
        launcher_status=["coasted" if (int(f), s) in where else "detected" for f, s in zip(v.launch_frame, v.slot)]))
    if not len(new):
        return keep.reset_index(drop=True)
    return pd.concat([keep, new], ignore_index=True).sort_values("launch_frame", kind="stable", ignore_index=True)


THROWS_FOUND = 0.77      # share of the throws of autonomous that the search in an alliance view finds (Science, blue; view_launches.human_throws)


def human_rows(match_id: str, hub: pd.DataFrame, fm, f0: int, f1: int, believed=ALLIANCES) -> tuple[pd.DataFrame, dict]:
    """hub (own-hub launches of launches.csv) with the human players' throws of an alliance replaced by those its alliance view saw, where the field
    camera cannot show them (view_launches.throws_from). -> (hub, {alliance: (the field camera's, the view's)}), empty when nothing was replaced.
    With the throws of both counters (view_launches.both_counters) the field camera's rows stay, without those whose ball the newer counter gave to another
    flight, and the throws only the newer one saw are added; but not for an alliance whose newer count is not used (not in believed): its fuel is split from
    launches.csv, as without the switch."""
    from . import view_launches as VL

    od = out_dir(match_id)
    if not (od / VL.THROWS_FILE).exists() or not (od / VL.REPORT_FILE).exists():
        return hub, {}
    says = json.loads((od / VL.REPORT_FILE).read_text()).get("throws") or {}
    T, out = pd.read_csv(od / VL.THROWS_FILE), {}
    if fm is not None and not fm.empty and len(T):
        T = fm.to_match_rows(T, "launch_frame")
    for al in ALLIANCES:
        if (counts := says.get(al, {}).get("counts")) not in ("alliance_view", VL.BOTH) or (counts == VL.BOTH and al not in believed):
            continue
        t = T[(T.alliance == al) & (T.launch_frame >= f0) & (T.launch_frame <= f1)]
        old = (hub.unassigned_reason == "human_player") & (hub.best_slot == f"HP_{al}")
        n_old = int(old.sum())
        if counts == VL.BOTH:
            old &= hub.launch_frame.isin(t.launch_frame[t.by == "another flight"]) & ~hub.launch_frame.isin(t.launch_frame[t.by.isin(["both", "older"])])
            t = t[t.by == "newer"]
        new = pd.DataFrame(dict(launch_frame=t.launch_frame.astype(int), slot="", best_slot=f"HP_{al}", candidates=f"HP_{al}", target="own_hub",
                                unassigned_reason="human_player", launcher_status="detected"))
        out[al] = (n_old, len(new) + (n_old - int(old.sum()) if counts == VL.BOTH else 0))
        hub = pd.concat([hub[~old], new], ignore_index=True).sort_values("launch_frame", kind="stable", ignore_index=True)
    return hub, out


def throws_not_shown(match_id: str) -> list[str]:
    """Alliances whose human player's throws at the hub no camera shows (view_launches.throw_shown): their fuel, if any, is with the robots or with
    nobody. [] for a match counted before this was written down."""
    from . import view_launches as VL

    p = out_dir(match_id) / VL.REPORT_FILE
    says = (json.loads(p.read_text()).get("throws") or {}) if p.exists() else {}
    return [al for al in ALLIANCES if al in says and says[al]["counts"] in ("field_camera", VL.BOTH) and says[al]["field_shows"] < VL.FIELD_ENOUGH]


def shots_of(views: dict, slot: str, a: int, b: int) -> tuple[int, int, int]:
    """(count, low, high) of a robot's launches at its own hub in frames a..b-1, by the counter's own range rule."""
    from .view_launches import SOURCE_FIELD, span

    e = views["events"]
    e = e[(e.slot == slot) & (e.target == "own_hub") & (e.launch_frame >= a) & (e.launch_frame < b)]
    two = int(e.maybe_two.sum())
    lo, hi = span(len(e), float((1 - e.evidence.astype(float)).sum()), two, views.get("source") == SOURCE_FIELD)
    if "seen" in e:       # seen badly: perhaps many more
        hi += int(np.ceil(BAD_HIGH * float((1 + e.maybe_two[e.seen < SEEN[0]]).sum())))
    return len(e) + two, lo, hi


def caps(views: dict, periods: list) -> dict:
    """source -> {period or "total": (counted launches, their high)}: what the split may give a robot (or "HP" of an
    alliance's human throws, set by the fuel stage). Alliances without a view: no entry."""
    out = {}
    for s in SLOTS:
        if _al(s) in views["alliances"]:
            out[s] = {n: shots_of(views, s, a, b)[::2] for n, a, b in periods}
            out[s]["total"] = shots_of(views, s, -10 ** 9, 10 ** 9)[::2]
    return out


def throws(n: float) -> tuple[int, int]:
    """(count, high) of n human throws, with the range rule of the launches."""
    from .view_launches import span

    n = int(np.ceil(n - 1e-9))
    return n, span(n, 0.0, 0)[1] if n else 0


def too_few(views: dict, periods: list, scored: dict) -> list[str]:
    """Alliances with fewer than LOW_RATIO counted launches (robots, and human throws) per ball the bar counted. scored:
    alliance -> (fuel on the bar, human throws). An alliance cannot score more than it sent: there the counter missed so
    many (pale balls before lamps or a white screen) that its shares say nothing."""
    _, a, b = _with_sums(periods)[-1]
    return [al for al in views["alliances"] if scored[al][0] > 0 and
            _attempts(views, al, a, b) + scored[al][1] < LOW_RATIO * scored[al][0]]


def _attempts(views: dict, al: str, a: int, b: int) -> int:
    return sum(shots_of(views, s, a, b)[0] for s in SLOTS if _al(s) == al)


def still_better(views: dict, low: list, older: dict, bar: dict, f0: int) -> list[str]:
    """Those of low (too_few) whose split keeps the counter all the same, because the field camera's older launches, to which it would fall back, explain still less:
    more fuel on the bar has none of them COUNTED_AFTER s before. older: alliance -> their frames; bar: alliance -> fuel counted in each frame from f0 on.
    2026flta_qm1 blue: 106 attempts for 161 fuel, the older source 13 for robots; it left 120 to nobody. Only for the field camera's counts; the alliance
    views were measured with the fall back (experiment 103)."""
    from .view_launches import SOURCE_FIELD

    if views.get("source") != SOURCE_FIELD:
        return []

    def without(al, frames):
        y = bar[al]
        t = np.concatenate([[0], np.cumsum(np.bincount(np.clip(np.asarray(frames, int) - f0, 0, len(y) - 1), minlength=len(y)))])
        i = np.arange(len(y))
        a, b = (np.clip(i - int(s * cfg.FPS), 0, len(y)) for s in reversed(COUNTED_AFTER))
        return y[t[np.clip(b + 1, 0, len(y))] - t[a] == 0].sum()

    e = views["events"]
    return [al for al in low if without(al, e[(e.alliance == al) & (e.target == "own_hub")].launch_frame) < without(al, older[al])]


def too_many(views: dict, periods: list, scored: dict) -> dict:
    """{alliance: [attempts, fuel on the bar]} where the field-camera counter found more attempts than there can have been: it took something else for launches
    (2026utwv: fuel rolling over the floor). Such a count says nothing; the fuel is then split without it and no attempts are shown."""
    from .view_launches import SOURCE_FIELD

    if views.get("source") != SOURCE_FIELD:
        return {}
    _, a, b = _with_sums(periods)[-1]
    n = {al: sum(shots_of(views, s, a, b)[0] for s in SLOTS if _al(s) == al) for al in views["alliances"]}
    return {al: [int(k), int(scored[al][0])] for al, k in n.items() if scored[al][0] > 0 and k > MANY[0] * scored[al][0] + MANY[1]}


def throws_seen(match_id: str, views: dict, fm, f0: int, n: int) -> dict:
    """alliance -> (n,) throws of its human player that the field camera's counter saw begin at frame f0 + i: flights that fit no robot. They are no evidence beside
    counted attempts (where the picture shows only pieces of the throws they are too few, and some are none), but they say whose the fuel is that no
    attempt explains (fuel.py, experiment 109): looked at blind, 88% of such fuel at 2026flta was thrown by people."""
    from . import view_launches as VL

    if views.get("source") != VL.SOURCE_FIELD or not views["alliances"]:
        return {}
    ev = pd.read_csv(out_dir(match_id) / VL.EVENTS_FILE, keep_default_na=False)
    if fm is not None and not fm.empty and len(ev):
        ev = fm.to_match_rows(ev, "launch_frame")
    out = {}
    for al in views["alliances"]:
        f = ev[(ev.alliance == al) & (ev.target == "human_player")].launch_frame.to_numpy(int) - f0
        out[al] = np.bincount(f[(f >= 0) & (f < n)], minlength=n).astype(float)
    return out


def _with_sums(periods: list) -> list[tuple[str, int, int]]:
    """auto, shift1.., teleop, total from the fuel model's periods."""
    per = [(n, a, b) for n, a, b in periods if n != "post"]
    end = per[-1][2]
    return [p for p in per if p[0] != "teleop"] + [("teleop", per[0][2], end), ("total", per[0][1], end)]


def teleop_high(views: dict, slot: str, periods: list, more: dict) -> int:
    """High of a robot's scoring attempts in teleop, as robot_launches() gives it. more: period -> fuel beyond its counted ones."""
    a, b = next((a, b) for n, a, b in _with_sums(periods) if n == "teleop")
    return shots_of(views, slot, a, b)[2] + sum(more.get(n, 0) for n, _, _ in periods if n != "auto")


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


def robot_launches(views: dict, periods: list, teams: dict, scored: dict | None = None,
                   fuel: dict | None = None, more: dict | None = None, bar: dict | None = None,
                   unseen: dict | None = None, lost: dict | None = None, absent: set | frozenset = frozenset(),
                   moved: dict | None = None) -> list[dict]:
    """One row per robot and period (auto, shift1.., teleop, total): launches at the own hub (shots) with a low and a high.
    source: "alliance_view" (Ontario), "field_camera_v3" (Houston and California: the same counter in the field camera), or
    "none" without numbers for robots of an alliance without a usable view. passes, passes_low,
    passes_high and passes_open are filled by the export (with_passes), and so is shots_unsure (with_unsure).
    more: fuel.limits(). Where the bar proves that launches were missed (more fuel in a period than counted launches) the
    count goes up to the fuel, its high by as much, and shots_added says by how many; teleop and total are the sums.
    attempts_low: far fewer launches counted than balls scored (too_few()). The fuel is then split by the field camera, the
    count is uncertain and its high at least the alliance's fuel in that period. bar: (alliance, period) -> that fuel.
    unseen: fuel_range.beyond(): (slot, period) -> attempts it may have made in stretches where hardly any were counted while
    the bar rose; they raise the high. lost: fuel_lost.attempts(): (slot, period) -> (its attempts made while the tracker had lost it, its
    partners'): the first may be a partner's, the second its own. absent: slots of robots that did not play (fuel_lost.absent()): 0 of everything
    where their alliance is counted. moved: fuel.late_auto(): slot -> its attempts of autonomous whose fuel the bar counted in teleop; they go with their fuel."""
    # the split's own alliances, and those whose counts were too few to split by (attempts_low): their numbers are shown
    counted, low = views["alliances"] + views.get("low", []), views.get("low", []) + views.get("few", [])
    per = _with_sums(periods)
    down = doubtful(views, periods, scored or {})
    rows = []
    for s in SLOTS:
        seen = _al(s) in counted
        for n, a, b in per:
            if seen and s in absent:
                rows.append(dict(slot=s, team=teams.get(s), alliance=_al(s), period=n, source=views.get("source", "alliance_view"),
                                 shots=0, shots_low=0, shots_high=0, shots_added=0, attempts_low=_al(s) in low, shots_unsure=None,
                                 passes=None, passes_low=None, passes_high=None, passes_open=None))
                continue
            k, lo, hi = shots_of(views, s, a, b) if seen else (None, None, None)
            add = None if k is None else 0
            if seen and _al(s) in down:
                lo = min(lo, int(k * down[_al(s)]))
            mine, theirs = (lost or {}).get((s, n), (0, 0))
            if seen:
                lo = max(0, min(lo, k - mine))
            late = (moved or {}).get(s, 0) * ((n in (periods[1][0], "teleop")) - (n == periods[0][0]))
            if seen and late:
                k, lo, hi = k + late, max(0, lo + late), hi + late
            if seen and more:
                add = sum(more[s][q][0] for q, _, _ in periods if n in (q, "total") or n == "teleop" and q != "auto")
                k, hi = (k + add if RAISE else k), hi + add
                if _al(s) not in low and (n in ("auto", "teleop", "total") or n.startswith("shift")):
                    lo = min(max(lo, fuel.get((s, n), 0)), k)          # what it scored at least, it launched
            hi = hi + unseen.get((s, n), 0) if seen and unseen else hi
            hi = hi + theirs if seen else hi
            if _al(s) in low and bar:      # it may have launched all the alliance scored
                hi = max(hi, sum(v for (x, q), v in bar.items()
                                 if x == _al(s) and (q == n or n == "teleop" and q.startswith("shift"))))
            rows.append(dict(slot=s, team=teams.get(s), alliance=_al(s), period=n,
                             source=views.get("source", "alliance_view") if seen else "none", shots=k, shots_low=lo,
                             shots_high=hi, shots_added=add, attempts_low=_al(s) in low if seen else None, shots_unsure=None,
                             passes=None, passes_low=None, passes_high=None, passes_open=None))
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
                                        r | {"shots_unsure": min(n_unsure(r), int(r["shots"]))} for r in rows])      # capped: an attempt may have gone to teleop with its fuel


FLIGHT_FRAMES = 30       # about 1 s from a robot to its hub: end_frame of a counted launch, whose path is not stored


def launch_tables(match_id: str, views: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(launches, shooting) in the form of launches.csv and shooting.csv, video frames, with the robots' launches at the hub
    taken from the counter for every alliance in views. The export draws its scoring bars, "scoring at 8 to 12 s" and the shot
    map from them (dashboard_export.launch_tables_of), the fuel stage the seconds of shooting.

    Of the field camera's rows for these alliances the human throws, the hubs' outflow and the passes stay, and "unknown"
    launches from outside the own side (the site shows those that fly far enough home as passes). A counted launch has no
    stored path: it is drawn from the robot's tracked place at its launch frame to the middle of its hub. One that stands
    for two or three balls is there as often."""
    from ... import field_geometry as GEO
    from ... import stalls as ST
    from ...field import load_calibration
    from .shots import RobotTable, on_own_side, shooting_table

    od = out_dir(match_id)
    tr = pd.read_csv(od / "tracks.csv")
    L = pd.read_csv(od / "launches.csv")
    who = L.slot.fillna("").where(L.slot.notna(), L.best_slot.fillna(""))
    ours = who.isin([s for s in SLOTS if _al(s) in views["alliances"]]) & (L.unassigned_reason.fillna("") != "human_player")
    far = [not on_own_side(_al(s), x) if s in SLOTS else False for s, x in zip(who, L.get("launch_x", pd.Series(np.nan, L.index)))]
    keep = L[~ours | (L.target == "pass") | ((L.target == "unknown") & np.array(far, bool))]
    v = views["events"]
    v = v[v.target == "own_hub"]
    v = v.loc[v.index.repeat(1 + v.maybe_two.astype(int))]
    at = tr.set_index(["frame", "slot"])[["x_m", "y_m", "status", "team"]].reindex(
        pd.MultiIndex.from_arrays([v.launch_frame.astype(int), v.slot]))
    al = v.slot.map(_al).to_numpy()
    hub = np.array([GEO.HUB_RED if a == "red" else GEO.HUB_BLUE for a in al], float).reshape(-1, 2)
    xy = at[["x_m", "y_m"]].to_numpy(float)
    try:
        cam = load_calibration(match_id)
        uv0, uv1 = cam.field_to_image(np.c_[xy, np.full(len(xy), 0.6)]), cam.field_to_image(np.c_[hub, np.full(len(hub), GEO.HUB_TOP_H)])
    except (OSError, KeyError, ValueError):
        uv0 = uv1 = np.full((len(xy), 2), np.nan)
    new = pd.DataFrame(dict(
        launch_frame=v.launch_frame.astype(int).to_numpy(), t=v.launch_frame.to_numpy() / cfg.FPS, slot=v.slot.to_numpy(),
        team=at.team.to_numpy(), alliance=al, u0=uv0[:, 0], v0=uv0[:, 1], target="own_hub",
        end_frame=v.launch_frame.astype(int).to_numpy() + FLIGHT_FRAMES, u1=uv1[:, 0], v1=uv1[:, 1],
        conf=v.evidence.astype(float).to_numpy(), candidates=v.slot.to_numpy(), best_slot=v.slot.to_numpy(),
        launch_x=xy[:, 0], launch_y=xy[:, 1], land_x=hub[:, 0], land_y=hub[:, 1],
        launcher_status=np.where(at.status.to_numpy() == "detected", "detected", "coasted")))
    out = pd.concat([keep, new.reindex(columns=L.columns)], ignore_index=True).sort_values("launch_frame", kind="stable",
                                                                                          ignore_index=True)
    text = [c for c in ("slot", "candidates", "best_slot", "unassigned_reason", "land_zone", "target_fit", "target_rule") if c in out]
    out[text] = out[text].astype(object).where(out[text].notna(), "")
    return out, shooting_table(out, tr, RobotTable(tr), ST.frame_map(match_id))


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
