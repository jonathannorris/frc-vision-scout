#!/bin/bash
# stills.sh <event> "<qm12:blue> <qm24:red> ...": on the PC. noshow_stills of both colours, pairs of the colour in question, and an opening sheet without boxes, in ~/frc-rematch/noshow
cd ~/frc-rematch; . tools/venue_env.sh; export FRC_OUT_DIR=$R/data/out FRC_WORK_DIR=$R/data/work PYTHONPATH=$R/code_first/src; cd $R; E=$1
for x in $2; do m=${E}_${x%%:*}; for c in blue red; do nice -n 19 $PY -m frc_vision_scout.noshow_stills $m $c --out noshow/$m 2>&1 | tail -1 | cut -c1-140; done; done
nice -n 19 $PY - "$E" $2 <<P
import cv2,glob,json,sys,numpy as np
from pathlib import Path
E=sys.argv[1]; V=next(d for r in ("FRC 2026 Match Videos", "FRC Match Tracker Data/videos_r2_2026") for d in (Path.home() / "nas/Backup" / r).glob(E + " -*"))
for x in sys.argv[2:]:
    q,c=x.split(":"); m=f"{E}_{q}"; f=sorted(glob.glob(f"noshow/{m}/*_{c}_[0-9]_*.jpg"))
    for i in range(0,len(f),2): cv2.imwrite(f"noshow/pair_{E}_{q}_{c}_{i//2+1}.jpg",np.vstack([cv2.imread(z) for z in f[i:i+2]]),[1,85])
    p=next(z for z in V.glob(m+".*") if z.suffix in(".mp4",".webm",".mkv")); v=cv2.VideoCapture(str(p)); st=max(1,round(v.get(5)/30)); hz=v.get(5)/st; a=json.load(open(f"data/out/{m}/overlay_summary.json"))["events"]["match_start"]; W=[]
    for s in (0,1,2,4,7,11,16,25):
        v.set(1,int(a+s*hz)*st); ok,im=v.read(); im=im if ok else np.zeros((1080,1920,3),np.uint8); im=cv2.resize(im,(960,540),interpolation=cv2.INTER_AREA); cv2.putText(im,f"{q} +{s} s",(6,532),0,.8,(0,255,255),2); W.append(im)
    cv2.imwrite(f"noshow/opening_{E}_{q}.jpg",np.vstack([np.hstack(W[i:i+2]) for i in range(0,8,2)]),[1,86])
P
