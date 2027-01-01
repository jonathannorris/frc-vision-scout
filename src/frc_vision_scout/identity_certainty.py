"""How sure is each shown team name? A certainty grade per robot and frame, from evidence the pipeline has at run time
(experiment 71, 19 Dec 2026). On by default (FRC_IDENTITY_CERTAINTY unset or empty; 0, off, false or no turn it off):
the tracker writes identity_joins.json
(where each robot's chain joins two track pieces) and the export ADD, per robot and frame, the grade ("id_cert"),
the identity state ("id_state") and a confirmed flag ("id_ok") beside the existing "status"; positions, status,
alliance, slot and team stay as they are (dashboard_export; no existing field changes meaning).

Risky joins (the project's own rule, docs/identity.md "Which joins are risky": a partner within 6.6 ft (2 m) at a join,
or a gap of 0.5 s or more, caught 35 of 37 known losses). A robot's track is a chain of pieces; at every join whose
gap is GAP_F = 15 frames or more, or with an alliance partner within PARTNER_M = 2.0 m at the join frame, a new
segment starts for that robot AND for every partner within 2 m then (both are involved). Joins come from
identity_joins.json; without it (outputs made before this setting) a join is assumed at the first detected frame after
every coast (fallback, stated in the result).

Evidence for the robot's team T, on frames with no partner within OVERLAP_M = 1.0 m (3.3 ft) (a read or crop then may be
of the robot alongside):
  reads    confident bumper reads (auto_reads.json margin >= 10; hand reads) whose point is within READ_PX = 25 px of
           this robot and, of the alliance's other robots, the next nearest is at least 2 x that + 15 px away (the end
           view's own attachment rule, identity_endview.assign)
  matcher  the matcher's per-second answers (decide.csv on the no-reads tracks) mapped to the robot (same alliance,
           nearest within MATCH_M = 0.75 m / 2.5 ft). Strong: the answer's piece names one team over the whole piece
           at slot margin >= TAU (0.25; identity_combine's rule), the crop at that second passed the gate (never the
           fallback to rejected crops), and the library had a reference of that team. Otherwise weak.
Classes (first that applies; counts are over the evidence window, see variants):
  g  conflict: a read of another team, or MIN_STRONG strong matcher answers of another team
  a  a read of T and MIN_STRONG strong answers of T (spanning >= 1 s)
  b  2+ reads of T
  h  one read of T
  c  MIN_STRONG = 3 strong answers of T spanning >= SPAN_F = 30 frames (1 s), no read
  w  weak matcher only (weak answers of T, or strong ones short of three over a second)
  d  by elimination: no evidence, both alliance partners in a, b, h or c on that frame
  v  named by the vote fill, no evidence (z: the fill had no vote for this team, or a tie)
  e  carried: no evidence, the robot's first segment (named only through stitching)
  f  carried through a risky join with no evidence since
Identity states (STATE): confirmed = a b c; probable = h d w v e; unknown = f g z. One bumper read alone (h) is probable:
on experiment 71's proxy (a strong matcher answer on the same robot) 1.6-2.2% of its seconds were wrong, against
0.1-0.2% for two reads (b) and for the strong matcher (c). Variants: "segment" (default)
counts evidence anywhere in the segment (the track is unbroken in between, so a read 3 s later names the robot now
too); "forward" counts only evidence at or before the frame. Confirmed for id_ok = class in the bar
(FRC_IDENTITY_CERTAINTY_BAR, default the confirmed classes).

RULES 2 (experiment 87, 21 Dec 2026; the default until 22 Dec 2026, FRC_IDENTITY_CERTAINTY_RULES=1 = everything above, unchanged).
Fitted on simulated matches with exact truth and thinned bumper reads: a name that no bumper on the stretch supports was
wrong 10-20% of the time (vote fill, carried), and many "unknown" stretches had weaker crops that all named the robot.
So the reader's weaker crops (margin 4 to 10; never reads for the tracker) now count as votes on each segment: a crop's
vote weighs 1 (margin 4-5), 2 (5-7) or 3 (7-10); W = the shown name's sum, X = the best other name's (attach_votes: field
crops by box overlap, end-view crops by the end camera's pose on the final tracks; none with a partner within 1.0 m).
Doubted crops (identity.py: hardly any bumper colour and many dark pixels, as a number on a dark shirt has) are not
counted as reads here, whatever their margin: each is a vote of weight 1. The tracker still uses them as reads.
  n  one read of T and W >= VOTE_READ (4), W >= VOTE_SHARE (0.75) of W + X                      confirmed
  k  no read, W >= VOTE_MIN (8) with the same share; VOTE_FILL (16) on a robot named by the vote fill,
     whose name was picked from these very votes                                                 probable
  v, e: a vote-fill or carried name with no support on the segment is now unknown (was probable).
Elimination (d) also takes n and k partners, but never names a robot whose own crops contest its name (z): on real video
that was a robot of the other alliance. a b c h w g f z keep their meaning and state.

RULES 3 (experiment 100, 22 Dec 2026; the default, FRC_IDENTITY_CERTAINTY_RULES=2 = without it): rules 2, and a read of another team puts only the
time around it in doubt. One wrong number (a shirt behind the robot, a partner's bumper inside the crop) against 38
right ones used to make a minute and a half unknown. Now the stretch from the last read of T before it to the first
read of T after it is g, and the parts on either side are graded on their own evidence. Were the robot really swapped
there, all that follows has no read of T and stays g.
Joins that an alliance view kept in sight (track_joint.held) or that are smooth (smooth_joins) are not risky.
Boxes of the other alliance's colour (other_colour) put the name in doubt (g) while they last, and so does T's number
read twice or more on another robot (read_elsewhere). Where no camera saw the robot for over a second the place is a
guess, so the name there is e (long_gaps).

LONE READS (26 Dec 2026, FRC_IDENTITY_LONE_READ; on by default since 27 Dec 2026, 0 = off). Where the robot had no read of T of its own near a wrong number, one such number still
made the whole stretch unknown, although the matcher's pictures showed T all along (2026ontor_qm38: 62 s for one read on a strip without a number). With
the setting on, a lone read of another team is weighed against those pictures (lone_conflicts): between two that show T within 1.5 s on either side it
counts for nothing, else only the time between them is g. Reads in two voices or more (LONE_SEP_F apart) work as before. On a stretch with a contrary read,
pictures that show another robot three times in a row are g too, up to the next sign of T on either side.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

PARTNER_M, OVERLAP_M, GAP_F = 2.0, 1.0, 15
READ_PX, MATCH_M, TAU, MIN_STRONG, SPAN_F = 25.0, 0.75, 0.25, 3, 30
VOTE_LO, VOTE_HI = 4.0, 10.0
VOTE_MIN, VOTE_FILL, VOTE_READ, VOTE_SHARE = 8, 16, 4, 0.75
CLASSES = "abnhckwdvefgz"
DESCRIPTION = {"a": "bumper read and matcher agree", "b": "two or more bumper reads", "h": "one bumper read",
               "c": "matcher (strong: 3+ gate-passed answers over 1 s+, margin 0.25+)", "w": "matcher (weak)",
               "d": "by elimination", "v": "vote fill", "z": "vote fill with no vote or a tie",
               "e": "carried (no evidence on this segment)", "f": "carried through a risky join, no evidence since",
               "n": "one bumper read, weaker bumper crops agree", "k": "weaker bumper crops agree (no confident read)",
               "g": "evidence in conflict", "-": "no track or no name"}
STATE = {**{k: "C" for k in "abc"}, **{k: "P" for k in "hdwve"}, **{k: "U" for k in "fgz"}, "-": "-"}
STATE2 = {**{k: "C" for k in "abcn"}, **{k: "P" for k in "hkdw"}, **{k: "U" for k in "vefgz"}, "-": "-"}
DEFAULT_BAR = "abc"
DEFAULT_BAR2 = "abcn"


def rules() -> int:
    """FRC_IDENTITY_CERTAINTY_RULES: 3 (default, experiment 100), 2 (experiment 87's) or 1 (experiment 71's)."""
    v = os.environ.get("FRC_IDENTITY_CERTAINTY_RULES", "").strip() or "3"
    if v not in ("1", "2", "3"):
        raise ValueError(f"FRC_IDENTITY_CERTAINTY_RULES must be 1, 2 or 3, not {v!r}")
    return int(v)


def lone_reads() -> bool:
    """FRC_IDENTITY_LONE_READ: 1, true, yes or on = one read of another team is weighed against the matcher's pictures (picture_support); so it is
    when unset or empty (the default since 27 Dec 2026). 0, off, false or no = it makes the whole stretch unknown, as before."""
    v = os.environ.get("FRC_IDENTITY_LONE_READ", "").strip().lower()
    if v in ("0", "off", "false", "no"):
        return False
    if v in ("", "1", "true", "yes", "on"):
        return True
    raise ValueError(f"FRC_IDENTITY_LONE_READ={v!r}: must be on (1, true, yes, on; the default) or off (0, off, false, no)")


def enabled() -> bool:
    """FRC_IDENTITY_CERTAINTY: on when unset, empty, 1, true, yes or on; off for 0, off, false or no; anything else is
    an error (a typing mistake must not silently change the export)."""
    v = os.environ.get("FRC_IDENTITY_CERTAINTY", "").strip().lower()
    if v in ("", "1", "true", "yes", "on"):
        return True
    if v in ("0", "off", "false", "no"):
        return False
    raise ValueError(f"FRC_IDENTITY_CERTAINTY={v!r}: must be on (1, true, yes, on; the default) or off (0, off, false, no)")


def bar() -> str:
    return os.environ.get("FRC_IDENTITY_CERTAINTY_BAR", "").strip() or (DEFAULT_BAR2 if rules() >= 2 else DEFAULT_BAR)


def variant() -> str:
    v = os.environ.get("FRC_IDENTITY_CERTAINTY_VARIANT", "").strip() or "segment"
    if v not in ("segment", "forward"):
        raise ValueError(f"FRC_IDENTITY_CERTAINTY_VARIANT must be segment or forward, not {v!r}")
    return v


# ------------------------------------------------------------------ joins
def write_joins(path: Path, slot_paths: dict, tracks: list, to_video=None, held: set | None = None,
                reads: dict | None = None, smooth: dict | None = None) -> None:
    """identity_joins.json: per slot, [frame, gap_frames] at each join of its chain (sorted by piece start).
    to_video: the tracker worked on match frames (broadcast stalls, stalls.py): the frame written is the video frame,
    the gap stays in match frames (cut frames are not a gap)."""
    out = {}
    tv = to_video or (lambda f: f)
    for s, p in slot_paths.items():
        pcs = sorted((tracks[t]["frames"][0], tracks[t]["frames"][-1]) for t in p)
        out[s] = [[int(tv(int(b0))), int(b0 - a1 - 1)] for (_, a1), (b0, _) in zip(pcs, pcs[1:])]
    doc = {"_doc": "experiment 71 identity_certainty: per slot [frame, gap_frames] of every join of its track pieces",
           "slots": out}
    if held is not None or smooth is not None:   # experiment 100, used by rules 3: joins that are not risky
        doc["held"], doc["smooth"] = {}, {s: [int(tv(int(f))) for f in v] for s, v in (smooth or {}).items()}
        for s, p in slot_paths.items():   # held: an alliance view kept the robot in sight; smooth: smooth_joins
            q = sorted(p, key=lambda t: (tracks[t]["frames"][0], tracks[t]["frames"][-1]))
            doc["held"][s] = [int(tv(int(tracks[b]["frames"][0]))) for a, b in zip(q, q[1:]) if (a, b) in (held or ())]
    if reads is not None:   # experiment 100: alliance-view reads by view piece [frame, team, doubted]
        doc["view_reads"] = {s: [[int(tv(int(f))), int(t), int(x)] for f, t, x in r] for s, r in reads.items()}
    path.write_text(json.dumps(doc))


SMOOTH_F, SMOOTH_M, SMOOTH_PARTNER_M = 3, 0.4, 0.8


def smooth_joins(slot_paths: dict, tracks: list, slot_dets: dict, F: np.ndarray, n_field: int) -> dict:
    """slot -> frames of joins that are no more than a new number for the same box: at most SMOOTH_F frames apart, the
    place within SMOOTH_M, every partner seen by the field camera at that moment and at least SMOOTH_PARTNER_M away.
    On simulated matches with exact truth 26 of 28 wrong joins jumped over 0.6 m (2 ft); of 575 joins like these two
    were wrong, both beside a jump. F: field position by detection row; field pieces only (tid < n_field)."""
    out = {}
    for s, p in slot_paths.items():
        q = sorted((t for t in p if t < n_field), key=lambda t: (tracks[t]["frames"][0], tracks[t]["frames"][-1]))
        out[s] = []
        for a, b in zip(q, q[1:]):
            f0, f1 = tracks[a]["frames"][-1], tracks[b]["frames"][0]
            z = F[tracks[b]["dets"][0]]
            if not -SMOOTH_F <= f1 - f0 <= SMOOTH_F or np.hypot(*(F[tracks[a]["dets"][-1]] - z)) > SMOOTH_M:
                continue
            ok = True
            for o, dets in slot_dets.items():
                if o != s and o[0] == s[0] and dets:
                    i = [[dets[g] for g in (f, f - 1, f + 1) if g in dets][:1] for f in (f0, f1)]
                    ok &= all(i) and all(np.hypot(*(F[k[0]] - z)) >= SMOOTH_PARTNER_M for k in i)
            if ok:
                out[s].append(int(f1))
    return out


COLOUR_WIN, COLOUR_RUN, COLOUR_FREE_M, COLOUR_LOST_M, COLOUR_SHARE = 11, 5, 0.8, 2.0, 0.3


def other_colour(T: pd.DataFrame, det: pd.DataFrame | None) -> set:
    """{(slot, frame)} where a robot's boxes have the other alliance's colour for a while and one of that alliance's
    robots could be the one in the box: not seen elsewhere at that moment and last known within COLOUR_LOST_M of it,
    or seen right there. The detector often
    gets the colour of a half-hidden robot wrong (47 of 51 such runs on simulated matches), and then all three robots
    of the other alliance are usually in sight elsewhere: the name stays. det: detections.csv (frame, box, alliance)."""
    if det is None or not len(det) or "x0" not in T:
        return set()
    D = {(int(f), round(float(a), 1), round(float(b), 1)): c for f, a, b, c in
         zip(det.frame, det.x0, det.y0, det.alliance)}
    seen = (T.status == "detected") | (T.pos_state == "v" if "pos_state" in T else False)
    reach = np.where(seen, COLOUR_FREE_M, COLOUR_LOST_M)
    placed = T.assign(reach=reach)[T.x_m.notna()]
    at, where, none = placed.groupby(["alliance", "frame"]).indices, placed[["x_m", "y_m", "reach"]].to_numpy(float), np.zeros(0, int)
    out = set()
    for s, g in T[(T.status == "detected") & T.x0.notna()].sort_values("frame").groupby("slot"):
        al = g.alliance.iloc[0]
        foe = "blue" if al == "red" else "red"
        fr = g.frame.to_numpy(int)
        c = np.array([D.get((f, round(float(a), 1), round(float(b), 1)), al) != al
                      for f, a, b in zip(fr, g.x0, g.y0)], float)
        w = pd.Series(c).rolling(COLOUR_WIN, center=True, min_periods=1).mean().to_numpy() > 0.5
        xy = g[["x_m", "y_m"]].to_numpy(float)
        for run in np.split(np.arange(len(fr)), np.flatnonzero(np.diff(w.astype(int))) + 1):
            if not w[run[0]] or len(run) < COLOUR_RUN:
                continue
            bad = 0
            for i in run:
                q = where[at.get((foe, fr[i]), none)]
                bad += bool((np.hypot(*(q[:, :2] - xy[i]).T) < q[:, 2]).any())
            if bad >= COLOUR_SHARE * len(run):
                out |= {(s, f) for f in range(int(fr[run[0]]) - 5, int(fr[run[-1]]) + 6)}
    return out


def fallback_joins(T: pd.DataFrame) -> dict:
    """Without identity_joins.json: a join at the first detected frame after every coast run (gap = its length)."""
    out = {}
    for s, g in T.sort_values("frame").groupby("slot"):
        det = (g.status.to_numpy() == "detected")
        fr = g.frame.to_numpy()
        js, run = [], 0
        for k in range(len(g)):
            if det[k]:
                if run and k > run:
                    js.append([int(fr[k]), run])
                run = 0
            else:
                run += 1
        out[s] = js
    return out


# ------------------------------------------------------------------ segments and evidence
def _partner_dist(T: pd.DataFrame):
    X = T.pivot_table(index="frame", columns="slot", values="x_m")
    Y = T.pivot_table(index="frame", columns="slot", values="y_m")
    D = {}
    for s in X.columns:
        D[s] = {o: np.hypot(X[s] - X[o], Y[s] - Y[o]) for o in X.columns if o != s and o[0] == s[0]}
    return D


def segments(T: pd.DataFrame, joins: dict) -> pd.DataFrame:
    """Adds seg (per slot), near (a partner within OVERLAP_M: no evidence taken) and join_risky (frame starts a
    segment because of a risky join of this robot or of a partner within PARTNER_M)."""
    T = T.sort_values(["slot", "frame"]).reset_index(drop=True)
    D = _partner_dist(T)
    starts = {s: set() for s in T.slot.unique()}
    for s, js in joins.items():
        if s not in D:
            continue
        for f, gap in js:
            near = [o for o, d in D[s].items() if f in d.index and d.loc[f] <= PARTNER_M]
            if gap >= GAP_F or near:
                starts[s].add(int(f))
                for o in near:   # the partner close by at a risky join drops too
                    starts.setdefault(o, set()).add(int(f))
    near = np.zeros(len(T), bool)
    seg = np.zeros(len(T), int)
    jr = np.zeros(len(T), bool)
    for s, idx in T.groupby("slot").indices.items():
        fr = T.frame.to_numpy()[idx]
        if s in D and D[s]:
            m = np.min(np.stack([d.reindex(fr).to_numpy() for d in D[s].values()], 1), 1)
            near[idx] = np.nan_to_num(m, nan=np.inf) <= OVERLAP_M
        st = np.isin(fr, sorted(starts.get(s, ())))
        jr[idx] = st
        seg[idx] = np.cumsum(st)
    T["seg"], T["near"], T["join_risky"] = seg, near, jr
    return T


UNSEEN_F = 30   # frames


def long_gaps(T: pd.DataFrame) -> set:
    """Rules 3: (slot, frame) in stretches of over UNSEEN_F frames in which no camera saw the robot (tracks.csv rows)."""
    out = set()
    if "status" not in T:
        return out
    seen = (T.status == "detected") | (T.pos_state == "v" if "pos_state" in T else False)
    for s, g in T.assign(seen=seen).sort_values("frame").groupby("slot"):
        z, fr = (~g.seen).to_numpy(int), g.frame.to_numpy(int)
        e = np.flatnonzero(np.diff(np.r_[0, z, 0]))
        for a, b in zip(e[::2], e[1::2]):
            if b - a > UNSEEN_F:
                out |= {(s, int(f)) for f in fr[a:b]}
    return out


def read_elsewhere(T: pd.DataFrame, reads: pd.DataFrame) -> set:
    """Rules 3: (slot, frame) where team T's number was read twice or more on another robot of the alliance: from the
    last read of T on its own track before that to the first one after. A lone read elsewhere is usually a misread.
    reads: attach_reads' rows, without those next to a partner."""
    out = set()
    for s, g in T.groupby("slot"):
        t = g.team.iloc[0]
        if pd.isna(t):
            continue
        r = reads[(reads.ev_team == int(t)) & (reads.slot.str[0] == s[0])]
        mine = np.unique(r.frame[r.slot == s].to_numpy(int))
        away = np.setdiff1d(r.frame[r.slot != s].to_numpy(int), mine)
        gap = np.searchsorted(mine, away)
        fr = g.frame.to_numpy(int)
        for k in np.unique(gap):
            if (gap == k).sum() >= 2:
                a, b = np.searchsorted(fr, [mine[k - 1] + 1 if k > 0 else fr[0], mine[k] if k < len(mine) else fr[-1] + 1])
                out |= {(s, int(f)) for f in fr[a:b]}
    return out


def attach_reads(T: pd.DataFrame, reads: list) -> pd.DataFrame:
    rows = []
    by = {f: g for f, g in T[T.u_px.notna()].groupby("frame")}
    for r in reads:
        if "slot" in r:   # an alliance-view read that already sits on a robot's track (track_joint)
            rows.append((int(r["frame"]), r["slot"], int(r["team"])))
            continue
        if r.get("margin", 99) < 10 or "frame" not in r or r.get("u") is None:
            continue
        g = by.get(int(r["frame"]))
        if g is None:
            continue
        if r.get("alliance"):
            g = g[g.alliance == r["alliance"]]
        if g.empty:
            continue
        d = np.hypot(g.u_px.to_numpy() - float(r["u"]), g.v_px.to_numpy() - float(r["v"]))
        o = np.argsort(d)
        if d[o[0]] > READ_PX or (len(o) > 1 and d[o[1]] < 2 * d[o[0]] + 15):
            continue
        rows.append((int(r["frame"]), g.slot.iloc[o[0]], int(r["team"])))
    R = pd.DataFrame(rows, columns=["frame", "slot", "ev_team"])
    return R.drop_duplicates(ignore_index=True) if any("slot" in r for r in reads) else R


def attach_matcher(T: pd.DataFrame, D: pd.DataFrame | None, C: pd.DataFrame | None, tau: float = TAU) -> pd.DataFrame:
    if D is None or D.empty:
        return pd.DataFrame(columns=["frame", "slot", "ev_team", "strong"])
    from .identity_combine import piece_labels

    lab = piece_labels(D, tau)
    gate = None      # not known; an empty set: no crop passed
    if C is not None and "gate_pass" in C:
        gate = set(zip(C[C.gate_pass].slot.astype(str), C[C.gate_pass].frame.astype(int)))
    q = D[D.team.notna() & (D.stretch >= 0)]
    by = {f: g for f, g in T[T.x_m.notna()].groupby("frame")}
    rows = []
    for r in q.itertuples():
        g = by.get(int(r.frame))
        if g is None:
            continue
        g = g[g.slot.str[0] == str(r.slot)[0]]
        if g.empty:
            continue
        d = np.hypot(g.x_m.to_numpy() - r.x_m, g.y_m.to_numpy() - r.y_m)
        i = int(np.argmin(d))
        if d[i] > MATCH_M:
            continue
        ref = (getattr(r, "gallery_base", 1) or 0) + (getattr(r, "gallery_own", 0) or 0)
        strong = (lab.get((str(r.slot), int(r.stretch))) == int(r.team)
                  and (gate is None or (str(r.slot), int(r.frame)) in gate) and ref > 0)
        rows.append((int(r.frame), g.slot.iloc[i], int(r.team), bool(strong)))
    return pd.DataFrame(rows, columns=["frame", "slot", "ev_team", "strong"])


VOTE_COLS = ["frame", "slot", "ev_team", "weight"]


def attach_votes(T: pd.DataFrame, scores: pd.DataFrame | None, end: pd.DataFrame | None = None,
                 pose: dict | None = None, iou_min: float = 0.6) -> pd.DataFrame:
    """Rules 2: the scored bumper crops with VOTE_LO <= margin < VOTE_HI tied to the final tracks. Field crops
    (auto_read_scores.csv): the detected box of the same alliance they overlap best, IoU >= iou_min; doubted
    crops vote at any margin from VOTE_LO up, with weight 1. End-view crops (end_scored.csv.gz): identity_endview.assign with the end cameras' pose;
    not those with a partner or the sponsor's mark over the number."""
    out = []
    def pick(S):
        d = S.doubt == 1 if "doubt" in S else False
        return S[(S.margin >= VOTE_LO) & ((S.margin < VOTE_HI) | d)].assign(doubt=lambda x: x.get("doubt", 0))
    if scores is not None and len(scores) and "x0" in T:
        S = pick(scores)[["frame", "alliance", "x0", "y0", "x1", "y1", "pred", "margin", "doubt"]]
        S = S.reset_index(drop=True).reset_index(names="k")
        t = T[(T.status == "detected") & T.x0.notna()][["frame", "slot", "alliance", "x0", "y0", "x1", "y1"]]
        J = S.merge(t, on=["frame", "alliance"], suffixes=("", "_t"))
        ix = np.clip(np.minimum(J.x1, J.x1_t) - np.maximum(J.x0, J.x0_t), 0, None) \
            * np.clip(np.minimum(J.y1, J.y1_t) - np.maximum(J.y0, J.y0_t), 0, None)
        J["iou"] = ix / ((J.x1 - J.x0) * (J.y1 - J.y0) + (J.x1_t - J.x0_t) * (J.y1_t - J.y0_t) - ix)
        out.append(J[J.iou >= iou_min].sort_values("iou", ascending=False).drop_duplicates("k"))
    if end is not None and len(end) and pose and any(p.get("ok") for p in pose.values()):
        from .identity_endview import assign

        if "left_out" in end:      # identity_endview.side_checks: the number may not be this robot's (as track_views.load_end_reads)
            end = end[~end.left_out.isin(["partner", "graphic"])]
        E = pick(end).drop(columns=["slot", "slot_team", "d1", "d2", "assign"], errors="ignore").reset_index(drop=True)
        t = T[T.x_m.notna() & (T.status == "detected")]
        if len(E) and len(t):
            A = assign(E, pose, t)
            out.append(A[A["assign"] == "ok"])
    out = [o for o in out if len(o)]
    if not out:
        return pd.DataFrame(columns=VOTE_COLS)
    V = pd.concat([o[["frame", "slot", "pred", "margin", "doubt"]] for o in out], ignore_index=True)
    return pd.DataFrame({"frame": V.frame.astype(int), "slot": V.slot, "ev_team": V.pred.astype(int),
                         "weight": np.where((V.margin < 5) | (V.doubt == 1), 1, np.where(V.margin < 7, 2, 3))})


def _with_votes(c: str, vt, vw, t: int, need: int = VOTE_MIN) -> str:
    """Rules 2: a segment's class from its reads / matcher class and its votes (teams vt, weights vw); need: the vote
    weight that supports a name without a read."""
    W = float(vw[vt == t].sum())
    X = max((float(vw[vt == o].sum()) for o in set(vt.tolist()) - {t}), default=0.0)
    maj = W > 0 and W >= VOTE_SHARE * (W + X)
    if c == "h":
        return "n" if W >= VOTE_READ and maj else "h"
    if c in ("", "w") and W >= need and maj:
        return "k"
    return c


def _cls(rt, rf, mt, mf, ms, t):
    ro = int((rt != t).sum())
    ra = int((rt == t).sum())
    sa = ms & (mt == t)
    so = ms & (mt != t)
    m_ok = sa.sum() >= MIN_STRONG and (mf[sa].max() - mf[sa].min() >= SPAN_F)
    if ro > 0 or so.sum() >= MIN_STRONG:
        return "g"
    if ra > 0 and m_ok:
        return "a"
    if ra >= 2:
        return "b"
    if ra == 1:
        return "h"
    if m_ok:
        return "c"
    if (mt == t).any():
        return "w"
    return ""


LONE_SEP_F, LONE_LEAD, LONE_ROW, LONE_NEAR_F = 30, 0.1, 3, 45
PIC_COLS = ["frame", "slot", "s0", "s1", "s2", "t0", "t1", "t2"]


def attach_pictures(T: pd.DataFrame, D: pd.DataFrame | None, C: pd.DataFrame | None, teams: dict | None) -> pd.DataFrame:
    """The matcher's pictures one by one: every crop that passed the gate and whose second has an answer (decide.csv: none where a team has no usable
    photo), on the robot it belongs to (as attach_matcher), with its likeness s0..s2 to the alliance's three teams t0..t2. The answers themselves hold for
    a whole piece, so they cannot tell that the robot changed inside it; the pictures can."""
    if D is None or C is None or not teams or not {"gate_pass", "score0", "score1", "score2"} <= set(C):
        return pd.DataFrame(columns=PIC_COLS)
    q = C[C.gate_pass][["slot", "frame", "score0", "score1", "score2"]].merge(D[D.team.notna()][["slot", "frame", "x_m", "y_m"]], on=["slot", "frame"])
    by = {f: g for f, g in T[T.x_m.notna()].groupby("frame")}
    rows = []
    for r in q.itertuples():
        g = by.get(int(r.frame))
        if g is None:
            continue
        g = g[g.slot.str[0] == str(r.slot)[0]]
        if g.empty:
            continue
        d = np.hypot(g.x_m.to_numpy() - r.x_m, g.y_m.to_numpy() - r.y_m)
        i = int(np.argmin(d))
        if d[i] <= MATCH_M:
            rows.append((int(r.frame), g.slot.iloc[i], r.score0, r.score1, r.score2, *(int(t) for t in teams["red" if str(r.slot)[0] == "R" else "blue"])))
    return pd.DataFrame(rows, columns=PIC_COLS)


def picture_support(pics: pd.DataFrame, slot: str, t: int) -> tuple[np.ndarray, np.ndarray]:
    """Frames of the robot's pictures that show team t, and of those that show another robot: LONE_ROW in a row that are more like t than like either
    partner by LONE_LEAD, or less by as much. A picture without such a lead ends a run for t (a partner that looks much like t gives a lead only now and
    then: 8 and 841 in 2026cancmp_qm24) and is passed over in a run against it."""
    g = pics[pics.slot == slot].sort_values("frame")
    if g.empty:
        return np.zeros(0, int), np.zeros(0, int)
    s, own = g[["s0", "s1", "s2"]].to_numpy(float), g[["t0", "t1", "t2"]].to_numpy(int) == t
    lead, fr = np.where(own, s, -9).max(1) - np.where(own, -9, s).max(1), g.frame.to_numpy(int)

    def rows(ok, fr):
        e, keep = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0])), np.zeros(len(fr), bool)
        for a, b in zip(e[::2], e[1::2]):
            keep[a:b] = b - a >= LONE_ROW
        return fr[keep]

    clear = np.abs(lead) >= LONE_LEAD
    return rows(lead >= LONE_LEAD, fr), rows(lead[clear] < 0, fr[clear])


def voices(frames) -> int:
    """How many witnesses reads at these frames are: pictures less than LONE_SEP_F apart are one look at the same thing."""
    n, last = 0, None
    for f in sorted(int(f) for f in frames):
        if last is None or f - last >= LONE_SEP_F:
            n, last = n + 1, f
    return n


def local_conflicts(T: pd.DataFrame, reads: pd.DataFrame, pics: pd.DataFrame | None = None, aside: set | None = None,
                    doubt: set | None = None) -> pd.DataFrame:
    """Rules 3: a segment holding reads of its team T and of another is cut at the last read of T before and the first
    after each run of the others; seg is numbered anew. T: segments' rows (sorted by slot, frame); reads: attach_reads'
    rows on them, without those next to a partner. pics (attach_pictures; None = without them): lone_conflicts; the reads that
    count for nothing go into aside as (slot, frame, team), the frames at which the pictures show another robot into doubt as (slot, frame)."""
    T = T.copy()
    seg = T.seg.to_numpy().astype(np.int64) * 1000
    fr, team = T.frame.to_numpy(), T.team.to_numpy()
    by = {k: g for k, g in reads.groupby(["slot", "seg"])}
    support = {}
    for k, idx in T.groupby(["slot", "seg"]).indices.items():
        r = by.get(k)
        if r is None or pd.isna(team[idx[0]]):
            continue
        t = int(team[idx[0]])
        mine = np.sort(r.frame[r.ev_team == t].to_numpy(int))
        other = np.unique(r.frame[r.ev_team != t].to_numpy(int))
        if not len(other) or (pics is None and not len(mine)):
            continue
        cuts = set()
        if pics is not None:
            if k[0] not in support:
                support[k[0]] = picture_support(pics, k[0], t)
            a, b = int(fr[idx[0]]), int(fr[idx[-1]])
            seen, against = (p[(p >= a) & (p <= b)] for p in support[k[0]])
            cuts, off = lone_conflicts(r, t, seen)
            if doubt is not None and len(against):   # from the last sign of t before such pictures to the first one after
                sure = np.unique(np.r_[mine, seen])
                for i in np.unique(np.searchsorted(sure, against)):
                    doubt.update((k[0], f) for f in range(int(sure[i - 1]) + 1 if i > 0 else a, int(sure[i]) if i < len(sure) else b + 1))
            if aside is not None:
                aside.update((k[0], f, o) for f, o in off)
        else:
            for f in other:
                a, b = np.searchsorted(mine, f), np.searchsorted(mine, f, side="right")
                if a > 0:
                    cuts.add(int(mine[a - 1]) + 1)
                if b < len(mine):
                    cuts.add(int(mine[b]))
        seg[idx] += np.searchsorted(sorted(cuts), fr[idx], side="right")
    T["seg"] = seg
    return T


def lone_conflicts(r: pd.DataFrame, t: int, seen: np.ndarray) -> tuple[set, list]:
    """The reads of other teams on one segment (r: its reads, t: its team), weighed against the matcher's pictures of t (seen: picture_support's frames
    for t inside the segment). Returns the cuts and (frame, team) of the reads that count for nothing. A run of contrary reads lies between two reads of t.
    One voice for each team it names (voices) is a lone read:
      - pictures of t within LONE_NEAR_F on both sides: a misread, it counts for nothing;
      - otherwise the time from the last picture (or read) of t before it to the first one after it is in doubt, no more.
    Two voices or more for the same team: from the last read of t before to the first after, as without the pictures. After a real exchange the pictures
    show the other team, so nothing ends the doubt."""
    mine, o = np.sort(r.frame[r.ev_team == t].to_numpy(int)), r[r.ev_team != t]
    cuts, aside = set(), []
    for k, x in o.groupby(np.searchsorted(mine, o.frame.to_numpy(int))):
        a, b = int(x.frame.min()), int(x.frame.max())
        after = np.searchsorted(mine, b, side="right")
        lo, hi = ([int(mine[k - 1])] if k > 0 else []), ([int(mine[after])] if after < len(mine) else [])
        if max(voices(g) for _, g in x.groupby("ev_team").frame) < 2:
            p, q = seen[seen < a], seen[seen > b]
            if len(p) and len(q) and a - p[-1] <= LONE_NEAR_F and q[0] - b <= LONE_NEAR_F:
                aside += list(zip(x.frame.astype(int), x.ev_team.astype(int)))
                continue
            lo += [int(p[-1])] if len(p) else []
            hi += [int(q[0])] if len(q) else []
        if lo:
            cuts.add(max(lo) + 1)
        if hi:
            cuts.add(min(hi))
    return cuts, aside


def grade(T: pd.DataFrame, reads: list | None, D: pd.DataFrame | None, C: pd.DataFrame | None = None,
          joins: dict | None = None, fills: dict | None = None, mode: str = "segment",
          tau: float = TAU, votes: pd.DataFrame | None = None, doubt: set | None = None,
          pics: pd.DataFrame | None = None, five: bool = False) -> pd.DataFrame:
    """five: an off-season match (offseason.py), where a robot is the last one of its alliance only beside five certain ones. votes: attach_votes' rows = grade by rules 2 (an empty frame when there are none); None = rules 1.
    Per tracks row: frame, slot, team, seg, cls. reads None / D None leave that kind of evidence out (one method
    graded alone). pics: attach_pictures' rows = weigh lone reads of other teams (rules 3, FRC_IDENTITY_LONE_READ). fills: slot -> "v" or "z" for slots named by the vote fill."""
    unseen = long_gaps(T[T.x_m.notna()]) if votes is not None and rules() == 3 else set()
    T = T[T.x_m.notna()][["frame", "slot", "team", "alliance", "x_m", "y_m", "u_px", "v_px", "status"]].copy()
    T = segments(T, joins if joins is not None else fallback_joins(T))
    ok = T[~T.near][["slot", "frame", "seg"]]
    r2, aside = votes is not None, set()
    if r2:
        reads = [r for r in reads or [] if not r.get("doubt")]   # doubted reads are among the votes
    if r2 and rules() == 3:
        q = attach_reads(T, reads or []).merge(ok, on=["slot", "frame"])
        doubt = (doubt or set()) | read_elsewhere(T, q)
        T = local_conflicts(T, q, pics, aside, doubt)
        ok = T[~T.near][["slot", "frame", "seg"]]
    R = attach_reads(T, reads or []).merge(ok, on=["slot", "frame"])
    if aside:
        R = R[[k not in aside for k in zip(R.slot, R.frame, R.ev_team)]]
    M = attach_matcher(T, D, C, tau).merge(ok, on=["slot", "frame"])
    V = votes.merge(ok, on=["slot", "frame"]) if r2 else None
    Vg = {k: g for k, g in V.groupby(["slot", "seg"])} if r2 else {}
    fills = fills or {}
    n = len(T)
    cls = np.full(n, "", object)
    team, fr = T.team.to_numpy(), T.frame.to_numpy()
    Rg = {k: g for k, g in R.groupby(["slot", "seg"])}
    Mg = {k: g for k, g in M.groupby(["slot", "seg"])}
    e0 = np.array([], int)
    for (s, k), idx in T.groupby(["slot", "seg"]).indices.items():
        if pd.isna(team[idx[0]]):
            cls[idx] = "-"
            continue
        t = int(team[idx[0]])
        r, m = Rg.get((s, k)), Mg.get((s, k))
        rt = r.ev_team.to_numpy(int) if r is not None else e0
        rf = r.frame.to_numpy(int) if r is not None else e0
        mt = m.ev_team.to_numpy(int) if m is not None else e0
        mf = m.frame.to_numpy(int) if m is not None else e0
        ms = m.strong.to_numpy(bool) if m is not None else np.array([], bool)
        v = Vg.get((s, k))
        vt, vw = (v.ev_team.to_numpy(int), v.weight.to_numpy(float)) if v is not None else (e0, e0)
        vf = v.frame.to_numpy(int) if v is not None else e0
        need = VOTE_FILL if fills.get(s) else VOTE_MIN
        if mode == "segment":
            c = _cls(rt, rf, mt, mf, ms, t)
            cls[idx] = _with_votes(c, vt, vw, t, need) if r2 else c
        else:
            for i in idx:
                a, b = rf <= fr[i], mf <= fr[i]
                c = _cls(rt[a], rf[a], mt[b], mf[b], ms[b], t)
                q = vf <= fr[i]
                cls[i] = _with_votes(c, vt[q], vw[q], t, need) if r2 else c
    if doubt:   # rules 3: boxes of the other alliance's colour, the number read on another robot; before the elimination, which needs partners beyond doubt
        cls = np.array(["g" if (s, f) in doubt and c != "-" else c for s, f, c in zip(T.slot, fr, cls)], object)
    T["cls"] = cls
    P = T.pivot_table(index="frame", columns="slot", values="cls", aggfunc="first")
    sl, first = T.slot.to_numpy(), (T.seg.to_numpy() < (1000 if r2 and rules() == 3 else 1))
    out = cls.copy()
    sure = ("a", "b", "h", "c") + (("n", "k") if r2 else ())
    known, row = P.isin(sure).to_numpy(), P.index.get_indexer(fr)
    partners = {s: [j for j, o in enumerate(P.columns) if o[0] == s[0] and o != s] for s in set(sl)}
    if five:      # an off-season match: the five others are confirmed at this frame, not only probable, and in sight of a camera
        known = P.isin([k for k, v in (STATE2 if r2 else STATE).items() if v == "C"]).to_numpy()
        at, col = {f: j for j, f in enumerate(P.index)}, {s: j for j, s in enumerate(P.columns)}
        for s, f in unseen or long_gaps(T):
            if f in at and s in col:
                known[at[f], col[s]] = False
    for i in np.where((cls == "") | (cls == "w"))[0]:
        s = sl[i]
        contested = r2 and fills.get(s) == "z"   # the crops of this robot name another team: elimination does not cure that
        if len(partners[s]) == 2 and (not five or row[i] >= 0 and known[row[i]].sum() - known[row[i], P.columns.get_loc(s)] == 5) and not contested and row[i] >= 0 and all(known[row[i], j] for j in partners[s]):
            out[i] = "d"
        elif cls[i] == "":
            out[i] = fills.get(s) or ("e" if first[i] else "f")
    if unseen:   # rules 3: nobody saw it, so its place is a guess and the name on that place cannot be sure
        out = np.array(["e" if (s, f) in unseen and c not in "fgz-" else c for s, f, c in zip(sl, fr, out)], object)
    T["cls"] = out
    return T[["frame", "slot", "team", "alliance", "seg", "near", "join_risky", "status", "cls"]] \
        .sort_values(["frame", "slot"]).reset_index(drop=True)


def fills_of(identity_json: dict | None) -> dict:
    """slot -> 'v' (vote fill) or 'z' (vote fill with no vote for its team, or another team with as many)."""
    out = {}
    for s, v in ((identity_json or {}).get("slots") or {}).items():
        if v.get("named_by") != "fill":
            continue
        votes = {int(k): n for k, n in (v.get("crop_votes") or {}).items()}
        mine = votes.get(int(v["team"]), 0) if v.get("team") is not None else 0
        tie = any(n >= mine for k, n in votes.items() if k != v.get("team"))
        out[s] = "z" if mine == 0 or tie else "v"
    return out


def _detections(od: Path) -> pd.DataFrame | None:
    p = od / "detections.csv"
    from .box_colours import correct

    return correct(pd.read_csv(p, usecols=["frame", "x0", "y0", "alliance"]), od) if p.exists() else None


def load_inputs(match_id: str, od: Path | None = None) -> dict:
    """tracks.csv, confident reads (automatic + hand), the matcher's decide/crops (None when absent, and when the
    final track's combined naming fell back to the reader's reads: identity.json combined.fallback, so such a match
    is graded on bumper reads alone), joins (None: fallback), vote fills. od: the match's output folder (default
    config.out_dir)."""
    from . import config as cfg

    od = Path(od) if od is not None else cfg.out_dir(match_id)
    T = pd.read_csv(od / "tracks.csv", low_memory=False)
    reads = []
    if (od / "auto_reads.json").exists():
        reads += json.loads((od / "auto_reads.json").read_text()).get("reads", [])
    hp = od / "bumper_reads.json"
    if hp.exists():
        try:
            h = json.loads(hp.read_text())
            for r in (h.get("reads", []) if isinstance(h, dict) else h):
                if isinstance(r, dict) and {"frame", "u", "v", "team"} <= set(r):
                    reads.append({**r, "margin": 99.0})
        except ValueError:
            pass
    md = Path(cfg.WORK_DIR) / match_id / "matcher"
    D = pd.read_csv(md / "decide.csv.gz") if (md / "decide.csv.gz").exists() else None
    C = pd.read_csv(md / "crops.csv.gz", usecols=["slot", "frame", "gate_pass"]) if (md / "crops.csv.gz").exists() \
        else None
    V = None
    if rules() >= 2:
        sp, wi = od / "auto_read_scores.csv", Path(cfg.WORK_DIR) / match_id / "identity"
        ep, pp = wi / "end_scored.csv.gz", wi / "end_pose.json"
        from .identity_weak import effective

        V = attach_votes(T, effective(pd.read_csv(sp)) if sp.exists() else None, effective(pd.read_csv(ep)) if ep.exists() else None,
                         json.loads(pp.read_text()) if pp.exists() else None)
    jp = od / "identity_joins.json"
    jd = json.loads(jp.read_text()) if jp.exists() else {}
    joins, extra = jd.get("slots"), jd.get("view_reads")
    if joins and rules() == 3:
        joins = {s: [x for x in js if x[0] not in {*jd.get("held", {}).get(s, ()), *jd.get("smooth", {}).get(s, ())}]
                 for s, js in joins.items()}
    if extra:
        reads += [{"frame": f, "slot": s, "team": t, "margin": 99.0, **({"doubt": 1} if x else {})}
                  for s, r in extra.items() for f, t, x in r]
    ij = json.loads((od / "identity.json").read_text()) if (od / "identity.json").exists() else None
    if ((ij or {}).get("combined") or {}).get("fallback") or ij and not ("combined" in ij or (ij.get("automatic_reads") or {}).get("source") == "matcher"):
        D = C = None      # the names came from the reader alone; the matcher's files may be of an earlier run
    elif (cb := (ij or {}).get("combined") or {}) and ("missing" in cb or "other_events" in cb) and D is not None and (md / "decision.json").exists():      # a team without a photo: grade on the answers
        # that were used, by the rule recorded with the names, whatever the environment says today
        from .identity_combine import usable_answers

        D = usable_answers(D, pd.read_csv(md / "crops.csv.gz"), json.loads((md / "decision.json").read_text()), cfg.load_match_info(match_id)["teams"], (cb.get("missing") or {}).get("mode") or "",
                           {int(t): (v["numbers_agree"], v["numbers_against"]) for t, v in (cb.get("other_events") or {}).items()})
    from . import stalls as ST

    fm = ST.frame_map(match_id, od)
    if not fm.empty:   # broadcast stalls (stalls.py): cut frames are not match time; no evidence and no seconds there
        T = T[~fm.in_cut(T.frame.to_numpy())].reset_index(drop=True)
        reads = fm.reads_kept(reads)
        D = fm.drop_rows(D) if D is not None else None
        C = fm.drop_rows(C) if C is not None else None
        V = fm.drop_rows(V) if V is not None else None
    pics = None
    if rules() == 3 and lone_reads():
        cp = md / "crops.csv.gz"
        pics = attach_pictures(T, D, pd.read_csv(cp) if C is not None else None, cfg.load_match_info(match_id).get("teams"))
    return {"T": T, "reads": reads, "pics": pics, "D": D, "C": C, "joins": joins, "fills": fills_of(ij), "fm": fm, "votes": V,
            "five": cfg.offseason_match(match_id), "doubt": other_colour(T, _detections(od)) if rules() == 3 else None}


def export_fields(match_id: str, slots: list, tf0: int, tf1: int, fps: float,
                  od: Path | None = None) -> tuple[dict, dict]:
    """For dashboard_export: per slot the strings id_cert / id_state / id_ok over frames tf0..tf1 (one character per
    frame, indexed as "status"): class letter or '-'; C / P / U or '-'; '1' confirmed, '0' not, '-' no track or no
    name. And the meta summary per robot."""
    I = load_inputs(match_id, od)
    G = grade(I["T"], I["reads"], I["D"], I["C"], I["joins"], I["fills"], variant(), votes=I["votes"],
              doubt=I["doubt"], pics=I["pics"], five=I["five"])
    b = set(bar())
    state = STATE2 if I["votes"] is not None else STATE
    tracks, summ = {}, {}
    n = tf1 - tf0 + 1
    for s in slots:
        c = ["-"] * n
        g = G[G.slot == s]
        for f, k in zip(g.frame.to_numpy(), g.cls.to_numpy()):
            if tf0 <= f <= tf1:
                c[f - tf0] = k
        tracks[s] = {"id_cert": "".join(c), "id_state": "".join(state[k] for k in c),
                     "id_ok": "".join("-" if k == "-" else ("1" if k in b else "0") for k in c)}
        named = [k for k in c if k != "-"]   # cut frames carry '-' here: the seconds are match time only
        summ[s] = {"named_s": round(len(named) / fps, 1),
                   "confirmed_s": round(sum(1 for k in named if k in b) / fps, 1),
                   "by_class_s": {k: round(named.count(k) / fps, 1) for k in CLASSES if k in named}}
        if not I["fm"].empty:   # shown during a cut: the class of the frame before it (the frozen picture's)
            tracks[s] = {k: I["fm"].hold_string(v, tf0) for k, v in tracks[s].items()}
    meta = {**({"lone_read": True} if I["pics"] is not None else {}), "rule": "identity_certainty.py (experiment 71)" if I["votes"] is None else
            f"identity_certainty.py rules {rules()} (experiments 71, 87{' and 100' if rules() == 3 else ''})", "bar": "".join(sorted(b)), "variant": variant(),
            "joins": "identity_joins.json" if I["joins"] is not None else "fallback (first detected frame after a coast)",
            "matcher_decision": I["D"] is not None,
            "classes": {k: DESCRIPTION[k] for k in CLASSES + "-" if k in state},
            "class_state": {k: state[k] for k in CLASSES if k in state},   # what the site sums by_class_s with
            "states": {"C": "confirmed", "P": "probable", "U": "unknown", "-": "no track or no name"},
            "robots": summ}
    return tracks, meta
