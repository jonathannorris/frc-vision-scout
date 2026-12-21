"""What the truth alone says about the twelve simulated matches (experiment 86): how long robots are truly out of
sight in the field picture, and what the packages record that the pipeline has no way to see today.

    python truthonly86.py -> tables/truth_only.json, tables/truth_hidden_runs.csv
"""
import json

import numpy as np
import pandas as pd

import lib86 as L
import score86 as S86

rows, out = [], {}
for m in L.matches([]):
    pt, sc, R, E, ev, cam, nh = S86.load_truth(m)
    s0 = int(sc["first_source_frame"])
    for s in L.SLOTS:
        nf = ~np.isin(R[s]["vis_band"], ["partly hidden", "clear"])
        ed = np.flatnonzero(np.diff(np.r_[0, nf.astype(int), 0]))
        for a, b in zip(ed[::2], ed[1::2]):
            rows.append({"match": m, "layout": L.MATCHES[m][2], "slot": s, "first_frame": int(a), "frames": int(b - a)})
    la = [t for t in sc["launches"] if t["slot"] in L.SLOTS and 0 <= t["launch_frame"] - s0 < E]
    hid = sum(R[t["slot"]]["vis_band"][t["launch_frame"] - s0] in ("hidden", "mostly hidden") for t in la)
    out[m] = {"robot_launches": len(la), "launched_while_not_findable": int(hid),
              "passes": sum(t["kind"] == "pass" for t in la), "shots_missed": sum(t.get("outcome") == "missed" for t in la),
              "shots_scored_not_counted": sum(t.get("outcome") == "scored" and not t.get("counted") for t in la),
              "human_player_throws": sum(1 for t in sc["launches"] if t.get("human_player") and 0 <= t["launch_frame"] - s0 < E),
              "max_held_fuel": int(max(R[s]["held_fuel"].max() for s in L.SLOTS)),
              "not_findable_share": round(float(np.mean([(~np.isin(R[s]["vis_band"], ["partly hidden", "clear"])).mean() for s in L.SLOTS])), 4)}
H = pd.DataFrame(rows)
H.to_csv(L.TABLES / "truth_hidden_runs.csv", index=False)
tot = {}
for lay, g in list(H.groupby("layout")) + [("all", H)]:
    n_m = sum(1 for m in L.MATCHES if lay == "all" or L.MATCHES[m][2] == lay)
    fr = g.frames.to_numpy()
    tot[lay] = {"matches": n_m, "runs": int(len(g)), "robot_s_not_findable": round(fr.sum() / 30, 1),
                "share_of_that_time_in_runs_over_1s": round(float(fr[fr > 30].sum() / fr.sum()), 3),
                "share_in_runs_over_3s": round(float(fr[fr > 90].sum() / fr.sum()), 3),
                "runs_over_1s": int((fr > 30).sum()), "longest_s": round(float(fr.max() / 30), 1), "median_run_s": round(float(np.median(fr) / 30), 2)}
out["hidden_runs"] = tot
(L.TABLES / "truth_only.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
