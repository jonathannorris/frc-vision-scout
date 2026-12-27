"""Evaluate detections against the hand-marked set data/work/<match>/detect/eval_labels.json.

Labels were marked by eye on gridded crops (see detect_viz.py); boxes are +-10 px.
Flags per robot: ""/"occ"/"blur" scored; "noall" scored for recall but alliance not checked;
"hidden" excluded entirely (neither a miss nor allowed to make a detection a false positive).

Matching (per frame, Hungarian on bumper-point distance):
  a prediction matches a GT robot if its (bx,by) lies within max(0.6*GT width, 35 px) of the
  hand-marked bumper centre AND the alliance agrees (unless GT flag is "noall").
  Unmatched predictions are false positives unless they fall on a "hidden" GT robot.
Precision is reported both for all rows and for rows with conf >= --conf.

usage: python -m frc_vision_scout.detect_eval [--match qm31] [--csv path] [--conf 0.3] [-v] [--labels f.json]
       python -m frc_vision_scout.detect_eval --run yolo [--weights w.pt]   # detect eval frames only
       python -m frc_vision_scout.detect_eval --compare old.pt new.pt [--labels f.json] [--out cmp.json]
           runs every model on the eval frames in ONE pass over the video (same device, same
           thresholds) and reports, at conf >= 0.01 and >= 0.3: recall/precision, recall by near/far
           half and clear/occluded, alliance-class errors, off-field false positives (bumper point
           maps outside the tracker's field limits), bumper-point error, and a paired table of which
           labelled robots each model finds that the other misses.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from .config import out_dir, work_dir

NEAR_Y = 340  # bumper y >= NEAR_Y is the near half of the field (closer to camera)


def load_labels(match_id: str, name: str = "eval_labels.json") -> dict[int, list[dict]]:
    raw = json.loads((work_dir(match_id, "detect") / name).read_text())
    return {int(k): v for k, v in raw.items()}


def match_frame(gts: list[dict], preds: pd.DataFrame):
    """Return list of (gt_idx, pred_idx) matches, and set of pred idx that are ignorable."""
    P = preds[["bx", "by"]].to_numpy(float)
    G = np.array([[g["bx"], g["by"]] for g in gts], float).reshape(-1, 2)
    if len(P) == 0 or len(G) == 0:
        return [], set()
    D = np.linalg.norm(G[:, None] - P[None], axis=2)
    ok = np.zeros_like(D, bool)
    for i, g in enumerate(gts):
        rad = max(0.6 * (g["x1"] - g["x0"]), 35)
        if g["flag"] == "hidden":      # takes no detection from a visible robot; below it only excuses what is left over
            continue
        for j, a in enumerate(preds["alliance"].to_numpy()):
            ok[i, j] = D[i, j] <= rad and (g["flag"] == "noall" or a == g["alliance"])
    C = np.where(ok, D, 1e6)
    r, c = linear_sum_assignment(C)
    m = [(i, j) for i, j in zip(r, c) if ok[i, j]]
    matched_p = {j for _, j in m}
    ignorable = set()
    for i, g in enumerate(gts):
        if g["flag"] == "hidden":
            for j in range(len(P)):
                if j not in matched_p and D[i, j] <= max(0.6 * (g["x1"] - g["x0"]), 35):
                    ignorable.add(j)
    return m, ignorable


def evaluate(det: pd.DataFrame, labels: dict[int, list[dict]], conf: float = 0.0, verbose=False):
    det = det[det.conf >= conf]
    rows = []  # per gt
    fps = []
    tp_preds = 0
    for f, gts in labels.items():
        preds = det[det.frame == f].reset_index(drop=True)
        m, ign = match_frame(gts, preds)
        mg = {i: j for i, j in m}
        for i, g in enumerate(gts):
            if g["flag"] == "hidden":
                continue
            j = mg.get(i)
            err = np.nan
            if j is not None:
                err = float(np.hypot(preds.bx[j] - g["bx"], preds.by[j] - g["by"]))
            rows.append(dict(frame=f, alliance=g["alliance"], flag=g["flag"],
                             half="near" if g["by"] >= NEAR_Y else "far", hit=j is not None,
                             err=err, gx=g["bx"], gy=g["by"]))
        mp = {j for _, j in m}
        for j in range(len(preds)):
            if j in ign:
                continue
            if j in mp:
                tp_preds += 1
            else:
                fps.append(dict(frame=f, bx=preds.bx[j], by=preds.by[j], alliance=preds.alliance[j],
                                conf=preds.conf[j]))
    R = pd.DataFrame(rows, columns=["frame", "alliance", "flag", "half", "hit", "err", "gx", "gy"]).astype({"hit": bool, "err": float})      # none when all are hidden
    F = pd.DataFrame(fps)
    out = {"n_gt": len(R), "recall": R.hit.mean(), "n_pred_scored": tp_preds + len(F),
           "precision": tp_preds / max(1, tp_preds + len(F)), "n_fp": len(F),
           "median_bxy_err_px": float(R.err.median()), "p90_bxy_err_px": float(R.err.quantile(0.9))}
    for k, g in R.groupby("alliance"):
        out[f"recall_{k}"] = g.hit.mean()
    for k, g in R.groupby("half"):
        out[f"recall_{k}"] = g.hit.mean()
    out["recall_clear(flag='')"] = R[R.flag == ""].hit.mean()
    out["recall_occ/blur/noall"] = R[R.flag != ""].hit.mean()
    if len(F):
        for k, g in F.groupby("alliance"):
            out[f"fp_{k}"] = len(g)
        F["half"] = np.where(F.by >= NEAR_Y, "near", "far")
        for k, g in F.groupby("half"):
            out[f"fp_{k}"] = len(g)
    if verbose:
        print("MISSES:")
        print(R[~R.hit].to_string())
        print("FPs:")
        print(F.to_string() if len(F) else "none")
    return out, R, F


def run_on_frames(match_id, frames, method="yolo", weights=None) -> pd.DataFrame:
    import cv2

    from .video import iter_frames

    want = set(frames)
    rows = []
    if method == "yolo":
        from .detect import YoloRobotDetector, detect_band, weights_for

        det = YoloRobotDetector(weights or weights_for(match_id), band=detect_band(match_id))
        fn = lambda f: det.detect_batch([f])[0]
    else:
        from .detect_classical import ClassicalDetector

        cd = ClassicalDetector(cv2.imread(str(work_dir(match_id, "detect") / "bg_full.png")))
        fn = lambda f: cd.detect(f[:540])
    for i, fr in iter_frames(match_id, stop=max(want) + 1):
        if i in want:
            rows += [dict(frame=i, **d) for d in fn(fr)]
    return pd.DataFrame(rows, columns=["frame", "x0", "y0", "x1", "y1", "alliance", "conf", "bx", "by"])


def run_models_on_frames(match_id, frames, weights_list) -> dict[str, pd.DataFrame]:
    """One streaming pass over the video; every model sees the same decoded frames."""
    from .detect import YoloRobotDetector, detect_band
    from .video import iter_frames

    want = set(frames)
    dets = {str(w): YoloRobotDetector(Path(w), band=detect_band(match_id)) for w in weights_list}
    rows = {k: [] for k in dets}
    for i, fr in iter_frames(match_id, stop=max(want) + 1):
        if i in want:
            for k, d in dets.items():
                rows[k] += [dict(frame=i, **r) for r in d.detect_batch([fr])[0]]
    cols = ["frame", "x0", "y0", "x1", "y1", "alliance", "conf", "bx", "by"]
    return {k: pd.DataFrame(v, columns=cols) for k, v in rows.items()}


def extended_metrics(det: pd.DataFrame, labels: dict, conf: float, cal) -> tuple[dict, pd.DataFrame]:
    """evaluate() plus alliance-class errors, off-field FPs and per-robot hit table."""
    from .track import BUMPER_H, X_MAX, X_MIN, Y_MAX, Y_MIN

    out, R, F = evaluate(det, labels, conf)
    out = {k: (round(float(v), 4) if isinstance(v, (float, np.floating)) else v) for k, v in out.items()}
    occ = R.flag.isin(["occ", "blur", "noall"])
    for half in ("near", "far"):
        for nm, m in (("clear", ~occ), ("occ", occ)):
            g = R[(R.half == half) & m]
            out[f"recall_{half}_{nm}"] = round(float(g.hit.mean()), 4) if len(g) else None
            out[f"n_{half}_{nm}"] = int(len(g))
    # alliance-class errors: a labelled robot (alliance known) missed although a detection of the
    # other alliance sits within the matching radius; and FPs that are such flipped detections
    d = det[det.conf >= conf]
    flip_miss, fp_flip = 0, 0
    for f, gts in labels.items():
        p = d[d.frame == f]
        miss = R[(R.frame == f) & ~R.hit]
        for g in gts:
            if g["flag"] in ("hidden", "noall"):
                continue
            rad = max(0.6 * (g["x1"] - g["x0"]), 35)
            if not ((miss.gx == g["bx"]) & (miss.gy == g["by"])).any():
                continue
            q = p[(p.alliance != g["alliance"])]
            if len(q) and (np.hypot(q.bx - g["bx"], q.by - g["by"]) <= rad).any():
                flip_miss += 1
        if len(F):
            for r in F[F.frame == f].itertuples():
                for g in gts:
                    rad = max(0.6 * (g["x1"] - g["x0"]), 35)
                    if g["flag"] not in ("hidden", "noall") and g["alliance"] != r.alliance and \
                            np.hypot(r.bx - g["bx"], r.by - g["by"]) <= rad:
                        fp_flip += 1
                        break
    out["alliance_flip_misses"] = flip_miss
    out["fp_alliance_flips"] = fp_flip
    if len(F):
        xy = cal.image_to_field(F[["bx", "by"]].to_numpy(float), BUMPER_H)
        off = ~((xy[:, 0] >= X_MIN) & (xy[:, 0] <= X_MAX) & (xy[:, 1] >= Y_MIN) & (xy[:, 1] <= Y_MAX)
                & np.isfinite(xy[:, 0]))
        out["fp_off_field"] = int(off.sum())
        out["fp_on_field"] = int((~off).sum())
    else:
        out["fp_off_field"] = out["fp_on_field"] = 0
    return out, R


def compare(match_id: str, weights_list, labels_name: str, out_path: Path | None = None) -> dict:
    from .field import load_calibration

    labels = load_labels(match_id, labels_name)
    cal = load_calibration(match_id)
    preds = run_models_on_frames(match_id, sorted(labels), weights_list)
    res = {"match": match_id, "labels": labels_name, "n_frames": len(labels),
           "note": "measured against blind hand labels; matching radius max(0.6*GT width, 35 px), "
                   "alliance must agree unless flag noall; 'hidden' robots excluded", "models": {}}
    hits = {}
    stems = [Path(w).stem for w in preds]
    for k, (w, det) in enumerate(preds.items()):
        name = stems[k] if stems.count(stems[k]) == 1 else f"{stems[k]}_{k + 1}"      # two runs' last.pt
        det.to_csv(work_dir(match_id, "detect") / f"cmp_pred_{name}.csv", index=False)
        res["models"][w] = {}
        for c in (0.01, 0.3):
            m, R = extended_metrics(det, labels, c, cal)
            res["models"][w][f"conf>={c}"] = m
            hits[(w, c)] = R.hit.to_numpy()
    if len(weights_list) == 2:
        a, b = map(str, weights_list)
        for c in (0.01, 0.3):
            ha, hb = hits[(a, c)], hits[(b, c)]
            res[f"paired_conf>={c}"] = {"both": int((ha & hb).sum()), "only_first": int((ha & ~hb).sum()),
                                        "only_second": int((~ha & hb).sum()),
                                        "neither": int((~ha & ~hb).sum())}
    if out_path:
        Path(out_path).write_text(json.dumps(res, indent=1, default=float))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", default="qm31")
    ap.add_argument("--csv", default=None)
    ap.add_argument("--conf", type=float, default=0.3)
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--run", choices=["yolo", "classical"], default=None)
    ap.add_argument("--weights", default=None)
    ap.add_argument("--labels", default="eval_labels.json", help="file in data/work/<match>/detect/")
    ap.add_argument("--compare", nargs="+", default=None, metavar="WEIGHTS")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    if a.compare:
        res = compare(a.match, a.compare, a.labels, a.out)
        print(json.dumps(res, indent=1, default=float))
        return
    labels = load_labels(a.match, a.labels)
    if a.run:
        det = run_on_frames(a.match, sorted(labels), a.run, a.weights)
        det.to_csv(work_dir(a.match, "detect") / f"eval_pred_{a.run}.csv", index=False)
    else:
        det = pd.read_csv(a.csv or out_dir(a.match) / "detections.csv")
    for c in (0.0, a.conf):
        out, R, F = evaluate(det, labels, c, verbose=a.v and c == a.conf)
        print(f"--- conf >= {c} ---")
        for k, v in out.items():
            print(f"  {k:24s} {v:.3f}" if isinstance(v, float) else f"  {k:24s} {v}")


if __name__ == "__main__":
    main()
