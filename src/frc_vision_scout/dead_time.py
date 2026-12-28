"""Dead time per robot and match, from the site's exported files: seconds a robot stands still for no visible reason.

    uv run python -m frc_vision_scout.dead_time <match> ...     # print it for exported matches, write nothing

The rule is that of data/work/dead_defence_20261206 (dead_v2.py, rules_v1.json), whose results for the older matches the season
build takes from data/analysis/robot_match_extras_v1.csv (dashboard_extras.py). That file belongs to the tracks it was made from.
A match with the new scoring counts (meta tables.robot_launches) has new tracks, so its dead time is worked out here instead:
  - still: detected, or seen in an alliance camera, for at least WIN_MIN_DET of the second around the frame, and never further than STILL_FT from the middle of
    its places in that second. Two still stretches at most MERGE_GAP_S apart, at the same place (MERGE_FT), are one;
  - not dead: within LAUNCH_PAD_S of a launch of its own or between two at most LAUNCH_GAP_S apart; at its tower in auto or in the
    last ENDGAME_S of teleop; the pause between auto and teleop; frames where the clock stands still for more than STALL_S, and
    the cuts of a broadcast stall;
  - dead: what is left, in stretches of at least DEAD_MIN_S; and the whole time from its last movement to the end when that is
    TAIL_MIN_S or more, half of it seen standing still at one place (TAIL_FT), without a launch.
None (not counted) for a robot whose position is usable for less than defence.MIN_USABLE of the match.
dashboard_season joins it as "dead_s"; results are kept in data/analysis/dead_time_cache.json like close defence's (defence.py).
"""
from __future__ import annotations

import sys
from pathlib import Path

from .defence import FT_M, GAP_S, SLOTS, STALL_S, DefenceCache, _runs, cut_frames

RULE = 4                 # raise it when the rule changes: every cached result is then worked out again
WIN_S, WIN_MIN_DET, STILL_FT = 1.0, 0.6, 0.5
MERGE_GAP_S, MERGE_FT = 1.0, 1.0
DEAD_MIN_S = 3.0
LAUNCH_PAD_S, LAUNCH_GAP_S = 2.0, 6.0
TAIL_MIN_S, TAIL_MIN_STILL, TAIL_FT = 10.0, 0.5, 1.5
TOWER_X_M, TOWER_DY_M, ENDGAME_S = 2.0, 1.3, 35.0      # from the own wall, from the tower's middle; the last 30 s and 5 to get there
TOWER_RED_Y = 170.22 * 0.0254


def _still(x, y, det, fps):
    """(still, decided) per frame"""
    import warnings

    import numpy as np
    h = int(round(WIN_S * fps)) // 2
    view = lambda z: np.lib.stride_tricks.sliding_window_view(  # noqa: E731
        np.pad(np.where(det, z, np.nan), h, constant_values=np.nan), 2 * h + 1)
    wx, wy = view(x), view(y)
    ok = np.isfinite(wx).mean(1) >= WIN_MIN_DET
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        dev = np.nanmax(np.hypot(wx - np.nanmedian(wx, 1)[:, None], wy - np.nanmedian(wy, 1)[:, None]), 1)
    return ok & (dev <= STILL_FT * FT_M), ok


def _joined(still, phase, x, y, det, fps):
    """still stretches of one phase, short breaks at the same place filled"""
    import numpy as np
    out, one = [], int(round(fps))
    for s0, e0 in _runs(still & phase):
        if out:
            ps, pe = out[-1]
            if s0 - pe <= int(round(MERGE_GAP_S * fps)) and phase[pe:s0].all():
                a, b = np.arange(max(ps, pe - one), pe), np.arange(s0, min(e0, s0 + one))
                a, b = a[det[a]] if det[a].any() else a, b[det[b]] if det[b].any() else b
                if np.hypot(np.median(x[a]) - np.median(x[b]), np.median(y[a]) - np.median(y[b])) <= MERGE_FT * FT_M:
                    out[-1] = (ps, e0)
                    continue
        out.append((s0, e0))
    return out


def dead_time(meta: dict, frames: dict) -> dict[str, dict]:
    """{slot: {"dead_s", "usable"}}: seconds of dead time, and the share of the match its position was usable for"""
    import numpy as np

    from .field_geometry import FIELD_LENGTH, FIELD_WIDTH
    fps, f0, ev = float(meta["fps"]), int(frames["tracks_f0"]), meta["events"]
    tracks = frames.get("tracks") or {}
    n = max((len((tracks.get(s) or {}).get("status") or "") for s in SLOTS), default=0)
    if not n or any(ev.get(k) is None for k in ("match_start", "auto_end", "teleop_start", "match_end")):
        return {}
    f = np.arange(f0, f0 + n)
    auto, teleop = (f >= ev["match_start"]) & (f < ev["auto_end"]), (f >= ev["teleop_start"]) & (f < ev["match_end"])
    clock = np.full(n, np.nan)
    steps = (frames.get("overlay") or {}).get("timer_s") or []
    for i, (a, v) in enumerate(steps):
        b = steps[i + 1][0] if i + 1 < len(steps) else f0 + n
        if v is not None and v >= 0 and b > f0:
            clock[max(0, a - f0):b - f0] = v
    keep = ~cut_frames(meta, f)
    auto, teleop = auto & keep, teleop & keep      # first: the clock is held over a cut, and its last second must not look like a stall
    out_of = np.zeros(n, bool)
    for ph in (auto, teleop):
        v = np.where(ph, clock, np.nan)
        edge = np.flatnonzero(np.concatenate([[True], ~(v[1:] == v[:-1]), [True]]))
        for a, b in zip(edge[:-1], edge[1:]):
            if (b - a) / fps > STALL_S:   # a run of one value; an unread clock (nan) never makes a run
                out_of[a:b] = True
    auto, teleop = auto & ~out_of, teleop & ~out_of
    match = auto | teleop
    late = teleop & np.where(np.isfinite(clock), clock <= ENDGAME_S, (ev["match_end"] - f) / fps <= ENDGAME_S)
    # from here on without the frames of a cut: the positions are held over them, which is no standing still
    whole_n, n, at = n, int(keep.sum()), np.cumsum(keep) - 1       # at: video frame - f0 -> place in what is left
    f, auto, teleop, match, late = f[keep], auto[keep], teleop[keep], match[keep], late[keep]
    la = frames.get("launches") or {}
    F, own = la.get("fields") or [], {s: [] for s in SLOTS}
    for r in la.get("rows") or []:
        r = dict(zip(F, r))
        s = r.get("slot") or r.get("best_slot")
        if s in own and r.get("launch_frame") is not None:
            own[s].append(int(r["launch_frame"]))
    out, whole = {}, max(1, int(match.sum()))
    for k, s in enumerate(SLOTS):
        t = tracks.get(s) or {}
        st = t.get("status") or ""
        if len(st) != whole_n:
            continue
        x, y = np.array(t["x"], float)[keep], np.array(t["y"], float)[keep]
        pos = t.get("pos_state")
        c = np.frombuffer((pos if isinstance(pos, str) and len(pos) == whole_n else st).encode(), "S1")[keep]
        det = ((c == b"d") | (c == b"v")) & np.isfinite(x) & np.isfinite(y)      # v: an alliance camera saw it
        usable = det.copy()
        for a, b in _runs(~det):
            if (b - a) / fps <= GAP_S and a > 0 and b < n:
                usable[a:b] = True
        still, decided = _still(x, y, det, fps)
        S = np.zeros(n, bool)
        for ph in (auto, teleop):
            for a, b in _joined(still, ph, x, y, det, fps):
                S[a:b] = True
        lf = np.array(sorted(own[s]), int)
        busy, pad = np.zeros(n, bool), int(round(LAUNCH_PAD_S * fps))
        places = at[np.clip(lf - f0, 0, whole_n - 1)]
        for i in places:
            busy[max(0, i - pad):max(0, i + pad + 1)] = True
        for a, b in zip(places[:-1], places[1:]):
            if 0 < b - a <= LAUNCH_GAP_S * fps:
                busy[max(0, a):max(0, b + 1)] = True
        with np.errstate(invalid="ignore"):
            wall, ty = (FIELD_LENGTH - x, TOWER_RED_Y) if k < 3 else (x, FIELD_WIDTH - TOWER_RED_Y)
            tower = (wall <= TOWER_X_M) & (np.abs(y - ty) <= TOWER_DY_M) & (auto | late)
        dead, done = np.zeros(n, bool), np.zeros(n, bool)
        moved = np.flatnonzero(decided & ~S & match)
        tail = match & (np.arange(n) > (moved[-1] if len(moved) else -1))
        if tail.any():
            here, spread = det & tail & S, np.inf
            if here.sum() >= 5:
                spread = np.percentile(np.hypot(x[here] - np.median(x[here]), y[here] - np.median(y[here])), 95)
            if ((tail & ~tower).sum() / fps >= TAIL_MIN_S and (tail & S).sum() / tail.sum() >= TAIL_MIN_STILL
                    and spread <= TAIL_FT * FT_M and not ((lf >= f[tail][0]) & (lf < ev["match_end"])).any()):
                dead, done = tail & ~tower, tail
        idle = match & ~done & S & ~busy & ~tower
        for ph in (auto, teleop):
            for a, b in _runs(idle & ph):
                if (b - a) / fps >= DEAD_MIN_S:
                    dead[a:b] = True
        out[s] = {"dead_s": round(float(dead.sum()) / fps, 1), "usable": round(float((usable & match).sum()) / whole, 3)}
    return out


class DeadTimeCache(DefenceCache):
    """dead_time of exported matches, kept between season builds"""
    RULE, NAME, ENV, WHAT, VALUES = RULE, "dead_time_cache.json", "FRC_DEAD_TIME_CACHE", "dead time", ("dead_s",)

    def work_out(self, meta: dict, frames: dict) -> dict[str, dict]:
        return dead_time(meta, frames)


def main() -> int:
    from .dashboard_season import default_dash_dir
    import json
    for m in sys.argv[1:]:
        d = Path(default_dash_dir()) / m
        print(m, dead_time(json.loads((d / "meta.json").read_text()), json.loads((d / "frames.json").read_bytes())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
