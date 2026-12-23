"""scan_box.py jobs/JOB TAG LO HI PARTS : on the render machine, frames whose floor balls came out black. Prints stretches LO:HI."""
import json,sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import cv2
from fuel_guard import measure
def one(a):
    b,i,x,y=a; cv2.setNumThreads(1); m=measure(cv2.imread(x),cv2.imread(y)); return i,bool(m['suspect'])
if __name__=='__main__':
    J=Path(sys.argv[1]); tag=sys.argv[2]; lo,hi,k=map(int,sys.argv[3:6]); bf=json.loads((J/'job.json').read_bytes())['blender_frames']; T=[]
    for p in range(k):
        d=J/f'render_{tag}{p}'
        for i in range(lo+(hi-lo)*p//k,lo+(hi-lo)*(p+1)//k): T.append((bf[i],i,str(d/f'beauty/frame_{bf[i]:04d}.png'),str(d/f'id/frame_{bf[i]:04d}.png')))
    with ProcessPoolExecutor(12) as pool: bad=sorted(i for i,s in pool.map(one,T,chunksize=16) if s)
    runs=[]
    for i in bad:
        if runs and i-runs[-1][1]<=12: runs[-1][1]=i
        else: runs.append([i,i])
    print('scanned',len(T),'bad',len(bad),'stretches',' '.join(f'{a}:{b+1}' for a,b in runs))
