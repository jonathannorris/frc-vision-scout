"""Team identities for tracker slots (see track.py).

Evidence file data/out/<match>/bumper_reads.json (an INPUT made by a person reading bumper numbers
on enlarged crops, see `python -m frc_vision_scout.track_identity --match <id> --crops`):
    {"_doc": "...", "reads": [{"frame": 1000, "u": 790, "v": 360, "team": 1114, "note": "..."}, ...]}
(u, v) is the image point of the robot the number was read on. The tracker attaches each read to a
tracklet and uses it as a hard constraint when stitching (track_milp.py); here the final slots are
named and every read is re-checked against the final tracks (nearest slot at that frame).
Without the file every slot is 'unassigned' (team empty).

New match: run the tracker once without reads (positions, slots), make crops with --crops, read
numbers that are unambiguous, write bumper_reads.json, run the tracker again; check
identity_sheet.png and the read_holdout section of track_report.json. A read on a box that holds
two robots (robots touching) can pin the wrong robot: prefer crops where the robot stands alone.

Override: data/out/<match>/identities_override.json  {"R1": 1114, "B3": 340, ...} wins over all.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter

import numpy as np
import pandas as pd

from . import config as cfg, offseason
from .config import out_dir, work_dir
from .overlay import load_summary
from .track_noshow import LIST_FILE

SLOTS = ["R1", "R2", "R3", "B1", "B2", "B3"]


def read_votes(match_id: str, tr: pd.DataFrame, reads: list[dict]):
    """Each read votes for the slot (of its team's alliance) whose assigned detection box contains the
    read point; failing that, the slot whose track (u_px, v_px) is nearest at that frame (within
    80 px, and the next same-alliance slot at least 25 px further away)."""
    teams = load_summary(match_id)["teams"]
    team_all = {t: al for al in ("red", "blue") for t in teams[al]}
    votes = {s: [] for s in SLOTS}
    unused = []
    idx = tr.set_index(["frame", "slot"])
    for r in reads:
        al = team_all.get(r["team"])
        if al is None or r["frame"] not in idx.index.get_level_values(0):
            unused.append({**r, "why": "team not in this match or frame not tracked"})
            continue
        cand = []
        inbox = []
        for s in SLOTS:
            if (s[0] == "R") != (al == "red"):
                continue
            row = idx.loc[(r["frame"], s)]
            if row.status == "absent":   # no-show slot (track_noshow.py): no robot to vote for
                continue
            cand.append((float(np.hypot(row.u_px - r["u"], row.v_px - r["v"])), s, row.status))
            if row.status == "detected" and row.x0 <= r["u"] <= row.x1 and row.y0 <= r["v"] <= row.y1:
                inbox.append((float(np.hypot((row.x0 + row.x1) / 2 - r["u"], (row.y0 + row.y1) / 2 - r["v"])),
                              s, row.status))
        if not cand:
            unused.append({**r, "why": "no robot of this alliance played"})
            continue
        cand.sort()
        if inbox:  # the read lies on the detection assigned to a slot: that slot
            inbox.sort()
            cand = inbox + [c for c in cand if c[1] != inbox[0][1]]
            cand[0] = (0.0, cand[0][1], cand[0][2])
        if not inbox and (cand[0][0] > 80 or (len(cand) > 1 and cand[1][0] - cand[0][0] < 25)):
            unused.append({**r, "why": f"no unambiguous slot (nearest {cand[0][1]} {cand[0][0]:.0f}px, "
                                       + (f"next {cand[1][1]} {cand[1][0]:.0f}px)" if len(cand) > 1 else "no other)")})
            continue
        votes[cand[0][1]].append({"frame": r["frame"], "team": r["team"], "dist_px": round(cand[0][0], 1),
                                  "track_status": cand[0][2]})
    return votes, unused


def longest_conflict(votes: list[dict], team, times: dict) -> dict | None:
    """The longest stretch of reads of one other team on a slot without a read of the slot's own team in between:
    {team, frames: [first, last], reads, seconds}; None without a read of another team. votes: read_votes()[slot];
    times: frame -> seconds. Reads of the same frame count as one moment for the order: a frame that also has a read
    of the own team ends the stretch."""
    by_frame = {}
    for v in votes:
        by_frame.setdefault(int(v["frame"]), []).append(v["team"])
    best, cur = None, None
    for f in sorted(by_frame):
        seen = by_frame[f]
        if team in seen:
            cur = None
            continue
        other = max(set(seen), key=lambda t: (seen.count(t), cur is not None and t == cur["team"]))
        if cur is None or cur["team"] != other:
            cur = {"team": other, "frames": [f, f], "reads": 0, "seconds": 0.0}
        cur = {**cur, "frames": [cur["frames"][0], f], "reads": cur["reads"] + seen.count(other),
               "seconds": round(float(times[f] - times[cur["frames"][0]]), 2)}
        if best is None or (cur["seconds"], cur["reads"]) > (best["seconds"], best["reads"]):
            best = cur
    return best


# Automatic identity (FRC_IDENTITY_AUTO; identity.py): flag rule for "a person should check this alliance"
FLAG_MIN_READS = 5       # a robot with fewer confident reads (hand + automatic) on its slot than this is thinly read
FLAG_THIN_ROBOTS = 2     # ... and an alliance with at least this many thinly read robots is flagged
FLAG_FILL_MARGIN = 5     # a vote fill whose best assignment beats the next by fewer votes than this is flagged
FLAG_CONFLICT_S = 0.6    # a slot is flagged when automatic reads of one other team lie on it at moments at least this many
#                          seconds apart, with no read of its own team in between: the sign of a robot that carries a
#                          wrong name. Single reads that go astray (two robots in one box) do not flag, however many
#                          reads the slot has.
NAMED_BY = {"bumper_read": "hand_read", "auto_read": "auto_read", "elimination": "elimination", "fill": "fill",
            "override": "override", "unassigned": "unassigned", "absent": "absent",
            "matcher": "matcher"}   # matcher first (identity_match.py): named by the same-robot matcher's reads


def assign_identities(match_id: str, tr: pd.DataFrame, slot_team: dict, slot_paths: dict,
                      read_team: dict, reads: list[dict], tracks, auto: dict | None = None,
                      absent: dict | None = None, doubt: dict | None = None) -> dict:
    """slot_team: team of the chain the stitcher gave each slot; read_team: tracklet -> team (reads).
    method 'bumper_read'  the slot's chain contains tracklets with bumper reads of that team
           'auto_read'    (automatic identity only) idem, but every such tracklet was labelled by automatic reads
           'elimination'  no read on this slot, but the alliance's other two slots are named by reads
                          (closed world: the remaining robot must be the remaining team)
           'fill'         (automatic identity only) still unnamed after that: the assignment of the alliance's
                          remaining teams that most confident read crops along the slots vote for
           'unassigned'   otherwise (team left empty)
           'override'     identities_override.json
           'absent'       the no-show rule (track_noshow.py) judged the team absent: the slot has no robot, keeps the
                          team number, and carries "absent": true and the rule's reason
    absent: {slot: {"team", "reason"}} for such slots (None or empty: none).
    doubt: {alliance: {"teams", "note", "reason"}} for alliances the no-show rule flagged (possible_no_show): every
    slot of that alliance whose final team is one of "teams" (or that has no team) gets "doubtful": true,
    "doubt_note" (one plain sentence for the page) and "doubt_reason"; the dashboard export leaves its numbers out.
    auto (automatic identity on): identity.load_auto() result plus "read_source" {tracklet: 'hand'|'auto'}; then
    the result also carries "_automatic" (written by track.py to identity.json)."""
    votes, unused = read_votes(match_id, tr, reads)
    src = (auto or {}).get("read_source") or {}
    # matcher first (auto["source"] == "matcher"): the automatic reads are the matcher's, method "matcher"
    auto_method = "matcher" if (auto or {}).get("source") == "matcher" else "auto_read"
    combined = (auto or {}).get("source") == "combined"   # experiment 71: bumper reads plus matcher labels
    absent = absent or {}
    loose = cfg.offseason_match(match_id)      # off-season: the numbers on the list and the robots on the field may differ (offseason.py)
    named = ("bumper_read", "auto_read", "absent") if absent else ("bumper_read", "auto_read")
    if auto_method == "matcher" or combined:
        named += ("matcher",)
    out = {}
    for s in SLOTS:
        if s in absent:
            out[s] = {"alliance": "red" if s[0] == "R" else "blue", "team": int(absent[s]["team"]), "method": "absent",
                      "absent": True, "chain_team": None, "read_labelled_tracklets": 0, "read_frames": [],
                      "frames_on_read_tracklets": [], "conflicting_read_votes": [],
                      "absent_basis": absent[s].get("basis"), "absent_note": absent[s].get("note"),
                      "note": ("on the field out of sight: " if absent[s].get("basis") == "checked_hidden" else "did not play: ") + absent[s]["reason"]}
            continue
        al = "red" if s[0] == "R" else "blue"
        lab = [t for t in slot_paths[s] if t in read_team and read_team[t] == slot_team[s]]      # (another team's read the chain overruled names nobody)
        frames = sorted({f for t in lab for f in tracks[t]["frames"]})
        v = votes[s]
        bad = [x for x in v if x["team"] != slot_team[s]]
        o = {"alliance": al, "team": None, "method": "unassigned", "chain_team": slot_team[s],
             "read_labelled_tracklets": len(lab),
             "read_frames": sorted({x["frame"] for x in v if x["team"] == slot_team[s]}),
             "frames_on_read_tracklets": [frames[0], frames[-1], len(frames)] if frames else [],
             "conflicting_read_votes": bad}
        if lab:
            hand = [t for t in lab if src.get(t, "hand") == "hand"]
            method = "bumper_read" if hand else auto_method
            if combined:   # a slot whose chain has only matcher-labelled tracklets is named by the matcher
                mt = [t for t in lab if src.get(t) == "matcher"]
                if not hand and len(mt) == len(lab):
                    method = "matcher"
            o["team"], o["method"] = int(slot_team[s]), method
            if auto is not None:
                o["read_labelled_tracklets_hand_auto"] = [len(hand), len(lab) - len(hand)]
            if combined:
                o["read_labelled_tracklets_matcher"] = len(mt)
        out[s] = o
    if loose:
        say = offseason.another_number((auto or {}).get("scores"), tr)
        for s in SLOTS:
            if out[s]["method"] in ("auto_read", "matcher") and offseason.not_this_team(say.get(s), out[s]["team"], load_summary(match_id)["teams"]):
                out[s].update(team=None, method="unassigned", why_unnamed=offseason.WHY["number"])
    for s in SLOTS:  # a chain with no read and no elimination carries an arbitrary team label: hide it
        mates = [m for m in SLOTS if m[0] == s[0] and m != s]
        if out[s]["method"] == "unassigned" and not all(out[m]["method"] in named for m in mates):
            out[s]["chain_team"] = None
    for s in SLOTS:
        o = out[s]
        if o["method"] == "absent":
            continue
        if o["method"] == "unassigned":
            mates = [m for m in SLOTS if m[0] == s[0] and m != s]
            if loose:      # the name that is left over comes last of all (offseason.last_names)
                o["chain_team"] = None
                o["note"] = "no bumper read attributable to this slot; team left empty"
            elif all(out[m]["method"] in named for m in mates):
                o["team"], o["method"] = int(o["chain_team"]), "elimination"
                o["note"] = ("no bumper number read on this robot; the other two robots of the alliance "
                             "are identified by reads, so this is the remaining team (correct only if "
                             "the other two tracks never swap onto this robot)")
            else:
                o["note"] = "no bumper read attributable to this slot; team left empty"
        if o["conflicting_read_votes"]:
            o["note"] = (o.get("note", "") + f" WARNING: {len(o['conflicting_read_votes'])} reads of other "
                         "teams lie on this track; check the identity sheet").strip()
    if auto is not None:
        summary = automatic_fill_and_flags(match_id, tr, out, auto)
    ov_p = out_dir(match_id) / "identities_override.json"
    if ov_p.exists():
        ov = json.loads(ov_p.read_text())
        for s, t in ov.items():
            if s in out:
                out[s]["team"] = int(t) if t not in (None, "") else None
                out[s]["method"] = "override"
                out[s]["note"] = f"set by {ov_p.name}"
                if auto is not None:
                    summary["slots"][s].update(team=out[s]["team"], named_by="override")
        if loose:      # a name somebody set is not given twice: the vote's goes
            for s in SLOTS:
                if out[s]["method"] == "fill" and any(out[x]["method"] == "override" and out[x]["team"] == out[s]["team"] for x in SLOTS):
                    out[s].update(team=None, method="unassigned", note="its vote's name was set for another robot")
                    summary["slots"][s].update(team=None, named_by="unassigned")
    for al, dd in (doubt or {}).items():   # after the fill and any override: the final team decides
        teams = {int(t) for t in dd.get("teams") or []}
        for s in SLOTS:
            o = out[s]
            if o["alliance"] != al or o.get("absent") or not (o["team"] is None or int(o["team"]) in teams):
                continue
            own = (dd.get("each") or {}).get(int(o["team"]) if o["team"] is not None else None) or dd
            o.update(doubtful=True, doubt_note=own.get("note"), doubt_reason=own.get("reason"))
            if auto is not None and s in summary["slots"]:
                summary["slots"][s]["doubtful"] = True
    if loose:
        offseason.hardly_seen(out, summary if auto is not None else None, tr, out_dir(match_id) / LIST_FILE)
        offseason.last_names(out, summary if auto is not None else None, tr, load_summary(match_id)["teams"], named, FLAG_CONFLICT_S, FLAG_MIN_READS, cfg.FPS)
        for s in SLOTS:
            if near := offseason.near_number(say.get(s), out[s]["team"], load_summary(match_id)["teams"]):
                out[s]["also_read"] = near
                print(f"[offseason] {match_id} {s}: {near['number']}, on nobody's list, read on {out[s]['team']} in {near['crops']} crops", flush=True)
    out["_reads_not_attributed"] = unused
    if auto is not None:
        out["_automatic"] = summary
    return out


def automatic_fill_and_flags(match_id: str, tr: pd.DataFrame, out: dict, auto: dict) -> dict:
    """Vote fill for slots still unnamed (changes `out` in place) and the per-alliance flag rule; returns the
    content of identity.json. Fill: every scored crop with margin >= fill_margin votes for its team on the slot
    whose assigned box it overlaps (identity.chain_votes); among the assignments of the alliance's teams that keep
    the slots already named, the one with most votes wins; fill margin = its votes minus the next one's."""
    import itertools

    from .identity import chain_votes

    loose = cfg.offseason_match(match_id)
    st = auto.get("settings") or {}
    fill_margin = float(st.get("fill_margin", 4.0))
    teams = load_summary(match_id)["teams"]
    cv = chain_votes(auto.get("scores"), tr, fill_margin)
    av, _ = read_votes(match_id, tr, auto["reads"])
    # matcher first: no vote fill (there are no scored crops to vote, so a fill would be an arbitrary pick); a slot the
    # matcher reads do not name stays unassigned and the matcher-first rule calls the reader
    no_fill = auto.get("source") == "matcher"
    alliances = {}
    for al, pre in (("red", "R"), ("blue", "B")):
        slots = [f"{pre}{i}" for i in (1, 2, 3)]
        cands = [int(t) for t in teams[al]]
        fixed = {s: out[s]["team"] for s in slots if out[s]["team"] is not None}
        fill = None
        if len(fixed) < 3 and not no_fill:
            sc = []
            for p in itertools.permutations(range(3)):
                if any(cands[p[i]] != fixed[s] for i, s in enumerate(slots) if s in fixed):
                    continue
                sc.append((sum(cv[s][cands[p[i]]] for i, s in enumerate(slots)), p))
            sc.sort(reverse=True)
            best = sc[0]
            fill = {"slots": [s for s in slots if s not in fixed], "best_votes": int(best[0]),
                    "next_votes": int(sc[1][0]) if len(sc) > 1 else None,
                    "margin": int(best[0] - sc[1][0]) if len(sc) > 1 else None,
                    "assignments_considered": len(sc)}
            for i, s in enumerate(slots):
                if s in fixed:
                    continue
                o = out[s]
                if loose and (o.get("why_unnamed") or not offseason.clear_vote(cv[s], cands[best[1][i]], FLAG_FILL_MARGIN)):
                    if sum(cv[s].values()) and not o.get("why_unnamed"):
                        o["why_unnamed"] = offseason.WHY["vote"]
                    continue
                o["team"], o["method"] = cands[best[1][i]], "fill"
                o["chain_team"] = None
                o["note"] = (f"no read on this robot's chain; named by the vote fill (crops with margin >= "
                             f"{fill_margin:g} along the track: {dict(cv[s])}; fill margin {fill['margin']} votes)")
        alliances[al] = {"fill": fill}
    slots_out = {}
    times = dict(zip(tr["frame"].astype(int), tr["t"]))
    for s in SLOTS:
        o = out[s]
        hand_ok = len(o["read_frames"]) if o["method"] != "fill" else 0
        a_ok = [x for x in av[s] if x["team"] == o["team"]]
        a_bad = [x for x in av[s] if x["team"] != o["team"]]
        slots_out[s] = {"team": o["team"], "named_by": NAMED_BY.get(o["method"], o["method"]),
                        **({"absent": True} if o.get("absent") else {}),
                        **({"why_unnamed": o["why_unnamed"]} if o.get("why_unnamed") else {}),
                        "hand_reads": hand_ok, "auto_reads_agreeing": len(a_ok), "auto_reads_conflicting": len(a_bad),
                        "auto_conflicting_frames_teams": [[x["frame"], x["team"]] for x in a_bad][:20],
                        "auto_conflict_longest": longest_conflict(av[s], o["team"], times) if a_bad else None,
                        "confident_reads": hand_ok + len(a_ok),
                        "crop_votes": {str(k): int(v) for k, v in sorted(cv[s].items())}}
    for al, pre in (("red", "R"), ("blue", "B")):
        slots = [f"{pre}{i}" for i in (1, 2, 3)]
        reasons = []
        ns = (auto.get("no_show") or {}).get(al) or {}
        played = [s for s in slots if not slots_out[s].get("absent")]
        if ns.get("decision") == "empty":
            alliances[al]["no_show"] = {"absent_team": ns["absent_team"], "basis": ns.get("basis"),
                                        "note": ns.get("note"), "reason": ns["reason"], "evidence": ns["evidence"]}
            if ns.get("absent_teams"):   # added key: the checked list named two robots of this alliance
                alliances[al]["no_show"]["absent_teams"] = {str(t): v for t, v in ns["absent_teams"].items()}
        elif ns.get("decision") == "flag":
            reasons.append(ns["reason"])
            alliances[al]["no_show"] = {"possible": True, "evidence": ns["evidence"]}
            if ns.get("doubtful_teams"):   # added keys: the teams that may not have played (their numbers are withheld)
                alliances[al]["no_show"].update(doubtful_teams=ns["doubtful_teams"], note=ns.get("note"))
        elif ns.get("cleared"):   # added key: a check of the video saw all three robots (no_show_checks.json "played")
            alliances[al]["no_show"] = {"possible": False, "cleared": ns["cleared"], "evidence": ns["evidence"]}
        slots = played
        thin = [s for s in slots if slots_out[s]["confident_reads"] < FLAG_MIN_READS]
        if len(thin) >= FLAG_THIN_ROBOTS:
            reasons.append(f"few_reads: {', '.join(thin)} have < {FLAG_MIN_READS} confident reads")
        weak = [s for s in slots if slots_out[s]["named_by"] in ("elimination", "fill", "unassigned")]
        if weak:
            reasons.append("named_without_reads: " + ", ".join(f"{s} {slots_out[s]['named_by']}" for s in weak))
        f = alliances[al]["fill"]
        if f and (f["margin"] is None or f["margin"] < FLAG_FILL_MARGIN):
            reasons.append(f"fill_margin_small: {f['margin']} votes (< {FLAG_FILL_MARGIN})")
        conf = [(s, c) for s in slots
                if (c := slots_out[s]["auto_conflict_longest"]) and c["seconds"] >= FLAG_CONFLICT_S]
        if conf:
            reasons.append("conflicting_reads: " + ", ".join(
                f"{s} read as {c['team']} {c['reads']} times over {c['seconds']:.1f} s" for s, c in conf))
        alliances[al].update(needs_check=bool(reasons), reasons=reasons)
    return {
        "_doc": ("How each slot got its team when automatic identity is on (FRC_IDENTITY_AUTO; identity.py). named_by: "
                 "hand_read (bumper_reads.json), auto_read (automatic reads, auto_reads.json), elimination (the other "
                 "two robots are named by reads), fill (vote of confident crops along the track), override, "
                 "unassigned. confident_reads = hand reads + automatic reads (margin >= read_margin) on the slot that "
                 "agree with its team. needs_check: a person should look at the alliance (identity_sheet, crops)."),
        "automatic_reads": {"file": auto.get("file"), "model": auto.get("model"), "n_reads": len(auto["reads"]),
                            "read_margin": st.get("read_margin_used"), "fill_margin": fill_margin,
                            **({"source": "matcher", "vote_fill": "off (matcher reads)"} if no_fill else {})},
        **({"combined": {k: v for k, v in auto["combine"].items()
                         if k not in ("contested_pieces", "tracklets_two_teams", "dropped_same_team_overlapping_bumper")}}
           if auto.get("source") == "combined" and auto.get("combine") else {}),
        "flag_rule": (f"alliance flagged when >= {FLAG_THIN_ROBOTS} robots have < {FLAG_MIN_READS} confident reads, "
                      f"or a slot is named by elimination / fill (or unassigned), or the fill margin is < "
                      f"{FLAG_FILL_MARGIN} votes, or automatic reads of one other team lie on a slot at "
                      f"moments >= {FLAG_CONFLICT_S:g} s apart with no read of its own team in between"),
        "needs_check": any(alliances[al]["needs_check"] for al in alliances),
        "alliances": alliances, "slots": slots_out}


def crops_for_reading(match_id: str, step_s: float = 6.0, min_conf: float = 0.6, per_img: int = 12):
    """Write sheets of 4x crops of confident, near-side detections for reading bumper numbers by eye.
    Each crop is labelled with frame and bumper point so the read can be entered in bumper_reads.json."""
    import cv2

    from .detect import load_detections
    from .track_appearance import grab_frames

    ev = load_summary(match_id)["events"]
    d = load_detections(match_id)
    d = d[(d.conf >= min_conf) & (d.frame >= ev["match_start"]) & (d.frame <= ev["match_end"])]
    d = d[(d.by >= 300) & (d.x1 - d.x0 >= 80)]  # near half, large boxes: numbers legible
    d = d.assign(tb=(d.frame / (step_s * cfg.use_match(match_id))).astype(int))
    pick = d.sort_values("conf", ascending=False).groupby(["tb", "alliance"]).head(3)
    pick = pick.sort_values("frame")
    imgs = grab_frames(match_id, pick.frame.unique())
    wd = work_dir(match_id, "track") / "reads"
    wd.mkdir(exist_ok=True)
    tiles = []
    for r in pick.itertuples():
        img = imgs[r.frame]
        x0, y0, x1, y1 = int(r.x0) - 6, int(r.y0) - 6, int(r.x1) + 6, int(r.y1) + 6
        c = img[max(0, y0):y1, max(0, x0):x1]
        c = cv2.resize(c, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        c = cv2.resize(c, (360, int(360 * c.shape[0] / c.shape[1])))[:300]
        tile = np.full((330, 360, 3), 255, np.uint8)
        tile[:c.shape[0]] = c
        cv2.putText(tile, f"{r.alliance[0]} f{r.frame} ({r.bx:.0f},{r.by:.0f})", (4, 322),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1)
        tiles.append(tile)
    paths = []
    for k in range(0, len(tiles), per_img):
        ts = tiles[k:k + per_img]
        while len(ts) % 4:
            ts.append(np.full_like(tiles[0], 255))
        rows = [np.hstack(ts[i:i + 4]) for i in range(0, len(ts), 4)]
        p = wd / f"reads_{k // per_img:02d}.jpg"
        cv2.imwrite(str(p), np.vstack(rows))
        paths.append(p)
    print(f"{len(tiles)} crops -> {len(paths)} sheets in {wd}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", default="qm31")
    ap.add_argument("--crops", action="store_true")
    a = ap.parse_args()
    if a.crops:
        crops_for_reading(a.match)
