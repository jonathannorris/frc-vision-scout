"""Boxes with the wrong alliance colour (26 Dec 2026).

    python -m frc_vision_scout.box_colours --match 2026micmp1_qm54,2026micmp1_qm61 [--dry | --undo]

The detector names a colour with every box, and only a robot of that colour can own it. Bumpers that are almost black (67 at the Michigan DTE
division, in blue) come out red for half a match: nobody owns the box, and the robot is missing. This step finds such boxes in what the match already
has, without a new detection and without a graphics card. The reader scored every crop against all six numbers of the match (window_scores.npz), but
took only the three of the box's colour for the answer.

A piece of the detector (tracklet, linked without regard to colour) counts as the other colour when no number of its own colour was read on it and
  number  a number of the other alliance was read on it, the same one by the rest of its crops, all crops together speak for the other side, and either
          it was read twice or three more robots of the box's colour are in sight. The other alliance must be a robot short all the while, and where the
          detector is certain of its colour some of the piece must show three more: with small numbers in a poor picture the reader names a robot of
          the wrong alliance twice now and then (Texas, Apollo division: 4 of 6 pieces before this condition); or
  full    all three robots of the box's colour are in sight elsewhere, the other alliance is a robot short, and the crops, if they say anything, say the
          number that `number` found in this match. In sight: each with its own number read on its piece; or in the match's tracks, but then the crops
          must say the number. (With the tracks alone 6 of 73 pieces were red robots behind a referee, with a box on either side of them.)
Either way round, red for blue and blue for red.

Off-season matches (offseason.py) run this step by themselves at the end of the reading, with two more rules: `worn`, a team whose number is read on boxes
of the other colour all match long wears that colour; and `start`, the robot that stands in the one alliance's line-up in the other one's colour.

A look at the pictures is part of the step. What it finds wrong goes into data/out/<match>/box_colours_not.json (frame ranges as --dry prints them) and is
left alone. Seen at the Michigan Aptiv division: another robot's number in the crop of a robot standing beside it (4 of 102 pieces looked at).

Files: data/out/<match>/box_colours.json (the pieces with their evidence, and the rows of detections.csv with the colour that counts). detections.csv
stays as the detector wrote it; detect.load_detections gives the colours that count, and ignores the file when detections.csv is another one. The rows
of auto_read_scores.csv and auto_reads.json on such boxes are answered again from the stored scores. After that the tracker's passes, the matcher's
pictures and the names have to be made again (batch run from the stage track_noreads on). A second call starts from the raw colours and changes nothing.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

FILE = "box_colours.json"
REFUSED = "box_colours_not.json"      # {"refused": [[first frame, last frame], ...], "checked_by": ..., "note": ...}: pieces a look at the pictures refused
SURE = 0.5            # a box this confident is a robot in sight
READ = 10.0           # gap (nats) between the best number of one side and the best of the other: a number was read
VOICE = 4.0           # from this gap a crop has a say in which number it is
OWN_MAX = 4.0         # no crop may speak for the box's own colour more than this
SUM_MIN = 20.0        # all crops of the piece together, for the other side
AGREE = 0.8           # of the crops with a say: the same number
FULL_ONE = 0.3        # one read is enough when three more of the box's colour are in sight this share of the piece
SHORT = 0.9           # `number`: the other side has at most two boxes in sight this share of the piece, else the number was misread
CLEAR, CLEAR_THREE = 0.97, 0.2      # the detector this certain of its colour: then three more of the colour must be in sight at least this share
FULL_SHARE, FULL_SHORT, FULL_MIN = 0.6, 0.8, 15      # rule `full`: share of the frames; other side short; sure boxes


def other(al: str) -> str:
    return "blue" if al == "red" else "red"


def pieces(d: pd.DataFrame, tracks: list, crops: pd.DataFrame, teams: dict) -> pd.DataFrame:
    """One row per tracklet with its evidence. d: the tracker's prepared detections (raw colours); crops: frame, x0, y0 and s<team> for all six."""
    of = np.full(len(d), -1)
    for k, t in enumerate(tracks):
        of[t["dets"]] = k
    at = {(int(f), round(x), round(y)): i for i, (f, x, y) in enumerate(zip(d.frame, d.x0, d.y0))}
    near = [(a, b) for a in (0, 1, -1) for b in (0, 1, -1)]
    where = np.array([next((of[at[q]] for a, b in near if (q := (int(f), round(x) + a, round(y) + b)) in at), -1)
                      for f, x, y in zip(crops.frame, crops.x0, crops.y0)], int)
    S = {al: crops[[f"s{t}" for t in teams[al]]].to_numpy(float) for al in ("red", "blue")}
    lead = S["red"].max(1) - S["blue"].max(1) if len(crops) else np.zeros(0)
    best = {al: np.array(teams[al])[S[al].argmax(1)] if len(crops) else np.zeros(0, int) for al in S}
    fr, sure, pr, cf = d.frame.to_numpy(int), d.conf.to_numpy(float) >= SURE, d.p_red.to_numpy(float), d.conf.to_numpy(float)
    rows = []
    for k, t in enumerate(tracks):
        i = np.asarray(t["dets"])
        al = "red" if np.average(pr[i], weights=np.maximum(cf[i], 1e-6)) > 0.5 else "blue"
        c = np.flatnonzero(where == k)
        v = lead[c] * (1 if al == "red" else -1)          # for the box's own colour
        say = best[other(al)][c][v <= -VOICE]
        num = int(pd.Series(say).mode().iloc[0]) if len(say) else 0
        own = best[al][c][v >= READ]
        rows.append({"piece": k, "alliance": al, "frames": np.unique(fr[i[sure[i]]]), "sure": int(sure[i].sum()), "f0": int(fr[i].min()),
                     "f1": int(fr[i].max()), "crops": len(c), "read_own": int((v >= READ).sum()), "read_other": int((v <= -READ).sum()), "when": crops.frame.to_numpy(int)[c][v <= -READ],
                     "own": int(pd.Series(own).mode().iloc[0]) if len(own) else 0, "sum": round(float(v.sum()), 1),
                     "sure_of_it": round(float(np.average(pr[i] if al == "red" else 1 - pr[i], weights=np.maximum(cf[i], 1e-6))), 3),
                     "top": round(float(v.max()), 1) if len(v) else 0.0, "number": num, "agree": float((say == num).mean()) if len(say) else 0.0})
    return pd.DataFrame(rows)


def _count(P: pd.DataFrame, n: int) -> dict:
    """{alliance: sure boxes per frame}"""
    out = {al: np.zeros(n, int) for al in ("red", "blue")}
    for r in P.itertuples():
        out[r.alliance][r.frames] += 1
    return out


def elsewhere(d: pd.DataFrame, tracks: list, T: pd.DataFrame | None) -> np.ndarray:
    """Per tracklet: share of its sure frames in which the match's tracks (tracks.csv) see all three robots of its colour, none of them on a box that
    touches this one (a robot behind a referee often has two boxes)."""
    out = np.zeros(len(tracks))
    if T is None or not len(T):
        return out
    s = T[(T.status == "detected") & T.x0.notna()]
    at: dict = {}
    for f, a, *b in zip(s.frame, s.alliance, s.x0, s.y0, s.x1, s.y1):
        at.setdefault((int(f), a), []).append(b)
    fr, B, cf, pr = d.frame.to_numpy(int), d[["x0", "y0", "x1", "y1"]].to_numpy(float), d.conf.to_numpy(float), d.p_red.to_numpy(float)
    for k, t in enumerate(tracks):
        i = np.asarray(t["dets"])
        al = "red" if np.average(pr[i], weights=np.maximum(cf[i], 1e-6)) > 0.5 else "blue"
        i = i[cf[i] >= SURE]
        n = sum(len(q) == 3 and all(min(b[2], B[j, 2]) <= max(b[0], B[j, 0]) or min(b[3], B[j, 3]) <= max(b[1], B[j, 1]) for b in q)
                for j in i for q in (at.get((fr[j], al), []),))
        out[k] = n / len(i) if len(i) else 0.0
    return out


def decide(P: pd.DataFrame, loose: dict | None = None) -> pd.DataFrame:
    """The pieces that count as the other colour, with `why` (number or full) and `three` (share of their frames with three more of the box's colour).
    P.away: elsewhere(). loose: an off-season match's teams; then the rules offseason.worn, at_start and same_robot count as well (`why` worn, start, same robot)."""
    n = int(max((r.max() for r in P.frames if len(r)), default=0)) + 1
    Q = P[(P.read_own == 0) & (P.sure > 0)].copy()
    N = _count(P, n)
    Q["three"] = [round(float((N[r.alliance][r.frames] >= 4).mean()), 2) for r in Q.itertuples()]
    Q["short"] = [float((N[other(r.alliance)][r.frames] <= 2).mean()) for r in Q.itertuples()]
    num = Q[(Q.read_other >= 1) & (Q["sum"] <= -SUM_MIN) & (Q.top < OWN_MAX) & (Q.agree >= AGREE)
            & ((Q.read_other >= 2) | (Q.three >= FULL_ONE)) & (Q.short >= SHORT) & ((Q.sure_of_it < CLEAR) | (Q.three >= CLEAR_THREE))].assign(why="number")
    if loose is not None:
        from .offseason import at_start, elsewhere_too, same_robot, settle, worn

        A = P[P.sure > 0].copy()
        A["three"] = [round(float((N[r.alliance][r.frames] >= 4).mean()), 2) for r in A.itertuples()]
        A["short"] = [float((N[other(r.alliance)][r.frames] <= 2).mean()) for r in A.itertuples()]
        num = num[np.array([not elsewhere_too(P, i, t) for i, t in zip(num.index, num.number)], bool)]
        num = pd.concat([worn(A, loose, loose["fps"]).assign(why="worn"), at_start(A, loose["fps"]).assign(why="start"), num])      # worn and start say more: same_robot goes by them
        num = num[~num.index.duplicated()]
        num = num.loc[settle(P, P.alliance, num.index)]
        if "ends" in A:
            num = pd.concat([num, A.loc[same_robot(A, num, loose["fps"])].assign(why="same robot")])
    now = P.copy()
    now.loc[num.index, "alliance"] = [other(a) for a in num.alliance]
    N = _count(now, n)
    known = {al: {} for al in ("red", "blue")}            # {alliance: {team: frames in sight with that number read on the piece}}
    for r in P[P.read_own > 0].itertuples():
        known[r.alliance].setdefault(r.own, np.zeros(n, bool))[r.frames] = True
    proven = {al: sum((x.astype(int) for x in q.values()), np.zeros(n, int)) for al, q in known.items()}
    found = {al: set(num.number[num.alliance == al]) for al in ("red", "blue")}      # numbers seen under this wrong colour (0: a robot without one)
    keep = []
    for r in Q.drop(num.index, errors="ignore").itertuples():
        if r.sure < FULL_MIN or not found[r.alliance] or r.top >= OWN_MAX or r.sum > 0 or (r.number and r.number not in found[r.alliance]):
            continue
        if max((proven[r.alliance][r.frames] >= 3).mean(), r.away if r.number else 0) >= FULL_SHARE and (N[other(r.alliance)][r.frames] <= 2).mean() >= FULL_SHORT:
            keep.append(r.Index)
    G = pd.concat([num, Q.loc[keep].assign(why="full")])
    if loose is not None and keep and "ends" in P:      # what goes on where one of those ends
        G = pd.concat([G, A.loc[same_robot(A, G, loose["fps"])].assign(why="same robot")])
    return G.sort_values("f0")


def refuse(G: pd.DataFrame, od: Path) -> pd.DataFrame:
    """Without the pieces the look refused. A frame range that names no piece is an error: the pieces are others then, and need a new look."""
    p = od / REFUSED
    no = {tuple(x) for x in json.loads(p.read_text())["refused"]} if p.exists() else set()
    hit = [(int(a), int(b)) in no for a, b in zip(G.f0, G.f1)]
    if len(set(zip(G.f0[hit], G.f1[hit]))) != len(no):
        raise SystemExit(f"{p}: {len(no)} pieces refused, {sum(hit)} of them found")
    return G[~np.array(hit, bool)]


def rows_of(raw: pd.DataFrame, d: pd.DataFrame, tracks: list, G: pd.DataFrame) -> dict:
    """{row of detections.csv: colour that counts}: the boxes of the pieces G, and the boxes of the same wrong colour the tracker merged into them."""
    want = {}
    for r in G.itertuples():
        for i in tracks[r.piece]["dets"]:
            want.setdefault(int(d.frame.iloc[i]), []).append((r.alliance, *d[["x0", "y0", "x1", "y1", "bx", "by"]].iloc[i].to_numpy(float)))
    out: dict = {}
    at = raw[raw.frame.isin(set(want))].groupby("frame").groups
    for f, L in want.items():
        g = raw.loc[at[f]] if f in at else raw.iloc[:0]
        B = g[["x0", "y0", "x1", "y1", "bx", "by"]].to_numpy(float)
        for al, *b in L:
            w = np.clip(np.minimum(B[:, 2], b[2]) - np.maximum(B[:, 0], b[0]), 0, None)
            h = np.clip(np.minimum(B[:, 3], b[3]) - np.maximum(B[:, 1], b[1]), 0, None)
            iou = w * h / np.maximum((B[:, 2] - B[:, 0]) * (B[:, 3] - B[:, 1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h, 1e-6)
            for j in np.flatnonzero((iou > 0.5) & (g.alliance == al).to_numpy()):
                out[int(g.index[j])] = other(al)
    return out


def correct(d: pd.DataFrame, od: Path) -> pd.DataFrame:
    """detections.csv as read, with the colours that count (nothing when there is no file for exactly these detections)."""
    p = od / FILE
    if not p.exists():
        return d
    doc = json.loads(p.read_text())
    if doc["detections_bytes"] != (od / "detections.csv").stat().st_size:
        return d
    d = d.copy()
    for al, rows in doc["rows"].items():
        d.loc[d.index.isin(rows), "alliance"] = al
    return d


def looks(od: Path, frame: np.ndarray, al: np.ndarray, cam: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """headings' looks (al: 1 = blue; xy: the box's point on the floor) with the colours that count."""
    if not (od / FILE).exists():
        return al
    from .headings import CAM_CODE, Z_POINT, Cam

    raw = pd.read_csv(od / "detections.csv")
    now = correct(raw, od)
    r = now[now.alliance != raw.alliance]
    if not len(r):
        return al
    P = Cam(json.loads((od / "calibration.json").read_text())["camera"]).to_plane(r[["bx", "by"]].to_numpy(float), Z_POINT).reshape(-1, 2)
    at: dict = {}
    for f, a, p in zip(r.frame, r.alliance, P):
        at.setdefault(int(f), []).append((int(a == "blue"), p))
    al = al.copy()
    for i in np.flatnonzero((cam == CAM_CODE["field"]) & np.isin(frame, list(at))):
        for a, p in at[int(frame[i])]:
            if np.hypot(*(p - xy[i])) < 0.02:
                al[i] = a
    return al


def _answers(match_id: str, crops: pd.DataFrame, od: Path, teams: dict) -> int:
    """auto_read_scores.csv and auto_reads.json with the crops on such boxes answered for the colour that counts; the other rows stay as they are."""
    from .identity import DEFAULTS, DOUBT_DARK, DOUBT_STRIP, READS_FILE, SCORES_FILE, mark_other_alliance, mark_unlikely, reads_from_scores
    from .identity_weak import apply as weak_reads, replace

    weak_reads(match_id, "0", lone_top=0.0)      # what the weak reads did to the files goes back first; the track stage does it again
    sc, doc = pd.read_csv(od / SCORES_FILE), json.loads((od / READS_FILE).read_text())
    at = {(int(r.frame), round(r.x0, 1), round(r.y0, 1)): r for r in crops.itertuples()}
    st = doc.get("settings") or {}
    bar, turned, out = float(st.get("field_read_margin", st.get("read_margin", DEFAULTS["read_margin"]))), [], sc.copy()
    same = []      # does the crop get the colour back that its strip was measured for?
    for i, r in enumerate(sc.itertuples()):
        c = at.get((int(r.frame), round(r.x0, 1), round(r.y0, 1)))
        if c is None or c.alliance == r.alliance:
            continue
        T = teams[c.alliance]
        s = np.array([getattr(c, f"s{t}") for t in T], float)
        o = np.argsort(-s)
        new = {"alliance": c.alliance, "pred": T[o[0]], "second": T[o[1]], "margin": round(float(s[o[0]] - s[o[1]]), 3),
               **{f"cand{k + 1}_score": round(float(s[k]), 3) for k in range(3)}}
        same.append(c.alliance == c.read_as)
        if "doubt" in sc:         # the bumper's colour is what was wrong: what was measured in the other one says nothing about this one
            new["doubt"] = int(same[-1] and r.strip < DOUBT_STRIP and r.dark >= DOUBT_DARK)
        for a, b in new.items():
            out.loc[out.index[i], a] = b
        turned.append(i)
    if turned:
        T = out.iloc[turned]
        if doc.get("floor") is not None:      # the stored scores are from before the floor
            T = mark_unlikely(T, teams, float(doc["floor"]))
            out.loc[T.index, ["margin", "unlikely"]] = T[["margin", "unlikely"]]
        if "other" in sc:      # only where the reading had it (small reader): the same check as for every other crop, now against the alliance the box had before
            T = mark_other_alliance(T.assign(strip=T.strip.where(same)) if "strip" in T else T, teams)
            out.loc[T.index, ["margin", "other"]] = T[["margin", "other"]]
        if "unlisted" in sc:      # an off-season match
            from .offseason import mark_unlisted

            T = mark_unlisted(T, teams)
            out.loc[T.index, ["margin", "unlisted"]] = T[["margin", "unlisted"]]
        gone = {(int(r.frame), round(r.x0, 1), round(r.y0, 1)) for r in T.itertuples()}
        reads = [r for r in doc["reads"] if r.get("source") != "automatic" or "view" in r or (int(r["frame"]), *r["box"][:2]) not in gone]
        reads += reads_from_scores(T, bar)
        doc["reads"] = sorted(reads, key=lambda r: ("view" in r, r["frame"]))
        doc["n_reads"] = len(doc["reads"])
        doc["reads_per_team"] = {str(t): sum(int(r["team"]) == t for r in doc["reads"]) for al in ("red", "blue") for t in teams[al]}
        replace(od / READS_FILE, lambda p: p.write_text(json.dumps(doc, indent=1)))      # first: the crops to answer are found by the scores, so a run stopped here does it again
        replace(od / SCORES_FILE, lambda p: out.to_csv(p, index=False))
    return len(turned)


def stored_crops(match_id: str) -> pd.DataFrame:
    """The reader's crops with their scores of all six numbers (identity.summarise on window_scores.npz); read_as: the colour the box had when it was read."""
    from .config import out_dir, work_dir
    from .identity import READS_FILE, summarise

    z = np.load(work_dir(match_id, "identity") / "window_scores.npz")
    short = ((json.loads((out_dir(match_id) / READS_FILE).read_text()).get("settings")) or {}).get("short", "")
    c = pd.DataFrame(z["box"], columns=["x0", "y0", "x1", "y1"]).assign(frame=z["frame"], alliance=z["alliance"], read_as=z["alliance"])
    six = [int(t) for t in z["teams"]]      # the order of the scores, whatever order the schedule has now
    out = summarise(c, z["scores"], list(zip(z["crop"].tolist(), z["window"].tolist())), {"red": six[:3], "blue": six[3:]}, short=short)
    if "free_crop" in z.files:      # an off-season match: the number each crop says by itself
        from .offseason import add_free, count_worn, worn_when_read

        out = count_worn(add_free(out, (z["free_crop"], z["free"], z["free_score"])), {"red": six[:3], "blue": six[3:]}, worn_when_read(match_id))
    return out


def apply(match_id: str, dry: bool = False, undo: bool = False) -> dict:
    """Find the pieces, write the file and the answers. {"pieces": [...], "boxes": n, "answers": n, "changed": did the file change}"""
    from . import config as cfg, offseason as OFF, track as TR
    from .config import out_dir, use_match, work_dir
    from .field import load_calibration
    from .identity import READS_FILE, match_teams
    from .identity_weak import replace
    from .overlay import load_summary
    from .stalls import frame_map

    use_match(match_id)
    od = out_dir(match_id)
    if not (work_dir(match_id, "identity") / "window_scores.npz").exists():
        return {"skipped": "no stored scores of the reader"}
    old = (od / FILE).read_text() if (od / FILE).exists() else None
    raw, teams = pd.read_csv(od / "detections.csv"), {al: [int(t) for t in x] for al, x in match_teams(match_id).items()}
    crops, G, turn, tracks = stored_crops(match_id), None, {}, []
    if not undo:
        ev, log = load_summary(match_id)["events"], {}
        d = TR.prepare_detections(match_id, int(ev["match_start"]), int(ev["match_end"]) - 1, load_calibration(match_id), log, fmap=frame_map(match_id), raw=raw)
        tracks = TR.split_at_events(TR.build_tracklets(d), d, log)
        tp = od / "tracks.csv"
        T = pd.read_csv(tp, usecols=["frame", "alliance", "status", "x0", "y0", "x1", "y1"]) if tp.exists() else None
        loose = cfg.offseason_match(match_id)
        say = OFF.evidence(crops, teams, json.loads((od / READS_FILE).read_text()).get("floor")) if loose else crops
        P = pieces(d, tracks, say, teams).assign(away=elsewhere(d, tracks, T))
        if loose:
            from .field import FIELD_LENGTH

            P["ends"] = OFF.ends(d, tracks)
            P["home"] = OFF.homes(d, tracks, int(ev["match_start"]), cfg.FPS, FIELD_LENGTH / 2)
        G = refuse(decide(P, {**teams, "fps": cfg.FPS} if loose else None), od)
        turn = rows_of(raw, d, tracks, G)
    found = [] if G is None else [
        {"frames": [r.f0, r.f1], "from": r.alliance, "to": other(r.alliance), "why": r.why, "number": r.number, "sure_boxes": r.sure, "crops": r.crops,
         "read": r.read_other, "sum": -r.sum, "three_more": r.three} for r in G.itertuples()]
    res = {"pieces": found, "boxes": len(turn)}
    if dry:
        return res
    if turn:
        doc = {"_doc": "Boxes whose alliance colour the detector got wrong (box_colours.py): rows of detections.csv by the colour that counts.",
               "detections_bytes": (od / "detections.csv").stat().st_size, "pieces": found,
               "rows": {al: sorted(i for i, a in turn.items() if a == al) for al in ("red", "blue") if al in turn.values()}}
        new = json.dumps(doc, indent=1)
        replace(od / FILE, lambda p: p.write_text(new))
    else:
        new = None
        (od / FILE).unlink(missing_ok=True)
    key = {(int(f), round(x, 1), round(y, 1)): a for f, x, y, a in correct(raw, od)[["frame", "x0", "y0", "alliance"]].itertuples(index=False)}
    crops["alliance"] = [key.get((int(r.frame), round(r.x0, 1), round(r.y0, 1)), r.alliance) for r in crops.itertuples()]
    return {**res, "answers": _answers(match_id, crops, od, teams), "changed": new != old}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match", required=True, help="match id, or several separated by commas")
    ap.add_argument("--dry", action="store_true", help="print, write nothing")
    ap.add_argument("--undo", action="store_true", help="back to the detector's colours")
    a = ap.parse_args()
    for m in a.match.split(","):
        r = apply(m, a.dry, a.undo)
        if r.get("skipped"):
            print(m, "skipped:", r["skipped"], flush=True)
            continue
        print(f"{m}: {len(r['pieces'])} pieces, {r['boxes']} boxes" + ("" if a.dry else f", {r['answers']} crops answered again"
              + (", CHANGED" if r["changed"] else "")), flush=True)
        for p in r["pieces"]:
            print(f"  frames {p['frames'][0]} to {p['frames'][1]}: {p['from']} -> {p['to']} ({p['why']}), number {p['number']}, {p['sure_boxes']} sure boxes, "
                  f"{p['crops']} crops, read {p['read']} times, sum {p['sum']:.0f}, three more {p['three_more']:.0%}", flush=True)


if __name__ == "__main__":
    main()
