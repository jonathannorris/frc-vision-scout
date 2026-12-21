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
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

PARTNER_M, OVERLAP_M, GAP_F = 2.0, 1.0, 15
READ_PX, MATCH_M, TAU, MIN_STRONG, SPAN_F = 25.0, 0.75, 0.25, 3, 30
CLASSES = "abhcwdvefgz"
DESCRIPTION = {"a": "bumper read and matcher agree", "b": "two or more bumper reads", "h": "one bumper read",
               "c": "matcher (strong: 3+ gate-passed answers over 1 s+, margin 0.25+)", "w": "matcher (weak)",
               "d": "by elimination", "v": "vote fill", "z": "vote fill with no vote or a tie",
               "e": "carried (no evidence on this segment)", "f": "carried through a risky join, no evidence since",
               "g": "evidence in conflict", "-": "no track or no name"}
STATE = {**{k: "C" for k in "abc"}, **{k: "P" for k in "hdwve"}, **{k: "U" for k in "fgz"}, "-": "-"}
DEFAULT_BAR = "abc"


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
    return os.environ.get("FRC_IDENTITY_CERTAINTY_BAR", "").strip() or DEFAULT_BAR


def variant() -> str:
    v = os.environ.get("FRC_IDENTITY_CERTAINTY_VARIANT", "").strip() or "segment"
    if v not in ("segment", "forward"):
        raise ValueError(f"FRC_IDENTITY_CERTAINTY_VARIANT must be segment or forward, not {v!r}")
    return v


# ------------------------------------------------------------------ joins
def write_joins(path: Path, slot_paths: dict, tracks: list, to_video=None) -> None:
    """identity_joins.json: per slot, [frame, gap_frames] at each join of its chain (sorted by piece start).
    to_video: the tracker worked on match frames (broadcast stalls, stalls.py): the frame written is the video frame,
    the gap stays in match frames (cut frames are not a gap)."""
    out = {}
    tv = to_video or (lambda f: f)
    for s, p in slot_paths.items():
        pcs = sorted((tracks[t]["frames"][0], tracks[t]["frames"][-1]) for t in p)
        out[s] = [[int(tv(int(b0))), int(b0 - a1 - 1)] for (_, a1), (b0, _) in zip(pcs, pcs[1:])]
    path.write_text(json.dumps({"_doc": "experiment 71 identity_certainty: per slot [frame, gap_frames] of every join "
                                        "of its track pieces", "slots": out}))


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


def attach_reads(T: pd.DataFrame, reads: list) -> pd.DataFrame:
    rows = []
    by = {f: g for f, g in T[T.u_px.notna()].groupby("frame")}
    for r in reads:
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
    return pd.DataFrame(rows, columns=["frame", "slot", "ev_team"])


def attach_matcher(T: pd.DataFrame, D: pd.DataFrame | None, C: pd.DataFrame | None, tau: float = TAU) -> pd.DataFrame:
    if D is None or D.empty:
        return pd.DataFrame(columns=["frame", "slot", "ev_team", "strong"])
    from .identity_combine import piece_labels

    lab = piece_labels(D, tau)
    gate = set()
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
                  and (not gate or (str(r.slot), int(r.frame)) in gate) and ref > 0)
        rows.append((int(r.frame), g.slot.iloc[i], int(r.team), bool(strong)))
    return pd.DataFrame(rows, columns=["frame", "slot", "ev_team", "strong"])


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


def grade(T: pd.DataFrame, reads: list | None, D: pd.DataFrame | None, C: pd.DataFrame | None = None,
          joins: dict | None = None, fills: dict | None = None, mode: str = "segment",
          tau: float = TAU) -> pd.DataFrame:
    """Per tracks row: frame, slot, team, seg, cls. reads None / D None leave that kind of evidence out (one method
    graded alone). fills: slot -> "v" or "z" for slots named by the vote fill."""
    T = T[T.x_m.notna()][["frame", "slot", "team", "alliance", "x_m", "y_m", "u_px", "v_px", "status"]].copy()
    T = segments(T, joins if joins is not None else fallback_joins(T))
    ok = T[~T.near][["slot", "frame", "seg"]]
    R = attach_reads(T, reads or []).merge(ok, on=["slot", "frame"])
    M = attach_matcher(T, D, C, tau).merge(ok, on=["slot", "frame"])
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
        if mode == "segment":
            cls[idx] = _cls(rt, rf, mt, mf, ms, t)
        else:
            for i in idx:
                a, b = rf <= fr[i], mf <= fr[i]
                cls[i] = _cls(rt[a], rf[a], mt[b], mf[b], ms[b], t)
    T["cls"] = cls
    P = T.pivot_table(index="frame", columns="slot", values="cls", aggfunc="first")
    sl, first = T.slot.to_numpy(), (T.seg.to_numpy() == 0)
    out = cls.copy()
    fills = fills or {}
    for i in np.where((cls == "") | (cls == "w"))[0]:
        s, f = sl[i], fr[i]
        partners = [o for o in P.columns if o[0] == s[0] and o != s]
        if len(partners) == 2 and f in P.index and all(P.at[f, o] in ("a", "b", "h", "c") for o in partners):
            out[i] = "d"
        elif cls[i] == "":
            out[i] = fills.get(s) or ("e" if first[i] else "f")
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
    jp = od / "identity_joins.json"
    joins = json.loads(jp.read_text())["slots"] if jp.exists() else None
    ij = json.loads((od / "identity.json").read_text()) if (od / "identity.json").exists() else None
    if ((ij or {}).get("combined") or {}).get("fallback"):   # the names came from the reader alone
        D = C = None
    from . import stalls as ST

    fm = ST.frame_map(match_id, od)
    if not fm.empty:   # broadcast stalls (stalls.py): cut frames are not match time; no evidence and no seconds there
        T = T[~fm.in_cut(T.frame.to_numpy())].reset_index(drop=True)
        reads = fm.reads_kept(reads)
        D = fm.drop_rows(D) if D is not None else None
        C = fm.drop_rows(C) if C is not None else None
    return {"T": T, "reads": reads, "D": D, "C": C, "joins": joins, "fills": fills_of(ij), "fm": fm}


def export_fields(match_id: str, slots: list, tf0: int, tf1: int, fps: float,
                  od: Path | None = None) -> tuple[dict, dict]:
    """For dashboard_export: per slot the strings id_cert / id_state / id_ok over frames tf0..tf1 (one character per
    frame, indexed as "status"): class letter or '-'; C / P / U or '-'; '1' confirmed, '0' not, '-' no track or no
    name. And the meta summary per robot."""
    I = load_inputs(match_id, od)
    G = grade(I["T"], I["reads"], I["D"], I["C"], I["joins"], I["fills"], variant())
    b = set(bar())
    tracks, summ = {}, {}
    n = tf1 - tf0 + 1
    for s in slots:
        c = ["-"] * n
        g = G[G.slot == s]
        for f, k in zip(g.frame.to_numpy(), g.cls.to_numpy()):
            if tf0 <= f <= tf1:
                c[f - tf0] = k
        tracks[s] = {"id_cert": "".join(c), "id_state": "".join(STATE[k] for k in c),
                     "id_ok": "".join("-" if k == "-" else ("1" if k in b else "0") for k in c)}
        named = [k for k in c if k != "-"]   # cut frames carry '-' here: the seconds are match time only
        summ[s] = {"named_s": round(len(named) / fps, 1),
                   "confirmed_s": round(sum(1 for k in named if k in b) / fps, 1),
                   "by_class_s": {k: round(named.count(k) / fps, 1) for k in CLASSES if k in named}}
        if not I["fm"].empty:   # shown during a cut: the class of the frame before it (the frozen picture's)
            tracks[s] = {k: I["fm"].hold_string(v, tf0) for k, v in tracks[s].items()}
    meta = {"rule": "identity_certainty.py (experiment 71)", "bar": "".join(sorted(b)), "variant": variant(),
            "joins": "identity_joins.json" if I["joins"] is not None else "fallback (first detected frame after a coast)",
            "matcher_decision": I["D"] is not None,
            "classes": {k: DESCRIPTION[k] for k in CLASSES + "-"},
            "states": {"C": "confirmed", "P": "probable", "U": "unknown", "-": "no track or no name"},
            "robots": summ}
    return tracks, meta
