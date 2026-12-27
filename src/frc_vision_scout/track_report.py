"""Per-robot summary statistics and verification numbers for the robot tracker (see track.py)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import work_dir
from . import config as cfg
from .field import FIELD_LENGTH, FIELD_WIDTH
from .distance_seen import shares
from .overlay import load_overlay

SLOTS = ["R1", "R2", "R3", "B1", "B2", "B3"]
ZONES = ["red_alliance_zone", "red_hub_bump_trench", "neutral_zone", "blue_hub_bump_trench",
         "blue_alliance_zone"]
SPEED_DEADBAND = 0.15  # m/s; below this the smoothed speed is treated as standing still for distance


def _runs(mask: np.ndarray):
    """(start, end_inclusive) index pairs of True runs."""
    m = np.r_[False, mask, False].astype(int)
    dm = np.diff(m)
    return list(zip(np.where(dm == 1)[0], np.where(dm == -1)[0] - 1))


def _dist(s: pd.DataFrame) -> float:
    sp = s.speed_mps.to_numpy()
    return float(np.where(sp > SPEED_DEADBAND, sp, 0).sum() / cfg.FPS)


def robot_summary(match_id: str, tr: pd.DataFrame, ev: dict, doubtful: set | None = None) -> pd.DataFrame:
    """doubtful: slots of a flagged alliance whose team may not have played (track_noshow.py, possible_no_show); they
    keep their numbers here (for review) but get a "doubtful" column, present only in matches with such a slot, and the
    dashboard export leaves their numbers out"""
    m0, a1, t0, m1 = ev["match_start"], ev["auto_end"], ev["teleop_start"], ev["match_end"]
    rows = []
    for s in SLOTS:
        g = tr[tr.slot == s]
        gm = g[(g.frame >= m0) & (g.frame < m1)]
        au = g[(g.frame >= m0) & (g.frame < a1)]
        te = g[(g.frame >= t0) & (g.frame < m1)]
        det = (gm.status == "detected").to_numpy()
        gaps = [b - a + 1 for a, b in _runs(~det)]
        r = dict(slot=s, team=g.team.iloc[0], alliance=g.alliance.iloc[0],
                 detected_frac=round(det.mean(), 3),
                 detected_frac_auto=round((au.status == "detected").mean(), 3),
                 detected_frac_teleop=round((te.status == "detected").mean(), 3),
                 longest_coasted_gap_s=round(max(gaps, default=0) / cfg.FPS, 2),
                 distance_m=round(_dist(gm), 1), **shares(det | (gm.pos_state == "v").to_numpy() if "pos_state" in gm else det, cfg.FPS),
                 mean_speed_mps=round(gm.speed_mps.mean(), 2),
                 p95_speed_mps=round(gm.speed_mps.quantile(0.95), 2),
                 distance_auto_m=round(_dist(au), 1), distance_teleop_m=round(_dist(te), 1))
        for name, part in (("", gm), ("auto_", au), ("teleop_", te)):
            for z in ZONES + ["outside"]:
                r[f"{name}s_{z}"] = round((part.zone == z).sum() / cfg.FPS, 1)
        if (g.status == "absent").all():   # no-show (track_noshow.py): no robot, so no numbers
            r = {k: (v if k in ("slot", "team", "alliance") else None) for k, v in r.items()}
            r["absent"] = True
        rows.append(r)
    out = pd.DataFrame(rows)
    if "absent" in out:   # the column exists only in matches with a no-show (other files stay as they were)
        out["absent"] = out.absent.fillna(False).astype(bool)
    if doubtful:   # the column exists only in matches with a possible no-show (other files stay as they were)
        out["doubtful"] = out.slot.isin(sorted(doubtful))
    out.insert(3, "note", "match = match_start..match_end (auto+transition+teleop); distance integrates "
                          f"smoothed speed above {SPEED_DEADBAND} m/s; trust each number in proportion "
                          "to detected_frac (coasted frames are filter interpolation)")
    return out


def _feat_mean(feats, ids):
    fs = [feats[i] for i in ids if i in feats]
    if len(fs) < 3:
        return None
    m = np.mean(fs, 0)
    return m / m.sum()


def _with_looks(slot_mean: dict, slots: list[str]) -> list[str]:
    """The slots that have a mean appearance to compare with. A robot hardly ever in sight has none (2026onosh_qm25)."""
    return [o for o in slots if slot_mean.get(o) is not None]


def _hell(a, b):
    return float(np.sqrt(max(0.0, 1 - np.sum(np.sqrt(a * b)))))


def verify(match_id, tr, d, cal, ev, feats, slot_dets, log) -> dict:
    from .detect_eval import load_labels
    from .track import BUMPER_H

    rep: dict = {}
    f_end = int(tr.frame.max())
    rep["frames"] = {"first": int(tr.frame.min()), "last": f_end, "n": int(tr.frame.nunique()),
                     "rows": int(len(tr)), "rows_per_frame_all_six": bool((tr.groupby("frame").size() == 6).all())}
    idx = tr.set_index(["frame", "slot"])

    # ---------------------------------------------------------------- 1. hand-labelled frames
    try:
        labels = load_labels(match_id)
    except FileNotFoundError:
        labels = {}
    rows = []
    for f, gts in labels.items():
        if f not in tr.frame.values:
            continue
        for g in gts:
            if g["flag"] == "hidden":
                continue
            al = g["alliance"]
            sl = [s for s in SLOTS if (s[0] == "R") == (al == "red")]
            gm = cal.image_to_field([[g["bx"], g["by"]]], BUMPER_H)[0]
            best = None
            for s in sl:
                r = idx.loc[(f, s)]
                if r.status == "absent":
                    continue
                dp = float(np.hypot(r.u_px - g["bx"], r.v_px - g["by"]))
                dm = float(np.hypot(r.x_m - gm[0], r.y_m - gm[1]))
                if best is None or dp < best[0]:
                    best = (dp, dm, s, r.status)
            rad = max(0.6 * (g["x1"] - g["x0"]), 35)
            rows.append(dict(frame=f, alliance=al, flag=g["flag"], dist_px=best[0], dist_m=best[1],
                             slot=best[2], status=best[3], radius_px=rad, within=best[0] <= rad))
    L = pd.DataFrame(rows)
    if not len(L):
        rep["labelled_frames"] = {"skipped": "no hand-labelled frames (data/work/<match>/detect/eval_labels.json)"}
    else:
        rep["labelled_frames"] = _labelled(L)
        L.to_csv(work_dir(match_id, "track") / "labelled_eval.csv", index=False)
    _physical_and_rest(rep, match_id, tr, ev, feats, slot_dets)
    return rep


def _labelled(L: pd.DataFrame) -> dict:
    return {
        "n_frames": int(L.frame.nunique()), "n_robots": int(len(L)),
        "frac_within_detector_radius": round(L.within.mean(), 3),
        "median_dist_px": round(L.dist_px.median(), 1), "p90_dist_px": round(L.dist_px.quantile(0.9), 1),
        "median_dist_m": round(L.dist_m.median(), 3), "p90_dist_m": round(L.dist_m.quantile(0.9), 3),
        "frac_within_by_status": {k: round(g.within.mean(), 3) for k, g in L.groupby("status")},
        "n_by_status": {k: int(len(g)) for k, g in L.groupby("status")},
        "median_dist_px_by_status": {k: round(g.dist_px.median(), 1) for k, g in L.groupby("status")},
        "median_dist_m_by_status": {k: round(g.dist_m.median(), 3) for k, g in L.groupby("status")},
        "frac_within_by_flag": {(k or "clear"): round(g.within.mean(), 3) for k, g in L.groupby("flag")},
        "misses": L[~L.within][["frame", "alliance", "flag", "slot", "status", "dist_px", "dist_m"]]
        .round(2).to_dict("records"),
        "note": "nearest same-alliance track position (u_px,v_px) to each labelled non-hidden robot; radius "
                "= detector matching radius max(0.6*box width, 35 px); status = status of that nearest "
                "track in that frame. Measures position, not identity.",
    }


def _physical_and_rest(rep, match_id, tr, ev, feats, slot_dets):
    m0, m1 = ev["match_start"], ev["match_end"]
    f_end = int(tr.frame.max())
    # slots with a robot: all six unless the no-show rule emptied one (track_noshow.py)
    absent = set(tr[tr.status == "absent"].slot)
    live = [s for s in SLOTS if s not in absent]
    if absent:
        rep["absent_slots"] = sorted(absent)
    # ---------------------------------------------------------------- 2. physical plausibility
    phys = {}
    for s in live:
        g = tr[tr.slot == s].sort_values("frame")
        vx, vy = g.vx_mps.to_numpy(), g.vy_mps.to_numpy()
        acc = np.hypot(np.gradient(vx), np.gradient(vy)) * cfg.FPS
        acc_s = pd.Series(acc).rolling(5, center=True, min_periods=1).mean()
        phys[s] = {"max_speed_mps": round(g.speed_mps.max(), 2), "p99_speed_mps": round(g.speed_mps.quantile(.99), 2),
                   "frames_above_5.5mps": int((g.speed_mps > 5.5).sum()),
                   "max_accel_mps2": round(float(acc_s.max()), 1),
                   "p99_accel_mps2": round(float(acc_s.quantile(.99)), 1),
                   "frames_outside_field": int(((g.x_m < 0) | (g.x_m > FIELD_LENGTH) | (g.y_m < 0) |
                                                (g.y_m > FIELD_WIDTH)).sum()),
                   "frames_zone_outside": int((g.zone == "outside").sum())}
    rep["physical"] = phys
    X = tr.pivot(index="frame", columns="slot", values="x_m")[SLOTS]
    Y = tr.pivot(index="frame", columns="slot", values="y_m")[SLOTS]
    ST = tr.pivot(index="frame", columns="slot", values="status")[SLOTS]
    frames = X.index.to_numpy()
    close = []
    mins = []
    same_close = []
    for i in range(len(live)):
        for j in range(i + 1, len(live)):
            a, b = live[i], live[j]
            dd = np.hypot(X[a] - X[b], Y[a] - Y[b]).to_numpy()
            mins.append((float(dd.min()), a, b, int(frames[dd.argmin()])))
            for r0, r1 in _runs(dd < 0.5):
                sa, sb = ST[a].to_numpy()[r0:r1 + 1], ST[b].to_numpy()[r0:r1 + 1]
                close.append(dict(pair=f"{a}-{b}", f0=int(frames[r0]), f1=int(frames[r1]),
                                  min_m=round(float(dd[r0:r1 + 1].min()), 2),
                                  both_detected_frames=int(((sa == "detected") & (sb == "detected")).sum()),
                                  coasted_frames={a: int((sa == "coasted").sum()), b: int((sb == "coasted").sum())}))
            if a[0] == b[0]:
                for r0, r1 in _runs(dd < 1.0):
                    same_close.append(dict(pair=f"{a}-{b}", f0=int(frames[r0]), f1=int(frames[r1]),
                                           min_m=round(float(dd[r0:r1 + 1].min()), 2)))
    mins.sort()
    rep["min_centre_distance"] = {"min_m": round(mins[0][0], 3), "pair": f"{mins[0][1]}-{mins[0][2]}",
                                  "frame": mins[0][3],
                                  "per_pair_min": {f"{a}-{b}": [round(m, 2), f] for m, a, b, f in mins}}
    rep["overlaps_below_0.5m"] = {"n_episodes": len(close), "n_frames": int(sum(c["f1"] - c["f0"] + 1 for c in close)),
                                  "episodes": close,
                                  "note": "two track centres < 0.5 m apart cannot both be right (robots are ~0.9 m "
                                          "across with bumpers). coasted_frames says which robot was coasting. "
                                          "Coasted frames closer than 0.6 m are pushed apart by the tracker "
                                          "(constraint pseudo-measurements), so what remains involves detections."}
    # bumper points inside a hub footprint (a 47 in solid box: impossible), by status
    from .track import hub_boxes

    hub = {}
    for marg in (0.0, 0.25):
        per = {}
        for s in live:
            x, y, st = X[s].to_numpy(), Y[s].to_numpy(), ST[s].to_numpy()
            m = np.zeros(len(x), bool)
            for x0, x1, y0, y1, _, _ in hub_boxes(marg):
                m |= (x > x0) & (x < x1) & (y > y0) & (y < y1)
            if m.any():
                per[s] = {"frames": int(m.sum()), "coasted": int((m & (st == "coasted")).sum()),
                          "runs": [[int(frames[r0]), int(frames[r1])] for r0, r1 in _runs(m)]}
        hub[f"margin_{marg}m"] = per
    rep["inside_hub_footprint"] = hub

    # ---------------------------------------------------------------- 3. coverage
    cov = {}
    allgaps = []
    for s in SLOTS:
        st = ST[s].to_numpy()
        det = st == "detected"
        runs = _runs(~det)
        for r0, r1 in runs:
            allgaps.append(dict(slot=s, f0=int(frames[r0]), f1=int(frames[r1]), n=int(r1 - r0 + 1),
                                s=round((r1 - r0 + 1) / cfg.FPS, 2)))
        inm = (frames >= m0) & (frames < m1)
        cov[s] = {"detected_frac_all": round(det.mean(), 3), "detected_frac_match": round(det[inm].mean(), 3),
                  "n_gaps": len(runs)}
    G = pd.DataFrame(allgaps, columns=["slot", "f0", "f1", "n", "s"])      # (no gap at all: an empty table)
    bins = [0, 5, 15, 30, 90, 300, 10 ** 6]
    labels_b = ["1-5", "6-15", "16-30", "31-90", "91-300", ">300"]
    G["bin"] = pd.cut(G.n, bins, labels=labels_b)
    rep["coverage"] = {"per_slot": cov,
                       "gap_length_frames_histogram": {str(k): int(v) for k, v in G.bin.value_counts().reindex(labels_b).items()},
                       "coasted_frames_in_gaps_by_length": {str(k): int(v) for k, v in G.groupby("bin", observed=False).n.sum().items()},
                       "ten_longest_gaps": G.sort_values("n", ascending=False).head(10)[["slot", "f0", "f1", "n", "s"]].to_dict("records")}

    # ---------------------------------------------------------------- 4. identity consistency
    ident = {"same_alliance_within_1m": same_close, "n_same_alliance_close_episodes": len(same_close)}
    if feats:
        # per slot, per 10 s window mean appearance; compare to own vs other same-alliance slots
        W = int(10 * cfg.FPS)
        slot_mean = {s: _feat_mean(feats, list(slot_dets[s].values())) for s in live}
        win = {}
        for s in live:
            sd = slot_dets[s]
            al = s[0]
            others = _with_looks(slot_mean, [o for o in live if o[0] == al and o != s])
            res = []
            for w0 in range(int(frames[0]), int(frames[-1]) + 1, W):
                ids = [i for f, i in sd.items() if w0 <= f < w0 + W]
                m = _feat_mean(feats, ids)
                if m is None:
                    continue
                d_own = _hell(m, slot_mean[s])
                if not others:
                    continue
                d_oth = min(_hell(m, slot_mean[o]) for o in others)
                res.append((w0, d_own, d_oth))
            win[s] = res
        ident["appearance_windows"] = {
            s: {"n_windows": len(v), "n_closer_to_other_slot": int(sum(a > b for _, a, b in v)),
                "windows_closer_to_other_slot": [w for w, a, b in v if a > b],
                "median_d_own": round(float(np.median([a for _, a, _ in v])), 3) if v else None,
                "median_d_other": round(float(np.median([b for _, _, b in v])), 3) if v else None}
            for s, v in win.items()}
        # swap test around every same-alliance close approach: compare appearance 3 s before / after
        tests = []
        for e in same_close:
            a, b = e["pair"].split("-")
            pre = (e["f0"] - 90, e["f0"] - 1)
            post = (e["f1"] + 1, e["f1"] + 90)

            def mean(s, rng):
                return _feat_mean(feats, [i for f, i in slot_dets[s].items() if rng[0] <= f <= rng[1]])
            A0, A1, B0, B1 = mean(a, pre), mean(a, post), mean(b, pre), mean(b, post)
            if any(x is None for x in (A0, A1, B0, B1)):
                tests.append({**e, "swap_score": None, "verdict": "insufficient detections"})
                continue
            keep = _hell(A0, A1) + _hell(B0, B1)
            swap = _hell(A0, B1) + _hell(B0, A1)
            sc = round(keep - swap, 3)
            tests.append({**e, "swap_score": sc,
                          "verdict": "possible swap" if sc > 0.05 else ("unclear" if sc > -0.05 else "consistent")})
        ident["close_approach_swap_tests"] = tests
        n_sw = sum(t["verdict"] == "possible swap" for t in tests)
        n_un = sum(t["verdict"] in ("unclear", "insufficient detections") for t in tests)
        ident["estimated_swaps"] = {"possible_swap": n_sw, "unclear": n_un,
                                    "consistent": sum(t["verdict"] == "consistent" for t in tests),
                                    "method": "for each episode where two same-alliance tracks come within 1 m, "
                                              "compare mean appearance histograms of both slots 3 s before vs 3 s "
                                              "after; swap_score = (d(A_pre,A_post)+d(B_pre,B_post)) - "
                                              "(d(A_pre,B_post)+d(B_pre,A_post)); > 0.05 = possible swap."}
    team_of = {s: (int(tr[tr.slot == s].team.iloc[0]) if pd.notna(tr[tr.slot == s].team.iloc[0]) else None)
               for s in SLOTS}
    for t in ident.get("close_approach_swap_tests", []) + same_close:
        a, b = t["pair"].split("-")
        t.setdefault("teams", [team_of[a], team_of[b]])
    ident.update(eye_review(match_id, tr, ident.get("close_approach_swap_tests", same_close), team_of))
    rep["identity"] = ident

    # ---------------------------------------------------------------- 5. sanity facts
    ov = load_overlay(match_id).set_index("frame")
    facts = {}
    for s in live:
        g = tr[tr.slot == s].set_index("frame")
        f_first = max(int(m0), int(g.index[0]))   # a video that starts after the match did: its first frame (track.py)
        st, en = g.loc[f_first], g.loc[min(m1, f_end)]
        last = g.iloc[-1]
        shifts = {}
        gg = g[(g.index >= ev["teleop_start"]) & (g.index < m1)]
        sh = ov.shift_num.reindex(gg.index)
        for k, part in gg.groupby(sh):
            zc = part.zone.value_counts(normalize=True)
            shifts[f"shift_{int(k)}"] = {"dominant_zone": zc.index[0], "frac": round(float(zc.iloc[0]), 2),
                                         "detected_frac": round((part.status == "detected").mean(), 2),
                                         "distance_m": round(_dist(part), 1)}
        au = g[(g.index >= m0) & (g.index < ev["auto_end"])]
        facts[s] = {
            "match_start": {"frame": f_first, "x_m": st.x_m, "y_m": st.y_m, "u_px": st.u_px, "v_px": st.v_px,
                            "zone": st.zone, "status": st.status},
            "match_end": {"frame": int(min(m1, f_end)), "x_m": en.x_m, "y_m": en.y_m, "u_px": en.u_px,
                          "v_px": en.v_px, "zone": en.zone, "status": en.status},
            "last_tracked_frame": {"frame": int(g.index[-1]), "x_m": last.x_m, "y_m": last.y_m,
                                   "u_px": last.u_px, "v_px": last.v_px, "status": last.status},
            "auto": {"distance_m": round(_dist(au), 1),
                     "max_x_m": round(au.x_m.max(), 2), "min_x_m": round(au.x_m.min(), 2),
                     "zones_s": {k: round(v / cfg.FPS, 1) for k, v in au.zone.value_counts().items()}},
            "teleop_shifts": shifts,
        }
    rep["sanity_facts"] = facts
    return rep


def eye_review(match_id: str, tr: pd.DataFrame, episodes: list[dict], team_of: dict) -> dict:
    """Checks against data/out/<match>/identity_review.json (verdicts made by eye; optional)."""
    import json

    from .config import out_dir

    p = out_dir(match_id) / "identity_review.json"
    if not p.exists():
        return {"eye_review": {"skipped": f"{p.name} not found"}}
    rv = json.loads(p.read_text())
    slot_of = {t: s for s, t in team_of.items() if t is not None}
    idx = tr.set_index(["frame", "slot"])
    checks = []
    for c in rv.get("point_checks", []):
        s_true = slot_of.get(c["team"])
        al = "R" if (s_true or "R")[0] == "R" else "B"
        d = {s: float(np.hypot(idx.loc[(c["frame"], s)].u_px - c["u"], idx.loc[(c["frame"], s)].v_px - c["v"]))
             for s in SLOTS if s[0] == al and (c["frame"], s) in idx.index}
        near = min(d, key=d.get) if d else None
        checks.append({"frame": c["frame"], "team": c["team"], "slot_of_team": s_true, "nearest_slot": near,
                       "dist_px_team_track": round(d.get(s_true, np.nan), 1) if s_true else None,
                       "status_team_track": idx.loc[(c["frame"], s_true)].status if s_true else None,
                       "identity_ok": near == s_true and s_true is not None,
                       "within_40px": bool(s_true and d.get(s_true, 1e9) <= 40), "evidence": c.get("evidence")})
    for e in episodes:
        for v in rv.get("episodes", []):
            if set(e.get("teams", [])) == set(v["teams"]) and e["f0"] <= v["f1"] and e["f1"] >= v["f0"]:
                e["eye_verdict"] = v["verdict"]
                e["eye_note"] = v["note"]
    return {"eye_review": {
        "source": p.name,
        "point_checks": checks,
        "point_checks_identity_ok": f"{sum(c['identity_ok'] for c in checks)}/{len(checks)}",
        "point_checks_within_40px": f"{sum(c['within_40px'] for c in checks)}/{len(checks)}",
        "episodes": rv.get("episodes", []),
        "known_position_errors": rv.get("known_position_errors", [])}}
