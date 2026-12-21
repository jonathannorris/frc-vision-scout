"""Experiment 86: one line per match and run from the tracker's own report (verdict, solver status, alliance-view use).

    python runs86.py   -> tables/run_reports.csv and a printed table
"""
import json
import pathlib

import pandas as pd

import lib86 as L

rows = []
for run, root in (("main", L.OUT), ("noviews", L.X / "runs/noviews/out"), ("trueviews", L.X / "runs/trueviews/out")):
    for m in L.matches([]):
        p = pathlib.Path(root) / m / "track_report.json"
        if not p.exists():
            continue
        tr = json.loads(p.read_text()); pl = tr["pipeline_log"]
        st = json.loads((pathlib.Path(root) / m / "status.json").read_text())
        vt = pl.get("views_tracker") or {}
        ob = vt.get("observations") or {}
        fa = vt.get("fit_agreement") or {}
        fits = ob.get("fits") or {}
        rows.append({"run": run, "match": m, "verdict": st.get("verdict"), "milp_status": str(pl.get("milp_status"))[:60],
                     "track_runtime_s": tr.get("runtime_s"),
                     "view_fit_red": (fits.get("red") or [None])[0], "view_fit_red_why": (fits.get("red") or [None] * 4)[3],
                     "view_fit_blue": (fits.get("blue") or [None])[0], "view_fit_blue_why": (fits.get("blue") or [None] * 4)[3],
                     "views_skipped": ob.get("skipped"),
                     "agree_red_med_m": (fa.get("red") or {}).get("med_m"), "agree_red_pass": (fa.get("red") or {}).get("pass"),
                     "agree_blue_med_m": (fa.get("blue") or {}).get("med_m"), "agree_blue_pass": (fa.get("blue") or {}).get("pass"),
                     "view_detections": ob.get("view_detections"), "view_observations": ob.get("observations"),
                     "unclaimed": vt.get("unclaimed"), "view_observations_used": vt.get("view_observations_used"),
                     "robot_frames_view_seen": vt.get("robot_frames_view_seen")})
R = pd.DataFrame(rows)
R.to_csv(L.TABLES / "run_reports.csv", index=False)
pd.set_option("display.width", 300); pd.set_option("display.max_columns", 40)
print(R.drop(columns=["view_detections"]).to_string())
