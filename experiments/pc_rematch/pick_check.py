"""pick_check.py <fit folder> ...: how far the fitted camera is from each point read by hand, and which kinds of points and lines carry the fit. PYTHONPATH=src."""
import json, sys, numpy as np
from frc_vision_scout import field as F, field_geometry as G
for D in sys.argv[1:]:
    d = json.load(open(D + "/calibration.json")); c = F.Camera.from_dict(d["camera"]); print(d["match_id"], "rejected", d["rejected_point_landmarks"], "camera", d["camera_check"]["camera_m"], {k: v["residual_px"]["n"] for k, v in d["fit_summary"]["by_group"].items()})
    print("  ", [(p[0], np.round(c.project(np.array([G.landmark_xyz(p[0])]))[0] - np.array(p[1:3]), 1).tolist()) for p in json.load(open(D + "/landmark_picks.json"))["points"]])
