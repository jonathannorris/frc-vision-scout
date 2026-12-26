"""Fewer bumper pictures for the reader (FRC_IDENTITY_SHORT; experiment 106, 24 Dec 2026; on in `batch run` and the single-match command, 0 = off).

The reader looks at four overlapping slices of every bumper crop (window set few4). Most of them cannot change anything: a
number that is not legible in the wide slice is hardly ever legible in the others, and a robot that was read clearly three
times within some seconds needs no fourth read. With the switch on:
  1. The wide slice (WIDE) of a crop is read first. The other three follow only when its margin is lo or more and under hi.
  2. Crops of the same robot within block_s seconds are one group, best crops first (wide, free of other robots, sure
     detection), two at a time. A group ends when `clear` of its crops are reads (margin 10) and all name the same team, or
     after `tries` crops when none of them had a hint (margin 3).
  3. A read that rests on the wide slice alone and that no other read of the same group agrees with gets the other three slices
     after all: one slice can be clear and wrong (2026oncmp2_qm81: 5408 behind a person, read as 4039).
  4. The per-team medians that the scores are compared with come from the wide slices alone: the others are now read only
     where a number is likely, so they are no fair sample of the match.
Which robot a crop belongs to: main view, the tracker's pass without names (matcher/track_noreads, made before the reader runs
with combined naming); end views, the tie to a tracked robot. Crops of no known robot get step 1 only.

FRC_IDENTITY_SHORT = 1 (the rule RULE) or lo:hi:block_s:clear:tries. Needs FRC_IDENTITY_WINDOWS=few4, not with a cascade.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

WIDE = "w0.65_0.12"
SMALL = "strip"             # identity_small.WINDOW
RULE = "1:12:5:3:5"         # 1:12:8:3:4 reads fewer slices still, for more lost confirmed time (docs/identity.md, "The short reading")
CLEAR, HINT = 10.0, 3.0     # margin of a read; margin under which a crop says nothing
AT_A_TIME = 2               # crops of one group per round


def parse(v) -> str:
    """'' = off, else the rule as text."""
    v = str(v or "").strip().lower()
    if v in ("", "0", "off", "no", "false"):
        return ""
    v = RULE if v in ("1", "on", "yes", "true") else v
    try:
        lo, hi, block, clear, tries = (float(x) for x in v.split(":"))
        if not (lo < hi and block > 0 and clear >= 1 and tries >= 0):
            raise ValueError
    except ValueError:
        raise ValueError(f"FRC_IDENTITY_SHORT must be 1 or lo:hi:block_s:clear:tries, not {v!r}") from None
    return v


def margins(S: np.ndarray, crop: np.ndarray, med: np.ndarray, red: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per crop (row of red) the margin and the team (0..2 in its alliance) of its best slices, by the better of the two
    scorings, as identity.read_scores. -1 for a crop without slices. S: one row per slice, crop: its crop."""
    X = np.full((len(red), S.shape[1]), -np.inf)
    np.maximum.at(X, crop, S - med)
    X = X.reshape(len(red), -1, 6)
    c = np.where(red[:, None, None], X[:, :, :3], X[:, :, 3:])
    o = np.sort(c, 2)
    with np.errstate(invalid="ignore"):
        g = o[:, :, 2] - o[:, :, 1]
    g = np.where(np.isfinite(g), g, -1.0)
    k = (g[:, 1] > g[:, 0]).astype(int) if g.shape[1] > 1 else np.zeros(len(g), int)
    r = np.arange(len(g))
    return g[r, k], c.argmax(2)[r, k]


def track_groups(d: pd.DataFrame, tracks: Path, fps: float, block_s: float) -> np.ndarray:
    """Main view: robot and time block of each crop from a tracks.csv (the box on the same frame), -1 = none."""
    g = np.full(len(d), -1)
    if not Path(tracks).exists():
        return g
    t = pd.read_csv(tracks, usecols=["frame", "slot", "status", "x0", "y0"], low_memory=False)
    t = t[t.status == "detected"]
    code = t.slot.astype("category").cat.codes.astype(int)
    key = {(f, round(x), round(y)): k for f, x, y, k in zip(t.frame, t.x0, t.y0, code)}
    for i, (f, x, y) in enumerate(zip(d.frame, d.x0, d.y0)):
        x, y = round(x), round(y)      # the file has rounded boxes
        k = next((key[q] for a in (0, 1, -1) for b in (0, 1, -1) if (q := (f, x + a, y + b)) in key), None)
        if k is not None:
            g[i] = k * 10000 + int(f / (block_s * fps))
    return g


def tie_groups(a: pd.DataFrame, fps: float, block_s: float) -> np.ndarray:
    """End views: the same from identity_endview.assign's rows."""
    ok = (a["assign"] == "ok").to_numpy()
    code = a.slot.astype("category").cat.codes.to_numpy(int)
    return np.where(ok, code * 10000 + (a.frame.to_numpy() / (block_s * fps)).astype(int), -1)


def unconfirmed(S: np.ndarray, at: np.ndarray, wides: np.ndarray, red: np.ndarray, group: np.ndarray) -> np.ndarray:
    """Crops that are a read by their wide slice alone while no other read of the same group names the same team."""
    g, p = margins(S, at, np.median(wides, axis=0), red)
    ok = np.flatnonzero(g >= CLEAR)
    n: dict = {}
    for i in ok:
        k = (int(group[i]), int(p[i]))
        n[k] = n.get(k, 0) + 1
    one = np.bincount(at, minlength=len(red)) == 1
    return np.array([i for i in ok if one[i] and (group[i] < 0 or n[int(group[i]), int(p[i])] < 2)], int)


def score(reader, d: pd.DataFrame, crops: list, wset: list, batch: int, group: np.ndarray, rule: str):
    """As identity.score_windows (same scores for the slices that are read, items in reading order), by the rule."""
    from . import identity as I

    lo, hi, _, clear_n, tries_n = (float(x) for x in rule.split(":"))
    wide, rest = [w for w in wset if w[0] == WIDE], [w for w in wset if w[0] != WIDE]
    t0, n = time.time(), len(d)
    red = (d.alliance == "red").to_numpy()
    worth = ((d.x1 - d.x0) * (1 - d.overlap.clip(0, .9)) * d.conf.clip(.3, 1)).to_numpy(float)
    todo: dict = {}
    for i in np.lexsort((-worth, group)):
        todo.setdefault(int(group[i]), []).append(int(i))
    loose = todo.pop(-1, [])
    S, at, items, wides, tm = [], [], [], [], {"model_calls_s": 0.0, "preprocess_cpu_s": 0.0}
    clear: dict = {}
    hints: dict = {}
    tries: dict = {}
    rounds = 0

    def read(rows, windows):
        s, it, t = I.score_windows(reader, d.iloc[rows], [crops[i] for i in rows], windows, batch)
        for k in tm:
            tm[k] += t[k]
        c = np.array([rows[j] for j, _ in it], int)
        if len(it):
            S.append(s)
            at.append(c)
            items.extend((int(i), w) for i, (_, w) in zip(c, it))
        return s, c

    while loose or todo:
        now = np.array([i for q in todo.values() for i in q[:AT_A_TIME]] + loose, int)
        loose, rounds = [], rounds + 1
        s, c = read(now, wide)
        if len(c):
            wides.append(s)
        if wides:
            med = np.median(np.concatenate(wides), axis=0)
            row = {int(i): k for k, i in enumerate(now)}
            c = np.array([row[int(i)] for i in c], int)
            g, p = margins(s, c, med, red[now])
            more = np.flatnonzero((g >= lo) & (g < hi))
            if len(more):
                s2, c2 = read(now[more], rest)
                c2 = np.array([row[int(i)] for i in c2], int)
                g, p = margins(np.concatenate([s, s2]), np.r_[c, c2], med, red[now])
            for i, gi, pi in zip(now, g, p):
                k = int(group[i])
                if k >= 0:
                    tries[k] = tries.get(k, 0) + 1
                    hints[k] = hints.get(k, 0) + int(gi >= HINT)
                    if gi >= CLEAR:
                        clear.setdefault(k, []).append(int(pi))
        for k in list(todo):
            c = clear.get(k, [])
            todo[k] = todo[k][AT_A_TIME:]
            if not todo[k] or (len(c) >= clear_n and len(set(c)) == 1) or (tries_n and tries.get(k, 0) >= tries_n and not hints.get(k)):
                todo.pop(k)
    lone = unconfirmed(np.concatenate(S), np.concatenate(at), np.concatenate(wides), red, group) if rest and wides else []
    if len(lone):
        read(lone, rest)
    out = np.concatenate(S) if S else I.score_windows(reader, d.iloc[:0], [], wset, batch)[0]
    read_n = len(np.unique(np.concatenate(at))) if at else 0
    return out, items, {"score_wall_s": round(time.time() - t0, 1), **{k: round(v, 1) for k, v in tm.items()},
                        "short": {"crops": int(n), "crops_read": int(read_n), "slices": len(items), "rounds": rounds, "checked": len(lone),
                                  "crops_of_a_robot": int((group >= 0).sum())}}


def medians(S: np.ndarray, items: list, short: str) -> np.ndarray:
    """The per-team medians a match's scores are compared with: over all slices, or (short) over the wide ones. None for the small reader."""
    if items and items[0][1] == SMALL:
        return np.zeros(S.shape[1])
    if short and items:
        w = np.array([x == WIDE for _, x in items])
        if w.any():
            S = S[w]
    return np.median(S, axis=0)
