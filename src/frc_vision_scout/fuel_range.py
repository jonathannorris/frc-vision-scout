"""Range of a robot's fuel where its scoring attempts were counted in the alliance views (method shared_v1, experiment 103).

The older range (fuel.range_bounds, odds_unseen_v1) takes every counted ball at 2 to 1 against the robot, always in the
same direction, for the whole match. That was too wide for robots that score much and too narrow for those that score
little. Measured on simulated matches with exact truth, the error of the split has two parts: a few balls that any robot
near the hub may gain or lose, and a share of the balls it really shared with a partner. So

    half width = FLOOR x (1 - exp(-(S + U) / 2)) + 0.5 + SHARED x S' + UNSEEN x U + ADDED x A

  S   sum over the counted balls of p (1 - p), p = the robot's share of the ball: 0 for a ball only it can have scored,
      0.25 for one that two robots explain equally well
  S'  the same for the match: sqrt(TOGETHER x S^2 + (1 - TOGETHER) x the periods' S^2 added up), because errors of
      different periods partly cancel; within one period S' = S
  U   counted balls in reach of the robot that the counted attempts do not explain
  A   balls the bar proves beyond the counted attempts (fuel.limits)

The low and high are the estimate minus and plus that, never outside what the bar and the other robots' lows leave.
MATCH and PERIOD were chosen as the narrowest range that holds the true value for the target share of robots, over all and
in every size group, on 21 simulated matches, one match left out at a time, with one-sided misses mixed in (docs/pipeline.md, Range).
Alliances split from the field camera's launches, and the field-camera counter, keep odds_unseen_v1: this was not measured there.
"""
from __future__ import annotations

import numpy as np

METHOD = "shared_v1"
#        FLOOR, SHARED, TOGETHER, UNSEEN, ADDED
MATCH = (6.0, 0.7, 0.0, 0.0, 0.0)
PERIOD = (4.0, 0.5, 1.0, 0.0, 1.0)


def half(S_periods: np.ndarray, U, A, c: tuple):
    """Half width; S_periods (periods, ...) and U, A (...)."""
    floor, shared, together, unseen, added = c
    S = S_periods.sum(0)
    mixed = np.sqrt(together * S ** 2 + (1 - together) * (S_periods ** 2).sum(0))
    return floor * (1 - np.exp(-(S + U) / 2)) + 0.5 + shared * mixed + unseen * U + added * A


def used(inp, est, al: str) -> bool:
    """This method is for alliances whose attempts were counted in their own alliance view."""
    from .fuel_views import FIELD_SOURCE

    views = inp.extra.get("views") or {}
    return al in est.cells and views.get("source") != FIELD_SOURCE


def about(inp, est) -> dict:
    """What fuel_report.json says of this method."""
    from .fuel import ALLIANCES

    names = ("floor", "shared", "together", "unseen", "added")
    return dict(method=METHOD, alliances=[al for al in ALLIANCES if used(inp, est, al)], match=dict(zip(names, MATCH)),
                period=dict(zip(names, PERIOD)),
                how="estimate plus and minus floor x (1 - exp(-(S + U) / 2)) + 0.5 + shared x S' + unseen x U + added x A; "
                    "S = sum of p (1 - p) over the counted balls, p = the robot's share of a ball (fuel_range.py)",
                calibration="21 simulated matches with exact truth, one match left out at a time, one-sided misses mixed in "
                            "(experiment 103)")


def widths(inp, est, rb: dict, al: str, j: int, more: dict) -> tuple[dict, np.ndarray]:
    """({period, "teleop" or "total": half width}, half width of the running total at every counter frame) of robot j.
    more: fuel.limits() of its slot."""
    from .fuel import period_of_frame

    names = [p[0] for p in inp.periods]
    y = inp.inc[al].astype(float)
    W = est.W[al]
    Ws = W.sum(0)
    p = np.divide(W[j], Ws, out=np.zeros(inp.n), where=Ws > 1e-12)
    w = est.cells[al][j]
    rest = w.sum(0) <= 1e-12          # no attempt of its own explains the ball: the expected launch frame's period
    per = period_of_frame(inp, np.round(inp.frames - rb[al]["lag"][j]).astype(int))
    part = np.where(rest, np.array([per == n for n in names]), w / np.where(rest, 1.0, w.sum(0)))
    S = y * p * (1 - p) * part
    U = y * (1 - rb[al]["seen"]) * rb[al]["reach"][j]
    add = [more[n][0] if n in more else 0 for n in names]
    out = {n: float(half(S[[q]].sum(1), (U * part[q]).sum(), add[q], PERIOD)) for q, n in enumerate(names)}
    late = [q for q, n in enumerate(names) if n not in ("auto", "post")]
    out["teleop"] = float(half(S[late].sum(1), (U * part[late].sum(0)).sum(), sum(add[q] for q in late), MATCH))
    out["total"] = float(half(S.sum(1), U.sum(), more["total"][0], MATCH))
    e = est.cum[al][j]
    run = half(np.cumsum(S, axis=1), np.cumsum(U), more["total"][0] * e / max(int(e[-1]), 1), MATCH)
    return out, run


def around(est: dict, wide: dict, most: dict, counted: int) -> dict:
    """{slot: (low, high)} in whole balls for the robots of an alliance: est balls, half width wide, at most `most`, and never
    more than the counted balls minus what the others have at least."""
    lo = {s: max(0, int(np.floor(est[s] - wide[s] + 1e-6))) for s in est}
    out = {}
    for s in est:
        others = sum(lo[k] for k in est if k != s)
        out[s] = (lo[s], max(est[s], min(int(np.ceil(est[s] + wide[s] - 1e-6)), most[s], counted - others)))
    return out


def published(inp, est, rb: dict, limits: dict) -> tuple[dict, dict]:
    """The ranges of the robots this method is for: ({(slot, period, "teleop" or "total"): (low, high)}, {slot: (running low,
    running high)} per counter frame, in balls counted so far). Others are not in them."""
    from .fuel import AL_SLOTS, ALLIANCES, period_of_frame

    names = [p[0] for p in inp.periods]
    table, run = {}, {}
    for al in ALLIANCES:
        if not used(inp, est, al):
            continue
        slots = AL_SLOTS[al]
        wide, grow = {}, {}
        for j, s in enumerate(slots):
            wide[s], grow[s] = widths(inp, est, rb, al, j, limits[s])
        B = est.balls[al]
        per = period_of_frame(inp, B.launch_est.to_numpy())
        for n in names + ["teleop", "total"]:
            m = np.ones(len(B), bool) if n == "total" else ~np.isin(per, ["auto", "post"]) if n == "teleop" else per == n
            have = {s: int(((B.src == s).to_numpy() & m).sum()) for s in slots}
            most = {s: limits[s][n if n in limits[s] else "total"][1] for s in slots}
            for s, r in around(have, {s: wide[s][n] for s in slots}, most, int(m.sum())).items():
                table[s, n] = r
        for s in slots:                        # a period cannot have more than the match
            for n in names + ["teleop"]:       # (its estimate is part of the match's, so it stays inside)
                table[s, n] = table[s, n][0], min(table[s, n][1], table[s, "total"][1])
        for j, s in enumerate(slots):
            e = est.cum[al][j]
            lo = np.maximum.accumulate(np.maximum(0, np.floor(e - grow[s] + 1e-6)).astype(int))
            hi = np.maximum.accumulate(np.ceil(e + grow[s] - 1e-6).astype(int))
            tl, th = table[s, "total"]
            run[s] = np.minimum(np.minimum(lo, e), tl), np.maximum(e, np.minimum(np.minimum(hi, th), np.cumsum(inp.inc[al])))
    return table, run
