"""The range of fuel that rests on a robot the tracker had lost (experiment 109).

Where the tracker had lost a robot near its line, the flight says that it scored (view_launches.Sources.scoring), but the name is the
least certain part: of the streams looked at, about one in ten was a partner's. All of it is then wrong at once, which the ranges do not know: they
grow with balls two robots share, and a lost robot's stream is often fired alone. So

    the low is at most the estimate less the balls that such attempts explain,
    a partner's high is at least its estimate plus those of them that fell while it was in reach of the hub.

The estimates stay. Such attempts need no mark of their own: a robot the tracker sees outside its own side never scores, so a counted attempt
from a position outside it is one of these.
"""
from __future__ import annotations

import numpy as np

SIDES = ("auto", "post")


def outside(inp, slot, frame) -> np.ndarray:
    """Does the tracked position of each (slot, match frame) lie outside the robot's own side?"""
    from .view_launches import OWN_X

    x = np.array([inp.extra["xy"][s][min(max(int(f) - inp.f0, 0), inp.n - 1), 0] for s, f in zip(slot, frame)], float)
    red = np.array([s[0] == "R" for s in slot], bool)
    return np.where(red, x < OWN_X[0], x > OWN_X[1])


def balls(inp, est, rb: dict) -> dict:
    """{alliance: (down, up)}, each (3, n) by counter frame: balls of a robot's estimate that rest on attempts while it was lost, and
    those of its partners that may be its own. Alliances without any are left out."""
    from .fuel import AL_SLOTS, conv_k

    views, out = inp.extra.get("views") or {}, {}
    ev = views.get("events")
    if ev is None or not len(ev):
        return out
    ev = ev[ev.target == "own_hub"]
    ev = ev[outside(inp, ev.slot.tolist(), ev.launch_frame.to_numpy())]
    for al in views["alliances"]:
        E = np.zeros((3, inp.n))
        w = ev["maybe_two"].to_numpy(float) + 1
        if "seen" in ev:                                       # as fuel_views.evidence_rows() weighs them
            from .fuel_views import SEEN
            w = w * SEEN[0] / ev["seen"].to_numpy(float)
        for j, s in enumerate(AL_SLOTS[al]):
            m = (ev.slot == s).to_numpy()
            np.add.at(E[j], ev.launch_frame.to_numpy(int)[m] - inp.f0, w[m])
        if not E.any():
            continue
        W = est.W[al][:3]
        share = np.clip(np.divide(conv_k(E, est.K), W, out=np.zeros_like(W), where=W > 1e-12), 0, 1)
        down = np.diff(est.cum[al][:3], axis=1, prepend=0) * share
        out[al] = down, (down.sum(0) - down) * rb[al]["reach"][:3]
    return out


def ranges(inp, est, rb: dict) -> dict:
    """{(slot, period, "teleop" or "total"): (balls down, balls up)}, only where there are any."""
    from .fuel import AL_SLOTS, period_of_frame

    out = {}
    for al, (down, up) in balls(inp, est, rb).items():
        for j, s in enumerate(AL_SLOTS[al]):
            per = period_of_frame(inp, np.round(inp.frames - rb[al]["lag"][j]).astype(int))
            sums = {p[0]: (down[j, per == p[0]].sum(), up[j, per == p[0]].sum()) for p in inp.periods}
            sums["teleop"] = tuple(np.sum([v for n, v in sums.items() if n not in SIDES], axis=0))
            sums["total"] = down[j].sum(), up[j].sum()
            out.update({(s, n): (float(d), float(u)) for n, (d, u) in sums.items() if d >= 0.5 or u >= 0.5})
    return out


def attempts(inp) -> dict:
    """{(slot, period, "teleop" or "total"): (attempts it made while the tracker had lost it, its partners' such attempts)}."""
    from .fuel import AL_SLOTS, ALLIANCES

    views, out = inp.extra.get("views") or {}, {}
    ev = views.get("events")
    if ev is None or not len(ev):
        return out
    ev = ev[ev.target == "own_hub"]
    ev = ev[outside(inp, ev.slot.tolist(), ev.launch_frame.to_numpy())]
    if not len(ev):
        return out
    per = {n: (a, b) for n, a, b in inp.periods}
    late = [v for n, v in per.items() if n not in SIDES]
    spans = {n: [v] for n, v in per.items() if n != "post"} | {"teleop": late, "total": [v for n, v in per.items() if n != "post"]}
    f, k = ev.launch_frame.to_numpy(), ev.maybe_two.to_numpy(int) + 1
    for al in ALLIANCES:
        for n, ab in spans.items():
            m = np.any([(f >= a) & (f < b) for a, b in ab], axis=0)
            own = {s: int(k[m & (ev.slot == s).to_numpy()].sum()) for s in AL_SLOTS[al]}
            if t := sum(own.values()):
                out.update({(s, n): (own[s], t - own[s]) for s in own})
    return out


def widen(e, lo, hi, down_up, most):
    """(low, high) with the robot's own lost balls below the estimate and its partners' above it, at most `most`. Whole balls or arrays of them."""
    if not isinstance(down_up, tuple):                # none (a table makes NaN of it)
        return lo, hi
    down, up = down_up
    lo = np.minimum(lo, np.maximum(0, np.floor(e - down + 1e-6)).astype(int))
    hi = np.maximum(hi, np.minimum(np.ceil(e + up - 1e-6).astype(int), most))
    return (int(lo), int(hi)) if np.ndim(lo) == 0 else (lo, hi)
