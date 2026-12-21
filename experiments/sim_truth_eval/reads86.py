"""The bumper reader on the simulated matches against truth (experiment 86, 21 Dec 2026).

    python reads86.py [--run NAME] [sim key ...]
        -> tables[/NAME]/reads_by_robot.csv, reads_crops.csv.gz, reads_summary.json

- Reads (auto_reads.json: the confident reads the tracker uses, field camera and end views): the truth robot under a
  read is the one whose truth visible box overlaps the read's field box best (IoU >= 0.3, any alliance). Right when
  the read team is that robot's team; "on no robot" when no truth box reaches IoU 0.3. A read is a field-camera read
  when the same frame and box is in auto_read_scores.csv at the read margin, else an end-view read.
- Every scored crop (auto_read_scores.csv, whatever its margin): the same pairing at IoU >= 0.5; then how often the
  top answer is the truth team, by margin band, by how hidden the robot is, and by layout. This is the reader's own
  accuracy and how well its margin tells right from wrong.
- Per robot: right and wrong reads, the time of the first right read, the longest stretch without a right read.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

import lib86 as L
import score86 as S86

MARGIN_BANDS = [(-1e9, 2, "under 2"), (2, 5, "2-5"), (5, 10, "5-10"), (10, 20, "10-20"), (20, 1e9, "20 and over")]


def under(R, f, box, min_iou):
    tb = np.stack([R[s]["bv"][f] for s in L.SLOTS])
    I = S86.iou_matrix(np.array([box], float), tb)[0]
    j = int(I.argmax())
    return (L.SLOTS[j], float(I[j])) if I[j] >= min_iou else (None, float(I[j]))


def one(m, od):
    pt, sc, R, E, ev, cam, nh = S86.load_truth(m)
    doc = L.jload(od / "auto_reads.json")
    scp = od / "auto_read_scores.csv"
    S = pd.read_csv(scp) if scp.exists() else pd.DataFrame(columns=["frame", "x0", "y0", "x1", "y1", "margin", "pred"])
    S = S[(S.frame >= 0) & (S.frame < E)].reset_index(drop=True)
    rm = float((doc.get("settings") or {}).get("field_read_margin", (doc.get("settings") or {}).get("read_margin", 10)))
    field_keys = {(int(r.frame), round(float(r.x0), 1), round(float(r.y0), 1)) for r in S[S.margin >= rm].itertuples()}
    rr = []
    for r in doc.get("reads", []):
        f = int(r["frame"])
        if not (0 <= f < E) or not r.get("box"):
            continue
        s, iou = under(R, f, r["box"], 0.3)
        src = "field" if (f, round(float(r["box"][0]), 1), round(float(r["box"][1]), 1)) in field_keys else "end view"
        rr.append({"match": m, "frame": f, "source": src, "team": int(r["team"]), "margin": float(r["margin"]),
                   "truth_slot": s or "", "truth_team": R[s]["team"] if s else -1,
                   "outcome": "on no robot" if s is None else ("right" if R[s]["team"] == int(r["team"]) else "wrong"),
                   "vis_band": R[s]["vis_band"][f] if s else ""})
    RR = pd.DataFrame(rr)
    cr = []
    for r in S.itertuples():
        f = int(r.frame)
        s, iou = under(R, f, [r.x0, r.y0, r.x1, r.y1], 0.5)
        if s is None:
            continue
        cr.append({"match": m, "frame": f, "truth_slot": s, "truth_team": R[s]["team"], "pred": int(r.pred), "margin": float(r.margin),
                   "right": int(r.pred) == R[s]["team"], "vis_band": R[s]["vis_band"][f], "vis_frac": float(R[s]["vis_frac"][f]),
                   "box_w": float(r.x1 - r.x0)})
    CR = pd.DataFrame(cr)
    per = []
    for s in L.SLOTS:
        g = RR[RR.truth_slot == s] if len(RR) else RR
        right = g[g.outcome == "right"] if len(g) else g
        fr = np.sort(right.frame.to_numpy()) if len(right) else np.array([], int)
        gaps = np.diff(np.r_[0, fr, E]) if len(fr) else np.array([E])
        per.append({"match": m, "event": L.MATCHES[m][1], "layout": L.MATCHES[m][2], "slot": s, "team": R[s]["team"],
                    "right_reads": int(len(right)), "right_field": int((right.source == "field").sum()) if len(right) else 0,
                    "right_end_view": int((right.source == "end view").sum()) if len(right) else 0,
                    "wrong_reads_on_this_robot": int((g.outcome == "wrong").sum()) if len(g) else 0,
                    "first_right_read_s": round(float(fr[0]) / 30, 1) if len(fr) else None,
                    "longest_stretch_without_a_right_read_s": round(float(gaps.max()) / 30, 1),
                    "crops_scored": int((CR.truth_slot == s).sum()) if len(CR) else 0})
    return RR, CR, pd.DataFrame(per), {"match": m, "reads_in_match": len(RR), "crops_scored": len(S), "model": doc.get("model"),
                                       "settings": doc.get("settings"), "end_view": {k: doc.get(k) for k in doc if "end" in k.lower()}}


def main():
    args = sys.argv[1:]
    run = None
    if "--run" in args:
        i = args.index("--run"); run = args[i + 1]; del args[i:i + 2]
    out_root = L.OUT if run is None else L.X / "runs" / run / "out"
    tdir = L.TABLES if run is None else L.TABLES / run
    A, B, C, infos = [], [], [], []
    for m in L.matches(args):
        if not (out_root / m / "auto_reads.json").exists():
            print(m, "no auto_reads.json: skipped"); continue
        RR, CR, per, info = one(m, out_root / m)
        A.append(RR); B.append(CR); C.append(per); infos.append(info)
        print(m, "reads", len(RR), RR.outcome.value_counts().to_dict() if len(RR) else {}, flush=True)
    RR, CR, per = pd.concat(A, ignore_index=True), pd.concat(B, ignore_index=True), pd.concat(C, ignore_index=True)
    CR.to_csv(tdir / "reads_crops.csv.gz", index=False)
    per.to_csv(tdir / "reads_by_robot.csv", index=False)
    RR.to_csv(tdir / "reads_used.csv.gz", index=False)
    RR["layout"] = RR.match.map(lambda m: L.MATCHES[m][2]); CR["layout"] = CR.match.map(lambda m: L.MATCHES[m][2])

    def oc(g):
        n = len(g)
        return {"reads": n, "right": int((g.outcome == "right").sum()), "wrong": int((g.outcome == "wrong").sum()),
                "on_no_robot": int((g.outcome == "on no robot").sum()),
                "wrong_share_of_reads_on_a_robot": round(float((g.outcome == "wrong").sum() / max(1, (g.outcome != "on no robot").sum())), 5)}

    def acc(g):
        return {"crops": int(len(g)), "top_answer_right": round(float(g.right.mean()), 4) if len(g) else None}
    S = {"per_match": infos, "reads_used_by_the_tracker": oc(RR),
         "by_source": {k: oc(g) for k, g in RR.groupby("source")}, "by_layout": {k: oc(g) for k, g in RR.groupby("layout")},
         "by_match": {k: oc(g) for k, g in RR.groupby("match")},
         "by_margin": {name: oc(RR[(RR.margin >= lo) & (RR.margin < hi)]) for lo, hi, name in MARGIN_BANDS[3:]},
         "wrong_reads_by_visibility": RR[RR.outcome == "wrong"].vis_band.value_counts().to_dict(),
         "all_scored_crops": acc(CR),
         "crops_by_margin": {name: acc(CR[(CR.margin >= lo) & (CR.margin < hi)]) for lo, hi, name in MARGIN_BANDS},
         "crops_by_visibility": {k: {**acc(g), "confident_share": round(float((g.margin >= 10).mean()), 4)} for k, g in CR.groupby("vis_band")},
         "crops_by_layout": {k: {**acc(g), "confident_share": round(float((g.margin >= 10).mean()), 4)} for k, g in CR.groupby("layout")},
         "crops_confident_share": round(float((CR.margin >= 10).mean()), 4),
         "robots": {"n": int(len(per)), "with_a_right_read": int((per.right_reads > 0).sum()),
                    "never_read_right": per[per.right_reads == 0][["match", "slot", "team"]].to_dict("records"),
                    "median_right_reads": float(per.right_reads.median()), "median_first_right_read_s": float(per.first_right_read_s.median()),
                    "worst_first_right_read_s": float(per.first_right_read_s.max()),
                    "median_longest_stretch_without_s": float(per.longest_stretch_without_a_right_read_s.median()),
                    "robots_with_a_wrong_read_on_them": int((per.wrong_reads_on_this_robot > 0).sum())}}
    (tdir / "reads_summary.json").write_text(json.dumps(S, indent=1, default=str))
    print(json.dumps({k: v for k, v in S.items() if k != "per_match"}, indent=1, default=str))


if __name__ == "__main__":
    main()
