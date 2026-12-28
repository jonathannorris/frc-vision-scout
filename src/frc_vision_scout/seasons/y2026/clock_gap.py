"""A piece of the match is missing from the recording: from one frame to the next the clock loses more time than the video took.

Seen at Southern California 2026 (39 to 47 s gone in four matches), at Windsor (the last 4 to 13 s) and in single matches elsewhere. The score
bar jumps with the clock, by up to 150 fuel in one frame. That fuel was scored out of sight. Without this it went to whoever had fired
beside the gap, and looked no different from fuel that was seen (2026cascmp_qm103: 95 fuel, none of it without a source).

find() names the gaps by the clock alone, on match frames: after the cuts of stalls.py, so a replay's jump back and forth is none, and a
clock that held before it jumped (a frozen picture or graphic) has not lost more than the video took. The fuel stage then gives the fuel of
the jump to nobody, lets no attempt from before a gap explain fuel after it, and keeps the jump out of its fit of the usual delay. The
ranges are those of the fuel that was seen. Nothing is made up for the missing time, and the bar's totals stay.
"""
from __future__ import annotations

import os

import numpy as np

from . import standstill as SS

LEAST_S = 2.5                 # s missing: the clock shows whole seconds, and a field's clock can run unevenly (Newton 2026: 0.7 to 1.5 s for one)
SETTLE_S = 1.5                # the new reading must hold or run on this long: a misread digit comes back
WITH_S = 0.1                  # the bar's fuel jumps with the clock, or within this time


def enabled() -> bool:
    """FRC_CLOCK_GAP: on unless 0/off/false/no (the fuel of a jump is then shared out like any other)."""
    return os.environ.get("FRC_CLOCK_GAP", "").strip().lower() not in ("0", "off", "false", "no")


def find(timer, ev: dict, fps: float) -> list[dict]:
    """[{"frame": first match frame after the gap, "clock": [before, after], "missing_s"}]. timer: clock per match frame (Series)."""
    if any(ev.get(k) is None for k in ("match_start", "auto_end", "teleop_start", "match_end")):
        return []
    t = timer.reindex(range(int(ev["match_start"]), int(ev["match_end"]) + 1)).ffill()      # the buzzer's frame too: the last seconds may be missing
    f, v = t.index.to_numpy(), t.to_numpy(float)
    ok = ~np.isnan(v)
    f, v = f[ok], v[ok]
    if not len(v):
        return []

    pause = (ev["teleop_start"] - ev["auto_end"]) / fps

    # s of the match gone at each frame's reading, by the clock alone: auto counts its 20 s
    since = np.where((f >= ev["teleop_start"]) | (v > SS.AUTO_S), SS.AUTO_S + pause + SS.TELEOP_S - v, SS.AUTO_S - v)
    wait = (v == SS.TELEOP_S) & (f < ev["teleop_start"])     # 2:20 stands through the pause and says nothing: there the video's own time counts, from the end of auto on.
    since[wait] = SS.AUTO_S + ((f[wait] - ev["auto_end"]) / fps).clip(0)      # Also where a field's clock took 23 s for auto (2026new_qm18, qm35): nothing is missing
    edge = np.r_[0, np.flatnonzero(v[1:] != v[:-1]) + 1]
    out = []
    for a, b in zip(edge[:-1], edge[1:]):
        gone = since[b] - since[a] - (f[b] - f[a]) / fps
        after = since[b:b + int(SETTLE_S * fps) + 1]          # not the reading itself: 0:00 may turn to 2:20 meanwhile
        if gone >= LEAST_S and after.min() >= since[b] and after.max() <= since[b] + SETTLE_S + 1:
            out.append({"frame": int(f[b]), "clock": [float(v[a]), float(v[b])], "missing_s": round(float(gone), 1)})
    return out


def jumped(inc: np.ndarray, f0: int, gaps: list[dict], fps: float) -> np.ndarray:
    """Per match frame from f0: the fuel here came in over a gap."""
    out = np.zeros(len(inc), bool)
    for g in gaps:
        a = g["frame"] - f0
        if 0 <= a < len(inc):
            out[a:a + 1 + int(WITH_S * fps)] = True
    return out


def over(inp, al: str) -> np.ndarray | None:
    """jumped() of an alliance in the fuel stage's inputs; None in a match without a gap."""
    return (getattr(inp, "extra", None) or {}).get("over", {}).get(al)


def told(inp, al: str) -> np.ndarray:
    """The counter's increase without the fuel that came in over a gap: nobody saw who scored that."""
    x = over(inp, al)
    return inp.inc[al] if x is None else np.where(x, 0, inp.inc[al])


def explained(conv, E: np.ndarray, K: np.ndarray, skip: np.ndarray | None) -> np.ndarray:
    """conv(E, K), the fuel the launches E explain per counter frame, but none that came in over a gap (skip: jumped()) and none after a gap by a
    launch before it."""
    if skip is None or not skip.any():
        return conv(E, K)
    n = E.shape[-1]
    starts = np.flatnonzero(skip & ~np.r_[False, skip[:-1]])
    out = np.zeros(E.shape)
    for a, b in zip(np.r_[0, starts], np.r_[starts, n]):
        part = np.zeros(E.shape)
        part[..., a:b] = E[..., a:b]
        out[..., a:b] = conv(part, K)[..., a:b]
    out[..., skip] = 0
    return out


def clock(v: float) -> str:
    return f"{int(v) // 60}:{int(v) % 60:02d}"


def note(g: dict) -> str:
    """One sentence for the page about a gap as the fuel report has it (fuel_report.json clock_gaps)."""
    lost = g.get("fuel") or {}
    much = " and ".join(f"{n} {al}" for al, n in lost.items() if n)
    return (f"{g['missing_s']:.0f} seconds are missing from the recording (clock {clock(g['clock'][0])} to {clock(g['clock'][1])})."
            + (f" The {much} fuel scored in that time is not given to any robot." if much else ""))
