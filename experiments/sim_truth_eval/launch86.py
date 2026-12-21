"""Launches, shots and scored fuel of the simulated matches against truth (experiment 86, 21 Dec 2026).

    python launch86.py [--run NAME] [sim key ...]
        -> tables[/NAME]/launch_by_robot.csv, launch_pairs.csv.gz, launch_summary.json

Rules, fixed before any result was looked at (the pairing rule is experiment 64's, so the figures compare):

- Match time only (truth launch video frame < the truth's buzzer frame; pipeline launches the same).
- A truth robot launch is FOUND when a pipeline launch lies within 8 frames (0.27 s) and 2.0 m (6.6 ft) of it
  (truth launch_xy against the pipeline's launch_x / launch_y), one to one, closest first (frames / 8 + metres / 2).
  Human-player throws are scored apart: found when a pipeline launch within 8 frames is marked 'human_player' or has
  no robot and starts within 2.0 m.
- Who launched: the team the pipeline gives a found launch against the truth team (right / wrong / none).
- Shot or pass: truth kind (shot, pass) against the pipeline's target (own_hub = shot, pass, unknown). The owner's
  rule "a launch from your own alliance zone is a shot" is the pipeline's own_zone rule; truth passes that start in
  the launcher's own alliance zone are counted apart so the rule's effect can be seen.
- Per robot: launches / shots / passes the pipeline gives the robot's team against truth, and the fuel it credits
  (robot_fuel.csv, period total: estimate and range) against truth scored_and_counted.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

import lib86 as L
import score86 as S86


def one(m, od):
    pt, sc, R, E, ev, cam, near_high_y = S86.load_truth(m)
    s0 = int(sc["first_source_frame"])
    from frc_vision_scout import field_geometry as G

    zb = G.zone_bounds()
    TL = []
    for t in sc["launches"]:
        vf = int(t["launch_frame"]) - s0
        if not (0 <= vf < E):
            continue
        TL.append(dict(t, vf=vf))
    D = pd.read_csv(od / "launches.csv")
    D = D[(D.launch_frame >= 0) & (D.launch_frame < E)].reset_index(drop=True)
    lf = D.launch_frame.to_numpy(float)
    lx, ly = D.launch_x.to_numpy(float), D.launch_y.to_numpy(float)
    cand = []
    for i, t in enumerate(TL):
        if not t.get("launch_xy"):
            continue
        df = np.abs(lf - t["vf"])
        dxy = np.hypot(lx - t["launch_xy"][0], ly - t["launch_xy"][1])
        for j in np.flatnonzero((df <= 8) & (dxy <= 2.0)):
            hp_d = (str(D.unassigned_reason[j]) == "human_player") or pd.isna(D.team[j])
            if t["human_player"] and not hp_d:
                continue
            cand.append((df[j] / 8 + dxy[j] / 2.0, i, int(j)))
    cand.sort()
    tm, dm = {}, {}
    for _, i, j in cand:
        if i not in tm and j not in dm:
            tm[i], dm[j] = j, i
    rows = []
    for i, t in enumerate(TL):
        j = tm.get(i)
        slot = t["slot"] if t["slot"] in L.SLOTS else ""
        r = {"match": m, "truth_frame": t["vf"], "truth_slot": t["slot"], "truth_team": int(t["team"]) if t.get("team") else -1,
             "human_player": bool(t["human_player"]), "kind": t["kind"], "outcome": t.get("outcome"), "counted": bool(t.get("counted")),
             "tx": round(t["launch_xy"][0], 3), "ty": round(t["launch_xy"][1], 3), "volley_size": t.get("volley_size"),
             "robot_speed_mps": t.get("robot_speed"), "distance_m": t.get("distance_m")}
        if slot:
            rr = R[slot]
            r["launcher_vis_band"] = rr["vis_band"][t["vf"]]
            al = rr["alliance"]
            x = t["launch_xy"][0]
            r["in_own_alliance_zone"] = bool(x < zb["blue_alliance_zone"][1]) if al == "blue" else bool(x >= zb["red_alliance_zone"][0])
        r["found"] = j is not None
        if j is not None:
            d = D.loc[j]
            r.update({"p_frame": int(d.launch_frame), "dframes": int(d.launch_frame - t["vf"]),
                      "dxy_m": round(float(np.hypot(d.launch_x - t["launch_xy"][0], d.launch_y - t["launch_xy"][1])), 3),
                      "p_team": int(d.team) if pd.notna(d.team) else -1, "p_target": d.target, "p_target_fit": d.get("target_fit"),
                      "p_target_rule": d.get("target_rule"), "p_reason": d.unassigned_reason if pd.notna(d.unassigned_reason) else "",
                      "p_launcher_status": d.launcher_status, "p_conf": d.conf})
        rows.append(r)
    P = pd.DataFrame(rows)
    extra = D[~D.index.isin(list(dm))]
    # per robot
    summ = pd.read_csv(od / "shots_summary.csv") if (od / "shots_summary.csv").exists() else None
    rf = pd.read_csv(od / "robot_fuel.csv") if (od / "robot_fuel.csv").exists() else None
    per = []
    rs = pd.read_csv(od / "robot_summary.csv") if (od / "robot_summary.csv").exists() else None
    for s in L.SLOTS:
        tr = sc["scoring"]["robots"][s]
        team = int(tr["team"])
        tl = [t for t in TL if t["slot"] == s]
        dl = D[D.team == team]
        row = {"match": m, "event": L.MATCHES[m][1], "layout": L.MATCHES[m][2], "slot": s, "team": team,
               "truth_launches": len(tl), "truth_shots": sum(t["kind"] == "shot" for t in tl), "truth_passes": sum(t["kind"] == "pass" for t in tl),
               "truth_scored_counted": int(tr["scored_and_counted"]), "truth_scored": int(tr["scored"]),
               "p_launches": int(len(dl)), "p_shots": int((dl.target == "own_hub").sum()), "p_passes": int((dl.target == "pass").sum()),
               "p_unknown": int((dl.target == "unknown").sum()),
               "found": int(P[(P.truth_slot == s)].found.sum()),
               "found_right_team": int(((P.truth_slot == s) & P.found & (P.get("p_team", -2) == team)).sum()) if "p_team" in P else 0}
        # distance and speed over the match: truth path length (sum of frame-to-frame steps) and the 95th percentile
        # of truth speed, against robot_summary.csv for the track that carries this team's name
        rr = R[s]
        row["truth_distance_ft"] = round(float(np.hypot(np.diff(rr["x"]), np.diff(rr["y"])).sum()) * L.FT, 1)
        row["truth_p95_speed_fts"] = round(float(np.percentile(rr["speed"], 95)) * L.FT, 2)
        row["truth_max_speed_fts"] = round(float(rr["speed"].max()) * L.FT, 2)
        if rs is not None:
            g = rs[rs.team == team]
            if len(g) and pd.notna(g.distance_m.iloc[0]):
                row.update({"p_distance_ft": round(float(g.distance_m.iloc[0]) * L.FT, 1), "p_p95_speed_fts": round(float(g.p95_speed_mps.iloc[0]) * L.FT, 2),
                            "p_detected_frac": float(g.detected_frac.iloc[0])})
        if rf is not None:
            g = rf[(rf.team == team) & (rf.period == "total")]
            if len(g):
                row.update({"p_fuel_est": int(g.fuel_est.iloc[0]), "p_fuel_low": int(g.fuel_low.iloc[0]), "p_fuel_high": int(g.fuel_high.iloc[0])})
        per.append(row)
    hp = P[P.human_player]
    info = {"match": m, "truth_robot_launches": int((~P.human_player).sum()), "truth_hp_throws": int(len(hp)), "hp_found": int(hp.found.sum()),
            "pipeline_launches": int(len(D)), "pipeline_launches_matched_to_nothing": int(len(extra)),
            "extra_by_reason": extra.unassigned_reason.fillna("given to a robot").value_counts().to_dict(),
            "extra_by_target": extra.target.value_counts().to_dict()}
    return P, pd.DataFrame(per), info


def main():
    args = sys.argv[1:]
    run = None
    if "--run" in args:
        i = args.index("--run"); run = args[i + 1]; del args[i:i + 2]
    out_root = L.OUT if run is None else L.X / "runs" / run / "out"
    tdir = L.TABLES if run is None else L.TABLES / run
    tdir.mkdir(parents=True, exist_ok=True)
    Ps, Rs, infos = [], [], []
    for m in L.matches(args):
        od = out_root / m
        if not (od / "launches.csv").exists():
            print(m, "no launches.csv: skipped"); continue
        P, per, info = one(m, od)
        Ps.append(P); Rs.append(per); infos.append(info)
        print(m, info, flush=True)
    if not Ps:
        return
    P, per = pd.concat(Ps, ignore_index=True), pd.concat(Rs, ignore_index=True)
    P.to_csv(tdir / "launch_pairs.csv.gz", index=False)
    per["launch_err"] = per.p_launches - per.truth_launches
    per["shot_err"] = per.p_shots - per.truth_shots
    if "p_fuel_est" in per:
        per["fuel_err"] = per.p_fuel_est - per.truth_scored_counted
        per["fuel_in_range"] = (per.p_fuel_low <= per.truth_scored_counted) & (per.truth_scored_counted <= per.p_fuel_high)
    per.to_csv(tdir / "launch_by_robot.csv", index=False)
    rb = P[~P.human_player]
    f = rb[rb.found]
    S = {"matches": [i["match"] for i in infos], "per_match": infos,
         "truth_robot_launches": int(len(rb)), "found": int(rb.found.sum()), "found_share": round(float(rb.found.mean()), 4),
         "pipeline_launches": int(sum(i["pipeline_launches"] for i in infos)),
         "pipeline_launches_matched_to_nothing": int(sum(i["pipeline_launches_matched_to_nothing"] for i in infos)),
         "found_by_launcher_visibility": {k: {"n": int(len(g)), "found": round(float(g.found.mean()), 4)} for k, g in rb.groupby("launcher_vis_band")},
         "found_by_kind": {k: {"n": int(len(g)), "found": round(float(g.found.mean()), 4)} for k, g in rb.groupby("kind")},
         "found_by_layout": {k: {"n": int(len(g)), "found": round(float(g.found.mean()), 4)} for k, g in rb.assign(layout=rb.match.map(lambda m: L.MATCHES[m][2])).groupby("layout")},
         "found_by_match": {k: {"n": int(len(g)), "found": round(float(g.found.mean()), 4)} for k, g in rb.groupby("match")},
         "timing_frames": {"median_abs": float(f.dframes.abs().median()), "p90_abs": float(f.dframes.abs().quantile(0.9)), "mean_signed": round(float(f.dframes.mean()), 2)},
         "launch_point_m": {"median": round(float(f.dxy_m.median()), 3), "p90": round(float(f.dxy_m.quantile(0.9)), 3)},
         "launcher": {"right": int((f.p_team == f.truth_team).sum()), "wrong": int(((f.p_team != f.truth_team) & (f.p_team >= 0)).sum()), "none": int((f.p_team < 0).sum())},
         "kind_vs_target": {f"{k[0]} -> {k[1]}": int(v) for k, v in f.groupby(["kind", "p_target"]).size().items()},
         "truth_passes_from_own_alliance_zone": {"n": int(((rb.kind == "pass") & (rb.in_own_alliance_zone == True)).sum()),
                                                 "found_called": f[(f.kind == "pass") & (f.in_own_alliance_zone == True)].p_target.value_counts().to_dict()},
         "truth_passes_from_elsewhere": {"n": int(((rb.kind == "pass") & (rb.in_own_alliance_zone == False)).sum()),
                                         "found_called": f[(f.kind == "pass") & (f.in_own_alliance_zone == False)].p_target.value_counts().to_dict()},
         "truth_shots_from_own_alliance_zone": {"n": int(((rb.kind == "shot") & (rb.in_own_alliance_zone == True)).sum()),
                                                "found_called": f[(f.kind == "shot") & (f.in_own_alliance_zone == True)].p_target.value_counts().to_dict()},
         "truth_shots_from_elsewhere": {"n": int(((rb.kind == "shot") & (rb.in_own_alliance_zone == False)).sum()),
                                        "found_called": f[(f.kind == "shot") & (f.in_own_alliance_zone == False)].p_target.value_counts().to_dict()},
         "per_robot": {"robots": int(len(per)), "launch_count_mean_abs_err": round(float(per.launch_err.abs().mean()), 1),
                       "launch_count_bias": round(float(per.launch_err.mean()), 1),
                       "launch_count_total_truth": int(per.truth_launches.sum()), "launch_count_total_pipeline_given_to_robots": int(per.p_launches.sum()),
                       "share_of_truth_launches_counted_median": round(float((per.p_launches / per.truth_launches.replace(0, np.nan)).median()), 3)}}
    if "p_distance_ft" in per:
        g = per.dropna(subset=["p_distance_ft"])
        rel = (g.p_distance_ft - g.truth_distance_ft) / g.truth_distance_ft
        S["distance"] = {"robots": int(len(g)), "median_relative_error": round(float(rel.median()), 3), "median_abs_relative_error": round(float(rel.abs().median()), 3),
                         "p90_abs_relative_error": round(float(rel.abs().quantile(0.9)), 3), "truth_total_ft": round(float(g.truth_distance_ft.sum()), 0),
                         "pipeline_total_ft": round(float(g.p_distance_ft.sum()), 0),
                         "p95_speed_median_abs_err_fts": round(float((g.p_p95_speed_fts - g.truth_p95_speed_fts).abs().median()), 2),
                         "p95_speed_bias_fts": round(float((g.p_p95_speed_fts - g.truth_p95_speed_fts).mean()), 2)}
    if "fuel_err" in per:
        g = per.dropna(subset=["fuel_err"])
        S["fuel"] = {"robots_with_estimate": int(len(g)), "mean_abs_err_balls": round(float(g.fuel_err.abs().mean()), 1), "bias_balls": round(float(g.fuel_err.mean()), 1),
                     "truth_in_published_range": f"{int(g.fuel_in_range.sum())} of {len(g)}",
                     "truth_total": int(g.truth_scored_counted.sum()), "estimate_total": int(g.p_fuel_est.sum()),
                     "mean_abs_err_share_of_truth": round(float(g.fuel_err.abs().sum() / max(1, g.truth_scored_counted.sum())), 3)}
    (tdir / "launch_summary.json").write_text(json.dumps(S, indent=1, default=str))
    print(json.dumps({k: v for k, v in S.items() if k != "per_match"}, indent=1, default=str))


if __name__ == "__main__":
    main()
