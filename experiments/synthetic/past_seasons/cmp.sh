#!/bin/bash
# cmp.sh DIR MATCH JOB YEARFINISH FIRST marks response : finish the test stills and put them beside the real frames
set -u; D=${SYNTH_WORK:?work folder of the simulated matches}/${1:?DIR}; J=${3:?JOB}; S=$(cd "$(dirname "$0")/.." && pwd); P=$S/../../.venv/bin/python; rm -rf "$D/out/$J"; mkdir -p "$D/out/$J"
$P $S/$4 --job $D/job/$3 --tag test --marks $D/ref/marks --out $D/out/$3 --response $6 ${@:7} | wc -l
$P - $D $2 $3 $5 <<'P2'
import sys,cv2,numpy as np,glob
D,M,J,F0=sys.argv[1:]; c=cv2.VideoCapture(f'{D}/ref/{M}.mp4'); G=sorted(glob.glob(f'{D}/out/{J}/full_*.png'))
for n in range(0,len(G),3):
    R=[]
    for g in G[n:n+3]:
        i=int(g[-9:-4]); c.set(1,i+int(F0)); r=c.read()[1]; cv2.putText(r,str(i+int(F0)),(20,150),0,1.4,(0,255,255),3); R.append(np.hstack([cv2.resize(q,(1100,619),interpolation=3) for q in (r,cv2.imread(g))]))
    cv2.imwrite(f'{D}/out/{J}/cmp{n//3}.jpg',np.vstack(R),[1,88]); print(f'{D}/out/{J}/cmp{n//3}.jpg')
P2
