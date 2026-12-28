"""Verification of the shot detector (called from shots.run; numbers go into shots_report.json).

1. Hand-labelled truth (data/work/<match>/shots/truth.json, made by eye from frame montages, independent
   of the detector): per robot-clip precision / recall of `shooting`, hub/pass confusion, and counted
   balls vs detected launches for clips with one robot shooting alone.
2. Scoreboard consistency (sanity check only): per alliance, correlation of the summed detected hub
   launch rate with the fuel counter's rate of increase at the lag that maximises it; intervals >= 2 s
   where one moves and the other does not.
3. Determinism: sha256 of the output CSVs (compare two runs).
"""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from ...config import out_dir, work_dir
from ... import config as cfg
from ...overlay import load_overlay, load_summary

SLOTS = ["R1", "R2", "R3", "B1", "B2", "B3"]
LOOKBACK = 20        # frames: a ball launched this long before a clip is still seen in the air during it
MIN_SHOOT_FRAMES = 9  # robot-clip predicted 'shooting' if shooting.csv is true this many frames of the window
COUNT_LEAD = 4       # frames from launch to the hand-count line just above the launcher
MAX_LAG_S = 4.0
GAP_MIN_S = 2.0


def _box(x: np.ndarray, win: int) -> np.ndarray:
    return np.convolve(x, np.ones(win) / (win / cfg.FPS), mode="same")


def _runs(mask: np.ndarray, min_len: int):
    out = []
    i = 0
    n = len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            if j - i >= min_len:
                out.append((i, j))
            i = j
        else:
            i += 1
    return out


def scoreboard(match_id: str, L: pd.DataFrame) -> dict:
    from .fuel_views import side_of

    ov = load_overlay(match_id).set_index("frame")
    ev = load_summary(match_id)["events"]
    f0, f1 = ev["match_start"], min(ev["match_end"] + 90, int(ov.index.max()))
    frames = np.arange(f0, f1 + 1)
    n, second = len(frames), int(round(cfg.FPS))
    out = {"window_frames": [int(f0), int(f1)], "method": (
        "counter rate = increase of the overlay fuel counter per frame, box-smoothed over 1 s (bps); "
        "detected = hub launches (target own_hub, by the alliance of the robot they went to, else of the best fit) "
        "binned at launch_frame, box-smoothed over 1 s; Pearson r of detected(t) vs counter(t + lag), "
        "lag 0..4 s in 1-frame steps, best lag reported. 'arrow_on' restricts to frames whose hub was "
        "counting at t + lag.")}
    for al in ("red", "blue"):
        c = ov[f"{al}_fuel"].reindex(frames).ffill().bfill().to_numpy(float)
        inc = np.r_[0, np.clip(np.diff(c), 0, None)]
        crate = _box(inc, second)
        arrow = ov[f"{al}_arrow"].reindex(frames).fillna(False).astype(bool).to_numpy()
        hub = L[(L.target == "own_hub") & (side_of(L) == al) &
                ~L.unassigned_reason.fillna("").isin(["robots_disabled", "hub_exit"])]
        cnt = np.zeros(n)
        for lf in hub.launch_frame.to_numpy(int):
            if f0 <= lf <= f1:
                cnt[lf - f0] += 1
        drate = _box(cnt, second)
        best = (-2.0, 0)
        rs = []
        for lag in range(0, int(MAX_LAG_S * cfg.FPS) + 1):
            a = drate[: n - lag]
            b = crate[lag:]
            r = float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else 0.0
            rs.append(r)
            if r > best[0]:
                best = (r, lag)
        r, lag = best
        a, b = drate[: n - lag], crate[lag:]
        on = arrow[lag:]
        r_on = float(np.corrcoef(a[on], b[on])[0, 1]) if on.sum() > 30 and a[on].std() > 0 and b[on].std() > 0 else None
        # interval lists (on the lagged axis: detected at t, counter at t+lag)
        det_on = _box(cnt, 2 * second)[: n - lag] > 0          # any detected hub launch within +-1 s
        ctr_on = _box(inc, 2 * second)[lag:] > 0                 # counter moved within +-1 s
        miss = _runs(ctr_on & ~det_on, int(GAP_MIN_S * cfg.FPS))
        extra = _runs(det_on & ~ctr_on, int(GAP_MIN_S * cfg.FPS))

        def fmt(runs, kind):
            res = []
            for i, j in runs:
                fa, fb = int(frames[i]), int(frames[j - 1])
                arrow_frac = float(arrow[i + lag:j + lag].mean()) if j + lag <= n else float(arrow[i + lag:].mean())
                d = dict(det_frames=[fa, fb], counter_frames=[fa + lag, fb + lag], seconds=round((j - i) / cfg.FPS, 1),
                         hub_counting_fraction=round(arrow_frac, 2))
                if kind == "miss":
                    d["counter_increase"] = int(c[min(j + lag, n - 1)] - c[min(i + lag, n - 1)])
                else:
                    d["detected_hub_launches"] = int(cnt[i:j].sum())
                res.append(d)
            return res
        ex = fmt(extra, "extra")
        out[al] = dict(
            best_lag_frames=int(lag), best_lag_s=round(lag / cfg.FPS, 2), pearson_r=round(r, 3),
            pearson_r_arrow_on=round(r_on, 3) if r_on is not None else None,
            r_by_lag_s={f"{k / cfg.FPS:.1f}": round(v, 3) for k, v in enumerate(rs) if k % 15 == 0},
            counter_total=int(c[-1] - c[0]), detected_hub_launches=int(cnt.sum()),
            detected_per_counted=round(float(cnt.sum()) / max(1.0, c[-1] - c[0]), 3),
            counter_climbs_no_detection=fmt(miss, "miss"),
            detection_no_counter_while_counting=[d for d in ex if d["hub_counting_fraction"] >= 0.5],
            detection_no_counter_hub_not_counting=[d for d in ex if d["hub_counting_fraction"] < 0.5],
        )
    return out


# ============================================================================ truth
def truth_path(match_id: str):
    return work_dir(match_id, "shots") / "truth.json"


def eval_truth(match_id: str, L: pd.DataFrame, S: pd.DataFrame, rob=None) -> dict:
    p = truth_path(match_id)
    if not p.exists():
        return {"available": False}
    T = json.loads(p.read_text())
    clips = T["clips"]
    rows = []
    cand = L.candidates.fillna("").astype(str) if "candidates" in L else pd.Series("", index=L.index)
    for c in clips:
        a, b = int(c["start"]), int(c["start"]) + int(c.get("frames", 30))
        for s in SLOTS:
            lab = c["robots"].get(s, {"shooting": False})
            sh = S[(S.slot == s) & (S.frame >= a - LOOKBACK) & (S.frame < b)]
            # launches compared with labels / counts: launched up to COUNT_LEAD frames before the count window
            inwin = (L.launch_frame >= a - COUNT_LEAD) & (L.launch_frame < b - COUNT_LEAD)
            Ls = L[(L.slot == s) & inwin]
            amb = L[(L.slot.fillna("") == "") & cand.str.contains(s, regex=False) & inwin]
            pred = bool(sh.shooting.sum() >= MIN_SHOOT_FRAMES) if len(sh) else False
            # target predicted: majority of this robot's launches in the clip
            tp = L[(L.slot == s) & (L.launch_frame >= a - LOOKBACK) & (L.launch_frame < b)].target.value_counts()
            ptarget = tp.index[0] if len(tp) else ""
            x = np.nan
            if rob is not None:
                i0, i1 = max(0, a - rob.f0), min(rob.f1 + 1, b) - rob.f0
                if i1 > i0:
                    x = float(np.nanmean(rob.xy[s][i0:i1, 0]))
            rows.append(dict(clip=c["id"], start=a, slot=s, truth=lab.get("shooting", False), pred=pred,
                             truth_target=lab.get("target", ""), pred_target=ptarget,
                             n_launches=len(Ls), n_ambiguous_candidate=len(amb),
                             n_hub=int((Ls.target == "own_hub").sum()), n_pass=int((Ls.target == "pass").sum()),
                             sure=lab.get("sure", c.get("sure", "")),
                             count=lab.get("count"), count_unc=lab.get("count_unc"), robot_x_m=x,
                             tags=c.get("tags", "")))
    R = pd.DataFrame(rows)
    excluded = R[R.truth.isna()]
    R = R[R.truth.notna()].copy()
    R["truth"] = R.truth.astype(bool)
    out = {"available": True, "clips": len(clips), "robot_clips_scored": len(R),
           "robot_clips_excluded_cannot_tell": len(excluded),
           "definition": (f"a robot-clip [a, a+30) is predicted 'shooting' when shooting.csv is true for >= "
                          f"{MIN_SHOOT_FRAMES} frames of [a-{LOOKBACK}, a+30) (labels were made from flights seen in "
                          f"the clip, which start up to ~0.7 s earlier); labels the labeller could not decide "
                          f"(null) are excluded. Counts are compared with detected launches in "
                          f"[a-{COUNT_LEAD}, a+30-{COUNT_LEAD}).")}

    def pr(df):
        tp = int((df.truth & df.pred).sum())
        fp = int((~df.truth & df.pred).sum())
        fn = int((df.truth & ~df.pred).sum())
        tn = int((~df.truth & ~df.pred).sum())
        return dict(tp=tp, fp=fp, fn=fn, tn=tn,
                    precision=round(tp / (tp + fp), 3) if tp + fp else None,
                    recall=round(tp / (tp + fn), 3) if tp + fn else None)
    out["overall"] = pr(R)
    out["per_robot"] = {s: pr(R[R.slot == s]) for s in SLOTS}
    sure = R[R.sure.isin(["sure", "high"])]
    out["overall_sure_labels_only"] = pr(sure)
    # robot-clips where the robot was shooting but the detector put its launches only in ambiguous rows
    out["missed_but_ambiguous_candidate"] = int((R.truth & ~R.pred & (R.n_ambiguous_candidate > 0)).sum())
    out["false_alarms_list"] = [f"{r.clip}:{r.slot}" for r in R[~R.truth & R.pred].itertuples()]
    out["misses_list"] = [f"{r.clip}:{r.slot}" for r in R[R.truth & ~R.pred].itertuples()]
    # hub / pass confusion over robot-clips that are shooting in truth and predicted shooting
    both = R[R.truth & R.pred]
    conf = pd.crosstab(both.truth_target.replace("", "?"), both.pred_target.replace("", "?"))
    out["target_confusion_truth_rows_pred_cols"] = {i: {j: int(conf.loc[i, j]) for j in conf.columns}
                                                    for i in conf.index}
    # counting clips
    cnt = R[R["count"].notna()]
    cl = []
    for _, r in cnt.iterrows():
        cl.append(dict(clip=r["clip"], slot=r["slot"], counted=int(r["count"]), uncertainty=int(r.count_unc),
                       detected=int(r.n_launches), detected_hub=int(r.n_hub), detected_pass=int(r.n_pass),
                       ambiguous_with_this_candidate=int(r.n_ambiguous_candidate),
                       robot_x_m=round(float(r.robot_x_m), 2) if np.isfinite(r.robot_x_m) else None,
                       fraction=round(r.n_launches / r["count"], 3) if r["count"] else None,
                       fraction_incl_ambiguous=round((r.n_launches + r.n_ambiguous_candidate) / r["count"], 3)
                       if r["count"] else None))
    out["counting"] = cl
    if cl:
        fr = np.array([c["fraction"] for c in cl if c["fraction"] is not None], float)
        out["counting_summary"] = dict(
            clips=len(cl), total_counted=int(sum(c["counted"] for c in cl)),
            total_detected=int(sum(c["detected"] for c in cl)),
            pooled_fraction=round(sum(c["detected"] for c in cl) / max(1, sum(c["counted"] for c in cl)), 3),
            fraction_mean=round(float(fr.mean()), 3), fraction_sd=round(float(fr.std()), 3),
            fraction_min=round(float(fr.min()), 3), fraction_max=round(float(fr.max()), 3),
            by_robot={s: round(float(np.mean([c["fraction"] for c in cl if c["slot"] == s])), 3)
                      for s in SLOTS if any(c["slot"] == s for c in cl)})
    R.to_csv(work_dir(match_id, "shots") / "truth_eval.csv", index=False)
    return out


def file_hashes(match_id: str) -> dict:
    od = out_dir(match_id)
    return {n: hashlib.sha256((od / n).read_bytes()).hexdigest()[:16]
            for n in ("launches.csv", "shooting.csv", "shots_summary.csv") if (od / n).exists()}


def verify_all(match_id: str, L: pd.DataFrame, S: pd.DataFrame, rob) -> dict:
    return dict(truth=eval_truth(match_id, L, S, rob), scoreboard=scoreboard(match_id, L))
