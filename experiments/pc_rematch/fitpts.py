"""fitpts.py <out root> <event>: camera of every fit and how far its projected tags are from the points in landmark_picks.json"""
import json,sys,numpy as np
from pathlib import Path
from frc_vision_scout import field
from frc_vision_scout.field_geometry import landmark_xyz
from frc_vision_scout.batch import match_order_key
O=Path(sys.argv[1]); 
for d in sorted((p for p in O.glob(sys.argv[2]+"_*") if (p/"calibration.json").exists()),key=lambda p:match_order_key(p.name)):
    c=json.loads((d/"calibration.json").read_text()); cam=field.Camera.from_dict(c["camera"]); q=d/"landmark_picks.json"; P=json.loads(q.read_text())["points"] if q.exists() else []
    e=[(round(float(np.hypot(*(cam.project(np.array([landmark_xyz(k)],float))[0]-(u,v)))),1),k[3:-2]) for k,u,v,*_ in P]; print(d.name,"cam",[round(float(x),2) for x in cam.center],"fx",round(float(c["camera"].get("fx",0))),"from",c.get("reused_from") or c.get("method","own")[:20],"| points: median",round(float(np.median([x[0] for x in e])),1) if e else None,"worst",sorted(e,reverse=True)[:3], "<<<" if not e or max(e)[0]>5 else "")
