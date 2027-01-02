"""The range of fuel that rests on a robot the tracker had lost (experiment 109).

Where the tracker had lost a robot near its line, the flight says that it scored (view_launches.Sources.scoring), but the name is the
least certain part: of the streams looked at, about one in ten was a partner's. All of it is then wrong at once, which the ranges do not know: they
grow with balls two robots share, and a lost robot's stream is often fired alone. So

    the low is at most the estimate less the balls that such attempts explain,
    the high of a partner that may have been the one (maybe()) is at least its estimate plus these balls.

The estimates stay. Such attempts need no mark of their own: a robot the tracker sees outside its own side never scores, so a counted attempt
from a position outside it is one of these.
"""
from __future__ import annotations

import numpy as np

SIDES = ("auto", "post")
SWAP_M = 3.0             # m between the lost robot's carried position and a partner whose name it may really bear


def outside(inp, slot, frame) -> np.ndarray:
    """Does the tracked position of each (slot, match frame) lie outside the robot's own side?"""
    from .view_launches import OWN_X

    x = np.array([inp.extra["xy"][s][min(max(int(f) - inp.f0, 0), inp.n - 1), 0] for s, f in zip(slot, frame)], float)
    red = np.array([s[0] == "R" for s in slot], bool)
    return np.where(red, x < OWN_X[0], x > OWN_X[1])


def maybe(inp, slot: str, partner: str, frame) -> np.ndarray:
    """Can the partner be the robot that fired at these frames? When it stood near the lost robot's carried position (their names may have been
    swapped: 2026hop_qm35, 2026dal_qm5) or was lost itself. A partner seen elsewhere is not, nor one that did not play (it has no place at all)."""
    q = np.clip(np.asarray(frame, int) - inp.f0, 0, inp.n - 1)
    a, b = inp.extra["xy"][slot][q], inp.extra["xy"][partner][q]
    found = inp.extra.get("found")
    return (np.hypot(*(a - b).T) <= SWAP_M) | (~found[partner][q] & np.isfinite(b).all(1) if found else False)


def absent(inp) -> set:
    """The slots of robots that did not play (track_noshow.py): no place in any frame."""
    return {s for s, xy in inp.extra["xy"].items() if not np.isfinite(xy).any()}


def rows(inp):
    """The counted attempts from a position outside the robot's own side."""
    ev = (inp.extra.get("views") or {}).get("events")
    if ev is None or not len(ev):
        return None
    ev = ev[ev.target == "own_hub"]
    ev = ev[outside(inp, ev.slot.tolist(), ev.launch_frame.to_numpy())]
    return ev if len(ev) else None


def balls(inp, est, rb: dict) -> dict:
    """{alliance: (down, up)}, each (3, n) by counter frame: balls of a robot's estimate that rest on attempts while it was lost, and
    those of its partners that may be its own. Alliances without any are left out."""
    from . import clock_gap as CG
    from .fuel import AL_SLOTS, conv_k

    ev, out = rows(inp), {}
    if ev is None:
        return out
    w = ev["maybe_two"].to_numpy(float) + 1
    if "seen" in ev:                                           # as fuel_views.evidence_rows() weighs them
        from .fuel_views import SEEN
        w = w * SEEN[0] / ev["seen"].to_numpy(float)
    f = ev.launch_frame.to_numpy(int)
    for al in inp.extra["views"]["alliances"]:
        W, got = est.W[al][:3], np.diff(est.cum[al][:3], axis=1, prepend=0)
        down, up = np.zeros((3, inp.n)), np.zeros((3, inp.n))
        for j, s in enumerate(AL_SLOTS[al]):
            m = (ev.slot == s).to_numpy()
            if not m.any():
                continue

            def part(keep):
                E = np.zeros((1, inp.n))
                np.add.at(E[0], f[m][keep] - inp.f0, w[m][keep])
                return got[j] * np.clip(np.divide(CG.explained(conv_k, E, est.K, CG.over(inp, al))[0], W[j], out=np.zeros(inp.n), where=W[j] > 1e-12), 0, 1)
            down[j] += part(np.ones(int(m.sum()), bool))
            for k, p in enumerate(AL_SLOTS[al]):
                if k != j:
                    up[k] += part(maybe(inp, s, p, f[m]))
        if down.any():
            out[al] = down, up
    return out


def ranges(inp, est, rb: dict) -> dict:
    """{(slot, period, "teleop" or "total"): (balls down, balls up)}, only where there are any."""
    from .fuel import AL_SLOTS, period_of_ball

    out = {}
    for al, (down, up) in balls(inp, est, rb).items():
        for j, s in enumerate(AL_SLOTS[al]):
            per = period_of_ball(inp, al, np.round(inp.frames - rb[al]["lag"][j]).astype(int), np.arange(inp.n))
            sums = {p[0]: (down[j, per == p[0]].sum(), up[j, per == p[0]].sum()) for p in inp.periods}
            sums["teleop"] = tuple(np.sum([v for n, v in sums.items() if n not in SIDES], axis=0))
            sums["total"] = down[j].sum(), up[j].sum()
            out.update({(s, n): (float(d), float(u)) for n, (d, u) in sums.items() if d >= 0.5 or u >= 0.5})
    return out


def attempts(inp) -> dict:
    """{(slot, period, "teleop" or "total"): (attempts it made while the tracker had lost it, its partners' such attempts that may be its own)}."""
    from .fuel import AL_SLOTS, alliance_of

    ev, out = rows(inp), {}
    if ev is None:
        return out
    per = {n: (a, b) for n, a, b in inp.periods if n != "post"}
    spans = {n: [v] for n, v in per.items()} | {"teleop": [v for n, v in per.items() if n not in SIDES], "total": list(per.values())}
    f, k = ev.launch_frame.to_numpy(int), ev.maybe_two.to_numpy(int) + 1
    for s in sorted(set(ev.slot)):
        m = (ev.slot == s).to_numpy()
        for p in AL_SLOTS[alliance_of(s)]:
            may = m.copy()
            if p != s:
                may[m] = maybe(inp, s, p, f[m])
            for n, ab in spans.items():
                if c := int(k[may & np.any([(f >= a) & (f < b) for a, b in ab], axis=0)].sum()):
                    mine, theirs = out.get((p, n), (0, 0))
                    out[p, n] = (mine + c, theirs) if p == s else (mine, theirs + c)
    return out


def widen(e, lo, hi, down_up, most):
    """(low, high) with the robot's own lost balls below the estimate and its partners' above it, at most `most`. Whole balls or arrays of them."""
    if not isinstance(down_up, tuple):                # none (a table makes NaN of it)
        return lo, hi
    down, up = down_up
    lo = np.minimum(lo, np.maximum(0, np.floor(e - down + 1e-6)).astype(int))
    hi = np.maximum(hi, np.minimum(np.ceil(e + up - 1e-6).astype(int), most))
    return (int(lo), int(hi)) if np.ndim(lo) == 0 else (lo, hi)
