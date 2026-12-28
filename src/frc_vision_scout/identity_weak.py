"""Weak bumper reads that agree (FRC_IDENTITY_WEAK; experiment 111, 24 Dec 2026; on in `batch run` and the single-match command, 0 = off).

A crop is a read when its team leads by 10. A number that comes first in crop after crop, never by 10, is worth more than
one crop says. Before the final tracker pass, a piece of track (the tracker's pass without names, matcher/track_noreads, cut at its
risky joins as the name grades cut) on which nothing was read gets the team that at least VOICES blocks of BLOCK_S seconds
name, when they are SHARE or more of all blocks with a voice. A block has one voice per camera, however many crops it has:
the one team its crops with a margin of LO or more name, or none when they name two, which counts against both. The voices'
places in the picture must be FAR_PX apart (a number on a shirt stays where it is) or come from two cameras, and no other
robot of the alliance may have a read of that team, or as many voices for it, at the same time.

One crop per voice then becomes a read. In the score files `margin` stays the crop's own gap and the column `counts_as` says what later steps take it for
(the read margin, so nobody counts it once more as a weak vote); every step reads those files through effective(). Files made before 26 Dec 2026 have
the read margin in `margin` and the crop's own gap in `was`. In auto_reads.json it has "source": "weak" and "was", its piece's frames, and "clean": 1
when no voice on the piece spoke for anything else. The photo store takes pictures beside clean ones only (identity_library.photos_from_reads), and whether another event's photos of a team
count is not decided by weak reads (identity_combine.numbers_against_photos).

It needs only files of a finished reading: apply() runs at the start of the track stage, because the reading may come before the tracker's pass
without names (season_queue). It can run again: it first takes back what it did. By hand, for matches read earlier:
    python -m frc_vision_scout.identity_weak --match 2026mrcmp_qm3,2026mrcmp_qm4 [--dry | --photos]

FRC_IDENTITY_WEAK = 1 (the rule RULE) or block_s:voices:share:lo. 2:3:0.8:3 names more and makes more mistakes (docs/identity.md).

Lone reads (FRC_IDENTITY_LONE, 26 Dec 2026; on in `batch run` and the single-match command with the small reader): a piece may hang on one read by chance. A team's only read on a piece, with a
gap under LONE_MAX, does not count when the gaps of another team's crops on the piece add up to more. It is taken out of auto_reads.json (kept there under
"lone") and gets a counts_as just under the read margin. 1 = LONE_MAX, or another gap.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

RULE = "2:3:0.8:4"          # BLOCK_S:VOICES:SHARE:LO
FAR_PX = 80.0
SOURCE = "weak"
LONE_MAX = 15.0
COUNTS = "counts_as"


def effective(sc: pd.DataFrame | None) -> pd.DataFrame | None:
    """A score file as the steps after the reading use it: margin = what the crop counts as. The files keep the crop's own gap."""
    if sc is None or COUNTS not in sc:
        return sc
    return sc.assign(margin=sc[COUNTS].fillna(sc.margin)).drop(columns=COUNTS)


def replace(p: Path, write) -> None:
    """write(path) to a file beside p, which then takes p's place: a run stopped here leaves the old file or the new one, never half of one."""
    tmp = p.with_name(f".tmp{os.getpid()}-{p.name}")
    try:
        write(tmp)
        os.replace(tmp, p)
    finally:
        tmp.unlink(missing_ok=True)


def _own(sc: pd.DataFrame | None) -> pd.DataFrame | None:
    """A score file as the reader wrote it (also from the older form, with the own gap in `was`)."""
    if sc is None:
        return None
    if "was" in sc:
        sc = sc.assign(margin=sc.was).drop(columns="was")
    return sc.drop(columns=COUNTS, errors="ignore")


def lone_max(v) -> float:
    """0 = off, else the gap from which a lone read always counts."""
    v = str(v or "").strip().lower()
    if v in ("", "0", "off", "no", "false"):
        return 0.0
    if v in ("1", "on", "yes", "true"):
        return LONE_MAX
    try:
        x = float(v)
    except ValueError:
        x = -1.0
    if x <= 0:
        raise ValueError(f"FRC_IDENTITY_LONE must be 1 or a gap, not {v!r}")
    return x


def parse(v) -> str:
    """'' = off, else the rule as text."""
    v = str(v or "").strip().lower()
    if v in ("", "0", "off", "no", "false"):
        return ""
    v = RULE if v in ("1", "on", "yes", "true") else v
    try:
        block, voices, share, lo = (float(x) for x in v.split(":"))
        if not (block > 0 and voices >= 1 and 0.5 < share <= 1 and lo > 0):
            raise ValueError
    except ValueError:
        raise ValueError(f"FRC_IDENTITY_WEAK must be 1 or block_s:voices:share:lo, not {v!r}") from None
    return v


def voices(F: pd.DataFrame, block: int, lo: float, clear: float) -> pd.DataFrame:
    """One row per piece, camera and block with crops of margin lo..clear: team (-1: they name two), place and row of the best
    crop. F: slot, seg, cam, frame, pred, margin, u, v; its index names the crop."""
    q = F[(F.margin >= lo) & (F.margin < clear)]
    cols = ["slot", "seg", "cam", "blk"]
    if not len(q):
        return pd.DataFrame(columns=cols + ["team", "u", "v", "row"])
    q = q.assign(blk=q.frame // block, row=q.index).sort_values("margin", ascending=False, kind="stable")
    V = q.groupby(cols, sort=False).agg(team=("pred", "first"), n=("pred", "nunique"), u=("u", "first"), v=("v", "first"),
                                        row=("row", "first")).reset_index()
    V.loc[V.n > 1, "team"] = -1
    return V.drop(columns="n")


def name_pieces(V: pd.DataFrame, reads: dict, span: dict, need: int, share: float) -> dict:
    """(slot, seg) -> team by the rule `together`. reads: (slot, seg) -> teams read there; span: its first and last frame."""
    count = {k: g.team.value_counts().to_dict() for k, g in V.groupby(["slot", "seg"])}
    out = {}
    for k, g in V.groupby(["slot", "seg"]):
        c = {int(t): n for t, n in count[k].items() if t >= 0}
        if k in reads or not c:
            continue
        t = max(c, key=c.get)
        if c[t] < need or c[t] < share * len(g):
            continue
        h = g[g.team == t]
        if h.cam.nunique() < 2 and np.hypot(np.ptp(h.u.to_numpy(float)), np.ptp(h.v.to_numpy(float))) < FAR_PX:
            continue
        a, b = span[k]
        if any(o[0] != k[0] and o[0][0] == k[0][0] and span[o][0] <= b and a <= span[o][1]
               and (t in reads.get(o, ()) or count.get(o, {}).get(t, 0) >= c[t]) for o in {*count, *reads}):
            continue
        out[k] = t
    return out


def _pieces(T: pd.DataFrame, joins: dict) -> pd.DataFrame:
    """The pieces of a pass (identity_certainty.segments), risky joins only, as identity_certainty.load_inputs."""
    from .identity_certainty import segments

    J = {s: [x for x in js if x[0] not in {*joins.get("held", {}).get(s, ()), *joins.get("smooth", {}).get(s, ())}]
         for s, js in joins["slots"].items()}
    return segments(T[["frame", "slot", "team", "alliance", "x_m", "y_m", "u_px", "v_px", "status"]].copy(), J)


def _crops(match_id: str, sc: pd.DataFrame, E: pd.DataFrame | None, clear: float, end_clear: float):
    """Every scored crop with its piece of the pass without names: (T, M, A, span, at), or None without that pass. M: slot, seg (-1: none), near, cam,
    frame, pred, margin (one scale), u, v, doubt, k (its row in the file), end; A: the end views' crops with their robot."""
    from . import config as cfg, identity_endview as EV
    from .identity_match import pass_tracks_path
    from .stalls import frame_map

    tp = pass_tracks_path(match_id, "track_noreads")
    jp = tp.parent / "identity_joins.json"
    if not tp.exists() or not jp.exists():
        return None
    T = pd.read_csv(tp, low_memory=False)
    T = T[T.x_m.notna() & (T.status != "absent")]
    G = _pieces(T, json.loads(jp.read_text()))
    at = {(int(f), k): (int(g), bool(n)) for f, k, g, n in zip(G.frame, G.slot, G.seg, G.near)}
    span = {k: (int(g.min()), int(g.max())) for k, g in G.groupby(["slot", "seg"]).frame}
    t = T[T.status == "detected"]
    box = {(int(f), round(x), round(y)): k for f, x, y, k in zip(t.frame, t.x0, t.y0, t.slot)}
    slot = [next((box[q] for a in (0, 1, -1) for b in (0, 1, -1) if (q := (int(f), round(x) + a, round(y) + b)) in box), None)
            for f, x, y in zip(sc.frame, sc.x0, sc.y0)]     # the files have rounded boxes
    M = pd.DataFrame({"slot": slot, "cam": "field", "frame": sc.frame.to_numpy(int), "pred": sc.pred.to_numpy(int),
                      "margin": sc.margin.to_numpy(float), "u": (sc.x0 + sc.x1).to_numpy(float) / 2, "v": sc.y1.to_numpy(float),
                      "doubt": sc.doubt.to_numpy() if "doubt" in sc else 0, "k": sc.index})
    pose = cfg.work_dir(match_id, "identity") / "end_pose.json"
    A = None
    if E is not None and len(E) and pose.exists():
        A = EV.assign(E.drop(columns=["slot", "slot_team", "d1", "d2", "assign"], errors="ignore"), json.loads(pose.read_text()), T)
        ok = (A["assign"] == "ok").to_numpy() & ((E.left_out.isna() | (E.left_out == "")).to_numpy() if "left_out" in E else True)
        M = pd.concat([M, pd.DataFrame({"slot": np.where(ok, A.slot, None), "cam": E["view"].astype(str), "frame": E.frame.to_numpy(int),
                                        "pred": E.pred.to_numpy(int), "margin": E.margin.to_numpy(float) + clear - end_clear,
                                        "u": E.bx, "v": E.by, "doubt": E.doubt.to_numpy() if "doubt" in E else 0, "k": E.index})],
                      ignore_index=True)     # one scale of margins, should the two bars differ
    M["end"] = np.arange(len(M)) >= len(sc)
    where = [at.get((f, k), (-1, True)) if k is not None else (-1, True) for f, k in zip(M.frame, M.slot)]
    M["seg"], M["near"] = [a for a, _ in where], [b for _, b in where]
    M.loc[frame_map(match_id).dropped(M.frame), "seg"] = -1      # a broadcast stall: the tracks repeat the last box, so one moment would speak many times
    return T, M, A, span, at


def lone(M: pd.DataFrame, clear: float, top: float) -> pd.DataFrame:
    """The rows of M that are a team's only read on a piece, with a gap under top, while another team's gaps on the piece add up to more."""
    F, out = M[(M.seg >= 0) & (M.doubt != 1)], []
    for _, q in F.groupby(["slot", "seg"]):
        r = q[q.margin >= clear]
        if not len(r) or r.margin.min() >= top:
            continue
        S = q.groupby("pred").margin.sum()
        for t, g in r.groupby("pred"):
            if len(g) == 1 and g.margin.iloc[0] < top and S.drop(t).max() > S[t]:
                out.append(g.index[0])
    return M.loc[out]


def together(match_id: str, sc: pd.DataFrame, E: pd.DataFrame | None, weak: str, clear: float, end_clear: float, C=None):
    """The rule on a match's scored crops (auto_read_scores.csv, end_scored.csv.gz or None): (rows of the crops that became reads, new reads, what was
    done). C: _crops(), when it is there already."""
    from . import config as cfg, identity_endview as EV
    from .identity import reads_from_scores
    from .identity_certainty import attach_reads
    from .track import load_reads

    block, need, share, lo = (float(x) for x in weak.split(":"))
    C = C or _crops(match_id, sc, E, clear, end_clear)
    T, M, A, span, at = C
    F = M[(M.seg >= 0) & ~M.near & (M.doubt != 1)]
    reads: dict = {}
    q = F[F.margin >= clear]
    for f, k, g, tm in zip(q.frame, q.slot, q.seg, q.pred):
        reads.setdefault((k, g), set()).add(int(tm))
    hand = load_reads(match_id)       # numbers entered by hand are reads as well, also beside a partner
    for r in attach_reads(T, [{**r, "margin": 99.0} for r in hand]).itertuples() if hand else ():
        if (int(r.frame), r.slot) in at:
            reads.setdefault((r.slot, at[int(r.frame), r.slot][0]), set()).add(int(r.ev_team))
    V = voices(F, int(round(block * cfg.rule_fps(cfg.FPS))), lo, clear)
    named = name_pieces(V, reads, span, int(need), share)
    clean = {k: bool((g.team == named[k]).all()) for k, g in V.groupby(["slot", "seg"]) if k in named} if len(V) else {}
    V = V[[named.get((k, g)) == tm for k, g, tm in zip(V.slot, V.seg, V.team)]] if len(V) else V
    rows = M.loc[V.row.to_numpy(int)] if len(V) else M.iloc[:0]
    new, gave = [], []
    for end, D, bar in ((False, sc, clear), (True, A, end_clear)):
        for r in rows[rows.end == end].itertuples():
            x = D.loc[[r.k]].assign(margin=bar)
            got = EV.end_reads(x, T, bar) if end else reads_from_scores(x, bar)
            gave += [r.Index] if got else []
            for y in got:
                new.append({**y, "source": SOURCE, "was": round(float(D.margin[r.k]), 2), "piece": list(span[r.slot, r.seg]),
                            **({"clean": 1} if clean[r.slot, r.seg] else {})})
    return rows.loc[gave], new, {"rule": weak, "pieces": [[k, int(g), *span[k, g], int(tm), int(clean[k, g])] for (k, g), tm in sorted(named.items())]}


def apply(match_id: str, weak: str | None = None, dry: bool = False, lone_top: float | None = None) -> dict:
    """Both rules on the files of a match's reading; weak, lone_top: None = FRC_IDENTITY_WEAK, FRC_IDENTITY_LONE. What an earlier call did is taken back
    first. Writes auto_reads.json, auto_read_scores.csv and end_scored.csv.gz when something changes; dry: nothing."""
    from .config import out_dir, work_dir
    from .identity import DEFAULTS, READS_FILE, SCORES_FILE

    weak = parse(os.environ.get("FRC_IDENTITY_WEAK")) if weak is None else parse(weak)
    top = lone_max(os.environ.get("FRC_IDENTITY_LONE")) if lone_top is None else lone_top
    od, ep = out_dir(match_id), work_dir(match_id, "identity") / "end_scored.csv.gz"
    if not (od / READS_FILE).exists() or not (od / SCORES_FILE).exists():
        return {"skipped": "the match has not been read"}
    doc = json.loads((od / READS_FILE).read_text())
    before = "weak" in doc or "lone" in doc or any(COUNTS in pd.read_csv(p, nrows=0) for p in (od / SCORES_FILE, ep) if p.exists())      # or stopped between two files
    if not weak and not top and not before:
        return {}
    sc, E = pd.read_csv(od / SCORES_FILE), pd.read_csv(ep) if ep.exists() else None
    if before:
        doc["reads"] = [r for r in doc["reads"] if r.get("source") != SOURCE]
        for i, r in (doc.pop("lone", None) or {}).get("reads", []):      # back to their places
            doc["reads"].insert(i, r)
        doc.pop("weak", None)
        sc, E = _own(sc), _own(E)
    log: dict = {}
    if (weak or top) and len(sc):
        st = doc.get("settings") or {}
        bar = float(st.get("field_read_margin", st.get("read_margin", DEFAULTS["read_margin"])))
        end_bar = float(st.get("end_read_margin", bar))
        C = _crops(match_id, sc, E, bar, end_bar)
        if C is None:
            log = {"skipped": "no tracker pass without names (combined naming makes it)"}
        else:
            count: dict = {}      # (end view, row) -> what it counts as
            M = C[1]
            off = lone(M, bar, top) if top else M.iloc[:0]
            gone = []
            for r in off.itertuples():
                D, b = (E, end_bar) if r.end else (sc, bar)
                x = D.loc[r.k]
                v = str(x["view"]) if r.end else None      # files from before 27 Dec 2026 have no "view" on the alliance and side views' reads
                hit = [i for i, y in enumerate(doc["reads"]) if int(y["frame"]) == int(x.frame) and int(y["team"]) == int(x.pred)
                       and abs(float(y["margin"]) - float(x.margin)) < 0.02 and y.get("view", v) == v]
                if len(hit) == 1:
                    gone.append(hit[0])
                    count[bool(r.end), r.k] = b - 0.01
                    M.loc[r.Index, "margin"] = min(M.margin[r.Index], bar - 0.01)      # a weak voice from here on
            if gone:
                doc["lone"] = {"under": top, "reads": [[i, doc["reads"][i]] for i in sorted(gone)]}
                doc["reads"] = [r for i, r in enumerate(doc["reads"]) if i not in set(gone)]
            log = {"lone": len(gone)} if top else {}
            if weak:
                rows, new, done = together(match_id, sc, E, weak, bar, end_bar, C)
                if new:
                    count.update({(bool(e), k): end_bar if e else bar for e, k in zip(rows.end, rows.k)})
                    doc["weak"] = done
                    doc["reads"] = doc["reads"] + new
                log = {**log, **done, "reads": len(new)}
            if count:
                sc = sc.assign(**{COUNTS: pd.Series({k: v for (e, k), v in count.items() if not e}, dtype=float)})
                E = E.assign(**{COUNTS: pd.Series({k: v for (e, k), v in count.items() if e}, dtype=float)}) if E is not None else None
    if (before or "weak" in doc or "lone" in doc) and not dry:
        doc["n_reads"] = len(doc["reads"])
        doc["reads_per_team"] = {str(t): sum(int(r["team"]) == int(t) for r in doc["reads"]) for al in ("red", "blue") for t in doc["teams"][al]}
        doc["reads"] = doc.pop("reads")      # last in the file, as before
        replace(od / SCORES_FILE, lambda p: sc.to_csv(p, index=False))
        if E is not None:
            replace(ep, lambda p: E.to_csv(p, index=False))
        replace(od / READS_FILE, lambda p: p.write_text(json.dumps(doc, indent=1)))
    return log


def before_track(match_id: str) -> None:
    """The start of the track stage (batch and single match): apply(), one line of what it did."""
    from . import config as cfg
    from .identity import enabled

    if not enabled():
        return
    cfg.use_match(match_id)      # the tracker does it only after this; the blocks of seconds need the match's own rate
    log = apply(match_id)
    if log.get("lone"):
        print(f"[lone reads] {match_id}: {log['lone']} reads do not count, another team's crops on the piece add up to more", flush=True)
    if log.get("reads"):
        print(f"[weak reads] {match_id}: {len(log['pieces'])} pieces named by crops that agree, {log['reads']} reads", flush=True)
    elif log.get("skipped"):
        print(f"[weak reads] {match_id}: not used, {log['skipped']}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match", required=True, help="match id, or several separated by commas")
    ap.add_argument("--rule", default=None, help="1, block_s:voices:share:lo, or 0 = take it back (default: FRC_IDENTITY_WEAK, else 1)")
    ap.add_argument("--dry", action="store_true", help="print what it would name, write nothing")
    ap.add_argument("--photos", action="store_true", help="also put photos beside these reads into the event's store, for teams the match has none of")
    a = ap.parse_args()
    from . import config as cfg

    for m in a.match.split(","):
        cfg.use_match(m)
        log = apply(m, a.rule or os.environ.get("FRC_IDENTITY_WEAK") or "1", a.dry)
        print(m, log.get("skipped") or f"{log.get('reads', 0)} reads on {len(log.get('pieces', []))} pieces", flush=True)
        for k, _, f0, f1, tm, clean in log.get("pieces", []):
            print(f"  {k} frames {f0} to {f1}: {tm}" + ("" if clean else " (another number was named there too)"), flush=True)
        if a.photos and not a.dry:
            from .identity_library import Store, add_weak_photos
            from .identity_match import matcher_path

            p = matcher_path(m, "decision.json")      # the store of the model that decided the match
            model = ((json.loads(p.read_text()) if p.exists() else {}).get("library") or {}).get("model_id")
            print(f"  photos: {add_weak_photos(m, Store(m.split('_')[0], model)) if model else 'skipped, the matcher did not decide this match'}", flush=True)


if __name__ == "__main__":
    main()
