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

Stretches the counter did not see (experiment 102). Where the bar rises and hardly any attempt was counted, the split has
nothing to go by: a robot behind the tower, a graphic over the picture. Such balls can be any partner's that was in reach of the
hub then, seen or not. They raise its high, and lower the low of the robot the split gave them to (uncounted(), open_balls()).
Only alliances with much of their fuel in such stretches (UNCOUNTED_FROM) get this; the others keep the range above.
MATCH and PERIOD were chosen as the narrowest range that holds the true value for the target share of robots, over all and
in every size group, on 21 simulated matches, one match left out at a time, with one-sided misses mixed in (docs/pipeline.md, Range).
Alliances split from the field camera's launches, and the field-camera counter, keep odds_unseen_v1: this was not measured there.
"""
from __future__ import annotations

import numpy as np

from . import clock_gap as CG

METHOD = "shared_v1"
#        FLOOR, SHARED, TOGETHER, UNSEEN, ADDED
MATCH = (6.0, 0.7, 0.0, 0.0, 0.0)
PERIOD = (4.0, 0.5, 1.0, 0.0, 1.0)


# stretches in which the bar rises and hardly any attempt was counted: a window (s) with at least so many balls and less than this
# share of them counted; a jump of the bar of JUMP balls or more is spread over the time it stood still before
STRETCH_S, STRETCH_BALLS, STRETCH_SEEN, JUMP = 3.0, 9, 1 / 3, 4
PARTLY_S, FULL = 12.0, 1.05  # s; an alliance seen well has 1.2 attempts and more per ball, so with fewer than this some are missing
# an alliance keeps its ranges unless such stretches hold this share of its balls, and so many: of 795 real alliances (Dec 2026) a rating
# from official counts was inside the range as often with up to 15 % (118) as with none (667); only above it (10) less often
UNCOUNTED_FROM, UNCOUNTED_LEAST = 0.15, 5.0
OPEN_UP, OPEN_DOWN = 1.0, 1.0        # how much of such balls widens the range, up and down


def _box(x: np.ndarray, h: int) -> np.ndarray:
    c = np.concatenate([[0.0], np.cumsum(x, dtype=float)])
    i = np.arange(len(x))
    return c[np.minimum(i + h + 1, len(x))] - c[np.maximum(i - h, 0)]


def steady(y: np.ndarray) -> np.ndarray:
    """The bar's increments with every jump spread evenly over the frames since the last increment: a bar that was hidden or
    stood still shows its balls late, all at once."""
    out, last = y.astype(float), -1
    for c in np.flatnonzero(y > 0):
        if y[c] >= JUMP and c - last > 1:
            out[last + 1:c + 1] = y[c] / (c - last)
        last = c
    return out


def uncounted(inp, est, al: str, attempts: np.ndarray) -> np.ndarray:
    """Per counter frame the balls no counted attempt can have scored, for an alliance with much of its fuel in stretches in which
    the bar rises and hardly any attempt was counted (else nothing: a short gap, a graphic over the picture, does the split no
    harm). There the counter does not see one of its robots well; so elsewhere too the balls with fewer than FULL attempts each
    around them count, where a partner's misses would hide them. attempts: counted ones per launch frame, human throws included."""
    from ... import config as cfg

    h, lag = int(round(STRETCH_S / 2 * cfg.FPS)), est.med_lag
    y = steady(CG.told(inp, al))
    Y = np.concatenate([y[lag:], np.zeros(lag)])                  # by the launch frame
    scored, seen = _box(Y, h), _box(attempts, h + int(round(cfg.FPS / 3)))
    bare = _box((scored >= STRETCH_BALLS) & (seen < STRETCH_SEEN * scored), h) > 0
    missing = Y * np.clip(1 - seen / np.maximum(scored, 1e-9), 0, 1)
    if (missing * bare).sum() < max(UNCOUNTED_FROM * Y.sum(), UNCOUNTED_LEAST):
        return np.zeros(inp.n)
    wide = int(round(PARTLY_S / 2 * cfg.FPS))
    scored, seen = _box(Y, wide), _box(attempts, wide)
    u = np.where(bare, missing, Y * np.clip(1 - seen / np.maximum(FULL * scored, 1e-9), 0, 1))
    return np.concatenate([np.zeros(lag), u[:inp.n - lag]])


def open_balls(inp, est, rb: dict, al: str) -> np.ndarray | None:
    """(2, 3, n): per counter frame the balls of uncounted() that each robot may have scored beyond its estimate (0) and those the
    estimate gave it although a partner may have scored them (1). A robot may have scored a ball when it was in reach of its hub
    then, seen by the counter or not. None where the alliance has UNCOUNTED_LEAST such balls or fewer: its ranges stay."""
    from .fuel import contributions, evidence

    u = uncounted(inp, est, al, evidence(inp, contributions(inp, est.cfg), al).sum(0))
    if not u.any():
        return None
    W, reach = est.W[al], rb[al]["reach"]
    Ws = W.sum(0)
    P = np.divide(W[:3], Ws, out=np.zeros((3, inp.n)), where=Ws > 1e-12)
    others = np.stack([np.delete(reach, j, axis=0).any(0) for j in range(3)])
    return np.stack([OPEN_UP * u * reach * (1 - P), OPEN_DOWN * u * P * others])


def by_period(inp, rb: dict, al: str, extra: np.ndarray) -> list[dict]:
    """[robot j's {period, "teleop", "total": (up, down)}] of open_balls(), by the balls' expected launch frame."""
    from .fuel import period_of_ball

    out = []
    for j in range(3):
        per = period_of_ball(inp, al, np.round(inp.frames - rb[al]["lag"][j]).astype(int), np.arange(inp.n))
        q = {p[0]: extra[:, j, per == p[0]].sum(1) for p in inp.periods}
        q["teleop"] = sum(v for n, v in q.items() if n not in ("auto", "post"))
        q["total"] = extra[:, j].sum(1)
        out.append(q)
    return out


def beyond(inp, est, rb: dict) -> dict:
    """{(slot, period, "teleop" or "total"): whole balls a robot may have scored beyond its estimate in stretches without counted
    attempts}, for the robots of alliances that have such stretches."""
    from .fuel import AL_SLOTS, ALLIANCES

    out = {}
    for al in ALLIANCES:
        extra = open_balls(inp, est, rb, al) if used(inp, est, al) else None
        if extra is not None:
            for s, q in zip(AL_SLOTS[al], by_period(inp, rb, al, extra)):
                out.update({(s, n): int(np.ceil(up)) for n, (up, _) in q.items()})
    return out


def bare(inp, est) -> dict:
    """{alliance: balls of uncounted()} where its ranges are widened for them."""
    from .fuel import ALLIANCES, contributions, evidence

    n = {al: uncounted(inp, est, al, evidence(inp, contributions(inp, est.cfg), al).sum(0)).sum() for al in ALLIANCES if used(inp, est, al)}
    return {al: int(round(v)) for al, v in n.items() if v > 0}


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
                **({"uncounted": b} if (b := bare(inp, est)) else {}),
                calibration="21 simulated matches with exact truth, one match left out at a time, one-sided misses mixed in "
                            "(experiment 103)")


def widths(inp, est, rb: dict, al: str, j: int, more: dict) -> tuple[dict, np.ndarray]:
    """({period, "teleop" or "total": half width}, half width of the running total at every counter frame) of robot j.
    more: fuel.limits() of its slot."""
    from .fuel import cells_of_ball, period_of_ball, period_of_frame

    names = [p[0] for p in inp.periods]
    y = CG.told(inp, al).astype(float)
    W = est.W[al]
    Ws = W.sum(0)
    p = np.divide(W[j], Ws, out=np.zeros(inp.n), where=Ws > 1e-12)
    w = est.cells[al][j]
    rest = w.sum(0) <= 1e-12          # no attempt of its own explains the ball: the expected launch frame's period
    launch = np.round(inp.frames - rb[al]["lag"][j]).astype(int)

    def share(per, w):
        return np.where(rest, np.array([per == n for n in names]), w / np.where(rest, 1.0, w.sum(0)))

    part = share(period_of_ball(inp, al, launch, np.arange(inp.n)), cells_of_ball(inp, al, w))
    S, whole = (y * p * (1 - p) * x for x in (part, share(period_of_frame(inp, launch), w)))      # whole: by the launches alone, for the match
    U = y * (1 - rb[al]["seen"]) * rb[al]["reach"][j]
    add = [more[n][0] if n in more else 0 for n in names]
    out = {n: float(half(S[[q]].sum(1), (U * part[q]).sum(), add[q], PERIOD)) for q, n in enumerate(names)}
    late = [q for q, n in enumerate(names) if n not in ("auto", "post")]
    out["teleop"] = float(half(S[late].sum(1), (U * part[late].sum(0)).sum(), sum(add[q] for q in late), MATCH))
    out["total"] = float(half(whole.sum(1), U.sum(), more["total"][0], MATCH))
    e = est.cum[al][j]
    run = half(np.cumsum(whole, axis=1), np.cumsum(U), more["total"][0] * e / max(int(e[-1]), 1), MATCH)
    return out, run


def around(est: dict, wide: dict, most: dict, counted: int, extra: dict | None = None) -> dict:
    """{slot: (low, high)} in whole balls for the robots of an alliance: est balls, half width wide, at most `most`, and never
    more than the counted balls minus what the others have at least. extra: slot -> (up, down) of open_balls()."""
    extra = extra or {s: (0.0, 0.0) for s in est}
    lo = {s: max(0, int(np.floor(est[s] - wide[s] - extra[s][1] + 1e-6))) for s in est}
    out = {}
    for s in est:
        others, (up, _) = sum(lo[k] for k in est if k != s), extra[s]
        out[s] = (lo[s], max(est[s], min(int(np.ceil(est[s] + wide[s] + up - 1e-6)), most[s] + int(np.ceil(up)), counted - others)))
    return out


def published(inp, est, rb: dict, limits: dict) -> tuple[dict, dict]:
    """The ranges of the robots this method is for: ({(slot, period, "teleop" or "total"): (low, high)}, {slot: (running low,
    running high)} per counter frame, in balls counted so far). Others are not in them."""
    from .fuel import AL_SLOTS, ALLIANCES, period_of_ball

    names = [p[0] for p in inp.periods]
    table, run = {}, {}
    for al in ALLIANCES:
        if not used(inp, est, al):
            continue
        slots = AL_SLOTS[al]
        wide, grow = {}, {}
        for j, s in enumerate(slots):
            wide[s], grow[s] = widths(inp, est, rb, al, j, limits[s])
        extra = open_balls(inp, est, rb, al)
        add = {s: q for s, q in zip(slots, by_period(inp, rb, al, extra))} if extra is not None else None
        B = est.balls[al]
        per = period_of_ball(inp, al, B.launch_est.to_numpy(), B.c.to_numpy() - inp.f0)
        for n in names + ["teleop", "total"]:
            m = np.ones(len(B), bool) if n == "total" else ~np.isin(per, ["auto", "post"]) if n == "teleop" else per == n
            have = {s: int(((B.src == s).to_numpy() & m).sum()) for s in slots}
            most = {s: limits[s][n if n in limits[s] else "total"][1] for s in slots}
            for s, r in around(have, {s: wide[s][n] for s in slots}, most, int(m.sum()),
                               add and {s: add[s][n] for s in slots}).items():
                table[s, n] = r
        for s in slots:                        # a period cannot have more than the match
            for n in names + ["teleop"]:       # (its estimate is part of the match's, so it stays inside)
                table[s, n] = table[s, n][0], min(table[s, n][1], table[s, "total"][1])
        for j, s in enumerate(slots):
            e = est.cum[al][j]
            up, down = np.cumsum(extra[:, j], axis=1) if extra is not None else (0.0, 0.0)
            lo = np.maximum.accumulate(np.maximum(0, np.floor(e - grow[s] - down + 1e-6)).astype(int))
            hi = np.maximum.accumulate(np.ceil(e + grow[s] + up - 1e-6).astype(int))
            tl, th = table[s, "total"]
            run[s] = np.minimum(np.minimum(lo, e), tl), np.maximum(e, np.minimum(np.minimum(hi, th), np.cumsum(inp.inc[al])))
    return table, run


def main() -> int:
    """python -m frc_vision_scout.fuel_range <match> ...: finished matches with an alliance whose ranges are widened for fuel scored
    while hardly any attempt was counted. Reads the match's own files (FRC_OUT_DIR), writes nothing."""
    import json
    import sys

    from ... import config as cfg
    from . import fuel as F

    for m in sys.argv[1:]:
        rep = cfg.out_dir(m) / "fuel_report.json"
        if not rep.exists():
            print(f"{m}: no fuel stage")
            continue
        cfg.use_match(m)
        k = json.loads(rep.read_text())["kernel"]["fit"]
        inp = F.load_inputs(m)
        got = bare(inp, F.attribute(inp, F.Config(), (k["shape"], k["scale_frames"], k["loc_frames"])))
        if got:
            print(m, " ".join(f"{al} {n}" for al, n in got.items()), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
