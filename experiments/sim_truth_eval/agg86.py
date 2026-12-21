"""Tables of experiment 86 from score86.py's per-frame files.

    python agg86.py [--run NAME] [sim key ...]  -> tables[/NAME]/*.csv and tables[/NAME]/summary.json

Robot time is in robot-seconds (robot-frames / 30). Feet beside metres, ft/s for speeds. Bands as in score86.py.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

import lib86 as L

FT = L.FT
GATE = 1.5
SHOWN = ("d", "v", "e")
STATE_NAME = {"d": "field-camera detection", "v": "alliance camera only", "e": "estimated (gap up to 1 s)", "n": "not seen"}


def qft(x, p):
    return round(L.q(x, p) * FT, 2)


def pos_stats(g):
    e = g.pair_m.to_numpy(float)
    e = e[np.isfinite(e)]
    if not len(e):
        return {"robot_s": 0.0}
    return {"robot_s": round(len(e) / 30, 1), "median_ft": qft(e, 50), "p90_ft": qft(e, 90), "p99_ft": qft(e, 99),
            "median_m": round(L.q(e, 50), 3), "p90_m": round(L.q(e, 90), 3),
            "over_3.3ft_share": round(float((e > 1.0).mean()), 4), "over_4.9ft_share": round(float((e > GATE).mean()), 4)}


def by(F, keys, fn):
    rows = []
    for k, g in F.groupby(keys, observed=True, sort=True):
        k = k if isinstance(k, tuple) else (k,)
        rows.append({**dict(zip(keys if isinstance(keys, list) else [keys], k)), **fn(g)})
    return pd.DataFrame(rows)


def det_stats(g):
    f = g[g.findable]
    n = len(f)
    if not n:
        return {"findable_robot_frames": 0}
    out = {"findable_robot_frames": n}
    for tag in ("c30", "c01"):
        out[f"recall_{tag}"] = round(float(f[f"det5_{tag}"].mean()), 4)
        out[f"recall_right_colour_{tag}"] = round(float((f[f"det5_{tag}"] & f[f"detcol_{tag}"]).mean()), 4)
        out[f"recall_iou03_{tag}"] = round(float(f[f"det3_{tag}"].mean()), 4)
    return out


def name_outcome(F):
    """Per truth robot-frame: what the page shows about WHO is there. Categories (first that applies):
    no track (no pipeline track of that alliance has a position), off (the paired track is more than 1.5 m away: no
    track is on this robot), unnamed, right, wrong."""
    o = np.full(len(F), "right", dtype=object)
    o[F.p_team.to_numpy() != F.team.to_numpy()] = "wrong"
    o[F.p_team.to_numpy() < 0] = "unnamed"
    o[~(F.pair_m.to_numpy(float) <= GATE)] = "off"
    o[F.pslot.to_numpy() == ""] = "no track"
    return o


def main():
    args = sys.argv[1:]
    run = None
    if "--run" in args:
        i = args.index("--run"); run = args[i + 1]; del args[i:i + 2]
    tdir = L.TABLES if run is None else L.TABLES / run
    ms = [m for m in L.matches(args) if (tdir / "per_match" / f"{m}__frames.csv.gz").exists()]
    F = pd.concat([pd.read_csv(tdir / "per_match" / f"{m}__frames.csv.gz", low_memory=False) for m in ms], ignore_index=True)
    F["event"] = F.match.map(lambda m: L.MATCHES[m][1])
    F["layout"] = F.match.map(lambda m: L.MATCHES[m][2])
    F["findable"] = F.vis_band.isin(["partly hidden", "clear"])
    F["speed_fts"] = F.speed_mps * FT
    F["speed_band"] = pd.cut(F.speed_fts, [-1, 1, 5, 10, 100], labels=["0-1 ft/s", "1-5 ft/s", "5-10 ft/s", "over 10 ft/s"]).astype(str)
    F["crowd"] = np.where(F.nearest_other_m < 1.0, "another robot within 3.3 ft", "no robot within 3.3 ft")
    F["all"] = "all"
    S = {"matches": ms, "robot_seconds": round(len(F) / 30, 1)}
    # ------------------------------------------------------------------ truth visibility
    vis = by(F, ["match"], lambda g: {**{b: round(float((g.vis_band == b).mean()), 4) for b in ["clear", "partly hidden", "mostly hidden", "hidden"]},
                                      "robot_s": round(len(g) / 30, 1)})
    vis.to_csv(tdir / "truth_visibility_by_match.csv", index=False)
    S["truth_visibility"] = {b: round(float((F.vis_band == b).mean()), 4) for b in ["clear", "partly hidden", "mostly hidden", "hidden"]}
    # ------------------------------------------------------------------ detection
    det_tabs = []
    for keys in (["all"], ["layout"], ["match"], ["vis_band"], ["across"], ["along"], ["crowd"], ["speed_band"], ["period"],
                 ["layout", "vis_band"], ["alliance"]):
        t = by(F, keys, det_stats)
        t.insert(0, "split", "+".join(keys))
        det_tabs.append(t)
    F["vis_share"] = pd.cut(F.vis_frac, [-0.001, 0.0005, 0.15, 1 / 3, 0.5, 0.65, 0.8, 0.9, 1.001],
                            labels=["0", "0-15%", "15-33%", "33-50%", "50-65%", "65-80%", "80-90%", "90-100%"]).astype(str)

    def det_any(g):   # every robot-frame, findable or not
        return {"robot_frames": int(len(g)), "found_c30": round(float(g.det5_c30.mean()), 4), "found_c01": round(float(g.det5_c01.mean()), 4),
                "found_iou03_c30": round(float(g.det3_c30.mean()), 4)}
    VS = pd.concat([by(F, k, det_any).assign(split="+".join(k)) for k in (["vis_share"], ["layout", "vis_share"])], ignore_index=True)
    VS.to_csv(tdir / "detection_by_share_visible.csv", index=False)
    S["detection_by_share_visible"] = {r.vis_share: {"robot_frames": r.robot_frames, "found_c30": r.found_c30, "found_c01": r.found_c01}
                                       for r in VS[VS.split == "vis_share"].itertuples()}
    D = pd.concat(det_tabs, ignore_index=True)
    D.to_csv(tdir / "detection_recall.csv", index=False)
    S["detection"] = det_stats(F)
    S["detection_by_band"] = {b: det_stats(F[F.vis_band == b]) for b in ["clear", "partly hidden"]}
    # the non-findable ones: is anything detected on them at all (IoU 0.5 with the visible sliver)?
    nf = F[F.vis_band == "mostly hidden"]
    S["detection_mostly_hidden"] = {"robot_frames": int(len(nf)), "found_c30": round(float(nf.det5_c30.mean()), 4) if len(nf) else None,
                                    "found_c01": round(float(nf.det5_c01.mean()), 4) if len(nf) else None}
    # frames with every findable robot found / all six robots found
    per_frame = F.groupby(["match", "frame"]).agg(findable=("findable", "sum"), found30=("det5_c30", lambda s: 0), n=("findable", "size"))
    ff = F.assign(f30=F.findable & F.det5_c30, f01=F.findable & F.det5_c01, a30=F.det5_c30, a01=F.det5_c01).groupby(["match", "frame"]).agg(
        findable=("findable", "sum"), f30=("f30", "sum"), f01=("f01", "sum"), a30=("a30", "sum"), a01=("a01", "sum"))
    S["frames"] = {"n": int(len(ff)), "every_findable_robot_found_c30": round(float((ff.f30 == ff.findable).mean()), 4),
                   "every_findable_robot_found_c01": round(float((ff.f01 == ff.findable).mean()), 4),
                   "all_six_found_c30": round(float((ff.a30 == 6).mean()), 4), "all_six_found_c01": round(float((ff.a01 == 6).mean()), 4),
                   "all_six_findable": round(float((ff.findable == 6).mean()), 4)}
    fb = []
    for m in ms:
        dj = json.loads((tdir / "per_match" / f"{m}__detect.json").read_text())
        for tag in ("c30", "c01"):
            fb.append({"match": m, "event": L.MATCHES[m][1], "layout": L.MATCHES[m][2], **dj[tag]})
    FB = pd.DataFrame(fb)
    FB.to_csv(tdir / "detection_false_boxes.csv", index=False)
    S["false_boxes"] = {tag: {"per_frame": round(float(g.on_no_robot.sum() / g.frames.sum()), 4), "on_no_robot": int(g.on_no_robot.sum()),
                              "duplicates": int(g.duplicates.sum()), "loose": int(g.loose.sum()), "detections": int(g.detections.sum()),
                              "precision_on_a_robot": round(1 - float(g.on_no_robot.sum() / max(1, g.detections.sum())), 4)}
                        for tag, g in ((t, FB[FB.threshold == (0.30 if t == "c30" else 0.01)]) for t in ("c30", "c01"))}
    if "pslot" not in F:
        (tdir / "summary.json").write_text(json.dumps(S, indent=1))
        print(json.dumps(S, indent=1)); return
    # ------------------------------------------------------------------ tracking: what is shown
    F["show"] = F["show"].fillna("").replace("", "none")
    F["pos_state"] = F["pos_state"].fillna("")
    F["shown"] = F.show.isin(SHOWN)

    def share(g):
        out = {"robot_s": round(len(g) / 30, 1)}
        for k in ("d", "v", "e", "n", "none"):
            out[STATE_NAME.get(k, "no track")] = round(float((g.show == k).mean()), 4)
        return out
    sh = pd.concat([by(F, k, share).assign(split="+".join(k)) for k in (["all"], ["layout"], ["match"], ["vis_band"], ["across"], ["along"],
                                                                         ["crowd"], ["speed_band"], ["layout", "vis_band"], ["along", "across"])], ignore_index=True)
    sh.to_csv(tdir / "tracking_shown_share.csv", index=False)
    S["shown_share"] = share(F)
    S["shown_share_by_visibility"] = {b: share(F[F.vis_band == b]) for b in ["clear", "partly hidden", "mostly hidden", "hidden"]}
    # visible time not shown / hidden time shown as detected
    vis_t, hid_t = F[F.findable], F[~F.findable]
    S["visible_vs_shown"] = {
        "truly_findable_share_of_robot_time": round(float(F.findable.mean()), 4),
        "of_findable_time": share(vis_t), "of_not_findable_time": share(hid_t),
        "not_seen_time_that_was_findable_share": round(float(F[F.show == "n"].findable.mean()), 4) if (F.show == "n").any() else None,
        "estimated_or_not_seen_time_that_was_findable_share": round(float(F[F.show.isin(["e", "n"])].findable.mean()), 4)}
    # ------------------------------------------------------------------ position error
    pe = []
    for keys in (["all"], ["show"], ["layout"], ["layout", "show"], ["match"], ["match", "show"], ["vis_band"], ["vis_band", "show"],
                 ["across"], ["along"], ["along", "across"], ["crowd"], ["speed_band"], ["speed_band", "show"]):
        g = F if "show" in keys else F[F.shown]
        t = by(g, keys, pos_stats)
        t.insert(0, "split", "+".join(keys) + ("" if "show" in keys else " (shown frames)"))
        pe.append(t)
    PE = pd.concat(pe, ignore_index=True)
    PE.to_csv(tdir / "tracking_position_error.csv", index=False)
    S["position_error_shown"] = pos_stats(F[F.shown])
    S["position_error_by_state"] = {STATE_NAME[k]: pos_stats(F[F.show == k]) for k in ("d", "v", "e", "n")}
    # signed error along the camera's line (+ = placed farther from the camera than the robot is) and across it
    def bias(g):
        a, r = g.err_away_m.to_numpy(float), g.err_right_m.to_numpy(float)
        k = np.isfinite(a) & (np.hypot(a, r) <= GATE)
        if not k.any():
            return {"robot_s": 0}
        return {"robot_s": round(float(k.sum()) / 30, 1), "mean_away_ft": round(float(a[k].mean()) * FT, 2), "median_away_ft": round(float(np.median(a[k])) * FT, 2),
                "mean_right_ft": round(float(r[k].mean()) * FT, 2), "spread_away_ft": round(float(a[k].std()) * FT, 2), "spread_right_ft": round(float(r[k].std()) * FT, 2),
                "median_error_if_mean_removed_ft": round(float(np.median(np.hypot(a[k] - a[k].mean(), r[k] - r[k].mean()))) * FT, 2)}
    dd = F[F.show == "d"]
    BI = pd.concat([by(dd, k, bias).assign(split="+".join(k)) for k in (["all"], ["layout"], ["match"], ["across"], ["vis_band"], ["layout", "across"], ["match", "across"])], ignore_index=True)
    BI.to_csv(tdir / "tracking_position_bias.csv", index=False)
    S["position_bias_detected_frames"] = bias(dd)
    S["position_bias_by_layout"] = {k: bias(g) for k, g in dd.groupby("layout")}
    S["position_bias_by_across"] = {k: bias(g) for k, g in dd.groupby("across")}
    # ------------------------------------------------------------------ speed
    F["speed_err_fts"] = (F.p_speed_mps - F.speed_mps) * FT

    def spd(g):
        e = g.speed_err_fts.to_numpy(float); e = e[np.isfinite(e)]
        if not len(e):
            return {"robot_s": 0}
        return {"robot_s": round(len(e) / 30, 1), "abs_median_fts": round(float(np.median(np.abs(e))), 2), "abs_p90_fts": round(float(np.percentile(np.abs(e), 90)), 2),
                "bias_fts": round(float(e.mean()), 2)}
    on = F[F.pair_m <= GATE]
    sp = pd.concat([by(on[on.shown] if "show" not in k else on, k, spd).assign(split="+".join(k)) for k in (["all"], ["show"], ["speed_band"], ["layout"], ["match"], ["speed_band", "show"])], ignore_index=True)
    sp.to_csv(tdir / "tracking_speed_error.csv", index=False)
    S["speed_error_shown"] = spd(on[on.shown])
    S["speed_error_by_state"] = {STATE_NAME[k]: spd(on[on.show == k]) for k in ("d", "v", "e", "n")}
    # top speed per robot: pipeline track carrying the team's name against truth
    # ------------------------------------------------------------------ naming
    F["outcome"] = name_outcome(F)
    if "id_state" not in F:
        F["id_state"] = "-"; F["id_cert"] = "-"
    F["id_state"] = F.id_state.fillna("-"); F["id_cert"] = F.id_cert.fillna("-")
    # what the page says: a name at grade C or P is a stated name; grade U is shown as unknown
    disp = np.where(F.outcome.isin(["right", "wrong"]) & (F.id_state == "U"), "unknown (" + F.outcome + " underneath)", F.outcome)
    disp = np.where(F.outcome.isin(["right", "wrong"]) & (F.id_state == "-"), F.outcome + " (no grade)", disp)
    F["display"] = disp

    def nm(g):
        out = {"robot_s": round(len(g) / 30, 1)}
        vc = g.display.value_counts()
        for k in ("right", "wrong", "unknown (right underneath)", "unknown (wrong underneath)", "right (no grade)", "wrong (no grade)", "unnamed", "off", "no track"):
            out[k + " s"] = round(float(vc.get(k, 0)) / 30, 1)
        named = vc.get("right", 0) + vc.get("wrong", 0)
        out["wrong share of stated names"] = round(float(vc.get("wrong", 0)) / named, 5) if named else None
        tot = len(g)
        out["stated right share of time"] = round(float(vc.get("right", 0)) / tot, 4)
        out["stated wrong share of time"] = round(float(vc.get("wrong", 0)) / tot, 4)
        out["unknown share of time"] = round(float(vc.get("unknown (right underneath)", 0) + vc.get("unknown (wrong underneath)", 0)) / tot, 4)
        return out
    shown = F[F.shown]
    NM = pd.concat([by(shown, k, nm).assign(split="+".join(k) + " (shown frames)") for k in (["all"], ["layout"], ["match"], ["vis_band"], ["show"], ["crowd"], ["period"])]
                   + [by(F, ["all"], nm).assign(split="all robot time, not seen included")], ignore_index=True)
    NM.to_csv(tdir / "naming_time.csv", index=False)
    S["naming_shown"] = nm(shown)
    S["naming_all_time"] = nm(F)

    # certainty grade against being right (tracks on a robot only)
    onr = F[F.outcome.isin(["right", "wrong"])]
    def cg(g):
        return {"robot_s": round(len(g) / 30, 1), "right_s": round(float((g.outcome == "right").sum()) / 30, 1),
                "wrong_s": round(float((g.outcome == "wrong").sum()) / 30, 1), "wrong_share": round(float((g.outcome == "wrong").mean()), 5)}
    CG = pd.concat([by(onr[onr.shown], k, cg).assign(split="+".join(k) + " (shown, on a robot)") for k in (["id_state"], ["id_cert"], ["layout", "id_state"], ["match", "id_state"])], ignore_index=True)
    CG.to_csv(tdir / "naming_certainty.csv", index=False)
    S["certainty_vs_right"] = {k: cg(g) for k, g in onr[onr.shown].groupby("id_state")}
    S["certainty_class_vs_right"] = {k: cg(g) for k, g in onr[onr.shown].groupby("id_cert")}
    tot_named = len(onr[onr.shown])
    S["certainty_share_of_named_shown_time"] = {k: round(len(g) / max(1, tot_named), 4) for k, g in onr[onr.shown].groupby("id_state")}
    # per robot: whole-match name, time right
    def rb(g):
        teams = g[g.outcome.isin(["right", "wrong"])].p_team
        maj = int(teams.mode().iloc[0]) if len(teams) else -1
        return {"shown_s": round(float(g.shown.mean() * len(g)) / 30, 1), "right_s": round(float(((g.outcome == "right") & g.shown).sum()) / 30, 1),
                "wrong_s": round(float(((g.outcome == "wrong") & g.shown).sum()) / 30, 1), "off_s": round(float(((g.outcome == "off") & g.shown).sum()) / 30, 1),
                "not_seen_s": round(float((g.show == "n").sum()) / 30, 1), "majority_name": maj, "majority_name_right": maj == int(g.team.iloc[0]),
                "confirmed_s": round(float(((g.id_state == "C") & g.shown).sum()) / 30, 1), "probable_s": round(float(((g.id_state == "P") & g.shown).sum()) / 30, 1),
                "unknown_s": round(float(((g.id_state == "U") & g.shown).sum()) / 30, 1)}
    RB = by(F, ["match", "tslot", "team", "alliance"], rb)
    RB.to_csv(tdir / "naming_by_robot.csv", index=False)
    S["robots_majority_name_right"] = f"{int(RB.majority_name_right.sum())} of {len(RB)}"
    # switches
    sw = [pd.read_csv(tdir / "per_match" / f"{m}__switches.csv") for m in ms if (tdir / "per_match" / f"{m}__switches.csv").stat().st_size > 5]
    SW = pd.concat(sw, ignore_index=True) if sw else pd.DataFrame(columns=["match", "same_alliance", "gap_frames", "robots_apart_m"])
    SW.to_csv(tdir / "switches.csv", index=False)
    S["switches"] = {"n": int(len(SW)), "per_match": {m: int((SW.match == m).sum()) for m in ms},
                     "robots_within_3.3ft_at_switch": int((SW.robots_apart_m < 1.0).sum()) if len(SW) else 0,
                     "after_gap_of_0.5s_or_more": int((SW.gap_frames >= 15).sum()) if len(SW) else 0}
    # wrong-name stretches: runs of 'wrong' per truth robot, with length and grade mix
    runs = []
    for (m, s), g in F.sort_values("frame").groupby(["match", "tslot"]):
        w = ((g.outcome == "wrong") & g.shown).to_numpy().astype(int)
        ed = np.flatnonzero(np.diff(np.r_[0, w, 0]))
        fr = g.frame.to_numpy(); st = g.id_state.to_numpy(); pt = g.p_team.to_numpy()
        for a, b in zip(ed[::2], ed[1::2]):
            seg = st[a:b]
            runs.append({"match": m, "tslot": s, "team": int(g.team.iloc[0]), "shown_as": int(pt[a]), "first_frame": int(fr[a]), "last_frame": int(fr[b - 1]),
                         "seconds": round((b - a) / 30, 2), "confirmed_s": round(float((seg == "C").sum()) / 30, 2),
                         "probable_s": round(float((seg == "P").sum()) / 30, 2), "unknown_s": round(float((seg == "U").sum()) / 30, 2)})
    WR = pd.DataFrame(runs)
    WR.to_csv(tdir / "naming_wrong_stretches.csv", index=False)
    S["wrong_stretches"] = {"n": int(len(WR)), "longest_s": float(WR.seconds.max()) if len(WR) else 0.0,
                            "of_1s_or_more": int((WR.seconds >= 1).sum()) if len(WR) else 0}
    # ------------------------------------------------------------------ alliance camera frames
    v = F[F.show == "v"]
    S["alliance_camera_frames"] = {**pos_stats(v), "truly_findable_in_field_picture_share": round(float(v.findable.mean()), 4) if len(v) else None,
                                   "name_right_share": round(float((v.outcome == "right").mean()), 4) if len(v) else None,
                                   "off_any_robot_share": round(float((v.outcome == "off").mean()), 4) if len(v) else None}
    (tdir / "summary.json").write_text(json.dumps(S, indent=1, default=str))
    print(json.dumps(S, indent=1, default=str))


if __name__ == "__main__":
    main()
