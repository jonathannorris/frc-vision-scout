"""Bumper reader and visual matcher combined (FRC_IDENTITY_MODE=combined; experiment 71). The default naming since
19 Dec 2026: FRC_IDENTITY_MODE unset or empty means combined; FRC_IDENTITY_MODE=reader gives the reader alone.

The reader (identity.py) runs on every match as today. The same-robot matcher (identity_match_model.py, then
identity_match.decide) also runs, on the no-reads tracker pass, and its answers are added to the reader's when the
tracker stitches the final tracks (track.run identity_source "combined"). The rule, from experiment 71's evidence:

  A track piece that carries a confident bumper read keeps the reader's team. A piece the reader did not read takes
  the matcher's team when the matcher names that one team over the whole piece with slot margin >= TAU (0.25).
  Everything else is as today (the tracker carries names, elimination, vote fill).

In detail. A "piece" is one of the matcher's own stretches: a slot's track of the no-reads pass between breaks (a coast
of 0.5 s or more, or a box overlap with an alliance partner; identity_match_model.stretches), cut further at the no-reads
pass's risky joins (experiment 99, identity_match.risky_cut; FRC_MATCHER_RISKY_CUT=0 = not). Matcher reads are the
gate-passed crops of pieces whose every answer (one per robot-second, the alliance decided jointly) is the same team
with slot margin >= TAU (stretch_labels' test, at TAU instead of matcher first's 0.10); each is tied to its detection
and so to a tracklet, as bumper reads are (track.reads_to_tracklets). Then:
  - a piece is CONTESTED when any tracklet its reads fall on carries a confident bumper read (hand or automatic) of
    another team, or conflicting bumper reads; a contested piece gives no labels;
  - a tracklet that carries bumper reads is never labelled by the matcher;
  - a tracklet two uncontested pieces would label with different teams is not labelled;
  - a matcher label is dropped when a bumper-labelled tracklet of the same team overlaps it in time (as automatic reads
    give way to hand reads, track.merge_auto_reads).
Track pieces without a label still count: the matcher's scores of their clean crops are a soft cost in the tracker's
joins (picture_cost, experiment 99; FRC_IDENTITY_PICTURE_COST=0 = off).
The remaining labels are hard constraints for the tracker like reads (track_milp), named_by "matcher" where a slot's
chain has no bumper-read tracklet. The no-show rule still decides from bumper reads only (a matcher label never
counts as a read there), and the vote fill still runs on the reader's scored crops.

Why TAU = 0.25: on experiment 56's 26 real test matches the matcher's per-second answer agrees with a confident bumper
read on the same robot in 96.7-100% of robot-seconds from slot margin 0.25 up (both events), against 75-93% between
0.10 and 0.20 (tables in data/work/exp71_combined_identity_20261219/tables/agree_by_margin.csv). The owner's
judgments were not used to set it.

Inputs (made by the matcher steps of matcher first: track_noreads, match, match_decide): data/work/<m>/matcher/
decide.csv.gz and crops.csv.gz, and data/out/<m>/detections.csv.

Where the matcher cannot run or should not be trusted, a match is named by the reader's reads alone (the tracker as
with FRC_IDENTITY_MODE=reader) and the reason is recorded: track_report.json pipeline_log.auto_reads.combine and
identities.json "combined" (fallback, fallback_code), and the batch's status.json stages.track.result
identity_fallback. fallback_reason() decides, in this order (codes):
  setup         the batch found the matcher unusable before starting (no model folder or base library configured or
                found, a missing checkpoint or gate, the DINOv2 weights not in the local cache, torch not installed);
                only with FRC_MATCHER_OPTIONAL=1, else the batch does not start: batch.py sets FALLBACK_ENV for the whole run and
                runs no matcher step
  step_failed   a matcher step (track_noreads, match, match_decide) failed for this match; the batch writes
                FALLBACK_FILE in the match's matcher folder (removed again once the steps succeed)
  no_gpu        as step_failed, the match step finding no GPU, a Mac's included (FRC_MATCHER_DEVICE auto in combined mode does not
                run the matcher on the CPU; FRC_MATCHER_DEVICE=cpu allows it)
  not_run       no decide.csv.gz: the matcher steps never ran for the match (a single-match run outside the batch,
                a batch run without --identity, a run stopped early)
  stale         detections.csv is newer than decide.csv.gz: detection was re-run after the matcher steps (a
                single-match re-run with --force); the old answers are tied to the old detections
  no_reference  a team of the match had no reference photo at all (base library and the event's own photos) when
                the match was decided: the matcher can then only name it by elimination, so its answers are not used
                (only with FRC_MATCHER_MISSING=0; by default the answers such a team cannot spoil are kept: usable_answers())
Certainty grades (identity_certainty.py) are still written for a match that fell back, graded on bumper reads alone.
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from . import config as cfg

MODE = "combined"
TAU = 0.25
PIECE_KEY = "piece"
FALLBACK_ENV = "FRC_IDENTITY_COMBINED_FALLBACK"   # internal, set by batch.py: why the matcher is unusable for this run
FALLBACK_FILE = "combine_fallback.json"           # data/work/<m>/matcher/: written by the batch when a step failed
NO_GPU_ERROR = "MatcherNoGPU"


class NoMatcherReads(FileNotFoundError):
    """The matcher's answers are not used for this match (code: setup, step_failed, no_gpu, not_run, stale,
    no_reference);
    a FileNotFoundError so track.run's fallback to the reader's reads catches it."""

    def __init__(self, code: str, reason: str):
        super().__init__(reason)
        self.code = code


class MatcherNoGPU(RuntimeError):
    """The match step in combined mode found no GPU (raised in the batch's GPU process; a soft step failure)."""


def enabled() -> bool:
    """FRC_IDENTITY_MODE=combined, also when unset or empty (identity_match.identity_mode)."""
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
    reads = []
    Cg = C[C.gate_pass & (C.stretch >= 0)]
    if not len(Cg):
        return reads
    need_f = frozenset(Cg.frame.astype(int).tolist())
    det_w = det[det.frame.isin(need_f)]
    dfr = {int(f): (g[["x0", "y0", "x1", "y1"]].to_numpy(float), g.bx.to_numpy(float), g.by.to_numpy(float),
                    g.conf.to_numpy(float)) for f, g in det_w.groupby("frame")}
    for r in Cg.itertuples():
        key = (str(r.slot), int(r.stretch))
        t = labels.get(key)
        if t is None:
            continue
        ent = dfr.get(int(r.frame))
        if ent is None:
            continue
        b, bx, by, cf = ent
        dd = np.abs(b - np.array([r.x0, r.y0, r.x1, r.y1])).sum(1)
        i = int(dd.argmin())
        if dd[i] > 2.0:
            continue
        al = "red" if r.slot[0] == "R" else "blue"
        reads.append({"frame": int(r.frame), "u": round(float(bx[i]), 1), "v": round(float(by[i]), 1),
                      "team": int(t), "margin": 99.0, "alliance": al, "det_conf": round(float(cf[i]), 3),
                      "box": [round(float(x), 1) for x in b[i]], "source": "matcher",
                      PIECE_KEY: f"{key[0]}|{key[1]}", "piece_min_margin": round(lo.get(key, float("nan")), 4)})
    return reads


def teams_without_reference(decision: dict) -> list[int]:
    """Teams of a match with no reference photo at all when it was decided (decision.json gallery: team -> [base
    photos, own-event photos])."""
    return sorted(int(t) for t, v in (decision.get("gallery") or {}).items() if sum(int(x or 0) for x in v) == 0)


MISSING_ENV = "FRC_MATCHER_MISSING"
PARTNER_FLOOR = 0.60       # mean score (cosine) of a piece's crops: from here on a robot is not mistaken for a partner. 2026micmp3 and 2026utwv, 15,007 pieces of known robots:
#                            a robot scores 0.67 with its own photos (middle), 0.28 to 0.36 with a partner's; without its own photos 0.25 % of its pieces (0.04 % of the crops) would
#                            pass for a partner at 0.60, with the margin alone 5 %; 75 % of a partner's own pieces pass


def missing_mode(v: str | None = None) -> str:
    """FRC_MATCHER_MISSING, for a match in which a team has no reference photo. 0: none of the matcher's answers are used (the rule until 24 Dec 2026). "alliance": those of
    the other alliance are (red and blue are decided separately, so a missing photo in one says nothing about the other). "partners" (the default): also those that name a partner of
    that team, when the piece looks like the partner by itself (PARTNER_FLOOR). v: a mode recorded with a match instead of the environment's. The team without a photo is never named by the matcher; the tracker's elimination is as it was."""
    v = (os.environ.get(MISSING_ENV, "") or "partners" if v is None else v).strip().lower()
    if v in ("", "0", "off", "no", "false"):
        return ""
    if v not in ("alliance", "partners"):
        raise ValueError(f"{MISSING_ENV} must be alliance, partners or empty, not {v!r}")
    return v


def teams_seen_elsewhere(decision: dict) -> list[int]:
    """Teams that only had photos of OTHER events of the season when the match was decided, later ones too (FRC_MATCHER_EARLIER_EVENTS=season). The robot may have been rebuilt, and no number
    of this event has backed the photos yet (then it would have photos of its own, and the others stop counting: identity_library.own_first)."""
    return sorted(int(t) for t, v in (decision.get("gallery") or {}).items() if decision.get("season") and int(v[0] or 0) and not int(v[1] or 0))


def numbers_against_photos(D: pd.DataFrame, C: pd.DataFrame, reads: list, far) -> dict[int, tuple[int, int]]:
    """{team: (agree, against)} for teams known from other events only: accepted bumper numbers of the team (no weak ones, identity_weak) that lie in a piece the matcher gave to it, and in a piece it gave to somebody else (a piece whose seconds got two names counts for neither). The number is
    put to the nearest crop of the alliance within half a second."""
    ans = {(s, int(k)): int(t.iloc[0]) for (s, k), t in D[D.team.notna() & (D.stretch >= 0)].groupby(["slot", "stretch"]).team if t.nunique() == 1}
    out = {int(t): [0, 0] for t in far}
    C = C[C.stretch >= 0]
    side = {a: C[C.slot.str[0] == a] for a in "RB"}
    for r in reads:
        t = int(r["team"])
        if t not in out or "box" not in r or r.get("source") == "weak":
            continue
        q = side["R" if r["alliance"] == "red" else "B"]
        q = q[(q.frame - r["frame"]).abs() <= 15]
        if not len(q):
            continue
        d = (q.x0 - r["box"][0]).abs() + (q.y0 - r["box"][1]).abs()
        k = q.loc[d.idxmin()]
        if d.min() < 80 and (k.slot, int(k.stretch)) in ans:
            out[t][ans[(k.slot, int(k.stretch))] != t] += 1
    return {t: tuple(v) for t, v in out.items()}


def numbers_of_match(match_id: str, D: pd.DataFrame, C: pd.DataFrame, decision: dict) -> dict:
    """numbers_against_photos() with the match's accepted numbers (auto_reads.json); {} when no team is known from other events only."""
    import json

    from .stalls import frame_map

    far = teams_seen_elsewhere(decision)
    f = cfg.out_dir(match_id) / "auto_reads.json"
    return numbers_against_photos(D, C, frame_map(match_id).reads_kept(json.loads(f.read_text())["reads"]) if f.exists() else [], far) if far else {}


def alliances_left(decision: dict, teams: dict) -> list[str]:
    """Alliances that can still give answers in missing_mode(): those with photos of all their teams; with "partners" those with a photo of any."""
    miss = set(teams_without_reference(decision))
    return [al for al in ("red", "blue") if not (n := len(miss & {int(t) for t in teams[al]})) or missing_mode() == "partners" and n < len(teams[al])]


def usable_answers(D: pd.DataFrame, C: pd.DataFrame, decision: dict, teams: dict, mode: str | None = None, numbers: dict | None = None) -> pd.DataFrame:
    """D (decide.csv) without the answers a team without photos may have spoiled: team empty, margin 0. D itself when every team has a photo. mode: the one recorded
    with the match's names (identity.json combined.missing.mode); None = missing_mode(). A team known from other events only may have
    been rebuilt since. numbers = numbers_against_photos(): numbers of this match that agree with the photos, and none against them = the photos are good; more against than for = they count as
    none; else (no number, or not clear) every answer in its alliance has to look like the team it names by itself (PARTNER_FLOOR), as with "partners"."""
    mode, numbers = missing_mode(mode), numbers or {}
    far = {t: numbers.get(t, (0, 0)) for t in teams_seen_elsewhere(decision)}
    miss = set(teams_without_reference(decision)) | {t for t, (a, b) in far.items() if b > a}
    far = {t for t, (a, b) in far.items() if t not in miss and not (a and not b)}
    has = lambda which: {al for al in ("red", "blue") if which & {int(t) for t in teams[al]}}
    out = set() if mode == "partners" else has(miss)          # nothing of these alliances counts
    floor = (has(miss) | has(far)) - out
    if not out and not floor:
        return D
    side = D.slot.str[0].map({"R": "red", "B": "blue"})
    drop = side.isin(out | floor)
    if floor and "score0" in C:
        sc = C[C.gate_pass & (C.stretch >= 0)].groupby(["slot", "stretch"])[["score0", "score1", "score2"]].mean()
        for i, r in D[side.isin(floor) & D.team.notna() & (D.stretch >= 0)].iterrows():
            tm = [int(t) for t in teams["red" if r.slot[0] == "R" else "blue"]]
            if int(r.team) not in miss and int(r.team) in tm and (r.slot, r.stretch) in sc.index and sc.loc[(r.slot, r.stretch)].iloc[tm.index(int(r.team))] >= PARTNER_FLOOR:
                drop[i] = False
    D = D.copy()
    D.loc[drop, "team"], D.loc[drop, "smargin"] = np.nan, 0.0
    return D


def fallback_reason(match_id: str) -> tuple[str, str] | None:
    """(code, reason) when the match must be named by the reader's reads alone, else None (module docstring)."""
    import json

    from .identity_match import matcher_path

    v = os.environ.get(FALLBACK_ENV, "").strip()
    if v:
        return "setup", f"the matcher could not be set up for this run: {v}"
    mk = matcher_path(match_id, FALLBACK_FILE)
    if mk.exists():
        try:
            doc = json.loads(mk.read_text())
        except (OSError, ValueError):
            doc = {}
        return doc.get("code") or "step_failed", doc.get("reason") or "a matcher step failed"
    dc = matcher_path(match_id, "decide.csv.gz")
    if not dc.exists():
        return "not_run", "the matcher steps did not run for this match (no decide.csv.gz)"
    det = cfg.out_dir(match_id) / "detections.csv"
    if det.exists() and det.stat().st_mtime > dc.stat().st_mtime + 1.0:
        return "stale", "detections.csv is newer than the matcher's decide.csv.gz (detection re-run since)"
    dp = matcher_path(match_id, "decision.json")
    try:
        decision = json.loads(dp.read_text())
    except (OSError, ValueError):
        return "not_run", "the matcher steps did not finish for this match (no readable decision.json)"
    miss = teams_without_reference(decision)
    if miss and (missing_mode() == "" or not alliances_left(decision, cfg.load_match_info(match_id)["teams"])):
        return "no_reference", (f"no reference photo of team{'s' if len(miss) > 1 else ''} "
                                f"{', '.join(map(str, miss))} when the match was decided")
    return None


def step_failure_marker(match_id: str, failed: dict[str, str] | None) -> str | None:
    """The batch's record of failed matcher steps for the final track: failed = {stage: error} writes FALLBACK_FILE
    (code no_gpu when the match step found no GPU, else step_failed) and returns the code; None or {} removes it."""
    import json

    from .identity_match import matcher_path

    p = matcher_path(match_id, FALLBACK_FILE)
    if not failed:
        p.unlink(missing_ok=True)
        return None
    code = "no_gpu" if any(NO_GPU_ERROR in (e or "") for e in failed.values()) else "step_failed"
    reason = "; ".join(f"{s} failed: {e}" for s, e in failed.items())
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"code": code, "reason": reason, "stages": sorted(failed)}, indent=1))
    return code


def load_matcher_reads(match_id: str, tau: float = TAU, label=piece_labels) -> dict:
    """The matcher reads of a match at `tau` from the matcher steps' files. Raises NoMatcherReads (a
    FileNotFoundError) when fallback_reason() gives one."""
    from .identity_match import matcher_path

    why = fallback_reason(match_id)
    if why is not None:
        raise NoMatcherReads(*why)
    p = matcher_path(match_id, "decide.csv.gz")
    import json

    C, decision, teams = pd.read_csv(matcher_path(match_id, "crops.csv.gz")), json.loads(matcher_path(match_id, "decision.json").read_text()), cfg.load_match_info(match_id)["teams"]
    D = pd.read_csv(p)
    num = numbers_of_match(match_id, D, C, decision)
    D = usable_answers(D, C, decision, teams, numbers=num)
    miss = sorted({*teams_without_reference(decision), *(t for t, (a, b) in num.items() if b > a)})
    det = pd.read_csv(cfg.out_dir(match_id) / "detections.csv")
    labels = label(D, tau)
    reads = matcher_reads(C, labels, det, D)
    return {"reads": reads, "tau": tau, "pieces_labelled": len(labels),
            "pieces": int(D[D.stretch >= 0].groupby(["slot", "stretch"]).ngroups), "file": str(p),
            **({"missing": {"teams": miss, "mode": missing_mode(), "alliances_used": alliances_left(decision, teams)}} if miss else {}),
            **({"other_events": {str(t): {"photos": (decision.get("other_events") or {}).get(str(t)), "numbers_agree": a, "numbers_against": b} for t, (a, b) in num.items()}} if num else {})}


# ------------------------------------------------------------------ pictures as a cost (experiment 99)
PICTURE_ENV = "FRC_IDENTITY_PICTURE_COST"
PICTURE_W = 3.0


def picture_weight() -> float:
    """FRC_IDENTITY_PICTURE_COST: cost per unit of matcher score (cosine); unset or empty = PICTURE_W, 0 = off. It
    needs the scores the decision stores with FRC_MATCHER_RISKY_CUT on."""
    v = os.environ.get(PICTURE_ENV, "").strip()
    return float(v) if v else PICTURE_W


def crop_scores(match_id: str) -> list[dict]:
    """One row per clean crop (gate passed, not crowded) with the matcher's score for each team of its alliance, in
    the shape track.attach_reads takes. Empty when the decision stored no scores (FRC_MATCHER_RISKY_CUT off)."""
    from .identity_match import matcher_path

    C = pd.read_csv(matcher_path(match_id, "crops.csv.gz"))
    if "score0" not in C:
        return []
    import json

    teams = cfg.load_match_info(match_id)["teams"]
    dp = matcher_path(match_id, "decision.json")
    dec = json.loads(dp.read_text()) if dp.exists() else {}
    miss = set(teams_without_reference(dec))      # their score is 0, not a measurement: picture_cost leaves such an alliance out
    if teams_seen_elsewhere(dec):      # and photos of another event that this match's numbers contradict
        miss |= {t for t, (a, b) in numbers_of_match(match_id, pd.read_csv(matcher_path(match_id, "decide.csv.gz")), C, dec).items() if b > a}
    det = pd.read_csv(cfg.out_dir(match_id) / "detections.csv")
    C = C[C.gate_pass & ~C.crowded]
    dfr = {int(f): g for f, g in det[det.frame.isin(set(C.frame))].groupby("frame")}
    out = []
    for r in C.itertuples():
        g = dfr.get(int(r.frame))
        if g is None:
            continue
        dd = np.abs(g[["x0", "y0", "x1", "y1"]].to_numpy(float) - np.array([r.x0, r.y0, r.x1, r.y1])).sum(1)
        i = int(dd.argmin())
        if dd[i] > 2.0:
            continue
        tm = [int(t) for t in teams["red" if r.slot[0] == "R" else "blue"]]
        out.append({"frame": int(r.frame), "u": float(g.bx.iloc[i]), "v": float(g.by.iloc[i]), "team": tm[0],
                    "scores": {t: float("nan") if t in miss else float(v) for t, v in zip(tm, (r.score0, r.score1, r.score2))}})
    return out


def picture_cost(rows: list[dict], tracks, d: pd.DataFrame, teams: dict, w: float) -> dict:
    """(tracklet, team) -> cost: w x sqrt(clean crops on the tracklet, at most 4) x (best team's mean score - this
    team's). Added to the tracker's appearance cost, so that of two ways to join track pieces that fit the motion about
    equally well, the one that agrees with the pictures on both sides wins; it is never a hard constraint."""
    from .track import attach_reads

    by: dict[int, list] = {}
    for r, t in zip(rows, attach_reads(rows, tracks, d, teams)):
        if t is not None:
            by.setdefault(int(t), []).append(r["scores"])
    out = {}
    for t, ss in by.items():
        if len({tuple(s) for s in ss}) > 1:   # crops read as both alliances
            continue
        mean = {tm: float(np.nanmean([s[tm] for s in ss])) for tm in ss[0]}
        if any(np.isnan(v) for v in mean.values()):   # a team without a reference photo
            continue
        best = max(mean.values())
        for tm, v in mean.items():
            out[t, tm] = w * min(len(ss), 4) ** 0.5 * (best - v)
    return out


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
