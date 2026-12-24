#!/bin/bash
# fits_report.sh <venue folder> <event> <anchor>: on the PC: an event's fits at a glance, against the anchor's on the floor, and whether a fit used a point above the far guardrail
cd ~/frc-rematch/$1; e=$2; a=$3; cat FIT_DONE_$e; [ -e moved_$e.txt ] && tail -n 1 moved_$e.txt | cut -c1-300; [ -e height_$e.txt ] && tail -n 1 height_$e.txt; grep -v "kept" carry_$e.log | head -3; awk '{for(i=1;i<=NF;i++)if($i=="kept")print $(i+1)" "$(i+2)" "$(i+3)}' carry_$e.log | sort | uniq -c | sort -rn | head -5; grep LOOK right_$e.txt | cut -c1-260; tail -n 1 right_$e.txt; ls out | wc -l
. $HOME/frc-rematch/tools/venue_env.sh 2>/dev/null; cd ~/frc-rematch/$1; PYTHONPATH=$HOME/frc-rematch/code_mi/src nice -n 19 $PY - $e $a <<P
import json,sys,numpy as np
from pathlib import Path
from collections import Counter
from frc_vision_scout import field
e,a=sys.argv[1:]; C={p.parent.name:json.loads(p.read_text()) for p in Path("out").glob(e+"_*/calibration.json")}; cam={m:field.Camera.from_dict(d["camera"]) for m,d in C.items()}; A=cam[a]; far=.4 if A.center[1]>4 else 7.6
print("without a fit:",sorted(p.name for p in Path("out").glob(e+"_*") if (p/"overlay_summary.json").exists() and p.name not in C)); W=[]
g=np.array([[x,y,0.] for x in(.4,4,8.27,12.5,16.1) for y in(.4,4,7.6)])
for m,c in cam.items():
    r=[]
    for p in g:
        q=A.project(p[None])[0]; J=c.project(np.array([p,p+[.05,0,0],p+[0,.05,0]])); M=np.array([(J[1]-J[0])/.05,(J[2]-J[0])/.05]).T; r.append(np.hypot(*np.linalg.solve(M,q-J[0])))
    top=c.project(np.array([[x,0 if A.center[1]>4 else 8.07,.51] for x in np.linspace(0,16.5,30)],float)); up=[l["key"] for l in C[m]["landmarks"] if l["kind"]=="point" and l["uv"][1]<np.interp(l["uv"][0],*zip(*sorted(map(tuple,top))))-25]
    W.append((round(float(max(r)),3),m.split("_")[1],round(C[m]["fit_summary"]["all"]["residual_px"]["rms"],2),up))
W.sort(reverse=True); print(len(W),"fits; floor against the anchor, m, worst:",[w[:3] for w in W[:8]],"median",np.median([w[0] for w in W]).round(3),"| rms median",np.median([w[2] for w in W]),"max",max(w[2] for w in W),"| camera problems",[m for m,d in C.items() if d["camera_check"]["problems"]],"| reused",sum(bool(d.get("reused_from")) for d in C.values()),"| points above the far guardrail",[(w[1],w[3]) for w in W if w[3]][:6])
P
