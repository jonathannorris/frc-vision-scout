"""places.py MATCH TRUTH FIRST SIM : after drawing, does every robot stand where the real one stood?

Every sixth picture: where a robot's bumper is plainly visible in the simulated end views, the same patch of the real picture must hold bumper colour too.
The simulated picture stands in for everything that can hide a robot. Prints, per robot, the moments that could be checked, those that are off, and runs of a second or more.
Blind where the bumper is cut off by the edge of the picture or hidden, so also look at real and simulated pictures side by side.
"""
import sys,json,os
M_,TRU,F0,SIM=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4]; HERE=os.path.dirname(os.path.abspath(__file__))+'/'
sys.argv=[HERE+'fit.py',M_,'0','1']; exec(open(HERE+'fit.py').read().split('\nP=tracks()')[0])  # its masks, outline and settings, not its run
SEEN,LOW,GOOD=.17,.07,.18  # share of the outline in bumper colour: simulated at least SEEN; real below LOW is off
def cover(q,m,k,amp):
    P,Q,N,r=pts(*q); e=EYE[k][:2]-q[:2]; vis=np.array([np.cos(r+a*np.pi/2)*e[0]+np.sin(r+a*np.pi/2)*e[1]>.44 for a in range(4)])
    uv=SC.project(CAM[k],P[vis[N]]); return float(smp(m,uv)[seen(uv,k,amp)].mean())
T=json.load(open(TRU))['frames']; a,b=cv2.VideoCapture(VID),cv2.VideoCapture(SIM); a.set(1,F0); out={}; n=off=0
for i in range(len(T)):
    ok,im=a.read(); ok2,sm=b.read()
    if not (ok and ok2): break
    if i%6: continue
    R_,S_=({al:mask(x,al) for al in('red','blue')} for x in(im,sm))
    amp=[z for z in C['amp'] if im[z[1]+4:z[3]-4,z[0]+6:z[0]+40].std()<60 and abs(int(im[1000,z[0]+90].max())-int(im[1000,z[0]+90].min()))>110]
    for r in T[i]['robots']:
        t=str(r['team']); q=np.array([r['x'],r['y'],np.degrees(r['yaw'])]); best=None
        for k in cams_at(i+F0):
            if k=='field': continue
            uv=SC.project(CAM[k],pts(*q)[0])
            if not np.isfinite(uv).all() or seen(uv,k,amp).mean()<.8 or np.ptp(uv[:,0])<55 or cover(q,S_[AL[t]],k,amp)<SEEN: continue
            if best is None or np.ptp(uv[:,0])>best[0]: best=(np.ptp(uv[:,0]),cover(q,R_[AL[t]],k,amp))
        if best: out.setdefault(t,[]).append((i,best[1]))
for t,q in out.items():
    bad=[i for i,s in q if s<LOW]; runs=[]; n+=len(q); off+=len(bad)
    for i in bad:
        if runs and i-runs[-1][1]<=45 and not any(runs[-1][1]<j<i and s>=GOOD for j,s in q): runs[-1][1]=i; runs[-1][2]+=1
        else: runs.append([i,i,1])
    print(t,AL[t],len(q),'checked,',len(bad),'off, runs',[(x,y) for x,y,c in runs if y-x>=30 and c>=(y-x)/12])
print(f'{off} of {n} off, {100*off/max(n,1):.1f}%')
