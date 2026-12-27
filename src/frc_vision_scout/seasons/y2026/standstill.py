"""The broadcast's score bar sometimes stands still while the match goes on, and then catches up at once.

Seen on the pictures of McMaster 2026 (experiment 102): the graphic held 0:55 and 257 fuel for 15 s, the robots drove and scored, then it
showed 328 and 0:33. Clock, fuel, score, shift number and arrows all hold. Read as it stands, 71 balls were scored in one frame and
went to whoever had fired in the seconds before; a shift that began meanwhile seems to begin at the thaw, or is missing.

What gives it away is the clock: it holds one value for more than LEAST_S and has lost, at the thaw, the time that has passed. When the
VIDEO stands still (stalls.py) the clock goes on where it stopped, so such stretches are not taken here. No attempts are needed for
that, and a real pause in scoring is no standstill.

find() names the stretches, mend() gives the bar as it would have been: the clock runs on, shifts begin by the clock and the match's fixed schedule, the
arrows are those of the shift, and the balls of the catch-up are spread over the stretch. by_attempts() then places them where the
attempts inside the stretch would have counted, while the hub counted. The bar's total never changes. All on match frames.
The fuel stage writes FILE (video frames) for a match with such a stretch; the export reads the same bar from it.
"""
from __future__ import annotations

import json
import os

import numpy as np

FILE = "bar_mended.json"
LEAST_S, THAW_S, LOST_S, LOST = 2.0, 2.5, 2.5, 0.12       # shortest; the parts of the graphic thaw within; error of the lost time: s, share
AUTO_S, TELEOP_S = 20, 140
SHIFTS = (0, 10, 35, 60, 85, 110)                         # s of teleop at which shift 1..6 begins
LATE_S, LATE_LEAST = 8.0, 3                               # a jump this long after the thaw, while the hub counts nothing, is still the catch-up; its least fuel
TAIL_S = 2.0                                              # balls still counted after a hub's arrow went off (most of them)
DELAY = (5.0, 0.335, 1.10)                                # usual delay from a launch to the bar: gamma shape, scale and shift (s); mean 2.8 s
COLUMNS = ("timer_s", "shift_num", "shift_timer_s", "red_fuel", "blue_fuel", "red_score", "blue_score", "red_arrow", "blue_arrow")


def enabled() -> bool:
    """FRC_BAR_STANDSTILL: on unless 0/off/false/no (the bar is then taken as it was shown)."""
    return os.environ.get("FRC_BAR_STANDSTILL", "").strip().lower() not in ("0", "off", "false", "no")


def _since_start(v: float, teleop: bool, ev: dict, fps: float) -> float:
    """Seconds since the match start at which the clock shows v."""
    return (ev["teleop_start"] - ev["match_start"]) / fps + TELEOP_S - v if teleop else AUTO_S - v


def find(timer, ev: dict, fps: float) -> list[dict]:
    """[{"from", "to": match frames of the held clock, "clock": (held, shown after or None)}]. timer: clock per match frame (Series)."""
    if any(ev.get(k) is None for k in ("match_start", "auto_end", "teleop_start", "match_end")):
        return []
    t = timer.reindex(range(int(ev["match_start"]), int(ev["match_end"]))).ffill()
    f, v = t.index.to_numpy(), t.to_numpy(float)
    edge = np.r_[0, np.flatnonzero(~((v[1:] == v[:-1]) | (np.isnan(v[1:]) & np.isnan(v[:-1])))) + 1, len(v)]
    out = []
    for a, b in zip(edge[:-1], edge[1:]):
        n = (b - a) / fps
        pause = v[a] in (0, TELEOP_S) and ev["auto_end"] - 2 * fps <= f[a] < ev["teleop_start"] + fps
        if np.isnan(v[a]) or n <= LEAST_S or pause:
            continue
        held = _since_start(v[a], f[a] >= ev["teleop_start"], ev, fps)
        if b < len(v):
            teleop = f[b] >= ev["teleop_start"] or v[b] > AUTO_S
            lost, after = _since_start(v[b], teleop, ev, fps) - held, float(v[b])
        else:                                            # held to the buzzer: it should have come down to zero
            lost, after = (v[a] if f[a] >= ev["teleop_start"] else -1.0), None
        if abs(lost - n) <= max(LOST_S, LOST * n):
            s = {"from": int(f[a]), "to": int(f[b - 1] + 1), "clock": [float(v[a]), after]}
            joined = out and s["from"] - out[-1]["to"] <= THAW_S * fps      # the clock moved for a moment, the fuel perhaps not
            out.append(s | {"since": out[-1]["since"] if joined else s["from"]})
    return out


def counts(arrow: np.ndarray, fps: float) -> np.ndarray:
    """Per frame whether the hub counts: while its arrow is on, and a moment longer."""
    return np.convolve(arrow, np.ones(int(TAIL_S * fps)))[:len(arrow)] > 0


def catch_up(inc: np.ndarray, f0: int, s: dict, fps: float, on: np.ndarray | None = None) -> tuple[int, int, int] | None:
    """(first frame, catch-up frame, balls) of one alliance's increments (per match frame from f0) in the stretch s: the balls of
    the catch-up belong to the frames first..catch-up. None when the count went on meanwhile, or nothing was caught up. on: counts() of its
    arrow. A jump up to LATE_S after the thaw is the catch-up too when the hub counts nothing then: it cannot have been scored there."""
    a, b, since = s["from"] - f0, s["to"] - f0, s.get("since", s["from"]) - f0
    lo, hi = max(a + int(fps), 0), min(b + int(THAW_S * fps), len(inc) - 1, s.get("until", len(inc) + f0) - f0 - 1)      # until: a gap in the recording (clock_gap.py)
    early = max(b - int(THAW_S * fps), lo)
    if lo >= hi or inc[lo:early].any():
        return None
    c = np.flatnonzero(inc[early:hi + 1])
    if not len(c) and on is not None:                    # the clock thawed, the fuel only later (Durham qm46: 55, 3.3 s after the clock)
        end = min(b + int(LATE_S * fps), len(inc) - 1, s.get("until", len(inc) + f0) - f0 - 1)
        c = np.flatnonzero(inc[early:end + 1])[:1]
        if len(c) and (on[early + c[0]] or inc[early + c[0]] < LATE_LEAST or not on[max(a, 0):early + c[0]].any()):
            return None
    if not len(c):
        return None
    c = early + int(c[0])
    p = np.flatnonzero(inc[:c])
    first = max(int(p[-1]) + 1 if len(p) else 0, since, 0)
    return (first, c, int(inc[c])) if c > first else None


def last_on(on: np.ndarray) -> np.ndarray:
    """on, but only its last run: the last shift in which the hub was active."""
    i = np.flatnonzero(on)
    if not len(i):
        return on
    off = np.flatnonzero(~on[:i[-1]])
    return on & (np.arange(len(on)) > (off[-1] if len(off) else -1))


def spread(n: int, w: np.ndarray) -> np.ndarray:
    """n balls over the frames in proportion to w, whole balls."""
    w = np.asarray(w, float)
    w = w if w.sum() > 1e-9 else np.ones(len(w))
    return np.diff(np.floor(n * np.cumsum(w) / w.sum() + 0.5 + 1e-9), prepend=0.0).astype(int)


def run_on(timer: np.ndarray, f: np.ndarray, ev: dict, fps: float, stretches: list[dict]) -> np.ndarray:
    """The clock per frame with the stretches filled in: seconds left as the display would have shown them."""
    out = np.array(timer, float)
    for s in stretches:
        r = (f >= s["from"]) & (f < s["to"])
        t = s["clock"][0] - np.floor((f - s["from"]) / fps)
        if s["from"] < ev["teleop_start"]:
            t = np.where(f >= ev["teleop_start"], TELEOP_S - np.floor((f - ev["teleop_start"]) / fps), np.maximum(t, 0))
        out[r] = np.maximum(t, 0)[r]
    return out


def shift_at(clock: np.ndarray, f: np.ndarray, ev: dict) -> np.ndarray:
    """Shift 1..6 by the clock (run_on), 0 before teleop. By the clock and not by the frames: a piece of the video may be missing."""
    gone = TELEOP_S - np.nan_to_num(clock, nan=TELEOP_S)
    return np.where(f < ev["teleop_start"], 0, np.searchsorted(SHIFTS, gone, side="right").clip(1, 6))


def from_clock(df, ev: dict, fps: float):
    """The overlay table with the shift taken from the match clock, for a broadcast whose bar shows no shift at all (four matches of McMaster, two of
    Durham); None when any shift was read or there is no clock. Only shift_num, shift_total and shift_timer_s of teleop frames whose clock was read are
    filled; the *_raw columns stay empty, and which hub is active still comes from the arrows shown."""
    q = ((df["phase"] == "teleop") & df["timer_s"].notna()).to_numpy()
    if ev.get("teleop_start") is None or df["shift_num_raw"].notna().any() or not q.any():
        return None
    df = df.copy()
    clock, f = df["timer_s"].to_numpy(float), df["frame"].to_numpy()
    tele = np.flatnonzero(q & (clock > AUTO_S))
    if len(tele):                                         # the graphic still holds a second of autonomous: counted from the start of teleop
        early = q & (f < f[tele[0]])
        clock = np.where(early, np.maximum(TELEOP_S - np.floor((f - ev["teleop_start"]) / fps), clock[tele[0]]), clock)
    k = shift_at(clock, f, ev)
    df.loc[q, "shift_num"], df.loc[q, "shift_total"] = k[q], len(SHIFTS)
    df.loc[q, "shift_timer_s"] = np.maximum(clock[q] - (TELEOP_S - np.array([0, *SHIFTS[1:], TELEOP_S])[k[q]]), 0)
    return df


def mend_shifts(changes: list, clock: np.ndarray, f: np.ndarray, ev: dict, fps: float, stretches: list[dict]) -> tuple[list, int]:
    """(shift changes with those a standstill hid or delayed put where the mended clock has them, frames the display is late). Changes
    read outside the stretches stay as they are."""
    last = {c["shift"]: c["frame"] for c in changes or [] if c.get("shift", 0) >= 1}      # as fuel._periods: the last reading of a shift
    if not last:
        return list(changes or []), 0
    teleop = f >= ev["teleop_start"]
    due = {}
    for k in range(1, 7):
        i = np.flatnonzero(teleop & (clock <= TELEOP_S - SHIFTS[k - 1]))
        if len(i) and f[i[0]] < ev["match_end"]:
            due[k] = int(f[i[0]])
    during = lambda x: any(s["from"] <= x <= s["to"] + THAW_S * fps for s in stretches)      # noqa: E731
    good = [last[k] - due[k] for k in due if k in last and not during(last[k]) and not during(due[k]) and abs(last[k] - due[k]) < 2 * fps]
    late = int(np.median(good)) if good else 0
    new = {k: x + late for k, x in due.items() if any(s["from"] <= x + late < s["to"] for s in stretches)}
    out = [c for c in changes if c.get("shift", 0) not in new]
    out += [{"shift": k, "frame": x, "mended": True} for k, x in new.items()]
    return sorted(out, key=lambda c: c["frame"]), late


def _true(a) -> np.ndarray:
    return np.array([str(v).strip().lower() in ("true", "1", "1.0") for v in a])


def mend(ov, changes: list, ev: dict, fps: float, stretches: list[dict]) -> tuple:
    """(ov with the bar mended, shift changes). ov: overlay rows indexed by match frame; only rows of the stretches change."""
    ov = ov.copy()
    f = ov.index.to_numpy()
    clock = run_on(ov["timer_s"].ffill().to_numpy(float), f, ev, fps, stretches)
    changes, late = mend_shifts(changes, clock, f, ev, fps, stretches)
    k, inside = shift_at(clock, f, ev), np.zeros(len(f), bool)
    if late > 0:                                          # the display changes a moment after the clock
        k = np.r_[np.repeat(k[:1], late), k[:-late]]
    for s in stretches:
        inside |= (f >= s["from"]) & (f < s["to"] + THAW_S * fps)
    playing = (f >= ev["match_start"]) & (f < ev["match_end"])
    arrows = {c: _true(ov[c]) for c in ("red_arrow", "blue_arrow") if c in ov}
    usual = {c: {n: bool(np.mean(a[(k == n) & playing & ~inside]) > 0.5) for n in range(1, 7) if ((k == n) & playing & ~inside).sum() > fps}
             for c, a in arrows.items()}
    for s in stretches:
        r = (f >= s["from"]) & (f < s["to"])
        ov.loc[r, "timer_s"] = clock[r]
        if any(c.get("shift", 0) >= 1 for c in changes) and "shift_num" in ov:
            q = r & (k >= 1)
            ov.loc[q, "shift_num"] = k[q]
            if "shift_timer_s" in ov:
                ends = np.array([0, *SHIFTS[1:], TELEOP_S])
                ov.loc[q, "shift_timer_s"] = np.maximum(clock[q] - (TELEOP_S - ends[k[q]]), 0)
        for c, a in arrows.items():
            held = k[np.flatnonzero(r)[0]] if r.any() else 0
            for n in np.unique(k[r]):
                if n < 1 or n == held:                       # the shift it stood still in shows its own arrow
                    continue
                v = usual[c].get(n)
                if v is None:                                # never seen: 1 and 6 count for both, 2 to 5 take turns
                    v = True if n in (1, 6) else next((usual[c][m] if (m - n) % 2 == 0 else not usual[c][m]
                                                      for m in sorted(range(2, 6), key=lambda m: abs(m - n)) if m in usual[c]), None)
                if v is not None:
                    a = np.where(r & (k == n), v, a)
            ov[c] = a if (a != arrows[c]).any() else ov[c]
            arrows[c] = a
    for al in ("red", "blue"):
        x = ov[f"{al}_fuel"].ffill().fillna(0).cummax().to_numpy(float)
        full = np.arange(f[0], f[-1] + 1)
        y = np.interp(full, f, x, left=0) if len(full) == len(f) else x[np.searchsorted(f, full, side="right") - 1]
        inc, was = np.diff(y, prepend=0).round().astype(int), y.copy()
        on = np.ones(len(full), bool)
        if f"{al}_arrow" in arrows:                  # the hub counts while its arrow is on, and a moment longer
            on = counts(arrows[f"{al}_arrow"][np.searchsorted(f, full, side="right") - 1], fps)
        for s in stretches:
            c = catch_up(inc, int(f[0]), s, fps, on)
            if c is not None:
                inc[c[0]:c[1] + 1] = spread(c[2], last_on(on[c[0]:c[1] + 1]) if not on[c[1]] else on[c[0]:c[1] + 1])
        y = np.cumsum(inc)
        add = (y - was)[f - f[0]]
        if add.any():
            ov.loc[add != 0, f"{al}_fuel"] = y[f - f[0]][add != 0]
            if f"{al}_score" in ov:
                ov.loc[add != 0, f"{al}_score"] = (ov[f"{al}_score"] + add)[add != 0]
    return ov, changes


def expected(attempts: np.ndarray, arrow: np.ndarray, fps: float) -> np.ndarray:
    """Per match frame how much fuel the attempts should have brought in by the usual delay. attempts: launches per frame; arrow: whether the
    hub's arrow was on. An attempt whose ball cannot reach the hub before the arrow goes off scores nothing, so it draws none."""
    from scipy.stats import gamma

    n = len(attempts)
    t, soon = (np.arange(int(8 * fps)) + 0.5) / fps, int(DELAY[2] * fps)
    in_time = np.r_[arrow[soon:], np.repeat(arrow[-1:], soon)][:n]
    on = counts(arrow, fps)
    return np.convolve(attempts * in_time, gamma.pdf(t, DELAY[0], loc=DELAY[2], scale=DELAY[1]) / fps)[:n] * on


def by_attempts(inc: np.ndarray, raw: np.ndarray, f0: int, attempts: np.ndarray, arrow: np.ndarray, fps: float, stretches: list[dict],
                teleop: int | None = None, auto: int | None = None) -> np.ndarray:
    """inc (the mended increments) with every catch-up's balls where the attempts of the stretch would have counted. raw: the
    increments as the bar showed them. teleop, auto: the frame teleop starts at and the auto fuel of the results screen, when there is one: a
    stretch across that frame then gets exactly the balls before it that the screen says."""
    due, on = expected(attempts, arrow, fps), counts(arrow, fps)
    out = inc.copy()
    for s in stretches:
        c = catch_up(raw, f0, s, fps, on)
        if c is None:
            continue
        a, b, n = c
        k = teleop - f0 if teleop is not None else -1
        if auto is not None and a < k <= b:
            first = int(np.clip(auto - out[:a].sum(), 0, n))
            out[a:k], out[k:b + 1] = spread(first, due[a:k]), spread(n - first, due[k:b + 1])
        else:
            w = due[a:b + 1]
            if w.sum() <= 1e-9 and not on[b]:            # no attempt to go by, and the hub counts nothing when the bar catches up
                w = last_on(on[a:b + 1])
            out[a:b + 1] = spread(n, w)
    return out


def write(folder, ov, changes: list, stretches: list[dict], balls: dict, to_video) -> None:
    """FILE for the export: per column the values inside the stretches as [first video frame, last video frame, value], and the shift changes."""
    cols = {}
    f = ov.index.to_numpy()
    r = np.zeros(len(f), bool)
    for s in stretches:
        r |= (f >= s.get("since", s["from"])) & (f <= s["last"])          # also the moment between two joined stretches: the fuel is mended there, too
    for c in COLUMNS:
        if c not in ov:
            continue
        v = _true(ov[c]).astype(int) if c.endswith("arrow") else ov[c].to_numpy(float)
        rows: list = []
        for x, y in zip(f[r], v[r]):
            y = None if y != y else int(y)
            if rows and rows[-1][2] == y and rows[-1][1] == x - 1:
                rows[-1][1] = int(x)
            else:
                rows.append([int(x), int(x), y])
        cols[c] = [[int(to_video(a)), int(to_video(b)), y] for a, b, y in rows]
    doc = {"note": "the broadcast's score bar stood still here while the match went on (standstill.py)", "balls_moved": balls,
           "stretches": [{k: v for k, v in s.items() if k not in ("since", "until")} | {"from": int(to_video(s["from"])), "to": int(to_video(s["to"])), "last": int(to_video(s["last"]))} for s in stretches],
           "columns": cols, "shift_changes": [{**c, "frame": int(to_video(c["frame"]))} for c in changes]}
    (folder / FILE).write_text(json.dumps(doc))


def apply(ovd: dict, osum: dict, doc: dict) -> tuple[dict, dict]:
    """The export's bar (column -> value per video frame) and overlay summary, mended by FILE."""
    out = {k: list(v) for k, v in ovd.items()}
    for c, rows in (doc.get("columns") or {}).items():
        if c in out:
            for a, b, v in rows:
                for f in range(a, min(b + 1, len(out[c]))):
                    out[c][f] = v
    return out, {**osum, "shift_changes": doc.get("shift_changes") or osum.get("shift_changes")}


def main() -> int:
    """python -m frc_vision_scout.standstill <match> ...: matches whose score bar is mended. Reads the match's own files (FRC_OUT_DIR)."""
    import sys

    from ... import config as cfg
    from . import fuel as F

    for m in sys.argv[1:]:
        if not (cfg.out_dir(m) / "overlay_summary.json").exists():
            print(f"{m}: no score bar")
            continue
        cfg.use_match(m)
        bar = F.load_inputs(m).extra.get("bar")
        if bar:
            held = ", ".join(f"{(s['to'] - s['from']) / cfg.FPS:.0f} s" for s in bar["stretches"])
            print(f"{m} held {held}; moved red {bar['moved']['red']} blue {bar['moved']['blue']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
