"""Bumper reader and visual matcher combined (FRC_IDENTITY_MODE=combined; experiment 71). Off by default.

The reader (identity.py) runs on every match as today. The same-robot matcher (identity_match_model.py, then
identity_match.decide) also runs, on the no-reads tracker pass, and its answers are added to the reader's when the
tracker stitches the final tracks (track.run identity_source "combined"). The rule, from experiment 71's evidence:

  A track piece that carries a confident bumper read keeps the reader's team. A piece the reader did not read takes
  the matcher's team when the matcher names that one team over the whole piece with slot margin >= TAU (0.25).
  Everything else is as today (the tracker carries names, elimination, vote fill).

In detail. A "piece" is one of the matcher's own stretches: a slot's track of the no-reads pass between breaks (a coast
of 0.5 s or more, or a box overlap with an alliance partner; identity_match_model.stretches). Matcher reads are the
gate-passed crops of pieces whose every answer (one per robot-second, the alliance decided jointly) is the same team
with slot margin >= TAU (stretch_labels' test, at TAU instead of matcher first's 0.10); each is tied to its detection
and so to a tracklet, as bumper reads are (track.reads_to_tracklets). Then:
  - a piece is CONTESTED when any tracklet its reads fall on carries a confident bumper read (hand or automatic) of
    another team, or conflicting bumper reads; a contested piece gives no labels;
  - a tracklet that carries bumper reads is never labelled by the matcher;
  - a tracklet two uncontested pieces would label with different teams is not labelled;
  - a matcher label is dropped when a bumper-labelled tracklet of the same team overlaps it in time (as automatic reads
    give way to hand reads, track.merge_auto_reads).
The remaining labels are hard constraints for the tracker like reads (track_milp), named_by "matcher" where a slot's
chain has no bumper-read tracklet. The no-show rule still decides from bumper reads only (a matcher label never
counts as a read there), and the vote fill still runs on the reader's scored crops.

Why TAU = 0.25: on experiment 56's 26 real test matches the matcher's per-second answer agrees with a confident bumper
read on the same robot in 96.7-100% of robot-seconds from slot margin 0.25 up (both events), against 75-93% between
0.10 and 0.20 (tables in data/work/exp71_combined_identity_20261219/tables/agree_by_margin.csv). The owner's
judgments were not used to set it.

Inputs (made by the matcher steps of matcher first: track_noreads, match, match_decide): data/work/<m>/matcher/
decide.csv.gz and crops.csv.gz, and data/out/<m>/detections.csv. Nothing is written by this module.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as cfg

MODE = "combined"
TAU = 0.25
PIECE_KEY = "piece"


def enabled() -> bool:
    """FRC_IDENTITY_MODE=combined (identity_match.identity_mode). Off (reader) by default."""
    from .identity_match import identity_mode

    return identity_mode() == MODE


def rule_doc(tau: float = TAU) -> str:
    return ("Combined naming (FRC_IDENTITY_MODE=combined, experiment 71): a track piece that carries a confident "
            "bumper read keeps the reader's team; a piece the reader did not read takes the matcher's team when the "
            f"matcher names that one team over the whole piece with slot margin >= {tau:g}; otherwise names come "
            "from the tracker as with the reader alone (carried along tracks, elimination, vote fill). A piece is "
            "the matcher's stretch of the no-reads tracker pass between breaks (coast of 0.5 s or more, or a box "
            "overlap with an alliance partner). A piece with a bumper read of another team on any of its tracklets "
            "gives no labels; a tracklet with bumper reads is never labelled by the matcher; a matcher label gives "
            "way to a bumper-labelled tracklet of the same team overlapping it in time. The no-show rule uses bumper "
            "reads only.")


# ------------------------------------------------------------------ matcher reads from the decision table
def piece_labels(D: pd.DataFrame, tau: float = TAU) -> dict[tuple[str, int], int]:
    """(slot, stretch) -> team for pieces whose every answered robot-second names that team with slot margin >= tau.
    D: decide.csv rows (slot, stretch, team, smargin). Seconds with no answer (team empty) do not count either way;
    a second below tau, or a second of another team, makes the piece unlabelled (identity_match.stretch_labels' test
    on the joint answers, which decide.csv holds one row per robot-second of)."""
    q = D[(D.stretch >= 0) & D.team.notna()]
    out = {}
    for (s, k), g in q.groupby(["slot", "stretch"]):
        teams = set(g.team.astype(int))
        if len(teams) == 1 and bool((g.smargin >= tau).all()):
            out[(str(s), int(k))] = int(next(iter(teams)))
    return out


def matcher_reads(C: pd.DataFrame, labels: dict, det: pd.DataFrame, D: pd.DataFrame | None = None) -> list[dict]:
    """Gate-passed crops of labelled pieces as reads (identity_match.pseudo_reads' shape: frame, u, v, team, margin
    99, alliance, det_conf, box, source "matcher") plus the piece key "slot|stretch" and the piece's lowest slot margin.
    A crop is tied to the detection whose box is within 2 px (sum of the four sides), as pseudo_reads does."""
    lo = {}
    if D is not None:
        q = D[(D.stretch >= 0) & D.team.notna()]
        lo = {(str(s), int(k)): float(v) for (s, k), v in q.groupby(["slot", "stretch"]).smargin.min().items()}
    dfr = {f: g for f, g in det.groupby("frame")}
    reads = []
    for r in C[C.gate_pass & (C.stretch >= 0)].itertuples():
        key = (str(r.slot), int(r.stretch))
        t = labels.get(key)
        if t is None:
            continue
        g = dfr.get(int(r.frame))
        if g is None:
            continue
        b = g[["x0", "y0", "x1", "y1"]].to_numpy(float)
        dd = np.abs(b - np.array([r.x0, r.y0, r.x1, r.y1])).sum(1)
        i = int(dd.argmin())
        if dd[i] > 2.0:
            continue
        al = "red" if r.slot[0] == "R" else "blue"
        reads.append({"frame": int(r.frame), "u": round(float(g.bx.iloc[i]), 1), "v": round(float(g.by.iloc[i]), 1),
                      "team": int(t), "margin": 99.0, "alliance": al, "det_conf": round(float(g.conf.iloc[i]), 3),
                      "box": [round(float(x), 1) for x in b[i]], "source": "matcher",
                      PIECE_KEY: f"{key[0]}|{key[1]}", "piece_min_margin": round(lo.get(key, float("nan")), 4)})
    return reads


def load_matcher_reads(match_id: str, tau: float = TAU) -> dict:
    """The matcher reads of a match at `tau` from the matcher steps' files. Raises FileNotFoundError when the matcher
    steps did not run (no decide.csv.gz)."""
    from .identity_match import matcher_path

    p = matcher_path(match_id, "decide.csv.gz")
    if not p.exists():
        raise FileNotFoundError(f"{match_id}: FRC_IDENTITY_MODE=combined but no {p} (the matcher steps did not run)")
    D = pd.read_csv(p)
    C = pd.read_csv(matcher_path(match_id, "crops.csv.gz"))
    det = pd.read_csv(cfg.out_dir(match_id) / "detections.csv")
    labels = piece_labels(D, tau)
    reads = matcher_reads(C, labels, det, D)
    return {"reads": reads, "tau": tau, "pieces_labelled": len(labels),
            "pieces": int(D[D.stretch >= 0].groupby(["slot", "stretch"]).ngroups), "file": str(p)}


# ------------------------------------------------------------------ the merge (used by track.run)
def merge(mreads: list[dict], read_team: dict, read_source: dict | None, bumper_conflicts: dict, tracks,
          d: pd.DataFrame, teams: dict) -> tuple[dict, dict, dict]:
    """Add matcher labels to the bumper-read tracklet labels by the rule above.
    read_team / read_source: tracklet -> team / 'hand'|'auto' after hand and automatic bumper reads were merged;
    bumper_conflicts: tracklet -> [teams] of tracklets whose bumper reads conflict (hand or automatic).
    Returns (read_team, read_source with 'matcher' for the new labels, log)."""
    from .track import attach_reads

    att = attach_reads(mreads, tracks, d, teams)
    pieces: dict[str, dict] = {}
    for r, t in zip(mreads, att):
        if t is None:
            continue
        p = pieces.setdefault(r[PIECE_KEY], {"team": int(r["team"]), "tracklets": set(), "reads": 0})
        p["tracklets"].add(int(t))
        p["reads"] += 1
    bump = {int(t) for t in read_team} | {int(t) for t in bumper_conflicts}
    contested, cand = [], {}
    for key, p in sorted(pieces.items()):
        if any((t in bumper_conflicts) or (t in read_team and int(read_team[t]) != p["team"]) for t in p["tracklets"]):
            contested.append(key)
            continue
        for t in p["tracklets"]:
            if t not in bump:
                cand.setdefault(t, set()).add(p["team"])
    two = sorted(t for t, v in cand.items() if len(v) > 1)
    lab = {t: next(iter(v)) for t, v in cand.items() if len(v) == 1}
    span: dict = {}
    for t, tm in read_team.items():
        span.setdefault(int(tm), []).append((tracks[t]["frames"][0], tracks[t]["frames"][-1]))
    out = dict(read_team)
    src = dict(read_source or {t: "hand" for t in read_team})
    overlap = []
    for t, tm in sorted(lab.items()):
        f0, f1 = tracks[t]["frames"][0], tracks[t]["frames"][-1]
        if any(a <= f1 and f0 <= b for a, b in span.get(tm, [])):
            overlap.append(int(t))
            continue
        out[t] = tm
        src[t] = "matcher"
    cset = set(contested)
    agree = sum(1 for k, p in pieces.items() if k not in cset
                and any(t in read_team and int(read_team[t]) == p["team"] for t in p["tracklets"]))
    log = {"rule": rule_doc(), "tau": TAU, "matcher_reads": len(mreads),
           "matcher_reads_not_attached": int(sum(1 for t in att if t is None)),
           "pieces_with_reads": len(pieces), "pieces_contested": len(contested),
           "pieces_agreeing_with_a_bumper_read": int(agree),
           "contested_pieces": contested[:200],
           "tracklets_labelled_by_matcher": int(sum(1 for v in src.values() if v == "matcher")),
           "tracklets_two_teams": two, "dropped_same_team_overlapping_bumper": overlap}
    return out, src, log
